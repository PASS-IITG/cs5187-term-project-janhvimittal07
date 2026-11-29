import random

META = {
    "name": "hunt_pg1_analyzejoins_r1",
    "author_model": "claude-opus",
    "target": {"settings": ["enable_self_join_elimination"]},
    "hypothesis": (
        "PG19 rewrote how self-join elimination edits the jointree. remove_rel_from_jointree now drops the removed "
        "relation's RangeTblRef and turns emptied JoinExprs into FromExprs whose quals move upward as 'orphan quals'. "
        "fixup_selfjoin_jointree then moves quals that, after ChangeVarNodes, mention the kept relation up to a node "
        "that syntactically contains it. fixup_selfjoin_quals rewrites 'X = X' as 'X IS NOT NULL' and drops quals "
        "that have become duplicates. I expect bugs when the removed relation (always the lower relid) sits deep "
        "inside a nested inner JoinExpr, a FROM-list item, or a pulled-up subquery, while the kept relation is in a "
        "sibling subtree. The risky cases are: an outer join above or beside the pair, a LATERAL reference to the "
        "removed relation, PlaceHolderVars from a subquery pulled up under an outer join, a semijoin that was "
        "reduced to an inner join, or quals with OR/NOT/CASE/COALESCE that mix both relations. Any of these could "
        "leave a qual at a level that does not contain the kept relation (an assertion failure or 'variable not "
        "found'), lose a qual (extra rows), or apply IS NOT NULL to a Var that is nullable through an outer join "
        "(missing rows). A second risk is uniqueness proven from a partial or multi-column unique index plus "
        "baserestrictinfo (match_unique_clauses) when the two sides carry different constant restrictions."
    ),
    "preconditions": (
        "Two or more references to the same plain table with no inheritance children, no TABLESAMPLE, the same "
        "checkAsUser, both on the same side of every outer join, joined by mergejoinable equalities on a "
        "PK/UNIQUE/partial-unique/expression-unique index. The jointree has at least 2 joinlist members, and the "
        "relation is not a result relation."
    ),
    "description": "self-join elimination in nested inner joins, under outer joins, LATERAL, PHVs, semijoin reduction and partial unique keys",
}


def generate(rng):
    big = rng.random() < 0.6
    nt = rng.choice([0, 3, 40]) if not big else rng.choice([1500, 4000])
    nu = rng.choice([0, 5, 60, 3000])
    nw = rng.choice([0, 4, 50])

    setup = [
        "CREATE TABLE t (id int PRIMARY KEY, k int, y int, s text, n numeric, UNIQUE (k, y))",
        "CREATE UNIQUE INDEX t_part ON t (k) WHERE y > 0",
        "CREATE UNIQUE INDEX t_expr ON t ((id + 1000000))",
        "CREATE TABLE u (x int, z int, q text)",
        "CREATE TABLE w (k int, v int NOT NULL)",
    ]
    ints = [e for e in EDGES["INTEGER"] if e.upper() != "NULL"]
    if nt:
        # id unique; k cycles so that (k,y) unique; y NULL sometimes; y>0 only once per k via construction
        setup.append(
            "INSERT INTO t SELECT g, g % 97, CASE WHEN g % 11 = 0 THEN NULL WHEN g % 97 = g % 194 THEN g ELSE -g END, "
            "CASE WHEN g % 7 = 0 THEN NULL ELSE 's' || (g % 13) END, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 17)::numeric / 4 END "
            "FROM generate_series(1, %d) g" % nt)
        # edge rows
        for i, e in enumerate(ints[:3]):
            setup.append("INSERT INTO t VALUES (%d, NULL, NULL, NULL, %s) ON CONFLICT DO NOTHING"
                         % (-(i + 1), rng.choice(["NULL", "1.00", "-0.0"])))
    if nu:
        setup.append(
            "INSERT INTO u SELECT CASE WHEN g %% 9 = 0 THEN NULL ELSE g %% %d END, g %% 5, 's' || (g %% 4) "
            "FROM generate_series(1, %d) g" % (max(3, nt // 2 + 3), nu))
        setup.append("INSERT INTO u VALUES (NULL, NULL, NULL), (1, 1, 's1'), (1, 1, 's1')")
    if nw:
        setup.append("INSERT INTO w SELECT CASE WHEN g %% 6 = 0 THEN NULL ELSE g %% %d END, g FROM generate_series(1, %d) g"
                     % (max(3, nt + 5), nw))
    setup += ["ANALYZE t", "ANALYZE u", "ANALYZE w"]

    c = rng.randint(1, 60)
    c2 = rng.randint(0, 30)

    def key():
        return rng.choice([
            "a.id = b.id",
            "a.id = b.id AND a.y = b.y",
            "a.k = b.k AND a.y = b.y",
            "a.id + 1000000 = b.id + 1000000",
            "a.id = b.id AND a.s = b.s",
            "a.k = b.k AND a.y > 0 AND b.y > 0",
            "a.k = b.k AND a.y > 0 AND b.y > %d" % rng.randint(0, 1),
            "a.k = b.k AND a.y = %d AND b.y = %d" % (c, rng.choice([c, c + 1])),
            "a.id = b.id AND a.n = b.n",
        ])

    def filt(al):
        return rng.choice([
            "%s.y IS NULL" % al, "%s.y > %d" % (al, c2), "coalesce(%s.s, 'z') <> 's3'" % al,
            "(%s.k < %d OR %s.y IS NULL)" % (al, c, al), "NOT (%s.n > 2)" % al, "true",
        ])

    K = key()
    pool = [
        # removed rel (a) deep inside an inner join, kept (b) in sibling
        "SELECT count(*), sum(b.y), sum(u.z) FROM (t a JOIN u ON a.k = u.x AND %s) JOIN t b ON %s" % (filt("a"), K),
        # under outer join, pair on nullable side
        "SELECT w.k, w.v, b.id, b.y FROM w LEFT JOIN ((t a JOIN u ON a.k = u.x) JOIN t b ON %s AND %s) ON w.k = a.id "
        "WHERE w.v < 40 ORDER BY 1, 2, 3, 4" % (K, filt("b")),
        # outer join referencing removed rel from above
        "SELECT count(*), count(w.v), sum(a.y) FROM t a JOIN t b ON %s LEFT JOIN w ON w.k = a.k AND w.v > b.id WHERE %s"
        % (K, filt("a")),
        # FROM-list items with cross quals
        "SELECT count(*), sum(coalesce(a.y, 0) + coalesce(b.k, 0)) FROM t a, u, t b WHERE %s AND u.x = a.id AND (u.z = b.k OR b.y IS NULL)" % K,
        # LATERAL reference to removed rel
        "SELECT a.id, l.cnt FROM t a JOIN t b ON %s, LATERAL (SELECT count(*) AS cnt FROM u WHERE u.x = a.k AND u.z <> coalesce(b.y, -1)) l "
        "WHERE a.id < %d ORDER BY 1, 2" % (K, c + 5),
        # PHV from subquery pulled up under outer join
        "SELECT w.k, s.cy, s.id FROM w LEFT JOIN (SELECT b.id, coalesce(a.y, 7) AS cy FROM t a JOIN t b ON %s) s ON s.id = w.k "
        "WHERE w.v < 30 ORDER BY 1, 2, 3" % K,
        # semijoin reduced to inner then SJE
        "SELECT count(*), sum(a.k) FROM t a WHERE EXISTS (SELECT 1 FROM t b WHERE b.id = a.id AND %s) AND %s" % (filt("b"), filt("a")),
        "SELECT a.k, count(*) FROM t a WHERE a.id IN (SELECT b.id FROM t b JOIN u ON u.x = b.k WHERE %s) GROUP BY a.k ORDER BY 1, 2" % filt("b"),
        # three-way self join + grouping sets
        "SELECT a.k %% 5 AS g1, c.y IS NULL AS g2, count(*) FROM t a JOIN t b ON %s JOIN t c ON c.id = b.id "
        "GROUP BY GROUPING SETS ((1), (2), ()) ORDER BY 1, 2, 3" % K,
        # window + nested join expr with mixed quals
        "SELECT x, sum(cnt) OVER (ORDER BY x) FROM (SELECT u.x, count(*) AS cnt FROM u JOIN (t a JOIN t b ON %s) "
        "ON u.x = b.k AND CASE WHEN a.y IS NULL THEN true ELSE u.z < b.id END GROUP BY u.x) q ORDER BY 1, 2" % K,
        # full join with pair on same side
        "SELECT count(*), count(b.id), count(w.k) FROM (t a JOIN t b ON %s) FULL JOIN w ON w.k = a.k" % K,
        # pair inside right side of left join, left side same table
        "SELECT count(*), count(b.id) FROM t z LEFT JOIN (t a JOIN t b ON %s) ON z.id = a.k WHERE %s" % (K, filt("z")),
    ]
    qs = rng.sample(pool, rng.randint(4, 6))
    # explicit equivalence check: SJE form vs form it can't touch (OFFSET 0 fence)
    qs.append({"sql": "(SELECT a.id, b.y FROM t a JOIN t b ON %s EXCEPT ALL "
                      "SELECT a.id, b.y FROM t a JOIN (SELECT * FROM t OFFSET 0) b ON %s) UNION ALL "
                      "(SELECT a.id, b.y FROM t a JOIN (SELECT * FROM t OFFSET 0) b ON %s EXCEPT ALL "
                      "SELECT a.id, b.y FROM t a JOIN t b ON %s)" % (K, K, K, K),
               "expect_empty": True})
    return {"setup": setup, "queries": qs[:6]}

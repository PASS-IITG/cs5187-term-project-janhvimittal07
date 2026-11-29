import random
import itertools

META = {
    "name": "hunt_pg1_analyzejoins_r2",
    "author_model": "claude-opus",
    "target": {"settings": ["enable_self_join_elimination"]},
    "hypothesis": (
        "Self-join elimination (new in PG19) proves a self-joined baserel unique via a "
        "non-partial, immediate unique index, then deletes one RangeTblRef and relabels its "
        "Vars onto the kept rel. The genuinely new code paths -- remove_rel_from_jointree, "
        "fixup_selfjoin_jointree, merge_quals, fixup_selfjoin_quals, replace_selfjoin_qual -- "
        "do surgery on the jointree: when the removed alias sits in a subtree that gets emptied "
        "(an inner JoinExpr/FromExpr whose only base content was the removed rel), its quals are "
        "handed back as orphan_quals and merged into an enclosing node, and quals referencing the "
        "removed rel must be HOISTED to a level syntactically above the kept rel. I expect a "
        "neighbor of the 8 fix-commits to mishandle one of these: (a) a qual that must hoist across "
        "an outer-join boundary (the Assert at L1536 'never hoist above an outer join'), reachable "
        "via a pulled-up LATERAL subquery whose inner-join ON references the removed rel from a "
        "subtree not containing the kept rel; (b) orphan/hoisted quals getting lost or double-applied "
        "so the merged single-scan returns different rows than the two-relation plan; (c) the "
        "'X = X' -> 'X IS NOT NULL' rewrite plus duplicate-dropping in fixup_selfjoin_quals losing a "
        "qual or mishandling NULLs / non-strict / non-image-equality (numeric 1.0=1.00) operands; "
        "(d) the degenerate no-join-clause path (cross self-join on equality-to-const matched to a "
        "unique index via match_unique_clauses) merging asymmetric baserestrictinfo. Any wrong merge "
        "shows up as a result difference between the default plan and enable_self_join_elimination=off."
    ),
    "preconditions": (
        "Two+ RangeTblRefs over the SAME ordinary table (RELKIND_RELATION, inh=false, no TABLESAMPLE, "
        "not the result/MERGE-target rel) in a joinlist of length >=2, on the same side of every outer "
        "join and with compatible row marks, joined by a mergejoinable equality 'r.k = k.k' on a column "
        "backed by an immediate non-partial unique index (so rel_supports_distinctness and "
        "relation_has_unique_index_for succeed), OR the degenerate cross-self-join with matching "
        "equality-to-const baserestrictinfo on both aliases. enable_self_join_elimination is on by default."
    ),
    "description": "Self-join elimination: push at jointree surgery / qual hoisting / degenerate-unique merges and diff vs switch-off.",
}

# ---------------------------------------------------------------------------
# Helpers.  Every SQL string is built with concatenation / f-strings; no use of
# the Python % operator anywhere (the ' % ' inside SQL string literals is the
# SQL modulo operator, not Python formatting).
# ---------------------------------------------------------------------------


def _int_edges(rng, n):
    pool = list(EDGES["INTEGER"])
    rng.shuffle(pool)
    return pool[:n]


def _nrows(rng):
    return rng.choice([1500, 2500, 4000, 5000])


def _order_all(ncols):
    return "ORDER BY " + ", ".join(str(i) for i in range(1, ncols + 1))


# Base table 't'.  id is the PRIMARY KEY (drives SJE); a is a secondary UNIQUE.
def _make_t(rng, with_a_unique=True, nulls_not_distinct=False):
    n = _nrows(rng)
    setup = [
        "CREATE TABLE t (id int PRIMARY KEY, a int, b int, c numeric, d text, g int, y int)",
        (
            "INSERT INTO t SELECT i, i, "
            "CASE WHEN i % 13 = 0 THEN NULL ELSE (i % 7) - 3 END, "
            "((i % 5))::numeric, "
            "CASE WHEN i % 11 = 0 THEN NULL ELSE 'k' || (i % 17) END, "
            "CASE WHEN i % 9 = 0 THEN NULL ELSE i % 6 END, "
            "i % 4 "
            f"FROM generate_series(1, {n}) i"
        ),
    ]
    base = n + 100
    special = [
        f"({base + 1}, {base + 1}, NULL, 1.0, NULL, NULL, 0)",
        f"({base + 2}, {base + 2}, NULL, 1.00, 'k0', 0, 1)",
        f"({base + 3}, {base + 3}, 2, 1.000, 'K0', NULL, 2)",
        f"({base + 4}, {base + 4}, 2, 2.0, 'k0', 1, 3)",
    ]
    setup.append("INSERT INTO t VALUES " + ", ".join(special))
    if with_a_unique:
        if nulls_not_distinct:
            setup.append("CREATE UNIQUE INDEX t_a_uq ON t (a) NULLS NOT DISTINCT")
        else:
            setup.append("CREATE UNIQUE INDEX t_a_uq ON t (a)")
    setup.append("ANALYZE t")
    return setup, n, _int_edges(rng, 2)


def _make_side(name, rng):
    # Columns: (x, z, w).  x has duplicates and gaps (unmatched rows).
    n = rng.choice([200, 800, 2000])
    return [
        f"CREATE TABLE {name} (x int, z int, w int)",
        (
            f"INSERT INTO {name} SELECT i % 50, (i % 7) - 3, i % 13 "
            f"FROM generate_series(1, {n}) i"
        ),
        f"ANALYZE {name}",
    ]


# ---------------------------------------------------------------------------
# Scenarios.  Each returns (setup_list, queries_list).
# ---------------------------------------------------------------------------


def scen_basic(rng):
    setup, n, e = _make_t(rng)
    setup += _make_side("u", rng)
    qs = [
        "SELECT count(*), sum(k.b), count(k.b), "
        "bool_and((r.b IS NULL) = (k.b IS NULL)) "
        "FROM t r JOIN t k ON r.id = k.id",
        "SELECT count(*), sum(k.c), count(DISTINCT k.g) "
        "FROM t r JOIN t k ON r.a = k.a WHERE r.b < 2 AND k.g IS NOT NULL",
        "SELECT count(*), sum(a3.y) "
        "FROM t a1 JOIN t a2 ON a1.id = a2.id JOIN t a3 ON a2.id = a3.id "
        "JOIN u ON u.x = a1.g WHERE a3.b IS NOT NULL",
        "SELECT a.g AS g1, c.y AS g2, count(*) "
        "FROM t a JOIN t b ON a.id = b.id AND a.y = b.y JOIN t c ON c.id = b.id "
        "GROUP BY GROUPING SETS ((1), (2), ()) " + _order_all(3),
    ]
    return setup, qs


def scen_image_equality(rng):
    setup, n, e = _make_t(rng)
    qs = [
        "SELECT count(*), sum(r.c + k.c), bool_and(r.c = k.c) "
        "FROM t r JOIN t k ON r.id = k.id WHERE k.c = 1.0",
        "SELECT count(*), count(DISTINCT k.id) "
        "FROM t r JOIN t k ON r.c = k.c AND r.id = k.id WHERE r.c IS NOT NULL",
        "SELECT count(*), count(k.b) "
        "FROM t r JOIN t k ON r.id = k.id AND r.b = k.b",
        "SELECT DISTINCT k.g, k.y FROM t r JOIN t k ON r.id = k.id "
        "WHERE k.g IS NOT NULL " + _order_all(2),
    ]
    return setup, qs


def scen_degenerate(rng):
    setup, n, e = _make_t(rng)
    setup.insert(3, "CREATE UNIQUE INDEX t_a_part ON t (a) WHERE g > 0")
    const = rng.choice([str(n // 2), e[0] if e else "0", "100"])
    qs = [
        f"SELECT count(*), sum(r.b), sum(k.b) FROM t r, t k "
        f"WHERE r.a = {const} AND k.a = {const}",
        f"SELECT count(*) FROM t r JOIN t k ON r.g = k.g "
        f"WHERE r.a = {const} AND k.a = {const} AND r.a = k.a",
        "SELECT count(*), sum(k.id) FROM t r JOIN t k ON r.a = k.a WHERE k.g > 0",
        "SELECT count(*), sum(r.id) FROM t r JOIN t k ON r.a = k.a WHERE r.g > 0",
    ]
    return setup, qs


def scen_hoist(rng):
    setup, n, e = _make_t(rng)
    setup += _make_side("u", rng)
    setup += _make_side("w", rng)
    qs = [
        "SELECT count(*), sum(k.b) "
        "FROM (t r JOIN u ON r.g = u.x AND r.b > 0) JOIN t k ON r.id = k.id",
        "SELECT count(*), sum(k.y) "
        "FROM ((t r JOIN u ON r.g = u.x) JOIN w ON r.y = w.x AND w.z < 2) "
        "JOIN t k ON r.id = k.id WHERE k.b IS NOT NULL",
        "SELECT count(*), count(w.z), sum(k.c) "
        "FROM (t r JOIN t k ON r.id = k.id AND r.a = k.a) "
        "LEFT JOIN w ON w.x = k.g AND w.z = r.b",
        "SELECT count(*) "
        "FROM (t r JOIN u ON u.x = r.g) JOIN t k ON r.id = k.id "
        "WHERE r.b = k.b AND r.y >= 0",
    ]
    return setup, qs


def scen_lateral(rng):
    setup, n, e = _make_t(rng)
    setup += _make_side("u", rng)
    setup += _make_side("w", rng)
    qs = [
        # hoist from inside the nullable side: lateral's lowest OJ contains r,
        # so it pulls up and w.w=r.y gets hoisted out of (u JOIN w) into the LJ ON
        "SELECT count(*), count(s.z) "
        "FROM t r JOIN t k ON r.id = k.id "
        "LEFT JOIN (u JOIN LATERAL (SELECT w.z FROM w WHERE w.w = r.y) s ON true) "
        "ON u.x = k.g",
        "SELECT count(*), count(s.z) "
        "FROM t r JOIN t k ON r.id = k.id "
        "LEFT JOIN LATERAL (SELECT u.z FROM u JOIN w ON w.x = u.x AND w.w = r.y) s "
        "ON true",
        "SELECT count(*), sum(k.b) "
        "FROM t r JOIN t k ON r.id = k.id, "
        "LATERAL (SELECT u.z FROM u WHERE u.x = r.g) s "
        "WHERE s.z IS NOT NULL OR k.b IS NULL",
        "SELECT count(*), count(s.c1) "
        "FROM t r JOIN t k ON r.id = k.id "
        "LEFT JOIN LATERAL (SELECT (r.b + k.b) AS c1 FROM u WHERE u.x = r.g) s ON true",
    ]
    return setup, qs


def scen_phv(rng):
    setup, n, e = _make_t(rng)
    setup += [
        "CREATE TABLE big (m int, p int)",
        f"INSERT INTO big SELECT i, i % 3 FROM generate_series(1, {rng.choice([500, 2000])}) i",
        "INSERT INTO big VALUES (-1, 9), (-2, 9), (-3, 9)",
        "ANALYZE big",
    ]
    qs = [
        "SELECT count(*), count(s.cb), count(s.ra), sum(s.cb) FROM big "
        "LEFT JOIN (SELECT k.id AS id, COALESCE(k.b, -1) AS cb, (r.b IS NULL) AS ra "
        "FROM t r JOIN t k ON r.id = k.id) s ON s.id = big.m",
        "SELECT big.p AS g1, count(s.v) AS c "
        "FROM big LEFT JOIN "
        "(SELECT k.id AS id, CASE WHEN k.b IS NULL THEN r.y ELSE k.b END AS v "
        " FROM t r JOIN t k ON r.id = k.id) s ON s.id = big.m "
        "GROUP BY 1 " + _order_all(2),
        "SELECT count(*) FROM big LEFT JOIN "
        "(SELECT k.id AS id, COALESCE(r.c, k.c, 0) AS cc "
        " FROM t r JOIN t k ON r.a = k.a) s ON s.id = big.m "
        "WHERE s.cc IS NULL OR s.cc >= 0",
    ]
    return setup, qs


def scen_semijoin(rng):
    setup, n, e = _make_t(rng)
    setup += _make_side("u", rng)
    qs = [
        "SELECT a.g AS g1, count(*) AS c FROM t a "
        "WHERE a.id IN (SELECT b.id FROM t b WHERE b.b IS NULL OR b.y < 2) "
        "GROUP BY 1 " + _order_all(2),
        "SELECT count(*), sum(a.c) FROM t a "
        "WHERE EXISTS (SELECT 1 FROM t b WHERE b.id = a.id AND b.g IS NOT NULL)",
        "SELECT count(*), count(u.z) FROM t a "
        "LEFT JOIN u ON u.x = a.g "
        "WHERE a.id IN (SELECT c.id FROM t c WHERE c.y >= 0)",
        "SELECT k.id, k.b FROM t r JOIN t k ON r.id = k.id "
        "WHERE k.g = 1 " + _order_all(2) + " FOR UPDATE",
    ]
    return setup, qs


def scen_nulls_not_distinct(rng):
    setup, n, e = _make_t(rng, with_a_unique=True, nulls_not_distinct=True)
    setup.insert(-1, f"UPDATE t SET a = NULL WHERE id = {n + 101}")
    qs = [
        "SELECT count(*), count(k.a), sum(k.b) "
        "FROM t r JOIN t k ON r.a = k.a",
        "SELECT count(*) FROM t r JOIN t k ON r.a = k.a WHERE k.a IS NOT NULL",
        "SELECT count(*), bool_and((r.a IS NULL) = (k.a IS NULL)) "
        "FROM t r JOIN t k ON r.id = k.id",
    ]
    return setup, qs


_SCENARIOS = [
    scen_basic,
    scen_image_equality,
    scen_degenerate,
    scen_hoist,
    scen_hoist,          # weight the genuinely-new jointree-surgery code more
    scen_lateral,
    scen_lateral,
    scen_phv,
    scen_semijoin,
    scen_nulls_not_distinct,
]


def generate(rng):
    scen = rng.choice(_SCENARIOS)
    setup, queries = scen(rng)
    if len(queries) > 2 and rng.random() < 0.35:
        keep = rng.randint(2, len(queries))
        queries = queries[:keep]
    return {"setup": setup, "queries": queries}

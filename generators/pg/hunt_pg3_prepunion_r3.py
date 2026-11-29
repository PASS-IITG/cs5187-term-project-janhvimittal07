import random

META = {
    "name": "hunt_pg3_prepunion_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "Set-op children whose output column type or collation differs from the parent set-op "
        "(int/smallint/bigint/numeric mixes, text/varchar/char(3) mixes, one arm with explicit COLLATE \"C\") "
        "get non-trivial child tlists (coerce_to_common_type / RelabelType) and are not merged by "
        "plan_union_children, so recurse_set_operations takes the projection branch (apply_projection_to_path "
        "on regular paths, create_projection_path on partial paths). generate_setop_child_grouplist only "
        "compares types, not collations, so a child sorted for its own setop_pathkeys in the default "
        "collation may be fed to build_setop_child_paths / add_setop_child_rel_equivalences / "
        "convert_subquery_pathkeys and end up as a MergeAppend+Unique or sorted SetOp input that is ordered "
        "under the wrong collation (non-ASCII text where C and C.UTF-8 order differ), giving duplicates or "
        "missed INTERSECT/EXCEPT matches. Dummy children (const false, IS NULL on NOT NULL columns, fully "
        "pruned partitions) next to a single surviving child, EXCEPT ALL with a dummy right side "
        "(single-child Append removed in setrefs), INTERSECT input swapping and the new "
        "create_setop_pathtarget are reached by the same queries."
    ),
    "preconditions": (
        "Non-recursive and recursive UNION/INTERSECT/EXCEPT [ALL] trees of depth 1-3 with parenthesized leaves "
        "that have ORDER BY / GROUP BY / DISTINCT / DISTINCT ON / aggregates / window functions / GROUPING SETS / "
        "outer joins / semijoins / VALUES / generate_series / provably-empty leaves; leaf output types differ "
        "(coercions) and collation modes none / all-C / mixed (only the top-right arm COLLATE \"C\"); indexed "
        "tables with thousands of rows so sorted child paths and parallel paths exist; wrappers push WHERE "
        "predicates on outer-join-nullable / NULL-bearing columns into setop subqueries."
    ),
    "description": "Mixed-type/mixed-collation nested set ops with dummy arms, sorted children and count-based self-checks",
}

TXT1 = ["a", "B", "é", "Z", "ǅ", "ß", "", "ab", "b", "A"]
TXT2 = ["B", "a", "Ä", "z", "ǆ", "é", "ab", "AB"]
TXT3 = ["a", "B", "é", "ab", "abc", "Z", "b"]

OPS = ["UNION", "UNION ALL", "INTERSECT", "INTERSECT ALL", "EXCEPT", "EXCEPT ALL"]
KS = [-1, 0, 3, 10, 40, 96, 200]


def _arr(vals):
    return "ARRAY[" + ", ".join("'" + v + "'" for v in vals) + "]"


def _parse_int(lit):
    s = str(lit).strip()
    core = s.split("::")[0].strip().strip("'").strip()
    body = core[1:] if core.startswith("-") else core
    if body.isdigit():
        return int(core)
    return None


def _int_edges(key, lo, hi):
    out = []
    try:
        lits = EDGES.get(key, ())
    except Exception:
        lits = ()
    for lit in lits:
        v = _parse_int(lit)
        if v is not None and lo <= v <= hi and v not in out:
            out.append(v)
    return out


def _text_edges():
    out = []
    try:
        lits = EDGES.get("TEXT", ())
    except Exception:
        lits = ()
    for lit in lits:
        s = str(lit).strip()
        if (s.startswith("'") or s.startswith("E'")) and s.endswith("'") and len(s) < 120:
            out.append(s)
    return out


def _coll(b, coll):
    if coll:
        return "(" + b + ') COLLATE "C"'
    return b


def leaf_pred(rng):
    k = rng.choice(KS)
    return rng.choice([
        "true",
        "x.a IS NOT NULL",
        "x.a IS NULL",
        f"x.a > {k}",
        f"coalesce(x.a, 0) < {k}",
        "x.b IS DISTINCT FROM 'a1'",
        "NOT (x.b LIKE 'a%')",
        "x.c IN (1, 2, 3)",
        f"CASE WHEN x.c > 3 THEN x.a < {k} ELSE x.b IS NOT NULL END",
        "x.a NOT IN (SELECT y.a FROM t3 y WHERE y.a IS NOT NULL AND y.c = 1)",
        "EXISTS (SELECT 1 FROM t3 y WHERE y.a = x.a)",
        f"x.c <> {rng.randint(0, 6)}",
        "(x.b >= 'b' OR x.a < 3)",
        f"x.a BETWEEN {k} AND {k + 25}",
    ])


def leaf(rng, coll, allow_limit):
    tbl = rng.choice(["t1", "t1", "t2", "t2", "t3", "te", "pt"])
    a = rng.choice(["x.a", "x.a", "x.n", "x.c", "(x.a % 5)", "coalesce(x.a, -1)", "NULL::int", "7"])
    b = rng.choice(["x.b", "x.b", "lower(x.b)", "coalesce(x.b, '~')", "CASE WHEN x.a > 20 THEN x.b END",
                    "NULL::text", "'k'", "upper(x.b)"])
    bb = _coll(b, coll)
    p = leaf_pred(rng)
    k = rng.choice([3, 10, 50, 400])
    shapes = ["plain", "plain", "ordered", "group", "distinct", "agg", "window", "distinct_on",
              "gsets", "join", "join", "values", "gs", "dummy", "dummy", "semi"]
    if allow_limit:
        shapes += ["limit", "limit"]
    shape = rng.choice(shapes)
    if shape == "plain":
        return f"(SELECT {a} AS a, {bb} AS b FROM {tbl} x WHERE {p})"
    if shape == "ordered":
        ob = rng.choice(["1, 2", "2, 1", "1 DESC NULLS LAST, 2", "2 DESC", "1"])
        return f"(SELECT {a} AS a, {bb} AS b FROM {tbl} x WHERE {p} ORDER BY {ob})"
    if shape == "limit":
        return f"(SELECT {a} AS a, {bb} AS b FROM {tbl} x WHERE {p} ORDER BY x.id LIMIT {k})"
    if shape == "group":
        hv = rng.choice(["", " HAVING count(*) > 1", " HAVING count(*) < 3"])
        return f"(SELECT {a} AS a, {bb} AS b FROM {tbl} x WHERE {p} GROUP BY 1, 2{hv})"
    if shape == "distinct":
        return f"(SELECT DISTINCT {a} AS a, {bb} AS b FROM {tbl} x WHERE {p})"
    if shape == "agg":
        if b == "'k'":
            b = "x.b"
        mb = _coll(f"max({b})", coll)
        return f"(SELECT {a} AS a, {mb} AS b FROM {tbl} x WHERE {p} GROUP BY 1)"
    if shape == "window":
        return (f"(SELECT w.a, w.b FROM (SELECT {a} AS a, {bb} AS b, row_number() OVER "
                f"(PARTITION BY x.c ORDER BY x.id) AS rn FROM {tbl} x WHERE {p}) w WHERE w.rn <= {rng.choice([1, 3, 20])})")
    if shape == "distinct_on":
        return f"(SELECT DISTINCT ON (x.c) {a} AS a, {bb} AS b FROM {tbl} x WHERE {p} ORDER BY x.c, x.id)"
    if shape == "gsets":
        xb = _coll("x.b", coll)
        gs = rng.choice(["(x.a), (x.b), (x.a, x.b)", "(x.a, x.b), ()", "(x.b), ()"])
        return f"(SELECT x.a AS a, {xb} AS b FROM {tbl} x WHERE {p} GROUP BY GROUPING SETS ({gs}))"
    if shape == "join":
        o = rng.choice(["t1", "t2", "pt"])
        jt = rng.choice(["LEFT", "LEFT", "RIGHT", "FULL", "INNER"])
        ja = rng.choice(["o.a", "coalesce(o.a, i.a)", "i.a", "o.n"])
        jb = _coll(rng.choice(["i.b", "coalesce(i.b, o.b)", "o.b", "lower(i.b)"]), coll)
        jp = rng.choice(["i.c IS NULL", "i.a IS NOT NULL", "o.a IS NULL", "coalesce(i.b, 'zz') <> 'a'",
                         "i.c IS DISTINCT FROM 2", "true", "NOT (i.c = 1)", "(o.c = 1 OR i.c IS NULL)"])
        return f"(SELECT {ja} AS a, {jb} AS b FROM {o} o {jt} JOIN t3 i ON o.a = i.a WHERE {jp})"
    if shape == "values":
        vb = _coll("v.b", coll)
        kk = rng.choice(KS)
        return (f"(SELECT v.a AS a, {vb} AS b FROM (VALUES (1, 'a'), (NULL, 'B'), (5, NULL), (1, 'a'), "
                f"({kk}, 'é'), (NULL, NULL)) v(a, b))")
    if shape == "gs":
        gb = _coll(rng.choice(["(g % 7)::text", "chr(97 + g % 5)", "CASE WHEN g % 4 = 0 THEN NULL ELSE 'a' || (g % 3)::text END"]), coll)
        return f"(SELECT g AS a, {gb} AS b FROM generate_series(1, {k}) g)"
    if shape == "dummy":
        if tbl == "pt":
            dp = rng.choice(["x.a < 0", "x.c IS NULL", "false"])
        else:
            dp = rng.choice(["false", "x.c IS NULL", "1 = 0", "x.c IS NULL AND x.a > 0", "x.c IS NULL OR false"])
        return f"(SELECT {a} AS a, {bb} AS b FROM {tbl} x WHERE {dp})"
    # semi
    sp = rng.choice(["x.a IN (SELECT y.a FROM t3 y WHERE y.c <> 3)",
                     "NOT EXISTS (SELECT 1 FROM t3 y WHERE y.a = x.a AND y.b IS NOT NULL)",
                     "x.a = ANY (SELECT y.a FROM t2 y WHERE y.c = 1)"])
    return f"(SELECT {a} AS a, {bb} AS b FROM {tbl} x WHERE {sp})"


def tree(rng, depth, coll, allow_limit):
    if depth <= 0 or rng.random() < 0.3:
        return leaf(rng, coll, allow_limit)
    op = rng.choice(OPS)
    return f"({tree(rng, depth - 1, coll, allow_limit)} {op} {tree(rng, depth - 1, coll, allow_limit)})"


def top(rng, mode, allow_limit):
    depth = rng.choice([1, 1, 2, 2, 3])
    op = rng.choice(OPS)
    if mode == "mixed":
        L = tree(rng, depth, False, allow_limit)
        R = leaf(rng, True, allow_limit)
    elif mode == "allc":
        L = tree(rng, depth, True, allow_limit)
        R = tree(rng, depth - 1, True, allow_limit)
    else:
        L = tree(rng, depth, False, allow_limit)
        R = tree(rng, depth - 1, False, allow_limit)
    return L, R, op, f"({L} {op} {R})"


def spred(rng, s, edges):
    k = rng.choice(KS)
    e = rng.choice(edges) if edges else 0
    return rng.choice([
        f"{s}.a IS NULL",
        f"{s}.a IS NOT NULL AND {s}.a < {k}",
        f"coalesce({s}.a, {k}) >= {k}",
        f"{s}.a IS DISTINCT FROM {k}",
        f"NOT ({s}.a > {k})",
        f"{s}.b IS NULL",
        f"{s}.b IS DISTINCT FROM 'a'",
        f"({s}.b < 'b' OR {s}.b IS NULL)",
        f"{s}.b LIKE 'a%'",
        f"CASE WHEN {s}.a IS NULL THEN {s}.b IS NOT NULL ELSE {s}.a > {k} END",
        f"{s}.a IN (SELECT t3.a FROM t3 WHERE t3.c < 4)",
        f"{s}.a NOT IN (SELECT t3.a FROM t3 WHERE t3.a IS NOT NULL AND t3.c = 2)",
        f"EXISTS (SELECT 1 FROM t3 WHERE t3.a = {s}.a AND t3.c <> 1)",
        f"NOT EXISTS (SELECT 1 FROM t2 WHERE t2.a = {s}.a)",
        f"{s}.a = {e}",
        f"coalesce({s}.b, 'zz') > 'Z'",
        f"{s}.a BETWEEN {k} AND {k + 30}",
        f"NOT ({s}.b IS NOT DISTINCT FROM 'é1') AND {s}.a IS NOT NULL",
    ])


def equiv(L, R, op):
    g = (f"(SELECT u.a, u.b, sum(u.l) AS sl, sum(u.r) AS sr FROM ("
         f"(SELECT x.a, x.b COLLATE \"C\" AS b, 1 AS l, 0 AS r FROM {L} x) UNION ALL "
         f"(SELECT y.a, y.b COLLATE \"C\", 0, 1 FROM {R} y)) u GROUP BY u.a, u.b) g")
    if op == "UNION":
        return f"SELECT g.a, g.b FROM {g}"
    if op == "UNION ALL":
        return f"SELECT g.a, g.b FROM {g}, generate_series(1, g.sl + g.sr) z"
    if op == "INTERSECT":
        return f"SELECT g.a, g.b FROM {g} WHERE g.sl > 0 AND g.sr > 0"
    if op == "INTERSECT ALL":
        return f"SELECT g.a, g.b FROM {g}, generate_series(1, least(g.sl, g.sr)) z"
    if op == "EXCEPT":
        return f"SELECT g.a, g.b FROM {g} WHERE g.sl > 0 AND g.sr = 0"
    return f"SELECT g.a, g.b FROM {g}, generate_series(1, g.sl - g.sr) z"


def selfcheck(Q, E):
    qa = f"SELECT q.a, q.b COLLATE \"C\" AS b FROM ({Q}) q"
    ea = f"SELECT e.a, e.b COLLATE \"C\" AS b FROM ({E}) e"
    return f"SELECT * FROM (({qa} EXCEPT ALL {ea}) UNION ALL ({ea} EXCEPT ALL {qa})) zz"


def wrapper(rng, T, mode, edges):
    p = spred(rng, "s", edges)
    oc = 'o.b COLLATE "C"'
    kind = rng.choice(["where", "agg", "join", "in", "notin", "exists", "scalar", "window", "distinct", "cte"])
    if kind == "where":
        return f"SELECT s.a, s.b FROM {T} s WHERE {p}"
    if kind == "agg":
        return f"SELECT s.a, count(*) AS n, count(s.b) AS nb FROM {T} s WHERE {p} GROUP BY s.a"
    if kind == "join":
        return f"SELECT s.a, s.b, t3.id FROM {T} s LEFT JOIN t3 ON s.a = t3.a WHERE {p}"
    if kind == "in":
        return f"SELECT o.id, o.a, o.b FROM t3 o WHERE (o.a, {oc}) IN (SELECT s.a, s.b FROM {T} s WHERE {p})"
    if kind == "notin":
        return f"SELECT o.id, o.a FROM t3 o WHERE o.a NOT IN (SELECT s.a FROM {T} s WHERE {p})"
    if kind == "exists":
        return (f"SELECT o.id, o.a FROM t3 o WHERE EXISTS (SELECT 1 FROM {T} s WHERE s.a = o.a "
                f"AND s.b IS NOT DISTINCT FROM {oc}) OR o.c = 5")
    if kind == "scalar":
        return f"SELECT o.id, (SELECT count(*) FROM {T} s WHERE s.a = o.a AND {p}) AS cnt FROM t3 o"
    if kind == "window":
        return f"SELECT s.a, s.b, count(*) OVER (PARTITION BY s.a) AS w FROM {T} s WHERE {p}"
    if kind == "distinct":
        return f"SELECT DISTINCT s.b FROM {T} s WHERE {p}"
    mat = rng.choice(["MATERIALIZED", "NOT MATERIALIZED", ""])
    return f"WITH s AS {mat} {T} SELECT s.a, s.b FROM s WHERE {p}"


def lateral_q(rng, mode, edges):
    op = rng.choice(OPS)
    lb = _coll("x.b", mode == "allc")
    rb = _coll("y.b", mode in ("allc", "mixed"))
    p = spred(rng, "l", edges)
    lt = rng.choice(["t1", "pt", "te"])
    return (f"SELECT o.id, l.a, l.b FROM t3 o, LATERAL ((SELECT x.a AS a, {lb} AS b FROM {lt} x WHERE x.a = o.a) "
            f"{op} (SELECT y.a, {rb} FROM t2 y WHERE y.a = o.a + 1 OR (y.c = o.c AND y.a < 5))) l WHERE {p}")


def recursive_q(rng, edges):
    u = rng.choice(["UNION", "UNION ALL"])
    step = rng.choice([1, 3, 7])
    n = rng.choice([2, 4, 6])
    k = rng.choice([0, 3, 5])
    return (f"WITH RECURSIVE r(a, d) AS (SELECT (x.a % 10)::int, 0 FROM t3 x WHERE x.a IS NOT NULL "
            f"{u} SELECT (r.a + {step}) % 10, r.d + 1 FROM r WHERE r.d < {n}) "
            f"SELECT r.a, r.d FROM r WHERE r.a IS DISTINCT FROM {k}")


def generate(rng):
    n1 = rng.choice([2000, 5000])
    n2 = rng.choice([300, 3000])
    n3 = rng.choice([30, 60])
    b1 = (f"CASE WHEN g % 13 = 0 THEN NULL ELSE ({_arr(TXT1)})[1 + g % 10] || "
          f"CASE WHEN g % 3 = 0 THEN '' ELSE (g % 4)::text END END")
    b2 = f"CASE WHEN g % 17 = 0 THEN NULL ELSE ({_arr(TXT2)})[1 + g % 8] || (g % 3)::text END"
    b3 = f"CASE WHEN g % 9 = 0 THEN NULL ELSE ({_arr(TXT3)})[1 + g % 7] END"
    bp = f"CASE WHEN g % 7 = 0 THEN NULL ELSE ({_arr(TXT1)})[1 + g % 10] END"
    setup = [
        "CREATE TABLE t1 (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric)",
        f"INSERT INTO t1 SELECT g, CASE WHEN g % 11 = 0 THEN NULL ELSE g % 97 END, {b1}, g % 7, (g % 50)::numeric "
        f"FROM generate_series(1, {n1}) g",
        "INSERT INTO t1 SELECT id + 50000, a, b, c, n FROM t1 WHERE id <= 40",
        "CREATE TABLE t2 (id int PRIMARY KEY, a bigint, b varchar(8), c int NOT NULL, n numeric(12,0))",
        f"INSERT INTO t2 SELECT g, CASE WHEN g % 19 = 0 THEN NULL ELSE (g % 120) - 10 END, {b2}, g % 5, "
        f"(g % 40)::numeric FROM generate_series(1, {n2}) g",
        "CREATE TABLE t3 (id int PRIMARY KEY, a smallint UNIQUE, b char(3), c int NOT NULL, n numeric)",
        f"INSERT INTO t3 SELECT g, CASE WHEN g % 10 = 0 THEN NULL ELSE g - 5 END, {b3}, g % 6, g::numeric "
        f"FROM generate_series(1, {n3}) g",
        "CREATE TABLE te (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric)",
        "CREATE TABLE pt (id int, a int NOT NULL, b text, c int NOT NULL, n numeric) PARTITION BY RANGE (a)",
        "CREATE TABLE pt1 PARTITION OF pt FOR VALUES FROM (0) TO (1000)",
        "CREATE TABLE pt2 PARTITION OF pt FOR VALUES FROM (1000) TO (2000)",
        f"INSERT INTO pt SELECT g, g % 2000, {bp}, g % 5, (g % 30)::numeric FROM generate_series(1, 3000) g",
    ]
    ie = _int_edges("INTEGER", -2147483648, 2147483647)
    for i, v in enumerate(ie[:4]):
        setup.append(f"INSERT INTO t1 VALUES ({100000 + i}, {v}, 'é{i}', {i % 7}, NULL)")
    be = _int_edges("BIGINT", -9223372036854775808, 9223372036854775807)
    for i, v in enumerate(be[:4]):
        setup.append(f"INSERT INTO t2 VALUES ({100000 + i}, {v}, 'Z{i}', {i % 5}, NULL)")
    se = [v for v in _int_edges("SMALLINT", -32768, 32767) if v < -5 or v > n3]
    for i, v in enumerate(se[:3]):
        setup.append(f"INSERT INTO t3 VALUES ({1000 + i}, {v}, 'ab', {i % 6}, NULL)")
    te_lits = _text_edges()
    rng.shuffle(te_lits)
    for i, lit in enumerate(te_lits[:3]):
        setup.append(f"INSERT INTO t1 VALUES ({200000 + i}, {i}, {lit}, 1, 1)")
    setup += [
        "CREATE INDEX t1_ab ON t1 (a, b)",
        "CREATE INDEX t1_b ON t1 (b)",
        "CREATE INDEX t2_a ON t2 (a)",
        "CREATE INDEX t2_ba ON t2 (b, a)",
        "CREATE INDEX pt_a ON pt (a)",
        "ANALYZE t1", "ANALYZE t2", "ANALYZE t3", "ANALYZE te", "ANALYZE pt",
    ]

    edges = [0, 1, 96] + ie[:3] + be[:2]
    mode = rng.choice(["none", "none", "allc", "mixed", "mixed"])
    L, R, op, T = top(rng, mode, False)

    q1 = rng.choice([T, T, f"{T} ORDER BY 1, 2", f"SELECT s.a, s.b FROM {T} s"])
    q2 = f"SELECT s.a, s.b FROM {T} s WHERE {spred(rng, 's', edges)}"
    L2, R2, op2, T2 = top(rng, mode, False)
    q3 = wrapper(rng, rng.choice([T, T2]), mode, edges)
    queries = [q1, q2, q3]
    queries.append({"sql": selfcheck(T, equiv(L, R, op)), "expect_empty": True})

    extra = rng.choice(["swap", "check2", "lateral", "recursive", "limit"])
    if extra == "swap" and op in ("UNION", "UNION ALL", "INTERSECT", "INTERSECT ALL"):
        queries.append({"sql": selfcheck(T, f"({R} {op} {L})"), "expect_empty": True})
    elif extra in ("check2", "swap"):
        queries.append({"sql": selfcheck(T2, equiv(L2, R2, op2)), "expect_empty": True})
    elif extra == "lateral":
        queries.append(lateral_q(rng, mode, edges))
    elif extra == "recursive":
        queries.append(recursive_q(rng, edges))
    else:
        L3, R3, op3, T3 = top(rng, mode, True)
        queries.append({"sql": selfcheck(T3, equiv(L3, R3, op3)), "expect_empty": True})
    if rng.random() < 0.5:
        L4, R4, op4, T4 = top(rng, mode, True)
        queries.append(rng.choice([
            f"SELECT s.a, s.b FROM {T4} s ORDER BY s.a NULLS FIRST, s.b NULLS FIRST LIMIT {rng.choice([5, 20, 100])}",
            lateral_q(rng, mode, edges),
            wrapper(rng, T4, mode, edges),
        ]))
    return {"setup": setup, "queries": queries}

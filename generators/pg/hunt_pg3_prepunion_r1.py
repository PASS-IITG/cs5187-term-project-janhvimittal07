import random

META = {
    "name": "hunt_pg3_prepunion_r1",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "PG19 reworked how set-op children feed sorted paths and dummy rels into prepunion.c: "
        "build_setop_child_paths sorts / incrementally sorts child paths by subroot->setop_pathkeys, "
        "generate_union_paths builds MergeAppend+Unique from per-child ordered paths, generate_nonunion_paths "
        "reuses presorted child paths for sorted SetOp, and dummy inputs short-circuit INTERSECT / EXCEPT "
        "(EXCEPT ALL with dummy RHS becomes a single-child Append over the varno-0 tlist). "
        "generate_setop_child_grouplist only checks column TYPES against the setop, never COLLATIONS, so a "
        "child with default-collation text under a setop whose column collation is \"C\" (explicit, or implicit "
        "non-default which beats default) may produce child paths sorted in the wrong collation that are then "
        "accepted as sorted for MergeAppend/Unique or sorted SetOp, giving duplicate or missing rows. Further, the "
        "dummy short-cuts and Result projections (L304 relabel/coercion over dummy or single-child Appends, nested "
        "setops with different colTypes/colCollations) are neighbours of recent fixes (dummy UNION tlist, dummy "
        "AppendPath pathkeys) and may produce wrong tlists, pathkey errors or wrong results. A btree-only type "
        "(money) forces the sort-based paths since hashing is impossible."
    ),
    "preconditions": (
        "Non-recursive and recursive UNION/INTERSECT/EXCEPT [ALL] trees of depth 1-3; children with presorted "
        "paths (index on (a,s), ORDER BY, GROUP BY) so setop_pathkeys/incremental sort/MergeAppend apply; "
        "children mixing int/bigint and text/varchar/COLLATE \"C\" so coercion/relabel projections and "
        "non-trivial tlists appear; dummy children (WHERE false, PK IS NULL), empty tables; money column to "
        "force can_hash=false; WHERE over the setop output pushed into children."
    ),
    "description": "random set-op trees with type/collation mixing, dummy inputs, presorted children and a GROUP BY multiplicity self-check",
}

TEXT_POOL = ["a", "B", "b", "A", "ab", "aB", "Ab", "_x", " a", "Z", "", "k", "a b", "ba"]


def _lit_list(key, fallback):
    try:
        v = EDGES[key]
        if v:
            return list(v)
    except Exception:
        pass
    return fallback


def generate(rng):
    ints = _lit_list("INTEGER", ["2147483647", "-2147483648", "0"])
    bigs = _lit_list("BIGINT", ["9223372036854775807", "-9223372036854775808", "0"])
    texts = _lit_list("TEXT", ["''", "'zz'"])

    n2 = rng.choice([0, 25, 300, 2000])
    n3 = rng.choice([0, 0, 6, 40])
    money_mode = rng.random() < 0.25
    pool_sql = "ARRAY[" + ", ".join("'" + s + "'" for s in TEXT_POOL) + "]::text[]"
    plen = len(TEXT_POOL)

    setup = [
        "CREATE TABLE t1 (id int PRIMARY KEY, a int, b bigint NOT NULL, s text, c text COLLATE \"C\")",
        "CREATE TABLE t2 (id int PRIMARY KEY, a int, b bigint, s text, c text COLLATE \"C\")",
        "CREATE TABLE t3 (id int PRIMARY KEY, a int, b bigint, s text, c text COLLATE \"C\")",
        "INSERT INTO t1 SELECT i, CASE WHEN i % 13 = 0 THEN NULL ELSE i % 97 END, (i % 50)::bigint, "
        f"CASE WHEN i % 17 = 0 THEN NULL ELSE ({pool_sql})[1 + i % {plen}] END, "
        f"CASE WHEN i % 19 = 0 THEN NULL ELSE ({pool_sql})[1 + (i * 7) % {plen}] END "
        "FROM generate_series(1, 5000) i",
    ]
    if n2:
        setup.append(
            "INSERT INTO t2 SELECT i, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 31 END, "
            "CASE WHEN i % 11 = 0 THEN NULL ELSE (i % 17)::bigint END, "
            f"({pool_sql})[1 + (i * 3) % {plen}], "
            f"CASE WHEN i % 5 = 0 THEN NULL ELSE ({pool_sql})[1 + (i * 3) % {plen}] END "
            f"FROM generate_series(1, {n2}) i"
        )
    if n3:
        setup.append(
            "INSERT INTO t3 SELECT i, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 9 END, (i % 5)::bigint, "
            f"({pool_sql})[1 + (i * 5) % {plen}], ({pool_sql})[1 + i % {plen}] "
            f"FROM generate_series(1, {n3}) i"
        )
    # edge rows (duplicated across t1/t2 on purpose)
    m = max(len(ints), len(bigs), len(texts))
    rows1, rows2 = [], []
    for k in range(m):
        il = ints[k % len(ints)]
        bl = bigs[k % len(bigs)]
        tl = texts[k % len(texts)]
        rows1.append(f"({100001 + k}, ({il})::int, COALESCE(({bl})::bigint, 0), ({tl})::text, ({tl})::text)")
        rows2.append(f"({100001 + k}, ({il})::int, ({bl})::bigint, ({tl})::text, ({tl})::text)")
    setup.append("INSERT INTO t1 VALUES " + ", ".join(rows1))
    if n2:
        setup.append("INSERT INTO t2 VALUES " + ", ".join(rows2))
    setup += [
        "CREATE INDEX t1_as ON t1 (a, s)",
        "CREATE INDEX t1_s ON t1 (s)",
        "CREATE INDEX t1_c ON t1 (c)",
        "CREATE INDEX t1_b ON t1 (b)",
        "CREATE INDEX t2_a ON t2 (a, c)",
        "CREATE INDEX t2_s ON t2 (s)",
        "ANALYZE t1",
        "ANALYZE t2",
        "ANALYZE t3",
    ]

    def kint():
        return rng.choice(["0", "1", "5", "30", "96", "-1", "(" + rng.choice(ints) + ")::int"])

    def ktext():
        return rng.choice(["'a'", "'B'", "'b'", "''", "'Z'", "(" + rng.choice(texts) + ")::text"])

    def pred_x(alias, has_y):
        x = alias
        opts = [
            f"{x}.a IS NULL", f"{x}.a IS NOT NULL", f"{x}.a > {kint()}", f"{x}.a <= {kint()}",
            f"{x}.b <> {kint()}", f"{x}.s IS DISTINCT FROM {ktext()}", f"{x}.s >= {ktext()}",
            f"NOT ({x}.a < {kint()})", f"COALESCE({x}.a, -1) = {kint()}",
            f"{x}.a NOT IN (SELECT z.a FROM t3 z WHERE z.a IS NOT NULL)",
            f"{x}.a IN (SELECT z.a FROM t3 z)",
            f"EXISTS (SELECT 1 FROM t3 z WHERE z.b = {x}.b)",
            f"NOT EXISTS (SELECT 1 FROM t3 z WHERE z.a = {x}.a)",
            f"{x}.b > ({rng.choice(bigs)})::bigint",
            f"CASE WHEN {x}.a > {kint()} THEN {x}.s IS NULL ELSE {x}.c > {ktext()} END",
            f"{x}.s = {x}.c", f"{x}.c < {ktext()}", f"{x}.s IS NOT DISTINCT FROM {x}.c",
        ]
        if has_y:
            opts += ["y.id IS NULL", "y.a IS NOT DISTINCT FROM x.a", f"COALESCE(y.b, -1) < {kint()}",
                     "(y.s IS NULL OR y.s <> x.s)", "y.c IS NOT NULL", f"NOT (y.a > {kint()})"]
        p = rng.choice(opts)
        if rng.random() < 0.35:
            p = f"({p}) {rng.choice(['AND', 'OR'])} ({rng.choice(opts)})"
        return p

    def c1_expr(cands):
        if money_mode:
            # bigint columns hold int8 limits: casting them to money would overflow
            cands = [c for c in cands if ".b" not in c]
            return f"({rng.choice(cands)})::money"
        return rng.choice(cands)

    def c2_cands(alias):
        x = alias
        return [f"{x}.s", f"{x}.c", f"{x}.s COLLATE \"C\"", f"lower({x}.s)", f"{x}.s::varchar(3)",
                f"{x}.c::varchar(4)", "'k'::text", "NULL::text", f"upper({x}.c)", f"{x}.s"]

    dummy_preds = ["false", "x.id IS NULL", "1 = 0", "NULL::boolean"]

    def leaf(allow_limit=False):
        shape = rng.choice(["simple", "simple", "join", "group", "distinct", "dummy", "dummy",
                            "nofrom", "ordered", "indexed", "gsets", "empty"]
                           + (["limit"] if allow_limit else []))
        tbl = rng.choice(["t1", "t1", "t2", "t3"])
        int_c = ["x.a", "x.b", "x.id", "x.a::bigint", "(x.a % 7)", "NULL::int", "5"]
        if shape == "simple":
            return (f"SELECT {c1_expr(int_c)} AS c1, {rng.choice(c2_cands('x'))} AS c2 "
                    f"FROM {tbl} x WHERE {pred_x('x', False)}")
        if shape == "join":
            jt = rng.choice(["LEFT JOIN", "LEFT JOIN", "JOIN"])
            if rng.random() < 0.5:
                frm = f"t2 x {jt} t1 y ON y.id = x.a"
            else:
                frm = f"t1 x {jt} t3 y ON y.a = x.a"
            c1 = c1_expr(["y.a", "y.b", "COALESCE(y.a, x.a)", "x.a", "y.id"])
            c2 = rng.choice(["y.s", "y.c", "COALESCE(y.s, x.s)", "x.c", "y.s COLLATE \"C\""])
            return f"SELECT {c1} AS c1, {c2} AS c2 FROM {frm} WHERE {pred_x('x', True)}"
        if shape == "group":
            g = rng.choice(["x.a", "(x.a % 5)"] if money_mode else ["x.a", "x.b", "(x.a % 5)"])
            agg = rng.choice(["max(x.s)", "min(x.c)", "max(lower(x.s))", "min(x.s COLLATE \"C\")"])
            hv = rng.choice(["", " HAVING count(*) > 1", " HAVING max(x.id) > 10"])
            c1 = f"({g})::money" if money_mode else g
            return f"SELECT {c1} AS c1, {agg} AS c2 FROM {tbl} x WHERE {pred_x('x', False)} GROUP BY {g}{hv}"
        if shape == "distinct":
            return (f"SELECT DISTINCT {c1_expr(int_c)} AS c1, {rng.choice(c2_cands('x'))} AS c2 "
                    f"FROM {tbl} x WHERE {pred_x('x', False)}")
        if shape == "dummy":
            return (f"SELECT {c1_expr(int_c)} AS c1, {rng.choice(c2_cands('x'))} AS c2 "
                    f"FROM {tbl} x WHERE {rng.choice(dummy_preds)}"
                    + (f" AND {pred_x('x', False)}" if rng.random() < 0.4 else ""))
        if shape == "nofrom":
            c1 = rng.choice(["5", "NULL::int", "(" + rng.choice(ints) + ")::int", "7::bigint"])
            if money_mode:
                c1 = "7::money" if "bigint" in c1 else f"({c1})::money"
            c2 = rng.choice(["ab", "B", "k"])
            return f"SELECT {c1} AS c1, '{c2}' AS c2"
        if shape == "ordered":
            c1 = "x.a::money" if money_mode else rng.choice(["x.a", "x.a", "x.b"])
            ob = "x.a" if "x.a" in c1 else "x.b"
            c2 = rng.choice(["x.s", "x.c", "x.s COLLATE \"C\"", "lower(x.s)"])
            return f"SELECT {c1} AS c1, {c2} AS c2 FROM {tbl} x WHERE {pred_x('x', False)} ORDER BY {ob}"
        if shape == "indexed":
            c1 = "x.a::money" if money_mode else "x.a"
            c2 = rng.choice(["x.s", "x.s", "x.s COLLATE \"C\"", "x.c"])
            return f"SELECT {c1} AS c1, {c2} AS c2 FROM t1 x WHERE x.a < {rng.choice(['3', '10', '50'])}"
        if shape == "gsets":
            c1 = "x.a::money" if money_mode else "x.a"
            return (f"SELECT {c1} AS c1, x.s AS c2 FROM {tbl} x WHERE {pred_x('x', False)} "
                    f"GROUP BY GROUPING SETS ((x.a), (x.s), (x.a, x.s))")
        if shape == "limit":
            t = rng.choice(["t1", "t2"])
            return (f"SELECT {c1_expr(['x.a', 'x.b', 'x.id'])} AS c1, {rng.choice(c2_cands('x'))} AS c2 "
                    f"FROM {t} x ORDER BY x.id LIMIT {rng.choice([1, 5, 50])}")
        # genuinely empty (or nearly) table, not provably dummy
        return (f"SELECT {c1_expr(int_c)} AS c1, {rng.choice(c2_cands('x'))} AS c2 "
                f"FROM {'t3' if n3 == 0 else 't2'} x WHERE {pred_x('x', False)}")

    OPS = ["UNION", "UNION ALL", "INTERSECT", "INTERSECT ALL", "EXCEPT", "EXCEPT ALL"]

    def tree(depth, allow_limit=False):
        if depth == 0 or rng.random() < 0.2:
            s = leaf(allow_limit)
            return ("(" + s + ")", ("leaf", s))
        op = rng.choice(OPS)
        ls, lt = tree(depth - 1, allow_limit)
        rs, rt = tree(depth - 1, allow_limit)
        return ("(" + ls + " " + op + " " + rs + ")", (op, lt, rt))

    def equiv(t):
        if t[0] == "leaf":
            return (f"SELECT (l.c1)::numeric AS c1, ((l.c2)::text) COLLATE \"C\" AS c2, count(*) AS n "
                    f"FROM ({t[1]}) l GROUP BY 1, 2")
        op, lt, rt = t
        nl = "COALESCE(sum(z.n) FILTER (WHERE z.sd = 1), 0)"
        nr = "COALESCE(sum(z.n) FILTER (WHERE z.sd = 2), 0)"
        if op == "UNION":
            e = f"CASE WHEN {nl} + {nr} > 0 THEN 1 ELSE 0 END"
        elif op == "UNION ALL":
            e = f"{nl} + {nr}"
        elif op == "INTERSECT":
            e = f"CASE WHEN {nl} > 0 AND {nr} > 0 THEN 1 ELSE 0 END"
        elif op == "INTERSECT ALL":
            e = f"LEAST({nl}, {nr})"
        elif op == "EXCEPT":
            e = f"CASE WHEN {nl} > 0 AND {nr} = 0 THEN 1 ELSE 0 END"
        else:
            e = f"GREATEST({nl} - {nr}, 0)"
        return (f"SELECT z.c1, z.c2, {e} AS n FROM (SELECT q1.c1, q1.c2, q1.n, 1 AS sd FROM ({equiv(lt)}) q1 "
                f"UNION ALL SELECT q2.c1, q2.c2, q2.n, 2 AS sd FROM ({equiv(rt)}) q2) z "
                f"GROUP BY z.c1, z.c2 HAVING {e} > 0")

    def outer_pred(safe):
        if money_mode:
            k = f"({rng.choice(['0', '1', '5', '30'])})::money"
            ins = ["u.c1 IS NULL", "u.c1 IS NOT NULL", f"COALESCE(u.c1, 0::money) < {k}", f"NOT (u.c1 = {k})",
                   "u.c1 IN (SELECT z.a::money FROM t3 z)",
                   "u.c1 NOT IN (SELECT z.a::money FROM t3 z WHERE z.a IS NOT NULL)"]
        else:
            k = kint()
            ins = ["u.c1 IS NULL", "u.c1 IS NOT NULL", f"COALESCE(u.c1, -1) < {k}", f"NOT (u.c1 = {k})",
                   "u.c1 IN (SELECT z.a FROM t3 z)",
                   "u.c1 NOT IN (SELECT z.a FROM t3 z WHERE z.a IS NOT NULL)",
                   "EXISTS (SELECT 1 FROM t3 z WHERE z.a = u.c1)",
                   f"u.c1 > ({rng.choice(bigs)})::bigint"]
        ins += ["u.c2 IS NULL", "u.c2 IS DISTINCT FROM 'B'", "u.c2 IS NOT DISTINCT FROM 'ab'", "true",
                "u.c2 = lower(u.c2)"]
        if not safe:
            ins += ["u.c2 > 'a'", "u.c2 < 'B'", "CASE WHEN u.c1 IS NULL THEN u.c2 IS NULL ELSE u.c2 >= 'a' END"]
        p = rng.choice(ins)
        if rng.random() < 0.3:
            p = f"({p}) {rng.choice(['AND', 'OR'])} ({rng.choice(ins)})"
        return p

    queries = []
    t1s, t1t = tree(rng.randint(1, 3))
    t2s, _ = tree(rng.randint(1, 3))
    t3s, _ = tree(rng.randint(1, 2))
    queries.append(f"SELECT u.c1, u.c2 FROM {t1s} u WHERE {outer_pred(False)}")
    queries.append(f"SELECT u.c1, u.c2 FROM {t2s} u WHERE {outer_pred(False)}")
    queries.append(f"SELECT u.c1, u.c2 FROM {t3s} u WHERE {outer_pred(False)}")

    # self-check: set-op tree vs GROUP BY multiplicity rewrite (collation-insensitive predicate)
    p = outer_pred(True)
    a_sql = f"SELECT (u.c1)::numeric AS c1, ((u.c2)::text) COLLATE \"C\" AS c2 FROM {t1s} u WHERE {p}"
    expanded = (f"SELECT w.c1, w.c2 FROM ({equiv(t1t)}) w, generate_series(1, (w.n)::int) g")
    if money_mode:
        b_sql = (f"SELECT v.c1, v.c2 FROM ({expanded}) v, "
                 f"LATERAL (SELECT (v.c1)::money AS c1, v.c2 AS c2) u WHERE {p}")
    else:
        b_sql = f"SELECT u.c1, u.c2 FROM ({expanded}) u WHERE {p}"
    queries.append({"sql": f"(({a_sql}) EXCEPT ALL ({b_sql})) UNION ALL (({b_sql}) EXCEPT ALL ({a_sql}))",
                    "expect_empty": True})

    extra = rng.sample(["orderby", "lateral", "recursive", "agg", "limit", "exists"], 2)
    for kind in extra:
        if kind == "orderby":
            ts, _ = tree(rng.randint(1, 3))
            queries.append(f"{ts} ORDER BY 1, 2")
        elif kind == "lateral":
            op = rng.choice(OPS)
            lc1 = "y.a::money" if money_mode else "y.a"
            rc1 = "x.a::money" if money_mode else rng.choice(["x.b", "x.a"])
            rc2 = rng.choice(["x.c", "x.s", "x.s COLLATE \"C\""])
            queries.append(
                f"SELECT x.id, u.c1, u.c2 FROM t3 x CROSS JOIN LATERAL ((SELECT {lc1} AS c1, y.s AS c2 FROM t2 y "
                f"WHERE y.a = x.a) {op} (SELECT {rc1}, {rc2})) u WHERE {outer_pred(False)}")
        elif kind == "recursive":
            all_ = rng.choice(["", " ALL"])
            dz = rng.choice(["", " AND false", " AND r.c2 IS NOT NULL"])
            nr = rng.choice(["x.a BETWEEN 0 AND 3", "false", "x.id IS NULL", "x.a < 2"])
            queries.append(
                f"WITH RECURSIVE r(c1, c2) AS ((SELECT x.a, x.s FROM t1 x WHERE {nr} AND x.a >= 0) UNION{all_} "
                f"SELECT r.c1 + 1, r.c2 FROM r WHERE r.c1 < 6{dz}) "
                f"SELECT u.c1, u.c2, count(*) FROM r u GROUP BY u.c1, u.c2")
        elif kind == "agg":
            ts, _ = tree(rng.randint(1, 3))
            queries.append(f"SELECT count(*), count(u.c1), count(DISTINCT u.c2) FROM {ts} u")
        elif kind == "limit":
            ts, _ = tree(rng.randint(1, 2), allow_limit=True)
            queries.append(f"SELECT u.c1, u.c2 FROM {ts} u")
        else:
            op = rng.choice(["INTERSECT", "EXCEPT", "INTERSECT ALL", "EXCEPT ALL", "UNION"])
            queries.append(
                f"SELECT x.id, x.a FROM t3 x WHERE EXISTS ((SELECT y.a FROM t2 y WHERE y.a = x.a) {op} "
                f"(SELECT z.a FROM t1 z WHERE z.b = x.b))")
    return {"setup": setup, "queries": queries}

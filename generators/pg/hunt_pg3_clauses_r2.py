# Generator for PostgreSQL 19 planner: src/backend/optimizer/util/clauses.c
# Targets expr_is_nonnullable / var_is_nonnullable / query_outputs_are_not_nullable
# and the const-folding sites that use them (NullTest, BooleanTest, COALESCE,
# IS [NOT] DISTINCT FROM, row IS [NOT] NULL, count(col) -> count(*), NOT IN -> anti join).
import random

META = {"name": "hunt_pg3_clauses_r2", "author_model": "claude-opus", "target": {},
        "hypothesis": ("PG19 folds IS NULL / IS NOT NULL / IS [NOT] TRUE / IS UNKNOWN / IS DISTINCT FROM / COALESCE "
                       "and converts NOT IN to an anti join when expr_is_nonnullable proves a Var non-null from a NOT NULL "
                       "constraint and empty varnullingrels. query_outputs_are_not_nullable runs on a raw sub-select and "
                       "expands join alias Vars with flatten_join_alias_vars(NULL, ...) and grouping Vars with "
                       "flatten_group_exprs(NULL, ...); if the expansion of a USING-merged alias Var that sits under an "
                       "outer join (c LEFT JOIN (b JOIN a USING (x)) AS j) loses the alias Var's nullingrels, a NOT NULL "
                       "base column is wrongly proven non-null, so NOT IN becomes an anti join and drops the NULL semantics. "
                       "Likewise Vars that reach eval_const_expressions with missing nullingrels (pulled-up subquery outputs "
                       "needing PHVs, LATERAL outputs, grouping-set outputs pushed into subqueries, HAVING over ROLLUP, "
                       "partitioned NOT NULL virtual generated columns, NO INHERIT / NOT VALID not-null constraints) "
                       "would have their null tests folded to constants and give wrong results."),
        "preconditions": ("NOT NULL columns (PK, NOT NULL, NOT VALID, NO INHERIT, virtual generated NOT NULL) referenced from "
                          "the nullable side of LEFT/RIGHT/FULL joins, through USING join aliases, pulled-up subqueries, "
                          "LATERAL, grouping sets; predicates are NullTest/BooleanTest/DistinctExpr/COALESCE/row NullTest "
                          "in WHERE, HAVING, ON; NOT IN sub-selects whose outputs are Vars/COALESCE/CASE/GREATEST over "
                          "NOT NULL columns; count(col) over outer-join-nullable NOT NULL columns."),
        "description": "nullability-proof folding (expr_is_nonnullable) vs outer joins, aliases, grouping sets, NOT IN"}


def _edges(key):
    out = []
    for e in EDGES.get(key, ()):
        if "null" in str(e).lower():
            continue
        out.append(str(e))
    if not out:
        out = ["0"]
    return out


def _hide_int(col):
    return "((" + col + ")::bigint)"


def _hide_bool(col):
    return "(((" + col + ")::text)::boolean)"


def _preds(rng, X, B, L, e):
    # X: int column expr (NOT NULL base col on the nullable side), B: bool column expr, L: other int expr
    cands = [
        X + " IS NULL",
        X + " IS NOT NULL",
        "NOT (" + X + " IS NOT NULL)",
        B + " IS NOT TRUE",
        B + " IS UNKNOWN",
        B + " IS NOT FALSE",
        B + " IS NOT UNKNOWN",
        X + " IS DISTINCT FROM " + L,
        X + " IS NOT DISTINCT FROM " + L,
        X + " IS DISTINCT FROM NULL",
        "COALESCE(" + X + ", " + e + ") = " + e,
        "COALESCE(" + X + ", " + L + ") IS NULL",
        "ROW(" + X + ", " + L + ") IS NULL",
        "ROW(" + X + ", " + L + ") IS NOT NULL",
        "(" + X + ", " + B + ") IS NOT NULL",
        "CASE WHEN " + X + " IS NULL THEN true ELSE " + B + " END",
        "GREATEST(" + X + ", " + L + ") IS NULL",
        "(" + X + " IS NULL) = (" + L + " IS NULL)",
        "(" + X + " IS NULL OR " + X + " > " + L + ")",
        "NOT (" + B + " IS TRUE) AND " + X + " IS NULL",
        "(" + B + " IS UNKNOWN) IS DISTINCT FROM (" + L + " IS NULL)",
    ]
    return rng.choice(cands)


def _pred_pair(rng, X, B, L, e):
    idx = rng.randrange(1000000)
    r1 = random.Random(idx)
    r2 = random.Random(idx)
    p = _preds(r1, X, B, L, e)
    ph = _preds(r2, _hide_int(X), _hide_bool(B), L, e)
    return p, ph


def _except_both(q1, q2):
    return "(" + q1 + " EXCEPT ALL " + q2 + ") UNION ALL (" + q2 + " EXCEPT ALL " + q1 + ")"


def _outer_shapes(rng):
    # returns (from_clause, X, B, L, select_list)
    shapes = [
        ("a LEFT JOIN b ON a.id = b.id", "b.x", "b.b", "a.y", "a.id AS aid, b.id AS bid, b.x AS bx"),
        ("b RIGHT JOIN a ON a.id = b.id", "b.x", "b.b", "a.x", "a.id AS aid, b.id AS bid, b.x AS bx"),
        ("a FULL JOIN b ON a.id = b.id", "b.x", "b.b", "a.x", "a.id AS aid, b.id AS bid, b.x AS bx"),
        ("a FULL JOIN b ON a.id = b.id", "a.x", "a.b", "b.y", "a.id AS aid, b.id AS bid, a.x AS ax"),
        ("a LEFT JOIN (b JOIN c ON b.id = c.id) ON a.x = b.x", "b.x", "b.b", "c.y",
         "a.id AS aid, b.id AS bid, c.id AS cid"),
        ("a LEFT JOIN LATERAL (SELECT b.id, b.x, b.b FROM b WHERE b.id = a.id) s ON true", "s.x", "s.b", "a.y",
         "a.id AS aid, s.id AS sid"),
        ("a LEFT JOIN LATERAL (SELECT b.id, COALESCE(b.x, a.x) AS x, b.b FROM b WHERE b.y = a.y) s ON true",
         "s.x", "s.b", "a.y", "a.id AS aid, s.id AS sid, s.x AS sx"),
        ("a LEFT JOIN (SELECT id, COALESCE(x, 0) AS x, b FROM b) s ON s.id = a.id", "s.x", "s.b", "a.y",
         "a.id AS aid, s.id AS sid, s.x AS sx"),
        ("a LEFT JOIN (SELECT id, GREATEST(x, y) AS x, (b IS NOT NULL) AS b FROM b) s ON s.id = a.id",
         "s.x", "s.b", "a.y", "a.id AS aid, s.id AS sid"),
        ("a LEFT JOIN (SELECT id, CASE WHEN y > 3 THEN x ELSE 7 END AS x, b FROM b) s ON s.id = a.id",
         "s.x", "s.b", "a.y", "a.id AS aid, s.id AS sid, s.x AS sx"),
        ("a LEFT JOIN (b JOIN a AS a2 USING (x)) AS j ON j.id = a.id", "j.x", "j.b", "a.y",
         "a.id AS aid, j.id AS jid"),
        ("c LEFT JOIN (b JOIN a USING (x)) AS j ON j.x = c.x", "j.x", "c.b", "c.y",
         "c.id AS cid, c.x AS cx, j.x AS jx"),
        ("(b JOIN a USING (x)) AS j RIGHT JOIN c ON j.x = c.y", "j.x", "c.b", "c.x",
         "c.id AS cid, c.y AS cy, j.x AS jx"),
        ("b FULL JOIN a USING (x)", "x", "a.b", "b.y", "x, a.id AS aid, b.id AS bid"),
        ("c LEFT JOIN b USING (x)", "b.x", "b.b", "x", "x, c.id AS cid, b.id AS bid"),
        ("a LEFT JOIN b ON a.id = b.id LEFT JOIN c ON c.x = b.x", "b.x", "b.b", "c.y",
         "a.id AS aid, b.id AS bid, c.id AS cid"),
        ("a LEFT JOIN ih ON ih.id = a.id", "ih.x", "a.b", "a.y", "a.id AS aid, ih.id AS iid, ih.x AS ix"),
        ("a LEFT JOIN p ON p.id = a.id", "p.x", "a.b", "a.y", "a.id AS aid, p.id AS pid, p.x AS px"),
    ]
    return rng.choice(shapes)


def _notin_subs(rng):
    subs = [
        "SELECT b.x FROM b",
        "SELECT x FROM b JOIN c USING (x)",
        "SELECT j.x FROM c LEFT JOIN (b JOIN a USING (x)) AS j ON j.x = c.x",
        "SELECT j.x FROM c LEFT JOIN (b JOIN a USING (x)) AS j ON j.id = c.id",
        "SELECT j.x FROM (b JOIN a USING (x)) AS j RIGHT JOIN c ON j.x = c.y",
        "SELECT x FROM c RIGHT JOIN b USING (x)",
        "SELECT x FROM b LEFT JOIN c USING (x)",
        "SELECT x FROM c LEFT JOIN b USING (x)",
        "SELECT x FROM (c LEFT JOIN b USING (x)) LEFT JOIN a USING (x)",
        "SELECT x FROM c LEFT JOIN (b LEFT JOIN a USING (x)) USING (x)",
        "SELECT jj.x FROM c LEFT JOIN ((b JOIN a USING (x)) AS j JOIN a AS a3 USING (x)) AS jj ON jj.x = c.y",
        "SELECT j.x FROM a AS a4 LEFT JOIN (b JOIN c USING (x)) AS j ON j.x = a4.y",
        "SELECT x FROM b FULL JOIN a USING (x)",
        "SELECT c.y FROM c WHERE c.y IS NOT NULL",
        "SELECT c.y FROM c WHERE c.y > 0",
        "SELECT c.y FROM c WHERE c.y IS DISTINCT FROM 1",
        "SELECT c.y FROM c WHERE NOT (c.y IS NULL OR c.id < 0)",
        "SELECT c.y FROM c WHERE (c.y, c.id) IS NOT NULL",
        "SELECT c.y FROM c WHERE c.y = ANY (ARRAY[1, 2, NULL])",
        "SELECT c.y FROM c WHERE c.y <> ALL ('{}'::int[])",
        "SELECT c.y FROM c JOIN b ON c.y = b.x",
        "SELECT c.y FROM b LEFT JOIN c ON c.y = b.x",
        "SELECT c.y FROM b LEFT JOIN c ON true WHERE c.y = b.x",
        "SELECT c.y FROM c, b WHERE c.y = b.x OR c.y IS NULL",
        "SELECT COALESCE(c.y, b.x) FROM c LEFT JOIN b ON c.id = b.id",
        "SELECT COALESCE(b.x, c.y) FROM c LEFT JOIN b ON c.id = b.id",
        "SELECT CASE WHEN c.y > 0 THEN b.x ELSE 0 END FROM c JOIN b ON c.id = b.id",
        "SELECT CASE WHEN c.y > 0 THEN b.x ELSE 0 END FROM c LEFT JOIN b ON c.id = b.id",
        "SELECT GREATEST(c.y, b.x) FROM c LEFT JOIN b ON c.id = b.id",
        "SELECT LEAST(c.y, b.x) FROM b LEFT JOIN c ON c.id = b.id",
        "SELECT b.x FROM b GROUP BY b.x",
        "SELECT b.x FROM b LEFT JOIN c ON c.x = b.x GROUP BY b.x",
        "SELECT c.x FROM b LEFT JOIN c ON c.x = b.x GROUP BY c.x",
        "SELECT y FROM c GROUP BY y HAVING y IS NOT NULL",
        "SELECT s.y FROM (SELECT y FROM c) s WHERE s.y IS NOT NULL",
        "SELECT s.x FROM (SELECT b.x FROM a LEFT JOIN b ON a.id = b.id) s",
        "SELECT s.x FROM (SELECT COALESCE(b.x, 0) AS x FROM a LEFT JOIN b ON a.id = b.id) s",
        "SELECT b.x FROM b WHERE b.id > 0 GROUP BY ROLLUP (b.x)",
        "SELECT b.x FROM b UNION ALL SELECT c.y FROM c",
        "SELECT ih.x FROM ih",
        "SELECT ih.x FROM ONLY ih",
        "SELECT p.x FROM p",
        "SELECT c.nv FROM c",
        "SELECT DISTINCT b.x FROM b WHERE b.y IS NULL",
    ]
    return rng.choice(subs)


def _notin_outers(rng):
    outs = [
        ("a o", "o.x", "o.id AS oid"),
        ("a o", "o.y", "o.id AS oid"),
        ("b LEFT JOIN a o ON o.id = b.id", "o.x", "b.id AS bid, o.id AS oid"),
        ("a o LEFT JOIN b ON o.id = b.id", "b.x", "o.id AS oid, b.id AS bid"),
        ("c LEFT JOIN (a JOIN b USING (x)) AS o ON o.x = c.x", "o.x", "c.id AS cid, c.x AS cx"),
        ("a o", "COALESCE(o.y, o.x)", "o.id AS oid"),
        ("c o", "o.x", "o.id AS oid, o.y AS oy"),
    ]
    return rng.choice(outs)


def generate(rng):
    ints = _edges("INTEGER")
    e = rng.choice(ints)
    n_a = rng.choice([0, 4, 60, 3000])
    n_b = rng.choice([0, 5, 40, 2000])
    n_c = rng.choice([0, 6, 50, 1500])

    setup = []
    setup.append("CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL)")
    setup.append("CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL)")
    setup.append("CREATE TABLE c (id int, x int, y int, b bool, nv int)")
    if n_a:
        setup.append("INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, "
                     "i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, " + str(n_a) + ") i")
    if n_b:
        setup.append("INSERT INTO b SELECT i * 2, i % 9, CASE WHEN i % 3 = 0 THEN NULL ELSE i % 5 END, "
                     "i % 3 = 1 FROM generate_series(1, " + str(n_b) + ") i")
    if n_c:
        setup.append("INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, "
                     "CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, "
                     "CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, "
                     "CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, " + str(n_c) + ") i")
    # type-limit rows with ids disjoint from the series
    k = 0
    for ev in rng.sample(ints, min(len(ints), 3)):
        k += 1
        setup.append("INSERT INTO a VALUES (" + str(900000 + k) + ", " + ev + ", NULL, true, 'e')")
        if rng.random() < 0.6:
            setup.append("INSERT INTO b VALUES (" + str(900000 + k) + ", " + ev + ", " + ev + ", false)")
        setup.append("INSERT INTO c VALUES (" + str(900000 + k) + ", " + ev + ", NULL, NULL, NULL)")
    setup.append("INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1)")
    if rng.random() < 0.4:
        # NOT VALID not-null: attnullability is INVALID, must never be trusted
        setup.append("ALTER TABLE c ADD CONSTRAINT c_nv_nn NOT NULL nv NOT VALID")
    # inheritance parent with NO INHERIT not-null; child rows may have NULL x
    setup.append("CREATE TABLE ih (id int, x int NOT NULL NO INHERIT)")
    setup.append("CREATE TABLE ihc (z int) INHERITS (ih)")
    setup.append("INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i")
    setup.append("INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i")
    # partitioned table with NOT NULL columns
    setup.append("CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id)")
    setup.append("CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30)")
    setup.append("CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE)")
    setup.append("INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i")
    use_pv = rng.random() < 0.3
    if use_pv:
        setup.append("CREATE TABLE pv (id int NOT NULL, x int NOT NULL, "
                     "v int GENERATED ALWAYS AS (nullif(x, 1)) VIRTUAL NOT NULL) PARTITION BY RANGE (id)")
        setup.append("CREATE TABLE pv1 PARTITION OF pv (v WITH OPTIONS GENERATED ALWAYS AS (x + 0) VIRTUAL) "
                     "FOR VALUES FROM (MINVALUE) TO (100)")
        setup.append("CREATE TABLE pv2 PARTITION OF pv FOR VALUES FROM (100) TO (MAXVALUE)")
        setup.append("INSERT INTO pv SELECT i, i % 3 FROM generate_series(1, 30) i")
        setup.append("INSERT INTO pv SELECT i, 2 + i % 3 FROM generate_series(100, 130) i")
        setup.append("ANALYZE pv")
    if rng.random() < 0.3:
        setup.append("CREATE INDEX ON c (x)")
    setup.append("ANALYZE a")
    setup.append("ANALYZE b")
    setup.append("ANALYZE c")
    setup.append("ANALYZE ih")
    setup.append("ANALYZE p")

    plain = []
    checks = []

    # family 1: outer-join null tests in WHERE (plain TLP/NoREC queries + hidden comparison)
    for _ in range(2):
        frm, X, B, L, sel = _outer_shapes(rng)
        p, ph = _pred_pair(rng, X, B, L, e)
        q1 = "SELECT " + sel + " FROM " + frm + " WHERE " + p
        q2 = "SELECT " + sel + " FROM " + frm + " WHERE " + ph
        plain.append(q1)
        checks.append({"sql": _except_both(q1, q2), "expect_empty": True})

    # family 2: NOT IN conversion vs <> ALL (ARRAY(...)) (never converted, same 3-valued semantics)
    ofrm, oexpr, osel = _notin_outers(rng)
    sub = _notin_subs(rng)
    if use_pv and rng.random() < 0.5:
        sub = rng.choice(["SELECT pv.v FROM pv", "SELECT pv.v FROM pv WHERE pv.id < 100"])
    q1 = "SELECT " + osel + " FROM " + ofrm + " WHERE " + oexpr + " NOT IN (" + sub + ")"
    q2 = "SELECT " + osel + " FROM " + ofrm + " WHERE " + oexpr + " <> ALL (ARRAY(" + sub + "))"
    plain.append(q1)
    checks.append({"sql": _except_both(q1, q2), "expect_empty": True})

    # family 3: grouping sets / HAVING / count(col) simplifications
    fam = rng.randrange(5)
    if fam == 0:
        gs = rng.choice(["GROUPING SETS ((x, b), (y), ())", "ROLLUP (x, b)", "CUBE (x, b)",
                         "GROUPING SETS ((x), (b))"])
        p, ph = _pred_pair(rng, "s.x", "s.b", "s.y", e)
        inner = "SELECT x, y, b, count(*) AS n FROM a GROUP BY " + gs + ", y"
        if rng.random() < 0.5:
            inner = "SELECT x, y, b, count(*) AS n FROM a GROUP BY " + gs
            inner = inner.replace("GROUPING SETS ((x, b), (y), ())", "GROUPING SETS ((x, b, y), (y), ())")
            if "ROLLUP" in gs or "CUBE" in gs or "((x), (b))" in gs:
                inner = "SELECT x, NULL::int AS y, b, count(*) AS n FROM a GROUP BY " + gs
        q1 = "SELECT * FROM (" + inner + ") s WHERE " + p
        q2 = "SELECT * FROM (" + inner + ") s WHERE " + ph
        checks.append({"sql": _except_both(q1, q2), "expect_empty": True})
    elif fam == 1:
        gs = rng.choice(["ROLLUP (x, b)", "GROUPING SETS ((x), (b), ())", "CUBE (x, b)"])
        p, ph = _pred_pair(rng, "x", "b", "min(y)", e)
        q1 = "SELECT x, b, count(*) FROM a GROUP BY " + gs + " HAVING " + p
        q2 = "SELECT x, b, count(*) FROM a GROUP BY " + gs + " HAVING " + ph
        checks.append({"sql": _except_both(q1, q2), "expect_empty": True})
    elif fam == 2:
        frm, X, B, L, sel = _outer_shapes(rng)
        key = sel.split(",")[0].split(" AS ")[0]
        q1 = ("SELECT " + key + ", count(" + X + "), count(" + B + "), count(DISTINCT " + X + "), "
              "count(" + X + ") FILTER (WHERE " + L + " IS NULL) FROM " + frm + " GROUP BY " + key)
        q2 = ("SELECT " + key + ", count(" + _hide_int(X) + "), count(" + _hide_bool(B) + "), count(DISTINCT "
              + _hide_int(X) + "), count(" + _hide_int(X) + ") FILTER (WHERE " + L + " IS NULL) FROM " + frm
              + " GROUP BY " + key)
        checks.append({"sql": _except_both(q1, q2), "expect_empty": True})
    elif fam == 3:
        gs = rng.choice(["ROLLUP (b.x)", "GROUPING SETS ((b.x), ())", "CUBE (b.x, a.x)"])
        q1 = ("SELECT b.x, count(b.x), count(a.x), (b.x IS NULL) AS bn, COALESCE(b.x, " + e + ") AS cx "
              "FROM a LEFT JOIN b ON a.id = b.id GROUP BY " + gs)
        q2 = ("SELECT b.x, count((b.x)::bigint), count((a.x)::bigint), ((b.x)::bigint IS NULL) AS bn, "
              "COALESCE((b.x)::bigint, " + e + ") AS cx FROM a LEFT JOIN b ON a.id = b.id GROUP BY " + gs)
        checks.append({"sql": _except_both(q1, q2), "expect_empty": True})
    else:
        tgt = rng.choice(["ih", "p", "c"] + (["pv"] if use_pv else []))
        col = {"ih": "x", "p": "x", "c": "nv", "pv": "v"}[tgt]
        q1 = ("SELECT id, " + col + " IS NULL AS n FROM " + tgt + " WHERE " + col + " IS NULL OR "
              + col + " IS NOT DISTINCT FROM NULL")
        q2 = ("SELECT id, " + _hide_int(col) + " IS NULL AS n FROM " + tgt + " WHERE " + _hide_int(col)
              + " IS NULL OR " + _hide_int(col) + " IS NOT DISTINCT FROM NULL")
        plain.append(q1)
        checks.append({"sql": _except_both(q1, q2), "expect_empty": True})
        q3 = "SELECT count(" + col + "), count(*) FROM " + tgt
        q4 = "SELECT count(" + _hide_int(col) + "), count(*) FROM " + tgt
        checks.append({"sql": _except_both(q3, q4), "expect_empty": True})

    queries = plain[:3]
    rest = plain[3:] + checks
    rng.shuffle(rest)
    for q in rest:
        if len(queries) >= 6:
            break
        queries.append(q)
    return {"setup": setup, "queries": queries}

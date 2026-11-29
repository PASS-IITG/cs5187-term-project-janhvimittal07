import random

META = {
    "name": "hunt_pg3_clauses_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "PG19 added nullability proofs to clauses.c: expr_is_nonnullable / var_is_nonnullable, which now also look "
        "through COALESCE, CASE, GREATEST/LEAST, ARRAY[], NullTest, BooleanTest and RelabelType, and "
        "query_outputs_are_not_nullable / find_subquery_safe_quals, which turn NOT IN into an anti-join. These "
        "proofs drive eval_const_expressions folding of IS [NOT] NULL, ROW() IS NULL, IS [NOT] TRUE/FALSE/UNKNOWN, "
        "IS DISTINCT FROM -> <>, COALESCE argument truncation, count(x) -> count(*) and restriction_is_always_true/false. "
        "A proof is wrong if it trusts a NOT NULL column that can still yield NULL: a column on the nullable side of a "
        "LEFT/RIGHT/FULL join (including join-alias USING columns, LATERAL and pulled-up subquery outputs, inlined "
        "SETOF SQL functions with default arguments), a grouping column under ROLLUP/CUBE, a column of an inheritance "
        "parent whose NOT NULL is NO INHERIT, a NOT VALID not-null, or a partition with an extra NOT NULL. It is also "
        "wrong if find_subquery_safe_quals takes a non-strict qual (IS NOT FALSE, <> ALL of an empty array, OR with IS "
        "NULL) as proof. Any of these should show up as a NOT IN anti-join or a folded NullTest/COALESCE that disagrees "
        "with the same predicate evaluated over a MATERIALIZED CTE, where no proof is possible."
    ),
    "preconditions": (
        "NOT NULL columns (catalog-valid) read through outer joins, join aliases, LATERAL subqueries, inlined SRFs, "
        "partitioned and inheritance tables. WHERE clauses contain NullTest, ROW NullTest, BooleanTest, DistinctExpr, "
        "COALESCE, CASE, MinMax, ScalarArrayOp and NOT IN / NOT (x op ANY) sublinks with a btree-operator testexpr and a "
        "bare sublink Param. Sub-select outputs vary: Var, Coalesce, Case, grouping, grouping sets, set operations, "
        "outer joins, strict and non-strict WHERE quals."
    ),
    "description": "nullability-proof folding and NOT IN anti-join conversion over outer-join-nullable NOT NULL columns, checked against MATERIALIZED-CTE twins",
}

INT_SMALL = ["0", "1", "-1", "2", "3", "5", "7", "-4", "12", "22"]


def _ilit(rng):
    if rng.random() < 0.18:
        lits = list(EDGES.get("INTEGER", ()))
        if lits:
            return "CAST(" + rng.choice(lits) + " AS integer)"
    return rng.choice(INT_SMALL)


def _nlit(rng):
    if rng.random() < 0.3:
        lits = list(EDGES.get("NUMERIC", ()))
        if lits:
            return "CAST(" + rng.choice(lits) + " AS numeric)"
    return rng.choice(["0", "1.0", "1.00", "0.25", "-0.0", "2.5"])


def _tlit(rng):
    if rng.random() < 0.3:
        lits = list(EDGES.get("TEXT", ()))
        if lits:
            return "CAST(" + rng.choice(lits) + " AS text)"
    return rng.choice(["''", "'t1'", "'t5'", "'zz'", "'v0'"])


def tok(i):
    return "@" + str(i) + "@"


def render(t, reps):
    for i in range(len(reps)):
        t = t.replace(tok(i), reps[i])
    return t


def build_setup(rng):
    o = {}
    na = rng.choice([50, 150, 250])
    nb = rng.choice([300, 1500, 3000])
    o["c_empty"] = rng.random() < 0.3
    o["p"] = rng.random() < 0.4
    o["ip"] = rng.random() < 0.3
    o["nv"] = rng.random() < 0.3
    o["vg"] = rng.random() < 0.25
    s = []
    s.append("CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, "
             "anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5))")
    s.append("INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, "
             "CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, "
             "CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), "
             "CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, " + str(na) + ") g")
    s.append("INSERT INTO a VALUES (" + str(na + 1) + ", 0, 2147483647, " + _ilit(rng) + ", NULL, true, 1.00, '', NULL), ("
             + str(na + 2) + ", 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0')")
    s.append("CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, "
             "bnum numeric NOT NULL, btx text, bbig bigint NOT NULL)")
    s.append("INSERT INTO b SELECT g % " + str(na + 40) + ", g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, "
             "CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, "
             "CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, "
             "CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, " + str(nb) + ") g")
    s.append("INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), "
             "(1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), "
             "(2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808)")
    s.append("CREATE INDEX b_bid ON b (bid)")
    s.append("CREATE INDEX b_bnn ON b (bnn)")
    s.append("CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int)")
    if not o["c_empty"]:
        s.append("INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END "
                 "FROM generate_series(1, 40) g")
        s.append("INSERT INTO c VALUES (0, NULL, -1, NULL)")
    s.append("CREATE INDEX c_k ON c (k)")
    s.append("CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS "
             "$$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$")
    s.append("CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC "
             "SELECT c.cnn FROM c WHERE c.cid >= $1; END")
    s.append("CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS "
             "$$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$")
    s.append("CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$")
    s.append("CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$")
    if o["p"]:
        s.append("CREATE TABLE p (k int NOT NULL, v int NOT NULL, w int) PARTITION BY RANGE (k)")
        s.append("CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (20)")
        s.append("CREATE TABLE p2 PARTITION OF p (w NOT NULL) FOR VALUES FROM (20) TO (MAXVALUE)")
        s.append("INSERT INTO p SELECT g % 40, g % 9, CASE WHEN g % 40 < 20 AND g % 3 = 0 THEN NULL ELSE g % 5 END "
                 "FROM generate_series(1, 600) g")
    if o["ip"]:
        s.append("CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int)")
        s.append("CREATE TABLE ic (z int) INHERITS (ip)")
        s.append("INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g")
        s.append("INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g "
                 "FROM generate_series(1, 60) g")
    if o["nv"]:
        s.append("CREATE TABLE nv (k int, x int)")
        s.append("INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g")
        s.append("ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID")
    if o["vg"]:
        s.append("CREATE TABLE vg (k int, a int, g int GENERATED ALWAYS AS (a * 2) VIRTUAL NOT NULL)")
        s.append("INSERT INTO vg (k, a) SELECT g % 37, g % 8 - 3 FROM generate_series(1, 70) g")
    for t in ["a", "b", "c"] + [x for x in ["p", "ip", "nv", "vg"] if o[x]]:
        s.append("ANALYZE " + t)
    if o["ip"]:
        s.append("ANALYZE ic")
    return s, o


A_SLOTS = [("a.ann", "int", 1), ("a.an", "int", 0), ("a.anb", "bool", 1), ("a.ab", "bool", 0),
           ("a.atx", "text", 1), ("a.avc", "text", 0), ("a.anum", "num", 0)]
B_SLOTS = [("b.bnn", "int", 0), ("b.bn", "int", 0), ("b.bnb", "bool", 0), ("b.bb", "bool", 0),
           ("b.bnum", "num", 0), ("b.btx", "text", 0)]


def shapes(rng, o):
    c1 = _ilit(rng)
    L = []
    L.append(("a LEFT JOIN b ON a.aid = b.bid", B_SLOTS + A_SLOTS))
    L.append(("b RIGHT JOIN a ON a.aid = b.bid AND b.bn > " + c1, B_SLOTS + A_SLOTS))
    L.append(("a FULL JOIN b ON a.aid = b.bid AND b.bnn > " + c1,
              [("b.bnn", "int", 0), ("a.ann", "int", 0), ("b.bn", "int", 0), ("a.an", "int", 0),
               ("b.bnb", "bool", 0), ("a.anb", "bool", 0), ("a.atx", "text", 0)]))
    L.append(("a FULL JOIN b USING (k) AS u",
              [("u.k", "int", 1), ("a.ann", "int", 0), ("b.bnn", "int", 0), ("b.bn", "int", 0),
               ("a.anb", "bool", 0), ("b.bnb", "bool", 0)]))
    L.append(("(a JOIN b USING (k)) AS j RIGHT JOIN c ON j.k = c.k",
              [("j.k", "int", 0), ("j.ann", "int", 0), ("j.bnn", "int", 0), ("j.bn", "int", 0),
               ("c.cnn", "int", 1), ("c.cn", "int", 0), ("j.anb", "bool", 0), ("j.bnb", "bool", 0)]))
    L.append(("a LEFT JOIN LATERAL (SELECT b.bnn AS x, coalesce(b.bn, " + c1 + ") AS y, " + _ilit(rng) +
              " AS z, b.bn IS NULL AS w, b.bnb AS v FROM b WHERE b.bid = a.aid) s ON true",
              [("s.x", "int", 0), ("s.y", "int", 0), ("s.z", "int", 0), ("s.w", "bool", 0), ("s.v", "bool", 0),
               ("a.ann", "int", 1), ("a.anb", "bool", 1)]))
    L.append(("a LEFT JOIN (SELECT b.bid, b.bnn AS x, coalesce(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > "
              + c1 + ") s ON s.bid = a.aid",
              [("s.x", "int", 0), ("s.y", "int", 0), ("s.w", "bool", 0), ("a.ann", "int", 1), ("a.an", "int", 0)]))
    L.append(("a LEFT JOIN LATERAL srf_b(a.aid) AS f ON true",
              [("f.x", "int", 0), ("f.y", "int", 0), ("f.z", "bool", 0), ("a.ann", "int", 1), ("a.anb", "bool", 1)]))
    L.append(("a LEFT JOIN LATERAL srf_c(a.aid) AS f(v) ON f.v > " + c1,
              [("f.v", "int", 0), ("a.ann", "int", 1), ("a.an", "int", 0)]))
    L.append(("c LEFT JOIN LATERAL srf_k(c.k) AS f ON true",
              [("f.x", "int", 0), ("f.y", "int", 0), ("c.cnn", "int", 1), ("c.k", "int", 0)]))
    L.append(("a LEFT JOIN b ON a.aid = b.bid LEFT JOIN c ON b.bnn = c.cnn",
              [("b.bnn", "int", 0), ("b.bn", "int", 0), ("c.cnn", "int", 0), ("c.cn", "int", 0),
               ("a.ann", "int", 1), ("b.bnb", "bool", 0)]))
    L.append(("a LEFT JOIN (b JOIN c ON b.bid = c.cid) ON a.aid = b.bid",
              [("b.bnn", "int", 0), ("c.cnn", "int", 0), ("c.cn", "int", 0), ("a.ann", "int", 1), ("b.bnb", "bool", 0)]))
    L.append(("a JOIN b ON a.aid = b.bid",
              [("b.bnn", "int", 1), ("b.bn", "int", 0), ("a.ann", "int", 1), ("b.bnb", "bool", 1),
               ("b.btx", "text", 0), ("b.bnum", "num", 1)]))
    L.append(("b", [("b.bnn", "int", 1), ("b.bn", "int", 0), ("b.bnb", "bool", 1), ("b.bb", "bool", 0),
                    ("b.bnum", "num", 1), ("b.btx", "text", 0)]))
    if o["p"]:
        L.append(("a LEFT JOIN p ON p.k = a.k",
                  [("p.v", "int", 0), ("p.w", "int", 0), ("p.k", "int", 0), ("a.ann", "int", 1)]))
        L.append(("p", [("p.v", "int", 1), ("p.w", "int", 0), ("p.k", "int", 1)]))
    if o["ip"]:
        L.append(("a LEFT JOIN ip ON ip.k = a.k", [("ip.x", "int", 0), ("ip.y", "int", 0), ("a.ann", "int", 1)]))
        L.append(("ip", [("ip.x", "int", 0), ("ip.y", "int", 0), ("ip.k", "int", 0)]))
        L.append(("ONLY ip AS i0", [("i0.x", "int", 1), ("i0.y", "int", 0)]))
    if o["nv"]:
        L.append(("nv", [("nv.x", "int", 0), ("nv.k", "int", 0)]))
        L.append(("a LEFT JOIN nv ON nv.k = a.k", [("nv.x", "int", 0), ("a.ann", "int", 1)]))
    if o["vg"]:
        L.append(("vg", [("vg.g", "int", 1), ("vg.a", "int", 0)]))
        L.append(("a LEFT JOIN vg ON vg.k = a.k", [("vg.g", "int", 0), ("vg.a", "int", 0), ("a.ann", "int", 1)]))
    # favour the outer-join shapes
    return rng.choice(L)


def inner_int(rng, o, X):
    c = _ilit(rng)
    L = [
        "SELECT b8.bnn FROM b b8",
        "SELECT b8.bnn FROM b b8 WHERE b8.bn > " + c,
        "SELECT b8.bn FROM b b8 WHERE b8.bn IS NOT NULL",
        "SELECT b8.bn FROM b b8 WHERE NOT (b8.bn IS NULL) AND b8.bb",
        "SELECT b8.bn FROM b b8 WHERE b8.bn > " + c,
        "SELECT b8.bn FROM b b8 WHERE (b8.bn > " + c + ") IS TRUE",
        "SELECT b8.bn FROM b b8 WHERE (b8.bn > " + c + ") IS NOT FALSE",
        "SELECT b8.bn FROM b b8 WHERE b8.bn <> ALL ('{}'::int[])",
        "SELECT b8.bn FROM b b8 WHERE b8.bn = ANY (ARRAY[1, 2, 3])",
        "SELECT b8.bn FROM b b8 WHERE b8.bn IN (1, 2, NULL)",
        "SELECT b8.bn FROM b b8 WHERE b8.bn > 0 OR b8.bn IS NULL",
        "SELECT b8.bn FROM b b8 WHERE coalesce(b8.bn, 0) >= 0",
        "SELECT b8.bn FROM b b8 WHERE b8.bn IS DISTINCT FROM 3",
        "SELECT c8.cnn FROM c c8 LEFT JOIN b b8 ON c8.cid = b8.bid",
        "SELECT b8.bnn FROM c c8 LEFT JOIN b b8 ON c8.cid = b8.bid",
        "SELECT b8.bnn FROM c c8 RIGHT JOIN b b8 ON c8.cid = b8.bid",
        "SELECT b8.bnn FROM c c8 FULL JOIN b b8 ON c8.cid = b8.bid",
        "SELECT c8.cn FROM b b8 LEFT JOIN c c8 ON c8.cid = b8.bid WHERE c8.cn > 0",
        "SELECT c8.cnn FROM b b8 LEFT JOIN c c8 ON c8.cid = b8.bid AND c8.cn > 0",
        "SELECT c8.cnn FROM (b b8 LEFT JOIN c c8 ON c8.cid = b8.bid) JOIN c c9 ON c8.cnn = c9.cnn",
        "SELECT c8.cnn FROM (b b8 RIGHT JOIN c c8 ON c8.cid = b8.bid) JOIN c c9 ON b8.bn = c9.cn",
        "SELECT b8.bn FROM (b b8 RIGHT JOIN c c8 ON c8.cid = b8.bid) JOIN c c9 ON b8.bn = c9.cn",
        "SELECT k FROM b b8 FULL JOIN c c8 USING (k)",
        "SELECT uu.k FROM b b8 FULL JOIN c c8 USING (k) AS uu WHERE uu.k > 0",
        "SELECT jj.k FROM (b b8 JOIN c c8 USING (k)) AS jj",
        "SELECT b8.bnn FROM b b8 GROUP BY b8.bnn",
        "SELECT b8.bn FROM b b8 WHERE b8.bn > 0 GROUP BY b8.bn",
        "SELECT b8.bnn FROM b b8 GROUP BY ROLLUP (b8.bnn)",
        "SELECT b8.bnn FROM b b8 GROUP BY GROUPING SETS ((b8.bnn), (b8.k))",
        "SELECT coalesce(b8.bn, 0) FROM b b8",
        "SELECT coalesce(b8.bn, b8.bnn) FROM b b8",
        "SELECT CASE WHEN b8.bn > 0 THEN b8.bnn ELSE 0 END FROM b b8",
        "SELECT CASE WHEN b8.bn > 0 THEN b8.bn ELSE 0 END FROM b b8",
        "SELECT CASE WHEN b8.bn > 0 THEN b8.bnn END FROM b b8",
        "SELECT GREATEST(b8.bn, b8.bnn) FROM b b8",
        "SELECT max(b8.bnn) FROM b b8 WHERE b8.bn > 100",
        "SELECT f.x FROM b b8, LATERAL srf_b(b8.bid) f WHERE f.x > 0",
        "SELECT f.y FROM c c8, LATERAL srf_k(c8.k) f",
        "SELECT f.x FROM c c8, LATERAL srf_k(c8.k, 1) f",
        "SELECT b8.bnn FROM b b8 UNION SELECT c8.cn FROM c c8",
        "SELECT b8.bnn FROM b b8 WHERE b8.bid = " + X,
        "SELECT b8.bn FROM b b8 WHERE b8.bid = " + X + " AND b8.bn IS NOT NULL",
        "SELECT v.x FROM (VALUES (1), (NULL::int), (3)) v(x) WHERE v.x > 1",
        "SELECT v.x FROM (VALUES (1), (NULL::int), (3)) v(x)",
        "SELECT s.y FROM (SELECT b8.bn AS y FROM b b8 OFFSET 0) s WHERE s.y IS NOT NULL",
        "SELECT nz(b8.bn) FROM b b8",
        "SELECT b8.bbig FROM b b8",
    ]
    if o["p"]:
        L += ["SELECT p8.v FROM p p8", "SELECT p8.w FROM p p8", "SELECT p8.w FROM p p8 WHERE p8.k >= 20",
              "SELECT p8.w FROM p2 p8"]
    if o["ip"]:
        L += ["SELECT i8.x FROM ip i8", "SELECT i8.x FROM ONLY ip i8", "SELECT i8.x FROM ic i8"]
    if o["nv"]:
        L += ["SELECT n8.x FROM nv n8", "SELECT n8.x FROM nv n8 WHERE n8.x > -1"]
    if o["vg"]:
        L += ["SELECT v8.g FROM vg v8", "SELECT v8.g FROM b b8 LEFT JOIN vg v8 ON v8.k = b8.k"]
    return rng.choice(L)


def notin_atom(rng, S, o, slots):
    ints = S["int"]
    nn = [i for i in ints if slots[i][2] == 1]
    xi = rng.choice(nn) if (nn and rng.random() < 0.6) else rng.choice(ints)
    X = tok(xi)
    Y = tok(rng.choice(ints))
    r = rng.random()
    if r < 0.55:
        return X + " NOT IN (" + inner_int(rng, o, X) + ")"
    if r < 0.65:
        return "(" + X + ", " + Y + ") NOT IN (SELECT b8.bnn, b8.k FROM b b8" + rng.choice(
            ["", " WHERE b8.bn IS NOT NULL", " GROUP BY ROLLUP (b8.bnn, b8.k)"]) + ")"
    if r < 0.72:
        return "NOT (" + X + " < ANY (SELECT c8.cnn FROM c c8))"
    if r < 0.78:
        return "NOT ((" + X + ", " + Y + ") " + rng.choice(["<", "<>", "="]) + " ANY (SELECT c8.cnn, c8.cid FROM c c8))"
    if r < 0.84 and S["text"]:
        T = tok(rng.choice(S["text"]))
        return T + " NOT IN (SELECT b8.btx FROM b b8" + rng.choice(
            ["", " WHERE b8.btx IS NOT NULL", " WHERE b8.btx > 't3'"]) + ")"
    if r < 0.9 and S["bool"]:
        B = tok(rng.choice(S["bool"]))
        return B + " NOT IN (SELECT b8.bnb FROM b b8 WHERE b8.bn > " + _ilit(rng) + ")"
    if r < 0.95 and S["num"]:
        N = tok(rng.choice(S["num"]))
        return N + " NOT IN (SELECT b8.bnum FROM b b8" + rng.choice(["", " WHERE b8.bn IS NOT NULL"]) + ")"
    return "NOT EXISTS (SELECT 1 FROM c c8 WHERE c8.cnn = " + X + ")"


def atom(rng, S, o, slots):
    ints = S["int"]
    X = tok(rng.choice(ints))
    Y = tok(rng.choice(ints))
    c = _ilit(rng)
    c2 = _ilit(rng)
    B = tok(rng.choice(S["bool"])) if (S["bool"] and rng.random() < 0.7) else "(" + X + " > " + c + ")"
    forms = [
        X + " IS NULL", X + " IS NOT NULL", "NOT (" + X + " IS NULL)", "NOT (" + X + " IS NOT NULL)",
        "ROW(" + X + ", " + Y + ") IS NULL", "ROW(" + X + ", " + Y + ") IS NOT NULL", "NOT ROW(" + X + ") IS NULL",
        "ROW(" + X + ", " + c + ") IS NOT NULL",
        B + " IS TRUE", B + " IS NOT TRUE", B + " IS FALSE", B + " IS NOT FALSE", B + " IS UNKNOWN",
        B + " IS NOT UNKNOWN",
        "(" + X + " = " + Y + ") IS NOT FALSE", "(" + X + " > " + c + ") IS UNKNOWN",
        X + " IS DISTINCT FROM " + Y, X + " IS NOT DISTINCT FROM " + Y, X + " IS DISTINCT FROM " + c,
        X + " IS NOT DISTINCT FROM NULL",
        "COALESCE(" + X + ", " + Y + ") IS NULL", "COALESCE(" + X + ", " + c + ") = " + c,
        "COALESCE(" + X + ", " + Y + ", " + c + ") > " + c2,
        "COALESCE(" + X + ", (SELECT max(b9.bn) FROM b b9 WHERE b9.bid = " + Y + ")) IS NOT NULL",
        "(CASE WHEN " + B + " THEN " + X + " ELSE " + Y + " END) IS NULL",
        "(CASE " + X + " WHEN " + c + " THEN " + Y + " ELSE " + X + " END) IS NOT NULL",
        "(CASE WHEN " + X + " > " + c + " THEN " + c + " ELSE " + Y + " END) IS NULL",
        "GREATEST(" + X + ", " + Y + ") IS NULL", "LEAST(" + X + ", " + c + ") IS NOT NULL",
        X + " = ANY (ARRAY[" + c + ", " + c2 + ", NULL])", X + " <> ALL (ARRAY[" + c + ", " + c2 + "])",
        X + " NOT IN (" + c + ", " + c2 + ")", X + " IN (" + c + ", NULL)",
        "nz(" + X + ") = " + c, "isn(" + X + ")", "NOT isn(" + X + ")",
        "ARRAY[" + X + "] IS NOT NULL", X + " > " + c, X + " <= " + Y,
        "EXISTS (SELECT 1 FROM b b8 WHERE b8.bid = " + X + " AND b8.bn IS NULL)",
        X + " IN (" + inner_int(rng, o, X) + ")",
    ]
    if S["text"]:
        T = tok(rng.choice(S["text"]))
        forms += [T + " IS NULL", "COALESCE(" + T + ", '') = ''", T + " COLLATE \"C\" > 't3'",
                  T + " = " + _tlit(rng), "(" + T + " LIKE 't1%') IS NOT TRUE", T + " IS DISTINCT FROM " + _tlit(rng)]
    if S["num"]:
        N = tok(rng.choice(S["num"]))
        forms += [N + " = " + _nlit(rng), N + " IS DISTINCT FROM " + _nlit(rng), "COALESCE(" + N + ", 0) = 0",
                  N + " IS NOT NULL"]
    if rng.random() < 0.25:
        return notin_atom(rng, S, o, slots)
    return rng.choice(forms)


def pred(rng, S, o, slots, depth=0):
    r = rng.random()
    if depth < 2 and r < 0.25:
        return "(" + pred(rng, S, o, slots, depth + 1) + " AND " + pred(rng, S, o, slots, depth + 1) + ")"
    if depth < 2 and r < 0.42:
        return "(" + pred(rng, S, o, slots, depth + 1) + " OR " + pred(rng, S, o, slots, depth + 1) + ")"
    if depth < 2 and r < 0.52:
        return "NOT (" + pred(rng, S, o, slots, depth + 1) + ")"
    return atom(rng, S, o, slots)


def generate(rng):
    setup, o = build_setup(rng)
    F, slots = shapes(rng, o)
    slots = list(slots)
    n = len(slots)
    S = {"int": [], "bool": [], "text": [], "num": []}
    for i in range(n):
        S[slots[i][1]].append(i)
    raw = [e for e, _, _ in slots]
    mm = ["m.s" + str(i) for i in range(n)]
    cte = "WITH m AS MATERIALIZED (SELECT " + ", ".join(raw[i] + " AS s" + str(i) for i in range(n)) + \
          " FROM " + F + ") "

    def sel_tpl():
        k = min(n, rng.randint(2, 4))
        return ", ".join(tok(i) for i in rng.sample(range(n), k))

    def plain(sel, where, tail=""):
        return "SELECT " + render(sel, raw) + " FROM " + F + " WHERE " + render(where, raw) + tail

    def diff(sel, where, tail=""):
        q = "SELECT " + render(sel, raw) + " FROM " + F + " WHERE " + render(where, raw) + render(tail, raw)
        qe = "SELECT " + render(sel, mm) + " FROM m WHERE " + render(where, mm) + render(tail, mm)
        return {"sql": cte + "((" + q + ") EXCEPT ALL (" + qe + ")) UNION ALL ((" + qe + ") EXCEPT ALL (" + q + "))",
                "expect_empty": True}

    ints = S["int"]
    X = tok(rng.choice(ints))
    Y = tok(rng.choice(ints))
    B = tok(rng.choice(S["bool"])) if S["bool"] else "(" + X + " > 0)"

    s1 = sel_tpl()
    p1 = pred(rng, S, o, slots)
    p2 = pred(rng, S, o, slots)
    pn = notin_atom(rng, S, o, slots)
    if rng.random() < 0.35:
        pn = "(" + pn + " AND " + atom(rng, S, o, slots) + ")"
    s3 = sel_tpl()
    agg = "count(*), count(" + X + "), count(" + Y + "), sum(" + X + ")"

    q1 = plain(s1, p1)
    q2 = "SELECT " + render(agg, raw) + " FROM " + F + " WHERE " + render(p2, raw)
    q3 = plain(s3, pn)

    extra = [diff(s1, p1), diff(s3, pn)]
    # aggregate simplification (count(x) -> count(*)) and COALESCE truncation inside aggregates
    agg2 = "count(" + X + "), count(COALESCE(" + Y + ", " + X + ")), count(CASE WHEN " + B + " THEN " + X + " END), count(*)"
    pa = pred(rng, S, o, slots) if rng.random() < 0.6 else "true"
    qa = "SELECT " + render(agg2, raw) + " FROM " + F + " WHERE " + render(pa, raw)
    qae = "SELECT " + render(agg2, mm) + " FROM m WHERE " + render(pa, mm)
    extra.append({"sql": cte + "((" + qa + ") EXCEPT ALL (" + qae + ")) UNION ALL ((" + qae + ") EXCEPT ALL (" + qa + "))",
                  "expect_empty": True})
    # grouping sets: grouping columns become nullable even when NOT NULL in the base table
    gs = rng.choice(["ROLLUP (" + X + ")", "CUBE (" + X + ", " + Y + ")", "GROUPING SETS ((" + X + "), ())"])
    gsel = X + ", " + X + " IS NULL, COALESCE(" + X + ", -99), count(*)"
    hav = rng.choice(["", " HAVING " + X + " IS NULL", " HAVING " + X + " IS NOT NULL",
                      " HAVING COALESCE(" + X + ", -99) = -99", " HAVING (" + X + " > 0) IS NOT TRUE"])
    pg = pred(rng, S, o, slots) if rng.random() < 0.4 else "true"
    tail = " GROUP BY " + gs + hav
    extra.append(diff(gsel, pg, tail))
    rng.shuffle(extra)
    k = rng.randint(1, 3)
    queries = [q1, q2, q3] + extra[:k]
    return {"setup": setup, "queries": queries}

import random

META = {
    "name": "hunt_pg4_f_not_clauses_converted_efficient_r1",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "convert_ANY_sublink_to_join(under_not=true) now builds JOIN_ANTI from NOT IN / NOT (x op ANY(...)) whenever "
        "sublink_testexpr_is_not_nullable (outer exprs via expr_is_nonnullable with the NOTNULL hash table: Var w/o "
        "nullingrels, Const, COALESCE/GREATEST/LEAST with one non-null arg, CASE, NullTest, BooleanTest, RelabelType) and "
        "query_outputs_are_not_nullable (catalog NOT NULL, strict WHERE/inner-ON quals via find_nonnullable_vars, "
        "join-alias/group flattening with NULL root) succeed. Unlike NOT EXISTS, these anti-joins can have a RHS that is "
        "a correlated (LATERAL) subquery, an aggregate/DISTINCT/LIMIT/window subquery, a VALUES or function RTE, an empty "
        "FROM (RTE_RESULT), a USING join alias, or a subselect that references outer-join-nullable rels of the parent. "
        "Earlier anti-join code (reduce_outer_joins, remove_useless_result_rtes, lateral/PHV placement, outer-join "
        "commutation, memoize singlerow, parallel hash right anti join) never saw these shapes, and the nullability "
        "proofs on raw parse trees (USING aliases of RIGHT/LEFT/FULL joins, NOT VALID NOT NULL, NO INHERIT NOT NULL with "
        "ONLY vs inherited scans, NOT NULL forced by qual on nullable side) may accept a NULL-producing operand. A wrong "
        "proof or a mishandled lateral anti-join gives rows that differ from the SubPlan form."
    ),
    "preconditions": (
        "NOT (ANY sublink) at top level of WHERE / inner-join ON / left-join ON (nullable side) / EXISTS subquery quals; "
        "btree/hash member operators (=,<,<=,>,>=, multi-column AND and RowCompare); outer operands provably non-null "
        "(NOT NULL columns of non-nullable rels, COALESCE(.., const), CASE with non-null arms, IS NULL tests); inner "
        "outputs bare Params of provably non-null subselect columns; testexpr contains parent Vars; non-volatile."
    ),
    "description": "NOT IN -> anti-join with lateral/aggregate/VALUES/RESULT inner sides vs SubPlan reference form",
}


def _int_edges():
    vals = []
    try:
        for s in EDGES["INTEGER"]:
            if "null" in str(s).lower():
                continue
            vals.append(str(s))
    except Exception:
        vals = []
    if not vals:
        vals = ["2147483647", "-2147483648", "0", "1", "-1"]
    return vals


def _setup(rng):
    na = rng.randint(1500, 3000)
    nb = rng.randint(2000, 4000)
    m1 = rng.choice([97, 300, 500, 701])
    m2 = rng.choice([113, 400, 600, 997])
    s = []
    for t in ("ta", "tb"):
        s.append(f"CREATE TABLE {t} (id int PRIMARY KEY, x int NOT NULL, y int, z int NOT NULL, "
                 f"t text NOT NULL, n numeric NOT NULL, f bool NOT NULL)")
    s.append(f"INSERT INTO ta SELECT i, (i * 7) % {m1}, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 300 END, i % 10, "
             f"'v' || (i % 50), (i % 40) / 4.0, (i % 3 = 0) FROM generate_series(1, {na}) i")
    s.append(f"INSERT INTO ta VALUES ({na + 1}, 2147483647, NULL, 0, 'zz', 0, true), "
             f"({na + 2}, -2147483648, -2147483648, 1, '', -1.50, false), "
             f"({na + 3}, 0, 2147483647, 2, 'v1', 1.0, true), ({na + 4}, 5, 5, 9, 'v5', 1.25, false)")
    s.append(f"INSERT INTO tb SELECT i, (i * 13) % {m2}, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 400 END, i % 12, "
             f"'v' || (i % 60), (i % 30) / 3.00, (i % 4 = 1) FROM generate_series(1, {nb}) i")
    s.append(f"INSERT INTO tb VALUES ({nb + 1}, 2147483647, NULL, 3, 'zz', 0.00, false), "
             f"({nb + 2}, -2147483648, 0, 4, 'v1', 1.000, true)")
    # small table with a NOT VALID not-null column w
    s.append("CREATE TABLE tc (id int PRIMARY KEY, x int NOT NULL, y int, z int NOT NULL, w int, "
             "t text NOT NULL, f bool NOT NULL)")
    edges = _int_edges()
    rows = []
    nc = rng.randint(12, 30)
    for i in range(1, nc + 1):
        x = rng.choice(edges + [str(rng.randint(-5, 600)) for _ in range(6)])
        y = rng.choice(["NULL", "NULL"] + edges + [str(rng.randint(-5, 400)) for _ in range(5)])
        w = rng.choice(["NULL", str(rng.randint(0, 50))])
        rows.append(f"({i}, {x}, {y}, {rng.randint(0, 11)}, {w}, 'v{rng.randint(0, 60)}', "
                    f"{rng.choice(['true', 'false'])})")
    # duplicates
    rows.append(f"({nc + 1}, 5, 5, 9, NULL, 'v5', false)")
    rows.append(f"({nc + 2}, 5, 5, 9, 1, 'v5', true)")
    s.append("INSERT INTO tc VALUES " + ", ".join(rows))
    s.append("ALTER TABLE tc ADD CONSTRAINT tc_w_nn NOT NULL w NOT VALID")
    s.append("CREATE TABLE te (id int, x int NOT NULL, y int, z int NOT NULL, t text NOT NULL, n numeric NOT NULL, "
             "f bool NOT NULL)")
    s.append("CREATE TABLE tp (id int, x int NOT NULL, y int, z int NOT NULL) PARTITION BY RANGE (z)")
    s.append("CREATE TABLE tp0 PARTITION OF tp FOR VALUES FROM (0) TO (5)")
    s.append("CREATE TABLE tp1 PARTITION OF tp FOR VALUES FROM (5) TO (10)")
    s.append("CREATE TABLE tpd PARTITION OF tp DEFAULT")
    s.append("INSERT INTO tp SELECT i, (i * 11) % 450, CASE WHEN i % 6 = 0 THEN NULL ELSE i END, i % 13 "
             "FROM generate_series(1, 1500) i")
    s.append("CREATE TABLE tinh (id int, x int NOT NULL NO INHERIT, z int NOT NULL)")
    s.append("CREATE TABLE tinh_c () INHERITS (tinh)")
    s.append("INSERT INTO tinh SELECT i, i * 3, i % 10 FROM generate_series(1, 60) i")
    s.append("INSERT INTO tinh_c VALUES (100, NULL, 1), (101, 7, 2), (102, NULL, 3), (103, 2147483647, 4)")
    s.append("CREATE INDEX tb_x ON tb (x)")
    s.append("CREATE INDEX tb_zx ON tb (z, x)")
    s.append("CREATE INDEX tc_z ON tc (z)")
    s.append("CREATE INDEX ta_y ON ta (y)")
    if rng.random() < 0.5:
        s.append("CREATE STATISTICS ta_st (ndistinct, dependencies) ON x, z FROM ta")
    for t in ("ta", "tb", "tc", "te", "tp", "tinh", "tinh_c"):
        s.append(f"ANALYZE {t}")
    return s


def _outer_int(rng, oa, nb):
    c = [f"{oa}.x", f"{oa}.x", f"COALESCE({oa}.y, 0)", f"COALESCE({oa}.y, {oa}.x)",
         f"CASE WHEN {oa}.y IS NULL THEN -1 ELSE {oa}.x END", f"GREATEST({oa}.y, {oa}.z)",
         f"LEAST({oa}.y, 100)", f"{oa}.z", f"{oa}.id", f"{oa}.y"]
    if nb:
        c += [f"COALESCE({nb}.y, {nb}.x, -7)", f"COALESCE({nb}.x, 0)", f"COALESCE({nb}.x, {oa}.x)",
              f"CASE WHEN {nb}.id IS NULL THEN {oa}.z ELSE {nb}.z END", f"GREATEST({nb}.x, 3)",
              f"{nb}.x"]
    return rng.choice(c)


def _inner_int(rng, oa, nb):
    k = rng.randint(0, 11)
    c = [
        "SELECT i.x FROM tb i",
        f"SELECT i.x FROM tb i WHERE i.z = {k}",
        "SELECT i.y FROM tb i WHERE i.y IS NOT NULL",
        f"SELECT i.y FROM tb i WHERE i.y > {k * 20}",
        f"SELECT COALESCE(i.y, -5) FROM tb i WHERE i.z < {k}",
        f"SELECT DISTINCT i.x FROM tb i WHERE i.z = {k}",
        "SELECT i.x FROM tb i GROUP BY i.x HAVING count(*) > 6",
        f"SELECT COALESCE(max(i.y), 0) FROM tb i WHERE i.z = {oa}.z",
        f"SELECT COALESCE(min(i.x), {oa}.z) FROM tb i WHERE i.z = {oa}.z AND i.y > {oa}.x",
        f"SELECT count(*) FROM tc k WHERE k.z = {oa}.z",
        f"SELECT k.x FROM tc k WHERE k.z = {oa}.z",
        f"SELECT k.y FROM tc k WHERE k.y = {oa}.y",
        f"SELECT k.y FROM tc k WHERE k.z = {oa}.z",
        f"SELECT COALESCE({oa}.y, 3)",
        "SELECT 7",
        f"SELECT {k}",
        "SELECT k.x FROM tc k JOIN tb i ON i.x = k.x",
        "SELECT d.y FROM tc k LEFT JOIN tb d ON k.x = d.x WHERE d.y > 0",
        "SELECT d.x FROM tc k LEFT JOIN tb d ON k.x = d.x",
        "SELECT d.x FROM tb d RIGHT JOIN tc k ON k.x = d.x AND d.z = 1 WHERE d.x = d.x",
        f"SELECT i.x FROM tb i ORDER BY i.x, i.id LIMIT {k * 10 + 1}",
        "SELECT e.x FROM te e",
        f"SELECT e.x FROM te e WHERE e.z = {oa}.z",
        "SELECT p.x FROM tp p WHERE p.z IN (1, 6, 11)",
        f"SELECT p.x FROM tp p WHERE p.z = {oa}.z",
        "SELECT h.x FROM ONLY tinh h",
        "SELECT h.x FROM tinh h",
        "SELECT h.x FROM tinh h WHERE h.x > 0",
        "SELECT COALESCE(sum(k.x) OVER (PARTITION BY k.z ORDER BY k.id), 0) FROM tc k",
        "SELECT v FROM (VALUES (1), (2), (5), (2147483647), (-2147483648)) vv(v) WHERE v IS NOT NULL",
        "SELECT v FROM (VALUES (1), (NULL::int), (5)) vv(v)",
        f"SELECT g FROM generate_series(0, {oa}.z) g WHERE g IS NOT NULL",
        "SELECT g FROM generate_series(1, 20) g WHERE g > 0",
        "SELECT x FROM tb i JOIN tc k USING (x)",
        "SELECT x FROM tc k LEFT JOIN tb i USING (x)",
        "SELECT x FROM tb i RIGHT JOIN tc k USING (x)",
        "SELECT x FROM tc k FULL JOIN te e USING (x)",
        "SELECT x FROM tc k FULL JOIN te e USING (x) WHERE x > 0",
        "SELECT k.w FROM tc k",
        f"SELECT i.x FROM tb i WHERE i.z = {oa}.z AND i.y NOT IN (SELECT k.x FROM tc k)",
        "SELECT i.x FROM tb i WHERE i.z IN (SELECT k.z FROM tc k WHERE k.y > 0)",
        f"SELECT CASE WHEN i.y IS NULL THEN 0 ELSE i.y END FROM tb i WHERE i.z = {k}",
        f"SELECT GREATEST(i.y, 0) FROM tb i WHERE i.z = {oa}.z",
        f"SELECT i.x FROM tb i WHERE i.y = {oa}.x",
        f"SELECT s.x FROM (SELECT i.x FROM tb i WHERE i.z = {k} OFFSET 0) s WHERE s.x IS NOT NULL",
    ]
    if nb:
        c += [f"SELECT k.x FROM tc k WHERE k.z = {nb}.z",
              f"SELECT COALESCE({nb}.y, 0)",
              f"SELECT COALESCE(max(k.y), {nb}.z, 0) FROM tc k WHERE k.x > {nb}.x",
              f"SELECT i.x FROM tb i WHERE i.id = {nb}.id + 1",
              f"SELECT COALESCE({nb}.x, k.x) FROM tc k WHERE k.z = {oa}.z"]
    return rng.choice(c)


def _inner_two(rng, oa, nb):
    k = rng.randint(0, 11)
    c = ["SELECT i.x, i.z FROM tb i",
         "SELECT k.x, k.z FROM tc k WHERE k.y > 0",
         f"SELECT i.x, COALESCE(i.y, i.z) FROM tb i WHERE i.z = {oa}.z",
         f"SELECT DISTINCT i.x, i.z FROM tb i WHERE i.y < {k * 30}",
         f"SELECT COALESCE(max(i.x), 0), COALESCE(min(i.z), {oa}.z) FROM tb i WHERE i.y = {oa}.y",
         "SELECT v, w FROM (VALUES (5, 9), (0, 2), (2147483647, 0)) vv(v, w) WHERE v > -10 AND w IS NOT NULL",
         "SELECT x, k.z FROM tb i RIGHT JOIN tc k USING (x)",
         "SELECT i.x, i.y FROM tb i",
         f"SELECT e.x, e.z FROM te e WHERE e.id = {oa}.id"]
    if nb:
        c.append(f"SELECT k.x, k.z FROM tc k WHERE k.y = {nb}.y")
    return rng.choice(c)


def _wrap(sub, ncols):
    cols = ", ".join(f"r.c{j}" for j in range(ncols))
    al = ", ".join(f"c{j}" for j in range(ncols))
    return f"SELECT {cols} FROM ({sub}) r({al})"


def _pred(rng, oa, nb):
    """returns (pred, reference pred that cannot be converted to an anti-join)"""
    kind = rng.random()
    if kind < 0.45:
        o = _outer_int(rng, oa, nb)
        s = _inner_int(rng, oa, nb)
        form = rng.choice(["in", "in", "in", "eq", "lt", "ge", "gt"])
        if form == "in":
            return f"{o} NOT IN ({s})", f"{o} NOT IN ({_wrap(s, 1)})"
        op = {"eq": "=", "lt": "<", "ge": ">=", "gt": ">"}[form]
        return f"NOT ({o} {op} ANY ({s}))", f"NOT ({o} {op} ANY ({_wrap(s, 1)}))"
    if kind < 0.65:
        o1 = _outer_int(rng, oa, nb)
        o2 = rng.choice([f"{oa}.z", f"COALESCE({oa}.y, 1)", f"{oa}.x"] + ([f"COALESCE({nb}.z, 0)"] if nb else []))
        s = _inner_two(rng, oa, nb)
        form = rng.choice(["in", "in", "lt", "ge", "eq"])
        if form == "in":
            return f"({o1}, {o2}) NOT IN ({s})", f"({o1}, {o2}) NOT IN ({_wrap(s, 2)})"
        op = {"lt": "<", "ge": ">=", "eq": "="}[form]
        return (f"NOT (({o1}, {o2}) {op} ANY ({s}))", f"NOT (({o1}, {o2}) {op} ANY ({_wrap(s, 2)}))")
    if kind < 0.78:
        src = nb if (nb and rng.random() < 0.6) else oa
        o = rng.choice([f"({src}.y IS NULL)", f"(({oa}.y > {rng.randint(0, 300)}) IS TRUE)",
                        f"(({src}.x > {oa}.z) IS NOT FALSE)", f"({oa}.f)", f"(({src}.y < 50) IS UNKNOWN)"])
        s = rng.choice([f"SELECT k.f FROM tc k WHERE k.z = {rng.randint(0, 11)}", "SELECT i.f FROM tb i WHERE i.z = 3",
                        f"SELECT k.f FROM tc k WHERE k.z = {oa}.z", "SELECT true", "SELECT i.f FROM tb i WHERE i.id < 0",
                        f"SELECT k.y IS NULL FROM tc k WHERE k.x > {oa}.x"])
        return f"{o} NOT IN ({s})", f"{o} NOT IN ({_wrap(s, 1)})"
    if kind < 0.9:
        o = rng.choice([f"{oa}.n", f"COALESCE({nb}.n, 0.0)" if nb else f"{oa}.n", f"GREATEST({oa}.n, 2.50)"])
        s = rng.choice([f"SELECT i.n FROM tb i WHERE i.z = {rng.randint(0, 11)}",
                        "SELECT DISTINCT i.n FROM tb i WHERE i.id % 9 = 0",
                        f"SELECT COALESCE(avg(i.n), 0) FROM tb i WHERE i.z = {oa}.z",
                        "SELECT v FROM (VALUES (1.0), (2.500), (0.00)) vv(v) WHERE v >= 0",
                        f"SELECT i.n FROM tb i WHERE i.x = {oa}.x"])
        return f"{o} NOT IN ({s})", f"{o} NOT IN ({_wrap(s, 1)})"
    o = rng.choice([f"{oa}.t", f"COALESCE({nb}.t, 'none')" if nb else f"{oa}.t", f"COALESCE({oa}.t, {oa}.t)"])
    s = rng.choice(["SELECT i.t FROM tb i WHERE i.id % 7 = 0", "SELECT k.t FROM tc k",
                    f"SELECT k.t FROM tc k WHERE k.z = {oa}.z", "SELECT DISTINCT i.t FROM tb i WHERE i.z > 5",
                    "SELECT x FROM (VALUES ('v1'), ('zz'), ('')) vv(x) WHERE x IS NOT NULL"])
    return f"{o} NOT IN ({s})", f"{o} NOT IN ({_wrap(s, 1)})"


def _context(rng):
    """returns (builder(p) -> (from_where_sql), cols, aggcols, oa, nb)"""
    c = rng.randint(1, 8)
    d = rng.randint(0, 3)
    if c == 1:
        return (lambda p: f"FROM ta o WHERE {p}", "o.id, o.x, o.y", "count(*), sum(o.x::bigint), max(o.id)", "o", None)
    if c == 2:
        return (lambda p: f"FROM ta o LEFT JOIN tb ob ON ob.id = o.id + {d} WHERE {p}",
                "o.id, o.x, ob.id, ob.y", "count(*), sum(ob.x::bigint), count(ob.id)", "o", "ob")
    if c == 3:
        return (lambda p: f"FROM ta o JOIN tc k0 ON o.z = k0.z AND {p}", "o.id, k0.id",
                "count(*), sum(o.x::bigint + k0.id)", "o", None)
    if c == 4:
        return (lambda p: f"FROM tc k0 LEFT JOIN ta o ON k0.z = o.z AND o.id < 300 AND {p}", "k0.id, o.id",
                "count(*), count(o.id), sum(o.id)", "o", None)
    if c == 5:
        return (lambda p: f"FROM tc k0 LEFT JOIN (SELECT o.* FROM ta o WHERE {p}) s "
                          f"ON s.z = k0.z AND s.id < 400", "k0.id, s.id",
                "count(*), count(s.id), sum(s.x::bigint)", "o", None)
    if c == 6:
        return (lambda p: f"FROM ta o WHERE EXISTS (SELECT 1 FROM tb w WHERE w.id = o.id + {d} AND {p})",
                "o.id, o.x", "count(*), sum(o.x::bigint)", "w", None)
    if c == 7:
        return (lambda p: f"FROM tb o LEFT JOIN ta ob ON ob.x = o.id AND ob.z = {d} WHERE {p}",
                "o.id, ob.id", "count(*), count(ob.id), sum(o.x::bigint)", "o", "ob")
    return (lambda p: f"FROM tc ob FULL JOIN ta o ON o.id = ob.x WHERE {p}",
            "o.id, ob.id", "count(*), count(o.id), count(ob.id)", "o", "ob")


def generate(rng):
    setup = _setup(rng)
    queries = []
    build, cols, aggs, oa, nb = _context(rng)
    p1, r1 = _pred(rng, oa, nb)
    if rng.random() < 0.35:
        p1b, r1b = _pred(rng, oa, nb)
        p1, r1 = f"{p1} AND {p1b}", f"{r1} AND {r1b}"
    build2, cols2, aggs2, oa2, nb2 = _context(rng)
    p2, r2 = _pred(rng, oa2, nb2)
    # first three: deterministic, no LIMIT (oracle targets)
    queries.append(f"SELECT {cols} {build(p1)}")
    queries.append(f"SELECT {aggs2} {build2(p2)}")
    queries.append(f"SELECT {cols2} {build2(p2)}")
    # self-checks: anti-join form vs SubPlan form
    q1, q1r = f"SELECT {cols} {build(p1)}", f"SELECT {cols} {build(r1)}"
    queries.append({"sql": f"(({q1}) EXCEPT ALL ({q1r})) UNION ALL (({q1r}) EXCEPT ALL ({q1}))",
                    "expect_empty": True})
    q2, q2r = f"SELECT {cols2} {build2(p2)}", f"SELECT {cols2} {build2(r2)}"
    queries.append({"sql": f"(({q2}) EXCEPT ALL ({q2r})) UNION ALL (({q2r}) EXCEPT ALL ({q2}))",
                    "expect_empty": True})
    if rng.random() < 0.5:
        qa, qar = f"SELECT {aggs} {build(p1)}", f"SELECT {aggs} {build(r1)}"
        queries.append({"sql": f"(({qa}) EXCEPT ALL ({qar})) UNION ALL (({qar}) EXCEPT ALL ({qa}))",
                        "expect_empty": True})
    return {"setup": setup, "queries": queries}

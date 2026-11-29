import random

META = {
    "name": "hunt_pg3_equivclass_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "add_child_rel_pathkey_equivalences (new in 19) is called from generate_grouped_paths for "
        "every OTHER rel (partition child, partitionwise child join, UNION ALL member) that gets an "
        "eager-aggregation grouped rel. It adds child EC members to the group-pathkey ECs. Those ECs "
        "can be created late by make_pathkeys_for_sortclauses for extra grouping keys (join columns "
        "that are not in GROUP BY). The child expression is translated with "
        "adjust_appendrel_attrs_multilevel and stored under the first child relid. For UNION ALL members "
        "that expression can be a Const or a non-Var expression (k+0, 3, 's9'). For multi-level "
        "partitions it goes through an intermediate parent. For child joins the EC can also hold "
        "members of the other join side, constants (dm.k = 5) or merged ECs (f.k = dm.k AND dm.k = f.g). "
        "I expect sorted partial-aggregate paths on child rels to be built with a wrong or missing "
        "member. That would show up as 'could not find pathkey item to sort', 'variable not found in "
        "subplan target list', an assertion failure, or a wrong grouping, i.e. results that differ "
        "from the same query with eager aggregation disabled by HAVING GROUPING(k)=0."
    ),
    "preconditions": (
        "enable_eager_aggregate is on (default). GROUP BY on plain Vars of equal-image types (int, "
        "text with the default collation, date, bool). No grouping sets, no ordered or DISTINCT "
        "aggregates, no SRFs. Only partial-capable aggregates (count, sum, min, max, avg, bool_or), "
        "all over ONE base rel that is not on the nullable side of an outer join and not on the inner "
        "side of a semi join. At least two base rels. Grouped child rels come from partitioned tables "
        "(range/list/hash, a hash sub-partition, a default partition) with enable_partitionwise_join "
        "and enable_partitionwise_aggregate set, from pulled-up UNION ALL subqueries with constant or "
        "expression members, and from lateral UNION ALL. Group size is >= min_eager_agg_group_size "
        "(large tables, or the setting is lowered). hashagg is sometimes off to force the sorted path "
        "that needs the child pathkeys."
    ),
    "description": "eager aggregation on partition children / child joins / UNION ALL members with extra grouping keys, self-checked against a GROUPING() fence",
}

AGG_TEMPL = [
    "count(*)", "count({a}.{v})", "sum({a}.{v})", "min({a}.{v})", "max({a}.s)",
    "avg({a}.{v})", "bool_or({a}.{v} > 0)", "max({a}.d)",
    "sum({a}.{v}) FILTER (WHERE {a}.s IS DISTINCT FROM 's1')", "min({a}.k)",
]
VCOL = {"f": "v", "dm": "w", "u": "v", "x": "v"}
KEYS = {
    "f": ["f.g", "f.s", "f.d", "f.k"],
    "dm": ["dm.w", "dm.g", "dm.k", "dm.s", "dm.d"],
    "e": ["e.name", "e.flag", "e.g"],
    "u": ["u.g", "u.s", "u.k", "u.d"],
    "x": ["x.s", "x.g", "x.d"],
}


def parted(name, cols, scheme, sub, dflt):
    if scheme == "none":
        return [f"CREATE TABLE {name} ({cols})"]
    out = []
    if scheme == "range":
        out.append(f"CREATE TABLE {name} ({cols}) PARTITION BY RANGE (k)")
        bounds = ["FROM (MINVALUE) TO (0)", "FROM (0) TO (10)", "FROM (10) TO (25)", "FROM (25) TO (MAXVALUE)"]
    elif scheme == "list":
        out.append(f"CREATE TABLE {name} ({cols}) PARTITION BY LIST (s)")
        bounds = ["IN ('s0', 's1')", "IN ('s2', 's3')", "IN (NULL, 's4')"]
    else:
        out.append(f"CREATE TABLE {name} ({cols}) PARTITION BY HASH (k)")
        bounds = [f"WITH (MODULUS 3, REMAINDER {r})" for r in range(3)]
    for i, b in enumerate(bounds):
        if sub and i == 1:
            out.append(f"CREATE TABLE {name}_p{i} PARTITION OF {name} FOR VALUES {b} PARTITION BY HASH (g)")
            out.append(f"CREATE TABLE {name}_p{i}a PARTITION OF {name}_p{i} FOR VALUES WITH (MODULUS 2, REMAINDER 0)")
            out.append(f"CREATE TABLE {name}_p{i}b PARTITION OF {name}_p{i} FOR VALUES WITH (MODULUS 2, REMAINDER 1)")
        else:
            out.append(f"CREATE TABLE {name}_p{i} PARTITION OF {name} FOR VALUES {b}")
    if dflt:
        out.append(f"CREATE TABLE {name}_pd PARTITION OF {name} DEFAULT")
    return out


def generate(rng):
    int_edges = [x for x in EDGES["INTEGER"] if "null" not in x.lower()] or ["2147483647", "-2147483648"]

    scheme = rng.choice(["range", "range", "list", "hash", "hash", "none"])
    dflt = scheme == "list" or (scheme == "range" and rng.random() < 0.5)
    sub_f = rng.random() < 0.4
    null_k_ok = scheme in ("hash", "list", "none") or dflt
    pk = "s" if scheme == "list" else "k"
    dm_parted = scheme != "none" and rng.random() < 0.7

    K = rng.choice([20, 40, 60])
    G = rng.choice([5, 8, 12])
    N = rng.choice([0, 400, 2000, 4000, 4000]) if rng.random() < 0.08 else rng.choice([400, 2000, 4000])
    M = rng.choice([0, 15, 60, 200, 200])
    K2 = M if rng.random() < 0.5 else max(1, M // 2)

    setup = []
    setup += parted("f", "k int, g int, v int, s text, d date", scheme, sub_f, dflt)
    setup += parted("dm", "k int, g int, w int, s text, d date",
                    scheme if dm_parted else "none", rng.random() < 0.4, dflt)
    setup.append("CREATE TABLE e (g int PRIMARY KEY, name text, flag bool)")
    setup.append("CREATE TABLE fa (k int, g int, v int, s text, d date)")
    setup.append("CREATE TABLE fb (k int, g int, v int, s text, d date)")

    kx = f"CASE WHEN i % 23 = 0 THEN NULL ELSE (i % {K}) - 3 END" if (null_k_ok and rng.random() < 0.7) else f"(i % {K}) - 3"
    gx = f"CASE WHEN i % 17 = 0 THEN NULL ELSE i % {G} END"
    vx = "CASE WHEN i % 11 = 0 THEN NULL ELSE (i * 37) % 1000 - 500 END"
    sx = "CASE WHEN i % 19 = 0 THEN NULL ELSE 's' || (i % 6) END"
    dx = "date '2020-01-01' + (i % 30)"
    if N > 0:
        setup.append(f"INSERT INTO f SELECT {kx}, {gx}, {vx}, {sx}, {dx} FROM generate_series(1, {N}) i")
        rows = []
        for _ in range(rng.randint(1, 2)):
            rows.append(f"({rng.choice(int_edges)}, 1, {rng.choice(int_edges)}, 's1', date '2020-01-02')")
        rows.append(f"({rng.randint(0, 9)}, NULL, NULL, 's4', NULL)")
        setup.append("INSERT INTO f VALUES " + ", ".join(rows))
        setup.append(f"INSERT INTO f SELECT * FROM f WHERE k = {rng.randint(0, 9)}")
    dm_edge = False
    if M > 0:
        setup.append(
            f"INSERT INTO dm SELECT (i % {K2}) - 3, i % {G}, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 9 END, "
            f"CASE WHEN i % 13 = 0 THEN NULL ELSE 's' || (i % 6) END, {dx} FROM generate_series(1, {M}) i")
        if rng.random() < 0.5:
            dm_edge = True
            setup.append(f"INSERT INTO dm VALUES ({rng.choice(int_edges)}, 1, NULL, 's1', date '2020-01-02')")
    setup.append(f"INSERT INTO e SELECT i, 'n' || (i % 3), i % 2 = 0 FROM generate_series(0, {G - 2}) i")
    for t in ("fa", "fb"):
        n = rng.choice([0, 150, 400])
        if n:
            setup.append(f"INSERT INTO {t} SELECT (i % 30) - 3, i % {G}, {vx}, {sx}, {dx} FROM generate_series(1, {n}) i")
    setup.append("CREATE INDEX ON f (k)")
    setup.append("CREATE INDEX ON f (g, k)")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON fa (g)")
    if K2 == M and M > 0 and not dm_edge and (not dm_parted or pk == "k") and rng.random() < 0.6:
        setup.append("CREATE UNIQUE INDEX ON dm (k)")
    else:
        setup.append("CREATE INDEX ON dm (k)")
    for t in ("f", "dm", "e", "fa", "fb"):
        setup.append(f"ANALYZE {t}")
    setup.append("SET enable_partitionwise_join = on")
    if rng.random() < 0.7:
        setup.append("SET enable_partitionwise_aggregate = on")
    if rng.random() < 0.6:
        setup.append(f"SET min_eager_agg_group_size = {rng.choice([0, 1, 2])}")
    if rng.random() < 0.45:
        setup.append("SET enable_hashagg = off")
    if rng.random() < 0.25:
        setup.append("SET enable_hashjoin = off")

    def kval():
        return rng.randint(-3, K - 4)

    def pred1(a):
        v = VCOL.get(a, "v")
        n = rng.randint(0, G)
        c = rng.randint(-50, 50)
        ed = rng.choice(int_edges)
        opts = [
            f"{a}.{v} IS NOT NULL", f"{a}.{v} IS NULL", f"{a}.{v} > {c}", f"COALESCE({a}.{v}, 0) <> {c}",
            f"{a}.s IS DISTINCT FROM 's{n % 6}'", f"NOT ({a}.g = {n})", f"{a}.g IN ({n}, {n + 1})",
            f"{a}.k <> {ed}", f"{a}.k < {ed}", f"{a}.k >= {ed}", f"{a}.s IS NULL",
            f"CASE WHEN {a}.{v} > 0 THEN {a}.g END = {n}",
            f"{a}.g NOT IN (SELECT e2.g FROM e e2 WHERE NOT e2.flag)",
            f"EXISTS (SELECT 1 FROM e e2 WHERE e2.g = {a}.g AND e2.flag)",
            f"{a}.k IN (SELECT dm2.k FROM dm dm2 WHERE dm2.w > {abs(c) % 9})",
            f"{a}.k = {kval()}", f"{a}.d IS DISTINCT FROM date '2020-01-0{1 + n % 9}'",
            f"{a}.g IS NOT NULL",
        ]
        return rng.choice(opts)

    def combine(ps):
        if len(ps) >= 2 and rng.random() < 0.25:
            return f"({ps[0]} OR {ps[1]})" + "".join(f" AND {p}" for p in ps[2:])
        return " AND ".join(ps)

    def jc():
        c = f"f.{pk} = dm.{pk}"
        if pk == "s":
            c += " AND f.k = dm.k"
        if rng.random() < 0.3:
            c += " AND f.g = dm.g"
        return c

    def cross_f_dm():
        n = rng.randint(0, G)
        return rng.choice([
            "f.g = dm.g", "f.s = dm.s", f"dm.k = {kval()}", "f.k = dm.g", f"f.k = {kval()}",
            f"dm.g = f.g AND f.g = {n}", "COALESCE(dm.w, -1) = f.g", "dm.w IS DISTINCT FROM f.g",
            "NOT (dm.w > 5)", "COALESCE(dm.w, -1) >= 0", "dm.s IS DISTINCT FROM 's2'",
        ])

    def aggs_for(a):
        v = VCOL.get(a, "v")
        picks = rng.sample(AGG_TEMPL, rng.randint(1, 3))
        return [p.format(a=a, v=v) for p in picks]

    def having_for(a):
        if rng.random() >= 0.3:
            return ""
        v = VCOL.get(a, "v")
        return rng.choice(["count(*) > 1", f"sum({a}.{v}) IS NOT NULL",
                           f"min({a}.{v}) < {rng.randint(-100, 100)}", f"count({a}.{v}) >= 1"])

    def pick_keys(pools):
        pool = []
        for p in pools:
            for k in KEYS[p]:
                if k not in pool:
                    pool.append(k)
        return rng.sample(pool, min(len(pool), rng.randint(1, 2)))

    def union_sql():
        first = rng.choice(["SELECT k, g, v, s, d FROM f", "SELECT k, 3 AS g, v, s, d FROM fa"])
        rest = ["SELECT k, g, v, s, d FROM f", "SELECT k, 3, v, s, d FROM fa",
                "SELECT k + 0, g, v, 's9'::text, d FROM fb", "SELECT k, g, NULL::int, s, d FROM fa WHERE v > 0",
                "SELECT k, g, w, s, d FROM dm"]
        rest = [r for r in rest if r.replace(" AS g", "") != first.replace(" AS g", "")]
        mem = [first] + rng.sample(rest, rng.randint(1, 2))
        return " UNION ALL ".join(mem)

    def lateral_sql():
        mem = ["SELECT f.k, f.g, f.v, f.s, f.d FROM f WHERE f.g = e.g",
               "SELECT fa.k, 3, fa.v, fa.s, fa.d FROM fa WHERE fa.g = e.g",
               "SELECT fb.k, fb.g, fb.v, 's9'::text, fb.d FROM fb WHERE fb.k = e.g"]
        return " UNION ALL ".join([mem[0]] + rng.sample(mem[1:], rng.randint(1, 2)))

    def spec():
        shape = rng.choice(["inner", "inner", "left", "left", "full", "semi", "union", "union", "lateral", "ecmerge", "ecmerge"])
        if shape == "inner":
            ag = "f" if rng.random() < 0.7 else "dm"
            other = "dm" if ag == "f" else "f"
            frm = f"f JOIN dm ON {jc()}"
            pools = [other]
            if rng.random() < 0.4:
                frm += f" JOIN e ON e.g = {rng.choice(['f', 'dm'])}.g"
                pools.append("e")
            if rng.random() < 0.3:
                pools.append(ag)
            ps = [rng.choice([pred1("f"), pred1("dm"), cross_f_dm()]) for _ in range(rng.randint(1, 3))]
        elif shape == "left":
            ag = "f"
            if rng.random() < 0.5:
                frm = f"f LEFT JOIN dm ON {jc()}"
            else:
                frm = f"dm RIGHT JOIN f ON {jc()}"
            pools = ["dm"]
            r = rng.random()
            if r < 0.3:
                frm += " LEFT JOIN e ON e.g = dm.g"
                pools.append("e")
            elif r < 0.5:
                frm += " JOIN e ON e.g = f.g"
                pools.append("e")
            if rng.random() < 0.3:
                pools.append("f")
            ps = [rng.choice([pred1("f"), pred1("dm"), cross_f_dm(), "dm.k IS NULL", "dm.w IS NULL"]) for _ in range(rng.randint(1, 2))]
        elif shape == "full":
            ag = "f"
            frm = f"f FULL JOIN dm ON {jc()}"
            pools = ["dm", "f"]
            kv = kval()
            ps = [rng.choice([f"COALESCE(f.k, dm.k) = {kv}", "COALESCE(f.k, dm.k) IS NOT NULL",
                              f"f.k = {kv}", f"dm.k = {kv}", "f.k IS NULL", pred1("f")])]
        elif shape == "semi":
            ag = "f"
            frm = "f JOIN e ON e.g = f.g"
            pools = ["e"] + (["f"] if rng.random() < 0.4 else [])
            c = rng.randint(0, 8)
            ps = [rng.choice([
                f"f.k IN (SELECT dm.k FROM dm WHERE dm.w IS NOT NULL AND dm.w > {c})",
                "EXISTS (SELECT 1 FROM dm WHERE dm.k = f.k AND dm.g = f.g)",
                "NOT EXISTS (SELECT 1 FROM dm WHERE dm.k = f.k AND dm.w IS NULL)",
                "f.k NOT IN (SELECT dm.k FROM dm WHERE dm.k IS NOT NULL AND dm.w = 3)",
                f"f.s IN (SELECT dm.s FROM dm WHERE dm.k = {kval()})",
            ])]
            if rng.random() < 0.5:
                ps.append(pred1("f"))
        elif shape == "union":
            ag = "u"
            frm = f"({union_sql()}) u JOIN dm ON u.k = dm.k"
            pools = ["dm"]
            if rng.random() < 0.4:
                frm += " JOIN e ON e.g = u.g"
                pools.append("e")
            if rng.random() < 0.4:
                pools.append("u")
            ps = [rng.choice([pred1("u"), pred1("dm"), "u.g = dm.g", "u.g = 3", "dm.g = 3 AND u.g = dm.g",
                              "u.s IS DISTINCT FROM 's9'", f"u.k = {kval()}"]) for _ in range(rng.randint(1, 2))]
        elif shape == "lateral":
            ag = "x"
            frm = rng.choice([f"e CROSS JOIN LATERAL ({lateral_sql()}) x",
                              f"e JOIN LATERAL ({lateral_sql()}) x ON x.k IS NOT NULL"])
            pools = ["e"] + (["x"] if rng.random() < 0.4 else [])
            ps = [rng.choice([pred1("x"), "e.flag", "NOT e.flag", "x.g = e.g", "x.s IS DISTINCT FROM e.name"])]
        else:
            ag = "f"
            frm = "f JOIN dm ON f.k = dm.k"
            n = rng.randint(0, G)
            ps = [rng.choice(["dm.k = f.g", f"dm.g = f.g AND f.g = {n}", "f.g = dm.w AND dm.w = f.k",
                              "f.k = dm.k AND dm.k = 3", "dm.g = f.k"])]
            if rng.random() < 0.4:
                ps.append(pred1("f"))
            keys = rng.choice([["f.g"], ["dm.k"], ["dm.w"], ["f.k", "dm.g"], ["dm.g"], ["dm.k", "f.s"]])
            return {"keys": keys, "aggs": aggs_for(ag), "frm": frm, "where": combine(ps), "having": having_for(ag)}
        keys = pick_keys(pools)
        return {"keys": keys, "aggs": aggs_for(ag), "frm": frm, "where": combine(ps), "having": having_for(ag)}

    def render(q, fence=False, order=True):
        s = f"SELECT {', '.join(q['keys'] + q['aggs'])} FROM {q['frm']}"
        if q["where"]:
            s += f" WHERE {q['where']}"
        s += f" GROUP BY {', '.join(q['keys'])}"
        h = q["having"]
        if fence:
            g = f"GROUPING({q['keys'][0]}) = 0"
            h = f"({h}) AND {g}" if h else g
        if h:
            s += f" HAVING {h}"
        if order:
            s += f" ORDER BY {', '.join(q['keys'])}"
        return s

    def selfcheck(q):
        a = render(q, False, False)
        b = render(q, True, False)
        return {"sql": f"(({a}) EXCEPT ALL ({b})) UNION ALL (({b}) EXCEPT ALL ({a}))", "expect_empty": True}

    specs = [spec() for _ in range(3)]
    queries = [render(s) for s in specs]
    queries.append(selfcheck(specs[0]))
    queries.append(selfcheck(specs[1]))
    if rng.random() < 0.5:
        queries.append(selfcheck(specs[2]))
    return {"setup": setup, "queries": queries}

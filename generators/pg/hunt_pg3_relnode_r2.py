import random

META = {"name": "hunt_pg3_relnode_r2", "author_model": "claude-sonnet",
        "target": {},
        "hypothesis": "Eager aggregation (build_simple_grouped_rel/create_rel_agg_info/init_grouping_targets) pushes partial aggregation below joins. Expect breakage when grouping keys are cross-type or collation-sensitive join keys, when aggregates reference columns nullable via outer joins, when joins are semi/anti/lateral, when join clauses are non-strict or contain expressions, or when grouping sets / filters / ordered aggregates sit above the join.",
        "preconditions": "GROUP BY over a join of a big fact table with dimension tables, aggregates (sum/count/min/max/avg) whose args come from one side, equality joins on btree-able keys with equalimage, various join types; enough rows for min_eager_agg_group_size.",
        "description": "eager aggregation over inner/outer/semi/lateral joins with varied key types and collations"}


def generate(rng):
    nf = rng.choice([3000, 5000])
    nd = rng.choice([20, 50, 200])
    keytype = rng.choice(["int", "bigint", "text", "textC", "numeric", "float"])
    kt = {"int": "int", "bigint": "bigint", "text": "text", "textC": 'text COLLATE "C"',
          "numeric": "numeric", "float": "float8"}[keytype]

    def kexpr(col, mod):
        if keytype in ("int", "bigint"):
            return f"({col} % {mod})"
        if keytype in ("text", "textC"):
            return f"('k' || ({col} % {mod}))"
        if keytype == "numeric":
            return f"(({col} % {mod})::numeric)"
        return f"(CASE WHEN {col} % {mod} = 0 THEN -0.0::float8 ELSE ({col} % {mod})::float8 END)"

    uq = rng.choice(["PRIMARY KEY", "UNIQUE", ""])
    setup = [
        f"CREATE TABLE f (id int PRIMARY KEY, k {kt}, k2 int, v int, w numeric, s text)",
        f"INSERT INTO f SELECT g, {kexpr('g', nd + 3)}, CASE WHEN g % 17 = 0 THEN NULL ELSE g % 7 END, "
        f"CASE WHEN g % 13 = 0 THEN NULL ELSE g % 100 END, (g % 9) * 1.50, 'x' || (g % 5) FROM generate_series(1, {nf}) g",
        f"INSERT INTO f VALUES ({nf+1}, NULL, NULL, NULL, NULL, NULL), ({nf+2}, NULL, 1, 2147483647, 1.0, 'X0')",
        f"CREATE TABLE d (id int {uq if uq else ''}, k {kt}, g int, name text)",
        f"INSERT INTO d SELECT g, {kexpr('g', nd)}, g % 4, 'n' || (g % 6) FROM generate_series(1, {nd}) g",
        "INSERT INTO d VALUES (0, NULL, NULL, NULL)",
        f"CREATE TABLE e (id int, k {kt}, k2 int, z int)",
        f"INSERT INTO e SELECT g, {kexpr('g', nd // 2 + 1)}, g % 7, g % 11 FROM generate_series(1, {nd * 3}) g",
        "INSERT INTO e VALUES (NULL, NULL, NULL, NULL)",
        "CREATE TABLE emp (a int)",
        "CREATE INDEX ON f (k)", "CREATE INDEX ON e (k)",
        "ANALYZE f", "ANALYZE d", "ANALYZE e", "ANALYZE emp",
    ]
    if rng.random() < 0.4:
        setup.append("CREATE STATISTICS st1 ON k, k2 FROM f")
        setup.append("ANALYZE f")

    jt = rng.choice(["JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"])
    jt2 = rng.choice(["JOIN", "LEFT JOIN"])
    aggs = [
        "sum(f.v)", "count(*)", "count(f.v)", "min(f.v)", "max(f.w)", "avg(f.v)", "sum(f.w)",
        "sum(f.v) FILTER (WHERE f.k2 > 2)", "count(f.k2)", "sum(f.v + 1)", "sum(coalesce(f.v, 0))",
        "max(f.s)", "bool_and(f.v > 3)", "sum(f.v * f.k2)", "min(f.s COLLATE \"C\")",
    ]
    ag = rng.sample(aggs, 3)
    agl = ", ".join(ag)
    gk = rng.choice(["d.k", "d.g", "d.name", "d.k, d.g", "f.k", "d.id", "e.k2", "d.g, e.k2"])
    if "e." in gk:
        gk = "d.g"

    def where():
        return rng.choice([
            "TRUE", "d.g IS NOT NULL", "d.g IS NULL", "f.v IS DISTINCT FROM 5",
            "coalesce(d.g, 9) > 1", "NOT (d.name = 'n1')", "d.g IN (1, 2)",
            "d.g NOT IN (SELECT z FROM e WHERE z IS NOT NULL)",
            "EXISTS (SELECT 1 FROM e WHERE e.k = f.k)",
            "f.v < 2147483647", "(CASE WHEN d.g > 1 THEN true ELSE false END)",
            "f.v > 50 OR d.g IS NULL", "d.name IS NOT NULL",
        ])

    qs = []
    base_join = f"f {jt} d ON f.k = d.k"
    qs.append(f"SELECT {gk}, {agl} FROM {base_join} WHERE {where()} GROUP BY {gk}")
    three = f"f {jt} d ON f.k = d.k {jt2} e ON e.k = d.k AND e.k2 IS NOT DISTINCT FROM f.k2"
    qs.append(f"SELECT {gk}, {rng.choice(ag)}, count(e.z) FROM {three} WHERE {where()} GROUP BY {gk}")
    cj = rng.choice(["f.k = d.k AND f.k2 = d.g", "f.k = d.k AND f.v > d.g", "f.k = d.k OR f.k2 = d.g",
                     "f.k = d.k AND d.g IS NOT NULL", "f.k = d.k AND (d.g + f.k2) > 3"])
    qs.append(f"SELECT {gk}, {agl} FROM f {jt} d ON {cj} GROUP BY {gk} HAVING count(*) > 0")
    # semi / anti
    sj = rng.choice(["EXISTS", "NOT EXISTS", "IN", "NOT IN"])
    if sj in ("EXISTS", "NOT EXISTS"):
        sub = f"{sj} (SELECT 1 FROM e WHERE e.k = f.k AND e.z > 3)"
    else:
        sub = f"f.k2 {sj} (SELECT z FROM e WHERE z IS NOT NULL)"
    qs.append(f"SELECT f.k2, sum(f.v), count(*), min(d.g) FROM f LEFT JOIN d ON d.k = f.k WHERE {sub} GROUP BY f.k2")
    # lateral / grouping sets / cube
    qs.append(f"SELECT d.g, f.k2, sum(f.v), count(*) FROM f {jt} d ON f.k = d.k GROUP BY GROUPING SETS ((d.g), (f.k2), ())")
    qs.append(f"SELECT d.g, x.s, count(*) FROM d, LATERAL (SELECT sum(f.v) AS s FROM f WHERE f.k = d.k) x GROUP BY d.g, x.s")
    # self-check: eager vs materialized barrier
    sel = f"{gk}, {', '.join(ag[:2])}"
    q = f"SELECT {sel} FROM {base_join} WHERE {where()} GROUP BY {gk}"
    cols = ", ".join(f"c{i}" for i in range(len(gk.split(",")) + 2))
    # barrier version: join materialized, then group
    gparts = [x.strip() for x in gk.split(",")]
    inner_cols = ", ".join(f"{p} AS g{i}" for i, p in enumerate(gparts))
    ex = rng.choice(ag[:2])
    agsub = ex
    for c in ["f.v", "f.w", "f.k2", "f.s"]:
        agsub = agsub.replace(c, "j" + c[2:])
    wh = where()
    q1 = f"SELECT {gk}, {ex} FROM {base_join} WHERE {wh} GROUP BY {gk}"
    outer_g = ", ".join(f"g{i}" for i in range(len(gparts)))
    q2 = (f"WITH j AS MATERIALIZED (SELECT {inner_cols}, f.v AS jv, f.w AS jw, f.k2 AS jk2, f.s AS js "
          f"FROM {base_join} WHERE {wh}) SELECT {outer_g}, {agsub} FROM j GROUP BY {outer_g}")
    qs_check = {"sql": f"(({q1}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q1}))", "expect_empty": True}

    rng.shuffle(qs)
    out = qs[:4]
    out.append(qs_check)
    return {"setup": setup, "queries": out}

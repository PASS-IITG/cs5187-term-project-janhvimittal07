import random

META = {
    "name": "hunt_pg2_initsplan_r1",
    "author_model": "claude-opus",
    "target": {"settings": ["enable_eager_aggregate"]},
    "hypothesis": (
        "setup_eager_aggregation/create_grouping_expr_infos only check the TOP-LEVEL grouping Vars (plain Var, "
        "btree equalimage, EC lookup via get_eclass_for_sortgroupclause). Grouped paths for appendrel children "
        "(pulled-up UNION ALL arms, partitions) reuse the parent's RelAggInfo through "
        "adjust_appendrel_attrs_multilevel, so a child can end up grouping on a constant, a NULL literal or an "
        "expression (v+0) that was never checked, and its grouped rows are estimated or deduplicated "
        "separately. A grouping key reached only through an EquivalenceClass member (get_expression_sortgroupref) "
        "can come from a non-unique or NULL-bearing join key, a cross-type join (bigint = int), a key equated to a "
        "constant, or a column with a different collation. Functional-dependency targets (PK-dependent columns "
        "after remove_useless_groupby_columns, including UNIQUE NULLS NOT DISTINCT keys) and Vars needed only by "
        "semi/anti joins, LATERAL references or outer-join quals above the partially aggregated rel may be "
        "classified wrongly (in-aggref-only vs needed-by-join). Any of these would give wrong partial groups: "
        "row counts that differ from enable_eager_aggregate=off, or an Assert(IsA(expr, Var)) / 'variable not "
        "found in subplan target list' error."
    ),
    "preconditions": (
        "GROUP BY on plain Vars of equalimage types (int, bigint, text deterministic, date, bool, timestamptz); "
        "partial-capable, serializable aggregates (count, sum, min, max, avg, bool_and, bit_or) with no "
        "ORDER BY/DISTINCT inside, no volatile functions, no grouping sets or SRFs; at least two base rels, with "
        "at least one rel not referenced by any aggregate; a large fact table with few distinct join-key values "
        "so the average group size is >= min_eager_agg_group_size and the partial aggregation pays off; the "
        "aggregated rel is not on the nullable side of an outer join or the inner side of a semi join."
    ),
    "description": "eager aggregation over appendrels, partitions, EC-derived keys, PK dependencies, semi/outer/lateral joins",
}


def _lit(rng, key, cast, fallback):
    vals = EDGES.get(key, ()) if isinstance(EDGES, dict) else ()
    if not vals or rng.random() < 0.3:
        return fallback
    return "(" + rng.choice(vals) + ")::" + cast


def generate(rng):
    setup = []
    nf = rng.choice([4000, 8000, 12000, 20000])
    nd = rng.choice([10, 25, 60, 150])
    ng = rng.choice([2, 3, 5, 7])
    ne = rng.choice([4, 6, 10])
    dkey = rng.choice(["pk", "unique", "uniqnn", "none"])
    gt_coll = rng.choice(['', ' COLLATE "C"', ' COLLATE "POSIX"', ''])
    fdk_type = rng.choice(["int", "int", "bigint"])

    # dimension d
    if dkey == "pk":
        idcol = "id int PRIMARY KEY"
    elif dkey == "unique":
        idcol = "id int UNIQUE"
    elif dkey == "uniqnn":
        idcol = "id int NOT NULL UNIQUE"
    else:
        idcol = "id int"
    setup.append(f"CREATE TABLE d ({idcol}, g int, gt text{gt_coll}, gd date, gb bool, name text, u int)")
    if rng.random() < 0.5:
        setup.append("CREATE UNIQUE INDEX d_u_nnd ON d (u) NULLS NOT DISTINCT")
    setup.append(
        f"INSERT INTO d SELECT i, CASE WHEN i % 11 = 0 THEN NULL ELSE i % {ng} END, "
        f"'g' || (i % {ng}), DATE '2000-01-01' + (i % {ng}), (i % 2 = 0), 'n' || i, "
        f"CASE WHEN i = 3 THEN NULL ELSE i * 10 END FROM generate_series(1, {nd}) i")
    if dkey == "none":
        setup.append(f"INSERT INTO d SELECT i, i % 2, 'gx', NULL, NULL, 'dup' || i, NULL FROM generate_series(1, {nd}, 4) i")
        setup.append("INSERT INTO d VALUES (NULL, 1, 'g1', NULL, true, 'nullid', NULL)")
    elif dkey == "unique":
        setup.append("INSERT INTO d VALUES (NULL, 1, 'g1', NULL, true, 'nullid', NULL)")
    setup.append(f"INSERT INTO d VALUES ({nd + 1000}, 0, 'g0', NULL, false, 'orphan', -1)")

    # second dimension e
    setup.append("CREATE TABLE e (id int PRIMARY KEY, h int NOT NULL, ht text)")
    setup.append(f"INSERT INTO e SELECT i, i % 3, CASE WHEN i % 4 = 0 THEN NULL ELSE 'h' || (i % 3) END "
                 f"FROM generate_series(0, {ne - 1}) i")

    # fact f
    setup.append(f"CREATE TABLE f (id int, dk {fdk_type}, ek int, v int, w bigint, n numeric, t text, ts timestamptz)")
    setup.append(
        f"INSERT INTO f SELECT i, CASE WHEN i % 53 = 0 THEN NULL ELSE (i % {nd + 3}) END, i % {ne + 1}, "
        f"CASE WHEN i % 17 = 0 THEN NULL ELSE (i * 7) % 101 - 50 END, (i % 13)::bigint * 1000000007, "
        f"(i % 9) / 4.0, CASE WHEN i % 29 = 0 THEN NULL ELSE 'g' || (i % {ng}) END, "
        f"TIMESTAMPTZ '2020-01-01 00:00+00' + (i % 37) * INTERVAL '1 hour' "
        f"FROM generate_series(1, {nf}) i")
    edge_rows = []
    for j in range(rng.randint(2, 5)):
        edge_rows.append("(%d, %d, %d, %s, %s, %s, %s, %s)" % (
            -j - 1, rng.randint(1, nd), rng.randint(0, ne - 1),
            _lit(rng, "INTEGER", "int", str(rng.randint(-5, 5))),
            _lit(rng, "BIGINT", "bigint", "NULL"),
            _lit(rng, "NUMERIC", "numeric", "1.10"),
            _lit(rng, "TEXT", "text", "'g1'"),
            _lit(rng, "TIMESTAMPTZ", "timestamptz", "NULL")))
    setup.append("INSERT INTO f VALUES " + ", ".join(edge_rows))
    if rng.random() < 0.5:
        setup.append("CREATE INDEX f_dk ON f (dk)")

    # union arms
    nu = rng.choice([0, 3000, 6000])
    setup.append("CREATE TABLE ua (dk int, v int, t text)")
    setup.append("CREATE TABLE ub (dk int, v int, t text)")
    if nu:
        setup.append(f"INSERT INTO ua SELECT i % {nd}, i % 7 - 3, 'g' || (i % {ng}) FROM generate_series(1, {nu}) i")
    setup.append(f"INSERT INTO ub SELECT CASE WHEN i % 10 = 0 THEN NULL ELSE i % {nd} END, i % 5, NULL "
                 f"FROM generate_series(1, {rng.choice([0, 2000, 5000])}) i")

    # partitioned table
    setup.append("CREATE TABLE p (k int, dk int, v int, t text) PARTITION BY RANGE (k)")
    setup.append("CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (100)")
    setup.append("CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (100) TO (1000)")
    setup.append("CREATE TABLE p3 PARTITION OF p FOR VALUES FROM (1000) TO (2000)")
    setup.append("CREATE TABLE pdef PARTITION OF p DEFAULT")
    setup.append(f"INSERT INTO p SELECT CASE WHEN i % 3 = 0 THEN i % 100 WHEN i % 3 = 1 THEN 100 + i % 900 "
                 f"ELSE 5000 + i END, i % {nd}, i % 11 - 5, 'g' || (i % {ng}) FROM generate_series(1, {nf // 2}) i")

    for tname in ["d", "e", "f", "ua", "ub", "p"]:
        setup.append(f"ANALYZE {tname}")

    aggs_f = ["count(*)", "count(f.v)", "sum(f.v)", "sum(f.w)", "min(f.t)", "max(f.ts)",
              "avg(f.v)", "bool_and(f.v > 0)", "bit_or(f.v)", "sum(f.n)", "max(f.v)", "min(f.id)"]

    def aggs(pool, k=None):
        k = k or rng.randint(1, 3)
        return ", ".join(rng.sample(pool, min(k, len(pool))))

    def having():
        return rng.choice(["", "", f" HAVING count(*) > {rng.randint(1, 50)}",
                           " HAVING sum(f.v) IS NOT NULL", " HAVING min(f.id) < 100"])

    jkey = rng.choice(["f.dk = d.id", "f.dk = d.id", "d.id = f.dk"])
    gcol = rng.choice(["d.g", "d.gt", "d.gd", "d.gb", "d.g, d.gb", "d.gt, d.g"])
    ncols = gcol.count(",") + 1

    def ob(n):
        return " ORDER BY " + ", ".join(str(i + 1) for i in range(n))

    templates = []

    def q_basic():
        a = aggs(aggs_f)
        w = rng.choice(["", " WHERE f.v > -40", " WHERE d.gb", " WHERE f.ek < 3", " WHERE d.id < 20"])
        return f"SELECT {gcol}, {a} FROM f JOIN d ON {jkey}{w} GROUP BY {gcol}{having()}{ob(ncols + a.count(',') + 1)}"
    templates.append(q_basic)

    def q_dep():
        a = aggs(aggs_f)
        if dkey == "pk":
            g = "d.id"
        else:
            g = "d.id, d.name, d.g"
        return f"SELECT d.id, d.name, d.g, {a} FROM f JOIN d ON {jkey} GROUP BY {g}{ob(3 + a.count(',') + 1)}"
    templates.append(q_dep)

    def q_nnd():
        a = aggs(aggs_f)
        return f"SELECT d.u, d.g, {a} FROM f JOIN d ON {jkey} GROUP BY d.u, d.g{ob(2 + a.count(',') + 1)}"
    templates.append(q_nnd)

    def q_three():
        a = aggs(aggs_f + ["sum(f.v * e.h)", "max(e.ht)"], 2)
        return (f"SELECT {gcol}, e.h, {a} FROM f JOIN d ON {jkey} JOIN e ON f.ek = e.id "
                f"GROUP BY {gcol}, e.h{having()}{ob(ncols + 1 + a.count(',') + 1)}")
    templates.append(q_three)

    def q_left():
        a = aggs(aggs_f)
        on = rng.choice([jkey, jkey + " AND d.gb", jkey + " AND f.v > 0", jkey + " AND d.g IS NOT NULL"])
        return f"SELECT {gcol}, {a} FROM f LEFT JOIN d ON {on} GROUP BY {gcol}{ob(ncols + a.count(',') + 1)}"
    templates.append(q_left)

    def q_left_e():
        a = aggs(aggs_f)
        return (f"SELECT d.g, e.h, coalesce(e.ht, 'none'), {a} FROM f JOIN d ON {jkey} LEFT JOIN e ON e.id = f.ek "
                f"AND e.h > {rng.randint(0, 2)} GROUP BY d.g, e.h, e.ht{ob(3 + a.count(',') + 1)}")
    templates.append(q_left_e)

    def q_dleft():
        a = aggs(["count(f.v)", "sum(f.v)", "count(*)", "max(f.t)"])
        return f"SELECT d.g, {a} FROM d LEFT JOIN f ON {jkey} GROUP BY d.g{ob(1 + a.count(',') + 1)}"
    templates.append(q_dleft)

    def q_semi():
        a = aggs(aggs_f)
        sq = rng.choice([
            f"f.ek IN (SELECT e.id FROM e WHERE e.h < {rng.randint(1, 3)})",
            "EXISTS (SELECT 1 FROM e WHERE e.id = f.ek AND e.ht IS NOT NULL)",
            "NOT EXISTS (SELECT 1 FROM e WHERE e.id = f.ek AND e.h = 0)",
            "f.t IN (SELECT ht FROM e)",
            "d.g IN (SELECT h FROM e)",
            "f.dk IN (SELECT dk FROM ub)",
        ])
        return f"SELECT {gcol}, {a} FROM f JOIN d ON {jkey} WHERE {sq} GROUP BY {gcol}{ob(ncols + a.count(',') + 1)}"
    templates.append(q_semi)

    def q_union():
        arms = ["SELECT dk, v, 1 AS src, t FROM ua",
                "SELECT dk, v + 0, 2, t FROM ub",
                "SELECT dk::int, NULL::int, 3, 'g1'::text FROM ub WHERE v > 2",
                "SELECT dk::int, v, 4, t FROM f WHERE id % 3 = 0"]
        sel = rng.sample(arms, rng.randint(2, 4))
        u = " UNION ALL ".join(sel)
        g = rng.choice(["d.g", "u.src", "u.t", "d.g, u.src", "u.dk"])
        a = aggs(["count(*)", "sum(u.v)", "count(u.v)", "max(u.v)", "min(u.t)", "avg(u.v)"])
        n = g.count(",") + 1
        return f"SELECT {g}, {a} FROM ({u}) u JOIN d ON u.dk = d.id GROUP BY {g}{ob(n + a.count(',') + 1)}"
    templates.append(q_union)

    def q_part():
        g = rng.choice(["d.g", "p.t", "d.g, p.t", "p.dk", "d.gt"])
        w = rng.choice(["", " WHERE p.k < 1000", " WHERE p.k >= 100", " WHERE p.k BETWEEN 1000 AND 1999"])
        a = aggs(["count(*)", "sum(p.v)", "min(p.k)", "max(p.t)", "count(p.v)"])
        n = g.count(",") + 1
        return f"SELECT {g}, {a} FROM p JOIN d ON p.dk = d.id{w} GROUP BY {g}{ob(n + a.count(',') + 1)}"
    templates.append(q_part)

    def q_lateral():
        a = rng.choice(["sum(s.v)", "count(*), sum(s.w)", "max(s.v), count(s.v)"])
        lat = rng.choice([
            "LATERAL (SELECT f.v, f.w FROM f WHERE f.dk = d.id) s",
            "LATERAL (SELECT f.v, f.w FROM f WHERE f.dk = d.id AND f.v < d.g) s",
            "LATERAL (SELECT f.v, f.w FROM f WHERE f.dk = d.id OFFSET 0) s",
        ])
        return f"SELECT d.g, {a} FROM d, {lat} GROUP BY d.g ORDER BY 1, 2"
    templates.append(q_lateral)

    def q_lat_fn():
        return (f"SELECT d.g, count(*), sum(gs), max(f.v) FROM f JOIN d ON {jkey}, "
                f"LATERAL generate_series(1, abs(coalesce(f.v, 0)) % 3) gs GROUP BY d.g ORDER BY 1, 2, 3, 4")
    templates.append(q_lat_fn)

    def q_window():
        return (f"SELECT d.g, sum(f.v), count(*), sum(count(*)) OVER (ORDER BY d.g NULLS FIRST), "
                f"rank() OVER (ORDER BY sum(f.w) DESC NULLS LAST, d.g NULLS LAST) FROM f JOIN d ON {jkey} "
                f"GROUP BY d.g ORDER BY 1, 2, 3")
    templates.append(q_window)

    def q_ec_const():
        c = rng.randint(1, nd)
        g = rng.choice(["f.dk", "d.id", "d.g, f.dk", "f.dk, d.id"])
        a = aggs(aggs_f)
        n = g.count(",") + 1
        return f"SELECT {g}, {a} FROM f JOIN d ON {jkey} WHERE d.id = {c} GROUP BY {g}{ob(n + a.count(',') + 1)}"
    templates.append(q_ec_const)

    def q_fact_key():
        g = rng.choice(["f.dk", "f.dk, f.ek", "f.t", "f.dk, d.g"])
        a = aggs(["sum(d.g)", "count(d.name)", "max(d.gt)", "count(*)", "sum(f.v)"], 2)
        n = g.count(",") + 1
        return f"SELECT {g}, {a} FROM f JOIN d ON {jkey} GROUP BY {g}{ob(n + a.count(',') + 1)}"
    templates.append(q_fact_key)

    def q_collate():
        g = rng.choice(["d.gt", "f.t", "d.gt, f.t"])
        on = rng.choice(['f.t = d.gt', 'f.t = d.gt COLLATE "C"', 'f.t COLLATE "C" = d.gt AND f.dk = d.id'])
        a = aggs(["count(*)", "sum(f.v)", "min(f.t)", "max(d.gt)"], 2)
        n = g.count(",") + 1
        return f"SELECT {g}, {a} FROM f JOIN d ON {on} WHERE d.id < 40 GROUP BY {g}{ob(n + a.count(',') + 1)}"
    templates.append(q_collate)

    def q_selfjoin():
        a = rng.choice(["sum(f.v)", "count(*), max(f.w)", "sum(f.v), min(d2.name)"])
        return (f"SELECT d.g, {a} FROM f JOIN d ON {jkey} JOIN d d2 ON d2.id = d.id "
                f"GROUP BY d.g ORDER BY 1, 2")
    templates.append(q_selfjoin)

    k = rng.randint(3, 6)
    chosen = [q_basic] + rng.sample(templates[1:], k - 1)
    queries = [fn() for fn in chosen]
    return {"setup": setup, "queries": queries}

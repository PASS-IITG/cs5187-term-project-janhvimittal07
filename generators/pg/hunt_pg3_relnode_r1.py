import random

META = {"name": "hunt_pg3_relnode_r1", "author_model": "claude-sonnet", "target": {},
        "hypothesis": "Eager aggregation (build_simple_grouped_rel / create_rel_agg_info / init_grouping_targets) pushes partial aggregates below joins. I expect breakage when join keys have non-image-equal or cross-type equality (numeric 1.0 vs 1.00, int vs bigint vs numeric, text under C collation vs default), when the join is outer (nullable side, WHERE clauses over nullable columns), when semi/anti joins, LATERAL references, GROUPING SETS, HAVING, FILTER aggregates or partitioned tables sit above or below the join, or when join chains put the grouped rel on one side only.",
        "preconditions": "Large fact table joined to small dimension tables with a GROUP BY on dimension columns and sum/count/min/max/avg aggregates on fact columns (plain inner/left joins so eager_aggregation_possible_for_relation passes), ANALYZEd so that group sizes make grouped paths attractive.",
        "description": "Eager aggregation stress: cross-type keys, outer joins, semi joins, partitions, null-sensitive WHERE."}


def generate(rng):
    n = rng.choice([3000, 5000, 8000])
    nd = rng.choice([5, 20, 50])
    coll = rng.choice(['', ' COLLATE "C"', ' COLLATE "pg_c_utf8"'])
    kt = rng.choice(["int", "bigint", "numeric", "smallint"])
    dkt = rng.choice(["int", "bigint", "numeric", "numeric(10,2)"])
    part = rng.random() < 0.3
    setup = []
    if part:
        setup.append("CREATE TABLE f (id int, k " + kt + ", k2 int, v int, w numeric, s text" + coll + ", ts int) PARTITION BY HASH (k)")
        for i in range(3):
            setup.append(f"CREATE TABLE f_p{i} PARTITION OF f FOR VALUES WITH (MODULUS 3, REMAINDER {i})")
    else:
        setup.append("CREATE TABLE f (id int, k " + kt + ", k2 int, v int, w numeric, s text" + coll + ", ts int)")
    setup.append(f"INSERT INTO f SELECT i, CASE WHEN i % 17 = 0 THEN NULL ELSE (i % {nd})::{kt} END, i % 7, "
                 f"CASE WHEN i % 11 = 0 THEN NULL ELSE i % 100 END, (i % 13) * 1.5, "
                 f"CASE WHEN i % 19 = 0 THEN NULL ELSE chr(65 + i % 6) || (i % 3) END, i % 5 FROM generate_series(1, {n}) i")
    setup.append("INSERT INTO f VALUES (-1, NULL, NULL, NULL, NULL, NULL, NULL), (-2, 0, 0, 2147483647, 1.00, 'a', 0)")
    setup.append("CREATE TABLE d (k " + dkt + ", g int, h text" + coll + ", n int)")
    setup.append(f"INSERT INTO d SELECT i, i % 4, CASE WHEN i % 5 = 0 THEN NULL ELSE 'g' || (i % 3) END, "
                 f"CASE WHEN i % 6 = 0 THEN NULL ELSE i END FROM generate_series(0, {nd + 3}) i")
    setup.append("INSERT INTO d VALUES (NULL, 1, 'x', 1), (1, 9, 'dup', 2)")
    setup.append("CREATE TABLE e (g int, z int, zt text)")
    setup.append("INSERT INTO e SELECT i % 6, i, 'z' || (i % 4) FROM generate_series(0, 30) i")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX f_k ON f (k)")
    if rng.random() < 0.4:
        setup.append("CREATE UNIQUE INDEX d_k ON d (k) WHERE k IS NOT NULL AND g <> 9")
    setup += ["ANALYZE f", "ANALYZE d", "ANALYZE e"]

    aggs = ["sum(f.v)", "count(*)", "count(f.v)", "min(f.v)", "max(f.w)", "sum(f.w)", "avg(f.v)",
            "sum(f.v) FILTER (WHERE f.ts > 1)", "count(f.s)", "min(f.s)"]
    gkeys = ["d.g", "d.h", "d.g, d.h", "d.n", "e.z", "d.g, f.k2", "f.k2"]

    def agg_list():
        return ", ".join(rng.sample(aggs, rng.randint(1, 3)))

    wheres = ["", "WHERE f.v > 10", "WHERE d.g IS NULL", "WHERE d.g IS NOT NULL", "WHERE COALESCE(d.n, 0) > 3",
              "WHERE d.h IS DISTINCT FROM 'g1'", "WHERE NOT (d.n > 5)", "WHERE d.k IS NULL OR f.v < 50",
              "WHERE f.k IN (SELECT k FROM d WHERE g = 1)", "WHERE f.k NOT IN (SELECT n FROM d WHERE n IS NOT NULL)",
              "WHERE EXISTS (SELECT 1 FROM e WHERE e.g = d.g)", "WHERE CASE WHEN d.g = 2 THEN f.v > 5 ELSE d.n IS NULL END",
              "WHERE d.n = 2147483647 OR d.n IS NULL"]

    def q():
        jt = rng.choice(["JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"])
        g = rng.choice(gkeys)
        if "e." in g:
            frm = f"f {jt} d ON f.k = d.k JOIN e ON e.g = d.g"
        elif "d." in g or rng.random() < 0.5:
            frm = f"f {jt} d ON f.k = d.k"
            if rng.random() < 0.3:
                frm += f" LEFT JOIN e ON e.g = d.g AND e.z < {rng.randint(3, 20)}"
        else:
            frm = "f JOIN d ON f.k = d.k"
        if rng.random() < 0.15:
            frm = "f JOIN d ON f.s = d.h"
            if "e." in g:
                g = "d.g"
        w = rng.choice(wheres)
        if "e." in w and "e" not in frm.split():
            pass
        gc = g
        form = rng.random()
        hv = ""
        if rng.random() < 0.25:
            hv = " HAVING count(*) > 2"
        if form < 0.15:
            sel = f"SELECT {g}, {agg_list()} FROM {frm} {w} GROUP BY GROUPING SETS (({gc}), ())"
            hv = ""
        elif form < 0.25:
            sel = f"SELECT {g}, {agg_list()} FROM {frm} {w} GROUP BY ROLLUP ({gc})"
            hv = ""
        else:
            sel = f"SELECT {g}, {agg_list()} FROM {frm} {w} GROUP BY {gc}"
        return sel + hv

    queries = []
    for _ in range(3):
        queries.append(q())

    # self-checking: eager agg vs optimization fence
    jt = rng.choice(["JOIN", "LEFT JOIN"])
    a = rng.choice(["sum(f.v)", "count(*)", "min(f.v)", "max(f.w)", "sum(f.w)"])
    wh = rng.choice(["", "WHERE d.g IS NOT NULL", "WHERE f.v > 3"])
    q1 = f"SELECT d.g AS g, {a} AS a FROM f {jt} d ON f.k = d.k {wh} GROUP BY d.g"
    q2 = (f"SELECT x.g AS g, {a.replace('f.', 'x.').replace('d.', 'x.')} AS a FROM "
          f"(SELECT f.v, f.w, d.g FROM f {jt} d ON f.k = d.k {wh} OFFSET 0) x GROUP BY x.g")
    queries.append({"sql": f"(({q1}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q1}))", "expect_empty": True})

    # lateral / subquery shapes
    extra = [
        "SELECT d.g, s.t FROM d LEFT JOIN LATERAL (SELECT sum(f.v) AS t FROM f WHERE f.k = d.k) s ON true ORDER BY 1, 2",
        "SELECT x.g, sum(x.v) FROM (SELECT d.g, f.v FROM f LEFT JOIN d ON f.k = d.k) x GROUP BY x.g ORDER BY 1",
        "SELECT d.g, count(*), sum(f.v) FROM d JOIN f ON f.k = d.k AND f.k2 = d.g GROUP BY d.g ORDER BY 1",
        "SELECT d.g, sum(f.v) FROM f LEFT JOIN d ON f.k = d.k WHERE EXISTS (SELECT 1 FROM e WHERE e.g = f.k2) GROUP BY d.g ORDER BY 1",
        "SELECT d.g, sum(f.v) FROM f JOIN d ON f.k = d.k WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.g = d.g AND e.z > 20) GROUP BY d.g ORDER BY 1",
        "SELECT d.h, count(*), max(f.id) FROM f JOIN d ON f.k = d.k GROUP BY d.h ORDER BY 1",
        "SELECT d.g, sum(f.v), sum(e.z) FROM f JOIN d ON f.k = d.k JOIN e ON e.g = d.g GROUP BY d.g ORDER BY 1",
        "SELECT coalesce(d.g, -1), sum(f.v) FROM f LEFT JOIN d ON f.k = d.k GROUP BY coalesce(d.g, -1) ORDER BY 1",
        "SELECT d.g, sum(f.v) OVER (PARTITION BY d.g) FROM (SELECT DISTINCT d.g FROM d) d JOIN f ON f.k2 = d.g WHERE f.id < 20 ORDER BY 1, 2",
    ]
    queries.append(rng.choice(extra))
    if rng.random() < 0.5:
        queries.append(q() + " ORDER BY 1")
    return {"setup": setup, "queries": queries[:6]}

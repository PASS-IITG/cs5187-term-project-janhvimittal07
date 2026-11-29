import random

META = {"name": "hunt_pg3_relnode_r3", "author_model": "claude-sonnet",
        "target": {},
        "hypothesis": "Eager aggregation (build_simple_grouped_rel / create_rel_agg_info / init_grouping_targets) assumes grouping keys derived from join clauses are safe to pre-group on and that nullable-side Vars and outer-join clauses are handled. Cross-type join keys (int/bigint, numeric scale differences, float -0/0), C-collation text keys, outer joins with nullable-side WHERE predicates, semi/anti joins, LATERAL, GROUPING SETS and partitioned inputs should break assumptions about equality semantics or target-list contents.",
        "preconditions": "Large fact table joined to a smaller dim table with GROUP BY on dim columns and aggregates (sum/count/min/max/avg) over fact columns; inner/left/right/full joins, semi/anti joins, multi-join chains; no volatile join clauses; stats analyzed so min_eager_agg_group_size is met.",
        "description": "Eager aggregation stress with cross-type keys, outer joins, null-rejecting WHERE, materialized-CTE equivalence checks."}

JOINKEYS = [
    ("f.k = d.k", "k"),
    ("f.k8 = d.k", "k"),
    ("f.k = d.k8", "k"),
    ("f.kn = d.kn", "kn"),
    ("f.kt = d.kt", "kt"),
    ("f.kf = d.kf", "kf"),
    ("f.k = d.k AND f.g = d.g", "k"),
    ("f.k = d.k AND f.v > d.w", "k"),
    ("f.k = d.k AND f.v IS DISTINCT FROM d.w", "k"),
]
GROUPS = ["d.k", "d.g", "d.kn", "d.kt", "d.kf", "d.g, d.k", "d.k8", "d.g % 3", "COALESCE(d.k, -1)"]
AGGS = ["sum(f.v)", "count(*)", "count(f.v)", "min(f.v)", "max(f.n)", "sum(f.n)",
        "avg(f.v)", "sum(f.v) FILTER (WHERE f.g > 2)", "count(DISTINCT f.g)",
        "sum(f.v + d.w)", "max(f.kt)", "bool_or(f.v > 5)"]
WHERES = ["", "", "d.g > 1", "d.w IS NULL", "d.w IS NOT NULL", "f.v IS NULL OR d.g = 2",
          "COALESCE(d.w, 0) > 3", "d.k IS DISTINCT FROM 3", "NOT (d.g = 1)",
          "d.g IN (SELECT g FROM e)", "d.g NOT IN (SELECT g FROM e WHERE g IS NOT NULL)",
          "EXISTS (SELECT 1 FROM e WHERE e.g = d.g)", "CASE WHEN d.g > 2 THEN d.w > 1 ELSE d.w IS NULL END",
          "f.v < 2147483647", "d.kn > 1.5", "f.g = 2"]


def generate(rng):
    nf = rng.choice([800, 3000, 6000])
    nd = rng.choice([5, 20, 60, 200])
    kmod = rng.choice([7, 25, 100])
    uniq = rng.choice(["", "PRIMARY KEY", "UNIQUE"])
    nulls = rng.choice([0, 1])
    setup = [
        "CREATE TABLE d (k int " + uniq + ", k8 bigint, kn numeric, kt text COLLATE \"C\", kf float8, g int, w int)",
        "CREATE TABLE f (id int PRIMARY KEY, k int, k8 bigint, kn numeric, kt text COLLATE \"C\", kf float8, v int, n numeric, g int)",
        "CREATE TABLE e (g int)",
        f"INSERT INTO d SELECT i, i, (i % 5)::numeric(10,1), 'k' || (i % 6), CASE WHEN i % 7 = 0 THEN -0.0::float8 ELSE (i % 4)::float8 END, i % 4, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 9 END FROM generate_series(1, {nd}) i",
        "INSERT INTO e VALUES (1),(2),(NULL)",
        f"INSERT INTO f SELECT i, CASE WHEN {nulls} = 1 AND i % 11 = 0 THEN NULL ELSE i % {kmod} END, i % {kmod}, ((i % 5) * 1.00)::numeric(10,2), 'k' || (i % 6), CASE WHEN i % 8 = 0 THEN 0.0::float8 ELSE (i % 4)::float8 END, CASE WHEN i % 13 = 0 THEN NULL WHEN i % 29 = 0 THEN 2147483647 ELSE i % 10 END, (i % 17)::numeric / 4, i % 5 FROM generate_series(1, {nf}) i",
    ]
    if rng.random() < 0.3:
        setup.append("INSERT INTO d VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL)")
    if uniq == "":
        setup.append("INSERT INTO d SELECT k, k8, kn, kt, kf, g, w FROM d WHERE k % 3 = 0")
    setup += ["CREATE INDEX f_k ON f(k)", "ANALYZE d", "ANALYZE f", "ANALYZE e"]

    qs = []

    def mk():
        jt = rng.choice(["JOIN", "JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"])
        on, _ = rng.choice(JOINKEYS)
        if jt == "FULL JOIN" and "f.v >" in on or jt == "FULL JOIN" and "DISTINCT" in on:
            on = "f.k = d.k"
        grp = rng.choice(GROUPS)
        aggs = ", ".join(rng.sample(AGGS, rng.randint(1, 3)))
        w = rng.choice(WHERES)
        if jt == "FULL JOIN" and "f." in w:
            w = "d.g > 1"
        sub = rng.random()
        if sub < 0.2:
            return (f"SELECT {grp} AS gk, {aggs} FROM d {rng.choice(['LEFT JOIN','JOIN'])} f ON {on} "
                    + (f"WHERE {w} " if w else "") + f"GROUP BY {grp}")
        if sub < 0.3:
            return (f"SELECT {grp} AS gk, {aggs} FROM f {rng.choice(['LEFT JOIN','JOIN'])} d ON {on} "
                    "JOIN e ON e.g = d.g " + (f"WHERE {w} " if w else "") + f"GROUP BY {grp}")
        if sub < 0.4:
            return (f"SELECT {grp} AS gk, {aggs} FROM f {jt} d ON {on} "
                    f"GROUP BY GROUPING SETS (({grp}), ())")
        if sub < 0.5:
            return (f"SELECT {grp} AS gk, {aggs} FROM d WHERE EXISTS (SELECT 1 FROM f WHERE {on}) "
                    f"GROUP BY {grp}") if False else (
                f"SELECT d.g AS gk, count(*), sum(d.w) FROM d WHERE {rng.choice(['EXISTS','NOT EXISTS'])} (SELECT 1 FROM f WHERE f.k = d.k AND f.v > 3) GROUP BY d.g")
        if sub < 0.6:
            return (f"SELECT {grp} AS gk, {aggs} FROM f {jt} d ON {on} "
                    f"GROUP BY {grp} HAVING count(*) > 1")
        if sub < 0.7:
            return (f"SELECT {grp} AS gk, {aggs} FROM f {jt} d ON {on} JOIN e ON e.g = f.g "
                    + (f"WHERE {w} " if w and "f." not in w or not w else "") + f"GROUP BY {grp}") if jt != "FULL JOIN" else (
                f"SELECT d.g AS gk, count(*) FROM f JOIN d ON f.k = d.k LEFT JOIN e ON e.g = d.g GROUP BY d.g")
        return (f"SELECT {grp} AS gk, {aggs} FROM f {jt} d ON {on} "
                + (f"WHERE {w} " if w else "") + f"GROUP BY {grp}")

    for _ in range(3):
        qs.append(mk())

    # expect_empty: compare with MATERIALIZED CTE form, which blocks eager aggregation
    grp = rng.choice(["d.k", "d.g", "d.kn", "d.kt", "d.g, d.k"])
    on, _ = rng.choice(JOINKEYS[:6] + JOINKEYS[6:8])
    jt = rng.choice(["JOIN", "LEFT JOIN"])
    cols = grp
    q1 = f"SELECT {grp}, sum(f.v) AS s, count(*) AS c, max(f.n) AS mx FROM f {jt} d ON {on} GROUP BY {grp}"
    q2 = (f"WITH j AS MATERIALIZED (SELECT {grp}, f.v, f.n FROM f {jt} d ON {on}) "
          f"SELECT {grp.replace('d.', 'j.').replace('j.k', 'j.k') if False else ', '.join(c.strip().replace('d.', '') for c in grp.split(','))}, sum(v), count(*), max(n) FROM j GROUP BY "
          + ", ".join(c.strip().replace('d.', '') for c in grp.split(',')))
    # the CTE exposes columns by name: k/g/kn/kt (duplicate names avoided since grp cols are distinct)
    qs.append({"sql": f"(({q1}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q1}))", "expect_empty": True})

    # lateral / nondeterministic-free extras
    qs.append(rng.choice([
        "SELECT d.g, s.t FROM d LEFT JOIN LATERAL (SELECT sum(f.v) AS t FROM f WHERE f.k = d.k) s ON true WHERE d.g IS NOT NULL",
        "SELECT d.g, sum(f.v) FROM d JOIN f ON f.k = d.k GROUP BY d.g ORDER BY d.g",
        "SELECT d.kt, count(*), sum(f.v) FROM d LEFT JOIN f ON f.kt = d.kt AND f.v > 4 GROUP BY d.kt ORDER BY d.kt",
        "SELECT d.kf, sum(f.n), count(f.id) FROM f RIGHT JOIN d ON f.kf = d.kf GROUP BY d.kf ORDER BY 1",
    ]))
    return {"setup": setup, "queries": qs}

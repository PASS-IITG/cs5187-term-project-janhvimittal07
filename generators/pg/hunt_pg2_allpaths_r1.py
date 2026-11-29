import random

META = {"name": "hunt_pg2_allpaths_r1", "author_model": "claude-sonnet",
        "target": {"settings": ["enable_eager_aggregate"]},
        "hypothesis": "Eager aggregation (generate_grouped_paths / setup_simple_grouped_rels) pushes partial aggregation below joins. I expect breakage when the grouping/join key type has equality that is not image equality (numeric 1.0 vs 1.00, float -0/0, nondeterministic collation text), when the join is outer (null-extended side, FILTER, count(*) vs count(col)), for partitioned/inheritance appendrel children, with LATERAL, with grouping sets above, and with expressions as group keys or aggregate arguments mixing both join sides.",
        "preconditions": "GROUP BY over join of a large fact table with a smaller dimension, aggregates (sum/count/min/max/avg) referencing only one side, equality join clauses, no DISTINCT/ORDER BY aggregates, enable_eager_aggregate on by default.",
        "description": "Eager aggregation stress with odd equality types, outer joins, partitions, lateral."}


def generate(rng):
    n = rng.choice([3000, 5000])
    m = rng.choice([20, 50, 200])
    keytype = rng.choice(["int", "numeric", "float8", "text_ci", "text", "bigint"])
    setup = []
    if keytype == "int":
        kexpr, kt = "(i %% %d)" % m, "int"
        dexpr, dt = "j", "int"
    elif keytype == "bigint":
        kexpr, kt = "(i %% %d)::bigint" % m, "bigint"
        dexpr, dt = "j::bigint", "bigint"
    elif keytype == "numeric":
        kexpr, kt = "CASE WHEN i%%2=0 THEN (i%%%d)::numeric ELSE (i%%%d)::numeric(10,2) END" % (m, m), "numeric"
        dexpr, dt = "CASE WHEN j%2=0 THEN j::numeric(10,3) ELSE j::numeric END", "numeric"
    elif keytype == "float8":
        kexpr, kt = "CASE WHEN i%%7=0 THEN '-0'::float8 WHEN i%%11=0 THEN 0::float8 ELSE (i%%%d)::float8 END" % m, "float8"
        dexpr, dt = "CASE WHEN j%5=0 THEN '-0'::float8 ELSE j::float8 END", "float8"
    elif keytype == "text_ci":
        setup.append("CREATE COLLATION IF NOT EXISTS ci (provider = icu, locale = 'und-u-ks-level2', deterministic = false)")
        kexpr, kt = "CASE WHEN i%%2=0 THEN 'k'||(i%%%d) ELSE 'K'||(i%%%d) END" % (m, m), "text COLLATE ci"
        dexpr, dt = "CASE WHEN j%2=0 THEN 'k'||j ELSE 'K'||j END", "text COLLATE ci"
    else:
        kexpr, kt = "'k'||(i%%%d)" % m, "text"
        dexpr, dt = "'k'||j", "text"
    part = rng.random() < 0.35
    nn = rng.choice(["", " NOT NULL"])
    if part:
        setup.append("CREATE TABLE f (id int, k %s, v int%s, w numeric) PARTITION BY HASH (id)" % (kt, nn))
        setup.append("CREATE TABLE f_0 PARTITION OF f FOR VALUES WITH (MODULUS 2, REMAINDER 0)")
        setup.append("CREATE TABLE f_1 PARTITION OF f FOR VALUES WITH (MODULUS 2, REMAINDER 1)")
    else:
        setup.append("CREATE TABLE f (id int, k %s, v int%s, w numeric)" % (kt, nn))
    nullv = "CASE WHEN i%%13=0 THEN NULL ELSE i%%17 END" if not nn else "i%17"
    nullk = "CASE WHEN i%%19=0 THEN NULL ELSE %s END" % kexpr
    setup.append("INSERT INTO f SELECT i, %s, %s, (i%%5)+0.50 FROM generate_series(1,%d) i" % (nullk, nullv.replace("%%", "%"), n))
    setup.append("INSERT INTO f VALUES (%d, NULL, NULL, NULL), (%d, NULL, 2147483647, 1.0)" % (n + 1, n + 2))
    setup.append("CREATE TABLE d (k %s, g int, h text, x int)" % kt)
    uq = rng.random() < 0.3
    if uq:
        setup.append("CREATE UNIQUE INDEX d_k ON d (k)")
    setup.append("INSERT INTO d SELECT %s, j%%4, 'h'||(j%%3), j FROM generate_series(1,%d) j" % (dexpr, m + 5))
    if not uq:
        setup.append("INSERT INTO d SELECT %s, j%%3, NULL, NULL FROM generate_series(1,5) j" % dexpr)
        setup.append("INSERT INTO d VALUES (NULL, 1, 'n', 1)")
    setup.append("CREATE TABLE e (g int, y int)")
    setup.append("INSERT INTO e SELECT j%5, j FROM generate_series(1,30) j")
    setup.append("ANALYZE f")
    setup.append("ANALYZE d")
    setup.append("ANALYZE e")

    aggs = ["sum(f.v)", "count(*)", "count(f.v)", "min(f.v)", "max(f.w)", "avg(f.v)", "sum(f.w)",
            "sum(f.v) FILTER (WHERE f.v > 3)", "count(f.k)", "sum(f.v + 1)", "min(f.k)::text"]
    gkeys = ["d.g", "d.h", "d.k::text", "d.g, d.h", "d.k", "d.x"]
    jt = ["JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"]

    def one():
        t = rng.randint(0, 9)
        ag = ", ".join(rng.sample(aggs, rng.randint(1, 3)))
        gk = rng.choice(gkeys)
        j = rng.choice(jt)
        if t == 0 or t == 1:
            if "FULL" in j:
                gk = gk.replace("d.", "d.")
            return "SELECT %s, %s FROM f %s d ON f.k = d.k GROUP BY %s ORDER BY 1%s" % (
                gk, ag, j, gk, "".join(", %d" % i for i in range(2, 2 + 0)))
        if t == 2:
            return "SELECT %s, %s FROM f %s d ON f.k = d.k GROUP BY %s HAVING count(*) > 2 ORDER BY 1,2" % (gk, ag, j, gk) if "," not in gk else \
                "SELECT %s, %s FROM f %s d ON f.k = d.k GROUP BY %s ORDER BY 1,2,3" % (gk, ag, j, gk)
        if t == 3:
            return ("SELECT d.g, e.y, %s FROM f %s d ON f.k = d.k %s e ON e.g = d.g GROUP BY d.g, e.y ORDER BY 1,2"
                    % (ag, j, rng.choice(["JOIN", "LEFT JOIN"])))
        if t == 4:
            return ("SELECT e.g, %s FROM e JOIN d ON d.g = e.g %s f ON f.k = d.k GROUP BY e.g ORDER BY 1"
                    % (ag, rng.choice(["JOIN", "LEFT JOIN"])))
        if t == 5:
            return ("SELECT d.g, %s FROM d, LATERAL (SELECT f.* FROM f WHERE f.k = d.k AND f.v < d.x) f GROUP BY d.g ORDER BY 1" % ag)
        if t == 6:
            return ("SELECT d.g, d.h, %s FROM f JOIN d ON f.k = d.k GROUP BY GROUPING SETS ((d.g), (d.h), ()) ORDER BY 1,2,3" % ag)
        if t == 7:
            return ("SELECT d.g, %s FROM f JOIN d ON f.k = d.k AND f.v <> COALESCE(d.x,-1) GROUP BY d.g ORDER BY 1" % ag)
        if t == 8:
            return ("SELECT d.g, sum(f.v * COALESCE(d.x,1)), %s FROM f JOIN d ON f.k = d.k GROUP BY d.g ORDER BY 1,2" % ag)
        return ("SELECT d.g, %s FROM f %s d ON f.k = d.k WHERE d.h IS NULL OR d.g > 0 GROUP BY d.g ORDER BY 1" % (ag, j))

    queries = [one() for _ in range(rng.randint(3, 5))]
    # equivalence check: eager-capable vs subquery with offset barrier
    q = "SELECT d.g, sum(f.v) s, count(*) c FROM f %s d ON f.k = d.k GROUP BY d.g" % rng.choice(["JOIN", "LEFT JOIN"])
    q2 = ("SELECT d.g, sum(f.v) s, count(*) c FROM (SELECT k, v FROM f OFFSET 0) f %s d ON f.k = d.k GROUP BY d.g"
          % ("JOIN" if "LEFT" not in q else "LEFT JOIN"))
    queries.append({"sql": "(%s EXCEPT ALL %s) UNION ALL (%s EXCEPT ALL %s)" % (q, q2, q2, q), "expect_empty": True})
    return {"setup": setup, "queries": queries[:6]}

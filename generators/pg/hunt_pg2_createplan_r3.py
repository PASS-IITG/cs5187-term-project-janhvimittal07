import random

META = {
    "name": "hunt_pg2_createplan_r3",
    "author_model": "claude-sonnet",
    "target": {"settings": ["enable_partition_pruning"]},
    "hypothesis": "createplan.c builds gating Results, one-row Results for fully pruned Appends/MergeAppends, "
                  "and assigns nestloop params / PlaceHolderVars / sort keys for child rels. Plan-time and runtime "
                  "partition pruning removes children, leaving zero, one or several subplans, and so exercises the "
                  "Result-flattening and tlist logic with constant-subquery PHVs under outer joins, LATERAL sort keys "
                  "over MergeAppend, partitionwise child joins, and pseudoconstant quals. I expect a wrong tlist, "
                  "a missing PHV or param, or a wrong result when all partitions are pruned.",
    "preconditions": "Every query reads a range/list/hash partitioned table with a constant or parameterised "
                     "partition-key qual, so pruning changes the plan when enable_partition_pruning is off. "
                     "Queries add pseudoconstant quals, PHVs from constant subquery outputs, LATERAL refs, "
                     "ORDER BY expressions over MergeAppend, and partitionwise joins.",
    "description": "Pruned/fully pruned partitioned scans under outer joins, LATERAL, gating quals and sorts",
}


def generate(rng):
    parts = rng.choice([3, 4])
    setup = [
        "SET enable_partitionwise_join = on",
        "CREATE TABLE pt (a int, b int, c text, PRIMARY KEY (a)) PARTITION BY RANGE (a)",
        "CREATE TABLE pt_1 PARTITION OF pt FOR VALUES FROM (0) TO (100)",
        "CREATE TABLE pt_2 PARTITION OF pt FOR VALUES FROM (100) TO (200)",
        "CREATE TABLE pt_3 PARTITION OF pt FOR VALUES FROM (200) TO (300) PARTITION BY RANGE (a)",
        "CREATE TABLE pt_3a PARTITION OF pt_3 FOR VALUES FROM (200) TO (250)",
        "CREATE TABLE pt_3b PARTITION OF pt_3 FOR VALUES FROM (250) TO (300)",
        "CREATE TABLE pt_d PARTITION OF pt DEFAULT",
        "CREATE TABLE pt2 (a int, b int, c text, PRIMARY KEY (a)) PARTITION BY RANGE (a)",
        "CREATE TABLE pt2_1 PARTITION OF pt2 FOR VALUES FROM (0) TO (100)",
        "CREATE TABLE pt2_2 PARTITION OF pt2 FOR VALUES FROM (100) TO (200)",
        "CREATE TABLE pt2_3 PARTITION OF pt2 FOR VALUES FROM (200) TO (300)",
        "CREATE TABLE pt2_d PARTITION OF pt2 DEFAULT",
        "CREATE TABLE pl (a int, b int, c text) PARTITION BY LIST (b)",
        "CREATE TABLE pl_1 PARTITION OF pl FOR VALUES IN (0, 1, 2)",
        "CREATE TABLE pl_2 PARTITION OF pl FOR VALUES IN (3, 4)",
        "CREATE TABLE pl_3 PARTITION OF pl FOR VALUES IN (5, 6)",
        "CREATE TABLE pl_d PARTITION OF pl DEFAULT",
        "CREATE TABLE ph (a int, b int) PARTITION BY HASH (a)",
        "CREATE TABLE ph_0 PARTITION OF ph FOR VALUES WITH (MODULUS 3, REMAINDER 0)",
        "CREATE TABLE ph_1 PARTITION OF ph FOR VALUES WITH (MODULUS 3, REMAINDER 1)",
        "CREATE TABLE ph_2 PARTITION OF ph FOR VALUES WITH (MODULUS 3, REMAINDER 2)",
        "CREATE TABLE ptn (a int PRIMARY KEY, b int, c text)",
        "CREATE TABLE s (k int, v int)",
        "CREATE TABLE e (k int)",
        "INSERT INTO pt SELECT g, g % 7, 'c' || (g % 5) FROM generate_series(-5, 350) g",
        "INSERT INTO pt2 SELECT g, g % 4, CASE WHEN g % 9 = 0 THEN NULL ELSE 'd' || g END FROM generate_series(-3, 330) g",
        "INSERT INTO pl SELECT g, g % 9, 'l' || g FROM generate_series(1, 2000) g",
        "INSERT INTO pl VALUES (NULL, 3, NULL), (7, 100, 'x')",
        "INSERT INTO ph SELECT g, g % 5 FROM generate_series(1, 300) g",
        "INSERT INTO ptn SELECT * FROM pt",
        "INSERT INTO s SELECT g, g * 2 FROM generate_series(0, 30) g",
        "INSERT INTO s VALUES (NULL, NULL), (120, 1), (250, 2), (120, 3), (9999, 4)",
        "ANALYZE pt", "ANALYZE pt2", "ANALYZE pl", "ANALYZE ph", "ANALYZE ptn", "ANALYZE s",
    ]
    K = rng.choice([-50, 10, 50, 99, 100, 150, 220, 260, 299, 500, 100000])
    K2 = K + rng.choice([5, 30, 80])
    T = rng.choice(["pt", "pt", "pt2"])
    O = rng.choice(["LEFT", "LEFT", "RIGHT", "FULL"])
    gate = rng.choice([
        "(SELECT count(*) FROM s) > 0",
        "EXISTS (SELECT 1 FROM e)",
        "NOT EXISTS (SELECT 1 FROM e)",
        "(SELECT max(v) FROM s) IS NOT NULL",
        "1 = (SELECT 1)",
    ])
    tmpl = [
        f"SELECT s.k, q.a, q.one FROM s {O} JOIN (SELECT a, 1 AS one FROM {T} WHERE a < {K}) q ON q.a = s.k ORDER BY 1, 2, 3",
        f"SELECT s.k, q.a, q.m FROM s LEFT JOIN (SELECT a, 'z'::text AS m FROM {T} WHERE a >= {K} AND a < {K2}) q ON q.a = s.k WHERE {gate} ORDER BY 1, 2, 3",
        f"SELECT a, b FROM pt WHERE a < {K} AND {gate} ORDER BY a",
        f"SELECT a, b FROM pt WHERE a >= {K} AND {gate} ORDER BY a + b, a",
        f"SELECT s.k, l.a, l.b FROM s, LATERAL (SELECT a, b FROM pt WHERE a >= {K} AND a < {K2} ORDER BY a + s.k, a LIMIT 3) l ORDER BY 1, 2",
        f"SELECT s.k, l.a, l.t FROM s LEFT JOIN LATERAL (SELECT a, a + s.k AS t FROM {T} WHERE a = s.k + {rng.choice([0, 100, 200])} AND a < {K2}) l ON true ORDER BY 1, 2, 3",
        f"SELECT x.a, y.a, y.c FROM pt x {O} JOIN pt2 y ON x.a = y.a WHERE x.a < {K2} OR x.a IS NULL ORDER BY 1, 2, 3",
        f"SELECT x.a, y.one FROM pt x LEFT JOIN (SELECT a, 7 AS one FROM pt2 WHERE a >= {K}) y ON x.a = y.a WHERE x.a >= {K} AND x.a < {K2} ORDER BY 1, 2",
        f"SELECT x.a, y.a FROM pt x JOIN pt y ON x.a = y.a WHERE x.a BETWEEN {K} AND {K2} ORDER BY 1, 2",
        f"SELECT a FROM pt WHERE a < {K} UNION ALL SELECT k FROM s WHERE k < {K2} ORDER BY 1",
        f"SELECT p.b, count(*), sum(p.a) FROM pl p WHERE p.b IN ({rng.choice([0, 3, 5, 8])}, {rng.choice([1, 6, 100])}) AND {gate} GROUP BY p.b ORDER BY 1",
        f"SELECT s.k, p.a FROM s JOIN pl p ON p.b = s.k % 9 AND p.a = s.k + 1 WHERE p.b < {rng.choice([0, 2, 4, 20])} ORDER BY 1, 2",
        f"SELECT h.a, h.b, q.k FROM ph h LEFT JOIN (SELECT k, 1 AS o FROM s WHERE k < {K2}) q ON q.k = h.a WHERE h.a = {rng.choice([1, 2, 3, 40, 299])} ORDER BY 1, 2, 3",
        f"SELECT x.a, (SELECT min(y.b) FROM pt2 y WHERE y.a = x.a AND y.a > {K}) m FROM pt x WHERE x.a < {K2} AND x.a > {K - 40} ORDER BY 1",
        f"SELECT x.a, y.a FROM pt x LEFT JOIN pt2 y ON y.a = x.a + 1 AND y.a > {K} WHERE x.a >= {K - 10} AND x.a < {K2} ORDER BY 1, 2",
        f"SELECT a, b, c FROM pt WHERE a > {K} AND {gate} ORDER BY c NULLS FIRST, a",
    ]
    queries = []
    for q in rng.sample(tmpl, 4):
        queries.append(q)
    if rng.random() < 0.7:
        q1 = f"SELECT a, b, c FROM pt WHERE a >= {K} AND a < {K2} AND {gate}"
        q2 = f"SELECT a, b, c FROM ptn WHERE a >= {K} AND a < {K2} AND {gate}"
        queries.append({"sql": f"(({q1}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q1}))",
                        "expect_empty": True})
    if rng.random() < 0.4:
        j1 = f"SELECT s.k, q.a, q.one FROM s LEFT JOIN (SELECT a, 1 AS one FROM pt WHERE a < {K}) q ON q.a = s.k"
        j2 = f"SELECT s.k, q.a, q.one FROM s LEFT JOIN (SELECT a, 1 AS one FROM ptn WHERE a < {K}) q ON q.a = s.k"
        queries.append({"sql": f"(({j1}) EXCEPT ALL ({j2})) UNION ALL (({j2}) EXCEPT ALL ({j1}))",
                        "expect_empty": True})
    return {"setup": setup, "queries": queries[:6]}

"""TiDB positive control: must re-find pingcap/tidb#73149 on master (YEAR constant re-adjusted in place during constant
propagation). An INT column equal to a constant 1..99 and joined to a YEAR column is filtered on the YEAR-adjusted value
(t1.a = 2 keeps the row with a = 2002). Hand-written, not LLM-written."""
import random

META = {"name": "tidb_control_year", "engine": "tidb", "author_model": "hand-written control",
        "target": {"rule_blacklist": "predicate_push_down"},
        "hypothesis": "constant propagation through t1.a = t2.y (YEAR) rebuilds the comparison for the YEAR side, AdjustYear writes "
                      "2000+k into the shared constant, and the INT side is then filtered on 2000+k instead of k",
        "preconditions": "an equality between an INT column and a YEAR column in a join condition, plus int_col = k with k in 1..99",
        "description": "INT/YEAR joins filtered on two-digit constants, in several join types and query contexts"}


def generate(rng):
    k = rng.choice([1, 2, 5, 9, 10, 20, 69, 70, 71, 99])
    ints = sorted({k, 2000 + k if k < 70 else 1900 + k, rng.randint(0, 120), rng.randint(1990, 2030)})
    t1 = ", ".join("(%d, %d, %d)" % (i, a, rng.randint(0, 3)) for i, a in enumerate(ints + [None] * 0, 1))
    years = sorted({rng.choice([k, 2000 + k if k < 70 else 1900 + k, 2155, 1901, 0]) for _ in range(rng.randint(0, 3))})
    setup = ["CREATE TABLE t1(id INT PRIMARY KEY, a INT, g INT)", "INSERT INTO t1 VALUES " + t1,
             "CREATE TABLE t2(id INT PRIMARY KEY, y YEAR, w INT)"]
    if years:
        setup.append("INSERT INTO t2 VALUES " + ", ".join("(%d, %d, %d)" % (i, y, rng.randint(0, 3)) for i, y in enumerate(years, 1)))
    join = rng.choice(["LEFT JOIN", "JOIN", "RIGHT JOIN"])
    pred = rng.choice(["t1.a = %d" % k, "%d = t1.a" % k, "t1.a IN (%d)" % k, "t1.a = %d AND t1.g >= 0" % k])
    shapes = [
        "SELECT t1.id, t1.a FROM t1 {j} t2 ON t1.a = t2.y WHERE {p}",
        "SELECT t1.id, t2.id FROM t1 {j} t2 ON t2.y = t1.a WHERE {p}",
        "SELECT count(*) FROM t1 {j} t2 ON t1.a = t2.y WHERE {p}",
        "SELECT t1.g, count(t2.id) FROM t1 {j} t2 ON t1.a = t2.y WHERE {p} GROUP BY t1.g",
        "SELECT t1.id FROM t1 {j} t2 ON t1.a = t2.y AND t2.w >= 0 WHERE {p}",
        "SELECT x.id FROM (SELECT t1.id, t1.a FROM t1 {j} t2 ON t1.a = t2.y) x WHERE x.a = %d" % k,
        "SELECT t1.id, (SELECT count(*) FROM t2 WHERE t2.y = t1.a) FROM t1 WHERE {p}",
        "SELECT t1.id FROM t1 WHERE EXISTS (SELECT 1 FROM t2 WHERE t2.y = t1.a) AND {p}",
        "SELECT sum(t1.a) FROM t1 {j} t2 ON t1.a = t2.y WHERE {p}",
        "SELECT DISTINCT t1.a FROM t1 {j} t2 ON t1.a = t2.y WHERE {p}",
        "SELECT t1.id, t1.a FROM t1 {j} t2 ON t1.a = t2.y WHERE {p} ORDER BY t1.id LIMIT 3",
        "SELECT t1.g, max(t1.a) FROM t1 {j} t2 ON t1.a = t2.y WHERE {p} GROUP BY t1.g HAVING count(*) >= 1",
        "SELECT t1.id FROM t1 {j} t2 ON t1.a = t2.y WHERE {p} UNION ALL SELECT id FROM t1 WHERE g = 0",
        "SELECT t1.id, row_number() OVER (ORDER BY t1.id) FROM t1 {j} t2 ON t1.a = t2.y WHERE {p}",
        "SELECT t1.id, t3.id FROM t1 {j} t2 ON t1.a = t2.y JOIN t1 t3 ON t3.id = t1.id WHERE {p}",
        "SELECT t1.id FROM t1 WHERE {p} AND t1.a NOT IN (SELECT y FROM t2 WHERE y IS NOT NULL)",
        "SELECT count(DISTINCT t1.g) FROM t1 {j} t2 ON t1.a = t2.y WHERE {p}",
        "SELECT t1.id, t1.a FROM t1 {j} t2 ON t1.a = t2.y WHERE {p} ORDER BY t1.a DESC, t1.id",
    ]
    qs = [s.format(j=join, p=pred) for s in rng.sample(shapes, 5)]
    return {"setup": setup, "queries": qs}

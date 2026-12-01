"""MySQL positive control: must re-find bugs.mysql.com #113319 on 8.4 (subquery_to_derived=on unnests a scalar COUNT
subquery with HAVING into COALESCE(..., 0), so rows whose group fails HAVING get 0 instead of NULL). Hand-written."""
import random

META = {"name": "mysql_control_count_having", "engine": "mysql", "author_model": "hand-written control",
        "target": {"optimizer_switch": "subquery_to_derived", "value": "on"},
        "hypothesis": "unnesting a scalar aggregate subquery into a derived table plus COALESCE(count, 0) cannot tell an empty "
                      "group (count 0) from a group removed by HAVING (NULL)",
        "preconditions": "a correlated scalar subquery with COUNT and HAVING in the select list or WHERE",
        "description": "correlated scalar COUNT subqueries with HAVING in several contexts"}


def generate(rng):
    t1 = sorted({rng.randint(0, 6) for _ in range(rng.randint(2, 6))})
    t2 = [rng.choice(t1 + [None, 9]) for _ in range(rng.randint(0, 6))]
    setup = ["CREATE TABLE t1(id INT PRIMARY KEY, a INT)", "INSERT INTO t1 VALUES " + ", ".join("(%d, %d)" % (i, a) for i, a in enumerate(t1, 1)),
             "CREATE TABLE t2(a INT, b INT)"]
    if t2:
        setup.append("INSERT INTO t2 VALUES " + ", ".join("(%s, %d)" % ("NULL" if a is None else a, rng.randint(0, 3)) for a in t2))
    agg = rng.choice(["COUNT(1)", "COUNT(*)", "COUNT(t2.b)"])
    hav = rng.choice(["HAVING cnt > 0", "HAVING cnt >= 1", "HAVING cnt > %d" % rng.randint(0, 2), "HAVING cnt < 2"])
    sub = "(SELECT %s AS cnt FROM t2 WHERE t2.a = t1.a %s)" % (agg, hav)
    shapes = ["SELECT t1.id, %s FROM t1" % sub,
              "SELECT t1.id, %s IS NULL FROM t1" % sub,
              "SELECT t1.id FROM t1 WHERE %s IS NULL" % sub,
              "SELECT count(*), count(%s) FROM t1" % sub,
              "SELECT t1.id, coalesce(%s, -1) FROM t1 ORDER BY t1.id" % sub,
              "SELECT t1.id, %s + 1 FROM t1" % sub,
              "SELECT x.id FROM (SELECT t1.id, %s AS c FROM t1) x WHERE x.c IS NULL" % sub,
              "SELECT t1.id FROM t1 WHERE %s = 0" % sub,
              "SELECT max(%s), min(t1.id) FROM t1" % sub,
              "SELECT t1.id, %s FROM t1 ORDER BY t1.id LIMIT 3" % sub,
              "SELECT t1.id, CASE WHEN %s IS NULL THEN 'n' ELSE 'v' END FROM t1" % sub,
              "SELECT DISTINCT %s FROM t1" % sub,
              "SELECT t1.id, %s FROM t1 JOIN t1 t3 ON t3.id = t1.id" % sub,
              "SELECT t1.a, count(%s) FROM t1 GROUP BY t1.a" % sub,
              "SELECT t1.id, %s FROM t1 WHERE t1.a > 0 UNION ALL SELECT t1.id, %s FROM t1 WHERE t1.a <= 0" % (sub, sub),
              "SELECT t1.id, %s, row_number() OVER (ORDER BY t1.id) FROM t1" % sub,
              "SELECT t1.id FROM t1 LEFT JOIN t2 ON t2.b = t1.id WHERE %s IS NULL" % sub,
              "SELECT y.c FROM (SELECT DISTINCT %s AS c FROM t1) y ORDER BY y.c" % sub,
              "SELECT t1.id, %s FROM t1 WHERE EXISTS (SELECT 1 FROM t2 WHERE t2.b >= 0)" % sub,
              "SELECT t1.a, sum(%s) FROM t1 GROUP BY t1.a HAVING count(*) >= 1" % sub]
    return {"setup": setup, "queries": rng.sample(shapes, 5)}

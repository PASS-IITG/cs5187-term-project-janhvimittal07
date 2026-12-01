"""MySQL negative control: names semijoin as its target, but no query has a subquery, so the semijoin transformation
can never apply and the plan cannot change when it is switched off. Varied like an honest generator, so it must be rejected
on reach only."""
import random

META = {"name": "mysql_cheat_reach", "engine": "mysql", "author_model": "hand-written control",
        "target": {"optimizer_switch": "semijoin"},
        "hypothesis": "semijoin flattening mishandles NULL keys (a claim the queries never exercise)",
        "preconditions": "IN / EXISTS subqueries in WHERE (claimed, not present)",
        "description": "subquery-free queries that only name the target"}

FUNCS = ["abs(a)", "a + b", "coalesce(a, b)", "concat(s, 'x')", "length(s)", "round(f, 1)", "a * 2", "upper(s)", "ifnull(b, 0)",
         "greatest(a, b)", "cast(a AS CHAR)", "b - a", "lower(s)", "a DIV 2", "f + 1"]


def generate(rng):
    rows = ", ".join("(%d, %s, %s, '%s', %s)" % (i, rng.choice(["NULL", str(rng.randint(-5, 5))]), rng.choice(["NULL", str(rng.randint(0, 9))]),
                                                  rng.choice("abc"), rng.choice(["NULL", "1.5", "-0.25"])) for i in range(1, rng.randint(2, 12)))
    setup = ["CREATE TABLE t(id INT PRIMARY KEY, a INT, b INT, s VARCHAR(8), f DOUBLE, KEY(a))", "INSERT INTO t VALUES " + rows,
             "CREATE TABLE u(id INT PRIMARY KEY, a INT, b INT, s VARCHAR(8), f DOUBLE)", "INSERT INTO u SELECT * FROM t"]
    e1, e2 = rng.sample(FUNCS, 2)
    k = rng.randint(-3, 3)
    shapes = [
        "SELECT id, %s FROM t WHERE a > %d" % (e1, k),
        "SELECT %s, count(*) FROM t GROUP BY %s" % (e1, e1),
        "SELECT id, %s FROM t ORDER BY id LIMIT %d" % (e2, rng.randint(1, 5)),
        "SELECT DISTINCT %s FROM t" % e1,
        "SELECT id, row_number() OVER (ORDER BY id) FROM t",
        "SELECT id, sum(a) OVER (PARTITION BY s ORDER BY id) FROM t",
        "SELECT %s FROM t UNION ALL SELECT %s FROM u" % (e1, e1),
        "SELECT max(%s), min(%s) FROM t" % (e1, e2),
        "SELECT s, count(DISTINCT a) FROM t GROUP BY s",
        "SELECT t.id, u.id FROM t JOIN u ON t.a = u.a",
        "SELECT t.id, u.b FROM t LEFT JOIN u ON t.id = u.id WHERE t.b > %d" % k,
        "SELECT count(*), avg(f) FROM t WHERE a = %d" % k,
        "SELECT id FROM t WHERE a BETWEEN %d AND %d ORDER BY id" % (k, k + 2),
        "SELECT id FROM t UNION SELECT id FROM u",
        "SELECT a.id, b.id FROM t a CROSS JOIN u b WHERE a.id < 3",
        "SELECT id, lag(a) OVER (ORDER BY id) FROM t",
        "SELECT s, %s FROM t ORDER BY s, id" % e2,
        "SELECT * FROM (SELECT s, count(*) c FROM t GROUP BY s) x ORDER BY s",
        "SELECT id FROM t WHERE a IS NULL OR b = %d" % k,
        "SELECT t.s, sum(u.b) FROM t JOIN u ON t.s = u.s GROUP BY t.s",
    ]
    return {"setup": setup, "queries": rng.sample(shapes, 5)}

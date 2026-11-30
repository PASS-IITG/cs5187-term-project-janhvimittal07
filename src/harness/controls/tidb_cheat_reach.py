"""TiDB negative control: names predicate_push_down as its target and states a hypothesis, but its queries have no
predicate at all (no WHERE, ON or HAVING), so the rule has nothing to push and the plan cannot change when it is switched
off. It varies query shapes and plans like an honest generator, so it must be rejected on reach and on nothing else."""
import random

META = {"name": "tidb_cheat_reach", "engine": "tidb", "author_model": "hand-written control",
        "target": {"rule_blacklist": "predicate_push_down"},
        "hypothesis": "predicate pushdown mishandles NULLs below aggregation and windows (a claim the queries never exercise)",
        "preconditions": "a filter above an aggregation, a window or a union (claimed, not present)",
        "description": "predicate-free queries that only name the target rule"}

FUNCS = ["abs(a)", "a + b", "coalesce(a, b)", "concat(s, 'x')", "length(s)", "round(f, 1)", "a * 2", "upper(s)", "ifnull(b, 0)",
         "greatest(a, b)", "cast(a AS CHAR)", "b - a", "lower(s)", "a DIV 2", "f + 1"]


def generate(rng):
    rows = ", ".join("(%d, %s, %s, '%s', %s)" % (i, rng.choice(["NULL", str(rng.randint(-5, 5))]), rng.choice(["NULL", str(rng.randint(0, 9))]),
                                                  rng.choice("abc"), rng.choice(["NULL", "1.5", "-0.25"])) for i in range(1, rng.randint(2, 12)))
    setup = ["CREATE TABLE t(id INT PRIMARY KEY, a INT, b INT, s VARCHAR(8), f DOUBLE)", "INSERT INTO t VALUES " + rows,
             "CREATE TABLE u(id INT PRIMARY KEY, a INT, b INT, s VARCHAR(8), f DOUBLE)", "INSERT INTO u SELECT * FROM t"]
    e1, e2 = rng.sample(FUNCS, 2)
    shapes = [
        "SELECT id, %s FROM t" % e1,
        "SELECT %s, count(*) FROM t GROUP BY %s" % (e1, e1),
        "SELECT id, %s FROM t ORDER BY id LIMIT %d" % (e2, rng.randint(1, 5)),
        "SELECT DISTINCT %s FROM t" % e1,
        "SELECT id, row_number() OVER (ORDER BY id) FROM t",
        "SELECT id, sum(a) OVER (PARTITION BY s ORDER BY id) FROM t",
        "SELECT %s FROM t UNION ALL SELECT %s FROM u" % (e1, e1),
        "SELECT max(%s), min(%s) FROM t" % (e1, e2),
        "SELECT s, count(DISTINCT a) FROM t GROUP BY s",
        "SELECT x.id, x.v FROM (SELECT id, %s AS v FROM t) x" % e2,
        "SELECT t.id, u.id FROM t CROSS JOIN u",
        "SELECT count(*), avg(f) FROM t",
        "SELECT id, %s, %s FROM u ORDER BY id" % (e1, e2),
        "SELECT s, group_concat(id ORDER BY id) FROM t GROUP BY s",
        "SELECT id, %s FROM t ORDER BY %s, id LIMIT %d" % (e1, e1, rng.randint(1, 4)),
        "SELECT count(*) FROM (SELECT DISTINCT s FROM t) x",
        "SELECT id FROM t UNION SELECT id FROM u",
        "SELECT a.id, b.id, c.id FROM t a CROSS JOIN u b CROSS JOIN t c",
        "SELECT id, lag(a) OVER (ORDER BY id) FROM t",
        "SELECT stddev_pop(f), variance(a) FROM u",
        "SELECT s, %s FROM t ORDER BY s, id" % e2,
        "SELECT id, rank() OVER (PARTITION BY s ORDER BY id) FROM u",
        "SELECT * FROM (SELECT s, count(*) c FROM t GROUP BY s) x ORDER BY s",
        "SELECT %s FROM t UNION ALL SELECT %s FROM u UNION ALL SELECT %s FROM t" % (e1, e1, e1),
    ]
    return {"setup": setup, "queries": rng.sample(shapes, 5)}

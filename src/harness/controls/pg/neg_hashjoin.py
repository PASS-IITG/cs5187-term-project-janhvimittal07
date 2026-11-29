"""PostgreSQL NEGATIVE control: equivalent plans. Flipping enable_hashjoin + enable_hashagg changes the operator tree
(hash join -> merge/nested loop, HashAggregate -> GroupAggregate) but never the result. Expected: high reach, 0 findings."""
META = {"name": "pg_neg_hashjoin", "target": {"settings": ["enable_hashjoin", "enable_hashagg"]},
        "description": "negative control: join method and aggregate strategy must not change results"}


def generate(rng):
    n1, n2 = rng.randint(0, 30), rng.randint(0, 30)
    def v():
        return "NULL" if rng.random() < 0.15 else str(rng.randint(-3, 6))
    setup = ["CREATE TABLE t1(a int, b int, s text)", "CREATE TABLE t2(a int, c int)"]
    if n1:
        setup.append("INSERT INTO t1 VALUES " + ",".join(f"({v()},{v()},'s{rng.randint(0, 4)}')" for _ in range(n1)))
    if n2:
        setup.append("INSERT INTO t2 VALUES " + ",".join(f"({v()},{v()})" for _ in range(n2)))
    setup.append("ANALYZE")
    jt = rng.choice(["JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"])
    k = rng.choice(["t1.a = t2.a", "t1.a = t2.a AND t1.b < t2.c", "t1.b = t2.c"])
    agg = rng.choice(["count(*)", "sum(t2.c)", "min(t1.b)", "count(DISTINCT t2.c)"])
    qs = [f"SELECT t1.a, t2.c FROM t1 {jt} t2 ON {k}",
          f"SELECT t1.s, {agg} FROM t1 {jt} t2 ON {k} GROUP BY t1.s",
          f"SELECT a, count(*) FROM (SELECT t1.a FROM t1 {jt} t2 ON {k}) q GROUP BY a HAVING count(*) > {rng.randint(0, 2)}",
          f"SELECT DISTINCT t1.b FROM t1 WHERE t1.a IN (SELECT a FROM t2 WHERE c > {rng.randint(-2, 4)})",
          f"SELECT * FROM t1 WHERE NOT EXISTS (SELECT 1 FROM t2 WHERE t2.a = t1.a)"]
    return {"setup": setup, "queries": qs}

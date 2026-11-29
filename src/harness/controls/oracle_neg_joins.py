"""DuckDB NEGATIVE control for TLP / NoREC (SLDF_ORACLES=1): ordinary joins, outer joins, aggregates and subqueries over
small integer tables with NULLs. Expected: 0 oracle findings."""
META = {"name": "duck_oracle_neg_joins", "target": {"optimizer": "join_order"}, "description": "negative control for the semantic oracles"}


def generate(rng):
    def v():
        return "NULL" if rng.random() < 0.15 else str(rng.randint(-3, 6))
    n1, n2 = rng.randint(0, 25), rng.randint(0, 25)
    setup = ["CREATE TABLE t1(a INTEGER, b INTEGER, s VARCHAR)", "CREATE TABLE t2(a INTEGER, c INTEGER)"]
    if n1:
        setup.append("INSERT INTO t1 VALUES " + ",".join(f"({v()},{v()},'s{rng.randint(0, 4)}')" for _ in range(n1)))
    if n2:
        setup.append("INSERT INTO t2 VALUES " + ",".join(f"({v()},{v()})" for _ in range(n2)))
    jt = rng.choice(["JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"])
    k = rng.choice(["t1.a = t2.a", "t1.a = t2.a AND t1.b < t2.c", "t1.b = t2.c"])
    w = rng.choice(["t2.c IS NULL OR t1.b > 2", "t1.a IN (SELECT a FROM t2 WHERE c > 0)", "NOT (t1.b = t2.c)", "coalesce(t2.c, -1) < t1.a"])
    return {"setup": setup, "queries": [f"SELECT t1.a, t2.c FROM t1 {jt} t2 ON {k} WHERE {w}",
                                        f"SELECT t1.s, count(*), sum(t2.c) FROM t1 {jt} t2 ON {k} WHERE {w} GROUP BY t1.s",
                                        f"SELECT DISTINCT t1.b FROM t1 {jt} t2 ON {k}"]}

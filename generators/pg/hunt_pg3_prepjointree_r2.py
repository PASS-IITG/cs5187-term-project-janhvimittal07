import random

META = {"name": "hunt_pg3_prepjointree_r2", "author_model": "claude-sonnet", "target": {},
        "hypothesis": "remove_redundant_nullability_quals / has_notnull_forced_var and PlaceHolderVar handling in pull_up_simple_subquery / remove_useless_result_rtes assume a NOT NULL column or a subquery constant stays non-null; under outer joins (nested, FULL, LATERAL, UNION ALL appendrels, RTE_RESULT children) the Var is null-extended, so IS [NOT] NULL / COALESCE / NOT / IS DISTINCT FROM quals above the join may be wrongly stripped or PHVs mismatched.",
        "preconditions": "NOT NULL columns on nullable side of outer joins, IS [NOT] NULL quals in WHERE and ON, simple subqueries with constant/expression targets pulled up under outer joins, RTE_RESULT subqueries, lateral subqueries, UNION ALL subqueries, EXISTS/IN sublinks converted to semijoins.",
        "description": "outer-join nullability and PHV stress for prepjointree"}


def generate(rng):
    na = rng.choice([6, 12, 40])
    nb = rng.choice([0, 5, 9, 30])
    big = rng.random() < 0.4
    setup = [
        "CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, s text NOT NULL DEFAULT 'q')",
        "CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, s text)",
        "CREATE TABLE c (id int UNIQUE, x int NOT NULL, y int)",
        f"INSERT INTO a SELECT g, g % 5, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 7 END, 's' || (g % 3) FROM generate_series(1, {na}) g",
        f"INSERT INTO b SELECT g, g % 6, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 4 END, CASE WHEN g % 5 = 0 THEN NULL ELSE 's' || (g % 2) END FROM generate_series(1, {nb}) g",
        "INSERT INTO c SELECT g, g % 4, CASE WHEN g % 2 = 0 THEN NULL ELSE g % 3 END FROM generate_series(1, 8) g",
        "INSERT INTO c VALUES (NULL, 1, 1), (NULL, 2, NULL)",
    ]
    if big:
        setup.append("INSERT INTO a SELECT g, g % 50, g % 11, 'z' FROM generate_series(1000, 4000) g")
        setup.append("INSERT INTO b SELECT g, g % 60, g % 13, 'z' FROM generate_series(1000, 3000) g")
    setup += ["ANALYZE a", "ANALYZE b", "ANALYZE c"]

    def pred(al):
        k = rng.randint(0, 14)
        nx, ny = al + ".x", al + ".y"
        return [
            f"{nx} IS NULL", f"{nx} IS NOT NULL", f"{ny} IS NULL", f"{ny} IS NOT NULL",
            f"COALESCE({nx}, -1) = -1", f"{nx} IS DISTINCT FROM 2", f"NOT ({nx} > 2)",
            f"({nx} IS NOT NULL OR a.y > 3)", f"({nx} IS NULL AND a.y IS NOT NULL)",
            f"COALESCE({ny}, 0) = 0", f"{ny} IS NOT DISTINCT FROM NULL",
            f"CASE WHEN {nx} IS NULL THEN true ELSE {nx} > 1 END",
            f"({nx} IS NOT NULL) = false", f"{nx} = ANY (ARRAY[1,2,NULL])",
            f"NOT ({ny} IS NOT NULL AND {nx} < 3)",
        ][k]

    def q_left():
        return f"SELECT a.id, b.id, b.x FROM a LEFT JOIN b ON a.x = b.x AND b.y {rng.choice(['> 0', 'IS NOT NULL', 'IS NULL'])} WHERE {pred('b')}"

    def q_sub():
        k = rng.choice(["s.one", "s.xp", "s.x"])
        return (f"SELECT a.id, {k} FROM a LEFT JOIN (SELECT x, y, 1 AS one, x + 1 AS xp FROM b WHERE id % 2 = 1) s "
                f"ON a.x = s.x WHERE {rng.choice([k + ' IS NULL', k + ' IS NOT NULL', 'COALESCE(' + k + ', 0) = 0', 'NOT (' + k + ' IS NOT NULL)', k + ' IS DISTINCT FROM 1'])}")

    def q_nested():
        return (f"SELECT a.id, b.id, c.id FROM a LEFT JOIN (b LEFT JOIN c ON b.y = c.y) ON a.x = b.x "
                f"WHERE {pred('c')} OR {pred('b')}")

    def q_nested2():
        return (f"SELECT a.id, s.cx, s.bx FROM a LEFT JOIN (SELECT b.x AS bx, c.x AS cx, 7 AS k FROM b LEFT JOIN c ON b.x = c.x) s "
                f"ON a.y = s.bx WHERE s.cx IS NOT NULL OR s.k IS NULL")

    def q_full():
        return (f"SELECT a.id, s.x, s.k FROM a FULL JOIN (SELECT x, 3 AS k FROM c) s ON a.x = s.x "
                f"WHERE {rng.choice(['s.k IS NULL', 's.x IS NOT NULL', 'a.x IS NULL', 'COALESCE(s.k, 0) = 3', 'a.x IS NOT NULL AND s.k IS NULL'])}")

    def q_lat():
        return (f"SELECT a.id, l.k, l.x FROM a LEFT JOIN LATERAL (SELECT b.x, 1 AS k FROM b WHERE b.x = a.x AND b.y IS NOT DISTINCT FROM a.y) l ON true "
                f"WHERE {rng.choice(['l.k IS NULL', 'l.x IS NULL', 'l.k IS NOT NULL', 'COALESCE(l.k, 0) = 0'])}")

    def q_union():
        return (f"SELECT a.id, u.v, u.w FROM a LEFT JOIN (SELECT x AS v, 1 AS w FROM b UNION ALL SELECT x, 2 FROM c) u ON a.x = u.v "
                f"WHERE {rng.choice(['u.w IS NULL', 'u.w = 2', 'u.v IS NULL', 'COALESCE(u.w, 9) = 9', 'u.w IS NOT NULL'])}")

    def q_result():
        return (f"SELECT a.id, r.v, r.v2 FROM a LEFT JOIN (SELECT {rng.choice(['1', '2', 'NULL::int'])} AS v, 'k' AS v2) r ON a.x = r.v "
                f"WHERE {rng.choice(['r.v IS NULL', 'r.v2 IS NULL', 'r.v2 IS NOT NULL', 'COALESCE(r.v2, 0::text) = 0::text'])}")

    def q_result2():
        return (f"SELECT a.id, b.id, r.v FROM a LEFT JOIN (b LEFT JOIN (SELECT 1 AS v) r ON b.x = r.v) ON a.x = b.x "
                f"WHERE r.v IS NULL AND b.x IS NOT NULL OR a.id < 3")

    def q_values():
        return (f"SELECT v.c, a.id, a.y FROM (VALUES (1), (2), (NULL)) v(c) LEFT JOIN a ON a.x = v.c "
                f"WHERE {rng.choice(['a.id IS NULL', 'a.x IS NULL', 'a.y IS NOT NULL', 'v.c IS NULL'])}")

    def q_sub_exists():
        return (f"SELECT a.id FROM a LEFT JOIN b ON a.x = b.x WHERE {rng.choice(['EXISTS', 'NOT EXISTS'])} "
                f"(SELECT 1 FROM c WHERE c.x = b.x AND c.y IS NOT DISTINCT FROM a.y) AND {pred('b')}")

    def q_in():
        return (f"SELECT a.id, b.x FROM a LEFT JOIN b ON a.id = b.id WHERE b.x {rng.choice(['IN', 'NOT IN'])} (SELECT y FROM c) "
                f"OR {pred('b')}")

    def q_self():
        return (f"SELECT a1.id, a2.id FROM a a1 LEFT JOIN a a2 ON a1.id = a2.id AND a2.y IS NOT NULL "
                f"WHERE {rng.choice(['a2.x IS NULL', 'a2.y IS NULL', 'a2.x IS NOT NULL', 'a2.id IS NULL'])}")

    def q_agg():
        return (f"SELECT s.k, count(*), count(s.x) FROM a LEFT JOIN (SELECT x, 'n' AS k FROM b) s ON a.x = s.x "
                f"GROUP BY s.k")

    def q_wrapped():
        return (f"SELECT t.id, t.z FROM (SELECT a.id, COALESCE(b.x, 99) AS z, b.x AS bx FROM a LEFT JOIN b ON a.y = b.y) t "
                f"WHERE {rng.choice(['t.bx IS NULL', 't.z = 99', 't.bx IS NOT NULL', 't.z IS NOT NULL'])}")

    def q_right():
        return (f"SELECT a.id, b.id, c.id FROM a RIGHT JOIN b ON a.x = b.x LEFT JOIN c ON c.x = a.x "
                f"WHERE {pred('a')} AND {pred('c')}")

    def q_empty():
        base = ("SELECT a.id, s.one FROM a LEFT JOIN (SELECT x, 1 AS one FROM b) s ON a.x = s.x WHERE s.one IS NULL")
        eq = ("SELECT a.id, NULL::int FROM a WHERE NOT EXISTS (SELECT 1 FROM b WHERE b.x = a.x OFFSET 0)")
        return {"sql": f"({base} EXCEPT ALL {eq}) UNION ALL ({eq} EXCEPT ALL {base})", "expect_empty": True}

    pool = [q_left, q_sub, q_nested, q_nested2, q_full, q_lat, q_union, q_result, q_result2,
            q_values, q_sub_exists, q_in, q_self, q_agg, q_wrapped, q_right]
    n = rng.randint(4, 6)
    qs = [rng.choice(pool)() for _ in range(n)]
    if rng.random() < 0.5:
        qs.append(q_empty())
    return {"setup": setup, "queries": qs}

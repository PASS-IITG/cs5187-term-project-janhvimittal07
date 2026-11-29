import random

META = {"name": "hunt_pg3_subselect_r1", "author_model": "claude-sonnet", "target": {},
        "hypothesis": "NOT IN -> anti-join conversion relies on sublink_testexpr_is_not_nullable and query_outputs_are_not_nullable. Outer-join-nullable vars, NOT NULL columns that become nullable under an outer join inside the subselect, coerced outputs (varchar/text, int/bigint, numeric), UNION/VALUES/CTE subselects and mixed NOT NULL constraints may make the planner treat a nullable side as non-null, giving wrong rows (NULL semantic of NOT IN) or internal errors with the new antijoin RTE.",
        "preconditions": "NOT IN / NOT (x IN ..) / EXISTS / ANY sublinks in WHERE or JOIN ON, with NOT NULL columns on the outer and inner sides, nullable inner outputs through LEFT JOINs, coerced types, correlated references.",
        "description": "NOT IN anti-join conversion with nullability and coercion edge cases"}


def generate(rng):
    n = rng.choice([30, 200, 3000])
    setup = [
        "CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, v varchar(5), nn numeric NOT NULL, bg bigint)",
        "CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, v text NOT NULL, nn numeric, bg bigint NOT NULL)",
        "CREATE TABLE c (id int, x int, y int NOT NULL, v varchar(5))",
        f"INSERT INTO a SELECT g, g % 17, CASE WHEN g % 5 = 0 THEN NULL ELSE g % 11 END, "
        f"CASE WHEN g % 7 = 0 THEN NULL ELSE 'v' || (g % 6) END, (g % 4) + 0.50 * (g % 3), "
        f"CASE WHEN g % 9 = 0 THEN NULL ELSE g % 13 END FROM generate_series(1, {n}) g",
        f"INSERT INTO b SELECT g, g % 13, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 9 END, 'v' || (g % 5), "
        f"CASE WHEN g % 6 = 0 THEN NULL ELSE (g % 3) * 1.0 END, g % 10 FROM generate_series(1, {max(10, n // 3)}) g",
        "INSERT INTO c SELECT g, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 8 END, g % 6, 'v' || (g % 4) FROM generate_series(1, 40) g",
        "INSERT INTO a VALUES (100001, 2147483647, NULL, NULL, 0, NULL), (100002, -2147483648, 0, 'v0', 1.0, 0)",
        "CREATE TABLE e (x int NOT NULL, y int)",
        "ANALYZE a", "ANALYZE b", "ANALYZE c", "ANALYZE e",
    ]
    if rng.random() < 0.5:
        setup.insert(-4, "CREATE INDEX ON b (y)")
    if rng.random() < 0.3:
        setup.insert(-4, "INSERT INTO e VALUES (1, NULL), (2, 3)")
        setup.insert(-4, "CREATE UNIQUE INDEX ON c (id) WHERE x IS NOT NULL")

    outer_col = rng.choice(["a.x", "a.y", "a.id", "a.bg", "a.nn", "a.v"])

    def pair(col):
        if col in ("a.x", "a.id"):
            return rng.choice(["b.x", "b.y", "b.bg", "c.x", "c.y", "c.id"])
        if col in ("a.y", "a.bg"):
            return rng.choice(["b.y", "b.x", "b.bg", "c.x", "c.y"])
        if col == "a.nn":
            return rng.choice(["b.nn", "b.x", "b.bg"])
        return rng.choice(["b.v", "c.v"])

    def sub(col):
        icol = pair(col)
        t = icol.split(".")[0]
        r = rng.random()
        if r < 0.25:
            return f"SELECT {icol} FROM {t}"
        if r < 0.45:
            return f"SELECT {icol} FROM {t} WHERE {t}.id % 3 = {rng.randint(0, 2)}"
        if r < 0.6:
            return f"SELECT b2.{icol.split('.')[1]} FROM c LEFT JOIN b b2 ON b2.id = c.id"
        if r < 0.7:
            return f"SELECT {icol} FROM {t} UNION ALL SELECT {icol} FROM {t} WHERE false"
        if r < 0.8:
            return f"SELECT s.k FROM (SELECT {icol} AS k FROM {t}) s"
        if r < 0.9:
            return f"SELECT x FROM e" if "x" in col or "id" in col else f"SELECT y FROM e"
        return f"SELECT {icol} FROM {t} JOIN a a2 ON a2.id = {t}.id"

    def pred():
        col = rng.choice([outer_col, "a.x", "a.y", "a.v"])
        s = sub(col)
        k = rng.random()
        if k < 0.35:
            return f"{col} NOT IN ({s})"
        if k < 0.5:
            return f"NOT ({col} IN ({s}))"
        if k < 0.6:
            return f"{col} IN ({s})"
        if k < 0.7:
            return f"NOT EXISTS (SELECT 1 FROM c WHERE c.x = {col} AND c.y {rng.choice(['<', '>', '='])} {rng.randint(0, 5)})"
        if k < 0.8:
            return f"({col} NOT IN ({s})) IS NOT TRUE"
        if k < 0.9:
            return f"{col} IN (VALUES (1),(2),(NULL),({rng.randint(0, 9)}))"
        return f"{col} NOT IN ({s}) OR a.id % 2 = 0"

    queries = []
    while len(queries) < 3:
        shape = rng.randint(0, 4)
        p = pred()
        if shape == 0:
            q = f"SELECT a.id FROM a WHERE {p} ORDER BY 1"
        elif shape == 1:
            q = (f"SELECT a.id, b.id FROM a LEFT JOIN b ON b.x = a.x WHERE {p} "
                 f"AND (b.y IS NULL OR b.y NOT IN (SELECT c.x FROM c)) ORDER BY 1, 2")
        elif shape == 2:
            q = (f"SELECT a.id, b.id FROM a LEFT JOIN b ON b.id = a.id AND {pred().replace('a.', 'a.')} "
                 f"WHERE {p} ORDER BY 1, 2")
        elif shape == 3:
            q = (f"SELECT a.id FROM a FULL JOIN b ON a.x = b.x WHERE b.y NOT IN (SELECT y FROM c) "
                 f"OR a.y NOT IN (SELECT x FROM c WHERE y > 2) ORDER BY 1")
        else:
            q = (f"SELECT count(*), sum(a.x) FROM a WHERE a.id NOT IN (SELECT b.id FROM b LEFT JOIN c ON c.id = b.id "
                 f"WHERE {rng.choice(['c.x IS NULL', 'c.x IS NOT NULL', 'true'])}) AND {p}")
        queries.append(q)

    col = rng.choice(["a.x", "a.y", "a.bg"])
    icol = rng.choice(["b.y", "b.bg", "c.x", "b.x"])
    t = icol.split(".")[0]
    s = f"SELECT {icol} FROM {t}"
    equiv = (f"CASE WHEN NOT EXISTS ({s}) THEN true WHEN {col} IS NULL THEN NULL "
             f"WHEN EXISTS (SELECT 1 FROM {t} WHERE {icol} = {col}) THEN false "
             f"WHEN EXISTS (SELECT 1 FROM {t} WHERE {icol} IS NULL) THEN NULL ELSE true END")
    q1 = f"SELECT a.id FROM a WHERE {col} NOT IN ({s})"
    q2 = f"SELECT a.id FROM a WHERE ({equiv}) IS TRUE"
    queries.append({"sql": f"(({q1}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q1}))", "expect_empty": True})
    # outer-join nullable variant
    q3 = f"SELECT a.id, b.id FROM a LEFT JOIN b ON b.id = a.id - 1 WHERE b.x NOT IN (SELECT c.y FROM c)"
    q4 = (f"SELECT a.id, b.id FROM a LEFT JOIN b ON b.id = a.id - 1 WHERE (CASE WHEN NOT EXISTS (SELECT c.y FROM c) THEN true "
          f"WHEN b.x IS NULL THEN NULL WHEN EXISTS (SELECT 1 FROM c WHERE c.y = b.x) THEN false ELSE true END) IS TRUE")
    queries.append({"sql": f"(({q3}) EXCEPT ALL ({q4})) UNION ALL (({q4}) EXCEPT ALL ({q3}))", "expect_empty": True})
    return {"setup": setup, "queries": queries}

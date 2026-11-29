import random

META = {"name": "hunt_pg3_plancat_r2", "author_model": "claude-sonnet",
        "target": {},
        "hypothesis": "get_relation_notnullatts/find_relation_notnullatts record NOT NULL attnums per relation. Hypothesis: NOT NULL ... NO INHERIT on an inheritance/partition parent, NOT VALID not-null constraints, and dropped/added not-null after loading data make the planner treat a column as non-null (IS NULL folded to false, outer join reduced to inner, NOT IN turned into anti join) while child rows or pre-existing rows still contain NULLs.",
        "preconditions": "Tables with NOT NULL constraints of different kinds (inherit, NO INHERIT, NOT VALID), inheritance children holding NULLs, outer joins whose nullable side carries those columns, IS NULL / IS NOT NULL / NOT IN / COALESCE predicates in WHERE.",
        "description": "not-null attribute inference vs inheritance, NO INHERIT and NOT VALID constraints under outer joins"}


def generate(rng):
    mode = rng.choice(["noinherit", "notvalid", "inherit", "dropnn"])
    n = rng.choice([30, 300, 3000])
    setup = []
    if mode == "noinherit":
        setup += ["CREATE TABLE p (id int, a int, b int, CONSTRAINT p_nn NOT NULL a NO INHERIT)",
                  "CREATE TABLE c () INHERITS (p)",
                  f"INSERT INTO p SELECT g, g % 7, g % 3 FROM generate_series(1, {n}) g",
                  f"INSERT INTO c SELECT g + 100000, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 7 END, g % 3 FROM generate_series(1, {n}) g"]
        base = "p"
    elif mode == "notvalid":
        setup += ["CREATE TABLE p (id int, a int, b int)",
                  f"INSERT INTO p SELECT g, CASE WHEN g % 5 = 0 THEN NULL ELSE g % 7 END, g % 3 FROM generate_series(1, {n}) g",
                  "ALTER TABLE p ADD CONSTRAINT p_nn NOT NULL a NOT VALID"]
        base = "p"
    elif mode == "inherit":
        setup += ["CREATE TABLE p (id int, a int NOT NULL, b int)",
                  "CREATE TABLE c () INHERITS (p)",
                  f"INSERT INTO p SELECT g, g % 7, g % 3 FROM generate_series(1, {n}) g",
                  f"INSERT INTO c SELECT g + 100000, g % 7, NULLIF(g % 3, 0) FROM generate_series(1, {n}) g"]
        base = "p"
    else:
        setup += ["CREATE TABLE p (id int, a int NOT NULL, b int)",
                  "CREATE TABLE c () INHERITS (p)",
                  "ALTER TABLE c ALTER COLUMN a DROP NOT NULL" if False else "SELECT 1",
                  f"INSERT INTO p SELECT g, g % 7, g % 3 FROM generate_series(1, {n}) g",
                  "ALTER TABLE p ALTER COLUMN a DROP NOT NULL",
                  f"INSERT INTO p SELECT g + 100000, NULL, g % 3 FROM generate_series(1, {n // 3 + 1}) g"]
        base = "p"
    setup += ["CREATE TABLE o (id int, x int)",
              f"INSERT INTO o SELECT g, g % 9 FROM generate_series(1, {max(n // 2, 10)}) g",
              "INSERT INTO o VALUES (NULL, NULL), (0, 0)",
              "CREATE INDEX o_i ON o (id)",
              "ANALYZE p", "ANALYZE o"]
    if mode in ("noinherit", "inherit"):
        setup.append("ANALYZE c")
    preds = ["a IS NULL", "a IS NOT NULL", "a IS NULL OR b = 1", "coalesce(a, -1) = -1",
             "a IS DISTINCT FROM 3", "NOT (a IS NOT NULL)", "a IS NULL AND b IS NOT NULL",
             "a NOT IN (1, 2)", "a IN (1, 2) OR a IS NULL", "(a IS NULL) IS NOT FALSE"]
    pr = rng.choice(preds)
    pr2 = rng.choice(preds)
    q1 = f"SELECT p.id, p.a, p.b FROM {base} p WHERE {pr}"
    q2 = f"SELECT o.id, p.a FROM o LEFT JOIN {base} p ON p.id = o.id WHERE {pr2.replace('a', 'p.a').replace('b ', 'p.b ')}"
    q3 = f"SELECT p.id, o.x FROM {base} p LEFT JOIN o ON o.id = p.id AND o.x > 2 WHERE o.x IS NULL AND ({pr.replace('a', 'p.a').replace('b ', 'p.b ')})"
    only = f"SELECT p.a FROM ONLY {base} p WHERE {pr}"
    q4 = {"sql": f"(SELECT p.id FROM {base} p WHERE {pr}) EXCEPT ALL (SELECT s.id FROM (SELECT id, a, b FROM {base} OFFSET 0) s(id, a, b) WHERE {pr.replace('a', 's.a').replace('b ', 's.b ')}) "
                  f"UNION ALL (SELECT s.id FROM (SELECT id, a, b FROM {base} OFFSET 0) s(id, a, b) WHERE {pr.replace('a', 's.a').replace('b ', 's.b ')}) EXCEPT ALL (SELECT p.id FROM {base} p WHERE {pr})",
          "expect_empty": True}
    q5 = f"SELECT count(*) FROM o WHERE o.id NOT IN (SELECT p.a FROM {base} p WHERE {pr})"
    q6 = f"SELECT o.x, count(*), count(p.a) FROM o FULL JOIN {base} p ON p.a = o.x WHERE {pr2.replace('a', 'p.a').replace('b ', 'p.b ')} OR o.id IS NULL GROUP BY o.x"
    qs = [q1, q2, q3, q4, q5, q6, only]
    rest = qs[3:]
    rng.shuffle(rest)
    return {"setup": setup, "queries": (qs[:3] + rest)[:rng.choice([4, 5, 6])]}

import random

META = {"name": "hunt_pg3_subselect_r2", "author_model": "claude-sonnet", "target": {},
        "hypothesis": "NOT IN -> anti-join conversion (sublink_testexpr_is_not_nullable / query_outputs_are_not_nullable / add_antijoin_rte) assumes sub-select outputs and outer test expressions are non-null. Outputs made nullable by outer joins inside the subquery, by coercions (int/bigint/smallint/numeric, varchar/text), expressions, grouping, or outer-join-nullable outer expressions, may be wrongly judged not-nullable, which gives wrong NOT IN results. expect_empty queries compare NOT IN with a NOT EXISTS ((v = E) IS NOT FALSE) form.",
        "preconditions": "NOT IN / <> ALL / NOT(IN) sublinks at top-level WHERE or in JOIN ON, uncorrelated and correlated, with NOT NULL and nullable columns of mixed types, nullable-side outer join columns, VALUES lists, EXISTS with trivial subqueries.",
        "description": "NOT IN anti-join conversion nullability and coercion stress"}

NUM = ["x", "y", "k", "sm", "n", "nn"]
TXT = ["s", "v"]
NUMPOOL = ["0", "1", "2", "3", "NULL", "NULL", "-1", "5", "7", "1"]
TXTPOOL = ["'a'", "'A'", "''", "NULL", "'b '", "'b'", "NULL", "'abc'"]
VPOOL = ["'a'", "'ab'", "'abc'", "''", "'b'"]


def mk_table(rng, name, n, big, edges):
    ddl = ("CREATE TABLE " + name + " (id int PRIMARY KEY, x int, y bigint, k int NOT NULL, "
           "sm smallint, n numeric, nn numeric NOT NULL, s text, v varchar(3) NOT NULL)")
    out = [ddl]
    if big:
        m = rng.choice([5, 20, 100])
        out.append(
            f"INSERT INTO {name} SELECT i, CASE WHEN i%7=0 THEN NULL ELSE i%{m} END, "
            f"CASE WHEN i%11=0 THEN NULL ELSE (i%{m})::bigint END, i%{m+3}, "
            f"CASE WHEN i%13=0 THEN NULL ELSE (i%{m})::smallint END, "
            f"CASE WHEN i%5=0 THEN NULL ELSE (i%{m})::numeric/ 1 END, i%{m}, "
            f"CASE WHEN i%9=0 THEN NULL ELSE chr(97+i%5) END, chr(97+i%4) FROM generate_series(1,{n}) i")
    else:
        rows = []
        for i in range(1, n + 1):
            x = rng.choice(NUMPOOL + ([edges] if rng.random() < 0.1 else []))
            y = rng.choice(NUMPOOL)
            k = rng.choice([v for v in NUMPOOL if v != "NULL"])
            sm = rng.choice(NUMPOOL)
            nu = rng.choice(NUMPOOL + ["1.0", "1.00", "0.0"])
            nn = rng.choice([v for v in NUMPOOL if v != "NULL"] + ["1.00"])
            rows.append(f"({i},{x},{y},{k},{sm},{nu},{nn},{rng.choice(TXTPOOL)},{rng.choice(VPOOL)})")
        if rows:
            out.append(f"INSERT INTO {name} VALUES " + ",".join(rows))
    if rng.random() < 0.5:
        out.append(f"CREATE INDEX {name}_x ON {name}(x)")
    if rng.random() < 0.4:
        out.append(f"CREATE INDEX {name}_k ON {name}(k)")
    out.append(f"ANALYZE {name}")
    return out


def item(rng, grp, al):
    c = rng.choice(grp)
    if grp is NUM:
        return rng.choice([f"{al}.{c}", f"{al}.{c}", f"{al}.{c}", f"coalesce({al}.{c}, 0)",
                           f"{al}.{c}+1", f"{al}.{c}::bigint", f"{al}.{c}::numeric",
                           f"{al}.{c}::int"]), c
    return rng.choice([f"{al}.{c}", f"{al}.{c}", f"lower({al}.{c})", f"coalesce({al}.{c}, 'a')",
                       f"{al}.{c}::text"]), c


def sub(rng, grp, correlated_to=None):
    kind = rng.randrange(10)
    r = rng.choice([0, 1, 2, 3])
    if kind == 0:
        it, c = item(rng, grp, "s")
        return f"SELECT {it} FROM b s"
    if kind == 1:
        it, c = item(rng, grp, "s")
        return f"SELECT {it} FROM b s WHERE s.k > {r}"
    if kind == 2:
        it, c = item(rng, grp, "s")
        return f"SELECT {it} FROM b s WHERE s.{c} IS NOT NULL"
    if kind == 3:
        it, c = item(rng, grp, rng.choice(["s", "u"]))
        return f"SELECT {it} FROM b s JOIN c u ON u.k = s.k"
    if kind == 4:
        it, c = item(rng, grp, "u")
        return f"SELECT {it} FROM b s LEFT JOIN c u ON u.k = s.k AND u.id > {r}"
    if kind == 5:
        it, c = item(rng, grp, "s")
        return f"SELECT {it} FROM c u RIGHT JOIN b s ON u.k = s.k AND u.id > {r}"
    if kind == 6:
        c = rng.choice(grp)
        return f"SELECT s.{c} FROM b s GROUP BY s.{c}"
    if kind == 7:
        it, c = item(rng, grp, "s")
        return f"SELECT {it} FROM c s WHERE false"
    if kind == 8:
        it, c = item(rng, grp, "s")
        return f"SELECT {it} FROM b s FULL JOIN c u ON u.k = s.k WHERE s.id IS NULL OR u.id IS NULL" if False else f"SELECT {it} FROM b s WHERE s.k <> {r} OR s.id < 3"
    it, c = item(rng, grp, "s")
    return f"SELECT DISTINCT {it} FROM b s"


def outer_expr(rng, grp, als):
    al = rng.choice(als)
    c = rng.choice(grp)
    if grp is NUM:
        return rng.choice([f"{al}.{c}", f"{al}.{c}", f"{al}.{c}", f"coalesce({al}.{c}, 1)",
                           f"{al}.{c}::bigint", f"{al}.{c}::numeric", f"{al}.{c}+0"])
    return rng.choice([f"{al}.{c}", f"{al}.{c}", f"{al}.{c}::text", f"upper({al}.{c})"])


def pred(rng, als, depth=0):
    grp = NUM if rng.random() < 0.8 else TXT
    E = outer_expr(rng, grp, als)
    S = sub(rng, grp)
    form = rng.randrange(14)
    if form in (0, 1, 2):
        return f"{E} NOT IN ({S})"
    if form == 3:
        return f"NOT ({E} IN ({S}))"
    if form == 4:
        return f"{E} IN ({S})"
    if form == 5:
        return f"({E} IS NULL OR {E} NOT IN ({S}))"
    if form == 6:
        return f"({E} NOT IN ({S})) IS NOT TRUE"
    if form == 7:
        return f"{E} <> ALL ({S})"
    if form == 8:
        return f"NOT ({E} = ANY ({S}))"
    if form == 9:
        return f"({E} NOT IN ({S}) OR {als[0]}.k = {rng.choice([0, 1, 2])})"
    if form == 10:
        if grp is NUM:
            vals = rng.choice(["(1),(2)", "(1),(NULL)", "(0),(1),(2),(3)", "(1.0),(2)"])
            return f"{E} NOT IN (VALUES {vals})"
        return f"{E} NOT IN (VALUES ('a'),('b'))"
    if form == 11:
        a0 = als[0]
        return f"NOT EXISTS (SELECT 1 FROM b s WHERE s.x = {a0}.x AND s.id <> {a0}.id)"
    if form == 12:
        return f"{E} NOT IN ({S}) AND NOT ({E} IN ({sub(rng, grp)}))"
    return f"({E}, {als[0]}.k) NOT IN (SELECT s.x, s.k FROM b s)" if grp is NUM else f"{E} NOT IN ({S})"


def from_clause(rng):
    f = rng.randrange(6)
    if f == 0:
        return "a", ["a"], ""
    if f == 1:
        return "a LEFT JOIN c o ON o.k = a.k", ["a", "o"], ""
    if f == 2:
        return "a FULL JOIN c o ON o.k = a.k", ["a", "o"], ""
    if f == 3:
        return "c o LEFT JOIN a ON o.k = a.k AND a.id > 2", ["o", "a"], ""
    if f == 4:
        return "a JOIN c o ON o.k = a.k", ["a", "o"], ""
    return "a LEFT JOIN c o ON o.k = a.x", ["a", "o"], ""


def gen_query(rng):
    fr, als, _ = from_clause(rng)
    sel = "a.id, o.id" if "o" in als and "a" in als else ("a.id" if "a" in als else "o.id")
    sel = sel if "o" in als else "a.id"
    shape = rng.randrange(6)
    p = pred(rng, als)
    if rng.random() < 0.3:
        p = p + rng.choice([" AND ", " OR "]) + pred(rng, als)
    if shape == 0 and "LEFT JOIN" in fr and fr.startswith("a "):
        # sublink in ON clause
        q = f"SELECT {sel} FROM a LEFT JOIN c o ON o.k = a.k AND {pred(rng, ['a'])}"
        return q
    if shape == 1:
        q = f"SELECT count(*) FROM {fr} WHERE {p}"
    elif shape == 2:
        q = f"SELECT {sel} FROM {fr} WHERE {p} AND {als[-1]}.id IS NOT NULL"
    elif shape == 3:
        q = f"SELECT {sel} FROM {fr} WHERE NOT ({p})"
    else:
        q = f"SELECT {sel} FROM {fr} WHERE {p}"
    return q


def selfcheck(rng):
    grp = NUM if rng.random() < 0.8 else TXT
    al = rng.choice(["a", "o"])
    E = outer_expr(rng, grp, [al])
    S = sub(rng, grp)
    fr = "a" if al == "a" else rng.choice(["c o", "a LEFT JOIN c o ON o.k = a.k"])
    if al == "o" and fr.startswith("a"):
        sel = "a.id, o.id"
    elif al == "o":
        sel = "o.id"
    else:
        sel = "a.id"
    q1 = f"SELECT {sel} FROM {fr} WHERE {E} NOT IN ({S})"
    q2 = (f"SELECT {sel} FROM {fr} WHERE NOT EXISTS (SELECT 1 FROM ({S}) q(v) "
          f"WHERE (q.v = {E}) IS NOT FALSE)")
    return {"sql": f"(({q1}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q1}))",
            "expect_empty": True}


def generate(rng):
    big_a = rng.random() < 0.4
    setup = []
    edge = rng.choice(["2147483647", "-2147483648", "0"])
    setup += mk_table(rng, "a", rng.choice([2000, 4000]) if big_a else rng.choice([0, 6, 12, 25]), big_a, edge)
    big_b = rng.random() < 0.3
    setup += mk_table(rng, "b", rng.choice([1500, 3000]) if big_b else rng.choice([0, 1, 5, 15, 30]), big_b, edge)
    setup += mk_table(rng, "c", rng.choice([0, 4, 10, 25]), False, edge)
    queries = [gen_query(rng), gen_query(rng), gen_query(rng)]
    queries.append(selfcheck(rng))
    queries.append(selfcheck(rng) if rng.random() < 0.5 else gen_query(rng))
    return {"setup": setup, "queries": queries}

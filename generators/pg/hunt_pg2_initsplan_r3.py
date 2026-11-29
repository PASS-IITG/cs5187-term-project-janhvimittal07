import random
import string
import itertools
import math

META = {
    "name": "hunt_pg2_initsplan_r3",
    "author_model": "claude-sonnet",
    "target": {"settings": ["enable_eager_aggregate"]},
    "hypothesis": "Eager aggregation (setup_eager_aggregation / create_agg_clause_infos / create_grouping_expr_infos) pushes partial aggregation below joins. "
                  "I expect breakage when grouping keys are expressions, numeric keys with differing scale (1.0 vs 1.00), collation-qualified text keys, "
                  "or nullable through outer joins, when joins are non-unique, left/right/full, 3-way, with FILTER aggregates, HAVING, GROUPING SETS, "
                  "window functions or DISTINCT above the aggregate, and when the aggregate argument comes from the nullable side of an outer join.",
    "preconditions": "GROUP BY with plain aggregates (sum/count/avg/min/max) whose arguments reference one side of a join, equality join clauses, "
                     "tables of several thousand rows with ANALYZE so partial aggregation looks cheap; no DISTINCT/ORDER BY aggregates.",
    "description": "Randomised eager-aggregation shapes over inner/outer joins with varied grouping key types and upper-level operators.",
}


def generate(rng):
    nf = rng.choice([3000, 5000, 8000])
    nd = rng.choice([5, 20, 100, 400])
    ne = rng.choice([3, 10, 50])
    mod_k = nd + rng.choice([0, 0, 3])  # some fact keys have no dim match
    unique_d = rng.random() < 0.5
    unique_e = rng.random() < 0.5

    setup = [
        "CREATE TABLE f (id int PRIMARY KEY, k int, k2 int, v int, n numeric, t text)",
        "CREATE TABLE d (k int%s, g int, n numeric, t text, u int)" % (" PRIMARY KEY" if unique_d else " NOT NULL"),
        "CREATE TABLE e (k int%s, w int, n numeric)" % (" PRIMARY KEY" if unique_e else ""),
        "INSERT INTO f SELECT i, CASE WHEN i %% 53 = 0 THEN NULL ELSE i %% %d END, i %% %d, "
        "CASE WHEN i %% 11 = 0 THEN NULL ELSE (i %% 7) - 2 END, "
        "CASE WHEN i %% 13 = 0 THEN NULL WHEN i %% 2 = 0 THEN (i %% 4)::numeric ELSE ((i %% 4) * 1.00)::numeric(10,2) END, "
        "CASE WHEN i %% 17 = 0 THEN NULL ELSE 'T' || (i %% 6) END FROM generate_series(1, %d) i" % (mod_k, ne + 2, nf),
    ]
    if unique_d:
        setup.append("INSERT INTO d SELECT i, CASE WHEN i %% 9 = 0 THEN NULL ELSE i %% 5 END, "
                     "CASE WHEN i %% 3 = 0 THEN 1.0 WHEN i %% 3 = 1 THEN 1.00 ELSE NULL END, "
                     "CASE WHEN i %% 7 = 0 THEN NULL ELSE 'x' || (i %% 4) END, i %% 6 FROM generate_series(0, %d) i" % (nd - 1))
    else:
        setup.append("INSERT INTO d SELECT i %% %d, CASE WHEN i %% 9 = 0 THEN NULL ELSE i %% 5 END, "
                     "CASE WHEN i %% 3 = 0 THEN 1.0 WHEN i %% 3 = 1 THEN 1.00 ELSE NULL END, "
                     "CASE WHEN i %% 7 = 0 THEN NULL ELSE 'x' || (i %% 4) END, i %% 6 FROM generate_series(0, %d) i"
                     % (max(nd // 2, 1), nd * 2))
    if unique_e:
        setup.append("INSERT INTO e SELECT i, i %% 4, (i %% 2) * 1.0 FROM generate_series(0, %d) i" % (ne - 1))
    else:
        setup.append("INSERT INTO e SELECT i %% %d, i %% 4, (i %% 2) * 1.00 FROM generate_series(0, %d) i" % (ne, ne * 3))
    setup += ["INSERT INTO d VALUES (-1, NULL, NULL, NULL, NULL)" if not unique_d else "INSERT INTO d VALUES (%d, NULL, 1.000, 'x0', NULL)" % (nd + 1000)]
    if rng.random() < 0.5:
        setup.append("CREATE INDEX f_k_idx ON f (k)")
    if rng.random() < 0.3:
        setup.append("CREATE STATISTICS f_st (dependencies) ON k, k2 FROM f")
    setup += ["ANALYZE f", "ANALYZE d", "ANALYZE e"]

    fagg = ["sum(f.v)", "count(*)", "count(f.v)", "avg(f.v)", "min(f.n)", "max(f.v)", "sum(f.n)",
            "sum(f.v) FILTER (WHERE f.v > 0)", "count(f.t)", "min(f.t)", "max(f.t COLLATE \"C\")",
            "sum(f.v + 1)", "sum(f.v * f.k2)", "bool_or(f.v > 2)"]
    dgroup = ["d.g", "d.t", "d.n", "d.t COLLATE \"C\"", "d.g + 1", "(d.g IS NULL)", "d.u", "d.g, d.u", "d.n, d.g", "coalesce(d.g, -1)"]
    joins = ["JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"]

    def pick_aggs():
        return rng.sample(fagg, rng.choice([1, 2, 3]))

    def build():
        shape = rng.choice(["two", "two", "three", "fgroup", "lat", "outer_agg_arg", "gsets", "win", "having", "distinct", "sub"])
        jt = rng.choice(joins)
        aggs = ", ".join(pick_aggs())
        gk = rng.choice(dgroup)
        extra = rng.choice(["", "", " AND f.v < d.u", " AND f.k2 <> d.g", " AND d.u IS NOT NULL"])
        where = rng.choice(["", "", " WHERE f.v IS NOT NULL", " WHERE d.g > 1", " WHERE f.id % 3 <> 0", " WHERE d.g IS NULL"])
        base = "f %s d ON f.k = d.k%s" % (jt, extra)
        order = "ORDER BY " + ", ".join(str(i + 1) for i in range(1))
        if shape == "two":
            n_g = gk.count(",") + 1
            ordr = "ORDER BY " + ", ".join(str(i + 1) for i in range(n_g + len(aggs.split("), ")) ))
            ordr = "ORDER BY " + ", ".join(str(i + 1) for i in range(n_g))
            return "SELECT %s, %s FROM %s%s GROUP BY %s %s" % (gk, aggs, base, where, gk, ordr + ", " + ", ".join(str(i + 1 + n_g) for i in range(len(pick_aggs()) and 1)))
        if shape == "three":
            j2 = rng.choice(["JOIN", "LEFT JOIN"])
            return ("SELECT %s, %s FROM f %s d ON f.k = d.k %s e ON f.k2 = e.k%s GROUP BY %s ORDER BY %s"
                    % (gk, aggs, jt, j2, where.replace("d.g", "d.g"), gk, ", ".join(str(i + 1) for i in range(gk.count(",") + 1))))
        if shape == "fgroup":
            return ("SELECT f.k2, e.w, %s FROM f %s e ON f.k2 = e.k GROUP BY f.k2, e.w ORDER BY 1, 2"
                    % (aggs, rng.choice(["JOIN", "LEFT JOIN"])))
        if shape == "lat":
            return ("SELECT d.g, %s FROM d %s LATERAL (SELECT f.v, f.n, f.t, f.k2, f.k, f.id FROM f WHERE f.k = d.k AND f.v >= d.u - 5) f ON true GROUP BY d.g ORDER BY 1"
                    % (aggs, rng.choice(["JOIN", "LEFT JOIN"])))
        if shape == "outer_agg_arg":
            return ("SELECT f.k2, sum(d.u), count(d.g), count(*), max(d.n) FROM f LEFT JOIN d ON f.k = d.k GROUP BY f.k2 ORDER BY 1")
        if shape == "gsets":
            return ("SELECT d.g, d.t, %s FROM %s GROUP BY GROUPING SETS ((d.g), (d.t), ()) ORDER BY 1, 2, 3"
                    % (rng.choice(["sum(f.v)", "count(*)", "sum(f.n)"]), base))
        if shape == "win":
            return ("SELECT g, s, rank() OVER (ORDER BY s, g) FROM (SELECT d.g AS g, %s AS s FROM %s GROUP BY d.g) q ORDER BY 1, 2, 3"
                    % (rng.choice(["sum(f.v)", "count(*)", "sum(f.n)"]), base))
        if shape == "having":
            return ("SELECT d.g, sum(f.v), count(*) FROM %s GROUP BY d.g HAVING count(*) > %d AND sum(f.v) IS NOT NULL ORDER BY 1"
                    % (base, rng.choice([0, 3, 50])))
        if shape == "distinct":
            return ("SELECT DISTINCT s, c FROM (SELECT d.g, %s AS s, count(*) AS c FROM %s GROUP BY d.g) q ORDER BY 1, 2"
                    % (rng.choice(["sum(f.v)", "min(f.v)", "sum(f.n)"]), base))
        # sub
        return ("SELECT x.g, x.s FROM (SELECT d.g AS g, sum(f.v) AS s FROM %s GROUP BY d.g) x LEFT JOIN e ON x.g = e.w ORDER BY 1, 2"
                % base)

    queries = []
    seen = set()
    for _ in range(rng.choice([3, 4, 5])):
        q = build()
        if q not in seen:
            seen.add(q)
            queries.append(q)

    # equivalence check: eager-agg-eligible query vs CTE-materialized form
    jt = rng.choice(["JOIN", "LEFT JOIN"])
    agg = rng.choice(["sum(f.v)", "count(*)", "sum(f.n)", "max(f.v)"])
    q1 = "SELECT d.g, %s AS a FROM f %s d ON f.k = d.k GROUP BY d.g" % (agg, jt)
    q2 = ("WITH ff AS MATERIALIZED (SELECT * FROM f), dd AS MATERIALIZED (SELECT * FROM d) "
          "SELECT dd.g, %s AS a FROM ff AS f %s dd AS d ON f.k = d.k GROUP BY dd.g" % (agg, jt))
    q2 = q2.replace("dd AS d", "dd d").replace("ff AS f", "ff f").replace("dd.g", "d.g")
    queries.append({"sql": "(%s EXCEPT ALL (%s)) UNION ALL ((%s) EXCEPT ALL %s)" % (q1, q2, q2, q1), "expect_empty": True})
    return {"setup": setup, "queries": queries[:6]}

import random

META = {
    "name": "hunt_pg3_plancat_r1",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "get_relation_constraints() (plancat.c) builds 'col IS NOT NULL' entries from the "
        "attnullability of the relation's columns (include_notnull is true for partitioned tables), "
        "folds CHECK constraints, and expands virtual generated columns with expand_generated_columns_in_expr "
        "using the expression of the relation being examined. A partition can override a virtual generated "
        "column's expression, and each leaf checks its NOT NULL / CHECK constraints against its OWN "
        "expression. A query through the top parent uses the TOP parent's expression for every row. "
        "In a multi-level hierarchy, the intermediate partitioned child p1 (inh=true, RELOPT_OTHER_MEMBER_REL, "
        "so it is examined even with constraint_exclusion=partition) inherits the top expression, but its leaf "
        "p1_1 overrides it. relation_excluded_by_constraints(p1) then refutes the translated qual "
        "'top_expr IS NULL' or 'top_expr < 0' using p1's constraint 'top_expr IS NOT NULL' or 'top_expr >= 0', "
        "which does not hold for rows stored in p1_1. The whole sub-tree is pruned and rows are lost. "
        "The same applies to the top partitioned rel itself when constraint_exclusion=on. "
        "The CATALOG not-null path in var_is_nonnullable already guards virtual columns of partitioned tables; "
        "the constraint-exclusion and notnullatts-hash paths do not."
    ),
    "preconditions": (
        "Partitioned table with a virtual generated column marked NOT NULL and/or CHECK(b >= 0). "
        "A partitioned sub-partition inherits the parent expression, and a leaf below it overrides the "
        "expression so that rows valid in the leaf violate the parent expression. Restriction clauses on b "
        "(IS NULL, < 0, NOT (b >= 0), COALESCE, IS DISTINCT FROM) reach baserestrictinfo of the parent "
        "and are translated to the children. The baserestrictinfo list is non-empty, constraint_exclusion "
        "is 'partition' (default) or 'on', and the relation is an RTE_RELATION."
    ),
    "description": "virtual generated column NOT NULL/CHECK with partition-overridden expression vs constraint exclusion",
}


def _pick(rng, xs):
    return xs[rng.randrange(len(xs))]


def generate(rng):
    s = []
    use_nn = rng.random() < 0.7
    use_chk = (not use_nn) or rng.random() < 0.5
    ce_on = rng.random() < 0.4
    if ce_on:
        s.append("SET constraint_exclusion = on")

    # parent expression may yield NULL / negative; leaf override never does for stored rows
    pexpr = _pick(rng, ["nullif(a, 0)", "a", "nullif(a, 0) * 1", "CASE WHEN a > 0 THEN a END"])
    cexpr = _pick(rng, ["coalesce(a, 0) + 1000", "abs(coalesce(a, 7)) + 1", "1000 + coalesce(c, 1)"])
    nn = " NOT NULL" if use_nn else ""
    chk = ", CONSTRAINT top_b_chk CHECK (b >= 0)" if use_chk else ""

    s.append(f"CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS ({pexpr}) VIRTUAL{nn}{chk}) PARTITION BY LIST (k)")
    s.append("CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k)")
    s.append(f"CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS ({cexpr}) VIRTUAL) FOR VALUES IN (1)")
    s.append("CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2)")
    if rng.random() < 0.5:
        s.append(f"CREATE TABLE p2 (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS ({cexpr}) VIRTUAL{nn})")
        s.append("ALTER TABLE top ATTACH PARTITION p2 FOR VALUES IN (3)")
        p2_override = True
    else:
        s.append("CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3)")
        p2_override = False

    # rows in overriding leaves: parent expression gives NULL / negative
    bad_as = [0, -5, -1, None, 0, -999]
    rows = []
    for i in range(rng.randrange(3, 9)):
        a = _pick(rng, bad_as + [1, 4, 10])
        c = _pick(rng, [None, 0, 3, -2])
        rows.append((1, a, c))
    # rows in leaves using parent expression must satisfy it: positive a
    for i in range(rng.randrange(2, 8)):
        rows.append((2, rng.randrange(1, 50), _pick(rng, [None, 1, 5])))
    for i in range(rng.randrange(0, 6)):
        if p2_override:
            rows.append((3, _pick(rng, bad_as + [2, 8]), _pick(rng, [None, 2])))
        else:
            rows.append((3, rng.randrange(1, 50), None))

    def lit(v):
        return "NULL" if v is None else str(v)

    vals = ", ".join(f"({k}, {lit(a)}, {lit(c)})" for (k, a, c) in rows)
    s.append(f"INSERT INTO top (k, a, c) VALUES {vals}")
    # bulk rows (valid under the parent expression) so the plan is not trivial
    s.append("INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g")
    s.append("CREATE TABLE o (k int, w int)")
    s.append("INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g")
    s.append("INSERT INTO o VALUES (NULL, -1), (1, NULL)")
    s.append("CREATE TABLE e (k int NOT NULL, z int)")
    s.append("ANALYZE top")
    s.append("ANALYZE o")
    s.append("ANALYZE e")

    preds = [
        "t.b IS NULL",
        "t.b < 0",
        "NOT (t.b >= 0)",
        "t.b IS NULL OR t.b < 0",
        "coalesce(t.b, -1) < 0",
        "t.b IS NOT DISTINCT FROM NULL",
        "(t.b < 0) IS NOT FALSE",
        f"t.b <= {_pick(rng, ['-1', '0', EDGES['INTEGER'][0] if EDGES['INTEGER'] else '-2147483648'])}" if False else "t.b <= -1",
        "t.b IS NULL AND t.k IN (1, 2)",
        "CASE WHEN t.b IS NULL THEN true ELSE t.b < 0 END",
    ]
    rng.shuffle(preds)
    p1, p2, p3 = preds[0], preds[1], preds[2]

    q = []
    q.append(f"SELECT t.k, t.a, t.c, t.b FROM top t WHERE {p1} ORDER BY 1, 2, 3, 4")
    q.append(f"SELECT t.k, count(*), count(t.b), count(t.a) FROM top t WHERE {p2} GROUP BY t.k ORDER BY 1")
    q.append(f"SELECT o.k, o.w, t.a, t.b FROM o LEFT JOIN top t ON o.k = t.k AND t.a <= 10 WHERE {p3} OR o.w IS NULL ORDER BY 1, 2, 3, 4")

    fp = _pick(rng, preds[:4])
    qa = f"SELECT t.k, t.a, t.c, t.b FROM top t WHERE {fp}"
    qb = f"WITH m AS MATERIALIZED (SELECT k, a, c, b FROM top) SELECT t.k, t.a, t.c, t.b FROM m t WHERE {fp}"
    q.append({"sql": f"(({qa}) EXCEPT ALL ({qb})) UNION ALL (({qb}) EXCEPT ALL ({qa}))", "expect_empty": True})

    sub = _pick(rng, ["p1", "top"])
    qc = f"SELECT t.k, t.a, t.b FROM {sub} t WHERE {preds[3]}"
    qd = f"WITH m AS MATERIALIZED (SELECT k, a, b FROM {sub}) SELECT t.k, t.a, t.b FROM m t WHERE {preds[3]}"
    q.append({"sql": f"(({qc}) EXCEPT ALL ({qd})) UNION ALL (({qd}) EXCEPT ALL ({qc}))", "expect_empty": True})

    if rng.random() < 0.5:
        q.append("SELECT o.k, o.w FROM o WHERE o.w NOT IN (SELECT t.b FROM top t WHERE t.k = 1) ORDER BY 1, 2")
    else:
        q.append("SELECT t.k, t.a, coalesce(t.b, -7) AS cb FROM top t WHERE t.k <> 2 AND (t.b IS NULL OR t.a < 0) ORDER BY 1, 2, 3")

    return {"setup": s, "queries": q}

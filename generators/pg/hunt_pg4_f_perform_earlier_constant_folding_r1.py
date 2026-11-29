import random

META = {
    "name": "hunt_pg4_f_perform_earlier_constant_folding_r1",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "convert_EXISTS_to_ANY (subselect.c) runs eval_const_expressions on the raw, unexpanded EXISTS "
        "subselect with a dummy subroot (glob + parse). The NullTest/COALESCE/IS DISTINCT FROM/BooleanTest "
        "folding then calls var_is_nonnullable(NOTNULL_SOURCE_HASHTABLE), which accepts a partitioned table "
        "RTE even with inh=true and trusts the hash entry (already filled when the first EXISTS plan was made). "
        "Unlike convert_EXISTS_sublink_to_join, convert_EXISTS_to_ANY never calls preprocess_relation_rtes, so "
        "virtual generated columns are still plain Vars there. A NOT NULL virtual generated column of a "
        "partitioned table does not prove non-nullness (a partition may use a different generation expression; "
        "the query uses the parent's expression, e.g. nullif(a,0) -> NULL), exactly the case already fixed for "
        "the CATALOG source in query_outputs_are_not_nullable. Hence 'v.c IS NULL' is folded to false (and "
        "IS NOT NULL to true, COALESCE(v.c,x) to v.c, v.c IS DISTINCT FROM k to v.c <> k, cb IS NOT TRUE to "
        "NOT cb) only in the hashed exists_to_any alternative: the hashed and the per-row SubPlan disagree."
    ),
    "preconditions": (
        "EXISTS sublink that is not pulled up to a semi join (under OR / in the target list) with a "
        "hashable correlation v.a = t.x and no other outer references, non-volatile WHERE, subselect over a "
        "partitioned table with a NOT NULL virtual generated column overridden in one partition; "
        "big outer table so the hashed alternative is chosen by setrefs; inner-only NullTest/BooleanTest/"
        "COALESCE/DISTINCT predicate directly on the virtual-column Var."
    ),
    "description": "EXISTS->ANY hashing folds IS [NOT] NULL on unexpanded NOT NULL virtual columns of partitioned tables",
}

# (folded form on the virtual column Var, equivalent form spelled with the parent's generation expression)
VPREDS = [
    ("v.c IS NULL", "nullif(v.a, 0) IS NULL"),
    ("v.c IS NOT NULL", "nullif(v.a, 0) IS NOT NULL"),
    ("NOT (v.c IS NOT NULL)", "NOT (nullif(v.a, 0) IS NOT NULL)"),
    ("coalesce(v.c, -99) = -99", "coalesce(nullif(v.a, 0), -99) = -99"),
    ("coalesce(v.c, -99) < 1", "coalesce(nullif(v.a, 0), -99) < 1"),
    ("v.c IS DISTINCT FROM 5", "nullif(v.a, 0) IS DISTINCT FROM 5"),
    ("v.c IS NOT DISTINCT FROM 5", "nullif(v.a, 0) IS NOT DISTINCT FROM 5"),
    ("v.cb IS NOT TRUE", "(nullif(v.a, 0) > 3) IS NOT TRUE"),
    ("v.cb IS UNKNOWN", "(nullif(v.a, 0) > 3) IS UNKNOWN"),
    ("v.cb IS NOT FALSE", "(nullif(v.a, 0) > 3) IS NOT FALSE"),
    ("v.cb IS FALSE", "(nullif(v.a, 0) > 3) IS FALSE"),
    ("greatest(v.c, v.d) IS NULL", "greatest(nullif(v.a, 0), v.d) IS NULL"),
    ("CASE WHEN v.d > 100 THEN v.c ELSE v.a END IS NULL",
     "CASE WHEN v.d > 100 THEN nullif(v.a, 0) ELSE v.a END IS NULL"),
    ("(v.c IS NULL OR v.d IS NULL)", "(nullif(v.a, 0) IS NULL OR v.d IS NULL)"),
]


def _vgp_setup(rng, nv):
    stmts = []
    layout = rng.choice(["list", "list2", "range"])
    stmts.append(
        "CREATE TABLE vgp (a int NOT NULL, "
        "c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, "
        "cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, "
        "d int) PARTITION BY " + ("RANGE (a)" if layout == "range" else "LIST (a)"))
    override = "(c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL)"
    if layout == "list":
        stmts.append(f"CREATE TABLE vgp0 PARTITION OF vgp {override} FOR VALUES IN (0)")
        stmts.append("CREATE TABLE vgpd PARTITION OF vgp DEFAULT")
    elif layout == "list2":
        stmts.append(f"CREATE TABLE vgp0 PARTITION OF vgp {override} FOR VALUES IN (0, -1)")
        stmts.append("CREATE TABLE vgpn PARTITION OF vgp FOR VALUES IN (-3, -2, 1, 2, 3)")
        stmts.append("CREATE TABLE vgpd PARTITION OF vgp DEFAULT")
    else:
        stmts.append(f"CREATE TABLE vgp0 PARTITION OF vgp {override} FOR VALUES FROM (-1) TO (1)")
        stmts.append("CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1)")
        stmts.append("CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE)")
    span = rng.choice([8, 16, 24])
    stmts.append(
        "INSERT INTO vgp (a, d) SELECT (g % " + str(span) + ") - 3, "
        "CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, " + str(nv) + ") g")
    # duplicates of the NULL-producing key and type-limit-ish keys
    stmts.append("INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1)")
    stmts.append("ANALYZE vgp")
    return stmts


def generate(rng):
    nt = rng.choice([1500, 3000, 5000])
    nv = rng.choice([40, 200, 1000])
    span = rng.choice([10, 14, 20])
    setup = []
    setup.append("CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text)")
    setup.append(
        "INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % " + str(span) + ") - 4 END, "
        "g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, " + str(nt) + ") g")
    setup.append("INSERT INTO t VALUES (" + str(nt + 1) + ", 0, 0, NULL), (" + str(nt + 2) + ", "
                 + EDGES["INTEGER"][0] + ", 1, 'x'), (" + str(nt + 3) + ", 2147483646, 2, '')")
    setup.append("ANALYZE t")
    setup += _vgp_setup(rng, nv)

    # inheritance parent whose NOT NULL is NO INHERIT; child holds NULLs
    setup.append("CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT)")
    setup.append("CREATE TABLE ic (e int) INHERITS (ip)")
    setup.append("INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g")
    setup.append("INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g "
                 "FROM generate_series(1, 300) g")
    setup.append("ANALYZE ip")
    setup.append("ANALYZE ic")

    fp, ep = rng.choice(VPREDS)
    corr = rng.choice(["v.a = t.x", "t.x = v.a"])
    extra = rng.choice(["", " AND v.d IS DISTINCT FROM -1", " AND v.a < 2147483647"])
    kk = rng.randint(0, 3)

    def ex(pred):
        return f"EXISTS (SELECT 1 FROM vgp v WHERE {corr} AND {pred}{extra})"

    neg = rng.random() < 0.3
    nx = "NOT " if neg else ""
    q_where = f"SELECT t.id, t.x FROM t WHERE t.k < {kk} OR {nx}{ex(fp)}"
    q_where_eq = f"SELECT t.id, t.x FROM t WHERE t.k < {kk} OR {nx}{ex(ep)}"
    q_tl = f"SELECT t.id, t.x, {ex(fp)} AS e FROM t WHERE t.x IS NOT NULL OR t.k = {kk}"
    q_tl_eq = f"SELECT t.id, t.x, {ex(ep)} AS e FROM t WHERE t.x IS NOT NULL OR t.k = {kk}"

    def diff(a, b):
        return f"({a} EXCEPT ALL {b}) UNION ALL ({b} EXCEPT ALL {a})"

    queries = [
        q_where,
        q_tl,
        {"sql": diff(q_tl, q_tl_eq), "expect_empty": True},
        {"sql": diff(q_where, q_where_eq), "expect_empty": True},
    ]

    # second shape: aggregate FILTER over EXISTS, CASE around EXISTS, or inheritance parent with NO INHERIT
    fp2, ep2 = rng.choice(VPREDS)
    shape = rng.choice(["agg", "case", "inh"])
    if shape == "agg":
        a1 = f"SELECT t.k, count(*) FILTER (WHERE {ex(fp2)}) AS n FROM t GROUP BY t.k"
        a2 = f"SELECT t.k, count(*) FILTER (WHERE {ex(ep2)}) AS n FROM t GROUP BY t.k"
        queries.append({"sql": diff(a1, a2), "expect_empty": True})
    elif shape == "case":
        a1 = f"SELECT t.id, CASE WHEN {ex(fp2)} THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t"
        a2 = f"SELECT t.id, CASE WHEN {ex(ep2)} THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t"
        queries.append({"sql": diff(a1, a2), "expect_empty": True})
    else:
        ipred = rng.choice(["p.a IS NULL", "p.a IS NOT NULL", "coalesce(p.a, -5) = -5",
                            "p.a IS DISTINCT FROM 4"])
        only = rng.choice(["", "ONLY "])
        a1 = (f"SELECT t.id FROM t WHERE t.k < {kk} OR EXISTS "
              f"(SELECT 1 FROM {only}ip p WHERE p.b = t.x AND {ipred})")
        a2 = (f"SELECT t.id FROM t WHERE t.k < {kk} OR EXISTS "
              f"(SELECT 1 FROM {only}ip p WHERE p.b = t.x AND ({ipred.replace('p.a', '(p.a + 0)')}))")
        queries.append({"sql": diff(a1, a2), "expect_empty": True})
    return {"setup": setup, "queries": queries}

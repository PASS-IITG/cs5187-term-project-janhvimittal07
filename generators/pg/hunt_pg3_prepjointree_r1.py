import random
import itertools


META = {
    "name": "hunt_pg3_prepjointree_r1",
    "author_model": "claude-sonnet",
    "target": {},
    "hypothesis": "reduce_outer_joins_pass2 turns LEFT JOIN into ANTI when a forced-null var (WHERE x IS NULL) is NOT NULL by constraint (has_notnull_forced_var, new in 19) or strict in the ON clause, then strip_redundant_nullability_quals drops every top-level IS NULL qual whose Var has the antijoin in varnullingrels. I expect breakage where the NOT NULL knowledge is wrong or the strip is too broad: columns nullable through a lower outer join, inheritance parents / partitioned tables / ONLY, virtual generated NOT NULL columns, NOT VALID or NO INHERIT not-null constraints, boolean IS UNKNOWN, system columns, IS NULL quals in upper ON clauses, FULL/RIGHT joins flipped to LEFT then ANTI, and pulled-up subqueries with PHVs.",
    "preconditions": "LEFT/RIGHT/FULL joins with a WHERE (or upper ON) IS NULL on an RHS var that is NOT NULL by table constraint or strict-join-key; multiple nesting shapes; expect_empty queries compare against a form (z::text IS NULL) that the reduction cannot recognise.",
    "description": "anti-join reduction and redundant IS NULL stripping in reduce_outer_joins",
}


def generate(rng):
    na = rng.choice([0, 5, 30, 200])
    nb = rng.choice([0, 6, 40, 3000])
    nc = rng.choice([0, 8, 50])

    def nv(p=0.2, lo=-2, hi=8):
        return "NULL" if rng.random() < p else str(rng.randint(lo, hi))

    setup = [
        "CREATE TABLE a (k int, x int, s text)",
        "CREATE TABLE b (k int, y int, z int NOT NULL, f boolean NOT NULL DEFAULT true, w int)",
        "CREATE TABLE c (k int, u int NOT NULL, v int)",
        "CREATE TABLE pp (k int, z int NOT NULL, w int) PARTITION BY RANGE (k)",
        "CREATE TABLE pp1 PARTITION OF pp FOR VALUES FROM (-1000) TO (3)",
        "CREATE TABLE pp2 PARTITION OF pp FOR VALUES FROM (3) TO (1000)",
        "CREATE TABLE ip (k int, z int NOT NULL, w int)",
        "CREATE TABLE ic () INHERITS (ip)",
        "CREATE TABLE vg (k int, z int NOT NULL, g int GENERATED ALWAYS AS (z + 1) VIRTUAL NOT NULL)",
        "CREATE TABLE nv (k int, z int, w int)",
    ]
    if na:
        setup.append("INSERT INTO a SELECT i % 9, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 5 END, 's' || (i % 4) FROM generate_series(1, " + str(na) + ") i")
    setup.append("INSERT INTO a VALUES (NULL, NULL, NULL), (1, 1, 'q'), (2147483647, 2147483647, 'big')")
    if nb:
        setup.append("INSERT INTO b SELECT i % 11, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 6 END, i % 4, (i % 3 = 0), CASE WHEN i % 6 = 0 THEN NULL ELSE i % 3 END FROM generate_series(1, " + str(nb) + ") i")
    setup.append("INSERT INTO b VALUES (1, 1, 0, true, 0), (NULL, NULL, 5, false, NULL)")
    if nc:
        setup.append("INSERT INTO c SELECT i % 7, i % 3, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 2 END FROM generate_series(1, " + str(nc) + ") i")
    setup.append("INSERT INTO c VALUES (NULL, 0, NULL)")
    setup.append("INSERT INTO pp SELECT i % 8, i % 3, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 5 END FROM generate_series(1, 40) i")
    setup.append("INSERT INTO ip SELECT i % 8, i % 3, i % 4 FROM generate_series(1, 20) i")
    setup.append("INSERT INTO ic SELECT i % 8, i % 3, NULL FROM generate_series(1, 20) i")
    setup.append("INSERT INTO vg SELECT i % 8, i % 4 FROM generate_series(1, 20) i")
    setup.append("INSERT INTO nv VALUES (1, NULL, 1), (2, 2, NULL), (NULL, 3, 3), (3, NULL, NULL)")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX b_k ON b (k)")
    if rng.random() < 0.4:
        setup.append("CREATE UNIQUE INDEX c_uk ON c (k, u) ")
    for t in ["a", "b", "c", "pp", "ip", "ic", "vg", "nv"]:
        setup.append("ANALYZE " + t)

    # RHS descriptors: (from-item-factory, nn-col, other-col, key-col, alias)
    rhs = [
        ("b", "z", "w", "k", "b"),
        ("pp", "z", "w", "k", "b"),
        ("ip", "z", "w", "k", "b"),
        ("ONLY ip", "z", "w", "k", "b"),
        ("vg", "z", "g", "k", "b"),
        ("(SELECT * FROM b WHERE w IS NOT NULL OR k > 2)", "z", "w", "k", "b"),
        ("(SELECT k, z, w + 0 AS w FROM b)", "z", "w", "k", "b"),
        ("nv", "z", "w", "k", "b"),
        ("b", "f", "w", "k", "b"),
    ]

    def one_case():
        t, nn, oth, key, al = rng.choice(rhs)
        jt = rng.choice(["LEFT JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"])
        extra = rng.choice(["", f" AND {al}.{oth} > 0", f" AND {al}.{oth} IS NULL", f" AND a.x IS NOT DISTINCT FROM {al}.{oth}"])
        on = f"a.k = {al}.{key}" + extra
        if jt == "RIGHT JOIN":
            frm = f"{t} {al} RIGHT JOIN a ON {on}"
        else:
            frm = f"a {jt} {t} {al} ON {on}"
        if jt == "FULL JOIN":
            pass
        nullq = rng.choice([
            f"{al}.{nn} IS NULL",
            f"{al}.{key} IS NULL",
            f"{al}.{nn} IS NULL AND {al}.{key} IS NULL",
            f"{al}.{nn} IS NULL AND {al}.{oth} IS NULL",
            f"{al}.{nn} IS NULL AND a.x > 1",
            f"({al}.{nn} IS NULL OR a.x = 2)",
            f"{al}.{nn} IS NULL AND {al}.{oth} IS NOT NULL",
        ])
        if nn == "f":
            nullq = f"{al}.f IS UNKNOWN" if rng.random() < 0.5 else nullq
        return frm, nullq, al, nn

    def blocked(q, al, nn):
        return q.replace(f"{al}.{nn} IS NULL", f"{al}.{nn}::text IS NULL").replace(f"{al}.{nn} IS UNKNOWN", f"{al}.{nn}::text IS NULL")

    qs = []
    frm, nq, al, nn = one_case()
    sel = f"a.k, a.x, {al}.k AS bk, {al}.{nn} AS bz"
    q1 = f"SELECT {sel} FROM {frm} WHERE {nq}"
    qs.append(q1)
    # nested shapes
    shape = rng.choice(["nest_l", "nest_r", "chain", "upon", "sub", "inner_mix", "full"])
    if shape == "nest_l":
        q2 = f"SELECT a.k, b.k AS bk, c.u FROM a LEFT JOIN (b LEFT JOIN c ON b.k = c.k) ON a.k = b.k WHERE c.u IS NULL"
    elif shape == "nest_r":
        q2 = f"SELECT a.k, b.k AS bk, c.u FROM a LEFT JOIN (b JOIN c ON b.k = c.k) ON a.k = b.k WHERE c.u IS NULL AND b.z IS NULL"
    elif shape == "chain":
        q2 = f"SELECT a.k, b.z, c.u FROM a LEFT JOIN b ON a.k = b.k LEFT JOIN c ON c.k = a.k AND b.z IS NULL WHERE b.z IS NULL"
    elif shape == "upon":
        q2 = f"SELECT a.k, b.k AS bk, c.u FROM (a LEFT JOIN b ON a.k = b.k) LEFT JOIN c ON c.k = a.k AND (b.w IS NULL OR b.z IS NULL) WHERE b.z IS NULL AND c.v IS NULL"
    elif shape == "sub":
        q2 = f"SELECT a.k, q.zz, q.ww FROM a LEFT JOIN (SELECT k, z AS zz, COALESCE(w, 0) AS ww, 1 AS one FROM b) q ON a.k = q.k WHERE q.zz IS NULL AND q.ww IS NULL"
    elif shape == "inner_mix":
        q2 = f"SELECT a.k, b.z, c.u FROM a LEFT JOIN b ON a.k = b.k JOIN c ON c.k = a.k WHERE b.z IS NULL AND c.u IS NOT NULL"
    else:
        q2 = f"SELECT a.k, b.k AS bk, b.z, c.u FROM a FULL JOIN b ON a.k = b.k LEFT JOIN c ON c.k = b.k WHERE b.z IS NULL OR c.u IS NULL"
    qs.append(q2)
    qs.append(rng.choice([
        f"SELECT count(*), count(b.k) FROM a LEFT JOIN b ON a.k = b.k WHERE b.z IS NULL",
        f"SELECT a.s, count(*) FROM a LEFT JOIN b ON a.k = b.k AND b.w > 1 WHERE b.z IS NULL GROUP BY a.s",
        f"SELECT a.k FROM a LEFT JOIN b ON a.k = b.k WHERE b.tableoid IS NULL",
        f"SELECT a.k, b.z FROM a LEFT JOIN b ON a.k = b.y WHERE b.z IS NULL AND b.y IS NULL",
    ]))
    # expect_empty comparisons
    frm2, nq2, al2, nn2 = one_case()
    sel2 = f"a.k, a.x, {al2}.k AS bk, {al2}.{nn2} AS bz"
    Q = f"SELECT {sel2} FROM {frm2} WHERE {nq2}"
    Qb = f"SELECT {sel2} FROM {frm2} WHERE {blocked(nq2, al2, nn2)}"
    qs.append({"sql": f"(({Q}) EXCEPT ALL ({Qb})) UNION ALL (({Qb}) EXCEPT ALL ({Q}))", "expect_empty": True})
    Q3 = q2
    Q3b = (q2.replace("c.u IS NULL", "c.u::text IS NULL")
              .replace("b.z IS NULL", "b.z::text IS NULL")
              .replace("q.zz IS NULL", "q.zz::text IS NULL"))
    if Q3b != Q3:
        qs.append({"sql": f"(({Q3}) EXCEPT ALL ({Q3b})) UNION ALL (({Q3b}) EXCEPT ALL ({Q3}))", "expect_empty": True})
    return {"setup": setup, "queries": qs[:6]}

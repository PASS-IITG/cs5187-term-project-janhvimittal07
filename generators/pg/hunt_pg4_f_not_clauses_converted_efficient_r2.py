import random

META = {
    "name": "hunt_pg4_f_not_clauses_converted_efficient_r2",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "convert_ANY_sublink_to_join(under_not=true) turns NOT IN / NOT (x op ANY(...)) into an ANTI join once "
        "sublink_testexpr_is_not_nullable() and query_outputs_are_not_nullable() prove both sides non-null. The proofs "
        "run on raw parse trees and use expr_is_nonnullable (COALESCE/GREATEST/LEAST/CASE/RelabelType), NOT NULL catalog "
        "or hashtable info (NOT VALID, inheritance children, ONLY, partitions), varnullingrels of join-alias Vars expanded with "
        "root=NULL (USING / RIGHT / FULL joins), and find_nonnullable_vars on 'safe quals' found by find_subquery_safe_quals "
        "(WHERE vs ON quals of LEFT/RIGHT joins, function/VALUES RTEs, derived tables, window subqueries). Any false positive "
        "(a subquery output or outer expression that is NULL at runtime, e.g. through a nullable join side, a NOT VALID "
        "constraint, an inheritance child, a GROUP/DISTINCT/LIMIT/LATERAL subselect, or a cross-type operator like "
        "int4=int8, float4=float8, date=timestamptz, varchar relabels) makes the anti join keep rows NOT IN must drop. "
        "Newly created anti joins with OR / RowCompare / non-equality quals, correlated (LATERAL) RHS, and anti joins placed "
        "inside LEFT JOIN ON clauses or under pulled-up subqueries can also stress reduce_outer_joins (LEFT->ANTI with "
        "has_notnull_forced_var), right-anti/parallel hash joins and partitioned scans."
    ),
    "preconditions": (
        "NOT directly over an ANY sublink in WHERE/ON (top-level AND); test expr is OpExpr / AND / OR / RowCompareExpr with "
        "btree/hash operators; outer exprs are NOT NULL Vars without nullingrels or COALESCE/GREATEST/CASE over them; inner "
        "operands are bare (relabeled) Params; subselect has no set ops / grouping sets and every output is provably "
        "non-null (NOT NULL column, non-null expression, or strict WHERE qual on a non-outer-joined rel); testexpr references "
        "available outer rels and has no volatile functions."
    ),
    "description": "NOT IN -> anti join: varied nullability proofs, cross-type ops, row compares, outer-join contexts, self-checked against set-op-blocked twins",
}

COLS = ("id int NOT NULL, x int NOT NULL, y bigint NOT NULL, n int, m bigint, "
        "f float8 NOT NULL, r real NOT NULL, d numeric NOT NULL, t text NOT NULL, "
        "v varchar(12) NOT NULL, dt date NOT NULL, ts timestamptz NOT NULL")
CNAMES = "id, x, y, n, m, f, r, d, t, v, dt, ts"

FAM = {
    "int": {
        "nn": ["@.x", "@.y", "@.id", "COALESCE(@.n, @.x)", "COALESCE(@.m, 0)", "GREATEST(@.n, @.x)",
               "CASE WHEN @.n > 3 THEN @.x ELSE @.id END", "COALESCE(@.n, @.m, @.y)", "LEAST(@.x, @.n)"],
        "nul": ["@.n", "@.m", "CASE WHEN @.x > 2 THEN @.x END", "NULLIF(@.x, 1)"],
        "lnn": ["COALESCE(l.x, o.x)", "COALESCE(l.n, o.y)", "GREATEST(l.x, o.id)"],
        "lnul": ["l.x", "COALESCE(l.n, o.n)", "l.id"],
    },
    "float": {
        "nn": ["@.f", "@.r", "COALESCE(@.f, 0)", "GREATEST(@.r, @.f)"],
        "nul": ["NULLIF(@.f, 0)", "CASE WHEN @.n > 2 THEN @.r END"],
        "lnn": ["COALESCE(l.f, o.f)"], "lnul": ["l.r"],
    },
    "num": {
        "nn": ["@.d", "COALESCE(@.d, 0)", "LEAST(@.d, 100.5)", "CASE WHEN @.x > 3 THEN @.d ELSE 0.0 END"],
        "nul": ["NULLIF(@.d, 0)"],
        "lnn": ["COALESCE(l.d, o.d)"], "lnul": ["l.d"],
    },
    "text": {
        "nn": ["@.t", "@.v", "COALESCE(@.t, '')", "CASE WHEN @.x > 5 THEN @.t ELSE @.v END"],
        "nul": ["NULLIF(@.t, 'k1')", "CASE WHEN @.n > 1 THEN @.v END"],
        "lnn": ["COALESCE(l.v, o.t)"], "lnul": ["l.t"],
    },
    "date": {
        "nn": ["@.dt", "@.ts", "COALESCE(@.dt, date '2000-01-01')", "GREATEST(@.dt, date '1999-12-31')"],
        "nul": ["NULLIF(@.dt, date '2000-01-02')"],
        "lnn": ["COALESCE(l.dt, o.dt)"], "lnul": ["l.ts"],
    },
}
FAM_W = ["int"] * 5 + ["float", "num", "text", "text", "date"]
PAIRS = [("int", "int"), ("int", "int"), ("text", "int"), ("date", "float"), ("int", "num")]
INNER_SRCS = ["tb", "tb", "tb", "tc", "tp", "ti", "ONLY ti", "vb", "ta"]
OUTER_SRCS = ["ta", "ta", "ta", "tb", "tp", "ti", "ONLY ti"]


def _edges(key, extra):
    src = EDGES.get(key, ())
    out = [str(v) for v in src if "null" not in str(v).lower()]
    return out + list(extra)


def _E():
    return {
        "int": _edges("INTEGER", ["0", "1", "-1", "3"]),
        "big": _edges("BIGINT", ["0", "3", "2147483648"]),
        "flt": _edges("DOUBLE PRECISION", ["'-0'", "'NaN'", "0.25"]),
        "real": _edges("REAL", ["'-0'", "'NaN'", "0.25"]),
        "num": _edges("NUMERIC", ["'NaN'", "1.00", "0.5", "1"]),
        "text": _edges("TEXT", ["'k1'", "''", "'k10'"]),
        "date": _edges("DATE", ["'2000-01-02'"]),
        "ts": _edges("TIMESTAMPTZ", ["'2000-01-01 00:00:00+00'"]),
    }


def bulk(T, N, K, K2, shift, pn, pm, mul):
    return (f"INSERT INTO {T} ({CNAMES}) SELECT g, (g * {mul}) % {K} - {shift}, ((g * 3) % {K2})::bigint, "
            f"CASE WHEN g % {pn} = 0 THEN NULL ELSE g % {K} END, "
            f"CASE WHEN g % {pm} = 0 THEN NULL ELSE ((g * 7) % {K2})::bigint END, "
            f"((g % {K}) / 4.0)::float8, ((g % {K}) / 4.0)::real, round((g % {K}) / 4.0, g % 3), "
            f"'k' || (g % {K}), ('k' || (g % {K}))::varchar(12), date '2000-01-01' + (g % {K}), "
            f"timestamptz '2000-01-01 00:00:00+00' + (g % {K}) * interval '1 day' "
            f"FROM generate_series(1, {N}) g")


def edge_rows(rng, T, ids, E):
    rows = []
    for rid in ids:
        n = "NULL" if rng.random() < 0.5 else f"CAST({rng.choice(E['int'])} AS integer)"
        m = "NULL" if rng.random() < 0.5 else f"CAST({rng.choice(E['big'])} AS bigint)"
        rows.append(
            f"({rid}, CAST({rng.choice(E['int'])} AS integer), CAST({rng.choice(E['big'])} AS bigint), {n}, {m}, "
            f"CAST({rng.choice(E['flt'])} AS float8), CAST({rng.choice(E['real'])} AS real), "
            f"CAST({rng.choice(E['num'])} AS numeric), CAST({rng.choice(E['text'])} AS text), "
            f"CAST(CAST({rng.choice(E['text'])} AS text) AS varchar(12)), CAST({rng.choice(E['date'])} AS date), "
            f"CAST({rng.choice(E['ts'])} AS timestamptz))")
    return f"INSERT INTO {T} ({CNAMES}) VALUES " + ", ".join(rows)


def sub(tmpl, alias):
    return tmpl.replace("@", alias)


def pick_t(rng, fam, p_nn):
    if rng.random() < p_nn:
        return rng.choice(FAM[fam]["nn"])
    return rng.choice(FAM[fam]["nul"])


def pick_outer(rng, fam, has_l):
    r = rng.random()
    if has_l and r < 0.25:
        return rng.choice(FAM[fam]["lnn"])
    if has_l and r < 0.35:
        return rng.choice(FAM[fam]["lnul"])
    return sub(pick_t(rng, fam, 0.82), "o")


def inner_sel(rng, fam_list, single_int):
    colts = [pick_t(rng, f, 0.85) for f in fam_list]
    src = rng.choice(INNER_SRCS)
    tl = ", ".join(sub(c, "b") for c in colts)
    tlc = ", ".join(sub(c, "c") for c in colts)
    k = rng.choice([0, 2, 5, 10, 50])
    sh = rng.randrange(22)
    if sh == 0:
        return f"SELECT {tl} FROM {src} b"
    if sh == 1:
        return f"SELECT {tl} FROM {src} b WHERE b.n > {k}"
    if sh == 2:
        if single_int:
            nv = rng.choice(["n", "m"])
            cond = rng.choice([f"b.{nv} IS NOT NULL", f"(b.{nv} < {k} OR b.{nv} > {k + 3})",
                               f"b.{nv} = ANY (ARRAY[1, 2, 3, {k}])", f"NOT (b.{nv} IS NULL)",
                               f"b.{nv} IS DISTINCT FROM NULL", f"COALESCE(b.{nv}, 0) > 1"])
            return f"SELECT b.{nv} FROM {src} b WHERE {cond}"
        return f"SELECT {tl} FROM {src} b WHERE b.y >= {k}"
    if sh == 3:
        return f"SELECT DISTINCT {tl} FROM {src} b WHERE b.x % 3 = {rng.choice([0, 1, -1])}"
    if sh == 4:
        return f"SELECT {tl} FROM {src} b GROUP BY {tl} HAVING count(*) >= {rng.choice([1, 2, 3])}"
    if sh == 5:
        return f"SELECT {tl} FROM {src} b ORDER BY b.id LIMIT {rng.choice([1, 10, 100, 1000])}"
    if sh == 6:
        cond = rng.choice([f"c.x > {k}", f"{sub(colts[0], 'c')} IS NOT NULL", "c.id IS NOT NULL"])
        return f"SELECT {tlc} FROM {src} b LEFT JOIN tc c ON c.id = b.id WHERE {cond}"
    if sh == 7:
        return f"SELECT {tlc} FROM {src} b LEFT JOIN tc c ON c.id = b.id"
    if sh == 8:
        corr = rng.choice(["b.n = o.x", "b.id = o.id + 1", "b.x <= o.x", "b.y = o.y"])
        return f"SELECT {tl} FROM {src} b WHERE {corr}"
    if sh == 9:
        return f"SELECT {tl} FROM {src} b WHERE b.id IN (SELECT c.id FROM tc c WHERE c.n IS NOT NULL)"
    if sh == 10:
        return f"SELECT {tl} FROM {src} b WHERE b.x NOT IN (SELECT c.x FROM tc c WHERE c.y > {k})"
    if sh == 11:
        tl_as = ", ".join(f"{sub(c, 'b')} AS k{i}" for i, c in enumerate(colts))
        tlw = ", ".join(f"w.k{i}" for i in range(len(colts)))
        nn = " AND ".join(f"w.k{i} IS NOT NULL" for i in range(len(colts)))
        if rng.random() < 0.3:
            nn = "true"
        return (f"SELECT {tlw} FROM (SELECT {tl_as}, count(*) OVER (PARTITION BY b.x) AS cnt_ "
                f"FROM {src} b) w WHERE w.cnt_ > 1 AND {nn}")
    if sh == 12:
        return f"SELECT {tl} FROM {src} b JOIN tc c USING (x)"
    if sh == 13:
        return f"SELECT {tl} FROM tc c RIGHT JOIN {src} b ON c.x = b.x WHERE c.id IS NULL"
    if sh == 14:
        return f"SELECT {tl} FROM {src} b LEFT JOIN tc c ON c.x = b.x WHERE c.id IS NULL"
    if sh == 15:
        if single_int:
            lo = rng.choice([-5, 0, 1])
            hi = rng.choice([3, 20, 300])
            w = rng.choice(["", " WHERE g IS NOT NULL", " WHERE g % 2 = 0"])
            return f"SELECT g FROM generate_series({lo}, {hi}) g{w}"
        return f"SELECT {tl} FROM {src} b WHERE b.id > {k}"
    if sh == 16:
        return f"SELECT {tl} FROM {src} b WHERE {rng.choice(['false', 'b.x < -2147483647', 'b.id IS NULL'])}"
    if sh == 17:
        return f"SELECT {tl} FROM {src} b WHERE b.x > {k} UNION ALL SELECT {tl} FROM tc b"
    if sh == 18:
        if single_int:
            w = rng.choice([" WHERE vv.v <> 2", "", " WHERE vv.v > 0"])
            return f"SELECT vv.v FROM (VALUES (1), (3), ({k}), (NULL::int)) vv(v){w}"
        return f"SELECT {tl} FROM {src} b WHERE b.n IS NULL"
    if sh == 19:
        return (f"SELECT {tl} FROM {src} b, LATERAL (SELECT c.id FROM tc c WHERE c.x = b.x "
                f"ORDER BY c.id LIMIT 1) l2")
    if sh == 20:
        return f"SELECT {tl} FROM (SELECT * FROM {src} b WHERE b.y > {k}) b"
    return f"SELECT {tl} FROM {src} b JOIN tc c ON c.id = b.id WHERE c.n IS NOT NULL"


def block(inner):
    return f"SELECT * FROM ({inner}) z0 UNION ALL SELECT * FROM ({inner}) z1 WHERE false"


def mk_pred(rng, has_l):
    if rng.random() < 0.72:
        fam = rng.choice(FAM_W)
        outer = pick_outer(rng, fam, has_l)
        inner = inner_sel(rng, [fam], fam == "int")
        op = rng.choice(["NOT IN"] * 6 + ["<>", "<", ">=", "="])
        if op == "NOT IN":
            return f"({outer} NOT IN ({inner}))", f"({outer} NOT IN ({block(inner)}))"
        return (f"(NOT ({outer} {op} ANY ({inner})))", f"(NOT ({outer} {op} ANY ({block(inner)})))")
    pf = rng.choice(PAIRS)
    o1 = pick_outer(rng, pf[0], has_l)
    o2 = pick_outer(rng, pf[1], has_l)
    inner = inner_sel(rng, list(pf), False)
    op = rng.choice(["NOT IN"] * 4 + ["<>", "<", "<=", "="])
    if op == "NOT IN":
        return f"(({o1}, {o2}) NOT IN ({inner}))", f"(({o1}, {o2}) NOT IN ({block(inner)}))"
    return (f"(NOT (({o1}, {o2}) {op} ANY ({inner})))", f"(NOT (({o1}, {o2}) {op} ANY ({block(inner)})))")


def extra_o(rng, E):
    c = [" AND o.n IS NULL", " AND o.n IS NOT NULL", " AND o.n IS DISTINCT FROM 3", " AND COALESCE(o.n, 0) < 5",
         " AND NOT (o.x > 10)", " AND o.x BETWEEN -5 AND 50", f" AND o.x <> {rng.choice(E['int'])}",
         f" AND o.y >= {rng.choice(E['big'])}", " AND o.t LIKE 'k1%'", " AND o.m IS NOT DISTINCT FROM 2",
         " AND o.x IN (SELECT c.x FROM tc c)", "", "", ""]
    return rng.choice(c)


def extra_l(rng, E):
    c = [" AND l.id IS NULL", " AND COALESCE(l.n, -1) = -1", " AND l.x IS NOT DISTINCT FROM o.x",
         " AND NOT (l.n > 2)", " AND l.id IS NOT NULL"]
    return rng.choice(c) if rng.random() < 0.6 else extra_o(rng, E)


def mk_ctx(rng, E):
    cid = rng.randrange(17)
    OT = rng.choice(OUTER_SRCS)
    has_l = cid in (1, 6)
    k = rng.choice([0, 3, 7])
    if cid == 0:
        t = f"SELECT o.id AS c1, o.x AS c2, o.n AS c3 FROM {OT} o WHERE <<P>>{extra_o(rng, E)}"
    elif cid == 1:
        t = f"SELECT o.id AS c1, l.id AS c2, l.n AS c3 FROM {OT} o LEFT JOIN tc l ON l.id = o.id WHERE <<P>>{extra_l(rng, E)}"
    elif cid == 2:
        ex = rng.choice(["true", "o.id IS NULL", "o.x IS NOT NULL", "a2.n IS NULL", "COALESCE(o.n, a2.n) IS NULL",
                         "o.id IS NOT DISTINCT FROM a2.id"])
        t = (f"SELECT a2.id AS c1, o.id AS c2, o.x AS c3 FROM ta a2 LEFT JOIN {OT} o "
             f"ON o.id = a2.id AND <<P>> WHERE {ex}")
    elif cid == 3:
        ex = rng.choice(["true", "a2.id IS NULL", "s.n IS DISTINCT FROM a2.n", "COALESCE(a2.x, s.x) > 3"])
        t = (f"SELECT a2.id AS c1, s.id AS c2, s.x AS c3 FROM tc a2 RIGHT JOIN "
             f"(SELECT o.id, o.x, o.n FROM {OT} o WHERE <<P>>) s ON s.id = a2.id WHERE {ex}")
    elif cid == 4:
        if rng.random() < 0.5:
            t = (f"SELECT o.x AS c1, count(*) AS c2, sum(o.id) AS c3 FROM {OT} o WHERE <<P>>{extra_o(rng, E)} "
                 f"GROUP BY ROLLUP(o.x)")
        else:
            t = (f"SELECT o.x AS c1, o.n AS c2, count(*) AS c3 FROM {OT} o WHERE <<P>>{extra_o(rng, E)} "
                 f"GROUP BY GROUPING SETS ((o.x), (o.n), ())")
    elif cid == 5:
        t = f"SELECT o.id AS c1, sum(o.x) OVER (ORDER BY o.id) AS c2 FROM {OT} o WHERE <<P>>{extra_o(rng, E)}"
    elif cid == 6:
        t = (f"SELECT count(*) AS c1, count(l.id) AS c2, sum(o.x) AS c3 FROM {OT} o LEFT JOIN tc l "
             f"ON l.id = o.id WHERE <<P>>{extra_l(rng, E)}")
    elif cid == 7:
        t = (f"WITH w AS MATERIALIZED (SELECT o.id, o.x FROM {OT} o WHERE <<P>>) "
             f"SELECT w.id AS c1, w.x AS c2 FROM w WHERE w.x IS DISTINCT FROM {k}")
    elif cid == 8:
        t = (f"SELECT a2.id AS c1, s.c AS c2 FROM tc a2 LEFT JOIN LATERAL "
             f"(SELECT count(*) AS c FROM {OT} o WHERE <<P>> AND o.x = a2.x) s ON true")
    elif cid == 9:
        ex = rng.choice(["true", "c.id IS NULL", "o2.id IS NULL", "COALESCE(o2.x, c.x) IS NOT NULL"])
        t = (f"SELECT o2.id AS c1, c.id AS c2 FROM (SELECT o.id, o.x FROM {OT} o WHERE <<P>>) o2 "
             f"FULL JOIN tc c ON c.id = o2.id WHERE {ex}")
    elif cid == 10:
        t = f"SELECT o.id AS c1, o.y AS c2 FROM {OT} o WHERE <<P>> AND <<P2>>{extra_o(rng, E)}"
    elif cid == 11:
        t = f"SELECT o.id AS c1 FROM {OT} o WHERE <<P>> AND EXISTS (SELECT 1 FROM tc c WHERE c.x = o.x)"
    elif cid == 12:
        t = f"SELECT DISTINCT o.x AS c1, o.y AS c2 FROM {OT} o WHERE <<P>>{extra_o(rng, E)}"
    elif cid == 13:
        t = f"SELECT o.id AS c1, o.x AS c2 FROM {OT} o WHERE <<P>> UNION ALL SELECT o.id, o.x FROM tc o WHERE <<P>>"
    elif cid == 14:
        t = f"SELECT o.id AS c1, o.x AS c2 FROM {OT} o JOIN tb b2 ON b2.id = o.id WHERE <<P>>{extra_o(rng, E)}"
    elif cid == 15:
        t = f"SELECT a2.id AS c1 FROM tc a2 WHERE a2.x IN (SELECT o.x FROM {OT} o WHERE <<P>>)"
    else:
        t = f"SELECT a2.id AS c1 FROM tc a2 WHERE NOT EXISTS (SELECT 1 FROM {OT} o WHERE o.id = a2.id AND <<P>>)"
    P, Pb = mk_pred(rng, has_l)
    P2, P2b = mk_pred(rng, False)
    q = t.replace("<<P>>", P).replace("<<P2>>", P2)
    qb = t.replace("<<P>>", Pb).replace("<<P2>>", P2b)
    return q, qb


def generate(rng):
    E = _E()
    setup = []
    for T in ("ta", "tb", "tc"):
        setup.append(f"CREATE TABLE {T} ({COLS}, PRIMARY KEY (id))")
    setup.append(f"CREATE TABLE tp ({COLS}) PARTITION BY RANGE (x)")
    setup.append("CREATE TABLE tp1 PARTITION OF tp FOR VALUES FROM (MINVALUE) TO (0)")
    setup.append("CREATE TABLE tp2 PARTITION OF tp FOR VALUES FROM (0) TO (50)")
    setup.append("CREATE TABLE tp3 PARTITION OF tp DEFAULT")
    setup.append(f"CREATE TABLE ti ({COLS})")
    setup.append("CREATE TABLE tic (extra int) INHERITS (ti)")

    na = rng.choice([150, 600, 1500, 2000])
    nb = rng.choice([500, 1500, 3000, 4000])
    nc = rng.choice([0, 0, 5, 20, 60])
    Ka = rng.choice([3, 7, 50, 400, 3000])
    Kb = rng.choice([5, 50, 400, 3000])
    setup.append(bulk("ta", na, Ka, rng.choice([5, 60, 900]), rng.choice([0, 0, 2]), rng.choice([3, 5, 7]),
                      rng.choice([2, 4]), rng.choice([1, 3])))
    setup.append(bulk("tb", nb, Kb, rng.choice([5, 60, 900]), rng.choice([0, 0, 3]), rng.choice([4, 6]),
                      rng.choice([3, 5]), rng.choice([1, 7])))
    if nc > 0:
        setup.append(bulk("tc", nc, rng.choice([3, 10, 40]), rng.choice([4, 30]), rng.choice([0, 1]),
                          rng.choice([2, 3]), rng.choice([2, 3]), 1))
        setup.append(edge_rows(rng, "tc", [-1, -2], E))
    setup.append(edge_rows(rng, "ta", [-(i + 1) for i in range(rng.randint(2, 6))], E))
    setup.append(edge_rows(rng, "tb", [-(i + 1) for i in range(rng.randint(2, 6))], E))
    q = rng.choice([2, 5, 11])
    setup.append(f"INSERT INTO ta ({CNAMES}) SELECT id + 10000000, x, y, n, m, f, r, d, t, v, dt, ts FROM tb WHERE id % {q} = 0")
    setup.append(f"INSERT INTO tp ({CNAMES}) SELECT {CNAMES} FROM tb")
    setup.append(f"INSERT INTO ti ({CNAMES}) SELECT {CNAMES} FROM tb WHERE id % 3 = 0")
    setup.append(f"INSERT INTO tic ({CNAMES}, extra) SELECT {CNAMES}, 1 FROM tb WHERE id % 3 = 1")
    setup.append("CREATE VIEW vb AS SELECT * FROM tb WHERE id % 2 = 0")
    if rng.random() < 0.25:
        setup.append("ALTER TABLE tb ADD CONSTRAINT tb_n_nn NOT NULL n NOT VALID")
    if rng.random() < 0.2:
        setup.append("ALTER TABLE ta ADD CONSTRAINT ta_m_nn NOT NULL m NOT VALID")
    for idx in ["CREATE INDEX ON tb (x)", "CREATE INDEX ON tb (y)", "CREATE INDEX ON tb (n)",
                "CREATE INDEX ON tb (x, y)", "CREATE INDEX ON tb (t)", "CREATE INDEX ON ta (x)",
                "CREATE INDEX ON tc (x)", "CREATE INDEX ON tp (x)"]:
        if rng.random() < 0.5:
            setup.append(idx)
    for T in ("ta", "tb", "tc", "tp", "ti", "tic"):
        setup.append(f"ANALYZE {T}")

    pairs = [mk_ctx(rng, E) for _ in range(3)]
    queries = [p[0] for p in pairs]
    chk = rng.sample(range(3), rng.choice([2, 2, 3]))
    for i in chk:
        Q, Qb = pairs[i]
        queries.append({
            "sql": (f"(SELECT * FROM ({Q}) q1 EXCEPT ALL SELECT * FROM ({Qb}) q2) UNION ALL "
                    f"(SELECT * FROM ({Qb}) q3 EXCEPT ALL SELECT * FROM ({Q}) q4)"),
            "expect_empty": True,
        })
    return {"setup": setup, "queries": queries}

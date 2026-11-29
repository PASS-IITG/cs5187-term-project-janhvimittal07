import random

META = {
    "name": "hunt_pg4_f_improve_performance_internal_row_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "c456e39113 rewrote slot_deform_heap_tuple()/nocachegetattr(): TupleDescFinalize() now precomputes attcacheoff and "
        "firstNonGuaranteedAttr (leading byval fixed-width NOT NULL attrs that are not atthasmissing/dropped/virtual), "
        "scan slots flagged TTS_FLAG_OBEYS_NOT_NULL_CONSTRAINTS skip natts and NULL-bitmap checks for those attrs, the "
        "isnull array is rebuilt 8 columns at a time on every incremental deform, and first_null_attr() scans the bitmap "
        "bytewise. Fixed bugs (virtual generated columns, missing attrs in two-pass deform, grouping-sets isnull "
        "overwrite, cstrings) show that the weak spots are the cases where the stored tuple does not match the current "
        "TupleDesc: tuples written before ADD COLUMN (fewer natts, missing values), dropped columns that still hold data "
        "in old tuples and NULL in new ones, NOT NULL constraints that are NOT VALID or added later by SET NOT NULL "
        "after an UPDATE, virtual generated columns in the middle of the row, partitions whose physical column order "
        "differs from the parent (attribute maps), and composite whole-row datums read back via nocachegetattr(). "
        "I expect a wrong value / wrong NULL / crash when a qual deforms a prefix and the projection deforms the rest "
        "(incremental deform) across an 8-column bitmap boundary, missing attrs or a guaranteed prefix."
    ),
    "preconditions": (
        "Heap tables scanned by SeqScan/IndexScan/BitmapHeapScan (flag OBEYS_NOT_NULL set) with: leading byval NOT NULL "
        "columns (firstNonGuaranteedAttr > 0), mixed byval/byref fixed/varlena columns, NULL patterns at various "
        "attnums, 2..90 columns, columns added later with/without defaults (atthasmissing), dropped columns, NOT VALID "
        "not-null constraints, SET NOT NULL after backfill, virtual/stored generated columns, range partitions with "
        "shuffled column order. Quals reference other columns than projections so deforming happens in several passes; "
        "hash joins / sorts / aggregates / grouping sets / window / CTE whole-row field selects deform minimal tuples "
        "and composite datums. Every query on t is self-checked against a reference table r holding the same logical "
        "data with no history."
    ),
    "description": "tables with ALTER history (missing/dropped/not-valid/generated/partition maps) vs plain reference table",
}


def _types():
    return [
        ("int2", "bv", lambda G: f"(((({G})*7) % 32000) - 16000)::int2",
         ["0::int2", "32767::int2", "(-32768)::int2"], "SMALLINT"),
        ("int4", "bv", lambda G: f"(((({G})*131) % 100003) - 50000)",
         ["0", "2147483647", "(-2147483648)::int4"], "INTEGER"),
        ("int8", "bv", lambda G: f"(((({G})::int8*1000003) % 9000000000) - 4000000000)",
         ["0::int8", "9223372036854775807::int8", "(-9223372036854775808)::int8"], "BIGINT"),
        ("float8", "bv", lambda G: (f"(CASE WHEN ({G}) % 41 = 0 THEN 'NaN'::float8 WHEN ({G}) % 43 = 0 THEN '-0'::float8 "
                                     f"WHEN ({G}) % 47 = 0 THEN 'Infinity'::float8 ELSE (({G}) * 1.25)::float8 END)"),
         ["'NaN'::float8", "'-0'::float8", "'Infinity'::float8", "1e308::float8"], "DOUBLE PRECISION"),
        ("real", "bv", lambda G: f"((({G}) % 1000) / 8.0)::real",
         ["'-Infinity'::real", "0::real"], "REAL"),
        ("bool", "bv", lambda G: f"((({G}) % 3) = 0)", ["true", "false"], "BOOLEAN"),
        ("date", "bv", lambda G: f"('2000-01-01'::date + (({G}) % 5000))",
         ["'infinity'::date", "'4713-01-01 BC'::date"], "DATE"),
        ("timestamptz", "bv", lambda G: f"('2001-02-03 04:05:06+00'::timestamptz + (({G}) % 10000) * interval '1 hour')",
         ["'infinity'::timestamptz", "'2000-01-01 00:00:00+00'::timestamptz"], "TIMESTAMPTZ"),
        ("oid", "bv", lambda G: f"((({G}) % 70000))::oid", ["4294967295::oid", "0::oid"], None),
        ('"char"', "bv", lambda G: f"chr(65 + (({G}) % 26))::\"char\"", ["'z'::\"char\""], None),
        ("uuid", "fr", lambda G: f"md5(({G})::text)::uuid",
         ["'00000000-0000-0000-0000-000000000000'::uuid", "'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid"], "UUID"),
        ("name", "fr", lambda G: f"('nm' || ({G}))::name", ["'zz'::name", "repeat('q', 63)::name"], None),
        ("interval", "fr", lambda G: f"((({G}) % 1000) * interval '1 minute 1 second')",
         ["interval '0'", "interval '178000000 years'"], "INTERVAL"),
        ("timetz", "fr", lambda G: f"('12:00:00+02'::timetz + (({G}) % 1000) * interval '1 second')",
         ["'23:59:59-15:59'::timetz", "'00:00:00+15:59'::timetz"], "TIMETZ"),
        ("text", "vl", lambda G: (f"(CASE WHEN ({G}) % 53 = 0 THEN repeat(md5(({G})::text), 80) "
                                   f"ELSE repeat('ab', ({G}) % 70) || ({G})::text END)"),
         ["''", "repeat('d', 300)"], "TEXT"),
        ("char(3)", "vl", lambda G: f"lpad((({G}) % 1000)::text, 3, '0')::char(3)",
         ["'   '::char(3)", "'zzz'::char(3)"], "CHAR(3)"),
        ("numeric", "vl", lambda G: f"((({G}) % 9973) / 7.0)::numeric",
         ["'NaN'::numeric", "0.00::numeric", "'Infinity'::numeric", "1e100::numeric"], "NUMERIC"),
        ("int4range", "vl", lambda G: f"int4range(({G}) % 100, ({G}) % 100 + 10)",
         ["'empty'::int4range", "'[1,)'::int4range"], "INT4RANGE"),
        ("jsonb", "vl", lambda G: f"jsonb_build_object('k', ({G}), 'v', repeat('z', ({G}) % 20))",
         ["'{}'::jsonb", "'null'::jsonb"], "JSONB"),
        ("int4[]", "vl", lambda G: f"ARRAY[({G}), ({G}) % 7]", ["'{}'::int4[]", "ARRAY[NULL::int4]"], "INTEGER[]"),
        ("bytea", "vl", lambda G: f"decode(md5(({G})::text), 'hex')", ["''::bytea"], "BYTEA"),
    ]


def _nullcond(rng):
    r = rng.random()
    if r < 0.45:
        p = rng.choice([2, 3, 5, 7, 11, 13, 17])
        a = rng.randint(1, 9)
        b = rng.randint(0, p - 1)
        return lambda G: f"(((({G})*{a}) + {b}) % {p} = 0)"
    if r < 0.65:
        lo = rng.randint(1, 400)
        hi = lo + rng.randint(0, 300)
        return lambda G: f"(({G}) BETWEEN {lo} AND {hi})"
    if r < 0.85:
        p = rng.choice([2, 3, 4, 9])
        a = rng.randint(1, 5)
        return lambda G: f"(((({G})*{a}) % {p}) <> 0)"
    return lambda G: "false"


def generate(rng):
    types = _types()
    byval = [t for t in types if t[1] == "bv"]
    tmap = {t[0]: t for t in types}

    m = rng.random()
    if m < 0.45:
        n = rng.randint(2, 9)
    elif m < 0.8:
        n = rng.randint(10, 24)
    else:
        n = rng.randint(25, 90)
    partitioned = rng.random() < 0.25
    wipe = rng.random() < 0.15
    n1 = rng.choice([0, 1, 5, 50, 300, 1200])
    n2 = n1 + rng.choice([0, 1, 20, 400, 2000])
    if n > 40:
        n1 = min(n1, 300)
        n2 = min(n2, n1 + 400)
    extra = rng.choice([0, 0, 1, 3])
    nmax = n2 + extra

    lead = rng.randint(1, 8) if rng.random() < 0.5 else 0

    def mkcol(name, t, nn):
        return {"name": name, "ty": t[0], "kind": t[1], "fn": t[2], "defs": t[3], "ek": t[4],
                "nn": nn, "gen": None, "gexpr": None, "stage": "init", "add": None, "dl": None,
                "nc": _nullcond(rng)}

    cols = []
    for i in range(n):
        if i < lead:
            cols.append(mkcol(f"c{i}", rng.choice(byval), True))
        else:
            cols.append(mkcol(f"c{i}", rng.choice(types), rng.random() < 0.3))
    ninit = rng.randint(0, n)
    idcol = mkcol("id", ("int4", "bv", lambda G: f"({G})", ["0"], "INTEGER"), True)
    cols.insert(rng.randint(0, min(ninit, max(lead, 0)) if rng.random() < 0.5 else ninit), idcol)
    ninit += 1
    for i, c in enumerate(cols):
        if i >= ninit:
            c["stage"] = "added"
            if c["nn"]:
                c["add"] = "nn_nodef" if (wipe and rng.random() < 0.5) else "nn_def"
            else:
                c["add"] = rng.choice(["nodef", "def", "def"])
            if c["add"] in ("def", "nn_def"):
                c["dl"] = rng.choice(c["defs"])

    # generated columns (only in the init region)
    if not partitioned:
        for gi in range(rng.choice([0, 0, 1, 1, 2])):
            base = [c for c in cols[:ninit] if c["gen"] is None]
            a = rng.choice(base)
            gkind = "virtual" if rng.random() < 0.75 else "stored"
            if a["ty"] in ("int2", "int4", "int8") and rng.random() < 0.6:
                gt = tmap["int8"] if a["ty"] == "int8" else tmap["int4"]
                gexpr = f"({a['name']} % 5)"
            else:
                gt = tmap["bool"]
                gexpr = f"({a['name']} IS NULL)"
            g = mkcol(f"vg{gi}", gt, False)
            g["gen"] = gkind
            g["gexpr"] = gexpr
            cols.insert(rng.randint(0, ninit), g)
            ninit += 1

    init = cols[:ninit]
    added = cols[ninit:]

    def valexpr(c, G):
        if c["nn"]:
            return c["fn"](G)
        return f"(CASE WHEN ({G}) > {n2} OR {c['nc'](G)} THEN NULL ELSE {c['fn'](G)} END)"

    def coldef(c, with_add=False):
        s = f"{c['name']} {c['ty']}"
        if c["gen"]:
            s += f" GENERATED ALWAYS AS ({c['gexpr']}) {c['gen'].upper()}"
        if with_add:
            if c["add"] in ("def", "nn_def"):
                s += f" DEFAULT {c['dl']}"
            if c["add"] in ("nn_def", "nn_nodef"):
                s += " NOT NULL"
        elif c["nn"]:
            s += " NOT NULL"
        return s

    # junk columns, dropped later
    junk = []
    for j in range(rng.choice([0, 0, 1, 2, 3])):
        jt = rng.choice(types)
        junk.append({"name": f"j{j}", "ty": jt[0], "fn": jt[2]})
    phys = [coldef(c) for c in init]
    for jc in junk:
        phys.insert(rng.randint(0, len(phys)), f"{jc['name']} {jc['ty']}")

    S = []
    S.append(f"CREATE TABLE t ({', '.join(phys)})" + (" PARTITION BY RANGE (id)" if partitioned else ""))
    init_ins = [c for c in init if c["gen"] is None]
    split = rng.randint(1, max(1, nmax + 1))
    if partitioned:
        for jc in junk:
            S.append(f"ALTER TABLE t DROP COLUMN {jc['name']}")
        S.append(f"CREATE TABLE t_p1 PARTITION OF t FOR VALUES FROM (MINVALUE) TO ({split})")
        sh = list(init)
        rng.shuffle(sh)
        pdefs = [coldef(c) for c in sh]
        pdefs.insert(rng.randint(0, len(pdefs)), "pj text")
        S.append(f"CREATE TABLE t_p2 ({', '.join(pdefs)})")
        names = ", ".join(["pj"] + [c["name"] for c in init_ins])
        exprs = ", ".join(["repeat('p', g % 50)"] + [valexpr(c, "g") for c in init_ins])
        S.append(f"INSERT INTO t_p2 ({names}) SELECT {exprs} FROM generate_series({split}, {n1}) g")
        S.append("ALTER TABLE t_p2 DROP COLUMN pj")
        S.append(f"ALTER TABLE t ATTACH PARTITION t_p2 FOR VALUES FROM ({split}) TO (MAXVALUE)")
        names = ", ".join(c["name"] for c in init_ins)
        exprs = ", ".join(valexpr(c, "g") for c in init_ins)
        S.append(f"INSERT INTO t ({names}) SELECT {exprs} FROM generate_series(1, {min(n1, split - 1)}) g")
    else:
        names = ", ".join([c["name"] for c in init_ins] + [jc["name"] for jc in junk])
        exprs = ", ".join([valexpr(c, "g") for c in init_ins] + [jc["fn"]("g") for jc in junk])
        S.append(f"INSERT INTO t ({names}) SELECT {exprs} FROM generate_series(1, {n1}) g")
    if wipe:
        S.append(f"DELETE FROM t WHERE id <= {n1}")
    late_drop = []
    if not partitioned:
        for jc in junk:
            if rng.random() < 0.5:
                S.append(f"ALTER TABLE t DROP COLUMN {jc['name']}")
            else:
                late_drop.append(jc)
    for c in added:
        S.append(f"ALTER TABLE t ADD COLUMN {coldef(c, True)}")
        if late_drop and rng.random() < 0.3:
            S.append(f"ALTER TABLE t DROP COLUMN {late_drop.pop()['name']}")
    for jc in late_drop:
        S.append(f"ALTER TABLE t DROP COLUMN {jc['name']}")
    all_ins = [c for c in cols if c["gen"] is None]
    names_all = ", ".join(c["name"] for c in all_ins)
    S.append(f"INSERT INTO t ({names_all}) SELECT {', '.join(valexpr(c, 'g') for c in all_ins)} "
             f"FROM generate_series({n1 + 1}, {nmax}) g")

    # reference table: same logical content, no history
    R = []
    rdefs = []
    for c in cols:
        s = f"{c['name']} {c['ty']}"
        if c["gen"]:
            s += f" GENERATED ALWAYS AS ({c['gexpr']}) STORED"
        rdefs.append(s)
    R.append(f"CREATE TABLE r ({', '.join(rdefs)})")

    def refexpr(c):
        v = valexpr(c, "g")
        if c["stage"] == "added" and c["add"] in ("nodef", "def", "nn_def"):
            old = "NULL" if c["add"] == "nodef" else c["dl"]
            return f"(CASE WHEN g <= {n1} THEN {old} ELSE {v} END)"
        return v
    R.append(f"INSERT INTO r ({names_all}) SELECT {', '.join(refexpr(c) for c in all_ins)} "
             f"FROM generate_series(1, {nmax}) g")
    if wipe:
        R.append(f"DELETE FROM r WHERE id <= {n1}")

    both = []
    plain = [c for c in cols if c["gen"] is None and c["name"] != "id"]
    for _ in range(rng.choice([0, 0, 1, 2])):
        if not plain:
            break
        c = rng.choice(plain)
        k = rng.randint(2, 5)
        j = rng.randint(0, k - 1)
        both.append(f"UPDATE @T SET {c['name']} = {valexpr(c, '(id + 7)')} WHERE id % {k} = {j}")
    if rng.random() < 0.2:
        k = rng.randint(2, 4)
        both.append(f"UPDATE @T SET id = id + 1000000 WHERE id % {k} = 1")
    tonly = []
    nullable = [c for c in plain if not c["nn"]]
    if nullable and rng.random() < 0.45:
        c = rng.choice(nullable)
        both.append(f"UPDATE @T SET {c['name']} = coalesce({c['name']}, {rng.choice(c['defs'])})")
        tonly.append(f"ALTER TABLE t ALTER COLUMN {c['name']} SET NOT NULL")
        nullable = [x for x in nullable if x is not c]
    if nullable and not partitioned and rng.random() < 0.3:
        c = rng.choice(nullable)
        tonly.append(f"ALTER TABLE t ADD CONSTRAINT t_nv_{c['name']} NOT NULL {c['name']} NOT VALID")
    for c in added:
        if c["add"] in ("def", "nn_def") and rng.random() < 0.3:
            tonly.append(f"ALTER TABLE t ALTER COLUMN {c['name']} DROP DEFAULT")
    for st in both:
        S.append(st.replace("@T", "t"))
        R.append(st.replace("@T", "r"))
    S.extend(tonly)
    S.append("CREATE UNIQUE INDEX t_id_idx ON t (id)")
    icands = [c for c in cols if c["name"] != "id"]
    if icands and rng.random() < 0.6:
        c = rng.choice(icands)
        if rng.random() < 0.5:
            o = rng.choice(icands)
            S.append(f"CREATE INDEX t_ix ON t ({c['name']}) WHERE {o['name']} IS NOT NULL")
        else:
            S.append(f"CREATE INDEX t_ix ON t ({c['name']})")
    S.append("ANALYZE t")
    R.append("ANALYZE r")
    setup = S + R

    # ---------------- queries ----------------
    def pickcol(late_bias=0.5):
        if rng.random() < late_bias:
            lo = max(0, len(cols) - max(1, len(cols) // 3))
            return cols[rng.randint(lo, len(cols) - 1)]
        return rng.choice(cols)

    def lit(c):
        if c["ek"] and c["ek"] in EDGES and EDGES[c["ek"]] and rng.random() < 0.15:
            return f"({rng.choice(list(EDGES[c['ek']]))})::{c['ty']}"
        return c["fn"](str(rng.randint(1, max(1, nmax))))

    def atom(c):
        x = "@@." + c["name"]
        if c["ty"] == "bool" and rng.random() < 0.5:
            return rng.choice([x, f"NOT {x}", f"{x} IS NOT TRUE", f"{x} IS UNKNOWN"])
        if c["ty"] == "text" and rng.random() < 0.4:
            return rng.choice([f"{x} LIKE 'abab%'", f"length({x}) > {rng.randint(0, 60)}"])
        k = rng.randint(0, 9)
        if k == 0:
            return f"{x} IS NULL"
        if k == 1:
            return f"{x} IS NOT NULL"
        if k == 2:
            return f"{x} IS DISTINCT FROM {lit(c)}"
        if k == 3:
            return f"{x} = {lit(c)}"
        if k == 4:
            return f"{x} < {lit(c)}"
        if k == 5:
            return f"{x} >= {lit(c)}"
        if k == 6:
            return f"coalesce({x}, {lit(c)}) <= {lit(c)}"
        if k == 7:
            return f"{x} IN ({lit(c)}, {lit(c)})"
        if k == 8:
            return f"NOT ({x} > {lit(c)})"
        return f"CASE WHEN {x} IS NULL THEN {rng.choice(['true', 'false'])} ELSE {x} <> {lit(c)} END"

    def pred(late_bias=0.5):
        k = rng.randint(1, 3)
        parts = [atom(pickcol(late_bias)) for _ in range(k)]
        s = parts[0]
        for p in parts[1:]:
            s = f"({s}) {rng.choice(['AND', 'OR'])} ({p})"
        if rng.random() < 0.15:
            s = f"NOT ({s})"
        return s

    def proj(k=None):
        k = k or rng.randint(1, min(len(cols), 6))
        chosen = rng.sample(cols, k)
        if cols[-1] not in chosen and rng.random() < 0.7:
            chosen.append(cols[-1])
        return ", ".join("@@." + c["name"] for c in chosen)

    def inst(s, pre="x."):
        return s.replace("@@.", pre)

    def cmp(tmpl):
        qt = inst(tmpl.replace("@T", "t"))
        qr = inst(tmpl.replace("@T", "r"))
        return {"sql": f"(({qt}) EXCEPT ALL ({qr})) UNION ALL (({qr}) EXCEPT ALL ({qt}))", "expect_empty": True}

    qs = []
    if rng.random() < 0.3:
        pl = ", ".join("@@." + c["name"] for c in cols)
    else:
        pl = proj()
    qs.append(cmp(f"SELECT {pl} FROM @T x WHERE {pred()}"))
    qs.append(inst(f"SELECT x.id, {proj()} FROM t x WHERE {pred(0.2)}"))

    kinds = ["gs", "join", "json", "win", "comp", "leftj", "agg", "selfj", "sort"]
    rng.shuffle(kinds)
    nq = rng.randint(3, 6)
    for kind in kinds[: nq - 2]:
        if kind == "gs":
            a, b = rng.sample(cols, 2)
            c = pickcol()
            an, bn, cn = "@@." + a["name"], "@@." + b["name"], "@@." + c["name"]
            qs.append(cmp(f"SELECT {an}, {bn}, grouping({an}, {bn}) AS gg, count(*) AS n, count({cn}) AS nc, "
                          f"sum(@@.id) AS sid FROM @T x WHERE {pred()} "
                          f"GROUP BY GROUPING SETS (({an}), ({an}, {bn}), ({bn}), ())"))
        elif kind == "join":
            ks = rng.sample(cols, rng.randint(1, min(len(cols), 8)))
            ra = ", ".join("a." + c["name"] for c in ks)
            rb = ", ".join("b." + c["name"] for c in ks)
            qs.append({"sql": f"SELECT a.id FROM t a JOIN r b ON a.id = b.id WHERE ({inst(pred(), 'a.')}) "
                              f"AND ROW({ra}) IS DISTINCT FROM ROW({rb})", "expect_empty": True})
        elif kind == "json":
            f = rng.choice(["row_to_json(x)::text", "x::text"])
            qs.append(cmp(f"SELECT {f} FROM @T x WHERE {pred()}"))
        elif kind == "win":
            a, c, d = pickcol(), pickcol(), pickcol()
            qs.append(cmp(f"SELECT @@.id, @@.{c['name']}, count(@@.{d['name']}) OVER (PARTITION BY @@.{a['name']} "
                          f"ORDER BY @@.id) AS w1, sum(@@.id) OVER (ORDER BY @@.id ROWS BETWEEN 2 PRECEDING AND "
                          f"CURRENT ROW) AS w2 FROM @T x WHERE {pred()}"))
        elif kind == "comp":
            fs = rng.sample(cols, rng.randint(1, min(len(cols), 5)))
            if cols[-1] not in fs:
                fs.append(cols[-1])
            sel = ", ".join(f"(s.x).{c['name']}" for c in fs)
            qs.append(cmp(f"WITH s AS MATERIALIZED (SELECT x FROM @T x WHERE {pred()}) SELECT {sel} FROM s"))
        elif kind == "leftj":
            p = pred()
            if rng.random() < 0.5:
                qs.append({"sql": f"SELECT b.id FROM r b LEFT JOIN t a ON a.id = b.id AND ({inst(p, 'a.')}) "
                                  f"WHERE a.id IS NULL AND ({inst(p, 'b.')})", "expect_empty": True})
            else:
                qs.append({"sql": f"SELECT a.id FROM t a LEFT JOIN r b ON a.id = b.id AND ({inst(p, 'b.')}) "
                                  f"WHERE b.id IS NULL AND ({inst(p, 'a.')})", "expect_empty": True})
        elif kind == "agg":
            a, c = pickcol(0.2), pickcol(0.8)
            qs.append(cmp(f"SELECT @@.{a['name']}, count(*) AS n, count(@@.{c['name']}) AS nc, min(@@.id) AS mi, "
                          f"max(@@.id) AS ma FROM @T x WHERE {pred()} GROUP BY @@.{a['name']} HAVING count(*) > 0"))
        elif kind == "selfj":
            c = pickcol(0.9)
            p = pred()
            qs.append(cmp(f"SELECT x.id, y.{c['name']} AS yc, x.{c['name']} AS xc FROM @T x JOIN @T y "
                          f"ON y.id = x.id + 1 WHERE {p}"))
        else:
            c = pickcol(0.8)
            qs.append(inst(f"SELECT {proj()} FROM t x WHERE {pred()} ORDER BY @@.{c['name']} NULLS FIRST, @@.id"))
    return {"setup": setup, "queries": qs}

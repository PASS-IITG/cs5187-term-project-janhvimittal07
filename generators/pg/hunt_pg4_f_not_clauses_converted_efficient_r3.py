import random

META = {
    "name": "hunt_pg4_f_not_clauses_converted_efficient_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "convert_ANY_sublink_to_join(under_not) now turns NOT IN / NOT (x op ANY (...)) into JOIN_ANTI whenever "
        "sublink_testexpr_is_not_nullable (outer exprs via NOTNULL_SOURCE_HASHTABLE + varnullingrels, after "
        "flatten_join_alias_vars with a real root) and query_outputs_are_not_nullable (raw sub-select, CATALOG "
        "source, find_subquery_safe_quals + find_nonnullable_vars) succeed. Since PG19 the sub-select may be "
        "correlated, so this creates ANTI joins whose rhs is a LATERAL subquery (grouped, DISTINCT, CTE, window, "
        "LIMIT, nested NOT IN) that may reference Vars nulled by outer joins of the parent, or Vars of a relation "
        "removed by self-join elimination or join removal, or partitioned/inheritance tables. I expect wrong "
        "results, 'wrong varnullingrels' or 'variable not found' errors where these new lateral anti joins meet "
        "SJE, outer-join reordering, partition pruning or a lateral subquery pulled up under the anti join's "
        "nullable side. A second weak spot is the nullability proof itself: join-alias merged USING columns "
        "(inner/left/right/full), COALESCE/GREATEST/CASE over nullable sides, NOT VALID NOT NULL and NO INHERIT "
        "NOT NULL constraints (inh parents), strict-qual proofs on nullable-side vars inside the sub-select, and "
        "row-wise / RowCompare / <> ANY forms whose anti-join qual is not plain equality."
    ),
    "preconditions": (
        "NOT clause whose direct argument is an ANY SubLink in WHERE or in an inner/left-rhs ON clause; operator "
        "is a btree/hash family member; every outer operand is a NOT NULL column not nulled by an outer join (or "
        "COALESCE/GREATEST/CASE/merged-USING forms of such); every inner operand is a bare (relabeled) Param; the "
        "sub-select has no set ops / grouping sets and each output is a NOT NULL column of a non-nullable rel or a "
        "Var forced non-null by a strict WHERE/inner-ON qual; correlation only to available rels."
    ),
    "description": "NOT IN -> anti join: lateral/correlated sub-selects, outer-join nullability, SJE, partitions, row forms, IS TRUE self-checks",
}

TYPED = ("v", "n", "f", "arr", "flag", "w")

COLS = ("id int PRIMARY KEY, a int NOT NULL, b int, c int NOT NULL, v varchar(10) NOT NULL, "
        "n numeric NOT NULL, f float8 NOT NULL, flag boolean NOT NULL, arr int[] NOT NULL, w text")


def _edges(key, fallback):
    out = []
    for x in EDGES.get(key, ()):
        s = str(x).strip()
        if s and s.upper() != "NULL":
            out.append(s)
    return out or list(fallback)


def _fill(name, cnt, idmul, mul, mod, off, mod2):
    return (f"INSERT INTO {name} SELECT g * {idmul}, ((g * {mul}) % {mod}) - {off}, "
            f"CASE WHEN g % 5 = 0 THEN NULL ELSE g % {mod2} END, g % 13, "
            "CASE WHEN g % 7 = 0 THEN 'x ' ELSE (g % 11)::text END, "
            "round((g % 7)::numeric / 2, g % 3), "
            "CASE g % 17 WHEN 0 THEN '-0'::float8 WHEN 1 THEN 'NaN'::float8 WHEN 2 THEN 'Infinity'::float8 "
            "ELSE ((g % 9) / 2.0)::float8 END, g % 3 = 0, "
            "CASE g % 6 WHEN 0 THEN '{}'::int[] WHEN 1 THEN ARRAY[g % 3, NULL] "
            "WHEN 2 THEN '[0:1]={1,2}'::int[] ELSE ARRAY[g % 4, 1] END, "
            "CASE WHEN g % 4 = 0 THEN NULL ELSE 'w' || (g % 5) END "
            f"FROM generate_series(1, {cnt}) g")


def _edge_row(name, rid, ia, ic, nv, fv):
    return (f"INSERT INTO {name} VALUES ({rid}, ({ia})::int, NULL, ({ic})::int, 'e', "
            f"({nv})::numeric, ({fv})::float8, true, " + "'{}'::int[], NULL)")


def _shapes():
    return [
        dict(frm="t1", main="t1",
             nn=["t1.a", "t1.c", "t1.id", "COALESCE(t1.b, t1.a)", "GREATEST(t1.b, 0)",
                 "CASE WHEN t1.b > 3 THEN t1.c ELSE 0 END"],
             nul=["t1.b", "CASE WHEN t1.c > 3 THEN t1.b ELSE 0 END"],
             sel="t1.id, t1.a, t1.b", corr=["t1.c", "t1.a", "t1.b"], grp="t1.c"),
        dict(frm="t1 LEFT JOIN t3 ON t1.id = t3.id", main="t1",
             nn=["t1.a", "COALESCE(t3.a, t1.c)", "GREATEST(t3.c, -1)",
                 "CASE WHEN t3.b > 1 THEN t1.a ELSE -7 END", "COALESCE(t3.c, t3.a, 0)"],
             nul=["t3.a", "t3.c", "t3.id", "COALESCE(t3.a, t3.b)", "CASE WHEN t1.c > 2 THEN t3.c ELSE 1 END"],
             sel="t1.id, t1.a, t3.a, t3.b", corr=["t3.c", "t1.c", "t3.a"], grp="t1.c"),
        dict(frm="t1 RIGHT JOIN t3 ON t1.id = t3.id", main="t3",
             nn=["t3.a", "t3.c", "COALESCE(t1.a, t3.a)"], nul=["t1.a", "t1.c", "t1.id"],
             sel="t3.id, t3.a, t1.a", corr=["t1.c", "t3.c"], grp="t3.c"),
        dict(frm="t1 JOIN t3 ON t1.a = t3.a", main="t1",
             nn=["t1.a", "t3.c", "t3.a", "t1.c"], nul=["t3.b"],
             sel="t1.id, t3.id, t1.a", corr=["t3.c", "t1.c"], grp="t1.c"),
        dict(frm="t1 JOIN t3 USING (a)", main="t1",
             nn=["a", "t3.c"], nul=["t3.b"], sel="a, t1.id, t3.id", corr=["t3.c", "t1.c"], grp="a"),
        dict(frm="t3 LEFT JOIN t1 USING (a)", main="t3",
             nn=["a", "t3.c"], nul=["t1.c", "t1.id"], sel="a, t3.id, t1.id", corr=["t1.c", "t3.c"], grp="a"),
        dict(frm="t3 RIGHT JOIN t1 USING (a)", main="t1",
             nn=["a", "t1.c"], nul=["t3.c"], sel="a, t1.id, t3.id", corr=["t3.c", "t1.c"], grp="t1.c"),
        dict(frm="t1 FULL JOIN t3 USING (id)", main=None,
             nn=["COALESCE(id, 0)", "COALESCE(t1.a, t3.a, 0)"],
             nul=["id", "t1.a", "t3.a", "COALESCE(t1.a, t3.a)"],
             sel="id, t1.a, t3.a", corr=["t1.c", "t3.c"], grp="t1.c"),
        dict(frm="t1 JOIN t1 t1b ON t1.id = t1b.id", main="t1b",
             nn=["t1b.a", "t1.c", "t1.a"], nul=["t1b.b"],
             sel="t1.id, t1b.a, t1.b", corr=["t1b.c", "t1.a"], grp="t1b.c"),
        dict(frm="t1 LEFT JOIN (t3 JOIN t4 USING (id)) ON t1.id = t3.id", main="t1",
             nn=["t1.a", "COALESCE(t4.a, t1.a)"], nul=["t3.a", "t4.c"],
             sel="t1.id, t3.a, t4.a", corr=["t4.c", "t1.c"], grp="t1.c"),
        dict(frm="pt", main=None, nn=["pt.a", "pt.k"], nul=["pt.b"],
             sel="pt.id, pt.k, pt.a, pt.b", corr=["pt.c", "pt.k"], grp="pt.c"),
        dict(frm="pt JOIN t1 ON pt.id = t1.id", main="t1", nn=["pt.a", "t1.a", "pt.k"], nul=["pt.b", "t1.b"],
             sel="pt.id, pt.a, t1.a", corr=["pt.c", "t1.c"], grp="pt.c"),
        dict(frm="t1 LEFT JOIN pt ON t1.id = pt.id", main="t1", nn=["t1.a", "COALESCE(pt.a, t1.c)"],
             nul=["pt.a", "pt.k"], sel="t1.id, pt.k, pt.a", corr=["pt.c", "t1.c"], grp="t1.c"),
        dict(frm="ip", main=None, nn=["ip.c"], nul=["ip.a", "ip.b"],
             sel="ip.id, ip.a, ip.c", corr=["ip.c"], grp="ip.c"),
        dict(frm="ONLY ip", main=None, nn=["ip.a", "ip.c"], nul=["ip.b"],
             sel="ip.id, ip.a, ip.c", corr=["ip.c", "ip.a"], grp="ip.c"),
        dict(frm="t3", main="t3", nn=["t3.a", "t3.c"], nul=["t3.b"],
             sel="t3.id, t3.a, t3.b", corr=["t3.c", "t3.b"], grp="t3.c"),
    ]


PLAIN = dict(frm="t1", main="t1", nn=["t1.a", "t1.c", "COALESCE(t1.b, t1.c)", "GREATEST(t1.b, t1.a)"],
             nul=["t1.b"], sel="t1.id, t1.a", corr=["t1.c", "t1.a", "t1.b"], grp="t1.c")
INNER2 = dict(frm="t1 JOIN t3 ON t1.id = t3.id", main="t1", nn=["t1.a", "t3.a", "t3.c", "t1.c"],
              nul=["t1.b", "t3.b"], sel="t1.id, t3.id, t1.a", corr=["t3.c", "t1.c", "t3.a"], grp="t1.c")
LATF = dict(frm="t1", main="t1", nn=["t1.a", "t1.c", "COALESCE(t1.b, t1.a)"],
            nul=["t1.b", "COALESCE(t1.b, t3.a)"], sel="t1.id", corr=["t3.a", "t1.c", "t3.b", "t3.c"], grp="t1.c")


def _corr_cond(rng, cx, ax, idx, corr):
    return rng.choice([f"{cx} = {corr}", f"{ax} > {corr}", f"{idx} <> {corr}",
                       f"{cx} IS DISTINCT FROM {corr}", f"{ax} >= {corr}", f"{cx} <= {corr}"])


def _wh(cs):
    return (" WHERE " + " AND ".join(cs)) if cs else ""


def _subsel(rng, col, corr, late):
    typed = col in TYPED
    tabs = ["t2", "t2", "t2", "t3", "t4"]
    if not typed:
        tabs += ["pt", "ip", "ONLY ip"]
    T = rng.choice(tabs)
    tref = f"{T} s2"
    k = rng.randint(1, 12)
    conds = []
    if corr is not None:
        conds.append(_corr_cond(rng, "s2.c", "s2.a", "s2.id", corr))
    if rng.random() < 0.35:
        conds.append(f"s2.c < {k}")
    forms = list(range(19))
    if not late:
        forms.remove(16)
    if typed:
        for z in (11, 12, 14, 17):
            forms.remove(z)
    if corr is not None and 17 in forms:
        forms.remove(17)
    form = rng.choice(forms)
    out = f"s2.{col}"
    if form == 0:
        return f"SELECT {out} FROM {tref}{_wh(conds)}"
    if form == 1:
        nn = out + " IS NOT NULL"
        return f"SELECT {out} FROM {tref}{_wh(conds + [nn])}"
    if form == 2:
        if typed:
            extra = rng.choice([f"{out} IS NOT NULL", f"({out} = {out}) IS TRUE",
                                f"{out} IS NOT DISTINCT FROM {out}"])
        else:
            extra = rng.choice([f"{out} <> {k}", f"{out} = ANY(ARRAY[0, 1, 2, {k}, NULL])",
                                f"({out} > 0) IS NOT NULL", f"NOT ({out} IS NULL)"])
        return f"SELECT {out} FROM {tref}{_wh(conds + [extra])}"
    if form == 3:
        hv = " HAVING count(*) > 1" if rng.random() < 0.5 else ""
        return f"SELECT {out} FROM {tref}{_wh(conds)} GROUP BY {out}{hv}"
    if form == 4:
        return f"SELECT DISTINCT {out} FROM {tref}{_wh(conds)}"
    if form == 5:
        out2 = f"y.{col}"
        c2 = conds + rng.choice([[out2 + " IS NOT NULL"], [f"y.c > {k % 5}"], [], [f"{out2} IS NOT NULL", "y.a > 0"]])
        return f"SELECT {out2} FROM {tref} LEFT JOIN t3 y ON s2.id = y.id{_wh(c2)}"
    if form == 6:
        return f"SELECT {out} FROM t3 y RIGHT JOIN {tref} ON s2.id = y.id{_wh(conds)}"
    if form in (7, 8, 15):
        cc = []
        if corr is not None:
            cc.append(_corr_cond(rng, "q.zc", "q.za", "q.zid", corr))
        if rng.random() < 0.75:
            cc.append("q.z IS NOT NULL")
        if form == 7:
            mat = rng.choice(["", "MATERIALIZED ", "NOT MATERIALIZED "])
            return (f"WITH q AS {mat}(SELECT s2.{col} AS z, s2.c AS zc, s2.a AS za, s2.id AS zid FROM {tref}) "
                    f"SELECT q.z FROM q{_wh(cc)}")
        if form == 8:
            return (f"SELECT q.z FROM (SELECT s2.{col} AS z, s2.c AS zc, s2.a AS za, s2.id AS zid FROM {tref} "
                    f"WHERE s2.c < {k}) q{_wh(cc)}")
        cc.append("q.cnt > 1")
        return (f"SELECT q.z FROM (SELECT s2.{col} AS z, s2.c AS zc, s2.a AS za, s2.id AS zid, "
                f"count(*) OVER (PARTITION BY s2.c) AS cnt FROM {tref}) q{_wh(cc)}")
    if form == 9:
        nest = rng.choice(["s2.a NOT IN (SELECT t4.c FROM t4)",
                           "s2.c NOT IN (SELECT t3.b FROM t3 WHERE t3.b IS NOT NULL)",
                           "NOT EXISTS (SELECT 1 FROM t4 WHERE t4.a = s2.a)",
                           "s2.b NOT IN (SELECT t4.a FROM t4)",
                           "NOT ((s2.a, s2.c) < ANY (SELECT t4.a, t4.c FROM t4))"])
        return f"SELECT {out} FROM {tref}{_wh(conds + [nest])}"
    if form == 10:
        return f"SELECT {out} FROM {tref} JOIN t3 y ON s2.a = y.b{_wh(conds)}"
    if form == 11:
        e = rng.choice(["COALESCE(s2.b, s2.c)", "GREATEST(s2.b, 0)",
                        "CASE WHEN s2.c > 3 THEN s2.a ELSE s2.c END", "CASE WHEN s2.c > 3 THEN s2.b ELSE 0 END",
                        f"COALESCE(s2.b, s2.{col})"])
        return f"SELECT {e} FROM {tref}{_wh(conds)}"
    if form == 12:
        return f"SELECT {k} FROM {tref}{_wh(conds)}"
    if form == 13:
        return f"SELECT {out} FROM {tref}{_wh(conds)} UNION SELECT y.{col} FROM t4 y WHERE y.{col} IS NOT NULL"
    if form == 14:
        return f"SELECT s2.b FROM {tref}{_wh(conds)}"
    if form == 16:
        return f"SELECT {out} FROM {tref}{_wh(conds)} ORDER BY {out}, s2.id LIMIT {k}"
    if form == 17:
        return rng.choice(["SELECT jj.a FROM (t4 LEFT JOIN t2 USING (a)) AS jj",
                           "SELECT jj.a FROM (t2 JOIN t4 USING (a)) AS jj",
                           "SELECT jj.a FROM (t2 RIGHT JOIN t4 USING (a)) AS jj",
                           "SELECT jj.a FROM (t2 FULL JOIN t4 USING (a)) AS jj WHERE jj.a IS NOT NULL",
                           "SELECT a FROM t4 LEFT JOIN t3 USING (a, c)"])
    # form 18
    bound = corr if corr is not None else str(k)
    return f"SELECT {out} FROM {tref} GROUP BY {out} HAVING min(s2.c) <= {bound}"


def _subsel2(rng, corr, late):
    T = rng.choice(["t2", "t2", "t3", "t4", "pt", "ip"])
    tref = f"{T} s2"
    p, q = rng.choice([("s2.a", "s2.c"), ("s2.c", "s2.a"), ("s2.b", "s2.c"), ("s2.id", "s2.a"), ("s2.a", "s2.b")])
    conds = []
    if corr is not None:
        conds.append(_corr_cond(rng, "s2.c", "s2.a", "s2.id", corr))
    k = rng.randint(1, 9)
    f = rng.randrange(7 if late else 6)
    if f == 0:
        return f"SELECT {p}, {q} FROM {tref}{_wh(conds)}"
    if f == 1:
        return f"SELECT {p}, {q} FROM {tref}{_wh(conds + [p + ' IS NOT NULL', q + ' IS NOT NULL'])}"
    if f == 2:
        return f"SELECT {p}, {q} FROM {tref}{_wh(conds)} GROUP BY {p}, {q}"
    if f == 3:
        return f"SELECT DISTINCT {p}, {q} FROM {tref}{_wh(conds)}"
    if f == 4:
        extra = rng.choice([["y.a > 0"], ["y.a IS NOT NULL"], []])
        return f"SELECT y.a, {q} FROM {tref} LEFT JOIN t3 y ON s2.id = y.id{_wh(conds + extra)}"
    if f == 5:
        return f"SELECT {p}, {q} FROM {tref}{_wh(conds)} UNION SELECT y.a, y.c FROM t4 y"
    return f"SELECT {p}, {q} FROM {tref}{_wh(conds)} ORDER BY {p}, {q}, s2.id LIMIT {k}"


def _apply_op(rng, x, s):
    r = rng.randrange(11)
    if r < 4:
        return f"{x} NOT IN ({s})"
    if r == 4:
        return f"NOT ({x} IN ({s}))"
    if r == 5:
        return f"NOT ({x} = ANY ({s}))"
    if r == 6:
        return f"NOT ({x} < ANY ({s}))"
    if r == 7:
        return f"NOT ({x} >= ANY ({s}))"
    if r == 8:
        return f"NOT ({x} <> ANY ({s}))"
    if r == 9:
        return f"NOT ({x} = SOME ({s}))"
    return f"{x} <> ALL ({s})"


def _apply_op2(rng, x, y, s):
    r = rng.randrange(8)
    if r < 3:
        return f"({x}, {y}) NOT IN ({s})"
    if r == 3:
        return f"NOT (({x}, {y}) = ANY ({s}))"
    if r == 4:
        return f"NOT (({x}, {y}) < ANY ({s}))"
    if r == 5:
        return f"NOT (({x}, {y}) <> ANY ({s}))"
    if r == 6:
        return f"NOT (({x}, {y}) >= ANY ({s}))"
    return f"NOT (ROW({x}, {y}) IN ({s}))"


def _pick_x(rng, F):
    if F["nul"] and rng.random() < 0.22:
        return rng.choice(F["nul"])
    return rng.choice(F["nn"])


def _pick_corr(rng, F):
    if F["corr"] and rng.random() < 0.45:
        return rng.choice(F["corr"])
    return None


def _pred_single(rng, F, late):
    x = _pick_x(rng, F)
    corr = _pick_corr(rng, F)
    col = rng.choice(["a", "a", "c", "id", "b"])
    return _apply_op(rng, x, _subsel(rng, col, corr, late))


def _pred_row(rng, F, late):
    x = _pick_x(rng, F)
    y = _pick_x(rng, F)
    corr = _pick_corr(rng, F)
    return _apply_op2(rng, x, y, _subsel2(rng, corr, late))


def _pred_typed(rng, F, late):
    col = rng.choice(TYPED)
    x = f"{F['main']}.{col}"
    if col in ("v", "w"):
        sub_col = rng.choice(["v", "w"])
    else:
        sub_col = col
    corr = _pick_corr(rng, F)
    s = _subsel(rng, sub_col, corr, late)
    r = rng.randrange(6)
    if r < 3:
        return f"{x} NOT IN ({s})"
    if r == 3:
        return f"NOT ({x} = ANY ({s}))"
    if r == 4:
        return f"NOT ({x} < ANY ({s}))"
    return f"NOT ({x} <> ANY ({s}))"


def _extra(rng, F, ints):
    k = rng.randint(-2, 12)
    nn0 = rng.choice(F["nn"])
    nul0 = rng.choice(F["nul"]) if F["nul"] else nn0
    e = rng.choice(ints)
    return rng.choice([f"{nn0} <> {k}", f"{F['grp']} < {k}", f"{nul0} IS NULL", f"{nul0} IS NOT NULL",
                       f"{nn0} = {k}", f"{nn0} IS DISTINCT FROM ({e})", f"COALESCE({nul0}, {k}) <> {k + 1}",
                       f"{nn0} < ({e})", f"NOT ({nul0} > {k})"])


def _pred(rng, F, late, ints):
    r = rng.random()
    if r < 0.2:
        p = _pred_row(rng, F, late)
    elif r < 0.4 and F.get("main"):
        p = _pred_typed(rng, F, late)
    else:
        p = _pred_single(rng, F, late)
    parts = [p]
    nn = rng.choice(F["nn"])
    r2 = rng.random()
    if r2 < 0.25:
        parts.append(_pred_single(rng, F, late))
    elif r2 < 0.35:
        parts.append(f"NOT EXISTS (SELECT 1 FROM t4 WHERE t4.a = {nn})")
    elif r2 < 0.45:
        parts.append(f"{nn} IN (SELECT t2.c FROM t2 WHERE t2.c IS NOT NULL)")
    if rng.random() < 0.5:
        parts.append(_extra(rng, F, ints))
    rng.shuffle(parts)
    return " AND ".join(parts)


def _q_where(rng, shapes, late, ints):
    F = rng.choice(shapes)
    pred = _pred(rng, F, late, ints)
    return f"SELECT {F['sel']} FROM {F['frm']} WHERE {pred}", F, pred


def _q_main(rng, shapes, ints):
    t = rng.choice(["where", "where", "where", "where", "agg", "win", "onrhs", "oninner", "inview", "lateral"])
    if t == "where":
        return _q_where(rng, shapes, False, ints)[0]
    if t in ("agg", "win"):
        F = rng.choice(shapes)
        pred = _pred(rng, F, False, ints)
        if t == "agg":
            nn0 = rng.choice(F["nn"])
            return (f"SELECT {F['grp']}, count(*), sum(({nn0})::numeric) FROM {F['frm']} "
                    f"WHERE {pred} GROUP BY {F['grp']}")
        return f"SELECT {F['sel']}, count(*) OVER (PARTITION BY {F['grp']}) FROM {F['frm']} WHERE {pred}"
    if t == "onrhs":
        pred = _pred(rng, PLAIN, False, ints)
        post = rng.choice(["", " WHERE t1.id IS NULL", " WHERE t1.a IS NOT NULL", " WHERE COALESCE(t1.a, -1) <> 2"])
        return f"SELECT t3.id, t1.id, t1.a FROM t3 LEFT JOIN t1 ON t3.id = t1.id AND {pred}{post}"
    if t == "oninner":
        pred = _pred(rng, INNER2, False, ints)
        return f"SELECT t1.id, t3.id, t1.a FROM t1 JOIN t3 ON t1.id = t3.id AND {pred}"
    if t == "inview":
        pred = _pred(rng, PLAIN, False, ints)
        post = rng.choice(["", " WHERE s.c IS NULL", " WHERE s.a IS DISTINCT FROM 3", " WHERE COALESCE(s.a, -1) <> 0"])
        return (f"SELECT t3.id, s.id, s.a FROM t3 LEFT JOIN (SELECT t1.id, t1.a, t1.c FROM t1 WHERE {pred}) s "
                f"ON t3.id = s.id{post}")
    pred = _pred(rng, LATF, False, ints)
    if rng.random() < 0.5:
        return (f"SELECT t3.id, l.id FROM t3 CROSS JOIN LATERAL "
                f"(SELECT t1.id FROM t1 WHERE t1.c = t3.c AND {pred}) l")
    return (f"SELECT t3.id, l.id FROM t3 LEFT JOIN LATERAL "
            f"(SELECT t1.id FROM t1 WHERE t1.c = t3.c AND {pred}) l ON true")


def generate(rng):
    ints = _edges("INTEGER", ["2147483647", "-2147483648", "0"])
    nums = _edges("NUMERIC", ["0", "1.00", "-1e20"])
    flts = _edges("DOUBLE PRECISION", ["'NaN'", "'-0'", "1e308"])

    n1 = rng.choice([40, 400, 1500])
    n2 = rng.choice([0, 30, 800, 800, 4000])
    n3 = rng.choice([0, 25, 80, 80])
    n4 = rng.choice([0, 0, 12, 200])
    npt = rng.choice([0, 300, 2000])

    setup = [f"CREATE TABLE {t} ({COLS})" for t in ("t1", "t2", "t3", "t4")]
    setup.append(_fill("t1", n1, 1, 7, 50, 0, 9))
    for i in range(2):
        setup.append(_edge_row("t1", 9000001 + i, rng.choice(ints), rng.choice(ints),
                               rng.choice(nums), rng.choice(flts)))
    if n2:
        setup.append(_fill("t2", n2, 3, 3, rng.choice([20, 40, 60]), rng.choice([0, 5, 10]), 12))
        for i in range(2):
            setup.append(_edge_row("t2", 9000001 + i, rng.choice(ints), rng.choice(ints),
                                   rng.choice(nums), rng.choice(flts)))
    if n3:
        setup.append(_fill("t3", n3, 2, 1, 30, 3, 7))
        setup.append(_edge_row("t3", 9000001, rng.choice(ints), rng.choice(ints),
                               rng.choice(nums), rng.choice(flts)))
    if n4:
        setup.append(_fill("t4", n4, 1, 11, 25, 0, 5))
    if rng.random() < 0.4:
        setup.append("ALTER TABLE t3 ADD CONSTRAINT t3_b_nn NOT NULL b NOT VALID")
    if rng.random() < 0.25:
        setup.append("ALTER TABLE t1 ADD CONSTRAINT t1_b_nn NOT NULL b NOT VALID")

    setup += [
        "CREATE TABLE pt (id int NOT NULL, k int NOT NULL, a int NOT NULL, b int, c int NOT NULL) PARTITION BY RANGE (k)",
        "CREATE TABLE pt_0 PARTITION OF pt FOR VALUES FROM (MINVALUE) TO (100)",
        "CREATE TABLE pt_1 PARTITION OF pt FOR VALUES FROM (100) TO (200)",
        "CREATE TABLE pt_d PARTITION OF pt DEFAULT",
    ]
    if npt:
        setup.append(f"INSERT INTO pt SELECT g, g % 300, (g * 7) % 45, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 9 END, "
                     f"g % 13 FROM generate_series(1, {npt}) g")
        setup.append(f"INSERT INTO pt VALUES (9000001, 150, ({rng.choice(ints)})::int, NULL, ({rng.choice(ints)})::int)")
    setup += [
        "CREATE TABLE ip (id int NOT NULL, a int NOT NULL NO INHERIT, b int, c int NOT NULL)",
        "CREATE TABLE ic () INHERITS (ip)",
        "INSERT INTO ip SELECT g, g % 17, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END, g % 13 FROM generate_series(1, 60) g",
        "INSERT INTO ic SELECT g, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 23 END, g % 5, g % 13 FROM generate_series(61, 120) g",
        "CREATE INDEX ON t1 (a)",
        "CREATE INDEX ON t2 (a)",
        "CREATE INDEX ON t2 (c, a)",
        "CREATE INDEX ON t3 (a)",
        "CREATE INDEX ON t4 (a)",
        "CREATE INDEX ON pt (a)",
    ]
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON t2 (v)")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON t2 USING hash (n)")
    for t in ("t1", "t2", "t3", "t4", "pt", "ip", "ic"):
        setup.append(f"ANALYZE {t}")

    shapes = _shapes()
    weighted = shapes + [shapes[1], shapes[2], shapes[8], shapes[4], shapes[5], shapes[6], shapes[11]]

    queries = []
    for _ in range(3):
        queries.append(_q_main(rng, weighted, ints))
    for _ in range(rng.choice([1, 2])):
        q, F, pred = _q_where(rng, weighted, False, ints)
        q2 = f"SELECT {F['sel']} FROM {F['frm']} WHERE ({pred}) IS TRUE"
        queries.append({"sql": f"(({q}) EXCEPT ALL ({q2})) UNION ALL (({q2}) EXCEPT ALL ({q}))",
                        "expect_empty": True})
    if rng.random() < 0.6:
        queries.append(_q_where(rng, weighted, True, ints)[0])
    return {"setup": setup, "queries": queries}

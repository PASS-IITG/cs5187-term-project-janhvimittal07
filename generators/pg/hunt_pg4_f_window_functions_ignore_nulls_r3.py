import random

META = {
    "name": "hunt_pg4_f_window_functions_ignore_nulls_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "The IGNORE NULLS machinery in nodeWindowAgg.c (ignorenulls_getfuncarginframe, the null-treatment loop of "
        "WinGetFuncArgInPartition and the 2-bit notnull_info cache) is position-based and shared across rows. "
        "The cache is grown in powers of two from 128 entries, reset in begin_partition and must be invalidated on "
        "rescan, and it is skipped for volatile or SubPlan arguments. The frame walk depends on row_is_in_frame(fetch_tuple=true) "
        "and on are_peers, mark positions (frameheadpos for first/nth_value, currentpos for lead, 0 for lag) and exclusion "
        "clauses. I expect wrong values or 'cannot fetch row before mark' errors in these cases: partitions crossing "
        "the 128/256/512 growth boundaries with different null layouts, LATERAL rescans where only an outer parameter in the "
        "argument changes nullness, EXCLUDE GROUP/TIES and RANGE/GROUPS frames with peers or without ORDER BY, "
        "lag/lead with variable or extreme offsets and defaults, nth_value with per-row n, and run conditions "
        "sharing the WindowAgg."),
    "preconditions": (
        "Window functions lag/lead/first_value/last_value/nth_value with IGNORE NULLS. Arguments include NULLs, "
        "CASE over outer params, LEFT JOIN nullable columns and SubPlans. Frames are ROWS/GROUPS/RANGE with offsets and "
        "all EXCLUDE options; ordering is by a unique id, or by a key with peers where the argument is a function of "
        "the key. Partitions span 0..2000 rows. Results are compared via views against correlated subqueries, mirrored "
        "windows, count-based invariants and LATERAL-vs-join forms."),
    "description": "IGNORE NULLS window functions checked against independent formulations across frames, partitions and rescans",
}

INT_MIN = -2147483648

TYPEINFO = {
    "INTEGER": ("((i * 17) % 1000 - 500)", ["-7", "0", "2147483647"], ["0", "-500", "250", "17"]),
    "BIGINT": ("(i::bigint * 1000003 - 7)", ["(-7)::bigint", "9223372036854775807"], ["1000003", "0", "500001500"]),
    "SMALLINT": ("((i % 300) - 150)::smallint", ["(-7)::smallint", "(32767)::smallint"], ["0", "-100", "77"]),
    "NUMERIC": ("((i % 97)::numeric / 8)", ["0.5", "(-1e20)::numeric"], ["3.5", "0", "11.125"]),
    "DOUBLE PRECISION": ("((i % 89)::float8 / 4 - 10)", ["(-1.5)::float8", "'NaN'::float8", "'-Infinity'::float8"],
                         ["0", "10.25", "-3.5"]),
    "TEXT": ("('v' || lpad((i % 500)::text, 4, '0'))", ["'dflt'::text", "''::text"], ["'v0250'", "'v'", "'v0499'"]),
    "JSONB": ("jsonb_build_object('a', i % 9)", ["'{}'::jsonb", "'null'::jsonb"], ["'{\"a\": 3}'::jsonb", "'{}'::jsonb"]),
    "DATE": ("(date '2000-01-01' + (i % 400))", ["date '1999-12-31'", "'infinity'::date"],
             ["date '2000-06-01'", "date '2000-01-05'"]),
    "INTERVAL": ("make_interval(days => i % 30)", ["interval '-1 day'", "interval '0'"],
                 ["interval '10 days'", "interval '0'"]),
}
TYPE_WEIGHTS = [("INTEGER", 5), ("TEXT", 3), ("NUMERIC", 2), ("BIGINT", 1), ("SMALLINT", 1),
                ("DOUBLE PRECISION", 2), ("JSONB", 1), ("DATE", 1), ("INTERVAL", 1)]

FILTERS = ["{r}.y IS DISTINCT FROM 3", "{r}.k <> 1", "NOT ({r}.off = 0)", "{r}.x IS NOT NULL OR {r}.y > 10",
           "{r}.g IS NOT NULL", "{r}.y IN (SELECT u.k FROM u WHERE u.v IS NULL)", "COALESCE({r}.y, -1) % 4 <> 2"]


def nlit(n):
    if n == INT_MIN:
        return "(-2147483647 - 1)"
    if n < 0:
        return "(" + str(n) + ")"
    return str(n)


def null_pat(rng, size):
    s = max(size, 2)
    a = rng.randint(1, s)
    b = rng.randint(a, s + 5)
    m = rng.choice([2, 3, 5, 64, 129, 200])
    r = rng.randint(0, m - 1)
    pct = rng.choice([5, 30, 50, 80, 97])
    return rng.choice([
        "false", "true", "i % " + str(m) + " = " + str(r), "i % " + str(m) + " <> " + str(r),
        "i BETWEEN " + str(a) + " AND " + str(b), "(i * 37) % 100 < " + str(pct), "i > " + str(a),
        "i <= " + str(a), "(i / 64) % 2 = 1", "i % 129 < 127", "i BETWEEN 2 AND 600",
        "(i * 37) % 100 < " + str(pct)])


def arg_tmpl(rng, T, main=False):
    d = rng.choice(TYPEINFO[T][1])
    c = str(rng.randint(0, 50))
    lst = ["{r}.x", "{r}.x", "{r}.x",
           "CASE WHEN {r}.y > " + c + " THEN {r}.x END",
           "CASE WHEN {r}.y IS NULL THEN NULL ELSE {r}.x END",
           "CASE WHEN {r}.off = 0 THEN NULL ELSE {r}.x END",
           "COALESCE({r}.x, CASE WHEN {r}.y % 5 = 0 THEN " + d + " END)",
           "(SELECT CASE WHEN u.v IS NOT NULL THEN {r}.x END FROM u WHERE u.k = {r}.y)",
           "CASE WHEN {r}.k % 2 = 0 THEN {r}.x END"]
    if main:
        lst += ["CASE WHEN uu.v IS NOT NULL THEN {r}.x END", "CASE WHEN uu.v > " + c + " THEN {r}.x ELSE NULL END"]
    return rng.choice(lst)


def peer_arg(rng):
    c = str(rng.randint(0, 50))
    return rng.choice(["CASE WHEN {r}.y IS NULL THEN NULL ELSE {r}.k * 10 END",
                       "CASE WHEN {r}.y > " + c + " THEN {r}.k END",
                       "CASE WHEN {r}.off <> 0 THEN {r}.k::text END",
                       "CASE WHEN {r}.k % 3 = 1 THEN NULL ELSE -{r}.k END"])


def bt(b):
    k, a = b
    if k == "UP":
        return "UNBOUNDED PRECEDING"
    if k == "UF":
        return "UNBOUNDED FOLLOWING"
    if k == "C":
        return "CURRENT ROW"
    if k == "P":
        return str(a) + " PRECEDING"
    return str(a) + " FOLLOWING"


def frame_clause(mode, st, en, excl):
    if mode is None:
        return ""
    s = mode + " BETWEEN " + bt(st) + " AND " + bt(en)
    if excl:
        s += " EXCLUDE " + excl
    return s


def gen_frame(rng, mode):
    if mode is None:
        return {"mode": None, "st": ("UP", 0), "en": ("C", 0), "excl": "", "clause": ""}
    offs = [0, 1, 2, 3, 5, 40, 130, 300]
    while True:
        a = rng.choice(offs)
        b = rng.choice(offs)
        st = rng.choice([("UP", 0), ("P", a), ("C", 0), ("F", a)])
        en = rng.choice([("P", b), ("C", 0), ("F", b), ("UF", 0)])
        if st[0] == "C" and en[0] == "P":
            continue
        if st[0] == "F" and en[0] in ("P", "C"):
            continue
        break
    excl = rng.choice(["", "", "NO OTHERS", "CURRENT ROW", "GROUP", "TIES"])
    return {"mode": mode, "st": st, "en": en, "excl": excl, "clause": frame_clause(mode, st, en, excl)}


def mirror_frame(fr):
    st, en = fr["st"], fr["en"]
    ms = {"P": "F", "C": "C", "F": "P", "UF": "UP"}[en[0]]
    me = {"UP": "UF", "P": "F", "C": "C", "F": "P"}[st[0]]
    nst = (ms, en[1])
    nen = (me, st[1])
    return {"mode": fr["mode"], "st": nst, "en": nen, "excl": fr["excl"],
            "clause": frame_clause(fr["mode"], nst, nen, fr["excl"])}


def win_sql(w, r="b1", extra_part=""):
    pk = []
    if extra_part:
        pk.append(extra_part)
    if w["part"]:
        pk.append(r + ".g")
    s = ""
    if pk:
        s += "PARTITION BY " + ", ".join(pk) + " "
    s += "ORDER BY " + r + "." + w["okey"] + (" DESC" if w["desc"] else "")
    if w["fr"]["clause"]:
        s += " " + w["fr"]["clause"]
    return s


def pos(w, r):
    if w["okey"] == "id":
        if w["fr"]["mode"] in ("ROWS", "GROUPS"):
            base = r + (".rn" if w["part"] else ".rna")
        else:
            base = r + ".id"
    else:
        base = r + (".kr" if w["fr"]["mode"] == "GROUPS" else ".k")
    return "(-" + base + ")" if w["desc"] else base


def lagpos(w, r):
    return "(-" + r + ".id)" if w["desc"] else r + ".id"


def lo_pred(st, P1, P2):
    k, a = st
    if k == "UP":
        return "TRUE"
    if k == "P":
        return P2 + " >= " + P1 + " - " + str(a)
    if k == "C":
        return P2 + " >= " + P1
    return P2 + " >= " + P1 + " + " + str(a)


def hi_pred(en, P1, P2):
    k, b = en
    if k == "UF":
        return "TRUE"
    if k == "P":
        return P2 + " <= " + P1 + " - " + str(b)
    if k == "C":
        return P2 + " <= " + P1
    return P2 + " <= " + P1 + " + " + str(b)


def excl_pred(excl, unique, P1, P2):
    if excl == "CURRENT ROW":
        return "b2.id <> b1.id"
    if excl == "GROUP":
        return "b2.id <> b1.id" if unique else P2 + " <> " + P1
    if excl == "TIES":
        return "TRUE" if unique else "(" + P2 + " <> " + P1 + " OR b2.id = b1.id)"
    return "TRUE"


def gen_spec(rng, T, kinds):
    fn = rng.choice(kinds)
    spec = {"fn": fn, "n": None, "d": None, "treat": "IGNORE NULLS"}
    if fn in ("lag", "lead"):
        spec["n"] = rng.choice([None, None, 1, 2, 3, 0, -1, -2, 5, 130, "col", "col", 2147483647, INT_MIN])
        if spec["n"] is not None and T is not None and rng.random() < 0.4:
            spec["d"] = rng.choice(TYPEINFO[T][1] + ["{r}.x"])
    elif fn == "nth_value":
        spec["n"] = rng.choice([1, 1, 2, 3, 4, 7, 130, "col", "col", 2147483647])
    return spec


def render_call(spec, e_tmpl, W, r="b1"):
    e = e_tmpl.replace("{r}", r)
    args = [e]
    n = spec["n"]
    if spec["fn"] in ("lag", "lead"):
        if n is not None:
            args.append(r + ".off" if n == "col" else nlit(n))
            if spec["d"] is not None:
                args.append(spec["d"].replace("{r}", r))
    elif spec["fn"] == "nth_value":
        args.append("abs(" + r + ".off) + 1" if n == "col" else nlit(n))
    ts = (" " + spec["treat"]) if spec["treat"] else ""
    return spec["fn"] + "(" + ", ".join(args) + ")" + ts + " OVER (" + W + ")"


def sub(e_tmpl, conds, order_expr, direction, k):
    e2 = e_tmpl.replace("{r}", "b2")
    cs = conds + ["(" + e2 + ") IS NOT NULL"]
    return ("(SELECT " + e2 + " FROM t b2 WHERE " + " AND ".join(cs) + " ORDER BY " + order_expr + " " +
            direction + ", b2.id OFFSET " + str(k) + " LIMIT 1)")


def check_expr(spec, e_tmpl, w, filt):
    e1 = "(" + e_tmpl.replace("{r}", "b1") + ")"
    base = ["b2.gk = b1.gk" if w["part"] else "TRUE"]
    if filt:
        base.append("(" + filt.replace("{r}", "b2") + ")")
    fn = spec["fn"]
    n = spec["n"]
    if fn in ("lag", "lead"):
        P1, P2 = lagpos(w, "b1"), lagpos(w, "b2")
        d1 = spec["d"].replace("{r}", "b1") if spec["d"] is not None else None

        def X(m):
            back = m > 0
            conds = base + [P2 + (" < " if back else " > ") + P1]
            s = sub(e_tmpl, conds, P2, "DESC" if back else "ASC", abs(m) - 1)
            if d1 is not None:
                s = "COALESCE(" + s + ", " + d1 + ")"
            return s
        sign = 1 if fn == "lag" else -1
        if n == "col":
            whens = " ".join("WHEN " + nlit(v) + " THEN " + X(sign * v) for v in [-3, -2, -1, 1, 2, 3])
            return ("CASE WHEN b1.off IS NULL THEN NULL WHEN b1.off = 0 THEN " + e1 +
                    " ELSE CASE b1.off " + whens + " END END")
        nn = 1 if n is None else n
        m = sign * nn
        if m == 0:
            return e1
        return X(m)
    P1, P2 = pos(w, "b1"), pos(w, "b2")
    fr = w["fr"]
    conds = base + [lo_pred(fr["st"], P1, P2), hi_pred(fr["en"], P1, P2),
                    excl_pred(fr["excl"], w["okey"] == "id", P1, P2)]
    if fn == "first_value":
        return sub(e_tmpl, conds, P2, "ASC", 0)
    if fn == "last_value":
        return sub(e_tmpl, conds, P2, "DESC", 0)
    if n == "col":
        whens = " ".join("WHEN " + str(j) + " THEN " + sub(e_tmpl, conds, P2, "ASC", j - 1) for j in [1, 2, 3, 4])
        return "CASE abs(b1.off) + 1 " + whens + " END"
    return sub(e_tmpl, conds, P2, "ASC", n - 1)


def uwin(rng, part, desc, modes):
    mode = rng.choice(modes)
    return {"part": part, "desc": desc, "okey": "id", "fr": gen_frame(rng, mode)}


def symdiff(q1, q2):
    return ("WITH q1 AS MATERIALIZED (" + q1 + "), q2 AS MATERIALIZED (" + q2 + ") "
            "(SELECT * FROM q1 EXCEPT ALL SELECT * FROM q2) UNION ALL (SELECT * FROM q2 EXCEPT ALL SELECT * FROM q1)")


ALLK = ["lag", "lead", "first_value", "last_value", "nth_value"]


def corr_view(rng, T):
    filt = rng.choice(FILTERS) if rng.random() < 0.3 else None
    modes = [None, "RANGE"] if filt else [None, "ROWS", "ROWS", "GROUPS", "RANGE"]
    c1, c2 = [], []
    for i in range(rng.randint(2, 3)):
        w = uwin(rng, rng.random() < 0.7, rng.random() < 0.3, modes)
        e = arg_tmpl(rng, T)
        spec = gen_spec(rng, T, ALLK)
        c1.append(render_call(spec, e, win_sql(w)) + " AS a" + str(i))
        c2.append(check_expr(spec, e, w, filt) + " AS a" + str(i))
    wh = (" WHERE " + filt.replace("{r}", "b1")) if filt else ""
    q1 = "SELECT b1.id, " + ", ".join(c1) + " FROM t b1" + wh
    q2 = "SELECT b1.id, " + ", ".join(c2) + " FROM t b1" + wh
    return symdiff(q1, q2)


def peer_view(rng):
    c1, c2 = [], []
    for i in range(rng.randint(2, 3)):
        mode = rng.choice([None, "GROUPS", "RANGE", "RANGE"])
        w = {"part": True, "desc": rng.random() < 0.35, "okey": "k", "fr": gen_frame(rng, mode)}
        e = peer_arg(rng)
        spec = gen_spec(rng, None, ["first_value", "last_value", "nth_value"])
        c1.append(render_call(spec, e, win_sql(w)) + " AS a" + str(i))
        c2.append(check_expr(spec, e, w, None) + " AS a" + str(i))
    q1 = "SELECT b1.id, " + ", ".join(c1) + " FROM t b1"
    q2 = "SELECT b1.id, " + ", ".join(c2) + " FROM t b1"
    return symdiff(q1, q2)


def noorder_view(rng, T):
    e = arg_tmpl(rng, T)
    part = rng.random() < 0.8
    order = part and rng.random() < 0.5
    frames = [("", "whole"), ("ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING", "whole"),
              ("RANGE BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING", "whole"),
              ("RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW", "whole"),
              ("RANGE BETWEEN CURRENT ROW AND CURRENT ROW", "whole")]
    if order:
        frames += [("GROUPS BETWEEN CURRENT ROW AND CURRENT ROW", "whole"),
                   ("GROUPS BETWEEN 1 PRECEDING AND 2 FOLLOWING", "whole"),
                   ("RANGE BETWEEN 1 PRECEDING AND 1 FOLLOWING", "whole"),
                   ("GROUPS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING", "empty"),
                   ("GROUPS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING", "empty"),
                   ("RANGE BETWEEN 2 FOLLOWING AND 5 FOLLOWING", "empty"),
                   ("RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING", "empty")]
    calls, viols = [], []
    for i in range(3):
        fc, kind = rng.choice(frames)
        excl = rng.choice(["", "NO OTHERS", "CURRENT ROW", "GROUP", "TIES", "TIES"]) if fc else ""
        W = ("PARTITION BY b1.g" if part else "") + (" ORDER BY b1.gk" if order else "")
        if fc:
            W += " " + fc + ((" EXCLUDE " + excl) if excl else "")
        W = W.strip()
        fn = rng.choice(["first_value", "last_value", "nth_value"])
        n = rng.choice([1, 2, 3, 129]) if fn == "nth_value" else 1
        spec = {"fn": fn, "n": n if fn == "nth_value" else None, "d": None, "treat": "IGNORE NULLS"}
        calls.append(render_call(spec, e, W) + " AS w" + str(i))
        cur = "(CASE WHEN s.ev IS NULL THEN 0 ELSE 1 END)"
        if kind == "empty" or excl == "GROUP":
            cnt = "0"
        elif excl == "CURRENT ROW":
            cnt = "(pc.cnt - " + cur + ")"
        elif excl == "TIES":
            cnt = None
        else:
            cnt = "pc.cnt"
        wv = "s.w" + str(i)
        if cnt is None:
            viols.append(wv + " IS DISTINCT FROM s.ev" if n == 1 else wv + " IS NOT NULL")
        else:
            viols.append("((" + wv + " IS NULL) <> (" + cnt + " < " + str(n) + "))")
    e1 = e.replace("{r}", "b1")
    e2 = e.replace("{r}", "b2")
    if part:
        pcj = "JOIN (SELECT b2.gk, count(" + e2 + ") AS cnt FROM t b2 GROUP BY b2.gk) pc ON pc.gk = s.gk"
    else:
        pcj = "CROSS JOIN (SELECT count(" + e2 + ") AS cnt FROM t b2) pc"
    return ("SELECT s.id FROM (SELECT b1.id, b1.gk, (" + e1 + ") AS ev, " + ", ".join(calls) +
            " FROM t b1) s " + pcj + " WHERE " + " OR ".join(viols))


def mirror_view(rng, T):
    part = rng.random() < 0.7
    w1 = uwin(rng, part, False, ["ROWS", "ROWS", "GROUPS", "RANGE"])
    w2 = {"part": part, "desc": True, "okey": "id", "fr": mirror_frame(w1["fr"])}
    filt = rng.choice(FILTERS) if rng.random() < 0.3 else None
    W1, W2 = win_sql(w1), win_sql(w2)
    c1, c2 = [], []
    for i in range(rng.randint(2, 3)):
        e = arg_tmpl(rng, T)
        kind = rng.choice(["fl", "lf", "ll", "neg", "nth1"])
        if kind in ("fl", "lf"):
            a = {"fn": "first_value", "n": None, "d": None, "treat": "IGNORE NULLS"}
            b = {"fn": "last_value", "n": None, "d": None, "treat": "IGNORE NULLS"}
            if kind == "lf":
                a, b = dict(b), dict(a)
            x1, x2 = render_call(a, e, W1), render_call(b, e, W2)
        elif kind == "ll":
            a = gen_spec(rng, T, ["lag"])
            b = dict(a)
            b["fn"] = "lead"
            x1, x2 = render_call(a, e, W1), render_call(b, e, W2)
        elif kind == "neg":
            n = rng.choice([1, 2, 3, 5, 130, 2147483647])
            d = rng.choice([None] + TYPEINFO[T][1])
            a = {"fn": "lag", "n": n, "d": d, "treat": "IGNORE NULLS"}
            b = {"fn": "lead", "n": -n, "d": d, "treat": "IGNORE NULLS"}
            x1, x2 = render_call(a, e, W1), render_call(b, e, W1)
        else:
            a = {"fn": "nth_value", "n": 1, "d": None, "treat": "IGNORE NULLS"}
            b = {"fn": "first_value", "n": None, "d": None, "treat": "IGNORE NULLS"}
            x1, x2 = render_call(a, e, W1), render_call(b, e, W1)
        c1.append(x1 + " AS a" + str(i))
        c2.append(x2 + " AS a" + str(i))
    wh = (" WHERE " + filt.replace("{r}", "b1")) if filt else ""
    return symdiff("SELECT b1.id, " + ", ".join(c1) + " FROM t b1" + wh,
                   "SELECT b1.id, " + ", ".join(c2) + " FROM t b1" + wh)


def lateral_view(rng, T):
    w = uwin(rng, rng.random() < 0.6, rng.random() < 0.3, [None, "ROWS", "GROUPS", "RANGE"])
    e = rng.choice(["CASE WHEN {r}.y > o.k THEN {r}.x END",
                    "CASE WHEN o.k IS NULL THEN {r}.x WHEN {r}.y > o.k THEN {r}.x END",
                    "CASE WHEN ({r}.id + o.oid) % 3 = 0 THEN NULL ELSE {r}.x END",
                    "CASE WHEN {r}.k < o.k THEN NULL ELSE {r}.x END"])
    spec = gen_spec(rng, T, ALLK)
    useg = rng.random() < 0.3
    q1 = ("SELECT o.oid, s.id, s.v FROM o CROSS JOIN LATERAL (SELECT b1.id, " + render_call(spec, e, win_sql(w)) +
          " AS v FROM t b1" + (" WHERE b1.g = o.g" if useg else "") + ") s")
    q2 = ("SELECT o.oid, b1.id, " + render_call(spec, e, win_sql(w, extra_part="o.oid")) +
          " AS v FROM o JOIN t b1 ON " + ("b1.g = o.g" if useg else "TRUE"))
    return symdiff(q1, q2)


def runcond_view(rng):
    K = rng.randint(1, 6)
    col = rng.choice(["c", "rnum"])
    op = rng.choice(["<=", "<"])
    extra = rng.choice(["", " AND g IS NOT NULL", " AND v1 IS NOT NULL"])
    q1 = "SELECT id, v1, v2, v3 FROM vm WHERE " + col + " " + op + " " + str(K) + extra
    q2 = "SELECT id, v1, v2, v3 FROM vm WHERE (" + col + " + 0) " + op + " " + str(K) + extra
    return symdiff(q1, q2)


def gen_pred(rng, p, extra, C, E, gv, K):
    n = str(rng.randint(0, 50))
    c = [p + "v1 IS NULL", p + "v1 IS NOT NULL AND " + p + "v2 IS NULL", p + "v1 IS DISTINCT FROM " + p + "v2",
         p + "v1 IS NOT DISTINCT FROM " + p + "x", "COALESCE(" + p + "v1, " + p + "v2, " + C + ") > " + C,
         p + "v2 IN (SELECT tt.x FROM t tt WHERE tt.y < " + n + ")",
         p + "v1 NOT IN (SELECT tt.x FROM t tt WHERE tt.g = " + gv + " AND tt.x IS NOT NULL)",
         "NOT EXISTS (SELECT 1 FROM t tt WHERE tt.x = " + p + "v1 AND tt.id < " + p + "id)",
         "CASE WHEN " + p + "v1 IS NULL THEN " + p + "y ELSE " + p + "g END > " + n,
         p + "g = " + gv + " OR " + p + "v2 IS NULL", p + "v1 >= " + E, "NOT (" + p + "v2 < " + C + ")"]
    if extra:
        c += ["NOT (" + p + "v1 = " + p + "v3)", "(" + p + "v3 < " + C + ") IS NOT TRUE", p + "c <= " + str(K),
              p + "rnum > " + str(K) + " AND " + p + "v1 IS DISTINCT FROM " + p + "x",
              p + "c <= " + str(K) + " AND " + p + "v1 IS NOT NULL"]
    a = rng.choice(c)
    if rng.random() < 0.35:
        a = "(" + a + ") " + rng.choice(["AND", "OR"]) + " (" + rng.choice(c) + ")"
    return a


def generate(rng):
    T = rng.choices([t for t, _ in TYPE_WEIGHTS], [w for _, w in TYPE_WEIGHTS])[0]
    xval, defs, consts = TYPEINFO[T]
    edges = list(EDGES.get(T, ()))
    mode = rng.choices(["empty", "small", "medium", "big"], [0.07, 0.33, 0.4, 0.2])[0]
    gpool = [-3, 0, 1, 2, 5, 7, 100, None]
    rng.shuffle(gpool)
    if mode == "empty":
        nparts = 0
    elif mode == "small":
        nparts = rng.randint(1, 4)
    elif mode == "medium":
        nparts = rng.randint(2, 5)
    else:
        nparts = rng.randint(2, 3)
    gvals = gpool[:max(nparts, 1)]
    setup = ["CREATE TABLE t (id int PRIMARY KEY, g int, k int NOT NULL, y int, off int, x " + T +
             ", gk int, rn int, rna int, kr int)",
             "CREATE TABLE u (k int PRIMARY KEY, v int)",
             "CREATE TABLE o (oid int PRIMARY KEY, g int, k int)"]
    interleave = rng.random() < 0.3
    step = rng.randint(1, 3)
    total = 0
    cap = {"empty": 0, "small": 120, "medium": 1600, "big": 4000}[mode]
    for pidx in range(nparts):
        if mode == "small":
            size = rng.randint(0, 30)
        elif mode == "medium":
            size = rng.choice([0, 1, 5, 60, 127, 128, 129, 200, 257, 300, 520, 700])
        else:
            size = rng.randint(700, 1800)
        size = min(size, cap - total)
        if size <= 0:
            continue
        total += size
        gv = gvals[pidx]
        gsql = "NULL" if gv is None else str(gv)
        if interleave:
            idexpr = "i * " + str(nparts) + " + " + str(pidx)
        else:
            idexpr = str(pidx * 100000) + " + i * " + str(step)
        kdiv = rng.choice([1, 2, 3, 7, 50])
        km = rng.choice([3, 5, 17, 1000])
        yn = rng.choice([3, 4, 7, 1000])
        setup.append("INSERT INTO t (id, g, k, y, off, x) SELECT " + idexpr + ", " + gsql + ", ((i / " + str(kdiv) +
                     ") % " + str(km) + "), CASE WHEN i % " + str(yn) + " = 0 THEN NULL ELSE (i * 13) % 50 END, "
                     "CASE WHEN i % 11 = 0 THEN NULL ELSE (i % 7) - 3 END, CASE WHEN " + null_pat(rng, size) +
                     " THEN NULL ELSE " + xval + " END FROM generate_series(1, " + str(size) + ") i")
    if mode != "empty":
        rows = []
        pick = rng.sample(edges, min(len(edges), rng.randint(1, 4))) if edges else []
        vals = ["(" + l + ")::" + T for l in pick] + ["NULL"]
        if rng.random() < 0.5 and pick:
            vals.append("(" + pick[0] + ")::" + T)
        for j, v in enumerate(vals):
            gv = rng.choice(gvals)
            rows.append("(" + str(900000 + j) + ", " + ("NULL" if gv is None else str(gv)) + ", " + str(j % 3) +
                        ", " + str((j * 7) % 50) + ", " + str((j % 7) - 3) + ", " + v + ")")
        setup.append("INSERT INTO t (id, g, k, y, off, x) VALUES " + ", ".join(rows))
    setup.append("UPDATE t SET gk = COALESCE(t.g, -999999), rn = s.rn, rna = s.rna, kr = s.kr FROM "
                 "(SELECT id, row_number() OVER (PARTITION BY g ORDER BY id) AS rn, row_number() OVER (ORDER BY id) AS rna, "
                 "dense_rank() OVER (PARTITION BY g ORDER BY k) AS kr FROM t) s WHERE s.id = t.id")
    setup += ["CREATE INDEX t_gr ON t (gk, rn)", "CREATE INDEX t_gi ON t (gk, id)", "CREATE INDEX t_gkr ON t (gk, kr)",
              "CREATE INDEX t_ra ON t (rna)"]
    setup.append("INSERT INTO u SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i * 2 END FROM generate_series(0, 49, " +
                 str(rng.randint(1, 3)) + ") i")
    orows = []
    for j in range(1, rng.randint(2, 5) + 1):
        gv = rng.choice(gvals)
        kk = "NULL" if rng.random() < 0.2 else str(rng.randint(0, 50))
        orows.append("(" + str(j) + ", " + ("NULL" if gv is None else str(gv)) + ", " + kk + ")")
    setup.append("INSERT INTO o VALUES " + ", ".join(orows))
    setup += ["ANALYZE t", "ANALYZE u", "ANALYZE o"]

    # main view (hidden window functions; deterministic: every ordering ends in unique id)
    allm = [None, "ROWS", "ROWS", "GROUPS", "RANGE"]

    def vm_call(spec_kinds, base_default=False):
        if base_default:
            w = {"part": True, "desc": False, "okey": "id", "fr": gen_frame(rng, None)}
        else:
            w = uwin(rng, rng.random() < 0.7, rng.random() < 0.3, allm)
        e = arg_tmpl(rng, T, main=True)
        spec = gen_spec(rng, T, spec_kinds)
        return spec, e, win_sql(w)
    s1, e1, W1 = vm_call(ALLK, rng.random() < 0.6)
    s2, e2, W2 = vm_call(ALLK)
    if rng.random() < 0.25:
        s2["treat"] = rng.choice(["RESPECT NULLS", ""])
    r3 = rng.random()
    if r3 < 0.4:
        s3, e3, W3 = dict(s1), e1, W1
    elif r3 < 0.6:
        s3, e3, W3 = dict(s1), e1, W1
        s3["treat"] = rng.choice(["RESPECT NULLS", ""])
    else:
        s3, e3, W3 = vm_call(ALLK)
    vfilt = ""
    if rng.random() < 0.3:
        vfilt = " WHERE " + rng.choice(["b1.y IS DISTINCT FROM 3", "b1.k <> 1", "NOT (b1.off = 0)",
                                        "b1.x IS NOT NULL OR b1.y > 10", "uu.v IS NULL OR b1.g IS NULL"])
    setup.append("CREATE VIEW vm AS SELECT b1.id, b1.g, b1.k, b1.y, b1.off, b1.x, uu.v AS uv, " +
                 render_call(s1, e1, W1) + " AS v1, " + render_call(s2, e2, W2) + " AS v2, " +
                 render_call(s3, e3, W3) + " AS v3, count(*) OVER (PARTITION BY b1.g ORDER BY b1.id) AS c, "
                 "row_number() OVER (PARTITION BY b1.g ORDER BY b1.id) AS rnum FROM t b1 LEFT JOIN u uu ON uu.k = b1.y" + vfilt)
    t1, a1, X1 = vm_call(ALLK)
    t2, a2, X2 = vm_call(ALLK)
    a1 = a1.replace("uu.v", "b1.y")
    a2 = a2.replace("uu.v", "b1.y")
    setup.append("CREATE VIEW vm2 AS SELECT b1.id, b1.g, b1.x, b1.y, " + render_call(t1, a1, X1) + " AS v1, " +
                 render_call(t2, a2, X2) + " AS v2 FROM t b1")

    gvs = [str(g) for g in gvals if g is not None] or ["1"]
    gv = rng.choice(gvs)
    C = rng.choice(consts)
    E = ("(" + rng.choice(edges) + ")::" + T) if edges else C
    K = rng.randint(1, 6)
    qs = []
    qs.append("SELECT vm.id, vm.g, vm.x, vm.v1, vm.v2, vm.v3 FROM vm WHERE " + gen_pred(rng, "vm.", True, C, E, gv, K))
    second = rng.choice(["vm2", "join", "group", "vm"])
    if second == "vm2":
        qs.append("SELECT vm2.id, vm2.v1, vm2.v2 FROM vm2 WHERE " + gen_pred(rng, "vm2.", False, C, E, gv, K))
    elif second == "join":
        p2 = rng.choice(["vm2.v1 IS NULL", "vm2.v1 IS DISTINCT FROM vm.v1", "vm2.v2 IS NOT DISTINCT FROM vm.x",
                         "vm2.v2 > " + C])
        qs.append("SELECT vm.id, vm.v1, vm2.v1 AS w1, vm2.v2 AS w2 FROM vm JOIN vm2 ON vm2.id = vm.id WHERE (" +
                  gen_pred(rng, "vm.", True, C, E, gv, K) + ") " + rng.choice(["AND", "OR"]) + " (" + p2 + ")")
    elif second == "group":
        qs.append("SELECT vm.g, count(*) AS n, count(vm.v1) AS n1, count(DISTINCT vm.v2) AS n2 FROM vm WHERE " +
                  gen_pred(rng, "vm.", True, C, E, gv, K) + " GROUP BY vm.g")
    else:
        qs.append("SELECT vm.id, vm.v2, vm.c FROM vm WHERE " + gen_pred(rng, "vm.", True, C, E, gv, K))
    qs.append("SELECT vm2.id, vm2.g, vm2.v1, vm2.v2 FROM vm2 WHERE " + gen_pred(rng, "vm2.", False, C, E, gv, K))

    avail = ["corr", "corr", "corr", "peer", "noorder", "noorder", "mirror", "mirror", "lateral", "lateral", "runcond"]
    if mode == "big":
        avail = [a for a in avail if a not in ("corr", "peer")]
    nchk = rng.randint(2, 3)
    for ci in range(nchk):
        kind = rng.choice(avail)
        if kind == "corr":
            body = corr_view(rng, T)
        elif kind == "peer":
            body = peer_view(rng)
        elif kind == "noorder":
            body = noorder_view(rng, T)
        elif kind == "mirror":
            body = mirror_view(rng, T)
        elif kind == "lateral":
            body = lateral_view(rng, T)
        else:
            body = runcond_view(rng)
        vname = "chk" + str(ci)
        setup.append("CREATE VIEW " + vname + " AS " + body)
        qs.append({"sql": "SELECT * FROM " + vname, "expect_empty": True})
    return {"setup": setup, "queries": qs}

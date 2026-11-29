import random

META = {
    "name": "hunt_pg3_prepunion_r2",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "In PG19 prepunion.c short-circuits dummy set-op inputs. EXCEPT ALL with a dummy right side becomes a one-child "
        "Append with NIL pathkeys. A dummy INTERSECT or EXCEPT, or a UNION whose children are all dummy, becomes a dummy "
        "upper rel, and a UNION with a single surviving child estimates groups on that child. Each such result is then "
        "re-projected by recurse_set_operations through apply_projection_to_path / create_projection_path when the parent "
        "set op has different colTypes or colCollations (int vs bigint, text vs varchar or char(3), implicit or explicit "
        "COLLATE \"C\"). The same projection applies when the child is used as a presorted input to MergeAppend+Unique "
        "or a sorted SetOp (via try_sorted, setop_pathkeys and incremental sort over indexed leaves with "
        "ORDER BY/DISTINCT/GROUP BY), and when INTERSECT swaps its inputs. Expected failures: the varno-0 tlist or "
        "pathkeys no longer match after projection, or a child sorted under the wrong collation or type gets merged. "
        "Symptoms would be duplicates, missing rows, wrong multiplicities for ALL ops, 'variable not found in subplan "
        "target list', 'could not find pathkey item', or assertion failures. The leaf tlists also use bare constants, "
        "unknown literals and bpchar values coerced to text (hack_constants plus coerce_to_common_type)."
    ),
    "preconditions": (
        "The set-op trees are non-flattenable: UNION, INTERSECT [ALL], EXCEPT [ALL], plus UNION ALL with mixed column "
        "types or collations and nested under other set ops. Leaves can be dummy (WHERE false, NULL::boolean, or a "
        "fully pruned partitioned table), empty tables, VALUES, constant-only, DISTINCT/GROUP BY/ORDER BY/window, "
        "nested set-op subqueries, or LEFT/FULL joins. Indexed 2000-5000 row tables provide presorted and partial "
        "paths. The set ops appear in FROM, LATERAL, EXISTS, IN, scalar subqueries, CTEs and recursive CTEs, with "
        "WHERE predicates on the set-op outputs. Plan-independent self-checks compare the result with per-leaf "
        "multiplicity arithmetic computed without set-op code, and check that non-ALL results contain no duplicates."
    ),
    "description": "nested typed/collated/dummy set-op trees vs multiplicity-arithmetic reference (prepunion)",
}

COLS = "(a int, b text, c numeric(12,2), d bigint, v varchar(3), s text COLLATE \"C\", f boolean, h char(3))"
KIND_POOL = ["I", "I", "T", "T", "H", "N", "B"]
COLMAP = {"I": "a", "T": "b", "H": "h", "N": "c", "B": "f"}


def _e(key, fb):
    try:
        v = EDGES.get(key)
    except Exception:
        v = None
    if not v:
        return list(fb)
    return list(v)


def balanced(sql):
    depth = 0
    inq = False
    for ch in sql:
        if ch == "'":
            inq = not inq
        elif not inq:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    return False
    return depth == 0 and not inq


def const_for(rng, kd, typed, ed):
    if kd == "I":
        return rng.choice(["3", "0", "NULL::int", "7::bigint", "11", f"CAST({rng.choice(ed['I'])} AS int)"])
    if kd == "T":
        opts = ["'k3'::text", "'ab'::varchar(3)", "NULL::text", "'k12'::text", f"CAST({rng.choice(ed['T'])} AS text)"]
        if not typed:
            opts += ["'k3'", "NULL", "'ab'"]
        return rng.choice(opts)
    if kd == "H":
        opts = ["'ab '::char(3)", "NULL::char(3)", "'b'::text", "'b '::text", "'cd'::char(3)"]
        if not typed:
            opts += ["'b'"]
        return rng.choice(opts)
    if kd == "N":
        return rng.choice(["1.25", "NULL::numeric", "2.50::numeric(12,2)", "0.00",
                           f"CAST({rng.choice(ed['N'])} AS numeric(12,2))"])
    return rng.choice(["true", "false", "NULL::boolean"])


def expr_for(rng, kd, al, typed, ed):
    if rng.random() < 0.12:
        return const_for(rng, kd, typed, ed)
    if kd == "I":
        return rng.choice([f"{al}.a", f"{al}.a", f"{al}.d", f"({al}.a % 7)", f"{al}.a::bigint",
                           f"COALESCE({al}.a, 0)", f"CASE WHEN {al}.f THEN {al}.a END", f"({al}.d % 9)",
                           f"length({al}.b)", f"({al}.a / 4)"])
    if kd == "T":
        return rng.choice([f"{al}.b", f"{al}.b", f"{al}.v", f"{al}.s", f'{al}.b COLLATE "C"', f"lower({al}.b)",
                           f"substr({al}.s, 1, 2)", f"{al}.v::text", f"COALESCE({al}.v, 'zz')"])
    if kd == "H":
        return rng.choice([f"{al}.h", f"{al}.h", f"{al}.b", f"rtrim({al}.b)", f"COALESCE({al}.h, 'zz')",
                           f'{al}.h COLLATE "C"'])
    if kd == "N":
        return rng.choice([f"{al}.c", f"{al}.c", f"({al}.a % 100)::numeric(12,2)", f"round({al}.c, 2)",
                           f"COALESCE({al}.c, 0.00)", f"({al}.d % 50)::numeric(12,2)"])
    return rng.choice([f"{al}.f", f"({al}.a > 10)", f"({al}.b IS NULL)", f"NOT {al}.f", f"({al}.v = 'ab')"])


def agg_for(rng, kd, al):
    if kd == "I":
        return rng.choice(["count(*)::int", f"count({al}.a)::int", f"max({al}.a)"])
    if kd == "T":
        return rng.choice([f"min({al}.b)", f"max({al}.v)"])
    if kd == "H":
        return f"min({al}.h)"
    if kd == "N":
        return f"sum({al}.c)"
    return f"bool_and({al}.f)"


def win_for(rng, kd, al):
    if kd == "I":
        return f"(count(*) OVER (PARTITION BY {al}.b))::int"
    if kd == "T":
        return f"min({al}.b) OVER (PARTITION BY {al}.a)"
    if kd == "H":
        return f"max({al}.h) OVER (PARTITION BY {al}.a)"
    if kd == "N":
        return f"sum({al}.c) OVER (PARTITION BY {al}.a)"
    return f"bool_or({al}.f) OVER (PARTITION BY {al}.v)"


def leaf_pred(rng, al, ed):
    k = rng.randint(0, 45)
    opts = [
        f"{al}.a > {k}", f"{al}.a IS NULL", f"{al}.a IS NOT NULL", f"{al}.b IS NOT DISTINCT FROM 'k{k % 30}'",
        f"COALESCE({al}.a, -1) < {k}", f"{al}.a IN (SELECT t4.a FROM t4)",
        f"NOT EXISTS (SELECT 1 FROM t3 zz WHERE zz.a = {al}.a)", f"{al}.c >= {k}.25",
        f"{al}.d <> {rng.choice(ed['BI'])}", f"{al}.v IS DISTINCT FROM 'ab'", f"{al}.f IS NOT TRUE", f"{al}.f",
        f"{al}.a NOT IN (SELECT t3.a FROM t3 WHERE t3.a IS NOT NULL)", f"{al}.s < 'k{k % 25}'",
        f"CASE WHEN {al}.a > {k} THEN {al}.f ELSE NOT {al}.f END", f"{al}.a = {rng.choice(ed['I'])}",
        f"{al}.a % 3 = {k % 3}", f"{al}.b LIKE 'k1%'", f"{al}.c IS NULL OR {al}.c > {k}",
        f"{al}.h = 'b'", f"{al}.h IS DISTINCT FROM 'ab'",
    ]
    p = rng.choice(opts)
    if rng.random() < 0.3:
        p = f"({p}) {rng.choice(['AND', 'OR'])} ({rng.choice(opts)})"
    return p


def corr_pred(rng, al):
    return rng.choice([f"{al}.a = o.a", f"{al}.b IS NOT DISTINCT FROM o.b", f"{al}.a < o.a",
                       f"({al}.v = o.v OR o.v IS NULL)"])


def outer_pred(rng, s, kinds, ed):
    def one():
        j = rng.randrange(len(kinds))
        kd = kinds[j]
        c = f"{s}.c{j + 1}"
        k = rng.randint(0, 40)
        if kd == "I":
            opts = [f"{c} > {k}", f"{c} IS NULL", f"COALESCE({c}, -1) <> {k}", f"{c} IN (SELECT t4.a FROM t4)",
                    f"{c} NOT IN (SELECT t2.a FROM t2 WHERE t2.a IS NOT NULL AND t2.a > {k})",
                    f"{c} BETWEEN {k} AND {k + 10}", f"{c} = {rng.choice(ed['I'])}", f"{c} IS DISTINCT FROM {k}",
                    f"{c} < {rng.choice(ed['BI'])}"]
        elif kd == "T":
            opts = [f"{c} < 'k{k}'", f"{c} IS NOT NULL", f"{c} LIKE 'k1%'", f"{c} IS DISTINCT FROM 'ab'",
                    f"COALESCE({c}, 'zz') > 'b'", f"{c} IN ('ab', 'k3', 'cd', 'k12')"]
        elif kd == "H":
            opts = [f"{c} = 'b'", f"{c} IS NULL", f"{c} < 'c'", f"length({c}) = 1", f"{c} IS DISTINCT FROM 'ab'",
                    f"COALESCE({c}, 'zz') > 'b'"]
        elif kd == "N":
            opts = [f"{c} > {k}.50", f"{c} IS NULL", f"{c} = {rng.choice(ed['N'])}",
                    f"COALESCE({c}, 0) BETWEEN 1 AND {k + 5}", f"{c} IS DISTINCT FROM 2.50"]
        else:
            opts = [c, f"NOT {c}", f"{c} IS NOT TRUE", f"{c} IS NULL", f"{c} IS DISTINCT FROM false"]
        return rng.choice(opts)
    p = one()
    if rng.random() < 0.35:
        p = f"({p}) {rng.choice(['AND', 'OR'])} ({one()})"
    if rng.random() < 0.15:
        p = f"NOT ({p})"
    return p


def sel(exprs):
    return ", ".join(f"{e} AS c{j + 1}" for j, e in enumerate(exprs))


def gen_leaf(rng, kinds, ctx, leftmost):
    ed = ctx["ed"]
    k = len(kinds)
    forms = ["plain", "plain", "plain", "distinct", "group", "agg", "order", "order", "values", "const", "window"]
    if ctx["nest"]:
        forms += ["nested", "nested"]
    if ctx["limit"]:
        forms += ["limit", "limit"]
    form = rng.choice(forms)
    cols = ", ".join(f"c{j + 1}" for j in range(k))
    dummy = rng.random() < ctx["dummy"]
    if form == "values":
        rows = ["(" + ", ".join(const_for(rng, kd, True, ed) for kd in kinds) + ")"
                for _ in range(rng.randint(1, 3))]
        vals = "VALUES " + ", ".join(rows)
        if leftmost or rng.random() < 0.5:
            s = f"SELECT * FROM ({vals}) vv({cols})"
            if dummy:
                s += " WHERE false"
            return s
        return vals
    if form == "const":
        s = "SELECT " + sel([const_for(rng, kd, False, ed) for kd in kinds])
        if dummy:
            s += rng.choice([" WHERE false", " WHERE NULL::boolean"])
        return s
    if form == "nested":
        sub = []
        sctx = dict(ctx, nest=False, limit=False)
        node = gen_node(rng, rng.randint(1, 2), kinds, sctx, sub, True)
        s = f"SELECT * FROM {tree_sql(node, sub)} z"
        if dummy:
            s += " WHERE false"
        elif rng.random() < 0.5:
            s += f" WHERE {outer_pred(rng, 'z', kinds, ed)}"
        return s
    t = rng.choice(["t1", "t1", "t2", "t2", "t3", "t4", "tp"])
    frm = f"{t} x"
    als = ["x"]
    if rng.random() < 0.25:
        yt = rng.choice(["t2", "t3", "t4"])
        jt = rng.choice(["LEFT", "LEFT", "INNER", "FULL"])
        on = rng.choice(["x.a = y.a", "x.b = y.b"])
        frm += f" {jt} JOIN {yt} y ON {on}"
        als.append("y")
    typed = form not in ("plain",)
    exprs = [expr_for(rng, kd, rng.choice(als), typed, ed) for kd in kinds]
    preds = []
    if rng.random() < 0.75:
        preds.append(leaf_pred(rng, rng.choice(als), ed))
    if ctx["corr"]:
        preds.append(corr_pred(rng, "x"))
    if dummy:
        if t == "tp" and rng.random() < 0.6:
            preds.append("x.a = 1000 AND x.a < 0")
        else:
            preds.append(rng.choice(["false", "1 = 0", "NULL::boolean"]))
    where = (" WHERE " + " AND ".join(f"({p})" for p in preds)) if preds else ""
    pos = ", ".join(str(j + 1) for j in range(k))
    if form == "agg":
        p = rng.randrange(k)
        exprs[p] = agg_for(rng, kinds[p], rng.choice(als))
        others = [str(j + 1) for j in range(k) if j != p]
        s = f"SELECT {sel(exprs)} FROM {frm}{where}"
        if others:
            s += " GROUP BY " + ", ".join(others)
        if rng.random() < 0.3:
            s += " HAVING count(*) > 1"
        return s
    if form == "window":
        p = rng.randrange(k)
        exprs[p] = win_for(rng, kinds[p], rng.choice(als))
        return f"SELECT {sel(exprs)} FROM {frm}{where}"
    s = f"SELECT {'DISTINCT ' if form == 'distinct' else ''}{sel(exprs)} FROM {frm}{where}"
    if form == "group":
        s += f" GROUP BY {pos}"
        if rng.random() < 0.3:
            s += " HAVING count(*) > 1"
    if form in ("order", "limit"):
        s += " ORDER BY " + ", ".join(
            f"{j + 1}{rng.choice(['', ' DESC', ' NULLS FIRST', ' DESC NULLS LAST'])}" for j in range(k))
    if form == "limit":
        s += f" LIMIT {rng.randint(1, 20)}"
    return s


def gen_node(rng, depth, kinds, ctx, leaves, top=False):
    if not top and (depth <= 0 or rng.random() < 0.35):
        idx = len(leaves)
        leaves.append(None)
        leaves[idx] = gen_leaf(rng, kinds, ctx, idx == 0)
        return ("leaf", idx)
    op = rng.choice(["UNION", "UNION", "INTERSECT", "INTERSECT", "EXCEPT", "EXCEPT"])
    al = rng.random() < (0.35 if op == "UNION" else 0.5)
    left = gen_node(rng, depth - 1, kinds, ctx, leaves)
    right = gen_node(rng, depth - 1, kinds, ctx, leaves)
    return ("op", op, al, left, right)


def tree_sql(node, leaves):
    if node[0] == "leaf":
        return "(" + leaves[node[1]] + ")"
    _, op, al, l, r = node
    return "(" + tree_sql(l, leaves) + f" {op}{' ALL' if al else ''} " + tree_sql(r, leaves) + ")"


def cnt_expr(node):
    if node[0] == "leaf":
        return f"n{node[1]}"
    _, op, al, l, r = node
    a = cnt_expr(l)
    b = cnt_expr(r)
    if op == "UNION":
        return f"({a} + {b})" if al else f"(CASE WHEN {a} + {b} > 0 THEN 1 ELSE 0 END)"
    if op == "INTERSECT":
        return f"LEAST({a}, {b})" if al else f"(CASE WHEN {a} > 0 AND {b} > 0 THEN 1 ELSE 0 END)"
    return f"GREATEST({a} - {b}, 0)" if al else f"(CASE WHEN {a} > 0 AND {b} = 0 THEN 1 ELSE 0 END)"


def pick_kinds(rng):
    return [rng.choice(KIND_POOL) for _ in range(rng.randint(1, 3))]


def new_tree(rng, ctx, kinds=None, dmin=1, dmax=3):
    kinds = kinds or pick_kinds(rng)
    leaves = []
    node = gen_node(rng, rng.randint(dmin, dmax), kinds, ctx, leaves, True)
    return kinds, node, leaves


def selfcheck(node, leaves, kinds, w):
    k = len(kinds)
    cols = ", ".join(f"c{j + 1}" for j in range(k))
    branches = []
    for i, lsql in enumerate(leaves):
        lc = ", ".join(f"l{i}.c{j + 1}" for j in range(k))
        branches.append(f"SELECT {lc}, {i} AS src FROM ({lsql}) l{i}({cols})")
    u = " UNION ALL ".join(branches)
    ucols = ", ".join(f"u.c{j + 1}" for j in range(k))
    sums = ", ".join(f"sum(CASE WHEN u.src = {i} THEN 1 ELSE 0 END) AS n{i}" for i in range(len(leaves)))
    g = f"SELECT {ucols}, {sums} FROM ({u}) u GROUP BY {ucols}"
    gcols = ", ".join(f"g.c{j + 1}" for j in range(k))
    hcols = ", ".join(f"h.c{j + 1}" for j in range(k))
    ref = (f"SELECT {hcols} FROM (SELECT {gcols}, {cnt_expr(node)} AS cnt FROM ({g}) g) h, "
           f"generate_series(1, h.cnt) gs")
    wh = f" WHERE {w}" if w else ""
    q = f"SELECT * FROM {tree_sql(node, leaves)} s{wh}"
    r = f"SELECT * FROM ({ref}) s{wh}"
    dcols = ", ".join(f"d.c{j + 1}" for j in range(k))
    return (f"SELECT {dcols}, sum(d.tag) AS diff FROM (SELECT q.*, 1 AS tag FROM ({q}) q UNION ALL "
            f"SELECT r.*, -1 AS tag FROM ({r}) r) d GROUP BY {dcols} HAVING sum(d.tag) <> 0")


def dupcheck(node, leaves, kinds, w):
    k = len(kinds)
    scols = ", ".join(f"s.c{j + 1}" for j in range(k))
    wh = f" WHERE {w}" if w else ""
    return f"SELECT {scols}, count(*) FROM {tree_sql(node, leaves)} s{wh} GROUP BY {scols} HAVING count(*) > 1"


def recursive_query(rng, ctx):
    ed = ctx["ed"]
    kinds = ["I", "T"]
    t = rng.choice(["t1", "t2", "t4", "t3"])
    base = f"SELECT (x.a % 5) AS c1, x.v AS c2 FROM {t} x WHERE {leaf_pred(rng, 'x', ed)}"
    if rng.random() < ctx["dummy"]:
        base += " AND false"
    if rng.random() < 0.6:
        t2 = rng.choice(["t1", "t2", "t4", "t3"])
        other = f"SELECT (y.a % 5), y.v FROM {t2} y WHERE {leaf_pred(rng, 'y', ed)}"
        if rng.random() < ctx["dummy"]:
            other += " AND false"
        op = rng.choice(["INTERSECT", "EXCEPT", "UNION", "INTERSECT ALL", "EXCEPT ALL"])
        nonrec = f"({base}) {op} ({other})"
    else:
        nonrec = f"({base})"
    rall = rng.choice(["", "", " ALL"])
    return (f"WITH RECURSIVE r(c1, c2) AS ({nonrec} UNION{rall} SELECT r.c1 + 1, r.c2 FROM r WHERE r.c1 < 8) "
            f"SELECT * FROM r WHERE {outer_pred(rng, 'r', kinds, ed)}")


def shape_query(rng, shape, base_ctx):
    ed = base_ctx["ed"]
    if shape == "recursive":
        return recursive_query(rng, base_ctx)
    corr = shape in ("lateral", "exists", "scalar") and rng.random() < 0.8
    ctx = dict(base_ctx, corr=("o" if corr else None))
    kinds, node, leaves = new_tree(rng, ctx)
    E = tree_sql(node, leaves)
    col = COLMAP[kinds[0]]
    if shape == "wrap":
        return f"SELECT * FROM {E} s WHERE {outer_pred(rng, 's', kinds, ed)}"
    if shape == "join":
        jt = rng.choice(["LEFT JOIN", "JOIN", "FULL JOIN"])
        return (f"SELECT s.*, y.a AS ya FROM {E} s {jt} t2 y ON s.c1 = y.{col} "
                f"WHERE {outer_pred(rng, 's', kinds, ed)}")
    if shape == "in":
        neg = rng.choice(["", "NOT "])
        t = rng.choice(["t4", "t2"])
        extra = f" OR {leaf_pred(rng, 'x', ed)}" if rng.random() < 0.3 else ""
        return f"SELECT x.a, x.b, x.c FROM {t} x WHERE x.{col} {neg}IN (SELECT s.c1 FROM {E} s){extra}"
    if shape == "exists":
        neg = rng.choice(["", "NOT "])
        return (f"SELECT o.a, o.b FROM t4 o WHERE {neg}EXISTS (SELECT 1 FROM {E} s "
                f"WHERE {outer_pred(rng, 's', kinds, ed)})")
    if shape == "lateral":
        if rng.random() < 0.5:
            return f"SELECT o.a AS oa, s.* FROM t4 o, LATERAL {E} s WHERE {outer_pred(rng, 's', kinds, ed)}"
        return (f"SELECT o.a AS oa, s.* FROM t4 o LEFT JOIN LATERAL {E} s ON true "
                f"WHERE {outer_pred(rng, 's', kinds, ed)}")
    if shape == "scalar":
        return (f"SELECT o.a, o.b, (SELECT count(*) FROM {E} s WHERE {outer_pred(rng, 's', kinds, ed)}) AS n "
                f"FROM t4 o WHERE {leaf_pred(rng, 'o', ed)}")
    if shape == "cte":
        mat = rng.choice(["", "MATERIALIZED ", "NOT MATERIALIZED "])
        return (f"WITH q AS {mat}{E} SELECT * FROM q WHERE {outer_pred(rng, 'q', kinds, ed)} AND EXISTS "
                f"(SELECT 1 FROM q q2 WHERE q2.c1 IS NOT DISTINCT FROM q.c1)")
    if shape == "agg":
        hv = " HAVING count(*) > 1" if rng.random() < 0.3 else ""
        return (f"SELECT s.c1, count(*) AS n FROM {E} s WHERE {outer_pred(rng, 's', kinds, ed)} "
                f"GROUP BY s.c1{hv}")
    pos = ", ".join(str(j + 1) for j in range(len(kinds)))
    return f"{E} ORDER BY {pos}"


def build_setup(rng, ed):
    st = []
    for t in ["t1", "t2", "t3", "t4"]:
        st.append(f"CREATE TABLE {t} {COLS}")
    st.append(f"CREATE TABLE tp {COLS} PARTITION BY RANGE (a)")
    st.append("CREATE TABLE tp1 PARTITION OF tp FOR VALUES FROM (MINVALUE) TO (25)")
    st.append("CREATE TABLE tp2 PARTITION OF tp FOR VALUES FROM (25) TO (MAXVALUE)")
    st.append("CREATE TABLE tpd PARTITION OF tp DEFAULT")
    n1 = rng.choice([2000, 4000, 5000])
    st.append(
        "INSERT INTO t1 SELECT CASE WHEN g % 17 = 0 THEN NULL ELSE g % 50 END, "
        "CASE WHEN g % 13 = 0 THEN NULL WHEN g % 3 = 0 THEN substr('ab cd ', 1 + g % 5, 2) ELSE 'k' || (g % 30) END, "
        "CASE WHEN g % 11 = 0 THEN NULL ELSE ((g % 40) * 1.25)::numeric(12,2) END, "
        "CASE WHEN g % 19 = 0 THEN NULL ELSE (g % 60)::bigint END, "
        "CASE WHEN g % 7 = 0 THEN NULL ELSE substr('abcdef', 1 + g % 5, 2) END, "
        "CASE WHEN g % 23 = 0 THEN NULL ELSE 'k' || (g % 25) END, "
        "CASE WHEN g % 5 = 0 THEN NULL ELSE g % 2 = 0 END, "
        "CASE WHEN g % 9 = 0 THEN NULL ELSE substr('ab cd ', 1 + g % 5, 2) END "
        f"FROM generate_series(1, {n1}) g")
    n2 = rng.choice([200, 400, 800])
    st.append(
        "INSERT INTO t2 SELECT CASE WHEN g % 29 = 0 THEN NULL ELSE g % 37 END, "
        "CASE WHEN g % 11 = 0 THEN NULL WHEN g % 4 = 0 THEN substr('b cde ', 1 + g % 4, 2) ELSE 'k' || (g % 20) END, "
        "CASE WHEN g % 13 = 0 THEN NULL ELSE ((g % 30) * 1.25)::numeric(12,2) END, "
        "(g % 45)::bigint, "
        "CASE WHEN g % 6 = 0 THEN NULL ELSE substr('abcdef', 1 + g % 3, 2) END, "
        "'k' || (g % 15), "
        "CASE WHEN g % 7 = 0 THEN NULL ELSE g % 3 = 0 END, "
        "CASE WHEN g % 8 = 0 THEN NULL ELSE substr('b cde ', 1 + g % 4, 2) END "
        f"FROM generate_series(1, {n2}) g")
    st.append("INSERT INTO t2 SELECT * FROM t2 WHERE a < 5")
    if rng.random() < 0.5:
        st.append("INSERT INTO t3 VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL), "
                  "(1, 'k1', 1.25, 1, 'ab', 'k1', true, 'b '), (1, 'k1', 1.25, 1, 'ab', 'k1', true, 'b')")
    st.append("INSERT INTO t4 VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL), "
              "(NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL), "
              "(3, 'k3', 3.75, 3, 'bc', 'k3', false, 'cd'), (3, 'k3', 3.75, 3, 'bc', 'k3', false, 'cd'), "
              "(0, 'ab', 0.00, 0, 'ab', 'k0', true, 'ab '), (12, 'b ', 15.00, 12, 'cd', 'k12', NULL, 'b'), "
              "(30, 'k1', 2.50, 30, 'de', 'k5', true, ' c')")
    ni = max(len(ed["I"]), len(ed["T"]), len(ed["N"]), len(ed["BI"]), len(ed["V"]))
    for i in range(min(ni, 6)):
        st.append("INSERT INTO t4 VALUES ("
                  f"{ed['I'][i % len(ed['I'])]}, {ed['T'][i % len(ed['T'])]}, "
                  f"{ed['N'][i % len(ed['N'])]}, {ed['BI'][i % len(ed['BI'])]}, "
                  f"{ed['V'][i % len(ed['V'])]}, {ed['T'][(i + 1) % len(ed['T'])]}, "
                  f"{ed['B'][i % len(ed['B'])]}, NULL)")
    st.append("INSERT INTO tp SELECT * FROM t1")
    st.append("INSERT INTO tp SELECT * FROM t4")
    idx = ["CREATE INDEX t1_a ON t1 (a)", "CREATE INDEX t1_ab ON t1 (a, b)", "CREATE INDEX t1_b ON t1 (b)",
           "CREATE INDEX t1_v ON t1 (v, a)", "CREATE INDEX t1_s ON t1 (s)", "CREATE INDEX t1_h ON t1 (h, a)",
           "CREATE INDEX t2_a ON t2 (a)", "CREATE INDEX t2_bv ON t2 (b, v)", "CREATE INDEX t1_c ON t1 (c)",
           "CREATE INDEX tp_a ON tp (a, b)"]
    for s in idx:
        if rng.random() < 0.55:
            st.append(s)
    for t in ["t1", "t2", "t3", "t4", "tp"]:
        st.append(f"ANALYZE {t}")
    return st


def generate(rng):
    ed = {
        "I": _e("INTEGER", ("2147483647", "-2147483648", "0")),
        "BI": _e("BIGINT", ("9223372036854775807", "-9223372036854775808", "0")),
        "T": _e("TEXT", ("''", "'k1'")),
        "V": _e("VARCHAR(3)", ("''", "'abc'")),
        "N": _e("NUMERIC(10,2)", ("99999999.99", "-99999999.99", "0.00")),
        "B": _e("BOOLEAN", ("true", "false")),
    }
    setup = build_setup(rng, ed)
    base_ctx = {"ed": ed, "dummy": rng.choice([0.0, 0.1, 0.25, 0.4]), "limit": False, "nest": True, "corr": None}

    queries = []
    # Q1: wrapped set-op tree with predicate on its outputs (TLP / NoREC target)
    kinds1, node1, leaves1 = new_tree(rng, base_ctx)
    w1 = outer_pred(rng, "s", kinds1, ed)
    queries.append(f"SELECT * FROM {tree_sql(node1, leaves1)} s WHERE {w1}")
    shapes = ["wrap", "join", "in", "exists", "lateral", "scalar", "cte", "agg", "recursive", "top"]
    queries.append(shape_query(rng, rng.choice(shapes), base_ctx))
    queries.append(shape_query(rng, rng.choice(shapes[:-1]), base_ctx))
    # self-check: plan-independent multiplicity reference
    checks = [{"sql": selfcheck(node1, leaves1, kinds1, w1), "expect_empty": True}]
    if rng.random() < 0.6:
        ctx4 = dict(base_ctx, dummy=max(base_ctx["dummy"], rng.choice([0.2, 0.4])))
        kinds4, node4, leaves4 = new_tree(rng, ctx4, dmin=2, dmax=3)
        w4 = outer_pred(rng, "s", kinds4, ed) if rng.random() < 0.5 else None
        checks.append({"sql": selfcheck(node4, leaves4, kinds4, w4), "expect_empty": True})
    if node1[1] != "UNION" or not node1[2]:
        if not node1[2] and rng.random() < 0.5:
            checks.append({"sql": dupcheck(node1, leaves1, kinds1, None), "expect_empty": True})
    for c in checks:
        if len(queries) < 6:
            queries.append(c)
    if len(queries) < 6 and rng.random() < 0.4:
        ctx5 = dict(base_ctx, limit=True)
        kinds5, node5, leaves5 = new_tree(rng, ctx5)
        pos = ", ".join(str(j + 1) for j in range(len(kinds5)))
        queries.append(f"SELECT * FROM {tree_sql(node5, leaves5)} s ORDER BY {pos} LIMIT {rng.randint(1, 30)}")

    out = []
    for q in queries:
        sql = q["sql"] if isinstance(q, dict) else q
        if balanced(sql):
            out.append(q)
    if len(out) < 2:
        out = [f"SELECT * FROM {tree_sql(node1, leaves1)} s WHERE {w1}",
               {"sql": selfcheck(node1, leaves1, kinds1, w1), "expect_empty": True}]
    return {"setup": setup, "queries": out}

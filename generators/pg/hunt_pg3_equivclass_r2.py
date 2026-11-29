META = {
    "name": "hunt_pg3_equivclass_r2",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "add_child_rel_pathkey_equivalences (new in 19) is called from generate_grouped_paths for every "
        "IS_OTHER_REL rel (partition children, sub-partitions, flattened UNION ALL members, partitions of a "
        "partitioned table nested inside a UNION ALL) when eager aggregation builds group_pathkeys that include "
        "extra grouping keys (Vars needed by an upper join but not in GROUP BY). Those ECs are created late and get "
        "child members by translating the parent member with adjust_appendrel_attrs_multilevel. I expect breakage "
        "when the translation is not a simple Var (UNION ALL arms projecting a Const, NULL or an expression such as "
        "k+0 / abs(k) / w+k, nested UNION ALL), when partitions have a different physical column order or dropped "
        "columns, when the late EC is merged with a const EC (u.k = 3) or another EC via a WHERE equality, when two "
        "extra keys come from the same child, or with cross-width join keys (int8 = int4). Possible results: wrong "
        "partial-group pathkeys -> missing Sort -> wrong GroupAggregate result, 'could not find pathkey item to "
        "sort', or an assertion. Each case checks the eager-aggregated query against the same query with eager "
        "aggregation blocked (GROUPING SETS ((g)) or ORDER BY inside the aggregate)."
    ),
    "preconditions": (
        "enable_eager_aggregate is on by default. GROUP BY uses plain Vars of equal-image types (int, bigint, date, "
        "text with default/C collation). Aggregates are partial-capable (sum/count/max/min/bool_or) and reference "
        "only the appendrel side. That side is not on the nullable side of an outer join or the inner side of a "
        "semi/anti join. Thousands of rows over few distinct join keys make partial groups worthwhile. Child rels "
        "exist (partitioned tables, sub-partitions, flattened UNION ALL), and every table is ANALYZEd by name."
    ),
    "description": "eager aggregation on partition / UNION ALL children with extra grouping keys, self-checked against non-eager forms",
}


def _int_edges():
    out = []
    for e in EDGES.get("INTEGER", ()):
        s = str(e).strip().strip("'")
        if s.lstrip("-").isdigit():
            out.append(s)
    return out or ["2147483647", "-2147483648", "0"]


def _text_edges():
    out = []
    for e in EDGES.get("TEXT", ()):
        s = str(e)
        if s.startswith("'") and s.endswith("'") and len(s) < 200:
            out.append(s)
    return out or ["''", "'zzz'"]


def _mk_partitioned(rng, name, cols, scheme, setup, sub):
    coldef = ", ".join(c + " " + t for c, t in cols)
    if scheme == "range":
        setup.append(f"CREATE TABLE {name} ({coldef}) PARTITION BY RANGE (a)")
        bounds = ["FROM (MINVALUE) TO (8)", "FROM (8) TO (20)", "FROM (20) TO (MAXVALUE)", "DEFAULT"]
    elif scheme == "list":
        setup.append(f"CREATE TABLE {name} ({coldef}) PARTITION BY LIST (a)")
        bounds = ["IN (0, 1, 2, 3, 4, 5)", "IN (6, 7, 8, 9, 10, 11, 12)",
                  "IN (13, 14, 15, 16, 17, 18, 19, 20)", "DEFAULT"]
    else:
        setup.append(f"CREATE TABLE {name} ({coldef}) PARTITION BY HASH (a)")
        bounds = ["WITH (MODULUS 3, REMAINDER 0)", "WITH (MODULUS 3, REMAINDER 1)",
                  "WITH (MODULUS 3, REMAINDER 2)"]
    for j, b in enumerate(bounds):
        pname = f"{name}_{j}"
        bound = "DEFAULT" if b == "DEFAULT" else "FOR VALUES " + b
        if j == 1 and sub:
            setup.append(f"CREATE TABLE {pname} PARTITION OF {name} {bound} PARTITION BY HASH (b)")
            setup.append(f"CREATE TABLE {pname}_0 PARTITION OF {pname} FOR VALUES WITH (MODULUS 2, REMAINDER 0)")
            sh = list(cols)
            rng.shuffle(sh)
            setup.append(f"CREATE TABLE {pname}_1 (junk int, " + ", ".join(c + " " + t for c, t in sh) + ")")
            setup.append(f"ALTER TABLE {pname}_1 DROP COLUMN junk")
            setup.append(f"ALTER TABLE {pname} ATTACH PARTITION {pname}_1 FOR VALUES WITH (MODULUS 2, REMAINDER 1)")
        elif j == 0 or rng.random() < 0.4:
            sh = list(cols)
            rng.shuffle(sh)
            parts = [c + " " + t for c, t in sh]
            parts.insert(rng.randint(0, len(parts)), "junk int")
            setup.append(f"CREATE TABLE {pname} (" + ", ".join(parts) + ")")
            setup.append(f"ALTER TABLE {pname} DROP COLUMN junk")
            setup.append(f"ALTER TABLE {name} ATTACH PARTITION {pname} {bound}")
        else:
            setup.append(f"CREATE TABLE {pname} PARTITION OF {name} {bound}")


def generate(rng):
    ie = _int_edges()
    te = _text_edges()
    setup = []
    scheme = rng.choice(["range", "list", "hash"])
    scheme2 = scheme if rng.random() < 0.8 else rng.choice(["range", "list", "hash"])

    if rng.random() < 0.5:
        setup.append("SET enable_partitionwise_join = on")
    if rng.random() < 0.5:
        setup.append("SET enable_partitionwise_aggregate = on")
    if rng.random() < 0.35:
        setup.append("SET enable_hashagg = off")
    if rng.random() < 0.5:
        setup.append("SET min_eager_agg_group_size = " + rng.choice(["0", "1", "2"]))

    p1cols = [("a", "int"), ("b", "int"), ("c", "text"), ("d", "bigint")]
    p2cols = [("a", "int"), ("b", "int"), ("c", "text"), ("e", "date")]
    _mk_partitioned(rng, "p1", p1cols, scheme, setup, rng.random() < 0.5)
    _mk_partitioned(rng, "p2", p2cols, scheme2, setup, rng.random() < 0.3)

    setup.append("CREATE TABLE ua (k int, v int, s text, w bigint)")
    setup.append("CREATE TABLE ub (w bigint, s text, v int, k int)")
    setup.append("CREATE TABLE uc (k int NOT NULL, v int, s text COLLATE \"C\", w bigint)")
    setup.append("CREATE TABLE t3 (k int PRIMARY KEY, v int, s text COLLATE \"C\")")
    setup.append("CREATE TABLE o (k int, g int, h text, w bigint NOT NULL)")

    n1 = rng.choice([3000, 5000])
    n2 = rng.choice([40, 200, 800])
    m1 = rng.choice([7, 13, 25])
    setup.append(
        f"INSERT INTO p1 SELECT CASE WHEN i % 97 = 0 THEN NULL ELSE i % {m1} END, "
        "CASE WHEN i % 53 = 0 THEN NULL ELSE i % 11 END, "
        "CASE WHEN i % 41 = 0 THEN NULL ELSE 'v' || (i % 6) END, (i % 5)::bigint "
        f"FROM generate_series(1, {n1}) i")
    setup.append(
        f"INSERT INTO p2 SELECT CASE WHEN i % 31 = 0 THEN NULL ELSE i % {rng.choice([9, 17, 23])} END, "
        "CASE WHEN i % 29 = 0 THEN NULL ELSE i % 7 END, "
        "CASE WHEN i % 19 = 0 THEN NULL ELSE 'v' || (i % 4) END, DATE '2020-01-01' + (i % 3) "
        f"FROM generate_series(1, {n2}) i")
    erows1 = []
    erows2 = []
    for e in rng.sample(ie, min(3, len(ie))):
        erows1.append(f"(({e})::int, ({e})::int, {rng.choice(te)}, ({e})::bigint)")
        erows2.append(f"(({e})::int, {rng.randint(0, 6)}, {rng.choice(te)}, DATE '2020-01-02')")
    erows1 += ["(NULL, NULL, NULL, NULL)", "(3, 3, 'v3', 3)", "(3, 3, 'v3', 3)"]
    erows2 += ["(NULL, NULL, NULL, NULL)", "(3, 3, 'v3', DATE '2020-01-01')"]
    setup.append("INSERT INTO p1 VALUES " + ", ".join(erows1))
    setup.append("INSERT INTO p2 VALUES " + ", ".join(erows2))

    nu = rng.choice([0, 2500, 5000])
    if nu:
        setup.append(
            "INSERT INTO ua SELECT CASE WHEN i % 43 = 0 THEN NULL ELSE i % 15 END, i % 9, "
            "CASE WHEN i % 7 = 0 THEN NULL ELSE 's' || (i % 3) END, (i % 4)::bigint "
            f"FROM generate_series(1, {nu}) i")
    nb = rng.choice([0, 1500, 4000])
    if nb:
        setup.append(
            "INSERT INTO ub (k, v, s, w) SELECT CASE WHEN i % 37 = 0 THEN NULL ELSE i % 12 END, i % 5, "
            f"'s' || (i % 4), (i % 6)::bigint FROM generate_series(1, {nb}) i")
    setup.append(
        "INSERT INTO uc SELECT i % 10, i % 8, 's' || (i % 2), (i % 3)::bigint "
        f"FROM generate_series(1, {rng.choice([10, 3000])}) i")
    nt = rng.choice([0, 5, 15, 40])
    if nt:
        setup.append(
            "INSERT INTO t3 SELECT i, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 3 END, 's' || (i % 3) "
            f"FROM generate_series(0, {nt - 1}) i")
    setup.append(
        "INSERT INTO o SELECT CASE WHEN i % 13 = 0 THEN NULL ELSE i % 16 END, i % 4, "
        "CASE WHEN i % 5 = 0 THEN NULL ELSE 'h' || (i % 3) END, (i % 16)::bigint "
        f"FROM generate_series(1, {rng.choice([20, 60, 120])}) i")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON p2 (a)")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON p1 (a, b)")
    if rng.random() < 0.3:
        setup.append("CREATE INDEX ON o (k)")
    if rng.random() < 0.3:
        setup.append("CREATE STATISTICS p2_st (ndistinct) ON a, b FROM p2")
    for t in ("p1", "p2", "ua", "ub", "uc", "t3", "o"):
        setup.append("ANALYZE " + t)

    builders = [_q_partition, _q_partition, _q_union, _q_union, _q_partition3]
    queries = []
    built = []
    for _ in range(3):
        parts = rng.choice(builders)(rng, ie)
        queries.append(_render(parts, "plain", rng.random() < 0.4))
        built.append(parts)
    for i in range(rng.randint(1, 2)):
        parts = built[i] if rng.random() < 0.6 else rng.choice(builders)(rng, ie)
        q1 = _render(parts, "plain", False)
        q2 = _render(parts, rng.choice(["gsets", "ordagg"]), False)
        queries.append({"sql": "((" + q1 + ") EXCEPT ALL (" + q2 + ")) UNION ALL ((" + q2 + ") EXCEPT ALL (" + q1 + "))",
                        "expect_empty": True})
    if rng.random() < 0.5:
        queries.append(_render(rng.choice(builders)(rng, ie), "plain", True))
    return {"setup": setup, "queries": queries}


def _where_expr(rng, preds):
    if not preds:
        return ""
    chosen = rng.sample(preds, rng.randint(1, min(3, len(preds))))
    s = "(" + chosen[0] + ")"
    for p in chosen[1:]:
        s = "(" + s + " " + rng.choice(["AND", "AND", "AND", "OR"]) + " (" + p + "))"
    return s


def _where(rng, preds):
    w = _where_expr(rng, preds)
    return " WHERE " + w if w else ""


def _render(parts, mode, order):
    gl = parts["group"]
    aggs = parts["aggs_ord"] if mode == "ordagg" else parts["aggs"]
    sel = ", ".join(gl + aggs)
    if mode == "gsets":
        gb = " GROUP BY GROUPING SETS ((" + ", ".join(gl) + "))"
    else:
        gb = " GROUP BY " + ", ".join(gl)
    having = ""
    if parts.get("having"):
        having = " HAVING " + (parts["having_ord"] if mode == "ordagg" else parts["having"])
    q = "SELECT " + sel + " FROM " + parts["from"] + parts["where"] + gb + having
    if order:
        q += " ORDER BY " + ", ".join(str(i + 1) for i in range(len(gl) + len(aggs)))
    return q


def _aggs_for(rng, alias, intcols, othercols):
    pool = []
    for c in intcols:
        x = alias + "." + c
        pool.append(("sum(" + x + ")", "sum(" + x + " ORDER BY " + x + ")"))
        pool.append(("count(" + x + ")", "count(" + x + " ORDER BY " + x + ")"))
        pool.append(("max(" + x + ")", "max(" + x + " ORDER BY " + x + ")"))
        pool.append(("bool_or(" + x + " > 2)", "bool_or(" + x + " > 2 ORDER BY " + x + ")"))
    for c in othercols:
        x = alias + "." + c
        pool.append(("min(" + x + ")", "min(" + x + " ORDER BY " + x + ")"))
        pool.append(("count(" + x + ")", "count(" + x + " ORDER BY " + x + ")"))
    ch = rng.sample(pool, rng.randint(1, 3))
    return [a for a, _ in ch], [b for _, b in ch]


def _having(rng, alias, col, parts):
    if rng.random() < 0.3:
        n = rng.randint(0, 20)
        x = alias + "." + col
        parts["having"] = "count(" + x + ") > " + str(n)
        parts["having_ord"] = "count(" + x + " ORDER BY " + x + ") > " + str(n)


def _q_partition(rng, ie):
    x, y = ("p1", "p2") if rng.random() < 0.7 else ("p2", "p1")
    xi = ["b", "d"] if x == "p1" else ["b"]
    xo = ["c", "a"] if x == "p1" else ["c", "e"]
    yg = ["b", "c", "a"] + (["e"] if y == "p2" else ["d"])
    jk = rng.choice([
        f"{x}.a = {y}.a",
        f"{x}.a = {y}.a AND {x}.b = {y}.b",
        f"{x}.b = {y}.a",
        f"{x}.b = {y}.b",
        f"{x}.a = {y}.b AND {x}.c = {y}.c",
        f"{x}.c = {y}.c",
    ])
    if x == "p1" and rng.random() < 0.2:
        jk = f"{x}.d = {y}.a"
    preds = [f"{y}.b IS NOT NULL", f"{y}.c IS DISTINCT FROM 'v1'", f"COALESCE({y}.b, -1) < {rng.randint(0, 6)}",
             f"NOT ({y}.b = {rng.randint(0, 6)})", f"{x}.a = {y}.b", f"{y}.a = {rng.randint(0, 20)}",
             f"{x}.a = {rng.choice(ie)}", f"{x}.a > {rng.randint(0, 20)}",
             f"CASE WHEN {y}.b > 3 THEN {y}.c ELSE NULL END IS NULL",
             f"{y}.a IN (SELECT k FROM t3 WHERE v IS NOT NULL)",
             f"NOT EXISTS (SELECT 1 FROM t3 WHERE t3.k = {y}.b)",
             f"{x}.b IS NULL OR {x}.b = {y}.b",
             f"{y}.b NOT IN (SELECT v FROM t3 WHERE v IS NOT NULL)",
             f"{x}.a = {y}.a",
             f"{x}.c = {y}.c AND {x}.b = {rng.randint(0, 10)}"]
    r = rng.random()
    if r < 0.35:
        frm = f"{x} JOIN {y} ON {jk}"
        gpool = [y + "." + c for c in yg]
    elif r < 0.6:
        jt = rng.choice(["JOIN", "LEFT JOIN"])
        frm = f"{x} JOIN {y} ON {jk} {jt} t3 ON {y}.b = t3.k"
        gpool = [y + "." + c for c in yg] + ["t3.s", "t3.k", "t3.v"]
        preds += ["t3.v IS NULL", "t3.k IS NOT NULL", "t3.s IS DISTINCT FROM 's1'",
                  f"COALESCE(t3.v, {y}.b) = {rng.randint(0, 3)}"]
        if jt == "JOIN":
            preds.append(f"t3.k = {y}.a")
    elif r < 0.8:
        frm = f"{x} JOIN t3 ON {x}.b = t3.k JOIN {y} ON {jk}"
        gpool = [y + "." + c for c in yg] + ["t3.s", "t3.v"]
        preds += ["t3.v IS NOT NULL", f"t3.k = {y}.b"]
    else:
        frm = f"{x} JOIN ({y} LEFT JOIN o ON {y}.b = o.g) ON {jk}"
        gpool = [y + "." + c for c in yg] + ["o.h", "o.w"]
        preds += ["o.h IS NULL", f"o.k IS NOT DISTINCT FROM {y}.a", "COALESCE(o.w, 0) = 0"]
    groups = rng.sample(gpool, rng.randint(1, 2))
    if rng.random() < 0.2:
        groups.append(x + ".c")
    aggs, aggs_ord = _aggs_for(rng, x, xi, xo)
    parts = {"group": groups, "aggs": aggs, "aggs_ord": aggs_ord, "from": frm, "where": _where(rng, preds)}
    _having(rng, x, xi[0], parts)
    return parts


def _union_arm(rng, tbl, depth=0):
    kcol = rng.choice(["k", "k", "k", "k + 0", "abs(k)", str(rng.randint(0, 5)), "NULL::int"])
    vcol = rng.choice(["v", "v", "v * 1", "NULL::int"])
    scol = rng.choice(["s", "s", "'s1'::text", "upper(s)"])
    wcol = rng.choice(["w", "w", "w + k", "0::bigint"])
    if tbl == "uc":
        scol = rng.choice(["s", "s COLLATE \"default\"", "s::text"])
    where = ""
    if rng.random() < 0.3:
        where = " WHERE v IS NOT NULL" if rng.random() < 0.5 else f" WHERE k <> {rng.randint(0, 5)}"
    arm = f"SELECT {kcol} AS k, {vcol} AS v, {scol} AS s, {wcol} AS w FROM {tbl}{where}"
    if depth == 0 and rng.random() < 0.25:
        inner = " UNION ALL ".join(_union_arm(rng, t, 1) for t in rng.sample(["ua", "ub", "uc"], 2))
        arm = "SELECT k, v, s, w FROM (" + inner + ") nn"
    return arm


def _q_union(rng, ie):
    arms = [_union_arm(rng, t) for t in rng.sample(["ua", "ub", "uc", "ua"], rng.randint(2, 3))]
    if rng.random() < 0.2:
        arms.append("SELECT a AS k, b AS v, c AS s, d AS w FROM p1")
    u = "(" + " UNION ALL ".join(arms) + ") u"
    other = rng.choice(["o", "t3", "p2"])
    if other == "o":
        jk = rng.choice(["u.k = o.k", "u.k = o.k AND u.s = o.h", "u.w = o.w", "u.k = o.w",
                         "u.v = o.g", "u.k = o.k AND u.v = o.g"])
        gpool = ["o.g", "o.h", "o.k", "o.w"]
        icol = "o.g"
        preds = ["o.h IS NOT NULL", "COALESCE(o.h, 'h0') <> 'h1'", f"o.g = {rng.randint(0, 3)}",
                 "o.k IS DISTINCT FROM 3", "NOT (o.g = 1)"]
    elif other == "t3":
        jk = rng.choice(["u.k = t3.k", "u.k = t3.k AND u.v = t3.v", "u.s = t3.s", "u.v = t3.k"])
        gpool = ["t3.s", "t3.v", "t3.k"]
        icol = "t3.k"
        preds = ["t3.v IS NULL", "t3.s IS DISTINCT FROM 's2'", "COALESCE(t3.v, -1) >= 0"]
    else:
        jk = rng.choice(["u.k = p2.a", "u.v = p2.b", "u.k = p2.a AND u.s = p2.c", "u.w = p2.a"])
        gpool = ["p2.b", "p2.c", "p2.e", "p2.a"]
        icol = "p2.b"
        preds = ["p2.b IS NOT NULL", "COALESCE(p2.c, 'x') <> 'v2'", f"p2.a = {rng.choice(ie)}",
                 "p2.e IS DISTINCT FROM DATE '2020-01-02'"]
    preds += [f"u.k = {rng.randint(0, 5)}", "u.k IS NOT NULL", f"u.v > {rng.randint(0, 5)}",
              "u.s IS NULL OR u.s = 's1'", "u.k IN (SELECT k FROM t3)",
              "NOT EXISTS (SELECT 1 FROM t3 WHERE t3.v = u.v)", f"u.w = {rng.randint(0, 3)}",
              "u.k = u.v", "CASE WHEN u.v > 2 THEN u.k END IS NOT NULL", f"u.k < {rng.choice(ie)}"]
    form = rng.random()
    if form < 0.55:
        frm = f"{u} JOIN {other} ON {jk}"
        wh = _where(rng, preds)
    elif form < 0.75:
        frm = f"{other} JOIN {u} ON {jk} LEFT JOIN uc z ON z.k = {icol}"
        preds += ["z.v IS NULL", "z.s IS DISTINCT FROM 's0'"]
        wh = _where(rng, preds)
    elif form < 0.9:
        frm = f"{u}, {other} JOIN t3 tt ON tt.k = {icol}"
        w = _where_expr(rng, preds)
        wh = " WHERE (" + jk + ")" + (" AND " + w if w else "")
    else:
        frm = f"{u} JOIN LATERAL (SELECT * FROM {other} WHERE {jk}) {other} ON true"
        wh = _where(rng, preds)
    groups = rng.sample(gpool, rng.randint(1, 2))
    aggs, aggs_ord = _aggs_for(rng, "u", ["v", "w"], ["s"])
    parts = {"group": groups, "aggs": aggs, "aggs_ord": aggs_ord, "from": frm, "where": wh}
    _having(rng, "u", "v", parts)
    return parts


def _q_partition3(rng, ie):
    frm = rng.choice([
        "p1 JOIN p2 ON p1.a = p2.a JOIN o ON p1.b = o.k",
        "p1 JOIN o ON p1.b = o.k JOIN p2 ON p1.a = p2.a AND p1.c = p2.c",
        "p1 JOIN p2 ON p1.d = p2.b JOIN o ON p1.a = o.k AND p1.b = o.g",
        "o JOIN p1 ON o.w = p1.d JOIN p2 ON p2.a = o.k",
        "p1 JOIN p2 ON p1.a = p2.a LEFT JOIN o ON p2.b = o.k",
        "p1 JOIN (p2 JOIN o ON p2.b = o.g) ON p1.a = p2.a AND p1.b = o.k",
    ])
    gpool = ["p2.b", "p2.c", "p2.e", "o.h", "o.g", "o.w"]
    groups = rng.sample(gpool, rng.randint(1, 2))
    preds = ["o.h IS NULL", "p2.b IS NOT NULL", f"p1.a = {rng.randint(0, 20)}", "p1.a = p2.b",
             "p1.b = o.g", f"COALESCE(o.g, p2.b) = {rng.randint(0, 3)}", "p2.c IS DISTINCT FROM o.h",
             "p1.b IN (SELECT k FROM t3 WHERE t3.v IS DISTINCT FROM 1)",
             "NOT EXISTS (SELECT 1 FROM t3 WHERE t3.k = o.k)", f"p1.a <> {rng.choice(ie)}",
             "o.k = p2.a", f"p2.a = {rng.randint(0, 20)} AND p1.b = {rng.randint(0, 10)}"]
    aggs, aggs_ord = _aggs_for(rng, "p1", ["b", "d"], ["c"])
    parts = {"group": groups, "aggs": aggs, "aggs_ord": aggs_ord, "from": frm, "where": _where(rng, preds)}
    _having(rng, "p1", "b", parts)
    return parts

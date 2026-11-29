import random

META = {
    "name": "hunt_pg3_prepjointree_r3",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "PG19 reduce_outer_joins_pass2 turns LEFT JOIN into ANTI JOIN when an upper qual forces a Var of the RHS "
        "to be NULL and has_notnull_forced_var() proves it NOT NULL from catalog constraints; afterwards "
        "remove_redundant_nullability_quals() strips every 'Var IS NULL' / 'IS UNKNOWN' qual whose varnullingrels "
        "overlap the anti-reduced joins anywhere in the jointree (WHERE and upper ON clauses). The catalog proof is "
        "only valid if the Var cannot be nulled by an outer join inside the RHS subtree (nullable_rels), if it is a "
        "real validated column of a plain/partitioned relation (inheritance parents skipped, ONLY parent kept, "
        "system columns, NOT VALID not-null constraints), and if it still denotes that column after "
        "preprocess_relation_rtes expanded virtual generated columns (VIRTUAL NOT NULL, PHV wrapping, GROUPING SETS "
        "wrap-all). The same pass also flips RIGHT joins and partially reduces FULL joins before the anti check, so "
        "the larg/rarg swap and the order of partial_reduced vs anti_reduced processing are exercised. I expect a "
        "wrong anti-join or a wrongly stripped IS NULL qual when the NOT NULL column comes through a pulled-up "
        "subquery whose own LEFT JOIN nulls it, a LATERAL subquery referencing join-alias (USING) Vars flattened by "
        "flatten_join_alias_vars_in_jointree, or RTE_RESULT / VALUES / constant-function pull-ups that build nested PHVs."
    ),
    "preconditions": (
        "Outer joins (LEFT/RIGHT/FULL, nested) whose nullable side has NOT NULL columns (plain, partitioned, "
        "inheritance parent and ONLY parent, virtual generated NOT NULL, NOT VALID not-null), upper WHERE/ON quals "
        "'col IS NULL' / 'bool IS UNKNOWN' on them, strict quals on the other side of FULL joins, pullable subqueries "
        "(simple, with LEFT JOIN inside, VALUES, RTE_RESULT, constant function, UNION ALL, nested PHV), LATERAL "
        "subqueries incl. references to USING-merged join columns, sublinks in WHERE and ON. Each case compares the "
        "query against a version fenced by MATERIALIZED CTEs / OFFSET 0 and expects an empty symmetric difference."
    ),
    "description": "anti-join reduction from NOT NULL constraints, IS NULL qual stripping, virtual columns and pull-ups under outer joins",
}

CONSTS = ["0", "1", "3", "7", "42", "-1", "-100", "55"]

# (name, type, declared-not-null (target of forced-null quals), unique-ish)
COLS = {
    "a": [("id", "int", True, True), ("x", "int", False, False), ("y", "int", False, False),
          ("t", "text", False, False), ("n", "num", False, False)],
    "b": [("id", "int", True, True), ("k", "int", True, False), ("nn", "int", True, False),
          ("z", "int", True, False), ("flag", "bool", True, False), ("w", "text", False, False),
          ("g1", "int", False, False), ("g2", "int", False, False), ("g3", "int", False, False),
          ("g4", "int", True, False), ("g5", "bool", False, False)],
    "c": [("id", "int", True, True), ("k", "int", True, False), ("v", "int", False, False),
          ("cg", "int", False, False)],
    "d": [("id", "int", False, True), ("k", "int", False, False), ("q", "int", True, False)],
    "donly": [("id", "int", False, True), ("k", "int", False, False), ("q", "int", True, False)],
    "e": [("k", "int", True, False), ("s", "int", False, False)],
    "sb": [("id", "int", True, True), ("k", "int", True, False), ("z", "int", False, False),
           ("g2", "int", False, False), ("cz", "int", False, False), ("one", "int", True, False),
           ("flag", "bool", True, False), ("g3", "int", False, False), ("g4", "int", True, False)],
    "sj": [("id", "int", True, True), ("nn", "int", True, False), ("ek", "int", True, False),
           ("s", "int", False, False), ("es", "int", False, False)],
    "sp": [("id", "int", True, False), ("cx", "int", False, False), ("ro", "int", True, False),
           ("bnn", "int", True, False)],
    "sg": [("k", "int", True, True), ("cnt", "int", True, False), ("mz", "int", False, False)],
    "u": [("id", "int", True, False), ("k", "int", False, False)],
    "vv": [("p", "int", True, False), ("q", "int", False, False), ("r", "bool", True, False)],
    "rr": [("one", "int", True, False), ("nul", "int", False, False), ("five", "int", True, False)],
    "fq": [("fv", "int", True, False)],
    "jx": [("k", "int", True, False), ("id", "int", True, True), ("nn", "int", True, False),
           ("z", "int", True, False), ("s", "int", False, False), ("g2", "int", False, False),
           ("g4", "int", True, False)],
    "le": [("k", "int", True, False), ("s", "int", False, False), ("rx", "int", False, False),
           ("cs", "int", False, False)],
    "lj": [("k", "int", False, False), ("s", "int", False, False), ("id", "int", False, False),
           ("nn", "int", False, False)],
    "lr": [("rx", "int", False, False), ("rnull", "bool", True, False)],
}

BASE = {"a", "b", "c", "d", "donly", "e"}
SMALL = {"vv", "rr", "fq", "lr", "e"}
LATERAL = {"le", "lj", "lr"}

CTES = ("WITH a_m AS MATERIALIZED (SELECT * FROM a), b_m AS MATERIALIZED (SELECT * FROM b), "
        "c_m AS MATERIALIZED (SELECT * FROM c), d_m AS MATERIALIZED (SELECT * FROM d), "
        "donly_m AS MATERIALIZED (SELECT * FROM ONLY d), e_m AS MATERIALIZED (SELECT * FROM e) ")


def edge(rng, key, fallback):
    vals = list(EDGES.get(key) or ())
    if not vals:
        return fallback
    return rng.choice(vals)


def schema(rng):
    kmod = rng.choice([100, 300, 1000])
    n_a = rng.choice([0, 40, 800, 2000, 2000])
    n_b = rng.choice([0, 30, 600, 1500, 1500])
    n_c = rng.choice([0, 20, 900])
    n_d = rng.choice([0, 15, 400])
    n_e = rng.choice([0, 0, 3, 8])
    ie = edge(rng, "INTEGER", "2147483647")
    ne = edge(rng, "NUMERIC", "1e100")
    s = []
    s.append("CREATE TABLE a (id int PRIMARY KEY, x int, y int, t text, n numeric)")
    if n_a:
        s.append(
            "INSERT INTO a SELECT i, CASE WHEN i % 7 = 0 THEN NULL ELSE (i * 3) % " + str(kmod) + " END, "
            "CASE WHEN i % 5 = 0 THEN NULL ELSE (i * 37) % 101 END, "
            "CASE WHEN i % 11 = 0 THEN NULL WHEN i % 11 = 1 THEN '' ELSE 'w' || (i % 17) END, "
            "CASE WHEN i % 9 = 0 THEN NULL ELSE (i % 13) / 3.0 END "
            "FROM generate_series(1, " + str(n_a) + ") i")
    s.append(f"INSERT INTO a VALUES (-1, NULL, CAST({ie} AS int), NULL, CAST({ne} AS numeric)), "
             f"(-2, 0, NULL, 'zz', 1.00), (-3, 0, 0, 'w1', -0.0), (-4, 1, 1, NULL, NULL)")
    s.append("CREATE INDEX a_x ON a (x)")
    s.append("CREATE TABLE b (id int PRIMARY KEY, k int NOT NULL, nn int NOT NULL, z int, flag boolean NOT NULL, w text, "
             "g1 int GENERATED ALWAYS AS (z * 2) VIRTUAL, g2 int GENERATED ALWAYS AS (coalesce(z, -1)) VIRTUAL, "
             "g3 int GENERATED ALWAYS AS (55) VIRTUAL, g4 int GENERATED ALWAYS AS (nn + 1) VIRTUAL NOT NULL, "
             "g5 boolean GENERATED ALWAYS AS (z IS NULL) VIRTUAL)")
    if n_b:
        s.append(
            "INSERT INTO b (id, k, nn, z, flag, w) SELECT i, (i * 7) % " + str(kmod) + ", i % 50, "
            "CASE WHEN i % 5 = 0 THEN NULL ELSE (i % 200) - 100 END, i % 3 = 0, "
            "CASE WHEN i % 4 = 0 THEN NULL ELSE 'w' || (i % 9) END FROM generate_series(1, " + str(n_b) + ") i")
    s.append("INSERT INTO b (id, k, nn, z, flag, w) VALUES (-1, 0, 0, NULL, false, NULL), (-2, 1, 49, 0, true, '')")
    s.append("CREATE INDEX b_k ON b (k)")
    # z holds NULLs: a NOT VALID not-null constraint must never be trusted for anti-join reduction
    s.append("ALTER TABLE b ADD CONSTRAINT b_z_nn NOT NULL z NOT VALID")
    s.append("CREATE TABLE c (id int NOT NULL, k int NOT NULL, v int, cg int GENERATED ALWAYS AS (v + k) VIRTUAL) "
             "PARTITION BY RANGE (id)")
    s.append("CREATE TABLE c1 PARTITION OF c FOR VALUES FROM (MINVALUE) TO (500)")
    s.append("CREATE TABLE c2 PARTITION OF c FOR VALUES FROM (500) TO (MAXVALUE)")
    if n_c:
        s.append("INSERT INTO c (id, k, v) SELECT i, (i * 3) % " + str(kmod) + ", "
                 "CASE WHEN i % 3 = 0 THEN NULL ELSE i % 10 END FROM generate_series(1, " + str(n_c) + ") i")
    s.append("CREATE TABLE d (id int, k int, q int NOT NULL)")
    s.append("CREATE TABLE d2 (extra int) INHERITS (d)")
    if n_d:
        s.append("INSERT INTO d SELECT i, CASE WHEN i % 6 = 0 THEN NULL ELSE i % " + str(kmod) + " END, i "
                 "FROM generate_series(1, " + str(n_d) + ") i")
        s.append("INSERT INTO d2 SELECT -i, i % " + str(kmod) + ", i, NULL FROM generate_series(1, "
                 + str(n_d // 2 + 1) + ") i")
    s.append("CREATE TABLE e (k int NOT NULL, s int)")
    if n_e:
        s.append("INSERT INTO e SELECT i % 4, CASE WHEN i % 3 = 0 THEN NULL ELSE i END FROM generate_series(0, "
                 + str(n_e) + ") i")
    for t in ("a", "b", "c", "d", "d2", "e"):
        s.append("ANALYZE " + t)
    return s


def int_cols(it, uniq_first=False):
    cs = [c for c in it["cols"] if c[1] == "int"]
    if uniq_first:
        u = [c for c in cs if c[3]]
        if u:
            return u
    return cs


def make_item(rng, kind, alias, left_items):
    it = {"kind": kind, "alias": alias, "cols": COLS[kind], "ref": None}
    if kind in LATERAL:
        cands = []
        for li in left_items:
            for c in int_cols(li):
                w = 3 if li["kind"] == "jx" else 1
                for _ in range(w):
                    cands.append(li["alias"] + "." + c[0])
        if not cands:
            return None
        it["ref"] = rng.choice(cands)
    if kind == "sb":
        it["lim"] = rng.choice([10, 25, 49, 50])
    if kind == "lj":
        it["ljt"] = rng.choice(["FULL", "LEFT"])
    if kind == "jx":
        it["jt"] = rng.choice(["FULL", "FULL", "LEFT", "RIGHT", "INNER"])
        it["a1"] = alias + "b"
        it["a2"] = alias + "e"
    return it


def render_item(it, f):
    k, al, off = it["kind"], it["alias"], (" OFFSET 0" if f else "")
    R = it["ref"]
    if k in BASE:
        if k == "donly":
            return ("donly_m " + al) if f else ("ONLY d " + al)
        return (k + "_m " + al) if f else (k + " " + al)
    if k == "sb":
        return (f"(SELECT b.id, b.k, b.z, b.g2, coalesce(b.z, 0) AS cz, 1 AS one, b.flag, b.g3, b.g4 FROM b "
                f"WHERE b.nn < {it['lim']}{off}) {al}")
    if k == "sj":
        return (f"(SELECT b.id, b.nn, e.k AS ek, e.s, coalesce(e.s, b.nn) AS es FROM b LEFT JOIN e ON e.k = b.nn "
                f"WHERE b.id < 400{off}) {al}")
    if k == "sp":
        return (f"(SELECT b.id, coalesce(r.one, b.z) AS cx, r.one AS ro, b.nn AS bnn FROM b LEFT JOIN "
                f"(SELECT 1 AS one) r ON b.k > 3, e WHERE e.k = b.nn{off}) {al}")
    if k == "sg":
        return f"(SELECT k, count(*)::int AS cnt, max(z) AS mz FROM b GROUP BY k{off}) {al}"
    if k == "u":
        if f:
            return f"(SELECT * FROM (SELECT id, k FROM b UNION ALL SELECT k, s FROM e) uu OFFSET 0) {al}"
        return f"(SELECT id, k FROM b UNION ALL SELECT k, s FROM e) {al}"
    if k == "vv":
        return f"(SELECT * FROM (VALUES (1, NULL::int, true)) vals(p, q, r){off}) {al}"
    if k == "rr":
        return f"(SELECT 1 AS one, NULL::int AS nul, 2 + 3 AS five{off}) {al}"
    if k == "fq":
        if f:
            return f"(SELECT * FROM abs(-5) AS ff(fv) OFFSET 0) {al}"
        return f"abs(-5) AS {al}(fv)"
    if k == "jx":
        bt = "b_m" if f else "b"
        et = "e_m" if f else "e"
        return f"({bt} {it['a1']} {it['jt']} JOIN {et} {it['a2']} USING (k)) AS {al}"
    if k == "le":
        return f"LATERAL (SELECT e.k, e.s, {R} AS rx, coalesce(e.s, {R}) AS cs FROM e WHERE e.k = {R}{off}) {al}"
    if k == "lj":
        return (f"LATERAL (SELECT j.k, j.s, j.id, j.nn FROM (e {it['ljt']} JOIN (SELECT k, id, nn FROM b "
                f"WHERE b.id < 30) bb USING (k)) j WHERE j.k = {R} OR (j.k IS NULL AND {R} IS NULL){off}) {al}")
    if k == "lr":
        return f"LATERAL (SELECT {R} AS rx, {R} IS NULL AS rnull{off}) {al}"
    raise ValueError(k)


def render_unit(u, f):
    if u[0] == "item":
        return render_item(u[1], f)
    _, i1, jt, i2, cond = u
    return f"({render_item(i1, f)} {jt} JOIN {render_item(i2, f)} ON {cond})"


def unit_items(u):
    return [u[1]] if u[0] == "item" else [u[1], u[3]]


def colref(it, c):
    return it["alias"] + "." + c[0]


def pred_for(rng, X, typ):
    c = rng.choice(CONSTS)
    if typ == "int":
        ie = edge(rng, "INTEGER", "2147483647")
        return rng.choice([
            f"{X} IS NULL", f"{X} IS NOT NULL", f"{X} = {c}", f"{X} > {c}", f"{X} <= {c}",
            f"{X} IS DISTINCT FROM {c}", f"{X} IS NOT DISTINCT FROM {c}", f"NOT ({X} <> {c})",
            f"coalesce({X}, {c}) = {c}", f"{X} IN (SELECT e.k FROM e)", f"{X} NOT IN (SELECT e.s FROM e)",
            f"{X} NOT IN (SELECT e.k FROM e)", f"EXISTS (SELECT 1 FROM e WHERE e.k = {X})",
            f"NOT EXISTS (SELECT 1 FROM e WHERE e.s = {X})",
            f"(CASE WHEN {X} IS NULL THEN true ELSE {X} > {c} END)",
            f"{X} = ANY ('{{1,3,NULL}}'::int[])", f"{X} < CAST({ie} AS int)", f"{X} >= CAST({ie} AS int)",
            f"{X} BETWEEN {c} AND 1000", f"NOT ({X} IS NULL)",
            f"{X} IN (SELECT b2.k FROM b b2 WHERE b2.nn = {rng.randint(0, 49)})",
        ])
    if typ == "bool":
        return rng.choice([f"{X} IS UNKNOWN", f"{X} IS NOT TRUE", f"{X}", f"NOT {X}", f"{X} IS NULL",
                           f"{X} IS NOT FALSE", f"{X} = true", f"{X} IS DISTINCT FROM false"])
    if typ == "text":
        return rng.choice([f"{X} IS NULL", f"{X} LIKE 'w1%'", f"{X} COLLATE \"C\" < 'w5'", f"{X} = ''",
                           f"coalesce({X}, 'zz') = 'zz'", f"{X} IN ('w1', 'w2', NULL)", f"{X} IS NOT NULL"])
    ne = edge(rng, "NUMERIC", "1e100")
    return rng.choice([f"{X} IS NULL", f"{X} = 1.0", f"{X} > CAST({ne} AS numeric)", f"{X} = -0.0",
                       f"{X} IS DISTINCT FROM 1.00"])


def forced_null(rng, X, typ):
    if typ == "bool":
        return rng.choice([f"{X} IS UNKNOWN", f"{X} IS NULL"])
    return f"{X} IS NULL"


def on_cond(rng, left_items, new_items, jt):
    if jt == "FULL":
        lb = [i for i in left_items if i["kind"] in BASE]
        rb = [i for i in new_items if i["kind"] in BASE]
        li, ri = rng.choice(lb), rng.choice(rb)
        lc = rng.choice(int_cols(li))
        rc = rng.choice(int_cols(ri, rng.random() < 0.85))
        return f"{colref(li, lc)} = {colref(ri, rc)}"
    li, ri = rng.choice(left_items), rng.choice(new_items)
    if ri["kind"] in SMALL and rng.random() < 0.3:
        base = "true"
    else:
        lc = rng.choice(int_cols(li))
        rc = rng.choice(int_cols(ri, rng.random() < 0.85))
        L, R = colref(li, lc), colref(ri, rc)
        base = rng.choice([f"{L} = {R}", f"{L} = {R}", f"coalesce({L}, -1) = {R}", f"{L} IS NOT DISTINCT FROM {R}",
                           f"{R} = {L}"])
    extra = []
    r = rng.random()
    if r < 0.15:
        c2 = rng.choice(ri["cols"])
        extra.append(f"{colref(ri, c2)} IS NOT NULL")
    elif r < 0.3:
        extra.append(f"EXISTS (SELECT 1 FROM e WHERE e.k = {colref(ri, rng.choice(int_cols(ri)))})")
    elif r < 0.4:
        extra.append(f"NOT EXISTS (SELECT 1 FROM e WHERE e.s = {colref(li, rng.choice(int_cols(li)))})")
    elif r < 0.55:
        cand = [(i, c) for i in left_items[1:] for c in i["cols"] if c[2]]
        if cand:
            i, c = rng.choice(cand)
            extra.append(forced_null(rng, colref(i, c), c[1]))
    elif r < 0.65:
        c2 = rng.choice(li["cols"])
        extra.append(pred_for(rng, colref(li, c2), c2[1]))
    return " AND ".join([base] + extra)


ITEM_KINDS = ["a", "b", "b", "b", "c", "c", "d", "donly", "e", "sb", "sb", "sj", "sj", "sp", "sp", "sg", "u",
              "vv", "rr", "fq", "jx", "le", "lj", "lj", "lr"]
NEST_KINDS = ["b", "c", "d", "e", "sb", "sj", "a", "donly", "sp"]


def build_tree(rng, ctr):
    def nm():
        ctr[0] += 1
        return "t" + str(ctr[0])

    first_kind = rng.choice(["a", "a", "b", "b", "c", "sb", "d", "jx", "sj"])
    u0 = ("item", make_item(rng, first_kind, nm(), []))
    steps = []
    items = list(unit_items(u0))
    nunits = rng.choice([2, 2, 3, 3, 4])
    guard = 0
    while len(steps) + 1 < nunits and guard < 20:
        guard += 1
        if rng.random() < 0.3:
            k1, k2 = rng.choice(NEST_KINDS), rng.choice(NEST_KINDS)
            i1, i2 = make_item(rng, k1, nm(), []), make_item(rng, k2, nm(), [])
            if k1 in BASE and k2 in BASE:
                njt = rng.choice(["LEFT", "LEFT", "INNER", "FULL"])
            else:
                njt = rng.choice(["LEFT", "LEFT", "INNER"])
            u = ("nest", i1, njt, i2, on_cond(rng, [i1], [i2], njt))
        else:
            it = make_item(rng, rng.choice(ITEM_KINDS), nm(), items)
            if it is None:
                continue
            u = ("item", it)
        new_items = unit_items(u)
        if any(i["kind"] in LATERAL for i in new_items):
            jt = rng.choice(["LEFT", "LEFT", "INNER"])
        else:
            jt = rng.choice(["LEFT", "LEFT", "LEFT", "INNER", "RIGHT", "RIGHT", "FULL", "FULL"])
            if jt == "FULL":
                if (not any(i["kind"] in BASE for i in items) or not any(i["kind"] in BASE for i in new_items)
                        or any(i["kind"] in LATERAL for i in items)):
                    jt = rng.choice(["LEFT", "RIGHT"])
        cond = on_cond(rng, items, new_items, jt)
        steps.append((jt, u, cond, list(items), new_items))
        items.extend(new_items)
    return u0, steps, items


def render_from(tree, f):
    u0, steps, _ = tree
    s = render_unit(u0, f)
    for st in steps:
        s += f" {st[0]} JOIN {render_unit(st[1], f)} ON {st[2]}"
    return s


def strict_pred(rng, it):
    c = rng.choice(int_cols(it))
    X = colref(it, c)
    return rng.choice([f"{X} > -1000000", f"{X} <> -77", f"{X} + 0 >= -1000000"])


def build_where(rng, tree, allow_sys):
    u0, steps, items = tree
    preds = []
    flipping = any(st[0] in ("RIGHT", "FULL") for st in steps)
    targets = items if flipping else items[1:]
    full_steps = [st for st in steps if st[0] == "FULL"]
    if full_steps and rng.random() < 0.5:
        st = rng.choice(full_steps)
        left, right = st[3], st[4]
        if rng.random() < 0.5:
            left, right = right, left
        preds.append(strict_pred(rng, rng.choice(left)))
        cand = [(i, c) for i in right for c in i["cols"] if c[2]]
        if cand:
            i, c = rng.choice(cand)
            preds.append(forced_null(rng, colref(i, c), c[1]))
    elif targets and rng.random() < 0.75:
        cand = [(i, c) for i in targets for c in i["cols"] if c[2]]
        if cand:
            i, c = rng.choice(cand)
            preds.append(forced_null(rng, colref(i, c), c[1]))
    if allow_sys and rng.random() < 0.2:
        cand = [i for i in targets if i["kind"] in BASE]
        if cand:
            i = rng.choice(cand)
            preds.append(f"{i['alias']}.{rng.choice(['ctid', 'tableoid'])} IS NULL")
    for _ in range(rng.choice([0, 1, 1, 2])):
        i = rng.choice(items)
        c = rng.choice(i["cols"])
        preds.append(pred_for(rng, colref(i, c), c[1]))
    if not preds:
        i = rng.choice(items)
        c = rng.choice(i["cols"])
        preds.append(pred_for(rng, colref(i, c), c[1]))
    if len(preds) >= 2 and rng.random() < 0.2:
        head = f"({preds[0]} OR {preds[1]})"
        return " AND ".join([head] + preds[2:])
    if rng.random() < 0.08:
        return "NOT ((" + " AND ".join(preds) + ") IS NOT TRUE)"
    return " AND ".join(preds)


def build_select(rng, items):
    allc = [(i, c) for i in items for c in i["cols"]]
    n = min(len(allc), rng.randint(3, 6))
    picks = rng.sample(allc, n)
    exprs = []
    for i, c in picks:
        X = colref(i, c)
        r = rng.random()
        if c[1] == "int" and r < 0.15:
            exprs.append(f"coalesce({X}, -9)")
        elif r < 0.22:
            exprs.append(f"({X} IS NULL)")
        else:
            exprs.append(X)
    if rng.random() < 0.25:
        bases = [i for i in items if i["kind"] in BASE]
        if bases:
            exprs.append(f"coalesce({rng.choice(bases)['alias']}::text, '~')")
    return ", ".join(f"{e} AS c{j + 1}" for j, e in enumerate(exprs))


def plain_query(tree, sel, where, f):
    return f"SELECT {sel} FROM {render_from(tree, f)} WHERE {where}"


def grouped_query(rng, tree):
    items = tree[2]
    allc = [(i, c) for i in items for c in i["cols"]]
    g1 = rng.choice(allc)
    g2 = rng.choice(allc)
    ints = [(i, c) for (i, c) in allc if c[1] == "int"]
    sm = rng.choice(ints)
    G1, G2, S = colref(*g1), colref(*g2), colref(*sm)
    if G1 == G2:
        gs = f"GROUPING SETS (({G1}), ())"
        sel = f"{G1} AS c1, count(*) AS c2, sum({S}) AS c3"
    else:
        gs = rng.choice([f"GROUPING SETS (({G1}), ({G1}, {G2}), ())", f"ROLLUP ({G1}, {G2})",
                         f"CUBE ({G1}, {G2})"])
        sel = f"{G1} AS c1, {G2} AS c2, count(*) AS c3, sum({S}) AS c4, count({G2}) AS c5"
    return sel, gs


def diff(q, qf):
    return CTES + f"SELECT * FROM (({q}) EXCEPT ALL ({qf})) d1 UNION ALL SELECT * FROM (({qf}) EXCEPT ALL ({q})) d2"


def generate(rng):
    setup = schema(rng)
    ctr = [0]
    queries = []
    first = None
    for qi in range(3):
        tree = build_tree(rng, ctr)
        sel = build_select(rng, tree[2])
        where = build_where(rng, tree, allow_sys=(qi > 0))
        queries.append(plain_query(tree, sel, where, False))
        if qi == 0:
            first = (tree, sel, where)
    tree, sel, where = first
    queries.append({"sql": diff(plain_query(tree, sel, where, False), plain_query(tree, sel, where, True)),
                    "expect_empty": True})
    tree = build_tree(rng, ctr)
    where = build_where(rng, tree, allow_sys=False)
    if rng.random() < 0.5:
        sel, gs = grouped_query(rng, tree)
        q = f"SELECT {sel} FROM {render_from(tree, False)} WHERE {where} GROUP BY {gs}"
        qf = f"SELECT {sel} FROM {render_from(tree, True)} WHERE {where} GROUP BY {gs}"
    else:
        sel = build_select(rng, tree[2])
        q = plain_query(tree, sel, where, False)
        qf = plain_query(tree, sel, where, True)
    queries.append({"sql": diff(q, qf), "expect_empty": True})
    if rng.random() < 0.5:
        queries.append(f"SELECT count(*) AS c1 FROM {render_from(tree, False)} WHERE {build_where(rng, tree, True)}")
    return {"setup": setup, "queries": queries}

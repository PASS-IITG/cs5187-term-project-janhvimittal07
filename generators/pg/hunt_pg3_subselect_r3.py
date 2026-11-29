import random

META = {"name": "hunt_pg3_subselect_r3", "author_model": "claude-sonnet", "target": {},
        "hypothesis": "NOT IN -> anti-join conversion in convert_ANY_sublink_to_join trusts sublink_testexpr_is_not_nullable (outer side, via the global not-null hashtable) and query_outputs_are_not_nullable (inner side, via catalog attnullability and find_subquery_safe_quals). I expect breakage when NOT NULL is NOT VALID (nulls present), when sub-select outputs become NULL through outer joins, aggregates over empty input, GROUPING SETS, set-ops, CASE/COALESCE/boolean tests, or cross-type coercions, and when the outer Var is nullable through nesting or PlaceHolderVars. The new antijoin RTE (add_antijoin_rte) and NOT EXISTS pullup with PHVs above the anti join are also exercised, plus virtual generated columns in EXISTS.",
        "preconditions": "NOT IN / <> ALL / NOT (= ANY) with a single, row or RowCompare testexpr whose outer exprs are Var/Coalesce/Case/Relabel, whose inner operands are bare sublink Params, sub-selects without set-ops/grouping sets; NOT EXISTS with correlated WHERE; sublinks in WHERE and in ON of inner/left joins.",
        "description": "NOT IN/NOT EXISTS anti-join conversion with nullability-proof stress (NOT VALID not-null, outer-join nullable outputs, PHVs)"}


def generate(rng):
    na = rng.choice([0, 6, 15, 40, 3000])
    nb = rng.choice([0, 5, 12, 40, 2500])
    nc = rng.choice([0, 4, 10, 30, 2000])
    mod = rng.choice([3, 5, 9, 50])
    nvalid = rng.random() < 0.45

    setup = [
        "CREATE TABLE ta(id int PRIMARY KEY, x int NOT NULL, y int, s text, bx bigint NOT NULL)",
        "CREATE TABLE tb(id int, v int NOT NULL, w int, n numeric, f boolean NOT NULL DEFAULT true)",
        "CREATE TABLE tc(k int NOT NULL, z int, g int GENERATED ALWAYS AS (k * 2) VIRTUAL)",
    ]
    if na:
        setup.append(f"INSERT INTO ta SELECT i, i % {mod}, CASE WHEN i % 4 = 0 THEN NULL ELSE i % {mod + 1} END, "
                     f"CASE WHEN i % 5 = 0 THEN NULL ELSE 's' || (i % 4) END, (i % {mod})::bigint "
                     f"FROM generate_series(1, {na}) i")
        setup.append("INSERT INTO ta VALUES (-1, 32767, NULL, NULL, 2147483647), (-2, -32768, 0, 'z', -9223372036854775807)")
    if nb:
        setup.append(f"INSERT INTO tb SELECT i, i % {mod + 2}, CASE WHEN i % 3 = 0 THEN NULL ELSE i % {mod} END, "
                     f"CASE WHEN i % 6 = 0 THEN NULL ELSE (i % {mod})::numeric / 2 END, i % 2 = 0 "
                     f"FROM generate_series(1, {nb}) i")
    if nc:
        setup.append(f"INSERT INTO tc(k, z) SELECT i % {mod + 3}, CASE WHEN i % 5 = 0 THEN NULL ELSE i % {mod} END "
                     f"FROM generate_series(1, {nc}) i")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX tb_v ON tb(v)")
    if rng.random() < 0.4:
        setup.append("CREATE INDEX tc_k ON tc(k)")
    if nvalid:
        setup.append("ALTER TABLE tb ADD CONSTRAINT tb_w_nn NOT NULL w NOT VALID")
        setup.append("ALTER TABLE ta ADD CONSTRAINT ta_y_nn NOT NULL y NOT VALID")
        setup.append("ALTER TABLE tc ADD CONSTRAINT tc_z_nn NOT NULL z NOT VALID")
    setup += ["ANALYZE ta", "ANALYZE tb", "ANALYZE tc"]

    # (from template, outer expr candidates, select columns); {P} in ON replaced by predicate
    froms = [
        ("ta", ["ta.x", "ta.y", "ta.bx", "coalesce(ta.y, 0)", "ta.x::bigint", "ta.id"], "ta.id", False),
        ("ta LEFT JOIN tb ON ta.x = tb.v", ["tb.v", "tb.id", "tb.v::bigint", "ta.x", "tb.w", "coalesce(tb.v, -1)"], "ta.id, tb.id", False),
        ("ta FULL JOIN tb ON ta.x = tb.v", ["ta.x", "tb.v", "ta.id", "tb.id", "ta.bx"], "ta.id, tb.id", False),
        ("ta LEFT JOIN (tb LEFT JOIN tc ON tb.v = tc.k) ON ta.x = tb.id", ["tc.k", "tb.v", "ta.x", "tc.z"], "ta.id, tb.id", False),
        ("ta JOIN tb ON ta.x = tb.v", ["ta.x", "tb.v", "tb.id"], "ta.id, tb.id", False),
        ("ta LEFT JOIN (SELECT v AS sv, 1 AS one, coalesce(w, 0) AS cw FROM tb) s ON ta.x = s.sv",
         ["s.sv", "s.one", "ta.x", "s.cw"], "ta.id, s.sv", False),
        ("ta LEFT JOIN tb ON ta.x = tb.v AND {P}", ["tb.v", "ta.x", "tb.id", "ta.bx"], "ta.id, tb.id", True),
        ("ta JOIN tb ON ta.x = tb.v AND {P}", ["tb.v", "ta.x", "ta.bx"], "ta.id, tb.id", True),
        ("(SELECT tb.v AS v, tb.id AS bid FROM ta LEFT JOIN tb ON ta.x = tb.v) q", ["q.v", "q.bid"], "q.bid, q.v", False),
        ("(VALUES (1, 1), (2, NULL), (NULL, 3)) q(a, b) LEFT JOIN ta ON ta.x = q.a", ["q.a", "ta.x", "ta.id"], "q.a, q.b", False),
        ("ta LEFT JOIN tc ON tc.k = ta.x LEFT JOIN tb ON tb.v = tc.k", ["tc.k", "tb.v", "ta.x"], "ta.id, tc.k, tb.id", False),
    ]
    subs = [
        "SELECT sb.v FROM tb sb",
        "SELECT sb.w FROM tb sb",
        "SELECT sb.w FROM tb sb WHERE sb.w IS NOT NULL",
        "SELECT sc.k FROM tb sb LEFT JOIN tc sc ON sb.v = sc.k",
        "SELECT sc.k FROM tc sc RIGHT JOIN tb sb ON sb.v = sc.k",
        "SELECT sc.k FROM tc sc FULL JOIN tb sb ON sc.k = sb.v",
        "SELECT sb.v FROM tb sb LEFT JOIN tc sc ON sb.v = sc.k WHERE sc.z IS NULL",
        "SELECT min(sb.v) FROM tb sb WHERE sb.v > {c}",
        "SELECT sb.v FROM tb sb GROUP BY GROUPING SETS ((sb.v), ())",
        "SELECT sb.v FROM tb sb GROUP BY ROLLUP (sb.v)",
        "SELECT sb.v FROM tb sb GROUP BY sb.v",
        "SELECT sb.v FROM tb sb UNION ALL SELECT sc.z FROM tc sc",
        "SELECT sb.v FROM tb sb UNION SELECT sc.k FROM tc sc",
        "SELECT sb.v FROM tb sb WHERE sb.v = ta.x",
        "SELECT sb.v FROM tb sb WHERE sb.w IS NOT DISTINCT FROM ta.y",
        "SELECT sb.v::bigint FROM tb sb",
        "SELECT sb.n FROM tb sb",
        "SELECT sb.v::numeric FROM tb sb",
        "SELECT CASE WHEN sb.w > 1 THEN sb.v END FROM tb sb",
        "SELECT CASE WHEN sb.w > 1 THEN sb.v ELSE 0 END FROM tb sb",
        "SELECT coalesce(sb.w, sb.v) FROM tb sb",
        "SELECT sb.w FROM tb sb WHERE sb.w > {c}",
        "SELECT x FROM (VALUES (1), (2), (NULL)) q(x)",
        "SELECT x FROM (VALUES (1), (5), ({c})) q(x)",
        "SELECT count(*) FROM tb sb",
        "SELECT sum(sb.v) FROM tb sb GROUP BY sb.w",
        "SELECT sb.v FROM tb sb WHERE EXISTS (SELECT 1 FROM tc sc WHERE sc.k = sb.v)",
        "SELECT sum(sb.v) OVER (PARTITION BY sb.w) FROM tb sb",
        "SELECT sc.g FROM tc sc",
        "SELECT sc.z FROM tc sc WHERE sc.z IS NOT NULL",
        "SELECT sb.v FROM tb sb WHERE sb.f",
        "SELECT t.k FROM (SELECT sc.k FROM tc sc LEFT JOIN tb sb ON sb.v = sc.k) t",
        "SELECT g FROM generate_series(1, {c}) g",
    ]
    subs2 = [
        "SELECT sb.v, sb.w FROM tb sb",
        "SELECT sb.v, sb.id FROM tb sb",
        "SELECT sc.k, sb.v FROM tc sc LEFT JOIN tb sb ON sb.v = sc.k",
        "SELECT sb.v, sc.z FROM tb sb, tc sc WHERE sb.v = sc.k",
    ]
    bool_subs = ["SELECT sb.w > 1 FROM tb sb", "SELECT sb.f FROM tb sb", "SELECT (sb.w IS NULL) FROM tb sb"]

    def cst():
        return str(rng.choice([0, 1, 2, 3, 4, mod, -1, 100, 32767]))

    def pred_for(outs, ta_ok=True):
        """returns (pred, equivalent_pred_or_None)"""
        e = rng.choice(outs)
        kind = rng.randint(0, 9)
        if kind <= 4:
            s = rng.choice(subs).replace("{c}", cst())
            if "ta." in s and not ta_ok:
                s = "SELECT sb.v FROM tb sb"
            form = rng.choice(["{e} NOT IN ({s})", "{e} <> ALL ({s})", "NOT ({e} = ANY ({s}))", "NOT ({e} IN ({s}))"])
            if rng.random() < 0.15:
                form = "{e} NOT IN ({s})"
            p = form.replace("{e}", e).replace("{s}", s)
            return p, f"({e} IN ({s})) IS FALSE"
        if kind == 5:
            e2 = rng.choice(outs)
            s = rng.choice(subs2)
            p = f"({e}, {e2}) NOT IN ({s})"
            return p, f"(({e}, {e2}) IN ({s})) IS FALSE"
        if kind == 6:
            e2 = rng.choice(outs)
            s = rng.choice(subs2)
            op = rng.choice(["<", "<=", ">", ">="])
            p = f"NOT (({e}, {e2}) {op} ANY ({s}))"
            return p, f"((({e}, {e2}) {op} ANY ({s})) IS FALSE)"
        if kind == 7:
            e = rng.choice(["(ta.y IS NULL)", "(ta.x > 1)", "(ta.id IS NOT NULL)"])
            s = rng.choice(bool_subs)
            return f"{e} NOT IN ({s})", f"({e} IN ({s})) IS FALSE"
        # NOT EXISTS
        cor = rng.choice(["tc.k = ta.x", "tc.k = ta.y", "tc.z = ta.x", "tc.g = ta.x", "tc.k = ta.x AND tc.z IS NOT NULL",
                          "tc.k IS NOT DISTINCT FROM ta.y", "tc.k + 1 = ta.x"])
        inner = rng.choice(["tc", "tc LEFT JOIN tb ON tb.v = tc.k", "tc JOIN tb ON tb.v = tc.k"])
        s = f"SELECT 1 FROM {inner} WHERE {cor}"
        return f"NOT EXISTS ({s})", f"(EXISTS ({s})) IS FALSE"

    def build():
        ft, outs, cols, in_on = rng.choice(froms)
        p, eq = pred_for(outs, True)
        extra = rng.choice(["", "", " AND ta.x IS NOT NULL", " OR ta.y IS NULL", " AND coalesce(ta.y, -1) <> 3",
                            " AND ta.x < 1000000", " AND ta.s IS DISTINCT FROM 's1'"])
        if in_on:
            fr_main = ft.replace("{P}", p)
            fr_eq = ft.replace("{P}", eq)
            wh_main = wh_eq = ""
        else:
            fr_main = fr_eq = ft
            wh_main = f" WHERE ({p}){extra}"
            wh_eq = f" WHERE ({eq}){extra}"
        # ta may be absent from some FROMs ((SELECT ... ) q): fall back to safe version
        return fr_main, fr_eq, wh_main, wh_eq, cols, p

    qs = []
    fr_main, fr_eq, wh_main, wh_eq, cols, p = build()
    # reject shapes referencing ta in FROMs without ta
    def has_ta(f):
        return "ta" in f.replace("tab", "")
    attempts = 0
    while attempts < 20 and ("ta." in (wh_main + fr_main)) and not (" ta " in " " + fr_main.replace("(", " ").replace(")", " ") + " " or "ta LEFT" in fr_main or "JOIN ta" in fr_main or fr_main.startswith("ta")):
        fr_main, fr_eq, wh_main, wh_eq, cols, p = build()
        attempts += 1
    if attempts >= 20:
        fr_main = fr_eq = "ta"
        cols = "ta.id"
        wh_main = " WHERE ta.x NOT IN (SELECT sb.v FROM tb sb)"
        wh_eq = " WHERE (ta.x IN (SELECT sb.v FROM tb sb)) IS FALSE"

    q_main = f"SELECT {cols} FROM {fr_main}{wh_main}"
    q_eq = f"SELECT {cols} FROM {fr_eq}{wh_eq}"
    qs.append(q_main)
    qs.append(f"SELECT count(*) FROM {fr_main}{wh_main}")
    qs.append({"sql": f"(({q_main}) EXCEPT ALL ({q_eq})) UNION ALL (({q_eq}) EXCEPT ALL ({q_main}))",
               "expect_empty": True})

    # extra queries (after the 3 deterministic ones, count varies 0-3)
    extra_n = rng.randint(0, 3)
    for _ in range(extra_n):
        f2, f2e, w2, w2e, c2, p2 = build()
        if "ta." in (w2 + f2) and not (f2.startswith("ta") or "JOIN ta" in f2 or "ta LEFT" in f2):
            continue
        shape = rng.randint(0, 3)
        if shape == 0:
            qs.append(f"SELECT DISTINCT {c2} FROM {f2}{w2}")
        elif shape == 1:
            qs.append(f"SELECT count(*), count({c2.split(',')[0]}) FROM {f2}{w2}")
        elif shape == 2:
            qs.append(f"SELECT {c2} FROM {f2}{w2} ORDER BY {c2}")
        else:
            qs.append(f"SELECT {c2} FROM {f2}{w2.replace('WHERE', 'WHERE NOT (', 1)}) " if False else
                      f"SELECT {c2} FROM {f2}{w2} ORDER BY 1")
    return {"setup": setup, "queries": qs}

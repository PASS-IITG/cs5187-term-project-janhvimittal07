import random

META = {
    "name": "hunt_pg4_f_improve_performance_internal_row_r1",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "c456e39113 rewrote slot_deform_heap_tuple(): a 'guaranteed' prefix of NOT NULL byval "
        "columns is fetched via attcacheoff without NULL checks or natts lookup, the NULL bitmap is "
        "expanded 8 bytes at a time by populate_isnull_array() and re-applied over ALL attributes on "
        "every incremental deform, first_null_attr() scans bytes, and missing attributes are refilled "
        "from the tuple's natts. Neighbours of the fixed bugs (grouping-sets manual NULLs, "
        "missing-attr overwrite, virtual generated columns) should exist where tuples are deformed "
        "incrementally in several passes (quals on low columns, projection of high columns, "
        "grouping sets, hash agg spill) on tables whose column count straddles multiples of 8, "
        "that mix guaranteed NOT NULL prefixes with ADD COLUMN ... DEFAULT (atthasmissing), "
        "dropped columns, virtual generated columns and varlena columns, and where a stale "
        "attcacheoff/firstNonGuaranteedAttr would make values come out of the wrong offset."
    ),
    "preconditions": (
        "Heap scans (seq/index/bitmap/tid) whose slots carry TTS_FLAG_OBEYS_NOT_NULL_CONSTRAINTS; "
        "NOT NULL byval prefix columns; tuples with and without NULLs; tuple natts smaller than "
        "the descriptor's natts (columns added after rows existed); several deform passes per tuple."
    ),
    "description": "wide tables with NOT NULL prefixes, nulls at 8-column boundaries, missing/dropped/virtual cols; compared against a plain copy",
}

BYVAL = [("int", "INTEGER"), ("bigint", "BIGINT"), ("smallint", "SMALLINT"),
         ("boolean", "BOOLEAN"), ("double precision", "DOUBLE PRECISION"),
         ("real", "REAL"), ("date", "DATE"), ("timestamptz", "TIMESTAMPTZ")]
VARLEN = [("text", "TEXT"), ("numeric", "NUMERIC"), ("int[]", "INTEGER[]"),
          ("jsonb", "JSONB"), ("bytea", "BYTEA")]
FIXREF = [("uuid", "UUID"), ("char(3)", "CHAR(3)"), ("interval", "INTERVAL"), ("timetz", "TIMETZ")]


def _val_expr(sqlt, i_expr, rng):
    # deterministic value from row number i
    if sqlt == "int":
        return f"({i_expr} * 7 - 3000)"
    if sqlt == "bigint":
        return f"({i_expr}::bigint * 100003)"
    if sqlt == "smallint":
        return f"(({i_expr} % 30000) - 15000)::smallint"
    if sqlt == "boolean":
        return f"({i_expr} % 3 = 0)"
    if sqlt == "double precision":
        return f"({i_expr} / 7.0)::float8"
    if sqlt == "real":
        return f"({i_expr} % 97 / 3.0)::real"
    if sqlt == "date":
        return f"(date '2000-01-01' + {i_expr})"
    if sqlt == "timestamptz":
        return f"(timestamptz '2001-01-01 00:00:00+00' + {i_expr} * interval '1 hour')"
    if sqlt == "text":
        return f"repeat(chr(97 + {i_expr} % 26), 1 + {i_expr} % {rng.choice([3, 20, 140])})"
    if sqlt == "numeric":
        return f"({i_expr} * 1.25)::numeric"
    if sqlt == "int[]":
        return f"ARRAY[{i_expr}, {i_expr} % 5]"
    if sqlt == "jsonb":
        return f"jsonb_build_object('k', {i_expr} % 11)"
    if sqlt == "bytea":
        return f"decode(lpad(to_hex({i_expr} % 4096), 4, '0'), 'hex')"
    if sqlt == "uuid":
        return f"('00000000-0000-0000-0000-' || lpad(to_hex({i_expr}), 12, '0'))::uuid"
    if sqlt == "char(3)":
        return f"(chr(65 + {i_expr} % 26) || 'x')::char(3)"
    if sqlt == "interval":
        return f"({i_expr} * interval '1 minute')"
    if sqlt == "timetz":
        return f"(time '00:00' + {i_expr} * interval '1 second')::timetz"
    return str(i_expr)


def _nullify(expr, i_expr, mod, res):
    return f"CASE WHEN {i_expr} % {mod} = {res} THEN NULL ELSE {expr} END"


def generate(rng):
    setup = []
    queries = []
    nrows = rng.choice([0, 3, 40, 3000, 6000]) if rng.random() < 0.15 else rng.choice([40, 3000, 6000])

    # ---- design the column list ----
    n_guar = rng.choice([0, 1, 3, 7, 8, 9, 15, 16, 17])
    n_rest = rng.choice([1, 2, 6, 7, 8, 9, 15, 16, 17, 23, 24, 25]) 
    cols = []  # (name, sqltype, edgekey, notnull, nullmod)
    for k in range(n_guar):
        t, ek = rng.choice(BYVAL)
        cols.append((f"g{k}", t, ek, True, None))
    for k in range(n_rest):
        r = rng.random()
        if r < 0.45:
            t, ek = rng.choice(BYVAL)
        elif r < 0.8:
            t, ek = rng.choice(VARLEN)
        else:
            t, ek = rng.choice(FIXREF)
        nn = rng.random() < 0.25
        nullmod = None if nn else rng.choice([None, 2, 3, 5, 8, 9, 17])
        cols.append((f"c{k}", t, ek, nn, nullmod))

    use_drop = rng.random() < 0.4 and len(cols) > 2
    use_virtual = rng.random() < 0.3
    n_added = rng.choice([0, 0, 1, 2, 3, 8, 9])

    # ---- base table ----
    coldefs = []
    for (nm, t, ek, nn, nullmod) in cols:
        coldefs.append(f"{nm} {t}{' NOT NULL' if nn else ''}")
    coldefs.insert(0, "id int PRIMARY KEY")
    if use_drop:
        coldefs.insert(rng.randint(1, len(coldefs)), "dropme int")
    if use_virtual:
        src = rng.choice([c for c in cols if c[1] in ("int", "bigint", "smallint")] or [None])
        vexpr = f"({src[0]}::bigint + 1)" if src else "(id + 1)"
        vnn = " NOT NULL" if (src is None or src[3]) and rng.random() < 0.5 else ""
        coldefs.insert(rng.randint(1, len(coldefs)), f"v bigint GENERATED ALWAYS AS {vexpr} VIRTUAL{vnn}")
    setup.append(f"CREATE TABLE t ({', '.join(coldefs)})")

    def insert_rows(lo, hi, cols_now):
        names = ["id"]
        exprs = ["i"]
        for (nm, t, ek, nn, nullmod) in cols_now:
            e = _val_expr(t, "i", rng)
            if nullmod is not None:
                e = _nullify(e, "i", nullmod, rng.randint(0, nullmod - 1))
            names.append(nm)
            exprs.append(e)
        return (f"INSERT INTO t ({', '.join(names)}) SELECT {', '.join(exprs)} "
                f"FROM generate_series({lo}, {hi}) AS g(i)")

    half = nrows // 2 if n_added else nrows
    if half > 0:
        setup.append(insert_rows(1, half, cols))
    # edge-value rows
    edge_id = 1000000
    if nrows > 0:
        for rep in range(rng.choice([1, 2, 3])):
            names = ["id"]
            vals = [str(edge_id)]
            edge_id += 1
            for (nm, t, ek, nn, nullmod) in cols:
                names.append(nm)
                if not nn and rng.random() < 0.3:
                    vals.append("NULL")
                else:
                    vals.append(f"({rng.choice(EDGES[ek])})::{t}")
            setup.append(f"INSERT INTO t ({', '.join(names)}) VALUES ({', '.join(vals)})")
    if use_drop:
        setup.append("ALTER TABLE t DROP COLUMN dropme")

    # ---- columns added after rows exist (atthasmissing / short tuples) ----
    added = []
    for k in range(n_added):
        t, ek = rng.choice(BYVAL + VARLEN[:2])
        mode = rng.choice(["default", "default_nn", "nodefault"])
        nm = f"a{k}"
        if mode == "default":
            dv = rng.choice(EDGES[ek])
            setup.append(f"ALTER TABLE t ADD COLUMN {nm} {t} DEFAULT ({dv})::{t}")
            added.append((nm, t, ek, False, None))
        elif mode == "default_nn":
            dv = rng.choice(EDGES[ek])
            setup.append(f"ALTER TABLE t ADD COLUMN {nm} {t} NOT NULL DEFAULT ({dv})::{t}")
            added.append((nm, t, ek, True, None))
        else:
            setup.append(f"ALTER TABLE t ADD COLUMN {nm} {t}")
            added.append((nm, t, ek, False, rng.choice([2, 3, 7])))
    allcols = cols + added
    if n_added and nrows - half > 0:
        setup.append(insert_rows(half + 1, nrows, allcols))
    if n_added and rng.random() < 0.3:
        # partial update => mix of short and full-width tuples, plus HOT chains
        setup.append(f"UPDATE t SET id = id WHERE id % {rng.choice([2, 5, 11])} = 0")
    if rng.random() < 0.2:
        setup.append("DELETE FROM t WHERE id % 13 = 4")

    # indexes to get index / bitmap scans
    idx_cols = [c for c in allcols if c[1] in ("int", "bigint", "smallint", "date", "text")]
    if idx_cols:
        ic = rng.choice(idx_cols)
        setup.append(f"CREATE INDEX t_i1 ON t ({ic[0]})")
    setup.append("ANALYZE t")

    # ---- reference copy: no constraints, no missing attrs, no dropped cols ----
    sel_names = ["id"] + [c[0] for c in allcols] + (["v"] if use_virtual else [])
    setup.append(f"CREATE TABLE r AS SELECT {', '.join(sel_names)} FROM t")
    setup.append("ANALYZE r")

    # ---- predicates ----
    def pred(tab):
        c = rng.choice(allcols) if allcols else None
        options = [f"{tab}.id % 4 <> 1"]
        if c:
            nm = f"{tab}.{c[0]}"
            options += [f"{nm} IS NULL", f"{nm} IS NOT NULL",
                        f"{nm} IS DISTINCT FROM ({rng.choice(EDGES[c[2]])})::{c[1]}",
                        f"NOT ({nm} IS NOT DISTINCT FROM ({rng.choice(EDGES[c[2]])})::{c[1]})"]
            if c[1] in ("int", "bigint", "smallint"):
                options += [f"COALESCE({nm}, 0) > 0", f"{nm} < {rng.choice(EDGES[c[2]])}",
                            f"{nm} IN (SELECT x.{c[0]} FROM r x WHERE x.id % 3 = 0)",
                            f"CASE WHEN {nm} IS NULL THEN {tab}.id % 2 = 0 ELSE {nm} % 2 = 0 END"]
        if use_virtual:
            options += [f"{tab}.v IS NULL", f"{tab}.v > 10"]
        return rng.choice(options)

    hi = [c[0] for c in allcols[-3:]]
    lo = [c[0] for c in allcols[:2]]
    proj = ", ".join(["id"] + lo + hi + (["v"] if use_virtual else []))

    def text_proj(tab):
        parts = [f"{tab}.id"] + [f"({tab}.{n})::text" for n in lo + hi]
        if use_virtual:
            parts.append(f"{tab}.v::text")
        return ", ".join(parts)

    w = pred("t")
    w_r = w.replace("t.", "r.")
    # 1: low column qual, high columns projected (incremental deform)
    queries.append(f"SELECT {text_proj('t')} FROM t WHERE {w}")
    # 2: aggregate over all columns with grouping sets
    gcol = rng.choice(allcols)[0] if allcols else "id"
    hcol = allcols[-1][0] if allcols else "id"
    queries.append(
        f"SELECT {gcol}::text AS g, ({hcol})::text AS h, count(*), count({hcol}) "
        f"FROM t WHERE {pred('t')} GROUP BY GROUPING SETS (({gcol}), ({gcol}, {hcol}), ())")
    # 3: whole-row & composite field access via ROW()/record
    queries.append(
        f"SELECT t.id, (t.*)::text FROM t WHERE {w}")
    # 4: self-check against plain copy (all columns, as text)
    allnames = ["id"] + [c[0] for c in allcols] + (["v"] if use_virtual else [])
    tl_t = ", ".join(f"t.{n}::text" for n in allnames)
    tl_r = ", ".join(f"r.{n}::text" for n in allnames)
    queries.append({"sql": (
        f"(SELECT {tl_t} FROM t WHERE {w} EXCEPT ALL SELECT {tl_r} FROM r WHERE {w_r}) "
        f"UNION ALL "
        f"(SELECT {tl_r} FROM r WHERE {w_r} EXCEPT ALL SELECT {tl_t} FROM t WHERE {w})"),
        "expect_empty": True})
    # 5: join t to r on id with hash join / merge join, compare high columns
    if allcols:
        cc = rng.choice(allcols)[0]
        queries.append({"sql": (
            f"SELECT t.id FROM t JOIN r ON r.id = t.id "
            f"WHERE (t.{cc}) IS DISTINCT FROM (r.{cc}) OR (t.*)::text IS DISTINCT FROM (r.*)::text"),
            "expect_empty": True})
    # 6: hash agg on many columns (spill-prone) and ROW() field extraction
    if allcols:
        rc = allcols[rng.randrange(len(allcols))][0]
        queries.append(
            f"SELECT count(*), count(DISTINCT x) FROM ("
            f"SELECT (ROW(t.id, {', '.join('t.' + c[0] for c in allcols)})::text) AS x "
            f"FROM t WHERE {pred('t')} AND t.{rc} IS NOT DISTINCT FROM t.{rc}) s")
    return {"setup": setup, "queries": queries[:6]}

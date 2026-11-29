import random

META = {
    "name": "hunt_pg4_f_improve_performance_internal_row_r2",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "c456e39113 rewrote slot_deform_heap_tuple around three precomputed facts: attcacheoff from TupleDescFinalize() "
        "(stopping at the first varlena or virtual generated column), firstNonGuaranteedAttr (NOT NULL constraints that are "
        "VALID, byval, fixed-width, not atthasmissing, not dropped, and not virtual) and a bytewise first_null_attr/"
        "populate_isnull_array that rewrites up to 8 isnull entries at a time, including entries past natts. A table "
        "with a history breaks these assumptions. Its tuples have different natts (ADD COLUMN with and without fast "
        "defaults), contain dropped columns inside the NOT NULL prefix, hold virtual or stored generated columns, have "
        "NOT NULL changed afterwards (DROP NOT NULL then new NULL rows, SET NOT NULL, NOT NULL ... NOT VALID over "
        "existing NULLs, a type rewrite), and are deformed incrementally (a scan qual on an early column, then a "
        "projection, hash key or Sort on a late one). A wrong cached offset, a stale guaranteed prefix or a clobbered "
        "isnull or missing-value entry gives wrong values. Comparing against a plain all-nullable reference table with "
        "the same logical rows exposes that. MinimalTuple paths (Sort, Hash, CTE, Gather) carry cstring columns "
        "produced by textout(), and ROW() records with cstring fields go through record_out and FieldSelect."
    ),
    "preconditions": (
        "Heap scans (seq, index, bitmap, tid) of a table whose relcache tupdesc has a NOT NULL byval prefix "
        "(TTS_FLAG_OBEYS_NOT_NULL_CONSTRAINTS slots), tuples with HEAP_HASNULL and first NULLs at varying byte "
        "boundaries, natts below the descriptor's natts (missing attrs), attisdropped and virtual generated columns, "
        "and queries that deform in several passes or through MinimalTuple slots."
    ),
    "description": "history-laden table vs plain reference table: deform correctness under NOT NULL prefix / missing attrs / dropped / generated cols",
}

BYVAL = ["SMALLINT", "INTEGER", "BIGINT", "DOUBLE PRECISION", "REAL", "BOOLEAN", "DATE",
         "TIMESTAMP", "TIMESTAMPTZ", "TIME", '"char"']
FIXREF = ["UUID", "INTERVAL", "TIMETZ"]
VARL = ["TEXT", "NUMERIC", "NUMERIC(10,2)", "BYTEA", "INTEGER[]", "JSONB", "CHAR(3)", "VARCHAR(3)", "INT4RANGE"]
ALLT = BYVAL + FIXREF + VARL
INDEXABLE = BYVAL + ["UUID", "INTERVAL", "NUMERIC", "TIMETZ"]

BASE = {
    "SMALLINT": ["0", "1", "-1", "7", "32767", "-32768"],
    "INTEGER": ["0", "1", "-1", "42", "2147483647", "-2147483647"],
    "BIGINT": ["0", "-1", "9223372036854775807", "123456789012"],
    "DOUBLE PRECISION": ["0", "'-0'", "'NaN'", "1.5", "'Infinity'", "1e300"],
    "REAL": ["0", "'NaN'", "2.5", "'-Infinity'"],
    "BOOLEAN": ["true", "false"],
    "DATE": ["'2020-02-29'", "'infinity'", "'1999-12-31'"],
    "TIMESTAMP": ["'2020-02-29 12:00'", "'-infinity'", "'1970-01-01 00:00'"],
    "TIMESTAMPTZ": ["'2020-02-29 12:00+00'", "'infinity'", "'1999-12-31 23:59:59+05'"],
    "TIME": ["'00:00'", "'23:59:59.999999'", "'12:34'"],
    '"char"': ["'a'", "'Z'", "' '"],
    "UUID": ["'00000000-0000-0000-0000-000000000000'", "'ffffffff-ffff-ffff-ffff-ffffffffffff'",
             "'12345678-1234-1234-1234-123456789abc'"],
    "INTERVAL": ["'1 day'", "'-1 mon'", "'0'", "'178000000 years'"],
    "TIMETZ": ["'00:00:00+00'", "'12:34:56-05'", "'23:59:59+14'"],
    "TEXT": ["''", "'a'", "'ǅx'", "repeat('zq', 1500)", "repeat(md5('k'), 90)"],
    "NUMERIC": ["0", "1.0", "1.00", "'NaN'", "-0.5"],
    "NUMERIC(10,2)": ["0", "12.34", "-99999999.99"],
    "BYTEA": ["'\\x'", "'\\xdeadbeef'"],
    "INTEGER[]": ["'{}'", "'{1,NULL,3}'", "'{1,2}'"],
    "JSONB": ["'{}'", "'[1,2]'", "'{\"a\": null}'"],
    "CHAR(3)": ["'a'", "'abc'", "''"],
    "VARCHAR(3)": ["'a'", "'abc'", "''"],
    "INT4RANGE": ["'[1,5)'", "'empty'", "'(,)'", "'[-2147483648,0)'"],
}


def _fill(ty, g):
    if ty == "SMALLINT":
        e = f"((({g}) % 30001) - 15000)"
    elif ty == "INTEGER":
        e = f"(({g}) * 7919 % 100003)"
    elif ty == "BIGINT":
        e = f"(({g})::bigint * 1000003)"
    elif ty == "DOUBLE PRECISION":
        e = f"(({g})::float8 / 7)"
    elif ty == "REAL":
        e = f"(({g})::real / 3)"
    elif ty == "BOOLEAN":
        e = f"(({g}) % 3 = 0)"
    elif ty == "DATE":
        e = f"(date '2000-01-01' + ({g}))"
    elif ty == "TIMESTAMP":
        e = f"(timestamp '2000-01-01' + ({g}) * interval '1 hour')"
    elif ty == "TIMESTAMPTZ":
        e = f"(timestamptz '2000-01-01 00:00+00' + ({g}) * interval '1 minute')"
    elif ty == "TIME":
        e = f"(time '00:00' + ({g}) * interval '1 second')"
    elif ty == '"char"':
        e = f"chr(65 + ({g}) % 26)"
    elif ty == "UUID":
        e = f"md5(({g})::text)"
    elif ty == "INTERVAL":
        e = f"(({g}) * interval '1 day 1 second')"
    elif ty == "TIMETZ":
        e = f"((time '00:00' + ({g}) * interval '1 second')::text || '+03')"
    elif ty == "TEXT":
        e = f"(CASE WHEN ({g}) % 97 = 0 THEN repeat(md5(({g})::text), 120) ELSE 'v' || ({g}) END)"
    elif ty in ("NUMERIC", "NUMERIC(10,2)"):
        e = f"(({g})::numeric / 7)"
    elif ty == "BYTEA":
        e = f"decode(md5(({g})::text), 'hex')"
    elif ty == "INTEGER[]":
        e = f"ARRAY[({g}), ({g}) % 5]"
    elif ty == "JSONB":
        e = f"jsonb_build_object('k', ({g}), 'b', ({g}) % 2 = 0)"
    elif ty == "CHAR(3)":
        e = f"((({g}) % 1000)::text)"
    elif ty == "VARCHAR(3)":
        e = f"left(({g})::text, 3)"
    elif ty == "INT4RANGE":
        e = f"int4range(({g}), ({g}) + ({g}) % 4)"
    else:
        e = f"({g})"
    return f"CAST({e} AS {ty})"


def _pool(ty):
    pool = list(BASE.get(ty, ["0"]))
    for e in EDGES.get(ty, ()):
        if isinstance(e, str) and e.strip().upper() != "NULL" and "%" not in e:
            pool.append(e)
    return pool


def _lit(rng, ty, pnull=0.0):
    if pnull > 0 and rng.random() < pnull:
        return "NULL"
    return f"CAST({rng.choice(_pool(ty))} AS {ty})"


def generate(rng):
    natts_target = rng.choice([7, 8, 9, 15, 16, 17, 24, 25, 33])
    n_add = rng.randint(0, 3)
    n_gen = rng.choice([0, 0, 1, 2])
    n_junk = rng.choice([0, 1, 1, 2])
    n_base = max(3, natts_target - n_add - n_gen)
    prefix = rng.randint(0, min(12, n_base - 1))

    cols = []
    for i in range(n_base):
        if i < prefix:
            ty, nn = rng.choice(BYVAL), True
        elif i == prefix:
            ty, nn = rng.choice(FIXREF + VARL), rng.random() < 0.3
        else:
            ty, nn = rng.choice(ALLT), rng.random() < 0.15
        cols.append({"name": f"c{i}", "ty": ty, "nn": nn, "kind": "plain", "base": True,
                     "nonull": nn or rng.random() < 0.2, "default": None, "m": rng.choice([2, 3, 5, 7, 11, 13]),
                     "r": 0, "gensrc": False})
    idpos = 0 if rng.random() < 0.6 else rng.randrange(n_base)
    cols[idpos].update({"name": "id", "ty": "INTEGER", "nn": True, "nonull": True})
    for c in cols:
        c["r"] = rng.randrange(c["m"])

    # generated columns over integer-typed sources
    srcs = [c for c in cols if c["ty"] in ("SMALLINT", "INTEGER", "BIGINT")]
    for k in range(n_gen):
        if not srcs:
            break
        s = rng.choice(srcs)
        s["gensrc"] = True
        gty = "BIGINT" if s["ty"] == "BIGINT" else "INTEGER"
        g = {"name": f"g{k}", "ty": gty, "kind": "gen", "src": s["name"], "virtual": rng.random() < 0.7,
             "nn": s["nn"] and rng.random() < 0.5, "base": True, "nonull": False, "default": None, "gensrc": False}
        cols.insert(rng.randint(0, len(cols)), g)
    for k in range(n_junk):
        j = {"name": f"j{k}", "ty": rng.choice(ALLT), "kind": "junk", "nn": rng.random() < 0.3, "base": True,
             "nonull": False, "default": None, "m": 3, "r": 1, "gensrc": False}
        j["nonull"] = j["nn"]
        cols.insert(rng.randint(0, len(cols)), j)

    def coldef(c):
        if c["kind"] == "gen":
            d = f"{c['name']} {c['ty']} GENERATED ALWAYS AS (({c['src']}) / 2) {'VIRTUAL' if c['virtual'] else 'STORED'}"
        else:
            d = f"{c['name']} {c['ty']}"
            if c.get("default") is not None:
                d += f" DEFAULT {c['default']}"
        if c["nn"]:
            d += " NOT NULL"
        return d

    setup = ["CREATE TABLE t (" + ", ".join(coldef(c) for c in cols) + ")"]
    present = [c for c in cols]          # physical columns currently in t (excl. dropped)
    rows = []                            # logical literal rows: dict name -> sql
    fillers = []                         # (n, base, dict name -> expr)
    state = {"nextid": 1, "batch": 0, "filltotal": 0}

    def insert_batch(pnull_hint=None):
        state["batch"] += 1
        ins_cols = [c for c in present if c["kind"] != "gen"]
        names = ", ".join(c["name"] for c in ins_cols)
        k = rng.choice([0, 1, 3, 6, 10])
        pnull = pnull_hint if pnull_hint is not None else rng.choice([0.1, 0.3, 0.6, 0.95])
        vals = []
        for ri in range(k):
            mode = rng.random()
            row = {}
            tup = []
            for c in ins_cols:
                if c["name"] == "id":
                    v = str(state["nextid"])
                    state["nextid"] += 1
                elif c["nn"] or c["nonull"]:
                    v = _lit(rng, c["ty"])
                elif mode < 0.12:
                    v = "NULL"
                elif mode < 0.22:
                    v = _lit(rng, c["ty"])
                else:
                    v = _lit(rng, c["ty"], pnull)
                tup.append(v)
                if c["kind"] == "plain":
                    row[c["name"]] = v
            rows.append(row)
            vals.append("(" + ", ".join(tup) + ")")
        if vals:
            setup.append(f"INSERT INTO t ({names}) VALUES " + ", ".join(vals))
        n = rng.choice([0, 0, 40, 1500, 4000])
        if state["filltotal"] + n > 5200:
            n = 0
        if n:
            state["filltotal"] += n
            base = 100000 * state["batch"]
            exprs = {}
            parts = []
            for c in ins_cols:
                if c["name"] == "id":
                    e = f"({base} + g)"
                else:
                    e = _fill(c["ty"], "g")
                    if not (c["nn"] or c["nonull"]):
                        e = f"CASE WHEN g % {c['m']} = {c['r']} THEN NULL ELSE {e} END"
                parts.append(e)
                if c["kind"] == "plain":
                    exprs[c["name"]] = e
            fillers.append((n, base, exprs))
            setup.append(f"INSERT INTO t ({names}) SELECT " + ", ".join(parts) + f" FROM generate_series(1, {n}) g")

    insert_batch()
    for c in [c for c in present if c["kind"] == "junk"]:
        setup.append(f"ALTER TABLE t DROP COLUMN {c['name']}")
        present.remove(c)
    if rng.random() < 0.5:
        insert_batch()

    for k in range(n_add):
        if rng.random() < 0.2 and srcs:
            s = rng.choice(srcs)
            s["gensrc"] = True
            gty = "BIGINT" if s["ty"] == "BIGINT" else "INTEGER"
            g = {"name": f"v{k}", "ty": gty, "kind": "gen", "src": s["name"], "virtual": True,
                 "nn": False, "base": False, "nonull": False, "default": None, "gensrc": False}
            setup.append(f"ALTER TABLE t ADD COLUMN {coldef(g)}")
            present.append(g)
        else:
            ty = rng.choice(BYVAL + BYVAL + FIXREF + VARL)
            dflt = _lit(rng, ty) if rng.random() < 0.6 else None
            nn = dflt is not None and rng.random() < 0.4
            c = {"name": f"n{k}", "ty": ty, "nn": nn, "kind": "plain", "base": False,
                 "nonull": nn or (dflt is not None and rng.random() < 0.3), "default": dflt,
                 "m": rng.choice([2, 3, 4, 8]), "r": 0, "gensrc": False}
            setup.append(f"ALTER TABLE t ADD COLUMN {coldef(c)}")
            present.append(c)
        if rng.random() < 0.7:
            insert_batch()

    plain = [c for c in present if c["kind"] == "plain"]
    if rng.random() < 0.25:
        cand = [c for c in plain if c["ty"] in ("SMALLINT", "INTEGER") and c["name"] != "id" and not c["gensrc"]]
        if cand:
            c = rng.choice(cand)
            setup.append(f"ALTER TABLE t ALTER COLUMN {c['name']} TYPE BIGINT")
            c["ty"] = "BIGINT"
    if rng.random() < 0.35:
        cand = [c for c in plain if c["nn"] and c["name"] != "id" and not c["gensrc"]]
        if cand:
            c = rng.choice(cand)
            setup.append(f"ALTER TABLE t ALTER COLUMN {c['name']} DROP NOT NULL")
            c["nn"] = False
            c["nonull"] = False
            insert_batch(rng.choice([0.5, 0.9]))
    if rng.random() < 0.4:
        cand = [c for c in plain if not c["nn"] and c["nonull"] and (c["base"] or c["default"] is not None)]
        if cand:
            c = rng.choice(cand)
            setup.append(f"ALTER TABLE t ALTER COLUMN {c['name']} SET NOT NULL")
            c["nn"] = True
    if rng.random() < 0.5:
        c = rng.choice(plain)
        setup.append(f"UPDATE t SET {c['name']} = {c['name']} WHERE id % {rng.choice([2, 3, 4])} = {rng.randint(0, 1)}")
    updates = []
    if rng.random() < 0.4:
        cand = [c for c in plain if c["name"] != "id" and not c["gensrc"]]
        if cand:
            c = rng.choice(cand)
            v = _lit(rng, c["ty"], 0.0 if c["nn"] else 0.4)
            u = f"SET {c['name']} = {v} WHERE id % {rng.choice([3, 5, 7])} = {rng.randint(0, 2)}"
            updates.append(u)
            setup.append(f"UPDATE t {u}")
    if rng.random() < 0.3:
        cand = [c for c in plain if not c["nn"]]
        if cand:
            c = rng.choice(cand)
            setup.append(f"ALTER TABLE t ADD CONSTRAINT nv_{c['name']} NOT NULL {c['name']} NOT VALID")

    final = present
    byname = {c["name"]: c for c in final}
    idxcands = [c for c in final if c["kind"] == "plain" and c["ty"] in INDEXABLE and c["name"] != "id"]
    ic = rng.choice(idxcands) if idxcands else None
    inc = rng.choice(idxcands) if idxcands else None
    setup.append("CREATE UNIQUE INDEX t_id ON t (id)")
    if ic is not None:
        if inc is not None and inc is not ic:
            setup.append(f"CREATE INDEX t_ic ON t ({ic['name']}) INCLUDE ({inc['name']})")
        else:
            setup.append(f"CREATE INDEX t_ic ON t ({ic['name']})")
    setup.append("ANALYZE t")

    # reference table: same logical rows, plain layout, no constraints
    def dexpr(c):
        return c["default"] if c["default"] is not None else "NULL"

    def rval(c, row):
        if c["kind"] == "gen":
            return f"(({rval(byname[c['src']], row)}) / 2)"
        return row.get(c["name"], dexpr(c))

    setup.append("CREATE TABLE tref (" + ", ".join(f"{c['name']} {c['ty']}" for c in final) + ")")
    allnames = ", ".join(c["name"] for c in final)
    for i in range(0, len(rows), 20):
        chunk = rows[i:i + 20]
        setup.append(f"INSERT INTO tref ({allnames}) VALUES " +
                     ", ".join("(" + ", ".join(rval(c, r) for c in final) + ")" for r in chunk))
    for (n, base, exprs) in fillers:
        setup.append(f"INSERT INTO tref ({allnames}) SELECT " + ", ".join(rval(c, exprs) for c in final) +
                     f" FROM generate_series(1, {n}) g")
    for u in updates:
        setup.append(f"UPDATE tref {u}")
    setup.append("CREATE UNIQUE INDEX tref_id ON tref (id)")
    if ic is not None:
        if inc is not None and inc is not ic:
            setup.append(f"CREATE INDEX tref_ic ON tref ({ic['name']}) INCLUDE ({inc['name']})")
        else:
            setup.append(f"CREATE INDEX tref_ic ON tref ({ic['name']})")
    setup.append("ANALYZE tref")

    # ---------------- queries ----------------
    L = final
    half = L[len(L) // 2:] or L
    late = rng.choice(half)
    late2 = rng.choice(L)
    lname, l2name = late["name"], late2["name"]

    def atom(c, pre):
        ref = f"{pre}{c['name']}"
        l1, l2 = _lit(rng, c["ty"]), _lit(rng, c["ty"])
        return rng.choice([
            f"{ref} IS NULL", f"{ref} IS NOT NULL", f"{ref} = {l1}", f"{ref} < {l1}",
            f"{ref} IS DISTINCT FROM {l1}", f"NOT ({ref} IS NOT DISTINCT FROM {l1})",
            f"COALESCE({ref}, {l1}) = {l2}", f"{ref} IN ({l1}, {l2})", f"{ref} NOT IN ({l1}, {l2})",
            f"(CASE WHEN {ref} IS NULL THEN {pre}id % 3 = 0 ELSE {ref} <> {l1} END)",
            f"({ref} IS NULL) = ({pre}id % 2 = 0)",
        ])

    def pred(pre=""):
        a = [atom(rng.choice(half if rng.random() < 0.6 else L), pre) for _ in range(rng.choice([1, 1, 2, 3]))]
        out = a[0]
        for x in a[1:]:
            out = f"({out}) {rng.choice(['AND', 'OR'])} ({x})"
        return out

    def diff(fn):
        qt, qr = fn("t"), fn("tref")
        return {"sql": f"(({qt}) EXCEPT ALL ({qr})) UNION ALL (({qr}) EXCEPT ALL ({qt}))", "expect_empty": True}

    queries = []
    if rng.random() < 0.6:
        queries.append(f"SELECT id, {lname}, {l2name} FROM t WHERE {pred()}")
    else:
        queries.append(f"SELECT a.id, b.{lname}, a.{l2name} FROM t a LEFT JOIN t b ON b.id = a.id + 1 WHERE {pred('b.')}")
    pb = pred()
    tc = ", ".join(f"t.{c['name']}" for c in L)
    rc = ", ".join(f"r.{c['name']}" for c in L)
    queries.append({"sql": f"SELECT coalesce(t.id, r.id) AS id FROM (SELECT * FROM t WHERE {pb}) t "
                           f"FULL JOIN (SELECT * FROM tref WHERE {pb}) r ON t.id = r.id "
                           f"WHERE t.id IS NULL OR r.id IS NULL OR ROW({tc}) IS DISTINCT FROM ROW({rc})",
                    "expect_empty": True})

    p = pred()
    pbj = pred("b.")
    lo = rng.choice([1, 3, 100001, 100500, 200000, 300100])
    hi = lo + rng.choice([5, 50, 1000])
    others = [
        lambda T: f"SELECT {T}::text AS w FROM {T} WHERE {p}",
        lambda T: f"SELECT (x).id, (x).{lname} FROM (SELECT {T} AS x FROM {T} WHERE {p}) s",
        lambda T: f"SELECT ROW(id, textout({lname}::text), {l2name})::text AS w FROM {T} WHERE {p}",
        lambda T: f"SELECT s.id, textin(s.c) AS c FROM (SELECT id, textout({lname}::text) AS c FROM {T} "
                  f"WHERE {p} ORDER BY {l2name}, id) s",
        lambda T: f"WITH s AS MATERIALIZED (SELECT id, {lname} AS v, textout({l2name}::text) AS c FROM {T} WHERE {p}) "
                  f"SELECT a.id, textin(a.c) AS c, b.id AS bid FROM s a JOIN s b ON a.id = b.id - 1 "
                  f"AND (a.v = b.v OR a.v IS NULL)",
        lambda T: f"SELECT a.id, (b IS NULL) AS bn, b.{lname}::text AS v FROM {T} a LEFT JOIN {T} b "
                  f"ON b.id = a.id + 1 WHERE {pbj}",
        lambda T: f"SELECT DISTINCT {lname}, {l2name}::text AS w FROM {T} WHERE {p}",
        lambda T: f"SELECT {lname}, count(*) AS n, min(id) AS mi, max({l2name}::text) AS mx FROM {T} "
                  f"WHERE {p} GROUP BY {lname}",
        lambda T: f"WITH RECURSIVE w(id, v, d) AS (SELECT id, {lname}, 0 FROM {T} WHERE {p} "
                  f"UNION ALL SELECT w.id, w.v, w.d + 1 FROM w WHERE w.d < 2) SELECT id, v, d FROM w",
        lambda T: f"SELECT {T}.id, u.ua, u.ub FROM {T}, LATERAL unnest(ARRAY[{T}.id, {T}.id + 1], "
                  f"ARRAY[{T}.{lname}::text]) AS u(ua, ub) WHERE {p}",
        lambda T: f"SELECT {T}::text AS w FROM {T} WHERE id BETWEEN {lo} AND {hi} AND ({p})",
    ]
    if ic is not None:
        icl = _lit(rng, ic["ty"])
        icn = ic["name"]
        incn = inc["name"] if inc is not None else icn
        others.append(lambda T: f"SELECT {icn}, {incn}, id FROM {T} WHERE {icn} > {icl} OR {icn} IS NULL")
    k = rng.choice([0, 1, 2, 3, 4])
    for fn in rng.sample(others, k):
        queries.append(diff(fn))
    return {"setup": setup, "queries": queries}

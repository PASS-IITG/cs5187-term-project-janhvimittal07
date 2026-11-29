import random

META = {
    "name": "hunt_pg2_pathnode_r2",
    "author_model": "claude-opus",
    "target": {"settings": ["enable_memoize"]},
    "hypothesis": (
        "create_memoize_path() trusts the caller's param_exprs / binary_mode / singlerow flags, and "
        "reparameterize_path_by_child() rewrites a MemoizePath by translating its subpath and param_exprs "
        "for partitionwise joins. Memoize caches inner rows per key using the hash/equality operator unless "
        "binary_mode is set, which should happen when the inner side refers to the outer row in a way that can "
        "see differences that equality ignores (numeric 1.0 vs 1.00, float8 -0 vs 0, jsonb {a:1.0} vs {a:1.00}). "
        "I expect a wrong result in at least one of these cases: binary_mode or the cache key list misses an "
        "outer reference that only appears inside a nested SubLink, a nested LATERAL, a PlaceHolderVar from an "
        "outer-join-nullable subquery, an aggregate or a GROUP BY expression; a key built on a COLLATE or "
        "coalesce() expression; an upper-level parameter (a correlated subquery around the memoized join) that "
        "is not a cache key and does not flush the cache; or a MemoizePath reparameterized under a partitionwise "
        "join whose param_exprs keep a stale parent Var."
    ),
    "preconditions": (
        "Nested loop whose inner side is parameterized (an index on the join key or a LATERAL subquery), many "
        "repeated outer key values (small ndistinct and a large outer table), and hashable key types "
        "(int, numeric, float8, text, jsonb). Outer values repeat with different representations "
        "(numeric scale, -0/0, NaN, jsonb numeric scale) and the inner side outputs text derived from the "
        "outer value. Some cases use unique inner keys (singlerow), partitioned inner and outer tables with "
        "enable_partitionwise_join, outer sides nullable through an outer join, and correlated wrappers "
        "that pass upper-level params into the memoized inner side."
    ),
    "description": "memoize binary_mode/cache-key/singlerow/reparameterize stress with representation-varying equal keys",
}

COLS = "(k int, v int, n numeric, f float8, t text, j jsonb)"
KEYCOLS = ["k", "n", "f", "t", "j", "k", "n", "f"]


def _fill(name, rows, K, scale_mod, rng, null_mod):
    return (
        f"INSERT INTO {name} SELECT "
        f"CASE WHEN g % {null_mod} = 0 THEN NULL ELSE g % {K} END, "
        f"(g % 17) - 3, "
        f"round((g % {K})::numeric, g % {scale_mod}), "
        f"CASE WHEN g % 2 = 0 THEN (g % {K})::float8 ELSE -((g % {K})::float8) END, "
        f"'x' || (g % {K}), "
        f"jsonb_build_object('a', round((g % {K})::numeric, g % {scale_mod})) "
        f"FROM generate_series(1, {rows}) g"
    )


def _edges(name, rng):
    out = []
    ints = list(EDGES["INTEGER"])
    nums = list(EDGES["NUMERIC"])
    fls = list(EDGES["DOUBLE PRECISION"])
    txs = list(EDGES["TEXT"])
    for _ in range(rng.randint(1, 3)):
        out.append(f"INSERT INTO {name} (k, v, n, f, t, j) VALUES ("
                   f"{rng.choice(ints)}, {rng.randint(-3, 13)}, {rng.choice(nums)}, {rng.choice(fls)}, "
                   f"{rng.choice(txs)}, NULL)")
    # explicit representation twins
    out.append(f"INSERT INTO {name} VALUES (1, 1, 1.0, '-0', 'x1', '{{\"a\": 1.0}}'), "
               f"(1, 2, 1.00, '0', 'x1', '{{\"a\": 1.00}}'), (NULL, 3, NULL, 'NaN', NULL, NULL), "
               f"(2, 4, 2.000, 'NaN', 'X2', '{{\"a\": 2}}')")
    return out


def _partitioned(name, rng, kind):
    s = [f"CREATE TABLE {name} {COLS} PARTITION BY {kind} (k)"]
    if kind == "HASH":
        for r in range(3):
            s.append(f"CREATE TABLE {name}_{r} PARTITION OF {name} FOR VALUES WITH (MODULUS 3, REMAINDER {r})")
    else:
        s.append(f"CREATE TABLE {name}_a PARTITION OF {name} FOR VALUES FROM (MINVALUE) TO (5)")
        s.append(f"CREATE TABLE {name}_b PARTITION OF {name} FOR VALUES FROM (5) TO (MAXVALUE)")
        s.append(f"CREATE TABLE {name}_d PARTITION OF {name} DEFAULT")
    return s


def generate(rng):
    setup = []
    No = rng.choice([400, 1500, 3000])
    Ko = rng.choice([3, 8, 30, 150])
    Ni = rng.choice([0, 2000, 5000]) if rng.random() < 0.08 else rng.choice([2000, 5000])
    Ki = rng.choice([10, 60, 600])
    part_kind = rng.choice(["HASH", "RANGE"])

    setup.append(f"CREATE TABLE o {COLS}")
    setup.append(f"CREATE TABLE i {COLS}")
    setup.append(f"CREATE TABLE i2 {COLS}")
    setup.append(f"CREATE TABLE e {COLS}")
    setup += _partitioned("p", rng, part_kind)
    setup += _partitioned("op", rng, part_kind)

    setup.append(_fill("o", No, Ko, 3, rng, rng.choice([7, 13, 50])))
    if Ni:
        setup.append(_fill("i", Ni, Ki, rng.choice([2, 4]), rng, rng.choice([11, 29])))
    setup.append(_fill("p", rng.choice([2000, 4000]), Ki, 3, rng, 19))
    setup.append(_fill("op", No, Ko, 2, rng, 23))
    setup += _edges("o", rng)
    if Ni:
        setup += _edges("i", rng)
    setup += _edges("p", rng)
    setup += _edges("op", rng)
    # i2: unique keys (singlerow memoize)
    M2 = rng.choice([50, 400, 2000])
    setup.append(f"INSERT INTO i2 SELECT g, g % 9, round(g::numeric, g % 3), g::float8, 'x' || g, "
                 f"jsonb_build_object('a', g) FROM generate_series(1, {M2}) g")
    nnd = rng.random() < 0.4
    setup.append(f"INSERT INTO i2 VALUES (NULL, 1, NULL, NULL, NULL, NULL)")
    if not nnd:
        setup.append(f"INSERT INTO i2 VALUES (NULL, 2, NULL, NULL, NULL, NULL)")
    setup.append(f"CREATE UNIQUE INDEX i2_k ON i2 (k){' NULLS NOT DISTINCT' if nnd else ''}")
    setup.append("CREATE UNIQUE INDEX i2_n ON i2 (n)")
    setup.append("CREATE UNIQUE INDEX i2_f ON i2 (f)")
    setup.append("CREATE UNIQUE INDEX i2_t ON i2 (t)")
    for c in ["k", "n", "f", "t", "j"]:
        setup.append(f"CREATE INDEX i_{c} ON i ({c})")
        if c != "j":
            setup.append(f"CREATE INDEX p_{c} ON p ({c})")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX i_kv ON i (k, v)")
    if rng.random() < 0.3:
        setup.append("CREATE INDEX o_k ON o (k)")
    if rng.random() < 0.3:
        setup.append("CREATE STATISTICS o_st (ndistinct) ON k, n FROM o")
    for tname in ["o", "i", "i2", "e", "p", "op"]:
        setup.append(f"ANALYZE {tname}")
    if rng.random() < 0.5:
        setup.append("SET enable_partitionwise_join = on")
    if rng.random() < 0.3:
        setup.append("SET enable_hashjoin = off")
    if rng.random() < 0.2:
        setup.append("SET enable_mergejoin = off")

    def defv(col):
        return {"k": "0", "v": "0", "n": "0", "f": "0", "t": "''", "j": "'{}'::jsonb"}[col]

    def outer_src():
        r = rng.random()
        if r < 0.35:
            return "o"
        return rng.choice([
            "op o",
            "(SELECT * FROM o WHERE v > -2) o",
            "(SELECT * FROM o UNION ALL SELECT * FROM i2 WHERE k < 20) o",
            "(SELECT DISTINCT * FROM o) o",
            "(SELECT x.v AS v0, y.* FROM i2 x LEFT JOIN o y ON y.k = x.k) o",
            "(SELECT y.* FROM o y LEFT JOIN e ON e.k = y.v) o",
            "(SELECT y.k, y.v, coalesce(y.n, 0) AS n, y.f, y.t, y.j FROM o y) o",
        ])

    def okexpr(col):
        r = rng.random()
        if r < 0.6:
            return f"o.{col}"
        if r < 0.8:
            return f"coalesce(o.{col}, {defv(col)})"
        if col == "t":
            return 'o.t COLLATE "C"'
        if col == "k":
            return rng.choice(["(o.k % 7)", "o.v"])
        return f"o.{col}"

    def payload(pc):
        ox = f"o.{pc}"
        return rng.choice([
            f"{ox}::text",
            f"length({ox}::text)",
            f"(SELECT {ox}::text)",
            f"concat(i.v, ':', {ox})",
            f"CASE WHEN i.v > 2 THEN {ox}::text END",
            f"(SELECT max(z) FROM (VALUES ({ox}::text), (i.t)) zz(z))",
            f"i.v::text",
            f"i.n::text || '|' || {ox}::text",
            f"(SELECT count(*) FROM e WHERE e.t = {ox}::text)::text || {ox}::text",
        ])

    def inner_shape(it, cond, pay):
        shapes = [
            f"SELECT i.v, {pay} AS p FROM {it} i WHERE {cond}",
            f"SELECT count(*) AS v, max({pay}) AS p FROM {it} i WHERE {cond}",
            f"SELECT i.v, {pay} AS p FROM {it} i JOIN i2 ON i2.k = i.v WHERE {cond}",
            f"SELECT DISTINCT i.v, {pay} AS p FROM {it} i WHERE {cond}",
            f"SELECT i.v, {pay} AS p FROM (SELECT * FROM {it} UNION ALL SELECT * FROM e) i WHERE {cond}",
            f"SELECT i.v, {pay} AS p FROM {it} i LEFT JOIN e ON e.k = i.v WHERE {cond}",
            f"SELECT sum(i.v)::int AS v, {pay} AS p FROM {it} i WHERE {cond} GROUP BY 2",
            f"SELECT i.v, {pay} AS p FROM {it} i WHERE {cond} AND i.v IN (SELECT v FROM i2 WHERE i2.k < {rng.randint(2, 30)})",
            f"SELECT i.v, z.p FROM {it} i, LATERAL (SELECT {pay} AS p) z WHERE {cond}",
        ]
        return rng.choice(shapes)

    def build_from(extra):
        out = outer_src()
        kc = rng.choice(KEYCOLS)
        ik = kc
        if kc == "k" and rng.random() < 0.15:
            ik = "v"
        oke = okexpr(kc)
        if oke == "o.v":
            ik = "k"
        it = rng.choice(["i", "i", "i", "p", "i2", "e"]) if True else "i"
        if it == "i2" and ik == "v":
            ik = "k"
        if it == "p" and kc == "j":
            it = "i"
        oktxt = f"(o.{kc})::text"
        pc = kc if rng.random() < 0.75 else rng.choice(["n", "f", "j", "t"])
        cond = f"i.{ik} = {oke}{extra}"
        if rng.random() < 0.6:
            pay = payload(pc)
            s = inner_shape(it, cond, pay)
            jk = rng.choice([
                f"{out} CROSS JOIN LATERAL ({s}) s",
                f"{out}, LATERAL ({s}) s",
                f"{out} LEFT JOIN LATERAL ({s}) s ON true",
                f"{out} LEFT JOIN LATERAL ({s}) s ON s.v > {rng.randint(-2, 6)}",
            ])
            return jk, oktxt, "s.p", "s.v"
        ptop = rng.choice(["i.t", f"(i.{ik})::text", f"o.{pc}::text", "concat(i.n, '/', o.n)", "i.f::text"])
        r = rng.randint(0, 5)
        if r == 0:
            return f"{out} JOIN {it} i ON {cond}", oktxt, ptop, "i.v"
        if r == 1:
            return f"{out} LEFT JOIN {it} i ON {cond}", oktxt, ptop, "i.v"
        if r == 2:
            return f"{out} LEFT JOIN ({it} i JOIN i2 ON i2.k = i.v) ON {cond}", oktxt, ptop, "i.v"
        if r == 3:
            return f"{out} WHERE EXISTS (SELECT 1 FROM {it} i WHERE {cond})", oktxt, f"o.{pc}::text", "o.v"
        if r == 4:
            return f"{out} WHERE NOT EXISTS (SELECT 1 FROM {it} i WHERE {cond})", oktxt, f"o.{pc}::text", "o.v"
        return f"{out} WHERE {oke} IN (SELECT i.{ik} FROM {it} i WHERE true{extra})", oktxt, f"o.{pc}::text", "o.v"

    def body(extra):
        f, ok, p, v = build_from(extra)
        return f"SELECT {ok} AS ok, {p} AS p, {v} AS v FROM {f}"

    def const_extra():
        return rng.choice(["", "", f" AND i.v > {rng.randint(-3, 8)}", " AND i.t IS NOT NULL",
                           " AND length(o.t) >= 0", f" AND i.v <> {rng.randint(0, 5)}"])

    queries = []
    for _ in range(rng.randint(3, 6)):
        w = rng.randint(0, 7)
        if w == 0:
            b = body(const_extra())
            queries.append(f"SELECT ok, p, count(*) AS c, sum(v) AS sv FROM ({b}) q GROUP BY 1, 2 ORDER BY 1, 2, 3, 4")
        elif w == 1:
            b = body(const_extra())
            queries.append(f"SELECT count(*), count(p), count(DISTINCT p), sum(v), min(ok), max(ok) FROM ({b}) q")
        elif w == 2:
            b = body(const_extra())
            queries.append(f"SELECT ok, p, count(*) FROM ({b}) q GROUP BY GROUPING SETS ((ok, p), (ok), ()) "
                           f"ORDER BY 1 NULLS FIRST, 2 NULLS FIRST, 3")
        elif w == 3:
            b = body(const_extra())
            queries.append(f"SELECT DISTINCT ok, p, count(*) OVER (PARTITION BY ok), sum(v) OVER (PARTITION BY p) "
                           f"FROM ({b}) q ORDER BY 1, 2, 3, 4")
        elif w == 4:
            b = body(rng.choice([" AND i.v > x.g", " AND i.v <> x.g", f" AND o.v > x.g"]))
            queries.append(f"SELECT x.g, (SELECT count(*) || ':' || coalesce(sum(q.v), 0) || ':' || count(DISTINCT q.p) "
                           f"FROM ({b}) q) FROM generate_series(-1, 2) x(g) ORDER BY 1")
        elif w == 5:
            b = body(rng.choice([" AND i.v > x.g", " AND i.v <> x.g"]))
            queries.append(f"SELECT x.g, q2.c, q2.d, q2.s FROM generate_series(-1, 2) x(g) CROSS JOIN LATERAL "
                           f"(SELECT count(*) AS c, count(DISTINCT q.p) AS d, sum(q.v) AS s FROM ({b}) q) q2 ORDER BY 1")
        elif w == 6:
            b = body(const_extra())
            queries.append(f"WITH q AS MATERIALIZED ({b}) SELECT ok, count(*), count(DISTINCT p) FROM q "
                           f"GROUP BY ok HAVING count(*) > {rng.randint(0, 2)} ORDER BY 1, 2, 3")
        else:
            b = body(const_extra())
            queries.append(f"SELECT p, count(*), min(ok), max(ok) FROM ({b}) q GROUP BY p ORDER BY 1, 2, 3, 4")
    return {"setup": setup, "queries": queries}

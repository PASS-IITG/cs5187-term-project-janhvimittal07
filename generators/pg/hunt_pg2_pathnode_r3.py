import random

META = {
    "name": "hunt_pg2_pathnode_r3",
    "author_model": "claude-opus",
    "target": {"settings": ["enable_memoize"]},
    "hypothesis": (
        "PG19 changed which upper-level PARAM_EXEC Params a Memoize node may skip when it decides whether to "
        "purge its cache. paraminfo_get_equal_hashops() now pulls outer-query Params out of larger cache-key "
        "expressions and adds them as standalone keys, forcing binary mode. create_memoize_plan() then computes "
        "keyparamids, the Params whose change does NOT purge the cache. These are the nestloop Params plus the "
        "standalone Param keys when in binary mode. If that set is too large, a Memoize inside a SubPlan or a "
        "non-pulled-up LATERAL subquery can keep cached inner results after the upper Param changes. That happens "
        "when the Param changes but the key value stays the same (o.k + 0*x.g, greatest(o.k, x.g), "
        "coalesce(o.k, x.g), CASE WHEN x.g > big ...), or when the upper Param is used outside the key (inner base "
        "quals, inner target list, initplan outputs, grandparent Params inside nested LATERAL). The same applies "
        "when logically-equal but not image-equal values (numeric 1.0/1.00, float -0/0) change the result "
        "through ::text. The cost model would also misbehave there. With enable_memoize=off the result must differ."
    ),
    "preconditions": (
        "Memoize path built by get_memoize_path(): the inner rel is parameterized (indexed i.k/p.k/iu.k, many "
        "outer rows per distinct key, large inner so that a nestloop with memoize beats a hash join), "
        "no volatile functions, semi/anti joins only against the unique iu.k. The nestloop sits inside a query "
        "level with a parent_root that supplies Params (scalar SubPlan in the SELECT list, or a non-pullable "
        "LATERAL subquery with aggregates), so outer_paramids is non-empty and the new Param-key code runs."
    ),
    "description": "memoize inside SubPlans/LATERAL with upper-level Params buried in keys, quals and targets",
}


def _pick(rng, xs):
    return xs[rng.randrange(len(xs))]


def generate(rng):
    no = _pick(rng, [400, 1000, 2000])
    d = _pick(rng, [3, 8, 20, 40])
    ni = _pick(rng, [12000, 20000])
    ki = _pick(rng, [1000, 2000])

    num_edge = _pick(rng, list(EDGES["NUMERIC"]))
    flt_edge = _pick(rng, list(EDGES["DOUBLE PRECISION"]))
    txt_edge = _pick(rng, list(EDGES["TEXT"]))

    setup = []
    # driver table x: few rows, repeated g, logically-equal-but-not-image-equal values
    setup.append("CREATE TABLE x (g int, y numeric, f float8, z text)")
    gpool = ["1", "1", "2", "3", "NULL", "0", "-1", "5", "2"]
    ypool = ["1.0", "1.00", "1.000", "2.5", "NULL", "-0.0", "0", "1"]
    fpool = ["'-0'", "'0'", "NULL", "'NaN'", "1.5", "0"]
    zpool = ["'a'", "'a '", "'A'", "''", "NULL", "'b'", "'t1'"]
    nx = rng.randint(5, 12)
    rows = []
    for _ in range(nx):
        g = _pick(rng, gpool)
        # often emit consecutive rows with same g but different y/f/z (cache key equal, other inputs differ)
        rows.append(f"({g}, {_pick(rng, ypool)}, {_pick(rng, fpool)}, {_pick(rng, zpool)})")
        if rng.random() < 0.5:
            rows.append(f"({g}, {_pick(rng, ypool)}, {_pick(rng, fpool)}, {_pick(rng, zpool)})")
    rows.append(f"(4, CAST({num_edge} AS numeric), CAST({flt_edge} AS float8), CAST({txt_edge} AS text))")
    setup.append("INSERT INTO x VALUES " + ", ".join(rows))

    # outer table o: many rows, few distinct k
    setup.append("CREATE TABLE o (id int PRIMARY KEY, k int, n numeric, f float8, t text, v int)")
    setup.append(
        "INSERT INTO o SELECT s, "
        f"CASE WHEN s % 23 = 0 THEN NULL ELSE s % {d} END, "
        "CASE s % 4 WHEN 0 THEN 1.0 WHEN 1 THEN 1.00 WHEN 2 THEN NULL ELSE (s % 7)::numeric END, "
        "CASE s % 3 WHEN 0 THEN '-0'::float8 WHEN 1 THEN 0 ELSE s END, "
        "CASE s % 7 WHEN 0 THEN 'a' WHEN 1 THEN 'A' ELSE 't' || (s % 5) END, "
        "s % 11 "
        f"FROM generate_series(1, {no}) s"
    )
    setup.append(
        f"INSERT INTO o VALUES ({no + 1}, {max(d - 1, 0)}, CAST({num_edge} AS numeric), "
        f"CAST({flt_edge} AS float8), CAST({txt_edge} AS text), 3), ({no + 2}, NULL, NULL, NULL, NULL, NULL)"
    )

    # big inner table i
    setup.append("CREATE TABLE i (id int, k int, n numeric, f float8, t text, v int)")
    setup.append(
        "INSERT INTO i SELECT s, "
        f"CASE WHEN s % 97 = 0 THEN NULL ELSE s % {ki} END, "
        "CASE s % 3 WHEN 0 THEN 1.0 WHEN 1 THEN 1.00 ELSE (s % 5)::numeric END, "
        "CASE s % 4 WHEN 0 THEN '-0'::float8 WHEN 1 THEN 0 WHEN 2 THEN 'NaN' ELSE (s % 9) END, "
        "CASE s % 6 WHEN 0 THEN 'a' WHEN 1 THEN 'a ' WHEN 2 THEN 'A' WHEN 3 THEN '' WHEN 4 THEN NULL "
        "ELSE 't' || (s % 5) END, "
        "s % 13 "
        f"FROM generate_series(1, {ni}) s"
    )
    setup.append("INSERT INTO i SELECT * FROM i WHERE id % 50 = 0")
    setup.append("CREATE INDEX i_k ON i (k)")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX i_kv ON i (k, v)")
    setup.append("CREATE INDEX i_t ON i (t)")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX i_n ON i (n)")

    # unique inner iu
    setup.append("CREATE TABLE iu (k int PRIMARY KEY, n numeric, t text, v int)")
    setup.append(
        "INSERT INTO iu SELECT s, CASE s % 2 WHEN 0 THEN 1.0 ELSE 1.00 END, "
        "CASE s % 4 WHEN 0 THEN 'a' WHEN 1 THEN NULL WHEN 2 THEN 'A' ELSE 't' || (s % 5) END, s % 13 "
        f"FROM generate_series(-3, {ki}) s WHERE s % 5 <> 1"
    )

    # partitioned inner p
    setup.append("CREATE TABLE p (k int, v int, t text) PARTITION BY RANGE (k)")
    setup.append("CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (10)")
    setup.append("CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (10) TO (MAXVALUE)")
    setup.append("CREATE TABLE pd PARTITION OF p DEFAULT")
    setup.append("INSERT INTO p SELECT k, v, t FROM i WHERE id % 2 = 0")
    setup.append("CREATE INDEX p_k ON p (k)")

    # tiny tables for initplans, and an empty one
    setup.append("CREATE TABLE s (a int)")
    spool = ["0", "1", "2", "NULL", "-1", "3", "1"]
    if rng.random() < 0.8:
        setup.append("INSERT INTO s VALUES " + ", ".join(f"({_pick(rng, spool)})" for _ in range(rng.randint(1, 6))))
    setup.append("CREATE TABLE e (k int, v int)")

    for tname in ["x", "o", "i", "iu", "p", "s", "e"]:
        setup.append(f"ANALYZE {tname}")

    keys = [
        "o.k",
        "o.k + 0 * x.g",
        "o.k + (x.g - x.g)",
        "greatest(o.k, x.g)",
        "coalesce(o.k, x.g)",
        "CASE WHEN x.g > 1000000 THEN x.g ELSE o.k END",
        "o.k + (SELECT min(s.a) FROM s WHERE s.a > x.g)",
        "o.k + (SELECT count(*) FROM s WHERE s.a > x.g)::int",
        "o.k + (x.y = 1)::int",
        "o.k + length(x.y::text)",
        "o.k + length(x.f::text) - 1",
        "o.k + coalesce(length(x.z), 0)",
        "o.k + (SELECT count(*) FROM e)::int",
    ]
    deps = [
        "",
        "",
        "AND r.v <= x.g",
        "AND r.t IS DISTINCT FROM x.z",
        "AND (r.v + coalesce(x.g, 0)) % 3 <> 0",
        "AND r.v::text <> x.y::text",
        "AND (r.v > 4 OR x.f::text = '-0')",
        "AND r.v < length(coalesce(x.y::text, ''))",
    ]
    inner_rels = ["i", "i", "p", "iu"]
    aggs_r = [
        "count(*)",
        "coalesce(sum(r.v), -1)",
        "coalesce(sum(r.v + coalesce(x.g, 0)), -7)",
        "count(DISTINCT r.t)",
        "coalesce(max(r.t || coalesce(x.y::text, '~')), '-')",
        "count(r.k) || '/' || coalesce(sum(r.v), 0)",
    ]
    aggs_o = ["count(*)", "coalesce(sum(o.v), -1)", "count(DISTINCT o.n)", "count(o.k) || ':' || coalesce(sum(o.k), 0)"]
    aggs_q = ["coalesce(sum(q.c), -1)", "coalesce(sum(q.sv), -1)", "count(*) FILTER (WHERE q.c > 0)"]
    keys_t = [
        "o.t",
        "o.t || coalesce(x.z, '')",
        "CASE WHEN x.g > 1000000 THEN x.z ELSE o.t END",
        "o.t COLLATE \"C\"",
        "lower(o.t || coalesce(x.z, ''))",
    ]
    deps_o = [
        "",
        "AND r.n::text = o.n::text",
        "AND r.f = o.f",
        "AND r.f::text = o.f::text",
        "AND r.t = o.t",
        "AND r.v <= o.v",
    ]

    def body(rng):
        """Returns (agg, from-where body) for a single-row aggregate body at the level below x."""
        kind = rng.randrange(6)
        key = _pick(rng, keys)
        dep = _pick(rng, deps)
        rel = _pick(rng, inner_rels)
        c = rng.randint(3, 12)
        if kind == 0:
            return _pick(rng, aggs_r), f"FROM o JOIN {rel} r ON r.k = {key} WHERE o.v < {c} {dep}"
        if kind == 1:
            return _pick(rng, aggs_r), f"FROM o LEFT JOIN {rel} r ON r.k = {key} {dep} WHERE o.v < {c}"
        if kind == 2:
            neg = _pick(rng, ["", "NOT "])
            return _pick(rng, aggs_o), (f"FROM o WHERE o.v < {c} AND {neg}EXISTS "
                                         f"(SELECT 1 FROM iu r WHERE r.k = {key} {dep})")
        if kind == 3:
            return _pick(rng, aggs_q), (f"FROM o CROSS JOIN LATERAL (SELECT count(*) AS c, sum(r.v) AS sv "
                                         f"FROM {rel} r WHERE r.k = {key} {dep}) q WHERE o.v < {c}")
        if kind == 4:
            return _pick(rng, aggs_r), (f"FROM o JOIN i r ON r.t = {_pick(rng, keys_t)} "
                                         f"WHERE o.v < {c} {dep}")
        # unique LEFT JOIN, iu column used so the join is not removed
        return ("count(r.v) || '/' || coalesce(sum(r.v), 0)",
                f"FROM o LEFT JOIN iu r ON r.k = {key} {dep} WHERE o.v < {c}")

    queries = []
    nq = rng.randint(3, 6)
    for _ in range(nq):
        car = rng.randrange(7)
        if car == 0:
            agg, b = body(rng)
            queries.append(f"SELECT x.g, x.y::text AS ys, x.z, (SELECT {agg} {b}) AS r FROM x ORDER BY 1, 2, 3, 4")
        elif car == 1:
            agg, b = body(rng)
            queries.append(f"SELECT x.g, x.y::text AS ys, x.f::text AS fs, q.r FROM x CROSS JOIN LATERAL "
                           f"(SELECT {agg} AS r {b}) q ORDER BY 1, 2, 3, 4")
        elif car == 2:
            agg, b = body(rng)
            queries.append(f"SELECT x.g, x.f::text AS fs, x.z, q.r FROM x LEFT JOIN LATERAL "
                           f"(SELECT {agg} AS r {b} GROUP BY o.v % 2) q ON true ORDER BY 1, 2, 3, 4")
        elif car == 3:
            # r2-like: memoize keyed on o columns directly, binary-mode-sensitive deps
            dep = _pick(rng, deps_o)
            rel = _pick(rng, ["i", "i", "p"])
            if rel == "p" and ("r.n" in dep or "r.f" in dep):
                rel = "i"
            queries.append(f"SELECT o.k, q.c, count(*) FROM o CROSS JOIN LATERAL (SELECT count(*) AS c, "
                           f"sum(r.v) AS sv FROM {rel} r WHERE r.k = o.k {dep}) q "
                           f"GROUP BY 1, 2 ORDER BY 1, 2, 3")
        elif car == 4:
            # grandparent Param inside nested LATERAL under a SubPlan
            dep = _pick(rng, deps)
            dep2 = _pick(rng, deps_o)
            c = rng.randint(3, 12)
            queries.append(f"SELECT x.g, x.y::text AS ys, x.z, (SELECT count(*) || '/' || coalesce(sum(q.c), 0) "
                           f"FROM o CROSS JOIN LATERAL (SELECT count(*) AS c FROM i r WHERE r.k = o.k {dep} {dep2}) q "
                           f"WHERE o.v < {c}) AS r FROM x ORDER BY 1, 2, 3, 4")
        elif car == 5:
            agg, b = body(rng)
            queries.append(f"SELECT x.g, q.r, count(*) FROM x CROSS JOIN LATERAL (SELECT {agg} AS r {b}) q "
                           f"GROUP BY ROLLUP (x.g, q.r) ORDER BY 1, 2, 3")
        else:
            # scalar subquery inside CASE (stays a SubPlan) with an outer join over the driver
            agg, b = body(rng)
            queries.append(f"SELECT x.g, x.y::text AS ys, CASE WHEN x.g IS NULL OR x.g > -5 THEN "
                           f"(SELECT ({agg})::text {b}) ELSE 'none' END AS r "
                           f"FROM x LEFT JOIN e ON e.k = x.g ORDER BY 1, 2, 3")
    return {"setup": setup, "queries": queries}

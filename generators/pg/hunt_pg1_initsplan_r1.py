import random

META = {
    "name": "hunt_pg1_initsplan_r1",
    "author_model": "claude-opus",
    "target": {"settings": ["enable_eager_aggregate"]},
    "hypothesis": (
        "setup_eager_aggregation/create_grouping_expr_infos accept a GROUP BY Var as soon as its type's default btree "
        "opfamily has an equalimage proc, and get_eclass_for_sortgroupclause attaches the EquivalenceClass that "
        "init_grouping_targets later uses to swap in an EC-equal Var of another rel as a partial grouping key. "
        "That only checks that the type matches; it ignores collation and nullingrels, and it runs after "
        "remove_useless_groupby_columns, SJE and semijoin reduction have changed processed_groupClause and the EC "
        "members. I expect wrong partial groups or internal errors in these cases: a partial agg below a "
        "LEFT JOIN whose grouping key is the preserved-side join key; EC chains across three rels with cross-type "
        "int2/int4/int8 keys; keys from varchar, enum, domain, C-collated text or timestamptz columns; GROUP BY lists "
        "shortened by a PK or a (NULLS NOT DISTINCT) unique index, which leaves functionally dependent tlist Vars that "
        "check_functional_grouping must re-prove; UNION ALL appendrel and partition children (agg_info translated with "
        "adjust_appendrel_attrs); LATERAL rels; subplans and FILTER inside pushed-down aggregates; semi/anti joins next "
        "to the grouped rel; and window functions or HAVING over the final aggregate."
    ),
    "preconditions": (
        "non-empty processed_groupClause of plain Vars whose types have btequalimage (int2/4/8, text, varchar, "
        "C-collated text, date, timestamptz, uuid, bool, enum, domain); no grouping sets, no ORDER BY/DISTINCT "
        "aggregates, only partial-capable aggregates with bounded transspace, no target SRFs, more than one base rel, "
        "aggregates that reference only the large fact table, so not all baserels are referenced by aggregates; large "
        "fact table with few distinct join keys so the average group size is >= min_eager_agg_group_size"
    ),
    "description": "eager aggregation over joins with EC-derived grouping keys, outer/semi joins, appendrels, lateral, dependent columns",
}

# name -> (column sql type, value builder, EDGES key or None, has min/max)
def _types():
    return {
        "int": ("int", lambda e: f"({e})::int", "INTEGER", True),
        "bigint": ("bigint", lambda e: f"(({e})::bigint + 4000000000)", "BIGINT", True),
        "smallint": ("smallint", lambda e: f"({e})::smallint", "SMALLINT", True),
        "text": ("text", lambda e: f"('v' || ({e}))", "TEXT", True),
        "textc": ('text COLLATE "C"', lambda e: f"(CASE WHEN ({e}) % 2 = 0 THEN 'V' ELSE 'v' END || ({e}))", "TEXT", True),
        "varchar": ("varchar(12)", lambda e: f"('w' || ({e}))::varchar(12)", "VARCHAR(3)", True),
        "date": ("date", lambda e: f"(date '2000-01-01' + ({e})::int)", "DATE", True),
        "tstz": ("timestamptz", lambda e: f"(timestamptz '2000-01-01 00:00:00+00' + ({e}) * interval '1 hour')", "TIMESTAMPTZ", True),
        "uuid": ("uuid", lambda e: f"md5(({e})::text)::uuid", "UUID", False),
        "bool": ("bool", lambda e: f"(({e}) % 2 = 0)", "BOOLEAN", False),
        "enum": ("color", lambda e: f"(ARRAY['red','green','blue','zz']::color[])[1 + (({e}) % 4 + 4) % 4]", None, True),
        "dom": ("dint", lambda e: f"(({e})::int)::dint", None, True),
        "bytea": ("bytea", lambda e: f"convert_to('b' || ({e}), 'UTF8')", "BYTEA", True),
        # control types: eager aggregation must bail (no image equality)
        "numeric": ("numeric", lambda e: f"(CASE WHEN ({e}) % 2 = 0 THEN ({e})::numeric ELSE (({e})::numeric(10,2)) END)", "NUMERIC", True),
        "interval": ("interval", lambda e: f"(CASE WHEN ({e}) % 2 = 0 THEN ({e}) * interval '1 day' ELSE ({e}) * interval '24 hours' END)", "INTERVAL", True),
    }


def generate(rng):
    T = _types()
    weights = ["int"] * 4 + ["text"] * 3 + ["textc"] * 2 + ["bigint", "smallint", "varchar", "date", "tstz", "uuid",
                                                           "bool", "enum", "dom", "bytea", "numeric", "interval"]
    gt = rng.choice(weights)
    gsql, gval, gedge, gminmax = T[gt]
    kt1 = rng.choice(["int", "int", "int", "bigint", "smallint"])
    kt2 = rng.choice(["int", "int", "int", "bigint", kt1])
    ndim = rng.choice([0, 1, 7, 25, 60, 200])
    nf = rng.choice([0, 400, 3000, 5000, 5000])
    ne = rng.choice([0, 50, 300, 1000])
    m = max(1, ndim)
    gm = rng.choice([2, 3, 5, 9])
    partitioned = rng.random() < 0.25 and nf > 0
    idcons = rng.choice(["PRIMARY KEY", "PRIMARY KEY", "UNIQUE", "UNIQUE NULLS NOT DISTINCT", "", "uidx", "uidx_nnd"])

    setup = []
    if gt == "enum":
        setup.append("CREATE TYPE color AS ENUM ('red','green','blue','zz')")
    if gt == "dom":
        setup.append("CREATE DOMAIN dint AS int")
    inline = idcons if idcons in ("PRIMARY KEY", "UNIQUE", "UNIQUE NULLS NOT DISTINCT") else ""
    setup.append(f"CREATE TABLE d (id {kt1} {inline}, g {gsql}, h int, c text COLLATE \"C\", flag bool)")
    if idcons == "uidx":
        setup.append("CREATE UNIQUE INDEX d_id_uidx ON d (id)")
    elif idcons == "uidx_nnd":
        setup.append("CREATE UNIQUE INDEX d_id_uidx ON d (id) NULLS NOT DISTINCT")
    if partitioned:
        setup.append(f"CREATE TABLE f (k {kt2}, x int, y numeric, z float8, w int, g2 {gsql}) PARTITION BY HASH (k)")
        for r in range(3):
            setup.append(f"CREATE TABLE f_p{r} PARTITION OF f FOR VALUES WITH (MODULUS 3, REMAINDER {r})")
    else:
        setup.append(f"CREATE TABLE f (k {kt2}, x int, y numeric, z float8, w int, g2 {gsql})")
    setup.append(f"CREATE TABLE e (id int PRIMARY KEY, k {kt2}, v int, s text)")

    if ndim:
        setup.append(
            f"INSERT INTO d SELECT i, {gval(f'i % {gm}')}, CASE WHEN i % 11 = 0 THEN NULL ELSE i % 4 END, "
            f"CASE WHEN i % 13 = 0 THEN NULL ELSE chr(97 + i % 3) END, i % 3 = 0 FROM generate_series(1, {ndim}) i")
        if idcons == "" and rng.random() < 0.5:
            setup.append(f"INSERT INTO d SELECT i, {gval(f'(i + 1) % {gm}')}, i % 4, 'a', false FROM generate_series(1, {min(ndim, 5)}) i")
        if idcons not in ("PRIMARY KEY",):
            setup.append(f"INSERT INTO d VALUES (NULL, {gval('0')}, 1, 'z', NULL)")
        setup.append(f"INSERT INTO d VALUES ({ndim + 1}, NULL, NULL, NULL, NULL)")
        if gedge and gedge in EDGES:
            for j, lit in enumerate(EDGES[gedge][:4]):
                setup.append(f"INSERT INTO d VALUES ({ndim + 2 + j}, CAST({lit} AS {gsql.split(' COLLATE')[0]}), {j}, 'e', true)")
    if nf:
        xexpr = rng.choice(["(i % 17) - 5", "CASE WHEN i % 9 = 0 THEN NULL ELSE i % 23 END", "i % 3"])
        setup.append(
            f"INSERT INTO f SELECT CASE WHEN i % 37 = 0 THEN NULL ELSE 1 + i % {m + 2} END, {xexpr}, "
            f"(i % 7)::numeric / 4, CASE WHEN i % 29 = 0 THEN '-0'::float8 ELSE (i % 5)::float8 END, "
            f"CASE WHEN i % 19 = 0 THEN NULL ELSE i % 6 END, {gval(f'i % {gm + 1}')} FROM generate_series(1, {nf}) i")
        setup.append(f"INSERT INTO f VALUES (NULL, NULL, NULL, NULL, NULL, NULL), (1, 2147483647, 1.50, 'NaN', 0, NULL)")
    if ne:
        setup.append(
            f"INSERT INTO e SELECT i, CASE WHEN i % 23 = 0 THEN NULL ELSE 1 + i % {m + 1} END, i % 5, 's' || (i % 4) "
            f"FROM generate_series(1, {ne}) i")
    setup += ["ANALYZE d", "ANALYZE f", "ANALYZE e"]
    setup.append(f"SET min_eager_agg_group_size = {rng.choice(['0', '1', '2', '8'])}")
    if partitioned:
        setup.append("SET enable_partitionwise_join = on")
        setup.append(f"SET enable_partitionwise_aggregate = {rng.choice(['on', 'off'])}")

    def lit(v):
        return str(v)

    # aggregates referencing only f
    aggs = ["sum(f.x)", "count(*)", "count(f.x)", "avg(f.x)", "min(f.z)", "max(f.z)", "sum(f.y)", "avg(f.y)",
            "bool_or(f.x > 0)", "bit_or(f.w)", "count(*) FILTER (WHERE f.w % 3 = 0)",
            "sum(f.x) FILTER (WHERE f.z > 0)", "stddev_samp(f.x)", "max(f.x + f.w)", "every(f.w IS NOT NULL)",
            "sum(f.w)", "min(f.k)", "count(f.g2)"]
    if gminmax:
        aggs += ["max(f.g2)", "min(f.g2)"]
    if gt == "bool":
        aggs += ["bool_and(f.g2)"]

    def A(n=None):
        n = n or rng.randint(1, 3)
        return ", ".join(rng.sample(aggs, n))

    dcols = ["d.g", "d.h", "d.c", "d.flag"]

    def G(n=None):
        n = n or rng.randint(1, 2)
        return rng.sample(dcols, n)

    def having():
        if rng.random() < 0.35:
            return " HAVING " + rng.choice(["sum(f.x) > 3", "count(*) > 1", "count(*) FILTER (WHERE f.x IS NULL) >= 0",
                                            "max(f.z) IS NOT NULL", "avg(f.x) < 100"])
        return ""

    def where():
        r = rng.random()
        if r < 0.2:
            return f" WHERE f.w <> {rng.randint(0, 5)}"
        if r < 0.3:
            return f" WHERE d.h = {rng.randint(0, 3)}"
        if r < 0.4:
            return " WHERE d.c IS NOT NULL AND f.x IS NOT NULL"
        return ""

    templates = []

    def t_inner():
        g = G()
        gs = ", ".join(g)
        return f"SELECT {gs}, {A()} FROM d JOIN f ON d.id = f.k{where()} GROUP BY {gs}{having()} ORDER BY {gs}"

    def t_leftpres():
        g = G()
        gs = ", ".join(g)
        return f"SELECT {gs}, {A()} FROM f LEFT JOIN d ON d.id = f.k GROUP BY {gs}{having()}"

    def t_three():
        gs = ", ".join(G(1) + ["e.v"])
        on = rng.choice(["e.k = f.k", "e.k = d.id", "e.id = f.w", "e.k = f.k AND e.v <= d.h"])
        jt = rng.choice(["JOIN", "JOIN", "LEFT JOIN"])
        return f"SELECT {gs}, {A()} FROM d JOIN f ON d.id = f.k {jt} e ON {on} GROUP BY {gs}{having()}"

    def t_semi():
        gs = ", ".join(G())
        sub = rng.choice(["EXISTS (SELECT 1 FROM e WHERE e.k = f.k AND e.v > 1)",
                          "NOT EXISTS (SELECT 1 FROM e WHERE e.k = f.k AND e.v = 2)",
                          "f.k IN (SELECT e.k FROM e WHERE e.v < 3)",
                          "f.k NOT IN (SELECT e.id FROM e WHERE e.id IS NOT NULL AND e.v = 4)",
                          "EXISTS (SELECT 1 FROM e WHERE e.id = d.h)",
                          "d.id IN (SELECT e.id FROM e)"])
        return f"SELECT {gs}, {A()} FROM d JOIN f ON d.id = f.k WHERE {sub} GROUP BY {gs}{having()}"

    def t_dep():
        # GROUP BY id (+ redundant cols) -> remove_useless_groupby_columns / functional dependency
        extra = rng.choice(["", ", d.g", ", d.g, d.h", ", d.c"])
        sel = "d.id" + extra
        if idcons == "PRIMARY KEY" and rng.random() < 0.5:
            return f"SELECT d.id, d.g, d.c, {A()} FROM d JOIN f ON d.id = f.k GROUP BY d.id{having()}"
        return f"SELECT {sel}, {A()} FROM d JOIN f ON d.id = f.k GROUP BY {sel}{having()}"

    def t_derived():
        # group key from one rel, partial agg on the other via EC
        k = rng.choice(["f.k", "d.id", "e.k"])
        return (f"SELECT {k}, {A()} FROM d JOIN f ON d.id = f.k JOIN e ON e.k = f.k "
                f"GROUP BY {k}{having()} ORDER BY {k}")

    def t_derived2():
        return f"SELECT f.k, d.g, {A()} FROM f JOIN d ON f.k = d.id GROUP BY f.k, d.g{having()}"

    def t_nonequi():
        gs = ", ".join(G())
        return f"SELECT {gs}, {A()} FROM d JOIN f ON d.id = f.k AND d.h <= f.w GROUP BY {gs}{having()}"

    def t_fkey():
        return f"SELECT f.w, d.g, {A()} FROM d JOIN f ON d.id = f.k GROUP BY f.w, d.g{having()}"

    def t_union():
        br2 = rng.choice(["SELECT k, w AS x, z, y, w, g2 FROM f WHERE w > 2",
                          "SELECT e.k, e.v AS x, 0::float8 AS z, 1.0 AS y, e.v AS w, NULL AS g2 FROM e"])
        if "NULL AS g2" in br2:
            br2 = br2.replace("NULL AS g2", f"NULL::{gsql.split(' COLLATE')[0]} AS g2")
        gs = ", ".join(G())
        return (f"SELECT {gs}, {A()} FROM d JOIN (SELECT k, x, z, y, w, g2 FROM f UNION ALL {br2}) f "
                f"ON d.id = f.k GROUP BY {gs}{having()}")

    def t_lateral():
        gs = ", ".join(G())
        if rng.random() < 0.5:
            return (f"SELECT {gs}, sum(s.x), count(*) FROM d, LATERAL (SELECT f.x FROM f WHERE f.k = d.id OFFSET 0) s "
                    f"GROUP BY {gs}")
        return (f"SELECT {gs}, gs.n, {A(1)} FROM d JOIN f ON d.id = f.k, LATERAL generate_series(0, coalesce(d.h, 0) % 3) gs(n) "
                f"GROUP BY {gs}, gs.n")

    def t_subplan():
        gs = ", ".join(G())
        a = rng.choice(["sum(f.x + (SELECT count(*) FROM e WHERE e.k = f.k))",
                        "count(*) FILTER (WHERE EXISTS (SELECT 1 FROM e WHERE e.id = f.w))",
                        "sum(f.x) FILTER (WHERE f.w IN (SELECT v FROM e))",
                        "max(f.x + (SELECT min(v) FROM e))"])
        return f"SELECT {gs}, {a} FROM d JOIN f ON d.id = f.k GROUP BY {gs}"

    def t_window():
        gs = ", ".join(G(1))
        w = rng.choice(["sum(sum(f.x)) OVER ()", "rank() OVER (ORDER BY count(*))", "count(*) OVER ()",
                        f"sum(count(*)) OVER (PARTITION BY {gs})"])
        return f"SELECT {gs}, sum(f.x), {w} FROM d JOIN f ON d.id = f.k GROUP BY {gs}"

    def t_sje():
        return (f"SELECT d2.g, d2.c, {A()} FROM f JOIN d d1 ON d1.id = f.k JOIN d d2 ON d2.id = d1.id "
                f"GROUP BY d2.g, d2.c").replace("d.", "d1.") if False else \
               (f"SELECT d2.g, d2.c, {A()} FROM f JOIN d ON d.id = f.k JOIN d d2 ON d2.id = d.id "
                f"GROUP BY d2.g, d2.c{having()}")

    def t_constec():
        c = rng.randint(1, 4)
        return f"SELECT d.id, d.g, {A()} FROM d JOIN f ON d.id = f.k WHERE f.k = {c} GROUP BY d.id, d.g"

    def t_leftjoin_mid():
        gs = ", ".join(G(1))
        return (f"SELECT {gs}, e.s, {A()} FROM d JOIN f ON d.id = f.k LEFT JOIN e ON e.id = d.h "
                f"GROUP BY {gs}, e.s{having()}")

    def t_gpkey_g2():
        return f"SELECT f.g2, d.flag, {A()} FROM f JOIN d ON f.k = d.id GROUP BY f.g2, d.flag"

    def t_subq_outer():
        gs = ", ".join(G(1))
        return (f"SELECT q.* FROM (SELECT {gs} AS gk, sum(f.x) AS sx, count(*) AS n FROM d JOIN f ON d.id = f.k "
                f"GROUP BY {gs}) q RIGHT JOIN e ON e.v = q.n % 5 WHERE e.id <= 10")

    templates = [t_inner, t_inner, t_leftpres, t_three, t_semi, t_dep, t_derived, t_derived2, t_nonequi, t_fkey,
                 t_union, t_lateral, t_subplan, t_window, t_sje, t_constec, t_leftjoin_mid, t_gpkey_g2, t_subq_outer]
    n = rng.randint(3, 6)
    qs = []
    for fn in rng.sample(templates, n):
        qs.append(fn())
    return {"setup": setup, "queries": qs}

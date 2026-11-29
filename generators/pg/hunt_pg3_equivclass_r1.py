import random

META = {
    "name": "hunt_pg3_equivclass_r1",
    "author_model": "claude-opus",
    "target": {},
    "hypothesis": (
        "PG19 adds add_child_rel_pathkey_equivalences(), called from generate_grouped_paths() for "
        "appendrel children under eager aggregation (on by default). It builds child EC members for "
        "the sort ECs of the grouping keys made at grouped-path time. These are the 'extra' grouping "
        "keys, appendrel columns needed only by an upper join. The new child member is built by "
        "adjust_appendrel_attrs_multilevel from the top parent, and new_relids comes from "
        "adjust_child_relids_multilevel. When the appendrel is a flattened UNION ALL whose branches "
        "output non-Vars (constants, k+0, coalesce(k,0), k%3, NULL::int, lower(s), which become "
        "PlaceHolderVars or Consts in the translation), and when a UNION ALL member is itself a "
        "partitioned table with sub-partitions or partitions with permuted or dropped columns "
        "(multilevel top_parent), the child member can be a Const or PHV marked non-const. It can "
        "also have relids that do not match the child, or be skipped by the 'already has a child "
        "version' test. Sorting or grouping the child then fails with 'could not find pathkey item "
        "to sort', an Assert in add_child_eq_member or createplan, or a wrong partial-grouping order "
        "that yields wrong aggregates. The fresh ECs only arise when the extra key is not already in "
        "an equality EC with the same opfamily and collation: non-equi joins, IS NOT DISTINCT FROM, "
        "OR joins, a COLLATE \"C\" equality, an expression EC member, or a left-join clause."
    ),
    "preconditions": (
        "Aggregates whose arguments come only from the appendrel side a, and GROUP BY on t columns "
        "not equated to a, so the a join columns become extra grouping keys "
        "(is_var_needed_by_join with an equalimage-capable type: int, text with a deterministic "
        "collation, date). a is never on the nullable side of an outer join, and no join clause is "
        "volatile or has PHVs in the parent reltarget. Children are large with few distinct keys, so "
        "rows/groups >= min_eager_agg_group_size (8). Grouping is sortable, so "
        "add_child_rel_pathkey_equivalences runs for every IS_OTHER_REL child."
    ),
    "description": "eager aggregation over partitioned / inheritance / UNION ALL appendrels with extra join grouping keys, checked against a non-pushable equivalent",
}

TEXTS = ["'a'", "'b'", "'B'", "''", "'ab'"]


def _edge(rng, key, fallback):
    vals = [v for v in EDGES.get(key, ()) if v and v.strip().upper() != "NULL"]
    if not vals:
        return fallback
    return rng.choice(vals)


def _row_select(nrows, off):
    # columns k, v, s, d, w ; v never NULL ; small key cardinalities
    return (
        "SELECT CASE WHEN i % 41 = 0 THEN NULL ELSE (i + " + str(off) + ") % 10 END, "
        "(i * 7 + " + str(off) + ") % 100, "
        "CASE (i + " + str(off) + ") % 6 WHEN 0 THEN 'a' WHEN 1 THEN 'b' WHEN 2 THEN 'B' "
        "WHEN 3 THEN '' WHEN 4 THEN 'ab' ELSE NULL END, "
        "date '2000-01-01' + ((i + " + str(off) + ") % 20), "
        "CASE WHEN i % 29 = 0 THEN NULL ELSE i % 7 END "
        "FROM generate_series(1, " + str(nrows) + ") i"
    )


def _edge_rows(rng):
    imax = "2147483647"
    imin = "-2147483648"
    return [
        "(" + imax + ", 1, 'a', date '2000-01-03', 1)",
        "(" + imin + ", 2, 'b', date '2000-01-04', 2)",
        "(NULL, 3, NULL, NULL, NULL)",
        "(3, 4, 'a', date '2000-01-05', 3)",
        "(3, 4, 'a', date '2000-01-05', 3)",
    ]


def _cols_insert(tbl):
    return "INSERT INTO " + tbl + " (k, v, s, d, w) "


def _make_partitioned(rng, setup, name):
    kind = rng.choice(["list", "range", "hash"])
    setup.append("CREATE TABLE " + name + " (k int, v int NOT NULL, s text, d date, w int) PARTITION BY "
                 + {"list": "LIST (k)", "range": "RANGE (k)", "hash": "HASH (k)"}[kind])
    # partition with permuted + dropped column, attached later
    pa = name + "_a"
    setup.append("CREATE TABLE " + pa + " (w int, junk int, s text, d date, v int NOT NULL, k int)")
    setup.append("ALTER TABLE " + pa + " DROP COLUMN junk")
    if kind == "list":
        setup.append("ALTER TABLE " + name + " ATTACH PARTITION " + pa + " FOR VALUES IN (0, 1, 2, 3)")
        setup.append("CREATE TABLE " + name + "_b PARTITION OF " + name + " FOR VALUES IN (4, 5, 6) PARTITION BY RANGE (v)")
        setup.append("CREATE TABLE " + name + "_b1 PARTITION OF " + name + "_b FOR VALUES FROM (MINVALUE) TO (50)")
        setup.append("CREATE TABLE " + name + "_b2 PARTITION OF " + name + "_b FOR VALUES FROM (50) TO (MAXVALUE)")
        setup.append("CREATE TABLE " + name + "_c PARTITION OF " + name + " FOR VALUES IN (1000)")
        setup.append("CREATE TABLE " + name + "_d PARTITION OF " + name + " DEFAULT")
    elif kind == "range":
        setup.append("ALTER TABLE " + name + " ATTACH PARTITION " + pa + " FOR VALUES FROM (MINVALUE) TO (4)")
        setup.append("CREATE TABLE " + name + "_b PARTITION OF " + name + " FOR VALUES FROM (4) TO (7) PARTITION BY LIST (w)")
        setup.append("CREATE TABLE " + name + "_b1 PARTITION OF " + name + "_b FOR VALUES IN (0, 1, 2, 3)")
        setup.append("CREATE TABLE " + name + "_b2 PARTITION OF " + name + "_b DEFAULT")
        setup.append("CREATE TABLE " + name + "_c PARTITION OF " + name + " FOR VALUES FROM (1000) TO (2000)")
        setup.append("CREATE TABLE " + name + "_d PARTITION OF " + name + " DEFAULT")
    else:
        setup.append("ALTER TABLE " + name + " ATTACH PARTITION " + pa + " FOR VALUES WITH (MODULUS 3, REMAINDER 0)")
        setup.append("CREATE TABLE " + name + "_b PARTITION OF " + name + " FOR VALUES WITH (MODULUS 3, REMAINDER 1) PARTITION BY RANGE (v)")
        setup.append("CREATE TABLE " + name + "_b1 PARTITION OF " + name + "_b FOR VALUES FROM (MINVALUE) TO (50)")
        setup.append("CREATE TABLE " + name + "_b2 PARTITION OF " + name + "_b FOR VALUES FROM (50) TO (MAXVALUE)")
        setup.append("CREATE TABLE " + name + "_c PARTITION OF " + name + " FOR VALUES WITH (MODULUS 3, REMAINDER 2)")
    n = rng.choice([2400, 3000, 4000])
    setup.append(_cols_insert(name) + _row_select(n, rng.randint(0, 9)))
    setup.append(_cols_insert(name) + "VALUES " + ", ".join(_edge_rows(rng)))
    if rng.random() < 0.6:
        setup.append("CREATE INDEX ON " + name + " (k)")
    if rng.random() < 0.3:
        setup.append("CREATE INDEX ON " + name + " (s, k)")
    setup.append("ANALYZE " + name)


def _make_plain(rng, setup, name, n, empty=False):
    setup.append("CREATE TABLE " + name + " (k int, v int NOT NULL, s text, d date, w int)")
    if not empty:
        setup.append(_cols_insert(name) + _row_select(n, rng.randint(0, 9)))
        if rng.random() < 0.7:
            setup.append(_cols_insert(name) + "VALUES " + ", ".join(_edge_rows(rng)))
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON " + name + " (k)")
    setup.append("ANALYZE " + name)


def _make_inherit(rng, setup):
    setup.append("CREATE TABLE ip (k int, v int NOT NULL, s text, d date, w int)")
    setup.append("CREATE TABLE ic1 (extra int) INHERITS (ip)")
    setup.append("CREATE TABLE ic2 (junk text, k int, extra2 int) INHERITS (ip)")
    setup.append("ALTER TABLE ic2 DROP COLUMN junk")
    setup.append("CREATE TABLE ic3 () INHERITS (ip)")
    setup.append(_cols_insert("ip") + _row_select(rng.choice([300, 800]), 1))
    setup.append(_cols_insert("ic1") + _row_select(rng.choice([1500, 2500]), 2))
    setup.append(_cols_insert("ic2") + _row_select(rng.choice([1500, 2000]), 3))
    setup.append(_cols_insert("ic2") + "VALUES " + ", ".join(_edge_rows(rng)))
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON ic1 (k)")
    setup.append("ANALYZE ip")
    setup.append("ANALYZE ic1")
    setup.append("ANALYZE ic2")
    setup.append("ANALYZE ic3")


KEXPRS = ["k", "k + 0", "coalesce(k, 0)", "7", "k % 3", "NULL::int", "k - 0", "CASE WHEN w > 3 THEN k END"]
SEXPRS = ["s", "lower(s)", "'z'::text", "coalesce(s, 'n')", "s || ''"]
DEXPRS = ["d", "d", "date '2000-01-07'", "coalesce(d, date '2000-01-01')"]


def _branch(rng, tbl, plain, where_ok=True):
    if plain:
        k, s, d = "k", "s", "d"
    else:
        k, s, d = rng.choice(KEXPRS), rng.choice(SEXPRS), rng.choice(DEXPRS)
    sql = "SELECT " + k + " AS k, v, " + s + " AS s, " + d + " AS d, w FROM " + tbl
    if where_ok and rng.random() < 0.25:
        sql += " WHERE " + rng.choice(["v > 5", "w IS NOT NULL", "k IS DISTINCT FROM 9"])
    return sql


def _make_source(rng, setup):
    kind = rng.choice(["part", "inherit", "ua", "ua", "ua_part", "ua_part"])
    if kind == "part":
        _make_partitioned(rng, setup, "p")
        return kind, "p a"
    if kind == "inherit":
        _make_inherit(rng, setup)
        return kind, "ip a"
    _make_plain(rng, setup, "u1", rng.choice([1200, 2000]))
    _make_plain(rng, setup, "u2", rng.choice([1200, 2000]))
    _make_plain(rng, setup, "u3", 0, empty=True)
    tbls = ["u1", "u2"]
    if kind == "ua_part":
        _make_partitioned(rng, setup, "p")
        tbls.append("p")
    if rng.random() < 0.4:
        tbls.append("u3")
    rng.shuffle(tbls)
    nplain = rng.randint(0, 1)
    branches = []
    for i, tb in enumerate(tbls):
        branches.append(_branch(rng, tb, plain=(i < nplain or (tb == "p" and rng.random() < 0.5))))
    return kind, "(" + " UNION ALL ".join(branches) + ") a"


def _make_t(rng, setup):
    setup.append("CREATE TABLE t (id int PRIMARY KEY, g int, k int, k8 bigint, s text, d date)")
    n = rng.choice([40, 60, 120])
    setup.append(
        "INSERT INTO t SELECT i, CASE WHEN i % 11 = 0 THEN NULL ELSE i % 5 END, "
        "CASE WHEN i % 13 = 0 THEN NULL ELSE i % 12 - 1 END, "
        "CASE WHEN i % 13 = 0 THEN NULL ELSE (i % 12 - 1)::bigint END, "
        "CASE i % 5 WHEN 0 THEN 'a' WHEN 1 THEN 'b' WHEN 2 THEN 'B' WHEN 3 THEN NULL ELSE '' END, "
        "date '2000-01-01' + (i % 25) "
        "FROM generate_series(1, " + str(n) + ") i")
    setup.append(
        "INSERT INTO t VALUES (" + str(n + 1) + ", 1, 2147483647, 2147483647, 'a', date '2000-01-03'), "
        "(" + str(n + 2) + ", 2, -2147483648, -2147483648, 'b', date '2000-01-04'), "
        "(" + str(n + 3) + ", NULL, NULL, 9223372036854775807, NULL, NULL), "
        "(" + str(n + 4) + ", 3, 3, 3, 'a', date '2000-01-05')")
    if rng.random() < 0.5:
        setup.append("CREATE INDEX ON t (k)")
    setup.append("ANALYZE t")


# Join conditions mostly chosen so the bare a-column key gets a fresh EC at grouped-path time.
def _join_conds(rng):
    fresh = [
        "a.k < t.k",
        "a.k IS NOT DISTINCT FROM t.k",
        "(a.k = t.k OR a.w = t.k)",
        "a.s = t.s COLLATE \"C\"",
        "a.k::bigint + 1 = t.k8",
        "a.d > t.d AND a.k <= t.k",
        "a.k <> t.k AND a.s IS NOT DISTINCT FROM t.s",
        "a.s COLLATE \"C\" = t.s AND a.k::bigint = t.k8 + 0",
        "(a.k, a.s) IS NOT DISTINCT FROM (t.k, t.s)",
        "a.d = t.d + 1",
    ]
    control = ["a.k = t.k", "a.k = t.k8", "a.d = t.d AND a.k = t.k", "a.s = t.s AND a.k = 3"]
    return rng.choice(fresh) if rng.random() < 0.78 else rng.choice(control)


def _pred_a(rng):
    e_int = _edge(rng, "INTEGER", "2147483647")
    e_date = _edge(rng, "DATE", "'infinity'::date")
    e_text = _edge(rng, "TEXT", "''")
    return rng.choice([
        "a.k IS NOT NULL",
        "a.k IS NULL",
        "a.k <> " + e_int,
        "a.k < " + e_int,
        "coalesce(a.k, -1) >= 2",
        "a.k IN (1, 3, 5, " + e_int + ")",
        "a.k NOT IN (2, 4)",
        "NOT (a.v < 20)",
        "a.s IS DISTINCT FROM 'b'",
        "a.s >= " + e_text,
        "CASE WHEN a.w > 3 THEN a.k ELSE a.v END < 50",
        "a.d < " + e_date,
        "a.d IS NOT NULL",
        "a.k BETWEEN 1 AND 8",
        "a.k = 3",
        "EXISTS (SELECT 1 FROM t t3 WHERE t3.k = a.k AND t3.g IS NOT NULL)",
        "a.k IN (SELECT t4.k FROM t t4 WHERE t4.g = 2)",
        "a.w IS DISTINCT FROM a.k",
    ])


def _pred_t(rng):
    e_big = _edge(rng, "BIGINT", "9223372036854775807")
    return rng.choice([
        "t.g IS NOT NULL",
        "t.g IS DISTINCT FROM 3",
        "t.k > 0",
        "coalesce(t.g, 0) < 4",
        "t.k8 < " + e_big,
        "(t.s IS NULL OR t.s > 'a')",
        "NOT (t.k IN (1, 2))",
        "t.d >= date '2000-01-02'",
    ])


def _where(rng, nullable_t):
    parts = [_pred_a(rng)]
    if rng.random() < 0.6:
        parts.append(_pred_t(rng))
    if len(parts) == 2 and rng.random() < 0.3:
        return "(" + parts[0] + " OR " + parts[1] + ")"
    if rng.random() < 0.15:
        return "TRUE"
    return " AND ".join(parts)


GCOLS = ["t.g", "t.g, t.s", "t.d", "t.g, t.k8", "t.s", "t.g, t.d"]


def _aggs(blocked, nullable_t):
    tid = "coalesce(t.id, 0)" if nullable_t else "t.id"
    sumv = ("sum(a.v + 0 * " + tid + ")") if blocked else "sum(a.v)"
    return "count(*) AS c, " + sumv + " AS sv, count(a.k) AS ck, min(a.s) AS mins, max(a.d) AS maxd, max(a.w) AS mw"


def _query(src, cond, where, gcols, left, blocked, having=None, extra_join=None):
    if left:
        frm = src + " LEFT JOIN t ON " + cond
    else:
        frm = "t JOIN " + src + " ON " + cond
    if extra_join:
        frm += " " + extra_join
    sql = "SELECT " + gcols + ", " + _aggs(blocked, left) + " FROM " + frm
    if where != "TRUE":
        sql += " WHERE " + where
    sql += " GROUP BY " + gcols
    if having:
        sql += " HAVING " + having
    return sql


def _diff(q1, q2):
    return "((" + q1 + ") EXCEPT ALL (" + q2 + ")) UNION ALL ((" + q2 + ") EXCEPT ALL (" + q1 + "))"


def generate(rng):
    setup = []
    _make_t(rng, setup)
    kind, src = _make_source(rng, setup)

    cond1 = _join_conds(rng)
    w1 = _where(rng, False)
    g1 = rng.choice(GCOLS)
    q1 = _query(src, cond1, w1, g1, left=False, blocked=False)

    cond2 = _join_conds(rng)
    w2 = _where(rng, True)
    g2 = rng.choice(GCOLS)
    q2 = _query(src, cond2, w2, g2, left=True, blocked=False)

    cond3 = _join_conds(rng)
    w3 = _where(rng, False)
    g3 = rng.choice(["t.g", "t2.g", "t.g, t2.s"])
    ej = "JOIN t t2 ON t2.id = t.id + " + str(rng.randint(0, 3))
    q3 = _query(src, cond3, w3, g3, left=False, blocked=False,
                having=rng.choice([None, "count(*) > 1", "sum(a.v) IS NOT NULL"]), extra_join=ej)

    queries = [q1, q2, q3]
    queries.append({"sql": _diff(q1, _query(src, cond1, w1, g1, left=False, blocked=True)),
                    "expect_empty": True})
    queries.append({"sql": _diff(q2, _query(src, cond2, w2, g2, left=True, blocked=True)),
                    "expect_empty": True})
    q3b = _query(src, cond3, w3, g3, left=False, blocked=True,
                 having=None, extra_join=ej)
    q3a = _query(src, cond3, w3, g3, left=False, blocked=False, having=None, extra_join=ej)
    queries.append({"sql": _diff(q3a, q3b), "expect_empty": True})
    return {"setup": setup, "queries": queries}

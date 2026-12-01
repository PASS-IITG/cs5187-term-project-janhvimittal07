"""Engine-independent semantic oracles (TLP, NoREC; Rigger & Su, OOPSLA 2020 / ESEC/FSE 2020), applied to the queries of
LLM-written generators. Pure SQL construction with sqlglot; the executor children run the variants and compare.

Why on top of the configuration differential: an optimizer switch only finds a bug in the code it turns OFF. Rewrites that
run in both configurations (PostgreSQL's constant folding, outer-join reduction, subquery pull-up; DuckDB's expression
rewriter when the target is an operator) give the same wrong answer twice. TLP and NoREC compare DIFFERENT queries that
must agree, so a rewrite that is wrong for one of them shows.

    tlp_wrap(Q)    any query (aggregates, set operations too). Q's output is partitioned by a predicate p on its output
                   columns: rows(Q) == rows(SELECT * FROM (Q) s WHERE p) + ... WHERE NOT p + ... WHERE p IS NULL.
                   The planner pushes p into Q (through joins, GROUP BY -> HAVING, UNION branches), so this exercises
                   qual push-down, pull-up and outer-join reduction with a predicate that did not come from the LLM.
    tlp_where(Q)   plain SELECT (no aggregate/DISTINCT/window/LIMIT/set op): partition Q-without-its-WHERE by the query's
                   own WHERE w (the predicate the LLM aimed at the rule) and by a random predicate on a base column.
    norec(Q)       any SELECT with a WHERE w over a FROM: count(*) ... WHERE w == sum(CASE WHEN w THEN 1 ELSE 0 END)
                   over the same FROM (select list, GROUP BY, HAVING, ORDER BY, LIMIT dropped). The second form gives
                   the optimizer nothing to filter on.
Every function returns a list of checks: {"oracle", "whole": sql, "parts": [sql, ...]} (TLP: rows(whole) == union of
rows(parts)) or {"oracle", "opt": sql, "ref": sql} (NoREC: the single numbers are equal).
"""
from __future__ import annotations

import random

import sqlglot
from sqlglot import exp

CMP = ["=", "<", ">", "<=", ">=", "<>"]


MYSQL_LIKE = ("mysql", "tidb")


def _sg(dialect: str) -> str:
    """The sqlglot dialect: sqlglot has no TiDB dialect; TiDB parses MySQL syntax."""
    return "mysql" if dialect == "tidb" else dialect


def _mysql_cast_target(typ: str) -> str | None:
    """MySQL / TiDB CAST() accepts only a few target types; None = leave the literal uncast (MySQL compares it by type)."""
    t = typ.lower()
    if "unsigned" in t:
        return "UNSIGNED"
    for k, target in (("bigint", "SIGNED"), ("tinyint", "SIGNED"), ("smallint", "SIGNED"), ("mediumint", "SIGNED"),
                      ("int", "SIGNED"), ("decimal", typ.upper().replace("UNSIGNED", "").strip()), ("double", "DOUBLE"),
                      ("float", "FLOAT"), ("datetime", "DATETIME(6)"), ("timestamp", "DATETIME(6)"), ("date", "DATE"),
                      ("time", "TIME(6)"), ("json", "JSON"), ("year", "YEAR"), ("bit", "UNSIGNED")):
        if t.startswith(k):
            return target
    if any(k in t for k in ("char", "text", "enum", "set", "blob", "binary")):
        return "CHAR"
    return None


def _lit(v: str, typ: str, dialect: str) -> str:
    q = "'" + v.replace("'", "''") + "'"
    if dialect in MYSQL_LIKE:                    # TiDB and MySQL: CAST(... AS VARCHAR(n)) / INTEGER are not valid targets
        target = _mysql_cast_target(typ)
        return f"CAST({q} AS {target})" if target else q
    return f"CAST({q} AS {typ})"


def _pred(rng: random.Random, col: str, typ: str, values: list, dialect: str) -> str:
    vals = [v for v in values if v is not None]
    r = rng.random()
    if not vals or r < 0.12:
        return f"({col} IS NULL)"
    v = rng.choice(vals)
    if r < 0.2:
        if dialect in MYSQL_LIKE:                # no IS DISTINCT FROM: NULL-safe equality <=> negated
            return f"(NOT ({col} <=> {_lit(v, typ, dialect)}))"
        return f"({col} IS DISTINCT FROM {_lit(v, typ, dialect)})"
    return f"({col} {rng.choice(CMP)} {_lit(v, typ, dialect)})"


def _combine(rng: random.Random, preds: list[str]) -> str:
    if len(preds) == 1 or rng.random() < 0.5:
        return preds[0]
    a, b = preds[0], preds[1]
    return rng.choice([f"({a} AND {b})", f"({a} OR {b})", f"(NOT ({a} AND {b}))", f"(NOT {a})"])


def _partitions(base: str, p: str) -> list[str]:
    return [f"{base} WHERE {p}", f"{base} WHERE NOT {p}", f"{base} WHERE ({p}) IS NULL"]


def strip(sql: str) -> str:
    return sql.strip().rstrip(";").strip()


def tlp_wrap(sql: str, out_types: list[str], out_rows: list[tuple], rng: random.Random, dialect: str) -> list[dict]:
    """out_types: SQL type names of Q's output columns; out_rows: Q's rows as text values (for literals that hit)."""
    n = len(out_types)
    if n == 0 or n > 40:
        return []
    cols = [f"c{i}" for i in range(n)]
    usable = [i for i, t in enumerate(out_types) if t and not any(k in t.lower() for k in ("json", "[]", "map", "struct", "union", "variant",
                                                                                        "xml", "point", "box", "polygon", "line", "circle",
                                                                                        "tsvector", "tsquery", "bytea", "blob", "bit", "unknown"))]
    if not usable:
        return []
    if dialect == "tidb":                        # TiDB has no derived-table column list; a CTE column list is equivalent
        base = f"WITH s({', '.join(cols)}) AS ({strip(sql)}) SELECT * FROM s"
    else:
        base = f"SELECT * FROM ({strip(sql)}) AS s({', '.join(cols)})"
    preds = []
    for _ in range(2):
        i = rng.choice(usable)
        preds.append(_pred(rng, f"s.c{i}", out_types[i], [r[i] for r in out_rows[:50]], dialect))
    p = _combine(rng, preds)
    return [{"oracle": "tlp_wrap", "whole": base, "parts": _partitions(base, p), "p": p}]


def _plain_select(t: exp.Expression) -> bool:
    if not isinstance(t, exp.Select) or not t.args.get("from_"):
        return False
    if t.args.get("group") or t.args.get("having") or t.args.get("distinct") or t.args.get("limit") or t.args.get("offset") \
            or t.args.get("qualify") or t.args.get("with"):
        return False
    for e in t.expressions:
        if e.find(exp.AggFunc) or e.find(exp.Window):
            return False
    return True


def base_tables(t: exp.Select) -> list[tuple[str, str]]:
    """(table name, name to qualify columns with) for plain tables directly in FROM / JOIN (not in subqueries)."""
    out = []
    srcs = [t.args["from_"].this] + [j.this for j in (t.args.get("joins") or [])]
    for s in srcs:
        if isinstance(s, exp.Table) and not s.args.get("db"):
            out.append((s.name, s.alias_or_name))
    return out


def tlp_where(sql: str, catalog: dict, samples: dict, rng: random.Random, dialect: str) -> list[dict]:
    """catalog: table -> [(column, type)]; samples: (table, column) -> [text values]."""
    try:
        t = sqlglot.parse_one(strip(sql), read=_sg(dialect))
    except Exception:  # noqa: BLE001
        return []
    if not _plain_select(t):
        return []
    checks = []
    w = t.args.get("where")
    q0 = t.copy()
    q0.set("where", None)
    q0.set("order", None)
    base = q0.sql(dialect=_sg(dialect))
    if w is not None:
        own = w.this.sql(dialect=_sg(dialect))
        checks.append({"oracle": "tlp_where_own", "whole": base, "parts": _partitions(base, f"({own})"), "p": own})
    tabs = [(tn, al) for tn, al in base_tables(t) if catalog.get(tn.lower())]
    if tabs:
        tn, al = rng.choice(tabs)
        col, typ = rng.choice(catalog[tn.lower()])
        p = _pred(rng, f"{al}.{col}", typ, samples.get((tn.lower(), col), []), dialect)
        whole = t.copy()
        whole.set("order", None)
        wsql = whole.sql(dialect=_sg(dialect))
        parts = []
        for part in (p, f"NOT {p}", f"({p}) IS NULL"):
            x = t.copy()
            x.set("order", None)
            x = x.where(part, dialect=_sg(dialect), copy=False)        # ANDs with the existing WHERE
            parts.append(x.sql(dialect=_sg(dialect)))
        checks.append({"oracle": "tlp_where", "whole": wsql, "parts": parts, "p": p})
    return checks


def norec(sql: str, dialect: str) -> list[dict]:
    try:
        t = sqlglot.parse_one(strip(sql), read=_sg(dialect))
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(t, exp.Select) or not t.args.get("from_") or not t.args.get("where") or t.args.get("with"):
        return []
    w = t.args["where"].this
    if w.find(exp.AggFunc) or w.find(exp.Window):
        return []
    core = exp.Select().from_(t.args["from_"].this.copy(), copy=False)
    for j in t.args.get("joins") or []:
        core.append("joins", j.copy())
    # built from the parsed tree, never by re-parsing a string: sqlglot's generic dialect renders `x IS NOT NULL` as
    # `NOT x IS NULL`, which for a row value means something else in PostgreSQL (all fields non-null vs any field non-null)
    opt = core.copy().select(exp.Count(this=exp.Star()), copy=False).where(w.copy(), copy=False)
    case = exp.Case(ifs=[exp.If(this=w.copy(), true=exp.Literal.number(1))], default=exp.Literal.number(0))
    ref = core.copy().select(exp.Sum(this=case), copy=False)
    return [{"oracle": "norec", "opt": opt.sql(dialect=_sg(dialect)), "ref": ref.sql(dialect=_sg(dialect)), "p": w.sql(dialect=_sg(dialect))}]



def roundtrip(sql: str, dialect: str) -> str | None:
    """sqlglot's own rendering of the whole query, or None if it cannot parse it. tlp_where and norec rebuild queries through
    sqlglot; the executors run this rendering next to the original and skip those two oracles when the rows differ, so a
    rendering that changes the meaning (e.g. ROW(..) IS NOT NULL -> NOT ROW(..) IS NULL) can never become a finding."""
    try:
        return sqlglot.parse_one(strip(sql), read=_sg(dialect)).sql(dialect=_sg(dialect))
    except Exception:  # noqa: BLE001
        return None

"""PostgreSQL adapter (target: a local cassert build of the newest release, REL_19_0; see engines/PG_SETUP.md).

Differences from DuckDB that shape this adapter:
  * switches   PostgreSQL has no "disable optimizer X". It has planner GUCs (`enable_hashjoin`, `enable_memoize`, ...,
               listed by `SELECT name FROM pg_settings WHERE name LIKE 'enable_%'`). Most LOGICAL rewrites (constant
               folding in eval_const_expressions, subquery pull-up, qual push-down) have no switch at all, so for those
               targets the judge relies on the semantic oracles (TLP / NoREC, in the core) and on coverage, not on a flip.
  * findings   SQLSTATE class XX (XX000 internal_error: "unrecognized node type", "could not find ..."), and a backend
               crash (assertion TRAP in a cassert build, SIGSEGV): the connection drops and the postmaster restarts.
  * isolation  one server; every (case, config) gets its own fresh schema, the way DuckDB gets a fresh :memory: database.
  * plans      EXPLAIN (FORMAT JSON, COSTS OFF, VERBOSE): no costs, so plan signatures do not move with statistics noise.

Connection: $SLDF_PG_DSN (default: unix socket in ~/cs5187/pg/run, port 5499, database sldf). Driver: psycopg 3 (binary wheel)
in $SLDF_PG_PY (default ~/cs5187/pg/.venv/bin/python).
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from engines import Engine

PG_HOME = Path(os.environ.get("SLDF_PG_HOME", Path.home() / "cs5187" / "pg"))
PY = os.environ.get("SLDF_PG_PY", str(PG_HOME / ".venv" / "bin" / "python"))
DSN = os.environ.get("SLDF_PG_DSN", f"host={PG_HOME / 'run'} port=5499 dbname=sldf")

# settings of the extra execution configuration "parallel": force parallel plans even for tiny tables
PARALLEL = ["SET debug_parallel_query = on", "SET parallel_setup_cost = 0", "SET parallel_tuple_cost = 0",
            "SET min_parallel_table_scan_size = 0", "SET min_parallel_index_scan_size = 0", "SET max_parallel_workers_per_gather = 2"]

EXEC_CHILD = r'''
import json, re, sys, time, hashlib, decimal
import psycopg
d = json.load(sys.stdin)
DSN = d["dsn"]
PARALLEL = d["parallel"]
BASE = ["SET statement_timeout = '20s'", "SET lock_timeout = '5s'", "SET client_min_messages = warning",
        "SET TimeZone = 'UTC'", "SET extra_float_digits = 0", "SET max_parallel_workers_per_gather = 0"]
# results that legitimately differ between executions or plans
NONDET = re.compile(r"\b(random|setseed|gen_random_uuid|uuidv[47]|now|clock_timestamp|statement_timestamp|transaction_timestamp|"
                    r"timeofday|current_(timestamp|time|date)|localtime(stamp)?|txid_\w+|pg_current_xact_id|pg_backend_pid|"
                    r"inet_\w+|version|current_setting|pg_\w+|ctid|xmin|xmax|cmin|cmax|tableoid|tablesample|"
                    r"array_agg|string_agg|json_agg|jsonb_agg|json_object_agg|jsonb_object_agg|xmlagg|any_value|"
                    r"mode|percentile_disc|row_number|ntile|first_value|last_value|nth_value|lag|lead)\b", re.I)
LIMITY = re.compile(r"\b(limit|offset|fetch\s+first|fetch\s+next)\b|\bdistinct\s+on\b", re.I)

def norm(v):
    if isinstance(v, float):
        if v != v: return "NaN"
        if abs(v) < 1e-9: return 0.0
        return float(f"{v:.7g}")
    if isinstance(v, decimal.Decimal):
        if v.is_nan(): return "NaN"
        return str(v.normalize()) if v == v.to_integral_value() or abs(v) < 1e15 else str(v)
    if isinstance(v, (list, tuple)): return tuple(norm(x) for x in v)
    if isinstance(v, dict): return tuple(sorted((k, norm(x)) for k, x in v.items()))
    if isinstance(v, (bytes, memoryview)): return bytes(v).hex()
    return v

FLOAT_OIDS = {700, 701}
NUMERIC_OIDS = {1700}
def text_rows(cur):
    """Rows as PostgreSQL's own text output (no Python type conversion: infinity dates, year > 9999, 24:00 all survive).
    Only float and numeric columns are parsed, to normalise summation-order noise the same way for every plan."""
    res = cur.pgresult
    if res is None or cur.description is None:
        return []
    nf = res.nfields
    oids = [res.ftype(j) for j in range(nf)]
    out = []
    for i in range(res.ntuples):
        row = []
        for j in range(nf):
            v = res.get_value(i, j)
            if v is None:
                row.append(None); continue
            s = v.decode("utf-8", "replace")
            if oids[j] in FLOAT_OIDS:
                try:
                    f = float(s)
                    row.append("NaN" if f != f else (0.0 if abs(f) < 1e-9 else float(f"{f:.7g}")))
                except ValueError:
                    row.append(s)
            elif oids[j] in NUMERIC_OIDS:
                try:
                    dv = decimal.Decimal(s)
                    row.append("NaN" if dv.is_nan() else str(dv.normalize()) if dv.is_finite() else s)
                except decimal.InvalidOperation:
                    row.append(s)
            else:
                row.append("0" if s == "-0" else s)     # '-0' via ::text: -0 = 0, so min/max/DISTINCT may legally return either
        out.append(tuple(row))
    return out

MAX_ROWS = d.get("max_rows", 20000)
class TooLarge(Exception):
    """A result too big to compare: fetching it whole once took the executor past 3 GB and the hunt was OOM-killed."""

def norm(s, oid):
    if s is None: return None
    if oid in FLOAT_OIDS:
        try:
            f = float(s)
            return "NaN" if f != f else (0.0 if abs(f) < 1e-9 else float(f"{f:.7g}"))
        except ValueError:
            return s
    if oid in NUMERIC_OIDS:
        try:
            dv = decimal.Decimal(s)
            return "NaN" if dv.is_nan() else str(dv.normalize()) if dv.is_finite() else s
        except decimal.InvalidOperation:
            return s
    return "0" if s == "-0" else s

def fetch_capped(cur, sql):
    """(rows, column type oids) of one statement, at most MAX_ROWS rows held in memory (libpq single-row mode; the
    server still runs the normal plan, parallel included). More rows -> TooLarge, and the server query is cancelled."""
    out, oids = [], None
    for r in cur.stream(sql):
        if oids is None:
            oids = [c.type_code for c in cur.description]
        out.append(tuple(norm(v, oids[j]) for j, v in enumerate(r)))
        if len(out) > MAX_ROWS:
            break
    if len(out) > MAX_ROWS:
        raise TooLarge(f"result has more than {MAX_ROWS} rows; keep results small (add a selective WHERE or aggregate)")
    return out, (oids if oids is not None else [c.type_code for c in (cur.description or [])])

class Crash(Exception):
    pass

def connect(wait=60.0):
    t0 = time.time()
    while True:
        try:
            c = psycopg.connect(DSN, autocommit=True, connect_timeout=10)
            from psycopg.types.string import TextLoader
            for (o,) in c.execute("SELECT oid FROM pg_type").fetchall():   # rows stay PostgreSQL's raw text (types made later: text by default)
                c.adapters.register_loader(o, TextLoader)
            return c
        except psycopg.OperationalError:
            if time.time() - t0 > wait: raise
            time.sleep(0.5)      # the postmaster is restarting after a backend crash

conn = [connect()]
ORC = {}
if d.get("oracles_src"):
    exec(compile(d["oracles_src"], "oracles.py", "exec"), ORC)
import random as _random
MAX_ORACLE_QUERIES = d.get("max_oracle_queries", 3)
TYPES = {}
STATS = {}

def typname(oid):
    if oid not in TYPES:
        try: TYPES[oid] = ex(f"SELECT format_type({int(oid)}, NULL)", fetch=True)[0][0]
        except Crash: raise
        except Exception: TYPES[oid] = None
    return TYPES[oid]

def run_typed(sql):
    try:
        with conn[0].cursor() as cur:
            rows, oids = fetch_capped(cur, sql)
    except (psycopg.OperationalError, psycopg.InterfaceError) as e:
        if conn[0].closed or conn[0].broken:
            try: conn[0].close()
            except Exception: pass
            conn[0] = connect()
            raise Crash(" ".join(str(e).split())[:200])
        raise
    return rows, [typname(o) for o in oids]

def rows_of(sql):
    """('ok', sorted rows) | ('internal'|'fatal'|'err', message)"""
    try:
        return "ok", sorted(repr(r) for r in ex(sql, fetch=True))
    except Exception as e:
        return classify(e), errtext(e)

def catalog_info():
    cat, samples = {}, {}
    try:
        for t, c, ty in ex("SELECT table_name, column_name, format_type(a.atttypid, a.atttypmod) FROM information_schema.columns ic "
                           "JOIN pg_attribute a ON a.attrelid = (quote_ident(ic.table_schema) || '.' || quote_ident(ic.table_name))::regclass "
                           "AND a.attname = ic.column_name WHERE ic.table_schema = current_schema() ORDER BY 1, ordinal_position", fetch=True)[:60]:
            if any(k in ty for k in ("json", "[]", "xml", "bytea", "tsvector", "point", "box")): continue
            cat.setdefault(t.lower(), []).append((c, ty))
            vals = ex(f'SELECT DISTINCT "{c}"::text FROM "{t}" LIMIT 6', fetch=True)
            samples[(t.lower(), c)] = [v[0] for v in vals]
    except Crash: raise
    except Exception:
        pass
    return cat, samples

def oracle_findings(q, seed, cat, samples):
    """Run the TLP / NoREC variants of one query (already known to be ok and comparable) on the current schema."""
    if not ORC: return []
    rng = _random.Random(seed)
    out = []
    try:
        base_rows, types = run_typed(q)
    except Crash as e:
        return [{"kind": "fatal", "config": "oracle", "detail": str(e)[:200]}]
    except Exception:
        return []
    checks = []
    try:
        checks += ORC["tlp_wrap"](q, types, base_rows, rng, "postgres")      # embeds q's own text: no re-rendering
    except Exception:
        pass
    rt = ORC["roundtrip"](q, "postgres") if "roundtrip" in ORC else None
    same = rt is not None and (rt.strip() == q.strip().rstrip(";").strip() or rows_of(rt) == rows_of(q))
    if same:
        try:
            checks += ORC["tlp_where"](q, cat, samples, rng, "postgres")
            checks += ORC["norec"](q, "postgres")
        except Exception:
            pass
    else:
        STATS["render_mismatch_skipped"] = STATS.get("render_mismatch_skipped", 0) + 1
    for c in checks:
        sqls = [c["whole"]] + c["parts"] if "parts" in c else [c["opt"], c["ref"]]
        res = [rows_of(x) for x in sqls]
        STATS[c["oracle"] + (":ok" if all(st == "ok" for st, _ in res) else ":variant_error")] = STATS.get(c["oracle"] + (":ok" if all(st == "ok" for st, _ in res) else ":variant_error"), 0) + 1
        bad = [(st, v) for st, v in res if st in ("internal", "fatal")]
        if bad:
            out.append({"kind": bad[0][0], "config": c["oracle"], "detail": str(bad[0][1])[:200], "queries": sqls}); continue
        if any(st != "ok" for st, _ in res):
            continue                              # an ordinary error in a variant (e.g. the predicate's cast): no verdict
        if "parts" in c:
            union = sorted(sum((v for _, v in res[1:]), []))
            if union != res[0][1]:
                out.append({"kind": "tlp_diff", "config": c["oracle"], "queries": sqls,
                            "detail": "%s p=%s: whole %d rows, partitions %d rows; e.g. %s" % (c["oracle"], c["p"][:120], len(res[0][1]), len(union),
                                       (sorted(set(res[0][1]) ^ set(union)) or [""])[:2])})
        else:
            a = res[0][1][0] if res[0][1] else "?"
            b = res[1][1][0] if res[1][1] else "?"
            na = a.strip("()',") or "0"; nb = b.strip("()',")
            nb = "0" if nb in ("None", "") else nb
            if na != nb:
                out.append({"kind": "norec_diff", "config": "norec", "queries": sqls, "detail": "norec p=%s: count %s vs sum(case) %s" % (c["p"][:120], na, nb)})
    return out

def ex(sql, fetch=False):
    """Run one statement; map a dropped connection to Crash (and reconnect for the next statement)."""
    try:
        with conn[0].cursor() as cur:
            if fetch:
                return fetch_capped(cur, sql)[0]
            cur.execute(sql)
    except (psycopg.OperationalError, psycopg.InterfaceError) as e:
        if conn[0].closed or conn[0].broken:
            try: conn[0].close()
            except Exception: pass
            conn[0] = connect()
            raise Crash(" ".join(str(e).split())[:200])
        raise

def classify(e):
    if isinstance(e, Crash): return "fatal"
    st = getattr(e, "sqlstate", None) or ""
    if st.startswith("XX"): return "internal"
    return "err"

def errtext(e):
    st = getattr(e, "sqlstate", None)
    return (type(e).__name__ + (f"[{st}]" if st else "") + ": " + " ".join(str(e).split())[:200])

def plan_info(sql):
    try:
        rows = ex("EXPLAIN (FORMAT JSON, COSTS OFF, VERBOSE) " + sql, fetch=True)
        j = json.loads(rows[0][0])
        p = j[0]["Plan"]
    except Crash:
        raise
    except Exception:
        return None
    def label(n):
        s = n.get("Node Type", "?")
        for k in ("Join Type", "Strategy", "Operation", "Command", "Partial Mode", "Parent Relationship"):
            if k in n and k != "Parent Relationship": s += ":" + str(n[k])
        return s
    def tree(n):
        ch = n.get("Plans") or []
        return label(n) + ("[" + ",".join(tree(c) for c in ch) + "]" if ch else "")
    def full(n):
        info = {k: v for k, v in n.items() if k not in ("Plans", "Schema")}
        return label(n) + re.sub(r"\d+", "N", json.dumps(info, sort_keys=True)) + "[" + "|".join(full(c) for c in (n.get("Plans") or [])) + "]"
    return tree(p), full(p), json.dumps(j).lower()

def marker_count(raw, markers):
    ident = r'\\?"?[a-z_][\w.]*\\?"?'
    return sum(len(re.findall(r'(?<![\w.])\\?"?' + re.escape(m.lower()) + r'\\?"?\s*\((?:\s*' + ident + r'\s*[,)]|(?:[^()]*,\s*)?'
                              + ident + r'(?:\s+as\s+[a-z_]\w*)?\s*\))', raw)) for m in markers)

def strip_comments(sql):
    return re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S)

def run_config(case, pre, tag, want_plans):
    """Fresh schema, setup, queries. Returns (results, plans) or None when the setup fails (invalid case)."""
    # ONE schema name per case for every configuration (they run one after another, each drops it at the end): EXPLAIN VERBOSE
    # prints the schema of every scan, so a per-configuration name would make every plan "change" with the switch
    schema = f"sldf_{case['seed']}"
    try:
        ex(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        ex(f"CREATE SCHEMA {schema}")
        for s in ["RESET ALL"] + BASE + [f"SET search_path = {schema}"]:
            ex(s)
        for s in case["setup"]:
            ex(s)
        for s in pre:
            ex(s)
    except Crash as e:
        return {"setup_crash": str(e)}
    except Exception as e:
        return {"setup_error": errtext(e)[:220]}
    res, plans, ofind = [], [], {}
    for q in case["queries"]:
        try:
            rows = sorted(repr(r) for r in ex(q["sql"], fetch=True))
            res.append(("ok", rows))
        except Exception as e:
            res.append((classify(e), errtext(e)))
            if isinstance(e, Crash):
                for s in ["RESET ALL"] + BASE + [f"SET search_path = {schema}"] + pre:
                    try: ex(s)
                    except Exception: pass
        p = None
        if want_plans and res[-1][0] == "ok":
            try: p = plan_info(q["sql"])
            except Crash: p = None
        plans.append(p)
    if tag == "default" and ORC:
        cat, samples = catalog_info()
        k = 0
        for i, q in enumerate(case["queries"]):
            bare = strip_comments(q["sql"])
            if res[i][0] != "ok" or NONDET.search(bare) or LIMITY.search(bare) or k >= MAX_ORACLE_QUERIES:
                continue
            k += 1
            try:
                ofind[i] = oracle_findings(q["sql"], case["seed"] * 100 + i, cat, samples)
            except Crash as e:
                ofind[i] = [{"kind": "fatal", "config": "oracle", "detail": str(e)[:200]}]
    try:
        ex("RESET ALL")
        ex(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    except Exception:
        pass
    return (res, plans, ofind) if tag == "default" else (res, plans)

sw = [s for s in (d["switch"] or "").split(";") if s.strip()]
for case in d["cases"]:
    print(json.dumps({"at": case["seed"]}), flush=True)
    cfgs = {"default": ([], True), "parallel": (PARALLEL, False)}
    if sw: cfgs["switch_off"] = (sw, True)
    runs = {}
    setup_crash = None
    for name, (pre, plans) in cfgs.items():
        r = run_config(case, pre, name, plans)
        if isinstance(r, dict) and "setup_crash" in r:
            setup_crash = (name, r["setup_crash"]); break
        if isinstance(r, dict):
            runs = {"_setup_error": r["setup_error"]}; break
        runs[name] = r
    if setup_crash:
        # a crash while building the case's tables: report it on a pseudo-query so it is not lost
        print(json.dumps({"case": case["seed"], "valid_setup": True, "queries": [{"i": 0, "status": "fatal", "msg": setup_crash[1], "reach": None,
              "sig": None, "comparable": False, "findings": [{"kind": "fatal", "config": setup_crash[0], "detail": "during setup: " + setup_crash[1]}]}]}), flush=True)
        continue
    if "_setup_error" in runs:
        print(json.dumps({"case": case["seed"], "valid_setup": False, "setup_error": runs["_setup_error"]}), flush=True); continue
    base, bplans, ofind = runs["default"]
    runs["default"] = (base, bplans)
    out = {"case": case["seed"], "valid_setup": True, "queries": []}
    for i, q in enumerate(case["queries"]):
        st, val = base[i]
        info = {"i": i, "status": st, "msg": val if st != "ok" else "", "reach": None, "sig": None}
        if st == "ok":
            a = bplans[i]
            info["sig"] = hashlib.md5(a[0].encode()).hexdigest()[:10] if a else None
            if sw:
                b = runs["switch_off"][1][i]
                info["reach"] = bool(a and b and a[1] != b[1])
                info["reach_tree"] = bool(a and b and a[0] != b[0])
                if d.get("markers"):
                    info["rule_reach"] = bool(a and b and marker_count(a[2], d["markers"]) < marker_count(b[2], d["markers"]))
        findings = []
        for name, (res, _) in runs.items():
            s2, v2 = res[i]
            if s2 in ("internal", "fatal"):
                findings.append({"kind": s2, "config": name, "detail": str(v2)[:200]})
            if q.get("expect_empty") and s2 == "ok" and v2:
                findings.append({"kind": "self_check", "config": name, "detail": "%d rows, expected none: %s" % (len(v2), v2[:2])})
            if q.get("expect_empty") and s2 == "err" and "TooLarge" in str(v2):     # > MAX_ROWS rows where none were expected
                findings.append({"kind": "self_check", "config": name, "detail": "more than %d rows, expected none" % MAX_ROWS})
        bare = strip_comments(q["sql"])
        comparable = not NONDET.search(bare) and not LIMITY.search(bare)
        info["comparable"] = bool(comparable and st == "ok")
        if comparable and st == "ok":
            for name, (res, _) in runs.items():
                if name == "default": continue
                s2, v2 = res[i]
                if s2 == "ok" and v2 != val:
                    findings.append({"kind": "config_diff", "config": name, "detail": "default %d rows %s | %s %d rows %s" % (len(val), val[:2], name, len(v2), v2[:2])})
                elif s2 != "ok" and s2 not in ("internal", "fatal"):
                    findings.append({"kind": "error_diff", "config": name, "detail": "default ok | %s %s" % (name, str(v2)[:100])})
        if st == "err" and comparable and sw and "switch_off" in runs:
            s2, v2 = runs["switch_off"][0][i]
            if s2 == "ok":
                findings.append({"kind": "error_diff", "config": "switch_off", "detail": "default %s | switch_off ok %d rows" % (str(val)[:100], len(v2))})
        findings += ofind.get(i, [])
        info["findings"] = findings
        out["queries"].append(info)
    print(json.dumps(out), flush=True)
print(json.dumps({"oracle_stats": STATS}), flush=True)
print(json.dumps({"done": True}), flush=True)
'''


def switch(target: dict) -> str:
    """{"setting": "enable_hashjoin"} or {"settings": ["enable_hashjoin", "enable_mergejoin"]} -> SET ... = off;"""
    names = list(target.get("settings") or []) + ([target["setting"]] if target.get("setting") else [])
    if target.get("optimizer", "").startswith("enable_"):
        names.append(target["optimizer"])
    off = target.get("off_value", "off")
    return ";".join(f"SET {n} = {off}" for n in names if n.replace("_", "").isalnum())


def prefix(config: str, sw: str) -> str:
    if config == "switch_off" and sw:
        return ";\n".join(sw.split(";")) + ";\n"
    if config == "parallel":
        return ";\n".join(PARALLEL) + ";\n"
    return ""


_VOCAB: set | None = None


def vocab() -> set:
    global _VOCAB
    if _VOCAB is None:
        code = ("import psycopg,sys;c=psycopg.connect(sys.argv[1]);"
                "print(' '.join([r[0] for r in c.execute('select word from pg_get_keywords()')] + "
                "[r[0] for r in c.execute('select distinct proname from pg_proc')]))")
        out = subprocess.run([PY, "-I", "-c", code, DSN], capture_output=True, text=True, timeout=120).stdout
        _VOCAB = {w.lower() for w in out.split()}
    return _VOCAB


def child_input(payload: dict) -> dict:
    src = "" if os.environ.get("SLDF_ORACLES", "1") == "0" else (Path(__file__).resolve().parent.parent / "oracles.py").read_text()
    return {**payload, "dsn": DSN, "parallel": PARALLEL, "oracles_src": src}


ENGINE = Engine(name="postgres", python=PY, exec_child=EXEC_CHILD, switch=switch, prefix=prefix, vocab=vocab,
                notes={"child_input": child_input})


METHOD = """You are the creative part of a differential fuzzer for the released PostgreSQL 19.0 (an assertion-enabled build). Write ONE
generator program (Python) aimed at the planner code in the target card below. The engine runs every generated query in up to
3 configurations (default; forced parallel plans; the target's planner setting(s) switched OFF, when the card names one) and
reports backend crashes and assertion failures (TRAP), internal errors (SQLSTATE XX000 such as "unrecognized node type",
"variable not found in subplan target list", "could not find pathkey item"), results that differ between configurations, and
errors that only one configuration raises. In addition, up to 3 deterministic queries per case are checked by two semantic
oracles that need no switch: TLP (the query's rows must equal the union of its partitions by a predicate p, NOT p and p IS NULL,
both p = your own WHERE clause and p = a random predicate pushed into your query) and NoREC (count(*) ... WHERE w must equal
sum(CASE WHEN w THEN 1 ELSE 0 END) over the same FROM). So the WHERE clauses you write are themselves test inputs: put the
predicates the target transformation works on (strict / non-strict expressions over outer-join-nullable columns, IS [NOT]
NULL, IS DISTINCT FROM, COALESCE, CASE, NOT, IN / NOT IN / EXISTS subqueries, comparisons with type-limit constants) in WHERE,
and keep the first 3 queries of each case deterministic and without LIMIT. Your goal is a NEW bug in the target code.

Method:
1. READ the target's source file with your Read tool (the full path is in the card). PostgreSQL 19 added the functions the card
   lists as new: start there. List the conditions under which the transformation fires (every early return) and what it
   assumes about its input (not-null-ness, uniqueness, strictness of operators, collations, volatility, outer-join nullability).
2. Form a concrete HYPOTHESIS: an assumption that some input breaks, e.g. a Var that is nullable through an outer join but
   treated as non-null, a non-strict or volatile expression, a grouping key with a non-default collation or a type whose
   equality is not image equality (numeric 1.0 = 1.00, float -0 = 0, jsonb, citext-like lower() keys), LATERAL
   references, PlaceHolderVars from a subquery pulled up under an outer join, a self join on a nullable or partial unique key,
   GROUPING SETS / DISTINCT ON / window functions above the transformed join, NULLS NOT DISTINCT unique indexes.
3. Generate queries that SATISFY the preconditions (otherwise the code never runs) and push exactly at the hypothesis.
   With a switch, reach is measured: the EXPLAIN plan must change when the setting is off (reach rate >= 30% or the generator
   is rejected). Without a switch, make the planner decision visible yourself where you can: add a query with
   {{"sql": ..., "expect_empty": True}} that compares the query with an equivalent form the transformation cannot apply to,
   e.g. (Q EXCEPT ALL Q_equivalent) UNION ALL (Q_equivalent EXCEPT ALL Q): any row returned is reported as a wrong result.
   Q_equivalent must be equivalent under SQL's three-valued logic. In particular x NOT IN (SELECT c ...) is NOT the same as
   NOT EXISTS (SELECT ... WHERE c = x) when x or c can be NULL (NOT IN then yields NULL, NOT EXISTS yields true): only pair
   them when both x and c are NOT NULL, or rewrite NOT IN as NOT EXISTS plus explicit NULL handling. A self-check that is
   not a true equivalence produces false reports that cost a person's time.

Generator rules (the judge enforces these):
* PostgreSQL SQL only (no DuckDB syntax): generate_series() for series, CREATE TABLE ... (a int, ...), CREATE [UNIQUE] INDEX,
  PRIMARY KEY / UNIQUE / NOT NULL constraints (the planner uses them: unique keys drive join removal and self-join
  elimination, NOT NULL drives nullability inference), CREATE STATISTICS, ANALYZE <table> (name the table: a bare ANALYZE scans the whole database). Each case runs in its own empty schema.
* Constants: take them from the rows you inserted and from EDGES, a dict available in your program: EDGES["INTEGER"],
  EDGES["NUMERIC"], EDGES["DOUBLE PRECISION"], EDGES["TIMESTAMPTZ"], EDGES["TEXT"], ... -> tuple of SQL literals at the limits
  of that type. Available keys: {edge_keys}.
* Plans depend on table sizes: for join/aggregate strategies, make some tables large enough (INSERT ... SELECT FROM
  generate_series(1, 5000)) and run ANALYZE after loading, otherwise the planner picks trivial plans.
* Results must be deterministic: no LIMIT/OFFSET/FETCH or DISTINCT ON without a full ORDER BY, no random()/now()/ctid/
  array_agg/string_agg/json_agg without ORDER BY inside, no row_number()/lag()/lead()/first_value() over non-unique orderings
  (the judge skips such queries from the result comparison, so they are wasted), no volatile functions in compared queries.
* Include NULLs, empty tables, duplicates and type-limit rows.
* This build has NO ICU: no ICU collations, so no nondeterministic collations (CREATE COLLATION ... provider = icu fails).
  Collations available: "C", "POSIX" and the builtin provider ("ucs_basic", "pg_c_utf8", "pg_unicode_fast").
  The database default is C.UTF-8, under which lower()/upper()/ILIKE and ordering differ from COLLATE "C" for non-ASCII text
  (lower('ǅ') = 'ǆ' by default but 'ǅ' under "C"). A self-check that compares two formulations must apply the SAME collation
  at the same point in both (e.g. not COLLATE "C" before a filter on one side and after it on the other).
* Build SQL strings with f-strings or concatenation, NEVER with % formatting: SQL uses % itself (modulo, LIKE), and an escaped
  "%%" that is not then formatted reaches the server as an invalid operator. Every setup statement must succeed: one failing
  statement invalidates the whole case (the feedback shows the first error).
* Hard limits (a case over a limit is REJECTED with a message, never trimmed): at most 200 setup statements (put several
  ADD COLUMN in one ALTER TABLE), at most 40 queries per case, each query at most 20000 characters, each result at most 20000
  rows (bigger results are not compared: aggregate or filter), and a 20 s statement timeout.
* Contract: a plain Python file; only `import random` (also itertools, string, math, textwrap, functools, collections); no other
  imports, no open/exec/eval/getattr/type, no dunder access, NO class definitions. It must define
    META = {{"name": "{name}", "author_model": "{model}", "target": {target},
            "hypothesis": "<one paragraph: what in the code you expect to break and why>",
            "preconditions": "<the conditions in the code your queries satisfy>",
            "description": "<one line>"}}
    def generate(rng):          # rng = random.Random(seed); pure and deterministic per seed; < 5 s per case
        return {{"setup": ["CREATE TABLE t ...", "INSERT ...", "ANALYZE t"], "queries": ["SELECT ...", ...]}}   # 2-6 queries per case
* Issues that are ALREADY KNOWN (do not aim at these exact shapes):
{known}

Output: ONLY the complete Python file in a single ```python fenced block. No explanation outside the block."""

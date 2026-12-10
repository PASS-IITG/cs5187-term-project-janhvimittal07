"""Shared executor for engines that speak the MySQL protocol (TiDB, MySQL): the counterpart of postgres.EXEC_CHILD.

Same output contract as gen_runner.EXEC_CHILD / postgres.EXEC_CHILD, same structure as the PostgreSQL executor:
  * isolation  one server; every case gets ONE database name (sldf_<seed>) for all its configurations, which run one after
               another and drop it at the end (plans print the database name, so a per-configuration name would make
               every plan "change" with the switch)
  * plans      read while the configuration is active: TiDB EXPLAIN FORMAT='brief', MySQL EXPLAIN FORMAT=TREE
  * switches   MySQL: SET SESSION optimizer_switch (per session). TiDB: mysql.opt_rule_blacklist, which is GLOBAL to the
               server, so a configuration that blacklists rules holds a per-server lock file for its whole run and
               restores the empty blacklist at the end (other processes using the same server wait, never see it)
  * findings   a dropped connection (2006/2013) is a crash ("fatal"); TiDB reports recovered Go panics as error 1105 with
               "runtime error" / "panic" text ("internal"); a MySQL debug build aborts on an assertion (a crash)
  * oracles    TLP / NoREC from oracles.py on the default configuration, dialect "mysql" or "tidb" (CTE wrapper)
Rows are fetched as text (pymysql without type conversion) and only float / decimal columns are normalised, as in the
PostgreSQL executor.
"""
from __future__ import annotations

EXEC_CHILD = r'''
import json, re, sys, os, time, hashlib, decimal, contextlib
import pymysql
d = json.load(sys.stdin)
ENG = d["engine"]                       # "tidb" | "mysql"
CONN = d["conn"]                        # host, port, user, password
DIALECT = "tidb" if ENG == "tidb" else "mysql"
BLACKLIST = "-- tidb rule_blacklist: "
# Every configuration starts from these. The session is shared by all configurations and cases, so anything a configuration
# sets (optimizer_switch, tidb_executor_concurrency) must be reset here: before 2026-12-09 MySQL's loosescan=off leaked into the
# next case's default run, so both plans were identical and MySQL reach read ~2% instead of ~87% (mysql2/mysql3 feedback wrong).
BASE = {"tidb": ["SET SESSION max_execution_time = 20000", "SET SESSION tidb_mem_quota_query = 1073741824", "SET SESSION time_zone = '+00:00'",
                 "SET SESSION tidb_executor_concurrency = DEFAULT"],
        "mysql": ["SET SESSION max_execution_time = 20000", "SET SESSION sql_mode = DEFAULT", "SET SESSION time_zone = '+00:00'",
                  "SET SESSION optimizer_switch = 'default'"]}[ENG]
NONDET = re.compile(r"\b(rand|uuid|uuid_short|now|sysdate|curdate|curtime|current_(timestamp|time|date|user)|utc_\w+|unix_timestamp|"
                    r"connection_id|last_insert_id|row_count|found_rows|database|user|version|sleep|benchmark|get_lock|tidb_\w+|"
                    r"any_value|group_concat|json_arrayagg|json_objectagg|approx_\w+|row_number|ntile|first_value|last_value|"
                    r"nth_value|lag|lead)\b", re.I)
LIMITY = re.compile(r"\b(limit|offset)\b", re.I)
MAX_ROWS = d.get("max_rows", 20000)
FLOAT_T = {4, 5}                        # pymysql FIELD_TYPE FLOAT, DOUBLE
DEC_T = {0, 246}                        # DECIMAL, NEWDECIMAL
TYPE_NAMES = {1: "tinyint", 2: "smallint", 3: "int", 4: "float", 5: "double", 7: "timestamp", 8: "bigint", 9: "mediumint",
              10: "date", 11: "time", 12: "datetime", 13: "year", 15: "varchar(255)", 16: "bit", 245: "json", 246: "decimal(65,30)",
              247: "enum", 248: "set", 249: "blob", 250: "blob", 251: "blob", 252: "blob", 253: "varchar(255)", 254: "char(255)"}

class TooLarge(Exception):
    pass
class Crash(Exception):
    pass

def norm(s, t):
    if s is None: return None
    if isinstance(s, (bytes, bytearray)):
        try: s = s.decode("utf-8")
        except UnicodeDecodeError: return bytes(s).hex()
    if t in FLOAT_T:
        try:
            f = float(s)
            return "NaN" if f != f else (0.0 if abs(f) < 1e-9 else float(f"{f:.7g}"))
        except ValueError:
            return s
    if t in DEC_T:
        try:
            dv = decimal.Decimal(s)
            return str(dv.normalize()) if dv.is_finite() else s
        except decimal.InvalidOperation:
            return s
    return "0" if s == "-0" else s

def connect(db=None, wait=60.0):
    t0 = time.time()
    while True:
        try:
            return pymysql.connect(host=CONN["host"], port=int(CONN["port"]), user=CONN["user"], password=CONN.get("password", ""),
                                   database=db, autocommit=True, conv={}, connect_timeout=10, read_timeout=120,
                                   cursorclass=pymysql.cursors.SSCursor)
        except pymysql.err.OperationalError:
            if time.time() - t0 > wait: raise
            time.sleep(0.5)

conn = [connect()]
DB = [None]
# Session 'default' means the server's GLOBAL value, so a polluted global silently changes the "default" configuration.
# 2026-12-10: SQLancer's SET GLOBALs on the shared 3307 server made MySQL #122145 look like a default-settings bug.
# mysql_server.sh fresh saves the stock globals; refuse to judge if any global now differs. (performance_schema
# .variables_info cannot be used: it marks a variable DYNAMIC after a mere SET SESSION.)
if ENG == "mysql":
    _snap = os.path.join(os.environ.get("SLDF_MY_HOME", os.path.expanduser("~/fuzzwork/engines/mysql-26.10")), "run",
                         f"globals-fresh-{os.environ.get('SLDF_MY_BUILD', 'release')}.json")
    if os.path.exists(_snap):
        _stock = json.load(open(_snap))
        _c = conn[0].cursor(); _c.execute("SHOW GLOBAL VARIABLES")
        _volatile = {"gtid_executed", "gtid_purged", "innodb_buffer_pool_size", "timestamp", "pseudo_thread_id"}
        _dirty = [k for k, v in _c.fetchall() if k in _stock and _stock[k] != v and k not in _volatile]
        if _dirty:
            sys.exit("MySQL server globals differ from the fresh-start snapshot (run mysql_server.sh fresh): " + ", ".join(_dirty[:20]))

def is_drop(e):
    code = e.args[0] if getattr(e, "args", None) and isinstance(e.args[0], int) else None
    return code in (2006, 2013) or "lost connection" in str(e).lower() or "gone away" in str(e).lower()

def reconnect():
    try: conn[0].close()
    except Exception: pass
    conn[0] = connect(DB[0])

def fetch_capped(sql):
    """(rows, type codes); at most MAX_ROWS rows held (SSCursor streams); more -> TooLarge."""
    cur = conn[0].cursor()
    try:
        cur.execute(sql)
        if cur.description is None:
            return [], []
        types = [c[1] for c in cur.description]
        out = []
        for r in cur:
            out.append(tuple(norm(v, types[j]) for j, v in enumerate(r)))
            if len(out) > MAX_ROWS:
                raise TooLarge(f"result has more than {MAX_ROWS} rows; keep results small (add a selective WHERE or aggregate)")
        return out, types
    finally:
        try: cur.close()
        except Exception: pass

def ex(sql, fetch=False):
    try:
        if fetch:
            return fetch_capped(sql)[0]
        cur = conn[0].cursor()
        try:
            cur.execute(sql)
            if cur.description is not None:
                for _ in cur: pass
        finally:
            cur.close()
    except (pymysql.err.OperationalError, pymysql.err.InterfaceError) as e:
        if is_drop(e):
            reconnect()
            raise Crash(" ".join(str(e).split())[:200])
        raise

def classify(e):
    if isinstance(e, Crash): return "fatal"
    m = str(e).lower()
    if ENG == "tidb" and ("runtime error" in m or "panic" in m or "nil pointer" in m or "index out of range" in m or "internal error" in m):
        return "internal"
    if ENG == "mysql" and ("internal error" in m or "assertion" in m or (getattr(e, "args", None) and e.args[0] == 1815)):
        return "internal"
    return "err"

def errtext(e):
    code = e.args[0] if getattr(e, "args", None) and isinstance(e.args[0], int) else ""
    msg = e.args[1] if getattr(e, "args", None) and len(e.args) > 1 else str(e)
    return (type(e).__name__ + (f"[{code}]" if code != "" else "") + ": " + " ".join(str(msg).split())[:200])

# --- TiDB's global blacklist: held for a whole configuration run under a per-server lock file
LOCKFILE = d.get("lockfile")
_lock = [None]
def blacklist_set(rules):
    ex("DELETE FROM mysql.opt_rule_blacklist")
    for r in sorted(rules):
        ex("INSERT INTO mysql.opt_rule_blacklist VALUES ('%s')" % r.replace("'", ""))
    ex("ADMIN RELOAD opt_rule_blacklist")
def lock():
    if LOCKFILE and _lock[0] is None:
        import fcntl
        _lock[0] = open(LOCKFILE, "a"); fcntl.flock(_lock[0], fcntl.LOCK_EX)
def unlock():
    if _lock[0] is not None:
        import fcntl
        fcntl.flock(_lock[0], fcntl.LOCK_UN); _lock[0].close(); _lock[0] = None

def split_pre(pre):
    rules = [r.strip() for s in pre if s.startswith(BLACKLIST) for r in s[len(BLACKLIST):].strip().rstrip(";").split(",") if r.strip()]
    return rules, [s for s in pre if not s.startswith(BLACKLIST)]

def plan_info(sql):
    try:
        if ENG == "tidb":
            rows = ex("EXPLAIN FORMAT='brief' " + sql, fetch=True)
            lines = [(r[0], r[4] if len(r) > 4 else "") for r in rows]
        else:
            rows = ex("EXPLAIN FORMAT=TREE " + sql, fetch=True)
            lines = [(ln, "") for ln in (rows[0][0] if rows else "").splitlines() if ln.strip()]
    except Crash:
        raise
    except Exception:
        return None
    ops, full = [], []
    for name, info in lines:
        depth = len(name) - len(name.lstrip("─│└├ -> ").lstrip())
        body = re.sub(r"\s*\(cost=[^)]*\)|\s*\(actual[^)]*\)", "", name.strip("─│└├ ").strip().removeprefix("-> "))
        op = re.split(r"[:(]| on | using ", body)[0].strip() if ENG == "mysql" else body
        ops.append(f"{depth}:{op}")
        full.append(f"{depth}:{re.sub(r'[0-9]+', 'N', body + '{' + str(info) + '}')}")
    raw = " ".join(n + " " + str(i) for n, i in lines).lower()
    return "|".join(ops), "|".join(full), raw

def marker_count(raw, markers):
    ident = r'`?[a-z_][\w.]*`?'
    return sum(len(re.findall(r'(?<![\w.])' + re.escape(m.lower()) + r'\s*\((?:\s*' + ident + r'\s*[,)]|(?:[^()]*,\s*)?' + ident + r'\s*\))', raw)) for m in markers)

def strip_comments(sql):
    return re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S)

ORC = {}
if d.get("oracles_src"):
    exec(compile(d["oracles_src"], "oracles.py", "exec"), ORC)
import random as _random
MAX_ORACLE_QUERIES = d.get("max_oracle_queries", 3)
STATS = {}

def run_typed(sql):
    try:
        rows, types = fetch_capped(sql)
    except (pymysql.err.OperationalError, pymysql.err.InterfaceError) as e:
        if is_drop(e):
            reconnect(); raise Crash(" ".join(str(e).split())[:200])
        raise
    return rows, [TYPE_NAMES.get(t) for t in types]

def rows_of(sql):
    try:
        return "ok", sorted(repr(r) for r in ex(sql, fetch=True))
    except Exception as e:
        return classify(e), errtext(e)

def catalog_info():
    cat, samples = {}, {}
    try:
        for t, c, ty in ex("SELECT table_name, column_name, column_type FROM information_schema.columns WHERE table_schema = database() "
                           "ORDER BY table_name, ordinal_position", fetch=True)[:60]:
            if any(k in ty.lower() for k in ("json", "blob", "binary", "bit", "geometry", "vector")): continue
            cat.setdefault(t.lower(), []).append((c, ty))
            samples[(t.lower(), c)] = [v[0] for v in ex(f"SELECT DISTINCT `{c}` FROM `{t}` LIMIT 6", fetch=True)]
    except Crash: raise
    except Exception:
        pass
    return cat, samples

def oracle_findings(q, seed, cat, samples):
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
        checks += ORC["tlp_wrap"](q, types, base_rows, rng, DIALECT)
    except Exception:
        pass
    rt = ORC["roundtrip"](q, DIALECT) if "roundtrip" in ORC else None
    same = rt is not None and (rt.strip() == q.strip().rstrip(";").strip() or rows_of(rt) == rows_of(q))
    if same:
        try:
            checks += ORC["tlp_where"](q, cat, samples, rng, DIALECT)
            checks += ORC["norec"](q, DIALECT)
        except Exception:
            pass
    else:
        STATS["render_mismatch_skipped"] = STATS.get("render_mismatch_skipped", 0) + 1
    for c in checks:
        sqls = [c["whole"]] + c["parts"] if "parts" in c else [c["opt"], c["ref"]]
        res = [rows_of(x) for x in sqls]
        k = c["oracle"] + (":ok" if all(st == "ok" for st, _ in res) else ":variant_error")
        STATS[k] = STATS.get(k, 0) + 1
        bad = [(st, v) for st, v in res if st in ("internal", "fatal")]
        if bad:
            out.append({"kind": bad[0][0], "config": c["oracle"], "detail": str(bad[0][1])[:200], "queries": sqls}); continue
        if any(st != "ok" for st, _ in res):
            continue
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

def run_config(case, pre, tag, want_plans):
    db = f"sldf_{case['seed']}"
    rules, sets = split_pre(pre)
    if rules: lock()
    try:
        try:
            DB[0] = None
            ex(f"DROP DATABASE IF EXISTS {db}"); ex(f"CREATE DATABASE {db}"); ex(f"USE {db}")
            DB[0] = db
            for s in BASE: ex(s)
            if rules: blacklist_set(rules)
            for s in case["setup"]: ex(s)
            for s in sets: ex(s)
        except Crash as e:
            return {"setup_crash": str(e)}
        except Exception as e:
            return {"setup_error": errtext(e)[:220]}
        res, plans, ofind = [], [], {}
        for q in case["queries"]:
            try:
                res.append(("ok", sorted(repr(r) for r in ex(q["sql"], fetch=True))))
            except Exception as e:
                res.append((classify(e), errtext(e)))
                if isinstance(e, Crash):
                    for s in BASE + sets:
                        try: ex(s)
                        except Exception: pass
                    if rules:
                        try: blacklist_set(rules)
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
        return (res, plans, ofind) if tag == "default" else (res, plans)
    finally:
        if rules:
            try: blacklist_set([])
            except Exception: pass
            unlock()
        try:
            DB[0] = None
            ex(f"DROP DATABASE IF EXISTS {db}")
        except Exception:
            pass

sw = [s for s in (d["switch"] or "").split(";") if s.strip()]
EXTRA = d.get("extra_configs", {})        # name -> statements (compared with the default, no plans)
for case in d["cases"]:
    print(json.dumps({"at": case["seed"]}), flush=True)
    cfgs = {"default": ([], True)}
    for name, pre in EXTRA.items():
        cfgs[name] = (pre, False)
    if sw: cfgs["switch_off"] = (sw, True)
    runs, setup_crash = {}, None
    for name, (pre, plans) in cfgs.items():
        r = run_config(case, pre, name, plans)
        if isinstance(r, dict) and "setup_crash" in r:
            setup_crash = (name, r["setup_crash"]); break
        if isinstance(r, dict):
            runs = {"_setup_error": r["setup_error"]}; break
        runs[name] = r
    if setup_crash:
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
            if q.get("expect_empty") and s2 == "err" and "TooLarge" in str(v2):
                findings.append({"kind": "self_check", "config": name, "detail": "more than %d rows, expected none" % MAX_ROWS})
        bare = strip_comments(q["sql"])
        comparable = not NONDET.search(bare) and not (LIMITY.search(bare) and "order by" not in bare.lower())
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

"""Triage of PostgreSQL hits (counterpart of harness/gen_triage.py, which is DuckDB-specific).

For each unique hit of a generator run (hits.jsonl):
  1. reproduce 3x from its script on a fresh schema: the same outcome every time, or it is "flaky" and dropped
  2. for a wrong result, re-run the script with and without the configuration's settings and keep it only if the two
     results really differ as multisets (the judge's comparison, repeated outside the batch)
  3. a crash: collect the server log lines (TRAP: ... / terminated by signal) written while it ran
  4. signature: crash/internal -> normalised message; wrong result -> config + query skeleton. Repeated signatures are dups.
No upstream search here: PostgreSQL bugs are reported on pgsql-bugs; the person filing searches the archive and the git log.

    python harness/engines/pg_triage.py HITS.jsonl OUT_DIR
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from engines import postgres  # noqa: E402
import oracle_benign  # noqa: E402

TEXT_ROWS = r'''
FLOAT_OIDS = {700, 701}
NUMERIC_OIDS = {1700}
MAX_ROWS = 20000
def norm(s, oid):
    # PostgreSQL's own text output; only float / numeric parsed, to normalise summation-order noise for every plan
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
def text_loaders(c):
    from psycopg.types.string import TextLoader
    for (o,) in c.execute("SELECT oid FROM pg_type").fetchall():
        c.adapters.register_loader(o, TextLoader)
def fetch_rows(c, sql):
    # single-row mode, at most MAX_ROWS rows held (the server query is cancelled past that), as in the executor
    out, oids = [], None
    with c.cursor() as cur:
        for r in cur.stream(sql):
            if oids is None:
                oids = [x.type_code for x in cur.description]
            out.append(tuple(norm(v, oids[j]) for j, v in enumerate(r)))
            if len(out) > MAX_ROWS:
                raise ValueError(f"TooLarge: result has more than {MAX_ROWS} rows")
    return out
'''

REPRO_CHILD = r'''
import json, sys, decimal, psycopg
d = json.load(sys.stdin)
@@TEXT_ROWS@@
def run(stmts, tag):
    out = []
    try:
        c = psycopg.connect(d["dsn"], autocommit=True)
        text_loaders(c)
    except Exception as e:
        return [("connect", str(e)[:200])]
    import os
    sch = f"sldf_triage_{tag}_{os.getpid()}"        # per process: parallel triage runs must not drop each other's tables
    try:
        c.execute(f"DROP SCHEMA IF EXISTS {sch} CASCADE"); c.execute(f"CREATE SCHEMA {sch}")
        c.execute(f"SET search_path = {sch}"); c.execute("SET statement_timeout='20s'"); c.execute("SET TimeZone='UTC'")
        c.execute("SET extra_float_digits=0"); c.execute("SET max_parallel_workers_per_gather=0")
        last = None
        for s in stmts:
            try:
                last = ("ok", sorted(repr(r) for r in fetch_rows(c, s)))
            except psycopg.OperationalError as e:
                return [("crash", " ".join(str(e).split())[:200])]
            except Exception as e:
                last = ("internal" if (getattr(e, "sqlstate", "") or "").startswith("XX") else "err", f"[{getattr(e, 'sqlstate', '')}] " + " ".join(str(e).split())[:200])
        out.append(last)
        c.execute(f"DROP SCHEMA IF EXISTS {sch} CASCADE")
    finally:
        try: c.close()
        except Exception: pass
    return out
print(json.dumps({"with": run(d["with"], "w"), "without": run(d["without"], "o")}))
'''


ORACLE_CHILD = r'''
import json, sys, decimal, psycopg
d = json.load(sys.stdin)
@@TEXT_ROWS@@
c = psycopg.connect(d["dsn"], autocommit=True)
text_loaders(c)
import os
SCH = f"sldf_triage_or_{os.getpid()}"                # per process, as in REPRO_CHILD
c.execute(f"DROP SCHEMA IF EXISTS {SCH} CASCADE"); c.execute(f"CREATE SCHEMA {SCH}"); c.execute(f"SET search_path = {SCH}")
c.execute("SET statement_timeout='20s'"); c.execute("SET TimeZone='UTC'"); c.execute("SET extra_float_digits=0"); c.execute("SET max_parallel_workers_per_gather=0")
out = {"setup_error": None, "res": []}
try:
    for s in d["setup"]:
        c.execute(s)
    for s in d["variants"]:
        try:
            out["res"].append(["ok", sorted(repr(r) for r in fetch_rows(c, s))])
        except psycopg.OperationalError as e:
            out["res"].append(["crash", str(e)[:200]]); break
        except Exception as e:
            out["res"].append(["err", str(e)[:200]])
except Exception as e:
    out["setup_error"] = str(e)[:200]
try:
    c.execute(f"DROP SCHEMA IF EXISTS {SCH} CASCADE")
except Exception:
    pass
print(json.dumps(out))
'''


def oracle_verdict(kind: str, res: list) -> str | None:
    """'diff' if the TLP / NoREC relation is violated, 'agree' if it holds, None if a variant failed."""
    if any(st != "ok" for st, _ in res):
        return None
    if kind == "tlp_diff":
        return "agree" if sorted(sum((v for _, v in res[1:]), [])) == res[0][1] else "diff"
    a = (res[0][1][0] if res[0][1] else "").strip("()',") or "0"
    b = (res[1][1][0] if res[1][1] else "").strip("()',")
    return "agree" if a == ("0" if b in ("None", "") else b) else "diff"


def repro_oracle(hit: dict) -> dict:
    stmts = split_sql(hit["script"])
    k = 4 if hit["kind"] == "tlp_diff" else 2
    src = ORACLE_CHILD.replace("@@TEXT_ROWS@@", TEXT_ROWS)
    p = subprocess.run([postgres.PY, "-I", "-c", src], input=json.dumps({"dsn": postgres.DSN, "setup": stmts[:-k], "variants": stmts[-k:]}),
                       capture_output=True, text=True, timeout=300)
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return {"verdict": None, "error": p.stderr[-200:]}
    return {"verdict": oracle_verdict(hit["kind"], r["res"]) if not r["setup_error"] else None, "res": r["res"], "setup_error": r["setup_error"]}


def split_sql(script: str) -> list[str]:
    """The judge writes scripts as statements joined by ';\\n' (generated SQL never contains that sequence inside literals)."""
    return [s.strip() for s in script.split(";\n") if s.strip() and not s.strip().startswith("--")]


def log_size() -> int:
    p = postgres.PG_HOME / "server.log"
    return p.stat().st_size if p.exists() else 0


def log_since(off: int) -> list[str]:
    p = postgres.PG_HOME / "server.log"
    if not p.exists():
        return []
    with open(p, errors="replace") as fh:
        fh.seek(off)
        return [l.rstrip() for l in fh if re.search(r"TRAP:|terminated by signal|PANIC|server process .* was terminated", l)][:6]


def repro(hit: dict) -> dict:
    stmts = split_sql(hit["script"])
    pre = 0                                    # the configuration's prefix: its leading SET statements (see postgres.prefix)
    if hit["config"] == "parallel":
        pre = len(postgres.PARALLEL)
    elif hit["config"] == "switch_off":
        while pre < len(stmts) and re.match(r"SET\s+\w+\s*=\s*\w+$", stmts[pre], re.I):
            pre += 1
    without = stmts[pre:]
    off = log_size()
    p = subprocess.run([postgres.PY, "-I", "-c", REPRO_CHILD.replace("@@TEXT_ROWS@@", TEXT_ROWS)], input=json.dumps({"dsn": postgres.DSN, "with": stmts, "without": without}),
                       capture_output=True, text=True, timeout=300)
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        r = {"with": [("harness", p.stderr[-200:])], "without": []}
    r["log"] = log_since(off)
    return r


def signature(hit: dict, r: dict) -> str:
    w = (r["with"] or [("?", "")])[-1]
    if hit["kind"] in ("fatal", "internal") or w[0] in ("crash", "internal"):
        msg = " ".join(r["log"][:1]) or str(w[1])
        return "crash/internal: " + re.sub(r"\d+", "N", re.sub(r"\(\w+\.c:\d+\)|PID \d+", "", msg))[:160]
    q = hit["script"].strip().rstrip(";").split(";\n")[-1]
    import gen_runner
    return f"{hit['kind']}@{hit['config']}: " + gen_runner.skeleton(q)[:160]


def reproduces(hit: dict, script: str) -> bool:
    """One run: does `script` still show this hit's failure?"""
    h = dict(hit, script=script)
    if h["kind"] in ("tlp_diff", "norec_diff"):
        return repro_oracle(h).get("verdict") == "diff"
    r = repro(h)
    last = (r["with"] or [("?", "")])[-1]
    if h["kind"] == "config_diff":
        return bool(r["with"]) and bool(r["without"]) and json.dumps(r["with"][-1:]) != json.dumps(r["without"][-1:])
    if h["kind"] == "self_check":
        return self_check_failed(last)
    return last[0] in ("crash", "internal") or bool(r["log"])


def not_in_vs_not_exists(sql: str) -> bool:
    """A generator mistake seen in pg4 (2026-12-03): Q with NOT (x IN (SELECT ...)) checked against Q with NOT EXISTS (...).
    Under SQL's three-valued logic those are only equal when neither side can be NULL, so a difference is not a bug."""
    s = re.sub(r"\s+", " ", sql.lower())
    not_in = re.search(r"\bnot in \( ?select\b|\bnot \(+ ?[\w.()]+(?: \w+)* in \( ?select\b|\bnot \(+[^;]*?\bin \( ?select\b", s)
    return bool(not_in) and bool(re.search(r"\bnot \(* ?exists\b", s))


def self_check_failed(last) -> bool:
    """an expect_empty query that returned rows (or too many to fetch); an error or an empty result is NOT a failure"""
    return (last[0] == "ok" and bool(last[1])) or (last[0] == "err" and "TooLarge" in str(last[1]))


def reduce_script(hit: dict, max_tries: int = 150, max_s: float = 300.0) -> str:
    """Greedy one-pass reduction: drop setup statements (last first) while the failure reproduces. No LLM. The configuration
    prefix (leading SETs) and the final statement(s) under test are kept. A short reproducer shows at once whether the
    generator or the engine is wrong."""
    import time
    stmts = split_sql(hit["script"])
    k = 4 if hit["kind"] == "tlp_diff" else 2 if hit["kind"] == "norec_diff" else 1
    pre = 0
    while pre < len(stmts) - k and re.match(r"SET\s+[\w.]+\s*(=|TO)", stmts[pre], re.I):
        pre += 1
    keep = list(range(len(stmts)))
    t0, tries = time.time(), 0
    for i in range(len(stmts) - k - 1, pre - 1, -1):
        if tries >= max_tries or time.time() - t0 > max_s:
            break
        cand = [j for j in keep if j != i]
        tries += 1
        if reproduces(hit, ";\n".join(stmts[j] for j in cand) + ";\n"):
            keep = cand
    return ";\n".join(stmts[j] for j in keep) + ";\n"


FEATURES = {"virtual": r"\bVIRTUAL\b", "stored": r"\bSTORED\b", "not_null": r"\bNOT\s+NULL\b", "check": r"\bCHECK\s*\(",
            "partitioned": r"\bPARTITION\s+BY\b", "partition_of": r"\bPARTITION\s+OF\b", "attach": r"\bATTACH\s+PARTITION\b",
            "inherits": r"\bINHERITS\b", "unique": r"\b(UNIQUE|PRIMARY\s+KEY)\b", "index": r"\bCREATE\s+(UNIQUE\s+)?INDEX\b",
            "domain": r"\bDOMAIN\b", "enum": r"\bAS\s+ENUM\b", "foreign_key": r"\bREFERENCES\b", "view": r"\bVIEW\b",
            "set": r"^\s*SET\b", "set_expression": r"\bSET\s+EXPRESSION\b", "default": r"\bDEFAULT\b"}


def schema_features(ddl: list[str]) -> tuple:
    """Coarse cause key: which schema features the REDUCED reproducer still needs (reduction removed the rest), plus
    whether a partition is itself partitioned. Equal keys from one generator are 'probably the same bug'."""
    j = "\n".join(ddl)
    f = sorted(k for k, rx in FEATURES.items() if re.search(rx, j, re.I | re.M))
    nested = any(re.search(r"\bPARTITION\s+OF\b.*\bPARTITION\s+BY\b", x, re.I | re.S) for x in ddl)
    return tuple(f) + (("nested_partitions",) if nested else ())


KIND_RANK = {"fatal": 0, "internal": 0, "tlp_diff": 1, "norec_diff": 1, "config_diff": 2, "self_check": 3, "error_diff": 4, "timeout": 6}


def triage_file(hits_path: Path, out: Path, max_hits: int = 40) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    hits = [json.loads(l) for l in hits_path.read_text().splitlines() if l.strip() and json.loads(l).get("script")]
    # one hit per (kind, config, query shape), the most telling kinds first; every distinct shape is triaged up to max_hits,
    # and the rest is reported, never silently dropped (a cap of 10 once left 106 of 116 hits unexamined)
    import gen_runner
    by_sig: dict = {}
    for h in hits:
        by_sig.setdefault((h["kind"], h["config"], gen_runner.skeleton(split_sql(h["script"])[-1])[:300]), h)
    order = sorted(by_sig.values(), key=lambda h: KIND_RANK.get(h["kind"], 5))
    skipped = order[max_hits:]
    seen: set[str] = set()
    res = []
    for h in order[:max_hits]:
        if h["kind"] in ("tlp_diff", "norec_diff"):
            vs = [repro_oracle(h) for _ in range(3)]
            verdicts = {v["verdict"] for v in vs}
            t = {"id": h["id"], "kind": h["kind"], "config": h["config"], "detail": h["detail"], "script": h["script"], "log": []}
            t["cls"] = ("candidate_new" if verdicts == {"diff"} else "flaky" if "diff" in verdicts else "not_reproduced")
            d = next((v for v in vs if v["verdict"] == "diff"), None)
            t["why"] = oracle_benign.benign_reason(h["kind"], d["res"], split_sql(h["script"])[-(4 if h["kind"] == "tlp_diff" else 2):],
                                                ";".join(split_sql(h["script"])[:-(4 if h["kind"] == "tlp_diff" else 2)])) if d else None
            if t["why"] and t["cls"] in ("candidate_new", "flaky"):
                t["cls"] = "low_priority"
            import gen_runner
            t["signature"] = f"{h['kind']}@{h['config']}: " + gen_runner.skeleton(split_sql(h["script"])[-1])[:160]
            if t["cls"] == "candidate_new" and t["signature"] in seen:
                t["cls"] = "duplicate"
            seen.add(t["signature"])
            res.append(t)
            continue
        runs = [repro(h) for _ in range(3)]
        outcomes = {json.dumps(r["with"]) for r in runs}
        r = runs[0]
        t = {"id": h["id"], "kind": h["kind"], "config": h["config"], "detail": h["detail"], "script": h["script"], "log": r["log"]}
        if len(outcomes) > 1:
            t["cls"] = "flaky"
        elif h["kind"] in ("config_diff",):
            same = json.dumps(r["with"][-1:]) == json.dumps(r["without"][-1:])
            t["cls"] = "not_reproduced" if same else "candidate_new"
            t["with"], t["without"] = r["with"][-1:], r["without"][-1:]
            if t["cls"] == "candidate_new":             # the same legal-ambiguity rules as for the oracles
                st = split_sql(h["script"])
                t["why"] = oracle_benign.benign_reason("config_diff", [r["with"][-1], r["without"][-1]], st[-1:], ";".join(st[:-1]))
                if t["why"]:
                    t["cls"] = "low_priority"
        elif h["kind"] in ("fatal", "internal", "self_check"):
            last = (r["with"] or [("?", "")])[-1]
            if h["kind"] == "self_check":       # replayed rows must really be there (it used to count as a candidate regardless)
                t["cls"] = "candidate_new" if self_check_failed(last) else "not_reproduced"
                if t["cls"] == "candidate_new" and not_in_vs_not_exists(split_sql(h["script"])[-1]):
                    t["cls"], t["why"] = "low_priority", ("self-check compares NOT IN (subquery) with NOT EXISTS: they differ "
                                                          "legitimately when the subquery column or the left side can be NULL")
            else:
                t["cls"] = "candidate_new" if (last[0] in ("crash", "internal") or r["log"]) else "not_reproduced"
            t["outcome"] = last
        else:                                  # error_diff: an error only one configuration raises; reviewed by hand, lower priority
            t["cls"] = "low_priority"
        t["signature"] = signature(h, r)
        if t["cls"] == "candidate_new" and t["signature"] in seen:
            t["cls"] = "duplicate"
        seen.add(t["signature"])
        res.append(t)
    for t in res:                              # automatic reduction of every new candidate before anyone reads it
        if t.get("cls") == "candidate_new" and t.get("script"):
            try:
                red = reduce_script(t)
                t["reduced_script"] = red
                t["reduced"] = f"{len(split_sql(t['script']))} -> {len(split_sql(red))} statements"
            except Exception as e:  # noqa: BLE001
                t["reduced"] = f"reduction failed: {type(e).__name__}"
    # group by the schema the reduced reproducer still needs (CREATE / ALTER / SET; data and the final queries left out):
    # 40 candidates from one generator were one bug seen through 40 queries. The first of a group stays candidate_new,
    # the rest are kept as same_cause (never dropped) with a pointer to it.
    groups: dict = {}
    for t in res:
        if t.get("cls") != "candidate_new" or not t.get("reduced_script"):
            continue
        st = split_sql(t["reduced_script"])
        key = schema_features([x for x in st if re.match(r"\s*(CREATE|ALTER|SET|DROP)\b", x, re.I)]) + (t["kind"] == "self_check",)
        if key in groups:
            t["cls"], t["same_cause_as"] = "same_cause", groups[key]["id"]
            groups[key]["same_cause_count"] = groups[key].get("same_cause_count", 0) + 1
        else:
            groups[key] = t
    if skipped:
        res.append({"cls": "not_triaged", "kind": "summary", "config": "-", "signature": f"{len(skipped)} more distinct hit shapes "
                    f"not triaged (max_hits={max_hits}): " + ", ".join(sorted({h['kind'] for h in skipped})),
                    "detail": "", "script": "", "log": []})
    (out / "triage.json").write_text(json.dumps(res, indent=1))
    return res


def render(t: dict) -> str:
    L = [f"* kind: {t['kind']} in config `{t['config']}`; signature: `{t['signature']}`", f"* detail: {t['detail'][:300]}"]
    if t.get("with"):
        L.append(f"* with the config: {str(t['with'])[:300]}\n* without:         {str(t['without'])[:300]}")
    if t.get("log"):
        L += ["* server log:", "```", *t["log"], "```"]
    if t.get("same_cause_count"):
        L.append(f"* {t['same_cause_count']} more candidates of this generator need the same schema (same_cause): probably this bug again")
    if t.get("reduced_script"):
        L += [f"* automatically reduced ({t['reduced']}):", "```sql", t["reduced_script"].strip()[:4000], "```", "* original:"]
    sc = t["script"].strip()
    if len(sc) > 4000:     # shown cut, and SAID to be cut: the full reproducer is in triage.json
        sc = sc[:4000] + f"\n-- ... CUT HERE: the script has {len(sc)} characters; the full reproducer is in triage.json (id {t.get('id')})"
    L += ["```sql", sc, "```",
          "Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master."]
    return "\n".join(L)


if __name__ == "__main__":
    for t in triage_file(Path(sys.argv[1]), Path(sys.argv[2])):
        print(t["cls"], t["signature"])

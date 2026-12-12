"""Rule reach of a query set (paper RQ2) through the SAME engine judge the hunts use (gen_runner.execute): for each rule, the
fraction of valid queries whose plan changes when exactly that rule's switch is flipped. This file only adapts the input:
SQLancer logs (or a generator) become judge cases; no measurement code of its own, so ours and SQLancer are measured identically.

    export FUZZ_WORK=~/fuzzwork
    SLDF_ENGINE=tidb  ~/fuzzwork/.venv/bin/python src/harness/reach_replay.py --sqlancer ~/sqlancer/logs/tidb --out r.json
    SLDF_ENGINE=mysql ~/fuzzwork/.venv/bin/python src/harness/reach_replay.py --generator G.py --rules loosescan --out r.json

--sqlancer DIR  SQLancer logs (`--log-each-select true`): each database<k>-cur.log is one database (the others are bug reports); one statement per line ending in ';';
                '--' lines and CREATE/DROP/USE DATABASE skipped; SELECT/WITH lines are queries, the rest is setup, in order.
--generator F   an LLM-written generator, cases from seeds 0..N-1.
Rules: the engine's rule cards (TiDB, MySQL; PostgreSQL feature cards that have an enable_* setting), or --rules a,b.
Caps: --cases databases, --max-queries SELECTs per database (sampled with --seed), identical for both sources.
Note: some rules (TiDB column_prune) change almost every plan; compare sources on the generator's TARGET rule.
"""
from __future__ import annotations
import argparse, json, random, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engines, gen_runner, runner  # noqa: E402

SELECT = re.compile(r"^\s*(\(\s*)*(select|with)\b", re.I)
DBSTMT = re.compile(r"(drop|create)\s+(database|schema)\b|use\s|\\c\b|discard\b|reset\s+all\b", re.I)
TIMING = re.compile(r";\s*--\s*\d+ms;?\s*$")             # SQLancer appends "; -- 14ms;" to executed statements
CARDS = {"tidb": "targeted/rule_cards_tidb", "mysql": "targeted/rule_cards_mysql", "postgres": "postgres/feature_cards"}


def rule_targets() -> dict[str, dict]:
    idx = json.loads((runner.WORK / "results" / CARDS[engines.current_name()] / "index.json").read_text())
    out = {c["name"]: c["target"] for c in idx if c.get("target")}
    if engines.current_name() == "postgres":       # only 2 feature cards have a switch: add every planner enable_* setting
        out.update({s: {"setting": s} for s in PG_ENABLE})
    return out


# PostgreSQL 19 planner settings that are on by default (SET ... = off penalises, not removes, a plan type)
PG_ENABLE = ["enable_async_append", "enable_bitmapscan", "enable_distinct_reordering", "enable_eager_aggregate", "enable_gathermerge",
             "enable_group_by_reordering", "enable_hashagg", "enable_hashjoin", "enable_incremental_sort", "enable_indexonlyscan",
             "enable_indexscan", "enable_material", "enable_memoize", "enable_mergejoin", "enable_nestloop",
             "enable_parallel_append", "enable_parallel_hash", "enable_partition_pruning", "enable_presorted_aggregate", "enable_self_join_elimination",
             "enable_seqscan", "enable_sort", "enable_tidscan"]


def sqlancer_cases(d: Path, n: int) -> list[dict]:
    out = []
    for i, f in enumerate(sorted(d.rglob("*-cur.log"))[:n]):     # database<k>.log files are bug reports
        setup, qs = [], []
        for ln in f.read_text(errors="replace").splitlines():
            s = TIMING.sub("", ln.strip())
            if s and not s.startswith("--") and not DBSTMT.match(s):
                (qs if SELECT.match(s) else setup).append(s.rstrip(";"))
        out.append({"seed": i, "src": f.name, "setup": setup, "queries": qs})
    return out


def keep_succeeding(cases: list[dict]) -> None:
    """SQLancer logs include statements that failed when SQLancer ran them (expected errors); the judge rejects a case whose
    setup fails, so replay each setup once and keep only the statements that succeed, in order."""
    import os
    eng = engines.current_name()
    if eng == "postgres":
        import psycopg
        con = psycopg.connect(os.environ.get("SLDF_PG_DSN", f"host={os.environ.get('SLDF_PG_HOME', str(runner.WORK / 'pg'))}/run port=5499 dbname=sldf"),
                              autocommit=True)
    else:
        import pymysql
        port, user, pw = (4000, "root", "") if eng == "tidb" else (int(os.environ.get("SLDF_MY_PORT", 3307)), "fuzz", "fuzz")
        con = pymysql.connect(host="127.0.0.1", port=port, user=user, password=pw, autocommit=True)
    cur = con.cursor()
    for c in cases:
        if eng == "postgres":
            cur.execute("DROP SCHEMA IF EXISTS reach_filter CASCADE"); cur.execute("CREATE SCHEMA reach_filter"); cur.execute("SET search_path = reach_filter")
        else:
            cur.execute("DROP DATABASE IF EXISTS reach_filter"); cur.execute("CREATE DATABASE reach_filter"); cur.execute("USE reach_filter")
        ok = []
        for st in c["setup"]:
            try:
                cur.execute(st); ok.append(st)
            except Exception:                                   # noqa: BLE001
                pass
        c["setup"] = ok
    cur.execute("DROP SCHEMA IF EXISTS reach_filter CASCADE" if eng == "postgres" else "DROP DATABASE IF EXISTS reach_filter")
    con.close()


def generator_cases(path: Path, n: int) -> list[dict]:
    r = gen_runner.generate_cases(path.read_text(), list(range(n)))
    return [{"seed": c.get("seed", i), "setup": c["setup"], "queries": [q["sql"] if isinstance(q, dict) else q for q in c["queries"]]}
            for i, c in enumerate(r["cases"])]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--sqlancer", type=Path)
    src.add_argument("--generator", type=Path)
    ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--max-queries", type=int, default=20)
    ap.add_argument("--rules", default="")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    targets = rule_targets()
    if a.rules:
        targets = {k: v for k, v in targets.items() if k in a.rules.split(",")}
    if a.sqlancer:
        cases = sqlancer_cases(a.sqlancer, a.cases)
        keep_succeeding(cases)
    else:
        cases = generator_cases(a.generator, a.cases)
    rng = random.Random(a.seed)
    for c in cases:
        qs = c["queries"] if len(c["queries"]) <= a.max_queries else rng.sample(c["queries"], a.max_queries)
        c["queries"] = [{"sql": q} for q in qs]

    res = {}
    for name, t in targets.items():
        sw = gen_runner.switch_statement(t)
        if not sw:
            continue
        results, problems = gen_runner.execute(cases, sw, markers=t.get("markers"))
        qs = [q for r in results for q in r.get("queries", []) if q.get("status") == "ok"]
        n = sum(1 for q in qs if q.get("reach"))
        res[name] = {"reached": n, "valid": len(qs), "rate": round(n / len(qs), 4) if qs else None, "worker_problems": len(problems)}
        print(f"{name:45s} {n:6d}/{len(qs)}", flush=True)
    a.out.write_text(json.dumps({"engine": engines.current_name(), "source": str(a.sqlancer or a.generator), "cases": len(cases),
                                 "rules": res}, indent=1))


if __name__ == "__main__":
    main()

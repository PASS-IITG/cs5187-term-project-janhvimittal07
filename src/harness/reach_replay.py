"""Rule reach of a query set (paper RQ2): for each optimizer rule, the fraction of valid SELECTs whose plan changes when
exactly that rule is disabled. The same measurement as the hunt judge, but applied to any query source, so our generators and
SQLancer are measured identically on the pinned build (docs/paper/PINNED.md). TiDB only for now (mysql.opt_rule_blacklist).

    FUZZ_WORK=~/fuzzwork python src/harness/reach_replay.py --sqlancer ~/sqlancer/logs/tidb --out reach_sqlancer.json
    FUZZ_WORK=~/fuzzwork python src/harness/reach_replay.py --generator G.py --cases 200 --out reach_ours.json

Input
  --sqlancer DIR   SQLancer logs (`--log-each-select true`): each *-cur.log / *.log file is one database; statements one per line,
                   ending in ';'; lines starting with '--' are skipped. SELECTs are queries, everything else is setup, in order.
  --generator F    an LLM-written generator: generate(rng) cases from seeds 0..N-1.
Sampling: at most --max-queries SELECTs per database, and --cases databases (the same caps for both sources).
Rules: --rules a,b,c, or every testable rule card in results/targeted/rule_cards_tidb/index.json.
Output: per rule {reached, valid, rate}; plus how many queries reached any rule.
"""
from __future__ import annotations
import argparse, json, random, re, sys
from pathlib import Path
import pymysql

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runner  # noqa: E402

SELECT = re.compile(r"^\s*(\(\s*)*(select|with)\b", re.I)
NOISE = re.compile(r"\(cost=[^)]*\)|\bid=\d+|_\d+\b|\d+\.\d+")  # operator ids (HashJoin_12) and estimates change run to run


def sqlancer_cases(d: Path, ncases: int) -> list[dict]:
    files = sorted(f for f in d.rglob("*.log"))
    out = []
    for f in files[:ncases]:
        setup, queries = [], []
        for ln in f.read_text(errors="replace").splitlines():
            s = ln.strip()
            if not s or s.startswith("--"):
                continue
            (queries if SELECT.match(s) else setup).append(s.rstrip(";"))
        out.append({"src": f.name, "setup": [s for s in setup if not re.match(r"(drop|create|use)\s+database\b", s, re.I)],
                    "queries": queries})
    return out


def generator_cases(path: Path, ncases: int) -> list[dict]:
    import os
    os.environ["SLDF_ENGINE"] = "tidb"
    import gen_runner
    r = gen_runner.generate_cases(path.read_text(), list(range(ncases)))
    return [{"src": f"seed{c.get('seed', i)}", "setup": c["setup"], "queries": [q["sql"] if isinstance(q, dict) else q for q in c["queries"]]}
            for i, c in enumerate(r["cases"])]


def plan(cur, sql: str) -> str | None:
    try:
        cur.execute("EXPLAIN FORMAT='brief' " + sql)
        return "|".join(NOISE.sub("", f"{r[0]}{{{r[4] if len(r) > 4 else ''}}}") for r in cur.fetchall())
    except pymysql.err.MySQLError:
        return None


def blacklist(cur, rules: list[str]) -> None:
    cur.execute("DELETE FROM mysql.opt_rule_blacklist")
    for r in rules:
        cur.execute("INSERT INTO mysql.opt_rule_blacklist VALUES (%s)", (r,))
    cur.execute("ADMIN RELOAD opt_rule_blacklist")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--sqlancer", type=Path)
    src.add_argument("--generator", type=Path)
    ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--max-queries", type=int, default=20)
    ap.add_argument("--rules", default="")
    ap.add_argument("--port", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    if a.rules:
        rules = a.rules.split(",")
    else:
        idx = json.loads((runner.WORK / "results/targeted/rule_cards_tidb/index.json").read_text())
        rules = [c["target"]["rule_blacklist"] for c in idx]
    cases = sqlancer_cases(a.sqlancer, a.cases) if a.sqlancer else generator_cases(a.generator, a.cases)
    rng = random.Random(a.seed)

    con = pymysql.connect(host="127.0.0.1", port=a.port, user="root", autocommit=True)
    cur = con.cursor()
    blacklist(cur, [])
    live = []                                   # (db, [(query, baseline plan)])
    for i, c in enumerate(cases):
        db = f"reach_{i}"
        cur.execute(f"DROP DATABASE IF EXISTS {db}"); cur.execute(f"CREATE DATABASE {db}"); cur.execute(f"USE {db}")
        for s in c["setup"]:
            try:
                cur.execute(s)
            except pymysql.err.MySQLError:
                pass                            # SQLancer logs contain statements that failed originally too
        qs = c["queries"] if len(c["queries"]) <= a.max_queries else rng.sample(c["queries"], a.max_queries)
        base = [(q, p) for q in qs if (p := plan(cur, q)) is not None]
        live.append((db, base))
    valid = sum(len(b) for _, b in live)
    reached_any = set()
    res = {}
    for r in rules:
        blacklist(cur, [r])
        n = 0
        for db, base in live:
            cur.execute(f"USE {db}")
            for j, (q, p) in enumerate(base):
                if (p2 := plan(cur, q)) is not None and p2 != p:
                    n += 1; reached_any.add((db, j))
        res[r] = {"reached": n, "valid": valid, "rate": round(n / valid, 4) if valid else None}
        print(f"{r:40s} {n:6d}/{valid}", flush=True)
    blacklist(cur, [])
    for db, _ in live:
        cur.execute(f"DROP DATABASE IF EXISTS {db}")
    a.out.write_text(json.dumps({"source": str(a.sqlancer or a.generator), "cases": len(live), "valid_queries": valid,
                                 "reached_any": len(reached_any), "rules": res}, indent=1))


if __name__ == "__main__":
    main()

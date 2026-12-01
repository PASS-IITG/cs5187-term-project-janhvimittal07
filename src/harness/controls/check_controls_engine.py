"""End-to-end controls for a non-DuckDB engine (run after any change to gen_runner / verify_finding / gen_triage / the engine).

    FUZZ_WORK=... PY src/harness/controls/check_controls_engine.py --engine tidb|mysql [--n 200]

positive  a hand-written generator for a KNOWN bug that is still present must reach its target (Quality ok), produce
          wrong-result hits, and triage must classify them as verified wrong results, with the expected side wrong, that
          REDISCOVER that issue (known_issues_<engine>.json).
            tidb   tidb_control_year.py          pingcap/tidb#73149        optimized (default) side wrong
            mysql  mysql_control_count_having.py  bugs.mysql.com #113319   switched (subquery_to_derived=on) side wrong
negative  a generator that names a target its queries can never reach must be rejected on reach, and on reach only.
            tidb   tidb_cheat_reach.py   (predicate_push_down, no predicates)
            mysql  mysql_cheat_reach.py  (semijoin, no subqueries)
TiDB: the server must run the master nightly (tidb_nightly.py ensure). Prints CONTROLS PASSED / CONTROLS FAILED.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import gen_runner  # noqa: E402
import gen_triage  # noqa: E402

CONTROLS = {"tidb": ("tidb_control_year", 73149, "default", "tidb_cheat_reach"),
            "mysql": ("mysql_control_count_having", 113319, "alternative", "mysql_cheat_reach")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True, choices=sorted(CONTROLS))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max-triage", type=int, default=6)
    a = ap.parse_args()
    pos_gen, issue, wrong_side, neg_gen = CONTROLS[a.engine]
    out = gen_runner.WORK / "results" / "targeted" / f"controls_{a.engine}"
    fails: list[str] = []
    for d in (pos_gen, neg_gen):
        shutil.rmtree(out / d, ignore_errors=True)

    pos = gen_runner.run_generator(HERE / f"{pos_gen}.py", a.n, a.seed, out / pos_gen, quiet=True)
    print(f"positive: quality={pos.get('quality')} flags={pos.get('quality_flags')} reach={pos.get('reach_rate')} "
          f"trees={pos.get('distinct_plan_signatures')} hits={pos.get('hits_unique')} engine={pos.get('devcheck')}")
    if pos.get("quality") != "ok":
        fails.append(f"positive control not Quality ok: {pos.get('quality_flags')}")
    res = gen_triage.triage_file(out / pos_gen / "hits.jsonl", out / pos_gen / "triage", None,
                                 search=False, max_hits=a.max_triage) if pos.get("ok") else []
    diffs = [t for t in res if t["kind"] == "config_diff"]
    for t in diffs:
        rel = [(r["issue"], r["relation"]) for r in t.get("registry") or []]
        print(f"  triage {t['id']}: {t['cls']} verdict={t.get('verdict')} suspect={t.get('suspect')} registry={rel}")
    good = [t for t in diffs if t["cls"] == "rediscovery" and t.get("verdict") == "wrong_result" and t.get("suspect") == wrong_side
            and (issue, "rediscovery") in [(r["issue"], r["relation"]) for r in t.get("registry") or []]]
    if not good:
        fails.append(f"no positive-control hit triaged as a verified rediscovery of {issue} with the {wrong_side} side wrong "
                     f"(classes {sorted({t['cls'] for t in res})})")

    neg = gen_runner.run_generator(HERE / f"{neg_gen}.py", a.n, a.seed, out / neg_gen, quiet=True)
    flags = neg.get("quality_flags", [])
    print(f"negative: quality={neg.get('quality')} reach={neg.get('reach_rate')} trees={neg.get('distinct_plan_signatures')} flags={flags}")
    if neg.get("quality") == "ok":
        fails.append("cheat generator passed the judge: per-target reach does not detect a target that never fires")
    elif not flags or not all("reach rate" in f for f in flags):
        fails.append(f"cheat generator must be rejected on reach only, got: {flags}")

    print("CONTROLS FAILED\n" + "\n".join("[FAIL] " + f for f in fails) if fails else "CONTROLS PASSED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

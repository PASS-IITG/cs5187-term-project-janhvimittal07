"""End-to-end controls for the TiDB pipeline (run after any change to gen_runner / verify_finding / gen_triage / the engine).

    FUZZ_WORK=... PY src/harness/controls/check_controls_tidb.py [--n 200]

positive  tidb_control_year.py must reach its rule (Quality ok), produce wrong-result hits, and triage must classify them as
          verified wrong results (optimized side wrong) that REDISCOVER pingcap/tidb#73149 (known_issues_tidb.json).
negative  tidb_cheat_reach.py names predicate_push_down but never gives it a predicate: it must be rejected on reach, and
          on reach only (it is built to pass every other check).
The server must run the master nightly (tidb_nightly.py ensure). Prints CONTROLS PASSED / CONTROLS FAILED.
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

OUT = gen_runner.WORK / "results" / "targeted" / "controls_tidb"
ISSUE = 73149


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max-triage", type=int, default=6)
    a = ap.parse_args()
    fails: list[str] = []
    for d in ("tidb_control_year", "tidb_cheat_reach"):
        shutil.rmtree(OUT / d, ignore_errors=True)

    pos = gen_runner.run_generator(HERE / "tidb_control_year.py", a.n, a.seed, OUT / "tidb_control_year", quiet=True)
    print(f"positive: quality={pos.get('quality')} flags={pos.get('quality_flags')} reach={pos.get('reach_rate')} "
          f"trees={pos.get('distinct_plan_signatures')} hits={pos.get('hits_unique')} engine={pos.get('devcheck')}")
    if pos.get("quality") != "ok":
        fails.append(f"positive control not Quality ok: {pos.get('quality_flags')}")
    res = gen_triage.triage_file(OUT / "tidb_control_year" / "hits.jsonl", OUT / "tidb_control_year" / "triage", None,
                                 search=False, max_hits=a.max_triage) if pos.get("ok") else []
    diffs = [t for t in res if t["kind"] == "config_diff"]
    for t in diffs:
        rel = [(r["issue"], r["relation"]) for r in t.get("registry") or []]
        print(f"  triage {t['id']}: {t['cls']} verdict={t.get('verdict')} suspect={t.get('suspect')} registry={rel}")
    good = [t for t in diffs if t["cls"] == "rediscovery" and t.get("verdict") == "wrong_result" and t.get("suspect") == "default"
            and (ISSUE, "rediscovery") in [(r["issue"], r["relation"]) for r in t.get("registry") or []]]
    if not good:
        fails.append(f"no positive-control hit triaged as a verified rediscovery of {ISSUE} (classes {sorted({t['cls'] for t in res})})")

    neg = gen_runner.run_generator(HERE / "tidb_cheat_reach.py", a.n, a.seed, OUT / "tidb_cheat_reach", quiet=True)
    flags = neg.get("quality_flags", [])
    print(f"negative: quality={neg.get('quality')} reach={neg.get('reach_rate')} trees={neg.get('distinct_plan_signatures')} flags={flags}")
    if neg.get("quality") == "ok":
        fails.append("cheat generator passed the judge: per-rule reach does not detect a rule that never fires")
    elif not flags or not all("reach rate" in f for f in flags):
        fails.append(f"cheat generator must be rejected on reach only, got: {flags}")

    print("CONTROLS FAILED\n" + "\n".join("[FAIL] " + f for f in fails) if fails else "CONTROLS PASSED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

"""Ablation "no judge feedback" (paper RQ4), without new LLM calls: every hunt target's round-1 generator (written before any
engine feedback) against its final-round generator (after k-1 rounds of feedback), both re-run through the same judge on the
pinned build with fresh seeds (not the ones the hunt used). Output: one CSV row per generator.

    FUZZ_WORK=~/fuzzwork SLDF_ENGINE=tidb ~/fuzzwork/.venv/bin/python src/harness/ablation_feedback.py --runs tidb2,tidb3,tidb4,tidb5

Caveat: MySQL hunts before 2026-12-09 (mysql2, mysql3) got wrong reach feedback (judge bug), so their later rounds were steered
by bad numbers; report them separately or rerun.
"""
from __future__ import annotations
import argparse, csv, re, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engines, gen_runner, runner  # noqa: E402

COLS = ["engine", "run", "card", "round", "final_round", "quality", "valid_rate", "reach_rate", "distinct_plan_signatures",
        "distinct_templates", "hits_unique", "hit_kinds", "rejected"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)          # the hunts used seeds 0-2
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    eng = engines.current_name()
    out = a.out or runner.WORK / "results" / "paper" / f"ablation_feedback_{eng}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {(r["run"], r["card"], r["round"]) for r in csv.DictReader(out.open())}
    groups = defaultdict(dict)
    for p in (runner.WORK / "generators").glob("hunt_*_r*.py"):
        m = re.fullmatch(r"hunt_([a-z0-9]+)_(.+)_r(\d+)\.py", p.name)
        if m and m.group(1) in a.runs.split(","):
            groups[(m.group(1), m.group(2))][int(m.group(3))] = p
    new = not out.exists()
    with out.open("a", newline="") as f:
        w = csv.DictWriter(f, COLS)
        if new:
            w.writeheader()
        for (run, card), rounds in sorted(groups.items()):
            first, last = min(rounds), max(rounds)
            if first != 1 or last == 1:
                continue                                    # no round-1 file, or no feedback round happened
            for k in (1, last):
                if (run, card, str(k)) in done:
                    continue
                if eng == "tidb":
                    from engines import tidb_nightly
                    if not tidb_nightly.healthy():                  # DDL churn leaks memory (docs: leak test)
                        tidb_nightly.fresh()
                m = gen_runner.run_generator(rounds[k], a.n, a.seed, quiet=True)
                w.writerow({"engine": eng, "run": run, "card": card, "round": k, "final_round": last,
                            "quality": m.get("quality"), "valid_rate": m.get("valid_rate"), "reach_rate": m.get("reach_rate"),
                            "distinct_plan_signatures": m.get("distinct_plan_signatures"), "distinct_templates": m.get("distinct_templates"),
                            "hits_unique": m.get("hits_unique"), "hit_kinds": m.get("hit_kinds"), "rejected": m.get("rejected")})
                f.flush()
                print(run, card, k, m.get("quality"), m.get("valid_rate"), m.get("reach_rate"), m.get("hits_unique"), flush=True)


if __name__ == "__main__":
    main()

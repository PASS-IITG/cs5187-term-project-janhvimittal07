"""Rule cards for PostgreSQL: the same idea as harness/rule_targets.py (DuckDB), on src/backend/optimizer of REL_19_0.

    python harness/engines/pg_cards.py build [--since 2025-07-01] [--top 30]   # -> $FUZZ_WORK/results/postgres/rule_cards/
    python harness/engines/pg_cards.py show <name>

Per planner source file:
  * switch       the planner GUC(s) the file reads, most specific first (a GUC read by few files says more about the file
                 than enable_seqscan, which costsize.c and planner.c read for everything). Files that read none (prepjointree.c,
                 clauses.c, subselect.c, ...) are logical rewrites with no off switch: the card says so, and the judge must
                 rely on result oracles (TLP / NoREC) and on crashes instead of a flip.
  * new code     lines added since the previous release (diff against the 18.6 tarball): PostgreSQL 19's new planner code is
                 the least tested code, the same argument as for DuckDB 2.0's new optimizers
  * churn, fixes commits / fix commits since --since (git log of the blobless clone; trees only, no file contents needed)
  * preconditions early exits (`return NULL;`, `return false;`, `return node;`) with the lines before them
  * value sites  places that build or fold values: makeConst, evaluate_expr, simplify_function, overflow-checked arithmetic
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import runner  # noqa: E402

PG_HOME = Path(os.environ.get("SLDF_PG_HOME", Path.home() / "cs5187" / "pg"))
SRC = PG_HOME / "src-19" / "postgresql-19.0"
PREV = PG_HOME / "src-dl" / "postgresql-18.6"
GIT = PG_HOME / "postgres"
OUT = runner.WORK / "results" / "postgres" / "rule_cards"
DIRS = ["src/backend/optimizer/prep", "src/backend/optimizer/plan", "src/backend/optimizer/path", "src/backend/optimizer/util"]
FIXY = re.compile(r"\b(fix|fixes|fixed|bug|crash|wrong|incorrect|overflow|assert|failure|mishandl|oversight|don't|do not|avoid|prevent)\b", re.I)
VALUE_SITE = re.compile(r"\b(makeConst|makeBoolConst|makeNullConst|evaluate_expr|simplify_function|eval_const_expressions|estimate_expression_value|"
                        r"pg_(add|sub|mul)_s(32|64)_overflow|Int(32|64)GetDatum|DatumGet\w+|float8_\w+|numeric_\w+|"
                        r"coerce_to_\w+|makeRelabelType|negate_clause|canonicalize_qual|make_opclause)\b")
EXIT = re.compile(r"\breturn\s+(NULL|false|node|jtnode|expr|clause|result|path|rel)\s*;")
# switches read nearly everywhere (cost model); they never identify a file on their own
# switches that cannot change a plan in the judge's default configuration: it runs with parallel plans off
# (max_parallel_workers_per_gather = 0; the "parallel" configuration covers them), async append needs foreign tables
INERT = {"enable_gathermerge", "enable_parallel_hash", "enable_parallel_append", "enable_async_append"}
GENERIC = {"enable_seqscan", "enable_indexscan", "enable_bitmapscan", "enable_tidscan", "enable_sort", "enable_material", "enable_geqo",
           "enable_mask", "enable_indexonlyscan"}
NO_SWITCH_NOTE = ("this file has no off switch (a logical rewrite that always runs). Reach cannot be measured by flipping a GUC; wrong "
                  "results are found by the TLP / NoREC oracles on your queries' WHERE clauses (see the method), by the parallel "
                  "configuration and by self-checking queries (expect_empty); crashes, assertion failures and internal errors in every "
                  "configuration. Write WHERE clauses that make this file's transformation fire")


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(GIT), *args], capture_output=True, text=True, errors="replace", timeout=300).stdout


def gucs() -> set[str]:
    """enable_* planner settings that default to ON (a default-off one, e.g. enable_partitionwise_join, cannot be switched
    off: the feature never runs in the default configuration, so flipping it measures nothing)."""
    dat = (SRC / "src/backend/utils/misc/guc_parameters.dat").read_text()
    out = set()
    for blk in re.findall(r"\{[^{}]*name => 'enable_\w+'[^{}]*\}", dat):
        name = re.search(r"name => '(enable_\w+)'", blk).group(1)
        if re.search(r"boot_val => 'false'", blk):
            continue
        out.add(name)
    return out


def new_lines(rel: str, lines: list[str]) -> tuple[int, list[str]]:
    """Lines added since 18.6 and the names of functions that are entirely new."""
    old = PREV / rel
    if not old.exists():
        return len(lines), ["(whole file is new)"]
    olds = old.read_text(errors="replace").splitlines()
    added = sum(1 for d in difflib.unified_diff(olds, lines, lineterm="", n=0) if d.startswith("+") and not d.startswith("+++"))
    fn = re.compile(r"^([a-z_]\w*)\(")              # PostgreSQL style: the return type is on the line above, the name starts column 0
    oldf = {m.group(1) for l in olds if (m := fn.match(l))}
    newf = [m.group(1) for l in lines if (m := fn.match(l)) and m.group(1) not in oldf and m.group(1) not in ("if", "while", "for", "switch")]
    return added, list(dict.fromkeys(newf))[:15]


def card(path: Path, since: str, guc_files: dict[str, int], all_gucs: set[str]) -> dict:
    rel = str(path.relative_to(SRC))
    text = path.read_text(errors="replace")
    lines = text.splitlines()
    used = sorted({g for g in re.findall(r"\benable_\w+", text) if g in all_gucs}, key=lambda g: (guc_files.get(g, 99), g))
    specific = [g for g in used if g not in GENERIC and g not in INERT and guc_files.get(g, 99) <= 3][:1]   # one switch: a second, broader one makes reach trivially high
    log = [l.split(" ", 1) for l in git("log", "--format=%h %s", f"--since={since}", "REL_19_0", "--", rel).splitlines() if " " in l]
    fixes = [(h, s) for h, s in log if FIXY.search(s)]
    added, newfuncs = new_lines(rel, lines)
    exits = []
    for i, ln in enumerate(lines):
        if EXIT.search(ln):
            ctx = [l.strip() for l in lines[max(0, i - 3):i + 1] if l.strip()]
            exits.append(f"L{i + 1}: " + " | ".join(ctx)[:240])
    sites = [f"L{i + 1}: {ln.strip()[:180]}" for i, ln in enumerate(lines) if VALUE_SITE.search(ln)]
    target = {"settings": specific} if specific else {}
    score = 2 * min(len(fixes), 10) + min(len(log), 20) + min(added // 25, 20) + 2 * min(len(sites), 10) + (10 if specific else 0)
    return {"name": path.stem, "file": rel, "lines": len(lines), "switches": specific, "other_gucs": [g for g in used if g not in specific],
            "target": target, "commits": len(log), "fix_commits": len(fixes), "added_since_18": added, "new_functions": newfuncs,
            "fix_subjects": [f"{h} {s[:130]}" for h, s in fixes[:12]], "preconditions": exits[:40], "value_sites": sites[:30], "score": score}


def render(c: dict) -> str:
    sw = c["switches"]
    L = [f"# Target: `{c['name']}` (PostgreSQL 19.0 planner, {c['file']}, {c['lines']} lines)", "",
         ("* switch to turn it off: " + "; ".join(f"`SET {g} = off`" for g in sw)) if sw else f"* **no off switch**: {NO_SWITCH_NOTE}",
         f"* generator target: `{json.dumps(c['target'])}`",
         f"* new since 18.6: about {c['added_since_18']} added lines" + (f"; new functions: {', '.join(c['new_functions'])}" if c["new_functions"] else ""),
         f"* churn in the 19 cycle: {c['commits']} commits, {c['fix_commits']} look like fixes",
         f"* read the full source yourself: `{SRC / c['file']}`", ""]
    if c["other_gucs"]:
        L += [f"Other planner settings this file reads (cost model, usually not specific): {', '.join(c['other_gucs'])}", ""]
    if c["fix_subjects"]:
        L += ["## Recent fixes (each fixed ONE reported case; the neighbours it did not cover are where the next bug is)", ""] + [f"* {s}" for s in c["fix_subjects"]] + [""]
    L += ["## Early exits (the transformation only happens when none of these fire)", "", "```"] + c["preconditions"] + ["```", ""]
    if c["value_sites"]:
        L += ["## Where it builds or folds values (constants, casts, overflow-checked arithmetic)", "", "```"] + c["value_sites"] + ["```", ""]
    return "\n".join(L)[:9000]


def build(since: str, top: int) -> list[dict]:
    all_g = gucs()
    files = [p for d in DIRS for p in sorted((SRC / d).glob("*.c"))]
    guc_files: dict[str, int] = {}
    for p in files:
        for g in set(re.findall(r"\benable_\w+", p.read_text(errors="replace"))) & all_g:
            guc_files[g] = guc_files.get(g, 0) + 1
    cards = sorted((card(p, since, guc_files, all_g) for p in files), key=lambda c: -c["score"])[:top]
    OUT.mkdir(parents=True, exist_ok=True)
    for c in cards:
        (OUT / f"{c['name']}.md").write_text(render(c))
    (OUT / "index.json").write_text(json.dumps([{k: c[k] for k in ("name", "file", "switches", "target", "score", "commits", "fix_commits",
                                                                   "added_since_18")} | {"kind": "planner", "switch": ",".join(c["switches"])}
                                                for c in cards], indent=1))
    return cards


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "show"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--since", default="2025-07-01")      # REL_18_STABLE branched in June 2025: everything after is the 19 cycle
    ap.add_argument("--top", type=int, default=30)
    a = ap.parse_args()
    if a.cmd == "build":
        for c in build(a.since, a.top):
            print(f"{c['score']:4} {c['name']:28} +{c['added_since_18']:<5} commits={c['commits']:<3} fixes={c['fix_commits']:<3} switch={','.join(c['switches']) or '-'}")
        print(f"-> {OUT}")
    else:
        print((OUT / f"{a.name}.md").read_text())


if __name__ == "__main__":
    main()

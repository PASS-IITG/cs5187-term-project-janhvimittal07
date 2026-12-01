"""Rule cards for TiDB: the same targets as rule_targets.py, mined from TiDB's Go planner and its git history.

    python harness/engines/tidb_cards.py build [--since 2026-03-01] [--top 30]   # -> $FUZZ_WORK/results/targeted/rule_cards_tidb/
    python harness/engines/tidb_cards.py show <name>

Source: $FUZZ_WORK/engines/tidb-src, checked out at the commit of the nightly under test (tidb_nightly.py status shows it).
Each logical rule of optRuleList is one target. Unlike DuckDB's expression rules, every TiDB rule has its own switch
(mysql.opt_rule_blacklist), so reach is measured per rule: the plan changes when exactly this rule is off.
Per card: the file that defines the rule, churn and fix commits since --since with their subjects, test files those fixes
touched, early exits (preconditions) and the places that build or convert values.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import runner  # noqa: E402
from engines.mysqlfam import RULES  # noqa: E402

WORK = runner.WORK
SRC = WORK / "engines" / "tidb-src"
OUT = WORK / "results" / "targeted" / "rule_cards_tidb"
FIXY = re.compile(r"\b(fix|fixes|fixed|bug|wrong|incorrect|panic|overflow|out of range|unexpected|should not|shouldn't|keep|handle|"
                  r"null|nullable|correctness)\b", re.I)
CONST_SITE = re.compile(r"NewDatum|NewIntDatum|NewUintDatum|NewDecimalDatum|NewStringDatum|NewTimeDatum|NewDurationDatum|\.ConvertTo\(|"
                        r"expression\.NewConstant|&expression\.Constant\{|NewOne\(|NewZero\(|NewNull\(|FoldConstant|EvalWithInnerCtx|"
                        r"\.Eval\(|BuildCastFunction|WrapWithCastAs|types\.NewFieldType|SetFlen|SetDecimal|math\.Max|math\.Min|"
                        r"MaxInt64|MinInt64|MaxUint64|Overflow|ErrOverflow|TruncateFloat|RoundFloat")
# helper code a rule depends on that no dispatch call reveals (a fix for the rule often lands here: pingcap/tidb#67804
# fixed predicate_push_down's outer-join propagation in pkg/expression/constant_propagation.go)
EXTRA_FILES = {"predicate_push_down": ["pkg/expression/constant_propagation.go"],
               "constant_propagation": ["pkg/expression/constant_propagation.go"],
               "predicate_simplification": ["pkg/planner/util/predicate_simplification.go"]}
# rules that rewrite little or need features the generator contract does not cover
NOT_TESTABLE = {"partition_processor", "result_reorder", "build_keys"}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(SRC), *args], capture_output=True, text=True, errors="replace", timeout=600).stdout


def rule_file(name: str) -> str | None:
    out = git("grep", "-l", f'return "{name}"', "--", "pkg/planner/core")
    files = [f for f in out.split() if not f.endswith("_test.go")]
    return files[0] if files else None


def code_files(name: str, rel: str) -> list[str]:
    """The rule's file, the logical operators' implementations of each method it dispatches to (lp.PredicatePushDown(...),
    p.PushDownTopN(...)), and EXTRA_FILES."""
    text = (SRC / rel).read_text(errors="replace")
    files = [rel]
    for meth in dict.fromkeys(re.findall(r"\b(?:lp|p|plan|child|logic)\.([A-Z]\w+)\(", text)):
        if meth in ("Children", "SetChildren", "SCtx", "Schema", "ID", "TP", "Self", "SetSchema", "OutputNames", "Init"):
            continue
        out = git("grep", "-l", "-E", rf"^func \([a-z]+ \*Logical\w+\) {meth}\(", "--", "pkg/planner/core/operator/logicalop")
        files += [f for f in out.split() if not f.endswith("_test.go") and f not in files]
    files += [f for f in EXTRA_FILES.get(name, []) if (SRC / f).exists() and f not in files]
    return files


def preconditions(lines: list[str], limit: int = 40) -> list[str]:
    out = []
    for i, ln in enumerate(lines):
        if re.match(r"\s*return\b", ln) and any(re.match(r"\s*(if|case|} else if)\b", l) for l in lines[max(0, i - 3):i]):
            ctx = [l.strip() for l in lines[max(0, i - 3):i + 1] if l.strip()]
            out.append(f"L{i + 1}: " + " | ".join(ctx)[:260])
    return out[:limit]


def constant_sites(lines: list[str], limit: int = 30) -> list[str]:
    return [f"L{i + 1}: {ln.strip()[:200]}" for i, ln in enumerate(lines) if CONST_SITE.search(ln)][:limit]


def fix_tests(fix_shas: list[str], limit: int = 8) -> list[str]:
    tests: list[str] = []
    for sha in fix_shas[:12]:
        for f in git("show", "--name-only", "--format=", sha).split():
            if (f.endswith("_test.go") or "/integrationtest/" in f or f.endswith(".result")) and f not in tests:
                tests.append(f)
    return tests[:limit]


def score(commits: int, fixes: int, value_sites: int) -> int:
    """Same idea as rule_targets.score: rules with recent fixes that build new values rank first; raw churn is capped."""
    return 2 * min(fixes, 6) + min(commits, 15) + 3 * min(value_sites, 10)


def card(name: str, since: str) -> dict | None:
    rel = rule_file(name)
    if not rel or name in NOT_TESTABLE:
        return None
    files = code_files(name, rel)
    lines = (SRC / rel).read_text(errors="replace").splitlines()
    log = [l.split(" ", 1) for l in git("log", "--format=%h %s", f"--since={since}", "--", *files).splitlines() if " " in l]
    sites = [f"{Path(f).name}:{x}" for f in files for x in constant_sites((SRC / f).read_text(errors="replace").splitlines(), 12)][:30]
    fixes = [(h, s) for h, s in log if FIXY.search(s) and not s.lower().startswith(("merge", "*: update", "go.mod"))]
    return {"name": name, "file": rel, "code_files": files, "kind": "logical rule", "switch": name, "target": {"rule_blacklist": name}, "markers": [],
            "commits": len(log), "fix_commits": len(fixes), "score": score(len(log), len(fixes), len(sites)),
            "fix_subjects": [s[:140] for _, s in fixes[:10]], "fix_tests": fix_tests([h for h, _ in fixes]),
            "preconditions": preconditions(lines), "constant_sites": sites, "lines": len(lines)}


def render(c: dict) -> str:
    L = [f"# Target: TiDB rule `{c['name']}` ({c['kind']}, {c['file']}, {c['lines']} lines)", "",
         "* engine: TiDB master nightly (MySQL dialect). Set `META['engine'] = 'tidb'`.",
         f"* switch to turn exactly this rule off: `INSERT INTO mysql.opt_rule_blacklist VALUES ('{c['name']}'); ADMIN RELOAD opt_rule_blacklist`"
         " (the harness does this for you)",
         f"* generator target: `{json.dumps(c['target'])}`: reach is measured per rule (the plan changes when only this rule is off)",
         f"* code: {', '.join('`' + f + '`' for f in c['code_files'])}",
         f"* churn of that code since the cut-off: {c['commits']} commits, {c['fix_commits']} look like fixes",
         f"* read the full source yourself: `$FUZZ_WORK/engines/tidb-src/{c['file']}`; the rule may call helpers in other files "
         "(for example each operator's PredicatePushDown in pkg/planner/core/operator/logicalop/)", ""]
    if c["fix_subjects"]:
        L += ["## Recent fixes (each fixed ONE reported case; look for the neighbours it did not cover)", ""] + [f"* {s}" for s in c["fix_subjects"]] + [""]
    if c["fix_tests"]:
        L += ["## Tests those fixes added or changed (see which types/operators/edges they cover, then test the others)", ""] + [f"* `{t}`" for t in c["fix_tests"]] + [""]
    L += ["## Preconditions: early exits (the rewrite only happens when none of these fire)", "", "```"] + c["preconditions"] + ["```", ""]
    if c["constant_sites"]:
        L += ["## Where it builds, evaluates or converts values: check each for the edges of its type", "", "```"] + c["constant_sites"] + ["```", ""]
    return "\n".join(L)[:9000]


def build(since: str, top: int) -> list[dict]:
    head = git("log", "-1", "--format=%h %cd").strip()
    cards = [c for c in (card(r, since) for r in RULES) if c]
    cards.sort(key=lambda c: (-c["score"], -c["fix_commits"], -len(c["constant_sites"])))
    cards = cards[:top]
    OUT.mkdir(parents=True, exist_ok=True)
    for c in cards:
        (OUT / f"{c['name']}.md").write_text(render(c))
    (OUT / "index.json").write_text(json.dumps([{k: c[k] for k in ("name", "file", "code_files", "kind", "switch", "target", "score", "commits", "fix_commits")}
                                                 | {"engine": "tidb", "source_commit": head} for c in cards], indent=1))
    return cards


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "show"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--since", default="2026-03-01")
    ap.add_argument("--top", type=int, default=30)
    a = ap.parse_args()
    if a.cmd == "build":
        cards = build(a.since, a.top)
        for c in cards:
            print(f"{c['score']:4} {c['name']:32} commits={c['commits']:3} fixes={c['fix_commits']:3} value_sites={len(c['constant_sites']):3} files={len(c['code_files'])}")
        print(f"{len(cards)} cards -> {OUT}")
    else:
        print((OUT / f"{a.name}.md").read_text())


if __name__ == "__main__":
    main()

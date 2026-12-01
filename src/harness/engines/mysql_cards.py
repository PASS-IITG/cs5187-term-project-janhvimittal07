"""Rule cards for MySQL: one target per optimizer_switch flag, mined from MySQL's C++ source and git history.

    python harness/engines/mysql_cards.py build [--since 2026-03-01] [--top 30]   # -> $FUZZ_WORK/results/targeted/rule_cards_mysql/
    python harness/engines/mysql_cards.py show <name>

Source: $FUZZ_WORK/engines/mysql-src (trunk; a shallow clone since 2026-01-01 is enough for --since). The flag names come
from optimizer_switch_names[] in sql/sys_vars.cc, whose index is the bit of the OPTIMIZER_SWITCH_* constant in
sql/sql_const.h. A card's code files are the files that test that constant, plus EXTRA_FILES where the flag is only read
through a helper (semijoin strategies are checked in sql_lex.cc but transformed in sql_resolver.cc / sql_planner.cc).
Default-on flags are targeted by switching them off; default-off rewrites (subquery_to_derived) by switching them on.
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

WORK = runner.WORK
SRC = WORK / "engines" / "mysql-src"
OUT = WORK / "results" / "targeted" / "rule_cards_mysql"
FIXY = re.compile(r"\b(fix|fixes|fixed|bug|wrong|incorrect|crash|assert|assertion|overflow|out of range|unexpected|should not|"
                  r"null|nullable|regression|result)\b", re.I)
CONST_SITE = re.compile(r"new \(\w+->mem_root\) Item_(int|uint|float|decimal|string|null|func)|new Item_(int|uint|float|decimal|"
                        r"string|null)|\bval_(int|real|decimal|str)\(|my_decimal|->store\(|\bcast\b|convert_|LLONG_MAX|LLONG_MIN|"
                        r"ULLONG_MAX|INT_MAX|overflow|truncat|MAX_BIGINT|set_nullable|maybe_null|is_nullable|not_null")
SKIP_FILES = ("sys_vars.cc", "sql_const.h", "opt_hints.cc", "opt_hints.h", "parse_tree_hints.cc", "thd_raii.h")
# flags that are not rewrites of a query's result-relevant plan, need another storage engine, or a debug build
NOT_TESTABLE = {"use_invisible_indexes", "hypergraph_optimizer", "engine_condition_pushdown"}
SEMIJOIN_CODE = ["sql/sql_resolver.cc", "sql/sql_planner.cc", "sql/sql_optimizer.cc", "sql/sql_executor.cc"]
EXTRA_FILES = {"semijoin": SEMIJOIN_CODE, "loosescan": SEMIJOIN_CODE, "firstmatch": SEMIJOIN_CODE,
               "duplicateweedout": SEMIJOIN_CODE, "materialization": SEMIJOIN_CODE + ["sql/item_subselect.cc"],
               "subquery_materialization_cost_based": ["sql/item_subselect.cc", "sql/sql_optimizer.cc"],
               "derived_merge": ["sql/sql_derived.cc"], "derived_condition_pushdown": ["sql/sql_resolver.cc"],
               "subquery_to_derived": ["sql/sql_resolver.cc", "sql/item_subselect.cc"]}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(SRC), *args], capture_output=True, text=True, errors="replace", timeout=900).stdout


def flags() -> list[tuple[str, str]]:
    """[(flag, constant)] in bit order."""
    names_src = (SRC / "sql" / "sys_vars.cc").read_text(errors="replace")
    block = names_src[names_src.index("optimizer_switch_names[]"):]
    names = re.findall(r'"([a-z_]+)"', block[:block.index("nullptr")])
    names = [n for n in names if n not in ("default", "optimizer_switch")]
    consts = {int(b): c for c, b in re.findall(r"constexpr const uint64_t (OPTIMIZER_\w+)\{1ULL\s*<<\s*(\d+)\}",
                                                (SRC / "sql" / "sql_const.h").read_text(errors="replace"))}
    consts.update({int(b): c for c, b in re.findall(r"#define (OPTIMIZER_\w+)\s+\(?1ULL\s*<<\s*(\d+)",
                                                    (SRC / "sql" / "sql_const.h").read_text(errors="replace"))})
    return [(n, consts.get(i, "")) for i, n in enumerate(names)]


def code_files(flag: str, const: str) -> list[str]:
    files = [f for f in git("grep", "-l", f"\\b{const}\\b", "--", "sql").split() if not f.endswith(SKIP_FILES)] if const else []
    files += [f for f in EXTRA_FILES.get(flag, []) if (SRC / f).exists() and f not in files]
    return files


def preconditions(path: str, const: str, limit: int = 30) -> list[str]:
    """Early exits next to the places that test the flag: the conditions under which the transformation does not happen."""
    lines = (SRC / path).read_text(errors="replace").splitlines()
    hits = [i for i, ln in enumerate(lines) if const and const in ln] or range(len(lines))
    out = []
    for i in hits:
        for j in range(i, min(i + 60, len(lines))):
            if re.search(r"\breturn (false|true|nullptr);", lines[j]) and any(re.match(r"\s*(if|else if)\b", l) for l in lines[max(0, j - 3):j]):
                ctx = [l.strip() for l in lines[max(0, j - 3):j + 1] if l.strip()]
                out.append(f"{Path(path).name}:L{j + 1}: " + " | ".join(ctx)[:240])
    return list(dict.fromkeys(out))[:limit]


def constant_sites(path: str, limit: int = 12) -> list[str]:
    lines = (SRC / path).read_text(errors="replace").splitlines()
    return [f"{Path(path).name}:L{i + 1}: {ln.strip()[:180]}" for i, ln in enumerate(lines) if CONST_SITE.search(ln)][:limit]


def fix_tests(fix_shas: list[str], limit: int = 8) -> list[str]:
    tests: list[str] = []
    for sha in fix_shas[:12]:
        for f in git("show", "--name-only", "--format=", sha).split():
            if f.startswith("mysql-test/") and f.endswith((".test", ".result")) and f not in tests:
                tests.append(f)
    return tests[:limit]


def score(commits: int, fixes: int, value_sites: int) -> int:
    return 2 * min(fixes, 6) + min(commits, 15) + 3 * min(value_sites, 10)


def card(flag: str, const: str, default: str, since: str) -> dict | None:
    files = code_files(flag, const)
    if not files or flag in NOT_TESTABLE:
        return None
    log = [l.split(" ", 1) for l in git("log", "--format=%h %s", f"--since={since}", "--", *files).splitlines() if " " in l]
    fixes = [(h, s) for h, s in log if FIXY.search(s)]
    sites = [x for f in files for x in constant_sites(f)][:30]
    pre = [x for f in files[:4] for x in preconditions(f, const)][:30]
    target = {"optimizer_switch": flag} if default == "on" else {"optimizer_switch": flag, "value": "on"}
    return {"name": flag, "file": files[0], "code_files": files, "kind": "optimizer_switch flag", "switch": flag, "target": target,
            "default": default, "markers": [], "commits": len(log), "fix_commits": len(fixes),
            "score": score(len(log), len(fixes), len(sites)), "fix_subjects": [s[:140] for _, s in fixes[:10]],
            "fix_tests": fix_tests([h for h, _ in fixes]), "preconditions": pre, "constant_sites": sites,
            "lines": sum(len((SRC / f).read_text(errors="replace").splitlines()) for f in files)}


def render(c: dict) -> str:
    how = (f"SET SESSION optimizer_switch='{c['name']}=off'" if c["default"] == "on"
           else f"SET SESSION optimizer_switch='{c['name']}=on' (default off: the ALTERNATIVE configuration turns this rewrite on)")
    L = [f"# Target: MySQL optimizer_switch `{c['name']}` (default {c['default']}; code in {len(c['code_files'])} files)", "",
         "* engine: MySQL 26.10 (the newest release; MySQL publishes its source only at releases). Set `META['engine'] = 'mysql'`.",
         f"* switch: `{how}` (the harness does this for you)",
         f"* generator target: `{json.dumps(c['target'])}`: reach is measured per flag (the plan changes when only this flag flips)",
         f"* code: {', '.join('`' + f + '`' for f in c['code_files'][:12])}",
         f"* churn of that code since the cut-off: {c['commits']} commits, {c['fix_commits']} look like fixes",
         "* read the source yourself under `$FUZZ_WORK/engines/mysql-src/` (MySQL trunk)", ""]
    if c["fix_subjects"]:
        L += ["## Recent fixes (each fixed ONE reported case; look for the neighbours it did not cover)", ""] + [f"* {s}" for s in c["fix_subjects"]] + [""]
    if c["fix_tests"]:
        L += ["## Tests those fixes added or changed (see which types/operators/edges they cover, then test the others)", ""] + [f"* `{t}`" for t in c["fix_tests"]] + [""]
    if c["preconditions"]:
        L += ["## Preconditions: early exits near the flag checks (the transformation only happens when none of these fire)", "", "```"] + c["preconditions"] + ["```", ""]
    if c["constant_sites"]:
        L += ["## Where it builds, evaluates or converts values, or sets nullability: check each for the edges of its type", "", "```"] + c["constant_sites"] + ["```", ""]
    return "\n".join(L)[:9000]


def build(since: str, top: int) -> list[dict]:
    head = git("log", "-1", "--format=%h %cd").strip()
    import pymysql
    from engines import mysqlfam
    k = pymysql.connect(**mysqlfam.CONN["mysql"]).cursor()
    k.execute("SELECT @@optimizer_switch")
    defaults = dict(kv.split("=") for kv in k.fetchone()[0].split(","))
    cards = [c for c in (card(f, k, defaults.get(f, "on"), since) for f, k in flags()) if c]
    cards.sort(key=lambda c: (-c["score"], -c["fix_commits"], -len(c["constant_sites"])))
    cards = cards[:top]
    OUT.mkdir(parents=True, exist_ok=True)
    for c in cards:
        (OUT / f"{c['name']}.md").write_text(render(c))
    (OUT / "index.json").write_text(json.dumps([{k: c[k] for k in ("name", "file", "code_files", "kind", "switch", "target", "score", "commits", "fix_commits")}
                                                 | {"engine": "mysql", "source_commit": head} for c in cards], indent=1))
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
            print(f"{c['score']:4} {c['name']:38} default={c['default']:3} commits={c['commits']:3} fixes={c['fix_commits']:3} "
                  f"value_sites={len(c['constant_sites']):3} files={len(c['code_files'])}")
        print(f"{len(cards)} cards -> {OUT}")
    else:
        print((OUT / f"{a.name}.md").read_text())


if __name__ == "__main__":
    main()

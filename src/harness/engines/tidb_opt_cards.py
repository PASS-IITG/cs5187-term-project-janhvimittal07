"""Rule cards for TiDB `tidb_opt_*` session variables, mined from TiDB's planner source and git history.

    python src/harness/engines/tidb_opt_cards.py build [--since 2025-01-01] [--top 30]
    python src/harness/engines/tidb_opt_cards.py check [--update-csv]
    python src/harness/engines/tidb_opt_cards.py show <name>

Reads target variables from docs/paper/tidb_opt_inventory.csv, reuses tidb_cards.py's helpers for
preconditions, constant sites, fix filtering, tests, and scoring, and writes cards + index.json to
$FUZZ_WORK/results/targeted/rule_cards_tidb_opt/ (never touching the frozen rule_cards_tidb/).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from engines import mysqlfam, tidb_cards  # noqa: E402

WORK = tidb_cards.WORK
SRC = tidb_cards.SRC
OUT = WORK / "results" / "targeted" / "rule_cards_tidb_opt"
INVENTORY = HERE.parent.parent.parent / "docs" / "paper" / "tidb_opt_inventory.csv"

# Shared multi-purpose files where un-filtered file history pulls in unrelated commits; for these we rely
# on `git log -S` over the variable / SessionVars field instead of raw file churn.
SHARED_FILES = {
    "pkg/planner/core/logical_plan_builder.go",
    "pkg/planner/core/expression_rewriter.go",
    "pkg/planner/core/exhaust_physical_plans.go",
    "pkg/planner/core/find_best_task.go",
    "pkg/planner/core/planbuilder.go",
    "pkg/planner/core/point_get_plan.go",
    "pkg/planner/core/task.go",
    "pkg/planner/optimize.go",
}

git = tidb_cards.git


def load_inventory(include_failed: bool = False) -> list[dict]:
    with open(INVENTORY, newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not include_failed:
        rows = [r for r in rows if r.get("check_status", "").strip().lower() != "fail"]
    return rows


def session_tokens(var_name: str) -> list[str]:
    """Find the Go SessionVars field / getter / setter names associated with a `tidb_opt_*` sysvar."""
    vardef_dir = SRC / "pkg" / "sessionctx" / "vardef"
    cname = ""
    for p in sorted(vardef_dir.glob("*.go")):
        m = re.search(rf'(\w+)\s*=\s*"{re.escape(var_name)}"', p.read_text(errors="replace"))
        if m:
            cname = m.group(1)
            break
    if not cname:
        return []
    sysvar = (SRC / "pkg" / "sessionctx" / "variable" / "sysvar.go").read_text(errors="replace")
    m_idx = re.search(rf"Name:\s*vardef\.{re.escape(cname)}\b", sysvar)
    if not m_idx:
        return [cname]
    start = sysvar.rfind("\n\t{", 0, m_idx.start())
    start = sysvar.rfind("{", 0, m_idx.start()) if start == -1 else start + 2
    depth, end = 0, start
    for i in range(start, len(sysvar)):
        if sysvar[i] == "{":
            depth += 1
        elif sysvar[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    blk = sysvar[start:end]
    tokens: list[str] = []
    m_set = re.search(r"SetSession:\s*func\([^)]*\)\s*error\s*\{(.*)", blk, re.S)
    if m_set:
        body = m_set.group(1)
        tokens += [t for t in re.findall(r"(?:s|vars)\.(\w+)\s*=", body) if t != "StmtCtx"]
        for sm in re.findall(r"(?:s|vars)\.(Set\w+)\(", body):
            base = sm[3:]
            tokens += [base, "Get" + base, "Allow" + base, "Enable" + base]
    if var_name == "tidb_opt_partial_ordered_index_for_topn":
        tokens.append("IsPartialOrderedIndexForTopNEnabled")
    return list(dict.fromkeys(tokens))


def function_slice(rel: str, funcs: list[str]) -> list[str]:
    """Return lines for the named functions in `rel` (or the whole file if small/unspecified)."""
    path = SRC / rel
    if not path.exists():
        return []
    lines = path.read_text(errors="replace").splitlines()
    if rel not in SHARED_FILES or not funcs:
        return lines
    out: list[str] = []
    for fn in funcs:
        pat = re.compile(rf"^func\s+(?:\([^)]+\)\s*)?{re.escape(fn)}\s*\(")
        for i, ln in enumerate(lines):
            if pat.match(ln):
                end = i + 1
                while end < len(lines) and not re.match(r"^func\s", lines[end]):
                    end += 1
                out.extend(lines[i:end])
                break
    return out or lines


def var_tests(var_name: str, limit: int = 12) -> list[str]:
    out = git("grep", "-l", var_name, "--", "pkg/planner", "tests").splitlines()
    # Prefer Go unit/casetests and .test files over huge generated .json/.result dumps
    ranked = sorted(out, key=lambda f: (f.endswith((".json", ".result")), f))
    return ranked[:limit]


def variable_commits(var_name: str, tokens: list[str], code_files: list[str], test_files: list[str], since: str) -> list[tuple[str, str]]:
    seen: dict[str, str] = {}
    small_tests = [f for f in test_files if not f.endswith((".json", ".result"))]
    if small_tests:
        for ln in git("log", "--format=%h %s", f"--since={since}", f"-S{var_name}", "--", *small_tests).splitlines():
            if " " in ln:
                h, s = ln.split(" ", 1)
                seen.setdefault(h, s)
    for tok in tokens:
        for ln in git("log", "--format=%h %s", f"--since={since}", f"-S{tok}", "--", *code_files).splitlines():
            if " " in ln:
                h, s = ln.split(" ", 1)
                seen.setdefault(h, s)
    dedicated = [f for f in code_files if f not in SHARED_FILES]
    if dedicated:
        for ln in git("log", "--format=%h %s", f"--since={since}", "--", *dedicated).splitlines():
            if " " in ln:
                h, s = ln.split(" ", 1)
                seen.setdefault(h, s)
    return list(seen.items())


def card(row: dict, since: str) -> dict | None:
    name = row["variable"].strip()
    off_value = row["off_value"].strip()
    default_value = row["default_value"].strip()
    refs = [x.strip() for x in row["planner_code"].split(";") if x.strip()]
    files: list[str] = []
    funcs_by_file: dict[str, list[str]] = {}
    for ref in refs:
        rel, _, fn = ref.partition(":")
        if (SRC / rel).exists():
            if rel not in files:
                files.append(rel)
            if fn:
                funcs_by_file.setdefault(rel, [])
                if fn not in funcs_by_file[rel]:
                    funcs_by_file[rel].append(fn)
    if not files:
        return None
    primary = files[0]
    tokens = session_tokens(name)
    tests_ref = var_tests(name)
    log = variable_commits(name, tokens, files, tests_ref, since)
    fixes = [(h, s) for h, s in log if tidb_cards.FIXY.search(s) and not s.lower().startswith(("merge", "*: update", "go.mod"))]

    pre_lines = function_slice(primary, funcs_by_file.get(primary, []))
    pre = tidb_cards.preconditions(pre_lines)
    sites: list[str] = []
    for f in files:
        flines = function_slice(f, funcs_by_file.get(f, []))
        sites.extend(f"{Path(f).name}:{x}" for x in tidb_cards.constant_sites(flines, 12))
    sites = sites[:30]

    ftests = tidb_cards.fix_tests([h for h, _ in fixes])
    for t in tests_ref:
        if t not in ftests and len(ftests) < 10:
            ftests.append(t)

    primary_lines = (SRC / primary).read_text(errors="replace").splitlines()
    return {
        "name": name,
        "file": primary,
        "code_files": files,
        "funcs_by_file": funcs_by_file,
        "kind": "session optimizer variable",
        "switch": name,
        "default": default_value,
        "off_value": off_value,
        "known_issue": row.get("known_issue", "").strip(),
        "target": {"setting": name, "off_value": off_value},
        "markers": [],
        "commits": len(log),
        "fix_commits": len(fixes),
        "score": tidb_cards.score(len(log), len(fixes), len(sites)),
        "fix_subjects": [s[:140] for _, s in fixes[:10]],
        "fix_tests": ftests,
        "preconditions": pre,
        "constant_sites": sites,
        "lines": len(primary_lines),
    }


def render(c: dict) -> str:
    fn_summary = ", ".join(f"{Path(f).name}:{','.join(fns)}" for f, fns in c["funcs_by_file"].items() if fns)
    L = [
        f"# Target: TiDB optimizer variable `{c['name']}` ({c['kind']}, default `{c['default']}`, {c['file']}, {c['lines']} lines)",
        "",
        "* engine: TiDB master nightly (MySQL dialect). Set `META['engine'] = 'tidb'`.",
        f"* switch to flip this variable: `SET SESSION {c['name']} = {c['off_value']}` (the harness does this for you)",
        f"* generator target: `{json.dumps(c['target'])}`: reach is measured per variable (the plan changes when only this variable is flipped)",
        f"* code: {', '.join('`' + f + '`' for f in c['code_files'])}" + (f" ({fn_summary})" if fn_summary else ""),
        f"* churn since the cut-off: {c['commits']} commits, {c['fix_commits']} look like fixes",
        f"* read the source yourself: `$FUZZ_WORK/engines/tidb-src/{c['file']}`",
    ]
    if c["known_issue"]:
        L.append(f"* known issue already filed / tracked: `{c['known_issue']}` (do not aim at this exact shape; probe neighbours)")
    L.append("")
    if c["fix_subjects"]:
        L += ["## Recent fixes (each fixed ONE reported case; look for the neighbours it did not cover)", ""] + [f"* {s}" for s in c["fix_subjects"]] + [""]
    if c["fix_tests"]:
        L += ["## Tests those fixes added or changed (see which types/operators/edges they cover, then test the others)", ""] + [f"* `{t}`" for t in c["fix_tests"]] + [""]
    L += ["## Preconditions: early exits (the rewrite only happens when none of these fire)", "", "```"] + c["preconditions"] + ["```", ""]
    if c["constant_sites"]:
        L += ["## Where it builds, evaluates or converts values: check each for the edges of its type", "", "```"] + c["constant_sites"] + ["```", ""]
    return "\n".join(L)[:9000]


def build(since: str, top: int, include_failed: bool = False) -> list[dict]:
    head = git("log", "-1", "--format=%h %cd").strip()
    rows = load_inventory(include_failed=include_failed)
    cards = [c for c in (card(r, since) for r in rows) if c]
    cards.sort(key=lambda c: (-c["score"], -c["fix_commits"], -len(c["constant_sites"]), c["name"]))
    cards = cards[:top]
    OUT.mkdir(parents=True, exist_ok=True)
    keep_names = {c["name"] for c in cards}
    for old_md in OUT.glob("*.md"):
        if old_md.stem not in keep_names:
            old_md.unlink()
    for c in cards:
        (OUT / f"{c['name']}.md").write_text(render(c))
    (OUT / "index.json").write_text(json.dumps(
        [{k: c[k] for k in ("name", "file", "code_files", "kind", "switch", "target", "score", "commits", "fix_commits")}
         | {"engine": "tidb", "source_commit": head} for c in cards],
        indent=1,
    ))
    return cards


CHECK_CASES: dict[str, tuple[list[str], str]] = {
    "tidb_opt_advanced_join_hint": (
        ["CREATE TABLE t(a INT, b INT, c INT, KEY(a), KEY(c))", "INSERT INTO t VALUES (1,2,3),(2,3,1)"],
        "SELECT /*+ MERGE_JOIN(t1) */ t1.a, t1.b FROM t t1, (SELECT /*+ INL_JOIN(t3) */ t2.a FROM t t2, t t3 WHERE t2.a = t3.c) s WHERE t1.a = s.a",
    ),
    "tidb_opt_agg_push_down": (
        ["CREATE TABLE t1(a INT, b INT)", "CREATE TABLE t2(a INT, b INT)", "INSERT INTO t1 VALUES (1,10),(1,20),(2,30)", "INSERT INTO t2 VALUES (1,1),(2,2)"],
        "SELECT /*+ AGG_TO_COP() */ t1.a, SUM(t1.b) FROM t1 JOIN t2 ON t1.a = t2.a GROUP BY t1.a",
    ),
    "tidb_opt_always_keep_join_key": (
        ["CREATE TABLE t1(a INT, b INT, c INT)", "CREATE TABLE t2(a INT, b INT, c INT)"],
        "SELECT 1 FROM t1 LEFT JOIN t2 ON t1.a=t2.a WHERE t1.a=1",
    ),
    "tidb_opt_broadcast_cartesian_join": (
        ["CREATE TABLE t1(a INT)", "CREATE TABLE t2(a INT)"],
        "SELECT * FROM t1, t2",
    ),
    "tidb_opt_derive_topn": (
        ["CREATE TABLE t(a INT, b INT, PRIMARY KEY(b, a))", "INSERT INTO t VALUES (1,1),(2,1),(3,2),(4,2),(5,2)"],
        "SELECT * FROM (SELECT a, b, ROW_NUMBER() OVER (ORDER BY a) AS rn FROM t) dt WHERE rn <= 3",
    ),
    "tidb_opt_distinct_agg_push_down": (
        ["CREATE TABLE t(a INT, b INT)", "INSERT INTO t VALUES (1,1),(1,2),(2,3)"],
        "SELECT COUNT(DISTINCT a) FROM t",
    ),
    "tidb_opt_enable_advanced_join_reorder": (
        [
            "CREATE TABLE t1(a INT, b INT)",
            "CREATE TABLE t2(a INT, b INT)",
            "CREATE TABLE t3(a INT, b INT)",
            "INSERT INTO t1 VALUES " + ",".join(f"({i},{i})" for i in range(1, 501)),
            "INSERT INTO t2 VALUES " + ",".join(f"({i},{i})" for i in range(1, 51)),
            "INSERT INTO t3 VALUES (1,1)",
            "ANALYZE TABLE t1, t2, t3",
        ],
        "SELECT /*+ leading(t3, t1, t2) */ * FROM t1 LEFT JOIN t2 ON t1.a = t2.a RIGHT JOIN t3 ON t1.a = t3.a",
    ),
    "tidb_opt_enable_alternative_logical_plans": (
        [
            "CREATE TABLE alt_pick_t1(a INT, b INT)",
            "CREATE TABLE alt_pick_t2(a INT, b INT, KEY idx_a(a))",
            "CREATE TABLE alt_pick_t3(a INT, b INT, KEY idx_a(a))",
            "INSERT INTO alt_pick_t1 VALUES (1, 10), (2, 20)",
            "INSERT INTO alt_pick_t2 VALUES " + ",".join(f"({i%100},{i})" for i in range(200)),
            "INSERT INTO alt_pick_t3 VALUES " + ",".join(f"({i%100},{i})" for i in range(200)),
            "ANALYZE TABLE alt_pick_t1, alt_pick_t2, alt_pick_t3",
        ],
        "SELECT alt_pick_t1.a, (SELECT COUNT(*) FROM alt_pick_t2 JOIN alt_pick_t3 ON alt_pick_t2.a = alt_pick_t3.a WHERE alt_pick_t2.a = alt_pick_t1.a) FROM alt_pick_t1",
    ),
    "tidb_opt_enable_hash_join": (
        ["CREATE TABLE t1(a INT, b INT, KEY(a))", "CREATE TABLE t2(a INT, b INT, KEY(a))"],
        "SELECT * FROM t1, t2 WHERE t1.a = t2.a",
    ),
    "tidb_opt_enable_late_materialization": (
        ["CREATE TABLE t(a INT, b INT)"],
        "SELECT a FROM t WHERE b > 1",
    ),
    "tidb_opt_enable_mpp_shared_cte_execution": (
        ["CREATE TABLE t(a INT)", "INSERT INTO t VALUES (1),(2)"],
        "WITH cte AS (SELECT a FROM t) SELECT * FROM cte c1 JOIN cte c2 ON c1.a = c2.a",
    ),
    "tidb_opt_enable_no_decorrelate_in_select": (
        ["CREATE TABLE t1(a INT, b INT)", "CREATE TABLE t2_uk(a INT, b INT, UNIQUE KEY(a))"],
        "SELECT t1a.a, IF(EXISTS(SELECT 1 FROM t2_uk t2b WHERE t2b.a = t1a.a), 1, 0) AS founda FROM t1 t1a LEFT JOIN t2_uk t2 ON t1a.a = t2.a",
    ),
    "tidb_opt_enable_semi_join_rewrite": (
        ["CREATE TABLE t1(a INT)", "CREATE TABLE t2(a VARCHAR(10))"],
        "SELECT * FROM t1 WHERE EXISTS(SELECT 1 FROM t2 WHERE t1.a = t2.a)",
    ),
    "tidb_opt_enable_three_stage_multi_distinct_agg": (
        ["CREATE TABLE t(a INT, b INT)", "INSERT INTO t VALUES (1,2),(3,4)"],
        "SELECT COUNT(DISTINCT a), COUNT(DISTINCT b) FROM t",
    ),
    "tidb_opt_force_inline_cte": (
        ["CREATE TABLE t(a INT)", "INSERT INTO t VALUES (1),(2)"],
        "WITH cte AS (SELECT a FROM t) SELECT * FROM cte c1 JOIN cte c2 ON c1.a = c2.a",
    ),
    "tidb_opt_insubq_to_join_and_agg": (
        ["CREATE TABLE t1(c1 INT)", "CREATE TABLE t2(c1 INT)", "INSERT INTO t1 VALUES (3),(2)", "INSERT INTO t2 VALUES (1),(2)"],
        "SELECT * FROM t1 WHERE c1 IN (SELECT c1 FROM t2)",
    ),
    "tidb_opt_join_reorder_through_proj": (
        [
            "CREATE TABLE t1(a INT, b INT, PRIMARY KEY(a), KEY(b))",
            "CREATE TABLE t2(a INT, b INT, PRIMARY KEY(a), KEY(b))",
            "CREATE TABLE t3(a INT, b INT, PRIMARY KEY(a), KEY(b))",
            "INSERT INTO t1 VALUES (1,10),(2,20),(3,30),(4,200)",
            "INSERT INTO t2 VALUES (1,100),(2,200),(3,300)",
            "INSERT INTO t3 VALUES (1,1000),(2,2000),(3,3000)",
        ],
        "SELECT t1.a, dt.doubled_b, dt.shifted_b FROM t1, (SELECT t2.a AS a2, t2.b * 2 AS doubled_b, t3.b + 100 AS shifted_b FROM t2 JOIN t3 ON t2.a = t3.a) dt WHERE t1.a = dt.a2",
    ),
    "tidb_opt_join_reorder_through_sel": (
        [
            "CREATE TABLE t1(id INT NOT NULL PRIMARY KEY, name VARCHAR(100))",
            "CREATE TABLE t2(id INT NOT NULL PRIMARY KEY, name VARCHAR(100))",
            "CREATE TABLE t3(id INT NOT NULL PRIMARY KEY, name VARCHAR(100))",
            "CREATE TABLE t4(id INT NOT NULL PRIMARY KEY, name VARCHAR(100))",
        ],
        "SELECT /*+ leading(t1, t2) */ * FROM t1 INNER JOIN t3 ON t1.id=t3.id LEFT JOIN t4 ON t4.id=t3.id JOIN t2 ON t1.id=t2.id WHERE t3.name LIKE 'test3' OR t4.name LIKE 'test4'",
    ),
    "tidb_opt_mpp_outer_join_fixed_build_side": (
        ["CREATE TABLE a(id INT)", "CREATE TABLE b(id INT)"],
        "SELECT * FROM a LEFT JOIN b ON a.id = b.id",
    ),
    "tidb_opt_partial_ordered_index_for_topn": (
        ["CREATE TABLE t_varchar(id INT PRIMARY KEY AUTO_INCREMENT, name VARCHAR(255), data VARCHAR(100), INDEX idx_name_prefix(name(10)))",
         "INSERT INTO t_varchar(name, data) VALUES ('apple','fruit'),('banana','fruit'),('cherry','fruit')"],
        "SELECT /*+ use_index(t_varchar, idx_name_prefix) */ * FROM t_varchar ORDER BY name LIMIT 2",
    ),
    "tidb_opt_prefer_range_scan": (
        ["CREATE TABLE t(a INT, b INT, c INT, INDEX idx_a_b(a, b))"],
        "SELECT * FROM t WHERE " + " OR ".join(f"a = {i}" for i in range(1, 60, 2)),
    ),
    "tidb_opt_prefix_index_single_scan": (
        ["CREATE TABLE t2(a INT, b VARCHAR(10), INDEX idx(b(5)))", "INSERT INTO t2 VALUES (1, 'aaaaaa'), (2, 'bb    '), (3, ''), (4, NULL)"],
        "SELECT COUNT(1) FROM t2 USE INDEX(idx) WHERE b IS NULL",
    ),
    "tidb_opt_projection_push_down": (
        ["CREATE TABLE t(j JSON)", """INSERT INTO t VALUES ('{"a": 1}'), ('{"a": 2}')"""],
        "SELECT JSON_EXTRACT(j, '$.a') FROM t",
    ),
    "tidb_opt_skew_distinct_agg": (
        ["CREATE TABLE t(a INT, b INT, c INT, d DATE)", "INSERT INTO t VALUES (1,4,5,'2019-06-01'),(2,NULL,1,'2019-07-01'),(3,4,5,'2019-08-01')"],
        "SELECT DATE_FORMAT(d,'%Y') AS df, SUM(a), COUNT(b), COUNT(DISTINCT c) FROM t GROUP BY DATE_FORMAT(d,'%Y')",
    ),
    "tidb_opt_three_stage_distinct_agg": (
        ["CREATE TABLE t(a INT)", "INSERT INTO t VALUES (1),(2)"],
        "SELECT COUNT(DISTINCT a) FROM t",
    ),
    "tidb_opt_use_invisible_indexes": (
        ["CREATE TABLE t1(a INT, KEY(a) INVISIBLE)", "INSERT INTO t1 VALUES (1),(2),(3),(4),(5)"],
        "SELECT a FROM t1",
    ),
}


def check_switches(update_csv: bool = False) -> list[dict]:
    """Verify each inventory variable on a running TiDB: SET SESSION succeeds and EXPLAIN FORMAT='brief' changes."""
    import pymysql

    with open(INVENTORY, newline="") as fh:
        rows = list(csv.DictReader(fh))
        fieldnames = list(rows[0].keys()) if rows else []

    conn = pymysql.connect(**mysqlfam.CONN["tidb"], autocommit=True, connect_timeout=15)
    cur = conn.cursor()
    results: list[dict] = []
    for r in rows:
        var = r["variable"].strip()
        off_val = r["off_value"].strip()
        setup, query = CHECK_CASES[var]
        db = f"chk_{var}"
        set_ok, plan_changed, err = False, False, ""
        try:
            cur.execute(f"DROP DATABASE IF EXISTS {db}")
            cur.execute(f"CREATE DATABASE {db}")
            cur.execute(f"USE {db}")
            for st in setup:
                cur.execute(st)
            cur.execute(f"SET SESSION {var} = DEFAULT")
            cur.execute(f"EXPLAIN FORMAT='brief' {query}")
            plan_def = "\n".join("\t".join(str(x) for x in row) for row in cur.fetchall())
            val_sql = off_val if off_val.isdigit() else f"'{off_val}'"
            cur.execute(f"SET SESSION {var} = {val_sql}")
            set_ok = True
            cur.execute(f"EXPLAIN FORMAT='brief' {query}")
            plan_off = "\n".join("\t".join(str(x) for x in row) for row in cur.fetchall())
            plan_changed = plan_def != plan_off
        except Exception as exc:  # noqa: BLE001
            err = str(exc)
        finally:
            try:
                cur.execute(f"SET SESSION {var} = DEFAULT")
                cur.execute(f"DROP DATABASE IF EXISTS {db}")
            except Exception:  # noqa: BLE001
                pass
        status = "pass" if (set_ok and plan_changed) else "fail"
        r["check_status"] = status
        results.append({"variable": var, "set_ok": set_ok, "plan_changed": plan_changed, "status": status, "error": err})
        print(f"{status:4} {var:46} set_ok={set_ok} plan_changed={plan_changed}" + (f" err={err}" if err else ""))

    if update_csv and rows:
        with open(INVENTORY, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "check", "show"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--since", default="2025-01-01")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--include-failed", action="store_true")
    ap.add_argument("--update-csv", action="store_true")
    a = ap.parse_args()
    if a.cmd == "build":
        cards = build(a.since, a.top, include_failed=a.include_failed)
        for c in cards:
            print(f"{c['score']:4} {c['name']:46} commits={c['commits']:3} fixes={c['fix_commits']:3} value_sites={len(c['constant_sites']):3} files={len(c['code_files'])}")
        print(f"{len(cards)} cards -> {OUT}")
    elif a.cmd == "check":
        res = check_switches(update_csv=a.update_csv)
        passed = sum(1 for r in res if r["status"] == "pass")
        print(f"{passed}/{len(res)} passed")
    else:
        if not a.name:
            ap.error("show requires a card name")
        print((OUT / f"{a.name}.md").read_text())


if __name__ == "__main__":
    main()

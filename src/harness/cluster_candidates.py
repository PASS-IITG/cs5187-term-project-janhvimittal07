"""Group a hunt's candidates by root cause, shrink them, and look for an upstream report (TiDB / MySQL engines).

    SLDF_ENGINE=tidb python harness/cluster_candidates.py --run tidb2            # writes CLUSTERS.md + clusters.json in the run dir

Why: one bug usually shows up as many candidates (2026-12-02: 21 hits were #71545, 8 were #73638, 11 were #73914), and
checking them by hand in a chat costs far more than one call to a cheaper model.
Steps:
  1. collect candidate_new / sibling hits from triage/*/triage.jsonl; re-check them against the CURRENT registry
  2. pre-group without an LLM: rule switch + hit kind + the compared query with literals stripped
  3. shrink one representative per group (setup statements, then INSERT rows; myproto_triage.reduce), re-verified on the engine
  4. upstream: issues naming the rule, plus recent open bug reports (TiDB: GitHub; MySQL publishes no searchable tracker here)
  5. ONE LLM call (default Sonnet): merge groups that share a cause, state the cause, maybe a shorter repro, match an issue
  6. every repro the LLM proposes is replayed; it is used only if the engine still shows the bug with it
Nothing is filed and the registry is not edited: CLUSTERS.md carries a *proposed* registry entry for a person to check.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runner  # noqa: E402
from engines import myproto_triage as T  # noqa: E402

ENG = T.ENG
REPO = {"tidb": "pingcap/tidb"}.get(ENG)


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def rule_of(t: dict) -> str:
    pre = t.get("found_under") or []
    return ",".join(p.split(":", 1)[1].strip().rstrip(";") for p in pre if p.startswith(T.mysqlfam.BLACKLIST)) or "; ".join(pre) or "default"


def last_query(script: str) -> str:
    return [s for s in re.split(r";\s*\n", script.strip()) if s.strip()][-1]


FEATURES = {"left join": r"\bleft\s+(outer\s+)?join", "right join": r"\bright\s+(outer\s+)?join", "inner join": r"\binner\s+join|(?<!left )(?<!right )(?<!outer )(?<!cross )(?<!left outer )\bjoin\b",
            "cross join": r"\bcross\s+join|\bstraight_join", "is null": r"\bis\s+null", "is not null": r"\bis\s+not\s+null",
            "collate": r"\bcollate\b", "limit": r"\blimit\b", "group by": r"\bgroup\s+by", "having": r"\bhaving\b",
            "rollup": r"\bwith\s+rollup", "distinct": r"\bdistinct\b", "union": r"\bunion\b", "exists": r"\bexists\s*\(",
            "in (subquery)": r"\bin\s*\(\s*select", "subquery": r"\(\s*select", "cte": r"^\s*with\b", "window": r"\bover\s*\(",
            "if/case": r"\bif\s*\(|\bcase\b|\bnullif\s*\(", "div/mod": r"\bdiv\b|\bmod\b|%", "division": r"[\w)]\s*/\s*[\w(]",
            "decimal": r"\bdecimal\b", "json": r"\bjson", "cast": r"\bcast\s*\(", "aggregate": r"\b(count|sum|max|min|avg)\s*\(",
            "unique key": r"\bunique\b", "trailing space": r"'[^']*[^' ] +'"}


def shape(script: str) -> str:
    """Coarse: which features the compared query (and, for keys/types, the setup) uses. Exact text differs in every case."""
    q, whole = last_query(script).lower(), script.lower()
    setup_only = ("decimal", "json", "unique key", "trailing space")
    return ",".join(k for k, rx in FEATURES.items() if re.search(rx, whole if k in setup_only else q))


def collect(run_dir: Path) -> list[dict]:
    out, seen = [], set()
    for f in sorted(glob.glob(str(run_dir / "triage" / "*" / "triage.jsonl"))):
        for line in open(f):
            t = json.loads(line)
            if t.get("cls") not in ("candidate_new", "sibling") or not t.get("minimized") or t.get("id") in seen:
                continue
            seen.add(t.get("id"))
            pre, _ = T.split_script(t["minimized"])
            t["registry_now"] = T.registry(t["minimized"], pre, t.get("message", ""))
            t["rule"] = rule_of(t)
            out.append(t)
    return out


def pregroup(cands: list[dict], ignore_registry: bool = False) -> list[dict]:
    groups: dict[tuple, dict] = {}
    for t in cands:
        if not ignore_registry and any(r["relation"] == "rediscovery" for r in t["registry_now"]):
            key = ("known", t["registry_now"][0]["issue"])
        else:
            key = (t["rule"], t["kind"], shape(t["minimized"]))
        g = groups.setdefault(key, {"key": key, "members": []})
        g["members"].append(t)
    out = sorted(groups.values(), key=lambda g: -len(g["members"]))
    for i, g in enumerate(out):
        g["id"] = f"g{i + 1}"
        g["rep"] = min(g["members"], key=lambda t: len(t["minimized"]))
    return out


def shrink(g: dict) -> None:
    t = g["rep"]
    pre, stmts = T.split_script(t["minimized"])
    want = t.get("verdict") or "wrong_result"
    hit = {"kind": t["kind"]}
    if t["kind"] in ("tlp_diff", "norec_diff"):          # oracle variants are not stored with the triage record: keep as is
        g["repro"], g["verified"] = t["minimized"], "as triaged"
        return
    v = T.verdict(hit, pre, stmts)[0]
    if v != want:
        g["repro"], g["verified"] = t["minimized"], f"no longer reproduces ({v})"
        return
    body = T.reduce(hit, pre, stmts, want)
    g["repro"], g["verified"] = ";\n".join(pre + body) + ";", want


def gh(args: list[str]) -> list[dict]:
    try:
        p = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=60)
        return json.loads(p.stdout or "[]")
    except Exception:                                                            # noqa: BLE001
        return []


def upstream(rules: set[str], days: int) -> list[dict]:
    if not REPO:
        return []
    found: dict[int, dict] = {}
    fields = "number,title,state,body,createdAt"
    for r in sorted(rules):
        for term in {r, r.replace("_", " ")}:
            for i in gh(["search", "issues", term, "--repo", REPO, "--limit", "15", "--json", fields]):
                found[i["number"]] = i
            time.sleep(2)                                                       # search API: 30 requests/min
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    for i in gh(["issue", "list", "--repo", REPO, "--label", "type/bug", "--state", "all", "--limit", "200",
                 "--search", f"created:>={since}", "--json", fields]):
        found[i["number"]] = i
    return [{"n": i["number"], "state": i["state"], "created": i["createdAt"][:10], "title": i["title"],
             "body": re.sub(r"\s+", " ", i.get("body") or "")[:500]} for i in found.values()]


PROMPT = """You are triaging automated fuzzing results for the {engine} database (MySQL protocol). Each group below is one or
more test cases where a query gives a different result with the named optimizer rule switched off (or an oracle failed).
The repro is already verified on the engine and shrunk. The first line `-- tidb rule_blacklist: X` means "run with rule X
disabled"; the bug is the DEFAULT plan, which differs from that.

Tasks:
1. Merge groups that most likely share ONE root cause (same rule, same wrong transformation). Keep groups apart when the
   trigger differs (e.g. DECIMAL division vs CAST(decimal AS CHAR) are two bugs even under the same rule): hiding a
   second bug is worse than a duplicate. When unsure, do not merge.
2. For each merged cluster, state the likely cause in one sentence (what the optimizer does wrong).
3. Optionally write a SHORTER repro (fewer rows/columns/clauses) that should still show the bug: keep the same first
   configuration line. It will be run on the engine and discarded if it does not reproduce.
4. Match it against the upstream issues listed below: give an issue number only if the issue describes the same
   wrong transformation (same rule and trigger), else null. "related" for the same rule but a different trigger.
5. Propose a registry entry: script_regex_all = regexes that ALL must match a repro of THIS cause (include the trigger,
   e.g. the specific function or the UNIQUE key, not only the join shape). Never use table or column names or aliases
   (t1, x.nb, d.s): other generators name things differently. Use SQL keywords, functions, types and literal shapes.

Answer with ONLY a JSON object:
{{"clusters": [{{"groups": ["g1", "g4"], "cause": "...", "repro": "full SQL script or null", "issue": 12345 or null,
  "related": [numbers], "confidence": "high|medium|low", "script_regex_all": ["(?i)..."]}}]}}
Every group id must appear in exactly one cluster.

## Groups
{groups}

## Upstream issues (number, state, created, title, start of body)
{issues}
"""


def ask(groups: list[dict], issues: list[dict], model: str, timeout: int, run_dir: Path) -> dict:
    gtext = "\n\n".join(f"### {g['id']} ({len(g['members'])} hits; rule {g['rep']['rule']}; kind {g['rep']['kind']})\n"
                        f"detail: {g['rep'].get('detail', '')[:200]}\n```sql\n{g['repro']}\n```" for g in groups)
    itext = "\n".join(f"#{i['n']} {i['state']} {i['created']} {i['title']} :: {i['body'][:300]}" for i in issues) or "(none)"
    prompt = PROMPT.format(engine=ENG, groups=gtext, issues=itext)
    (run_dir / "cluster_prompt.md").write_text(prompt)
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--no-session-persistence", "--strict-mcp-config",
           "--disallowedTools", "Bash", "Edit", "Write", "WebFetch", "WebSearch", "NotebookEdit", "Read", "Grep", "Glob"]
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=run_dir, env=env)
    import hunt_loop                                                            # same JSON parsing and cost record as the hunt
    text, usage = hunt_loop.cli_result(p.stdout)
    (run_dir / "cluster_answer.md").write_text(text + p.stderr)
    if usage.get("cost_usd") is not None:
        with open(run_dir / "costs.jsonl", "a") as fh:
            fh.write(json.dumps({"call": "cluster", "model": model, **usage}) + "\n")
    if p.returncode != 0 or usage.get("is_error"):
        raise RuntimeError(f"claude exited {p.returncode}: {text.strip()[-200:]}")
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0))


def check_repro(sql: str, kind: str) -> str:
    pre, stmts = T.split_script(sql.strip().rstrip(";") + ";")
    return T.verdict({"kind": kind}, pre, stmts)[0] if stmts else "empty"


def _match(rx: list[str], s: str) -> bool:
    return all(re.search(r, re.sub(r"\s+", " ", s).lower()) for r in rx)


def regex_ok(rx: list[str], scripts: list[str], others: list[str] = ()) -> str:
    """Members matched, plus warnings: identifiers in the regex (overfit to one generator), matches in OTHER clusters (too broad)."""
    try:
        hits = sum(_match(rx, s) for s in scripts)
        broad = sum(_match(rx, s) for s in others)
    except re.error as e:
        return f"invalid regex: {e}"
    warn = []
    if any(re.search(r"\b[a-z_]\w*\\?\.[a-z_]\w*", r, re.I) for r in rx):
        warn.append("names a table/column: overfit")
    if broad:
        warn.append(f"ALSO matches {broad} hits of other clusters: too broad")
    return f"matches {hits}/{len(scripts)} member repros" + (" - WARNING " + "; ".join(warn) if warn else "")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--days", type=int, default=60, help="also list open+closed bug reports created in the last N days")
    ap.add_argument("--no-llm", action="store_true", help="steps 1-4 only (no LLM call)")
    ap.add_argument("--no-shrink", action="store_true")
    ap.add_argument("--ignore-registry", action="store_true", help="treat registry rediscoveries as unknown (to test the clustering)")
    a = ap.parse_args()
    run_dir = runner.WORK / "results" / ENG / "hunt" / a.run
    cands = collect(run_dir)
    groups = pregroup(cands, a.ignore_registry)
    known = [g for g in groups if g["key"][0] == "known"]
    todo = [g for g in groups if g["key"][0] != "known"]
    log(f"{len(cands)} candidates -> {len(groups)} groups ({len(known)} now known by the registry)")
    for g in todo:                                       # shrinking (slow: engine replays) happens per CLUSTER, after the LLM
        g["repro"], g["verified"] = g["rep"]["minimized"], "as triaged"
        log(f"{g['id']}: {len(g['members'])} hits, {g['key'][2]}")
    live = todo
    issues = upstream({g["rep"]["rule"] for g in live}, a.days)
    log(f"{len(issues)} upstream issues collected")
    clusters, llm_calls = [], 0
    if live and not a.no_llm:
        llm_calls = 1
        ans = ask(live, issues, a.model, a.timeout, run_dir)
        by_id = {g["id"]: g for g in live}
        used = set()
        for c in ans.get("clusters", []):
            gs = [by_id[x] for x in c.get("groups", []) if x in by_id and x not in used]
            if not gs:
                continue
            used |= {g["id"] for g in gs}
            best = min(gs, key=lambda g: len(g["repro"]))
            if not a.no_shrink:
                shrink(best)
            repro, note = best["repro"], f"harness ({best['verified']})"
            if c.get("repro"):
                v = check_repro(c["repro"], best["rep"]["kind"])
                if v in ("wrong_result", "reproduces") and len(c["repro"]) < len(repro):
                    repro, note = c["repro"].strip(), f"LLM repro, verified ({v})"
                else:
                    note = f"LLM repro rejected ({v}); harness repro kept"
            c.update(members=[g["id"] for g in gs], hits=sum(len(g["members"]) for g in gs), repro_final=repro, repro_note=note,
                     rule=best["rep"]["rule"], kind=best["rep"]["kind"],
                     regex_check=regex_ok(c.get("script_regex_all") or [], [m["minimized"] for g in gs for m in g["members"]],
                                          [m["minimized"] for g in live if g not in gs for m in g["members"]]))
            clusters.append(c)
        for g in live:                                                          # a group the LLM left out stays its own cluster
            if g["id"] not in used:
                if not a.no_shrink:
                    shrink(g)
                clusters.append({"members": [g["id"]], "hits": len(g["members"]), "cause": "(not clustered by the LLM)", "issue": None,
                                 "repro_final": g["repro"], "repro_note": f"harness ({g['verified']})", "rule": g["rep"]["rule"], "kind": g["rep"]["kind"]})
    else:
        clusters = [{"members": [g["id"]], "hits": len(g["members"]), "cause": "(no LLM)", "issue": None, "repro_final": g["repro"],
                     "repro_note": g["verified"], "rule": g["rep"]["rule"], "kind": g["rep"]["kind"]} for g in live]
    report = {"run": a.run, "engine": ENG, "candidates": len(cands), "llm_calls": llm_calls, "model": a.model,
              "known": [{"issue": g["key"][1], "hits": len(g["members"])} for g in known],
              "stale": [{"group": g["id"], "hits": len(g["members"]), "why": g["verified"]} for g in todo if g["verified"].startswith("no longer")],
              "clusters": clusters}
    (run_dir / "clusters.json").write_text(json.dumps(report, indent=1))
    md = [f"# Clusters for {a.run} ({ENG})", "", f"{len(cands)} candidates; {llm_calls} LLM call(s) ({a.model}). "
          "Nothing was filed and the registry was not edited.", ""]
    for k in report["known"]:
        md.append(f"* known by the registry now: #{k['issue']} ({k['hits']} hits)")
    for s in report["stale"]:
        md.append(f"* {s['group']} ({s['hits']} hits): {s['why']}")
    for i, c in enumerate(clusters, 1):
        iss = f"#{c['issue']}" if c.get("issue") else "no upstream match"
        md += ["", f"## C{i}: {c['hits']} hits, rule {c['rule']}, {iss} ({c.get('confidence', '?')})", "", f"{c.get('cause')}", "",
               f"groups {', '.join(c['members'])}; related {c.get('related') or '-'}; repro: {c['repro_note']}", "",
               "```sql", c["repro_final"].strip(), "```"]
        if c.get("script_regex_all"):
            md += ["", f"proposed registry `script_regex_all`: `{json.dumps(c['script_regex_all'])}` ({c.get('regex_check')})"]
    (run_dir / "CLUSTERS.md").write_text("\n".join(md) + "\n")
    for i, c in enumerate(clusters, 1):
        print(f"C{i}: {c['hits']:3d} hits  {c['rule'][:28]:28s} {('#' + str(c['issue'])) if c.get('issue') else 'new?':8s} {str(c.get('cause'))[:90]}")
    print(f"{run_dir / 'CLUSTERS.md'}  (LLM calls: {llm_calls})")


if __name__ == "__main__":
    main()

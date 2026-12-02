"""Triage of TiDB / MySQL hits (counterpart of engines/pg_triage.py; same steps, MySQL protocol).

For each distinct hit (max_hits, errors first):
  1. replay 3x on a fresh database WITH the configuration it was found in and 3x WITHOUT it (TiDB's blacklist pseudo-line
     is honoured, holding the same per-server lock as the executor); oracle hits replay their own variant queries
  2. verdict: internal/crash every time -> reproduces; a wrong result that differs the same way every time -> wrong_result;
     same rows with and without -> not_reproducible; anything else -> flaky
  3. registry (engines/<engine>_known_issues.json): rediscovery / sibling, then a greedy reduction of the setup
TiDB is fuzzed on its master nightly, so a hit that reproduces is already "on master". MySQL publishes its source only
at releases, so the newest release is the newest public code.  Nothing is searched upstream or filed here.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from engines import mysqlfam

HERE = Path(__file__).resolve().parent
ENG = os.environ.get("SLDF_ENGINE", "tidb").lower()

CHILD = r'''
import json, sys, os, fcntl, pymysql
d = json.load(sys.stdin)
BL = "-- tidb rule_blacklist: "
def run(stmts, pre, tag):
    c = pymysql.connect(autocommit=True, conv={}, **d["conn"]); k = c.cursor()
    db = f"sldf_tri_{tag}_{os.getpid()}"
    rules = [r.strip() for s in pre if s.startswith(BL) for r in s[len(BL):].strip().rstrip(";").split(",") if r.strip()]
    lk = open(d["lockfile"], "a") if rules and d.get("lockfile") else None
    if lk: fcntl.flock(lk, fcntl.LOCK_EX)
    last = None
    try:
        k.execute(f"DROP DATABASE IF EXISTS {db}"); k.execute(f"CREATE DATABASE {db}"); k.execute(f"USE {db}")
        k.execute("SET SESSION max_execution_time = 20000"); k.execute("SET SESSION time_zone = '+00:00'")
        if rules:
            k.execute("DELETE FROM mysql.opt_rule_blacklist")
            for r in rules: k.execute("INSERT INTO mysql.opt_rule_blacklist VALUES (%s)", (r,))
            k.execute("ADMIN RELOAD opt_rule_blacklist")
        for s in [x for x in pre if not x.startswith(BL)]: k.execute(s)
        for s in stmts:
            try:
                k.execute(s); rows = k.fetchall() if k.description else ()
                last = ["ok", sorted(repr(tuple(v.decode() if isinstance(v, bytes) else v for v in r)) for r in rows)]
            except pymysql.err.OperationalError as e:
                if e.args and e.args[0] in (2006, 2013): return ["crash", str(e)[:200]]
                last = ["err", str(e)[:200]]
            except Exception as e:
                m = str(e).lower()
                last = ["internal" if any(x in m for x in ("runtime error", "panic", "nil pointer", "internal error", "index out of range")) else "err", str(e)[:200]]
    finally:
        try:
            if rules:
                k.execute("DELETE FROM mysql.opt_rule_blacklist"); k.execute("ADMIN RELOAD opt_rule_blacklist")
            k.execute(f"DROP DATABASE IF EXISTS {db}")
        except Exception: pass
        if lk: fcntl.flock(lk, fcntl.LOCK_UN); lk.close()
    return last
print(json.dumps([run(d["stmts"], d["pre"], d["tag"]) for _ in range(d.get("times", 1))]))
'''


def _child_input() -> dict:
    return mysqlfam._child_input(ENG)({})


def _run(stmts: list[str], pre: list[str], tag: str, times: int = 3) -> list:
    ci = _child_input()
    try:
        p = subprocess.run([mysqlfam.PY, "-I", "-c", CHILD], input=json.dumps({"stmts": stmts, "pre": pre, "tag": tag, "times": times,
                           "conn": ci["conn"], "lockfile": ci["lockfile"]}), capture_output=True, text=True, timeout=600)
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as e:                                                       # noqa: BLE001
        return [["crash", f"replay failed: {str(e)[:120]}"]]


def split_script(script: str) -> tuple[list[str], list[str]]:
    """(configuration lines, statements): leading switch / SET SESSION lines are the configuration the hit was found in."""
    stmts = [s.strip() for s in re.split(r";\s*\n", script) if s.strip()]
    pre = []
    while stmts and (stmts[0].startswith(mysqlfam.BLACKLIST) or re.match(r"(?i)SET\s+SESSION\s", stmts[0])):
        pre.append(stmts.pop(0).rstrip(";"))
    return pre, [s.rstrip(";") for s in stmts]


def verdict(hit: dict, pre: list[str], stmts: list[str]) -> tuple[str, list]:
    if hit["kind"] in ("tlp_diff", "norec_diff"):
        setup = stmts[:-1]
        res = [_run(setup + [q], [], f"o{i}", 1)[0] for i, q in enumerate(hit.get("queries") or [])]
        if not res or any(r is None or r[0] != "ok" for r in res):
            return "not_reproducible", res
        if hit["kind"] == "tlp_diff":
            whole, union = res[0][1], sorted(sum((r[1] for r in res[1:]), []))
            return ("wrong_result" if whole != union else "not_reproducible"), res
        a, b = (res[0][1] or ["?"])[0].strip("()',"), ((res[1][1] or ["?"])[0].strip("()',") or "0")
        return ("wrong_result" if (a or "0") != (b if b not in ("None", "") else "0") else "not_reproducible"), res
    w, o = _run(stmts, pre, "w"), _run(stmts, [], "o")
    if hit["kind"] in ("internal", "fatal", "crash"):
        bad = [r for r in w if r and r[0] in ("internal", "crash")]
        return ("reproduces" if len(bad) == len(w) else "flaky" if bad else "not_reproducible"), w + o
    if len({json.dumps(r) for r in w}) > 1 or len({json.dumps(r) for r in o}) > 1:
        return "flaky", w + o
    if not (w[0] and o[0] and w[0][0] == "ok" and o[0][0] == "ok"):    # an error on either side is no wrong result (error texts
        return "not_reproducible", [w[0], o[0]]                          # also name the per-run scratch database)
    return ("wrong_result" if w[0] != o[0] else "not_reproducible"), [w[0], o[0]]


def registry(script: str, pre: list[str], msg: str) -> list[dict]:
    try:
        reg = json.loads((HERE / f"{ENG}_known_issues.json").read_text())
    except (OSError, ValueError):
        return []
    text, sw = re.sub(r"\s+", " ", script).lower(), " ; ".join(pre).lower()
    out = []
    for k in reg:
        if k.get("message_regex"):
            if not re.search(k["message_regex"], msg or ""):
                continue
            shape = all(re.search(r, text) for r in k.get("shape_all", []))
            out.append({"issue": k["issue"], "relation": "rediscovery" if shape and k.get("shape_all") else "sibling", "title": k.get("title", "")})
            continue
        if not re.search(k.get("switch_regex", "$^"), sw or "default"):
            continue
        exact = bool(k.get("script_regex_all")) and all(re.search(r, text) for r in k["script_regex_all"])
        fam = bool(k.get("family_regex") and re.search(k["family_regex"], text))
        if exact or fam:
            out.append({"issue": k["issue"], "relation": "rediscovery" if exact else "sibling", "title": k.get("title", "")})
    return out


def split_values(stmt: str) -> tuple[str, list[str]] | None:
    """'INSERT INTO t VALUES (1,'a'),(2,'b')' -> ('INSERT INTO t VALUES ', ["(1,'a')", "(2,'b')"]); None if not that shape."""
    m = re.match(r"(?is)(\s*INSERT\s+INTO\s+\S+(?:\s*\([^)]*\))?\s+VALUES\s*)(.*)$", stmt)
    if not m:
        return None
    rows, depth, q, cur = [], 0, None, ""
    for ch in m.group(2):
        cur += ch
        if q:
            q = None if ch == q else q
        elif ch in "'\"":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                rows.append(cur.strip().lstrip(",").strip())
                cur = ""
    return (m.group(1), rows) if rows and not cur.strip() else None


def reduce(hit: dict, pre: list[str], stmts: list[str], want: str, budget: int = 60, row_budget: int = 60) -> list[str]:
    """Greedy: drop setup statements (never the last, compared statement) while the verdict stays `want`, then drop
    INSERT rows one at a time (oracle hits replay their own variant queries, so only the setup is reduced either way)."""
    body, i, n = list(stmts), 0, 0
    while i < len(body) - 1 and n < budget:
        n += 1
        trial = body[:i] + body[i + 1:]
        if verdict(hit, pre, trial)[0] == want:
            body = trial
        else:
            i += 1
    n = 0
    for si in range(len(body) - 1):
        sv = split_values(body[si])
        if not sv:
            continue
        head, rows = sv
        j = 0
        while j < len(rows) and len(rows) > 1 and n < row_budget:
            n += 1
            keep = rows[:j] + rows[j + 1:]
            trial = body[:si] + [head + ", ".join(keep)] + body[si + 1:]
            if verdict(hit, pre, trial)[0] == want:
                body, rows = trial, keep
            else:
                j += 1
    return body


def signature(hit: dict) -> str:
    return f"{hit['kind']}|{hit.get('config')}|" + re.sub(r"\d+", "N", str(hit.get("detail", "")))[:80]


def triage_file(hits_path: Path, out: Path, max_hits: int = 40) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    hits = [json.loads(l) for l in hits_path.read_text().splitlines() if l.strip()] if hits_path.exists() else []
    order = {"internal": 0, "fatal": 0, "crash": 0, "config_diff": 1, "tlp_diff": 2, "norec_diff": 2, "self_check": 1, "error_diff": 3}
    hits.sort(key=lambda h: order.get(h["kind"], 4))
    res, seen = [], {}
    for h in hits[:max_hits]:
        t = {"id": h.get("id"), "gen": h.get("gen"), "engine": ENG, "kind": h["kind"], "config": h.get("config"), "detail": str(h.get("detail", ""))[:200]}
        sig = signature(h)
        if not h.get("script"):
            t.update(cls="artifact", why="no script (worker-level problem)")
        elif h["kind"] == "error_diff" and str(h.get("detail", "")).startswith("default ok"):
            t.update(cls="low_priority", why="only the switch-off configuration errors: the optimizer hides an error")
        elif sig in seen:
            t.update(cls="duplicate_in_run", of=seen[sig])
        else:
            seen[sig] = h.get("id")
            pre, stmts = split_script(h["script"])
            v, runs = verdict(h, pre, stmts)
            msg = next((r[1] for r in runs if r and r[0] in ("internal", "crash")), "")
            t.update(verdict=v, message=str(msg)[:200], registry=registry(h["script"], pre, msg), found_under=pre)
            if v in ("reproduces", "wrong_result"):
                t["minimized"] = ";\n".join(pre + reduce(h, pre, stmts, v)) + ";"
                t["cls"] = "rediscovery" if any(r["relation"] == "rediscovery" for r in t["registry"]) else "sibling" if t["registry"] else "candidate_new"
            else:
                t["cls"] = "nondeterministic" if v == "flaky" else "artifact"
        res.append(t)
        with open(out / "triage.jsonl", "a") as fh:
            fh.write(json.dumps(t) + "\n")
    return res


def render(t: dict) -> str:
    repro = ";\n".join(mysqlfam.human(s) for s in re.split(r";\s*\n", t.get("minimized") or "") if s.strip()) + ";"
    reg = ", ".join(f"{r['issue']} {r['relation']}" for r in t.get("registry") or []) or "no match"
    return "\n".join([f"# {t['cls'].upper()}: {t['kind']} from `{t.get('gen')}` ({t.get('id')}), engine {t.get('engine')}", "",
                      f"* verdict: **{t.get('verdict')}**; found under: {t.get('found_under') or 'default'}", f"* detail: {t.get('detail')}",
                      f"* message: {t.get('message', '')}", f"* registry: {reg}", "", "```sql", repro, "```", "",
                      "A person must still check which side is right, search upstream and decide whether to report. Nothing is filed."])

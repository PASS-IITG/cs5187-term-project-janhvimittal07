"""PostgreSQL FEATURE cards: one card per new feature in the 19 release notes (not per source file).

Why: a new feature is where the bugs are (the virtual-generated-column wrong result came from a 19 feature), but a per-file
card dilutes it in a big old file such as clauses.c. The release notes list each feature with its commits
(`&commit_baseurl;<hash>`), and PostgreSQL fix commits cite the commit they fix ("Commit 383eb21eb taught the planner ..."),
so `git log --grep=<hash>` finds the feature's follow-up bug fixes: the reported cases whose neighbours are untested.

    python harness/engines/pg_feature_cards.py            # -> $FUZZ_WORK/results/postgres/feature_cards/{index.json, <name>.md}
The hunt uses these cards with SLDF_PG_CARDS=features.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from engines import pg_cards  # noqa: E402

OUT = pg_cards.OUT.parent / "feature_cards"
NOTES = pg_cards.SRC / "doc" / "src" / "sgml" / "release-19.sgml"
SECTIONS = ["Optimizer", "General Performance", "Query Commands", "Constraints", "Data Types", "Functions", "Utility Commands"]
# a feature is a fuzzing target only if its commits change code a SELECT / DML query runs through
QUERY_CODE = re.compile(r"^src/backend/(optimizer|executor|parser|rewrite|utils/adt|utils/cache/relcache|commands/tablecmds|"
                        r"catalog/heap|nodes)/.*\.c$")
# ... and only if it reaches code whose mistakes a query can show (wrong rows, crash, internal error): planner, executor,
# rewriter, query parsing, FK enforcement. Pure functions / statistics / utility commands are left to other tools.
TESTABLE = re.compile(r"^src/backend/(optimizer|executor|rewrite|parser/(?!parse_utilcmd)|utils/adt/ri_triggers)")
MAX_DIFF_LINES = 260


def git(*args: str) -> str:
    return pg_cards.git(*args)


def items() -> list[dict]:
    """(section, text, commit hashes) for each release-note item in SECTIONS."""
    s = NOTES.read_text()
    titles = [(m.start(), re.sub(r"<[^>]+>", "", m.group(1)).strip()) for m in re.finditer(r"<title>(.*?)</title>", s)]
    out = []
    for i, (pos, title) in enumerate(titles):
        if title not in SECTIONS:
            continue
        end = titles[i + 1][0] if i + 1 < len(titles) else len(s)
        for li in re.findall(r"<listitem>(.*?)</listitem>", s[pos:end], re.S):
            hashes = re.findall(r"&commit_baseurl;([0-9a-f]{7,40})", li)
            text = " ".join(re.sub(r"<[^>]+>", "", re.sub(r"&sect;", "", li)).split())
            if hashes:
                out.append({"section": title, "text": text, "commits": hashes})
    return out


def slug(text: str, used: set[str]) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in
             {"allow", "the", "a", "an", "to", "of", "and", "or", "for", "in", "on", "be", "when", "with", "add", "support", "more", "some"}]
    base = "f_" + "_".join(words[:4])[:40]
    name, k = base, 2
    while name in used:
        name, k = f"{base}_{k}", k + 1
    used.add(name)
    return name


def feature(it: dict, all_gucs: set[str]) -> dict | None:
    commits, files = [], set()
    for h in it["commits"]:
        try:
            msg = git("show", "-s", "--format=%h%x00%ad%x00%s%x00%b", "--date=short", h).split("\x00")
            names = git("show", "--format=", "--name-only", h).split()
        except Exception:  # noqa: BLE001  (hash not in the clone)
            continue
        commits.append({"hash": msg[0], "date": msg[1], "subject": msg[2], "body": msg[3].strip()})
        files |= {f for f in names if QUERY_CODE.match(f)}
    if not commits or not any(TESTABLE.match(f) for f in files):
        return None
    fixes, seen = [], {c["hash"] for c in commits}
    for c in commits:
        for line in git("log", "origin/master", "--format=%h%x00%ad%x00%s", "--date=short", f"--grep={c['hash'][:9]}").splitlines():
            h, d, sub = line.split("\x00")
            if h not in seen:
                seen.add(h)
                body = git("show", "-s", "--format=%b", h).strip()
                fixes.append({"hash": h, "date": d, "subject": sub, "body": body})
    diff = git("show", "--format=", "-U2", *[c["hash"] for c in commits][:1], "--", *sorted(files))
    for c in commits[1:]:
        diff += git("show", "--format=", "-U2", c["hash"], "--", *sorted(files))
    blob = it["text"] + " " + " ".join(c["body"] for c in commits) + " " + \
        " ".join(l for l in diff.splitlines() if l.startswith("+"))             # the switch is often named only in the code
    sw = sorted(g for g in all_gucs if re.search(rf"\b{g}\b", blob))
    sw = [g for g in sw if g not in pg_cards.GENERIC and g not in pg_cards.INERT] or sw   # tests mention generic ones
    # only a switch NAMED after the feature (eager AGGREGATE, incremental SORT): commit messages and tests mention others
    words = {w.rstrip("s") for w in re.findall(r"[a-z]+", it["text"].lower()) if len(w) > 3}
    sw = [g for g in sw if {t.rstrip("s") for t in g.split("_")[1:]} & words]
    added = sum(1 for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    funcs = sorted({m.group(1) for m in re.finditer(r"^@@[^@]*@@\s*(?:static\s+)?[\w\s\*]*?\b(\w+)\s*\(", diff, re.M)})
    return {"text": it["text"], "section": it["section"], "commits": commits, "fixes": fixes, "files": sorted(files),
            "functions": funcs, "added": added, "diff": diff, "switch": sw[0] if len(sw) == 1 else "",
            # follow-up fixes are the strongest signal (each is a bug users hit in this feature); then size and newness
            "score": 12 * min(len(fixes), 6) + 3 * min(len(commits), 5) + min(added // 40, 20) + (6 if it["section"] == "Optimizer" else 0)}


def render(name: str, f: dict) -> str:
    L = [f"# Target: new PostgreSQL 19 feature `{name}`", "", f"> {f['text']}", "",
         f"* release-notes section: {f['section']}",
         f"* commits: {', '.join(c['hash'] + ' (' + c['date'] + ')' for c in f['commits'])}",
         f"* files: {', '.join(f['files'])}",
         f"* functions touched: {', '.join(f['functions'][:25]) or '-'}",
         f"* source to read yourself: `{pg_cards.SRC}/<file>`"]
    if f["switch"]:
        L.append(f"* switch to turn it off: `SET {f['switch']} = off`; generator target: `{{\"settings\": [\"{f['switch']}\"]}}`")
    else:
        L.append(f"* **switch**: {pg_cards.NO_SWITCH_NOTE}")
    L += ["", "## What the feature does (commit messages)", ""]
    for c in f["commits"]:
        L += [f"### {c['hash']} {c['subject']}", "", "\n".join(c["body"].splitlines()[:40]), ""]
    L += ["## Bugs already found and fixed in this feature (each fixed ONE reported case: look for the neighbours)", ""]
    if not f["fixes"]:
        L.append("none yet: nobody has reported a bug here, so its edge cases are untested")
    for c in f["fixes"][:8]:
        L += [f"### {c['hash']} ({c['date']}) {c['subject']}", "", "\n".join(c["body"].splitlines()[:30]), ""]
    d = f["diff"].splitlines()
    L += ["", f"## The change (diff, first {min(len(d), MAX_DIFF_LINES)} of {len(d)} lines)", "", "```diff",
          "\n".join(d[:MAX_DIFF_LINES]), "```"]
    return "\n".join(L) + "\n"


def build(top: int = 30) -> list[dict]:
    all_gucs = pg_cards.gucs()
    OUT.mkdir(parents=True, exist_ok=True)
    feats, used = [], set()
    for it in items():
        f = feature(it, all_gucs)
        if f:
            feats.append((slug(it["text"], used), f))
    feats.sort(key=lambda x: -x[1]["score"])
    index = []
    for name, f in feats[:top]:
        (OUT / f"{name}.md").write_text(render(name, f))
        tgt = {"settings": [f["switch"]]} if f["switch"] else {}
        index.append({"name": name, "file": ", ".join(f["files"]), "switches": [f["switch"]] if f["switch"] else [],
                      "target": tgt, "score": f["score"], "commits": len(f["commits"]), "fix_commits": len(f["fixes"]),
                      "added_since_18": f["added"], "kind": "feature", "switch": f["switch"], "summary": f["text"][:160]})
    (OUT / "index.json").write_text(json.dumps(index, indent=1))
    return index


def main() -> None:
    for c in build():
        print(f"{c['score']:3d}  fixes={c['fix_commits']}  {c['name']:45s} {c['switch'] or '-':28s} {c['summary'][:90]}")


if __name__ == "__main__":
    main()

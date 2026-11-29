"""Replay DuckDB TLP / NoREC findings 3x on the released 2.0.0 (the judge's interpreter) and re-check the relation.

    python harness/oracle_triage_duckdb.py HITS.jsonl OUT.json
candidate (violated 3/3), flaky (sometimes), not_reproduced. Other hit kinds are left to harness/gen_triage.py.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import devcheck  # noqa: E402
import gen_runner  # noqa: E402
import oracle_benign  # noqa: E402

CHILD = r'''
import json, sys, duckdb
d = json.load(sys.stdin)
def norm(v):
    if isinstance(v, float):
        if v != v: return "NaN"
        if abs(v) < 1e-9: return 0.0
        return float(f"{v:.7g}")
    if isinstance(v, (list, tuple)): return tuple(norm(x) for x in v)
    if isinstance(v, dict): return tuple(sorted((k, norm(x)) for k, x in v.items()))
    return v
MAX_ROWS = 20000
class TooLarge(Exception):
    """A result too big to compare (holding it whole in Python once OOM-killed a hunt)."""
def fetch_capped(con, sql):
    con.execute(sql)
    rows = con.fetchmany(MAX_ROWS + 1)
    if len(rows) > MAX_ROWS:
        raise TooLarge(f"result has more than {MAX_ROWS} rows; keep results small (add a selective WHERE or aggregate)")
    return rows
c = duckdb.connect(":memory:")
for s in ["SET max_execution_time=20000", "SET memory_limit='1GB'", "SET threads=2", "SET enable_external_access=false"]:
    c.execute(s)
out = {"setup_error": None, "res": []}
try:
    for s in d["setup"]: c.execute(s)
    for s in d["variants"]:
        try: out["res"].append(["ok", sorted(repr(norm(r)) for r in fetch_capped(c, s))])
        except Exception as e: out["res"].append(["err", str(e)[:200]])
except Exception as e:
    out["setup_error"] = str(e)[:200]
print(json.dumps(out))
'''


def verdict(kind: str, res: list) -> str | None:
    if any(st != "ok" for st, _ in res):
        return None
    if kind == "tlp_diff":
        return "agree" if sorted(sum((v for _, v in res[1:]), [])) == res[0][1] else "diff"
    a = res[0][1][0].strip("()',") if res[0][1] else "0"
    b = res[1][1][0].strip("()',") if res[1][1] else "0"
    return "agree" if a == ("0" if b in ("None", "") else b) else "diff"


def triage(hits_path: Path, max_hits: int = 40) -> list[dict]:
    out, seen = [], set()
    by_sig = {}                                # one hit per (oracle, query shape); all shapes up to max_hits, the rest reported
    for line in hits_path.read_text().splitlines():
        h = json.loads(line)
        if h["kind"] in ("tlp_diff", "norec_diff"):
            last = [s for s in h["script"].split(";\n") if s.strip()][-1]
            by_sig.setdefault((h["kind"], h["config"], gen_runner.skeleton(last)[:300]), h)
    hs = list(by_sig.values())
    for h in hs[:max_hits]:
        stmts = [s.strip() for s in h["script"].split(";\n") if s.strip()]
        k = 4 if h["kind"] == "tlp_diff" else 2
        vs, last = [], None
        for _ in range(3):
            p = subprocess.run([str(devcheck.DEV_PY), "-I", "-c", CHILD], input=json.dumps({"setup": stmts[:-k], "variants": stmts[-k:]}),
                               capture_output=True, text=True, timeout=300)
            try:
                r = json.loads(p.stdout.strip().splitlines()[-1])
                vs.append(verdict(h["kind"], r["res"]) if not r["setup_error"] else None)
                if vs[-1] == "diff":
                    last = r["res"]
            except Exception:  # noqa: BLE001
                vs.append(None)
        cls = "candidate_new" if set(vs) == {"diff"} else "flaky" if "diff" in vs else "not_reproduced"
        why = oracle_benign.benign_reason(h["kind"], last, stmts[-k:], ";".join(stmts[:-k])) if last else None
        if why and cls in ("candidate_new", "flaky"):
            cls = "low_priority"
        sig = f"{h['kind']}@{h['config']}: " + gen_runner.skeleton(stmts[-1])[:160]
        if cls == "candidate_new" and sig in seen:
            cls = "duplicate"
        seen.add(sig)
        out.append({"cls": cls, "kind": h["kind"], "config": h["config"], "signature": sig, "detail": h["detail"], "why": why, "script": h["script"]})
    if len(hs) > max_hits:
        out.append({"cls": "not_triaged", "kind": "summary", "config": "-", "signature": f"{len(hs) - max_hits} more distinct "
                    f"oracle hit shapes not triaged (max_hits={max_hits})", "detail": "", "why": None, "script": ""})
    return out


if __name__ == "__main__":
    res = triage(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
    for t in res:
        print(t["cls"], t["signature"])

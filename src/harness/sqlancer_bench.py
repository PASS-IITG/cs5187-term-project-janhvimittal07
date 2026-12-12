"""Controlled SQLancer baseline runner, log analyzer, and deduplicator (ISSTA 2027 RQ2/RQ3).

Runs SQLancer under fixed wall-clock budgets with query logging enabled, enforces
Linux memory caps (systemd-run MemoryMax) when available, measures QPS from
database*-cur.log, matches bug reports against engines/*_known_issues.json, and
exports docs/paper/sqlancer_results.csv.

Examples:
    FUZZ_WORK=~/fuzzwork python3 src/harness/sqlancer_bench.py run \\
        --jar ~/sqlancer/target/sqlancer-2.0.0.jar --engine tidb --oracle WHERE \\
        --timeout-seconds 600 --reps 1 --dry-run

    python3 src/harness/sqlancer_bench.py analyze \\
        --input-dir ~/fuzzwork/sqlancer_runs/smoke \\
        --csv-out docs/paper/sqlancer_results.csv \\
        --json-out /tmp/sqlancer_summary.json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
ENGINES_DIR = HERE / "engines"

SELECT_RE = re.compile(r"^\s*(\(\s*)*(select|with)\b", re.I)
DBSTMT_RE = re.compile(r"(drop|create)\s+(database|schema)\b|use\s", re.I)
TIMING_RE = re.compile(r";\s*--\s*(\d+)\s*ms;?\s*$")
CUR_LOG_RE = re.compile(r"^database\d+-cur\.log$")
BUG_LOG_RE = re.compile(r"^database\d+\.log$")
EXECUTED_QUERIES_RE = re.compile(r"Executed\s+(\d+)\s+queries\b")

RQ2_CONFIGS: tuple[tuple[str, str], ...] = (
    ("tidb", "DQP"),
    ("mysql", "DQP"),
    ("postgres", "NOREC"),
)
RQ2_NUM_QUERIES = 5000
RQ2_TIMEOUT_SECONDS = 43200
RQ2_REPS = 3

# Engine configurations matching AGENTS.md and docs/paper/TODAY_2026-12-09.md.
ENGINES: dict[str, dict] = {
    "tidb": {
        "provider": "tidb",
        "host": "127.0.0.1",
        "port_env": "TIDB_PORT",
        "default_port": 4000,
        "username": "root",
        "password": "",
        "memory_max": "2G",
        "registry": ENGINES_DIR / "tidb_known_issues.json",
    },
    "mysql": {
        "provider": "mysql",
        "host": "127.0.0.1",
        "port_env": "SLDF_MY_PORT",
        "default_port": 3307,
        "username": "fuzz",
        "password": "fuzz",
        "memory_max": "2G",
        "registry": ENGINES_DIR / "mysql_known_issues.json",
    },
    "postgres": {
        "provider": "postgres",
        "host": "127.0.0.1",
        "port_env": "SLDF_PG_PORT",
        "default_port": 5499,
        "username": os.environ.get("USER", "postgres"),
        "password": "",
        "memory_max": "2G",
        "registry": ENGINES_DIR / "pg_known_issues.json",
    },
}


@dataclass
class BugRecord:
    engine: str
    oracle: str
    rep: str
    time_found_sec: float | None
    database_log: str
    error_kind: str
    error_message: str
    signature: str
    matched_issue: str
    relation: str
    ours: str
    sql_preview: str
    false_positive_reason: str = ""


def fuzz_work_dir() -> Path:
    """Return FUZZ_WORK directory (outside the repo when FUZZ_WORK is set)."""
    raw = os.environ.get("FUZZ_WORK", "").strip()
    return Path(raw).expanduser() if raw else (HERE.parent)


def host_hardware() -> dict:
    """Collect host OS, arch, CPU count, and RAM bytes for paired-machine reporting."""
    ram_bytes = None
    try:
        if sys.platform == "darwin":
            out = subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], text=True).strip()
            ram_bytes = int(out)
        elif Path("/proc/meminfo").exists():
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    ram_bytes = int(line.split()[1]) * 1024
                    break
    except Exception:  # noqa: BLE001
        ram_bytes = None
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpus": os.cpu_count(),
        "ram_bytes": ram_bytes,
    }


def git_head(repo_dir: Path) -> str:
    """Return short or full HEAD commit hash if repo_dir is a git checkout."""
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def build_sqlancer_cmd(
    jar: Path,
    engine: str,
    oracle: str,
    timeout_seconds: int,
    num_threads: int = 1,
    num_queries: int | None = None,
    max_generated_databases: int | None = None,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    """Build the java -jar SQLancer command for a single engine/oracle run."""
    if engine not in ENGINES:
        raise ValueError(f"Unsupported engine {engine!r}; choose from {sorted(ENGINES)}")
    cfg = ENGINES[engine]
    eff_host = host if host is not None else cfg["host"]
    eff_port = port if port is not None else int(os.environ.get(cfg["port_env"], cfg["default_port"]))
    eff_user = username if username is not None else cfg["username"]
    eff_pass = password if password is not None else cfg["password"]

    cmd = [
        "java",
        "-XX:MaxRAMPercentage=75",   # default heap is 25% of the cgroup cap (512 MB of 2G): OOM within 30 s on PG
        "-jar",
        str(jar),
        "--log-each-select",
        "true",
        "--num-threads",
        str(num_threads),
        "--timeout-seconds",
        str(timeout_seconds),
        "--host",
        eff_host,
        "--port",
        str(eff_port),
        "--username",
        eff_user,
        "--password",
        eff_pass,
    ]
    if num_queries is not None:
        cmd.extend(["--num-queries", str(num_queries)])
    if max_generated_databases is not None:
        cmd.extend(["--max-generated-databases", str(max_generated_databases)])
    cmd.extend([cfg["provider"], "--oracle", oracle])
    if extra_args:
        cmd.extend(extra_args)
    return cmd


def wrap_systemd_memory(cmd: list[str], memory_max: str) -> list[str]:
    """Wrap command in systemd-run --user --scope -p MemoryMax=... when supported."""
    if not memory_max or not shutil.which("systemd-run"):
        return cmd
    probe = subprocess.run(
        ["systemd-run", "--user", "--scope", "--quiet", "true"],
        capture_output=True,
    )
    if probe.returncode != 0:
        return cmd
    return [
        "systemd-run",
        "--user",
        "--scope",
        "--quiet",
        "--collect",
        "--expand-environment=no",
        "-p",
        f"MemoryMax={memory_max}",
        "-p",
        "MemorySwapMax=1G",
    ] + cmd


def fresh_server(engine: str) -> str:
    """CI rule: every repetition starts on a freshly started server with a brand-new data dir. SQLancer issues SET GLOBAL
    (optimizer_switch, buffers, autocommit, ...); on 2026-12-10 that left the shared MySQL server polluted and made a
    switch-dependent hunt bug look like a default-settings bug. Also refuses to run while a hunt queue uses the same server."""
    unit = f"hunt-queue-{'pg' if engine == 'postgres' else engine}"
    if shutil.which("systemctl") and subprocess.run(["systemctl", "--user", "is-active", "-q", unit]).returncode == 0:
        raise SystemExit(f"{unit} is running on the same server; stop it first (src/harness/hunts.sh stop) - tools never share a server")
    if engine == "tidb":
        cmd = [sys.executable, str(HERE / "engines" / "tidb_nightly.py"), "restart"]
    elif engine == "mysql":
        cmd = ["bash", str(HERE / "engines" / "mysql_server.sh"), "fresh"]
    else:
        cmd = ["bash", str(HERE / "engines" / "pg_server.sh"), "fresh"]
    env = None
    if engine == "postgres":
        pg_home = Path(os.environ.get("SLDF_PG_HOME", str(fuzz_work_dir() / "pg")))
        pg_port = str(os.environ.get("SLDF_PG_PORT", str(ENGINES["postgres"]["default_port"])))
        env = {
            **os.environ,
            "SLDF_PG_LISTEN": "127.0.0.1",  # JDBC needs TCP
            "SLDF_PG_HOME": str(pg_home),
            "SLDF_PG_PORT": pg_port,
        }
    r = subprocess.run(cmd, cwd=str(HERE.parent), capture_output=True, text=True, timeout=600, env=env)
    if r.returncode != 0:
        raise SystemExit(f"fresh {engine} server failed: {r.stderr[-500:]}")
    if engine == "postgres":                     # SQLancer's PG provider connects to database "test" first
        pg_home = Path(os.environ.get("SLDF_PG_HOME", str(fuzz_work_dir() / "pg")))
        pg_port = str(os.environ.get("SLDF_PG_PORT", str(ENGINES["postgres"]["default_port"])))
        subprocess.run(
            [str(pg_home / "inst" / "bin" / "createdb"), "-h", str(pg_home / "run"), "-p", pg_port, "test"],
            capture_output=True,
            env=env,
        )
    return " ".join(cmd)


def run_single_rep(
    jar: Path,
    engine: str,
    oracle: str,
    rep_dir: Path,
    timeout_seconds: int,
    num_threads: int = 1,
    num_queries: int | None = None,
    max_generated_databases: int | None = None,
    memory_max: str = "2G",
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    extra_args: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    """Execute (or dry-run) one SQLancer repetition inside rep_dir and record meta.json."""
    rep_dir.mkdir(parents=True, exist_ok=True)
    raw_cmd = build_sqlancer_cmd(
        jar=jar,
        engine=engine,
        oracle=oracle,
        timeout_seconds=timeout_seconds,
        num_threads=num_threads,
        num_queries=num_queries,
        max_generated_databases=max_generated_databases,
        host=host,
        port=port,
        username=username,
        password=password,
        extra_args=extra_args,
    )
    wrapped_cmd = wrap_systemd_memory(raw_cmd, memory_max)
    started_epoch = time.time()
    meta = {
        "engine": engine,
        "oracle": oracle,
        "timeout_seconds": timeout_seconds,
        "num_threads": num_threads,
        "num_queries": num_queries,
        "memory_max": memory_max,
        "command": wrapped_cmd,
        "raw_command": raw_cmd,
        "repo_commit": git_head(REPO_ROOT),
        "sqlancer_commit": git_head(jar.parent.parent) if jar.parent.name == "target" else "unknown",
        "hardware": host_hardware(),
        "started_utc": datetime.fromtimestamp(started_epoch, tz=timezone.utc).isoformat(),
        "started_epoch": started_epoch,
        "dry_run": dry_run,
    }
    if dry_run:
        meta["ended_utc"] = meta["started_utc"]
        meta["elapsed_seconds"] = 0.0
        meta["returncode"] = 0
        (rep_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        return meta

    meta["fresh_server"] = fresh_server(engine)
    stdout_path = rep_dir / "sqlancer.stdout.log"
    stderr_path = rep_dir / "sqlancer.stderr.log"
    with open(stdout_path, "w") as out_fh, open(stderr_path, "w") as err_fh:
        proc = subprocess.run(
            wrapped_cmd,
            cwd=str(rep_dir),
            stdout=out_fh,
            stderr=err_fh,
            timeout=timeout_seconds + 120,
        )
    ended_epoch = time.time()
    meta["ended_utc"] = datetime.fromtimestamp(ended_epoch, tz=timezone.utc).isoformat()
    meta["elapsed_seconds"] = round(ended_epoch - started_epoch, 3)
    meta["returncode"] = proc.returncode
    (rep_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    fresh_server(engine)            # leave no SET GLOBAL behind for whatever runs next
    return meta


def parse_cur_log_stats(cur_logs: list[Path], wall_seconds: float | None = None) -> dict:
    """Count statements, SELECT/WITH queries, and QPS across SQLancer *-cur.log files."""
    total_stmts = 0
    select_queries = 0
    setup_stmts = 0
    logged_ms = 0
    mtimes: list[float] = []
    for path in cur_logs:
        try:
            mtimes.append(path.stat().st_mtime)
        except OSError:
            pass
        for raw_line in path.read_text(errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("--"):
                continue
            timing_match = TIMING_RE.search(line)
            if timing_match:
                logged_ms += int(timing_match.group(1))
                line = TIMING_RE.sub("", line).strip()
            stmt = line.rstrip(";").strip()
            if not stmt or DBSTMT_RE.match(stmt):
                continue
            total_stmts += 1
            if SELECT_RE.match(stmt):
                select_queries += 1
            else:
                setup_stmts += 1

    eff_wall = wall_seconds
    if (eff_wall is None or eff_wall <= 0) and logged_ms > 0:
        eff_wall = logged_ms / 1000.0
    elif (eff_wall is None or eff_wall <= 0) and len(mtimes) >= 2:
        span = max(mtimes) - min(mtimes)
        eff_wall = span if span > 0 else None

    qps = round(total_stmts / eff_wall, 3) if eff_wall and eff_wall > 0 else None
    select_qps = round(select_queries / eff_wall, 3) if eff_wall and eff_wall > 0 else None
    return {
        "cur_log_files": len(cur_logs),
        "total_statements": total_stmts,
        "select_queries": select_queries,
        "setup_statements": setup_stmts,
        "logged_exec_ms": logged_ms,
        "wall_seconds": round(eff_wall, 3) if eff_wall else None,
        "qps": qps,
        "select_qps": select_qps,
    }


def _normalize_error_sig(err_kind: str, msg: str) -> str:
    norm = re.sub(r"\bdatabase\d+\b", "DB", msg.lower())
    norm = re.sub(r"\bt\d+\b", "TBL", norm)
    norm = re.sub(r"\bc\d+\b", "COL", norm)
    norm = re.sub(r"\d+", "N", norm)
    norm = re.sub(r"\s+", " ", norm).strip()[:160]
    digest = hashlib.sha1(f"{err_kind}:{norm}".encode()).hexdigest()[:12]
    return f"{err_kind}:{digest}"


def _classify_error(header: str) -> tuple[str, str]:
    lines = [ln.strip() for ln in header.splitlines() if ln.strip()]
    msg = ""
    for ln in lines:
        clean = re.sub(r"^--\s*", "", ln).strip()
        if clean.startswith("Caused by:") or clean.startswith("ERROR:"):
            msg = clean[:240]
            break
    if not msg:
        for ln in lines:
            clean = re.sub(r"^--\s*", "", ln).strip()
            if any(k in clean.lower() for k in ("exception", "assertion", "error", "mismatch", "internal", "panic", "trap", "different")):
                msg = clean[:240]
                break
    if not msg and lines:
        msg = re.sub(r"^--\s*", "", lines[0])[:240]

    low = header.lower()
    if any(k in low for k in ("panic", "trap", "internal error", "segfault", "crash", "lost connection", "server has gone away")):
        return "crash_or_internal", msg
    if any(k in low for k in ("outofmemoryerror", "sqlexception", "psqlexception")):
        return "unexpected_error", msg
    if any(k in low for k in ("mismatch", "contents of the query", "content of the query", "different", "inconsistent", "it misses:")):
        return "wrong_result", msg
    if "exception" in low or "error" in low or "assertionerror" in low:
        return "unexpected_error", msg
    return "unknown", msg


def detect_false_positive(engine: str, header: str, full_text: str, err_kind: str) -> str:
    """Flag known SQLancer environment/dialect false positives."""
    low_hdr = header.lower()
    low_all = full_text.lower()
    if "punch hole not supported" in low_hdr or ("compression failed" in low_hdr and "punch hole" in low_hdr):
        return "apfs_punch_hole_compression"
    if (
        re.search(r"\bzerofill\b", low_all)
        and re.search(r"\bunion\s+all\b", low_all)
        and (
            err_kind == "wrong_result"
            or "mismatch" in low_hdr
            or "it misses:" in low_hdr
            or "found a potential bug" in low_hdr
        )
    ):
        return "zerofill_union_all"
    return ""


def load_known_issues(engine: str) -> list[dict]:
    """Load engines/<engine>_known_issues.json when available."""
    cfg = ENGINES.get(engine)
    if not cfg:
        return []
    reg_path: Path = cfg["registry"]
    if not reg_path.exists():
        return []
    try:
        return json.loads(reg_path.read_text())
    except (OSError, ValueError):
        return []


def match_known_issues(engine: str, sql_text: str, err_msg: str) -> list[dict]:
    """Match a SQLancer finding against engines/<engine>_known_issues.json."""
    reg = load_known_issues(engine)
    norm_sql = re.sub(r"\s+", " ", sql_text).lower()
    hits = []
    for entry in reg:
        issue = str(entry.get("issue", ""))
        ours = bool(entry.get("ours", False))
        if entry.get("message_regex"):
            if not re.search(entry["message_regex"], err_msg or "", re.I):
                continue
            shape_all = entry.get("shape_all") or []
            shape_ok = bool(shape_all) and all(re.search(r, norm_sql) for r in shape_all)
            hits.append({"issue": issue, "relation": "rediscovery" if shape_ok else "sibling", "ours": ours})
            continue
        exact = bool(entry.get("script_regex_all")) and all(re.search(r, norm_sql) for r in entry["script_regex_all"])
        fam = bool(entry.get("family_regex") and re.search(entry["family_regex"], norm_sql))
        if exact or fam:
            hits.append({"issue": issue, "relation": "rediscovery" if exact else "sibling", "ours": ours})
    return hits


def parse_bug_log(
    log_path: Path,
    engine: str,
    oracle: str,
    rep: str,
    started_epoch: float | None = None,
) -> BugRecord:
    """Parse a SQLancer database<k>.log bug report into a structured BugRecord."""
    text = log_path.read_text(errors="replace")
    header_lines: list[str] = []
    sql_lines: list[str] = []
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if ln.startswith("--"):
            header_lines.append(ln)
        else:
            sql_lines.append(TIMING_RE.sub("", ln).strip())

    header = "\n".join(header_lines)
    sql_text = "\n".join(sql_lines)
    err_kind, err_msg = _classify_error(header if header else text[:500])
    sig = _normalize_error_sig(err_kind, err_msg)

    time_found_sec = None
    if started_epoch is not None:
        try:
            delta = log_path.stat().st_mtime - started_epoch
            time_found_sec = round(max(0.0, delta), 2)
        except OSError:
            time_found_sec = None

    matches = match_known_issues(engine, sql_text, err_msg)
    best = next((m for m in matches if m["relation"] == "rediscovery"), matches[0] if matches else None)
    fp_reason = detect_false_positive(engine, header, text, err_kind)
    relation = "false_positive" if fp_reason else (best["relation"] if best else "novel_candidate")
    preview = " ".join(sql_lines[-3:])[:160]
    return BugRecord(
        engine=engine,
        oracle=oracle,
        rep=rep,
        time_found_sec=time_found_sec,
        database_log=str(log_path),
        error_kind=err_kind,
        error_message=err_msg,
        signature=sig,
        matched_issue=best["issue"] if best else "",
        relation=relation,
        ours=str(best["ours"]).lower() if best else "false",
        sql_preview=preview,
        false_positive_reason=fp_reason,
    )


def _run_label(run_dir: Path, input_dir: Path) -> str:
    try:
        rel = run_dir.relative_to(input_dir)
        s = str(rel)
        return run_dir.name if s == "." else s
    except ValueError:
        return run_dir.name


def parse_stdout_query_count(stdout_path: Path) -> int | None:
    """Return the highest 'Executed N queries' count reported in sqlancer.stdout.log."""
    if not stdout_path.exists():
        return None
    best: int | None = None
    for line in stdout_path.read_text(errors="replace").splitlines():
        m = EXECUTED_QUERIES_RE.search(line)
        if m:
            n = int(m.group(1))
            if best is None or n > best:
                best = n
    return best


def _summarize_run_status(rep_bugs: list[BugRecord]) -> str:
    if not rep_bugs:
        return "clean"
    counts: Counter[str] = Counter()
    for b in rep_bugs:
        if b.relation == "false_positive":
            counts[f"false_positive:{b.false_positive_reason}"] += 1
        elif b.matched_issue:
            counts[f"known_issue:#{b.matched_issue}({b.relation})"] += 1
        else:
            counts["novel_candidate"] += 1
    return "; ".join(f"{k}={v}" for k, v in counts.most_common())


def _infer_run_context(run_dir: Path, default_engine: str, default_oracle: str) -> dict:
    meta_path = run_dir / "meta.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text())
            return {
                "engine": meta.get("engine", default_engine),
                "oracle": meta.get("oracle", default_oracle),
                "rep": run_dir.name,
                "wall_seconds": meta.get("elapsed_seconds"),
                "started_epoch": meta.get("started_epoch"),
            }
        except (OSError, ValueError):
            pass
    return {
        "engine": default_engine,
        "oracle": default_oracle,
        "rep": run_dir.name,
        "wall_seconds": None,
        "started_epoch": None,
    }


def analyze_directory(
    input_dir: Path,
    default_engine: str = "tidb",
    default_oracle: str = "unknown",
    copy_smoke_dir: Path | None = None,
) -> dict:
    """Analyze SQLancer run folders under input_dir and return stats + deduplicated bugs."""
    meta_files = sorted(input_dir.rglob("meta.json"))
    run_dirs = [m.parent for m in meta_files] if meta_files else [input_dir]

    rep_summaries = []
    all_bugs: list[BugRecord] = []
    for rdir in run_dirs:
        ctx = _infer_run_context(rdir, default_engine, default_oracle)
        cur_logs = sorted(p for p in rdir.rglob("*-cur.log") if CUR_LOG_RE.match(p.name))
        bug_logs = sorted(p for p in rdir.rglob("database*.log") if BUG_LOG_RE.match(p.name))
        stats = parse_cur_log_stats(cur_logs, wall_seconds=ctx["wall_seconds"])
        rep_bugs = [
            parse_bug_log(
                b,
                engine=ctx["engine"],
                oracle=ctx["oracle"],
                rep=ctx["rep"],
                started_epoch=ctx["started_epoch"],
            )
            for b in bug_logs
        ]
        real_bugs = [b for b in rep_bugs if b.relation != "false_positive"]
        fp_bugs = [b for b in rep_bugs if b.relation == "false_positive"]
        stdout_queries = parse_stdout_query_count(rdir / "sqlancer.stdout.log")
        query_count = stdout_queries if stdout_queries is not None else stats["total_statements"]
        all_bugs.extend(rep_bugs)
        if copy_smoke_dir and bug_logs:
            dest_dir = copy_smoke_dir / ctx["engine"] / ctx["oracle"] / ctx["rep"]
            dest_dir.mkdir(parents=True, exist_ok=True)
            for b in bug_logs:
                shutil.copy2(b, dest_dir / b.name)

        timed = [b.time_found_sec for b in real_bugs if b.time_found_sec is not None]
        uniq_real = len({b.signature for b in real_bugs})
        rep_summaries.append({
            "run": _run_label(rdir, input_dir),
            "rep": ctx["rep"],
            "engine": ctx["engine"],
            "oracle": ctx["oracle"],
            "query_count": query_count,
            "stdout_queries": stdout_queries,
            **stats,
            "raw_reports": len(rep_bugs),
            "raw_bug_logs": len(rep_bugs),
            "false_positives": len(fp_bugs),
            "zlib_aborts": sum(1 for b in fp_bugs if b.false_positive_reason == "apfs_punch_hole_compression"),
            "unique_bugs": uniq_real,
            "unique_signatures": uniq_real,
            "known_issue_or_false_positive_status": _summarize_run_status(rep_bugs),
            "time_to_first_bug_sec": min(timed) if timed else None,
        })

    # Deduplicate non-false-positive bugs across reps per (engine, oracle, signature), keeping earliest hit.
    dedup: dict[tuple[str, str, str], BugRecord] = {}
    real_all = [b for b in all_bugs if b.relation != "false_positive"]
    for b in sorted(real_all, key=lambda x: (x.time_found_sec is None, x.time_found_sec or 0.0)):
        key = (b.engine, b.oracle, b.signature)
        if key not in dedup:
            dedup[key] = b

    # Per-(engine, oracle) per-run + median summary and bugs-over-time curve (PLAN.md RQ2).
    grouped: dict[tuple[str, str], list[dict]] = {}
    for r in rep_summaries:
        grouped.setdefault((r["engine"], r["oracle"]), []).append(r)

    by_config = []
    for (eng, orc), reps in sorted(grouped.items()):
        qps_vals = sorted(r["qps"] for r in reps if r.get("qps") is not None)
        uniq_vals = sorted(r["unique_signatures"] for r in reps)
        ttfb_vals = sorted(r["time_to_first_bug_sec"] for r in reps if r.get("time_to_first_bug_sec") is not None)
        mid = lambda xs: xs[len(xs) // 2] if len(xs) % 2 == 1 else round((xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2, 3)

        # Cumulative unique non-false-positive bugs over time across this (engine, oracle) group.
        seen_sigs: set[str] = set()
        curve = []
        eng_bugs = [
            b for b in sorted(real_all, key=lambda x: (x.time_found_sec is None, x.time_found_sec or 0.0))
            if b.engine == eng and b.oracle == orc
        ]
        for b in eng_bugs:
            if b.signature in seen_sigs:
                continue
            seen_sigs.add(b.signature)
            curve.append({"time_sec": b.time_found_sec, "cumulative_unique_bugs": len(seen_sigs), "signature": b.signature})

        by_config.append({
            "engine": eng,
            "oracle": orc,
            "reps": len(reps),
            "per_rep_unique": [r["unique_signatures"] for r in reps],
            "median_unique_bugs": mid(uniq_vals) if uniq_vals else 0,
            "per_rep_qps": [r.get("qps") for r in reps],
            "median_qps": mid(qps_vals) if qps_vals else None,
            "median_ttfb_sec": mid(ttfb_vals) if ttfb_vals else None,
            "bugs_over_time": curve,
        })

    fp_all = [b for b in all_bugs if b.relation == "false_positive"]
    return {
        "input_dir": str(input_dir),
        "reps": rep_summaries,
        "by_config": by_config,
        "total_raw_bug_logs": len(all_bugs),
        "total_false_positives": len(fp_all),
        "zlib_aborts": sum(1 for b in fp_all if b.false_positive_reason == "apfs_punch_hole_compression"),
        "zerofill_union_all_fp": sum(1 for b in fp_all if b.false_positive_reason == "zerofill_union_all"),
        "unique_bugs": [asdict(b) for b in dedup.values()],
        "false_positives": [asdict(b) for b in fp_all],
    }


def format_rq2_latex_table(by_config: list[dict]) -> str:
    """Format a compact LaTeX table reporting per-rep and median SQLancer RQ2 metrics."""
    lines = [
        "% Auto-generated by src/harness/sqlancer_bench.py",
        "\\begin{tabular}{llrrrr}",
        "\\toprule",
        "Engine & Oracle & Reps (unique) & Median Bugs & Median QPS & Median TTFB (s) \\\\",
        "\\midrule",
    ]
    for row in by_config:
        reps_str = ", ".join(str(x) for x in row["per_rep_unique"])
        qps_str = f"{row['median_qps']:.1f}" if row["median_qps"] is not None else "--"
        ttfb_str = f"{row['median_ttfb_sec']:.1f}" if row["median_ttfb_sec"] is not None else "--"
        lines.append(
            f"{row['engine']} & {row['oracle']} & {reps_str} & {row['median_unique_bugs']} & {qps_str} & {ttfb_str} \\\\"
        )
    lines.extend(["\\bottomrule", "\\end{tabular}", ""])
    return "\n".join(lines)


def write_runs_csv(reps: list[dict], csv_path: Path) -> None:
    """Write per-run SQLancer summary CSV (Task 3: run, engine, oracle, counts, status)."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "run",
        "engine",
        "oracle",
        "query_count",
        "raw_reports",
        "unique_bugs",
        "known_issue_or_false_positive_status",
    ]
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for row in reps:
            w.writerow({k: row.get(k, "") for k in fields})


def write_results_csv(unique_bugs: list[dict], csv_path: Path) -> None:
    """Write deduplicated SQLancer findings to CSV."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "engine",
        "oracle",
        "rep",
        "time_found_sec",
        "database_log",
        "error_kind",
        "signature",
        "matched_issue",
        "relation",
        "ours",
        "false_positive_reason",
        "error_message",
        "sql_preview",
    ]
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for row in unique_bugs:
            w.writerow({k: row.get(k, "") for k in fields})


def _cmd_run(a: argparse.Namespace) -> int:
    if a.timeout_seconds > 600 and not a.allow_long:
        raise SystemExit(
            f"Refusing timeout {a.timeout_seconds}s > 600s without --allow-long "
            "(per TODAY_2026-12-09.md: no run >10m until configuration is confirmed)."
        )
    work = fuzz_work_dir()
    tag = a.tag or f"{a.engine}_{a.oracle.lower()}_{time.strftime('%Y%m%d_%H%M%S')}"
    base_dir = work / "sqlancer_runs" / tag
    mem = a.memory_max or ENGINES[a.engine]["memory_max"]
    metas = []
    for rep_idx in range(1, a.reps + 1):
        rep_dir = base_dir / f"rep{rep_idx}"
        meta = run_single_rep(
            jar=a.jar,
            engine=a.engine,
            oracle=a.oracle,
            rep_dir=rep_dir,
            timeout_seconds=a.timeout_seconds,
            num_threads=a.num_threads,
            num_queries=a.num_queries,
            max_generated_databases=a.max_generated_databases,
            memory_max=mem,
            host=a.host,
            port=a.port,
            username=a.username,
            password=a.password,
            extra_args=a.extra_arg,
            dry_run=a.dry_run,
        )
        metas.append(meta)
    print(json.dumps({"run_dir": str(base_dir), "reps": metas}, indent=2))
    return 0


def run_rq2_suite(
    jar: Path,
    suite_dir: Path,
    configs: tuple[tuple[str, str], ...] = RQ2_CONFIGS,
    timeout_seconds: int = RQ2_TIMEOUT_SECONDS,
    reps: int = RQ2_REPS,
    num_queries: int = RQ2_NUM_QUERIES,
    num_threads: int = 1,
    memory_max: str = "",
    parallel: bool = True,
    dry_run: bool = False,
) -> dict:
    """Run all RQ2 (engine, oracle) configs sequentially per engine (optionally engines in parallel)."""
    suite_dir.mkdir(parents=True, exist_ok=True)

    def _run_engine(engine: str, oracle: str) -> list[dict]:
        mem = memory_max or ENGINES[engine]["memory_max"]
        cfg_dir = suite_dir / f"{engine}_{oracle.lower()}"
        out = []
        for rep_idx in range(1, reps + 1):
            out.append(
                run_single_rep(
                    jar=jar,
                    engine=engine,
                    oracle=oracle,
                    rep_dir=cfg_dir / f"rep{rep_idx}",
                    timeout_seconds=timeout_seconds,
                    num_threads=num_threads,
                    num_queries=num_queries,
                    memory_max=mem,
                    dry_run=dry_run,
                )
            )
        return out

    results_by_config: dict[str, list[dict]] = {}
    if parallel and len(configs) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(configs)) as pool:
            futs = {pool.submit(_run_engine, eng, orc): f"{eng}:{orc}" for eng, orc in configs}
            for fut in concurrent.futures.as_completed(futs):
                results_by_config[futs[fut]] = fut.result()
    else:
        for eng, orc in configs:
            results_by_config[f"{eng}:{orc}"] = _run_engine(eng, orc)

    summary = None
    if not dry_run:
        summary = analyze_directory(suite_dir)
        write_runs_csv(summary["reps"], suite_dir / "runs_summary.csv")
        write_results_csv(summary["unique_bugs"], suite_dir / "bugs_unique.csv")
        (suite_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        (suite_dir / "rq2_table.tex").write_text(format_rq2_latex_table(summary["by_config"]))
    return {"suite_dir": str(suite_dir), "configs": results_by_config, "summary": summary}


def _cmd_suite(a: argparse.Namespace) -> int:
    timeout_seconds = int(round(a.hours * 3600)) if a.hours is not None else a.timeout_seconds
    if timeout_seconds > 600 and not a.allow_long:
        raise SystemExit(
            f"Refusing timeout {timeout_seconds}s > 600s without --allow-long "
            "(per TODAY_2026-12-09.md: use --allow-long once configuration is confirmed)."
        )
    selected = tuple(
        (eng, orc) for eng, orc in RQ2_CONFIGS if not a.engines or eng in a.engines
    )
    work = fuzz_work_dir()
    tag = a.tag or f"rq2_{timeout_seconds}s_{a.reps}rep_{time.strftime('%Y%m%d_%H%M%S')}"
    suite_dir = work / "sqlancer_runs" / tag
    res = run_rq2_suite(
        jar=a.jar,
        suite_dir=suite_dir,
        configs=selected,
        timeout_seconds=timeout_seconds,
        reps=a.reps,
        num_queries=a.num_queries,
        num_threads=a.num_threads,
        memory_max=a.memory_max,
        parallel=not a.sequential,
        dry_run=a.dry_run,
    )
    print(json.dumps(res, indent=2))
    if a.fail_on_zlib_abort and res.get("summary") and res["summary"].get("zlib_aborts", 0) > 0:
        raise SystemExit(f"Detected {res['summary']['zlib_aborts']} ZLIB/punch-hole compression aborts.")
    return 0


def _cmd_analyze(a: argparse.Namespace) -> int:
    report = analyze_directory(
        input_dir=a.input_dir,
        default_engine=a.engine,
        default_oracle=a.oracle,
        copy_smoke_dir=a.copy_smoke_dir,
    )
    if a.csv_out:
        write_runs_csv(report["reps"], a.csv_out)
    if a.bugs_csv_out:
        write_results_csv(report["unique_bugs"], a.bugs_csv_out)
    if a.json_out:
        a.json_out.parent.mkdir(parents=True, exist_ok=True)
        a.json_out.write_text(json.dumps(report, indent=2) + "\n")
    if a.tex_out:
        a.tex_out.parent.mkdir(parents=True, exist_ok=True)
        a.tex_out.write_text(format_rq2_latex_table(report["by_config"]))
    print(json.dumps(report, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    rp = sub.add_parser("run", help="Run controlled SQLancer baseline repetitions")
    rp.add_argument("--jar", type=Path, required=True)
    rp.add_argument("--engine", choices=sorted(ENGINES), required=True)
    rp.add_argument("--oracle", required=True, help="SQLancer oracle name (e.g. WHERE, TLPWhere, NoREC)")
    rp.add_argument("--timeout-seconds", type=int, default=600)
    rp.add_argument("--allow-long", action="store_true", help="Required for runs > 600s (e.g. 12h RQ2/RQ3 runs)")
    rp.add_argument("--reps", type=int, default=1)
    rp.add_argument("--num-threads", type=int, default=1)
    rp.add_argument("--num-queries", type=int, default=None)
    rp.add_argument("--max-generated-databases", type=int, default=None)
    rp.add_argument("--memory-max", default="")
    rp.add_argument("--tag", default="")
    rp.add_argument("--host", default=None)
    rp.add_argument("--port", type=int, default=None)
    rp.add_argument("--username", default=None)
    rp.add_argument("--password", default=None)
    rp.add_argument("--extra-arg", action="append", default=[])
    rp.add_argument("--dry-run", action="store_true")

    ap_suite = sub.add_parser("suite", help="Run fixed RQ2 suite (TiDB DQP, MySQL DQP, PG NOREC)")
    ap_suite.add_argument("--jar", type=Path, required=True)
    ap_suite.add_argument("--hours", type=float, default=None, help="Wall-clock budget per rep in hours (e.g. 1 or 12)")
    ap_suite.add_argument("--timeout-seconds", type=int, default=RQ2_TIMEOUT_SECONDS)
    ap_suite.add_argument("--allow-long", action="store_true", help="Required for runs > 600s")
    ap_suite.add_argument("--reps", type=int, default=RQ2_REPS)
    ap_suite.add_argument("--num-queries", type=int, default=RQ2_NUM_QUERIES)
    ap_suite.add_argument("--num-threads", type=int, default=1)
    ap_suite.add_argument("--memory-max", default="")
    ap_suite.add_argument("--engines", nargs="+", choices=sorted(ENGINES), default=[])
    ap_suite.add_argument("--sequential", action="store_true", help="Run engines one after another instead of concurrently")
    ap_suite.add_argument("--tag", default="")
    ap_suite.add_argument("--fail-on-zlib-abort", action="store_true")
    ap_suite.add_argument("--dry-run", action="store_true")

    ap_an = sub.add_parser("analyze", help="Parse SQLancer logs, deduplicate, and export CSV/JSON")
    ap_an.add_argument("--input-dir", type=Path, required=True)
    ap_an.add_argument("--engine", choices=sorted(ENGINES), default="tidb")
    ap_an.add_argument("--oracle", default="unknown")
    ap_an.add_argument("--csv-out", type=Path, default=None, help="Per-run summary CSV")
    ap_an.add_argument("--bugs-csv-out", type=Path, default=None, help="Deduplicated unique bugs CSV")
    ap_an.add_argument("--json-out", type=Path, default=None)
    ap_an.add_argument("--tex-out", type=Path, default=None)
    ap_an.add_argument("--copy-smoke-dir", type=Path, default=None)

    args = ap.parse_args()
    if args.cmd == "run":
        return _cmd_run(args)
    if args.cmd == "suite":
        return _cmd_suite(args)
    return _cmd_analyze(args)


if __name__ == "__main__":
    raise SystemExit(main())

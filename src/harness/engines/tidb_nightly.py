"""TiDB master nightly: fetch the newest build and run it as a standalone server (unistore, no TiKV/PD).

    python harness/engines/tidb_nightly.py update     # download the newest nightly if it is newer than the installed one
    python harness/tidb_nightly.py start      # start the installed nightly on TIDB_PORT (default 4000) unless one answers
    python harness/tidb_nightly.py restart | stop | status   # restart wipes the store and checks that DDL works
    python harness/tidb_nightly.py ensure     # update, then (re)start so the server runs the newest nightly

Only the master nightly is fuzzed: releases lag master by months, so a release-only wrong result is usually fixed already.
Builds go to $FUZZ_WORK/engines/tidb-nightly/<build date>/ with a `current` symlink; the server writes its log there.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import runner  # noqa: E402

MIRROR = "https://tiup-mirrors.pingcap.com"
ROOT = runner.WORK / "engines" / "tidb-nightly"
CURRENT = ROOT / "current"
PIDFILE = ROOT / "server.pid"
# unistore data and TiDB temp files on disk, wiped at every start: with `-path ""` unistore used a /tmp folder, /tmp is a RAM
# disk (tmpfs) here, and a killed server left its folder behind (5.9 GB of RAM after two OOM kills on 2026-12-02)
DATA = ROOT / "data"
TMP = ROOT / "tmp"
PORT = int(os.environ.get("TIDB_PORT", "4000"))
STATUS_PORT = int(os.environ.get("TIDB_STATUS_PORT", str(PORT + 6080)))


def _get(path: str) -> bytes:
    with urllib.request.urlopen(MIRROR + path, timeout=120) as r:
        return r.read()


def latest() -> dict:
    """{'version', 'released', 'url'} of the newest linux/amd64 nightly in the tiup mirror."""
    snap = json.loads(_get("/snapshot.json"))["signed"]["meta"]["/tidb.json"]["version"]
    plats = json.loads(_get(f"/{snap}.tidb.json"))["signed"]["platforms"]["linux/amd64"]
    nightly = {k: v for k, v in plats.items() if "nightly" in k}
    if not nightly:
        raise RuntimeError("no nightly build in the tiup mirror")
    k = max(nightly, key=lambda x: nightly[x].get("released", ""))
    return {"version": k, "released": nightly[k].get("released", ""), "url": nightly[k]["url"]}


def installed() -> dict | None:
    try:
        return json.loads((CURRENT / "build.json").read_text())
    except (OSError, ValueError):
        return None


def update() -> tuple[dict, bool]:
    """Install the newest nightly unless it is installed already. Returns (build, changed).
    A PINNED file next to `current` freezes the build for the paper experiments (docs/paper/PINNED.md)."""
    if (ROOT / "PINNED").exists() and installed():
        return installed(), False
    new, cur = latest(), installed()
    if cur and cur.get("released") == new["released"]:
        return cur, False
    dest = ROOT / new["released"].replace(":", "")[:15]
    dest.mkdir(parents=True, exist_ok=True)
    tgz = dest / "tidb.tar.gz"
    with urllib.request.urlopen(MIRROR + new["url"], timeout=900) as r, open(tgz, "wb") as fh:
        shutil.copyfileobj(r, fh)
    with tarfile.open(tgz) as t:
        t.extract("tidb-server", dest, filter="data")
    tgz.unlink()
    new["git"] = subprocess.run([str(dest / "tidb-server"), "-V"], capture_output=True, text=True).stdout.strip().splitlines()
    (dest / "build.json").write_text(json.dumps(new, indent=1))
    tmp = ROOT / "current.tmp"
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(dest.name)
    tmp.replace(CURRENT)
    return new, True


def _answers() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{STATUS_PORT}/status", timeout=3).read()
        return True
    except OSError:
        return False


def _pid() -> int | None:
    try:
        pid = int(PIDFILE.read_text())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def mem_frac() -> float:
    """tidb-server RSS as a fraction of its MemoryMax cap (0 if unknown)."""
    try:
        pid = int((ROOT / "server.pid").read_text().split()[0])
        rss = int(next(l for l in open(f"/proc/{pid}/status") if l.startswith("VmRSS")).split()[1]) * 1024
        cap = os.environ.get("SLDF_TIDB_MEM", "2G")
        cap_b = float(cap[:-1]) * {"K": 2**10, "M": 2**20, "G": 2**30}[cap[-1].upper()] if cap[-1].isalpha() else float(cap)
        return rss / cap_b
    except Exception:  # noqa: BLE001
        return 0.0


def healthy(timeout: int = 15, mem_limit: float = 0.7) -> bool:
    """/status can answer while DDL is hung (2026-12-02: every CREATE DATABASE hung for 80 min after /tmp filled up).
    Also unhealthy near the memory cap: per-case CREATE/DROP DATABASE (about 68K DDL jobs/h in tidb5) kept the heap at
    ~90% of the hard limit, so GC thrashed, the memory arbitrator killed queries, and a 1500-case run took 65 min."""
    if mem_frac() > mem_limit:
        return False
    try:
        import pymysql
        c = pymysql.connect(host="127.0.0.1", port=PORT, user="root", autocommit=True, connect_timeout=timeout,
                            read_timeout=timeout, write_timeout=timeout)
        k = c.cursor()
        k.execute("DROP DATABASE IF EXISTS sldf_health"); k.execute("CREATE DATABASE sldf_health"); k.execute("DROP DATABASE sldf_health")
        c.close()
        return True
    except Exception:                                                            # noqa: BLE001
        return False


def start(wait: float = 90) -> None:
    if _answers():
        return
    exe = CURRENT / "tidb-server"
    if not exe.exists():
        raise FileNotFoundError(f"{exe} missing: run `tidb_nightly.py update` first")
    for d in (DATA, TMP):                    # nothing answers, so no live server owns them (an OOM kill never runs stop())
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    # memory cap (cgroup via systemd --user, no root), as pg_server.sh does: an uncapped server helped hang the PC once
    scope = (["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", f"MemoryMax={os.environ.get('SLDF_TIDB_MEM', '2G')}",
              "-p", "MemorySwapMax=0"] if shutil.which("systemd-run") else [])
    p = subprocess.Popen(scope + [str(exe), "-store", "unistore", "-path", str(DATA), "-P", str(PORT), "-status", str(STATUS_PORT),
                          "-log-file", str(CURRENT / "tidb.log"), "-log-slow-query", str(CURRENT / "tidb-slow.log")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, env={**os.environ, "TMPDIR": str(TMP)})
    PIDFILE.write_text(str(p.pid))
    t0 = time.time()
    while time.time() - t0 < wait:
        if _answers():
            return
        if p.poll() is not None:
            raise RuntimeError(f"tidb-server exited with {p.returncode}; see {CURRENT / 'tidb.log'}")
        time.sleep(1)
    raise TimeoutError("tidb-server did not answer within %d s" % wait)


def stop() -> None:
    pid = _pid()
    if pid is None:
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(30):
        if _pid() is None:
            break
        time.sleep(1)
    else:
        os.kill(pid, signal.SIGKILL)
    PIDFILE.unlink(missing_ok=True)


# The hunt creates and drops a database per case (about 68K DDL jobs/h in tidb5): cap the caches that grow with the number of
# schema objects and stop background auto-analyze, so the heap stays well below the MemoryMax cap. Global variables live in
# the store, which start() wipes, so they are set after every start.
TUNING = ["SET GLOBAL tidb_schema_cache_size = 67108864", "SET GLOBAL tidb_stats_cache_mem_quota = 134217728",
          "SET GLOBAL tidb_enable_auto_analyze = OFF"]


def tune() -> None:
    import pymysql
    c = pymysql.connect(host="127.0.0.1", port=PORT, user="root", autocommit=True, connect_timeout=15)
    for q in TUNING:
        c.cursor().execute(q)
    c.close()


def fresh(log=print) -> None:
    """Restart (frees the in-memory store) and check that DDL works; one more restart if it does not."""
    for attempt in (1, 2):
        stop()
        start()
        if healthy():
            tune()
            return
        log(f"tidb: DDL health check failed after restart {attempt}")
    raise RuntimeError("tidb-server answers /status but DDL does not work after 2 restarts")


def ensure() -> dict:
    """The server answers and runs the newest nightly (restarted if a newer one was installed)."""
    build, changed = update()
    if changed:
        stop()
    start()
    return build


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["update", "start", "stop", "restart", "status", "ensure", "latest"])
    a = ap.parse_args()
    if a.cmd == "latest":
        print(json.dumps(latest(), indent=1))
    elif a.cmd == "update":
        build, changed = update()
        print(("installed " if changed else "up to date: ") + build["version"], build["released"])
    elif a.cmd == "start":
        start()
    elif a.cmd == "stop":
        stop()
    elif a.cmd == "restart":
        fresh()
    elif a.cmd == "ensure":
        print("running", ensure()["released"])
    if a.cmd in ("status", "start", "restart", "ensure"):
        print(json.dumps({"installed": installed(), "pid": _pid(), "answers": _answers(), "ddl_ok": healthy(), "port": PORT}, indent=1))


if __name__ == "__main__":
    main()

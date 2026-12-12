#!/usr/bin/env bash
# One-command runner for ISSTA 2027 RQ2 SQLancer baseline runs on Linux.
# Defaults: TiDB DQP, MySQL DQP, PostgreSQL NOREC; --num-queries 5000; 12h x 3 reps;
# fresh server + fresh data dir per rep, query logging on (--log-each-select true),
# systemd-run MemoryMax=2G + -XX:MaxRAMPercentage=75, sleep-inhibited when supported.
#
# Examples:
#   bash src/harness/run_sqlancer_rq2.sh                     # full 12h x 3 reps
#   bash src/harness/run_sqlancer_rq2.sh --hours 1 --reps 1  # 1h dry run on Linux PC
#   bash src/harness/run_sqlancer_rq2.sh --dry-run           # write meta.json without running DBs
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HERE/../.." && pwd)"

export FUZZ_WORK="${FUZZ_WORK:-$HOME/fuzzwork}"
export SLDF_PG_HOME="${SLDF_PG_HOME:-$FUZZ_WORK/pg}"
export SLDF_PG_PORT="${SLDF_PG_PORT:-5499}"

JAR="${SQLANCER_JAR:-$FUZZ_WORK/sqlancer/target/sqlancer-2.0.0.jar}"
if [ ! -f "$JAR" ]; then
  echo "SQLancer jar not found at: $JAR (set SQLANCER_JAR or build under \$FUZZ_WORK/sqlancer)" >&2
  exit 2
fi

if command -v systemctl >/dev/null 2>&1; then
  for q in hunt-queue-tidb hunt-queue-mysql hunt-queue-pg; do
    if systemctl --user is-active -q "$q" 2>/dev/null; then
      echo "$q is currently active; stop lab hunts first (src/harness/hunts.sh stop)" >&2
      exit 1
    fi
  done
fi

INHIBIT=()
if command -v systemd-inhibit >/dev/null 2>&1; then
  INHIBIT=(systemd-inhibit --what=sleep:idle:handle-lid-switch --who=sqlancer-rq2 --why="ISSTA RQ2 baseline")
fi

exec "${INHIBIT[@]+"${INHIBIT[@]}"}" \
  python3 "$HERE/sqlancer_bench.py" suite \
    --jar "$JAR" \
    --allow-long \
    "$@"

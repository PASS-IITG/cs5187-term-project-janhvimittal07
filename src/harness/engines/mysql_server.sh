#!/usr/bin/env bash
# MySQL target for SLDF: the newest released MySQL (26.10.0.1, Oracle's minimal tarball) or a debug build of the same
# source (assertions on), as a private server: data dir under $MY_HOME, localhost only, no sudo.
#
#   bash src/harness/engines/mysql_server.sh init          # initialize the data dir (root without password, local only)
#   bash src/harness/engines/mysql_server.sh start|stop|status|log
#   SLDF_MY_BUILD=debug bash ... start                     # the debug build (MY_DEBUG_BIN) instead of the release
#
# MySQL publishes no nightly builds and pushes its source to GitHub only at releases (trunk == the newest release tag),
# so the newest release is the newest public code. Ubuntu 26.04 renamed libaio.so.1 to libaio.so.1t64: $MY_HOME/lib holds a
# symlink, used through LD_LIBRARY_PATH.
set -euo pipefail
MY_HOME=${SLDF_MY_HOME:-$HOME/fuzzwork/engines/mysql-26.10}
REL_BIN=$MY_HOME/mysql-26.10.0.1-linux-glibc2.28-x86_64-minimal/bin
[ -d "$REL_BIN" ] || [ ! -d "$MY_HOME/mysql-26.10.0.1-macos15-arm64/bin" ] || REL_BIN=$MY_HOME/mysql-26.10.0.1-macos15-arm64/bin
MY_DEBUG_BIN=${MY_DEBUG_BIN:-$HOME/fuzzwork/engines/mysql-build/build/runtime_output_directory}
BUILD=${SLDF_MY_BUILD:-release}
BIN=$([ "$BUILD" = debug ] && echo "$MY_DEBUG_BIN" || echo "$REL_BIN")
DATA=$MY_HOME/data-$BUILD
RUN=$MY_HOME/run
PORT=${SLDF_MY_PORT:-3307}
export LD_LIBRARY_PATH=$MY_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
mkdir -p "$RUN"

case "${1:-}" in
  init)
    [ -d "$DATA" ] || "$BIN/mysqld" --no-defaults --initialize-insecure --datadir="$DATA" --basedir="$(dirname "$BIN")" \
        --log-error="$MY_HOME/init-$BUILD.log"
    bash "$0" start
    "${PY:-$HOME/fuzzwork/.venv/bin/python}" - "$RUN/mysqld-$BUILD.sock" <<'EOF' 2>/dev/null || echo "create the fuzz user by hand: CREATE USER 'fuzz'@'localhost' IDENTIFIED BY 'fuzz'"
import sys, subprocess
sql = "CREATE USER IF NOT EXISTS 'fuzz'@'localhost' IDENTIFIED BY 'fuzz'; CREATE USER IF NOT EXISTS 'fuzz'@'127.0.0.1' IDENTIFIED BY 'fuzz'; GRANT ALL ON *.* TO 'fuzz'@'localhost'; GRANT ALL ON *.* TO 'fuzz'@'127.0.0.1';"
import pymysql
c = pymysql.connect(unix_socket=sys.argv[1], user="root", autocommit=True)
for s in sql.split(";"):
    if s.strip(): c.cursor().execute(s)
EOF
    ;;
  start)
    if [ -S "$RUN/mysqld-$BUILD.sock" ] && bash "$0" status >/dev/null 2>&1; then echo "already running"; exit 0; fi
    # memory cap (cgroup via systemd --user, no root), as pg_server.sh does
    SCOPE=(); command -v systemd-run >/dev/null && systemd-run --user --scope --quiet true 2>/dev/null && \
      SCOPE=(systemd-run --user --scope --quiet --collect --expand-environment=no -p MemoryMax="${SLDF_MY_MEM:-2G}" -p MemorySwapMax=1G)
    "${SCOPE[@]+"${SCOPE[@]}"}" "$BIN/mysqld" --no-defaults --datadir="$DATA" --basedir="$(dirname "$BIN")" --port="$PORT" \
        --bind-address=127.0.0.1 --socket="$RUN/mysqld-$BUILD.sock" --mysqlx=OFF --pid-file="$RUN/mysqld-$BUILD.pid" \
        --log-error="$MY_HOME/server-$BUILD.log" --innodb-buffer-pool-size=256M --max-connections=50 \
        --innodb-flush-log-at-trx-commit=0 --sync-binlog=0 --skip-log-bin > /dev/null 2>&1 &
    for _ in $(seq 1 60); do [ -S "$RUN/mysqld-$BUILD.sock" ] && break; sleep 1; done
    bash "$0" status ;;
  stop) if [ -f "$RUN/mysqld-$BUILD.pid" ]; then pid=$(cat "$RUN/mysqld-$BUILD.pid"); kill "$pid" 2>/dev/null || true
          for _ in $(seq 1 60); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done; fi ;;
  fresh)  # CI rule: a brand-new data dir (no SET GLOBAL left over from earlier runs or other tools), then init + start
    bash "$0" stop; rm -rf "$DATA" "$RUN/mysqld-$BUILD.sock" "$RUN/mysqld-$BUILD.pid" "$RUN/globals-fresh-$BUILD.json"; bash "$0" init
    # snapshot of the stock global values: the judge (myproto.py) refuses to run if any later differs
    "${PY:-$HOME/fuzzwork/.venv/bin/python}" - "$RUN/mysqld-$BUILD.sock" "$RUN/globals-fresh-$BUILD.json" <<'EOF'
import sys, json, pymysql
c = pymysql.connect(unix_socket=sys.argv[1], user="root").cursor(); c.execute("SHOW GLOBAL VARIABLES")
json.dump(dict(c.fetchall()), open(sys.argv[2], "w"))
EOF
    ;;
  status) [ -f "$RUN/mysqld-$BUILD.pid" ] && kill -0 "$(cat "$RUN/mysqld-$BUILD.pid")" && echo "running ($BUILD, port $PORT, pid $(cat "$RUN/mysqld-$BUILD.pid"))" ;;
  log) grep -n -E "Assertion|assert|signal|crash" "$MY_HOME/server-$BUILD.log" | tail -20 ;;
  *) sed -n 2,11p "$0"; exit 2 ;;
esac

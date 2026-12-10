#!/usr/bin/env bash
# PostgreSQL target for SLDF: a local assertion-enabled build of REL_19_0, a private server on a unix socket only.
#
#   bash src/harness/engines/pg_server.sh build     # configure + make -j4 + install into $PG_HOME/inst (needs bison, flex)
#   bash src/harness/engines/pg_server.sh init      # initdb into $PG_HOME/data, create database sldf
#   bash src/harness/engines/pg_server.sh start|stop|status|log
#
# No sudo, no network listener (listen_addresses=''), fsync off (test data only). --enable-cassert turns internal
# inconsistencies into assertion TRAPs (backend crash + "TRAP:" line in the log), the cheapest PostgreSQL bugs to see.
set -euo pipefail
PG_HOME=${SLDF_PG_HOME:-$HOME/cs5187/pg}
SRC=$PG_HOME/src-19/postgresql-19.0   # release tarball (checksum verified); the git history for rule cards is in $PG_HOME/postgres (blobless clone at REL_19_0)
BUILD=$PG_HOME/build-19
INST=$PG_HOME/inst
DATA=$PG_HOME/data
RUN=$PG_HOME/run
PORT=5499
export PATH=$INST/bin:$PATH
# bison/flex/m4 unpacked without root (apt download + dpkg-deb -x) when the system has none
TOOLS=$PG_HOME/tools/root
if [ -x "$TOOLS/usr/bin/bison" ]; then export PATH=$PATH:$TOOLS/usr/bin BISON_PKGDATADIR=$TOOLS/usr/share/bison M4=$TOOLS/usr/bin/m4; fi

case "${1:-}" in
  build)
    for t in bison flex perl gcc make; do command -v $t >/dev/null || { echo "missing: $t (sudo apt install bison flex)"; exit 1; }; done
    mkdir -p "$BUILD"; cd "$BUILD"
    [ -f config.status ] || "$SRC/configure" --prefix="$INST" --enable-cassert --enable-debug --without-icu --without-readline \
        CFLAGS="-O2 -g" > configure.log 2>&1
    make -j4 -s > make.log 2>&1
    make -s install > install.log 2>&1
    "$INST/bin/postgres" --version ;;
  init)
    [ -d "$DATA" ] || initdb -D "$DATA" -A trust -E UTF8 --locale=C.UTF-8 > "$PG_HOME/initdb.log"
    mkdir -p "$RUN"
    bash "$0" start
    createdb -h "$RUN" -p $PORT sldf 2>/dev/null || true
    psql -h "$RUN" -p $PORT -d sldf -Atc "select version()" 2>/dev/null || echo "(no psql: built --without-readline is fine, psql still exists)";;
  start)
    mkdir -p "$RUN"
    # memory cap (cgroup via systemd --user, no root): WSL on this laptop may otherwise grow until Windows itself runs out of
    # RAM and kills the whole VM. The cap includes page cache; the server's children inherit the scope. SLDF_PG_MEM to change.
    SCOPE=(); command -v systemd-run >/dev/null && systemd-run --user --scope --quiet true 2>/dev/null && \
      SCOPE=(systemd-run --user --scope --quiet --collect --expand-environment=no -p MemoryMax="${SLDF_PG_MEM:-1536M}" -p MemorySwapMax=1G)
    "${SCOPE[@]+"${SCOPE[@]}"}" pg_ctl -D "$DATA" -l "$PG_HOME/server.log" -w start -o "-k $RUN -p $PORT -c listen_addresses='${SLDF_PG_LISTEN:-}' -c fsync=off \
      -c synchronous_commit=off -c full_page_writes=off -c max_connections=20 -c shared_buffers=128MB \
      -c restart_after_crash=on -c autovacuum=off -c log_min_messages=warning -c max_parallel_workers=2 -c temp_file_limit=2GB" ;;
  stop) pg_ctl -D "$DATA" -m fast stop ;;
  fresh)  # CI rule: a brand-new cluster (no ALTER SYSTEM / leftovers from earlier runs), then init + start
    pg_ctl -D "$DATA" -m fast stop 2>/dev/null || true; rm -rf "$DATA"; bash "$0" init ;;
  status) pg_ctl -D "$DATA" status ;;
  log) grep -n -E "TRAP|terminated by signal|PANIC" "$PG_HOME/server.log" | tail -20 ;;
  *) sed -n 2,9p "$0"; exit 2 ;;
esac

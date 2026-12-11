#!/usr/bin/env bash
# Run hunts one after another on one engine, waiting out LLM usage limits instead of stopping.
#   CLAUDE_CONFIG_DIR=~/.claude-hunt FUZZ_WORK=~/fuzzwork SLDF_ENGINE=tidb nohup src/harness/queue_hunts.sh JOBS_FILE > q.log 2>&1 &
# JOBS_FILE: one hunt per line, the hunt_loop.py arguments (must include --run NAME); '#' lines are skipped.
# A hunt that stops on a usage limit ("hit your ... limit" near the end of its RUN_LOG) is resumed (same --run: the ledger
# keeps progress) after SLEEP_ON_LIMIT seconds; any other stop moves on to the next line.
# WAIT_PID: wait for this process to exit first (for example a job that uses the same database server).
# ACCOUNTS: colon-separated Claude config dirs to rotate through on a usage limit ("default" = ~/.claude, the personal login),
#   e.g. ACCOUNTS=$HOME/.claude-hunt:default. Only when every account has hit its limit in a row does the queue sleep.
# Normally started through hunts.sh (one systemd service per engine, so `hunts.sh stop` ends everything at once).
# Finished runs are recorded in $FUZZ_WORK/queues/done.txt and skipped when the queue is started again.
set -uo pipefail
: "${FUZZ_WORK:?set FUZZ_WORK}" "${SLDF_ENGINE:?set SLDF_ENGINE}"
JOBS="$1"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PY:-$FUZZ_WORK/.venv/bin/python}"
SLEEP_ON_LIMIT="${SLEEP_ON_LIMIT:-1800}"
DONE="$FUZZ_WORK/queues/done.txt"
IFS=: read -r -a ACCTS <<<"${ACCOUNTS:-${CLAUDE_CONFIG_DIR:-default}}"
ai=0; limited=0
use_account() { if [ "${ACCTS[$ai]}" = default ]; then unset CLAUDE_CONFIG_DIR; else export CLAUDE_CONFIG_DIR="${ACCTS[$ai]}"; fi; }
use_account
if [ -n "${WAIT_PID:-}" ]; then
  echo "$(date +%F\ %T) waiting for pid $WAIT_PID"
  while kill -0 "$WAIT_PID" 2>/dev/null; do sleep 60; done
fi
# CI rule: every hunt starts on a freshly started server with a brand-new data dir (2026-12-10: SQLancer's SET GLOBALs on a
# shared, week-old MySQL server made a switch-dependent bug look like a default-settings bug).
fresh_server() {
  echo "$(date '+%F %T') $run: fresh $SLDF_ENGINE server"
  case "$SLDF_ENGINE" in
    tidb)     (cd "$HERE/.." && "$PY" harness/engines/tidb_nightly.py restart > /dev/null) ;;
    mysql)    bash "$HERE/engines/mysql_server.sh" fresh > /dev/null ;;
    postgres) bash "$HERE/engines/pg_server.sh" fresh > /dev/null ;;
  esac
}
while IFS= read -r line; do
  [[ -z "$line" || "$line" == \#* ]] && continue
  run=$(sed -E 's/.*--run[ =]([^ ]+).*/\1/' <<<"$line")
  grep -qx "$run" "$DONE" 2>/dev/null && continue
  for attempt in $(seq 1 20); do
    echo "$(date +%F\ %T) start $run (attempt $attempt, account ${ACCTS[$ai]}): $line"
    # shellcheck disable=SC2086
    fresh_server || { echo "$(date '+%F %T') $run: fresh server failed, skipped"; continue; }
    if [ -n "${INVOCATION_ID:-}" ]; then  # already inside a capped systemd service (hunts.sh): run directly
      (cd "$HERE/.." && "$PY" harness/hunt_loop.py $line)
    else
      (cd "$HERE/.." && systemd-run --user --scope --quiet --collect -p MemoryMax="${HUNT_MEM:-6G}" "$PY" harness/hunt_loop.py $line)
    fi
    log=$(ls -t "$FUZZ_WORK"/results/*/hunt/"$run"/RUN_LOG.md "$FUZZ_WORK"/results/hunt/"$run"/RUN_LOG.md 2>/dev/null | head -1)
    if tail -n 8 "$log" 2>/dev/null | grep -qiE "hit your .*limit|usage limit|rate limit"; then
      limited=$((limited + 1)); ai=$(( (ai + 1) % ${#ACCTS[@]} )); use_account
      if [ "$limited" -ge "${#ACCTS[@]}" ]; then
        echo "$(date +%F\ %T) $run: every account is at its limit; sleeping $SLEEP_ON_LIMIT s"; sleep "$SLEEP_ON_LIMIT"; limited=0
      else
        echo "$(date +%F\ %T) $run stopped on a usage limit; switching to account ${ACCTS[$ai]}"
      fi
      continue
    fi
    limited=0
    echo "$run" >> "$DONE"
    echo "$(date +%F\ %T) $run finished"
    break
  done
done < "$JOBS"
echo "$(date +%F\ %T) queue done"
HUNT_SELF=$([ "$SLDF_ENGINE" = postgres ] && echo pg || echo "$SLDF_ENGINE") bash "$HERE/hunts.sh" inhibit-off-if-idle

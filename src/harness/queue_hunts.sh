#!/usr/bin/env bash
# Run hunts one after another on one engine, waiting out LLM usage limits instead of stopping.
#   CLAUDE_CONFIG_DIR=~/.claude-hunt FUZZ_WORK=~/fuzzwork SLDF_ENGINE=tidb nohup src/harness/queue_hunts.sh JOBS_FILE > q.log 2>&1 &
# JOBS_FILE: one hunt per line, the hunt_loop.py arguments (must include --run NAME); '#' lines are skipped.
# A hunt that stops on a usage limit ("hit your ... limit" near the end of its RUN_LOG) is resumed (same --run: the ledger
# keeps progress) after SLEEP_ON_LIMIT seconds; any other stop moves on to the next line.
# WAIT_PID: wait for this process to exit first (for example a job that uses the same database server).
set -uo pipefail
: "${FUZZ_WORK:?set FUZZ_WORK}" "${SLDF_ENGINE:?set SLDF_ENGINE}"
JOBS="$1"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PY:-$FUZZ_WORK/.venv/bin/python}"
SLEEP_ON_LIMIT="${SLEEP_ON_LIMIT:-1800}"
if [ -n "${WAIT_PID:-}" ]; then
  echo "$(date +%F\ %T) waiting for pid $WAIT_PID"
  while kill -0 "$WAIT_PID" 2>/dev/null; do sleep 60; done
fi
while IFS= read -r line; do
  [[ -z "$line" || "$line" == \#* ]] && continue
  run=$(sed -E 's/.*--run[ =]([^ ]+).*/\1/' <<<"$line")
  for attempt in $(seq 1 20); do
    echo "$(date +%F\ %T) start $run (attempt $attempt): $line"
    # shellcheck disable=SC2086
    (cd "$HERE/.." && systemd-run --user --scope --quiet --collect -p MemoryMax="${HUNT_MEM:-6G}" "$PY" harness/hunt_loop.py $line)
    log=$(ls -t "$FUZZ_WORK"/results/*/hunt/"$run"/RUN_LOG.md "$FUZZ_WORK"/results/hunt/"$run"/RUN_LOG.md 2>/dev/null | head -1)
    if tail -n 8 "$log" 2>/dev/null | grep -qiE "hit your .*limit|usage limit|rate limit"; then
      echo "$(date +%F\ %T) $run stopped on a usage limit; sleeping $SLEEP_ON_LIMIT s"
      sleep "$SLEEP_ON_LIMIT"
      continue
    fi
    echo "$(date +%F\ %T) $run finished"
    break
  done
done < "$JOBS"
echo "$(date +%F\ %T) queue done"

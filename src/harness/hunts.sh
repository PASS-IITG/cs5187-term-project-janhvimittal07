#!/usr/bin/env bash
# Start, stop or inspect the hunt queues. Each engine's queue runs as one systemd user service (hunt-queue-ENGINE) under a
# memory cap; stopping the service ends the queue, its hunt and any LLM call in one step. Hunts resume from saved progress.
#   src/harness/hunts.sh start [tidb|mysql|pg ...]    (default: all three)
#   src/harness/hunts.sh stop  [tidb|mysql|pg ...]
#   src/harness/hunts.sh status
# Jobs: $FUZZ_WORK/queues/ENGINE.jobs (one hunt_loop.py argument line per hunt). Log: $FUZZ_WORK/queues/ENGINE.log.
# Accounts: ACCOUNTS (default ~/.claude-hunt, the lab login only; add :default to fall back to the personal one). Memory: HUNT_MEM (default 4G).
set -uo pipefail
FW="${FUZZ_WORK:-$HOME/fuzzwork}"; HERE="$(cd "$(dirname "$0")" && pwd)"
cmd="${1:-status}"; shift || true; engines="${*:-tidb mysql pg}"
envs() { case "$1" in
  tidb)  echo "SLDF_ENGINE=tidb" ;;
  mysql) echo "SLDF_ENGINE=mysql" ;;
  pg)    echo "SLDF_ENGINE=postgres SLDF_PG_HOME=$FW/pg SLDF_PG_CARDS=${PG_CARDS:-features}" ;;   # PG_CARDS=files: per-source-file cards with enable_* switches
  *) echo "unknown engine $1" >&2; exit 2 ;; esac; }
# Closing the lid suspended the laptop at 23:28 on 2026-12-10 and nothing ran overnight: while any queue runs, hold a
# sleep/idle/lid-switch inhibitor (user service hunt-inhibit). queue_hunts.sh drops it when the last queue finishes.
inhibit_on() { systemctl --user is-active -q hunt-inhibit || systemd-run --user --quiet --collect --unit=hunt-inhibit \
  systemd-inhibit --what=sleep:idle:handle-lid-switch --who=hunts --why="fuzzing hunts running" --mode=block sleep infinity; }
inhibit_off_if_idle() { for q in tidb mysql pg; do [ "$q" = "${HUNT_SELF:-}" ] && continue; systemctl --user is-active -q "hunt-queue-$q" && return; done
  systemctl --user stop hunt-inhibit 2>/dev/null; }
[ "$cmd" = inhibit-off-if-idle ] && { inhibit_off_if_idle; exit 0; }
for e in $engines; do
  u="hunt-queue-$e"
  case "$cmd" in
    start)
      systemctl --user is-active -q "$u" && { echo "$e: already running"; continue; }
      [ -f "$FW/queues/$e.jobs" ] || { echo "$e: no $FW/queues/$e.jobs"; continue; }
      set -- $(envs "$e")
      systemd-run --user --quiet --collect --unit="$u" -p MemoryMax="${HUNT_MEM:-4G}" \
        $(printf -- '--setenv=%s ' "$@" "FUZZ_WORK=$FW" "ACCOUNTS=${ACCOUNTS:-$HOME/.claude-hunt}" "HOME=$HOME" "PATH=$PATH") \
        bash -c "exec '$HERE/queue_hunts.sh' '$FW/queues/$e.jobs' >> '$FW/queues/$e.log' 2>&1" && echo "$e: started"; inhibit_on ;;
    stop) systemctl --user stop "$u" 2>/dev/null; echo "$e: stopped"; inhibit_off_if_idle ;;
    status) [ "$e" = tidb ] && echo "sleep/lid inhibitor: $(systemctl --user is-active hunt-inhibit)"; printf '%-6s %-9s %s\n' "$e" "$(systemctl --user is-active "$u")" "$(tail -n 1 "$FW/queues/$e.log" 2>/dev/null | cut -c1-110)" ;;
    *) echo "usage: hunts.sh start|stop|status [tidb mysql pg]"; exit 2 ;;
  esac
done

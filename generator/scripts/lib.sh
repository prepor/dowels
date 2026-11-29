# Shared stage runner for generator check scripts.
# Prints duration and 1-minute load average per stage, stopping on the first failure.
# Default mode budgets (AGENTS.md): <= 30 s per stage, <= 2 min per script.
# Opt-in --full mode comes only from the script's own --full argument, never an inherited FULL variable.
NODE="node --import ./deps.mjs"
FULL=""; case " $* " in *" --full "*) FULL=--full;; esac
now() { perl -MTime::HiRes=time -e 'printf "%.1f", time'; }
load() { sysctl -n vm.loadavg | awk '{print $2}'; }
T0=$(now)
LOG=$(mktemp)
trap 'rm -f "$LOG"' EXIT
# Kill any hung stage after WATCHDOG seconds (default 120; --full 3600).
step() {
  label=$1; shift
  l0=$(load); t=$(now)
  "$@" > "$LOG" 2>&1 &
  pid=$!
  limit=${WATCHDOG:-$([ -n "${FULL:-}" ] && echo 3600 || echo 120)}
  ( trap 'kill "$nap" 2>/dev/null; exit 0' TERM; sleep "$limit" & nap=$!; wait "$nap" || exit 0
    kill -TERM "$pid" 2>/dev/null && echo "STOPPED by the watchdog after $limit s" >> "$LOG" ) > /dev/null 2>&1 &
  dog=$!
  if wait "$pid"; then status=PASS; else code=$?; status=FAIL; [ "$code" -gt 128 ] && echo "killed by signal $((code - 128))" >> "$LOG"; fi
  kill "$dog" 2>/dev/null || true; wait "$dog" 2>/dev/null || true
  dt=$(perl -e "printf '%.1f', $(now) - $t")
  over=$(perl -e "print $dt > 30 ? ' OVER 30 s' : ''")
  if [ -n "$over" ] && [ -z "${FULL:-}" ] && [ "$status" = PASS ]; then status=FAIL; over="$over: the stage budget (AGENTS.md)"; fi
  tail -n "${TAIL:-4}" "$LOG" | sed 's/^/    /'
  pk=$(sed -n 's/.*page memory: peak RSS \([0-9.]*\) GB.*/\1/p' "$LOG" | tail -n 1)
  if [ -n "$pk" ] && perl -e "exit !($pk > ${PEAK:-0})"; then PEAK=$pk; PEAK_AT=$label; fi
  echo "$status $label ($dt s$over, load $l0 -> $(load))"
  [ "$status" = PASS ] || { echo "---- full log of $label"; cat "$LOG"; exit 1; }
}
done_all() {
  total=$(perl -e "printf '%.1f', $(now) - $T0")
  if [ -z "${FULL:-}" ] && perl -e "exit !($total > 120)"; then
    echo "FAIL $1 ($total s, OVER the 2 min script budget (AGENTS.md), load $(load))"; exit 1
  fi
  [ -n "${PEAK:-}" ] && echo "page memory: the script's peak RSS $PEAK GB (10^9 bytes, $PEAK_AT; each stage's whole process tree, limit 6 GB)"
  echo "ALL PASS $1 ($total s, load $(load))"
}

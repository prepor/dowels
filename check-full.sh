#!/bin/sh
# Every opt-in path, run for real, one at a time: the paths no default check runs (the --full sweeps, the explore
# sweeps, the site's full collision check). This list is the documented list of opt-in paths; the docs point here.
# Not a default gate and no time limit as a whole. Each line prints its result, its time, the peak memory of its whole
# process tree (sampled every 0.5 s) and of its largest process, and the load; a job over 6 GB fails. It goes on after
# a failure and exits 1 if any failed. Run it before a push that changes what these paths read (AGENTS.md). Needs what
# the default checks need (sh generator/scripts/setup.sh, FreeCAD, Google Chrome, sh web/setup.sh).
#   sh check-full.sh                 everything
#   sh check-full.sh <pattern>       only the jobs whose label contains <pattern> (grep -F), for one again
set -eu
cd "$(dirname "$0")"
ROOT=$(pwd)
NODE="node --import ./deps.mjs"
ONLY=${1:-}
LIMIT=6000000000                                   # bytes: 6 GB (10^9 bytes), the rule for every job
# over <tree KiB> <largest process bytes>: either over 6 x 10^9 bytes (the tree sampled in KiB, x 1024)
over() { perl -e "exit !($1 * 1024 > $LIMIT || $2 > $LIMIT)"; }
# its negatives and controls, every run: 6.0001 GB in the tree, 6.0001 GB in the largest process; exactly 6 GB is not over
if ! over 5859376 0 || ! over 0 6000000001 || over 5859375 6000000000; then echo "FAIL check-full.sh: the 6 GB rule's own test"; exit 1; fi
now() { perl -MTime::HiRes=time -e 'printf "%.1f", time'; }
load() { sysctl -n vm.loadavg | awk '{print $2}'; }
LOG=$(mktemp); TIMES=$(mktemp)
trap 'rm -f "$LOG" "$TIMES"' EXIT
T0=$(now); N=0; FAILED=0; FAILS=""
# the resident memory of a process and all its descendants, in KB
tree_kb() {
  ps -A -o pid=,ppid=,rss= | awk -v root="$1" '{ up[$1] = $2; kb[$1] = $3 }
    END { s = 0; for (p in up) { q = p; n = 0; while (q != root && q > 1 && n < 64) { q = up[q]; n++ } if (q == root) s += kb[p] } print s }'
}
# job <label> <folder> <command...>: one opt-in path
job() {
  label=$1; dir=$2; shift 2
  [ -n "$ONLY" ] && { case "$label" in *"$ONLY"*) ;; *) return 0;; esac; }
  N=$((N + 1)); l0=$(load); t=$(now)
  ( cd "$dir" && exec /usr/bin/time -l "$@" ) > "$LOG" 2> "$TIMES" &
  pid=$!; peak=0
  while kill -0 "$pid" 2>/dev/null; do
    kb=$(tree_kb "$pid"); [ "$kb" -gt "$peak" ] && peak=$kb
    sleep 0.5
  done
  if wait "$pid"; then status=PASS; else status=FAIL; fi
  dt=$(perl -e "printf '%.1f', $(now) - $t")
  topb=$(awk '/maximum resident set size/ { print $1 }' "$TIMES"); topb=${topb:-0}   # bytes (macOS /usr/bin/time -l)
  top=$(perl -e "printf '%.2f', $topb / 1e9")
  gb=$(perl -e "my \$t = $peak * 1024 / 1e9; my \$p = $topb / 1e9; printf '%.2f', \$p > \$t ? \$p : \$t")   # a short job: its sample may miss it
  # both measures against 6 x 10^9 bytes: the sampled tree (KiB x 1024) and the largest process's peak
  over=""; over "$peak" "$topb" && { status=FAIL; over=", OVER 6 GB (6 x 10^9 bytes)"; }
  last=$(grep -v -E '^\s*$' "$LOG" | tail -n 1 | cut -c1-140)
  echo "$status $label ($dt s, peak $gb GB tree, ${top:-?} GB largest process$over, load $l0 -> $(load)): $last"
  if [ "$status" = FAIL ]; then
    FAILED=$((FAILED + 1)); FAILS="$FAILS
  $label"
    echo "---- the last 40 lines of $label"; tail -n 40 "$LOG" | sed 's/^/    /'; grep -v -E '^\s+[0-9]+ ' "$TIMES" | tail -n 5 | sed 's/^/    /'
  fi
}
G=$ROOT/generator
# the generator's gates in their full modes (the sweeps every 0.25 mm, every pitch step and rod count)
job "generator/scripts/check.sh --full" "$G" sh scripts/check.sh --full
job "generator/scripts/check-rail.sh --full" "$G" sh scripts/check-rail.sh --full
job "generator/scripts/check-accessories.sh --full" "$G" sh scripts/check-accessories.sh --full
# the explore sweeps: where the rules stop holding
job "generator/src/sweep.ts --family hook-clamp --explore" "$G" $NODE src/sweep.ts --family hook-clamp --explore
job "generator/src/sweep.ts --family rail --explore" "$G" $NODE src/sweep.ts --family rail --explore
# the site's own full mode
job "web/check.sh --full" "$ROOT/web" sh check.sh --full
total=$(perl -e "printf '%.1f', $(now) - $T0")
[ "$N" -gt 0 ] || { echo "FAIL check-full.sh: no job's label contains '$ONLY': a run of nothing is never a pass"; exit 1; }
SUB=""; [ -n "$ONLY" ] && SUB=" (a subset: the jobs whose label contains '$ONLY')"
if [ "$FAILED" -gt 0 ]; then echo "FAIL check-full.sh: $FAILED of $N failed ($total s)$SUB:$FAILS"; exit 1; fi
echo "ALL PASS check-full.sh: $N jobs ($total s, load $(load))$SUB"

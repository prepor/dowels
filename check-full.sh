#!/bin/sh
# Every opt-in path, run for real, one at a time: the paths no default check runs (the --full sweeps and audits,
# parity.sh --full with the band adapter, the explore sweeps, brep.py --no-cache, u_holder_check.py --fresh, the
# accessories' own groups, the study tools). This list is the documented list of opt-in paths; the docs point here.
# Not a default gate and no time limit as a whole (about 1 to 2 hours on the M5 Pro). Each line prints its result, its
# time, the peak memory of its whole process tree (sampled every 0.5 s) and of its largest process, and the load; a
# job over 6 GB fails. It goes on after a failure and exits 1 if any failed. Run it before a push that changes what
# these paths read (AGENTS.md, CONTRIBUTING.md). Needs what the default checks need (sh generator/setup.sh, FreeCAD,
# Google Chrome, sh web/setup.sh).
#   sh check-full.sh                 everything
#   sh check-full.sh <pattern>       only the jobs whose label contains <pattern> (grep -F), for one again
# Left out: none of the opt-in paths; the default checks are not repeated here (run them as AGENTS.md says), nor the
# renders (scripts/*_render.py, rail_clamp.py --render), which make drawings and check nothing.
set -eu
cd "$(dirname "$0")"
ROOT=$(pwd)
FC=/Applications/FreeCAD.app/Contents/Resources/bin/python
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
# the generator's gates in their full modes (the sweeps every 0.25 mm, every pitch, the U and Ring regions, the
# B-rep parity with the shift controls and the swept parts' XOR, the band parts through the wall clamp's own check)
job "generator/check.sh --full" "$G" sh check.sh --full
job "generator/check-rail.sh --full" "$G" sh check-rail.sh --full
job "generator/check-accessories.sh --full" "$G" sh check-accessories.sh --full
job "generator/check-u-holder.sh --full" "$G" sh check-u-holder.sh --full
job "generator/check-ring-holder.sh --full" "$G" sh check-ring-holder.sh --full
job "generator/parity.sh --full" "$G" sh parity.sh --full
# the explore sweeps (where the rules stop holding) and the parity's FreeCAD side measured afresh
job "generator/src/sweep.ts --family hook-clamp --explore" "$G" $NODE src/sweep.ts --family hook-clamp --explore
job "generator/src/sweep.ts --family rail --explore" "$G" $NODE src/sweep.ts --family rail --explore
job "generator/parity/brep.py --family band --no-cache" "$G" $FC -B parity/brep.py --family band --no-cache
# the accessories' own budgeted groups (no default script runs them), then their full forms
for g in build parity parity-mesh hooks ring-holder ring-entry calibration-build calibration-check calibration-fits; do
  job "generator/src/families/accessories/run.py $g" "$G" python3 -B src/families/accessories/run.py $g
done
for e in loose tight; do
  job "generator/src/families/accessories/run.py calibration-fits --endpoint $e" "$G" python3 -B src/families/accessories/run.py calibration-fits --endpoint $e
done
for g in hooks ring-holder ring-entry; do
  job "generator/src/families/accessories/run.py $g --full" "$G" python3 -B src/families/accessories/run.py $g --full
done
# the FreeCAD checks' exhaustive reference sweeps, and the U holder's audit with no saved result
job "scripts/check.py --full" "$ROOT" $FC -B scripts/check.py --full
job "scripts/accessories_check.py --full" "$ROOT" $FC -B scripts/accessories_check.py --full
job "scripts/wall_clamp_check.py --full" "$ROOT" $FC -B scripts/wall_clamp_check.py --full
job "scripts/rail_clamp_check.py --full" "$ROOT" $FC -B scripts/rail_clamp_check.py --full
job "scripts/integrate.py --full" "$ROOT" $FC -B scripts/integrate.py --full
job "scripts/u_holder_check.py --fresh" "$ROOT" $FC -B scripts/u_holder_check.py --fresh
# the study tools (not gates: they run, and their outputs are read by people)
job "generator/src/families/accessories/u_sweep_summary.py" "$G" python3 -B src/families/accessories/u_sweep_summary.py
job "generator/src/families/accessories/fe_mesh_noise.py <out>/holders/u-default.step" "$G" $FC -B src/families/accessories/fe_mesh_noise.py "${DOWEL_OUT:-out}/holders/u-default.step"
job "generator/parity/collect.py" "$G" python3 -B parity/collect.py
job "generator/demo/shots.mjs --pages" "$G" $NODE demo/shots.mjs --pages
job "generator/demo/shots.mjs" "$G" $NODE demo/shots.mjs
job "generator/demo/shots.mjs --steps" "$G" $NODE demo/shots.mjs --steps
job "generator/demo/shots.mjs --copy" "$G" $NODE demo/shots.mjs --copy
job "generator/demo/timing.mjs --runs 2" "$G" $NODE demo/timing.mjs --runs 2
job "generator/demo/timing.mjs --ahead" "$G" $NODE demo/timing.mjs --ahead
# the site's own full mode
job "web/check.sh --full" "$ROOT/web" sh check.sh --full
total=$(perl -e "printf '%.1f', $(now) - $T0")
[ "$N" -gt 0 ] || { echo "FAIL check-full.sh: no job's label contains '$ONLY': a run of nothing is never a pass"; exit 1; }
SUB=""; [ -n "$ONLY" ] && SUB=" (a subset: the jobs whose label contains '$ONLY')"
if [ "$FAILED" -gt 0 ]; then echo "FAIL check-full.sh: $FAILED of $N failed ($total s)$SUB:$FAILS"; exit 1; fi
echo "ALL PASS check-full.sh: $N jobs ($total s, load $(load))$SUB"

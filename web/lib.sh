# Shared by setup.sh, py.sh and check.sh. The site's Python is a venv pinned by requirements.txt, outside the
# checkout (like the generator's ~/.cache/dowel-replicad); so are the pipeline's specs, extracts and check caches.
# DOWEL_WEB_CACHE overrides ~/.cache/dowel-web.
# this folder, wherever the script that sources it was run from (check.sh has already changed into it; py.sh and
# setup.sh have not)
WEB=$(cd "$(dirname "$0")" 2>/dev/null && [ -f lib.sh ] && pwd || { [ -f lib.sh ] && pwd; })
CACHE=${DOWEL_WEB_CACHE:-$HOME/.cache/dowel-web}
VENV=$CACHE/venv
PY=$VENV/bin/python
PYTHON_VERSION=3.14.7
FC=/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
export PYTHONDONTWRITEBYTECODE=1                 # no __pycache__ in the checkout
stamp() { printf 'python %s\n' "$PYTHON_VERSION"; shasum -a 256 < "$WEB/requirements.txt"; }
# the venv is the one requirements.txt pins, asked of the interpreter itself (venv_check.py: its Python version, every
# installed distribution and its files; about 0.05 s), and setup.sh built it from requirements.txt as it is now (the
# stamp, an extra check). Exits with every problem found. venv_negatives.sh holds its negatives.
need_venv() {
  if [ -x "$PY" ]; then
    why=$("$PY" -I -S "$WEB/venv_check.py" "$WEB/requirements.txt" "$PYTHON_VERSION" 2>&1) || why=${why:-"venv_check.py failed"}
  else
    why="no interpreter at $PY"
  fi
  [ "$(cat "$VENV/.dowel-web-stamp" 2>/dev/null)" = "$(stamp)" ] ||
    why="${why:+$why
}its stamp is not requirements.txt's with Python $PYTHON_VERSION (setup.sh writes it)"
  if [ -n "$why" ]; then
    printf '%s\n' "the site's Python venv ($VENV) is not the one requirements.txt pins:" "$why" "run sh $WEB/setup.sh" >&2
    exit 1
  fi
}
# check.sh's steps, as the generator's (../generator/scripts/lib.sh): run one, print its time and the 1-minute load average
# before and after, stop at the first failure. AGENTS.md: each step <= 30 s, the script <= 2 min in its default mode:
# an overrun FAILS the run (--full, from the script's --full argument only, only reports it). A watchdog stops a step
# that hangs.
# The full mode comes only from the script's own --full argument (lib.sh is sourced: its arguments are the script's),
# never from an inherited variable: an exported FULL is overwritten here.
FULL=""; case " $* " in *" --full "*) FULL=--full;; esac
now() { perl -MTime::HiRes=time -e 'printf "%.1f", time'; }
load() { sysctl -n vm.loadavg | awk '{print $2}'; }
T0=$(now)
step() {
  label=$1; shift
  [ -n "${LOG:-}" ] || { LOG=$(mktemp); trap 'rm -f "$LOG"' EXIT; }       # (only a script with steps: py.sh execs)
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
  if [ -n "$over" ] && [ -z "${FULL:-}" ] && [ "$status" = PASS ]; then status=FAIL; over="$over: the step budget (AGENTS.md)"; fi
  tail -n "${TAIL:-4}" "$LOG" | sed 's/^/    /'
  echo "$status $label ($dt s$over, load $l0 -> $(load))"
  [ "$status" = PASS ] || { echo "---- full log of $label"; cat "$LOG"; exit 1; }
}
done_all() {
  total=$(perl -e "printf '%.1f', $(now) - $T0")
  if [ -z "${FULL:-}" ] && perl -e "exit !($total > 120)"; then
    echo "FAIL $1 ($total s, OVER the 2 min script budget (AGENTS.md), load $(load))"; exit 1
  fi
  echo "ALL PASS $1 ($total s, load $(load))"
}

#!/bin/sh
# Requested U dimensions, generic wedge loads and the spreading limit, STL and placement at boundaries/adverse
# combinations, and a beyond-the-range negative (src/families/accessories/holder_runner.py): long-lived generator and
# FreeCAD workers, every check timed and stopped at 30 s from its own start; the whole default script <=120 s.
# The source audit (scripts/u_holder_check.py) keeps the racket example regressions. DOWEL_OUT: its out/.
set -eu
cd "$(dirname "$0")"
exec python3 -B src/families/accessories/run.py u-dimensions "$@"

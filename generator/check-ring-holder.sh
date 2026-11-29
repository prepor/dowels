#!/bin/sh
# Ring diameter, height and reach boundaries: height-aware strain/force, sag, clamp budgets, STL and placement
# (src/families/accessories/holder_runner.py): long-lived generator and FreeCAD workers, every check timed and stopped
# at 30 s from its own start; the whole default script <=120 s. DOWEL_OUT: its out/.
set -eu
cd "$(dirname "$0")"
exec python3 -B src/families/accessories/run.py ring-dimensions "$@"

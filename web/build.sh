#!/bin/sh
# The six hero drawings, rebuilt: a build, not a check (minutes: the FreeCAD extraction about 4 min under load, the
# drawings about 1 min each). The page's hero spec (scenes.spec(), the two room cameras), its FreeCAD extract (again
# only when the spec changed), then build.py's hero into assets/svg (OUT=<dir> to write them elsewhere), each drawing
# with its occlusion check, leaving that check's cache for check.sh. Spec, extract and cache live in ~/.cache/dowel-web
# (DOWEL_WEB_CACHE), never in the checkout. Needs sh setup.sh. The other drawings and steps: the comments of pipeline/build.py.
# Memory (AGENTS.md: a CAD job at most 6 GB): the extract is written and read a layer at a time, and each step's peak
# (its largest process, /usr/bin/time -l) is printed; a step over 6 GB fails the build. Reads the generator's STEP
# files from ../generator/out (or $DOWEL_OUT) and the shelf bracket's from ../shelf-bracket/cad.
#   sh build.sh                  OUT=/tmp/hero sh build.sh
set -eu
cd "$(dirname "$0")"
. ./lib.sh
need_venv
B=$CACHE/build
LIMIT=6000000000                                     # 6 GB (decimal, the stricter reading)
mkdir -p "$B"
R=$(mktemp)
trap 'rm -f "$R"' EXIT
# measured <label> <command...>: run it, print its peak RAM, fail above LIMIT
measured() {
  label=$1; shift
  /usr/bin/time -l -o "$R" "$@"
  peak=$(awk '/maximum resident set size/ {print $1}' "$R")
  echo "peak RAM, $label: $(perl -e "printf '%.2f GB (%d bytes)', $peak / 1e9, $peak")"
  [ "$peak" -le "$LIMIT" ] || { echo "$label took more than 6 GB" >&2; exit 1; }
}
"$PY" pipeline/hero_spec.py "$B/spec-hero.json.new"
if [ ! -d "$B/raw-hero" ] || ! cmp -s "$B/spec-hero.json.new" "$B/spec-hero.json"; then
  echo "extracting the hero (the spec changed or there is no extract yet), a layer at a time"
  rm -rf "$B/raw-hero" "$B/raw-hero.new"
  mkdir -p "$B/raw-hero.new"
  measured extraction env DOWELS_SPEC="$B/spec-hero.json.new" DOWELS_OUT_DIR="$B/raw-hero.new" "$FC" pipeline/fc_extract.py
  mv "$B/raw-hero.new" "$B/raw-hero"                 # (only a whole extract gets the name)
fi
mv "$B/spec-hero.json.new" "$B/spec-hero.json"
measured drawings env DOWELS_RAW="$B/raw-hero" DOWELS_ONLY=hero DOWELS_SVG_OUT="${OUT:-assets/svg}" \
  DOWELS_OCCLUSION_CACHE="$CACHE/occlusion" "$PY" pipeline/build.py

#!/bin/sh
# The main page's checks (the generator page has its own: ../generator/scripts/page.sh). Each step prints its time and
# the load average; each <= 30 s, the script <= 2 min (AGENTS.md).
#   sh check.sh            default
#   sh check.sh --full     collide.py also measures every distance again on the whole solids (opt-in: minutes)
# Steps: the venv guard's negatives; page.py's output against the files it writes (index.html, 404.html, the licences
# page, robots.txt, sitemap.xml); the links of every page and no "rod" a visitor meets on the main page; the occlusion
# check of the six hero drawings (from the cache sh build.sh leaves); collide.py on the hero (its spec written fresh
# from scenes.py). Every step keeps its negatives. Needs sh setup.sh, sh ../generator/scripts/setup.sh, the generator's
# STEP files (sh ../generator/scripts/check.sh and check-accessories.sh build them), FreeCAD and Google Chrome.
set -eu
cd "$(dirname "$0")"
. ./lib.sh
need_venv
FULL=""; case " $* " in *" --full "*) FULL=--full; export DOWELS_COLLIDE_FULL=1;; esac
export DOWELS_CHECK_TMP="$CACHE/check"           # the checks' specs and room extracts: outside the checkout
mkdir -p "$DOWELS_CHECK_TMP"
collide() {
  "$PY" pipeline/hero_spec.py "$DOWELS_CHECK_TMP/spec-hero.json"
  DOWELS_HERE=pipeline DOWELS_SPEC="$DOWELS_CHECK_TMP/spec-hero.json" "$FC" pipeline/collide.py
}
TAIL=8 step venv_guard_negatives sh venv_negatives.sh
TAIL=4 step page_py_writes_index_html_byte_for_byte "$PY" pipeline/page_check.py
TAIL=3 step links_both_pages_no_dead_link_every_file_present_no_visible_rod node --import ../generator/deps.mjs links.mjs
TAIL=3 step drawing_occlusion_six_hero_drawings env DOWELS_OCCLUSION_CACHE="$CACHE/occlusion" "$PY" pipeline/occlusion.py
step collide_hero collide
done_all check.sh

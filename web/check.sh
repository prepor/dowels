#!/bin/sh
# The site's own checks (the main page; the generator page has its own: ../generator/page.sh). Each step prints its
# time and the load average; each <= 30 s, the script <= 2 min on the M5 Pro (AGENTS.md).
#   sh check.sh            default
#   sh check.sh --full     collide.py also measures every distance again on the whole solids (opt-in: minutes)
# Steps: the venv guard's negatives (venv_negatives.sh, on a disposable venv); page.py's output against the site files it
# writes (index.html, 404.html, the licences page, robots.txt, sitemap.xml); the links of every page (the site built as it is served), and no "rod" a visitor meets on the main page; the drawing check of the six hero drawings (from the
# hero build's cache: sh build.sh makes it); collide.py on the live hero (its spec written fresh from scenes.py); the
# door / room checks of h2 and of v1, v1b, v1b-tall (h2.py check, door_check.py); the live page against h2 (h2.py live);
# the hero tools refusing a command they do not have (../generator/selector_check.mjs web).
# Every step keeps its negatives. Needs sh setup.sh, sh ../generator/setup.sh, FreeCAD and Google Chrome.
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
step collide_live_hero collide
TAIL=6 step h2_check_live_is_h2_near_plane_pump_gap_closure "$PY" hero-variants/h2.py check
step door_check_v1_v1b_v1b_tall "$PY" hero-variants/door_check.py
TAIL=9 step h2_live_page_against_frozen_h2 "$PY" hero-variants/h2.py live
TAIL=3 step selectors_refuse_unknown node --import ../generator/deps.mjs ../generator/selector_check.mjs web
done_all check.sh

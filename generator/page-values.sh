#!/bin/sh
# The generator page in headless Chrome (demo/smoke.mjs), part 2 of 3, its values and gates: one non-default value per
# parameter rebuilds (downloads, the dowel presets, reach, ring, band fits), then the refusals, the warnings, the kit
# zip, the guards and the words a visitor reads (README "The rules", the page's words: no project word, no maintainer's
# name), then invalid input never leaves a download on, failed mating checks block every
# download and kit, kit counts are whole numbers; the kit is of the visible settings after
# the slider, any input event turns every download, the kit and the export hook off at once, no kit caller can switch
# mating off; the races of the download gates: a result leaves the page only at the settings
# it was asked at, with no field being typed in, named after them; one handover gate after the
# last await: a stop during the final byte read refuses the STL, the STEP and the kit, and replies held past a stop
# change nothing; a test hook's gate is its last step: a change before it (typing, settings,
# a stop) in the final read's resolution is refused. Part 1 is page.sh, part 3 page-kit.sh.
# Each stage's checks run in parallel pages (two groups at once where nothing in them measures time); each stage prints
# its time and the load. After page.sh's needs.
set -eu
cd "$(dirname "$0")"
. ./lib.sh
TAIL=${TAIL:-12}
step page_values_downloads_rod_reach_ring_band_fits $NODE demo/smoke.mjs --group values,values2
step page_refusals_warnings_kit_guards_texts $NODE demo/smoke.mjs --group ui
step page_invalid_input_mating_gate_kit_guards_current_settings_stale $NODE demo/smoke.mjs --group ui2,ui3
step page_result_races_kit_export_typing $NODE demo/smoke.mjs --group ui4
done_all page-values.sh

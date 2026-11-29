#!/bin/sh
# Generator page in headless Chrome (part 2 of 3): parameter rebuilds, refusals, warnings, kit zip, download gates,
# and race-condition tests. Requires check.sh, check-rail.sh, and check-accessories.sh first.
set -eu
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
TAIL=${TAIL:-12}
step page_values_downloads_rod_reach_ring_band_fits $NODE demo/smoke.mjs --group values,values2
step page_refusals_warnings_kit_guards_texts $NODE demo/smoke.mjs --group ui
step page_invalid_input_mating_gate_kit_guards_current_settings_stale $NODE demo/smoke.mjs --group ui2,ui3
step page_result_races_kit_export_typing $NODE demo/smoke.mjs --group ui4
done_all page-values.sh

#!/bin/sh
# Generator page in headless Chrome (part 1 of 3): default builds vs Node volumes, heavy parts, site look/scroll/layout/
# names privacy, loader responsiveness under fast input, and RSS limit self-test.
# Requires check.sh, check-rail.sh, and check-accessories.sh first (out/*/build.json, out/band/sweep.json).
set -eu
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
TAIL=${TAIL:-12}
step page_defaults_heavy_parts_rail_values_hook_key_fits $NODE demo/smoke.mjs --group defaults,heavy
step page_defaults_hooks_ring_loader $NODE demo/smoke.mjs --group defaults2
step page_site_look_scroll_touch_layout_link_names $NODE demo/smoke.mjs --group site
step page_loader_drag_typing_steady $NODE demo/smoke.mjs --group loader
step page_rss_limit_only_lowers_6_gb $NODE demo/smoke.mjs --rss-limit-selftest
done_all page.sh

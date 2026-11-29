#!/bin/sh
# The generator page in headless Chrome (demo/smoke.mjs), part 1 of 3, the page itself: every product at its defaults
# with the Node build's volumes and a screenshot of each into out/generator-*.png, the heavy part (the U holder, built
# whole in the page) and the rail's values; the loader (shown within a frame of a click, gone
# once the build passed, the layout still, reduced motion); the page on the site: the site's look, never
# overriding scrolling (wheel and touch), the phone-to-desktop layout, the links, and the maintainer's name in no file of the
# site and no download; the loader under fast input (the sign within 100 ms
# of the first change and the parts before never drawn as current, the slider dragged at 50, 16 and 8 ms and for 4 s
# with the mouse, a number typed and an arrow key held, a cached result never shown, the card never flashing).
# Part 2 is page-values.sh (values, refusals, warnings, guards, texts, the download races), part 3 page-kit.sh (the kit:
# its picture, its choices, every text however briefly on screen, the wording rules).
# The page is served as the whole site (demo/serve.mjs: /generator/). Each stage's checks run in parallel pages (two
# groups at once where nothing in them measures time; the timing checks, loading and the loader's, keep their own
# stage); each stage prints its time and the load. Needs check.sh, check-rail.sh and check-accessories.sh first
# (out/*/build.json, out/band/sweep.json). Never touches the demo page on port 8765 (demo.sh).
set -eu
cd "$(dirname "$0")"
. ./lib.sh
TAIL=${TAIL:-12}
step page_defaults_heavy_parts_rail_values_hook_key_fits $NODE demo/smoke.mjs --group defaults,heavy
step page_defaults_hooks_ring_loader $NODE demo/smoke.mjs --group defaults2
step page_site_look_scroll_touch_layout_link_names $NODE demo/smoke.mjs --group site
step page_loader_drag_typing_steady $NODE demo/smoke.mjs --group loader
step page_rss_limit_only_lowers_6_gb $NODE demo/smoke.mjs --rss-limit-selftest
done_all page.sh

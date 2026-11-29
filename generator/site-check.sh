#!/bin/sh
# The built site's checks (the folder the build-only command writes: what is deployed). Each stage prints its time and
# the load average, each <= 30 s, the script <= 2 min (AGENTS.md); every check has its negatives.
#   sh site-check.sh                 build into the dependency cache (built/<digest>/) and check that folder
#   sh site-check.sh <folder>        the build's checks as above, then check <folder> (relative to where you run it:
#                                    from the project root, sh generator/site-check.sh dist)
# Stages: the build never deleting or overwriting (the real build traced, every call that can change a file or start
# a process of an allowed kind; serve.mjs and the modules it imports read for such calls; folders of the check's own: refused,
# left alone, nothing written twice, a killed build) and the build-only command twice (the same bytes) and site.sh's
# build and server (the same bytes, served as they are); site.sh on a fresh dependency folder (only node_modules); the links and hosts of every page (../web/links.mjs --root); the names (demo/names.mjs --root: the built files
# only, not the downloads, which page.sh's names check covers in Chrome); the limits, the public-site files and tags,
# _headers, the source link and the third-party notices (demo/sitecheck.mjs static: what the deploy workflow runs);
# the generator page of the folder in headless Chrome (demo/sitecheck.mjs browser: demo/smoke.mjs --site, which needs
# check.sh's out/band); a deploy racing a page (demo/sitecheck.mjs race: revision A's page while revision B lands, at its worker,
# its wasm and its kit drawings: never a file of B, the one line when A's are gone; negative: another wasm under the old
# name); each revision file gone before the page is whole (demo/sitecheck.mjs gone); the page once whole asking for
# nothing more, with its revision deleted and offline too, the same bytes, counted from the moment it says it became
# whole (demo/sitecheck.mjs whole, in two parts: --part 1, five products and the negatives; --part 2, the U holder,
# the kit and its views); the OpenCascade notice's replacement steps as published, with a changed wasm, in a copy of the
# project and a dependency folder of its own (demo/sitecheck.mjs replace; negative: the notice not updated). Needs
# `sh setup.sh`, Google Chrome. Never touches the maintainer's preview ports (8765, 8770).
set -eu
CALLER=$(pwd)
DIR=${1:-}
case "$DIR" in ''|/*) ;; *) DIR=$CALLER/$DIR;; esac         # a relative folder: from where it was run
cd "$(dirname "$0")"
. ./lib.sh
TAIL=${TAIL:-12}
step site_build_never_deletes_twice_same_bytes_served_as_built $NODE demo/sitecheck.mjs build
TAIL=4 step preview_on_a_fresh_dependency_folder $NODE demo/sitecheck.mjs fresh
[ -n "$DIR" ] || DIR=$($NODE demo/serve.mjs --build-cached | tail -n 1)   # the cache's build (made by the stages above)
[ -f "$DIR/index.html" ] || { echo "no built site in $DIR"; exit 1; }
step built_links_hosts_every_page $NODE ../web/links.mjs --root "$DIR"
TAIL=4 step built_names_static $NODE demo/names.mjs --root "$DIR"
TAIL=40 step built_limits_essentials_headers_source_notices $NODE demo/sitecheck.mjs static "$DIR"
step built_generator_in_chrome $NODE demo/sitecheck.mjs browser "$DIR"
step revisions_never_mix_gone_before_whole_shows_one_line $NODE demo/sitecheck.mjs race "$DIR"
step page_fails_closed_each_file_gone_before_whole $NODE demo/sitecheck.mjs gone "$DIR"
step page_whole_asks_nothing_five_products_and_negatives $NODE demo/sitecheck.mjs whole "$DIR" --part 1
step page_whole_asks_nothing_u_holder_kit_and_views $NODE demo/sitecheck.mjs whole "$DIR" --part 2
step opencascade_replacement_steps_as_published $NODE demo/sitecheck.mjs replace
done_all site-check.sh

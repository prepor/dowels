#!/bin/sh
# Built-site verification (the static folder deployed to production): build safety and reproducibility, fresh-deps
# preview, links and hosts, privacy names scan, static limits/headers/notices, headless Chrome smoke, revision-mixing
# race and offline/whole-page guarantees, and OpenCascade WASM replacement steps.
#   sh generator/scripts/site-check.sh             build into dependency cache and verify
#   sh generator/scripts/site-check.sh <folder>    also verify an existing built folder (e.g. dist)
set -eu
CALLER=$(pwd)
DIR=${1:-}
case "$DIR" in ''|/*) ;; *) DIR=$CALLER/$DIR;; esac
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
TAIL=${TAIL:-12}
step site_build_never_deletes_twice_same_bytes_served_as_built $NODE demo/sitecheck.mjs build
TAIL=4 step preview_on_a_fresh_dependency_folder $NODE demo/sitecheck.mjs fresh
[ -n "$DIR" ] || DIR=$($NODE demo/serve.mjs --build-cached | tail -n 1)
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

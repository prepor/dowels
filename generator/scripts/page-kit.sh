#!/bin/sh
# Generator page in headless Chrome (part 3 of 3): kit drawings and contents, interactive kit choices, live worker
# copy rules, and stopped-builder gates. Requires check.sh, check-rail.sh, and check-accessories.sh first.
set -eu
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
TAIL=${TAIL:-12}
step page_kit_picture_drawings_contents_wall_switch_layout $NODE demo/smoke.mjs --group kitpic
step page_answers_per_dowel_follows_ahead_reasons $NODE demo/smoke.mjs --group answers
step page_live_texts_progress_labels $NODE demo/smoke.mjs --group live
step page_copy_rules_stopped_builder $NODE demo/smoke.mjs --group live2
done_all page-kit.sh

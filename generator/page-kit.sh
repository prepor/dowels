#!/bin/sh
# The generator page in headless Chrome (demo/smoke.mjs), part 3 of 3, the kit and the words on screen: the kit's
# picture (a drawing for every part, each one fresh against the geometry it was drawn from, Contents = the zip,
# the wall's dowels, spacing and width at several dowels, the switch, no overflow at the largest counts); the kit's
# choices (group `answers`: wall mounts per dowel, the picture following typed input, building ahead and
# any input stopping it, every refusal's reason); every text the worker can send in the page's words (every part label
# a kit's progress, the loader or the table can carry; every text on screen, however briefly, while parts and a kit
# are made); and the wording rules (the Ring holder's limit shown as soon as it is picked and in the
# kit's text file, the spacing's note, no empty box on any product at 1440 and 360 px, the disabled buttons' reasons
# true); a part shown with the product that fails is in the table with its reason and
# turns the downloads off, and a stopped builder turns every download and the kit off at once from any state (after a
# success, during a build, a kit, typing). Part 1 is page.sh, part 2 page-values.sh. Each stage's checks run in parallel pages; each stage prints its
# time and the load. After page.sh's needs.
set -eu
cd "$(dirname "$0")"
. ./lib.sh
TAIL=${TAIL:-12}
step page_kit_picture_drawings_contents_wall_switch_layout $NODE demo/smoke.mjs --group kitpic
step page_answers_per_dowel_follows_ahead_reasons $NODE demo/smoke.mjs --group answers
step page_live_texts_progress_labels $NODE demo/smoke.mjs --group live
step page_copy_rules_stopped_builder $NODE demo/smoke.mjs --group live2
done_all page-kit.sh

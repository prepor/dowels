#!/bin/sh
# Generator gate, rail clamp: build Ø22 pieces and key coupon, then run worst-case rod/pitch/bed sweeps and negatives.
#   sh generator/scripts/check-rail.sh            default (<= 30 s/stage, <= 2 min total)
#   sh generator/scripts/check-rail.sh --full     every pitch step and rod count 1..10 (opt-in)
set -eu
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
step build_rail_d22 $NODE src/build.ts --family rail
step sweep_rail_cases $NODE src/sweep.ts --family rail --half cases $FULL
step sweep_rail_negatives_1 $NODE src/sweep.ts --family rail --half negatives --slice 1/2 $FULL
step sweep_rail_negatives_2 $NODE src/sweep.ts --family rail --half negatives --slice 2/2 $FULL
done_all check-rail.sh

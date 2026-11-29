#!/bin/sh
# Generator gate, part 1: typecheck, build band/hook-clamp/nut-coupon at Ø22, sweeps and mating self-tests,
# DOWEL_OUT compliance, and selector refusal tests.
#   sh generator/scripts/check.sh            default (<= 30 s/stage, <= 2 min total)
#   sh generator/scripts/check.sh --full     dense rod sweeps every 0.25 mm (opt-in)
set -eu
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
step typecheck node typecheck.mjs
step build_orchestration_negatives $NODE tests/build-negatives.ts
step build_clamps_nut_coupon_d22 $NODE src/build.ts --family band,hook-clamp,nut-coupon
step sweep_band $NODE src/sweep.ts --family band $FULL
step sweep_hook_clamp_rods $NODE src/sweep.ts --family hook-clamp --half cases $FULL
step sweep_hook_clamp_fit_ends_negatives $NODE src/sweep.ts --family hook-clamp --half negatives $FULL
step sweep_nut_coupon $NODE src/sweep.ts --family nut-coupon $FULL
step out_folder_from_dowel_out node scripts/out-check.mjs
step selectors_refuse_unknown_and_empty $NODE scripts/selector-check.mjs scripts
done_all check.sh

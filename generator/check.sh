#!/bin/sh
# The generator's default gate, part 1: typecheck, build the clamps, frame A and the nut coupon at Ø22 (guards, STEP +
# STL), their sweeps with the mating checks and self-tests (the band and the hook clamp also at the accepted fits' ends).
# Each stage prints its time and the load average. Rail C is check-rail.sh. Last, every script that reads or writes
# out/ takes it from DOWEL_OUT (out_check.mjs); every selector refuses an unknown name and a selection of nothing
# (selector_check.mjs scripts).
#   sh check.sh            default (each stage <= 30 s, the script <= 2 min on the M5 Pro)
#   sh check.sh --full     the rod sweeps also every 0.25 mm over the offered range (opt-in: minutes)
# The other parts: check-rail.sh (rail C), check-accessories.sh (hooks, holders, calibration coupons), page.sh (the
# generator page in headless Chrome); parity with the FreeCAD parts is parity.sh and parity-mesh.sh. Needs `sh setup.sh`.
set -eu
cd "$(dirname "$0")"
. ./lib.sh
FULL=""; case " $* " in *" --full "*) FULL=--full;; esac
step typecheck node typecheck.mjs
step build_orchestration_negatives $NODE src/buildNegatives.ts
step build_clamps_frame_nut_coupon_d22 $NODE src/build.ts --family band,hook-clamp,frame,nut-coupon
step sweep_band $NODE src/sweep.ts --family band $FULL
step sweep_hook_clamp_rods $NODE src/sweep.ts --family hook-clamp --half cases $FULL
step sweep_hook_clamp_fit_ends_negatives $NODE src/sweep.ts --family hook-clamp --half negatives $FULL
step sweep_frame $NODE src/sweep.ts --family frame $FULL
step sweep_nut_coupon $NODE src/sweep.ts --family nut-coupon $FULL
step out_folder_from_dowel_out node out_check.mjs
step selectors_refuse_unknown_and_empty $NODE selector_check.mjs scripts
done_all check.sh

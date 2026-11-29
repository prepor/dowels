#!/bin/sh
# Generator gate, part 2: hooks, holders (ring and U), and calibration coupons at Ø22, sweeps, and fit/clearance tests.
#   sh generator/scripts/check-accessories.sh            default (<= 30 s/stage, <= 2 min total)
#   sh generator/scripts/check-accessories.sh --full     dense rod sweeps (opt-in)
set -eu
cd "$(dirname "$0")/.."
. ./scripts/lib.sh
step typecheck node typecheck.mjs
step holder_values $NODE tests/accessories/holder-values.test.ts
step holder_cache $NODE tests/accessories/holder-cache.test.ts
step fit_policy $NODE tests/accessories/fit-policy.test.ts
step clearance_boundary_pass $NODE tests/accessories/clearance.test.ts 19 .25
step clearance_boundary_fail $NODE tests/accessories/clearance.test.ts 18.99 .25
step build_accessories_d22 $NODE src/build.ts --family accessories
step build_calibration_d22 $NODE src/build.ts --family calibration
step sweep_accessories_horn_soft_j $NODE src/sweep.ts --family accessories --half cases $FULL
step sweep_accessories_j_ring_u_fit_ends_reach_negatives $NODE src/sweep.ts --family accessories --half negatives $FULL
step sweep_calibration $NODE src/sweep.ts --family calibration $FULL
done_all check-accessories.sh

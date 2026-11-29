#!/bin/sh
# The generator's default gate, part 2: the hooks and holders (the accessories family, the U holder built in stages)
# and the calibration coupons (the ring coupon in stages) at Ø22, their sweeps: every hook and holder over the
# offered rods with its mating checks (the hook clamp's cover path, seam, plug clearance, lift), the accepted fits'
# ends, reach 55, the negatives; the coupons' rules (AGENTS.md) and specimens. Each stage prints its time and the load.
#   sh check-accessories.sh [--full]
# The accessories' own check groups (mechanics, ring entry, calibration CAD inspection, production round trips) are
# separately budgeted commands: python3 -B src/families/accessories/run.py hooks | ring-holder | ring-entry | calibration-build
# | calibration-check | calibration-fits (README "Hooks and holders").
set -eu
cd "$(dirname "$0")"
. ./lib.sh
FULL=""; case " $* " in *" --full "*) FULL=--full;; esac
step typecheck node typecheck.mjs
step holder_values $NODE src/families/accessories/holder_values_check.ts
step holder_cache $NODE src/families/accessories/holder_cache_check.ts
step build_accessories_d22 $NODE src/build.ts --family accessories
step build_calibration_d22 $NODE src/build.ts --family calibration
step sweep_accessories_horn_soft_j $NODE src/sweep.ts --family accessories --half cases $FULL
step sweep_accessories_j_ring_u_coupons_fit_ends_reach_negatives $NODE src/sweep.ts --family accessories --half negatives $FULL
step sweep_calibration $NODE src/sweep.ts --family calibration $FULL
done_all check-accessories.sh

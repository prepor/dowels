#!/bin/sh
# The generator's default gate, rail C: build its pieces and key coupon at Ø22, then its sweep in two stages:
# the worst-case rod x pitch x bed cases (every rod count's split from the specs; band and hook-clamp fronts on
# neighbouring rods), and the negatives (RC's own and the generator's) in two halves. Each stage prints its time and the
# load.
#   sh check-rail.sh            default (each stage <= 30 s, the script <= 2 min on the M5 Pro)
#   sh check-rail.sh --full     every pitch step and rod count 1 .. 10 built (opt-in: minutes)
# Run after check.sh: its sweep leaves the band supports rail C fuses (src/lib/shapeCache.ts), else it builds them.
set -eu
cd "$(dirname "$0")"
. ./lib.sh
FULL=""; case " $* " in *" --full "*) FULL=--full;; esac
step build_rail_d22 $NODE src/build.ts --family rail
step sweep_rail_cases $NODE src/sweep.ts --family rail --half cases $FULL
step sweep_rail_negatives_1 $NODE src/sweep.ts --family rail --half negatives --slice 1/2 $FULL
step sweep_rail_negatives_2 $NODE src/sweep.ts --family rail --half negatives --slice 2/2 $FULL
done_all check-rail.sh

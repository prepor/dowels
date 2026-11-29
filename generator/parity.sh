#!/bin/sh
# B-rep parity of every ported family with its FreeCAD originals at Ø22 (the parity contract: README "The rules"): the build, then per
# family the FreeCAD comparison (XOR, functional dimensions, design values, negatives; the accessories' swept parts by
# volume and dimensions, the historical ring coupon by a per-specimen fuzzy XOR) and the rail split rule against
# scripts/rail_clamp.py. Each stage prints its time and the load average. The mesh comparison is parity-mesh.sh (after
# this: it reads the fine meshes saved here).
#   sh parity.sh           default (each stage <= 30 s, the script <= 2 min on the M5 Pro)
#   sh parity.sh --full    also a 0.01 mm shift control per prismatic part and the swept parts' XOR, and
#                          scripts/wall_clamp_check.py run on the generator's band parts (as-is: exactly its one known
#                          failure; EDGE_ALONG 1e-9: all pass)
set -eu
cd "$(dirname "$0")"
. ./lib.sh
FULL=""; case " $* " in *" --full "*) FULL=--full;; esac
# reuses the check scripts' out/ when it is newer than every source
step build_clamps_frame_nut_coupon_d22 $NODE src/build.ts --if-stale --family band,hook-clamp,frame,nut-coupon
step build_rail_d22 $NODE src/build.ts --if-stale --family rail
step build_accessories_d22 $NODE src/build.ts --if-stale --family accessories
for f in band hook-clamp rail frame nut-coupon accessories; do
  step "parity_brep_$f" $FC parity/brep.py --family $f $FULL
done
step parity_rail_split_rule_vs_rail_clamp $FC parity/layout_rail.py
step parity_selectors_refuse_unknown_and_empty $NODE selector_check.mjs parity
if [ -n "$FULL" ]; then
  step band_wall_clamp_check_as_is python3 parity/band_gates.py
  step band_wall_clamp_check_edge_along_1e-9 python3 parity/band_gates.py --edge-along 1e-9
fi
done_all parity.sh

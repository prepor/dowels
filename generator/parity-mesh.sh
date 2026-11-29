#!/bin/sh
# Mesh parity of every ported family with its FreeCAD originals at Ø22 (trimesh): watertight one-body STLs (the U holder
# holder: its two sealed pockets as inward shells), the print pose, sampled Hausdorff both ways on the print STLs and
# on the 0.005 mm fine meshes parity.sh saved, the negatives: the clamps, rail C, frame A, the nut coupon. The hooks and
# holders are parity-mesh-accessories.sh.
# Each stage prints its time and the load average. Run parity.sh first.
#   sh parity-mesh.sh      (each stage <= 30 s, the script <= 2 min on the M5 Pro)
set -eu
cd "$(dirname "$0")"
. ./lib.sh
for f in band hook-clamp rail frame nut-coupon; do
  step "parity_mesh_$f" $PY parity/mesh.py --family $f
done
done_all parity-mesh.sh

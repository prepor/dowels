#!/bin/sh
# Mesh parity of the hooks and holders (the accessories family) with their FreeCAD originals at Ø22 (trimesh), in four
# stages (each its own 30 s): the J and Horn hooks, the Soft J hooks, the holders and fit coupons (the U holder's
# two pockets as inward shells), the historical ring coupon per specimen (the same exact distances as the whole
# meshes); then the four reports merged into out/accessories/parity-mesh.json. Run parity.sh first.
#   sh parity-mesh-accessories.sh      (each stage <= 30 s, the script <= 2 min on the M5 Pro)
set -eu
cd "$(dirname "$0")"
. ./lib.sh
step parity_mesh_accessories_j_horn_hooks $PY parity/mesh.py --family accessories --tag hooks \
  --parts hook-j,hook-j-deep,hook-horn-35,hook-horn-45
step parity_mesh_accessories_soft_j_hooks $PY parity/mesh.py --family accessories --tag soft-hooks \
  --parts hook-soft-35,hook-soft-45,hook-soft-55
step parity_mesh_accessories_holders_fit_coupons $PY parity/mesh.py --family accessories --tag holders \
  --parts ring-holder,u-holder,fit-coupon
step parity_mesh_accessories_ring_coupon $PY parity/mesh.py --family accessories --tag ring \
  --parts ring-coupon,fit-coupon-2
step parity_mesh_accessories_merged $PY parity/mesh.py --family accessories --merge hooks,soft-hooks,holders,ring
done_all parity-mesh-accessories.sh

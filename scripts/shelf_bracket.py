"""A2 shelf bracket, two fork adapters and the matching fit coupon.

Run from the project: /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/shelf_bracket.py
Validate with scripts/shelf_bracket_check.py. Exports live in cad/accessories,
print/accessories and drawings/accessories (including shelf-bracket-details.png).

The 150 x 174 x 12 bracket retains the arch, three ties, flat shelf bearing and
flat screw-head seats. The ties join the arch from inside only, and the outer
loop is faired after the fit, so the silhouette is one fair stroke per segment
(7806fdb had a 0.3-0.6 mm lump at each tie root on the outer arch).
Rational quadratic arcs meet both side faces tangentially: R1.8 outer edges,
R1.2 windows, with constant radii past the fork lead-outs.
The bed starts at 45 degrees and blends tangentially into its arc. The lug
perimeters have small R0.144 lead-ins; their bearing faces remain flat.

The fork cheeks are 5.0 thick, 11.9 apart unloaded / 12 assembled. Their 22.0
assembled width clears the 22.6 cover opening by 0.3 per side. Two DIN 912 M3 x 18 A2 bolts per
fork engage hidden inner-face nuts (pocket grip 0.15 a side, Andrey's coupon
pick) and stop inside blind bores. The hook-j plate, tongue, -0.05/flank fit
and M3 lock are unchanged.
The bottom cover pulls straight off. The top cover pulls 4 mm forward, drops
35 mm through the open back, then comes out sideways; installation reverses this.

Bracket print frame: (u, v, w), thickness w=0..12. STEP clamp frame: x=w-6,
y=u+27.3, z=v-149. Clamps are 135 apart; shelf underside is 2 above them.
Rear shelf screw SPAX 4x40, front 4x30. PETG analytical/FE estimates use E=2 GPa;
these are design checks, not physical load-test results.
"""
import hashlib
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy import ndimage as nd
from scipy.interpolate import splprep, splev, PchipInterpolator, insert as spl_insert
from scipy.spatial import cKDTree
import contourpy

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import MeshPart  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import ring_holder as PH  # noqa: E402  (read-only: hook-j's tongue / plate / lock as accessories.py builds them)
from params import AXIS_Y, DOWEL_R  # noqa: E402

CAD, PRINT, DRAW = ROOT / 'cad/accessories', ROOT / 'print/accessories', ROOT / 'drawings/accessories'
V = A.Vector

# ------------------------------------------------------------------ interface (derived, not copied)
PLATE_FRONT_Y = PH.PLATE_FRONT_Y            # 27.3 clamp-local: hook plate front = bracket back face
LOCK_Y = PH.LOCK_Y                          # 19.5: M3 x 12 lock axis
Z0, Z1 = PH.Z0, PH.Z1                       # -14 .. +23: tongue / plate height
HARDWARE_TOP = Z1                           # +23: clamp front, rear saddle, tongue and plate tops (STEP-checked)
SPACING = 135.0                             # clamp centres on one rod: the hook rule (CAD limit 125 + 10)
TOP_GAP = 2.0                               # shelf underside over the hardware tops
BR_D = 150.0                                # bracket depth (u)
V_BOT = -Z0                                 # 14: bottom clamp centre in v
V_TOP = V_BOT + SPACING                     # 149
BR_H = V_TOP + HARDWARE_TOP + TOP_GAP       # 174
Y_BACK = AXIS_Y + PLATE_FRONT_Y             # 48.3 from the wall
SHELF_BACK = AXIS_Y + DOWEL_R               # 32: touching the rod fronts
SHELF_D, SHELF_T = 200.0, 18.0
U_FRONT = SHELF_BACK + SHELF_D - Y_BACK     # 183.7: shelf front edge in u
U_MID = SHELF_BACK + SHELF_D / 2 - Y_BACK   # 83.7
T = 12.0                                    # bracket thickness, everywhere
CHEEK_T, CHEEK_L = 5.0, 16.0                # sprung outer width 22.0: 0.30 clearance per side
LUG_U, LUG_H = CHEEK_L + 2.0, Z1 - Z0       # 18 x 37 lugs
PIN_U, PIN_DZ = CHEEK_L / 2, (-4.0, 14.0)   # M3 pair: 8 in front of the plate, at z -4 / +14 of each clamp centre
PINS = [(PIN_U, V_BOT + dz) for dz in PIN_DZ] + [(PIN_U, V_TOP + dz) for dz in PIN_DZ]
M3_CLEAR = 3.3
FORK_GAP_COUPON = (11.9, 11.5, 11.1, 10.7, 10.3)   # -0.05 .. -0.85 a side on the 12 mm lug, steps 0.2 a side
FORK_GAP = FORK_GAP_COUPON[0]               # Andrey picked one notch: 11.9 (-0.05 a side); tighter forks were too tight
NUT_AF, NUT_M = 5.5, 2.4                    # ISO 4032 M3 nut
NUT_GRIP_COUPON = (0.15, 0.35, 0.55, 0.75, 0.95)   # a side on the flats: 0.2 steps over 0.8 (AGENTS.md)
NUT_GRIP = NUT_GRIP_COUPON[0]               # production: 0.15 a side, Andrey's pick (notch 1) from the printed coupon
COUPON_FORK_NUT_GRIP = NUT_GRIP_COUPON[1]   # the coupon's forks were printed with 0.35 pockets: kept, coupon file as printed
NUT_DEPTH = NUT_M + 0.2                     # pocket depth in the far cheek
HEAD_D, HEAD_DEPTH = 6.0, 3.1               # 0.1 recess over the 3.0 head; 1.9 mm load-bearing skin
BLIND_SKIN = 0.6                            # the bolt ends blind: 0.6 of cheek left over its tip
BOLT_LENGTH = 18.0
BOLT = 'DIN 912 M3 x 18 A2'
EXPORT_LINEAR, EXPORT_ANGULAR = .02, .1
SURFACE_TOLERANCE = 3 * EXPORT_LINEAR        # maximum STL/STEP deviation, 0.06 mm
CHEEK_BED_CHAMFER = .35

# wood screws: up through the rail into the shelf
SCREWS = (28.0, 138.0)                      # rear: over the open back; front: under the nose, open air below
SEAT_DEPTH = {28.0: 26.0, 138.0: 18.0}      # material depth at the head seats (>= 16; rear sized by the bore gate)
SEAT_HALF = 5.5                             # flat seat half-width (Ø8 pan head + 1.5)
REAR_FILLET = 4.0                           # the rear seat flat's two transitions (room before it: 4.2)
NOSE_TOP_R = 3.5                            # the shelf face's front corner (flat to 146, front at 150)
SHELF_MIN = 18.0                            # shelf board thickness the screws are sized for
WOOD_SCREWS = {28.0: ('SPAX 4 x 40 pan head T20 WIROX 0201010400403', 40.0, 'B00725AGQ4'),
               138.0: ('SPAX 4 x 30 pan head T20 WIROX 0201010400303', 30.0, 'B00725BDI4')}
BORE_R, ROOF_R = 2.25, 1.5                  # Ø4.5 clearance bore, horizontal in print: 45 deg teardrop, apex R1.5

DESIGN = dict(n_ties=3, arch=[(9, 18), (55, 24), (104, 80), (124, 166)], arch_r=(5.4, 3.6), tie_r=(3.05, 3.0),
              lands=(48, 73, 99), starts=(0.42, 0.60, 0.78), sweep=(-14, 10), k=6.0, r_open=2.0, r_close=8.0,
              rail=[(0, 26), (LUG_U, 22)], top_flat_end=146.0, nose_r=6.0, cp_step=1.2, fair=0.05,
              ties_inside=True, outer_fair=1000.0)
# 7806fdb's outline: the ties' smooth union also on the arch's outer side (a 0.3-0.6 mm lump at each tie root) and no
# fairing of the outer loop (raster ripples). outline(OLD_DESIGN) reproduces its control nets.
OLD_DESIGN = dict(DESIGN, ties_inside=False, outer_fair=0.0)

# ------------------------------------------------------------------ field tools (bracket-local, 0.25 mm grid)
RES = 0.25
UU, VV = np.meshgrid(np.arange(-6, BR_D + 6, RES), np.arange(-6, BR_H + 6, RES))


def box(u0, u1, v0, v1):
    cu, cv, hu, hv = (u0 + u1) / 2, (v0 + v1) / 2, (u1 - u0) / 2, (v1 - v0) / 2
    qx, qy = np.abs(UU - cu) - hu, np.abs(VV - cv) - hv
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0)


def smin3(a, b, k):
    """cubic smooth minimum: a C2 blend of radius about k"""
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h ** 3 * k / 6


def stamp(segs):
    """union of tapered capsules (u0, v0, u1, v1, r0, r1), windowed"""
    f = np.full(UU.shape, 1e3)
    for (a0, b0, a1, b1, r0, r1) in segs:
        rm = max(r0, r1) + 1
        j0 = max(int((min(a0, a1) - rm + 6) / RES), 0); j1 = int((max(a0, a1) + rm + 6) / RES) + 1
        i0 = max(int((min(b0, b1) - rm + 6) / RES), 0); i1 = int((max(b0, b1) + rm + 6) / RES) + 1
        X, Y = UU[i0:i1, j0:j1], VV[i0:i1, j0:j1]
        du, dv = a1 - a0, b1 - b0; L2 = du * du + dv * dv + 1e-12
        t = np.clip(((X - a0) * du + (Y - b0) * dv) / L2, 0, 1)
        d = np.hypot(X - a0 - t * du, Y - b0 - t * dv) - (r0 + (r1 - r0) * t)
        f[i0:i1, j0:j1] = np.minimum(f[i0:i1, j0:j1], d)
    return f


def bez(P, n=160):
    P = np.array(P, float); t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3], t[:, 0]


def tube(P, r0, r1, n=160):
    c, t = bez(P, n)
    r = r0 + (r1 - r0) * t * t * (3 - 2 * t)
    return stamp([(c[i, 0], c[i, 1], c[i + 1, 0], c[i + 1, 1], r[i], r[i + 1]) for i in range(n - 1)]), c


def sdf_from_binary(B):
    return (nd.distance_transform_edt(~B) - nd.distance_transform_edt(B)) * RES


def rail_depth(seat_depth, refair=True):
    """rail depth (v) along u: deep out of the top fork, flat seats under both screws, 6 between the ties, nose; the
    rear seat's flat runs 1.5 on before the rise, so its REAR_FILLET round starts past the Ø8 head (refair=False:
    the 054a7dd field)"""
    s0, s1 = SCREWS
    st = list(DESIGN['rail']) + [(s0 - SEAT_HALF, seat_depth[s0]), (s0 + SEAT_HALF + (1.5 if refair else 0.0),
                                                                     seat_depth[s0]),
                                 (s0 + 16, 9.5), (60, 6.0), (100, 6.0), (114, 8.5),
                                 (s1 - SEAT_HALF, seat_depth[s1]), (BR_D, seat_depth[s1])]
    u_, d_ = zip(*st)
    return PchipInterpolator(u_, d_)


def arch_outer_side(ca):
    """grid points on the arch's convex (outer) side of its centreline ca, beside its interior samples"""
    tg = np.gradient(ca, axis=0)
    _, j = cKDTree(ca).query(np.c_[UU.ravel(), VV.ravel()])
    j = j.reshape(UU.shape)
    side = tg[j, 0] * (VV - ca[j, 1]) - tg[j, 1] * (UU - ca[j, 0])
    m = len(ca) // 2                                                    # the ties and the rail lie on the inner side
    inner = np.sign(tg[m, 0] * (BR_H - ca[m, 1]) - tg[m, 1] * (0.0 - ca[m, 0]))
    return (side * inner < 0) & (j > 0) & (j < len(ca) - 1)


def design_field(d=DESIGN, seat_depth=SEAT_DEPTH, refair=True):
    fa, ca = tube(d['arch'], *d['arch_r'])
    rot = lambda w, a_: np.array([math.cos(a_) * w[0] - math.sin(a_) * w[1], math.sin(a_) * w[0] + math.cos(a_) * w[1]])
    f = fa
    for tl, ts in zip(d['lands'], d['starts']):
        i = int(ts * (len(ca) - 1)); S0 = ca[i]
        E = np.array([tl, BR_H - 3.0]); ch = (E - S0) / np.linalg.norm(E - S0); L = np.linalg.norm(E - S0)
        d0, d1 = rot(ch, math.radians(d['sweep'][0])), rot(ch, math.radians(d['sweep'][1]))
        ft, _ = tube([S0, S0 + d0 * L / 3, E - d1 * L / 3, E], *d['tie_r'])
        f = smin3(f, ft, d['k'])
    if d.get('ties_inside'):          # the ties join the arch from inside only: on the outer side of its centreline the
        f = np.where(arch_outer_side(ca), fa, f)   # arch tube alone (the k 6 union lifted each tie root 0.3-0.6 mm)
    dep = rail_depth(seat_depth, refair)(np.clip(UU, 0, BR_D))
    rail = np.maximum(VV - BR_H, (BR_H - dep) - VV)
    nr = d['nose_r']                                                     # rounded nose, front-bottom corner
    nose = box(SCREWS[1] - SEAT_HALF, BR_D - nr, BR_H - seat_depth[SCREWS[1]] + nr, BR_H + 20) - nr
    rail = np.where(UU > SCREWS[1], np.maximum(rail, nose), rail)
    f = smin3(f, rail, d['k'])
    lugs = np.minimum(box(0, LUG_U - 6, 6, LUG_H - 6) - 6, box(0, LUG_U - 6, V_TOP + Z0 + 6, BR_H) - 6)
    f = smin3(f, lugs, d['k'])
    for fn in (VV - BR_H, -UU, UU - BR_D, -VV):
        f = np.maximum(f, fn)
    return f


# ------------------------------------------------------------------ uniform periodic cubic B-splines (fit, constraints)
def ubasis(s, n):
    """sparse basis of a periodic UNIFORM cubic B-spline with n control points at parameters s (mod 1)"""
    x = (np.asarray(s, float) % 1.0) * n
    i0 = np.floor(x).astype(int); t = x - i0
    w = np.stack([(1 - t) ** 3 / 6, (3 * t ** 3 - 6 * t ** 2 + 4) / 6, (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) / 6,
                  t ** 3 / 6], 1)
    cols = (i0[:, None] + np.arange(4)[None, :]) % n
    return sp.csr_matrix((w.ravel(), (np.repeat(np.arange(len(x)), 4), cols.ravel())), shape=(len(x), n))


def to_tck(c):
    """control points (n x 2) -> scipy periodic tck (knots (-3..n+3)/n, coefficients wrapped by 3)"""
    n = len(c)
    return (np.arange(-3, n + 4) / n, [np.r_[c[:, 0], c[:3, 0]], np.r_[c[:, 1], c[:3, 1]]], 3)


def ctrl(tck):
    return np.array(tck[1]).T[:-3].copy()


def fit_periodic(L, n=None, step=1.2, fair=0.05, params=None, fix_u=None, fix_v=None):
    """least squares periodic uniform cubic B-spline through ordered loop points L with a second-difference fairing
    term; control points listed in fix_u / fix_v ({index: value}) are held EXACTLY while the rest are fitted, so a flat
    and its transitions are fitted together (no overwrite after the fit). params: the points' curve parameters (default
    chord length). C2 everywhere by construction."""
    if params is None:
        P = np.vstack([L, L[:1]])
        sl = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
        params = sl[:-1] / sl[-1]
        if n is None:
            n = max(12, int(round(sl[-1] / step)))
    A = ubasis(params, n)
    Dm = sp.lil_matrix((n, n))
    for i in range(n):
        Dm[i, (i - 1) % n] += 1; Dm[i, i] -= 2; Dm[i, (i + 1) % n] += 1
    Dm = Dm.tocsr()
    M = (A.T @ A + fair * len(params) / n * (Dm.T @ Dm)).toarray()
    out = []
    for k, fix in ((0, fix_u or {}), (1, fix_v or {})):
        b = A.T @ L[:, k]
        if not fix:
            out.append(np.linalg.solve(M, b)); continue
        F = np.array(sorted(fix)); xF = np.array([fix[i] for i in F])
        R = np.setdiff1d(np.arange(n), F)
        xR = np.linalg.solve(M[np.ix_(R, R)], b[R] - M[np.ix_(R, F)] @ xF)
        x = np.empty(n); x[F] = xF; x[R] = xR
        out.append(x)
    return to_tck(np.c_[out[0], out[1]])


FAIR_CUT = 1.5                               # fairing keeps shapes longer than FAIR_CUT / |k| (R2 corner: 3 mm)


def fair_loop(tck, fix_u, fix_v, lam, reach=3.0, sigma=1.5):
    """curvature-variation fairing of a closed control net: minimise |c - c0|^2 + sum_i w_i |c_i-1 - 3c_i + 3c_i+1 -
    c_i+2|^2 with the flats' control points (fix_u / fix_v) held. w_i follows the loop's own curvature (the largest |k|
    within +-reach mm, smoothed over sigma mm): ripples shorter than FAIR_CUT / |k| go, capped at lam (about 24 mm on
    the long sweeps), so the sweeps lose raster ripples and lumps, each R7 fillet has one curvature hump, and the
    tight R2-R5 rounds keep their radii. Their curvature stays two- or three-peaked, as before (the nose top 0.47 ->
    0.12 -> 0.36 /mm): curvature variation, not a lump."""
    c0 = ctrl(tck); n = len(c0); m = 8
    p = np.arange(m * n) / (m * n)
    x1, y1 = splev(p, tck, der=1); x2, y2 = splev(p, tck, der=2)
    speed = np.hypot(x1, y1)
    ds = speed.mean() / (m * n)
    k = nd.grey_dilation(np.abs(x1 * y2 - y1 * x2) / speed ** 3, size=int(2 * reach / ds) + 1, mode='wrap')
    k = nd.gaussian_filter1d(k, sigma / ds, mode='wrap')
    kc = k[((np.arange(n) - 1) * m) % (m * n)]                          # control point i peaks at parameter (i-1)/n
    h = speed.mean() / n
    w = np.minimum(lam, (FAIR_CUT / np.maximum(kc, 1e-9) / (2 * math.pi * h)) ** 6)
    w = (w + np.roll(w, -1)) / 2                                        # row i spans control points i-1 .. i+2
    D = sp.csr_matrix((np.tile([-1.0, 3.0, -3.0, 1.0], n),
                       (np.repeat(np.arange(n), 4), (np.arange(n)[:, None] + np.arange(-1, 3)[None, :]).ravel() % n)),
                      shape=(n, n))
    M = (sp.identity(n) + D.T @ sp.diags(w) @ D).tocsr()
    out = []
    for kk, fix in ((0, fix_u), (1, fix_v)):
        F = np.array(sorted(fix), int); R = np.setdiff1d(np.arange(n), F)
        x = np.empty(n); x[F] = [fix[i] for i in F]
        x[R] = splu(M[R][:, R].tocsc()).solve(c0[R, kk] - M[R][:, F] @ x[F])
        out.append(x)
    return to_tck(np.c_[out[0], out[1]])


def _loops(f, X=None, Y=None):
    X = UU if X is None else X; Y = VV if Y is None else Y
    return [np.asarray(L) for L in contourpy.contour_generator(X, Y, f).lines(0.0) if len(L) > 20]


def flat_masks(c, d, seat_depth):
    """control points that belong to a functional flat: {index: value} for u and v"""
    fu, fv = {}, {}
    for i, (u, v) in enumerate(c):
        if v > BR_H - 1.5 and 2 < u < d['top_flat_end']:
            fv[i] = BR_H                                                   # the shelf face
        if u < 0.8 and ((4 < v < LUG_H - 4) or (V_TOP + Z0 + 4 < v < BR_H - 4)):
            fu[i] = 0.0                                                    # lug back faces in the forks
        for s, dep in seat_depth.items():
            if abs(u - s) <= SEAT_HALF + 0.5 and abs(v - (BR_H - dep)) < 2.0:
                fv[i] = BR_H - dep                                         # flat head seats
    return fu, fv


def outline(d=DESIGN, seat_depth=SEAT_DEPTH, kink=False, snap='fit', refair=True):
    """design field -> rounded binary -> loops -> closed uniform cubic B-splines; the flats are constraints of the fit
    (snap='fit'); the rear seat flat's two transitions are REAR_FILLET rounds that fit beside the Ø8 head, the shelf
    face's front corner NOSE_TOP_R. snap='overwrite' with refair=False is the 054a7dd outline (fit, then control
    points moved onto the flats; an r_close fillet squeezed against the flat): an inflection pair and R 1.2 next to
    the rear seat, the fairness gate's broken variant. kink=True: control polygons (C0)."""
    def opening(B, r):
        D1 = nd.distance_transform_edt(B) * RES > r
        return nd.distance_transform_edt(~D1) * RES <= r

    def closing(B, r):
        B1 = nd.distance_transform_edt(~B) * RES <= r
        return (nd.distance_transform_edt(B1) * RES > r) | B
    B0 = design_field(d, seat_depth, refair) < 0
    B = opening(B0, d['r_open'])
    B8 = closing(B, d['r_close'])
    B = B8
    if refair:                        # the rear seat flat: the round where it runs into the rise, and the fillet from
        s0, v0 = SCREWS[0], BR_H - seat_depth[SCREWS[0]]            # the top lug's front edge (only 4.2 of room there);
        rise = (UU > s0 + SEAT_HALF - 4) & (UU < s0 + SEAT_HALF + 5) & (VV > v0 - 3) & (VV < v0 + 5)
        lug = (UU > LUG_U - 1) & (UU < s0 - SEAT_HALF + 5) & (VV > V_TOP + Z0) & (VV < v0 + 1)
        nose = (UU > d['top_flat_end'] - 6) & (VV > BR_H - 8)                       # the shelf face's front corner
        B = np.where(rise, closing(opening(B0, REAR_FILLET), d['r_close']), B)
        B = np.where(lug, closing(opening(B0, d['r_open']), REAR_FILLET), B)
        B = np.where(nose, closing(opening(B0, NOSE_TOP_R), d['r_close']), B)
    B &=(VV <= BR_H) & (UU >= 0) & (UU <= BR_D) & (VV >= 0)
    holes, nh = nd.label(~B)
    for k in range(1, nh + 1):                                                                # no opening under Ø16
        hk = holes == k
        if not hk[0, 0] and (nd.distance_transform_edt(hk) * RES).max() < 8.0:
            B |= hk
    lab, n = nd.label(B)
    if n > 1:
        B = lab == (1 + int(np.argmax(nd.sum(B, lab, range(1, n + 1)))))
    sdf = nd.gaussian_filter(sdf_from_binary(B), 0.5 / RES)
    contours = _loops(sdf)
    outer = int(np.argmax([len(L) for L in contours]))
    loops = []
    for li, L in enumerate(contours):
        L = L[::3]
        tck = fit_periodic(L, step=d['cp_step'], fair=d['fair'])
        c = ctrl(tck)
        fu, fv = flat_masks(c, d, seat_depth)
        if snap == 'fit':
            P = np.vstack([L, L[:1]]); sl = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
            tck = fit_periodic(L, n=len(c), fair=d['fair'], params=sl[:-1] / sl[-1], fix_u=fu, fix_v=fv)
            c = ctrl(tck)
        else:
            for i, x in fu.items(): c[i, 0] = x
            for i, x in fv.items(): c[i, 1] = x
        c[:, 0] = np.clip(c[:, 0], 0.0, BR_D); c[:, 1] = np.clip(c[:, 1], 0.0, BR_H)          # inside the envelope
        tck = to_tck(c)
        if li == outer and d.get('outer_fair'):                       # the silhouette: one fair stroke per segment
            c = ctrl(fair_loop(tck, fu, fv, d['outer_fair']))
            c[:, 0] = np.clip(c[:, 0], 0.0, BR_D); c[:, 1] = np.clip(c[:, 1], 0.0, BR_H)
            tck = to_tck(c)
        if kink:
            tck = ('poly', c)
        loops.append(tck)
    return loops


def sample(tck, n=4000):
    if isinstance(tck[0], str):
        P = tck[1]; P = np.vstack([P, P[:1]])
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
        t = np.linspace(0, s[-1], n, endpoint=False)
        return np.c_[np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])]
    u, v = splev(np.linspace(0, 1, n, endpoint=False), tck)
    return np.c_[u, v]


def loop_area(tck):
    P = sample(tck, 2000)
    return 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])


def raster(loops, holes=True, X=None, Y=None):
    """the outline as a field (negative inside); holes cut the M3 pins"""
    from matplotlib.path import Path as MPath
    X = UU if X is None else X; Y = VV if Y is None else Y
    inside = np.zeros(X.size, int); pts = np.c_[X.ravel(), Y.ravel()]
    for tck in loops:
        inside += MPath(sample(tck)).contains_points(pts)
    B = (inside % 2 == 1).reshape(X.shape)
    f = sdf_from_binary(B)
    if holes:
        for (pu, pv) in PINS:
            f = np.maximum(f, M3_CLEAR / 2 - np.hypot(X - pu, Y - pv))
    return f


# ------------------------------------------------------------------ edge rounds: exact distance field, profiles, sections
R_OUT, R_WIN = 1.8, 1.2                      # constant radii; no screw-seat shrink or local curvature cap
BED_C = (1.0, 0.7)                           # 45 degree bed start, tangent to the bed-side arc
BED_R = (1.8, 1.2)
SEAT_ROUND = 1.0
FORK_FREE = 16.5                             # no round inside the forks (lug faces flat, full width) ...
FORK_RAMP = 5.5                              # ... rising to full over this length in front of the cheeks
ENTRY_CHAMFER = 0.6                          # 45 deg lead-in on the lug back-face edges
Z_LEVELS = [round(z, 3) for z in np.r_[np.arange(0, 3.26, 0.25), np.arange(8.75, 12.001, 0.25)]]


def smooth01(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def loop_frame(tck, hole=False, m=4):
    """m samples per control point along a loop: parameters, points, unit normals INTO the material (inward for the
    silhouette, outward for a window) and the material-side convex radius (inf where concave or straight)"""
    n = len(ctrl(tck)); p = np.arange(m * n) / (m * n)
    x, y = splev(p, tck); x1, y1 = splev(p, tck, der=1); x2, y2 = splev(p, tck, der=2)
    sp_ = np.hypot(x1, y1)
    sgn = np.sign(loop_area(tck)) * (-1.0 if hole else 1.0)
    k = sgn * (x1 * y2 - y1 * x2) / sp_ ** 3
    return p, np.c_[x, y], sgn * np.c_[-y1, x1] / sp_[:, None], np.where(k > 1e-9, 1 / np.maximum(k, 1e-9), np.inf)


def medial_depth(P, N, others=None, tmax=8.0, dt=0.05):
    """how far each sample can go into the material along its normal before another part of the boundary (this loop
    or `others`, more boundary samples) is nearer: the depth of the medial axis (a convex corner's radius; half a
    member's width)"""
    tree = cKDTree(P if others is None else np.vstack([P, others]))
    h = np.full(len(P), tmax)
    alive = np.ones(len(P), bool)
    for t in np.arange(dt, tmax, dt):
        d, _ = tree.query(P[alive] + N[alive] * t)
        stop = np.zeros(len(P), bool); stop[np.where(alive)[0][d < t - 0.03]] = True
        h[stop] = t; alive &= ~stop
        if not alive.any():
            break
    return h


def round_cap(P, rc, frac=0.8, h=None):
    """the largest round a loop takes: frac x its local convex radius (and x the medial depth h), held over +-4 mm and
    smoothed (sigma 1 mm) along the loop, never above that itself (an inset deeper than a convex corner's radius, or
    than half a member, folds or closes the section)"""
    ds = np.hypot(*np.diff(np.vstack([P, P[:1]]), axis=0).T).mean()
    r = np.minimum(frac * rc, 10.0)
    if h is not None:
        r = np.minimum(r, frac * h)
    rm = -nd.grey_dilation(-r, size=max(3, int(8.0 / ds)), mode='wrap')
    return np.minimum(nd.gaussian_filter1d(rm, max(1.0, 1.0 / ds), mode='wrap'), r)


def round_strength(u, v):
    """Small perimeter lead-in inside the forks, easing to full radius by u22.
    No radius changes around either shelf screw; the bearing faces stay flat.
    """
    fork = (v <= LUG_H + 2) | (v >= V_TOP + Z0 - 2)
    s = np.where(fork, 0.08 + 0.92 * smooth01((u - FORK_FREE) / FORK_RAMP), 1.0)
    return s


def loop_rounds(loops, scale=1.0):
    """per loop: (params, points, material normals, top radius, bed chamfer, bed radius) along the loop"""
    outer = int(np.argmax([abs(loop_area(t_)) for t_ in loops]))
    frames = [loop_frame(t_, hole=i != outer) for i, t_ in enumerate(loops)]
    out = []
    for i, (t_, (p, P, N, rc)) in enumerate(zip(loops, frames)):
        s = round_strength(P[:, 0], P[:, 1]) * scale
        Rt = (R_OUT if i == outer else R_WIN) * s
        Rb = (BED_R[0] if i == outer else BED_R[1]) * s
        Cb = np.minimum((BED_C[0] if i == outer else BED_C[1]) * s, Rb)
        out.append((p, P, N, Rt, Cb, Rb))
    return out


def sdf_exact(loops, scale=1.0):
    """signed distance to the spline outline (negative inside) from dense samples, the nearest loop's index, a lookup
    (tree, loop ids, parameters), and the nearest outline point's rounds as maps (top R, bed chamfer, bed R)"""
    samp, lid, par, rmap = [], [], [], []
    for i, (t_, (p, P, N, Rt, Cb, Rb)) in enumerate(zip(loops, loop_rounds(loops, scale))):
        n = 16000
        samp.append(sample(t_, n)); lid.append(np.full(n, i)); par.append(np.arange(n) / n)
        rmap.append(np.c_[[np.interp(par[-1], p, m_, period=1.0) for m_ in (Rt, Cb, Rb)]].T)
    S_, L_, P_, M_ = np.vstack(samp), np.concatenate(lid), np.concatenate(par), np.vstack(rmap)
    tree = cKDTree(S_)
    d, idx = tree.query(np.c_[UU.ravel(), VV.ravel()])
    inside = raster(loops, holes=False).ravel() < 0
    return (np.where(inside, -d, d).reshape(UU.shape), L_[idx].reshape(UU.shape), (tree, L_, P_),
            tuple(M_[idx, k].reshape(UU.shape) for k in range(3)))


def off_top(z, R, t=T):
    zt = t - R
    return np.where((z > zt) & (R > 1e-6), R - np.sqrt(np.clip(R ** 2 - (z - zt) ** 2, 0, None)), 0.0)


def off_bed(z, c, R, quarter=False):
    """bed-side inset at height z: a 45 deg run-out from the bed (inset c at z 0), then a round of radius R tangent to
    it and to the side wall. quarter=True is the broken variant: a plain quarter round down to the bed."""
    if quarter:
        return np.where((z < R) & (R > 1e-6), R - np.sqrt(np.clip(R ** 2 - (R - z) ** 2, 0, None)), 0.0)
    s2 = math.sqrt(2)
    zb = c + (s2 - 1) * R
    zt = zb - R / s2
    arc = R - np.sqrt(np.clip(R ** 2 - (zb - z) ** 2, 0, None))
    o = np.where(z <= zt, c - z, np.where(z < zb, arc, 0.0))
    return np.where(c > 1e-6, np.maximum(o, 0.0), 0.0)


def bed_profile_min_slope(c, R, quarter=False, n=4000):
    """steepest-overhang check of the bed-side profile: the smallest angle (deg) of the round's downward face to the bed"""
    z = np.linspace(0, T / 2, n)
    o = off_bed(z, np.full(n, c), np.full(n, R), quarter)
    do, dz = np.diff(o), np.diff(z)
    m = (do < -1e-9)
    if not m.any():
        return 90.0
    return float(np.degrees(np.arctan2(dz[m], -do[m])).min())


def inset_net(tck, p, N, o, fair=0.02):
    """control net of the loop moved INTO the material by o (per sample) along its normals: the base net plus a fitted
    displacement, so where o = 0 the base net comes back exactly"""
    return ctrl(tck) + ctrl(fit_periodic(N * o[:, None], n=len(ctrl(tck)), fair=fair, params=p))


def check_sections(secs, what):
    """every level: each section a simple loop, the windows inside the silhouette and clear of each other"""
    from shapely.geometry import Polygon
    keys = sorted(secs, key=lambda i: -abs(loop_area(to_tck(secs[i][0][1]))))
    for k in range(len(secs[keys[0]])):
        rings = [sample(to_tck(secs[i][k][1]), 2400) for i in keys]
        poly = Polygon(rings[0], rings[1:])
        assert poly.is_valid, f'{what}: the section at level {secs[keys[0]][k][0]} folds or touches'


def sections(loops, zs=Z_LEVELS, scale=1.0, quarter=False):
    """per loop: the control nets of the rounded outline at every z level: normal offsets of the base loop at the base
    loop's own parameters, so the ruled bands between levels stay normal to the outline"""
    def env(c):                                                         # inside the envelope (convex hull property)
        c[:, 0] = np.clip(c[:, 0], 0.0, BR_D); c[:, 1] = np.clip(c[:, 1], 0.0, BR_H)
        return c
    out = {i: [(z, env(inset_net(t_, p, N, off_top(z, Rt) + off_bed(z, Cb, Rb, quarter)))) for z in zs]
           for i, (t_, (p, P, N, Rt, Cb, Rb)) in enumerate(zip(loops, loop_rounds(loops, scale)))}
    check_sections(out, 'bracket')
    return out


def fc_uniform(c, z=0.0, plane='uv', at=0.0):
    """FreeCAD periodic uniform cubic B-spline from control points; plane 'uv' -> (u, v, z), 'yz' -> (at, u, v)"""
    n = len(c)
    pts = [V(p[0], p[1], z) for p in c] if plane == 'uv' else [V(at, p[0], p[1]) for p in c]
    bs = Part.BSplineCurve(); bs.buildFromPolesMultsKnots(pts, [1] * (n + 1), list(np.arange(n + 1) / n), True, 3)
    return bs                                                             # periodic: OCC lofts these (not the clamped form)


def section_wire(c, z, plane, straight=None):
    """one section as a wire: the periodic spline, or with the parameter run `straight` (ta, tb) as a true line (its
    ruled band then is a true plane: a face that has to sit flush on another part's plane)"""
    bs = fc_uniform(c, z if plane == 'uv' else 0.0, plane, z)
    if straight is None:
        return Part.Wire(bs.toShape())
    ta, tb = straight
    rest = bs.copy(); rest.segment(tb, ta + 1.0)
    return Part.Wire([Part.LineSegment(bs.value(ta), bs.value(tb)).toShape(), rest.toShape()])


def lofted_body(secs, plane='uv', straight=None):
    """ruled bands through the sections of every loop + the two end faces (bullseye) -> one solid"""
    faces, ends = [], {}
    for li, lst in secs.items():
        wires = [section_wire(c, z, plane, (straight or {}).get(li)) for (z, c) in lst]
        loft = Part.makeLoft(wires, False, True)
        faces += loft.Faces
        ends.setdefault('lo', []).append(wires[0]); ends.setdefault('hi', []).append(wires[-1])
    for k in ('lo', 'hi'):
        faces += Part.makeFace(ends[k], 'Part::FaceMakerBullseye').Faces
    sh = Part.makeShell(faces)
    sh = sh.sewShape() or sh
    solid = Part.makeSolid(Part.makeShell(sh.Faces) if not isinstance(sh, Part.Shell) else sh)
    if solid.Volume < 0:
        solid.reverse()
    return solid


def mesh_volume(shape, lin=0.05):
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=lin, AngularDeflection=.2, Relative=False)
    return m.Volume


def arc_body(loops, scale=1.0, quarter=False):
    """Tensor-product cubic outline / rational quadratic arc surfaces.

    Each cross-section is a circular arc, with exact end tangents. Only the
    fork lead-out changes radius. Normal offsets are fitted once to the same
    periodic basis; no clipping, ruled strips or radius changes at the screws.
    """
    faces, ends = [], [[], []]
    outer = max(loops, key=lambda t_: abs(loop_area(t_)))
    reverse_sides = loop_area(outer) < 0
    for tck, (p, P, N, Rt, Cb, Rb) in zip(loops, loop_rounds(loops, scale)):
        base = ctrl(tck); n = len(base)
        def fit(values):
            return ctrl(fit_periodic(values, n=n, fair=0.0, params=p))
        nt, nb, nc = fit(N * Rt[:, None]), fit(N * Rb[:, None]), fit(N * Cb[:, None])
        rt, rb, cb = (fit(np.c_[r, r])[:, 0] for r in (Rt, Rb, Cb))
        def net(offset, height):
            return np.c_[base + offset, np.broadcast_to(height, (n,))]
        zb = cb + (math.sqrt(2) - 1) * rb
        lo = net(nc, 0.0)
        a = net(nb * (1 - 1 / math.sqrt(2)), zb - rb / math.sqrt(2))
        b = net(0.0, zb - rb * math.tan(math.pi / 8))
        c = net(0.0, zb)
        d = net(0.0, T - rt)
        e = net(0.0, T)
        hi = net(nt, T)
        patches = [([lo, a], [1., 1.]), ([a, b, c], [1., math.cos(math.pi / 8), 1.]),
                   ([c, d], [1., 1.]), ([d, e, hi], [1., math.sqrt(.5), 1.])]
        if quarter:
            lo, c = net(nb, 0.0), net(0.0, rb)
            patches = [([lo, net(0.0, 0.0), c], [1., math.sqrt(.5), 1.]),
                       ([c, d], [1., 1.]), ([d, e, hi], [1., math.sqrt(.5), 1.])]
        for nets, weights in patches:
            poles = [[V(*net_[i]) for net_ in nets] for i in range(n)]
            surf = Part.BSplineSurface()
            degree = len(nets) - 1
            surf.buildFromPolesMultsKnots(poles, [1] * (n + 1), [degree + 1] * 2,
                                         list(np.arange(n + 1) / n), [0., 1.], True, False, 3, degree,
                                         [weights] * n)
            # Trim into short parameter patches without changing the surface.
            # OCC's mesher can miss >0.5 mm of a long periodic side wall even
            # at 0.005 mm requested deflection; patch edges force it to sample
            # the actual curve locally. Shared edges remain exactly tangent.
            cuts = np.r_[np.arange(0, n, 16) / n, 1.0]
            for ua, ub in zip(cuts[:-1], cuts[1:]):
                patch = surf.copy()
                patch.segment(float(ua), float(ub), 0., 1.)
                face = patch.toShape()
                if reverse_sides: face.reverse()
                faces.append(face)
        for j, net_ in enumerate((lo, hi)):
            ends[j].append(Part.Wire(fc_uniform(net_[:, :2], net_[0, 2]).toShape()))
    for wires, direction in zip(ends, (-1, 1)):
        for face in Part.makeFace(wires, 'Part::FaceMakerBullseye').Faces:
            if face.normalAt(0, 0).z * direction < 0: face.reverse()
            faces.append(face)
    shell = Part.makeShell(faces)
    shell = shell.sewShape() or shell
    solid = Part.makeSolid(shell)
    if solid.Volume < 0:
        solid.reverse()
    return solid


# ------------------------------------------------------------------ FreeCAD solids
def teardrop_face(cx, cz, r, rho, plane):
    """teardrop profile (apex up, 45 deg flanks, apex rounded rho); plane: 'xz' (axis y) or 'yz' (axis x)"""
    s2 = math.sqrt(2)
    zc = s2 * (r - rho)
    def P(x, z):
        return V(cx + x, 0, cz + z) if plane == 'xz' else V(0, cx + x, cz + z)
    p1, p2 = P(r / s2, r / s2), P(-r / s2, r / s2)
    q1, q2 = P(rho / s2, zc + rho / s2), P(-rho / s2, zc + rho / s2)
    big = Part.Arc(p2, P(0, -r), p1).toShape()
    tip = Part.Arc(q1, P(0, zc + rho), q2).toShape()
    w = Part.Wire(Part.__sortEdges__([big, Part.LineSegment(p1, q1).toShape(), tip, Part.LineSegment(q2, p2).toShape()]))
    return Part.Face(w)


def bracket_solid(loops, rounded=True, scale=1.0, quarter=False):
    """Print frame (u,v,w), w=0..12: rational edge arcs and flat fork bearing
    faces, with a 0.6 mm lead-in on the lug back edges.
    """
    if rounded:
        body = arc_body(loops, scale=scale, quarter=quarter)
    else:
        wires = []
        for t_ in loops:
            wires.append(Part.Wire(fc_uniform(ctrl(t_)).toShape()))
        body = Part.makeFace(wires, 'Part::FaceMakerBullseye').extrude(V(0, 0, T))
    for v0, v1 in ((0.0, LUG_H), (V_TOP + Z0, BR_H)):                    # lead-in on the lug back edges
        for z0, sz in ((0.0, 1), (T, -1)):
            w = Part.makePolygon([V(-0.01, v0 - 1, z0 - sz * 0.01), V(ENTRY_CHAMFER, v0 - 1, z0 - sz * 0.01),
                                  V(-0.01, v0 - 1, z0 + sz * (ENTRY_CHAMFER + 0.01)), V(-0.01, v0 - 1, z0 - sz * 0.01)])
            body = body.cut(Part.Face(w).extrude(V(0, v1 - v0 + 2, 0)))
    for (pu, pv) in PINS:                                                 # M3 pins: vertical in print, round
        body = body.cut(Part.makeCylinder(M3_CLEAR / 2, T + 2, V(pu, pv, -1), V(0, 0, 1)))
    for s, dep in SEAT_DEPTH.items():                                     # wood-screw bores along v: teardrops
        y0 = BR_H - dep - 0.5
        fc = teardrop_face(s, T / 2, BORE_R, ROOF_R, 'xz'); fc.translate(V(0, y0, 0))
        body = body.cut(fc.extrude(V(0, dep + 1.0, 0)))
    if not rounded:
        body = body.removeSplitter()
    assert body.isValid() and len(body.Solids) == 1, 'bracket is not one valid solid'
    return body


def to_clamp_local(shape_print):
    """print frame -> top clamp-local frame (x across, y from the rod axis, z up from the top receiver centre)"""
    s = shape_print.copy()
    m = A.Matrix(0, 0, 1, -T / 2, 1, 0, 0, PLATE_FRONT_Y, 0, 1, 0, -V_TOP, 0, 0, 0, 1)
    s.transformShape(m)
    return s


# ------------------------------------------------------------------ the adapters: hook-j interface + outline-following fork
CHEEK_GRIP_U = LUG_U - 1.0                   # the cheeks grip the lug up to here; beyond, 0.3 mm relief
CHEEK_RELIEF = 0.3
CHEEK_ROUND = 2.0                            # outer-face edge round of the cheeks (the bracket's language)
CHEEK_SLOPE = 55.0                           # every downward edge of a cheek is at least this steep (strict gate: 45)
CHEEK_INSET = 3.0                            # beyond the fork the cheek stays this far inside the bracket's silhouette
CHEEK_TIP_R = 3.0                            # convex corners (the tip) at least this round
PLATE_HALF = 11.0                            # hook-j plate half width: the cheeks stand 0.95 proud, R1 shoulder
ADAPTERS = {'top': dict(v_c=V_TOP), 'bottom': dict(v_c=V_BOT)}


def cheek_profile(which, f, slope=CHEEK_SLOPE):
    """the cheek's side profile in bracket coordinates (u, v): the bracket's own silhouette around this lug (flush in
    the fork, CHEEK_INSET inside it beyond, off the edge rounds) within the adapter's height (bed z -14 .. z +23), its
    lower edge made support-free (every downward edge >= slope: it follows the bracket where the bracket's edge is that
    steep, else it rises straight at slope), convex corners rounded CHEEK_TIP_R; fitted G2 with the plate front, the
    bed and (top adapter) the z +23 top held exactly"""
    a = ADAPTERS[which]
    vb, vt = a['v_c'] + Z0, a['v_c'] + Z1
    back = -3.0                         # round continues behind the plate plane before trimming
    m = CHEEK_INSET * smooth01((UU - FORK_FREE) / FORK_RAMP)
    B = ((f + m < 0) | (UU <= LUG_U - 4)) & (VV <= vt) & (VV >= vb) & (UU >= back)
    if which == 'top':
        # A single flat rail, not the inset field's 0.9 mm step at the lead-out.
        last = float(UU[B].max())
        B |= (UU >= back) & (UU <= last) & (VV >= vt-3) & (VV <= vt)
    lab, _ = nd.label(B)
    B = lab == lab[int(round((a['v_c'] + 6) / RES)), int(round((PIN_U + 6) / RES))]         # the part around the lug
    # support-free lower edge: off the bed lo*(u) = max(lo(u), lo(u') + (u - u') tan(slope) for every earlier u')
    k = math.tan(math.radians(slope))
    u1 = UU[0]
    lo = np.where(B.any(0), VV[:, 0][np.argmax(B, 0)], np.inf)
    bed = lo <= vb + 2 * RES + 1e-9                                     # columns standing on the bed
    lo = np.where(bed, vb, lo)
    B |= bed[None, :] & (VV >= vb) & (VV <= vb + 3 * RES)
    pref = np.maximum.accumulate(np.where(np.isfinite(lo) & ~bed, lo - k * u1, -np.inf))   # off the bed: climb
    u_e = np.maximum.accumulate(np.where(bed, u1, -np.inf))                                  # last bed column so far
    lo_s = np.where(bed, vb, np.maximum.reduce([lo, pref + k * u1, vb + k * (u1 - u_e)]))
    B &= VV >= lo_s[None, :] - 1e-9
    # convex corners rounded (opening), except at the plate front and on the bed (square there)
    r = int(round(CHEEK_TIP_R / RES))
    disk = np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r
    # Fill the small front notch before rounding: its previous tight tip forced
    # a local R0.8 cap. The free edge now accepts the same R2 throughout.
    pad = r+1
    B = nd.binary_closing(np.pad(B, pad), disk)[pad:-pad,pad:-pad]
    Bo = nd.binary_opening(np.pad(B, pad), disk)[pad:-pad,pad:-pad]
    B = Bo | (B & (VV < vb + CHEEK_TIP_R + 0.5) & (UU < LUG_U))
    sdf = nd.gaussian_filter(sdf_from_binary(B), 0.3 / RES)
    L = max(_loops(sdf), key=len)[::2]
    c = ctrl(fit_periodic(L, step=1.0, fair=0.05))
    fu = {i: back for i, (u, v) in enumerate(c) if u < back+.8 and vb+3 < v < vt-3}
    fv = {i: vb for i, (u, v) in enumerate(c) if v < vb+.8 and back+3 < u < LUG_U-4}
    fv.update({i: vt for i, (u, v) in enumerate(c) if v > vt-.05 and back+3 < u})
    P = np.vstack([L, L[:1]]); sl = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    c = ctrl(fit_periodic(L, n=len(c), fair=0.05, params=sl[:-1] / sl[-1], fix_u=fu, fix_v=fv))
    c[:, 0] = np.maximum(c[:, 0], back); c[:, 1] = np.clip(c[:, 1], vb, vt)
    return to_tck(c)


def cheek_solid(which, f, gap=FORK_GAP, ct=CHEEK_T):
    """one cheek (+x side, clamp-local): the profile through x gap/2 .. gap/2 + ct; its outer-face edges rounded
    CHEEK_ROUND continuing to the plate, with a separate functional bed relief; where a variant stands proud (x > 11)
    its back edge rounded R1 from the plate front onto the outer face"""
    a = ADAPTERS[which]
    prof = cheek_profile(which, f)
    p, P, N, rc = loop_frame(prof)
    s = smooth01((P[:, 1] - (a['v_c'] + Z0) - .4) / 2.6)
    Rm = CHEEK_ROUND * s
    x_in, x_out = gap / 2, gap / 2 + ct
    vb, vt = a['v_c'] + Z0, a['v_c'] + Z1
    # Same rational quarter-arc construction as the bracket. A tiny round at
    # the functional bed/plate edges avoids collapsed zero-radius patches
    # while leaving flat mounting and printing surfaces.
    Rm = np.maximum(Rm, .08)
    c = ctrl(prof); n = len(c)
    offset = ctrl(fit_periodic(N * Rm[:, None], n=n, fair=0., params=p))
    radius = ctrl(fit_periodic(np.c_[Rm, Rm], n=n, fair=0., params=p))[:, 0]
    c = c + [PLATE_FRONT_Y, -a['v_c']]
    def net(x, yz):
        return np.c_[np.broadcast_to(x, (n,)), yz]
    inner, start = net(x_in, c), net(x_out - radius, c)
    corner, outer = net(x_out, c), net(x_out, c + offset)
    faces = []
    for nets, weights in (([inner, start], [1., 1.]),
                          ([start, corner, outer], [1., math.sqrt(.5), 1.])):
        surf = Part.BSplineSurface(); degree = len(nets)-1
        surf.buildFromPolesMultsKnots([[V(*q[i]) for q in nets] for i in range(n)],
            [1]*(n+1), [degree+1]*2, list(np.arange(n+1)/n), [0., 1.], True, False, 3, degree, [weights]*n)
        cuts = np.r_[np.arange(0, n, 16) / n, 1.0]
        for ua, ub in zip(cuts[:-1], cuts[1:]):
            patch = surf.copy(); patch.segment(float(ua), float(ub), 0., 1.)
            face = patch.toShape()
            if loop_area(prof) < 0: face.reverse()
            faces.append(face)
    for net_, direction in ((inner, -1), (outer, 1)):
        face = Part.Face(Part.Wire(fc_uniform(net_[:, 1:], plane='yz', at=net_[0, 0]).toShape()))
        if face.normalAt(0, 0).x * direction < 0: face.reverse()
        faces.append(face)
    shell = Part.makeShell(faces); shell = shell.sewShape() or shell
    body = Part.makeSolid(shell)
    if body.Volume < 0: body.reverse()
    body = body.cut(Part.makeBox(100, 50, 100, V(-50, PLATE_FRONT_Y-50-.001, -50)))
    assert body.isValid() and len(body.Solids) == 1, f'{which} rounded cheek'
    # 45 degree elephant-foot relief on the outer bottom edge only.
    r = CHEEK_BED_CHAMFER
    pts = [V(x_out-r-.01, PLATE_FRONT_Y-1, Z0-.01), V(x_out+1, PLATE_FRONT_Y-1, Z0-.01),
           V(x_out+1, PLATE_FRONT_Y-1, Z0+r+1), V(x_out-r-.01, PLATE_FRONT_Y-1, Z0-.01)]
    body = body.cut(Part.Face(Part.makePolygon(pts)).extrude(V(0, 100, 0)))
    if x_out > PLATE_HALF + 0.3:                      # proud of the plate's side: a round shoulder off the plate front
        r = 1.0; cx = x_out - r + 0.01                # (an R1 arc from 0.2 beside the plate onto the outer face)
        cy = PLATE_FRONT_Y + math.sqrt(r ** 2 - (PLATE_HALF + 0.2 - cx) ** 2)
        cutter = Part.makeBox(3.0, cy - PLATE_FRONT_Y + 1.0, Z1 - Z0 + 2, V(PLATE_HALF, PLATE_FRONT_Y - 1.0, Z0 - 1))
        cutter = cutter.cut(Part.makeCylinder(r, Z1 - Z0 + 4, V(cx, cy, Z0 - 2), V(0, 0, 1)))
        body = body.cut(cutter)
        assert body.isValid() and len(body.Solids) == 1, f'{which} cheek shoulder'
    return body, prof


def back_run(prof):
    """the parameter run where the profile lies exactly on the plate front (every span whose 4 control points sit at
    u = 0): it becomes a true line, so the cheek's back is a true plane flush on the plate"""
    c = ctrl(prof); n = len(c)
    on = np.abs(c[:, 0]) < 1e-12
    span = np.array([on[[(i + k) % n for k in range(4)]].all() for i in range(n)])
    assert span.any() and not span.all()
    i0 = int(np.argmax(~span)); idx = np.roll(np.arange(n), -i0)                  # start the scan off the run
    runs, cur = [], []
    for i in idx:
        if span[i]:
            cur.append(i)
        elif cur:
            runs.append(cur); cur = []
    if cur:
        runs.append(cur)
    run = max(runs, key=len)
    ta = run[0] / n
    tb = ta + len(run) / n
    return ta, tb


def adapter_solid(which, f=None, gap=FORK_GAP, grip=NUT_GRIP, ct=CHEEK_T, head_depth=None):
    """hook-j's tongue, plate and captive M3 lock nut (ring_holder.hook_interface: accessories.py's own build) plus the
    fork: two outline-following cheeks gripping the 12 mm lug, 2 M3 x 18 in teardrop holes, the socket heads recessed
    in the -x cheek, the nuts hidden in pockets on the +x cheek's INNER face (closed by the lug), blind bolt ends.
    Clamp-local, printed standing as installed (bed at z -14)."""
    if f is None:
        f = sdf_exact(outline())[0]
    hd = HEAD_DEPTH if head_depth is None else head_depth
    cheek, prof = cheek_solid(which, f, gap, ct)
    # A 1 micron overlap avoids a coincident B-spline/plane boolean at the
    # mounting face; it is inside the back plate, below export tolerance.
    cheek.translate(V(0, -.001, 0))
    other = cheek.mirror(V(0, 0, 0), V(1, 0, 0))
    body = PH.hook_interface().fuse(cheek).fuse(other)
    x_in, x_out = gap / 2, gap / 2 + ct
    relief = Part.makeBox(CHEEK_RELIEF + 0.01, 200, 60, V(x_in - 0.01, PLATE_FRONT_Y + CHEEK_GRIP_U, Z0 - 1))
    body = body.cut(relief).cut(relief.mirror(V(0, 0, 0), V(1, 0, 0)))
    for dz in PIN_DZ:
        y = PLATE_FRONT_Y + PIN_U
        fc = teardrop_face(y, dz, M3_CLEAR / 2, 0.5, 'yz'); fc.translate(V(-x_out - 1, 0, 0))
        body = body.cut(fc.extrude(V(x_out + 1 + x_out - BLIND_SKIN, 0, 0)))                    # blind in the +x cheek
        fc = teardrop_face(y, dz, HEAD_D / 2, 0.8, 'yz'); fc.translate(V(-x_out - 1, 0, 0))
        body = body.cut(fc.extrude(V(hd + 1, 0, 0)))                                           # recessed head
        body = body.cut(nut_pocket(y, dz, x_in, grip, inner=True))                             # hidden nut
    assert body.isValid() and len(body.Solids) == 1, f'{which} adapter is not one valid solid'
    return body, prof


def nut_pocket(y, z, x_face, grip, depth=None, inner=False):
    """hex pocket, vertex up, a 45 deg roof over the top vertex (support-free), AF = nut AF - 2 grip; from the +x face
    (outer) or from the inner face at x_face going +x (inner)"""
    depth = NUT_DEPTH if depth is None else depth
    af = NUT_AF - 2 * grip
    r = af / math.sqrt(3)
    pts = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in (90, 150, 210, 270, 330, 30)]
    sx, sz = pts[5]
    prof = [(0.0, sz + sx), pts[1], pts[2], pts[3], pts[4], pts[5]]
    x0 = x_face - 1 if inner else x_face + 1
    w = Part.makePolygon([V(x0, y + a, z + b) for a, b in prof] + [V(x0, y + prof[0][0], z + prof[0][1])])
    return Part.Face(w).extrude(V(depth + 1, 0, 0) if inner else V(-(depth + 1), 0, 0))


def coupon_solid():
    """fork gaps 11.9 .. 10.3 (notches 1..5) on a 4 mm base with the production cheek (CHEEK_T = 5.0 mm), its blind M3 teardrop hole,
    recessed head and hidden inner nut pocket; a nut strip with one pocket per NUT_GRIP_COUPON value (notches 1..n);
    a 12 mm test lug printed flat like the bracket. All support-free."""
    parts = []
    H, L = 16.0, 16.0
    x = 0.0
    for i, g in enumerate(FORK_GAP_COUPON):
        w = g + 2 * CHEEK_T
        s = Part.makeBox(w, L, 4, V(x, 0, 0)).fuse(Part.makeBox(CHEEK_T, L, H, V(x, 0, 4))) \
            .fuse(Part.makeBox(CHEEK_T, L, H, V(x + CHEEK_T + g, 0, 4)))
        fc = teardrop_face(L / 2, 4 + H / 2, M3_CLEAR / 2, 0.5, 'yz'); fc.translate(V(x - 1, 0, 0))
        s = s.cut(fc.extrude(V(w + 1 - BLIND_SKIN, 0, 0)))
        fc = teardrop_face(L / 2, 4 + H / 2, HEAD_D / 2, 0.8, 'yz'); fc.translate(V(x - 1, 0, 0))
        s = s.cut(fc.extrude(V(HEAD_DEPTH + 1, 0, 0)))
        s = s.cut(nut_pocket(L / 2, 4 + H / 2, x + CHEEK_T + g, COUPON_FORK_NUT_GRIP, inner=True))
        for k in range(i + 1):
            s = s.cut(_notch(x + 1.0, L - 1.5 - k * 2.6, 4 + H))
        parts.append(s); x += w + 6
    pitch = 12.0
    st = Part.makeBox(CHEEK_T, pitch * len(NUT_GRIP_COUPON) + 4, 16, V(x, 0, 0))
    for i, g in enumerate(NUT_GRIP_COUPON):
        y = 8 + i * pitch
        fc = teardrop_face(y, 8, M3_CLEAR / 2, 0.5, 'yz'); fc.translate(V(x - 1, 0, 0))
        st = st.cut(fc.extrude(V(CHEEK_T + 2, 0, 0)))
        st = st.cut(nut_pocket(y, 8, x + CHEEK_T, g))
        for k in range(i + 1):
            st = st.cut(_notch(x + 1.0, y - 3.5 + k * 1.6, 16, along='y'))
    parts.append(st); x += CHEEK_T + 6
    lug = Part.makeBox(30, 37, T, V(x, 0, 0))
    for dz in PIN_DZ:
        lug = lug.cut(Part.makeCylinder(M3_CLEAR / 2, T + 2, V(x + PIN_U, 14 + dz, -1), V(0, 0, 1)))
    parts.append(lug)
    return Part.makeCompound(parts)


def _notch(x, y, z_top, along='x'):
    """a small 45 deg V notch cut down from a top edge (open upward: support-free)"""
    d = 1.2 if along == 'x' else 0.7
    if along == 'x':
        w = Part.makePolygon([V(x, y - d, z_top + 0.01), V(x, y + d, z_top + 0.01), V(x, y, z_top - d), V(x, y - d, z_top + 0.01)])
        return Part.Face(w).extrude(V(CHEEK_T - 2.0, 0, 0))
    w = Part.makePolygon([V(x - d + 2.5, y, z_top + 0.01), V(x + d + 2.5, y, z_top + 0.01), V(x + 2.5, y, z_top - d),
                          V(x - d + 2.5, y, z_top + 0.01)])
    return Part.Face(w).extrude(V(0, 0.8, 0))


# ------------------------------------------------------------------ analysis (used by the build record and the check)
E_PETG, NU = 2000.0, 0.35
W5 = 5 * 9.81
KE_D = 1 / (1 - NU ** 2) * np.array([[1, NU, 0], [NU, 1, 0], [0, 0, (1 - NU) / 2]])


def _bq4(xi, eta, h):
    dx = np.array([-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)]) / 4 * 2 / h
    dy = np.array([-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)]) / 4 * 2 / h
    B = np.zeros((3, 8)); B[0, 0::2] = dx; B[1, 1::2] = dy; B[2, 0::2] = dy; B[2, 1::2] = dx
    return B


def _ke():
    g = 1 / math.sqrt(3); K = np.zeros((8, 8))
    for xi in (-g, g):
        for eta in (-g, g):
            B = _bq4(xi, eta, 1.0); K += B.T @ KE_D @ B * 0.25
    return K


KE = _ke()


def bore_kt():
    """stress concentration at the teardrop bore, net section (Inglis on the teardrop's half height and apex radius)"""
    a = (BORE_R + math.sqrt(2) * (BORE_R - ROOF_R) + ROOF_R) / 2
    return 1 + 2 * math.sqrt(a / ROOF_R)


def thickness_map(loops=None, seat_depth=SEAT_DEPTH, rounded=True, field=None):
    """net thickness over the plate: 12, less the edge rounds near the outline (both faces) and, at the wood-screw
    bores (axis along v, centred in the thickness), the teardrop's extent through the thickness"""
    t = np.full(UU.shape, T)
    if rounded:
        f, _, _, (Rt, Cb, Rb) = field if field is not None else sdf_exact(loops)
        dep = np.maximum(-f, 0)
        zz = np.arange(0.125, T, 0.25)
        cnt = np.zeros(UU.shape)
        for z in zz:
            cnt += (off_top(z, Rt) <= dep) & (off_bed(z, Cb, Rb) <= dep)
        t = cnt * 0.25
    s2 = math.sqrt(2)
    for s, dep_s in seat_depth.items():
        du = np.abs(UU - s)
        circ = np.sqrt(np.clip(BORE_R ** 2 - du ** 2, 0, None))
        roof = np.clip(s2 * BORE_R - du, 0, None)
        ext = np.where(du < BORE_R, circ + np.maximum(roof, circ), 0.0)
        zone = (VV > BR_H - dep_s - 0.5) & (du < BORE_R)
        t = np.where(zone, t - ext, t)
    return t


def fe2d(f, seat_depth=SEAT_DEPTH, h=0.5, tmap=None):
    """2D plane stress with the thickness map (edge rounds, bores), pin holes CUT and their rims held (bonded M3), the
    bottom lug's back face bearing on the plate. LC1: 5 kg spread (the shelf bears along the flat top, resultant at
    mid-shelf); LC2: 5 kg at the shelf front edge (the shelf bears on the end of the flat top, the rear wood screw holds
    it down at its seat). ALL-FEATURE peak: every element, the pin rims included. At the wood-screw bores (axis along
    v) the components the bore concentrates are raised: sigma_uu (across the bore) by bore_kt(), the shear by 2 (a hole
    in longitudinal shear); sigma_vv runs along the bore axis and is not concentrated. Front drop: rigid shelf through
    the two screws (LC1) / the rear screw and the tip (LC2)."""
    nx, ny = int(round(BR_D / h)), int(round(BR_H / h))
    ix, iy = np.meshgrid(np.arange(nx), np.arange(ny)); ix, iy = ix.ravel(), iy.ravel()
    uc, vc = (ix + 0.5) * h, (iy + 0.5) * h
    val = nd.map_coordinates(f, [(vc + 6) / RES, (uc + 6) / RES], order=1, cval=1.0)
    sol = val < 0
    ix, iy, uc, vc = ix[sol], iy[sol], uc[sol], vc[sol]
    tm = thickness_map(None, seat_depth, rounded=False) if tmap is None else tmap
    te = np.maximum(nd.map_coordinates(tm, [(vc + 6) / RES, (uc + 6) / RES], order=0), 0.5)
    tb = thickness_map(None, seat_depth, rounded=False)
    inbore = nd.map_coordinates(tb, [(vc + 6) / RES, (uc + 6) / RES], order=0) < T - 1e-6
    nid = lambda i, j: j * (nx + 1) + i
    nodes = np.stack([nid(ix, iy), nid(ix + 1, iy), nid(ix + 1, iy + 1), nid(ix, iy + 1)], 1)
    edof = np.stack([2 * nodes[:, k] + d for k in range(4) for d in (0, 1)], 1)
    ndof = 2 * (nx + 1) * (ny + 1)
    K = sp.csc_matrix(((KE.ravel()[None, :] * (E_PETG * te)[:, None]).ravel(),
                       (np.kron(edof, np.ones((8, 1), int)).ravel(), np.kron(edof, np.ones((1, 8), int)).ravel())),
                      shape=(ndof, ndof))
    gu, gv = np.meshgrid(np.arange(nx + 1) * h, np.arange(ny + 1) * h); gu, gv = gu.ravel(), gv.ravel()
    used = np.zeros(ndof, bool); used[edof.ravel()] = True
    fixed = np.zeros(ndof, bool)
    for (pu, pv) in PINS:
        idx = np.where((np.hypot(gu - pu, gv - pv) <= M3_CLEAR / 2 + h * 1.01) & used[0::2])[0]
        fixed[2 * idx] = fixed[2 * idx + 1] = True
    idx = np.where((gu < 1e-6) & (gv <= LUG_H))[0]; fixed[2 * idx] = True
    free = np.where(used & ~fixed)[0]
    un = np.where(used[0::2])[0]; tr = cKDTree(np.c_[gu[un], gv[un]])
    near = lambda u, v: un[tr.query([u, v])[1]]
    top = np.where((np.abs(gv - BR_H) < 1e-6) & used[0::2])[0]; u = gu[top]
    F = np.zeros((ndof, 2))
    a = W5 / BR_D; b = W5 * (U_MID - BR_D / 2) / (BR_D ** 3 / 12)
    fl = np.clip(a + b * (u - BR_D / 2), 0, None); F[2 * top + 1, 0] = -fl * W5 / fl.sum()
    u_end = u.max(); tip = top[u >= u_end - 6]; u_tip = float(u[u >= u_end - 6].mean())
    f_tip = W5 * (U_FRONT - SCREWS[0]) / (u_tip - SCREWS[0])
    F[2 * tip + 1, 1] = -f_tip / len(tip)
    v_seat = BR_H - seat_depth[SCREWS[0]]
    seat = np.unique([near(uu, v_seat) for uu in np.arange(SCREWS[0] - 4, SCREWS[0] + 4.01, h)])
    F[2 * seat + 1, 1] += (f_tip - W5) / len(seat)
    U = np.zeros((ndof, 2)); U[free] = splu(K[free][:, free].tocsc(), permc_spec='MMD_AT_PLUS_A').solve(F[free])
    Bc = _bq4(0, 0, h)
    kt = bore_kt()
    out = dict(area=float(sol.sum() * h * h), mass=float((te * h * h).sum() * 1.27e-3), bore_kt=kt)
    for lc, name in ((0, 'spread'), (1, 'front_edge')):
        sig = E_PETG * (U[edof, lc] @ Bc.T) @ KE_D.T
        vm = np.sqrt(sig[:, 0] ** 2 - sig[:, 0] * sig[:, 1] + sig[:, 1] ** 2 + 3 * sig[:, 2] ** 2)
        su, sv, tau = kt * sig[:, 0], sig[:, 1], 2.0 * sig[:, 2]
        vmb = np.sqrt(su ** 2 - su * sv + sv ** 2 + 3 * tau ** 2)
        peak = np.where(inbore, vmb, vm)
        k = int(np.argmax(peak))
        dvf = lambda uu: U[2 * near(uu, BR_H) + 1, lc]
        p0, p1 = (SCREWS[0], SCREWS[1]) if lc == 0 else (SCREWS[0], u_tip)
        front = dvf(p1) + (dvf(p1) - dvf(p0)) / (p1 - p0) * (U_FRONT - p1)
        out[name] = dict(peak=float(peak[k]), at=(float(uc[k]), float(vc[k])), in_bore=bool(inbore[k]),
                         bore_peak=float(vmb[inbore].max()) if inbore.any() else 0.0,
                         peak_off_bore=float(vm[~inbore].max()), bore_peak_all_kt=float((vm * kt)[inbore].max()),
                         at_stress=[float(x) for x in (sig[k, 0], sig[k, 1], sig[k, 2], te[k])],
                         front_drop=float(-front))
    return out


def _h8(a, b, c):
    lam = E_PETG * NU / ((1 + NU) * (1 - 2 * NU)); mu = E_PETG / (2 * (1 + NU))
    D = np.zeros((6, 6)); D[:3, :3] = lam; D[range(3), range(3)] += 2 * mu; D[3:, 3:] = np.eye(3) * mu
    sg = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)
    def Bm(xi, et, ze):
        d = np.empty((8, 3))
        d[:, 0] = sg[:, 0] * (1 + sg[:, 1] * et) * (1 + sg[:, 2] * ze) / 8 / a
        d[:, 1] = sg[:, 1] * (1 + sg[:, 0] * xi) * (1 + sg[:, 2] * ze) / 8 / b
        d[:, 2] = sg[:, 2] * (1 + sg[:, 0] * xi) * (1 + sg[:, 1] * et) / 8 / c
        B = np.zeros((6, 24))
        B[0, 0::3] = d[:, 0]; B[1, 1::3] = d[:, 1]; B[2, 2::3] = d[:, 2]
        B[3, 0::3] = d[:, 1]; B[3, 1::3] = d[:, 0]; B[4, 1::3] = d[:, 2]; B[4, 2::3] = d[:, 1]
        B[5, 0::3] = d[:, 2]; B[5, 2::3] = d[:, 0]
        return B
    g = 1 / math.sqrt(3); K = np.zeros((24, 24))
    for xi in (-g, g):
        for et in (-g, g):
            for ze in (-g, g):
                B = Bm(xi, et, ze); K += B.T @ D @ B * a * b * c
    return K, D, Bm(0, 0, 0)


def sideways(f, P=10.0, h=2.0, layers=6, t=T, field=None, loops=None, rounded=True, material=None):
    """10 N sideways per bracket at the shelf front, carried to the bracket by the two wood screws (rigid shelf, lever
    split); 3D brick voxels, the thickness in 6 layers, the edge rounds removing the outer layers near the outline; pins
    bonded, lug faces held inside the 16 mm fork cheeks. ALL-FEATURE maximum von Mises (no percentile)."""
    nu_, nv_ = int(round(BR_D / h)), int(math.ceil(BR_H / h))
    cu, cv = np.meshgrid((np.arange(nu_) + 0.5) * h, (np.arange(nv_) + 0.5) * h)
    sol = nd.map_coordinates(f, [(cv + 6) / RES, (cu + 6) / RES], order=1, cval=1.0) < 0
    dz = t / layers
    if rounded and material is None:
        fx, _, _, (Rt, Cb, Rb) = field
        dep = np.maximum(-nd.map_coordinates(fx, [(cv + 6) / RES, (cu + 6) / RES], order=1), 0)
        Rt_, Cb_, Rb_ = [nd.map_coordinates(m, [(cv + 6) / RES, (cu + 6) / RES], order=1) for m in (Rt, Cb, Rb)]
    KE3, D3, Bc = _h8(h / 2, h / 2, dz / 2)
    nid = lambda i, j, k: (k * (nv_ + 1) + j) * (nu_ + 1) + i
    conn = []
    for k in range(layers):
        zc = (k + 0.5) * dz * T / t
        if material is not None:
            ok = material(cu, cv, zc)
        else:
            ok = sol & ((off_top(zc, Rt_) <= dep) & (off_bed(zc, Cb_, Rb_) <= dep) if rounded else True)
            # Horizontal teardrop bores: the old solver incorrectly filled these.
            dw = zc - T / 2
            for screw, depth in SEAT_DEPTH.items():
                du = np.abs(cu - screw)
                circle = np.sqrt(np.maximum(BORE_R ** 2 - du ** 2, 0))
                zroof = np.where(du <= ROOF_R / math.sqrt(2),
                                 math.sqrt(2) * (BORE_R - ROOF_R) + np.sqrt(np.maximum(ROOF_R**2 - du**2, 0)),
                                 math.sqrt(2) * BORE_R - du)
                void = (du < BORE_R) & (dw > -circle) & (dw < np.maximum(circle, zroof))
                ok &= ~(void & (cv > BR_H - depth - .5))
        iv, iu = np.where(ok)
        conn.append(np.stack([nid(iu, iv, k), nid(iu + 1, iv, k), nid(iu + 1, iv + 1, k), nid(iu, iv + 1, k),
                              nid(iu, iv, k + 1), nid(iu + 1, iv, k + 1), nid(iu + 1, iv + 1, k + 1),
                              nid(iu, iv + 1, k + 1)], 1))
    conn = np.vstack(conn)
    edof = (3 * conn[:, :, None] + np.arange(3)).reshape(-1, 24)
    nn = (nu_ + 1) * (nv_ + 1) * (layers + 1); ndof = 3 * nn
    K = sp.csc_matrix((np.tile(KE3.ravel(), len(edof)), (np.repeat(edof, 24, 1).ravel(), np.tile(edof, (1, 24)).ravel())),
                      shape=(ndof, ndof))
    gi = np.arange(nn); X = (gi % (nu_ + 1)) * h; Y = ((gi // (nu_ + 1)) % (nv_ + 1)) * h
    Z = (gi // ((nu_ + 1) * (nv_ + 1))) * dz - t / 2
    used = np.zeros(ndof, bool); used[edof.ravel()] = True
    fixed = np.zeros(ndof, bool)
    for (pu, pv) in PINS:
        idx = np.where(np.hypot(X - pu, Y - pv) <= max(M3_CLEAR / 2, h * 1.01))[0]
        for d_ in range(3): fixed[3 * idx + d_] = True
    inl = ((Y <= LUG_H) | (Y >= V_TOP + Z0)) & (X <= CHEEK_L) & (np.abs(np.abs(Z) - t / 2) < 1e-6)
    fixed[3 * np.where(inl)[0] + 2] = True
    free = np.where(used & ~fixed)[0]
    Fv = np.zeros(ndof); r2 = P * (U_FRONT - SCREWS[0]) / (SCREWS[1] - SCREWS[0]); pats = []
    for s, fz in ((SCREWS[0], P - r2), (SCREWS[1], r2)):
        cand = np.where((np.abs(X - s) <= 4) & used[0::3])[0]
        pt = cand[np.abs(Y[cand] - Y[cand].max()) < 1e-6]
        Fv[3 * pt + 2] = fz / len(pt); pats.append(pt)
    Uv = np.zeros(ndof); Uv[free] = splu(K[free][:, free].tocsc(), permc_spec='MMD_AT_PLUS_A').solve(Fv[free])
    w = [Uv[3 * pt + 2].mean() for pt in pats]
    front = w[0] + (U_FRONT - SCREWS[0]) / (SCREWS[1] - SCREWS[0]) * (w[1] - w[0])
    sig = (Uv[edof] @ Bc.T) @ D3.T
    vm = np.sqrt(0.5 * ((sig[:, 0] - sig[:, 1]) ** 2 + (sig[:, 1] - sig[:, 2]) ** 2 + (sig[:, 2] - sig[:, 0]) ** 2)
                 + 3 * (sig[:, 3] ** 2 + sig[:, 4] ** 2 + sig[:, 5] ** 2))
    return dict(front=float(front), vm_max=float(vm.max()), vm999=float(np.percentile(vm, 99.9)))


def cheek_stress(ct=CHEEK_T, head_depth=None):
    """the cheeks under the 5 kg cases, by hand (each cheek takes half; two bolts per fork): top adapter LC2 pull-out
    + the weight (the worst), bottom adapter the weight share if the bottom carried it all. Bolt bearing on the cheek
    hole (net thickness beside the recess / pocket) and net-section tension through the hole row, times Kt 3."""
    hd = HEAD_DEPTH if head_depth is None else head_depth
    e2 = SHELF_BACK + SHELF_D - (AXIS_Y + LOCK_Y)
    Hf = W5 * e2 / SPACING
    per_hole = math.hypot(Hf, W5) / 2 / 2
    t_head, t_nut = ct - hd, ct - NUT_DEPTH
    bearing = per_hole / (M3_CLEAR * min(t_head, t_nut))
    net_h = (Z1 - Z0) - 2 * HEAD_D
    net = (Hf / 2) / (net_h * ct + 2 * HEAD_D * min(t_head, t_nut)) * 3.0
    return dict(pull_out_N=Hf, per_cheek_hole_N=per_hole, bearing_MPa=bearing, net_section_kt3_MPa=net,
                peak=max(bearing, net))


def lkey_sweep(f, z_arm=-41.0, arm=112.0, r_env=2.0):
    """the upper lock's L-key (short arm in the M3 x 12, long arm level at z_arm under the top clamp centre): sweep the
    long arm about the lock axis (x 0, y LOCK_Y) and report which stroke directions hit the bracket, the wall or the
    rod. Angles from +x toward +y (into the room)."""
    v_arm = V_TOP + z_arm
    res = {}
    for ang in range(-60, 241, 5):
        a = math.radians(ang)
        r = np.linspace(0, arm, 300)
        x, y = r * math.cos(a), LOCK_Y + r * math.sin(a)
        u = y - PLATE_FRONT_Y
        inband = np.abs(x) <= T / 2 + r_env
        fv = nd.map_coordinates(f, [np.full_like(u, (v_arm + 6) / RES), (u + 6) / RES], order=1, cval=1.0)
        hit_br = bool((inband & (u >= -r_env) & (fv < r_env)).any())
        hit_wall = bool((y < -AXIS_Y + r_env).any())
        hit_rod = bool((np.hypot(x, y) < DOWEL_R + r_env).any())
        res[ang] = hit_br or hit_wall or hit_rod
    clear = lambda a0, a1: all(not res[a] for a in res if a0 <= a <= a1)
    return dict(side_right_0_60=clear(0, 60), side_left_120_180=clear(120, 180), forward_60_120=clear(60, 120),
                hits=[a for a, h in res.items() if h])


# ------------------------------------------------------------------ outputs
def export(shape, code, pose):
    CAD.mkdir(parents=True, exist_ok=True); PRINT.mkdir(parents=True, exist_ok=True)
    path = CAD / f'{code}.step'
    fresh = CAD / f'.{code}.new.step'
    shape.exportStep(str(fresh))
    stamp = lambda b: re.sub(rb"FILE_NAME\('([^']*)','[^']*'", rb"FILE_NAME('\1',''", b, count=1)
    if path.exists() and stamp(path.read_bytes()) == stamp(fresh.read_bytes()):
        fresh.unlink()                                                  # same shape: keep the file (only the date differs)
    else:
        fresh.replace(path)
    mesh = MeshPart.meshFromShape(Shape=pose, LinearDeflection=EXPORT_LINEAR,
                                  AngularDeflection=EXPORT_ANGULAR, Relative=False)
    bb = mesh.BoundBox
    origin = [(bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2, bb.ZMin]
    # print pose: centred, on the bed (the mesh's own
    mesh.translate(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)        # box: OCC's is loose)
    mesh.write(str(PRINT / f'{code}.stl'))
    return dict(volume=mesh.Volume, print_origin=origin, stl_bbox=[mesh.BoundBox.XMin, mesh.BoundBox.XMax, mesh.BoundBox.YMin,
                mesh.BoundBox.YMax, mesh.BoundBox.ZMin, mesh.BoundBox.ZMax],
                step_bbox=[shape.BoundBox.XMin, shape.BoundBox.XMax, shape.BoundBox.YMin, shape.BoundBox.YMax,
                           shape.BoundBox.ZMin, shape.BoundBox.ZMax])


def render_views(scenes, path):
    """Offscreen depth-buffered CAD views; smooth normals only across tangent edges."""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    from matplotlib.colors import to_rgb
    window = vtk.vtkRenderWindow(); window.SetOffScreenRendering(1)
    window.SetSize(1800, 1000); window.SetMultiSamples(4)
    for index, (parts, view, bounds, title) in enumerate(scenes):
        renderer = vtk.vtkRenderer(); renderer.SetViewport(index/len(scenes), 0, (index+1)/len(scenes), 1)
        renderer.SetBackground(1, 1, 1); window.AddRenderer(renderer)
        for shape, color, opacity in parts:
            points, facets = shape.tessellate(.025)
            xyz = np.array([[p.x, p.y, p.z] for p in points])
            triangles = np.c_[np.full(len(facets), 3), np.array(facets)].astype(np.int64)
            vp = vtk.vtkPoints(); vp.SetData(numpy_to_vtk(xyz, deep=True))
            cells = vtk.vtkCellArray(); cells.SetCells(len(facets), numpy_to_vtkIdTypeArray(triangles.ravel(), deep=True))
            poly = vtk.vtkPolyData(); poly.SetPoints(vp); poly.SetPolys(cells)
            clean = vtk.vtkCleanPolyData(); clean.SetInputData(poly)
            normals = vtk.vtkPolyDataNormals(); normals.SetInputConnection(clean.GetOutputPort())
            normals.SetFeatureAngle(40); normals.ConsistencyOn(); normals.AutoOrientNormalsOn()
            mapper = vtk.vtkPolyDataMapper(); mapper.SetInputConnection(normals.GetOutputPort())
            actor = vtk.vtkActor(); actor.SetMapper(mapper)
            prop = actor.GetProperty(); prop.SetColor(*to_rgb(color)); prop.SetOpacity(opacity)
            prop.SetInterpolationToPhong(); prop.SetAmbient(.25); prop.SetDiffuse(.75)
            prop.SetSpecular(.15); prop.SetSpecularPower(35)
            renderer.AddActor(actor)
        center = np.array(bounds).mean(1); view = np.array(view, float); view /= np.linalg.norm(view)
        right = np.cross(-view, [0,0,1]); right /= np.linalg.norm(right); up = np.cross(right, -view)
        corners = np.array([[x,y,z] for x in bounds[0] for y in bounds[1] for z in bounds[2]])-center
        camera = renderer.GetActiveCamera(); camera.ParallelProjectionOn()
        camera.SetPosition(*(center + 600*view)); camera.SetFocalPoint(*center); camera.SetViewUp(0,0,1)
        aspect = 1800/len(scenes)/1000
        camera.SetParallelScale(1.08*max(np.ptp(corners@up)/2, np.ptp(corners@right)/(2*aspect)))
        renderer.ResetCameraClippingRange()
        label = vtk.vtkTextActor(); label.SetInput(title); label.SetPosition(20, 950)
        label.GetTextProperty().SetFontSize(19); label.GetTextProperty().SetColor(.12,.12,.12)
        renderer.AddActor2D(label)
    window.Render()
    capture = vtk.vtkWindowToImageFilter(); capture.SetInput(window); capture.Update()
    writer = vtk.vtkPNGWriter(); writer.SetFileName(str(path)); writer.SetInputConnection(capture.GetOutputPort()); writer.Write()
    window.Finalize()


def render(bracket_print, adapters):
    bracket = to_clamp_local(bracket_print)
    parts = [(bracket, '#e9a04f', 1)]
    for which, zc in (('top', 0), ('bottom', -SPACING)):
        for name in ('clamp-front', 'clamp-rear', 'cover'):
            shape = Part.Shape(); shape.read(str(CAD / f'{name}.step')); shape.translate(V(0,0,zc))
            parts.append((shape, '#b9b2a3', 1))
        shape = adapters[which].copy(); shape.translate(V(0,0,zc)); parts.append((shape, '#6f7d8c', 1))
    parts.append((Part.makeCylinder(DOWEL_R, 240, V(0,0,-185)), '#d8b97e', 1))
    wood = Part.makeBox(110, SHELF_D, SHELF_T, V(-55,DOWEL_R,HARDWARE_TOP+TOP_GAP))
    overview = parts + [(wood, '#d9b98a', .25)]
    DRAW.mkdir(parents=True, exist_ok=True)
    render_views([(overview, (-1,.55,.42), ((-55,55),(-12,211),(-172,45)),
                   'A2: three ties, two clamps 135 mm apart'),
                  (parts, (-1,.6,.45), ((-25,25),(10,80),(-30,30)),
                   'Slim top fork; cover fitted; R1.8 / R1.2 bracket edges')], DRAW / 'shelf-bracket.png')


def render_details(bracket_print, adapters):
    cover = Part.Shape(); cover.read(str(CAD / 'cover.step'))
    cover.translate(V(0, 4, -17.5))
    bracket = to_clamp_local(bracket_print)
    clamp = Part.Shape(); clamp.read(str(CAD / 'clamp-front.step'))
    y = PLATE_FRONT_Y+65
    cut = bracket.common(Part.makeBox(30,.4,15,V(-15,y,15)))
    leader = Part.makeCylinder(.035, R_OUT, V(T/2-R_OUT,y+.41,25-R_OUT), V(1,0,1))
    render_views([([(cut, '#e9a04f', 1), (leader, '#222222', 1)], (0,1,0),
                   ((-6.5,6.5),(y,y+.5),(18,26)),
                   'Section at u65: R1.8, tangent shelf / side joins'),
                  ([(bracket, '#e9a04f', 1), (adapters['top'], '#6f7d8c', 1),
                    (clamp, '#b9b2a3', 1), (cover, '#c9bb9d', 1)], (-1,.6,.45),
                   ((-24,24),(15,78),(-43,26)),
                   'Top cover: 4 mm forward, halfway down (17.5 mm)')], DRAW / 'shelf-bracket-details.png')


SOURCES = ('shelf_bracket.py', 'shelf_bracket_check.py', 'ring_holder.py', 'accessories.py', 'params.py')
OUTPUTS = [f'cad/accessories/{c}.step' for c in ('shelf-bracket', 'shelf-adapter-top', 'shelf-adapter-bottom',
                                                  'shelf-fork-coupon')] + \
          [f'print/accessories/{c}.stl' for c in ('shelf-bracket', 'shelf-adapter-top', 'shelf-adapter-bottom',
                                                   'shelf-fork-coupon')] + ['drawings/accessories/shelf-bracket.png', 'drawings/accessories/shelf-bracket-details.png']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build():
    t0 = time.time()
    loops = outline()
    field = sdf_exact(loops)
    br = bracket_solid(loops)
    ads, profs = {}, {}
    for which in ('top', 'bottom'):
        ads[which], profs[which] = adapter_solid(which, field[0])
    cp = coupon_solid()
    old = PRINT / 'shelf-adapter.stl'                                     # the single adapter is now two files
    for p in (old, CAD / 'shelf-adapter.step'):
        if p.exists(): p.unlink()
    rec_out = dict(bracket=export(to_clamp_local(br), 'shelf-bracket', br))
    for which in ('top', 'bottom'):
        rec_out[f'adapter_{which}'] = export(ads[which], f'shelf-adapter-{which}', ads[which].copy())
    rec_out['coupon'] = export(cp, 'shelf-fork-coupon', cp)
    # A temporary frame record lets the FE consume the freshly saved STL.
    (CAD / 'shelf-bracket.json').write_text(json.dumps(rec_out))
    import shelf_bracket_check as check
    check.CACHE.clear()
    fe = fe2d(check.saved_field(), tmap=check.saved_thickness())
    lat = sideways(check.saved_field(), material=check.material)
    # The build prepares the exact CAD references once; audits still compare every STL and mutation afresh.
    for code in ('shelf-bracket', 'shelf-adapter-top', 'shelf-adapter-bottom'):
        check.surface_reference(code)
    import shutil
    shutil.rmtree(check.TMP)
    render(br, ads)
    render_details(br, ads)
    rec = dict(status='First print. No load rating.',
               sources={s: sha(HERE / s) for s in SOURCES},
               outputs={o: sha(ROOT / o) for o in OUTPUTS},
               interface=dict(spacing=SPACING, bracket=[BR_D, BR_H, T], y_back=Y_BACK, shelf_back=SHELF_BACK,
                              shelf_front=SHELF_BACK + SHELF_D, top_gap=TOP_GAP, pins=PINS, screws=SCREWS,
                              seat_depth={str(k): v for k, v in SEAT_DEPTH.items()}, fork_gap=FORK_GAP,
                              fork_gap_coupon=FORK_GAP_COUPON, nut_grip=NUT_GRIP, nut_grip_coupon=NUT_GRIP_COUPON,
                              coupon_fork_nut_grip=COUPON_FORK_NUT_GRIP,
                              cheek=CHEEK_T, head_depth=HEAD_DEPTH, blind_skin=BLIND_SKIN),
               rounds=dict(top_outer=R_OUT, top_windows=R_WIN, bed_chamfer=BED_C, bed_round=BED_R,
                           seat_scale=SEAT_ROUND, fork_free_u=FORK_FREE, cheek_round=CHEEK_ROUND,
                           cheek_slope_deg=CHEEK_SLOPE, entry_chamfer=ENTRY_CHAMFER),
               hardware=dict(per_bracket={'DIN 912 M3 x 18 A2 (fork)': 4, 'M3 nut (fork)': 4, 'M3 x 12 (lock)': 2,
                                          'M3 nut (lock)': 2, **{v[0]: 1 for v in WOOD_SCREWS.values()},
                                          'round M4 hook clamp (clamp-rear + clamp-front + 2 M4 x 30 + 2 M4 nuts)': 2}),
               bracket=dict(**rec_out['bracket'], mass_g=rec_out['bracket']['volume'] * 1.27e-3, fe=fe, sideways=lat),
               adapter_top=dict(**rec_out['adapter_top'], mass_g=rec_out['adapter_top']['volume'] * 1.27e-3),
               adapter_bottom=dict(**rec_out['adapter_bottom'], mass_g=rec_out['adapter_bottom']['volume'] * 1.27e-3),
               coupon=dict(**rec_out['coupon'], mass_g=rec_out['coupon']['volume'] * 1.27e-3, solids=len(cp.Solids)),
               cheek_stress=cheek_stress(), lkey=lkey_sweep(raster(loops)),
               design=DESIGN, seconds=round(time.time() - t0, 1))
    (CAD / 'shelf-bracket.json').write_text(json.dumps(rec, indent=1, default=float) + '\n')
    return rec


if __name__ == '__main__':
    r = build()
    b = r['bracket']
    print(f"bracket {b['mass_g']:.1f} g, step bbox {[round(x, 3) for x in b['step_bbox']]}")
    for k in ('spread', 'front_edge'):
        e = b['fe'][k]
        print(f"  {k:10s} peak {e['peak']:.2f} MPa at {tuple(round(x) for x in e['at'])} (bore {e['in_bore']}), "
              f"front drop {e['front_drop']:.3f} mm")
    print(f"  sideways 10 N: {b['sideways']['front']:.2f} mm, max {b['sideways']['vm_max']:.2f} MPa")
    print(f"adapters {r['adapter_top']['mass_g']:.1f} / {r['adapter_bottom']['mass_g']:.1f} g, coupon "
          f"{r['coupon']['mass_g']:.1f} g; cheeks {r['cheek_stress']['peak']:.2f} MPa; L-key {r['lkey']}")
    print(f"built in {r['seconds']} s")

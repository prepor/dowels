"""HOOK SHAPES: the maintainer's two new J-hook shapes on today's exact hook interface.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/hook_shapes.py [--render | --render-only]
    then: scripts/hook_shapes_check.py

Chosen by the maintainer from a set of concept shapes:
- C HORN ('hook-horn-<reach>'): one concave sweep that leaves the plate high (z +16) and runs down into the
  bowl, tapering in plan from 21 to 11.6 mm into a slim round lip. Reaches 35 and 45 mm.
- D SOFT J ('hook-soft-<reach>'): today's footprint (9 mm floor on the bed, R10-like root), rounded and
  tapered 22 -> 19 mm, with a round R5 plan tip and a full round lip. Reaches 35, 45 and 55 mm.
The reach is a parameter: one more size is one more entry in REACHES.
Changes from the concepts, all for clean, strictly support-free solids: R2.4 on every arm edge off the bed
(D's concept R3 is larger than the 2.9 mm curvature at the top of its lip and gave a self-overlapping round,
0.1 mm edge tolerances); the nose underside rises at 48 deg, not 45 (OCC's rounds where the nose meets the
round tip deviate up to 0.25 deg from the true surface: 45 deg would put them past the limit); D's plan is
one straight taper from the plate's full 22 mm at its front face (no 3-degree kink to round).
2026-10-29 (Andrey): the '-rect' versions for the rectangular clamp are dropped with the rectangular family
(RETIRED_RECT: the build deletes their files). Today's hook-j and hook-j-deep are not touched (this script
writes none of their files).

INTERFACE. Each part is cad/accessories/hook-j.step exactly as saved, cut at the plate front (y 27.3): the
tongue with its -0.05 mm/side press fit and 0.4 mm bottom chamfer, the 22 x 4 back plate, the lock bore and the
captive M3 nut slot with its retaining ramp.
A new arm is fused on in front of the plate (Horn's reaches 2 mm into it, Soft J's starts on its front face). The plate
is NOT rounded: the concepts' R1.5 on the plate's front edges is dropped, so everything behind the plate front
is hook-j's own solid (hook_shapes_check.py: interface_identical_to_hook_j), and the cover's flush seat, its
0.3 mm seam, the lift-off and the lock from below are hook-j's. The arm stays inside the cover's open seam
(|x| < 11.3, z > -14.3), so the cover still comes off straight forward with the hook in place.

PRINT (Bambu, PETG): print/accessories/<code>.stl as it lies, standing as it hangs (tongue, plate and arm
floor on the bed, z -14), no supports. Every face off the bed rises at 45 deg or steeper; the only flat roofs
are hook-j's own nut-slot roof and lock-bore closure (bridges, unchanged). 0.2 mm layers, 4 wall loops, 40 %
infill; press the M3 nut into the slot from the back, as for hook-j. Seam: 'Back' (on the tongue). Fit and
lock exactly as hook-j: slide it down into the receiver, M3 x 12 from below with the L-key's short arm.

Coordinates: clamp-local as ACCESSORIES.md (rod axis x = y = 0, +y into the room, wall at y -21, receiver
centre z 0), after the fronts' 5 mm setback. All dimensions in mm.

Load figures (hook_report): the accessories_check.arm_root load, 50 N at the tip (the measured reach), and
- root (interlayer): that model unchanged, the full tip moment 50 N x reach at every horizontal cut through
  tongue + plate + arm root, tension at the front fibre; reported at 5 kg (x 49.05/50), as hook-j's 4.31 MPa;
- arm (along the layers): the moment that really acts at each vertical cut, 50 N x (tip - y), on the real
  section there (the whole cut through the arm), tension at the top fibre. The old floor model put the full
  root moment on every cut, which is wrong for a tapered arm (it put the root moment on the thin lip);
- lip (interlayer): half the 5 kg load (24.5 N) pulling the lip top straight out into the room, at every
  horizontal cut through the lip from the bowl up.
Each figure also as a load: root and arm, the load (kg) that gives hook-j the same figure at 5 kg; lip, the
pull (N) that gives hook-j's 5 kg root stress. Sections come from a 0.01 mm tessellation (Sections; checked
against BRep slices). Nominal beam stresses: no stress concentration, anisotropy or creep; unprinted, no load
rating.
"""
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CAD = ROOT / 'cad/accessories'
PRINT = ROOT / 'print/accessories'
DRAW = ROOT / 'drawings/accessories'
BLENDER = '/Applications/Blender.app/Contents/MacOS/Blender'

# ------------------------------------------------------------------ the parts (one more size = one more reach)
REACHES = {'horn': (35.0, 45.0), 'soft': (35.0, 45.0, 55.0)}
LABELS = {'horn': 'Horn', 'soft': 'Soft J'}       # the concepts' C and D


RETIRED_RECT = [f'hook-{shape}-{reach:g}-rect' for shape, reaches in REACHES.items() for reach in reaches]


def codes():
    """[(code, shape, reach, rect)] of every part (round only: rect is always False since 2026-10-29)."""
    out = []
    for rect in (False,):
        for shape, reaches in REACHES.items():
            out += [(f'hook-{shape}-{reach:g}' + ('-rect' if rect else ''), shape, reach, rect) for reach in reaches]
    return out


if '--render-worker' not in sys.argv:          # the Blender stage below needs none of this
    sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
    sys.path.insert(0, str(HERE))
    import FreeCAD as A  # noqa: E402
    import Part  # noqa: E402
    import MeshPart  # noqa: E402
    import accessories as AC  # noqa: E402  (read-only: constants only; its build() is not run)
    import stable_export as SE  # noqa: E402

    V = A.Vector
    PF = AC.P['TileFront'] - AC.FRONT_SETBACK      # 27.3 plate front
    BED = AC.P['TongueBottom']                     # -14: tongue bottom, stop and print bed
    LOCK_Y = AC.P['LockY'] - AC.FRONT_SETBACK      # 19.5 lock axis
    EPS = 1e-6

# ------------------------------------------------------------------ design
# Side profiles in (y, z), relative to tip = PF + reach and d = reach - 35 (the concepts' 35 mm language; a
# longer reach adds length to the bowl, the nose and root keep their shape). Plans in (x, y).
HORN = dict(edge_r=2.4,          # R on every arm edge off the bed
            nose_deg=48.0,       # underside of the nose: rises at this angle from the bed (see PRINT)
            root_top=16.0,       # the sweep leaves the plate front this high
            plan=((-10.5, -2.0), (-10.4, 2.0), (-8.4, 12.0), (-6.6, -13.0), (-5.8, 0.0)))
SOFT = dict(edge_r=2.4, nose_deg=48.0, root_top=7.0, floor_top=-5.0,
            plan_root=-11.0, plan_tip=-9.5, tip_r=5.0)


def _side_prism(items, half=14.0):
    """items: ('l', [p0, p1]) | ('b', [Bezier poles]) in (y, z); extruded over x -half .. half."""
    edges = []
    for kind, pts in items:
        P = [V(-half, y, z) for y, z in pts]
        if kind == 'l':
            edges.append(Part.LineSegment(P[0], P[1]).toShape())
        else:
            b = Part.BezierCurve(); b.setPoles(P); edges.append(b.toShape())
    w = Part.Wire(Part.__sortEdges__(edges))
    assert w.isClosed(), 'open side profile'
    return Part.Face(w).extrude(V(2 * half, 0, 0))


def _smooth_plan(left, tip_y, z0=None, h=60.0):
    """Plan prism: B-spline sides through left = [(x < 0, y)] (mirrored), a semicircular tip ending at tip_y."""
    z0 = BED - 4 if z0 is None else z0
    w = -left[-1][0]; yc = tip_y - w
    pts = [V(x, y, z0) for x, y in left[:-1]] + [V(-w, yc, z0)]
    L = Part.BSplineCurve(); L.interpolate(Points=pts, InitialTangent=V(0, 1, 0), FinalTangent=V(0, 1, 0))
    R = Part.BSplineCurve(); R.interpolate(Points=[V(-p.x, p.y, z0) for p in reversed(pts)],
                                          InitialTangent=V(0, -1, 0), FinalTangent=V(0, -1, 0))
    arc = Part.Arc(V(-w, yc, z0), V(0, tip_y, z0), V(w, yc, z0))
    back = Part.LineSegment(V(-pts[0].x, pts[0].y, z0), V(pts[0].x, pts[0].y, z0))
    return Part.Face(Part.Wire([L.toShape(), arc.toShape(), R.toShape(), back.toShape()])).extrude(V(0, 0, h))


def _plan_prism(left, tip_r, z0=None, h=60.0):
    """Plan prism: straight sides through left = [(x < 0, y)] (mirrored), tip corners rounded tip_r."""
    z0 = BED - 4 if z0 is None else z0
    pts = left + [(-x, y) for x, y in reversed(left)]
    s = Part.Face(Part.makePolygon([V(x, y, z0) for x, y in pts] + [V(*pts[0], z0)])).extrude(V(0, 0, h))
    tip_y = max(y for _, y in pts)
    edges = [e for e in s.Edges if e.BoundBox.ZLength > h - .01 and abs(e.BoundBox.YMax - tip_y) < EPS]
    return s.makeFillet(tip_r, edges)


def _soften(arm, r):
    """R on every arm edge that is neither on the bed (the footprint stays sharp: no droop) nor buried in the
    plate. Fails loudly instead of falling back to a smaller round."""
    edges = [e for e in arm.Edges if e.BoundBox.ZMax >= BED + .02 and e.BoundBox.YMax >= PF + .3]
    out = arm.makeFillet(r, edges)
    assert out.isValid() and len(out.Solids) == 1, f'R{r} edge round failed'
    return out


def arm_horn(reach, design=None):
    """C HORN: one concave sweep from high on the plate down into the bowl, tapering to a slim round lip."""
    d_ = dict(HORN, **(design or {}))
    tip = PF + reach; d = reach - 35.0
    run = 9.0 / math.tan(math.radians(d_['nose_deg']))        # the 9 mm nose underside
    items = [
        ('l', [(PF - 2, BED), (tip + 1.2 - run, BED)]),
        ('l', [(tip + 1.2 - run, BED), (tip + 1.2, BED + 9)]),                    # nose underside, nose_deg
        ('l', [(tip + 1.2, BED + 9), (tip + 1.2, 3.0)]),                           # nose front
        ('b', [(tip + 1.2, 3.0), (tip + 1.2, 9.4), (tip - 6.4, 9.4), (tip - 6.4, 3.5)]),          # lip cap
        ('b', [(tip - 6.4, 3.5), (tip - 7.0, -4.8), (tip - 11 - d * .3, -5.5), (tip - 17 - d, -5.5)]),  # lip -> bowl
        ('b', [(tip - 17 - d, -5.5), (PF + 4 + d * .25, -5.5), (PF, 2.0), (PF, d_['root_top'])]),  # the sweep
        ('l', [(PF, d_['root_top']), (PF - 2, d_['root_top'])]),
        ('l', [(PF - 2, d_['root_top']), (PF - 2, BED)])]
    side = _side_prism(items)
    p = d_['plan']
    plan = _smooth_plan([(p[0][0], PF + p[0][1]), (p[1][0], PF + p[1][1]), (p[2][0], PF + p[2][1] + d * .3),
                         (p[3][0], tip + p[3][1]), (p[4][0], tip + p[4][1])], tip)
    return _soften(side.common(plan).removeSplitter(), d_['edge_r'])


def arm_soft(reach, design=None):
    """D SOFT J: today's footprint and 9 mm floor, rounded and tapered, with a round lip."""
    d_ = dict(SOFT, **(design or {}))
    tip = PF + reach
    run = 5.0 / math.tan(math.radians(d_['nose_deg']))        # the 5 mm nose underside
    ft = d_['floor_top']
    items = [
        ('l', [(PF - 2, BED), (tip - run, BED)]),
        ('l', [(tip - run, BED), (tip, BED + 5)]),                                 # nose underside, nose_deg
        ('l', [(tip, BED + 5), (tip, 2.0)]),                                       # nose front
        ('b', [(tip, 2.0), (tip, 7.6), (tip - 6.6, 7.6), (tip - 6.6, 2.0)]),       # lip cap
        ('b', [(tip - 6.6, 2.0), (tip - 7, ft + 1), (tip - 10, ft), (tip - 13, ft)]),   # lip -> floor
        ('l', [(tip - 13, ft), (PF + 13, ft)]),                                    # floor top
        ('b', [(PF + 13, ft), (PF + 4.5, ft), (PF, ft + 5), (PF, d_['root_top'])]),   # R10-like root
        ('l', [(PF, d_['root_top']), (PF - 2, d_['root_top'])]),
        ('l', [(PF - 2, d_['root_top']), (PF - 2, BED)])]
    side = _side_prism(items)
    # One straight taper from the plate's full 22 mm at its front face (a kink would be a 3-degree edge to round;
    # a plan reaching back into the plate would touch the plate's sides along a line and leave a stray edge).
    plan = _plan_prism([(d_['plan_root'], PF), (d_['plan_tip'], tip + .5)], d_['tip_r'])
    return _soften(side.common(plan).removeSplitter(), d_['edge_r'])


ARMS = {'horn': arm_horn, 'soft': arm_soft}
_BASE, _ARM = {}, {}


def base(rect=False):
    """hook-j.step exactly as saved, cut at the plate front: tongue, plate, lock bore, nut slot."""
    assert not rect, 'the rectangular hooks were dropped on 2026-10-29'
    if rect not in _BASE:
        s = Part.read(str(CAD / 'hook-j.step'))
        s = s.cut(Part.makeBox(100, 100, 100, V(-50, PF, -50))).removeSplitter()
        assert s.isValid() and len(s.Solids) == 1
        _BASE[rect] = Part.Solid(s.Solids[0])
    return _BASE[rect]


def build_part(shape, reach, rect=False, design=None):
    key = (shape, reach, json.dumps(design, sort_keys=True))
    if key not in _ARM:
        _ARM[key] = ARMS[shape](reach, design)
    # Fused from copies without stored triangulation: the cached base and arm share faces with every part built from
    # them, so the load figures' 0.01 mm tessellation of one part would otherwise steer the next part's boolean and
    # mesh (it made one part's STL depend on the build order). Now each part is a function of its inputs only.
    part = base(rect).cleaned().fuse(_ARM[key].cleaned()).removeSplitter()
    assert part.isValid() and len(part.Solids) == 1, (shape, reach, rect, 'not one valid solid')
    return Part.Solid(part.Solids[0])


def arm_of(part):
    """The part in front of the plate front: the new arm (behind it, the part is hook-j's)."""
    return part.common(Part.makeBox(100, 100, 100, V(-50, PF, -50)))


# ------------------------------------------------------------------ load figures
F_TEST = 50.0                  # N: 5 kg rounded up, the accessories_check.arm_root tip load
KG5 = 5 * 9.81                 # N: reported at 5 kg
LIP_PULL = KG5 / 2             # N: half the 5 kg load pulling the lip top out into the room
ROOT_Z = (-13.49, 18.0)         # horizontal cuts, as accessories_check.arm_root (-11.1 .. 18): every 1 mm, then 0.1
ROOT_AREA_MIN = 174.8          # mm²: accessories_check.arm_root's floor for every root section (full tongue + plate)


class Sections:
    """Plane sections of a solid from its fine tessellation (chord 0.01 mm): each triangle that crosses the plane
    gives one boundary segment, oriented by the triangle's outward normal, so Green's theorem sums the section's
    area and moments without joining the loops. Mesh edges key the segment ends, so the loops' connectivity
    (which piece of a cut is which) is exact. About 1 ms a cut (a BRep slice of the rounded arm takes 70 ms);
    hook_shapes_check.py compares it with BRep slices on hook-j."""
    UV = {0: (1, 2), 1: (2, 0), 2: (0, 1)}       # in-plane (u, v), right-handed about the cut normal

    def __init__(self, shape, defl=.01):
        m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=defl, AngularDeflection=.05, Relative=False)
        pts, tris = m.Topology
        self.P = np.array([[p.x, p.y, p.z] for p in pts])
        self.T = np.array(tris, dtype=np.int64)
        a, b, c = (self.P[self.T[:, k]] for k in range(3))
        self.N = np.cross(b - a, c - a)
        vol = np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6
        assert abs(vol - shape.Volume) < 1e-3 * shape.Volume, ('tessellation volume', vol, shape.Volume)

    def cut(self, axis, c):
        """Oriented segments (u1, v1, u2, v2) and their end keys at coordinate[axis] = c."""
        P, T = self.P, self.T
        d = P[:, axis] - c
        d = np.where(d == 0, 1e-12, d)
        s = d[T] > 0
        cnt = s.sum(1)
        x = np.nonzero((cnt == 1) | (cnt == 2))[0]
        if not len(x):
            return np.zeros((0, 4)), np.zeros((0, 2, 2), dtype=np.int64)
        sx, Tx = s[x], T[x]
        odd = np.where(cnt[x] == 1, np.argmax(sx, 1), np.argmin(sx, 1))
        r = np.arange(len(x))
        i0, i1, i2 = Tx[r, odd], Tx[r, (odd + 1) % 3], Tx[r, (odd + 2) % 3]

        def at(i, j):
            t = (d[i] / (d[i] - d[j]))[:, None]
            return P[i] + t * (P[j] - P[i])
        pa, pb = at(i0, i1), at(i0, i2)
        e = np.zeros(3); e[axis] = 1.0
        flip = np.einsum('ij,ij->i', pb - pa, np.cross(e, self.N[x])) < 0
        p1, p2 = np.where(flip[:, None], pb, pa), np.where(flip[:, None], pa, pb)
        ka, kb = np.sort(np.stack([i0, i1], 1), 1), np.sort(np.stack([i0, i2], 1), 1)
        k1, k2 = np.where(flip[:, None], kb, ka), np.where(flip[:, None], ka, kb)
        u, v = self.UV[axis]
        return np.stack([p1[:, u], p1[:, v], p2[:, u], p2[:, v]], 1), np.stack([k1, k2], 1)

    @staticmethod
    def pieces(keys):
        """Segment indices of each closed piece (connected through shared mesh-edge keys)."""
        parent = {}

        def find(a):
            while parent.setdefault(a, a) != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        for (a0, a1), (b0, b1) in keys:
            ra, rb = find((int(a0), int(a1))), find((int(b0), int(b1)))
            if ra != rb:
                parent[ra] = rb
        groups = {}
        for i, ((a0, a1), _) in enumerate(keys):
            groups.setdefault(find((int(a0), int(a1))), []).append(i)
        return [np.array(g) for g in groups.values()]

    @staticmethod
    def props(seg):
        """Area, centroid (cu, cv), second moments about the centroid (Iuu = int (u-cu)^2, Ivv) and bounds."""
        u1, v1, u2, v2 = seg.T
        cr = u1 * v2 - u2 * v1
        a = cr.sum() / 2
        cu = ((u1 + u2) * cr).sum() / (6 * a)
        cv = ((v1 + v2) * cr).sum() / (6 * a)
        iuu = ((u1 * u1 + u1 * u2 + u2 * u2) * cr).sum() / 12 - a * cu * cu
        ivv = ((v1 * v1 + v1 * v2 + v2 * v2) * cr).sum() / 12 - a * cv * cv
        return dict(area=a, cu=cu, cv=cv, iuu=iuu, ivv=ivv, umin=min(u1.min(), u2.min()), umax=max(u1.max(), u2.max()),
                    vmin=min(v1.min(), v2.min()), vmax=max(v1.max(), v2.max()))

    def section(self, axis, c, pick=None):
        """Section properties at coordinate[axis] = c: all pieces together, or the piece pick(props) chooses."""
        seg, keys = self.cut(axis, c)
        if not len(seg):
            return None
        if pick is None:
            return self.props(seg)
        return pick([self.props(seg[g]) for g in self.pieces(keys)])

    def profile(self, x=0.0):
        """The side outline at x: segments (y1, z1, y2, z2)."""
        return self.cut(0, x)[0]


def front_y(shape):
    """The part's exact front (largest y): distance to a plane beyond it. (optimalBoundingBox() reuses whatever
    tessellation the shape last had and reads up to 0.08 mm long on these rounded tips.)"""
    return 300.0 - shape.distToShape(Part.makePlane(800, 800, V(-400, 300, -400), V(0, 1, 0)))[0]


def top_z(prof, y):
    """Highest outline point above y (prof: Sections.profile())."""
    y1, z1, y2, z2 = prof.T
    m = (np.minimum(y1, y2) <= y) & (np.maximum(y1, y2) > y)
    t = (y - y1[m]) / (y2[m] - y1[m])
    return float((z1[m] + t * (z2[m] - z1[m])).max())


def line_hits(prof, z):
    """Sorted y where the outline crosses height z: solid between hits 0-1, 2-3, ..."""
    y1, z1, y2, z2 = prof.T
    m = (np.minimum(z1, z2) <= z) & (np.maximum(z1, z2) > z)
    t = (z - z1[m]) / (z2[m] - z1[m])
    return np.sort(y1[m] + t * (y2[m] - y1[m]))


def _scan(f, lo, hi, step, fine=.1):
    """Coarse-to-fine maximum of f over [lo, hi]: every `step`, then every `fine` round the best."""
    xs = list(np.arange(lo, hi, step)) + [hi]
    rows = [r for r in (f(float(x)) for x in xs) if r is not None]
    best = max(rows, key=lambda r: r['stress'])
    for x in np.arange(max(lo, best['at'] - step), min(hi, best['at'] + step), fine):
        r = f(float(x))
        if r is not None:
            rows.append(r)
    return max(rows, key=lambda r: r['stress']), rows


def root_stress(shape, sec=None):
    """accessories_check.arm_root's model: 50 N at the measured reach, the full moment at every horizontal cut
    (the piece that holds the tongue: a disconnected lip is excluded), interlayer tension at the front fibre.
    At 5 kg."""
    sec = sec or Sections(shape)
    reach = front_y(shape) - PF
    M = F_TEST * reach

    def at(z):
        p = sec.section(2, z, pick=lambda ps: min(ps, key=lambda p: p['vmin']))
        return dict(at=z, area=p['area'], stress=M * (p['vmax'] - p['cv']) / p['ivv'] * KG5 / F_TEST)
    gov, rows = _scan(at, ROOT_Z[0], ROOT_Z[1], 1.0)
    return dict(reach=reach, moment_Nmm=M, stress_5kg=gov['stress'], at_z=round(gov['at'], 2), area=gov['area'],
                min_area=min(r['area'] for r in rows))


def arm_stress(shape, sec=None):
    """Along the layers, the moment that acts: 50 N at the tip, F x (tip - y) at each vertical cut through the
    arm, on the real section there (every piece of the cut); top-fibre tension. At 5 kg."""
    sec = sec or Sections(shape)
    tip = front_y(shape)

    def at(y):
        p = sec.section(1, y)
        return dict(at=y, area=p['area'], width=p['vmax'] - p['vmin'],
                    stress=KG5 * (tip - y) * (p['umax'] - p['cu']) / p['iuu'])
    gov, _ = _scan(at, PF + .01, tip - 1.0, 1.0)
    return dict(stress_5kg=gov['stress'], at_y=round(gov['at'], 2), from_plate=round(gov['at'] - PF, 2),
                area=gov['area'], width=gov['width'])


def lip_report(shape, sec=None):
    """Along x = 0: the bowl (lowest top point between root and lip), the lip top, its rise above the bowl and
    the throat (clear depth 2 mm under the lip top); and the lip's interlayer stress under LIP_PULL out into the
    room at the lip top, at every horizontal cut through the lip from the bowl up (the front piece of the cut)."""
    sec = sec or Sections(shape)
    tip = front_y(shape)
    prof = sec.profile()
    tops = [(float(y), top_z(prof, y)) for y in np.arange(PF + 2, tip - .1, .1)]
    lip_y, lip_top = max(((y, t) for y, t in tops if y > tip - 12), key=lambda r: r[1])
    bowl_z = min(t for y, t in tops if y < lip_y)
    bowl_y = max(y for y, t in tops if y < lip_y and t < bowl_z + .3)      # where a strap settles: the bowl's front end
    zt = lip_top - 2.0
    hits = line_hits(prof, zt)
    solid = list(zip(hits[::2], hits[1::2]))
    lip_in = min(y0 for y0, y1 in solid if y0 > bowl_y - 1)
    behind = [y1 for y0, y1 in solid if y1 < lip_in]
    throat = lip_in - max(behind + [PF])

    def at(z):
        p = sec.section(2, z, pick=lambda ps: max(ps, key=lambda p: p['vmax']))
        if p is None or p['vmin'] < bowl_y - 1:
            return None
        c = max(p['vmax'] - p['cv'], p['cv'] - p['vmin'])
        return dict(at=z, area=p['area'], depth=p['vmax'] - p['vmin'], width=p['umax'] - p['umin'],
                    stress=LIP_PULL * (lip_top - z) * c / p['ivv'])
    gov, _ = _scan(at, bowl_z + .01, lip_top - 1.0, .5)
    return dict(lip_top_z=lip_top, lip_y=lip_y, bowl_z=bowl_z, bowl_y=bowl_y, bowl_from_plate=bowl_y - PF,
                lip_rise=lip_top - bowl_z, throat_at_z=zt, throat=throat, lip_pull_N=LIP_PULL,
                lip_stress=gov['stress'], lip_at_z=round(gov['at'], 2), lip_section_depth=gov['depth'],
                lip_section_width=gov['width'])


_REF = {}


def figures(shape):
    sec = Sections(shape)
    return dict(root=root_stress(shape, sec), arm=arm_stress(shape, sec), lip=lip_report(shape, sec))


def reference():
    """Today's hook-j and hook-j-deep through the same models (from their saved STEP files)."""
    if not _REF:
        for code in ('hook-j', 'hook-j-deep'):
            s = Part.read(str(CAD / f'{code}.step'))
            _REF[code] = dict(figures(s), volume=s.Volume)
    return _REF


def hook_report(shape, fig=None):
    """The part's figures, each also as the load (kg, or N for the lip pull) that gives the matching hook-j
    figure at 5 kg: root -> hook-j's root, arm -> hook-j's arm, lip -> hook-j's ROOT stress (4.31 MPa)."""
    ref = reference()['hook-j']
    fig = fig or figures(shape)
    root, arm, lip = fig['root'], fig['arm'], fig['lip']
    sr, sa = ref['root']['stress_5kg'], ref['arm']['stress_5kg']
    return dict(
        reach=root['reach'], volume_mm3=shape.Volume, mass_g_petg=shape.Volume * 1.27e-3,
        root=dict(root, hook_j_stress_5kg=sr, vs_hook_j=root['stress_5kg'] / sr,
                  equal_stress_load_kg=5 * sr / root['stress_5kg']),
        arm=dict(arm, hook_j_stress_5kg=sa, vs_hook_j=arm['stress_5kg'] / sa, equal_stress_load_kg=5 * sa / arm['stress_5kg']),
        lip=dict(lip, hook_j_lip_stress=ref['lip']['lip_stress'], hook_j_lip_rise=ref['lip']['lip_rise'],
                 hook_j_throat=ref['lip']['throat'], equal_stress_pull_N=LIP_PULL * sr / lip['lip_stress']),
        equal_stress_load_kg=5 * sr / root['stress_5kg'])


# ------------------------------------------------------------------ outputs
def pose_offset(shape):
    """Standing as it hangs, no rotation: centred on x (the part is symmetric) and on its y extent, the bed
    (z -14, the tongue and arm bottoms) at z 0."""
    y0 = shape.BoundBox.YMin      # the tongue's flat back face
    return (0.0, -(y0 + front_y(shape)) / 2, -BED)


def print_pose(shape):
    pose = shape.copy()
    pose.translate(V(*pose_offset(shape)))
    return pose


def mesh_of(shape):
    """The print mesh. Angular deflection 0.05 rad: at 0.1 one thin facet on the Horn's nose-to-tip round tilts
    to 44.97 deg (the surface there is at 47.9), and the support check reads the STL strictly."""
    return MeshPart.meshFromShape(Shape=shape.cleaned(), LinearDeflection=.02, AngularDeflection=.05, Relative=False)


def export(shape, code):
    SE.write_step(CAD / f'{code}.step', shape.exportStep)          # same geometry: the file stays
    mesh_of(print_pose(shape)).write(str(PRINT / f'{code}.stl'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build():
    t0 = time.time()
    out = dict(source_sha256=sha(__file__), accessories_sha256=sha(HERE / 'accessories.py'),
               # today's hooks, which this script never writes: their STLs as it found them (hook_shapes_check.py
               # compares them with these outside a git checkout, and with the checked-out HEAD inside one)
               today_hooks_sha256={c: sha(PRINT / f'{c}.stl') for c in ('hook-j', 'hook-j-deep')},
               coordinates='Clamp-local: rod axis x=y=0, wall y=-21, receiver centre z=0, +y room (after the 5 mm setback)',
               interface='hook-j.step as saved, cut at the plate front y 27.3; plate not rounded',
               retired=dict(parts=RETIRED_RECT, why='2026-10-29 (Andrey): no rectangular accessories'),
               print='Standing as it hangs (no rotation): tongue, plate and arm floor on the bed (z -14). PETG, no supports.',
               load_models=dict(root='accessories_check.arm_root: 50 N at the measured reach, full moment at every '
                                     'horizontal cut, interlayer tension at the front fibre; reported at 5 kg',
                                arm='50 N at the tip, moment F x (tip - y) at every vertical cut on the real section; '
                                    'along-layer tension at the top fibre; reported at 5 kg',
                                lip=f'{LIP_PULL:.1f} N (half of 5 kg) out into the room at the lip top; interlayer '
                                    'tension at every horizontal cut through the lip from the bowl up',
                                equal_stress_load='the load on this part that gives hook-j its 5 kg root stress'),
               status='Unprinted; no load rating.', designs=dict(horn=HORN, soft=SOFT), reaches=REACHES,
               reference={k: dict(root_5kg=v['root']['stress_5kg'], arm_5kg=v['arm']['stress_5kg'],
                                  lip=v['lip']['lip_stress'], lip_rise=v['lip']['lip_rise'], throat=v['lip']['throat'],
                                  volume=v['volume'])
                          for k, v in reference().items()},
               parts={})
    for code in RETIRED_RECT:
        (CAD / f'{code}.step').unlink(missing_ok=True); (PRINT / f'{code}.stl').unlink(missing_ok=True)
    for code, shape, reach, rect in codes():
        s = build_part(shape, reach, rect)
        export(s, code)
        bb = s.optimalBoundingBox(False, False)    # the exact surfaces (BoundBox of a B-spline face is loose)
        out['parts'][code] = dict(shape=LABELS[shape], reach_nominal=reach, rect=rect,
                                  step=f'cad/accessories/{code}.step', stl=f'print/accessories/{code}.stl',
                                  print_translation=pose_offset(s),
                                  size=[bb.XLength, front_y(s) - bb.YMin, bb.ZLength],
                                  front_y=front_y(s), front_from_wall=front_y(s) + 21.0, **hook_report(s))
        print(f'{code}: {time.time() - t0:.1f} s', flush=True)
    (CAD / 'hook-shapes.json').write_text(json.dumps(out, indent=1, default=float) + '\n')
    return out


# ------------------------------------------------------------------ comparison render (headless Blender)
def render():
    """drawings/accessories/hook-shapes.png: today's hook-j and every new hook side by side, each on its clamp
    on the wooden rod, graphite, same camera: the clamp from 3/4, and the side profile.
    Blender is only a stage for the saved STEP geometry (and accessories.py's geometry.json for the rest)."""
    geo = json.loads((DRAW / 'geometry.json').read_text())
    meshes = {}
    for code, *_ in codes():
        m = MeshPart.meshFromShape(Shape=Part.read(str(CAD / f'{code}.step')), LinearDeflection=.05,
                                   AngularDeflection=.12, Relative=False)
        pts, tris = m.Topology
        meshes[code] = dict(vertices=[list(p) for p in pts], triangles=tris)
    keep = ['hook-j', 'clamp-rear', 'clamp-front', 'cover', 'lock-bolt', 'lock-nut', 'clamp-bolt-0', 'clamp-bolt-1',
            'clamp-nut-0', 'clamp-nut-1']
    meshes.update({k: geo[k] for k in keep})
    rows = {'round': ['hook-j'] + [c for c, *_ in codes()]}
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / 'meshes.json').write_text(json.dumps(dict(meshes=meshes, rows=rows)))
        r = subprocess.run([BLENDER, '-b', '--python', str(Path(__file__).resolve()), '--', '--render-worker', tmp],
                           capture_output=True, text=True)
        if r.returncode:
            print(r.stdout[-3000:], r.stderr[-3000:]); raise SystemExit(r.returncode)
        sheet(Path(tmp), rows)


def render_worker(tmp):
    import bpy
    from mathutils import Vector
    tmp = Path(tmp)
    data = json.loads((tmp / 'meshes.json').read_text())
    meshes, rows = data['meshes'], data['rows']
    tex = ROOT / 'drawings/textures'
    mats = {}

    def material(name, color, roughness=.48, metal=0):
        m = bpy.data.materials.new(name); m.use_nodes = True
        bs = m.node_tree.nodes.get('Principled BSDF')
        bs.inputs['Base Color'].default_value = (*color, 1)
        bs.inputs['Roughness'].default_value = roughness
        bs.inputs['Metallic'].default_value = metal
        mats[name] = m
        return m
    material('graphite', (.055, .061, .059), .43)
    wall = material('wall', (.80, .78, .72), .78)
    nodes, links = wall.node_tree.nodes, wall.node_tree.links       # camera-only backdrop fill, as accessories_render
    path = nodes.new('ShaderNodeLightPath')
    gain = nodes.new('ShaderNodeMath'); gain.operation = 'MULTIPLY'; gain.inputs[1].default_value = 3.8
    links.new(path.outputs['Is Camera Ray'], gain.inputs[0])
    fill = nodes.new('ShaderNodeEmission'); fill.inputs['Color'].default_value = (.80, .78, .72, 1)
    links.new(gain.outputs[0], fill.inputs['Strength'])
    add = nodes.new('ShaderNodeAddShader')
    links.new(nodes.get('Principled BSDF').outputs[0], add.inputs[0]); links.new(fill.outputs[0], add.inputs[1])
    links.new(add.outputs[0], nodes.get('Material Output').inputs['Surface'])
    material('steel', (.42, .46, .49), .27, .88)
    pine = material('pine', (.71, .62, .52), .55)
    nodes, links = pine.node_tree.nodes, pine.node_tree.links
    colour = nodes.new('ShaderNodeTexImage')
    colour.image = bpy.data.images.load(str(tex / 'Wood096_2K-JPG_Color.jpg'))
    links.new(colour.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])
    normal = nodes.new('ShaderNodeTexImage')
    normal.image = bpy.data.images.load(str(tex / 'Wood096_2K-JPG_NormalGL.jpg'))
    normal.image.colorspace_settings.name = 'Non-Color'
    nmap = nodes.new('ShaderNodeNormalMap'); nmap.inputs['Strength'].default_value = .22
    links.new(normal.outputs['Color'], nmap.inputs['Color'])
    links.new(nmap.outputs['Normal'], nodes.get('Principled BSDF').inputs['Normal'])

    def add_mesh(name, verts, tris, mat, offset=(0, 0, 0), uv=None):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple((p[i] + offset[i]) / 1000 for i in range(3)) for p in verts], [], tris); mesh.update()
        if uv:
            layer = mesh.uv_layers.new(name='uv')
            for poly in mesh.polygons:
                for li in poly.loop_indices:
                    layer.data[li].uv = uv(verts[mesh.loops[li].vertex_index])
        ob = bpy.data.objects.new(name, mesh); bpy.context.collection.objects.link(ob)
        ob.data.materials.append(mats[mat])
        for poly in mesh.polygons:
            poly.use_smooth = True
        mod = ob.modifiers.new('es', 'EDGE_SPLIT'); mod.split_angle = .55
        return ob

    def dowel(x0, x1, r=11.0, n=96):
        verts, tris = [], []
        for k in range(n):
            a = 2 * math.pi * k / n
            verts += [(x0, r * math.sin(a), r * math.cos(a)), (x1, r * math.sin(a), r * math.cos(a))]
        for k in range(n):
            a0, a1, b0, b1 = 2 * k, 2 * k + 1, 2 * ((k + 1) % n), 2 * ((k + 1) % n) + 1
            tris += [(a0, b0, b1), (a0, b1, a1)]
        verts += [(x0, 0.0, 0.0), (x1, 0.0, 0.0)]                  # end caps (the side view looks at one)
        c0, c1 = 2 * n, 2 * n + 1
        for k in range(n):
            tris += [(c0, 2 * ((k + 1) % n), 2 * k), (c1, 2 * k + 1, 2 * ((k + 1) % n) + 1)]

        def uv(p):
            if abs(p[1]) < 1e-9 and abs(p[2]) < 1e-9 or abs(abs(p[0] - (x0 + x1) / 2) - (x1 - x0) / 2) < 1e-9 and \
                    math.hypot(p[1], p[2]) < r - 1e-6:
                return (.5 + p[1] / 450, .5 + p[2] / 450)
            t = math.atan2(p[1], p[2]) / (2 * math.pi) + .5
            return (.21 + t * 22 * math.pi / 450, .1 + (p[0] - x0) / 450)
        add_mesh('dowel', verts, tris, 'pine', uv=uv)

    def light(name, xyz, power, size, target):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = power; ld.shape = 'DISK'; ld.size = size
        ob = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(ob)
        ob.location = Vector(xyz); ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    def camera(eye, target, span, w, h, ortho=False):
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.samples = 48; sc.cycles.use_denoising = True
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            prefs.compute_device_type = 'METAL'; prefs.get_devices()
            for dv in prefs.devices:
                dv.use = True
            sc.cycles.device = 'GPU'
        except Exception:
            pass
        sc.render.resolution_x, sc.render.resolution_y = w, h; sc.render.resolution_percentage = 100
        sc.world.use_nodes = True
        sc.world.node_tree.nodes.get('Background').inputs['Color'].default_value = (.80, .78, .72, 1)
        sc.world.node_tree.nodes.get('Background').inputs['Strength'].default_value = .8
        sc.view_settings.view_transform = 'AgX'; sc.view_settings.exposure = -2
        t = Vector(target) / 1000
        cam = bpy.data.cameras.new('Camera'); ob = bpy.data.objects.new('Camera', cam)
        bpy.context.collection.objects.link(ob); sc.camera = ob
        dvec = (Vector(eye) / 1000 - t).normalized()
        if ortho:
            cam.type = 'ORTHO'; cam.ortho_scale = span / 1000; ob.location = t + dvec * .6
        else:
            cam.lens = 55; cam.sensor_width = 36; ob.location = t + dvec * (span / 1000 * 55 / 36)
        cam.clip_start = .001; cam.clip_end = 5
        ob.rotation_euler = (t - ob.location).to_track_quat('-Z', 'Y').to_euler()
        light('Raking window', (t.x - .6, .6, .9), 42, .45, t)
        light('Soft fill', (t.x + .65, .8, .35), 20, .7, t)
        light('Top softbox', (t.x + .02, .3, 1.2), 25, .6, t)

    def clear():
        bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
        for m in list(bpy.data.meshes):
            bpy.data.meshes.remove(m)
        for l in list(bpy.data.lights):
            bpy.data.lights.remove(l)
        for c in list(bpy.data.cameras):
            bpy.data.cameras.remove(c)

    def clamp(head, x, rect):
        for code in ('clamp-rear', 'clamp-front', 'cover'):
            add_mesh(code, meshes[code]['vertices'], meshes[code]['triangles'], 'graphite', (x, 0, 0))
        for code in ('lock-bolt', 'lock-nut', 'clamp-bolt-0', 'clamp-bolt-1', 'clamp-nut-0', 'clamp-nut-1'):
            add_mesh(code, meshes[code]['vertices'], meshes[code]['triangles'], 'steel', (x, 0, 0))
        add_mesh(head, meshes[head]['vertices'], meshes[head]['triangles'], 'graphite', (x, 0, 0))

    def wall_plane(cx):
        bpy.ops.mesh.primitive_plane_add(size=1.2, location=(cx / 1000, -.021, 0), rotation=(1.5707963, 0, 0))
        bpy.context.object.data.materials.append(mats['wall'])

    for row, heads in rows.items():              # one tile per hook, same camera: 3/4 from the room, right, above
        for head in heads:
            clear()
            dowel(-45, 45)
            wall_plane(0)
            clamp(head, 0, row == 'rect')
            camera((128, 220, 100), (0, 34, -4), 126, 640, 600)
            bpy.context.scene.render.filepath = str(tmp / f'q-{head}.png')
            bpy.ops.render.render(write_still=True)
    for head in rows['round']:                     # side profiles, orthographic, same scale
        clear()
        dowel(-45, 45)
        wall_plane(0)
        bpy.ops.mesh.primitive_plane_add(size=1.2, location=(-.06, 0, 0), rotation=(0, 1.5707963, 0))
        bpy.context.object.data.materials.append(mats['wall'])
        clamp(head, 0, False)
        camera((420, 30, 0), (0, 36, -1), 124, 640, 420, ortho=True)
        bpy.context.scene.render.filepath = str(tmp / f'side-{head}.png')
        bpy.ops.render.render(write_still=True)


def sheet(tmp, rows):
    """Columns: today's hook-j, then every new hook; rows: on the clamp from 3/4, side."""
    from PIL import Image, ImageDraw, ImageFont
    rep = json.loads((CAD / 'hook-shapes.json').read_text())
    ref = rep['reference']['hook-j']
    F = '/System/Library/Fonts/Supplemental/Arial.ttf'
    ink, grey, bg = (44, 48, 45), (93, 94, 87), (237, 234, 225)

    def font(n):
        return ImageFont.truetype(F, n)
    TW = 400
    n = len(rows['round'])
    tiles = {row: [Image.open(tmp / f'q-{h}.png').convert('RGB') for h in heads] for row, heads in rows.items()}
    tiles['side'] = [Image.open(tmp / f'side-{h}.png').convert('RGB') for h in rows['round']]
    tiles = {k: [t.resize((TW, int(t.height * TW / t.width)), Image.LANCZOS) for t in v] for k, v in tiles.items()}
    head, lab = 142, 90
    H = head + sum(lab + v[0].height for v in tiles.values())
    out = Image.new('RGB', (TW * n, H), bg)
    d = ImageDraw.Draw(out)
    d.text((20, 16), "New J hooks: Horn and Soft J, next to today's hook-j. Unprinted: no load rating.",
           font=font(38), fill=ink)
    d.text((20, 64), 'Graphite PETG on the Ø22 wooden rod, same tongue, plate, M3 lock and cover as hook-j. Per hook: root '
                     'stress at 5 kg (hook-j 4.31 MPa) / the load that', font=font(19), fill=grey)
    d.text((20, 88), "gives hook-j's 5 kg root stress; reach; mass; and the outward pull on the lip top that gives "
                     "hook-j's 5 kg root stress (hook-j's lip: 81 N;", font=font(19), fill=grey)
    d.text((20, 112), "the Horn's slim lip about 30 N). Equal-stress comparisons, not ratings. Rows: on the clamp, "
                      "side.", font=font(19), fill=grey)
    ref_lip = LIP_PULL * ref['root_5kg'] / ref['lip']

    def labels(y, heads):
        for k, h in enumerate(heads):
            r = rep['parts'].get(h)
            if r is None:
                l2 = f"{ref['root_5kg']:.2f} MPa / 5.0 kg   35 mm   {ref['volume'] * 1.27e-3:.0f} g"
                l3 = f'lip: {ref_lip:.0f} N'
                name = h + '  (today)'
            else:
                l2 = (f"{r['root']['stress_5kg']:.2f} MPa / {r['equal_stress_load_kg']:.1f} kg   {r['reach']:.0f} mm   "
                      f"{r['mass_g_petg']:.0f} g")
                l3 = f"lip: {r['lip']['equal_stress_pull_N']:.0f} N (hook-j {ref_lip:.0f} N)"
                name = h
            d.text((k * TW + 12, y + 10), name, font=font(21), fill=ink)
            d.text((k * TW + 12, y + 38), l2, font=font(17), fill=grey)
            d.text((k * TW + 12, y + 62), l3, font=font(17), fill=grey)
    y = head
    for row, heads in (('round', rows['round']), ('side', rows['round'])):
        labels(y, heads); y += lab
        for k, t in enumerate(tiles[row]):
            out.paste(t, (k * TW, y))
        y += tiles[row][0].height
    out.save(DRAW / 'hook-shapes.png')


if __name__ == '__main__':
    if '--render-worker' in sys.argv:
        render_worker(sys.argv[sys.argv.index('--render-worker') + 1])
    else:
        t0 = time.time()
        if '--render-only' not in sys.argv:
            rep = build()
            for code, p in rep['parts'].items():
                print(f"{code:20s} reach {p['reach']:.2f}  root {p['root']['stress_5kg']:.2f} MPa ({p['root']['equal_stress_load_kg']:.2f} kg)"
                      f"  arm {p['arm']['stress_5kg']:.2f} MPa at +{p['arm']['from_plate']:.1f}"
                      f"  lip {p['lip']['lip_stress']:.2f} MPa (rise {p['lip']['lip_rise']:.1f}, throat {p['lip']['throat']:.1f})"
                      f"  {p['mass_g_petg']:.0f} g")
            print('reference', json.dumps(rep['reference'], default=lambda v: round(v, 3)))
        if '--render' in sys.argv or '--render-only' in sys.argv:
            render()
        print(f'hook_shapes.py ({time.time() - t0:.1f} s)')

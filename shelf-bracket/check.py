"""Geometry, surface, fit, clearance, and FE checks for shelf-bracket/build.py.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B shelf-bracket/check.py

Reads hook-clamp and hook-j STEPs from generator/out/ (or $DOWEL_OUT).
Writes shelf-bracket/cad/shelf-bracket-checks.json (without timings) and full report to out/records/.
Exits 1 on any failure, any gate over 20 s, or total run over 2 minutes.
"""
import os
for _k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_k, '1')

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree
from scipy.interpolate import splev
import shapely
import shapely.affinity
import shapely.ops
from shapely.geometry import Point, Polygon, LineString

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import MeshPart  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build as SB  # noqa: E402

V = A.Vector
CAD, PRINT, ROOT = SB.CAD, SB.PRINT, SB.ROOT
GEN_OUT = Path(os.environ.get('DOWEL_OUT', ROOT / 'generator' / 'out')).resolve()
GEN_STEPS = {'clamp-front': 'hook-clamp', 'clamp-rear': 'hook-clamp', 'cover': 'hook-clamp', 'hook-j': 'accessories'}
RESULTS, T_ALL = {}, time.time()
CACHE = {}
TMP = Path(tempfile.mkdtemp(prefix='shelf-check-'))
X_IN, X_OUT = SB.FORK_GAP / 2, SB.FORK_GAP / 2 + SB.CHEEK_T            # printed cheek faces (clamp-local x)
Y_PIN = SB.PLATE_FRONT_Y + SB.PIN_U


def gate(name):
    def deco(fn):
        def run():
            t = time.time()
            try:
                ok, info = fn()
            except Exception as e:                                    # a crash is a failure, with its message
                ok, info = False, dict(error=repr(e))
            dt = time.time() - t
            if dt > 20:
                ok = False
                info['time_limit_exceeded'] = True
            RESULTS[name] = dict(ok=bool(ok), seconds=round(dt, 2), **info)
            print(f"{'PASS' if ok else 'FAIL'}  {name:18s} {dt:6.2f} s  {json.dumps(info, default=float)[:300]}", flush=True)
        return run
    return deco


def cached(key, fn):
    if key not in CACHE:
        CACHE[key] = fn()
    return CACHE[key]


def loops(**kw):
    """Read the actual mid-wall periodic cubic control nets from the saved STEP.

    The middle surfaces are linear across the thickness, and their y/z poles
    are exactly the exported outline. No design-field reconstruction.
    """
    assert not kw, 'Geometry checks must not regenerate a design variant'
    return cached('saved_loops', lambda: step_loops(step('shelf-bracket')))


def step_loops(shape):
    """the outline loops (bracket u, v) of a saved bracket STEP: its wall surfaces' control nets"""
    groups, seen = {}, set()
    for face in shape.Faces:
        surface = face.Surface
        if not isinstance(surface, Part.BSplineSurface) or surface.UDegree != 3 or surface.VDegree != 1:
            continue
        if face.BoundBox.XLength < 5: continue
        knots = np.array(surface.getUKnots())
        n = int(round(1 / np.median(np.diff(knots))))
        ua, ub, va, vb = surface.bounds()
        poles = surface.getPoles()
        key = (n, round(ua, 10), round(ub, 10), tuple(round(x, 6) for x in poles[0][0]))
        if key in seen: continue
        seen.add(key)
        parameters = np.linspace(ua, ub, max(8, int(round((ub-ua)*n*4))), endpoint=False)
        points = np.array([[surface.value(u, va).y-SB.PLATE_FRONT_Y,
                            surface.value(u, va).z+SB.V_TOP] for u in parameters])
        groups.setdefault(n, []).append((parameters, points))
    result = []
    for n, patches in groups.items():
        u = np.concatenate([q[0] for q in patches]); points = np.vstack([q[1] for q in patches])
        curve = SB.fit_periodic(points, n=n, fair=0., params=u)
        error = np.max(np.linalg.norm(np.array(splev(u, curve)).T-points, axis=1))
        assert error < 1e-7, f'Saved STEP patches do not form a C2 periodic outline: {error}'
        result.append(curve)
    assert len(result) == 3, f'Expected three exported outline loops, found {len(result)}'
    return result


def step(code):
    def rd():
        if code in GEN_STEPS:
            p = GEN_OUT / GEN_STEPS[code] / f'{code}.step'
            if not p.exists():
                raise FileNotFoundError(f'Missing {p}; build generator first (sh generator/scripts/check.sh && sh generator/scripts/check-accessories.sh)')
        else:
            p = CAD / f'{code}.step'
        s = Part.Shape(); s.read(str(p)); return s
    return cached(('step', code), rd)


def write_stl(shape, name):
    p = TMP / f'{name}.stl'
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=.02, AngularDeflection=.1, Relative=False).write(str(p))
    return p


def raw_stl(path):
    points, faces = Mesh.Mesh(str(path)).Topology
    return np.array([[p.x, p.y, p.z] for p in points]), np.asarray(faces)


def mesh_of(shape, lin=0.02):
    """a fine closed mesh of a solid (0.02 mm chord) as (points, facets) arrays: its plane sections are what the
    gates measure (OCC's slicer is not robust on the lofted round bands)"""
    if isinstance(shape, tuple):
        return shape
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=lin, AngularDeflection=.035, Relative=False)
    pts, fac = m.Topology
    return np.array([[p.x, p.y, p.z] for p in pts]), np.array(fac)


def smesh(code):
    return cached(('mesh', code), lambda: read_stl(PRINT / f'{code}.stl', code))


def read_stl(path, code='shelf-bracket', rec=None):
    """Saved STL in its recorded frame (rec: that build's record), never recentered from the input bounds."""
    m = Mesh.Mesh(str(path)); points, faces = m.Topology
    p = np.array([[v.x, v.y, v.z] for v in points])
    rec = json.loads((CAD / 'shelf-bracket.json').read_text()) if rec is None else rec
    key = {'shelf-bracket': 'bracket', 'shelf-adapter-top': 'adapter_top',
           'shelf-adapter-bottom': 'adapter_bottom', 'shelf-fork-coupon': 'coupon'}[code]
    p += rec[key]['print_origin']
    if code == 'shelf-bracket':
        p = np.c_[p[:, 2] - SB.T / 2, p[:, 0] + SB.PLATE_FRONT_Y, p[:, 1] - SB.V_TOP]
    return p, np.asarray(faces)


def saved_region(w=3.0, md=None):
    return to_uv(section(smesh('shelf-bracket') if md is None else md, 0, w - SB.T / 2))


def saved_field(holes=True):
    def make():
        g = saved_region()
        if not holes:
            g = Polygon(g.exterior, [r.coords for r in g.interiors if Polygon(r).area > 20])
        return SB.sdf_from_binary(shapely.contains_xy(g, SB.UU, SB.VV))
    return cached(('saved_field', holes), make)


def material(u, v, w):
    g = cached(('material', float(w)), lambda: saved_region(w))
    return shapely.contains_xy(g, u, v)


def saved_thickness():
    def make():
        return sum(material(SB.UU, SB.VV, w) for w in np.arange(.125, SB.T, .25)) * .25
    return cached('saved_thickness', make)


def section(md, axis, value):
    """the closed mesh's section by the plane (axis = value) as a shapely region in the other two coordinates
    (even-odd): every facet edge that crosses the plane gives one point, keyed by its two vertices, so the facets'
    segments chain into closed loops"""
    P, F = md
    d = P[:, axis] - value
    if np.any(np.abs(d) < 1e-9):                                       # no vertex exactly on the plane
        d = P[:, axis] - (value + 1e-6)
    signed = d[F]
    F = F[(signed.min(1) < 0) & (signed.max(1) > 0)]
    keep = [i for i in range(3) if i != axis]
    E = np.stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1)          # facets x 3 edges x 2 vertices
    cross = (d[E[:, :, 0]] > 0) != (d[E[:, :, 1]] > 0)
    fi = np.where(cross.sum(1) == 2)[0]
    if not len(fi):
        return Polygon()
    e = E[fi][cross[fi]].reshape(-1, 2, 2)                              # the two crossing edges of each facet
    lo, hi = e.min(2), e.max(2)
    keys = lo * len(P) + hi
    t = d[lo] / (d[lo] - d[hi])
    pt = P[lo][..., keep] + t[..., None] * (P[hi][..., keep] - P[lo][..., keep])
    point = dict(zip(keys.ravel().tolist(), pt.reshape(-1, 2).tolist()))
    nbr = {}
    for k1, k2 in keys.tolist():
        nbr.setdefault(k1, []).append(k2); nbr.setdefault(k2, []).append(k1)
    seen, geom = set(), None
    for start in nbr:
        if start in seen:
            continue
        ring, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [k for k in nbr[cur] if k != prev]
            if not nxt or nxt[0] == start:
                break
            prev, cur = cur, nxt[0]
            if cur in seen:
                break
            seen.add(cur); ring.append(cur)
        if len(ring) > 3:
            poly = Polygon([point[k] for k in ring]).buffer(0)
            geom = poly if geom is None else geom.symmetric_difference(poly)
    return geom if geom is not None else Polygon()


def rings_of(geom):
    return list(shapely.get_rings(shapely.get_parts(geom)))


def runs_along(geom, p0, p1):
    """material intervals of `geom` along the segment p0 -> p1, as distances from p0"""
    hit = geom.intersection(LineString([p0, p1]))
    out = []
    for g in getattr(hit, 'geoms', [hit]):
        if g.is_empty or g.length < 1e-9:
            continue
        c = np.array(g.coords)
        d = np.hypot(c[:, 0] - p0[0], c[:, 1] - p0[1])
        out.append((float(d.min()), float(d.max())))
    return sorted(out)


# ------------------------------------------------------------------ outputs bound to the record and measured
def expected_bboxes():
    hj = step('hook-j').BoundBox
    adapter = [-max(X_OUT, SB.PLATE_HALF), max(X_OUT, SB.PLATE_HALF), hj.YMin, None, SB.Z0, SB.Z1]
    return {
        'shelf-bracket': dict(step=[-SB.T / 2, SB.T / 2, SB.PLATE_FRONT_Y, SB.PLATE_FRONT_Y + SB.BR_D, -SB.V_TOP,
                                    SB.BR_H - SB.V_TOP], stl_h=SB.T),
        'shelf-adapter-top': dict(step=adapter, stl_h=SB.Z1 - SB.Z0),
        'shelf-adapter-bottom': dict(step=adapter, stl_h=SB.Z1 - SB.Z0),
        'shelf-fork-coupon': dict(step=[0.0, None, 0.0, None, 0.0, None], stl_h=None)}


def artifact_ok(code, step_shape, stl_path, rec_entry, exp):
    """an exported part measures what the build recorded and where the interface puts it: the STEP's bounding box
    (clamp frame) on the expected planes, one valid solid (bracket, adapters), the STL in its print pose (centred,
    on the bed) with the recorded volume, and the STEP's own volume equal to the STL's"""
    bb = step_shape.BoundBox
    got = [bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax]
    # Trimmed adapter B-spline control hulls can extend beyond the solid
    # (0.025 mm at the 11.9 mm fork gap). Test the actual surface extrema;
    # retain the ordinary bounds below to compare with the build record.
    tight = step_shape.optimalBoundingBox(False, False) if code.startswith('shelf-adapter-') else bb
    extrema = [tight.XMin, tight.XMax, tight.YMin, tight.YMax, tight.ZMin, tight.ZMax]
    planes = all(e is None or abs(g - e) <= 0.02 for g, e in zip(extrema, exp['step']))
    rec = all(abs(g - r) <= 0.02 for g, r in zip(got, rec_entry['step_bbox']))
    m = Mesh.Mesh(str(stl_path)); mb = m.BoundBox
    closed = m.isSolid() and not m.hasNonManifolds()
    pose = abs(mb.XMin + mb.XMax) < 0.05 and abs(mb.YMin + mb.YMax) < 0.05 and abs(mb.ZMin) < 1e-3 and \
        (exp['stl_h'] is None or abs(mb.ZMax - exp['stl_h']) < 0.05)
    vol = abs(m.Volume - rec_entry['volume']) / rec_entry['volume'] < 0.002
    solid = code == 'shelf-fork-coupon' or (step_shape.isValid() and len(step_shape.Solids) == 1)
    sv = MeshPart.meshFromShape(Shape=step_shape, LinearDeflection=0.1, AngularDeflection=.3, Relative=False).Volume
    same = abs(sv - m.Volume) / m.Volume < 0.01
    return planes and rec and pose and vol and solid and same and closed, dict(
        step_on_planes=planes, step_as_recorded=rec, stl_pose=pose, stl_volume=vol, one_solid=solid,
        step_volume_matches_stl=same, stl_closed_manifold=closed)


def intersection_depth(mesh, contacts):
    """Separate float32 seam contacts from intersecting surface sheets.

    Measure the crossing depth normal to both triangles, not the length of a
    shared/coplanar edge. STEP validity and the closed-manifold check remain
    independent requirements; at most 0.005 mm tessellation penetration is allowed.
    """
    if not contacts: return 0.0
    points, faces = mesh.Topology
    worst = 0.0
    for i, j, *_ in contacts:
        a, b = (np.array([[points[k].x, points[k].y, points[k].z] for k in faces[n]]) for n in (i, j))
        na = np.cross(a[1]-a[0], a[2]-a[0]); nb = np.cross(b[1]-b[0], b[2]-b[0])
        na /= max(np.linalg.norm(na), 1e-20); nb /= max(np.linalg.norm(nb), 1e-20)
        da, db = (a-b[0])@nb, (b-a[0])@na
        worst = max(worst, min(da.max(), -da.min(), db.max(), -db.min()))
    return float(worst)


@gate('outputs_bound')
def g_outputs():
    rec = json.loads((CAD / 'shelf-bracket.json').read_text())
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    src_ok = {s: rec['sources'].get(s) == sha(HERE / s) for s in SB.SOURCES}
    out_ok = {o: (ROOT / o).exists() and rec['outputs'].get(o) == sha(ROOT / o) for o in SB.OUTPUTS}
    listed = sorted(rec['outputs']) == sorted(SB.OUTPUTS)
    exp = expected_bboxes()
    keys = {'shelf-bracket': 'bracket', 'shelf-adapter-top': 'adapter_top', 'shelf-adapter-bottom': 'adapter_bottom',
            'shelf-fork-coupon': 'coupon'}
    meas = {}
    tiny, penetration = {}, {}
    for code, k in keys.items():
        ok, info = artifact_ok(code, step(code), PRINT / f'{code}.stl', rec[k], exp[code])
        meas[code] = ok if ok else info
        mesh = Mesh.Mesh(str(PRINT / f'{code}.stl')); contacts = mesh.getSelfIntersections()
        tiny[code] = len(contacts)
        penetration[code] = intersection_depth(mesh, contacts)
    sizes = {code: (PRINT / f'{code}.stl').stat().st_size for code in keys}
    size_ok = sizes['shelf-bracket'] <= 10_000_000 and all(sizes[f'shelf-adapter-{w}'] <= 5_000_000 for w in ('top','bottom'))
    ok = size_ok and all(src_ok.values()) and all(out_ok.values()) and listed and \
        all(v is True for v in meas.values()) and max(penetration.values()) < .005
    # broken: the bracket STEP moved 200 mm must fail the same measurement; so must edited bytes
    moved = step('shelf-bracket').copy(); moved.translate(V(0, 200, 0))
    mp = TMP / 'moved.step'; moved.exportStep(str(mp))
    ms = Part.Shape(); ms.read(str(mp))
    neg_move, _ = artifact_ok('shelf-bracket', ms, PRINT / 'shelf-bracket.stl', rec['bracket'], exp['shelf-bracket'])
    neg_sha = rec['outputs']['shelf-bracket/cad/shelf-bracket.step'] == hashlib.sha256(
        b' ' + (CAD / 'shelf-bracket.step').read_bytes()).hexdigest()
    neg = not neg_move and not neg_sha
    return ok and neg, dict(sources_bound=src_ok, outputs_bound=all(out_ok.values()), outputs_listed=listed,
                            measured=meas, stl_bytes=sizes, size_limits_pass=size_ok, stl_facet_self_intersections=tiny,
                            stl_intersection_max_penetration_mm=penetration,
                            moved_step_fails=not neg_move, edited_bytes_fail=not neg_sha)


# ------------------------------------------------------------------ continuity (G2) and fairness
def knot_jumps(tck):
    """max tangent-angle and curvature jumps across every knot (both sides), and across the seam"""
    if isinstance(tck[0], str):
        P = tck[1]; d = np.diff(np.vstack([P, P[:1], P[1:2]]), axis=0)
        ang = np.abs(np.arctan2(np.cross(d[:-1], d[1:]), (d[:-1] * d[1:]).sum(1)))
        return float(ang.max()), float('inf')
    t, c, k = tck
    n = len(t) - 2 * k - 1
    knots = t[k:k + n + 1]
    eps = 1e-11 * (knots[-1] - knots[0])
    da, dk = 0.0, 0.0
    for tau in knots:
        vals = []
        for p in ((tau - eps - knots[0]) % (knots[-1] - knots[0]) + knots[0],
                  (tau + eps - knots[0]) % (knots[-1] - knots[0]) + knots[0]):
            x1, y1 = splev(p, tck, der=1); x2, y2 = splev(p, tck, der=2)
            sp_ = math.hypot(x1, y1)
            vals.append((math.atan2(y1, x1), (x1 * y2 - y1 * x2) / sp_ ** 3))
        a = abs((vals[0][0] - vals[1][0] + math.pi) % (2 * math.pi) - math.pi)
        da, dk = max(da, a), max(dk, abs(vals[0][1] - vals[1][1]))
    return da, dk


def curvature(tck, n=20000):
    t = np.linspace(0, 1, n, endpoint=False)
    x, y = splev(t, tck); x1, y1 = splev(t, tck, der=1); x2, y2 = splev(t, tck, der=2)
    k = (x1 * y2 - y1 * x2) / np.hypot(x1, y1) ** 3
    area = 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)
    return np.c_[x, y], k, area


@gate('continuity_G2')
def g_continuity():
    def worst(ls):
        da = dk = 0.0
        for tck in ls:
            a, b = knot_jumps(tck); da, dk = max(da, a), max(dk, b)
        return da, dk
    da, dk = worst(loops())
    shp = step('shelf-bracket')
    # the outline and every round section: B-splines lying in planes x = const of the clamp frame
    outl = [e for e in shp.Edges if 'BSpline' in type(e.Curve).__name__ and e.BoundBox.XLength < 1e-6]
    cont = sorted({e.Curve.Continuity for e in outl})
    degs = sorted({e.Curve.Degree for e in outl})
    ok = da < 1e-6 and dk < 1e-5 and all(c in ('C2', 'C3', 'CN') for c in cont) and degs == [3] and len(outl) >= 6
    return ok, dict(tangent_jump_rad=da, curvature_jump=dk, step_section_edges=len(outl),
                    step_bspline_continuity=cont, degree=degs, source='shelf-bracket.step')


def fairness(ls):
    """Outline fairness: smallest radii by kind, and around each screw seat the curvature sign changes (|k| > 1/200)
    and smallest radius."""
    areas = [abs(curvature(t_, 2000)[2]) for t_ in ls]; o = int(np.argmax(areas))
    out = dict(window_concave_min=9e9)
    for i, tck in enumerate(ls):
        P, k, area = curvature(tck)
        r = 1 / np.maximum(np.abs(k), 1e-12)
        conc = k * np.sign(area) < 0
        if i != o:
            out['window_concave_min'] = min(out['window_concave_min'], float(r[conc].min()))
            continue
        nose = (P[:, 0] > 112) & (P[:, 0] < SB.SCREWS[1]) & (P[:, 1] > 130) & (P[:, 1] < 170) & conc
        out['nose_concave_min'] = float(r[nose].min())
        away = P[:, 0] > SB.LUG_U + 1
        out['convex_min'] = float(r[away & ~conc].min())
        out['lug_corner_min'] = float(r[~away].min())
        seats = {}
        for s, dep in SB.SEAT_DEPTH.items():
            z = np.where((np.abs(P[:, 0] - s) < 12) & (np.abs(P[:, 1] - (SB.BR_H - dep)) < 6))[0]
            sg = np.sign(k[z]) * (np.abs(k[z]) > 1 / 200)
            nz = sg[sg != 0]
            j = z[np.argmax(np.abs(k[z]))]
            seats[str(s)] = dict(inflections=int(np.sum(nz[1:] != nz[:-1])), min_r=round(float(r[j]), 2),
                                 at=[round(float(x), 2) for x in P[j]])
        out['seats'] = seats
    ok = out['window_concave_min'] >= 5.0 and out['nose_concave_min'] >= 5.5 and out['convex_min'] >= 2.0 and \
        out['lug_corner_min'] >= 1.2 and all(v['inflections'] <= 2 and v['min_r'] >= 2.5 for v in out['seats'].values())
    return ok, out


@gate('outline_fairness')
def g_fairness():
    ok, s = fairness(loops())
    return ok, dict(**s, source='shelf-bracket.step', stl_checked_by='saved_surface')


# ------------------------------------------------------------------ the whole outer loop: print vs CAD, CAD fairness
# The saved CAD's outer loop, in loop order from the bottom lug's back face (u 0, v 4) upward. Bracket (u, v), mm.
# Excluded from the fairness test: twelve tight rounds, the stretches where the curvature is over 0.03 /mm convex or
# 0.15 /mm concave. These are the ten convex corners (R2-R5) and the two concave R4 rounds at the rear seat (R3.5),
# which the corners next to them absorb. Their curvature has two or three peaks by design (the nose top: 0.47 ->
# 0.12 -> 0.36 /mm). That is curvature variation, not a lump. Total 84 mm of the 705 mm loop. Test (1) still covers
# them.
OUTER_CORNERS = (
    ((0.0, 33.8), (3.8, 36.9), 'bottom lug, back-top'),
    ((11.5, 36.9), (17.1, 33.9), 'bottom lug, front-top'),
    ((38.9, 152.3), (32.5, 148.0), 'rear seat rise: R4 round and corner'),
    ((21.6, 147.9), (11.4, 135.1), 'rear seat -> top lug: R4 round, lug front, corner'),
    ((3.9, 135.1), (0.0, 138.5), 'top lug, back-bottom'),
    ((0.0, 170.4), (3.3, 174.0), 'top lug, back-top'),
    ((145.8, 174.0), (150.0, 169.4), 'nose, top'),
    ((150.0, 161.7), (143.3, 156.0), 'nose, bottom'),
    ((17.9, 6.2), (12.2, 0.0), 'bottom lug, front-bottom'),
    ((3.4, 0.0), (0.0, 3.5), 'bottom lug, back-bottom'),
)
# Everything between the corners is checked. These are its curvature extrema (prominence over K_PROM), one list per
# stretch, after the corner of the same index. A min with no position is the trough of a flat between two corners.
OUTER_FEATURES = (
    [(None, 'min', 'bottom lug top')],
    [((21.2, 29.5), 'min', 'fillet: bottom lug -> arch inner edge'), ((48.8, 41.5), 'max', 'arch inner edge'),
     ((61.6, 53.8), 'min', 'fillet: arch -> rear tie'), ((63.5, 68.0), 'max', 'rear tie back edge'),
     ((49.8, 151.5), 'min', 'fillet: rear tie -> rail'), ((39.9, 152.9), 'max', 'between that fillet and the R4')],
    [],                                                                  # the rear seat flat: monotone
    [(None, 'min', 'top lug underside')],
    [(None, 'min', 'top lug back face (mount flat)')],
    [(None, 'min', 'shelf top face')],
    [(None, 'min', 'nose front')],
    [((126.3, 154.1), 'min', 'fillet: front seat -> outer arch'), ((34.4, 20.4), 'max', 'outer arch, one convex stroke'),
     ((20.2, 13.7), 'min', 'fillet: outer arch -> bottom lug')],
    [(None, 'min', 'bottom lug underside')],
    [(None, 'min', 'bottom lug back face (mount flat)')],
)
# The flats and sweeps (curvature under 0.03 /mm), where the height test runs.
OUTER_RUNS = (
    ((0.0, 3.6), (0.0, 33.7)), ((3.9, 36.9), (11.4, 36.9)), ((29.7, 29.8), (58.7, 49.9)),
    ((63.2, 59.6), (51.9, 147.5)), ((32.4, 148.0), (23.1, 148.0)), ((11.3, 135.1), (4.0, 135.1)),
    ((0.0, 138.6), (0.0, 170.3)), ((3.4, 174.0), (145.7, 174.0)), ((150.0, 169.3), (150.0, 161.8)),
    ((143.2, 156.0), (132.4, 156.0)), ((123.6, 149.6), (23.7, 15.9)), ((12.1, 0.0), (3.5, 0.0)),
)
# The design's exact flats (their control points are held on the line): a bump of any width centred on one moves the
# outline off the line itself, a reference that cannot follow it.
EXACT_FLATS = ((0, 0.0, 4.9, 32.5, 'bottom lug back face (mount flat)'), (0, 0.0, 139.9, 169.9, 'top lug back face'),
               (1, 174.0, 4.3, 144.6, 'shelf top face'), (1, 148.0, 24.0, 32.2, 'rear screw seat'),
               (1, 156.0, 134.3, 142.6, 'front screw seat'))      # (axis u 0 / v 1, value, from, to along the other)
FLAT_TOL = 0.005
DS = 0.1                                  # CAD loop sampling (mm of arc)
FIT_W = (3.0, 9.5)                        # side-wall sections, under and over the screw bores
FIT_TOL = 0.03                            # print vs CAD: the 0.02 export chord + 0.01
K_PROM = 0.005                            # a curvature extremum (1/mm); the CAD's own wiggles reach 0.0036
FEATURE_TOL = 2.5                         # mm along the loop
D_LIMIT = {1: 0.01, 2: 0.012, 3: 0.02, 4: 0.035, 6: 0.045, 8: 0.06, 12: 0.045, 16: 0.035}   # mm; CAD's own: 0.001 ..
#                                           0.045 (H 8, near the fillets' ends), all below these
GUARANTEE = ('(1) The print file against its CAD, on the whole outer loop (705 mm, the tight rounds included), at the '
             'side wall (w 3 and 9.5): every point of the saved STL lies within 0.03 mm of the saved CAD outline. So '
             'a bump or dent of 0.05 mm or more (the 0.03 limit plus at most the 0.02 mm export chord), of any width, '
             'anywhere on the loop, fails. '
             '(2) The CAD outline itself, on the 621 mm outside the 12 enumerated tight rounds: a bump or dent of '
             '0.1 mm or more fails if its Gaussian sigma is 0.5-1 mm and it is centred anywhere at least 1 mm from an '
             'excluded round. On the five exact flats (214 mm) it fails for sigma up to 10 mm. On the three sweeps '
             '(304 mm: outer arch, arch inner edge, rear tie back) it fails for sigma up to 2 mm anywhere, and up to '
             '10 mm when centred at least 3.5 sigma from the sweep end. On the six R7 fillets and the four 7-9 mm lug '
             'and nose stretches (102 mm), a wider bump is not told apart from a different blend. Calibration: '
             'its calibration study, every 1 mm, both signs, through this '
             'code.')


def outer_cad(lps):
    """the CAD's outer loop sampled every DS mm of arc, clockwise like the saved outline: points, outward normals"""
    from shapely.geometry import Polygon as SPolygon
    tck = max(lps, key=lambda t: abs(SB.loop_area(t)))
    P = np.array(splev(np.linspace(0, 1, 400000, endpoint=False), tck)).T
    if SB.loop_area(tck) > 0:
        P = P[::-1]
    Q = np.vstack([P, P[:1]]); s = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    t = np.arange(0, s[-1], DS)
    P = np.c_[np.interp(t, s, Q[:, 0]), np.interp(t, s, Q[:, 1])]
    tg = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    N = np.c_[tg[:, 1], -tg[:, 0]] / np.hypot(*tg.T)[:, None]
    q = P + 0.05 * N
    N = np.where(shapely.contains_xy(SPolygon(P), q[:, 0], q[:, 1])[:, None], -N, N)
    return P, N


def loop_curvature(P, N, m=2):
    """curvature from the circle through each sample and its neighbours m samples away; convex > 0"""
    a, c = np.roll(P, m, 0), np.roll(P, -m, 0)
    ab, bc, ca = P - a, c - P, a - c
    k = 2 * (ab[:, 0] * bc[:, 1] - ab[:, 1] * bc[:, 0]) / (np.hypot(*ab.T) * np.hypot(*bc.T) * np.hypot(*ca.T))
    inward = ((a + c) / 2 - P) * N
    return np.abs(k) * np.where(inward.sum(1) < 0, 1.0, -1.0)


def loop_span(P, a, b):
    """indices from the sample nearest a forward to the sample nearest b"""
    ia, ib = (int(np.argmin(np.hypot(*(P - np.array(x)).T))) for x in (a, b))
    return np.arange(ia, ia + (ib - ia) % len(P) + 1) % len(P)


def fourth_difference(P, N, H):
    """the bump height operator at scale H: (4 sag(H) - sag(2H)) / 3 along the outward normal. It is 0 on lines and
    circles (H^4 / 6R^3), about h on a bump of height h and sigma <= H / 2, and cannot follow the bump."""
    m = int(round(H / DS))
    sag = lambda j: ((P - (np.roll(P, j, 0) + np.roll(P, -j, 0)) / 2) * N).sum(1)
    return (4 * sag(m) - sag(2 * m)) / 3


def cad_fairness(P, N):
    """(2): the curvature extrema of every stretch between the corners against OUTER_FEATURES, and the height operator
    on OUTER_RUNS at every scale whose stencil stays inside the run"""
    from scipy.signal import find_peaks
    n = len(P); k = loop_curvature(P, N)
    corners = [loop_span(P, a, b) for a, b, _ in OUTER_CORNERS]
    stretches, ok = {}, True
    for i, (cs, want) in enumerate(zip(corners, OUTER_FEATURES)):
        I = np.arange(cs[-1] + 1, cs[-1] + 1 + (corners[(i + 1) % len(corners)][0] - cs[-1] - 1) % n) % n
        kk = k[I]
        got = sorted([(j, 'max') for j in find_peaks(kk, prominence=K_PROM)[0]] +
                     [(j, 'min') for j in find_peaks(-kk, prominence=K_PROM)[0]])
        match = len(got) == len(want) and all(
            t == tw and (uv is None or np.hypot(*(P[I[j]] - uv)) <= FEATURE_TOL) for (j, t), (uv, tw, _) in zip(got, want))
        ok &= match
        stretches[f'after {OUTER_CORNERS[i][2]}'] = dict(
            length_mm=round(len(I) * DS, 1), match=bool(match),
            extrema=[(t, [round(float(x), 1) for x in P[I[j]]]) for j, t in got])
    run = -np.ones(n, int)
    for r, (a, b) in enumerate(OUTER_RUNS):
        run[loop_span(P, a, b)] = r
    height = {}
    for H, lim in D_LIMIT.items():
        m = int(round(H / DS)); valid = run >= 0
        for j in (-2 * m, -m, m, 2 * m):
            valid &= np.roll(run, -j) == run
        d = np.abs(fourth_difference(P, N, H))[valid]
        height[H] = round(float(d.max()), 4) if len(d) else 0.0
        ok &= height[H] <= lim
    flats = {}
    for ax, val, lo, hi, name in EXACT_FLATS:
        on = (P[:, 1 - ax] >= lo) & (P[:, 1 - ax] <= hi) & (np.abs(P[:, ax] - val) < 1.0)
        flats[name] = round(float(np.abs(P[on, ax] - val).max()), 5)
        ok &= on.sum() * DS >= 0.9 * (hi - lo) and flats[name] <= FLAT_TOL
    excluded = sum(len(c) for c in corners) * DS
    return bool(ok), dict(stretches=stretches, height_mm_by_scale=height, exact_flats_off_line_mm=flats,
                          excluded_corners_mm=round(excluded, 1), checked_mm=round(n * DS - excluded, 1))


def print_fit(md, P):
    """(1): the saved STL's outer section rings (side wall) against the CAD outline: the largest distance, every 0.5 mm
    along the ring (vertices and chords)"""
    tree = cKDTree(P); out = {}
    for w in FIT_W:
        g = to_uv(section(md, 0, w - SB.T / 2))
        ring = max(shapely.get_parts(g), key=lambda q: q.area).exterior
        Q = np.array(shapely.segmentize(ring, 0.5).coords)
        _, i = tree.query(Q)
        d = np.full(len(Q), np.inf)
        for j in (-1, 1):                                                  # the two CAD chords at the nearest sample
            a, b = P[i], P[(i + j) % len(P)]
            t = np.clip(((Q - a) * (b - a)).sum(1) / ((b - a) ** 2).sum(1), 0, 1)
            d = np.minimum(d, np.hypot(*(Q - a - t[:, None] * (b - a)).T))
        out[f'w{w}'] = round(float(d.max()), 4)
    return max(out.values()) <= FIT_TOL, out


def refined(tri, centre, radius, edge):
    """conforming edge bisection of a facet soup (F, 3, 3; print frame u, v, w): every side-wall or round facet edge
    near centre longer than edge is split, and so is each facet that shares it, until none is left; the flat bed and
    top faces only take the splits along their borders"""
    V, F = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    F = F.reshape(-1, 3)
    while True:
        T = V[F]
        nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        side = np.abs(nrm[:, 2]) < 0.99 * np.linalg.norm(nrm, axis=1)
        E = np.stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1)                # facets x 3 edges x 2 vertices
        length = np.linalg.norm(V[E[:, :, 0]] - V[E[:, :, 1]], axis=2)
        near = np.hypot(*(T[:, :, :2] - centre).transpose(2, 0, 1)).min(1) < radius + length.max(1)
        key = np.sort(E, 2); key = key[:, :, 0] * len(V) + key[:, :, 1]
        split = np.unique(key[(side & near)[:, None] & (length > edge)])
        if not len(split):
            break
        mid = len(V) + np.searchsorted(split, key)
        V = np.vstack([V, (V[split // len(V)] + V[split % len(V)]) / 2])
        hit = np.isin(key, split)
        # Same seven edge-split patterns, in batches: avoid a Python loop / array rotation per facet.
        # Keep the orientation and exact midpoint construction of the original conforming bisection.
        pattern = hit @ np.array([1, 2, 4])
        new = [F[pattern == 0]]
        for bits, rotation in ((1, 0), (2, 1), (4, 2), (3, 0), (6, 1), (5, 2), (7, 0)):
            f = np.roll(F[pattern == bits], -rotation, axis=1)
            m = np.roll(mid[pattern == bits], -rotation, axis=1)
            a_, b_, c_ = f.T
            if bits == 7:
                pieces = [(a_, m[:, 0], m[:, 2]), (m[:, 0], b_, m[:, 1]),
                          (m[:, 2], m[:, 1], c_), (m[:, 0], m[:, 1], m[:, 2])]
            elif bits in (3, 6, 5):
                pieces = [(m[:, 0], b_, m[:, 1]), (a_, m[:, 0], m[:, 1]), (a_, m[:, 1], c_)]
            else:
                pieces = [(a_, m[:, 0], c_), (m[:, 0], b_, c_)]
            new.extend(np.column_stack(piece) for piece in pieces)
        F = np.vstack(new)
    return V[F]


def bumped_stl(uv, amp, sigma, P, N):
    """a copy of the saved bracket STL with a bump (amp > 0 outward, < 0 a dent) centred on the outer loop's point
    nearest uv: amp exp(-r^2 / 2 sigma^2), cut off over 3..4 sigma, r the in-plane distance, at every height. The
    facets there are first split to sigma / 3 (0.3 .. 1 mm), so the print file really carries the bump."""
    i = int(np.argmin(np.hypot(*(P - np.array(uv)).T)))
    data = (PRINT / 'shelf-bracket.stl').read_bytes()
    count = int.from_bytes(data[80:84], 'little')
    tri = np.frombuffer(data, dtype=[('n', '<f4', (3,)), ('v', '<f4', (3, 3)), ('a', '<u2')], count=count,
                        offset=84)['v'].astype(float)
    origin = np.array(json.loads((CAD / 'shelf-bracket.json').read_text())['bracket']['print_origin'])
    tri = refined(tri + origin, P[i], 4 * sigma, float(np.clip(sigma / 3, 0.3, 1.0)))
    r = np.hypot(*(tri[:, :, :2] - P[i]).transpose(2, 0, 1))
    tri[:, :, :2] += (amp * np.exp(-0.5 * (r / sigma) ** 2) * np.clip((4 * sigma - r) / sigma, 0, 1))[..., None] * N[i]
    tri -= origin
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    out = np.zeros(len(tri), dtype=[('n', '<f4', (3,)), ('v', '<f4', (3, 3)), ('a', '<u2')])
    out['n'] = nrm / np.maximum(np.linalg.norm(nrm, axis=1), 1e-20)[:, None]; out['v'] = tri
    path = TMP / f'bump-{uv[0]:.1f}-{uv[1]:.1f}-{amp}-{sigma}.stl'
    path.write_bytes(data[:80] + len(tri).to_bytes(4, 'little') + out.tobytes())
    return read_stl(path)


def bumped_cad(P, N, uv, amp, sigma):
    """the CAD loop samples with the same bump, along the arc"""
    i = int(np.argmin(np.hypot(*(P - np.array(uv)).T)))
    s = ((np.arange(len(P)) - i + len(P) // 2) % len(P) - len(P) // 2) * DS
    g = amp * np.exp(-0.5 * (s / sigma) ** 2) * np.clip((4 * sigma - np.abs(s)) / sigma, 0, 1)
    return P + N * g[:, None], N


def random_spots(P, seed=20261030):
    """Two reproducible spots on the checked loop outside the main sweep bands: one anywhere, one off exact flats."""
    taken = np.zeros(len(P), bool)
    for a, b, _ in OUTER_CORNERS:
        taken[loop_span(P, a, b)] = True
    for a, b in (((120.8, 140.5), (27.5, 17.5)), ((63.4, 63.0), (53.2, 143.0)), ((31.5, 30.6), (55.5, 47.0))):
        taken[loop_span(P, a, b)] = True
    flat = np.zeros(len(P), bool)
    for ax, val, lo, hi, _ in EXACT_FLATS:
        flat |= (P[:, 1 - ax] >= lo - 1) & (P[:, 1 - ax] <= hi + 1) & (np.abs(P[:, ax] - val) < 1e-6)
    rng = np.random.default_rng(seed)
    return [tuple(round(float(x), 2) for x in P[rng.choice(np.where(free)[0])]) for free in (~taken, ~taken & ~flat)]


@gate('outer_fairness')
def g_outer_fair():
    P, N = cached('outer_cad', lambda: outer_cad(loops()))
    fit_ok, fit = print_fit(smesh('shelf-bracket'), P)
    fair_ok, fair = cad_fairness(P, N)
    spots = random_spots(P)
    # (1) negatives: bumps in copies of the saved STL (four fixed spots, and two random ones)
    stl_cases = [((127.478, 154.928), 0.25, 1.2, 'nose transition'), ((19.728, 13.223), 0.25, 1.2, 'bottom fork root'),
                 ((91.167, 75.382), 0.1, 5.0, 'arch, 0.096 / sigma 5'), ((91.167, 75.382), 0.25, 10.0, 'arch, sigma 10'),
                 (spots[0], 0.1, 2.0, 'random spot'), (spots[1], -0.1, 4.0, 'random spot off the flats, dent')]
    stl_neg = {}
    for uv, amp, sig, what in stl_cases:
        k_ok, k_info = print_fit(bumped_stl(uv, amp, sig, P, N), P)
        stl_neg[f'{what} {uv} {amp:+} s{sig}'] = dict(fails=not k_ok, worst_mm=max(k_info.values()))
    # (2) negatives: 0.1 mm bumps and dents in the CAD loop within the guarantee, plus the unfaired outer-arch negative
    cad_cases = [((127.478, 154.928), 0.1, 1.0, 'nose fillet'), ((19.728, 13.223), 0.1, 1.0, 'bottom fork root fillet'),
                 ((91.167, 75.382), 0.1, 5.0, 'outer arch'), ((91.167, 75.382), 0.1, 10.0, 'outer arch'),
                 (spots[0], 0.1, 2.0, 'random spot'), (spots[1], -0.1, 1.0, 'random spot off the flats, dent'),
                 ((63.4, 100.0), -0.1, 1.0, 'rear tie back, dent'), ((150.0, 165.5), 0.1, 0.5, 'nose front')]
    cad_neg = {}
    for uv, amp, sig, what in cad_cases:
        c_ok, _ = cad_fairness(*bumped_cad(P, N, uv, amp, sig))
        cad_neg[f'{what} {uv} {amp:+} s{sig}'] = dict(fails=not c_ok)
    o_ok, o_info = cad_fairness(*outer_cad(SB.outline(SB.OLD_DESIGN)))
    negatives = all(v['fails'] for v in stl_neg.values()) and all(v['fails'] for v in cad_neg.values()) and not o_ok
    return fit_ok and fair_ok and negatives, dict(
        guarantee=GUARANTEE, print_vs_cad_mm=fit, print_vs_cad_limit_mm=FIT_TOL, cad_fair=fair,
        height_limits_mm=D_LIMIT, curvature_prominence=K_PROM, excluded_corners=[c[2] for c in OUTER_CORNERS],
        stl_negatives=stl_neg, cad_negatives=cad_neg,
        unfaired_cad_fails=not o_ok, unfaired_stretches_mismatched=[k_ for k_, v in o_info['stretches'].items()
                                                                     if not v['match']],
        unfaired_height_mm=o_info['height_mm_by_scale'],
        sources=['shelf-bracket.stl', 'shelf-bracket.step'])


# ------------------------------------------------------------------ envelope, flats and the edge rounds (measured)
def to_uv(geom):
    """clamp-frame section (y, z) -> bracket (u, v)"""
    return shapely.affinity.translate(geom, -SB.PLATE_FRONT_Y, SB.V_TOP)


def lug_faces(br):
    """the lug faces in the forks, 0.05 under each side face: area of the flat full-width lug face that is missing,
    and whether the 0.6 lead-in is there"""
    miss, lead = 0.0, True
    for x in (-SB.T / 2 + 0.05, SB.T / 2 - 0.05):
        g = to_uv(section(br, 0, x))
        for (v0, v1) in ((2.0, SB.LUG_H - 2), (SB.V_TOP + SB.Z0 + 2, SB.BR_H - 3)):
            box = shapely.geometry.box(SB.ENTRY_CHAMFER + 0.05, v0, SB.FORK_FREE - 0.5, v1)
            holes = shapely.union_all([Point(p).buffer(SB.M3_CLEAR / 2 + 0.05) for p in SB.PINS])
            miss += box.difference(holes).difference(g).area
            lead &= not g.contains(Point(0.2, (v0 + v1) / 2))
    return miss, lead


@gate('envelope_flats')
def g_envelope():
    br = smesh('shelf-bracket')
    # the shelf face: the section 0.02 under it, across the thickness (x) at every u of the flat
    top = section(br, 2, SB.BR_H - SB.V_TOP - 0.02)
    widths = []
    for u in np.arange(20.0, SB.DESIGN['top_flat_end'] - 4, 1.0):
        r = runs_along(top, (-SB.T, SB.PLATE_FRONT_Y + u), (SB.T, SB.PLATE_FRONT_Y + u))
        widths.append(r[-1][1] - r[0][0] if r else 0.0)                 # outer extent (a bore is a hole inside)
    top_w = float(min(widths))
    miss, lead_ok = lug_faces(br)
    # the head seats: the Ø8 pan head's bearing ring (r 2.7 .. 3.9 round the bore axis) flat in the rail's underside
    seat_ring = {}
    for s, dep in SB.SEAT_DEPTH.items():
        g = section(br, 2, SB.BR_H - dep - SB.V_TOP + 0.02)
        c = Point(0.0, SB.PLATE_FRONT_Y + s)
        seat_ring[str(s)] = round(c.buffer(3.9).difference(c.buffer(2.7)).difference(g).area, 3)
    ok = top_w >= 6.0 and miss < 0.05 and lead_ok and all(a < 0.05 for a in seat_ring.values())
    return ok, dict(shelf_face_min_width=round(top_w, 2), lug_face_missing_mm2=round(miss, 3),
                    lug_lead_in=lead_ok, seat_ring_missing_mm2=seat_ring, source='shelf-bracket.stl')


EDGE_W = (0.01, 0.25, 0.5, 1.0, 1.5, 2.0, 2.75)                         # bed-side levels (w from the bed)
DOWN_NZ = math.cos(math.radians(45)) + 0.02                              # the support rule: facets steeper than this
MAX_RUN = 1 / math.tan(math.acos(DOWN_NZ))                               # the same rule as inset lost per mm of rise
TOP_D = 0.25                                                             # top round measured this far under the face


def edge_samples():
    """outline samples where the rounds run at full nominal size (outside forks, seats and capped corners)"""
    def make():
        lr = SB.loop_rounds(loops())
        outer = int(np.argmax([abs(SB.loop_area(t_)) for t_ in loops()]))
        P, kind = [], []
        for i, (p, Pi, N, Rt, Cb, Rb) in enumerate(lr):
            s = SB.round_strength(Pi[:, 0], Pi[:, 1])
            full = (s > 0.999) & (Rt >= (SB.R_OUT if i == outer else SB.R_WIN) - 1e-6)
            P.append(Pi[full][::3]); kind += ['outer' if i == outer else 'window'] * len(Pi[full][::3])
        return np.vstack(P), np.array(kind)
    return cached('edge_samples', make)


def edge_profile(mesh, ws):
    """the inset of the solid's own section at each level w (from the bed face), at every edge sample"""
    P, kind = edge_samples()
    D = np.zeros((len(P), len(ws)))
    for j, w in enumerate(ws):
        g = to_uv(section(mesh, 0, w - SB.T / 2))
        d = shapely.distance(g.boundary, shapely.points(P))
        D[:, j] = np.where(shapely.contains_xy(g, P[:, 0], P[:, 1]), 0.0, d)
    return kind, D


def rounds_ok(shape_clamp):
    """Tolerance-aware STL check against the STEP's own arcs, including both
    bed joins, lead-outs and screw seats. Exact smoothness is a STEP gate.
    """
    md = mesh_of(shape_clamp)
    samples, zones = step_arc_samples()
    error = float(SurfaceIndex(md).distances(samples).max())
    whole_ok, whole_error = surface_matches(md)
    return whole_ok and error <= SB.SURFACE_TOLERANCE, dict(
        max_exact_arc_deviation_bound_mm=error, whole_surface_bound_mm=whole_error,
        tolerance_mm=SB.SURFACE_TOLERANCE, sampled_zones=zones,
        max_top_join_facet_angle_deg=top_kink(md))


def top_kink(md):
    """Dihedral at the exported STL's round / flat-side join (screw holes excluded)."""
    p, f = md; tri = p[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-20)[:, None]
    flat = np.max(np.abs(tri[:, :, 0] - SB.T / 2), axis=1) < 1e-4
    edges = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    owners = np.tile(np.arange(len(f)), 3)
    order = np.lexsort(edges.T[::-1]); edges, owners = edges[order], owners[order]
    pairs = np.where(np.all(edges[:-1] == edges[1:], axis=1))[0]
    i, j = owners[pairs], owners[pairs + 1]
    mid = p[edges[pairs]].mean(1)
    u, v = mid[:, 1] - SB.PLATE_FRONT_Y, mid[:, 2] + SB.V_TOP
    keep = (flat[i] != flat[j]) & (u > SB.FORK_FREE + SB.FORK_RAMP + 1)
    for screw in SB.SCREWS:
        keep &= ~((np.abs(u - screw) < SB.BORE_R + .3) & (v > SB.BR_H - SB.SEAT_DEPTH[screw] - 1))
    angles = np.degrees(np.arccos(np.clip((n[i] * n[j]).sum(1), -1, 1)))
    assert keep.any(), 'No round-to-flat join found in saved STL'
    return float(angles[keep].max())


def vtk_surface(md):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    points, faces = md
    vp = vtk.vtkPoints(); vp.SetData(numpy_to_vtk(points, deep=True))
    cells = vtk.vtkCellArray()
    cells.SetCells(len(faces), numpy_to_vtkIdTypeArray(np.c_[np.full(len(faces), 3), faces].astype(np.int64).ravel(), deep=True))
    poly = vtk.vtkPolyData(); poly.SetPoints(vp); poly.SetPolys(cells)
    distance = vtk.vtkImplicitPolyDataDistance(); distance.SetInput(poly)
    return distance


class SurfaceIndex:
    """KD-tree bounds with exact triangle projection for unresolved queries.

    A nearby vertex certifies an upper bound on distance to its surface. Other
    points use VTK's C++ cell locator, so long flat triangles need no artificial
    point grid and no nearest-centroid assumption can hide a defect.
    """
    def __init__(self, md):
        self.tree = cKDTree(md[0]); self.distance = vtk_surface(md)

    def distances(self, points, shortcut=.025):
        from vtk.util.numpy_support import numpy_to_vtk, vtk_to_numpy
        import vtk
        d = self.tree.query(points)[0]
        pending = d > shortcut
        if pending.any():
            out = vtk.vtkDoubleArray(); out.SetNumberOfTuples(int(pending.sum()))
            self.distance.FunctionValue(numpy_to_vtk(np.ascontiguousarray(points[pending]), deep=True), out)
            d[pending] = np.abs(vtk_to_numpy(out))
        return d


def dense_samples(md, pitch=.6):
    """Area-covering triangle samples, including flat faces and trimmed holes.
    Longest-edge bisection bounds each sample cell's diameter by pitch.
    """
    points, faces = md; pending = points[faces]; done = [points]
    while len(pending):
        lengths = np.stack([np.linalg.norm(pending[:, (i+1)%3]-pending[:, i], axis=1) for i in range(3)], 1)
        split = lengths.max(1) > pitch
        done.append(pending[~split].mean(1))
        tri = pending[split]; longest = lengths[split].argmax(1)
        rows = np.arange(len(tri)); a = tri[rows, longest]; b = tri[rows, (longest+1)%3]; c = tri[rows, (longest+2)%3]
        mid = (a+b)/2
        pending = np.concatenate([np.stack([a, mid, c], 1), np.stack([mid, b, c], 1)])
    samples = np.vstack(done[1:])
    # Skinny CAD triangles otherwise contribute millions of almost coincident
    # samples. Keep one interior sample per pitch/2 spatial cell, plus EVERY
    # reference vertex so small holes and narrow details are never discarded.
    grid = np.floor((samples-samples.min(0))/(pitch/2)).astype(np.int64)
    stride = grid.max(0)+1
    keys = (grid[:,0]*stride[1]+grid[:,1])*stride[2]+grid[:,2]
    _, keep = np.unique(keys, return_index=True)
    return np.vstack([points, samples[keep]])


REFERENCE_CHORD = .004


def surface_reference(code='shelf-bracket'):
    def make():
        # Reuse only the unchanged CAD reference, never a comparison or a mutation's result. Full STEP bytes,
        # checker source and numerical/runtime versions bind the cache. Every saved STL and every negative
        # still goes through the same two-direction surface comparison at the original tolerances.
        signature = json.dumps([SB.sha(CAD / f'{code}.step'), SB.sha(Path(__file__)), A.Version(), np.__version__,
                                REFERENCE_CHORD, .06, .6], sort_keys=True)
        folder = Path.home() / '.cache/dowel-checks/shelf-surfaces'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (hashlib.sha256(signature.encode()).hexdigest() + '.npz')
        if path.exists():
            with np.load(path, allow_pickle=False) as saved:
                md, samples = (saved['points'], saved['faces']), saved['samples']
        else:
            mesh = MeshPart.meshFromShape(Shape=step(code), LinearDeflection=REFERENCE_CHORD,
                                          AngularDeflection=.06, Relative=False)
            points, faces = mesh.Topology
            md = np.array([[p.x, p.y, p.z] for p in points]), np.array(faces)
            samples = dense_samples(md)
            with tempfile.NamedTemporaryFile(dir=folder, suffix='.npz', delete=False) as temporary:
                np.savez(temporary, points=md[0], faces=md[1], samples=samples)
            Path(temporary.name).replace(path)
        return SurfaceIndex(md), samples
    return cached(('whole_step_surface', code), make)


def surface_matches(md, code='shelf-bracket'):
    """Every STL vertex vs saved STEP, and dense STEP samples vs saved STL.

    The reference tessellation has a separate 0.004 mm error budget. Both
    directions must fit the export-derived 0.06 mm total budget. No thickness
    plane or fork/seat exclusion is used here.
    """
    key = (code, hashlib.sha256(md[0].tobytes()+md[1].tobytes()).digest())
    previous = CACHE.get(('surface_measurement', key))
    if previous is not None:
        CACHE['last_surface_metrics'] = previous[2]
        return previous[:2]
    reference, samples = surface_reference(code)
    forward = float(reference.distances(md[0]).max()) + REFERENCE_CHORD
    reverse = float(SurfaceIndex(md).distances(samples).max()) + REFERENCE_CHORD
    error = max(forward, reverse)
    CACHE['last_surface_metrics'] = dict(stl_vertices=len(md[0]), step_samples=len(samples),
        stl_to_step_bound_mm=forward, step_to_stl_bound_mm=reverse,
        tolerance_mm=SB.SURFACE_TOLERANCE, reference_chord_mm=REFERENCE_CHORD)
    ok = error <= SB.SURFACE_TOLERANCE
    CACHE[('surface_measurement', key)] = (ok, error, CACHE['last_surface_metrics'])
    return ok, error


@gate('saved_surface')
def g_surface():
    ok, error = surface_matches(smesh('shelf-bracket'))
    return ok, dict(max_deviation_bound_mm=error, **CACHE['last_surface_metrics'],
                    sources=['shelf-bracket.stl', 'shelf-bracket.step'])



def adapter_surface(which):
    code = f'shelf-adapter-{which}'
    ok, error = surface_matches(smesh(code), code)
    return ok, dict(max_deviation_bound_mm=error, **CACHE['last_surface_metrics'],
                    sources=[code+'.stl', code+'.step'])


g_top_surface = gate('top_adapter_surface')(lambda: adapter_surface('top'))
g_bottom_surface = gate('bottom_adapter_surface')(lambda: adapter_surface('bottom'))


def step_arc_samples():
    def make():
        samples, zones = [], dict(lead_out=0, rear_seat=0, front_seat=0, bed=0)
        for face in step('shelf-bracket').Faces:
            surface = face.Surface
            if not isinstance(surface, Part.BSplineSurface) or surface.VDegree != 2: continue
            ua, ub, va, vb = surface.bounds()
            n = max(8, int(math.ceil(face.BoundBox.DiagonalLength/.25)))
            for u in np.linspace(ua, ub, n):
                for v in np.linspace(va, vb, 17):
                    p = surface.value(u, v)
                    bu, bv, w = p.y-SB.PLATE_FRONT_Y, p.z+SB.V_TOP, p.x+SB.T/2
                    # Only the functional back-edge chamfer trims these surfaces;
                    # all lead-outs and both screw seats are included.
                    if bu <= 1: continue
                    samples.append((p.x, p.y, p.z))
                    zones['lead_out'] += int(16 <= bu <= 23)
                    zones['rear_seat'] += int(abs(bu-28)<6 and abs(bv-148)<3)
                    zones['front_seat'] += int(abs(bu-138)<6 and abs(bv-156)<3)
                    zones['bed'] += int(w<2)
        assert all(zones.values()), zones
        return np.array(samples), zones
    return cached('exact_step_arc_samples', make)


@gate('step_round_tangency')
def g_tangency():
    linear, arcs = [], []
    for face in step('shelf-bracket').Faces:
        surface = face.Surface
        if not isinstance(surface, Part.BSplineSurface) or surface.UDegree != 3: continue
        if surface.VDegree == 2: arcs.append(surface)
        elif surface.VDegree == 1:
            ua, ub, va, vb = surface.bounds()
            for v in (va, vb):
                linear.append((surface.value((ua+ub)/2, v), surface, v))
    tree = cKDTree([[p.x,p.y,p.z] for p,_,_ in linear])
    worst = dict(top_to_wall=0., top_to_side=0., bed_chamfer_to_arc=0., bed_arc_to_wall=0.)
    counts = {k: 0 for k in worst}; radii, ratios = [], []
    for surface in arcs:
        ua, ub, va, vb = surface.bounds()
        top = abs(surface.value((ua+ub)/2, vb).x-SB.T/2) < 1e-5
        knots = surface.getUKnots()
        us = sorted(set(knots + [(a+b)/2 for a,b in zip(knots[:-1],knots[1:])]))
        for end, v in enumerate((va, vb)):
            key = ('top_to_wall' if end==0 else 'top_to_side') if top else ('bed_chamfer_to_arc' if end==0 else 'bed_arc_to_wall')
            if top and end==1:
                for u in us:
                    normal = surface.normal(u, v)
                    worst[key] = max(worst[key], math.degrees(math.acos(min(1., abs(normal.x)))))
            else:
                p = surface.value((ua+ub)/2, v)
                distance, i = tree.query([p.x,p.y,p.z])
                assert distance < 1e-5, f'Missing tangent companion at {key}: {distance}'
                _, other, ov = linear[i]
                for u in us:
                    n1, n2 = surface.normal(u,v), other.normal(u,ov)
                    worst[key] = max(worst[key], math.degrees(math.acos(min(1., abs(n1.dot(n2))))))
            counts[key] += len(us)
        if top:
            for u in us:
                p0, p1 = surface.value(u,va), surface.value(u,vb)
                if p0.y-SB.PLATE_FRONT_Y > 23:
                    r = p1.x-p0.x; radii.append(r)
                    ratios.append(abs(math.hypot(p1.y-p0.y,p1.z-p0.z)-r))
    assert all(counts.values()), counts
    error = max(min(abs(r-SB.R_OUT), abs(r-SB.R_WIN)) for r in radii)
    return max(worst.values()) < .001 and error < .015 and max(ratios)<.015, dict(
        source='shelf-bracket.step', tangent_error_deg=worst, samples=counts,
        radius_error_mm=error, normal_offset_error_mm=max(ratios))


def mutate_saved(kind):
    """Modify a COPY of the saved bracket STL (print frame u, v, w) and write it: the path"""
    source = PRINT / 'shelf-bracket.stl'
    data = bytearray(source.read_bytes())
    count = int.from_bytes(data[80:84], 'little')
    assert len(data) == 84 + 50 * count, 'Expected binary STL'
    facets = np.ndarray(count, dtype=[('normal', '<f4', (3,)), ('vertices', '<f4', (3, 3)),
                                      ('attribute', '<u2')], buffer=data, offset=84)
    p = facets['vertices'].reshape(-1, 3).astype(float)
    rec = json.loads((CAD / 'shelf-bracket.json').read_text())
    origin = np.array(rec['bracket']['print_origin']); p += origin
    if kind == 'notch':
        p[:, 1] -= 1.2 * np.maximum(1 - np.abs(p[:, 0] - 65) / 2, 0) * (p[:, 1] > 171)
    elif kind == 'bulge':
        p[:, 1] += 1.2 * np.maximum(1 - np.abs(p[:, 0] - 28) / 5, 0) * (p[:, 1] > 171)
    elif kind == 'kinked_round':
        z = p[:, 2]
        mask = (p[:, 0] > 50) & (p[:, 0] < 90) & (p[:, 1] > 170)
        p[:, 1] -= .7 * np.maximum((z - 11.5) / .5, 0) * mask
    elif kind == 'lead_out_bulge':
        bump = .29*np.maximum(1-abs(p[:,0]-20)/2,0)*np.maximum(1-abs(p[:,2]-11.6)/.2,0)
        p[:,1] += bump*(p[:,1]>171)
    elif kind == 'bed_bulge':
        bump = .24*np.maximum(1-abs(p[:,0]-85)/2,0)*np.maximum(1-abs(p[:,2]-1.25)/.2,0)
        p[:,1] -= bump*(p[:,1]<100)
    elif kind == 'moved':
        p[:, 0] += 2.0
    p -= origin
    path = TMP / f'{kind}.stl'
    triangles = p.reshape(-1, 3, 3)
    normals = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-20)[:, None]
    facets['vertices'] = triangles; facets['normal'] = normals
    path.write_bytes(data)
    return path


def mutation_case(kind):
    """Modify a COPY of the saved STL, write it, reload it, run the production predicate."""
    md = read_stl(mutate_saved(kind))
    accepted, error = surface_matches(md)
    round_accepted, info = rounds_ok(md)
    return not accepted and not round_accepted, dict(saved_mutation=kind, stl_step_error_mm=error,
        surface_rejects=not accepted, round_rejects=not round_accepted, round_measurements=info)


g_notch = gate('saved_notch')(lambda: mutation_case('notch'))
g_bulge = gate('saved_bulge')(lambda: mutation_case('bulge'))
g_kink = gate('saved_kink')(lambda: mutation_case('kinked_round'))
g_moved = gate('saved_moved')(lambda: mutation_case('moved'))
g_lead_bulge = gate('saved_lead_out_bulge')(lambda: mutation_case('lead_out_bulge'))
g_bed_bulge = gate('saved_bed_bulge')(lambda: mutation_case('bed_bulge'))


@gate('edge_rounds')
def g_rounds():
    ok, info = rounds_ok(smesh('shelf-bracket'))
    return ok, dict(**info, source='shelf-bracket.stl')


# ------------------------------------------------------------------ interface (both adapters)
def material_above(shape, z):
    return shape.common(Part.makeBox(200, 200, 50, V(-100, -100, z))).Volume


def fork_fit(ad):
    """the inner cheek faces measured on the solid (sections at three heights, rays along x from the slot centre):
    the interference a side on a 12 mm lug in the grip zone, and the room left in the relief beyond it"""
    grip, relief = [], []
    for z in (-10.0, 5.0, 20.0):
        g = section(ad, 2, z)
        for y in np.arange(SB.PLATE_FRONT_Y + 1.0, SB.PLATE_FRONT_Y + SB.CHEEK_L + 8, 0.5):
            if abs(y - Y_PIN) < 3.5:
                continue                                                   # the holes and pockets
            for sgn in (1, -1):
                r = runs_along(g, (0.0, y), (sgn * 20.0, y))
                if not r:
                    continue
                if y < SB.PLATE_FRONT_Y + SB.CHEEK_GRIP_U - 0.5:
                    grip.append(SB.T / 2 - r[0][0])
                elif y > SB.PLATE_FRONT_Y + SB.CHEEK_GRIP_U + 0.5:
                    relief.append(SB.T / 2 - r[0][0])
    return (float(min(grip)), float(max(grip))) if grip else (None, None), (float(max(relief)) if relief else None)


def fork_ok(ad):
    (gmin, gmax), rmax = fork_fit(ad)
    want = (SB.T - SB.FORK_GAP) / 2
    ok = gmin is not None and gmin > 0 and abs(gmin - want) < 0.02 and abs(gmax - want) < 0.02 and \
        (rmax is None or rmax < 0)
    return ok, dict(grip_a_side=(gmin, gmax), relief_interference=rmax)


@gate('interface')
def g_interface():
    hj = step('hook-j')
    region = Part.makeBox(60, 60, 60, V(-30, SB.PLATE_FRONT_Y - 60.01, -30))   # behind the plate front
    h_r = hj.common(region)
    out, ok = {}, True
    for which in ('top', 'bottom'):
        ad = step(f'shelf-adapter-{which}')
        a_r = ad.common(region)
        diff = a_r.cut(h_r).Volume + h_r.cut(a_r).Volume
        fok, finfo = fork_ok(smesh(f'shelf-adapter-{which}'))
        above = material_above(ad, SB.HARDWARE_TOP + 0.05)
        ok &= diff < 0.5 and fok and above < 1e-6
        out[which] = dict(tongue_vs_hook_j_mm3=round(diff, 3), **finfo, above_z23_mm3=above)
    pin_rings = [Polygon(r) for r in saved_region().interiors if 7 < Polygon(r).area < 10]
    measured_pins = sorted([(p.centroid.x, p.centroid.y) for p in pin_rings], key=lambda p: p[1])
    pins_ok = len(measured_pins) == 4 and np.max(np.abs(np.array(measured_pins)-SB.PINS)) < .02
    spacing = measured_pins[2][1] - measured_pins[0][1] if len(measured_pins) == 4 else 0.0
    tops = {nm: material_above(step(nm), SB.HARDWARE_TOP + 1e-3) for nm in ('clamp-front', 'clamp-rear')}
    # OCC control-net bounds can exceed a trimmed circular clamp by >1 mm.
    top_z = max(float(mesh_of(step(nm))[0][:, 2].max()) for nm in ('clamp-front', 'clamp-rear'))
    top_z = max(top_z, float(smesh('shelf-adapter-top')[0][:, 2].max()))
    gap_under_shelf = float(smesh('shelf-bracket')[0][:, 2].max() - top_z)
    handle_front = SB.AXIS_Y + SB.LOCK_Y + 7.0                          # Ø14 driver handle on the lock axis
    lock_path = (SB.Z0 - 5.0 - 3.0) - (-SB.SPACING + SB.Z1)              # head under the 5 mm web .. lower adapter top
    f = saved_field()
    back = (SB.UU < 10) & (SB.VV > SB.LUG_H + 2) & (SB.VV < SB.V_TOP + SB.Z0 - 2) & (f < 0)
    measured_back = float(smesh('shelf-bracket')[0][:, 1].min() + SB.AXIS_Y)
    ok &= pins_ok and abs(spacing - 135) < .02 and all(v < 1e-6 for v in tops.values()) and \
        abs(gap_under_shelf - 2) < .02 and measured_back >= handle_front and lock_path >= 80 and not back.any()
    # broken: a fork with positive clearance (gap 12.2: +0.1 a side) must fail the same fit predicate
    bad = step('shelf-adapter-top').copy(); bad.translate(V(.35, 0, 0))
    bok, binfo = fork_ok(raw_stl(write_stl(bad, 'shifted-fork')))
    neg = not bok
    return ok and neg, dict(**out, pins_coaxial=pins_ok, clamp_spacing=spacing, clamps_above_z23_mm3=tops,
                            shelf_gap=gap_under_shelf, back_face_y=measured_back, measured_pins=measured_pins,
                            lock_handle_front_y=handle_front,
                            lock_straight_path=lock_path, open_back=not back.any(),
                            clearance_fork=binfo['grip_a_side'], clearance_fork_fails=neg)


def projection(md, axes=(0, 2)):
    """Orthographic solid silhouette, a conservative continuous sweep along y."""
    p, f = md
    tri = p[f][:, :, axes]
    polys = shapely.polygons(tri)
    return shapely.union_all(polys[shapely.area(polys) > 1e-10])


@gate('cover_forward_path')
def g_cover():
    cover = cached('cover_projection', lambda: projection(mesh_of(step('cover'))))
    out, ok = {}, True
    for which in ('top', 'bottom'):
        p, f = smesh(f'shelf-adapter-{which}')
        sprung = p.copy()
        # Entire cheeks displaced outward by their interference: worst assembled envelope.
        sprung[:, 0] += np.sign(p[:, 0]) * (SB.T - SB.FORK_GAP) / 2 * (p[:, 1] > SB.PLATE_FRONT_Y + .01)
        # A bounding rectangle suffices here: if even this conservative
        # envelope clears, every facet clears throughout continuous travel.
        footprint = shapely.geometry.box(sprung[:, 0].min(), sprung[:, 2].min(),
                                         sprung[:, 0].max(), sprung[:, 2].max())
        overlap = footprint.intersection(cover).area
        clearance = footprint.distance(cover)
        ok &= overlap < 1e-6 and clearance >= .299
        out[which] = dict(swept_overlap_mm2=overlap, minimum_clearance_mm=clearance)
    p, f = smesh('shelf-adapter-top'); bad = p.copy()
    bad[:, 0] += np.sign(p[:, 0]) * 1.25 * (p[:, 1] > SB.PLATE_FRONT_Y + .01)
    path = TMP / 'old-width-adapter.stl'
    Mesh.Mesh(bad[f].tolist()).write(str(path))
    bad, _ = raw_stl(path)
    hits = int(shapely.contains_xy(cover, bad[:, 0], bad[:, 2]).sum())
    return ok and hits > 0, dict(**out, travel='adapter clearance only; installed motion is checked by cover_removal_motion',
        old_width_colliding_vertices=hits, old_width_fails=hits > 0,
        sources=['cover.step', 'shelf-adapter-top.stl', 'shelf-adapter-bottom.stl'])


@gate('cover_removal_motion')
def g_cover_motion():
    """Continuous swept envelopes, not a few collision-free poses.

    During forward/down motion the arms stay outside the proved 22.0 mm
    assembled envelope. Only the central bar needs a 3-D sweep. After lowering,
    the whole cover's lateral swept box must clear the installed bracket and
    BOTH adapters. These bounding solids are conservative supersets.
    """
    cover = step('cover')
    bar = cover.common(Part.makeBox(22.58, 100, 100, V(-11.29,-50,-50)))
    p,_ = mesh_of(bar); blo, bhi = p.min(0), p.max(0)
    blo[0], bhi[0] = -11.3, 11.3
    p,_ = mesh_of(cover); clo, chi = p.min(0), p.max(0)
    obstacles = {'bracket': step('shelf-bracket'), 'top_adapter': step('shelf-adapter-top'),
                 'bottom_adapter': step('shelf-adapter-bottom').copy()}
    obstacles['bottom_adapter'].translate(V(0,0,-SB.SPACING))
    def sweep(lo, hi, start, end):
        a, b = np.array(start), np.array(end)
        low, high = lo+np.minimum(a,b), hi+np.maximum(a,b)
        return Part.makeBox(*map(float, high-low), V(*low))
    def volumes(box):
        result = {}
        for name, body in obstacles.items():
            result[name] = abs(body.common(box).Volume) if body.BoundBox.intersect(box.BoundBox) else 0.
        return result
    legs = {
        'top_forward_4': sweep(blo,bhi,(0,0,0),(0,4,0)),
        'top_down_35': sweep(blo,bhi,(0,4,0),(0,4,-35)),
        'top_sideways_60': sweep(clo,chi,(0,4,-35),(60,4,-35)),
        'bottom_forward_170': sweep(blo,bhi,(0,0,-SB.SPACING),(0,170,-SB.SPACING)),
    }
    measured = {name: volumes(box) for name,box in legs.items()}
    removed = cover.copy(); removed.translate(V(0,56,0))
    bad = abs(removed.common(step('shelf-bracket')).Volume)
    plugs_clear = clo[1]+4 >= 23+.49
    ok = max(v for leg in measured.values() for v in leg.values()) < 1e-5 and bad > .1 and plugs_clear
    return ok, dict(swept_intersection_mm3=measured, plugs_clear_after_4_mm=bool(plugs_clear),
        top='pull 4 mm forward, lower 35 mm through open back, then move 60 mm sideways; reverse to fit',
        bottom='pull at least 4 mm forward to release plugs, then continue straight forward',
        top_straight_56_mm_collision_mm3=bad, top_straight_removal_rejected=bad>.1,
        sources=['cover.step','shelf-bracket.step','shelf-adapter-top.step','shelf-adapter-bottom.step'])


@gate('tool_access')
def g_tools():
    def corridors(f):
        out = {}
        for s, dep in SB.SEAT_DEPTH.items():
            col = (np.abs(SB.UU - s) <= 4.0) & (SB.VV < SB.BR_H - dep - 0.3) & (f < 0)
            below = SB.VV[col]
            out[str(s)] = round(float(SB.BR_H - dep - below.max()), 1) if below.size else 'open to air'
        return out

    def corr_ok(c):
        return (c[str(SB.SCREWS[0])] == 'open to air' or c[str(SB.SCREWS[0])] >= 100) and \
            c[str(SB.SCREWS[1])] == 'open to air'
    f = saved_field()
    c = corridors(f)
    eng = {str(s): SB.WOOD_SCREWS[s][1] - dep for s, dep in SB.SEAT_DEPTH.items()}
    key = SB.lkey_sweep(f)
    ok = corr_ok(c) and all(SB.SHELF_MIN - 4 >= e >= 10 for e in eng.values()) and \
        key['side_right_0_60'] and key['side_left_120_180']
    obstruction = Part.makeBox(SB.T, 12, 10, V(-SB.T/2, SB.PLATE_FRONT_Y+SB.SCREWS[0]-6, 90-SB.V_TOP))
    bad = Part.makeCompound([step('shelf-bracket'), obstruction])
    md = raw_stl(write_stl(bad, 'blocked-driver'))
    fb = SB.sdf_from_binary(shapely.contains_xy(saved_region(3, md), SB.UU, SB.VV))
    cb = corridors(fb)
    neg = not corr_ok(cb) and not key['forward_60_120']        # and the forward key stroke is the known fail
    return ok and neg, dict(straight_driver_drop_mm=c, wood_engagement_mm=eng, lkey_side_right_0_60=key['side_right_0_60'],
                            lkey_side_left_120_180=key['side_left_120_180'],
                            lkey_forward_60_120_hits=not key['forward_60_120'], blocked_variant=cb,
                            blocked_fails=not corr_ok(cb))


# ------------------------------------------------------------------ printability
def down_area(path, bed_tol=0.05):
    """area of facets facing down steeper than 45 deg (flanks at exactly 45 pass), off the bed"""
    m = Mesh.Mesh(str(path))
    pts, fac = m.Topology
    P = np.array([[p.x, p.y, p.z] for p in pts]); T_ = P[np.array(fac)]
    n = np.cross(T_[:, 1] - T_[:, 0], T_[:, 2] - T_[:, 0])
    a = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(2 * a, 1e-15)
    bad = (nz < -DOWN_NZ) & (T_[:, :, 2].mean(1) > P[:, 2].min() + bed_tol)
    return float(a[bad].sum())


def apex(rho, L):
    return rho * math.pi / 2 * L * 1.15                                 # the rounded apex of a 45 deg teardrop


@gate('support_free')
def g_support():
    bore_allow = sum(apex(SB.ROOF_R, dep + 1) for dep in SB.SEAT_DEPTH.values())
    b = down_area(PRINT / 'shelf-bracket.stl')
    hj = step('hook-j'); pose = hj.copy(); pose.translate(V(0, 0, -pose.BoundBox.ZMin))
    hj_allow = down_area(write_stl(pose, 'hj'))
    hole = apex(0.5, 2 * SB.CHEEK_T) + apex(0.8, SB.HEAD_DEPTH)          # per M3 hole: two cheeks + the head recess
    ad_allow = hj_allow + len(SB.PIN_DZ) * hole + 1.0
    cp_allow = len(SB.FORK_GAP_COUPON) * hole + len(SB.NUT_GRIP_COUPON) * apex(0.5, SB.CHEEK_T) + 1.0
    a = {w: down_area(PRINT / f'shelf-adapter-{w}.stl') for w in ('top', 'bottom')}
    c = down_area(PRINT / 'shelf-fork-coupon.stl')
    ok = b <= bore_allow and all(v <= ad_allow for v in a.values()) and c <= cp_allow
    # broken: the bracket with round (no teardrop) bores
    br = step('shelf-bracket').copy()
    for s, dep in SB.SEAT_DEPTH.items():
        br = br.cut(Part.makeCylinder(SB.BORE_R + 0.4, dep + 1, V(0, SB.PLATE_FRONT_Y + s, SB.BR_H - dep - 0.5 - SB.V_TOP),
                                      V(0, 0, 1)))
    br.transformShape(A.Matrix(0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 1))                 # clamp -> print (w up)
    rb = down_area(write_stl(br, 'round'))
    neg = rb > bore_allow
    return ok and neg, dict(bracket_down_mm2=round(b, 1), bracket_allow=round(bore_allow, 1),
                            adapter_down_mm2={k: round(v, 1) for k, v in a.items()}, adapter_allow=round(ad_allow, 1),
                            hook_j_own_bridges_mm2=round(hj_allow, 1), coupon_down_mm2=round(c, 1),
                            coupon_allow=round(cp_allow, 1), round_bore_variant_mm2=round(rb, 1), round_bore_fails=neg)


# ------------------------------------------------------------------ members and ligaments
def _disk(r):
    n = int(round(r / SB.RES)); yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    return xx ** 2 + yy ** 2 <= n ** 2


@gate('member_width')
def g_width():
    def width(f):
        B = f < 0

        def worst(r):                                                    # biggest connected strip a disc cannot reach:
            lost = B & ~nd.binary_opening(B, _disk(r))                   # corner slivers are tiny, a thin member is long
            lab, n = nd.label(lost)
            return float(np.max(nd.sum(lost, lab, range(1, n + 1))) * SB.RES ** 2) if n else 0.0
        lost5, lost55 = worst(2.5), worst(2.75)
        holes, nh = nd.label(~B); opens = []
        for k in range(1, nh + 1):
            hk = holes == k
            if not hk[0, 0] and hk.sum() * SB.RES ** 2 > 20:              # windows, not the Ø3.3 pins
                opens.append(float((nd.distance_transform_edt(hk) * SB.RES).max() * 2))
        return lost5, lost55, opens
    f = saved_field(holes=False)
    l5, l55, op = width(f)
    ok = l5 <= 1.5 and l55 <= 2.0 and min(op) >= 8.0
    tie = Part.makeBox(SB.T, 50, 3.5, V(-SB.T/2, SB.PLATE_FRONT_Y+50, 123.25-SB.V_TOP))
    md = raw_stl(write_stl(step('shelf-bracket').fuse(tie), 'thin-tie'))
    g = saved_region(3, md)
    g = Polygon(g.exterior, [r.coords for r in g.interiors if Polygon(r).area > 20])
    bl5, _, _ = width(SB.sdf_from_binary(shapely.contains_xy(g, SB.UU, SB.VV)))
    neg = bl5 > 1.5
    return ok and neg, dict(worst_strip_disc5_mm2=l5, worst_strip_disc55_mm2=l55, openings_mm=[round(o, 1) for o in op],
                            thin_tie_variant_strip_mm2=round(bl5, 1), thin_variant_fails=neg)


def ligaments(ad, gap, ct):
    """material round the fork's holes, measured on the solid's sections: from the head recess (-x cheek, 1 mm under
    its face), the M3 hole (cheek middle) and the nut pocket (+x cheek, 1 mm into it) to the part's edge; and the
    skins through the thickness behind the head and behind the nut"""
    x_in, x_out = gap / 2, gap / 2 + ct
    out = {}
    for name, x, r in (('head', -(x_out - 1.0), SB.HEAD_D / 2), ('hole', x_in + ct / 2, SB.M3_CLEAR / 2),
                       ('nut', x_in + 1.0, None)):
        g = section(ad, 0, x)
        if g.is_empty:
            return False, dict(edge={}, skins={}, missing_section=name)
        outer = Polygon(max(rings_of(g), key=lambda q: Polygon(q).area))
        worst = 9e9
        for dz in SB.PIN_DZ:
            c = Point(Y_PIN, dz)
            feat = c.buffer(r) if r else outer.intersection(c.buffer(4.2)).difference(g)   # the pocket's hole
            worst = min(worst, outer.exterior.distance(feat))
        out[name] = round(float(worst), 2)
    skins = {}
    for dz in SB.PIN_DZ:                                 # on the bolt row: rays along x just off the hole
        g = section(ad, 2, dz)
        rh = runs_along(g, (-x_out - 1, Y_PIN + 2.9), (0.0, Y_PIN + 2.9))   # inside the Ø6 recess, outside the Ø3.3
        rn = runs_along(g, (x_out + 1, Y_PIN + 2.0), (0.0, Y_PIN + 2.0))     # inside the nut pocket's flats
        skins[str(dz)] = dict(head=round(rh[0][1] - rh[0][0], 2) if rh else 0.0,
                              nut=round(rn[0][1] - rn[0][0], 2) if rn else 0.0)
    skin_min = min(min(v.values()) for v in skins.values())
    # The requested 5.0 cheek / 3.1 recess leaves 1.9 mm. Allow 0.01 mm
    # measurement tolerance; the separate cheek-bearing check still limits 6 MPa.
    return min(out.values()) >= 2.5 and skin_min >= 1.89, dict(edge=out, skins=skins)


@gate('adapter_ligaments')
def g_ligaments():
    res, ok = {}, True
    for which in ('top', 'bottom'):
        k, info = ligaments(smesh(f'shelf-adapter-{which}'), SB.FORK_GAP, SB.CHEEK_T)
        ok &= k; res[which] = info
    # the outer 2.3 mm of the head cheek gone. The cutter starts 1 mm outside the cheek and ends off the R2 round's
    # seam (x_out - 2): a cutter face on the cheek face or on that seam makes OCC's cut a silent no-op
    bad = step('shelf-adapter-top').cut(Part.makeBox(3.3, 100, 100, V(-X_OUT - 1, 0, -50)))
    assert step('shelf-adapter-top').Volume - bad.Volume > 1000, 'thin-cheek cut did not remove the cheek'
    path = write_stl(bad, 'thin-cheek')
    points, faces = Mesh.Mesh(str(path)).Topology
    md = np.array([[p.x, p.y, p.z] for p in points]), np.asarray(faces)
    tok, tinfo = ligaments(md, SB.FORK_GAP, SB.CHEEK_T)
    return ok and not tok, dict(**res, thin_cheek_skins=tinfo['skins'], thin_cheek_fails=not tok)


@gate('adapter_rounds_and_foot')
def g_adapter_rounds():
    result, ok = {}, True
    for which in ('top','bottom'):
        radii, plate_samples = [], 0
        for face in step(f'shelf-adapter-{which}').Faces:
            surface = face.Surface
            if not isinstance(surface, Part.BSplineSurface) or surface.UDegree != 3 or surface.VDegree != 2: continue
            ua,ub,va,vb = surface.bounds()
            for u in np.linspace(ua,ub,400):
                p0,p1 = surface.value(u,va),surface.value(u,vb)
                if abs(p1.x-X_OUT)>.01 or p0.y<SB.PLATE_FRONT_Y or p0.z<SB.Z0+3.2: continue
                radii.append(p1.x-p0.x)
                plate_samples += int(p0.y<SB.PLATE_FRONT_Y+1)
        assert radii and plate_samples, 'Round must continue to the plate'
        error = max(abs(r-SB.CHEEK_ROUND) for r in radii)
        md = smesh(f'shelf-adapter-{which}')
        feet = []
        for height in (.05,.5):
            region = section(md,2,SB.Z0+height)
            runs = runs_along(region,(0,SB.PLATE_FRONT_Y+4),(20,SB.PLATE_FRONT_Y+4))
            feet.append(runs[-1][1])
        foot_error = abs(feet[0]-(X_OUT-SB.CHEEK_BED_CHAMFER+.05))
        rail = section(md,0,X_IN+.6)
        heights=[]
        for u in (6,10,15,18,20,22,24):
            runs=runs_along(rail,(SB.PLATE_FRONT_Y+u,-20),(SB.PLATE_FRONT_Y+u,30))
            heights.append(runs[-1][1]-20 if runs else -99)
        flat = max(heights)-min(heights) if which=='top' else 0.
        ok &= error<.02 and foot_error<.025 and abs(feet[1]-X_OUT)<.025 and flat<.03
        result[which]=dict(round_radius_range=[min(radii),max(radii)], plate_samples=plate_samples,
            foot_outer_x_at_z005_z05=feet, foot_chamfer_mm=SB.CHEEK_BED_CHAMFER,
            top_rail_height_range=[min(heights),max(heights)] if which=='top' else None)
    return ok,result


# ------------------------------------------------------------------ strength and stiffness
def stress_ok(r):
    return r['spread']['peak'] <= 6.0 and r['front_edge']['peak'] <= 6.0 and r['front_edge']['front_drop'] <= 0.5


@gate('stress_5kg')
def g_stress():
    r = SB.fe2d(saved_field(), tmap=saved_thickness())
    keep = ('peak', 'at', 'in_bore', 'peak_off_bore', 'bore_peak_all_kt', 'front_drop')
    return stress_ok(r), dict(spread={k: r['spread'][k] for k in keep},
                              front_edge={k: r['front_edge'][k] for k in keep}, bore_kt=r['bore_kt'],
                              source='shelf-bracket.stl', thickness_sections=48)


@gate('cheek_stress')
def g_cheek():
    c = SB.cheek_stress()
    b = SB.cheek_stress(ct=3.6)                                          # broken: 3.6 mm cheeks
    neg = b['peak'] > 6.0
    return c['peak'] <= 6.0 and neg, dict(**{k: round(v, 2) for k, v in c.items()}, thin_cheek_peak=round(b['peak'], 2),
                                          thin_fails=neg)


@gate('saved_weak_seats')
def g_weak_seats():
    old = {SB.SCREWS[0]: 14.5, SB.SCREWS[1]: 13.0}
    bad = step('shelf-bracket').copy()
    for screw, depth in old.items():
        v0 = SB.BR_H - SB.SEAT_DEPTH[screw] - 1
        cutter = Part.makeBox(SB.T+2, 2*SB.SEAT_HALF, SB.BR_H-depth-v0,
                              V(-SB.T/2-1, SB.PLATE_FRONT_Y+screw-SB.SEAT_HALF, v0-SB.V_TOP))
        bad = bad.cut(cutter)
    md = raw_stl(write_stl(bad, 'weak-seats'))
    f = SB.sdf_from_binary(shapely.contains_xy(saved_region(3, md), SB.UU, SB.VV))
    tm = sum(shapely.contains_xy(saved_region(w, md), SB.UU, SB.VV)
             for w in np.arange(.125, SB.T, .25))*.25
    r = SB.fe2d(f, seat_depth=old, tmap=tm)
    return not stress_ok(r), dict(saved_mutation='weak-seats.stl', rejected=not stress_ok(r),
        spread_MPa=r['spread']['peak'], front_edge_MPa=r['front_edge']['peak'])


def side_ok(s):
    return s['front'] <= 3.5 and s['vm_max'] <= 6.0


@gate('sideways_10N')
def g_side():
    s = SB.sideways(saved_field(), material=material)
    thin = SB.sideways(saved_field(), material=material, t=8.0)
    return side_ok(s) and not side_ok(thin), dict(front_mm=s['front'], vm_max=s['vm_max'], vm999=s['vm999'],
                t8_front_mm=thin['front'], t8_vm_max=thin['vm_max'], t8_fails=not side_ok(thin),
                source='shelf-bracket.stl', screw_bores='voids in the w=5 and w=7 mm layers; remaining four layers retain material')


# ------------------------------------------------------------------ hardware (measured on the adapters)
def fork_stack(ad):
    """along each bolt row, on the solid's section through the bolt axis: the head recess bottom, the nut pocket
    bottom and the blind end (printed frame, x)"""
    res = []
    for dz in SB.PIN_DZ:
        g = section(ad, 2, dz)
        axis = runs_along(g, (-20.0, Y_PIN), (20.0, Y_PIN))               # material on the hole axis
        rec = runs_along(g, (-20.0, Y_PIN + 2.9), (20.0, Y_PIN + 2.9))     # inside the recess, outside the hole
        nut = runs_along(g, (-20.0, Y_PIN + 2.0), (20.0, Y_PIN + 2.0))     # inside the pocket's flats
        res.append(dict(recess_bottom=rec[0][0] - 20.0 if rec else None,
                        pocket_bottom=min((a - 20.0 for a, b in nut if a > 20.0), default=None),
                        blind_end=axis[0][0] - 20.0 if axis else None))
    return res


def bolt_ok(stack, L, gap=SB.FORK_GAP):
    """a DIN 912 M3 x L as assembled (each cheek sprung out by (T - gap) / 2 onto the 12 mm lug): the head fully in
    its recess, the nut pulled onto the lug face inside its pocket, the bolt through the nut by >= 0.5 and short of the
    blind end by >= 0.2"""
    spring = (SB.T - gap) / 2
    rows, ok = [], True
    for r in stack:
        if None in r.values():
            return False, dict(stack=stack)
        seat = r['recess_bottom'] - spring
        tip = seat + L
        nut_far = SB.T / 2 + SB.NUT_M
        blind = r['blind_end'] + spring
        recess_depth = r['recess_bottom'] + (gap / 2 + SB.CHEEK_T)
        pocket_depth = r['pocket_bottom'] - gap / 2
        ok &= tip >= nut_far + 0.5 and tip <= blind - 0.2 and recess_depth >= 3.0 + 0.1 - 1e-5 and \
            pocket_depth >= SB.NUT_M + 0.1
        rows.append(dict(tip=round(tip, 2), nut_far=round(nut_far, 2), blind=round(blind, 2),
                         recess_depth=round(recess_depth, 2), pocket_depth=round(pocket_depth, 2)))
    return ok, dict(rows=rows)


NUT_GRIP_PICK = 0.15                       # notch 1 of shelf-fork-coupon (0.15 mm/side on flats)


def pocket_grip(ad):
    """the hidden nut pockets' grip a side, measured on the solid: the pocket's width across the flats (along y at
    the bolt height, 1 mm into the +x cheek past its inner face) against the ISO 4032 nut's 5.5"""
    g = section(ad, 0, X_IN + 1.0)
    grips = []
    for dz in SB.PIN_DZ:
        r = runs_along(g, (Y_PIN - 6.0, dz), (Y_PIN + 6.0, dz))
        gap = [b - a for (_, a), (b, _) in zip(r[:-1], r[1:]) if a < 6.0 < b]
        grips.append(round((SB.NUT_AF - gap[0]) / 2, 3) if len(gap) == 1 else None)
    return grips


def grip_ok(grips):
    return all(g is not None and abs(g - NUT_GRIP_PICK) < 0.02 for g in grips)


@gate('hardware')
def g_hardware():
    out, ok = {}, abs(SB.NUT_GRIP - NUT_GRIP_PICK) < 1e-9
    for which in ('top', 'bottom'):
        md = smesh(f'shelf-adapter-{which}')
        k, info = bolt_ok(fork_stack(md), SB.BOLT_LENGTH)
        grips = pocket_grip(md)
        ok &= k and grip_ok(grips); out[which] = dict(**info, nut_grip_a_side=grips)
    st = fork_stack(smesh('shelf-adapter-top'))
    k16, _ = bolt_ok(st, 16.0)                                           # broken: M3 x 16 does not pass the nut
    k25, _ = bolt_ok(st, 25.0)                                           # broken: M3 x 25 bottoms in the blind hole
    bad_grips = pocket_grip(mesh_of(SB.adapter_solid('top', saved_field(), grip=0.35)[0]))
    bad_grip_fails = not grip_ok(bad_grips)                              # broken: 0.35 mm pocket grip
    neg = not k16 and not k25 and bad_grip_fails
    return ok and neg, dict(bolt=SB.BOLT, **out, nut_grip=SB.NUT_GRIP, nut_grip_pick=NUT_GRIP_PICK,
                            m3x16_fails=not k16, m3x25_fails=not k25, tight_pocket_grip=bad_grips,
                            tight_pocket_fails=bad_grip_fails, wood=[v[0] for v in SB.WOOD_SCREWS.values()])


# ------------------------------------------------------------------ coupon (fit rules)
def series_ok(series, prod, per_side):
    """a coupon series: steps >= 0.2 a side, a span >= 0.8 a side, ordered loose -> tight, and the production value
    in the looser half"""
    s = [per_side(x) for x in series]
    i = list(series).index(prod)
    return bool(np.all(np.diff(s) >= 0.2 - 1e-9) and s[-1] - s[0] >= 0.8 - 1e-9 and i < len(series) / 2), \
        dict(per_side=[round(x, 2) for x in s], production_index=i)


@gate('coupon')
def g_coupon():
    fk, finfo = series_ok(SB.FORK_GAP_COUPON, SB.FORK_GAP, lambda g: (SB.T - g) / 2)
    nk, ninfo = series_ok(SB.NUT_GRIP_COUPON, SB.NUT_GRIP, lambda g: g)
    solids = sorted(step('shelf-fork-coupon').Solids, key=lambda s: s.BoundBox.XMin)
    gaps = []
    for s in solids[:len(SB.FORK_GAP_COUPON)]:                          # the forks: measured gap between the cheeks
        r = runs_along(section(mesh_of(s), 2, 10.0), (s.BoundBox.XMin - 1, 2.0), (s.BoundBox.XMax + 1, 2.0))
        gaps.append(round(r[1][0] - r[0][1], 3) if len(r) == 2 else None)
    strip = solids[len(SB.FORK_GAP_COUPON)]
    g = section(mesh_of(strip), 0, strip.BoundBox.XMax - 1.0)            # 1 mm into the nut pockets
    af = []
    for i in range(len(SB.NUT_GRIP_COUPON)):
        y = 8 + i * 12.0
        r = runs_along(g, (y - 6, 8.0), (y + 6, 8.0))
        af.append(round(r[1][0] - r[0][1], 3) if len(r) == 2 else None)
    want_af = [SB.NUT_AF - 2 * x for x in SB.NUT_GRIP_COUPON]
    meas = len(solids) == 7 and \
        all(a is not None and abs(a - b) < 0.02 for a, b in zip(gaps, SB.FORK_GAP_COUPON)) and \
        all(a is not None and abs(a - b) < 0.02 for a, b in zip(af, want_af)) and \
        abs(strip.BoundBox.YLength - (12.0 * len(SB.NUT_GRIP_COUPON) + 4)) < 0.02
    bk, binfo = series_ok((0.05, 0.15, 0.25, 0.35), 0.15, lambda g: g)  # broken: step < 0.2, span < 0.8
    neg = not bk
    return fk and nk and meas and neg, dict(fork_series=finfo, nut_series=ninfo, measured_gaps=gaps,
                                            measured_nut_af=af, solids=len(solids), narrow_nut_series=binfo,
                                            narrow_series_fails=neg)


PER_RUN = re.compile(r'(^|_)seconds$')


def recorded(x):
    """A report without its per-run fields (every key that holds a time in seconds, at any depth)."""
    if isinstance(x, dict):
        return {k: recorded(v) for k, v in x.items() if not (isinstance(k, str) and PER_RUN.search(k))}
    if isinstance(x, (list, tuple)):
        return [recorded(v) for v in x]
    return x


def write_record(path, report, ok, runs):
    """The whole report (timings too) goes to `runs`; the committed record at `path` gets it without its timings, only
    from a passing run, and only when it differs as data (key order and number formatting never rewrite it)."""
    dump = lambda x: json.dumps(x, indent=1, default=float) + '\n'  # noqa: E731
    runs.parent.mkdir(parents=True, exist_ok=True)
    runs.write_text(dump(report))
    if not ok:
        return 'kept (the run failed)'
    try:
        old = json.loads(path.read_text())
    except (OSError, ValueError):
        old = None
    new = json.loads(dump(recorded(report)))
    if old == new:
        return 'unchanged'
    path.write_text(dump(recorded(report)))
    return 'written' if old is None else 'updated'


def record_selftest():
    """write_record's negatives: timings, key order or formatting alone leave the record; a failed run leaves it; a real
    change rewrites it; the run's report keeps its timings."""
    with tempfile.TemporaryDirectory() as t:
        rec, runs = Path(t) / 'x-checks.json', Path(t) / 'runs' / 'x-checks.json'
        base = dict(seconds=12.3, gates={'a': dict(ok=True, seconds=1.0, area=1.5, by={28.0: 1, 138.0: 2})})
        assert write_record(rec, base, True, runs) == 'written' and 'seconds' not in rec.read_text(), 'the record holds a timing'
        assert json.loads(runs.read_text())['seconds'] == 12.3, "the run's report lost its timing"
        before = rec.read_bytes()
        slower = dict(gates={'a': dict(area=1.50, by={28.0: 1, 138.0: 2}, ok=True, seconds=9.0)}, seconds=99.9)
        assert write_record(rec, slower, True, runs) == 'unchanged' and rec.read_bytes() == before, 'timings or key order rewrote it'
        assert write_record(rec, dict(base, gates={'a': dict(ok=False, area=1.5)}), False, runs) == 'kept (the run failed)' \
            and rec.read_bytes() == before, 'a failed run rewrote it'
        assert write_record(rec, dict(base, gates={'a': dict(ok=True, area=1.6)}), True, runs) == 'updated' \
            and '1.6' in rec.read_text(), 'a real change was not recorded'


if __name__ == '__main__':
    try:
        for g in (g_outputs, g_continuity, g_fairness, g_outer_fair, g_envelope, g_rounds, g_tangency, g_surface,
                  g_notch, g_bulge, g_kink, g_moved, g_lead_bulge, g_bed_bulge, g_interface, g_cover, g_cover_motion, g_tools, g_support, g_width,
                  g_ligaments, g_adapter_rounds, g_top_surface, g_bottom_surface, g_stress, g_weak_seats, g_cheek, g_side, g_hardware, g_coupon):
            g()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    total = time.time() - T_ALL
    slow = [k for k, r in RESULTS.items() if r['seconds'] > 20]
    ok = all(r['ok'] for r in RESULTS.values()) and not slow and total <= 120
    record_selftest()
    how = write_record(CAD / 'shelf-bracket-checks.json', dict(ok=ok, seconds=round(total, 1), slow_gates=slow,
                       gates=RESULTS), ok, ROOT / 'out/records/shelf-bracket-checks.json')
    print(f'record shelf-bracket/cad/shelf-bracket-checks.json: {how}; this run in full: out/records/shelf-bracket-checks.json')
    print(f"{'ALL PASS' if ok else 'FAILED'} in {total:.1f} s" + (f'  (over 20 s: {slow})' if slow else ''))
    sys.exit(0 if ok else 1)

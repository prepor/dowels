"""Reopen and audit the saved WALL-CLAMP model and its print meshes (the band family, M4, and the nut-pocket coupon).

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/wall_clamp_check.py [--full]

Every gate measures the built geometry (cad/wall-clamp/wall-clamp.FCStd and the
print-pose STLs). Every gate also runs a NEGATIVE variant, a deliberately wrong
input that must fail the same gate; a gate whose negative passes is a FAIL.
Writes cad/wall-clamp/checks.json (with the retired gates listed) and exits
non-zero on any FAIL. Digital geometry only: unprinted, untested, no load
rating; the rod hangs on clamp friction, which no gate here can rate. The round
family (then option B) and the M3 versions were dropped on 2026-10-29: the printables
gate proves their files are gone.

--full also runs the dense 0.5 mm section sweep of the front's slide-on path (the
reference) where the default decides on the solids, and fails if they disagree.
"""
import hashlib
import itertools
import json
import math
import subprocess
import sys
import time
import traceback
T0 = time.time()
FULL = '--full' in sys.argv[1:]
from functools import reduce
from pathlib import Path

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import MeshPart  # noqa: E402
import numpy as np  # noqa: E402
from shapely.affinity import translate as shift_poly  # noqa: E402
from shapely.geometry import LineString, Point, Polygon, box as rect  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import wall_clamp as W  # noqa: E402
import nut_pocket as NP  # noqa: E402
from params import (PITCH, PLUG_L, SCREW_D, SCREW_HEAD_D_SPEC, SCREW_HEAD_K, SCREW_THREAD_D_RANGE,  # noqa: E402
                    ROD_D_RANGE, ROD_MIN, ROD_MAX, TOP_PLACEMENT_TOL, PRINT_SIZE_ERR, WALL_HOLE_DEPTH)

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/wall-clamp'
V = A.Vector
EPS = 1e-4                     # mm³: below this an overlap is a contact, not an interference
manifest = json.loads((CAD / 'manifest.json').read_text())
assert manifest['build_source_sha256'] == hashlib.sha256((ROOT / 'scripts/wall_clamp.py').read_bytes()).hexdigest(), \
    'Stale build: run scripts/wall_clamp.py first'
assert manifest['params_sha256'] == hashlib.sha256((ROOT / 'scripts/params.py').read_bytes()).hexdigest(), \
    'Stale build: params.py changed, run scripts/wall_clamp.py first'
assert manifest['nut_pocket_sha256'] == hashlib.sha256((ROOT / 'scripts/nut_pocket.py').read_bytes()).hexdigest(), \
    'Stale build: nut_pocket.py changed, run scripts/wall_clamp.py first'
doc = A.openDocument(str(CAD / 'wall-clamp.FCStd'))
doc.recompute()
PARTS = manifest['parts']
parts = {code: doc.getObject(rec['object']).Shape for code, rec in PARTS.items()}
metal = {code: doc.getObject(rec['object']).Shape for code, rec in manifest['hardware'].items()}
print(f'load ({time.time() - T0:.1f} s)', flush=True)
refs = manifest['references']
KIT = manifest['kits']
FAM = manifest['families']
WALL_Y = W.WALL_Y
SUPPORTS = [c for c, r in PARTS.items() if r['family']['kind'] == 'support']
COUPON = W.COUPON
POCKETED = SUPPORTS + [COUPON]          # every part with nut pockets (and their stepped roofs)
AGREED_ROOF_FROM_WALL = {'M4': 9.1}     # the nut's bearing datum (agreement fix 2)
# Named clamp datums (global z of the clamp centres). 2026-10-28: no seat, three identical supports, the rod ends 6 mm
# past both end bands nominally.
AGREED_ROWS = {'band': dict(bottom=20., middle=750., top=1480.)}
BRIDGE_SPAN_MAX = 7.21
CANTILEVER_MAX = 1.0           # a roof piece anchored on one side only may reach at most this far from its anchor
results = {}


def obj(name):
    return doc.getObject(name).Shape


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def volume(a, b):
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.
    return max(0., a.common(b).Volume)


def moved(shape, xyz):
    s = shape.copy(); s.translate(V(*xyz)); return s


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def pose(shape, rotation, translation=(0, 0, 0)):
    s = shape.copy()
    for axis, angle in zip((V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), rotation):
        if angle:
            s.rotate(V(), axis, angle)
    s.translate(V(*translation))
    return s


def unpose(p, rotation, translation):
    p = V(*p) - V(*translation)
    for axis, angle in reversed(list(zip((V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), rotation))):
        if angle:
            p = A.Rotation(axis, -angle).multVec(p)
    return p


def code_of(family, kind, kit='M4'):
    return FAM[family][kind]


def kit_of(code):
    return PARTS[code]['family']['kit']


def nut_refs(code):
    return refs[PARTS[code]['family']['nut'] + '_nut']


def pockets_of(code):
    """[(bolt x, nut refs, declared grip)] of every nut pocket of a part (both support bolts; one per coupon specimen)."""
    if code == COUPON:
        return [(r['x'], refs[r['name'] + '_nut'], r['grip']) for r in refs['coupon']]
    n = nut_refs(code)
    return [(x, n, n['grip']) for x in n['xs']]


def body_refs(code):
    return refs[PARTS[code]['family']['refs']]


class ReferenceMismatch(Exception):
    """A --full reference disagrees with the default result. Not an AssertionError: it fails its gate wherever it is
    raised, and never counts as a negative variant's expected rejection."""


def gate(positive, negative=None, negative_label=''):
    """One gate's record: the positive must pass, the negative must fail with an AssertionError (a rejection)."""
    rec = {}
    try:
        rec.update(status='PASS', evidence=positive())
    except ReferenceMismatch as exc:
        rec.update(status='FAIL', error='reference mismatch: ' + str(exc)[:2000])
    except AssertionError as exc:
        rec.update(status='FAIL', error=str(exc)[:2000])
    except Exception as exc:  # noqa: BLE001 -- a crashed gate is a failed gate
        rec.update(status='FAIL', error='gate crashed: ' + repr(exc), traceback=traceback.format_exc())
    if negative is not None:
        try:
            negative()
            rec['negative'] = dict(variant=negative_label, failed_as_required=False)
            rec['status'] = 'FAIL'; rec.setdefault('error', 'negative variant passed: the gate cannot fail')
        except ReferenceMismatch as exc:
            rec['negative'] = dict(variant=negative_label, failed_as_required=False, mismatch=str(exc)[:600])
            rec['status'] = 'FAIL'; rec.setdefault('error', 'reference mismatch in the negative variant: ' + str(exc)[:600])
        except AssertionError as exc:
            rec['negative'] = dict(variant=negative_label, failed_as_required=True, message=str(exc)[:600])
        except Exception as exc:  # noqa: BLE001
            rec['negative'] = dict(variant=negative_label, failed_as_required=False, crashed=repr(exc))
            rec['status'] = 'FAIL'; rec.setdefault('error', 'negative variant crashed instead of failing the gate')
    return rec


def run(name, positive, negative=None, negative_label=''):
    t = time.time()
    rec = gate(positive, negative, negative_label)
    rec['seconds'] = round(time.time() - t, 1)
    results[name] = rec
    print(rec['status'], name, f"({rec['seconds']:.1f} s)", rec.get('error', '') if rec['status'] == 'FAIL' else '',
          ('(negative fails: ' + rec['negative']['message'][:110] + ')') if rec.get('negative', {}).get('failed_as_required') else '',
          flush=True)


# ------------------------------------------------------------------ section helpers
def region(shape, normal, d, proj, allow_empty=False):
    """Planar section as a shapely region, even-odd filled (holes stay holes)."""
    polys = [Polygon([proj(p) for p in w.discretize(Deflection=.002)]).buffer(0) for w in shape.slice(normal, d)]
    polys = [q for q in polys if q.area > 1e-9]
    if not polys and allow_empty:
        return Polygon()
    require(polys, ('empty section', d))
    return reduce(lambda a, b: a.symmetric_difference(b), polys)


def components(geom):
    return [geom] if geom.geom_type == 'Polygon' else [g for g in geom.geoms if g.geom_type == 'Polygon']


def components_line(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == 'LineString':
        return [geom]
    return [g for g in getattr(geom, 'geoms', []) if g.geom_type == 'LineString']


def z_region(shape, z, allow_empty=False):
    return region(shape, V(0, 0, 1), z, lambda p: (p.x, p.y), allow_empty)


def outline_band(shape, y, xmin):
    """The outer outline at one y, holes filled, clipped to |x| >= xmin (clear of the bore slot and the mouth)."""
    reg = unary_union([Polygon(c.exterior) for c in components(region(shape, V(0, 1, 0), y, lambda p: (p.x, p.z)))])
    return reg.intersection(unary_union([rect(xmin, -40, 40, 40), rect(-40, -40, -xmin, 40)]))


def swept_y(poly, length):
    """Exact 2D region covered by poly translated along +y from 0 to length."""
    items = [poly, shift_poly(poly, 0, length)]
    for c in components(poly):
        for ring in [c.exterior, *c.interiors]:
            pts = list(ring.coords)
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                q = Polygon([(x0, y0), (x1, y1), (x1, y1 + length), (x0, y0 + length)])
                if q.area > 1e-12:
                    items.append(q)
    return unary_union(items)


# ------------------------------------------------------------------ 0. solids, STLs, poses, STEP, retired parts
def step_difference(code):
    """Symmetric difference (mm³) of a part's STEP solids and its native solids, solid by solid."""
    step = Part.read(str(ROOT / PARTS[code]['step']))
    order = lambda s: (round(s.CenterOfMass.x, 3), round(s.CenterOfMass.y, 3), round(s.CenterOfMass.z, 3))  # noqa: E731
    return sum(a.cut(b).Volume + b.cut(a).Volume for a, b in zip(sorted(step.Solids, key=order),
                                                                  sorted(parts[code].Solids, key=order)))


def step_differences(codes, workers=4):
    """step_difference() of every code, in `workers` processes of this script (the same code on the same files)."""
    jobs = [codes[k::workers] for k in range(workers)]
    procs = [subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--step-worker', ','.join(job)],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for job in jobs if job]
    out = {}
    for p in procs:
        text = p.communicate()[0]
        line = [x for x in text.splitlines() if x.startswith('STEP-DIFFERENCES ')]
        require(p.returncode == 0 and line, ('STEP worker failed', text[-2000:]))
        out.update(json.loads(line[-1][len('STEP-DIFFERENCES '):]))
    return out


def printables(override=None):
    rows = {}
    differences = step_differences([c for c in PARTS if not override or c in override])   # the slow part
    for code, rec in PARTS.items():
        if override and code not in override:
            continue
        shape = parts[code]
        rotation = (override or {}).get(code, rec['print_rotation'])
        mesh = Mesh.Mesh(str(ROOT / rec['stl']))
        count = rec.get('solids', 1)
        require(shape.isValid() and len(shape.Solids) == count, (code, count, 'valid native solids'))
        require(mesh.isSolid() and not mesh.hasNonManifolds() and mesh.countComponents() == count, (code, 'closed manifold STL'))
        require(abs(mesh.BoundBox.ZMin) < 1e-5, (code, 'STL on the bed', mesh.BoundBox.ZMin))
        require(abs(abs(mesh.Volume) - shape.Volume) / shape.Volume < .005, (code, 'STL volume vs native'))
        posed = pose(shape, rotation, rec['print_translation']).optimalBoundingBox()
        mismatch = max(abs(getattr(posed, a) - getattr(mesh.BoundBox, a)) for a in ('XMin', 'XMax', 'YMin', 'YMax', 'ZMin', 'ZMax'))
        require(mismatch < .1, (code, 'STL is not in the declared print pose', mismatch))
        step = Part.read(str(ROOT / rec['step']))
        diff = differences[code]
        require(step.isValid() and len(step.Solids) == count and diff < 1e-3, (code, 'STEP round trip', diff))
        rows[code] = dict(volume_mm3=round(shape.Volume, 1), facets=mesh.CountFacets, print_rotation=rotation,
                          print_size_mm=rec['print_size_mm'], step_symmetric_difference_mm3=diff)
    if not override:
        for code in manifest['retired']['parts']:
            require(code not in PARTS and not (ROOT / f'cad/wall-clamp/{code}.step').exists()
                    and not (ROOT / f'print/wall-clamp/{code}.stl').exists(), ('retired part still exported', code))
        rows['retired_parts_absent'] = list(manifest['retired']['parts'])
    return rows


# ------------------------------------------------------------------ 1. support-free print poses
def zone(code, p):
    """Declared bridges only: the stepped nut-pocket roofs of the supports and the coupon (assembly coordinates)."""
    if code not in POCKETED:
        return None
    k = KIT['M4']
    reach = k['pocket_af'] / math.sqrt(3) + .05
    if any(abs(p.x - x) <= reach for x, _, _ in pockets_of(code)) and abs(p.z) <= reach:
        for j, h in enumerate((k['roof_y'], k['roof_y'] + W.BRIDGE_LAYER, k['roof_y'] + 2 * W.BRIDGE_LAYER)):
            if abs(p.y - h) < .01:
                return f'nut-pocket roof, bridge layer {j + 1}'
    return None


def audit_mesh(code, mesh, rotation, translation):
    points, triangles = mesh.Topology
    P = np.array([[p.x, p.y, p.z] for p in points]); T = np.array(triangles)
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    n = np.cross(b - a, c - a); twice = np.linalg.norm(n, axis=1)
    ok = twice > 1e-12
    n[ok] /= twice[ok, None]; area = twice / 2
    zmax = np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2])
    bed_area = float(area[(n[:, 2] < -.9999) & (zmax < 1e-4)].sum())
    slope_limit = -math.sin(math.radians(45.02))      # float32 STL noise on exact 45° planes, as accessories_check
    down = np.where(ok & (zmax > .15) & (n[:, 2] < slope_limit))[0]
    areas = dict(flat_declared=0., flat_undeclared=0., sloped_below_45=0.)
    zones, undeclared = {}, []
    for i in down:
        centre = (a[i] + b[i] + c[i]) / 3
        label = zone(code, unpose(centre, rotation, translation))
        projected = float(area[i] * abs(n[i, 2]))
        if n[i, 2] >= -.9999:
            areas['sloped_below_45'] += projected; undeclared.append(('slope', centre.round(2).tolist()))
        elif label is None:
            areas['flat_undeclared'] += projected; undeclared.append(('flat', centre.round(2).tolist()))
        else:
            areas['flat_declared'] += projected; zones[label] = zones.get(label, 0.) + projected
    # Vertex islands: a vertex off the bed that is a local minimum and has no up-facing facet under it
    # would print in mid air even if every facet passes the angle test.
    edges = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    edges = np.concatenate([edges, edges[:, ::-1]])
    lowest_neighbour = np.full(len(P), np.inf); np.minimum.at(lowest_neighbour, edges[:, 0], P[edges[:, 1], 2])
    top_normal = np.full(len(P), -np.inf)
    for k in range(3):
        np.maximum.at(top_normal, T[:, k], n[:, 2])
    islands = np.where((P[:, 2] > .15) & (lowest_neighbour >= P[:, 2] - 1e-4) & (top_normal <= .05))[0]
    stray = [P[i].round(3).tolist() for i in islands if zone(code, unpose(P[i], rotation, translation)) is None]
    return dict(areas=areas, zones=zones, undeclared=undeclared, stray_islands=stray, bed_area_mm2=bed_area, facets=len(T))


def support_free(override=None):
    rows = {}
    for code, rec in PARTS.items():
        if override and code not in override:
            continue
        if override:
            rotation = override[code]
            shape = pose(parts[code], rotation)
            bb = shape.optimalBoundingBox()
            translation = (-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)
            shape.translate(V(*translation))
            mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=.03, AngularDeflection=.1, Relative=False)
        else:
            rotation, translation = rec['print_rotation'], rec['print_translation']
            mesh = Mesh.Mesh(str(ROOT / rec['stl']))
        r = audit_mesh(code, mesh, rotation, translation)
        require(r['areas']['flat_undeclared'] < .01, (code, 'undeclared flat overhang mm²', r['areas']['flat_undeclared'], r['undeclared'][:6]))
        require(r['areas']['sloped_below_45'] < .01, (code, 'overhang below 45° mm²', r['areas']['sloped_below_45'], r['undeclared'][:6]))
        require(not r['stray_islands'], (code, 'vertex islands off the bed', r['stray_islands'][:6]))
        if code in POCKETED:
            require(len(r['zones']) == 3, (code, 'expected three stepped roof layers', r['zones']))
        else:
            require(not r['zones'], (code, 'declared bridges on a part that should have none'))
        r.pop('undeclared')
        r['print_rotation'] = rotation
        rows[code] = r
    return rows


# ------------------------------------------------------------------ 2. bridges measured anchor to anchor
def roof_reach(piece, below):
    """Largest distance from a point of the roof piece to the layer below (its cantilever reach), from above: the
    smallest r, to 0.0005 mm, with the piece wholly covered by `below` grown by r (closed-set coverage: an uncovered
    tip of any size fails it; a small uncovered area says nothing about how far it reaches). The grown region (64
    segments a quarter circle) lies inside the true offset, so the value is an upper bound."""
    if below.covers(piece):
        return 0.0
    x0, y0, x1, y1 = piece.bounds
    lo, hi = 0.0, below.distance(piece) + math.hypot(x1 - x0, y1 - y0) + 1.0
    while hi - lo > 5e-4:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if below.buffer(mid, 64).covers(piece) else (mid, hi)
    return hi


EDGE_ALONG = 1e-12      # mm: an edge whose ends differ less than this across the lines runs along them


def roof_direction(piece, below, axis):
    """Lines across the piece along `axis` ('x': the lines y = t): whether every chord ends on the layer below (to
    0.02 mm), and the longest chord. Exact on the polygon: a chord ends on the piece's boundary, so every edge not
    along the lines must lie within 0.02 mm of the layer below. Between two consecutive vertex coordinates the
    boundary edges crossing the lines keep their order, the chords pair them up (inside between the 1st and 2nd,
    3rd and 4th, ...) and each chord's length is linear: its largest value is at one end of the interval, taken
    from the edges' own lines there (no interval is skipped or trimmed). The chords along each vertex line itself
    are measured too."""
    near, j = below.buffer(.02, 64), (1 if axis == 'x' else 0)
    i = 1 - j                                       # the coordinate along the lines
    x0, y0, x1, y1 = piece.bounds
    rings = [list(ring.coords) for c in components(piece) for ring in [c.exterior, *c.interiors]]
    edges = [(p_, q_) for ring in rings for p_, q_ in zip(ring, ring[1:]) if p_[j] != q_[j]]   # not along the lines
    # An edge running along the lines (to EDGE_ALONG: float noise on the shipped roofs' straight sides is 4.4e-14 mm)
    # ends no chord; every other edge must be anchored, however thin the tip it belongs to.
    anchored = all(LineString([p_, q_]).difference(near).length < 1e-9
                   for p_, q_ in edges if abs(p_[j] - q_[j]) > EDGE_ALONG)

    def along(e, t):                                # the edge's line at t (exact at its own end points)
        (p_, q_) = e
        if t == p_[j]:
            return p_[i]
        if t == q_[j]:
            return q_[i]
        return p_[i] + (t - p_[j]) * (q_[i] - p_[i]) / (q_[j] - p_[j])
    ts = sorted({c[j] for ring in rings for c in ring})
    order = sorted(edges, key=lambda e: min(e[0][j], e[1][j]))
    active, k, longest = [], 0, 0.0
    for a, b in zip(ts, ts[1:]):
        while k < len(order) and min(order[k][0][j], order[k][1][j]) <= a:
            active.append(order[k])
            k += 1
        active = [e for e in active if max(e[0][j], e[1][j]) >= b]        # the edges spanning [a, b]
        mid = (a + b) / 2
        crossing = sorted(active, key=lambda e: along(e, mid))
        for e, f in zip(crossing[0::2], crossing[1::2]):
            longest = max(longest, along(f, a) - along(e, a), along(f, b) - along(e, b))
    for t in ts:                                    # the vertex lines themselves
        line = LineString([(x0 - 1, t), (x1 + 1, t)] if axis == 'x' else [(t, y0 - 1), (t, y1 + 1)])
        longest = max([longest] + [seg.length for seg in components_line(piece.intersection(line))])
    return anchored, longest


def sampled_roof(piece, below):
    """The sampled reference (--full): lines every 0.1 mm, reach on a 0.05 mm grid."""
    x0, y0, x1, y1 = piece.bounds
    out = {}
    for axis in ('x', 'y'):
        spans, anchored = [], True
        for t in np.arange((y0 if axis == 'x' else x0) + .05, (y1 if axis == 'x' else x1), .1):
            line = LineString([(x0 - 1, t), (x1 + 1, t)] if axis == 'x' else [(t, y0 - 1), (t, y1 + 1)])
            for seg in components_line(piece.intersection(line)):
                if any(below.distance(Point(e)) > .02 for e in (seg.coords[0], seg.coords[-1])):
                    anchored = False
                    break
                spans.append(seg.length)
            if not anchored:
                break
        out[axis] = (anchored, max(spans) if spans else 0.0)
    out['reach'] = max(below.distance(Point(q)) for q in sample_points(piece))
    return out


def roof_kind(best, reach):
    if best is not None and best[1] <= BRIDGE_SPAN_MAX:
        return 'bridge'
    return 'short cantilever' if reach <= CANTILEVER_MAX else 'neither'


def sample_points(poly, step=.05):
    pts = [p for c in components(poly) for ring in [c.exterior, *c.interiors] for p in ring.coords]
    x0, y0, x1, y1 = poly.bounds
    for x in np.arange(x0, x1, step):
        for y in np.arange(y0, y1, step):
            if poly.contains(Point(x, y)):
                pts.append((x, y))
    return pts


def classify_roof(code, h, piece, below):
    """One roof piece: a bridge (anchored in one direction, longest chord <= BRIDGE_SPAN_MAX) or a short cantilever;
    anything else raises. --full also compares the sampled reference, which may only find less."""
    best, found = None, {}
    for axis in ('x', 'y'):
        anchored, longest = found[axis] = roof_direction(piece, below, axis)
        if anchored and longest > 0 and (best is None or longest < best[1]):
            best = (axis, longest)
    reach = roof_reach(piece, below)
    if FULL:
        ref = sampled_roof(piece, below)
        ref_best = None
        for axis in ('x', 'y'):
            if ref[axis][0] and ref[axis][1] > 0 and (ref_best is None or ref[axis][1] < ref_best[1]):
                ref_best = (axis, ref[axis][1])
        if any(found[a][0] and not ref[a][0] or ref[a][1] > found[a][1] + 1e-9 for a in ('x', 'y')) \
                or ref['reach'] > reach + 1e-9 or roof_kind(ref_best, ref['reach']) != roof_kind(best, reach):
            raise ReferenceMismatch((code, h, 'roof analysis disagrees with the sampled reference',
                                     found, round(reach, 4), ref))
    if best is not None and best[1] <= BRIDGE_SPAN_MAX:
        return dict(print_z_mm=h, kind='bridge', direction=best[0], anchored_span_mm=round(best[1], 3),
                    area_mm2=round(piece.area, 3))
    if reach <= CANTILEVER_MAX:
        return dict(print_z_mm=h, kind='short cantilever', reach_mm=round(reach, 3), area_mm2=round(piece.area, 4))
    raise AssertionError((code, 'roof piece is neither an anchored bridge <= 7.21 nor a <= 1 mm cantilever',
                          h, round(piece.area, 3), best, round(reach, 3)))


def bridge_spans(shape_override=None, codes=None, posed_override=None):
    """Every flat roof of every support, in its print pose, must be a two-ended bridge (every line across it in one of
    the two layer directions ends on material of the layer below, span <= 7.21) or a short cantilever (every point
    within 1.0 of the layer below). Decided on the roof polygons (roof_direction, roof_reach); --full also samples
    them (lines every 0.1 mm, a 0.05 mm grid) and requires the same verdict."""
    rows = {}
    for code in (codes or POCKETED):
        rec = PARTS[code]
        shape = shape_override(code) if shape_override else parts[code]
        posed = (posed_override or {}).get(code) or pose(shape, rec['print_rotation'], rec['print_translation'])
        roofs = {}
        for f in posed.Faces:
            if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength < 1e-7 and f.BoundBox.ZMin > .15 \
                    and f.normalAt(*f.Surface.parameter(f.CenterOfMass)).z < -.9999:
                rings = sorted((Polygon([(p.x, p.y) for p in w.discretize(Deflection=.002)]).buffer(0) for w in f.Wires),
                               key=lambda q: -q.area)
                poly = reduce(lambda a, b: a.difference(b), rings[1:], rings[0]).buffer(0)
                roofs.setdefault(round(f.BoundBox.ZMin, 4), []).append(poly)
        require(roofs, (code, 'no roof faces found'))
        layers = []
        for h, polys in sorted(roofs.items()):
            below = z_region(posed, h - .05)
            for piece in components(unary_union(polys).buffer(0)):
                if piece.area < 1e-3:
                    continue
                layers.append(classify_roof(code, h, piece, below))
        rows[code] = dict(roof_pieces=len(layers), max_bridge_span_mm=max([x.get('anchored_span_mm', 0) for x in layers]),
                          max_cantilever_mm=max([x.get('reach_mm', 0) for x in layers]), layers=layers)
    return rows


SPIKE_H = 2e-6          # mm: the half-width of the narrow vertex spike in the roof fixtures


def vertex_roof():
    """Negative: a 0.1 mm wide roof whose right end comes to a vertex at x 7.2100001, supported within
    0.001 mm at both ends: the longest chord runs through the vertex, just over the 7.21 bridge limit."""
    piece = Polygon([(0, 0), (7, 0), (7.2100001, .05), (7, .1), (0, .1)])
    below = unary_union([rect(-1, -1, .001, 1), rect(6.999, -.1, 8, .2)])
    return classify_roof('vertex roof', 2., piece, below)


def spike_roof_solid():
    """Negative: one valid solid, a 0.1 mm roof over two supports, whose right end has a spike 2e-6 mm wide
    reaching x 7.22 (the support follows it to 7.219): the chord through the spike is 7.217 mm, over the limit. It
    is already in its print pose."""
    h = SPIKE_H
    roof = Part.Face(Part.makePolygon([V(x, y, 2) for x, y in [(0, 0), (7, 0), (7, .05 - h), (7.22, .05), (7, .05 + h),
                                                                 (7, .1), (0, .1), (0, 0)]])).extrude(V(0, 0, .2))
    right = Part.Face(Part.makePolygon([V(x, y, 0) for x, y in [(6.999, -.1), (8, -.1), (8, .2), (6.999, .2),
                                                                  (6.999, .05 + h), (7.219, .05), (6.999, .05 - h),
                                                                  (6.999, -.1)]])).extrude(V(0, 0, 2))
    solid = roof.fuse([Part.makeBox(1.001, 2, 2, V(-1, -1, 0)), right]).removeSplitter()
    require(solid.isValid() and len(solid.Solids) == 1, ('spike fixture is not one valid solid', solid.isValid(), len(solid.Solids)))
    return solid


def cantilever_tip_solid():
    """Negative: one valid solid, a 0.5 mm roof over a support at its left end, with a tip 2e-6 mm wide
    reaching x 1.011, 1.010 mm from the support: over the 1 mm cantilever limit, with a tiny uncovered area. It is
    already in its print pose."""
    h = SPIKE_H
    roof = Part.Face(Part.makePolygon([V(x, y, 2) for x, y in [(0, 0), (.5, 0), (.5, .05 - h), (1.011, .05),
                                                                 (.5, .05 + h), (.5, .1), (0, .1), (0, 0)]])).extrude(V(0, 0, .2))
    solid = roof.fuse(Part.makeBox(1.001, 2, 2, V(-1, -1, 0))).removeSplitter()
    require(solid.isValid() and len(solid.Solids) == 1, ('tip fixture is not one valid solid', solid.isValid(), len(solid.Solids)))
    return solid


def unstepped_roof(code):
    # Negative: the stepped bridge filled back, the bolt hole re-drilled: a plain hex roof around a hole.
    n = nut_refs(code); k = KIT[kit_of(code)]
    shape = parts[code]
    for i, x in enumerate((-W.BOLT_X, W.BOLT_X)):
        tools = obj(n['bridges'][i]['strip']).fuse(obj(n['bridges'][i]['square']))
        shape = shape.fuse(tools).cut(Part.makeCylinder(k['hole_d'] / 2, 20, V(x, WALL_Y - 1, 0), V(0, 1, 0)))
    return shape.removeSplitter()


# ------------------------------------------------------------------ 3. wall-screw head clearance (incl. tilt)
def floor_y(code):
    """The recess floor under the SPAX head, measured on the part (planar +y face near the screw axis)."""
    faces = [f for f in parts[code].Faces if isinstance(f.Surface, Part.Plane) and f.BoundBox.YLength < 1e-7
             and math.hypot(f.CenterOfMass.x, f.CenterOfMass.z) < 6 and f.BoundBox.YMax < -12
             and f.normalAt(*f.Surface.parameter(f.CenterOfMass)).y > .999]
    require(len(faces) == 1, (code, 'one recess floor face', len(faces)))
    return faces[0].BoundBox.YMin


def bore_radius(code):
    return float(doc.getObject(body_refs(code)['bore']).Radius)


def head(d, theta, phi, y_floor, shift=(0., 0.), k=SCREW_HEAD_K):
    """Head envelope Ø d x k, axis tilted theta from +y toward azimuth phi, its bearing rim resting on y_floor."""
    t, p = math.radians(theta), math.radians(phi)
    axis = V(math.sin(t) * math.cos(p), math.cos(t), math.sin(t) * math.sin(p))
    return Part.makeCylinder(d / 2, k, V(shift[0], y_floor + d / 2 * math.sin(t), shift[1]), axis)


def worst_rod(code):
    """Largest rod (flattest back) pressed into the saddle to the bore, the bore printed 0.15 toward the wall."""
    r = ROD_D_RANGE[1] / 2
    back = -bore_radius(code) - PRINT_SIZE_ERR
    return Part.makeCylinder(r, 80, V(0, back + r, -40), V(0, 0, 1)), back


def head_clearance_at(code, theta, floor_shift=0., heads=tuple(SCREW_HEAD_D_SPEC) + ((SCREW_HEAD_D_SPEC[0] + SCREW_HEAD_D_SPEC[1]) / 2,),
                      phis=(0, 45, 90, 135, 180, 225, 270, 315), shifts=((0, 0), (.3, 0), (-.3, 0), (0, .3), (0, -.3))):
    rod, back = worst_rod(code)
    y_f = floor_y(code) + PRINT_SIZE_ERR + floor_shift          # floor printed 0.15 high
    worst = None
    for d, phi, s in itertools.product(heads, phis, shifts):
        c = head(d, theta, phi, y_f, s).distToShape(rod)[0]
        if worst is None or c < worst[0]:
            worst = (c, d, phi, s)
    return worst, back, y_f


def head_clearance(floor_shift=0., theta=W.WS_TILT_MAX):
    rows = {}
    for code in SUPPORTS:
        (c, d, phi, s), back, y_f = head_clearance_at(code, theta, floor_shift)
        analytic = back - (y_f + d * math.sin(math.radians(theta)) + SCREW_HEAD_K * math.cos(math.radians(theta)))
        require(c >= .3 - 1e-6, (code, 'head clearance to the seated rod < 0.3 mm', round(c, 4), 'tilt', theta))
        require(abs(c - analytic) < .01, (code, 'model and analytic formula disagree', c, analytic))
        # The tilted largest head also fits its recess (nominal floor): no contact with the recess wall or the ribs.
        y0 = floor_y(code) + 1e-3
        hits = [volume(head(SCREW_HEAD_D_SPEC[1], theta, ph, y0, sh), parts[code])
                for ph in (0, 90, 180, 270) for sh in ((0, 0), (.3, 0), (0, .3))]
        require(max(hits) < EPS, (code, 'tilted head collides with the support', max(hits)))
        nominal = -(W.DOWEL_D / 2) - (floor_y(code) + SCREW_HEAD_K)
        rows[code] = dict(floor_from_wall_mm=round(floor_y(code) - WALL_Y, 4), worst_clearance_mm=round(c, 4),
                          worst_case=dict(head_d=d, tilt_deg=theta, azimuth_deg=phi, lateral_shift_mm=s),
                          worst_head_top_from_wall_mm=round(back - c - WALL_Y, 4), worst_rod_back_from_wall_mm=round(back - WALL_Y, 4),
                          analytic_formula_mm=round(analytic, 4), nominal_flat_head_to_nominal_rod_mm=round(nominal, 3),
                          budget='head envelope Ø10.5 x 3.4 (no top rounding), floor +0.15, bore -0.15 toward the wall, '
                                 'rod Ø22.2 pushed to the bore, tilt about any axis, head shifted ±0.3 in its hole')
    return rows


# ------------------------------------------------------------------ 4. the <= 3° tilt bound that 5.25 relies on
def hole_tilt_limit(L, d, D):
    """Largest tilt of a Ø d cylinder through a Ø D hole in a slab of thickness L: L tan t + d / cos t <= D."""
    if d >= D:
        return 0.
    lo, hi = 0., math.radians(45)
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if L * math.tan(mid) + d / math.cos(mid) <= D else (lo, mid)
    return math.degrees(lo)


def tilt_bound(theta=W.WS_TILT_MAX):
    rows = {}
    for family in FAM:
        code = FAM[family]['support']
        rec = PARTS[code]
        # (a) The part adds no tilt: in the back-down print pose the recess floor and the wall face are both layer planes.
        posed = pose(parts[code], rec['print_rotation'], rec['print_translation'])
        floor_h = floor_y(code) - WALL_Y
        floors = [f for f in posed.Faces if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength < 1e-7
                  and abs(f.BoundBox.ZMin - floor_h) < 1e-6]
        beds = [f for f in posed.Faces if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength < 1e-7 and abs(f.BoundBox.ZMax) < 1e-6]
        require(floors and beds, (code, 'floor or wall face not found in the print pose'))
        tilt_part = max(math.degrees(math.acos(min(1., abs(f.Surface.Axis.z)))) for f in floors + beds)
        require(tilt_part < 1e-6, (code, 'floor not parallel to the wall face', tilt_part))
        hole_obj = doc.getObject(body_refs(code)['ws_hole'])
        axis = next(f.Surface.Axis for f in hole_obj.Shape.Faces if isinstance(f.Surface, Part.Cylinder))
        require(abs(abs(axis.y) - 1) < 1e-9, (code, 'screw hole not normal to the wall face'))
        # (b) The clearance gate itself holds at the bound, and the bound sits inside the gate's own tilt limit.
        (c, *_), _, _ = head_clearance_at(code, theta)
        require(c >= .3 - 1e-6, (code, 'clearance below 0.3 at the tilt bound', round(c, 4), theta))
        lo, hi = 0., 10.
        for _ in range(22):
            mid = (lo + hi) / 2
            (cm, *_), _, _ = head_clearance_at(code, mid, heads=(SCREW_HEAD_D_SPEC[1],), phis=(90,), shifts=((0, 0),))
            lo, hi = (mid, hi) if cm >= .3 else (lo, mid)
        require(lo >= theta, (code, 'gate tilt limit below the bound', lo, theta))
        # (c) What the printed hole alone allows (it does NOT enforce the bound). Vertical FDM holes print up to 0.2 small.
        D = 2 * float(hole_obj.Radius)
        allowed = {f'thread {dt} in hole {dh:.1f}': round(hole_tilt_limit(floor_h, dt, dh), 2)
                   for dt in SCREW_THREAD_D_RANGE for dh in (D - .2, D)}
        # (d) Field acceptance, a direct clearance criterion: rim gap < 0.5 everywhere caps the head top at
        # floor + 0.15 + 0.5 + k, whatever the head diameter or the reason for the lift.
        feeler = .5
        direct = (-bore_radius(code) - PRINT_SIZE_ERR) - (floor_y(code) + PRINT_SIZE_ERR + feeler + SCREW_HEAD_K)
        require(direct >= .3 - 1e-6, (code, 'feeler acceptance allows < 0.3 clearance', direct))
        accepted = {}
        for dh in tuple(SCREW_HEAD_D_SPEC) + (9.9,):
            t_f = math.degrees(math.asin(feeler / dh))
            (cf, *_), _, _ = head_clearance_at(code, t_f, heads=(dh,), phis=(90, 0), shifts=((0, 0),))
            require(cf >= .3 - 1e-6, (code, 'feeler acceptance lets a tilted head through below 0.3', dh, cf))
            accepted[f'head {dh}'] = dict(tilt_at_feeler_deg=round(t_f, 2), clearance_mm=round(cf, 4))
        rows[code] = dict(part_tilt_deg=tilt_part, hole_axis='normal to the wall face', clearance_at_bound_mm=round(c, 4),
                          gate_tilt_limit_deg=round(lo, 3), printed_hole_alone_allows_deg=allowed,
                          feeler_direct_clearance_mm=round(direct, 4), feeler_tilted_head_check=accepted,
                          feeler_for_a_3deg_claim_mm=round(SCREW_HEAD_D_SPEC[0] * math.sin(math.radians(theta)), 4))
    return dict(supports=rows,
                note='The printed Ø5.5 x 5.25 hole alone allows 2.1-6.2° (L tan t + d / cos t <= D), so <= 3° is not a '
                     'property of the print. Acceptance on the wall is the seated-head check: a 0.5 mm feeler must not enter '
                     'under the rim anywhere, a DIRECT clearance criterion (head top <= Y 9.30, >= 0.40 to the worst rod '
                     'back), not a proof of <= 3° (that would need 0.48 for a Ø9.3 head). Narrow or bent blade, proven first '
                     'on a deliberately lifted head; a rim the blade cannot reach is not a pass.')


# ------------------------------------------------------------------ 5. fischer length rule
def fischer(screw_l=None):
    screw = metal['wall-screw'].BoundBox
    rows = {}
    for code in [FAM[f]['support'] for f in FAM]:
        bearing = floor_y(code)
        model_l = bearing - screw.YMin
        length = screw_l or model_l
        fixture = bearing - WALL_Y
        for label, t_fix in (('nominal', fixture), ('floor printed 0.15 high', fixture + PRINT_SIZE_ERR)):
            minimum = t_fix + PLUG_L + SCREW_D
            tip = length - t_fix
            require(length >= minimum - 1e-9, (code, label, f'fischer: {length} < {minimum:.2f} = fixture + 30 + 5'))
            require(WALL_HOLE_DEPTH >= tip + 5 - 1e-9, (code, label, 'wall hole Ø6 x 50 too shallow for the tip + 5', tip))
            rows[f'{code} {label}'] = dict(fixture_mm=round(t_fix, 3), fischer_min_length_mm=round(minimum, 3),
                                           screw_length_mm=length, tip_depth_mm=round(tip, 3),
                                           hole_reserve_mm=round(WALL_HOLE_DEPTH - tip, 3))
        require(abs(model_l - W.WS_L) < 1e-6, ('modelled screw length', model_l))
    plug = metal['wall-plug'].BoundBox
    require(abs(plug.YMax - WALL_Y) < 1e-6 and abs(plug.YLength - PLUG_L) < 1e-6, 'plug not flush, 30 long')
    return dict(screw='SPAX 5 x 50 + fischer DuoPower 6 x 30, Ø6 x 50 wall hole', cases=rows)


# ------------------------------------------------------------------ 6. clamp bolts: reach past the nut, clear of the wall
def bolt_reach(length=W.BOLT_L):
    rows = {}
    for family, kit in itertools.product(FAM, KIT):
        k = KIT[kit]
        sup, front = code_of(family, 'support', kit), code_of(family, 'front', kit)
        for i in range(2):
            bolt = metal[f'{kit.lower()}-bolt-{i}']
            nut = metal[f'{kit.lower()}-nut-{i}'].BoundBox
            bearing = obj(manifest['hardware'][f'{kit.lower()}-bolt-{i}']['object'] + 'Head').BoundBox.YMin
            require(abs((bearing - bolt.BoundBox.YMin) - W.BOLT_L) < 1e-6, (kit, 'modelled bolt length'))
            tip = bearing - length
            roof = obj(nut_refs(sup)['pockets'][i]).BoundBox.YMax
            engagement = min(bearing, nut.YMax) - max(tip, nut.YMin)
            past, wall = nut.YMin - tip, tip - WALL_Y
            require(abs(nut.YMax - roof) < 1e-6 and abs(roof - WALL_Y - AGREED_ROOF_FROM_WALL[kit]) < 1e-6, (sup, 'nut not on its roof'))
            require(engagement >= k['nut_m'] - 1e-6, (sup, i, 'thread engagement', engagement))
            require(past - W.BOLT_L_TOL > 0, (sup, i, 'tip does not reach past the nut at -0.65', past))
            require(wall >= 5 - 1e-6, (sup, i, 'tip less than 5 mm off the wall (nominal)', round(wall, 3)))
            require(wall - W.BOLT_L_TOL > 0, (sup, i, 'a +0.65 long bolt reaches the wall'))
            require(volume(bolt, parts[sup]) < EPS and volume(bolt, parts[front]) < EPS, (front, i, 'bolt touches plastic'))
            require(bearing + k['head_k'] < W.FRONT_FACE, (front, i, 'head proud of the front face'))
            rows[f'{family}-{kit}-{i}'] = dict(bolt=k['bolt'], bearing_from_wall_mm=round(bearing - WALL_Y, 3),
                                               tip_from_wall_nominal_mm=round(wall, 3),
                                               nut_from_wall_mm=[round(nut.YMin - WALL_Y, 3), round(nut.YMax - WALL_Y, 3)],
                                               engagement_mm=round(engagement, 3), tip_past_nut_mm=round(past, 3),
                                               past_nut_at_minus_tol_mm=round(past - W.BOLT_L_TOL, 3),
                                               wall_clearance_at_plus_tol_mm=round(wall - W.BOLT_L_TOL, 3),
                                               head_below_face_mm=round(W.FRONT_FACE - bearing - k['head_k'], 3))
    return rows


# ------------------------------------------------------------------ 7. nut pockets
def outer_faces(code, x=None):
    """The outer faces a pocket's ligament is measured to: the support blank's sides, or a coupon specimen's boss."""
    if code == COUPON:
        spec = next(r for r in refs['coupon'] if abs(r['x'] - x) < 1e-9)
        boss = obj(spec['name'] + 'Boss')
        return Part.makeCompound([f for f in boss.Faces if isinstance(f.Surface, Part.Cylinder)])
    stock = obj(refs['support_blank'][PARTS[code]['family']['family']])
    return Part.makeCompound([f for f in stock.Faces if not (isinstance(f.Surface, Part.Plane) and f.BoundBox.YLength < 1e-7)])


def nut_at(x):
    """The modelled M4 nut (7.0 AF, 3.2, seated on its roof) on the bolt axis at x."""
    nut = metal['m4-nut-0']
    return moved(nut, (x - (nut.BoundBox.XMin + nut.BoundBox.XMax) / 2, 0, 0))


def old_loose_pocket(code='band-support'):
    """Negative (Andrey's first print, 2026-10-29): the part with each pocket back to the 7.2 hex and three R0.4 ribs at
    radius 3.72 (0.18 mm interference, 0.28 proud of the flat), the pocket that let the nut slide back and tilt."""
    shape = parts[code]
    roof = KIT['M4']['roof_y']
    for x, _, _ in pockets_of(code):
        hexagon = Part.makePolygon([V(x + NP.POCKET_AF / math.sqrt(3) * math.cos(math.radians(a)), roof - 6,
                                      NP.POCKET_AF / math.sqrt(3) * math.sin(math.radians(a))) for a in range(30, 391, 60)])
        shape = shape.cut(Part.Face(hexagon).extrude(V(0, 6, 0)))           # the shaft without its ribs
        for angle in NP.RIB_ANGLES:
            a = math.radians(angle)
            c = V(x + 3.72 * math.cos(a), roof - 3.7, 3.72 * math.sin(a))
            shape = shape.fuse(Part.makeCylinder(.4, 3.7, c, V(0, 1, 0)))
    return {code: shape.removeSplitter()}


def nut_pockets(override=None):
    """The 2026-10-29 pocket (scripts/nut_pocket.py), every pocket of every support and coupon specimen, measured on the
    built solids: real grip (>= NUT_GRIP_MIN, the one NUT_GRIP everywhere in production), printable ribs over the
    seated nut's full height, 45 deg ramps, free shaft, bolt hole and countersink (NP.check); the nut fits the hex,
    touches only the ribs, cannot slide back toward the wall, enters freely; >= 2.8 ligament; the stepped roof. The
    coupon: NUT_GRIP_COUPON at >= 0.2 mm steps over >= 0.8, production in the looser half, notches 1..N, and its
    production specimen IS the support's pocket (same solid within r 4.4 of the bolt axis, inside its Ø9.2 neck)."""
    rows = {}
    shapes = dict(parts, **(override or {}))
    k = KIT['M4']
    roof = k['roof_y']
    for code in POCKETED:
        part = shapes[code]
        for x, n, grip in pockets_of(code):
            i = n['xs'].index(x)
            label = f'{code} x{x:+g}'
            production = code != COUPON
            ev = NP.check(part, x, n['mouth'], n['roof'], n['entry'], grip,
                          minimum=NP.NUT_GRIP_MIN if production else min(NP.NUT_GRIP_COUPON))
            require(abs(n['roof'] - roof) < 1e-9 and abs(n['mouth'] - WALL_Y) < 1e-9 and abs(n['entry'] - W.SUP_FRONT) < 1e-9,
                    (label, 'pocket datums: mouth at the wall face, roof at Y 9.1, bolt entry at the support face'))
            if production:
                require(abs(grip - NP.NUT_GRIP) < 1e-9, (label, 'production pocket not at NUT_GRIP', grip))
            pocket = obj(n['pockets'][i])
            ligament = pocket.distToShape(outer_faces(code, x))[0]
            require(ligament >= 2.8 - 1e-6, (label, 'outer ligament < 2.8', round(ligament, 3)))
            prism = doc.getObject(n['pockets'][i]).Base
            require(abs(prism.Circumradius.Value * math.sqrt(3) - NP.POCKET_AF) < 1e-6, (label, 'pocket AF'))
            corner = doc.getObject(n['pockets'][i]).Edges
            require(corner and all(abs(e[1] - NP.POCKET_CORNER_R) < 1e-9 for e in corner) and len(corner) == 6,
                    (label, 'R0.5 rounded corners'))
            nut = nut_at(x)
            require(nut.cut(pocket).Volume < EPS, (label, 'nut does not fit its pocket'))
            retainer = obj(n['retainers'][i])
            seated = nut.common(part)
            require(seated.Volume > .1 and seated.cut(retainer).Volume < EPS, (label, 'crush not confined to the ribs'))
            require(abs(pocket.BoundBox.YMax - WALL_Y - AGREED_ROOF_FROM_WALL['M4']) < 1e-6
                    and abs(nut.BoundBox.YMax - pocket.BoundBox.YMax) < 1e-6, (label, 'seat (roof) not at the agreed Y'))
            for j, name in enumerate(n['ribs'][i]):
                rib = obj(name)
                require(rib.common(box(-60, 60, -40, roof, -40, 40)).cut(part).Volume < EPS, (label, j, 'rib missing from the part'))
                posed = pose(rib, PARTS[code]['print_rotation'])
                cyl_axis = next(f.Surface.Axis for f in posed.Faces if isinstance(f.Surface, Part.Cylinder))
                require(abs(cyl_axis.z) > .999999, (label, j, 'rib not vertical in print'))
                ramps = [f for f in posed.Faces if isinstance(f.Surface, Part.Plane) and abs(f.normalAt(0, 0).z + math.sqrt(.5)) < 1e-6]
                require(len(ramps) == 1, (label, j, 'one 45° ramp'))
            back = volume(moved(nut, (0, -.5, 0)), part)
            require(back > .1, (label, 'nut slides back toward the wall (bolt out)', back))
            beyond_ramp = retainer.common(box(-60, 60, n['full_rib_start'], 0, -40, 40))
            robust = volume(moved(nut, (0, -.5, 0)), beyond_ramp)
            require(robust > .1, (label, 'retention depends on the ramp layers', robust))
            entry = moved(nut, (0, n['ramp_start'] - nut.BoundBox.YMax - .01, 0))      # pushed in up to the ramps
            require(volume(entry, part) < EPS, (label, 'nut does not slide in freely from the wall face to the ramps'))
            strip, square = obj(n['bridges'][i]['strip']).BoundBox, obj(n['bridges'][i]['square']).BoundBox
            require(abs(strip.YMin - roof) < 1e-6 and abs(strip.YLength - W.BRIDGE_LAYER) < 1e-6
                    and abs(strip.ZLength - k['hole_d']) < 1e-6 and strip.XLength > k['pocket_af'] - .05,
                    (label, 'bridge layer 1: strip across the hex, hole wide'))
            require(abs(square.YMin - roof - W.BRIDGE_LAYER) < 1e-6 and abs(square.XLength - k['hole_d']) < 1e-6
                    and abs(square.ZLength - k['hole_d']) < 1e-6, (label, 'bridge layer 2: hole-sized square'))
            rows[label] = dict(ev, pocket_af_mm=NP.POCKET_AF, corner_r_mm=NP.POCKET_CORNER_R, flats='±x',
                               ligament_mm=round(ligament, 3), roof_from_wall_mm=round(roof - WALL_Y, 3),
                               nut_back_0_5_collision_mm3=round(back, 3), beyond_ramp_collision_mm3=round(robust, 3),
                               physical_capture_verified=False)
    grips = list(NP.NUT_GRIP_COUPON)
    steps = [b - a for a, b in zip(grips, grips[1:])]
    require(all(st >= .2 - 1e-9 for st in steps) and grips[-1] - grips[0] >= .8 - 1e-9,
            ('coupon: >= 0.2 mm steps over >= 0.8 mm (AGENTS.md)', grips))
    require(NP.NUT_GRIP in grips and NP.NUT_GRIP < (grips[0] + grips[-1]) / 2, ('coupon: production grip in the looser half',
                                                                              NP.NUT_GRIP, grips))
    specs = refs['coupon']
    require([r['grip'] for r in specs] == grips and [r['notches'] for r in specs] == list(range(1, len(grips) + 1)),
            ('coupon specimens / notches', [(r['notches'], r['grip']) for r in specs]))
    for r in specs:
        tools = Part.makeCompound([obj(t) for t in r['notch_tools']])
        require(len(r['notch_tools']) == r['notches'] and volume(shapes[COUPON], tools) < EPS
                and all(volume(obj(r['name'] + 'Foot'), obj(t)) > .1 for t in r['notch_tools']),
                (r['notches'], 'notches not cut in the foot'))
    prod = next(r for r in specs if r['production'])
    crop = lambda x: Part.makeCylinder(4.4, W.SUP_FRONT - WALL_Y + 2, V(x, WALL_Y - 1, 0), V(0, 1, 0))  # noqa: E731
    sup = parts[SUPPORTS[0]].common(crop(W.BOLT_X))
    cou = moved(shapes[COUPON].common(crop(prod['x'])), (W.BOLT_X - prod['x'], 0, 0))
    xor = sup.Volume + cou.Volume - 2 * sup.common(cou).Volume
    require(xor < 1e-3, ('the production coupon specimen is not the support\'s pocket', round(xor, 4)))
    rows['coupon'] = dict(grips_mm=grips, notches=[r['notches'] for r in specs], production=dict(grip=NP.NUT_GRIP,
                          notches=prod['notches']), production_specimen_vs_support_xor_mm3=round(xor, 6),
                          rule='>= 0.2 mm steps over 0.8 mm, skewed tight, production in the looser half (AGENTS.md)',
                          print_time_recorded=manifest['coupon']['print_time'],      # a slicer estimate, not checked here
                          print_time_note='copied from the manifest; this gate does not slice')
    rows['parameter'] = dict(NUT_GRIP=NP.NUT_GRIP, source='scripts/nut_pocket.py', shared_with=['band-support',
                             'rail pieces (fuse the band support)', 'clamp-rear (accessories.py)', COUPON])
    return rows


# ------------------------------------------------------------------ 8. the slim fronts slide on over the rod
def front_slides_on(rod_d=ROD_D_RANGE[1], fronts=None, _verdict=None):
    """The front slides on from the room (+y, 45 mm) over the rod and past the support face. Default: decided on the
    solids, over the front's full height: the front against the rod's lane (the rod swept 45 mm back) and the
    support face lying wholly behind the front. --full also runs the 0.5 mm section sweep (the reference) and
    requires the same verdict."""
    rows = {}
    rod_r = rod_d / 2
    for family, kit in itertools.product(FAM, KIT):
        fcode, scode = code_of(family, 'front', kit), code_of(family, 'support', kit)
        front = (fronts or {}).get(fcode, parts[fcode])
        obstacle = parts[scode].common(box(-30, 30, W.SUP_FRONT - .1, 30, -30, 30))
        bb = front.optimalBoundingBox()
        z0, z1 = bb.ZMin - 1, bb.ZMax + 1
        rod = Part.makeCylinder(rod_r, z1 - z0, V(0, 0, z0), V(0, 0, 1))

        def lane(r):
            return Part.makeCylinder(r, z1 - z0, V(0, 0, z0)).fuse([Part.makeCylinder(r, z1 - z0, V(0, -45, z0)),
                                                                    Part.makeBox(2 * r, 45, z1 - z0, V(-r, -45, z0))])
        behind = obstacle.BoundBox.YMax + .01 < front.BoundBox.YMin      # it only moves away from the support face
        near = front.common(lane(rod_r + .01))                           # more than a section's 0.002 mm chords
        off_lane = not near.Solids and near.Volume < 1e-9
        in_lane = 0. if off_lane else front.common(lane(rod_r)).Volume  # front material the rod passes through
        verdict = _verdict or ('PASS' if behind and off_lane else 'FAIL')     # _verdict: the mismatch self-test only
        if FULL:
            levels = [float(z) for z in np.arange(bb.ZMin + .05, bb.ZMax - .04, .5)] + [bb.ZMin + .01, bb.ZMax - .01]
            worst = 0.
            for z in levels:
                path = swept_y(z_region(front, z), 45.)
                for b in (z_region(obstacle, z, allow_empty=True), Point(0, 0).buffer(rod_r, 512)):
                    worst = max(worst, path.intersection(b).area)
            if verdict != ('PASS' if worst < 1e-6 else 'FAIL'):
                raise ReferenceMismatch((fcode, 'the solid check disagrees with the section sweep', verdict,
                                         round(worst, 4), round(in_lane, 4)))
        require(behind, (fcode, 'the support face is not wholly behind the front (decide with --full)'))
        require(in_lane < EPS, (fcode, 'the front does not slide on over the rod (lane overlap mm³)', round(in_lane, 4),
                                'rod', rod_d))
        require(off_lane, (fcode, 'the front comes within 0.01 mm of the rod lane (decide with --full)', rod_d))
        for dy in (0., .3, 1., 2., 5., 10., 20.):
            hit = volume(moved(front, (0, dy, 0)), obstacle) + volume(moved(front, (0, dy, 0)), rod)
            require(hit < EPS, (fcode, 'the front collides on its way on', dy, hit))
        mouth = obj(refs['front_mouth']).BoundBox.XLength / 2
        rows[fcode] = dict(method='solids: the front against the rod lane over its full height (+0.01 mm), and the '
                                  'support face behind it' + ('; --full: 0.5 mm section sweep agrees' if FULL else ''),
                           lane_overlap_mm3=0., rod_d_mm=rod_d, mouth_gap_per_side_mm=round(mouth - rod_r, 3),
                           bore_gap_mm=round(W.BORE_R - rod_r, 3))
    return rows


def mismatch_selftest():
    """--full only: a deliberately wrong default verdict must fail its gate, in the positive and inside a negative
    variant (the outer gate record is checked, not just that something raised)."""
    rows = {}
    for label, positive, negative in (
            ('positive: default says FAIL', lambda: front_slides_on(_verdict='FAIL'), None),
            ('negatives: default says PASS', lambda: {},
             lambda: all_fail(lambda: front_slides_on(23.4, _verdict='PASS'),
                              lambda: front_slides_on(fronts=tall_front(), _verdict='PASS')))):
        rec = gate(positive, negative, 'deliberate mismatch')
        require(rec['status'] == 'FAIL' and 'reference mismatch' in rec.get('error', ''),
                (label, 'a reference mismatch did not fail its gate', rec))
        rows[label] = dict(outer_status=rec['status'], error=rec['error'][:240])
    return rows


def tall_front():
    """Negative: the band front with a lug standing 47 mm up into the rod's lane, one valid solid."""
    s = parts['band-front'].fuse([Part.makeBox(2, 2, 49, V(14, 0, 12)), Part.makeBox(17, 2, 2, V(-1, 0, 60))])
    s = s.removeSplitter()
    require(s.isValid() and len(s.Solids) == 1, 'tall-front negative is not one valid solid')
    return {'band-front': s}


def all_fail(*variants):
    """Run every negative variant; raise (the gate failed as required) only if each one fails. A ReferenceMismatch is
    not a rejection: it passes straight through and fails the gate."""
    messages = []
    for fn in variants:
        try:
            fn()
        except AssertionError as exc:
            messages.append(str(exc)[:240])
            continue
        return
    raise AssertionError(' | '.join(messages))


# ------------------------------------------------------------------ 9. cover: seated, plugs grip and clear the heads
def rib_tip_radius(cover, x):
    """Smallest of the three rib-tip radii around a plug axis, measured on a real section of the cover."""
    sec = region(cover, V(0, 1, 0), W.COVER_BACK - W.COVER_PLUG_L / 2, lambda p: (p.x, p.z))
    tips = []
    for angle in (0, 180, 270):
        a = math.radians(angle)
        hit = sec.intersection(LineString([(x, 0), (x + 5 * math.cos(a), 5 * math.sin(a))]))
        tips.append(max((math.hypot(px - x, pz) for g in components_line(hit) for px, pz in g.coords), default=0.))
    return min(tips)


def trimmed_ribs():
    # Negative: Andrey's loose first print, ribs reaching only 0.05 into the recess.
    cover = parts['band-cover']
    for x in (-W.BOLT_X, W.BOLT_X):
        ring = Part.makeCylinder(6, 10, V(x, 5, 0), V(0, 1, 0)).cut(Part.makeCylinder(W.HEAD_RECESS_R + .05, 10, V(x, 5, 0), V(0, 1, 0)))
        cover = cover.cut(ring)
    return {'band': cover}


def cover_fit(cover_override=None):
    rows = {}
    for family in FAM:
        code = FAM[family]['cover']
        cover = (cover_override or {}).get(family, parts[code])
        c = refs[family + '_cover']
        frame = obj(c['frame'])
        ribs = Part.makeCompound([obj(n) for group in c['ribs'] for n in group])
        for i, x in enumerate((-W.BOLT_X, W.BOLT_X)):
            crush = rib_tip_radius(cover, x) - W.HEAD_RECESS_R
            require(crush >= W.COVER_RIB_CRUSH_MIN - 1e-6, (code, i, 'rib crush below the minimum', round(crush, 3)))
            require(abs(crush - W.COVER_RIB_CRUSH) < .01, (code, i, 'rib crush differs from COVER_RIB_CRUSH', round(crush, 3)))
        for kit in KIT:
            fcode = code_of(family, 'front', kit)
            front = parts[fcode]
            contact = cover.common(front)
            require(contact.Volume > .01, (code, kit, 'no plug grip'))
            require(contact.cut(ribs).Volume < EPS, (code, kit, 'cover touches the front beyond its plug ribs'))
            seat_gap = frame.distToShape(front)[0]
            require(seat_gap < 1e-6 and abs(frame.BoundBox.YMin - front.BoundBox.YMax) < 1e-6,
                    (code, kit, 'cover back does not sit on the front face', seat_gap))
            sides = []
            for i, x in enumerate((-W.BOLT_X, W.BOLT_X)):
                core = obj(c['plugs'][i])
                plug = cover.common(box(x - 6, x + 6, 0, W.COVER_BACK, -7, 7))
                head_ = obj(manifest['hardware'][f'{kit.lower()}-bolt-{i}']['object'] + 'Head')
                clear = plug.distToShape(head_)[0]
                require(clear >= 3. - 1e-6, (code, kit, i, 'plug to bolt head', round(clear, 3)))
                gap = core.distToShape(front)[0]
                require(gap >= .15, (code, kit, i, 'plug core clearance in the recess', gap))
                insertion = W.FRONT_FACE - plug.BoundBox.YMin
                require(3 <= insertion <= 4, (code, kit, i, 'plug insertion', insertion))
                sides.append(dict(head_clearance_mm=round(clear, 3), insertion_mm=round(insertion, 3), core_gap_mm=round(gap, 3)))
            rows[f'{code} on {fcode}'] = dict(plugs=sides, contact_mm3=round(contact.Volume, 4), seat_gap_mm=round(seat_gap, 6))
        require(volume(cover, obj(refs['rod'])) < EPS, (code, 'cover touches the rod'))
        mismatch = outline_band(parts[code], W.COVER_BACK + 2, 10.2).symmetric_difference(
            outline_band(parts[FAM[family]['front']], 5., 10.2)).area
        require(mismatch < .05, (code, 'cover outline differs from the front outline', mismatch))
        notch = obj(c['notch']).BoundBox
        flat = FAM[family]['bed_half']
        require(volume(parts[code], obj(c['notch'])) < EPS and -flat < notch.XMin and notch.XMax < flat,
                (code, 'prising notch missing or off the bed flat'))
        rows[code] = dict(outline_mismatch_mm2=round(mismatch, 4), notch_mm=[6, 1, 1], bed_flat_half_mm=round(flat, 3),
                          rib_crush_measured_mm=round(rib_tip_radius(parts[code], W.BOLT_X) - W.HEAD_RECESS_R, 3),
                          thickness_mm=round(frame.BoundBox.YLength, 3), face_from_wall_mm=round(frame.BoundBox.YMax - WALL_Y, 3))
    return dict(covers=rows, rib_crush_parameter=W.COVER_RIB_CRUSH, rib_crush_min=W.COVER_RIB_CRUSH_MIN,
                note='Back face on the front face (positive stop), 4.3 thick, 3.5 mm plugs, one named crush; physical grip unverified')


# ------------------------------------------------------------------ 10. top caps catch the shortest rod
def cap_check(rib_shift=0.):
    rows = {}
    for family, f in FAM.items():
        cap = parts[f['cap']]
        ribs = obj(refs[family + '_cap']['ribs'])
        if rib_shift:
            cap = cap.cut(ribs).fuse(moved(ribs, (0, 0, rib_shift)))
            ribs = moved(ribs, (0, 0, rib_shift))
        drum = [parts[f['support']], parts[f['front']], parts[f['cover']]]
        require(all(volume(cap, d) < EPS for d in drum), (f['cap'], 'cap intersects the top clamp'))
        seat = min(cap.distToShape(d)[0] for d in drum)
        require(seat < .01, (f['cap'], 'cap does not sit on the top clamp', seat))
        roof = [g for g in cap.Faces if isinstance(g.Surface, Part.Plane) and g.BoundBox.ZLength < 1e-7
                and math.hypot(g.CenterOfMass.x, g.CenterOfMass.y) < W.CAP_BORE_R and g.BoundBox.ZMax < f['capz']['top_z'] - .1]
        roof_z = max(g.BoundBox.ZMin for g in roof)
        shortest, longest = f['top'] + W.ROD_TOP_ABOVE[0], f['top'] + W.ROD_TOP_ABOVE[1]
        floats = (roof_z - longest, roof_z - shortest)
        require(floats[0] >= 1 - 1e-6, (f['cap'], 'rod top can touch the cap roof', floats))
        thin = Part.makeCylinder(ROD_D_RANGE[0] / 2, shortest + 30, V(0, 0, -30), V(0, 0, 1))
        grip = cap.common(thin)
        require(grip.Volume > .005, (f['cap'], 'ribs do not catch the shortest, thinnest rod', grip.Volume))
        require(grip.cut(ribs).Volume < EPS, (f['cap'], 'shortest rod touches more than the ribs'))
        fat = Part.makeCylinder(ROD_D_RANGE[1] / 2, longest + 30, V(0, 0, -30), V(0, 0, 1))
        require(cap.common(fat).cut(ribs).Volume < EPS, (f['cap'], 'largest rod touches the bore or roof'))
        stems = [doc.getObject(n).Base for n in refs[family + '_cap']['rib_list']]
        tips = [math.hypot(s.Placement.Base.x, s.Placement.Base.y) - float(s.Radius) for s in stems]
        small, big = ROD_D_RANGE[0] / 2 - max(tips), ROD_D_RANGE[1] / 2 - min(tips)
        require(small >= .05 and big <= .35, (f['cap'], 'rib interference', small, big))
        rib_z0 = ribs.BoundBox.ZMin
        rows[f['cap']] = dict(seat_surface_z_local=f['top'], roof_z_local=round(roof_z, 3),
                              rod_top_range_local=[shortest, longest], float_range_mm=[round(x, 3) for x in floats],
                              rib_start_z_local=round(rib_z0, 3), rib_overlap_with_shortest_rod_mm=round(shortest - rib_z0, 3),
                              rib_interference_mm=[round(small, 3), round(big, 3)], shortest_rod_grip_mm3=round(grip.Volume, 4),
                              seated_gap_mm=round(seat, 5), top_global_mm=f['clamp_z']['top'] + f['capz']['top_z'])
    return rows


# ------------------------------------------------------------------ 11. three identical clamps per rod
def rows_check(clamp_z=None):
    rows = {}
    for family, f in FAM.items():
        z = (clamp_z or {}).get(family, f['clamp_z'])
        require(list(z) == ['bottom', 'middle', 'top'], (family, 'three clamps per rod'))
        for name, agreed in AGREED_ROWS[family].items():
            require(abs(z[name] - agreed) < 1e-6, (family, f'{name} clamp datum moved', z[name], agreed))
        sup = parts[f['support']]
        half = sup.optimalBoundingBox().ZLength / 2
        rib_bb = obj(body_refs(f['support'])['ribs']).optimalBoundingBox()
        tops = [z['top'] + f['top'] + s for s in W.ROD_TOP_ABOVE]
        worst = None
        # The installer sets the rod top 2..10 above the top clamp; the other clamps sit ±2 off their marks (tape).
        for top, L, dz in itertools.product(tops, (ROD_MIN, ROD_MAX), (-TOP_PLACEMENT_TOL, 0., TOP_PLACEMENT_TOL)):
            bottom = top - L
            for name, zc in z.items():
                c = zc + (dz if name != 'top' else 0.)
                margin = min(c + rib_bb.ZMin - bottom, top - (c + rib_bb.ZMax))
                require(margin >= 0, (family, name, 'support ribs not fully on the rod', round(margin, 3), dict(L=L, top=top, dz=dz)))
                worst = margin if worst is None else min(worst, margin)
        require(z['middle'] - half > z['bottom'] + half and z['top'] - half > z['middle'] + half, (family, 'drums overlap'))
        rows[family] = dict(clamp_centres_z=z, drum_z=[[round(c - half, 3), round(c + half, 3)] for c in z.values()],
                            rib_zone_local=[round(rib_bb.ZMin, 3), round(rib_bb.ZMax, 3)], worst_rib_margin_on_rod_mm=round(worst, 3),
                            rod_top_above_top_clamp_mm=list(W.ROD_TOP_ABOVE),
                            rod_bottom_below_bottom_clamp_mm=sorted({round(z['bottom'] - half - (t - L), 3) for t in tops for L in (ROD_MIN, ROD_MAX)}),
                            hook_spans_z='computed on the CAD by integrate.py (hook_room_next_to_*_wall_clamps; '
                                         'layout.json rules.wall_clamp_height_windows_z)', wall_plugs_per_wall=15,
                            vertical_hold='friction only (no seat): see manifest vertical_hold')
    return rows


# ------------------------------------------------------------------ 12. drum spacing at 90 mm pitch
def drum_gap(pitch=PITCH):
    rows = {}
    for family, f in FAM.items():
        for label, codes in (('middle', (f['support'], f['front'], f['cover'])), ('top', (f['support'], f['front'], f['cover'], f['cap']))):
            drum = Part.makeCompound([parts[c] for c in codes])
            gap = drum.distToShape(moved(drum, (pitch, 0, 0)))[0]
            require(gap >= 44 - 1e-6, (family, label, 'clamps closer than 44 mm', round(gap, 3), 'pitch', pitch))
            rows[f'{family} {label}'] = round(gap, 4)
    return dict(pitch_mm=pitch, gap_mm=rows)


# ------------------------------------------------------------------ 13. the band support's saddle = the hook clamp's rear
def shared_numbers(acc_values=None):
    """FAILS unless the numbers wall_clamp.py duplicates from accessories.py (saddle bore, wood-grip ribs, bolt axes,
    rear face, front gap, M4 clearance) equal accessories.P as built (cad/accessories/manifest.json) and as in the
    current scripts/accessories.py, and both builders cut their nut pockets with the same scripts/nut_pocket.py.
    2026-10-29: replaces the round front's outline comparison with the hook clamp-front (the round family was dropped;
    the band has no hook counterpart)."""
    acc_manifest = json.loads((ROOT / 'cad/accessories/manifest.json').read_text())
    built = acc_manifest['parameters']
    import accessories                 # module constants only; its build() is not run
    current = accessories.P
    require(accessories.NP is NP, 'accessories.py does not cut its nut pockets with scripts/nut_pocket.py')
    mine = acc_values or W.ACC
    shared = {k: [mine[k], built.get(k), current.get(k)] for k in mine}
    bad = {k: v for k, v in shared.items() if v[1] is None or v[2] is None or abs(v[0] - v[1]) > 1e-9 or abs(v[0] - v[2]) > 1e-9}
    require(not bad, ('wall_clamp ACC differs from the hook clamp (accessories.P built / current)', bad))
    nut = acc_manifest.get('nut_pocket', {})
    require(nut.get('source') == 'scripts/nut_pocket.py' and nut.get('sha256') == manifest['nut_pocket_sha256']
            and abs(nut.get('grip', -1) - NP.NUT_GRIP) < 1e-9,
            ('the hook clamp-rear is not built from the same nut_pocket.py', nut.get('sha256', '')[:12],
             manifest['nut_pocket_sha256'][:12]))
    return dict(shared_numbers=shared, nut_pocket_sha256=manifest['nut_pocket_sha256'][:16], grip=NP.NUT_GRIP)


# ------------------------------------------------------------------ 14. assembly interference
PAIRS = {}      # a pair's outcome, by what the two shapes are: scenes and the negative variant share most pairs


def assembly(bolt_extra=0.):
    def scene(family, kit, top=False):
        support = code_of(family, 'support', kit)
        n = nut_refs(support)
        s = {support: parts[support], 'front': parts[code_of(family, 'front', kit)], 'cover': parts[FAM[family]['cover']],
             'wall-screw': metal['wall-screw'], 'wall-plug': metal['wall-plug'], 'wall': obj(refs['wall'])}
        what = {support: support, 'front': code_of(family, 'front', kit), 'cover': FAM[family]['cover'],
                'wall-screw': 'wall-screw', 'wall-plug': 'wall-plug', 'wall': 'wall'}
        for i in range(2):
            b = metal[f'{kit.lower()}-bolt-{i}']
            if bolt_extra:
                bb = b.BoundBox
                b = b.fuse(Part.makeCylinder(KIT[kit]['d'] / 2, bolt_extra + .1, V((bb.XMin + bb.XMax) / 2, bb.YMin - bolt_extra, 0), V(0, 1, 0)))
            s[f'bolt-{i}'] = b; s[f'nut-{i}'] = metal[f'{kit.lower()}-nut-{i}']
            what[f'bolt-{i}'], what[f'nut-{i}'] = (f'{kit.lower()}-bolt-{i}', bolt_extra), f'{kit.lower()}-nut-{i}'
        if top:
            s['cap'] = parts[FAM[family]['cap']]
            rod_top = FAM[family]['top'] + 6          # nominal: 6 above the top clamp
            s['rod'] = Part.makeCylinder(W.DOWEL_D / 2, rod_top + 40, V(0, 0, -40), V(0, 0, 1))
            what['cap'], what['rod'] = FAM[family]['cap'], ('top rod', family)
        else:
            s['rod'] = obj(refs['rod'])
            what['rod'] = 'rod'
        c = refs[family + '_cover']
        allowed = {frozenset((support, 'rod')): (obj(body_refs(support)['ribs']), '0.2 mm wood-grip rib bite'),
                   frozenset(('cover', 'front')): (Part.makeCompound([obj(x) for g in c['ribs'] for x in g]), 'cover plug ribs'),
                   frozenset(('cap', 'rod')): (obj(refs[family + '_cap']['ribs']), 'cap crush ribs')}
        for i in range(2):
            allowed[frozenset((support, f'nut-{i}'))] = (obj(n['retainers'][i]), 'nut crush ribs')
        return s, allowed, what
    rows, unexpected = {}, []
    for family, kit, top in [(f, k, False) for f in FAM for k in KIT] + [(f, 'M4', True) for f in FAM]:
        s, allowed, what = scene(family, kit, top)
        label = f'{family} {kit}{" top+cap" if top else ""}'
        intended, pairs = [], 0
        for (ka, a), (kb, b) in itertools.combinations(s.items(), 2):
            pairs += 1
            key = frozenset((ka, kb))
            k = (ka, what[ka], kb, what[kb], family)    # the allowed region follows from these too

            def measure():
                v = volume(a, b)
                return v, v >= EPS and key in allowed and a.common(b).cut(allowed[key][0]).Volume < EPS
            if k not in PAIRS:
                PAIRS[k] = measure()
            v, ok = PAIRS[k]
            if v < EPS:
                continue
            if ok:
                intended.append(dict(a=ka, b=kb, volume_mm3=round(v, 4), reason=allowed[key][1]))
            else:
                unexpected.append(dict(scene=label, a=ka, b=kb, volume_mm3=round(v, 4)))
        rows[label] = dict(pairs=pairs, intended=intended)
    require(not unexpected, ('unexpected interference', unexpected))
    return rows


# ------------------------------------------------------------------ run
if '--step-worker' in sys.argv:            # one step_differences() job: print it and stop
    codes = sys.argv[sys.argv.index('--step-worker') + 1].split(',')
    print('STEP-DIFFERENCES ' + json.dumps({code: step_difference(code) for code in codes}), flush=True)
    sys.exit(0)
run('printable_solids_stls_poses_step', printables, lambda: printables({'band-cap': [0, 0, 0]}), 'cap STL checked against mouth-down pose')
run('support_free_print_poses_declared_bridges_only', support_free, lambda: support_free({'band-cap': [0, 0, 0]}),
    'cap printed mouth down')
run('bridge_spans_anchored_or_short_cantilever', bridge_spans,
    lambda: all_fail(lambda: bridge_spans(unstepped_roof, ['band-support']), vertex_roof,
                     lambda: bridge_spans(codes=['band-support'], posed_override={'band-support': spike_roof_solid()}),
                     lambda: bridge_spans(codes=['band-support'], posed_override={'band-support': cantilever_tip_solid()})),
    'nut roof without the stepped bridge (plain hex around the hole); a 7.2100001 mm vertex roof; '
    'a valid solid with a 2e-6 mm spike to a 7.217 mm chord; a valid solid with a cantilever tip 1.010 mm out')
run('wall_screw_head_clearance_0_3_with_3deg_tilt', head_clearance, lambda: head_clearance(floor_shift=.25),
    'recess floor at Y 5.5 (the first agreement number)')
run('wall_screw_tilt_bound_3deg', tilt_bound, lambda: tilt_bound(4.), 'screw tilted 4°')
run('fischer_length_spax_5x50_duopower_6x30', fischer, lambda: fischer(40.), 'SPAX 5 x 40')
run('clamp_bolt_reach_past_nut_5mm_off_wall', bolt_reach, lambda: bolt_reach(25.), 'M4 x 25')
run('nut_pockets_grip_ribs_ramps_lead_in_ligament_seat_coupon', nut_pockets, lambda: nut_pockets(old_loose_pocket()),
    "the first printed pocket (R0.4 ribs, 0.18 grip): Andrey's loose nut")
run('front_slides_on_over_rod', front_slides_on, lambda: all_fail(lambda: front_slides_on(23.4),
                                                           lambda: front_slides_on(fronts=tall_front())),
    'rod Ø23.4 (wider than the 23 mm mouth); a lug 45 mm up into the rod lane')
if FULL:
    run('full_reference_mismatch_fails_its_gate', mismatch_selftest)
run('cover_seated_plugs_grip_and_clear_heads', cover_fit, lambda: cover_fit(trimmed_ribs()), 'band cover ribs trimmed to 0.05 crush')
run('top_cap_ribs_catch_shortest_rod_float_1_9', cap_check, lambda: cap_check(2.), 'cap ribs 2 mm higher')
run('three_identical_clamps_named_datums_ribs_on_rod', rows_check,
    lambda: rows_check({'band': dict(bottom=20., middle=760., top=1480.)}), 'middle clamp moved to z 760')
run('drums_44mm_apart_at_90mm_pitch', drum_gap, lambda: drum_gap(80.), '80 mm pitch')
run('shared_numbers_match_hook_clamp', shared_numbers, lambda: shared_numbers(dict(W.ACC, BoltX=16.6)), 'bolt x 16.6')
run('assembly_interference', assembly, lambda: assembly(6.), 'M4 x 26 (tip 1 mm into the wall)')

failed = [k for k, r in results.items() if r['status'] == 'FAIL']
report = dict(status='FAIL' if failed else 'PASS', failed=failed, checks=results, retired=manifest['retired'],
              build_source_sha256=manifest['build_source_sha256'],
              check_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              native_model_sha256=hashlib.sha256((CAD / 'wall-clamp.FCStd').read_bytes()).hexdigest(),
              freecad_version=A.Version(), seconds=round(time.time() - T0, 1),
              vertical_hold=manifest['vertical_hold'], band_strength=manifest['band_strength'],
              unverified=['Clamp friction holding the rod vertically (no seat): needs a sustained pull-down test',
                          'Physical fit, nut and cover retention, cap grip', 'Bridge quality of the stepped nut roofs',
                          'Wall-plug hold and PETG creep under the single wall screw', 'Load, creep and durability'],
              scope='Digital geometry only. Unprinted, untested, no load rating.')
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(CAD / 'checks.json', records.write(CAD / 'checks.json', report, ok=not failed, commit=not FULL, default=str)))
A.closeDocument(doc.Name)
print(f"{report['status']}: {len(results) - len(failed)} pass, {len(failed)} fail ({report['seconds']:.1f} s); "
      f"retired: {list(manifest['retired']['checks'])}")
sys.exit(1 if failed else 0)

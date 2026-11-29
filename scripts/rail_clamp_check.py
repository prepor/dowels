"""Audit the RAIL-CLAMP model: the rail pieces and the key coupon (files and fresh builds).

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/rail_clamp_check.py [--full]

Every gate measures built geometry (the saved STEP / STL files and fresh pieces from scripts/rail_clamp.py), and every
gate also runs a NEGATIVE variant, a deliberately wrong input that must fail the same gate; a gate whose negative passes
is a FAIL. Each gate prints its time (AGENTS.md: <= 30 s a gate, <= 2 min the script). --full widens the sweeps (360
instead of 72 directions, a finer roof grid, N up to 40). Writes cad/rail-clamp/checks.json and exits non-zero on any
FAIL. Digital geometry only: unprinted, no load rating; the wall itself (high spots under a web) is not modelled.
"""
import json
import math
import sys
import tempfile
import time
import traceback
from pathlib import Path

T0 = time.time()
FULL = '--full' in sys.argv[1:]
sys.dont_write_bytecode = True
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import MeshPart  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import linprog, nnls  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402
from shapely.geometry.polygon import orient  # noqa: E402

import rail_clamp as R  # noqa: E402
from params import ROD_D_RANGE  # noqa: E402

V = A.Vector
ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/rail-clamp'
manifest = json.loads((CAD / 'manifest.json').read_text())
assert manifest['build_source_sha256'] == R.sha(ROOT / 'scripts/rail_clamp.py'), 'Stale build: run scripts/rail_clamp.py'
assert manifest['params_sha256'] == R.sha(ROOT / 'scripts/params.py'), 'Stale build: params.py changed'
assert manifest['band_support_sha256'] == {k: R.sha(p) for k, p in R.BAND_STEP.items()}, \
    'Stale build: the band support STEP changed (wall_clamp.py), run scripts/rail_clamp.py'
PARTS = manifest['parts']

SIGMA_HANG = 15.0         # MPa von Mises in the tongue's neck at 3 x the hanging piece's weight (yield ~50: 3.3 on that)
LOOSE = 0.20              # mm a side: captivity is shown on this loose envelope (every real fit is tighter)
HANG_FIT = 0.05           # mm a side: the hanging check needs a gap to find the first contact (press fits have none)
TIP_MIN = 0.15            # mm: the tongue's tip must never bear (only the flanks fit)
HANG_FACTOR = 3.0
DROOP_LIM = 1.5           # deg: a hanging piece turns at most this much before the knob holds it
WALL_MIN, ROOF_MIN = 2.0, 2.5     # mm: socket wall to the web faces; socket roof, measured on the finished solid
RIB_BITE_MAX = 60.0       # mm³ per station: a Ø22.2 rod touches its saddle only through the crossed wood-grip ribs
EPS = 1e-3                # mm³: below this an overlap is a contact
DIRECTIONS = 360 if FULL else 72
ROOF_GRID = .25 if FULL else .5
results = {}


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def gate(positive, negative=None, label=''):
    rec = {}
    try:
        rec.update(status='PASS', evidence=positive())
    except AssertionError as exc:
        rec.update(status='FAIL', error=str(exc)[:1500])
    except Exception as exc:  # noqa: BLE001
        rec.update(status='FAIL', error='gate crashed: ' + repr(exc), traceback=traceback.format_exc())
    if negative is not None:
        try:
            negative()
            rec['negative'] = dict(variant=label, failed_as_required=False)
            rec['status'] = 'FAIL'
            rec.setdefault('error', 'negative variant passed: the gate cannot fail')
        except AssertionError as exc:
            rec['negative'] = dict(variant=label, failed_as_required=True, message=str(exc)[:500])
        except Exception as exc:  # noqa: BLE001
            rec['negative'] = dict(variant=label, failed_as_required=False, crashed=repr(exc))
            rec['status'] = 'FAIL'
            rec.setdefault('error', 'negative variant crashed instead of failing the gate')
    return rec


def run(name, positive, negative=None, label=''):
    t = time.time()
    rec = gate(positive, negative, label)
    rec['seconds'] = round(time.time() - t, 2)
    results[name] = rec
    neg = rec.get('negative', {})
    print(f"{rec['status']} {name} ({rec['seconds']:.1f} s)",
          rec.get('error', '')[:300] if rec['status'] == 'FAIL' else '',
          f"| negative [{label}] fails: {neg['message'][:110]}" if neg.get('failed_as_required') else '', flush=True)


# ---------------------------------------------------------------- shared builds (timed)
t = time.time()
SEC = R.sec_of()
PAIRS, PLATE = R.coupon(sec=SEC)
WALL = R.wall_pieces()
PIECES = {sp['code']: (sp, R.piece(sp)) for sp in WALL}
KNOB_SP, SOCK_SP = WALL[0], WALL[1]
SEAM = KNOB_SP['x1']
# the real seam of the wall as a "pair" in the coupon's frame (seam at x = 0)
REAL = dict(fit=R.FIT, name=f'rail {KNOB_SP["code"]} | {SOCK_SP["code"]}',
            knob_solid=R.moved(PIECES[KNOB_SP['code']][1], -SEAM), socket_solid=R.moved(PIECES[SOCK_SP['code']][1], -SEAM))
PAIRS_ALL = [dict(p, name=f"coupon {p['tag']}") for p in PAIRS] + [dict(REAL, ribs=False)]
print(f'build: coupon + {len(PIECES)} rail pieces, N = {R.N}, section {R.SECTION} ({time.time() - t:.1f} s)', flush=True)


# ---------------------------------------------------------------- helpers
def key_plane(sec):
    return R.WALL_Y + (sec['key_d'] - R.ROOF_CLEAR) / 2          # mid-depth of the knob


def section_face(shape, y):
    wires = shape.slice(V(0, 1, 0), y)
    require(wires, ('empty section', y))
    return Part.makeFace(wires, 'Part::FaceMakerBullseye')


def mesh_arrays(shape=None, stl=None, tol=.02):
    """(points, triangles) as numpy arrays: from a shape's tessellation, or from an STL."""
    if stl:
        pts, tris = Mesh.Mesh(str(stl)).Topology
    else:
        pts, tris = shape.tessellate(tol)
    return np.array([[p.x, p.y, p.z] for p in pts]), np.array(tris, dtype=int)


def bridges_to_print(bridges, t):
    """Model bridge boxes into the print pose: rotate +90° about x ((x, y, z) -> (x, -z, y)), then translate by t."""
    out = []
    for b in bridges:
        x0, x1, z0, z1 = b['box']
        out.append(dict(b, X=(x0 + t[0], x1 + t[0]), Y=(-z1 + t[1], -z0 + t[1]), Z=b['y'] + t[2]))
    return out


def support_free(P, T, bridges):
    """Every facet above the bed facing down more than 45° must be a horizontal facet on a declared bridge."""
    tri = P[T]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area2 = np.linalg.norm(n, axis=1)
    keep = area2 > 1e-12
    tri, n = tri[keep], n[keep] / area2[keep, None]
    vol = np.einsum('ij,ij->i', tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    require(vol > 0, ('facets not oriented outward', vol))
    require(abs(tri[:, :, 2].min()) < 1e-6, ('not on the bed', float(tri[:, :, 2].min())))
    down = (n[:, 2] < -math.cos(math.radians(45)) - .01) & (tri[:, :, 2].min(1) > .01)
    bad, used = [], set()
    for i in np.nonzero(down)[0]:
        c = tri[i].mean(0)
        hit = None
        if abs(n[i, 2] + 1) < 1e-3:
            for j, b in enumerate(bridges):
                if abs(c[2] - b['Z']) < 2e-3 and b['X'][0] <= c[0] <= b['X'][1] and b['Y'][0] <= c[1] <= b['Y'][1]:
                    hit = j
                    break
        if hit is None:
            bad.append((round(float(c[0]), 2), round(float(c[1]), 2), round(float(c[2]), 2), round(float(n[i, 2]), 3)))
        else:
            used.add(hit)
    require(not bad, (f'{len(bad)} undeclared overhang facets (x, y, z, n_z), first:', bad[:6]))
    unused = [bridges[j]['name'] for j in range(len(bridges)) if j not in used]
    require(not unused, ('declared bridges with no downward facet (declaration out of date):', unused[:6]))
    return dict(facets=int(len(tri)), downward_on_bridges=int(down.sum()), bridges=len(bridges))


def fingerprint(shape):
    """Volume, area, centre of mass and inertia tensor about it (solids combined by the parallel-axis rule)."""
    sol = shape.Solids
    vol = sum(x.Volume for x in sol)
    com = sum((x.CenterOfMass * x.Volume for x in sol), V(0, 0, 0)) * (1 / vol)
    I = np.zeros((3, 3))
    for x in sol:
        m = x.MatrixOfInertia
        d = np.array(x.CenterOfMass - com)
        I += np.array([[m.A11, m.A12, m.A13], [m.A21, m.A22, m.A23], [m.A31, m.A32, m.A33]]) + \
            x.Volume * (d @ d * np.eye(3) - np.outer(d, d))
    return vol, sum(x.Area for x in sol), np.array(com), I


def same(a, b):
    """Same solid in the same place: volume and area to 1e-6 relative, centre of mass to 1e-4 mm, inertia tensor to
    1e-6 of its largest entry (a STEP round trip stays within 3e-8; a 0.02 mm fit change moves the volume 1e-4)."""
    va, aa, ca, ia = fingerprint(a)
    vb, ab, cb, ib = fingerprint(b)
    devs = [abs(va - vb) / vb, abs(aa - ab) / ab, float(np.abs(ca - cb).max()) / 100, float(np.abs(ia - ib).max()) / np.abs(ib).max()]
    return max(devs) <= 1e-6, max(devs)


def fresh_parts():
    """Every exported part, rebuilt now, in model coordinates."""
    out = {f'rail-{sp["code"].lower()}': shape for sp, shape in PIECES.values()}
    out['rail-key-coupon'] = Part.makeCompound(PLATE)
    return out


# ---------------------------------------------------------------- gates
def outputs_current(fresh=None, stl_files=None):
    """Every STEP holds the current build (a geometric fingerprint per solid: volume, area, centre of mass, inertia
    tensor), and every STL is byte-identical to a fresh mesh of it (sha256; the mesher is deterministic). The manifest
    lists exactly these parts. stl_files: name -> path, to test other files than the committed ones."""
    if fresh is None:
        fresh = fresh_parts()
        require(set(fresh) == set(PARTS), ('part list', sorted(set(fresh) ^ set(PARTS))))
    ev = {}
    key = lambda s: (round(s.CenterOfMass.z, 3), round(s.CenterOfMass.x, 3))  # noqa: E731
    with tempfile.TemporaryDirectory() as d:
        for name, shape in fresh.items():
            rec = PARTS[name]
            step = Part.read(str(ROOT / rec['step']))
            require(len(step.Solids) == len(shape.Solids), (name, 'solid count', len(step.Solids), len(shape.Solids)))
            for a, b in zip(sorted(step.Solids, key=key), sorted(shape.Solids, key=key)):
                ok, dev = same(a, b)
                require(ok, (name, 'STEP differs from the current build (fingerprint)', round(dev, 4)))
            posed, _ = R.print_pose(shape)
            p = Path(d) / f'{name}.stl'
            MeshPart.meshFromShape(Shape=posed, **R.MESH).write(str(p))
            got = R.sha(p)
            on_disk = R.sha((stl_files or {}).get(name, ROOT / rec['stl']))
            require(got == on_disk == rec['stl_sha256'], (name, 'STL is not the current build (sha256)'))
            ev[name] = got[:12]
    return ev


def outputs_negative():
    """Both paths must reject: (1) the coupon STEP against a plate with one stub rebuilt at another fit; (2) the right
    coupon geometry against an STL copy with one byte changed (the sha256 path)."""
    plate = list(PLATE)
    plate[3] = R.moved(R.piece(PAIRS[1]['socket'], fit=.12, sec=SEC), *PAIRS[1]['plate_offsets']['socket'])
    msgs = []
    with tempfile.TemporaryDirectory() as d:
        bad = Path(d) / 'tampered.stl'
        data = bytearray((ROOT / PARTS['rail-key-coupon']['stl']).read_bytes())
        data[100] ^= 1                                       # inside the first facet
        bad.write_bytes(bytes(data))
        cases = (lambda: outputs_current({'rail-key-coupon': Part.makeCompound(plate)}),
                 lambda: outputs_current({'rail-key-coupon': Part.makeCompound(PLATE)}, {'rail-key-coupon': bad}))
        for case in cases:
            try:
                case()
            except AssertionError as exc:
                msgs.append(str(exc)[:90])
                continue
            return 'a negative case passed'
    raise AssertionError(' | '.join(msgs))


def support_free_files(stls=None):
    """Every print file as printed: the STL in its print pose, against the manifest's declared bridges."""
    ev = {}
    for name, rec in PARTS.items():
        P, T = mesh_arrays(stl=(stls or {}).get(name, ROOT / rec['stl']))
        ev[name] = support_free(P, T, bridges_to_print(rec['bridges'], rec['print_translation']))
    return ev


def support_free_negative():
    """rail-s3e with a Ø3 cross hole through a web (its axis lies flat in the print pose: an undeclared overhang)."""
    sp, shape = PIECES[SOCK_SP['code']]
    x = sp['grooves'][0] + 6
    bad = shape.cut(Part.makeCylinder(1.5, 2 * R.HH + 2, V(x, R.WALL_Y + 3, -R.HH - 1), V(0, 0, 1)))
    posed = bad.copy()
    posed.rotate(V(0, 0, 0), V(1, 0, 0), R.PRINT_ROTATION[0])
    posed.translate(V(*PARTS['rail-s3e']['print_translation']))
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / 'bad.stl'
        MeshPart.meshFromShape(Shape=posed, **R.MESH).write(str(p))
        return support_free_files({'rail-s3e': p})


def past_seam(length=40.0, half=20.0):
    """A box from just past the seam (x = 0.05) into the socket piece, over the whole depth."""
    return Part.makeBox(length, R.RAIL_D + 4, 2 * half, V(.05, R.WALL_Y - 2, -half))


def key_parts(p):
    """Sections at the knob's mid-depth: the knob piece K, the socket piece S, and the knob alone (past the seam)."""
    yk = key_plane(SEC)
    return yk, section_face(p['knob_solid'], yk), section_face(p['socket_solid'], yk), \
        section_face(p['knob_solid'].common(past_seam()), yk)


def along(face, m, nrm, yk):
    """Signed positions (along the unit normal nrm, from the point m in x-z) where a line through m crosses a face's
    boundary."""
    line = Part.makeLine(V(m[0] - 2 * nrm[0], yk, m[1] - 2 * nrm[1]), V(m[0] + 2 * nrm[0], yk, m[1] + 2 * nrm[1]))
    hits = line.section(Part.Compound(face.Edges)).Vertexes
    return [(v.Point.x - m[0]) * nrm[0] + (v.Point.z - m[1]) * nrm[1] for v in hits]


def key_fit(pairs=None):
    """Flat-flank fit per variant, measured on the built pieces at the tongue's mid-depth: the signed gap from the
    tongue's flank to the socket's flank along the flank normal (negative = press) at mid-flank, and at each crush rib
    (fit - rib protrusion); the tip never bears (>= 0.15); socket walls to the web faces >= 2.0."""
    ev = {}
    for p in pairs or PAIRS_ALL:
        fit = p['fit']
        yk, K, S, kn = key_parts(p)
        gaps, ribs = [], []
        for a, b, nrm in R.flanks(0.0, SEC):
            for f in (.5,) + (R.RIB['at'] if p.get('ribs') else ()):
                m = (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
                tk = min(along(kn, m, nrm, yk), key=abs)
                ts = min(along(S, m, nrm, yk), key=abs)
                (gaps if f == .5 else ribs).append(ts - tk)
        require(all(abs(g - fit) < 3e-3 for g in gaps), (p['name'], 'flank gap', [round(g, 4) for g in gaps], 'expected', fit))
        if p.get('ribs'):
            want = fit - R.RIB['protrude']
            require(all(abs(g - want) < 3e-3 for g in ribs), (p['name'], 'rib interference', [round(g, 4) for g in ribs]))
        tip = (SEC['length'], 0.0)
        tip_gap = min(along(S, tip, (1.0, 0.0), yk), key=abs) - min(along(kn, tip, (1.0, 0.0), yk), key=abs)
        require(tip_gap >= TIP_MIN, (p['name'], 'tongue tip bears', round(tip_gap, 3)))
        r = SEC['tip'] + .5
        zone = section_face(Part.makeBox(SEC['length'] + 1, R.RAIL_D + 4, 2 * r, V(.05, R.WALL_Y - 2, -r)), yk)
        vb = zone.cut(S).optimalBoundingBox()
        wall = SEC['web_h'] / 2 - max(abs(vb.ZMin), abs(vb.ZMax))
        require(wall >= WALL_MIN, (p['name'], 'socket wall to the web faces', round(wall, 3), '<', WALL_MIN))
        ev[p['name']] = dict(flank_gap=[round(g, 4) for g in gaps], rib_gap=[round(g, 4) for g in ribs] or None,
                             tip_gap=round(tip_gap, 3), wall_to_web_face=round(wall, 3))
    return ev


def key_fit_negative():
    """The design pair's socket rebuilt at 0.00 while the gate expects -0.05."""
    p = dict(PAIRS_ALL[1])
    require(abs(p['fit'] + .05) < 1e-9, ('the second coupon pair should be the -0.05 design fit', p['fit']))
    p['socket_solid'] = R.piece(p['socket'], fit=0.0, sec=SEC)
    return key_fit([p])


def flank_angle(sec=None):
    sec = sec or SEC
    return math.atan2(sec['tip'] - sec['neck'], sec['length'])


def loose(p, sec=None):
    """The pair with its socket rebuilt at the loose envelope (captivity must not rest on the press)."""
    sec = sec or SEC
    q = dict(p)
    if 'socket' in p:
        q['socket_solid'] = R.piece(p['socket'], fit=LOOSE, sec=sec)
    else:                                                          # the real seam
        q['socket_solid'] = R.moved(R.piece(SOCK_SP, fit=LOOSE, sec=sec), -SEAM)
    return q


def captive(pairs=None, directions=None):
    """Captive in the wall plane, shown on the loose envelope: the socket at +0.20 a side, moved in every direction
    by 0.20 / sin(flank angle) + 0.1 (the most a flank lets it travel before it bears), always hits the tongue piece:
    only +-y frees it (the assembly direction)."""
    ev = {}
    for p in pairs or [loose(q) for q in PAIRS_ALL]:
        _, K, S, _ = key_parts(p)
        d = LOOSE / math.sin(flank_angle()) + .1        # a flank closes its gap g after g / sin(angle) of pull
        n = directions or DIRECTIONS
        free = []
        for i in range(n):
            a = 2 * math.pi * i / n
            m = S.copy()
            m.translate(V(d * math.cos(a), 0, d * math.sin(a)))
            if m.common(K).Area < 1e-6:
                free.append(round(math.degrees(a), 1))
        require(not free, (p['name'], 'not captive: free directions (deg) at', round(d, 3), 'mm:', free[:8]))
        ev[p['name']] = dict(envelope=LOOSE, translation=round(d, 3), directions=n, free=0)
    return ev


def captive_negative():
    """Parallel flanks (tip = neck): a plain tab, it must slide out along +x."""
    sec = R.sec_of(tip=SEC['neck'])
    p = dict(PAIRS_ALL[0])
    p['knob_solid'] = R.piece(p['knob'], fit=p['fit'], sec=sec)
    return captive([loose(p, sec)], directions=36)


def footprint(grow, y0, h):
    f = R.tongue_face(0.0, SEC, grow)
    f.translate(V(0, y0, 0))
    return f.extrude(V(0, h, 0)).common(past_seam(30, 15))


def roof_clearance(pairs=None):
    ev = {}
    for p in pairs or PAIRS_ALL:
        box = footprint(min(p['fit'], 0.0) - .05, R.WALL_Y - 1, R.RAIL_D + 2)    # inside any press of the socket wall
        top = p['knob_solid'].common(box).optimalBoundingBox().YMax
        roof = p['socket_solid'].common(box).optimalBoundingBox().YMin
        gap = roof - top
        require(gap >= R.ROOF_CLEAR - 1e-6, (p['name'], 'roof clearance', round(gap, 4), 'below', R.ROOF_CLEAR))
        require(abs(roof - (R.WALL_Y + SEC['key_d'])) < 1e-6, (p['name'], 'socket roof off the declared bridge', roof))
        ev[p['name']] = dict(knob_top_Y=round(top - R.WALL_Y, 3), roof_Y=round(roof - R.WALL_Y, 3), gap=round(gap, 3))
    return ev


def roof_negative():
    p = dict(PAIRS_ALL[1])
    p['knob_solid'] = R.piece(p['knob'], fit=p['fit'], roof_clear=0.0, sec=SEC)
    return roof_clearance([p])


def roof_thickness(pairs=None, grid=None):
    """The socket roof measured on the finished solid, groove included: rays along y over the socket void's footprint
    (inside it by 0.05), from the void's top to the first exit of material."""
    grid = grid or ROOF_GRID
    ev = {}
    for p in pairs or PAIRS_ALL:
        fit = p['fit']
        shape = p['socket_solid'].common(Part.makeBox(20, R.RAIL_D + 4, 14, V(-1, R.WALL_Y - 2, -7)))   # the key's end
        foot = footprint(fit - .05, R.WALL_Y + 1, .01)
        bb = foot.optimalBoundingBox()
        y0, y1 = R.WALL_Y + SEC['key_d'] - .01, R.ROOM_Y + 1
        worst = (1e9, None)
        for x in np.arange(bb.XMin, bb.XMax + 1e-9, grid):
            for z in np.arange(bb.ZMin, bb.ZMax + 1e-9, grid):
                if not foot.isInside(V(float(x), R.WALL_Y + 1.005, float(z)), 1e-6, True):
                    continue
                seg = shape.common(Part.makeLine(V(float(x), y0, float(z)), V(float(x), y1, float(z))))
                edges = sorted(seg.Edges, key=lambda e: e.BoundBox.YMin)
                require(edges and abs(edges[0].BoundBox.YMin - (y0 + .01)) < 1e-4, ('no roof above the socket', x, z))
                th = edges[0].BoundBox.YMax - edges[0].BoundBox.YMin
                if th < worst[0]:
                    worst = (th, (round(float(x), 2), round(float(z), 2)))
        require(worst[0] >= ROOF_MIN - 1e-6, (p['name'], 'socket roof', round(worst[0], 3), 'mm at (x, z)', worst[1],
                                              '<', ROOF_MIN))
        ev[p['name']] = dict(min_roof_mm=round(worst[0], 3), at_xz=worst[1], grid_mm=grid,
                             over_head_mm=round(SEC['web_d'] - SEC['key_d'], 3))
    return ev


def roof_thinning_negative():
    """The real socket piece with its roof shaved from the room side to 2.3 mm over the socket."""
    p = dict(REAL)
    p['socket_solid'] = p['socket_solid'].cut(Part.makeBox(14, 5, 12, V(.5, R.WALL_Y + SEC['key_d'] + 2.3, -6)))
    return roof_thickness([p], grid=.5)


def station_regions(sec):
    """Where the rail must equal the band support: a thin rail fuses the whole support (all of it but the outer 2 mm a
    side, where a web joins; pockets reach |x| 20.66); a flush rail only the transplant masks."""
    y0, h = R.WALL_Y, R.RAIL_D + .01
    if R.is_thin(sec):
        return [Part.makeBox(2 * (R.HW - R.OVERLAP), h, 2 * R.HH + .02, V(-R.HW + R.OVERLAP, y0, -R.HH - .01))]
    (sx, sz), (px, pz) = R.MASK_SADDLE, R.MASK_POCKET
    return [Part.makeBox(2 * (sx - .3), h, 2 * (sz - .05), V(-sx + .3, y0, -sz + .05))] + \
        [Part.makeBox(2 * (px - .2), h, 2 * (pz - .2), V(b - px + .2, y0, -pz + .2)) for b in (-R.BOLT_X, R.BOLT_X)]


_BAND_IN = {}


def station_identical(items=None, strict=0):
    """At every rod the rail equals the band support inside the station region: same fingerprint (volume, area, centre
    of mass, inertia) for every station, and for the first `strict` stations also the symmetric difference decided on
    volumes, |a xor b| = |a| + |b| - 2 |a and b| < 0.001 mm³. The band side is computed once per region."""
    worst, dev_max, n = 0.0, 0.0, 0
    items = items or station_items()
    for i, (name, shape, x, sec) in enumerate(items):
        for k, reg in enumerate(station_regions(sec)):
            key = (R.is_thin(sec), k)
            if key not in _BAND_IN:
                _BAND_IN[key] = R.band_support().common(reg)
            b = _BAND_IN[key]
            a = R.moved(shape, -x).common(reg)
            ok, dev = same(a, b)
            dev_max = max(dev_max, dev)
            require(ok, ('station differs from the band support (fingerprint)', name, x, round(dev, 5)))
            if i < strict:
                d = a.Volume + b.Volume - 2 * a.common(b).Volume
                worst = max(worst, d)
                require(d < EPS, ('station differs from the band support', name, x, round(d, 5)))
            n += 1
    return dict(stations=len(items), regions=n, fingerprint_dev_max=dev_max, strict_stations=strict,
                strict_xor_mm3=round(worst, 6))


def station_items():
    items = [(f'rail-{sp["code"].lower()}', shape, x, SEC) for sp, shape in PIECES.values() for x in sp['rods']]
    items += [('coupon design socket', p['socket_solid'], x, SEC) for p in PAIRS for x in p['socket']['rods']]
    sp = WALL[-1]
    items.append((f'flush {sp["code"]}', R.piece(sp, 'flush'), sp['rods'][1], R.sec_of('flush')))
    return items


def station_negative():
    p = PAIRS[1]
    shifted = R.piece(p['socket'], fit=p['fit'], sec=SEC, station_dx=.1)
    return station_identical([('shifted 0.1', shifted, p['socket']['rods'][0], SEC)])


# ---------------------------------------------------------------- the hanging piece: rigid body on frictionless contacts
def to_poly(face, s):
    """A planar section face (plane y = const) -> shapely polygons in (x - s, z): exterior CCW, holes CW."""
    out = []
    for f in face.Faces:
        outer = [(p.x - s, p.z) for p in f.OuterWire.discretize(Deflection=.005)]
        holes = [[(p.x - s, p.z) for p in w.discretize(Deflection=.005)] for w in f.Wires if not w.isSame(f.OuterWire)]
        out.append(orient(Polygon(outer, holes).buffer(0), 1.0))
    return out


def rings(polys):
    """Vertices and edges (a, b, outward unit normal) of polygons whose material lies left of each edge."""
    V_, E_ = [], []
    for p in polys:
        for ring in [p.exterior] + list(p.interiors):
            pts = np.array(ring.coords)[:-1]
            V_ += [tuple(q) for q in pts]
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                d = b - a
                L = math.hypot(*d)
                if L > 1e-6:
                    E_.append((a, b, np.array([d[1], -d[0]]) / L))
    return np.array(V_), E_


def rot(t):
    return np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])


def drot(t):
    return np.array([[-math.sin(t), -math.cos(t)], [math.cos(t), -math.sin(t)]])


def gaps(VA, EA, VB, EB, q, reach=.6):
    """Vertex-on-edge gaps g >= 0 between the fixed piece A and the hanging piece B moved by q = (dx, dz, theta)
    (B's points p -> R(theta) p + (dx, dz)), each with its gradient in q, the contact point and the unit direction of
    the force that A puts on B there (the edge's normal: a corner on a flat face pushes along the face's normal)."""
    out = []
    R_, dR = rot(q[2]), drot(q[2])
    for v0 in VB:                                              # B's corners on A's edges
        v = R_ @ v0 + q[:2]
        for a, b, n in EA:
            d = b - a
            t = (v - a) @ d / (d @ d)
            if -1e-6 <= t <= 1 + 1e-6:
                g = (v - a) @ n
                if -.05 <= g <= reach:
                    out.append(dict(g=g, grad=np.array([n[0], n[1], n @ (dR @ v0)]), point=v, dir=n))
    for a0, b0, n0 in EB:                                      # A's corners on B's edges
        a, b, n = R_ @ a0 + q[:2], R_ @ b0 + q[:2], R_ @ n0
        d = b - a
        for v in VA:
            t = (v - a) @ d / (d @ d)
            if -1e-6 <= t <= 1 + 1e-6:
                g = (v - a) @ n
                if -.05 <= g <= reach:
                    out.append(dict(g=g, grad=np.array([-n[0], -n[1], (-(dR @ a0)) @ n + (v - a) @ (dR @ n0)]),
                                    point=v, dir=-n))
    return out


def overlap(Ap, Bp, q):
    from shapely import affinity
    mb = [affinity.translate(affinity.rotate(b, math.degrees(q[2]), origin=(0, 0)), q[0], q[1]) for b in Bp]
    return sum(a.intersection(b).area for a in Ap for b in mb)


def rest_pose(Ap, Bp, cg, cap=math.radians(3.0), step=(.02, .02, math.radians(.05)), iters=800):
    """The frictionless (mu = 0) resting pose of B: the lowest centre of gravity reachable without overlap, found by
    sequential linear programming on the vertex-on-edge gaps (each step accepted only if the true polygon overlap
    stays ~0); then the contact forces from the equilibrium (non-negative multipliers). No pinned point is assumed."""
    VA, EA = rings(Ap)
    VB, EB = rings(Bp)
    q, tmax = np.zeros(3), np.array(step)
    tr = tmax.copy()
    for _ in range(iters):
        C = gaps(VA, EA, VB, EB, q)
        c = np.array([0.0, 1.0, (drot(q[2]) @ cg)[1]])         # d z_cg / d q
        G = np.array([k['grad'] for k in C]) if C else np.zeros((0, 3))
        res = linprog(c, A_ub=-G if C else None, b_ub=np.array([k['g'] for k in C]) if C else None,
                      bounds=[(-tr[i], tr[i]) for i in range(3)], method='highs')
        require(res.status == 0, ('LP', res.message))
        dq = res.x
        if c @ dq > -1e-10:
            break
        if overlap(Ap, Bp, q + dq) > 1e-5:
            tr = tr / 2
            if tr[2] < 1e-9:
                break
            continue
        q = q + dq
        tr = np.minimum(tr * 1.5, tmax)
        if abs(q[2]) > cap or abs(q[0]) > 3 or abs(q[1]) > 3:
            return dict(rest=False, q=q)
    C = [k for k in gaps(VA, EA, VB, EB, q) if k['g'] < 2e-3]
    c = np.array([0.0, 1.0, (drot(q[2]) @ cg)[1]])
    if not C:
        return dict(rest=False, q=q)
    lam, resid = nnls(np.array([k['grad'] for k in C]).T, c)
    return dict(rest=resid < 1e-3, q=q, residual=resid, overlap=overlap(Ap, Bp, q),
                contacts=[dict(k, lam=l) for k, l in zip(C, lam) if l > 1e-6])


def friction_needed(Ap, Bp, cg, q):
    """The smallest Coulomb mu that would let B stand still at pose q with the contacts present there."""
    VA, EA = rings(Ap)
    VB, EB = rings(Bp)
    C = [k for k in gaps(VA, EA, VB, EB, q) if k['g'] < 2e-3]
    c = np.array([0.0, 1.0, (drot(q[2]) @ cg)[1]])
    R_ = rot(q[2])
    N, T = [], []
    for k in C:
        p_loc = R_.T @ (k['point'] - q[:2])
        J = np.c_[np.eye(2), drot(q[2]) @ p_loc]
        tau = np.array([-k['dir'][1], k['dir'][0]])
        N.append(J.T @ k['dir'])
        T.append(J.T @ tau)
    m = len(C)

    def feasible(mu):
        A_eq = np.hstack([np.array(N).T, np.array(T).T])        # sum lam N + t T = c
        A_ub = np.vstack([np.hstack([-mu * np.eye(m), np.eye(m)]), np.hstack([-mu * np.eye(m), -np.eye(m)])])
        r = linprog(np.zeros(2 * m), A_ub=A_ub, b_ub=np.zeros(2 * m), A_eq=A_eq, b_eq=c,
                    bounds=[(0, None)] * m + [(None, None)] * m, method='highs')
        return r.status == 0
    if not m or not feasible(10.0):
        return float('inf')
    lo, hi = 0.0, 10.0
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if feasible(mid) else (mid, hi)
    return hi


def key_section_polys(shape, s, sec):
    yk = R.WALL_Y + (sec['key_d'] - R.ROOF_CLEAR) / 2
    crop = shape.common(Part.makeBox(50, R.RAIL_D + 4, 30, V(s - 25, R.WALL_Y - 2, -15)))
    return to_poly(Part.makeFace(crop.slice(V(0, 1, 0), yk), 'Part::FaceMakerBullseye'), s)


def hang_on_tongue(knob_piece=None, sock_piece=None, sec=None, fit=None):
    """The next piece hangs on the tongue while its holes are marked, its far end left free. A rigid body in the wall
    plane on frictionless contacts (the worst case: friction only stops it earlier): it settles where its centre of
    gravity is lowest without overlap. That rest pose must exist within DROOP_LIM, and the tongue's neck root (x =
    seam) must carry the contact forces there (3 x the piece's weight, actual flank normals) within SIGMA_HANG von
    Mises. Also reported: the friction the old pinned-corner pose would need, and the looser +0.20 envelope."""
    sec = sec or SEC
    fit = HANG_FIT if fit is None else fit
    A_ = knob_piece or PIECES[KNOB_SP['code']][1]
    B_ = sock_piece or R.piece(SOCK_SP, fit=fit)
    s = SEAM
    Ap, Bp = key_section_polys(A_, s, sec), key_section_polys(B_, s, sec)
    cg = np.array([B_.CenterOfMass.x - s, B_.CenterOfMass.z])
    r = rest_pose(Ap, Bp, cg)
    require(r['rest'], ('no rest pose at mu = 0: the piece keeps turning or slides out', np.round(r['q'], 3).tolist()))
    theta = -math.degrees(r['q'][2])
    require(0 <= theta <= DROOP_LIM, ('droop', round(theta, 3), 'deg'))
    W_ = HANG_FACTOR * B_.Volume * R.RHO * 9.81e-3
    t_k = sec['key_d'] - R.ROOF_CLEAR
    A_n, S_n = 2 * sec['neck'] * t_k, t_k * (2 * sec['neck']) ** 2 / 6
    Nx = Vz = M = 0.0
    contacts = []
    for k in r['contacts']:
        f_on_B = k['lam'] * W_ * k['dir']
        x, z = k['point']
        on_tongue = x > 1e-2
        if on_tongue:                                         # the reaction on the tongue, about its neck root (0, 0)
            fx, fz = -f_on_B
            Nx += fx
            Vz += fz
            M += x * fz - z * fx
        contacts.append(dict(at=(round(float(x), 2), round(float(z), 2)), dir=(round(float(k['dir'][0]), 3),
                        round(float(k['dir'][1]), 3)), force_N=round(float(np.linalg.norm(f_on_B)), 1),
                        on='tongue' if on_tongue else 'end face'))
    sigma, tau = abs(Nx) / A_n + abs(M) / S_n, 1.5 * abs(Vz) / A_n
    vm = math.sqrt(sigma ** 2 + 3 * tau ** 2)
    require(vm <= SIGMA_HANG, ('tongue neck', round(vm, 2), 'MPa von Mises >', SIGMA_HANG))
    # the old model: turned about the seam corner to first contact; could friction hold it there?
    zp = -(sec['web_h'] / 2 - R.GROOVE)
    lo, hi = 0.0, math.radians(3)
    for _ in range(30):
        mid = (lo + hi) / 2
        qm = np.array([-(rot(-mid) @ np.array([0, zp]) - np.array([0, zp]))[0],
                       -(rot(-mid) @ np.array([0, zp]) - np.array([0, zp]))[1], -mid])
        lo, hi = (lo, mid) if overlap(Ap, Bp, qm) > 1e-7 else (mid, hi)
    q1 = np.array([np.array([0, zp]) - rot(-lo) @ np.array([0, zp])][0].tolist() + [-lo])
    mu = friction_needed(Ap, Bp, cg, q1)
    far = B_.optimalBoundingBox().XMax - s
    ev = dict(fit=fit, rest_turn_deg=round(theta, 3), rest_far_end_drop_mm=round(far * math.radians(theta), 2),
              rest_shift_mm=(round(float(r['q'][0]), 3), round(float(r['q'][1]), 3)), contacts=contacts,
              weight_N=round(W_ / HANG_FACTOR, 3), factor=HANG_FACTOR, neck_axial_MPa=round(abs(Nx) / A_n, 2),
              neck_bending_MPa=round(abs(M) / S_n, 2), neck_shear_MPa=round(tau, 2), von_mises_MPa=round(vm, 2),
              pinned_first_contact_deg=round(math.degrees(lo), 3), friction_to_hold_there=round(mu, 2))
    if sock_piece is None:
        lz = R.piece(SOCK_SP, fit=LOOSE)
        rl = rest_pose(key_section_polys(A_, s, sec), key_section_polys(lz, s, sec), cg)
        ev['loose_0.20'] = (f"rests at {-math.degrees(rl['q'][2]):.2f} deg" if rl['rest'] else
                            'no rest pose within 3 deg: hold the far end while marking')
    return ev


def hang_negative():
    """Parallel flanks (a plain tab): the old pinned-corner model holds it, a frictionless contact model must not."""
    sec = R.sec_of(tip=SEC['neck'])
    return hang_on_tongue(R.piece(KNOB_SP, sec=sec), R.piece(SOCK_SP, sec=sec, fit=HANG_FIT), sec)


def assembly(shift_y=0.0):
    """One rail row as installed: the rail pieces, a band-front + band-cover at every rod, a band-cap on every rod (the
    top row carries them) and the rods. Fronts, covers and caps may only touch the rail; a Ø21.5 rod clears the rail
    entirely (only the wood-grip ribs reach inside Ø21.6); a Ø22.2 rod (the thickest pine) touches it only through the
    rib bite, which must exist and stay <= RIB_BITE_MAX per station. Cropped to +-30 mm around each rod (fast)."""
    parts = {k: Part.read(str(ROOT / f'cad/wall-clamp/band-{k}.step')) for k in ('front', 'cover', 'cap')}
    worst, bites = {}, []
    for sp, shape in PIECES.values():
        shape = R.moved(shape, 0, shift_y)
        for x in sp['rods']:
            crop = shape.common(Part.makeBox(60, 60, 60, V(x - 30, R.WALL_Y - 10, -30)))
            for k, part in parts.items():
                v = crop.common(R.moved(part, x)).Volume
                worst[k] = max(worst.get(k, 0.0), v)
                require(v < EPS, (sp['code'], x, f'band-{k} interferes with the rail', round(v, 4)))
            thin = Part.makeCylinder(10.75, 80, V(x, 0, -40), V(0, 0, 1))
            v = crop.common(thin).Volume
            require(v < EPS, (sp['code'], x, 'a Ø21.5 rod hits the rail', round(v, 4)))
            thick = Part.makeCylinder(ROD_D_RANGE[1] / 2, 80, V(x, 0, -40), V(0, 0, 1))
            b = crop.common(thick).Volume
            require(1.0 < b <= RIB_BITE_MAX, (sp['code'], x, 'rib bite of a Ø22.2 rod', round(b, 2)))
            bites.append(b)
    return dict(stations=len(bites), worst_contact_mm3={k: round(v, 6) for k, v in worst.items()},
                rib_bite_mm3=(round(min(bites), 1), round(max(bites), 1)), front_gap_mm=round(R.W.FRONT_BACK - R.W.SUP_FRONT, 2))


def layout(n_max=None, l_max=None):
    ev = {}
    for n in range(1, (n_max or (40 if FULL else 10)) + 1):
        ps = R.wall_pieces(n)
        rods = [x for p in ps for x in p['rods']]
        require(rods == [R.PITCH * i for i in range(n)], (n, 'rods'))
        reach = SEC['length']
        for p in ps:
            printed = p['x1'] - p['x0'] + (reach if p['right'] == 'knob' else 0)
            require(len(p['rods']) <= R.K_MAX and printed <= (l_max or R.L_MAX), (n, p['code'], printed))
        seams = [p['x1'] for p in ps[:-1]]
        gaps = sorted(seams + [g for p in ps for g in p['grooves']])
        require(gaps == [R.PITCH * (i + .5) for i in range(n - 1)], (n, 'a gap without its V-groove', gaps))
        ev[n] = [p['code'] for p in ps]
    types = {n: sorted(set(ev[n])) for n in ev}
    return dict(N=f"1..{n_max or (40 if FULL else 10)}", pieces={k: ev[k] for k in range(1, 11)},
                types_max_n10=max(len(types[k]) for k in range(1, 11)))


# ---------------------------------------------------------------- run
run('outputs_current', outputs_current, outputs_negative, 'STEP: stub refit 0.12; STL: one byte changed')
run('support_free', support_free_files, support_free_negative, 'Ø3 cross hole through a rail-s3e web')
run('key_fit', key_fit, key_fit_negative, 'design socket built at 0.00, declared -0.05')
run('key_captive', captive, captive_negative, 'parallel flanks (no dovetail)')
run('roof_clearance', roof_clearance, roof_negative, 'tongue up to the roof (roof_clear 0)')
run('roof_thickness', roof_thickness, roof_thinning_negative, 'roof shaved to 2.3 mm over the socket')
run('station_identical', lambda: station_identical(strict=1), station_negative, 'support shifted 0.1 mm')
run('hang_on_tongue', hang_on_tongue, hang_negative, 'parallel flanks (held only if a corner were pinned)')
run('assembly', assembly, lambda: assembly(1.5), 'rail moved 1.5 mm toward the room')
run('layout_any_n', layout, lambda: layout(10, 200.0), 'L_MAX 200')

failed = [k for k, v in results.items() if v['status'] != 'PASS']
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(CAD / 'checks.json', records.write(CAD / 'checks.json', dict(
    full=FULL, seconds=round(time.time() - T0, 1), gates=results, failed=failed), ok=not failed, commit=not FULL, default=str)))
print(f"{len(results) - len(failed)}/{len(results)} gates pass, total {time.time() - T0:.1f} s"
      + (f'; FAILED: {failed}' if failed else ''))
sys.exit(1 if failed else 0)

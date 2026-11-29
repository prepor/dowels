"""Audit the new J-hook shapes (scripts/hook_shapes.py): saved files and fresh builds.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/hook_shapes_check.py

Every gate measures built geometry (the saved STEP/STL and fresh solids from hook_shapes.py) and also runs
NEGATIVE variants, deliberately wrong inputs that must fail the same gate; a gate whose negative passes is a
FAIL. Each gate prints its time (AGENTS.md: <= 30 s a gate, <= 2 min the script). Writes
cad/accessories/hook-shapes-checks.json and exits non-zero on any FAIL. Digital geometry only: unprinted,
no load rating.

The gates run on the five parts, and every arm is cleared against the M4 clamp-front and the cover. 2026-10-29 (Andrey): the '-rect' parts, the rectangular and M3 clamp fronts and covers are
dropped; rect_same_arm_as_round went with them (no '-rect' part is left to compare).
"""
import check_runtime  # bound worker pools before loading FreeCAD / numpy

import ast
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

T0 = time.time()
sys.dont_write_bytecode = True
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import numpy as np  # noqa: E402

import hook_shapes as HS  # noqa: E402
from params import BED_X, BED_Y, BED_Z, DOWEL_R  # noqa: E402

V = A.Vector
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
CAD, PRINT = HS.CAD, HS.PRINT
PF, BED, LOCK_Y = HS.PF, HS.BED, HS.LOCK_Y
report = json.loads((CAD / 'hook-shapes.json').read_text())
assert report['source_sha256'] == HS.sha(SCRIPTS / 'hook_shapes.py'), 'Stale build: run scripts/hook_shapes.py'

EPS = 1e-3                  # mm³: below this an overlap is a contact
SIN45 = math.sqrt(.5)       # a face may point down at most 45 deg from vertical: n.z >= -sin 45
BREP_TOL = 1e-9             # on the exact surfaces: strictly 45 deg
STL_TOL_DEG = .02           # float32 STL normals on an exact 45-deg plane (as accessories_check.overhangs)
ROOT_TOL = .005             # root stress may exceed hook-j's x reach/35 by 0.5 % (the arm's root runs out tangent
                            # to the plate front: a sliver of it in a cut moves the front fibre forward)
ALONG_LIMIT = 12.0          # MPa at 5 kg along the layers: ring_holder.LOAD_LIMITS['sigma'], ~1/3 of PETG's 34 MPa
LIP_RISE_MIN = 11.0         # mm: hook-j's lip rises 11 mm above its bowl (z -5 -> +6)
THROAT_SLACK = 2.0          # mm: the throat may be this much smaller than hook-j's 29.1
COVER_SEAM_GAP = .3         # mm: accessories_check.cover_fit: the cover keeps 0.3 mm from the hook
LIFT, COVER_PULL = 50.0, 100.0
# hook-j's own flat roofs, exactly as accessories_check.overhangs declares them (clamp-local, after the setback)
BRIDGES = (('tongue nut-slot roof', lambda p: abs(p[0]) <= 3.292 and 16.29 <= p[1] <= 22.36 and abs(p[2] + 8.2) < 1e-3),
           ('tongue nut bore closure', lambda p: math.hypot(p[0], p[1] - LOCK_Y) <= 1.651 and abs(p[2] + 6) < 1e-3))
results = {}


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def run(name, positive, negatives=()):
    """negatives: [(label, fn)]; each must raise AssertionError."""
    t = time.time()
    rec = {}
    try:
        rec.update(status='PASS', evidence=positive())
    except AssertionError as exc:
        rec.update(status='FAIL', error=str(exc)[:1500])
    except Exception as exc:  # noqa: BLE001
        rec.update(status='FAIL', error='gate crashed: ' + repr(exc), traceback=traceback.format_exc())
    rec['negatives'] = []
    for label, fn in negatives:
        try:
            fn()
            rec['negatives'].append(dict(variant=label, failed_as_required=False))
            rec['status'] = 'FAIL'
            rec.setdefault('error', f'negative variant passed: {label}')
        except AssertionError as exc:
            rec['negatives'].append(dict(variant=label, failed_as_required=True, message=str(exc)[:400]))
        except Exception as exc:  # noqa: BLE001
            rec['negatives'].append(dict(variant=label, failed_as_required=False, crashed=repr(exc)))
            rec['status'] = 'FAIL'
            rec.setdefault('error', f'negative variant crashed: {label}: {exc!r}')
    rec['seconds'] = round(time.time() - t, 2)
    if rec['seconds'] > 30:
        rec.update(status='FAIL', error='gate exceeded 30 s')
    results[name] = rec
    neg = '; '.join(f"[{n['variant']}] {n.get('message', 'PASSED')[:90]}" for n in rec['negatives'])
    print(f"{rec['status']} {name} ({rec['seconds']:.1f} s)", rec.get('error', '')[:400] if rec['status'] == 'FAIL' else '',
          f'| negatives fail: {neg}' if neg else '', flush=True)


def lug(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


# ---------------------------------------------------------------- shared builds (timed)
t = time.time()
CODES = HS.codes()
PART = {code: HS.build_part(shape, reach, rect) for code, shape, reach, rect in CODES}
ROUND = [(c, s, r) for c, s, r, rect in CODES if not rect]
ARM = {c: HS.arm_of(PART[c]) for c, _, _ in ROUND}
REF = {False: Part.read(str(CAD / 'hook-j.step'))}
BASES = {b: Part.read(str(CAD / f'{b}.step')) for b in ('clamp-front',)}
COVERS = {c: Part.read(str(CAD / f'{c}.step')) for c in ('cover',)}
COVER_OF = {'clamp-front': 'cover'}
ROD = Part.makeCylinder(DOWEL_R, 400, V(-200, 0, 0), V(1, 0, 0))
print(f'build: {len(PART)} parts fresh, references read ({time.time() - t:.1f} s)', flush=True)


# ---------------------------------------------------------------- read-only reuse of the existing audits
def pure_function(path, name, extra=None):
    """A top-level function (and the module constants it names) from another script, without importing it
    (an ast read of the named function)."""
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}

    def literal_const(n):      # only UPPER_CASE = <literal> lines that the function names
        names = {t.id for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
        try:
            ast.literal_eval(n.value)
        except ValueError:
            return False
        return names & used and all(x.isupper() for x in names)
    consts = [n for n in tree.body if isinstance(n, ast.Assign) and literal_const(n)]
    ns = dict(math=math, Part=Part, V=V, **(extra or {}))
    exec(compile(ast.Module(body=consts + [fn], type_ignores=[]), str(path), 'exec'), ns)
    return ns[name]


edge_island_vertices = pure_function(SCRIPTS / 'accessories_check.py', 'edge_island_vertices')
lkey_solids = pure_function(SCRIPTS / 'integrate.py', 'lkey_solids')


# ---------------------------------------------------------------- gates
def fresh_stl_sha(shape):
    """sha256 of the STL hook_shapes.export() writes for this solid (its print mesh, written to a scratch file)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'fresh.stl'
        HS.mesh_of(HS.print_pose(shape)).write(str(path))
        return HS.sha(path)


def files_current(parts=None, stl_path=None):
    """STEP = the fresh build; STL = byte for byte the print mesh of the fresh build (sha256), closed, on the bed;
    JSON current; today's hooks untouched. stl_path(code): where to read each STL (negative variants)."""
    parts = parts or PART
    stl_path = stl_path or (lambda code: PRINT / f'{code}.stl')
    ev = {}
    for code, *_ in CODES:
        shape = parts[code]
        step = Part.read(str(CAD / f'{code}.step'))
        require(len(step.Solids) == 1, f'{code}.step: {len(step.Solids)} solids')
        step = step.Solids[0]
        # Same topology, same vertices, same edge lengths: a STEP round trip keeps these exact (its volume
        # integral over the B-spline rounds moves by ~5e-6, so the volume only to 1e-5).
        require([len(step.Faces), len(step.Edges), len(step.Vertexes)] == [len(shape.Faces), len(shape.Edges), len(shape.Vertexes)],
                f'{code}.step is not the current build (topology)')
        va, vb = (np.array([(v.X, v.Y, v.Z) for v in x.Vertexes]) for x in (step, shape))
        near = np.linalg.norm(va[:, None, :] - vb[None, :, :], axis=2)
        dvx = float(max(near.min(0).max(), near.min(1).max()))          # every vertex has its twin
        la, lb = (np.sort([e.Length for e in x.Edges]) for x in (step, shape))
        dl, dv = float(np.abs(la - lb).max()), abs(step.Volume - shape.Volume)
        require(dvx < 1e-6 and dl < 1e-4 and dv < 1e-5 * shape.Volume, f'{code}.step is not the current build '
                f'(vertices {dvx:.2g} mm, edge lengths {dl:.2g} mm, volume {dv:.3f} mm³ off)')
        saved, fresh = HS.sha(stl_path(code)), fresh_stl_sha(shape)
        require(saved == fresh, f'{code}.stl is not the fresh build\'s print mesh (sha256 {saved[:12]}, fresh {fresh[:12]})')
        mesh = Mesh.Mesh(str(stl_path(code)))
        require(mesh.isSolid() and not mesh.hasNonManifolds(), f'{code}.stl is not a closed manifold')
        require(abs(mesh.Volume - shape.Volume) < 2e-3 * shape.Volume, f'{code}.stl volume {mesh.Volume:.0f} vs {shape.Volume:.0f}')
        require(abs(mesh.BoundBox.ZMin) < 1e-6, f'{code}.stl is not on the bed (z min {mesh.BoundBox.ZMin})')
        off = report['parts'][code]['print_translation']
        bb = mesh.BoundBox
        require(abs(bb.ZMax - (23.0 + off[2])) < .01 and abs(bb.YMax - (HS.front_y(shape) + off[1])) < .01
                and abs(bb.YMin - (shape.BoundBox.YMin + off[1])) < 1e-3, f'{code}.stl is not the print pose of the part')
        require(bb.XLength < BED_X and bb.YLength < BED_Y and bb.ZLength < BED_Z, 'bed size')
        ev[code] = dict(step_vertex_dev=dvx, step_edge_length_dev=dl, step_volume_dev=round(dv, 4), stl_sha256=saved,
                        stl_equals_fresh_mesh=True, stl_facets=mesh.CountFacets,
                        size=[round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)])
    # today's hooks: this script never writes them; their STLs are byte-identical to the committed ones (in a checkout:
    # git's HEAD; in a copy of the tree: the ones hook_shapes.py found when it ran). The record says the same in both
    # (identical, and the file's sha256), so it does not depend on where the check ran; the basis is printed.
    def git(*args):
        try:
            r = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True)
        except OSError as exc:
            return False, str(exc)
        return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip()
    ok, msg = git('rev-parse', '--is-inside-work-tree')
    if not ok:
        # a copy of the tree, no git: the STLs hook_shapes.py found when it ran (it never writes them)
        for code in ('hook-j', 'hook-j-deep'):
            now = hashlib.sha256((PRINT / f'{code}.stl').read_bytes()).hexdigest()
            want = report.get('today_hooks_sha256', {}).get(code)
            require(now == want, f'{code}.stl differs from the one hook_shapes.py found (recorded {str(want)[:12]}, now {now[:12]})')
            ev[code + '.stl'] = dict(byte_identical=True, sha256=now[:12])
        print('  today\'s hooks: compared with the STLs hook_shapes.py recorded (not a git checkout)', flush=True)
        return ev
    for code in ('hook-j', 'hook-j-deep'):
        ok, head = git('rev-parse', f'HEAD:./print/accessories/{code}.stl')
        require(ok, f'{code}.stl: no committed file to compare with ({head})')
        ok, now = git('hash-object', str(PRINT / f'{code}.stl'))
        require(ok and head == now, f'{code}.stl differs from the committed file (HEAD {head[:12]}, now {now[:12]})')
        ev[code + '.stl'] = dict(byte_identical=True, sha256=hashlib.sha256((PRINT / f'{code}.stl').read_bytes()).hexdigest()[:12])
    print('  today\'s hooks: compared with the committed files (git HEAD)', flush=True)
    return ev


def files_negative():
    parts = dict(PART); parts['hook-soft-45'] = HS.build_part('soft', 46.0)
    files_current(parts)


def stl_nudged_negative():
    """hook-horn-35.stl with one inner vertex moved 1 µm up wherever it occurs: still a closed manifold with the same
    bounds and (to 1e-6) the same volume, so only the byte comparison with the fresh mesh can catch it."""
    raw = bytearray((PRINT / 'hook-horn-35.stl').read_bytes())
    tri = np.frombuffer(bytes(raw[84:]), dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
    z = tri['v'][:, :, 2]
    k = int(np.argmin(np.abs(z[:, 0] - (z.min() + z.max()) / 2)))       # a vertex mid-height: not on the bounds
    target = tri['v'][k, 0].copy()
    moved = tri.copy()
    hits = np.all(moved['v'] == target, axis=2)
    moved['v'][hits, 2] += np.float32(1e-3)
    raw[84:] = moved.tobytes()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'hook-horn-35.stl'
        path.write_bytes(bytes(raw))
        files_current(stl_path=lambda code: path if code == 'hook-horn-35' else PRINT / f'{code}.stl')


def face_mesh_audit(shape, tol_rel=2e-3, tol_abs=.02):
    """Each face's exact area against its fine tessellation (0.005 mm): a self-overlapping or sloppy round (its
    trim curves off the surface) shows up as a difference; and the solid's tessellated volume."""
    import MeshPart
    worst, tot = (0.0, None), 0.0
    for k, f in enumerate(shape.Faces):
        m = MeshPart.meshFromShape(Shape=f, LinearDeflection=.005, AngularDeflection=.03, Relative=False)
        P = np.array(m.Topology[0]); T = np.array(m.Topology[1])
        a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2
        tot += np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6
        d = abs(area - f.Area) - (tol_rel * f.Area + tol_abs)
        if d > worst[0] or worst[1] is None:
            worst = (d, dict(face=k, surface=f.Surface.TypeId, area=round(f.Area, 3), mesh_area=round(area, 3)))
    return worst, tot


def clean_solid(parts=None):
    """One valid solid, edge tolerances <= 0.001 mm, every face's area = its tessellation's, volume likewise."""
    ev = {}
    for code, s in (parts or PART).items():
        require(s.isValid() and len(s.Solids) == 1, f'{code}: not one valid solid')
        tol = max(e.Tolerance for e in s.Edges)
        require(tol <= 1e-3, f'{code}: an edge tolerance of {tol:.4f} mm (a sloppy round)')
        (excess, face), vol = face_mesh_audit(s)
        require(excess <= 0, f'{code}: face area differs from its tessellation: {face}')
        require(abs(vol - s.Volume) < 2e-4 * s.Volume, f'{code}: tessellated volume {vol:.2f} vs {s.Volume:.2f}')
        ev[code] = dict(max_edge_tolerance=tol, volume=round(s.Volume, 2), tessellated_volume=round(vol, 2))
    return ev


def clean_negative():
    clean_solid({'hook-soft-35 with the concept R3': HS.build_part('soft', 35.0, design=dict(edge_r=3.0))})


def interface_identical(parts=None):
    """Behind the plate front the part IS hook-j: tongue, -0.05 press fit, 0.4 chamfer,
    plate (not rounded), lock bore, nut slot and ramp. The flank fit and the stop measured on the part."""
    parts = parts or PART
    box = Part.makeBox(100, PF - 1e-4 + 50, 100, V(-50, -50, -50))
    ev = {}
    for code, shape, reach, rect in CODES:
        if code not in parts:
            continue
        part = parts[code]
        a, b = part.common(box), REF[rect].common(box)
        xor = a.cut(b).Volume + b.cut(a).Volume
        require(xor < EPS, f'{code}: tongue/plate/lock differ from hook-j by {xor:.4f} mm³')
        flanks = []
        for f in part.Faces:
            if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength > 30:
                n = f.normalAt(0, 0)
                if abs(abs(n.x) - 7 / math.sqrt(58)) < 1e-6:
                    p = f.CenterOfMass
                    flanks.append((119 - 3 * HS.AC.FRONT_SETBACK - 7 * abs(p.x) - 3 * p.y) / math.sqrt(58))
        require(len(flanks) == 2 and all(abs(g + .05) < 1e-6 for g in flanks), f'{code}: flank clearance {flanks}')
        zmin = part.optimalBoundingBox(False, False).ZMin    # the exact surfaces (BoundBox of a B-spline face is loose)
        require(abs(zmin - BED) < 1e-6, f'{code}: stop / bed not at z {BED} (z min {zmin:.6f})')
        ev[code] = dict(xor_mm3=round(xor, 6), flank_clearance=[round(g, 6) for g in flanks], stop_z=BED)
    return ev


def interface_negatives():
    """The concept's R1.5 on the plate's front edges; and the captive nut slot filled."""
    base = HS.base(False)
    edges = [e for e in base.Edges if abs(e.BoundBox.YMin - PF) < 1e-6 and abs(e.BoundBox.YMax - PF) < 1e-6
             and e.BoundBox.ZMin > BED + .01]
    rounded = base.makeFillet(1.5, edges).fuse(HS._ARM[('horn', 35.0, 'null')]).removeSplitter()
    filled = PART['hook-horn-35'].fuse(lug(-3.2, 3.2, 14.6, 19.4, -10.9, -8.3)).removeSplitter()
    return [('plate front edges R1.5 (the concepts)', lambda: interface_identical({'hook-horn-35': rounded})),
            ('nut slot filled', lambda: interface_identical({'hook-horn-35': filled}))]


def brep_overhangs(shape, n=16):
    """Every face, sampled on a 17 x 17 grid of its trimmed domain and refined round its steepest point: points
    off the bed whose normal points down more than 45 deg from vertical, outside hook-j's declared bridges."""
    bad = []
    for k, f in enumerate(shape.Faces):
        # Exact prefilters: a bed face cannot overhang; planar normals are constant; vertical cylinders have
        # horizontal normals. Keep the complete trimmed-domain scan for every remaining face.
        if f.BoundBox.ZMax <= BED + 1e-6:
            continue
        if isinstance(f.Surface, Part.Plane) and f.normalAt(0, 0).z >= -SIN45 - BREP_TOL:
            continue
        if isinstance(f.Surface, Part.Cylinder) and abs(f.Surface.Axis.z) > 1 - 1e-12:
            continue
        u0, u1, v0, v1 = f.ParameterRange
        pts = [(u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * j / n) for i in range(n + 1) for j in range(n + 1)]
        pts = [(u, v) for u, v in pts if f.isPartOfDomain(u, v)]
        if not pts:
            continue
        nz = [f.normalAt(u, v).z for u, v in pts]
        u, v = pts[int(np.argmin(nz))]
        du, dv = (u1 - u0) / n, (v1 - v0) / n
        for _ in range(3):                       # refine round the steepest sample
            cand = [(u + du * a / 2, v + dv * b / 2) for a in (-1, -.5, 0, .5, 1) for b in (-1, -.5, 0, .5, 1)]
            cand = [(a, b) for a, b in cand if u0 <= a <= u1 and v0 <= b <= v1 and f.isPartOfDomain(a, b)]
            u, v = min(cand, key=lambda c: f.normalAt(*c).z)
            du, dv = du / 4, dv / 4
        for uu, vv in pts + [(u, v)]:
            nzz = f.normalAt(uu, vv).z
            if nzz >= -SIN45 - BREP_TOL:
                continue
            p = f.valueAt(uu, vv)
            if p.z <= BED + 1e-6:
                continue                          # the bed
            if nzz < -1 + 1e-9 and any(test((p.x, p.y, p.z)) for _, test in BRIDGES):
                continue
            bad.append(dict(face=k, surface=f.Surface.TypeId, deg_from_horizontal=round(math.degrees(math.acos(-nzz)), 4),
                            at=[round(p.x, 2), round(p.y, 2), round(p.z, 2)]))
            break
    return bad


def stl_overhangs(mesh, off):
    """The printed STL: facets pointing down more than 45 deg (+0.02 float32 band) that are not on the bed and
    not in a declared bridge; and accessories_check's edge islands (vertices that start in air)."""
    P = np.array(mesh.Topology[0]); T = np.array(mesh.Topology[1])
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    n = np.cross(b - a, c - a); area = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(2 * area, 1e-12)
    on_bed = np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2]) < 1e-6
    steep = (nz < -math.sin(math.radians(45 + STL_TOL_DEG))) & ~on_bed & (area > 1e-9)
    bad = []
    for i in np.nonzero(steep)[0]:
        p = (a[i] + b[i] + c[i]) / 3 - np.array(off)
        if nz[i] < -.9999 and any(test(p) for _, test in BRIDGES):
            continue
        bad.append([round(float(q), 2) for q in p])
    islands = [[round(p.x - off[0], 2), round(p.y - off[1], 2), round(p.z - off[2], 2)] for p in edge_island_vertices(mesh)]
    islands = [p for p in islands if not any(test(p) for _, test in BRIDGES)]
    bed_area = float(area[on_bed & (nz < -.9999)].sum())
    return bad, islands, bed_area


def print_pose(shapes=None):
    """Support-free as printed, strictly at 45 deg: on the exact BRep and on the STL."""
    ev = {}
    for code, shape in (shapes or {c: (PART[c], None) for c in PART}).items():
        part, mesh = shape
        bad = brep_overhangs(part)
        require(not bad, f'{code}: BRep faces steeper than 45 deg off the bed: {bad[:3]}')
        if mesh is None:
            mesh = Mesh.Mesh(str(PRINT / f'{code}.stl'))
            off = report['parts'][code]['print_translation']
        else:
            off = HS.pose_offset(part)
        sbad, islands, bed = stl_overhangs(mesh, off)
        require(not sbad, f'{code}: STL facets steeper than 45 deg off the bed: {len(sbad)}, e.g. {sbad[:3]}')
        require(not islands, f'{code}: STL edge islands outside the declared bridges: {islands[:3]}')
        require(bed > 250, f'{code}: bed contact only {bed:.0f} mm²')
        ev[code] = dict(brep_faces=len(part.Faces), stl_facets=mesh.CountFacets, bed_contact_mm2=round(bed))
    return ev


def pose_variant(code, part):
    return {code: (part, HS.mesh_of(HS.print_pose(part)))}


POSE_NEGATIVES = [
    ('nose underside at 44 deg', lambda: print_pose(pose_variant('soft-35 nose 44', HS.build_part('soft', 35.0, design=dict(nose_deg=44.0))))),
    ('a 2 mm shelf off the tip', lambda: print_pose(pose_variant('horn-35 shelf', PART['hook-horn-35'].fuse(
        lug(-3, 3, HS.front_y(PART['hook-horn-35']) - 2, HS.front_y(PART['hook-horn-35']) + 4, -4, -2)).removeSplitter())))]


SEC = {}


def sections(code, part):
    if code not in SEC:
        SEC[code] = HS.Sections(part)
    return SEC[code]


def strength(items=None):
    """Root: the arm_root model on the part, no worse than hook-j's (x reach/35), full root area, the nominal
    reach. Arm: the real moment on the real section, <= ALONG_LIMIT along the layers. The mesh sections are
    checked against BRep slices at the governing cuts."""
    ref = HS.reference()['hook-j']
    ev = {}
    for code, shape, reach, part in (items or [(c, s, r, PART[c]) for c, s, r in ROUND]):
        sec = sections(code, part) if items is None else HS.Sections(part)
        root, arm = HS.root_stress(part, sec), HS.arm_stress(part, sec)
        require(abs(root['reach'] - reach) < .01, f'{code}: reach {root["reach"]:.3f}, not {reach:g}')
        require(root['min_area'] > HS.ROOT_AREA_MIN, f'{code}: a root section of {root["min_area"]:.1f} mm²')
        allowed = ref['root']['stress_5kg'] * reach / 35.0 * (1 + ROOT_TOL)
        require(root['stress_5kg'] <= allowed, f'{code}: root {root["stress_5kg"]:.3f} MPa > {allowed:.3f} (hook-j x reach/35)')
        require(arm['stress_5kg'] <= ALONG_LIMIT, f'{code}: arm {arm["stress_5kg"]:.2f} MPa along the layers > {ALONG_LIMIT}')
        # the method: BRep slices at the two governing cuts
        for axis, at, got in ((2, root['at_z'], root), (1, arm['at_y'], arm)):
            faces = Part.makeFace(part.slice(V(*[float(k == axis) for k in range(3)]), at), 'Part::FaceMakerBullseye').Faces
            if axis == 2:
                faces = [min(faces, key=lambda f: f.BoundBox.YMin)]
            brep = sum(f.Area for f in faces)
            require(abs(brep - got['area']) < 5e-3 * brep, f'{code}: mesh section {got["area"]:.2f} vs BRep {brep:.2f} mm²')
        ev[code] = dict(reach=round(root['reach'], 4), root_5kg_MPa=round(root['stress_5kg'], 3), root_at_z=root['at_z'],
                        root_allowed=round(allowed, 3), root_min_area=round(root['min_area'], 2),
                        root_equal_stress_kg=round(5 * ref['root']['stress_5kg'] / root['stress_5kg'], 2),
                        arm_5kg_MPa=round(arm['stress_5kg'], 3), arm_from_plate=arm['from_plate'],
                        arm_equal_stress_kg_vs_hook_j_arm=round(5 * ref['arm']['stress_5kg'] / arm['stress_5kg'], 2))
    ev['hook-j'] = dict(root_5kg_MPa=round(ref['root']['stress_5kg'], 3), arm_5kg_MPa=round(ref['arm']['stress_5kg'], 3))
    ev['hook-j-deep'] = dict(root_5kg_MPa=round(HS.reference()['hook-j-deep']['root']['stress_5kg'], 3),
                             arm_5kg_MPa=round(HS.reference()['hook-j-deep']['arm']['stress_5kg'], 3))
    return ev


STRENGTH_NEGATIVES = [
    ('a 1 x 8 mm fin on the plate front at z 16..18', lambda: strength([('hook-soft-35 fin', 'soft', 35.0, PART['hook-soft-35'].fuse(
        lug(-.5, .5, PF - .5, PF + 8, 16, 18)).removeSplitter())])),
    ('a 6 mm floor on the 55 mm Soft J', lambda: strength([('hook-soft-55 6 mm floor', 'soft', 55.0,
                                                             HS.build_part('soft', 55.0, design=dict(floor_top=-8.0)))]))]


def lip(parts=None):
    """The lip rises at least as high above the bowl as hook-j's (11 mm); a 24.5 N pull out at its top stresses
    its layers no more than 5 kg stresses hook-j's root (4.31 MPa); the throat is within 2 mm of hook-j's."""
    ref = HS.reference()['hook-j']
    ev = {}
    for code, shape, reach, part in ([(c, s, r, PART[c]) for c, s, r in ROUND] if parts is None else parts):
        L = HS.lip_report(part, sections(code, part) if parts is None else HS.Sections(part))
        require(L['lip_rise'] >= LIP_RISE_MIN - 1e-6, f'{code}: the lip rises only {L["lip_rise"]:.2f} mm above the bowl')
        require(L['lip_stress'] <= ref['root']['stress_5kg'], f'{code}: lip {L["lip_stress"]:.2f} MPa under a '
                f'{HS.LIP_PULL:.1f} N pull > hook-j root {ref["root"]["stress_5kg"]:.2f}')
        require(L['throat'] >= ref['lip']['throat'] - THROAT_SLACK, f'{code}: throat {L["throat"]:.1f} mm')
        ev[code] = dict(lip_rise=round(L['lip_rise'], 2), lip_top_z=round(L['lip_top_z'], 2), bowl_z=round(L['bowl_z'], 2),
                        bowl_from_plate=round(L['bowl_from_plate'], 2), throat=round(L['throat'], 2),
                        lip_MPa=round(L['lip_stress'], 3), lip_section=[round(L['lip_section_width'], 2), round(L['lip_section_depth'], 2)],
                        equal_stress_pull_N=round(HS.LIP_PULL * ref['root']['stress_5kg'] / L['lip_stress'], 1))
    ev['hook-j'] = dict(lip_rise=round(ref['lip']['lip_rise'], 2), throat=round(ref['lip']['throat'], 2),
                        lip_MPa=round(ref['lip']['lip_stress'], 3))
    return ev


LIP_NEGATIVES = [
    ('Horn lip 6.4 mm wide', lambda: lip([('hook-horn-35 narrow', 'horn', 35.0, HS.build_part('horn', 35.0, design=dict(
        plan=((-10.5, -2.0), (-10.4, 2.0), (-8.4, 12.0), (-4.6, -13.0), (-3.2, 0.0)))))])),
    ('Soft J lip 2 mm lower', lambda: lip([('hook-soft-35 low lip', 'soft', 35.0, PART['hook-soft-35'].cut(
        lug(-20, 20, PF + 20, PF + 40, 4.2, 20)).removeSplitter())]))]


def along(f, d):
    """True if the face lies along the move d everywhere (its normal is square to d): it sweeps no volume, and
    OCC's prism of it is a degenerate solid that booleans misread."""
    u0, u1, v0, v1 = f.ParameterRange
    return all(abs(f.normalAt(u0 + (u1 - u0) * i / 6, v0 + (v1 - v0) * j / 6).dot(d)) < 1e-9
               for i in range(7) for j in range(7))


def sweep(shape, vec):
    """The exact swept volume of a straight move: the solid and every face extruded (pieces)."""
    d = V(vec); d.normalize()
    pieces = [shape]
    for f in shape.Faces:
        if along(f, d):
            continue
        e = f.extrude(vec)
        require(e.isValid() and e.Volume > 0, f'sweep: an invalid prism of a {f.Surface.TypeId}')
        pieces.append(e)
    return pieces


def hit(pieces, obstacle):
    """Overlap (mm³) of swept pieces with an obstacle; a piece whose box misses the obstacle's is clear."""
    ob = obstacle.BoundBox
    total = 0.0
    for p in pieces:
        if p.BoundBox.intersect(ob):
            v = p.common(obstacle).Volume
            require(v <= p.Volume * (1 + 1e-6) + EPS, 'sweep: a boolean returned more than the piece')
            total += v
    return total


COVER_SWEEP = {c: sweep(s, V(0, COVER_PULL, 0)) for c, s in COVERS.items()}


def obstacles():
    """The clamp front, cover and rod in the hook's frame."""
    out = []
    for b, s in BASES.items():
        out.append((b, s))
    return out + list(COVERS.items()) + [('rod', ROD)]


OBST = obstacles()


def clearances(arms=None):
    """The arm (in front of the plate: behind it the part is hook-j) at rest, lifted 50 mm, and every cover
    pulled 100 mm straight forward past it; against the clamp front, cover and rod."""
    ev = {}
    for code, arm in (arms or ARM).items():
        lift = sweep(arm, V(0, 0, LIFT))
        rows = {}
        for name, ob in OBST:
            rest = arm.common(ob).Volume if arm.BoundBox.intersect(ob.BoundBox) else 0.0
            require(rest < EPS, f'{code}: the arm meets the {name} ({rest:.3f} mm³)')
            up = hit(lift, ob)
            require(up < EPS, f'{code}: lifting 50 mm, the arm hits the {name} ({up:.3f} mm³)')
            if name in COVERS or name == 'rod':
                rows[name] = round(arm.distToShape(ob)[0], 3)
        for c in COVERS:
            require(rows[c] >= COVER_SEAM_GAP - 1e-6, f'{code}: {rows[c]:.3f} mm to the {c} (< {COVER_SEAM_GAP})')
            off = hit(COVER_SWEEP[c], arm)
            require(off < EPS, f'{code}: the {c} pulled straight forward hits the arm ({off:.3f} mm³)')
        ev[code] = dict(gap_mm=rows, lift_mm=LIFT, cover_pull_mm=COVER_PULL)
    return ev


def lift_obstacle_negative():
    """Neither end of the lift meets this lug (above the tip, mid-lift); the continuous sweep must."""
    code = 'hook-soft-55'
    y = HS.front_y(PART[code])
    global OBST
    keep = OBST
    OBST = keep + [('lug above the tip, mid-lift', lug(-2, 2, y - 3, y - 1, 25, 27))]
    try:
        clearances({code: ARM[code]})
    finally:
        OBST = keep


CLEAR_NEGATIVES = [
    ('arm 0.2 mm wider than the cover seam at the root', lambda: clearances({'hook-soft-35 wide root': HS.arm_of(
        PART['hook-soft-35'].fuse(lug(-11.5, 11.5, PF - 1, PF + 3, -14, -12)).removeSplitter())})),
    ('a lug above the tip, mid-lift', lift_obstacle_negative)]


def lock_key(parts=None):
    """integrate.py's L-key (Wera 950 SPKL 2.5: short arm in the lock screw, long arm level, 60-deg strokes into
    the room, the hand round its end) and accessories_check's straight access below the lock (Ø5.7 head path,
    Ø3 shaft, Ø14 handle): none meets the part. The key sits at the lock, which the hook carries, so one
    position covers the clamp front."""
    acc = SimpleNamespace(x0=0.0, y0=0.0, lock_y=LOCK_Y, h=0.0)
    tools = lkey_solids(acc) + [
        ('M3 head path Ø5.7', Part.makeCylinder(2.85, 83, V(0, LOCK_Y, -102))),
        ('driver shaft Ø3', Part.makeCylinder(1.5, 80, V(0, LOCK_Y, -102))),
        ('slim handle Ø14', Part.makeCylinder(7, 50, V(0, LOCK_Y, -102)))]
    ev = {}
    for code, part in (parts or {c: PART[c] for c, _, _ in ROUND}).items():
        rows = {}
        for label, tool in tools:
            v = part.common(tool).Volume if part.BoundBox.intersect(tool.BoundBox) else 0.0
            require(v < EPS, f'{code}: the {label} meets the part ({v:.3f} mm³)')
            rows[label] = round(part.distToShape(tool)[0], 2)
        ev[code] = rows
    ev['model'] = 'integrate.py lkey_solids (read-only, via ast) + accessories_check.locks straight paths'
    return ev


LOCK_NEGATIVES = [('a lug hanging 31 mm under the arm, in the key stroke', lambda: lock_key({'hook-horn-45 lug': PART['hook-horn-45'].fuse(
    lug(-2, 2, 45, 49, -45, -13.9)).removeSplitter()}))]


run('files_current', files_current, [('Soft J 45 built at 46 mm', files_negative),
                                     ('Horn 35 STL with one vertex moved 1 µm', stl_nudged_negative)])
run('clean_solid', clean_solid, [('Soft J with the concept R3 rounds', clean_negative)])
run('interface_identical_to_hook_j', interface_identical, interface_negatives())
run('print_pose_support_free_45', print_pose, POSE_NEGATIVES)
run('strength_5kg_root_and_arm', strength, STRENGTH_NEGATIVES)
run('lip_and_tip', lip, LIP_NEGATIVES)
run('clearance_clamp_cover_rod_lift', clearances, CLEAR_NEGATIVES)
run('lock_l_key_below', lock_key, LOCK_NEGATIVES)

failed = [k for k, v in results.items() if v['status'] != 'PASS']
if time.time() - T0 > 120:
    failed.append('script exceeded 120 s')
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(CAD / 'hook-shapes-checks.json', records.write(CAD / 'hook-shapes-checks.json', dict(
    seconds=round(time.time() - T0, 1), gates=results, failed=failed), ok=not failed, indent=1, default=str)))
print(f"{len(results) - len(failed)}/{len(results)} gates pass, total {time.time() - T0:.1f} s"
      + (f'; FAILED: {failed}' if failed else ''))
sys.exit(1 if failed else 0)

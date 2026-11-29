"""Audit the U holder (scripts/u_holder.py): saved files and fresh builds.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/u_holder_check.py [--fresh] [--serial]

The gates run in three independent groups, each its own process, at once (ORDER / GROUPS below; --serial: one process).

Every gate measures built geometry (the saved STEP/STL and fresh solids from u_holder.py) and also runs
NEGATIVE variants, deliberately wrong inputs that must fail the same gate; a gate whose negative passes is a
FAIL. Each gate prints its time (AGENTS.md: <= 30 s a gate, <= 2 min the script). Writes
cad/accessories/u-holder-checks.json and exits non-zero on any FAIL. Digital geometry only: unprinted,
no load rating.

Reused read-only (an ast read of the named functions / constants, never an import that would run the other
audits): hook_shapes_check's overhang, sweep and hit gates and hook-j's declared bridges, accessories_check's
edge islands, integrate.py's L-key, ring_holder_check's clamp-load budget.

2026-10-31 (the stiffened part): spreading_3x_less_than_cdad0bb runs u_holder.fe_report (gmsh + CalculiX) on
the fresh build and on cdad0bb's committed STEP (the part Andrey printed, which spread open): the 70 mm gap and the
40 mm opening must open at most a third as much under the throats' wedge. The stress gates screen the collar by
the same FE; racket_envelope_clear keeps the pocket, the space above the rims and the handles' path empty;
box_section_skins checks the closed box behind the throats.

The build's saved FE results and bed-edge rows are reused only for exactly the inputs they were computed from
(u_holder.fe_identity, the obstacles' identity) and only when their seals (u_holder.results_seal: the numbers bound to
those identities) verify; saved_results_sealed proves a hand edit of either block is refused. --fresh solves and
probes everything again instead (nothing saved is reused).
"""
import check_runtime  # bound worker pools before loading FreeCAD / numpy

import ast
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

T0 = time.time()
sys.dont_write_bytecode = True

# The gates in their record order, and three independent groups of them, each run in its own process at once (62 s
# in one process at load ~35, near the 2 min budget under the Mac's usual load). The FE gates share a
# group (one FE cache), as do each gate and its negatives; every process builds the shared parts itself (~1 s).
ORDER = ['files_current', 'clean_solid', 'interface_identical_to_hook_j', 'print_pose_support_free_45',
         'pocket_opening_dimensions', 'racket_envelope_clear', 'box_section_skins', 'fe_cache_never_reuses_other_inputs',
         'saved_results_sealed', 'spreading_3x_less_than_cdad0bb', 'rim_radii_no_sharp_edges',
         'bed_edges_reachable_protected_deburred', 'clamp_cover_pull_off', 'collar_stress_sustained',
         'momentary_drop_2x_stress', 'clamp_load_vs_5kg_j_hook', 'clearance_clamp_neighbours_lift',
         'holder_pair_on_adjacent_rods', 'lock_l_key_below']
GROUPS = [ORDER[:9], ['spreading_3x_less_than_cdad0bb', 'collar_stress_sustained', 'momentary_drop_2x_stress',
                      'clamp_load_vs_5kg_j_hook'],
          ['rim_radii_no_sharp_edges', 'bed_edges_reachable_protected_deburred', 'clamp_cover_pull_off',
           'clearance_clamp_neighbours_lift', 'holder_pair_on_adjacent_rods', 'lock_l_key_below']]
assert sorted(sum(GROUPS, [])) == sorted(ORDER)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402  (the selection of gates, and the records)
records.selection_selftest(ORDER)
ONLY, _refused = records.selection(sys.argv[1:], ORDER)   # None: every gate; a name that is not a gate, or none, is refused
if _refused:
    sys.exit(f'FAIL {Path(__file__).name} {_refused}')
SUBSET = ONLY is not None and '--results' not in sys.argv and set(ONLY) != set(ORDER)   # a run of some gates: no committed record
if ONLY is None and '--serial' not in sys.argv:
    # the parent: every group in its own process, their lines as they come, one record in ORDER
    with tempfile.TemporaryDirectory() as tmp:
        procs = []
        for i, group in enumerate(GROUPS):
            out = Path(tmp) / f'{i}.json'
            procs.append((subprocess.Popen([sys.executable, '-B', __file__, '--gates', ','.join(group), '--results', str(out)]
                                           + [a for a in sys.argv[1:] if a == '--fresh'], stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT, text=True, bufsize=1), out))

        def relay(proc, i):
            for line in proc.stdout:
                print(line.rstrip('\n') if line.startswith(('PASS', 'FAIL')) else f'[group {i + 1}] {line.rstrip()}', flush=True)
        threads = [threading.Thread(target=relay, args=(p, i)) for i, (p, _) in enumerate(procs)]
        for t in threads:
            t.start()
        results, failed = {}, []
        for i, (proc, out) in enumerate(procs):
            proc.wait()
            threads[i].join()
            if out.exists():
                results.update(json.loads(out.read_text()))
            if proc.returncode or not out.exists():
                failed.append(f'group {i + 1} exited {proc.returncode}')
    results = {k: results[k] for k in ORDER if k in results}
    failed = [k for k, v in results.items() if v['status'] != 'PASS'] + failed + [f'{k}: not run' for k in ORDER if k not in results]
    if time.time() - T0 > 120:
        failed.append('script exceeded 120 s')
    import u_holder as RH  # noqa: E402  (its CAD path only)
    import records  # (the committed record without its timings; the whole run in out/records/)
    rec = RH.CAD / f'{RH.CODE}-checks.json'
    print(records.say(rec, records.write(rec, dict(seconds=round(time.time() - T0, 1), gates=results, failed=failed),
                                         ok=not failed, commit='--fresh' not in sys.argv, indent=1, default=str)))
    print(f"{len(results) - len(failed)}/{len(ORDER)} gates pass, total {time.time() - T0:.1f} s (three groups at once)"
          + (f'; FAILED: {failed}' if failed else ''))
    sys.exit(1 if failed else 0)
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import numpy as np  # noqa: E402

import u_holder as RH  # noqa: E402
from params import BED_X, BED_Y, BED_Z, DOWEL_R, PITCH  # noqa: E402

V = A.Vector
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
CAD, PRINT, CODE = RH.CAD, RH.PRINT, RH.CODE
PF, BED, LOCK_Y = RH.PF, RH.BED, RH.LOCK_Y
report = json.loads((CAD / f'{CODE}.json').read_text())
FRESH = '--fresh' in sys.argv                   # never reuse the build's saved FE results or bed-edge rows
assert report['source_sha256'] == RH.sha(SCRIPTS / 'u_holder.py'), 'Stale build: run scripts/u_holder.py'
assert report['hook_j_step_sha256'] == RH.sha(CAD / 'hook-j.step'), 'hook-j.step changed: run scripts/u_holder.py'

EPS = 1e-3                  # mm³: below this an overlap is a contact
SIN45 = math.sqrt(.5)
R_RIM = 3.0                 # mm: the inner rim round where the throats rest (MUST KEEP: R3)
R_EDGE_MIN = 2.0            # mm: every other round a racket can touch (the lower rounds too: R2 or more)
STIFFER_MIN = 3.0           # the 70 mm gap and the 40 mm opening open at most 1/3 as much as on cdad0bb (realistic load)
SKIN_MIN = 2.9              # mm: the box section's skins (3 mm nominal)
PHI_MIN = 20.0              # deg: a racket surface within 20 deg of vertical (hanging, or lowered in) must touch only
                            # the R2 round, never the first layer bulged 0.2 mm (bed_edge_report's exposure)
SMOOTH_DEG = 0.5            # deg: two faces meeting at an edge closer than this are tangent (no sharp edge)
GAP_MIN = 0.3               # mm: as hook_shapes_check's COVER_SEAM_GAP
LIFT = 50.0                 # mm: keep 50 mm of clear lift above a hook (ACCESSORIES.md)
COVER_DROP = 45.0           # mm: the pulled cover drops this far, past the collar's bottom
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


# ---------------------------------------------------------------- read-only reuse of the existing audits
def _tree(path):
    return ast.parse(path.read_text())


def pure_function(path, name, extra=None):
    """A top-level function (and the UPPER_CASE literal constants it names) from another script, without
    importing it (an ast read of the named function), as hook_shapes_check does."""
    tree = _tree(path)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}

    def literal_const(n):
        names = {t.id for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
        try:
            ast.literal_eval(n.value)
        except ValueError:
            return False
        return names & used and all(x.isupper() for x in names)
    consts = [n for n in tree.body if isinstance(n, ast.Assign) and literal_const(n)]
    ns = dict(math=math, Part=Part, V=V, np=np, **(extra or {}))
    exec(compile(ast.Module(body=consts + [fn], type_ignores=[]), str(path), 'exec'), ns)
    return ns[name]


def assigned(path, name, ns=None):
    """The value of a top-level `NAME = ...` in another script, evaluated in ns (no import)."""
    node = next(n for n in _tree(path).body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))
    return eval(compile(ast.Expression(node.value), str(path), 'eval'), dict(math=math, **(ns or {})))


HSC = SCRIPTS / 'hook_shapes_check.py'
BRIDGES = assigned(HSC, 'BRIDGES', dict(LOCK_Y=LOCK_Y))       # hook-j's own flat roofs (accessories_check.overhangs)
edge_island_vertices = pure_function(SCRIPTS / 'accessories_check.py', 'edge_island_vertices')
brep_overhangs = pure_function(HSC, 'brep_overhangs', dict(SIN45=SIN45, BED=BED, BRIDGES=BRIDGES))
stl_overhangs = pure_function(HSC, 'stl_overhangs', dict(BRIDGES=BRIDGES, edge_island_vertices=edge_island_vertices))
along = pure_function(HSC, 'along')
sweep = pure_function(HSC, 'sweep', dict(along=along, require=require))
hit = pure_function(HSC, 'hit', dict(require=require))
lkey_solids = pure_function(SCRIPTS / 'integrate.py', 'lkey_solids')
CLAMP_LIMITS = assigned(SCRIPTS / 'ring_holder_check.py', 'CLAMP_LIMITS')   # the Ring holder's accepted budget

# ---------------------------------------------------------------- shared builds (timed)
t = time.time()
PART, D = RH.build_shape()
LAY = RH.layout(D)
NECK_HALF = RH.HS.base().BoundBox.XMax
REF = Part.read(str(CAD / 'hook-j.step'))
COVER = Part.read(str(CAD / 'cover.step'))
FRONT = Part.read(str(CAD / 'clamp-front.step'))
REAR = Part.read(str(CAD / 'clamp-rear.step'))
ROD = Part.makeCylinder(DOWEL_R, 800, V(0, 0, -400))
VARIANTS = {}


def variant(**kw):
    key = json.dumps(kw, sort_keys=True)
    if key not in VARIANTS:
        VARIANTS[key] = RH.build_shape(kw)
    return VARIANTS[key]


print(f'build: fresh part, references read ({time.time() - t:.1f} s)', flush=True)


# ---------------------------------------------------------------- gates
STL_SHA_CACHE = {}


def fresh_stl_sha(shape):
    key = brep_hash(shape)
    if key in STL_SHA_CACHE:
        return STL_SHA_CACHE[key]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'fresh.stl'
        RH.HS.mesh_of(RH.print_pose(shape)).write(str(path))
        STL_SHA_CACHE[key] = RH.sha(path)
        return STL_SHA_CACHE[key]


def files_current(shape=None, stl_path=None):
    """STEP = the fresh build; STL = byte for byte the print mesh of the fresh build (sha256), a closed manifold on
    the bed, in the print pose, inside the build volume."""
    shape = PART if shape is None else shape
    stl_path = stl_path or PRINT / f'{CODE}.stl'
    step = Part.read(str(CAD / f'{CODE}.step'))
    require(len(step.Solids) == 1, f'{CODE}.step: {len(step.Solids)} solids')
    step = step.Solids[0]
    require([len(step.Faces), len(step.Edges), len(step.Vertexes)] == [len(shape.Faces), len(shape.Edges), len(shape.Vertexes)],
            f'{CODE}.step is not the current build (topology)')
    va, vb = (np.array([(v.X, v.Y, v.Z) for v in x.Vertexes]) for x in (step, shape))
    near = np.linalg.norm(va[:, None, :] - vb[None, :, :], axis=2)
    dvx = float(max(near.min(0).max(), near.min(1).max()))
    la, lb = (np.sort([e.Length for e in x.Edges]) for x in (step, shape))
    dl, dv = float(np.abs(la - lb).max()), abs(step.Volume - shape.Volume)
    require(dvx < 1e-6 and dl < 1e-4 and dv < 1e-5 * shape.Volume, f'{CODE}.step is not the current build '
            f'(vertices {dvx:.2g} mm, edge lengths {dl:.2g} mm, volume {dv:.3f} mm³ off)')
    saved, fresh = RH.sha(stl_path), fresh_stl_sha(shape)
    require(saved == fresh, f'{CODE}.stl is not the fresh build\'s print mesh (sha256 {saved[:12]}, fresh {fresh[:12]})')
    mesh = Mesh.Mesh(str(stl_path))
    require(mesh.isSolid() and not mesh.hasNonManifolds(), f'{CODE}.stl is not a closed manifold')
    require(abs(mesh.Volume - shape.Volume) < 2e-3 * shape.Volume, f'{CODE}.stl volume {mesh.Volume:.0f} vs {shape.Volume:.0f}')
    bb, off = mesh.BoundBox, report['print_translation']
    sb = shape.optimalBoundingBox(False, False)
    require(abs(bb.ZMin) < 1e-6, f'{CODE}.stl is not on the bed (z min {bb.ZMin})')
    require(abs(bb.ZMax - (sb.ZMax + off[2])) < .01 and abs(bb.YMax - (sb.YMax + off[1])) < .01
            and abs(bb.YMin - (sb.YMin + off[1])) < .01, f'{CODE}.stl is not the print pose of the part')
    require(bb.XLength < BED_X and bb.YLength < BED_Y and bb.ZLength < BED_Z, 'bed size')
    return dict(step_vertex_dev=dvx, step_edge_length_dev=dl, step_volume_dev=round(dv, 4), stl_sha256=saved,
                stl_facets=mesh.CountFacets, size=[round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)])


def stl_nudged_negative():
    """The STL with one mid-height vertex moved 1 µm up wherever it occurs: only the byte comparison catches it."""
    raw = bytearray((PRINT / f'{CODE}.stl').read_bytes())
    tri = np.frombuffer(bytes(raw[84:]), dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
    z = tri['v'][:, :, 2]
    k = int(np.argmin(np.abs(z[:, 0] - (z.min() + z.max()) / 2)))
    target = tri['v'][k, 0].copy()
    moved = tri.copy()
    moved['v'][np.all(moved['v'] == target, axis=2), 2] += np.float32(1e-3)
    raw[84:] = moved.tobytes()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f'{CODE}.stl'
        path.write_bytes(bytes(raw))
        files_current(stl_path=path)


def clean_solid(shape=None):
    """One valid closed solid with tight edge tolerances."""
    s = PART if shape is None else shape
    require(s.isValid() and len(s.Solids) == 1 and all(sh.isClosed() for sh in s.Solids[0].Shells), 'not one valid closed solid')
    tol = max(e.Tolerance for e in s.Edges)
    require(tol <= 1e-3, f'an edge tolerance of {tol:.4f} mm')
    return dict(max_edge_tolerance=tol, faces=len(s.Faces), volume=round(s.Volume, 2),
                mass_g_petg=round(s.Volume * RH.PH.PETG_BASIC['density'] * 1e-3, 1))


def interface_identical(shape=None):
    """Behind the plate front the part IS hook-j: tongue, -0.05 press fit, 0.4 chamfer, plate, lock bore, nut slot
    and ramp (xor with hook-j.step); the flank fit and the stop measured on the part (hook_shapes_check)."""
    part = PART if shape is None else shape
    box = Part.makeBox(100, PF - 1e-4 + 50, 100, V(-50, -50, -50))
    a, b = part.common(box), REF.common(box)
    xor = a.cut(b).Volume + b.cut(a).Volume
    require(xor < EPS, f'tongue/plate/lock differ from hook-j by {xor:.4f} mm³')
    flanks = []
    for f in part.Faces:
        if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength > 30:
            n = f.normalAt(0, 0)
            if abs(abs(n.x) - 7 / math.sqrt(58)) < 1e-6:
                p = f.CenterOfMass
                flanks.append((119 - 3 * RH.HS.AC.FRONT_SETBACK - 7 * abs(p.x) - 3 * p.y) / math.sqrt(58))
    require(len(flanks) == 2 and all(abs(g + .05) < 1e-6 for g in flanks), f'flank clearance {flanks}')
    zmin = part.optimalBoundingBox(False, False).ZMin
    require(abs(zmin - BED) < 1e-6, f'stop / bed not at z {BED} (z min {zmin:.6f})')
    return dict(xor_mm3=round(xor, 6), flank_clearance=[round(g, 6) for g in flanks], stop_z=BED,
                reference='cad/accessories/hook-j.step')


def interface_negatives():
    base = RH.HS.base()
    edges = [e for e in base.Edges if abs(e.BoundBox.YMin - PF) < 1e-6 and abs(e.BoundBox.YMax - PF) < 1e-6
             and e.BoundBox.ZMin > 1.5]
    rounded = base.makeFillet(1.0, edges).fuse(RH.collar(D)).removeSplitter()
    filled = PART.fuse(lug(-3.2, 3.2, 14.6, 19.4, -10.9, -8.3)).removeSplitter()
    return [('plate top front edges R1', lambda: interface_identical(rounded)),
            ('nut slot filled', lambda: interface_identical(filled))]


def print_pose(shape=None, mesh=None):
    """Support-free as printed, strictly at 45 deg: on the exact BRep and on the STL (hook_shapes_check's gates)."""
    part = PART if shape is None else shape
    bad = brep_overhangs(part)
    require(not bad, f'BRep faces steeper than 45 deg off the bed: {bad[:3]}')
    if mesh is None:
        mesh = Mesh.Mesh(str(PRINT / f'{CODE}.stl')) if shape is None else RH.HS.mesh_of(RH.print_pose(part))
    off = RH.pose_offset(part)
    sbad, islands, bed = stl_overhangs(mesh, off)
    require(not sbad, f'STL facets steeper than 45 deg off the bed: {len(sbad)}, e.g. {sbad[:3]}')
    require(not islands, f'STL edge islands outside the declared bridges: {islands[:3]}')
    require(bed > 1000, f'bed contact only {bed:.0f} mm²')
    return dict(brep_faces=len(part.Faces), stl_facets=mesh.CountFacets, bed_contact_mm2=round(bed),
                bridges=[name for name, _ in BRIDGES], pose='collar flat on the bed with the tongue bottom, no rotation')


POSE_NEGATIVES = [
    ('bed edges rounded down to horizontal (no run-out)', lambda: print_pose(variant(bottom='fillet')[0])),
    ('a 2 mm shelf off the lip', lambda: print_pose(PART.fuse(lug(24, 30, LAY['y_out'] - 1, LAY['y_out'] + 3, -6, -4)).removeSplitter()))]


def pocket_zone(d, margin=.01, z=(-500.0, 800.0)):
    """The whole pocket outline, rounded corners included (R inner_r), shrunk by margin, as a prism over z."""
    L = RH.layout(d)
    ri, xin = d['inner_r'], L['xin']
    core = Part.Face(Part.makePolygon([V(-xin + ri, L['y_in0'] + ri, z[0]), V(xin - ri, L['y_in0'] + ri, z[0]),
                                       V(xin - ri, L['y_in1'] - ri, z[0]), V(-xin + ri, L['y_in1'] - ri, z[0]),
                                       V(-xin + ri, L['y_in0'] + ri, z[0])]))
    outline = core.makeOffset2D(ri - margin, 0)          # arc joins: the R6 corners
    return outline.extrude(V(0, 0, z[1] - z[0]))


def pocket(shape=None, d=None, requested=None):
    """Pocket 70 x 100 (70 wide at the arm roots, the middle and the front), opening 40 centred and facing straight out
    (+y), the back wall `back` deep, the arms `tip` wide from half their length, the lips `tip`, collar z -14 .. +1,
    measured on the solid; the 40 mm channel through the opening is free of material."""
    part, d = (PART, D) if shape is None else (shape, d)
    m = RH.measure(part, d)
    requested = d if requested is None else requested
    for name, value, want in (('pocket width', m['pocket_w'], requested['pocket_w']), ('pocket width at the arm roots', m['pocket_w_root'], requested['pocket_w']),
                              ('pocket width at the front', m['pocket_w_tip'], requested['pocket_w']), ('pocket depth', m['pocket_d'], requested['pocket_d']),
                              ('opening', m['opening'], requested['opening']), ('opening centre x', m['opening_centre_x'], 0.0),
                              ('back wall', m['back_wall'], d['back']), ('lip', m['lip'], d['tip']),
                              ('collar bottom z', m['collar_z'][0], BED), ('collar top z', m['collar_z'][1], BED + requested['height'])):
        require(abs(value - want) < 1e-5, f'{name} {value:.4f}, not {want}')
    require(all(abs(w - d['tip']) < 1e-5 for w in m['side_walls'] + m['arm_tip']), f"arms {m['side_walls']} / {m['arm_tip']}")
    require(all(w > d['back'] - .2 for w in m['arm_root']), f"arm roots {m['arm_root']} (taper from {d['back']})")
    L = RH.layout(d)
    channel = lug(-d['opening'] / 2 + .01, d['opening'] / 2 - .01, L['y_in0'] + .01, L['y_out'] + 50, BED - 1, L['top'] + 1)
    v = part.common(channel).Volume
    require(v < EPS, f'material in the opening channel ({v:.3f} mm³): the opening is not straight out')
    v = part.common(pocket_zone(d)).Volume
    require(v < EPS, f'material inside the pocket outline (corners included): {v:.3f} mm³')
    return m


CORNER_LUG = (30, 35, 45, 49, -12, -3)          # 144 mm³ in a rounded pocket corner
POCKET_NEGATIVES = [('pocket 68 wide', lambda: pocket(*variant(pocket_w=68.0), requested=RH.DESIGN)),
                    ('opening 44', lambda: pocket(*variant(opening=44.0), requested=RH.DESIGN)),
                    ('a lug in a rounded pocket corner', lambda: pocket(PART.fuse(lug(*CORNER_LUG)).removeSplitter(), D))]


def envelope(shape=None, d=None):
    """Nothing where the rackets go: (1) inside the pocket, at any height (its whole outline, the rounded corners included);
    (2) above the rim plane over the racket slots (y from the pocket's back to its front, |x| to 150: throats,
    frames and heads); (3) in the handles' path, |x| < 20 from the pocket back out through the opening, at and below
    the collar."""
    part, d = (PART if shape is None else shape), (D if d is None else d)
    L = RH.layout(d)
    xin, ri = L['xin'], d['inner_r']
    zones = dict(pocket=pocket_zone(d),                   # the whole outline, the R6 corners included, at any height
                 above_rims_over_slots=lug(-150, 150, L['y_in0'], L['y_in1'], L['top'] + .01, 800),
                 handle_path=lug(-d['opening'] / 2 + .01, d['opening'] / 2 - .01, L['y_in0'] + .01, L['y_out'] + 100, -500, L['top']))
    rows = {}
    for name, z in zones.items():
        v = part.common(z).Volume
        require(v < EPS, f'material in the racket envelope ({name}): {v:.3f} mm³')
        rows[name] = round(part.distToShape(z)[0], 3)
    return dict(clearance_mm=rows, rim_z=L['top'])


ENVELOPE_NEGATIVES = [('a lug in a rounded pocket corner', lambda: envelope(PART.fuse(lug(*CORNER_LUG)).removeSplitter())),
                      ('a stiffening rib inside the pocket', lambda: envelope(PART.fuse(
                          lug(30, 36, LAY['y_root'] + 10, LAY['y_root'] + 40, BED, BED + 5)).removeSplitter())),
                      ('an outer flange raised 4 mm above the rim', lambda: envelope(PART.fuse(
                          lug(44, 47, LAY['y_root'] + 10, LAY['y_root'] + 40, BED, LAY['top'] + 4)).removeSplitter()))]


def box_section(shape=None, d=None):
    """The closed box behind the throats: exactly two sealed voids (one per side), each at least SKIN_MIN from the outer
    surface everywhere, inside the back wall and the rear corners only (not in the arms, the neck or the pocket)."""
    part, d = (PART if shape is None else shape), (D if d is None else d)
    L = RH.layout(d)
    shells = sorted(part.Solids[0].Shells, key=lambda sh: -sh.BoundBox.DiagonalLength)
    outer, voids = shells[0], shells[1:]
    require(len(voids) == 2, f'{len(voids)} voids, expected 2 (the box section)')
    rows = []
    for v in voids:
        bb = v.BoundBox
        gap = outer.distToShape(v)[0]
        require(gap >= SKIN_MIN - 1e-6, f'a void only {gap:.2f} mm under the surface (< {SKIN_MIN})')
        require(bb.YMin >= L['back_y'] + SKIN_MIN - 1e-6 and bb.YMax <= L['y_root'] + 1e-6 and min(abs(bb.XMin), abs(bb.XMax)) >= d['cavity']['x0'] - 1e-6,
                f'a void outside the back wall and the rear corners: {bb}')
        rows.append(dict(skin_mm=round(gap, 3), volume_mm3=round(Part.Solid(v).Volume if Part.Solid(v).Volume > 0 else -Part.Solid(v).Volume, 1),
                         bbox=[round(q, 2) for q in (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)]))
    return dict(voids=rows, skin_nominal=d['cavity']['skin'], roof_deg=d['cavity']['roof_deg'])


BOX_NEGATIVES = [('skins 1.5 mm', lambda: box_section(*variant(cavity=dict(RH.DESIGN['cavity'], skin=1.5)))),
                 ('no box (cdad0bb walls)', lambda: box_section(*variant(back=6.0, tip=6.0, cavity=None)))]


def _collar_edges(part, d):
    """Edges a racket could touch: in front of the plate, off the bed, outside the neck (behind the back wall)."""
    L = RH.layout(d)
    out = []
    for e in part.Edges:
        bb = e.BoundBox
        if bb.YMax <= PF + 1e-6 or bb.ZMax <= BED + 1e-6:
            continue
        if bb.XMin >= -NECK_HALF - 1e-6 and bb.XMax <= NECK_HALF + 1e-6 and bb.YMax <= L['yb'] + 1e-6:
            continue
        out.append(e)
    return out


def _radius_min(f, n=8):
    """The smallest radius of curvature on a face (principal curvatures on an n x n grid of its domain)."""
    u0, u1, v0, v1 = f.ParameterRange
    k = 0.0
    for i in range(n + 1):
        for j in range(n + 1):
            u, v = u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * j / n
            if not f.isPartOfDomain(u, v):
                continue
            try:
                k = max(k, *(abs(c) for c in f.curvatureAt(u, v)))
            except Exception:  # noqa: BLE001  (a degenerate point of the surface)
                pass
    return 1 / k if k > 1e-9 else math.inf


def _convex(part, e, faces, p, par):
    """True if the edge is convex at p (edge parameter par): the chord between points just inside its two faces
    passes through material."""
    t = e.tangentAt(par)
    q = []
    for f in faces:
        n = f.normalAt(*f.Surface.parameter(p))
        dvec = n.cross(t); dvec.normalize()
        for sgn in (1, -1):
            c = p + dvec * (sgn * .05)
            u, v = f.Surface.parameter(c)
            if f.isPartOfDomain(u, v):
                q.append(f.valueAt(u, v)); break
    if len(q) != 2:
        return True
    return part.isInside((q[0] + q[1]) * .5, 1e-6, True)


def rims(shape=None, d=None):
    """The inner rim round where the throats rest is R3 along the whole straight arm (principal curvature measured on
    every rim face, whatever its surface type: the tapered arms are ruled lofts); every other round of the collar is
    R2 or more; every convex collar edge off the bed is smooth (its two faces tangent within 0.5 deg). Concave edges
    (a racket cannot press into them) and the bed edges (the bed_edges gate) are listed, not screened."""
    part, d = (PART, D) if shape is None else (shape, d)
    L = RH.layout(d)
    outer = max(part.Solids[0].Shells, key=lambda sh: sh.BoundBox.DiagonalLength)
    rim, other = [], []
    for f in outer.Faces:
        bb = f.BoundBox
        if bb.YMin < PF + 1e-6 or isinstance(f.Surface, Part.Plane):
            continue
        r = _radius_min(f)
        if r == math.inf:
            continue
        inner_rim = (bb.ZMin > L['z_top_round'] - 1e-6 and bb.YMin < L['y_tip'] and bb.YMax > L['y_root']
                     and min(abs(bb.XMin), abs(bb.XMax)) >= L['xin'] - 1e-6 and min(abs(bb.XMin), abs(bb.XMax)) < L['xin'] + 1e-3)
        (rim if inner_rim else other).append((r, [round(q, 1) for q in (f.CenterOfMass.x, f.CenterOfMass.y, f.CenterOfMass.z)]))
    require(rim, 'no inner rim faces found')
    span = sum(1 for _ in rim)
    require(all(abs(r - R_RIM) < 1e-3 for r, _ in rim), f'inner rim rounds {sorted(set(round(r, 3) for r, _ in rim))} (not R{R_RIM})')
    low = [(round(r, 3), at) for r, at in other if r < R_EDGE_MIN - 1e-6]
    require(not low, f'{len(low)} rounds under R{R_EDGE_MIN}: {low[:3]}')
    sharp, concave, checked = [], 0, 0
    for e in _collar_edges(part, d):
        faces = []
        for f in part.ancestorsOfType(e, Part.Face):
            if not any(f.isSame(g) for g in faces):
                faces.append(f)
        if len(faces) != 2:
            continue
        checked += 1
        p0, p1 = e.ParameterRange
        for k in (.2, .5, .8):
            par = p0 + k * (p1 - p0)
            p = e.valueAt(par)
            n = [f.normalAt(*f.Surface.parameter(p)) for f in faces]
            ang = math.degrees(math.acos(max(-1.0, min(1.0, n[0].dot(n[1])))))
            if ang > SMOOTH_DEG:
                if _convex(part, e, faces, p, par):
                    c = e.CenterOfMass
                    sharp.append(dict(at=[round(c.x, 2), round(c.y, 2), round(c.z, 2)], deg=round(ang, 2)))
                else:
                    concave += 1
                break
    require(not sharp, f'{len(sharp)} sharp convex collar edges, e.g. {sharp[:3]}')
    return dict(inner_rim_faces=span, inner_rim_radius=R_RIM,
                other_radius_min=round(min(r for r, _ in other), 4) if other else None, smooth_edges_checked=checked,
                concave_edges=concave,
                excluded='bed edges (the bed_edges gate), the neck behind the back wall, hook-j behind the plate front, the voids')


RIM_NEGATIVES = [('rim rounds R1.5 with a flat top', lambda: rims(*variant(top_r=1.5))),
                 ('lower rounds R1.5 (63e8e2c)', lambda: rims(*variant(bottom_r=1.5))),
                 ('lower rounds R2.0: skewed to R1.98 on the arm taper', lambda: rims(*variant(bottom_r=2.0))),
                 ('flat (sharp-edged) lip ends', lambda: rims(*variant(lip_end='flat')))]


def cover_pull(shape=None):
    """The clamp's cover with the holder in place: at rest clear; pulled COVER_TRAVEL straight forward (plugs out of
    the clamp front, >= 0.3 mm from the holder); then dropped COVER_DROP straight down, clear of the holder (and of
    the clamp front and rod, which a plane y = const now separates from it)."""
    part = PART if shape is None else shape
    rest = part.common(COVER).Volume
    require(rest < EPS, f'the cover meets the holder at rest ({rest:.3f} mm³)')
    fwd = hit(sweep(COVER, V(0, RH.COVER_TRAVEL, 0)), part)
    require(fwd < EPS, f'pulling the cover {RH.COVER_TRAVEL:g} mm forward, it hits the holder ({fwd:.3f} mm³)')
    out = COVER.copy(); out.translate(V(0, RH.COVER_TRAVEL, 0))
    gap_rest, gap_out = part.distToShape(COVER)[0], part.distToShape(out)[0]
    require(min(gap_rest, gap_out) >= GAP_MIN - 1e-6, f'cover gaps {gap_rest:.3f} / {gap_out:.3f} mm (< {GAP_MIN})')
    plugs = out.common(FRONT).Volume
    require(plugs < EPS, f'after {RH.COVER_TRAVEL:g} mm the plugs are still in the clamp front ({plugs:.3f} mm³)')
    # The drop: the cover moving down meets the holder iff the holder moving up meets the still cover (the same
    # relative motion). The holder's faces sweep cleanly in z; the cover's plug cones do not.
    v = hit(sweep(part, V(0, 0, COVER_DROP)), out)
    require(v < EPS, f'dropping the pulled cover {COVER_DROP:g} mm, it hits the holder ({v:.3f} mm³)')
    sep = out.BoundBox.YMin
    require(sep >= FRONT.BoundBox.YMax and sep >= ROD.BoundBox.YMax,
            f'the pulled cover (y >= {sep:.2f}) is not clear of the clamp front and rod: it cannot drop')
    return dict(travel_mm=RH.COVER_TRAVEL, drop_mm=COVER_DROP, gap_at_rest=round(gap_rest, 3),
                gap_pulled=round(gap_out, 3), neck_half=NECK_HALF, cover_seam_half=RH.COVER_SEAM_HALF)


COVER_NEGATIVES = [('collar back face at y 31.0', lambda: cover_pull(variant(back_y=31.0)[0])),
                   ('neck 23 wide (past the cover seam)', lambda: cover_pull(
                       PART.fuse(lug(-11.5, 11.5, PF - .5, LAY['yb'], BED, LAY['top'])).removeSplitter()))]


FE_CACHE = {}


def brep_hash(shape):
    """The complete geometry and topology: sha256 of the serialized BRep, without any stored triangulation."""
    return hashlib.sha256(RH.geometry_brep(shape).encode()).hexdigest()


def fe_settings():
    """Every physical and solver input of RH.fe_report at its run-time value, and the builder's source (which holds
    the mesher, the solver deck and the load model)."""
    return dict(source=RH.sha(SCRIPTS / 'u_holder.py'), FE_H=RH.FE_H, FE_THREADS=RH.FE_THREADS, FE_E=RH.FE_E, FE_NU=RH.FE_NU,
                FE_EXCLUDE=RH.FE_EXCLUDE, TONGUE_FRONT=RH.TONGUE_FRONT, G=RH.G, FE_BIN=str(RH.FE_BIN),
                FE_CASES=RH.FE_CASES, RACKETS=RH.RACKETS, MU=RH.MU, PF=RH.PF, BED=RH.BED)


def fe_key(shape, d, kw):
    """None (never cached) when a boundary-condition callback (held, rigid) is given; else the BRep hash, the design,
    every setting and every argument."""
    if kw.get('held') is not None or kw.get('rigid') is not None:
        return None
    return (brep_hash(shape), json.dumps(d, sort_keys=True, default=str), json.dumps(fe_settings(), sort_keys=True, default=str),
            json.dumps({k: kw[k] for k in sorted(kw)}, sort_keys=True, default=str))


def fe(shape, d, keyfn=None, solver=None, cache=None, **kw):
    """RH.fe_report, shared between gates through FE_CACHE under fe_key (keyfn / solver / cache: only the cache gate's
    stubs and negatives)."""
    # The current build has already solved all default racket cases. Its exact BRep + design + runtime model
    # signature permits only displacement subsets, or the same complete load locations for stress. Negatives
    # with other geometry, model settings, load locations or callbacks always solve again.
    if not FRESH and keyfn is None and solver is None and cache is None and not kw.get('held') and not kw.get('rigid'):
        cases = kw.get('cases', ('realistic', 'design', 'front'))
        mus = kw.get('mus', ('nominal', 'none'))
        compatible = set(cases) <= {'realistic', 'design', 'front'} and set(mus) <= {'nominal', 'none'}
        compatible &= not kw.get('stress', True) or set(cases) == {'realistic', 'design', 'front'}
        if compatible:
            identity = RH.fe_identity(shape, d)
            for saved in (report, report['cdad0bb']):
                if saved.get('fe_input') == identity:
                    fe_saved = sealed_block(saved, 'fe', 'fe_seal', identity, 'FE')
                    return dict(fe_saved, build_result_reused=True, cases={f'{c}/{m}': fe_saved['cases'][f'{c}/{m}'] for c in cases for m in mus})
    keyfn, solver = keyfn or fe_key, solver or RH.fe_report
    cache = FE_CACHE if cache is None else cache
    k = keyfn(shape, d, kw)
    if k is None:
        return solver(shape, d, **kw)
    if k not in cache:
        cache[k] = solver(shape, d, **kw)
    return cache[k]


def sealed_block(saved, block, seal, identity, what):
    """A saved block of the build record, only if its seal binds these numbers to `identity` (a hand edit fails)."""
    require(saved.get(seal) == RH.results_seal(identity, saved[block]),
            f'{CODE}.json: the saved {what} block does not match its seal (edited by hand?): run scripts/u_holder.py')
    return saved[block]


def saved_results_sealed():
    """Every saved block the audit may reuse verifies against its seal: the part's FE, cdad0bb's FE, the bed edges."""
    rows = {}
    for what, saved, block, seal, identity in (
            ('FE', report, 'fe', 'fe_seal', report['fe_input']),
            ('cdad0bb FE', report['cdad0bb'], 'fe', 'fe_seal', report['cdad0bb']['fe_input']),
            ('bed-edge', report, 'bed_edges', 'bed_seal', [report['fe_input'], report['bed_obstacles']])):
        sealed_block(saved, block, seal, identity, what)
        rows[what] = saved[seal][:16]
    # the top-level stiffer summary is not reused, but it is a record: it must be what the sealed FE blocks give
    stiffer = json.loads(json.dumps(RH.stiffness_summary(report['fe'], report['cdad0bb']['fe']), default=float))
    require(report.get('stiffer') == stiffer, f'{CODE}.json: its stiffer summary is not the sealed FE blocks\' '
            f'(edited by hand?): {report.get("stiffer")} vs {stiffer}')
    return dict(seals=rows, stiffer='recomputed from the sealed FE blocks: equal', fresh=FRESH,
                note='the reuse paths (fe(), bed_edges()) verify the same seals')


def edited_report(edit, use):
    """`use` run with the module's build record replaced by a copy changed by `edit` (a hand-edited u-holder.json),
    through the reuse paths (under --fresh too: these negatives are about them)."""
    global report, FRESH
    keep, fresh, report, FRESH = report, FRESH, json.loads(json.dumps(report)), False
    try:
        edit(report)
        use()
    finally:
        report, FRESH = keep, fresh


def _nudge_fe(rep):
    rep['fe']['cases']['realistic/nominal']['d70'] += .01


def _nudge_old(rep):
    rep['cdad0bb']['fe']['cases']['realistic/nominal']['d40'] += .01


def _nudge_stiffer(rep):
    rep['stiffer']['realistic/nominal']['d70'] += .01


def _clear_finish(rep):
    rep['bed_edges'][0]['finish'] = not rep['bed_edges'][0]['finish']


SEAL_NEGATIVES = [
    ('FE block edited by hand (realistic/nominal d70 + 0.01 mm)', lambda: edited_report(_nudge_fe, lambda: fe(
        PART, D, cases=('realistic',), mus=('nominal', 'none'), stress=False))),
    ("cdad0bb's FE block edited by hand (realistic/nominal d40 + 0.01 mm)", lambda: edited_report(_nudge_old, lambda: fe(
        OLD, D_OLD, cases=('realistic',), mus=('nominal', 'none'), stress=False))),
    ('a bed-edge row edited by hand (its deburr flag flipped)', lambda: edited_report(_clear_finish, lambda: bed_edges())),
    ('the record checked as it is, with the FE block edited', lambda: edited_report(_nudge_fe, saved_results_sealed)),
    ('the top-level stiffer summary edited by hand (realistic/nominal d70 ratio + 0.01)', lambda: edited_report(
        _nudge_stiffer, saved_results_sealed))]


def fingerprint_key_424fd26(shape, d, kw):
    """The key 424fd26 shipped (volume, area, counts, vertices): only the cache gate's negative."""
    pts = sorted((round(v.X, 6), round(v.Y, 6), round(v.Z, 6)) for v in shape.Vertexes)
    fp = hashlib.sha256(repr((round(shape.Volume, 6), round(shape.Area, 6), len(shape.Faces), len(shape.Edges), pts)).encode())
    return (fp.hexdigest(), json.dumps(d, sort_keys=True, default=str), tuple(kw.get('cases', ())), tuple(kw.get('mus', ())),
            kw.get('stress', True))


def key_without_tongue_front(shape, d, kw):
    k = fe_key(shape, d, kw)
    if k is None:
        return None
    st = fe_settings(); st.pop('TONGUE_FRONT')
    return (k[0], k[1], json.dumps(st, sort_keys=True, default=str), k[3])


def key_caching_callbacks(shape, d, kw):
    return fe_key(shape, d, {k: v for k, v in kw.items() if k not in ('held', 'rigid')})


def cache_safety(keyfn=fe_key):
    """The FE cache can never answer one input with another's solve (a stub solver counts the solves; no FE runs):
    (1) a look-alike pair: a 2 x 4 mm cylinder cut at (0, 38, -9), and the same cylinder turned 180 deg about its vertical
    seam line through (1, 38, -9): the same vertices, volume and area, different solids; (2) the same part after
    TONGUE_FRONT changes; (3) the same part with a held / rigid callback, twice each."""
    solves = []

    def stub(shape, d, **kw):
        solves.append(1)
        return dict(solve=len(solves))
    cache = {}
    cyl = Part.makeCylinder(1.0, 4.0, V(0, 38, -9))
    a = PART.cut(cyl)
    cyl2 = cyl.copy(); cyl2.rotate(V(1, 38, -9), V(0, 0, 1), 180)
    b = PART.cut(cyl2)
    require(RH.fe_identity(a, D) != RH.fe_identity(b, D), 'saved build FE key confuses different BReps')
    identity = RH.fe_identity(PART, D)
    old_front = RH.TONGUE_FRONT
    try:
        RH.TONGUE_FRONT += .1
        require(identity != RH.fe_identity(PART, D), 'saved build FE key ignores a model setting')
    finally:
        RH.TONGUE_FRONT = old_front
    diff = a.cut(b).Volume + b.cut(a).Volume
    require(diff > 1.0 and abs(a.Volume - b.Volume) < 1e-6, f'the pair is not the collision case ({diff:.3f} mm³ apart)')
    ra = fe(a, D, keyfn=keyfn, solver=stub, cache=cache, cases=('realistic',))
    rb = fe(b, D, keyfn=keyfn, solver=stub, cache=cache, cases=('realistic',))
    require(ra != rb and len(solves) == 2, f'the rotated-cylinder part was answered from the other one\'s solve ({diff:.3f} mm³ apart)')
    n0 = len(solves)
    fe(PART, D, keyfn=keyfn, solver=stub, cache=cache, cases=('realistic',))
    keep = RH.TONGUE_FRONT
    try:
        RH.TONGUE_FRONT = keep - .5
        fe(PART, D, keyfn=keyfn, solver=stub, cache=cache, cases=('realistic',))
    finally:
        RH.TONGUE_FRONT = keep
    require(len(solves) == n0 + 2, 'a changed TONGUE_FRONT was answered from the old solve')
    n1 = len(solves)
    for cb in ('held', 'rigid'):
        for _ in range(2):
            fe(PART, D, keyfn=keyfn, solver=stub, cache=cache, cases=('realistic',), **{cb: (lambda X: X[:, 0] > 0)})
    require(len(solves) == n1 + 4, 'a held / rigid callback was answered from a cached solve')
    return dict(pair_apart_mm3=round(diff, 3), solves=len(solves), key='sha256 of the cleaned BRep + design + every FE setting '
                '(TONGUE_FRONT included) + every argument; held / rigid callbacks bypass the cache')


CACHE_NEGATIVES = [('the 424fd26 fingerprint key', lambda: cache_safety(fingerprint_key_424fd26)),
                   ('a key without TONGUE_FRONT', lambda: cache_safety(key_without_tongue_front)),
                   ('a key that caches held / rigid callbacks', lambda: cache_safety(key_caching_callbacks))]


OLD, OLD_SRC = RH.cdad0bb_shape()
D_OLD = dict(RH.DESIGN_CDAD0BB)


def spreading(shape=None, d=None):
    """The U must not spread: under the realistic load (2 squash in front of 2 tennis, front-packed), at friction 0.3
    and 0, the 70 mm gap at the front racket's throat and the 40 mm opening open at most 1/STIFFER_MIN as much as on
    the part Andrey printed (cdad0bb, its committed STEP); the vertical droop there is no worse."""
    part, d = (PART, D) if shape is None else (shape, d)
    new = fe(part, d, cases=('realistic',), mus=('nominal', 'none'), stress=False)
    old = fe(OLD, D_OLD, cases=('realistic',), mus=('nominal', 'none'), stress=False)
    rows = {}
    for case, c in new['cases'].items():
        o = old['cases'][case]
        r70, r40 = o['d70'] / c['d70'], o['d40'] / c['d40']
        require(r70 >= STIFFER_MIN and r40 >= STIFFER_MIN, f'{case}: the gaps open {c["d70"]:.2f} / {c["d40"]:.2f} mm, '
                f'only {r70:.2f}x / {r40:.2f}x less than cdad0bb ({o["d70"]:.2f} / {o["d40"]:.2f}); needs {STIFFER_MIN}x')
        require(c['down'] <= o['down'] + 1e-6, f'{case}: droop {c["down"]:.3f} mm, more than cdad0bb {o["down"]:.3f}')
        rows[case] = dict(new={m: round(c[m], 3) for m in ('d70', 'd40', 'down', 'drop')},
                          cdad0bb={m: round(o[m], 3) for m in ('d70', 'd40', 'down', 'drop')},
                          less=dict(d70=round(r70, 2), d40=round(r40, 2), down=round(o['down'] / c['down'], 2),
                                    drop=round(o['drop'] / c['drop'], 2)))
    return dict(reference=OLD_SRC, cases=rows, fe_nodes=new['nodes'], fe_seconds=new['seconds'], model=new['model'])


def sequential_negative():
    """The fresh part first (cached), then the committed cdad0bb shape and design."""
    spreading()
    spreading(OLD, D_OLD)


SPREAD_NEGATIVES = [('cdad0bb itself', lambda: spreading(OLD, D_OLD)),
                    ('the new part first, then cdad0bb (cache)', sequential_negative),
                    ('a solid 8 mm back, no box', lambda: spreading(*variant(back=8.0, cavity=None)))]


def _fe_screen(rep, factor, lim):
    rows = {}
    for case, c in rep['cases'].items():
        sa, sz, ti = factor * c['sigma_along'], factor * c['sigma_z'], factor * c['tau_interlayer']
        require(sa <= lim['sigma_along'], f'{case} x{factor:g}: {sa:.2f} MPa along the layers at {c["sigma_along_at"]} (> {lim["sigma_along"]})')
        require(sz <= lim['z'], f'{case} x{factor:g}: {sz:.2f} MPa across the layers (> {lim["z"]:.1f})')
        require(ti <= lim['tau_interlayer'], f'{case} x{factor:g}: {ti:.2f} MPa interlayer shear (> {lim["tau_interlayer"]})')
        rows[case] = dict(sigma_along=round(sa, 2), at=c['sigma_along_at'], sigma_z=round(sz, 2), tau_interlayer=round(ti, 2))
    return rows


def _iface_screen(r, momentary):
    rows = {}
    for name, c in r['cases'].items():
        if c['momentary'] != momentary:
            continue
        lim = c['limits']
        z = max(c['interface_z_tension'], c['interface_z_compression'], c['lock_nut_roof_bearing'])
        require(z <= lim['z'], f"{name}: {z:.2f} MPa across the layers in the tongue / plate / nut roof (> {lim['z']:.1f})")
        require(c['lock_nut_roof_shear'] <= lim['tau_interlayer'], f"{name}: nut-roof punching {c['lock_nut_roof_shear']:.2f} MPa")
        require(c['lock_shank_tension'] <= lim['sigma_along'], f"{name}: M3 shank {c['lock_shank_tension']:.2f} MPa")
        rows[name] = dict(tongue_z_tension=round(c['interface_z_tension'], 2), tongue_z_compression=round(c['interface_z_compression'], 2),
                          nut_slot_z=round(c['nut_slot_z_tension'], 2), nut_roof_bearing=round(c['lock_nut_roof_bearing'], 2),
                          nut_roof_shear=round(c['lock_nut_roof_shear'], 2), shank=round(c['lock_shank_tension'], 2))
    require(rows, 'no interface cases')
    return rows


LOAD_CACHE = {}


def measured_loads(shape, d):
    key = fe_key(shape, d, dict(sustained=RH.SUSTAINED, momentary=RH.MOMENTARY))
    if key not in LOAD_CACHE:
        LOAD_CACHE[key] = RH.load_report(shape, d)
    return LOAD_CACHE[key]


def stress(shape=None, d=None, cases=('realistic', 'design', 'front'), mus=('none',)):
    """Hanging (sustained screens of the Ring holder): the collar by FE under the wedge, every case (realistic, design,
    all on the front frame) without friction (the largest push, so the largest stresses; u_holder.json has 0.3
    too); the tongue, plate, nut slot, nut roof and M3 shank by load_report
    (the wedge's pushes cancel inside the part: the interface sees only the weight and its moment)."""
    part, d = (PART, D) if shape is None else (shape, d)
    rep = fe(part, d, cases=cases, mus=mus, stress=True)
    lim = RH.SUSTAINED
    return dict(collar_fe=_fe_screen(rep, 1.0, lim), interface=_iface_screen(measured_loads(part, d), False),
                limits=lim, fe_seconds=rep['seconds'])


STRESS_NEGATIVES = [('cdad0bb (6 mm walls), all on the front frame', lambda: stress(OLD, D_OLD, cases=('front',), mus=('none',)))]


def momentary(shape=None, d=None, cases=('realistic', 'design', 'front'), mus=('none',)):
    """A racket dropped in: every case x2 (the Ring holder's set-down factor), the collar by FE and the interface by
    load_report, judged by the set-down screens (interlayer shear and Z / 1.5, along the layers unchanged)."""
    part, d = (PART, D) if shape is None else (shape, d)
    rep = fe(part, d, cases=cases, mus=mus, stress=True)
    require(RH.DROP == 2.0, 'momentary factor is not 2')
    return dict(collar_fe=_fe_screen(rep, RH.DROP, RH.MOMENTARY), interface=_iface_screen(measured_loads(part, d), True),
                limits=RH.MOMENTARY)


MOMENTARY_NEGATIVES = [('cdad0bb (6 mm walls), all on the front frame', lambda: momentary(OLD, D_OLD, cases=('front',), mus=('none',)))]


def clamp_load(shape=None, d=None):
    """Moments about the lock line and the rod axis against a 5 kg J hook (its floor centre measured on hook-j.step):
    spread <= 1.0x; all at the front within the Ring holder's hanging budget; x2 drop within its set-down budget."""
    part, d = (PART, D) if shape is None else (shape, d)
    r = measured_loads(part, d)
    s, f, f2 = r['cases']['spread'], r['cases']['front'], r['cases']['front_drop_x2']
    require(abs(r['hook_j']['floor_centre_y'] - 44.8) < .01, f"hook-j floor centre y {r['hook_j']['floor_centre_y']}")
    for name, value, limit in (('spread, lock line', s['lock_line_vs_j'], 1.0), ('spread, rod axis', s['rod_axis_vs_j'], 1.0),
                               ('front, lock line', f['lock_line_vs_j'], CLAMP_LIMITS['hang_lock']),
                               ('front, rod axis', f['rod_axis_vs_j'], CLAMP_LIMITS['hang_rod']),
                               ('front x2 drop, lock line', f2['lock_line_vs_j'], CLAMP_LIMITS['set_down']),
                               ('front x2 drop, rod axis', f2['rod_axis_vs_j'], CLAMP_LIMITS['set_down'])):
        require(value <= limit, f'{name}: {value:.3f}x a 5 kg J hook (> {limit}x)')
    return dict(hook_j=r['hook_j'], budget=dict(spread=1.0, front=CLAMP_LIMITS),
                spread=dict(y=s['load_y'], lock=round(s['lock_line_vs_j'], 3), rod=round(s['rod_axis_vs_j'], 3)),
                front=dict(y=f['load_y'], lock=round(f['lock_line_vs_j'], 3), rod=round(f['rod_axis_vs_j'], 3),
                           drop_lock=round(f2['lock_line_vs_j'], 3), drop_rod=round(f2['rod_axis_vs_j'], 3)))


CLAMP_NEGATIVES = [('collar 60 mm farther out', lambda: clamp_load(*variant(neck_extra=60.0)))]


OBS = RH._obstacles()


COUNTEREXAMPLE = [((sx * 11.0, 32.85, -19.5), (sx * 11.0, 32.85, BED)) for sx in (-1, 1)]   # an R5.5
# sphere at (+-11, 32.85, -19.5) touches the neck's bed edge at (+-11, 32.85, -14) clear of everything,
# which the earlier 10-90 %, 4-direction probe had called unreachable


def bed_edges(shape=None, d=None, rule=RH.FINISH_RULE, rows=None, probe=None):
    """Every bed edge in front of the plate, no exclusion: the probe (a free R5.5 sphere, half the thinnest frame beam,
    at both ends and 3 points between, from 45 deg to straight below, clear of the holder, clamp, cover, rod and wall)
    proves an edge reachable or leaves it INCONCLUSIVE, never unreachable; every edge of either kind is on the print
    instructions' deburr list. The collar walls' bed edges are also protected: a racket surface within PHI_MIN of
    vertical touches the R2 round, not the first layer bulged 0.2 mm (measured on the solid's section); the neck's two
    plain sides are deburred only (their exposure is reported). The probe is not blind: every pocket-facing edge and
    both lip ends come out reachable, and the counterexample sphere is free and its neck edges reachable."""
    part, d = (PART, D) if shape is None else (shape, d)
    L = RH.layout(d)
    if rows is None:
        if (probe is None and not FRESH and report.get('fe_input') == RH.fe_identity(part, d)
                and report.get('bed_obstacles') == RH.obstacle_identity(OBS)):
            saved = sealed_block(report, 'bed_edges', 'bed_seal', [report['fe_input'], report['bed_obstacles']], 'bed-edge')
            rows = RH.apply_rule([dict(r) for r in saved], d, rule)
        else:
            rows = RH.bed_edge_report(part, d, rule, OBS, minimum_exposure=PHI_MIN, **(probe or {}))
        if shape is None and probe is None:
            BED_ROWS[:] = rows                        # the negatives re-judge these rows under other deburr lists
    else:
        rows = RH.apply_rule([dict(r) for r in rows], d, rule)
    off = [r['mid'] for r in rows if not r['finish']]
    require(not off, f'{len(off)} bed edges ({sum(not r["reachable"] for r in rows if not r["finish"])} of them '
            f'inconclusive) not on the deburr list, e.g. {off[:3]}')
    bad = [r for r in rows if not r['neck'] and r['exposure_deg'] < PHI_MIN]          # (nan when not computed: no row)
    require(not bad, f"{len(bad)} collar bed edges exposed below {PHI_MIN} deg, e.g. "
            f"{[(r['mid'], r['exposure_deg']) for r in bad[:3]]}")
    for r in rows:
        q = (r['mid'][0] + 3 * r['normal'][0], r['mid'][1] + 3 * r['normal'][1])
        facing = abs(q[0]) < d['pocket_w'] / 2 and L['y_in0'] < q[1] < L['y_in1']
        lip_end = abs(r['mid'][1] - L['yl']) < .5 and abs(abs(r['mid'][0]) - d['opening'] / 2) < 2.0
        require(r['reachable'] or not (facing or lip_end), f"probe: the pocket-facing / lip-end bed edge at {r['mid']} "
                                                           'came out inconclusive')
    require(sum(1 for r in rows if abs(r['mid'][1] - L['yl']) < .5 and abs(abs(r['mid'][0]) - d['opening'] / 2) < 2.0
                and r['reachable'] and r['finish']) == 2, 'both lip ends must be reachable and deburred')
    cex = []
    for centre, touch in COUNTEREXAMPLE:
        ball = Part.makeSphere(RH.PROBE_R, V(*centre))
        require(RH.ball_free(ball, part, OBS), f'counterexample sphere at {centre} meets something')
        on = min(e.distToShape(Part.Vertex(V(*touch)))[0] for e in part.Edges if e.BoundBox.ZMax <= BED + 1e-6)
        require(on < 1e-6 and abs(V(*centre).distanceToPoint(V(*touch)) - RH.PROBE_R) < 1e-6,
                f'counterexample: {touch} is {on:.4f} mm off the bed edges, or not R{RH.PROBE_R} from {centre}')
        edge = [r for r in rows if r['neck'] and r['mid'][0] * touch[0] > 0]
        require(len(edge) == 1, f'neck bed edge at x {touch[0]:+.0f}: {len(edge)} found')
        require(edge[0]['reachable'] and edge[0]['finish'], f"neck bed edge at x {touch[0]:+.0f} (the counterexample "
                f"sphere touches it from {centre}) came out {edge[0]['reach']}")
        cex.append(dict(sphere=centre, touches=touch, edge_reach=edge[0]['reach'], edge_probe=edge[0]['probe']))
    return dict(edges=len(rows), reachable=sum(r['reachable'] for r in rows),
                inconclusive=[r['mid'] for r in rows if not r['reachable']], deburred=sum(r['finish'] for r in rows),
                min_exposure_collar_deg=min((r['exposure_deg'] for r in rows if not r['neck']), default=None), phi_min=PHI_MIN,
                neck=[dict(mid=r['mid'], reach=r['reach'], probe=r['probe'], exposure_deg=r['exposure_deg'],
                           deburred=r['finish']) for r in rows if r['neck']],
                counterexample=cex, bulge=RH.BULGE, probe_r=RH.PROBE_R, probe_deg=RH.PROBE_DEG,
                probe_samples=RH.PROBE_SAMPLES, finish=RH.PRINT_SETTINGS['finish'],
                elephant_foot=RH.PRINT_SETTINGS['elephant_foot'], rows=rows)


BED_ROWS = []


BED_NEGATIVES = [('plain 90-deg bed edges (no round, no run-out)', lambda: bed_edges(*variant(bottom='square'))),
                 ('deburr list of a27b92f (the neck exempt)', lambda: bed_edges(rule='collar', rows=BED_ROWS)),
                 ('deburr list only the pocket-facing edges', lambda: bed_edges(rule='inner', rows=BED_ROWS)),
                 ('the a27b92f probe (10-90 % of each edge, 4 directions)', lambda: bed_edges(
                     probe=dict(fractions=(.1, .3, .5, .7, .9), degs=(50.0, 65.0, 80.0, 89.0), exposure=False)))]


def neighbours():
    out = [('own clamp front', FRONT), ('own clamp rear', REAR), ('own cover', COVER), ('own rod', ROD)]
    for sx in (-1, 1):
        for name, s in (('clamp front', FRONT), ('clamp rear', REAR), ('cover', COVER), ('hook-j', REF), ('rod', ROD)):
            s = s.copy(); s.translate(V(sx * PITCH, 0, 0))
            out.append((f'{name} at x {sx * PITCH:+.0f}', s))
    return out


OBST = neighbours()


def clearances(shape=None):
    """The collar (in front of the plate: behind it the part is hook-j) at rest and lifted 50 mm, against its own clamp,
    cover and rod and a clamp, cover, hook-j and rod on both neighbouring rods at the same height."""
    part = PART if shape is None else shape
    arm = part.common(Part.makeBox(400, 400, 200, V(-200, PF, -100)))
    lift = sweep(arm, V(0, 0, LIFT))
    gaps = {}
    for name, ob in OBST:
        rest = arm.common(ob).Volume if arm.BoundBox.intersect(ob.BoundBox) else 0.0
        require(rest < EPS, f'the collar meets the {name} ({rest:.3f} mm³)')
        up = hit(lift, ob)
        require(up < EPS, f'lifting 50 mm, the collar hits the {name} ({up:.3f} mm³)')
        if 'hook-j' in name or 'clamp front at' in name:
            gaps[name] = round(arm.distToShape(ob)[0], 2)
    return dict(lift_mm=LIFT, gaps_mm=gaps)


CLEAR_NEGATIVES = [('pocket 150 wide (reaches the neighbouring hook)', lambda: clearances(variant(pocket_w=150.0)[0]))]


def holder_pair(shape=None, dz=None, d=None):
    """Two U holders on adjacent rods (90 mm apart), the second dz higher: clear of each other (>= GAP_MIN), and
    the lower one lifted off its full 50 mm clear of the upper one (no overlap along the sweep, >= GAP_MIN at the top). dz = RH.HOLDER_PAIR_DZ, the
    stated rule; it is also checked to be tight (the measured minimum plus under 1 mm)."""
    part = PART if shape is None else shape
    d = D if d is None else d
    rule = RH.holder_pair_dz(d, PITCH)
    dz = rule if dz is None else dz
    rows = {}
    for sx in (1, -1):
        upper = part.copy(); upper.translate(V(sx * PITCH, 0, dz))
        gap = part.distToShape(upper)[0]
        require(gap >= GAP_MIN - 1e-6, f'holders on adjacent rods {dz:g} mm apart: {gap:.3f} mm between them')
        lift = hit(sweep(part, V(0, 0, LIFT)), upper)
        require(lift < EPS, f'holders {dz:g} mm apart: lifting the lower one {LIFT:g} mm hits the upper one ({lift:.3f} mm³)')
        lifted = part.copy(); lifted.translate(V(0, 0, LIFT))
        top = lifted.distToShape(upper)[0]
        require(top >= GAP_MIN - 1e-6, f'holders {dz:g} mm apart: lifted {LIFT:g} mm the lower one comes within {top:.3f} mm '
                f'of the upper one (< {GAP_MIN})')
        rows[f'neighbour at x {sx * PITCH:+.0f}'] = dict(at_rest=round(gap, 3), lifted=round(top, 3))
    side = part.copy(); side.translate(V(PITCH, 0, 0))
    overlap = part.common(side).Volume
    lo, hi = (0.0, 0.0) if rule == 0 else (LIFT, LIFT + d['height'] + 2.0)                           # the measured minimum: gap >= GAP_MIN with the lift done
    if rule:
        # Parallel top/bottom faces usually govern. Prove that narrow bracket with exact distances first;
        # retain the bounded search if a different shape's rounds govern instead.
        candidate = LIFT + d['height'] + GAP_MIN
        above = part.copy(); above.translate(V(PITCH, 0, candidate - LIFT))
        below = part.copy(); below.translate(V(PITCH, 0, candidate - .009 - LIFT))
        if part.distToShape(above)[0] >= GAP_MIN - 1e-6 and part.distToShape(below)[0] < GAP_MIN - 1e-6:
            lo, hi = candidate - .009, candidate
    for _ in range(18):
        if hi - lo <= .01:  # a certified 0.01 mm bracket suffices for the 1 mm placement margin
            break
        mid = (lo + hi) / 2
        o = part.copy(); o.translate(V(PITCH, 0, mid - LIFT))
        lo, hi = (mid, hi) if part.distToShape(o)[0] < GAP_MIN else (lo, mid)
    if dz == rule and rule > 0:
        require(hi <= dz + 1e-6 and dz - hi < 1.0, f'stated rule {dz:g} mm against a measured minimum of {hi:.2f} mm')
    return dict(rule_dz_mm=dz, measured_min_dz_mm=round(hi, 2), min_dz_bracket_mm=[lo, hi], gaps_at_rule=rows, same_height_overlap_mm3=round(overlap, 1),
                lift_mm=LIFT, note='clamp centre to clamp centre, adjacent rods; empty holders (with rackets the heads '
                                   'reach past rods n+-1 and n+-2 too)')


PAIR_NEGATIVES = [('side by side at the same height', lambda: holder_pair(dz=0.0)),
                  ('65 mm apart: lifted, the lower one touches the upper one', lambda: holder_pair(dz=65.0)),
                  ('20 mm apart: clear, but the lower one cannot be lifted off', lambda: holder_pair(dz=20.0))]


def lock_key(shape=None):
    """integrate.py's L-key (short arm in the lock screw, long arm level, 60-deg strokes into the room, the hand) and
    the straight access below the lock: none meets the part."""
    part = PART if shape is None else shape
    acc = SimpleNamespace(x0=0.0, y0=0.0, lock_y=LOCK_Y, h=0.0)
    tools = lkey_solids(acc) + [
        ('M3 head path Ø5.7', Part.makeCylinder(2.85, 83, V(0, LOCK_Y, -102))),
        ('driver shaft Ø3', Part.makeCylinder(1.5, 80, V(0, LOCK_Y, -102))),
        ('slim handle Ø14', Part.makeCylinder(7, 50, V(0, LOCK_Y, -102)))]
    rows = {}
    for label, tool in tools:
        v = part.common(tool).Volume if part.BoundBox.intersect(tool.BoundBox) else 0.0
        require(v < EPS, f'the {label} meets the part ({v:.3f} mm³)')
        rows[label] = round(part.distToShape(tool)[0], 2)
    rows['note'] = 'with the rackets out: their handles hang where the key swings'
    return rows


LOCK_NEGATIVES = [('a lug hanging under the collar, in the key stroke', lambda: lock_key(
    PART.fuse(lug(-2, 2, 45, 49, -45, -13.9)).removeSplitter()))]


GATES = []


def gate(name, positive, negatives=()):
    GATES.append((name, positive, negatives))


gate('files_current', files_current, [('built with a 71 mm pocket', lambda: files_current(variant(pocket_w=71.0)[0])),
                                     ('STL with one vertex moved 1 µm', stl_nudged_negative)])
gate('clean_solid', clean_solid, [('a stray second solid', lambda: clean_solid(Part.makeCompound([PART, lug(200, 210, 0, 10, 0, 10)])))])
gate('interface_identical_to_hook_j', interface_identical, interface_negatives())
gate('print_pose_support_free_45', print_pose, POSE_NEGATIVES)
gate('pocket_opening_dimensions', pocket, POCKET_NEGATIVES)
gate('racket_envelope_clear', envelope, ENVELOPE_NEGATIVES)
gate('box_section_skins', box_section, BOX_NEGATIVES)
gate('fe_cache_never_reuses_other_inputs', cache_safety, CACHE_NEGATIVES)
gate('saved_results_sealed', saved_results_sealed, SEAL_NEGATIVES)
gate('spreading_3x_less_than_cdad0bb', spreading, SPREAD_NEGATIVES)
gate('rim_radii_no_sharp_edges', rims, RIM_NEGATIVES)
gate('bed_edges_reachable_protected_deburred', bed_edges, BED_NEGATIVES)
gate('clamp_cover_pull_off', cover_pull, COVER_NEGATIVES)
gate('collar_stress_sustained', stress, STRESS_NEGATIVES)
gate('momentary_drop_2x_stress', momentary, MOMENTARY_NEGATIVES)
gate('clamp_load_vs_5kg_j_hook', clamp_load, CLAMP_NEGATIVES)
gate('clearance_clamp_neighbours_lift', clearances, CLEAR_NEGATIVES)
gate('holder_pair_on_adjacent_rods', holder_pair, PAIR_NEGATIVES)
gate('lock_l_key_below', lock_key, LOCK_NEGATIVES)

assert [g[0] for g in GATES] == ORDER, 'ORDER is not the gate list'
for name, positive, negatives in GATES:
    if ONLY is None or name in ONLY:
        run(name, positive, negatives)

if '--results' in sys.argv:                     # a group of the parent: its records, the parent writes the file
    Path(sys.argv[sys.argv.index('--results') + 1]).write_text(json.dumps(results, default=str))
    sys.exit(1 if not results or any(v['status'] != 'PASS' for v in results.values()) else 0)
failed = [k for k, v in results.items() if v['status'] != 'PASS'] + ([] if results else ['no gate ran'])
if time.time() - T0 > 120:
    failed.append('script exceeded 120 s')
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(CAD / f'{CODE}-checks.json', records.write(CAD / f'{CODE}-checks.json', dict(
    seconds=round(time.time() - T0, 1), gates=results, failed=failed), ok=not failed, commit='--fresh' not in sys.argv and not SUBSET,
    why='a subset of the gates' if SUBSET else 'an opt-in run', indent=1, default=str)))
print(f"{len(results) - len(failed)}/{len(results)} gates pass, total {time.time() - T0:.1f} s"
      + (f' (a subset: {len(results)} of the {len(ORDER)} gates, --gates {",".join(ONLY)})' if SUBSET else '')
      + (f'; FAILED: {failed}' if failed else ''))
sys.exit(1 if failed else 0)

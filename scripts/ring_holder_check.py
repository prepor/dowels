"""Audit the Ring holder (scripts/ring_holder.py): saved files and fresh builds.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/ring_holder_check.py [--serial]

The gates run in three independent groups, each its own process, at once (ORDER / GROUPS below; --serial: one process).

Every gate measures built geometry (the saved STEP/STL and fresh solids from ring_holder.py) and
also runs a NEGATIVE variant, a deliberately wrong input that must fail the same gate; a gate whose
negative passes is a FAIL. The first test print (bore Ø35.5 / throat 32.9, "way too loose") is the
negative of the hold gate; the coupon's 3-notch fit (RING_FIT -0.20, too loose per Andrey's test) is the
negative of the fit spec. Each gate prints its time (AGENTS.md: <= 30 s a gate, <= 2 min the
script). Writes cad/accessories/ring-holder-checks.json and exits non-zero on any FAIL.
Digital geometry only: unprinted, no load rating. The strain and stress limits are SCREENING limits from the
static PETG Basic TDS data, not proven: ring_holder.VALIDATION_TESTS proves or moves them.
"""
import check_runtime  # bound worker pools before loading FreeCAD / numpy

import hashlib
import json
import math
import pickle
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Any

T0 = time.time()
sys.dont_write_bytecode = True

# The gates in their record order, and three independent groups, each run in its own process at once (47.7 s
# in one process at load ~35). snap_strain and snap_hold share a group (one snap cache); every process
# builds the shared parts itself (~0.5 s). --serial: one process.
# The offered item diameters (the ring rule, generator README "Generic holder dimensions"): fresh parts at the specimen diameters, three gates each, and the
# negatives of the diameter rule, in their own groups (the lower limit is ring_holder.RING_ITEM_RANGE).
DIAMETERS = ['23', '23.1', '25', '30', '40']
ORDER = ['files_current', 'ring_holder_preview_record', 'print_pose_support_free', 'interface_identical_to_hook_j',
         'ring_bore_throat_spec', 'ring_unchanged_30mm_translation', 'coupon_slices', 'snap_strain',
         'snap_entry_full_catch_range', 'snap_hold_no_wobble', 'hanging_load', 'clamp_load_budget',
         'web_plate_tongue_lock_strength', 'elastic_tip_sag', 'clearance_clamp_cover_rod', 'default_stl_bytes',
         'ring_rule_record'] + [f'diameter_{x}_{g}' for x in DIAMETERS for g in ('ring', 'entry', 'loads')] \
    + [f'diameter_negatives_{i}' for i in (1, 2, 3)]
GROUPS = [['files_current', 'ring_holder_preview_record', 'print_pose_support_free', 'interface_identical_to_hook_j',
           'ring_bore_throat_spec', 'ring_unchanged_30mm_translation', 'coupon_slices', 'snap_strain', 'snap_hold_no_wobble'],
          ['snap_entry_full_catch_range', 'hanging_load', 'clamp_load_budget', 'default_stl_bytes', 'ring_rule_record'],
          ['web_plate_tongue_lock_strength', 'elastic_tip_sag', 'clearance_clamp_cover_rod']] \
    + [[f'diameter_{x}_{g}' for g in ('ring', 'entry', 'loads')] for x in DIAMETERS] \
    + [['diameter_negatives_1'], ['diameter_negatives_2', 'diameter_negatives_3']]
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
            procs.append((subprocess.Popen([sys.executable, '-B', __file__, '--gates', ','.join(group), '--results', str(out)],
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1), out))

        def relay(proc, i):
            for line in proc.stdout:
                print(line.rstrip('\n') if line.startswith(('PASS', 'FAIL', '    ')) else f'[group {i + 1}] {line.rstrip()}', flush=True)
        threads = [threading.Thread(target=relay, args=(p, i)) for i, (p, _) in enumerate(procs)]
        for t in threads:
            t.start()
        results, failed, extra = {}, [], {}
        for i, (proc, out) in enumerate(procs):
            proc.wait()
            threads[i].join()
            if out.exists():
                got = json.loads(out.read_text())
                results.update(got['gates']); extra = got['extra']
            if proc.returncode or not out.exists():
                failed.append(f'group {i + 1} exited {proc.returncode}')
    results = {k: results[k] for k in ORDER if k in results}
    failed = [k for k, v in results.items() if v['status'] != 'PASS'] + failed + [f'{k}: not run' for k in ORDER if k not in results]
    if time.time() - T0 > 120:
        failed.append('script exceeded 120 s')
    import records  # (the committed record without its timings; the whole run in out/records/)
    rec = Path(__file__).resolve().parents[1] / 'cad/accessories/ring-holder-checks.json'
    print(records.say(rec, records.write(rec, dict(seconds=round(time.time() - T0, 1), gates=results, failed=failed, **extra),
                                         ok=not failed, default=str)))
    print(f"{len(results) - len(failed)}/{len(ORDER)} gates pass, total {time.time() - T0:.1f} s ({len(GROUPS)} groups at once)"
          + (f'; FAILED: {failed}' if failed else ''))
    sys.exit(1 if failed else 0)
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import MeshPart  # noqa: E402
import numpy as np  # noqa: E402

import ring_holder as PH  # noqa: E402
from params import BED_X, BED_Y, BED_Z  # noqa: E402

V = A.Vector
ROOT = Path(__file__).resolve().parents[1]
CAD, PRINT = ROOT / 'cad/accessories', ROOT / 'print/accessories'
report = json.loads((CAD / 'ring-holder.json').read_text())
assert report['source_sha256'] == hashlib.sha256((ROOT / 'scripts/ring_holder.py').read_bytes()).hexdigest(), \
    'Stale build: run scripts/ring_holder.py'

EPS = 1e-3                  # mm³: below this an overlap is a contact
OVERHANG_NZ = -math.sqrt(0.5)  # strict 45 degrees; analytic bed chamfers checked separately
FIRST_LAYERS = 0.6          # mm above the bed: the 45° bed chamfers live here
BRIDGE_ZONE = dict(x=(-3.5, 3.5), y=(14.4, 22.9), z=(-11.1, -5.9))   # hook-j's nut-slot roof and lock-bore end (qualified on the coupon)
# Fit (CAD, a side). Andrey's coupon test: the tightest slice (RING_FIT -0.20: preload 0.65, opening 3.80) was still
# too loose, so the ring must be clearly tighter: at least TIGHTER_THAN_TEST more a side on both. Upper ends: sanity.
TESTED_TOO_LOOSE = PH.COUPON_TEST['fits'][3]  # -0.20
TIGHTER_THAN_TEST = 0.15
PRELOAD_SPEC = (PH.DESIGN['preload'] - TESTED_TOO_LOOSE + TIGHTER_THAN_TEST, 1.20)   # (0.80, 1.20)
DELTA_SPEC = (PH.DESIGN['delta'] - TESTED_TOO_LOOSE + TIGHTER_THAN_TEST, 4.60)       # (3.95, 4.60)
WRAP_MIN = 235.0            # deg of bore round the barrel
MOUTH_MIN = 41.0            # mm between the lip ends: catches the barrel +-3 mm off centre
# Snap and hold (ring_holder.CASES): strains from the PETG Basic TDS (ring_holder.STRAIN_*)
HUG_MIN = 2.0               # N a side, seated, loose case: the ring still grips (no wobble)
RETAIN_MIN = 8.0            # N pull-out with NO friction, loose case: a geometric hold, not friction alone
PULL_MIN = 25.0             # N pull-out, nominal (as he prints), mu 0.3: well above a bump at the handle (~10 N)
PUSH_NOMINAL_MAX = 50.0     # N push-in, nominal, mu 0.3: a firm one-hand push (Andrey asked for more aggressive)
PUSH_MAX = 80.0             # N push-in, worst realistic: the tight case (printer at its tightest), mu 0.5
COVER_TRAVEL = PH.COVER_PLUG_L + 0.5
OLD_RING = dict(preload=-0.20, delta=1.10)    # the first print: bore Ø35.5 / throat 32.9
# Measured from 5b5641e's saved STEP, beyond the connection's mounting round. These values
# are deliberately independent of DESIGN and of a fresh zero-extension build.
FROZEN_RING: dict[str, Any] = dict(commit='5b5641e', cut_y=58.11, axis_y=80.5, axis_from_wall=101.5,
                   volume_mm3=9619.880411693428, area_mm2=8133.564919509605,
                   bbox=(-22.464222803641125, 22.464222803641153, 58.11, 99.07224848378313, -14.0, 23.0),
                   bore_d=33.4, throat=27.1)
CLAMP_LIMITS = dict(hang_lock=1.6, hang_rod=1.1, set_down=3.1)
CLAMP_ACCEPTANCE = ('2026-10-30: Andrey asked for the 30 mm move; clamp load ~1.5x a 5 kg J hook at rest, '
                    'to be confirmed by his load test. Bound 2.5 kg hanging to 1.6x at the lock line and 1.1x '
                    'about the rod; bound the x2 set-down case to 3.1x at either axis. '
                    'These are load-comparison budgets, not a tested clamp rating.')
ONE_LIP_SAG_MAX = 3.0
ONE_LIP_SAG_BASIS = ('2 kg on one lip: serviceability screen of 3 mm (about 8% of the 37 mm ring height) '
                     'for asymmetric seating; normal two-lip seating retains its 2 mm limit. '
                     'Immediate elastic sag only; creep and clamp/rod slip still require the hang test.')
results = {}


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def gate(positive, negatives=()):
    """negatives: [(label, function)] or [(label, function, reason)], every one must fail the gate; with a reason (a
    regular expression) only by failing for that reason (the ring rule's negatives)."""
    rec = {}
    try:
        rec.update(status='PASS', evidence=positive())
    except AssertionError as exc:
        rec.update(status='FAIL', error=str(exc)[:1500])
    except Exception as exc:  # noqa: BLE001
        rec.update(status='FAIL', error='gate crashed: ' + repr(exc), traceback=traceback.format_exc())
    rec['negatives'] = []
    for label, negative, *reason in negatives:
        try:
            negative()
            rec['negatives'].append(dict(variant=label, failed_as_required=False))
            rec['status'] = 'FAIL'
            rec.setdefault('error', f'negative variant [{label}] passed: the gate cannot fail')
        except AssertionError as exc:
            named = not reason or re.search(reason[0], str(exc))
            rec['negatives'].append(dict(variant=label, failed_as_required=bool(named), message=str(exc)[:500],
                                         **({'reason': reason[0]} if reason else {})))
            if not named:
                rec['status'] = 'FAIL'
                rec.setdefault('error', f'negative variant [{label}] failed for another reason than /{reason[0]}/: {str(exc)[:200]}')
        except Exception as exc:  # noqa: BLE001
            rec['negatives'].append(dict(variant=label, failed_as_required=False, crashed=repr(exc)))
            rec['status'] = 'FAIL'
    return rec


def run(name, positive, negative=None, label='', more=()):
    t = time.time()
    rec = gate(positive, ([(label, negative)] if negative is not None else []) + list(more))
    rec['seconds'] = round(time.time() - t, 2)
    if rec['seconds'] > 30:
        rec.update(status='FAIL', error=f"check exceeded 30 s: {rec['seconds']:.2f} s")
    results[name] = rec
    print(f"{rec['status']} {name} ({rec['seconds']:.1f} s)",
          rec.get('error', '')[:300] if rec['status'] == 'FAIL' else '', flush=True)
    for neg in rec['negatives']:
        if neg.get('failed_as_required'):
            print(f"    negative [{neg['variant']}] fails: {neg['message'][:130]}", flush=True)


def variant(fit=None, **kw):
    d = dict(PH.DESIGN); d.update(kw)
    return PH.build_shape(d, fit=fit)


_FIT = {}


def fit_variant(fit):
    """The holder at another RING_FIT (cached: two gates use it)."""
    if fit not in _FIT:
        _FIT[fit] = PH.build_shape(fit=fit)
    return _FIT[fit]


NEXT_STEP = -0.50           # the next tighter RING_FIT: printed to CAD it must fail the screens


def ring_moved(dy, extension=None):
    """A broken part: the ring 'dy' closer to the clamp (the plate and tongue unchanged)."""
    design = PH.DESIGN if extension is None else dict(PH.DESIGN, extension=extension)
    d = PH.derive(design)
    ring = PH.ring_solid(d); ring.translate(V(0, dy, 0))
    shape = PH.hook_interface().fuse(ring).removeSplitter()
    d['OY'] += dy
    return shape, d


# ---------------------------------------------------------------- shared builds (timed)
t = time.time()
SHAPE, D = PH.build_shape()
COUPON, COUPON_MAP = PH.build_coupon()
REF = Part.read(str(CAD / 'hook-j.step'))
FRONT = Part.read(str(CAD / 'clamp-front.step'))
COVER = Part.read(str(CAD / 'cover.step'))
print(f'build: Ring holder, ring coupon, references read ({time.time() - t:.1f} s)', flush=True)
require(time.time() - t <= 30, 'shared builds exceeded 30 s')
print(f'NOTE: every strain / stress limit here is a {PH.LIMIT_STATUS} (tests: ring-holder.json validation_tests)', flush=True)


# ---------------------------------------------------------------- gates
def files_current(broken=None):
    ev = {}
    for folder, suffix in ((CAD, '.step'), (PRINT, '.stl'), (ROOT / 'drawings/accessories', '.png')):
        require(not list(folder.glob('*ring-holder-rect' + suffix)), f'retired rectangular holder in {folder}')
    require('ring-holder-rect' not in report['parts'], 'retired rectangular holder in build report')
    for code, shape, solids in (('ring-holder', broken or SHAPE, 1),
                                ('ring-coupon', COUPON, len(PH.COUPON_FITS))):
        step = Part.read(str(CAD / f'{code}.step'))
        mesh = Mesh.Mesh(str(PRINT / f'{code}.stl'))
        require(abs(step.Volume - shape.Volume) < 1e-3 * shape.Volume, f'{code}.step is not the current build')
        require(len(step.Solids) == solids, f'{code}.step has {len(step.Solids)} solids, not {solids}')
        require(mesh.isSolid() and abs(mesh.Volume - shape.Volume) < 0.01 * shape.Volume,
                f'{code}.stl: not closed solids of the current volume ({mesh.Volume:.0f} vs {shape.Volume:.0f})')
        require(abs(mesh.BoundBox.ZMin) < 1e-6, f'{code}.stl is not on the bed (z min {mesh.BoundBox.ZMin})')
        require(mesh.BoundBox.XLength < BED_X and mesh.BoundBox.YLength < BED_Y and mesh.BoundBox.ZLength < BED_Z, 'bed size')
        ev[code] = dict(volume=round(shape.Volume, 1), mass_g=round(shape.Volume * PH.PETG_BASIC['density'] * 1e-3, 1),
                        size=[round(mesh.BoundBox.XLength, 1), round(mesh.BoundBox.YLength, 1), round(mesh.BoundBox.ZLength, 1)])
    return ev


def files_negative():
    files_current(ring_moved(-1.0)[0])


def print_pose(meshes=None):
    """Support-free as printed: no face below 45° except the 0.6 mm of bed chamfers and hook-j's bridges."""
    ev = {}
    if meshes is None:
        meshes = [('ring-holder', Mesh.Mesh(str(PRINT / 'ring-holder.stl')), SHAPE),
                  ('ring-coupon', Mesh.Mesh(str(PRINT / 'ring-coupon.stl')), COUPON)]
    for code, mesh, shape in meshes:
        bb = shape.BoundBox
        off = np.array([-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin])
        pts = np.array([[p.x, p.y, p.z] for p in mesh.Points])
        tri = np.array([f.PointIndices for f in mesh.Facets])
        a, b, c = pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]]
        n = np.cross(b - a, c - a); area = np.linalg.norm(n, axis=1) / 2
        nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        cen = (a + b + c) / 3 - off                     # back to the part's own coordinates for the bridge zone
        zmax = np.max(np.stack([a[:, 2], b[:, 2], c[:, 2]]), axis=0)
        zone = np.zeros(len(tri), bool)
        if code != 'ring-coupon':
            zone = np.ones(len(tri), bool)
            for k, (lo, hi) in zip(range(3), (BRIDGE_ZONE['x'], BRIDGE_ZONE['y'], BRIDGE_ZONE['z'])):
                zone &= (cen[:, k] >= lo) & (cen[:, k] <= hi)
        over = (nz < OVERHANG_NZ - 1e-6) & (zmax > FIRST_LAYERS) & ~zone
        bed = (nz < -0.999) & (zmax < 1e-6)
        over_area, bed_area = float(area[over].sum()), float(area[bed].sum())
        require(over_area < 1e-6, f'{code}: {over_area:.1f} mm² of overhang outside the bed chamfers and hook-j bridges '
                                 f'(lowest at z {float(((a + b + c) / 3)[over][:, 2].min()) if over.any() else 0:.2f})')
        require(bed_area > 150, f'{code}: bed contact only {bed_area:.0f} mm²')
        # Curved 45-degree chamfers tessellate into slightly steeper chord triangles. Verify
        # their exact CAD normals instead of silently exempting all first-layer overhangs.
        worst = 0.0
        for face in shape.Faces:
            fb = face.BoundBox
            if fb.ZMax > bb.ZMin + FIRST_LAYERS or fb.ZMax < bb.ZMin + 1e-6:
                continue
            u0, u1, v0, v1 = face.ParameterRange
            for u in np.linspace(u0, u1, 3):
                for v in np.linspace(v0, v1, 3):
                    point = face.valueAt(float(u), float(v))
                    if not face.isInside(point, 1e-6, True):
                        continue
                    normal = face.normalAt(float(u), float(v))
                    require(normal.z >= OVERHANG_NZ - 1e-6,
                            f'{code}: first-layer face exceeds 45 degrees (normal z {normal.z:.6f})')
                    worst = max(worst, math.degrees(math.asin(max(0, -normal.z))))
        ev[code] = dict(overhang_mm2=round(over_area, 2), bed_contact_mm2=round(bed_area),
                        max_bed_chamfer_overhang_deg=round(worst, 6), limit_deg=45)
    return ev


def print_pose_negative():
    d = PH.derive(PH.DESIGN)
    ring = PH.ring_solid(d)
    ring = ring.common(Part.makeBox(200, 200, 40, V(-100, -100, -12.5)))     # the ring starts 1.5 mm above the bed
    shape = PH.hook_interface().fuse(ring).removeSplitter()
    bb = shape.BoundBox
    pose = shape.copy(); pose.translate(V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin))
    mesh = MeshPart.meshFromShape(Shape=pose, LinearDeflection=.05, AngularDeflection=.2, Relative=False)
    print_pose([('broken', mesh, shape)])


def shallow_ramp_negative():
    """44.5 degrees above horizontal: the former -0.72 normal threshold wrongly allowed this."""
    pts = [V(x, 40, z) for x, z in [(2.9, -6), (12, -6 + 9.1 * math.tan(math.radians(44.5))),
                                  (12, 10), (2.9, 10), (2.9, -6)]]
    shape = SHAPE.fuse(Part.Face(Part.makePolygon(pts)).extrude(V(0, 2, 0)))
    bb = shape.BoundBox
    pose = shape.copy(); pose.translate(V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin))
    mesh = MeshPart.meshFromShape(Shape=pose, LinearDeflection=.05, AngularDeflection=.2, Relative=False)
    print_pose([('shallow ramp', mesh, shape)])


def interface_identical(shape=None):
    """Tongue, plate, lock bore and captive-nut pocket remain identical to the round hook-j."""
    part = SHAPE if shape is None else shape
    box = Part.makeBox(80, PH.PLATE_FRONT_Y - 1e-4 - 5, 80, V(-40, 5, -40))
    a, b = part.common(box), REF.common(box)
    xor = a.cut(b).Volume + b.cut(a).Volume
    require(xor < EPS, f'tongue/plate/lock differ from hook-j by {xor:.3f} mm³')
    return dict(volume=round(a.Volume, 2), xor_mm3=round(xor, 6))


def interface_negative():
    shape, _ = PH.build_shape(clearance=0.0)
    interface_identical(shape)


def measure_ring(shape, d, z):
    """Bore radius, throat half-widths, wrap and mouth measured on the plan section at height z."""
    polys = PH.section_polygons(shape, z)
    pts = np.vstack(polys)
    O = np.array([0.0, d['OY']])
    back = pts[(np.abs(pts[:, 0]) < 0.3) & (pts[:, 1] < d['OY']) & (pts[:, 1] > PH.PLATE_FRONT_Y + 1)]
    bore_r = float(d['OY'] - back[:, 1].max())
    front = pts[(pts[:, 1] > d['OY']) & (np.abs(pts[:, 0]) < d['item_diameter'] / 2 + 1)]
    w_r, w_l = front[front[:, 0] > 0, 0].min(), -front[front[:, 0] < 0, 0].max()
    k = front[:, 0] > 0
    pk = front[k][np.argmin(front[k, 0])]
    wrap = 2 * math.degrees(math.atan2(pk[0], d['OY'] - pk[1]))
    tip_y = pts[pts[:, 0] > 0, 1].max()
    lip = pts[pts[:, 1] > tip_y - 0.3]                     # the lip-end rounds, at their front
    mouth = float(lip[lip[:, 0] > 0, 0].min() - lip[lip[:, 0] < 0, 0].max())
    return dict(bore_r=bore_r, w_r=float(w_r), w_l=float(w_l), wrap=wrap, mouth=mouth)


def ring_spec(shape=None, d=None):
    shape, d = (shape, d) if shape is not None else (SHAPE, D)
    head = shape.common(Part.makeBox(200, 200, 100, V(-100, PH.PLATE_FRONT_Y + .01, -50)))
    bb = head.BoundBox
    require(abs(bb.ZMin - PH.Z0) < 1e-6 and abs(bb.ZMax - PH.Z0 - d['height']) < 1e-6, f'ring height {bb.ZMin:.2f}..{bb.ZMax:.2f}')
    r = measure_ring(shape, d, PH.Z0 + d['height'] / 2)
    # The fit specs a side, relative to the rule's preload / opening for this item (ring_holder.ring_design): the
    # printer's fit has one meaning at every diameter. 0 from Ø35 up (today's specs exactly).
    rule = PH.ring_design(d['item_diameter'])
    sp, sd = rule['preload'] - PH.DESIGN['preload'], rule['delta'] - PH.DESIGN['delta']
    pspec, dspec = (PRELOAD_SPEC[0] + sp, PRELOAD_SPEC[1] + sp), (DELTA_SPEC[0] + sd, DELTA_SPEC[1] + sd)
    preload = d['item_diameter'] / 2 - r['bore_r']
    require(preload > 0, f'bore Ø{2 * r["bore_r"]:.2f} is not smaller than the Ø{d["item_diameter"]} item: '
                         f'{-preload:.2f} play a side, it wobbles')
    require(preload >= pspec[0], f'preload {preload:.2f} a side < {pspec[0]:.2f}: too loose per Andrey\'s '
                                 f'coupon test (RING_FIT {TESTED_TOO_LOOSE:+.2f} was still too loose)')
    require(preload <= pspec[1], f'preload {preload:.2f} a side > {pspec[1]:.2f}')
    require(abs(r['w_r'] - r['w_l']) < 0.01, f"throat not symmetric: {r['w_r']:.3f} / {r['w_l']:.3f}")
    delta = d['item_diameter'] / 2 - min(r['w_r'], r['w_l'])
    require(delta >= dspec[0], f'opening {delta:.2f} a side < {dspec[0]:.2f}: too loose per Andrey\'s coupon test')
    require(delta <= dspec[1], f'opening {delta:.2f} a side > {dspec[1]:.2f}')
    require(r['wrap'] >= WRAP_MIN, f"wrap {r['wrap']:.0f} deg")
    require(r['mouth'] >= MOUTH_MIN + d['item_diameter'] - 35.1, f"mouth {r['mouth']:.1f} between the lip ends")
    bearing = shape.common(Part.makeBox(200, 200, 100, V(-100, PH.PLATE_FRONT_Y + d['extension'], -50)))
    top = [f for f in bearing.Faces if abs(f.BoundBox.ZMin - (PH.Z0 + d['height'])) < 1e-6 and f.BoundBox.ZLength < 1e-6]
    top_area = sum(f.Area for f in top)
    require(top_area > 120, f'head bearing face only {top_area:.0f} mm²')
    return dict(bore_d=round(2 * r['bore_r'], 3), preload_per_side=round(preload, 3), throat=round(2 * min(r['w_r'], r['w_l']), 3),
                opening_per_side=round(delta, 3), wrap_deg=round(r['wrap'], 1), mouth=round(r['mouth'], 1),
                top_face_mm2=round(top_area), barrel_axis_y=d['OY'], barrel_axis_from_wall=d['OY'] + 21,
                front_from_wall=round(bb.YMax + 21, 1), width=round(bb.XLength, 1))


def ring_spec_negative():
    ring_spec(*variant(fit=TESTED_TOO_LOOSE))                # the coupon's 3-notch fit: too loose per Andrey's test


def reach_and_ring(shape=None, d=None):
    """Pin the ring to the saved 5b5641e geometry, not another build of the current script."""
    shape, d = (SHAPE, D) if shape is None else (shape, d)
    assert d is not None, 'a supplied shape needs its ring layout'
    ref = FROZEN_RING
    require(abs(d['OY'] - ref['axis_y']) < 1e-6, 'barrel axis must stay at y=80.5 (the requested 30 mm move)')
    require(abs(d['OY'] + PH.AXIS_Y - ref['axis_from_wall']) < 1e-6, 'barrel axis must be 101.5 mm from wall')
    ring = shape.common(Part.makeBox(200, 200, 100, V(-100, ref['cut_y'], -50)))
    require(abs(ring.Volume - ref['volume_mm3']) < EPS, f"ring volume drift from {ref['commit']}: {ring.Volume:.6f}")
    require(abs(ring.Area - ref['area_mm2']) < EPS, f"ring surface drift from {ref['commit']}: {ring.Area:.6f}")
    bb = ring.BoundBox
    bounds = (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)
    require(all(abs(a - b) < 1e-5 for a, b in zip(bounds, ref['bbox'])), 'ring bounds drift from frozen STEP')
    measured = measure_ring(shape, d, 4.5)
    require(abs(2 * measured['bore_r'] - ref['bore_d']) < .01, 'bore drift from frozen 33.4 mm')
    require(abs(2 * measured['w_r'] - ref['throat']) < .01 and
            abs(2 * measured['w_l'] - ref['throat']) < .01, 'throat drift from frozen 27.1 mm')
    return dict(reference=ref, measured_volume_mm3=ring.Volume, measured_area_mm2=ring.Area,
                measured_bbox=bounds, measured_bore_d=2 * measured['bore_r'])


def preview_record(entry=None):
    draw = ROOT / 'drawings/accessories'
    data = json.loads((draw / 'renders.json').read_text())
    rows = [row for row in data['renders'] if row['file'] == 'hero-ring-holder.png']
    require(len(rows) == 1, 'hero render must have exactly one record')
    row = rows[0] if entry is None else entry
    image = draw / 'hero-ring-holder.png'
    require(row['bytes'] == image.stat().st_size, 'stale hero render byte count')
    # The shared renderer's original format records bytes only. Verify richer per-holder
    # provenance when present, without breaking its next full regeneration of the record.
    if 'sha256' in row:
        require(row['sha256'] == hashlib.sha256(image.read_bytes()).hexdigest(), 'stale hero render digest')
    if 'ring_holder_step_sha256' in row:
        require(row['ring_holder_step_sha256'] == hashlib.sha256((CAD / 'ring-holder.step').read_bytes()).hexdigest(),
                'hero render records a different holder STEP')
    from PIL import Image
    with Image.open(image) as png:
        if 'dimensions' in row:
            require(list(png.size) == row['dimensions'], 'stale hero dimensions')
        png.verify()
    require(all(v['target_pass'] and v['sample_count'] >= 20
                for v in data['brightness']['measurements']['hero-ring-holder'].values()), 'hero lighting failed')
    require(not (draw / 'detail-ring-holder.png').exists(), 'orphan detail render has no generator')
    require(not any(row['file'] == 'detail-ring-holder.png' for row in data['renders']), 'orphan detail render entry')
    return row


def preview_record_negative():
    rows = json.loads((ROOT / 'drawings/accessories/renders.json').read_text())['renders']
    entry = next(row for row in rows if row['file'] == 'hero-ring-holder.png')
    preview_record(dict(entry, sha256='0' * 64))


def coupon_slices(coupon=None, fits=None):
    """Each slice: one solid, the notch count of its fit, and its bore / throat measured as COUPON_FITS says."""
    coupon = coupon or COUPON
    fits = fits or PH.COUPON_FITS
    ev = {}
    solids = sorted(coupon.Solids, key=lambda s: s.BoundBox.Center.x)
    require(len(solids) == len(fits), f'{len(solids)} slices, not {len(fits)}')
    for s, (n, fit) in zip(solids, sorted(PH.COUPON_FITS.items())):
        cx = s.BoundBox.Center.x
        s = s.copy(); s.translate(V(-cx, 0, 0))
        d = PH.derive(PH.COUPON_DESIGN, fit)
        r = measure_ring(s, d, PH.COUPON_H / 2)
        bore_ok = abs(r['bore_r'] - (PH.RB - PH.DESIGN['preload'] + fits[n])) < 0.01
        throat_ok = abs(min(r['w_r'], r['w_l']) - (PH.RB - PH.DESIGN['delta'] + fits[n])) < 0.01
        require(bore_ok and throat_ok, f'slice {n}: bore Ø{2 * r["bore_r"]:.2f}, throat {2 * min(r["w_r"], r["w_l"]):.2f} '
                                       f'is not fit {fits[n]:+.2f}')
        cuts = [f for f in s.Faces if f.Surface.TypeId == 'Part::GeomPlane' and abs(f.normalAt(0, 0).y + 1) < 1e-6
                and abs(f.BoundBox.YMin - (PH.COUPON_BLOCK_Y[0] + 0.99)) < 1e-3]
        require(len(cuts) == n, f'slice with fit {fits[n]:+.2f} has {len(cuts)} notches, not {n}')
        require(abs(s.BoundBox.ZLength - PH.COUPON_H) < 1e-6, 'slice height')
        ev[n] = dict(fit=fits[n], bore_d=round(2 * r['bore_r'], 3), throat=round(2 * min(r['w_r'], r['w_l']), 3),
                     preload_per_side=round(PH.RB - r['bore_r'], 3), opening_per_side=round(PH.RB - min(r['w_r'], r['w_l']), 3))
    return ev


def coupon_negative():
    coupon_slices(fits={1: -0.20, 2: 0.0, 3: +0.20})          # the notch marks swapped


CHILD = '''import pickle, sys
sys.path.insert(0, sys.argv[3])
import check_runtime
import ring_holder as PH
name, model, args, kw = pickle.loads(open(sys.argv[1], 'rb').read())
open(sys.argv[2], 'wb').write(pickle.dumps(getattr(PH, name)(model, *args, **kw)))
'''


def in_parallel(name, run, dummy):
    """run() with every PH.<name>(model, ...) call it makes computed in its own process, at once: the source function
    itself (ring_holder imported there, the arguments pickled: numpy arrays exactly), so the results are the
    sequential ones. A first pass with `dummy` results collects the calls; the second is answered from the processes
    (a call the first pass did not make runs here)."""
    real, calls = getattr(PH, name), []
    key = lambda args, kw: pickle.dumps((args, sorted(kw.items())))  # noqa: E731  (the model is rebuilt alike)
    setattr(PH, name, lambda model, *args, **kw: calls.append((model, args, kw)) or dummy())
    try:
        run()
    finally:
        setattr(PH, name, real)
    with tempfile.TemporaryDirectory() as tmp:
        procs = []
        for i, (model, args, kw) in enumerate(calls):
            src, dst = Path(tmp) / f'{i}.in', Path(tmp) / f'{i}.out'
            src.write_bytes(pickle.dumps((name, model, args, kw)))
            procs.append((subprocess.Popen([sys.executable, '-B', '-c', CHILD, str(src), str(dst), str(ROOT / 'scripts')],
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), dst))
        results = {}
        for (model, args, kw), (proc, dst) in zip(calls, procs):
            log, _ = proc.communicate()
            if proc.returncode:
                raise RuntimeError(f'{name} worker exit {proc.returncode}: {log[-800:]}')
            results[key(args, kw)] = pickle.loads(dst.read_bytes())
    setattr(PH, name, lambda model, *args, **kw: results[key(args, kw)] if key(args, kw) in results else real(model, *args, **kw))
    try:
        return run()
    finally:
        setattr(PH, name, real)


_SNAP = {}


def snap_results(shape=None, d=None):
    """PH.snap_report's seven cases, each snap_summary in its own process (in_parallel)."""
    key = id(shape)
    if key not in _SNAP:
        _SNAP[key] = in_parallel('snap_summary', lambda: PH.snap_report(*((shape, d) if shape is not None else (SHAPE, D))),
                                 dict)[1]
    return _SNAP[key]


def strain_limits(rep):
    """The same momentary and sustained strain limits for the real part and each counterexample."""
    worst = max(rep, key=lambda k: rep[k]['eps_max'])
    require(rep[worst]['eps_max'] <= PH.STRAIN_SNAP_MAX,
            f"snap strain {100 * rep[worst]['eps_max']:.2f} % > {100 * PH.STRAIN_SNAP_MAX:.1f} % screening limit ({worst})")
    hold = max(rep, key=lambda k: rep[k]['seat_eps'])
    require(rep[hold]['seat_eps'] <= PH.STRAIN_HOLD_MAX,
            f"seated strain {100 * rep[hold]['seat_eps']:.2f} % > {100 * PH.STRAIN_HOLD_MAX:.1f} % screening limit ({hold})")
    return dict(worst_snap=worst, snap_pct=round(100 * rep[worst]['eps_max'], 3), at_deg=round(rep[worst]['peak_theta_deg'], 1),
                worst_hold=hold, hold_pct=round(100 * rep[hold]['seat_eps'], 3),
                limits_pct=[100 * PH.STRAIN_SNAP_MAX, 100 * PH.STRAIN_HOLD_MAX], limit_status=PH.LIMIT_STATUS)


def snap_strain(shape=None, d=None):
    """The real part and the next-fit regression still run every snap/hold case."""
    return strain_limits(snap_results(shape, d))


def snap_strain_negative():
    # A single violating case is enough to reject this deliberately 5 mm narrower throat.
    # Running the other six load cases cannot change that rejection and made this gate slow.
    shape, d = variant(delta=PH.DESIGN['delta'] + 2.5)
    model = PH.snap_model(shape, d)
    case = PH.snap_summary(model, mu=0.5, e=PH.OFFSET, **PH.CASES['tight'])
    strain_limits({'tight_mu0.5_e0.5': case})


def snap_entry_range(offsets=None, k_hand=PH.K_HAND, shape=None, d=None, model=None):
    """Hand-held entry across EVERY offset the lips catch (the measured mouth), barrel free to move sideways against
    the hand's lateral stiffness: the snap strain stays under the screening limit in the nominal and tight cases.
    The part (default: the Ring holder, its simulations each in its own process) or another (shape, d): here."""
    own = shape is None
    shape, d = (SHAPE, D) if own else (shape, d)
    model = model or PH.snap_model(shape, d)
    mouth = measure_ring(shape, d, PH.Z0 + d['height'] / 2 if not own else (PH.Z0 + PH.Z1) / 2)['mouth']
    catch = mouth / 2 - d['item_diameter'] / 2
    table = PH.cases_for(d['item_diameter'])
    # every (case, offset) entry simulation in its own process (in_parallel): PH.entry_sweep's rows unchanged
    sweep = in_parallel('simulate_entry', lambda: PH.entry_sweep(model, d, k_hand, offsets),
                        lambda: dict(eps=0.0, push=0.0, pull=0.0, x_max=0.0, peak_station=0)) if own else \
        PH.entry_sweep(model, d, k_hand, offsets, table=table)
    covered = max(sweep['offsets'])
    require(covered >= catch - 0.05, f'the entry check covers +-{covered:.2f} mm of the +-{catch:.2f} mm the lips catch')
    w = sweep['worst']
    require(w['eps'] <= PH.STRAIN_SNAP_MAX, f"entry {w['offset']:.2f} mm off-centre ({w['case']}, hand {k_hand:g} N/mm): "
                                            f"strain {100 * w['eps']:.2f} % > {100 * PH.STRAIN_SNAP_MAX:.1f} % screening limit")
    return dict(mouth=round(mouth, 2), catch=round(catch, 2), k_hand=k_hand, limit_status=PH.LIMIT_STATUS,
                worst=dict(case=w['case'], offset=round(w['offset'], 2), eps_pct=round(100 * w['eps'], 3),
                           push=round(w['push'], 1), pull=round(w['pull'], 1)),
                rows=[dict(case=r['case'], offset=round(r['offset'], 2), eps_pct=round(100 * r['eps'], 3),
                           push=round(r['push'], 1), pull=round(r['pull'], 1), barrel_x_max=round(r['barrel_x_max'], 2))
                      for r in sweep['rows']])


def snap_entry_negative():
    snap_entry_range(offsets=[PH.OFFSET], k_hand=1e9)         # the old check: a rigid hold, 0.5 mm off-centre only


def snap_hold(shape=None, d=None, rep=None):
    """No wobble (seated hug), a hold that does not need friction, and push / pull forces (rep: a snap report)."""
    rep = snap_results(shape, d) if rep is None else rep
    lo, nom, tight = rep['loose_mu0.0_e0.0'], rep['nominal_mu0.3_e0.0'], rep['tight_mu0.5_e0.0']
    rigid = rep[f'tight_mu0.5_e{PH.OFFSET}']                  # held rigidly 0.5 mm off-centre
    require(lo['hug_per_arm'] >= HUG_MIN, f"seated hug {lo['hug_per_arm']:.1f} N a side < {HUG_MIN} N (loose): it wobbles")
    require(lo['pull_max'] >= RETAIN_MIN, f"frictionless pull-out {lo['pull_max']:.1f} N < {RETAIN_MIN} N (loose)")
    require(nom['pull_max'] >= PULL_MIN, f"pull-out {nom['pull_max']:.1f} N < {PULL_MIN} N (nominal, mu 0.3)")
    require(nom['push_max'] <= PUSH_NOMINAL_MAX, f"push-in {nom['push_max']:.0f} N > {PUSH_NOMINAL_MAX} N (nominal)")
    worst = max(tight['push_max'], rigid['push_max'])
    require(worst <= PUSH_MAX, f"push-in {worst:.1f} N > {PUSH_MAX} N (tight, printed to CAD, mu 0.5, centred "
                               f"{tight['push_max']:.1f} / rigid {PH.OFFSET} mm off-centre {rigid['push_max']:.1f})")
    return {k: dict(push=round(v['push_max'], 1), pull=round(v['pull_max'], 1), eps_pct=round(100 * v['eps_max'], 3),
                    eps_comp_pct=round(100 * v['eps_comp_max'], 3), at_deg=round(v['peak_theta_deg'], 1),
                    opening=round(v['opening_max'], 2), hug_per_arm=round(v['hug_per_arm'], 1),
                    seat_eps_pct=round(100 * v['seat_eps'], 3), seat_y=round(v['seat_y'], 3))
            for k, v in rep.items()}


def snap_hold_negative():
    snap_hold(*variant(**OLD_RING))


def hanging(shape=None, d=None, limits=None):
    """2.5 kg hanging on ONE lip end (sustained limit) and set down on ONE lip end (x 2, momentary limit)."""
    shape, d = (shape, d) if shape is not None else (SHAPE, D)
    h = PH.hanging_report(shape, d)
    L = limits or PH.LOAD_LIMITS
    require(h['neck_sigma'] <= L['sigma'] and h['neck_tau'] <= L['tau'], f"neck {h['neck_sigma']:.1f} / {h['neck_tau']:.1f} MPa")
    require(h['arm_sigma'] <= L['sigma'], f"arm bending {h['arm_sigma']:.1f} MPa")
    require(h['arm_tau_sustained'] <= L['tau'], f"hanging, all on one lip: arm torsion {h['arm_tau_sustained']:.1f} MPa "
                                                f"> {L['tau']} MPa sustained screening limit")
    require(h['arm_tau'] <= L['tau_momentary'], f"set-down, all on one lip: arm torsion {h['arm_tau']:.1f} MPa "
                                                f"> {L['tau_momentary']} MPa momentary screening limit")
    require(h['bearing_MPa'] <= L['bearing'], f"head bearing {h['bearing_MPa']:.1f} MPa")
    return dict(limits=L, limit_status=PH.LIMIT_STATUS, **{k: round(v, 3) for k, v in h.items()})


def hanging_negative():
    hanging(limits=dict(PH.LOAD_LIMITS, tau_momentary=PH.LOAD_LIMITS['tau']))   # set-down judged by the sustained limit


def support_strength(shape=None, d=None):
    shape, d = (SHAPE, D) if shape is None else (shape, d)
    r = PH.support_report(shape, d)
    for name, case in r['cases'].items():
        dynamic = name.startswith('set_down')
        tau = PH.LOAD_LIMITS['tau_momentary' if dynamic else 'tau']
        z_limit = PH.Z_LIMITS['momentary' if dynamic else 'sustained']
        for key in ('web_bending', 'ring_bending', 'lock_shank_tension'):
            require(case[key] <= PH.LOAD_LIMITS['sigma'], f'{name} {key}: {case[key]:.3f} > {PH.LOAD_LIMITS["sigma"]} MPa')
        for key in ('web_interlayer_shear', 'ring_interlayer_shear', 'lock_nut_roof_shear'):
            require(case[key] <= tau, f'{name} {key}: {case[key]:.3f} > {tau} MPa')
        for key in ('plate_tongue_z_tension', 'plate_tongue_z_compression', 'lock_nut_roof_bearing'):
            require(case[key] <= z_limit, f'{name} {key}: {case[key]:.3f} > {z_limit:.3f} MPa')
    return r


def thin_web_negative():
    # Leave the interface and the ring untouched; shave 2 mm off each side of the connecting web.
    shape = SHAPE
    for x in (-4, 1):
        shape = shape.cut(Part.makeBox(3, 20, 50, V(x, PH.PLATE_FRONT_Y + .5, -20)))
    support_strength(shape, D)


def thin_tongue_negative():
    # Remove 1.5 mm from the rear tongue at the nut-slot level. The web and ring stay intact;
    # this must fail the plate/tongue Z-stress screen, rather than an unrelated strength screen.
    shape = SHAPE.cut(Part.makeBox(40, 1.5, 2.82, V(-20, 16.3, -11.01)))
    try:
        support_strength(shape, D)
    except AssertionError as exc:
        if 'plate_tongue_z_' not in str(exc):
            raise RuntimeError(f'wrong screen rejected tongue negative: {exc}') from exc
        raise


def clamp_load(shape=None, d=None):
    shape, d = (SHAPE, D) if shape is None else (shape, d)
    r = PH.support_report(shape, d)
    require(abs(r['cases']['hang_2_5kg']['W'] - 2.5 * PH.G) < 1e-6, 'clamp budget requires 2.5 kg hanging')
    require(abs(r['cases']['set_down_2_5kg_x2']['W'] - 5 * PH.G) < 1e-6, 'clamp budget requires x2 set-down')
    hanging = r['clamp_moments']['hang_2_5kg']
    set_down = r['clamp_moments']['set_down_2_5kg_x2']
    for name, value, limit in (
        ('2.5 kg hanging at lock line', hanging['lock_line_versus_j_5kg'], CLAMP_LIMITS['hang_lock']),
        ('2.5 kg hanging about rod', hanging['rod_axis_versus_j_5kg'], CLAMP_LIMITS['hang_rod']),
        ('set-down at lock line', set_down['lock_line_versus_j_5kg'], CLAMP_LIMITS['set_down']),
        ('set-down about rod', set_down['rod_axis_versus_j_5kg'], CLAMP_LIMITS['set_down']),
    ):
        require(value <= limit, f'{name}: {value:.3f}x the 5 kg J hook exceeds the {limit:.1f}x budget')
    return dict(acceptance=CLAMP_ACCEPTANCE, limits=CLAMP_LIMITS, moments=r['clamp_moments'],
                hook_j_5kg_lock_line_Nm=r['hook_j_5kg_Nm'], hook_j_5kg_rod_axis_Nm=r['hook_j_5kg_rod_axis_Nm'])


def sag(shape=None, d=None, limit=PH.SAG_MAX):
    shape, d = (SHAPE, D) if shape is None else (shape, d)
    r = PH.support_report(shape, d)['sag_mm']
    require(r['two_lips_total'] <= limit, f"2 kg two-lip tip sag {r['two_lips_total']:.3f} > {limit:.3f} mm")
    require(r['one_lip_total'] <= ONE_LIP_SAG_MAX,
            f"2 kg one-lip tip sag {r['one_lip_total']:.3f} > {ONE_LIP_SAG_MAX:.3f} mm")
    return dict(r, one_lip_limit_mm=ONE_LIP_SAG_MAX, one_lip_limit_basis=ONE_LIP_SAG_BASIS)


def clearances(shape=None, d=None):
    """Clamp front, cover (and its 4 mm forward + 60 mm down removal), rod, barrel vs clamp, thin tube."""
    shape, d = (shape, d) if shape is not None else (SHAPE, D)
    assert d is not None, 'a supplied shape needs its ring layout'
    front, cover, ref = FRONT, COVER, REF
    fit = shape.common(front).Volume - ref.common(front).Volume
    require(abs(fit) < EPS, f'the holder meets the clamp front beyond the hook-j press fit ({fit:.3f} mm³)')
    require(shape.common(cover).Volume < EPS, 'the holder meets the cover')
    path = cover_path(shape, cover)
    gap = shape.distToShape(cover)[0]
    rod = Part.makeCylinder(PH.DOWEL_R, 300, V(0, 0, -150))
    require(shape.common(rod).Volume < EPS, 'the holder meets the rod')
    # The barrel overlaps the ring by design (preload); it must stay clear of the clamp.
    barrel = Part.makeCylinder(d['item_diameter'] / 2, 300, V(0, d['OY'], -150))
    for name, other in (('clamp front', front), ('cover', cover)):
        require(barrel.common(other).Volume < EPS, f'the seated barrel meets the {name}')
    tubes = 0
    for td, gp in ((16.0, 1.0), (12.0, 6.0)):
        for psi in (-30.0, 0.0, 30.0):
            dc = d['item_diameter'] / 2 + gp + td / 2
            for s in np.linspace(40, 0, 9):
                c = V(dc * math.sin(math.radians(psi)), d['OY'] + dc * math.cos(math.radians(psi)) + s, -150)
                tube = Part.makeCylinder(td / 2, 300, c)
                require(shape.common(tube).Volume < EPS, f'thin tube Ø{td} gap {gp} at {psi:+.0f} deg hits the holder {s:.0f} mm out')
                tubes += 1
    return dict(cover_gap=round(gap, 2), cover_path_steps=len(path), rod_gap=round(shape.distToShape(rod)[0], 2),
                barrel_to_plate=round(d['OY'] - d['item_diameter'] / 2 - PH.PLATE_FRONT_Y, 2), tube_positions=tubes)


def cover_path(shape, cover=None):
    """The cover comes 4 mm forward, then 60 mm down, past the holder: no overlap at any of its 21 positions."""
    cover = COVER if cover is None else cover
    path = [(0, s, 0) for s in np.linspace(0, COVER_TRAVEL, 9)] + [(0, COVER_TRAVEL, -dz) for dz in np.linspace(5, 60, 12)]
    for p in path:
        moved = cover.copy(); moved.translate(V(*p))
        hit = shape.common(moved).Volume
        require(hit < EPS, f'cover removal blocked at {p}: {hit:.2f} mm³')
    return path


def clearances_negative():
    clearances(*ring_moved(-5.0, extension=0.0))  # preserve the original cover-path negative exactly


# ---------------------------------------------------------------- the offered item diameters (the ring rule)
# Fresh parts at the lower limit, just above it, an interior size, Ø30 and Ø40 (the default: the gates above), each
# through every screen above at its own limit, with the item's tolerance cases (ring_holder.cases_for: item +-0.1,
# the print offsets, the wall error, the modulus range). The seven snap cases by mechanics_fast (the exact symmetry
# reduction of ring_holder.simulate, compared live with the source solver on one case per part).
sys.path.insert(0, str(ROOT / 'generator/src/families/accessories'))
from mechanics_fast import summary as fast_summary  # noqa: E402

LOWER, UPPER = PH.RING_ITEM_RANGE
SPECIMENS = [LOWER, round(LOWER + 0.1, 6), 25.0, 30.0, UPPER]
STL_SHA256 = '0529cff3e03b6ae3c604c3dedaa82d349538175118131e889db3f03562aa8ed4'   # print/accessories/ring-holder.stl
_PART = {}


def diameter_part(D, **override):
    """A fresh Ring holder for an item of diameter D (ring_holder.ring_design), its layout and snap model (cached)."""
    key = (D, tuple(sorted(override.items())))
    if key not in _PART:
        shape, d = PH.build_shape(PH.ring_design(D, **override))
        _PART[key] = (shape, d, PH.snap_model(shape, d))
    return _PART[key]


def fast_report(model, D, keys=None):
    """PH.snap_report's seven cases at item D (cases_for), by the exact symmetry reduction; keys: only these."""
    table, rep = PH.cases_for(D), {}
    for name, mus in (('nominal', (0.0, 0.3, 0.5)), ('loose', (0.0, 0.3)), ('tight', (0.5,))):
        for mu in mus:
            for e in ((0.0, PH.OFFSET) if name == 'tight' else (0.0,)):
                key = f'{name}_mu{mu}_e{e}'
                if keys is None or key in keys:
                    rep[key] = fast_summary(model, mu=mu, e=e, **table[name])
    return rep


def section_follows_rule(shape, d):
    """The built ring's section is the rule's for its item (ring_holder.ring_section), on its analytic cylinders: the
    bore, the arm's thin wall (bore + tip wall) and root wall (bore + root wall), the throat round and the root fillets
    (at x +-(neck half-width + fillet radius)). A part of another section (the default's on a smaller ring) fails."""
    rule = PH.ring_section(d['item_diameter'])
    cyl = [(f.Surface.Radius, f.Surface.Center.x, f.Surface.Center.y) for f in shape.Faces
           if isinstance(f.Surface, Part.Cylinder) and abs(abs(f.Surface.Axis.z) - 1) < 1e-6]
    about = [r for r, x, y in cyl if abs(x) < 1e-6 and abs(y - d['OY']) < 1e-6]
    require(about and abs(min(about) - d['bore_r']) < 1e-5, f'section: no bore of radius {d["bore_r"]:.4f} on the item axis')
    ri, got = min(about), {}
    for name, radius, pool in (('thin wall', ri + rule['t_tip'], about), ('root wall', ri + rule['t_root'], about),
                               ('throat round', rule['throat_r'], [r for r, x, y in cyl if y > d['OY'] + 1e-3]),
                               ('root fillet', rule['root_round'],
                                [r for r, x, y in cyl if abs(abs(x) - rule['neck_half'] - rule['root_round']) < 1e-5])):
        near = min(pool, key=lambda r: abs(r - radius), default=float('nan'))
        require(abs(near - radius) < 1e-5, f'section: {name} radius {near:.4f}, the rule wants {radius:.4f} for '
                                          f'Ø{d["item_diameter"]:g} (ring_holder.ring_section)')
        got[name] = round(near, 5)
    return dict(item_diameter=d['item_diameter'], rule={k: round(v, 5) for k, v in rule.items()}, measured_radii=got)


def default_stl_bytes(shape=None):
    """print/accessories/ring-holder.stl is today's part byte for byte: its pinned digest, and a fresh mesh of the
    fresh build (ring_holder.export's pose and tolerances) gives the same bytes."""
    data = (PRINT / 'ring-holder.stl').read_bytes()
    require(hashlib.sha256(data).hexdigest() == STL_SHA256, 'print/accessories/ring-holder.stl drifted from its pinned bytes')
    pose = (shape or SHAPE).copy(); bb = pose.BoundBox
    pose.translate(V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'fresh.stl'
        MeshPart.meshFromShape(Shape=pose, LinearDeflection=.02, AngularDeflection=.1, Relative=False).write(str(out))
        fresh = out.read_bytes()
    require(fresh == data, f'a fresh build meshes to other bytes ({hashlib.sha256(fresh).hexdigest()[:12]}) than the saved STL')
    return dict(sha256=STL_SHA256, bytes=len(data))


def rule_record(rec=None):
    """ring-holder.json records the rule it was built with (ring_holder.RING_CLASSES and the section at the specimen
    diameters): it is the current rule, so no record of another rule passes for this one."""
    rec = report['ring_rule'] if rec is None else rec
    want = PH.rule_record()
    require(json.loads(json.dumps(rec)) == json.loads(json.dumps(want)), 'ring-holder.json records another ring rule: '
            'run scripts/ring_holder.py')
    return dict(classes=[c['name'] for c in want['classes']], range=want['range'])


def diameter_ring(D):
    """The ring at item D: its section, the bore / throat spec, the seven snap / hold cases and the no-wobble screens."""
    shape, d, model = diameter_part(D)
    section = section_follows_rule(shape, d)
    spec = ring_spec(shape, d)
    rep = fast_report(model, D)
    live = PH.snap_summary(model, mu=0.3, e=0.0, **PH.cases_for(D)['nominal'])
    diff = max(abs(v - rep['nominal_mu0.3_e0.0'][k]) for k, v in live.items())
    require(diff < 1e-9, f'the symmetry reduction differs from the source solver by {diff}')
    return dict(design={k: (list(v) if isinstance(v, tuple) else v) for k, v in PH.ring_design(D).items()},
                section=section, spec=spec, strain=strain_limits(rep), hold=snap_hold(rep=rep), live_difference=diff,
                cover_root=cover_guard(d))


def diameter_entry(D):
    shape, d, model = diameter_part(D)
    return snap_entry_range(shape=shape, d=d, model=model)


_SUPPORT = {}


def diameter_loads(D):
    """The hanging, web / plate / tongue / lock, sag and clamp screens, clearances, interface and print pose at item D."""
    shape, d, model = diameter_part(D)
    real_h, real_s = PH.hanging_report, PH.support_report
    if D not in _SUPPORT:
        _SUPPORT[D] = real_s(shape, d, model)
    PH.hanging_report = lambda sh, dd, m=None, lip_share=1.0: real_h(sh, dd, model, lip_share)
    PH.support_report = lambda sh, dd, m=None: _SUPPORT[D]
    try:
        ev = dict(hanging=hanging(shape, d), support=support_strength(shape, d)['cases']['hang_2_5kg'], sag=sag(shape, d),
                  clamp=clamp_load(shape, d)['moments'], clearances=clearances(shape, d), interface=interface_identical(shape))
    finally:
        PH.hanging_report, PH.support_report = real_h, real_s
    pose = shape.copy(); bb = pose.BoundBox
    pose.translate(V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin))
    mesh = MeshPart.meshFromShape(Shape=pose, LinearDeflection=.02, AngularDeflection=.1, Relative=False)
    require(mesh.isSolid() and abs(mesh.Volume - shape.Volume) < .01 * shape.Volume, 'mesh not a closed solid of the part')
    require(mesh.BoundBox.XLength < BED_X and mesh.BoundBox.YLength < BED_Y and mesh.BoundBox.ZLength < BED_Z, 'bed size')
    ev['print'] = print_pose([(f'ring-holder Ø{D:g}', mesh, shape)])
    ev['mass_g'] = round(shape.Volume * PH.PETG_BASIC['density'] * 1e-3, 1)
    return ev


# Negatives of the diameter rule, each its own check (the ring rule): every one must fail the screen named.
# The screens' edge below the limit is noisy (the contact model: +-0.1 N of retention): they still hold at Ø22.8 to
# 22.9 and fail first at Ø22.75 (7.99 N); the negative is the first size below them that every build rejects (7.85 N).
BELOW = round(LOWER - 0.5, 6)


def neg_retention(D, **override):
    """The loose case's frictionless pull-out alone (ring_holder_check snap_hold's RETAIN_MIN screen)."""
    _, _, model = diameter_part(D, **override)
    lo = fast_report(model, D, ('loose_mu0.0_e0.0',))['loose_mu0.0_e0.0']
    require(lo['pull_max'] >= RETAIN_MIN, f"frictionless pull-out {lo['pull_max']:.2f} N < {RETAIN_MIN} N (loose)")
    return lo['pull_max']


def neg_grip(D, **override):
    """The loose case's frictionless pull-out and seated grip (RETAIN_MIN, HUG_MIN), each with its own message."""
    _, _, model = diameter_part(D, **override)
    lo = fast_report(model, D, ('loose_mu0.0_e0.0',))['loose_mu0.0_e0.0']
    require(lo['pull_max'] >= RETAIN_MIN, f"frictionless pull-out {lo['pull_max']:.2f} N < {RETAIN_MIN} N (loose)")
    require(lo['hug_per_arm'] >= HUG_MIN, f"seated hug {lo['hug_per_arm']:.2f} N a side < {HUG_MIN} N (loose)")
    return lo


def neg_strain(D, **override):
    """The snap strain over the seven cases (STRAIN_SNAP_MAX)."""
    _, _, model = diameter_part(D, **override)
    rep = fast_report(model, D)
    worst = max(rep, key=lambda k: rep[k]['eps_max'])
    require(rep[worst]['eps_max'] <= PH.STRAIN_SNAP_MAX, f"snap strain {100 * rep[worst]['eps_max']:.3f} % > "
                                                       f"{100 * PH.STRAIN_SNAP_MAX:.1f} % ({worst})")
    return rep[worst]['eps_max']


def neg_held(D, **override):
    """The seated (held) strain over the seven cases (STRAIN_HOLD_MAX)."""
    _, _, model = diameter_part(D, **override)
    rep = fast_report(model, D)
    worst = max(rep, key=lambda k: rep[k]['seat_eps'])
    require(rep[worst]['seat_eps'] <= PH.STRAIN_HOLD_MAX, f"seated strain {100 * rep[worst]['seat_eps']:.3f} % > "
                                                        f"{100 * PH.STRAIN_HOLD_MAX:.1f} % ({worst})")
    return rep[worst]['seat_eps']


def neg_loads(D, which, **override):
    shape, d, model = diameter_part(D, **override)
    real_h, real_s = PH.hanging_report, PH.support_report
    sup = real_s(shape, d, model)
    PH.hanging_report = lambda sh, dd, m=None, lip_share=1.0: real_h(sh, dd, model, lip_share)
    PH.support_report = lambda sh, dd, m=None: sup
    try:
        return [fn(shape, d) for fn in which]
    finally:
        PH.hanging_report, PH.support_report = real_h, real_s


def moved_into_cover(D, into):
    """The ring moved toward the plate (the plate unchanged) until its root-wall circle stands `into` mm in the cover's
    removal path (0: at it, the unbroken part's limit; the arm tapers, so its real outline stands in it less)."""
    d = PH.derive(PH.ring_design(D))
    dy = -(d['OY'] - d['oy_cover'] + into)
    ring = PH.ring_solid(d); ring.translate(V(0, dy, 0))
    return PH.hook_interface().fuse(ring).removeSplitter()


def section_of(D, default_section=False):
    """The section check on a Ø D ring: the rule's part, or the default's section with the rule's grip, height, reach."""
    if not default_section:
        shape, d, _ = diameter_part(D)
        return section_follows_rule(shape, d)
    rule = PH.ring_design(D)
    shape, d = PH.build_shape(dict(PH.DESIGN, item_diameter=D, preload=rule['preload'], delta=rule['delta'],
                                   height=rule['height'], reach=rule['reach']))
    return section_follows_rule(shape, d)


def cover_guard(d):
    """The cover's minimum axis (derive's oy_cover): with the ring's outer circle reaching the cover's open seam
    (|x| 11.3), the cover's travel plus where that circle meets the seam's edge; a ring wholly inside the seam leaves the
    cover's travel alone (the root guarded: no square root of a negative). Both are recomputed here from the geometry."""
    Ro = d['bore_r'] + d['t_root']
    travel = PH.COVER_FRONT_Y + d['cover_travel']
    want = travel + (math.sqrt(Ro**2 - PH.COVER_SEAM_HALF**2) if Ro > PH.COVER_SEAM_HALF else 0.0)
    require(abs(d['oy_cover'] - want) < 1e-9, f"cover root: oy_cover {d['oy_cover']:.4f} is not {want:.4f} for a ring of "
                                              f"radius {Ro:.2f} (the seam's half-width {PH.COVER_SEAM_HALF})")
    return dict(ring_radius=Ro, inside_seam=Ro <= PH.COVER_SEAM_HALF, oy_cover=d['oy_cover'])


def wrap_of(D):
    shape, d, _ = diameter_part(D)
    r = measure_ring(shape, d, PH.Z0 + d['height'] / 2)
    require(r['wrap'] >= WRAP_MIN, f"wrap {r['wrap']:.1f} deg < {WRAP_MIN} (Ø{D:g})")
    return r['wrap']


def bearing_of(D):
    shape, d, _ = diameter_part(D)
    bearing = shape.common(Part.makeBox(200, 200, 100, V(-100, PH.PLATE_FRONT_Y + d['extension'], -50)))
    top = sum(f.Area for f in bearing.Faces if abs(f.BoundBox.ZMin - (PH.Z0 + d['height'])) < 1e-6 and f.BoundBox.ZLength < 1e-6)
    require(top > 120, f"head bearing face {top:.1f} mm² <= 120 (Ø{D:g})")
    return top


def diameter_negatives(negatives):
    """Each negative of the ring rule: its broken case must fail its check FOR THE REASON NAMED (the message matches), and
    the same check on its unbroken case must pass (so a negative that raises either way does not count)."""
    out = {}
    for label, broken, unbroken, reason in negatives:
        try:
            broken()
        except AssertionError as exc:
            msg = str(exc)
            require(re.search(reason, msg), f'negative [{label}] failed for another reason than /{reason}/: {msg[:200]}')
        else:
            raise AssertionError(f'negative [{label}] passed: the check cannot fail')
        try:
            ok = unbroken()
        except AssertionError as exc:
            raise AssertionError(f'negative [{label}]: its unbroken case fails the same check: {str(exc)[:200]}') from exc
        out[label] = dict(fails=msg[:300], reason=reason, unbroken_passes=str(ok)[:120])
    return out


S = PH.ring_section
_D23 = lambda: PH.derive(PH.ring_design(LOWER))   # noqa: E731
DIAMETER_NEGATIVES = [
    (f'Ø{BELOW:g}, the first size below the limit: retention', lambda: neg_retention(BELOW), lambda: neg_retention(LOWER),
     r'^frictionless pull-out [\d.]+ N < 8\.0 N \(loose\)$'),
    ("Ø20 (the study's rejected size): retention", lambda: neg_retention(20.0), lambda: neg_retention(LOWER),
     r'^frictionless pull-out [\d.]+ N < 8\.0 N'),
    ('Ø20: wrap', lambda: wrap_of(20.0), lambda: wrap_of(LOWER), r'^wrap [\d.]+ deg < 235\.0 \(Ø20\)$'),
    ('Ø20: head bearing face', lambda: bearing_of(20.0), lambda: bearing_of(LOWER), r'^head bearing face [\d.]+ mm² <= 120 \(Ø20\)$'),
    ("Ø15 (the study's rejected size): snap strain", lambda: neg_strain(15.0), lambda: neg_strain(LOWER), r'^snap strain [\d.]+ % > 1\.5 %'),
    ('Ø15: held strain', lambda: neg_held(15.0), lambda: neg_held(LOWER), r'^seated strain [\d.]+ % > 0\.5 %'),
    ('Ø15: wrap', lambda: wrap_of(15.0), lambda: wrap_of(LOWER), r'^wrap [\d.]+ deg < 235\.0 \(Ø15\)$'),
    ('Ø15: head bearing face', lambda: bearing_of(15.0), lambda: bearing_of(LOWER), r'^head bearing face [\d.]+ mm² <= 120 \(Ø15\)$'),
    (f'Ø{LOWER:g} with 0.25 more preload a side: held strain', lambda: neg_held(
        LOWER, preload=PH.ring_design(LOWER)['preload'] + 0.25), lambda: neg_held(LOWER), r'^seated strain [\d.]+ % > 0\.5 %'),
    (f'Ø{LOWER:g} with 0.24 less opening a side: retention', lambda: neg_retention(
        LOWER, delta=PH.ring_design(LOWER)['delta'] - 0.24), lambda: neg_retention(LOWER), r'^frictionless pull-out [\d.]+ N < 8\.0 N'),
    ('Ø25 with arms 0.4 thinner: retention', lambda: neg_grip(
        25.0, t_root=S(25.0)['t_root'] - 0.4, t_tip=S(25.0)['t_tip'] - 0.4, throat_r=S(25.0)['throat_r']), lambda: neg_grip(25.0),
     r'^frictionless pull-out [\d.]+ N < 8\.0 N'),
    (f'Ø{LOWER:g} 12 mm shorter: hanging torsion', lambda: neg_loads(LOWER, [hanging], height=S(LOWER)['height'] - 12),
     lambda: neg_loads(LOWER, [hanging]), r'arm torsion [\d.]+ MPa > 6\.7 MPa sustained'),
    (f'Ø{LOWER:g} 40 mm farther out: clamp budget', lambda: neg_loads(LOWER, [clamp_load], reach=S(LOWER)['reach'] + 40),
     lambda: neg_loads(LOWER, [clamp_load]), r'^2\.5 kg hanging at lock line: [\d.]+x the 5 kg J hook exceeds the 1\.6x budget$'),
    ('Ø25 with throat radius under tip + 0.5', lambda: PH.derive(PH.ring_design(25.0, throat_r=S(25.0)['t_tip'] + 0.45)),
     lambda: PH.derive(PH.ring_design(25.0)), r'^throat_r must leave >= 0\.5 on the outer bend$'),
    (f'Ø{LOWER:g} moved 3 mm into the cover path: cover removal blocked', lambda: cover_path(moved_into_cover(LOWER, 3.0)),
     lambda: cover_path(diameter_part(LOWER)[0]), r'^cover removal blocked at \('),
    ('the default section on a Ø25 ring', lambda: section_of(25.0, True), lambda: section_of(25.0),
     r'^section: thin wall radius [\d.]+, the rule wants [\d.]+ for Ø25'),
    ('the cover root 1 mm off at Ø15 (a ring inside the seam)', lambda: cover_guard(dict(PH.derive(PH.ring_design(15.0)),
     oy_cover=PH.derive(PH.ring_design(15.0))['oy_cover'] + 1.0)), lambda: cover_guard(PH.derive(PH.ring_design(15.0))),
     r'^cover root: oy_cover [\d.]+ is not 31\.3000 for a ring of radius 8\.86'),
    (f'the cover root 1 mm off at Ø{LOWER:g} (a ring past the seam)', lambda: cover_guard(dict(_D23(), oy_cover=_D23()['oy_cover'] - 1.0)),
     lambda: cover_guard(_D23()), r'^cover root: oy_cover [\d.]+ is not [\d.]+ for a ring of radius 13\.'),
    ('a stale rule record (Ø24 anchor preload 0.47)', lambda: rule_record(dict(report['ring_rule'], classes=[
        dict(c, small=dict(c['small'], preload=0.47)) for c in report['ring_rule']['classes']])), lambda: rule_record(),
     r'^ring-holder\.json records another ring rule'),
]


GATES = []


def listed(name, *args, **kw):
    GATES.append((name, args, kw))


listed('files_current', files_current, files_negative, 'ring 1 mm closer than the saved part')
listed('ring_holder_preview_record', preview_record, preview_record_negative, 'stale hero image digest')
listed('print_pose_support_free', print_pose, print_pose_negative, 'ring starts 1.5 mm above the bed',
    more=[('44.5-degree underside (must be at least 45)', shallow_ramp_negative)])
listed('interface_identical_to_hook_j', interface_identical, interface_negative, 'flank clearance 0.00 instead of -0.05')
listed('ring_bore_throat_spec', ring_spec, ring_spec_negative, "3-notch fit -0.20: too loose per Andrey's test")
listed('ring_unchanged_30mm_translation', reach_and_ring,
    lambda: reach_and_ring(*variant(extension=29)), '29 mm extension instead of 30',
    more=[('ring tip wall 2.1 instead of frozen 2.0 mm', lambda: reach_and_ring(*variant(t_tip=2.1)))])
listed('coupon_slices', coupon_slices, coupon_negative, 'notch marks swapped')
listed('snap_strain', snap_strain, snap_strain_negative, 'throat 5 mm narrower than this part',
    more=[(f'RING_FIT {NEXT_STEP} printed to CAD', lambda: snap_strain(*fit_variant(NEXT_STEP)))])
listed('snap_entry_full_catch_range', snap_entry_range, snap_entry_negative, 'the old check: rigid hold, 0.5 mm only')
listed('snap_hold_no_wobble', snap_hold, snap_hold_negative, 'the first print: bore Ø35.5 / throat 32.9',
    more=[(f'RING_FIT {NEXT_STEP} printed to CAD', lambda: snap_hold(*fit_variant(NEXT_STEP)))])
listed('hanging_load', hanging, hanging_negative, 'one-lip set-down judged by the old (sustained) limit')
listed('clamp_load_budget', clamp_load, lambda: clamp_load(*variant(extension=40)), '40 mm extension exceeds the clamp-load budget')
listed('web_plate_tongue_lock_strength', support_strength, thin_web_negative, 'web narrowed from 6 to 2 mm',
    more=[('rear tongue thinned by 1.5 mm at nut slot', thin_tongue_negative)])
listed('elastic_tip_sag', sag, lambda: sag(*variant(extension=80)), '80 mm extension: excessive sag',
    more=[('40 mm extension; two-lip limit relaxed to isolate one-lip gate', lambda: sag(*variant(extension=40), limit=10))])
listed('clearance_clamp_cover_rod', clearances, clearances_negative, 'ring 5 mm inside the original cover clearance')
listed('default_stl_bytes', default_stl_bytes, more=[('a build 0.01 mm a side tighter meshes to other bytes',
    lambda: default_stl_bytes(fit_variant(PH.RING_FIT - 0.01)[0]), r'^a fresh build meshes to other bytes \(')])
listed('ring_rule_record', rule_record, more=[('a record offering 22 to 40 mm',
    lambda: rule_record(dict(report['ring_rule'], range=[22.0, 40.0])), r'^ring-holder\.json records another ring rule')])
for _D in SPECIMENS:
    listed(f'diameter_{_D:g}_ring', lambda D=_D: diameter_ring(D))
    listed(f'diameter_{_D:g}_entry', lambda D=_D: diameter_entry(D))
    listed(f'diameter_{_D:g}_loads', lambda D=_D: diameter_loads(D))
_N = len(DIAMETER_NEGATIVES)
for _i, _part in enumerate((DIAMETER_NEGATIVES[:6], DIAMETER_NEGATIVES[6:12], DIAMETER_NEGATIVES[12:])):
    listed(f'diameter_negatives_{_i + 1}', lambda part=_part: diameter_negatives(part))

assert [g[0] for g in GATES] == ORDER, f'ORDER is not the gate list: {[g[0] for g in GATES]}'
for name, args, kw in GATES:
    if ONLY is None or name in ONLY:
        if name == 'clamp_load_budget':
            print('NOTE: ' + CLAMP_ACCEPTANCE, flush=True)
        run(name, *args, **kw)

if '--results' in sys.argv:                     # a group of the parent: its records, the parent writes the file
    Path(sys.argv[sys.argv.index('--results') + 1]).write_text(json.dumps(dict(gates=results, extra=dict(
        limit_status=PH.LIMIT_STATUS)), default=str))
    sys.exit(1 if not results or any(v['status'] != 'PASS' for v in results.values()) else 0)
failed = [k for k, v in results.items() if v['status'] != 'PASS'] + ([] if results else ['no gate ran'])
if time.time() - T0 > 120:
    failed.append('script exceeded 120 s')
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(CAD / 'ring-holder-checks.json', records.write(CAD / 'ring-holder-checks.json', dict(
    seconds=round(time.time() - T0, 1), gates=results, failed=failed, limit_status=PH.LIMIT_STATUS), ok=not failed,
    commit=not SUBSET, why='a subset of the gates', default=str)))
print(f"{len(results) - len(failed)}/{len(results)} gates pass, total {time.time() - T0:.1f} s"
      + (f' (a subset: {len(results)} of the {len(ORDER)} gates, --gates {",".join(ONLY)})' if SUBSET else '')
      + (f'; FAILED: {failed}' if failed else ''))
sys.exit(1 if failed else 0)

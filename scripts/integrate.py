"""Place the accessories on the v3 frame and check the integrated wall. No GUI.

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/integrate.py [--full]

Reopens both reviewed models (cad/dowel-wall-storage.FCStd from build.py and
cad/accessories/accessories.FCStd from accessories.py), places the LAYOUT below
in the global frame, and writes cad/integration/: layout.json (placements,
derived mounting rules, combined BOM), accessories-layout.step (the placed
accessories in frame coordinates) and checks.json. Exits 1 if any check fails.

Checks: the shared constants have one source (scripts/params.py) and a change
there reaches both builders; zero interference between accessories and the
frame, the wall and each other; every service envelope of
every accessory (rear-saddle insertion path, lock tool, hook lift, front-half
approach, bolt drivers) is clear; same-height neighbours on
adjacent dowels; the end caps' axial service clearance; and the allowed
accessory heights and same-dowel spacing, found by bisection on the CAD.
The allowed heights are also found on the two wall-clamp frames (README
options B and C: the rods held by three band wall clamps each, from
cad/wall-clamp/, or by three rails, from cad/rail-clamp/), which gives the hook
room next to a wall clamp. 2026-10-29 (Andrey): the round wall clamp (then
option B), the M3 clamps and the rectangular accessories are dropped; the hooks sit on the
round M4 clamp. The deep J hooks and the new shapes (Horn,
Soft J: scripts/hook_shapes.py) are checked at every published limit, at the
one-rod spacings and with the L-key; for the new shapes only the pairs that
involve the new head are measured (audit(heads=...)), the rest being hook-j's.
Geometry only: unprinted, untested, no load rating.

Parallel: one pool in this process runs every job (a part of a check, e.g. one
base's bisection on one frame) in its own process of this script, at most
WORKER_SLOTS at a time; no job starts another. Each check queues its jobs as
soon as its inputs exist and is recorded when they are done; its printed time
is its own (its jobs' first start to last end, plus finishing it). OCCT runs on
one thread in each process, and the processes share the proofs they would
otherwise all repeat (SHARED_KINDS).

Each bisection step only needs a yes/no, so it runs audit(): the same exact
measurements as evaluate(), skipping only pairs that a bound proves clear (and
stopping at the first failure). The rear-saddle path tries offsets every 3 mm and
refines to 1 mm around the best and the clear range's ends. --full also runs the
complete evaluate() at every bisection step and the exhaustive 1 mm offset scan,
and fails the check if either ever disagrees (about 6 minutes). Wherever a bound
can stand in for a measurement (envelopes, saddle legs, cap paths), every clearance
that is measured is also checked against its bound.
"""
import ast
import hashlib
import itertools
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import Future
from pathlib import Path


def occt_threads(n):
    """OCCT runs every boolean on its default thread pool, one thread per CPU, in each process. Here the parallelism is
    the processes (the pool): 18 threads in each of them only add lock contention, as much system time again
    as the work. The pool's size is set by the first call of OSD_ThreadPool::DefaultPool(n) (public OCCT API), so this
    runs before FreeCAD is loaded. It changes no result (same worker output, byte for byte, with 1 thread or 18)."""
    import ctypes
    try:
        pool = ctypes.CDLL('/Applications/FreeCAD.app/Contents/Resources/lib/libTKernel.dylib')._ZN14OSD_ThreadPool11DefaultPoolEi
    except (OSError, AttributeError) as exc:
        print('note: OCCT thread pool left at its default:', exc, flush=True)
        return
    pool.restype, pool.argtypes = ctypes.c_void_p, [ctypes.c_int]
    pool(n)


occt_threads(1)
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import MeshPart  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402
import params as P  # noqa: E402
import stable_export as SE  # noqa: E402
from shapely.geometry import Point, box as box2d  # noqa: E402
from shapely.affinity import translate  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

T0 = time.time()
FULL = '--full' in sys.argv[1:]
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
OUT = ROOT / 'cad/integration'
FC_PY = '/Applications/FreeCAD.app/Contents/Resources/bin/python'
V = A.Vector
EPS = 1e-4            # mm^3: smaller overlaps are contact, not interference
DEFL = 0.01           # mm: tessellation chord for projected shadows (added back as a buffer)
SADDLE_CLEAR = 0.3    # mm: required clearance along the rear-saddle path (design value 0.5 at the wall)
PLACEMENT_TOL = 2.5   # mm: each accessory's height when placed by hand from a tape mark (design allowance)
HANDLE_CLEAR = 5.0    # mm: room around the turning Ø26 driver handle and fingers (design allowance)

# ------------------------------------------------------------------ the layout
# (name, dowel index 0..4 at x = 20..380, centre height z, base, head). Seen from
# the room, x runs right to left, so dowel 0 is the right-hand rod.
LAYOUT = [
    ('hook-d1-upper', 0, 1330.0, 'clamp', 'hook-j'),
    ('hook-d2-upper', 1, 1240.0, 'clamp', 'hook-j'),
    ('hook-d3-upper', 2, 1330.0, 'clamp', 'hook-j'),
    ('hook-d4-upper', 3, 1240.0, 'clamp', 'hook-j'),
    ('hook-d5-upper', 4, 1330.0, 'clamp', 'hook-j'),
    ('hook-d2-lower', 1, 600.0, 'clamp', 'hook-j'),
    ('hook-d4-lower', 3, 600.0, 'clamp', 'hook-j'),
]
# Check the integral hook around the middle fixing row on the M4 clamp with its cover.
OPTIONS_LAYOUT = [('options-d2', 1, 830.0, 'clamp'), ('options-d3', 2, 680.0, 'clamp'), ('options-d4', 3, 830.0, 'clamp')]
OPTION_BASES = ('clamp',)      # M4 round clamp only (no M3, no rectangular)


def head_for(base):
    return 'hook-j'
VARIANTS = ('spines',)          # the hidden-support frame (the rail variant was dropped)
BANDS = {k: tuple(v) for k, v in P.SUPPORT_BANDS.items()}   # support rows (params.py), README
results = {}


def record(fn):
    """A check's record: any exception (a failed requirement, a --full reference mismatch, a crash) fails it."""
    try:
        return dict(pass_=True, evidence=fn())
    except Exception as exc:  # noqa: BLE001
        return dict(pass_=False, error=str(exc), traceback=traceback.format_exc())


def check(name, fn):
    t = time.time()
    results[name] = record(fn)
    results[name]['seconds'] = round(time.time() - t, 1)
    if not FULL and results[name]['seconds'] > 30:
        results[name].update(pass_=False, error='check exceeded 30 s')
    print('PASS' if results[name]['pass_'] else 'FAIL', name, f"({results[name]['seconds']:.1f} s)",
          '' if results[name]['pass_'] else results[name]['error'][:600], flush=True)


def require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------ inputs, freshness
model = json.loads((ROOT / 'cad/model.json').read_text())
manifest = json.loads((ROOT / 'cad/accessories/manifest.json').read_text())
ATT = manifest['attachment']
SHARED_KEYS = dict(DOWEL_D='dowel_diameter', WALL_GAP='wall_gap', AXIS_Y='dowel_wall_axis', PITCH='pitch')


def current_parameters():
    """The parameter dict exactly as build.py records it in model.json."""
    raw = {k: getattr(P, k) for k in dir(P) if k.isupper() and isinstance(getattr(P, k), (int, float, tuple, dict))}
    return json.loads(json.dumps(raw, default=str))


stale = [k for k, v in current_parameters().items() if model['parameters'].get(k) != v]
require(not stale, f'Stale frame build (params.py changed: {stale[:8]}): run build.py first')
require(manifest['build_source_sha256'] == sha(SCRIPTS / 'accessories.py'), 'Stale accessories: run accessories.py first')
require(manifest['shared_constants'].get('params_sha256') == sha(SCRIPTS / 'params.py'),
        'Stale accessories: params.py changed, run accessories.py first')

frame_doc = A.openDocument(str(ROOT / 'cad/dowel-wall-storage.FCStd'))
frame_doc.recompute()
acc_doc = A.openDocument(str(ROOT / 'cad/accessories/accessories.FCStd'))
acc_doc.recompute()
ACC = {code: acc_doc.getObject(rec['object']).Shape for code, rec in manifest['parts'].items()}
ACC.update({code: acc_doc.getObject(rec['object']).Shape for code, rec in manifest['hardware'].items()})
RIBS = acc_doc.getObject(manifest['references']['ribs']).Shape
# The new J hooks (scripts/hook_shapes.py, checked by hook_shapes_check.py): hook-j's own tongue, plate and lock with
# another arm, as hook-j's code with the shape's name ('hook-horn-35'). Read from
# their STEP files when a process first needs one.
HOOK_SHAPES = json.loads((ROOT / 'cad/accessories/hook-shapes.json').read_text())
require(HOOK_SHAPES['source_sha256'] == sha(SCRIPTS / 'hook_shapes.py'), 'Stale hook shapes: run hook_shapes.py first')
require(HOOK_SHAPES['accessories_sha256'] == sha(SCRIPTS / 'accessories.py'),
        'Stale hook shapes: accessories.py changed, run hook_shapes.py')
NEW_SHAPES = [code[len('hook-'):] for code, rec in HOOK_SHAPES['parts'].items() if not rec['rect']]
NEW_HEADS = set(HOOK_SHAPES['parts'])


def new_head(shape, base):
    return f'hook-{shape}'


class _Parts(dict):
    def __missing__(self, code):
        if code not in NEW_HEADS:
            raise KeyError(code)
        self[code] = Part.read(str(ROOT / HOOK_SHAPES['parts'][code]['step'])).Solids[0]
        return self[code]


ACC = _Parts(ACC)

FRAME = {}           # variant -> {link name: (class, shape)}


def frame_class(name):
    for key, cls in (('_screw_', 'frame screw'), ('_plug_', 'plug'), ('_tape_', 'tape'),
                     ('_dowel_', 'dowel'), ('_cuff_', 'cuff'), ('_dot_', 'dot')):
        if key in name:
            return cls
    return 'spine'


for variant in VARIANTS:
    FRAME[variant] = {}
    for rec in model['assemblies'][variant]:
        s = frame_doc.getObject(rec['name']).Shape
        FRAME[variant][rec['name']] = (frame_class(rec['name']), s)
WALL = Part.makeBox(1600, 200, 2200, V(-600, -200, -300))     # plaster: everything at y < 0

# ------------------------------------------------------------------ exact reuse
# Every memoized value is a pure function of its key (part codes, placements, slab limits), so a hit returns
# exactly what recomputing would. Shadows are large, so only the most recent ones are kept.
_MEMO, _SHADOWS, SHADOW_KEEP = {}, {}, 4000
# The proofs every process would otherwise repeat (rods inside their cylinders, parts clear of a plain rod, certified
# rod discs), the exact part-against-obstacle overlaps and the parts' clamp-local shadows (WKB), all JSON values: the
# first process of this run to compute one writes it to the run's shared directory (made by the parent for this run,
# removed at its end), the others read it. Same keys, same models, same code, so the same values.
SHARED_KINDS = ('rods-in-cylinders', 'plain-rod', 'disc-certified', 'part', 'local-shadow')
SHARED_DIR = os.environ.get('INTEGRATE_SHARED_DIR') or (None if '--worker' in sys.argv
                                                         else tempfile.mkdtemp(prefix='dowel-integrate-'))


def memo(key, fn):
    if key not in _MEMO:
        path = None
        if SHARED_DIR and key[0] in SHARED_KINDS:
            path = Path(SHARED_DIR) / (hashlib.sha1(repr(key).encode()).hexdigest() + '.json')
        if path is not None and path.exists():
            _MEMO[key] = json.loads(path.read_text())
        else:
            _MEMO[key] = fn()
            if path is not None:                 # written whole, then renamed: a reader never sees half a file
                tmp = path.with_suffix(f'.{os.getpid()}.tmp')
                tmp.write_text(json.dumps(_MEMO[key]))
                os.replace(tmp, path)
    return _MEMO[key]


class Obstacle:
    """Something an accessory must clear: a frame part, the wall, or another accessory (its compound)."""

    def __init__(self, name, cls, key, shape=None, acc=None, disc=None):
        self.name, self.cls, self.key, self._shape, self.acc, self.disc = name, cls, key, shape, acc, disc
        self._bb = None if shape is None else shape.BoundBox

    @property
    def shape(self):
        return self._shape if self.acc is None else self.acc.compound

    @property
    def bb(self):
        """The box evaluate() and audit() filter on (for an accessory: the union of its parts' boxes)."""
        return self._bb if self.acc is None else self.acc.bbox

    def boxes(self):
        """Boxes that together contain the obstacle (an accessory: one per part, no solids needed)."""
        return [self._bb] if self.acc is None else [self.acc.part_bb(c) for c in self.acc.codes]


def frame_obstacles(variant):
    out = []
    for name, (cls, s) in FRAME[variant].items():
        disc = None
        if cls == 'dowel':      # a candidate only: shadow_bound() uses it once disc_certified() holds for this rod
            i = int(name.rsplit('_', 1)[1]) - 1
            disc = (P.DOWEL_X[i], P.AXIS_Y, P.DOWEL_R + DISC_TOL)
        out.append(Obstacle(name, cls, ('frame', variant, name), s, disc=disc))
    return out + [Obstacle('wall', 'wall', ('wall',), WALL)]


DISC_TOL = 1e-3       # mm: a certified rod lies inside its disc's cylinder grown by this; the bound uses the grown disc


def disc_certified(ob):
    """True if the obstacle lies wholly inside the infinite cylinder of its candidate disc (radius incl. DISC_TOL):
    nothing of it is left outside (no solid at all). Cached per obstacle."""
    def measure():
        x, y, r = ob.disc
        rest = ob.shape.cut(Part.makeCylinder(r, 1e5, V(x, y, -5e4)))
        return not rest.Solids and rest.Volume < 1e-12
    return ob.disc is not None and memo(('disc-certified', ob.key), measure)


FRAME_OBS = {variant: frame_obstacles(variant) for variant in VARIANTS}
FRAME_OBS_BY_NAME = {variant: {ob.name: ob for ob in obs} for variant, obs in FRAME_OBS.items()}

# ------------------------------------------------------------------ wall-clamp frames (README options B and C)
# The same five rods, held by three wall clamps each (scripts/wall_clamp.py) instead of the hidden supports: a plain
# rod (no holes), and at each manifest row the wall support, the slim front, its cover, the two M4 bolts and the wall
# screw; the cap on the top end. Option C (scripts/rail_clamp.py) is option B with the band supports of each row joined
# into rails: the rail pieces (read from their STEP files, clamp-local: rod 1 at x = 0) replace the supports, and the
# band fronts, covers, bolts, wall screws and top caps are C's. Only the hook windows are derived on these frames
# (hook_room_next_to_*); the layout and every other check use the spines frame.
WALL_MANIFEST = json.loads((ROOT / 'cad/wall-clamp/manifest.json').read_text())
require(WALL_MANIFEST['build_source_sha256'] == sha(SCRIPTS / 'wall_clamp.py'), 'Stale wall clamp: run wall_clamp.py first')
RAIL_MANIFEST = json.loads((ROOT / 'cad/rail-clamp/manifest.json').read_text())
require(RAIL_MANIFEST['build_source_sha256'] == sha(SCRIPTS / 'rail_clamp.py'), 'Stale rail clamp: run rail_clamp.py first')
RAIL_PIECES = [code for code, r in RAIL_MANIFEST['parts'].items() if 'spec' in r]      # the pieces of one row
WALL_FAMILIES = {'wall-band': 'band', 'wall-rail': 'rail'}     # the round wall clamp (B) was dropped 2026-10-29
WALL_PART, WALL_HW, RAIL_PART = {}, {}, {}


def wall_frames_needed():
    """The wall-clamp frames this process places hooks on: all three in the parent and in a new-lkey job; in a
    worker, the frame of a windows, deep-limits or new-limits job (its first item), else none."""
    if '--worker' not in sys.argv:
        return tuple(WALL_FAMILIES)
    k = sys.argv.index('--worker')
    if sys.argv[k + 1] == 'new-lkey':
        return tuple(WALL_FAMILIES)
    variant = json.loads(sys.argv[k + 2])[0] if sys.argv[k + 1] in ('windows', 'deep-limits', 'new-limits') else None
    return (variant,) if variant in WALL_FAMILIES else ()


WALL_NEEDED = wall_frames_needed()
if WALL_NEEDED:
    wall_doc = A.openDocument(str(ROOT / 'cad/wall-clamp/wall-clamp.FCStd'))     # the saved shapes; no recompute
    WALL_PART = {code: wall_doc.getObject(r['object']).Shape for code, r in WALL_MANIFEST['parts'].items()}
    WALL_HW = {code: wall_doc.getObject(r['object']).Shape for code, r in WALL_MANIFEST['hardware'].items()}
if 'wall-rail' in WALL_NEEDED:
    RAIL_PART = {code: Part.read(str(ROOT / RAIL_MANIFEST['parts'][code]['step'])) for code in RAIL_PIECES}
WALL_CLASS = dict(support='wall support', front='wall front', cover='wall cover', cap='wall cap')


def clamp_rows(variant):
    """{row: z} of a wall-clamp frame's clamp centres."""
    if WALL_FAMILIES[variant] == 'rail':
        return RAIL_MANIFEST['rows_z']
    return WALL_MANIFEST['families'][WALL_FAMILIES[variant]]['clamp_z']


def wall_frame(variant, family, shift=None):
    """{name: (class, shape)} of the five-rod wall on wall clamps or rails; shift {row: dz} moves a whole row
    (negative variants)."""
    rail = family == 'rail'
    f = WALL_MANIFEST['families']['band' if rail else family]
    rows = RAIL_MANIFEST['rows_z'] if rail else f['clamp_z']
    out = {}
    for row, z in rows.items():
        for code in (RAIL_PIECES if rail else ()):     # each rail piece holds its rods' band supports
            placed_ = RAIL_PART[code].copy()
            placed_.translate(V(P.DOWEL_X[0], P.AXIS_Y, z + (shift or {}).get(row, 0.0)))
            out[f'{variant}_{code}_{row}'] = ('wall support', placed_)
    for i, x in enumerate(P.DOWEL_X):
        out[f'{variant}_dowel_{i + 1}'] = ('dowel', Part.makeCylinder(P.DOWEL_R, P.ROD_NOMINAL, V(x, P.AXIS_Y, 0)))
        for row, z in rows.items():
            keys = (() if rail else ('support',)) + ('front', 'cover') + (('cap',) if row == 'top' else ())
            items = [(k, WALL_PART[f[k]]) for k in keys]
            items += [(k, WALL_HW[k]) for k in ('m4-bolt-0', 'm4-bolt-1', 'wall-screw')]
            for key, shape in items:
                placed_ = shape.copy()
                placed_.translate(V(x, P.AXIS_Y, z + (shift or {}).get(row, 0.0)))
                out[f'{variant}_{key}_{row}_{i + 1}'] = (WALL_CLASS.get(key, 'frame screw' if key == 'wall-screw'
                                                                         else 'clamp bolt'), placed_)
    return out


def add_frame(variant, parts):
    FRAME[variant] = parts
    FRAME_OBS[variant] = frame_obstacles(variant)
    FRAME_OBS_BY_NAME[variant] = {ob.name: ob for ob in FRAME_OBS[variant]}


for _variant in WALL_NEEDED:
    add_frame(_variant, wall_frame(_variant, WALL_FAMILIES[_variant]))


# ------------------------------------------------------------------ accessory sets
BASE_PARTS = {
    'clamp':['clamp-rear','clamp-front','cover','clamp-bolt-0','clamp-bolt-1','clamp-nut-0','clamp-nut-1'],
}
LOCK_PARTS = ['lock-bolt','lock-nut']


def offset(i, h):
    return (P.DOWEL_X[i], P.AXIS_Y, h)


def placed(shape, i, h):
    s = shape.copy()
    s.translate(V(*offset(i, h)))
    return s


def shadow(shape, axis, lo, hi, bb=None):
    """Exact-to-DEFL projection of `shape` within the slab lo..hi along `axis` ('z' -> XY, 'y' -> XZ). bb: a box that
    contains the shape (default its BoundBox), given for the new heads, whose BoundBox is loose."""
    bb = bb or shape.BoundBox
    a0, a1 = (bb.ZMin, bb.ZMax) if axis == 'z' else (bb.YMin, bb.YMax)
    if a1 <= lo or a0 >= hi:
        return None
    if a0 >= lo and a1 <= hi:
        cut = shape
    elif axis == 'z':
        cut = shape.common(Part.makeBox(bb.XLength + 2, bb.YLength + 2, hi - lo, V(bb.XMin - 1, bb.YMin - 1, lo)))
    else:
        cut = shape.common(Part.makeBox(bb.XLength + 2, hi - lo, bb.ZLength + 2, V(bb.XMin - 1, lo, bb.ZMin - 1)))
    if cut.isNull() or not cut.Solids or cut.Volume < 1e-9:
        return None
    mesh = MeshPart.meshFromShape(Shape=cut, LinearDeflection=DEFL, AngularDeflection=0.2, Relative=False)
    pts, tris = mesh.Topology
    if not tris:
        return None
    # The same triangles as one array: projected, the degenerate ones (twice the area <= 1e-10) dropped, and built
    # as polygons in one call (shapely.polygons), then unioned. Identical to building them one by one.
    xy = np.array([(p.x, p[1] if axis == 'z' else p[2]) for p in pts], dtype=float)
    t = np.array(tris, dtype=np.int64)
    a, b, c = xy[t[:, 0]], xy[t[:, 1]], xy[t[:, 2]]
    keep = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) > 1e-10
    if not keep.any():
        return None
    rings = np.stack([a, b, c, a], axis=1)[keep]
    return shapely.union_all(shapely.polygons(rings)).buffer(DEFL)


def circle(cx, cy, r):
    return Point(cx, cy).buffer(r, 256).buffer(DEFL)     # outward of the inscribed 256-gon


def shadow_of(ob, axis, lo, hi):
    """shadow() of an obstacle, kept for reuse (the frame's y-slab shadows recur at every height). An accessory's is
    the union of its parts' own shadows: cutting the whole compound with the slab in one boolean drops or
    duplicates solids (in some slabs it lost the clamp front and the hook, so a lock driver passing through them
    looked clear: see same_dowel_spacing's negative variant)."""
    k = (ob.key, axis, lo, hi)
    if k not in _SHADOWS:
        if len(_SHADOWS) >= SHADOW_KEEP:
            del _SHADOWS[next(iter(_SHADOWS))]
        if ob.acc is None:
            _SHADOWS[k] = shadow(ob.shape, axis, lo, hi)
        else:
            pieces = [part_shadow(ob.acc, c, axis, lo, hi) for c in ob.acc.codes]
            pieces = [q for q in pieces if q is not None]
            _SHADOWS[k] = unary_union(pieces) if pieces else None
    return _SHADOWS[k]


def part_shadow(acc, code, axis, lo, hi):
    return memo(('part-shadow', acc.part_key(code), axis, lo, hi),
                lambda: shadow(acc.solid(code), axis, lo, hi, acc.part_bb(code) if code in NEW_HEADS else None))


_LOCAL_BB = {}


def local_bb(code):
    """A part's clamp-local box. The new heads' faces are B-splines, whose BoundBox is loose (2.7 mm below the bed):
    theirs is the exact box of the surfaces (to 1e-7 mm; part_bb adds 1e-6), so the prefilters can prune."""
    if code not in _LOCAL_BB:
        _LOCAL_BB[code] = ACC[code].optimalBoundingBox(False, False) if code in NEW_HEADS else ACC[code].BoundBox
    return _LOCAL_BB[code]


_local = {}


def local_shadow(key, codes, axis, dz=0.0, dy=0.0):
    """Cached clamp-local shadow of a set of accessory parts (whole extent), lifted by dz; shared between this run's
    processes (memo 'local-shadow': the polygon as WKB, exact, and the box)."""
    k = (key, axis, dz, dy)
    if k not in _local:
        def measure():
            sh, bb = measure_local_shadow(codes, axis, dz, dy)
            return (None if sh is None else shapely.to_wkb(sh, hex=True),
                    [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax])
        wkb, box = memo(('local-shadow', key, tuple(codes), axis, dz, dy), measure)
        _local[k] = (None if wkb is None else shapely.from_wkb(wkb), A.BoundBox(*box))
    return _local[k]


def measure_local_shadow(codes, axis, dz, dy):
    s = Part.makeCompound([ACC[c] for c in codes]).copy()
    s.translate(V(0, dy, dz))
    bb = s.BoundBox
    if NEW_HEADS.intersection(codes):        # the exact box (local_bb): it sets the lift path's extent
        boxes = [local_bb(c) for c in codes]
        bb = A.BoundBox(min(b.XMin for b in boxes), min(b.YMin for b in boxes) + dy, min(b.ZMin for b in boxes) + dz,
                        max(b.XMax for b in boxes), max(b.YMax for b in boxes) + dy, max(b.ZMax for b in boxes) + dz)
    lo, hi = (bb.ZMin - 1, bb.ZMax + 1) if axis == 'z' else (bb.YMin - 1, bb.YMax + 1)
    return shadow(s, axis, lo, hi, bb), bb


class Accessory:
    def __init__(self, name, i, h, base, head):
        self.name, self.i, self.h, self.base, self.head = name, i, float(h), base, head
        self.codes = BASE_PARTS[base] + LOCK_PARTS + [head]
        self.hook_offset = 0.  # Clamp-local: retained for cache keys, envelopes and layout reports.
        self.lock_y = ATT['lock_y'] + self.hook_offset
        self.moving = set(LOCK_PARTS + [head])
        self.x0, self.y0 = P.DOWEL_X[i], P.AXIS_Y
        self.saddle_offset = None
        self.key = (i, self.h, base, head)              # the placed geometry is a function of this
        self._solid, self._compound, self._bbox = {}, None, None
        self.obstacle = Obstacle(name, 'accessory', ('acc',) + self.key, acc=self)

    def solid(self, c):         # placed on first use: a bisection step often needs only part_bb()
        if c not in self._solid:
            s = placed(ACC[c], self.i, self.h)
            if c in self.moving:
                s.translate(V(0,self.hook_offset,0))
            self._solid[c] = s
        return self._solid[c]

    @property
    def solids(self):
        return {c: self.solid(c) for c in self.codes}

    @property
    def compound(self):
        if self._compound is None:
            self._compound = Part.makeCompound(list(self.solids.values()))
        return self._compound

    @property
    def bbox(self):
        """The union of the parts' boxes (part_bb): it contains the compound, so it only ever lets more pairs through
        to be measured; no placed copies are needed for it."""
        if self._bbox is None:
            boxes = [self.part_bb(c) for c in self.codes]
            self._bbox = A.BoundBox(min(b.XMin for b in boxes), min(b.YMin for b in boxes), min(b.ZMin for b in boxes),
                                    max(b.XMax for b in boxes), max(b.YMax for b in boxes), max(b.ZMax for b in boxes))
        return self._bbox

    def part_key(self, c):
        return (c, self.i, self.h, self.hook_offset if c in self.moving else None)

    def part_bb(self, c):
        """Placed part c's box from its clamp-local box, 1e-6 larger all round: it contains the placed part."""
        b, dy, e = local_bb(c), (self.hook_offset if c in self.moving else 0.0), 1e-6
        x, y, z = self.x0, self.y0 + dy, self.h
        return A.BoundBox(b.XMin + x - e, b.YMin + y - e, b.ZMin + z - e, b.XMax + x + e, b.YMax + y + e,
                          b.ZMax + z + e)

    def rod(self, variant):
        return f'{variant}_dowel_{self.i + 1}'

    def envelopes(self):
        """Service envelopes in global coordinates: (label, axis, 2-D footprint, lo, hi, own rod is an obstacle)."""
        x0, y0, h = self.x0, self.y0, self.h
        env = []
        # Underside M3 lock: 80 mm straight slim driver; Ø14 handle clears the nearer dowel.
        for label, r, z0, z1 in (('lock screw head path Ø5.7', 2.85, -102, -19), ('lock driver shaft Ø3', 1.5, -102, -22),
                                 ('lock driver slim handle Ø14', 7.0, -102, -52)):
            env.append((label, 'z', circle(x0, y0 + self.lock_y, r), h + z0, h + z1, True))
        # Hook transfer: lift 50 mm, then out 100 mm into the room (lock screw removed first).
        sh, bb = local_shadow('moving-' + self.head, [self.head,'lock-nut'], 'z', dy=self.hook_offset)
        env.append(('hook 50 mm lift', 'z', translate(sh, x0, y0), h + bb.ZMin, h + bb.ZMax + 50, True))
        sh, bb = local_shadow('moving-' + self.head, [self.head,'lock-nut'], 'y', 50.0, dy=self.hook_offset)
        env.append(('hook lifted, 100 mm out', 'y', translate(sh, x0, h), y0 + bb.YMin, y0 + bb.YMax + 100, True))
        if self.base.startswith('clamp'):
            suffix=self.base[len('clamp'):]
            sh,bb=local_shadow('cover'+suffix,['cover'+suffix],'y')
            env.append(('cover straight removal','y',translate(sh,x0,h),y0+bb.YMin,y0+bb.YMax+100,True))
            sh, bb = local_shadow('front'+suffix, ['clamp-front'+suffix], 'y')
            env.append(('front half straight approach', 'y', translate(sh, x0, h), y0 + bb.YMin, y0 + bb.YMax + 120,
                        False))
            for x in (-16.5, 16.5):     # conservative M4 envelope also encloses M3 x 30
                env.append((f'clamp screw conservative head path Ø7.5 at x={x:+}', 'y', circle(x0 + x, h, 3.75), y0 + ATT['bolt_bearing_y'], y0 + ATT['bolt_bearing_y'] + ATT['bolt_length_mm'] + 5, True))
                env.append((f'clamp driver handle Ø26 at x={x:+}', 'y', circle(x0 + x, h, 13.0), y0 + ATT['bolt_bearing_y'] + ATT['bolt_length_mm'] + 5, y0 + ATT['bolt_bearing_y'] + ATT['bolt_length_mm'] + 105,
                            True))
        return env


def obstacles_for(acc, variant, others=(), frame=True):
    out = list(FRAME_OBS[variant]) if frame else []
    return out + [o.obstacle for o in others if o is not acc]


def bbox_hits(shape_bb, axis, poly, lo, hi, pad=2.0):
    x0, a0, x1, a1 = poly.bounds
    if axis == 'z':
        return not (shape_bb.XMax < x0 - pad or shape_bb.XMin > x1 + pad or shape_bb.YMax < a0 - pad or
                    shape_bb.YMin > a1 + pad or shape_bb.ZMax <= lo or shape_bb.ZMin >= hi)
    return not (shape_bb.XMax < x0 - pad or shape_bb.XMin > x1 + pad or shape_bb.ZMax < a0 - pad or
                shape_bb.ZMin > a1 + pad or shape_bb.YMax <= lo or shape_bb.YMin >= hi)


def bound_holds(bound, measured, what):
    """A lower bound can never exceed the clearance it bounds: a failure here means a bound is unsound."""
    require(bound <= measured + 1e-9, ('clearance bound exceeds the measured clearance', what, bound, measured))


def envelope_hit(acc, label, axis, poly, lo, hi, ob):
    """One envelope against one obstacle, exact: None if the obstacle has nothing in the slab, else
    (2-D clearance rounded to 0.001 mm, overlap area if they touch)."""
    def measure():
        sh = shadow_of(ob, axis, lo, hi)
        if sh is None:
            return None
        d = poly.distance(sh)
        bound_holds(shadow_bound(poly, axis, lo, hi, ob), d, (acc.key, label, ob.name))
        return round(d, 3), (round(poly.intersection(sh).area, 4) if d == 0 else 0.0)
    return memo(('envelope', acc.key, label, ob.key), measure)


def envelope_clearances(acc, variant, others=(), frame=True):
    """Every service envelope of `acc` against every obstacle: list of rows with the 2-D clearance."""
    rows = []
    for label, axis, poly, lo, hi, own_rod in acc.envelopes():
        for ob in obstacles_for(acc, variant, others, frame):
            if ob.name == acc.rod(variant) and not own_rod:
                continue
            if not bbox_hits(ob.bb, axis, poly, lo, hi):
                continue
            hit = envelope_hit(acc, label, axis, poly, lo, hi, ob)
            if hit is None:
                continue
            rows.append(dict(envelope=label, obstacle=ob.name, obstacle_class=ob.cls, clearance_mm=hit[0],
                             overlap_mm2=hit[1]))
    return rows


# ------------------------------------------------------------------ rear saddle insertion path
SADDLE_LOCAL = {}


def saddle_hull(base):
    if base not in SADDLE_LOCAL:
        codes=[c for c in BASE_PARTS[base] if c.startswith('clamp-rear') or '-nut-' in c]
        sh,bb=local_shadow('saddle-'+base,codes,'z')
        SADDLE_LOCAL[base]=(sh.convex_hull,bb)
    return SADDLE_LOCAL[base]


FAR = 140.0     # start of the approach, in front of every head
SADDLE_OFFSETS = range(24, 67)                 # mm off its own axis, each side (--full: all of them)
SADDLE_COARSE = tuple(range(24, 67, 3))        # the verdict's offsets: every 3 mm, each side; 24 and 66 included


def saddle_obstacles(acc, variant, others, frame, lo, hi, extra=()):
    out = []
    for ob in obstacles_for(acc, variant, others, frame) + list(extra):
        sb = ob.bb
        if sb.ZMax <= lo or sb.ZMin >= hi or sb.XMax < acc.x0 - 100 or sb.XMin > acc.x0 + 100 or sb.YMin > acc.y0 + FAR + 10:
            continue
        out.append(ob)
    return out


def saddle_legs(acc, xo):
    """The four swept legs (plan view, the same at every height) of the saddle path at lateral offset xo."""
    def measure():
        base = translate(saddle_hull(acc.base)[0], acc.x0, acc.y0)

        def leg(a, b):
            return unary_union([translate(base, *a), translate(base, *b)]).convex_hull
        pts = [(xo, FAR), (xo, 0.0), (xo, -5.0), (0.0, -5.0), (0.0, 0.0)]
        return [leg(a, b) for a, b in zip(pts, pts[1:])]
    return memo(('legs', acc.base, acc.x0, acc.y0, xo), measure)


def saddle_path(acc, variant, others=(), frame=True):
    key = ('saddle', acc.key, variant, frame, tuple(sorted((o.name, o.key) for o in others if o is not acc)))
    return memo(key, lambda: measure_saddle_path(acc, variant, others, frame))


def measure_saddle_path(acc, variant, others=(), frame=True, extra=(), exhaustive=None):
    """Rear saddle: straight in from the room between two rods at lateral offset xo, 5 mm toward the
    wall, sideways behind its rod, 5 mm forward onto it (ACCESSORIES.md step 5). Conservative: the
    convex hull of the saddle's exact plan projection is swept; xo is searched on both sides.
    exhaustive (default: --full) measures every 1 mm offset and then requires the bounded search, which the
    default runs, to give the same result. The path passes if any measured offset clears every obstacle."""
    exhaustive = FULL if exhaustive is None else exhaustive
    hull, bb = saddle_hull(acc.base)
    lo, hi = acc.h + bb.ZMin, acc.h + bb.ZMax
    own = acc.rod(variant)
    shadows = []
    for ob in saddle_obstacles(acc, variant, others, frame, lo, hi, extra):
        sh = shadow_of(ob, 'z', lo, hi)
        if sh is not None:
            shadows.append((ob.name, ob.cls, sh, ob))

    def at(xo):
        legs = saddle_legs(acc, xo)
        worst, rest, free, per = math.inf, math.inf, math.inf, []
        for k, region in enumerate(legs):
            for name, cls, sh, ob in shadows:
                if name == own and k == 3:       # seating onto its own rod: rib bite, accessories_check
                    continue
                d = region.distance(sh)
                bound_holds(shadow_bound(region, 'z', lo, hi, ob), d, (acc.key, 'saddle leg', xo, k, name))
                per.append((k, name, cls, d))
                worst = min(worst, d)
                if cls != 'wall':
                    rest = min(rest, d)
                    if name != own:
                        free = min(free, d)
        return worst, rest, per, free

    found = {}                                   # xo -> (worst, rest, per)

    def look(xs):
        for xo in xs:
            if xo not in found and 24 <= abs(xo) <= 66:
                found[xo] = at(xo)
    order = [side * t for side in (1, -1) for t in SADDLE_OFFSETS]
    if exhaustive:
        look(order)                              # the exhaustive reference: every 1 mm offset, both sides
    else:                    # bounded: every 3 mm, then 1 mm around each side's best and the best side's clear ends
        look([side * t for side in (1, -1) for t in SADDLE_COARSE])
        for side in (1, -1):
            b = pick_saddle_offset({x: v for x, v in found.items() if x * side > 0}, order)
            look(b + side * d for d in (-2, -1, 1, 2))
        best = pick_saddle_offset(found, order)
        side = 1 if best > 0 else -1
        clear = sorted(abs(x) for x in found if x * side > 0 and found[x][0] >= SADDLE_CLEAR)
        if clear:
            look(side * (clear[0] - d) for d in (1, 2))
            look(side * (clear[-1] + d) for d in (1, 2))
    best = pick_saddle_offset(found, order)
    worst, rest, per, _ = found[best]
    xo = best
    clear = [x for x in order if x in found and found[x][0] >= SADDLE_CLEAR]
    best = (worst, rest, xo, per)
    worst, rest, xo, per = best
    by_class = {}
    for k, name, cls, d in per:
        if cls not in by_class or d < by_class[cls][0]:
            by_class[cls] = (d, name, k)
    legs_txt = ['in from the room', '5 mm toward the wall', 'sideways behind its rod', '5 mm forward onto it']
    side = [x for x in clear if x * xo > 0]
    out = dict(lateral_offset_mm=xo, min_clearance_mm=round(worst, 3), slab_z=[round(lo, 2), round(hi, 2)],
               clear_offsets_this_side_mm=[min(side, key=abs), max(side, key=abs)] if side else None,
               clearance_excluding_wall_mm=round(rest, 3),
               min_clearance_by_class={c: dict(clearance_mm=round(d, 3), obstacle=n, leg=legs_txt[k])
                                       for c, (d, n, k) in by_class.items()},
               passes=any(v[0] >= SADDLE_CLEAR for v in found.values()))
    if exhaustive:                               # the bounded search must find what the exhaustive one does
        bounded = bounded_saddle(acc, variant, others, frame, extra)
        if bounded != out:
            raise ReferenceMismatch(('the bounded saddle search disagrees with the exhaustive one', acc.key, bounded, out))
    return out


def bounded_saddle(acc, variant, others=(), frame=True, extra=()):
    """measure_saddle_path() as the default runs it, whatever the mode."""
    if extra:
        return measure_saddle_path(acc, variant, others, frame, extra, exhaustive=False)
    key = ('saddle-bounded', acc.key, variant, frame, tuple(sorted((o.name, o.key) for o in others if o is not acc)))
    return memo(key, lambda: measure_saddle_path(acc, variant, others, frame, exhaustive=False))


def pick_saddle_offset(found, order):
    """The best offset among those measured: the largest worst clearance to 0.001 mm; among those (the wall's
    0.5 mm is the same for every offset) the one farthest from everything but the wall, then from everything but
    the wall and its own rod (behind which it always passes the same way): the middle of the passage; then the
    smallest offset, the +x side first. All to 0.001 mm: a total order, so a search that measures the winner finds
    the same one."""
    return max(found, key=lambda xo: (round(found[xo][0], 3), round(found[xo][1], 3), round(found[xo][3], 3),
                                      -abs(xo), xo > 0))


# ------------------------------------------------------------------ mounted interference
def part_hit(acc, code, ob, own):
    """One placed part against one obstacle, exact: None below EPS, else (volume, intended reason or None)."""
    def measure():
        common = acc.solid(code).common(ob.shape)
        vol = common.Volume if not common.isNull() else 0.0
        if vol < EPS:
            return None
        reason = None
        if own and code.startswith('clamp-rear') and common.cut(placed(RIBS, acc.i, acc.h)).Volume < EPS:
            reason = 'rounded rear ribs bite 0.2 mm into the wood (intended, accessories_check)'
        return round(vol, 5), reason
    return memo(('part', acc.part_key(code), ob.key), measure)


def mounted_rows(acc, variant, others=(), frame=True):
    rows = []
    own = acc.rod(variant)
    for code, s in acc.solids.items():
        sb = s.BoundBox
        for ob in obstacles_for(acc, variant, others, frame):
            if not sb.intersect(ob.bb):
                continue
            hit = part_hit(acc, code, ob, ob.name == own)
            if hit is None:
                continue
            rows.append(dict(accessory=acc.name, part=code, obstacle=ob.name, obstacle_class=ob.cls,
                             volume_mm3=hit[0], intended=hit[1]))
    return rows


def evaluate(accs, variant, frame=True, with_paths=True):
    """Full integration audit of a set of accessories on one frame variant."""
    report, ok = {}, True
    for acc in accs:
        mounted = mounted_rows(acc, variant, accs, frame)
        bad = [r for r in mounted if not r['intended']]
        env = envelope_clearances(acc, variant, accs, frame)
        blocked = [r for r in env if r['clearance_mm'] <= 0]
        row = dict(dowel=acc.i + 1, x=acc.x0, z=acc.h, base=acc.base, head=acc.head,
                   interference=bad, intended_contacts=[r for r in mounted if r['intended']],
                   envelopes_checked=len(env), envelopes_blocked=blocked,
                   envelope_min_clearance=min_by(env))
        good = not bad and not blocked
        if with_paths and acc.base.startswith('clamp'):
            path = saddle_path(acc, variant, accs, frame)
            row['rear_saddle_path'] = path
            good &= path['passes']
        row['pass'] = good
        ok &= good
        report[acc.name] = row
    return ok, report


def min_by(env):
    out = {}
    for r in env:
        k = r['envelope']
        if k not in out or r['clearance_mm'] < out[k]['clearance_mm']:
            out[k] = dict(clearance_mm=r['clearance_mm'], obstacle=r['obstacle'])
    return out


# ------------------------------------------------------------------ the same verdict, measuring only what can fail
def rods_in_cylinders():
    """Every frame rod lies inside the plain Ø DOWEL_D cylinder on its axis, to 1e-9 mm³ (its holes only remove)."""
    def measure():
        for variant in variants:
            for ob in FRAME_OBS[variant]:
                if ob.disc:
                    x, y, _ = ob.disc
                    if ob.shape.cut(Part.makeCylinder(P.DOWEL_R, 4000, V(x, y, -2000))).Volume > 1e-9:
                        return False
        return True
    variants = tuple(sorted(FRAME_OBS))          # every frame built so far, wall-clamp frames included
    return memo(('rods-in-cylinders', variants), measure)


def plain_rod_clear(acc, code):
    """True if part `code` cannot interfere with its own rod beyond the intended contacts at any height: measured
    once, clamp-local, against the plain cylinder that contains every frame rod (part_hit's subset argument: the
    real rod's overlap, and what is left of it outside the ribs or the screw shank, can only be smaller, by at most
    the 1e-9 mm³ rods_in_cylinders allows; EPS/2 leaves room for that)."""
    dy = acc.hook_offset if code in acc.moving else 0.0

    def measure():
        if not rods_in_cylinders():
            return False
        s = ACC[code].copy()
        s.translate(V(0, dy, 0))
        common = s.common(Part.makeCylinder(P.DOWEL_R, 4000, V(0, 0, -2000)))
        vol = common.Volume if not common.isNull() else 0.0
        if vol < EPS / 2:
            return True
        if code.startswith('clamp-rear'):
            return common.cut(RIBS).Volume < EPS / 2
        return False
    return memo(('plain-rod', code, dy), measure)


BOUND_SLACK = 1e-3      # mm: shadow() meshes in float32 (half a step is 6e-5 mm at 1 m), and a little more


def shadow_bound(region, axis, lo, hi, ob):
    """Lower bound on region.distance(shadow(ob, axis, lo, hi)); inf when that shadow is empty (None). The shadow's
    triangles have their corners on the obstacle (to float32), so it lies inside the projected boxes (a rod
    certified to lie in its disc's cylinder: that disc) grown by the DEFL buffer and BOUND_SLACK."""
    if axis == 'z' and disc_certified(ob):
        x, y, r = ob.disc
        return max(0.0, region.distance(Point(x, y)) - r) - DEFL - BOUND_SLACK
    best = math.inf
    for b in ob.boxes():
        a0, a1 = (b.ZMin, b.ZMax) if axis == 'z' else (b.YMin, b.YMax)
        if a1 <= lo or a0 >= hi:            # nothing of this piece inside the slab
            continue
        rect = box2d(b.XMin, b.YMin, b.XMax, b.YMax) if axis == 'z' else box2d(b.XMin, b.ZMin, b.XMax, b.ZMax)
        best = min(best, region.distance(rect))
    return best - DEFL - BOUND_SLACK


WITNESS_DEPTH = 0.1     # mm: covers the 0.05 mm tessellation of the witness points, DEFL and the buffer polygons


def surface_points(shape):
    """Points on the solid, as (exact, planar): B-rep vertices and tessellation nodes, which lie on its surfaces;
    and the centres of planar faces' triangles, which lie on the face's plane within 0.05 mm of the face."""
    exact, planar = [(v.X, v.Y, v.Z) for v in shape.Vertexes], []
    for f in shape.Faces:
        nodes, tris = f.tessellate(0.05)
        xyz = [(q.x, q.y, q.z) for q in nodes]
        exact += xyz
        if isinstance(f.Surface, Part.Plane):
            planar += [tuple((xyz[a][k] + xyz[b][k] + xyz[c][k]) / 3 for k in range(3)) for a, b, c in tris]
    return np.array(exact, dtype=float).reshape(-1, 3), np.array(planar, dtype=float).reshape(-1, 3)


def obstacle_points(ob):
    """surface_points() of a frame part, or of every part of an accessory (clamp-local points, placed)."""
    if ob.acc is None:
        return memo(('points', ob.key), lambda: surface_points(ob.shape))
    acc, exact, planar = ob.acc, [], []
    for c in acc.codes:
        e, q = memo(('points', c), lambda c=c: surface_points(ACC[c]))
        at = np.array([acc.x0, acc.y0 + (acc.hook_offset if c in acc.moving else 0.0), acc.h])
        exact.append(e + at)
        planar.append(q + at)
    return np.concatenate(exact), np.concatenate(planar)


def witness(core, axis, lo, hi, ob):
    """True if a point of the obstacle (a frame part, or a part of an accessory) lies inside the slab and its
    projection inside `core`. Then that part's shadow, and so the obstacle's, reaches within WITNESS_DEPTH of that
    point, because the shadow's mesh lies within DEFL of every surface point in the slab and is buffered by DEFL:
    the planar centres are kept 0.06 mm inside the slab for that."""
    if core.is_empty:
        return False
    shapely.prepare(core)
    for pts, margin in zip(obstacle_points(ob), (1e-6, 0.06)):
        a = pts[:, 2] if axis == 'z' else pts[:, 1]
        sel = pts[(a > lo + margin) & (a < hi - margin)]
        if len(sel) and shapely.contains_xy(core, sel[:, 0], sel[:, 1] if axis == 'z' else sel[:, 2]).any():
            return True
    return False


def saddle_clear(acc, variant, others=(), frame=True, extra=()):
    """The bounded measured search's verdict (bounded_saddle(...)['passes']): True at the first coarse offset whose
    four legs clear every obstacle by SADDLE_CLEAR (decided from bounds where they suffice); on a coarse miss, the
    measured search itself, which refines to 1 mm around each side's best offset."""
    hull, bb = saddle_hull(acc.base)
    lo, hi = acc.h + bb.ZMin, acc.h + bb.ZMax
    own = acc.rod(variant)
    cands = saddle_obstacles(acc, variant, others, frame, lo, hi, extra)

    def clear(k, region, ob):
        if ob.name == own and k == 3:
            return True
        if shadow_bound(region, 'z', lo, hi, ob) >= SADDLE_CLEAR:
            return True
        if witness(region.buffer(SADDLE_CLEAR - WITNESS_DEPTH), 'z', lo, hi, ob):
            return False                      # the shadow comes closer than SADDLE_CLEAR
        sh = shadow_of(ob, 'z', lo, hi)
        if sh is None:
            return True
        d = region.distance(sh)
        bound_holds(shadow_bound(region, 'z', lo, hi, ob), d, (acc.key, 'saddle leg', k, ob.name))
        return d >= SADDLE_CLEAR
    for side in (1, -1):
        for t in SADDLE_COARSE:
            legs = saddle_legs(acc, side * t)
            if all(clear(k, region, ob) for k, region in enumerate(legs) for ob in cands):
                return True
    return bounded_saddle(acc, variant, others, frame, extra)['passes']


def audit(accs, variant, frame=True, with_paths=True, first=False, heads=None):
    """evaluate()'s verdict and every failure it reports, from the same exact, memoized measurements. A pair is
    left unmeasured only where a bound proves evaluate() finds it clear: the boxes are apart, the part cannot reach
    its own rod (plain_rod_clear), or the obstacle's shadow bound is farther than a clearance that rounds to zero
    (saddle: than SADDLE_CLEAR); or where a witness point proves it blocked. first=True stops at the first failure. Returns (ok, failures) with failures as
    (kind, accessory, envelope or part, obstacle, obstacle class).
    heads (the new hooks): only the pairs that involve one of these head codes, i.e. the head part itself or its two
    hook-transfer envelopes, or an accessory carrying one as the obstacle (and the rear saddle path when another
    accessory carries one). Everything else of such an accessory is hook-j's, checked at the same placement by the
    check that published it."""
    fails = []

    def fail(*row):
        fails.append(row)
        return first

    def involved(acc, own_element, ob):
        return heads is None or (own_element and acc.head in heads) or (ob.acc is not None and ob.acc.head in heads)
    for acc in accs:          # cheapest first: envelopes, saddle path, then the solid booleans
        own = acc.rod(variant)
        obs = obstacles_for(acc, variant, accs, frame)
        for label, axis, poly, lo, hi, own_rod in acc.envelopes():
            for ob in obs:
                if ob.name == own and not own_rod:
                    continue
                if not involved(acc, label.startswith('hook '), ob):
                    continue
                if not any(bbox_hits(b, axis, poly, lo, hi) for b in ob.boxes()):
                    continue
                if shadow_bound(poly, axis, lo, hi, ob) >= 0.001:
                    continue
                if not witness(poly.buffer(-WITNESS_DEPTH), axis, lo, hi, ob):   # else it is blocked: clearance 0
                    hit = envelope_hit(acc, label, axis, poly, lo, hi, ob)
                    if hit is None or hit[0] > 0:
                        continue
                if fail('envelope', acc.name, label, ob.name, ob.cls):
                    return False, fails
        if (with_paths and acc.base.startswith('clamp')
                and (heads is None or any(o.head in heads for o in accs if o is not acc))
                and not saddle_clear(acc, variant, accs, frame)):
            if fail('saddle', acc.name, 'rear saddle path', None, None):
                return False, fails
        for code in acc.codes:
            pb = acc.part_bb(code)
            for ob in obs:
                if not involved(acc, code == acc.head, ob):
                    continue
                if ob.name == own and plain_rod_clear(acc, code):
                    continue
                if not any(pb.intersect(b) for b in ob.boxes()):
                    continue
                hit = part_hit(acc, code, ob, ob.name == own)
                if hit is not None and not hit[1] and fail('part', acc.name, code, ob.name, ob.cls):
                    return False, fails
    return not fails, fails


def evaluate_failures(accs, variant, frame=True, with_paths=True):
    """The failures as evaluate() reports them (for --full: they must equal audit()'s)."""
    ok, rep = evaluate(accs, variant, frame, with_paths)
    out = []
    for acc in accs:
        r = rep[acc.name]
        out += [('part', acc.name, x['part'], x['obstacle'], x['obstacle_class']) for x in r['interference']]
        out += [('envelope', acc.name, x['envelope'], x['obstacle'], x['obstacle_class']) for x in r['envelopes_blocked']]
        if not r.get('rear_saddle_path', {}).get('passes', True):
            out.append(('saddle', acc.name, 'rear saddle path', None, None))
    return ok, out


FULL_AGREEMENT = []      # --full: (accessory keys, frame, paths) of every step evaluate() re-checked


class ReferenceMismatch(Exception):
    """A --full reference disagrees with the fast result: it fails the check that raised it."""


def verdict(accs, variant, frame=True, with_paths=True, _flip=False, heads=None):
    """evaluate()'s pass/fail by audit(); with --full also by evaluate(), and the two must agree (with heads, the
    complete evaluation then also covers the pairs audit() leaves to other checks). (_flip: the mismatch self-test
    only, a deliberately wrong fast verdict.)"""
    ok = audit(accs, variant, frame, with_paths, first=True, heads=heads)[0] != _flip
    if FULL:
        full = evaluate(accs, variant, frame, with_paths)[0]
        if full != ok:
            raise ReferenceMismatch(('audit() and evaluate() disagree', [a.key for a in accs], frame, with_paths, ok, full))
        FULL_AGREEMENT.append(([a.key for a in accs], frame, with_paths))
    return ok


def failures(accs, variant, frame=True, with_paths=True):
    """All failures by audit(); with --full also by evaluate(), and the two lists must agree."""
    ok, fails = audit(accs, variant, frame, with_paths)
    if FULL:
        full_ok, full = evaluate_failures(accs, variant, frame, with_paths)
        if full_ok != ok or sorted(map(str, full)) != sorted(map(str, fails)):
            raise ReferenceMismatch(('audit() and evaluate() report different failures', [a.key for a in accs], fails, full))
        FULL_AGREEMENT.append(([a.key for a in accs], frame, with_paths))
    return ok, fails


# ------------------------------------------------------------------ parallel workers
# One pool level: every process this run starts (each --worker job, and the two perturbed builds) is started by one of
# the WORKER_SLOTS threads of the parent's single pool, in the order queued (jobs a check waits for first); a worker
# never starts a process. The checks queue their jobs as soon as their inputs exist and collect them when needed.
WORKER_SLOTS = min(6, max(2, (os.cpu_count() or 4) - 2))  # bound concurrent CAD memory on the shared Mac
_QUEUE, _ORDER, _THREADS = queue.PriorityQueue(), itertools.count(), []


def _pool_thread():
    while True:
        _, _, future, fn, args = _QUEUE.get()
        if future.set_running_or_notify_cancel():
            try:
                future.set_result(fn(*args))
            except BaseException as exc:  # noqa: BLE001 -- handed to whoever waits for it
                future.set_exception(exc)


def pool_call(fn, *args, urgent=False):
    """Queue fn(*args) on the pool (fn starts one process and waits for it); a Future. Urgent calls go first."""
    require('--worker' not in sys.argv, 'a worker never starts processes (one pool level)')
    while len(_THREADS) < WORKER_SLOTS:
        _THREADS.append(threading.Thread(target=_pool_thread, daemon=True))
        _THREADS[-1].start()
    future = Future()
    _QUEUE.put((0 if urgent else 1, next(_ORDER), future, fn, args))
    return future


def run_job(kind, job):
    """One job in a process of this script (--worker): the same code on the same models, so its result is what this
    process would compute. Its output goes to the pool thread that waits for it."""
    t = time.time()
    p = subprocess.run([FC_PY, str(Path(__file__).resolve()), '--worker', kind, json.dumps(job)]
                       + (['--full'] if FULL else []), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       cwd=ROOT, env=dict(os.environ, INTEGRATE_SHARED_DIR=SHARED_DIR))
    line = [x for x in p.stdout.splitlines() if x.startswith('WORKER-RESULT ')]
    require(p.returncode == 0 and line, (kind, 'worker failed', job, p.stdout[-3000:]))
    return dict(json.loads(line[-1][len('WORKER-RESULT '):]), span=(t, time.time()))


def submit(kind, jobs, urgent=False):
    """Queue jobs (put the longest first); gather() waits for them."""
    return [pool_call(run_job, kind, job, urgent=urgent) for job in jobs]


def gather(batch, spans=None):
    """[(result, --full steps cross-checked)] in job order, and the batch's span (first start, last end); each job's
    (start, end) is appended to `spans` if given."""
    got = [f.result() for f in batch]
    if spans is not None:
        spans += [g['span'] for g in got]
    return ([(g['result'], g['full_checked']) for g in got],
            (min(g['span'][0] for g in got), max(g['span'][1] for g in got)))


def in_workers(kind, jobs):
    """Run independent jobs in parallel processes now (ahead of queued work) and wait: [(result, full steps)]."""
    return gather(submit(kind, jobs, urgent=True))[0]


QUEUED = {}          # check name -> (its queued jobs, how to finish it from their results)


def queue_check(name, kind, jobs, finish):
    """Queue a check's jobs now; finish_check() records it from finish(results) when the parent needs it."""
    QUEUED[name] = (submit(kind, jobs), finish)


def finish_check(name):
    """Record a queued check. Its time is its own: its jobs' span (first start to last end) plus finishing it, which
    may run more jobs; not the time its jobs waited in the queue for a slot."""
    batch, finish = QUEUED.pop(name)
    times, spans = [], []

    def run():
        got, (t0, t1) = gather(batch, spans)
        t = time.time()
        try:
            return finish(got)
        finally:
            times.append(t1 - t0 + time.time() - t)
    results[name] = rec = record(run)
    rec['seconds'] = round(times[0], 1) if times else 0.0
    if not FULL and rec['seconds'] > 30:
        rec.update(pass_=False, error='check exceeded 30 s')
    if spans:
        rec['jobs'] = dict(count=len(spans), seconds=[round(b - a, 1) for a, b in spans],
                           started_within_seconds=round(max(a for a, _ in spans) - min(a for a, _ in spans), 1))
    print('PASS' if rec['pass_'] else 'FAIL', name, f"({rec['seconds']:.1f} s, in parallel workers)",
          '' if rec['pass_'] else rec['error'][:600], flush=True)


def full_steps(got):
    """The --full reference steps the workers cross-checked."""
    return dict(full_cross_checked_steps=sum(n for _, n in got)) if FULL else {}


# ================================================================== checks
def constant_assignments(tree, names):
    """Report writes to constants, excluding reads inside assignment subscripts."""
    found = []
    for node in ast.walk(tree):
        targets = node.targets if isinstance(node, ast.Assign) else \
            [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else []
        for target in targets:
            for name in ast.walk(target):
                if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store) and name.id in names:
                    found.append((node.lineno, name.id))
    return found


def shared_constants():
    names = {'DOWEL_D', 'DOWEL_R', 'DOWEL_DIAMETER', 'WALL_GAP', 'AXIS_Y', 'DOWEL_WALL_AXIS', 'PITCH', 'DOWEL_PITCH',
             'DOWEL_X'}
    require(not constant_assignments(ast.parse('rows[PITCH] = 0'), names), 'constant read counted as a write')
    for broken in ('PITCH = 90', 'PITCH += 1', 'PITCH: float = 90', 'PITCH, other = 90, 1'):
        require(constant_assignments(ast.parse(broken), names) == [(1, 'PITCH')],
                ('constant reassignment not caught', broken))
    scripts = sorted(p for p in SCRIPTS.glob('*.py') if p.name != 'params.py')
    redefined, imports = [], {}
    for path in scripts:
        tree = ast.parse(path.read_text())
        redefined.extend(f'{path.name}:{line} {name}' for line, name in constant_assignments(tree, names))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == 'params':
                imports.setdefault(path.name, []).extend(a.name for a in node.names)
            if isinstance(node, ast.Import) and any(a.name == 'params' for a in node.names):
                imports.setdefault(path.name, []).append('*module*')
    require(not redefined, ('shared constants redefined outside params.py', redefined))
    require(set(imports.get('accessories.py', [])) >= {'DOWEL_D', 'WALL_GAP', 'AXIS_Y', 'PITCH'},
            'accessories.py must import the shared constants from params.py')
    for f in ('build.py', 'check.py', 'render.py', 'integrate.py', 'integrate_render.py'):
        require(f in imports, (f, 'must import params'))
    values = {k: getattr(P, k) for k in SHARED_KEYS}
    frame_vals = {k: model['parameters'][k] for k in SHARED_KEYS}
    acc_vals = {k: manifest['shared_constants'][v] for k, v in SHARED_KEYS.items()}
    require(values == frame_vals == acc_vals, ('builders disagree', values, frame_vals, acc_vals))
    require(model['parameters']['DOWEL_X'] == list(P.DOWEL_X), 'frame dowel axes')
    # Measured geometry: frame rods, the accessory context and the placed accessory bore.
    rods = []
    for variant in VARIANTS:
        for i, x in enumerate(P.DOWEL_X):
            bb = FRAME[variant][f'{variant}_dowel_{i + 1}'][1].optimalBoundingBox()
            got = ((bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2, bb.XLength, bb.YMin)
            require(max(abs(a - b) for a, b in zip(got, (x, P.AXIS_Y, P.DOWEL_D, P.WALL_GAP))) < 1e-6,
                    (variant, i, 'frame rod', got))
            rods.append(dict(variant=variant, dowel=i + 1, axis_x=got[0], axis_y=got[1], diameter=got[2],
                             wall_gap=got[3]))
    rod = acc_doc.getObject(manifest['references']['dowel']).Shape.optimalBoundingBox()
    wall = acc_doc.getObject(manifest['references']['wall']).Shape.optimalBoundingBox()
    require(abs(rod.XLength - P.DOWEL_D) < 1e-6 and abs(rod.YMin - wall.YMax - P.WALL_GAP) < 1e-6
            and abs(wall.YMax + P.AXIS_Y) < 1e-6, 'accessory context disagrees with params')
    bore = acc_doc.getObject('DowelClearance').Shape.optimalBoundingBox()
    require(abs(bore.XMin + bore.XMax) < 1e-9 and abs(bore.YMin + bore.YMax) < 1e-9, 'clamp-local bore axis not at x=y=0')
    for name, i, h, base, head in LAYOUT:
        b = placed(acc_doc.getObject('DowelClearance').Shape, i, h).optimalBoundingBox()
        require(abs((b.XMin + b.XMax) / 2 - P.DOWEL_X[i]) < 1e-9 and abs((b.YMin + b.YMax) / 2 - P.AXIS_Y) < 1e-9,
                (name, 'placed bore off the frame rod axis'))
    return dict(source='scripts/params.py (SHARED INTERFACE block)', values=values,
                frame_model_json=frame_vals, accessories_manifest=acc_vals,
                params_sha256=sha(SCRIPTS / 'params.py'),
                importers={k: sorted(set(v)) for k, v in imports.items()},
                redefinitions_outside_params=[], frame_rods_measured=rods,
                accessory_context=dict(rod_diameter=rod.XLength, wall_y=wall.YMax, gap=rod.YMin - wall.YMax),
                placed_bores_on_frame_axes=len(LAYOUT))


PERTURB = {'DOWEL_D': 22.2, 'WALL_GAP': 10.5, 'PITCH': 91.0}   # small perturbations of the shared constants


def start_propagation():
    """Rebuild both packages in a scratch tree with perturbed shared constants (in the background)."""
    tmp = Path(tempfile.mkdtemp(prefix='dowel-v3-propagation-'))
    (tmp / 'scripts').mkdir()
    src = (SCRIPTS / 'params.py').read_text()
    for k, v in PERTURB.items():
        src, n = re.subn(rf'^{k} = [0-9.]+', f'{k} = {v}', src, flags=re.M)
        require(n == 1, (k, 'assignment not found exactly once in params.py'))
    (tmp / 'scripts/params.py').write_text(src)
    procs = {}
    shutil.copy(SCRIPTS / 'nut_pocket.py', tmp / 'scripts' / 'nut_pocket.py')    # imported by accessories.py
    shutil.copy(SCRIPTS / 'stable_export.py', tmp / 'scripts' / 'stable_export.py')    # imported by both builders
    for f in ('build.py', 'accessories.py'):
        shutil.copy(SCRIPTS / f, tmp / 'scripts' / f)
        procs[f] = pool_call(run_build, tmp, f)
    return tmp, procs


# Runs a script with OCCT on one thread, as every other process of the pool (occt_threads). The builders take no
# longer so (accessories.py: 23 s either way, measured; 23 CPU-seconds against 40).
ONE_THREAD = ("import ctypes, runpy, sys; f = ctypes.CDLL('/Applications/FreeCAD.app/Contents/Resources/lib/"
              "libTKernel.dylib')._ZN14OSD_ThreadPool11DefaultPoolEi; f.restype, f.argtypes = ctypes.c_void_p, "
              "[ctypes.c_int]; f(1); sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")


def run_build(tmp, f):
    """One perturbed build, in a pool thread: its exit code and its own time."""
    t = time.time()
    with open(tmp / (f + '.log'), 'w') as log:
        code = subprocess.run([FC_PY, '-c', ONE_THREAD, str(tmp / 'scripts' / f)], stdout=log, stderr=subprocess.STDOUT,
                              cwd=tmp).returncode
    return code, round(time.time() - t, 1)


def propagation(tmp, procs):
    background = {}
    for f, future in procs.items():
        code, background[f] = future.result()       # queued first, at the start of the run: their own time
        require(code == 0, (f, 'perturbed build failed', (tmp / (f + '.log')).read_text()[-1500:]))
    print(f"  background builds: {', '.join(f'{f} {t:.1f} s' for f, t in background.items())}", flush=True)
    r = P.DOWEL_D / 2
    exp = dict(D=PERTURB['DOWEL_D'], gap=PERTURB['WALL_GAP'], axis=PERTURB['WALL_GAP'] + PERTURB['DOWEL_D'] / 2,
               x=[P.DOWEL_X[0] + PERTURB['PITCH'] * i for i in range(5)])
    m = json.loads((tmp / 'cad/model.json').read_text())
    require(abs(m['parameters']['AXIS_Y'] - exp['axis']) < 1e-9 and m['parameters']['DOWEL_X'] == exp['x'],
            'frame model.json did not follow params.py')
    doc = A.openDocument(str(tmp / 'cad/dowel-wall-storage.FCStd'))
    frame_rods = []
    for i in range(5):
        bb = doc.getObject(f'spines_dowel_{i + 1}').Shape.optimalBoundingBox()
        got = ((bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2, bb.XLength)
        require(max(abs(a - b) for a, b in zip(got, (exp['x'][i], exp['axis'], exp['D']))) < 1e-6,
                ('frame rod did not move', i, got))
        frame_rods.append([round(v, 4) for v in got])
    A.closeDocument(doc.Name)
    man = json.loads((tmp / 'cad/accessories/manifest.json').read_text())
    sc = man['shared_constants']
    require((sc['dowel_diameter'], sc['wall_gap'], sc['pitch']) == (exp['D'], exp['gap'], PERTURB['PITCH'])
            and abs(sc['dowel_wall_axis'] - exp['axis']) < 1e-9, ('accessory manifest did not follow', sc))
    doc = A.openDocument(str(tmp / 'cad/accessories/accessories.FCStd'))
    rod = doc.getObject(man['references']['dowel']).Shape.optimalBoundingBox()
    wall = doc.getObject(man['references']['wall']).Shape.optimalBoundingBox()
    require(abs(rod.XLength - exp['D']) < 1e-6 and abs(wall.YMax + exp['axis']) < 1e-6
            and abs(rod.YMin - wall.YMax - exp['gap']) < 1e-6, 'accessory context geometry did not follow')
    A.closeDocument(doc.Name)
    shutil.rmtree(tmp)
    return dict(perturbed=PERTURB, background_build_seconds=background,
                method='params.py copied to a scratch tree with these values; build.py and '
                'accessories.py rebuilt there unchanged, in the background from the start of the run (their own time: '
                'background_build_seconds; this gate\'s time is only the wait and the measurement); outputs reopened '
                'and measured; the repository is not touched',
                frame=dict(model_json_axis_y=m['parameters']['AXIS_Y'], model_json_dowel_x=m['parameters']['DOWEL_X'],
                           measured_rods_x_y_diameter=frame_rods),
                accessories=dict(manifest_shared_constants={k: v for k, v in sc.items() if k != 'params_sha256'},
                                 context_rod_diameter=rod.XLength, context_wall_y=wall.YMax,
                                 context_gap=rod.YMin - wall.YMax),
                nominal_rod_radius=r,
                note='The accessory clamp itself is sized for the frozen Ø22 rod; after such a change '
                     'accessories_check.py measures it against the moved context and fails on any clash.')


LAYOUT_ACCS = [Accessory(*row) for row in LAYOUT]


def layout_interference():
    out, ok = {}, True
    for variant in VARIANTS:
        v_ok, rep = evaluate(LAYOUT_ACCS, variant, with_paths=False)
        out[variant] = {k: dict(interference=r['interference'], intended_contacts=r['intended_contacts'])
                        for k, r in rep.items()}
        ok &= all(not r['interference'] for r in rep.values())
    require(ok, ('interference', {v: {k: r['interference'] for k, r in rows.items() if r['interference']}
                                  for v, rows in out.items()}))
    for variant in VARIANTS:
        for acc in LAYOUT_ACCS:
            if acc.base.startswith('clamp'):
                require(any('ribs' in (c['intended'] or '') for c in out[variant][acc.name]['intended_contacts']),
                        (acc.name, 'expected rib contact with its rod is missing'))
    # nearest frame clearances, for the record
    near = {}
    for acc in LAYOUT_ACCS:
        best = {}
        for name, (cls, s) in FRAME['spines'].items():
            if cls == 'dowel' or abs(s.BoundBox.Center.x - acc.x0) > 60 or abs(s.BoundBox.Center.z - acc.h) > 160:
                continue
            d = acc.compound.distToShape(s)[0]
            if cls not in best or d < best[cls][0]:
                best[cls] = (round(d, 2), name)
        near[acc.name] = best
    return dict(scope='Every accessory part and hardware envelope against every frame instance, the wall '
                      '(y < 0) and every other accessory. Exact solid booleans.',
                tolerance_mm3=EPS, variants=out, nearest_frame_parts_spines=near)


def layout_service():
    out, ok = {}, True
    for variant in VARIANTS:
        v_ok, rep = evaluate(LAYOUT_ACCS, variant)
        ok &= v_ok
        out[variant] = {k: {kk: vv for kk, vv in r.items() if kk not in ('intended_contacts',)} for k, r in rep.items()}
    require(ok, ('service envelopes blocked', {v: {k: (r.get('envelopes_blocked'), r.get('rear_saddle_path'))
                                                   for k, r in rows.items() if not r['pass']}
                                               for v, rows in out.items()}))
    return dict(envelopes=['lock screw head path Ø5.7, driver shaft Ø3 and slim Ø14 handle, 80 mm straight from below',
                           'hook 50 mm lift then 100 mm out', 'front half straight approach',
                           'M4 x 30 head path and Ø26 driver handle for the hook clamp',
                           'Cover straight removal',
                           f'rear saddle path (clamp): ≥ {SADDLE_CLEAR} mm required'],
                method='Each envelope is a straight prism; obstacles are projected exactly (CAD tessellated to '
                       f'{DEFL} mm, buffered back) within the prism\'s slab; clearance is the 2-D distance. '
                       'The clamp uses the enclosing M4 rear saddle/hardware convex hull (conservative).',
                variants=out)


def narrow_passage_positive():
    """Positive: a clamp on dowel 3 at z 400 between two boxes across y 100..101, all the way out to 100 mm
    each side, that leave one passage 0.75 mm wider than the saddle each side, centred 35.4 mm off its axis: only
    the 35 mm offset clears (by about 0.35 mm),
    between the 3 mm coarse offsets. The bounded search must find it and pass, audit() must agree, the clearance
    measured directly on the boxes must hold; with --full the exhaustive scan must agree too."""
    acc = Accessory('narrow passage', 2, 400.0, 'clamp', 'hook-j')
    xmin, _, xmax, _ = saddle_hull('clamp')[0].bounds
    a, b = acc.x0 + 35.4 + xmin - 0.75, acc.x0 + 35.4 + xmax + 0.75
    left, right = (acc.x0 - 100, a), (b, acc.x0 + 100)
    boxes = [Obstacle('box left', 'test box', ('test', 'narrow left'),
                      Part.makeBox(left[1] - left[0], 1, 60, V(left[0], 100, 370))),
             Obstacle('box right', 'test box', ('test', 'narrow right'),
                      Part.makeBox(right[1] - right[0], 1, 60, V(right[0], 100, 370)))]
    found = measure_saddle_path(acc, 'spines', (), True, boxes)      # --full: exhaustive, compared with the bounded
    bounded = bounded_saddle(acc, 'spines', (), True, boxes)
    fast = saddle_clear(acc, 'spines', (), True, boxes)
    legs = saddle_legs(acc, bounded['lateral_offset_mm'])
    direct = [min(leg.distance(box2d(x0, 100, x1, 101)) for leg in legs) for x0, x1 in (left, right)]
    require(found['passes'] and bounded['passes'] and fast and bounded['lateral_offset_mm'] == 35
            and bounded['min_clearance_mm'] >= SADDLE_CLEAR and min(direct) >= SADDLE_CLEAR,
            ('the narrow passage is rejected', found, bounded, fast, direct))
    return dict(case='clamp, dowel 3, z 400, a passage centred 35.4 mm off its axis', expected='PASS', got='PASS',
                offset_mm=bounded['lateral_offset_mm'], clear_offsets_mm=bounded['clear_offsets_this_side_mm'],
                min_clearance_mm=bounded['min_clearance_mm'], to_the_boxes_mm=[round(x, 3) for x in direct],
                audit_passes=fast, **({'exhaustive_scan_passes': found['passes']} if FULL else {}))


def mismatch_selftest():
    """--full only: a deliberately wrong fast verdict must fail the check that uses it (its record, as check() makes
    it, is checked, not just that something raised)."""
    rec = record(lambda: verdict([Accessory('probe', 2, 400.0, 'clamp', 'hook-j')], 'spines', _flip=True))
    require(not rec['pass_'] and 'disagree' in rec['error'], ('a wrong fast verdict did not fail its check', rec))
    return dict(deliberately_wrong_verdict='clamp at z 400 on dowel 3, fast verdict flipped', outer_pass=rec['pass_'],
                error=rec['error'][:200])


def rear_saddle_vs_spines():
    rows = {}
    for variant in VARIANTS:
        for acc in LAYOUT_ACCS:
            if not acc.base.startswith('clamp'):
                continue
            path = saddle_path(acc, variant, LAYOUT_ACCS)
            frame_cls = {c: v for c, v in path['min_clearance_by_class'].items() if c in ('spine', 'wall')}
            near_band = min(abs(acc.h - z) for band in BANDS.values() for z in band)
            rows[f'{variant}/{acc.name}'] = dict(z=acc.h, slab_z=path['slab_z'], lateral_offset_mm=path['lateral_offset_mm'],
                                                 min_clearance_mm=path['min_clearance_mm'],
                                                 support_in_slab='spine' in frame_cls,
                                                 frame_clearances=frame_cls, nearest_band_edge_mm=near_band)
            require(path['passes'], (variant, acc.name, path))
            require(path['slab_z'][0] > BANDS['bottom'][1] and not (path['slab_z'][1] > BANDS['middle'][0] and
                                                                      path['slab_z'][0] < BANDS['middle'][1])
                    and path['slab_z'][1] < BANDS['top'][0], (acc.name, 'saddle slab crosses a spine band'))
    return dict(rows=rows, required_clearance_mm=SADDLE_CLEAR, narrow_passage_positive=narrow_passage_positive(),
                note='The saddle passes behind the rods only inside its own 46 mm z slab; at the chosen heights no '
                     'support or frame screw lies in any slab, and the wall clearance is the design 0.5 mm.')


def bisect(pred, good, bad, tol=0.25):
    """Boundary between a clear height `good` and a blocked height `bad` (pred True = clear)."""
    require(pred(good), ('bisection: expected clear at', good))
    require(not pred(bad), ('bisection: expected blocked at', bad))
    while abs(good - bad) > tol:
        mid = (good + bad) / 2
        if pred(mid):
            good = mid
        else:
            bad = mid
    return good, bad


WINDOWS = {}


def disc_bound_negative():
    """Negative variant: rod 3 with a 4 x 4 x 10 mm corner lug, which keeps the rod's bounding box. Its disc
    is no longer certified, so the bound falls back to the box and stays at or below the real clearance (0: the
    lug lies in the region); the uncertified disc would have claimed about 3 mm."""
    rod = FRAME_OBS_BY_NAME['spines']['spines_dowel_3']
    x, y, r = rod.disc
    lugged = Obstacle('spines_dowel_3 + corner lug', 'dowel', ('negative', 'lugged rod 3'),
                      rod.shape.fuse(Part.makeBox(4, 4, 10, V(x + 7, y + 7, 300))), disc=rod.disc)
    region, lo, hi = box2d(x + 10, y + 10, x + 10.5, y + 10.5), 300.0, 310.0
    d = region.distance(shadow(lugged.shape, 'z', lo, hi))
    bound = shadow_bound(region, 'z', lo, hi, lugged)
    claim = max(0.0, region.distance(Point(x, y)) - r) - DEFL - BOUND_SLACK
    require(disc_certified(rod) and not disc_certified(lugged) and d == 0 and bound <= d and claim > 1,
            ('the disc bound negative did not behave', disc_certified(rod), disc_certified(lugged), d, bound, claim))
    return dict(variant='rod 3 with a 4 x 4 x 10 mm corner lug (same bounding box)', expected='bound <= clearance',
                disc_certified=False, measured_clearance_mm=round(d, 3), bound_mm=round(bound, 3),
                uncertified_disc_would_claim_mm=round(claim, 3), nominal_rods_certified=True)


def window_limits(job):
    """Hook-clamp centre heights on one frame (a pool job; height_windows() and hook_room_next_to_wall_clamps()
    combine them): bisection (0.25 mm) on the height of a single hook on dowel 3 against the frame, the wall and every
    service envelope; each limit is then shown blocked 1 mm beyond and confirmed clear on dowels 1, 3 and 5. On a
    wall-clamp frame the job also runs the negative variants."""
    variant, base = job
    wall = variant in WALL_FAMILIES
    if wall:
        cz = clamp_rows(variant)
        ranges = (('lowest', 380.0, cz['bottom']), ('highest_below_middle', 380.0, cz['middle']),
                  ('lowest_above_middle', 1100.0, cz['middle']), ('highest', 1100.0, cz['top']))
    else:
        ranges = (('lowest', 380.0, 0.0), ('highest_below_middle', 380.0, 750.0),
                  ('lowest_above_middle', 1100.0, 750.0), ('highest', 1100.0, 1500.0))

    def pred(h):
        return verdict([Accessory('probe', 2, h, base, head_for(base))], variant)
    lims = {}
    for key, good, bad in ranges:
        g, b = bisect(pred, good, bad)
        lims[key] = math.ceil(g * 2) / 2 if g > b else math.floor(g * 2) / 2      # round toward the clear side
    # Which envelope sets each limit, and confirmation with the hook on the end rods.
    detail = {}
    for key, h in lims.items():
        step = 1.0 if key.startswith('lowest') else -1.0
        ok, fails = failures([Accessory('probe', 2, h - step, base, head_for(base))], variant)
        require(not ok, (variant, base, key, h, 'limit not tight: still clear 1 mm beyond'))
        reasons = sorted({f'{what} vs {cls}' if kind != 'saddle' else 'rear saddle path'
                          for kind, _, what, _, cls in fails})
        if wall:
            confirm = {f'dowel {i + 1}': verdict([Accessory('probe', i, h, base, head_for(base))], variant)
                       for i in (0, 4)}
            require(all(confirm.values()), (variant, base, key, h, 'limit not clear on the end rods', confirm))
            clear = ['dowel 3'] + sorted(confirm)
        else:
            confirm = {f'{v}/{head}/dowel {i + 1}': verdict([Accessory('probe', i, h, base, head)], v)
                       for v in VARIANTS for head in (head_for(base),) for i in (0, 2, 4)}
            require(all(confirm.values()), (base, key, h, 'limit not clear everywhere', confirm))
            clear = sorted(confirm)
        detail[key] = dict(z=h, blocked_1mm_beyond_by=reasons, confirmed_clear=clear)
    return dict(lims=lims, detail=detail, **(dict(negative=room_negatives(variant, lims))
                                             if wall and base == 'clamp' else {}))


def room_negatives(variant, lims):
    """The wall frame with its middle wall clamps (or rail) moved 5 mm toward a window must block a round clamp hook
    at that window's computed edge."""
    family, negative = WALL_FAMILIES[variant], {}
    for key, dz in (('lowest_above_middle', 5.0), ('highest_below_middle', -5.0)):
        name = f'{variant}-middle{dz:+g}'
        if name not in FRAME:
            add_frame(name, wall_frame(name, family, {'middle': dz}))
        h = lims[key]
        blocked = not verdict([Accessory('probe', 2, h, 'clamp', head_for('clamp'))], name)
        negative[name] = dict(case=f'middle {"rail" if family == "rail" else "wall clamps"} moved {dz:+g} mm, '
                                   f'round hook clamp at the computed {key} (z {h:g})', expected='blocked',
                                   got='blocked' if blocked else 'clear')
        require(blocked, (name, 'a wall clamp 5 mm nearer does not block the hook at the window edge'))
    return negative


def windows_of(lims):
    return [(lims['lowest'], lims['highest_below_middle']), (lims['lowest_above_middle'], lims['highest'])]


def height_windows(got):
    """Allowed hook-clamp centre heights against the frame alone, confirmed on rods 1, 3 and 5."""
    rows = {}
    negative = disc_bound_negative()
    for base, (r, _) in zip(OPTION_BASES, got):
        WINDOWS[base] = windows_of(r['lims'])
        rows[base] = dict(windows_z=WINDOWS[base], limits=r['detail'])
    for acc in LAYOUT_ACCS:
        require(any(lo <= acc.h <= hi for lo, hi in WINDOWS[acc.base]), (acc.name, 'outside the allowed heights'))
    return dict(rows=rows, layout_inside_windows=True, rod_disc_negative=negative, **full_steps(got),
                method='Bisection (0.25 mm) on the centre height of a single accessory on dowel 3 against the '
                       'frame, the wall and every service envelope; each hook-clamp limit is then confirmed clear '
                       'on dowels 1, 3 and 5, and shown blocked 1 mm beyond.')


WALL_WINDOWS, WALL_ROOM = {}, {}


def hook_room_next_to_wall_clamps(variant, got):
    """The allowed hook heights on a rod held by wall clamps or rails (README option B or C), by the same bisection as
    height_windows() on that frame, and the room they leave next to each wall clamp (clamp centre to hook centre).
    Each limit is shown blocked 1 mm beyond and confirmed clear on dowels 1, 3 and 5. Negative variants: the same frame
    with its middle wall clamps moved 5 mm toward a window must block a hook at that window's computed edge."""
    cz = clamp_rows(variant)
    rows, room = {}, {}
    for base, (r, _) in zip(OPTION_BASES, got):
        lims = r['lims']
        windows = windows_of(lims)
        WALL_WINDOWS.setdefault(variant, {})[base] = windows
        room[base] = dict(above_bottom_clamp=lims['lowest'] - cz['bottom'],
                          below_middle_clamp=cz['middle'] - lims['highest_below_middle'],
                          above_middle_clamp=lims['lowest_above_middle'] - cz['middle'],
                          below_top_clamp=cz['top'] - lims['highest'])
        rows[base] = dict(windows_z=windows, limits=r['detail'], room_mm=room[base])
    negative = dict(zip(OPTION_BASES, got))['clamp'][0]['negative']
    WALL_ROOM[variant] = {k: max(r[k] for r in room.values()) for k in next(iter(room.values()))}
    return dict(family=WALL_FAMILIES[variant], clamp_rows_z=cz, rows=rows, worst_room_over_bases_mm=WALL_ROOM[variant],
                negative_variants=negative, **full_steps(got),
                method='As allowed_heights_against_frame, on the five rods held by wall clamps (support, slim front, '
                       'cover, bolts, wall screw; cap on top; for the rail the rail pieces of each row instead of the '
                       'supports) instead of the hidden supports. Room = wall clamp centre to hook centre at the limit; '
                       'the hook-clamp clearance at that limit is what to keep free.')


HOOK_ROOM_CHECKS = {'wall-band': 'hook_room_next_to_band_wall_clamps',
                    'wall-rail': 'hook_room_next_to_rail_clamps'}


def rail_windows_vs_band():
    """Whether the rail's hook windows differ from the band clamp's (option B), base by base."""
    rail, band = WALL_WINDOWS['wall-rail'], WALL_WINDOWS['wall-band']
    diff = {b: dict(rail=rail[b], band=band[b]) for b in OPTION_BASES if rail[b] != band[b]}
    return dict(same_as_band_clamp=not diff, differences=diff,
                note='The rail is the band support at every rod; its web (14 tall, 6 deep, between the rods) sits at '
                     'the row heights, where no hook window reaches.')


SPACING = {}


def spacing_rows(lower_base, upper_bases):
    """same_dowel_spacing's bisection rows for two hooks on hook clamps."""
    rows = {}
    for lower, upper in itertools.product([(lower_base, head_for(lower_base))],
                                          ((base, head_for(base)) for base in upper_bases)):
        def pred(d, lower=lower, upper=upper):
            accs = [Accessory('lower', 2, 400.0, *lower), Accessory('upper', 2, 400.0 + d, *upper)]
            return verdict(accs, 'spines', frame=False, with_paths=False)
        g, b = bisect(pred, 250.0, 50.0)
        g = math.ceil(g * 2) / 2
        accs = [Accessory('lower', 2, 400.0, *lower), Accessory('upper', 2, 400.0 + g - 1, *upper)]
        fails = failures(accs, 'spines', frame=False, with_paths=False)[1]
        why = sorted({f'{what} ({name}) vs {obstacle}' for kind, name, what, obstacle, _ in fails if kind == 'envelope'})
        lo, up = Accessory('lower', 2, 400.0, *lower), Accessory('upper', 2, 400.0 + g, *upper)
        gap = min(Part.makeCylinder(r, z1 - z0, V(up.x0, up.y0 + up.lock_y, up.h + z0)).distToShape(lo.compound)[0]
                  for r, z0, z1 in ((2.85, -102, -19), (1.5, -102, -22), (7.0, -102, -52)))
        rows[f'{"+".join(lower)} below {"+".join(upper)}'] = dict(min_centre_spacing_mm=g, blocked_1mm_closer_by=why,
                                                                  lock_paths_to_lower_at_limit_mm=round(gap, 3))
    return rows


def spacing_at(lower_base, spacing):
    """For two hook clamps at `spacing`: (clear, upper lock paths to the lower, mm)."""
    out = {}
    for lower, upper in itertools.product([(lower_base, head_for(lower_base))],
                                          ((base, head_for(base)) for base in OPTION_BASES)):
        accs = [Accessory('lower', 2, 400.0, *lower), Accessory('upper', 2, 400.0 + spacing, *upper)]
        ok = verdict(accs, 'spines', frame=False, with_paths=False)
        up, lo = accs[1], accs[0]
        clear = min(Part.makeCylinder(r, z1 - z0, V(up.x0, up.y0 + up.lock_y, up.h + z0)).distToShape(lo.compound)[0]
                    for r, z0, z1 in ((2.85, -102, -19), (1.5, -102, -22), (7.0, -102, -52)))
        out[f'{"+".join(lower)} below {"+".join(upper)}'] = (ok, round(clear, 3))
    return out


def missed_lock_collision():
    """Negative variant: a clamp 100 mm above a clamp. The upper's lock driver paths then run into the lower's front
    and hook (their 3-D distance to the lower is 0); the one-boolean compound shadow this check used before lost
    both solids in that slab and passed the case. The check must block it."""
    lower, upper = Accessory('lower', 2, 400.0, 'clamp', 'hook-j'), Accessory('upper', 2, 500.0, 'clamp', 'hook-j')
    ok, fails = failures([lower, upper], 'spines', frame=False, with_paths=False)
    lock = sorted({what for kind, name, what, _, _ in fails if kind == 'envelope' and name == 'upper'
                   and what.startswith('lock')})
    # The same case through the complete evaluation (every pair measured on the per-part shadows, no witness):
    # it must block it too, each lock path at 0 clearance.
    full_ok, rep = evaluate([lower, upper], 'spines', frame=False, with_paths=False)
    measured = sorted({r['envelope'] for r in rep['upper']['envelopes_blocked']
                       if r['envelope'].startswith('lock') and r['obstacle'] == 'lower' and r['clearance_mm'] == 0})
    reach = min(Part.makeCylinder(r, z1 - z0, V(upper.x0, upper.y0 + upper.lock_y, upper.h + z0)).distToShape(
        lower.compound)[0] for r, z0, z1 in ((2.85, -102, -19), (1.5, -102, -22), (7.0, -102, -52)))
    _, axis, poly, lo, hi, _ = next(e for e in upper.envelopes() if e[0] == 'lock driver slim handle Ø14')
    old = poly.distance(shadow(lower.compound, axis, lo, hi))        # the replaced method, for the record
    require(not ok and lock and reach < 1e-6, ('negative variant passed: the lock driver collision is missed',
                                               ok, fails, reach))
    require(not full_ok and measured == lock and len(lock) == 3,
            ('the per-part shadows do not block the lock driver collision', full_ok, measured, lock))
    return dict(case='clamp+hook-j 100 mm above clamp+hook-j', expected='blocked', got='blocked', blocked_by=lock,
                blocked_by_complete_evaluation=measured,
                lock_paths_to_lower_3d_mm=round(reach, 3), old_one_boolean_shadow_handle_clearance_mm=round(old, 3))


# Hook-clamp spacing and its negative variant run as independent jobs.
SPACING_JOBS = [('negative',)] + [(lower, ups) for ups in (['clamp'],) for lower in OPTION_BASES]


def spacing_job(job):
    return missed_lock_collision() if job[0] == 'negative' else spacing_rows(*job)


def same_dowel_spacing(got):
    negative = got[0][0]
    n0 = len(FULL_AGREEMENT)
    found, full_checked = {}, 0
    for rows, checked in got[1:]:
        found.update(rows)
        full_checked += checked
    order = [f'{"+".join(lo)} below {"+".join(up)}' for lo, up in itertools.product(((b, head_for(b)) for b in OPTION_BASES),
                                                                                    repeat=2)]
    rows = {k: found[k] for k in order}
    SPACING['min'] = max(r['min_centre_spacing_mm'] for r in rows.values())
    # The CAD limit is tangency: the upper lock driver's Ø14 handle envelope just touches the lower
    # accessory. In practice add both accessories' hand-placement error and room for the turning handle.
    margin = 2 * PLACEMENT_TOL + HANDLE_CLEAR
    SPACING['recommended'] = math.ceil((SPACING['min'] + margin) / 5) * 5
    at_rec, found = {}, {}
    for rows_at, checked in in_workers('spacing-at', [(lower, SPACING['recommended']) for lower in OPTION_BASES]):
        found.update(rows_at)
        full_checked += checked
    for k in order:
        ok, clear = found[k]
        require(ok and clear >= margin - 0.01, (k, 'recommended spacing margin', clear))
        at_rec[k] = dict(upper_service_paths_to_lower_mm=clear)
    for a in LAYOUT_ACCS:
        for b in LAYOUT_ACCS:
            if a is not b and a.i == b.i:
                require(abs(a.h - b.h) >= SPACING['recommended'], (a.name, b.name, 'too close on one dowel'))
    extra = dict(full_cross_checked_steps=full_checked + len(FULL_AGREEMENT) - n0) if FULL else {}
    return dict(rows=rows, rule_mm=SPACING['min'], cad_limit='tangency: 0 mm between the upper Ø14 driver-handle '
                'envelope and the lower accessory', recommended_mm=SPACING['recommended'], **extra,
                recommended_derivation=dict(cad_limit_mm=SPACING['min'], hand_placement_tolerance_each_mm=PLACEMENT_TOL,
                                            handle_and_finger_clearance_mm=HANDLE_CLEAR, margin_mm=margin,
                                            rounded_up_to='5 mm'),
                measured_at_recommended=at_rec, negative_variant=negative,
                method='Two accessories on one dowel, bisection (0.25 mm) on their centre distance; mounted solids '
                       'plus every service envelope of each against the other. The recommended spacing is then '
                       'checked to leave the full margin between the upper service paths and the lower accessory.')


STAGGER = {}


def same_height_cases():
    # Since 2026-10-29 one clamp (the round M4): the triple is three of it.
    bases = ('clamp', 'clamp', 'clamp')
    return {' | '.join(bases): bases}


def same_height_rows(labels):
    """same_height_neighbours' rows (and whether all pass) for some of its cases."""
    rows, ok, cases = {}, True, same_height_cases()
    for label in labels:
        bases = cases[label]
        for variant in VARIANTS:
            accs = [Accessory(f'dowel {i + 1}', i, 400.0, base, head_for(base)) for i,base in zip((1,2,3),bases)]
            c_ok, rep = evaluate(accs, variant)
            ok &= c_ok
            rows[f'{variant}: {label}'] = {k: dict(pass_=r['pass'],
                                                  rear_saddle_lateral_offset_mm=r['rear_saddle_path']['lateral_offset_mm'],
                                                  rear_saddle_clear_offsets_mm=r['rear_saddle_path']
                                                  ['clear_offsets_this_side_mm'],
                                                  rear_saddle_min_clearance_mm=r['rear_saddle_path']['min_clearance_mm'],
                                                  saddle_to_neighbour_mm=r['rear_saddle_path']['min_clearance_by_class']
                                                  .get('accessory', {}).get('clearance_mm'),
                                                  lock_tool=min((v['clearance_mm'] for e, v in r['envelope_min_clearance']
                                                                 .items() if e.startswith('lock')), default=None),
                                                  interference=r['interference'], blocked=r['envelopes_blocked'])
                                           for k, r in rep.items()}
    return rows, ok


def same_height_jobs():
    """Jobs of two cases; the memo is shared within each (neighbour shadows recur)."""
    labels = list(same_height_cases())
    return [labels[k:k + 2] for k in range(0, len(labels), 2)]


def same_height_neighbours(got):
    """Three clamps at one height on adjacent dowels (2, 3, 4): the round M4 clamp, the only clamp since 2026-10-29."""
    cases = same_height_cases()
    require(len(cases)==1,'expected the one clamp triple')
    rows, ok = {}, True
    for (case_rows, case_ok), _ in got:
        rows.update(case_rows)
        ok &= case_ok
    if ok:
        STAGGER['min'] = 0.0
    else:
        def pred(dz):
            for bases in cases.values():
                accs=[Accessory(str(i),i,400.+(dz if i!=2 else 0),base,head_for(base))
                      for i,base in zip((1,2,3),bases)]
                if not all(verdict(accs,v) for v in VARIANTS): return False
            return True
        STAGGER['min'] = math.ceil(bisect(pred, 120.0, 0.0)[0] * 2) / 2
    # passage geometry for the record: rod surface to the neighbour drum
    gap = P.PITCH - 23.0 - P.DOWEL_R
    middle = rows['spines: clamp | clamp | clamp']['dowel 3']
    every = [r for case in rows.values() for r in case.values()]
    return dict(cases_checked=len(rows), mount_triples=sorted(cases), frames=list(VARIANTS),
                all_tested_triples_pass=ok and len(rows) == len(cases) * len(VARIANTS),
                min_rear_saddle_clearance_mm=min(r['rear_saddle_min_clearance_mm'] for r in every),
                min_saddle_to_neighbour_mm=min(r['saddle_to_neighbour_mm'] for r in every
                                               if r['saddle_to_neighbour_mm'] is not None),
                cases=rows, minimum_vertical_stagger_mm=STAGGER['min'], passage_width_mm=gap, saddle_width_mm=46.0,
                note='With both neighbours mounted at the same height, the rear saddle enters between its rod and '
                     f'a neighbour drum ({gap:.0f} mm wide for the 46 mm saddle), '
                     f'{abs(middle["rear_saddle_lateral_offset_mm"])} mm off its own axis (clear from '
                     f'{abs(middle["rear_saddle_clear_offsets_mm"][0])} to {abs(middle["rear_saddle_clear_offsets_mm"][1])}'
                     ' mm), then moves back, sideways and forward as usual. Lock, bolt and hook paths stay on their '
                     'own dowel.')


# ------------------------------------------------------------------ the lock tool of the shopping list
# The Wera 950 SPKL 2.5 mm L-key of the shopping list: a 112 mm long arm with the ball end and a 19 mm short arm (product
# page). Used as the README says: the SHORT arm up in the lock screw's socket, the long arm level under the hook, turned
# in 60° strokes (a hex re-engages every 60°) centred straight out into the room, held near its end. The envelopes of
# Accessory.envelopes() (80 mm of straight access, Ø14 handle) still set the published windows; this check shows the
# key fits at every one of those limits. Negatives: the long ball-end arm up in the screw, straight down, runs into the
# middle wall clamp's cover at the B and C room limits (band and rail) and into the lower hook at the one-rod spacing limit and the
# recommended spacing (asserted on the shaft itself); at A's lowest height it passes in front of the bottom cap
# (recorded, not claimed).
LKEY_LONG, LKEY_SHORT, LKEY_D = 112.0, 19.0, 3.0      # mm; Ø3 covers the 2.5 hex across its corners (2.89)
LKEY_SOCKET = 1.3                                      # ISO 4762 M3 socket depth (t min): the short arm's tip this far in
LKEY_STROKE = 60.0                                     # deg, centred on +y
LKEY_HAND = (60.0, 20.0)                               # the hand: from 60 mm out to 10 mm past the end, ±20 mm in z


def lkey_solids(acc, long_arm_in_screw=False):
    """The L-key's swept solids for `acc` (label, shape), global: the screw head's socket face is 22 mm under the
    accessory centre (head under the 5 mm web at z -19, 3 mm high)."""
    x, y, h = acc.x0, acc.y0 + acc.lock_y, acc.h
    tip = h - 22.0 + LKEY_SOCKET

    def sector(r0, r1, z0, z1):
        sh = Part.makeCylinder(r1, z1 - z0, V(x, y, z0), V(0, 0, 1), LKEY_STROKE)
        if r0 > 0:
            sh = sh.cut(Part.makeCylinder(r0, z1 - z0 + 2, V(x, y, z0 - 1)))
        sh.rotate(V(x, y, z0), V(0, 0, 1), 90 - LKEY_STROKE / 2)      # centred on +y, straight out into the room
        return sh
    if long_arm_in_screw:   # the wrong use: the long arm straight down, the short arm turning in the same 60° stroke
        bottom = tip - LKEY_LONG
        return [('long arm, straight down', Part.makeCylinder(LKEY_D / 2, LKEY_LONG, V(x, y, bottom))),
                ('short arm, 60° stroke', sector(0.0, LKEY_SHORT, bottom - LKEY_D, bottom))]
    top = tip - LKEY_SHORT                             # the long arm's top surface
    return [('short arm, in the screw', Part.makeCylinder(LKEY_D / 2, tip - top + LKEY_D, V(x, y, top - LKEY_D))),
            ('long arm, 60° stroke', sector(0.0, LKEY_LONG, top - LKEY_D, top)),
            ('hand', sector(LKEY_HAND[0], LKEY_LONG + 10, top - LKEY_D / 2 - LKEY_HAND[1],
                            top - LKEY_D / 2 + LKEY_HAND[1]))]


def box_gap(a, b):
    """Distance between two boxes: a lower bound on the distance between what they contain."""
    return math.dist((0, 0, 0), [max(0.0, a0 - b1, b0 - a1) for a0, a1, b0, b1 in
                                 ((a.XMin, a.XMax, b.XMin, b.XMax), (a.YMin, a.YMax, b.YMin, b.YMax),
                                  (a.ZMin, a.ZMax, b.ZMin, b.ZMax))])


def key_vs(keys, obs):
    """Exact interference of the key's solids with obstacles (name, shape or a function giving it, box), wherever the
    boxes meet; and, for the record, the smallest box gap to the rest (a lower bound on their clearance)."""
    hits, nearest = [], (math.inf, None)
    for label, key in keys:
        kb = key.BoundBox
        for name, shape, bb in obs:
            if kb.intersect(bb):
                common = key.common(shape() if callable(shape) else shape)
                vol = common.Volume if not common.isNull() else 0.0
                if vol > EPS:
                    hits.append(dict(key=label, obstacle=name, volume_mm3=round(vol, 3)))
                gap = 0.0
            else:
                gap = box_gap(kb, bb)
            if gap < nearest[0]:
                nearest = (gap, f'{label} vs {name}')
    return hits, nearest


def lkey_own(base, head, long_arm_in_screw=False):
    """The key against the accessory's own parts (its lock screw excepted: the key sits in its socket). The same
    relative geometry at every height and dowel, so measured once per head on the hook clamp."""
    def measure():
        acc = Accessory('own', 2, 0.0, base, head)
        obs = [(f'own {c}', acc.solid(c), acc.part_bb(c)) for c in acc.codes if c != 'lock-bolt']
        return key_vs(lkey_solids(acc, long_arm_in_screw), obs)
    return memo(('lkey-own', base, head, long_arm_in_screw), measure)


def lkey_hits(acc, variant, others=(), frame=True, long_arm_in_screw=False):
    """The key against the frame, the other accessories and (lkey_own) the accessory's own parts."""
    obs = [(ob.name, ob.shape, ob.bb) for ob in (FRAME_OBS[variant] if frame else [])]
    obs += [(f'{o.name}/{c}', (lambda o=o, c=c: o.solid(c)), o.part_bb(c)) for o in others if o is not acc
            for c in o.codes]
    hits, nearest = key_vs(lkey_solids(acc, long_arm_in_screw), obs)
    own_hits, own_near = lkey_own(acc.base, acc.head, long_arm_in_screw)
    return hits + own_hits, min(nearest, own_near, key=lambda q: q[0])


def lock_key_fits_published_limits(deep=False, shape=None):
    def head(base):
        return new_head(shape, base) if shape else head_for(base) + ('-deep' if deep else '')
    rows, worst = {}, (math.inf, None)

    def note(case, hits, nearest):
        nonlocal worst
        require(not hits, (case, 'the L-key hits', hits))
        if nearest[0] < worst[0]:
            worst = (nearest[0], f'{case}: {nearest[1]}')
        return None if nearest[1] is None else round(nearest[0], 2)
    for variant, windows in [('spines', WINDOWS)] + [(v, WALL_WINDOWS[v]) for v in WALL_FAMILIES]:
        for base in OPTION_BASES:
            (lo0, lo1), (up0, up1) = windows[base]
            for h in (lo0, lo1, up0, up1):
                for i in (0, 2, 4):
                    acc = Accessory('probe', i, h, base, head(base))
                    case = f'{variant}/{base}/z {h:g}/dowel {i + 1}'
                    rows[case] = note(case, *lkey_hits(acc, variant))
    for lower, upper in itertools.product(OPTION_BASES, repeat=2):           # one rod, at the CAD spacing limit
        accs = [Accessory('lower', 2, 400.0, lower, head(lower)),
                Accessory('upper', 2, 400.0 + SPACING['min'], upper, head(upper))]
        case = f'one rod/{upper} {SPACING["min"]:g} mm above {lower}'
        rows[case] = note(case, *lkey_hits(accs[1], 'spines', accs, frame=False))
    for label, bases in same_height_cases().items():                        # neighbours at the same height
        accs = [Accessory(f'dowel {i + 1}', i, 400.0, b, head(b)) for i, b in zip((1, 2, 3), bases)]
        case = f'same height/{label}'
        rows[case] = note(case, *lkey_hits(accs[1], 'spines', accs))
    # Negatives: the long ball-end arm up in the screw, straight down. Each must be blocked by the LONG SHAFT itself
    # running into the named part, not by the short arm's stroke at its end.
    negative = {}

    def shaft_blocked(case, acc, variant, others, frame, part):
        hits, _ = lkey_hits(acc, variant, others, frame=frame, long_arm_in_screw=True)
        shaft = {h_['obstacle']: h_['volume_mm3'] for h_ in hits if h_['key'] == 'long arm, straight down'}
        negative[case] = dict(expected=f'the long shaft runs into {part}', got=('blocked' if part in shaft else 'clear'),
                              shaft_hits_mm3=shaft, stroke_hits=sorted({h_['obstacle'] for h_ in hits
                                                                        if h_['key'] != 'long arm, straight down'}))
        require(part in shaft, (case, 'the long shaft straight down does not run into', part, hits))
    for variant in WALL_FAMILIES:                     # B and C: the room above a wall clamp
        h = WALL_WINDOWS[variant]['clamp'][1][0]
        shaft_blocked(f'{variant}: round clamp at z {h:g}, {h - P.Z_MIDDLE:g} mm above the middle wall clamp',
                      Accessory('probe', 2, h, 'clamp', head('clamp')), variant, (), True,
                      f'{variant}_cover_middle_3')
    for spacing in (SPACING['min'], SPACING['recommended']):         # one rod, any wall mount: the spacing limit and
        lower = Accessory('lower', 2, 400.0, 'clamp', head('clamp'))   # the recommended spacing
        upper = Accessory('upper', 2, 400.0 + spacing, 'clamp', head('clamp'))
        shaft_blocked(f'one rod: round clamp {spacing:g} mm above another', upper, 'spines', (lower, upper), False,
                      'lower/'+head('clamp'))
    where_deep = {}
    if deep:
        # Where the deep negatives' shaft hits: under the lock, i.e. the tongue and plate the deep hook shares with its
        # parent, not the 10 mm extension. Measured: the shaft's overlap with (deep hook - parent hook).
        for base in ('clamp',):
            lower = Accessory('lower', 2, 400.0, base, head(base))
            upper = Accessory('upper', 2, 400.0 + SPACING['recommended'], base, head(base))
            shaft = next(k for lbl, k in lkey_solids(upper, True) if lbl == 'long arm, straight down')
            extension = lower.solid(head(base)).cut(placed(ACC[head_for(base)], lower.i, lower.h))
            ext = shaft.common(extension)
            hit_ext = ext.Volume if not ext.isNull() else 0.0
            where_deep[head(base)] = dict(
                shaft_into_the_10mm_extension_mm3=round(hit_ext, 3),
                note='the straight-down shaft runs into the lower hook\'s tongue and plate (under its lock), which the '
                     'deep hook shares with its parent; these negatives do not test the extension')
    # A's lowest window edge is set by the 80 mm straight access against the bottom cap; the straight-down key passes
    # there (in front of the cap). Recorded, not gated: nothing is claimed for it.
    h = WINDOWS['clamp'][0][0]
    hits, _ = lkey_hits(Accessory('probe', 2, h, 'clamp', head('clamp')), 'spines', long_arm_in_screw=True)
    not_blocked = dict(case=f'A: round clamp at its lowest height, z {h:g}', straight_down_key_hits=sorted(
        {f"{h_['key']} vs {h_['obstacle']}" for h_ in hits}), note='not a negative: no obstruction is claimed here')
    return dict(tool=f'Wera 950 SPKL 2.5 mm L-key: long arm {LKEY_LONG:g} mm, short arm {LKEY_SHORT:g} mm',
                use='short arm in the screw (tip 1.3 mm in the socket), long arm level under the hook, 60° strokes '
                    'centred straight out into the room, held 60 mm out to 10 mm past its end (±20 mm)',
                cases=len(rows), all_clear=True, nearest_box_gap_mm=round(worst[0], 2), nearest_case=worst[1],
                nearest_box_gap_by_case=rows, negative_long_arm_straight_down=negative,
                **(dict(deep_negatives_hit_the_shared_tongue_and_plate=where_deep) if deep else {}),
                long_arm_straight_down_at_a_lowest=not_blocked,
                method='Exact solids: the short arm (Ø3), the long arm swept through its stroke (a 60° sector, 3 mm '
                       'thick) and the hand zone, against the frame, the other accessories and the hook\'s own parts '
                       '(a boolean wherever the boxes meet; the smallest box gap to the rest is recorded as a lower bound '
                       'on the clearance), '
                       'at every published window limit of A, B and C (dowels 1, 3, 5), at the one-rod spacing limit '
                       f'(all {len(OPTION_BASES) ** 2} pairs) and with neighbours at the same height '
                       f'({len(same_height_cases())} triple). Negatives: the long arm '
                       'straight down (its short arm in the same 60° stroke) must run into the named part with the '
                       'shaft itself.')


CAP_SERVICE = math.ceil(-P.CUFF_MOUTH_Z) + 4      # axial travel that releases a cap, plus 4 mm: 35 mm


def cuff_service_group(job):
    """A job of cuff_service(): each end cap's axial service path (CAP_SERVICE), then 60 mm out, against one group of
    accessories: ['layout'], test hooks on hook clamps at the top and bottom height limits on every dowel
    (['tests', base, windows]), or ['negatives']. The exact minimum of a union is the minimum of its groups' minima."""
    def envelopes(variant):
        out = []
        for name, (cls, s) in FRAME[variant].items():
            if cls != 'cuff':
                continue
            bb = s.BoundBox
            up = 1.0 if bb.ZMin > 750 else -1.0
            lo, hi = (bb.ZMin, bb.ZMax + CAP_SERVICE) if up > 0 else (bb.ZMin - CAP_SERVICE, bb.ZMax)
            out.append((name, f'axial {CAP_SERVICE} mm', 'z', shadow(s, 'z', bb.ZMin - 1, bb.ZMax + 1), lo, hi))
            freed = s.copy()
            freed.translate(V(0, 0, up * (-P.CUFF_MOUTH_Z + 0.5)))
            fb = freed.BoundBox
            out.append((name, 'then 60 mm out', 'y', shadow(freed, 'y', fb.YMin - 1, fb.YMax + 1), fb.YMin, fb.YMax + 60))
        return out

    tests = []
    if job[0] == 'tests':
        base, windows = job[1], job[2]
        lo, hi = windows[0][0], windows[1][1]
        for i in range(5):
            for head in (head_for(base),head_for(base)+'-deep'):
                tests.append(Accessory(f'{base}-{head}-limit-low-d{i + 1}', i, lo, base, head))
                tests.append(Accessory(f'{base}-{head}-limit-high-d{i + 1}', i, hi, base, head))
    def box_gap(a, b):
        return math.dist((0, 0, 0), [max(0.0, a0 - b1, b0 - a1) for a0, a1, b0, b1 in
                                     ((a.XMin, a.XMax, b.XMin, b.XMax), (a.YMin, a.YMax, b.YMin, b.YMax),
                                      (a.ZMin, a.ZMax, b.ZMin, b.ZMax))])

    def paths_clear(variant, env, accs):
        """The gate: no accessory reaches a cap's service path. The minimum is found exactly, measuring pairs in order
        of a lower bound until the next bound cannot beat the minimum so far; every pair left unmeasured has a positive
        bound, so it is clear (the require holds for it)."""
        pairs = []
        for cuff, label, axis, poly, lo, hi in env:
            for acc in accs:
                if not bbox_hits(acc.bbox, axis, poly, lo, hi, pad=40):
                    continue
                pairs.append((shadow_bound(poly, axis, lo, hi, acc.obstacle), cuff, label, axis, poly, lo, hi, acc))
        best = math.inf
        for lb, cuff, label, axis, poly, lo, hi, acc in sorted(pairs, key=lambda q: q[0]):
            if lb > 0 and lb >= best:
                break
            sh = shadow_of(acc.obstacle, axis, lo, hi)
            if sh is None:
                continue
            d = poly.distance(sh)
            bound_holds(lb, d, (cuff, label, acc.name))
            require(d > 0, (variant, cuff, label, acc.name, 'cuff service path blocked'))
            best = min(best, d)
        return best

    if job[0] == 'negatives':
        return cuff_negatives(envelopes('spines'), paths_clear)
    rows = {}
    for variant in VARIANTS:
        env = envelopes(variant)
        for group, accs in ((('layout', LAYOUT_ACCS),) if job[0] == 'layout' else (('height-limit tests', tests),)):
            best = paths_clear(variant, env, accs)
            # nearest accessory to any cuff path, measured in 3-D for the record
            # Bound individual parts first. Standard/deep heads share every clamp
            # and hardware part; measure those once instead of repeatedly
            # asking OCC for distances of their complete compounds.
            pairs = sorted(((box_gap(acc.part_bb(code), FRAME_OBS_BY_NAME[variant][c].bb), c, acc, code)
                            for c in FRAME[variant] if FRAME[variant][c][0] == 'cuff' for acc in accs
                            if abs(acc.x0 - FRAME[variant][c][1].BoundBox.Center.x) < 1
                            for code in acc.codes), key=lambda q: q[0])
            nearest = math.inf
            for gap, c, acc, code in pairs:
                if gap >= nearest:
                    break
                d = memo(('cuff-distance',variant,c,acc.part_key(code)),
                         lambda:acc.solid(code).distToShape(FRAME[variant][c][1])[0])
                bound_holds(gap, d, (c, acc.name, code, '3-D box gap'))
                nearest = min(nearest, d)
            rows[f'{variant}/{group}'] = dict(min_2d_clearance_to_cuff_paths_mm=None if best == math.inf else round(best, 2),
                                              nearest_accessory_to_a_seated_cuff_mm=round(nearest, 2))
    return rows


def cuff_negatives(env, paths_clear):
    """Negatives through the same gate: a deep hook placed in the lower cap's service path (at the height of its
    outward step) must fail paths_clear."""
    negatives = {}
    cuff, label, axis, poly, lo, hi = next(row for row in env if row[1] == 'then 60 mm out'
                                           and FRAME['spines'][row[0]][1].BoundBox.Center.x == P.DOWEL_X[2]
                                           and FRAME['spines'][row[0]][1].BoundBox.Center.z < 750)
    z = poly.centroid.y
    for base in ('clamp',):
        head = head_for(base) + '-deep'
        try:
            paths_clear('spines', env, [Accessory('blocked cap', 2, z, base, head)])
            caught = None
        except AssertionError as exc:
            caught = str(exc)
        require(caught and 'cuff service path blocked' in caught, (head, 'the cap path gate passed a blocked cap'))
        negatives[head] = dict(case=f'{head} on {base} at z {z:.1f}, in the lower cap\'s service path (dowel 3)',
                               expected='the cap path gate fails', got='fails', message=caught[:200])
    return negatives


def cuff_service_jobs():
    return [['tests', base, WINDOWS[base]] for base in OPTION_BASES] + [['layout'], ['negatives']]


def cuff_service(got):
    """Each end cap's axial service path, then 60 mm out, against every accessory: the layout plus test accessories at
    the top and bottom height limits on every dowel (cuff_service_group: the groups' minima combined)."""
    rows, negatives = {}, got[-1][0]
    by_group = [result for result, _ in got[:-1]]
    for variant in VARIANTS:
        layout = by_group[-1][f'{variant}/layout']
        tests = [r[f'{variant}/height-limit tests'] for r in by_group[:-1]]
        rows[f'{variant}/layout'] = layout
        best = [t['min_2d_clearance_to_cuff_paths_mm'] for t in tests if t['min_2d_clearance_to_cuff_paths_mm'] is not None]
        rows[f'{variant}/height-limit tests'] = dict(
            min_2d_clearance_to_cuff_paths_mm=min(best) if best else None,
            nearest_accessory_to_a_seated_cuff_mm=min(t['nearest_accessory_to_a_seated_cuff_mm'] for t in tests))
    return dict(rows=rows, cuff_paths=10, negative_deep_heads=negatives,
                path=f'Frame check.py: {-P.CUFF_MOUTH_Z:g} mm of axial travel releases a cap; README reserves '
                     f'{CAP_SERVICE} mm beyond each cap. Modelled as the cap\'s exact plan projection swept '
                     f'{CAP_SERVICE} mm axially outward, then its side '
                     'projection swept 60 mm into the room after release.',
                test_accessories='Integral hook on the hook clamp at the lowest and highest allowed heights, every dowel',
                result='No accessory reaches a cuff service path; the end bands, not the cuffs, set the limits.')


def options_rows(mount):
    """A job of options_arrangement(): the options board's hook-clamp arrangement, (rows, all clear)."""
    rows, ok, head = {}, True, head_for(mount)
    accs = [Accessory(n, i, h, mount, head) for n, i, h, _ in OPTIONS_LAYOUT]
    for variant in VARIANTS:
        v_ok, rep = evaluate(accs, variant)
        ok &= v_ok
        rows[f'{variant}/{mount}/{head}'] = {k: dict(pass_=r['pass'], interference=r['interference'],
                                             blocked=r['envelopes_blocked'],
                                             rear_saddle_min_clearance_mm=r.get('rear_saddle_path', {}).get('min_clearance_mm'))
                                     for k, r in rep.items()}
    return rows, ok


def options_arrangement(got):
    rows, ok = {}, True
    for mount, ((base_rows, base_ok), _) in zip(OPTION_BASES, got):
        for n, i, h, _ in OPTIONS_LAYOUT:
            require(any(lo <= h <= hi for lo, hi in WINDOWS[mount]), (n, mount, 'outside the allowed heights'))
        rows.update(base_rows)
        ok &= base_ok
    require(ok, rows)
    return dict(arrangement=[dict(name=n, dowel=i + 1, z=h) for n, i, h, _ in OPTIONS_LAYOUT], bases=list(OPTION_BASES),
                cases=rows)


def bom():
    counts={code:0 for code in manifest['parts'] if not code.startswith('fit-coupon')}
    hardware={}
    for acc in LAYOUT_ACCS:
        for code in acc.codes:
            if code in counts:
                counts[code]+=1
            else:
                label=manifest['hardware'][code]['label']
                hardware[label]=hardware.get(label,0)+1
    frame={code:r['quantity'] for code,r in model['printable_parts'].items()
           if r['variant']=='default' and r['group']=='frame'}
    return dict(layout_counts={base:sum(a.base==base for a in LAYOUT_ACCS) for base in OPTION_BASES},
                accessory_sets=len(LAYOUT_ACCS),printed=dict(frame=frame,accessories=counts),
                calibration=dict(part='fit-coupon-2',print_jobs=1,independent_specimens=manifest['parts']['fit-coupon-2']['solids'],preserved_original='fit-coupon'),
                hardware_accessories=hardware)


def extents():
    """Measured overall size of the frame alone and of the wall as laid out (for captions)."""
    frame = Part.makeCompound([s for cls, s in FRAME['spines'].values()]).optimalBoundingBox()
    both = Part.makeCompound([s for cls, s in FRAME['spines'].values()] +
                             [acc.compound for acc in LAYOUT_ACCS]).optimalBoundingBox()
    r = lambda v: round(v, 1)  # noqa: E731
    return dict(frame_x=[r(frame.XMin), r(frame.XMax)], frame_width_mm=r(frame.XLength),
                frame_z=[r(frame.ZMin), r(frame.ZMax)], frame_height_mm=r(frame.ZLength),
                frame_depth_mm=r(frame.YMax), layout_x=[r(both.XMin), r(both.XMax)],
                layout_width_mm=r(both.XLength), layout_depth_mm=r(both.YMax),
                note='Spine frame; the end accessories overhang the cuffs, and depth is measured from the wall.')


def export_layout():
    OUT.mkdir(parents=True, exist_ok=True)
    comp = Part.makeCompound([s for acc in LAYOUT_ACCS for s in acc.solids.values()])
    SE.write_step(OUT / 'accessories-layout.step', comp.exportStep, normalize=lambda b: ('\n'.join(line.rstrip() for line in b.decode().splitlines()) + '\n').encode())   # same geometry: the file stays
    return dict(step='cad/integration/accessories-layout.step', solids=len(comp.Solids))


def deep_mount_limits(job):
    """Confirm existing published limits on the actual deep solids, without
    repeating the bisection. Both sides of every boundary are checked. One job: the hook clamp on one frame."""
    variant, base, bands = job
    head=head_for(base)+'-deep'
    rows=[]
    limits=[(bands[0][0],-1),(bands[0][1],1),(bands[1][0],-1),(bands[1][1],1)]
    for h, beyond in limits:
        for i in (0,2,4):
            require(verdict([Accessory('deep',i,h,base,head)],variant),
                    (head,base,variant,h,i,'deep limit blocked'))
        require(not verdict([Accessory('deep',2,h+beyond,base,head)],variant),
                (head,base,variant,h,'negative 1 mm beyond passed'))
        rows.append(dict(frame=variant,z=h,dowels=[1,3,5],negative_1mm_beyond=True))
    return rows


def deep_limit_jobs():
    return [(v, b, WINDOWS[b] if v == 'spines' else WALL_WINDOWS[v][b]) for b in OPTION_BASES
            for v in ('spines', *WALL_FAMILIES)]


def deep_published_limits(got):
    rows = {}
    for (variant, base, _), (limits, _) in zip(deep_limit_jobs(), got):
        rows.setdefault(base, dict(head=head_for(base) + '-deep', base=base, limits=[]))['limits'] += limits
    return dict(rows=list(rows.values()),
                scope='Mounted parts, every service envelope including lift/out, and rear-saddle insertion; '
                      'all three frames, the hook clamp, the deep head; 1 mm beyond every limit rejected')


def deep_spacing_cases(job):
    lower_base, spacing, recommended = job
    rows=[]
    for upper_base in OPTION_BASES:
        # Covers standard/deep mixtures as well as both deep, on hook clamps.
        for low_deep,up_deep in ((True,True),(True,False),(False,True)):
            low_head=head_for(lower_base)+('-deep' if low_deep else '')
            up_head=head_for(upper_base)+('-deep' if up_deep else '')
            lower=Accessory('lower',2,400,lower_base,low_head)
            for gap in (spacing,recommended):
                upper=Accessory('upper',2,400+gap,upper_base,up_head)
                require(verdict([lower,upper],'spines',frame=False),
                        (low_head,up_head,lower_base,upper_base,gap,'spacing blocked'))
            upper=Accessory('upper',2,400+spacing-1,upper_base,up_head)
            require(not verdict([lower,upper],'spines',frame=False),
                    (low_head,up_head,'negative 1 mm closer passed'))
            rows.append(dict(lower=low_head,upper=up_head,upper_base=upper_base,
                             clear_mm=[spacing,recommended],negative_1mm_closer=True))
    return dict(lower_base=lower_base,rows=rows)


def deep_spacing_jobs():
    return [(b,SPACING['min'],SPACING['recommended']) for b in OPTION_BASES]


def deep_spacing(got):
    return dict(rows=[rows for rows,_ in got])


def deep_groups():
    groups={'layout':[(n,i,h,b,head+'-deep') for n,i,h,b,head in LAYOUT]}
    for base in OPTION_BASES:
        groups['options/'+base]=[(n,i,h,base,head_for(base)+'-deep') for n,i,h,_ in OPTIONS_LAYOUT]
    for label,bases in same_height_cases().items():
        for mixed in (False,True):
            groups[f'neighbours/{label}/mixed={mixed}']=[
                (str(i),i,400,b,head_for(b)+('-deep' if not mixed or i==2 else ''))
                for i,b in zip((1,2,3),bases)]
    return groups


def deep_arrangement_cases(labels):
    """A job of deep_arrangements(): its groups clear (labels), or the overlap negative for a base ('negative', base)."""
    if labels[0] == 'negative':
        base = labels[1]
        head=head_for(base)+'-deep'
        # Deliberately overlap two heads on the same rod: mounted interference
        # must fail independently of the service paths.
        accs=[Accessory('one',2,400,base,head),Accessory('two',2,405,base,head)]
        hits=mounted_rows(accs[0],'spines',[accs[1]],frame=False)
        require(any(r['part']==head for r in hits),(head,'overlap negative missed the deep head'))
        return {head: dict(rejected=True,head_collisions=[r for r in hits if r['part']==head])}
    groups = deep_groups()
    for label in labels:
        require(verdict([Accessory(*row) for row in groups[label]],'spines'),(label,'deep arrangement blocked'))
    return labels


def deep_arrangement_jobs():
    """Up to seven jobs of the groups, dealt round-robin (the layout and options groups are the heavy ones), and the
    overlap negative."""
    labels = list(deep_groups())
    return [labels[k::7] for k in range(min(7, len(labels)))] + [['negative', b] for b in ('clamp',)]


def deep_arrangements(got):
    checked, negatives = [], []
    for job, (result, _) in zip(deep_arrangement_jobs(), got):
        if job[0] == 'negative':
            negatives.append(result)
        else:
            checked += result
    order = list(deep_groups())
    require(sorted(checked, key=order.index) == order, 'missing deep arrangement')
    checked, negatives = order, {k: v for n in negatives for k, v in n.items()}
    return dict(clear_groups=checked,negative_overlaps=negatives,
                scope='All mounted solids and service paths, including rear saddle, straight lock tools, '
                      '50 mm hook lift/100 mm out, covers, front halves and bolt drivers')


# ------------------------------------------------------------------ the new J hooks (hook_shapes.py)
# Horn and Soft J share hook-j's tongue, plate and lock exactly (hook_shapes_check: interface_identical_to_hook_j),
# so on any base and at any height everything but the head is hook-j's accessory, which the window, spacing and L-key
# checks clear. These checks therefore measure only the pairs that involve a new head (audit(heads=...)): the head
# itself and its lift and lift-out paths against the frame and the neighbours, and the neighbours' parts and paths
# against an accessory carrying one.
def head_limited():
    """{frame: {base: [limit keys]}}: the published limits that hook-j's own lift sets (blocked 1 mm beyond by 'hook
    50 mm lift' or 'hook lifted, 100 mm out'): there a new head must be blocked 1 mm beyond too."""
    out = {}
    for variant, name in [('spines', 'allowed_heights_against_frame')] + [(v, HOOK_ROOM_CHECKS[v]) for v in WALL_FAMILIES]:
        rows = results[name]['evidence']['rows']
        out[variant] = {b: [k for k, lim in rows[b]['limits'].items()
                            if any(r.startswith('hook ') for r in lim['blocked_1mm_beyond_by'])] for b in OPTION_BASES}
    return out


def new_limit_jobs():
    limited = head_limited()
    return [(v, shape, {b: WINDOWS[b] if v == 'spines' else WALL_WINDOWS[v][b] for b in OPTION_BASES}, limited[v])
            for shape in NEW_SHAPES for v in ('spines', *WALL_FAMILIES)]


def new_mount_limits(job):
    """A job of new_hooks_at_all_published_limits: one new shape at the hook clamp's
    published limits on one frame, clear on dowels 1, 3 and 5; where hook-j's own lift sets the limit, blocked 1 mm
    beyond."""
    variant, shape, windows, limited = job
    rows = []
    for base in OPTION_BASES:
        bands, head = windows[base], new_head(shape, base)
        for key, h, beyond in (('lowest', bands[0][0], -1), ('highest_below_middle', bands[0][1], 1),
                               ('lowest_above_middle', bands[1][0], -1), ('highest', bands[1][1], 1)):
            for i in (0, 2, 4):
                require(verdict([Accessory('new', i, h, base, head)], variant, heads={head}),
                        (head, base, variant, key, h, i, 'a new head is blocked at a published limit'))
            blocked = None
            if key in limited[base]:
                blocked = not verdict([Accessory('new', 2, h + beyond, base, head)], variant, heads={head})
                require(blocked, (head, base, variant, key, h, 'not blocked 1 mm beyond a limit its lift sets'))
            rows.append(dict(frame=variant, base=base, head=head, limit=key, z=h, clear_on_dowels=[1, 3, 5],
                             blocked_1mm_beyond=blocked))
    return rows


def new_published_limits(got):
    rows = [r for result, _ in got for r in result]
    negatives = [r for r in rows if r['blocked_1mm_beyond']]
    require(negatives, 'no new-head negative was checked')
    return dict(heads=sorted(NEW_HEADS), placements_clear=3 * len(rows), rows=rows,
                negatives_blocked_1mm_beyond=len(negatives),
                scope='Each new head (Horn 35/45, Soft J 35/45/55) at every '
                      'published limit of A, B and C, the hook clamp, on dowels 1, 3 and 5: the head and its lift '
                      'and lift-out paths against the frame. The rest of each accessory is hook-j\'s, cleared at the '
                      'same placements by the window checks. Negatives: where hook-j\'s own lift sets the limit (the '
                      'wall-clamp frames\' upper limits for the clamps), the new head 1 mm beyond is blocked.')


def new_spacing_jobs():
    return [(b, shape, SPACING['min'], SPACING['recommended']) for b in OPTION_BASES for shape in NEW_SHAPES]


def new_spacing_cases(job):
    """A job of new_hooks_same_dowel_spacing: two hook clamps and one new shape, the shape below and
    above hook-j and on both, at the CAD spacing limit and the recommended spacing."""
    lower_base, shape, spacing, recommended = job
    rows = []
    for upper_base in OPTION_BASES:
        new_low, new_up = new_head(shape, lower_base), new_head(shape, upper_base)
        for low, up in ((new_low, new_up), (new_low, head_for(upper_base)), (head_for(lower_base), new_up)):
            heads = {h for h in (low, up) if h in NEW_HEADS}
            lower = Accessory('lower', 2, 400.0, lower_base, low)
            for gap in (spacing, recommended):
                require(verdict([lower, Accessory('upper', 2, 400.0 + gap, upper_base, up)], 'spines', frame=False,
                                heads=heads), (low, up, lower_base, upper_base, gap, 'spacing blocked'))
            closer = None
            if low in NEW_HEADS:        # the limit is the upper's lock tool reaching the lower's tongue and plate
                closer = not verdict([lower, Accessory('upper', 2, 400.0 + spacing - 1, upper_base, up)], 'spines',
                                     frame=False, heads=heads)
                require(closer, (low, up, lower_base, upper_base, 'not blocked 1 mm closer'))
            rows.append(dict(lower=low, upper=up, upper_base=upper_base, clear_mm=[spacing, recommended],
                             blocked_1mm_closer=closer))
    overlap = {}
    if lower_base == 'clamp':       # two new heads overlapping on one rod must be rejected
        head = new_head(shape, lower_base)
        one, two = Accessory('one', 2, 400.0, lower_base, head), Accessory('two', 2, 405.0, lower_base, head)
        ok, fails = audit([one, two], 'spines', frame=False, first=True, heads={head})   # pairs with a new head only
        require(not ok, (head, 'two heads 5 mm apart are not rejected'))
        overlap[head] = dict(rejected=True, first_failure=' / '.join(str(x) for x in fails[0] if x))
    return dict(lower_base=lower_base, rows=rows, overlap_negatives=overlap)


def new_spacing(got):
    rows = [r for result, _ in got for r in result['rows']]
    overlap = {k: v for result, _ in got for k, v in result['overlap_negatives'].items()}
    require(len(overlap) == len(NEW_SHAPES), 'missing overlap negatives')
    return dict(rule_mm=SPACING['min'], recommended_mm=SPACING['recommended'], cases=len(rows), rows=rows,
                negatives_blocked_1mm_closer=sum(1 for r in rows if r['blocked_1mm_closer']),
                overlap_negatives=overlap,
                scope='Two accessories on hook clamps on one rod, each new head below and above hook-j '
                      'and on both, at the CAD spacing limit and the recommended spacing: the pairs that involve a new '
                      'head (its part and its lift paths; the neighbour\'s parts and service paths against it). '
                      'Negatives: 1 mm closer than the limit is blocked wherever the lower carries a new head; two new '
                      'heads 5 mm apart on one rod are rejected for the head itself.')


def new_lkey_job(job):
    """A job of new_hooks_lock_l_key_at_published_limits: lock_key_fits_published_limits for one new shape."""
    shape, windows, wall_windows, spacing = job
    WINDOWS.update(windows)
    WALL_WINDOWS.update(wall_windows)
    SPACING.update(spacing)
    return lock_key_fits_published_limits(shape=shape)


def new_lkey(got):
    out = {shape: result for shape, (result, _) in zip(NEW_SHAPES, got)}
    return dict(shapes=out, cases=sum(r['cases'] for r in out.values()), all_clear=True,
                nearest_box_gap_mm=min(r['nearest_box_gap_mm'] for r in out.values()),
                method='lock_l_key_fits_at_published_limits with each new head in place of hook-j, its negatives '
                       'included (the whole key against everything: no pair is left out here).')


WORKERS = {'windows': window_limits, 'spacing': spacing_job, 'spacing-at': lambda job: spacing_at(*job),
           'same-height': same_height_rows, 'deep-limits': deep_mount_limits, 'deep-spacing': deep_spacing_cases,
           'deep-arrangements': deep_arrangement_cases, 'cap': cuff_service_group, 'options': options_rows,
           'new-limits': new_mount_limits, 'new-spacing': new_spacing_cases, 'new-lkey': new_lkey_job}


def unavailable(name):
    results[name] = dict(pass_=False, error='its inputs are unavailable: an earlier check failed', seconds=0.0)
    print('FAIL', name, '(0.0 s)', results[name]['error'], flush=True)


def passed(*names):
    return all(results.get(n, {}).get('pass_') for n in names)


# ================================================================== run
if '--worker' in sys.argv:                  # one pool job: print its result and stop
    k = sys.argv.index('--worker')
    result = WORKERS[sys.argv[k + 1]](json.loads(sys.argv[k + 2]))
    print('WORKER-RESULT ' + json.dumps(dict(result=result, full_checked=len(FULL_AGREEMENT))), flush=True)
    sys.exit(0)
tmp, procs = start_propagation()                    # the two perturbed builds: the longest jobs, queued first
# Every check that needs no other check's result queues its jobs now. Spacing first: its finish runs a second batch
# (spacing-at); then the long same-height jobs, which start together as the short spacing jobs end; the rest fill in.
queue_check('same_dowel_minimum_spacing', 'spacing', SPACING_JOBS, same_dowel_spacing)
queue_check('same_height_adjacent_dowels_insertion_and_tool_access', 'same-height', same_height_jobs(),
            same_height_neighbours)
queue_check('allowed_heights_against_frame', 'windows', [('spines', b) for b in OPTION_BASES], height_windows)
for _variant, _name in HOOK_ROOM_CHECKS.items():
    queue_check(_name, 'windows', [(_variant, b) for b in OPTION_BASES],
                lambda got, variant=_variant: hook_room_next_to_wall_clamps(variant, got))
queue_check('options_board_arrangement_clear', 'options', list(OPTION_BASES), options_arrangement)
queue_check('deep_hooks_layout_options_and_neighbours', 'deep-arrangements', deep_arrangement_jobs(), deep_arrangements)
# The parent's own checks meanwhile; then each queued check is finished, and the ones that need its results queued.
check('shared_constants_single_source_and_agreement', shared_constants)
check('layout_zero_interference_frame_wall_each_other', layout_interference)
check('layout_service_envelopes_clear', layout_service)
check('rear_saddle_paths_clear_of_spines_at_chosen_heights', rear_saddle_vs_spines)
finish_check('same_dowel_minimum_spacing')
if passed('same_dowel_minimum_spacing'):
    queue_check('deep_hooks_same_dowel_and_mixed_spacing', 'deep-spacing', deep_spacing_jobs(), deep_spacing)
    queue_check('new_hooks_same_dowel_spacing', 'new-spacing', new_spacing_jobs(), new_spacing)
finish_check('allowed_heights_against_frame')
if passed('allowed_heights_against_frame'):
    queue_check('cap_axial_service_clearance', 'cap', cuff_service_jobs(), cuff_service)
for _name in HOOK_ROOM_CHECKS.values():
    finish_check(_name)
if passed(*HOOK_ROOM_CHECKS.values()):
    results[HOOK_ROOM_CHECKS['wall-rail']]['evidence']['compared_with_band_clamp'] = rail_windows_vs_band()
WINDOWS_ALL = passed('allowed_heights_against_frame', *HOOK_ROOM_CHECKS.values())
if WINDOWS_ALL:
    queue_check('deep_hooks_at_all_published_limits', 'deep-limits', deep_limit_jobs(), deep_published_limits)
    queue_check('new_hooks_at_all_published_limits', 'new-limits', new_limit_jobs(), new_published_limits)
    if passed('same_dowel_minimum_spacing'):
        queue_check('new_hooks_lock_l_key_at_published_limits', 'new-lkey',
                    [[shape, WINDOWS, WALL_WINDOWS, SPACING] for shape in NEW_SHAPES], new_lkey)
finish_check('same_height_adjacent_dowels_insertion_and_tool_access')
for _name, _fn in (('lock_l_key_fits_at_published_limits', lock_key_fits_published_limits),
                   ('deep_hooks_lock_l_key_at_published_limits', lambda: lock_key_fits_published_limits(True))):
    if WINDOWS_ALL and passed('same_dowel_minimum_spacing'):
        check(_name, _fn)
    else:
        unavailable(_name)
for _name in ('options_board_arrangement_clear', 'deep_hooks_layout_options_and_neighbours',
              'cap_axial_service_clearance', 'deep_hooks_at_all_published_limits',
              'deep_hooks_same_dowel_and_mixed_spacing', 'new_hooks_at_all_published_limits',
              'new_hooks_same_dowel_spacing', 'new_hooks_lock_l_key_at_published_limits'):
    if _name in QUEUED:
        finish_check(_name)
    else:
        unavailable(_name)
if FULL:
    check('full_reference_mismatch_fails_its_check', mismatch_selftest)
check('shared_constants_reach_both_builders', lambda: propagation(tmp, procs))
shutil.rmtree(SHARED_DIR, ignore_errors=True)
export = export_layout()
all_passed = all(r['pass_'] for r in results.values())
layout = dict(
    status='CAD only: unprinted, untested, no load rating',
    coordinates='frame: wall y=0, +y into the room, z=0 at the dowel bottoms; accessories placed by translating '
                'clamp-local coordinates by (dowel x, AXIS_Y, z)',
    shared_constants={k: getattr(P, k) for k in SHARED_KEYS},
    accessories=[dict(name=a.name, dowel=a.i + 1, x=a.x0, y=a.y0, z=a.h, base=a.base, head=a.head,
                      parts=a.codes,hook_offset_y=a.hook_offset,lock_axis_y=a.y0+a.lock_y) for a in LAYOUT_ACCS],
    options_layout=[dict(name=f'{n}-{mount}-{head}', dowel=i + 1, x=P.DOWEL_X[i], y=P.AXIS_Y, z=h, base=mount,
                         head=head, parts=Accessory(n, i, h, mount, head).codes)
                    for mount in OPTION_BASES for head in (head_for(mount),) for n, i, h, _ in OPTIONS_LAYOUT],
    rules=dict(height_windows_z=WINDOWS, wall_clamp_height_windows_z=WALL_WINDOWS,
               hook_room_next_to_wall_clamps_mm=WALL_ROOM,
               rail_windows_same_as_band_clamp=(rail_windows_vs_band()['same_as_band_clamp']
                                              if all(v in WALL_WINDOWS for v in ('wall-rail', 'wall-band')) else None),
               same_dowel_min_spacing_mm=SPACING.get('min'),
               same_dowel_recommended_spacing_mm=SPACING.get('recommended'),
               same_height_adjacent_min_stagger_mm=STAGGER.get('min')),
    extents=extents(), bom=bom(), export=export)
(OUT / 'layout.json').write_text(json.dumps(layout, indent=2) + '\n')
elapsed = round(time.time() - T0, 1)
if not FULL and elapsed > 120:
    all_passed = False
    results['runtime_budget'] = dict(pass_=False, error='script exceeded 120 s', seconds=elapsed)
    print(f'FAIL runtime_budget ({elapsed:.1f} s)', flush=True)
report = dict(status='PASS' if all_passed else 'FAIL', checks=results, seconds=elapsed,
              inputs=dict(frame_model=sha(ROOT / 'cad/dowel-wall-storage.FCStd'),
                          hook_shapes=sha(ROOT / 'cad/accessories/hook-shapes.json'),
                          accessories_model=sha(ROOT / 'cad/accessories/accessories.FCStd'),
                          wall_clamp_model=sha(ROOT / 'cad/wall-clamp/wall-clamp.FCStd'),
                          rail_clamp_manifest=sha(ROOT / 'cad/rail-clamp/manifest.json'),
                          params=sha(SCRIPTS / 'params.py'), integrate=sha(Path(__file__))),
              scope='Digital geometry only. Unprinted, untested, no load rating.')
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(OUT / 'checks.json', records.write(OUT / 'checks.json', report, ok=all_passed, commit=not FULL, allow_nan=False, default=str)), flush=True)
print(json.dumps(dict(status=report['status'], failed=[k for k, r in results.items() if not r['pass_']],
                      seconds=report['seconds'])), flush=True)
sys.exit(0 if all_passed else 1)

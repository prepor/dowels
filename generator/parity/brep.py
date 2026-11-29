"""B-rep parity of a ported family with its FreeCAD originals, generic over families. FreeCAD's Python:

    /Applications/FreeCAD.app/Contents/Resources/bin/python parity/brep.py --family band [--out out]

Reads out/<family>/build.json (written by src/build.ts at the default parameters): per part the replicad STEP, the
FreeCAD STEP it must match, its parity kind and the datums. Per part, both solids read from STEP in the clamp-local
frame and measured by the same code:
  - one valid solid each;
  - the exact symmetric difference (XOR, both directions, from one general fuse: xor_gf): prismatic parts <= 0.001 mm³
    (README "The rules"); swept parts: volume within 0.1 % (their Hausdorff limit is mesh.py's);
  - every functional dimension of parity/dims_<family>.py within 0.01 mm of FreeCAD's, the bounding box within 0.01,
    the same set of measurements; EXPECT (the design values: fits, webs, seats) within 1e-4 on both models;
  - --full: a control per part, the replicad part moved 0.01 mm must exceed the XOR limit (the limit discriminates;
    two more booleans per part, so opt-in: the negatives below prove the same every run).
It saves 0.005 mm tessellations of both STEP solids in the cache for mesh.py (the B-rep Hausdorff distance).
Negative self-tests, every run, on the family's smallest part (and its smallest coupon plate, if it has one): moved
0.02 mm must breach the XOR and the dimensions; an extra solid must breach the solid count and the XOR. Any breach, or a negative that does not fail, exits 1.
Parts and negative controls share four FreeCAD worker slots (WORKERS), longest meshes first. Each part runs its
helpers (the fine meshes, FreeCAD's probe record when not cached, every XOR slab; a fuzzy specimen's two cuts each
their own) all at once, at most HELPERS: the ring coupon's nine on a cold cache, most parts one or two. This bounds
memory (accessories cold: 2.8 GB peak, the process tree) while preserving every comparison and negative. Writes
out/<family>/parity-brep.json; each part prints its time and load average.
A family's dims module may also set (as the accessories' does): SWEPT_XOR = False (swept parts: no XOR, the volume,
dimensions and design values only, the XOR under --full; then the generic negatives run on its prismatic parts),
FUZZY_XOR = {code: tolerance} (that part's XOR summed over its specimens, each a fuzzy boolean in its own process, gated
at the prismatic 0.001 mm³), NEGATIVES = {name: fn(build, out_dir)} (its own controls, each in its own process).
A part with inner shells (sealed cavities) must have exactly solids + inner shells shells in both models.
"""
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

T0 = time.time()
sys.dont_write_bytecode = True                          # no __pycache__ in the source tree
HERE = Path(__file__).resolve().parent
GEN = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(GEN.parent / 'scripts'))
import check_runtime  # one OCCT worker per bounded process
from probes import ROOT, A, Part, V  # noqa: E402
import MeshPart  # noqa: E402

LIMITS = dict(xor_mm3=1e-3,          # prismatic parts, both directions together (the parity contract, README "The rules")
              swept_volume_rel=1e-3,  # swept / spline parts: 0.1 % of volume (Hausdorff <= 0.02 in mesh.py)
              dim_tol_mm=0.01,        # every functional dimension and bounding-box coordinate
              expect_tol_mm=1e-4)     # the design values in EXPECT
SHIFT_CONTROL, SHIFT_NEGATIVE = 0.01, 0.02
CACHE = Path(os.environ.get('DOWEL_REPLICAD_DEPS', Path.home() / '.cache/dowel-replicad')) / 'fine-meshes'
# DOWEL_OUT (another out/, a run beside another): its own fine meshes too, so overlapping runs never share a mesh file
if os.environ.get('DOWEL_OUT'):
    CACHE = CACHE.with_name('fine-meshes-' + __import__('hashlib').sha1(str(Path(os.environ['DOWEL_OUT']).resolve()).encode()).hexdigest()[:10])
FC_CACHE = CACHE.parent / 'freecad-describe'
NO_CACHE = ['--no-cache'] if '--no-cache' in sys.argv else []   # forwarded to every worker that reads the cache


WORKERS, HELPERS = 4, 9                                 # part / control workers; helpers a part (memory: every job <= 6 GB)


class QueuedProcess:
    """The communicate/returncode interface, with launch bounded by the owning pool.

    WORKERS part/control workers, each with its helpers at once (at most HELPERS), instead of the former unbounded
    fan-out (59 processes observed for accessories).
    """
    def __init__(self, pool, command, **kwargs):
        self.future = pool.submit(subprocess.run, command, **kwargs)
        self.returncode = None

    def communicate(self):
        result = self.future.result()
        self.returncode = result.returncode
        return result.stdout, None


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def load():
    return '%.1f' % os.getloadavg()[0]


def clean(v):
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items() if x is not None}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def dim_breaches(a, b, tol, path=''):
    """Every place where two measurement records differ: numbers by more than tol, anything else unequal."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in
                (dim_breaches(a[k], b[k], tol, f'{path}.{k}') if k in a and k in b else [f'{path}.{k}: only in one model'])]
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            return [f'{path}: {len(a)} vs {len(b)} values']
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in dim_breaches(u, v, tol, f'{path}[{i}]')]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return [f'{path}: {a:.6g} vs {b:.6g}'] if abs(a - b) > tol else []
    return [] if a == b else [f'{path}: {a!r} vs {b!r}']


def at_path(rec, path):
    """rec['a']['b'][0] for 'a.b[0]' (dim names may contain dots and signs, so keys are matched greedily)."""
    cur, rest = rec, path
    while rest:
        m = re.match(r'\[(\d+)\]', rest)
        if m:
            cur, rest = cur[int(m.group(1))], rest[m.end():]
            continue
        rest = rest.lstrip('.')
        key = max((k for k in cur if rest == k or rest.startswith(k + '.') or rest.startswith(k + '[')), key=len)
        cur, rest = cur[key], rest[len(key):]
    return cur


def describe(shape, dims_fn, datums):
    bb = shape.optimalBoundingBox()
    try:
        dims = dims_fn(shape, datums)
    except Exception as err:          # noqa: BLE001 -- a probe that cannot measure a broken part is a breach, not a crash
        dims = {'probe_error': f'{type(err).__name__}: {err}'}
    return dict(valid=shape.isValid(), solids=len(shape.Solids), faces=len(shape.Faces), edges=len(shape.Edges),
                volume=shape.Volume, area=shape.Area, bbox=[[bb.XMin, bb.YMin, bb.ZMin], [bb.XMax, bb.YMax, bb.ZMax]],
                dims=dims)


SLAB_FACES = 200       # parts with more faces get their XOR summed over slabs, each slab in its own process


def slab_bounds(fc, rc):
    """The slabs along x for a part of more than SLAB_FACES faces (the rail pieces: up to five band supports, each
    station ~3 s a cut): about 100 faces a slab, faces at odd offsets. One slab (None) for the others."""
    n = len(fc.Faces) // 150 if len(fc.Faces) > SLAB_FACES else 1
    if n <= 1:
        return [None]
    bb = fc.BoundBox
    bb.add(rc.BoundBox)
    lo, hi = bb.XMin - 1, bb.XMax + 1
    cuts = [lo] + [lo + (hi - lo) * k / n + 0.0137 for k in range(1, n)] + [hi]
    return [(x0, x1, bb.YMin - 1, bb.YMax + 1, bb.ZMin - 1, bb.ZMax + 1) for x0, x1 in zip(cuts, cuts[1:])]


def xor_gf(fc, rc):
    """(FreeCAD - replicad, replicad - FreeCAD) volumes from ONE general fuse of the two solids: it splits both into
    pieces, each listed under the arguments it lies in; the pieces in only one argument are the two differences. The
    same OCCT machinery as two cuts (each cut runs a general fuse inside), a third of the CPU (rail-s3e 31 vs 93 s, the
    band support 9.7 vs 23.3), the same volumes (a 0.02 mm shift: 93.37619 vs 93.37652 mm³). Every solid is its own
    argument: a coupon plate's compound as one argument leaves its pieces unattributed (a moved coupon showed no XOR)."""
    fa, ra = list(fc.Solids), list(rc.Solids)
    if not fa or not ra:
        return sum(x.Volume for x in fa), sum(x.Volume for x in ra)
    args = fa + ra
    _, pieces = fa[0].generalFuse(args[1:])

    def flat(rng):
        out = []
        for i in rng:
            # an argument the fuse leaves untouched (a disjoint extra solid) gets an empty list: it is its own piece
            out += [x for x in (pieces[i] or [args[i]]) if not any(x.isSame(y) for y in out)]
        return out
    in_f, in_r = flat(range(len(fa))), flat(range(len(fa), len(fa) + len(ra)))
    only = lambda xs, ys: sum(x.Volume for x in xs if not any(x.isSame(y) for y in ys))  # noqa: E731
    return only(in_f, in_r), only(in_r, in_f)


def specimen(shape, i):
    """A coupon plate's i-th specimen, by centre of mass along x then y (the same order in both models)."""
    return sorted(shape.Solids, key=lambda s: (round(s.CenterOfMass.x, 3), round(s.CenterOfMass.y, 3)))[i]


def slab_xor(fc, rc, slab):
    """The XOR volumes inside one slab (None: the whole part). The slabs partition space, so the sums are the exact
    XOR. A slab ['specimen', i, tolerance]: the i-th specimen of both, cut both ways with that fuzzy tolerance;
    ['specimen', i, tolerance, side]: only FreeCAD - replicad (side 0) or replicad - FreeCAD (1), the other 0."""
    if isinstance(slab, list) and slab[0] == 'specimen':
        a, b = specimen(fc, slab[1]), specimen(rc, slab[1])
        side = slab[3] if len(slab) > 3 else None
        return (a.cut(b, slab[2]).Volume if side != 1 else 0.0), (b.cut(a, slab[2]).Volume if side != 0 else 0.0)
    if slab is not None:
        x0, x1, y0, y1, z0, z1 = slab
        box = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
        fc, rc = fc.common(box), rc.common(box)
    return xor_gf(fc, rc)


def xor_volumes(fc, rc):
    """The XOR volumes in this process (the negatives)."""
    parts = [slab_xor(fc, rc, x) for x in slab_bounds(fc, rc)]
    return sum(a for a, _ in parts), sum(b for _, b in parts)


# FreeCAD's side of a part never changes between runs (its STEP is fixed): its describe() and its fine tessellation
# are cached, keyed by everything they depend on (the STEP's bytes, the clip box, the datums, every probe source, the
# FreeCAD version). Any change makes a new key. --no-cache recomputes.
# what describe() runs: this file, the probes, every family's dims module (they import each other), nut_pocket.py
PROBE_SOURCES = [HERE / 'brep.py', HERE / 'probes.py', *sorted(HERE.glob('dims_*.py')), ROOT / 'scripts' / 'nut_pocket.py']


def cache_key(b, datums, *extra):
    h = hashlib.sha256()
    h.update((ROOT / b['freecad']['step']).read_bytes())
    for src in PROBE_SOURCES:
        h.update(src.read_bytes())
    h.update(json.dumps([b['freecad'].get('clip'), datums, A.Version()[:3], extra], sort_keys=True, default=str).encode())
    return h.hexdigest()[:24]


def write_atomic(path, text):
    """Write `text` to `path` through a temporary file: a reader in another process never sees half of it."""
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    tmp.write_text(text)
    os.replace(tmp, path)


def cached(path, compute):
    """The JSON at `path`, or compute() written there (and returned)."""
    if path.exists() and '--no-cache' not in sys.argv:
        return json.loads(path.read_text())
    value = compute()
    write_atomic(path, json.dumps(value))
    return value


def compare_part(kind, fc, rc, dims_fn, datums, expect, fc_record=None, solids=1, spawn=None, meanwhile=None,
                 xor=True, fuzzy=None, shells=None):
    """(record, breaches) of one part: the asserted contract. fc_record: FreeCAD's describe(), if already measured.
    solids: the part's solid count (a coupon plate: several separate specimens). spawn: run XOR slabs in parallel
    (they start before the probes, which run meanwhile). xor False: none (a swept part of a SWEPT_XOR = False family).
    fuzzy: a tolerance: the XOR per specimen with fuzzy cuts, gated as a prismatic part's. shells: the shells
    expected (solids + sealed cavities), or None."""
    t0 = time.time()
    specimens = [['specimen', i, fuzzy] for i in range(solids)]
    # with spawn, a specimen's two fuzzy cuts in two processes (the same two booleans, half the longest wait)
    slabs = ((([x + [side] for x in specimens for side in (0, 1)] if spawn else specimens) if fuzzy
              else slab_bounds(fc, rc)) if xor else [])
    # with spawn: every slab's XOR in its own process, started before the probes, which run meanwhile
    waits = [spawn(x) for x in slabs] if spawn else None
    rc_rec = describe(rc, dims_fn, datums)
    rec = dict(freecad=fc_record() if callable(fc_record) else fc_record or describe(fc, dims_fn, datums), replicad=rc_rec)
    t1 = time.time()
    if meanwhile:
        meanwhile(rec)
    t2 = time.time()
    if not xor:
        fr = rf = None
    elif waits:
        fr, rf = sum(w()[0] for w in waits), sum(w()[1] for w in waits)
    else:                                           # in this process (the negatives): every slab / specimen in turn
        parts = [slab_xor(fc, rc, x) for x in slabs]
        fr, rf = sum(a for a, _ in parts), sum(b for _, b in parts)
    rec['phase_seconds'] = dict(probes=round(t1 - t0, 1), fine_meshes=round(t2 - t1, 1), xor_wait=round(time.time() - t2, 1),
                                xor_slabs=len(slabs))
    rec['xor_mm3'] = dict(freecad_minus_replicad=fr, replicad_minus_freecad=rf) if xor else None
    if fuzzy:
        rec['xor_fuzzy_tolerance_mm'] = fuzzy
    total = sum(rec['xor_mm3'].values()) if xor else 0.0
    breaches = []
    if (kind == 'prismatic' or fuzzy) and xor and total > LIMITS['xor_mm3']:
        breaches.append(f'xor: {total:.4g} mm³ > {LIMITS["xor_mm3"]}{" (fuzzy, per specimen)" if fuzzy else ""}')
    if shells is not None:
        for src, s in (('freecad', fc), ('replicad', rc)):
            rec[src]['shells'] = len(s.Shells)
            if len(s.Shells) != shells:
                breaches.append(f'solid: {src} has {len(s.Shells)} shells, expected {shells} (sealed cavities included)')
    if kind == 'swept':
        rel = abs(rec['replicad']['volume'] - rec['freecad']['volume']) / rec['freecad']['volume']
        if rel > LIMITS['swept_volume_rel']:
            breaches.append(f'xor: volume differs by {100 * rel:.3f} % > 0.1 %')
    for src in ('freecad', 'replicad'):
        if not (rec[src]['valid'] and rec[src]['solids'] == solids):
            breaches.append(f'solid: {src} valid {rec[src]["valid"]}, {rec[src]["solids"]} solids')
    breaches += ['dims: ' + x for x in dim_breaches(rec['freecad']['dims'], rec['replicad']['dims'], LIMITS['dim_tol_mm'], 'dims')]
    breaches += ['dims: ' + x for x in dim_breaches(rec['freecad']['bbox'], rec['replicad']['bbox'], LIMITS['dim_tol_mm'], 'bbox')]
    rec['expect'] = []
    for path, value in expect:
        for src in ('freecad', 'replicad'):
            try:
                got = at_path(rec[src]['dims'], path)
            except (KeyError, IndexError, ValueError, TypeError):
                breaches.append(f'expect: {src} has no {path}')
                continue
            rec['expect'].append(dict(dim=path, model=src, value=got, design=value))
            if abs(got - value) > LIMITS['expect_tol_mm']:
                breaches.append(f'expect: {src} {path} = {got:.6g}, design {value}')
    return rec, breaches


def read_pair(b, out_dir):
    """The FreeCAD and the replicad solid from STEP; both clipped to freecad.clip when the entry has one."""
    fc = Part.read(str(ROOT / b['freecad']['step']))
    rc = Part.read(str(out_dir.parent / b['step']))
    clip = b['freecad'].get('clip')
    if clip:
        (x0, y0, z0), (x1, y1, z1) = clip
        box = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
        fc, rc = fc.common(box).Solids[0], rc.common(box).Solids[0]
    return fc, rc


def run_part(family, code, b, out_dir, datums, mod, full):
    """One part's comparison (a worker process): writes out/<family>/parity-brep-<code>.json."""
    t = time.time()
    fc, rc = read_pair(b, out_dir)
    t_read = time.time() - t
    # the XOR workers read both solids as BREP (a tenth of a STEP read), written once here
    breps = [str(CACHE / family / f'xor-{code}-{src}.brep') for src in ('freecad', 'replicad')]
    fc.exportBrep(breps[0]); rc.exportBrep(breps[1])

    def spawn(slab):
        proc = QueuedProcess(pool, [sys.executable, __file__, '--family', family, '--part', code, '--slab', json.dumps(slab),
                                 '--breps', *breps, '--out', str(out_dir.parent)],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        cache = {}

        def wait():
            if 'v' not in cache:
                log, _ = proc.communicate()
                if proc.returncode:
                    raise RuntimeError(f'XOR slab worker exit {proc.returncode}: {log[-500:]}')
                cache['v'] = json.loads(log.strip().splitlines()[-1])
            return cache['v']
        return wait
    key = cache_key(b, datums, code)
    t_fc = time.time()
    fc_path = FC_CACHE / f'{family}-{code}-describe-{key}.json'
    fc_hit = fc_path.exists() and '--no-cache' not in sys.argv
    fc_mesh = CACHE / family / f'freecad-{code}.stl'
    fc_mesh_key = fc_mesh.with_suffix('.key')
    fc_mesh_hit = (fc_mesh.exists() and fc_mesh_key.exists() and fc_mesh_key.read_text().split()[0] == key
                   and '--no-cache' not in sys.argv)

    # its helpers at once (the replicad fine mesh, FreeCAD's fine mesh and probe record when not cached, every XOR
    # slab / specimen), at most HELPERS: the ring coupon's six (cold) no longer wait behind each other
    xor = full or b['parity'] == 'prismatic' or getattr(mod, 'SWEPT_XOR', True) or code in getattr(mod, 'FUZZY_XOR', {})
    n_slabs = (2 * b.get('expected_solids', 1) if code in getattr(mod, 'FUZZY_XOR', {}) else len(slab_bounds(fc, rc))) if xor else 0
    pool = ThreadPoolExecutor(max_workers=max(1, min(HELPERS, 1 + (not fc_mesh_hit) + (not fc_hit) + n_slabs)))

    def worker(*what):
        return QueuedProcess(pool, [sys.executable, __file__, '--family', family, '--part', code, *what, '--breps', *breps,
                                 '--out', str(out_dir.parent)] + NO_CACHE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def result(proc, what):
        log, _ = proc.communicate()
        if proc.returncode:
            raise RuntimeError(f'{what} worker exit {proc.returncode}: {log[-500:]}')
        return log.strip().splitlines()[-1]
    # the fine tessellations (the replicad side always, FreeCAD's when not cached) and, when not cached, FreeCAD's probe
    # record each in their own process, alongside the XOR cuts and the replicad probes (a cold cache costs no more time)
    mesher = worker('--fine-mesh', 'replicad')
    fc_mesher = None if fc_mesh_hit else worker('--fine-mesh', 'freecad')
    fc_describer = None if fc_hit else worker('--describe-fc', fc_path.name)

    def fc_record():
        if fc_describer:
            result(fc_describer, 'FreeCAD probe')
        return json.loads(fc_path.read_text())

    def meshes(rec):
        if fc_mesh_hit:
            rec['freecad']['fine_mesh_facets'] = int(fc_mesh_key.read_text().split()[1])
            os.utime(fc_mesh)                                   # mesh.py requires it no older than the replicad STEP
        else:
            rec['freecad']['fine_mesh_facets'] = int(result(fc_mesher, 'FreeCAD fine-mesh'))
            fc_mesh_key.write_text(f"{key} {rec['freecad']['fine_mesh_facets']}")
        rec['replicad']['fine_mesh_facets'] = int(result(mesher, 'fine-mesh'))

    rec, breaches = compare_part(b['parity'], fc, rc, mod.DIMS[code], datums, mod.EXPECT.get(code, []), fc_record=fc_record,
                                 solids=b.get('expected_solids', 1), spawn=spawn, meanwhile=meshes, xor=xor,
                                 fuzzy=getattr(mod, 'FUZZY_XOR', {}).get(code),
                                 shells=b.get('expected_solids', 1) + b.get('inner_shells', 0))
    if b.get('pose') == 'corner':
        # scripts/build.py posed its STLs on the rotated shape's BoundBox (loose for revolved and coned faces: the cuff's
        # is 1.11 mm too big a side) and put its minimum at the origin; the generator uses the optimal box. Both
        # translations from FreeCAD's own STEP, for mesh.py.
        rx, ry, rz = b['print_rotation']
        rot = A.Rotation(V(0, 0, 1), rz).multiply(A.Rotation(V(0, 1, 0), ry)).multiply(A.Rotation(V(1, 0, 0), rx))
        out = fc.copy()
        out.Placement = A.Placement(V(), rot).multiply(out.Placement)
        bb, ob = out.BoundBox, out.optimalBoundingBox()
        rec['freecad_pose'] = dict(rotation=b['print_rotation'], translation_loose=[-bb.XMin, -bb.YMin, -bb.ZMin],
                                   translation_optimal=[-ob.XMin, -ob.YMin, -ob.ZMin])
    if full and b['parity'] == 'prismatic':
        moved = rc.copy(); moved.translate(V(SHIFT_CONTROL, 0, 0))
        rec['xor_control_moved_0_01_mm3'] = sum(xor_gf(fc, moved))
        if not rec['xor_control_moved_0_01_mm3'] > LIMITS['xor_mm3']:
            breaches.append(f'xor control: a 0.01 mm shift gives only {rec["xor_control_moved_0_01_mm3"]:.4g} mm³')
    rec['phase_seconds']['read'] = round(t_read, 1)
    rec['phase_seconds']['freecad_probes'] = f'{time.time() - t_fc:.1f} ({"cached" if fc_hit else "measured, now cached"})'
    rec['breaches'] = breaches
    rec['worst_dim_mm'] = '%.3g' % max_dim_diff(rec['freecad']['dims'], rec['replicad']['dims'])   # before rounding
    rec['seconds'] = round(time.time() - t, 1)
    rec['load_1min_end'] = float(load())
    (out_dir / f'parity-brep-{code}.json').write_text(json.dumps(clean(rec), indent=1) + '\n')


NEGATIVE_KINDS = ('moved', 'extra')


def negative(code, kind, b, out_dir, datums, mod):
    """One broken copy of the replicad part (kind 'moved': 0.02 mm along x, 'extra': plus a 1 mm³ solid far away): its
    breaches must include the named kinds of the contract. (label, record)."""
    fc, rc = read_pair(b, out_dir)
    fc_rec = cached(FC_CACHE / f'{out_dir.name}-{code}-describe-{cache_key(b, datums, code)}.json',
                    lambda: describe(fc, mod.DIMS[code], datums))
    if kind == 'moved':
        shape = rc.copy(); shape.translate(V(SHIFT_NEGATIVE, 0, 0))
        label, required = f'{code} moved {SHIFT_NEGATIVE} mm along x', {'xor', 'dims'}
    else:
        shape = Part.makeCompound([rc.copy(), Part.makeBox(1, 1, 1, V(200, 0, 0))])
        label, required = f'{code} with an extra solid', {'solid', 'xor'}
    _, breaches = compare_part(b['parity'], fc, shape, mod.DIMS[code], datums, [], fc_rec, solids=b.get('expected_solids', 1))
    kinds = {x.split(':')[0] for x in breaches}
    return label, dict(required=sorted(required), breach_kinds=sorted(kinds), failed_as_required=required <= kinds,
                       breaches=breaches[:6])


def main():
    family = arg('--family', None)
    if not family:
        sys.exit('usage: brep.py --family <id> [--full] [--out out]')
    if not (HERE / f"dims_{family.replace('-', '_')}.py").exists():
        sys.exit(f"FAIL brep --family {family}: no such family here (no parity/dims_{family.replace('-', '_')}.py)")
    out_dir = Path(arg('--out', os.environ.get('DOWEL_OUT', GEN / 'out'))).resolve() / family
    build = json.loads((out_dir / 'build.json').read_text())
    mod = importlib.import_module('dims_' + family.replace('-', '_'))
    datums, full = build['datums'], '--full' in sys.argv
    (CACHE / family).mkdir(parents=True, exist_ok=True)
    FC_CACHE.mkdir(parents=True, exist_ok=True)
    if '--fine-mesh' in sys.argv:                   # one side's 0.005 tessellation for mesh.py: prints its facets
        code, src = arg('--part', None), arg('--fine-mesh', 'replicad')
        if src not in ('freecad', 'replicad'):     # (a name it does not have would mesh the replicad side under it)
            sys.exit(f'FAIL brep --fine-mesh {src}: freecad or replicad')
        s = Part.Shape()
        s.importBrep(sys.argv[sys.argv.index('--breps') + (1 if src == 'freecad' else 2)])
        mesh = MeshPart.meshFromShape(Shape=s, LinearDeflection=.005, AngularDeflection=.05, Relative=False)
        mesh.write(str(CACHE / family / f'{src}-{code}.stl'))
        print(mesh.CountFacets)
        return
    if '--describe-fc' in sys.argv:                 # FreeCAD's probe record (not cached), into the cache
        code = arg('--part', None)
        fc = Part.Shape()
        fc.importBrep(sys.argv[sys.argv.index('--breps') + 1])
        write_atomic(FC_CACHE / arg('--describe-fc', None), json.dumps(describe(fc, mod.DIMS[code], datums)))
        print('ok')
        return
    if '--slab' in sys.argv:                        # an XOR worker: prints one slab's two volumes
        i = sys.argv.index('--breps')
        fc, rc = Part.Shape(), Part.Shape()
        fc.importBrep(sys.argv[i + 1]); rc.importBrep(sys.argv[i + 2])
        print(json.dumps(slab_xor(fc, rc, json.loads(arg('--slab', 'null')))))
        return
    if '--family-negative' in sys.argv:             # one of the family's own controls: prints its records
        name = arg('--family-negative', None)
        print(json.dumps(clean(mod.NEGATIVES[name](build, out_dir))))
        return
    if '--negative' in sys.argv:                    # a negative self-test worker: prints (label, record)
        i = sys.argv.index('--negative')
        code, kind = sys.argv[i + 1], sys.argv[i + 2]
        if kind not in NEGATIVE_KINDS or code not in build['parts']:   # (an unknown kind ran the extra-solid negative)
            sys.exit(f'FAIL brep --negative {code} {kind}: a part of {family}, then one of {", ".join(NEGATIVE_KINDS)}')
        print(json.dumps(clean(negative(code, kind, build['parts'][code], out_dir, datums, mod))))
        return
    if '--part' in sys.argv:                        # a worker
        code = arg('--part', None)
        run_part(family, code, build['parts'][code], out_dir, datums, mod, full)
        return
    print(f'{family}: Ø{build["rod_d"]}, FreeCAD {".".join(A.Version()[:3])}, load {load()}', flush=True)
    report = dict(family=family, rod_d=build['rod_d'], limits=LIMITS, full=full, parts={}, load_1min_start=float(load()))
    failed = {}
    ready = {c: b for c, b in build['parts'].items() if b.get('ok') and b.get('freecad')}
    for c, b in build['parts'].items():
        if c not in ready:
            failed[c] = [f'not built or no FreeCAD original: {b.get("error", "")}']
            print(f'FAIL {family} {c}: {failed[c][0]}')
    workers = {}
    process_pool = ThreadPoolExecutor(max_workers=WORKERS)
    order = sorted(ready, key=lambda c: ready[c].get('stl_triangles', 0), reverse=True)

    def submit(codes):
        for c in codes:
            (out_dir / f'parity-brep-{c}.json').unlink(missing_ok=True)
            workers[c] = QueuedProcess(process_pool, [sys.executable, __file__, '--family', family, '--part', c,
                                           '--out', str(out_dir.parent)] + (['--full'] if full else []) + NO_CACHE,
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    # the longest part first, then the (short) negative self-tests, then the other parts longest first: the negatives
    # no longer wait behind every part in the queue
    submit(order[:1])
    # Meanwhile, in this process: the negative self-tests on the smallest part.
    t = time.time()
    if ready:
        # on the smallest part, and on the smallest coupon plate (several solids: the compound path of the XOR); each
        # broken copy in its own process, alongside the parts
        # (a SWEPT_XOR = False family: on its prismatic parts, where the XOR is the gate)
        prismatic = getattr(mod, 'SWEPT_XOR', True) is False
        pool = {c: b for c, b in ready.items() if not prismatic or b['parity'] == 'prismatic'}
        code = min((c for c in pool if not pool[c].get('feature')), key=lambda c: pool[c]['volume'])
        plates = [c for c in pool if pool[c].get('expected_solids', 1) > 1 and c != code]
        targets = [code] + ([min(plates, key=lambda c: ready[c]['volume'])] if plates else [])
        negs = [QueuedProcess(process_pool, [sys.executable, __file__, '--family', family, '--negative', c, k, '--out', str(out_dir.parent)]
                                 + NO_CACHE,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for c in targets for k in NEGATIVE_KINDS]
        own = [QueuedProcess(process_pool, [sys.executable, __file__, '--family', family, '--family-negative', n, '--out', str(out_dir.parent)],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in getattr(mod, 'NEGATIVES', {})]
        submit(order[1:])
        report['negative_self_tests'] = {}
        for w in negs:
            log, _ = w.communicate()
            if w.returncode:
                failed['negative self-test worker'] = [log.strip()[-800:]]
                continue
            label, rec = json.loads(log.strip().splitlines()[-1])
            report['negative_self_tests'][label] = rec
        for w in own:
            log, _ = w.communicate()
            if w.returncode:
                failed['family negative worker'] = [log.strip()[-800:]]
                continue
            report['negative_self_tests'].update(json.loads(log.strip().splitlines()[-1]))
        neg_s = time.time() - t
    submit([c for c in order if c not in workers])          # (no negatives: every part still runs)
    for c, w in workers.items():
        log, _ = w.communicate()
        path = out_dir / f'parity-brep-{c}.json'
        if w.returncode or not path.exists():
            failed[c] = [f'worker exit {w.returncode}: {log.strip()[-800:]}']
            print(f'FAIL {family} {c}: worker exit {w.returncode}\n{log.strip()[-800:]}')
            continue
        rec = json.loads(path.read_text())
        report['parts'][c] = rec
        if NO_CACHE and '(cached)' in str(rec.get('phase_seconds', {}).get('freecad_probes', '')):
            rec['breaches'] = rec['breaches'] + ['cache: --no-cache given, the FreeCAD record was still read from the cache']
        if rec['breaches']:
            failed[c] = rec['breaches']
        worst = max((abs(e['value'] - e['design']) for e in rec['expect']), default=0)
        dmax = float(rec['worst_dim_mm'])
        ctl = f', control {rec["xor_control_moved_0_01_mm3"]:.2f} mm³' if 'xor_control_moved_0_01_mm3' in rec else ''
        vol = abs(rec['replicad']['volume'] - rec['freecad']['volume']) / rec['freecad']['volume']
        xs = (f'XOR {sum(rec["xor_mm3"].values()):.2e} mm³{" (fuzzy)" if rec.get("xor_fuzzy_tolerance_mm") else ""}'
              if rec.get('xor_mm3') else f'volume within {100 * vol:.2e} % (swept, no XOR)')
        print(f'{"PASS" if not rec["breaches"] else "FAIL"} {family} {c}: {xs}{ctl}, '
              f'worst dimension {dmax:.2e} mm, design values within {worst:.1e}, {len(rec["breaches"])} breaches '
              f'({rec["seconds"]:.1f} s, load {rec["load_1min_end"]:.1f})', flush=True)
        for x in rec['breaches'][:10]:
            print('    ' + x)
    for label, r in report.get('negative_self_tests', {}).items():
        print(f'{"PASS" if r["failed_as_required"] else "FAIL"} negative self-test, {label}: breaches {r["breach_kinds"]} '
              f'(required {r["required"]})')
        if not r['failed_as_required']:
            failed['negative: ' + label] = r['breaches']
    if ready:
        print(f'negative self-tests ({neg_s:.1f} s, alongside the parts)')
    report['status'] = 'FAIL' if failed else 'PASS'
    report['seconds'] = round(time.time() - T0, 1)
    report['load_1min_end'] = float(load())
    (out_dir / 'parity-brep.json').write_text(json.dumps(clean(report), indent=1) + '\n')
    print(f'{report["status"]} parity-brep {family}: {len(report["parts"])} parts -> {out_dir / "parity-brep.json"} '
          f'({report["seconds"]:.1f} s, load {load()})')
    if failed:
        sys.exit(1)


def max_dim_diff(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return max((max_dim_diff(a[k], b[k]) for k in a if k in b), default=0)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        return max((max_dim_diff(u, v) for u, v in zip(a, b)), default=0)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b)
    return 0


if __name__ == '__main__':
    main()

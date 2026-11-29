"""Mesh parity of a ported family with its FreeCAD originals, generic over families (trimesh, in the venv outside My
Drive):

    ~/.cache/dowel-replicad/venv/bin/python parity/mesh.py --family band [--out out] [--parts a,b --tag name]
    ~/.cache/dowel-replicad/venv/bin/python parity/mesh.py --family accessories --merge hooks,holders

--parts: only these parts (and the negatives on the lightest of them), into parity-mesh-<tag>.json: a family too big
for one 30 s stage runs in several (the accessories). --merge: those reports into parity-mesh.json (every part of the
build must be in one of them). A coupon plate with heavy meshes (the historical ring coupon: 3 rings, 458k fine
triangles) measures each direction per specimen, each its own task (specimen_way: the same points, the same exact
distances: a point keeps its specimen's distance only where no other specimen's box is nearer; split vs whole on the
ring coupon: every distance equal), and its moved negative takes that path too.

Per part, from out/<family>/build.json:
  1. the print STLs as delivered (FreeCAD's print/**/<code>.stl and out/<family>/<code>.stl, both in the print pose,
     the replicad one at FreeCAD's tessellation for that part): each watertight, consistently wound, outward and ONE
     body; the same print pose (rotation equal and translation within 1e-4 of the FreeCAD manifest's; the STL bounding
     boxes within the tessellation deflection); the surface distance both ways over every vertex plus SAMPLES
     area-weighted samples. The maximum over those points is a sampled maximum, a lower bound of the Hausdorff
     distance, not a certified one. Limit: the part's tessellation deflection (two meshes of the same B-rep).
  2. the B-rep geometry without the print tessellation: the 0.005 mm tessellations of the two STEP solids that
     parity/brep.py saved in the cache, FINE_VERTICES of each one's vertices (they lie on its B-rep) to the other mesh,
     both ways. Limits: prismatic 0.01 (see LIMITS), swept 0.02 Hausdorff (README "The rules").
A part's build record may say (as the accessories' do): print_budget 'summed' (a swept part: the print-STL maximum
against twice the deflection, two independent tessellations' chord errors added; the mean and the pose stay at one),
inner_shells n (sealed cavities: exactly solids + n closed shells, n of them wound inward). The FreeCAD print pose comes
from its manifest's part entry, else its own report's top-level print_translation (u-holder.json), else (frame A,
'corner') brep.py's, else (ring-holder.json has none) from the FreeCAD print STL itself against its fine mesh.
Negative self-tests, every run, on the family's lightest mesh: the replicad meshes moved 0.02 mm along x, y and z (must breach the pose
and both distances), one triangle removed (watertight), one triangle flipped (winding), an extra solid appended (one
body): each must breach. Any breach exits 1. Parts run in parallel processes. Writes out/<family>/parity-mesh.json.
"""
import hashlib
import json
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

import numpy as np
import trimesh

T0 = time.time()
HERE = Path(__file__).resolve().parent
GEN = HERE.parent
ROOT = GEN.parent                                       # Dowel Wall Storage
CACHE = Path(os.environ.get('DOWEL_REPLICAD_DEPS', Path.home() / '.cache/dowel-replicad')) / 'fine-meshes'
# DOWEL_OUT (another out/, a run beside another): its own fine meshes too, so overlapping runs never share a mesh file
if os.environ.get('DOWEL_OUT'):
    CACHE = CACHE.with_name('fine-meshes-' + __import__('hashlib').sha1(str(Path(os.environ['DOWEL_OUT']).resolve()).encode()).hexdigest()[:10])
SAMPLES, FINE_VERTICES = 10_000, 12_000    # per mesh and way; the exact gate of a prismatic part is the XOR
# mm. Prismatic parts are bound by brep.py's XOR <= 0.001 mm³; their B-rep distance limit is twice the 0.005 fine
# deflection: a vertex of one fine tessellation (on its B-rep) lies up to the other's chord error from its triangles,
# and two parts with different topology (replicad's UnifySameDomain vs FreeCAD's refine) mesh differently (observed
# 0.0050 on clamp-rear at XOR 0). Swept parts: the parity contract's 0.02 Hausdorff.
LIMITS = dict(fine_sampled_max=dict(prismatic=0.01, swept=0.02),
              fine_mean=dict(prismatic=0.0005, swept=0.005),
              print_mean_fraction=0.1,       # print-STL mean distance <= 0.1 x the tessellation deflection
              pose=1e-4)                     # print rotation and translation vs the FreeCAD manifest
SHIFT_NEGATIVE = 0.02      # along x, y and z: a flat plate moved along x alone hardly shows
# Memory (once 9.7 / 10.6 GB process-tree peaks against the 6 GB rule, the largest process 2.2 GB):
# closest_point builds every query point's candidate triangles at once (long sliver triangles: large search boxes,
# many candidates a point), so one print direction held up to 2.3 GB (the Ring holder's, the Soft J hooks'); it is
# asked QUERY_BATCH points at a time (each point's distance is its own: the same distances; 2.2 GB unbatched, 1.8 at
# 4000, 0.8 at 1000, 0.5 at 500, 0.4 at 250 on the Ring holder's), and at most WORKERS task processes run at once
# (was cores - 2 = 16). Each task's peak memory is in the report (tasks[].peak_rss_mb: its worker's peak so far).
QUERY_BATCH = 500
WORKERS = 8


def closest(mesh, pts):
    """trimesh.proximity.closest_point's distances, QUERY_BATCH points a call."""
    pts = np.asarray(pts, dtype=np.float64)
    return np.concatenate([trimesh.proximity.closest_point(mesh, pts[i:i + QUERY_BATCH])[1]
                           for i in range(0, len(pts), QUERY_BATCH)]) if len(pts) else np.zeros(0)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def load():
    return os.getloadavg()[0]


def read(path):
    return trimesh.load_mesh(path, process=True)        # merges the STL's duplicate vertices


def one_way(a, b, seed, samples):
    """Distances from a's surface (vertices + area-weighted samples) to b's surface."""
    pts = np.vstack([a.vertices, trimesh.sample.sample_surface(a, samples, seed=seed)[0]])
    return closest(b, pts)


def vertices_to(a, b, seed, n):
    """Distances from a sample of a's vertices (points on its B-rep) to b's surface."""
    v = a.vertices
    if len(v) > n:
        v = v[np.random.default_rng(seed).choice(len(v), n, replace=False)]
    return closest(b, v)


def stats(d):
    return dict(sampled_max=float(d.max()), mean=float(d.mean()), p95=float(np.percentile(d, 95)), n=int(d.size))


def describe(m):
    lo, hi = m.bounds
    return dict(volume=float(m.volume), area=float(m.area), bbox=[lo.round(6).tolist(), hi.round(6).tolist()],
                triangles=int(len(m.faces)), watertight=bool(m.is_watertight),
                winding_consistent=bool(m.is_winding_consistent), bodies=int(m.body_count))


def mesh_breaches(m, label, solids=1, inner=0):
    out = []
    if not m.is_watertight:
        out.append(f'mesh: {label} not watertight')
    if not m.is_winding_consistent:
        out.append(f'mesh: {label} winding not consistent')
    elif not m.volume > 0:
        out.append(f'mesh: {label} wound inward (volume {m.volume:.3f})')
    if m.body_count != solids + inner:
        out.append(f'body: {label} has {m.body_count} bodies, expected {solids + inner}'
                   + (f' ({solids} solids + {inner} sealed cavities)' if inner else ''))
    elif inner:
        inward = sum(c.volume < 0 for c in m.split(only_watertight=False))
        if inward != inner:
            out.append(f'body: {label} has {inward} inward shells, expected {inner} (its sealed cavities)')
    return out


def meta(fc, rc, deflection, pose, solids=1, inner=0):
    """(record, breaches): both STLs described and checked (watertight, winding, outward, bodies), the print pose."""
    rec = dict(freecad=describe(fc), replicad=describe(rc), deflection=deflection)
    breaches = mesh_breaches(fc, 'FreeCAD STL', solids, inner) + mesh_breaches(rc, 'replicad STL', solids, inner)
    rec['pose_translation_max_abs_diff'] = float(np.abs(np.array(pose[1]) - np.array(pose[3])).max())
    rec['freecad_stl_shift_loose_bbox'] = list(pose[4])
    if list(pose[0]) != list(pose[2]) or rec['pose_translation_max_abs_diff'] > LIMITS['pose']:
        breaches.append(f'pose: rotation {pose[2]} vs {pose[0]}, translation differs by {rec["pose_translation_max_abs_diff"]:.3g}')
    rec['pose_bbox_max_abs_diff'] = float(np.abs(fc.bounds - rc.bounds).max())
    if rec['pose_bbox_max_abs_diff'] > deflection:
        breaches.append(f'pose: STL bounding boxes differ by {rec["pose_bbox_max_abs_diff"]:.3g} > the deflection')
    return rec, breaches


def way(k, a, b, seed, samples=SAMPLES, fine_n=FINE_VERTICES):
    """One direction of one distance: print-STL surface samples, or the fine tessellations' vertices (on the B-rep)."""
    return stats(one_way(a, b, seed, samples) if k == 'print' else vertices_to(a, b, seed, fine_n))


def assemble(rec, breaches, kind, deflection, ways, budget='one'):
    """Add the distances (ways[(k, 'rf' | 'fr')] = stats) to the record and their breaches. budget 'summed': the print
    maximum against twice the deflection (the mean stays at one)."""
    rec['print_budget'] = budget
    limits = dict(print=((2 if budget == 'summed' else 1) * deflection, LIMITS['print_mean_fraction'] * deflection),
                  fine=(LIMITS['fine_sampled_max'][kind], LIMITS['fine_mean'][kind]))
    for key, k in (('print_stl_distance', 'print'), ('brep_fine_mesh_distance', 'fine')):
        rf, fr = ways[(k, 'rf')], ways[(k, 'fr')]
        rec[key] = dict(replicad_to_freecad=rf, freecad_to_replicad=fr, sampled_max=max(rf['sampled_max'], fr['sampled_max']),
                        limits=limits[k])
        for name, d in (('replicad->freecad', rf), ('freecad->replicad', fr)):
            if d['sampled_max'] > limits[k][0]:
                breaches.append(f'{k} distance: {name} sampled max {d["sampled_max"]:.4f} > {limits[k][0]}')
            if d['mean'] > limits[k][1]:
                breaches.append(f'{k} distance: {name} mean {d["mean"]:.5f} > {limits[k][1]}')
    return rec, breaches


def compare(fc, rc, fine_fc, fine_rc, kind, deflection, pose, samples=SAMPLES, fine_n=FINE_VERTICES, solids=1, inner=0):
    """(record, breaches) of one part: the asserted contract, in one process (the negatives). pose: (FreeCAD rotation,
    translation, replicad rotation, translation, FreeCAD STL shift)."""
    rec, breaches = meta(fc, rc, deflection, pose, solids, inner)
    ways = {('print', 'rf'): way('print', rc, fc, 1, samples), ('print', 'fr'): way('print', fc, rc, 2, samples),
            ('fine', 'rf'): way('fine', fine_rc, fine_fc, 1, fine_n=fine_n), ('fine', 'fr'): way('fine', fine_fc, fine_rc, 2, fine_n=fine_n)}
    return assemble(rec, breaches, kind, deflection, ways)


def pose_of(code, b, out_dir, moved_by=(0, 0, 0)):
    """(FreeCAD rotation, translation, replicad rotation, translation, shift of the FreeCAD STL). A manifest without a
    print translation (scripts/build.py's model.json, frame A) gives brep.py's: build.py posed on the loose BoundBox,
    so its STL is shifted onto the optimal-box corner it intended (the shift is recorded) and compared there. The
    accessories' reports: hook-shapes.json lists its parts with their translation (no rotation: upright, [0, 0, 0]),
    u-holder.json has one top-level translation, ring-holder.json none (derived_pose, from the STL)."""
    man = json.loads((ROOT / b['freecad']['manifest']).read_text())
    parts = man.get('parts') or man.get('printable_parts') or {}
    m = parts.get(code) if isinstance(parts, dict) else None
    rc = (b['print_rotation'], [t + d for t, d in zip(b['print_translation'], moved_by)])
    if m is not None and 'print_translation' in m:
        return (m.get('print_rotation', [0, 0, 0]), m['print_translation'], *rc, [0.0, 0.0, 0.0])
    if 'print_translation' in man:
        return (man.get('print_rotation', [0, 0, 0]), man['print_translation'], *rc, [0.0, 0.0, 0.0])
    if b.get('pose') != 'corner':
        return ([0, 0, 0], derived_pose(code, b, out_dir), *rc, [0.0, 0.0, 0.0])
    pose = json.loads((out_dir / f'parity-brep-{code}.json').read_text())['freecad_pose']
    shift = [o - lo for o, lo in zip(pose['translation_optimal'], pose['translation_loose'])]
    return (m['print_rotation'], pose['translation_optimal'], *rc, shift)


_derived = {}


def derived_pose(code, b, out_dir):
    """The FreeCAD print translation of a part whose report gives none: its print STL's bounding-box centre (z: its
    minimum) less its fine mesh's (both of FreeCAD's own STEP solid, the fine one in the clamp-local frame), for an
    upright part (rotation [0, 0, 0]). An independent derivation from FreeCAD's files, compared with the replicad
    STL's computed translation within 1e-4."""
    if code not in _derived:
        fc = read(ROOT / b['freecad']['stl'])
        fine = read(CACHE / out_dir.name / f'freecad-{code}.stl')
        lo, hi, flo, fhi = fc.bounds[0], fc.bounds[1], fine.bounds[0], fine.bounds[1]
        _derived[code] = [float((lo[0] + hi[0] - flo[0] - fhi[0]) / 2), float((lo[1] + hi[1] - flo[1] - fhi[1]) / 2),
                          float(lo[2] - flo[2])]
    return _derived[code]


def paths(family, code, b, out_dir):
    fine = {src: CACHE / family / f'{src}-{code}.stl' for src in ('freecad', 'replicad')}
    step = out_dir.parent / b['step']
    for p in fine.values():
        if not p.exists() or p.stat().st_mtime < step.stat().st_mtime:
            raise SystemExit(f'{p} missing or older than {step}: run parity/brep.py --family {family} first')
    return ROOT / b['freecad']['stl'], out_dir.parent / b['stl'], fine


def query_points(a, kind, seed, samples=SAMPLES, fine_n=FINE_VERTICES):
    """One direction's points on a, exactly as one_way / vertices_to choose them, and the face of a each lies on."""
    vface = np.empty(len(a.vertices), int)
    vface[a.faces.ravel()] = np.repeat(np.arange(len(a.faces)), 3)
    if kind == 'print':
        pts, faces = trimesh.sample.sample_surface(a, samples, seed=seed)
        return np.vstack([a.vertices, pts]), np.concatenate([vface, faces])
    idx = np.arange(len(a.vertices))
    if len(idx) > fine_n:
        idx = np.random.default_rng(seed).choice(len(idx), fine_n, replace=False)
    return a.vertices[idx], vface[idx]


def specimens(m, n):
    """The n separate specimens of a coupon plate's mesh: per specimen its faces, ordered as brep.py orders them (by the
    centre of its box, x then y), and its box."""
    labels = trimesh.graph.connected_component_labels(m.face_adjacency, node_count=len(m.faces))
    comps = [np.flatnonzero(labels == k) for k in range(labels.max() + 1)]
    if len(comps) != n:
        raise RuntimeError(f'{len(comps)} separate bodies, expected {n} specimens')
    boxes = [(m.vertices[m.faces[f].ravel()].min(axis=0), m.vertices[m.faces[f].ravel()].max(axis=0)) for f in comps]
    order = sorted(range(n), key=lambda k: (round(float((boxes[k][0][0] + boxes[k][1][0]) / 2), 3),
                                            round(float((boxes[k][0][1] + boxes[k][1][1]) / 2), 3)))
    label_rank = np.empty(n, int)
    label_rank[order] = np.arange(n)
    return [comps[k] for k in order], [boxes[k] for k in order], label_rank[labels]


def split_dir(out_dir, code):
    d = CACHE / out_dir.name / f'split-{code}'
    d.mkdir(parents=True, exist_ok=True)
    return d


def split_prepare(code, b, out_dir, kind, src, m):
    """Wave 1 of a heavy coupon plate, one mesh (print or fine, FreeCAD's or replicad's): read once, split into its
    specimens (faces, boxes), saved with the query points of the direction it is the source of (replicad: 'rf', seed 1;
    FreeCAD: 'fr', seed 2), exactly the points way() takes, and the specimen of each."""
    _, boxes, rank = specimens(m, b['expected_solids'])
    pts, faces = query_points(m, kind, 1 if src == 'replicad' else 2)
    d = split_dir(out_dir, code)
    (d / f'{kind}-{src}.key').unlink(missing_ok=True)              # its key is written only once it is complete
    np.savez(d / f'{kind}-{src}.npz', vertices=m.vertices, faces=m.faces, rank=rank,
             boxes=np.array(boxes), points=pts, point_rank=rank[faces])
    return len(pts)


def specimen_way(code, out_dir, kind, way_, i, shift=None, chunk=(0, 1)):
    """Wave 2: specimen i's share of one direction: the direction's points on the source's specimen i (wave 1's, the
    same points as way()) against the target's specimen i only (a third of the triangles to search). Exact, not an
    estimate: a point keeps that distance only where it is no larger than its distance to the box of every other
    specimen of the target (no larger than its distance to that specimen); any other point is measured against the whole
    target. `shift`: the points moved (the split path's negative); `chunk` (k, n): the k-th of n equal runs of those
    points. Returns (the points' indices in the whole direction, their distances, how many needed the whole target)."""
    d = split_dir(out_dir, code)
    src, dst = ('replicad', 'freecad') if way_ == 'rf' else ('freecad', 'replicad')
    a, z = np.load(d / f'{kind}-{src}.npz'), np.load(d / f'{kind}-{dst}.npz')
    mine = np.array_split(np.flatnonzero(a['point_rank'] == i), chunk[1])[chunk[0]]
    p = a['points'][mine] + (shift if shift is not None else 0)
    faces = z['faces'][z['rank'] == i]
    used, local = np.unique(faces, return_inverse=True)            # the specimen alone: only its own vertices
    target = trimesh.Trimesh(z['vertices'][used], local.reshape(-1, 3), process=False)
    dist = closest(target, p)
    lower = np.full(len(p), np.inf)
    for j, (lo, hi) in enumerate(z['boxes']):
        if j != i:
            lower = np.minimum(lower, np.linalg.norm(np.maximum(0, np.maximum(lo - p, p - hi)), axis=1))
    far = np.flatnonzero(dist > lower)
    if len(far):
        whole = trimesh.Trimesh(z['vertices'], z['faces'], process=False)
        dist[far] = closest(whole, p[far])
    return mine, dist, len(far)


def split_specimens(b):
    """A coupon plate with heavy meshes: its distances run per specimen (separate solids, no sealed cavities)."""
    return b.get('expected_solids', 1) > 1 and not b.get('inner_shells', 0) and b.get('stl_triangles', 0) > 50_000


def run_task(job):
    """One part's share of the comparison, in its own process (the parts' five tasks run in parallel): 'meta' (the STLs
    checked, the pose) or one distance direction ('print' | 'fine', 'rf' | 'fr'), same seeds and samples as compare();
    a heavy coupon plate's directions per specimen (k, way, i)."""
    family, code, b, out_dir, task, pose = job                     # the pose: once per part, in the parent (pose_of)
    t = time.time()
    fc_path, rc_path, fine = paths(family, code, b, out_dir)
    if task[0] == 'split':                                         # wave 1 of a heavy coupon plate: one mesh
        _, kind, src = task
        path = {'print': {'freecad': fc_path, 'replicad': rc_path}, 'fine': fine}[kind][src]
        # the split depends only on the mesh's bytes, this code, the shift and the specimen count: reused when all equal
        h = hashlib.sha256(path.read_bytes())
        h.update(Path(__file__).read_bytes())
        h.update(json.dumps([pose[4] if kind == 'print' and src == 'freecad' else [0, 0, 0], b['expected_solids']]).encode())
        key, keyfile = h.hexdigest(), split_dir(out_dir, code) / f'{kind}-{src}.key'
        if keyfile.exists() and keyfile.read_text() == key and (split_dir(out_dir, code) / f'{kind}-{src}.npz').exists():
            return code, task, 'cached', time.time() - t
        m = read(path)
        if kind == 'print' and src == 'freecad':
            m.apply_translation(pose[4])
        n = split_prepare(code, b, out_dir, kind, src, m)
        keyfile.write_text(key)
        return code, task, n, time.time() - t
    if task[0] in ('print', 'fine') and len(task) == 4:            # wave 2: one specimen's (chunk of a) direction
        return code, task, specimen_way(code, out_dir, task[0], task[1], task[2], chunk=(task[3], PRINT_CHUNKS if task[0] == 'print'
                                                                                            else 1)), time.time() - t
    if task[0] == 'split-negative':                                # the split path must fail a moved specimen
        shift = np.array([SHIFT_NEGATIVE] * 3)
        return code, task, stats(specimen_way(code, out_dir, task[1], 'rf', 0, shift)[1]), time.time() - t
    if task == 'meta' or task[0] == 'print':
        fc, rc = read(fc_path), read(rc_path)
        fc.apply_translation(pose[4])
        if task == 'meta':
            rec, breaches = meta(fc, rc, b['mesh']['tolerance'], pose, b.get('expected_solids', 1), b.get('inner_shells', 0))
            rec['freecad']['file_bytes'], rec['replicad']['file_bytes'] = fc_path.stat().st_size, rc_path.stat().st_size
            return code, task, (rec, breaches), time.time() - t
        a, z = (rc, fc) if task[1] == 'rf' else (fc, rc)
    else:
        ff, fr = read(fine['freecad']), read(fine['replicad'])
        a, z = (fr, ff) if task[1] == 'rf' else (ff, fr)
    return code, task, way(task[0], a, z, 1 if task[1] == 'rf' else 2), time.time() - t


def task(job):
    """run_task, with its worker's peak resident memory so far in bytes (the task's upper bound)."""
    import resource
    return (*run_task(job), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


TASKS = ['meta', ('print', 'rf'), ('print', 'fr'), ('fine', 'rf'), ('fine', 'fr')]


PRINT_CHUNKS = 3       # a heavy coupon plate's print directions (every vertex + 10 000 samples) in 3 runs a specimen


def tasks_of(b, kind=None):
    """A part's tasks: the meta and its four directions. A heavy coupon plate's: the meta and each mesh split once
    (kind None), then, once the meshes of `kind` are split, that kind's directions per specimen (the print ones in runs)
    and the split path's negative."""
    if not split_specimens(b):
        return TASKS if kind is None else []
    if kind is None:
        return ['meta'] + [('split', k, src) for k in ('print', 'fine') for src in ('freecad', 'replicad')]
    runs = PRINT_CHUNKS if kind == 'print' else 1
    return [(kind, w, i, r) for w in ('rf', 'fr') for i in range(b['expected_solids']) for r in range(runs)] + [('split-negative', kind)]


def gather(parts):
    """A heavy coupon plate's per-specimen shares put back in the whole direction's point order: the very distances
    way() computes, their stats."""
    out = {}
    for task, value in parts.items():
        if isinstance(task, tuple) and task[0] in ('split', 'split-negative'):
            continue
        if isinstance(task, tuple) and len(task) == 4:
            out.setdefault(task[:2], []).append(value)
        else:
            out[task] = value
    for key, shares in [(k, v) for k, v in out.items() if isinstance(v, list)]:
        n = sum(len(m) for m, _, _ in shares)
        d = np.full(n, np.nan)
        for m, x, _ in shares:
            d[m] = x
        if np.isnan(d).any():
            raise RuntimeError(f'{key}: a point of the direction was not measured')
        out[key] = dict(stats(d), specimens=len(shares), measured_whole=int(sum(f for _, _, f in shares)))
    return out


def negatives(family, code, b, out_dir):
    """Each broken copy of the replicad meshes must breach the named kinds of the contract."""
    fc_path, rc_path, fine = paths(family, code, b, out_dir)
    fc, rc, fine_fc, fine_rc = read(fc_path), read(rc_path), read(fine['freecad']), read(fine['replicad'])
    fc.apply_translation(pose_of(code, b, out_dir)[4])
    solids, inner = b.get('expected_solids', 1), b.get('inner_shells', 0)
    moved, fine_moved = rc.copy(), fine_rc.copy()
    shift = [SHIFT_NEGATIVE] * 3
    moved.apply_translation(shift); fine_moved.apply_translation(shift)
    flipped = rc.faces.copy(); flipped[0] = flipped[0][::-1]
    cube = trimesh.creation.box(extents=(1, 1, 1)); cube.apply_translation(rc.bounds[1] + 5)
    out = {}
    variants = {
        f'{code} moved {SHIFT_NEGATIVE} mm along x, y, z': (lambda: compare(fc, moved, fine_fc, fine_moved, b['parity'],
            b['mesh']['tolerance'], pose_of(code, b, out_dir, shift), SAMPLES // 5, FINE_VERTICES // 5,
            solids, inner)[1], {'pose', 'print distance', 'fine distance'}),
        f'{code} with one triangle removed': (lambda: mesh_breaches(trimesh.Trimesh(rc.vertices, rc.faces[1:], process=False),
                                                                  'replicad STL', solids, inner), {'mesh'}),
        f'{code} with one triangle flipped': (lambda: mesh_breaches(trimesh.Trimesh(rc.vertices, flipped, process=False),
                                                                  'replicad STL', solids, inner), {'mesh'}),
        f'{code} with an extra solid': (lambda: mesh_breaches(trimesh.util.concatenate([rc, cube]), 'replicad STL', solids, inner),
                                        {'body'}),
    }
    for label, (run, required) in variants.items():
        breaches = run()
        kinds = {x.split(':')[0] for x in breaches}
        out[label] = dict(required=sorted(required), breach_kinds=sorted(kinds), failed_as_required=required <= kinds,
                          breaches=breaches[:6])
    return out


def main():
    family = arg('--family', None)
    if not family:
        sys.exit('usage: mesh.py --family <id> [--out out]')
    out_dir = Path(arg('--out', os.environ.get('DOWEL_OUT', GEN / 'out'))).resolve() / family
    build = json.loads((out_dir / 'build.json').read_text())
    if '--merge' in sys.argv:
        return merge(family, out_dir, build, arg('--merge', '').split(','))
    only = arg('--parts', '').split(',') if '--parts' in sys.argv else None
    if only is not None and (not [c for c in only if c] or [c for c in only if c not in build['parts']]):   # a run of nothing is never a pass
        sys.exit(f"FAIL mesh {family} --parts {','.join(only)}: not a part of {family}: {[c for c in only if c not in build['parts']]}; its parts: {', '.join(build['parts'])}")
    tag = arg('--tag', 'parts')
    print(f'{family}: Ø{build["rod_d"]}, trimesh {trimesh.__version__}, load {load():.1f}', flush=True)
    report = dict(family=family, limits=LIMITS, parts={}, load_1min_start=load())
    failed = {}
    # Shared-feature entries (clipped regions of a FreeCAD part) have no print STL of their own: B-rep only.
    parts = {c: b for c, b in build['parts'].items() if not b.get('feature') and (only is None or c in only)}
    ready = {c: b for c, b in parts.items() if b.get('ok') and b.get('freecad')}
    for c in set(parts) - set(ready):
        failed[c] = ['not built or no FreeCAD original']
    # every part's five tasks in parallel (up to WORKERS processes), the negatives in this process meanwhile
    jobs = [(c, b, task) for c, b in ready.items() for task in tasks_of(b)]
    later = {(c, k): [(c, b, task) for task in tasks_of(b, k)] for c, b in ready.items() for k in ('print', 'fine') if tasks_of(b, k)}
    n_later = sum(len(v) for v in later.values())
    with ProcessPoolExecutor(max_workers=max(1, min(len(jobs) + n_later, WORKERS, (os.cpu_count() or 4) - 2))) as pool:
        poses = {c: pose_of(c, b, out_dir) for c, b in ready.items()}
        futures = [pool.submit(task, (family, c, b, out_dir, t, poses[c])) for c, b, t in jobs]
        t = time.time()
        code = min(ready, key=lambda c: ready[c]['stl_triangles'])
        report['negative_self_tests'] = negatives(family, code, ready[code], out_dir)
        neg_s = time.time() - t
        # a heavy coupon plate's specimen tasks of a kind, as soon as that kind's two meshes are split
        splits = {key: [f for f, (c, _, task) in zip(futures, jobs) if (c, task[1] if task[0] == 'split' else None) == key]
                  for key in later}
        while later:
            ready_keys = [key for key in later if all(f.done() for f in splits[key])]
            if not ready_keys:
                wait([f for key in later for f in splits[key]], return_when=FIRST_COMPLETED)
                continue
            for key in ready_keys:
                for f in splits[key]:
                    f.result()                                     # a failed split stops the run here, loudly
                futures += [pool.submit(task, (family, c, b, out_dir, t, poses[c])) for c, b, t in later.pop(key)]
        done = {}
        for f in futures:
            c, t, value, secs, rss = f.result()
            done.setdefault(c, {})[t] = value
            done[c].setdefault('_seconds', []).append(secs)
            # the timeline: each task's end (since this run's start), length and peak memory, for the record
            report.setdefault('tasks', []).append(dict(part=c, task=str(t), end_s=round(time.time() - T0, 1), seconds=round(secs, 1),
                                                       peak_rss_mb=round(rss / 1048576)))
    results = {}
    for c, b in ready.items():
        neg = {t[1]: v for t, v in done[c].items() if isinstance(t, tuple) and t[0] == 'split-negative'}
        if neg:
            # the per-specimen path on specimen 1's points moved 0.02 mm along x, y, z must breach both distances
            # (the maximum or the mean, against the same limits as the part's own)
            dfl = b['mesh']['tolerance']
            lim = dict(print=((2 if b.get('print_budget') == 'summed' else 1) * dfl, LIMITS['print_mean_fraction'] * dfl),
                       fine=(LIMITS['fine_sampled_max'][b['parity']], LIMITS['fine_mean'][b['parity']]))
            kinds = sorted(f'{k} distance' for k, r in neg.items() if r['sampled_max'] > lim[k][0] or r['mean'] > lim[k][1])
            report['negative_self_tests'][f'{c} per-specimen path, specimen 1 moved {SHIFT_NEGATIVE} mm along x, y, z'] = dict(
                required=['fine distance', 'print distance'], breach_kinds=kinds,
                failed_as_required=kinds == ['fine distance', 'print distance'],
                breaches=[f"{k}: max {r['sampled_max']:.4f}, mean {r['mean']:.5f} (limits {lim[k]})" for k, r in neg.items()])
        done[c] = {**gather({k: v for k, v in done[c].items() if k != '_seconds'}), '_seconds': done[c]['_seconds']}
        rec, breaches = done[c]['meta']
        rec, breaches = assemble(rec, breaches, b['parity'], b['mesh']['tolerance'], {k: v for k, v in done[c].items()
                                                                                       if isinstance(k, tuple)},
                                 b.get('print_budget', 'one'))
        rec['breaches'], rec['seconds'], rec['load_1min_end'] = breaches, round(max(done[c]['_seconds']), 1), load()
        results[c] = rec
    for c in ready:
        rec = results[c]
        report['parts'][c] = rec
        if rec['breaches']:
            failed[c] = rec['breaches']
        print(f"{'PASS' if not rec['breaches'] else 'FAIL'} {family} {c}: print-STL sampled max "
              f"{rec['print_stl_distance']['sampled_max']:.4f} mm (limit {rec['print_stl_distance']['limits'][0]:g}"
              f"{', summed' if rec['print_budget'] == 'summed' else ''}), B-rep sampled max "
              f"{rec['brep_fine_mesh_distance']['sampled_max']:.4f} mm, pose {rec['pose_translation_max_abs_diff']:.1e}, "
              f"{rec['replicad']['triangles']} / {rec['freecad']['triangles']} triangles ({rec['seconds']:.1f} s, "
              f"load {rec['load_1min_end']:.1f})", flush=True)
        for x in rec['breaches'][:8]:
            print('    ' + x)
    for label, r in report['negative_self_tests'].items():
        print(f"{'PASS' if r['failed_as_required'] else 'FAIL'} negative self-test, {label}: breaches {r['breach_kinds']} "
              f"(required {r['required']})")
        if not r['failed_as_required']:
            failed['negative: ' + label] = r['breaches']
    print(f'negative self-tests ({neg_s:.1f} s, alongside the parts)')
    report['status'] = 'FAIL' if failed else 'PASS'
    report['seconds'] = round(time.time() - T0, 1)
    report['load_1min_end'] = load()
    name = 'parity-mesh.json' if only is None else f'parity-mesh-{tag}.json'
    (out_dir / name).write_text(json.dumps(report, indent=1) + '\n')
    print(f"{report['status']} parity-mesh {family}: {len(report['parts'])} parts -> {out_dir / name} "
          f"({report['seconds']:.1f} s, load {load():.1f})")
    if failed:
        sys.exit(1)


def merge(family, out_dir, build, tags):
    """parity-mesh.json from the split reports: every printed part of the build in exactly one, every one PASS."""
    reports = [json.loads((out_dir / f'parity-mesh-{t}.json').read_text()) for t in tags]
    parts = {c: r for rep in reports for c, r in rep['parts'].items()}
    want = {c for c, b in build['parts'].items() if not b.get('feature') and b.get('freecad')}
    missing = sorted(want - set(parts))
    negs = {k: v for rep in reports for k, v in rep['negative_self_tests'].items()}
    status = 'PASS' if not missing and all(rep['status'] == 'PASS' for rep in reports) else 'FAIL'
    report = dict(family=family, limits=LIMITS, parts=parts, negative_self_tests=negs, merged_from=tags, status=status,
                  missing=missing, seconds=max(rep['seconds'] for rep in reports), load_1min_end=load())
    (out_dir / 'parity-mesh.json').write_text(json.dumps(report, indent=1) + '\n')
    print(f"{status} parity-mesh {family}: {len(parts)} parts from {', '.join(tags)}"
          + (f"; missing {', '.join(missing)}" if missing else '') + f" -> {out_dir / 'parity-mesh.json'}")
    if status != 'PASS':
        sys.exit(1)


if __name__ == '__main__':
    main()

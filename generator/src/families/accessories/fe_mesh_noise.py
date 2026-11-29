"""The U FE's mesh variation: the generic front load's spreading (d40, d70) of one geometry on other meshes of it.

    FreeCAD python -B fe_mesh_noise.py [--seeds 16] <specimen.step> [...]     (after check-u-holder.sh: out/holders/)

Each specimen is meshed SEEDS times by the production mesher with gmsh's Mesh.RandomSeed 1..SEEDS (seed 1 is gmsh's
default: the production mesh; the same algorithm and element size, another seed another tet mesh of the same solid)
and solved for the generic front load. The spread of d40 / d70 over those meshes is what the model cannot resolve:
holder_check.py's MESH_TOL (the spreading limit's tolerance) is the widest relative range measured here, rounded up.
Writes out/holders/fe-mesh-noise.json (ignored). A study, not a gate (about 3 s a solve).
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_runtime  # noqa: E402,F401
import u_holder as U  # noqa: E402
import Part  # noqa: E402

seeds = int(sys.argv[sys.argv.index('--seeds') + 1]) if '--seeds' in sys.argv else 16
paths = [Path(a) for a in sys.argv[1:] if a.endswith('.step')]
out = dict(model='u_holder.fe_report, generic-front/none, production mesher with Mesh.RandomSeed 1..N', seeds=seeds,
           specimens={})
t0 = time.time()
for path in paths:
    rec = json.loads(path.with_suffix('.json').read_text())
    u = rec['requested']['u']
    d = dict(U.DESIGN, pocket_w=u['pocketWidth'], opening=u['mouthGap'], pocket_d=u['pocketDepth'],
             back_y=U.PF + u['standOff'], height=u['height'])
    shape, rows = Part.read(str(path)), []
    for seed in range(1, seeds + 1):
        fe = U.fe_report(shape, d, cases=('generic-front',), mus=('none',), seed=seed)
        c = fe['cases']['generic-front/none']
        rows.append(dict(seed=seed, nodes=fe['nodes'], d40=c['d40'], d70=c['d70']))
        print(path.stem, rows[-1], flush=True)
    stat = {}
    for k in ('d40', 'd70'):
        v = [r[k] for r in rows]
        stat[k] = dict(production=v[0], min=min(v), max=max(v), range=max(v) - min(v), sd=statistics.stdev(v),
                       range_pct=100 * (max(v) - min(v)) / v[0], max_dev_from_production=max(abs(x - v[0]) for x in v))
    out['specimens'][path.stem] = dict(dimensions=u, meshes=rows, stats=stat)
widest = max(s['stats'][k]['range_pct'] for s in out['specimens'].values() for k in ('d40', 'd70'))
out.update(widest_range_pct=widest, seconds=round(time.time() - t0, 1))
(Path(os.environ.get('DOWEL_OUT', ROOT / 'generator/out')) / 'holders/fe-mesh-noise.json').write_text(json.dumps(out, indent=1) + '\n')
print(f'widest relative range {widest:.3f} % over {seeds} meshes each ({out["seconds"]} s)')

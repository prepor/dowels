"""The drawing check of the six hero drawings, without drawing them again: no rod line drawn over a held object, and
its negative (rod 5's lines drawn over everything) caught on both "In use" drawings.

    DOWELS_OCCLUSION_CACHE=<dir> python pipeline/occlusion.py          (check.sh)

It runs build.occlusion_check, the build's own check, on what the build left in DOWELS_OCCLUSION_CACHE for each
drawing (build.occlusion_cache: the raster, the drawn lines, the view and the camera). Each cache is tied to its
drawing by sha256: a drawing on the page (assets/svg/hero-*.svg) that is not the one the cache was made with fails,
as does a missing cache; sh build.sh rebuilds the drawings and their caches. Negatives: the use-state check's
own (rod 5), and the "In use" cache held against "The frame" drawing (must be refused). Prints the time of every step.
"""
import hashlib, json, os, sys, tempfile, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
SVG = HERE.parent / 'assets' / 'svg'
CACHE = Path(os.environ['DOWELS_OCCLUSION_CACHE'])
DRAWINGS = [(sc, st) for st in ('use', 'system', 'frame') for sc in ('room', 'room_m')]
T0 = time.time()


def step(msg, t):
    print(f'  [{time.time() - t:5.1f} s] {msg}', flush=True)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


t = time.time()
caches = {}
for sc, st in DRAWINGS:
    f = CACHE / f'hero-{sc}-{st}.npz'
    if f.exists():
        caches[sc, st] = np.load(f)
        caches[sc, st] = dict(caches[sc, st], meta=json.loads(str(caches[sc, st]['meta'])))
# build.py reads its extract at import: here only the cameras, from the caches (no layers: nothing is drawn)
tmp = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
json.dump({c['meta']['scene']: c['meta']['raw'] for c in caches.values()}, tmp)
tmp.close()
os.environ['DOWELS_RAW'] = tmp.name
sys.path.insert(0, str(HERE))
import draw
import scenes
import build
os.unlink(tmp.name)
step(f'{len(caches)} of {len(DRAWINGS)} caches loaded from {CACHE}', t)

ok = True
for (sc, st) in DRAWINGS:
    t = time.time()
    name = f'hero-{sc}-{st}'
    c = caches.get((sc, st))
    if c is None:
        print(f'    {name}: NO CACHE in {CACHE} (sh build.sh makes it)', flush=True)
        ok = False
        continue
    m = c['meta']
    if m['svg_sha256'] != sha(SVG / f'{name}.svg'):
        print(f'    {name}: STALE, the drawing on the page is not the one the cache was made with (sha256 '
              f'{sha(SVG / f"{name}.svg")[:12]}, cache {m["svg_sha256"][:12]}): rebuild it, sh build.sh', flush=True)
        ok = False
        continue
    # the raster as draw.Raster left it: per pixel its triangle and depth, per triangle its part and normal
    R = object.__new__(draw.Raster)
    R.ss, R.persp, R.parts_meta = m['ss'], m['persp'], m['parts_meta']
    R.tri, R.depth, R.normals, R.part_of_tri = c['tri'], c['depth'], c['normals'], c['part_of_tri']
    R.H, R.W = R.tri.shape
    R.part = np.where(R.tri >= 0, R.part_of_tri[np.maximum(R.tri, 0)], -1)
    R.normal = R.normals[np.maximum(R.tri, 0)]
    R.normal[R.tri < 0] = 0
    lines = np.split(c['pts'], np.cumsum(c['lens'])[:-1]) if len(c['lens']) else []
    with scenes.hero():                                  # as the build draws it: the page's hero layout
        try:
            build.occlusion_check(sc, st, draw.View(*m['view']), R, lines)
        except SystemExit as e:
            print(f'    {name}: {e}', flush=True)
            ok = False
    step(f'{name}: occlusion check on the drawing on the page (sha256 {m["svg_sha256"][:12]})', t)

# negative: a cache held against another drawing is refused
t = time.time()
c = caches.get(('room', 'use'))
refused = c is not None and c['meta']['svg_sha256'] != sha(SVG / 'hero-room-frame.svg')
print(f'    negative, the "In use" cache against "The frame" drawing: {"refused" if refused else "MISSED"}', flush=True)
ok &= refused
step('stale-cache negative', t)
print(f'occlusion: {"OK" if ok else "FAIL"} ({time.time() - T0:.1f} s)')
sys.exit(0 if ok else 1)

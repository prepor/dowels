"""What the "In use" drawings show: every raster pixel by the part it belongs to (bare wall, door and switch, floor,
skirting, the system and its held objects), the system's bounding box, and the rods' share of the frame height.

    DOWELS_RAW=raw_a.json:raw_b.json python shares.py v1 v1b v1b-tall        -> build/v1b_shares.json

The raster is the drawings' own (draw.Raster, big triangles split as the variant drawings are), one sample a pixel.
The page fades each drawing's edges (a CSS mask); the shares are of the drawing itself.
"""
import json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'pipeline'))
sys.path.insert(0, str(HERE))
import numpy as np
import draw
import scenes
import variants as V

DOOR = {'doorleaf', 'casing-l', 'casing-r', 'casing-top', 'lining-l', 'lining-r', 'lining-top', 'rosette', 'neck', 'lever',
        'escutcheon', 'hinge0', 'hinge1', 'switch-plate', 'switch-rocker'}


def load(paths):
    raw = {}
    for p in paths:
        raw.update(json.loads(Path(p).read_text()))
    return raw


def shares(raw, scene, cam, kind, v):
    s, x0, y1, W, H = V.frame(cam, kind)
    L = raw[scene]['layers']['use']
    r = draw.Raster(L['parts'], draw.View(s, x0, y1, W, H), 1, persp=L.get('persp'))
    ids = [p.get('id', '') for p in L['parts']]
    cls = np.array([1 if k in ('backwall', 'sidewall', 'farwall') else 3 if k in DOOR else 4 if k == 'floor' else
                    5 if k == 'ceiling' else 6 if k.startswith('skirt') else 0 for k in ids] + [2])
    c = cls[r.part]                                         # a pixel showing nothing (part -1) -> class 2
    n = c.size
    pct = lambda m: round(100 * float(m.sum()) / n, 1)
    sysm = c == 0
    rows, cols = np.where(sysm.any(1))[0], np.where(sysm.any(0))[0]
    box = (rows.max() - rows.min() + 1) * (cols.max() - cols.min() + 1) / n
    st = V.stats(cam, (s, x0, y1, W, H), v.get('layout'), v['room'])
    return dict(system_bbox=round(100 * box, 1), system_pixels=pct(sysm), bare_wall=pct(c == 1),
                door_and_switch=pct(c == 3), floor=pct(c == 4), skirting=pct(c == 6), ceiling=pct(c == 5),
                nothing=pct(c == 2), rods_pct_of_height=st['rods_pct_of_height'], f35_mm=st['f35_mm'], size=[W, H])


if __name__ == '__main__':
    t0 = time.time()
    draw.SPLIT_PX = 400.0
    raw = load(os.environ['DOWELS_RAW'].split(':'))
    out = {}
    for name in sys.argv[1:] or ['v1', 'v1b', 'v1b-tall']:
        v = V.VARIANTS[name]
        for kind in ('desktop', 'phone'):
            src = name if kind == 'desktop' else (v.get('phone_from') or name)
            vv = V.VARIANTS[src]
            scene = src + ('_m' if kind == 'phone' else '')
            t = time.time()
            with scenes.variant(**vv.get('layout', {})):
                out[f'{name}/{kind}'] = shares(raw, scene, vv[kind], kind, vv)
            print(f'  [{time.time() - t:5.1f} s] {name}/{kind}: {json.dumps(out[f"{name}/{kind}"])}', flush=True)
    f = HERE / 'build' / 'v1b_shares.json'
    old = json.loads(f.read_text()) if f.exists() else {}
    f.write_text(json.dumps(dict(old, **out), indent=1))
    print(f'shares: {len(out)} drawings -> build/v1b_shares.json ({time.time() - t0:.1f} s)')

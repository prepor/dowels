"""Find exact resting positions for hero objects on real CAD solids and write pipeline/settle.json.

    DOWELS_HERE=pipeline DOWELS_SPEC=spec.json freecadcmd pipeline/settle.py

Solves by bisection:
  racket_t, racket_s   vertical offset of each racket throat resting on the U holder rims
  bcap_y, bcap_tilt,   baseball cap hanging by its strap on the Horn, tilted until it contacts
  bcap                 the first object behind it
"""
import json, os, sys, time
sys.argv = [sys.argv[0]]
HERE = os.environ['DOWELS_HERE']
SPEC = json.load(open(os.environ['DOWELS_SPEC']))
exec(open(os.path.join(HERE, 'fc_extract.py')).read().split("only = [x for x")[0])
sys.path.insert(0, HERE)
import scenes
import FreeCAD as App

t0 = time.time()
parts = SPEC['scenes']['room']['layers']['use']['own']
by_id = {}
for p in parts:
    by_id.setdefault(p.get('grp'), []).append(p)


def group(g):
    ss = [solid(p) for p in by_id[g]]
    return ss[0] if len(ss) == 1 else Part.makeCompound(ss)


def rest(moving, support, lo, hi, axis=(0, 0, 1), iters=22):
    """Lowest offset in [lo, hi] (lo overlapping, hi free) at which moving clears support."""
    def cut(d):
        m = moving.copy()
        m.translate(App.Vector(*[c * d for c in axis]))
        return contact(m, support)[0] > 1e-3
    assert cut(lo) and not cut(hi), f'bad bracket {lo} .. {hi}'
    for _ in range(iters):
        mid = (lo + hi) / 2
        if cut(mid):
            lo = mid
        else:
            hi = mid
    return hi


old = json.loads(scenes.SETTLE_FILE.read_text()) if scenes.SETTLE_FILE.exists() else {}
out = dict(old)
holder = group('acc7')
for name in scenes.RACKETS:
    r = group(name)
    d = rest(r, holder, -6.0, 6.0)
    out[name] = round(scenes.SETTLE[name] + d + 0.05, 3)
    print(f'  [{time.time() - t0:5.1f} s] {name}: rests {d:+.2f} mm from its guess', flush=True)

horn = [solid(p) for p in by_id['acc1'] if p.get('id') == 'hook-horn-45'][0]
zh = scenes.WALL_SET[1][1]
zone = App.BoundBox(240, -30, zh - 360, 520, 260, zh + 80)
behind = {}
for p in SPEC['scenes']['room']['layers']['use']['own']:
    if p.get('grp') == 'cap' or p.get('id') == 'hook-horn-45' or p.get('mat') in ('floor', 'frame'):
        continue
    so = solid(p)
    if so.BoundBox.intersect(zone):
        behind.setdefault(p.get('grp') if p.get('grp') != 'room' else p.get('id'), []).append(so)
behind = {k: (v[0] if len(v) == 1 else Part.makeCompound(v)) for k, v in behind.items()}
print(f'  [{time.time() - t0:5.1f} s] bcap: {len(behind)} objects it could swing against: {sorted(behind)}', flush=True)


def cap_at(tilt, y=None):
    scenes.SETTLE['bcap_tilt'], scenes.SETTLE['bcap'] = tilt, 0.0
    if y is not None:
        scenes.SETTLE['bcap_y'] = y
    c = solid(scenes.bcap_part()[0])

    def cut(dz):
        m = c.copy()
        m.translate(App.Vector(0, 0, dz))
        return contact(m, horn)[0] > 1e-3

    dz = 24.0
    while not cut(dz - 2.0) and dz > -10:
        dz -= 2.0
    lo_, hi_ = dz - 2.0, dz
    assert cut(lo_) and not cut(hi_), 'no rest height on the hook'
    for _ in range(8):
        mid = (lo_ + hi_) / 2
        if cut(mid):
            lo_ = mid
        else:
            hi_ = mid
    c.translate(App.Vector(0, 0, hi_))
    return c, hi_


ys = {y: cap_at(0.0, y)[1] for y in [52.5 + 3 * i for i in range(12)]}
y0 = min(ys, key=ys.get)
for y in (y0 - 1.5, y0 + 1.5):
    ys[y] = cap_at(0.0, y)[1]
y_best = min(ys, key=ys.get)
scenes.SETTLE['bcap_y'] = out['bcap_y'] = y_best
print(f'  [{time.time() - t0:5.1f} s] bcap: strap at y {y_best:.1f} sits lowest on the Horn '
      f'(rest {ys[y_best]:+.2f} mm)', flush=True)


def touching(c):
    return [k for k, so in behind.items() if contact(c, so)[0] > 1e-3]


lo, hi = 0.0, -20.0
assert not touching(cap_at(lo)[0]), f'the cap touches {touching(cap_at(lo)[0])} even hanging plumb'
assert touching(cap_at(hi)[0]), 'bad tilt bracket'
for _ in range(11):
    mid = (lo + hi) / 2
    if touching(cap_at(mid)[0]):
        hi = mid
    else:
        lo = mid
first = touching(cap_at(hi)[0])
c, d = cap_at(lo)
out['bcap_tilt'], out['bcap'], out['bcap_contact'] = round(lo, 4), round(d + 0.03, 3), first[0]
gaps = {k: round(gap(c, so), 2) for k, so in behind.items()}
print(f'  [{time.time() - t0:5.1f} s] bcap: swung {lo:.2f} deg toward the wall, first contact {first} '
      f'({gaps[first[0]]:.2f} mm), rests {d:+.2f} mm on the Horn; gaps {gaps}', flush=True)

scenes.SETTLE_FILE.write_text(json.dumps(out, indent=1))
print(f'settle: wrote {scenes.SETTLE_FILE.name} ({time.time() - t0:.1f} s)', flush=True)
os._exit(0)

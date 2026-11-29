"""Find where things come to rest on the real solids, and write pipeline/settle.json for scenes.py.

    DOWELS_HERE=pipeline DOWELS_SPEC=spec.json freecadcmd pipeline/settle.py

A build step (not a check): each rest height is a bisection on exact FreeCAD solids. Lower is "cuts into its support",
higher is "floats"; the rest is the lowest height with no common volume, so the thing touches its support.
  racket_t, racket_s   each racket's throat on the U holder's rims (vertical offset in mm)
  bcap_y, bcap_tilt,   the baseball cap: hung by its strap on the Horn. It slides along the arm to where the strap
  bcap                 sits lowest (the bowl: bcap_y), its rest height on the Horn (bcap); then its bottom swings toward
                       the wall until it first touches anything behind it: rods, wall and hook clamps, covers, the wall
                       itself (bcap_tilt; bcap_contact names what it rests on). The rest height is re-solved at each step.
Every boolean is solid by solid (fc_extract.contact): a compound of overlapping solids gave empty commons.
"""
import json, os, sys, time
sys.argv = [sys.argv[0]]
HERE = os.environ['DOWELS_HERE']
SPEC = json.load(open(os.environ['DOWELS_SPEC']))
exec(open(os.path.join(HERE, 'fc_extract.py')).read().split("only = [x for x")[0])
sys.path.insert(0, HERE)
import scenes
import FreeCAD as App
HERO = scenes.hero()                                          # the page's hero: its layout, as the spec was made (held:
HERO.__enter__()                                              # a context dropped at once puts the defaults back)

t0 = time.time()
parts = SPEC['scenes']['room']['layers']['use']['own']
by_id = {}
for p in parts:
    by_id.setdefault(p.get('grp'), []).append(p)


def group(g):
    ss = [solid(p) for p in by_id[g]]
    return ss[0] if len(ss) == 1 else Part.makeCompound(ss)


def rest(moving, support, lo, hi, axis=(0, 0, 1), iters=22):
    """lowest offset in [lo, hi] (lo overlapping, hi free) at which moving no longer overlaps support"""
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
    d = rest(r, holder, -6.0, 6.0)                             # small bracket: lower, the rims would enter the open throat
    out[name] = round(scenes.SETTLE[name] + d + 0.05, 3)      # 0.05 mm above first contact: touching, no overlap
    print(f'  [{time.time() - t0:5.1f} s] {name}: rests {d:+.2f} mm from its guess', flush=True)
horn = [solid(p) for p in by_id['acc1'] if p.get('id') == 'hook-horn-45'][0]
# everything the cap could swing against: the solids near rod 5's top hook, and the wall (room parts included)
zh = scenes.WALL_SET[1][1]                                    # the Horn's clamp (z 1360 on the window hero)
zone = App.BoundBox(240, -30, zh - 360, 520, 260, zh + 80)
behind = {}
for p in SPEC['scenes']['room']['layers']['use']['own']:
    if p.get('grp') == 'cap' or p.get('id') == 'hook-horn-45':
        continue
    if p.get('mat') in ('floor', 'frame'):
        continue
    so = solid(p)
    if so.BoundBox.intersect(zone):
        behind.setdefault(p.get('grp') if p.get('grp') != 'room' else p.get('id'), []).append(so)
behind = {k: (v[0] if len(v) == 1 else Part.makeCompound(v)) for k, v in behind.items()}
print(f'  [{time.time() - t0:5.1f} s] bcap: {len(behind)} objects it could swing against: {sorted(behind)}', flush=True)


def cap_at(tilt, y=None):
    """the cap at a tilt (and strap position y along the arm), hanging on the Horn: the lowest free height, found by a
    scan from above and a bisection. (solid, offset)"""
    scenes.SETTLE['bcap_tilt'], scenes.SETTLE['bcap'] = tilt, 0.0
    if y is not None:
        scenes.SETTLE['bcap_y'] = y
    c = solid(scenes.garment_parts('bcap')[0])

    def cut(dz):
        m = c.copy()
        m.translate(App.Vector(0, 0, dz))
        return contact(m, horn)[0] > 1e-3
    dz = 24.0
    while not cut(dz - 2.0) and dz > -10:                   # come down from above until the next 2 mm would cut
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


# slide the strap along the arm (hanging plumb) to where it sits lowest: the bowl of the Horn
ys = {}
for y in [52.5 + 3 * i for i in range(12)]:
    ys[y] = cap_at(0.0, y)[1]
y0 = min(ys, key=ys.get)
for y in (y0 - 1.5, y0 + 1.5):
    ys[y] = cap_at(0.0, y)[1]
y_best = min(ys, key=ys.get)
scenes.SETTLE['bcap_y'] = out['bcap_y'] = y_best
print(f'  [{time.time() - t0:5.1f} s] bcap: strap at y {y_best:.1f} sits lowest on the Horn '
      f'(rest {ys[y_best]:+.2f} mm; at y 52.5 it was {ys[52.5]:+.2f})', flush=True)


def touching(c):
    """what the cap overlaps (by more than 1e-3 mm^3) among the things behind it"""
    return [k for k, so in behind.items() if contact(c, so)[0] > 1e-3]


lo, hi = 0.0, -20.0                                        # degrees: hanging plumb .. bottom swung 20 deg toward the wall
c_lo, _ = cap_at(lo)
c_hi, _ = cap_at(hi)
assert not touching(c_lo), f'the cap touches {touching(c_lo)} even hanging plumb'
assert touching(c_hi), 'bad tilt bracket'
for _ in range(11):
    mid = (lo + hi) / 2
    c, _ = cap_at(mid)
    if touching(c):
        hi = mid
    else:
        lo = mid
c_hi, _ = cap_at(hi)
first = touching(c_hi)
c, d = cap_at(lo)
out['bcap_tilt'], out['bcap'], out['bcap_contact'] = round(lo, 4), round(d + 0.03, 3), first[0]
gaps = {k: round(gap(c, so), 2) for k, so in behind.items()}
print(f'  [{time.time() - t0:5.1f} s] bcap: swung {lo:.2f} deg toward the wall, first contact {first} '
      f'({gaps[first[0]]:.2f} mm), rests {d:+.2f} mm on the Horn; gaps {gaps}', flush=True)

# the hats (garment options): hung by the crown on the Horn's lip. Tilt about the lip until the brim's lower edge
# rests on rod 5's front, then lower the hat until it touches the real Horn. Writes garment/<name>_hung.obj.
import numpy as np
import Mesh
rod5 = [solid(p) for p in by_id['rod5']][0]
horn_bb = horn.BoundBox
for name in ('fedora', 'cap'):
    path = os.path.join(SPEC['project'], scenes.GARMENT_DIR, name + '.obj')
    if scenes.HERO != 'window':                               # the options sheet hangs them on the window hero's Horn
        print(f'  [{time.time() - t0:5.1f} s] {name}: not settled (the garment-options sheet is drawn on the window hero)', flush=True)
        continue
    if not os.path.exists(path):
        continue
    V, F = [], []
    for line in open(path):
        if line.startswith('v '):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('f '):
            F.append([int(x) - 1 for x in line.split()[1:4]])
    V, F = np.array(V), np.array(F)
    piv = np.array([380.0, 70.0, 1367.8])
    rod_front = rod5.BoundBox.YMax
    low = (V[:, 2] < piv[2] - 60) & (np.abs(V[:, 0] - 380.0) < 12)

    def tilted(phi):
        c, s_ = np.cos(-phi), np.sin(-phi)                     # bottom toward the wall
        R = V - piv
        return np.c_[R[:, 0], R[:, 1] * c - R[:, 2] * s_, R[:, 1] * s_ + R[:, 2] * c] + piv
    lo_, hi_ = 0.0, np.radians(20.0)                          # tilt the bottom toward the wall until it meets the rod
    if tilted(lo_)[low, 1].min() > rod_front:
        for _ in range(30):
            mid = (lo_ + hi_) / 2
            if tilted(mid)[low, 1].min() > rod_front + 0.05:
                lo_ = mid
            else:
                hi_ = mid
    W = tilted(lo_)
    near = np.flatnonzero((W[:, 0] > horn_bb.XMin - 10) & (W[:, 0] < horn_bb.XMax + 10) & (W[:, 1] > horn_bb.YMin - 10)
                          & (W[:, 1] < horn_bb.YMax + 10) & (W[:, 2] > horn_bb.ZMin - 10) & (W[:, 2] < horn_bb.ZMax + 30))
    tris = [t for t in F if np.isin(t, near).all()]
    dz = 0.0
    for it in range(40):                                     # lower by the gap: never through, converges to touching
        faces = [Part.Face(Part.makePolygon([App.Vector(*(W[i] - [0, 0, dz])) for i in t] + [App.Vector(*(W[t[0]] - [0, 0, dz]))]))
                 for t in tris]
        d = Part.makeShell(faces).distToShape(horn)[0]
        if d < 0.1:
            break
        dz += d
    W[:, 2] -= dz
    with open(os.path.join(SPEC['project'], scenes.GARMENT_DIR, name + '_hung.obj'), 'w') as fh:
        fh.write(f'# {name}: tilted {np.degrees(lo_):.1f} deg onto rod 5, lowered {dz:.1f} mm onto the Horn\n')
        for q in W:
            fh.write(f'v {q[0]:.2f} {q[1]:.2f} {q[2]:.2f}\n')
        for t in F:
            fh.write(f'f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n')
    print(f'  [{time.time() - t0:5.1f} s] {name}: tilted {np.degrees(lo_):.1f} deg (brim on rod 5), lowered {dz:.1f} mm onto the Horn', flush=True)
scenes.SETTLE_FILE.write_text(json.dumps(out, indent=1))
print(f'settle: wrote {scenes.SETTLE_FILE.name} ({time.time() - t0:.1f} s)', flush=True)
os._exit(0)

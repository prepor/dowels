"""Scene definitions for the site drawings: which CAD parts appear where and from which camera.

Coordinates:
  - clamp-local for single-clamp scenes: dowel axis x = y = 0, wall at y = -21, clamp centre z = 0, +y into the room;
  - wall frame for hero scenes: wall at y = 0, dowel axes at y = 21, dowel bottoms at z = 0.
"""
import json
import math
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
GEN_OUT = Path(os.environ.get('DOWEL_OUT', PROJECT / 'generator' / 'out')).resolve()
SHELF = json.loads((PROJECT / 'shelf-bracket/cad/shelf-bracket.json').read_text())

AXIS_Y = 21.0
DOWEL_R = 11.0
DOWEL_X = [20.0, 110.0, 200.0, 290.0, 380.0]
SHELF_SPACING = SHELF['interface']['spacing']
RING_HOLDER = {'layout': {'OY': 80.5, 'bore_d': 33.4, 'width': 44.93, 'height': 37.0}}
U_HOLDER = {'measured': {'pocket_w': 70.0, 'pocket_y': [44.0, 144.0], 'collar_z': [-14.0, 1.0]}}
BED = (325.0, 320.0)

CAM_HEADS = (-1.0, 1.6, 0.6)         # accessory family, low enough to show the shelf bracket under its board
CAM_PRINT = (-0.8, 1.0, 1.05)        # print bed from above

STEP_FAMILY = {
    'band-support': 'band', 'band-front': 'band', 'band-cover': 'band', 'band-cap': 'band',
    'clamp-rear': 'hook-clamp', 'clamp-front': 'hook-clamp', 'cover': 'hook-clamp',
}


def step_path(name):
    if name.startswith('shelf-'):
        return f'shelf-bracket/cad/{name}.step'
    fam = STEP_FAMILY.get(name, 'accessories')
    return str(GEN_OUT / fam / f'{name}.step')


def step(name, mat='print', **kw):
    return dict(kind='step', file=step_path(name), mat=mat, id=name, **kw)


def rod(z0, z1, x=0.0, y=0.0, **kw):
    d = dict(kind='cyl', r=DOWEL_R, h=z1 - z0, base=(x, y, z0), mat='pine', id='rod', tess=0.08)
    d.update(kw)
    return d


def moved(p, dx=0.0, dy=0.0, dz=0.0, **kw):
    q = dict(p)
    m = q.get('move', (0, 0, 0))
    q['move'] = (m[0] + dx, m[1] + dy, m[2] + dz)
    q.update(kw)
    return q


def clamp(cover=True):
    parts = [step('clamp-rear'), step('clamp-front')]
    return parts + ([step('cover')] if cover else [])


def head(kind):
    """Printed head(s) for one accessory in clamp-local coordinates (top clamp at z = 0)."""
    if kind == 'hook':
        return [step('hook-j')]
    if kind.startswith('hook-'):
        return [step(kind)]
    if kind in ('ring-holder', 'u-holder'):
        return [step(kind)]
    if kind == 'shelf':
        return [step('shelf-adapter-top'), moved(step('shelf-adapter-bottom'), dz=-SHELF_SPACING),
                step('shelf-bracket')]
    raise ValueError(kind)


def accessory(kind):
    parts = clamp(cover=kind != 'shelf') + head(kind)
    if kind == 'shelf':
        parts += [moved(p, dz=-SHELF_SPACING) for p in clamp(cover=False)]
    return parts


# ---- hero wall layout (2000 mm dowels on four band clamps, beside an interior door)
ROD_LEN = 2000
BAND_Z = [20.0, 20.0 + 1960.0 / 3, 20.0 + 2 * 1960.0 / 3, 1980.0]
FLOOR = -93.0                        # dowel bottoms 93 mm above the floor (23 mm over the skirting)
ROOM_DEPTH = 1700.0
CEIL = FLOOR + 2600.0
ROOM_X = (-1600.0, 2700.0)
SUN = (-0.45, 0.30, -0.84)
DOOR = dict(x=(1000.0, 1900.0), h=2040.0, casing=60.0, lining=20.0, leaf_y=(-36.0, 4.0), handle_h=1050.0,
            switch_x=800.0, switch_h=1050.0)
LIGHT = (200.0, FLOOR + 1300.0)


def hook_windows(bands=BAND_Z, margin=10.0):
    """Valid hook-clamp height windows between band clamps (116.5 mm above, 87.5 mm below), kept `margin` inside."""
    return [(a + 116.5 + margin, b - 87.5 - margin) for a, b in zip(bands[:-1], bands[1:])]


HOOK_WINDOWS = hook_windows()
HOOK_SPACING = 135.0
PUMP_BARREL_D = 35.1
PUMP_HEAD_UNDERSIDE = 595.0

WALL_SET = [
    (1, 1597, 'hook'), (5, 1617, 'hook-horn-45'),
    (1, 1225, 'shelf'), (2, 1225, 'shelf'),
    (3, 897, 'hook-soft-45'), (2, 817, 'hook-j-deep'),
    (1, 805, 'ring-holder'), (5, 857, 'u-holder'),
]
SHELF_BOARD = dict(x=65.0, width=230.0, z=1225.0)
RACKETS = {
    'racket_t': dict(kind='tennis', y=44.0 + 2.0 + 12.0),
    'racket_s': dict(kind='squash', y=44.0 + 2.0 + 24.0 + 4.0 + 10.0),
}
SETTLE_FILE = Path(__file__).resolve().parent / 'settle.json'
SETTLE = {'racket_t': 0.0, 'racket_s': 0.0}
if SETTLE_FILE.exists():
    SETTLE.update(json.loads(SETTLE_FILE.read_text()))

# What each held object rests on or hangs from (checked by collide.py).
# 'on:' requires vertical support (a 0.3 mm drop must intersect); 'clear:floor:30' requires >= 30 mm floor clearance.
HELD_SUPPORTS = {
    'board': ['acc2', 'acc3'], 'book0': ['board'], 'book1': ['board'], 'book2': ['board'], 'book3': ['board'],
    'plant': ['board'], 'keys': ['acc0'],
    'cap': ['on:acc1:hook-horn-45', SETTLE.get('bcap_contact', 'rod5')],
    'tote': ['acc4'], 'pump': ['on:acc6:ring-holder', 'clear:floor:30'],
    'racket_t': ['acc7'], 'racket_s': ['acc7'],
}

ROD_SHARE = 0.85
HERO_FRAME = {'room': dict(aspect=1.15, top=0.06, right=0.28),
              'room_m': dict(aspect=0.8, top=0.06, right=0.28)}
HERO_CAMS = {'room': ((-300, 2600, 1307.0), (800, 0, 1307.0)),
             'room_m': ((250, 2600, 1257.0), (520, 0, 1257.0))}


def band_frame():
    """Five dowels mounted on band wall clamps (support, front, cover) with top caps."""
    out = []
    for k, x in enumerate(DOWEL_X):
        out.append(rod(0, ROD_LEN, x, AXIS_Y, id=f'rod{k + 1}', grp=f'rod{k + 1}', tess=0.25))
        for z in BAND_Z:
            for part in ('band-support', 'band-front', 'band-cover'):
                out.append(step(part, grp=f'band{k + 1}', move=(x, AXIS_Y, z), tess=0.12))
        out.append(step('band-cap', grp=f'band{k + 1}', move=(x, AXIS_Y, BAND_Z[-1]), tess=0.12))
    return out


# ---- rackets: plane outlines (u across, s along from butt), shared by FreeCAD solid and string lines
RACKET_SPECS = {
    'tennis': dict(L=685.0, W=270.0, Lh=335.0, bw=14.0, depth=24.0, grip=195.0, grip_wd=(27.0, 23.5, 25.0, 22.0),
                   cap=(30.0, 26.0, 6.0), split=245.0, hw_split=13.0, hw_grip=11.5, yoke=12.0, mains=16, crosses=19),
    'squash': dict(L=686.0, W=215.0, Lh=265.0, bw=12.0, depth=20.0, grip=185.0, grip_wd=(24.0, 21.0, 22.5, 20.0),
                   cap=(27.0, 23.0, 5.0), split=330.0, hw_split=11.0, hw_grip=10.0, yoke=None, mains=14, crosses=18),
}


def _clip(poly, a, b, c):
    out = []
    for i in range(len(poly)):
        p0, p1 = poly[i - 1], poly[i]
        f0, f1 = a * p0[0] + b * p0[1] - c, a * p1[0] + b * p1[1] - c
        if f1 <= 0:
            if f0 > 0:
                t = f0 / (f0 - f1)
                out.append((p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1])))
            out.append(p1)
        elif f0 <= 0:
            t = f0 / (f0 - f1)
            out.append((p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1])))
    return out


def _inset(poly, d):
    out = [(-1e4, -1e4), (1e4, -1e4), (1e4, 1e4), (-1e4, 1e4)]
    for i in range(len(poly)):
        (u0, s0), (u1, s1) = poly[i - 1], poly[i]
        L = math.hypot(u1 - u0, s1 - s0)
        if L < 1e-9:
            continue
        nu, ns = (s1 - s0) / L, -(u1 - u0) / L
        out = _clip(out, nu, ns, nu * u0 + ns * s0 - d)
    return out


def racket_geom(kind):
    g = dict(RACKET_SPECS[kind])
    L, a, b = g['L'], g['W'] / 2, g['Lh'] / 2
    sc = L - b
    P = (g['hw_split'], g['split'])

    def E(t):
        return (a * math.cos(t), sc + b * math.sin(t))

    def f(t):
        ex, es = E(t)
        return (ex - P[0]) * (b * math.cos(t)) - (es - P[1]) * (-a * math.sin(t))

    lo_, hi_ = -math.pi / 2 + 1e-6, 0.0
    for _ in range(60):
        m = (lo_ + hi_) / 2
        if f(lo_) * f(m) <= 0:
            hi_ = m
        else:
            lo_ = m
    tr = (lo_ + hi_) / 2
    n = 120
    arc = [E(tr + (math.pi - 2 * tr) * i / n) for i in range(n + 1)]
    outer = [P] + arc + [(-P[0], P[1])]
    inner = _inset(outer, g['bw'])
    ai, bi = a - g['bw'], b - g['bw']
    head_e = [(ai * math.cos(2 * math.pi * i / n), sc + bi * math.sin(2 * math.pi * i / n)) for i in range(n)]
    if g['yoke']:
        throat = _clip(inner, 0.0, 1.0, sc - bi - g['yoke'])
        holes, bed = [head_e, throat], ('ellipse', ai, bi, sc)
    else:
        holes, bed = [inner], ('poly', inner)
    shaft = [(-g['hw_grip'], g['grip'] - 2), (g['hw_grip'], g['grip'] - 2), (P[0], P[1] + 3), (-P[0], P[1] + 3)]
    g.update(outer=outer, holes=holes, shaft=shaft, bed=bed, sc=sc)
    return g


def _span(bed, axis, c):
    if bed[0] == 'ellipse':
        _, ai, bi, sc = bed
        if axis == 'u':
            if abs(c) >= ai:
                return None
            h = bi * math.sqrt(1 - (c / ai) ** 2)
            return sc - h, sc + h
        if abs(c - sc) >= bi:
            return None
        w = ai * math.sqrt(1 - ((c - sc) / bi) ** 2)
        return -w, w
    poly = bed[1]
    vals = []
    for i in range(len(poly)):
        (u0, s0), (u1, s1) = poly[i - 1], poly[i]
        if axis == 'u':
            if (u0 - c) * (u1 - c) <= 0 and u0 != u1:
                vals.append(s0 + (c - u0) / (u1 - u0) * (s1 - s0))
        elif (s0 - c) * (s1 - c) <= 0 and s0 != s1:
            vals.append(u0 + (c - s0) / (s1 - s0) * (u1 - u0))
    return (min(vals), max(vals)) if len(vals) >= 2 else None


def racket_place(name):
    """World placement (x, y, z of s = 0) of a racket in the U holder on dowel 5."""
    k, z, _ = [w for w in WALL_SET if w[2] == 'u-holder'][0]
    r = RACKETS[name]
    g = racket_geom(r['kind'])
    m = U_HOLDER['measured']
    s_rim = g['split'] + (m['pocket_w'] / 2 - g['hw_split']) * (g['sc'] - g['split']) / (g['W'] / 2 - g['hw_split']) * 0.55
    return g, (DOWEL_X[k - 1], AXIS_Y + r['y'], z + m['collar_z'][1] - s_rim + SETTLE[name])


def racket_lines(name):
    """String bed and grip overwrap polylines in world coordinates."""
    g, (X, Y, Z) = racket_place(name)
    bed = g['bed']
    ai = bed[1] if bed[0] == 'ellipse' else max(abs(q[0]) for q in bed[1])
    if bed[0] == 'ellipse':
        smin, smax = bed[3] - bed[2], bed[3] + bed[2]
    else:
        smin, smax = min(q[1] for q in bed[1]), max(q[1] for q in bed[1])
    strings = []
    nm, nc = g['mains'], g['crosses']
    sp_u = 2 * ai / (nm + 1)
    for i in range(nm):
        c = -ai + sp_u * (i + 1)
        iv = _span(bed, 'u', c)
        if iv:
            strings.append([(X + c, Y, Z + iv[0]), (X + c, Y, Z + iv[1])])
    sp_s = (smax - smin) / (nc + 1)
    for i in range(nc):
        c = smin + sp_s * (i + 1)
        iv = _span(bed, 's', c)
        if iv:
            strings.append([(X + iv[0], Y, Z + c), (X + iv[1], Y, Z + c)])
    gw = g['grip_wd'][0]
    yf = Y + g['grip_wd'][1] / 2 + 0.2
    wrap = []
    s_ = g['cap'][2] + 8
    while s_ < g['grip'] - 14:
        wrap.append([(X - gw * 0.36, yf, Z + s_), (X + gw * 0.36, yf, Z + s_ + 11)])
        s_ += 15
    return strings, wrap


def at_rod(parts, k, z, grp):
    x = DOWEL_X[k - 1]
    return [moved(p, x, AXIS_Y, z, grp=grp) for p in parts]


def system_parts():
    own = []
    for i, (k, z, kind) in enumerate(WALL_SET):
        own += at_rod(accessory(kind), k, z, f'acc{i}')
    return own


def seg(p0, p1, r, mat, id, grp):
    d = [p1[i] - p0[i] for i in range(3)]
    return dict(kind='cyl', r=r, h=math.sqrt(sum(c * c for c in d)), base=tuple(p0), dir=tuple(d), mat=mat, id=id, grp=grp, tess=0.6)


def rot_z(a):
    c, s_ = math.cos(a), math.sin(a)
    return [[c, -s_, 0], [s_, c, 0], [0, 0, 1]]


def rot_axis(k, t):
    kx, ky, kz = k
    c, s_, v = math.cos(t), math.sin(t), 1 - math.cos(t)
    return [[c + kx * kx * v, kx * ky * v - kz * s_, kx * kz * v + ky * s_],
            [ky * kx * v + kz * s_, c + ky * ky * v, ky * kz * v - kx * s_],
            [kz * kx * v - ky * s_, kz * ky * v + kx * s_, c + kz * kz * v]]


def matmul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def matvec(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def hanging_pump(ax, ay, z):
    """Floor pump hanging from the ring holder: head resting on the ring top, foot clear of the floor."""
    rb = PUMP_BARREL_D / 2
    head_z = z + 23 + 0.1
    foot = head_z - PUMP_HEAD_UNDERSIDE
    ring_lo = z - 14
    return [
        dict(kind='box', size=(230, 70, 16), base=(ax - 115, ay - 35, foot), mat='metal', id='foot', grp='pump', tess=0.5),
        dict(kind='cyl', r=rb, h=ring_lo - 3.2 - (foot + 16), base=(ax, ay, foot + 16), mat='metal', id='barrel', grp='pump', tess=0.4),
        dict(kind='cyl', r=RING_HOLDER['layout']['bore_d'] / 2 - 0.05, h=head_z - (ring_lo - 3.0), base=(ax, ay, ring_lo - 3.0),
             mat='metal', id='barrel-in-ring', grp='pump', tess=0.4),
        dict(kind='cyl', r=22, h=22, base=(ax, ay, head_z), mat='metal', id='pumpcap', grp='pump', tess=0.4),
        dict(kind='cyl', r=4.5, h=45, base=(ax, ay, head_z + 22), mat='metal', id='shaft', grp='pump', tess=0.4),
        dict(kind='cyl', r=13, h=170, base=(ax - 85, ay, head_z + 80), dir=(1, 0, 0), mat='obj', id='handle', grp='pump', tess=0.4),
        dict(kind='cyl', r=24, h=12, base=(ax, ay + rb - 2, foot + 80), dir=(0, 1, 0), mat='obj', id='gauge', grp='pump', tess=0.4),
        dict(kind='sweep', pts=[(ax + 28, ay + 16, foot + 24), (ax + 75, ay + 58, foot + 50), (ax + 105, ay + 78, foot + 150),
                                (ax + 98, ay + 74, foot + 310), (ax + 60, ay + 48, foot + 430), (ax + 30, ay + 24, ring_lo - 40),
                                (ax + 21, ay + 19, ring_lo - 22)], r=5.0, mat='obj', id='hose', grp='pump', tess=0.4),
    ]


def rackets_held():
    out = []
    for name in RACKETS:
        g, at = racket_place(name)
        out.append(dict(kind='racket', geom={k: g[k] for k in ('outer', 'holes', 'shaft', 'depth', 'cap', 'grip_wd', 'grip')},
                        at=at, mat='obj', id=name, grp=name, tess=0.4))
    return out


def held_things():
    """Illustrative items held by the wall in the hero 'In use' view."""
    out = []
    zb = SHELF['bracket']['step_bbox'][5] + SHELF_BOARD['z']
    x0 = SHELF_BOARD['x'] - SHELF_BOARD['width'] / 2
    y0, y1 = SHELF['interface']['shelf_back'] + AXIS_Y, SHELF['interface']['shelf_front'] + AXIS_Y
    out.append(dict(kind='box', size=(SHELF_BOARD['width'], y1 - y0, 18.0), base=(x0, y0, zb), mat='board', id='board', grp='board', tess=1.0))
    top = zb + 18.0
    xb = 45.0
    for i, (w, d, h) in enumerate([(30, 165, 232), (24, 150, 210), (34, 170, 242), (22, 158, 214)]):
        out.append(dict(kind='box', size=(w, d, h), base=(xb, y0 + 22, top), mat='book', id=f'book{i}', grp='books', tess=0.8))
        xb += w + 2
    assert xb - 2 <= x0 + SHELF_BOARD['width'] + 1e-6, 'books past the shelf end'
    px, py = -5.0, 160.0
    out.append(dict(kind='cone', r1=36, r2=44, h=98, base=(px, py, top), mat='obj', id='pot', grp='plant', tess=0.5))
    out.append(dict(kind='cyl', r=41, h=2, base=(px, py, top + 86), mat='plant', id='soil', grp='plant', tess=0.5))
    soil = top + 88
    for i, (az, sp, L, W) in enumerate([(180, 16, 240, 44), (150, 11, 270, 46), (215, 13, 215, 42), (120, 14, 200, 40),
                                        (245, 10, 250, 44), (90, 8, 225, 40), (275, 9, 190, 38), (0, 4, 255, 42),
                                        (35, 6, 230, 40)]):
        a, tilt = math.radians(az), math.radians(sp)
        d = (math.cos(a), math.sin(a), 0.0)
        R = matmul(rot_axis((-d[1], d[0], 0.0), tilt), rot_z(a - math.pi / 2))
        base = (px + 10 * d[0], py + 10 * d[1], soil - 4)
        lo = matvec(R, (0, 0, -L / 2))
        out.append(dict(kind='ellipsoid', radii=(W / 2, 2.6, L / 2), mat='plant', id=f'leaf{i}', grp='plant', tess=0.4,
                        rot=R, move=tuple(base[j] - lo[j] for j in range(3))))
    k_, kz = [(k, z) for k, z, kind in WALL_SET if kind == 'hook'][0]
    kx = DOWEL_X[k_ - 1]
    R_, r_ = 17.0, 1.6
    zc = kz - 5 - math.sqrt((R_ - r_) ** 2 - 11.0 ** 2)
    out.append(dict(kind='torus', R=R_, r=r_, center=(kx, 66, zc), dir=(0, 1, 0), mat='metal', id='ring', grp='keys', tess=0.15))
    for i, ang in enumerate((-0.32, 0.06, 0.38)):
        R = [[math.cos(ang), 0, math.sin(ang)], [0, 1, 0], [-math.sin(ang), 0, math.cos(ang)]]
        mv = (kx, 66, zc - R_ - r_ + 0.5)
        out.append(dict(kind='cyl', r=10, h=2.4, base=(0, -1.2, -10), dir=(0, 1, 0), mat='metal', id=f'bow{i}', grp='keys', tess=0.2, rot=R, move=mv))
        out.append(dict(kind='box', size=(7, 2.4, 36), base=(-3.5, -1.2, -55), mat='metal', id=f'blade{i}', grp='keys', tess=0.2, rot=R, move=mv))
        out.append(dict(kind='box', size=(4, 2.4, 14), base=(3.5, -1.2, -48), mat='metal', id=f'bit{i}', grp='keys', tess=0.2, rot=R, move=mv))
    k, sz, _ = [w for w in WALL_SET if w[2] == 'hook-soft-45'][0]
    tx, dz = DOWEL_X[k - 1], sz - 850.0
    out.append(dict(kind='loft', sections=[(tx, 50, 690 + dz, 100, 8), (tx, 66, 600 + dz, 103, 24), (tx, 70, 470 + dz, 102, 28),
                                           (tx, 70, 400 + dz, 100, 26)], mat='fabric', id='tote', grp='tote', tess=0.6))
    arm_top = sz - 5 - 1.6
    for y_end, y_top in ((54, 66), (47, 61)):
        out.append(dict(kind='sweep', arc=True, pts=[(tx - 17, y_top, arm_top), (tx, y_top, arm_top + 8), (tx + 17, y_top, arm_top)],
                        r=4.0, mat='fabric', id='strap', grp='tote', tess=0.4))
        for sx in (-1, 1):
            out.append(seg((tx + sx * 17, y_top, arm_top), (tx + sx * 42, y_end, 688 + dz), 4.0, 'fabric', 'strap', 'tote'))
    k, z, _ = [w for w in WALL_SET if w[2] == 'ring-holder'][0]
    ax, ay = DOWEL_X[k - 1], AXIS_Y + RING_HOLDER['layout']['OY']
    out += hanging_pump(ax, ay, z)
    return out + rackets_held()


BCAP = dict(a=93.0, b=93.0, c=93.0)
# Colliding cap pose used as a regression negative in collide.py (passes through dowel 4).
BCAP_COLLIDING_NEG = dict(r=100.0, tilt=-12.4062, rest=13.639, y=52.5)


def bcap_frame(tilt=None, rest=None, b=None, y=None):
    k, z, _ = WALL_SET[1]
    b = BCAP['b'] if b is None else b
    t = math.radians(SETTLE.get('bcap_tilt', -3.0) if tilt is None else tilt)
    R = matmul([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]],
               [[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    strap_in = matvec(R, (0, -(b - 2.2), 3.5))
    rest = SETTLE.get('bcap', 0.0) if rest is None else rest
    y = SETTLE.get('bcap_y', 52.5) if y is None else y
    move = (DOWEL_X[k - 1] - strap_in[0], y - strap_in[1], z - 5.5 + rest - strap_in[2])
    return R, move


def bcap_seams():
    """Six crown panel seams from button to rim in wall-frame coordinates."""
    R, mv = bcap_frame()
    a, b, c = BCAP['a'], BCAP['b'], BCAP['c']
    out = []
    for k in range(6):
        ph = math.radians(30 + 60 * k)
        line = []
        for i in range(25):
            th = math.radians(90 * i / 24)
            pnt = (a * math.cos(ph) * math.sin(th) * 1.004, b * math.sin(ph) * math.sin(th) * 1.004, c * math.cos(th) * 1.004)
            q = matvec(R, pnt)
            line.append(tuple(q[j] + mv[j] for j in range(3)))
        out.append(line)
    return out


def bcap_part(colliding=False, grp='cap'):
    if colliding:
        r = BCAP_COLLIDING_NEG['r']
        R, mv = bcap_frame(BCAP_COLLIDING_NEG['tilt'], BCAP_COLLIDING_NEG['rest'], r, BCAP_COLLIDING_NEG['y'])
        return [dict(kind='bcap', a=r, b=r, c=r, rot=R, move=mv, mat='felt', id='bcap', grp=grp, tess=0.3)]
    R, mv = bcap_frame()
    return [dict(kind='bcap', a=BCAP['a'], b=BCAP['b'], c=BCAP['c'], rot=R, move=mv, mat='felt', id='bcap', grp=grp, tess=0.3)]


def wall_parts(state='use'):
    own = band_frame()
    if state in ('system', 'use'):
        own += system_parts()
    if state == 'use':
        own += held_things() + bcap_part(grp='cap')
    return own


# ---- print poses: STL = R . STEP + t; placed on print bed
RX90 = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
RXM90 = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
FLAT = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]
PRINT_SET = [
    ('shelf-bracket', FLAT, 85, 210, 0),
    ('u-holder', None, 240, 215, 0),
    ('ring-holder', None, 60, 75, 0),
    ('clamp-front', None, 140, 70, 0),
    ('clamp-rear', RX90, 205, 70, 0),
    ('hook-j', None, 265, 70, 0),
    ('cover', RXM90, 140, 130, 0),
]


def box(x, y, z, mat, id, **kw):
    d = dict(kind='box', size=(x[1] - x[0], y[1] - y[0], z[1] - z[0]), base=(x[0], y[0], z[0]), mat=mat, id=id,
             grp=kw.pop('grp', 'room'), tess=kw.pop('tess', 2.0))
    d.update(kw)
    return d


def door_parts():
    """Interior door beside the dowel wall: casing, lining, leaf, handle, hinges, light switch."""
    (x0, x1), d = DOOR['x'], DOOR
    c, L, top = d['casing'], d['lining'], FLOOR + d['h']
    ly0, ly1 = d['leaf_y']
    hx, hz = x0 + L + 70, FLOOR + d['handle_h']
    sx, sz = d['switch_x'], FLOOR + d['switch_h']
    out = [box((x0 - c, x0), (0, 12), (FLOOR, top + c), 'frame', 'casing-l'),
           box((x1, x1 + c), (0, 12), (FLOOR, top + c), 'frame', 'casing-r'),
           box((x0, x1), (0, 12), (top, top + c), 'frame', 'casing-top'),
           box((x0, x0 + L), (-240, 0), (FLOOR, top), 'frame', 'lining-l'),
           box((x1 - L, x1), (-240, 0), (FLOOR, top), 'frame', 'lining-r'),
           box((x0, x1), (-240, 0), (top - L, top), 'frame', 'lining-top'),
           box((x0 + L + 1, x1 - L - 1), (ly0, ly1), (FLOOR + 8, top - L - 1), 'leaf', 'doorleaf'),
           dict(kind='cyl', r=24.0, h=8.0, base=(hx, ly1, hz), dir=(0, 1, 0), mat='frame', id='rosette', grp='room', tess=0.6),
           dict(kind='cyl', r=9.0, h=40.0, base=(hx, ly1 + 8, hz), dir=(0, 1, 0), mat='frame', id='neck', grp='room', tess=0.6),
           box((hx - 9, hx + 128), (ly1 + 34, ly1 + 52), (hz - 9, hz + 9), 'frame', 'lever', tess=0.8),
           dict(kind='cyl', r=18.0, h=6.0, base=(hx, ly1, hz - 95), dir=(0, 1, 0), mat='frame', id='escutcheon', grp='room', tess=0.6),
           box((sx - 40, sx + 40), (0, 10), (sz - 40, sz + 40), 'frame', 'switch-plate', tess=0.8),
           box((sx - 27, sx + 27), (10, 14), (sz - 27, sz + 27), 'frame', 'switch-rocker', tess=0.8)]
    for i, zh in enumerate((FLOOR + 260, FLOOR + 1760)):
        out.append(dict(kind='cyl', r=7.0, h=90.0, base=(x1 - L - 2, ly1 + 6, zh), mat='frame', id=f'hinge{i}', grp='room', tess=0.5))
    return out


def room_parts(depth=2900.0):
    (x0, x1), c = DOOR['x'], DOOR['casing']
    back = box(ROOM_X, (-240, 0), (FLOOR, CEIL), 'wall', 'backwall',
               cut=[dict(size=(x1 - x0, 400, DOOR['h']), base=(x0, -300, FLOOR))])
    left = box((ROOM_X[1], ROOM_X[1] + 100), (-240, depth), (FLOOR, CEIL), 'wall', 'leftwall')
    right = box((ROOM_X[0] - 100, ROOM_X[0]), (-240, depth), (FLOOR, CEIL), 'wall', 'rightwall')
    floor = box(ROOM_X, (-240, depth), (FLOOR - 40, FLOOR), 'floor', 'floor')
    skirt_b = box((ROOM_X[0], x0 - c), (0, 14), (FLOOR, FLOOR + 70), 'frame', 'skirt')
    skirt_b2 = box((x1 + c, ROOM_X[1]), (0, 14), (FLOOR, FLOOR + 70), 'frame', 'skirt4')
    skirt_l = box((ROOM_X[1] - 14, ROOM_X[1]), (0, depth), (FLOOR, FLOOR + 70), 'frame', 'skirt2')
    skirt_r = box((ROOM_X[0], ROOM_X[0] + 14), (0, depth), (FLOOR, FLOOR + 70), 'frame', 'skirt3')
    return [back, left, right, floor, skirt_b, skirt_b2, skirt_l, skirt_r] + door_parts()


# ---- exploded sketches (printed parts from generator STEPs, standard fasteners as primitives)
TO_Y = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]            # local +z -> +y (head toward room)
RX180 = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]          # local +z -> -z (head downward)
SECTION = dict(size=(80, 200, 120), base=(0, -100, -60))
WALL_SCREW = dict(head_bottom_y=-15.75, L=50.0, r=2.5)


def m4_nut(id, x, y=-15.1):
    return dict(kind='nut', af=7.0, h=3.2, d=4.0, mat='steel', id=id, grp=id, tess=0.05, rot=TO_Y, move=(x, y, 0))


def m4_bolt(id, x, bearing_y, length):
    return dict(kind='bolt', d=4.0, L=length, hr=3.5, hk=4.0, mat='steel', id=id, grp=id, tess=0.05, rot=TO_Y, move=(x, bearing_y, 0))


X_HOOK = [
    (rod(-95, 95, grp='rod'), (0, 0, 0)),
    (step('clamp-rear', grp='rear'), (0, -48, 0)),
    (m4_nut('nut0', -16.5), (0, -92, 0)),
    (m4_nut('nut1', 16.5), (0, -92, 0)),
    (step('clamp-front', grp='front'), (0, 52, 0)),
    (m4_bolt('bolt0', -16.5, 14.4, 30.0), (0, 118, 0)),
    (m4_bolt('bolt1', 16.5, 14.4, 30.0), (0, 118, 0)),
    (step('cover', grp='cover'), (0, 178, 0)),
    (step('hook-j', grp='hook'), (0, 52, 78)),
    (dict(kind='nut', af=5.5, h=2.4, d=3.0, mat='steel', id='locknut', grp='locknut', tess=0.05, move=(0, 19.5, -11.0)), (0, 52 - 34, 78)),
    (dict(kind='bolt', d=3.0, L=12.0, hr=2.75, hk=3.0, mat='steel', id='lockbolt', grp='lockbolt', tess=0.05, rot=RX180, move=(0, 19.5, -19.0)), (0, 52, -62)),
]
X_WALL = [
    (box((0, 44), (-80, -21), (-40, 40), 'wallsec', 'wall', grp='wall', tess=0.3,
         cut=[dict(kind='cyl', r=3.0, h=51, base=(0, -72, 0), dir=(0, 1, 0))]), (0, 0, 0)),
    (dict(kind='plug', d=6, L=30, mat='plug', id='plug', grp='plug', tess=0.03, rot=TO_Y, move=(0, -21, 0), clip=SECTION), (0, 0, 0)),
    (m4_nut('nut0', -16.5), (0, 40, 0)),
    (m4_nut('nut1', 16.5), (0, 40, 0)),
    (step('band-support', grp='band-support'), (0, 70, 0)),
    (dict(kind='screw', head='pan', d=5, L=50, mat='steel', id='screw', grp='screw', tess=0.04, rot=TO_Y,
          move=(0, WALL_SCREW['head_bottom_y'], 0)), (0, 150, 0)),
    (rod(-80, 80, grp='rod'), (0, 175, 0)),
    (step('band-front', grp='band-front'), (0, 212, 0)),
    (m4_bolt('bolt0', -16.5, 4.0, 20.0), (0, 262, 0)),
    (m4_bolt('bolt1', 16.5, 4.0, 20.0), (0, 262, 0)),
    (step('band-cover', grp='band-cover'), (0, 312, 0)),
]
SCREW_OFFSET_Y = 150.0
CAM_EXPLODE = (-1.55, 0.95, 0.62)
CAM_EXPLODE_M = (-0.5, 1.0, 0.9)
AXES_HOOK = [((sx, -112, 0), (sx, 160, 0)) for sx in (-16.5, 16.5)] + [
    ((0, -70, 0), (0, 200, 0)),
    ((0, 71.5, 10), (0, 71.5, 120)),
    ((0, 71.5, -90), (0, 71.5, -8)),
    ((0, 30, 68), (0, 64, 68)),
]
AXES_WALL = [((0, -76, 0), (0, 335, 0))] + [((sx, 18, 0), (sx, 285, 0)) for sx in (-16.5, 16.5)]

FAMILY = [
    ('hook-j', [step('hook-j')]),
    ('hook-j-deep', [step('hook-j-deep')]),
    ('hook-horn-35', [step('hook-horn-35')]),
    ('hook-soft-45', [step('hook-soft-45')]),
    ('ring-holder', [step('ring-holder')]),
    ('u-holder', [step('u-holder')]),
    ('shelf', [step('shelf-adapter-top'), moved(step('shelf-adapter-bottom'), dz=-SHELF_SPACING), step('shelf-bracket')]),
    ('yours', [dict(step('hook-j'), clip=dict(size=(60, 27.3, 60), base=(-30, 0, -30)), id='interface')]),
]
YOURS_BOX = dict(x=(-22, 22), y=(27.3, 74), z=(-14, 23))


def spec():
    s = {'project': str(PROJECT), 'scenes': {}}
    sc = s['scenes']
    for cam in ('room', 'room_m'):
        E, T = HERO_CAMS[cam]
        sc[cam] = dict(persp=dict(eye=E, target=T, f=1000.0), deflection=0.3, tess=0.4, layers={
            st: {'own': wall_parts(st) + room_parts(ROOM_DEPTH)} for st in ('use', 'system', 'frame')})
    sc['xhook'] = dict(camera=CAM_EXPLODE, deflection=0.03, tess=0.06,
                       layers={'x': {'own': [moved(p, *o) for p, o in X_HOOK]}})
    sc['xwall'] = dict(camera=CAM_EXPLODE, deflection=0.03, tess=0.06,
                       layers={'x': {'own': [moved(p, *o) for p, o in X_WALL]}})
    sc['xhook_m'] = dict(sc['xhook'], camera=CAM_EXPLODE_M)
    sc['xwall_m'] = dict(sc['xwall'], camera=CAM_EXPLODE_M)
    fam = {'clamp': {'own': [rod(-200, 200)] + clamp(cover=True)},
           'clamp_short': {'own': [rod(-110, 200)] + clamp(cover=True)}}
    for name, parts in FAMILY:
        fam[name] = {'own': parts}
    sc['family'] = dict(camera=CAM_HEADS, deflection=0.04, tess=0.08, layers=fam)
    bed, slices = [], {}
    for name, rot, bx, by, _ in PRINT_SET:
        p = step(name, grp=name, bed=(bx, by), tess=0.08)
        if rot:
            p['rot'] = rot
        bed.append(p)
        slices[name] = {'part': p, 'step': 1.0, 'deflection': 0.05}
    sc['print'] = dict(camera=CAM_PRINT, deflection=0.05, tess=0.1, layers={'bed': {'own': bed}}, slices=slices)
    return s


if __name__ == '__main__':
    print(json.dumps(spec(), indent=1)[:1500])

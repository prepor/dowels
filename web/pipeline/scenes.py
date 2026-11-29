"""Scene definitions: which real CAD parts go into which drawing, where, and from which side.

Coordinates: clamp-local for single-clamp scenes (rod axis x = y = 0, wall at y = -21, receiver centre z = 0,
+y into the room); wall frame for the wall scenes (wall y = 0, rods at y = 21, z = 0 at the rod bottoms).
Numbers come from the project's JSON / manifest, except the drawing choices marked as such (cameras, layout).
"""
import json
import math
from contextlib import contextmanager
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]           # .../Dowel Wall Storage
ACC = 'cad/accessories/'
LAYOUT = json.loads((PROJECT / 'cad/integration/layout.json').read_text())
MANIFEST = json.loads((PROJECT / 'cad/accessories/manifest.json').read_text())
RING_HOLDER = json.loads((PROJECT / 'cad/accessories/ring-holder.json').read_text())
U_HOLDER = json.loads((PROJECT / 'cad/accessories/u-holder.json').read_text())
SHELF = json.loads((PROJECT / 'cad/accessories/shelf-bracket.json').read_text())
MODEL = json.loads((PROJECT / 'cad/model.json').read_text())['parameters']
AXIS_Y = LAYOUT['shared_constants']['AXIS_Y']
DOWEL_R = LAYOUT['shared_constants']['DOWEL_D'] / 2
DOWEL_X = MODEL['DOWEL_X']
SHELF_SPACING = SHELF['interface']['spacing']

# drawing choices: one sketchbook viewpoint per kind of drawing
CAM_CLOSE = (-1.0, 1.75, 0.95)       # the clamp story: from the room, a little right and above
CAM_HEADS = (-1.0, 1.6, 0.6)         # the accessories, lower so the shelf bracket shows under its board
CAM_WALL = (-0.62, 1.0, 0.16)        # the hero: the whole wall, nearly frontal
CAM_FRONT = (0.0, 1.0, 0.0)          # the closing elevation
CAM_PRINT = (-0.8, 1.0, 1.05)        # the print bed, from above


def step(name, mat='print', **kw):
    return dict(kind='step', file=ACC + name + '.step', mat=mat, id=name, **kw)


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
    """The printed head(s) for one accessory, in clamp-local coordinates (top clamp at z = 0)."""
    if kind == 'hook':
        return [step('hook-j')]
    if kind.startswith('hook-'):
        return [step(kind)]
    if kind == 'ring-holder':
        return [step('ring-holder')]
    if kind == 'u-holder':
        return [step('u-holder')]
    if kind == 'shelf':
        return [step('shelf-adapter-top'), moved(step('shelf-adapter-bottom'), dz=-SHELF_SPACING),
                step('shelf-bracket')]
    raise ValueError(kind)


def accessory(kind):
    parts = clamp(cover=kind != 'shelf') + head(kind)
    if kind == 'shelf':
        parts += [moved(p, dz=-SHELF_SPACING) for p in clamp(cover=False)]
    return parts


def board(width, thick=18.0, x=0.0):
    y0, y1 = SHELF['interface']['shelf_back'], SHELF['interface']['shelf_front']
    zb = SHELF['bracket']['step_bbox'][5]                   # the board rests on the bracket's top rail
    return dict(kind='box', size=(width, y1 - y0, thick), base=(x - width / 2, y0, zb), mat='board', id='board')


# ---- phantoms (not product): the maintainer's floor pump and a tennis racket, as analytic 3D polylines
def pump_phantom(n=72):
    """Barrel through the ring and a cap on top; clamp-local. Returns list of (polyline, kind)."""
    lay = RING_HOLDER['layout']
    r, cy = lay['bore_d'] / 2 - 0.2, lay['OY']
    z0, z1, cap = -230.0, 60.0, (21.0, 26.0)
    return dict(cyls=[(0.0, cy, r, z0, z1), (0.0, cy, cap[1], z1, z1 + cap[0])])


def racket_phantom():
    """The concept outline used by u_holder.py's own render: 685 long, 270 head, throat on the rims."""
    m = U_HOLDER['measured']
    y_r = m['pocket_y'][0] + 12
    L, Wd, Lh, hw, ss = 685.0, 270.0, 330.0, 16.0, 265.0
    cs, a, b = L - Lh / 2, Wd / 2, Lh / 2
    tT = -0.89
    T = (a * math.cos(tT), cs + b * math.sin(tT))
    tan_a = (T[0] - hw) / (T[1] - ss)
    s_rim = ss + (m['pocket_w'] / 2 - hw) / tan_a
    zr = m['collar_z'][1] - .5 - s_rim
    n = 90
    arc = [(a * math.cos(tT + (math.pi - 2 * tT) * i / n), cs + b * math.sin(tT + (math.pi - 2 * tT) * i / n)) for i in range(n + 1)]
    outer = [(-hw, 0), (hw, 0), (hw, ss)] + arc + [(-hw, ss), (-hw, 0)]
    inner = [((a - 13) * math.cos(2 * math.pi * i / n), cs + (b - 13) * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    throat = [(hw, ss), (0, cs - b + 13), (-hw, ss)]
    to3 = lambda pts: [(x, y_r, s + zr) for x, s in pts]
    return dict(lines=[to3(outer), to3(inner), to3(throat)])


# the rods and their band wall clamps: the project's own 1500 mm rods on three clamps (cad/wall-clamp manifest) unless
# a hero variant asks for other rods (see variant() below); the drawing's z = 0 is the rod bottoms
ROD_LEN = 1500
BAND_Z = None                        # None: the manifest's clamp_z (bottom 20, middle 750, top 1480)


def band_z():
    if BAND_Z is not None:
        return list(BAND_Z)
    fam = json.loads((PROJECT / 'cad/wall-clamp/manifest.json').read_text())['families']['band']
    return list(fam['clamp_z'].values())


def hook_windows(bands=None, margin=10.0):
    """hook-clamp height windows between band clamps: 116.5 mm above a band, 87.5 mm below the next (README, Hook
    placement rules; cad/integration/layout.json), kept `margin` inside"""
    bands = band_z() if bands is None else bands
    return [(a + 116.5 + margin, b - 87.5 - margin) for a, b in zip(bands[:-1], bands[1:])]


def band_frame():
    """Option B: five rods, each on its band wall clamps (support, front, cover) and a cap on the top end."""
    zs = band_z()
    out = []
    for k, x in enumerate(DOWEL_X):
        out.append(rod(0, ROD_LEN, x, AXIS_Y, id=f'rod{k + 1}', grp=f'rod{k + 1}', tess=0.25))
        for z in zs:
            for part in ('band-support', 'band-front', 'band-cover'):
                out.append(dict(kind='step', file=f'cad/wall-clamp/{part}.step', mat='print', id=part,
                                grp=f'band{k + 1}', move=(x, AXIS_Y, z), tess=0.12))
        out.append(dict(kind='step', file='cad/wall-clamp/band-cap.step', mat='print', id='band-cap',
                        grp=f'band{k + 1}', move=(x, AXIS_Y, zs[-1]), tess=0.12))
    return out


# the system on the wall (a drawing choice): clear of the band clamps at z 20 / 750 / 1480 and of each other.
# Every held thing below rests on the floor or the shelf, or hangs from a hook arm (hook-j arm floor at
# clamp-local z -5, y 37..52, i.e. wall-frame y 58..73). Checked by hand.
WALL_SET = [(1, 1340, 'hook'), (5, 1360, 'hook-horn-45'),
            (1, 1050, 'shelf'), (2, 1050, 'shelf'),
            (3, 640, 'hook-soft-45'), (2, 560, 'hook-j-deep'),
            (1, 150, 'ring-holder'), (5, 600, 'u-holder')]
# the hook-clamp height windows on band wall clamps (README "Hook placement rules", cad/integration/layout.json),
# kept 10 mm inside; and the spacing of hook clamps on one rod (the CAD limit 125, recommended 135)
HOOK_WINDOWS = [(136.5 + 10, 662.5 - 10), (866.5 + 10, 1392.5 - 10)]
HOOK_SPACING = 135.0
PUMP_MODE = 'stand'                  # 'hang' (a hero variant): the pump hangs from its holder, the foot off the floor
PUMP_BARREL_D = 35.1                 # the maintainer's pump (ACCESSORIES.md): the barrel the holder's ring snaps round
PUMP_HEAD_UNDERSIDE = 595.0          # the drawn pump standing: floor to the head's underside
assert HOOK_WINDOWS == hook_windows(), 'the hook windows no longer follow the band clamps'


@contextmanager
def variant(**layout):
    """A hero variant's wall: temporarily set this module's layout constants (WALL_SET, SHELF_BOARD, FLOOR, ROD_LEN,
    BAND_Z, ...), restoring them afterwards. HOOK_WINDOWS follows BAND_Z unless given. The page's hero enters here
    too (hero(): HEROES[HERO]); the defaults stay the hero before h2, which the hero variants are drawn against."""
    g = globals()
    unknown = set(layout) - set(g)
    assert not unknown, f'unknown layout names {unknown}'
    old = {k: g[k] for k in layout}
    old['HOOK_WINDOWS'] = g['HOOK_WINDOWS']
    g.update(layout)
    if 'HOOK_WINDOWS' not in layout:
        g['HOOK_WINDOWS'] = hook_windows()
    try:
        yield
    finally:
        g.update(old)
SHELF_BOARD = dict(x=65.0, width=230.0, z=1050.0)          # on the brackets of rods 1 and 2: x -50 .. 180
RACKETS = {  # frame mid-plane y in the holder's pocket (clamp-local, pocket y 44 .. 144): tennis at the back
    'racket_t': dict(kind='tennis', y=44.0 + 2.0 + 12.0),
    'racket_s': dict(kind='squash', y=44.0 + 2.0 + 24.0 + 4.0 + 10.0),
}
# rest positions found on the real solids by settle.py (touching, no overlap); defaults before the first run
SETTLE_FILE = Path(__file__).resolve().parent / 'settle.json'
SETTLE = {'racket_t': 0.0, 'racket_s': 0.0}
if SETTLE_FILE.exists():
    SETTLE.update(json.loads(SETTLE_FILE.read_text()))
# what each held thing rests on or hangs from (checked by collide.py: every one of these must be touched);
# 'group:part' names one part of a group (the cap must hang on the Horn itself, not just touch its clamp);
# 'on:' means it rests on that support: a 0.3 mm drop would cut into it (a sideways graze is not support)
HELD_SUPPORTS = {'board': ['acc2', 'acc3'], 'book0': ['board'], 'book1': ['board'], 'book2': ['board'],
                 'book3': ['board'], 'plant': ['board'], 'keys': ['acc0'],
                 'cap': ['on:acc1:hook-horn-45', SETTLE.get('bcap_contact', 'rod5')],
                 'tote': ['acc4'], 'pump': ['floor'], 'racket_t': ['acc7'], 'racket_s': ['acc7'], 'garment': ['acc1']}


# ---- rackets: plane outlines (u across, s along from the butt), pure Python so FreeCAD and the strings share them
RACKET_SPECS = {
    # tennis: 685 long, 270 x 335 head, 24 mm beam, open V throat closed by a yoke, 16 x 19 strings
    'tennis': dict(L=685.0, W=270.0, Lh=335.0, bw=14.0, depth=24.0, grip=195.0, grip_wd=(27.0, 23.5, 25.0, 22.0),
                   cap=(30.0, 26.0, 6.0), split=245.0, hw_split=13.0, hw_grip=11.5, yoke=12.0, mains=16, crosses=19),
    # squash: 686 long, 215 wide teardrop head with an open throat (no yoke: strings run down into it), 14 x 18
    'squash': dict(L=686.0, W=215.0, Lh=265.0, bw=12.0, depth=20.0, grip=185.0, grip_wd=(24.0, 21.0, 22.5, 20.0),
                   cap=(27.0, 23.0, 5.0), split=330.0, hw_split=11.0, hw_grip=10.0, yoke=None, mains=14, crosses=18),
}


def _clip(poly, a, b, c):
    """keep the part of a polygon with a*u + b*s <= c"""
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
    """inset of a convex CCW polygon by d: the intersection of its edges' inward half-planes"""
    out = [(-1e4, -1e4), (1e4, -1e4), (1e4, 1e4), (-1e4, 1e4)]
    for i in range(len(poly)):
        (u0, s0), (u1, s1) = poly[i - 1], poly[i]
        L = math.hypot(u1 - u0, s1 - s0)
        if L < 1e-9:
            continue
        nu, ns = (s1 - s0) / L, -(u1 - u0) / L                  # outward normal of a CCW edge
        out = _clip(out, nu, ns, nu * u0 + ns * s0 - d)
    return out


def racket_geom(kind):
    g = dict(RACKET_SPECS[kind])
    L, a, b = g['L'], g['W'] / 2, g['Lh'] / 2
    sc = L - b
    P = (g['hw_split'], g['split'])

    def E(t):
        return (a * math.cos(t), sc + b * math.sin(t))

    def f(t):                                               # (E - P) x E'(t): zero where the line from P is tangent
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
    outer = [P] + arc + [(-P[0], P[1])]                     # CCW: up the right, over the top, down the left
    inner = _inset(outer, g['bw'])
    ai, bi = a - g['bw'], b - g['bw']
    head = [(ai * math.cos(2 * math.pi * i / n), sc + bi * math.sin(2 * math.pi * i / n)) for i in range(n)]
    if g['yoke']:
        throat = _clip(inner, 0.0, 1.0, sc - bi - g['yoke'])   # the open V below the yoke
        holes, bed = [head, throat], ('ellipse', ai, bi, sc)
    else:
        holes, bed = [inner], ('poly', inner)
    shaft = [(-g['hw_grip'], g['grip'] - 2), (g['hw_grip'], g['grip'] - 2), (P[0], P[1] + 3), (-P[0], P[1] + 3)]
    g.update(outer=outer, holes=holes, shaft=shaft, bed=bed, sc=sc)
    return g


def _span(bed, axis, c):
    """the interval of the string bed along the line u = c (axis 'u') or s = c (axis 's')"""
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
    """world placement of a racket: plane origin (x, y, z of s = 0) in the holder on rod 5"""
    k, z, _ = [w for w in WALL_SET if w[2] == 'u-holder'][0]
    r = RACKETS[name]
    g = racket_geom(r['kind'])
    m = U_HOLDER['measured']
    # first guess: the shafts are 70 wide (the rims' inner faces) at s_rim; the rim tops at clamp-local z +1
    s_rim = g['split'] + (m['pocket_w'] / 2 - g['hw_split']) * (g['sc'] - g['split']) / (g['W'] / 2 - g['hw_split']) * 0.55
    return g, (DOWEL_X[k - 1], AXIS_Y + r['y'], z + m['collar_z'][1] - s_rim + SETTLE[name])


def racket_lines(name):
    """the string bed (mains and crosses, mid-plane) and an overgrip wrap on the grip's room-side face"""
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
    """Rodrigues rotation matrix about unit axis k by angle t."""
    kx, ky, kz = k
    c, s_, v = math.cos(t), math.sin(t), 1 - math.cos(t)
    return [[c + kx * kx * v, kx * ky * v - kz * s_, kx * kz * v + ky * s_],
            [ky * kx * v + kz * s_, c + ky * ky * v, ky * kz * v - kx * s_],
            [kz * kx * v - ky * s_, kz * ky * v + kx * s_, c + kz * kz * v]]


def matmul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def matvec(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def held_things():
    """What the wall holds when in use: simple solids at believable sizes (not product, not CAD)."""
    out = []
    zb = SHELF['bracket']['step_bbox'][5] + SHELF_BOARD['z']          # the board rests on the brackets' top rails
    x0 = SHELF_BOARD['x'] - SHELF_BOARD['width'] / 2
    y0, y1 = SHELF['interface']['shelf_back'] + AXIS_Y, SHELF['interface']['shelf_front'] + AXIS_Y
    out.append(dict(kind='box', size=(SHELF_BOARD['width'], y1 - y0, 18.0), base=(x0, y0, zb), mat='board', id='board', grp='board', tess=1.0))
    top = zb + 18.0
    # four books standing upright, a leafy plant at the left end of the board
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
    # keys on rod 1's top hook: the arm (22 x 9 mm, clamp-local z -14 .. -5) passes through a 34 mm ring, which
    # rests on the arm's two top corners; three keys hang from the ring
    k_, kz = [(k, z) for k, z, kind in WALL_SET if kind == 'hook'][0]   # the keys' J hook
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
    # a tote on rod 3's Soft J: the two straps go up over the arm, the bag hangs against the rod fronts
    k, sz, _ = [w for w in WALL_SET if w[2] == 'hook-soft-45'][0]
    tx, dz = DOWEL_X[k - 1], sz - 850.0               # the tote was drawn for a Soft J at z 850
    out.append(dict(kind='loft', sections=[(tx, 50, 690 + dz, 100, 8), (tx, 66, 600 + dz, 103, 24), (tx, 70, 470 + dz, 102, 28),
                                           (tx, 70, 400 + dz, 100, 26)], mat='fabric', id='tote', grp='tote', tess=0.6))
    arm_top = sz - 5 - 1.6                          # the strap arc rests on the Soft J's top edges (measured)
    for y_end, y_top in ((54, 66), (47, 61)):          # each strap: an arc over the arm, two straight runs down
        out.append(dict(kind='sweep', arc=True, pts=[(tx - 17, y_top, arm_top), (tx, y_top, arm_top + 8), (tx + 17, y_top, arm_top)],
                        r=4.0, mat='fabric', id='strap', grp='tote', tess=0.4))
        for sx in (-1, 1):
            out.append(seg((tx + sx * 17, y_top, arm_top), (tx + sx * 42, y_end, 688 + dz), 4.0, 'fabric', 'strap', 'tote'))
    # the floor pump stands on the floor; its holder (rod 1) grips the barrel near the top
    k, z, _ = [w for w in WALL_SET if w[2] == 'ring-holder'][0]
    ax, ay = DOWEL_X[k - 1], AXIS_Y + RING_HOLDER['layout']['OY']
    if PUMP_MODE == 'hang':
        out += hanging_pump(ax, ay, z)
        return out + rackets_held()
    r = RING_HOLDER['layout']['bore_d'] / 2 - 0.2
    out.append(dict(kind='box', size=(230, 70, 16), base=(ax - 115, ay - 35, FLOOR), mat='metal', id='foot', grp='pump', tess=0.5))
    top = z + 95                                       # the barrel's top, 95 mm above the holder's clamp
    out.append(dict(kind='cyl', r=r, h=top - (FLOOR + 16), base=(ax, ay, FLOOR + 16), mat='metal', id='barrel', grp='pump', tess=0.4))
    out.append(dict(kind='cyl', r=22, h=22, base=(ax, ay, top), mat='metal', id='pumpcap', grp='pump', tess=0.4))
    out.append(dict(kind='cyl', r=4.5, h=45, base=(ax, ay, top + 22), mat='metal', id='shaft', grp='pump', tess=0.4))
    out.append(dict(kind='cyl', r=13, h=170, base=(ax - 85, ay, top + 80), dir=(1, 0, 0), mat='obj', id='handle', grp='pump', tess=0.4))
    out.append(dict(kind='cyl', r=24, h=12, base=(ax, ay + r - 2, FLOOR + 80), dir=(0, 1, 0), mat='obj', id='gauge', grp='pump', tess=0.4))
    out.append(dict(kind='sweep', pts=[(ax + 28, ay + 16, FLOOR + 24), (ax + 75, ay + 58, FLOOR + 50), (ax + 105, ay + 78, FLOOR + 150),
                                       (ax + 98, ay + 74, FLOOR + 310), (ax + 60, ay + 48, FLOOR + 450), (ax + 24, ay + 20, top - 35),
                                       (ax + 18, ay + 17, top - 9)], r=5.0, mat='obj', id='hose', grp='pump', tess=0.4))
    return out + rackets_held()


def rackets_held():
    # a tennis racket at the back of the U holder (rod 5) and a squash racket in front of it: handles down
    # through the opening, the throat shafts resting on the two side rims, heads up, frames parallel to the wall
    out = []
    for name in RACKETS:
        g, at = racket_place(name)
        out.append(dict(kind='racket', geom={k: g[k] for k in ('outer', 'holes', 'shaft', 'depth', 'cap', 'grip_wd', 'grip')},
                        at=at, mat='obj', id=name, grp=name, tess=0.4))
    return out


def hanging_pump(ax, ay, z):
    """The floor pump hanging from its holder, as ACCESSORIES.md (Ring holder) describes it: the Ø35.1 barrel snapped in
    the C-ring, the head housing resting on the ring's flat top (clamp-local z +23), the foot well off the floor. The
    pump keeps the drawn pump's proportions: floor to the head's underside 595 mm when it stands. Inside the ring the
    barrel is drawn at the ring's bore (Ø33.4 less 0.1), from 3 mm under the ring: the ring's 0.85 mm a side snap preload
    is not drawn, and a lifted pump slides freely, as the real one does."""
    rb = PUMP_BARREL_D / 2
    head = z + 23 + 0.1                                  # the head's underside, resting on the ring top
    foot = head - PUMP_HEAD_UNDERSIDE
    ring_lo = z - 14
    out = [dict(kind='box', size=(230, 70, 16), base=(ax - 115, ay - 35, foot), mat='metal', id='foot', grp='pump', tess=0.5),
           dict(kind='cyl', r=rb, h=ring_lo - 3.2 - (foot + 16), base=(ax, ay, foot + 16), mat='metal', id='barrel', grp='pump', tess=0.4),
           dict(kind='cyl', r=RING_HOLDER['layout']['bore_d'] / 2 - 0.05, h=head - (ring_lo - 3.0), base=(ax, ay, ring_lo - 3.0), mat='metal',
                id='barrel-in-ring', grp='pump', tess=0.4),
           dict(kind='cyl', r=22, h=22, base=(ax, ay, head), mat='metal', id='pumpcap', grp='pump', tess=0.4),
           dict(kind='cyl', r=4.5, h=45, base=(ax, ay, head + 22), mat='metal', id='shaft', grp='pump', tess=0.4),
           dict(kind='cyl', r=13, h=170, base=(ax - 85, ay, head + 80), dir=(1, 0, 0), mat='obj', id='handle', grp='pump', tess=0.4),
           dict(kind='cyl', r=24, h=12, base=(ax, ay + rb - 2, foot + 80), dir=(0, 1, 0), mat='obj', id='gauge', grp='pump', tess=0.4),
           dict(kind='sweep', pts=[(ax + 28, ay + 16, foot + 24), (ax + 75, ay + 58, foot + 50), (ax + 105, ay + 78, foot + 150),
                                   (ax + 98, ay + 74, foot + 310), (ax + 60, ay + 48, foot + 430), (ax + 30, ay + 24, ring_lo - 40),
                                   (ax + 21, ay + 19, ring_lo - 22)], r=5.0, mat='obj', id='hose', grp='pump', tess=0.4)]
    return out


def hook_colliders():
    """Simple, slightly generous stand-ins near the top hook, for the garment-options simulations (mm, wall frame).
    The collision check (collide.py) then tests the result against the real solids."""
    fam = json.loads((PROJECT / 'cad/wall-clamp/manifest.json').read_text())['families']['band']
    boxes, cyls = [], []
    boxes.append(((-1600, -300, -350), (2700, 0.0, 2250)))                      # the wall
    for x in DOWEL_X:
        cyls.append((x, AXIS_Y, 0.0, 1500.0, DOWEL_R + 0.5))                    # the rods
        for z in fam['clamp_z'].values():                                       # band clamps (with covers)
            boxes.append(((x - 24.5, 0.0, z - 15.5), (x + 24.5, 41.0, z + 15.5)))
    for k, z, kind in WALL_SET:                                                 # hook clamps (with covers)
        x = DOWEL_X[k - 1]
        boxes.append(((x - 25.5, 0.0, z - 24.0), (x + 25.5, 49.0, z + 24.5)))
    k, z, _ = WALL_SET[1]                                                       # the Horn's arm and bowl
    boxes.append(((DOWEL_X[k - 1] - 9.5, 49.0, z - 15.0), (DOWEL_X[k - 1] + 9.5, 94.0, z - 5.0)))
    zb = SHELF['bracket']['step_bbox'][5] + SHELF_BOARD['z']
    x0 = SHELF_BOARD['x'] - SHELF_BOARD['width'] / 2
    y0, y1 = SHELF['interface']['shelf_back'] + AXIS_Y, SHELF['interface']['shelf_front'] + AXIS_Y
    boxes.append(((x0 - 1, y0 - 1, zb - 1), (x0 + SHELF_BOARD['width'] + 1, y1 + 1, zb + 19)))  # board
    boxes.append(((22.0, y0 + 20, zb + 18), (142.0, y0 + 194, zb + 18 + 244)))           # books
    for name in RACKETS:                                                        # racket heads (bounding boxes)
        g, (X, Y, Z) = racket_place(name)
        boxes.append(((X - g['W'] / 2 - 1, Y - g['depth'] / 2 - 1, Z + g['split']), (X + g['W'] / 2 + 1, Y + g['depth'] / 2 + 1, Z + g['L'] + 1)))
    return dict(boxes=boxes, cyls=cyls)


# garment options for the top hook on rod 5 (the comparison sheet; not on the page yet): garment_sim.py, settle.py
GARMENT_DIR = 'web/pipeline/garment'
GARMENT_OPTIONS = {'hoodie': 'cloth', 'fedora': 'felt', 'cap': 'felt', 'bcap': 'felt'}
BCAP = dict(a=93.0, b=93.0, c=93.0)                   # a baseball cap, an 18.6 cm crown (hemispherical); hung by its strap
# the cap exactly as it was in revision 5 (Andrey's report: it went through a rod): the negative test in collide.py
BCAP_REV5 = dict(r=100.0, tilt=-12.4062, rest=13.639, y=52.5)


def bcap_frame(tilt=None, rest=None, b=None, y=None):
    """the cap's hanging pose: back (the strap) up on the Horn's arm, crown to the room, peak down; tilted (bottom toward
    the wall, negative) until it rests on the first thing behind it, as settle.py solves it"""
    k, z, _ = WALL_SET[1]
    b = BCAP['b'] if b is None else b
    t = math.radians(SETTLE.get('bcap_tilt', -3.0) if tilt is None else tilt)
    R = matmul([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]],
               [[1, 0, 0], [0, 0, 1], [0, -1, 0]])            # local -y (back) -> up, +z (crown) -> room
    strap_in = matvec(R, (0, -(b - 2.2), 3.5))                   # the strap's inside, which rests on the arm
    rest = SETTLE.get('bcap', 0.0) if rest is None else rest
    y = SETTLE.get('bcap_y', 52.5) if y is None else y              # where along the arm: settle.py slides it into the bowl
    move = (DOWEL_X[k - 1] - strap_in[0], y - strap_in[1], z - 5.5 + rest - strap_in[2])
    return R, move


def bcap_seams():
    """the crown's six panel seams, from the button to the rim, in the wall frame"""
    R, mv = bcap_frame()
    a, b, c = BCAP['a'], BCAP['b'], BCAP['c']
    out = []
    for k in range(6):
        ph = math.radians(30 + 60 * k)
        line = []
        for i in range(25):
            th = math.radians(90 * i / 24)                      # from the top down to the rim
            pnt = (a * math.cos(ph) * math.sin(th) * 1.004, b * math.sin(ph) * math.sin(th) * 1.004, c * math.cos(th) * 1.004)
            q = matvec(R, pnt)
            line.append(tuple(q[j] + mv[j] for j in range(3)))
        out.append(line)
    return out


def garment_parts(name, grp='garment'):
    if name == 'bcap':
        R, mv = bcap_frame()
        return [dict(kind='bcap', a=BCAP['a'], b=BCAP['b'], c=BCAP['c'], rot=R, move=mv, mat='felt', id='bcap',
                     grp=grp, tess=0.3)]
    if name == 'bcap_rev5':                                    # Andrey's case, for the negative test only
        r = BCAP_REV5['r']
        R, mv = bcap_frame(BCAP_REV5['tilt'], BCAP_REV5['rest'], r, BCAP_REV5['y'])
        return [dict(kind='bcap', a=r, b=r, c=r, rot=R, move=mv, mat='felt', id='bcap', grp=grp, tess=0.3)]
    hung = PROJECT / GARMENT_DIR / f'{name}_hung.obj'          # the hats, settled by settle.py
    f = f'{GARMENT_DIR}/{name}_hung.obj' if hung.exists() else f'{GARMENT_DIR}/{name}.obj'
    return [dict(kind='mesh', file=f, mat=GARMENT_OPTIONS[name], id=name, grp='garment')]


def option_parts(name):
    return band_frame() + system_parts() + held_things() + garment_parts(name)


def wall_parts(state='use'):
    own = band_frame()
    if state in ('system', 'use'):
        own += system_parts()
    if state == 'use':
        own += held_things() + garment_parts('bcap', grp='cap')    # the maintainer's pick: a baseball cap on the Horn
    return own


# ---- print poses: STL = R . STEP + t (manifest); we only need R, then each part is placed on our bed
RX90 = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
RXM90 = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
FLAT = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]            # shelf bracket: its 12 mm thickness becomes the height
PRINT_SET = [  # (part, rotation, bed x, bed y, rotate about z in deg) -- bed layout is a drawing choice
    ('shelf-bracket', FLAT, 85, 210, 0),
    ('u-holder', None, 240, 215, 0),
    ('ring-holder', None, 60, 75, 0),
    ('clamp-front', None, 140, 70, 0),
    ('clamp-rear', RX90, 205, 70, 0),
    ('hook-j', None, 265, 70, 0),
    ('cover', RXM90, 140, 130, 0),
]
BED = (MODEL['BED_X'], MODEL['BED_Y'])


# ---- the room around the hero wall (simple drawn geometry; the system itself is the real CAD)
FLOOR = -350.0                     # rod bottoms 350 mm above the floor (a drawing choice)
ROOM_DEPTH = 1700.0                # the room stops well in front of both eyes (nothing behind the camera)
CEIL = 2250.0
ROOM_X = (-1600.0, 2700.0)
WIN = dict(x=(950.0, 1950.0), z=(450.0, 1950.0), frame=60.0, bar=40.0)
SUN = (-0.45, 0.30, -0.84)         # high sun through the window: the patches land near the wall
# a hero variant (h2) puts an interior door where the window is; the page's own hero keeps the window
OPENING = 'window'
DOOR = dict(x=(1000.0, 1900.0), h=2040.0, casing=60.0, lining=20.0, leaf_y=(-36.0, 4.0), handle_h=1050.0,
            switch_x=800.0, switch_h=1050.0)
LIGHT = None                       # (x, z) the wall and floor are lightest round; None: the window's centre


def light_centre():
    """where the room's tone is lightest: the window's centre (the page's hero), or LIGHT (a variant)"""
    if LIGHT is not None:
        return LIGHT
    return ((WIN['x'][0] + WIN['x'][1]) / 2, (WIN['z'][0] + WIN['z'][1]) / 2)


def box(x, y, z, mat, id, **kw):
    d = dict(kind='box', size=(x[1] - x[0], y[1] - y[0], z[1] - z[0]), base=(x[0], y[0], z[0]), mat=mat, id=id,
             grp=kw.pop('grp', 'room'), tess=kw.pop('tess', 2.0))
    d.update(kw)
    return d


def door_parts():
    """an interior door where the window was: the opening (to the floor), a 60 mm casing round it, the lining in the
    reveal, the closed leaf, a lever handle and escutcheon on the side toward the system, two hinges, a light switch"""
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
           box((x0 + L + 1, x1 - L - 1), (ly0, ly1), (FLOOR + 8, top - L - 1), 'leaf', 'doorleaf'),     # a pale tone (build)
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
    if OPENING == 'door':                         # (a variant) the same room, the window replaced by a door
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
    wx, wz, fr, bar = WIN['x'], WIN['z'], WIN['frame'], WIN['bar']
    back = box(ROOM_X, (-240, 0), (FLOOR, CEIL), 'wall', 'backwall',
               cut=[dict(size=(wx[1] - wx[0], 400, wz[1] - wz[0]), base=(wx[0], -300, wz[0]))])
    frame = box(wx, (-150, -80), wz, 'frame', 'winframe',
                cut=[dict(size=(wx[1] - wx[0] - 2 * fr, 200, wz[1] - wz[0] - 2 * fr), base=(wx[0] + fr, -200, wz[0] + fr))])
    xm = (wx[0] + wx[1]) / 2
    zt = wz[0] + (wz[1] - wz[0]) * 0.62
    mull = box((xm - bar / 2, xm + bar / 2), (-140, -90), (wz[0] + fr, wz[1] - fr), 'frame', 'mullion')
    tran = box((wx[0] + fr, wx[1] - fr), (-140, -90), (zt - bar / 2, zt + bar / 2), 'frame', 'transom')
    sill = box((wx[0] - 40, wx[1] + 40), (-60, 55), (wz[0] - 30, wz[0]), 'frame', 'sill')
    left = box((ROOM_X[1], ROOM_X[1] + 100), (-240, depth), (FLOOR, CEIL), 'wall', 'leftwall')
    right = box((ROOM_X[0] - 100, ROOM_X[0]), (-240, depth), (FLOOR, CEIL), 'wall', 'rightwall')
    floor = box(ROOM_X, (-240, depth), (FLOOR - 40, FLOOR), 'floor', 'floor')
    skirt_b = box(ROOM_X, (0, 14), (FLOOR, FLOOR + 70), 'frame', 'skirt')
    skirt_l = box((ROOM_X[1] - 14, ROOM_X[1]), (0, depth), (FLOOR, FLOOR + 70), 'frame', 'skirt2')
    skirt_r = box((ROOM_X[0], ROOM_X[0] + 14), (0, depth), (FLOOR, FLOOR + 70), 'frame', 'skirt3')
    return [back, frame, mull, tran, sill, left, right, floor, skirt_b, skirt_l, skirt_r]


def window_panes():
    """The four glass panes (world corners), for the sunlight patches on the floor (none with a door)."""
    if OPENING == 'door':
        return []
    wx, wz, fr, bar = WIN['x'], WIN['z'], WIN['frame'], WIN['bar']
    xm = (wx[0] + wx[1]) / 2
    zt = wz[0] + (wz[1] - wz[0]) * 0.62
    xs = [(wx[0] + fr, xm - bar / 2), (xm + bar / 2, wx[1] - fr)]
    zs = [(wz[0] + fr, zt - bar / 2), (zt + bar / 2, wz[1] - fr)]
    return [[(x0, -115, z0), (x1, -115, z0), (x1, -115, z1), (x0, -115, z1)] for x0, x1 in xs for z0, z1 in zs]


# the hero crops: horizontal view (verticals stay vertical), the picture shifted on the image plane so that the
# rods take ROD_SHARE of its height; the window and the sun patches stay in, the crop leans toward them
ROD_SHARE = 0.67
HERO_FRAME = {'room': dict(aspect=1.15, top=0.06, left_world=(1950, -100, 900)),
              'room_m': dict(aspect=0.8, top=0.06, left_world=(1250, -100, 900))}
HERO_CAMS = {'room': ((-300, 2600, 1050), (800, 0, 1050)),          # eye, target: 1.40 m above the floor
             'room_m': ((250, 2600, 1000), (520, 0, 1000))}         # the phone's: 1.35 m

# ---- the page's hero. Live since 8 Nov 2026 (Andrey: "yes, make it live"): hero variant h2 (hero-variants/h2.py,
# the hero variant h2), the page's own room, camera and pencil hand with an interior door where the window was and the
# system 2 m tall. HERO = 'window' brings back the hero before it (the defaults above; hero-variants/live-before-h2/).
HERO = 'h2'
H2_FLOOR = -93.0                     # 2000 mm rods, bottoms 93 mm above the floor (23 mm over the skirting)
HEROES = {
    'window': {},
    'h2': dict(
        ROD_LEN=2000, BAND_Z=[20.0, 20.0 + 1960.0 / 3, 20.0 + 2 * 1960.0 / 3, 1980.0], FLOOR=H2_FLOOR, PUMP_MODE='hang',
        # four band clamps a rod; every accessory at its height above the floor where the hook windows allow, the shelf
        # 82 mm lower (z 1225), the pump hanging from its holder at z 805, its foot 326 mm off the floor
        WALL_SET=[(1, 1597, 'hook'), (5, 1617, 'hook-horn-45'), (1, 1225, 'shelf'), (2, 1225, 'shelf'),
                  (3, 897, 'hook-soft-45'), (2, 817, 'hook-j-deep'), (1, 805, 'ring-holder'), (5, 857, 'u-holder')],
        SHELF_BOARD=dict(SHELF_BOARD, z=1225.0),
        HELD_SUPPORTS=dict(HELD_SUPPORTS, pump=['on:acc6:ring-holder', 'clear:floor:30']),
        # the same room (ceiling 2.60 m); a door instead of the window, the light lightest round the system
        CEIL=H2_FLOOR + 2600.0, OPENING='door', LIGHT=(200.0, H2_FLOOR + 1300.0),
        # the same cameras at the same height above the floor; the crop: the rods take 85 % of the height, 28 % of
        # the width is empty wall right of the system
        HERO_CAMS={k: ((E[0], E[1], E[2] - FLOOR + H2_FLOOR), (T[0], T[1], T[2] - FLOOR + H2_FLOOR))
                   for k, (E, T) in HERO_CAMS.items()},
        ROD_SHARE=0.85, HERO_FRAME={k: dict(v, right=0.28) for k, v in HERO_FRAME.items()}),
}


def hero():
    """the page's hero wall: its layout (HEROES[HERO]) set while inside"""
    return variant(**HEROES[HERO])


# ---- exploded sketches. Printed parts are the project STEPs. The bolts, nuts and the M3 lock are the project's own
# plain hardware shapes (accessories-layout.step, wall-clamp.FCStd). Only the wall screw and the plug are redrawn
# to read as a screw and a plug: a plain pan-head screw with a pointed tip (the page adds a few thread strokes) and
# a plain plug with its collar and one slot, seated in the wall, both at the project's own positions.
LAY_STEP = 'cad/integration/accessories-layout.step'
LAY0 = (-20.0, -21.0, -1330.0)        # first accessory's clamp centre back to clamp-local
TO_Y = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]            # builder's +z axis -> +y (head toward the room)


def lay_solid(i, id, mat='steel', **kw):
    return dict(kind='step', file=LAY_STEP, solids=[i], move=LAY0, mat=mat, id=id, grp=id, tess=0.05, **kw)


def wc_obj(name, id, mat='steel', **kw):
    return dict(kind='fcobj', file='cad/wall-clamp/wall-clamp.FCStd', obj=name, mat=mat, id=id, grp=id, tess=0.05, **kw)


def wc_step(name, mat='print', **kw):
    return dict(kind='step', file=f'cad/wall-clamp/{name}.step', mat=mat, id=name, grp=name, **kw)


SECTION = dict(size=(80, 200, 120), base=(0, -100, -60))   # keep x >= 0: the section plane x = 0 faces the viewer
WALL_SCREW = dict(head_bottom_y=-15.75, L=50.0, r=2.5)       # SPAX 5 x 50 pan head, as wall-clamp.FCStd places it

X_HOOK = [  # (part, offset) in clamp-local mm; real assembly axes: y for halves, bolts, nuts, cover; z for hook and lock
    (rod(-95, 95, grp='rod'), (0, 0, 0)),
    (step('clamp-rear', grp='rear'), (0, -48, 0)),
    (lay_solid(5, 'nut0'), (0, -92, 0)),
    (lay_solid(6, 'nut1'), (0, -92, 0)),
    (step('clamp-front', grp='front'), (0, 52, 0)),
    (lay_solid(3, 'bolt0'), (0, 118, 0)),
    (lay_solid(4, 'bolt1'), (0, 118, 0)),
    (step('cover', grp='cover'), (0, 178, 0)),
    (step('hook-j', grp='hook'), (0, 52, 78)),
    (lay_solid(8, 'locknut'), (0, 52 - 34, 78)),
    (lay_solid(7, 'lockbolt'), (0, 52, -62)),
]
X_WALL = [
    (box((0, 44), (-80, -21), (-40, 40), 'wallsec', 'wall', grp='wall', tess=0.3,
         cut=[dict(kind='cyl', r=3.0, h=51, base=(0, -72, 0), dir=(0, 1, 0))]), (0, 0, 0)),
    (dict(kind='plug', d=6, L=30, mat='plug', id='plug', grp='plug', tess=0.03, rot=TO_Y, move=(0, -21, 0), clip=SECTION), (0, 0, 0)),
    (wc_obj('ClampM4Nut0', 'nut0'), (0, 40, 0)),
    (wc_obj('ClampM4Nut1', 'nut1'), (0, 40, 0)),
    (wc_step('band-support'), (0, 70, 0)),
    (dict(kind='screw', head='pan', d=5, L=50, mat='steel', id='screw', grp='screw', tess=0.04, rot=TO_Y,
          move=(0, WALL_SCREW['head_bottom_y'], 0)), (0, 150, 0)),
    (rod(-80, 80, grp='rod'), (0, 175, 0)),
    (wc_step('band-front'), (0, 212, 0)),
    (wc_obj('ClampM4Bolt0', 'bolt0'), (0, 262, 0)),
    (wc_obj('ClampM4Bolt1', 'bolt1'), (0, 262, 0)),
    (wc_step('band-cover'), (0, 312, 0)),
]
SCREW_OFFSET_Y = 150.0
CAM_EXPLODE = (-1.55, 0.95, 0.62)
CAM_EXPLODE_M = (-0.5, 1.0, 0.9)     # phones: from the front and above, so the line of parts runs diagonally
AXES_HOOK = [((sx, -112, 0), (sx, 160, 0)) for sx in (-16.5, 16.5)] + [
    ((0, -70, 0), (0, 200, 0)),                     # rear, rod, front, cover: one line through the rod
    ((0, 71.5, 10), (0, 71.5, 120)),                # the hook drops into the slot from above
    ((0, 71.5, -90), (0, 71.5, -8)),                # the M3 lock screw comes up from below
    ((0, 30, 68), (0, 64, 68)),                     # its nut is pressed into the hook's tongue from behind
]
AXES_WALL = [((0, -76, 0), (0, 335, 0))] + [((sx, 18, 0), (sx, 285, 0)) for sx in (-16.5, 16.5)]

# ---- the universal clamp: one clamp, every head we have, each drawn on its own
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
YOURS_BOX = dict(x=(-22, 22), y=(27.3, 74), z=(-14, 23))   # the empty space a new head may take (drawn as a ghost)


def spec():
    s = {'project': str(PROJECT), 'scenes': {}}
    sc = s['scenes']
    with hero():                                       # the page's hero: HEROES[HERO]
        for cam, depth in (('room', ROOM_DEPTH), ('room_m', ROOM_DEPTH)):
            E, T = HERO_CAMS[cam]
            sc[cam] = dict(persp=dict(eye=E, target=T, f=1000.0), deflection=0.3, tess=0.4, layers={
                st: {'own': wall_parts(st) + room_parts(depth)} for st in ('use', 'system', 'frame')})
    P = dict(eye=(-300, 2600, 1050), target=(800, 0, 1050), f=1000.0)
    sc['opts'] = dict(persp=P, deflection=0.3, tess=0.4, layers={
        n: {'own': option_parts(n) + room_parts(ROOM_DEPTH)} for n in GARMENT_OPTIONS
        if n == 'bcap' or (PROJECT / GARMENT_DIR / f'{n}.obj').exists()})
    # close-ups of the cap: front (from the room), side (from beyond rod 5), top (cut at z 1300), orthographic, the
    # hero's own parts clipped to a window round the cap (the wall included)
    win = ((235.0, -12.0, 1030.0), (525.0, 240.0, 1440.0))
    top = ((235.0, -12.0, 1030.0), (525.0, 240.0, 1300.0))
    near = [p for p in wall_parts('use') + room_parts(ROOM_DEPTH) if p.get('grp') != 'room' or p.get('id') == 'backwall']
    for name, cam, w in (('capfront', (0.0, 1.0, 0.0), win), ('capside', (1.0, 0.0, 0.0), win), ('captop', (0.0, 1e-4, 1.0), top)):
        sc[name] = dict(camera=cam, deflection=0.04, tess=0.15, layers={'v': {'own': [dict(p, wclip=w) for p in near]}})
    sc['xhook'] = dict(camera=CAM_EXPLODE, deflection=0.03, tess=0.06,
                       layers={'x': {'own': [moved(p, *o) for p, o in X_HOOK]}})
    sc['xwall'] = dict(camera=CAM_EXPLODE, deflection=0.03, tess=0.06,
                       layers={'x': {'own': [moved(p, *o) for p, o in X_WALL]}})
    sc['xhook_m'] = dict(sc['xhook'], camera=CAM_EXPLODE_M)
    sc['xwall_m'] = dict(sc['xwall'], camera=CAM_EXPLODE_M)
    fam = {'clamp': {'own': [rod(-200, 200)] + clamp(cover=True)},
           'clamp_short': {'own': [rod(-110, 200)] + clamp(cover=True)}}    # the phone drawing: room for the "?" label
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

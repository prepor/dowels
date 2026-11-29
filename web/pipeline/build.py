"""Compose every drawing of the home page from the extracted CAD data.

    DOWELS_RAW=/path/raw.json python build.py          (DOWELS_ONLY=hero,xhook,... to build a subset)
    DOWELS_RAW=/path/raw/ python build.py              (fc_extract.py's DOWELS_OUT_DIR: one layer read at a time)

Writes assets/svg/*.svg (standalone, each with a tiny style block) and assets/svg/meta.json. With
DOWELS_OCCLUSION_CACHE=<dir> the hero drawings also leave their occlusion check's inputs there, for occlusion.py.
Deterministic: fixed seeds everywhere. Every build step prints its time.
"""
import json, math, os, time
from collections.abc import Mapping
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import Polygon
import draw
import scenes

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
OUT = Path(os.environ.get('DOWELS_SVG_OUT', SITE / 'assets' / 'svg'))   # the page's drawings unless told otherwise
OUT.mkdir(parents=True, exist_ok=True)
class Layers(Mapping):
    """A scene's layers as fc_extract.py's DOWELS_OUT_DIR leaves them, a file each, read when a drawing asks for one.
    One layer is held at a time across all scenes (the hero's are about 0.5 GB each as Python objects; all six at once
    took 3 GB)."""
    held = [None, None]                                  # (folder, layer), its data

    def __init__(self, folder):
        self.folder = folder
        self.names = sorted(p.stem for p in folder.glob('*.json'))

    def __getitem__(self, name):
        if name not in self.names:
            raise KeyError(name)
        if Layers.held[0] != (self.folder, name):
            Layers.held[:] = [None, None]                # let the last one go before reading the next
            Layers.held[:] = [(self.folder, name), json.loads((self.folder / f'{name}.json').read_text())]
        return Layers.held[1]

    def __iter__(self):
        return iter(self.names)

    def __len__(self):
        return len(self.names)


RAW = {}
for p in os.environ['DOWELS_RAW'].split(':'):
    if Path(p).is_dir():                                 # a scene a folder: scene.json, layers/<layer>.json
        for d in sorted(Path(p).iterdir()):
            if (d / 'scene.json').exists():
                RAW[d.name] = dict(json.loads((d / 'scene.json').read_text()), layers=Layers(d / 'layers'))
    else:
        RAW.update(json.load(open(p)))
META = {}


def timed(name):
    def wrap(fn):
        def run(*a, **k):
            t = time.time()
            r = fn(*a, **k)
            print(f'  [{time.time() - t:5.1f} s] {name}', flush=True)
            return r
        return run
    return wrap


# ------------------------------------------------------------------------------------------ helpers
def camera(scene):
    return tuple(np.array(v) for v in RAW[scene]['camera'])


def project(scene, P):
    """World points -> (projection-plane mm, depth key) exactly as the raster sees them."""
    r, u, e = camera(scene)
    P = np.asarray(P, float)
    sc = RAW[scene]
    if sc.get('f'):
        E, f = np.array(sc['eye']), sc['f']
        Q = P - E
        D = -(Q @ e)
        return np.c_[Q @ r, Q @ u] * (f / D)[:, None], 1.0 / D
    return np.c_[P @ r, P @ u], P @ e


def own_bbox(layer, which=None):
    vs = [np.asarray(p['v']).reshape(-1, 3) for p in layer['parts'] if p['own'] and (which is None or which(p))]
    v = np.concatenate(vs)
    return v[:, 0].min(), v[:, 1].min(), v[:, 0].max(), v[:, 1].max()


def families(k=1.0, board_angle=0.0):
    F = [
        dict(angle=58, spacing=3.6, thr=0.50, len=(10, 26), mats=['print'], cls='h'),
        dict(angle=-32, spacing=4.4, thr=0.73, len=(8, 18), mats=['print'], cls='hd'),
        dict(angle=58, spacing=4.8, thr=0.60, len=(10, 24), mats=['stone'], cls='h'),
        dict(angle=90, spacing=2.4, thr=0.64, len=(16, 44), mats=['pine'], cls='hp', jit=0.2),
        dict(angle=90, spacing=8.0, thr=0.0, len=(24, 90), mats=['pine'], cls='hg', jit=0.15, gap=(6, 40)),
        dict(angle=board_angle, spacing=6.0, thr=0.0, len=(20, 70), mats=['board'], cls='hg', jit=0.15, gap=(6, 30)),
        dict(angle=board_angle + 60, spacing=4.0, thr=0.42, len=(8, 20), mats=['board'], cls='hp'),
        dict(angle=58, spacing=3.4, thr=0.40, len=(8, 22), mats=['steel', 'metal', 'obj', 'book', 'fabric', 'plug'], cls='h'),
        dict(angle=-32, spacing=4.0, thr=0.66, len=(6, 16), mats=['steel', 'metal', 'obj', 'book', 'fabric', 'plug'], cls='hd'),
        dict(angle=40, spacing=2.6, thr=0.30, len=(3, 9), mats=['plant'], cls='hd', gap=(0.5, 2.0)),
        dict(angle=82, spacing=2.9, thr=0.40, len=(10, 34), mats=['wool'], cls='h', jit=0.25, gap=(1.0, 3.5)),
        dict(angle=84, spacing=3.4, thr=0.36, len=(14, 40), mats=['cloth'], cls='hp', jit=0.2, gap=(1.5, 5.0)),
        dict(angle=30, spacing=4.2, thr=0.58, len=(8, 20), mats=['cloth'], cls='h', gap=(1.5, 4.0)),
        dict(angle=60, spacing=3.4, thr=0.42, len=(10, 26), mats=['felt'], cls='h'),
        dict(angle=24, spacing=3.6, thr=0.66, len=(6, 16), mats=['wool'], cls='hd', gap=(1.0, 3.0)),
        dict(angle=-50, spacing=3.0, thr=0.62, len=(3, 8), mats=['plant'], cls='hd', gap=(0.5, 2.0)),
        dict(angle=45, spacing=3.0, thr=0.4, len=(40, 400), mats=['wallsec'], cls='hp', jit=0.1, gap=(0.5, 1)),
    ]
    for f in F:
        f['spacing'] *= k
        f['len'] = (f['len'][0] * k, f['len'][1] * k)
    return F


ROOM_FAM = [
    dict(angle=7, spacing=5.2, thr=0.36, len=(10, 26), mats=['floor'], cls='hw', gap=(4, 16)),
    dict(angle=66, spacing=4.2, thr=0.22, len=(10, 26), mats=['frame'], cls='h'),
]


def orient(p):
    a, b = p[0], p[-1]
    if (a[1] - b[1]) > 2 or (abs(a[1] - b[1]) <= 2 and a[0] > b[0]):
        return p[::-1]
    return p


def make(scene, lname, view, seed, k=1.0, wob=0.35, fill=False, hatch=True, ss=2, lw_min=1.2, sil_gap=0.0,
         tone_fn=None, extra_fam=()):
    L = RAW[scene]['layers'][lname]
    lay = draw.Layer(L, view, ss=ss, seed=seed, sil_gap=sil_gap)
    lines = lay.lines(min_len=lw_min) + lay.mesh_lines()
    tone, mats = lay.tone()
    if tone_fn:
        tone = tone_fn(lay, tone, mats)
    hat = lay.hatch(tone, mats, families(k) + list(extra_fam)) if hatch else []
    fl = lay.fill() if fill else []
    rng = np.random.default_rng(seed + 101)
    pl = draw.pencil_lines(lines, rng, wobble=wob)
    for l in pl:
        l['p'] = orient(l['p'])
    return lay, fl, hat, pl


ROLE_W = {'heavy': 'w3', 'edge': 'w2', 'soft': 'w1', 'echo': 'e2', 'room': 'wr'}
RANK = {'heavy': 0, 'edge': 1, 'room': 1, 'soft': 2, 'echo': 3}


def emit_lines(lines):
    """Static strokes, merged per weight class (no per-stroke animation any more: lighter files)."""
    by = {}
    for l in lines:
        by.setdefault(ROLE_W[l['role']], []).append(l['p'])
    return ''.join(f'<path class="ln {w}" d="{draw.d_of(ps)}"/>' for w, ps in by.items())


def emit_hatch(strokes):
    by = {}
    for p, cls, _ in strokes:
        by.setdefault(cls, []).append(p)
    return ''.join(f'<path class="{c}" d="{draw.d_of(ps)}"/>' for c, ps in by.items())


def emit_fill(fill):
    return f'<path class="fill" fill-rule="evenodd" d="{draw.d_of(fill, closed=True)}"/>' if fill else ''


def densify(pts, step=2.0):
    pts = np.asarray(pts, float)
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(np.linalg.norm(b - a) / step))
        out += list(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
    return np.array(out)


def visible_runs(scene, view, R, pts3, tol=0.8, rel=0.0035, min_len=2.0):
    """Project 3D polylines and keep what the CAD does not hide (grids, strings, glints, axes)."""
    xy, d = project(scene, pts3)
    P = view.px(xy)
    q = np.floor(P * R.ss).astype(int)
    ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < R.W) & (q[:, 1] < R.H)
    dz = np.full(len(P), -np.inf)
    dz[ok] = R.depth[q[ok, 1], q[ok, 0]]
    vis = (d >= dz * (1 - rel)) if R.persp else (d >= dz - tol)
    vis &= ok
    runs, cur = [], []
    for i in range(len(P)):
        if vis[i]:
            cur.append(P[i])
        elif cur:
            runs.append(np.array(cur)); cur = []
    if cur:
        runs.append(np.array(cur))
    return [r for r in runs if len(r) > 1 and draw.length(r) >= min_len]


def write(name, w, h, body, cls, title):
    s = (f'<svg xmlns="http://www.w3.org/2000/svg" class="dw {cls}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
         f'role="img"><title>{title}</title><style>{draw.STYLE}</style>{body}</svg>')
    (OUT / f'{name}.svg').write_text(s)
    print(f'        {name}.svg {len(s) / 1024:.0f} KB', flush=True)
    return len(s)


# ------------------------------------------------------------------------------------------ hero: the room
def room_tone_fn(scene, view):
    sc = RAW[scene]
    f, E = sc['f'], np.array(sc['eye'])
    M = np.array(camera(scene))
    sun = np.array(scenes.SUN); sun = sun / np.linalg.norm(sun)
    patches = []
    for pane in scenes.window_panes():
        P = np.array(pane, float)
        t = (scenes.FLOOR - P[:, 2]) / sun[2]
        Q = P + t[:, None] * sun
        patches.append(Polygon(Q[:, :2]))
    patch = shapely.union_all(patches)
    wc = np.array(scenes.light_centre())

    def fn(lay, tone, mats):
        R = lay.R
        H, W = R.depth.shape
        ys, xs = np.mgrid[0:H, 0:W]
        xp = (xs + 0.5) / R.ss / view.s + view.x0
        yp = view.y1 - (ys + 0.5) / R.ss / view.s
        valid = np.isfinite(R.depth) & (R.depth > 0)
        D = np.where(valid, 1.0 / np.where(valid, R.depth, 1), 0)
        q = np.stack([xp * D / f, yp * D / f, -D], -1)
        world = q @ M + E
        nw = R.normal @ M
        x, y, z = world[..., 0], world[..., 1], world[..., 2]
        t = tone.copy()
        wall = mats == 'wall'
        back = wall & (nw[..., 1] > 0.7)
        dist = np.hypot(x - wc[0], z - wc[1])
        t[back] = (0.02 + 0.5 * np.clip((dist - 700) / 2600, 0, 1) ** 1.4)[back]
        left = wall & (nw[..., 0] < -0.7) & (x > scenes.ROOM_X[1] - 5)
        t[left] = (0.30 + 0.25 * np.clip(y / 1800, 0, 1))[left]
        right = wall & (nw[..., 0] > 0.7) & (x < scenes.ROOM_X[0] + 5)
        t[right] = 0.5
        reveal = wall & (y < -1) & (np.abs(nw[..., 1]) < 0.5)
        t[reveal & (nw[..., 0] > 0.5)] = 0.62                    # the reveal side the sun does not reach
        t[reveal & (nw[..., 0] < -0.5)] = 0.06
        t[reveal & (nw[..., 2] < -0.5)] = 0.55
        t[reveal & (nw[..., 2] > 0.5)] = 0.05
        floor = mats == 'floor'
        fd = np.hypot(x - wc[0], y)
        t[floor] = (0.30 + 0.25 * np.clip(fd / 3000, 0, 1))[floor]
        lit = floor & shapely.contains_xy(patch, x, y)
        t[lit] = 0.02
        frame = mats == 'frame'
        lam = np.clip(-(nw @ sun), 0, 1)
        t[frame] = (0.05 + 0.32 * (1 - lam))[frame]
        t[mats == 'leaf'] = 0.06                         # a door leaf (variant h2): background, nearly paper, as glass was
        lay.wash = dict(back=back & ~reveal, left=left, right=right, floor=floor & ~lit,
                        shade=reveal & ((nw[..., 0] > 0.5) | (nw[..., 2] < -0.5)))
        return t
    return fn


def wash_svg(lay, scene, view, W, H):
    """Soft graphite tone (a blended-pencil wash) on walls and floor; sun patches and the window stay paper."""
    from skimage import measure
    lc = scenes.light_centre()
    win = view.px(project(scene, [(lc[0], -100, lc[1])])[0])[0]
    defs = (f'<defs><radialGradient id="wb" gradientUnits="userSpaceOnUse" cx="{win[0]:.0f}" cy="{win[1]:.0f}" r="{1.05 * W:.0f}">'
            '<stop offset=".12" stop-opacity="0"/><stop offset=".55" stop-opacity=".07"/><stop offset="1" stop-opacity=".16"/></radialGradient>'
            f'<linearGradient id="wf" gradientUnits="userSpaceOnUse" x1="0" y1="{H * 0.55:.0f}" x2="0" y2="{H:.0f}">'
            '<stop offset="0" stop-opacity=".05"/><stop offset="1" stop-opacity=".15"/></linearGradient></defs>')
    out = [defs]
    fills = {'back': 'url(#wb)', 'left': '#000', 'right': '#000', 'floor': 'url(#wf)', 'shade': '#000'}
    alpha = {'back': 1, 'left': .13, 'right': .15, 'floor': 1, 'shade': .2}
    for k, m in lay.wash.items():
        if not m.any():
            continue
        polys = []
        for c in measure.find_contours(np.pad(m.astype(float), 1), 0.5):
            c = (c[:, ::-1] - 1) / lay.R.ss
            if len(c) >= 4 and draw.length(c) > 12:
                polys.append(draw.simplify(c, 0.6))
        if polys:
            out.append(f'<path fill="{fills[k]}" fill-opacity="{alpha[k]}" fill-rule="evenodd" d="{draw.d_of(polys, closed=True)}"/>')
    return '<g class="wash">' + ''.join(out) + '</g>'


@timed('hero')
def hero(scene, state, W, aspect, seed):
    L = RAW[scene]['layers'][state]
    view, Hh = hero_view(scene, W, aspect, state)
    lay, fl, hat, pl = make(scene, state, view, seed=seed, k=0.9, wob=0.3, lw_min=1.0, sil_gap=60.0,
                            tone_fn=room_tone_fn(scene, view), extra_fam=ROOM_FAM)
    return hero_finish(scene, state, W, Hh, view, lay, hat, pl, seed)


def rod_silhouettes(scene, view, rods=(1, 2, 3, 4, 5), step=2.0):
    """the two silhouette lines of each rod as the camera sees them (vertical tangent lines of the cylinder), in px"""
    E = np.array(RAW[scene]['eye'], float) if RAW[scene].get('eye') else None
    out = []
    for k in rods:
        x, y, r = scenes.DOWEL_X[k - 1], scenes.AXIS_Y, scenes.DOWEL_R
        if E is not None:
            phi = math.atan2(E[1] - y, E[0] - x)
            alpha = math.acos(r / math.hypot(E[0] - x, E[1] - y))
        else:
            r_, u_, e_ = camera(scene)
            phi, alpha = math.atan2(e_[1], e_[0]), math.pi / 2
        for sgn in (-1, 1):
            px_, py_ = x + r * math.cos(phi + sgn * alpha), y + r * math.sin(phi + sgn * alpha)
            P = view.px(project(scene, [(px_, py_, z) for z in np.arange(0, scenes.ROD_LEN, 2.0)])[0])
            out.append(P)
    return out


def rod_occlusion(scene, view, R, lines, held, near=1.0, run=8.0):
    """Rod lines drawn over a held object: along each rod silhouette, where the raster's front-most part is a held
    object (the rod is behind it), no drawn line may follow the silhouette. Returns {(rod, group): length px} for runs
    of at least `run` px."""
    from scipy.spatial import cKDTree
    pts = [densify(np.asarray(p, float), 0.7) for p in lines if len(p) > 1]
    tree = cKDTree(np.concatenate(pts)) if pts else None
    from scipy.ndimage import binary_erosion
    groups = np.array([q.get('grp') for q in R_parts(R)] + [''])
    # the inside of the held objects, 3 px in from their outlines (an object's own edge may run along a rod's line)
    inner = binary_erosion(np.isin(groups[R.part], list(held)), iterations=int(3 * R.ss))
    bad = {}
    for i, sil in enumerate(rod_silhouettes(scene, view)):
        part, _ = R.lookup(sil)
        g = groups[part]
        q = np.floor(sil * R.ss).astype(int)
        ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < R.W) & (q[:, 1] < R.H)
        hidden = np.zeros(len(sil), bool)
        hidden[ok] = inner[q[ok, 1], q[ok, 0]]
        drawn = tree.query(sil, distance_upper_bound=near)[0] < near if tree is not None else np.zeros(len(sil), bool)
        # ... and it crosses one smooth surface there: the same part, normal and depth on both sides (an object's own
        # edge running along the rod's line has the rod, a crease or a depth step on one side)
        t = np.gradient(sil, axis=0)
        n = np.c_[-t[:, 1], t[:, 0]] / np.maximum(np.linalg.norm(t, axis=1), 1e-9)[:, None]
        p1, d1 = R.lookup(sil + n * 1.5)
        p2, d2 = R.lookup(sil - n * 1.5)
        q1 = np.clip(np.floor((sil + n * 1.5) * R.ss).astype(int), 0, [R.W - 1, R.H - 1])
        q2 = np.clip(np.floor((sil - n * 1.5) * R.ss).astype(int), 0, [R.W - 1, R.H - 1])
        dot = (R.normal[q1[:, 1], q1[:, 0]] * R.normal[q2[:, 1], q2[:, 0]]).sum(1)
        smooth = (p1 == p2) & (p1 >= 0) & (dot > 0.99) & (np.abs(d1 - d2) <= 0.003 * np.abs(d1))
        f = hidden & drawn & smooth
        # contiguous runs
        idx = np.flatnonzero(np.diff(np.r_[0, f.astype(int), 0]))
        for a, b in idx.reshape(-1, 2):
            L = draw.length(sil[a:b])
            if L >= run:
                key = (f'rod{i // 2 + 1}', str(g[a]))
                bad[key] = round(bad.get(key, 0) + L)
    return {f'{k[0]} over {k[1]}': v for k, v in bad.items()}


def R_parts(R):
    return R.parts_meta


def hero_view(scene, W, aspect, state='use'):
    fr = scenes.HERO_FRAME.get(scene, scenes.HERO_FRAME['room'])     # 'opts' shares the desktop hero's camera
    rx = scenes.DOWEL_X
    rods = project(scene, [(x, scenes.AXIS_Y, z) for x in rx for z in (0, scenes.ROD_LEN + 15)])[0]
    top_y, bot_y = rods[:, 1].max(), rods[:, 1].min()
    Hp = (top_y - bot_y) / scenes.ROD_SHARE             # image height in plane units: the rods take ROD_SHARE of it
    Wp = Hp * aspect
    sysx = project(scene, [(-140, 260, z) for z in (scenes.FLOOR, 700, 1100, 1450)] + [(600, 160, z) for z in (700, 1300)])[0][:, 0]
    right = sysx.max() + fr.get('right', 0.10) * Wp      # a margin right of the system; the window fills the left
    s = W / Wp
    Hh = int(W / aspect)
    view = draw.View(s, right - Wp, top_y + fr['top'] * Hp, W, Hh)
    print(f'        {scene}/{state}: rods {(top_y - bot_y) / Hp:.0%} of the drawing height')
    return view, Hh


def occlusion_check(scene, state, view, R, lines):
    """The drawing check: no rod line drawn over a held object; its negative, rod 5's lines drawn over everything, must
    be caught. Run by the build on every hero drawing, and by occlusion.py from the build's cache (check.sh)."""
    held = set(scenes.HELD_SUPPORTS) | {'books'}
    t = time.time()
    bad = rod_occlusion(scene, view, R, lines, held)
    neg = rod_occlusion(scene, view, R, lines + rod_silhouettes(scene, view, [5]), held)
    neg_txt = ('caught ' + str(neg) if neg else 'MISSED') if state == 'use' else 'n/a (no held objects in this state)'
    print(f'        {scene}/{state}: occlusion check, rod lines drawn over a held object: {bad or "none"}; '
          f'negative (rod 5 drawn over everything): {neg_txt} ({time.time() - t:.1f} s)')
    if state == 'use' and (bad or not neg):
        raise SystemExit(f'occlusion check failed in {scene}/{state}: {bad or "the negative was missed"}')
    return bad


def occlusion_cache(scene, state, view, R, lines):
    """What occlusion_check reads, for occlusion.py: the raster (per pixel its triangle and depth; per triangle its part
    and normal), the drawn lines, the view and the camera, tied to the drawing just written by its sha256. Written to
    DOWELS_OCCLUSION_CACHE (check.sh's cache, outside the checkout) when it is set."""
    import hashlib
    d = Path(os.environ['DOWELS_OCCLUSION_CACHE'])
    d.mkdir(parents=True, exist_ok=True)
    name = f'hero-{scene}-{state}'
    lens = np.array([len(p) for p in lines], np.int64)
    meta = dict(svg_sha256=hashlib.sha256((OUT / f'{name}.svg').read_bytes()).hexdigest(), scene=scene, state=state,
                view=[view.s, view.x0, view.y1, view.w, view.h], ss=R.ss, persp=R.persp, parts_meta=R.parts_meta,
                raw={k: v for k, v in RAW[scene].items() if k != 'layers'})
    np.savez_compressed(d / f'{name}.npz', meta=json.dumps(meta), tri=R.tri.astype(np.int32), depth=R.depth,
                        normals=R.normals, part_of_tri=R.part_of_tri, lens=lens,
                        pts=np.concatenate([np.asarray(p, float) for p in lines]) if lines else np.zeros((0, 2)))


def hero_finish(scene, state, W, Hh, view, lay, hat, pl, seed):
    R = lay.R
    lines = [l['p'] for l in pl]
    bad = occlusion_check(scene, state, view, R, lines)
    META.setdefault('occlusion', {})[f'{scene}-{state}'] = bad
    rng = np.random.default_rng(seed + 5)
    extra = []
    # floor boards: long joints toward the wall, staggered butt joints
    depth = scenes.ROOM_DEPTH
    fb = []
    for i, x in enumerate(np.arange(scenes.ROOM_X[0] + 70, scenes.ROOM_X[1], 142)):
        fb += visible_runs(scene, view, R, densify([(x, 2, scenes.FLOOR + 0.5), (x, depth, scenes.FLOOR + 0.5)], 25))
        for yb in np.arange(rng.uniform(200, 900), depth, rng.uniform(900, 1300)):
            fb += visible_runs(scene, view, R, densify([(x, yb, scenes.FLOOR + 0.5), (x + 142, yb, scenes.FLOOR + 0.5)], 10))
    extra.append(f'<path class="fb" d="{draw.d_of([draw.pencil(p, rng, 0.3) for p in fb])}"/>')
    # glass: two short glints per pane
    gl = []
    for pane in scenes.window_panes():
        P = np.array(pane, float)
        x0, x1, z0, z1 = P[0, 0], P[1, 0], P[0, 2], P[2, 2]
        for k in (0, 1):
            a = (x0 + (0.22 + 0.12 * k) * (x1 - x0), -116, z0 + (0.5 + 0.08 * k) * (z1 - z0))
            b = (x0 + (0.42 + 0.12 * k) * (x1 - x0), -116, z0 + (0.78 + 0.08 * k) * (z1 - z0))
            gl += visible_runs(scene, view, R, densify([a, b], 10), rel=0.01)
    extra.append(f'<path class="cn" d="{draw.d_of(gl)}"/>')
    if state == 'use':
        # the rackets' string beds (finer than their frames) and the overgrip wrap on their grips
        st, wr = [], []
        for name in scenes.RACKETS:
            strings, wrap = scenes.racket_lines(name)
            for sgm in strings:
                st += visible_runs(scene, view, R, densify(sgm, 4), rel=0.0012, min_len=1)
            for sgm in wrap:
                wr += visible_runs(scene, view, R, densify(sgm, 2), rel=0.0012, min_len=1)
        extra.append(f'<path class="st" d="{draw.d_of(st)}"/><path class="ln w1" d="{draw.d_of(wr)}"/>')
        # the cap's six crown seams
        cl = []
        for line in scenes.bcap_seams():
            for run in visible_runs(scene, view, R, densify(np.array(line), 3), rel=0.0015, min_len=2):
                cl.append(draw.pencil(run, rng, 0.2))
        extra.append(f'<path class="ln w1" d="{draw.d_of(cl)}"/>')
    body = (f'<rect class="paper" width="{W}" height="{Hh}"/>{wash_svg(lay, scene, view, W, Hh)}<g class="hx">{emit_hatch(hat)}</g>'
            + ''.join(extra) + f'<g class="lx">{emit_lines(pl)}</g>')
    # Historical h2 title: preserve the approved hero bytes (the names describe its example objects).
    title = {'use': 'The wall in use: five wooden rods on band wall clamps; a baseball cap hanging from a hook by '
                    'its strap, a tote and keys on hooks, a shelf with books and a plant, a tennis and a squash racket '
                    'in their holder and a floor pump standing in its holder, in a room with a sunny window.',
             'system': 'The system alone: rods, wall clamps, hook clamps, hooks, shelf brackets, '
                       'the pump holder and the racket holder, in a room with a window.',
             'frame': 'The frame alone: five wooden rods on their band wall clamps, in a room with a window.'}[state]
    if scenes.OPENING == 'door':                         # (a variant) the door instead of the window, the pump hanging
        title = (title.replace('in a room with a sunny window', 'beside an interior door').replace('in a room with a window', 'beside an interior door')
                 .replace('a floor pump standing in its holder', 'a floor pump hanging in its holder'))
    size = write(f'hero-{scene}-{state}', W, Hh, body, 'dw-hero', title)
    if os.environ.get('DOWELS_OCCLUSION_CACHE'):
        occlusion_cache(scene, state, view, R, lines)
    META.setdefault('hero', {})[f'{scene}-{state}'] = dict(w=W, h=Hh, kb=round(size / 1024))
    if state == 'use':
        # close-up boxes (fractions of the drawing) for the capture: the cap, and the two rackets with their holder
        crops = {}
        R_, mv = scenes.bcap_frame()
        a_, b_, c_ = scenes.BCAP['a'], scenes.BCAP['b'], scenes.BCAP['c']
        corners = [scenes.matvec(R_, (x, y, z)) for x in (-a_, a_) for y in (-b_, b_ + 72) for z in (-12, c_)]
        boxes = {'cap': np.array([[q[j] + mv[j] for j in range(3)] for q in corners])}
        rk = []
        for name in scenes.RACKETS:
            g, (X, Y, Z) = scenes.racket_place(name)
            rk += [[X + sx * g['W'] / 2, Y, Z + sz] for sx in (-1, 1) for sz in (0, g['L'])]
        boxes['racket'] = np.array(rk)
        for k, P in boxes.items():
            xy = view.px(project(scene, P)[0])
            lo, hi = xy.min(0), xy.max(0)
            pad = (0.9 if k == 'cap' else 0.08) * (hi - lo).max()      # the small cap: show its hook and rods too
            crops[k] = [round(float(v), 4) for v in ((lo[0] - pad) / W, (lo[1] - pad) / Hh, (hi[0] + pad) / W, (hi[1] + pad) / Hh)]
        cp = OUT / 'hero-crops.json'
        allc = json.loads(cp.read_text()) if cp.exists() else {}
        allc[scene] = crops
        cp.write_text(json.dumps(allc, indent=1))


# ------------------------------------------------------------------------------------------ exploded sketches
@timed('exploded')
def exploded(scene, axes, title, s=3.2, seed=71, k=1.0):
    L = RAW[scene]['layers']['x']
    bb = own_bbox(L)
    view = draw.View.fit(bb, s, (40, 40, 40, 40))
    r, u, e = camera(scene)
    wall_front = np.array([r[1], u[1], e[1]])            # world +y (the wall face) in camera space
    cut_n = -np.array([r[0], u[0], e[0]])                # world -x: the section plane x = 0 faces the viewer

    def cut_faces_only(lay, tone, mats):
        n = lay.R.normal
        wall = mats == 'wallsec'
        tone[wall] = 0.08                                  # the wall's own faces stay almost paper
        tone[wall & ((n @ cut_n) > 0.9)] = 0.6             # the cut through the wall: 45 deg section hatching
        tone[wall & ((n @ wall_front) > 0.9)] = 0.0
        tone[(mats == 'plug') & ((n @ cut_n) > 0.9)] = 0.0   # the plug's cut stays plain: a light outline only
        return tone
    lay, fl, hat, pl = make(scene, 'x', view, seed=seed, k=k, wob=0.3, lw_min=0.8, tone_fn=cut_faces_only)
    rng = np.random.default_rng(seed + 3)
    # assembly axes (dash-dot), each along the real direction the part travels into place
    cl = []
    for a, b in axes:
        for run in visible_runs(scene, view, lay.R, densify([a, b], 2), tol=40.0):
            cl.append(run)
    threads = []
    if scene.startswith('xwall'):
        ws = scenes.WALL_SCREW
        r0 = ws['r']
        tip = ws['head_bottom_y'] - ws['L'] + 6 + scenes.SCREW_OFFSET_Y
        top = ws['head_bottom_y'] - 4 + scenes.SCREW_OFFSET_Y
        th_c = math.atan2(e[2], e[0])                    # the half of the shank that faces the viewer
        for y0 in np.arange(tip, top, 6.0):              # one stroke every 6 mm: a hint, not every turn
            th = np.linspace(th_c - 1.35, th_c + 1.35, 14)
            pts = np.c_[(r0 + 0.05) * np.cos(th), y0 + 2.4 * (th - th[0]) / (2 * math.pi), (r0 + 0.05) * np.sin(th)]
            threads += visible_runs(scene, view, lay.R, pts, tol=0.6, min_len=1.0)
    body = (f'<g class="cx"><path class="cl" d="{draw.d_of(cl)}"/></g><g class="hx">{emit_hatch(hat)}</g>'
            f'<g class="lx">{emit_lines(pl)}</g>' + (f'<path class="ln w1" d="{draw.d_of(threads)}"/>' if threads else ''))
    size = write(scene, view.w, view.h, body, f'dw-x dw-{scene}', title)
    META[scene] = dict(w=view.w, h=view.h, kb=round(size / 1024))


# ------------------------------------------------------------------------------------------ the universal clamp
def glyph_path(char, size, cx, cy, font='InstrumentSerif-Regular.woff2'):
    """A character from the page's own serif, as an SVG path centred at (cx, cy): no font needed inside the SVG."""
    from fontTools.ttLib import TTFont
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.transformPen import TransformPen
    f = TTFont(str(SITE / 'assets' / 'fonts' / font))
    gs = f.getGlyphSet()
    name = f.getBestCmap()[ord(char)]
    bp = BoundsPen(gs)
    gs[name].draw(bp)
    x0, y0, x1, y1 = bp.bounds
    k = size / f['head'].unitsPerEm
    pen = SVGPathPen(gs)
    gs[name].draw(TransformPen(pen, (k, 0, 0, -k, cx - (x0 + x1) / 2 * k, cy + (y0 + y1) / 2 * k)))
    return pen.getCommands()


@timed('family')
def family(layout, name, seed=81):
    """One clamp in the middle; every head drawn on its own around it, each with a dotted line to the slot."""
    heads = [n for n, _ in scenes.FAMILY]
    W, H = layout['size']
    s = layout['s']
    cx, cy = layout['clamp']
    t0 = project('family', [(0, 19.5, 23)])[0][0]           # the slot's mouth: every head's tongue enters here
    centre = project('family', [(0, 0, 0)])[0][0]
    vc = draw.View(s, centre[0] - cx / s, centre[1] + cy / s, W, H)
    lay, fl, hat, pl = make('family', layout.get('clamp_layer', 'clamp'), vc, seed=seed, k=1.0, wob=0.3)
    mouth = vc.px([t0])[0]
    parts_svg = [f'<g class="hx">{emit_hatch(hat)}</g><g class="lx">{emit_lines(pl)}</g>']
    links, labels, yours_box = [], {}, None
    rng = np.random.default_rng(seed)
    for i, hname in enumerate(heads):
        hx, hy = layout['heads'][hname]
        v = draw.View(s, t0[0] - hx / s, t0[1] + hy / s, W, H)
        hl, hfl, hhat, hpl = make('family', hname, v, seed=seed + 10 + i, k=1.0, wob=0.3, fill=True)
        extra = ''
        b = own_bbox(RAW['family']['layers'][hname])
        if hname == 'yours':
            # the open head: the real tongue and plate, and a ghost of the space a new design may take, with a '?'
            B = scenes.YOURS_BOX
            corners = np.array([(x, y, z) for x in B['x'] for y in B['y'] for z in B['z']])
            P = v.px(project('family', corners)[0])
            edges = [(a_, b_) for a_ in range(8) for b_ in range(a_ + 1, 8) if bin(a_ ^ b_).count('1') == 1]
            ghost = [draw.pencil(densify([P[a_], P[b_]], 8), rng, 0.3) for a_, b_ in edges]
            mid = P.mean(0)
            extra = (f'<path class="gh" d="{draw.d_of(ghost)}"/>'
                     f'<path class="qm" d="{glyph_path("?", 0.62 * (P[:, 1].max() - P[:, 1].min()), mid[0] + 4, mid[1] + 2)}"/>')
            bx = project('family', corners)[0]
            b = (min(b[0], bx[:, 0].min()), min(b[1], bx[:, 1].min()), max(b[2], bx[:, 0].max()), max(b[3], bx[:, 1].max()))
            yours_box = [round((hx + (b[0] - t0[0]) * s) / W * 100, 2), round((hy - (b[3] - t0[1]) * s) / H * 100, 2),
                         round((hx + (b[2] - t0[0]) * s) / W * 100, 2), round((hy - (b[1] - t0[1]) * s) / H * 100, 2)]
        parts_svg.append(f'<g class="head" data-h="{hname}">{emit_fill(hfl)}<g class="hx">{emit_hatch(hhat)}</g>'
                         f'<g class="lx">{emit_lines(hpl)}</g>{extra}</g>')
        links.append(draw.pencil(densify([np.array([hx, hy]), mouth], 18), np.random.default_rng(seed + i), 0.4))
        labels[hname] = [round((hx + ((b[0] + b[2]) / 2 - t0[0]) * s) / W * 100, 2),
                         round((hy - (b[1] - t0[1]) * s + 12) / H * 100, 2)]
    body = f'<g class="cx"><path class="lk" d="{draw.d_of(links)}"/></g>' + ''.join(parts_svg)
    size = write(name, W, H, body, 'dw-family',
                 'One hook clamp in the middle; around it every head that slides into its slot: J hook, deep J hook, '
                 'Horn, Soft J, Ring holder, U holder, the shelf bracket with its two adapters, and an open head '
                 'with a question mark: design your own.')
    META[name] = dict(w=W, h=H, kb=round(size / 1024), labels=labels, yours_box=yours_box)


# ------------------------------------------------------------------------------------------ print bed
@timed('print')
def print_bed():
    L = RAW['print']['layers']['bed']
    bx, by = scenes.BED
    corners = [(0, 0, 0), (bx, 0, 0), (bx, by, 0), (0, by, 0)]
    cxy = project('print', corners)[0]
    bb = own_bbox(L)
    bb = (min(bb[0], cxy[:, 0].min()), min(bb[1], cxy[:, 1].min() - 8), max(bb[2], cxy[:, 0].max()), max(bb[3], cxy[:, 1].max()))
    s = 2.7
    view = draw.View.fit(bb, s, (30, 30, 30, 30))
    lay, fl, hat, pl = make('print', 'bed', view, seed=51, k=1.0, wob=0.3, hatch=False)
    R = lay.R
    rng = np.random.default_rng(52)
    lower = [(x, y, -6) for x, y, _ in corners]
    edge = [view.px(project('print', [corners[i], lower[i]])[0]) for i in (0, 1, 3)]
    front = view.px(project('print', [lower[3], lower[0], lower[1]])[0])
    grid = []
    for g in np.arange(25, bx, 25):
        grid += visible_runs('print', view, R, densify([(g, 0, 0), (g, by, 0)], 2), tol=0.4)
    for g in np.arange(25, by, 25):
        grid += visible_runs('print', view, R, densify([(0, g, 0), (bx, g, 0)], 2), tol=0.4)
    plate = visible_runs('print', view, R, densify(corners + [corners[0]], 2), tol=0.4)
    body = [f'<g class="bed"><path class="gr" d="{draw.d_of(grid)}"/>'
            f'<path class="ln w2" d="{draw.d_of([draw.pencil(p, rng, .3) for p in plate])}"/>'
            f'<path class="ln w1" d="{draw.d_of(edge + [front])}"/></g>']
    rings = []
    for name, rr in RAW['print']['slices'].items():
        for ring in rr:
            pts = np.asarray(ring[1:]).reshape(-1, 3)
            P = view.px(pts[:, :2])
            q = np.floor(P * R.ss).astype(int)
            ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < R.W) & (q[:, 1] < R.H)
            dz = np.full(len(P), np.inf)
            dz[ok] = R.depth[q[ok, 1], q[ok, 0]]
            vis = pts[:, 2] >= dz - 0.35
            idx = np.flatnonzero(np.diff(np.r_[0, vis.astype(int), 0]))
            for a, b in idx.reshape(-1, 2):
                if b - a >= 2 and draw.length(P[a:b]) > 1.5:
                    rings.append(P[a:b])
    body.append(f'<path class="ly" d="{draw.d_of(rings)}"/>')
    body.append(f'<g class="lx">{emit_lines(pl)}</g>')
    size = write('print', view.w, view.h, ''.join(body), 'dw-print',
                 'Every part standing on the print bed in its print pose, drawn as its printed layers: no supports.')
    META['print'] = dict(w=view.w, h=view.h, kb=round(size / 1024))


FAMILY_WIDE = dict(size=(1600, 1090), s=4.0, clamp=(800, 330), heads={
    'hook-j': (330, 80), 'hook-j-deep': (600, 80), 'hook-horn-35': (330, 390), 'hook-soft-45': (600, 390),
    'ring-holder': (400, 740), 'yours': (690, 760), 'shelf': (1540, 70), 'u-holder': (1300, 790)})
FAMILY_TALL = dict(size=(760, 1360), s=2.6, clamp=(390, 250), clamp_layer='clamp_short', heads={
    'hook-j': (290, 70), 'hook-j-deep': (640, 70), 'hook-horn-35': (290, 450), 'hook-soft-45': (640, 450),
    'ring-holder': (300, 660), 'yours': (660, 660), 'shelf': (300, 880), 'u-holder': (690, 900)})

def SPEC_PARTS(scene):
    return scenes.spec()['scenes'][scene]['layers']['v']['own']


@timed('cap view')
def capview(scene, s=3.6, seed=31):
    """an orthographic pencil close-up of the cap and everything around it (front, side, top), from the hero's solids"""
    L = RAW[scene]['layers']['v']
    bb = own_bbox(L)
    view = draw.View.fit(bb, s, (30, 30, 30, 30))
    lay, fl, hat, pl = make(scene, 'v', view, seed=seed, k=0.9, wob=0.25, lw_min=0.8)
    rng = np.random.default_rng(seed + 3)
    sm = []
    zmax = max(p['wclip'][1][2] for p in SPEC_PARTS(scene))
    for line in scenes.bcap_seams():
        line = np.array(line)
        line = line[line[:, 2] <= zmax]                    # the top view is cut at z 1300: no seam above the cut
        if len(line) > 1:
            sm += [draw.pencil(r, rng, 0.2) for r in visible_runs(scene, view, lay.R, densify(line, 3), tol=0.6, min_len=2)]
    body = (f'<rect class="paper" width="{view.w}" height="{view.h}"/><g class="hx">{emit_hatch(hat)}</g>'
            f'<g class="lx">{emit_lines(pl)}</g><path class="ln w1" d="{draw.d_of(sm)}"/>')

    out = HERE / 'views'
    out.mkdir(exist_ok=True)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {view.w} {view.h}" width="{view.w}" height="{view.h}">'
           f'<title>{scene}</title><style>{draw.STYLE}</style>{body}</svg>')
    (out / f'{scene}.svg').write_text(svg)
    print(f'        views/{scene}.svg {len(svg) / 1024:.0f} KB')


@timed('option panel')
def option_panel(name, crop, W0=1100, aspect=1.15, seed=21):
    """a garment option on the top hook, cropped from the hero's own camera and scale (for the comparison sheet)"""
    v0, H0 = hero_view('opts', W0, aspect, name)
    x0f, y0f, x1f, y1f = crop
    Wp, Hp = int((x1f - x0f) * W0), int((y1f - y0f) * H0)
    view = draw.View(v0.s, v0.x0 + x0f * W0 / v0.s, v0.y1 - y0f * H0 / v0.s, Wp, Hp)
    lay, fl, hat, pl = make('opts', name, view, seed=seed, k=0.9, wob=0.3, lw_min=1.0, sil_gap=60.0,
                            tone_fn=room_tone_fn('opts', view), extra_fam=ROOM_FAM)
    extra = ''
    if name == 'bcap':                                   # the crown's panel seams
        rng = np.random.default_rng(seed + 3)
        sm = []
        for line in scenes.bcap_seams():
            sm += [draw.pencil(r, rng, 0.2) for r in visible_runs('opts', view, lay.R, densify(np.array(line), 3), rel=0.0015, min_len=2)]
        extra = f'<path class="ln w1" d="{draw.d_of(sm)}"/>'
    body = (f'<rect class="paper" width="{Wp}" height="{Hp}"/>{wash_svg(lay, "opts", view, Wp, Hp)}'
            f'<g class="hx">{emit_hatch(hat)}</g><g class="lx">{emit_lines(pl)}</g>{extra}')
    n = {}
    for l in pl:
        if l.get('kind') == 'mesh':
            n[l['role']] = n.get(l['role'], 0) + 1
    print(f'        {name}: garment lines by weight {n}')
    write(f'opt-{name}', Wp, Hp, body, 'dw-hero', f'Garment option: {name} on the top hook')


if __name__ == '__main__':
    t = time.time()
    only = [x for x in os.environ.get('DOWELS_ONLY', '').split(',') if x]
    mp = OUT / 'meta.json'
    if only and mp.exists():
        META.update(json.loads(mp.read_text()))
    want = lambda n: not only or n in only
    if want('hero'):
        with scenes.hero():                              # the page's hero: scenes.HEROES[scenes.HERO]
            for st, seed in (('use', 11), ('system', 12), ('frame', 13)):
                hero('room', st, 1100, 1.15, seed)
                hero('room_m', st, 780, 0.8, seed)
    if want('xhook'):
        exploded('xhook', scenes.AXES_HOOK, 'Exploded hook clamp: the rear half and its two M4 nuts behind the rod, the front '
                 'and its two M4 bolts, the cover, the J hook dropping into the slot, its M3 nut and the M3 lock screw from below.')
    if want('xwall'):
        exploded('xwall', scenes.AXES_WALL, 'Exploded band wall clamp: the wall in section with the plug in its hole, the '
                 'support and its two M4 nuts, the wall screw, the rod, the front with its two M4 bolts, and the cover.')
    if want('xhook_m'):
        exploded('xhook_m', scenes.AXES_HOOK, 'Exploded hook clamp, seen from the front and above: rear half and its '
                 'M4 nuts, the rod, the front and its M4 bolts, the cover, the J hook above the slot, its M3 nut and lock screw.', s=3.0, k=1.35)
    if want('xwall_m'):
        exploded('xwall_m', scenes.AXES_WALL, 'Exploded band wall clamp, seen from the front and above: the wall in section '
                 'with the plug, support with two M4 nuts, wall screw, rod, front with two M4 bolts, cover.', s=2.6, k=1.35)
    if want('family'):
        family(FAMILY_WIDE, 'family-wide')
        family(FAMILY_TALL, 'family-tall')
    if want('print'):
        print_bed()
    if want('capviews'):
        for sc in ('capfront', 'capside', 'captop'):
            capview(sc)
    mp.write_text(json.dumps(META, indent=1))
    print(f'build total {time.time() - t:.1f} s')

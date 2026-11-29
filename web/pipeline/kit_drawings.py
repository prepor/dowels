"""The generator page's kit picture (generator README "The generator page"): the drawings it places, in the site's pencil, from the
generator's real parts (its built STLs in generator/out: Ø22, the default fits, reach 35, the default holders).

- Wall (the wall these settings make, seen from the front and a little from the side, orthographic, one scale):
  the rod with its break for each count of wall mounts a rod (2 .. 5), the wall clamp with and without its cover, the top cap, and a hook clamp with each hook or
  holder in it, with and without its cover. Each drawing records where the world origin (the rod's axis at the part's
  height) falls in it, so the page places them from the settings alone and redraws at once (demo/kitpic.ts).
- Contents (what's in the zip): every part the kit can hold, once, as it lies on the printer bed, one scale; the
  hardware drawn by hand at twice that scale.

Writes generator/demo/kit/*.svg and generator/demo/kit/sprites.ts (each drawing's size, anchor, the sha256 of its SVG
and of the geometry of each STL it was drawn from: the page check kit-drawings ties them together). A build step (seconds), not a check:
    sh py.sh pipeline/kit_drawings.py            (from web/; needs the generator's check scripts' out/)
From the mock-ups the maintainer chose on 2026-11-28.
"""
import hashlib, json, math, os, sys, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pencil_mesh as pencil                                     # noqa: E402

DWS = HERE.parents[1]                                            # Dowel Wall Storage/
OUT = Path(os.environ.get('DOWEL_OUT', DWS / 'generator' / 'out')).resolve()   # the generator's out/ (DOWEL_OUT)
KIT = DWS / 'generator' / 'demo' / 'kit'

# code -> (family folder, file stem): the STLs of the generator's own build at Ø22
PARTS = {
    'band-support': ('band', 'band-support'), 'band-front': ('band', 'band-front'), 'band-cover': ('band', 'band-cover'),
    'band-cap': ('band', 'band-cap'),
    'clamp-rear': ('hook-clamp', 'clamp-rear'), 'clamp-front': ('hook-clamp', 'clamp-front'), 'cover': ('hook-clamp', 'cover'),
    'hook-j': ('accessories', 'hook-j'), 'hook-horn': ('accessories', 'hook-horn-35'), 'hook-soft': ('accessories', 'hook-soft-35'),
    'ring-holder': ('accessories', 'ring-holder'), 'u-holder': ('accessories', 'u-holder'),
    'rail-piece': ('rail', 'rail-e2k'),
}


def read_stl(path):
    b = Path(path).read_bytes()
    n = int.from_bytes(b[80:84], 'little')
    a = np.frombuffer(b, dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('x', '<u2')]), count=n, offset=84)
    tri = a['v'].astype(np.float64).reshape(-1, 3)
    V, inv = np.unique(np.round(tri, 4), axis=0, return_inverse=True)
    F = inv.reshape(-1, 3)
    return V, F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]


def facets_hash(path):
    """The geometry an STL holds, whatever the order of its triangles: sha256 of its 50-byte facet records, sorted
    (demo/smoke.mjs computes the same to tie each drawing to the part it was drawn from)."""
    b = Path(path).read_bytes()
    n = int.from_bytes(b[80:84], 'little')
    return hashlib.sha256(b''.join(sorted(b[84 + 50 * i:134 + 50 * i] for i in range(n)))).hexdigest()


def sources(codes):
    """Each STL a drawing is drawn from, relative to generator/out, with its geometry's hash."""
    out = {}
    for c in codes:
        fam, stem = PARTS[c]
        out[f'{fam}/{stem}.stl'] = facets_hash(OUT / fam / f'{stem}.stl')
    return out


def rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {0: np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), 1: np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            2: np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


def part(code, frame='local'):
    """(V, F): 'print' as the STL lies on the bed; 'local' back in the clamp's frame (the rod's axis z through x = y = 0,
    the wall towards -y), by the inverse of the print pose build.json records."""
    fam, stem = PARTS[code]
    V, F = read_stl(OUT / fam / f'{stem}.stl')
    if frame == 'local':
        rec = next(v for v in json.loads((OUT / fam / 'build.json').read_text())['parts'].values()
                   if v.get('stl', '').endswith(f'/{stem}.stl'))
        R = np.eye(3)
        for i, deg in enumerate(rec['print_rotation']):
            if deg:
                R = rot(i, deg) @ R
        V = (V - np.asarray(rec['print_translation'])) @ R
    return V, F


# ------------------------------------------------------------------------------------------------------------ wall
CAM_W = pencil.camera(28, 20)
S_W = 1.32                                                       # px a mm
R_ROD = 11.0                                                     # Ø22
# heights (world z, mm) for each count of wall mounts a rod (2 .. 5, the kit's field): the top clamp, two rows of hooks,
# the middle clamps 150 apart | the rod's break (the kit has no rod length) | the bottom clamp
def layout(n):
    mids = [-268 - 150 * i for i in range(n - 2)]
    brk0 = (mids[-1] if mids else -212) - 38
    return dict(top=0, row1=-92, row2=-182, mids=mids, brk0=brk0, brk1=brk0 - 36, bot=brk0 - 66, end=brk0 - 98)


LAYOUTS = {n: layout(n) for n in range(2, 6)}
HEADS = {'hook-j': 'hook-j', 'hook-horn': 'hook-horn', 'hook-soft': 'hook-soft', 'ring-holder': 'ring-holder',
         'u-holder': 'u-holder'}


def anchored(meshes, seed, extra=None, crease=38.0, codes=()):
    """A drawing of meshes (world mm, the origin = the anchor) and where the origin falls in it; `codes`: the parts
    it is drawn from."""
    r = pencil.render(meshes, CAM_W, S_W, pad=(6, 6, 6, 6), seed=seed, extra=extra, hatch_k=0.9, crease=crease)
    v = r['view']
    o = v.px(np.array([[0.0, 0.0]]))[0]
    return r, v, dict(w=v.w, h=v.h, ox=round(float(o[0]), 2), oy=round(float(o[1]), 2), sources=sources(codes))


def rod_extra(rows):
    """The rod's break: paper over it between brk0 and brk1, with a wavy end each side."""
    return lambda view, _R: _rod_extra(view, rows)


def _rod_extra(view, rows):
    rng = np.random.default_rng(7)
    px = lambda p: view.px((np.atleast_2d(p) @ CAM_W.T)[:, :2])[0]
    a, b = px([0, 0, rows['brk0']]), px([0, 0, rows['brk1']])
    w = R_ROD * S_W + 3
    out = [f'<rect class="brk" x="{a[0] - w:.1f}" y="{a[1]:.1f}" width="{2 * w:.1f}" height="{b[1] - a[1]:.1f}"/>']
    for y in (a[1], b[1]):
        t = np.linspace(-1, 1, 24)
        p = pencil.draw.pencil(np.c_[a[0] + t * R_ROD * S_W, y + 2.2 * np.sin(t * math.pi)], rng, 0.2)
        out.append(f'<path class="ln w2" d="{pencil.draw.d_of([p])}"/>')
    return ''.join(out)


def wall_sprites(meta):
    out = {}
    t = time.time()
    for n, rows in LAYOUTS.items():
        V, F = pencil.cylinder(R_ROD, rows['end'], rows['top'] + 12)
        out[f'rod-{n}'] = anchored([dict(V=V, F=F, mat='pine', group='rod', crease=80)], 11, extra=rod_extra(rows))
    for cover in (True, False):
        codes = ['band-support', 'band-front'] + (['band-cover'] if cover else [])
        out['band' if cover else 'band-bare'] = anchored([dict(V=part(c)[0], F=part(c)[1], group=c) for c in codes], 12, codes=codes)
        for head in HEADS:
            codes = ['clamp-rear', 'clamp-front'] + (['cover'] if cover else []) + [head]
            name = f'hc-{head}' + ('' if cover else '-bare')
            out[name] = anchored([dict(V=part(c)[0], F=part(c)[1], group=c) for c in codes], 13 + len(out), codes=codes)
    out['cap'] = anchored([dict(V=part('band-cap')[0], F=part('band-cap')[1], group='band-cap')], 14, codes=['band-cap'])
    for name, (r, v, m) in out.items():
        text = pencil.svg(v.w, v.h, r['body'], f'Pencil drawing: {name.replace("-", " ")}.')
        (KIT / f'w-{name}.svg').write_text(text)
        meta[name] = dict(m, svg=hashlib.sha256(text.encode()).hexdigest())
    print(f'wall: {len(out)} drawings, {time.time() - t:.1f} s')


# -------------------------------------------------------------------------------------------------------- contents
CAM_C = pencil.camera(-32, 34)
S_C = 1.75
S_HW = 2 * S_C
CONTENTS = ['band-support', 'band-front', 'band-cover', 'band-cap', 'rail-piece', 'clamp-rear', 'clamp-front', 'cover',
            'hook-j', 'hook-horn', 'hook-soft', 'ring-holder', 'u-holder']


def hw_body(kind, rng):
    """Side views (a nut: along its axis), in mm, in the site's hand; returns (w, h, body). kind: 'screw-5x50',
    'plug-6x30', 'm4x<L>', 'm3x12', 'm4-nut', 'm3-nut'."""
    P = lambda pts: pencil.draw.pencil(np.asarray(pts, float) * S_HW, rng, 0.18)
    d = lambda ps, c='hwl': f'<path class="{c}" d="{pencil.draw.d_of(ps)}"/>'
    out, thin = [], []
    if kind == 'screw-5x50' or kind.startswith('m4x') or kind == 'm3x12':
        if kind == 'screw-5x50':
            L, r, hd, hh, pan = 50, 2.5, 10.0, 3.4, True
        elif kind == 'm3x12':
            L, r, hd, hh, pan = 12, 1.5, 5.5, 3.0, False
        else:
            L, r, hd, hh, pan = int(kind[3:]), 2.0, 7.0, 4.0, False
        y0, x0 = hd / 2 + 1, 1.0
        if pan:
            t = np.linspace(-math.pi / 2, math.pi / 2, 14)
            out.append(P([[x0 + hh * 0.35, y0 - hd / 2], [x0, y0 - hd / 2 + 0.6], [x0, y0 + hd / 2 - 0.6], [x0 + hh * 0.35, y0 + hd / 2]]))
            out.append(P([[x0 + hh * 0.35 + hh * 0.65 * np.cos(a), y0 + hd / 2 * np.sin(a)] for a in t][::-1]))
        else:
            out.append(P([[x0, y0 - hd / 2], [x0 + hh, y0 - hd / 2], [x0 + hh, y0 + hd / 2], [x0, y0 + hd / 2], [x0, y0 - hd / 2]]))
            thin.append(P([[x0 + 0.5, y0 - hd / 2 + 1.0], [x0 + hh - 0.5, y0 - hd / 2 + 1.0]]))
        hx = x0 + hh
        tip = 6.0 if pan else 0.4
        xe = hx + L
        out.append(P([[hx, y0 - r], [xe - tip, y0 - r], [xe, y0], [xe - tip, y0 + r], [hx, y0 + r]]))
        pitch = 2.4 if pan else (1.12 if r == 2.0 else 0.8)
        x = hx + (3.0 if pan else 1.2)
        while x < xe - tip - 0.3:
            thin.append(P([[x, y0 - r], [x + pitch * 0.5, y0 + r]]))
            x += pitch
        w, h = (xe + 1.5) * S_HW, (hd + 2) * S_HW
    elif kind == 'plug-6x30':
        L, r = 30, 4.6
        y0, x0 = r + 1.5, 1.0
        out.append(P([[x0, y0 - r], [x0 + L, y0 - r + 0.8], [x0 + L, y0 + r - 0.8], [x0, y0 + r], [x0, y0 - r]]))
        for x in np.arange(x0 + 3, x0 + L - 2, 3.2):
            thin.append(P([[x, y0 - r + 0.3], [x + 1.6, y0 - r + 1.6]]))
            thin.append(P([[x, y0 + r - 0.3], [x + 1.6, y0 + r - 1.6]]))
        thin.append(P([[x0 + 2, y0], [x0 + L - 1, y0]]))
        w, h = (L + 3) * S_HW, (2 * r + 3) * S_HW
    else:
        af = {'m4-nut': 7.0, 'm3-nut': 5.5}[kind]
        R = af / math.sqrt(3)
        c = np.array([R + 1.2, R + 1.2])
        out.append(P([c + R * np.array([math.cos(math.radians(30 + 60 * i)), math.sin(math.radians(30 + 60 * i))]) for i in range(7)]))
        t = np.linspace(0, 2 * math.pi, 28)
        out.append(P([c + af * 0.3 * np.array([math.cos(a), math.sin(a)]) for a in t]))
        thin.append(P([c + af * 0.45 * np.array([math.cos(a), math.sin(a)]) for a in t]))
        w = h = (2 * R + 2.4) * S_HW
    return math.ceil(w), math.ceil(h), d(out) + d(thin, 'hwt')


# every hardware item the kit can list (M4 at each length the families may pick: src/lib/rod.ts M4_LENGTHS)
HW = ['screw-5x50', 'plug-6x30', 'm4x12', 'm4x16', 'm4x20', 'm4x25', 'm4x30', 'm4x35', 'm4x40', 'm4-nut', 'm3x12', 'm3-nut']


def contents_sprites(meta):
    t = time.time()
    for i, code in enumerate(CONTENTS):
        V, F = part(code, 'print')
        r = pencil.render([dict(V=V, F=F, group=code)], CAM_C, S_C, pad=(6, 6, 6, 6), seed=31 + i, hatch_k=0.85)
        v = r['view']
        text = pencil.svg(v.w, v.h, r['body'], f'Pencil drawing: {code.replace("-", " ")}.')
        (KIT / f'c-{code}.svg').write_text(text)
        meta[code] = dict(w=v.w, h=v.h, sources=sources([code]), svg=hashlib.sha256(text.encode()).hexdigest())
    rng = np.random.default_rng(5)
    for kind in HW:
        w, h, body = hw_body(kind, rng)
        text = pencil.svg(w, h, body, f'Pencil drawing: {kind.replace("-", " ")}.')
        (KIT / f'c-hw-{kind}.svg').write_text(text)
        meta[f'hw-{kind}'] = dict(w=w, h=h, sources={}, svg=hashlib.sha256(text.encode()).hexdigest())
    print(f'contents: {len(CONTENTS)} parts and {len(HW)} hardware drawings, {time.time() - t:.1f} s')


def main():
    t = time.time()
    KIT.mkdir(parents=True, exist_ok=True)
    wall, contents = {}, {}
    wall_sprites(wall)
    contents_sprites(contents)
    out = dict(wall=dict(cam=[[round(float(x), 6) for x in row] for row in CAM_W], s=S_W, layouts=LAYOUTS, rod_r=R_ROD,
                         web=dict(y0=-21.0, y1=-15.0, z0=-7.0, z1=7.0), sprites=wall),
               contents=dict(s=S_C, s_hw=S_HW, sprites=contents))
    (KIT / 'sprites.ts').write_text('// Written by web/pipeline/kit_drawings.py: the kit picture\'s drawings (their sizes, and in the wall\'s\n'
                                    '// drawings where the world origin falls), the wall\'s camera and heights. Do not edit.\n'
                                    f'export const SPRITES = {json.dumps(out, indent=1)} as const;\n')
    size = sum(f.stat().st_size for f in KIT.glob('*.svg'))
    print(f'kit drawings: {len(list(KIT.glob("*.svg")))} files, {size / 1024:.0f} KB, {time.time() - t:.1f} s')


if __name__ == '__main__':
    main()

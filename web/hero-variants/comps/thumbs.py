"""Composition thumbnails, step 2: z-buffer v1b's tessellated wall (tessellate.py) through each candidate camera and
draw outlines (part changes, depth jumps, creases) over flat tones. Low resolution, "In use" only, for choosing a
composition; the chosen one is then drawn by the pencil pipeline and checked in full.

    python thumbs.py [A B ...]        -> comps/<name>-{desktop,phone}.png, comps/build/numbers.json, ../compositions.png

Numbers per thumbnail (what each is measured by):
  system box   the bounding box of the system's pixels (rods, clamps, accessories, held objects), % of the frame
  rods         the rows the rods cover, % of the frame height; 'out' if they run off the top or bottom
  door         door, casing, lining, handle and switch pixels, % of the frame
  nearest      the camera distance of the nearest visible system point and of the nearest door / switch point
"""
import json, math, os, pickle, sys, time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
HV = HERE.parent
sys.path.insert(0, str(HV.parent / 'pipeline'))
sys.path.insert(0, str(HV))
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import draw
import variants as V

F = V.V1B_F                                       # the floor (z; rod bottoms at 0)
h = lambda above_floor: above_floor + F            # height above the floor -> z
SIZES = {'desktop': (800, 1.15), 'phone': (400, 0.8)}
DOOR = {'doorleaf', 'casing-l', 'casing-r', 'casing-top', 'lining-l', 'lining-r', 'lining-top', 'rosette', 'neck', 'lever',
        'escutcheon', 'hinge0', 'hinge1', 'switch-plate', 'switch-rocker'}
HELD = {'board', 'books', 'plant', 'keys', 'cap', 'tote', 'pump', 'racket_t', 'racket_s'}

# eye / target in the wall frame (x along the wall, y into the room, z up; mm); f35: lens on the frame's long side;
# shift: the frame moved on the image plane, in frame widths / heights (a shift lens; level cameras keep verticals)
COMPS = {
    'A': dict(title='Three-quarter, close, along the wall', room='door_far_minus',
              desktop=dict(eye=(1000, 950, h(1250)), target=(150, 0, h(1550)), f35=37, shift=(-0.07, 0.0)),
              phone=dict(eye=(900, 1000, h(1250)), target=(220, 0, h(1500)), f35=31, shift=(-0.03, 0.0))),
    'B': dict(title='Low eye, close, looking up', room='none',
              desktop=dict(eye=(300, 800, h(950)), target=(200, 0, h(1650)), f35=28, shift=(0.0, 0.0)),
              phone=dict(eye=(250, 850, h(950)), target=(200, 0, h(1600)), f35=27, shift=(0.0, 0.0))),
    'C': dict(title='Frontal, tight, no door', room='none', tall=True,
              desktop=dict(eye=(200, 2600, h(1050)), target=(200, 0, h(1050)), f35=44, shift=(0.02, 0.0), size=(560, 0.55)),
              phone=dict(eye=(200, 2000, h(1250)), target=(200, 0, h(1250)), f35=46, shift=(0.0, -0.08))),
    'D': dict(title='Rods out of the top, the floor for scale', room='none',
              desktop=dict(eye=(380, 1050, h(800)), target=(190, 0, h(800)), f35=32, shift=(0.0, -0.22)),
              phone=dict(eye=(300, 1150, h(850)), target=(200, 0, h(850)), f35=31, shift=(0.0, -0.13))),
    'E': dict(title='Walking up to it: eye 1.7 m, close, looking down', room='door_far_plus',
              desktop=dict(eye=(620, 820, h(1700)), target=(150, 0, h(850)), f35=31, shift=(0.03, 0.0)),
              phone=dict(eye=(560, 850, h(1700)), target=(190, 0, h(900)), f35=27, shift=(0.0, 0.0))),
    'F': dict(title='Looking up, a sliver of the door far behind', room='door_mid_minus',
              desktop=dict(eye=(650, 900, h(950)), target=(60, 0, h(1600)), f35=31, shift=(0.0, 0.0)),
              phone=dict(eye=(560, 950, h(950)), target=(110, 0, h(1550)), f35=29, shift=(0.0, 0.0))),
}


def cls_of(p):
    """0 nothing, 1 wall, 2 floor, 3 ceiling, 4 skirting, 5 door/switch, 6 rod, 7 clamp/accessory, 8 held object"""
    if p['grp'] == 'room':
        k = p['id']
        return (1 if k in ('backwall', 'sidewall', 'farwall') else 2 if k == 'floor' else 3 if k == 'ceiling' else
                4 if k.startswith('skirt') else 5 if k in DOOR else 1)
    if p['grp'].startswith('rod'):
        return 6
    return 8 if p['grp'] in HELD else 7


def clip_near(v, tri, zlim):
    """cut triangles at the near plane (camera z = zlim; the eye looks toward -z): parts behind it go, a crossing
    triangle becomes the polygon in front of it, fanned into triangles"""
    ins = v[tri][:, :, 2] < zlim
    full, cross = ins.all(1), ins.any(1) & ~ins.all(1)
    newv, newf, base = [], [], len(v)
    for t in tri[cross]:
        P, I, poly = v[t], ins[0:0], []
        I = P[:, 2] < zlim
        for i in range(3):
            a, b = P[i], P[(i + 1) % 3]
            if I[i]:
                poly.append(a)
            if I[i] != I[(i + 1) % 3]:
                poly.append(a + (zlim - a[2]) / (b[2] - a[2]) * (b - a))
        k = base + len(newv)
        newv += poly
        newf += [(k, k + j, k + j + 1) for j in range(1, len(poly) - 1)]
    if not newv:
        return v, tri[full]
    return np.vstack([v, np.asarray(newv, np.float32)]), np.vstack([tri[full], np.asarray(newf, np.int32)])


def frame(cam, kind):
    if 'view' in cam:                                # a given crop (s, x0, y1, W, H), scaled to the thumbnail width
        s_, x0, y1, W0, H0 = cam['view']
        k = SIZES[kind][0] / W0
        return draw.View(s_ * k, x0, y1, int(W0 * k), int(H0 * k)), int(W0 * k), int(H0 * k)
    W, aspect = cam.get('size', SIZES[kind])
    if 'size' in cam:                                # thumbnails: tall desktop drawings at the same height as the others
        W = int(round(SIZES[kind][0] / SIZES[kind][1] * aspect))
    H = int(round(W / aspect))
    long = 36000.0 / cam['f35']
    Wp, Hp = (long, long / aspect) if aspect >= 1 else (long * aspect, long)
    sx, sy = cam.get('shift', (0, 0))
    return draw.View(W / Wp, -Wp / 2 + sx * Wp, Hp / 2 + sy * Hp, W, H), W, H


def render(job):
    name, kind = job
    comp = COMPS[name]
    cam = comp[kind]
    M = pickle.load(open(HERE / 'build' / 'mesh.pkl', 'rb'))
    parts_w = M['system'] + M['rooms'][comp['room']]
    E = np.array(cam['eye'], np.float32)
    r, u, e = V.basis(cam['eye'], cam['target'])
    R = np.array([r, u, e], np.float32)
    f = 1000.0
    view, W, H = frame(cam, kind)
    parts, cls, nearest = [], [], {'system': math.inf, 'door': math.inf}
    for p in parts_w:
        v = (p['v'] - E) @ R.T
        v[:, 2] += f
        v, tri = clip_near(v, p['f'], f - 60.0)              # a near plane 60 mm in front of the eye
        if not len(tri):
            continue
        c = cls_of(p)
        if c in (5, 6, 7, 8):                                # the nearest point of it that is inside the frame
            D = f - v[:, 2]
            ok = D > 60
            xy = view.px(v[ok, :2] * (f / D[ok])[:, None])
            inn = (xy[:, 0] >= 0) & (xy[:, 0] < W) & (xy[:, 1] >= 0) & (xy[:, 1] < H)
            if inn.any():
                key = 'door' if c == 5 else 'system'
                nearest[key] = min(nearest[key], float(D[ok][inn].min()))
        parts.append(dict(id=p['id'], grp=p['grp'], v=v.ravel(), f=tri.ravel()))
        cls.append(c)
    rr = draw.Raster(parts, view, 1, persp=f)
    C = np.array(cls + [0])[rr.part]                         # part -1 -> class 0
    n = C.size
    sysm = np.isin(C, (6, 7, 8))
    rows, cols = np.where(sysm.any(1))[0], np.where(sysm.any(0))[0]
    box = 100.0 * (rows.max() - rows.min() + 1) * (cols.max() - cols.min() + 1) / n if len(rows) else 0.0
    rodr = np.where((C == 6).any(1))[0]
    rods = 100.0 * (rodr.max() - rodr.min() + 1) / H if len(rodr) else 0.0
    out_top, out_bot = bool(len(rodr) and rodr.min() == 0), bool(len(rodr) and rodr.max() == H - 1)
    nums = dict(system_box=round(box, 1), rods_pct=round(rods, 1), rods_out=('top' if out_top else '') + ('+' if out_top and out_bot else '') + ('bottom' if out_bot else ''),
                door=round(100.0 * float((C == 5).sum()) / n, 1), system_pixels=round(100.0 * float(sysm.sum()) / n, 1),
                bare_wall=round(100.0 * float((C == 1).sum()) / n, 1), floor=round(100.0 * float((C == 2).sum()) / n, 1),
                empty=round(100.0 * float((C == 0).sum()) / n, 2),
                nearest_system_mm=round(nearest['system']), nearest_door_mm=None if math.isinf(nearest['door']) else round(nearest['door']),
                f35=cam['f35'], eye_height_m=round((cam['eye'][2] - F) / 1000, 2), size=[W, H])
    # --- the picture: flat tones, a little light, outlines
    tone = np.array([1.0, 0.90, 0.95, 0.93, 0.80, 0.86, 0.97, 0.96, 0.90])[C]
    L = np.array([-0.45, 0.55, 0.70]); L /= np.linalg.norm(L)
    lam = np.clip((rr.normal * L).sum(2), 0, 1)
    shade = np.where(np.isin(C, (5, 6, 7, 8)), 0.80 + 0.20 * lam, 0.94 + 0.06 * lam)
    img = tone * shade
    # floorboards: the world x of each floor pixel
    D = np.where(rr.depth > 0, 1.0 / np.maximum(rr.depth, 1e-9), 0)
    yy, xx = np.mgrid[0:H, 0:W]
    xi = (xx + 0.5) / view.s + view.x0
    yi = view.y1 - (yy + 0.5) / view.s
    Q = (xi * D / f)[..., None] * np.array(r) + (yi * D / f)[..., None] * np.array(u) - D[..., None] * np.array(e)
    wx = Q[..., 0] + cam['eye'][0]
    fl = (C == 2) & (np.abs(((wx + 71) % 142) - 71) < 0.6 * D / (f * view.s))      # about one pixel wide
    img[fl] *= 0.80
    # outlines
    P = rr.part
    edge = np.zeros((H, W), bool)
    for dy, dx in ((0, 1), (1, 0)):
        a, b = P[:H - dy, :W - dx], P[dy:, dx:]
        da, db = rr.depth[:H - dy, :W - dx], rr.depth[dy:, dx:]
        na, nb = rr.normal[:H - dy, :W - dx], rr.normal[dy:, dx:]
        jump = (a != b) | (np.abs(da - db) > 0.02 * np.maximum(np.abs(da), 1e-9)) | ((na * nb).sum(2) < math.cos(math.radians(55)))
        edge[:H - dy, :W - dx] |= jump
    sys_e = edge & np.isin(C, (5, 6, 7, 8))
    room_e = edge & ~sys_e
    img[room_e] = np.minimum(img[room_e], 0.62)
    img[sys_e] = 0.12
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), 'L')
    im.save(HERE / f'{name}-{kind}.png')
    return name, kind, nums


def font(size, serif=False):
    fonts = HERE.parents[1] / 'assets' / 'fonts'                # the site's own fonts
    try:
        return ImageFont.truetype(str(fonts / ('InstrumentSerif-Regular.woff2' if serif else 'GeistMono.woff2')), size)
    except OSError:
        return ImageFont.load_default()


def verdict(nm):
    ok_box = nm['system_box'] >= 50
    ok_rods = nm['rods_pct'] >= 85 or bool(nm['rods_out'])
    ok_door = nm['door'] <= 10 and (nm['nearest_door_mm'] is None or nm['nearest_door_mm'] > nm['nearest_system_mm'])
    return ok_box, ok_rods, ok_door


def sheet(nums, names):
    """the current live hero, then each composition: desktop above, phone below, its numbers under each"""
    site = HV.parent
    cols = [('live', 'The live hero (window)', site / 'screenshots' / 'desktop-1-first.png', site / 'screenshots' / 'mobile-1-first.png')]
    cols += [(n, f'{n}. {COMPS[n]["title"]}', HERE / f'{n}-desktop.png', HERE / f'{n}-phone.png') for n in names]
    CW, DH, PH, PAD, HEAD, FOOT = 560, 487, 600, 28, 70, 92
    W = PAD + len(cols) * (CW + PAD)
    Hs = PAD + HEAD + DH + FOOT + PH + FOOT + PAD
    sh = Image.new('RGB', (W, Hs), (246, 246, 246))
    d = ImageDraw.Draw(sh)
    for i, (n, title, dsk, ph) in enumerate(cols):
        x = PAD + i * (CW + PAD)
        d.text((x, PAD), title, font=font(26, serif=True), fill=(20, 20, 20))
        if n != 'live' and COMPS[n].get('tall'):
            d.text((x, PAD + 36), 'desktop needs a tall hero drawing (0.55 : 1)', font=font(14), fill=(150, 0, 0))
        y = PAD + HEAD
        for kind, path, boxh in (('desktop', dsk, DH), ('phone', ph, PH)):
            im = Image.open(path).convert('RGB')
            if n == 'live' and kind == 'desktop':
                im = im.crop((560, 90, 1440, 850))
            if n == 'live' and kind == 'phone':
                im = im.crop((0, 560, im.width, 1545))      # the hero drawing in the 2x phone shot
            sc = min(CW / im.width, boxh / im.height)
            im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
            px = x + (CW - im.width) // 2
            sh.paste(im, (px, y))
            d.rectangle([px, y, px + im.width - 1, y + im.height - 1], outline=(200, 200, 200))
            nm = nums.get(f'{n}/{kind}')
            if nm:
                ok_box, ok_rods, ok_door = verdict(nm)
                mark = lambda ok: '' if ok else '  (rule fails)'
                lines = [f"system box {nm['system_box']}%{mark(ok_box)}",
                         f"rods {nm['rods_pct']}% of height" + (f", out at the {nm['rods_out']}" if nm['rods_out'] else '') + mark(ok_rods),
                         (f"window {nm['window']}% (no door)" if 'window' in nm else
                          f"door + switch {nm['door']}%" + (f", {nm['nearest_door_mm']} mm away vs system {nm['nearest_system_mm']} mm"
                                                             if nm['nearest_door_mm'] else ', no door') + mark(ok_door))]
                for j, t in enumerate(lines):
                    d.text((x, y + boxh + 6 + 20 * j), t, font=font(14), fill=(150, 0, 0) if 'fails' in t else (60, 60, 60))
            y += boxh + FOOT
    sh.save(HV / 'compositions.png', optimize=True)
    print(f'compositions: {sh.size[0]} x {sh.size[1]} -> {HV / "compositions.png"}')


def subdivide(v, f, limit=200.0):
    """split triangles (midpoints) until no edge is longer than `limit` mm: the room's walls and floor are a few huge
    triangles, and a near plane would otherwise drop them whole"""
    v = [tuple(x) for x in v]
    index = {p: i for i, p in enumerate(v)}

    def mid(a, b):
        m = tuple((np.asarray(v[a]) + np.asarray(v[b])) / 2)
        if m not in index:
            index[m] = len(v)
            v.append(m)
        return index[m]
    todo, out = [tuple(t) for t in f], []
    while todo:
        a, b, c = todo.pop()
        pa, pb, pc = (np.asarray(v[i]) for i in (a, b, c))
        L = [np.linalg.norm(pb - pc), np.linalg.norm(pc - pa), np.linalg.norm(pa - pb)]
        if max(L) <= limit:
            out.append((a, b, c))
            continue
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        todo += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    return np.asarray(v, np.float32), np.asarray(out, np.int32)


def live_numbers(raw_path):
    """the page's own hero, measured the same way from its extraction (its crop: variants.current_frame)"""
    raw = json.loads(Path(raw_path).read_text())
    out = {}
    for sc, kind in (('room', 'desktop'), ('room_m', 'phone')):
        cam, (s_, x0, y1, W, H) = V.current_frame(kind)
        L = raw[sc]['layers']['use']
        rr = draw.Raster(L['parts'], draw.View(s_, x0, y1, W, H), 1, persp=L.get('persp'))
        win = {'winframe', 'mullion', 'transom', 'sill'}
        cl = np.array([(9 if p.get('id') in win else 1) if p.get('grp') == 'room' else 6 if p.get('grp', '').startswith('rod')
                       else 7 for p in L['parts']] + [0])
        C = cl[rr.part]
        sysm = np.isin(C, (6, 7))
        rows, cols = np.where(sysm.any(1))[0], np.where(sysm.any(0))[0]
        rodr = np.where((C == 6).any(1))[0]
        out[f'live/{kind}'] = dict(system_box=round(100.0 * (np.ptp(rows) + 1) * (np.ptp(cols) + 1) / C.size, 1),
                                   rods_pct=round(100.0 * (np.ptp(rodr) + 1) / H, 1), rods_out='', door=0.0,
                                   window=round(100.0 * float((C == 9).sum()) / C.size, 1), nearest_system_mm=0,
                                   nearest_door_mm=None)
    return out


def pack():
    """mesh.json (from tessellate.py) -> mesh.pkl of numpy arrays, when the json is newer"""
    js, pk = HERE / 'build' / 'mesh.json', HERE / 'build' / 'mesh.pkl'
    if pk.exists() and pk.stat().st_mtime > js.stat().st_mtime:
        return
    M = json.loads(js.read_text())
    arr = lambda parts: [dict(id=p['id'], grp=p['grp'], mat=p['mat'], v=np.asarray(p['v'], np.float32).reshape(-1, 3),
                              f=np.asarray(p['f'], np.int32).reshape(-1, 3)) for p in parts]
    rooms = {}
    for k, parts in M['rooms'].items():
        rooms[k] = arr(parts)
        for p in rooms[k]:
            p['v'], p['f'] = subdivide(p['v'], p['f'])
    pickle.dump({'system': arr(M['system']), 'rooms': rooms}, open(pk, 'wb'))


if __name__ == '__main__':
    t0 = time.time()
    pack()
    names = sys.argv[1:] or list(COMPS)
    with Pool(int(os.environ.get('THUMB_PROCS', '4'))) as pool:
        res = pool.map(render, [(n, k) for n in names for k in ('desktop', 'phone')])
    nf = HERE / 'build' / 'numbers.json'
    nums = json.loads(nf.read_text()) if nf.exists() else {}
    for name, kind, nm in res:
        nums[f'{name}/{kind}'] = nm
        print(f'  {name}/{kind}: {json.dumps(nm)}  rules (box, rods, door): {verdict(nm)}', flush=True)
    if os.environ.get('LIVE_RAW'):
        nums.update(live_numbers(os.environ['LIVE_RAW']))
        print('  live:', {k: v for k, v in nums.items() if k.startswith('live')}, flush=True)
    nf.write_text(json.dumps(nums, indent=1))
    sheet(nums, sorted({k.split('/')[0] for k in nums} - {'live'}))
    print(f'thumbs: {len(res)} in {time.time() - t0:.1f} s')

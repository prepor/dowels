"""Hero variant h2: the page's own hero, with an interior door where the window was and the system 2 m tall.

    python h2.py spec                         build/spec_h2.json (scenes h2, h2_m; all three states)
    python h2.py frame                        the crop numbers (pure geometry)
    DOWELS_RAW=raw.json python h2.py render h2:use h2_m:use ...     the pencil drawings (the hero's own code) -> svg/
    python h2.py check                        the live hero is h2; near plane, closure (room only), pump gap; with their
                                              negatives
    DOWELS_RAW=live.json:h2.json python h2.py shares    the system's share of the frame, live hero vs h2
    python h2.py compare                      h2-compare.png (live hero vs h2, desktop and phone, "In use")
    python h2.py live                         h2 live on the page: its drawings against h2's, its hero figure (#hero-stack,
                                              all three states, desktop and phone) against h2's (../screenshots/h2-live/)

h2 is the page's hero since 8 Nov 2026 (scenes.HERO = 'h2', scenes.HEROES['h2']). "The live hero" in `shares` and
`compare` is the hero before it (live-before-h2/; `compare` uses its screenshots in ../screenshots, `shares` its
camera only with scenes.HERO = 'window').

What changes against the live hero (scenes.spec(): rooms 'room' / 'room_m'), and nothing else:
  - the window -> an ordinary interior door in the same wall, about the same place (opening x 1000-1900, 900 x 2040,
    60 mm casing, lever handle toward the system, a light switch between door and system at 1.05 m). No window, so
    no sun patches and no glass glints; the room keeps a soft light from off-frame, lightest round the system.
  - the system: 2000 mm rods, bottoms 93 mm above the floor, four band clamps a rod, accessories as v1b (shelf z 1225,
    the pump hanging from its holder at z 805); the room keeps its size (ceiling 2.60 m, the same walls and floor).
  - the camera: the live hero's eye and target, at the same height above the floor (1.40 m desktop, 1.35 m phone);
    the crop is the hero's own (hero_view), with the rods taking ROD_SHARE of the height (live: 0.67).
"""
import json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent / 'pipeline'
sys.path.insert(0, str(PIPE))
sys.path.insert(0, str(HERE))
import scenes
import variants as V

F = V.V1B_F                                          # -93: the floor, rod bottoms at 0
LIVE_F = -350.0
ROD_SHARE = 0.85                                     # the rods' share of the drawing height (live: 0.67)
MARGIN = 0.28                                        # empty wall right of the system, share of the width (live: 0.10)
LAYOUT = dict(V.V1B_LAYOUT, CEIL=F + 2600.0, OPENING='door', LIGHT=(200.0, F + 1300.0), ROD_SHARE=ROD_SHARE,
              HERO_FRAME=dict(scenes.HERO_FRAME, h2=dict(scenes.HERO_FRAME['room'], right=MARGIN),
                              h2_m=dict(scenes.HERO_FRAME['room_m'], right=MARGIN)))
# the live hero's cameras, at the same height above the floor (its eyes stand 1400 / 1350 mm above it)
LIVE_CAMS = {'room': ((-300, 2600, 1050), (800, 0, 1050)), 'room_m': ((250, 2600, 1000), (520, 0, 1000))}
CAMS = {'h2': ((-300, 2600, 1050 - LIVE_F + F), (800, 0, 1050 - LIVE_F + F)),
        'h2_m': ((250, 2600, 1000 - LIVE_F + F), (520, 0, 1000 - LIVE_F + F))}
SIZES = {'h2': (1100, 1.15), 'h2_m': (780, 0.8)}
SEEDS = {'use': 11, 'system': 12, 'frame': 13}
BUILD = HERE / 'build'
FC = '/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd'


def step(msg, t):
    print(f'  [{time.time() - t:5.1f} s] {msg}', flush=True)


def h2_spec():
    with scenes.variant(**LAYOUT):
        layers = {st: {'own': scenes.wall_parts(st) + scenes.room_parts(scenes.ROOM_DEPTH)} for st in ('use', 'system', 'frame')}
    out = {'project': str(scenes.PROJECT), 'scenes': {}}
    for sc, (E, T) in CAMS.items():
        out['scenes'][sc] = dict(persp=dict(eye=list(E), target=list(T), f=1000.0), deflection=0.3, tess=0.4, layers=layers)
    return out


def spec():
    out = h2_spec()
    BUILD.mkdir(exist_ok=True)
    (BUILD / 'spec_h2.json').write_text(json.dumps(out))
    (BUILD / 'collide_list_h2.json').write_text(json.dumps({'h2': dict(scenes=['h2', 'h2_m'], layout=LAYOUT_JSON(), negatives=True)}))
    print(f'spec: h2, h2_m -> {BUILD / "spec_h2.json"}')


def LAYOUT_JSON():
    """the layout for collide.py (JSON: no tuples-as-keys trouble; HERO_FRAME and LIGHT are not needed there)"""
    return {k: v for k, v in LAYOUT.items() if k not in ('HERO_FRAME',)}


def view(sc, E=None, T=None, share=None, rod_top=2015.0, margin=None):
    """build.hero_view's crop, in pure geometry: the rods take `share` of the height, the top margin and the right
    margin (10 % past the system) as the live hero's"""
    E, T = (E, T) if E else CAMS[sc]
    share = share or ROD_SHARE
    W, aspect = SIZES[sc]
    fr = scenes.HERO_FRAME['room' if sc == 'h2' else 'room_m']
    cam = dict(eye=E, target=T)
    rods = [V.proj(cam, (x, scenes.AXIS_Y, z)) for x in scenes.DOWEL_X for z in (0, rod_top)]
    top_y, bot_y = max(p[1] for p in rods), min(p[1] for p in rods)
    Hp = (top_y - bot_y) / share
    Wp = Hp * aspect
    sysx = [V.proj(cam, (-140, 260, z))[0] for z in (F, 700, 1100, 1450)] + [V.proj(cam, (600, 160, z))[0] for z in (700, 1300)]
    right = max(sysx) + (MARGIN if margin is None else margin) * Wp
    return W / Wp, right - Wp, top_y + fr['top'] * Hp, W, int(W / aspect)


def render(jobs):
    os.environ.setdefault('DOWELS_SVG_OUT', str(HERE / 'svg'))
    sys.argv = [sys.argv[0]]
    import build
    for job in jobs:
        sc, st = job.split(':')
        W, aspect = SIZES[sc]
        with scenes.variant(**LAYOUT):
            build.hero(sc, st, W, aspect, SEEDS[st])
        src = Path(os.environ['DOWELS_SVG_OUT']) / f'hero-{sc}-{st}.svg'
        src.rename(src.with_name(f'{sc}-{st}.svg'))           # svg/h2-use.svg, svg/h2_m-use.svg, as the page copies expect


def check():
    """the door checks for h2: near plane, closure (room only, rasterised as the drawings are), pump gap; negatives:
    the live hero's camera pulled to 1.0 m from the wall (the floor and side walls behind the eye) for the near plane
    and closure, the Ring holder at the rule's minimum for the pump gap"""
    import door_check as DC
    t0 = time.time()
    ok = True
    # the live hero is h2 (live since 8 Nov 2026): the page's own spec (scenes.spec(), rooms 'room' / 'room_m') holds
    # h2's parts and cameras, and the page's hero layout (scenes.hero()) h2's room, light, rods and crop; so every check
    # below, on h2's cameras, is a check of the page. Negative: the hero before it (scenes.HERO = 'window') must differ
    t = time.time()
    mine = h2_spec()['scenes']
    keys = sorted((set(LAYOUT) | set(scenes.HEROES['h2'])) - {'HERO_FRAME', 'HERO_CAMS'}) + ['HOOK_WINDOWS']

    def live_is_h2():
        live = scenes.spec()['scenes']
        with scenes.hero():
            have = json.dumps([{k: getattr(scenes, k) for k in keys}, scenes.HERO_FRAME['room'], scenes.HERO_FRAME['room_m'],
                               scenes.HERO_CAMS['room'], scenes.HERO_CAMS['room_m']])
        with scenes.variant(**LAYOUT):
            want = json.dumps([{k: getattr(scenes, k) for k in keys}, scenes.HERO_FRAME['h2'], scenes.HERO_FRAME['h2_m'],
                               CAMS['h2'], CAMS['h2_m']])
        return [n for n, same in (('room / h2 parts and camera', json.dumps(live['room']) == json.dumps(mine['h2'])),
                                  ('room_m / h2_m parts and camera', json.dumps(live['room_m']) == json.dumps(mine['h2_m'])),
                                  ('room, light, rods, crop', have == want)) if not same]
    diff = live_is_h2()
    print(f'    the live hero is h2 (scenes.HERO = {scenes.HERO!r}): {"yes" if not diff else "NO, differs in " + ", ".join(diff)}', flush=True)
    ok &= not diff
    was, scenes.HERO = scenes.HERO, 'window'
    diff = live_is_h2()
    scenes.HERO = was
    print(f'    the live hero is h2, the window hero instead (negative): differs in {", ".join(diff) or "nothing"} -> '
          f'{"caught" if len(diff) == 3 else "MISSED"}', flush=True)
    ok &= len(diff) == 3
    step('live-hero check', t)
    with scenes.variant(**LAYOUT):
        room = scenes.room_parts(scenes.ROOM_DEPTH)
    t = time.time()

    def behind(E, T):
        cam = dict(eye=E, target=T)
        bad = []
        for p in room:
            ds = [V.proj(cam, c)[2] for c in DC.corners(p)]
            if ds and min(ds) < DC.NEAR:
                bad.append(f"{p['id']} ({min(ds):.0f} mm)")
        return bad
    for sc, (E, T) in CAMS.items():
        bad = behind(E, T)
        print(f'    near plane, {sc}: room parts closer than {DC.NEAR:g} mm to the eye: {bad or "none"}', flush=True)
        ok &= not bad
    NEG = ((-300, 1000, CAMS['h2'][0][2]), (800, 0, CAMS['h2'][1][2]))
    bad = behind(*NEG)
    print(f'    near plane, the camera 1.0 m from the wall (negative): {len(bad)} parts behind the eye -> {"caught" if bad else "MISSED"}', flush=True)
    ok &= bool(bad)
    step('near-plane check', t)
    # pump gap: wall px between the skirting top and the hanging foot's front edge, in each drawing
    t = time.time()
    k = [w for w in LAYOUT['WALL_SET'] if w[2] == 'ring-holder'][0]
    for sc in CAMS:
        for zc, label in ((k[1], f'holder z {k[1]}'), (round(F + 30 + scenes.PUMP_HEAD_UNDERSIDE - 23.1), 'holder at the rule\'s minimum (negative)')):
            g = gap_px(sc, zc)
            neg = 'negative' in label
            print(f'    pump gap, {sc}, {label}: {g:.1f} px (needs {V.GAP_PX:g})' + (f' -> {"caught" if g < V.GAP_PX else "MISSED"}' if neg else ''), flush=True)
            ok &= (g < V.GAP_PX) if neg else (g >= V.GAP_PX)
    step('pump-gap check', t)
    # closure: the room alone, extracted and rasterised through each crop: no empty pixel
    t = time.time()
    import numpy as np
    spec_ = {'project': str(scenes.PROJECT), 'scenes': {}}
    for sc, (E, T) in list(CAMS.items()) + [('neg', NEG)]:
        spec_['scenes'][sc] = dict(persp=dict(eye=list(E), target=list(T), f=1000.0), deflection=0.3, tess=0.4,
                                   layers={'room': {'own': room}})
    tmp = Path(os.environ.get('DOWELS_CHECK_TMP', BUILD))           # its spec and extract (check.sh: the cache)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / 'h2_check_spec.json').write_text(json.dumps(spec_))
    raw = tmp / 'h2_check_raw.json'
    subprocess.run([FC, str(PIPE / 'fc_extract.py')], env=dict(os.environ, DOWELS_SPEC=str(tmp / 'h2_check_spec.json'),
                                                                DOWELS_OUT=str(raw)), capture_output=True, check=True)
    step('closure: the room-only scenes extracted', t)
    t = time.time()
    import draw
    R = json.loads(raw.read_text())
    for sc in list(CAMS) + ['neg']:
        s, x0, y1, W, H = view('h2' if sc == 'neg' else sc, *(NEG if sc == 'neg' else CAMS[sc]))
        L = R[sc]['layers']['room']
        f = L.get('persp')
        parts = []
        for p in L['parts']:
            v = draw.flat(p['v'], 3)
            tri = np.asarray(p['f'], int).reshape(-1, 3)
            keep = (v[tri][:, :, 2] < f - 1.0).all(1)
            parts.append(dict(p, f=tri[keep].ravel().tolist()))
        r = draw.Raster(parts, draw.View(s * 0.5, x0, y1, int(W * 0.5), int(H * 0.5)), 1, persp=f)
        empty = int((r.part < 0).sum())
        neg = sc == 'neg'
        print(f'    closure, {sc}: empty pixels {empty}' + (f' (negative: the camera 1.0 m from the wall) -> {"caught" if empty else "MISSED"}' if neg else ''), flush=True)
        ok &= bool(empty) if neg else empty == 0
    raw.unlink()
    step('closure: rasterised', t)
    print(f'h2 check: {"OK" if ok else "FAIL"} ({time.time() - t0:.1f} s)')
    return ok


def gap_px(sc, zc):
    """drawing px of wall between the skirting top (70 mm) and the hanging foot's front edge, the least along the foot"""
    E, T = CAMS[sc]
    cam = dict(eye=E, target=T)
    s = view(sc)[0]
    ax, ay = scenes.DOWEL_X[0], scenes.AXIS_Y + scenes.RING_HOLDER['layout']['OY']
    foot = zc + 23 + 0.1 - scenes.PUMP_HEAD_UNDERSIDE
    gaps = []
    for x in range(int(ax - 115), int(ax + 116), 23):
        yf = V.proj(cam, (x, ay + 35, foot))[1]
        t = E[1] / (E[1] - (ay + 35))
        xw = E[0] + (x - E[0]) * t
        ys = V.proj(cam, (xw, 14, F + 70))[1]
        gaps.append((yf - ys) * s)
    return min(gaps)


def shares():
    """the system's share of the frame (bounding box and its own pixels), the rods' share of the height, door / window,
    bare wall and floor: the live hero (its own crop) against h2"""
    import numpy as np
    import draw
    draw.SPLIT_PX = 400.0
    raw = {}
    for p in os.environ['DOWELS_RAW'].split(':'):
        raw.update(json.loads(Path(p).read_text()))
    out = {}
    win = {'winframe', 'mullion', 'transom', 'sill'}
    door = {'doorleaf', 'casing-l', 'casing-r', 'casing-top', 'lining-l', 'lining-r', 'lining-top', 'rosette', 'neck',
            'lever', 'escutcheon', 'hinge0', 'hinge1', 'switch-plate', 'switch-rocker'}
    for sc, kind in (('room', 'desktop'), ('room_m', 'phone'), ('h2', 'desktop'), ('h2_m', 'phone')):
        t = time.time()
        if sc.startswith('room'):
            cam, (s, x0, y1, W, H) = V.current_frame(kind)
        else:
            s, x0, y1, W, H = view(sc)
        L = raw[sc]['layers']['use']
        r = draw.Raster(L['parts'], draw.View(s, x0, y1, W, H), 1, persp=L.get('persp'))
        cls = np.array([(3 if p.get('id') in win | door else 4 if p.get('id') == 'floor' else
                         1 if p.get('id') in ('backwall', 'leftwall', 'rightwall') else 5) if p.get('grp') == 'room'
                        else 6 if p.get('grp', '').startswith('rod') else 7 for p in L['parts']] + [0])
        C = cls[r.part]
        n = C.size
        sysm = np.isin(C, (6, 7))
        rows, cols = np.where(sysm.any(1))[0], np.where(sysm.any(0))[0]
        rodr = np.where((C == 6).any(1))[0]
        pct = lambda m: round(100.0 * float(m.sum()) / n, 1)
        out[f'{"live" if sc.startswith("room") else "h2"}/{kind}'] = dict(
            system_box=round(100.0 * (np.ptp(rows) + 1) * (np.ptp(cols) + 1) / n, 1), system_pixels=pct(sysm),
            rods_pct_of_height=round(100.0 * (np.ptp(rodr) + 1) / H, 1), opening=pct(C == 3), bare_wall=pct(C == 1),
            floor=pct(C == 4), empty=pct(C == 0), size=[W, H])
        step(f'{sc}: {json.dumps(out[list(out)[-1]])}', t)
    (BUILD / 'h2_shares.json').write_text(json.dumps(out, indent=1))
    return out


def compare():
    """live hero vs h2, desktop above, phone below, "In use", with the shares under each"""
    from PIL import Image, ImageDraw
    from capture_variants import font
    sh = json.loads((BUILD / 'h2_shares.json').read_text()) if (BUILD / 'h2_shares.json').exists() else {}
    site = HERE.parent
    cols = [('live', 'The live hero', site / 'screenshots' / 'desktop-1-first.png', site / 'screenshots' / 'mobile-1-first.png'),
            ('h2', 'h2: a door, the system 2 m tall', HERE / 'shots' / 'h2-desktop-use.png', HERE / 'shots' / 'h2-phone-use.png')]
    CW, DH, PH, PAD, HEAD = 900, 563, 760, 30, 120
    W = PAD + 2 * (CW + PAD)
    H = PAD + HEAD + DH + PAD + PH + PAD
    img = Image.new('RGB', (W, H), (246, 246, 246))
    d = ImageDraw.Draw(img)
    for i, (n, title, dsk, ph) in enumerate(cols):
        x = PAD + i * (CW + PAD)
        d.text((x, PAD), title, font=font(32, serif=True), fill=(20, 20, 20))
        for j, kind in enumerate(('desktop', 'phone')):
            r = sh.get(f'{n}/{kind}')
            if r:
                d.text((x, PAD + 48 + 24 * j), f"{kind}: system box {r['system_box']}%, its lines {r['system_pixels']}%, "
                       f"rods {r['rods_pct_of_height']}% of height, {'window' if n == 'live' else 'door'} {r['opening']}%",
                       font=font(15), fill=(60, 60, 60))
        im = Image.open(dsk).convert('RGB').resize((CW, DH), Image.LANCZOS)
        img.paste(im, (x, PAD + HEAD))
        d.rectangle([x, PAD + HEAD, x + CW - 1, PAD + HEAD + DH - 1], outline=(200, 200, 200))
        p = Image.open(ph).convert('RGB')
        p = p.resize((int(p.width * PH / p.height), PH), Image.LANCZOS)
        px = x + (CW - p.width) // 2
        img.paste(p, (px, PAD + HEAD + DH + PAD))
        d.rectangle([px, PAD + HEAD + DH + PAD, px + p.width - 1, PAD + HEAD + DH + PAD + PH - 1], outline=(200, 200, 200))
    img.save(HERE / 'h2-compare.png', optimize=True)
    print(f'h2 compare: {W} x {H} -> {HERE / "h2-compare.png"}')


def live():
    """h2 live on the page: the live drawings (../assets/svg/hero-room*.svg) against h2's (svg/h2*.svg), byte for byte;
    then the hero figure itself (#hero-stack, the drawing as the page shows it: its size, crop and dissolving edges) on
    the live main page (../index.html) against the same figure on pages/h2.html (h2 as Andrey saw it, with h2's own
    drawings), both shot now in one browser (desktop 1440 x 900, phone 390 x 844 at 2x, reduced motion), the page around
    the figure kept from moving it: the header out of the flow (a taller one would move the figure, and Chrome
    rasterises a moved drawing slightly differently: 7,006 px for 64 px) and the paper grain off (a layer fixed to the
    window, not the figure); every state through its own switch and back to "In use",
    each checked (the one drawing shown, its file, the checked radio, the status line; broken images, overflow, external
    requests) -> ../screenshots/h2-live/<kind>-<state>.png (the live figure; h2's beside it as h2-<kind>-<state>.png),
    each pixel for pixel against h2's (one that differs is taken again on new page loads, up to three); the page around
    the figure (the header, the title) is not compared, so a header change can't fail it and a changed hero still
    does: negatives on the desktop, the header and the title changed (must still match), the drawing moved 1 px and the
    "In use" drawing swapped for "The frame" (each must differ); then ../screenshots/h2-live/compare.png, live beside
    h2.
    The reference depends on no file of the live site (else a hero change in the shared site.css would move both
    figures and pass): pages/h2.html takes its styling, script and fonts from pages/h2-frozen/ (site.css, site.js and
    the fonts as approved with h2, frozen 8 Nov 2026) and its drawings from svg/; every other request it makes to the
    site is refused and listed (only the drawings below the hero may be). Its negative: the shared
    site.css changed under both pages (the "In use" drawing 1 px to the left) must leave the reference as it was and
    fail the live figure. The header and the paper grain, hidden in both figures, are covered on the live page as it
    is: the header in the flow and clear of the figure, the grain's computed style the frozen one; negatives: the header
    fixed over the hero, the grain made heavy (each must fail)"""
    import hashlib, io, re
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    from playwright.sync_api import sync_playwright
    import capture
    t0 = time.time()
    ok = True
    site = HERE.parent
    out = site / 'screenshots' / 'h2-live'
    out.mkdir(parents=True, exist_ok=True)
    t = time.time()
    for sc, v in (('room', 'h2'), ('room_m', 'h2_m')):
        for st in SEEDS:
            a, b = site / 'assets' / 'svg' / f'hero-{sc}-{st}.svg', HERE / 'svg' / f'{v}-{st}.svg'
            ha, hb = (hashlib.sha256(p.read_bytes()).hexdigest() for p in (a, b))
            print(f'    drawing {a.name} vs svg/{b.name}: {"byte-identical" if ha == hb else "DIFFERENT"} (sha256 {ha[:12]})', flush=True)
            ok &= ha == hb
    step('the live drawings against h2\'s', t)
    names = {'use': 'In use', 'system': 'The system', 'frame': 'The frame'}
    FIGURE_ONLY = 'body::after{display:none!important} header.top{display:none!important}'
    arr = lambda png: np.asarray(Image.open(io.BytesIO(png)).convert('RGB'))

    def settled(page):
        # Reduced motion removes the transition. Wait for decoded hero images and two rendered frames,
        # rather than sleeping after every load / switch / negative; screenshots still wait for a stable box.
        page.evaluate("async () => { await Promise.all([...document.querySelectorAll('.hero img')]"
                      ".map(i => i.decode())); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }")

    def differ(A, B):
        """pixels that differ (-1: the figures' sizes differ)"""
        return -1 if A.shape != B.shape else int((A != B).any(2).sum())

    # what the figures hide, as the page shows it: the header's box and position, the hero figure's box, the grain
    GRAIN = ['content', 'display', 'visibility', 'position', 'top', 'right', 'bottom', 'left', 'z-index', 'opacity',
             'mix-blend-mode', 'background-image', 'background-size', 'background-repeat', 'background-position',
             'background-color', 'filter', 'transform']
    COVER = ("(() => { const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };"
             " const h = document.querySelector('header.top'), g = getComputedStyle(document.body, '::after');"
             " return { header: h && box(h), position: h && getComputedStyle(h).position,"
             " figure: box(document.getElementById('hero-stack')),"
             f" grain: Object.fromEntries({json.dumps(GRAIN)}.map((k) => [k, g.getPropertyValue(k)])) }}; }})()")

    COVER_NEG = (('the header fixed over the hero',
                  'header.top{position:fixed;top:0;left:0;right:0;height:60vh;z-index:5;background:var(--paper)}'),
                 ('the paper grain made heavy', 'body::after{opacity:.5}'))

    def cover_problems(c, ref):
        """the header and the grain, hidden in the figures, can't change the hero: the header in the flow and clear of
        the figure, the grain's computed style h2's (the frozen one)"""
        out = []
        if c['position'] not in ('static', 'relative'):
            out.append(f'the header is out of the flow (position: {c["position"]}): it can cover the hero')
        hb, fb = c['header'], c['figure']
        if hb and min(hb[2], fb[2]) > max(hb[0], fb[0]) and min(hb[3], fb[3]) > max(hb[1], fb[1]):
            out.append(f'the header {[round(v) for v in hb]} overlaps the hero figure {[round(v) for v in fb]}')
        diff = {k: (v, ref['grain'][k]) for k, v in c['grain'].items() if v != ref['grain'][k]}
        if diff:
            out.append('the paper grain differs from h2\'s: ' + ', '.join(f'{k} {a[:40]!r} (h2: {r[:40]!r})' for k, (a, r) in diff.items()))
        return out

    def open_page(b, page_url, vp, dpr, url, ref=False, css=None, js=None, shared_css=None, probes=()):
        """the page as the figures see it, after taking what they hide (COVER) as it is; ref: the reference, every
        request it makes to the live site refused and listed; css / js: a negative's change to the page; shared_css:
        a change to the shared assets/site.css, served to whichever page asks for it; probes: (label, css), COVER
        again with each css added, then taken away (the cover negatives, no load of their own)"""
        ctx = b.new_context(viewport=vp, device_scale_factor=dpr, reduced_motion='reduce')
        page = ctx.new_page()
        P = dict(external=capture.guard(page, url), refused=[], frozen=[])
        if ref:
            def only_frozen(route):
                u = route.request.url
                if u.startswith(origin + '/'):
                    if not u.startswith(origin + '/hero-variants/'):
                        P['refused'].append(u[len(origin):])
                        return route.abort()
                    P['frozen'].append(u[len(origin):])
                return route.fallback()
            page.route('**/*', only_frozen)
        if shared_css:
            body = (site / 'assets' / 'site.css').read_text() + '\n' + shared_css + '\n'
            page.route('**/assets/site.css', lambda route: route.fulfill(status=200, content_type='text/css; charset=utf-8', body=body))
        page.goto(page_url, wait_until='load')
        page.evaluate('document.fonts.ready')
        # the hero settled, as a quiet network left it: the page's own idle step has put in the two other states, and
        # every hero drawing is decoded (the drawings below the hero don't matter here)
        page.wait_for_function("!document.querySelector('noscript.alt-states') && "
                               "[...document.querySelectorAll('.hero img')].every((i) => i.complete)")
        if css:
            page.add_style_tag(content=css)
        if js:
            page.evaluate(js)
        if css or js:
            settled(page)
        P['cover'] = page.evaluate(COVER)
        P['probes'] = {}
        for label, pcss in probes:
            page.evaluate("css => { const s = document.createElement('style'); s.id = 'probe'; s.textContent = css; "
                          "document.head.append(s); }", pcss)
            P['probes'][label] = page.evaluate(COVER)
            page.evaluate("document.getElementById('probe').remove()")
        page.add_style_tag(content=FIGURE_ONLY)
        settled(page)
        return ctx, page, P

    def frozen_only(P):
        """the reference used no file of the live site: every refused request was a drawing below the hero"""
        below = [u for u in P['refused'] if not re.fullmatch(r'/assets/svg/(?!hero-)[\w-]+\.svg', u)]
        styled = any(u.endswith('/h2-frozen/site.css') for u in P['frozen'])
        return not below and styled, below

    def show(page, st):
        page.click(f'label[for=st-{st}]')
        page.wait_for_function(f"(() => {{ const i = document.querySelector('.s-{st} img'); "
                               f"return i && i.complete && i.naturalWidth > 0; }})()")
        settled(page)

    figure = lambda page: page.locator('#hero-stack').screenshot()
    h2figs, livefigs, diffs, ref_cover, probed = {}, {}, {}, {}, {}
    httpd, url = capture.serve()
    origin = url.rsplit('/', 1)[0]
    h2_url = origin + '/hero-variants/pages/h2.html'
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=capture.CHROME, headless=True)
        for kind, vp, dpr in (('desktop', dict(width=1440, height=900), 1), ('phone', dict(width=390, height=844), 2)):
            t = time.time()
            todo = list(SEEDS)
            # Chrome rasterises the big drawings one of two ways from one page load to the next (pages/h2.html against
            # its own shots too: 0 or 18,479 faint px on the phone): a figure that differs is taken again on new loads
            for take in (1, 2, 3):
                ctx, page, P = open_page(b, h2_url, vp, dpr, url, ref=True)
                ref_cover[kind] = P['cover']
                frozen, needs = frozen_only(P)
                if take == 1:
                    where = sorted({u.rsplit('/', 1)[0].replace('/hero-variants/', '') for u in P['frozen']})
                    print(f'    {kind}, the reference (pages/h2.html): {len(P["frozen"])} files, all frozen ({", ".join(where)}); '
                          f'refused {len(P["refused"])} of the live site\'s: ' +
                          ('all of them drawings below the hero' if frozen else f'it NEEDS {needs or "its frozen site.css"}'), flush=True)
                if not frozen:                    # a reference on the live site's files proves nothing: stop
                    ctx.close()
                    b.close()
                    httpd.shutdown()
                    print(f'h2 live: FAIL, the reference uses the live site ({time.time() - t0:.1f} s)')
                    return False
                for st in SEEDS:
                    if st not in todo:            # (a new load takes again only what differed)
                        continue
                    if st != 'use':
                        show(page, st)
                    h2figs[kind, st] = figure(page)
                ctx.close()
                ctx, page, P = open_page(b, url, vp, dpr, url, probes=COVER_NEG if kind == 'desktop' and take == 1 else ())
                if P['probes']:
                    probed = P['probes']
                external = P['external']
                cov = cover_problems(P['cover'], ref_cover[kind])
                print(f'    {kind} (load {take}): what the figures hide, on the page as it is: ' + ('; '.join(cov) if cov else
                      'the header in the flow and clear of the hero figure, the paper grain as h2\'s'), flush=True)
                ok &= not cov
                for st in list(SEEDS) + ['use'] if take == 1 else [st for st in SEEDS if st in todo]:
                    again = st == 'use' and page.evaluate("document.getElementById('hero-status').textContent") != ''
                    if st != 'use' or again:
                        show(page, st)
                    if not again and st in todo:
                        livefigs[kind, st] = figure(page)
                        A, B = arr(livefigs[kind, st]), arr(h2figs[kind, st])
                        diffs[kind, st] = (differ(A, B), take, f'{A.shape[1]} x {A.shape[0]}', f'{B.shape[1]} x {B.shape[0]}')
                        if diffs[kind, st][0] == 0:
                            todo.remove(st)
                    shown = page.evaluate("[...document.querySelectorAll('.stack .s')].filter(p => getComputedStyle(p).visibility === 'visible')"
                                          ".map(p => p.className + ' ' + p.querySelector('img').currentSrc.split('/').pop())")
                    checked = page.evaluate("document.querySelector('input[name=state]:checked').value")
                    status = page.evaluate("document.getElementById('hero-status').textContent")
                    want = [f's s-{st} hero-{"room" if kind == "desktop" else "room_m"}-{st}.svg']
                    good = shown == want and checked == st and status == ('' if st == 'use' and not again else f'{names[st]} drawing shown.')
                    print(f'    {kind} (load {take}), {names[st]}{" (back)" if again else ""}: shown {shown}, radio {checked}, '
                          f'status "{status}" -> {"ok" if good else "WRONG"}', flush=True)
                    ok &= good
                hero_broken = page.evaluate('[...document.images].filter(i => i.closest(".hero") && !(i.complete && i.naturalWidth)).length')
                broken, n_img = [], 0
                if take == 1:                     # the lazy drawings below: scroll through the page once (plain
                    y, end = 0, page.evaluate('document.documentElement.scrollHeight')     # window.scrollTo), then all
                    while y < end:
                        y += int(vp['height'] * 0.8)
                        page.evaluate(f'window.scrollTo(0, {y})')
                        page.evaluate('() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))')
                    try:
                        page.wait_for_function('[...document.images].every(i => i.complete)', timeout=10000)
                    except Exception:
                        pass
                    broken = page.evaluate('[...document.images].filter(i => !(i.complete && i.naturalWidth)).map(i => i.currentSrc || i.src)')
                    n_img = page.evaluate('document.images.length')
                over = page.evaluate('document.documentElement.scrollWidth - innerWidth')
                print(f'    {kind} (load {take}): broken hero images {hero_broken}' +
                      (f'; after scrolling through, broken images {broken or 0} of {n_img}' if take == 1 else '') +
                      f'; horizontal overflow {over}px; external requests {external or 0}', flush=True)
                ok &= not hero_broken and not broken and over <= 0 and not external
                ctx.close()
                if not todo:
                    break
            for st in SEEDS:
                n, take, size, size2 = diffs[kind, st]
                (out / f'{kind}-{st}.png').write_bytes(livefigs[kind, st])
                (out / f'h2-{kind}-{st}.png').write_bytes(h2figs[kind, st])
                print(f'    {kind}, {names[st]}: the hero figure ' + (f'{size}, h2\'s {size2}: sizes differ' if n < 0 else
                      f'pixel-identical to h2\'s ({size})' if n == 0 else f'{n} px differ from h2\'s ({size})') + f' (load {take})', flush=True)
                ok &= n == 0
            step(f'the live page, {kind}: three states and back, the hero figure against h2\'s', t)
        # negatives (desktop, "In use", against h2's figure): the page around the figure changed must not matter; the
        # figure changed must, and so must a change to what the figures hide (the header over the hero, the grain);
        # and the shared site.css changed under both pages must leave the reference as it was and still fail
        t = time.time()
        SHARED_CSS_CHANGE = '.stack .s-use img { position: relative; left: -1px; }'
        cases = (('the header (taller, another item, wider type) and the title changed', 'match',
                  "header.top{padding-top:64px} header.top nav a{letter-spacing:.3em}",
                  "document.querySelector('header.top nav').insertAdjacentHTML('afterbegin', '<a href=\"#\">Another item</a>');"
                  "document.getElementById('h1').textContent = 'Another title, a little longer than the one before it.'", None),
                 ('the drawing moved 1 px', 'differ', '.stack .s-use img{transform:translateX(1px)}', None, None),
                 ('"In use" swapped for "The frame"', 'differ', None,
                  "(() => { const p = document.querySelector('.s-use'); p.querySelector('source')?.remove(); "
                  "const i = p.querySelector('img'); i.removeAttribute('srcset'); i.src = 'assets/svg/hero-room-frame.svg'; })()", None),
                 (f"the shared site.css changed under both pages ({SHARED_CSS_CHANGE})", 'differ', None, None, SHARED_CSS_CHANGE))
        use_ready = "(() => { const i = document.querySelector('.s-use img'); return i.complete && i.naturalWidth > 0; })()"
        desk = dict(width=1440, height=900)
        for label, css in COVER_NEG:              # (probed on the desktop's first load of the live page)
            cov = cover_problems(probed[label], ref_cover['desktop'])
            print(f'    negative, {label}: ' + ('; '.join(cov) + ' -> caught' if cov else 'nothing seen -> MISSED'), flush=True)
            ok &= bool(cov)
        for label, want, css, js, shared in cases:
            ref, note = arr(h2figs['desktop', 'use']), ''
            if shared:                            # the reference again, the shared file changed: it must not move
                for take in (1, 2, 3):
                    ctx, page, P = open_page(b, h2_url, desk, 1, url, ref=True, shared_css=shared)
                    page.wait_for_function(use_ready)
                    settled(page)
                    R2 = arr(figure(page))
                    ctx.close()
                    n_ref = differ(R2, ref)
                    if n_ref == 0:
                        break
                same = n_ref == 0 and frozen_only(P)[0]
                note = f'; the reference with it {"as it was" if same else f"MOVED ({n_ref} px)"}'
                ok &= same
                ref = R2
            for take in (1, 2, 3):                # (a match may need another load, as above; a difference may not)
                ctx, page, P = open_page(b, url, desk, 1, url, css=css, js=js, shared_css=shared)
                cov = cover_problems(P['cover'], ref_cover['desktop'])
                page.wait_for_function(use_ready)
                settled(page)
                n = differ(arr(figure(page)), ref)
                ctx.close()
                if want != 'match' or (n == 0 and not cov):
                    break
            good = n == 0 and not cov if want == 'match' else n != 0
            fig = 'pixel-identical to h2' if n == 0 else 'sizes differ' if n < 0 else f'{n} px differ'
            print(f'    negative, {label}: the hero figure {fig}{note}' + (f'; {"; ".join(cov)}' if cov else '') +
                  f' -> {("still matches" if good else "WRONGLY FAILS") if want == "match" else ("caught" if good else "MISSED")}', flush=True)
            ok &= good
        step('negatives: a header change still matches; a changed hero, the shared site.css changed, the header over the '
             'hero and a heavy grain fail', t)
        b.close()
    httpd.shutdown()
    # side by side: live | h2, desktop then phone, a row per state (the hero figures)
    t = time.time()
    try:
        fnt = lambda n: ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', n)
        fnt(10)
    except OSError:
        fnt = lambda n: ImageFont.load_default(n)
    figs = {k: Image.open(io.BytesIO(v)).convert('RGB') for k, v in livefigs.items()}
    H2 = {k: Image.open(io.BytesIO(v)).convert('RGB') for k, v in h2figs.items()}
    FH, PAD, GAP, HEAD, ROW = 420, 30, 16, 110, 44
    dw = int(round(FH * figs['desktop', 'use'].width / figs['desktop', 'use'].height))
    pw = int(round(FH * figs['phone', 'use'].width / figs['phone', 'use'].height))
    W = PAD + 2 * dw + GAP + 2 * PAD + 2 * pw + GAP + PAD
    H = PAD + HEAD + 3 * (ROW + FH + PAD)
    sheet = Image.new('RGB', (W, H), (246, 246, 246))
    d = ImageDraw.Draw(sheet)
    d.text((PAD, PAD), 'h2 live: the hero figure on the main page now (index.html) beside h2\'s (pages/h2.html)',
           font=fnt(26), fill=(20, 20, 20))
    xs = [PAD, PAD + dw + GAP, PAD + 2 * dw + GAP + 2 * PAD, PAD + 2 * dw + GAP + 2 * PAD + pw + GAP]
    for x, label in zip(xs, ('desktop: live page', 'desktop: h2', 'phone: live page', 'phone: h2')):
        d.text((x, PAD + HEAD - 30), label, font=fnt(18), fill=(70, 70, 70))
    for i, st in enumerate(SEEDS):
        y = PAD + HEAD + i * (ROW + FH + PAD)
        txt = []
        for j, kind in enumerate(('desktop', 'phone')):
            n = diffs[kind, st][0]
            txt.append(f'{kind}: ' + ('pixel-identical' if n == 0 else 'sizes differ' if n < 0 else f'{n} px differ'))
            for k, im in enumerate((figs[kind, st], H2[kind, st])):
                size = (dw, FH) if kind == 'desktop' else (pw, FH)
                x = xs[2 * j + k]
                sheet.paste(im.resize(size, Image.LANCZOS), (x, y + ROW))
                d.rectangle([x, y + ROW, x + size[0] - 1, y + ROW + size[1] - 1], outline=(200, 200, 200))
        d.text((PAD, y + 8), f'{names[st]}:  ' + ';   '.join(txt), font=fnt(20), fill=(20, 20, 20))
    sheet.save(out / 'compare.png', optimize=True)
    step(f'side by side -> {out / "compare.png"} ({W} x {H})', t)
    print(f'h2 live: {"OK" if ok else "FAIL"} ({time.time() - t0:.1f} s)')
    return ok


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'frame'
    if cmd == 'spec':
        spec()
    elif cmd == 'frame':
        for sc, (E, T) in list(LIVE_CAMS.items()) + list(CAMS.items()):
            share = 0.67 if sc.startswith('room') else ROD_SHARE
            s, x0, y1, W, H = view('h2' if sc in ('room', 'h2') else 'h2_m', E, T, share, 1515.0 if sc.startswith('room') else 2015.0)
            # the wall x at the frame's left and right edges (where the eye's rays through them meet the wall)
            cam = dict(eye=E, target=T)
            r, u, e = V.basis(E, T)
            def wall_x(xi):
                d = [-e[i] * 1000.0 + r[i] * xi for i in range(3)]
                t = -E[1] / d[1]
                return E[0] + d[0] * t
            print(f'{sc:7s} {W}x{H}: rods share {share}, wall x from {wall_x(x0):.0f} (left) to {wall_x(x0 + W / s):.0f} (right); '
                  f'pump gap {gap_px(sc, 805) if sc.startswith("h2") else 0:.1f} px')
    elif cmd == 'render':
        render(sys.argv[2:])
    elif cmd == 'check':
        sys.exit(0 if check() else 1)
    elif cmd == 'shares':
        shares()
    elif cmd == 'compare':
        compare()
    elif cmd == 'live':
        sys.exit(0 if live() else 1)
    else:
        sys.exit(f'h2.py {cmd}: spec, frame, render, check, shares, compare or live')

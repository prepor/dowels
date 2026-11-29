"""Lay each hero variant into a copy of the page (header, headline, the switch) and capture its first screen; then the
contact sheet. Headless Chrome, local files only.

    python capture_variants.py            every variant
    python capture_variants.py v1         only v1 (the other variants' pages and shots stay as they are)

pages/<v>.html   a copy of ../index.html with the hero drawings swapped (the page itself is not touched)
shots/<v>-desktop-<state>.png, shots/<v>-phone-<state>.png   1440 x 900 and 390 x 844 (2x), like ../screenshots
contact-sheet.png   the current hero first, then every variant: desktop row, phone row
v1b-compare.png     v1 (last round), v1b and v1b-tall side by side, with the shares from build/v1b_shares.json
for v1 also: shots/v1-closeup-<door|pump>-<desktop|phone>.png and v1-closeups.png (the drawing itself at 2x, cropped
to the boxes draw_one wrote to build/v1-crops.json), and v1-before-after.png (shots/v1-before-*.png, the v1 Andrey
picked, against the current v1)
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
sys.path.insert(0, str(SITE / 'pipeline'))
sys.path.insert(0, str(HERE))
import capture                                    # the page's own capture helpers: local server, request guard
import variants as V

SHOTS = HERE / 'shots'
PAGES = HERE / 'pages'
ALT = {'use': 'Pencil drawing of a wall beside an interior door: five wooden rods on band wall clamps hold a baseball cap '
              'hanging by its strap, a tote and keys on hooks, a shelf with books and a leafy plant, a tennis and a squash '
              'racket in their holder and a floor pump standing in its holder.',
       'system': 'The same wall with only the system: rods, band wall clamps, hook clamps with their hooks, the shelf '
                 'brackets, the Ring holder and the U holder.',
       'frame': 'The same wall with only the frame: five wooden rods on their band wall clamps.'}


# v1b-tall: the desktop hero as a tall, narrow drawing at the right, the title column taking the rest (phone as usual)
TALL_CSS = """<style>/* hero variant: a tall drawing */
@media (min-width: 761px){.hero{grid-template-columns:minmax(0,1fr) auto}
.hero-fig{width:min(46vw,calc((100vh - 150px) * %(a)s))}}</style>
</head>"""


def page_for(name):
    src = (SITE / 'index.html').read_text()
    v = V.VARIANTS.get(name, {})                  # (h2 is not a variants.py variant: the page's own hero, changed)
    phone = v.get('phone_from') or name
    have = {st: (HERE / 'svg' / f'{name}-{st}.svg').exists() for st in ('use', 'system', 'frame')}
    for st in ('use', 'system', 'frame'):
        use = st if have[st] else 'use'           # a variant drawn only "In use" shows that drawing for all three
        src = src.replace(f'assets/svg/hero-room_m-{st}.svg', f'@@/{phone}_m-{use}.svg')
        src = src.replace(f'assets/svg/hero-room-{st}.svg', f'@@/{name}-{use}.svg')
    if 'size' in v.get('desktop', {}):            # its own desktop drawing size (v1b-tall)
        W, a = v['desktop']['size']
        H = int(round(W / a))
        src = src.replace('style="aspect-ratio:1100/956"', f'style="aspect-ratio:{W}/{H}"')
        src = src.replace('width="1100" height="956"', f'width="{W}" height="{H}"')
        src = src.replace('</head>', TALL_CSS % {'a': f'{a:g}'}, 1)
    src = src.replace('href="assets/', 'href="../../assets/').replace('src="assets/', 'src="../../assets/')
    src = src.replace('srcset="assets/', 'srcset="../../assets/').replace('@@/', '../svg/')
    alt = ALT['use']
    if v.get('layout', {}).get('PUMP_MODE') == 'hang' or name == 'h2':
        alt = alt.replace('a floor pump standing in its holder', 'a floor pump hanging in its holder, clear of the floor')
    src = re.sub(r'alt="Pencil drawing of a room with a sunny window[^"]*"', f'alt="{alt}"', src)
    src = src.replace('<title>dowels.prepor.dev</title>', f'<title>dowels.prepor.dev, hero variant {name}</title>')
    PAGES.mkdir(exist_ok=True)
    (PAGES / f'{name}.html').write_text(src)
    return have


def shoot(b, url, name, states):
    t0 = time.time()
    for kind, vp, dpr in (('desktop', dict(width=1440, height=900), 1), ('phone', dict(width=390, height=844), 2)):
        ctx = b.new_context(viewport=vp, device_scale_factor=dpr, reduced_motion='reduce')
        page = ctx.new_page()
        external = capture.guard(page, url)
        page.goto(url.rsplit('/', 1)[0] + f'/hero-variants/pages/{name}.html', wait_until='networkidle')
        page.evaluate('document.fonts.ready')
        page.wait_for_timeout(300)
        for st in states:
            if st != 'use':
                page.click(f'label[for=st-{st}]')
                page.wait_for_function(f"(() => {{ const i = document.querySelector('.s-{st} img'); "
                                       f"return i && i.complete && i.naturalWidth > 0; }})()")
                page.wait_for_timeout(200)
            page.screenshot(path=str(SHOTS / f'{name}-{kind}-{st}.png'))
        broken = page.evaluate('[...document.images].filter(i => i.closest(".hero") && !(i.complete && i.naturalWidth)).length')
        over = page.evaluate('document.documentElement.scrollWidth - innerWidth')
        print(f'    {name} {kind}: {len(states)} state(s); broken hero images {broken}, horizontal overflow {over}px, '
              f'external requests {len(external)}', flush=True)
        ctx.close()
    capture.step(f'{name}', t0)


def font(size, serif=False):
    fonts = HERE.parent / 'assets' / 'fonts'                # the site's own fonts
    try:
        return ImageFont.truetype(str(fonts / ('InstrumentSerif-Regular.woff2' if serif else 'GeistMono.woff2')), size)
    except OSError:
        return ImageFont.load_default()


def closeups(b, url, name='v1'):
    """the drawing at 2x, cropped to the door and to the hanging pump, desktop and phone"""
    t0 = time.time()
    crops = json.loads((HERE / 'build' / f'{name}-crops.json').read_text())
    tiles = []
    for sc, kind in ((name, 'desktop'), (name + '_m', 'phone')):
        if sc not in crops:                       # (v1b-tall has no phone drawing of its own)
            continue
        W, aspect = V.VARIANTS[name][kind].get('size', V.SIZES[kind])
        ctx = b.new_context(viewport=dict(width=W, height=int(W / aspect)), device_scale_factor=2)
        page = ctx.new_page()
        capture.guard(page, url)
        page.goto(url.rsplit('/', 1)[0] + f'/hero-variants/svg/{sc}-use.svg', wait_until='networkidle')
        full = SHOTS / f'{name}-closeup-full-{kind}.png'
        page.screenshot(path=str(full))
        ctx.close()
        im = Image.open(full).convert('RGB')
        full.unlink()
        for k in ('door', 'pump'):
            x0, y0, x1, y1 = crops[sc][k]
            c = im.crop((int(x0 * im.width), int(y0 * im.height), int(x1 * im.width), int(y1 * im.height)))
            c.save(SHOTS / f'{name}-closeup-{k}-{kind}.png', optimize=True)
            tiles.append(c)
    H = 900
    tiles = [t.resize((int(t.width * H / t.height), H), Image.LANCZOS) for t in tiles]
    sheet = Image.new('RGB', (sum(t.width for t in tiles) + 30 * (len(tiles) + 1), H + 60), (246, 246, 246))
    x = 30
    for t in tiles:
        sheet.paste(t, (x, 30))
        ImageDraw.Draw(sheet).rectangle([x, 30, x + t.width - 1, 30 + H - 1], outline=(200, 200, 200))
        x += t.width + 30
    sheet.save(HERE / f'{name}-closeups.png', optimize=True)
    capture.step(f'{name} close-ups (door, pump; desktop, phone) -> {name}-closeups.png', t0)


def before_after(name='v1'):
    """the v1 Andrey picked (shots/v1-before-*) against the current v1, desktop and phone"""
    DW, PH, PAD, HEAD = 900, 760, 30, 50
    d0 = Image.open(SHOTS / f'{name}-before-desktop-use.png').convert('RGB')
    DH = int(d0.height * DW / d0.width)
    W = PAD + 2 * (DW + PAD)
    H = PAD + HEAD + DH + PAD + PH + PAD
    sheet = Image.new('RGB', (W, H), (246, 246, 246))
    d = ImageDraw.Draw(sheet)
    for i, (label, tag) in enumerate((('before: the v1 picked', 'before-'), ('after: v1 now', ''))):
        x = PAD + i * (DW + PAD)
        d.text((x, PAD), label, font=font(30, serif=True), fill=(20, 20, 20))
        im = Image.open(SHOTS / f'{name}-{tag}desktop-use.png').convert('RGB').resize((DW, DH), Image.LANCZOS)
        sheet.paste(im, (x, PAD + HEAD))
        d.rectangle([x, PAD + HEAD, x + DW - 1, PAD + HEAD + DH - 1], outline=(200, 200, 200))
        p = Image.open(SHOTS / f'{name}-{tag}phone-use.png').convert('RGB')
        p = p.resize((int(p.width * PH / p.height), PH), Image.LANCZOS)
        px = x + (DW - p.width) // 2
        sheet.paste(p, (px, PAD + HEAD + DH + PAD))
        d.rectangle([px, PAD + HEAD + DH + PAD, px + p.width - 1, PAD + HEAD + DH + PAD + PH - 1], outline=(200, 200, 200))
    sheet.save(HERE / f'{name}-before-after.png', optimize=True)
    print(f'before / after: {W} x {H} -> {HERE / f"{name}-before-after.png"}')


def v1b_compare(names=('v1', 'v1b', 'v1b-tall')):
    """old v1, v1b and v1b-tall side by side: desktop first screen on top, phone below, with the measured shares"""
    sh = json.loads((HERE / 'build' / 'v1b_shares.json').read_text()) if (HERE / 'build' / 'v1b_shares.json').exists() else {}
    titles = {'v1': 'v1 (last round)', 'v1b': 'v1b, the hero\'s size', 'v1b-tall': 'v1b-tall, a tall drawing'}
    CW, DH, PH, PAD, HEAD = 760, 475, 700, 30, 150
    W = PAD + len(names) * (CW + PAD)
    H = PAD + HEAD + DH + PAD + PH + PAD
    sheet = Image.new('RGB', (W, H), (246, 246, 246))
    d = ImageDraw.Draw(sheet)
    for i, n in enumerate(names):
        x = PAD + i * (CW + PAD)
        d.text((x, PAD), titles.get(n, n), font=font(34, serif=True), fill=(20, 20, 20))
        for j, kind in enumerate(('desktop', 'phone')):
            r = sh.get(f'{n}/{kind}')
            if r:
                d.text((x, PAD + 50 + 24 * j), f"{kind}: rods {r['rods_pct_of_height']}% of height, system box "
                       f"{r['system_bbox']}%, bare wall {r['bare_wall']}%, door {r['door_and_switch']}%",
                       font=font(16), fill=(60, 60, 60))
        im = Image.open(SHOTS / f'{n}-desktop-use.png').convert('RGB')
        im = im.resize((CW, int(im.height * CW / im.width)), Image.LANCZOS)
        sheet.paste(im, (x, PAD + HEAD))
        d.rectangle([x, PAD + HEAD, x + CW - 1, PAD + HEAD + im.height - 1], outline=(200, 200, 200))
        p = Image.open(SHOTS / f'{n}-phone-use.png').convert('RGB')
        p = p.resize((int(p.width * PH / p.height), PH), Image.LANCZOS)
        px = x + (CW - p.width) // 2
        sheet.paste(p, (px, PAD + HEAD + DH + PAD))
        d.rectangle([px, PAD + HEAD + DH + PAD, px + p.width - 1, PAD + HEAD + DH + PAD + PH - 1], outline=(200, 200, 200))
    sheet.save(HERE / 'v1b-compare.png', optimize=True)
    print(f'v1b compare: {W} x {H} -> {HERE / "v1b-compare.png"}')


def contact_sheet(stats):
    cols = [('current', 'Current hero (window)', SITE / 'screenshots' / 'desktop-1-first.png', SITE / 'screenshots' / 'mobile-1-first.png')]
    for n, v in V.VARIANTS.items():
        cols.append((n, v['title'], SHOTS / f'{n}-desktop-use.png', SHOTS / f'{n}-phone-use.png'))
    CW, DH, PH, PAD, HEAD = 620, 388, 640, 30, 150
    W = PAD + len(cols) * (CW + PAD)
    H = PAD + HEAD + DH + PAD + PH + PAD + 60
    sheet = Image.new('RGB', (W, H), (246, 246, 246))
    d = ImageDraw.Draw(sheet)
    d.text((PAD, H - 50), 'Hero variants for dowels.prepor.dev: first screen at 1440 x 900 (top row) and 390 x 844 (bottom row). '
           'Rods at true CAD size in every picture; % = how much of the drawing height the rods take.', font=font(20), fill=(70, 70, 70))
    for i, (n, title, dsk, ph) in enumerate(cols):
        x = PAD + i * (CW + PAD)
        key = 'current' if n == 'current' else n
        st = stats.get(f'{key}/desktop', {})
        rec = n == V.RECOMMENDED
        d.text((x, PAD), ('RECOMMENDED  ' if rec else '') + n, font=font(22), fill=(150, 0, 0) if rec else (20, 20, 20))
        d.text((x, PAD + 30), title, font=font(34, serif=True), fill=(20, 20, 20))
        if st:
            d.text((x, PAD + 76), f"rods {st['rods_pct_of_height']}% of height"
                   + (f" (visible {st['rods_visible_pct_of_height']}%)" if st['rods_pct_of_height'] != st['rods_visible_pct_of_height'] else ''),
                   font=font(19), fill=(60, 60, 60))
            d.text((x, PAD + 102), f"eye {st['eye_height_m']} m, {st['f35_mm']:.0f} mm lens, wall in use {st['wall_in_use_pct_of_width']}% of width",
                   font=font(17), fill=(90, 90, 90))
        im = Image.open(dsk).convert('RGB')
        im = im.resize((CW, int(im.height * CW / im.width)), Image.LANCZOS)
        sheet.paste(im, (x, PAD + HEAD))
        d.rectangle([x, PAD + HEAD, x + CW - 1, PAD + HEAD + im.height - 1], outline=(150, 0, 0) if rec else (200, 200, 200), width=3 if rec else 1)
        p = Image.open(ph).convert('RGB')
        p = p.resize((int(p.width * PH / p.height), PH), Image.LANCZOS)
        px = x + (CW - p.width) // 2
        sheet.paste(p, (px, PAD + HEAD + DH + PAD))
        d.rectangle([px, PAD + HEAD + DH + PAD, px + p.width - 1, PAD + HEAD + DH + PAD + PH - 1],
                    outline=(150, 0, 0) if rec else (200, 200, 200), width=3 if rec else 1)
    sheet.save(HERE / 'contact-sheet.png', optimize=True)
    print(f'contact sheet: {sheet.size[0]} x {sheet.size[1]} -> {HERE / "contact-sheet.png"}')


if __name__ == '__main__':
    t = time.time()
    unknown = [n for n in sys.argv[1:] if n not in V.VARIANTS and n != 'h2']   # (one wrote a page with no hero, shot nothing)
    if unknown:
        sys.exit(f'FAIL capture_variants.py {" ".join(unknown)}: not a variant ({", ".join(V.VARIANTS)}, or h2)')
    SHOTS.mkdir(exist_ok=True)
    stats = V.all_stats()
    (HERE / 'build' / 'stats.json').write_text(json.dumps(stats, indent=1))
    httpd, url = capture.serve()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=capture.CHROME, headless=True)
        for name in sys.argv[1:] or V.VARIANTS:
            have = page_for(name)
            states = [s for s in ('use', 'system', 'frame') if have[s]]
            shoot(b, url, name, states)
            if (HERE / 'build' / f'{name}-crops.json').exists():
                closeups(b, url, name)
        b.close()
    httpd.shutdown()
    contact_sheet(stats)
    if (SHOTS / 'v1-before-desktop-use.png').exists():
        before_after('v1')
    if all((SHOTS / f'{n}-desktop-use.png').exists() for n in ('v1', 'v1b', 'v1b-tall')):
        v1b_compare()
    print(f'capture total {time.time() - t:.1f} s')

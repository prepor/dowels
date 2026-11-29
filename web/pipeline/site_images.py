"""The site's favicon and its social preview picture, made by the site's own pipeline. A build step (seconds), not a
check; the files it writes are committed and copied into the built site as they are (generator/demo/serve.mjs).

- The favicon: the hook clamp on a dowel with its J hook, seen along the wall, in the site's pencil (pencil_mesh.py
  over draw.py, as the generator's kit picture: kit_drawings.py) from the generator's own STLs at Ø22 (generator/out:
  after the generator's check scripts). Two drawings of it: a small one with heavier lines for a browser tab
  (favicon.svg; favicon.ico at 16, 32 and 48 px from it) and one at the site's own line weights for a home screen
  (apple-touch-icon.png, 180 px; icon-192.png). Paper behind, graphite lines, no colour.
- The social preview: assets/social.png, 1200 x 630, the hero drawing ("In use", assets/svg/hero-room-use.svg) as the
  page shows it (its dissolving edges) beside the page's wordmark, headline and lede, in the site's fonts and
  stylesheet on its paper, shot by headless Chrome (playwright, as capture.py), every request answered from this
  folder and nothing from another host.

Writes favicon.svg, favicon.ico, apple-touch-icon.png and icon-192.png into web/ (served from the site's root, where
browsers ask for them) and assets/social.png. Prints the time of every step.
    sh py.sh pipeline/site_images.py            (from web/; needs the generator's out/ and Google Chrome)
"""
import io, math, re, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import capture                                                   # noqa: E402  (the pipeline's Chrome)
import kit_drawings as K                                         # noqa: E402  (the generator's parts, the frame)
import pencil_mesh as pencil                                     # noqa: E402

SITE = HERE.parent
CODES = ['clamp-rear', 'clamp-front', 'cover', 'hook-j']
CAM = pencil.camera(-90, 0)                                      # along the wall: the wall left, the hook right
# the tab's drawing: the site's line classes, heavier (16 px must still show the clamp and the hook)
HEAVY = ('.w3{stroke-width:4.2}.w2{stroke-width:2.6}.w1{stroke-width:1.6;stroke:#3a3a3a}.e2{opacity:0}'
         '.h,.hd,.hp,.hg{stroke-width:1.1}')
T0 = time.time()


def step(msg, t):
    print(f'  [{time.time() - t:5.1f} s] {msg}', flush=True)


def meshes():
    out = [dict(V=K.part(c)[0], F=K.part(c)[1], group=c) for c in CODES]
    z = np.concatenate([m['V'][:, 2] for m in out])
    V, F = pencil.cylinder(K.R_ROD, z.min() - 9, z.max() + 9)
    return [dict(V=V, F=F, mat='pine', group='rod', crease=80)] + out


def square(s, style='', seed=5, hatch_k=1.0):
    """The drawing at s px a mm, centred on a square of paper: (svg text, side)."""
    r = pencil.render(meshes(), CAM, s, pad=(0, 0, 0, 0), seed=seed, hatch_k=hatch_k)
    v = r['view']
    side = math.ceil(max(v.w, v.h) * 1.04)
    dx, dy = (side - v.w) / 2, (side - v.h) / 2
    body = f'<rect class="paper" width="{side}" height="{side}"/><g transform="translate({dx:.2f} {dy:.2f})">{r["body"]}</g>'
    text = pencil.svg(side, side, body, 'dowels.prepor.dev', cls='ic')
    if style:
        text = text.replace('</style>', style + '</style>', 1)
    return text, side


def shoot(page, svg, px):
    """The SVG rasterised by Chrome at px x px."""
    sized = re.sub(r'width="\d+" height="\d+"', f'width="{px}" height="{px}"', svg, count=1)
    page.set_viewport_size(dict(width=px, height=px))
    page.set_content(f'<!doctype html><html><body style="margin:0;background:#f6f6f6">{sized}</body></html>')
    return Image.open(io.BytesIO(page.screenshot(clip=dict(x=0, y=0, width=px, height=px)))).convert('RGB')


CARD = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="/assets/site.css">
<style>
html,body{width:1200px;height:630px;overflow:hidden}
.card{display:grid;grid-template-columns:404px 1fr;height:630px;box-sizing:border-box;padding:0 0 0 60px}
.words{display:flex;flex-direction:column;padding:54px 0 58px}
.words .wm{font-size:38px}.words .wm span{font-size:19px}
.words h1{margin:auto 0 0;font:400 72px/.95 var(--serif);letter-spacing:-.012em;text-wrap:balance}
.words h1 i{font-style:italic}
.words .lede{margin:26px 0 0;font-size:20px;max-width:none}
.card .stack{height:630px;aspect-ratio:1100/956;margin-left:auto}
.card .stack img{width:100%;height:100%}
</style></head><body><div class="card">
<div class="words"><p class="wm">dowels<span>.prepor.dev</span></p>
<h1>Wooden dowels on the wall. <i>One clamp</i> takes the rest.</h1>
<p class="lede">A wall system you print yourself.</p></div>
<div class="stack"><img src="/assets/svg/hero-room-use.svg" alt=""></div>
</div></body></html>'''


def card(browser):
    """The social preview, 1200 x 630, every request answered from this folder (nothing from another host)."""
    page = browser.new_page(viewport=dict(width=1200, height=630), device_scale_factor=1, reduced_motion='reduce')
    asked = []

    def local(route):
        path = route.request.url.split('://', 1)[1].split('/', 1)[1].split('?')[0]
        asked.append(path)
        if path == 'card.html':
            return route.fulfill(status=200, content_type='text/html; charset=utf-8', body=CARD)
        f = SITE / path
        if not f.is_file() or SITE not in f.resolve().parents:
            return route.abort()
        types = {'.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2'}
        return route.fulfill(status=200, content_type=types.get(f.suffix, 'application/octet-stream'), body=f.read_bytes())
    page.route('**/*', local)
    page.goto('http://card.local/card.html', wait_until='load')
    page.evaluate("async () => { await document.fonts.ready; await Promise.all([...document.images].map((i) => i.decode())); }")
    shot = page.screenshot(clip=dict(x=0, y=0, width=1200, height=630))
    page.close()
    bad = [p for p in asked if p != 'card.html' and not (SITE / p).is_file()]
    if bad:
        raise SystemExit(f'the card asked for files this folder does not have: {bad}')
    return Image.open(io.BytesIO(shot)).convert('RGB'), asked


def main():
    from playwright.sync_api import sync_playwright
    t = time.time()
    small, s_side = square(1.0, HEAVY, hatch_k=0.7)
    large, l_side = square(4.0)
    (SITE / 'favicon.svg').write_text(small)
    step(f'the drawings: favicon.svg {s_side} x {s_side} ({len(small)} bytes), the home-screen drawing {l_side} x {l_side}', t)
    t = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=capture.CHROME, headless=True)
        page = b.new_page(device_scale_factor=1)
        ico = [shoot(page, small, px) for px in (48, 32, 16)]
        ico[0].save(SITE / 'favicon.ico', format='ICO', sizes=[(48, 48), (32, 32), (16, 16)], append_images=ico[1:])
        for name, px in (('apple-touch-icon.png', 180), ('icon-192.png', 192)):
            shoot(page, large, px).save(SITE / name, optimize=True)
        page.close()
        step('favicon.ico (16, 32, 48 px), apple-touch-icon.png (180 px), icon-192.png', t)
        t = time.time()
        img, asked = card(b)
        img.save(SITE / 'assets' / 'social.png', optimize=True)
        b.close()
    step(f'assets/social.png {img.width} x {img.height} ({(SITE / "assets" / "social.png").stat().st_size // 1024} KB; '
         f'{len(asked)} requests, all answered from web/)', t)
    with Image.open(SITE / 'favicon.ico') as i:
        print(f'    favicon.ico holds {sorted(i.info.get("sizes", []))}')
    print(f'site images: done ({time.time() - T0:.1f} s)')


if __name__ == '__main__':
    main()

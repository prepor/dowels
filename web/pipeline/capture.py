"""Headless screenshots and a short motion recording of the home page (Chrome, never a visible window).

    python capture.py            stills: desktop 1440 x 900, mobile 390 x 844, first screen + scroll positions,
                                 the three hero states; then motion.mp4 and motion-frames.png
Serves the folder on 127.0.0.1 only and blocks every other request. Prints the time of every step.
"""
import http.server, json, os, socketserver, subprocess, threading, time, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parents[1]
SHOTS = SITE / 'screenshots'
SHOTS.mkdir(exist_ok=True)
CHROME = os.environ.get('CONCEPT_CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
TMP = Path(os.environ.get('CAPTURE_TMP', '/tmp')) / 'dowels-capture'


def serve():
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(SITE), **k)
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f'http://127.0.0.1:{httpd.server_address[1]}/index.html'


def step(name, t0):
    print(f'  [{time.time() - t0:5.1f} s] {name}', flush=True)


def guard(page, url):
    external = []
    page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url.rsplit('/', 1)[0])
               or route.request.url.startswith('data:') else (external.append(route.request.url), route.abort()))
    return external


def stills(b, url):
    for kind, vp, dpr in [('desktop', dict(width=1440, height=900), 1), ('mobile', dict(width=390, height=844), 2)]:
        t0 = time.time()
        ctx = b.new_context(viewport=vp, device_scale_factor=dpr, reduced_motion='reduce')
        page = ctx.new_page()
        external = guard(page, url)
        page.goto(url, wait_until='networkidle')
        page.evaluate('document.fonts.ready')
        page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / f'{kind}-1-first.png'))
        for st in ('system', 'frame'):
            page.click(f'label[for=st-{st}]')
            page.wait_for_function(f"(() => {{ const i = document.querySelector('.s-{st} img'); "
                                   f"return i && i.complete && i.naturalWidth > 0 && getComputedStyle(i.closest('.s')).opacity === '1'; }})()")
            page.wait_for_timeout(150)
            page.screenshot(path=str(SHOTS / f'{kind}-1-first-{st}.png'))
            status = page.evaluate("document.getElementById('hero-status').textContent")
            dur = page.evaluate(f"getComputedStyle(document.querySelector('.s-{st}')).transitionDuration")
            print(f'    {kind}: {st} shown, status line: "{status}", transition with reduced motion: {dur}')
        page.click('label[for=st-use]')
        # scroll positions: each section head near the top of the screen (plain window.scrollTo, native scrolling)
        for i, sel in enumerate(['#h2', '.sec:nth-of-type(2) .fig:nth-of-type(2)', '#h3', '#h4'], start=2):
            y = page.evaluate(f'document.querySelector("{sel}").getBoundingClientRect().top + scrollY - 28')
            page.evaluate(f'window.scrollTo(0, {y})')
            page.wait_for_timeout(700)
            page.screenshot(path=str(SHOTS / f'{kind}-{i}.png'))
        page.evaluate('window.scrollTo(0, 0)')
        page.screenshot(path=str(SHOTS / f'{kind}-full.png'), full_page=True)
        # layout checks: no horizontal scroll, every image loaded, nothing external requested
        over = page.evaluate('document.documentElement.scrollWidth - innerWidth')
        broken = page.evaluate('[...document.images].filter(i => !(i.complete && i.naturalWidth)).map(i => i.currentSrc || i.src)')
        # the "?" head's label: shown, at least 12 px, and no drawing under it (screenshot its box with it hidden)
        page.evaluate("(() => { const l = [...document.querySelectorAll('.tags li')].find(e => e.offsetParent); "
                      "if (l) l.scrollIntoView({block: 'center'}); })()")
        page.wait_for_timeout(300)
        lab = page.evaluate("""(() => { const l = [...document.querySelectorAll('.tags li')].find(e => e.offsetParent);
            if (!l) return null; const r = l.getBoundingClientRect();
            return {x: r.x, y: r.y, w: r.width, h: r.height, px: Math.min(...[l, ...l.querySelectorAll('small')].map(e => parseFloat(getComputedStyle(e).fontSize))), text: l.innerText.replace(/\\n/g, ' / ')}; })()""")
        if lab:
            page.evaluate("document.querySelectorAll('.tags li').forEach(e => e.style.visibility = 'hidden')")
            from PIL import Image
            import io
            png = page.screenshot(clip=dict(x=lab['x'] - 2, y=lab['y'] - 2, width=lab['w'] + 4, height=lab['h'] + 4))
            im = Image.open(io.BytesIO(png)).convert('L')
            ink = sum(1 for v in im.getdata() if v < 150)
            page.evaluate("document.querySelectorAll('.tags li').forEach(e => e.style.visibility = '')")
            print(f'    {kind}: label "{lab["text"]}" {lab["w"]:.0f} x {lab["h"]:.0f} px, smallest font {lab["px"]:g} px, '
                  f'drawing pixels under it {ink}')
        else:
            print(f'    {kind}: label MISSING')
        page.evaluate('window.scrollTo(0, 0)')
        radios_in_group = page.evaluate("[...document.querySelectorAll('input[name=state]')].every(r => r.closest('fieldset') && r.closest('fieldset').querySelector('legend'))")
        small = page.evaluate("[...document.querySelectorAll('.cap, .tags li, .tags small, .lede')].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 12).length")
        print(f'    {kind}: horizontal overflow {over}px, broken images {broken}, external requests {external}, '
              f'radios inside fieldset+legend {radios_in_group}, captions under 12 px {small}')
        ctx.close()
        step(f'stills {kind}', t0)
    # without JavaScript: the switch still works (CSS), and only the shown drawing is exposed
    t0 = time.time()
    ctx = b.new_context(viewport=dict(width=390, height=844), device_scale_factor=2, java_script_enabled=False, reduced_motion='reduce')
    page = ctx.new_page()
    guard(page, url)
    page.goto(url, wait_until='networkidle')
    exposed = lambda: page.evaluate("[...document.querySelectorAll('.stack .s')].filter(p => getComputedStyle(p).visibility === 'visible').map(p => p.className)")
    first = exposed()
    page.click('label[for=st-frame]')
    page.wait_for_timeout(400)
    after = exposed()
    page.screenshot(path=str(SHOTS / 'mobile-no-js-frame.png'))
    print(f'    no JS: exposed at load {first}, after choosing The frame {after}')
    ctx.close()
    step('no-JS check', t0)


def motion(b, url):
    """Real time, sampled with screenshots: the hero fades in, the switch crossfades, a plain scroll reveals the drawings."""
    t0 = time.time()
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    ctx = b.new_context(viewport=dict(width=1280, height=800))
    page = ctx.new_page()
    guard(page, url)
    frames = []
    start = time.time()

    def grab(n=1):
        for _ in range(n):
            f = TMP / f'f{len(frames):04d}.jpg'
            page.screenshot(path=str(f), type='jpeg', quality=82)
            frames.append((f, time.time() - start))

    page.goto(url)
    page.wait_for_function('document.fonts.status == "loaded"')
    grab(18)                                              # the hero's one fade-in
    for st in ('system', 'frame', 'use'):
        page.click(f'label[for=st-{st}]')
        grab(14)                                          # the 0.32 s crossfade, then the drawing at rest
    total = page.evaluate('document.documentElement.scrollHeight - innerHeight')
    y = 0
    while y < total:                                      # an ordinary, even scroll, like a reader with a trackpad
        y = min(total, y + 40)
        page.evaluate(f'window.scrollTo(0, {y})')
        grab()
    grab(10)
    ctx.close()
    lst = TMP / 'frames.txt'
    with open(lst, 'w') as fh:
        for i, (f, t) in enumerate(frames):
            nxt = frames[i + 1][1] if i + 1 < len(frames) else t + 0.5
            fh.write(f"file '{f}'\nduration {max(nxt - t, 0.01):.3f}\n")
        fh.write(f"file '{frames[-1][0]}'\n")
    out = SITE / 'motion.mp4'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(lst), '-vf',
                    'fps=30,scale=1280:-2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '30', '-movflags', '+faststart',
                    str(out)], check=True)
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(out)],
                               capture_output=True, text=True).stdout.strip())
    strip = SITE / 'motion-frames.png'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(out), '-vf',
                    f'fps={12 / dur:.4f},scale=480:-2,tile=4x3:padding=8:color=white', '-frames:v', '1', str(strip)], check=True)
    step(f'motion ({len(frames)} frames, {dur:.1f} s of video)', t0)


def closeups(b, url):
    """close-up crops of the cap and the rackets, straight from the 'in use' drawings, at three times their size"""
    import re
    t0 = time.time()
    base = url.rsplit('/', 1)[0]
    crops = json.loads((SITE / 'assets/svg/hero-crops.json').read_text())
    for scene, kind in (('room', 'desktop'), ('room_m', 'mobile')):
        svg = (SITE / f'assets/svg/hero-{scene}-use.svg').read_text()[:600]
        W, H = (int(v) for v in re.search(r'width="(\d+)" height="(\d+)"', svg).groups())
        ctx = b.new_context(viewport=dict(width=W, height=H), device_scale_factor=3)
        page = ctx.new_page()
        guard(page, url)
        page.goto(f'{base}/assets/svg/hero-{scene}-use.svg', wait_until='networkidle')
        for k, (x0, y0, x1, y1) in crops[scene].items():
            x0, y0 = max(0.0, x0) * W, max(0.0, y0) * H
            x1, y1 = min(1.0, x1) * W, min(1.0, y1) * H
            page.screenshot(path=str(SHOTS / f'{kind}-closeup-{k}.png'), clip=dict(x=x0, y=y0, width=x1 - x0, height=y1 - y0))
        ctx.close()
    step('close-ups (cap, rackets)', t0)


def capviews(b, url):
    """the orthographic close-ups of the cap (front, side, top cut at z 1300), from pipeline/views"""
    import re
    t0 = time.time()
    base = url.rsplit('/', 1)[0]
    for name, out in (('capfront', 'cap-front'), ('capside', 'cap-side'), ('captop', 'cap-top')):
        svg = (SITE / 'pipeline/views' / f'{name}.svg').read_text()[:400]
        W, H = (int(v) for v in re.search(r'width="(\d+)" height="(\d+)"', svg).groups())
        ctx = b.new_context(viewport=dict(width=W, height=H), device_scale_factor=1)
        page = ctx.new_page()
        guard(page, url)
        page.goto(f'{base}/pipeline/views/{name}.svg', wait_until='networkidle')
        page.screenshot(path=str(SHOTS / f'{out}.png'))
        ctx.close()
    step('cap views (front, side, top)', t0)


if __name__ == '__main__':
    t = time.time()
    httpd, url = serve()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, headless=True)
        stills(b, url)
        closeups(b, url)
        capviews(b, url)
        motion(b, url)
        b.close()
    httpd.shutdown()
    print(f'capture total {time.time() - t:.1f} s')

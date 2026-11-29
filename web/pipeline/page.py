"""Write the site's pages and root files from the drawings' metadata (sizes, label positions) and the site's settings
(site.json: its origin), so the page follows the drawings. The main page is all here, the way into the generator page
too (the header link, section 05, the footer links, the #build anchor on section 02), and so are the site's other
pages and files: 404.html (served for any address the site does not have), licences/index.html (the licences page:
the build fills in what the site ships from others, generator/demo/notices.mjs), robots.txt and sitemap.xml. Its
output is the committed files byte for byte (page_check.py, check.sh).

    python page.py [out-dir]          (this folder, web/, unless told otherwise)
"""
import json, sys, time
from pathlib import Path
import scenes

SITE = Path(__file__).resolve().parents[1]
META = json.loads((SITE / 'assets/svg/meta.json').read_text())
SETTINGS = json.loads((SITE / 'site.json').read_text())
FILES = ('index.html', '404.html', 'licences/index.html', 'robots.txt', 'sitemap.xml')


def size(name):
    """width and height straight from the drawing file"""
    import re
    head = (SITE / 'assets/svg' / f'{name}.svg').read_text()[:600]
    w, h = re.search(r'width="(\d+)" height="(\d+)"', head).groups()
    return dict(w=int(w), h=int(h))


META['hero'] = {f'{c}-{st}': size(f'hero-{c}-{st}') for c in ('room', 'room_m') for st in ('use', 'system', 'frame')}

HERO_ALT = {
    'use': {'window': 'Pencil drawing of a room with a sunny window. On the wall, five wooden dowels on band wall clamps '
                      'hold a baseball cap hanging by its strap, a tote and keys on hooks, a shelf with books and a leafy '
                      'plant, a tennis and a squash racket in their holder and a floor pump standing in its holder.',
            'h2': 'Pencil drawing of a wall beside an interior door: five wooden dowels on band wall clamps hold a baseball '
                  'cap hanging by its strap, a tote and keys on hooks, a shelf with books and a leafy plant, a tennis and '
                  'a squash racket in their holder and a floor pump hanging in its holder, clear of the floor.'}[scenes.HERO],
    'system': 'The same wall with only the system: dowels, band wall clamps, hook clamps with their hooks, the shelf '
              'brackets, the Ring holder and the U holder.',
    'frame': 'The same wall with only the frame: five wooden dowels on their band wall clamps.',
}
HERO_CAP = {'use': 'In use: what the wall holds.', 'system': 'The system: our parts only.', 'frame': 'The frame: dowels on wall clamps.'}
LABELS = {'yours': 'Yours<small>Open source.<br>Make yours.</small>'}   # the one label left on the page


def picture(state, cls, eager):
    h = META['hero']
    d, m = h[f'room-{state}'], h[f'room_m-{state}']
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (f'<picture class="s s-{state}">'
            f'<source media="(max-width: 760px)" srcset="assets/svg/hero-room_m-{state}.svg" width="{m["w"]}" height="{m["h"]}">'
            f'<img src="assets/svg/hero-room-{state}.svg" width="{d["w"]}" height="{d["h"]}" {load} decoding="async" '
            f'alt="{HERO_ALT[state]}"></picture>')


def tags(name, cls):
    """the open "?" head's label: under it on the wide drawing, beside it (left, right-aligned) on the tall one"""
    m = META[name]
    if cls == 'wide':
        x, y = m['labels']['yours']
        li = f'<li style="left:{x}%;top:{y}%">{LABELS["yours"]}</li>'
    else:
        x0, y0, x1, y1 = m['yours_box']
        li = f'<li class="side" style="left:{x0 - 1.5:.2f}%;top:{(y0 + y1) / 2:.2f}%">{LABELS["yours"]}</li>'
    return f'<ul class="tags {cls}" aria-hidden="true">{li}</ul>'


DESCRIPTION = 'Wooden dowels on the wall and one printed clamp for everything you hang on them. Drawn from the CAD.'
SOCIAL_ALT = ('Pencil drawing of a wall beside a door: five wooden dowels on wall clamps hold a cap, a tote, keys, '
              'a shelf with books and a plant, two rackets and a floor pump.')


# A page of the site whose stylesheet fails to load (the site updated while it loaded, or the connection dropped) stays
# readable, unstyled, and says one line at its top, as the generator page does; these pages hand nothing over, so that is
# all. An inline script before the stylesheet listens on the document's capture phase (a link's error does not bubble,
# but passes the document on its way): no event-handler attribute.
SHEET_GONE = ("<script>document.addEventListener('error',function(e){var t=e.target;if(!t||t.tagName!=='LINK'||t.rel!=='stylesheet')return;"
              "(function s(){var b=document.body;if(!b)return document.addEventListener('DOMContentLoaded',s);"
              "if(document.getElementById('gone'))return;var p=document.createElement('p');p.id='gone';p.setAttribute('role','alert');"
              "p.textContent=\"This page didn't load completely. Reload it.\";b.insertBefore(p,b.firstChild)})()},true)</script>")


def sheet(href):
    return f'{SHEET_GONE}\n<link rel="stylesheet" href="{href}">'


def icons(base):
    """the favicon (pipeline/site_images.py): the tab's drawing (ico, svg) and the home screen's (png)"""
    return (f'<link rel="icon" href="{base}favicon.ico" sizes="32x32">\n'
            f'<link rel="icon" href="{base}favicon.svg" type="image/svg+xml">\n'
            f'<link rel="icon" href="{base}icon-192.png" type="image/png" sizes="192x192">\n'
            f'<link rel="apple-touch-icon" href="{base}apple-touch-icon.png">')


def png_size(rel):
    b = (SITE / rel).read_bytes()[:24]
    return int.from_bytes(b[16:20], 'big'), int.from_bytes(b[20:24], 'big')


def social(path, title, description):
    """the canonical address and the social preview (assets/social.png, pipeline/site_images.py), absolute"""
    o = SETTINGS['origin']
    w, h = png_size('assets/social.png')
    return (f'<link rel="canonical" href="{o}{path}">\n'
            f'<meta property="og:type" content="website">\n'
            f'<meta property="og:site_name" content="dowels.prepor.dev">\n'
            f'<meta property="og:title" content="{title}">\n'
            f'<meta property="og:description" content="{description}">\n'
            f'<meta property="og:url" content="{o}{path}">\n'
            f'<meta property="og:image" content="{o}/assets/social.png">\n'
            f'<meta property="og:image:width" content="{w}">\n'
            f'<meta property="og:image:height" content="{h}">\n'
            f'<meta property="og:image:alt" content="{SOCIAL_ALT}">\n'
            f'<meta name="twitter:card" content="summary_large_image">')


def header(base):
    return (f'<header class="top">\n'
            f'  <a class="wm" href="{base or "./"}" aria-label="dowels.prepor.dev, home">dowels<span>.prepor.dev</span></a>\n'
            f'  <nav aria-label="Main"><a href="{base}#build">Build it</a><a class="cta" href="{base}generator/">Generator</a></nav>\n'
            f'</header>')


def footer(base, here=''):
    """the site's footer; the build links "Open source." to the source when site.json names one (generator/demo/serve.mjs)"""
    lic = '<a href="./" aria-current="page">Licences</a>' if here == 'licences' else f'<a href="{base}licences/">Licences</a>'
    return (f'<footer class="foot">\n'
            f'  <p class="wm">dowels<span>.prepor.dev</span></p>\n'
            f'  <nav aria-label="Next"><a href="{base}generator/">Generator &rarr;</a><a href="{base}#build">Build it &uarr;</a>{lic}</nav>\n'
            f'  <p class="cap">Open source. Every drawing here is generated from the CAD.</p>\n'
            f'</footer>')


def index():
    xw, xwm, xh, xhm = META['xwall'], META['xwall_m'], META['xhook'], META['xhook_m']
    fw, ft, pr = META['family-wide'], META['family-tall'], META['print']
    hero_d = META['hero']['room-use']
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>dowels.prepor.dev</title>
<meta name="description" content="{DESCRIPTION}">
{social('/', 'Wooden dowels on the wall. One clamp takes the rest.', DESCRIPTION)}
{icons('')}
<link rel="preload" href="assets/fonts/InstrumentSerif-Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="assets/fonts/GeistMono.woff2" as="font" type="font/woff2" crossorigin>
{sheet('assets/site.css')}
<script>
  // one quiet fade-in per drawing, never with reduced motion; nothing on this page touches scrolling
  if (matchMedia('(prefers-reduced-motion: no-preference)').matches) document.documentElement.classList.add('fx');
</script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{header('')}

<main id="main">
  <section class="hero" aria-labelledby="h1">
    <h1 id="h1">Wooden dowels on the wall. <i>One clamp</i> takes the rest.</h1>
    <p class="lede">A wall system you print yourself.</p>

    <figure class="hero-fig reveal">
      <div class="stack" id="hero-stack" style="aspect-ratio:{hero_d['w']}/{hero_d['h']}">
        {picture('use', 's-use', True)}
        <noscript class="alt-states">{picture('system', 's-system', False)}{picture('frame', 's-frame', False)}</noscript>
      </div>
    </figure>

    <fieldset class="seg">
      <legend class="sr">Show the wall</legend>
      <input class="st" type="radio" name="state" id="st-use" value="use" checked><label for="st-use">In use</label>
      <input class="st" type="radio" name="state" id="st-system" value="system"><label for="st-system">The system</label>
      <input class="st" type="radio" name="state" id="st-frame" value="frame"><label for="st-frame">The frame</label>
    </fieldset>
    <p class="sr" id="hero-status" role="status" aria-live="polite"></p>
  </section>

  <section class="sec" id="build" aria-labelledby="h2">
    <div class="head"><span class="idx">02</span><h2 id="h2">Every screw, in the order it goes in.</h2></div>
    <figure class="fig reveal">
      <picture>
        <source media="(max-width: 760px)" srcset="assets/svg/xwall_m.svg" width="{xwm['w']}" height="{xwm['h']}">
        <img src="assets/svg/xwall.svg" width="{xw['w']}" height="{xw['h']}" loading="lazy" decoding="async"
             alt="Exploded sketch of the band wall clamp along its screw axis: the wall in section with the plug in its drilled hole, the support and its two M4 nuts, the threaded wall screw, the dowel, the front with its two M4 bolts, and the cover.">
      </picture>
    </figure>
    <figure class="fig reveal">
      <picture>
        <source media="(max-width: 760px)" srcset="assets/svg/xhook_m.svg" width="{xhm['w']}" height="{xhm['h']}">
        <img src="assets/svg/xhook.svg" width="{xh['w']}" height="{xh['h']}" loading="lazy" decoding="async"
             alt="Exploded sketch of the hook clamp: the rear half and its two M4 nuts behind the dowel, the front half and its two M4 bolts, the cover, the J hook dropping into the slot from above with its M3 nut, and the M3 lock screw from below.">
      </picture>
    </figure>
  </section>

  <section class="sec" aria-labelledby="h3">
    <div class="head"><span class="idx">03</span><h2 id="h3">One clamp. Every head slides in.</h2></div>
    <figure class="fig family reveal">
      <picture>
        <source media="(max-width: 760px)" srcset="assets/svg/family-tall.svg" width="{ft['w']}" height="{ft['h']}">
        <img src="assets/svg/family-wide.svg" width="{fw['w']}" height="{fw['h']}" loading="lazy" decoding="async"
             alt="One hook clamp on a dowel in the middle. Around it, every head that slides into its slot: J hook, deep J hook, Horn, Soft J, Ring holder, U holder and the shelf bracket with its two adapters, and an open head with a question mark, labelled: Yours. Open source. Make yours.">
      </picture>
      {tags('family-wide', 'wide')}
      {tags('family-tall', 'tall')}
    </figure>
  </section>

  <section class="sec" aria-labelledby="h4">
    <div class="head"><span class="idx">04</span><h2 id="h4">Prints without supports.</h2></div>
    <figure class="fig reveal">
      <img src="assets/svg/print.svg" width="{pr['w']}" height="{pr['h']}" loading="lazy" decoding="async"
           alt="The printed parts standing on a print bed in their print poses, drawn as their printed layers.">
    </figure>
  </section>

  <section class="sec" aria-labelledby="h5">
    <div class="head"><span class="idx">05</span><h2 id="h5"><a href="generator/">Generator &rarr;</a></h2></div>
    <p class="lede">The printed parts as STL or STEP files, for your dowel size.</p>
  </section>
</main>

{footer('')}

<script src="assets/site.js" defer></script>
</body>
</html>
"""


def small_page(title, description, path, main, here=''):
    """a page of the site beside the main one: its header and footer, root-relative addresses (404.html is served at
    any depth), the site's stylesheet, no script"""
    head = (f'<meta name="description" content="{description}">\n{social(path, title, description)}\n' if path
            else '<meta name="robots" content="noindex">\n')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · dowels.prepor.dev</title>
{head}{icons('/')}
{sheet('/assets/site.css')}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{header('/')}

<main id="main">
{main}
</main>

{footer('/', here)}
</body>
</html>
"""


def page404():
    """any address the site does not have (Cloudflare Pages serves it with status 404): one line leads back"""
    return small_page('Not found', '', '', """  <section class="hero" aria-labelledby="h1">
    <h1 id="h1">Nothing at this address.</h1>
    <p class="lede"><a href="/">Back to the wall &rarr;</a></p>
  </section>""")


def licences():
    """the licences page; the build puts the site's own terms and what it ships from others where <!--notices--> is"""
    return small_page('Licences', 'The licences of this site and of everything it ships from others.', '/licences/',
                      """  <section class="hero" aria-labelledby="h1">
    <h1 id="h1">Licences</h1>
    <p class="lede">This site's own terms, and what it ships from others under theirs.</p>
  </section>
<!--notices-->""", here='licences')


def robots():
    return f'User-agent: *\nAllow: /\n\nSitemap: {SETTINGS["origin"]}/sitemap.xml\n'


def sitemap():
    urls = ''.join(f'  <url><loc>{SETTINGS["origin"]}{p}</loc></url>\n' for p in ('/', '/generator/', '/licences/'))
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


def render():
    """every file page.py writes: {path under web/: text}"""
    return {'index.html': index(), '404.html': page404(), 'licences/index.html': licences(), 'robots.txt': robots(),
            'sitemap.xml': sitemap()}


def main(out_dir=SITE):
    for rel, text in render().items():
        f = Path(out_dir) / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)


if __name__ == '__main__':
    t = time.time()
    out = sys.argv[1] if len(sys.argv) > 1 else SITE
    main(out)
    print(f'  [{time.time() - t:5.2f} s] {", ".join(FILES)} into {out}')

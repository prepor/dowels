"""page.py's output is the committed site files, byte for byte (check.sh): index.html, 404.html, licences/index.html,
robots.txt and sitemap.xml. A regeneration can't lose anything the pages have (page.py once
dropped the three ways into the generator and section 05).

    python pipeline/page_check.py

page.py renders in memory, never over the committed files. Negatives: the main page as page.py wrote it before (the
header's Generator link back to "Files"), a drawing 1 px wider in its metadata (the page follows the drawings), the
404 page without its way back, and another origin in site.json (the canonical address, the sitemap and robots.txt
follow it); each must differ. Prints the time of every step.
"""
import sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import page

T0 = time.time()


def first_difference(a, b):
    la, lb = a.splitlines(), b.splitlines()
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            return f'line {i + 1}: page.py {x.strip()[:90]!r}, committed {y.strip()[:90]!r}'
    return f'page.py {len(la)} lines, committed {len(lb)}'


def committed(rel):
    f = page.SITE / rel
    return f.read_text() if f.is_file() else None


def differences(files):
    return {rel: first_difference(text, committed(rel) or '') for rel, text in files.items() if text != committed(rel)}


t = time.time()
got = page.render()
ok = set(got) == set(page.FILES)
for rel in page.FILES:
    same = got.get(rel) == committed(rel)
    print(f'    page.py against {rel}: {"byte-identical" if same else "DIFFERENT, " + first_difference(got.get(rel, ""), committed(rel) or "")} '
          f'({len(got.get(rel, "").encode())} bytes)', flush=True)
    ok &= same
print(f'  [{time.time() - t:5.2f} s] page.py rendered {len(got)} files', flush=True)

t = time.time()
old = dict(got, **{'index.html': got['index.html'].replace('<a class="cta" href="generator/">Generator</a>', '<a href="#files">Files</a>')})
d = differences(old)
caught = 'index.html' in d
print(f'    negative, the header\'s Generator link back to "Files": {"caught, " + d["index.html"] if caught else "MISSED"}', flush=True)
ok &= caught and old['index.html'] != got['index.html']
page.META['xwall']['w'] += 1
d = differences(page.render())
page.META['xwall']['w'] -= 1
caught = 'index.html' in d
print(f'    negative, xwall.svg 1 px wider in its metadata: {"caught, " + d["index.html"] if caught else "MISSED"}', flush=True)
ok &= caught
gone = dict(got, **{'404.html': got['404.html'].replace('<p class="lede"><a href="/">Back to the wall &rarr;</a></p>\n', '')})
d = differences(gone)
caught = '404.html' in d
print(f'    negative, the 404 page without its way back: {"caught, " + d["404.html"] if caught else "MISSED"}', flush=True)
ok &= caught
origin = page.SETTINGS['origin']
page.SETTINGS['origin'] = 'https://dowels.example.org'
d = differences(page.render())
page.SETTINGS['origin'] = origin
caught = {'index.html', 'robots.txt', 'sitemap.xml', 'licences/index.html'} <= set(d)
print(f'    negative, another origin in site.json: {"caught in " + ", ".join(sorted(d)) if caught else "MISSED (" + ", ".join(sorted(d)) + ")"}', flush=True)
ok &= caught
print(f'  [{time.time() - t:5.2f} s] negatives', flush=True)
print(f'page check: {"OK" if ok else "FAIL"} ({time.time() - T0:.2f} s)')
sys.exit(0 if ok else 1)

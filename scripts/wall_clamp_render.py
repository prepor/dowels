"""Render the band wall clamp (README option B) from the real FreeCAD model. No GUI is opened.

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/wall_clamp_render.py

Under FreeCAD's Python this script reopens cad/wall-clamp/wall-clamp.FCStd (written by wall_clamp.py), places the
parts on one 1500 mm rod at the manifest rows, tessellates them and lays out the scenes; headless Blender then
renders them with the frame's renderer (scripts/render.py, Blender side). FreeCAD's Python composes two boards in
drawings/wall-clamp/: band-preview.png (whole rod and a close-up) and band-install.png (the installation steps); the
round family (then option B) was dropped on 2026-10-29 and its boards go with every run. Every number on them comes from
the manifest. Optional environment: DOWEL_SAMPLES=n (override samples).
"""
import json
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/wall-clamp'
DRAW = ROOT / 'drawings/wall-clamp'
BLENDER = '/Applications/Blender.app/Contents/MacOS/Blender'
FC_LIB = '/Applications/FreeCAD.app/Contents/Resources/lib'
FAMILIES = {'band': 'B'}             # README letter (2026-10-30: A screw, B band, C rail)


def main():
    sys.path.insert(0, FC_LIB)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import numpy as np
    import FreeCAD as A
    import Part
    import MeshPart
    import params as P

    V = A.Vector
    man = json.loads((CAD / 'manifest.json').read_text())
    assert man['build_source_sha256'] == hashlib.sha256((ROOT / 'scripts/wall_clamp.py').read_bytes()).hexdigest(), \
        'Stale wall clamp: run wall_clamp.py first'
    doc = A.openDocument(str(CAD / 'wall-clamp.FCStd'))       # the saved shapes; nothing to recompute
    part = lambda code: doc.getObject(man['parts'][code]['object']).Shape  # noqa: E731
    hw = lambda key: doc.getObject(man['hardware'][key]['object']).Shape  # noqa: E731
    cache = Path(tempfile.mkdtemp(prefix='dowel-wall-clamp-render-'))
    (cache / 'raw').mkdir()
    exported = set()

    def export(key, shape, fine=0.05):
        if key not in exported:
            m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=fine, AngularDeflection=0.12, Relative=False)
            pts, fac = m.Topology
            np.savez(cache / f'{key}.npz', v=np.array([[p.x, p.y, p.z] for p in pts], dtype=np.float32),
                     f=np.array(fac, dtype=np.int32))
            exported.add(key)
        return key

    def at(z, dy=0.0, dz=0.0):
        """Clamp-local -> global (wall y = 0, rod axis x = 0, z = 0 at the rod bottom), moved by dy / dz."""
        return list(A.Placement(V(0, P.AXIS_Y + dy, z + dz), A.Rotation()).toMatrix().A)

    rod = Part.makeCylinder(P.DOWEL_R, P.ROD_NOMINAL, V(0, P.AXIS_Y, 0))
    rod_item = dict(mesh=export('rod', rod, 0.03), m=list(A.Matrix().A), mat='pine', uv=dict(axis=[0.0, P.AXIS_Y], seed=2))
    scenes = []
    rs = float(os.environ.get('DOWEL_RES', '1'))

    def scene(name, items, cam, res, lights, wall=None, samples=96, notes=None, transparent=False, exposure=-0.6,
              world=(0.92, 0.92, 0.9, 0.15), cols=None):
        scenes.append(dict(name=name, items=items, camera=cam, res=[int(r * rs) for r in res], nominal=list(res),
                           cols=cols, transparent=transparent, lights=lights, wall=wall,
                           samples=int(os.environ.get('DOWEL_SAMPLES', samples)), world=world, notes=notes or [],
                           bed=None, bench=None, exposure=exposure))

    def studio(target, scale=1.0, key_from=(-1, 1, 1.2)):
        tx, ty, tz = target
        kx, ky, kz = key_from
        return [dict(type='AREA', loc=(tx + 1100 * kx * scale, ty + 1500 * ky * scale, tz + 1300 * kz * scale),
                     target=target, size=1600 * scale, energy=150 * scale ** 2),
                dict(type='AREA', loc=(tx - 1500 * kx * scale, ty + 1200 * scale, tz + 300 * scale),
                     target=target, size=2000 * scale, energy=45 * scale ** 2),
                dict(type='SUN', dir_from=(kx * 0.55, 0.9, 1.1), energy=0.7, angle=5.0)]

    WALL = dict(x0=-4000, x1=4000, z0=-3000, z1=5000)
    feeler = Part.makeBox(0.5, 30.0, 8.0, V(5.45, -15.25, -4.0)).fuse(          # a bent 0.5 mm blade (prop), its
        Part.makeBox(1.6, 0.5, 8.0, V(4.35, -15.75, -4.0)))                     # foot on the recess floor
    level = Part.makeBox(30, 20, 600, V(30, 2, 0))                              # spirit level (prop)
    for fam, letter in FAMILIES.items():
        f = man['families'][fam]
        cz = f['clamp_z']
        rows = list(cz.values())
        kit = 'm4'
        clamp = lambda z, dy_front=0.0, dy_cover=0.0, cover=True, front=True: (  # noqa: E731
            [dict(mesh=export(f['support'], part(f['support'])), m=at(z), mat='graphite')]
            + ([dict(mesh=export(f['front'], part(f['front'])), m=at(z, dy_front), mat='graphite')] +
               [dict(mesh=export(f'{kit}-bolt-{i}', hw(f'{kit}-bolt-{i}')), m=at(z, dy_front), mat='steel')
                for i in range(2)] if front else [])
            + ([dict(mesh=export(f['cover'], part(f['cover'])), m=at(z, dy_front + dy_cover), mat='graphite')]
               if cover else []))
        screw = lambda z: [dict(mesh=export('wall-screw', hw('wall-screw')), m=at(z), mat='steel')]  # noqa: E731
        whole = [rod_item] + [it for z in rows for it in clamp(z)] + \
            [dict(mesh=export(f['cap'], part(f['cap'])), m=at(cz['top']), mat='graphite')]
        # previews: front, 3/4, close-up of the top clamp and cap
        scene(f'{fam}-front', whole, dict(loc=(0, 3000, 760), target=(0, 0, 760), ortho=1620), (520, 1500),
              studio((0, 0, 760), 1.4), wall=WALL)
        scene(f'{fam}-3q', whole, dict(loc=(1900, 2200, 1350), target=(0, 20, 740), lens=50), (700, 1500),
              studio((0, 0, 760), 1.4), wall=WALL)
        top = cz['top']
        scene(f'{fam}-close', whole, dict(loc=(180, 260, top + 85), target=(0, 25, top + 4), lens=60), (900, 1500),
              studio((0, 25, top), 0.35), wall=WALL, cols=(250, 780), notes=[
                  dict(text='top cap', p=(0, P.AXIS_Y, top + f['capz']['top_z'] - 3), side='R'),
                  dict(text='cover (optional)', p=(14, P.AXIS_Y + man['parameters']['CoverFace'], top + 6), side='R'),
                  dict(text='slim front, 2 × M4 × 20', p=(21, P.AXIS_Y + 6, top - 8), side='L'),     # the camera sees +x
                  dict(text='wall support, SPAX 5 × 50', p=(22, 5, top - 4), side='L')])
        # installation steps
        mid = cz['middle']
        nuts = [dict(mesh=export(f'{kit}-nut-{i}', hw(f'{kit}-nut-{i}')), m=at(0, -26), mat='steel') for i in range(2)]
        scene(f'{fam}-i1', [dict(mesh=export(f['support'], part(f['support'])), m=at(0), mat='graphite')] + nuts,
              dict(loc=(-70, -150, 95), target=(0, 6, 0), lens=60), (900, 1000), studio((0, 0, 0), 0.25, (-1, -1, 1.2)),
              cols=(260, 640), transparent=True, world=(1, 1, 1, 0.5), notes=[dict(text='M4 nuts into the wall face', p=(-16.5, -26 + P.AXIS_Y - 15, 0), side='L'),
                                      dict(text='support, wall face up', p=(10, 0.5, -16), side='R')])
        marks = Part.makeCompound([Part.makeCylinder(P.WALL_HOLE_D / 2, 0.3, V(0, 0, z), V(0, 1, 0))
                                   for z in (cz['bottom'], mid)])
        scene(f'{fam}-i2', clamp(cz['top'], front=False, cover=False) + screw(cz['top']) +
              [dict(mesh=export('marks', marks), m=list(A.Matrix().A), mat='hole'),
               dict(mesh=export('level', level), m=at(mid - 300, -P.AXIS_Y), mat='tool')],
              dict(loc=(900, 2300, 900), target=(0, 0, 760), lens=50), (900, 1000), studio((0, 0, 760), 1.4),
              wall=WALL, cols=(250, 640), notes=[
                  dict(text='top support first', p=(-20, 10, cz['top']), side='L'),
                  dict(text=f"{cz['top'] - mid:g} mm below: middle", p=(0, 0.3, mid), side='L'),
                  dict(text=f"{cz['top'] - cz['bottom']:g} mm below: bottom", p=(0, 0.3, cz['bottom']), side='L'),
                  dict(text='plumb with a level', p=(45, 22, mid), side='R')])
        scene(f'{fam}-i3', clamp(mid, front=False, cover=False) + screw(mid) +
              [dict(mesh=export('feeler', feeler), m=at(mid), mat='feeler')],
              dict(loc=(55, 140, mid + 40), target=(0, 8, mid), lens=70), (900, 1000), studio((0, 10, mid), 0.25),
              wall=WALL, cols=(250, 640), notes=[
                  dict(text='0.5 mm feeler must not go under', p=(5.6, 6.0, mid + 4), side='L'),
                  dict(text='SPAX 5 × 50 head', p=(-3, 8.4, mid), side='R')])
        scene(f'{fam}-i4', [rod_item] + [it for z in rows for it in clamp(z, 40.0 if z == mid else 0.0, cover=False)],
              dict(loc=(320, 520, mid + 220), target=(0, 25, mid), lens=50), (900, 1000), studio((0, 10, mid), 0.5),
              wall=WALL, cols=(250, 640), notes=[
                  dict(text='front over the rod', p=(0, P.AXIS_Y + 40 + 15, mid + 15), side='R'),
                  dict(text='2 bolts + nuts: snug only', p=(16.5, P.AXIS_Y + 40 + 4, mid - 16), side='L')])
        scene(f'{fam}-i5', [rod_item] + clamp(top, 0.0, 25.0) +
              [dict(mesh=export(f['cap'], part(f['cap'])), m=at(top, 0, 25), mat='graphite')],
              dict(loc=(240, 380, top + 160), target=(0, 25, top + 10), lens=55), (900, 1000), studio((0, 10, top), 0.4),
              wall=WALL, cols=(250, 640), notes=[
                  dict(text='cover: press on', p=(0, P.AXIS_Y + 25 + man['parameters']['CoverFace'], top), side='L'),
                  dict(text='cap: top end only', p=(0, P.AXIS_Y, top + 25 + f['capz']['top_z']), side='R')])
    A.closeDocument(doc.Name)

    (cache / 'scenes.json').write_text(json.dumps(dict(scenes=scenes, textures=str(ROOT / 'drawings/textures'))))
    cmd = [BLENDER, '-b', '--factory-startup', '-noaudio', '--python', str(ROOT / 'scripts/render.py'), '--', str(cache)]
    print('Blender:', len(scenes), 'scenes', flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    log = res.stdout + res.stderr
    (cache / 'blender.log').write_text(log)
    if res.returncode != 0 or 'RENDER_FAILED' in log:
        print(log[-4000:])
        raise SystemExit('Blender failed; cache kept at ' + str(cache))
    compose(cache, man, P)
    if os.environ.get('DOWEL_KEEP_CACHE'):
        print('cache:', cache)
    else:
        shutil.rmtree(cache)


def compose(cache, man, P):
    from PIL import Image, ImageDraw, ImageFont
    raw = cache / 'raw'
    FONT = '/System/Library/Fonts/Avenir Next.ttc'
    PAPER, INK, MUTED, LINE = (246, 244, 239), (38, 36, 33), (112, 108, 100), (120, 116, 108)
    scn = {sc['name']: sc for sc in json.loads((cache / 'scenes.json').read_text())['scenes']}

    def font(size, weight='regular'):
        return ImageFont.truetype(FONT, size, index={'regular': 7, 'medium': 5, 'demi': 2, 'bold': 0}[weight])

    def load(name):
        im = Image.open(raw / f'{name}.png').convert('RGBA')
        bg = Image.new('RGBA', im.size, PAPER + (255,))
        return Image.alpha_composite(bg, im).convert('RGB')

    def wrap(s, size, width, weight='regular'):
        f, d = font(size, weight), ImageDraw.Draw(Image.new('RGB', (8, 8)))
        lines, cur = [], ''
        for w in s.split(' '):
            trial = (cur + ' ' + w).strip()
            if cur and d.textlength(trial, font=f) > width:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        return lines + [cur]

    def annotate(im, name, size=24):
        """Leader labels in two columns (scene 'cols', nominal px), spread so they never overlap (as render.py)."""
        sc = scn[name]
        k = im.width / sc['nominal'][0]
        notes = json.loads((raw / f'{name}.json').read_text())
        xl, xr = [c * k for c in (sc.get('cols') or (sc['nominal'][0] * 0.2, sc['nominal'][0] * 0.8))]
        d = ImageDraw.Draw(im)
        f = font(int(size * k), 'medium')
        h, pad = size * k * 1.5, 9 * k
        gap, margin = h * 1.3, 12 * k
        for side, xc in (('L', xl), ('R', xr)):
            group = sorted([n for n in notes if n.get('side', 'R') == side], key=lambda n: n['px'][1])
            widest = max([d.textlength(n['text'], font=f) for n in group] or [0]) + 2 * pad
            if widest + margin > im.width:
                raise SystemExit(f'{name}: label too wide for the image')
            xc = max(xc, widest + margin) if side == 'L' else min(xc, im.width - widest - margin)
            ys = []
            for n in group:
                y = max(n['px'][1], h)
                if ys and y < ys[-1] + gap:
                    y = ys[-1] + gap
                ys.append(y)
            lim = im.height - h
            for i in range(len(ys) - 1, -1, -1):
                ys[i] = min(ys[i], lim)
                lim = ys[i] - gap
            for n, y in zip(group, ys):
                ax, ay = n['px']
                w = d.textlength(n['text'], font=f)
                sgn = 1 if side == 'L' else -1
                d.line([(ax, ay), (xc + sgn * 28 * k, y), (xc, y)], fill=LINE, width=max(1, round(2 * k)))
                d.ellipse([ax - 4.5 * k, ay - 4.5 * k, ax + 4.5 * k, ay + 4.5 * k], fill=INK)
                x0 = xc - w - 2 * pad if side == 'L' else xc
                d.rounded_rectangle([x0, y - h / 2, x0 + w + 2 * pad, y + h / 2], radius=7 * k,
                                    fill=(251, 250, 247), outline=(214, 209, 199), width=max(1, round(k)))
                d.text((x0 + pad, y - h / 2 + 0.13 * h), n['text'], font=f, fill=INK)

    def text_block(d, xy, paras, size, width, gap=1.55):
        x, y = xy
        for t, muted in paras:
            for ln in wrap(t, size, width, 'demi' if muted is None else 'regular'):
                d.text((x, y), ln, font=font(size, 'demi' if muted is None else 'regular'), fill=MUTED if muted else INK)
                y += int(size * gap)
            y += int(size * 0.6)
        return y

    DRAW.mkdir(parents=True, exist_ok=True)
    for stale in DRAW.glob('*.png'):
        stale.unlink()
    foot = 'CAD renders of the native FreeCAD model (scripts/wall_clamp.py) · unprinted, untested, no load rating'
    for fam, letter in FAMILIES.items():
        f, cz = man['families'][fam], man['families'][fam]['clamp_z']
        shape = '46 × 28 band, R8 corners'
        views = [load(f'{fam}-front'), load(f'{fam}-3q'), load(f'{fam}-close')]
        annotate(views[2], f'{fam}-close')
        hgt = max(v.height for v in views)
        W = sum(v.width for v in views) + 40 * 4
        paras = [(f'Option {letter}: three identical wall clamps hold the rod, at z {cz["bottom"]:g} / {cz["middle"]:g} / '
                  f'{cz["top"]:g} mm above its bottom end. Each is a wall support screwed to the wall with one SPAX pan '
                  'head 5 × 50 into a fischer DuoPower 6 × 30 under the rod, and a slim front that closes over the rod with '
                  'two M4 × 20 into captive nuts held by crush ribs. No hole in the rod.', False),
                 ('The rod hangs on the clamps\' friction alone: no seat, no stop. Untested and unrated: do a pull-down '
                  'test before loading it.', True)]
        lines_h = 30 * 1.55 * sum(len(wrap(t, 26, W - 140)) for t, _ in paras) + 80
        b = Image.new('RGB', (W, 190 + hgt + 60 + int(lines_h) + 60), PAPER)
        d = ImageDraw.Draw(b)
        d.text((70, 48), f'Wall clamp, option {letter}: {shape}', font=font(50, 'demi'), fill=INK)
        d.text((70, 120), 'One 1500 mm rod, three identical wall clamps, the cover on each front and the cap on the top '
                          'end', font=font(26), fill=MUTED)
        x = 40
        for v, cap in zip(views, ('Front, from the room', '3/4 view', 'Top clamp and cap')):
            b.paste(v, (x, 190))
            d.text((x + 4, 190 + hgt + 12), cap, font=font(24, 'demi'), fill=INK)
            x += v.width + 40
        y = text_block(d, (70, 190 + hgt + 70), paras, 26, W - 140)
        d.text((70, y + 6), foot, font=font(22), fill=MUTED)
        b.save(DRAW / f'{fam}-preview.png', optimize=True)
        print(f'wrote drawings/wall-clamp/{fam}-preview.png', flush=True)

        top, mid, bot = cz['top'], cz['middle'], cz['bottom']
        steps = [(f'{fam}-i1', '1  Nuts into the supports', 'On the bench: drop each nut into its shaft in the wall '
                                                             'face, catch it on an M4 × 20 from the front and turn it '
                                                             'onto its roof over the crush ribs. Bolt out: the nuts '
                                                             'stay, even shaken upside down.'),
                 (f'{fam}-i2', '2  Top support first', f'Drill Ø6 × 50 square to the wall (within ~3°), plug flush, '
                                                       f'screw the top support on. Mark the middle {top - mid:g} mm '
                                                       f'and the bottom {top - bot:g} mm below it (±2 mm), plumb.'),
                 (f'{fam}-i3', '3  Check every head', 'Screw each support on by hand. A narrow or bent 0.5 mm feeler '
                                                      'must not slide under the screw head anywhere round its rim.'),
                 (f'{fam}-i4', '4  Rod in, fronts on', 'Hold the rod with its top 2–10 mm (6 nominal) above the top '
                                                       'clamp. Fronts on, two bolts each; snug top and bottom, then '
                                                       'the middle. Snug only: no torque target.'),
                 (f'{fam}-i5', '5  Covers and cap', 'Press each cover on, notch down, until it sits on the front. '
                                                   'The cap goes on the top end only.')]
        ims = [load(n) for n, _, _ in steps]
        for im, (n, _, _) in zip(ims, steps):
            annotate(im, n, size=26)
        cw, ch = ims[0].size
        cell = ch + 230
        W = 3 * cw + 4 * 30
        b = Image.new('RGB', (W, 190 + 2 * cell + 120), PAPER)
        d = ImageDraw.Draw(b)
        d.text((70, 48), f'Installing option {letter}', font=font(50, 'demi'), fill=INK)
        d.text((70, 120), f'{shape}: no hole in the rod; one SPAX 5 × 50 per support; the rod held by clamp grip only',
               font=font(26), fill=MUTED)
        for k, (im, (_, t, sub)) in enumerate(zip(ims, steps)):
            x = 30 + (k % 3) * (cw + 30)
            y = 190 + (k // 3) * cell
            b.paste(im, (x, y))
            d.text((x + 6, y + ch + 14), t, font=font(30, 'demi'), fill=INK)
            for j, ln in enumerate(wrap(sub, 24, cw - 12)):
                d.text((x + 6, y + ch + 60 + j * 32), ln, font=font(24), fill=MUTED)
        x, y = 30 + 2 * (cw + 30), 190 + cell
        d.rounded_rectangle([x, y, x + cw, y + ch + 200], radius=20, fill=(240, 236, 228), outline=(206, 202, 194),
                            width=3)
        text_block(d, (x + 30, y + 30), [
            ('6  Pull-down test before loading', None),
            ('Hang a known load on the rod for a set time and mark the rod at each clamp: write down the load, the time '
             'and any slip. The grip is untested and there is no rating; 0.25 N·m is an estimate, not a target.', True),
            ('If a rod slips, retighten that clamp (snug).', False),
            ('Keep hooks clear of the wall clamps: see the README for the room above and below each one.', True)],
            26, cw - 60)
        d.text((70, 190 + 2 * cell + 40), foot, font=font(22), fill=MUTED)
        b.save(DRAW / f'{fam}-install.png', optimize=True)
        print(f'wrote drawings/wall-clamp/{fam}-install.png', flush=True)


if __name__ == '__main__':
    main()

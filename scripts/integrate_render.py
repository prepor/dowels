"""Render the integrated wall, frame plus accessories, from the real CAD. No GUI is opened.

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/integrate_render.py

Under FreeCAD's Python this script reopens both native models, places the
accessories exactly as cad/integration/layout.json (written and checked by
integrate.py), builds the in-use props as simple solids and checks them clear
of the product, tessellates everything and runs `Blender -b` on this file.
Under Blender it renders with the accessories' visual language: Cycles, AgX,
-2 EV, photographic pine, graphite and stone plastics, a warm wall with a
camera-only backdrop fill. It measures each material's rendered brightness
with the accessories' method and gates it on the same bands. FreeCAD's Python
then composes drawings/hero-wall-accessories.png, options-board.png and
in-use-closeup.png and writes cad/integration/renders.json. The options
board also shows the two wall-clamp mounts (README options B and C)
from cad/wall-clamp/wall-clamp.FCStd and cad/rail-clamp/, and the deep J hook.
"""
import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
DRAW = ROOT / 'drawings'
OUT = ROOT / 'cad/integration'
TEXTURES = DRAW / 'textures'          # ambientCG Wood096 pine (CC0), LICENSE.json beside it
BLENDER = '/Applications/Blender.app/Contents/MacOS/Blender'
FC_LIB = '/Applications/FreeCAD.app/Contents/Resources/lib'
OUTPUTS = ['hero-wall-accessories', 'options-board', 'in-use-closeup']
# Rendered-colour gates as in accessories_render.py (median Rec.709 luminance, 0-255); the rods are now pale
# pine, so they get a pine band instead of the accessories' oak band. 'frame'
# is the same stone material on the frame parts (end caps, dots, support edges): small, recessed
# behind the rods and partly shaded, so it gets its own band and must read warm (R > B).
TARGETS = dict(wall=(200, 215), graphite=(50, 85), pine=(120, 195), stone=(155, 205), frame=(130, 205))
PINE_MM = 450.0         # photographic pine tile size on the rods, as the oak tile in the accessory renders
PROP_COLOURS = {'towel': (.30, .105, .055), 'towel stripe': (.72, .66, .55), 'canvas': (.62, .53, .38),
                'rope': (.70, .64, .53)}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ====================================================================== FreeCAD side
def freecad_main():
    sys.path.insert(0, FC_LIB)
    sys.path.insert(0, str(SCRIPTS))
    import numpy as np
    import FreeCAD as A
    import Part
    import MeshPart
    import params as P

    V = A.Vector
    checks = json.loads((OUT / 'checks.json').read_text())
    assert checks['status'] == 'PASS', 'Run integrate.py first: its checks must pass'
    assert checks['inputs']['integrate'] == sha(SCRIPTS / 'integrate.py') and \
        checks['inputs']['params'] == sha(SCRIPTS / 'params.py') and \
        checks['inputs']['frame_model'] == sha(ROOT / 'cad/dowel-wall-storage.FCStd') and \
        checks['inputs']['accessories_model'] == sha(ROOT / 'cad/accessories/accessories.FCStd') and \
        checks['inputs'].get('wall_clamp_model') == sha(ROOT / 'cad/wall-clamp/wall-clamp.FCStd') and \
        checks['inputs'].get('rail_clamp_manifest') == sha(ROOT / 'cad/rail-clamp/manifest.json'), \
        'Stale integration: rerun integrate.py'
    for t in json.loads((TEXTURES / 'LICENSE.json').read_text())['files']:
        assert sha(TEXTURES / t['file']) == t['sha256'], 'Pine texture hash mismatch'
    layout = json.loads((OUT / 'layout.json').read_text())
    model = json.loads((ROOT / 'cad/model.json').read_text())
    manifest = json.loads((ROOT / 'cad/accessories/manifest.json').read_text())
    fdoc = A.openDocument(str(ROOT / 'cad/dowel-wall-storage.FCStd'))
    fdoc.recompute()
    adoc = A.openDocument(str(ROOT / 'cad/accessories/accessories.FCStd'))
    adoc.recompute()
    acc_obj = {c: r['object'] for c, r in manifest['parts'].items()}
    acc_obj.update({c: r['object'] for c, r in manifest['hardware'].items()})
    wall_manifest = json.loads((ROOT / 'cad/wall-clamp/manifest.json').read_text())
    rail_manifest = json.loads((ROOT / 'cad/rail-clamp/manifest.json').read_text())
    rail_pieces = {code: Part.read(str(ROOT / r['step'])) for code, r in rail_manifest['parts'].items() if 'spec' in r}
    wdoc = A.openDocument(str(ROOT / 'cad/wall-clamp/wall-clamp.FCStd'))      # saved shapes, nothing to recompute
    cache = Path(tempfile.mkdtemp(prefix='dowel-v3-integrate-render-'))
    exported = set()

    def export(key, shape, defl=0.05):
        if key not in exported:
            m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=defl, AngularDeflection=0.12, Relative=False)
            pts, fac = m.Topology
            np.savez(cache / f'{key}.npz', v=np.array([[p.x, p.y, p.z] for p in pts], dtype=np.float32),
                     f=np.array(fac, dtype=np.int32))
            exported.add(key)
        return key

    def mtx(pl):
        return list(pl.toMatrix().A)

    def frame_items(variant, plastic):
        items = []
        for rec in model['assemblies'][variant]:
            n = rec['name']
            if any(k in n for k in ('_plug_', '_tape_', '_screw_')):
                continue        # in the wall, behind the supports, under the dots and caps
            src = fdoc.getObject(rec['source'])
            item = dict(mesh=export('frame-' + rec['source'], src.Shape), m=mtx(fdoc.getObject(n).LinkPlacement),
                        mat='pine' if '_dowel_' in n else plastic)
            if '_dowel_' in n:
                item['uv'] = dict(axis=[0.0, P.AXIS_Y], circumference=math.pi * P.DOWEL_D, seed=int(n.rsplit('_', 1)[1]))
            items.append(item)
        return items

    def accessory_items(accs, plastic):
        items = []
        for a in accs:
            pl = A.Placement(V(a['x'], a['y'], a['z']), A.Rotation())
            for code in a['parts']:
                mat = plastic if code in manifest['parts'] else ('brass' if code == 'head-insert' else 'steel')
                items.append(dict(mesh=export('acc-' + code, adoc.getObject(acc_obj[code]).Shape), m=mtx(pl), mat=mat))
        return items

    # ---------------------------------------------------------------- in-use props (stand-ins)
    # Blender builds them as soft procedural meshes from these anchors and checks them against the
    # product meshes: no triangle overlap, nearest distance reported (renders.json).
    by_name = {a['name']: a for a in layout['accessories']}
    hook = adoc.getObject(acc_obj['hook-j']).Shape
    floor = []                          # the J hook's arm top at x = 0, clamp-local y 30...62
    for k in range(129):
        yl = 30 + 0.25 * k
        e = hook.common(Part.makeLine(V(0, yl, -30), V(0, yl, 6)))
        floor.append([yl, max(ed.BoundBox.ZMax for ed in e.Edges)])
    low = min(z for _, z in floor)
    flat = [y for y, z in floor if abs(z - low) < 1e-6]          # the flat arm floor, between root and tip
    yl = (flat[0] + flat[-1]) / 2       # the arm's section in the middle of its floor
    zs = sorted(z for ed in hook.common(Part.makeLine(V(0, yl, -30), V(0, yl, 6))).Edges
                for z in (ed.BoundBox.ZMin, ed.BoundBox.ZMax))
    xs = sorted(x for ed in hook.common(Part.makeLine(V(-30, yl, (zs[0] + zs[-1]) / 2),
                                                       V(30, yl, (zs[0] + zs[-1]) / 2))).Edges
                for x in (ed.BoundBox.XMin, ed.BoundBox.XMax))
    arm = dict(half_width=max(-xs[0], xs[-1]), top_z=zs[-1], bottom_z=zs[0], y=yl, floor_y=[flat[0], flat[-1]])
    t, p = by_name['hook-d2-upper'], by_name['hook-d5-upper']
    props = [dict(kind='tote', anchor=[t['x'], t['y'], t['z']], floor=floor, side_round=0.0, half_width=arm['half_width'],
                  rope_r=3.5, handles_y=[yl - 3.6, yl + 3.6], bag_y=yl),
             dict(kind='towel', anchor=[p['x'], p['y'], p['z']], arm=arm)]

    # ---------------------------------------------------------------- scenes
    scenes = []
    acc = layout['accessories']

    def scene(name, items, eye, target, span, size, k, lens=55, grid=8, gate=('wall', 'pine', 'graphite'),
              samples=128, props_=()):
        scenes.append(dict(name=name, items=items, eye=list(eye), target=list(target), span=span, size=list(size),
                           lens=lens, light_scale=k, grid=grid, gate=list(gate), props=list(props_),
                           samples=int(os.environ.get('DOWEL_SAMPLES', samples))))

    # Level, slightly off-axis cameras with long lenses keep the dowels vertical.
    hero_items = frame_items('spines', 'frame') + accessory_items(acc, 'graphite')
    scene('hero', hero_items, (-0.36, 1.0, 0.04), (200, 30, 756), 1180, (1500, 2100), 3.2, lens=70,
          gate=('wall', 'pine', 'graphite', 'frame'))
    opt = layout['options_layout']

    def wall_clamp_items(family):
        """README option B / C: the five rods held by wall clamps (support, slim front, cover, bolts; cap on top);
        for C ('rail') the rail pieces of each row instead of the band supports."""
        rail = family == 'rail'
        f = wall_manifest['families']['band' if rail else family]
        part = lambda code: wdoc.getObject(wall_manifest['parts'][code]['object']).Shape  # noqa: E731
        bolt = lambda k: wdoc.getObject(wall_manifest['hardware'][k]['object']).Shape  # noqa: E731
        items = []
        rows = rail_manifest['rows_z'] if rail else f['clamp_z']
        for code, piece in (rail_pieces.items() if rail else ()):
            for z in rows.values():
                items.append(dict(mesh=export('rail-' + code, piece), m=mtx(A.Placement(V(P.DOWEL_X[0], P.AXIS_Y, z),
                                                                                        A.Rotation())), mat='graphite'))
        for i, x in enumerate(P.DOWEL_X):
            rod = Part.makeCylinder(P.DOWEL_R, P.ROD_NOMINAL, V(x, P.AXIS_Y, 0))
            items.append(dict(mesh=export(f'wall-rod-{i}', rod), m=mtx(A.Placement()), mat='pine',
                              uv=dict(axis=[x, P.AXIS_Y], circumference=math.pi * P.DOWEL_D, seed=i + 1)))
            for row, z in rows.items():
                pl = mtx(A.Placement(V(x, P.AXIS_Y, z), A.Rotation()))
                for key in (() if rail else ('support',)) + ('front', 'cover') + (('cap',) if row == 'top' else ()):
                    items.append(dict(mesh=export('wall-' + f[key], part(f[key])), m=pl, mat='graphite'))
                for k in ('m4-bolt-0', 'm4-bolt-1'):
                    items.append(dict(mesh=export('wall-' + k, bolt(k)), m=pl, mat='steel'))
        return items

    cell_kw = dict(eye=(-0.42, 1.0, 0.06), target=(200, 34, 755), span=290, size=(720, 860), k=1.0)
    for mount, items, gate in (('a', frame_items('spines', 'frame'), ('wall', 'pine', 'frame')),
                               ('c', wall_clamp_items('band'), ('wall', 'pine', 'graphite')),
                               ('d', wall_clamp_items('rail'), ('wall', 'pine', 'graphite'))):
        scene(f'opt-mount-{mount}', items, cell_kw['eye'], cell_kw['target'], cell_kw['span'], cell_kw['size'],
              cell_kw['k'], lens=90, gate=gate, samples=96)
    # The deep column: the round clamp's option positions with hook-j-deep (integrate.py checks exactly this
    # arrangement in deep_hooks_layout_options_and_neighbours).
    deep = [dict(a, name=a['name'] + '-deep', head='hook-j-deep',
                 parts=[c + '-deep' if c == 'hook-j' else c for c in a['parts']]) for a in opt if a['base'] == 'clamp']
    for base in ('clamp', 'deep'):
        for colour in ('graphite', 'stone'):
            accs = deep if base == 'deep' else [a for a in opt if a['base'] == base]
            scene(f'opt-{base}-{colour}', frame_items('spines', 'frame') + accessory_items(accs, colour),
                  cell_kw['eye'], cell_kw['target'], cell_kw['span'], cell_kw['size'], cell_kw['k'], lens=90,
                  gate=('wall', 'pine', colour, 'frame'), samples=96)
    scene('in-use', hero_items, (-0.30, 1.0, 0.05), (205, 50, 1120), 760, (1500, 1800), 2.2, lens=70,
          gate=('wall', 'pine', 'graphite'), props_=props)
    (cache / 'scenes.json').write_text(json.dumps(dict(scenes=scenes, textures=str(TEXTURES), pine_mm=PINE_MM,
                                                       props=PROP_COLOURS)))
    only = os.environ.get('DOWEL_SCENES')
    print('Blender:', len(scenes), 'scenes' + (f' (subset {only})' if only else ''), flush=True)
    res = subprocess.run([BLENDER, '-b', '--factory-startup', '-noaudio', '--python', str(Path(__file__).resolve()),
                          '--', str(cache)], capture_output=True, text=True)
    log = res.stdout + res.stderr
    (cache / 'blender.log').write_text(log)
    if res.returncode != 0 or 'RENDER_FAILED' in log:
        print(log[-4000:])
        raise SystemExit('Blender failed; cache kept at ' + str(cache))
    record = measure_and_compose(cache, only)
    if os.environ.get('DOWEL_KEEP_CACHE'):
        print('cache:', cache)
    else:
        shutil.rmtree(cache)
    if record['status'] != 'PASS':
        print(json.dumps(record['brightness']['failures'], indent=2))
        raise SystemExit(1)


# ====================================================================== measurement and boards (PIL)
def measure_and_compose(cache, only):
    from PIL import Image, ImageDraw, ImageFont
    raw = cache / 'raw'
    scenes = {s['name']: s for s in json.loads((cache / 'scenes.json').read_text())['scenes']}
    brightness, failures = {}, []
    for name, sc in scenes.items():
        p = raw / f'{name}.png'
        if not p.exists():
            continue
        samples = json.loads((raw / f'{name}.samples.json').read_text())
        with Image.open(p) as im:
            px = im.convert('RGB')
            assert list(px.size) == samples['size'], 'Lighting sample dimensions'
            rows = {}
            for mat, points in samples['materials'].items():
                rgb = [px.getpixel(tuple(q)) for q in points]
                med = [statistics.median(c[i] for c in rgb) for i in range(3)]
                luma = sorted(.2126 * r + .7152 * g + .0722 * b for r, g, b in rgb)
                m = statistics.median(luma)
                lo, hi = TARGETS[mat]
                ok = lo <= m <= hi and (mat != 'pine' or (med[0] > med[1] + 8 and med[1] > med[2] + 8)) \
                    and (mat != 'frame' or med[0] > med[2])
                rows[mat] = dict(sample_count=len(rgb), median_rgb=med, median_luminance=round(m, 2),
                                 p10_luminance=round(luma[int(.1 * (len(luma) - 1))], 2),
                                 p90_luminance=round(luma[int(.9 * (len(luma) - 1))], 2), target_pass=ok)
                if not ok:
                    failures.append(dict(render=name, material=mat, measured=rows[mat]))
            for mat in sc['gate']:
                if mat not in rows or rows[mat]['sample_count'] < 20:
                    failures.append(dict(render=name, material=mat, error='fewer than 20 samples'))
            brightness[name] = rows
    prop_report = {}
    for name, sc in scenes.items():
        q = raw / f'{name}.props.json'
        if q.exists():
            for prop, row in json.loads(q.read_text()).items():
                prop_report[prop] = row
                if row['overlapping_triangles'] or row['nearest_product_mm'] <= 0.05:
                    failures.append(dict(render=name, prop=prop, error='stand-in prop touches the product', row=row))

    PAPER, INK, MUTED = (246, 244, 239), (38, 36, 33), (112, 108, 100)
    FONT = '/System/Library/Fonts/Avenir Next.ttc'

    def font(size, weight='regular'):
        return ImageFont.truetype(FONT, size, index={'regular': 7, 'medium': 5, 'demi': 2, 'bold': 0}[weight])

    def load(name):
        p = raw / f'{name}.png'
        return Image.open(p).convert('RGB') if p.exists() else None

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

    def caption(im, title, sub, foot):
        lines = wrap(sub, 26, im.width - 140)
        b = Image.new('RGB', (im.width, im.height + 150 + 38 * len(lines) + 40), PAPER)
        b.paste(im, (0, 0))
        d = ImageDraw.Draw(b)
        d.text((70, im.height + 36), title, font=font(46, 'demi'), fill=INK)
        for k, ln in enumerate(lines):
            d.text((70, im.height + 104 + 38 * k), ln, font=font(26), fill=MUTED)
        d.text((70, im.height + 104 + 38 * len(lines)), foot, font=font(22), fill=MUTED)
        return b

    def save(im, name):
        im.save(DRAW / f'{name}.png', optimize=True)
        print('wrote drawings/' + name + '.png', flush=True)

    foot = 'CAD renders of the native FreeCAD models · unprinted, untested, no load rating'
    layout = json.loads((OUT / 'layout.json').read_text())
    n = layout['bom']['layout_counts']
    im = load('hero')
    if im is not None:
        e = layout['extents']           # measured by integrate.py on the placed CAD
        rnd = n['clamp']
        save(caption(im, 'Dowel Wall Storage', f"Five Ø22 wooden rods on hidden warm-stone supports (option A) · "
                     f"{rnd} J hooks in graphite PLA-CF on M4 hook clamps · "
                     f"frame {e['frame_width_mm']:.0f} × {e['frame_height_mm']:.0f} mm; "
                     f"shown layout {e['layout_width_mm']:.0f} mm wide, {e['layout_depth_mm']:.0f} mm deep", foot),
             'hero-wall-accessories')
    cells = {name: load(name) for name in scenes if name.startswith('opt-')}
    if cells and all(v is not None for v in cells.values()):
        W, H = next(iter(cells.values())).size
        rows_ = [('Wall mount', [('opt-mount-a', 'A · screw through the rod', 'hidden supports; one screw each'),
                                 ('opt-mount-c', 'B · band wall clamp', '46 × 28 band; no hole in the rod'),
                                 ('opt-mount-d', 'C · rail clamp', 'band supports joined by a thin web')]),
                 ('Hooks, graphite', [('opt-clamp-graphite', 'Hook clamp', 'Ø46, M4; hook-j'),
                                      ('opt-deep-graphite', 'Deep J hook', '45 mm reach; hook clamp')]),
                 ('Hooks, stone', [('opt-clamp-stone', 'Hook clamp', 'warm-stone PETG'),
                                   ('opt-deep-stone', 'Deep J hook', 'warm-stone PETG')])]
        left, top, gap, head_h = 250, 230, 24, 96
        cols_n = max(len(c) for _, c in rows_)
        bw = left + cols_n * W + (cols_n - 1) * gap + 60
        notes = ['Same camera for every cell: the middle fixing row of rods 2–4. A: the hidden supports leave only the '
                 'stone dots in view; B and C: the wall clamps are the visible bands or rails (shown in graphite; '
                 'colour open). Hook cells sit on option A, two J hooks above the middle row and one below. The hook '
                 'clamp (M4) clamps on without drilling; the deep J '
                 'hook has 10 mm more reach on the same mounts. Next to a B or C wall clamp a hook needs more room than '
                 'these heights give (README).']
        lines = [ln for t in notes for ln in wrap(t, 25, bw - 140)]
        b = Image.new('RGB', (bw, top + 3 * (H + head_h) + 2 * gap + 60 + 40 * len(lines) + 90), PAPER)
        d = ImageDraw.Draw(b)
        d.text((70, 48), 'Options', font=font(50, 'demi'), fill=INK)
        d.text((70, 120), 'Wall mount A, B or C  ·  M4 hook clamp  ·  J hook 35 or 45 mm  ·  '
                          'graphite or stone',
               font=font(26), fill=MUTED)
        for r, (label, cols_) in enumerate(rows_):
            y0 = top + r * (H + head_h + gap)
            for k, ln in enumerate(wrap(label, 34, left - 90, 'demi')):
                d.text((70, y0 + head_h + H // 2 - 40 + 44 * k), ln, font=font(34, 'demi'), fill=INK)
            # Centre shorter rows so two hook choices do not imply an empty third slot.
            row_left = left + (cols_n - len(cols_)) * (W + gap) // 2
            for c, (name, title, sub) in enumerate(cols_):
                x = row_left + c * (W + gap)
                d.text((x + 4, y0), title, font=font(30, 'demi'), fill=INK)
                d.text((x + 4, y0 + 44), sub, font=font(24), fill=MUTED)
                b.paste(cells[name], (x, y0 + head_h))
        y = top + 3 * (H + head_h) + 2 * gap + 40
        for k, ln in enumerate(lines):
            d.text((70, y + 40 * k), ln, font=font(25), fill=MUTED)
        d.text((70, y + 40 * len(lines) + 16), foot, font=font(22), fill=MUTED)
        save(b, 'options-board')
    im = load('in-use')
    if im is not None:
        save(caption(im, 'In use', 'A rope-handled canvas tote on the upper J hook of rod 2 and a linen hand towel '
                     'hung by its loop on the upper J hook of rod 5 · simple stand-ins, checked clear of the product · '
                     'rods 90 mm apart', foot), 'in-use-closeup')
    record = dict(status='FAIL' if failures else 'PASS', source='FreeCAD models reopened; geometry unchanged in '
                  'Blender', renderer_source_sha256=sha(Path(__file__)), layout_sha256=sha(OUT / 'layout.json'),
                  camera='Perspective, near-level; 70 mm (wall, in use) and 90 mm (options) lenses to keep the '
                         'rods vertical', exposure_ev=-2, view_transform='AgX',
                  inputs=dict(wall_clamp_model=sha(ROOT / 'cad/wall-clamp/wall-clamp.FCStd')),
                  lighting='Accessory studio rig (raking key, soft fill, top softbox) scaled with the scene; '
                           'warm world; camera-only wall fill',
                  pine_texture=json.loads((TEXTURES / 'LICENSE.json').read_text())['asset'],
                  brightness=dict(method='As accessories_render.py: median display-referred Rec.709 luminance of '
                                         'a regular pixel grid classified by camera-ray material hits with 3-pixel '
                                         'neighbour agreement; captions excluded.',
                                  targets={k: list(v) for k, v in TARGETS.items()},
                                  pine_colour='Median R > G+8 and G > B+8', measurements=brightness,
                                  failures=failures),
                  props=prop_report, outputs=[f'drawings/{n}.png' for n in OUTPUTS],
                  limitations='Digital prototypes. Props are stand-ins. No physical fit, load or printing claims.')
    if not only:
        (OUT / 'renders.json').write_text(json.dumps(record, indent=2) + '\n')
    return record


# ====================================================================== Blender side
def blender_main(cache):
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector

    data = json.loads((cache / 'scenes.json').read_text())
    only = os.environ.get('DOWEL_SCENES')
    tex = Path(data['textures'])
    MM = 0.001

    def materials():
        mats = {}

        def material(name, color, roughness=.48, metal=0):
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            bs = mat.node_tree.nodes.get('Principled BSDF')
            bs.inputs['Base Color'].default_value = (*color, 1)
            bs.inputs['Roughness'].default_value = roughness
            bs.inputs['Metallic'].default_value = metal
            if name in ('graphite', 'stone', 'frame'):
                noise = mat.node_tree.nodes.new('ShaderNodeTexNoise')
                noise.inputs['Scale'].default_value = 950
                noise.inputs['Detail'].default_value = 2
                bump = mat.node_tree.nodes.new('ShaderNodeBump')
                bump.inputs['Strength'].default_value = .15
                bump.inputs['Distance'].default_value = .00008
                mat.node_tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
                mat.node_tree.links.new(bump.outputs['Normal'], bs.inputs['Normal'])
            mats[name] = mat
            return mat

        # Identical to accessories_render.py.
        material('graphite', (.055, .061, .059), .43)
        material('stone', (.63, .59, .51), .53)
        material('frame', (.63, .59, .51), .53)        # the same stone, measured separately on frame parts
        wall = material('wall', (.80, .78, .72), .78)
        nodes, links = wall.node_tree.nodes, wall.node_tree.links
        path = nodes.new('ShaderNodeLightPath')
        gain = nodes.new('ShaderNodeMath')
        gain.operation = 'MULTIPLY'
        gain.inputs[1].default_value = 3.8
        links.new(path.outputs['Is Camera Ray'], gain.inputs[0])
        fill = nodes.new('ShaderNodeEmission')
        fill.inputs['Color'].default_value = (.80, .78, .72, 1)
        links.new(gain.outputs[0], fill.inputs['Strength'])
        add = nodes.new('ShaderNodeAddShader')
        links.new(nodes.get('Principled BSDF').outputs[0], add.inputs[0])
        links.new(fill.outputs[0], add.inputs[1])
        links.new(add.outputs[0], nodes.get('Material Output').inputs['Surface'])
        material('steel', (.42, .46, .49), .27, .88)
        material('brass', (.55, .32, .10), .28, .78)
        pine = material('pine', (.71, .62, .52), .55)
        nodes, links = pine.node_tree.nodes, pine.node_tree.links
        colour = nodes.new('ShaderNodeTexImage')
        colour.image = bpy.data.images.load(str(tex / 'Wood096_2K-JPG_Color.jpg'))
        links.new(colour.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])
        normal = nodes.new('ShaderNodeTexImage')
        normal.image = bpy.data.images.load(str(tex / 'Wood096_2K-JPG_NormalGL.jpg'))
        normal.image.colorspace_settings.name = 'Non-Color'
        nm = nodes.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = .22
        links.new(normal.outputs['Color'], nm.inputs['Color'])
        links.new(nm.outputs['Normal'], nodes.get('Principled BSDF').inputs['Normal'])
        # Stand-in props: woven linen, canvas and cotton rope (not product materials).
        for name, rough, scale, strength in (('towel', .95, 2600, .35), ('towel stripe', .95, 2600, .35),
                                             ('canvas', .9, 3800, .2), ('rope', .9, 1400, .4)):
            m = material(name, data['props'][name], rough)
            bs = m.node_tree.nodes.get('Principled BSDF')
            try:
                bs.inputs['Sheen Weight'].default_value = .4
            except KeyError:
                pass
            noise = m.node_tree.nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = scale
            bump = m.node_tree.nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value = strength
            bump.inputs['Distance'].default_value = .0003
            m.node_tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
            m.node_tree.links.new(bump.outputs['Normal'], bs.inputs['Normal'])
        return mats

    def setup(sc):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s = bpy.context.scene
        s.render.engine = 'CYCLES'
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            prefs.compute_device_type = 'METAL'
            try:        # Blender 5.2 Metal: background kernel specialisation can abort (nil cache path); speed only
                prefs.kernel_optimization_level = 'OFF'
            except (AttributeError, TypeError):
                pass
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = True
            s.cycles.device = 'GPU'
        except Exception as exc:  # noqa: BLE001
            print('GPU unavailable, CPU render:', exc)
        s.cycles.samples = sc['samples']
        s.cycles.use_denoising = True
        s.render.resolution_x, s.render.resolution_y = sc['size']
        s.render.resolution_percentage = 100
        s.render.image_settings.file_format = 'PNG'
        s.render.film_transparent = False
        w = bpy.data.worlds.new('World')
        s.world = w
        w.use_nodes = True
        w.node_tree.nodes.get('Background').inputs['Color'].default_value = (.80, .78, .72, 1)
        w.node_tree.nodes.get('Background').inputs['Strength'].default_value = .8
        s.view_settings.view_transform = 'AgX'
        s.view_settings.exposure = -2
        return s

    def rod_uv(me, verts, axis, circ, seed):
        uv = me.uv_layers.new(name='Pine cylindrical grain')
        ax, ay = axis
        u0, v0 = .21 + .173 * seed, .1 + .311 * seed
        for poly in me.polygons:
            idx = list(poly.loop_indices)
            pts = [verts[me.loops[i].vertex_index] for i in idx]
            turns = [math.atan2(p[0] - ax, p[1] - ay) / (2 * math.pi) + .5 for p in pts]
            if max(turns) - min(turns) > .5:
                turns = [t + 1 if t < .5 else t for t in turns]
            for i, p, t in zip(idx, pts, turns):
                uv.data[i].uv = (u0 + t * circ / data['pine_mm'], v0 + p[2] / data['pine_mm'])

    # ---------------------------------------------------------------- stand-in props
    def mesh_object(name, verts, faces, mat, mats, second=None, second_faces=()):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(c * MM for c in v) for v in verts], [], faces)
        me.update()
        for poly in me.polygons:
            poly.use_smooth = True
        me.materials.append(mats[mat])
        if second:
            me.materials.append(mats[second])
            for k in second_faces:
                me.polygons[k].material_index = 1
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        ob['prop'] = True
        return ob

    def sweep(points, section):
        """Closed section (list of (n, b) offsets) swept along points with a parallel-transported frame."""
        verts, faces, n, m = [], [], len(points), len(section)
        nrm = None
        for i, p in enumerate(points):
            a = (Vector(points[min(i + 1, n - 1)]) - Vector(points[max(i - 1, 0)])).normalized()
            if nrm is None:
                nrm = a.cross(Vector((0, 1, 0))).normalized()
            else:
                nrm = (nrm - a * nrm.dot(a)).normalized()
            bnm = a.cross(nrm)
            verts += [tuple(Vector(p) + nrm * u + bnm * w) for u, w in section]
        for i in range(n - 1):
            faces += [(i * m + k, i * m + (k + 1) % m, (i + 1) * m + (k + 1) % m, (i + 1) * m + k) for k in range(m)]
        faces += [tuple(range(m - 1, -1, -1)), tuple((n - 1) * m + k for k in range(m))]
        return verts, faces

    def bezier(p0, p1, p2, p3, steps=40):
        out = []
        for j in range(steps + 1):
            t = j / steps
            out.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
                             for a, b, c, d in zip(p0, p1, p2, p3)))
        return out

    def build_props(sc, mats):
        for spec in sc['props']:
            ax, ay, az = spec['anchor']
            g = lambda q: (ax + q[0], ay + q[1], az + q[2])     # noqa: E731  local -> global
            if spec['kind'] == 'tote':
                fl = spec['floor']

                def floor_at(y):
                    for (y0, z0), (y1, z1) in zip(fl, fl[1:]):
                        if y0 <= y <= y1:
                            return z0 + (z1 - z0) * (y - y0) / (y1 - y0)
                    raise ValueError(y)
                R, xc = spec['rope_r'], spec['half_width'] - spec['side_round']
                bag_y, top, bottom = spec['bag_y'], -200.0, -500.0
                for yr, ya in zip(spec['handles_y'], (bag_y - 2, bag_y + 2)):   # back and front handle, side by side
                    zc = max(floor_at(yr + dy) + 0.3 + math.sqrt(max(R * R - dy * dy, 0))
                             for dy in [R * (k / 20 - 1) for k in range(41)])
                    rho = spec['side_round'] + 0.3 + R
                    cz = zc - rho
                    left = bezier((-62, ya, top - 6), (-62, ya, top + 70), (-xc - rho, yr, cz - 70), (-xc - rho, yr, cz))
                    arc_l = [(-xc + rho * math.cos(math.radians(a)), yr, cz + rho * math.sin(math.radians(a)))
                             for a in range(176, 89, -4)]
                    top_run = [(-xc + 2 * xc * j / 10, yr, zc) for j in range(11)]
                    arc_r = [(xc + rho * math.cos(math.radians(a)), yr, cz + rho * math.sin(math.radians(a)))
                             for a in range(86, -1, -4)]
                    right = bezier((xc + rho, yr, cz), (xc + rho, yr, cz - 70), (62, ya, top + 70), (62, ya, top - 6))
                    path = left + arc_l + top_run[1:-1] + arc_r + right[1:]
                    sec = [(R * math.cos(2 * math.pi * k / 24), R * math.sin(2 * math.pi * k / 24)) for k in range(24)]
                    v, f = sweep([g(q) for q in path], sec)
                    mesh_object(f'tote rope {yr}', v, f, 'rope', mats)
                # Soft tote: stacked superellipse rings, rounded base, sides thinner than the middle,
                # pinched closed at the top where the handles pull it together.
                rings, rb, n_pts = [], 16.0, 72
                for k in range(7):
                    f = math.sin(math.radians(15 * k))
                    rings.append((bottom + rb - rb * math.cos(math.radians(15 * k)), 106 + 12 * f, 12 + 18 * f))
                for k in range(1, 41):
                    v = k / 40
                    rings.append((bottom + rb + v * (top - bottom - rb), 118 + 6 * v, 3.5 + 26.5 * (1 - v ** 2.4)))
                verts, faces = [], []
                for z, hw, hd in rings:
                    for j in range(n_pts):
                        a = 2 * math.pi * j / n_pts
                        cx, cy = math.cos(a), math.sin(a)
                        x = hw * math.copysign(abs(cx) ** 0.4, cx)
                        y = hd * math.copysign(abs(cy) ** 0.4, cy) * (1 - 0.35 * abs(x / hw) ** 4)
                        verts.append((x, bag_y + y, z))
                for r in range(len(rings) - 1):
                    for j in range(n_pts):
                        a, b = r * n_pts + j, r * n_pts + (j + 1) % n_pts
                        faces.append((a, b, b + n_pts, a + n_pts))
                verts += [(0, bag_y, bottom), (0, bag_y, top + 1.5)]
                c0, c1, last = len(verts) - 2, len(verts) - 1, (len(rings) - 1) * n_pts
                faces += [(c0, (j + 1) % n_pts, j) for j in range(n_pts)]
                faces += [(c1, last + j, last + (j + 1) % n_pts) for j in range(n_pts)]
                mesh_object('tote bag', [g(q) for q in verts], faces, 'canvas', mats)
            else:
                # A cotton loop over the J hook's arm floor: flat over the top, round its corners, down both
                # sides past the arm, then to the towel's top, 0.3 mm clear of the arm all round.
                arm, t = spec['arm'], 1.6
                yl, top = arm['y'], -40.0
                sr = 0.0                         # the arm's corners are square: arcs round them, 0.3 mm clear
                xc, rho = arm['half_width'] - sr, sr + 0.3 + t / 2
                zt = arm['top_z'] + 0.3 + t / 2
                cz, xs, zs = zt - rho, arm['half_width'] - sr + rho, arm['bottom_z'] - 3
                corner = lambda sgn, a0, a1: [(sgn * xc + rho * math.cos(math.radians(a)), yl,  # noqa: E731
                                               cz + rho * math.sin(math.radians(a)))
                                              for a in [a0 + (a1 - a0) * j / 12 for j in range(13)]]
                path = [(0, yl, top + 2), (-xs, yl, zs), (-xs, yl, cz)] + corner(-1, 180, 90) + \
                    corner(1, 90, 0) + [(xs, yl, zs), (0, yl, top + 2)]
                dense = []
                for q0, q1 in zip(path, path[1:]):
                    seg = max(1, int(math.dist(q0, q1) / 2))
                    dense += [tuple(a + (b - a) * j / seg for a, b in zip(q0, q1)) for j in range(seg)]
                dense.append(path[-1])
                sec = [(-t / 2, -4), (t / 2, -4), (t / 2, 4), (-t / 2, 4)]
                v, f = sweep([g(q) for q in dense], sec)
                mesh_object('towel loop', v, f, 'towel', mats)
                # Linen hand towel hung from its centre loop, shaped by hand (a cloth simulation is unstable
                # at this 170 mm scale): the top gathers into the loop and droops to the corners, folds fan
                # out from the loop (their wavelength grows with distance) and turn into soft vertical folds,
                # the side edges curl back and wobble, the hem waves. A cream woven stripe near the hem.
                def smooth(a, b, q):
                    q = max(0.0, min(1.0, (q - a) / (b - a)))
                    return q * q * (3 - 2 * q)
                W, L, D, nx, nz = 170.0, 410.0, 30.0, 72, 180
                z0, verts, faces, stripe = top + 2, [], [], []
                for j in range(nz + 1):
                    vv = j / nz
                    sz = vv * L
                    for i in range(nx + 1):
                        u = -1 + 2 * i / nx
                        gather = 0.55 + 0.45 * smooth(0.0, 1.0, (sz + 10) / (0.5 * L)) ** 0.8
                        x = u * W / 2 * gather + 2.5 * math.sin(7 * vv + 1.1) * abs(u) ** 4
                        z = -sz - D * abs(u) ** 1.6 * (1 - vv) ** 1.4
                        r = math.hypot(x, z) + 1e-6
                        lam = 50.0 * max(0.25, min(1.0, r / 150.0))
                        ph = 2 * math.pi * x / lam + 0.7
                        amp = (6.0 + 5.0 * (1 - gather) / 0.45) * smooth(0, 1, r / 40) * (1 - 0.35 * abs(u) ** 3)
                        amp *= 0.85 + 0.15 * math.sin(0.9 * u * math.pi + 2.0 * vv)
                        y = amp * (math.sin(ph) + 0.22 * math.sin(2 * ph + 0.6))
                        y += 2.1 * math.sin(math.pi * vv * 0.9 + 0.3) * u
                        y += 4.5 * smooth(0.15, 0.6, vv) * math.sin(2 * math.pi * x / 92 + 1.3 + 0.8 * vv)
                        y -= 4.0 * abs(u) ** 6 * smooth(0, 1, vv * 3)
                        z -= 1.5 * math.sin(ph + 0.4) * vv ** 3
                        verts.append(g((x, yl + y, z0 + z)))
                for j in range(nz):
                    for i in range(nx):
                        a = j * (nx + 1) + i
                        if 0.875 <= (j + .5) / nz <= 0.905 or 0.915 <= (j + .5) / nz <= 0.925:
                            stripe.append(len(faces))
                        faces.append((a, a + 1, a + nx + 2, a + nx + 1))
                ob = mesh_object('towel', verts, faces, 'towel', mats, 'towel stripe', stripe)
                sub = ob.modifiers.new('soft', 'SUBSURF')
                sub.levels = sub.render_levels = 1
                so = ob.modifiers.new('cloth thickness', 'SOLIDIFY')
                so.thickness, so.offset = .0025, 0

    def check_props(sc):
        """No stand-in triangle may cross a product triangle; record the nearest product distance."""
        from mathutils.bvhtree import BVHTree
        deps = bpy.context.evaluated_depsgraph_get()

        def world_tree(ob):
            ev = ob.evaluated_get(deps)
            me = ev.to_mesh()
            vs = [tuple(c * 1000 for c in (ob.matrix_world @ v.co)) for v in me.vertices]
            polys = [tuple(p.vertices) for p in me.polygons]
            ev.to_mesh_clear()
            lo = [min(v[k] for v in vs) for k in range(3)]
            hi = [max(v[k] for v in vs) for k in range(3)]
            return BVHTree.FromPolygons(vs, polys), vs, lo, hi

        product = [o for o in bpy.context.scene.objects if o.type == 'MESH' and not o.get('prop') and o.name != 'wall']
        trees = {}
        report = {}
        for ob in [o for o in bpy.context.scene.objects if o.get('prop')]:
            tree, vs, lo, hi = world_tree(ob)
            overlaps, nearest, near_name = 0, math.inf, None
            for other in product:
                if other.name not in trees:
                    trees[other.name] = world_tree(other)
                t2, _, l2, h2 = trees[other.name]
                if any(l2[k] > hi[k] + 40 or h2[k] < lo[k] - 40 for k in range(3)):
                    continue
                overlaps += len(tree.overlap(t2))
                for v in vs:
                    hit = t2.find_nearest(v)
                    if hit[0] is not None and hit[3] < nearest:
                        nearest, near_name = hit[3], other.data.name
            report[ob.name] = dict(overlapping_triangles=overlaps, nearest_product_mm=round(nearest, 3),
                                   nearest_product_mesh=near_name, method='Blender BVH: triangle overlap and '
                                   'nearest product surface from every prop vertex (tessellated meshes)')
        (cache / 'raw' / f"{sc['name']}.props.json").write_text(json.dumps(report, indent=2))

    def light(name, xyz, power, size, target):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy, ld.shape, ld.size = power, 'DISK', size
        ob = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(ob)
        ob.location = Vector(xyz)
        ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    def render(sc):
        s = setup(sc)
        mats = materials()
        S = Matrix.Scale(MM, 4)
        meshes = {}
        for k, it in enumerate(sc['items']):
            key = (it['mesh'], it['mat'], json.dumps(it.get('uv')))
            if key not in meshes:
                d = np.load(cache / f"{it['mesh']}.npz")
                verts = d['v'].tolist()
                me = bpy.data.meshes.new(it['mesh'])
                me.from_pydata(verts, [], d['f'].tolist())
                me.update()
                if it.get('uv'):
                    rod_uv(me, verts, it['uv']['axis'], it['uv']['circumference'], it['uv']['seed'])
                for poly in me.polygons:
                    poly.use_smooth = True
                me.materials.append(mats[it['mat']])
                meshes[key] = me
            ob = bpy.data.objects.new(f'i{k}', meshes[key])
            m = it['m']
            ob.matrix_world = S @ Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
            bpy.context.collection.objects.link(ob)
            mod = ob.modifiers.new('Preserve CAD hard edges', 'EDGE_SPLIT')
            mod.split_angle, mod.use_edge_angle = .55, True
        wall = bpy.data.meshes.new('wall')      # the plaster plane y = 0, 200 m square as in the accessory renders
        wall.from_pydata([(-100, 0, -100), (-100, 0, 100), (100, 0, 100), (100, 0, -100)], [], [(0, 1, 2, 3)])
        wall.materials.append(mats['wall'])
        bpy.context.collection.objects.link(bpy.data.objects.new('wall', wall))
        if sc['props']:
            build_props(sc, mats)
        target = Vector(sc['target']) * MM
        k = sc['light_scale']
        # The accessories' studio rig, about its target, scaled by k (power by k^2 for the same irradiance).
        for name, off, power, size in (('Raking window', (-.6, .6, .9), 42, .45), ('Soft fill', (.65, .8, .35), 20, .7),
                                       ('Top softbox', (.02, .3, 1.2), 25, .6)):
            light(name, target + Vector(off) * k, power * k * k, size * k, target)
        cam = bpy.data.cameras.new('Camera')
        co = bpy.data.objects.new('Camera', cam)
        bpy.context.collection.objects.link(co)
        s.camera = co
        direction = Vector(sc['eye']).normalized()
        co.location = target + direction * (sc['span'] * MM * sc['lens'] / 36)
        co.rotation_euler = (target - co.location).to_track_quat('-Z', 'Y').to_euler()
        cam.type, cam.lens, cam.sensor_width, cam.sensor_fit = 'PERSP', sc['lens'], 36, 'HORIZONTAL'
        cam.clip_start, cam.clip_end = .001, 1000
        bpy.context.view_layer.update()
        if sc['props']:
            check_props(sc)
        s.render.filepath = str(cache / 'raw' / f"{sc['name']}.png")
        bpy.ops.render.render(write_still=True)
        # Material sampling exactly as accessories_render.py (primary camera rays, 3-pixel agreement).
        width, height = sc['size']
        frame = cam.view_frame(scene=s)
        xmin, xmax = min(v.x for v in frame), max(v.x for v in frame)
        ymin, ymax = min(v.y for v in frame), max(v.y for v in frame)
        rot = co.matrix_world.to_3x3()
        deps = bpy.context.evaluated_depsgraph_get()

        def hit_material(x, y):
            d = rot @ Vector((xmin + (xmax - xmin) * (x + .5) / width, ymax - (ymax - ymin) * (y + .5) / height,
                              frame[0].z))
            hit = s.ray_cast(deps, co.location, d.normalized())
            return hit[4].data.materials[0].name if hit[0] and hit[4].data.materials else None

        g = sc['grid']
        found = {}
        for y in range(8, height - 8, g):
            for x in range(8, width - 8, g):
                mat = hit_material(x, y)
                if mat not in TARGETS:
                    continue
                if all(hit_material(x + dx, y + dy) == mat for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3))):
                    found.setdefault(mat, []).append([x, y])
        (cache / 'raw' / f"{sc['name']}.samples.json").write_text(json.dumps(dict(size=[width, height],
                                                                                  materials=found)))
        print('RENDERED', sc['name'], flush=True)

    (cache / 'raw').mkdir(exist_ok=True)
    for sc in data['scenes']:
        if only and not any(sc['name'].startswith(o) for o in only.split(',')):
            continue
        try:
            render(sc)
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            print('RENDER_FAILED', sc['name'], exc, flush=True)
            raise


if __name__ == '__main__':
    if IN_BLENDER:
        blender_main(Path(sys.argv[sys.argv.index('--') + 1]))
    else:
        freecad_main()

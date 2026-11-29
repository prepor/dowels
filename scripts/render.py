"""Render the v3 frame from its real FreeCAD geometry. No GUI is opened.

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/render.py

Under FreeCAD's Python this script tessellates the saved model (cad/), lays
out the scenes and calls headless Blender (`Blender -b`) on this same file;
under Blender it builds and renders the scenes with Cycles. FreeCAD's Python
then composes the captioned boards in drawings/. Optional environment:
DOWEL_SCENES=a,b (render a subset), DOWEL_SAMPLES=n (override samples).
"""
import json
import math
import os
import shutil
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
DRAW = ROOT / 'drawings'
BLENDER = '/Applications/Blender.app/Contents/MacOS/Blender'
FC_LIB = '/Applications/FreeCAD.app/Contents/Resources/lib'
OUTPUTS = ['hero-wall-spines', 'end-detail', 'middle-fixing', 'drilling-howto', 'installation-sequence', 'print-poses']
INTEGRATION_OUTPUTS = ['hero-wall-accessories', 'options-board', 'in-use-closeup']   # integrate_render.py


# ====================================================================== FreeCAD side
def freecad_main():
    sys.path.insert(0, FC_LIB)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import numpy as np
    import FreeCAD as A
    import Part
    import MeshPart
    import params as P

    V = A.Vector
    model = json.loads((ROOT / 'cad/model.json').read_text())
    ref = model['references']
    doc = A.openDocument(str(ROOT / 'cad/dowel-wall-storage.FCStd'))
    doc.recompute()
    cache = Path(tempfile.mkdtemp(prefix='dowel-v3-render-'))
    (cache / 'raw').mkdir()
    exported = set()

    def export(key, shape, fine=0.03):
        if key not in exported:
            m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=fine, AngularDeflection=0.1, Relative=False)
            pts, fac = m.Topology
            np.savez(cache / f'{key}.npz', v=np.array([[p.x, p.y, p.z] for p in pts], dtype=np.float32),
                     f=np.array(fac, dtype=np.int32))
            exported.add(key)
        return key

    def obj_key(name, fine=0.03):
        return export(name, doc.getObject(name).Shape, fine)

    def mtx(pl):
        return list(pl.toMatrix().A)

    def from_link(link_name, shift=(0, 0, 0), mat=None, source=None):
        lk = doc.getObject(link_name)
        rec = next(r for k in model['assemblies'] for r in model['assemblies'][k] if r['name'] == link_name)
        pl = A.Placement(V(*shift), A.Rotation()).multiply(lk.LinkPlacement)
        it = dict(mesh=obj_key(source or rec['source']), m=mtx(pl), mat=mat or rec['role'])
        if it['mat'] == 'pine':
            tail = link_name.rsplit('_', 1)[-1]
            it['uv'] = dict(axis=[0.0, P.AXIS_Y], seed=int(tail) if tail.isdigit() else 1)
        return it

    def asm(key, keep=lambda n: True, swap=None):
        out = []
        for rec in model['assemblies'][key]:
            if keep(rec['name']):
                src = (swap or {}).get(rec['source'], rec['source'])
                out.append(from_link(rec['name'], source=src))
        return out

    def section(key, shape, window, mat, uv_axis=None):
        x0, x1, y0, y1, z0, z1 = window
        cutter = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
        s = shape.common(cutter)
        if s.isNull() or s.Volume < 1e-6:
            return None
        it = dict(mesh=export(key, s, 0.02), m=mtx(A.Placement()), mat=mat)
        if uv_axis is not None:
            it['uv'] = dict(axis=[uv_axis, P.AXIS_Y], seed=3)
        return it

    def link_shape(name):
        return doc.getObject(name).Shape

    I = lambda i: i + 1  # noqa: E731  dowel index 0..4 -> link suffix
    ROWS = ('bottom', 'middle', 'top')
    D3, D4 = P.DOWEL_X[2], P.DOWEL_X[3]
    WALL_BIG = dict(x0=-1400, x1=1800, z0=-900, z1=2500)
    blank = {ref['dowel']: ref['dowel_blank']}
    scenes = []

    rs = float(os.environ.get('DOWEL_RES', '1'))

    def scene(name, items, cam, res, lights, wall=WALL_BIG, samples=160, world=(0.92, 0.92, 0.9, 0.15),
              notes=None, bed=None, bench=None, exposure=0.0, cols=None, transparent=False):
        scenes.append(dict(name=name, items=[i for i in items if i], camera=cam, res=[int(r * rs) for r in res],
                           nominal=list(res), cols=cols, transparent=transparent,
                           lights=lights, wall=wall, samples=int(os.environ.get('DOWEL_SAMPLES', samples)),
                           world=world, notes=notes or [], bed=bed, bench=bench, exposure=exposure))

    def studio(target, scale=1.0, key_from=(-1, 1, 1.2)):
        tx, ty, tz = target
        kx, ky, kz = key_from
        return [dict(type='AREA', loc=(tx + 1100 * kx * scale, ty + 1500 * ky * scale, tz + 1300 * kz * scale),
                     target=target, size=1600 * scale, energy=150 * scale ** 2),
                dict(type='AREA', loc=(tx - 1500 * kx * scale, ty + 1200 * scale, tz + 300 * scale),
                     target=target, size=2000 * scale, energy=45 * scale ** 2),
                dict(type='SUN', dir_from=(kx * 0.55, 0.9, 1.1), energy=0.7, angle=5.0)]

    # ---------------------------------------------------------------- 1, 2: whole wall
    hidden = ('_plug_', '_tape_', '_screw_')      # inside the wall, behind the supports, under dots and caps
    wall_cam = dict(loc=(-588, 2736, 1111), target=(200, 20, 752), lens=60)
    wall_lights = studio((200, 0, 752), 1.6)
    scene('hero-wall-spines', asm('spines', lambda n: not any(h in n for h in hidden)), wall_cam, (1500, 2100),
          wall_lights)

    # ---------------------------------------------------------------- 3: end detail
    zt = P.Z_TOP_LEDGE_OUTER
    zh = P.HOLE_Z['top']
    ex_dowel, ex_screw, ex_cuff = 30.0, 62.0, 46.0
    end_items = [from_link(f'spines_dowel_{I(2)}'), from_link(f'spines_end_top_{I(2)}'),
                 from_link(f'spines_cuff_top_{I(2)}'), from_link(f'spines_screw_top_{I(2)}'),
                 from_link(f'spines_end_top_{I(3)}'), from_link(f'spines_tape_top_{I(3)}', (0, -4, 0)),
                 from_link(f'spines_dowel_{I(3)}', (0, ex_dowel, 0)),
                 from_link(f'spines_screw_top_{I(3)}', (0, ex_screw, 0)),
                 from_link(f'spines_cuff_top_{I(3)}', (0, 0, ex_cuff))]
    end_notes = [
        dict(text=f'End cap Ø{P.CUFF_D:g} × {P.CUFF_H:g} (stone PETG)', p=(D4 - 13.5, P.AXIS_Y, zt + ex_cuff - 8), side='L'),
        dict(text='Top ledge: 5 mm float above the rod', p=(D4 + 9, 12, zt - 1.5), side='L'),
        dict(text='SPAX 5 × 70 pan head', p=(D4, P.HEAD_TOP_Y + ex_screw, zh), side='L'),
        dict(text=f'Ø{P.CB_D:g} counterbore, {P.CB_DEPTH:g} mm deep', p=(D4 + 4.5, P.CROWN_Y + ex_dowel - 1.5, zh), side='L'),
        dict(text='Ø6, drilled through the support', p=(D4, 9.0, zh), side='R'),
        dict(text='Tape, 19 × 18 mm, flat on the back', p=(D4 + 7, -4 + P.SUPPORT_BACK_Y / 2, zh - 6), side='R'),
    ]
    scene('end-detail', end_items, dict(loc=(D3 + 70 - 300, 640, zt + 150), target=(D3 + 70, 24, zt - 12),
                                        lens=100), (1800, 1350), studio((D3 + 45, 20, zt - 20), 0.5), notes=end_notes,
          cols=(500, 960))
    # Bottom end, section through the detent ridges: the hanging cap is held on its ledge (AM1).
    yb = (P.RIDGE_Y0 + P.RIDGE_Y1) / 2
    winC = (D3 - 30, D3 + 30, -60, yb, -12, 50)
    sp_b, cf_b = link_shape(f'spines_end_bottom_{I(2)}'), link_shape(f'spines_cuff_bottom_{I(2)}')
    secC = [section('secC_spine', sp_b, winC, 'stone'),
            section('secC_cuff', cf_b.cut(sp_b), winC, 'cuffcut'),     # overlap = the modelled 0.15 mm preload
            section('secC_dowel', link_shape(f'spines_dowel_{I(2)}'), winC, 'pine', uv_axis=D3),
            section('secC_screw', link_shape(f'spines_screw_bottom_{I(2)}'), winC, 'steelcut')]
    zr, zg = P.Z_BOTTOM_LEDGE_OUTER - P.DETENT_Z, P.Z_BOTTOM_LEDGE_OUTER - P.GROOVE_Z
    front_light = [dict(type='AREA', loc=(D3 - 150, 400, 150), target=(D3, 0, 17), size=900, energy=22),
                   dict(type='AREA', loc=(D3 + 250, 300, -150), target=(D3, 0, 17), size=900, energy=8)]
    sec_kw = dict(wall=None, world=(1, 1, 1, 0.5), samples=96, exposure=-1.1, transparent=True)
    scene('end-bottom-section', secC, dict(loc=(D3, 400, 18), target=(D3, 0, 18), ortho=76), (1400, 1150),
          front_light, cols=(450, 960), notes=[
              dict(text='Cap end wall on the ledge (datum)', p=(D3 + 6, yb, -3.0), side='R'),
              dict(text='Rod end grain on the ledge', p=(D3 + 3, yb, 0.4), side='R'),
              dict(text='Ø5 screw in the Ø6 rod hole', p=(D3 + 1.5, yb, P.HOLE_Z['bottom']), side='R'),
              dict(text=f'Cap Ø{P.CUFF_D:g} × {P.CUFF_H:g}', p=(D3 - 12.5, yb, 9), side='L'),
              dict(text='Ridges 0.15 mm up the groove ramps', p=(D3 - P.CUFF_SLOT_HALF + 0.45, yb, zr), side='L')],
          **sec_kw)
    scene('end-detent-zoom', secC, dict(loc=(D3 - 9.0, 400, zr + 0.3), target=(D3 - 9.0, 0, zr + 0.3), ortho=8.0),
          (1200, 900), front_light, cols=(300, 880), notes=[
              dict(text='Cap finger, sprung 0.15 mm', p=(D3 - 10.0, yb, zr - 1.6), side='R'),
              dict(text='Ridge on the 45° ramp', p=(D3 - P.CUFF_SLOT_HALF + P.RIDGE_H + 0.12, yb, zr + 0.05),
                   side='R'),
              dict(text='END support, cap groove', p=(D3 - 8.3, yb, zg - 1.6), side='L')], **sec_kw)

    # ---------------------------------------------------------------- 4: middle fixing
    zm = P.Z_MIDDLE
    mid_items = []
    for i in (1, 2, 3):
        mid_items += [from_link(f'spines_dowel_{I(i)}'), from_link(f'spines_middle_{I(i)}'),
                      from_link(f'spines_dot_{I(i)}', (0, 0, 0) if i != 2 else (0, 30, 0)),
                      from_link(f'spines_screw_middle_{I(i)}')]
    scene('middle-perspective', mid_items, dict(loc=(D3 + 330, 1000, zm + 160), target=(D3 + 10, 16, zm - 2), lens=135),
          (1100, 1300), studio((D3, 20, zm), 0.5, key_from=(1, 1, 1.2)),
          notes=[dict(text='Cover dot (optional), lifted', p=(D3, P.CROWN_Y + 30, zm + 5), side='L'),
                 dict(text=f'SPAX pan head in the Ø{P.CB_D:g} counterbore', p=(D3 - 3, P.HEAD_TOP_Y, zm - 3), side='L')],
          cols=(380, 900))
    win = (D3 - 40, D3, -48, 60, zm - 40, zm + 40)
    sec = [section('sec_mid_dowel', link_shape(f'spines_dowel_{I(2)}'), win, 'pine', uv_axis=D3),
           section('sec_mid_spine', link_shape(f'spines_middle_{I(2)}'), win, 'stone'),
           section('sec_mid_tape', link_shape(f'spines_tape_middle_{I(2)}'), win, 'tape'),
           section('sec_mid_plug', link_shape(f'spines_plug_middle_{I(2)}'), win, 'plug'),
           section('sec_mid_screw', link_shape(f'spines_screw_middle_{I(2)}'), win, 'steelcut'),
           section('sec_mid_dot', link_shape(f'spines_dot_{I(2)}'), win, 'stone'),
           section('sec_mid_wall', Part.makeBox(80, 48, 80, V(D3 - 40, -48, zm - 40)).cut(
               Part.makeCylinder(P.WALL_HOLE_D / 2, P.WALL_HOLE_DEPTH, V(D3, 0, zm), V(0, -1, 0))), win, 'wallcut')]
    head_below = P.AXIS_Y + math.sqrt(P.DOWEL_R ** 2 - (P.CB_D / 2) ** 2) - P.HEAD_TOP_Y   # at the lowest rim point
    sec_notes = [dict(text='Wall', p=(D3, -30, zm + 30), side='C'),
                 dict(text='10 mm', p=(D3, 5, zm + 35), side='C'),
                 dict(text='fischer DuoPower 6 × 30, flush', p=(D3, -12, zm + 3.0), side='L'),
                 dict(text=f'Tip {-P.SCREW_TIP_Y:g} mm deep in a {P.WALL_HOLE_DEPTH:g} mm hole', p=(D3, P.SCREW_TIP_Y + 1, zm), side='L'),
                 dict(text=f'Tape 1.1 mm, flat ({P.SUPPORT_BACK_Y:g} clamped here)', p=(D3, P.SUPPORT_BACK_Y / 2, zm + 8),
                      side='L'),
                 dict(text='Flat PETG wall face', p=(D3, P.SUPPORT_BACK_Y + 0.3, zm + 14), side='L'),
                 dict(text=f'Printed Ø{P.SUPPORT_HOLE_PRINT_D:g}, drilled out to Ø6', p=(D3, 8.6, zm - 3.3), side='L'),
                 dict(text='Ø6 clearance hole in the pine', p=(D3, 18, zm - 3.0), side='R'),
                 dict(text=f'Ø{P.CB_D:g} counterbore, {P.CB_DEPTH:g} mm deep', p=(D3, P.CB_FLOOR_Y, zm - P.CB_D / 2 + 0.1), side='R'),
                 dict(text=f'Nominal: {head_below:.1f} mm below lowest rim', p=(D3, P.HEAD_TOP_Y, zm + 4.5), side='R'),
                 dict(text='Cover dot (optional)', p=(D3, 31.0, zm + 2), side='R')]
    sec_light = [dict(type='AREA', loc=(D3 + 400, 350, zm + 300), target=(D3, 6, zm), size=900, energy=22),
                 dict(type='AREA', loc=(D3 + 400, -250, zm - 200), target=(D3, 6, zm), size=900, energy=8)]
    scene('middle-section', sec, dict(loc=(D3 + 600, 6, zm), target=(D3, 6, zm), ortho=118), (1300, 1150), sec_light,
          wall=None, world=(1, 1, 1, 0.5), notes=sec_notes, samples=96, exposure=-1.1, cols=(380, 940),
          transparent=True)

    # ---------------------------------------------------------------- 5: drilling on the bench (option A, no jig)
    # The rod is drilled through its own supports' printed holes. BENCH: the supports' backs on the bench top (model y ->
    # bench z, the rod axis z -> bench x, wall x -> bench y; dowel 3 at bench y = 0). TURNED: the same turned over about
    # the rod axis, crown down on a scrap board, the supports' backs up: model y -> bench z = CROWN_Y - y.
    zb, zt_h, zmid = P.HOLE_Z['bottom'], P.HOLE_Z['top'], P.Z_MIDDLE
    blank_rod = doc.getObject(ref['dowel_blank']).Shape
    holes_only = blank_rod.cut(Part.makeCompound([doc.getObject(f'Dowel_hole_{r}').Shape for r in ROWS]))

    def rod_mesh(i, mesh=None):
        it = from_link(f'spines_dowel_{I(i)}', source=ref['dowel_blank'])
        if mesh is not None:
            it['mesh'] = mesh
        return it

    SWAP = A.Matrix(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1)
    BENCH = A.Placement(SWAP).multiply(A.Placement(V(-D3, -P.SUPPORT_BACK_Y, 0), A.Rotation()))
    TURNED = A.Placement(V(0, 0, P.CROWN_Y), A.Rotation(V(1, 0, 0), 180)).multiply(A.Placement(SWAP)).multiply(
        A.Placement(V(-D3, 0, 0), A.Rotation()))

    def on(frame, items):
        out = []
        for item in items:
            it = dict(item)
            it['m'] = mtx(frame.multiply(A.Placement(A.Matrix(*item['m']))))
            out.append(it)
        return out

    def bz(frame, x_, y_, z_):
        """Model point -> bench point in `frame` (for labels)."""
        q = frame.multVec(V(x_, y_, z_))
        return (q.x, q.y, q.z)

    def masking(key, zc, w=19.0):
        """A strip of masking tape over the rod and down both sides, beside a support's free face (prop, not CAD)."""
        r0, r1 = P.DOWEL_R + 0.05, P.DOWEL_R + 0.35
        shell = Part.makeCylinder(r1, w, V(D3, P.AXIS_Y, zc - w / 2)).cut(
            Part.makeCylinder(r0, w + 2, V(D3, P.AXIS_Y, zc - w / 2 - 1))).common(
            Part.makeBox(60, 30, w + 4, V(D3 - 30, P.AXIS_Y, zc - w / 2 - 2)))
        sides = [Part.makeBox(r1 - r0, P.AXIS_Y - 2, w, V(D3 + s_ * (r0 + (r1 - r0) / 2) - (r1 - r0) / 2, 2, zc - w / 2))
                 for s_ in (1, -1)]
        return dict(mesh=export(key, shell.fuse(sides)), m=mtx(A.Placement()), mat='masking')

    STRIP_Z = {'bottom': P.FREE_FACE_Z['bottom'][0] - 2, 'middle': P.FREE_FACE_Z['middle'][0] - 2,
               'top': P.FREE_FACE_Z['top'][0] + 2}          # 7.5 mm of each strip on its support, off the recesses
    strips = [masking(f'masking_{r}', z) for r, z in STRIP_Z.items()]
    supports3 = [from_link(f'spines_end_bottom_{I(2)}'), from_link(f'spines_middle_{I(2)}'),
                 from_link(f'spines_end_top_{I(2)}')]
    board = Part.makeBox(1600, 90, 18, V(-50, -45, -18))          # bench frame: scrap board under the crown
    board_item = dict(mesh=export('scrap_board', board), m=mtx(A.Placement()), mat='bench_block')
    bench_kw = dict(wall=None, bench=dict(x0=-6000, x1=8000, y0=-6000, y1=6000, z=0), world=(0.93, 0.92, 0.9, 0.3))
    turned_kw = dict(bench_kw, bench=dict(x0=-6000, x1=8000, y0=-6000, y1=6000, z=-18))
    lay = on(BENCH, [rod_mesh(2)] + supports3 + strips)
    drill_item = from_link('drill_drill6')
    turned = on(TURNED, [rod_mesh(2, export('dowel_holes_only', holes_only))] + supports3 + strips + [drill_item]) \
        + [board_item]
    cb_items = on(BENCH, [from_link(f'spines_dowel_{I(2)}')] + supports3 + strips +
                  [from_link(n) for n in ('cbore_tool', 'cbore_collar', 'cbore_ring')])
    # marking the wall: the same drill, reversed, through the bottom hole from the front; its spur on the wall
    rev = A.Placement(V(0, P.DRILL6_LIPS_Y + P.BRAD_SPUR_L, 0), A.Rotation(V(1, 0, 0), 180))
    mark_drill = dict(mesh=obj_key(model['hardware']['drill6']['object']),
                      m=mtx(A.Placement(V(D3, 0, zb), A.Rotation()).multiply(rev)), mat='steel')
    on_wall = [from_link(f'spines_dowel_{I(2)}')] + supports3 + strips
    hang_dy = 40.0
    hang = [from_link(f'spines_dowel_{I(2)}', (0, hang_dy, 0))] + \
        [from_link(n, (0, hang_dy, 0)) for n in (f'spines_end_bottom_{I(2)}', f'spines_middle_{I(2)}',
                                                  f'spines_end_top_{I(2)}')] + \
        [from_link(f'spines_tape_{r}_{I(2)}', (0, hang_dy, 0)) for r in ROWS] + \
        [from_link(f'spines_plug_{r}_{I(2)}') for r in ROWS]
    lift7 = P.CROWN_Y + 2 - P.CB_FLOOR_Y
    screw7 = [from_link(f'spines_dowel_{I(2)}'), from_link(f'spines_end_bottom_{I(2)}'),
              from_link(f'spines_tape_bottom_{I(2)}'), from_link(f'spines_screw_bottom_{I(2)}', (0, lift7, 0))]
    fin = [from_link(f'spines_dowel_{I(i)}') for i in (2, 3)]
    fin += [from_link(f'spines_end_top_{I(i)}') for i in (2, 3)]
    fin += [from_link(f'spines_screw_top_{I(i)}') for i in (2, 3)]
    fin += [from_link(f'spines_cuff_top_{I(2)}'), from_link(f'spines_cuff_top_{I(3)}', (0, 0, 24))]

    # ---------------------------------------------------------------- 6: installation, eight steps (option A)
    cell = (900, 1200)
    full_lights = studio((200, 0, 752), 1.6)
    BX = lambda z_: z_  # noqa: E731   bench x of a model height
    scene('install-1', lay, dict(loc=(-170, -230, 230), target=(120, 0, 15), lens=40), cell,
          studio((300, 0, 30), 1.2, key_from=(-1, -1, 1.2)), samples=110, **bench_kw)
    scene('install-2', turned, dict(loc=(zmid - 190, -230, 260), target=(zmid, 0, 22), lens=55), cell,
          studio((zmid, 0, 30), 0.6, key_from=(-1, -1, 1.2)), samples=110, **turned_kw)
    scene('install-3', cb_items, dict(loc=(zmid - 190, -230, 250), target=(zmid, 0, 36), lens=55), cell,
          studio((zmid, 0, 40), 0.6, key_from=(-1, -1, 1.2)), samples=110, **bench_kw)
    scene('install-4', on_wall + [mark_drill], dict(loc=(D3 - 300, 520, zb + 330), target=(D3, 18, zb + 10), lens=60),
          cell, studio((D3, 20, zb), 0.6, key_from=(-1, 1, 1.2)), samples=110)
    marks = Part.makeCompound([Part.makeCylinder(P.WALL_HOLE_D / 2, 0.3, V(x, 0, z), V(0, 1, 0))
                               for x in P.DOWEL_X for z in P.HOLE_Z.values()])
    plugs = [from_link(f'spines_plug_{r}_{I(i)}', (0, 32, 0)) for r in ROWS for i in range(5)]
    scene('install-5', plugs + [dict(mesh=export('holes', marks), m=mtx(A.Placement()), mat='hole')],
          dict(loc=(D3 + 330, 760, P.HOLE_Z['bottom'] + 330), target=(D3, 12, P.HOLE_Z['bottom'] + 10), lens=45), cell,
          studio((D3, 20, 40), 0.6, key_from=(1, 1, 1.2)), samples=110)
    scene('install-6', hang, dict(loc=(D3 + 430, 230, zb + 170), target=(D3, 24, zb + 22), lens=70), cell,
          studio((D3, 20, zb), 0.6, key_from=(1, 1, 1.2)), samples=110)
    scene('install-7', screw7, dict(loc=(D3 - 240, 400, zb + 250), target=(D3 - 4, 24, zb + 10), lens=70), cell,
          studio((D3, 25, zb), 0.5, key_from=(-1, 1, 1.2)), samples=110)
    scene('install-8', fin, dict(loc=(D3 + 45 - 260, 720, zt + 170), target=(D3 + 45, 22, zt - 12), lens=85),
          cell, studio((D3 + 45, 20, zt), 0.5), samples=110)

    # ---------------------------------------------------------------- 7: print poses
    order = [['dot', 'cuff', 'end-spine', 'middle-spine', 'cb-depth-ring']]
    parts = model['printable_parts']
    pp_items, pp_notes = [], []
    y, xmax = 0.0, 0.0
    for row_codes in order:
        x, depth = 0.0, 0.0
        for k, code in enumerate(row_codes):
            e = parts[code]
            rx, ry, rz = e['print_rotation']
            r = A.Rotation(V(0, 0, 1), rz).multiply(A.Rotation(V(0, 1, 0), ry)).multiply(A.Rotation(V(1, 0, 0), rx))
            s = doc.getObject(e['object']).Shape.copy()
            s.Placement = A.Placement(V(), r).multiply(s.Placement)
            bb = s.BoundBox
            pl = A.Placement(V(x - bb.XMin, y - bb.YMin, -bb.ZMin), r)
            pp_items.append(dict(mesh=obj_key(e['object']), m=mtx(pl), mat=e['role']))
            pp_notes.append(dict(text=f"{code}  ×{e['quantity']}", p=(x + bb.XLength / 2, y - 3, 0), side='C',
                                 dy=36 * (k % 2)))
            x += bb.XLength + 44
            depth = max(depth, bb.YLength + 0.8 * bb.ZLength)    # tall parts lean back in the oblique view
        xmax = max(xmax, x - 44)
        y += depth + 46
    cx, cy = xmax / 2, y / 2 - 45
    span = max(xmax * 1.12, (y + 60) * 2400 / 1300 * 0.9)
    scene('print-poses', pp_items, dict(loc=(cx, cy - 700, 560), target=(cx, cy, 0), ortho=span), (2400, 1300),
          [dict(type='AREA', loc=(cx - 400, cy - 300, 900), target=(cx, cy, 0), size=1400, energy=150),
           dict(type='AREA', loc=(cx + 500, cy + 200, 600), target=(cx, cy, 0), size=1400, energy=45)],
          wall=None, bed=dict(x0=-600, x1=1200, y0=-600, y1=1200), notes=pp_notes, samples=128,
          world=(0.85, 0.85, 0.85, 0.2), exposure=-0.7)

    # ---------------------------------------------------------------- 8: how to drill and fix a rod (one printable sheet)
    # Transparent renders: compose() places every label on empty background (alpha) and fails if it cannot.
    HT_RES, HT_STRIP = (760, 520), (760, 150)
    ht_kw = dict(wall=None, world=(1, 1, 1, 0.35), samples=96, exposure=-0.5, transparent=True)

    def ht_lights(target, scale=0.5, key_from=(-1, 1, 1.2)):
        return studio(target, scale, key_from)

    def laid(key, shape, rot, centre, mat):
        """Mesh of `shape` turned by `rot` and centred on `centre` (a free layout, e.g. the parts table)."""
        sh = shape.copy()
        sh.Placement = A.Placement(V(), rot).multiply(sh.Placement)
        pl = A.Placement(V(*centre) - sh.BoundBox.Center, A.Rotation()).multiply(A.Placement(V(), rot))
        return dict(mesh=export(key, shape), m=mtx(pl), mat=mat), pl

    rz = lambda a: A.Rotation(V(0, 0, 1), a)  # noqa: E731
    rx = lambda a: A.Rotation(V(1, 0, 0), a)  # noqa: E731
    src = lambda key: doc.getObject(model['hardware'][key]['object']).Shape  # noqa: E731
    ht_bench = dict(ht_kw)
    ht_turned = dict(ht_kw)

    # 1 parts and tools, on a table (X right, Y away, Z up)
    t_end, _ = laid('ht_end', doc.getObject(ref['end_spine_printed']).Shape, rx(90), (-60, 26, 0), 'stone')
    t_mid, _ = laid('ht_mid', doc.getObject(ref['middle_spine_printed']).Shape, rx(90), (-28, 26, 0), 'stone')
    t_drill, _ = laid('ht_drill', src('drill6'), rz(-90), (-18, -30, 0), 'steel')
    t_cb, pl_cb = laid('ht_cbore', src('cbore'), rz(-90), (-6, -58, 0), 'steel')
    t_cbc = dict(mesh=export('ht_cb_collar', src('cb_collar')), m=mtx(pl_cb), mat='steel')
    t_ring = dict(mesh=obj_key(ref['cb_ring']), m=mtx(pl_cb), mat='stone')
    t_scr, _ = laid('ht_screw', src('screw'), rz(-90), (40, 22, 0), 'steel')
    t_plug, _ = laid('ht_plug', src('plug'), rz(-90), (40, 4, 0), 'plug')
    lips_x = -18 + P.DRILL_L / 2
    scene('howto-1', [t_end, t_mid, t_drill, t_cb, t_cbc, t_ring, t_scr, t_plug],
          dict(loc=(-8, -300, 250), target=(-6, -20, 6), lens=58), HT_RES, ht_lights((-10, -10, 0), 0.4, (-1, -1, 1.4)),
          notes=[dict(text='END support', p=(-60, 26, 20), dir='U'),
                 dict(text='MIDDLE support', p=(-28, 26, 18), dir='U'),
                 dict(text='Ø6 brad-point', p=(lips_x - 10, -30, 3), dir='R'),
                 dict(text='counterbore 11 × 5', p=(-40, -58, 4), dir='D'),
                 dict(text='depth ring', p=(-3, -58, 8), dir='D'),
                 dict(text='5 × 70 pan head', p=(52, 22, 3), dir='R'),
                 dict(text='DuoPower 6 × 30', p=(52, 4, 3), dir='R')], **ht_kw)
    # 2 lay the rod in its supports: the bottom end, rod end on the ledge, masking tape
    scene('howto-2', lay, dict(loc=(-150, -170, 150), target=(20, 0, 16), lens=52), HT_RES,
          ht_lights((20, 0, 20), 0.45, (-1, -1, 1.2)), notes=[
              dict(text='rod end on the ledge', p=bz(BENCH, D3, P.AXIS_Y, 0.2), dir='L'),
              dict(text='masking tape', p=bz(BENCH, D3, P.CROWN_Y + 0.3, STRIP_Z['bottom']), dir='U'),
              dict(text='END support on its back', p=bz(BENCH, D3 + 9, 4, -12), dir='D')], **ht_bench)
    # 3 turned over: drill from the support's back, square to it, right through the rod
    scene('howto-3', turned, dict(loc=(zmid - 150, -170, 170), target=(zmid, 0, 34), lens=56), HT_RES,
          ht_lights((zmid, 0, 30), 0.45, (-1, -1, 1.2)), notes=[
              dict(text='drill square to the back', p=bz(TURNED, D3, -20, zmid), dir='L'),
              dict(text=f'printed Ø{P.SUPPORT_HOLE_PRINT_D:g} hole', p=bz(TURNED, D3 + 3.5, P.SUPPORT_BACK_Y, zmid),
                   dir='R'),
              dict(text='scrap board', p=(zmid + 60, -40, -9), dir='D')], **ht_turned)
    # 4 counterbore: crown up, pilot in the new hole, collar on the depth ring
    scene('howto-4', cb_items, dict(loc=(zmid - 150, -170, 170), target=(zmid, 0, 44), lens=56), HT_RES,
          ht_lights((zmid, 0, 40), 0.45, (-1, -1, 1.2)), notes=[
              dict(text='depth ring on the crown', p=bz(BENCH, D3 - P.CB_COLLAR_D / 2, P.CROWN_Y + 6, zmid), dir='L'),
              dict(text='collar stops on the ring', p=bz(BENCH, D3 + P.CB_COLLAR_D / 2, P.CROWN_Y + P.CB_RING_L + 4,
                                                         zmid), dir='R')], **ht_bench)
    # 5 mark the wall: rod and supports held level on the wall, the drill pushed through each hole
    wall_patch = lambda key, z0, z1, w=84: dict(mesh=export(key, Part.makeBox(w, 4, z1 - z0, V(D3 - w / 2, -4, z0))),  # noqa
                                                m=mtx(A.Placement()), mat='wall')
    scene('howto-5', on_wall + [mark_drill, wall_patch('ht_wall_m', -12, 100)],
          dict(loc=(D3 - 160, 280, zb + 185), target=(D3 + 2, 26, zb + 26), lens=60), HT_RES,
          ht_lights((D3, 20, zb + 20), 0.5, (-1, 1, 1.2)), notes=[
              dict(text='drill through the hole', p=(D3, 60, zb), dir='L')], **ht_kw)
    # 6 screw: stop about 2 mm above the rod, centre the head over the recess, drive home
    scene('howto-6', screw7 + [wall_patch('ht_wall_s', -8, 60, 56)],
          dict(loc=(D3 - 120, 215, zb + 125), target=(D3 - 14, 24, zb + 8), lens=74), HT_RES,
          ht_lights((D3, 25, zb), 0.4, (-1, 1, 1.2)), notes=[
              dict(text='stop ≈ 2 mm above', p=(D3 - P.SCREW_HEAD_D / 2, P.CROWN_Y + 2 + P.SCREW_HEAD_K / 2, zb),
                   dir='L'),
              dict(text='centre it', p=(D3, P.CROWN_Y + 2 + P.SCREW_HEAD_K, zb + 1), dir='L')], **ht_kw)
    # 7 caps and dots
    caps7 = [it for it in fin if it['mesh'] != obj_key(model['hardware']['screw']['object'])]   # heads hide under the caps
    scene('howto-7', caps7, dict(loc=(D3 + 45 - 200, 560, zt + 130), target=(D3 + 45, 22, zt - 12), lens=80), HT_RES,
          ht_lights((D3 + 45, 20, zt), 0.5), notes=[
              dict(text='click the cap on', p=(D3 + 90, P.AXIS_Y, zt + 30), dir='R'),
              dict(text='its end wall on the ledge', p=(D3, P.AXIS_Y + 6, zt + 2), dir='L')], **ht_kw)
    # tool setting: the counterbore's collar, on the tool itself (side view, collar face -> cutter face)
    strip_cam = lambda yc, span: dict(loc=(-300, yc, -4), target=(0, yc, -4), ortho=span)  # noqa: E731
    strip_lights = [dict(type='AREA', loc=(-300, 40, 200), target=(0, 40, 0), size=600, energy=12),
                    dict(type='AREA', loc=(-300, 60, -200), target=(0, 40, 0), size=600, energy=5)]
    scene('howto-set-cb', [dict(mesh=obj_key(model['hardware']['cbore']['object']), m=mtx(A.Placement()), mat='steel'),
                           dict(mesh=obj_key(model['hardware']['cb_collar']['object']), m=mtx(A.Placement()),
                                mat='steel')],
          strip_cam(56, 140), HT_STRIP, strip_lights, notes=[
              dict(kind='dim', text=f'{P.CB_COLLAR_SEP:g} mm', p=(0, P.CB_FLOOR_Y, -11),
                   p2=(0, P.CB_FLOOR_Y + P.CB_COLLAR_SEP, -11)),
              dict(kind='tick', p=(0, P.CB_FLOOR_Y, -5.5), p2=(0, P.CB_FLOOR_Y, -12.5)),
              dict(kind='tick', p=(0, P.CB_FLOOR_Y + P.CB_COLLAR_SEP, -8.5), p2=(0, P.CB_FLOOR_Y + P.CB_COLLAR_SEP, -12.5))],
          **dict(ht_kw, samples=48))

    (cache / 'scenes.json').write_text(json.dumps(dict(scenes=scenes, textures=str(DRAW / 'textures'))))
    only = os.environ.get('DOWEL_SCENES')
    cmd = [BLENDER, '-b', '--factory-startup', '-noaudio', '--python', str(Path(__file__).resolve()), '--',
           str(cache)]
    print('Blender:', len(scenes), 'scenes', '(subset ' + only + ')' if only else '', flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    log = res.stdout + res.stderr
    (cache / 'blender.log').write_text(log)
    if res.returncode != 0 or 'RENDER_FAILED' in log:
        print(log[-4000:])
        raise SystemExit('Blender failed; cache kept at ' + str(cache))
    compose(cache, only)
    if os.environ.get('DOWEL_KEEP_CACHE'):
        print('cache:', cache)
    else:
        shutil.rmtree(cache)


# ====================================================================== composition (PIL)
def compose(cache, only):
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import params as P
    size_mm = f'{P.FINISHED_WIDTH:.0f} × {P.OVERALL_Z[1] - P.OVERALL_Z[0]:.0f} mm'
    raw = cache / 'raw'
    FONT = '/System/Library/Fonts/Avenir Next.ttc'
    PAPER, INK, MUTED, LINE = (246, 244, 239), (38, 36, 33), (112, 108, 100), (120, 116, 108)

    def font(size, weight='regular'):
        return ImageFont.truetype(FONT, size, index={'regular': 7, 'medium': 5, 'demi': 2, 'bold': 0}[weight])

    scn = {sc['name']: sc for sc in json.loads((cache / 'scenes.json').read_text())['scenes']}

    def load(name):
        p = raw / f'{name}.png'
        if not p.exists():
            return None
        im = Image.open(p).convert('RGBA')
        bg = Image.new('RGBA', im.size, PAPER + (255,))
        return Image.alpha_composite(bg, im).convert('RGB')

    def notes_of(name):
        p = raw / f'{name}.json'
        return json.loads(p.read_text()) if p.exists() else []

    def annotate(im, name, size=24):
        """Leader labels in two columns (scene 'cols', nominal px), spread so they never overlap."""
        sc = scn[name]
        k = im.width / sc['nominal'][0]
        xl, xr = [c * k for c in (sc.get('cols') or (sc['nominal'][0] * 0.2, sc['nominal'][0] * 0.8))]
        d = ImageDraw.Draw(im)
        f = font(int(size * k), 'medium')
        h, pad = size * k * 1.5, 9 * k
        gap = h * 1.3
        notes = notes_of(name)
        for n in notes:
            if n.get('side') == 'C':
                w = d.textlength(n['text'], font=f)
                x, y = n['px']
                d.text((x - w / 2, y - h / 2 + n.get('dy', 0) * k), n['text'], font=f, fill=INK)
        margin = 12 * k
        for side, xc in (('L', xl), ('R', xr)):
            group = sorted([n for n in notes if n.get('side', 'R') == side], key=lambda n: n['px'][1])
            widest = max([d.textlength(n['text'], font=f) for n in group] or [0]) + 2 * pad
            if widest + margin > im.width / 2:
                raise SystemExit(f'{name}: label too wide for the image: {widest:.0f} px')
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
                assert margin - 1 <= x0 and x0 + w + 2 * pad <= im.width - margin + 1, (name, n['text'])
                d.text((x0 + pad, y - h / 2 + 0.13 * h), n['text'], font=f, fill=INK)

    def board(w, h):
        return Image.new('RGB', (w, h), PAPER)

    def header(im, title, sub, x=70, y=48):
        d = ImageDraw.Draw(im)
        d.text((x, y), title, font=font(50, 'demi'), fill=INK)
        d.text((x, y + 72), sub, font=font(26), fill=MUTED)

    def text(im, xy, s, size=26, weight='regular', fill=INK):
        ImageDraw.Draw(im).text(xy, s, font=font(size, weight), fill=fill)

    def save(im, name):
        im.save(DRAW / f'{name}.png', optimize=True)
        print('wrote drawings/' + name + '.png', flush=True)

    DRAW.mkdir(exist_ok=True)
    if not only:
        for stale in DRAW.glob('*.png'):
            if stale.stem not in OUTPUTS + INTEGRATION_OUTPUTS:
                stale.unlink()
        gj = DRAW / 'geometry.json'
        if gj.exists():
            gj.unlink()
    foot = 'CAD renders of the native FreeCAD model · unprinted, untested, no load rating'

    def wrap(s, size, weight, width):
        f = font(size, weight)
        d = ImageDraw.Draw(Image.new('RGB', (8, 8)))
        lines, cur = [], ''
        for word in s.split(' '):
            trial = (cur + ' ' + word).strip()
            if cur and d.textlength(trial, font=f) > width:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        return lines + [cur]

    def paras(items, width, size=25):
        """[(text, muted?)] -> list of (line, fill) wrapped to width."""
        out = []
        for t, muted in items:
            out += [(ln, MUTED if muted else INK) for ln in wrap(t, size, 'regular', width)]
        return out

    def finish(parts_, w, items, size=25, top=190, sub=None, title=None):
        """parts_: [(image, (x, y))] already placed relative to `top`; returns the board."""
        lines = paras(items, w - 140, size)
        body_h = max(y + im.height for im, (x, y) in parts_)
        b = board(w, top + body_h + 40 + len(lines) * int(size * 1.6) + 50)
        if title:
            header(b, title, sub)
        for im, (x, y) in parts_:
            b.paste(im, (x, top + y))
        y0 = top + body_h + 34
        for k, (ln, fill) in enumerate(lines):
            text(b, (70, y0 + k * int(size * 1.6)), ln, size, fill=fill)
        return b

    for name, title, sub in [
            ('hero-wall-spines', 'Dowel Wall Storage v3', f'Hidden supports · five Ø22 wooden rods at 90 mm · {size_mm} '
                                                         '· warm stone PETG · one 5 × 70 screw per support')]:
        im = load(name)
        if im is None:
            continue
        lines = wrap(sub, 26, 'regular', im.width - 140)
        b = board(im.width, im.height + 150 + 38 * len(lines) + 40)
        b.paste(im, (0, 0))
        text(b, (70, im.height + 36), title, 46, 'demi')
        for k, ln in enumerate(lines):
            text(b, (70, im.height + 104 + 38 * k), ln, 26, fill=MUTED)
        text(b, (70, im.height + 104 + 38 * len(lines)), foot, 22, fill=MUTED)
        save(b, name)

    im, sc_, zm_ = load('end-detail'), load('end-bottom-section'), load('end-detent-zoom')
    if im is not None and sc_ is not None and zm_ is not None:
        annotate(im, 'end-detail')
        annotate(sc_, 'end-bottom-section', size=24)
        annotate(zm_, 'end-detent-zoom', size=24)
        k = 0.62
        sc_ = sc_.resize((int(sc_.width * k), int(sc_.height * k)), Image.LANCZOS)
        zm_ = zm_.resize((int(zm_.width * k), int(zm_.height * k)), Image.LANCZOS)
        y2 = im.height + 70
        b = finish([(im, (0, 0)), (sc_, (60, y2)), (zm_, (im.width - zm_.width - 60, y2 + 60))], im.width, [
            (f'Each end screw is {P.END_EDGE_DIST:g} mm from its ledge, in a Ø{P.CB_D:g} counterbore that the '
             f'{P.CUFF_H:g} mm cap covers by {-P.CUFF_MOUTH_Z - P.LEDGE_T - P.END_EDGE_DIST - P.CB_D / 2:g} mm. At the '
             f'top a {P.FLOAT_RANGE[0]:g}–{P.FLOAT_RANGE[1]:g} mm float ({P.TOP_FLOAT:g} nominal) under the ledge takes '
             'the rod length and the support placement, so the top screw sits '
             f'{P.END_EDGE_DIST - P.FLOAT_RANGE[1]:g}–{P.END_EDGE_DIST - P.FLOAT_RANGE[0]:g} mm from the end grain. The '
             f'cap clicks on after the screw: two {P.SLIT_TOP_Z - P.CUFF_MOUTH_Z:g} mm PETG fingers carry '
             f'{P.RIDGE_H:g} mm ridges; the cap grooves on the support '
             'sides sit 0.5 mm further from the ledge, so each ridge rests 0.15 mm up the flank nearer the ledge. '
             'That preload pulls the end wall onto the ledge: checked seated play 0.00 mm, top and bottom.', False),
            (f'To service: pull the cap {-P.CUFF_MOUTH_Z:g} mm along the rod (keep {-P.CUFF_MOUTH_Z + 4:g} mm free '
             'beyond it), then unscrew.', False),
            ('Unprinted and untested.', True)],
            title='End detail: support, ledge and end cap',
            sub='Top ends of rods 3 and 4 · right: assembled · left: exploded (cap up, rod and screw forward)')
        text(b, (60, 190 + y2 - 46), 'Bottom end, section through the detent ridges (cap hangs)', 26, 'demi')
        text(b, (im.width - zm_.width - 60, 190 + y2 + 14), 'Detent, 25× (modelled preload overlap removed)', 24, 'demi')
        save(b, 'end-detail')

    a, s = load('middle-perspective'), load('middle-section')
    if a is not None and s is not None:
        annotate(a, 'middle-perspective')
        annotate(s, 'middle-section', size=22)
        save(finish([(a, (0, 0)), (s, (a.width + 40, (a.height - s.height) // 2))], a.width + s.width + 40, [
            ('One screw per support, nothing else: a SPAX pan-head 5 × 70 runs through a Ø6 clearance hole in the '
             f'pine and a Ø6 clearance hole in the support (printed Ø{P.SUPPORT_HOLE_PRINT_D:g} and drilled out '
             'with the rod on the bench, so the support is the rod\'s drill template) '
             'into a fischer DuoPower 6 × 30 set flush in a Ø6 wall '
             f'hole. Its flat underside bears on the flat floor of a Ø{P.CB_D:g} counterbore {P.CB_DEPTH:g} mm deep and '
             f'clamps rod and support onto the wall. Fixture {P.FIXTURE_T:g} mm, so fischer\'s rule asks for at least '
             f'{P.FISCHER_MIN_L:g} mm: 5 × 70.', False),
            (f'The tape (19 × 1.1 mm) lies flat between the support\'s flat back and the wall and stays in the joint. '
             f'The support is {P.SUPPORT_BACK_Y:g} mm thinner, so the rod sits 10 mm off the wall with the tape clamped to '
             f'{P.SUPPORT_BACK_Y:g} mm; how far the screw squashes it is not known ({P.TAPE_CLAMPED_T[0]:g}–'
             f'{P.TAPE_CLAMPED_T[1]:g} mm assumed: {P.ROD_GAP_RANGE[0]:g}–{P.ROD_GAP_RANGE[1]:g} mm). The '
             'optional cover dot presses into the counterbore and seats on the head.', True)],
            title='Middle fixing',
            sub='Left: rods 2–4 at the middle row (dot on rod 3 lifted) · right: section through the screw axis of rod 3'),
            'middle-fixing')

    steps = [('install-1', '1  Lay out on the bench', 'Supports on their backs; rod end on the bottom ledge, middle at '
                                                       f'its mark, top ledge {P.TOP_FLOAT:g} mm above the rod end. Masking '
                                                       'tape round each.'),
             ('install-2', '2  Turn over, drill Ø6', 'Crown on a scrap board. Drill from each support\'s back, square to '
                                                     'it, through the rod. Number the supports and the rod.'),
             ('install-3', '3  Counterbore', 'Crown up again. DIN 373 11 × 5, pilot in the new hole, collar '
                                             f'{P.CB_COLLAR_SEP:g} mm from the cutter on the depth ring: Ø{P.CB_D:g} × '
                                             f'{P.CB_DEPTH:g}.'),
             ('install-4', '4  Mark the wall', 'Hold rod and supports on the wall, level and measured; push the drill '
                                               'through each hole to mark the wall.'),
             ('install-5', '5  Drill Ø6 × 50, plugs', 'Masonry drill square to the wall; DuoPower 6 × 30 flush.'),
             ('install-6', '6  Tape the backs, hang', 'One 19 × 18 mm piece of mounting tape on each support\'s back. '
                                                      'Start a screw through the bottom and top holes into their plugs; '
                                                      'press the supports on.'),
             ('install-7', '7  Screw: bottom, top, middle', f'Heads sorted ≤ Ø{P.SCREW_HEAD_D_USE:.1f}. Stop ≈ 2 mm '
                                                           'above the crown, centre the head, drive home snug. Peel '
                                                           'the masking tape.'),
             ('install-8', '8  Caps and dots', 'Click the end caps on; press in the middle cover dots if used.')]
    ims = [load(n) for n, _, _ in steps]
    if all(i is not None for i in ims):
        W, H = ims[0].size
        cell = H + 270
        removal = ['Removing a rod:  1  pull both caps off along the rod (31 mm of travel; keep 35 mm free) · 2  prise '
                   'the middle dot out at its rim · 3  unscrew the three 5 × 70 · 4  lift the rod off; the supports '
                   'stay taped over their plugs. Refit into the same holes. No torque has been tested: snug, not hard. '
                   'If a screw binds, open that rod and support hole to Ø6.5–7 mm.']
        rl = [ln for t in removal for ln in wrap(t, 26, 'regular', 4 * W)]
        b = board(4 * W + 5 * 30, 2 * cell + 230 + 40 * len(rl) + 60)
        header(b, 'Installation sequence, option A', 'The rod is drilled on the bench through its own '
                                                     'supports (no jig), then the wall is marked through the same holes')
        for k, (im, (_, t, sub)) in enumerate(zip(ims, steps)):
            x = 30 + (k % 4) * (W + 30)
            y = 190 + (k // 4) * cell
            b.paste(im, (x, y))
            text(b, (x + 6, y + H + 14), t, 30, 'demi')
            for j, ln in enumerate(wrap(sub, 24, 'regular', W - 12)):
                text(b, (x + 6, y + H + 60 + j * 32), ln, 24, fill=MUTED)
        for j, ln in enumerate(rl):
            text(b, (36, 190 + 2 * cell + 10 + 40 * j), ln, 26)
        save(b, 'installation-sequence')

    im = load('print-poses')
    if im is not None:
        annotate(im, 'print-poses', size=28)
        save(finish([(im, (0, 0))], im.width, [
            ('Supports print on their flat wall face, 100 % infill, the printed '
             f'Ø{P.SUPPORT_HOLE_PRINT_D:g} screw hole vertical; end caps closed end down (the visible end face is the '
             'first layer, no bridge); dots crown up; the counterbore depth ring on its end.', False),
            ('Checked: zero shallow overhang on every part; the only flat bridges are the dot\'s 0.12 mm rib ends '
             '(cad/checks.json). No slicing has been done.', True)],
            title='Print poses',
            sub='Every STL in print/ is exported in this pose · Bambu H2D/H2S · frame in warm stone PETG'),
            'print-poses')

    # ---------------------------------------------------------------- how to drill and fix a rod: one printable sheet
    ht_names = ['howto-1', 'howto-2', 'howto-3', 'howto-4', 'howto-5', 'howto-6', 'howto-7', 'howto-set-cb']
    if all((raw / f'{n}.png').exists() for n in ht_names):
        import numpy as np
        from PIL import ImageFilter
        WHITE, ACCENT, RULE = (255, 255, 255), (24, 92, 170), (206, 202, 194)

        def ht_load(name):
            rgba = Image.open(raw / f'{name}.png').convert('RGBA')
            bg = Image.new('RGBA', rgba.size, WHITE + (255,))
            return Image.alpha_composite(bg, rgba).convert('RGB'), np.array(rgba.getchannel('A'))

        def arrow(d, mask, p0, p1, width=7, head=24, fill=ACCENT):
            (x0, y0), (x1, y1) = p0, p1
            ln = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
            bx, by_ = x1 - ux * head, y1 - uy * head
            tri = [(x1, y1), (bx - uy * head * 0.55, by_ + ux * head * 0.55), (bx + uy * head * 0.55, by_ - ux * head * 0.55)]
            for dd, f_ in ((d, fill), (mask, 255)):
                dd.line([(x0, y0), (bx, by_)], fill=f_, width=width)
                dd.polygon(tri, fill=f_)

        def label_spots(im, name, alpha, extra_mask=None, size=28):
            """Leader labels on empty background only: every box is checked against the render's alpha (and the
            arrows), so a label can never cover a part. Fails if a label finds no free spot."""
            d = ImageDraw.Draw(im)
            f = font(size, 'medium')
            hgt, pad, margin = int(size * 1.55), 10, 10
            occ = Image.fromarray(((alpha > 10) * 255).astype('uint8'))
            if extra_mask is not None:
                occ = Image.fromarray(np.maximum(np.array(occ), np.array(extra_mask)))
            occ = np.array(occ.filter(ImageFilter.MaxFilter(15))) > 0          # 7 px clear of every part
            H, W = occ.shape
            boxes = []
            DIRS = {'R': 0, 'D': 90, 'L': 180, 'U': 270}
            for n in [n for n in notes_of(name) if n.get('text') and not n.get('kind')]:
                ax, ay = n['px']
                w = d.textlength(n['text'], font=f) + 2 * pad
                base = DIRS[n.get('dir', 'R')]
                found = None
                for r in range(26, 460, 10):
                    for da in (0, 15, -15, 30, -30, 45, -45, 60, -60, 75, -75, 90, -90, 120, -120, 150, -150, 180):
                        a = math.radians(base + da)
                        c, s_ = math.cos(a), math.sin(a)
                        e = abs(c) * w / 2 + abs(s_) * hgt / 2
                        cx, cy = ax + (r + e) * c, ay + (r + e) * s_
                        x0, y0, x1, y1 = cx - w / 2, cy - hgt / 2, cx + w / 2, cy + hgt / 2
                        if x0 < margin or y0 < margin or x1 > W - margin or y1 > H - margin:
                            continue
                        if occ[int(y0):int(y1) + 1, int(x0):int(x1) + 1].any():
                            continue
                        if any(x0 < b[2] + 12 and b[0] - 12 < x1 and y0 < b[3] + 12 and b[1] - 12 < y1 for b in boxes):
                            continue
                        found = (x0, y0, x1, y1)
                        break
                    if found:
                        break
                if not found:
                    raise SystemExit(f'{name}: no free spot for the label {n["text"]!r}')
                x0, y0, x1, y1 = found
                boxes.append(found)
                tx, ty = min(max(ax, x0), x1), min(max(ay, y0), y1)
                d.line([(ax, ay), (tx, ty)], fill=(90, 86, 80), width=3)
                d.ellipse([ax - 6, ay - 6, ax + 6, ay + 6], fill=INK)
                d.rounded_rectangle([x0, y0, x1, y1], radius=9, fill=WHITE, outline=(190, 186, 178), width=2)
                d.text((x0 + pad, y0 + 0.14 * hgt), n['text'], font=f, fill=INK)
            return boxes

        def ht_panel_image(name, caption=None):
            im, alpha = ht_load(name)
            mask = Image.new('L', im.size, 0)
            d, dm = ImageDraw.Draw(im), ImageDraw.Draw(mask)
            for n in notes_of(name):
                if n.get('kind') == 'arrow':
                    arrow(d, dm, n['px'], n['px2'])
            label_spots(im, name, alpha, mask)
            return im

        def ht_strip(name):
            im, alpha = ht_load(name)
            d = ImageDraw.Draw(im)
            for n in notes_of(name):
                if n.get('kind') == 'tick':
                    d.line([n['px'], n['px2']], fill=INK, width=3)
            for n in notes_of(name):
                if n.get('kind') == 'dim':
                    (x0, y0), (x1, y1) = n['px'], n['px2']
                    xl, xr = min(x0, x1), max(x0, x1)
                    d.line([(xl, y0), (xr, y0)], fill=INK, width=3)
                    for xe, sg in ((xl, 1), (xr, -1)):
                        d.polygon([(xe, y0), (xe + sg * 20, y0 - 8), (xe + sg * 20, y0 + 8)], fill=INK)
                    f = font(40, 'bold')
                    tw = d.textlength(n['text'], font=f)
                    if tw + 70 < xr - xl:                  # on the line
                        xt = (xl + xr) / 2 - tw / 2
                        d.rectangle([xt - 12, y0 - 26, xt + tw + 12, y0 + 26], fill=WHITE)
                    else:                                   # beside a short dimension
                        xt = xr + 16 if xr + 16 + tw < im.width - 8 else xl - 16 - tw
                    d.text((xt, y0 - 25), n['text'], font=f, fill=INK)
            return im

        def rich(d, xy, s_, size, width, fill=INK, lh=1.36):
            """Wrapped text with **bold** runs; returns the height used."""
            words, bold = [], False
            for k, part in enumerate(s_.split('**')):
                bold = k % 2 == 1
                for wd in part.split(' '):
                    if wd:
                        words.append((wd, bold))
                    elif words and part.endswith(' ') is False:
                        pass
            fr, fb = font(size, 'regular'), font(size, 'demi')
            sp = d.textlength(' ', font=fr)
            lines, cur, cw = [], [], 0.0
            for wd, b in words:
                wl = d.textlength(wd, font=fb if b else fr)
                if cur and cw + sp + wl > width:
                    lines.append(cur)
                    cur, cw = [], 0.0
                cur.append((wd, b, wl))
                cw += (sp if len(cur) > 1 else 0) + wl
            if cur:
                lines.append(cur)
            x, y = xy
            for k, ln in enumerate(lines):
                xx = x
                for j, (wd, b, wl) in enumerate(ln):
                    nxt = ln[j + 1][0] if j + 1 < len(ln) else ''
                    d.text((xx, y + k * size * lh), wd, font=fb if b else fr, fill=fill)
                    xx += wl + (0 if nxt[:1] in (',', '.', ':', ';', ')') else sp)
            return len(lines) * size * lh

        SW, SH = 3307, 2339                       # A3 landscape at 200 dpi
        sheet = Image.new('RGB', (SW, SH), WHITE)
        d = ImageDraw.Draw(sheet)
        d.text((70, 52), 'Drilling and fixing a rod (option A)', font=font(76, 'demi'), fill=INK)
        d.text((72, 152), 'Dowel Wall Storage · no jig: each support\'s printed hole guides the drill through its own rod '
                          'on the bench; the same holes then mark the wall', font=font(34), fill=MUTED)
        PW, PH, GX, GY, TOP = 764, 966, 36, 36, 238
        IMG_H = Image.open(raw / 'howto-1.png').height          # every panel image
        NB = '\u00a0'                              # keeps '11 × 5', '21.5 mm' on one line
        tb = json.loads((ROOT / 'cad/checks.json').read_text())['checks'][
            'support_hole_printed_template_coaxial_and_sized']['template_budget']
        panels = [
            ('Parts and tools', 'howto-1', None,
             f'Per rod: **2** END + **1** MIDDLE support (stone PETG, **100{NB}%** infill) · **Ø6** brad-point · '
             f'counterbore **{P.CB_D:g}{NB}×{NB}{P.CB_PILOT_D:g}** + DIN{NB}705 collar + printed depth ring · '
             f'**3** SPAX **{P.SCREW_D:g}{NB}×{NB}{P.SCREW_L:g}** pan heads (heads **≤{NB}Ø{P.SCREW_HEAD_D_USE:.1f}**) · '
             '**3** DuoPower 6 × 30 · masking tape · mounting tape'),
            ('Lay the rod in', 'howto-2', None,
             f'Supports **on their backs**. Rod end on the **bottom ledge**; the middle support\'s hole '
             f'**{P.Z_MIDDLE:g}{NB}mm** above the rod bottom; the top ledge **≈{NB}{P.TOP_FLOAT:g}{NB}mm** above the rod '
             'end. **Masking tape** round each support and the rod.'),
            ('Turn over, drill', 'howto-3', None,
             f'Crown on a scrap board, backs up. Drill **Ø6** from each support\'s back, **square to its back**, right '
             f'through the rod. The drill reams the Ø{P.SUPPORT_HOLE_PRINT_D:g} hole to its own size. **Number** each '
             'support and its rod.'),
            ('Counterbore', 'howto-4', 'howto-set-cb',
             f'Crown up. Pilot in the new hole, ring on the crown, collar **{P.CB_COLLAR_SEP:g}{NB}mm** from the cutter: '
             f'**Ø{P.CB_D:g}{NB}×{NB}{P.CB_DEPTH:g}** deep.'),
            ('Mark the wall', 'howto-5', None,
             'Hold the rod **with its supports** on the wall: level, tape measure, **90 mm** between rods. Push the '
             'drill through **each hole** and turn it by hand: its spur marks the wall. Then Ø6 × **50** deep, plugs '
             'flush.'),
            ('Screw', 'howto-6', None,
             f'Mounting tape on each support\'s back. Screws through **bottom** and **top** into their plugs, then the '
             f'**middle**. Stop **≈{NB}2{NB}mm** above the rod, **centre the head** over the recess by eye, drive home '
             'until snug.'),
            ('Caps and dots', 'howto-7', None,
             'Peel the masking tape. Slide each **end cap** along the rod until its end wall stops on the ledge. Press '
             'the middle **cover dots** in if used: crown in line with the rod.'),
            ('Tips', None, None, None)]
        tips = ['**Sort the screws:** heads **≤ Ø10.0**, threads **≤ 5.1**.',
                '**Lowest speed**, one pass per hole, drill **square to the support\'s back**.',
                'Supports stay **taped to the rod** until the screws are in.',
                '**A screw binds?** Open that rod and support hole to **Ø6.5–7**.',
                f'Worst hole offset (design): **{tb["worst_mm"]:.2f} mm**; the joint takes **{tb["gate_worst_max_mm"]:.3g}**.',
                '**No knots** at the three hole positions.',
                '**No load rating**: nothing is tested yet.']
        for k, (title, img_name, strip, body) in enumerate(panels):
            x = 70 + (k % 4) * (PW + GX)
            y = TOP + (k // 4) * (PH + GY)
            tip_box = img_name is None
            d.rounded_rectangle([x, y, x + PW, y + PH], radius=20, fill=(247, 244, 238) if tip_box else WHITE,
                                outline=RULE, width=3)
            badge = str(k + 1)
            d.ellipse([x + 22, y + 22, x + 110, y + 110], fill=ACCENT if tip_box else INK)
            fb = font(56, 'bold')
            d.text((x + 66 - d.textlength(badge, font=fb) / 2, y + 26), badge, font=fb, fill=WHITE)
            d.text((x + 132, y + 36), title, font=font(44, 'demi'), fill=INK)
            if tip_box:
                yy = y + 140
                for t_ in tips:
                    d.ellipse([x + 34, yy + 15, x + 48, yy + 29], fill=ACCENT)
                    yy += rich(d, (x + 66, yy), t_, 32, PW - 96) + 18
                if yy > y + PH - 20:
                    raise SystemExit('drilling-howto: the tips do not fit their box')
                continue
            im_ = ht_panel_image(img_name)
            sheet.paste(im_, (x + 2, y + 118))
            ih = im_.height
            yy = y + 118 + ih + 6
            if strip:
                st = ht_strip(strip)
                sheet.paste(st, (x + 2, yy))
                yy += st.height + 6
            used = rich(d, (x + 26, yy + 4), body, 33, PW - 52)
            if yy + 4 + used > y + PH - 10:
                raise SystemExit(f'drilling-howto: the text of panel {k + 1} does not fit')
        d.text((70, SH - 82), 'Rendered from the FreeCAD model; every number comes from scripts/params.py. Unprinted and '
                              'untested.',
               font=font(28), fill=MUTED)
        sheet.save(DRAW / 'drilling-howto.png', optimize=True)
        sheet.save(DRAW / 'drilling-howto.pdf', resolution=200.0)     # 3307 x 2339 px at 200 dpi = A3 landscape
        print('wrote drawings/drilling-howto.png and drawings/drilling-howto.pdf', flush=True)


# ====================================================================== Blender side
def blender_main(cache):
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector
    from bpy_extras.object_utils import world_to_camera_view

    data = json.loads((cache / 'scenes.json').read_text())
    only = os.environ.get('DOWEL_SCENES')
    MM = 0.001
    TEX = Path(data['textures'])
    PINE_MM = 450.0                               # texture tile size on the rods, as in the integration renders

    def rod_uv(me, verts, axis, seed):
        uv = me.uv_layers.new(name='Pine cylindrical grain')
        ax, ay = axis
        circ = math.pi * 22.0
        u0, v0 = .21 + .173 * seed, .1 + .311 * seed
        for poly in me.polygons:
            idx = list(poly.loop_indices)
            pts = [verts[me.loops[i].vertex_index] for i in idx]
            turns = [math.atan2(p[0] - ax, p[1] - ay) / (2 * math.pi) + .5 for p in pts]
            if max(turns) - min(turns) > .5:
                turns = [t + 1 if t < .5 else t for t in turns]
            for i, p, t in zip(idx, pts, turns):
                uv.data[i].uv = (u0 + t * circ / PINE_MM, v0 + p[2] / PINE_MM)

    def material(name):
        if name in bpy.data.materials:
            return bpy.data.materials[name]
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes['Principled BSDF']
        tc = nt.nodes.new('ShaderNodeTexCoord')

        def noise(scale, detail=4.0, vec_scale=None, distortion=0.0, rough=0.5):
            src = tc.outputs['Object']
            if vec_scale:
                mp = nt.nodes.new('ShaderNodeMapping')
                mp.inputs['Scale'].default_value = vec_scale
                nt.links.new(src, mp.inputs['Vector'])
                src = mp.outputs['Vector']
            nz = nt.nodes.new('ShaderNodeTexNoise')
            nz.inputs['Scale'].default_value = scale
            nz.inputs['Detail'].default_value = detail
            nz.inputs['Distortion'].default_value = distortion
            nz.inputs['Roughness'].default_value = rough
            nt.links.new(src, nz.inputs['Vector'])
            return nz

        def bump(fac_out, strength, dist=1.0):
            bp = nt.nodes.new('ShaderNodeBump')
            bp.inputs['Strength'].default_value = strength
            bp.inputs['Distance'].default_value = dist
            nt.links.new(fac_out, bp.inputs['Height'])
            nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])

        def flat(rgb, rough, metal=0.0):
            b.inputs['Base Color'].default_value = (*rgb, 1)
            b.inputs['Roughness'].default_value = rough
            b.inputs['Metallic'].default_value = metal

        if name == 'pine':                         # ambientCG Wood096 (CC0), cylindrical UVs on the rods
            col = nt.nodes.new('ShaderNodeTexImage')
            col.image = bpy.data.images.load(str(TEX / 'Wood096_2K-JPG_Color.jpg'))
            nt.links.new(col.outputs['Color'], b.inputs['Base Color'])
            nrm = nt.nodes.new('ShaderNodeTexImage')
            nrm.image = bpy.data.images.load(str(TEX / 'Wood096_2K-JPG_NormalGL.jpg'))
            nrm.image.colorspace_settings.name = 'Non-Color'
            nm = nt.nodes.new('ShaderNodeNormalMap')
            nm.inputs['Strength'].default_value = 0.3
            nt.links.new(nrm.outputs['Color'], nm.inputs['Color'])
            nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
            b.inputs['Roughness'].default_value = 0.6
        elif name == 'stone':
            flat((0.40, 0.362, 0.300), 0.52)
            bump(noise(2.2, 2.0).outputs['Fac'], 0.012)
        elif name == 'wall':
            flat((0.56, 0.545, 0.51), 0.95)
            bump(noise(0.35, 5.0).outputs['Fac'], 0.05)
        elif name == 'wallcut':
            flat((0.30, 0.295, 0.285), 0.9)
        elif name == 'plug':
            flat((0.62, 0.62, 0.60), 0.6)
        elif name == 'tape':
            flat((0.82, 0.82, 0.80), 0.8)
        elif name == 'hole':
            flat((0.05, 0.05, 0.05), 0.9)
        elif name == 'steel':
            flat((0.62, 0.62, 0.64), 0.3, 1.0)
        elif name == 'cuffcut':
            flat((0.58, 0.535, 0.45), 0.5)
        elif name == 'steelcut':
            flat((0.16, 0.165, 0.17), 0.5)
        elif name == 'brasscut':
            flat((0.55, 0.36, 0.10), 0.45)
        elif name == 'brass':
            flat((0.80, 0.56, 0.24), 0.28, 1.0)
        elif name == 'graphite':                 # the wall clamps' graphite PLA-CF (wall_clamp_render.py)
            flat((0.055, 0.061, 0.059), 0.43)
            bump(noise(2.2, 2.0).outputs['Fac'], 0.012)
        elif name == 'feeler':                   # feeler blade (prop)
            flat((0.70, 0.71, 0.72), 0.25, 1.0)
        elif name == 'masking':                  # crepe masking tape (prop)
            flat((0.78, 0.70, 0.50), 0.85)
            bump(noise(9.0, 3.0).outputs['Fac'], 0.03)
        elif name == 'tool':
            flat((0.045, 0.047, 0.05), 0.55)
            bump(noise(2.0, 2.0).outputs['Fac'], 0.02)
        elif name == 'bed':
            flat((0.028, 0.028, 0.031), 0.75)
            bump(noise(3.5, 2.0).outputs['Fac'], 0.25, 0.2)
        elif name == 'bench':
            flat((0.62, 0.52, 0.38), 0.6)
            bump(noise(0.6, 6.0, (1.0, 0.05, 1.0)).outputs['Fac'], 0.02)
        elif name == 'bench_block':
            flat((0.30, 0.31, 0.32), 0.6)
        else:
            flat((0.5, 0.5, 0.5), 0.5)
        return m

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
        s.cycles.max_bounces = 8
        s.render.resolution_x, s.render.resolution_y = sc['res']
        s.render.resolution_percentage = 100
        s.render.film_transparent = bool(sc.get('transparent'))
        s.view_settings.view_transform = 'AgX'
        s.view_settings.exposure = sc.get('exposure', 0.0)
        for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
            try:
                s.view_settings.look = look
                break
            except TypeError:
                pass
        w = bpy.data.worlds.new('World')
        s.world = w
        w.use_nodes = True
        bg = w.node_tree.nodes['Background']
        *rgb, strength = sc['world']
        bg.inputs['Color'].default_value = (*rgb, 1)
        bg.inputs['Strength'].default_value = strength
        return s

    def plane(name, verts, mat):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], [(0, 1, 2, 3)])
        me.materials.append(material(mat))
        ob = bpy.data.objects.new(name, me)
        ob.scale = (MM, MM, MM)
        bpy.context.collection.objects.link(ob)
        return ob

    def aim(ob, target):
        d = Vector(target) * MM - ob.location
        ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

    def render(sc):
        s = setup(sc)
        meshes = {}
        S = Matrix.Scale(MM, 4)
        for i, it in enumerate(sc['items']):
            k = (it['mesh'], it['mat'], json.dumps(it.get('uv')))
            if k not in meshes:
                d = np.load(cache / f"{it['mesh']}.npz")
                me = bpy.data.meshes.new(f'{k[0]}_{k[1]}')
                verts = d['v'].tolist()
                me.from_pydata(verts, [], d['f'].tolist())
                me.update()
                if it.get('uv'):
                    rod_uv(me, verts, it['uv']['axis'], it['uv']['seed'])
                me.shade_smooth()
                me.set_sharp_from_angle(angle=math.radians(28))
                me.materials.append(material(it['mat']))
                meshes[k] = me
            ob = bpy.data.objects.new(f'i{i}', meshes[k])
            m = it['m']
            ob.matrix_world = S @ Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
            bpy.context.collection.objects.link(ob)
        if sc.get('wall'):
            w = sc['wall']
            plane('wall', [(w['x0'], 0, w['z0']), (w['x0'], 0, w['z1']), (w['x1'], 0, w['z1']), (w['x1'], 0, w['z0'])],
                  'wall')
        for key, mat in (('bed', 'bed'), ('bench', 'bench')):
            if sc.get(key):
                q = sc[key]
                zq = q.get('z', 0)
                plane(key, [(q['x0'], q['y0'], zq), (q['x1'], q['y0'], zq), (q['x1'], q['y1'], zq),
                            (q['x0'], q['y1'], zq)], mat)
        for L in sc['lights']:
            ld = bpy.data.lights.new('L', L['type'])
            ld.energy = L['energy']
            if L['type'] == 'AREA':
                ld.shape = 'DISK'
                ld.size = L['size'] * MM
            else:
                ld.angle = math.radians(L.get('angle', 3))
            ld.color = (1.0, 0.975, 0.94)
            lo = bpy.data.objects.new('L', ld)
            bpy.context.collection.objects.link(lo)
            if L['type'] == 'SUN':
                lo.rotation_euler = Vector(L['dir_from']).to_track_quat('Z', 'Y').to_euler()
            else:
                lo.location = Vector(L['loc']) * MM
                aim(lo, L['target'])
        c = sc['camera']
        cd = bpy.data.cameras.new('C')
        cd.sensor_width = 36
        cd.clip_start, cd.clip_end = 0.005, 50
        if 'ortho' in c:
            cd.type = 'ORTHO'
            cd.ortho_scale = c['ortho'] * MM
        else:
            cd.lens = c['lens']
        co = bpy.data.objects.new('C', cd)
        bpy.context.collection.objects.link(co)
        co.location = Vector(c['loc']) * MM
        if 'euler' in c:
            co.rotation_euler = c['euler']
        else:
            aim(co, c['target'])
        s.camera = co
        bpy.context.view_layer.update()
        s.render.filepath = str(cache / 'raw' / f"{sc['name']}.png")
        bpy.ops.render.render(write_still=True)
        W, H = sc['res']
        notes = []
        for n in sc['notes']:
            u = world_to_camera_view(s, co, Vector(n['p']) * MM)
            n = dict(n, px=(u.x * W, (1 - u.y) * H))
            if 'p2' in n:                 # arrows and dimension lines have a second point
                u2 = world_to_camera_view(s, co, Vector(n['p2']) * MM)
                n['px2'] = (u2.x * W, (1 - u2.y) * H)
            notes.append(n)
        (cache / 'raw' / f"{sc['name']}.json").write_text(json.dumps(notes))
        print('RENDERED', sc['name'], flush=True)

    for sc in data['scenes']:
        if only and sc['name'] not in only.split(',') and not any(sc['name'].startswith(o) for o in only.split(',')):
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

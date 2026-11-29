"""Native editable WALL-CLAMP model. Run with FreeCAD's bundled Python; no GUI.

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/wall_clamp.py
    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/wall_clamp.py --render

The wall clamp is the second way to fix a rod to the wall (no hole in the rod):
the hook clamp's rear saddle grows to the 10 mm wall gap and becomes the wall
support, one SPAX pan head 5 x 50 under the rod screws it to the wall, and a
SLIM front (no slot, no lock) closes it with two M4 x 20. Its spec is kept outside this
repository with the maintainer's notes.

One family, the band: 46 x 28 with R8 corners (Andrey, 2026-10-28: variant C of a sheet of
thinner options). The round Ø46 drum (then README option B) and every
M3 version were dropped on 2026-10-29 (Andrey): M4 only (RETIRED_PARTS).
Three identical supports per rod (2026-10-28: the BOTTOM seat variant is
dropped): the rod hangs on clamp friction only; see the manifest notes.

The captive M4 nut pockets are scripts/nut_pocket.py (shared with the hook
clamp-rear and, through this support, the rail): 2026-10-29 the first pocket
printed loose (the nut slid back toward the wall and the bolt could not find it);
real crush ribs now hold it on the bolt axis at its roof, and NUT_GRIP is the one
fit number. print/wall-clamp/nut-pocket-coupon.stl prints the pocket at four grips.

Coordinates are clamp-local, as in accessories.py: rod axis x = y = 0, clamp
centre z = 0, wall at y = -21, +y into the room. "Y" in comments is the
distance from the wall (Y = y + 21). Shared frame constants come from
scripts/params.py; the hook clamp's numbers are duplicated from
scripts/accessories.py (wall_clamp_check.py compares them).
Only wall-clamp outputs are written (cad/wall-clamp, print/wall-clamp, and with
--render the preview PNG in the system's temporary folder, outside the repository).
"""
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
if '--render-worker' not in sys.argv:          # headless Blender runs this file too, without FreeCAD
    sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
    import FreeCAD as A  # noqa: E402
    import Part  # noqa: E402
    import Sketcher  # noqa: E402,F401 -- registers native Sketcher document object types
    import MeshPart  # noqa: E402
    V = A.Vector

from params import (AXIS_Y, PITCH, PRINT_ALLOWANCE, DOWEL_D, ROD_NOMINAL, ROD_MIN, ROD_MAX,  # noqa: E402
                    TOP_PLACEMENT_TOL, Z_MIDDLE, SCREW_D, SCREW_HEAD_D, SCREW_HEAD_K, SCREW_HEAD_D_SPEC,
                    SCREW_HEAD_ROUND, SCREW_THREAD_D_RANGE, PLUG_D, PLUG_L, WALL_HOLE_D, WALL_HOLE_DEPTH,
                    ROD_D_RANGE, PRINT_SIZE_ERR, CUFF_D, CUFF_BORE_D, CUFF_TOP_T, CUFF_EDGE_R, CUFF_EDGE_RUNOUT)
import nut_pocket as NP  # noqa: E402
import stable_export as SE  # noqa: E402

# The hook clamp's numbers (scripts/accessories.py P), duplicated so this build does not move while the hook builder is
# edited; wall_clamp_check.py compares them with accessories.py on every run. Cleanup: share one module for both.
ACC = dict(RearFront=-6.5, FrontBack=-5.3, BoltX=16.5, BoreRadius=11.15, RibRadius=.6, RibCentreRadius=11.4,
           M4Clearance=4.3)

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/wall-clamp'
PRINT = ROOT / 'print/wall-clamp'
CONCEPT = Path(tempfile.gettempdir())                        # --render's preview: outside the repository
TEXTURES = ROOT / 'drawings/textures'

# ---------------------------------------------------------------- wall-clamp numbers (clamp-local y; Y = y + 21)
WALL_Y = -AXIS_Y                       # -21: the wall
BORE_R = ACC['BoreRadius']             # 11.15: saddle bore
BOLT_X = ACC['BoltX']                  # ±16.5
SUP_FRONT = ACC['RearFront']           # -6.5: support face = the hook clamp's rear saddle face (Y 14.5)
FRONT_BACK = ACC['FrontBack']          # -5.3: front back face (Y 15.7), 1.2 clamp gap
FRONT_FACE = 15.0                      # Y 36.0: SLIM front (Andrey), 3.85 in front of the bore
# Cover: seated on the front face, a positive stop; 4.3 thick so its face stays at Y 40.3; 3.5 mm plugs
# whose tips stay at Y 32.5 (3.5 above an M4 head). The plug-rib crush is ONE number: Andrey's 0.05 printed loose,
# coupon-2 tries 0.25 / 0.35 / 0.45, and his pick changes only COVER_RIB_CRUSH.
COVER_BACK = FRONT_FACE                # 15.0 (Y 36.0): back face on the front face
COVER_T = 4.3
COVER_FACE = COVER_BACK + COVER_T      # 19.3 (Y 40.3)
COVER_PLUG_L = 3.5
COVER_CORE_R = 3.55                    # house-shaped plug core: 0.2 clear of the Ø7.5 house recess
COVER_RIB_R = .35
COVER_RIB_CRUSH = .25                  # radial interference of each of the 3 plug ribs with the recess wall
COVER_RIB_CRUSH_MIN = .10              # gate in wall_clamp_check.py
BOLT_BEARING = 25.0 + WALL_Y           # 4.0: clamp-bolt heads seat at Y 25.0 (9.3 of front under each head)
BOLT_L = 20.0                          # ISO 4762 M4 x 20
BOLT_L_TOL = 0.65                      # agreed length tolerance band, ±
HEAD_RECESS_R = 3.75                   # Ø7.5 house-topped head recess
COVER_RIB_CENTRE = HEAD_RECESS_R + COVER_RIB_CRUSH - COVER_RIB_R   # 3.65
NUT_SEAT_Y = 5.9 + WALL_Y              # -15.1: the nut ends at Y 5.9 when seated on its roof
BRIDGE_LAYER = NP.BRIDGE_LAYER         # stepped-bridge layer height
KIT = {   # M4 only (2026-10-29); the pocket itself is scripts/nut_pocket.py
    'M4': dict(hole_d=NP.HOLE_D, pocket_af=NP.POCKET_AF, roof_y=9.1 + WALL_Y, nut_af=NP.NUT_AF, nut_m=NP.NUT_M,
               head_r=3.61, head_k=4.0, d=NP.BOLT_D, thread_r=NP.NUT_THREAD_R,
               bolt='ISO 4762 M4 x 20', nut='ISO 4032 / DIN 934 M4 (7 AF x 3.2)', key='3 mm hex'),
}
assert abs(KIT['M4']['hole_d'] - ACC['M4Clearance']) < 1e-9, 'nut_pocket.HOLE_D differs from the hook clamp\'s M4 clearance'
# Wall screw: SPAX Universalschraube Halbrundkopf 5 x 50, T20, WIROX (0201010500503), in a fischer DuoPower 6 x 30.
WS_L = 50.0
WS_HOLE_D = round(SCREW_D + .3 + PRINT_ALLOWANCE, 3)    # Ø5.5 printed clearance hole (AM2)
WS_RECESS_D = 11.5                                      # takes the full ETA head range Ø9.3..10.5
WS_FLOOR = 5.25 + WALL_Y   # -15.75: 5.25 of solid PETG under the head (0.355 worst head clearance)
WS_TILT_MAX = 3.0          # deg: the screw-tilt bound the 5.25 relies on (checked in wall_clamp_check.py)
RIM_ROUND = 1.5                        # R1.5 front/back rim round over the whole outline except the bed edges

# The band: 46 x 28 with R8 corners (Andrey liked variant C of the thinner-options sheet). The front prints upright on its bed flat, so the two bed
# corners run out at 45° below their R8 (the end caps' edge trick, in the outline): no bridges, full head bearing.
BAND_HALF_W, BAND_HALF_H, BAND_R = 23.0, 14.0, 8.0


def band_segments():
    """The band outline (x, z) as line / three-point-arc segments, closed, counter-clockwise from the bed."""
    a, b, r = BAND_HALF_W, BAND_HALF_H, BAND_R
    q = r / math.sqrt(2)
    c22, s22 = r * math.cos(math.pi / 8), r * math.sin(math.pi / 8)
    p45 = (a - r + q, -b + r - q)                 # (20.657, -11.657): the bed-side R8 at 45°
    bed = (p45[0] - (p45[1] + b), -b)             # (18.314, -14): its 45° run-out meets the bed
    m = lambda p: (-p[0], p[1])  # noqa: E731
    return [[bed, p45], [p45, (a - r + c22, -b + r - s22), (a, -b + r)], [(a, -b + r), (a, b - r)],
            [(a, b - r), (a - r + q, b - r + q), (a - r, b)], [(a - r, b), m((a - r, b))],
            [m((a - r, b)), m((a - r + q, b - r + q)), m((a, b - r))], [m((a, b - r)), m((a, -b + r))],
            [m((a, -b + r)), m((a - r + c22, -b + r - s22)), m(p45)], [m(p45), m(bed)], [m(bed), bed]]


# Rod placement (no seat): the installer holds the rod with its top ROD_TOP_ABOVE (nominal 6) above the top band and
# snugs the clamps. Rows put the rod ends 6 mm past both end bands nominally.
ROD_END = 6.0
ROD_TOP_ABOVE = (2.0, 10.0)
FAMILIES = {
    'band': dict(prefix='band', top=BAND_HALF_H, bed_z=-BAND_HALF_H, bed_half=band_segments()[0][0][0], long_rib_z=11.0,
                 clamp_z=dict(bottom=ROD_END + BAND_HALF_H, middle=Z_MIDDLE, top=ROD_NOMINAL - ROD_END - BAND_HALF_H),  # 20/750/1480
                 outline='46 x 28 band, R8 corners, 45° run-out at the two bed corners, R1.5 rims'),
}
# Top cap: Ø27 over the rod end, a flat mouth on the band top. Roof 1 mm above the highest rod top, 3 crush ribs from
# 1 mm below the lowest rod top.
CAP_R = CUFF_D / 2                     # 13.5
CAP_BORE_R = CUFF_BORE_D / 2           # 11.25
CAP_RIB_R, CAP_RIB_TIP = .4, 10.8      # rib tips on Ø21.6: 0.10..0.30 a rib on Ø21.8..22.2 pine
CAP_RIB_ANGLES = (90, 210, 330)        # deg from +x in the xy plane: one to the room, two toward the wall
for _f in FAMILIES.values():
    _roof = _f['top'] + ROD_TOP_ABOVE[1] + 1
    _f['capz'] = dict(seat_z=_f['top'], roof_z=_roof, top_z=_roof + CUFF_TOP_T, rib_z0=_f['top'] + ROD_TOP_ABOVE[0] - 1)
    for _kind in ('support', 'front', 'cover', 'cap'):
        _f[_kind] = f"{_f['prefix']}-{_kind}"                                # band-support, band-front, ...
_DROP_ROUND = ('dropped 2026-10-29 (Andrey): the round wall clamp (then option B) is gone; the band clamp (now option B) '
               'and the rail (now option C) stay')
_DROP_M3 = 'dropped 2026-10-29 (Andrey): M4 only, no M3 clamp versions'
RETIRED_PARTS = {c: 'dropped 2026-10-28 (Andrey): three identical supports per rod, the rod hangs on clamp friction'
                 for c in ('wall-support-bottom', 'wall-support-bottom-m3')}
RETIRED_PARTS.update({c: _DROP_ROUND for c in ('wall-support', 'wall-front', 'wall-cover', 'wall-cap',
                                                'wall-support-m3', 'wall-front-m3')})
RETIRED_PARTS.update({c: _DROP_M3 for c in ('band-support-m3', 'band-front-m3')})
COUPON = 'nut-pocket-coupon'
COUPON_PITCH = 18.0                    # specimen spacing along x
COUPON_BOSS_R = 7.0                    # Ø14 boss round each pocket: 2.9 outside the hex corners (the support's >= 2.8)
COUPON_NECK_R, COUPON_SHOULDER = 4.6, 1.0   # above the roof (1.0 over its first layer) a Ø9.2 neck carries the bolt
#                                      hole and countersink: the real 5 mm guide, less plastic (about 22 min to print)
COUPON_TAB = (4.5, 5.0, 3.0)           # label foot: half width (x), reach past the boss (-z), height (Y)
COUPON_NOTCH = (.8, 1.5, 1.6)          # notch width, depth, pitch

PARAMETERS = dict(
    BoreRadius=BORE_R, WallY=WALL_Y, SupportFront=SUP_FRONT, FrontBack=FRONT_BACK, FrontFace=FRONT_FACE,
    CoverBack=COVER_BACK, CoverFace=COVER_FACE, CoverPlugLength=COVER_PLUG_L, CoverRibCrush=COVER_RIB_CRUSH,
    BoltX=BOLT_X, BoltBearing=BOLT_BEARING, BoltLength=BOLT_L, HeadRecessRadius=HEAD_RECESS_R,
    NutGrip=NP.NUT_GRIP, NutRibRadius=NP.RIB_R, NutPocketAF=NP.POCKET_AF,
    WallScrewFloor=WS_FLOOR, WallScrewHoleD=WS_HOLE_D, WallScrewRecessD=WS_RECESS_D, WallScrewLength=WS_L,
    BandHalfWidth=BAND_HALF_W, BandHalfHeight=BAND_HALF_H, BandCorner=BAND_R)


def build():
    for path in (CAD, PRINT):
        path.mkdir(parents=True, exist_ok=True)
    if A.ActiveDocument:
        A.closeDocument(A.ActiveDocument.Name)
    doc = A.newDocument('DowelWallClamp')
    doc.Label = 'Dowel band wall clamp — wall support + slim front, no hole in the rod'
    doc.Comment = 'UNPRINTED / UNTESTED / NO LOAD RATING. Dimensions in mm.'
    SE.set_licence(doc)                         # CC BY 4.0 (stable_export.py)
    sheet = doc.addObject('Spreadsheet::Sheet', 'Parameters')
    sheet.set('A1', 'Wall-clamp parameter'); sheet.set('B1', 'mm')
    for row, (key, value) in enumerate(PARAMETERS.items(), 2):
        sheet.set(f'A{row}', key); sheet.set(f'B{row}', f'{value} mm'); sheet.setAlias(f'B{row}', key)
    construction = doc.addObject('App::DocumentObjectGroup', 'Construction')
    masters = doc.addObject('App::DocumentObjectGroup', 'PrintableParts')
    hardware = doc.addObject('App::DocumentObjectGroup', 'Hardware')
    context = doc.addObject('App::DocumentObjectGroup', 'Context')
    parts, metal, refs = {}, {}, {}

    # Helpers: the minimal copy of accessories.py's build() closures (cleanup: lift both into one module).
    def init(kind, name):
        o = doc.addObject(kind, name)
        construction.addObject(o); o.Visibility = False
        return o

    def val(o, prop, value):
        if isinstance(value, str):
            o.setExpression(prop, value)
        else:
            setattr(o, prop, value)

    def cyl(name, r, h, xyz, direction=(0, 1, 0)):
        o = init('Part::Cylinder', name)
        val(o, 'Radius', r); val(o, 'Height', h)
        o.Placement = A.Placement(V(*xyz), A.Rotation(V(0, 0, 1), V(*direction)))
        return o

    def box(name, dims, xyz):
        o = init('Part::Box', name)
        o.Length, o.Width, o.Height = dims
        o.Placement.Base = V(*xyz)
        return o

    def boolean(kind, name, a, b):
        o = init('Part::' + kind, name)
        o.Base = a; o.Tool = b; o.Refine = True
        return o

    def cut(name, a, b):
        return boolean('Cut', name, a, b)

    def common(name, a, b):
        return boolean('Common', name, a, b)

    def fuse(name, objects, refine=True):
        o = init('Part::MultiFuse', name)
        o.Shapes = objects; o.Refine = refine
        return o

    def profile(name, segments, xyz=(0, 0, 0), u=(1, 0, 0), v=(0, 1, 0)):
        sk = init('Sketcher::SketchObject', name)
        for points in segments:
            if len(points) == 2:
                g = Part.LineSegment(V(*points[0], 0), V(*points[1], 0))
            else:
                g = Part.Arc(*[V(*p, 0) for p in points])
            sk.addGeometry(g, False)
        uv, vv = V(*u), V(*v)
        sk.Placement = A.Placement(V(*xyz), A.Rotation(uv, vv, uv.cross(vv), 'ZXY'))
        return sk

    def extrude(name, sk, length):
        o = init('Part::Extrusion', name)
        o.Base = sk; o.DirMode = 'Normal'; o.LengthFwd = length; o.Solid = True
        return o

    def polygon(name, points, xyz, u, v, length):
        return extrude(name, profile(name + 'Sketch',
                       [[p, points[(i + 1) % len(points)]] for i, p in enumerate(points)], xyz, u, v), length)

    def hexagon(name, af, length, xyz, direction=(0, 1, 0), angle=30):
        # angle=30 with an axis along y puts the flats at ±x, as the hook clamp's rear pockets.
        o = init('Part::Prism', name)
        o.Polygon = 6; o.Circumradius = af / math.sqrt(3); o.Height = length
        o.Placement = A.Placement(V(*xyz), A.Rotation(V(0, 0, 1), V(*direction)).multiply(A.Rotation(V(0, 0, 1), angle)))
        return o

    def fillet(name, base, radius, predicate):
        doc.recompute()
        edges = [(i + 1, radius, radius) for i, e in enumerate(base.Shape.Edges) if predicate(e)]
        assert edges, name
        o = init('Part::Fillet', name); o.Base = base; o.Edges = edges
        doc.recompute()
        assert not o.Shape.isNull() and o.Shape.isValid(), name
        return o

    def house(name, radius, length, xyz):
        # Round lower 270 degrees, tangent 45-degree roof; axis +y from xyz.
        q = radius / math.sqrt(2)
        sk = profile(name + 'Sketch', [[(-q, q), (0, -radius), (q, q)],
                     [(q, q), (0, radius * math.sqrt(2))],
                     [(0, radius * math.sqrt(2)), (-q, q)]], xyz, (1, 0, 0), (0, 0, 1))
        sk.Placement.Base.y += length          # sketch normal is -y: start at the far end
        return extrude(name, sk, length)

    def band_outline(name, y, depth):
        return extrude(name, profile(name + 'Sketch', band_segments(), (0, y + depth, 0), (1, 0, 0), (0, 0, 1)), depth)

    helpers = SimpleNamespace(A=A, V=V, init=init, cyl=cyl, box=box, cut=cut, common=common, fuse=fuse,
                              polygon=polygon, hexagon=hexagon, fillet=fillet)

    def register(code, o, rotation, support, label, family, solids=1):
        doc.recompute()
        assert o.Shape.isValid() and len(o.Shape.Solids) == solids, (code, len(o.Shape.Solids))
        masters.addObject(o); o.Label = label
        for key, value in [('PartCode', code), ('PrintSupports', support)]:
            o.addProperty('App::PropertyString', key, 'Manufacturing'); setattr(o, key, value)
        parts[code] = dict(object=o.Name, label=label, print_rotation=rotation, supports=support, family=family,
                           solids=solids)
        return o

    def steel(code, o, label):
        hardware.addObject(o); o.Label = label
        metal[code] = dict(object=o.Name, label=label)
        return o

    # ------------------------------------------------------------ the wall support (rear): Y 0 -> 14.5, back on the wall
    # Three identical supports per rod: no seat, so the bore and the wood-grip ribs run the full height.
    depth = SUP_FRONT - WALL_Y
    front_rim = lambda e: e.BoundBox.YLength < .01 and e.BoundBox.YMin > SUP_FRONT - .5  # noqa: E731
    blanks = {'band': band_outline('BandSupportBlank', WALL_Y, depth)}
    refs['support_blank'] = {f: o.Name for f, o in blanks.items()}

    def ribs(name, long_z):
        # The hook clamp's crossed wood-grip ribs (R0.6 at R11.4: 0.2 mm bite into the Ø22 rod).
        items = []
        for i, z in enumerate((-10, 0, 10)):
            tor = init('Part::Torus', f'{name}CrossRib{i}')
            tor.Radius1 = ACC['RibCentreRadius']; tor.Radius2 = ACC['RibRadius']
            tor.Angle1 = -180; tor.Angle2 = 180; tor.Angle3 = 360
            tor.Placement.Base = V(0, 0, z); items.append(tor)
        for i, x in enumerate((-5.7, 5.7)):
            y = -ACC['RibCentreRadius'] * math.sqrt(3) / 2
            items.append(cyl(f'{name}LongRib{i}', ACC['RibRadius'], 2 * long_z, (x, y, -long_z), (0, 0, 1)))
            for j, z in enumerate((-long_z, long_z)):
                s = init('Part::Sphere', f'{name}RibEnd{i}{j}'); s.Radius = ACC['RibRadius']; s.Placement.Base = V(x, y, z)
                items.append(s)
        return fuse(name + 'CrossedRibs', items)

    def support_body(name, family):
        blank = blanks[family]
        body = fillet(name + 'FrontSoftRim', blank, RIM_ROUND, front_rim)
        bore = cyl(name + 'Bore', 'Parameters.BoreRadius', 70, (0, 0, -35), (0, 0, 1))
        body = cut(name + 'Saddle', body, bore)
        rib_set = common(name + 'LimitedRibs', ribs(name, FAMILIES[family]['long_rib_z']), blank)
        body = fuse(name + 'Ribbed', [body, rib_set])
        # Wall screw: Ø5.5 through, Ø11.5 recess from the floor at Y 5.25 up into the bore (through the ribs).
        hole = cyl(name + 'WallScrewHole', WS_HOLE_D / 2, WS_FLOOR - WALL_Y + 1.5, (0, WALL_Y - 1, 0))
        recess = cyl(name + 'WallScrewRecess', WS_RECESS_D / 2, SUP_FRONT + .1 - WS_FLOOR, (0, WS_FLOOR, 0))
        body = cut(name + 'WallScrewRecessed', cut(name + 'WallScrewDrilled', body, hole), recess)
        refs[name] = dict(bore=bore.Name, ribs=rib_set.Name, ws_hole=hole.Name, ws_recess=recess.Name)
        return body

    pose_support = ('Wall face on the bed. Support-free except the nut-pocket roofs: a two-layer stepped bridge (qualify). '
                    'Bench: drop each M4 nut into its shaft from the wall face, catch it on an M4 x 20 put through from '
                    'the front face and turn: the bolt pulls it over the crush ribs onto its roof. Bolt out, shake upside '
                    'down: the nuts stay.')
    for family, f in FAMILIES.items():
        name = 'BandSupport'
        body, nut = NP.build(helpers, name, support_body(name, family), (-BOLT_X, BOLT_X),
                             mouth=WALL_Y, roof=KIT['M4']['roof_y'], entry=SUP_FRONT)
        refs[name + '_nut'] = dict(nut, kit='M4')
        register(f['support'], body, [90, 0, 0], pose_support,
                 f'Band wall support, M4 — 46 x 28 band x 14.5, SPAX 5 x 50 under the rod, captive M4 nuts '
                 f'(crush ribs {NP.NUT_GRIP:g} grip)', dict(kind='support', kit='M4', family=family, refs=name, nut=name))

    # ------------------------------------------------------------ slim front: Y 15.7 -> 36.0, upright on the bed flat
    # The plain outline first, then the R1.5 front/back rim round over the whole outline except the bed edges.
    fdepth = FRONT_FACE - FRONT_BACK
    fbore = cyl('FrontBore', 'Parameters.BoreRadius', 70, (0, 0, -35), (0, 0, 1))
    mouth = box('FrontMouthTool', (23, 7, 60), (-11.5, -6, -30))      # the hook front's 23 mm entry
    refs.update(front_bore=fbore.Name, front_mouth=mouth.Name)
    for family, f in FAMILIES.items():
        P = 'BandFront'
        outline = band_outline(P + 'Outline', FRONT_BACK, fdepth)
        blank = fillet(P + 'SoftRims', outline, RIM_ROUND,
                       lambda e, zb=f['bed_z']: e.BoundBox.YLength < .01 and e.BoundBox.ZMax > zb + .01)
        entry = cut(P + 'Entry', cut(P + 'Saddle', blank, fbore), mouth)
        refs[family + '_front'] = dict(outline=outline.Name, blank=blank.Name)
        k = KIT['M4']; name = P + 'M4'
        front, tools = entry, []
        for i, x in enumerate((-BOLT_X, BOLT_X)):
            through = house(f'{name}BoltTool{i}', k['hole_d'] / 2, FRONT_FACE + 1 - (FRONT_BACK - 1), (x, FRONT_BACK - 1, 0))
            head = house(f'{name}HeadTool{i}', HEAD_RECESS_R, FRONT_FACE + .5 - BOLT_BEARING, (x, BOLT_BEARING, 0))
            front = cut(f'{name}Recessed{i}', cut(f'{name}Drilled{i}', front, through), head)
            tools.append(dict(through=through.Name, head=head.Name))
        refs[name + '_tools'] = tools
        register(f['front'], front, [0, 0, 0], f'Upright on its bed flat at z = {f["bed_z"]:g}; support-free, no bridges.',
                 f'Slim band wall front, M4 — {f["outline"]}, 20.3 deep, no slot, {k["bolt"]}',
                 dict(kind='front', kit='M4', family=family))

    # ------------------------------------------------------------ optional cover: Y 36.0 -> 40.3, face down
    for family, f in FAMILIES.items():
        P = 'BandCover'
        frame = band_outline(P + 'Outline', COVER_BACK, COVER_T)    # exactly the front's outline; no rim round
        notch = box(P + 'PrisingNotch', (6, 1.1, 1.5), (-3, COVER_BACK - .1, f['bed_z'] - .5))   # 6 x 1 x 1, flat's back edge
        cover = cut(P + 'Notched', frame, notch)
        frame_name = cover.Name
        plug_y0 = COVER_BACK - COVER_PLUG_L           # 11.5 (Y 32.5)
        plug_names, rib_names, items_all = [], [], []
        for i, x in enumerate((-BOLT_X, BOLT_X)):
            core = house(f'{P}Plug{i}Core', COVER_CORE_R, COVER_PLUG_L, (x, plug_y0, 0))
            items = [core]
            for j, angle in enumerate((0, 180, 270)):
                a = math.radians(angle)
                centre = (x + COVER_RIB_CENTRE * math.cos(a), plug_y0 + .4, COVER_RIB_CENTRE * math.sin(a))
                items.append(cyl(f'{P}Plug{i}Rib{j}', COVER_RIB_R, COVER_PLUG_L - .4 + .1, centre))
                lead = init('Part::Cone', f'{P}Plug{i}Lead{j}')
                lead.Radius1 = 0; lead.Radius2 = COVER_RIB_R; lead.Height = .4
                lead.Placement = A.Placement(V(centre[0], plug_y0, centre[2]), A.Rotation(V(0, 0, 1), V(0, 1, 0)))
                items.append(lead)
            plug_names.append(core.Name); rib_names.append([o.Name for o in items[1:]]); items_all += items
        # Fuse one primitive at a time, as the hook cover (pre-fusing tangent rib/cone seams can fail in OCC).
        for o in items_all:
            cover = fuse(f'{P}Union{o.Name}', [cover, o], refine=False)
        refs[family + '_cover'] = dict(frame=frame_name, notch=notch.Name, plugs=plug_names, ribs=rib_names)
        register(f['cover'], cover, [-90, 0, 0], 'Face down; ribbed plugs up; support-free.',
                 f'Band wall cover — 4.3 mm on the front face, two 3.5 mm plugs, {COVER_RIB_CRUSH} rib crush, prising notch',
                 dict(kind='cover', family=family))

    # ------------------------------------------------------------ optional top cap: closed end down, flat mouth
    q = CUFF_EDGE_R / math.sqrt(2)
    for family, f in FAMILIES.items():
        c = f['capz']; P = 'BandCap'
        top, roof, low = c['top_z'], c['roof_z'], f['top'] - 11
        arc_c = (CAP_R - CUFF_EDGE_R, top - CUFF_EDGE_R)
        a45 = (arc_c[0] + q, arc_c[1] + q)
        a22 = (arc_c[0] + CUFF_EDGE_R * math.cos(math.pi / 8), arc_c[1] + CUFF_EDGE_R * math.sin(math.pi / 8))
        face_r = CAP_R - CUFF_EDGE_RUNOUT
        sk = profile(P + 'Profile', [[(0, low), (CAP_R, low)], [(CAP_R, low), (CAP_R, arc_c[1])],
                                     [(CAP_R, arc_c[1]), a22, a45], [a45, (face_r, top)], [(face_r, top), (0, top)],
                                     [(0, top), (0, low)]], (0, 0, 0), (1, 0, 0), (0, 0, 1))
        cap = init('Part::Revolution', P + 'Turned'); cap.Source = sk
        cap.Axis = V(0, 0, 1); cap.Base = V(0, 0, 0); cap.Angle = 360; cap.Solid = True
        cap = cut(P + 'Bored', cap, cyl(P + 'Bore', CAP_BORE_R, roof - low + 1, (0, 0, low - 1), (0, 0, 1)))
        cap_mouth = box(P + 'MouthTool', (40, 40, f['top'] - low + 1), (-20, -20, low - 1))   # sits on the band's flat top
        cap = cut(P + 'Mouth', cap, cap_mouth)
        cap_ribs = []
        for j, angle in enumerate(CAP_RIB_ANGLES):
            a = math.radians(angle)
            radial, tangent = V(math.cos(a), math.sin(a), 0), V(-math.sin(a), math.cos(a), 0)
            centre = radial * (CAP_RIB_TIP + CAP_RIB_R)
            z0 = c['rib_z0']
            stem = cyl(f'{P}RibStem{j}', CAP_RIB_R, roof + .1 - z0, (centre.x, centre.y, z0), (0, 0, 1))
            # 45° lead-in at the open end: the exposed rib starts at the bore wall (u >= 0.05 is inside the wall).
            lead = polygon(f'{P}RibLead{j}', [(-.6, z0 - .1), (.15, z0 - .1), (-.6, z0 + .65)],
                           tuple(centre - tangent * .6), tuple(radial), (0, 0, 1), 1.2)
            cap_ribs.append(cut(f'{P}RampedRib{j}', stem, lead))
        rib_set = fuse(P + 'CrushRibs', cap_ribs)
        cap = fuse(P + 'Ribbed', [cap, rib_set])
        refs[family + '_cap'] = dict(ribs=rib_set.Name, rib_list=[r.Name for r in cap_ribs], mouth=cap_mouth.Name)
        register(f['cap'], cap, [180, 0, 0], 'Closed end down (the first layer is the visible end face); support-free.',
                 f'Band top cap — Ø27, flat mouth on the band top, 3 crush ribs from z {c["rib_z0"]:g}',
                 dict(kind='cap', family=family))

    # ------------------------------------------------------------ the nut-pocket coupon: one pocket per grip, notched
    # Each specimen is the band support's pocket as built (nut_pocket.build: the same shaft from the wall face, roof at
    # Y 9.1 with its stepped bridge, ribs and ramps, the Ø4.3 hole and its countersink at Y 14.5) in a Ø14 boss up to
    # 1 mm above the roof and a Ø9.2 neck above it, in the support's print pose; only the grip differs. A 3 mm foot
    # carries the notches (open vertical cuts).
    specimens, coupon_rows = [], []
    nw, nd, npitch = COUPON_NOTCH
    tw, treach, th = COUPON_TAB
    for i, grip in enumerate(NP.NUT_GRIP_COUPON):
        x = (i - (len(NP.NUT_GRIP_COUPON) - 1) / 2) * COUPON_PITCH
        name = f'NutCoupon{i + 1}'
        boss = cyl(name + 'Boss', COUPON_BOSS_R, KIT['M4']['roof_y'] + COUPON_SHOULDER - WALL_Y, (x, WALL_Y, 0))
        neck = cyl(name + 'Neck', COUPON_NECK_R, depth, (x, WALL_Y, 0))
        tab_z0 = -COUPON_BOSS_R - treach
        foot = box(name + 'Foot', (2 * tw, th, treach + 2), (x - tw, WALL_Y, tab_z0))
        body = fuse(name + 'Blank', [boss, neck, foot])
        notches = [box(f'{name}Notch{j}', (nw, th + .2, nd), (x + (j - i / 2) * npitch - nw / 2, WALL_Y - .1, tab_z0 - .1))
                   for j in range(i + 1)]
        body = cut(name + 'Notched', body, notches[0] if len(notches) == 1 else fuse(name + 'NotchTools', notches))
        body, nut = NP.build(helpers, name, body, (x,), mouth=WALL_Y, roof=KIT['M4']['roof_y'], entry=SUP_FRONT, grip=grip)
        refs[name + '_nut'] = dict(nut, kit='M4')
        specimens.append(body)
        coupon_rows.append(dict(notches=i + 1, grip=grip, x=x, production=abs(grip - NP.NUT_GRIP) < 1e-9, name=name,
                                notch_tools=[n.Name for n in notches], rib_proud=round(NP.rib_proud(grip), 3),
                                rib_width_at_flat=round(NP.rib_width(grip), 3)))
    coupon = init('Part::Compound', 'NutPocketCoupon'); coupon.Links = specimens
    refs['coupon'] = coupon_rows
    register(COUPON, coupon, [90, 0, 0],
             f'{len(specimens)} separate specimens, wall face (the notched foot) down, as the band support; no supports. '
             f'Notches 1..{len(specimens)} = '
             f'grip {" / ".join(f"{g:g}" for g in NP.NUT_GRIP_COUPON)} mm a side (production {NP.NUT_GRIP:g} = '
             f'{[r["notches"] for r in coupon_rows if r["production"]][0]} notches).',
             f'Nut-pocket coupon — the band support\'s M4 pocket at {len(specimens)} crush-rib grips, notched 1..{len(specimens)}',
             dict(kind='coupon', kit='M4', family='band', nut=None), solids=len(specimens))

    # ------------------------------------------------------------ hardware envelopes (threads are plain cylinders)
    def bolt(name, r, length, headr, headh, xyz, direction):
        d = V(*direction); p = V(*xyz)
        return fuse(name, [cyl(name + 'Shank', r, length, xyz, direction),
                           cyl(name + 'Head', headr, headh, tuple(p - d * headh), direction)])

    for kit, k in KIT.items():
        for i, x in enumerate((-BOLT_X, BOLT_X)):
            steel(f'{kit.lower()}-bolt-{i}', bolt(f'Clamp{kit}Bolt{i}', k['d'] / 2, BOLT_L, k['head_r'], k['head_k'],
                                                  (x, BOLT_BEARING, 0), (0, -1, 0)), k['bolt'])
            n = hexagon(f'Clamp{kit}NutBlank{i}', k['nut_af'], k['nut_m'], (x, NUT_SEAT_Y, 0))
            n = cut(f'Clamp{kit}Nut{i}', n, cyl(f'Clamp{kit}NutThread{i}', k['thread_r'], k['nut_m'] + 1, (x, NUT_SEAT_Y - .5, 0)))
            steel(f'{kit.lower()}-nut-{i}', n, k['nut'])
    head = cyl('WallScrewHeadBlank', SCREW_HEAD_D / 2, SCREW_HEAD_K, (0, WS_FLOOR, 0))
    head = fillet('WallScrewHead', head, SCREW_HEAD_ROUND, lambda e: e.BoundBox.YLength < .01 and e.BoundBox.YMin > WS_FLOOR + 1)
    shank = cyl('WallScrewShank', SCREW_D / 2, WS_L, (0, WS_FLOOR, 0), (0, -1, 0))
    steel('wall-screw', fuse('WallScrew', [head, shank]), 'SPAX Halbrundkopf 5 x 50 T20 WIROX (0201010500503) — head Ø9.9 x 3.4')
    plug = cut('WallPlug', cyl('WallPlugBody', PLUG_D / 2, PLUG_L, (0, WALL_Y, 0), (0, -1, 0)),
               cyl('WallPlugBore', SCREW_D / 2, PLUG_L + 2, (0, WALL_Y + 1, 0), (0, -1, 0)))
    steel('wall-plug', plug, 'fischer DuoPower 6 x 30, flush (envelope Ø6 with the screw envelope bored out)')
    wall = cut('ContextWall', box('ContextWallSlab', (240, 80, 300), (-120, WALL_Y - 80, -150)),
               cyl('ContextWallHole', WALL_HOLE_D / 2, WALL_HOLE_DEPTH, (0, WALL_Y, 0), (0, -1, 0)))
    rod = cyl('ContextRod', DOWEL_D / 2, 80, (0, 0, -40), (0, 0, 1))
    for o in (wall, rod):
        context.addObject(o)
    refs.update(wall=wall.Name, rod=rod.Name)
    doc.recompute()
    for o in doc.Objects:
        if hasattr(o, 'Visibility'):
            o.Visibility = False
    for code in ('band-support', 'band-front', 'band-cover'):
        doc.getObject(parts[code]['object']).Visibility = True
    doc.recompute()
    doc.saveAs(str(CAD / 'wall-clamp.FCStd'))
    for backup in CAD.glob('wall-clamp.*.FCBak'):     # FreeCAD's own backup of the previous build
        backup.unlink()

    for code in RETIRED_PARTS:      # an older build may have left them
        (CAD / f'{code}.step').unlink(missing_ok=True); (PRINT / f'{code}.stl').unlink(missing_ok=True)
    for code, rec in parts.items():
        obj = doc.getObject(rec['object'])
        SE.write_step(CAD / (code + '.step'), lambda f, obj=obj: Part.export([obj], f))   # same geometry: the file stays
        rec['step'] = 'cad/wall-clamp/' + code + '.step'
        rec['stl'] = 'print/wall-clamp/' + code + '.stl'
        shape = print_pose_shape(obj.Shape, rec['print_rotation'])
        bb = shape.optimalBoundingBox()
        offset = V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)
        shape.translate(offset); rec['print_translation'] = list(offset)
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=.03, AngularDeflection=.1, Relative=False)
        mesh.write(str(ROOT / rec['stl']))
        bb = shape.optimalBoundingBox()
        rec['print_size_mm'] = [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)]
    manifest = dict(
        build_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        params_sha256=hashlib.sha256((ROOT / 'scripts/params.py').read_bytes()).hexdigest(),
        nut_pocket_sha256=hashlib.sha256((ROOT / 'scripts/nut_pocket.py').read_bytes()).hexdigest(),
        accessories_values=dict(source='scripts/accessories.py P, duplicated', values=ACC),
        band=dict(half_width=BAND_HALF_W, half_height=BAND_HALF_H, corner_r=BAND_R, segments=band_segments(),
                  print_pose='upright on the bed flat: no bridges, full head bearing; face down was rejected: its Ø7.5 '
                             'head-recess floors become stepped-bridge ceilings that cut the M4 head bearing from 24 to '
                             'about 10 mm², and the face edge could not take the R1.5'),
        families=FAMILIES, parameters=PARAMETERS, kits=KIT, parts=parts, hardware=metal, references=refs,
        nut_pocket=dict(NP.summary(), source='scripts/nut_pocket.py', roof_from_wall=KIT['M4']['roof_y'] - WALL_Y,
                        why='2026-10-29 (Andrey): the first pocket (R0.4 ribs, 0.18 grip) printed loose; the nut slid '
                            'back toward the wall and tilted, and the bolt was hard to start'),
        coupon=dict(part=COUPON, specimens=coupon_rows, boss_d=2 * COUPON_BOSS_R, neck_d=2 * COUPON_NECK_R,
                    shoulder_from_wall=KIT['M4']['roof_y'] + COUPON_SHOULDER - WALL_Y, pitch=COUPON_PITCH,
                    print_time='Bambu Studio 02.08.02.61 CLI, sliced as the STL lies on a Textured PEI plate with the '
                               'system presets Bambu Lab H2S 0.4 nozzle, 0.20mm Standard @BBL H2S and Bambu PETG Basic '
                               '@BBL H2S, each resolved through its inherits chain and its include templates (per level: '
                               'the parent, then its includes, then its own keys): 22m07s model printing time, 27m38s '
                               'total estimated time (with the start gcode), 5.5 g; sliced 2026-10-30',
                    rule='AGENTS.md: >= 0.2 mm steps over 0.8 mm, skewed tight, production in the looser half; Andrey\'s '
                         'pick becomes NUT_GRIP in scripts/nut_pocket.py (one number for every part)',
                    test='Per specimen: pull an M4 nut in with an M4 x 20 from the top (the bench step), take the bolt '
                         'out, shake it upside down (the nut must stay), then start the bolt again by hand.'),
        cover=dict(back_y=COVER_BACK, thickness=COVER_T, plug_length=COVER_PLUG_L, core_r=COVER_CORE_R, rib_r=COVER_RIB_R,
                   rib_crush=COVER_RIB_CRUSH, rib_crush_min=COVER_RIB_CRUSH_MIN, rib_centre=COVER_RIB_CENTRE,
                   note='Seated on the front face; rib crush is one number (coupon-2: 0.25 / 0.35 / 0.45)'),
        wall_screw=dict(screw='SPAX Halbrundkopf 5 x 50 T20 WIROX, art. 0201010500503', length=WS_L, floor_y=WS_FLOOR,
                        floor_from_wall=WS_FLOOR - WALL_Y, hole_d=WS_HOLE_D, recess_d=WS_RECESS_D,
                        head_d_spec=list(SCREW_HEAD_D_SPEC), head_k=SCREW_HEAD_K, thread_d_range=list(SCREW_THREAD_D_RANGE),
                        tilt_bound_deg=WS_TILT_MAX, plug=f'fischer DuoPower {PLUG_D:g} x {PLUG_L:g}',
                        wall_hole=[WALL_HOLE_D, WALL_HOLE_DEPTH]),
        rod=dict(d_range=list(ROD_D_RANGE), length_range=[ROD_MIN, ROD_MAX], nominal=ROD_NOMINAL,
                 top_above_top_clamp=list(ROD_TOP_ABOVE), end_beyond_end_bands_nominal=ROD_END,
                 clamp_placement_tol=TOP_PLACEMENT_TOL, print_size_err=PRINT_SIZE_ERR),
        vertical_hold=(
            'FRICTION ONLY. Since 2026-10-28 there is no seat and no stop: the rod and everything hung on it are held '
            'vertically by the three clamps\' friction alone. Fresh estimate per clamp 4·μ·F (both saddles, two bolts): '
            '~125 N at snug 0.1 N·m, ~310 N at 0.25 N·m (μ 0.25, K 0.2) — an estimate, not a rating. PETG / PLA-CF creep '
            'and the pine\'s 0.15-0.2 mm seasonal diameter change can relax the preload toward zero, and then nothing '
            'catches the rod. Qualify with a sustained pull-down test on printed clamps before loading a wall; re-snug '
            'seasonally.'),
        band_strength=(
            'Band vs the dropped round drum, same depth: the crown section in front of the rod is 28 instead of 46 tall, '
            'so its bending stress is x1.64 (worst-case point contact: 23.9 vs 14.5 MPa per 100 N of bolt preload, 71.6 '
            'vs 43.6 at ~300 N) and the front is 1.64x more flexible; saddle and rib contact pressure x1.64 (28 vs 46 '
            'long); the single-screw support tilts on a 28 instead of 46 mm footprint (edge force x1.64). Friction is '
            'unchanged. Tighten snug and crush-test a printed band front before use.'),
        hook_spacing=dict(source='scripts/integrate.py: check hook_room_next_to_band_wall_clamps',
                          values='cad/integration/layout.json: rules.hook_room_next_to_wall_clamps_mm and '
                                 'rules.wall_clamp_height_windows_z',
                          note='computed on the CAD for every hook base (wall clamp centre to hook centre)'),
        install_requirements=[
            'Bench: drop each M4 nut into its shaft from the wall face, catch it on an M4 x 20 put through from the '
            'front face and turn: the ramps centre it and the bolt pulls it over the crush ribs onto its roof. Take the '
            'bolt out and shake the support upside down: the nuts must stay.',
            'Drill each wall hole Ø6 x 50 square to the wall (aim within 3°); the seated-head check below, not the drilling, is the acceptance.',
            'Seat each SPAX head fully and centred BEFORE the rod goes in. Acceptance, a direct clearance criterion: a 0.5 mm '
            'feeler must not enter under the head rim anywhere (rim gap < 0.5 keeps the head top <= Y 9.30, >= 0.40 from the '
            'worst rod back). Use a narrow or bent blade that reaches the whole rim inside the Ø11.5 recess, and prove it '
            'first on a deliberately lifted head (positive control); a rim the blade cannot reach is NOT a pass. The 0.5 '
            'feeler is not a proof of <= 3° tilt (that would need 0.48 for a Ø9.3 head).',
            'Tighten the wall screws by hand (PETG bearing 44-63 mm²); sustained-load test still to do.',
            'Hold the rod with its top 2-10 mm (nominal 6) above the top band; snug both bolts of the top and the '
            'bottom front alternately, then the middle. The rod hangs on friction only (vertical_hold).',
            'Covers: press on until the back face sits on the front face (prising notch down).',
            'Keep >= 44 mm between neighbouring bands (90 mm pitch).'],
        bom_per_rod=BOM,
        retired=dict(parts=RETIRED_PARTS, checks={
            'bottom_seat_integral_front_slides_on': 'seat dropped with wall-support-bottom; the slide-on part continues as '
                                                    'front_slides_on_over_rod',
            'round_front_outline_matches_committed_hook_clamp_front': 'the round wall front was dropped 2026-10-29; the '
                                                                      'band has no hook counterpart. The shared numbers '
                                                                      'continue in shared_numbers_match_hook_clamp'}),
        cleanups=['wall_clamp.py duplicates accessories.py build() helpers (cyl/box/fuse/house/hexagon/fillet): lift them into one shared module',
                  'wall_clamp.py duplicates the hook clamp numbers (ACC): import them instead'],
        status='Unprinted; untested; no load rating (the first band support print found the loose nut pocket)',
        coordinates='Clamp-local: rod axis x = y = 0, clamp centre z = 0, wall at y = -21, +y into the room; Y = y + 21')
    (CAD / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'Built wall-clamp.FCStd, {len(parts)} STEP parts and {len(parts)} print-pose STLs.')
    A.closeDocument(doc.Name)


def print_pose_shape(shape, rotation):
    s = shape.copy()
    for axis, angle in zip((V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), rotation):
        if angle:
            s.rotate(V(0, 0, 0), axis, angle)
    return s


AMAZON = 'https://www.amazon.de/dp/'
BOM = dict(
    printed_required=[
        dict(part='band-support', qty=3, material='PETG', note='three identical supports'),
        dict(part='band-front', qty=3, material='PLA-CF graphite / stone (open)', note='upright on the bed flat')],
    printed_optional=[
        dict(part='band-cover', qty=3, note='seated on the front face'),
        dict(part='band-cap', qty=1, note='top end only; the bottom end grain stays visible'),
        dict(part='nut-pocket-coupon', qty='1 (once)', note='four nut pockets, notches 1..4: pick the grip first')],
    metal=[
        dict(item='SPAX Universalschraube Halbrundkopf 5 x 50, T20, WIROX, art. 0201010500503', qty=3,
             link=AMAZON + 'B00725B2KS', pack='100 pcs (amazon.de title matches the article number)'),
        dict(item='fischer DuoPower 6 x 30', qty=3, link=AMAZON + 'B019ETZ2ZU', pack='100 pcs, already the frame plug'),
        dict(item='ISO 4762 / DIN 912 M4 x 20 A2', qty=6, link=AMAZON + 'B01IMH0XJK',
             pack='SC-Normteile SC912, 50 pcs (opened 2026-10-28): a 5-rod wall needs 30. The DSM kit B099X4HFBS has '
                  '10, enough for one rod'),
        dict(item='M4 nut, 7 AF x 3.2 (DIN 934 = ISO 4032 size)', qty=6, link=AMAZON + 'B01H8XRTL4',
             pack='SC-Normteile SC934, 50 pcs (opened 2026-10-28): a 5-rod wall needs 30. The DSM kit has 40, but '
                  'seven hooks on M4 clamps use 14 of them (the pictured layout 8)')],
    tools=['Bosch Ø6 masonry CYL-3 ' + AMAZON + 'B00141B3UA (as today)', 'T20 bit', '3 mm hex key (M4)',
           'spirit level', '0.5 mm narrow or bent feeler (head-seat check)'],
    per_rod_totals='6 required prints + 4 optional; 15 metal (3 screws, 6 bolts, 6 nuts) + 3 plastic wall plugs; no rod drilling')


# ---------------------------------------------------------------- preview render (headless Blender)
def render(family):
    manifest = json.loads((CAD / 'manifest.json').read_text())
    assert manifest['build_source_sha256'] == hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'Stale build: run wall_clamp.py first'
    f = FAMILIES[family]
    doc = A.openDocument(str(CAD / 'wall-clamp.FCStd'))
    doc.recompute()
    obj = lambda name: doc.getObject(name).Shape  # noqa: E731
    part = lambda code: obj(manifest['parts'][code]['object'])  # noqa: E731
    meshes = {}

    def add(key, shape, mat, rows):
        # Global frame for the picture: wall plane y = 0, rod at x = 0, z = 0 at the rod bottom.
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=.08, AngularDeflection=.2, Relative=False)
        vertices, triangles = mesh.Topology
        meshes[key] = dict(vertices=[[v.x, v.y, v.z] for v in vertices], triangles=[list(t) for t in triangles],
                           material=mat, offsets=[[0, AXIS_Y, z] for z in rows])
    rows = list(f['clamp_z'].values())
    add('support', part(f['support']), 'graphite', rows)
    add('front', part(f['front']), 'graphite', rows)
    add('cover', part(f['cover']), 'graphite', rows)
    add('cap', part(f['cap']), 'graphite', [f['clamp_z']['top']])
    add('bolts', Part.makeCompound([obj(manifest['hardware'][f'm4-bolt-{i}']['object']) for i in range(2)]), 'steel', rows)
    rod = Part.makeCylinder(DOWEL_D / 2, ROD_NOMINAL, V(0, 0, 0), V(0, 0, 1))
    mesh = MeshPart.meshFromShape(Shape=rod, LinearDeflection=.05, AngularDeflection=.1, Relative=False)
    vertices, triangles = mesh.Topology
    meshes['rod'] = dict(vertices=[[v.x, v.y, v.z] for v in vertices], triangles=[list(t) for t in triangles],
                         material='pine', offsets=[[0, AXIS_Y, 0]])
    A.closeDocument(doc.Name)
    work = Path(tempfile.mkdtemp(prefix='wall-clamp-render-'))
    (work / 'geometry.json').write_text(json.dumps(meshes))
    command = ['/Applications/Blender.app/Contents/MacOS/Blender', '-b', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
               '--', '--render-worker', str(work)]
    with (work / 'render.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode or not all((work / f'{n}.png').exists() for n in ('front', 'three-quarter', 'close-up')):
        print((work / 'render.log').read_text()[-4000:]); raise SystemExit(result.returncode or 1)
    from PIL import Image, ImageDraw, ImageFont
    views = [Image.open(work / f'{n}.png').convert('RGB') for n in ('front', 'three-quarter', 'close-up')]
    h = max(v.size[1] for v in views)
    canvas = Image.new('RGB', (sum(v.size[0] for v in views) + 40 * 4, h + 190), (237, 234, 225))
    fonts = Path('/System/Library/Fonts/Supplemental')
    big = ImageFont.truetype(str(fonts / 'Arial.ttf'), 30); small = ImageFont.truetype(str(fonts / 'Arial.ttf'), 19)
    draw = ImageDraw.Draw(canvas)
    z = f['clamp_z']
    shape = '46 x 28 R8 bands'
    title = 'BAND WALL CLAMP PREVIEW'
    draw.text((40, 26), f'{title} — one rod, three identical wall clamps (no hole in the rod)', font=big, fill=(44, 48, 45))
    draw.text((40, 70), f'Clamps at z {z["bottom"]:g} / {z["middle"]:g} / {z["top"]:g} · {shape} 40.3 off the wall with '
              f'covers · top cap Ø27 · the rod hangs on clamp friction · from the FreeCAD model, unprinted', font=small,
              fill=(93, 94, 87))
    x = 40
    for view, caption in zip(views, ('Front, from the room (1500 mm rod)', '3/4 view', '3/4 close-up: top clamp + cap')):
        canvas.paste(view, (x, 120)); draw.text((x, 130 + h), caption, font=small, fill=(60, 62, 58)); x += view.size[0] + 40
    out = CONCEPT / 'band_clamp_preview.png'
    canvas.save(out)
    print('Rendered', out)


def render_worker(work):
    import bpy
    from mathutils import Vector
    data = json.loads((work / 'geometry.json').read_text())
    materials = {}

    def material(name, color, roughness=.48, metal=0.):
        mat = bpy.data.materials.new(name); mat.use_nodes = True
        bs = mat.node_tree.nodes.get('Principled BSDF')
        bs.inputs['Base Color'].default_value = (*color, 1)
        bs.inputs['Roughness'].default_value = roughness
        bs.inputs['Metallic'].default_value = metal
        materials[name] = mat
        return mat

    material('graphite', (.055, .061, .059), .43)
    material('steel', (.42, .46, .49), .27, .88)
    material('wall', (.80, .78, .72), .78)
    pine = material('pine', (.71, .62, .52), .55)
    color = TEXTURES / 'Wood096_2K-JPG_Color.jpg'
    if color.exists():
        nodes, links = pine.node_tree.nodes, pine.node_tree.links
        tex = nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(color))
        links.new(tex.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])

    def scene_objects():
        bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
        bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, .75), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.materials.append(materials['wall'])
        for key, rec in data.items():
            for n, off in enumerate(rec['offsets']):
                mesh = bpy.data.meshes.new(f'{key}{n}')
                mesh.from_pydata([((p[0] + off[0]) / 1000, (p[1] + off[1]) / 1000, (p[2] + off[2]) / 1000)
                                  for p in rec['vertices']], [], rec['triangles'])
                mesh.update()
                if key == 'rod':
                    uv = mesh.uv_layers.new(name='grain')
                    for poly in mesh.polygons:
                        for i in poly.loop_indices:
                            p = rec['vertices'][mesh.loops[i].vertex_index]
                            uv.data[i].uv = (.2 + (math.atan2(p[0], p[1]) / (2 * math.pi) + .5) * .15, p[2] / 450)
                ob = bpy.data.objects.new(f'{key}{n}', mesh); bpy.context.collection.objects.link(ob)
                ob.data.materials.append(materials[rec['material']])
                for poly in mesh.polygons:
                    poly.use_smooth = True
                mod = ob.modifiers.new('hard edges', 'EDGE_SPLIT'); mod.split_angle = .55

    def light(name, xyz, power, size, target):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = power; ld.shape = 'DISK'; ld.size = size
        ob = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(ob)
        ob.location = Vector(xyz); ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    def shoot(name, eye, target, size, ortho=None, lens=55, power=1.):
        scene_objects()
        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'; scene.cycles.samples = 48; scene.cycles.use_denoising = True
        scene.render.resolution_x, scene.render.resolution_y = size; scene.render.resolution_percentage = 100
        scene.world.use_nodes = True
        bg = scene.world.node_tree.nodes.get('Background')
        bg.inputs['Color'].default_value = (.80, .78, .72, 1); bg.inputs['Strength'].default_value = .8
        scene.view_settings.view_transform = 'AgX'; scene.view_settings.exposure = -1.6
        cam = bpy.data.cameras.new('Camera'); ob = bpy.data.objects.new('Camera', cam)
        bpy.context.collection.objects.link(ob); scene.camera = ob
        ob.location = Vector(eye); ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()
        if ortho:
            cam.type = 'ORTHO'; cam.ortho_scale = ortho
        else:
            cam.lens = lens
        cam.sensor_fit = 'AUTO'; cam.clip_start = .001; cam.clip_end = 100
        t = Vector(target); span = (Vector(eye) - t).length
        light('Key', tuple(t + Vector((-.5, .7, .6)) * span), 60 * power * span ** 2, .5 * span, target)
        light('Fill', tuple(t + Vector((.7, .8, .2)) * span), 25 * power * span ** 2, .7 * span, target)
        scene.render.filepath = str(work / (name + '.png'))
        bpy.ops.render.render(write_still=True)

    shoot('front', (0, 3.0, .76), (0, 0, .76), (520, 1500), ortho=1.62, power=.9)
    shoot('three-quarter', (1.9, 2.2, 1.35), (0, .02, .74), (700, 1500), lens=50)
    shoot('close-up', (.18, .26, 1.56), (0, .025, 1.475), (900, 1500), lens=60)


if __name__ == '__main__':
    if '--render-worker' in sys.argv:
        render_worker(Path(sys.argv[sys.argv.index('--render-worker') + 1]))
    elif '--render' in sys.argv:
        for family in FAMILIES:
            render(family)
    else:
        build()

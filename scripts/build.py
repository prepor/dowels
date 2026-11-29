"""Build the native, editable FreeCAD model of the Dowel Wall Storage v3 frame.

Run with FreeCAD's bundled Python (no GUI):
    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/build.py

Everything is native Part/Sketcher features; assemblies are App::Links. The
`Parameters` spreadsheet drives the layout live (FirstDowelX, Pitch, MiddleZ,
TopLedgeInner, DowelLength, CuffHeight); section dimensions are script-driven
from scripts/params.py. Outputs: cad/ (FCStd, STEP, model.json) and print/
(STL in print pose). Accessories (clamp, tile, heads) are a separate package.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402
import MeshPart  # noqa: E402
import params as P  # noqa: E402
import stable_export as SE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CAD, PRINT = ROOT / 'cad', ROOT / 'print'
CAD.mkdir(exist_ok=True)
PRINT.mkdir(exist_ok=True)
V = A.Vector
ROT0 = A.Rotation()
FLIP_Y = A.Rotation(V(0, 1, 0), 180)       # bottom supports/caps: x -> -x, z -> -z
FLIP_Z = A.Rotation(V(0, 0, 1), 180)

doc = A.newDocument('DowelWallStorageV3')
doc.Label = 'Dowel Wall Storage v3 — frame (supports, end caps, dots, counterbore depth ring)'
doc.Comment = ('2026-10-25. Native editable construction. Unprinted and untested; no load rating. '
               'Accessories are a separate package.')
SE.set_licence(doc)                         # CC BY 4.0 (stable_export.py)

# ------------------------------------------------------------------ spreadsheet
LIVE = 'LIVE: drives the model; edit, then recompute'
SCRIPT = 'script-driven: change scripts/params.py and run build.py'
SHEET = [
    ('FirstDowelX', P.DOWEL_X[0], LIVE + ' (axis of dowel 1)'),
    ('Pitch', P.PITCH, LIVE + ' (spec: 90)'),
    ('MiddleZ', P.Z_MIDDLE, LIVE + ' (middle fixing row and dots)'),
    ('TopLedgeInner', P.Z_TOP_LEDGE_INNER, LIVE + f' (top ledge underside: nominal rod + {P.TOP_FLOAT:g} mm float)'),
    ('DowelLength', P.ROD_NOMINAL, LIVE + ' (1498-1502 accepted)'),
    ('CuffHeight', P.CUFF_H, LIVE + f' (end cap length; {P.CUFF_H:g} covers the top float and the counterbore)'),
    ('DowelDiameter', P.DOWEL_D, SCRIPT),
    ('WallGap', P.WALL_GAP, SCRIPT + ' (frozen 10)'),
    ('LedgeThickness', P.LEDGE_T, SCRIPT),
    ('SpineWidth', P.SPINE_W, SCRIPT),
    ('CradleRadius', P.CRADLE_R, SCRIPT),
    ('LandAngle', P.LAND_ANGLE, SCRIPT + ' (deg)'),
    ('ScrewLength', P.SCREW_L, SCRIPT + ' (SPAX pan head 5 x 70, under the head)'),
    ('RodHole', P.ROD_HOLE_D, SCRIPT + ' (Ø6 brad-point clearance hole)'),
    ('CounterboreDepth', P.CB_DEPTH, SCRIPT + f' (Ø{P.CB_D:g} DIN 373 counterbore, from the crown)'),
    ('EndEdgeDistance', P.END_EDGE_DIST, SCRIPT + ' (ledge inner face -> end screw axis)'),
    ('SupportBackY', P.SUPPORT_BACK_Y, SCRIPT + ' (flat wall face; the 1.1 mm tape lies between, 0.5 in the model)'),
    ('CuffDiameter', P.CUFF_D, SCRIPT),
    ('FreeFaceOffset', P.FREE_FACE_OFFSET, SCRIPT + ' (screw axis -> the support\'s free face)'),
]
DERIVED = [
    ('TopRowZ', f'=TopLedgeInner + {P.LEDGE_T} mm', 'top ledge outer face'),
    ('CuffMouth', f'={P.CUFF_TOP_Z} mm - CuffHeight', 'cuff mouth, spine-local'),
]
sheet = doc.addObject('Spreadsheet::Sheet', 'Parameters')
sheet.Label = 'Parameters — mm (v3 frame)'
for cell, text in (('A1', 'Parameter'), ('B1', 'mm'), ('C1', 'Basis')):
    sheet.set(cell, text)
for row, (name, value_, basis) in enumerate(SHEET, 2):
    sheet.set(f'A{row}', name)
    sheet.set(f'B{row}', f'={value_} mm')
    sheet.setAlias(f'B{row}', name)
    sheet.set(f'C{row}', basis)
for row, (name, formula, basis) in enumerate(DERIVED, len(SHEET) + 2):
    sheet.set(f'A{row}', name)
    sheet.set(f'B{row}', formula)
    sheet.setAlias(f'B{row}', name)
    sheet.set(f'C{row}', 'derived (live): ' + basis)
sheet.setColumnWidth('A', 190)
sheet.setColumnWidth('B', 90)
sheet.setColumnWidth('C', 420)
doc.recompute()


def S(alias):
    return 'Parameters.' + alias


def X(i):
    """Live x of dowel i (0-based)."""
    return f'{S("FirstDowelX")} + {i} * {S("Pitch")}'


ROW_Z = {'top': S('TopRowZ'), 'middle': S('MiddleZ'), 'bottom': None}   # bottom row is the fixed datum


def zexpr(row, offset):
    """Live z of a point `offset` from the row's spine origin (None for the fixed bottom row)."""
    return None if ROW_Z[row] is None else f'{ROW_Z[row]} + ({offset} mm)'


# ------------------------------------------------------------------ helpers
def group(name, label):
    o = doc.addObject('App::DocumentObjectGroup', name)
    o.Label = label
    return o


construction = group('Construction', 'Construction — native features (expand to edit)')
parts_group = group('Parts', 'Printable parts — sources')
hardware_group = group('Hardware', 'Bought hardware — nominal envelopes, no threads')
asm_spines = group('Wall_Spines', 'Wall — hidden supports (default)')
asm_cbore = group('Counterbore', 'Piloted counterbore DIN 373 in the Ø6 hole of dowel 3, middle, depth ring')
asm_drill = group('Bench_Drill', 'Bench drilling: the Ø6 brad-point through the middle support of dowel 3 and the rod')

COLORS = {
    'stone': (0.74, 0.70, 0.62), 'pine': (0.71, 0.62, 0.52), 'steel': (0.64, 0.66, 0.68),
    'brass': (0.80, 0.62, 0.30), 'tool': (0.30, 0.31, 0.32),
}


def colour(o, role):
    try:
        m = o.ShapeMaterial
        m.setAppearanceValue('DiffuseColor', '(%.3f, %.3f, %.3f, 1)' % COLORS[role])
        o.ShapeMaterial = m
    except Exception:  # noqa: BLE001  (appearance is cosmetic)
        pass


def init(o, name):
    o.Label = name.replace('_', ' ')
    o.Visibility = False
    construction.addObject(o)
    return o


def value(o, prop, v):
    if isinstance(v, str):
        o.setExpression(prop, v)
    else:
        setattr(o, prop, v)


def live(o, prop, expr):
    if expr is not None:
        o.setExpression(prop, expr)
    return o


def box(name, x0, x1, y0, y1, z0, z1):
    o = init(doc.addObject('Part::Box', name), name)
    o.Length, o.Width, o.Height = x1 - x0, y1 - y0, z1 - z0
    o.Placement = A.Placement(V(x0, y0, z0), ROT0)
    return o


def rbox(name, dims, centre, rot):
    """Box of size dims (local x, y, z) centred at `centre`, rotated by `rot`."""
    o = init(doc.addObject('Part::Box', name), name)
    o.Length, o.Width, o.Height = dims
    o.Placement = A.Placement(V(*centre), rot).multiply(
        A.Placement(V(-dims[0] / 2, -dims[1] / 2, -dims[2] / 2), ROT0))
    return o


def cyl(name, r, h, base, axis=(0, 0, 1)):
    o = init(doc.addObject('Part::Cylinder', name), name)
    value(o, 'Radius', r)
    value(o, 'Height', h)
    o.Placement = A.Placement(V(*base), A.Rotation(V(0, 0, 1), V(*axis)))
    return o


def ycyl(name, r, x, z, y0, y1):
    return cyl(name, r, y1 - y0, (x, y0, z), (0, 1, 0))


def cone(name, r1, r2, h, base, axis=(0, 0, 1)):
    o = init(doc.addObject('Part::Cone', name), name)
    o.Radius1, o.Radius2, o.Height = r1, r2, h
    o.Placement = A.Placement(V(*base), A.Rotation(V(0, 0, 1), V(*axis)))
    return o


def boolean(kind, name, a, b):
    o = init(doc.addObject('Part::' + kind, name), name)
    o.Base, o.Tool, o.Refine = a, b, True
    return o


def cut(name, a, b):
    return boolean('Cut', name, a, b)


def common(name, a, b):
    return boolean('Common', name, a, b)


def fuse(name, items):
    if len(items) == 1:
        return items[0]
    o = init(doc.addObject('Part::MultiFuse', name), name)
    o.Shapes, o.Refine = items, True
    return o


def cut_all(name, base, tools):
    return cut(name, base, fuse(name + '_tools', tools))


def tube(name, ro, ri, h, base, axis):
    d = V(*axis)
    inner = cyl(name + '_bore', ri, h + 0.2, tuple(V(*base) - d * 0.1), axis)
    return cut(name, cyl(name + '_outer', ro, h, base, axis), inner)


def polygon(name, points, start, u, v, length):
    """Fully blocked native sketch, extruded `length` along the sketch normal u x v."""
    sk = init(doc.addObject('Sketcher::SketchObject', name + '_profile'), name + '_profile')
    for i, p in enumerate(points):
        q = points[(i + 1) % len(points)]
        idx = sk.addGeometry(Part.LineSegment(V(*p, 0), V(*q, 0)), False)
        sk.addConstraint(Sketcher.Constraint('Block', idx))
    u, v = V(*u), V(*v)
    sk.Placement = A.Placement(V(*start), A.Rotation(u, v, u.cross(v), 'ZXY'))
    o = init(doc.addObject('Part::Extrusion', name), name)
    o.Base, o.DirMode, o.LengthFwd, o.Solid = sk, 'Normal', length, True
    return o


def revolved(name, segments, base, axis=(0, 0, 1)):
    """Fully blocked native sketch in the (radius, axial) half-plane through `base`, revolved 360° about `axis`.
    segments: ('line', p, q) or ('arc', centre, r, a0, a1), angles in degrees counter-clockwise."""
    sk = init(doc.addObject('Sketcher::SketchObject', name + '_profile'), name + '_profile')
    for seg in segments:
        if seg[0] == 'line':
            g = Part.LineSegment(V(*seg[1], 0), V(*seg[2], 0))
        else:
            _, c, r, a0, a1 = seg
            g = Part.ArcOfCircle(Part.Circle(V(*c, 0), V(0, 0, 1), r), math.radians(a0), math.radians(a1))
        sk.addConstraint(Sketcher.Constraint('Block', sk.addGeometry(g, False)))
    a = V(*axis)
    u = V(1, 0, 0) if abs(a.x) < 0.9 else V(0, 1, 0)
    sk.Placement = A.Placement(V(*base), A.Rotation(u, a, u.cross(a), 'ZXY'))
    o = init(doc.addObject('Part::Revolution', name), name)
    o.Source, o.Base, o.Axis, o.Angle, o.Solid = sk, V(*base), a, 360.0, True
    return o


def edge_index(shape, pred):
    for i, e in enumerate(shape.Edges):
        if pred(e):
            return i + 1
    raise RuntimeError('edge not found')


def radial_box(name, dims, radius, angle, z_mid, centre_y=P.AXIS_Y):
    """Box centred `radius` from the dowel axis at `angle` deg from -y (positive toward +x).
    Local x = tangential, local y = radial."""
    a = math.radians(angle)
    c = (radius * math.sin(a), centre_y - radius * math.cos(a), z_mid)
    return rbox(name, dims, c, A.Rotation(V(0, 0, 1), angle))


def side(s):
    return 'R' if s > 0 else 'L'


# ------------------------------------------------------------------ registries
SOURCES, HARDWARE, ASSEMBLIES = {}, {}, {}


def part(code, obj, label, qty, rot, notes, role='stone', variant='default', group_='frame'):
    obj.Label = label
    obj.addProperty('App::PropertyString', 'PartCode', 'Frame')
    obj.PartCode = code
    obj.addProperty('App::PropertyString', 'PrintNotes', 'Frame')
    obj.PrintNotes = notes
    parts_group.addObject(obj)
    colour(obj, role)
    SOURCES[code] = dict(object=obj.Name, label=label, quantity=qty, print_rotation=list(rot),
                         print_notes=notes, role=role, variant=variant, group=group_)
    return obj


def hardware(code, obj, label, role='steel'):
    obj.Label = label
    hardware_group.addObject(obj)
    colour(obj, role)
    HARDWARE[code] = dict(object=obj.Name, label=label, role=role)
    return obj


def link(asm_key, grp, name, source, base, rot=ROT0, role='stone', xe=None, ze=None):
    """Assembly instance; xe/ze are live spreadsheet expressions for its x/z."""
    o = doc.addObject('App::Link', name)
    o.setLink(source)
    o.LinkTransform = True          # keep the source's own placement (primitives have one)
    o.LinkPlacement = A.Placement(V(*base), rot)
    live(o, 'LinkPlacement.Base.x', xe)
    live(o, 'LinkPlacement.Base.z', ze)
    grp.addObject(o)
    ASSEMBLIES.setdefault(asm_key, []).append(dict(name=o.Name, source=source.Name, role=role))
    return o


# ================================================================== frame parts
HW = P.SPINE_HALF_W


def seat_lands(prefix, z0, z1):
    """Two flat lands tangent to the true Ø22 at ±30°; the cradle between them is relieved."""
    return [radial_box(f'{prefix}_seat_land_{side(s)}', (P.LAND_W, 0.8, z1 - z0),
                       P.LAND_R + 0.4, s * P.LAND_ANGLE, (z0 + z1) / 2) for s in (1, -1)]


def front_rounds(prefix, z0, z1):
    """R1.5 rounds on the exposed front edges where the side faces meet the cradle."""
    r = P.FRONT_ROUND_R
    cx = HW - r
    cy = P.AXIS_Y - math.sqrt((P.CRADLE_R + r) ** 2 - cx ** 2)   # tangent to side and cradle
    out = []
    for s in (1, -1):
        xa, xb = sorted((s * (cx - 0.9), s * (HW + 0.5)))
        blk = box(f'{prefix}_front_round_block_{side(s)}', xa, xb, cy, P.AXIS_Y - 5, z0, z1)
        rod = cyl(f'{prefix}_front_round_{side(s)}', r, z1 - z0 + 2, (s * cx, cy, z0 - 1))
        out.append(cut(f'{prefix}_front_round_cutter_{side(s)}', blk, rod))
    return out


def end_face_refinements(prefix, z_face, outward):
    """R2 side corners and a 1 mm cradle chamfer at an exposed end face."""
    r, c = P.END_CORNER_R, P.CRADLE_CHAMFER
    zc = z_face - outward * r
    out = []
    for s in (1, -1):
        xa, xb = sorted((s * (HW - r), s * (HW + 0.5)))
        za, zb = sorted((zc, z_face + outward * 0.5))
        blk = box(f'{prefix}_corner_block_{side(s)}', xa, xb, -1, P.AXIS_Y, za, zb)
        rod = ycyl(f'{prefix}_corner_round_{side(s)}', r, s * (HW - r), zc, -2, P.AXIS_Y + 1)
        out.append(cut(f'{prefix}_corner_cutter_{side(s)}', blk, rod))
    big = P.CRADLE_R + c + 0.5
    if outward > 0:
        out.append(cone(f'{prefix}_cradle_chamfer', P.CRADLE_R, big, c + 0.5, (0, P.AXIS_Y, z_face - c)))
    else:
        out.append(cone(f'{prefix}_cradle_chamfer', big, P.CRADLE_R, c + 0.5, (0, P.AXIS_Y, z_face - 0.5)))
    return out


def support_hole(prefix, z):
    """The printed screw hole, the rod's drill template: vertical in print (the support lies on its wall face), plain
    round, undersize so the Ø6 brad-point reams it on first use; a 45° chamfer at the wall face (the bed face)."""
    r, c = P.SUPPORT_HOLE_PRINT_D / 2, P.SUPPORT_HOLE_CHAMFER
    return [ycyl(prefix + '_screw_hole', r, 0, z, P.SUPPORT_BACK_Y - 1, P.SPINE_BLOCK_Y + 1),
            cone(prefix + '_screw_hole_chamfer', r + c + 0.5, r, c + 0.5, (0, P.SUPPORT_BACK_Y - 0.5, z), (0, 1, 0))]


def end_spine(prefix='End_spine'):
    blank = box(prefix + '_blank', -HW, HW, P.SUPPORT_BACK_Y, P.SPINE_BLOCK_Y, P.END_FREE_Z, 0)   # flat wall face
    z0 = P.END_FREE_Z - 1
    cradle = cyl(prefix + '_cradle', P.CRADLE_R, -P.LEDGE_T - z0, (0, P.AXIS_Y, z0))
    body = fuse(prefix + '_with_lands', [cut(prefix + '_cradle_cut', blank, cradle),
                                         *seat_lands(prefix, P.END_FREE_Z, -P.LEDGE_T)])
    body = cut_all(prefix + '_refined', body, front_rounds(prefix, P.END_FREE_Z - 1, P.END_ROUND_TOP_Z)
                   + end_face_refinements(prefix, P.END_FREE_Z, -1))
    tools = support_hole(prefix, P.END_HOLE_Z)      # plain flat sides (no clamp notches)
    edge = P.GROOVE_DEPTH * math.sqrt(2)
    for s in (1, -1):
        # 90° V-groove whose centre sits GROOVE_OFFSET below the cuff ridge: the ridge rides on the
        # flank nearer the ledge, so the finger preload pulls the cuff's end wall onto the ledge (AM1).
        tools.append(rbox(f'{prefix}_cuff_detent_groove_{side(s)}', (edge, P.GROOVE_Y1 - P.GROOVE_Y0, edge),
                          (s * HW, (P.GROOVE_Y0 + P.GROOVE_Y1) / 2, P.GROOVE_Z), A.Rotation(V(0, 1, 0), 45)))
    return cut_all(prefix, body, tools)


def middle_spine(prefix='Middle_spine'):
    blank = box(prefix + '_blank', -HW, HW, P.SUPPORT_BACK_Y, P.SPINE_BLOCK_Y, P.MID_BOTTOM_Z, P.MID_TOP_Z)
    cradle = cyl(prefix + '_cradle', P.CRADLE_R, P.MID_TOP_Z - P.MID_BOTTOM_Z + 2, (0, P.AXIS_Y, P.MID_BOTTOM_Z - 1))
    body = fuse(prefix + '_with_lands', [cut(prefix + '_cradle_cut', blank, cradle),
                                         *seat_lands(prefix, P.MID_BOTTOM_Z, P.MID_TOP_Z)])
    # plain flat sides (no clamp notches)
    return cut_all(prefix, body, front_rounds(prefix, P.MID_BOTTOM_Z - 1, P.MID_TOP_Z + 1)
                   + end_face_refinements(prefix + '_top', P.MID_TOP_Z, 1)
                   + end_face_refinements(prefix + '_foot', P.MID_BOTTOM_Z, -1) + support_hole(prefix, 0))


def cuff():
    outer = cyl('Cuff_outer', P.CUFF_D / 2, S('CuffHeight'), (0, P.AXIS_Y, P.CUFF_MOUTH_Z))
    outer.setExpression('Placement.Base.z', S('CuffMouth'))
    doc.recompute()
    ch = init(doc.addObject('Part::Chamfer', 'Cuff_mouth_chamfer'), 'Cuff_mouth_chamfer')
    ch.Base = outer
    ch.Edges = [(edge_index(outer.Shape, lambda e: e.BoundBox.ZMax < P.CUFF_MOUTH_Z + 1e-6 and e.Length > 50),
                 P.CUFF_MOUTH_CHAMFER, P.CUFF_MOUTH_CHAMFER)]
    # End-face edge, printable on the bed (the cap prints closed end down): R1.5 from the side down to 45°, then a
    # 45° run-out to the face, so nothing between the bed and the round faces down at less than 45°.
    R, r, zt = P.CUFF_D / 2, P.CUFF_EDGE_R, P.CUFF_TOP_Z
    c = (R - r, zt - r)
    t = (c[0] + r / math.sqrt(2), c[1] + r / math.sqrt(2))      # the round turns 45° here
    b = R - P.CUFF_EDGE_RUNOUT                                     # the run-out meets the end face here
    fi = cut('Cuff_end_edge', ch, revolved('Cuff_end_edge_cutter', [
        ('line', (R + 0.5, c[1]), (R, c[1])), ('arc', c, r, 0, 45), ('line', t, (b - 0.5, zt + 0.5)),
        ('line', (b - 0.5, zt + 0.5), (R + 0.5, zt + 0.5)), ('line', (R + 0.5, zt + 0.5), (R + 0.5, c[1]))],
        (0, P.AXIS_Y, 0)))
    rb = P.CUFF_BORE_D / 2
    lead = cone('Cuff_mouth_leadin', rb + P.CUFF_LEADIN + 0.2, rb, P.CUFF_LEADIN + 0.2,
                (0, P.AXIS_Y, P.CUFF_MOUTH_Z - 0.2))
    lead.setExpression('Placement.Base.z', S('CuffMouth') + ' - 0.2 mm')
    tools = [cyl('Cuff_bore', rb, 50, (0, P.AXIS_Y, -50)),
             box('Cuff_spine_slot', -P.CUFF_SLOT_HALF, P.CUFF_SLOT_HALF, -1, P.AXIS_Y, -50, 0), lead]
    for s in (1, -1):
        tools.append(radial_box(f'Cuff_flexure_slit_{side(s)}', (P.SLIT_W, 4.0, P.SLIT_TOP_Z + 40),
                                12.4, s * P.SLIT_ANGLE, (P.SLIT_TOP_Z - 40) / 2))
    body = cut_all('Cuff_sleeve', fi, tools)
    tip = P.CUFF_SLOT_HALF - P.RIDGE_H
    base = P.CUFF_SLOT_HALF + 0.2
    half = base - tip
    ridges = []
    for s in (1, -1):
        pts = [(s * base, P.DETENT_Z - half), (s * tip, P.DETENT_Z), (s * base, P.DETENT_Z + half)]
        ridges.append(polygon(f'Cuff_detent_ridge_{side(s)}', pts, (0, P.RIDGE_Y1, 0),
                              (1, 0, 0), (0, 0, 1), P.RIDGE_Y1 - P.RIDGE_Y0))
    return fuse('Cuff', [body, *ridges])


def dot():
    y0, y1 = P.DOT_BOTTOM_Y, P.CROWN_Y + 1
    items = [ycyl('Dot_body', P.DOT_D / 2, 0, 0, y0, y1)]
    rc = P.DOT_D / 2 + P.DOT_RIB_H - 0.21
    for k in range(3):        # one rib along the rod; none across it, where the rim dips lowest
        phi = 120 * k
        c = (rc * math.sin(math.radians(phi)), (y0 + 0.6 + y1) / 2, rc * math.cos(math.radians(phi)))
        items.append(rbox(f'Dot_crush_rib_{k}', (P.DOT_RIB_W, y1 - y0 - 0.6, 0.42), c, A.Rotation(V(0, 1, 0), phi)))
    crown = cyl('Dot_crown_R11', P.DOWEL_R, 30, (0, P.AXIS_Y, -15))
    return common('Dot', fuse('Dot_ribbed', items), crown)


def row_offset(row):
    """Screw axis relative to the row's live origin (None for the fixed bottom row)."""
    return P.HOLE_Z[row] - (P.Z_TOP_LEDGE_OUTER if row == 'top' else P.Z_MIDDLE)


def dowel():
    blank = cyl('Dowel_blank', P.DOWEL_R, S('DowelLength'), (0, P.AXIS_Y, 0))
    tools = []
    for row, z in P.HOLE_Z.items():
        ze = zexpr(row, row_offset(row))
        tools.append(live(ycyl(f'Dowel_hole_{row}', P.ROD_HOLE_D / 2, 0, z, P.WALL_GAP - 2, P.CROWN_Y + 2),
                          'Placement.Base.z', ze))
        tools.append(live(ycyl(f'Dowel_counterbore_{row}', P.CB_D / 2, 0, z, P.CB_FLOOR_Y, P.CROWN_Y + 2),
                          'Placement.Base.z', ze))
    return blank, cut_all('Dowel', blank, tools)


def cb_depth_ring():
    """Printed sleeve over the counterbore's cutter: rests on the rod crown; the DIN 705 A 8 collar stops on it."""
    return tube('CB_depth_ring', P.CB_COLLAR_D / 2, P.CB_D / 2 + 0.3, P.CB_RING_L, (0, P.CROWN_Y, 0), (0, 1, 0))


# ================================================================== build sources
HOLE_NOTE = (f'100 % infill. The screw hole prints vertical, Ø{P.SUPPORT_HOLE_PRINT_D:g} with a '
             f'{P.SUPPORT_HOLE_CHAMFER:g} × 45° chamfer at the bed: the Ø6 brad-point reams it on first use, as it '
             'drills the rod through it.')
HOLE_LABEL = f'printed Ø{P.SUPPORT_HOLE_PRINT_D:g} screw hole (the rod\'s drill template)'
end_src = part('end-spine', end_spine(), 'END support — ledge, cap grooves, flat sides, flat wall face, ' + HOLE_LABEL,
               10, (90, 0, 0), 'Flat back (wall face) on the bed. Ledge stands as a wall. ' + HOLE_NOTE)
mid_src = part('middle-spine', middle_spine(), 'MIDDLE support — flat sides, flat wall face, ' + HOLE_LABEL, 5,
               (90, 0, 0), 'Flat back (wall face) on the bed. ' + HOLE_NOTE)
# As installed: the same supports with their printed hole reamed Ø6 by the drill (the assemblies use these).
end_drilled = cut('End_spine_drilled', end_src, ycyl('End_spine_reamed_hole', P.SUPPORT_HOLE_D / 2, 0, P.END_HOLE_Z,
                                                     -1, P.SPINE_BLOCK_Y + 1))
mid_drilled = cut('Middle_spine_drilled', mid_src, ycyl('Middle_spine_reamed_hole', P.SUPPORT_HOLE_D / 2, 0, 0, -1,
                                                        P.SPINE_BLOCK_Y + 1))
for o, lab in ((end_drilled, 'END support as installed (printed hole reamed Ø6 by the drill)'),
               (mid_drilled, 'MIDDLE support as installed (printed hole reamed Ø6 by the drill)')):
    o.Label = lab
    colour(o, 'stone')
cuff_src = part('cuff', cuff(), f'End cap Ø{P.CUFF_D:g} × {P.CUFF_H:g} — click-on, held on the ledge', 10, (180, 0, 0),
                'End face on the bed (closed end down, mouth up): the visible face is the first layer. No supports, '
                'no bridges: the bore, the spine slot and the flexure slits open upward, the slits end in floors, the '
                'detent ridges and the edge round\'s run-out are 45°.')
dot_src = part('dot', dot(), f'Cover dot Ø{P.CB_D:g} — R11 crown (optional, middle fixings)', 5, (90, 0, 0),
               'Flat underside on the bed, crown up. Turn to align the crown with the dowel before pressing in.')
ring_src = part('cb-depth-ring', cb_depth_ring(), 'Counterbore depth ring Ø16 × 15 (sits on the rod crown)', 1,
                (90, 0, 0), 'Either end on the bed.', group_='tool')
dowel_blank, dowel_src = dowel()
dowel_src.Label = f'Pine rod Ø22 × 1500 — three Ø6 holes drilled through the supports, Ø{P.CB_D:g} counterbores'
colour(dowel_src, 'pine')
colour(dowel_blank, 'pine')

# ================================================================== hardware envelopes
head = init(doc.addObject('Part::Fillet', 'HW_screw_pan_head'), 'HW_screw_pan_head')
head.Base = ycyl('HW_screw_head_blank', P.SCREW_HEAD_D / 2, 0, 0, P.CB_FLOOR_Y, P.HEAD_TOP_Y)
doc.recompute()
head.Edges = [(edge_index(head.Base.Shape, lambda e: e.BoundBox.YMin > P.HEAD_TOP_Y - 1e-6), P.SCREW_HEAD_ROUND,
               P.SCREW_HEAD_ROUND)]
screw = hardware('screw', fuse('HW_screw_5x70', [
    head,
    ycyl('HW_screw_shank', P.SCREW_D / 2, 0, 0, P.SCREW_TIP_Y + 3, P.CB_FLOOR_Y + 0.01),
    cone('HW_screw_tip', 0.3, P.SCREW_D / 2, 3, (0, P.SCREW_TIP_Y, 0), (0, 1, 0))]),
    f'SPAX pan head 5 × 70 (envelope: head Ø{P.SCREW_HEAD_D:g} × {P.SCREW_HEAD_K:g}, flat underside)')
plug = hardware('plug', tube('HW_plug', P.PLUG_D / 2, P.SCREW_D / 2, P.PLUG_L, (0, -P.PLUG_L, 0), (0, 1, 0)),
                'fischer DuoPower 6 × 30, flush in a Ø6 hole (envelope)', 'plug')
tape = hardware('tape', cut('HW_tape', box('HW_tape_strip', -HW, HW, 0, P.SUPPORT_BACK_Y, -P.TAPE_W / 2, P.TAPE_W / 2),
                            ycyl('HW_tape_pierced', P.SUPPORT_HOLE_D / 2, 0, 0, -1, 2)),
                'tesa Powerbond Indoor 19 × 18 mm piece, flat between support and wall, 1.1 mm clamped to 0.5 '
                '(envelope)', 'tape')
drill6 = hardware('drill6', fuse('HW_drill6', [
    ycyl('HW_drill6_body', P.ROD_HOLE_D / 2, 0, 0, P.DRILL6_LIPS_Y - P.DRILL_L, P.DRILL6_LIPS_Y),
    cone('HW_drill6_spur', P.BRAD_SPUR_D / 2, 0.05, P.BRAD_SPUR_L, (0, P.DRILL6_LIPS_Y, 0), (0, 1, 0))]),
    f'Ø6 brad-point drill {P.DRILL_L:g} / {P.DRILL_FLUTE_L:g}, in from the support\'s back, lips 1 mm past the crown')


cbore = hardware('cbore', fuse('HW_cbore', [
    ycyl('HW_cbore_pilot', P.CB_PILOT_D / 2, 0, 0, P.CB_FLOOR_Y - P.CB_PILOT_L, P.CB_FLOOR_Y + 0.01),
    ycyl('HW_cbore_cutter', P.CB_D / 2, 0, 0, P.CB_FLOOR_Y, P.CB_FLOOR_Y + 12.0),
    ycyl('HW_cbore_shank', P.CB_SHANK_D / 2, 0, 0, P.CB_FLOOR_Y + 11.99, P.CB_FLOOR_Y - P.CB_PILOT_L + P.CB_TOOL_L)]),
    f'Counterbore DIN 373 {P.CB_D:g} × {P.CB_PILOT_D:g} (FORMAT, M6 core hole), HSS, Ø8 shank (envelope)')
cb_collar = hardware('cb_collar', tube('HW_cb_collar', P.CB_COLLAR_D / 2, P.CB_SHANK_D / 2, P.CB_COLLAR_B,
                                       (0, P.CB_FLOOR_Y + P.CB_COLLAR_SEP, 0), (0, 1, 0)), 'Collar DIN 705 A 8 (IdtTrade B0C1XCW71F)')

# ================================================================== assemblies
TOP_Z, BOT_Z, MID_Z = P.Z_TOP_LEDGE_OUTER, P.Z_BOTTOM_LEDGE_OUTER, P.Z_MIDDLE
for i, x in enumerate(P.DOWEL_X):
    for key, grp in (('spines', asm_spines),):
        link(key, grp, f'{key}_dowel_{i + 1}', dowel_src, (x, 0, 0), role='pine', xe=X(i))
    link('spines', asm_spines, f'spines_end_top_{i + 1}', end_drilled, (x, 0, TOP_Z), xe=X(i), ze=S('TopRowZ'))
    link('spines', asm_spines, f'spines_end_bottom_{i + 1}', end_drilled, (x, 0, BOT_Z), FLIP_Y, xe=X(i))
    link('spines', asm_spines, f'spines_middle_{i + 1}', mid_drilled, (x, 0, MID_Z), xe=X(i), ze=S('MiddleZ'))
    for key, grp in (('spines', asm_spines),):
        link(key, grp, f'{key}_cuff_top_{i + 1}', cuff_src, (x, 0, TOP_Z), xe=X(i), ze=S('TopRowZ'))
        link(key, grp, f'{key}_cuff_bottom_{i + 1}', cuff_src, (x, 0, BOT_Z), FLIP_Y, xe=X(i))
        link(key, grp, f'{key}_dot_{i + 1}', dot_src, (x, 0, MID_Z), xe=X(i), ze=S('MiddleZ'))
        for row in ('bottom', 'middle', 'top'):
            zh = P.HOLE_Z[row]
            ze = zexpr(row, row_offset(row))
            link(key, grp, f'{key}_screw_{row}_{i + 1}', screw, (x, 0, zh), role='steel', xe=X(i), ze=ze)
            link(key, grp, f'{key}_plug_{row}_{i + 1}', plug, (x, 0, zh), role='plug', xe=X(i), ze=ze)
            link(key, grp, f'{key}_tape_{row}_{i + 1}', tape, (x, 0, zh), role='tape', xe=X(i), ze=ze)

# The tools on dowel 3: the bench drill through the middle support and the rod, and the counterbore in the hole.
JX = P.DOWEL_X[2]
for key, grp, items in (('drill', asm_drill, [('drill6', drill6, 'steel')]),
                        ('cbore', asm_cbore, [('tool', cbore, 'steel'), ('collar', cb_collar, 'steel'),
                                              ('ring', ring_src, 'stone')])):
    for name, src, role in items:
        link(key, grp, f'{key}_{name}', src, (JX, 0, P.Z_MIDDLE), role=role, xe=X(2), ze=S('MiddleZ'))

doc.recompute()
for o in doc.Objects:
    if o.TypeId.startswith('Part::') or o.TypeId.startswith('Sketcher::'):
        o.Visibility = False
GROUPS = [('spines', asm_spines), ('drill', asm_drill), ('cbore', asm_cbore)]
for key, grp in GROUPS:
    for rec in ASSEMBLIES[key]:
        doc.getObject(rec['name']).Visibility = (key == 'spines')
    grp.Visibility = (key == 'spines')
doc.recompute()
bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
if bad:
    raise RuntimeError(f'Recompute errors: {bad[:20]}')

# ================================================================== exports
own = set(SOURCES)
for stale in PRINT.glob('*.stl'):
    if stale.stem not in own:
        stale.unlink()
for stale in list(CAD.glob('*.step')) + [CAD / 'rear-clamp-path.json']:
    if stale.exists() and stale.stem not in own and not stale.stem.startswith('assembly'):
        stale.unlink()


def print_pose(shape, rot):
    out = shape.copy()
    rx, ry, rz = rot
    r = A.Rotation(V(0, 0, 1), rz).multiply(A.Rotation(V(0, 1, 0), ry)).multiply(A.Rotation(V(1, 0, 0), rx))
    out.Placement = A.Placement(V(), r).multiply(out.Placement)
    bb = out.BoundBox
    out.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
    return out


for code, entry in SOURCES.items():
    obj = doc.getObject(entry['object'])
    s = obj.Shape
    if s.isNull() or not s.isValid() or len(s.Solids) != 1:
        raise RuntimeError(f'Invalid printable part {code}: solids={len(s.Solids)} valid={s.isValid()}')
    out = print_pose(s, entry['print_rotation'])
    mesh = MeshPart.meshFromShape(Shape=out, LinearDeflection=0.05, AngularDeflection=0.12, Relative=False)
    mesh.write(str(PRINT / f'{code}.stl'))
    SE.write_step(CAD / f'{code}.step', s.exportStep, normalize=lambda b: ('\n'.join(line.rstrip() for line in b.decode().splitlines()) + '\n').encode())   # same geometry: the file stays
    entry.update(volume_mm3=round(s.Volume, 3), native_type=obj.TypeId,
                 bbox_mm=[round(v, 3) for v in (s.BoundBox.XLength, s.BoundBox.YLength, s.BoundBox.ZLength)],
                 print_bbox_mm=[round(v, 3) for v in (out.BoundBox.XLength, out.BoundBox.YLength,
                                                      out.BoundBox.ZLength)],
                 stl=f'print/{code}.stl', step=f'cad/{code}.step', mesh_closed=mesh.isSolid())

for stale in CAD.glob('assembly*.step'):
    if stale.stem not in ('assembly', 'assembly-tools'):
        stale.unlink()
for keys, fname in [(('spines',), 'assembly'), (('drill', 'cbore'), 'assembly-tools')]:
    SE.write_step(CAD / f'{fname}.step', Part.makeCompound([doc.getObject(r['name']).Shape for k in keys for r in ASSEMBLIES[k]]).exportStep,
                  normalize=lambda b: ('\n'.join(line.rstrip() for line in b.decode().splitlines()) + '\n').encode())
for step_path in CAD.glob('*.step'):
    step_path.write_text('\n'.join(line.rstrip() for line in step_path.read_text().splitlines()) + '\n')

report = dict(
    status='CAD only: unprinted, untested, no load rating',
    units='mm',
    frame='wall y=0, +y into the room, z=0 at the dowel bottoms, axes x=20..380 at y=21',
    spreadsheet=dict(live=[n for n, _, b in SHEET if b.startswith('LIVE')],
                     script_driven=[n for n, _, b in SHEET if b.startswith('script')],
                     derived=[n for n, _, _ in DERIVED]),
    parameters={k: getattr(P, k) for k in dir(P)
                if k.isupper() and isinstance(getattr(P, k), (int, float, tuple, dict))},
    printable_parts=SOURCES,
    hardware=HARDWARE,
    assemblies=ASSEMBLIES,
    references=dict(dowel=dowel_src.Name, dowel_blank=dowel_blank.Name, end_spine=end_drilled.Name,
                    middle_spine=mid_drilled.Name, end_spine_printed=end_src.Name, middle_spine_printed=mid_src.Name,
                    cuff=cuff_src.Name, dot=dot_src.Name, cb_ring=ring_src.Name,
                    screw=screw.Name, plug=plug.Name, tape=tape.Name,
                    drill6=drill6.Name, cbore=cbore.Name, cb_collar=cb_collar.Name),
    placements=dict(tools_x=JX),
    dimensions=dict(finished_width_spines=P.FINISHED_WIDTH,
                    overall_height=P.OVERALL_Z[1] - P.OVERALL_Z[0], overall_z=list(P.OVERALL_Z),
                    hole_z=P.HOLE_Z, free_face_z=P.FREE_FACE_Z, support_bands=P.SUPPORT_BANDS,
                    screw_stack=dict(crown_y=P.CROWN_Y, counterbore_floor_y=P.CB_FLOOR_Y,
                                     head_top_y=P.HEAD_TOP_Y, rod_back_y=P.WALL_GAP, cradle_y=P.CRADLE_Y,
                                     support_back_y=P.SUPPORT_BACK_Y, rod_gap_range=P.ROD_GAP_RANGE,
                                     wall_y=0.0, screw_tip_y=P.SCREW_TIP_Y,
                                     thread_top_y=P.THREAD_TOP_Y, fixture_mm=P.FIXTURE_T,
                                     fischer_min_length_mm=P.FISCHER_MIN_L, screw_length_mm=P.SCREW_L)),
)
(CAD / 'model.json').write_text(json.dumps(report, indent=2, default=str) + '\n')
(CAD / 'dowel-wall-storage.FCStd').unlink(missing_ok=True)   # no .FCBak next to it
doc.saveAs(str(CAD / 'dowel-wall-storage.FCStd'))
n_prints = sum(e['quantity'] for e in SOURCES.values() if e['variant'] == 'default' and e['group'] == 'frame')
print('BUILT', len(doc.Objects), 'native objects;', len(SOURCES), 'printable sources;', n_prints,
      'frame prints (support version)', flush=True)

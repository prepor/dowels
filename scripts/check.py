"""Reopen the native v3 frame model and check it. Writes cad/checks.json.

    /Applications/FreeCAD.app/Contents/Resources/bin/python scripts/check.py [--full]

Digital geometry checks only: printability (overhang gated), hole allowances
(SPEC AM2), interference, the screw joint (coaxial path, head depth, fischer
length, tape and gap), the end caps' print pose (closed end down), seated play, extraction path and cover,
the counterbore stop, the supports' printed screw hole (the rod's drill template: size, chamfer, coaxial, budget),
the pan head in its recess, the live spreadsheet and the installation error (support placement, rod length).
There is no drilling jig (the maintainer's decision, 2026-10-28): the rod is drilled through each support's printed hole.
Every gate measures the built geometry. Exits non-zero if any gate fails.
Nothing here is a strength, fit or load result.

The default run decides continuous questions exactly (largest circle in a bridge,
the cap's whole extraction path as swept volumes). --full also runs the sampled
references (0.5 mm grid, 0.25 mm path steps) and fails a gate if they disagree.
"""
import itertools
import json
import math
import sys
import time
from pathlib import Path

import shapely
from shapely.geometry import Polygon

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import MeshPart  # noqa: E402
import params as P  # noqa: E402

T0 = time.time()
FULL = '--full' in sys.argv[1:]
FULL_REF = []           # --full: each sampled reference beside the exact default result, and whether they agree
ROOT = Path(__file__).resolve().parents[1]
V = A.Vector
ROT0 = A.Rotation()
FLIP_Y = A.Rotation(V(0, 1, 0), 180)
EPS_VOL = 1e-3          # mm^3: below this an overlap is a contact, not an interference
model = json.loads((ROOT / 'cad/model.json').read_text())
REF = model['references']
ASM = model['assemblies']
doc = A.openDocument(str(ROOT / 'cad/dowel-wall-storage.FCStd'))
doc.recompute()
RESULTS, FAILS = {}, []
ROWS = ('bottom', 'middle', 'top')
LAP = [time.time()]      # each gate's time runs from the previous gate (the code between them measures it)
print(f'load  {LAP[0] - T0:.1f} s', flush=True)


def check(name, ok, **data):
    now = time.time()
    seconds, LAP[0] = round(now - LAP[0], 1), now
    RESULTS[name] = dict(status='PASS' if ok else 'FAIL', **data, seconds=seconds)
    if not ok:
        FAILS.append(name)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  ({seconds:.1f} s)", flush=True)


def shp(name):
    return doc.getObject(name).Shape


def moved(shape, pl):
    s = shape.copy()
    s.Placement = pl.multiply(s.Placement)
    return s


def shifted(shape, dx=0.0, dy=0.0, dz=0.0):
    return moved(shape, A.Placement(V(dx, dy, dz), ROT0))


def overlap(a, b):
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.0
    return a.common(b).Volume


def dist(a, b):
    return a.distToShape(b)[0]


def probe(shape, p0, p1):
    """Solid segments of `shape` along p0 -> p1, as absolute coordinates along the probe axis."""
    line = Part.makeLine(V(*p0), V(*p1))
    d = V(*p1) - V(*p0)
    d.normalize()
    k = max(range(3), key=lambda i: abs(d[i]))
    segs = []
    for e in shape.common(line).Edges:
        a, b = e.Vertexes[0].Point[k], e.Vertexes[-1].Point[k]
        segs.append((round(min(a, b), 4), round(max(a, b), 4)))
    return sorted(segs)


def gaps(segs):
    return [(round(segs[i][1], 4), round(segs[i + 1][0], 4)) for i in range(len(segs) - 1)]


def cyl_faces(shape, axis):
    a = V(*axis)
    out = []
    for f in shape.Faces:
        s = f.Surface
        if s.__class__.__name__ == 'Cylinder' and abs(abs(s.Axis.dot(a)) - 1) < 1e-6:
            out.append((s.Radius, s.Center, s.Axis))
    return out


def cyl_at(shape, axis, point):
    """Diameter of the cylindrical face whose axis (direction `axis`) passes through `point`."""
    p = V(*point)
    best = None
    for r, c, a in cyl_faces(shape, axis):
        off = ((p - c).cross(a)).Length / a.Length
        if off < 0.01 and (best is None or r < best):
            best = r
    return None if best is None else round(2 * best, 4)


def axis_of(shape, radius):
    for r, c, a in cyl_faces(shape, (0, 1, 0)) + cyl_faces(shape, (0, 0, 1)) + cyl_faces(shape, (1, 0, 0)):
        if abs(r - radius) < 1e-6:
            return c, a
    raise RuntimeError(f'no cylinder of radius {radius}')


bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
check('model_recomputes_cleanly', not bad, invalid_objects=bad, freecad=A.Version()[:3],
      native_objects=len(doc.Objects))

# ======================================================================== printable parts + overhang
parts = model['printable_parts']
part_rows = {}
all_ok = True
CHORD_DEG = 0.5          # tessellation chord error allowed on an exactly-45° B-rep face (the STL mesher's, not the CAD's)


def print_pose(shape, rot):
    """The B-rep in the STL's print pose (as build.py places it)."""
    out = shape.copy()
    rx, ry, rz = rot
    r = A.Rotation(V(0, 0, 1), rz).multiply(A.Rotation(V(0, 1, 0), ry)).multiply(A.Rotation(V(1, 0, 0), rx))
    out.Placement = A.Placement(V(), r).multiply(out.Placement)
    bb_ = out.BoundBox
    out.translate(V(-bb_.XMin, -bb_.YMin, -bb_.ZMin))
    return out


def on_45deg_cone(facet, cones):
    """Every vertex of the facet lies on one B-rep cone of exactly 45° with a vertical axis (in print pose)."""
    pts = [Part.Vertex(V(*p_)) for p_ in facet.Points]
    return any(all(c_.distToShape(v_)[0] < 0.06 for v_ in pts) for c_ in cones)


def down_facing(mesh, posed):
    """Down-facing facet area of a mesh in print pose (`posed`: the B-rep in the same pose), the bed excluded:
    flat (horizontal: bridges and flat ceilings), shallow (between flat and 45°: forbidden) and chord (the mesher's
    chord error on an exact 45° cone, not shallow), with that chord's largest tilt below 45°."""
    cones45 = [f for f in posed.Faces if f.Surface.__class__.__name__ == 'Cone'
               and abs(abs(math.degrees(f.Surface.SemiAngle)) - 45) < 1e-6 and abs(abs(f.Surface.Axis.z) - 1) < 1e-6]
    flat = shallow = chord = chord_deg = 0.0
    for f in mesh.Facets:
        nz = f.Normal.z
        if nz >= -0.7072 or min(p[2] for p in f.Points) < 0.01:
            continue                     # >= 45 deg from horizontal, or on the bed
        if nz < -0.9999:
            flat += f.Area               # horizontal: bridges and flat ceilings
        elif 45 - math.degrees(math.acos(-nz)) < CHORD_DEG and on_45deg_cone(f, cones45):
            chord += f.Area              # chord facet of an exact 45° cone (the supports' hole chamfer): not shallow
            chord_deg = max(chord_deg, 45 - math.degrees(math.acos(-nz)))   # acos(-nz): the facet's tilt from flat
        else:
            shallow += f.Area            # between flat and 45 deg: forbidden
    return flat, shallow, chord, chord_deg


for code, rec in parts.items():
    s = shp(rec['object'])
    mesh = Mesh.Mesh(str(ROOT / rec['stl']))
    bb = mesh.BoundBox
    bed = sum(f.Area for f in mesh.Facets if max(p[2] for p in f.Points) < 0.01 and f.Normal.z < -0.99)
    flat, shallow, chord, chord_deg = down_facing(mesh, print_pose(s, rec['print_rotation']))
    row = dict(valid=s.isValid(), solids=len(s.Solids), stl_closed=mesh.isSolid(),
               stl_non_manifold=mesh.hasNonManifolds(), stl_components=mesh.countComponents(),
               stl_volume_vs_solid=round(mesh.Volume / s.Volume, 5), facets=mesh.CountFacets,
               print_pose_zmin=round(bb.ZMin, 4), bed_contact_mm2=round(bed, 1),
               print_bbox_mm=[round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)],
               fits_h2d=bb.XLength <= P.BED_X and bb.YLength <= P.BED_Y and bb.ZLength <= P.BED_Z,
               flat_bridges_mm2=round(flat, 2), shallow_overhang_mm2=round(shallow, 3),
               chord_on_45deg_cones=dict(mm2=round(chord, 3), max_below_45_deg=round(chord_deg, 3)),
               quantity=rec['quantity'], variant=rec['variant'])
    row['matches_build_print_bbox'] = all(abs(u - v) < 0.1 for u, v in zip(row['print_bbox_mm'], rec['print_bbox_mm']))
    ok = (row['valid'] and row['solids'] == 1 and row['stl_closed'] and not row['stl_non_manifold']
          and row['matches_build_print_bbox'] and row['stl_components'] == 1
          and abs(row['stl_volume_vs_solid'] - 1) < 0.01 and abs(bb.ZMin) < 1e-3 and bed > 5 and row['fits_h2d'])
    row['status'] = 'PASS' if ok else 'FAIL'
    all_ok &= ok
    part_rows[code] = row
check('printable_parts_single_valid_solids_closed_stl_print_pose', all_ok, parts=part_rows)
BRIDGES = {
    'cuff': 'none: closed end down, so the end wall is the first layer; the bore, the spine slot and the slits open '
            'upward (see cuff_prints_end_face_down_no_support_no_bridge)',
    'end-spine': 'none: the flat wall face lies on the bed (no tape channel); the screw hole is vertical',
    'middle-spine': 'none: the flat wall face lies on the bed (no tape channel); the screw hole is vertical',
    'dot': 'crush-rib ends, 0.12 mm',
    'cb-depth-ring': 'none (a tube standing on its end)',
}
shallow_parts = {c: r['shallow_overhang_mm2'] for c, r in part_rows.items() if r['shallow_overhang_mm2'] > 0.01}
check('overhang_flat_or_45deg_every_part', not shallow_parts, shallow_mm2_by_part=shallow_parts,
      flat_bridges_mm2={c: r['flat_bridges_mm2'] for c, r in part_rows.items() if r['flat_bridges_mm2'] > 0},
      bridges=BRIDGES,
      chord_on_45deg_cones={c: r['chord_on_45deg_cones'] for c, r in part_rows.items()
                            if r['chord_on_45deg_cones']['mm2'] > 0},
      method='STL facets in print pose: normal more than 45 deg from vertical but not horizontal = shallow '
             '(gated to zero); horizontal down-facing = flat bridge (allowed, listed). One exemption, listed: a facet '
             f'within {CHORD_DEG:g}° of 45° whose vertices all lie on a B-rep cone of exactly 45° (vertical axis) is the '
             'mesher\'s chord error on that cone, not an overhang (the supports\' 0.4 x 45° hole chamfer at the bed). '
             'The supports\' screw holes are vertical (the supports print on their wall face).')

# ======================================================================== cuff: print pose (closed end down)
def grid_span(face, step=0.5):
    """The sampled reference: largest circle centred on a 0.5 mm grid inside the face (--full)."""
    bb_, wires, best = face.BoundBox, Part.Compound(face.Wires), 0.0
    for i_ in range(int(bb_.XLength / step) + 1):
        for j_ in range(int(bb_.YLength / step) + 1):
            p_ = V(bb_.XMin + (i_ + 0.5) * step, bb_.YMin + (j_ + 0.5) * step, bb_.ZMin)
            if face.isInside(p_, 1e-6, True):
                best = max(best, wires.distToShape(Part.Vertex(p_))[0])
    return round(2 * best, 2)


def bridge_span(face, step=0.5):
    """Diameter of the largest circle inside a flat (horizontal) face: the span its bridge has to cross. The face's
    outline is discretized to 0.001 mm and the circle found to 0.005 mm (GEOS maximum inscribed circle). The grid
    reference can only find a smaller circle, by at most a grid cell's diagonal."""
    ring = lambda w: [(q.x, q.y) for q in w.discretize(Deflection=0.001)]  # noqa: E731
    region = Polygon(ring(face.OuterWire), [ring(w) for w in face.Wires if not w.isSame(face.OuterWire)]).buffer(0)
    span = round(2 * shapely.maximum_inscribed_circle(region, 0.005).length, 2)
    if FULL:
        grid = grid_span(face, step)
        FULL_REF.append(dict(kind='bridge span', exact_mm=span, grid_mm=grid,
                             agree=grid <= span + 0.02 and span - grid <= 2 * step * math.sqrt(2) + 0.02))
    return span


def end_face_of(shape):
    """The cap's end face (cap-local: the plane at CUFF_TOP_Z facing +z), the face seen on every cap."""
    return next(f for f in shape.Faces if f.Surface.__class__.__name__ == 'Plane'
                and f.BoundBox.ZMin > P.CUFF_TOP_Z - 1e-6 and f.normalAt(0, 0).z > 0.9999)


def cap_pose(shape, rot):
    """The cap in a print pose: what lies on the bed, and what faces down above it (meshed as build.py does)."""
    end = end_face_of(shape)
    posed = print_pose(shape, rot)
    mesh = MeshPart.meshFromShape(Shape=posed, LinearDeflection=0.05, AngularDeflection=0.12, Relative=False)
    flat, shallow, chord, _ = down_facing(mesh, posed)
    planes = [f for f in posed.Faces if f.Surface.__class__.__name__ == 'Plane']
    bed_faces = [f for f in planes if f.BoundBox.ZMax < 1e-6]
    roofs = [f for f in planes if f.BoundBox.ZMin > 0.01 and f.normalAt(0, 0).z < -0.9999]
    spans = sorted((bridge_span(f) for f in roofs), reverse=True)
    end_on_bed = len(bed_faces) == 1 and abs(bed_faces[0].Area - end.Area) < 0.01
    ok = end_on_bed and flat < 0.01 and shallow < 0.01 and not roofs
    return ok, dict(end_face_on_bed=end_on_bed, end_face_mm2=round(end.Area, 2),
                    bed_faces_mm2=[round(f.Area, 2) for f in bed_faces],
                    flat_bridges_mm2=round(flat, 2), largest_bridge_span_mm=spans[0] if spans else 0.0,
                    bridges=len(roofs), shallow_overhang_mm2=round(shallow, 3), chord_on_45deg_cone_mm2=round(chord, 3),
                    status='PASS' if ok else 'FAIL')


cap_rec = parts['cuff']
cap_s = shp(cap_rec['object'])
# negative: the v3.0 end-face edge (a plain R1.5 fillet), rebuilt in memory: the corner filled sharp, then filleted
edge_ring = Part.makeCylinder(P.CUFF_D / 2, P.CUFF_EDGE_R, V(0, P.AXIS_Y, P.CUFF_TOP_Z - P.CUFF_EDGE_R)).cut(
    Part.makeCylinder(P.CUFF_D / 2 - P.CUFF_EDGE_R - 0.1, P.CUFF_EDGE_R + 2,
                      V(0, P.AXIS_Y, P.CUFF_TOP_Z - P.CUFF_EDGE_R - 1)))
sharp = cap_s.fuse(edge_ring).removeSplitter()
sharp_edge = next(e for e in sharp.Edges if abs(e.BoundBox.ZMin - P.CUFF_TOP_Z) < 1e-6
                  and abs(e.BoundBox.ZMax - P.CUFF_TOP_Z) < 1e-6 and e.Length > math.pi * P.CUFF_D - 0.1)
cap_ok, cap_row = cap_pose(cap_s, cap_rec['print_rotation'])
stl_row = part_rows['cuff']
cap_ok &= stl_row['flat_bridges_mm2'] == 0 and stl_row['shallow_overhang_mm2'] == 0
cap_neg, cap_neg_ok = {}, True
for vname, (vshape, rot, why) in {
        'mouth_down': (cap_s, (0, 0, 0), 'the v3.0 pose: the end wall bridges the Ø22.5 bore and the spine slot, '
                                         'the visible face is that bridge\'s top'),
        'plain_fillet_closed_end_down': (sharp.makeFillet(P.CUFF_EDGE_R, [sharp_edge]), cap_rec['print_rotation'],
                                         'the v3.0 R1.5 fillet on the bed: its lowest 0.44 mm faces down at under '
                                         '45°')}.items():
    vok, vrow = cap_pose(vshape, rot)
    cap_neg_ok &= not vok
    cap_neg[vname] = dict(expected='FAIL', got=vrow['status'], why=why, **{k: v for k, v in vrow.items()
                                                                            if k != 'status'})
check('cuff_prints_end_face_down_no_support_no_bridge', cap_ok and cap_neg_ok
      and all(r['agree'] for r in FULL_REF if r['kind'] == 'bridge span'), print_rotation=cap_rec['print_rotation'],
      shipped=dict(cap_row, stl_flat_bridges_mm2=stl_row['flat_bridges_mm2'],
                   stl_shallow_overhang_mm2=stl_row['shallow_overhang_mm2'], stl_bed_contact_mm2=stl_row['bed_contact_mm2']),
      edge=f'R{P.CUFF_EDGE_R:g} round, 45° run-out to the end face {P.CUFF_EDGE_RUNOUT:.2f} mm in from Ø{P.CUFF_D:g}',
      negative_variants=cap_neg, negative_status='PASS' if cap_neg_ok else 'FAIL',
      gate='in its print pose the cap\'s only bed face is its end face (the visible face prints as the first layer), '
           'with no flat bridge at all and no shallow overhang, on the B-rep (meshed as build.py does) and on the STL. '
           'Both negative variants must FAIL.',
      method='bed faces and flat down-facing faces from the B-rep in pose; bridge span = diameter of the largest circle '
             'inside each flat down-facing face (to 0.005 mm; --full: also the 0.5 mm grid, which must agree); shallow '
             'and chord areas as in overhang_flat_or_45deg_every_part',
      **({'full_reference': [r for r in FULL_REF if r['kind'] == 'bridge span']} if FULL else {}))

# ======================================================================== hole allowances (AM2)
def pshape(code):
    return shp(parts[code]['object'])


def gap_width(shape, p0, p1, index=0):
    g = gaps(probe(shape, p0, p1))
    return round(g[index][1] - g[index][0], 4) if len(g) > index else None


end_s, mid_s, cuff_src = pshape('end-spine'), pshape('middle-spine'), pshape('cuff')
ez = P.END_HOLE_Z
MEASURE = {
    'cuff_bore': cyl_at(cuff_src.common(Part.makeBox(40, 40, 6, V(-20, 1, -8))), (0, 0, 1), (0, P.AXIS_Y, 0)),
    'cuff_spine_slot': gap_width(cuff_src, (-16, 12.5, -5), (16, 12.5, -5)),
}
also = dict(end_printed_hole=cyl_at(end_s, (0, 1, 0), (0, 5, ez)), middle_printed_hole=cyl_at(mid_s, (0, 1, 0), (0, 5, 0)),
            end_reamed_hole=cyl_at(shp(REF['end_spine']), (0, 1, 0), (0, 0, ez)))
hole_rows, hole_ok = {}, True
for name, (nominal, clear, allow, basis) in P.HOLES.items():
    target = round(nominal + clear + allow, 3)
    meas = MEASURE[name]
    ok = meas is not None and abs(meas - target) < 0.011 and 0.2 - 1e-9 <= allow <= 0.3 + 1e-9
    hole_ok &= ok
    hole_rows[name] = dict(nominal=nominal, functional_clearance=clear, print_allowance=allow, target=target,
                           measured=meas, basis=basis, status='PASS' if ok else 'FAIL')
hole_ok &= (abs(also['end_printed_hole'] - P.SUPPORT_HOLE_PRINT_D) < 0.011
            and abs(also['middle_printed_hole'] - P.SUPPORT_HOLE_PRINT_D) < 0.011
            and abs(also['end_reamed_hole'] - P.SUPPORT_HOLE_D) < 0.011
            and P.SUPPORT_HOLE_PRINT_D < min(P.DRILL_D))
check('hole_allowances_am2', hole_ok, holes=hole_rows, drill_guides=also,
      rule='printed hole = nominal + functional clearance + 0.2-0.3 mm printing allowance. Measured on the built '
           'solids. The rod holes (Ø6, Ø11) are drilled in wood, not printed. The supports\' screw holes are the '
           f'exception: printed Ø{P.SUPPORT_HOLE_PRINT_D:g}, under the smallest drill, they are the rod\'s drill '
           'template and the Ø6 brad-point reams them to its own size on first use (see '
           'support_hole_printed_template_coaxial_and_sized).')

# ======================================================================== assembly interference
def ridge_zone(lk_name):
    """Cuff ridge region (both fingers), placed like the cuff link."""
    zone = []
    for s in (1, -1):
        zone.append(Part.makeBox(P.RIDGE_H + 0.6, P.RIDGE_Y1 - P.RIDGE_Y0 + 0.4, 2.2,
                                 V(min(s * (P.CUFF_SLOT_HALF - P.RIDGE_H - 0.1), s * (P.CUFF_SLOT_HALF + 0.5)),
                                   P.RIDGE_Y0 - 0.2, P.DETENT_Z - 1.1)))
    return moved(Part.makeCompound(zone), doc.getObject(lk_name).LinkPlacement)


def classify(asm_key):
    recs = ASM[asm_key]
    items = [(r, shp(r['name'])) for r in recs]
    src = {r['name']: r['source'] for r in recs}
    spines = {REF['end_spine'], REF['middle_spine']}
    intended, contacts, unexpected = [], [], []
    for (ra, sa), (rb, sb) in itertools.combinations(items, 2):
        if not sa.BoundBox.intersect(sb.BoundBox):
            continue
        com = sa.common(sb)
        vol = com.Volume
        pair = {src[ra['name']], src[rb['name']]}
        rec = dict(a=ra['name'], b=rb['name'], volume_mm3=round(vol, 4))
        if vol <= EPS_VOL:
            if sa.distToShape(sb)[0] < 1e-3:
                contacts.append(rec)
            continue
        cuff_name = next((n for n in (ra['name'], rb['name']) if src[n] == REF['cuff']), None)
        if pair == {REF['dot'], REF['dowel']} and vol < 1.0:
            intended.append(dict(rec, kind=f'dot crush ribs pressed into the Ø{P.CB_D:g} counterbore'))
        elif cuff_name and pair & spines and vol < 0.5 and com.cut(ridge_zone(cuff_name)).Volume < 1e-6:
            intended.append(dict(rec, kind=f'cap detent preload: ridges {P.DETENT_PRELOAD:.2f} mm into the groove '
                                           'ramp (AM1)'))
        else:
            unexpected.append(rec)
    kinds = {}
    for c in contacts:
        k = ' / '.join(sorted(doc.getObject(src[c[x]]).Label.split(' —')[0].split(' (')[0] for x in ('a', 'b')))
        kinds[k] = kinds.get(k, 0) + 1
    ikinds = {}
    for i in intended:
        ikinds[i['kind']] = ikinds.get(i['kind'], 0) + 1
    return intended, contacts, unexpected, kinds, ikinds


for key in ('spines',):
    intended, contacts, unexpected, kinds, ikinds = classify(key)
    check(f'assembly_{key}_interference', not unexpected and len(intended) == 5 + 10,
          unexpected_interferences=unexpected, intended_interference_kinds=ikinds,
          intended_examples=intended[:3], contacts_count=len(contacts), contact_kinds=kinds,
          note='Intended interferences are listed by kind; everything else must be zero. Contact = touching faces '
               '(seat lands, ledges, rod end on the top ledge, screw head on the hole edge, screw in the plug, tape '
               'between support and wall, dot on head, cap end wall on ledge).')

# ======================================================================== the joint: screw, rod, support, tape, plug
def support_link(variant, row, i):
    return f'{variant}_end_{row}_{i + 1}' if row != 'middle' else f'{variant}_middle_{i + 1}'


def axis_near(shape, radius, x, z, axis=(0, 1, 0)):
    """Axis (centre, direction) of the cylinder of `radius` along y near (x, z)."""
    local = shape.common(Part.makeBox(16, 120, 16, V(x - 8, -60, z - 8)))
    for r, c, a in cyl_faces(local, axis):
        if abs(r - radius) < 1e-6:
            return c, a
    raise RuntimeError(f'no Ø{2 * radius} axis near x={x} z={z}')


def off_angle(c0, a0, c1, a1):
    ang = math.degrees(a0.getAngle(a1))
    return round(((c1 - c0).cross(a0)).Length / a0.Length, 6), round(min(ang, 180 - ang), 6)


joint_rows, joint_ok = [], True
for variant in ('spines',):
    for row in ROWS:
        for i in range(5):
            x, z = P.DOWEL_X[i], P.HOLE_Z[row]
            sc, rod = shp(f'{variant}_screw_{row}_{i + 1}'), shp(f'{variant}_dowel_{i + 1}')
            sup, tp, pl_ = shp(support_link(variant, row, i)), shp(f'{variant}_tape_{row}_{i + 1}'), \
                shp(f'{variant}_plug_{row}_{i + 1}')
            c_s, a_s = axis_near(sc, P.SCREW_D / 2, x, z)
            axes = dict(rod_hole=axis_near(rod, P.ROD_HOLE_D / 2, x, z),
                        support_hole=axis_near(sup, P.SUPPORT_HOLE_D / 2, x, z),
                        plug=axis_near(pl_, P.PLUG_D / 2, x, z))
            coax = {k: off_angle(c_s, a_s, c, a) for k, (c, a) in axes.items()}
            inter = {k: round(overlap(sc, o), 5) for k, o in (('rod', rod), ('support', sup), ('tape', tp),
                                                              ('plug', pl_))}
            radial = dict(rod_hole_mm=round(dist(sc.common(Part.makeBox(40, 10, 40, V(x - 20, 12, z - 20))), rod), 4),
                          support_hole_mm=round(dist(sc.common(Part.makeBox(40, 6, 40, V(x - 20, 2, z - 20))), sup), 4))
            ok = (all(o < 1e-4 and a < 1e-4 for o, a in coax.values()) and all(v <= EPS_VOL for v in inter.values())
                  and radial['rod_hole_mm'] > 0.4 and radial['support_hole_mm'] > 0.2)
            joint_ok &= ok
            joint_rows.append(dict(variant=variant, row=row, dowel=i + 1, offset_angle_to_screw_axis=coax,
                                   screw_interference_mm3=inter, shank_clearance=radial,
                                   status='PASS' if ok else 'FAIL'))
check('screw_path_clear_and_coaxial_rod_support_plug', joint_ok, fixings=len(joint_rows),
      rows=joint_rows, gate='rod hole, support hole and plug axes coincide with the screw axis (offset and angle '
                            '< 1e-4); the screw envelope does not interfere with rod, support, tape or plug; the '
                            'Ø5 shank clears the Ø6 rod hole and the Ø6 support hole (clearance holes, so the '
                            'head clamps rod and support onto the wall)')

stack_rows, stack_ok = [], True
for row in ROWS:
    for i in range(5):
        x, z = P.DOWEL_X[i], P.HOLE_Z[row]
        sc, rod = shp(f'spines_screw_{row}_{i + 1}'), shp(f'spines_dowel_{i + 1}')
        sup, tp = shp(support_link('spines', row, i)), shp(f'spines_tape_{row}_{i + 1}')
        rim = []
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            r_ = P.CB_D / 2 + 0.05
            seg_ = probe(rod, (x + dx * r_, -5, z + dz * r_), (x + dx * r_, 40, z + dz * r_))
            rim.append(seg_[-1][1])
        head_top = sc.BoundBox.YMax
        xs = x + 4.0                               # beside the Ø6 hole, inside the counterbore and the head
        wood = probe(rod, (xs, -5, z), (xs, 40, z))
        plastic = probe(sup, (xs, -5, z), (xs, 40, z))
        tape_s = probe(tp, (xs, -5, z), (xs, 40, z))
        fixture = wood[0][1]                       # counterbore floor: the head bears here, wall at y = 0
        bearing = probe(sc, (xs, -5, z), (xs, 40, z))[0][0]    # the head's flat underside
        under_head = bearing - sc.BoundBox.YMin    # screw length is measured under a pan head
        lmin = fixture + P.PLUG_L + P.SCREW_D
        row_ = dict(row=row, dowel=i + 1, head_top_y=round(head_top, 4),
                    rod_surface_at_counterbore_rim_y=round(min(rim), 4),
                    head_below_surface_mm=round(min(rim) - head_top, 4),
                    stack_y_at_4mm_off_axis=dict(counterbore_floor=wood[0][1], rod_back=wood[0][0], support=plastic, tape=tape_s,
                                 wall=0.0),
                    head_bearing_face_y=bearing, head_on_floor_mm=round(bearing - fixture, 5),
                    fixture_mm=round(fixture, 3), fischer_min_screw_length_mm=round(lmin, 3),
                    screw_length_under_head_mm=round(under_head, 3), screw_tip_y=round(sc.BoundBox.YMin, 3),
                    tip_past_plug_mm=round(-P.PLUG_L - sc.BoundBox.YMin, 3),
                    wall_hole_depth_margin_mm=round(sc.BoundBox.YMin + P.WALL_HOLE_DEPTH, 3))
        ok = (row_['head_below_surface_mm'] >= 1.0 and under_head >= lmin - 1e-6 and abs(bearing - fixture) < 1e-4
              and abs(under_head - P.SCREW_L) < 1e-3
              and fixture > 25.0 and row_['tip_past_plug_mm'] >= P.SCREW_D and row_['wall_hole_depth_margin_mm'] >= 5)
        stack_ok &= ok
        row_['status'] = 'PASS' if ok else 'FAIL'
        stack_rows.append(row_)
thread_ok = (P.SCREW_TIP_Y <= -P.PLUG_L and 0.0 <= P.THREAD_TOP_Y < P.CB_FLOOR_Y
             and min(P.DRILL_D[0], P.ROD_HOLE_D, P.SUPPORT_HOLE_D) > P.SCREW_THREAD_D_RANGE[1])
check('screw_stack_head_below_surface_and_fischer_length', stack_ok and thread_ok, rows=stack_rows,
      screw=f'SPAX Halbrundkopf (pan head) 5 x 70, T20, WIROX; head Ø{P.SCREW_HEAD_D:g} '
            f'(ETA {P.SCREW_HEAD_D_SPEC[0]:g}..{P.SCREW_HEAD_D_SPEC[1]:g}) x {P.SCREW_HEAD_K:g} max, flat bearing face; '
            f'L = {P.SCREW_L:g} under the head',
      plug='fischer DuoPower 6 x 30, flush; fischer rule: screw length >= fixture + plug length + screw diameter',
      choice=f'fixture {stack_rows[0]["fixture_mm"]} mm > 25 mm, so 5 x 70, not 5 x 60 (needs {P.FISCHER_MIN_L} mm)',
      head_seat='the flat underside bears on the flat counterbore floor; no cone, so no radial wedge in the pine',
      thread=dict(thread_length_mm=P.SCREW_THREAD_L, thread_top_y=P.THREAD_TOP_Y, plain_neck_mm=P.SCREW_NECK_L,
                  rod_back_y=P.WALL_GAP, plug_y=[-P.PLUG_L, 0.0], ok=thread_ok,
                  meaning='the thread runs from the tip to 9 mm under the head: it fills the plug and passes the '
                          'support and the back of the rod, where both holes are clearance holes (>= 5.98 against '
                          'a thread <= 5.1), so it never bites them and the head clamps.'),
      gate='head >= 1.0 mm below the lowest rod surface at the counterbore rim; head flat on the floor; length under '
           'the head >= fischer minimum; tip >= d past the plug and >= 5 mm short of the 50 mm wall hole (the 10 mm '
           'gap is gated in the tape check)')

gap_rows, gap_ok = [], True
for variant in ('spines',):
    for row in ROWS:
        for i in range(5):
            x, z = P.DOWEL_X[i], P.HOLE_Z[row]
            sup, tp = shp(support_link(variant, row, i)), shp(f'{variant}_tape_{row}_{i + 1}')
            rod = shp(f'{variant}_dowel_{i + 1}')
            zs = (sup.BoundBox.ZMin + 0.5, sup.BoundBox.ZMax - 0.5)
            # the wall face, probed along z just inside it beside the hole: one solid run = no channel, no rims
            face_run = probe(sup, (x + 4, P.SUPPORT_BACK_Y + 0.05, zs[0]), (x + 4, P.SUPPORT_BACK_Y + 0.05, zs[1]))
            back = probe(sup, (x + 4, -2, z), (x + 4, 25, z))
            rod_back = probe(rod, (x, -2, z + 9), (x, 40, z + 9))[0][0]
            tb = tp.BoundBox
            r_ = dict(variant=variant, row=row, dowel=i + 1, support_wall_face_y=round(sup.BoundBox.YMin, 4),
                      wall_face_solid_runs_along_z=len(face_run), back_at_hole_y=back[0][0],
                      tape_y=[round(tb.YMin, 4), round(tb.YMax, 4)], tape_to_support_mm=round(dist(tp, sup), 5),
                      rod_back_y=rod_back, gap_mm=round(rod_back, 4))
            ok = (abs(sup.BoundBox.YMin - P.SUPPORT_BACK_Y) < 1e-6 and len(face_run) == 1
                  and abs(back[0][0] - P.SUPPORT_BACK_Y) < 1e-6 and abs(tb.YMin) < 1e-6
                  and abs(tb.YMax - P.SUPPORT_BACK_Y) < 1e-6 and r_['tape_to_support_mm'] < 1e-4
                  and abs(rod_back - P.WALL_GAP) < 1e-3)
            gap_ok &= ok
            r_['status'] = 'PASS' if ok else 'FAIL'
            gap_rows.append(r_)
# The real gap follows the tape. Its thickness under the screw is not known: TAPE_CLAMPED_T is a design range.
gap_range = [round(P.WALL_GAP - P.SUPPORT_BACK_Y + t, 3) for t in P.TAPE_CLAMPED_T]
gap_ok &= gap_range[0] < P.WALL_GAP < gap_range[1] and list(P.ROD_GAP_RANGE) == gap_range
check('tape_flat_under_support_rod_gap', gap_ok, rows=gap_rows,
      tape=f'tesa Powerbond Indoor {P.TAPE_W:.0f} x {P.TAPE_T} mm, flat between the support\'s flat wall face and the '
           f'wall; the support is {P.SUPPORT_BACK_Y:g} mm thinner on its wall side, the model takes the tape clamped '
           f'to {P.SUPPORT_BACK_Y:g} mm',
      rod_gap_range_mm=dict(tape_clamped_mm=list(P.TAPE_CLAMPED_T), rod_back_to_wall_mm=gap_range,
                            basis='design range: how far the screw squashes the foam is not known (0.3 mm = fully '
                                  'crushed foam, a guess; 1.1 mm = not compressed)'),
      gate='wall face flat and solid (one solid run along the support, no channel, no rims) at y = '
           f'{P.SUPPORT_BACK_Y:g}; the tape fills wall to support; rod back at y = 10 in the model. Reported: the rod '
           'gap over the tape range; gated: it brackets 10. The foam sits in the clamped joint, so the gap and the '
           'clamp may relax with creep: untested.')

# ======================================================================== datums: rod ends, end caps, dots
x3 = P.DOWEL_X[2]
dowel3 = shp('spines_dowel_3')
top_ledge = probe(shp('spines_end_top_3'), (x3, 15, 1480), (x3, 15, 1515))
bot_ledge = probe(shp('spines_end_bottom_3'), (x3, 15, -10), (x3, 15, 10))
z_top_inner, z_bot_inner = top_ledge[0][0], bot_ledge[-1][1]
rod_bb = dowel3.optimalBoundingBox()
dowel_src = shp(REF['dowel'])


def rod_hole_z(near, s=None):
    s = s or shp(REF['dowel'])
    return min((c.z for r, c, a in cyl_faces(s, (0, 1, 0)) if abs(r - P.ROD_HOLE_D / 2) < 1e-6),
               key=lambda zz: abs(zz - near))


ends, ends_ok = {}, True
for row, end_z in (('top', rod_bb.ZMax), ('bottom', rod_bb.ZMin)):
    lk = f'spines_cuff_{row}_3'
    cap = shp(lk).optimalBoundingBox()
    hz = rod_hole_z(P.HOLE_Z[row], dowel3)
    head = shp(f'spines_screw_{row}_3').optimalBoundingBox()
    ledge_hole = abs(hz - (z_top_inner if row == 'top' else z_bot_inner))
    cb_far = hz - P.CB_D / 2 if row == 'top' else hz + P.CB_D / 2
    cover = (cb_far - cap.ZMin) if row == 'top' else (cap.ZMax - cb_far)
    head_cap = dict(head_x=[round(head.XMin, 3), round(head.XMax, 3)], cap_x=[round(cap.XMin, 3), round(cap.XMax, 3)],
                    recess_z=[round(hz - P.CB_D / 2, 3), round(hz + P.CB_D / 2, 3)],
                    cap_z=[round(cap.ZMin, 3), round(cap.ZMax, 3)],
                    cap_to_head_mm=round(dist(shp(lk), shp(f'spines_screw_{row}_3')), 4))
    covered = (cap.XMin < head.XMin and head.XMax < cap.XMax and cap.ZMin < hz - P.CB_D / 2
               and hz + P.CB_D / 2 < cap.ZMax)
    clash = overlap(shp(lk), shp(f'spines_screw_{row}_3')) + overlap(shp(lk), dowel3)
    r_ = dict(rod_end_z=round(end_z, 4), hole_axis_z=round(hz, 4), end_distance_mm=round(abs(end_z - hz), 4),
              support_ledge_to_hole_mm=round(ledge_hole, 4), cap_covers_counterbore_by_mm=round(cover, 3),
              cap_hides_screw_head_front_view=covered, head_in_cap=head_cap, cap_interference_mm3=round(clash, 5))
    want = P.END_EDGE_DIST - (P.TOP_FLOAT if row == 'top' else 0.0)
    ok = (abs(r_['end_distance_mm'] - want) < 1e-3 and r_['end_distance_mm'] >= P.END_MIN_EDGE
          and abs(ledge_hole - P.END_EDGE_DIST) < 1e-3 and cover >= 1.0 and covered and clash <= EPS_VOL
          and head_cap['cap_to_head_mm'] >= 1.0)
    ends_ok &= ok
    r_['status'] = 'PASS' if ok else 'FAIL'
    ends[row] = r_
float_top = round(z_top_inner - rod_bb.ZMax, 4)
check('end_caps_cover_end_screws_and_end_distance', ends_ok and abs(float_top - P.TOP_FLOAT) < 1e-3
      and abs(z_bot_inner - rod_bb.ZMin) < 1e-3, ends=ends, bottom_datum_z=z_bot_inner,
      top_ledge_inner_z=z_top_inner, top_float_mm=float_top,
      note='The rod end grain stands on the bottom ledge; the top ledge floats TOP_FLOAT above the nominal rod. Each '
           'end screw is END_EDGE_DIST from its support\'s ledge: the rod is drilled on the bench through its '
           'supports, the bottom one with the rod end on its ledge, the top one with the float gap above the rod end, '
           f'so the top hole sits END_EDGE_DIST - float from the end grain (nominal here). The cap must cover the Ø{P.CB_D:g} counterbore '
           'by >= 1 mm (so it hides the head, which always sits inside the recess) and clear the head by >= 1 mm. The '
           'worst-case recess offset is checked in pan_head_seats_in_recess.')

dots = []
for i in range(5):
    s = shp(f'spines_dot_{i + 1}')
    com = s.Solids[0].CenterOfMass
    bb_ = s.optimalBoundingBox()
    edge_x = com.x + P.DOT_D / 2 - 0.05           # the dot's thinnest edge: across the rod, where the rim is lowest
    dots.append(dict(x=round(com.x, 4), z=round(com.z, 5), crown_y=round(bb_.YMax, 4),
                     on_head_mm=round(dist(s, shp(f'spines_screw_middle_{i + 1}')), 5),
                     thickness_centre_mm=round(bb_.YMax - bb_.YMin, 4),
                     thickness_at_edge_mm=round(probe(s, (edge_x, 20, com.z), (edge_x, 40, com.z))[0][1] - bb_.YMin, 4)))
zs = [d['z'] for d in dots]
check('five_dots_level_at_z750_on_the_heads', all(abs(z - P.Z_MIDDLE) < 0.01 for z in zs)
      and max(zs) - min(zs) < 0.01 and all(abs(d['crown_y'] - P.CROWN_Y) < 0.05 and d['on_head_mm'] < 1e-4
                                           and d['thickness_at_edge_mm'] >= 1.0 for d in dots),
      dots=dots, spread_mm=round(max(zs) - min(zs), 6), dot_d_mm=P.DOT_D,
      gate='level, crown on the rod surface, seated on the head, >= 1.0 mm thick at its thinnest edge')

# ======================================================================== cuff: seated play (AM1) and extraction
def clipped(shape, box):
    """`shape` cut to `box`: the same overlap with anything inside the box, for a smaller boolean."""
    return shape.common(box) if shape.BoundBox.intersect(box.BoundBox) else shape


def finger_deflection(cuff_shape, spine_shape, lk_pl):
    """Outward finger deflection needed to clear the spine, per side (bisection on each ridge)."""
    out = {}
    for s in (1, -1):
        local = Part.makeBox(P.RIDGE_H + 0.6, P.RIDGE_Y1 - P.RIDGE_Y0 + 0.4, 2.2,
                             V(min(s * (P.CUFF_SLOT_HALF - P.RIDGE_H - 0.1), s * (P.CUFF_SLOT_HALF + 0.5)),
                               P.RIDGE_Y0 - 0.2, P.DETENT_Z - 1.1))
        ridge = cuff_shape.common(moved(local, lk_pl))
        outward = lk_pl.Rotation.multVec(V(s, 0, 0))
        if overlap(ridge, spine_shape) <= 1e-6:
            out['R' if s > 0 else 'L'] = 0.0
            continue
        rb = ridge.BoundBox       # the ridge moves at most 1 mm: the spine near it gives the same overlaps
        near = clipped(spine_shape, Part.makeBox(rb.XLength + 3, rb.YLength + 3, rb.ZLength + 3,
                                                 V(rb.XMin - 1.5, rb.YMin - 1.5, rb.ZMin - 1.5)))
        lo, hi = 0.0, 1.0
        for _ in range(14):
            mid = (lo + hi) / 2
            if overlap(moved(ridge, A.Placement(outward * mid, ROT0)), near) > 1e-6:
                lo = mid
            else:
                hi = mid
        out['R' if s > 0 else 'L'] = round(hi, 3)
    return out


TRAVEL = (0.0, 0.01, 0.02, 0.05, 0.1, 0.2)     # mm away from the ledge
RISE = 0.003                                     # minimum rise per step; the bisection resolves 6e-5 mm


def seated_play(cuff_s, spine, lk_pl, away):
    """AM1: the end wall is blocked toward the ledge, both fingers are preloaded when seated, and each finger's
    deflection rises strictly with every step away from the ledge. Free travel is measured against the seated
    baseline: the largest step at which any finger is not above its seated deflection (flat or falling = free)."""
    zone = moved(Part.makeCompound([Part.makeBox(P.RIDGE_H + 0.6, P.RIDGE_Y1 - P.RIDGE_Y0 + 0.4, 2.2, V(
        min(s * (P.CUFF_SLOT_HALF - P.RIDGE_H - 0.1), s * (P.CUFF_SLOT_HALF + 0.5)), P.RIDGE_Y0 - 0.2,
        P.DETENT_Z - 1.1)) for s in (1, -1)]), lk_pl)
    rigid = cuff_s.cut(zone)
    blocked = overlap(shifted(rigid, dz=-away * 0.02), spine)
    prof = []
    for t in TRAVEL:
        pl = A.Placement(V(0, 0, away * t), ROT0)
        prof.append(dict(away_mm=t, deflection_mm=finger_deflection(moved(cuff_s, pl), spine, pl.multiply(lk_pl)),
                         rigid_overlap_mm3=round(overlap(moved(rigid, pl), spine), 6)))
    fingers = ('R', 'L')
    d0 = {f: prof[0]['deflection_mm'][f] for f in fingers}
    rising = {f: all(q['deflection_mm'][f] > p_['deflection_mm'][f] + RISE for p_, q in zip(prof, prof[1:]))
              for f in fingers}
    free = max([r['away_mm'] for r in prof[1:] for f in fingers if r['deflection_mm'][f] <= d0[f] + RISE],
               default=0.0)
    ok = (blocked > EPS_VOL and all(d0[f] > 0.01 for f in fingers) and all(rising.values()) and free <= 0.05
          and prof[0]['rigid_overlap_mm3'] <= 1e-6)
    return ok, dict(end_wall_blocked_toward_ledge_mm3=round(blocked, 4), seated_preload_mm=d0,
                    strictly_rising=rising, free_travel_mm=free if free < TRAVEL[-1] else f'>= {TRAVEL[-1]}',
                    deflection_vs_travel=prof, status='PASS' if ok else 'FAIL')


def groove_cutters(z):
    """The END spine's two 90 deg V-grooves at spine-local z, as in build.py."""
    edge, length = P.GROOVE_DEPTH * math.sqrt(2), P.GROOVE_Y1 - P.GROOVE_Y0
    out = []
    for s in (1, -1):
        b = Part.makeBox(edge, length, edge, V(-edge / 2, -length / 2, -edge / 2))
        b.Placement = A.Placement(V(s * P.SPINE_HALF_W, (P.GROOVE_Y0 + P.GROOVE_Y1) / 2, z), A.Rotation(V(0, 1, 0), 45))
        out.append(b)
    return Part.makeCompound(out)


# Negative self-tests: END-spine variants built in memory from the nominal solid (grooves filled, re-cut).
end_nominal = shp(REF['end_spine'])
fill = shp('End_spine_refined').common(groove_cutters(P.GROOVE_Z))
no_groove = end_nominal.fuse(fill).removeSplitter()
VARIANTS = {
    'nominal_rebuilt': (no_groove.cut(groove_cutters(P.GROOVE_Z)), 'PASS',
                        'grooves re-cut at the nominal position (sanity: the self-test geometry reproduces the model)'),
    'reversed_flank': (no_groove.cut(groove_cutters(P.DETENT_Z + P.GROOVE_OFFSET)), 'FAIL',
                       'grooves 1 mm toward the ledge: the ridge rides the far flank, deflection falls as the cuff '
                       'leaves (the reviewer\'s case)'),
    'flat_contact': (no_groove, 'FAIL', 'no groove: the ridge presses a flat side face, deflection stays constant'),
    'centred_no_preload': (no_groove.cut(groove_cutters(P.DETENT_Z)), 'FAIL',
                           'groove centred on the ridge (the first design\'s geometry): no preload, 0.35 mm free travel'),
}
CUFF_TRAVEL = -P.CUFF_MOUTH_Z          # axial travel that releases a cap


def cuff_reach(cuff_s, away):
    """Box around all the cap reaches on its extraction path (CUFF_TRAVEL + 1 mm away from the ledge), 2 mm larger
    all round (the fingers shift at most 1 mm outward). Obstacles are cut to it once: an overlap with anything
    inside the box is the same, and each boolean works on a small piece instead of a whole support or rod."""
    bb, m, reach = cuff_s.BoundBox, 2.0, away * (CUFF_TRAVEL + 1.0)
    z0, z1 = bb.ZMin + min(0.0, reach), bb.ZMax + max(0.0, reach)
    return Part.makeBox(bb.XLength + 2 * m, bb.YLength + 2 * m, z1 - z0 + 2 * m, V(bb.XMin - m, bb.YMin - m, z0 - m))


play_rows, play_ok = {}, True
selftests, selftest_ok = {}, abs(VARIANTS['nominal_rebuilt'][0].Volume - end_nominal.Volume) < 1e-3
CUFFS = {}
for which, away in (('top', 1), ('bottom', -1)):
    i = 3
    lk_name = f'spines_cuff_{which}_{i}'
    lk_pl = doc.getObject(lk_name).LinkPlacement
    cuff_s, spine = shp(lk_name), shp(f'spines_end_{which}_{i}')
    sp_pl = doc.getObject(f'spines_end_{which}_{i}').LinkPlacement
    reach = cuff_reach(cuff_s, away)
    CUFFS[which] = (away, i, lk_name, lk_pl, cuff_s, spine, reach)
    ok, row = seated_play(cuff_s, clipped(spine, reach), lk_pl, away)
    play_ok &= ok
    play_rows[which] = dict(gravity='pulls away from the ledge' if which == 'bottom' else 'pushes onto the ledge',
                            **row)
    for vname, (vshape, expect, why) in VARIANTS.items():
        vok, vrow = seated_play(cuff_s, clipped(moved(vshape, sp_pl), reach), lk_pl, away)
        got = 'PASS' if vok else 'FAIL'
        selftest_ok &= got == expect
        selftests[f'{vname}/{which}'] = dict(expected=expect, got=got, why=why,
                                             seated_preload_mm=vrow['seated_preload_mm'],
                                             strictly_rising=vrow['strictly_rising'],
                                             free_travel_mm=vrow['free_travel_mm'],
                                             deflection_R=[r['deflection_mm']['R'] for r in vrow['deflection_vs_travel']])
check('cuff_seated_axial_play_le_0_05mm_both_orientations', play_ok and selftest_ok, cuffs=play_rows,
      self_tests=selftests, self_tests_status='PASS' if selftest_ok else 'FAIL',
      design=f'groove centre {P.GROOVE_OFFSET} mm further from the ledge than the ridge: each ridge rests '
             f'{P.DETENT_PRELOAD:.2f} mm up the 45° flank nearer the ledge, so the finger preload pulls the end wall '
             'onto the ledge in both orientations (AM1)',
      gate=f'end wall blocked toward the ledge; seated preload > 0.01 mm on both fingers; each finger\'s deflection '
           f'rises by more than {RISE} mm at every step of {list(TRAVEL)} mm away from the ledge; free travel against '
           'the seated baseline <= 0.05 mm. The check must also FAIL the in-memory negative variants.',
      method='finger deflection = smallest outward shift of each ridge that clears the spine, by bisection')
BAD_PRISMS = []         # face prisms OCC could not build: the swept bound is then not proven, and its gate fails


def swept_pieces(shape, vec):
    """Solids whose union is exactly the volume `shape` sweeps moving by s * vec, 0 <= s <= 1: the start, the end and
    the prism of every face. A face parallel to vec (a plane containing it, a cylinder along it) sweeps no volume
    and is left out; any other prism must come out a valid solid."""
    d = V(vec)
    d.normalize()
    out = [shape, moved(shape, A.Placement(vec, ROT0))]
    for f in shape.Faces:
        srf = f.Surface
        if (isinstance(srf, Part.Plane) and abs(srf.Axis.dot(d)) < 1e-9) or \
                (isinstance(srf, Part.Cylinder) and abs(abs(srf.Axis.dot(d)) - 1) < 1e-9):
            continue
        try:
            q = f.extrude(vec)
        except Part.OCCError:
            q = None
        if q is None or not q.isValid() or not q.Solids:
            BAD_PRISMS.append(type(srf).__name__)
            continue
        out.append(q)
    return out


def swept_deflection(cuff_shape, spine_shape, lk_pl, path):
    """Outward finger deflection that clears the spine at every point of the path (per side): the deflection that
    clears each ridge's swept volume, every piece measured on its own (an upper bound of the sampled maximum)."""
    out = {}
    for s in (1, -1):
        local = Part.makeBox(P.RIDGE_H + 0.6, P.RIDGE_Y1 - P.RIDGE_Y0 + 0.4, 2.2,
                             V(min(s * (P.CUFF_SLOT_HALF - P.RIDGE_H - 0.1), s * (P.CUFF_SLOT_HALF + 0.5)),
                               P.RIDGE_Y0 - 0.2, P.DETENT_Z - 1.1))
        pieces = swept_pieces(cuff_shape.common(moved(local, lk_pl)), path)
        outward = lk_pl.Rotation.multVec(V(s, 0, 0))

        def touches(d):
            return sum(overlap(moved(q, A.Placement(outward * d, ROT0)), spine_shape) for q in pieces) > 1e-6
        if not touches(0.0):
            out['R' if s > 0 else 'L'] = 0.0
            continue
        lo, hi = 0.0, 1.0
        for _ in range(14):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if touches(mid) else (lo, mid)
        out['R' if s > 0 else 'L'] = round(hi, 3)
    return out


extract_rows, extract_ok = {}, True
for which, (away, i, lk_name, lk_pl, cuff_s, spine, reach) in CUFFS.items():
    zone = ridge_zone(lk_name)
    rigid, ridges = cuff_s.cut(zone), cuff_s.common(zone)        # the cap = its rigid body + its two ridges
    # extraction path with every structural fixing in place
    obstacles = [spine, shp(f'spines_dowel_{i}'), shp(f'spines_screw_{which}_{i}'), shp(f'spines_plug_{which}_{i}'),
                 shp(f'spines_tape_{which}_{i}')]
    near = [clipped(ob, reach) for ob in obstacles]          # the path stays inside `reach`
    travel = CUFF_TRAVEL
    path = V(0, 0, away * (travel + 1.0))                     # 0 .. travel + 1 mm away from the ledge, continuously
    # The rigid body's overlap with an obstacle at any point of the path is at most the overlap of the body's swept
    # volume with it (start, end and face prisms, each measured: their sum is an upper bound).
    pieces = swept_pieces(rigid, path)
    swept_rigid = sum(overlap(q, ob) for ob in near for q in pieces)
    max_defl = max(swept_deflection(cuff_s, near[0], lk_pl, path).values())
    free = moved(cuff_s, A.Placement(V(0, 60, away * (travel + 0.5)), ROT0))    # outside `reach`: whole obstacles
    free_hit = sum(overlap(free, ob) for ob in obstacles)
    ok = swept_rigid <= EPS_VOL and max_defl <= P.DETENT_RELEASE + 0.02 and free_hit <= EPS_VOL and not BAD_PRISMS
    row = dict(method='continuous: the whole path as swept volumes', unbuilt_prisms=list(BAD_PRISMS), rigid_body_interference_mm3=round(swept_rigid, 5),
               max_finger_deflection_mm=round(max_defl, 3), axial_travel_to_release_mm=travel,
               then_lifted_away_interference_mm3=round(free_hit, 5))
    if FULL:    # the sampled reference: every 0.25 mm, finger deflection every 1 mm
        max_rigid, s_defl, max_ridge_vol, samples, t = 0.0, 0.0, 0.0, 0, 0.0
        while t <= travel + 1.0 + 1e-9:
            pl = A.Placement(V(0, 0, away * t), ROT0)
            c, rg = moved(cuff_s, pl), moved(rigid, pl)
            max_rigid = max(max_rigid, sum(overlap(rg, ob) for ob in near))
            ridge_vol = overlap(moved(ridges, pl), near[0])       # = cap overlap - rigid-body overlap, on small pieces
            max_ridge_vol = max(max_ridge_vol, ridge_vol)
            if ridge_vol > 1e-6 and samples % 4 == 0:
                s_defl = max(s_defl, max(finger_deflection(c, near[0], pl.multiply(lk_pl)).values()))
            samples += 1
            t += 0.25
        agree = max_rigid <= swept_rigid + 1e-9 and s_defl <= max_defl + 1e-3
        FULL_REF.append(dict(kind='cap extraction', agree=agree))
        row['sampled_reference'] = dict(samples=samples, step_mm=0.25, rigid_body_interference_mm3=round(max_rigid, 5),
                                        detent_interference_max_mm3=round(max_ridge_vol, 4),
                                        max_finger_deflection_mm=round(s_defl, 3), within_the_continuous_bounds=agree)
        ok &= agree
    row['status'] = 'PASS' if ok else 'FAIL'
    extract_ok &= ok
    extract_rows[which] = row
# Negative variant: a 1 x 1 x 2 lug inside the top cap's bore at its mouth, 0.3 mm into the rod it runs along while the
# cap comes off. The continuous bound must exceed the gate (with --full, the sampled reference too).
away, i, lk_name, lk_pl, cuff_s, spine, reach = CUFFS['top']
lug = Part.makeBox(1.0, 1.0, 2.0, V(P.DOWEL_X[i - 1] + P.DOWEL_R - 0.3, P.AXIS_Y - 0.5, cuff_s.BoundBox.ZMin + 1.0))
lugged = cuff_s.cut(ridge_zone(lk_name)).fuse(lug)
near = [clipped(ob, reach) for ob in (spine, shp(f'spines_dowel_{i}'), shp(f'spines_screw_top_{i}'),
                                      shp(f'spines_plug_top_{i}'), shp(f'spines_tape_top_{i}'))]
path = V(0, 0, away * (CUFF_TRAVEL + 1.0))
neg = dict(variant='1 x 1 x 2 mm lug in the top cap\'s bore, 0.3 mm into the rod', expected='FAIL',
           swept_rigid_mm3=round(sum(overlap(q, ob) for ob in near for q in swept_pieces(lugged, path)), 4))
neg['got'] = 'FAIL' if neg['swept_rigid_mm3'] > EPS_VOL else 'PASS'
if FULL:
    neg['sampled_reference_mm3'] = round(max(sum(overlap(moved(lugged, A.Placement(V(0, 0, away * k * 0.25), ROT0)), ob)
                                                 for ob in near) for k in range(int((CUFF_TRAVEL + 1.0) / 0.25) + 1)), 4)
    neg['got'] = 'FAIL' if neg['got'] == 'FAIL' and neg['sampled_reference_mm3'] > EPS_VOL else 'PASS'
extract_ok &= neg['got'] == 'FAIL'
check('cuff_axial_extraction_path_and_service_clearance', extract_ok, cuffs=extract_rows, negative_variant=neg,
      service_clearance=f'{-P.CUFF_MOUTH_Z:.0f} mm of axial travel releases the cap; keep >= 35 mm free above the top '
                        'cuffs and below the bottom cuffs',
      structural_fixings_in_place='the 5 x 70 screw, plug and tape stay fitted during the whole path',
      detent_model='the ridge overlap with the spine is modelled, not excluded: it is reported as the finger '
                   'deflection needed anywhere on the path (the deflection that clears the ridges\' swept volume); '
                   'the cuff body outside the ridges must never interfere (its overlap with each obstacle swept back '
                   'along the path). --full also samples the path every 0.25 mm (the reference), which must stay '
                   'within these bounds')

# ======================================================================== counterbore: depth ring and pilot (the recess)
tool, cbc, ring = shp('cbore_tool'), shp('cbore_collar'), shp('cbore_ring')
rod3 = shp('spines_dowel_3')
zm = P.Z_MIDDLE
pc, pa = axis_near(tool, P.CB_PILOT_D / 2, x3, zm)
hc, ha = axis_near(rod3, P.ROD_HOLE_D / 2, x3, zm)
floor_y = min(f.BoundBox.YMin for f in tool.Faces if f.Surface.__class__.__name__ == 'Cylinder'
              and abs(f.Surface.Radius - P.CB_D / 2) < 1e-6)
pilot_play = (P.ROD_HOLE_D - P.CB_PILOT_D) / 2
# the documented setup: cutter face flush with the ring's lower face, then the collar moved CB_DEPTH AWAY from the cutter
ring_len = ring.BoundBox.YLength
ring_top = P.CROWN_Y + ring_len                                   # the ring rests on the crown
DOC_SETUP = f'documented (collar {P.CB_DEPTH:g} mm away from the cutter)'
setups = {DOC_SETUP: ring_len + P.CB_DEPTH,
          f'reversed (collar {P.CB_DEPTH:g} mm toward the cutter)': ring_len - P.CB_DEPTH}
setup_depth = {k: round(P.CROWN_Y - (ring_top - sep), 4) for k, sep in setups.items()}
modelled_sep = round(cbc.BoundBox.YMin - floor_y, 4)
cb_row = dict(documented_setup=dict(collar_to_cutter_mm=setups[DOC_SETUP], depth_from_crown_mm=setup_depth[DOC_SETUP]),
              reversed_setup_depth_mm=min(setup_depth.values()),
              modelled_collar_to_cutter_mm=modelled_sep, pilot_to_rod_hole=off_angle(pc, pa, hc, ha), pilot_radial_play_mm=pilot_play,
              counterbore_floor_y=round(floor_y, 4), depth_from_crown_mm=round(P.CROWN_Y - floor_y, 4),
              collar_on_ring_mm=round(dist(cbc, ring), 5), ring_on_crown_mm=round(dist(ring, rod3), 5),
              tool_vs_rod_mm3=round(overlap(tool, rod3), 5),
              recess_offset_worst_mm=round((P.HOLE_D_MAX - P.CB_PILOT_D_MIN) / 2, 3),
              recess_diameter_mm=round(2 * max(f.Surface.Radius for f in tool.Faces
                                                if f.Surface.__class__.__name__ == 'Cylinder'
                                                and f.BoundBox.YMax < floor_y + 13), 4))
cb_ok = (cb_row['pilot_to_rod_hole'][0] < 1e-4 and abs(cb_row['depth_from_crown_mm'] - P.CB_DEPTH) < 1e-3
         and abs(cb_row['documented_setup']['depth_from_crown_mm'] - P.CB_DEPTH) < 1e-3
         and abs(modelled_sep - P.CB_COLLAR_SEP) < 1e-3 and cb_row['reversed_setup_depth_mm'] < 0
         and cb_row['collar_on_ring_mm'] < 1e-4 and cb_row['ring_on_crown_mm'] < 1e-4 and cb_row['tool_vs_rod_mm3'] <= EPS_VOL)
check('counterbore_recess_depth_and_pilot', cb_ok, counterbore=cb_row,
      collar=f'zero the cutter face on the depth ring\'s lower face, then move the collar {P.CB_DEPTH:g} mm AWAY from the '
             f'cutter ({P.CB_COLLAR_SEP:g} mm collar face to cutter face); the reversed setting would stop the cutter '
             'above the crown',
      note=f'The DIN 373 pilot (Ø{P.CB_PILOT_D:g}) runs in the Ø6 rod hole with up to {cb_row["recess_offset_worst_mm"]} '
           'mm of radial play, so the recess may sit that far off the hole; the collar stops on the printed ring resting '
           f'on the crown, {P.CB_DEPTH:g} mm deep. The pan head does not centre itself: see pan_head_seats_in_recess.')

# ======================================================================== support hole: the rod's drill template
# No drilling jig (the maintainer's decision, 2026-10-28): each support's screw hole is printed, and the rod is drilled through
# it, so the support is its own rod's template. The Ø6 brad-point reams the undersize printed hole on first use, in the
# pass that drills the rod. Print errors of the support cancel; what remains is the drill's play in that short bore.
def budget(terms):
    """terms: (name, axis, value), axis 'x'/'z' (components in the support plane) or 'r' (any direction).
    Worst = |(Σ|x|, Σ|z|)| + Σ|r|; RSS = sqrt(Σx² + Σz² + Σr²)."""
    sx = sum(abs(v) for _, a, v in terms if a == 'x')
    sz = sum(abs(v) for _, a, v in terms if a == 'z')
    sr = sum(abs(v) for _, a, v in terms if a == 'r')
    return round(math.hypot(sx, sz) + sr, 4), round(math.sqrt(sum(v * v for _, _, v in terms)), 4)


def guide_error(c, length, lever):
    """Drill in a round bore of diametral clearance c and length `length`: offset c/2 plus full tilt c/length, levered
    `lever` past the bore's exit. A radial bound: offset and tilt can both point the same way."""
    return c / 2 + c / length * lever


def screw_line_ok(plug_off, rod_off, room, k):
    """The straight screw line of slope k through the plug centre stays within `room` of the support hole axis
    (y 0..entry) and of the rod hole axis (offset rod_off, y 10..floor), checked at the four ends."""
    y0 = -P.PLUG_L / 2
    line = lambda y: plug_off + k * (y - y0)  # noqa: E731
    return all(abs(line(y)) <= room + 1e-9 for y in (0.0, entry_y)) and \
        all(abs(line(y) - rod_off) <= room + 1e-9 for y in (P.WALL_GAP, P.CB_FLOOR_Y))


def screw_line_fits(plug_off, rod_off, room):
    """Is there a straight screw line through the plug centre (offset plug_off from the support hole axis) that stays
    within `room` of the support hole axis (y 0..entry) and of the rod hole axis (offset rod_off, y 10..floor)?
    Returns the first such slope on the 0.0005 grid over -0.1..0.1. Each end condition is linear in the slope, so
    the allowed slopes are one interval: its lowest grid slopes are tested directly. --full: the 401-slope scan."""
    y0, lo, hi = -P.PLUG_L / 2, -0.1, 0.1
    for y, c in ((0.0, 0.0), (entry_y, 0.0), (P.WALL_GAP, rod_off), (P.CB_FLOOR_Y, rod_off)):
        d = y - y0                                   # > 0: the plug centre lies behind every end
        lo, hi = max(lo, (c - room - 1e-9 - plug_off) / d), min(hi, (c + room + 1e-9 - plug_off) / d)
    out = (False, None)
    if lo <= hi + 1e-12:
        for j in range(max(-200, math.ceil(lo * 2000) - 2), min(200, math.floor(hi * 2000) + 2) + 1):
            if screw_line_ok(plug_off, rod_off, room, j / 2000.0):
                out = (True, round(j / 2000.0, 4))
                break
    if FULL:
        ref = next(((True, round(j / 2000.0, 4)) for j in range(-200, 201)
                    if screw_line_ok(plug_off, rod_off, room, j / 2000.0)), (False, None))
        FULL_REF.append(dict(kind='screw line', exact=out, scan=ref, agree=ref == out))
    return out


r_print, chamfer = P.SUPPORT_HOLE_PRINT_D / 2, P.SUPPORT_HOLE_CHAMFER
tpl_src, tpl_src_ok, entries, bores = {}, True, [], []
for code, ref_, zh in (('end-spine', 'end_spine', P.END_HOLE_Z), ('middle-spine', 'middle_spine', 0.0)):
    s = pshape(code)
    d_print = cyl_at(s, (0, 1, 0), (0, 5, zh))
    d_reamed = cyl_at(shp(REF[ref_]), (0, 1, 0), (0, 5, zh))
    bore = [f for f in s.Faces if f.Surface.__class__.__name__ == 'Cylinder' and abs(f.Surface.Radius - r_print) < 1e-6]
    cones = [f for f in s.Faces if f.Surface.__class__.__name__ == 'Cone'
             and abs(f.BoundBox.YMin - P.SUPPORT_BACK_Y) < 1e-6 and abs(f.BoundBox.Center.z - zh) < 1e-3]
    entry = probe(s, (0, -2, zh + r_print + 1), (0, 25, zh + r_print + 1))[-1][1]     # cradle bottom beside the hole
    bore_y0 = min(f.BoundBox.YMin for f in bore) if bore else None
    cone_ = cones[0] if len(cones) == 1 else None
    row_ = dict(printed_d_mm=d_print, reamed_d_mm=d_reamed, solid_on_axis=probe(s, (0, -2, zh), (0, 25, zh)),
                bore_y=[round(bore_y0, 4), round(max(f.BoundBox.YMax for f in bore), 4)] if bore else None,
                chamfer=dict(semi_angle_deg=round(abs(math.degrees(cone_.Surface.SemiAngle)), 4),
                             y=[round(cone_.BoundBox.YMin, 4), round(cone_.BoundBox.YMax, 4)],
                             mouth_d_mm=round(cone_.BoundBox.XLength, 4)) if cone_ else None,
                cradle_y_beside_hole=round(entry, 4),
                guide_length_mm=round(entry - bore_y0, 4) if bore else None)
    ok = (d_print is not None and abs(d_print - P.SUPPORT_HOLE_PRINT_D) < 0.011
          and d_reamed is not None and abs(d_reamed - P.SUPPORT_HOLE_D) < 0.011
          and not row_['solid_on_axis'] and cone_ is not None
          and abs(row_['chamfer']['semi_angle_deg'] - 45) < 0.01
          and abs(row_['chamfer']['y'][1] - P.SUPPORT_BACK_Y - chamfer) < 0.005
          and abs(row_['chamfer']['mouth_d_mm'] - (P.SUPPORT_HOLE_PRINT_D + 2 * chamfer)) < 0.011
          and bore and abs(bore_y0 - P.SUPPORT_BACK_Y - chamfer) < 0.005)
    row_['status'] = 'PASS' if ok else 'FAIL'
    tpl_src_ok &= bool(ok)
    tpl_src[code] = row_
    entries.append(entry)
    bores.append(row_['guide_length_mm'] or 0.0)
entry_y = min(entries)                      # the drill leaves the support here (cradle bottom at x = 0)
guide_len = min(bores)                      # the shortest straight run of bore: chamfer end to cradle, at x = 0
size_ok = (P.SUPPORT_HOLE_PRINT_RANGE[0] <= P.SUPPORT_HOLE_PRINT_D <= P.SUPPORT_HOLE_PRINT_RANGE[1]
           and P.SUPPORT_HOLE_PRINT_RANGE[1] < P.DRILL_D[0]
           and P.DRILL_D[0] - P.SCREW_THREAD_D_RANGE[1] >= 0.4)

# Every fixing: the PRINTED support (placed like its link) has its hole on the screw axis and on the rod hole axis.
tpl_rows, tpl_fix_ok = [], True
for row in ROWS:
    for i in range(5):
        x, z = P.DOWEL_X[i], P.HOLE_Z[row]
        lk = support_link('spines', row, i)
        src_code = 'middle-spine' if row == 'middle' else 'end-spine'
        placed = moved(pshape(src_code), doc.getObject(lk).LinkPlacement)
        same_place = all(abs(getattr(shp(lk).BoundBox, k_) - getattr(placed.BoundBox, k_)) < 1e-6
                         for k_ in ('XMin', 'XMax', 'YMin', 'YMax', 'ZMin', 'ZMax'))
        cp, ap = axis_near(placed, r_print, x, z)
        c_s, a_s = axis_near(shp(f'spines_screw_{row}_{i + 1}'), P.SCREW_D / 2, x, z)
        c_r, a_r = axis_near(shp(f'spines_dowel_{i + 1}'), P.ROD_HOLE_D / 2, x, z)
        to_screw, to_rod = off_angle(c_s, a_s, cp, ap), off_angle(c_r, a_r, cp, ap)
        ok = same_place and all(v < 1e-4 for v in (*to_screw, *to_rod))
        tpl_fix_ok &= ok
        tpl_rows.append(dict(row=row, dowel=i + 1, printed_hole_to_screw_axis=to_screw,
                             printed_hole_to_rod_hole=to_rod, printed_placed_like_link=same_place,
                             status='PASS' if ok else 'FAIL'))
# self-test: the same measurement must see a printed hole 0.05 mm off the screw axis
cp_n, ap_n = axis_near(shifted(moved(pshape('end-spine'), doc.getObject('spines_end_bottom_3').LinkPlacement), dx=0.05),
                       r_print, x3, P.HOLE_Z['bottom'])
c_s3, a_s3 = axis_near(shp('spines_screw_bottom_3'), P.SCREW_D / 2, x3, P.HOLE_Z['bottom'])
neg_coax = off_angle(c_s3, a_s3, cp_n, ap_n)
neg_coax_fails = neg_coax[0] > 1e-4

# The template budget: rod-hole axis against support-hole axis, at the counterbore floor (the deepest point the screw
# and the counterbore pilot use; the drill's tilt is levered from the support's cradle to there).
lever = floor_y - entry_y
rod_x_max = P.ROD_OVAL / (4 * math.sin(math.radians(P.LAND_ANGLE)))     # rod centre shift on its lands from ovality


def template_terms(c):
    return [('drill in the support hole it has just reamed: offset + tilt over the bore, levered to the counterbore '
             'floor', 'r', guide_error(c, guide_len, lever)),
            ('drill wander through 22 mm of pine', 'r', P.WANDER_WALL),
            ('rod re-seated on its lands between drilling and screwing (incl. roll)', 'x', P.ROD_RESEAT),
            ('support print size and position (the support is the template: cancels)', 'x', 0.0),
            ('rod Ø21.8-22.2, oval: the drill follows the support\'s hole, not the rod', 'x', 0.0)]


worst_align, rss_align = budget(template_terms(P.SUPPORT_GUIDE_C[1]))
typical_align = budget(template_terms(P.SUPPORT_GUIDE_C[0]))
c_unreamed = P.SUPPORT_HOLE_D + 2 * P.PRINT_ALLOWANCE - P.DRILL_D[0]      # an ordinary printed Ø6.4 hole (AM2), not reamed
neg_unreamed = budget(template_terms(c_unreamed))
# What the joint tolerates (rod-hole axis against support-hole axis). The screw: a straight line through the plug
# (±0.5 off the support hole) inside both holes, with the thinnest drilled hole and the fattest thread. The end cap:
# it still hides the top recess, which the counterbore pilot's play and the print error also move along the rod.
screw_room = (P.DRILL_D[0] - P.SCREW_THREAD_D_RANGE[1]) / 2
lo_, hi_ = 0.0, 2.0
for _ in range(30):
    mid_ = (lo_ + hi_) / 2
    fits_ = all(screw_line_fits(pp, rr, screw_room)[0] for pp in (P.PLUG_CENTRING, -P.PLUG_CENTRING, 0.0)
                for rr in (mid_, -mid_, 0.0))
    lo_, hi_ = (mid_, hi_) if fits_ else (lo_, mid_)
screw_limit = round(lo_, 4)
cap_limit = round(ends['top']['cap_covers_counterbore_by_mm'] - (P.HOLE_D_MAX - P.CB_PILOT_D_MIN) / 2
                  - P.PRINT_SIZE_ERR, 4)
align_limit = min(screw_limit, cap_limit)
screw_rows = {f'plug {pp:+.2f} / rod {rr:+.3f}': screw_line_fits(pp, rr, screw_room)
              for pp in (P.PLUG_CENTRING, -P.PLUG_CENTRING, 0.0) for rr in (worst_align, -worst_align, 0.0)}
bud_ok = (worst_align <= align_limit and all(v[0] for v in screw_rows.values()) and neg_unreamed[0] > align_limit
          and guide_len > 0 and lever > 0)
check('support_hole_printed_template_coaxial_and_sized', tpl_src_ok and size_ok and tpl_fix_ok and neg_coax_fails
      and bud_ok and all(r['agree'] for r in FULL_REF if r['kind'] == 'screw line'),
      **({'full_reference_screw_lines': dict(checked=sum(r['kind'] == 'screw line' for r in FULL_REF),
                                             agree=all(r['agree'] for r in FULL_REF if r['kind'] == 'screw line'))}
         if FULL else {}),
      printed_hole=dict(nominal_d_mm=P.SUPPORT_HOLE_PRINT_D, allowed_nominal_mm=list(P.SUPPORT_HOLE_PRINT_RANGE),
                        smallest_drill_mm=P.DRILL_D[0], reamed_d_mm=P.SUPPORT_HOLE_D,
                        chamfer_mm=f'{chamfer:g} x 45° at the wall face (the bed face in print)',
                        screw_thread_max_mm=P.SCREW_THREAD_D_RANGE[1],
                        screw_clearance_after_reaming_mm=round(P.DRILL_D[0] - P.SCREW_THREAD_D_RANGE[1], 3),
                        sources=tpl_src, size_gate_ok=size_ok,
                        why=f'Ø{P.SUPPORT_HOLE_PRINT_D:g} is under the smallest h9 drill ({P.DRILL_D[0]:.2f}) even if '
                            'the hole prints true, so the brad-point always reams it to its own size; a vertical FDM '
                            'hole prints up to ~0.2 small, which leaves ~0.15 mm of stock a side in solid PETG. The '
                            'reamed hole passes the Ø5 screw freely.'),
      fixings=tpl_rows, fixings_ok=tpl_fix_ok,
      self_test=dict(printed_hole_moved_0_05_mm=neg_coax, expected='FAIL', got='FAIL' if neg_coax_fails else 'PASS'),
      template_budget=dict(
          worst_mm=worst_align, rss_mm=rss_align, typical_worst_mm=typical_align[0], typical_rss_mm=typical_align[1],
          gate_worst_max_mm=align_limit,
          what_the_joint_tolerates=dict(screw_passes_straight_mm=screw_limit, end_cap_hides_top_recess_mm=cap_limit),
          terms=[dict(term=t, axis=a, mm=round(v, 4)) for t, a, v in template_terms(P.SUPPORT_GUIDE_C[1])],
          measured=dict(support_bore_length_mm=round(guide_len, 4), drill_leaves_support_y=round(entry_y, 4),
                        counterbore_floor_y=round(floor_y, 4), lever_mm=round(lever, 4)),
          guide_clearance_mm=dict(typical=P.SUPPORT_GUIDE_C[0], worst=P.SUPPORT_GUIDE_C[1],
                                  basis='design values, not measured: each support guides one hole, once, in the pass '
                                        'that reams it (no wear); worst = any drilled Ø6 hole (Ø6.2) on the smallest '
                                        'drill (5.97)'),
          negative_unreamed=dict(case=f'support hole printed Ø{P.SUPPORT_HOLE_D + 2 * P.PRINT_ALLOWANCE:g} (AM2) and '
                                      'not reamed', guide_clearance_mm=round(c_unreamed, 3), worst_mm=neg_unreamed[0],
                                 expected='FAIL', got='FAIL' if neg_unreamed[0] > align_limit else 'PASS'),
          straight_screw_passes={k: dict(fits=v[0], slope=v[1]) for k, v in screw_rows.items()},
          ok=bud_ok),
      gate=f'each printed support: one Ø{P.SUPPORT_HOLE_PRINT_D:g} round bore through (nothing solid on the screw axis), '
           f'the {chamfer:g} x 45° chamfer at the wall face, Ø{P.SUPPORT_HOLE_D:g} once reamed; the nominal inside '
           f'{P.SUPPORT_HOLE_PRINT_RANGE[0]:g}..{P.SUPPORT_HOLE_PRINT_RANGE[1]:g}, under the smallest drill, and the '
           'reamed hole >= 0.4 over the fattest thread. All 15 fixings: the printed hole, placed like its support, is '
           'on the screw axis and on the rod hole axis (offset and angle < 1e-4); a hole moved 0.05 must fail. The '
           'template budget (worst case) stays inside what the joint tolerates; an unreamed printed hole must fail it. '
           'It feeds pan_head_seats_in_recess.',
      method='The rod is drilled through each support\'s own printed hole, so the support\'s print errors cancel. What '
             'remains is the drill\'s play in that short bore (offset plus tilt, levered from the cradle to the '
             'counterbore floor), wander through the pine and the rod re-seating. Values: design values in params.py; '
             'geometry measured on the CAD. On the bench the supports are taped to their rod and the drill is kept '
             'square to each support\'s back (README, option A).')


# ======================================================================== pan head in the recess
# The pan head does not centre itself. Its line through the plug, the support hole and the rod hole depends on the
# plug's offset from the support hole (step 3), the rod hole's offset (the alignment budget's worst case, whatever the
# hole widths), the thread's room in each Ø6 hole and the plain neck; the recess sits off the rod hole by up to the
# counterbore pilot's play. Every offset is worst-cased in one plane, as straight lines through the plug centre solved
# by small linear programs. The BUILT screw is then put on the largest-tilt line and lowered along it to its first
# contact. At the template budget's worst case the worst corner no longer keeps the head off the wall: the head is aimed,
# and the check states how much pine it may shave and the alignment up to which it clears.
from scipy.optimize import linprog  # noqa: E402

rod_m, x3m, zh_m = shp('spines_dowel_3'), P.DOWEL_X[2], P.HOLE_Z['middle']
recess_r = max(r for r, c, a in cyl_faces(rod_m, (0, 1, 0)) if abs(c.x - x3m) < 0.01 and abs(c.z - zh_m) < 0.01)
beside = probe(rod_m, (x3m, -5, zh_m + 4.0), (x3m, 40, zh_m + 4.0))     # along the rod: inside the recess, beside the hole
rod_back_y, floor_y_m = beside[0]
crown_y_m = probe(rod_m, (x3m, -5, zh_m + recess_r + 1), (x3m, 40, zh_m + recess_r + 1))[0][1]
sup_y = (0.0, entry_y)
plug_mid = -P.PLUG_L / 2
hole_range = (P.DRILL_D[0], P.HOLE_D_MAX)        # each drilled hole on its own (design values; not measured)
BIG = 400.0
# The screw as built: its head (above the floor) and its thread (below the thread top). The 9 mm plain neck between
# them is left out, so its unpublished diameter never limits the tilt.
scr_built = shp(REF['screw'])
head_built = scr_built.common(Part.makeBox(BIG, 20, BIG, V(-BIG / 2, floor_y_m, -BIG / 2)))
thread_built = scr_built.common(Part.makeBox(BIG, BIG, BIG, V(-BIG / 2, floor_y_m - P.SCREW_NECK_L - BIG, -BIG / 2)))
built_head_d = round(head_built.optimalBoundingBox().XLength, 4)
built_head_k = round(head_built.optimalBoundingBox().YLength, 4)
built_thread_d = round(thread_built.optimalBoundingBox().XLength, 4)
probe_head_d = max(built_head_d, P.SCREW_HEAD_D_USE)     # the sorting limit, or the built head if that is larger
dot_built = shp(REF['dot'])
e_max = ((P.HOLE_D_MAX - P.CB_PILOT_D_MIN) / 2 + worst_align + rod_x_max + P.PRINT_POS_ERR)
DOT_GRIP_MIN = 0.3              # mm of recess wall each crush rib should reach (design target, untested; reported)


def scaled(shape, d_from, d_to):
    m = A.Matrix()
    m.scale(d_to / d_from, 1, d_to / d_from)
    return shape.transformGeometry(m)


def solve_line(d_rod, d_sup, thread, recess_d, head_d, floor_y, pilot_min, mode, rb, fixed=None):
    """Linear program over z = (slope k, plug p, rod-hole offset r, recess offset c, margin m); the screw axis is
    x(y) = p + k (y - mid-plug) in the support-hole frame. mode 'fit': one corner fixed=(p, r, c), maximise the radial
    gap m between the head and the recess wall from the floor up to the crown (the neck taken as thick as the thread).
    mode 'tilt': maximise k with the head inside the recess, over every allowed p, r, c (neck free). mode 'reach':
    maximise x(crown) - r with no recess at all (neck free). rb bounds the rod-hole offset. Returns (k, p, r, c, m) or
    None."""
    rows, rhs = [], []

    def band(y, cr, cc, lim, cm=0.0):          # |x(y) - cr r - cc c| + cm m <= lim
        a = [y - plug_mid, 1.0, -cr, -cc]
        rows.extend([a + [cm], [-v for v in a] + [cm]])
        rhs.extend([lim, lim])
    for y in sup_y:
        band(y, 0, 0, (d_sup - thread) / 2)
    for y in (rod_back_y, floor_y - P.SCREW_NECK_L) + ((floor_y,) if mode == 'fit' else ()):
        band(y, 1, 0, (d_rod - thread) / 2)
    if mode != 'reach':
        for y in (floor_y, crown_y_m):
            band(y, 1, 1, (recess_d - head_d) / 2, 1.0)
    cb = (d_rod - pilot_min) / 2
    free = [(-P.PLUG_CENTRING, P.PLUG_CENTRING), (-rb, rb), (-cb, cb)]
    bounds = [(None, None)] + ([(v, v) for v in fixed] if fixed else free) + [(None, None) if mode == 'fit' else (0, 0)]
    obj = dict(fit=[0, 0, 0, 0, -1], tilt=[-1, 0, 0, 0, 0], reach=[-(crown_y_m - plug_mid), -1, 1, 0, 0])[mode]
    res = linprog(obj, A_ub=rows, b_ub=rhs, bounds=bounds, method='highs')
    return tuple(float(v) for v in res.x) if res.status == 0 else None


def rule(recess_d, floor_y, pilot_min, head_d, rb):
    """Worst fit corner and largest tilt for one recess and one head limit, over both hole widths and threads, with the
    rod-hole offset up to rb."""
    fit, tilt = None, None
    for d_rod, d_sup, thread in itertools.product(hole_range, hole_range, P.SCREW_THREAD_D_RANGE):
        cb = (d_rod - pilot_min) / 2
        for corner in itertools.product((P.PLUG_CENTRING, -P.PLUG_CENTRING, 0.0), (rb, -rb, 0.0), (cb, -cb, 0.0)):
            sol = solve_line(d_rod, d_sup, thread, recess_d, head_d, floor_y, pilot_min, 'fit', rb, corner)
            m = sol[4] if sol else -math.inf
            if fit is None or m < fit['margin_mm']:
                fit = dict(margin_mm=round(m, 4), line=sol, d_rod=d_rod, d_sup=d_sup, thread=thread)
        sol = solve_line(d_rod, d_sup, thread, recess_d, head_d, floor_y, pilot_min, 'tilt', rb)
        if sol and (tilt is None or sol[0] > tilt['line'][0]):
            tilt = dict(line=sol, d_rod=d_rod, d_sup=d_sup, thread=thread)
    if tilt:
        tilt['tilt_deg'] = round(math.degrees(math.atan(tilt['line'][0])), 3)
    return fit, tilt


def rod_piece(d_rod, r, c, recess_d, floor_y, axis_x):
    """The rod around one fixing in the support-hole frame: rod axis at axis_x, hole at r, recess at r + c."""
    blank = Part.makeCylinder(P.DOWEL_R, 60, V(axis_x, P.AXIS_Y, -30), V(0, 0, 1))
    return blank.cut(Part.makeCylinder(d_rod / 2, 40, V(r, -5, 0), V(0, 1, 0)).fuse(
        Part.makeCylinder(recess_d / 2, 20, V(r + c, floor_y, 0), V(0, 1, 0))))


def seat(case, head_d, recess_d, floor_y, axis_side):
    """Put the built screw (head scaled to head_d, thread to the case's) on the solved line, the rod axis e_max off the
    recess centre on axis_side, and lower the screw along its line to its first contact. Facts of that position."""
    if not case or not case.get('line'):
        return dict(seated=False, ok=False, reason='no straight line keeps the head inside the recess')
    k, p, r, c, _ = case['line']
    v = r + c
    axis_x = v - axis_side * e_max
    rod = rod_piece(case['d_rod'], r, c, recess_d, floor_y, axis_x)
    head, thr = scaled(head_built, built_head_d, head_d), scaled(thread_built, built_thread_d, case['thread'])
    rot = A.Rotation(V(0, 0, 1), -math.degrees(math.atan(k)))

    def placed(shape, yb):
        s_ = shape.copy()
        s_.Placement = A.Placement(V(p + k * (yb - plug_mid), yb - floor_y_m, 0), rot, V(0, floor_y_m, 0))
        return s_

    def hits(yb):                               # the head's descent; the thread is checked where it ends up
        return overlap(placed(head, yb), rod) > EPS_VOL
    lo, hi = floor_y - 0.5, crown_y_m + 1.0
    if hits(hi) or not hits(lo):
        return dict(seated=False, ok=False, reason='no clean descent')
    for _ in range(16):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if hits(mid) else (lo, mid)
    h = placed(head, hi)
    hb = h.optimalBoundingBox()
    above_floor = rod.common(Part.makeBox(BIG, BIG, BIG, V(-BIG / 2, floor_y + 0.05, -BIG / 2)))
    rim = []
    for ang in range(0, 360, 30):
        px, pz = v + (recess_d / 2 + 0.05) * math.cos(math.radians(ang)), (recess_d / 2 + 0.05) * math.sin(math.radians(ang))
        rim.append(probe(rod, (px, -5, pz), (px, 45, pz))[-1][1])
    dot = dot_built.copy()
    dot.translate(V(v, hb.YMax - dot_built.optimalBoundingBox().YMin, 0))
    grip = sorted(round(sol_.optimalBoundingBox().YLength, 3) for sol_ in dot.common(rod).Solids)
    crown = []
    for side in (1, -1):
        ex = v + side * (P.DOT_D / 2 - 0.05)
        crown.append(round(probe(dot, (ex, 20, 0), (ex, 45, 0))[-1][1]
                           - (P.AXIS_Y + math.sqrt(P.DOWEL_R ** 2 - (ex - axis_x) ** 2)), 3))
    smallest_rod = Part.makeCylinder(30, 60, V(axis_x, P.AXIS_Y, -30), V(0, 0, 1)).cut(
        Part.makeCylinder(P.ROD_D_RANGE[0] / 2, 60, V(axis_x, P.AXIS_Y, -30), V(0, 0, 1)))
    out = dict(seated=True, tilt_deg=round(math.degrees(math.atan(k)), 3), recess_to_rod_axis_mm=round(v - axis_x, 4),
               first_contact_on_floor=hb.YMin - floor_y < 0.01, head_lowest_y=round(hb.YMin, 4),
               head_to_wall_mm=round(dist(h, above_floor), 4), head_top_y=round(hb.YMax, 4),
               thread_in_hole_mm3=round(overlap(placed(thr, hi), rod), 5),
               head_rise_over_nominal_mm=round(hb.YMax - (floor_y + built_head_k), 4),
               lowest_rim_y=round(min(rim), 4), head_below_lowest_rim_mm=round(min(rim) - hb.YMax, 4),
               dot_rib_grip_mm=grip, dot_crown_edges_proud_mm=crown,
               head_inside_smallest_rod_by_mm=round(dist(h, smallest_rod), 4),
               head_to_cap_bore_mm=round(dist(h, smallest_rod) + P.CUFF_BORE_D / 2 - P.ROD_D_RANGE[0] / 2, 4))
    out['dot_grip_target_met'] = len(grip) == 3 and min(grip) >= DOT_GRIP_MIN
    out['ok'] = (out['first_contact_on_floor'] and out['head_to_wall_mm'] > 0 and out['head_below_lowest_rim_mm'] > 0
                 and out['thread_in_hole_mm3'] <= EPS_VOL
                 and len(grip) == 3 and min(grip) > 0 and out['head_inside_smallest_rod_by_mm'] > 0)
    return out


design_fit, design_tilt = rule(2 * recess_r, floor_y_m, P.CB_PILOT_D_MIN, probe_head_d, worst_align)
seats = {f'largest tilt, rod axis {"-" if side > 0 else "+"}': seat(design_tilt, probe_head_d, 2 * recess_r, floor_y_m,
                                                                    side) for side in (1, -1)}
# The alignment up to which some straight line still keeps a sorted head off the wall in every corner.
lo_, hi_ = 0.0, worst_align
for _ in range(14):
    mid_ = (lo_ + hi_) / 2
    lo_, hi_ = (mid_, hi_) if rule(2 * recess_r, floor_y_m, P.CB_PILOT_D_MIN, probe_head_d, mid_)[0]['margin_mm'] >= 0 \
        else (lo_, mid_)
r_clear = round(lo_, 3)
shave = round(max(0.0, -design_fit['margin_mm']), 3)
# Negative variants: none keeps the head off the wall in every corner even with the rod hole exactly on the support
# hole, so no drilling accuracy could save them.
negatives = {'v3 Ø10 x 5 recess (DIN 373 10 x 5.5), heads sorted to <= 9.9': rule(10.0, crown_y_m - 5.0, 5.45, 9.9, 0.0)[0],
             'design recess, unsorted heads up to the ETA 10.5': rule(2 * recess_r, floor_y_m, P.CB_PILOT_D_MIN,
                                                                      P.SCREW_HEAD_D_SPEC[1], 0.0)[0],
             'built head enlarged to Ø12': rule(2 * recess_r, floor_y_m, P.CB_PILOT_D_MIN, 12.0, 0.0)[0]}
design_at_zero = rule(2 * recess_r, floor_y_m, P.CB_PILOT_D_MIN, probe_head_d, 0.0)[0]
centred = (0.0, 0.0, 0.0, 0.0, 0.0)
neg_seat_12 = seat(dict(line=centred, d_rod=P.HOLE_D_MAX, thread=P.SCREW_D), 12.0, 2 * recess_r, floor_y_m, 1)
unaimed = max(z[0] * (crown_y_m - plug_mid) + z[1] - z[2]
              for z in (solve_line(d_rod, d_sup, P.SCREW_THREAD_D_RANGE[0], 0, 0, floor_y_m, P.CB_PILOT_D_MIN, 'reach',
                                   worst_align)
                        for d_rod, d_sup in itertools.product(hole_range, hole_range)))
unaimed_miss = unaimed + (P.HOLE_D_MAX - P.CB_PILOT_D_MIN) / 2 + probe_head_d / 2 - recess_r
bearing = {f'head Ø{dh:g} on a Ø{hd:g} hole': round(math.pi / 4 * (dh ** 2 - hd ** 2), 1)
           for dh, hd in ((P.SCREW_HEAD_D, P.ROD_HOLE_D), (P.SCREW_HEAD_D_SPEC[0], P.HOLE_D_MAX),
                          (P.SCREW_HEAD_D_USE, P.DRILL_D[0]))}
landed = [v_ for v_ in seats.values() if v_.get('seated')]
worst_seat = dict(head_below_lowest_rim_mm=min(v_['head_below_lowest_rim_mm'] for v_ in landed),
                  head_rise_over_nominal_mm=max(v_['head_rise_over_nominal_mm'] for v_ in landed),
                  dot_rib_grip_min_mm=min(min(v_['dot_rib_grip_mm'], default=0.0) for v_ in landed),
                  dot_grip_target_mm=DOT_GRIP_MIN,
                  dot_grip_target_met=all(v_['dot_grip_target_met'] for v_ in landed),
                  dot_crown_edge_proud_max_mm=max(max(v_['dot_crown_edges_proud_mm']) for v_ in landed),
                  dot_crown_edge_recessed_max_mm=-min(min(v_['dot_crown_edges_proud_mm']) for v_ in landed),
                  head_inside_smallest_rod_min_mm=min(v_['head_inside_smallest_rod_by_mm'] for v_ in landed),
                  head_to_cap_bore_min_mm=min(v_['head_to_cap_bore_mm'] for v_ in landed)) if landed else {}
# Along the rod the cap's cover over the recess loses the pilot play, the rod-hole offset and the cap's print error.
cap_cover_worst = ends['top']['cap_covers_counterbore_by_mm'] - (P.HOLE_D_MAX - P.CB_PILOT_D_MIN) / 2 - worst_align \
    - P.PRINT_SIZE_ERR
worst_seat['cap_covers_recess_mm'] = round(cap_cover_worst, 4)
design_tilt = design_tilt or dict(line=None, d_rod=0, d_sup=0, thread=0)
aim_gap = (2 * recess_r - probe_head_d) / 2
head_ok = (cap_cover_worst > 0 and r_clear > 0 and design_at_zero['margin_mm'] > 0
           and aim_gap >= P.HEAD_AIM_GAP_MIN - 1e-9
           and all(v_['ok'] for v_ in seats.values()) and all(n['margin_mm'] < 0 for n in negatives.values())
           and not neg_seat_12['ok'] and abs(2 * recess_r - P.CB_D) < 1e-6 and built_head_d <= P.SCREW_HEAD_D_USE)


def line_facts(case):
    if not case.get('line'):
        return dict(line=None)
    k, p, r, c, m = case['line']
    return dict(slope=round(k, 5), tilt_deg=round(math.degrees(math.atan(k)), 3), plug_mm=round(p, 4),
                rod_hole_mm=round(r, 4), recess_mm=round(c, 4), hole_rod_mm=round(case['d_rod'], 4),
                hole_support_mm=round(case['d_sup'], 4), thread_mm=case['thread'])


check('pan_head_seats_in_recess', head_ok,
      recess=dict(diameter_mm=round(2 * recess_r, 4), floor_y=floor_y_m, crown_y=crown_y_m, rod_back_y=rod_back_y,
                  pilot_d_min_mm=P.CB_PILOT_D_MIN, offset_from_hole_max_mm=round((P.HOLE_D_MAX - P.CB_PILOT_D_MIN) / 2, 4),
                  centre_to_rod_axis_max_mm=round(e_max, 4)),
      screw=dict(built_head_d_mm=built_head_d, built_head_k_mm=built_head_k, built_thread_d_mm=built_thread_d,
                 probe_head_d_mm=probe_head_d, head_d_spec_mm=list(P.SCREW_HEAD_D_SPEC),
                 head_d_sorted_max_mm=P.SCREW_HEAD_D_USE, thread_d_mm=list(P.SCREW_THREAD_D_RANGE),
                 plain_neck_mm=P.SCREW_NECK_L),
      tolerances=dict(plug_to_support_hole_mm=P.PLUG_CENTRING, hole_d_mm=[round(h, 4) for h in hole_range],
                      rod_hole_offset_mm=worst_align, plug_pivot_y=plug_mid, support_bore_y=list(sup_y),
                      recess_to_rod_axis='pilot play + rod-hole offset + rod seating (ovality) + print position'),
      fit=dict(alignment_worst_mm=worst_align, worst_margin_mm=design_fit['margin_mm'], worst_corner=line_facts(design_fit),
               aimed_head_may_shave_mm=shave, head_clear_up_to_alignment_mm=r_clear,
               margin_with_rod_hole_on_support_hole_mm=design_at_zero['margin_mm'], centred_gap_mm=round(aim_gap, 4),
               meaning=f'Drilled through the support\'s own hole, the rod hole may sit up to {worst_align:.2f} mm off it. '
                       f'Up to {r_clear:.2f} mm some straight line keeps a sorted head off the Ø{2 * recess_r:g} wall in '
                       'every corner. Beyond that, in the worst stacked corner (plug, rod-hole offset, pilot play, '
                       f'tightest support hole and fattest thread all one way), the aimed head overlaps the wall by up to '
                       f'{shave:.2f} mm and shaves that much pine off one side as it goes down; inside the rim the wall '
                       'only pushes it sideways. The recess and the head are not changed; the head is aimed as before.'),
      largest_tilt=dict(line_facts(design_tilt)),
      seated=seats, worst_seated=worst_seat,
      negative=dict(rules={k_: dict(margin_with_rod_hole_on_support_hole_mm=v_['margin_mm'], fails=v_['margin_mm'] < 0)
                           for k_, v_ in negatives.items()},
                    built_head_ø12_centred=dict(seated=neg_seat_12.get('seated'),
                                                first_contact_on_floor=neg_seat_12.get('first_contact_on_floor'),
                                                fails=not neg_seat_12['ok'])),
      unaimed=dict(axis_reach_at_crown_mm=round(unaimed, 4), head_miss_beyond_rim_mm=round(unaimed_miss, 4),
                   meaning='left to itself (driver leaning, neck free, thinnest thread, largest holes), a sorted head '
                           'can arrive this far outside the rim, onto the crown. So the install step centres the head '
                           'over the recess by eye before the last turns; inside the rim the wall guides it.'),
      bearing_area_mm2=bearing,
      unverified='As landed: the head first touches the floor with one edge. Whether tightening then pulls it flat, by '
                 'crushing pine under that edge, bending the screw or moving the plug, is not modelled or tested; nor is '
                 'the shave in the worst corner.',
      gate=f'design: with the rod hole on the support hole, some straight screw line keeps a sorted head off the recess '
           f'wall from the crown to the floor in every corner (plug ±{P.PLUG_CENTRING}, each hole {hole_range[0]:.2f} or '
           f'{hole_range[1]:.2f}, recess ±(rod hole - pilot)/2, thread {P.SCREW_THREAD_D_RANGE[0]}/'
           f'{P.SCREW_THREAD_D_RANGE[1]}, neck as thick as the thread), so r_clear > 0, and a centred sorted head shows '
           f'>= {P.HEAD_AIM_GAP_MIN} mm all round. Reported, not gated: the worst-corner shave at the budget\'s worst '
           'alignment. seated: the BUILT screw (head scaled up to the sorting limit if the built head is smaller, '
           'thread to the corner) on the largest-tilt line at the budget\'s worst alignment, with the recess its largest '
           'distance off the rod axis to either side, lowered along its line: its first contact is the floor, not the '
           'wall; its top stays under the lowest rim; the built dot seated on it reaches the wall with all three ribs '
           f'(the {DOT_GRIP_MIN} mm per rib design target is reported, not gated: at the worst alignment the shortest '
           f'rib may reach less); the head stays inside the smallest accepted rod (Ø{P.ROD_D_RANGE[0]:g}), and the '
           'end cap still covers the recess. Negative variants must fail even with the rod hole on the support hole: '
           'the v3 Ø10 x 5 recess with heads sorted to 9.9, unsorted 10.5 heads, and the built head enlarged to Ø12 '
           '(also on the CAD).')

# ======================================================================== overall + live spreadsheet
spines_all = Part.makeCompound([shp(r['name']) for r in ASM['spines']])
bbs = spines_all.optimalBoundingBox()
check('overall_dimensions', abs(bbs.XLength - P.FINISHED_WIDTH) < 0.05
      and abs(bbs.ZLength - (P.OVERALL_Z[1] - P.OVERALL_Z[0])) < 0.05,
      width_mm=round(bbs.XLength, 3), height_mm=round(bbs.ZLength, 3), depth_from_wall_mm=round(bbs.YMax, 3),
      note=f'Finished width 387 mm at 90 mm pitch (360 + Ø{P.CUFF_D:g} caps).')


INSTANCES = [r['name'] for key in ASM for r in ASM[key]]


def expected(alias, name, dv):
    """Expected (dXmin, dXmax, dZmin, dZmax) of one assembly instance when a live parameter changes by dv."""
    tok = name.split('_')
    k = int(tok[-1]) - 1 if tok[-1].isdigit() else None
    row = next((r for r in ROWS if r in tok), None)
    tool = tok[0] in ('drill', 'cbore')          # the tool assemblies sit on dowel 3, middle row
    if alias == 'FirstDowelX':
        return (dv, dv, 0, 0)                    # the whole layout follows the first axis
    if alias == 'Pitch':
        if k is not None:
            return (k * dv, k * dv, 0, 0)
        return (2 * dv, 2 * dv, 0, 0) if tool else (0, 0, 0, 0)
    if alias == 'MiddleZ':
        return (0, 0, dv, dv) if row == 'middle' or tool or 'dot' in tok else (0, 0, 0, 0)
    if alias == 'TopLedgeInner':
        return (0, 0, dv, dv) if row == 'top' else (0, 0, 0, 0)
    if alias == 'DowelLength':                 # only the rod: the top float takes the length
        return (0, 0, 0, dv) if 'dowel' in tok else (0, 0, 0, 0)
    if alias == 'CuffHeight':
        if 'cuff' in tok:
            return (0, 0, -dv, 0) if row == 'top' else (0, 0, 0, dv)
        return (0, 0, 0, 0)
    raise KeyError(alias)


def bbox4(name):
    b_ = doc.getObject(name).Shape.BoundBox
    return (b_.XMin, b_.XMax, b_.ZMin, b_.ZMax)


TESTS = [('Pitch', 90, 91), ('MiddleZ', 750, 751), ('TopLedgeInner', 1505, 1506), ('DowelLength', 1500, 1502),
         ('CuffHeight', 33, 35), ('FirstDowelX', 20, 25)]
HOLE_DELTA = {'MiddleZ': {'middle': 1, 'top': 0}, 'TopLedgeInner': {'middle': 0, 'top': 1}}
sheet = doc.getObject('Parameters')
edit_rows, edit_ok = {}, True
for alias, v0, v1 in TESTS:
    cell = sheet.getCellFromAlias(alias)
    dv = v1 - v0
    before = {n: bbox4(n) for n in INSTANCES}
    holes0 = {r: rod_hole_z(P.HOLE_Z[r]) for r in ('middle', 'top')}
    sheet.set(cell, f'={v1} mm')
    doc.recompute()
    after = {n: bbox4(n) for n in INSTANCES}
    holes1 = {r: rod_hole_z(P.HOLE_Z[r] + HOLE_DELTA.get(alias, {}).get(r, 0)) for r in ('middle', 'top')}
    valid = not [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    sheet.set(cell, f'={v0} mm')
    doc.recompute()
    restored = {n: bbox4(n) for n in INSTANCES}
    misses, moved_count = [], 0
    for n in INSTANCES:
        exp = expected(alias, n, dv)
        got = tuple(round(a_ - b_, 4) for a_, b_ in zip(after[n], before[n]))
        moved_count += any(abs(e) > 0 for e in exp)
        if any(abs(g - e) > 1e-3 for g, e in zip(got, exp)):
            misses.append(dict(instance=n, expected=exp, got=got))
    hole_moves = {r: round(holes1[r] - holes0[r], 4) for r in holes0}
    misses += [dict(instance=f'dowel hole {r}', expected=HOLE_DELTA.get(alias, {}).get(r, 0), got=d_)
               for r, d_ in hole_moves.items() if abs(d_ - HOLE_DELTA.get(alias, {}).get(r, 0)) > 1e-3]
    unrestored = [n for n in INSTANCES if any(abs(a_ - b_) > 1e-6 for a_, b_ in zip(restored[n], before[n]))]
    ok = not misses and not unrestored and valid
    edit_ok &= ok
    edit_rows[alias] = dict(edit=f'{v0} -> {v1} -> {v0}', instances_measured=len(INSTANCES),
                            instances_expected_to_move=moved_count, dowel_hole_moves=hole_moves, misses=misses[:10],
                            miss_count=len(misses), not_restored=unrestored[:10], recompute_clean=valid,
                            status='PASS' if ok else 'FAIL')
check('spreadsheet_live_parameters_rebuild_everything_claimed', edit_ok, edits=edit_rows,
      live=model['spreadsheet']['live'], script_driven=model['spreadsheet']['script_driven'],
      note='Each live parameter is changed; every assembly instance (wall and tools: x/z extents) and the dowel '
           'holes are measured against the expected shift (zero where independent); the value is restored and every '
           'instance re-measured. Script-driven values are documentation only (change params.py and rebuild).')

# ======================================================================== installation error, exercised
def install_case(i, L, e_top, e_mid, ledge_shift=0.0):
    """Plain rod of length L on the bottom ledge; top support with its cap moved e_top, middle support moved e_mid
    (plugs and tape stay put). The rod is drilled through each moved support's own hole, so the rod hole is on that
    support's hole axis (no hole is cut into the plain rod)."""
    x = P.DOWEL_X[i]
    rod = Part.makeCylinder(P.DOWEL_R, L, V(x, P.AXIS_Y, 0), V(0, 0, 1))
    out, ok = {}, True
    for row, e in (('top', e_top + ledge_shift), ('middle', e_mid)):
        mv = A.Placement(V(0, 0, e), ROT0)
        sup = moved(shp(support_link('spines', row, i)), mv)
        cap = moved(shp(f'spines_cuff_top_{i + 1}'), mv) if row == 'top' else None
        hit = overlap(rod, sup) + (overlap(rod, cap) if cap else 0.0)
        hc, ha = axis_near(sup, P.SUPPORT_HOLE_D / 2, x, P.HOLE_Z[row] + e)
        r_ = dict(shift_mm=e, rod_vs_support_and_cap_mm3=round(hit, 4), support_hole_z=round(hc.z, 4),
                  support_hole_moved_with_support=abs(hc.z - (P.HOLE_Z[row] + e)) < 1e-4)
        good = hit <= EPS_VOL and r_['support_hole_moved_with_support']
        if row == 'top':
            ledge = probe(sup, (x, 15, L - 15), (x, 15, L + 30))[0][0]
            end_d = L - hc.z
            cb_far = hc.z - P.CB_D / 2
            r_.update(top_float_mm=round(ledge - L, 4), drilled_hole_to_end_grain_mm=round(end_d, 4),
                      cap_covers_counterbore_by_mm=round(cb_far - cap.BoundBox.ZMin, 4))
            good &= ledge - L > 0.5 - 1e-6 and end_d >= P.END_MIN_EDGE - 1e-6 and cb_far - cap.BoundBox.ZMin >= 1.0
        r_['status'] = 'PASS' if good else 'FAIL'
        out[row] = r_
        ok &= good
    return ok, out


inst_rows, inst_ok = {}, True
for i in (0, 2, 4):
    for L in (P.ROD_MIN, P.ROD_NOMINAL, P.ROD_MAX):
        for e_top in (-P.TOP_PLACEMENT_TOL, 0.0, P.TOP_PLACEMENT_TOL):
            for e_mid in (-P.TOP_PLACEMENT_TOL, P.TOP_PLACEMENT_TOL):
                if i != 2 and e_top == 0.0:
                    continue
                ok, row = install_case(i, L, e_top, e_mid)
                inst_ok &= ok
                inst_rows[f'rod {i + 1} / L {L:g} / top {e_top:+g} / middle {e_mid:+g}'] = row
# negative self-test: the v3.0 zero-float top support (ledge on the rod end) with the same -2 mm placement error
neg_ok, neg_row = install_case(2, P.ROD_NOMINAL, -P.TOP_PLACEMENT_TOL, 0.0, ledge_shift=-P.TOP_FLOAT)
neg_fails = not neg_ok
check('installation_error_top_and_middle_supports', inst_ok and neg_fails, cases=len(inst_rows), rows=inst_rows,
      negative_zero_float=dict(expected='FAIL', got='PASS' if neg_ok else 'FAIL', row=neg_row),
      tolerance=dict(rod_length_mm=[P.ROD_MIN, P.ROD_MAX], support_placement_mm=P.TOP_PLACEMENT_TOL,
                     float_range_mm=list(P.FLOAT_RANGE), nominal_float_mm=P.TOP_FLOAT,
                     min_end_grain_mm=P.END_MIN_EDGE),
      method='The rod (1498/1500/1502) stands on the bottom ledge. The top support with its cap, and the middle '
             'support, are moved independently by ±2 mm, as a wall-marking and drilling error would place them; plugs '
             'and tape are not moved. The rod is drilled through each moved support\'s own hole (the template), so '
             'the rod hole is on the moved support\'s hole axis (no hole is cut into the plain test rod). Gate: no '
             'rod/ledge or rod/cap interference (float > 0.5 mm), the support hole moved with its support, the drilled '
             'top hole >= 12 mm from the end grain and covered by the cap. The zero-float variant (ledge on the '
             'nominal rod end) must FAIL with the same -2 mm error.')

result = dict(status='PASS' if not FAILS else 'FAIL', failed=FAILS,
              scope='Digital geometry checks only. Unprinted, untested, no load rating.',
              freecad_version=A.Version()[:3], seconds=round(time.time() - T0, 1), checks=RESULTS,
              unverified=['Printed tolerances and fits', 'Plug hold in the actual wall (weak plaster)',
                          'SPAX pan head: delivered head diameters (sort to <= 10.0) and thread; whether a '
                          'centred head enters cleanly and the recess cut by the loosely piloted 11 x 5 is round',
                          'Head seating and crush in pine; clamp force; how far the screw squashes the tape (rod '
                          f'gap {P.ROD_GAP_RANGE[0]:g}..{P.ROD_GAP_RANGE[1]:g} assumed) and its creep in the clamped joint',
                          'Cap flexure preload, feel, creep and fatigue',
                          'Cap printed closed end down: the visible end face is the first layer (bed finish; elephant '
                          f'foot under the {P.CUFF_EDGE_RUNOUT:.2f} mm 45° run-out of its edge round)',
                          'Pine splitting at 16 mm end distance', 'Marking and masonry-drill error on a real wall',
                          'Support as drill template: the printed hole\'s as-printed size, the drill\'s clearance and '
                          'tilt in the reamed bore (design values), drill wander through the pine, and how rod and '
                          'support are held while drilling',
                          'Pan head: the shave in the worst stacked corner (the head is aimed)'])
result['retired'] = dict(
    reason='The maintainer\'s decision, 2026-10-28: no drilling jig. The supports\' screw holes are printed, and the rod is drilled '
           'through them on the bench (the support is the template). jig-6 / jig-6-m3 are no longer built; their checks '
           'last ran at 8184504.',
    checks={'jig_clamps_on_support_datums_all_positions': 'jig only',
            'jig_clamp_preload_positive_all_tolerances': 'jig only',
            'jig_goes_on_with_rod_in_place_xy_sweep': 'jig only',
            'jig_6_m3_clamp_variant': 'jig only',
            'jig_match_drill_wall_and_counterbore_stops': 'the counterbore part is counterbore_recess_depth_and_pilot',
            'jig_alignment_error_budget_per_position': 'replaced by the template budget in '
                                                       'support_hole_printed_template_coaxial_and_sized'})
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(ROOT / 'cad/checks.json', records.write(ROOT / 'cad/checks.json', result, ok=not FAILS, commit=not FULL, default=str)))
print(json.dumps(dict(status=result['status'], failed=FAILS, seconds=result['seconds'])))
sys.exit(1 if FAILS else 0)

"""Reopen and audit the saved accessory model and actual print meshes.

Assertions remain executable under every run. checks.json is written even on
failure and never reports PASS for a failed or skipped requirement.

--full also runs the exhaustive references the default replaces with exact
continuous checks (the 101 half-millimetre front-entry positions), and fails if
they disagree.
"""
import itertools
import hashlib
import json
import math
import subprocess
import sys
import time
import traceback
from pathlib import Path
T0 = time.time()
FULL = '--full' in sys.argv[1:]

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as A
import Part
import Mesh
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nut_pocket as NP  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/accessories'
V = A.Vector
EPS = 1e-5
results = {}
manifest = json.loads((CAD / 'manifest.json').read_text())
assert manifest['build_source_sha256'] == hashlib.sha256((ROOT / 'scripts/accessories.py').read_bytes()).hexdigest(), 'Stale build: run accessories.py first'
SHARED = manifest['shared_constants']   # from scripts/params.py, shared with the frame
assert SHARED['params_sha256'] == hashlib.sha256((ROOT / 'scripts/params.py').read_bytes()).hexdigest(), 'Stale build: params.py changed, run accessories.py first'
assert manifest['nut_pocket']['sha256'] == hashlib.sha256((ROOT / 'scripts/nut_pocket.py').read_bytes()).hexdigest(), 'Stale build: nut_pocket.py changed, run accessories.py first'
RODS_X = [k * SHARED['pitch'] for k in (-2, -1, 0, 1, 2)]
doc = A.openDocument(str(CAD / 'accessories.FCStd'))
doc.recompute()
parts = {code: doc.getObject(rec['object']).Shape for code, rec in manifest['parts'].items()}
metal = {code: doc.getObject(rec['object']).Shape for code, rec in manifest['hardware'].items()}
refs = manifest['references']
ATT = manifest['attachment']
SETBACK = ATT['setback_mm']
HOOKS = ('hook-j', 'hook-j-deep')      # 2026-10-29: the rectangular hooks were dropped (manifest 'retired')
print(f'load ({time.time() - T0:.1f} s)', flush=True)


def ref(key):
    return doc.getObject(refs[key]).Shape


def check(name, fn):
    t = time.time()
    try:
        detail = fn()
        results[name] = dict(pass_=True, evidence=detail)
    except Exception as exc:
        results[name] = dict(pass_=False, error=str(exc), traceback=traceback.format_exc())
    results[name]['seconds'] = round(time.time() - t, 1)
    print('PASS' if results[name]['pass_'] else 'FAIL', name, f"({results[name]['seconds']:.1f} s)",
          '' if results[name]['pass_'] else results[name]['error'], flush=True)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def volume(a, b):
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.
    return max(0., a.common(b).Volume)


def moved(shape, xyz):
    s = shape.copy(); s.translate(V(*xyz)); return s


def at_base(code, base):
    shape = parts[code] if code in parts else metal[code]
    return shape


def print_pose(shape, code):
    rec = manifest['parts'][code]
    s = shape.copy()
    for axis, angle in zip((V(1,0,0), V(0,1,0), V(0,0,1)), rec['print_rotation']):
        if angle: s.rotate(V(), axis, angle)
    s.translate(V(*rec['print_translation']))
    return s


def solid_order(s):
    return round(s.CenterOfMass.x, 3), round(s.CenterOfMass.y, 3), round(s.CenterOfMass.z, 3)


def step_difference(code):
    """Symmetric difference (mm³) of a part's STEP solids and its native solids, specimen by specimen."""
    step = Part.read(str(ROOT / manifest['parts'][code]['step']))
    return sum(a.cut(b).Volume + b.cut(a).Volume for a, b in
               zip(sorted(parts[code].Solids, key=solid_order), sorted(step.Solids, key=solid_order)))


def step_differences(codes, workers=4):
    """step_difference() of every code, in `workers` processes of this script (the same code on the same files)."""
    jobs = [codes[k::workers] for k in range(workers)]
    procs = [subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--step-worker', ','.join(job)],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for job in jobs if job]
    out = {}
    for p in procs:
        text = p.communicate()[0]
        line = [x for x in text.splitlines() if x.startswith('STEP-DIFFERENCES ')]
        require(p.returncode == 0 and line, ('STEP worker failed', text[-2000:]))
        out.update(json.loads(line[-1][len('STEP-DIFFERENCES '):]))
    return out


def printables():
    record = {}
    differences = step_differences(list(parts))       # the slow part: exact booleans of identical solids
    for code, shape in parts.items():
        rec = manifest['parts'][code]
        mesh = Mesh.Mesh(str(ROOT / rec['stl']))
        count = {'fit-coupon':11,'fit-coupon-2':12}.get(code,1)
        require(rec['solids']==count and shape.isValid() and len(shape.Solids)==count, (code, 'native solids'))
        require(mesh.isSolid() and mesh.hasNonManifolds() is False, (code, 'closed manifold mesh'))
        require(abs(mesh.BoundBox.ZMin) < 1e-5, (code, 'bed placement', mesh.BoundBox.ZMin))
        require(abs(abs(mesh.Volume) - shape.Volume) / shape.Volume < .005, (code, 'mesh/native volume'))
        require(mesh.countComponents() == count, (code, 'mesh components'))
        pose = shape.copy()
        for axis, angle in zip((V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), rec['print_rotation']):
            if angle: pose.rotate(V(0, 0, 0), axis, angle)
        pose.translate(V(*rec['print_translation']))
        posed = pose.optimalBoundingBox()
        require(max(abs(getattr(posed, a) - getattr(mesh.BoundBox, a))
                    for a in ('XMin', 'XMax', 'YMin', 'YMax', 'ZMin', 'ZMax')) < .1, (code, 'pose mismatch'))
        step = Part.read(str(ROOT / rec['step']))
        require(step.isValid() and len(step.Solids) == count, (code, 'STEP roundtrip'))
        # Compare the coupon's independent specimens individually (step_difference). This also
        # verifies that STEP retains the arranged eleven-part print layout.
        step_difference = differences[code]
        require(step_difference < EPS, (code, 'STEP symmetric difference', step_difference))
        record[code] = dict(valid=True, solids=count, closed_stl=True, manifold=True,
                            connected_components=count, bed_z_mm=mesh.BoundBox.ZMin,
                            facets=mesh.CountFacets, native_volume_mm3=shape.Volume,
                            step_roundtrip=True, step_symmetric_difference_mm3=step_difference, step_relative_volume_error=abs(step.Volume-shape.Volume)/shape.Volume, print_pose_verified=True)
    return record


def interference():
    allowed, unexpected, scene_counts = [], [], {}
    scenes=[(base,'hook-j') for base in ('clamp',)]
    scenes += [(base, head+'-deep') for base, head in scenes.copy()]
    for base,head in scenes:
        # A deep scene differs from its parent scene only in the head: every pair without the head is the parent's
        # pair, already checked, so only the pairs that involve the deep head are measured.
        only_with = head if head.endswith('-deep') else None
        scene = {head: at_base(head,base), 'dowel': ref('dowel'), 'wall': ref('wall')}
        if base == 'clamp':
            scene['cover'] = parts['cover']
        names = ['lock-bolt', 'lock-nut']
        if base == 'clamp':
            scene.update({k: parts[k] for k in ('clamp-rear', 'clamp-front')})
            names += [f'clamp-{kind}-{i}' for kind in ('bolt', 'nut') for i in range(2)]
        scene.update({k: at_base(k,base) for k in names})
        pairs = 0
        for (ka, a), (kb, b) in itertools.combinations(scene.items(), 2):
            if only_with and only_with not in (ka, kb):
                continue
            pairs += 1
            intersection = volume(a, b)
            if intersection < EPS:
                continue
            key = {ka.replace('-deep',''), kb.replace('-deep','')}
            intended, reason = None, None
            if key == {'clamp-rear', 'dowel'}:
                intended = ref('ribs'); reason = '0.2 mm rounded rib bite into wood'
            elif 'clamp-rear' in key and any(k.startswith('clamp-nut-') for k in key):
                i = int(next(k[-1] for k in key if k.startswith('clamp-nut-')))
                intended = doc.getObject(refs['rear_nut']['retainers'][i]).Shape
                reason = (f"Three R{NP.RIB_R:g} crush ribs (scripts/nut_pocket.py); {NP.NUT_GRIP:g} mm nominal "
                          'interference with the M4 nut flats')
            elif key == {'cover', 'clamp-front'}:
                intended = ref('cover_ribs'); reason = '0.25 mm radial crush at plug ribs only'
            elif 'hook-j' in key and key & {'clamp-front'}:
                intended=ref('hook_fit_contact')
                reason=f"Coupon pair {manifest['fit_parameters']['selected_coupon_pair']}: interference confined to the selected tongue-fit allowance"
            rec = dict(scene=base + '-' + head, a=ka, b=kb, volume_mm3=intersection)
            if intended is not None and a.common(b).cut(intended).Volume < EPS:
                rec['reason'] = reason; allowed.append(rec)
            else:
                unexpected.append(rec)
        scene_counts[base + '-' + head] = pairs
    require(not unexpected, unexpected)
    require(any(r['reason'].startswith('0.2') for r in allowed), 'Missing intended rib contact')
    return dict(unexpected=[], intended=allowed, all_pairs_checked=scene_counts,
                deep_scenes='only the pairs that involve the deep head (the rest are the parent scene\'s pairs)',
                tolerance_mm3=EPS)


def insertion(rear_code='clamp-rear',front_code='clamp-front',stock_name='RearFrontSoftRim'):
    # Continuous conservative XY sweeps, not isolated pose checks. Circle
    # approximation is inscribed; subtracting it enlarges the plastic envelope.
    from shapely.geometry import Point, Polygon
    from shapely.affinity import translate
    from shapely.ops import unary_union
    # Actual finished part, with only fastener cavities filled back to stock.
    # Its z=0 silhouette bounds all z sections: the round blank is widest here,
    # and the middle crossed rib gives the deepest radial bite. Filling pockets
    # prevents their z=0 voids from hiding solid plastic in adjacent sections.
    stock = doc.getObject(stock_name).Shape
    restored = parts[rear_code]
    n = refs['rear_nut']
    for i, name in enumerate(n['pockets']):
        tool = doc.getObject(name).Shape.fuse([doc.getObject(n[k][i]).Shape for k in ('holes', 'leads')] +
                                              [doc.getObject(t).Shape for t in n['bridges'][i].values()])
        restored = restored.fuse(tool.common(stock))
    def section_polygon(shape, z):
        wires = shape.slice(V(0, 0, 1), z)
        require(bool(wires), ('empty insertion section', z))
        return unary_union([Polygon([(p.x, p.y) for p in w.discretize(Deflection=.0001)]) for w in wires])
    rib = section_polygon(restored, 0).buffer(.00011)
    # Check the envelope against further real sections including both rib ends.
    for z in (-22, -14.6, -14, -10, -4.7, 4.7, 10, 14, 14.6, 22):
        require(section_polygon(restored, z).difference(rib).area < .002,
                ('insertion section not enclosed', z))
    smooth = rib.difference(Point(0, 0).buffer(11.15, 1024))
    poses = [(45, 0), (45, -5), (0, -5), (0, 0)]

    def swept(poly, start, end):
        a = translate(poly, *start); b = translate(poly, *end)
        dx, dy = end[0] - start[0], end[1] - start[1]
        items = [a, b]
        polygons = [a] if a.geom_type == 'Polygon' else a.geoms
        for face in polygons:
            for ring in [face.exterior, *face.interiors]:
                pts = list(ring.coords)
                for p, q in zip(pts, pts[1:]):
                    quad = Polygon([p, q, (q[0] + dx, q[1] + dy), (p[0] + dx, p[1] + dy)])
                    if quad.area > 1e-12: items.append(quad)
        return unary_union(items)

    rows = []
    for start, end in zip(poses, poses[1:]):
        a, b = swept(smooth, start, end), swept(rib, start, end)
        wall_clearance = min(a.bounds[1], b.bounds[1]) + SHARED['dowel_wall_axis']
        require(wall_clearance >= .499, (start, 'wall'))
        for x in RODS_X:
            centre = Point(x, 0)
            require(a.distance(centre) >= 10.9999, (start, end, x, 'smooth collision'))
            minimum = 10.7997 if x == 0 else 10.999
            require(b.distance(centre) >= minimum, (start, end, x, 'rib collision'))
        rows.append(dict(start=start, end=end, min_wall_clearance_mm=wall_clearance,
                         neighbour_clear=True, target_bite_allowance_mm=.2))
    # Bare front half also has a continuous 23 mm entry: moved 0..50 mm along +y it never meets the rod, because it
    # misses the rod's lane (the rod swept 50 mm back), which holds the rod at every one of those positions.
    # --full also checks the 101 half-millimetre positions (the reference).
    rod = ref('dowel'); rb = rod.optimalBoundingBox()
    require(len(rod.Faces) == 3 and sum(isinstance(f.Surface, Part.Cylinder) for f in rod.Faces) == 1
            and abs(rod.Volume - math.pi * (rb.XLength / 2) ** 2 * rb.ZLength) < 1e-6, 'rod context is not a plain z cylinder')
    back = moved(rod, (0, -50, 0))
    lane = rod.fuse([back, Part.makeBox(rb.XLength, 50, rb.ZLength, V(rb.XMin, (rb.YMin + rb.YMax) / 2 - 50, rb.ZMin))])
    entry = volume(parts[front_code], lane)
    require(entry < EPS, ('front entry: the front meets the rod lane', entry))
    if FULL:
        for shift in [i / 2 for i in range(101)]:
            require(volume(moved(parts[front_code], (0, shift, 0)), rod) < EPS, ('front entry', shift))
    require(abs(parts[rear_code].optimalBoundingBox().YLength - 9) < 1e-6, 'Rear depth')
    return dict(method='Continuous sweep of real z=0 CAD section with fastener voids filled to stock; 0.0001 mm chord tolerance, 0.00011 mm outward margin; other z sections enclosed; no rotation',
                source_section_area_mm2=rib.area, section_source='finished rear saddle, fastener cavities filled to native stock',
                rear_depth_mm=9, poses=poses, legs=rows, rods_at_x_mm=RODS_X,
                minimum_wall_clearance_mm=.5, front_entry_width_mm=23,
                front_entry=dict(method='front against the rod lane (rod swept 50 mm back): continuous'
                                        + ('; --full: 101 positions agree' if FULL else ''), lane_overlap_mm3=entry))


def old_loose_rear():
    """The clamp-rear with its pockets back to the first printed design (Andrey, 2026-10-29: loose in the band support):
    the 7.2 hex with three R0.4 ribs at radius 3.72, 0.18 mm interference, 0.28 proud of the flat."""
    shape = parts['clamp-rear']
    roof = refs['rear_nut']['roof']
    for x in refs['rear_nut']['xs']:
        hexagon = Part.makePolygon([V(x + NP.POCKET_AF / math.sqrt(3) * math.cos(math.radians(a)), roof - 4.5,
                                      NP.POCKET_AF / math.sqrt(3) * math.sin(math.radians(a))) for a in range(30, 391, 60)])
        shape = shape.cut(Part.Face(hexagon).extrude(V(0, 4.5, 0)))
        for angle in NP.RIB_ANGLES:
            a = math.radians(angle)
            shape = shape.fuse(Part.makeCylinder(.4, 3.6, V(x + 3.72 * math.cos(a), roof - 3.6, 3.72 * math.sin(a)), V(0, 1, 0)))
    return shape.removeSplitter()


def nut_walls(rear_code='clamp-rear'):
    """The clamp-rear's captive M4 nuts: the shared crush-rib pocket (scripts/nut_pocket.py), measured on the built
    part (NP.check: grip, square and coaxial hold over the nut's height, printable ribs, ramps from the back face, bolt
    hole and countersink), plus the nut fits its hex, touches only the ribs, cannot slide back, >= 2.8 mm of plastic
    to the disc, the stepped roof. The first printed pocket (0.18 grip, R0.4 ribs) must fail the same rules."""
    rows = []
    n = refs['rear_nut']
    part = parts[rear_code]
    require(abs(n['grip'] - NP.NUT_GRIP) < 1e-9 and abs(manifest['nut_pocket']['grip'] - NP.NUT_GRIP) < 1e-9,
            ('clamp-rear pocket not at NUT_GRIP', n['grip']))
    require((n['mouth'], n['roof'], n['entry']) == (-15.5, -11.9, -6.5), ('clamp-rear pocket datums', n['mouth'], n['roof']))
    disc = doc.getObject('RearDisc').Shape
    exterior = next(f for f in disc.Faces if isinstance(f.Surface, Part.Cylinder))
    for i, x in enumerate(n['xs']):
        ev = NP.check(part, x, n['mouth'], n['roof'], n['entry'], n['grip'])
        pocket = doc.getObject(n['pockets'][i]).Shape
        wall = pocket.distToShape(exterior)[0]
        require(wall >= 2.8, ('nut wall', i, wall))
        nut = metal[f'clamp-nut-{i}']
        require(nut.cut(pocket).Volume < EPS, ('nut does not fit pocket', i))
        require(abs(nut.BoundBox.YMax - n['roof']) < 1e-6, ('nut not seated on its roof', i))
        retainer = doc.getObject(n['retainers'][i]).Shape
        seated = nut.common(part)
        require(seated.Volume > .1 and seated.cut(retainer).Volume < EPS, ('M4 crush interference must be confined to ribs', i))
        for j, name in enumerate(n['ribs'][i]):
            rib = doc.getObject(name).Shape
            below_roof = rib.common(Part.makeBox(60, 30, 60, V(-30, n['roof'] - 30, -30)))   # the strip trims its top
            require(below_roof.cut(part).Volume < EPS, ('M4 rib missing from finished part', i, j))
            posed = print_pose(rib, rear_code)
            cylindrical = next(f.Surface for f in posed.Faces if isinstance(f.Surface, Part.Cylinder))
            require(abs(cylindrical.Axis.z) > .999999, ('M4 rib is not vertical', i, j))
            ramps = [f for f in posed.Faces if isinstance(f.Surface, Part.Plane) and abs(f.normalAt(0, 0).z + math.sqrt(.5)) < 1e-6]
            require(len(ramps) == 1, ('M4 rib needs one 45-degree ramp', i, j))
        backward = volume(moved(nut, (0, -.5, 0)), part)
        require(backward > .1, ('M4 nut can escape backwards', i, backward))
        beyond = retainer.common(Part.makeBox(60, 20, 60, V(-30, n['full_rib_start'], -30)))
        robust_overlap = volume(moved(nut, (0, -.5, 0)), beyond)
        require(robust_overlap > .1, ('M4 retention depends on the ramp layers', i, robust_overlap))
        for k, key in enumerate(('strip', 'square')):
            b = doc.getObject(n['bridges'][i][key]).Shape.BoundBox
            require(abs(b.YMin - n['roof'] - k * NP.BRIDGE_LAYER) < 1e-6 and abs(b.YLength - NP.BRIDGE_LAYER) < 1e-6
                    and abs(b.ZLength - NP.HOLE_D) < 1e-6, ('stepped roof layer', i, key))
        rows.append(dict(ev, side=i, minimum_radial_plastic_mm=wall, pocket_af_mm=NP.POCKET_AF,
                         pocket_corner_radius_mm=NP.POCKET_CORNER_R, nominal_nut_af_mm=NP.NUT_AF,
                         seated_intended_crush_volume_mm3=seated.Volume, backward_slide_mm=.5,
                         backward_slide_collision_mm3=backward, backward_collision_beyond_ramps_mm3=robust_overlap,
                         stepped_roof=True, physical_capture_verified=False,
                         scope='Geometric interference only; the grip is chosen on print/wall-clamp/nut-pocket-coupon.stl'))
    old = old_loose_rear()
    try:
        NP.check(old, n['xs'][1], n['mouth'], n['roof'], n['entry'], NP.NUT_GRIP)
    except AssertionError as exc:
        negative = str(exc)[:200]
    else:
        raise AssertionError('the first printed (loose) pocket passes the nut-pocket rules: the gate cannot fail')
    return dict(pockets=rows, negative_old_loose_pocket_rejected=negative)


def dovetail():
    tongue = ref('tongue_blank')
    b = tongue.optimalBoundingBox()
    require(abs(b.ZMin+14)<1e-6 and abs(b.ZMax-23)<1e-5, ('full tongue height', b))
    offsets = []
    for f in tongue.Faces:
        if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength > 30:
            n = f.normalAt(0,0)
            if abs(abs(n.x)-7/math.sqrt(58)) < 1e-6:
                p = f.CenterOfMass
                gap = (119-3*SETBACK-7*abs(p.x)-3*p.y)/math.sqrt(58)
                require(abs(gap-manifest['fit_parameters']['flank_clearance'])<1e-6, ('normal flank clearance', gap))
                offsets.append(gap)
    require(len(offsets)==2, 'two sliding flanks')
    chamfer = doc.getObject('HookTongueBottomChamfer')
    require(len(chamfer.Edges)==4 and all(abs(e[1]-.4)<1e-6 for e in chamfer.Edges), 'four bottom edges chamfered')
    lower = next(f for f in tongue.Faces if f.BoundBox.ZLength<1e-6 and abs(f.BoundBox.ZMin+14)<1e-6).BoundBox
    above = tongue.slice(V(0,0,1), -13.6)[0].BoundBox
    require(above.XLength > lower.XLength+.7 and abs(above.YLength-lower.YLength-.8)<1e-4,
            'bottom edge relief including rear and sliding flanks')
    expected = Part.Face(Part.makePolygon([V(-8,21,0),V(8,21,0),V(5,28,0),V(-5,28,0),V(-8,21,0)])).extrude(V(0,0,.2))
    window = Part.makeBox(20,7,.2,V(-10,21,0))
    rows = {}
    for base in ('clamp-front',):
        shape = parts[base]
        dy = -SETBACK if base.startswith('clamp') else 0.
        target = moved(expected,(0,dy,0))
        actual = moved(window,(0,dy,0)).cut(shape)
        delta = actual.cut(target).Volume + target.cut(actual).Volume
        require(delta<EPS, (base,'unchanged 16/10/7 receiver',delta))
        ribs=moved(ref('hook_fit_contact'),(0,dy+SETBACK,0))
        contact=shape.common(at_base('hook-j',base))
        require(contact.Volume>.02 and contact.cut(ribs).Volume<EPS, (base,'only selected tongue-fit contact'))
        require(volume(shape, moved(tongue,(0,dy+SETBACK,-.1)))>1, (base,'positive stop'))
        # A continuous swept hook envelope: each face extruded upward, plus
        # the initial solid. This also catches obstacles between sampled poses.
        sweep = vertical_sweep(at_base('hook-j',base), 38)
        require(shape.common(sweep).cut(vertical_sweep(ribs,38)).Volume<EPS, (base,'continuous extraction outside selected fit allowance'))
        # Both lips must retain the full rear width at the same height.
        full_lips = shape.common(Part.makeLine(V(8,27.9+dy,-13.6),V(8,27.9+dy,23)))
        engagement = sum(e.Length for e in full_lips.Edges)
        require(engagement >= 32, (base,'effective engagement',engagement))
        rows[base] = dict(section_difference_mm3=delta, full_width_lip_engagement_mm=engagement,
                          hook_translation_from_clamp_mm=dy+SETBACK, stop_z_mm=-14, continuous_lift_mm=38)
    rib_rows=[]
    for side in ((-1,1) if manifest['fit_parameters']['flank_rib_crush'] else ()):
        rib=doc.getObject(f'HookFlankRib{side+1}').Shape
        sample=doc.getObject(f'Coupon2FlankRib{side+1}').Shape
        require(rib.cut(sample).Volume+sample.cut(rib).Volume<EPS,'production rib differs from chosen coupon')
        normal=V(side*7/math.sqrt(58),3/math.sqrt(58),0)
        origin=V(side*6.5,24.5-SETBACK,-12)
        ray=Part.makeLine(origin-normal,origin+normal)
        actual=ray.common(parts['hook-j'])
        crush=max((v.Point-origin).dot(normal) for v in actual.Vertexes)
        require(abs(crush-.15)<1e-6,('actual hook rib crush',side,crush))
        require(moved(rib,(0,-SETBACK,0)).cut(parts['hook-j']).Volume<EPS,'hook rib absent from finished solid')
        rib_rows.append(dict(side=side,crush_mm=crush,identical_to_coupon_pair=4))
    if not rib_rows:
        require(all(abs(g+.05)<1e-6 for g in offsets), 'plain -0.05 press-fit flanks')
        require(not [o for o in doc.Objects if o.Name.startswith('HookFlankRib')], 'plain tongue must have no flank ribs')
    return dict(tongue_z_mm=[b.ZMin,b.ZMax], normal_clearance_per_flank_mm=offsets,flank_ribs=rib_rows,
                bottom_chamfer_mm=.4, receiver_rear_mouth_depth_mm=[16,10,7], bases=rows)


def vertical_sweep(shape, lift):
    # Extruding the silhouette faces fills every point occupied during a
    # straight translation. Native exact surfaces avoid a sampling blind spot.
    pieces = [shape]
    for face in shape.Faces:
        try:
            extrusion = face.extrude(V(0,0,lift))
            if extrusion.Volume > EPS:
                pieces.append(extrusion)
        except Part.OCCError:
            # Faces parallel to the sweep make no volume.
            require(abs(face.normalAt(0,0).z)<1e-6, 'sweep failed on non-vertical face')
    return Part.makeCompound(pieces)


def plug_crush(plug, socket, centre):
    """Intersect the finished plug and socket walls, including later cuts.

    Three radial rays at full rib height measure actual outer rib extent and
    the first material of the recess. No construction radius is consulted.
    """
    values=[]
    for direction in (V(1,0,0),V(-1,0,0),V(0,0,-1)):
        ray=Part.makeLine(centre,centre+direction*6)
        rib=[(v.Point-centre).dot(direction) for v in ray.common(plug).Vertexes]
        wall=[(v.Point-centre).dot(direction) for v in ray.common(socket).Vertexes]
        require(rib and wall, ('empty geometric plug/socket section',list(centre),list(direction)))
        values.append(max(rib)-min(wall))
    return values


def plug_necks(code,i):
    """Measure the actual core/rib intersection chord at full stem height."""
    prefix='CoverPlug'+str(i)
    core=doc.getObject(prefix+'Core').Shape
    core_section=core.slice(V(0,1,0),26)[0]
    widths=[]
    for j in range(3):
        stem=doc.getObject(prefix+f'Rib{j}').Shape
        crossing=core_section.section(stem.slice(V(0,1,0),26)[0]).Vertexes
        require(len(crossing)==2,('plug neck crossings',code,i,j,len(crossing)))
        width=(crossing[0].Point-crossing[1].Point).Length
        require(width>=.65 and core.common(stem).Volume>.1,('solid plug rib neck',code,i,j,width))
        widths.append(width)
    return widths


def analytic_outline():
    # Independent contract: radius 23, bottom z=-23 / x=+-12,
    # tangent 45-degree flanks and concave R4 skirt corners. No builder import.
    t=23/math.sqrt(2)
    zc=16-23*math.sqrt(2)-4*math.sqrt(2)
    def point(x,z): return V(x,0,z)
    right=point(16-4/math.sqrt(2),zc+4/math.sqrt(2))
    left=point(-right.x,right.z)
    segments=[Part.makeLine(point(-12,-23),point(12,-23)),
              Part.makeLine(point(12,-23),point(12,zc)),
              Part.Arc(point(12,zc),point(16-4*math.cos(math.pi/8),zc+4*math.sin(math.pi/8)),right).toShape(),
              Part.makeLine(right,point(t,-t)),
              Part.Arc(point(t,-t),point(0,23),point(-t,-t)).toShape(),
              Part.makeLine(point(-t,-t),left),
              Part.Arc(left,point(-16+4*math.cos(math.pi/8),zc+4*math.sin(math.pi/8)),point(-12,zc)).toShape(),
              Part.makeLine(point(-12,zc),point(-12,-23))]
    return Part.Face(Part.Wire(segments))


def cover_fit():
    frame, hook = ref('cover_frame'), parts['hook-j']
    require(abs(frame.BoundBox.YMin-ATT['face_y'])<1e-6 and abs(frame.BoundBox.YLength-4.3)<1e-6
            and abs(frame.BoundBox.YMax-ATT['plate_front_y'])<1e-6, 'positive seat, 4.3 mm, flush front')
    expected=analytic_outline()
    outline_deltas={}
    for name,y in (('FrontUprightBlank',10),('CoverOutline',30)):
        actual=Part.Face(doc.getObject(name).Shape.slice(V(0,1,0),y)[0])
        actual.translate(V(0,-y,0))
        delta=actual.cut(expected).Area+expected.cut(actual).Area
        require(delta<EPS, (name,'analytic outline mismatch',delta))
        outline_deltas[name]=delta
    # Every visible bed-face edge is relieved, including the hook seam and
    # truncated tips. Native cut plus actual slices enforce the 0.3 x 45 bevel.
    chamfer=doc.getObject('CoverBedFaceChamfer')
    edges=[i+1 for i,e in enumerate(chamfer.Base.Shape.Edges)
           if e.BoundBox.YLength<1e-6 and abs(e.CenterOfMass.y-32.3)<1e-6]
    require(sorted(e[0] for e in chamfer.Edges)==edges and
            all(abs(e[1]-.3)<1e-6 and abs(e[2]-.3)<1e-6 for e in chamfer.Edges),
            '0.3 x 45 degree chamfer on every bed-face boundary')
    sections=[]
    for depth,expected_inset in ((.001,.299),(.15,.15),(.301,0.)):
        # Straight seam x=11.3 (unrounded) and bottom z=-23 independently
        # expose the bevel width in the final frame, after the tip fillets.
        y=ATT['plate_front_y']-depth
        seam=Part.makeLine(V(11,y,0),V(20,y,0)).common(frame).BoundBox.XMin
        bottom=Part.makeLine(V(0,y,-24),V(0,y,-15)).common(frame).BoundBox.ZMin
        require(abs(seam-11.3-expected_inset)<1e-5 and abs(bottom+23-expected_inset)<1e-5,
                ('actual cover bed bevel',depth,seam,bottom))
        sections.append(dict(depth_from_bed_mm=depth,seam_inset_mm=seam-11.3,outer_inset_mm=bottom+23))
    # Native top faces after R0.2 rounding retain a printable 1.2 mm flat.
    tips = [f for f in frame.Faces if isinstance(f.Surface,Part.Plane)
            and abs(f.normalAt(0,0).z-1)<1e-6 and f.BoundBox.ZMin>19]
    require(len(tips)==2 and all(abs(f.BoundBox.XLength-1.2)<1e-5 for f in tips),
            ('cover arm tip widths',[f.BoundBox.XLength for f in tips]))
    require(len(doc.getObject('CoverTipRounds').Edges)==4 and all(
        abs(e[1]-.2)<1e-6 for e in doc.getObject('CoverTipRounds').Edges), 'four R0.2 tip corners')
    rows={}
    for code,base,tool,clear in [
        ('cover','clamp-front','FrontHeadTool',1.1)]:
        cover = parts[code]
        # The export has exactly the frame. Moving rearward must hit the clamp's face.
        frame_window = Part.makeBox(60,4.3,60,V(-30,ATT['face_y'],-30))
        actual = cover.common(frame_window)
        require(actual.cut(frame).Volume+frame.cut(actual).Volume<EPS, (code,'frame mismatch'))
        seat = volume(moved(frame,(0,-.05,0)),parts[base])
        require(volume(frame,parts[base])<EPS and seat>20, (code,'missing positive seat',seat))
        gap = cover.distToShape(hook)[0]
        require(gap>=.3-1e-6, (code,'cover seam',gap))
        require(volume(cover,vertical_sweep(hook,50))<EPS, (code,'blocks continuous upward removal'))
        require(volume(cover,Part.makeCylinder(4,79,V(0,ATT['lock_y'],-102),V(0,0,1)))<EPS, (code,'8 mm driver'))
        require(volume(cover,Part.makeCylinder(1.5,83,V(0,ATT['lock_y'],-102),V(0,0,1)))<EPS, (code,'lock shaft'))
        plugs=[]
        for i,name in enumerate(refs[code+'_plugs']):
            plug=doc.getObject(name).Shape
            head=metal[f'clamp-bolt-{i}']
            clearance=plug.distToShape(head)[0]
            require(abs(clearance-clear)<1e-6, (code,'plug/head clearance',i,clearance))
            insertion=ATT['face_y']-plug.BoundBox.YMin
            require(abs(insertion-3.5)<1e-6, (code,'plug insertion',insertion))
            recess=doc.getObject(tool+str(i)).Shape
            wall=recess.distToShape(moved(doc.getObject('CoverHookSeam').Shape,(0,-SETBACK,0)))[0]
            require(wall>=1.4, (code,'cover beside recess',wall))
            crush=plug_crush(plug,parts[base],V((-16.5,16.5)[i],26-SETBACK,0))
            require(all(c>=.24 and abs(c-manifest['fit_parameters']['plug_crush'])<1e-6 for c in crush), (code,'minimum radial rib crush',crush))
            contact=plug.common(parts[base])
            require(contact.Volume>.01 and contact.cut(ref(code+'_ribs')).Volume<EPS, (code,'rib-only friction fit'))
            plugs.append(dict(head_clearance_mm=clearance,insertion_mm=insertion,tip_y_mm=plug.BoundBox.YMin,rib_neck_width_mm=plug_necks(code,i),
                              inboard_cover_wall_mm=wall,radial_rib_crush_mm=crush,
                              rib_interference_volume_mm3=contact.Volume))
        rows[code]=dict(seam_mm=gap,plugs=plugs,positive_seat_overlap_at_minus_0_05mm_mm3=seat,
                        open_top_continuous_lift_mm=50,driver_path_clear=True)
    return dict(variants=rows,analytic_outline_difference_mm2=outline_deltas,bed_chamfer_sections=sections,frame_depth_mm=4.3,seat_y_mm=ATT['face_y'],
                flush_front_y_mm=ATT['plate_front_y'],tip_flat_widths_mm=[f.BoundBox.XLength for f in tips],tip_radius_mm=.2)


def coupon_check():
    rows=[]
    for i,(name,clearance) in enumerate(zip(refs['coupon_tongues'],(.1,.15,.2))):
        t=doc.getObject(name).Shape
        r=doc.getObject(refs['coupon_receivers'][i]).Shape
        require(abs(t.BoundBox.ZMin)<1e-6 and abs(r.BoundBox.ZMin)<1e-6, 'coupon bed datum')
        seated=moved(t,(0,-20,1.2))
        require(volume(seated,r)<EPS, ('coupon fit',clearance))
        require(volume(moved(seated,(0,0,-.1)),r)>1, ('coupon stop',clearance))
        offset=(-28,0,28)[i]
        flank=next(f for f in t.Faces if isinstance(f.Surface,Part.Plane)
                   and f.BoundBox.ZLength>3.7 and abs(f.normalAt(0,0).x-7/math.sqrt(58))<1e-6)
        p=flank.CenterOfMass
        gap=(119-7*(p.x-offset)-3*(p.y-20))/math.sqrt(58)
        require(abs(gap-clearance)<1e-6, ('coupon actual clearance',gap,clearance))
        rows.append(dict(normal_flank_clearance_mm=gap, stop_mm=1.2, upright=True))
    # This archived STEP is the coupon exported by reviewed commit 4b8ca80.
    # Socket and plugs may change; all seven interface/lock specimens may not.
    baseline=Part.read(str(CAD/'archive/hooks-v5-r0-fit-coupon.step'))
    frozen={}
    for name in refs['coupon_tongues']+refs['coupon_receivers']+['CouponLockPlaced']:
        shape=doc.getObject(name).Shape.Solids[0]
        old=min(baseline.Solids,key=lambda s:(s.CenterOfMass-shape.CenterOfMass).Length)
        delta=shape.cut(old).Volume+old.cut(shape).Volume
        require(delta<EPS, ('preserved coupon specimen changed',name,delta))
        frozen[name]=delta
    require(doc.getObject('CouponNutNutPocket').Height.Value==2.8, 'coupon nut roof')
    for name in ('CouponLockLockBridgeSlot','CouponLockLockBridgeSquare'):
        require(abs(doc.getObject(name).Height.Value-.2)<1e-6, 'coupon bridge step')
    socket=doc.getObject('CouponSocketTool').Shape
    require(socket.BoundBox.ZLength>9 and socket.BoundBox.ZMin>=1., 'house socket bottom above first layers')
    plug_rows=[]
    for i,nominal in enumerate((.05,.15,.25)):
        crush=plug_crush(doc.getObject('CouponPlug'+str(i)).Shape,
                         moved(doc.getObject('CouponPlugSocket').Shape,(0,26-65,-5)),V(0,26,0))
        require(all(abs(c-nominal)<1e-6 for c in crush), ('coupon crush',i,crush))
        specimen=doc.getObject(refs['coupon_plugs'][i]).Shape
        require(abs(specimen.BoundBox.ZMin)<1e-6, 'plug pad on bed')
        plug_rows.append(dict(radial_crush_mm=crush,orientation='face down, ribs vertical'))
    return dict(tongues=rows,nut_slot_roof=True,stepped_lock_ceiling=True,
                baseline='archive/hooks-v5-r0-fit-coupon.step',preserved_specimen_difference_mm3=frozen,
                socket_bottom_mm=socket.BoundBox.ZMin,plugs=plug_rows,independent_specimens=11,
                volume_mm3=parts['fit-coupon'].Volume)


def coupon2_check():
    rows=[]
    for i,rec in enumerate(refs['coupon2_pairs']):
        tongue=doc.getObject(rec['tongue']).Shape
        receiver=doc.getObject(rec['receiver']).Shape
        x=(-36,-12,12,36)[i]
        planes=[f for f in tongue.Faces if isinstance(f.Surface,Part.Plane)
                and f.BoundBox.ZLength>2 and abs(abs(f.normalAt(0,0).x)-7/math.sqrt(58))<1e-6]
        gaps=[(119-7*abs(f.CenterOfMass.x-x)-3*(f.CenterOfMass.y-18))/math.sqrt(58) for f in planes]
        require(len(gaps)==2 and all(abs(g-rec['clearance'])<1e-6 for g in gaps), ('coupon2 clearance',i,gaps))
        for prefix in ('Coupon2ReceiverNotch','Coupon2TongueNotch'):
            cuts=[o for o in doc.Objects if o.Name.startswith(prefix+str(i)+'_') and o.TypeId=='Part::Cut']
            require(len(cuts)==i+1, ('coupon2 notch count',i,prefix))
        require(abs(tongue.BoundBox.ZMin)<1e-6 and abs(receiver.BoundBox.ZMin)<1e-6, 'coupon2 upright bed datum')
        seated=moved(tongue,(0,-18,1.2))
        overlap=volume(seated,receiver)
        require(overlap<EPS if i<2 else overlap>.02, ('coupon2 intended fit/crush',i,overlap))
        require(volume(moved(seated,(0,0,-.1)),receiver)>1, ('coupon2 positive stop',i))
        if i==3:
            require(len(rec['ribs'])==2, 'two flank ribs')
            for side in (-1,1):
                stem=doc.getObject(f'Coupon2FlankRib{side+1}Stem')
                c=stem.Placement.Base
                crush=(7*abs(c.x)+3*c.y-119)/math.sqrt(58)+float(stem.Radius)
                require(abs(crush-.15)<1e-6, ('coupon2 flank rib crush',crush))
                require(abs(stem.Placement.Rotation.multVec(V(0,0,1)).z-1)<1e-6, 'vertical flank rib')
        rows.append(dict(notches=i+1,normal_clearance_mm=gaps,flank_ribs=len(rec['ribs']),
                         seated_interference_mm3=overlap))
    plugs=[]
    for rec in refs['coupon2_plugs']:
        crush=plug_crush(doc.getObject(rec['prefix']).Shape,
                         moved(doc.getObject('Coupon2Socket').Shape,(37,26-59,-5)),V(0,26,0))
        require(all(abs(c-rec['crush'])<1e-6 for c in crush), ('coupon2 plug crush',crush))
        require(abs(doc.getObject(rec['object']).Shape.BoundBox.ZMin)<1e-6, 'coupon2 plug on bed')
        plugs.append(crush)
    hole=doc.getObject('Coupon2SocketTool').Shape
    require(hole.BoundBox.ZMin>=1, 'coupon2 socket first layers')
    # A translated copy of the production M4 recess, including its house roof.
    real=doc.getObject('FrontHeadTool0').Shape.copy()
    real.translate(V(-20.5,54-real.BoundBox.YMin,5))
    window=Part.makeBox(15,8,15,V(-44.5,55,0))
    expected=real.common(window); actual=hole.common(window)
    require(expected.cut(actual).Volume+actual.cut(expected).Volume<EPS, 'coupon2 house socket mismatch')
    return dict(pairs=rows,plug_crush_mm=plugs,socket_bottom_mm=hole.BoundBox.ZMin,
                volume_mm3=parts['fit-coupon-2'].Volume,independent_specimens=12,
                print_pose='upright receivers/tongues, face-down plug pads',
                production_fit_parameters=manifest['fit_parameters'])


_ARM_ROOT = {}


def arm_root(code='hook-j', shape=None):
    # Same conservative load model for both reaches: 5 kg rounded UP to 50 N.
    # Measure the lever arm from the finished solid, not a hard-coded moment.
    if shape is None and code in _ARM_ROOT:
        return _ARM_ROOT[code]
    given = shape is not None
    shape = parts[code] if shape is None else shape
    reach = shape.optimalBoundingBox().YMax - ATT['plate_front_y']
    expected_reach = 45. if code.endswith('-deep') else 35.
    require(abs(reach-expected_reach)<1e-6, (code, 'arm reach', reach))
    moment=50.*reach
    def section(axis,d):
        loops=shape.slice(axis,d)
        require(bool(loops), ('empty section',d))
        faces=Part.makeFace(loops,'Part::FaceMakerBullseye').Faces
        face=min(faces,key=lambda f:f.BoundBox.YMin)  # exclude disconnected J tip
        centre=face.CenterOfMass; inertia=face.MatrixOfInertia.A11
        bounds=face.optimalBoundingBox()
        if axis.y:
            distances=(bounds.ZMax-centre.z,centre.z-bounds.ZMin)
            labels=('upper floor tension along layers','lower floor compression along layers')
        else:
            distances=(bounds.YMax-centre.y,centre.y-bounds.YMin)
            labels=('plate front interlayer tension','tongue rear interlayer compression')
        fibres=[dict(fibre=label,distance_from_neutral_axis_mm=c,section_modulus_mm3=inertia/c,
                     stress_mpa=moment*c/inertia) for c,label in zip(distances,labels)]
        return dict(area_mm2=face.Area,second_moment_mm4=inertia,centroid_mm=list(centre),fibres=fibres)
    sections=[]
    for cut,axis,positions in [('vertical',V(0,1,0),(32.31,35,40,43,48,55) + ((63,65) if code.endswith('-deep') else ())),
                                ('horizontal',V(0,0,1),(-11.1,-10,-8.1,-5,0,4,5.01,8,12,18))]:
        for d in positions:
            d=d-SETBACK if axis.y else d
            row=section(axis,d)
            row.update(cut=cut,coordinate_mm=d,moment_n_mm=moment)
            sections.append(row)
    horizontal=[r for r in sections if r['cut']=='horizontal']
    governing=max(horizontal,key=lambda r:r['fibres'][0]['stress_mpa'])
    floor=max((r for r in sections if r['cut']=='vertical'),key=lambda r:r['fibres'][0]['stress_mpa'])
    # Gate geometry, not an invented material-strength threshold. The upper
    # load path must remain the full tongue + plate, rather than a 4 mm sheet.
    require(all(r['area_mm2']>174.8 for r in horizontal), 'reduced plate/tongue root section')
    require(abs(floor['area_mm2']-22*9)<1e-5, '22 x 9 mm floor')
    arcs=[g.Radius for g in doc.getObject('DeepHookArmSketch' if code.endswith('-deep') else 'HookArmSketch').Geometry if isinstance(g,Part.ArcOfCircle)]
    require(len(arcs)==2 and sorted(round(r,6) for r in arcs)==[3.,10.], ('R3 tip / R10 root',arcs))
    comparison = None
    if code.endswith('-deep'):
        # Measured, not a constant: the deep hook's governing root stress may exceed its parent's (measured on the
        # parent's solid) only by the ratio of the measured reaches, i.e. its root section is no weaker.
        parent = arm_root(code.removesuffix('-deep'))
        ratio = reach / parent['reference_reach_mm']
        allowed = parent['governing']['fibres'][0]['stress_mpa'] * ratio
        got = governing['fibres'][0]['stress_mpa']
        require(got <= allowed * (1 + 1e-6), (code, 'root stress above the parent scaled by the reach', got, allowed))
        comparison = dict(parent=code.removesuffix('-deep'), parent_stress_mpa=parent['governing']['fibres'][0]['stress_mpa'],
                          reach_ratio=ratio, allowed_mpa=allowed, stress_mpa=got,
                          same_section_area=abs(governing['area_mm2'] - parent['governing']['area_mm2']) < 1e-6,
                          equal_stress_load_kg=5 / ratio,
                          note=f'{5 / ratio:.1f} kg on this hook gives the root stress of 5 kg on its parent '
                               '(an equal-stress comparison, not a rating)')
    out = dict(load_n=50,load_kg=5,exact_5kg_load_n=49.05,reference_reach_mm=reach,moment_n_mm=moment,
                parent_comparison=comparison,
                exact_5kg_interlayer_tension_mpa=governing['fibres'][0]['stress_mpa']*49.05/50,
                load_model='Full conservative moment applied at every section; downward tip load',
                governing_failure_mode='Interlayer tension at the plate front',governing=governing,
                arm_floor=floor,sections=sections,root_radius_mm=10,tip_radius_mm=3,
                scope='Nominal beam stress; excludes stress concentration, anisotropy, creep and receiver contact redistribution. No material threshold or load rating.')
    if not given:
        _ARM_ROOT[code] = out
    return out


def rejects(fn, expected):
    """A negative must fail the same validator, for the intended reason."""
    try:
        fn()
    except AssertionError as exc:
        require(expected in str(exc), ('wrong negative failure', expected, str(exc)))
        return dict(rejected=True, reason=str(exc))
    raise AssertionError(('negative passed', expected))


def deep_hook_interfaces(code):
    original = code.removesuffix('-deep')
    shape = parts[code]
    # Includes the complete tongue, chamfer, nut pocket, bore, retainer and
    # back plate.
    window = Part.makeBox(50, 60, 60, V(-25, ATT['plate_front_y']-60, -25))
    target = parts[original].common(window)
    def interface(candidate):
        actual = candidate.common(window)
        delta = actual.cut(target).Volume + target.cut(actual).Volume
        require(delta < EPS, (code, 'interface changed', delta))
        return delta
    delta = interface(shape)
    # Every tongue is identical to hook-j, including the -0.05 mm/side press
    # fit and captive M3 slot.
    lower = Part.makeBox(50,60,44,V(-25,ATT['plate_front_y']-60,-25))
    a,b = shape.common(lower),parts['hook-j'].common(lower)
    require(a.cut(b).Volume+b.cut(a).Volume<EPS, (code,'lower interface differs from hook-j'))
    require(manifest['fit_parameters']['flank_clearance']==-.05, 'deep press fit')
    require(manifest['parts'][code]['print_rotation']==[0,0,0], 'deep upright pose')
    changed = shape.cut(Part.makeBox(2,2,4,V(4,ATT['floor_y']+1,0)))
    return dict(parent=original,interface_difference_mm3=delta,flank_clearance_mm=-.05,
                tongue_plate_lock_identical=True,negative=rejects(lambda:interface(changed),'interface changed'))


def deep_hook_extraction(code):
    rows={}
    fit = ref('hook_fit_contact')
    sweep = vertical_sweep(parts[code],50)
    allowance = vertical_sweep(fit,50)
    for base in ('clamp-front',):
        dy = 0.
        moving = moved(sweep,(0,dy,0))
        allowed = moved(allowance,(0,dy,0))
        def clear(obstacle):
            collision = moving.common(obstacle).cut(allowed).Volume
            require(collision<EPS, (code,base,'blocked lift',collision))
            return collision
        clear(parts[base])
        if base.startswith('clamp'):
            clear(parts[base.replace('clamp-front','cover')])
        # Beyond the old hook's tip, in the middle of the 50 mm lift: neither
        # endpoint hits this lug, but the continuous deep-hook sweep must.
        lug=Part.makeBox(4,2,2,V(-2,parts[code].BoundBox.YMax+dy-3,25))
        negative=rejects(lambda:clear(lug),'blocked lift')
        rows[base]=dict(lift_mm=50,clear=True,negative=negative)
    return rows


def deep_hook_strength_and_support(code):
    stress=arm_root(code)
    negative_reach=rejects(lambda:arm_root(code,parts[code.removesuffix('-deep')]),'arm reach')
    # Two weakened roots, each caught by a different gate. A 2 mm cut off the plate front over the upper root takes
    # the section under the 174.8 mm² area floor: the AREA check rejects it (not the stress comparison).
    weak=parts[code].cut(Part.makeBox(22,2,16,V(-11,ATT['plate_front_y']-2,4)))
    negative_area=rejects(lambda:arm_root(code,weak),'reduced plate/tongue root section')
    # A 0.1 mm shave off the same face keeps the area above 174.8 (178.0 -> 175.8 mm²) but raises the stress: the
    # measured comparison with the parent must reject it.
    shaved=parts[code].cut(Part.makeBox(22,.1,16,V(-11,ATT['plate_front_y']-.1,4)))
    negative_stress=rejects(lambda:arm_root(code,shaved),'root stress above the parent scaled by the reach')
    # Add a horizontal shelf at the tip, growing sideways beyond the arm.
    # Its underside is outside all declared nut/lock bridge zones.
    shelf=Part.makeBox(6,4,2,V(9,parts[code].BoundBox.YMax-4,0))
    bad=print_pose(parts[code].fuse(shelf),code)
    points,triangles=bad.tessellate(.05)
    mesh=Mesh.Mesh([[points[i] for i in tri] for tri in triangles])
    negative_support=rejects(lambda:overhangs([code],{code:mesh}),'unplanned support area')
    return dict(stress=stress,negative_reach=negative_reach,negative_root_area=negative_area,
                negative_root_stress=negative_stress,negative_support=negative_support,
                negatives_note='negative_root_area is caught by the area check; negative_root_stress (a 0.1 mm shave '
                               'that keeps the area) by the measured comparison with the parent hook',
                positive_support='zero_support_except_declared_bridges checks the actual STL',
                root_thickened=False,
                stress_increase_percent=100*(stress['parent_comparison']['stress_mpa']/stress['parent_comparison']['parent_stress_mpa']-1),
                rationale='Same 22 x 9 floor and full tongue/plate (measured: the same root section as the parent); '
                          'the nominal stress rises with the measured reach. '
                          'No tested material allowable exists, so no safety factor or load rating is claimed.')


def preserved_exports():
    for path,digest in manifest['preserved_exports'].items():
        require(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest, ('preserved export changed',path))
    # Dropped variants must have neither exported files nor active manifest entries.
    for code in manifest['retired']:
        require(not (ROOT/'print/accessories'/f'{code}.stl').exists() and not (CAD/f'{code}.step').exists(),
                ('dropped variant still exported',code))
        require(code not in parts and not any(code in k for k in manifest['hardware']), ('dropped manifest entry',code))
    require(not [k for k in manifest['hardware'] if 'm3' in k], ('M3 clamp hardware left', list(manifest['hardware'])))
    for code in ('tile','peg','scoop'):
        require(not (ROOT/'print/accessories'/f'{code}.stl').exists(), ('retired STL',code))
        # retired parts are not in this repository at all (their STEPs went with the maintainer's notes, 2026-11-28)
        require(not (CAD/f'{code}.step').exists() and not (CAD/'archive'/f'{code}.step').exists(), ('retired STEP still here',code))
        require(code not in parts, ('retired manifest entry',code))
    return dict(unchanged=list(manifest['preserved_exports']),retired=['tile','peg','scoop'],
                dropped_variants=sorted(manifest['retired']),
                archive='cad/accessories/archive; inactive retired_tile_and_heads construction')



def locks():
    rows = {}
    for base, prefix in [('clamp-front', 'Clamp')]:
        axis=ATT['lock_y']
        nut,bolt=at_base('lock-nut',base),at_base('lock-bolt',base)
        bore = ref(prefix + '_lock_bore').BoundBox
        require(abs((bore.XMin + bore.XMax) / 2) < 1e-7, 'lock X')
        require(abs((bore.YMin + bore.YMax) / 2 - axis) < 1e-7, 'lock Y')
        require(abs(ref(prefix + '_head_recess').BoundBox.ZMax + 19) < 1e-7, 'lock bearing')
        paths = {'M3 head insertion': Part.makeCylinder(2.85, 83, V(0,axis,-102), V(0,0,1)),
                 'driver shaft': Part.makeCylinder(1.5, 80, V(0,axis,-102), V(0,0,1)),
                 '14 mm slim handle': Part.makeCylinder(7, 50, V(0,axis,-102), V(0,0,1))}
        head='hook-j'
        codes=[base,head,head+'-deep']+(['cover'] if base.startswith('clamp') else [])
        for path, tool in paths.items():
            for code in codes:
                require(volume(at_base(code,base), tool) < EPS, ('tool access', base, code, path))
            require(volume(ref('dowel'), tool) < EPS and volume(ref('wall'), tool) < EPS, ('context access', path))
        engagement = min(-7, nut.BoundBox.ZMax) - max(-19, nut.BoundBox.ZMin)
        require(engagement >= 2.3999, (base, 'nut engagement'))
        require(volume(parts[base], bolt) < EPS and volume(at_base(head,base), bolt) < EPS, 'bolt/plastic')
        head = Part.makeCylinder(2.75, 3, V(0, axis, -22), V(0, 0, 1))
        require(volume(moved(head, (0, 0, .05)), parts[base]) > .1, 'head bearing absent')
        rows[base] = dict(axis=[0, axis], parallel_to='z', bearing_z_mm=-19,
                          web_thickness_mm=5, full_nut_engagement_mm=engagement,
                          screw='ISO 4762 M3 x 12', tip_z_mm=-7,
                          tip_clearance_mm=1, straight_tool_diameter_mm=3,
                          straight_tool_length_mm=80, tool_path_clear=True,
                          screw_head_path_diameter_mm=5.7, handle_diameter_mm=14,
                          handle_z_mm=[-102,-52], handle_to_dowel_clearance_mm=paths['14 mm slim handle'].distToShape(ref('dowel'))[0])
    nut=metal['lock-nut']
    require(volume(parts['hook-j'], nut) < EPS, 'M3 seated interference')
    backward = volume(parts['hook-j'], moved(nut, (0,-.5,0)))
    require(backward > .01, ('M3 nut escapes during transfer', backward))
    raised_backward = volume(parts['hook-j'], moved(nut, (0,-.5,.2)))
    require(raised_backward > .01, 'M3 nut bypasses lip using vertical pocket clearance')
    require(volume(parts['hook-j'], moved(nut, (0,-.2,0))) > EPS, 'M3 slot permits excessive off-axis movement')
    retainer = ref('m3_retainer')
    height = print_pose(retainer,'hook-j').optimalBoundingBox().ZMin
    require(height >= .6, ('M3 retainer in first layers',height))
    ramps = [f for f in retainer.Faces if isinstance(f.Surface,Part.Plane)
             and abs(abs(f.normalAt(0,0).y)-math.sqrt(.5)) < 1e-6
             and abs(abs(f.normalAt(0,0).z)-math.sqrt(.5)) < 1e-6]
    require(len(ramps)==1 and ramps[0].Area > 3, 'M3 entry ramp must be 45 degrees across slot')
    rows['nut_retention'] = dict(backward_slide_mm=.5, backward_slide_collision_mm3=backward,
                                 raised_by_full_vertical_clearance_collision_mm3=raised_backward,
                                 free_backward_travel_mm=.1, retention='0.35 mm overlap lip with 45-degree entry ramp; press insertion required',
                                 minimum_print_height_mm=height, print_first_layer_rule_pass=True,
                                 entry_ramp_degrees=45, ramp_area_mm2=ramps[0].Area,
                                 physical_capture_verified=False, scope='Geometric capture only; insertion damage and printed retention require a physical test')
    return rows


def edge_island_vertices(mesh):
    # A downward boundary vertex with no lower neighbour starts above air.
    # Exclude vertices on upward-facing material (e.g. the plug/frame seam).
    # This catches zero-area edges missed by a downward-facet area threshold.
    # Adjacency is local: a cantilever cannot borrow support from the far end.
    points,triangles=mesh.Topology
    adjacent=[set() for _ in points]
    downward=[False]*len(points)
    upward=[False]*len(points)
    for ids in triangles:
        a,b,c=(points[i] for i in ids)
        normal=(b-a).cross(c-a)
        for i in ids:
            adjacent[i].update(j for j in ids if j!=i)
            if normal.z < -1e-5*normal.Length: downward[i]=True
            if normal.z > 1e-5*normal.Length: upward[i]=True
    return [p for i,p in enumerate(points) if p.z>.15 and downward[i] and not upward[i]
            and all(points[j].z>=p.z-1e-5 for j in adjacent[i])
            and any(points[j].z>p.z+1e-5 for j in adjacent[i])]

def overhangs(codes=None, mesh_overrides=None):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    # Geometric support zones, in assembly coordinates. Any unplanned surface
    # fails the gate; a nonempty prose declaration is not evidence of coverage.
    def zone(code, p):
        code=code.replace('-deep','')
        if code == 'clamp-rear':      # the shared pocket's two-layer stepped bridge: roof, strip, square
            reach = NP.POCKET_AF / math.sqrt(3) + .05
            for j in range(3):
                if abs(abs(p.x)-16.5) <= reach and abs(p.z) <= reach and abs(p.y-(refs['rear_nut']['roof']+j*NP.BRIDGE_LAYER)) < .01:
                    return f'nut pocket stepped roof, layer {j+1}'
        if code == 'clamp-front':
            if abs(p.x)<=3.151 and abs(p.y-ATT['lock_y'])<=3.151 and -19.001<=p.z<=-18.599:
                return 'stepped lock-recess ceiling'
        if code == 'hook-j':
            if abs(p.x)<=3.292 and 21.29-SETBACK<=p.y<=27.36-SETBACK and abs(p.z+8.2)<.001:
                return 'tongue nut-slot roof'
            if math.hypot(p.x,p.y-ATT['lock_y'])<=1.651 and abs(p.z+6)<.001:
                return 'tongue nut bore closure'
        if code == 'fit-coupon':
            if abs(p.x)<=3.292 and 41.29<=p.y<=47.36 and abs(p.z-5.8)<.001:
                return 'coupon tongue nut-slot roof'
            if math.hypot(p.x,p.y-44.5)<=1.651 and abs(p.z-8)<.001:
                return 'coupon tongue nut bore closure'
            if abs(p.x+24)<=3.151 and abs(p.y-64.5)<=3.151 and 3.999<=p.z<=4.401:
                return 'coupon stepped lock-recess ceiling'
        return None

    def assembly_point(point,rec):
        p=point-V(*rec['print_translation'])
        for axis,angle in reversed(list(zip((V(1,0,0),V(0,1,0),V(0,0,1)),rec['print_rotation']))):
            p=A.Rotation(axis,-angle).multVec(p)
        return p

    # Regression: an elevated triangular wedge has a 45-degree underside
    # (passes the facet slope test) but its six-mm bottom edge begins in air.
    wedge=Part.Face(Part.makePolygon([V(0,0,2),V(2,0,4),V(0,0,4),V(0,0,2)])).extrude(V(0,6,0))
    vertices,indices=wedge.tessellate(.05)
    fixture=Mesh.Mesh([[vertices[i] for i in tri] for tri in indices])
    require(edge_island_vertices(fixture), 'edge-island regression failed to detect floating 45-degree wedge')
    fixture.translate(0,0,-2)
    require(not edge_island_vertices(fixture), 'edge-island regression rejects bed-supported wedge')
    rows = {}
    for code in codes or manifest['parts']:
        rec = manifest['parts'][code]
        mesh = (mesh_overrides or {}).get(code) or Mesh.Mesh(str(ROOT / rec['stl']))
        areas = dict(flat_bridge_roofs=0., flat_cantilevers=0., sloped_below_45=0.)
        zones, footprints, uncovered = {}, {}, []
        bed_area, boundary_area = 0., 0.
        bevel_boundary_area = 0.
        # A conical bevel's two tessellated rims have different chord lengths.
        # Verify the underlying final face before classifying the resulting
        # sub-0.2-degree STL normal error as numerical (never as a bridge).
        bevel_faces=[]
        if code.startswith('cover'):
            for f in parts[code].Faces:
                if not (f.BoundBox.YMin>=ATT['plate_front_y']-.300001 and
                        f.BoundBox.YMax<=ATT['plate_front_y']+.000001):
                    continue
                u0,u1,v0,v1=f.ParameterRange
                normals=[f.normalAt(u0+(u1-u0)*a,v0+(v1-v0)*b).y
                         for a in (.05,.5,.95) for b in (.05,.5,.95)]
                if all(abs(n-math.sqrt(.5))<1e-6 for n in normals): bevel_faces.append(f)
        # Float32 STL coordinates perturb tiny triangles on an exact 45-degree
        # plane by up to 0.016 degrees. Keep that numerical band separate from
        # true support areas; native retaining ramps are independently gated.
        slope_limit = -math.sin(math.radians(45+.02))
        for facet in mesh.Facets:
            if facet.Normal.z < -.9999 and max(p[2] for p in facet.Points) < .0001:
                bed_area += facet.Area
            if max(p[2] for p in facet.Points) <= .15: continue
            if slope_limit <= facet.Normal.z < -math.sqrt(.5)-1e-6:
                boundary_area += facet.Area*abs(facet.Normal.z)
            if facet.Normal.z >= slope_limit: continue
            p = sum((V(*p) for p in facet.Points), V())/3 - V(*rec['print_translation'])
            for axis, angle in reversed(list(zip((V(1,0,0), V(0,1,0), V(0,0,1)),rec['print_rotation']))):
                p = A.Rotation(axis,-angle).multVec(p)
            label = zone(code,p)
            area = facet.Area * abs(facet.Normal.z)
            if bevel_faces and facet.Normal.z>=-math.sin(math.radians(45.2)):
                # All three vertices must lie on one exact 45-degree native
                # face; the centre may deviate by at most the mesh chord error.
                vertices=[Part.Vertex(assembly_point(V(*point),rec)) for point in facet.Points]
                if any(all(f.distToShape(v)[0]<.00002 for v in vertices) and
                       f.distToShape(Part.Vertex(p))[0]<.005 for f in bevel_faces):
                    bevel_boundary_area += area
                    continue
            kind = 'sloped_below_45' if facet.Normal.z >= -.9999 else (
                'flat_bridge_roofs' if label is not None else 'flat_cantilevers')
            areas[kind] += area
            if label is None: uncovered.append(area)
            else: zones[label] = zones.get(label,0.) + area
            if kind == 'flat_bridge_roofs':
                key = (label, round(sum(p[2] for p in facet.Points)/3,3))
                footprints.setdefault(key,[]).append(Polygon([(p[0],p[1]) for p in facet.Points]))
        require(sum(uncovered) < .01, (code,'unplanned support area',sum(uncovered)))
        islands=[assembly_point(p,rec) for p in edge_island_vertices(mesh)]
        unsupported=[list(p) for p in islands if zone(code,p) is None]
        require(not unsupported, (code,'edge islands outside declared bridges/supports',unsupported))
        roofs = []
        for (label,height), triangles in footprints.items():
            footprint = unary_union(triangles).buffer(.00001)
            polygons = [footprint] if footprint.geom_type == 'Polygon' else footprint.geoms
            for poly in polygons:
                if poly.area < .01: continue
                coords = list(poly.convex_hull.exterior.coords)
                rectangles = []
                for a,b in zip(coords,coords[1:]):
                    length = math.dist(a,b)
                    if length < 1e-9: continue
                    ux,uy = (b[0]-a[0])/length, (b[1]-a[1])/length
                    along = [x*ux+y*uy for x,y in coords]
                    across = [-x*uy+y*ux for x,y in coords]
                    width,height_span = max(along)-min(along),max(across)-min(across)
                    rectangles.append((width*height_span,min(width,height_span)))
                short = min(rectangles)[1]
                require(math.isfinite(short), (code,'non-finite bridge footprint'))
                roofs.append(dict(region=label, height_mm=height, area_mm2=poly.area,
                                  footprint_short_span_mm=short))
        require(areas['sloped_below_45'] < .01, (code,'sloped support area',areas['sloped_below_45']))
        require(all(r['footprint_short_span_mm']<=7.21 for r in roofs), (code,'bridge span',roofs))
        rows[code] = dict(edge_island_candidates=len(islands),unplanned_edge_islands=unsupported,
                          edge_island_regions=sorted({zone(code,p) for p in islands}),
                          edge_island_regression='Floating 45-degree wedge detected; bed-supported wedge clear',
                          projected_area_mm2=areas, support_regions_mm2=zones,
                          bridge_roof_footprints=roofs, bed_contact_area_mm2=bed_area,
                          normal_tolerance_degrees=.02, nominal_45_degree_boundary_area_mm2=boundary_area,
                          verified_curved_bed_bevel_tessellation_area_mm2=bevel_boundary_area,
                          bevel_tessellation_tolerance='Only exact native 45-degree bed bevel: all STL vertices within 0.00002 mm, centre within 0.005 mm, slope error <=0.2 degrees',
                          unplanned_area_mm2=sum(uncovered), support_free_except_declared_bridges=True,
                          method='STL vertex local minima with no upward-facing material, plus actual STL normals; flat roofs versus cantilevers versus slopes below 45 degrees, with 0.02 degree float32 normal tolerance recorded separately. Bed exclusion 0.15 mm. Roof footprint span is a geometric envelope, not a proven printable bridge.',
                          explicit_supports=rec['supports'])
    return rows


def frozen_dimensions():
    rows = {}
    for code in ('clamp-rear', 'clamp-front'):
        bounds = parts[code].optimalBoundingBox()
        require(abs(bounds.XLength - 46) < 1e-5 and abs(bounds.ZLength - 46) < 1e-5,
                (code, '46 mm circular envelope', bounds))
        rows[code] = dict(width_mm=bounds.XLength, height_mm=bounds.ZLength)
    for name in ('FrontUprightOutlineSketch','CoverOutlineSketch'):
        radii=sorted(round(g.Radius,6) for g in doc.getObject(name).Geometry if isinstance(g,Part.ArcOfCircle))
        require(radii==[4.,4.,23.], (name,'shared R4 skirt blends and R23 arc',radii))
    rim=doc.getObject('FrontOuterSoftEdge')
    require(rim.Base.Name=='FrontUprightBlank', 'round the fused disc/foot, not the disc alone')
    edges=[i+1 for i,e in enumerate(rim.Base.Shape.Edges) if e.BoundBox.YLength<.01 and not
           (e.BoundBox.ZLength<.01 and abs(e.CenterOfMass.z+23)<.01)]
    require(sorted(e[0] for e in rim.Edges)==edges and all(abs(e[1]-1.5)<1e-6 for e in rim.Edges),
            'R1.5 rim must cover the entire fused outline except the bed edges')
    foot_width = 24.
    for code in ('clamp-front',):
        require(manifest['parts'][code]['print_rotation']==[0,0,0], (code,'upright print pose'))
        feet = [f for f in parts[code].Faces if isinstance(f.Surface,Part.Plane)
                and f.BoundBox.ZLength<1e-6 and abs(f.BoundBox.ZMin+23)<1e-6]
        require(feet and abs(Part.makeCompound(feet).BoundBox.XLength-foot_width)<1e-5,
                (code,'24 mm flat at z=-23'))
        flanks = [f for f in parts[code].Faces if isinstance(f.Surface,Part.Plane)
                  and f.BoundBox.ZMin<-19.3 and f.BoundBox.ZLength>3
                  and abs(abs(f.normalAt(0,0).x)-math.sqrt(.5))<1e-6
                  and abs(f.normalAt(0,0).z+math.sqrt(.5))<1e-6]
        require(len(flanks)==2, (code,'two tangent 45 degree flanks'))
        rows[code].update(flat_width_mm=foot_width, bed_contact_area_mm2=sum(f.Area for f in feet),
                          flank_degrees=45, bed_corner='Sharp; vertical skirt then R4 blend to flank')
    plate=ref('hook_plate').BoundBox
    hook=parts['hook-j'].BoundBox
    require(abs(plate.XLength-22)<1e-6 and abs(plate.YLength-4)<1e-6, '22 x 4 back plate')
    require(abs(hook.XLength-22)<1e-6 and abs(hook.YMax-plate.YMax-35)<1e-6, '22 mm hook, 35 mm reach')
    require(manifest['parts']['hook-j']['print_rotation']==[0,0,0], 'upright hook')
    require(manifest['parts']['cover']['print_rotation']==[-90,0,0], 'face-down cover')
    require(abs(ref('dowel').BoundBox.YMin - ref('wall').BoundBox.YMax - SHARED['wall_gap']) < 1e-6, 'wall gap')
    axes = []
    for i, x in enumerate((-16.5, 16.5)):
        hole = doc.getObject(refs['rear_nut']['holes'][i])
        require(abs(hole.Placement.Base.x - x) < 1e-6, ('M4 axis', i))
        bolt = metal[f'clamp-bolt-{i}'].BoundBox
        nut = metal[f'clamp-nut-{i}'].BoundBox
        engagement = min(ATT['bolt_bearing_y'], nut.YMax) - max(bolt.YMin, nut.YMin)
        require(engagement >= 3.1999, ('M4 nut thread engagement', i))
        require(bolt.YMin > -21, ('M4 bolt wall clearance', i))
        axes.append(dict(x_mm=x, nut_engagement_mm=engagement, tip_wall_clearance_mm=bolt.YMin+21))
    return dict(parts=rows, wall_gap_mm=SHARED['wall_gap'], clamp_m4_axes=axes)


def clamp_front_depth_and_preload():
    old=Part.read(str(CAD/'archive/hooks-v5-r1-clamp-front.step'))
    new=parts['clamp-front']
    def crown(shape):
        # Unsymmetric bending of the actual middle YZ section, including the
        # lock recess, bore and receiver stop. Moment about Z, free about Y.
        faces=Part.makeFace(shape.slice(V(1,0,0),0),'Part::FaceMakerBullseye').Faces
        area=sum(f.Area for f in faces)
        cy=sum(f.Area*f.CenterOfMass.y for f in faces)/area
        cz=sum(f.Area*f.CenterOfMass.z for f in faces)/area
        iy=sum(f.MatrixOfInertia.A22+f.Area*(f.CenterOfMass.z-cz)**2 for f in faces)
        iz=sum(f.MatrixOfInertia.A33+f.Area*(f.CenterOfMass.y-cy)**2 for f in faces)
        cross=sum(-f.MatrixOfInertia.A23+f.Area*(f.CenterOfMass.y-cy)*(f.CenterOfMass.z-cz) for f in faces)
        effective=iz-cross*cross/iy
        points=[p for f in faces for w in f.Wires for p in w.discretize(Deflection=.01)]
        fibres=[1650*(p.y-cy-cross/iy*(p.z-cz))/effective for p in points]
        return dict(area_mm2=area,effective_second_moment_mm4=effective,
                    neutral_centroid_yz_mm=[cy,cz],stress_extremes_mpa=[min(fibres),max(fibres)])
    before,after=crown(old),crown(new)
    face=new.BoundBox.YMax
    floor=ref('Clamp_groove').BoundBox.YMin
    bore=doc.getObject('DowelClearance').Shape.BoundBox.YMax
    require(old.BoundBox.YMax-face>=4 and abs(face-ATT['face_y'])<1e-6, 'front setback')
    require(floor-bore>=4.8, ('critical actual web',floor-bore))
    require(abs(face-floor-7)<1e-6, 'preserved dovetail depth')
    bed=lambda s:sum(f.Area for f in s.Faces if isinstance(f.Surface,Part.Plane)
                    and f.BoundBox.ZLength<1e-6 and abs(f.BoundBox.ZMin+23)<1e-6)
    return dict(setback_mm=old.BoundBox.YMax-face,face_wall_y_mm=face+SHARED['dowel_wall_axis'],
                receiver_floor_wall_y_mm=floor+SHARED['dowel_wall_axis'],
                nominal_rod_to_floor_mm=floor-SHARED['dowel_diameter']/2,actual_bore_to_floor_web_mm=floor-bore,
                dovetail_depth_mm=face-floor,preload_per_bolt_n=100,middle_moment_n_mm=1650,
                model='33 mm simply-supported bolt span, 200 N point reaction at crown; actual unsymmetric x=0 section, same modulus before/after',
                before=before,after=after,crown_flexural_stiffness_ratio=after['effective_second_moment_mm4']/before['effective_second_moment_mm4'],
                maximum_nominal_stress_ratio=max(map(abs,after['stress_extremes_mpa']))/max(map(abs,before['stress_extremes_mpa'])),
                before_bed_area_mm2=bed(old),after_bed_area_mm2=bed(new),brim_recommended=True,
                limitation='Section EI comparison, not whole-clamp spring stiffness. Nominal beam stress excludes contact redistribution, stress concentrations, anisotropy and creep; no load rating.')


def editable():
    require(not [o.Name for o in doc.Objects if 'Invalid' in o.State], 'Invalid native objects')
    sheet = doc.getObject('Parameters'); cell = sheet.getCellFromAlias('DiscRadius')
    obj = doc.getObject(manifest['parts']['clamp-rear']['object'])
    original = obj.Shape.optimalBoundingBox().XLength
    try:
        sheet.set(cell, '23.5 mm'); doc.recompute()
        require(abs(obj.Shape.optimalBoundingBox().XLength - original - 1) < 1e-6, 'native edit did not propagate')
    finally:
        sheet.set(cell, '23 mm'); doc.recompute()
    return dict(native_objects=len(doc.Objects), radius_edit='23 -> 23.5 -> 23 mm, rear diameter changes 1 mm',
                sketches=len([o for o in doc.Objects if o.TypeId == 'Sketcher::SketchObject']))


if '--step-worker' in sys.argv:            # one step_differences() job: print it and stop
    codes = sys.argv[sys.argv.index('--step-worker') + 1].split(',')
    print('STEP-DIFFERENCES ' + json.dumps({code: step_difference(code) for code in codes}), flush=True)
    sys.exit(0)
for name, fn in [('printable_solids_closed_stls_print_poses', printables),
                 ('assembly_interference', interference),
                 ('rear_side_insertion_10mm_gap_90mm_pitch', insertion),
                 ('m4_nut_pocket_crush_ribs_grip_wall_and_old_pocket_rejected', nut_walls),
                 ('full_height_tongue_clearance_stop_and_extraction', dovetail),
                 ('m3_lock_engagement_retention_and_tool_access', locks),
                 ('cover_fit_and_removal_paths', cover_fit),
                 ('coupon_features_and_orientations', coupon_check),
                 ('coupon2_tighter_fits_labels_and_ramps', coupon2_check),
                 ('arm_root_section_and_layer_loading', arm_root),
                 ('zero_support_except_declared_bridges', overhangs),
                 ('frozen_dimensions_and_clamp_engagement', frozen_dimensions),
                 ('preserved_exports_and_retired_stls', preserved_exports),
                 ('clamp_front_depth_and_preload',clamp_front_depth_and_preload),
                 *[(f'{code}_interfaces',lambda code=code:deep_hook_interfaces(code)) for code in HOOKS if code.endswith('-deep')],
                 *[(f'{code}_continuous_lift',lambda code=code:deep_hook_extraction(code)) for code in HOOKS if code.endswith('-deep')],
                 *[(f'{code}_stress_and_support_negatives',lambda code=code:deep_hook_strength_and_support(code)) for code in HOOKS if code.endswith('-deep')],
                 ('native_editability', editable)]:
    check(name, fn)
passed = all(r['pass_'] for r in results.values())
report = dict(status='PASS' if passed else 'FAIL', checks=results, freecad_version=A.Version(),
              seconds=round(time.time() - T0, 1),
              native_model_sha256=hashlib.sha256((CAD / 'accessories.FCStd').read_bytes()).hexdigest(),
              build_source_sha256=manifest['build_source_sha256'],
              unverified=['Physical fit and nut retention', 'Bridge quality and layer adhesion',
                          'Wood grip, indentation and splitting', 'Load, creep and durability'],
              deferred=manifest['deferred'], deviations=manifest['deviations'],
              scope='Digital geometry only. Unprinted, untested, no load rating.')
import records  # noqa: E402  (the committed record without its timings; the whole run in out/records/)
print(records.say(CAD / 'checks.json', records.write(CAD / 'checks.json', report, ok=passed, commit=not FULL, allow_nan=False)), flush=True)
A.closeDocument(doc.Name)
print(json.dumps(dict(status=report['status'], failed=[k for k, r in results.items() if not r['pass_']],
                      seconds=report['seconds'])), flush=True)
sys.exit(0 if passed else 1)

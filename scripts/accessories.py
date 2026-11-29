"""Native editable ACCESSORIES model. Run with FreeCAD's bundled Python; no GUI.

All coordinates are clamp-local (wood axis x=y=0). Only accessories-owned
outputs are written. Native sketches, primitives and Boolean features remain
in the document; no imported mesh or frozen BREP is used for construction.

2026-10-29 (Andrey): M4 only and round only. The M3 clamp halves and covers and
the whole rectangular family (R8 clamp halves, covers, hook-j-rect and its deep
version) are dropped (RETIRED). The clamp-rear's captive M4 nuts sit in the
shared crush-rib pocket of scripts/nut_pocket.py (one NUT_GRIP for every part),
after the band wall support's first pocket printed loose.
"""
import json
import hashlib
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as A
import Part
import Sketcher  # noqa: F401 -- registers native Sketcher document object types
import MeshPart

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/accessories'
PRINT = ROOT / 'print/accessories'
DRAW = ROOT / 'drawings/accessories'

# SHARED FRAME CONSTANTS come from scripts/params.py, the single source for the
# frame and accessory builders. integrate.py checks that both agree.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from params import (DOWEL_D as DOWEL_DIAMETER, WALL_GAP,  # noqa: E402
                    AXIS_Y as DOWEL_WALL_AXIS, PITCH as DOWEL_PITCH, PRINT_ALLOWANCE)
import nut_pocket as NP  # noqa: E402
import stable_export as SE  # noqa: E402
PARAMS_SOURCE = Path(__file__).resolve().parent / 'params.py'
NUT_POCKET_SOURCE = Path(__file__).resolve().parent / 'nut_pocket.py'

P = dict(DiscRadius=23., RearBack=-15.5, RearFront=-6.5, FrontBack=-5.3,
         ReceiverFace=28., TileBack=28.3, TileFront=32.3, BoltX=16.5,
         BoreRadius=11.15, RibRadius=.6, RibCentreRadius=11.4,
         TongueBottom=-14., TongueTop=23., LockY=24.5, LockBearing=-19.,
         M4Clearance=4.3, M3Clearance=3.3, PegProjection=43.)
# Construction datums in P retain the original coupon coordinates.
# The attachment manifest records the placed clamp datums after this setback.
RECEIVER_WEB_THICKNESS = 4.85  # actual bore-to-receiver floor, retained after print test
FRONT_SETBACK = 21. - P['BoreRadius'] - RECEIVER_WEB_THICKNESS
CLAMP_BOLT_LENGTH = 30.0   # under-head length; both M4 and M3
# Andrey's current coupon-2 pick is pair 3. Switching this one number to 0.00
# selects pair 4, including its two short ramped 0.15 mm ribs automatically.
HOOK_FLANK_CLEARANCE = -.05  # -0.05: plain press fit; 0.00: ribbed fit
HOOK_FLANK_RIB_CRUSH = .15 if HOOK_FLANK_CLEARANCE == 0. else 0.
COVER_PLUG_CRUSH = .25     # radial interference into the house socket, mm
CLAMP_TIGHTENING_NOTE = 'Tighten clamp bolts snug only: about 0.2 N m is already near the printed-plastic limit at the 4.85 mm web.'
LOCK_TOOL_NOTE = 'M3 lock: 2.5 mm L-key or precision driver; straight driver shaft 80 mm long, diameter 3 mm, handle <= diameter 14 mm. Snug lock only.'

V = A.Vector
# Frozen exports (written once, then kept byte for byte). The clamp-rear left this list on 2026-10-29: its nut pockets
# changed (scripts/nut_pocket.py), so it is rebuilt like every other part.
PRESERVED_EXPORTS = {'print/accessories/fit-coupon.stl': '8d250232300c419cc45aa50c24a837e465b7ac5530f59031fe7e2dbb82fa73b4', 'cad/accessories/fit-coupon.step': 'a069d349b258e7760bfc39ecc678702412483d7c9e3cc96f595f2f331ca1b5b6'}
PRESERVED_EXPORTS.update({'print/accessories/fit-coupon-2.stl': 'a5988e62282b9ad7f880c4ae3616dd269aa1848bac4703060c3949a2df20ea51', 'cad/accessories/fit-coupon-2.step': '7c6d5889db6c2ce19825f8c00152fc2eb2fcbccda014f7928b50741b2ab95095'})



# Shared with wall_clamp.py: assembly X/Z coordinates, no document state.
SUPPORT_FREE_OUTLINE = dict(radius=23., flat_half_width=12., bottom_z=-23.,
                            skirt_blend_radius=4., flank_degrees=45., rim_radius=1.5)


def support_free_outline_segments():
    """Return native line/three-point-arc segments for the common X/Z outline.

    Flat x=+-12, z=-23; sharp bed edge. The theoretical skirt/flank
    intersection is z=-20.526912. R4 tangent points are (12,-22.183766)
    and (13.171573,-19.355339), mirrored left; all undersides are >=45 deg.
    Consumers extrude this wire, then round the depth rims if required.
    """
    c = SUPPORT_FREE_OUTLINE
    r, half, blend = c['radius'], c['flat_half_width'], c['skirt_blend_radius']
    t = r / math.sqrt(2)
    centre_x = half + blend
    skirt_z = centre_x - 2*t - blend*math.sqrt(2)
    tangent = (centre_x-blend/math.sqrt(2), skirt_z+blend/math.sqrt(2))
    mid = (centre_x-blend*math.cos(math.pi/8), skirt_z+blend*math.sin(math.pi/8))
    return [[(-half,c['bottom_z']),(half,c['bottom_z'])],
            [(half,c['bottom_z']),(half,skirt_z)],
            [(half,skirt_z),mid,tangent], [tangent,(t,-t)],
            [(t,-t),(0,r),(-t,-t)],
            [(-t,-t),(-tangent[0],tangent[1])],
            [(-tangent[0],tangent[1]),(-mid[0],mid[1]),(-half,skirt_z)],
            [(-half,skirt_z),(-half,c['bottom_z'])]]


_DROP_M3 = 'dropped 2026-10-29 (Andrey): M4 only, no M3 clamp versions'
_DROP_RECT = 'dropped 2026-10-29 (Andrey): no rectangular accessories, the round clamp and hooks stay'
RETIRED = {**{c: _DROP_M3 for c in ('clamp-front-m3', 'clamp-rear-m3', 'cover-m3')},
           **{c: _DROP_RECT for c in ('clamp-front-rect', 'clamp-rear-rect', 'cover-rect', 'clamp-front-rect-m3',
                                      'clamp-rear-rect-m3', 'cover-rect-m3', 'hook-j-rect', 'hook-j-rect-deep')},
           'screw-base': 'dropped 2026-10-31 (owner): accessories use the hook clamp'}


def build():
    for path in (CAD, PRINT, DRAW):
        path.mkdir(parents=True, exist_ok=True)
    if A.ActiveDocument:
        A.closeDocument(A.ActiveDocument.Name)
    doc = A.newDocument('DowelAccessories')
    doc.Label = 'Dowel wall hooks v5 — integral J hook and friction cover'
    doc.Comment = 'UNPRINTED / UNTESTED / NO LOAD RATING. Dimensions in mm.'
    SE.set_licence(doc)                         # CC BY 4.0 (stable_export.py)
    sheet = doc.addObject('Spreadsheet::Sheet', 'Parameters')
    sheet.set('A1', 'Accessory parameter'); sheet.set('B1', 'mm')
    for row, (key, val) in enumerate(P.items(), 2):
        sheet.set(f'A{row}', key); sheet.set(f'B{row}', f'{val} mm')
        sheet.setAlias(f'B{row}', key)
    construction = doc.addObject('App::DocumentObjectGroup', 'Construction')
    masters = doc.addObject('App::DocumentObjectGroup', 'PrintableParts')
    hardware = doc.addObject('App::DocumentObjectGroup', 'Hardware')
    context = doc.addObject('App::DocumentObjectGroup', 'Context')
    parts, metal, refs = {}, {}, {}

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

    def fuse(name, objects):
        o = init('Part::MultiFuse', name)
        o.Shapes = objects; o.Refine = True
        return o

    def profile(name, segments, xyz=(0, 0, 0), u=(1, 0, 0), v=(0, 1, 0)):
        sk = init('Sketcher::SketchObject', name)
        for points in segments:
            if len(points) == 2:
                g = Part.LineSegment(V(*points[0], 0), V(*points[1], 0))
            elif len(points) == 3:
                g = Part.Arc(*[V(*p, 0) for p in points])
            else:
                g = Part.BSplineCurve()
                g.buildFromPolesMultsKnots([V(*p, 0) for p in points], [4, 4], [0., 1.], False, 3)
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

    def register(code, o, rotation, support, label, solids=1):
        if code.startswith('clamp-front'):
            support += ' ' + CLAMP_TIGHTENING_NOTE + ' ' + LOCK_TOOL_NOTE
        elif code.startswith('hook-j'):
            support += ' ' + LOCK_TOOL_NOTE
        doc.recompute()
        assert o.Shape.isValid() and len(o.Shape.Solids) == solids, (code, len(o.Shape.Solids))
        masters.addObject(o); o.Label = label
        for key, value in [('PartCode', code), ('PrintSupports', support)]:
            o.addProperty('App::PropertyString', key, 'Manufacturing'); setattr(o, key, value)
        parts[code] = dict(object=o.Name, label=label, print_rotation=rotation, supports=support, solids=solids)
        return o

    def steel(code, o, label):
        hardware.addObject(o); o.Label = label
        metal[code] = dict(object=o.Name, label=label)
        return o

    def key_ribs(code, body, direction):
        # Alternate rib ends to load both rotation directions. At the ISO 4035
        # minimum 11.05 across-corners, a 10 AF flat ends at +/-2.351 mm:
        # +/-3 mm would contact the relieved corner instead of the flat.
        # Ribs provide centring, friction and crush resistance, not a rigid
        # angular stop. The tile/Peg ribs print vertically; the Scoop's four
        # side-flat ridges retain 45-degree undersides and R0.1 tips.
        ribs = []
        angles = (60,120,240,300) if code == 'scoop' else (0,60,120,180,240,300)
        axis = V(0,direction,0)
        for i,angle in enumerate(angles):
            a = math.radians(angle); radial = V(math.cos(a),0,math.sin(a))
            along_flat = V(-math.sin(a),0,math.cos(a))
            offset = 2.25 if i%2 == 0 else -2.25
            centre = V(0,32.3,0) + radial*5.25 + along_flat*offset
            if code == 'scoop':
                # A rounded 90-degree tip at exactly 4.85 mm from the axis
                # gives 0.15 mm interference with a nominal 10 AF nut.
                tip_radius = 4.85 - .1*(math.sqrt(2)*abs(radial.z)-1)
                tip = radial*tip_radius + along_flat*offset; side = 1 if tip.z>0 else -1
                rib = polygon(f'{code}KeyRidge{i}',
                    [(tip.z,tip.x),(tip.z+side*.9,tip.x-.9),(tip.z+side*.9,tip.x+.9)],
                    (0,32.3,0),(0,0,1),(1,0,0),1.9)
                rib = fillet(f'{code}KeyRoundedTip{i}',rib,.1,
                    lambda e: e.BoundBox.YLength>1.89 and abs(e.CenterOfMass.x-tip.x)<.01 and abs(e.CenterOfMass.z-tip.z)<.01)
            else:
                rib = cyl(f'{code}KeyRibStem{i}',.4,1.9,tuple(centre),tuple(axis))
            tangent = radial.cross(axis)
            # At the mouth the ramp clears the nut; at 0.3 mm depth it joins
            # the full rib. Its plane remains exactly 45 degrees to the axis.
            lead = polygon(f'{code}KeyEntryTool{i}',[(-.6,-.1),(0,-.1),(-.6,.5)],
                tuple(centre-tangent*1.5),tuple(radial),tuple(axis),3.)
            ribs.append(cut(f'{code}KeyRampedRib{i}',rib,lead))
        retainer = fuse(code+'KeyCrushRibs',ribs)
        refs.setdefault('key_retainers',{})[code] = retainer.Name
        refs.setdefault('key_ribs',{})[code] = [r.Name for r in ribs]
        return fuse(code+'KeyRetained',[body,retainer])

    bore = cyl('DowelClearance', 'Parameters.BoreRadius', 70, (0, 0, -35), (0, 0, 1))
    rear_blank = cyl('RearDisc', 'Parameters.DiscRadius', 9, (0, -15.5, 0))
    rear_soft = fillet('RearFrontSoftRim', rear_blank, 1.5,
                       lambda e: e.BoundBox.YLength < .01 and e.BoundBox.YMin > -7)
    rear = cut('RearSmoothSaddle', rear_soft, bore)
    ribs = []
    for i, z in enumerate((-10, 0, 10)):
        tor = init('Part::Torus', f'CrossRib{i}')
        tor.Radius1 = 11.4; tor.Radius2 = .6; tor.Angle1 = -180; tor.Angle2 = 180; tor.Angle3 = 360
        tor.Placement.Base = V(0, 0, z); ribs.append(tor)
    for i, x in enumerate((-5.7, 5.7)):
        y = -11.4 * math.sqrt(3) / 2
        ribs.append(cyl(f'LongRib{i}', .6, 28, (x, y, -14), (0, 0, 1)))
        for j, z in enumerate((-14, 14)):
            s = init('Part::Sphere', f'RibEnd{i}{j}'); s.Radius = .6; s.Placement.Base = V(x, y, z); ribs.append(s)
    rib_shape = common('LimitedCrossedRibs', fuse('CrossedRibs', ribs), rear_blank)
    refs['ribs'] = rib_shape.Name
    rear = fuse('RibbedRear', [rear, rib_shape])
    # The captive M4 nuts: the shared crush-rib pocket (scripts/nut_pocket.py), loaded from the back face; the roof at
    # y -11.9 (9.1 from the wall, as the band wall support) is the nut's seat, 0.4 inside the back face.
    helpers = SimpleNamespace(A=A, V=V, init=init, cyl=cyl, box=box, cut=cut, common=common, fuse=fuse,
                              polygon=polygon, hexagon=hexagon, fillet=fillet)
    rear, rear_nut = NP.build(helpers, 'Rear', rear, (-16.5, 16.5), mouth=-15.5, roof=-11.9, entry=-6.5)
    refs['rear_nut'] = rear_nut
    register('clamp-rear', rear, [90, 0, 0],
             'Back face on bed; support-free except the nut-pocket roofs (two-layer stepped bridges). Press each M4 nut in from the back face (or pull it in with the bolt) onto its roof over the three crush ribs.',
             f'Round rear saddle — 9 mm / crossed ribs / rear-loaded captive M4 nuts on {NP.NUT_GRIP:g} mm crush ribs')

    # The clamp receiver shares its interface with the fit coupons.
    def receiver(name, base, upright=False):
        dy = -FRONT_SETBACK if name == 'Clamp' else 0.
        groove = polygon(name + 'Dovetail', [(x,y+dy) for x,y in [(-8,21),(8,21),(5,28),(5,31),(-5,31),(-5,28)]],
                         (0, 0, -14), (1, 0, 0), (0, 1, 0), 40)
        base = cut(name + 'Grooved', base, groove)
        lock = cyl(name + 'LockBore', 1.65, 18, (0, 24.5+dy, -27), (0, 0, 1))
        base = cut(name + 'LockDrilled', base, lock)
        access = cyl(name + 'LockHeadRecess', 3.15, 15, (0, 24.5+dy, -34), (0, 0, 1))
        base = cut(name + 'LockBearingWeb', base, access)
        if upright:
            # Two-layer stepped bridge: first bridge along Y over the recess,
            # then along X over a square. Bearing stays exactly z=-19. No
            # sacrificial skin obstructs the nominal 3.3 mm lock bore.
            slot = box(name + 'LockBridgeSlot', (3.3, 6.3, .2), (-1.65, 21.35+dy, -19))
            square = box(name + 'LockBridgeSquare', (3.3, 3.3, .2), (-1.65, 22.85+dy, -18.8))
            base = cut(name + 'SteppedLockCeiling', base, fuse(name + 'BridgeTools', [slot, square]))
        refs[name + '_groove'] = groove.Name
        refs[name + '_lock_bore'] = lock.Name
        refs[name + '_head_recess'] = access.Name
        return base

    def house(name, radius, length, xyz):
        # Round lower 270 degrees, tangent 45-degree roof; axis +Y.
        q = radius / math.sqrt(2)
        sk = profile(name + 'Sketch', [[(-q, q), (0, -radius), (q, q)],
                     [(q, q), (0, radius * math.sqrt(2))],
                     [(0, radius * math.sqrt(2)), (-q, q)]],
                     xyz, (1, 0, 0), (0, 0, 1))
        # Sketch normal is -Y, so start at the far end.
        sk.Placement.Base.y += length
        return extrude(name, sk, length)

    def upright_outline(name, y, depth, rounded_bed_corners=True):
        # Keep the existing signature for callers. Both legacy argument values
        # now use the shared skirt outline; the bed corners are always sharp.
        sk = profile(name + 'Sketch', support_free_outline_segments(),
                     (0,y+depth,0), (1,0,0), (0,0,1))
        return extrude(name, sk, depth)

    lower = upright_outline('FrontUprightOutline', -5.3, 33.3-FRONT_SETBACK)
    lower = common('FrontLowerFoot', lower, box('FrontLowerWindow', (60,40,9), (-30,-6,-23)))
    front = cyl('FrontDisc', 'Parameters.DiscRadius', 33.3-FRONT_SETBACK, (0,-5.3,0))
    front = fuse('FrontUprightBlank', [front, lower])
    front = fillet('FrontOuterSoftEdge', front, 1.5, lambda e:
                   e.BoundBox.YLength < .01 and not
                   (e.BoundBox.ZLength < .01 and abs(e.CenterOfMass.z+23)<.01))
    front = cut('FrontSmoothSaddle', front, bore)
    front = cut('Front23mmEntry', front, box('FrontEntryTool', (23, 7, 60), (-11.5, -6, -30)))
    for i, x in enumerate((-16.5, 16.5)):
        front = cut(f'FrontM4Through{i}', front, house(f'FrontM4Tool{i}', 2.15, 36, (x, -6, 0)))
        front = cut(f'FrontCounterbore{i}', front, house(f'FrontHeadTool{i}', 3.75, 11, (x, 19.4-FRONT_SETBACK, 0)))
    front = receiver('Clamp', front, upright=True)
    register('clamp-front', front, [0, 0, 0],
             'Upright on z=-23 flat; use a brim for the narrow rear legs. Qualify the stepped 6.3 mm lock-recess bridge on the coupon.',
             'Upright front saddle — 45 degree flanks / house holes / top-entry receiver')

    # Retired tile / peg / scoop construction is retained, but never called or
    # exported. This historical path also preserves the old key/insert details.
    def retired_tile_and_heads():
        tile = cyl('TileDisc', 'Parameters.DiscRadius', 4, (0, 28.3, 0))
        tile = fillet('TileSoftRim', tile, 1.4, lambda e: e.BoundBox.YLength < .01)
        tongue_points = [(-7.5714286, 21.3), (7.5714286, 21.3), (4.5714286, 28.3), (-4.5714286, 28.3)]
        tongue = polygon('Tongue26mm', tongue_points, (0, 0, -14), (1, 0, 0), (0, 1, 0), 26)
        refs['tongue_blank'] = tongue.Name
        tile = fuse('TileAndTongue', [tile, tongue])
        # Decorative filler above the fixed mating tongue, inset 0.5 mm normal
        # to the receiver walls. The tile remains freely liftable from either base.
        inset = .5 * math.sqrt(58) / 7
        cap_points = [(-8 + 3*.5/7 + inset, 21.5), (8 - 3*.5/7 - inset, 21.5),
                      (5 - 3*.3/7 - inset, 28.3), (-5 + 3*.3/7 + inset, 28.3)]
        filler = polygon('CosmeticGrooveFiller', cap_points, (0, 0, 12.5), (1, 0, 0), (0, 1, 0), 11)
        filler = common('RoundedFillerTop', filler, cyl('FillerRimLimit', 22.5, 8, (0, 21, 0)))
        refs['cosmetic_filler'] = filler.Name
        tile = fuse('TileWithTopFiller', [tile, filler])
        tile = cut('TileKeySocket', tile, hexagon('HeadKeySocket', 10.25, 1.9, (0, 30.5, 0)))
        tile = key_ribs('tile',tile,-1)
        tile = cut('TileM4Bore', tile, cyl('HeadScrewClearance', 2.15, 20, (0, 20, 0)))
        tile = cut('TileM4HeadSeat', tile, cyl('HeadScrewCounterbore', 3.75, 6, (0, 20, 0)))
        tile = cut('TileM3Bore', tile, cyl('TongueLockClearance', 1.65, 9, (0, 24.5, -15), (0, 0, 1)))
        nut3 = hexagon('TongueNutPocket', 5.7, 2.8, (0, 24.5, -11), (0, 0, 1), 0)
        load3 = box('TongueNutRearLoading', (6.5817931, 5, 2.8), (-3.29089655, 19.5, -11))
        tile = cut('TileCaptiveM3Nut', tile, fuse('M3PocketAndLoading', [nut3, load3]))
        lip3 = polygon('M3SlotRetainingRamp', [(21.3,-11), (21.65,-11),
                       (21.65,-10.45), (21.3,-10.8)], (-3.29,0,0), (0,1,0), (0,0,1), 6.58)
        refs['m3_retainer'] = lip3.Name
        tile = fuse('TileRetainedM3', [tile, lip3])
        register('tile', tile, [-90, 0, 0],
                 'Decorative face directly on bed. Bridge or support the recessed key roof, M3 slot/bore and cosmetic-filler lip; local support at the lower rim round. Preserve key crush ribs, M3 ramp and tongue stop.',
                 'Full-face tile — v1 26 mm tongue / captive M3 / keyed M4 head')

        def head_fixings(name, body):
            # A retained ISO 4035 M6 thin nut keys two ribbed sockets. Both mating planes
            # stay flat: tile face and Peg bearing root each sit on the print bed.
            body = cut(name + 'KeySocket', body, hexagon(name + 'KeySocketTool', 10.25, 1.9, (0,32.2,0)))
            body = key_ribs(name.lower(),body,1)
            # Short heat-set insert, installed from the rear before bolting to tile.
            body = cut(name + 'InsertBore', body, cyl(name + 'InsertPilot', 2.8, 4.5, (0, 34.8, 0)))
            body = cut(name + 'InsertLeadIn', body, cyl(name + 'InsertLeadInTool', 3.25, 2.6, (0, 32.2, 0)))
            return body

        peg_segments = [
            [(0, 32.3), (10.5, 32.3)],
            [(10.5, 32.3), (10.5, 36.3), (6.7, 38.8), (6.7, 44.3)],
            [(6.7, 44.3), (6.7, 50.3), (7., 57.3), (7., 61.3)],
            [(7., 61.3), (7., 63.3), (12.5, 66.8), (12.5, 69.3)],
            [(12.5, 69.3), (12.5, 73.3), (7., 75.3), (0, 75.3)],
            [(0, 75.3), (0, 32.3)]]
        pg = profile('PegTurnedProfile', peg_segments)
        peg = init('Part::Revolution', 'PegTurnedBody'); peg.Source = pg
        peg.Axis = V(0, 1, 0); peg.Base = V(0, 0, 0); peg.Angle = 360; peg.Solid = True
        peg = head_fixings('Peg', peg)
        register('peg', peg, [90, 0, 0],
                 'Flat root directly on bed, axis vertical. Bridge/support the recessed key and insert roofs; preserve the vertical key ribs. No support on the bearing root, visible mushroom or waist. Brim recommended.',
                 'Peg — Shaker silhouette / 25 mm crown / 43 mm projection')

        # One constant-width soft profile: the root encloses the insert without
        # a second boss. The longer nose preserves a measured ~36 mm clear throat.
        scoop_segments = [
            [(32.3, 8), (50.3, 8), (38.3, -12), (57.3, -12)],
            [(57.3, -12), (71.8, -12), (80.3, -8.5), (80.3, -1.5)],
            [(80.3, -1.5), (80.3, 4.5), (89.3, 4.5), (89.3, -1.5)],
            [(89.3, -1.5), (89.3, -15.5), (77.3, -21), (57.3, -21)],
            [(57.3, -21), (42.3, -21), (35.3, -8), (32.3, -8)],
            [(32.3, -8), (32.3, 8)]]
        scoop = extrude('ScoopProfileExtruded', profile('ScoopSoftProfile', scoop_segments,
                        (-11, 0, 0), (0, 1, 0), (0, 0, 1)), 22)
        scoop = fillet('ScoopR36Edges', scoop, 3.6, lambda e: e.BoundBox.XLength < .01)
        scoop = head_fixings('Scoop', scoop)
        register('scoop', scoop, [0, -90, 0],
                 'Flat side directly on bed, layers along the arm. Support the lower R3.6 edge round, horizontal key socket roof and insert cavity; preserve the side-flat key ridges. The root bearing plane is vertical and needs no support. Use a brim around the side footprint.',
                 'Scoop — 22 mm wide / 9 mm bowl / R3.6 / 36 mm clear throat')

    def tongue_blank(name, clearance, height=40, rounded=True):
        # Receiver flank: 7*x + 3*y = 119. Offset by normal distance,
        # independently of the 0.3 mm floor clearance and face stand-off.
        inset = clearance * math.sqrt(58) / 7
        rear_x = 8 - 3*.3/7 - inset
        front_x = 5 - 3*.3/7 - inset
        points = [(-rear_x, 21.3), (rear_x, 21.3),
                  (front_x, 28.3), (-front_x, 28.3)]
        tongue = polygon(name + 'Prism', points, (0, 0, -14), (1, 0, 0), (0, 1, 0), height)
        if rounded:
            tongue = common(name + 'TopArc', tongue, cyl(name + 'ArcTool', 23, 8, (0, 21, 0)))
        doc.recompute()
        edges = [(i+1, .4, .4) for i, e in enumerate(tongue.Shape.Edges)
                 if abs(e.BoundBox.ZMin+14) < 1e-6 and e.BoundBox.ZLength < 1e-6]
        chamfer = init('Part::Chamfer', name + 'BottomChamfer')
        chamfer.Base = tongue; chamfer.Edges = edges
        doc.recompute()
        assert chamfer.Shape.isValid(), name
        return chamfer

    def captive_nut(name, body):
        body = cut(name + 'LockBore', body, cyl(name + 'LockTool', 1.65, 9,
                   (0, 24.5, -15), (0, 0, 1)))
        pocket = hexagon(name + 'NutPocket', 5.7, 2.8, (0, 24.5, -11), (0, 0, 1), 0)
        slot = box(name + 'NutLoading', (6.5817931, 5, 2.8), (-3.29089655, 19.5, -11))
        body = cut(name + 'PocketCut', body, fuse(name + 'NutTools', [pocket, slot]))
        ramp = polygon(name + 'NutRamp', [(21.3, -11), (21.65, -11),
                       (21.65, -10.45), (21.3, -10.8)],
                       (-3.29, 0, 0), (0, 1, 0), (0, 0, 1), 6.58)
        return fuse(name + 'NutRetained', [body, ramp]), ramp

    tongue = tongue_blank('HookTongue', HOOK_FLANK_CLEARANCE)
    refs['tongue_blank'] = tongue.Name
    flank_ribs=[]
    for side in ((-1,1) if HOOK_FLANK_RIB_CRUSH else ()):
        normal=V(side*7/math.sqrt(58),3/math.sqrt(58),0)
        centre=V(side*6.5,24.5,0)-normal*(.3-HOOK_FLANK_RIB_CRUSH)
        name=f'HookFlankRib{side+1}'
        stem=cyl(name+'Stem',.3,2.5,(centre.x,centre.y,-13.3),(0,0,1))
        lead=init('Part::Cone',name+'Lead')
        lead.Radius1=.1; lead.Radius2=.3; lead.Height=.3
        lead.Placement.Base=V(centre.x,centre.y,-13.6)
        flank_ribs.append(fuse(name,[stem,lead]))
    if flank_ribs:
        refs['hook_fit_contact']=fuse('HookFlankRibs',flank_ribs).Name
        tongue=fuse('HookRibbedTongue',[tongue,*flank_ribs])
    else:
        assert HOOK_FLANK_CLEARANCE < 0, 'Select -0.05 plain or 0.00 ribbed fit'
        nominal=tongue_blank('HookNominalTongue',0.)
        refs['hook_fit_contact']=cut('HookPressFitAllowance',tongue,nominal).Name
    plate = common('HookPlate', box('HookPlateStock', (22, 4, 40), (-11, 28.3, -14)),
                   cyl('HookPlateTopArc', 23, 4, (0, 28.3, 0)))
    refs['hook_plate'] = plate.Name
    # 35 mm reach; a 9 mm arm floor. All outward-growing lower edges are
    # vertical or 45 degrees. The integral root starts at the tongue face.
    root_r = 10.
    arm = extrude('HookArm', profile('HookArmSketch', [
        [(28.3,-14),(62.3,-14)], [(62.3,-14),(67.3,-9)],
        [(67.3,-9),(67.3,3)], [(67.3,3),(64.3,6),(61.3,3)],
        [(61.3,3),(61.3,-1)], [(61.3,-1),(57.3,-5)],
        [(57.3,-5),(42.3,-5)],
        [(42.3,-5),(42.3-root_r/math.sqrt(2),5-root_r/math.sqrt(2)),(32.3,5)],
        [(32.3,5),(28.3,5)], [(28.3,5),(28.3,-14)]],
        (-11,0,0), (0,1,0), (0,0,1)), 22)
    hook = fuse('HookIntegralRoot', [tongue, plate, arm])
    refs['hook_arm'] = arm.Name
    hook, ramp = captive_nut('Hook', hook)
    refs['m3_retainer'] = ramp.Name
    register('hook-j', hook, [0, 0, 0],
             'Upright, tongue and flat arm bottom on the bed. Qualify 6.58 mm nut-slot roof and its bore closure on coupon.',
             'Integral J hook — 22 mm plate / full-height tongue / 35 mm reach')

    def friction_plug_variant(name, x, recess_radius, crush):
        core = house(name + 'Core', recess_radius-.2, 3.5, (x,24.5,0))
        ribs = []
        for j, angle in enumerate((0,180,270)):
            a = math.radians(angle)
            radius = recess_radius + crush - .35
            centre = (x+radius*math.cos(a),24.9,radius*math.sin(a))
            ribs.append(cyl(name+f'Rib{j}',.35,3.2,centre))
            lead = init('Part::Cone',name+f'Lead{j}')
            # A small flat lead tip overlaps the core, avoiding an exact
            # cone-apex tangent that STEP cannot round-trip after placement.
            lead.Radius1 = .15; lead.Radius2 = .35; lead.Height = .4
            lead.Placement = A.Placement(V(centre[0],24.5,centre[2]), A.Rotation(V(0,0,1),V(0,1,0)))
            ribs.append(lead)
        rib_set = fuse(name+'Ribs',ribs)
        return fuse(name,[core,rib_set]),rib_set

    def friction_plug(name, x):
        return friction_plug_variant(name,x,3.75,COVER_PLUG_CRUSH)

    cover = upright_outline('CoverOutline',28.,4.3)
    cover = cut('CoverOpenTop',cover,box('CoverHookSeam',(22.6,6,50),(-11.3,27.9,-14.3)))
    tip_r, tip_flat = .2, 1.2
    tip_z = tip_r + math.sqrt((23-tip_r)**2-(11.3+tip_r+tip_flat)**2)
    cover = common('CoverTruncatedTips',cover,box('CoverTipLimit',(60,6,tip_z+23),(-30,27.9,-23)))
    doc.recompute()
    chamfer=init('Part::Chamfer','CoverBedFaceChamfer')
    chamfer.Base=cover
    chamfer.Edges=[(i+1,.3,.3) for i,e in enumerate(cover.Shape.Edges)
                   if e.BoundBox.YLength<1e-6 and abs(e.CenterOfMass.y-32.3)<1e-6]
    cover=fillet('CoverTipRounds',chamfer,tip_r,lambda e:
                  e.BoundBox.YLength>3.99 and abs(e.CenterOfMass.z-tip_z)<1e-5)
    refs['cover_frame'] = cover.Name
    frame = cover
    for code, prefix, radius in [('cover','CoverPlug',3.75)]:
        cover = frame
        plugs, plug_ribs = [], []
        for i,x in enumerate((-16.5,16.5)):
            plug,ribs = friction_plug_variant(prefix+str(i),x,radius,COVER_PLUG_CRUSH)
            plugs.append(plug); plug_ribs.append(ribs)
        refs[code+'_plugs'] = [p.Name for p in plugs]
        refs[code+'_ribs'] = fuse(prefix+'FrictionRibs',plug_ribs).Name
        # Retain the primitive-by-primitive union: OCC fails when refined,
        # pre-fused tangent rib/cone seams are joined at the seating plane.
        for i in range(2):
            for suffix in ['Core']+[f'{kind}{j}' for j in range(3) for kind in ('Rib','Lead')]:
                cover = fuse(prefix+f'Union{i}{suffix}',[cover,doc.getObject(prefix+str(i)+suffix)])
                cover.Refine = False
        register(code,cover,[-90,0,0],
                 f'Face y={32.3-FRONT_SETBACK:g} on bed, plugs up. Press rear face onto clamp face y={28-FRONT_SETBACK:g}; 0.3 mm bed bevel.',
                 f'Open-top U cover — positive 4.3 mm seat / {COVER_PLUG_CRUSH:g} mm rib crush')

    # Extend only the straight floor: retain the R10 root, 22 x 9 section,
    # 45-degree lower run-out and R3 lip (translated 10 mm into the room).
    # Sharing the actual tongue and plate preserves every fit and lock datum.
    deep_arm = extrude('DeepHookArm', profile('DeepHookArmSketch', [
        [(28.3,-14),(72.3,-14)], [(72.3,-14),(77.3,-9)],
        [(77.3,-9),(77.3,3)], [(77.3,3),(74.3,6),(71.3,3)],
        [(71.3,3),(71.3,-1)], [(71.3,-1),(67.3,-5)],
        [(67.3,-5),(42.3,-5)],
        [(42.3,-5),(42.3-root_r/math.sqrt(2),5-root_r/math.sqrt(2)),(32.3,5)],
        [(32.3,5),(28.3,5)], [(28.3,5),(28.3,-14)]],
        (-11,0,0), (0,1,0), (0,0,1)), 22)
    refs['deep_hook_arm'] = deep_arm.Name
    for code, name, t, p in [('hook-j-deep','DeepHook',tongue,plate)]:
        body = fuse(name+'IntegralRoot', [t, p, deep_arm])
        body, _ = captive_nut(name, body)
        register(code, body, [0,0,0],
            'Upright on tongue and flat arm bottom; unchanged nut-slot bridge and bore closure.',
            'Deep integral J hook — 45 mm reach / unchanged tongue, plate, lock, R10 root and R3 lip')

    # Eleven separate coupon specimens in one arranged STL. Every functional
    # feature starts on the bed in its production orientation; no sprues need
    # trimming near the sliding flanks or first-layer chamfers.
    def link(name, obj, xyz, rotation=None):
        o = init('App::Link', name); o.setLink(obj)
        o.LinkPlacement = A.Placement(V(*xyz), rotation or A.Rotation())
        return o

    samples, coupon_tongues, coupon_receivers = [], [], []
    for i, (x, clearance) in enumerate(zip((-28, 0, 28), (.10, .15, .20))):
        stub = box(f'CouponReceiverStock{i}', (22, 11, 6.2), (-11, 18, 0))
        groove = polygon(f'CouponGroove{i}', [(-8,21),(8,21),(5,28),(5,30),(-5,30),(-5,28)],
                         (0,0,1.2), (1,0,0), (0,1,0), 9)
        stub = cut(f'CouponReceiver{i}', stub, groove)
        coupon_receivers.append(link(f'CouponReceiverPlaced{i}', stub, (x,0,0)))
        sample = tongue_blank(f'CouponTongue{i}', clearance, height=9.2 if i == 1 else 5.2, rounded=False)
        if i == 1:
            sample, _ = captive_nut('CouponNut', sample)
        coupon_tongues.append(link(f'CouponTonguePlaced{i}', sample, (x,20,14)))
        samples += [coupon_receivers[-1], coupon_tongues[-1]]
    # Exact lock ceiling, shortened stock; upright as on the clamp.
    lock_sample = box('CouponLockStock', (10, 10, 8), (-5, 19.5, -23))
    lock_sample = receiver('CouponLock', lock_sample, upright=True)
    samples.append(link('CouponLockPlaced', lock_sample, (-24,40,23)))
    socket = cut('CouponPlugSocket',box('CouponSocketStock',(12,8,12),(-6,61,0)),
                 house('CouponSocketTool',3.75,9,(0,60,5)))
    samples.append(socket)
    refs['coupon_plugs'] = []
    for i,crush in enumerate((.05,.15,.25)):
        name = 'CouponPlug'+str(i)
        friction_plug_variant(name,0,3.75,crush)
        plug = box(name+'Pad',(10,1,12),(-5,28.,-6))
        for suffix in ['Core']+[f'{kind}{j}' for j in range(3) for kind in ('Rib','Lead')]:
            plug = fuse(name+'PadUnion'+suffix,[plug,doc.getObject(name+suffix)])
            plug.Refine = False
        specimen = link(name+'Upright',plug,(18+14*i,66,29.),A.Rotation(V(1,0,0),-90))
        samples.append(specimen); refs['coupon_plugs'].append(specimen.Name)
    coupon = init('Part::Compound', 'FitCoupon'); coupon.Links = samples
    refs['coupon_tongues'] = [t.Name for t in coupon_tongues]
    refs['coupon_receivers'] = [r.Name for r in coupon_receivers]
    register('fit-coupon', coupon, [0,0,0],
             'Eleven separate specimens, as arranged. Plug crush left to right: 0.05 / 0.15 / 0.25 mm. Left to right: 0.10 / 0.15 / 0.20 mm flank clearance. Qualify nut roof, lock steps and M4 plug fit.',
             'Fit coupon — upright receivers/tongues, nut/lock bridges and plug pairs', solids=11)

    # A short, independent follow-up coupon. Its legacy-coordinate interface
    # is unaffected by the attachment clamp's eventual depth change.
    coupon2_samples, coupon2_pairs, coupon2_plugs = [], [], []
    def notch_label(name, body, count, y, z, depth):
        # Open vertical cuts, outside the mating faces: no tiny text or roofs.
        for j in range(count):
            x=(j-(count-1)/2)*1.6
            body=cut(name+str(j),body,box(name+'Tool'+str(j),(.8,1.,depth), (x-.4,y,z)))
        return body

    for i,(x,clearance) in enumerate(zip((-36,-12,12,36),(.05,0.,-.05,0.))):
        count=i+1
        stub=box(f'Coupon2ReceiverStock{i}',(20,10,4.4),(-10,19,0))
        groove=polygon(f'Coupon2Groove{i}',[(-8,21),(8,21),(5,28),(5,30),(-5,30),(-5,28)],
                       (0,0,1.2),(1,0,0),(0,1,0),6)
        stub=cut(f'Coupon2Receiver{i}',stub,groove)
        stub=notch_label(f'Coupon2ReceiverNotch{i}_',stub,count,18.8,-.1,4.6)
        specimen=tongue_blank(f'Coupon2Tongue{i}',clearance,height=3.2,rounded=False)
        rib_names=[]
        if i==3:
            # Two R0.3 stems, 0.15 mm proud normal to the flank; a 0.3 mm
            # rising lead-in keeps the lower ends supported above the chamfer.
            for side in (-1,1):
                normal=V(side*7/math.sqrt(58),3/math.sqrt(58),0)
                centre=V(side*6.5,24.5,0)-normal*.15
                name=f'Coupon2FlankRib{side+1}'
                stem=cyl(name+'Stem',.3,2.5,(centre.x,centre.y,-13.3),(0,0,1))
                lead=init('Part::Cone',name+'Lead')
                lead.Radius1=.1; lead.Radius2=.3; lead.Height=.3
                lead.Placement.Base=V(centre.x,centre.y,-13.6)
                rib=fuse(name,[stem,lead]); rib_names.append(rib.Name)
                specimen=fuse(name+'Joined',[specimen,rib])
        tag=box(f'Coupon2TongueTag{i}',(8,2.8,1.2),(-4,28.2,-14))
        specimen=fuse(f'Coupon2TongueTagged{i}',[specimen,tag])
        specimen=notch_label(f'Coupon2TongueNotch{i}_',specimen,count,30.2,-14.1,1.4)
        receiver_copy=link(f'Coupon2ReceiverPlaced{i}',stub,(x,0,0))
        tongue_copy=link(f'Coupon2TonguePlaced{i}',specimen,(x,18,14))
        coupon2_samples.extend([receiver_copy,tongue_copy])
        coupon2_pairs.append(dict(receiver=receiver_copy.Name,tongue=tongue_copy.Name,
                                  clearance=clearance,notches=count,ribs=rib_names))
    socket=cut('Coupon2Socket',box('Coupon2SocketStock',(12,8,12),(-43,55,0)),
               house('Coupon2SocketTool',3.75,9,(-37,54,5)))
    coupon2_samples.append(socket)
    for i,crush in enumerate((.25,.35,.45)):
        name='Coupon2Plug'+str(i)
        friction_plug_variant(name,0,3.75,crush)
        plug=box(name+'Pad',(10,1,12),(-5,28.,-6))
        for suffix in ['Core']+[f'{kind}{j}' for j in range(3) for kind in ('Rib','Lead')]:
            plug=fuse(name+'PadUnion'+suffix,[plug,doc.getObject(name+suffix)])
            plug.Refine=False
        specimen=link(name+'Upright',plug,(-15+20*i,60,29.),A.Rotation(V(1,0,0),-90))
        coupon2_samples.append(specimen)
        coupon2_plugs.append(dict(object=specimen.Name,crush=crush,prefix=name))
    coupon2=init('Part::Compound','FitCoupon2'); coupon2.Links=coupon2_samples
    refs['coupon2_pairs']=coupon2_pairs; refs['coupon2_plugs']=coupon2_plugs
    register('fit-coupon-2',coupon2,[0,0,0],
             'Upright pairs: 1 notch +0.05, 2 notches 0.00, 3 notches -0.05, 4 notches 0.00 with two ramped 0.15 mm flank ribs. Plugs left to right: 0.25 / 0.35 / 0.45 mm crush.',
             'Quick fit coupon 2 — four short pairs, three plugs and one house socket',solids=12)

    # Nominal hardware envelopes; threads are cylindrical voids, not helices.
    def bolt(name, r, length, headr, headh, xyz, direction):
        d = V(*direction); p = V(*xyz)
        return fuse(name, [cyl(name + 'Shank', r, length, xyz, direction),
                          cyl(name + 'Head', headr, headh, tuple(p - d * headh), direction)])

    for i, x in enumerate((-16.5, 16.5)):
        steel(f'clamp-bolt-{i}', bolt(f'ClampBolt{i}', 2, CLAMP_BOLT_LENGTH, 3.61, 4, (x, 19.4-FRONT_SETBACK, 0), (0, -1, 0)), f'ISO 4762 M4 x {CLAMP_BOLT_LENGTH:g} socket head cap screw')
        n = hexagon(f'ClampNutBlank{i}', 7, 3.2, (x, -15.1, 0))
        n = cut(f'ClampNut{i}', n, cyl(f'ClampNutThread{i}', 2.01, 4, (x, -15.8, 0)))
        steel(f'clamp-nut-{i}', n, 'ISO 4032 M4 hexagon nut — 7 AF x 3.2')
    steel('lock-bolt', bolt('LockBolt', 1.5, 12, 2.84, 3, (0, 24.5, -19), (0, 0, 1)), 'ISO 4762 M3 x 12 socket head cap screw')
    n = hexagon('LockNutBlank', 5.5, 2.4, (0, 24.5, -10.8), (0, 0, 1), 0)
    steel('lock-nut', cut('LockNut', n, cyl('LockNutThread', 1.51, 4, (0, 24.5, -11), (0, 0, 1))), 'ISO 4032 M3 hexagon nut — 5.5 AF x 2.4')
    # Move complete, unchanged interfaces together. The original construction
    # remains available for the immutable coupons.
    for code in ('hook-j','cover','hook-j-deep'):
        rec=parts[code]
        shifted=link('Recessed'+code.replace('-','_'),doc.getObject(rec['object']),(0,-FRONT_SETBACK,0))
        masters.addObject(shifted); rec['object']=shifted.Name
    for key in ('tongue_blank','hook_fit_contact','hook_plate','hook_arm','deep_hook_arm','m3_retainer','cover_frame','cover_ribs'):
        shifted=link('RecessedRef'+key.replace('-','_'),doc.getObject(refs[key]),(0,-FRONT_SETBACK,0))
        refs[key]=shifted.Name
    for key in ('cover_plugs',):
        refs[key]=[link('Recessed'+name,doc.getObject(name),(0,-FRONT_SETBACK,0)).Name for name in refs[key]]
    for code in ('lock-bolt','lock-nut'):
        rec=metal[code]
        shifted=link('Recessed'+code.replace('-','_'),doc.getObject(rec['object']),(0,-FRONT_SETBACK,0))
        hardware.addObject(shifted); rec['object']=shifted.Name

    rod = cyl('ContextDowel', DOWEL_DIAMETER / 2, 240, (0, 0, -120), (0, 0, 1))
    wall = box('ContextWall', (220, 4, 260), (-110, -DOWEL_WALL_AXIS - 4, -130))
    context.addObject(rod); context.addObject(wall)
    refs.update(dowel=rod.Name, wall=wall.Name)
    doc.recompute()
    for o in doc.Objects:
        if hasattr(o, 'Visibility'): o.Visibility = False
    for code in ('clamp-rear', 'clamp-front', 'hook-j', 'cover'):
        doc.getObject(parts[code]['object']).Visibility = True
    rod.Visibility = True
    doc.recompute()
    doc.saveAs(str(CAD / 'accessories.FCStd'))

    def mesh_data(shape, code=None):
        # Finer front meshes avoid skinny triangles with false steep normals
        # where the original R1.5 rim meets the new lower outline.
        fine = code is not None and code.startswith('clamp-front')
        # Covers need finer angular facets on the conical 45-degree bed bevel
        # to bound the chord error verified against native bevel faces by the gate.
        cover = code is not None and code.startswith('cover')
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=.01 if cover else .03 if fine else .08,
                                      AngularDeflection=.03 if cover else .1 if fine else .15, Relative=False)
        vertices, triangles = mesh.Topology
        return dict(vertices=[list(v) for v in vertices], triangles=triangles), mesh

    # Dropped variants: their files go (git history keeps them).
    for code in RETIRED:
        (PRINT / (code + '.stl')).unlink(missing_ok=True); (CAD / (code + '.step')).unlink(missing_ok=True)
    # Retire only the named old exports; keep archived CAD and construction.
    for retired in ('tile', 'peg', 'scoop'):
        (PRINT / (retired + '.stl')).unlink(missing_ok=True)
        old = CAD / (retired + '.step')
        if old.exists():
            archive = CAD / 'archive'; archive.mkdir(exist_ok=True)
            old.replace(archive / old.name)
    meshes = {}
    for code, rec in parts.items():
        obj = doc.getObject(rec['object'])
        if code not in ('fit-coupon', 'fit-coupon-2') or not (CAD / (code + '.step')).exists():
            # Part.export silently omits App::Link roots in bundled FreeCAD.
            # Export their fully placed native shape, keeping editable links in FCStd.
            # (stable_export.write_step: the same geometry leaves the file as it is)
            if obj.TypeId == 'App::Link':
                SE.write_step(CAD / (code + '.step'), obj.Shape.exportStep)
            else:
                SE.write_step(CAD / (code + '.step'), lambda f, obj=obj: Part.export([obj], f))
        rec['step'] = 'cad/accessories/' + code + '.step'
        rec['stl'] = 'print/accessories/' + code + '.stl'
        shape = obj.Shape.copy()
        for axis, angle in zip((V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), rec['print_rotation']):
            if angle: shape.rotate(V(0, 0, 0), axis, angle)
        bb = shape.optimalBoundingBox()
        offset = V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)
        shape.translate(offset); rec['print_translation'] = list(offset)
        meshes[code], _ = mesh_data(obj.Shape, code)
        meshes[code + '-print'], m = mesh_data(shape, code)
        if code not in ('fit-coupon', 'fit-coupon-2') or not (ROOT / rec['stl']).exists():
            m.write(str(ROOT / rec['stl']))
    for code, rec in metal.items():
        meshes[code], _ = mesh_data(doc.getObject(rec['object']).Shape)
    for code in ('dowel', 'wall'):
        meshes[code], _ = mesh_data(doc.getObject(refs[code]).Shape)
    manifest = dict(build_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), parameters=P, shared_constants=dict(dowel_diameter=DOWEL_DIAMETER,
                    wall_gap=WALL_GAP, dowel_wall_axis=DOWEL_WALL_AXIS, pitch=DOWEL_PITCH,
                    source='scripts/params.py', params_sha256=hashlib.sha256(PARAMS_SOURCE.read_bytes()).hexdigest()),
                    parts=parts, hardware=metal, references=refs, retired=RETIRED,
                    nut_pocket=dict(NP.summary(), source='scripts/nut_pocket.py',
                                    sha256=hashlib.sha256(NUT_POCKET_SOURCE.read_bytes()).hexdigest(),
                                    clamp_rear=dict(mouth_y=-15.5, roof_y=-11.9, entry_y=-6.5,
                                                    note='the nut sits 0.4 inside the back face; the ramps start on it')),
                    preserved_exports=PRESERVED_EXPORTS,
                    deep_hooks=dict(reach_mm=45., added_reach_mm=10., floor_mm=9.,
                                    width_mm=22., root_radius_mm=10., tip_radius_mm=3.),
                    fit_parameters=dict(flank_clearance=HOOK_FLANK_CLEARANCE,flank_rib_crush=HOOK_FLANK_RIB_CRUSH,
                        flank_rib_stem_length=2.5 if HOOK_FLANK_RIB_CRUSH else 0.,
                        flank_rib_lead_height=.3 if HOOK_FLANK_RIB_CRUSH else 0.,plug_crush=COVER_PLUG_CRUSH,
                        selected_coupon_pair=4 if HOOK_FLANK_RIB_CRUSH else 3),
                    attachment=dict(setback_mm=FRONT_SETBACK,face_y=28-FRONT_SETBACK,
                        floor_y=21-FRONT_SETBACK,lock_y=24.5-FRONT_SETBACK,
                        plate_front_y=32.3-FRONT_SETBACK,bolt_bearing_y=19.4-FRONT_SETBACK,
                        bolt_length_mm=CLAMP_BOLT_LENGTH,
                        receiver_web_mm=RECEIVER_WEB_THICKNESS,clamp_tightening_note=CLAMP_TIGHTENING_NOTE,
                        front_print_note='Use a brim: reduced U-shaped footprint and 0.5 mm rear leg strips.',
                        lock_tool_note=LOCK_TOOL_NOTE),
                    deferred=[],
                    deviations=[], shared_outline=SUPPORT_FREE_OUTLINE,
                    status='Unprinted; untested; no load rating',
                    coordinates=f'Clamp-local: wood axis x=y=0; receiver centre z=0; wall at y={-DOWEL_WALL_AXIS:g}; +y into room')
    (CAD / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (DRAW / 'geometry.json').write_text(json.dumps(meshes, separators=(',', ':')))
    print(f'Built accessories.FCStd, {len(parts)} STEP parts and {len(parts)} print-pose STLs.')
    A.closeDocument(doc.Name)


if __name__ == '__main__':
    started = time.monotonic()
    build()
    print(f'accessories.py ({time.monotonic()-started:.1f} s)', flush=True)

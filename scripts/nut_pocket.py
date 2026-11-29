"""The captive M4 nut pocket, shared by every clamp half that holds a nut: the band wall support (scripts/wall_clamp.py;
the rail pieces of scripts/rail_clamp.py fuse that support whole) and the hook clamp-rear (scripts/accessories.py).
One module, so ONE number, NUT_GRIP, sets the nut fit of every part; the coupon (wall_clamp.py,
print/wall-clamp/nut-pocket-coupon.stl) prints the same pocket at the NUT_GRIP_COUPON values.

Why (Andrey, 2026-10-29): the band support's first pocket (7.2 AF hex, three R0.4 ribs at 0.18 mm interference)
printed loose. R0.4 ribs only 0.28 proud of a flat are below what a 0.4 mm nozzle draws inside a hole, so the nut
slid back down the 5.9 mm shaft toward the wall, sagged and tilted, and the bolt could not find its thread.

The pocket, in the part's own frame (the bolt axis runs along +y; x = bolt x, z = 0 on the axis):
  shaft   the 7.2 AF hex with R0.5 corners, flats facing +-x, from the nut's entry face (`mouth`, toward the wall)
          to the roof. 0.1 a side over a 7.0 nut on the flats: the flats only guide, the ribs grip.
  roof    the nut's bearing face and depth stop (`roof`): the bolt pulls the nut onto it. Above it a two-layer stepped
          bridge, so no layer bridges round a hole: a hole-wide strip across the hex, then a hole-sized square.
  ribs    three crush ribs on alternate flats (0, 120, 240 deg from +x), R1.0 cylinders along the bolt axis. Each tip
          reaches NUT_GRIP inside the flat of a 7.0 AF nut (radial interference a side), so the three tips hold the
          nut on the bolt axis (coaxial) over its full height, from 0.5 below a seated 3.2 nut up to the roof (square,
          at a fixed depth). Big enough for the slicer to draw them: >= 0.4 proud of the pocket flat, >= 1.5 wide there.
  lead-in each rib starts with a 45 deg ramp, flush with the flat at its lower end: pushed or pulled in, the nut meets
          three ramps that centre it before the ribs take it. 45 deg is the steepest underside the print allows.
  bolt    the 4.3 clearance hole and a 0.8 x 45 deg countersink where the bolt comes in (`entry`), so the bolt tip
          finds the hole across the clamp gap; the 5 mm of hole between the countersink and the roof then guides it
          (0.15 a side) onto a nut held on the same axis.

Install (bench): drop the nut into the shaft, put an M4 x 20 through from the entry face, catch the nut on its tip and
turn: the hex keeps the nut from turning, the ramps centre it, the bolt pulls it over the ribs onto the roof. Take the
bolt out; the nut stays (shake it upside down to check).

Print: the mouth face on the bed (wall face / back face down). The ribs are vertical, the ramps 45 deg, the roof the
two declared bridge layers, the countersink faces up. Nothing else faces down.
"""
import math

# ISO 4032 / DIN 934 M4 nut
NUT_AF, NUT_AF_MIN = 7.0, 6.78          # s max / min
NUT_M, NUT_M_MIN = 3.2, 2.9             # m max / min
NUT_E_MIN = 7.66                        # e min (across corners)
NUT_THREAD_R = 2.01                     # modelled bore of the nut envelope
BOLT_D = 4.0

# the pocket
POCKET_AF = 7.2                         # hex shaft across flats (flats +-x): the nut's flats only guide
POCKET_CORNER_R = 0.5                   # rounded corners: the 7.0 nut's sharp corners still clear (4.04 vs 4.08)
HOLE_D = 4.3                            # M4 clearance
BOLT_LEAD = 0.8                         # countersink at the bolt's entry face, 45 deg: Ø4.3 -> Ø5.9
BRIDGE_LAYER = 0.2                      # stepped-bridge layer (0.2 mm layers)

# the grip: THE fit parameter (radial interference a side of each rib tip with a 7.0 AF nut's flat). Andrey's pick
# from the coupon replaces this one number.
NUT_GRIP = 0.5
NUT_GRIP_COUPON = (0.3, 0.5, 0.8, 1.1)     # coupon notches 1..4; production = 2 notches (the looser half)
NUT_GRIP_MIN = 0.3                      # gate: real interference (the loose first print had 0.18)
RIB_R = 1.0
RIB_ANGLES = (0, 120, 240)              # deg from +x in the x-z plane: the centres of alternate flats
RIB_BELOW = 0.5                         # the full rib reaches this far below a seated 3.2 nut
RIB_PROUD_MIN, RIB_WIDTH_MIN = 0.4, 1.5  # printable: proud of the pocket flat, and wide just off it (3.5 lines)


def rib_tip(grip=NUT_GRIP):
    """Radius of a rib tip from the bolt axis."""
    return NUT_AF / 2 - grip


def rib_centre(grip=NUT_GRIP):
    """Radius of a rib's axis from the bolt axis."""
    return rib_tip(grip) + RIB_R


def rib_proud(grip=NUT_GRIP):
    """How far a rib tip stands proud of the pocket flat (the ramp rises this much)."""
    return POCKET_AF / 2 - rib_tip(grip)


def rib_width(grip=NUT_GRIP):
    """The rib's width where it meets the pocket flat (its chord there; 2 R if its axis is in front of the flat)."""
    behind = rib_centre(grip) - POCKET_AF / 2
    return 2 * math.sqrt(RIB_R ** 2 - behind ** 2) if behind > 0 else 2 * RIB_R


def rib_span(mouth, roof, grip=NUT_GRIP):
    """(ramp start, full rib start) along the bolt axis: the full rib from RIB_BELOW under a seated 3.2 nut, its ramp
    below that, never below the mouth (where the mouth is closer, the ramp starts on the mouth face)."""
    full = max(roof - NUT_M - RIB_BELOW, mouth + rib_proud(grip))
    return full - rib_proud(grip), full


def summary(grip=NUT_GRIP):
    return dict(nut='ISO 4032 / DIN 934 M4, s 6.78..7.00, m 2.9..3.2', pocket_af=POCKET_AF,
                pocket_corner_r=POCKET_CORNER_R, hole_d=HOLE_D, bolt_lead_in=f'{BOLT_LEAD} x 45 deg countersink',
                grip=grip, grip_on_smallest_nut=round(grip - (NUT_AF - NUT_AF_MIN) / 2, 3), rib_r=RIB_R,
                rib_angles_deg=list(RIB_ANGLES), rib_tip_radius=round(rib_tip(grip), 3),
                rib_centre_radius=round(rib_centre(grip), 3), rib_proud_of_flat=round(rib_proud(grip), 3),
                rib_width_at_flat=round(rib_width(grip), 3), rib_full_below_seated_nut=RIB_BELOW,
                ramp='45 deg, flush with the flat at its lower end', bridge_layer=BRIDGE_LAYER,
                coupon_grips=list(NUT_GRIP_COUPON), grip_min=NUT_GRIP_MIN)


def build(h, name, body, xs, mouth, roof, entry, grip=NUT_GRIP):
    """Cut the pockets at bolt x in `xs` into `body` with the builder's native-feature helpers `h` (init, cyl, box,
    cut, common, fuse, polygon, hexagon, fillet: the closures of wall_clamp.build / accessories.build). mouth: the
    nut's entry face (y); roof: the nut's bearing face (y); entry: the face the bolt comes in through (y > roof).
    Returns (body, refs) with the names of every tool, for the checks."""
    V = h.V
    tip, centre, proud = rib_tip(grip), rib_centre(grip), rib_proud(grip)
    ramp0, full = rib_span(mouth, roof, grip)
    refs = dict(pockets=[], holes=[], leads=[], retainers=[], ribs=[], stems=[], bridges=[], grip=grip,
                mouth=mouth, roof=roof, entry=entry, ramp_start=ramp0, full_rib_start=full, xs=list(xs))
    for i, x in enumerate(xs):
        hole = h.cyl(f'{name}BoltHole{i}', HOLE_D / 2, entry + .5 - (mouth - 1), (x, mouth - 1, 0))
        length = roof - (mouth - 1)
        pocket = h.hexagon(f'{name}NutHex{i}', POCKET_AF, length, (x, mouth - 1, 0))
        pocket = h.fillet(f'{name}NutCornerRadius{i}', pocket, POCKET_CORNER_R,
                          lambda e, L=length: e.BoundBox.YLength > L - .01)
        lead = h.init('Part::Cone', f'{name}BoltLeadIn{i}')
        lead.Radius1 = HOLE_D / 2; lead.Radius2 = HOLE_D / 2 + BOLT_LEAD + .1; lead.Height = BOLT_LEAD + .1
        lead.Placement = h.A.Placement(V(x, entry - BOLT_LEAD, 0), h.A.Rotation(V(0, 0, 1), V(0, 1, 0)))
        body = h.cut(f'{name}BoltLed{i}', h.cut(f'{name}NutPocket{i}', h.cut(f'{name}Bolt{i}', body, hole), pocket), lead)
        refs['pockets'].append(pocket.Name); refs['holes'].append(hole.Name); refs['leads'].append(lead.Name)
    retainers = []
    for i, x in enumerate(xs):
        ribs, stems = [], []
        for j, angle in enumerate(RIB_ANGLES):
            a = math.radians(angle)
            radial, tangent = V(math.cos(a), 0, math.sin(a)), V(-math.sin(a), 0, math.cos(a))
            c = V(x, 0, 0) + radial * centre
            stem = h.cyl(f'{name}NutRibStem{i}{j}', RIB_R, roof + .1 - ramp0, (c.x, ramp0, c.z))
            # The 45 deg ramp: in the (radial offset from the rib axis, y) plane it runs from the pocket flat at ramp0
            # to the rib tip at ramp0 + proud; the tool takes the rib away below it.
            a_flat, a_tip = POCKET_AF / 2 - centre, -RIB_R
            tool = h.polygon(f'{name}NutRibRamp{i}{j}',
                             [(a_flat + .1, ramp0 - .1), (a_tip - .1, ramp0 - .1), (a_tip - .1, ramp0 + a_flat - a_tip + .1)],
                             tuple(c - tangent * (RIB_R + .1)), tuple(radial), (0, 1, 0), 2 * RIB_R + .2)
            rib = h.cut(f'{name}NutRampedRib{i}{j}', stem, tool)
            ribs.append(rib); stems.append(stem.Name)
        retainers.append(h.fuse(f'{name}NutCrushRibs{i}', ribs))
        refs['ribs'].append([r.Name for r in ribs]); refs['stems'].append(stems)
    body = h.fuse(f'{name}NutsRetained', [body, *retainers])
    refs['retainers'] = [r.Name for r in retainers]
    for i, x in enumerate(xs):
        w = HOLE_D
        tall = h.hexagon(f'{name}BridgeHex{i}', POCKET_AF, 3 * BRIDGE_LAYER, (x, roof - BRIDGE_LAYER, 0))
        tall = h.fillet(f'{name}BridgeHexCorner{i}', tall, POCKET_CORNER_R, lambda e: e.BoundBox.YLength > 3 * BRIDGE_LAYER - .01)
        strip = h.common(f'{name}BridgeStrip{i}', h.box(f'{name}BridgeStripBox{i}', (POCKET_AF + 1, BRIDGE_LAYER, w),
                                                         (x - POCKET_AF / 2 - .5, roof, -w / 2)), tall)
        square = h.box(f'{name}BridgeSquare{i}', (w, BRIDGE_LAYER, w), (x - w / 2, roof + BRIDGE_LAYER, -w / 2))
        body = h.cut(f'{name}SteppedRoof{i}', body, h.fuse(f'{name}BridgeTools{i}', [strip, square]))
        refs['bridges'].append(dict(strip=strip.Name, square=square.Name))
    return body, refs


# ---------------------------------------------------------------- measured on a built part (the checks)
def free_radius(shape, x, y, angle, reach=8.0):
    """Distance from the bolt axis (x, y, 0) to the first material of `shape` along the ray at `angle` deg from +x in
    the x-z plane (0 if the axis point itself is in material, `reach` if nothing is hit)."""
    import FreeCAD as A
    import Part
    V = A.Vector
    a = math.radians(angle)
    origin = V(x, y, 0)
    hit = Part.makeLine(origin, origin + V(math.cos(a), 0, math.sin(a)) * reach).common(shape)
    return min(((v.Point - origin).Length for v in hit.Vertexes), default=reach)


def chord(shape, x, y, angle, radius, half=RIB_R + .3):
    """Length of material on the line at `radius` from the axis, square to the ray at `angle` (x-z plane), +-half
    long (inside the straight part of the flat, clear of the rounded corners): a rib's width there."""
    import FreeCAD as A
    import Part
    V = A.Vector
    a = math.radians(angle)
    c = V(x, y, 0) + V(math.cos(a), 0, math.sin(a)) * radius
    t = V(-math.sin(a), 0, math.cos(a))
    hit = Part.makeLine(c - t * half, c + t * half).common(shape)
    return sum(e.Length for e in hit.Edges)


def check(shape, x, mouth, roof, entry, grip, minimum=NUT_GRIP_MIN, tol=1e-3):
    """The pocket rules, measured on the built part around the bolt axis at x (raises AssertionError):
    - every rib tip is `grip` inside a 7.0 nut's flat (>= `minimum`: real interference), all three equal (the nut is held
      on the axis), from the bottom of a seated 3.2 nut (and RIB_BELOW below it, or the full rib from the mouth ramp) up
      to the roof (square, fixed depth); the flats between them stay 0.1 off the nut (they only guide);
    - each rib is printable: >= RIB_PROUD_MIN proud of the flat and >= RIB_WIDTH_MIN wide just off it;
    - its 45 deg ramp: flush with the flat at its lower end, below the full rib; below it a free hex shaft to the mouth;
    - the bolt: a 4.3 hole from the stepped roof to the countersink, and the countersink BOLT_LEAD x 45 deg at `entry`."""
    def need(cond, msg):
        if not cond:
            raise AssertionError(msg)
    ev = {}
    ramp0, full = rib_span(mouth, roof, grip)
    tip, flat = NUT_AF / 2 - grip, POCKET_AF / 2
    # Where the mouth is less than the ramp below the nut (the clamp-rear: 0.4), the nut's lowest part sits on the ramp.
    levels = dict(roof=roof - .05, nut_middle=roof - NUT_M / 2, nut_bottom=max(roof - NUT_M, full) + .02,
                  full_rib_start=full + .02)
    tips = {k: [free_radius(shape, x, y, a) for a in RIB_ANGLES] for k, y in levels.items()}
    measured = [r for rs in tips.values() for r in rs]
    got = NUT_AF / 2 - max(measured)
    need(got >= minimum - tol, ('nut grip below the minimum: no real interference', round(got, 3), 'mm a side, minimum',
                                minimum))
    need(max(measured) - min(measured) < tol, ('rib tips differ: the nut is not held square on the bolt axis',
                                               {k: [round(r, 3) for r in v] for k, v in tips.items()}))
    need(abs(got - grip) < tol, ('grip differs from the declared value', round(got, 3), grip))
    proud = flat - min(measured)
    width = min(chord(shape, x, roof - NUT_M / 2, a, flat - .02) for a in RIB_ANGLES)
    need(proud >= RIB_PROUD_MIN - tol and width >= RIB_WIDTH_MIN - tol,
         ('ribs too small to print inside a hole', dict(proud_of_flat=round(proud, 3), width_at_flat=round(width, 3),
                                                        minimum=(RIB_PROUD_MIN, RIB_WIDTH_MIN))))
    flats = [free_radius(shape, x, roof - NUT_M / 2, a + 60) for a in RIB_ANGLES]
    need(all(abs(r - flat) < tol for r in flats), ('pocket flats between the ribs', [round(r, 3) for r in flats]))
    ev.update(grip_mm=round(got, 4), rib_tip_radius_mm=round(min(measured), 4), rib_proud_of_flat_mm=round(proud, 3),
              rib_width_at_flat_mm=round(width, 3), flats_radius_mm=round(flats[0], 4),
              tips_at={k: round(min(v), 4) for k, v in tips.items()})
    if ramp0 > mouth + 1e-6:          # the ramp is inside the part: flush with the flat at its start, full at its end
        start = [free_radius(shape, x, ramp0 + .01, a) for a in RIB_ANGLES]
        half = [free_radius(shape, x, ramp0 + (full - ramp0) / 2, a) for a in RIB_ANGLES]
        need(all(abs(r - (flat - .01)) < 2 * tol for r in start), ('ramp does not start flush with the flat', start))
        need(all(abs(r - (flat + tip) / 2) < 2 * tol for r in half), ('ramp is not 45 deg', half))
        shaft = [free_radius(shape, x, y, a) for y in (mouth + .3, (mouth + ramp0) / 2, ramp0 - .05) for a in RIB_ANGLES]
        need(all(abs(r - flat) < tol for r in shaft), ('the nut does not slide freely up the shaft to the ramps', shaft))
        ev.update(ramp_from_wall_face_mm=round(ramp0 - mouth, 3), free_shaft_mm=round(ramp0 - mouth, 3))
    else:                             # the ramp starts on the mouth face (the clamp-rear: the nut sits 0.4 inside)
        start = [free_radius(shape, x, mouth + .01, a) for a in RIB_ANGLES]
        need(all(abs(r - (flat - .01)) < 2 * tol for r in start), ('mouth ramp does not start flush with the flat', start))
        ev.update(ramp_from_wall_face_mm=0.0, free_shaft_mm=0.0)
    guide = [free_radius(shape, x, y, a) for y in (roof + 3 * BRIDGE_LAYER + .1, entry - BOLT_LEAD - .1)
             for a in range(0, 360, 45)]
    need(all(abs(r - HOLE_D / 2) < tol for r in guide), ('bolt hole between the roof and the countersink', guide))
    lead = [free_radius(shape, x, entry - d, a) for d in (.02, BOLT_LEAD / 2) for a in (0, 90, 180, 270)]
    need(all(abs(r - (HOLE_D / 2 + BOLT_LEAD - d)) < 2 * tol for r, d in zip(lead, [.02] * 4 + [BOLT_LEAD / 2] * 4)),
         ('bolt lead-in is not the 45 deg countersink', [round(r, 3) for r in lead]))
    ev.update(bolt_guide_length_mm=round(entry - BOLT_LEAD - (roof + 3 * BRIDGE_LAYER), 3),
              bolt_lead_in=f'{BOLT_LEAD} x 45 deg, Ø{HOLE_D + 2 * BOLT_LEAD:.1f} at the entry face',
              full_rib_below_seated_nut_mm=round(roof - NUT_M - full, 3))
    return ev

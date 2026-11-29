"""U HOLDER: a horizontal U collar for 4 tennis / squash rackets, on the universal M4 hook clamp.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/u_holder.py [--render | --render-only]
    then: scripts/u_holder_check.py

Andrey's idea, built as the concept sketch showed it, then stiffened (2026-10-31)
after his print of cdad0bb: under the rackets the U spread open sideways.
- Behind the plate front the part IS hook-j: hook_shapes.base(), i.e. cad/accessories/hook-j.step as saved, cut
  at the plate front (y 27.3): the tongue with its -0.05 mm/flank press fit and 0.4 mm bottom chamfer, the
  22 x 4 plate, the lock bore and the captive M3 nut slot. Locked by one M3 x 12 from below, as hook-j.
- A 22 mm neck (the plate's own width, measured on that solid) runs forward to a horizontal U collar:
  pocket 70 wide x 100 deep, 15 mm tall (z -14 .. +1), closed at the back, and two inward lips at the front
  with a 40 mm opening between them, facing straight out into the room.
- The rackets hang head up, frames parallel to the wall, one behind another. Push a handle in through the
  opening, slide it back, lower it: the throat V rests on the two side rims where it is 70 wide.
- WHY IT SPREAD (fe_report): the throat is a V leaning ~30 deg from vertical where it is 70 wide, so it wedges
  the rims apart: per arm, outward H = V/2 x (cos a - mu sin a) / (sin a + mu cos a), 0.93 x V/2 at mu 0.3 and
  1.70 x V/2 without friction. The two pushes cancel inside the part (the clamp sees none of it), so only the
  collar's stiffness in its own plane counts. On cdad0bb (6 mm walls) the U base (back wall ~41 %, rear corners
  ~25 %) and the arms' in-plane bending (~34 %) took it; arm torsion and the neck almost nothing.
- THE FIX: the U base is deepened where both arms' moments add up: the back wall and the rear corners are
  `back` (12) deep instead of 6, as a closed box section (the user's "close the section behind the throats"):
  two sealed cavities with 3 mm skins and a 50-deg gable roof inside the back wall and the corners, solid behind
  the neck. The arms taper in plan from 12 at the root to `tip` (6.5) at half their length. The pocket keeps
  70 x 100 and moved 6 mm forward (its back face at y 44); the opening, the lips, the rims and the cover's
  clearance are unchanged. Nothing is above the rims or inside the pocket. Ribs on the arms, bed-level flanges
  along them, gussets beside the clamp and thick corners with the pocket left in place were compared and give
  far less per gram (its stiffness study).
- Every edge a racket can touch is round. Wall section: R3 rounds on both top edges (the throats sit on the
  inner one; on the 6.5 mm walls they meet), straight sides, and at the bed an R2.1 round down to a 0.5 mm
  run-out rising at 50 deg from the bed (support-free with margin; 2.1 keeps the skewed rounds of the tapered
  arms at R2 or more). The bed edge itself (where the run-out meets the bed) cannot be rounded support-free: it
  sits 0.92 mm behind the R2.1 shoulder, so a racket surface within ~24 deg of vertical touches only the round,
  even with a 0.2 mm first-layer bulge (bed_edge_report). Every bed edge in front of the plate, the neck's two
  plain sides included, is also deburred after printing (PRINT_SETTINGS['finish']). The lip ends are half-round
  in plan, the pocket corners R6. The straight walls are that section extruded, the corners and lip ends the
  same section revolved, the arm taper a smooth loft through the section at a cosine width law (tangent at both ends).
- Placement: the holder is 94 mm wide on the 90 mm rod pitch. Two holders on adjacent rods need their clamp centres
  at least HOLDER_PAIR_DZ (66 mm) apart vertically (the collar plus the lower one's 50 mm lift-off); next to a J hook
  or a clamp on the adjacent rod at the same height it is clear (checked).
- Round M4 hook clamp only. The clamp's cover still comes off with the holder in place: it pulls 4 mm
  straight forward (its 3.5 mm plugs + 0.5) into the gap in front of the plate, then drops down past the
  collar. The neck stays inside the cover's open seam (x +-11 against +-11.3), the collar's back face is
  0.7 mm in front of the pulled cover.

Clamp-local coordinates as ACCESSORIES.md: rod axis x = y = 0, +y into the room, wall at y -21, receiver
centre z 0, after the fronts' 5 mm setback. All dimensions in mm.

PRINT (Bambu H2S, 0.4 nozzle, Bambu PETG Basic): print/accessories/u-holder.stl as it lies, collar flat
on the bed together with the tongue bottom (z -14 = the first layer), tongue and plate standing 37 mm. No
supports: every face off the bed rises at 45 deg or steeper, the cavities' roofs at 50; the only flat roofs are
hook-j's own nut-slot roof and lock-bore closure (bridges qualified on the coupon). 0.20 mm layers, 5 wall
loops, 100 % infill with the Rectilinear pattern (Bambu Studio refuses 100 % with the default Grid; the FE is for
solid PETG; the cavities' 3 mm skins are all perimeters anyway), seam Back (on
the tongue). Optional: variable layer height on the top 4 mm for a smoother rim. Keep Elephant foot compensation
at 0.15 mm (the Bambu default). After printing, break every bottom edge in front of the plate (the collar's,
inside and outside, and the neck's two sides) with a deburring tool, about 0.3 mm. Press the M3 nut into the slot
from the back, as for hook-j. Fit and lock exactly as hook-j: slide it down into the receiver, M3 x 12 from below
with the L-key's short arm (take the rackets out first: the key swings under the collar, where the handles hang).

Loads. fe_report (the governing ones): the wedge above, racket by racket, front-packed against the lips:
realistic 2 squash (0.15 kg) in front of 2 tennis (0.30 kg), design 4 tennis (1.2 kg), and all 1.2 kg on the
front frame; friction 0.3 (nominal) and 0 (worst); x2 for a racket dropped in (momentary screens). load_report
(the vertical part): Andrey's 1.2 kg spread over the pocket and all on the front frame, for the tongue, plate,
nut slot and lock and the clamp-load comparison (5 kg on hook-j's arm floor, its centre measured on
hook-j.step), as the Ring holder's figures. Nominal stresses: no stress concentration, anisotropy or creep;
unprinted, no load rating.
"""
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(HERE))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import MeshPart  # noqa: E402

import hook_shapes as HS  # noqa: E402  (read-only: base() = hook-j.step as saved, cut at the plate front; mesh_of)
import ring_holder as PH  # noqa: E402  (read-only: PETG Basic data, load limits, the cover's plug length and seam)
import stable_export as SE  # noqa: E402

V = A.Vector
CAD, PRINT, DRAW = HS.CAD, HS.PRINT, HS.DRAW
CODE = 'u-holder'
PF, BED, LOCK_Y = HS.PF, HS.BED, HS.LOCK_Y      # 27.3 plate front, -14 bed / stop, 19.5 lock axis
G = PH.G
COVER_TRAVEL = PH.COVER_PLUG_L + 0.5            # 4.0: the cover comes this far forward before it can drop
COVER_SEAM_HALF = PH.COVER_SEAM_HALF            # 11.3: the cover is open for |x| < 11.3

# ------------------------------------------------------------------ design (Andrey's numbers + the sketch)
DESIGN = dict(
    pocket_w=70.0, pocket_d=100.0, opening=40.0,    # Andrey: inner pocket, front opening between the lips
    height=15.0,        # the sketch: 15 mm tall (z -14 .. +1)
    back=12.0,          # 2026-10-31 stiffening: the U base 12 deep (back wall, rear corners and arm roots; was 6)
    tip=6.5,            # arm width from half its length to the front, front corners and lips (was 6)
    taper_end=0.5,      # the arms taper back -> tip over this fraction of their straight length, then stay tip
    inner_r=6.0,        # pocket corners R6 (inner radius of every corner)
    cavity=dict(skin=3.0, floor=3.0, top=3.0, roof_deg=50.0, x0=12.0),  # the closed box behind the throats: a
                        # sealed void in the back wall and the rear corners, 3 mm skins (all perimeters with 5 wall
                        # loops), a 50-deg gable roof (support-free with margin), solid for |x| < x0 (behind the neck)
    back_y=32.0,        # collar back face: PF + COVER_TRAVEL + 0.7 (the pulled cover's front is at 31.3)
    top_r=3.0,          # rim round R3 (the throats rest on the inner one); the outer top edge R3 too
    bottom_r=2.1,       # bed edges: round from vertical down to the run-out angle; 2.1 so that the skewed rounds
                        # of the tapered arms (2.1 x cos 7.7 deg = 2.08) stay R2 or more ...
    runout=0.5,         # ... then a straight run-out this high to the bed,
    runout_deg=50.0,    # rising at 50 deg from the bed: 45 + 5 margin, so the STL's chord facets on the convex
                        # corners (up to ~1 deg flatter than the surface) stay support-free (hook_shapes uses 48)
    lip_end='round',    # 'round': half-round lip ends ('flat': only the check's sharp-edged negative)
    bottom='runout',    # 'runout' ('fillet', down to horizontal / 'square', a plain 90-deg bed edge: only the
                        # check's negatives)
    neck_extra=0.0,     # moves the collar out (only the check's clamp-load negative)
)
TAPER_SECTIONS = 9      # sections of the smooth arm taper (a cosine width law)
def holder_pair_dz(d, pitch=90.0):
    """Empty identical holders: allow 1 mm between footprints, or the lower collar's height + 50 mm lift + 1."""
    width = d['pocket_w'] + 2 * d['back']
    return 0.0 if width + 1.0 <= pitch else d['height'] + 51.0


HOLDER_PAIR_DZ = holder_pair_dz(DESIGN)  # default regression: 66 mm
# cdad0bb, the part Andrey printed: 6 mm walls everywhere, no cavity (the stiffness check's reference)
DESIGN_CDAD0BB = dict(DESIGN, back=6.0, tip=6.0, cavity=None, bottom_r=2.0)

# ------------------------------------------------------------------ loads
SET_KG = 1.2            # Andrey: the 4 rackets together
FRONT_FRAME = 20.0      # the thinnest frame (squash) pressed against the lips: the load line farthest out
DROP = 2.0              # dropping a racket in: momentary factor (information and the set-down budget)
REF_KG = 5.0            # the J-hook comparison load


# ------------------------------------------------------------------ geometry
def layout(d):
    """Derived plan positions of the collar walls."""
    W1, W2, ri = d['back'], d['tip'], d['inner_r']
    L = dict(d)
    L['top'] = BED + d['height']
    L['back_y'] = d['back_y'] + d['neck_extra']
    L['yb'] = L['back_y'] + W1 / 2                   # back wall centreline
    L['y_in0'] = L['back_y'] + W1                    # pocket back face
    L['y_in1'] = L['y_in0'] + d['pocket_d']          # pocket front face (lips' inner face)
    L['yl'] = L['y_in1'] + W2 / 2                    # lip centreline
    L['y_out'] = L['y_in1'] + W2                     # lips' front face
    L['xin'] = d['pocket_w'] / 2                     # the side walls' inner face (the throats' rim)
    L['xe'] = d['opening'] / 2 + W2 / 2              # lip-end axis (the half-round end reaches opening / 2)
    L['xc'] = L['xin'] - ri                          # corner centres' x
    L['y_root'] = L['y_in0'] + ri                    # arm root: the straight inner face starts here
    L['y_tip'] = L['y_in1'] - ri                     # ... and ends here (front corner)
    L['y_taper'] = L['y_root'] + d['taper_end'] * (L['y_tip'] - L['y_root'])
    rb = d['bottom_r']
    if d['bottom'] == 'runout':
        th = math.radians(d['runout_deg'])           # run-out angle from the bed; the round ends with its normal
        L['z_bottom_round'] = BED + d['runout'] + rb * math.cos(th)   # (90 - th) below horizontal
        L['setback'] = rb * (1 - math.sin(th)) + d['runout'] / math.tan(th)
    elif d['bottom'] == 'fillet':
        L['z_bottom_round'] = BED + rb
        L['setback'] = rb
    else:
        L['z_bottom_round'] = BED
        L['setback'] = 0.0
    L['z_top_round'] = L['top'] - d['top_r']
    assert ri > 1.0 and L['xc'] >= L['xe'] - 1e-9, 'corner runs past the lip end'
    assert min(W1, W2) >= 2 * d['top_r'] - 1e-9, 'walls narrower than the two top rounds'
    assert L['z_top_round'] > L['z_bottom_round'] + .5, 'section rounds overlap'
    assert d['taper_end'] > 0 or W1 == W2
    return L


def _section(d, w, to3d, half=False):
    """The wall section of width w in (u, z), u across the wall (-w/2 .. w/2), as a face placed by to3d(u, z):
    R(top_r) rounds on both top edges (meeting in a full round when w = 2 top_r), straight sides, the bed treatment.
    half: only u >= 0, closed along the axis u = 0 (for the revolved lip ends)."""
    L = layout(d)
    w2, rt, rb, s = w / 2, d['top_r'], d['bottom_r'], math.sqrt(.5)
    top, zb, zt = L['top'], L['z_bottom_round'], L['z_top_round']
    ub = w2 - L['setback']

    def P(u, z):
        return to3d(u, z)

    def line(a, b):
        return Part.LineSegment(P(*a), P(*b)).toShape()

    def arc(a, m, b):
        return Part.Arc(P(*a), P(*m), P(*b)).toShape()

    def side(sg):
        e = []
        if d['bottom'] == 'runout':
            c = (sg * (w2 - rb), zb)
            beta = math.radians(90 - d['runout_deg'])                                    # the round's last normal
            pr = (c[0] + sg * rb * math.cos(beta), c[1] - rb * math.sin(beta))
            e.append(line((sg * ub, BED), pr))                                            # run-out
            a = -beta / 2
            e.append(arc(pr, (c[0] + sg * rb * math.cos(a), c[1] + rb * math.sin(a)), (sg * w2, zb)))
        elif d['bottom'] == 'fillet':
            c = (sg * (w2 - rb), zb)
            e.append(arc((sg * ub, BED), (c[0] + sg * rb * s, c[1] - rb * s), (sg * w2, zb)))
        e.append(line((sg * w2, zb), (sg * w2, zt)))                                      # straight side
        ct = (sg * (w2 - rt), zt)
        e.append(arc((sg * w2, zt), (ct[0] + sg * rt * s, ct[1] + rt * s), (sg * (w2 - rt), top)))   # top round
        return e
    flat = w2 - rt > 1e-9
    edges = side(+1)
    if half:
        edges += ([line((w2 - rt, top), (0.0, top))] if flat else []) + [line((0.0, top), (0.0, BED)), line((0.0, BED), (ub, BED))]
    else:
        edges += side(-1) + ([line((w2 - rt, top), (-(w2 - rt), top))] if flat else []) + [line((-ub, BED), (ub, BED))]
    wire = Part.Wire(Part.__sortEdges__(edges))
    assert wire.isClosed(), 'wall section not closed'
    return wire


def collar(d):
    """The U collar and the neck, both halves (x >= 0 built, mirrored). Back wall and rear corners `back` wide; the
    arms taper from `back` at the root to `tip` (a smooth loft through sections on a cosine width law),
    then stay `tip` to the front corners and the lips."""
    L = layout(d)
    W1, W2, ri = d['back'], d['tip'], d['inner_r']
    xin, xc, xe, yb, yl = L['xin'], L['xc'], L['xe'], L['yb'], L['yl']
    y0, y_root, y_tip, y_tap = L['y_in0'], L['y_root'], L['y_tip'], L['y_taper']
    Z = V(0, 0, 1)
    face = Part.Face
    along_y = lambda x0, yc: (lambda u, z: V(x0, yc + u, z))      # noqa: E731  section in a plane x = x0
    along_x = lambda y_, xc_: (lambda u, z: V(xc_ + u, y_, z))     # noqa: E731  section in a plane y = y_
    pieces = [face(_section(d, W1, along_y(0.0, yb))).extrude(V(xc, 0, 0)),                        # back wall
              face(_section(d, W1, along_y(xc, y0 - W1 / 2))).revolve(V(xc, y_root, 0), Z, 90)]   # rear corner
    root = _section(d, W1, along_x(y_root, xin + W1 / 2))
    if abs(W1 - W2) > 1e-9:
        # the taper: width W2 + (W1 - W2)(1 + cos(pi t)) / 2 over t 0..1, lofted smoothly through TAPER_SECTIONS sections,
        # so it leaves the rear corner and joins the straight arm tangentially (no crease); the inner face stays x = xin
        ts = [k / (TAPER_SECTIONS - 1) for k in range(TAPER_SECTIONS)]
        secs = [_section(d, W2 + (W1 - W2) * (1 + math.cos(math.pi * t)) / 2,
                         along_x(y_root + t * (y_tap - y_root), xin + (W2 + (W1 - W2) * (1 + math.cos(math.pi * t)) / 2) / 2))
                for t in ts]
        pieces.append(Part.makeLoft(secs, True, False))                                         # arm taper
        tip = secs[-1]
        if y_tip - y_tap > 1e-6:
            pieces.append(face(tip).extrude(V(0, y_tip - y_tap, 0)))                              # arm
    else:
        pieces.append(face(root).extrude(V(0, y_tip - y_root, 0)))
    pieces.append(face(_section(d, W2, along_x(y_tip, xin + W2 / 2))).revolve(V(xc, y_tip, 0), Z, 90))  # front corner
    lip_to = xe if d['lip_end'] == 'round' else d['opening'] / 2
    if xc - lip_to > 1e-9:
        pieces.append(face(_section(d, W2, along_y(xc, yl))).extrude(V(lip_to - xc, 0, 0)))        # lip
    if d['lip_end'] == 'round':
        pieces.append(face(_section(d, W2, along_y(xe, yl), half=True)).revolve(V(xe, yl, 0), Z, 180))  # lip end
    neck_half = HS.base().BoundBox.XMax                                                     # the plate's own width
    pieces.append(Part.makeBox(neck_half, L['back_y'] + 1.0 - (PF - .5), L['top'] - BED, V(0, PF - .5, BED)))  # neck
    right = pieces[0].fuse(pieces[1:]).removeSplitter()
    return right.fuse(right.mirror(V(0, 0, 0), V(1, 0, 0))).removeSplitter()


def cavity(d):
    """The sealed void of the box section behind the throats (None without one): a house-shaped section (vertical
    sides, a gable roof at roof_deg) on the back wall's centreline from x0 to the corner, then round the rear corner
    to the arm root, both sides. Skins: `skin` front and back, `floor` under it, `top` over the ridge."""
    c = d.get('cavity')
    if not c:
        return None
    L = layout(d)
    hw = d['back'] / 2 - c['skin']
    z0 = BED + c['floor']
    ridge = L['top'] - c['top']
    zs = ridge - hw * math.tan(math.radians(c['roof_deg']))
    assert hw >= 2.0 and zs > z0 + 1.0, 'no room for the cavity'
    yb, xc = L['yb'], L['xc']

    def sec(to3d):
        pts = [(-hw, z0), (hw, z0), (hw, zs), (0.0, ridge), (-hw, zs), (-hw, z0)]
        return Part.Face(Part.makePolygon([to3d(u, z) for u, z in pts]))
    back = sec(lambda u, z: V(c['x0'], yb + u, z)).extrude(V(xc - c['x0'], 0, 0))
    corner = sec(lambda u, z: V(xc, yb + u, z)).revolve(V(xc, L['y_root'], 0), V(0, 0, 1), 90)
    right = back.fuse(corner).removeSplitter()
    return right.fuse(right.mirror(V(0, 0, 0), V(1, 0, 0)))


def build_shape(design=None):
    d = dict(DESIGN, **(design or {}))
    part = HS.base().cleaned().fuse(collar(d)).removeSplitter()
    cav = cavity(d)
    if cav is not None:
        part = part.cut(cav).removeSplitter()
    assert part.isValid() and len(part.Solids) == 1, 'U holder is not one valid solid'
    return Part.Solid(part.Solids[0]), d


# ------------------------------------------------------------------ measured on the solid
def section_faces(shape, normal, pos):
    return Part.makeFace(shape.slice(normal, pos), 'Part::FaceMakerBullseye').Faces


def intervals(shape, z, p0, p1):
    """Material intervals along the segment p0 -> p1 (in plan) at height z, as distances from p0."""
    faces = section_faces(shape, V(0, 0, 1), z)
    seg = Part.LineSegment(V(p0[0], p0[1], z), V(p1[0], p1[1], z)).toShape()
    out = []
    for f in faces:
        for e in f.common(seg).Edges:
            a = math.dist(p0, (e.Vertexes[0].X, e.Vertexes[0].Y))
            b = math.dist(p0, (e.Vertexes[-1].X, e.Vertexes[-1].Y))
            out.append((min(a, b), max(a, b)))
    return sorted(out)


def measure(shape, d):
    """Pocket, opening, walls, height and extents, measured on the solid at mid-height of the straight sides."""
    L = layout(d)
    zm = (L['z_bottom_round'] + L['z_top_round']) / 2
    xl = (L['xe'] + L['xc']) / 2                      # through the straight lip, between its end and the corner

    def require_n(ivs, n, what):
        if len(ivs) != n:
            raise AssertionError(f'{what}: {len(ivs)} material intervals, expected {n}: {ivs}')

    def across(y):
        iv = intervals(shape, zm, (-100, y), (100, y))
        require_n(iv, 2, f'across the pocket at y {y:.1f}')
        return iv
    ymid = (L['y_in0'] + L['y_in1']) / 2
    mid, root, tip = across(ymid), across(L['y_root'] + .5), across(L['y_tip'] - .5)
    front = intervals(shape, zm, (-100, L['yl']), (100, L['yl']))
    require_n(front, 2, 'across the lips')
    deep = [iv for iv in intervals(shape, zm, (xl, 0), (xl, 250)) if iv[0] > PF + 1]   # back wall (skins) and lip
    require_n(deep[-1:], 1, 'through the lip')
    gaps_y = [(deep[k + 1][0] - deep[k][1], k) for k in range(len(deep) - 1)]
    pocket_gap, k = max(gaps_y)                       # the pocket is the widest gap along the line
    back_wall = (deep[0][0], deep[k][1])
    lip = deep[k + 1]
    collar_part = shape.common(Part.makeBox(300, 300, 100, V(-150, PF + .01, -50)))
    bb = collar_part.optimalBoundingBox(False, False)
    width = lambda iv: iv[1] - iv[0]  # noqa: E731
    return dict(
        pocket_w=(mid[1][0] - 100) - (mid[0][1] - 100), pocket_w_root=(root[1][0] - 100) - (root[0][1] - 100),
        pocket_w_tip=(tip[1][0] - 100) - (tip[0][1] - 100),
        pocket_d=lip[0] - back_wall[1],
        opening=(front[1][0] - 100) - (front[0][1] - 100), opening_centre_x=((front[1][0] - 100) + (front[0][1] - 100)) / 2,
        side_walls=[width(mid[0]), width(mid[1])], arm_root=[width(root[0]), width(root[1])],
        arm_tip=[width(tip[0]), width(tip[1])],
        back_wall=back_wall[1] - back_wall[0], back_wall_pieces=k + 1, lip=width(lip),
        lips=[width(front[0]), width(front[1])],
        pocket_y=(back_wall[1], lip[0]), back_face_y=back_wall[0], front_face_y=lip[1],
        side_x=((mid[0][1] - 100), (mid[1][0] - 100)),
        collar_z=(bb.ZMin, bb.ZMax), collar_x=(bb.XMin, bb.XMax), collar_y=(bb.YMin, bb.YMax),
        at_z=zm, from_wall=dict(back=back_wall[0] + 21.0, pocket=(back_wall[1] + 21.0, lip[0] + 21.0),
                                front=lip[1] + 21.0))


def hook_j_floor_centre():
    """hook-j's arm floor (the up-facing plane at the bowl bottom, in front of the plate): its y centre."""
    h = Part.read(str(CAD / 'hook-j.step'))
    floors = [f for f in h.Faces if isinstance(f.Surface, Part.Plane) and f.normalAt(0, 0).z > .999
              and f.BoundBox.YMin > PF - 1e-6]
    assert len(floors) == 1, f'hook-j floor faces: {len(floors)}'
    bb = floors[0].BoundBox
    return (bb.YMin + bb.YMax) / 2, (bb.YMin, bb.YMax), bb.ZMin


def section_props(faces):
    area = sum(f.Area for f in faces)
    cy = sum(f.Area * f.CenterOfMass.y for f in faces) / area
    cz = sum(f.Area * f.CenterOfMass.z for f in faces) / area
    cx = sum(f.Area * f.CenterOfMass.x for f in faces) / area
    bb = Part.makeCompound(faces).BoundBox
    return dict(area=area, cx=cx, cy=cy, cz=cz, bb=(bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))


def _I_about(faces, coord, c):
    """Second moment of plane section faces about the line coord = c (coord 'z' for vertical faces, 'y' for
    horizontal ones), from a fine triangulation (exact for the polygonal approximation)."""
    k = 2 if coord == 'z' else 1
    tot = 0.0
    for f in faces:
        verts, tris = f.tessellate(.005)
        P = np.array([(v.x, v.y, v.z) for v in verts]); T = np.array(tris)
        a, b, cc = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
        ar = np.linalg.norm(np.cross(b - a, cc - a), axis=1) / 2
        q = np.stack([a[:, k], b[:, k], cc[:, k]], axis=1) - c
        tot += float((ar * (q.sum(axis=1) ** 2 + (q ** 2).sum(axis=1)) / 12).sum())   # exact for a triangle
    return tot


NUT_M3_S = 5.5          # ISO 4032 M3 nut across flats: it bears on the nut-slot roof (the pocket is 5.7)
M3_AS = 5.03            # mm²: M3 tensile stress area (ISO 898-1)
MOMENTARY = dict(sigma_along=PH.LOAD_LIMITS['sigma'], tau_interlayer=PH.LOAD_LIMITS['tau_momentary'],
                 z=PH.Z_LIMITS['momentary'], basis='the Ring holder\'s set-down screens (ring_holder_check.'
                 'support_strength): along the layers unchanged, interlayer shear and Z tension / 1.5')
SUSTAINED = dict(sigma_along=PH.LOAD_LIMITS['sigma'], tau_interlayer=PH.LOAD_LIMITS['tau'], z=PH.Z_LIMITS['sustained'],
                 basis='the Ring holder\'s hanging screens: strengths / 3')


def interface_sections(shape):
    """Horizontal cuts through the tongue + plate (the part behind the plate front: hook-j's own solid), just above
    and below every height where its section changes (the bed chamfer, the nut slot and its ramp, the roof, the
    bore end, ...: the solid's vertex heights) and every 1.5 mm, over hook_shapes.ROOT_Z (the arm_root model's range:
    above it the plate's R23 top thins to a sliver that carries nothing); and the nut-slot roof measured on the solid."""
    iface = shape.common(Part.makeBox(100, PF + 50, 100, V(-50, -50, -50)))
    lo, hi = HS.ROOT_Z                              # hook_shapes' (accessories_check.arm_root's) cut range
    zs = sorted({round(v.Z, 4) for v in iface.Vertexes if lo < v.Z < hi})
    cuts = sorted(z for z in {round(z + dz, 4) for z in zs for dz in (-.01, .01)} | set(np.round(np.arange(lo, hi + 1e-6, 1.5), 4))
                  if lo - 1e-9 <= z <= hi + 1e-9)
    rows = []
    for z in cuts:
        fs = section_faces(iface, V(0, 0, 1), z)
        if not fs:
            continue
        p = section_props(fs)
        p.update(z=z, I=_I_about(fs, 'y', p['cy']), ymin=p['bb'][2], ymax=p['bb'][3])
        rows.append(p)
    down = [f for f in iface.Faces if isinstance(f.Surface, Part.Plane) and f.normalAt(0, 0).z < -.999
            and f.BoundBox.ZMin > BED + .5]
    roof = min(down, key=lambda f: f.BoundBox.ZMin)                 # the nut-slot roof (z -8.2)
    bore_end = max(down, key=lambda f: f.BoundBox.ZMin)             # the blind bore's end (z -6)
    web = bore_end.BoundBox.ZMin - roof.BoundBox.ZMin
    hex_area = math.sqrt(3) / 2 * NUT_M3_S ** 2
    nut = dict(roof_z=roof.BoundBox.ZMin, roof_face_area=roof.Area, bore_area=bore_end.Area, web=web,
               bearing_area=hex_area - bore_end.Area, punching_area=6 * NUT_M3_S / math.sqrt(3) * web)
    return rows, nut


def load_report(shape, d, kg=SET_KG):
    """Clamp moments against a 5 kg J hook and nominal section stresses for kg of rackets, spread and at the front,
    each hanging (sustained) and x DROP (momentary)."""
    m = measure(shape, d)
    y0, y1 = m['pocket_y']
    x_rim = m['side_x'][1]                             # the throat bears on the side rims (their inner face)
    W1 = kg * G
    yj, yj_range, zj = hook_j_floor_centre()
    Wj = REF_KG * G
    ref_lock, ref_rod = Wj * (yj - LOCK_Y), Wj * yj
    L = layout(d)
    out = dict(kg=kg, W=W1, x_rim=x_rim, pocket_y=(y0, y1), hook_j=dict(kg=REF_KG, floor_y=yj_range,
               floor_centre_y=yj, lock_line_Nm=ref_lock / 1000, rod_axis_Nm=ref_rod / 1000), cases={})
    # sections (measured): side wall at the straight wall's start, back wall just outside the neck, neck at the
    # plate, and the tongue + plate at every change of section (interface_sections)
    y_side = L['y_root'] + .5                       # the arm root, in front of the rear corner (solid)
    side = [f for f in section_faces(shape, V(0, 1, 0), y_side) if f.CenterOfMass.x > 0]
    sp = section_props(side); sp['I'] = _I_about(side, 'z', sp['cz'])
    neck_half = HS.base().BoundBox.XMax
    x_back = neck_half + .5
    back = [f for f in section_faces(shape, V(1, 0, 0), x_back) if f.CenterOfMass.y > PF]
    bp = section_props(back); bp['I'] = _I_about(back, 'z', bp['cz'])
    bp['t'] = bp['bb'][3] - bp['bb'][2]; bp['h'] = bp['area'] / bp['t']
    y_neck = PF + .3
    neck = section_faces(shape, V(0, 1, 0), y_neck)
    npp = section_props(neck); npp['I'] = _I_about(neck, 'z', npp['cz'])
    cuts, nut = interface_sections(shape)
    loads = dict(spread=dict(y=(y0 + y1) / 2, kind='evenly over the pocket depth'),
                 front=dict(y=y1 - FRONT_FRAME / 2, kind=f'all on a {FRONT_FRAME:g} mm frame against the lips'))
    for name, base, factor in (('spread', 'spread', 1.0), ('front', 'front', 1.0),
                               ('spread_drop_x2', 'spread', DROP), ('front_drop_x2', 'front', DROP)):
        yL, W = loads[base]['y'], W1 * factor
        frac = 1.0 if base == 'front' else (y1 - y_side) / (y1 - y0)
        yS = yL if base == 'front' else (y_side + y1) / 2
        F_side = W / 2 * frac
        side_sigma = F_side * (yS - y_side) * (sp['bb'][5] - sp['cz']) / sp['I']
        side_tau = 1.5 * F_side / sp['area']
        F_back = W / 2
        beta = (1 - 0.63 * bp['t'] / bp['h']) / 3
        back_sigma = F_back * (x_rim - x_back) * (bp['bb'][5] - bp['cz']) / bp['I']
        back_tau = F_back * (yL - bp['cy']) / (beta * bp['h'] * bp['t'] ** 2) + 1.5 * F_back / bp['area']
        neck_sigma = W * (yL - y_neck) * (npp['bb'][5] - npp['cz']) / npp['I']
        neck_tau = 1.5 * W / npp['area']
        # tongue + plate (ring_holder.support_report's model): the whole load and its moment about each cut's
        # centroid on every cut, ignoring the receiver's support; front fibre in tension, back in compression
        rows = [dict(z=c['z'], tension=-W / c['area'] + W * (yL - c['cy']) * (c['ymax'] - c['cy']) / c['I'],
                     compression=W / c['area'] + W * (yL - c['cy']) * (c['cy'] - c['ymin']) / c['I']) for c in cuts]
        gov_t, gov_c = max(rows, key=lambda r: r['tension']), max(rows, key=lambda r: r['compression'])
        slot = [r for r in rows if nut['roof_z'] - 3 < r['z'] < nut['roof_z']]          # through the nut slot
        lock, rod = W * (yL - LOCK_Y), W * yL
        lim = MOMENTARY if factor > 1 else SUSTAINED
        out['cases'][name] = dict(
            kind=loads[base]['kind'] + (f', x{factor:g} momentary' if factor > 1 else ', hanging'),
            momentary=factor > 1, factor=factor, W=W, load_y=yL, load_from_wall=yL + 21.0,
            lock_line_Nm=lock / 1000, rod_axis_Nm=rod / 1000, lock_line_vs_j=lock / ref_lock, rod_axis_vs_j=rod / ref_rod,
            side_wall_sigma=side_sigma, side_wall_tau=side_tau, back_wall_sigma=back_sigma, back_wall_tau=back_tau,
            neck_sigma=neck_sigma, neck_tau=neck_tau,
            interface_z_tension=gov_t['tension'], interface_z_tension_at=gov_t['z'],
            interface_z_compression=gov_c['compression'], interface_z_compression_at=gov_c['z'],
            nut_slot_z_tension=max(r['tension'] for r in slot),
            lock_nut_roof_bearing=W / nut['bearing_area'], lock_nut_roof_shear=W / nut['punching_area'],
            lock_shank_tension=W / M3_AS,
            max_sigma_along=max(side_sigma, back_sigma, neck_sigma, W / M3_AS),
            max_tau_interlayer=max(side_tau, back_tau, neck_tau, W / nut['punching_area']),
            max_z=max(gov_t['tension'], gov_c['compression'], W / nut['bearing_area']), limits=lim)
    out['sections'] = dict(side_wall=dict(y=y_side, area=sp['area'], I=sp['I']),
                           back_wall=dict(x=x_back, area=bp['area'], I=bp['I'], t=bp['t'], h_equiv=bp['h']),
                           neck=dict(y=y_neck, area=npp['area'], I=npp['I']),
                           interface_cuts=len(cuts), interface_cut_z=[c['z'] for c in cuts], nut=nut)
    out['limits'] = dict(sustained=SUSTAINED, momentary=MOMENTARY, status=PH.LIMIT_STATUS)
    out['model'] = ('Half the load on each side rim at its inner face. Side wall: cantilever from the back corner, '
                    'top fibre along the layers, plus 1.5 V/A. Back wall beside the neck: bending (top fibre, along '
                    'the layers) plus the side wall\'s moment as torsion, whose peak shear on the vertical faces is '
                    'interlayer (rectangle, t = section depth, h = area / t). Neck at the plate: the whole load as a '
                    'cantilever. Tongue + plate: ring_holder.support_report\'s model on cuts at every change of '
                    'section, incl. through the nut slot; the lock charged with the whole load: nut-roof bearing '
                    f'(ISO M3 nut, s {NUT_M3_S}, minus the bore), punching through the roof-to-bore-end web, M3 shank.')
    return out


# ------------------------------------------------------------------ the wedge: spreading, droop and stress (FE)
# The throat is a V: each racket hangs wedged between the two inner rim rounds where its outline is 70 mm wide. Its
# frame surface there leans ALPHA from vertical, so the rim takes the contact normal (cos a, -sin a) plus friction
# down the slope: per arm, vertical V/2 and outward H = V/2 (cos a - mu sin a) / (sin a + mu cos a). The two arms'
# pushes cancel inside the part, so the clamp, the dovetail and the rod see only V: the spreading is the collar's.
# The rim shape cannot change H (the normal is the frame's); only friction can (a grippy liner: mu 0.6 -> H x 0.58).
RACKETS = dict(tennis=dict(kg=0.30, frame=24.0, alpha=30.5), squash=dict(kg=0.15, frame=20.0, alpha=30.1))
# throat lean at the 70 mm width, from the concept sketch's generic outlines
# (its racket sketch: tennis 685 / head 270 / split 265, squash 686 / 215 / 345): tan a = 0.590 / 0.580
FE_CASES = dict(        # front to back, packed against the lips (the front racket is the one measured)
    realistic=[('squash', 0.15), ('squash', 0.15), ('tennis', 0.30), ('tennis', 0.30)],   # 0.9 kg
    design=[('tennis', 0.30)] * 4,                                                       # 1.2 kg
    front=[('squash', 1.20)])                                                            # all 1.2 kg on the front frame
MU = dict(nominal=0.3, none=0.0)          # PETG on painted frames: unknown; 0.3 nominal, 0 the worst push
FE_BIN = Path('/Applications/FreeCAD.app/Contents/Resources/bin')
FE_H = 2.5              # mm, largest element (quadratic tets): coarse; finer meshes come out up to ~2.5 % softer
                        # (1.5 % at 1.6 mm on cdad0bb, ~2.5 % in other runs), the ratio new / cdad0bb stays 4.67x
FE_THREADS = 1          # threads per mesher / solver process: one keeps the mesh and every solve deterministic
FE_PARALLEL = 3         # load cases solved at once, each its own single-threaded CalculiX (memory: up to ~1.5 GB each)
FE_E, FE_NU = PH.PETG_BASIC['E_flex_xy'], 0.38       # solid PETG: the skins are all perimeters (PRINT_SETTINGS)
TONGUE_FRONT = 4.85     # mm: the tongue meets the plate's back face (y 23.3) over |x| <= 4.93; it is held rigid
FE_EXCLUDE = 4.0        # mm: stresses within this of a load node or of the held face are not screened (singular)


def wedge_k(alpha_deg, mu):
    a = math.radians(alpha_deg)
    return (math.cos(a) - mu * math.sin(a)) / (math.sin(a) + mu * math.cos(a))


def _fe_mesh(shape, work, seed=None):
    """Quadratic tets (gmsh), straight-sided; retried with other algorithms until no element is degenerate. seed: gmsh's
    Mesh.RandomSeed (None: its default, the production mesh; another seed gives another mesh of the same geometry:
    the mesh-variation measurement, holder fe_mesh_noise.py)."""
    step = work / 'part.step'
    shape.exportStep(str(step))
    for alg, h in ((10, FE_H), (1, FE_H), (10, FE_H * .92), (1, FE_H * .92), (4, FE_H)):
        geo, inp = work / 'mesh.geo', work / 'mesh.inp'
        geo.write_text(f'Merge "{step}";\nMesh.CharacteristicLengthMax = {h};\nMesh.CharacteristicLengthMin = 0.8;\n'
                       f'Mesh.ElementOrder = 2;\nMesh.SecondOrderLinear = 1;\nMesh.Algorithm3D = {alg};\n'
                       f'Mesh.Optimize = 1;\nMesh.SaveAll = 1;\nMesh.Format = 39;\n'
                       + (f'Mesh.RandomSeed = {seed};\n' if seed is not None else '') + f'Mesh 3;\nSave "{inp}";\n')
        subprocess.run([str(FE_BIN / 'gmsh'), '-nt', str(FE_THREADS), str(geo), '-0'], check=True, capture_output=True)
        nodes, elems, mode = [], [], None
        for line in inp.read_text().splitlines():
            if line.startswith('*'):
                mode = 'n' if line.upper().startswith('*NODE') else ('e' if 'C3D10' in line.upper() else None)
            elif mode == 'n':
                nodes.append([float(v) for v in line.split(',')])
            elif mode == 'e':
                elems.append([int(v) for v in line.split(',') if v.strip()])
        N, E = np.array(nodes), np.array(elems)
        assert np.all(N[:, 0] == np.arange(1, len(N) + 1)), 'node ids not contiguous'
        X = N[:, 1:]
        a, b, c, e = (X[E[:, k] - 1] for k in (1, 2, 3, 4))
        if (np.einsum('ij,ij->i', np.cross(b - a, c - a), e - a) / 6).min() > 1e-8:
            return X, E
    raise RuntimeError('no non-degenerate FE mesh')


def _contact(d, alpha, X):
    """Node mask on the inner rim rounds where a throat leaning alpha touches them (both sides)."""
    L = layout(d)
    a, rt = math.radians(alpha), d['top_r']
    cx, cz = L['xin'] + rt - rt * math.cos(a), L['top'] - rt + rt * math.sin(a)
    return np.hypot(np.abs(X[:, 0]) - cx, X[:, 2] - cz) < .9


def fe_prepare(shape, d, work, cases=('realistic', 'design', 'front'), mus=('nominal', 'none'), stress=True,
               rigid=None, held=None, seed=None):
    """The FE model of fe_report, written to `work`: the mesh, the held and watched node sets, every load case's
    nodal loads, the shared deck model.inp (nodes, elements, sets, material) and one case<k>.inp per load case, each
    solved alone (fe_solve). Returns the job fe_collect reads."""
    L = layout(d)
    cut = shape.cut(Part.makeBox(300, 23.3 + 100, 300, V(-150, -100, -150))) if held is None else shape
    X, E = _fe_mesh(cut, work, seed)
    hold = held if held is not None else (lambda X: (np.abs(X[:, 1] - 23.3) < 1e-6) & (np.abs(X[:, 0]) <= TONGUE_FRONT))
    held = np.nonzero(hold(X))[0] + 1
    lip = np.nonzero((np.abs(np.abs(X[:, 0]) - d['opening'] / 2) < .6) & (np.abs(X[:, 1] - L['yl']) < 1.2)
                     & (X[:, 2] > L['top'] - 12) & (X[:, 2] < L['top'] - 2))[0] + 1
    assert len(lip) >= 4 and len(held) >= 20, (len(lip), len(held))
    steps, loaded = [], np.zeros(len(X), bool)
    for case in cases:
        for mu_name in mus:
            mu = MU[mu_name]
            loads, front, y1 = {}, None, L['y_in1']
            # Generic loads fit every pocket: 1.2 kg, a 30-degree neck slope and no friction are the
            # adverse wedge assumption. The example racket pack remains a default regression only.
            if case == 'generic-front':
                load_items = [(dict(frame=min(20.0, d['pocket_d'] - 12.0), alpha=30.0), SET_KG)]
            elif case == 'generic-distributed':
                load_items = [(dict(frame=(d['pocket_d'] - 12.0) / 4, alpha=30.0), SET_KG / 4)] * 4
                y1 = L['y_tip']
            else:
                load_items = [(RACKETS[kind], kg) for kind, kg in FE_CASES[case]]
            for j, (r, kg) in enumerate(load_items):
                ya, y1 = y1 - r['frame'], y1
                m = _contact(d, r['alpha'], X) & (X[:, 1] >= max(ya, L['y_root'])) & (X[:, 1] <= min(y1, L['y_tip']))
                y1 = ya
                ns = np.nonzero(m)[0] + 1
                assert len(ns) >= 8, (case, j, len(ns))
                W = kg * G
                k = wedge_k(r['alpha'], mu)
                for side in (1.0, -1.0):                   # each arm takes V/2 and H, however many nodes it has
                    arm = ns[np.sign(X[ns - 1, 0]) == side]
                    assert len(arm) >= 4, (case, j, side, len(arm))
                    for n in arm:
                        f = loads.get(n, (0.0, 0.0))
                        loads[n] = (f[0] + side * k * W / 2 / len(arm), f[1] - W / 2 / len(arm))
                loaded[ns - 1] = True
                if j == 0:
                    front = (ns, r['alpha'])
            steps.append(dict(case=case, mu=mu_name, loads=loads, front=front))
    watch = sorted(set(lip.tolist()) | {int(n) for st in steps for n in st['front'][0]})
    with open(work / 'model.inp', 'w') as f:
        f.write('*NODE, NSET=Nall\n')
        f.write(''.join(f'{i + 1},{p[0]:.6f},{p[1]:.6f},{p[2]:.6f}\n' for i, p in enumerate(X)))
        stiff = np.zeros(len(E), bool) if rigid is None else rigid(X[E[:, 1:5] - 1].mean(axis=1))
        f.write('*ELEMENT, TYPE=C3D10, ELSET=Eall\n' + ''.join(','.join(map(str, e)) + '\n' for e in E[~stiff]))
        if stiff.any():
            f.write('*ELEMENT, TYPE=C3D10, ELSET=Erigid\n' + ''.join(','.join(map(str, e)) + '\n' for e in E[stiff]))
        for name, ids in (('HELD', held), ('WATCH', watch)):
            f.write(f'*NSET, NSET={name}\n' + ''.join(','.join(map(str, ids[k:k + 12])) + '\n' for k in range(0, len(ids), 12)))
        f.write(f'*MATERIAL, NAME=PETG\n*ELASTIC\n{FE_E},{FE_NU}\n*SOLID SECTION, ELSET=Eall, MATERIAL=PETG\n')
        if stiff.any():
            f.write(f'*MATERIAL, NAME=RIGID\n*ELASTIC\n{FE_E * 1e3},{FE_NU}\n*SOLID SECTION, ELSET=Erigid, MATERIAL=RIGID\n')
    for k, st in enumerate(steps):
        with open(work / f'case{k}.inp', 'w') as f:
            f.write('*INCLUDE, INPUT=model.inp\n*STEP\n*STATIC\n*BOUNDARY\nHELD,1,3,0.\n*CLOAD, OP=NEW\n')
            f.write(''.join(f'{n},1,{fx:.8g}\n{n},3,{fz:.8g}\n' for n, (fx, fz) in st['loads'].items()))
            f.write('*NODE PRINT, NSET=WATCH\nU\n' + ('*EL PRINT, ELSET=Eall\nS\n' if stress else '') + '*END STEP\n')
    C = X[E[:, 1:5] - 1].mean(axis=1)
    near = np.zeros(len(E), bool)
    from scipy.spatial import cKDTree
    tree = cKDTree(C)
    for idx in tree.query_ball_point(X[loaded], FE_EXCLUDE):
        near[idx] = True
    near |= (C[:, 1] < 23.3 + FE_EXCLUDE) | (C[:, 1] < PF)          # the held plate and the plate itself
    return dict(work=work, X=X, E=E, C=C, near=near, steps=steps, lip=lip, stress=stress)


class _FeSlot:
    """One of DOWEL_FE_SLOTS CalculiX slots shared by every process of a run (lock files in DOWEL_FE_SLOT_DIR); without
    them, any number. Bounds the solver's memory (up to ~1.5 GB a solve), never its result."""
    def __enter__(self):
        import fcntl
        root, n = os.environ.get('DOWEL_FE_SLOT_DIR'), int(os.environ.get('DOWEL_FE_SLOTS', '0'))
        self.fd = None
        while root and n:
            for i in range(n):
                fd = os.open(os.path.join(root, f'fe-slot-{i}'), os.O_CREAT | os.O_RDWR)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self.fd = fd
                    return self
                except OSError:
                    os.close(fd)
            time.sleep(.05)
        return self

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)                            # closing releases the lock


def fe_solve(job, k, started=None, timeout=None):
    """CalculiX on load case k of fe_prepare's job, alone in its own process with one thread (the same deck, mesh
    and solver as the earlier one-job-all-steps solve; its first step is byte-identical, later steps differed in the
    7th digit because CalculiX solved each step from the previous one's state). started(): called once the case
    holds a solver slot. Returns its displacements (WATCH) and stresses (Eall) block."""
    work = job['work']
    with _FeSlot():
        if started:
            started()
        env = dict(os.environ, OMP_NUM_THREADS=str(FE_THREADS))
        run = subprocess.run([str(FE_BIN / 'ccx'), f'case{k}'], cwd=work, capture_output=True, text=True, env=env,
                             timeout=timeout)
    if run.returncode or '*ERROR' in run.stdout:
        raise RuntimeError('ccx: ' + run.stdout[-1500:])
    text = (work / f'case{k}.dat').read_text()
    blocks = []
    for section in text.split(' displacements')[1:]:
        body, _, rest = section.partition(' stresses')
        rows = body.split('\n', 2)[2].split()                 # past the title line and the blank line
        U = np.array(rows, float).reshape(-1, 4)
        S = np.array(rest.split('\n', 2)[2].split(), float).reshape(-1, 8) if rest else np.zeros((0, 8))
        blocks.append(dict(U={int(r[0]): [float(q) for q in r[1:]] for r in U}, S=S))
    assert len(blocks) == 1, (k, len(blocks))
    return blocks[0]


def fe_collect(job, blocks, t0):
    """The rows of fe_report from every case's solved block (fe_solve), in fe_prepare's order."""
    X, E, C, near, steps, lip = job['X'], job['E'], job['C'], job['near'], job['steps'], job['lip']
    assert len(blocks) == len(steps), (len(blocks), len(steps))
    out = dict(nodes=len(X), elements=len(E), seconds=0.0, cases={})
    for st, blk in zip(steps, blocks):
        ns, al = st['front']
        def per_arm(nodes):                             # mean outward and vertical motion of each arm's nodes
            out_ = []
            for side in (1.0, -1.0):
                a = nodes[np.sign(X[nodes - 1, 0]) == side]
                u = np.array([blk['U'][int(n)] for n in a])
                out_.append((float(side * u[:, 0].mean()), float(u[:, 2].mean())))
            return out_
        (oR, zR), (oL, zL) = per_arm(ns)
        (lR, _), (lL, _) = per_arm(lip)
        ux, uz = (oR + oL) / 2, (zR + zL) / 2           # the two arms weighted equally
        row = dict(d70=oR + oL, d40=lR + lL, down=-uz, drop=-uz + ux / math.tan(math.radians(al)))
        if job['stress']:
            S = blk['S']
            order = np.argsort(E[:, 0])
            el = order[np.searchsorted(E[order, 0], S[:, 0].astype(int))]     # element id -> row of E
            keep = ~near[el]
            sxx, syy, szz, sxy, sxz, syz = (S[keep, k] for k in range(2, 8))
            inplane = (sxx + syy) / 2 + np.sqrt(((sxx - syy) / 2) ** 2 + sxy ** 2)    # along the layers, tension
            mises = np.sqrt(.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2) + 3 * (sxy ** 2 + sxz ** 2 + syz ** 2))
            ip = int(np.argmax(inplane))
            row.update(sigma_along=float(inplane.max()), sigma_along_at=[round(float(v), 1) for v in C[el[keep][ip]]],
                       sigma_z=float(szz.max()), tau_interlayer=float(np.sqrt(sxz ** 2 + syz ** 2).max()),
                       von_mises=float(mises.max()))
        out['cases'][f"{st['case']}/{st['mu']}"] = row
    out['seconds'] = round(time.time() - t0, 2)
    out['model'] = (f'C3D10 (gmsh, h <= {FE_H} mm), CalculiX linear static, solid PETG E {FE_E:g} MPa nu {FE_NU}; the '
                    'tongue held rigid over its footprint on the plate (receiver, clamp and rod rigid: their part is '
                    'estimated separately); each racket a line load on both inner rim rounds over its frame thickness, '
                    'front-packed against the lips; stresses: element integration points, not within '
                    f'{FE_EXCLUDE:g} mm of a load node or of the held face, nominal (no notch, anisotropy or creep); '
                    'each load case solved alone')
    return out


def fe_report(shape, d, cases=('realistic', 'design', 'front'), mus=('nominal', 'none'), stress=True, rigid=None,
              held=None, seed=None):
    """Linear static FE of the part with the tongue held rigid (cut at the plate's back face, held over the tongue's
    footprint): for every case and friction, the front racket's d70 (change of the 70 mm gap at its throat: twice the
    outward motion of its contact), d40 (change of the 40 mm opening at the lip ends), down (vertical at its contact)
    and drop (how far it sinks: down + outward / tan a); with stress, the screened stress maxima in the collar.
    rigid(centroids) -> element mask made 1000x stiffer (the study's split by region); held(X) -> node mask held
    instead of the tongue's footprint (the study's clamp-front model). Every load case is its own single-threaded
    CalculiX process, FE_PARALLEL at once (memory), on the one mesh."""
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        job = fe_prepare(shape, d, Path(tmp), cases, mus, stress, rigid, held, seed)
        with ThreadPoolExecutor(max_workers=FE_PARALLEL) as pool:
            blocks = list(pool.map(lambda k: fe_solve(job, k), range(len(job['steps']))))
    return fe_collect(job, blocks, t0)


# ------------------------------------------------------------------ bed edges: which a racket can reach, how protected
FIRST_LAYER = 0.2       # mm: the first layer, printed on the bed
BULGE = 0.2             # mm: first-layer squish (elephant foot) past the run-out, uncompensated
PROBE_R = 5.5           # mm: half the thinnest racket part (an 11 mm frame beam), as a free sphere: conservative
PROBE_DEG = (45.0, 50.0, 65.0, 80.0, 89.0, 90.0)   # approach directions below horizontal, incl. straight up from below
PROBE_SAMPLES = (0.0, .25, .5, .75, 1.0)           # along each edge, both ends included
EXPOSURE_SAMPLES = (.25, .75)                      # each edge is one extruded / revolved piece: its section is constant
FINISH_RULE = 'all'     # deburr every bed edge in front of the plate: the collar's (walls, corners, lips, lip ends,
                        # inside and out) and the neck's two sides. A sampled probe can prove an edge reachable, never
                        # unreachable: an edge it does not reach is INCONCLUSIVE and is deburred all the same.


def _bed_items(shape, d, fractions=PROBE_SAMPLES):
    """The part's bed edges in front of the plate front, sampled at `fractions` of their length (and at
    EXPOSURE_SAMPLES): point, outward horizontal normal of the face rising from the edge, the edge's tangent."""
    L = layout(d)
    nh = HS.base().BoundBox.XMax
    items = []
    for e in shape.Edges:
        bb = e.BoundBox
        if bb.ZMax > BED + 1e-6 or bb.YMax <= PF + 1e-6:
            continue
        p0, p1 = e.ParameterRange
        pm = e.valueAt((p0 + p1) / 2)
        rising = [f for f in shape.ancestorsOfType(e, Part.Face)         # the face rising from the bed (not the bed face,
                  if abs(f.normalAt(*f.Surface.parameter(pm)).z) < .99]  # whatever its surface type)
        if not rising:
            continue
        f = rising[0]

        def at(k):
            t = p0 + k * (p1 - p0)
            p = e.valueAt(t)
            n = f.normalAt(*f.Surface.parameter(p))
            h = V(n.x, n.y, 0); h.normalize()
            tg = e.tangentAt(t); tg.normalize()
            return p, h, tg
        neck = bb.XMin >= -nh - 1e-6 and bb.XMax <= nh + 1e-6 and bb.YMax <= L['yb'] + 1e-6
        items.append(dict(edge=e, samples=[at(k) for k in fractions], expo_samples=[at(k) for k in EXPOSURE_SAMPLES],
                          mid=at(.5), neck=neck, length=e.Length))
    return items


def exposure_deg(shape, p, h, tg, bulge=BULGE):
    """Measured on the solid's section through p, square to the edge: the shallowest approach (deg below horizontal)
    at which a racket surface reaches the first layer, bulged `bulge` past its outline, before the rest of the wall."""
    pts = []
    for w in shape.slice(tg, tg.dot(p)):
        for q in w.discretize(Distance=.02):
            r = q - p
            if r.Length < 8:
                pts.append((r.dot(h), q.z - BED))
    pts = np.array(pts)
    layer = pts[:, 1] <= FIRST_LAYER + 1e-9
    bead = pts[layer] + np.array([bulge, 0.0])
    body = pts[~layer]
    for phi in np.arange(0.0, 90.01, .25):
        u = np.array([math.cos(math.radians(phi)), -math.sin(math.radians(phi))])
        if (bead @ u).max() >= (body @ u).max() - 1e-9:
            return float(phi)
    return 90.0


def _obstacles():
    obs = [Part.read(str(CAD / f'{k}.step')) for k in ('clamp-front', 'clamp-rear', 'cover')]
    obs.append(Part.makeCylinder(11.0, 800, V(0, 0, -400)))                       # the rod
    obs.append(Part.makeBox(800, 100, 800, V(-400, -21 - 100, -400)))              # the wall
    return obs


def probe_ball(p, h, phi):
    """The probe sphere touching the edge point p (outward horizontal normal h) from phi deg below horizontal, clear of
    the bulged first layer by 0.05 mm."""
    a = math.radians(phi)
    return Part.makeSphere(PROBE_R, p + (h * math.cos(a) + V(0, 0, -math.sin(a))) * (PROBE_R + BULGE + .05))


def ball_free(ball, shape, obstacles):
    """The probe sphere meets nothing: its centre is at least its radius from every solid (exact for a sphere, and
    a centre inside a solid is at distance 0)."""
    c, r = ball.BoundBox.Center, PROBE_R - 1e-6
    pt = Part.Vertex(c)
    for o in obstacles + [shape]:
        bb = o.BoundBox
        gap = math.dist((0, 0, 0), [max(0.0, lo - q, q - hi) for q, lo, hi in
                                    ((c.x, bb.XMin, bb.XMax), (c.y, bb.YMin, bb.YMax), (c.z, bb.ZMin, bb.ZMax))])
        if gap >= r:
            continue
        if o.distToShape(pt)[0] < r:
            return False
    return True


def apply_rule(rows, d, rule=FINISH_RULE):
    """The deburr list: 'all' (every bed edge in front of the plate); 'collar' (all but the neck's: a27b92f's list) and
    'inner' (only those facing the pocket) are the check's negatives."""
    L = layout(d)
    for r in rows:
        q = (r['mid'][0] + 3 * r['normal'][0], r['mid'][1] + 3 * r['normal'][1])
        inner = abs(q[0]) < d['pocket_w'] / 2 and L['y_in0'] < q[1] < L['y_in1']
        r['finish'] = dict(all=True, collar=not r['neck'], inner=inner)[rule]
    return rows


def bed_edge_report(shape, d, rule=FINISH_RULE, obstacles=None, fractions=PROBE_SAMPLES, degs=PROBE_DEG, exposure=True, minimum_exposure=None):
    """Every bed edge in front of the plate: 'reachable' if a free PROBE_R sphere touches it (at any of `fractions`
    along it, from any of `degs`) without meeting the holder, the clamp, its cover, the rod or the wall, else
    'inconclusive' (never proof that a racket cannot get there); its exposure angle; and the deburr list (`rule`)."""
    obs = _obstacles() if obstacles is None else obstacles
    rows = []
    for it in _bed_items(shape, d, fractions):
        found = None
        for p, h, _ in it['samples']:
            for phi in degs:
                if ball_free(probe_ball(p, h, phi), shape, obs):
                    found = dict(at=[round(p.x, 3), round(p.y, 3), round(p.z, 3)], deg=phi)
                    break
            if found:
                break
        expo = min(exposure_deg(shape, p, h, tg) for p, h, tg in it['expo_samples']) if exposure else float('nan')
        if minimum_exposure is not None and not it['neck'] and expo < minimum_exposure:
            raise AssertionError(f'collar bed edge exposed below {minimum_exposure} deg: {expo:.3f}')
        p, h, _ = it['mid']
        rows.append(dict(mid=[round(p.x, 3), round(p.y, 3), round(p.z, 3)], normal=[round(h.x, 3), round(h.y, 3)],
                         length=round(it['length'], 2), neck=it['neck'], reach='reachable' if found else 'inconclusive',
                         reachable=bool(found), probe=found, exposure_deg=expo))
    return apply_rule(rows, d, rule)


# ------------------------------------------------------------------ outputs
def pose_offset(shape):
    """As installed, no rotation: centred on x and on the y extent, the bed (z -14) at z 0."""
    bb = shape.optimalBoundingBox(False, False)
    return (0.0, -(bb.YMin + bb.YMax) / 2, -BED)


def print_pose(shape):
    pose = shape.copy()
    pose.translate(V(*pose_offset(shape)))
    return pose


def export(shape):
    SE.write_step(CAD / f'{CODE}.step', shape.exportStep)          # same geometry: the file stays
    HS.mesh_of(print_pose(shape)).write(str(PRINT / f'{CODE}.stl'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


PRINT_SETTINGS = dict(
    printer='Bambu H2S, 0.4 mm nozzle', filament='Bambu PETG Basic', pose='as the STL lies: collar flat on the bed '
    'with the tongue bottom (first layer), tongue and plate standing', supports='none', layer='0.20 mm',
    walls='5 wall loops', infill='100 %, sparse infill pattern Rectilinear (Bambu Studio refuses 100 % with the default '
    'Grid): the stiffness is computed for solid PETG; the 3 mm skins round the two sealed cavities are all perimeters anyway', seam='Back (on the tongue)', brim='none needed; add one if a corner lifts',
    optional='variable layer height on the top 4 mm (smoother rim)', nut='press the M3 nut into the slot from the back',
    elephant_foot='Elephant foot compensation 0.15 mm (the Bambu default): keep it',
    cavities='two sealed voids inside the back wall (the box section): nothing to do, the slicer prints round them; '
             'do not add a modifier that fills them',
    finish='after printing, break every bottom edge in front of the plate with a deburring tool, about 0.3 mm: the '
           'collar\'s walls, corners, lips and lip ends, inside and outside, and the neck\'s two sides')


CDAD0BB_STEP = CAD / 'archive' / 'cdad0bb-racket-holder.step'   # git cdad0bb:cad/accessories/racket-holder.step, byte for byte
CDAD0BB_SHA256 = '2c71aa91f2fa9ed56efe70912078362f281be9106f591385cdd4c2c58ff7104d'


def cdad0bb_shape():
    """The part Andrey printed: cad/accessories/racket-holder.step as committed at cdad0bb (historical path). Read from
    its copy in the tree (cad/accessories/archive/, sha256-pinned: no check reads a repository's history), else rebuilt
    from DESIGN_CDAD0BB (then nothing saved for it is reused: its FE identity differs)."""
    import tempfile
    if CDAD0BB_STEP.exists() and sha(CDAD0BB_STEP) == CDAD0BB_SHA256:
        sh = Part.read(str(CDAD0BB_STEP))
        return Part.Solid(sh.Solids[0]), 'historical cdad0bb:cad/accessories/racket-holder.step (its copy cad/accessories/archive/cdad0bb-racket-holder.step)'
    return build_shape(DESIGN_CDAD0BB)[0], 'rebuilt from DESIGN_CDAD0BB (its copy missing or changed)'


def stiffness_summary(new, old):
    """Ratios old / new of the realistic-load spreading and droop (nominal friction, and none)."""
    out = {}
    for key, row in new['cases'].items():
        if key in old['cases']:
            o = old['cases'][key]
            out[key] = {m: o[m] / row[m] for m in ('d70', 'd40', 'down', 'drop')}
    return out


def geometry_brep(shape):
    """Complete BRep without triangulation or the transient Checked bit in topology flags.

    Meshing clears Checked on faces, while isValid sets it. It is validation bookkeeping, not geometry. Keep
    every other topology flag, tolerance, orientation, curve and surface; only flag records followed by topology
    references are normalized. This also distinguishes the equal-volume rotated-cylinder cache negative.
    """
    import re
    return re.sub(r'(?m)^([01]{2})[01]([01]{4})(?=\n(?:[+-]\d|\*))', r'\g<1>0\2',
                  shape.cleaned().exportBrepToString())


def fe_identity(shape, d):
    """Exact inputs of the build's default FE solve, for safe reuse by the audit (never geometry fingerprints)."""
    physical = dict(FE_H=FE_H, FE_THREADS=FE_THREADS, FE_E=FE_E, FE_NU=FE_NU, FE_EXCLUDE=FE_EXCLUDE, TONGUE_FRONT=TONGUE_FRONT,
                    G=G, FE_BIN=str(FE_BIN), FE_CASES=FE_CASES, RACKETS=RACKETS, MU=MU, PF=PF, BED=BED)
    payload = [sha(__file__), geometry_brep(shape), d, physical]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def obstacle_identity(obstacles):
    return hashlib.sha256(''.join(o.cleaned().exportBrepToString() for o in obstacles).encode()).hexdigest()


def results_seal(identity, results):
    """sha256 of saved results bound to the identity of the inputs they were computed from (as the JSON record holds
    them): u_holder_check.py reuses a saved FE / bed-edge block only when its seal verifies, so a hand edit fails."""
    canonical = json.loads(json.dumps(results, default=float))
    return hashlib.sha256(json.dumps([identity, canonical], sort_keys=True).encode()).hexdigest()


def build():
    t0 = time.time()
    shape, d = build_shape()
    export(shape)
    bb = shape.optimalBoundingBox(False, False)
    m = measure(shape, d)
    loads = load_report(shape, d)
    bed = bed_edge_report(shape, d)
    fe = fe_report(shape, d)
    old, old_src = cdad0bb_shape()
    fe_old = fe_report(old, dict(DESIGN_CDAD0BB))
    fe_id, old_id, obs_id = fe_identity(shape, d), fe_identity(old, DESIGN_CDAD0BB), obstacle_identity(_obstacles())
    rep = dict(source_sha256=sha(__file__), hook_shapes_sha256=sha(HERE / 'hook_shapes.py'),
               hook_j_step_sha256=sha(CAD / 'hook-j.step'),
               coordinates='Clamp-local: rod axis x=y=0, wall y=-21, receiver centre z=0, +y room (after the 5 mm setback)',
               interface='hook_shapes.base(): hook-j.step as saved, cut at the plate front y 27.3',
               status='Stiffened 2026-10-31 after Andrey\'s print of cdad0bb (the U spread open): unprinted; no load rating.',
               design=DESIGN, layout={k: v for k, v in layout(DESIGN).items() if isinstance(v, (int, float, str))},
               step=f'cad/accessories/{CODE}.step', stl=f'print/accessories/{CODE}.stl',
               print_translation=pose_offset(shape), print_settings=PRINT_SETTINGS,
               size=[bb.XLength, bb.YLength, bb.ZLength], volume_mm3=shape.Volume,
               mass_g_petg=shape.Volume * PH.PETG_BASIC['density'] * 1e-3,
               measured=m, loads=loads, bed_edges=bed, fe=fe, fe_input=fe_id, fe_seal=results_seal(fe_id, fe),
               bed_obstacles=obs_id, bed_seal=results_seal([fe_id, obs_id], bed),
               cdad0bb=dict(source=old_src, fe_input=old_id, mass_g_petg=old.Volume * PH.PETG_BASIC['density'] * 1e-3, fe=fe_old,
                            fe_seal=results_seal(old_id, fe_old)),
               stiffer=stiffness_summary(fe, fe_old), racket_model=RACKETS, fe_cases=FE_CASES, friction=MU,
               seconds=round(time.time() - t0, 2))
    (CAD / f'{CODE}.json').write_text(json.dumps(rep, indent=1, default=float) + '\n')
    return rep, shape


# ------------------------------------------------------------------ preview (matplotlib, from the saved STEP / meshes)
def render():
    """drawings/accessories/u-holder.png: on the clamp and the rod with a ghost tennis racket, and the print pose."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    def tess(shape, defl=.15, max_edge=None):
        m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=defl, AngularDeflection=.3, Relative=False)
        P, T = m.Topology
        P, T = np.array([(p.x, p.y, p.z) for p in P]), np.array(T)
        return fine(P, T, max_edge)

    def fine(P, T, max_edge=None):
        if max_edge is None:
            return P, T
        tris = list(P[T])                       # split long triangles (matplotlib sorts whole polygons by depth)
        out = []
        while tris:
            t = tris.pop()
            e = [np.linalg.norm(t[(i + 1) % 3] - t[i]) for i in range(3)]
            i = int(np.argmax(e))
            if e[i] <= max_edge:
                out.append(t); continue
            a, b, c = t[i], t[(i + 1) % 3], t[(i + 2) % 3]
            mid = (a + b) / 2
            tris += [np.array([a, mid, c]), np.array([mid, b, c])]
        out = np.array(out)
        return out.reshape(-1, 3), np.arange(len(out) * 3).reshape(-1, 3)

    geo = json.loads((DRAW / 'geometry.json').read_text())

    def from_geo(k, max_edge=6.0):
        return fine(np.array(geo[k]['vertices']), np.array(geo[k]['triangles']), max_edge)
    holder = Part.read(str(CAD / f'{CODE}.step'))
    parts = [('holder', tess(holder, max_edge=4.0), '#4a5058')]
    for k, col in (('clamp-rear', '#3d4148'), ('clamp-front', '#3d4148'), ('cover', '#454a52')):
        parts.append((k, tess(Part.read(str(CAD / f'{k}.step')), .3, 6.0), col))
    for k in ('clamp-bolt-0', 'clamp-bolt-1', 'lock-bolt'):
        parts.append((k, from_geo(k), '#9aa0a6'))
    rodP, rodT = np.array(geo['dowel']['vertices']), np.array(geo['dowel']['triangles'])
    rodP = rodP.copy(); rodP[:, 2] *= 1.25
    parts.append(('rod', fine(rodP, rodT, 6.0), '#d9b77e'))
    light = np.array([-.35, .55, .75]); light /= np.linalg.norm(light)

    def draw(ax, items, view, lim, ghost=None, floor=None):
        ax.computed_zorder = False
        if floor is not None:
            ax.add_collection3d(Poly3DCollection([floor], facecolors='#e9e4da', edgecolors='#b9b2a5', linewidths=.6))
        polys, cols = [], []
        for _, (P, T), col in items:
            tri = P[T]
            n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
            shade = .35 + .65 * np.clip(n @ light, 0, 1)
            base = np.array(matplotlib.colors.to_rgb(col))
            polys.append(tri); cols.append(np.clip(base[None, :] * (.55 + .75 * shade[:, None]), 0, 1))
        pc = Poly3DCollection(np.concatenate(polys), facecolors=np.concatenate(cols), edgecolors='none', linewidths=0)
        ax.add_collection3d(pc)
        if ghost is not None:
            ax.add_collection3d(Poly3DCollection([ghost], facecolors=(.94, .55, .25, .22), edgecolors=(.75, .35, .1, .8),
                                                 linewidths=.8))
        ax.view_init(*view)
        ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1]); ax.set_zlim(*lim[2])
        ax.set_box_aspect([lim[0][1] - lim[0][0], lim[1][1] - lim[1][0], lim[2][1] - lim[2][0]])
        ax.set_axis_off()

    # a ghost tennis racket (concept sketch outline: 685 long, 270 head, throat 70 wide at the rim) in the rear slot
    rep = json.loads((CAD / f'{CODE}.json').read_text())
    y_r = rep['measured']['pocket_y'][0] + 12
    L, Wd, Lh, hw, ss = 685.0, 270.0, 330.0, 16.0, 265.0
    cs, a, b = L - Lh / 2, Wd / 2, Lh / 2
    tT = -0.89                                          # tangent from the throat split to the head (the sketch's model)
    T = (a * math.cos(tT), cs + b * math.sin(tT)); tan_a = (T[0] - hw) / (T[1] - ss)
    s_rim = ss + (rep['measured']['pocket_w'] / 2 - hw) / tan_a
    zr = rep['measured']['collar_z'][1] - .5 - s_rim
    t = np.linspace(tT, math.pi - tT, 80)
    outline = [(-hw, 0), (hw, 0), (hw, ss)] + list(zip(a * np.cos(t), cs + b * np.sin(t))) + [(-hw, ss)]
    zlo, zhi = -150.0, 230.0

    def clip(poly, keep):                       # Sutherland-Hodgman against one horizontal line, in (x, z)
        out = []
        for i, q in enumerate(poly):
            p0 = poly[i - 1]
            if keep(q):
                if not keep(p0):
                    out.append(_cross(p0, q))
                out.append(q)
            elif keep(p0):
                out.append(_cross(p0, q))
        return out

    def _cross(p, q):
        zc = zlo if (p[1] - zlo) * (q[1] - zlo) < 0 else zhi
        f = (zc - p[1]) / (q[1] - p[1])
        return (p[0] + f * (q[0] - p[0]), zc)
    poly = [(x, s + zr) for x, s in outline]
    poly = clip(clip(poly, lambda q: q[1] >= zlo), lambda q: q[1] <= zhi)
    ghost = [(x, y_r, z) for x, z in poly]

    fig = plt.figure(figsize=(16, 9), dpi=110)
    ax1 = fig.add_axes([0.0, 0.0, 0.58, 0.93], projection='3d')
    draw(ax1, parts, (24, 62), ((-150, 150), (-30, 190), (-150, 230)), ghost)
    ax2 = fig.add_axes([0.56, 0.36, 0.44, 0.57], projection='3d')
    pose = print_pose(holder)
    draw(ax2, [('holder', tess(pose, max_edge=4.0), '#4a5058')], (34, 58), ((-70, 70), (-80, 80), (-2, 45)),
         floor=[(-70, -80, 0), (70, -80, 0), (70, 80, 0), (-70, 80, 0)])
    m = rep['measured']; ld = rep['loads']['cases']
    fig.text(.01, .975, 'U holder on the M4 hook clamp (unprinted, for feedback)', fontsize=15, weight='bold', va='top')
    st, fn, fo = rep['stiffer']['realistic/nominal'], rep['fe']['cases']['realistic/nominal'], rep['cdad0bb']['fe']['cases']['realistic/nominal']
    fig.text(.01, .935, f"pocket {m['pocket_w']:.0f} x {m['pocket_d']:.0f}, opening {m['opening']:.0f}; U base {m['back_wall']:.0f} deep as a "
             f"closed box (2 sealed voids, 3 mm skins), arms {m['arm_root'][0]:.0f} -> {m['arm_tip'][0]:.1f} wide; collar z "
             f"{m['collar_z'][0]:.0f} .. +{m['collar_z'][1]:.0f}; {m['from_wall']['back']:.0f} .. {m['from_wall']['front']:.1f} mm from "
             "the wall. Ghost: a 685 mm tennis racket, throat on the rims.", fontsize=9.5, va='top')
    fig.text(.58, .33, 'PRINT POSE: collar flat on the bed with the tongue bottom,\nno supports (only hook-j\'s nut-slot roof bridge).\n'
             f"{rep['size'][0]:.0f} x {rep['size'][1]:.0f} x {rep['size'][2]:.0f} mm, {rep['mass_g_petg']:.0f} g PETG, 100 % Rectilinear infill.\n\n"
             f"Realistic load (2 squash + 2 tennis, FE, friction 0.3):\n"
             f"  70 gap opens {fn['d70']:.2f} mm (cdad0bb {fo['d70']:.2f}): {st['d70']:.1f}x less\n"
             f"  40 opening   {fn['d40']:.2f} mm (cdad0bb {fo['d40']:.2f}): {st['d40']:.1f}x less\n"
             f"  droop        {fn['down']:.2f} mm (cdad0bb {fo['down']:.2f}): {st['down']:.1f}x less\n"
             f"1.2 kg at the front: {ld['front']['lock_line_vs_j']:.2f}x / {ld['front']['rod_axis_vs_j']:.2f}x a 5 kg J hook\n"
             'R3 rims, R2.1 lower rounds; deburr the bed edges.',
             fontsize=10, va='top', family='DejaVu Sans Mono')
    fig.savefig(DRAW / f'{CODE}.png', dpi=110)
    plt.close(fig)


if __name__ == '__main__':
    t0 = time.time()
    if '--render-only' not in sys.argv:
        rep, _ = build()
        m, ld = rep['measured'], rep['loads']
        print(f"pocket {m['pocket_w']:.3f} x {m['pocket_d']:.3f}, opening {m['opening']:.3f} (centre x {m['opening_centre_x']:+.3f}), "
              f"walls {m['side_walls']} back {m['back_wall']:.3f} lips {m['lips']}, collar z {m['collar_z']}, "
              f"y {m['collar_y']} (from the wall {m['from_wall']}), size {[round(v, 2) for v in rep['size']]}, "
              f"{rep['mass_g_petg']:.1f} g")
        for k, c in ld['cases'].items():
            print(f"  {k:15s} y {c['load_y']:.1f}: lock {c['lock_line_vs_j']:.3f}x rod {c['rod_axis_vs_j']:.3f}x; "
                  f"side {c['side_wall_sigma']:.2f}/{c['side_wall_tau']:.2f}  back {c['back_wall_sigma']:.2f}/{c['back_wall_tau']:.2f}  "
                  f"neck {c['neck_sigma']:.2f}/{c['neck_tau']:.2f}  tongue z {c['interface_z_tension']:.2f} at {c['interface_z_tension_at']:+.2f}"
                  f" / comp {c['interface_z_compression']:.2f}  nut slot {c['nut_slot_z_tension']:.2f}  roof {c['lock_nut_roof_bearing']:.2f}"
                  f"/{c['lock_nut_roof_shear']:.2f}  shank {c['lock_shank_tension']:.2f} MPa")
        print('  nut', ld['sections']['nut'], 'cuts', ld['sections']['interface_cuts'])
        be = rep['bed_edges']
        print(f"  bed edges: {len(be)}, reachable {sum(r['reachable'] for r in be)}, deburr {sum(r['finish'] for r in be)}, "
              f"min exposure (collar walls) {min(r['exposure_deg'] for r in be if not r['neck']):.2f} deg; inconclusive: "
              f"{[r['mid'] for r in be if not r['reachable']]}")
        for tag, fe in (('new', rep['fe']), ('cdad0bb', rep['cdad0bb']['fe'])):
            print(f"  FE {tag} ({fe['nodes']} nodes, {fe['seconds']} s):")
            for k, c in fe['cases'].items():
                print(f"    {k:18s} d70 {c['d70']:6.3f}  d40 {c['d40']:6.3f}  down {c['down']:5.3f}  drop {c['drop']:6.3f}  "
                      f"sigma along {c['sigma_along']:5.2f} z {c['sigma_z']:4.2f} tau {c['tau_interlayer']:4.2f} MPa")
        print('  stiffer (cdad0bb / new):', {k: {m: round(v, 2) for m, v in r.items()} for k, r in rep['stiffer'].items()})
        print(f"  mass {rep['mass_g_petg']:.1f} g (cdad0bb {rep['cdad0bb']['mass_g_petg']:.1f} g)")
    if '--render' in sys.argv or '--render-only' in sys.argv:
        render()
    print(f'u_holder.py ({time.time() - t0:.1f} s)')

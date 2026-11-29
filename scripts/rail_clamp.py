"""Native RAIL-CLAMP model: the rail rear clamp (one horizontal rail = the rear half of the clamp for N rods).

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/rail_clamp.py                    # parts -> cad/, print/
    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/rail_clamp.py --render           # the whole wall
    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/rail_clamp.py --render-compare   # thin vs flush

The rail belongs to the clamp-support family (band wall clamp, scripts/wall_clamp.py): at every rod it IS the band
support, exactly and whole (saddle, crossed ribs, two captive nut pockets, SPAX 5 x 50 recess under the rod, R8 outline,
its back on the wall), so the band-front, band-cover and band-cap fit unchanged and every rod position keeps the band
support's install rules. Between the rods a thin web joins the supports (owner, 2026-10-28: SECTION 'thin', 14 tall x 6
deep, an R3 cove into each support; 'flush' = the full 28 x 14.5 band all along, kept as a parameter setting). A rail
is split for the printer bed BETWEEN rods into pieces of at most K_MAX rods; a hidden dovetail tongue in the back of
the web (a flat-flanked puzzle joint under a roof, pushed in toward the wall) joins two pieces, and every gap carries
the same 1.6 mm V-groove, so the seam reads like the dummy grooves.

Built: the rail pieces of one row for N rods (print/rail-clamp/rail-<code>.stl, three of each per wall) and the key
coupon. Coordinates are
clamp-local, as wall_clamp.py: x along the wall (rod 1 at x = 0), rod axis at y = 0, the wall at y = -21, +y into the
room, z up with z = 0 at the rail centre; "Y" = distance from the wall. The band support is read from its own STEP
(cad/wall-clamp/band-support.step, built by wall_clamp.py); the manifest records its sha256 so a rebuilt support makes
this build stale.
"""
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
if '--render-worker' not in sys.argv:          # headless Blender runs this file too, without FreeCAD
    sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
    import FreeCAD as A  # noqa: E402
    import Part  # noqa: E402
    import MeshPart  # noqa: E402
    V = A.Vector
    import wall_clamp as W  # noqa: E402  (module constants only; its build is not run)
    from params import PITCH, DOWEL_D, AXIS_Y, ROD_NOMINAL  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad/rail-clamp'
PRINT = ROOT / 'print/rail-clamp'
DRAW = ROOT / 'drawings/rail-clamp'
TEXTURES = ROOT / 'drawings/textures'
BAND_STEP = {'M4': ROOT / 'cad/wall-clamp/band-support.step'}      # M4 only (2026-10-29: the M3 versions were dropped)

if '--render-worker' not in sys.argv:
    # ------------------------------------------------------------ the band support this rail repeats (wall_clamp.py)
    WALL_Y = W.WALL_Y                  # -21: the wall (and the rail's print bed)
    ROOM_Y = W.SUP_FRONT               # -6.5: the support's room face (Y 14.5)
    RAIL_D = ROOM_Y - WALL_Y           # 14.5
    HW, HH = W.BAND_HALF_W, W.BAND_HALF_H     # 23, 14: the 46 x 28 band
    BORE_R = W.BORE_R                  # 11.15: saddle bore
    BOLT_X = W.BOLT_X                  # ±16.5: clamp bolts / nut pockets
    KIT = W.KIT
    BRIDGE_LAYER = W.BRIDGE_LAYER      # 0.2: the stepped bridge over each nut pocket
    RIM = W.RIM_ROUND                  # R1.5 on the room-side rims
    CLAMP_Z = W.FAMILIES['band']['clamp_z']    # rail centres: 20 / 750 / 1480 (the band clamp rows)

    # ------------------------------------------------------------ the rail (parameters; N and PITCH set the wall)
    N = 5                              # rods per wall
    KIT_NAME = 'M4'                    # captive M4 nuts + bolts of the clamp (the band support's nut_pocket.py pockets)
    END = HW                           # rail end flush with the outer front's side (the band support's own end)
    K_MAX = 3                          # rods per piece at most; pieces split at mid-gaps
    L_MAX = 300.0                      # longest printed piece (H2S 340 / H2D 325 beds, straight)
    OVERLAP = 2.0                      # a web runs this far into the support it joins (solid there: pocket flat at 20.1)
    GROOVE = 0.8                       # every gap: a 45° V, 0.8 deep (1.6 wide) on the room face and top and bottom
    FIT = -0.05                        # dovetail flank fit per side (design value; owner's hook dovetail: -0.05 press)
    ROOF_CLEAR = 0.15                  # tongue top to socket roof, before bridge sag (one layer at 0.2 mm, see manifest)
    RIB = dict(r=0.3, protrude=0.10, lead=0.4, at=(1 / 3, 2 / 3))   # optional crush ribs on the tongue's flanks
    LEAD_IN = 0.2                      # 45° lead-in on the tongue's top edges and the socket's mouth (one layer): the
    #                                    flanks still fit over 2.05 of the tongue's 2.45 mm depth
    COVE_R = 3.0                       # R3 cove where the web's room face meets a support (shoulder Kt ~1.3 instead of
    #                                    ~2.4 for a printed sharp corner: an unvalidated estimate read from stepped-bar
    #                                    charts, not a tested number)
    # Install: each rod position exactly as a band support (README, option B): the 0.5 feeler under the SPAX head
    # (re-seat or re-drill).
    # A section = the web between supports + the joint that lives in it. 'thin' is the default (owner, 2026-10-28):
    #   web 14 tall x 6 deep on the wall; 14 tall holds the joint with >= 2.4 mm walls to the web faces.
    #   joint: a dovetail tongue, 7 wide at the seam (neck +-3.5), 9.8 wide at its tip 5 past the seam (15.6° flanks,
    #   1.4 mm capture a side, 2.1 mm walls to the web faces); only the flanks fit (the tip has 0.3 extra clearance and
    #   0.5 chamfered corners); socket pocket 2.6 deep, tongue 2.45; the roof is >= 2.6 thick even under the seam's
    #   V-groove (6 - 2.6 - 0.8), a 9.7 mm bridge at the design fit. Neck 10.6 MPa von Mises when the next piece hangs
    #   on it at 3 x its weight (rail_clamp_check.py hang_on_tongue).
    # 'flush' = the full band all along (S1); its tongue is 6 -> 10 wide over 8, in Y 0-7.
    SECTIONS = {
        'thin': dict(web_h=14.0, web_d=6.0, web_r=RIM, neck=3.5, tip=4.9, length=5.0, key_d=2.6, tip_clear=0.3,
                     tip_chamfer=0.5),
        'flush': dict(web_h=2 * HH, web_d=RAIL_D, web_r=RIM, neck=3.0, tip=5.0, length=8.0, key_d=7.0, tip_clear=0.3,
                      tip_chamfer=0.5),
    }
    SECTION = 'thin'
    MESH = dict(LinearDeflection=.03, AngularDeflection=.1, Relative=False)
    PRINT_ROTATION = [90, 0, 0]        # wall face on the bed, room side up: as the band support
    # Station transplant for a flush rail (the thin rail fuses the whole support instead): everything the band support
    # does inside these boxes is copied into the continuous rail; the bore is re-cut over the full height.
    MASK_SADDLE = (11.6, 12.45)        # |x| <= 11.6, |z| <= 12.45: saddle, ribs, SPAX hole + recess
    MASK_POCKET = (4.8, 5.2)           # |x -/+ 16.5| <= 4.8, |z| <= 5.2: each nut pocket, crush ribs, stepped bridge,
    #                                    bolt countersink (nut_pocket.py: hex corners at |z| 4.16, ribs inside the hex)

    # ------------------------------------------------------------ the key coupon
    # flank fit per side; notches 1 / 2 / 3 / 4 on the stubs' bottom face; -0.10 is the tightest plain fit
    COUPON_FITS = (dict(fit=0.0), dict(fit=-0.05), dict(fit=-0.10), dict(fit=0.0, ribs=True))
    COUPON_STUB = 25.0                 # web stub length from the seam
    COUPON_DESIGN_KNOB = 40.0          # the design pair's knob stub: a dummy groove at -20, to compare with the seam
    COUPON_ROD = 45.0                  # the design pair's socket stub ends in a real support: rod 45 past the seam
    COUPON_GAP = 8.0                   # print gaps between stubs
    NOTCH = (1.0, 0.8, 2.5)            # notch width (x), depth (z), pitch
    RHO = 1.27e-3                      # g/mm³: solid PETG (an upper bound for a printed part)


def sec_of(section=None, **override):
    return dict(SECTIONS[section or SECTION], **override)


def is_thin(sec):
    return sec['web_h'] < 2 * HH - 1e-9 or sec['web_d'] < RAIL_D - 1e-9


# ---------------------------------------------------------------- layout: any N
def groups(n, kmax=None):
    """Rods per piece: the fewest pieces of <= K_MAX rods, as even as possible and symmetric about the middle (an odd
    extra rod goes to the middle piece, or to the last piece when the count is even; pairs go to both ends)."""
    kmax = kmax or K_MAX
    m = -(-n // kmax)
    base, r = divmod(n, m)
    g = [base] * m
    if r % 2:
        g[m // 2 if m % 2 else m - 1] += 1
        r -= 1
    i = 0
    while r:
        if g[i] < kmax and g[m - 1 - i] < kmax and i != m - 1 - i:
            g[i] += 1
            g[m - 1 - i] += 1
            r -= 2
        i += 1
    assert sum(g) == n and max(g) <= kmax, (n, g)
    return g


def wall_pieces(n=None, pitch=None):
    """Piece specs for one rail row of n rods: rods (x), extents, end kinds, piece code (E/S, rods, E/K)."""
    n, pitch = n or N, pitch or PITCH
    rods = [pitch * i for i in range(n)]
    out, i0, g = [], 0, groups(n)
    for j, k in enumerate(g):
        r = rods[i0:i0 + k]
        i0 += k
        left = 'end' if j == 0 else 'socket'
        right = 'end' if j == len(g) - 1 else 'knob'
        x0 = r[0] - (END if left == 'end' else pitch / 2)
        x1 = r[-1] + (END if right == 'end' else pitch / 2)
        code = f"{'E' if left == 'end' else 'S'}{k}{'E' if right == 'end' else 'K'}"
        out.append(dict(code=code, rods=r, x0=x0, x1=x1, left=left, right=right,
                        grooves=[(a + b) / 2 for a, b in zip(r, r[1:])]))
    return out


# ---------------------------------------------------------------- solids
@lru_cache(maxsize=None)
def band_support(kit='M4'):
    s = Part.read(str(BAND_STEP[kit]))
    assert len(s.Solids) == 1, 'band support STEP must hold one solid'
    return s.Solids[0]


def moved(shape, dx=0.0, dy=0.0, dz=0.0):
    s = shape.copy()
    s.translate(V(dx, dy, dz))
    return s


def poly_xz(points, y0, y1):
    """A prism along y from a closed (x, z) polyline."""
    w = Part.makePolygon([V(x, y0, z) for x, z in points] + [V(points[0][0], y0, points[0][1])])
    return Part.Face(w).extrude(V(0, y1 - y0, 0))


def web_bar(x0, x1, sec):
    """The web between supports: (y, z) section h tall, d deep, rounded on its two room-side edges, along x."""
    h, d, r = sec['web_h'] / 2, sec['web_d'], sec['web_r']
    yr, q = WALL_Y + d, r * (1 - math.sqrt(.5))
    e = [Part.LineSegment(V(x0, WALL_Y, h), V(x0, WALL_Y, -h)),
         Part.LineSegment(V(x0, WALL_Y, -h), V(x0, yr - r, -h)),
         Part.Arc(V(x0, yr - r, -h), V(x0, yr - q, -h + q), V(x0, yr, -h + r)),
         Part.LineSegment(V(x0, yr, -h + r), V(x0, yr, h - r)),
         Part.Arc(V(x0, yr, h - r), V(x0, yr - q, h - q), V(x0, yr - r, h)),
         Part.LineSegment(V(x0, yr - r, h), V(x0, WALL_Y, h))]
    return Part.Face(Part.Wire(Part.Shape(e).Edges)).extrude(V(x1 - x0, 0, 0))


def band_half_edges(xr, side):
    """The band outline's end (wall_clamp.band_segments) at rod x = xr: side +1 = right end (bottom to top),
    -1 = left end (top to bottom). Lines and three-point arcs in the plane y = WALL_Y."""
    segs = W.band_segments()
    pts = lambda s: [V(xr + side * p[0], WALL_Y, p[1]) for p in s]  # noqa: E731
    out = []
    for s in segs[0:4]:          # bed -> p45 -> arc -> straight side -> arc to the top flat start (x = 15)
        p = pts(s)
        out.append(Part.LineSegment(*p) if len(p) == 2 else Part.Arc(*p))
    if side < 0:                 # mirrored and reversed so the left end runs top to bottom
        out = [Part.LineSegment(e.EndPoint, e.StartPoint) if isinstance(e, Part.LineSegment)
               else Part.Arc(e.value(e.LastParameter), e.value((e.FirstParameter + e.LastParameter) / 2),
                             e.value(e.FirstParameter)) for e in reversed(out)]
    return out


def flush_blank(spec, sec):
    """The continuous band (S1): band ends at true rail ends, straight ends at seams and stubs, R1.5 room rim except
    across the ends that meet another piece."""
    x0, x1 = spec['x0'], spec['x1']
    e = []
    if spec['right'] == 'end':
        e += band_half_edges(spec['rods'][-1], +1)
    else:
        e.append(Part.LineSegment(V(x1, WALL_Y, -HH), V(x1, WALL_Y, HH)))
    top_r = e[-1].EndPoint if spec['right'] == 'end' else V(x1, WALL_Y, HH)
    left = band_half_edges(spec['rods'][0], -1) if spec['left'] == 'end' else \
        [Part.LineSegment(V(x0, WALL_Y, HH), V(x0, WALL_Y, -HH))]
    e.append(Part.LineSegment(top_r, left[0].StartPoint if spec['left'] == 'end' else V(x0, WALL_Y, HH)))
    e += left
    start = e[0].StartPoint if spec['right'] == 'end' else V(x1, WALL_Y, -HH)
    e.append(Part.LineSegment(left[-1].EndPoint if spec['left'] == 'end' else V(x0, WALL_Y, -HH), start))
    solid = Part.Face(Part.Wire(Part.Shape(e).Edges)).extrude(V(0, RAIL_D, 0))
    cuts = [x for x, k in ((x0, spec['left']), (x1, spec['right'])) if k != 'end']
    rim = [ed for ed in solid.Edges if ed.BoundBox.YLength < 1e-6 and abs(ed.BoundBox.YMin - ROOM_Y) < 1e-6
           and not (ed.BoundBox.XLength < 1e-6 and any(abs(ed.BoundBox.XMin - c) < 1e-6 for c in cuts))]
    return solid.makeFillet(sec['web_r'], rim)


@lru_cache(maxsize=None)
def station_core(kit='M4'):
    """The band support inside the transplant masks (flush rail only), and the masks themselves, at x = 0."""
    (sx, sz), (px, pz) = MASK_SADDLE, MASK_POCKET
    mask = Part.makeBox(2 * sx, RAIL_D + 2, 2 * sz, V(-sx, WALL_Y - 1, -sz))
    for b in (-BOLT_X, BOLT_X):
        mask = mask.fuse(Part.makeBox(2 * px, RAIL_D + 2, 2 * pz, V(b - px, WALL_Y - 1, -pz)))
    mask = mask.removeSplitter()
    return band_support(kit).common(mask), mask


def face_xz(points, y=0.0):
    return Part.Face(Part.makePolygon([V(x, y, z) for x, z in points] + [V(points[0][0], y, points[0][1])]))


def tongue_outline(s, sec):
    """The dovetail tongue at the seam x = s in x-z, pointing +x: from 1 mm behind the seam (so it fuses into its own
    piece) to the tip; flanks from the neck (+-neck at the seam) to the tip (+-tip). Unchamfered."""
    n, w, L = sec['neck'], sec['tip'], sec['length']
    return [(s - 1, -n), (s, -n), (s + L, -w), (s + L, w), (s, n), (s - 1, n)]


def flanks(s, sec):
    """[(start, end, outward unit normal)] of the two flanks in x-z."""
    n, w, L = sec['neck'], sec['tip'], sec['length']
    k = math.hypot(L, w - n)
    return [((s, sgn * n), (s + L, sgn * w), (-(w - n) / k, sgn * L / k)) for sgn in (1, -1)]


def tongue_face(s, sec, grow=0.0):
    """The tongue's outline grown by `grow` per side (sharp corners), a face in the plane y = 0."""
    f = face_xz(tongue_outline(s, sec))
    return f.makeOffset2D(grow, 2) if abs(grow) > 1e-9 else f


def tongue(s, sec, roof_clear, ribs=False):
    """The tongue: from the wall face, key_d - roof_clear deep (2.6 - 0.15 = 2.45 thin), its two acute tip corners
    chamfered so only the flanks fit. ribs: crush ribs, two a flank, protruding RIB['protrude'], with a 45° lead-in at
    the top (the socket comes down over the tongue toward the wall)."""
    n, w, L, ch = sec['neck'], sec['tip'], sec['length'], sec['tip_chamfer']
    k = math.hypot(L, w - n)
    pts = [(s - 1, -n), (s, -n), (s + L - ch * L / k, -(w - ch * (w - n) / k)), (s + L, -(w - ch)),
           (s + L, w - ch), (s + L - ch * L / k, w - ch * (w - n) / k), (s, n), (s - 1, n)]
    y1 = WALL_Y + sec['key_d'] - roof_clear
    t = poly_xz(pts, WALL_Y, y1)
    if LEAD_IN > 0:              # lead-in on the top edges past the seam (the socket comes down over them)
        top = [e for e in t.Edges if e.BoundBox.YLength < 1e-9 and abs(e.BoundBox.YMin - y1) < 1e-9
               and e.BoundBox.XMin > s - 1e-6]
        t = t.makeChamfer(LEAD_IN, top)
    if ribs:
        parts = [t]
        for a, b, nrm in flanks(s, sec):
            for f in RIB['at']:
                c = (a[0] + f * (b[0] - a[0]) + nrm[0] * (RIB['protrude'] - RIB['r']),
                     a[1] + f * (b[1] - a[1]) + nrm[1] * (RIB['protrude'] - RIB['r']))
                top = y1 - .05                      # the cone's apex stays inside the tongue (no tangent point)
                parts.append(Part.makeCylinder(RIB['r'], top - RIB['lead'] - WALL_Y, V(c[0], WALL_Y, c[1]), V(0, 1, 0)))
                parts.append(Part.makeCone(RIB['r'], 0, RIB['lead'], V(c[0], top - RIB['lead'], c[1]), V(0, 1, 0)))
        t = parts[0].multiFuse(parts[1:]).removeSplitter()
    return t


def offset_polygon(pts, d):
    """A counter-clockwise (x, z) polygon offset outward by d (per edge, a float or a list), mitred corners: the same
    vertex count and order, each edge parallel to its original."""
    n = len(pts)
    ds = d if isinstance(d, (list, tuple)) else [d] * n
    lines = []
    for i in range(n):
        (ax, az), (bx, bz) = pts[i], pts[(i + 1) % n]
        L = math.hypot(bx - ax, bz - az)
        nx, nz = (bz - az) / L, -(bx - ax) / L                  # outward for a counter-clockwise polygon
        lines.append(((ax + nx * ds[i], az + nz * ds[i]), (bx - ax, bz - az)))
    out = []
    for i in range(n):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-12 * math.hypot(*d1) * math.hypot(*d2):    # collinear neighbours: the offset vertex itself
            out.append(p2)
            continue
        t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
        out.append((p1[0] + t * d1[0], p1[1] + t * d1[1]))
    return out


def socket_outline(s, sec, fit):
    """The socket void in x-z: the tongue outline grown by `fit` per side (mitred), its tip pushed out by tip_clear
    at the grown tip's full width (only the flanks fit)."""
    g = offset_polygon(tongue_outline(s, sec), fit)            # 6 corners: root bottom, flank, tip x2, flank, root top
    (tx, tlz), (_, tuz) = g[2], g[3]
    return g[:3] + [(tx + sec['tip_clear'], tlz), (tx + sec['tip_clear'], tuz)] + g[3:]


def frustum(lower, upper, y0, y1):
    """A solid between two parallel-edged polygons (same order) in the planes y0 and y1: planar faces only."""
    lo = [V(x, y0, z) for x, z in lower]
    up = [V(x, y1, z) for x, z in upper]
    faces = [Part.Face(Part.makePolygon(lo + [lo[0]])), Part.Face(Part.makePolygon(up + [up[0]]))]
    for i in range(len(lo)):
        j = (i + 1) % len(lo)
        faces.append(Part.Face(Part.makePolygon([lo[i], lo[j], up[j], up[i], lo[i]])))
    return Part.Solid(Part.Shell(faces))


def socket(s, sec, fit):
    """Socket void: the tongue grown by `fit` per side (negative = press), tip_clear more past the tip, open on the
    wall face with a 45° LEAD_IN at the mouth, roof at key_d (a declared bridge)."""
    o = socket_outline(s, sec, fit)
    void = poly_xz(o, WALL_Y - 1, WALL_Y + sec['key_d'])
    if LEAD_IN > 0:
        wide = offset_polygon(o, LEAD_IN)
        void = void.fuse([frustum(wide, o, WALL_Y, WALL_Y + LEAD_IN), poly_xz(wide, WALL_Y - 1, WALL_Y)]).removeSplitter()
    return void


def cove(xs, side, sec, r=None):
    """R3 cove where the web's room face meets a support's side face x = xs (side +1: the web runs to +x). Over the
    web's flat room face only (|z| <= h - web_r); in the print pose it faces up (no overhang)."""
    r = COVE_R if r is None else r
    h, yw = sec['web_h'] / 2 - sec['web_r'], WALL_Y + sec['web_d']
    c = (xs + side * r, yw + r)
    m = (c[0] - side * r * math.sqrt(.5), c[1] - r * math.sqrt(.5))
    e = [Part.LineSegment(V(xs - side * .5, yw - .5, -h), V(xs + side * r, yw - .5, -h)),
         Part.LineSegment(V(xs + side * r, yw - .5, -h), V(xs + side * r, yw, -h)),
         Part.Arc(V(xs + side * r, yw, -h), V(m[0], m[1], -h), V(xs, yw + r, -h)),
         Part.LineSegment(V(xs, yw + r, -h), V(xs - side * .5, yw + r, -h)),
         Part.LineSegment(V(xs - side * .5, yw + r, -h), V(xs - side * .5, yw - .5, -h))]
    return Part.Face(Part.Wire(Part.Shape(e).Edges)).extrude(V(0, 0, 2 * h))


def groove_tool(xg, sec, depth=None):
    """A 45° V across the web at x = xg: on the room face and on the top and bottom faces (full depth)."""
    g = GROOVE if depth is None else depth
    h, yr, e = sec['web_h'] / 2, WALL_Y + sec['web_d'], 1.0
    room = Part.Face(Part.makePolygon([V(xg - g - e, yr + e, -h - e), V(xg + g + e, yr + e, -h - e), V(xg, yr - g, -h - e),
                                       V(xg - g - e, yr + e, -h - e)])).extrude(V(0, 0, 2 * h + 2 * e))
    tools = [room]
    for sgn in (1, -1):
        tri = [(xg - g - e, sgn * (h + e)), (xg + g + e, sgn * (h + e)), (xg, sgn * (h - g))]
        tools.append(poly_xz(tri, WALL_Y - e, yr + e))
    return tools[0].multiFuse(tools[1:]).removeSplitter()


def notch_tools(xs, sec):
    w, d, _ = NOTCH
    h = sec['web_h'] / 2
    return [Part.makeBox(w, RAIL_D + 2, d + 1, V(x - w / 2, WALL_Y - 1, -h - 1)) for x in xs]


def piece(spec, section=None, fit=None, roof_clear=None, kit=None, station_dx=0.0, sec=None, extra_cuts=(),
          cove_r=None):
    """One rail piece. spec: rods (x list), x0, x1, left / right in {'end', 'socket', 'knob', 'stub'}, grooves (x list
    of dummy V-grooves), notches (x list, coupon only). A seam end gets the knob or socket and half of a V-groove (the
    same tool as the dummy grooves, so the two read alike); a 'stub' end is a plain web end (coupon only)."""
    sec = sec or sec_of(section)
    kit = kit or KIT_NAME
    fit = FIT if fit is None else fit
    roof_clear = ROOF_CLEAR if roof_clear is None else roof_clear
    cove_r = COVE_R if cove_r is None else cove_r
    rods, x0, x1 = spec['rods'], spec['x0'], spec['x1']
    if is_thin(sec):
        spans = []
        if spec['left'] != 'end':
            spans.append((x0, rods[0] - HW + OVERLAP) if rods else (x0, x1))
        spans += [(a + HW - OVERLAP, b - HW + OVERLAP) for a, b in zip(rods, rods[1:])]
        if spec['right'] != 'end' and rods:
            spans.append((rods[-1] + HW - OVERLAP, x1))
        parts = [web_bar(a, b, sec) for a, b in spans] + [moved(band_support(kit), x + station_dx) for x in rods]
        if cove_r > 0:
            for x in rods:          # a cove on each side of a support that a web joins
                if x != rods[0] or spec['left'] != 'end':
                    parts.append(cove(x + station_dx - HW, -1, sec, cove_r))
                if x != rods[-1] or spec['right'] != 'end':
                    parts.append(cove(x + station_dx + HW, +1, sec, cove_r))
        body = parts[0].multiFuse(parts[1:]) if len(parts) > 1 else parts[0]
    else:
        body = flush_blank(spec, sec)
        core, mask = station_core(kit)
        for x in rods:
            bore = Part.makeCylinder(BORE_R, 2 * HH + 4, V(x + station_dx, 0, -HH - 2), V(0, 0, 1))
            body = body.cut(moved(mask, x + station_dx)).cut(bore).fuse(moved(core, x + station_dx))
    if spec['right'] == 'knob':
        body = body.fuse(tongue(x1, sec, roof_clear, spec.get('ribs', False)))
    if spec['left'] == 'socket':
        body = body.cut(socket(x0, sec, fit))
    cuts = [groove_tool(g, sec) for g in spec.get('grooves', [])]
    cuts += [groove_tool(x, sec) for x, k in ((x0, spec['left']), (x1, spec['right'])) if k in ('socket', 'knob')]
    cuts += notch_tools(spec.get('notches', []), sec) + list(extra_cuts)
    if cuts:
        body = body.cut(cuts[0].multiFuse(cuts[1:]) if len(cuts) > 1 else cuts[0])
    body = body.removeSplitter()
    assert body.isValid() and len(body.Solids) == 1, (spec.get('code'), len(body.Solids))
    return body.Solids[0]


# ---------------------------------------------------------------- the key coupon
def notch_xs(start, count, direction=1):
    return [start + direction * k * NOTCH[2] for k in range(count)]


def coupon_specs(variants=None):
    """Per variant: a tongue stub and a socket stub of the real web, assembled at the seam x = 0. The design fit's pair
    is the real thing: its socket stub ends in a full band support 45 past the seam (saddle, both M4 pockets, SPAX
    recess) and its tongue stub carries a dummy groove to compare with the seam. Notches on the bottom face: 1, 2, 3, 4
    = the variant's order."""
    out = []
    for i, v in enumerate(variants or COUPON_FITS):
        c, ribs = v['fit'], v.get('ribs', False)
        tag = f'{c:+.2f}' + ('-ribs' if ribs else '')
        design = abs(c - FIT) < 1e-9 and not ribs
        k0 = -(COUPON_DESIGN_KNOB if design else COUPON_STUB)
        knob_spec = dict(code=f'tongue{tag}', rods=[], x0=k0, x1=0.0, left='stub', right='knob', ribs=ribs,
                         grooves=[k0 / 2] if design else [], notches=notch_xs(k0 + 3, i + 1))
        if design:
            sock_spec = dict(code=f'socket{tag}', rods=[COUPON_ROD], x0=0.0, x1=COUPON_ROD + END, left='socket',
                             right='end', grooves=[], notches=notch_xs(13.0, i + 1))
        else:
            sock_spec = dict(code=f'socket{tag}', rods=[], x0=0.0, x1=COUPON_STUB, left='socket', right='stub',
                             grooves=[], notches=notch_xs(COUPON_STUB - 3, i + 1, -1))
        out.append(dict(fit=c, ribs=ribs, tag=tag, notches=i + 1, design=design, knob=knob_spec, socket=sock_spec))
    return out


def coupon(variants=None, section=None, roof_clear=None, sec=None, station_dx=0.0):
    """The coupon pairs, assembled (seam at x = 0, rail centre z = 0) and laid out as one plate in model coordinates."""
    sec = sec or sec_of(section)
    pairs, plate, z = [], [], 0.0
    specs = coupon_specs(variants)
    half = [HH if (p['socket']['rods'] or p['knob']['rods']) else sec['web_h'] / 2 for p in specs]
    reach = sec['length'] + sec['tip_clear']
    for p, hz in zip(specs, half):
        kp = piece(p['knob'], fit=p['fit'], roof_clear=roof_clear, sec=sec)
        sp = piece(p['socket'], fit=p['fit'], roof_clear=roof_clear, sec=sec, station_dx=station_dx)
        z += hz
        plate += [moved(kp, 0, 0, z), moved(sp, reach + COUPON_GAP, 0, z)]
        pairs.append(dict(p, knob_solid=kp, socket_solid=sp,
                          plate_offsets=dict(knob=[0.0, 0.0, z], socket=[reach + COUPON_GAP, 0.0, z])))
        z += hz + COUPON_GAP
    return pairs, plate


def print_pose(shape):
    s = shape.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), PRINT_ROTATION[0])
    bb = s.optimalBoundingBox()
    t = V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin)
    s.translate(t)
    return s, t


def declared_bridges(rods, sockets, sec, fits, kit=None):
    """The only downward faces allowed above the bed (model coordinates; down = -y in the print pose): each socket roof
    at Y key_d over the socket, and each nut pocket's two-layer stepped bridge (wall_clamp.py) at its roof Y,
    roof + 0.2 and roof + 0.4. rods / sockets are (x, z) centres; regions are (x0, x1, z0, z1) with slack."""
    k = KIT[kit or KIT_NAME]
    out = []
    for (s, zc), fit in zip(sockets, fits):
        r = sec['tip'] + fit
        out.append(dict(name=f'socket roof x{s:g} z{zc:g}', y=WALL_Y + sec['key_d'], span=2 * r,
                        box=(s - .05, s + sec['length'] + sec['tip_clear'] + .05, zc - r - .3, zc + r + .3)))
    af = k['pocket_af']
    for x, zc in rods:
        for b in (x - BOLT_X, x + BOLT_X):
            for j in range(3):
                out.append(dict(name=f'nut pocket x{b:g} z{zc:g} step {j}', y=k['roof_y'] + j * BRIDGE_LAYER, span=af,
                                box=(b - af / 2 - .55, b + af / 2 + .55, zc - af / math.sqrt(3) - .05,
                                     zc + af / math.sqrt(3) + .05)))
    return out


def piece_bridges(spec, sec=None, fit=None):
    sec = sec or sec_of()
    sockets = [(spec['x0'], 0.0)] if spec['left'] == 'socket' else []
    return declared_bridges([(x, 0.0) for x in spec['rods']], sockets, sec, [FIT if fit is None else fit] * len(sockets))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def gravity_moment(shapes, pivot_x):
    """Sum of m g (x_cg - pivot_x), N·mm, solid PETG."""
    return sum(sh.Volume * RHO * 9.81e-3 * (sh.CenterOfMass.x - pivot_x) for sh in shapes)


def hang_test(pairs):
    """Weights that make a coupon socket stub load its knob like the full socket piece hanging on the seam: g at a
    lever from the seam, for 1 x and for the 3 x proof load of rail_clamp_check.py."""
    sp = [p for p in wall_pieces() if p['left'] == 'socket'][0]
    full = gravity_moment([piece(sp)], sp['x0'])
    out = dict(full_piece=sp['code'], full_moment_Nmm=round(full, 1))
    for p in pairs:
        m = gravity_moment([p['socket_solid']], 0.0)
        lever = COUPON_ROD if p['design'] else COUPON_STUB - 5
        out[p['tag']] = dict(stub_moment_Nmm=round(m, 1), stub_share=round(m / full, 3), lever_mm=lever,
                                      where='a string through the SPAX hole' if p['design'] else
                                      f'a string loop {lever:g} mm from the seam',
                                      add_g_1x=round((full - m) / (9.81e-3 * lever)),
                                      add_g_3x=round((3 * full - m) / (9.81e-3 * lever)))
    return out


def write_step(shape, path):
    """The STEP, unless the file there holds the same export but for its timestamp (FILE_NAME's date) and the OCC
    translator's export counter in the product's name (how many exports came before it in this session): a rebuild
    that changes nothing leaves the files byte-identical."""
    new = path.with_name(path.stem + '.new.step')
    shape.exportStep(str(new))
    undated = lambda b: re.sub(rb"(STEP translator [\d.]+) \d+'", rb"\1 #'",  # noqa: E731
                               re.sub(rb"FILE_NAME\('([^']*)','[^']*'", rb"FILE_NAME('\1',''", b))
    if path.exists() and undated(path.read_bytes()) == undated(new.read_bytes()):
        new.unlink()
    else:
        new.replace(path)


def export(name, shape, bridges):
    """STEP in model coordinates, STL in the print pose (deterministic mesh: its sha256 is the freshness key)."""
    write_step(shape, CAD / f'{name}.step')
    posed, t = print_pose(shape)
    path = PRINT / f'{name}.stl'
    MeshPart.meshFromShape(Shape=posed, **MESH).write(str(path))
    bb = posed.optimalBoundingBox()
    return dict(step=f'cad/rail-clamp/{name}.step', stl=f'print/rail-clamp/{name}.stl', stl_sha256=sha(path),
                volume_mm3=round(shape.Volume, 1), mass_g_solid=round(shape.Volume * RHO, 1),
                print_rotation=PRINT_ROTATION, print_translation=list(t),
                print_size_mm=[round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)], bridges=bridges)


def build():
    for path in (CAD, PRINT):
        path.mkdir(parents=True, exist_ok=True)
    sec = sec_of()
    parts = {}
    specs = wall_pieces()
    for sp in specs:
        name = f'rail-{sp["code"].lower()}'
        parts[name] = dict(export(name, piece(sp), piece_bridges(sp)), spec=sp, per_wall=3,
                           role=f'rail piece, {len(sp["rods"])} rods')
    pairs, plate = coupon(sec=sec)
    rods, sockets, fits = [], [], []
    for p in pairs:          # bridges in plate coordinates (z of each row folded into the region boxes)
        off = p['plate_offsets']['socket']
        rods += [(x + off[0], off[2]) for x in p['socket']['rods']]
        sockets.append((off[0], off[2])); fits.append(p['fit'])
    parts['rail-key-coupon'] = dict(
        export('rail-key-coupon', Part.makeCompound(plate), declared_bridges(rods, sockets, sec, fits)),
        per_wall='once, before the rail', role='key / roof / nut / SPAX qualification', hang_test=hang_test(pairs),
        pairs=[dict(fit=p['fit'], ribs=p['ribs'], notches=p['notches'], design=p['design'], knob=p['knob'],
                    socket=p['socket'],
                    plate_offsets=p['plate_offsets']) for p in pairs])
    manifest = dict(
        build_source_sha256=sha(__file__), params_sha256=sha(ROOT / 'scripts/params.py'),
        band_support_sha256={kit: sha(path) for kit, path in BAND_STEP.items()},
        nut_pocket=dict(W.NP.summary(), source='scripts/nut_pocket.py, through the band support (fused whole at every rod)'),
        N=N, pitch=PITCH, kit=KIT_NAME, section=SECTION, sections=SECTIONS, fit_design=FIT, roof_clear=ROOF_CLEAR,
        groove=GROOVE, cove_r=COVE_R, rows_z=CLAMP_Z, parts=parts,
        per_wall=dict(rail_pieces={f'rail-{sp["code"].lower()}': 3 for sp in specs}, reused_from_wall_clamp=dict(
            band_front=3 * N, band_cover=f'{3 * N} (optional)', band_cap=f'{N} (optional)'),
            hardware=dict(spax_5x50=3 * N, duopower_6x30=3 * N, m4x20=6 * N, m4_nut=6 * N)),
        install=dict(
            per_rod='Every rod position as a band support (README, option B): the 0.5 feeler must not slide under the '
                    'SPAX head (re-seat or re-drill).',
            nuts='Bench, before the rail goes up: each M4 nut into its shaft from the wall face, pulled onto its roof '
                 'by an M4 x 20 from the room face (the band support\'s crush-rib pocket, scripts/nut_pocket.py); '
                 'bolt out, the nuts stay.',
            clamp_loop='Each clamp\'s force loop (bolts, captive nuts, saddle, rod, front) closes inside its support; '
                       'it does not need the web or the key.',
            hanging='While the next piece hangs on the joint to mark its holes, hold its far end level: on frictionless '
                    'contacts a piece on a +0.05 fit settles at 0.7° (far end ~3 mm low) and on a +0.20 fit keeps '
                    'turning; only a press fit or friction (mu >= 0.25) stops it sooner.',
            untested='a wall high spot under a web is not handled by a rule (owner, 2026-10-28: try it, report if it '
                     'happens)'),
        print=dict(material='PETG', pose='wall face down (as the band support); no supports',
                   layers='0.2 mm: the socket roof starts on a layer boundary (2.6); the tongue top (2.45) slices to the '
                          'layer below, so the printed roof gap is one layer (0.2) before sag',
                   bridges=f'each socket roof ({2 * (SECTIONS[SECTION]["tip"] + FIT):.1f} mm at the design fit) and the '
                           'band support\'s stepped bridges over '
                           'the nut pockets; nothing else'),
        status='Unprinted; print the key coupon first',
        coordinates='Clamp-local as wall_clamp.py: x along the wall, rod axis y = 0, wall y = -21, z up; Y = y + 21')
    (CAD / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for name, rec in parts.items():
        print(f'{name}: {rec["print_size_mm"]} mm, {rec["mass_g_solid"]} g solid')


# ---------------------------------------------------------------- renders
def render_scene(scenes, shots):
    work = Path(tempfile.mkdtemp(prefix='rail-clamp-render-'))
    (work / 'geometry.json').write_text(json.dumps(dict(scenes=scenes, shots=shots)))
    cmd = ['/Applications/Blender.app/Contents/MacOS/Blender', '-b', '--python-exit-code', '1', '--python',
           str(Path(__file__).resolve()), '--', '--render-worker', str(work)]
    with (work / 'render.log').open('w') as log:
        res = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    if res.returncode or not all((work / f"{s['name']}.png").exists() for s in shots):
        print((work / 'render.log').read_text()[-4000:])
        raise SystemExit(res.returncode or 1)
    return work


def add_mesh(meshes, key, shape, mat, offsets, defl=.08):
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=defl, AngularDeflection=.2, Relative=False)
    verts, tris = m.Topology
    meshes[key] = dict(vertices=[[v.x, v.y + AXIS_Y, v.z] for v in verts], triangles=[list(t) for t in tris],
                       material=mat, offsets=offsets)


def fonts():
    from PIL import ImageFont
    f = Path('/System/Library/Fonts/Supplemental/Arial.ttf')
    return [ImageFont.truetype(str(f), s) for s in (30, 22, 19)]


def render():
    """The whole wall: N wooden rods, three rails, a band-front + cover per clamp, band-caps on top."""
    from PIL import Image, ImageDraw
    front = Part.read(str(ROOT / 'cad/wall-clamp/band-front.step'))
    cover = Part.read(str(ROOT / 'cad/wall-clamp/band-cover.step'))
    cap = Part.read(str(ROOT / 'cad/wall-clamp/band-cap.step'))
    specs = wall_pieces()
    rods = [x for sp in specs for x in sp['rods']]
    rows = list(CLAMP_Z.values())
    m = {}
    add_mesh(m, 'rail', Part.makeCompound([piece(sp) for sp in specs]), 'graphite', [[0, 0, z] for z in rows], .05)
    add_mesh(m, 'front', front, 'graphite', [[x, 0, z] for x in rods for z in rows])
    add_mesh(m, 'cover', cover, 'graphite', [[x, 0, z] for x in rods for z in rows])
    add_mesh(m, 'cap', cap, 'graphite', [[x, 0, CLAMP_Z['top']] for x in rods])
    add_mesh(m, 'rod', Part.makeCylinder(DOWEL_D / 2, ROD_NOMINAL, V(0, 0, 0), V(0, 0, 1)), 'pine',
             [[x, 0, 0] for x in rods], .05)
    xm = (rods[0] + rods[-1]) / 2000
    seam = specs[0]['x1'] / 1000
    shots = [dict(name='front', scene='wall', eye=(xm, 3.0, .76), target=(xm, 0, .76), size=(560, 1500), ortho=1.62),
             dict(name='three-quarter', scene='wall', eye=(xm + 1.45, 1.95, 1.3), target=(xm, .02, .74),
                  size=(760, 1500), lens=50),
             dict(name='seam', scene='wall', eye=(seam + .2, .3, .81), target=(seam, .012, .75), size=(900, 1500),
                  lens=60)]
    work = render_scene(dict(wall=m), shots)
    imgs = [Image.open(work / f"{s['name']}.png").convert('RGB') for s in shots]
    big, mid, small = fonts()
    pad, top = 36, 140
    canvas = Image.new('RGB', (sum(i.size[0] for i in imgs) + pad * (len(imgs) + 1), top + 1500 + 50), (237, 234, 225))
    d = ImageDraw.Draw(canvas)
    t = SECTIONS[SECTION]
    d.text((pad, 22), f'RAIL REAR CLAMP — the {N}-rod wall', font=big, fill=(44, 48, 45))
    d.text((pad, 66), f'Three rails at z {rows[0]:g} / {rows[1]:g} / {rows[2]:g}, each rail-{specs[0]["code"].lower()} + '
           f'rail-{specs[1]["code"].lower()}; at every rod the band support, between the rods a {t["web_h"]:g} x '
           f'{t["web_d"]:g} web with a V-groove in every gap (one of them is the seam).', font=small, fill=(93, 94, 87))
    d.text((pad, 94), 'Band-front + band-cover per clamp, band-cap on each rod top, Ø22 x 1500 wooden rods. From the FreeCAD '
           'model (scripts/rail_clamp.py), unprinted.', font=small, fill=(93, 94, 87))
    x = pad
    for img, cap_ in zip(imgs, ['front, from the room', '3/4 view',
                                f'close-up: middle rail, the seam between rods {len(specs[0]["rods"])} and '
                                f'{len(specs[0]["rods"]) + 1}']):
        canvas.paste(img, (x, top))
        d.text((x, top + img.size[1] + 10), cap_, font=small, fill=(60, 62, 58))
        x += img.size[0] + pad
    DRAW.mkdir(parents=True, exist_ok=True)
    out = DRAW / 'rail-wall.png'
    canvas.save(out)
    print('Rendered', out.relative_to(ROOT))


def render_compare():
    """Thin (default) vs flush: the middle row of N rods."""
    from PIL import Image, ImageDraw
    front = Part.read(str(ROOT / 'cad/wall-clamp/band-front.step'))
    cover = Part.read(str(ROOT / 'cad/wall-clamp/band-cover.step'))
    specs = wall_pieces()
    rods = [x for sp in specs for x in sp['rods']]
    scenes, shots = {}, []
    for s in ('thin', 'flush'):
        m = {}
        add_mesh(m, 'rail', Part.makeCompound([piece(sp, s) for sp in specs]), 'graphite', [[0, 0, 0]], .05)
        add_mesh(m, 'front', front, 'graphite', [[x, 0, 0] for x in rods])
        add_mesh(m, 'cover', cover, 'graphite', [[x, 0, 0] for x in rods])
        add_mesh(m, 'rod', Part.makeCylinder(DOWEL_D / 2, 520, V(0, 0, -260), V(0, 0, 1)), 'pine',
                 [[x, 0, 0] for x in rods], .05)
        scenes[s] = m
        shots += [dict(name=f'{s}-front', scene=s, eye=(.18, 2.0, 0), target=(.18, 0, 0), size=(1100, 560), ortho=.47),
                  dict(name=f'{s}-three-quarter', scene=s, eye=(.60, .40, .26), target=(.2, .012, -.01),
                       size=(900, 560), lens=55)]
    work = render_scene(scenes, shots)
    imgs = {s['name']: Image.open(work / f"{s['name']}.png").convert('RGB') for s in shots}
    big, mid, small = fonts()
    t, f = SECTIONS['thin'], SECTIONS['flush']
    w, h = imgs['thin-front'].size
    w3, h3 = imgs['thin-three-quarter'].size
    pad, top = 36, 180
    canvas = Image.new('RGB', (pad * 3 + w + w3, top + 2 * (max(h, h3) + 70)), (237, 234, 225))
    d = ImageDraw.Draw(canvas)
    d.text((pad, 24), 'RAIL REAR CLAMP — web between the rods: thin (default) vs flush band', font=big, fill=(44, 48, 45))
    d.text((pad, 68), f'Middle row, N = {N}, pitch {PITCH:g}, band fronts with covers on Ø22 wooden rods. At every rod the rail '
           f'is the band support (46 x 28 x 14.5); between the rods: thin web {t["web_h"]:g} tall x {t["web_d"]:g} '
           f'deep, or the flush band {f["web_h"]:g} x {f["web_d"]:g}.', font=small, fill=(93, 94, 87))
    d.text((pad, 96), 'A 1.6 mm V-groove in every gap; the seam (between rods 2 and 3) is one of them. From the '
           'FreeCAD model (scripts/rail_clamp.py), unprinted.', font=small, fill=(93, 94, 87))
    y = top
    for s, lab in (('thin', f'THIN web {t["web_h"]:g} x {t["web_d"]:g} (default)'),
                   ('flush', f'FLUSH band {f["web_h"]:g} x {f["web_d"]:g} (S1, parameter setting)')):
        d.text((pad, y - 34), lab, font=mid, fill=(44, 48, 45))
        canvas.paste(imgs[f'{s}-front'], (pad, y))
        canvas.paste(imgs[f'{s}-three-quarter'], (2 * pad + w, y))
        d.text((pad, y + h + 6), 'front, from the room', font=small, fill=(60, 62, 58))
        d.text((2 * pad + w, y + h3 + 6), '3/4 view', font=small, fill=(60, 62, 58))
        y += max(h, h3) + 70
    out = DRAW / 'rail-section-compare.png'
    canvas.save(out)
    print('Rendered', out.relative_to(ROOT))


def render_worker(work):
    import bpy
    from mathutils import Vector
    data = json.loads((work / 'geometry.json').read_text())
    mats = {}

    def material(name, color, rough=.48, metal=0.):
        m = bpy.data.materials.new(name); m.use_nodes = True
        bs = m.node_tree.nodes.get('Principled BSDF')
        bs.inputs['Base Color'].default_value = (*color, 1)
        bs.inputs['Roughness'].default_value = rough
        bs.inputs['Metallic'].default_value = metal
        mats[name] = m
        return m
    material('graphite', (.055, .061, .059), .43)
    material('wall', (.80, .78, .72), .78)
    pine = material('pine', (.71, .62, .52), .55)
    color = TEXTURES / 'Wood096_2K-JPG_Color.jpg'
    if color.exists():
        nodes, links = pine.node_tree.nodes, pine.node_tree.links
        tex = nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(color))
        links.new(tex.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])

    def objects(scene_key):
        bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
        bpy.ops.mesh.primitive_plane_add(size=4, location=(.18, 0, .75), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.materials.append(mats['wall'])
        for key, rec in data['scenes'][scene_key].items():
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
                            uv.data[i].uv = (.2 + (math.atan2(p[0], p[1] - 21) / (2 * math.pi) + .5) * .15 + n * .13,
                                             p[2] / 450 + n * .3)
                ob = bpy.data.objects.new(f'{key}{n}', mesh); bpy.context.collection.objects.link(ob)
                ob.data.materials.append(mats[rec['material']])
                for poly in mesh.polygons:
                    poly.use_smooth = True
                ob.modifiers.new('hard edges', 'EDGE_SPLIT').split_angle = .55

    def light(name, xyz, power, size, target):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = power; ld.shape = 'DISK'; ld.size = size
        ob = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(ob)
        ob.location = Vector(xyz); ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    for shot in data['shots']:
        objects(shot['scene'])
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.samples = 64; sc.cycles.use_denoising = True
        sc.render.resolution_x, sc.render.resolution_y = shot['size']; sc.render.resolution_percentage = 100
        sc.world.use_nodes = True
        bg = sc.world.node_tree.nodes.get('Background')
        bg.inputs['Color'].default_value = (.80, .78, .72, 1); bg.inputs['Strength'].default_value = .8
        sc.view_settings.view_transform = 'AgX'; sc.view_settings.exposure = -1.6
        cam = bpy.data.cameras.new('Camera'); ob = bpy.data.objects.new('Camera', cam)
        bpy.context.collection.objects.link(ob); sc.camera = ob
        ob.location = Vector(shot['eye'])
        ob.rotation_euler = (Vector(shot['target']) - ob.location).to_track_quat('-Z', 'Y').to_euler()
        if shot.get('ortho'):
            cam.type = 'ORTHO'; cam.ortho_scale = shot['ortho']
        else:
            cam.lens = shot.get('lens', 50)
        cam.sensor_fit = 'AUTO'; cam.clip_start = .001; cam.clip_end = 100
        t = Vector(shot['target']); span = (Vector(shot['eye']) - t).length
        light('Key', tuple(t + Vector((-.5, .7, .6)) * span), 60 * span ** 2, .5 * span, shot['target'])
        light('Fill', tuple(t + Vector((.7, .8, .2)) * span), 25 * span ** 2, .7 * span, shot['target'])
        sc.render.filepath = str(work / (shot['name'] + '.png'))
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    if '--render-worker' in sys.argv:
        render_worker(Path(sys.argv[sys.argv.index('--render-worker') + 1]))
    elif '--render' in sys.argv:
        render()
    elif '--render-compare' in sys.argv:
        render_compare()
    else:
        build()

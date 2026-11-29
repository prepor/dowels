"""Functional dimensions of rail C (family `rail`), per part, measured the same way on the FreeCAD and the replicad
solid. The datums (build.json) only place the probes. Pieces: every station measured as the band support (the band's
own probes, moved to the rod), the web section, every V-groove, the coves, the tongue and the socket at the seam, the
socket roof on the finished solid. Key coupon: per pair the flank gap, roof, tip.
EXPECT: design values both models must show (within 1e-4)."""
import math

from probes import Part, V, intervals, ray
import dims_band


def moved(shape, dx):
    s = shape.copy()
    s.translate(V(dx, 0, 0))
    return s


def crop(shape, d, x0, x1):
    """The piece between x0 and x1 (full height and depth): every probe of a feature runs on its own crop, so each ray
    is a boolean with a small solid, not with a whole piece of up to five supports."""
    return shape.common(Part.makeBox(x1 - x0, 40, 2 * d['HH'] + 4, V(x0, d['WALL_Y'] - 5, -d['HH'] - 2)))


def flank_cos(sec):
    return sec['length'] / math.hypot(sec['length'], sec['tip'] - sec['neck'])


def web_dims(s, d, x):
    """The web section at x: height (along z at mid-depth) and depth (along y at z = 0)."""
    y = d['WALL_Y'] + d['SEC']['web_d'] / 2
    return dict(height=sum(b - a for a, b in intervals(s, (x, y, -10), (x, y, 10))),
                depth=sum(b - a for a, b in intervals(s, (x, d['WALL_Y'] - 1, 0), (x, d['WALL_Y'] + 10, 0))) - 0)


def groove_dims(s, d, x):
    """A V-groove at x: depth on the room face and on the top and bottom faces, and the room face flat beside it."""
    yr, h, g = d['WALL_Y'] + d['SEC']['web_d'], d['SEC']['web_h'] / 2, d['GROOVE']
    return dict(room_depth=ray(s, (x, yr + 1, 0), (0, -1, 0), 3) - 1,
                top_depth=ray(s, (x, d['WALL_Y'] + 3, h + 1), (0, 0, -1), 3) - 1,
                bottom_depth=ray(s, (x, d['WALL_Y'] + 3, -h - 1), (0, 0, 1), 3) - 1,
                flat_beside=[ray(s, (x + k * (g + .05), yr + 1, 0), (0, -1, 0), 3) - 1 for k in (-1, 1)])


def cove_dims(s, d, xs, side):
    """The R3 cove at a support's side face xs: the room-face height 1 and 2 mm out from the face."""
    yr = d['WALL_Y'] + d['SEC']['web_d']
    return [round(yr + 4 - ray(s, (xs + side * k, yr + 4, 0), (0, -1, 0), 6), 6) - yr for k in (1.0, 2.0)]


def tongue_dims(s, d, x1):
    sec = d['SEC']
    y = d['WALL_Y'] + 1.2
    halves = {f'x+{dx:g}': intervals(s, (x1 + dx, y, 0), (x1 + dx, y, 10))[0][1] for dx in (0.5, 2.5, 4.0)}
    top = d['WALL_Y'] + 5 - ray(s, (x1 + 2.5, d['WALL_Y'] + 5, 0), (0, -1, 0), 6) - d['WALL_Y']
    tip = intervals(s, (x1 + 2.5, y, 0), (x1 + 8, y, 0))[0][1] + 2.5
    lead = d['WALL_Y'] + 5 - ray(s, (x1 + 2.5, d['WALL_Y'] + 5, halves['x+2.5'] - .1), (0, -1, 0), 6) - d['WALL_Y']
    return dict(half_width=halves, top_from_wall=top, tip_from_seam=tip, top_at_flank_minus_0_1=lead,
                neck_flank_angle_deg=math.degrees(math.atan2(sec['tip'] - sec['neck'], sec['length'])))


def socket_dims(s, d, x0):
    sec = d['SEC']
    y = d['WALL_Y'] + 1.2
    halves = {f'x+{dx:g}': ray(s, (x0 + dx, y, 0), (0, 0, 1), 10) for dx in (0.5, 2.5, 4.0)}
    roof = d['WALL_Y'] + 1 + ray(s, (x0 + 2.5, d['WALL_Y'] + 1, 0), (0, 1, 0), 10) - d['WALL_Y']
    tip = ray(s, (x0 + 1, y, 0), (1, 0, 0), 10) + 1
    mouth = ray(s, (x0 + 2.5, d['WALL_Y'] + .05, 0), (0, 0, 1), 10)
    crop = s.common(Part.makeBox(10, 20, 16, V(x0 - 1, d['WALL_Y'] - 2, -8)))
    y0, y1 = d['WALL_Y'] + sec['key_d'] - .01, d['ROOM_Y'] + 1
    roofs = []
    for dx in (0.05, 1, 2, 3, 4, 5):
        half = sec['neck'] + (sec['tip'] - sec['neck']) * min(dx, sec['length']) / sec['length'] + d['FIT'] - .1
        for z in (-half, 0, half):
            hit = intervals(crop, (x0 + dx, y0, z), (x0 + dx, y1, z))
            roofs.append(hit[0][1] - hit[0][0] if hit and abs(hit[0][0] - .01) < 1e-4 else 0.0)
    return dict(half_width=halves, roof_from_wall=roof, tip_from_seam=tip, mouth_half_width_at_wall=mouth,
                roof_thickness_min=min(roofs), roof_thickness=roofs)


def station_light(s, d):
    """A station's seat, wall-screw recess and nut pockets, without the full nut_pocket.py check."""
    from probes import NP, xy, xz
    m = dict(bore_d=2 * ray(s, (0, 0, 5), xy(-70)), cross_rib_tip_r=ray(s, (0, 0, 0), xy(-45)),
             ws_recess_d=2 * ray(s, (0, d['WS_FLOOR'] + 1, 0), xz(30)))
    for x in (-d['BOLT_X'], d['BOLT_X']):
        m[f'pocket_x{x:+g}_rib_tips'] = [ray(s, (x, d['ROOF'] - NP.NUT_M / 2, 0), xz(a), 8) for a in NP.RIB_ANGLES]
        m[f'pocket_x{x:+g}_across_flats'] = ray(s, (x, d['WALL_Y'] + 2, 0), xz(0)) + ray(s, (x, d['WALL_Y'] + 2, 0), xz(180))
    return m


def piece(s, d, code):
    spec = d['PIECES'][code]
    hw, m = d['HW'], {}
    for i, x in enumerate(spec['rods']):
        st = crop(s, d, x - hw - 4, x + hw + 4)
        own = moved(st.common(Part.makeBox(2 * hw + 1, 40, 40, V(x - hw - .5, -40, -20))), -x)
        # the first station gets every band-support probe; the others (the same solid, XOR-checked) a light set
        m[f'station{i}'] = dims_band.support(own, d['BAND']) if i == 0 else station_light(own, d['BAND'])
        if i > 0 or spec['left'] != 'end':
            m[f'station{i}_cove_left'] = cove_dims(st, d, x - hw, -1)
        if i < len(spec['rods']) - 1 or spec['right'] != 'end':
            m[f'station{i}_cove_right'] = cove_dims(st, d, x + hw, 1)
    for i, g in enumerate(spec['grooves']):
        c = crop(s, d, g - 4, g + 4)
        m[f'groove{i}'] = groove_dims(c, d, g)
        m[f'web{i}'] = web_dims(c, d, g - d['GROOVE'] - 1.5)
    yr = d['WALL_Y'] + d['SEC']['web_d'] + 1
    if spec['right'] == 'knob':
        c = crop(s, d, spec['x1'] - 4, spec['x1'] + 8)
        m['tongue'] = tongue_dims(c, d, spec['x1'])
        m['seam_groove_right'] = ray(c, (spec['x1'] - .02, yr, 0), (0, -1, 0), 3) - 1
    if spec['left'] == 'socket':
        c = crop(s, d, spec['x0'] - 1, spec['x0'] + 10)
        m['socket'] = socket_dims(c, d, spec['x0'])
        m['seam_groove_left'] = ray(c, (spec['x0'] + .02, yr, 0), (0, -1, 0), 3) - 1
    m['centre_of_mass_x_from_x0'] = s.Solids[0].CenterOfMass.x - spec['x0']     # the hanging piece's lever
    return m


def coupon(s, d):
    """Per pair as printed: the knob stub at x 0 and z of the row, the socket stub at reach + gap."""
    m, z = {}, 0.0
    C, sec = d['COUPON'], d['SEC']
    off = C['reach'] + C['GAP']
    m['solids'] = len(s.Solids)
    for i, v in enumerate(C['variants']):
        design = not v['ribs'] and abs(v['fit'] - d['FIT']) < 1e-9
        hz = d['HH'] if design else sec['web_h'] / 2
        z += hz
        y = d['WALL_Y'] + 1.2
        tz = intervals(s, (2.5, y, z), (2.5, y, z + 10))[0][1]
        sz = ray(s, (off + 2.5, y, z), (0, 0, 1), 10)
        roof = d['WALL_Y'] + 1 + ray(s, (off + 2.5, d['WALL_Y'] + 1, z), (0, 1, 0), 10) - d['WALL_Y']
        rec = dict(tongue_half_width=tz, socket_half_width=sz, roof_from_wall=roof)
        if not v['ribs']:
            rec['flank_gap'] = (sz - tz) * flank_cos(sec)
        m[f'pair{i + 1}'] = rec
        z += hz + C['GAP']
    return m


class _Dims(dict):
    """Per part code: rail-<piece> -> piece(), rail-key-coupon -> coupon()."""

    def __missing__(self, code):
        if code == 'rail-key-coupon':
            return coupon
        return lambda s, d, c=code: piece(s, d, c)


DIMS = _Dims()

_SEAM = [('tongue.top_from_wall', 2.45), ('tongue.tip_from_seam', 5.0)]
EXPECT = {
    'rail-e2k': [('station0.pocket_x+16.5_np_check.grip_mm', 0.5), ('station0.ws_floor_from_wall[0]', 5.25),
                 ('station1.bore_d', 22.3), ('station1.cross_rib_tip_r', 10.8),
                 ('groove0.room_depth', 0.8), ('groove0.top_depth', 0.8), ('web0.height', 14.0), ('web0.depth', 6.0)]
    + _SEAM,
    'rail-s3e': [('socket.roof_from_wall', 2.6), ('socket.tip_from_seam', 5.25), ('station2.bore_d', 22.3), ('station0.bore_d_ray_z5_az-70', 22.3),
                 ('groove1.room_depth', 0.8)],
    'rail-key-coupon': [('solids', 8), ('pair1.flank_gap', 0.0), ('pair2.flank_gap', -0.05), ('pair3.flank_gap', -0.10)],
}

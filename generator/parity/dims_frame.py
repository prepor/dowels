"""Functional dimensions of frame A (family `frame`), per part, measured the same way on the FreeCAD and the replicad
solid; the datums (build.json) only place the probes. EXPECT: design values both models must show (within 1e-4)."""
import math

from probes import intervals, ray


def from_minus_y(deg):
    a = math.radians(deg)
    return (math.sin(a), -math.cos(a), 0)


def seat(s, d, z):
    o = (0, d['AXIS_Y'], z)
    return dict(land_r=[ray(s, o, from_minus_y(a), 20) for a in (d['LAND_ANGLE'], -d['LAND_ANGLE'])],
                cradle_r=ray(s, o, from_minus_y(0), 20), cradle_r_az15=ray(s, o, from_minus_y(15), 20),
                width=sum(b - a for a, b in intervals(s, (-20, 3, z), (20, 3, z))), back_y=d['AXIS_Y'] - ray(s, (0, d['AXIS_Y'] - 13, z), (0, -1, 0), 20) - 13)


def hole(s, d, z):
    y = d['SUPPORT_BACK_Y'] + 3
    return dict(d=ray(s, (0, y, z), (1, 0, 0), 10) + ray(s, (0, y, z), (-1, 0, 0), 10),
                chamfer_r_at_back=ray(s, (0, d['SUPPORT_BACK_Y'] + .1, z), (1, 0, 0), 10))


def end_spine(s, d):
    m = dict(seat_z20=seat(s, d, -20), seat_z5=seat(s, d, -5), hole=hole(s, d, d['END_HOLE_Z']))
    m['ledge_z'] = [round(f.BoundBox.ZMin, 6) for f in s.Faces if f.Surface.__class__.__name__ == 'Plane'
                    and f.BoundBox.ZLength < 1e-7 and abs(f.BoundBox.ZMin + d['LEDGE_T']) < 1e-6][:1]
    yr = d['RIDGE_Y']
    for sg in (1, -1):
        m[f'groove_x{sg:+d}'] = [intervals(s, (0, yr, z), (sg * 20, yr, z))[-1][1] for z in
                                 (d['GROOVE_Z'] - .3, d['GROOVE_Z'], d['GROOVE_Z'] + .3, d['GROOVE_Z'] + 1.0)]
    m['free_face_z'] = -60 + ray(s, (0, 5, -60), (0, 0, 1), 30)
    m['corner_round_r2_probe'] = ray(s, (d['HW'] + 1, 5, d['END_FREE_Z'] - 1), (-1, 0, 1), 10)
    return m


def middle_spine(s, d):
    return dict(seat_z8=seat(s, d, 8), seat_zm10=seat(s, d, -10), hole=hole(s, d, 0),
                top_z=40 - ray(s, (0, 5, 40), (0, 0, -1), 30), bottom_z=-40 + ray(s, (0, 5, -40), (0, 0, 1), 30))


def cuff(s, d):
    yr, ax = d['RIDGE_Y'], d['AXIS_Y']
    # the outer diameter measured with rays (FreeCAD's BoundBox of the revolved edge cutter is loose)
    outer = intervals(s, (-20, ax, -10), (20, ax, -10))
    m = dict(bore_r=ray(s, (0, ax, -20), (0, 1, 0), 20), outer_d=outer[-1][1] - outer[0][0],
             slot_half=ray(s, (0, yr, -5), (1, 0, 0), 20), mouth_z=-40 + ray(s, (0, ax + 12, -40), (0, 0, 1), 20),
             end_wall_top_z=10 - ray(s, (0, ax, 10), (0, 0, -1), 20))
    for sg in (1, -1):
        m[f'ridge_x{sg:+d}'] = [ray(s, (0, yr, z), (sg, 0, 0), 20) for z in
                                (d['DETENT_Z'] - .3, d['DETENT_Z'], d['DETENT_Z'] + .3)]
    m['lead_in_r_at_mouth'] = ray(s, (0, ax, d['CUFF_MOUTH_Z'] + .05), (0, 1, 0), 20)
    m['end_face_edge_r_probe'] = ray(s, (20, ax, d['CUFF_TOP_Z'] - .3), (-1, 0, 0), 30)
    return m


def dot(s, d):
    tips = []
    for phi in (0, 120, 240):
        a = math.radians(phi)
        u = (math.sin(a), 0, math.cos(a))
        tips.append(8 - ray(s, (8 * u[0], d['DOT_BOTTOM_Y'] + 1.2, 8 * u[2]), (-u[0], 0, -u[2]), 8))
    crown = [d['CROWN_Y'] + 2 - ray(s, (x, d['CROWN_Y'] + 2, 0), (0, -1, 0), 10) for x in (0, 3, 5)]
    return dict(rib_tip_r=tips, crown_y=crown, bottom_y=s.BoundBox.YMin,
                body_r=math.hypot(8, 8) - ray(s, (8, (d['DOT_BOTTOM_Y'] + d['CROWN_Y']) / 2, -8),
                                              (-1 / math.sqrt(2), 0, 1 / math.sqrt(2)), 20))


def ring(s, d):
    y = d['CROWN_Y'] + d['CB_RING_L'] / 2
    return dict(inner_r=ray(s, (0, y, 0), (1, 0, 0), 20), outer_r=intervals(s, (0, y, 0), (20, y, 0))[-1][1],
                length=s.BoundBox.YLength, base_y=s.BoundBox.YMin)


DIMS = {'end-spine': end_spine, 'middle-spine': middle_spine, 'cuff': cuff, 'dot': dot, 'cb-depth-ring': ring}

EXPECT = {
    'end-spine': [('seat_z20.land_r[0]', 11.0), ('seat_z20.cradle_r', 11.4), ('hole.d', 5.9), ('seat_z20.width', 18.0),
                  ('free_face_z', -42.5)],
    'middle-spine': [('seat_z8.land_r[1]', 11.0), ('hole.d', 5.9), ('top_z', 18.5), ('bottom_z', -19.5)],
    'cuff': [('bore_r', 11.25), ('slot_half', 9.25), ('ridge_x+1[1]', 8.65), ('outer_d', 27.0), ('mouth_z', -31.0)],
    'dot': [('rib_tip_r[0]', 5.57), ('bottom_y', 28.9), ('crown_y[0]', 32.0), ('body_r', 5.45)],
    'cb-depth-ring': [('inner_r', 5.8), ('outer_r', 8.0), ('length', 15.0), ('base_y', 32.0)],
}

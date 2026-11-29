"""Functional dimensions of the band wall clamp (family `band`), per part. Ported from the experiment's measure.py;
the datums come from build.json (they only place the probes; the measured values are compared). EXPECT: design values
both models must show (within 1e-4)."""
from probes import NP, Part, V, axis_radii, cylinders, hole_spacing, plane_y, plug_dims, ray, xy, xz


def support(s, d):
    m = {}
    wall, sup_front, roof = d['WALL_Y'], d['SUP_FRONT'], d['ROOF']
    m['bore_d_ray_z5_az-70'] = 2 * ray(s, (0, 0, 5), xy(-70))         # between the cross ribs, off the long rib
    m['bore_cyl_radii'] = axis_radii(s)
    m['cross_rib_tip_r_z0_az-45'] = ray(s, (0, 0, 0), xy(-45))
    m['long_rib_tip_r_z5_az-60'] = ray(s, (0, 0, 5), xy(-60))
    m['ws_hole_d'] = 2 * ray(s, (0, wall + 2, 0), xz(30))
    m['ws_recess_d'] = 2 * ray(s, (0, d['WS_FLOOR'] + 1, 0), xz(30))
    floors = plane_y(s, (0, 0), +1)
    m['ws_floor_from_wall'] = [round(y - wall, 6) for y in floors if y < sup_front - 5.5]
    m['ws_recess_depth_to_support_face'] = [round(sup_front - y, 6) for y in floors if y < sup_front - 5.5]
    for x in (-d['BOLT_X'], d['BOLT_X']):
        k = f'pocket_x{x:+g}'
        # Each flat between two ribs faces a rib: across flats is measured in the free shaft below the ramps.
        m[k + '_across_flats'] = ray(s, (x, wall + 2, 0), xz(0)) + ray(s, (x, wall + 2, 0), xz(180))
        m[k + '_flats_r_at_nut'] = [ray(s, (x, roof - NP.NUT_M / 2, 0), xz(a + 60)) for a in NP.RIB_ANGLES]
        m[k + '_bolt_hole_d'] = 2 * ray(s, (x, roof + 2, 0), xz(45))
        m[k + '_np_check'] = NP.check(s, x, wall, roof, sup_front, d['NUT_GRIP'])   # grip, tips, proud, ramp, lead-in
        m[k + '_roof_layers_from_wall'] = [round(y - wall, 6) for y in plane_y(s, (x, 0), -1, 5.0) if abs(y - roof) < .5]
    m['bolt_spacing'] = hole_spacing(s, roof + 2, d['BOLT_X'])
    return m


def front(s, d):
    m = {}
    x = d['BOLT_X']
    m['bore_cyl_radii'] = axis_radii(s)
    m['bore_r_ray_az45'] = ray(s, (0, 0, 0), xy(45))
    m['mouth_w'] = ray(s, (0, -3, 0), (1, 0, 0)) + ray(s, (0, -3, 0), (-1, 0, 0))
    m['bolt_hole_r_down'] = ray(s, (x, 0, 0), (0, 0, -1))
    m['bolt_hole_r_side'] = ray(s, (x, 0, 0), (1, 0, 0))
    m['head_recess_r_down'] = ray(s, (x, d['FRONT_FACE'] - 5, 0), (0, 0, -1))
    m['head_bearing_y_from_wall'] = [round(y - d['WALL_Y'], 6) for y in plane_y(s, (x, 0), +1, 3.0)]
    m['bolt_spacing'] = hole_spacing(s, 0, x)
    m['house_roof_peak_r'] = ray(s, (x, d['FRONT_FACE'] - 5, 0), (0, 0, 1))
    return m


def cover(s, d):
    m = {}
    back, plug_l = d['COVER_BACK'], d['PLUG_L']
    for x in (-d['BOLT_X'], d['BOLT_X']):
        k = f'plug_x{x:+g}'
        for key, v in plug_dims(s, x, back - plug_l / 2, d['HEAD_RECESS_R']).items():
            m[f'{k}_{key}'] = v
        m[k + '_tip_y_from_wall'] = s.common(Part.makeBox(9, 10, 12, V(x - 4.5, back - 6, -6))).BoundBox.YMin - d['WALL_Y']
    return m


def cap(s, d):
    m = {}
    z = d['CAP_PROBE_Z']
    m['bore_r_az30'] = ray(s, (0, 0, z), xy(30))
    m['rib_tip_r'] = [ray(s, (0, 0, z), xy(a)) for a in d['CAP_RIB_ANGLES']]
    m['outer_d'] = 2 * max((c[0] for c in cylinders(s, (0, 0, 1))), default=0)
    m['rib_z0'] = min(f.BoundBox.ZMin for f in s.Faces if isinstance(f.Surface, Part.Cylinder) and f.Surface.Radius < .5)
    m['roof_z'] = [round(f.BoundBox.ZMin, 6) for f in s.Faces if isinstance(f.Surface, Part.Plane) and f.BoundBox.ZLength < 1e-7
                   and (f.CenterOfMass.x ** 2 + f.CenterOfMass.y ** 2) ** .5 < 11 and f.BoundBox.ZMax < d['CAP_TOP_Z'] - .1]
    return m


DIMS = {'band-support': support, 'band-front': front, 'band-cover': cover, 'band-cap': cap}

# Design values every model must show at the default parameters (dim path, value).
EXPECT = {
    'band-support': [('pocket_x+16.5_np_check.grip_mm', 0.5), ('pocket_x-16.5_np_check.grip_mm', 0.5),
                     ('bore_d_ray_z5_az-70', 22.3), ('cross_rib_tip_r_z0_az-45', 10.8), ('ws_floor_from_wall[0]', 5.25)],
    'band-front': [('mouth_w', 23.0), ('head_bearing_y_from_wall[0]', 25.0), ('bolt_spacing', 33.0)],
    'band-cover': [('plug_x+16.5_rib_crush[0]', 0.25), ('plug_x-16.5_rib_crush[2]', 0.25)],
    'band-cap': [('rib_tip_r[0]', 10.8), ('bore_r_az30', 11.25)],
}

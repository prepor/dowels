"""Functional dimensions of the hook clamp (family `hook-clamp`): clamp-rear, clamp-front, cover. The datums come from
build.json (they only place the probes; the measured values are compared). EXPECT: design values both models must
show at the default parameters (within 1e-4): the 4.85 web behind the slot, the 16/10/7 receiver, the 0.5 nut grip,
the recessed M3 lock, the 0.25 plug crush, the 1.1 plug-to-head gap's bearing."""
from probes import NP, Part, V, axis_radii, cylinders, hole_spacing, intervals, plane_y, plug_dims, ray, width, xy, xz


def rear(s, d):
    m = {}
    back, roof, entry = d['REAR_BACK'], d['NUT_ROOF'], d['REAR_FRONT']
    m['bore_cyl_radii'] = axis_radii(s)
    m['bore_r_z5_az-80'] = ray(s, (0, 0, 5), xy(-80))
    m['cross_rib_tip_r_z0_az-75'] = ray(s, (0, 0, 0), xy(-75))
    m['long_rib_tip_r_z5_az-60'] = ray(s, (0, 0, 5), xy(-60))
    m['y_axis_cylinder_radii'] = sorted({c[0] for c in cylinders(s, (0, 1, 0))})
    m['disc_r_x'] = 40 - ray(s, (40, (back + entry) / 2, 0), (-1, 0, 0), 40)
    for x in (-d['BOLT_X'], d['BOLT_X']):
        k = f'pocket_x{x:+g}'
        m[k + '_flats_r_at_nut'] = [ray(s, (x, roof - NP.NUT_M / 2, 0), xz(a + 60)) for a in NP.RIB_ANGLES]
        m[k + '_rib_tips_r_at_nut'] = [ray(s, (x, roof - NP.NUT_M / 2, 0), xz(a)) for a in NP.RIB_ANGLES]
        m[k + '_bolt_hole_d'] = 2 * ray(s, (x, roof + 2, 0), xz(45))
        m[k + '_np_check'] = NP.check(s, x, back, roof, entry, d['NUT_GRIP'])   # grip, tips, proud, ramp, lead-in
        m[k + '_roof_layers_from_wall'] = [round(y - d['WALL_Y'], 6) for y in plane_y(s, (x, 0), -1, 5.0)
                                           if abs(y - roof) < .5]
        m[k + '_ligament_to_disc'] = intervals(s, (x, roof - 1.6, 0), (x + 30, roof - 1.6, 0))[-1][1] - NP.POCKET_AF / 2
    m['bolt_spacing'] = hole_spacing(s, roof + 2, d['BOLT_X'])
    return m


def front(s, d):
    m = {}
    x, floor, face, lock = d['BOLT_X'], d['FLOOR_Y'], d['FACE_Y'], d['LOCK_Y']
    bearing, R = d['BOLT_BEARING'], d['DISC_R']
    m['bore_cyl_radii'] = axis_radii(s)
    m['bore_r_ray_az45'] = ray(s, (0, 0, 0), xy(45))
    m['mouth_w'] = ray(s, (0, -3, 0), (1, 0, 0)) + ray(s, (0, -3, 0), (-1, 0, 0))
    m['bolt_hole_r_down'] = ray(s, (x, 0, 0), (0, 0, -1))
    m['bolt_hole_r_side'] = ray(s, (x, 0, 0), (1, 0, 0))
    m['head_recess_r_down'] = ray(s, (x, bearing + 3, 0), (0, 0, -1))
    m['house_roof_peak_r'] = ray(s, (x, bearing + 3, 0), (0, 0, 1))
    m['head_bearing_y_from_wall'] = [round(y - d['WALL_Y'], 6) for y in plane_y(s, (x, 0), +1, 3.0)]
    m['bolt_spacing'] = hole_spacing(s, 0, x)
    # The receiver: the web behind the slot, the dovetail widths at the floor and the face, its depth and bottom.
    web = intervals(s, (0, 0, 0), (0, 40, 0))[0]
    m['web_behind_slot'] = web[1] - web[0]
    m['receiver_floor_y'] = web[1]
    m['receiver_face_y'] = s.BoundBox.YMax
    m['dovetail_w_at_floor_plus_0.01'] = ray(s, (0, floor + .01, 0), (1, 0, 0)) + ray(s, (0, floor + .01, 0), (-1, 0, 0))
    m['dovetail_w_at_face_minus_0.01'] = ray(s, (0, face - .01, 0), (1, 0, 0)) + ray(s, (0, face - .01, 0), (-1, 0, 0))
    m['receiver_bottom_z'] = -ray(s, (4, floor + 3, 0), (0, 0, -1), 40)    # beside the lock bore
    # The hidden M3 lock: bore, head recess, bearing z, the two stepped-ceiling layers.
    m['lock_bore_r_x'] = [ray(s, (0, lock, -16), (1, 0, 0)), ray(s, (0, lock, -16), (-1, 0, 0))]
    m['lock_head_recess_r'] = [ray(s, (0, lock, -21), (1, 0, 0)), ray(s, (0, lock, -21), (0, 1, 0))]
    m['lock_bearing_z'] = -40 + ray(s, (2.5, lock, -40), (0, 0, 1), 40)
    m['lock_ceiling_layer1_z'] = -40 + ray(s, (0, lock + 2.5, -40), (0, 0, 1), 40)
    m['lock_ceiling_layer2_z'] = -40 + ray(s, (1.2, lock + 1.2, -40), (0, 0, 1), 40)
    m['lock_head_recessed_in_foot'] = (m['lock_bearing_z'] - 3.0) + R
    # The support-free foot: the 24 mm bed flat, the width up the 45-deg flanks.
    m['foot_flat_w'] = width(s, (-30, 10, -R + .001), (30, 10, -R + .001))
    m['foot_w_z-20'] = width(s, (-30, 10, -20), (30, 10, -20))
    m['bed_faces_x_extent'] = Part.makeCompound([f for f in s.Faces if isinstance(f.Surface, Part.Plane)
                                                 and f.BoundBox.ZLength < 1e-6 and abs(f.BoundBox.ZMin + R) < 1e-6]).BoundBox.XLength
    return m


def cover(s, d):
    m = {}
    face, t = d['FACE_Y'], d['COVER_T']
    for x in (-d['BOLT_X'], d['BOLT_X']):
        k = f'plug_x{x:+g}'
        for key, v in plug_dims(s, x, face - d['PLUG_L'] / 2, d['HEAD_RECESS_R']).items():
            m[f'{k}_{key}'] = v
        m[k + '_tip_y'] = s.common(Part.makeBox(9, 10, 12, V(x - 4.5, face - 6, -6))).BoundBox.YMin
    m['seat_y'] = s.common(Part.makeBox(60, t, 60, V(-30, face, -30))).BoundBox.YMin
    m['seam_half_w'] = ray(s, (0, face + 2, 0), (1, 0, 0))
    m['tip_top_z'] = s.BoundBox.ZMax
    for depth in (.001, .15):           # the 0.3 x 45 bed-face bevel, at the seam and at the bottom
        y = face + t - depth
        m[f'bevel_seam_x_at_{depth}'] = 11 + ray(s, (11, y, 0), (1, 0, 0), 9)
        m[f'bevel_bottom_z_at_{depth}'] = -24 + ray(s, (0, y, -24), (0, 0, 1), 9)
    m['tip_flat_w'] = sorted(round(f.BoundBox.XLength, 6) for f in s.Faces if isinstance(f.Surface, Part.Plane)
                             and abs(f.normalAt(0, 0).z - 1) < 1e-6 and f.BoundBox.ZMin > d['COVER_TIP_Z'] - .01)
    return m


def tongue(s, d):
    """The hook tongue region (y below the plate) with its M3 nut slot: flank positions, back, chamfer, nut slot."""
    m = {}
    dy, n = d['DY'], (7 / 58 ** .5, 3 / 58 ** .5)
    for yl in (21.8, 24.8, 27.8):                        # legacy-frame heights along the flank
        y = yl + dy
        x_slot = (119 - 3 * yl) / 7                      # the receiver flank 7 x + 3 y = 119 at this height
        x_t = intervals(s, (0, y, 5), (20, y, 5))[-1][1]
        m[f'flank_x_at_{yl}'] = x_t
        m[f'flank_gap_at_{yl}'] = (x_slot - x_t) * n[0]   # normal clearance per flank
    m['back_y'] = s.BoundBox.YMin
    m['z_range'] = [s.BoundBox.ZMin, s.BoundBox.ZMax]
    m['chamfer_w_at_z-13.9'] = width(s, (-20, 24.8 + dy, -13.9), (20, 24.8 + dy, -13.9))
    m['m3_bore_r'] = ray(s, (0, d['LOCK_Y'], -13), (1, 0, 0))       # below the nut slot (z -11)
    m['m3_nut_slot_x'] = [ray(s, (0, d['LOCK_Y'], -9.6), (1, 0, 0)), ray(s, (0, d['LOCK_Y'], -9.6), (-1, 0, 0))]
    m['m3_nut_slot_z'] = [-9.6 - ray(s, (2, d['LOCK_Y'], -9.6), (0, 0, -1), 5), -9.6 + ray(s, (2, d['LOCK_Y'], -9.6), (0, 0, 1), 5)]
    m['m3_lip_y'] = 16 + ray(s, (0, 16, -10.6), (0, 1, 0), 10)
    return m


DIMS = {'clamp-rear': rear, 'clamp-front': front, 'cover': cover, 'hook-tongue': tongue}

EXPECT = {
    'clamp-rear': [('pocket_x+16.5_np_check.grip_mm', 0.5), ('pocket_x-16.5_np_check.grip_mm', 0.5),
                   ('bore_r_z5_az-80', 11.15), ('cross_rib_tip_r_z0_az-75', 10.8), ('pocket_x+16.5_ligament_to_disc', 2.9)],
    'clamp-front': [('web_behind_slot', 4.85), ('receiver_floor_y', 16.0), ('receiver_face_y', 23.0),
                    ('receiver_bottom_z', -14.0), ('lock_bearing_z', -19.0), ('lock_head_recessed_in_foot', 1.0),
                    ('lock_bore_r_x[0]', 1.65), ('mouth_w', 23.0), ('bed_faces_x_extent', 24.0),
                    ('head_bearing_y_from_wall[0]', 35.4)],
    'cover': [('plug_x+16.5_rib_crush[0]', 0.25), ('plug_x-16.5_rib_crush[1]', 0.25), ('seat_y', 23.0),
              ('seam_half_w', 11.3), ('tip_flat_w[0]', 1.2), ('plug_x+16.5_tip_y', 19.5)],
    'hook-tongue': [('flank_gap_at_21.8', -0.05), ('flank_gap_at_24.8', -0.05), ('flank_gap_at_27.8', -0.05),
                    ('back_y', 16.3), ('m3_bore_r', 1.65)],
}

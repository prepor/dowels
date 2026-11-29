"""Functional dimensions of the nut-pocket coupon (family `nut-coupon`): per specimen the shared pocket's own FreeCAD
check (scripts/nut_pocket.py check: grip, tips, proud, ramp, lead-in, bolt guide), the roof layers, the boss and the
neck, the notch count. EXPECT: the grips and the roof."""
from probes import NP, Part, V, intervals, plane_y, ray


def coupon(s, d):
    m = dict(solids=len(s.Solids))
    tab_z0 = -d['BOSS_R'] - d['TAB']['reach']
    for i, (x, g) in enumerate(zip(d['XS'], d['GRIPS'])):
        k = f'specimen{i + 1}'
        s1 = s.common(Part.makeBox(16, 30, 30, V(x - 8, d['WALL_Y'] - 2, -15)))   # this specimen alone: small booleans
        m[k + '_np_check'] = NP.check(s1, x, d['WALL_Y'], d['ROOF'], d['ENTRY'], g)
        m[k + '_roof_layers_from_wall'] = [round(y - d['WALL_Y'], 6) for y in plane_y(s1, (x, 0), -1, 5.0)
                                           if abs(y - d['ROOF']) < .5]
        m[k + '_boss_r'] = intervals(s1, (x, d['WALL_Y'] + 2, 0), (x, d['WALL_Y'] + 2, 9))[-1][1]
        m[k + '_neck_r'] = intervals(s1, (x, d['ENTRY'] - .5, 0), (x, d['ENTRY'] - .5, 9))[-1][1]
        foot = intervals(s1, (x - d['TAB']['halfW'] - .5, d['WALL_Y'] + 1.5, tab_z0 + .5),
                         (x + d['TAB']['halfW'] + .5, d['WALL_Y'] + 1.5, tab_z0 + .5))
        m[k + '_notches'] = len(foot) - 1
        m[k + '_top_y'] = d['ENTRY'] + 1 - ray(s1, (x + 3, d['ENTRY'] + 1, 0), (0, -1, 0), 5)
    return m


DIMS = {'nut-pocket-coupon': coupon}
EXPECT = {'nut-pocket-coupon': [('solids', 4), ('specimen1_np_check.grip_mm', 0.3), ('specimen2_np_check.grip_mm', 0.5),
                                ('specimen3_np_check.grip_mm', 0.8), ('specimen4_np_check.grip_mm', 1.1),
                                ('specimen2_notches', 2), ('specimen4_notches', 4)]}

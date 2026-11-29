"""Hero variants for dowels.prepor.dev: the same wall, other rooms, cameras and crops (the page's own hero is untouched).

    python variants.py stats                    framing numbers for every variant (pure geometry, instant)
    python variants.py spec                     write build/spec_full.json (all states) and build/spec_extract.json
    DOWELS_RAW=... python variants.py render v1:use v1_m:use ...      pencil drawings into svg/
    python variants.py collide-list             the variants the collision check must cover (for collide.py)

Every rod, clamp, hook and held object is the hero's own, at its CAD size; only the room around it, the camera, the
lens and the crop change. The room is drawn geometry: an interior door (opening 900 x 2040 mm with a 60 mm casing,
a 858 mm leaf), a light switch at 1.05 m, a 70 mm skirting board, floorboards, the ceiling at 2.60 m, and for some
variants a wall corner. Cameras look level (verticals stay vertical); the crop is shifted on the image plane, as with a
shift lens.

The OPTION (v3x) is variant 3 with the full 2400 mm OBI rods on five band clamps (spans 590 mm, under the project's
730 mm), rod bottoms 100 mm above the floor, every accessory at the same height above the floor as in the hero; it is
a picture of a question for Andrey, not a change of any project default.
"""
import json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent / 'pipeline'
sys.path.insert(0, str(PIPE))
import scenes

BUILD = HERE / 'build'
CEIL_H = 2600.0                                   # floor to ceiling (assumed; a typical apartment 2.5-2.7 m)
DOOR = dict(x0=820.0, x1=1720.0, h=2040.0, casing=60.0, lining=20.0, leaf_y=(-36.0, 4.0), handle_h=1050.0)
SWITCH = dict(x=640.0, h=1050.0)                  # a light switch beside the door, at 1.05 m
SKIRT = dict(h=70.0, t=14.0)


def door_of(room):
    """the room's door and switch: DOOR / SWITCH, the door moved along the wall by room['door_dx'], the switch to
    room['switch_x'] (v1 only)"""
    dx = room.get('door_dx', 0.0)
    d = dict(DOOR, x0=DOOR['x0'] + dx, x1=DOOR['x1'] + dx)
    if 'door_x1' in room:                         # v1b: the door beyond rod 1, its handle side (x1) toward the system
        w = DOOR['x1'] - DOOR['x0']
        d = dict(DOOR, x0=room['door_x1'] - w, x1=room['door_x1'], hand='x1')
    return d, dict(SWITCH, x=room.get('switch_x', SWITCH['x'] + dx))

# ---- the OPTION: 2400 mm rods (heights above the floor as in the hero: z_hero + 350 = z_opt + 100)
OPT_LAYOUT = dict(
    ROD_LEN=2400, BAND_Z=[20.0, 610.0, 1200.0, 1790.0, 2380.0], FLOOR=-100.0,
    WALL_SET=[(1, 1690, 'hook'), (5, 1610, 'hook-horn-45'), (1, 1500, 'shelf'), (2, 1500, 'shelf'),
              (3, 890, 'hook-soft-45'), (2, 810, 'hook-j-deep'), (1, 400, 'ring-holder'), (5, 850, 'u-holder')],
    SHELF_BOARD=dict(x=65.0, width=230.0, z=1500.0))

# the wall in use, as a box (the pump foot at x -95 to the racket heads at x 515, the shelf 253 mm out): its corners
# anchor a frame edge so that nothing of it is cut
def wall_box(floor=-350.0, top=1520.0):
    return [(x, y, z) for x in (-95.0, 515.0) for y in (0.0, 260.0) for z in (floor, top)]


# ---- v1, Andrey's pick: the pump hangs from its holder (ACCESSORIES.md: clamp centre >= floor-to-head-underside
# - 23 + 30 mm, i.e. >= 602 mm above the floor, z 252, for the drawn pump). At z 375 the foot hung 153 mm off the floor,
# but from v1's standing eye its front edge lined up with the skirting and the pump read as standing (pump_gap_px,
# door_check.py). At z 455 the T-handle (z 558) ran 4.2 mm into the keys' J-deep hook clamp on rod 2 (z 560; collide.py
# caught it). At z 520 (870 mm above the floor) the handle passes 25 mm over that clamp, the foot hangs 298 mm clear
V1_PUMP_Z = 520
GAP_PX = 15.0                                     # the least wall (drawing px) between the skirting top and the foot
V1_LAYOUT = dict(PUMP_MODE='hang',
                 WALL_SET=[w if w[2] != 'ring-holder' else (w[0], V1_PUMP_Z, 'ring-holder') for w in scenes.WALL_SET],
                 HELD_SUPPORTS=dict(scenes.HELD_SUPPORTS, pump=['on:acc6:ring-holder', 'clear:floor:30']))


def v1_fit(zc=V1_PUMP_Z, F=-350.0):
    """the points v1's frame must hold: rod tops, the plant, books and shelf, the racket heads, the hanging pump's foot,
    and the floor under it (so the gap reads)"""
    foot = zc + 23 + 0.1 - scenes.PUMP_HEAD_UNDERSIDE
    return ([(x, 35, 1512) for x in (9, 391)] + [(x, y, 1440) for x in (-60, 50) for y in (110, 210)] +
            [(x, y, 1335) for x in (45, 161) for y in (75, 245)] + [(x, 253, z) for x in (-50, 180) for z in (1075, 1093)] +
            [(x, y, z) for x in (245, 515) for y in (46, 115) for z in (230, 1002)] +
            [(x, y, foot) for x in (-95, 135) for y in (66, 136)] + [(x, y, F) for x in (-95, 135) for y in (66, 170)])


def pump_gap_px(cam, kind, zc=V1_PUMP_Z, F=-350.0, fit=None):
    """how many drawing px of wall show between the skirting top and the hanging pump's foot (its front bottom edge),
    the least along the foot; < GAP_PX and the pump reads as standing on the floor. `fit`: the frame's own points
    (v1b), else v1's, which follow the pump"""
    s, x0, y1, W, H = frame(dict(cam, fit=fit or v1_fit(zc, F)), kind)
    k = [w for w in scenes.WALL_SET if w[2] == 'ring-holder'][0][0]
    ax, ay = scenes.DOWEL_X[k - 1], scenes.AXIS_Y + scenes.RING_HOLDER['layout']['OY']
    foot = zc + 23 + 0.1 - scenes.PUMP_HEAD_UNDERSIDE
    gaps = []
    for x in range(int(ax - 115), int(ax + 116), 23):
        yf = proj(cam, (x, ay + 35, foot))[1]
        # the skirting top seen just behind the foot's edge: where the eye's ray past the edge meets the wall
        e = cam['eye']
        t = e[1] / (e[1] - (ay + 35))
        xw = e[0] + (x - e[0]) * t
        ys = proj(cam, (xw, SKIRT['t'], F + SKIRT['h']))[1]
        gaps.append((yf - ys) * s)
    return min(gaps)


# ---- v1b: the system as tall as the door. 2000 mm rods (cut from the 2400 mm OBI rod; Andrey: "if it's 2 m, it's
# 2 m"), bottoms 93 mm above the floor (23 mm over the skirting), so the top caps (rod end + 7 mm) stand at 2100 mm,
# level with the door's head casing (opening 900 x 2040 + 60 mm casing). Four band clamps a rod: 20 mm from each end
# and spans no longer than the README's 730 mm, so z 20 / 673.3 / 1326.7 / 1980 (653 mm spans). Every accessory keeps
# its height above the floor from the hero (z + 257) where the new hook windows allow; the shelf moved 82 mm down
# (z 1307 sat between windows) and the pump hangs at z 805 (898 mm above the floor, the lowest window spot).
TALL = (560, 0.5333)                              # v1b-tall's desktop drawing: 560 x 1050
V1B_F = -93.0
V1B_BANDS = [20.0, 20.0 + 1960.0 / 3, 20.0 + 2 * 1960.0 / 3, 1980.0]
V1B_PUMP_Z = 805
V1B_LAYOUT = dict(ROD_LEN=2000, BAND_Z=V1B_BANDS, FLOOR=V1B_F, PUMP_MODE='hang',
                  WALL_SET=[(1, 1597, 'hook'), (5, 1617, 'hook-horn-45'), (1, 1225, 'shelf'), (2, 1225, 'shelf'),
                            (3, 897, 'hook-soft-45'), (2, 817, 'hook-j-deep'), (1, V1B_PUMP_Z, 'ring-holder'), (5, 857, 'u-holder')],
                  SHELF_BOARD=dict(scenes.SHELF_BOARD, z=1225.0),
                  HELD_SUPPORTS=dict(scenes.HELD_SUPPORTS, pump=['on:acc6:ring-holder', 'clear:floor:30']))
V1B_ROOM = dict(door=True, corner=None, far_wall=True, depth=3000.0, door_x1=-325.0, switch_x=-190.0)


def v1b_fit(F=V1B_F):
    """the door's head and the rods' top caps (one level line, 2100 mm above the floor) and the floor line under them"""
    return [(x, 12, F + DOOR['h'] + DOOR['casing']) for x in (-300, 0, 400)] + [(x, 35, 2007) for x in (0, 400)] + \
           [(x, 0, F) for x in (-300, 0, 400)]


def v1b_cam(kind, cut, size=None):
    """frontal, 9 m back (a long lens, nearly orthographic), eye at mid-frame; the right edge cuts the door leaf at x"""
    c = dict(eye=(150, 9000, V1B_F + 1050), target=(150, 0, V1B_F + 1050), near=150.0, fit=v1b_fit(), mtop=0.065,
             mbot=0.09, right_at=(cut, 0, 0))
    if size:
        c['size'] = size
    return c


# ---- the variants. eye/target in the wall frame (mm, z = 0 at the rod bottoms); frame: the world points at the top and
# bottom edges, and the one that sets the horizontal position ('right' edge, 'left' edge or centre 'cx')
VARIANTS = {
    # v1: the frame holds the system and the floor under the hanging pump, nothing more; the camera stands a little
    # to the door's side, nearly square to the wall; the door 100 mm nearer the system (its switch 40 mm) fills the
    # rest, its head cropped (phone: its far half too)
    'v1': dict(title='Door instead of window',
               room=dict(door=True, corner=None, far_wall=True, depth=1500.0, door_dx=-100.0, switch_x=600.0),
               layout=V1_LAYOUT, closed=True,
               desktop=dict(eye=(450, 2000, 1250), target=(200, 0, 1250), near=150.0, fit=v1_fit(), margin=0.03),
               phone=dict(eye=(450, 2000, 1250), target=(200, 0, 1250), near=150.0, fit=v1_fit(), margin=0.03)),
    # v1b: the door only as a scale reference at the right edge (casing and a strip of leaf with the handle), the rods
    # as tall as the door; v1b-tall: the same at a tall, narrow desktop drawing (its phone is v1b's)
    'v1b': dict(title='As tall as the door', room=V1B_ROOM, layout=V1B_LAYOUT, closed=True, states=3, crops=True,
                desktop=v1b_cam('desktop', -765.0), phone=v1b_cam('phone', -585.0)),
    'v1b-tall': dict(title='As tall as the door, tall drawing', room=V1B_ROOM, layout=V1B_LAYOUT, closed=True, states=3,
                     phone_from='v1b', desktop=v1b_cam('desktop', -580.0, size=TALL)),
    'v2': dict(title='Tight crop', room=dict(door=True, corner=-220.0),
               desktop=dict(eye=(300, 2300, 1000), target=(300, 0, 1000),
                            top=(200, 21, 1630), bottom=(200, 21, -115), cx=(330, 21, 0)),
               phone=dict(eye=(170, 2300, 1000), target=(170, 0, 1000),
                          top=(200, 21, 1630), bottom=(200, 21, -115), cx=(190, 21, 0))),
    'v3': dict(title='Floor-to-ceiling wall section', room=dict(door=True, corner=-220.0),
               desktop=dict(eye=(300, 2400, 1250), target=(300, 0, 1250),
                            top=(300, 120, 2250), bottom=(300, 300, -350), cx=(320, 0, 0)),
               phone=dict(eye=(230, 2400, 1250), target=(230, 0, 1250),
                          top=(300, 120, 2250), bottom=(300, 300, -350), cx=(250, 0, 0))),
    'v4': dict(title='Bold crop', room=dict(door=True, corner=-220.0),
               desktop=dict(eye=(210, 1900, 760), target=(210, 0, 760),
                            top=(210, 21, 1445), bottom=(210, 21, 130), cx=(215, 21, 0)),
               phone=dict(eye=(210, 1900, 760), target=(210, 0, 760),
                          top=(210, 21, 1445), bottom=(210, 21, 130), cx=(200, 21, 0))),
    'v5': dict(title='Close, tall, by the door', room=dict(door=True, corner=-220.0),
               desktop=dict(eye=(420, 2200, 1250), target=(420, 0, 1250), margin=0.0,
                            top=(200, 21, 1460), bottom=(200, 140, -350), right=[(-250, 0, -350), (-250, 0, 1460)]),
               phone=dict(eye=(250, 2200, 1250), target=(250, 0, 1250), margin=0.0,
                          top=(200, 21, 1460), bottom=(200, 140, -350), right=[(-250, 0, -350), (-250, 0, 1460)])),
    'v3x': dict(title='OPTION: v3 with 2400 mm rods', room=dict(door=True, corner=-220.0), layout=OPT_LAYOUT,
                desktop=dict(eye=(300, 2400, 1500), target=(300, 0, 1500),
                             top=(300, 120, 2500), bottom=(300, 300, -100), cx=(320, 0, 0)),
                phone=dict(eye=(230, 2400, 1500), target=(230, 0, 1500),
                           top=(300, 120, 2500), bottom=(300, 300, -100), cx=(250, 0, 0))),
}
RECOMMENDED = os.environ.get('HV_RECOMMENDED', 'v1')
SIZES = {'desktop': (1100, 1.15), 'phone': (780, 0.8)}      # the page's hero sizes (W, aspect)
SEEDS = {'use': 11, 'system': 12, 'frame': 13}


def scene_names(name):
    return name, name + '_m'


# ------------------------------------------------------------------------------------------ geometry (no FreeCAD)
def basis(E, T):
    """the camera's axes exactly as fc_extract.camera(E - T) makes them"""
    e = [E[i] - T[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in e))
    e = [c / n for c in e]
    r = [-e[1], e[0], 0.0]
    n = math.sqrt(sum(c * c for c in r))
    r = [c / n for c in r]
    u = [e[1] * r[2] - e[2] * r[1], e[2] * r[0] - e[0] * r[2], e[0] * r[1] - e[1] * r[0]]
    return r, u, e


def proj(cam, P, f=1000.0):
    """world point -> image-plane (x right, y up) at focal distance f, as build.project does"""
    r, u, e = basis(cam['eye'], cam['target'])
    Q = [P[i] - cam['eye'][i] for i in range(3)]
    D = -sum(Q[i] * e[i] for i in range(3))
    return (sum(Q[i] * r[i] for i in range(3)) * f / D, sum(Q[i] * u[i] for i in range(3)) * f / D, D)


def frame(cam, kind):
    """(s, x0, y1, W, H) of draw.View for the camera's crop at the page's size for `kind`"""
    W, aspect = cam.get('size', SIZES[kind])
    if 'fit' in cam:                              # fit a set of points: margin on the top, bottom and right edges
        m = cam.get('margin', 0.03)
        mt, mb = cam.get('mtop', m), cam.get('mbot', m)
        P = [proj(cam, p) for p in cam['fit']]
        Hp = (max(p[1] for p in P) - min(p[1] for p in P)) / (1 - mt - mb)
        yt = max(p[1] for p in P) + mt * Hp
        Wp = Hp * aspect
        if 'right_at' in cam:                     # the right edge exactly at this world point (a cut, no margin)
            x0 = proj(cam, cam['right_at'])[0] - Wp
        else:
            x0 = max(p[0] for p in P) + m * Wp - Wp
        return W / Wp, x0, yt, W, int(W / aspect)
    yt, yb = proj(cam, cam['top'])[1], proj(cam, cam['bottom'])[1]
    Hp = yt - yb
    Wp = Hp * aspect
    pts = lambda k: cam[k] if isinstance(cam[k], list) else [cam[k]]
    m = cam.get('margin', 0.0) * Wp
    if 'right' in cam:
        x0 = max(proj(cam, p)[0] for p in pts('right')) + m - Wp
    elif 'left' in cam:
        x0 = min(proj(cam, p)[0] for p in pts('left')) - m
    else:
        x0 = proj(cam, cam['cx'])[0] - Wp / 2
    return W / Wp, x0, yt, W, int(W / aspect)


def current_frame(kind):
    """the page's own hero crop (build.hero_view), for the comparison column"""
    sp = {'desktop': ('room', 1100, 1.15), 'phone': ('room_m', 780, 0.8)}[kind]
    P = scenes.spec()['scenes'][sp[0]]['persp']
    cam = dict(eye=P['eye'], target=P['target'])
    xs = [proj(cam, (x, scenes.AXIS_Y, z)) for x in scenes.DOWEL_X for z in (0, 1515)]
    top_y, bot_y = max(p[1] for p in xs), min(p[1] for p in xs)
    Hp = (top_y - bot_y) / scenes.ROD_SHARE
    Wp = Hp * sp[2]
    sysx = [proj(cam, (-140, 260, z))[0] for z in (scenes.FLOOR, 700, 1100, 1450)] + \
           [proj(cam, (600, 160, z))[0] for z in (700, 1300)]
    right = max(sysx) + 0.10 * Wp
    fr = scenes.HERO_FRAME[sp[0]]
    return cam, (sp[1] / Wp, right - Wp, top_y + fr['top'] * Hp, sp[1], int(sp[1] / sp[2]))


def stats(cam, view, layout=None, room=None):
    """framing numbers: eye height, lens, shift, how much of the frame the system takes, which cues are in it"""
    s, x0, y1, W, H = view
    Wp, Hp = W / s, H / s
    layout = layout or {}
    floor = layout.get('FLOOR', scenes.FLOOR)
    rod_len = layout.get('ROD_LEN', scenes.ROD_LEN)
    long_side = max(Wp, Hp)
    out = dict(eye_height_m=round((cam['eye'][2] - floor) / 1000, 2),
               camera_to_wall_m=round(cam['eye'][1] / 1000, 2),
               f35_mm=round(36.0 * 1000.0 / long_side, 1),
               shift_pct=round(((y1 - Hp / 2) / Hp) * 100, 1))

    def frac(points):
        ys = [proj(cam, p)[1] for p in points]
        xs = [proj(cam, p)[0] for p in points]
        lo, hi = max(min(ys), y1 - Hp), min(max(ys), y1)
        h_in = max(0.0, hi - lo) / Hp
        h_all = (max(ys) - min(ys)) / Hp
        l, r = max(min(xs), x0), min(max(xs), x0 + Wp)
        return h_in, h_all, max(0.0, r - l) / Wp, (max(xs) - min(xs)) / Wp
    rods = [(x, scenes.AXIS_Y, z) for x in scenes.DOWEL_X for z in (0, rod_len)]
    h_in, h_all, _, _ = frac(rods)
    out['rods_pct_of_height'] = round(100 * h_all)                   # > 100: the rods run out of the frame
    out['rods_visible_pct_of_height'] = round(100 * h_in)
    sysw = [(x, scenes.AXIS_Y, z) for x in (-3, 403) for z in (0, rod_len)]
    out['system_pct_of_width'] = round(100 * frac(sysw)[3])
    held = [(x, y, z) for x in (-95, 515) for y in (21, 260) for z in (floor, rod_len)]
    out['wall_in_use_pct_of_width'] = round(100 * frac(held)[3])

    def inside(p):
        x, y, _ = proj(cam, p)
        return x0 <= x <= x0 + Wp and y1 - Hp <= y <= y1
    cues = {}
    if room and room.get('door'):
        d, sw = door_of(room)
        cues['door'] = sum(inside((x, 0, floor + z)) for x in (d['x0'], d['x1']) for z in (0, d['h']))
        cues['door_top'] = inside((d['x0'] + 40, 0, floor + d['h'] + d['casing']))
        cues['switch'] = inside((sw['x'], 0, floor + sw['h']))
    cues['ceiling_line'] = inside((300, 0, floor + CEIL_H))
    cues['floor_line'] = inside((300, 0, floor))
    cues['rod_tops'] = inside((200, 21, rod_len))
    cues['rod_bottoms'] = inside((200, 21, 0))
    out['cues'] = cues
    return out


# ------------------------------------------------------------------------------------------ the room
def room_parts(room, layout=None):
    """walls, floor, ceiling, door, switch and skirting, as boxes (drawn geometry, mat wall / floor / frame)"""
    layout = layout or {}
    box = scenes.box
    F = layout.get('FLOOR', scenes.FLOOR)
    C = F + CEIL_H
    corner = room.get('corner')
    x_lo = corner if corner is not None else -2600.0
    x_hi = 3400.0
    depth = room.get('depth', 1350.0)
    out = []
    d, sw = door_of(room)
    cuts = []
    if room.get('door'):
        cuts.append(dict(size=(d['x1'] - d['x0'], 400, d['h']), base=(d['x0'], -300, F)))
    out.append(box((x_lo, x_hi), (-240, 0), (F, C), 'wall', 'backwall', cut=cuts))
    out.append(box((x_lo - 120, x_hi + 120), (-240, depth), (F - 40, F), 'floor', 'floor'))
    out.append(box((x_lo - 120, x_hi + 120), (-240, depth), (C, C + 60), 'wall', 'ceiling'))
    if room.get('far_wall'):
        out.append(box((x_hi, x_hi + 200), (-240, depth), (F, C), 'wall', 'farwall'))
    if corner is not None:
        out.append(box((corner - 200, corner), (-240, depth), (F, C), 'wall', 'sidewall'))
        out.append(box((corner, corner + SKIRT['t']), (0, depth), (F, F + SKIRT['h']), 'frame', 'skirt-side'))
    # skirting along the back wall, interrupted by the door casing
    runs = [(x_lo + (SKIRT['t'] if corner is not None else 0), x_hi)]
    if room.get('door'):
        runs = [(runs[0][0], d['x0'] - d['casing']), (d['x1'] + d['casing'], x_hi)]
    for i, (a, b) in enumerate(runs):
        out.append(box((a, b), (0, SKIRT['t']), (F, F + SKIRT['h']), 'frame', f'skirt{i}'))
    if room.get('door'):
        c, L = d['casing'], d['lining']
        top = F + d['h']
        # the casing (architrave), 12 mm proud of the wall, round the opening
        out.append(box((d['x0'] - c, d['x0']), (0, 12), (F, top + c), 'frame', 'casing-l'))
        out.append(box((d['x1'], d['x1'] + c), (0, 12), (F, top + c), 'frame', 'casing-r'))
        out.append(box((d['x0'], d['x1']), (0, 12), (top, top + c), 'frame', 'casing-top'))
        # the lining in the reveal, and the leaf (closed), hinged on the far side
        out.append(box((d['x0'], d['x0'] + L), (-240, 0), (F, top), 'frame', 'lining-l'))
        out.append(box((d['x1'] - L, d['x1']), (-240, 0), (F, top), 'frame', 'lining-r'))
        out.append(box((d['x0'], d['x1']), (-240, 0), (top - L, top), 'frame', 'lining-top'))
        ly0, ly1 = d['leaf_y']
        out.append(box((d['x0'] + L + 1, d['x1'] - L - 1), (ly0, ly1), (F + 8, top - L - 1), 'frame', 'doorleaf'))
        mirror = d.get('hand') == 'x1'
        hx, hz = (d['x1'] - L - 70 if mirror else d['x0'] + L + 70), F + d['handle_h']
        out.append(dict(kind='cyl', r=24.0, h=8.0, base=(hx, ly1, hz), dir=(0, 1, 0), mat='frame', id='rosette', grp='room', tess=0.6))
        out.append(dict(kind='cyl', r=9.0, h=40.0, base=(hx, ly1 + 8, hz), dir=(0, 1, 0), mat='frame', id='neck', grp='room', tess=0.6))
        out.append(box((hx - 128, hx + 9) if mirror else (hx - 9, hx + 128), (ly1 + 34, ly1 + 52), (hz - 9, hz + 9), 'frame',
                       'lever', tess=0.8))
        out.append(dict(kind='cyl', r=18.0, h=6.0, base=(hx, ly1, hz - 95), dir=(0, 1, 0), mat='frame', id='escutcheon', grp='room', tess=0.6))
        for i, zh in enumerate((F + 260, F + 1760)):
            out.append(dict(kind='cyl', r=7.0, h=90.0, base=(d['x0'] + L + 2 if mirror else d['x1'] - L - 2, ly1 + 6, zh), mat='frame',
                            id=f'hinge{i}', grp='room', tess=0.5))
        sx, sz = sw['x'], F + sw['h']
        out.append(box((sx - 40, sx + 40), (0, 10), (sz - 40, sz + 40), 'frame', 'switch-plate', tess=0.8))
        out.append(box((sx - 27, sx + 27), (10, 14), (sz - 27, sz + 27), 'frame', 'switch-rocker', tess=0.8))
    return out


def layers_for(name, states=('use', 'system', 'frame')):
    v = VARIANTS[name]
    layout = v.get('layout', {})
    with scenes.variant(**layout):
        rp = room_parts(v['room'], layout)
        return {st: {'own': scenes.wall_parts(st) + rp} for st in states}


def write_specs():
    full = {'project': str(scenes.PROJECT), 'scenes': {}}
    extract = {'project': str(scenes.PROJECT), 'scenes': {}}
    for name, v in VARIANTS.items():
        layers = layers_for(name)
        want = ('use', 'system', 'frame') if name == RECOMMENDED or v.get('states') == 3 else ('use',)
        for sc, kind in zip(scene_names(name), ('desktop', 'phone')):
            if kind not in v:
                continue
            cam = v[kind]
            P = dict(eye=list(cam['eye']), target=list(cam['target']), f=1000.0)
            if cam.get('near'):
                P['near'] = cam['near']
            full['scenes'][sc] = dict(persp=P, deflection=0.3, tess=0.4, layers=layers)
            extract['scenes'][sc] = dict(persp=P, deflection=0.3, tess=0.4, layers={k: layers[k] for k in want})
    BUILD.mkdir(exist_ok=True)
    (BUILD / 'spec_full.json').write_text(json.dumps(full))
    (BUILD / 'spec_extract.json').write_text(json.dumps(extract))
    jobs = [f'{sc}:{st}' for name, v in VARIANTS.items() for sc, kind in zip(scene_names(name), ('desktop', 'phone'))
            if kind in v for st in (('use', 'system', 'frame') if name == RECOMMENDED or v.get('states') == 3 else ('use',))]
    (BUILD / 'jobs.txt').write_text('\n'.join(jobs) + '\n')
    print(f'spec: {len(full["scenes"])} cameras; {len(jobs)} drawings to make -> {BUILD}')


def all_stats():
    rows = {}
    for kind in ('desktop', 'phone'):
        cam, view = current_frame(kind)
        rows[f'current/{kind}'] = stats(cam, view, room=None)
    for name, v in VARIANTS.items():
        for kind in ('desktop', 'phone'):
            if kind in v:
                rows[f'{name}/{kind}'] = stats(v[kind], frame(v[kind], kind), v.get('layout'), v['room'])
    return rows


# ------------------------------------------------------------------------------------------ the drawing
def render(jobs):
    import numpy as np
    os.environ.setdefault('DOWELS_SVG_OUT', str(HERE / 'svg'))
    sys.argv = [sys.argv[0]]
    import build
    import draw
    draw.SPLIT_PX = 400.0                      # close cameras: split big wall triangles so the raster has no gaps
    for job in jobs:
        sc, state = job.split(':')
        name = sc[:-2] if sc.endswith('_m') else sc
        kind = 'phone' if sc.endswith('_m') else 'desktop'
        v = VARIANTS[name]
        layout = v.get('layout', {})
        s, x0, y1, W, H = frame(v[kind], kind)
        view = draw.View(s, x0, y1, W, H)
        with scenes.variant(**layout):
            draw_one(build, draw, np, sc, state, view, W, H, v, layout)


def tone_fn(build, np, scene, view, light):
    """pencil tone for the variant room: the back wall lightest round the system (light falls from a window behind the
    camera), the side wall and the reveals darker, the ceiling a little grey, the door leaf a flat light tone"""
    sc = build.RAW[scene]
    f, E = sc['f'], np.array(sc['eye'])
    M = np.array(build.camera(scene))
    sun = np.array(scenes.SUN); sun = sun / np.linalg.norm(sun)

    def fn(lay, tone, mats):
        R = lay.R
        H, W = R.depth.shape
        ys, xs = np.mgrid[0:H, 0:W]
        xp = (xs + 0.5) / R.ss / view.s + view.x0
        yp = view.y1 - (ys + 0.5) / R.ss / view.s
        valid = np.isfinite(R.depth) & (R.depth > 0)
        D = np.where(valid, 1.0 / np.where(valid, R.depth, 1), 0)
        q = np.stack([xp * D / f, yp * D / f, -D], -1)
        world = q @ M + E
        nw = R.normal @ M
        x, y, z = world[..., 0], world[..., 1], world[..., 2]
        ids = np.array([p.get('id', '') for p in lay.parts] + [''])[R.part]
        t = tone.copy()
        wall = mats == 'wall'
        back = wall & (nw[..., 1] > 0.7) & (ids == 'backwall')
        dist = np.hypot(x - light[0], z - light[1])
        t[back] = (0.02 + 0.5 * np.clip((dist - 600) / 2400, 0, 1) ** 1.4)[back]
        side = wall & (np.abs(nw[..., 0]) > 0.7) & (ids == 'sidewall')
        t[side] = (0.32 + 0.2 * np.clip(y / 1500, 0, 1))[side]
        ceil = wall & (ids == 'ceiling')
        t[ceil] = 0.25
        reveal = wall & (y < -1) & (np.abs(nw[..., 1]) < 0.5)
        t[reveal] = 0.5
        floor = mats == 'floor'
        fd = np.hypot(x - light[0], y)
        t[floor] = (0.30 + 0.25 * np.clip(fd / 3000, 0, 1))[floor]
        frame_ = mats == 'frame'
        lam = np.clip(-(nw @ sun), 0, 1)
        t[frame_] = (0.05 + 0.32 * (1 - lam))[frame_]
        leaf = (ids == 'doorleaf') & (nw[..., 1] > 0.7)
        t[leaf] = 0.10
        lay.wash = dict(back=back, side=side, ceil=ceil, floor=floor, shade=reveal | ((ids == 'lining-l') | (ids == 'lining-r')),
                        leaf=leaf)
        return t
    return fn


def wash_svg(build, draw, np, lay, scene, view, W, H, light):
    from skimage import measure
    c = view.px(build.project(scene, [(light[0], -100, light[1])])[0])[0]
    defs = (f'<defs><radialGradient id="wb" gradientUnits="userSpaceOnUse" cx="{c[0]:.0f}" cy="{c[1]:.0f}" r="{1.05 * W:.0f}">'
            '<stop offset=".12" stop-opacity="0"/><stop offset=".55" stop-opacity=".07"/><stop offset="1" stop-opacity=".16"/></radialGradient>'
            f'<linearGradient id="wf" gradientUnits="userSpaceOnUse" x1="0" y1="{H * 0.55:.0f}" x2="0" y2="{H:.0f}">'
            '<stop offset="0" stop-opacity=".05"/><stop offset="1" stop-opacity=".15"/></linearGradient></defs>')
    fills = {'back': 'url(#wb)', 'side': '#000', 'ceil': '#000', 'floor': 'url(#wf)', 'shade': '#000', 'leaf': '#000'}
    alpha = {'back': 1, 'side': .09, 'ceil': .07, 'floor': 1, 'shade': .2, 'leaf': .04}
    out = [defs]
    for k, m in lay.wash.items():
        if not m.any():
            continue
        polys = []
        for cc in measure.find_contours(np.pad(m.astype(float), 1), 0.5):
            cc = (cc[:, ::-1] - 1) / lay.R.ss
            if len(cc) >= 4 and draw.length(cc) > 12:
                polys.append(draw.simplify(cc, 0.6))
        if polys:
            out.append(f'<path fill="{fills[k]}" fill-opacity="{alpha[k]}" fill-rule="evenodd" d="{draw.d_of(polys, closed=True)}"/>')
    return '<g class="wash">' + ''.join(out) + '</g>'


def draw_one(build, draw, np, scene, state, view, W, H, v, layout):
    F = layout.get('FLOOR', scenes.FLOOR)
    light = (200.0, F + 1300.0)                   # brightest round the system, a little above its middle
    lay, fl, hat, pl = build.make(scene, state, view, seed=SEEDS[state], k=0.9, wob=0.3, lw_min=1.0, sil_gap=60.0,
                                  tone_fn=tone_fn(build, np, scene, view, light), extra_fam=build.ROOM_FAM)
    R = lay.R
    held = set(scenes.HELD_SUPPORTS) | {'books'}
    bad = build.rod_occlusion(scene, view, R, [l['p'] for l in pl], held)
    print(f'        {scene}/{state}: occlusion check, rod lines drawn over a held object: {bad or "none"}', flush=True)
    if state == 'use' and bad:
        raise SystemExit(f'occlusion check failed in {scene}/{state}: {bad}')
    if v.get('closed'):
        empty = int((R.part < 0).sum())
        print(f'        {scene}/{state}: closure check, raster pixels showing nothing (holes in the room): {empty}', flush=True)
        if empty:
            raise SystemExit(f'closure check failed in {scene}/{state}: {empty} empty pixels')
    rng = np.random.default_rng(SEEDS[state] + 5)
    extra = []
    corner = v['room'].get('corner')
    x_lo = corner if corner is not None else -2600.0
    depth = v['room'].get('depth', 1350.0)
    fb = []
    for x in np.arange(x_lo + 70, 3400.0, 142):
        fb += build.visible_runs(scene, view, R, build.densify([(x, 2, F + 0.5), (x, depth, F + 0.5)], 25))
        for yb in np.arange(rng.uniform(200, 900), depth, rng.uniform(900, 1300)):
            fb += build.visible_runs(scene, view, R, build.densify([(x, yb, F + 0.5), (x + 142, yb, F + 0.5)], 10))
    extra.append(f'<path class="fb" d="{draw.d_of([draw.pencil(p, rng, 0.3) for p in fb])}"/>')
    if state == 'use':
        st, wr = [], []
        for name in scenes.RACKETS:
            strings, wrap = scenes.racket_lines(name)
            for sgm in strings:
                st += build.visible_runs(scene, view, R, build.densify(sgm, 4), rel=0.0012, min_len=1)
            for sgm in wrap:
                wr += build.visible_runs(scene, view, R, build.densify(sgm, 2), rel=0.0012, min_len=1)
        extra.append(f'<path class="st" d="{draw.d_of(st)}"/><path class="ln w1" d="{draw.d_of(wr)}"/>')
        cl = []
        for line in scenes.bcap_seams():
            for run in build.visible_runs(scene, view, R, build.densify(np.array(line), 3), rel=0.0015, min_len=2):
                cl.append(draw.pencil(run, rng, 0.2))
        extra.append(f'<path class="ln w1" d="{draw.d_of(cl)}"/>')
        if layout.get('PUMP_MODE') == 'hang':
            # a soft shadow on the floor right under the hanging foot: light strokes along the boards, denser inside
            k = [w for w in scenes.WALL_SET if w[2] == 'ring-holder'][0][0]
            ax, ay = scenes.DOWEL_X[k - 1], scenes.AXIS_Y + scenes.RING_HOLDER['layout']['OY']
            sh = []
            for rx, ry, step in ((165.0, 62.0, 9.0), (120.0, 42.0, 9.0)):
                for yy in np.arange(-ry + step / 2 + (0 if rx > 150 else step / 2), ry, step):
                    hx = rx * math.sqrt(max(0.0, 1 - (yy / ry) ** 2))
                    if hx < 8:
                        continue
                    jit = rng.uniform(-6, 6)
                    seg = [(ax - hx + jit, ay + 6 + yy, F + 0.6), (ax + hx + jit, ay + 6 + yy, F + 0.6)]
                    for run in build.visible_runs(scene, view, R, build.densify(seg, 6)):
                        sh.append(draw.pencil(run, rng, 0.25))
            extra.append(f'<path class="hw" d="{draw.d_of(sh)}"/>')
    body = (f'<rect class="paper" width="{W}" height="{H}"/>{wash_svg(build, draw, np, lay, scene, view, W, H, light)}'
            f'<g class="hx">{build.emit_hatch(hat)}</g>' + ''.join(extra) + f'<g class="lx">{build.emit_lines(pl)}</g>')
    if state == 'use' and v.get('closed'):
        # close-up boxes (fractions of the drawing): the door with its casing, floor and head; the hanging pump
        d = door_of(v['room'])[0]
        boxes = {'door': [(x, y, z) for x in (d['x0'] - d['casing'] - 120, d['x1'] + d['casing'] + 60) for y in (0, 60)
                          for z in (F - 30, F + d['h'] + d['casing'] + 120)],
                 'pump': [(x, y, z) for x in (-110, 150) for y in (60, 200)
                          for z in (F - 10, [w for w in scenes.WALL_SET if w[2] == 'ring-holder'][0][1] + 140)]}
        crops = {}
        for k, P in boxes.items():
            xy = view.px(build.project(scene, P)[0])
            lo, hi = xy.min(0), xy.max(0)
            pad = 0.06 * (hi - lo).max()
            crops[k] = [round(float(max(0.0, v_)), 4) for v_ in ((lo[0] - pad) / W, (lo[1] - pad) / H)] + \
                       [round(float(min(1.0, v_)), 4) for v_ in ((hi[0] + pad) / W, (hi[1] + pad) / H)]
        cp = HERE / 'build' / f"{scene[:-2] if scene.endswith('_m') else scene}-crops.json"
        allc = json.loads(cp.read_text()) if cp.exists() else {}
        allc[scene] = crops
        cp.write_text(json.dumps(allc, indent=1))
    what = {'use': 'the wall in use', 'system': 'the system alone', 'frame': 'the frame alone'}[state]
    build.write(f'{scene}-{state}', W, H, body, 'dw-hero', f'Hero variant {scene}: {what}, beside an interior door')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'stats'
    if cmd == 'stats':
        for k, r in all_stats().items():
            print(f'{k:16s}', json.dumps(r))
    elif cmd == 'spec':
        write_specs()
    elif cmd == 'render':
        render(sys.argv[2:])
    elif cmd == 'collide-list':
        # the room negatives run on a variant with a corner wall and on the option (its own floor height)
        lst = {n: dict(scenes=[n, (v.get('phone_from') or n) + '_m'], layout=v.get('layout', {}), negatives=n in ('v2', 'v3x'))
               for n, v in VARIANTS.items()}
        BUILD.mkdir(exist_ok=True)
        (BUILD / 'collide_list.json').write_text(json.dumps(lst))
        print(f'{len(lst)} variants -> {BUILD / "collide_list.json"}')
    else:
        sys.exit(f'variants.py {cmd}: stats, spec, render or collide-list')

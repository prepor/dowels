"""Physical-plausibility check for the hero wall: no collisions, no floating items, valid hook placement.

    DOWELS_HERE=pipeline DOWELS_SPEC=spec.json freecadcmd pipeline/collide.py
    (DOWELS_COLLIDE_FULL=1 re-measures every distance on whole solids for verification)

Checks exact FreeCAD solids built from the scene spec (solid by solid):
  1. Collisions: every held object against every other object and room surface (> 0.5 mm penetration fails).
  2. Supports: each held object touches its declared support(s) within 0.3 mm ('on:' verifies vertical support;
     'clear:floor:30' verifies hanging clearance above the floor).
  3. Placement: hook clamps inside band-clamp height windows (>= 10 mm margin), >= 135 mm spacing per dowel,
     neighbouring holders separated by footprint/height/lift path.
  4. States: frame <= system <= use, and desktop/phone specs list identical wall parts.
  5. Negatives: colliding cap, pushed/sunk/lifted items, invalid placements, pump touching/sunk into floor.
Exits non-zero if any check fails or any negative is missed.
"""
import json, math, os, sys, time
sys.argv = [sys.argv[0]]
HERE = os.environ['DOWELS_HERE']
SPEC = json.load(open(os.environ['DOWELS_SPEC']))
exec(open(os.path.join(HERE, 'fc_extract.py')).read().split("only = [x for x")[0])
sys.path.insert(0, HERE)
import scenes
import Part
import FreeCAD as App

TOUCH, DEPTH = 0.3, 0.5
T0 = time.time()
FULL = os.environ.get('DOWELS_COLLIDE_FULL') == '1'
FULL_DIFF = []


def box_dist(b1, b2):
    dx = max(0.0, b1.XMin - b2.XMax, b2.XMin - b1.XMax)
    dy = max(0.0, b1.YMin - b2.YMax, b2.YMin - b1.YMax)
    dz = max(0.0, b1.ZMin - b2.ZMax, b2.ZMin - b1.ZMax)
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def near_faces(s, box, r):
    b = App.BoundBox(box)
    b.enlarge(r)
    return [f for f in s.Faces if f.BoundBox.intersect(b)]


def inside(x, y):
    if not y.Solids or not x.BoundBox.intersect(y.BoundBox):
        return False
    return any(y.isInside(c.Vertexes[0].Point, 0.0, True) for c in (x.Shells or x.Faces or x.Edges) if c.Vertexes)


def solid_gap(sa, sb):
    """Exact minimum boundary distance between two solids via expanding nearby-face search, with shell-containment check."""
    r = box_dist(sa.BoundBox, sb.BoundBox) + 1.0
    na, nb = len(sa.Faces), len(sb.Faces)
    while True:
        fa, fb = near_faces(sa, sb.BoundBox, r), near_faces(sb, sa.BoundBox, r)
        if len(fa) == na and len(fb) == nb:
            return sa.distToShape(sb)[0]
        if fa and fb:
            d = Part.makeCompound(fa).distToShape(Part.makeCompound(fb))[0]
            if d <= r:
                break
        r *= 4
    if d > 0 and (inside(sb, sa) or inside(sa, sb)):
        return 0.0
    return d


def gap(a, b):
    """Smallest distance between two shapes, solid by solid (0 when touching or overlapping)."""
    pairs = sorted(((box_dist(sa.BoundBox, sb.BoundBox), i, j, sa, sb) for i, sa in enumerate(solids_of(a))
                    for j, sb in enumerate(solids_of(b))), key=lambda t: t[:3])
    best = math.inf
    for lb, _, _, sa, sb in pairs:
        if lb >= best:
            break
        best = min(best, solid_gap(sa, sb))
        if best == 0.0:
            break
    if FULL:
        whole = min(sa.distToShape(sb)[0] for sa in solids_of(a) for sb in solids_of(b))
        if abs(whole - best) > 1e-6:
            vol = sum(sa.common(sb).Volume for sa in solids_of(a) for sb in solids_of(b)
                      if sa.Solids and sb.Solids and sa.BoundBox.intersect(sb.BoundBox))
            whole = 0.0 if vol > 1e-6 else whole
        FULL_DIFF.append((best, whole))
    return best


def gap_selftest():
    """Verify solid_gap against whole-solid distances and overlapping/nested hollow solids."""
    box = lambda x, y, z, s=10.0: Part.makeBox(s, s, s, App.Vector(x, y, z))
    cube = lambda lo, hi: Part.makeBox(hi - lo, hi - lo, hi - lo, App.Vector(lo, lo, lo))
    hollow_a = cube(-10, 30).cut(cube(-6, 14))
    hollow_b = cube(-8, 16).cut(cube(-4, 12))
    hollow_b_rev = Part.makeSolid(Part.makeCompound(list(reversed(hollow_b.Shells))))
    cases = [(box(0, 0, 0), box(10.95, 0, 0), None), (box(0, 0, 0), box(11.05, 0, 0), None),
             (box(0, 0, 0), box(10.6, 10.6, 10.6), None), (box(0, 0, 0), box(15.0, 0, 0), None),
             (box(0, 0, 0, 40.0), box(10, 10, 10), None), (box(10, 10, 10), box(0, 0, 0, 40.0), None),
             (Part.makeCylinder(5.0, 30.0, App.Vector(0, 0, 0)), box(5.31, -5, 0), None),
             (Part.makeCylinder(5.0, 30.0, App.Vector(0, 0, 0)), box(3.0, -5, 31.2), None),
             (Part.makeSphere(8.0, App.Vector(0, 0, 0)), box(-2, -2, -2, 4.0), None),
             (hollow_a, hollow_b_rev, 0.0), (hollow_a, hollow_b, 0.0), (hollow_b_rev, hollow_a, 0.0),
             (hollow_a, cube(-4, 12), 2.0), (box(0, 0, 0, 40.0), Part.makePlane(5, 5, App.Vector(10, 10, 10)), 0.0)]
    bad, hollow_gaps = [], []
    for i, (a, b, want) in enumerate(cases):
        fast = solid_gap(a, b)
        if want is None:
            ok_ = abs(fast - a.distToShape(b)[0]) <= 1e-6
        else:
            vol = a.common(b).Volume if a.Solids and b.Solids else 0.0
            ok_ = abs(fast - want) <= 1e-6 and ((vol > 1e-6) == (want == 0.0) or not (a.Solids and b.Solids))
        if not ok_:
            bad.append(i)
        if 9 <= i <= 11:
            hollow_gaps.append((fast, a.distToShape(b)[0]))
    return bad, len(cases), hollow_gaps


SC, LAYER = os.environ.get('DOWELS_SCENE', 'room'), os.environ.get('DOWELS_LAYER', 'use')
ALL = SPEC['scenes'][SC]['layers'][LAYER]['own']
HELD = set(scenes.HELD_SUPPORTS)
CACHE, PAIRS, KEYS = {}, {}, {}


def step(msg, t):
    print(f'  [{time.time() - t:5.1f} s] {msg}', flush=True)


def obj_of(p):
    if p.get('grp') == 'books':
        return p['id']
    if p.get('grp') == 'room':
        return 'room:' + p['id']
    return p.get('grp')


def solid_of(p):
    key = json.dumps(p, sort_keys=True)
    if key not in CACHE:
        CACHE[key] = solid(p)
    return CACHE[key]


def build(parts, moves=None):
    moves = moves or {}
    shapes = {}
    KEYS.clear()
    for p in parts:
        o = obj_of(p)
        d = moves.get(o, (0, 0, 0))
        KEYS.setdefault(o, []).append(json.dumps(p, sort_keys=True) + json.dumps(list(d)))
        s = solid_of(p)
        if any(d):
            s = s.copy()
            s.translate(App.Vector(*d))
        shapes.setdefault(o, []).extend(solids_of(s))
    return shapes


def okey(o):
    return '|'.join(sorted(KEYS[o]))


def bbox(solids, margin=0.0):
    b = App.BoundBox()
    for s in solids:
        b.add(s.BoundBox)
    b.enlarge(margin)
    return b


def compound(solids):
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def collisions(shapes, only=None):
    problems, pairs, contacts, done = [], 0, [], set()
    names = list(shapes)
    boxes = {k: bbox(v, 0.5) for k, v in shapes.items()}
    for a in names:
        if a not in HELD or (only and a not in only):
            continue
        for b in names:
            if b == a or (b, a) in done or (a, b) in done:
                continue
            done.add((a, b))
            if not boxes[a].intersect(boxes[b]):
                continue
            pairs += 1
            key = tuple(sorted((okey(a), okey(b))))
            if key not in PAIRS:
                PAIRS[key] = contact(compound(shapes[a]), compound(shapes[b]))
            vol, depth = PAIRS[key]
            if vol > 1e-3 and depth <= DEPTH:
                contacts.append((a, b, round(vol, 2), round(depth, 2)))
            if depth > DEPTH:
                problems.append(f'COLLISION {a} / {b}: about {depth:.1f} mm deep (estimated), {vol:.0f} mm^3')
    return problems, pairs, contacts


def supports(shapes, parts, only=None):
    problems = []

    def support(sup):
        if ':' not in sup:
            return shapes[sup]
        g, i = sup.split(':')
        return [s for p in parts if p.get('grp') == g and p.get('id') == i for s in solids_of(solid_of(p))]

    for a in [k for k in shapes if k in HELD]:
        if only and a not in only:
            continue
        for sup in scenes.HELD_SUPPORTS[a]:
            if sup.startswith('clear:'):
                _, what, mm = sup.split(':')
                g = bbox(shapes[a]).ZMin - scenes.FLOOR
                if g < float(mm):
                    problems.append(f'TOUCHES {a}: {max(g, 0.0):.1f} mm above the {what}; must hang at least {mm} mm clear')
                continue
            rests = sup.startswith('on:')
            sup = sup[3:] if rests else sup
            if sup == 'floor':
                d = bbox(shapes[a]).ZMin - scenes.FLOOR
                if d > TOUCH:
                    problems.append(f'FLOATS {a}: {d:.2f} mm above the floor')
                continue
            if rests:
                low = [s.copy() for s in shapes[a]]
                for s in low:
                    s.translate(App.Vector(0, 0, -TOUCH))
                if contact(compound(low), compound(support(sup)))[0] <= 1e-3:
                    problems.append(f'FLOATS {a}: nothing of {sup} under it (a {TOUCH} mm drop is free)')
                continue
            d = gap(compound(shapes[a]), compound(support(sup)))
            if d > TOUCH:
                problems.append(f'FLOATS {a}: {d:.2f} mm from {sup}')
    return problems


def placement(wall_set):
    problems, clamps = [], []
    for k, z, kind in wall_set:
        clamps.append((k, z, kind))
        if kind == 'shelf':
            clamps.append((k, z - scenes.SHELF_SPACING, 'shelf (lower clamp)'))
    for k, z, kind in clamps:
        if not any(lo <= z <= hi for lo, hi in scenes.HOOK_WINDOWS):
            problems.append(f'PLACEMENT {kind} on rod {k} at z {z:g}: outside the hook windows {scenes.HOOK_WINDOWS}')
    um = scenes.U_HOLDER['measured']
    rl = scenes.RING_HOLDER['layout']
    dimensions = {'u-holder': (um['pocket_w'] + 24, um['collar_z'][1] - um['collar_z'][0]),
                  'ring-holder': (rl['width'], rl['height'])}
    for i, (k1, z1, n1) in enumerate(clamps):
        for k2, z2, n2 in clamps[i + 1:]:
            if k1 == k2 and abs(z1 - z2) < scenes.HOOK_SPACING:
                problems.append(f'PLACEMENT rod {k1}: {n1} at z {z1:g} and {n2} at z {z2:g} are {abs(z1 - z2):g} mm apart '
                                f'(at least {scenes.HOOK_SPACING:g})')
            if abs(k1 - k2) == 1 and n1 in dimensions and n2 in dimensions:
                w1, h1 = dimensions[n1]; w2, h2 = dimensions[n2]
                pitch = abs(scenes.DOWEL_X[k1 - 1] - scenes.DOWEL_X[k2 - 1])
                dz = 0 if (w1 + w2) / 2 + 1 <= pitch else (h1 if z1 <= z2 else h2) + 51
                if abs(z1 - z2) < dz:
                    problems.append(f'PLACEMENT {n1}/{n2} on rods {k1} and {k2} only {abs(z1-z2):g} mm apart ({dz:g})')
    return problems


def states(desk='room', phone='room_m'):
    problems = []
    key = lambda L: {json.dumps(p, sort_keys=True) for p in L if p.get('grp') != 'room'}
    for cam in (desk, phone):
        L = SPEC['scenes'][cam]['layers']
        use, system, frame = key(L['use']['own']), key(L['system']['own']), key(L['frame']['own'])
        if not (frame <= system <= use):
            problems.append(f'STATES {cam}: frame <= system <= use does not hold')
        held = {json.dumps(p, sort_keys=True) for p in L['use']['own'] if obj_of(p) in HELD or p.get('grp') == 'books'}
        if system != use - held:
            problems.append(f'STATES {cam}: "The system" is not "In use" without the held objects')
        if any(obj_of(json.loads(p)) in HELD for p in system):
            problems.append(f'STATES {cam}: a held object in "The system"')
    for st in ('use', 'system', 'frame'):
        if key(SPEC['scenes'][desk]['layers'][st]['own']) != key(SPEC['scenes'][phone]['layers'][st]['own']):
            problems.append(f'STATES {st}: the phone camera spec lists different parts from desktop')
    return problems


def check(label, parts=ALL, moves=None, only=None, wall_set=None, quiet=False):
    t = time.time()
    shapes = build(parts, moves)
    problems, pairs, contacts = collisions(shapes, only)
    problems += supports(shapes, parts, only)
    if wall_set is not None:
        problems += placement(wall_set)
    held = sorted(k for k in shapes if k in HELD and (not only or k in only))
    hollow = sorted({k for k, v in shapes.items() for x in v if len(x.Shells) > 1}) if not only else []
    what = (f'{len(held)} held objects' if not only else 're-tested: ' + ', '.join(held)) if parts else 'placement only'
    step(f'{label}: {len(parts)} parts, {what}, {pairs} close pairs measured; {len(problems)} problems', t)
    if parts and not only:
        print(f'      objects with a hollow solid: {", ".join(hollow) or "none"}', flush=True)
    if not quiet:
        for c in contacts:
            print(f'      overlap within {DEPTH} mm allowance: {c[0]} / {c[1]}, {c[2]} mm^3, about {c[3]} mm', flush=True)
    for pr in problems:
        print('     ', pr, flush=True)
    return problems


def negative(label, expect, **kw):
    found = check('negative: ' + label, quiet=True, **kw)
    caught = any(pr.startswith(expect) for pr in found)
    print(f'      -> {"caught" if caught else "MISSED"} (needs a problem starting "{expect}")', flush=True)
    return caught


ok = True
t = time.time()
bad, n, hollow_gaps = gap_selftest()
step(f'distance self-test: {n} cases; {len(bad)} wrong {bad or ""}', t)
print('      overlapping hollow boxes (3 shell orders): ' + ', '.join(f'{f:g} mm' for f, w in hollow_gaps) +
      ' (must be 0); OpenCascade\'s whole-solid distance for them: ' + ', '.join(f'{w:g} mm' for f, w in hollow_gaps), flush=True)
ok &= not bad

ok &= not check(f'{SC} / {LAYER}', wall_set=scenes.WALL_SET if SC == 'room' else None)
if SC == 'room':
    t = time.time()
    st = states()
    step(f'states: use / system / frame, desktop / phone specs; {len(st)} problems', t)
    for pr in st:
        print('     ', pr, flush=True)
    ok &= not st
    base = [p for p in ALL if p.get('grp') != 'cap']
    colliding_cap = base + scenes.bcap_part(colliding=True, grp='cap')
    shapes = build(ALL)
    rod4_gap = gap(compound(shapes['cap']), compound(shapes['rod4']))
    k, zr, _ = [w for w in scenes.WALL_SET if w[2] == 'u-holder'][0]
    bad_racket = [w if w[2] != 'u-holder' else (k, 100, 'u-holder') for w in scenes.WALL_SET]
    bad_spacing = scenes.WALL_SET + [(5, scenes.WALL_SET[1][1] - 60, 'hook')]
    g = bbox(shapes['pump']).ZMin - scenes.FLOOR
    negatives = [
        ('colliding cap regression pose', 'COLLISION cap / rod4', dict(parts=colliding_cap, only={'cap'})),
        ('cap pushed 5 mm into rod 4', 'COLLISION cap / rod4', dict(moves={'cap': (0, -(rod4_gap + 5.0), 0)}, only={'cap'})),
        ('cap sunk 3 mm into the Horn', 'COLLISION cap / acc1', dict(moves={'cap': (0, 0, -3)}, only={'cap'})),
        ('cap lifted 2 mm off the Horn', 'FLOATS cap', dict(moves={'cap': (0, 0, 2)}, only={'cap'})),
        ('tennis racket sunk 3 mm into its rims', 'COLLISION racket_t / acc7', dict(moves={'racket_t': (0, 0, -3)}, only={'racket_t'})),
        ('squash racket lifted 2 mm off its rims', 'FLOATS racket_s', dict(moves={'racket_s': (0, 0, 2)}, only={'racket_s'})),
        ('a book pushed 10 mm into its neighbour', 'COLLISION book1 / book0', dict(moves={'book1': (-10, 0, 0)}, only={'book1'})),
        ('squash racket lifted 0.8 mm off its rims (inside 1 mm face margin)', 'FLOATS racket_s',
         dict(moves={'racket_s': (0, 0, 0.8)}, only={'racket_s'})),
        ('tote lifted 1.2 mm off its hook (past 1 mm face margin)', 'FLOATS tote', dict(moves={'tote': (0, 0, 1.2)}, only={'tote'})),
        ('U holder outside band window at z 100', 'PLACEMENT u-holder on rod 5', dict(parts=[], wall_set=bad_racket)),
        ('hook 60 mm under the Horn on rod 5', 'PLACEMENT rod 5', dict(parts=[], wall_set=bad_spacing)),
        (f'pump standing on the floor (lowered {g:.0f} mm)', 'TOUCHES pump', dict(moves={'pump': (0, 0, -g)}, only={'pump'})),
        ('pump lifted 2 mm off the ring', 'FLOATS pump', dict(moves={'pump': (0, 0, 2)}, only={'pump'})),
        (f'pump lowered {g + 3.0:.0f} mm (3 mm into the floor)', 'COLLISION pump / room:floor',
         dict(moves={'pump': (0, 0, -(g + 3.0))}, only={'pump'})),
    ]
    for label, expect, kw in negatives:
        ok &= negative(label, expect, **kw)
if FULL:
    worst = max((abs(f - w) for f, w in FULL_DIFF), default=0.0)
    print(f'  --full: {len(FULL_DIFF)} distances re-measured on whole solids; largest diff {worst:.2e} mm', flush=True)
    ok &= worst <= 0.01
print(f'collide: {"OK" if ok else "FAIL"} ({time.time() - T0:.1f} s)', flush=True)
os._exit(0 if ok else 1)

"""Physical-plausibility check for the hero wall: nothing cuts into anything, nothing floats, every hook is placeable.

    DOWELS_HERE=pipeline DOWELS_SPEC=spec.json freecadcmd pipeline/collide.py
    (DOWELS_SCENE / DOWELS_LAYER check another layer, e.g. opts / hoodie for the garment-options sheet;
     DOWELS_VARIANTS=list.json with DOWELS_SPEC=hero-variants/build/spec_full.json checks the hero variants;
     DOWELS_COLLIDE_FULL=1 is the slow --full run: every distance again on the whole solids, as before the speed-up)

Exact FreeCAD solids from the scene spec, the very solids the hero drawings are made from, every boolean solid by
solid (fc_extract.contact): a boolean against a compound of overlapping solids comes back empty, which is how the
revision-5 cap went through rods 4 and 5 and the wall unseen.
  1. Collisions: every held object (each book on its own, the board, plant, keys, the cap, tote, pump, both rackets)
     against every other object: rods, wall clamps, hook clamps, covers, heads, the shelf, the other held objects,
     and every room part in the scene (walls, floor, window or door, skirting, switch, ceiling). A penetration whose
     estimated depth (fc_extract.contact) is over 0.5 mm fails; shallower overlaps are listed as contacts.
  2. Supports: each held object must touch (within 0.3 mm) everything scenes.HELD_SUPPORTS names for it (the distance
     is the exact solid-to-solid one, measured on the faces near each other: gap / solid_gap, self-tested at start);
     'on:' means it rests on it (a 0.3 mm drop would cut into it); 'group:part' names one part of a group.
     'clear:floor:30' means it hangs at least 30 mm above the floor (the hanging pump of hero variant v1).
  3. Placement: every hook clamp inside the band-clamp height windows (README, kept 10 mm inside), at least 135 mm
     from the next one on its rod, holders on neighbouring rods separated by their footprint, height and lift path.
  4. States: in the scene specs, "The system" is "In use" without the held objects, "The frame" is a subset of the
     system, and the phone camera's spec lists the same parts as the desktop one (the drawings are not compared).
  5. Negatives (always run; only the moved object is re-tested): Andrey's case (the revision-5 cap), the cap pushed 5 mm
     into rod 4, sunk into the Horn, lifted off it, a racket sunk into its rims or lifted off them, a book pushed into
     its neighbour, a racket 0.39 mm and the tote 1.08 mm off their supports (inside and just past the distance's
     first face margin), the U holder back at z 100, two hooks 60 mm apart on one rod; with a hanging pump (the
     page's hero h2) also the pump standing on the floor, lifted off its ring, and lowered 3 mm into the floor. Each must
     fail with the problem it was made for, not just any problem. The variants run adds two room negatives (a pump sunk
     into the floor, the shelf board pushed into the corner wall); a hanging pump is first lowered by its clearance.
The page's hero is checked in its own layout (scenes.hero(): scenes.HEROES[scenes.HERO]).
Exits 1 if the wall fails or a negative passes. Prints the time of every step.
"""
import json, math, os, sys, time
sys.argv = [sys.argv[0]]
HERE = os.environ['DOWELS_HERE']
SPEC = json.load(open(os.environ['DOWELS_SPEC']))
exec(open(os.path.join(HERE, 'fc_extract.py')).read().split("only = [x for x")[0])
sys.path.insert(0, HERE)
import numpy as np
import scenes
import Part
import FreeCAD as App

TOUCH, DEPTH, ATTACH, SAMPLE_DEPTH = 0.3, 0.5, 4.0, 1.0
T0 = time.time()
FULL = os.environ.get('DOWELS_COLLIDE_FULL') == '1'
FULL_DIFF = []                   # --full: (fast, reference) for every distance measured


def box_dist(b1, b2):
    """the distance between two bounding boxes: no point of the shapes inside them is closer than this"""
    dx = max(0.0, b1.XMin - b2.XMax, b2.XMin - b1.XMax)
    dy = max(0.0, b1.YMin - b2.YMax, b2.YMin - b1.YMax)
    dz = max(0.0, b1.ZMin - b2.ZMax, b2.ZMin - b1.ZMax)
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def near_faces(s, box, r):
    b = App.BoundBox(box)
    b.enlarge(r)
    return [f for f in s.Faces if f.BoundBox.intersect(b)]


def inside(x, y):
    """some boundary piece of x lies inside the solid y: one point of every shell of x (of every face, or edge, when x
    has no shells), each tested against y. When the two boundaries do not meet, each connected shell lies wholly inside
    y or wholly outside it, so one point a shell decides it, cavity shells included."""
    if not y.Solids or not x.BoundBox.intersect(y.BoundBox):
        return False
    return any(y.isInside(c.Vertexes[0].Point, 0.0, True) for c in (x.Shells or x.Faces or x.Edges) if c.Vertexes)


def solid_gap(sa, sb):
    """exactly sa.distToShape(sb)[0], measured only on the faces near the other solid. The faces whose boxes come within
    r of the other solid's box hold the two closest boundary points whenever those are within r, so a face distance
    d <= r is the boundary distance itself; otherwise r grows (x4) up to the whole solids. Two solids whose boundaries
    stay d > 0 apart still overlap if a boundary piece of one lies inside the other (a solid inside another, or
    through a cavity): then, as OpenCascade gives for solids, the distance is 0. If the two overlap and their boundaries
    do not meet, the overlap's own boundary is made of boundary points of one lying inside the other, so some whole
    shell lies inside the other solid and `inside` finds it."""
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
    """the smallest distance between two shapes, solid by solid (0 when they touch or overlap). fc_extract.gap
    measured every pair of whole solids with OpenCascade (34 s of the live hero's 50 s); here solid pairs go nearest
    bounding box first, a pair whose boxes are farther than the best so far is skipped, and each pair is measured on its
    nearby faces only, its overlap decided shell by shell (solid_gap). The same number wherever OpenCascade's own
    answer is right. For hollow solids OpenCascade depends on shell order (two overlapping hollow boxes: 2 mm in
    one order, 0 in the other); this one gives 0 in both, as their 5824 mm^3 overlap says."""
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
        if abs(whole - best) > 1e-6:                # OpenCascade disagrees: the overlap volume says who is right
            vol = sum(sa.common(sb).Volume for sa in solids_of(a) for sb in solids_of(b)
                      if sa.Solids and sb.Solids and sa.BoundBox.intersect(sb.BoundBox))
            whole = 0.0 if vol > 1e-6 else whole
        FULL_DIFF.append((best, whole))
    return best


def gap_selftest():
    """solid_gap against the whole-solid distance: boxes just inside and just past the first face margin (1 mm), a
    solid wholly inside another (both ways), a curved face; and hollow solids: two
    hollow boxes whose boundaries stay 2 mm apart but whose walls overlap by 5824 mm^3, in both shell orders, must be
    0; a box sitting free inside the other's cavity must be 2; a face inside a box, 0. Returns the failing cases and
    the measured distances of the overlapping hollow boxes."""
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
        if want is None:                          # single-shell solids: OpenCascade's whole-solid distance is the truth
            ok_ = abs(fast - a.distToShape(b)[0]) <= 1e-6
        else:                                     # hollow ones: the truth is the overlap volume (0 if they overlap)
            vol = a.common(b).Volume if a.Solids and b.Solids else 0.0
            ok_ = abs(fast - want) <= 1e-6 and ((vol > 1e-6) == (want == 0.0) or not (a.Solids and b.Solids))
        if not ok_:
            bad.append(i)
        if 9 <= i <= 11:
            hollow_gaps.append((fast, a.distToShape(b)[0]))
    return bad, len(cases), hollow_gaps
SC, LAYER = os.environ.get('DOWELS_SCENE', 'room'), os.environ.get('DOWELS_LAYER', 'use')
ALL = SPEC['scenes'][SC]['layers'][LAYER]['own'] if SC in SPEC['scenes'] else []   # (the variants spec has its own)
HELD = set(scenes.HELD_SUPPORTS)
CACHE = {}
PAIRS = {}                       # (object key, object key) -> (volume, depth): the variants share the system's pairs


def step(msg, t):
    print(f'  [{time.time() - t:5.1f} s] {msg}', flush=True)


def obj_of(p):
    """one physical object: each book on its own, each room part on its own, everything else by its group"""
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


def load_obj(path):
    V, F = [], []
    for line in open(path):
        if line.startswith('v '):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('f '):
            F.append([int(x.split('/')[0]) - 1 for x in line.split()[1:4]])
    return np.array(V), np.array(F)


def build(parts, moves=None):
    """solids per object (a list each, never one compound), and the cloth meshes {object: (V, F)}"""
    moves = moves or {}
    shapes, meshes = {}, {}
    KEYS.clear()
    for p in parts:
        o = obj_of(p)
        d = moves.get(o, (0, 0, 0))
        KEYS.setdefault(o, []).append(json.dumps(p, sort_keys=True) + json.dumps(list(d)))
        if p.get('kind') == 'mesh':
            V, F = load_obj(os.path.join(SPEC['project'], p['file']))
            meshes[o] = (V + np.array(d) + np.array(p.get('move', (0, 0, 0))), F)
            continue
        s = solid_of(p)
        if any(d):
            s = s.copy()
            s.translate(App.Vector(*d))
        shapes.setdefault(o, []).extend(solids_of(s))
    return shapes, meshes


KEYS = {}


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


def collisions(shapes, meshes, only=None):
    """penetrations deeper than DEPTH between a held object and anything; (problems, close pairs measured, contacts
    within the allowance). Pairs whose bounding boxes are more than 0.5 mm apart cannot touch and are not measured."""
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
    for m, (V, F) in meshes.items():                       # a cloth: samples on it, inside any solid near it
        if only and m not in only:
            continue
        E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        S = np.concatenate([V, V[F].mean(1), (V[E[:, 0]] + V[E[:, 1]]) / 2])
        lo, hi = S.min(0) - 2, S.max(0) + 2
        for name, solids in shapes.items():
            for sub in solids:
                bb = sub.BoundBox
                if bb.XMax < lo[0] or bb.XMin > hi[0] or bb.YMax < lo[1] or bb.YMin > hi[1] or bb.ZMax < lo[2] or bb.ZMin > hi[2]:
                    continue
                sel = ((S[:, 0] > bb.XMin) & (S[:, 0] < bb.XMax) & (S[:, 1] > bb.YMin) & (S[:, 1] < bb.YMax)
                       & (S[:, 2] > bb.ZMin) & (S[:, 2] < bb.ZMax))
                skin = Part.makeCompound(sub.Faces)
                deepest = max([skin.distToShape(Part.Vertex(App.Vector(*q)))[0] for q in S[sel]
                               if sub.isInside(App.Vector(*q), 0.01, False)] or [0.0])
                if deepest > SAMPLE_DEPTH:
                    problems.append(f'COLLISION {m} cloth / {name}: {deepest:.1f} mm deep')
    return problems, pairs, contacts


def supports(shapes, meshes, parts, only=None):
    problems = []

    def support(sup):
        if ':' not in sup:
            return shapes[sup]
        g, i = sup.split(':')
        return [s for p in parts if p.get('grp') == g and p.get('id') == i for s in solids_of(solid_of(p))]
    for a in [k for k in list(shapes) + list(meshes) if k in HELD]:
        if only and a not in only:
            continue
        for sup in scenes.HELD_SUPPORTS[a]:
            if sup.startswith('clear:'):                  # it hangs: at least this far above the floor (clear:floor:30)
                _, what, mm = sup.split(':')
                g = bbox(shapes[a]).ZMin - scenes.FLOOR
                if g < float(mm):
                    problems.append(f'TOUCHES {a}: {max(g, 0.0):.1f} mm above the {what}; it must hang at least {mm} mm clear')
                continue
            rests = sup.startswith('on:')
            sup = sup[3:] if rests else sup
            if a in meshes:                                 # a cloth-only garment: its nearest samples
                V = meshes[a][0]
                d = min(compound(support(sup)).distToShape(Part.Vertex(App.Vector(*q)))[0] for q in V[::25])
                if d > ATTACH:
                    problems.append(f'FLOATS {a}: {d:.1f} mm from {sup}')
                continue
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
    """hook clamps: inside the height windows, spaced on their rod, U holders staggered on neighbouring rods"""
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
    """in the scene specs: the three hero states list the same wall, each with less of it, on both cameras"""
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
            problems.append(f'STATES {st}: the phone camera\'s spec lists other parts than the desktop one')
    return problems


def check(label, parts=ALL, moves=None, only=None, wall_set=None, quiet=False):
    t = time.time()
    shapes, meshes = build(parts, moves)
    problems, pairs, contacts = collisions(shapes, meshes, only)
    problems += supports(shapes, meshes, parts, only)
    if wall_set is not None:
        problems += placement(wall_set)
    held = sorted(k for k in list(shapes) + list(meshes) if k in HELD and (not only or k in only))
    hollow = sorted({k for k, v in shapes.items() for x in v if len(x.Shells) > 1}) if not only else []
    what = (f'{len(held)} held objects' if not only else 're-tested: ' + ', '.join(held)) if parts else 'placement only'
    step(f'{label}: {len(parts)} parts, {what}, {pairs} close pairs measured; {len(problems)} problems', t)
    if parts and not only:
        print(f'      objects with a hollow (more than one shell) solid: {", ".join(hollow) or "none"}', flush=True)
    if not quiet:
        for c in contacts:
            print(f'      overlap within the {DEPTH} mm allowance: {c[0]} / {c[1]}, {c[2]} mm^3, about {c[3]} mm', flush=True)
    for pr in problems:
        print('     ', pr, flush=True)
    return problems


def negative(label, expect, **kw):
    """a broken variant: it must fail with the problem it was made for (`expect` begins one of its problem lines)"""
    found = check('negative: ' + label, quiet=True, **kw)
    caught = any(pr.startswith(expect) for pr in found)
    print(f'      -> {"caught" if caught else "MISSED"} (needs a problem starting "{expect}")', flush=True)
    return caught


ok = True
t = time.time()
bad, n, hollow_gaps = gap_selftest()
step(f'distance self-test: {n} cases against the whole-solid distance or, for hollow solids, the overlap volume; '
     f'{len(bad)} wrong {bad or ""}', t)
print(f'      overlapping hollow boxes (3 shell orders): ' + ', '.join(f'{f:g} mm' for f, w in hollow_gaps) +
      ' (must be 0); OpenCascade\'s whole-solid distance for them: ' + ', '.join(f'{w:g} mm' for f, w in hollow_gaps), flush=True)
ok &= not bad
VARIANTS = os.environ.get('DOWELS_VARIANTS')
if SC == 'room' and not VARIANTS:                 # the page's hero: its layout for the whole run (held: a context
    HERO = scenes.hero()                          # dropped at once would put the defaults back as it is collected)
    HERO.__enter__()
if VARIANTS:                     # the hero variants: every variant's wall in use, its states, two room negatives
    todo = json.loads(open(VARIANTS).read())
    for name, v in todo.items():
        desk, phone = v['scenes']
        with scenes.variant(**v.get('layout', {})):
            t = time.time()
            parts = SPEC['scenes'][desk]['layers']['use']['own']
            ok &= not check(f'{name} / use', parts=parts, wall_set=scenes.WALL_SET)
            st = states(desk, phone)
            step(f'{name} states: use / system / frame, desktop / phone specs; {len(st)} problems', time.time())
            for pr in st:
                print('     ', pr, flush=True)
            ok &= not st
            if scenes.PUMP_MODE == 'hang':                # the hanging pump: it must hang from the ring, clear of the floor
                shapes_, _ = build(parts)
                g = bbox(shapes_['pump']).ZMin - scenes.FLOOR
                ok &= negative(f'{name}: the pump standing on the floor (lowered {g:.0f} mm)', 'TOUCHES pump',
                               parts=parts, moves={'pump': (0, 0, -g)}, only={'pump'})
                ok &= negative(f'{name}: the pump lifted 2 mm off the ring', 'FLOATS pump',
                               parts=parts, moves={'pump': (0, 0, 2)}, only={'pump'})
            if v.get('negatives'):
                if scenes.PUMP_MODE == 'hang':              # a hanging pump: lowered its clearance, then 3 mm into the floor
                    shapes_, _ = build(parts)
                    drop = bbox(shapes_['pump']).ZMin - scenes.FLOOR + 3.0
                    ok &= negative(f'{name}: the pump lowered {drop:.0f} mm, 3 mm into the floor', 'COLLISION pump / room:floor',
                                   parts=parts, moves={'pump': (0, 0, -drop)}, only={'pump'})
                else:
                    ok &= negative(f'{name}: the pump sunk 3 mm into the floor', 'COLLISION pump / room:floor',
                                   parts=parts, moves={'pump': (0, 0, -3)}, only={'pump'})
                if any(p.get('id') == 'sidewall' for p in parts):
                    ok &= negative(f'{name}: the shelf board pushed 200 mm into the corner wall', 'COLLISION board / room:sidewall',
                                   parts=parts, moves={'board': (-200, 0, 0)}, only={'board'})
            step(f'{name}: total', t)
else:
    ok &= not check(f'{SC} / {LAYER}', wall_set=scenes.WALL_SET if SC == 'room' else None)
if SC == 'room' and not VARIANTS:
    t = time.time()
    st = states()
    step(f'states: use / system / frame, desktop / phone specs; {len(st)} problems', t)
    for pr in st:
        print('     ', pr, flush=True)
    ok &= not st
    # negatives: each must fail, with its own problem
    base = [p for p in ALL if p.get('grp') != 'cap']
    rev5 = base + scenes.garment_parts('bcap_rev5', grp='cap')
    shapes, _ = build(ALL)
    rod4_gap = gap(compound(shapes['cap']), compound(shapes['rod4']))
    k, zr, _ = [w for w in scenes.WALL_SET if w[2] == 'u-holder'][0]
    bad_racket = [w if w[2] != 'u-holder' else (k, 100, 'u-holder') for w in scenes.WALL_SET]
    bad_spacing = scenes.WALL_SET + [(5, scenes.WALL_SET[1][1] - 60, 'hook')]
    negatives = [
        ("Andrey's case: the cap as it was (revision 5)", 'COLLISION cap / rod4', dict(parts=rev5, only={'cap'})),
        ('cap pushed 5 mm into rod 4', 'COLLISION cap / rod4', dict(moves={'cap': (0, -(rod4_gap + 5.0), 0)}, only={'cap'})),
        ('cap sunk 3 mm into the Horn', 'COLLISION cap / acc1', dict(moves={'cap': (0, 0, -3)}, only={'cap'})),
        ('cap lifted 2 mm off the Horn', 'FLOATS cap', dict(moves={'cap': (0, 0, 2)}, only={'cap'})),
        ('tennis racket sunk 3 mm into its rims', 'COLLISION racket_t / acc7', dict(moves={'racket_t': (0, 0, -3)}, only={'racket_t'})),
        ('squash racket lifted 2 mm off its rims', 'FLOATS racket_s', dict(moves={'racket_s': (0, 0, 2)}, only={'racket_s'})),
        ('a book pushed 10 mm into its neighbour', 'COLLISION book1 / book0', dict(moves={'book1': (-10, 0, 0)}, only={'book1'})),
        # the near-face distance (gap): a support gap inside its first 1 mm face margin, and one past it
        ('squash racket lifted 0.8 mm off its rims (a 0.39 mm gap, inside the 1 mm face margin)', 'FLOATS racket_s',
         dict(moves={'racket_s': (0, 0, 0.8)}, only={'racket_s'})),
        ('tote lifted 1.2 mm off its hook (past the 1 mm face margin)', 'FLOATS tote', dict(moves={'tote': (0, 0, 1.2)}, only={'tote'})),
        ('the U holder back at z 100 (revision 5)', 'PLACEMENT u-holder on rod 5', dict(parts=[], wall_set=bad_racket)),
        ('a hook 60 mm under the Horn on rod 5', 'PLACEMENT rod 5', dict(parts=[], wall_set=bad_spacing)),
    ]
    if scenes.PUMP_MODE == 'hang':                # the hanging pump: it must hang from the ring, clear of the floor
        g = bbox(shapes['pump']).ZMin - scenes.FLOOR
        negatives += [
            (f'the pump standing on the floor (lowered {g:.0f} mm)', 'TOUCHES pump', dict(moves={'pump': (0, 0, -g)}, only={'pump'})),
            ('the pump lifted 2 mm off the ring', 'FLOATS pump', dict(moves={'pump': (0, 0, 2)}, only={'pump'})),
            (f'the pump lowered {g + 3.0:.0f} mm, 3 mm into the floor', 'COLLISION pump / room:floor',
             dict(moves={'pump': (0, 0, -(g + 3.0))}, only={'pump'})),
        ]
    for label, expect, kw in negatives:
        ok &= negative(label, expect, **kw)
if FULL:                         # opt-in: every distance measured above, again on the whole solids
    worst = max((abs(f - w) for f, w in FULL_DIFF), default=0.0)
    print(f'  --full: {len(FULL_DIFF)} distances re-measured on the whole solids; largest difference {worst:.2e} mm', flush=True)
    ok &= worst <= 0.01
print(f'collide: {"OK" if ok else "FAIL"} ({time.time() - T0:.1f} s)', flush=True)
os._exit(0 if ok else 1)

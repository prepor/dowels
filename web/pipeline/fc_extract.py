"""FreeCAD side of the drawing pipeline: STEP parts and simple solids -> hidden-line projection and tessellation.

Run headless with FreeCAD's interpreter:
    DOWELS_SPEC=spec.json DOWELS_OUT=raw.json freecadcmd fc_extract.py
    DOWELS_SPEC=spec.json DOWELS_OUT_DIR=raw/ freecadcmd fc_extract.py     (one layer file at a time)

Outputs per layer in camera coordinates (x right, y up, z toward viewer, mm):
  - visible edges from OpenCascade HLR (TechDraw.projectEx / HLRBRep): sharp, smooth, outline;
  - tessellation of each part for depth/normal rasterization;
  - optional horizontal layer slices (print bed drawing).
"""
import json, math, os, time
import FreeCAD as App
import Part
import TechDraw

SPEC = json.load(open(os.environ['DOWELS_SPEC']))
ROOT = SPEC['project']
cache = {}


def camera(e):
    n = math.sqrt(sum(c * c for c in e))
    e = [c / n for c in e]
    r = [-e[1], e[0], 0.0]                       # cross((0,0,1), e): keep verticals plumb
    n = math.sqrt(sum(c * c for c in r))
    r = [c / n for c in r]
    u = [e[1] * r[2] - e[2] * r[1], e[2] * r[0] - e[0] * r[2], e[0] * r[1] - e[1] * r[0]]
    return r, u, e


def matrix(rows, move=(0, 0, 0)):
    return App.Matrix(rows[0][0], rows[0][1], rows[0][2], move[0],
                      rows[1][0], rows[1][1], rows[1][2], move[1],
                      rows[2][0], rows[2][1], rows[2][2], move[2],
                      0, 0, 0, 1)


def V(t):
    return App.Vector(*t)


def prim(p):
    kind = p.get('kind', 'box')
    if kind == 'step':
        key = p['file']
        if key not in cache:
            cache[key] = Part.read(os.path.join(ROOT, key))
        s = cache[key]
        if 'solids' in p:
            s = Part.makeCompound([s.Solids[i] for i in p['solids']])
        return s.copy()
    if kind == 'cyl':
        return Part.makeCylinder(p['r'], p['h'], V(p['base']), V(p.get('dir', (0, 0, 1))))
    if kind == 'box':
        return Part.makeBox(*p['size'], V(p['base']))
    if kind == 'cone':
        return Part.makeCone(p['r1'], p['r2'], p['h'], V(p['base']), V(p.get('dir', (0, 0, 1))))
    if kind == 'sphere':
        return Part.makeSphere(p['r'], V(p['center']))
    if kind == 'torus':
        return Part.makeTorus(p['R'], p['r'], V(p['center']), V(p.get('dir', (0, 0, 1))))
    if kind == 'prism':
        def face(pts):
            return Part.Face(Part.makePolygon([V(q) for q in pts] + [V(pts[0])]))
        f = face(p['pts'])
        for h in p.get('holes', []):
            f = f.cut(face(h))
        return f.extrude(V(p['vec']))
    if kind == 'ellipsoid':
        a, b, c = p['radii']
        m = App.Matrix()
        m.scale(a, b, c)
        return Part.makeSphere(1.0).transformGeometry(m)
    if kind == 'loft':
        return Part.makeLoft([superellipse(*sec, n=p.get('n', 2.0)) for sec in p['sections']], True, False)
    if kind == 'sweep':
        if p.get('arc'):
            edge = Part.Arc(*[V(q) for q in p['pts']]).toShape()
        else:
            c = Part.BSplineCurve()
            c.interpolate([V(q) for q in p['pts']])
            edge = c.toShape()
        start, tang = edge.valueAt(edge.FirstParameter), edge.tangentAt(edge.FirstParameter)
        ring = Part.Wire(Part.makeCircle(p['r'], start, tang))
        return Part.Wire(edge).makePipeShell([ring], True, True)
    if kind == 'racket':
        return racket(p)
    if kind == 'bcap':
        return bcap(p)
    if kind == 'bolt':
        return bolt(p)
    if kind == 'screw':
        return screw(p)
    if kind == 'nut':
        return nut(p)
    if kind == 'plug':
        return plug(p)
    raise ValueError(kind)


def racket(p):
    """Racket extruded from its plane outline (scenes.racket_geom): frame, shaft, octagonal grip, and butt cap."""
    g = p['geom']
    X, Y, Z = p['at']
    dep = g['depth']

    def face(poly):
        pts = [V((X + u, Y - dep / 2, Z + s_)) for u, s_ in poly]
        return Part.Face(Part.makePolygon(pts + [pts[0]]))

    frame = face(g['outer'])
    for hole in g['holes']:
        frame = frame.cut(face(hole))
    frame = frame.fuse(face(g['shaft'])).removeSplitter()
    body = frame.extrude(V((0, dep, 0)))

    def octagon(w, d, s_, k=0.29):
        cu, cd = w * k, d * k
        pts = [(-w / 2 + cu, -d / 2), (w / 2 - cu, -d / 2), (w / 2, -d / 2 + cd), (w / 2, d / 2 - cd),
               (w / 2 - cu, d / 2), (-w / 2 + cu, d / 2), (-w / 2, d / 2 - cd), (-w / 2, -d / 2 + cd)]
        return Part.makePolygon([V((X + a, Y + b, Z + s_)) for a, b in pts] + [V((X + pts[0][0], Y + pts[0][1], Z + s_))])

    cap_w, cap_d, cap_t = g['cap']
    gw0, gd0, gw1, gd1 = g['grip_wd']
    grip = Part.makeLoft([octagon(gw0, gd0, cap_t), octagon(gw1, gd1, g['grip'])], True, True)
    cap = Part.makeLoft([octagon(cap_w, cap_d, 0.0), octagon(cap_w, cap_d, cap_t)], True, True)
    return body.fuse([grip, cap]).removeSplitter()


def bcap(p):
    """Baseball cap in local frame (crown +z, peak +y): hemispherical crown shell, rear strap cutout, peak, and button."""
    a, b, c, t = p['a'], p['b'], p['c'], 2.2

    def dome(ra, rb, rc):
        # Spherical dome so OCCT HLR properly hides geometry behind the crown.
        return Part.makeSphere(ra).common(Part.makeBox(4 * ra, 4 * ra, 2 * ra, V((-2 * ra, -2 * ra, 0))))

    shell = dome(a, b, c).cut(dome(a - t, b - t, c - t))
    opening = Part.makeCylinder(46.0, 60.0, V((0, -b - 20, 0)), V((0, 1, 0))).common(
        Part.makeBox(100, 60, 60, V((-50, -b - 20, 7.0))))
    shell = shell.cut(opening)

    def ell_face(ra, rb):
        e = Part.Ellipse(V((0, 0, 0)), max(ra, rb), min(ra, rb)).toShape()
        if rb > ra:
            e.rotate(V((0, 0, 0)), V((0, 0, 1)), 90)
        return Part.Face(Part.Wire(e))

    crescent = ell_face(a * 0.97, b + 70.0).cut(ell_face(a - 0.5, b - 0.5)).common(
        Part.Face(Part.makePolygon([V((-2 * a, 0.25 * b, 0)), V((2 * a, 0.25 * b, 0)), V((2 * a, 3 * b, 0)),
                                    V((-2 * a, 3 * b, 0)), V((-2 * a, 0.25 * b, 0))])))
    peak = crescent.extrude(V((0, 0, 3.0)))
    peak.rotate(V((0, b * 0.9, 0)), V((1, 0, 0)), 3.0)
    button = Part.makeSphere(6.0, V((0, 0, c + 1.0)))
    pieces = []
    for piece in (shell, peak, button):
        for so in (piece.Solids or [piece]):
            so = so.copy()
            if so.Volume < 0:
                so.reverse()
            pieces.append(so)
    # Fuse into a single valid solid so downstream booleans never face overlapping compounds.
    cap = pieces[0].fuse(pieces[1:]).removeSplitter()
    if len(cap.Solids) == 1 and cap.isValid():
        return cap.Solids[0]
    raise ValueError(f'bcap: fused cap is not one valid solid ({len(cap.Solids)} solids, valid {cap.isValid()})')


def solids_of(shape):
    """Split a shape into individual solids (avoiding booleans on overlapping compounds)."""
    return list(shape.Solids) if shape.Solids else [shape]


def contact(a, b, margin=0.5):
    """Penetration between two shapes, solid by solid: (common volume mm^3, estimated depth mm)."""
    vol, depth = 0.0, 0.0
    for sa in solids_of(a):
        ba = sa.BoundBox
        ba.enlarge(margin)
        for sb in solids_of(b):
            if not ba.intersect(sb.BoundBox):
                continue
            c = sa.common(sb)
            for cs in c.Solids:
                v = cs.Volume
                if v <= 1e-4:
                    continue
                vol += v
                p = cs.CenterOfMass
                if cs.isInside(p, 1e-6, False):
                    d = 2 * Part.makeCompound(cs.Faces).distToShape(Part.Vertex(p))[0]
                else:
                    bb = cs.BoundBox
                    d = min(bb.XLength, bb.YLength, bb.ZLength)
                depth = max(depth, d)
    return vol, depth


def gap(a, b):
    """Smallest distance between two shapes (0 when touching or overlapping)."""
    return min(sa.distToShape(sb)[0] for sa in solids_of(a) for sb in solids_of(b))


def superellipse(cx, cy, cz, a, b, n=2.0, k=48):
    """Exact conic loft section (circle or ellipse) for reliable OCCT HLR visibility."""
    if abs(a - b) < 1e-6:
        return Part.Wire(Part.makeCircle(a, V((cx, cy, cz))))
    if a > b:
        return Part.Wire(Part.Ellipse(V((cx, cy, cz)), a, b).toShape())
    e = Part.Ellipse(V((cx, cy, cz)), b, a).toShape()
    e.rotate(V((cx, cy, cz)), V((0, 0, 1)), 90)
    return Part.Wire(e)


def hexagon(af, h, z0):
    r = af / math.sqrt(3)
    pts = [V((r * math.cos(math.pi / 3 * i + math.pi / 6), r * math.sin(math.pi / 3 * i + math.pi / 6), z0)) for i in range(6)]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V((0, 0, h)))


def bolt(p):
    """ISO 4762 socket-head cap screw built along +z: head z 0..hk with hex socket, shank z -L..0."""
    d, L, hr, hk = p['d'], p['L'], p['hr'], p['hk']
    head = Part.makeCylinder(hr, hk, V((0, 0, 0)))
    head = head.cut(hexagon(p.get('s', d * 0.75), hk * 0.6, hk * 0.45))
    shank = Part.makeCylinder(d / 2, L, V((0, 0, -L)))
    return head.fuse(shank)


def screw(p):
    """Plain wood screw along +z: pan head above z = 0, smooth shank and conical tip to z = -L."""
    d, L = p['d'], p['L']
    hr, hh = 4.95, 3.4
    base = Part.makeCylinder(hr, 1.2, V((0, 0, 0)))
    R = (hr ** 2 + (hh - 1.2) ** 2) / (2 * (hh - 1.2))
    dome = Part.makeSphere(R, V((0, 0, hh - R))).common(Part.makeCylinder(hr, hh - 1.2, V((0, 0, 1.2))))
    tip = 5.0
    shank = Part.makeCylinder(d / 2, L - tip, V((0, 0, -L + tip)))
    point = Part.makeCone(d / 2, 0.3, tip, V((0, 0, -L + tip)), V((0, 0, -1)))
    return Part.makeCompound([base.fuse(dome), shank, point])


def nut(p):
    """ISO 4032 hex nut along +z from z = 0, both faces chamfered, with bore."""
    af, h, d = p['af'], p['h'], p['d']
    rc = af / math.sqrt(3)
    body = hexagon(af, h, 0.0)
    c = Part.makeCylinder(rc, h)
    c = c.makeChamfer(min(0.45 * h, rc - 0.47 * af), [e for e in c.Edges if e.Curve.__class__.__name__ == 'Circle'])
    return body.common(c).cut(Part.makeCylinder(d / 2 * 0.85, h + 2, V((0, 0, -1))))


def plug(p):
    """Plain wall plug along +z: collar at z 0..0.8, body z -L..0, bore, and expansion slot."""
    d, L = p['d'], p['L']
    collar = Part.makeCylinder(d / 2 + 0.8, 0.8, V((0, 0, 0)))
    body = Part.makeCylinder(d / 2, L, V((0, 0, -L)))
    shape = body.fuse(collar).cut(Part.makeCylinder(2.1, L + 2, V((0, 0, -L - 0.5))))
    return shape.cut(Part.makeBox(4, 1.0, 16, V((1.2, -0.5, -L + 6))))


def solid(p):
    s = prim(p)
    for c in p.get('cut', []):
        s = s.cut(prim(dict(c, kind=c.get('kind', 'box'))))
    if 'clip' in p:
        s = s.common(prim(dict(p['clip'], kind='box')))
    if 'rot' in p:
        s = s.transformed(matrix(p['rot']), copy=True)
    if 'move' in p:
        s.translate(App.Vector(*p['move']))
    if 'bed' in p:                                   # stand on print bed, centred at (x, y)
        bb = s.BoundBox
        s.translate(App.Vector(p['bed'][0] - bb.Center.x, p['bed'][1] - bb.Center.y, -bb.ZMin))
    return s


def poly(edge, defl):
    pts = edge.discretize(Deflection=defl)
    return [round(c, 4) for v in pts for c in (v.x, v.y)]


def tess(shape, tol):
    pts, tris = shape.tessellate(tol)
    return [round(c, 4) for v in pts for c in (v.x, v.y, v.z)], [i for t in tris for i in t]


only = [x for x in os.environ.get('DOWELS_ONLY', '').split(',') if x]
OUT_DIR = os.environ.get('DOWELS_OUT_DIR')
if OUT_DIR:
    out = {}
else:
    out = json.load(open(os.environ['DOWELS_OUT'])) if only and os.path.exists(os.environ['DOWELS_OUT']) else {}
t_all = time.time()
for sname, scene in SPEC['scenes'].items():
    if only and sname not in only:
        continue
    t0 = time.time()
    persp = scene.get('persp')
    if persp:
        E, T, f = persp['eye'], persp['target'], persp['f']
        r, u, e = camera([E[i] - T[i] for i in range(3)])
        ME = [sum(row[i] * E[i] for i in range(3)) for row in (r, u, e)]
        cam = matrix([r, u, e], move=(-ME[0], -ME[1], -ME[2] + f))
    else:
        f = None
        r, u, e = camera(scene['camera'])
        cam = matrix([r, u, e])
    defl = scene.get('deflection', 0.05)
    tol = scene.get('tess', 0.1)
    so = {'camera': [r, u, e], 'eye': persp['eye'] if persp else None, 'f': f, 'layers': {}, 'slices': {}}
    if OUT_DIR:
        import gc, shutil
        sdir = os.path.join(OUT_DIR, sname)
        shutil.rmtree(sdir, ignore_errors=True)
        os.makedirs(os.path.join(sdir, 'layers'))
    else:
        out[sname] = so
    for lname, layer in scene.get('layers', {}).items():
        items = [(p, True) for p in layer['own']] + [(p, False) for p in layer.get('ctx', [])]
        placed = []
        near = persp.get('near') if persp else None
        for p, o in items:
            sh = solid(p)
            if not sh.Faces:
                continue
            sh = sh.transformed(cam, copy=True)
            if near and sh.BoundBox.ZMax > f - near:
                sh = sh.common(Part.makeBox(4e6, 4e6, 4e6, V((-2e6, -2e6, f - near - 4e6))))
                if not sh.Faces:
                    continue
            placed.append((sh, p, o))
        comp = Part.makeCompound([s for s, _, _ in placed])
        edges = {}
        if persp:
            a = Part.HLRBRep.Algo()
            a.add(comp)
            a.setProjector(Origin=App.Vector(0, 0, 0), ZDir=App.Vector(0, 0, 1), XDir=App.Vector(1, 0, 0), focus=float(f))
            a.update()
            a.hide()
            h = Part.HLRBRep.HLRToShape(a)
            for kind, c in [('sharp', h.vCompound()), ('smooth', h.Rg1LineVCompound()), ('outline', h.outLineVCompound())]:
                edges[kind] = [poly(ed, defl) for ed in c.Edges] if c is not None and not c.isNull() else []
        else:
            res = TechDraw.projectEx(comp, App.Vector(0, 0, 1))
            for idx, kind in [(0, 'sharp'), (1, 'smooth'), (3, 'outline')]:
                edges[kind] = [poly(ed, defl) for ed in res[idx].Edges]
        parts = []
        for s, p, is_own in placed:
            v, tri = tess(s, p.get('tess', tol))
            parts.append({'id': p.get('id', ''), 'grp': p.get('grp', ''), 'mat': p.get('mat', 'print'), 'own': is_own, 'v': v, 'f': tri})
        bb = comp.BoundBox
        so['layers'][lname] = {'edges': edges, 'parts': parts, 'persp': f,
                               'bbox': [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax]}
        if OUT_DIR:
            with open(os.path.join(sdir, 'layers', lname + '.json'), 'w') as fh:
                json.dump(so['layers'].pop(lname), fh, separators=(',', ':'))
            placed = comp = edges = parts = a = h = res = None
            gc.collect()
    for lname, sl in scene.get('slices', {}).items():
        s = solid(sl['part'])
        bb = s.BoundBox
        rings = []
        z = bb.ZMin + sl['step'] / 2
        while z < bb.ZMax:
            for w in s.slice(App.Vector(0, 0, 1), z):
                pts = w.discretize(Deflection=sl.get('deflection', defl))
                rings.append([round(z - bb.ZMin, 3)] + [round(c, 4) for q in pts for c in (
                    r[0] * q.x + r[1] * q.y + r[2] * q.z, u[0] * q.x + u[1] * q.y + u[2] * q.z,
                    e[0] * q.x + e[1] * q.y + e[2] * q.z)])
            z += sl['step']
        so['slices'][lname] = rings
    if OUT_DIR:
        with open(os.path.join(sdir, 'scene.json'), 'w') as fh:
            json.dump({k: v for k, v in so.items() if k != 'layers'}, fh, separators=(',', ':'))
    print(f'{sname}: {time.time() - t0:.2f} s', flush=True)

if not OUT_DIR:
    json.dump(out, open(os.environ['DOWELS_OUT'], 'w'), separators=(',', ':'))
print(f'extract total {time.time() - t_all:.2f} s', flush=True)

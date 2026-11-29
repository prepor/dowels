"""FreeCAD side of the drawing pipeline: real STEP parts -> exact hidden-line projection.

Run headless with FreeCAD's own interpreter (never a project script, never writes into the project):
    DOWELS_SPEC=spec.json DOWELS_OUT=raw.json freecadcmd fc_extract.py
    DOWELS_SPEC=spec.json DOWELS_OUT_DIR=raw/ freecadcmd fc_extract.py     (a scene a folder: raw/<scene>/scene.json,
        raw/<scene>/layers/<layer>.json; each layer written as soon as it is extracted and then let go, so only one
        is ever held: the whole hero in one file took gigabytes here and in build.py, which reads it the same way)

For every layer of every scene it writes, in camera coordinates (x right, y up, z toward the viewer, mm):
  - visible edges from OpenCascade HLR (TechDraw.projectEx): sharp, smooth (tangent) and outline (silhouette);
  - a tessellation of each part, so the Python side can build a depth / normal buffer for tone and ownership;
  - optional slices: horizontal layer contours (print scene) and plan sections (dovetail detail).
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
    r = [-e[1], e[0], 0.0]                       # cross((0,0,1), e): horizontal, so plumb lines stay vertical
    n = math.sqrt(sum(c * c for c in r))
    r = [c / n for c in r]
    u = [e[1] * r[2] - e[2] * r[1], e[2] * r[0] - e[0] * r[2], e[0] * r[1] - e[1] * r[0]]
    return r, u, e


def matrix(rows, move=(0, 0, 0)):
    m = App.Matrix(rows[0][0], rows[0][1], rows[0][2], move[0],
                   rows[1][0], rows[1][1], rows[1][2], move[1],
                   rows[2][0], rows[2][1], rows[2][2], move[2],
                   0, 0, 0, 1)
    return m


def V(t):
    return App.Vector(*t)


def fcobj(path, name):
    key = (path, name)
    if key not in cache:
        doc = App.openDocument(os.path.join(ROOT, path), hidden=True)     # read only: never saved
        cache[key] = doc.getObject(name).Shape.copy()
        App.closeDocument(doc.Name)
    return cache[key]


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
    if kind == 'fcobj':
        return fcobj(p['file'], p['obj']).copy()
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
    if kind == 'screw':
        return screw(p)
    if kind == 'nut':
        return nut(p)
    if kind == 'plug':
        return plug(p)
    raise ValueError(kind)


def racket(p):
    """A racket from its plane outline (scenes.racket_geom): the frame (outer outline minus the string bed and, on a
    tennis racket, the open throat) extruded to the beam depth, the shaft, an octagonal tapered grip and a butt cap.
    Plane coordinates (u, s): u -> world x, s -> world z; the frame's mid-plane is at world y = p['y']."""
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
    """A baseball cap in its own frame (crown up +z, peak to +y): a 2.2 mm crown shell (half an ellipsoid), the opening
    at the back above the strap, a peak (a flat crescent curving down a little) and the button on top."""
    import math
    a, b, c, t = p['a'], p['b'], p['c'], 2.2

    def dome(ra, rb, rc):
        # a hemisphere (ra = rb = rc): OpenCascade's hidden-line pass does not let a lofted or revolved-ellipse crown
        # hide what is behind it, a sphere it does
        return Part.makeSphere(ra).common(Part.makeBox(4 * ra, 4 * ra, 2 * ra, V((-2 * ra, -2 * ra, 0))))
    shell = dome(a, b, c).cut(dome(a - t, b - t, c - t))
    opening = Part.makeCylinder(46.0, 60.0, V((0, -b - 20, 0)), V((0, 1, 0))).common(
        Part.makeBox(100, 60, 60, V((-50, -b - 20, 7.0))))             # above the 7 mm strap (snapback-size)
    shell = shell.cut(opening)
    def ell_face(ra, rb):
        e = Part.Ellipse(V((0, 0, 0)), max(ra, rb), min(ra, rb)).toShape()
        if rb > ra:
            e.rotate(V((0, 0, 0)), V((0, 0, 1)), 90)
        return Part.Face(Part.Wire(e))
    # the peak: a crescent between the crown's front rim and a longer ellipse, in front of the crown only
    crescent = ell_face(a * 0.97, b + 70.0).cut(ell_face(a - 0.5, b - 0.5)).common(
        Part.Face(Part.makePolygon([V((-2 * a, 0.25 * b, 0)), V((2 * a, 0.25 * b, 0)), V((2 * a, 3 * b, 0)),
                                    V((-2 * a, 3 * b, 0)), V((-2 * a, 0.25 * b, 0))])))
    peak = crescent.extrude(V((0, 0, 3.0)))
    peak.rotate(V((0, b * 0.9, 0)), V((1, 0, 0)), 3.0)                    # nearly flat (hung, it clears rod 5)
    button = Part.makeSphere(6.0, V((0, 0, c + 1.0)))                       # the button on top of the crown
    pieces = []
    for piece in (shell, peak, button):
        for so in (piece.Solids or [piece]):
            so = so.copy()
            if so.Volume < 0:                                    # a clockwise outline extrudes inside out
                so.reverse()
            pieces.append(so)
    # ONE solid: booleans against a compound of overlapping solids (the peak and the button overlap the crown) came
    # back empty, so the settle tilted the cap into rods 4 and 5 and the wall, and the check saw nothing
    cap = pieces[0].fuse(pieces[1:]).removeSplitter()
    if len(cap.Solids) == 1 and cap.isValid():
        return cap.Solids[0]
    raise ValueError(f'bcap: fused cap is not one valid solid ({len(cap.Solids)} solids, valid {cap.isValid()})')


def solids_of(shape):
    """the solids of a shape (a compound of overlapping solids must never go into a boolean as one piece)"""
    return list(shape.Solids) if shape.Solids else [shape]


def contact(a, b, margin=0.5):
    """penetration between two shapes, solid by solid: (common volume mm^3, depth mm). The depth of each common solid is
    twice the distance from its centre of mass to its own surface (a lens of height d gives d), or, if the centre
    lies outside it (a curved sliver), its smallest bounding-box extent."""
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
    """the smallest distance between two shapes (0 when they touch or overlap)"""
    return min(sa.distToShape(sb)[0] for sa in solids_of(a) for sb in solids_of(b))


def superellipse(cx, cy, cz, a, b, n=2.0, k=48):
    """A loft section. Exact conics only: interpolated B-spline sections made OpenCascade's hidden-line pass hide
    whole rods behind the coat, so every section is a true ellipse (or circle)."""
    import math
    if abs(a - b) < 1e-6:
        return Part.Wire(Part.makeCircle(a, V((cx, cy, cz))))
    if a > b:
        return Part.Wire(Part.Ellipse(V((cx, cy, cz)), a, b).toShape())
    e = Part.Ellipse(V((cx, cy, cz)), b, a).toShape()
    e.rotate(V((cx, cy, cz)), V((0, 0, 1)), 90)
    return Part.Wire(e)


def thread(r_root, r_crest, pitch, length, z0):
    """A real helical thread: a trapezoid swept along a helix (built along +z from z0)."""
    helix = Part.makeHelix(pitch, length, r_root)
    h = pitch
    prof = Part.makePolygon([V((r_root - 0.05, 0, -0.42 * h)), V((r_crest, 0, -0.07 * h)), V((r_crest, 0, 0.07 * h)),
                             V((r_root - 0.05, 0, 0.42 * h)), V((r_root - 0.05, 0, -0.42 * h))])
    t = Part.Wire(helix).makePipeShell([prof], True, True)
    t.translate(V((0, 0, z0)))
    return t


def star(r0, amp, lobes, depth, z_top, k=96):
    import math
    pts = [V((math.cos(2 * math.pi * i / k) * (r0 + amp * math.cos(lobes * 2 * math.pi * i / k)),
              math.sin(2 * math.pi * i / k) * (r0 + amp * math.cos(lobes * 2 * math.pi * i / k)), z_top)) for i in range(k)]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V((0, 0, -depth)))


def hexagon(af, h, z0):
    import math
    r = af / math.sqrt(3)
    pts = [V((r * math.cos(math.pi / 3 * i + math.pi / 6), r * math.sin(math.pi / 3 * i + math.pi / 6), z0)) for i in range(6)]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V((0, 0, h)))


def screw(p):
    """A plain wood screw built along +z: a low dome pan head above z = 0, a smooth shank and a pointed tip down to
    z = -L. No drive, no modelled thread: the drawing adds a few light thread strokes."""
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
    """ISO 4032 hex nut built along +z from z = 0, both faces chamfered (30 deg look), with its bore."""
    import math
    af, h, d = p['af'], p['h'], p['d']
    rc = af / math.sqrt(3)
    body = hexagon(af, h, 0.0)
    c = Part.makeCylinder(rc, h)
    c = c.makeChamfer(min(0.45 * h, rc - 0.47 * af), [e for e in c.Edges if e.Curve.__class__.__name__ == 'Circle'])
    return body.common(c).cut(Part.makeCylinder(d / 2 * 0.85, h + 2, V((0, 0, -1))))


def plug(p):
    """A plain wall plug built along +z: a collar at z 0 .. 0.8 (outside the wall), the body z -L .. 0, its bore and
    one expansion slot (at +x, seen through the bore when the plug is cut in half with the wall)."""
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
    if 'wclip' in p:                                 # a world-space window (the close-up views): keep what is inside
        lo, hi = p['wclip']
        s = s.common(Part.makeBox(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], V(lo)))
    if 'bed' in p:                                   # stand it on the print bed, centred at (x, y)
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
    so = {'camera': [r, u, e], 'eye': persp['eye'] if persp else None, 'f': f, 'layers': {}, 'slices': {}, 'sections': {}}
    if OUT_DIR:
        import gc, shutil
        sdir = os.path.join(OUT_DIR, sname)
        shutil.rmtree(sdir, ignore_errors=True)          # (no layer left over from an earlier spec)
        os.makedirs(os.path.join(sdir, 'layers'))
    else:
        out[sname] = so
    for lname, layer in scene.get('layers', {}).items():
        items = [(p, True) for p in layer['own']] + [(p, False) for p in layer.get('ctx', [])]
        # a 'mesh' part (the simulated coat) is not a CAD solid: it stays out of the hidden-line pass; the drawing
        # takes its tessellation for the raster (tone, occlusion of the CAD lines behind it) and draws its own lines
        cad = [(p, o) for p, o in items if p.get('kind') != 'mesh']
        meshes = [(p, o) for p, o in items if p.get('kind') == 'mesh']
        placed = []
        near = persp.get('near') if persp else None
        for p, o in cad:
            sh = solid(p)
            if not sh.Faces:                          # clipped away by its window
                continue
            sh = sh.transformed(cam, copy=True)
            if near and sh.BoundBox.ZMax > f - near:
                # opt-in near plane: in camera space the eye is at z = f, the view looks toward -z. Whatever lies closer
                # than `near` to the eye (or behind it) is cut away: geometry behind the eye projects to garbage, which
                # left a hole in the wall beside the door (hero variant v1)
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
            v, tri = tess(s, p.get("tess", tol))
            parts.append({'id': p.get('id', ''), 'grp': p.get('grp', ''), "mat": p.get("mat", "print"), "own": is_own, "v": v, "f": tri})
        import Mesh
        for p, is_own in meshes:
            m = Mesh.Mesh(os.path.join(ROOT, p['file']))
            if any(p.get('move', (0, 0, 0))):
                m.translate(*p['move'])
            m.transform(cam)
            pts, facets = m.Topology
            parts.append({'id': p.get('id', ''), 'grp': p.get('grp', ''), 'mat': p.get('mat', 'fabric'), 'own': is_own,
                          'mesh': True, 'v': [round(c, 4) for q in pts for c in (q.x, q.y, q.z)],
                          'f': [i for t in facets for i in t]})
        bb = comp.BoundBox
        so['layers'][lname] = {'edges': edges, 'parts': parts, 'persp': f,
                               'bbox': [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax]}
        if OUT_DIR:                                  # written, then let go: the shapes, the hidden-line pass, the data
            with open(os.path.join(sdir, 'layers', lname + '.json'), 'w') as fh:
                json.dump(so['layers'].pop(lname), fh, separators=(',', ':'))
            placed = comp = edges = parts = a = h = res = None
            gc.collect()
    for lname, sl in scene.get('slices', {}).items():
        # horizontal layer contours in the part's own (print) frame, then into camera space with depth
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
    for lname, sec in scene.get('sections', {}).items():
        # a plan section at height z: 2D wires (x, y) per part, in the part's own frame (no camera)
        parts = []
        for p in sec['parts']:
            s = solid(p)
            wires = []
            for w in s.slice(App.Vector(0, 0, 1), sec['z']):
                pts = w.discretize(Deflection=sec.get('deflection', 0.02))
                wires.append([round(c, 4) for q in pts for c in (q.x, q.y)])
            parts.append({'id': p.get('id', ''), 'mat': p.get('mat', 'print'), 'wires': wires})
        so['sections'][lname] = parts
    if OUT_DIR:
        with open(os.path.join(sdir, 'scene.json'), 'w') as fh:
            json.dump({k: v for k, v in so.items() if k != 'layers'}, fh, separators=(',', ':'))
    print(f'{sname}: {time.time() - t0:.2f} s', flush=True)

if not OUT_DIR:
    json.dump(out, open(os.environ['DOWELS_OUT'], 'w'), separators=(',', ':'))
print(f'extract total {time.time() - t_all:.2f} s', flush=True)

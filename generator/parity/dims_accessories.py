"""Functional probes, shared by the FreeCAD and replicad sides of the existing parity harness."""
from probes import Part, V, cylinders, intervals, ray, width
from dims_hook_clamp import tongue


def interface(s, d):
    clip = Part.makeBox(24, 13.25, 45, V(-12, 10, -15))
    m = tongue(s.common(clip), d)
    m['plate_width'] = width(s, (-20, 25, 10), (20, 25, 10))
    m['plate_thickness'] = width(s, (10, 20, 10), (10, 32, 10))
    m['plate_top_radius'] = [r for r, x, y, z in cylinders(s, (0, 1, 0)) if abs(r - 23) < .01]
    return m


def hook(s, d):
    m = interface(s, d)
    m['reach'] = s.optimalBoundingBox(False, False).YMax - 27.3
    m['bed_z'] = s.BoundBox.ZMin
    return m


def ring_holder(s, d):
    m = interface(s, d)
    m['bore_d'] = 2 * ray(s, (0, 80.5, 4.5), (1, 0, 0))
    # R3.2 convex throat: its leftmost point is the physical 27.1 mm constriction.
    throats = [(r, x, y) for r, x, y, z in cylinders(s, (0, 0, 1)) if abs(r - 3.2) < .01 and y > 80.5]
    m['throat'] = 2 * min(abs(x) - r for r, x, y in throats)
    m['ring_height'] = width(s, (18, 80.5, -20), (18, 80.5, 30))
    m['top_round'] = sorted({round(f.Surface.MinorRadius, 6) for f in s.Faces
                             if isinstance(f.Surface, Part.Toroid) and abs(f.Surface.MinorRadius - .6) < .01})
    return m


def u_holder(s, d):
    m = interface(s, d)
    m['pocket_w'] = ray(s, (0, 100, -5), (1, 0, 0), 60) + ray(s, (0, 100, -5), (-1, 0, 0), 60)
    m['pocket_d'] = ray(s, (28, 80, -5), (0, 1, 0), 100) + ray(s, (28, 80, -5), (0, -1, 0), 100)
    m['opening'] = 2 * ray(s, (0, 147.25, -5), (1, 0, 0), 60)
    m['shells'] = len(s.Shells)
    m['cavity_volumes'] = sorted(Part.makeSolid(sh).Volume for sh in s.Shells[1:])
    m['rim_radii'] = sorted({r for r, x, y, z in cylinders(s, (1, 0, 0)) if r < 4})
    return m


def coupon(s, d):
    # Per-specimen bounds plus mid-height horizontal sections detect shifts and altered mating surfaces.
    m = []
    for a in sorted(s.Solids, key=lambda a: (round(a.CenterOfMass.x, 3), round(a.CenterOfMass.y, 3))):
        b = a.optimalBoundingBox(False, False)
        m.append(dict(bounds=[b.XMin,b.XMax,b.YMin,b.YMax,b.ZMin,b.ZMax],
                      section=intervals(a, (b.XMin-1,(b.YMin+b.YMax)/2,(b.ZMin+b.ZMax)/2),
                                        (b.XMax+1,(b.YMin+b.YMax)/2,(b.ZMin+b.ZMax)/2))))
    return {'specimens': m}


DIMS = {c: hook for c in ('hook-j','hook-j-deep','hook-horn-35','hook-horn-45','hook-soft-35','hook-soft-45','hook-soft-55')}
DIMS.update({'ring-holder':ring_holder, 'u-holder':u_holder, 'fit-coupon':coupon,'fit-coupon-2':coupon,'ring-coupon':coupon})
BASE = [('flank_gap_at_21.8',-.05),('flank_gap_at_24.8',-.05),('flank_gap_at_27.8',-.05),
        ('m3_bore_r',1.65),('plate_width',22),('plate_thickness',4),('m3_nut_slot_z[0]',-11),('m3_nut_slot_z[1]',-8.2)]
EXPECT = {c:list(BASE) for c in DIMS if 'coupon' not in c}
EXPECT['ring-holder'] += [('bore_d',33.4),('throat',27.1)]
EXPECT['u-holder'] += [('pocket_w',70),('pocket_d',100),('opening',40),('shells',3)]

# The accessories' contract in the shared harness (parity/brep.py), its fast swept path:
# swept parts compare volume (0.1 %), every functional dimension and design value, but no XOR (spline solids: the
# B-rep Hausdorff in mesh.py bounds them; --full adds the XOR). The historical ring coupon's rings meet their
# FreeCAD splines exactly, where plain cuts fail: a per-specimen fuzzy XOR (1e-4 mm, 100 x below the dimension limit)
# gated at the prismatic 0.001 mm³, each specimen in its own process.
SWEPT_XOR = False
FUZZY_XOR = {'ring-coupon': 1e-4}


def _spline_extrusion():
    """A small genuine spline solid (a Bezier side, 2 mm thick): the swept path's controls run on it, not on a Horn."""
    from probes import Part, V
    curve = Part.BezierCurve()
    curve.setPoles([V(0, 0, 0), V(1, -.3, 0), V(3, .5, 0), V(4, 0, 0)])
    edges = [curve.toShape(), Part.makeLine(V(4, 0, 0), V(4, 3, 0)), Part.makeLine(V(4, 3, 0), V(0, 3, 0)),
             Part.makeLine(V(0, 3, 0), V(0, 0, 0))]
    s = Part.Face(Part.Wire(edges)).extrude(V(0, 0, 2))
    assert s.isValid() and len(s.Solids) == 1
    return s


def _swept_controls(H):
    """The swept parts' contract exactly as parity/brep.py runs it for this family (H.compare_part, kind 'swept', no XOR,
    the shells counted): a 0.02 shift must breach the dimensions and an independent design value, a 1 % scale the
    volume ('xor: volume differs'), an extra solid the solid count, a shared drift of both models the design value."""
    from probes import Part, V
    s = _spline_extrusion()
    shifted = s.copy(); shifted.translate(V(.02, 0, 0))
    scaled = s.copy(); scaled.scale(1.01)
    extra = Part.makeCompound([s, Part.makeBox(1, 1, 1, V(200, 0, 0))])
    probe = lambda q, d: {'min_x': q.optimalBoundingBox(False, False).XMin}  # noqa: E731
    design = [('min_x', probe(s, {})['min_x'])]
    rows = {}
    for name, a, b, required in [('shift', s, shifted, {'dims', 'expect'}), ('volume', s, scaled, {'xor'}),
                                 ('extra solid', s, extra, {'solid'}), ('shared drift', shifted, shifted, {'expect'})]:
        _, bad = H.compare_part('swept', a, b, probe, {}, design, solids=1, xor=False, shells=1)
        kinds = {x.split(':')[0] for x in bad}
        rows[f'swept path: {name}'] = dict(required=sorted(required), breach_kinds=sorted(kinds),
                                           failed_as_required=required <= kinds, breaches=bad[:6])
    return rows


def _fuzzy_controls(H, build, out_dir):
    """The ring coupon's per-specimen fuzzy XOR exactly as parity/brep.py runs it (H.slab_xor on a ['specimen', i,
    tolerance] slab, and H.compare_part's fuzzy gate): a 1 mm mid-height slice of the replicad coupon's smallest ring
    (its real spline walls) moved 0.005 mm must lose a small sliver BOTH ways (0.001 mm³ .. 2 % of the slice, within
    0.001 of each other: a cut returning the whole solid, or nothing, fails), and the gate must breach its XOR."""
    from probes import Part, V
    ring = min(Part.read(str(out_dir.parent / build['parts']['ring-coupon']['step'])).Solids, key=lambda s: s.Volume)
    b = ring.BoundBox
    small = ring.common(Part.makeBox(b.XLength + 2, b.YLength + 2, 1, V(b.XMin - 1, b.YMin - 1, 3)))
    shifted = small.copy(); shifted.translate(V(.005, 0, 0))
    tol = FUZZY_XOR['ring-coupon']
    cuts = H.slab_xor(small, shifted, ['specimen', 0, tol])
    bounded = all(.001 < v < .02 * small.Volume for v in cuts) and abs(cuts[0] - cuts[1]) < .001
    _, bad = H.compare_part('swept', small, shifted, lambda q, d: {}, {}, [], solids=1, xor=True, fuzzy=tol, shells=1)
    gated = any(x.startswith('xor:') for x in bad)
    return {'fuzzy XOR: a ring slice moved 0.005 mm loses a bounded sliver both ways (slab_xor)':
            dict(required=['bounded'], breach_kinds=['bounded'] if bounded else [], failed_as_required=bounded,
                 breaches=[f'cuts {cuts[0]:.6f} / {cuts[1]:.6f} mm³ of a {small.Volume:.3f} mm³ slice']),
            'fuzzy XOR: the same moved slice breaches the per-specimen gate (compare_part, fuzzy)':
            dict(required=['xor'], breach_kinds=sorted({x.split(':')[0] for x in bad}), failed_as_required=gated, breaches=bad[:4])}


def _swept_paths(build, out_dir):
    import brep as H
    return _swept_controls(H)


def _fuzzy_bounded(build, out_dir):
    import brep as H
    return _fuzzy_controls(H, build, out_dir)


def _controls_notice_a_broken_harness(build, out_dir):
    """The controls above must test the production code, not a copy of it (they once called an
    old comparator, and the production entrypoints could be broken unnoticed). Each production entrypoint is broken in
    turn so it finds nothing (compare_part: no breaches; slab_xor: no XOR), the controls rerun, and every control that
    goes through it must stop failing as required: a control the break can't reach tests something else."""
    import brep as H
    real_compare, real_slab = H.compare_part, H.slab_xor
    out = {}
    try:
        H.compare_part = lambda *a, **k: (real_compare(*a, **k)[0], [])
        swept = _swept_controls(H)
        H.compare_part = real_compare
        H.slab_xor = lambda fc, rc, slab: (0.0, 0.0)
        fuzzy = _fuzzy_controls(H, build, out_dir)
    finally:
        H.compare_part, H.slab_xor = real_compare, real_slab
    for label, rows in (('compare_part finding nothing', swept), ('slab_xor finding no XOR', fuzzy)):
        unnoticed = [k for k, r in rows.items() if r['failed_as_required']]
        out[f'self-test: {label} is noticed by every control through it'] = dict(
            required=['noticed'], breach_kinds=[] if unnoticed else ['noticed'], failed_as_required=not unnoticed,
            breaches=[f'still passing with the break: {k}' for k in unnoticed] or [f'{len(rows)} controls failed with the break'])
    return out


NEGATIVES = {'swept-paths': _swept_paths, 'fuzzy-bounded': _fuzzy_bounded, 'harness-self-test': _controls_notice_a_broken_harness}

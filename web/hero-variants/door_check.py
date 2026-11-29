"""Door / room checks for hero variant v1, with the old (broken) v1 door as the negative that must fail.

    python door_check.py

What was broken: v1's camera stands obliquely, so the back wall, floor, ceiling and skirting ran behind the eye. In a
perspective drawing geometry behind the eye projects to garbage: the wall's face beside the door got no raster
pixels (a hole: the paper and the opening's reveal, seen from behind, showed through as a grey slab), and its
hidden-line edges leaked in as stray lines. Two checks:

  1. near plane (geometry, instant): in every perspective camera each room part either lies wholly in front of the
     eye (more than 150 mm along the view), or the camera clips at a near plane (fc_extract, opt-in 'near').
  2. closure (drawing): the room-only scene, extracted and rasterised as the hero is, leaves no empty pixel in the
     frame: walls, floor, ceiling and door close the picture.

Each runs on the new v1 (must pass) and on the old v1 (must fail). And, since v1's pump now hangs:

  3. the pump's gap reads (geometry, instant): from v1's eye at least GAP_PX drawing px of wall show between the
     skirting top and the hanging foot's front edge. Negative: the holder at z 375 (the foot 153 mm off the floor, but
     its edge in line with the skirting, so the pump read as standing).

v1b and v1b-tall (the rods as tall as the door) run the near-plane, pump-gap and closure checks too; their pump-gap
negative is the holder at the rule's minimum height (the foot 30 mm off the floor, below the skirting top).

Prints the time of every step.
"""
import json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent / 'pipeline'
sys.path.insert(0, str(PIPE))
sys.path.insert(0, str(HERE))
import scenes
import variants as V

NEAR = 150.0
FC = '/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd'
# the old v1, as it was drawn (revision of 31 Oct): camera, room, no near plane
OLD = dict(cam=dict(eye=(-900, 1700, 1100), target=(1100, 0, 1100), top=(760, 0, -350 + 2160), bottom=(200, 260, -350),
                    right=V.wall_box(), margin=0.05), room=dict(door=True, corner=None))


def step(msg, t):
    print(f'  [{time.time() - t:5.1f} s] {msg}', flush=True)


def corners(p):
    if p.get('kind') == 'box':
        (bx, by, bz), (sx, sy, sz) = p['base'], p['size']
        return [(bx + i * sx, by + j * sy, bz + k * sz) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    if p.get('kind') == 'cyl':
        (bx, by, bz), r, h = p['base'], p['r'], p['h']
        d = p.get('dir', (0, 0, 1))
        n = sum(c * c for c in d) ** 0.5
        top = tuple(b + h * c / n for b, c in zip((bx, by, bz), d))
        return [(c[0] + i * r, c[1] + j * r, c[2] + k * r) for c in ((bx, by, bz), top) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    return []


def near_plane(cam, room, clips, layout=None):
    """room parts that come closer than NEAR to the eye (or lie behind it) while the camera does not clip"""
    bad = []
    for p in V.room_parts(room, layout):
        ds = [V.proj(cam, c)[2] for c in corners(p)]
        if ds and min(ds) < NEAR and not clips:
            bad.append(f"{p['id']} ({min(ds):.0f} mm)")
    return bad


def closure(specs):
    """extract the room-only scenes and count raster pixels that show nothing, inside each frame"""
    t = time.time()
    build = Path(os.environ.get('DOWELS_CHECK_TMP', HERE / 'build'))   # its spec and extract (check.sh: the cache)
    build.mkdir(parents=True, exist_ok=True)
    spec = {'project': str(scenes.PROJECT), 'scenes': {}}
    for name, (cam, room, kind, near, *layout) in specs.items():
        P = dict(eye=list(cam['eye']), target=list(cam['target']), f=1000.0)
        if near:
            P['near'] = near
        spec['scenes'][name] = dict(persp=P, deflection=0.3, tess=0.4,
                                    layers={'room': {'own': V.room_parts(room, layout[0] if layout else None)}})
    (build / 'door_check_spec.json').write_text(json.dumps(spec))
    raw = build / 'door_check_raw.json'
    env = dict(os.environ, DOWELS_SPEC=str(build / 'door_check_spec.json'), DOWELS_OUT=str(raw))
    subprocess.run([FC, str(PIPE / 'fc_extract.py')], env=env, capture_output=True, check=True)
    step('closure: the room-only scenes extracted', t)
    t = time.time()
    import draw
    draw.SPLIT_PX = 400.0                      # as the variant drawings raster (no sampling gaps in big wall triangles)
    R = json.loads(raw.read_text())
    out = {}
    for name, (cam, room, kind, near, *_) in specs.items():
        s, x0, y1, W, H = V.frame(cam, kind)
        k = 0.5                                # half the drawing's size, one sample per pixel: a hole is far bigger
        view = draw.View(s * k, x0, y1, int(W * k), int(H * k))
        L = R[name]['layers']['room']
        f = L.get('persp')
        # a triangle with a corner at or behind the eye cannot be drawn: leave it out, and the picture keeps the hole
        # the real drawing gets (the hero's rasteriser draws such a triangle as garbage, slowly)
        parts, crossing = [], 0
        for p in L['parts']:
            v = draw.flat(p['v'], 3)
            tri = draw.np.asarray(p['f'], int).reshape(-1, 3)
            keep = (v[tri][:, :, 2] < f - 1.0).all(1)
            crossing += int((~keep).sum())
            parts.append(dict(p, f=tri[keep].ravel().tolist()))
        r = draw.Raster(parts, view, 1, persp=f)
        out[name] = (int((r.part < 0).sum()), crossing)
    raw.unlink()
    step('closure: rasterised', t)
    return out


if __name__ == '__main__':
    t0 = time.time()
    ok = True
    v1 = V.VARIANTS['v1']
    t = time.time()
    for kind in ('desktop', 'phone'):
        cam = v1[kind]
        bad = near_plane(cam, v1['room'], bool(cam.get('near')), v1.get('layout'))
        print(f'    near plane, new v1 {kind}: {"clipped at %g mm" % cam["near"] if cam.get("near") else "no clip"}; '
              f'parts closer than {NEAR:g} mm unclipped: {bad or "none"}', flush=True)
        ok &= not bad
    bad = near_plane(OLD['cam'], OLD['room'], False)
    print(f'    near plane, OLD v1 desktop (negative): parts closer than {NEAR:g} mm unclipped: {len(bad)} '
          f'({", ".join(bad[:5])}{" ..." if len(bad) > 5 else ""}) -> {"caught" if bad else "MISSED"}', flush=True)
    ok &= bool(bad)
    step('near-plane check', t)
    t = time.time()
    for kind in ('desktop', 'phone'):
        g = V.pump_gap_px(v1[kind], kind)
        print(f'    pump gap, new v1 {kind} (holder z {V.V1_PUMP_Z}): {g:.1f} px of wall under the foot (needs {V.GAP_PX:g})', flush=True)
        ok &= g >= V.GAP_PX
    g = V.pump_gap_px(v1['desktop'], 'desktop', zc=375)
    print(f'    pump gap, holder at z 375 (negative): {g:.1f} px -> {"caught" if g < V.GAP_PX else "MISSED"}', flush=True)
    ok &= g < V.GAP_PX
    step('pump-gap check', t)
    # v1b and v1b-tall: the same near-plane and pump-gap checks (their negative: the holder at the rule's minimum, the
    # foot 30 mm off the floor, below the skirting top)
    t = time.time()
    B = {f'{n} {k}': (n, k) for n in ('v1b', 'v1b-tall') for k in ('desktop', 'phone') if k in V.VARIANTS[n]}
    for label, (n, k) in B.items():
        v = V.VARIANTS[n]
        bad = near_plane(v[k], v['room'], bool(v[k].get('near')), v['layout'])
        with scenes.variant(**v['layout']):
            g = V.pump_gap_px(v[k], k, zc=V.V1B_PUMP_Z, F=V.V1B_F, fit=v[k]['fit'])
        print(f'    {label}: near plane, parts closer than {NEAR:g} mm unclipped: {bad or "none"}; pump gap (holder z '
              f'{V.V1B_PUMP_Z}): {g:.1f} px (needs {V.GAP_PX:g})', flush=True)
        ok &= not bad and g >= V.GAP_PX
    v = V.VARIANTS['v1b']
    zmin = round(V.V1B_F + 30 + scenes.PUMP_HEAD_UNDERSIDE - 23.1)
    with scenes.variant(**v['layout']):
        g = V.pump_gap_px(v['desktop'], 'desktop', zc=zmin, F=V.V1B_F, fit=v['desktop']['fit'])
    print(f'    pump gap, v1b holder at the rule\'s minimum z {zmin} (foot 30 mm off the floor; negative): {g:.1f} px -> '
          f'{"caught" if g < V.GAP_PX else "MISSED"}', flush=True)
    ok &= g < V.GAP_PX
    step('v1b: near-plane and pump-gap checks', t)
    specs = {'new_desktop': (v1['desktop'], v1['room'], 'desktop', v1['desktop'].get('near')),
             'new_phone': (v1['phone'], v1['room'], 'phone', v1['phone'].get('near')),
             'old_desktop': (OLD['cam'], OLD['room'], 'desktop', None)}
    for label, (n, k) in B.items():
        vb = V.VARIANTS[n]
        specs[label] = (vb[k], vb['room'], k, vb[k].get('near'), vb['layout'])
    holes = closure(specs)
    for k in ('new_desktop', 'new_phone'):
        print(f'    closure, new v1 {k[4:]}: empty pixels {holes[k][0]}, triangles crossing the eye {holes[k][1]}', flush=True)
    for label in B:
        print(f'    closure, {label}: empty pixels {holes[label][0]}, triangles crossing the eye {holes[label][1]}', flush=True)
        ok &= holes[label][0] == 0
    print(f'    closure, OLD v1 desktop (negative): empty pixels {holes["old_desktop"][0]}, triangles crossing the eye '
          f'{holes["old_desktop"][1]} -> {"caught" if holes["old_desktop"][0] else "MISSED"}', flush=True)
    ok &= holes['new_desktop'][0] == 0 and holes['new_phone'][0] == 0 and holes['old_desktop'][0] > 0
    print(f'door_check: {"OK" if ok else "FAIL"} ({time.time() - t0:.1f} s)')
    sys.exit(0 if ok else 1)

"""Pencil drawings of meshes (the generator kit picture's parts), in the site's hand: the site's own drawing code
(web/pipeline/draw.py: the splat z-buffer, the Lambert pencil tone, the hatch families, the hand wobble, the SVG path
writer and its stroke classes), fed with STL meshes instead of FreeCAD's hidden-line edges.

What is new here (draw.py has it only for cloth, in perspective): the lines of a CAD mesh seen orthographically. The
outline comes from the drawn region's contour; inside it, the visible creases (faces meeting at more than CREASE
degrees) and the silhouettes where a surface turns away.
Written for kit_drawings.py (2026-11-28); run with the site's venv (py.sh).
"""
import math, sys
from pathlib import Path
import numpy as np
from skimage import measure

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import draw                                                     # noqa: E402  (read-only use of the site's pipeline)

UP = np.array([0.0, 0.0, 1.0])


def camera(yaw, elev):
    """World (x along the wall, y out of it, z up) -> camera rows (x right, y up, z towards the eye). yaw turns the eye
    to the viewer's right around the vertical, elev lifts it; both in degrees. Orthographic."""
    a, e = math.radians(yaw), math.radians(elev)
    d = np.array([-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])
    cx = np.cross(UP, d); cx /= np.linalg.norm(cx)
    cy = np.cross(d, cx)
    return np.stack([cx, cy, d])


# the site's hatching for printed parts and the pine rod (web/pipeline/build.py families(), the entries used here)
def families(k=1.0):
    F = [dict(angle=58, spacing=3.6, thr=0.50, len=(10, 26), mats=['print'], cls='h'),
         dict(angle=-32, spacing=4.4, thr=0.73, len=(8, 18), mats=['print'], cls='hd'),
         dict(angle=90, spacing=2.4, thr=0.64, len=(16, 44), mats=['pine'], cls='hp', jit=0.2),
         dict(angle=90, spacing=8.0, thr=0.0, len=(24, 90), mats=['pine'], cls='hg', jit=0.15, gap=(6, 40)),
         dict(angle=58, spacing=3.4, thr=0.40, len=(8, 22), mats=['steel'], cls='h'),
         dict(angle=-32, spacing=4.0, thr=0.66, len=(6, 16), mats=['steel'], cls='hd')]
    for f in F:
        f['spacing'] *= k
        f['len'] = (f['len'][0] * k, f['len'][1] * k)
    return F


ROLE_W = {'heavy': 'w3', 'edge': 'w2', 'soft': 'w1', 'echo': 'e2'}


def cylinder(r, z0, z1, x=0.0, y=0.0, n=48):
    """A rod (pine dowel) as a closed mesh along z."""
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    ring = np.c_[x + r * np.cos(t), y + r * np.sin(t)]
    V = np.r_[np.c_[ring, np.full(n, z0)], np.c_[ring, np.full(n, z1)], [[x, y, z0], [x, y, z1]]]
    F = []
    for i in range(n):
        j = (i + 1) % n
        F += [[i, j, n + j], [i, n + j, n + i], [2 * n, j, i], [2 * n + 1, n + i, n + j]]
    return V, np.array(F)


def mesh_lines(V, F, P, R, view, pid, crease=38.0, soft=62.0, eps=None):
    """Visible creases and inner silhouettes of one mesh, as screen polylines with a role.
    P: camera coords of V; R: the raster of the whole drawing; pid: this mesh's index in it."""
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    nu = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    fid = np.tile(np.arange(len(F)), 3)
    e = np.sort(e, 1)
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, fid = e[o], fid[o]
    first = np.r_[True, (e[1:] != e[:-1]).any(1)]
    st = np.flatnonzero(first)
    cnt = np.diff(np.r_[st, len(e)])
    E = e[st]
    f0 = fid[st]
    f1 = np.where(cnt > 1, fid[np.minimum(st + 1, len(fid) - 1)], f0)
    cosang = (nu[f0] * nu[f1]).sum(1)
    sil = (cnt > 1) & ((nu[f0, 2] > 0) != (nu[f1, 2] > 0))
    hard = ((cnt > 1) & (cosang < math.cos(math.radians(crease)))) | (cnt == 1)
    sel = np.flatnonzero(sil | hard)
    if eps is None:
        eps = 0.25 + 2.2 / view.s
    S = view.px(P[:, :2])
    a, b = E[sel, 0], E[sel, 1]
    L = np.linalg.norm(S[b] - S[a], axis=1)
    k = np.maximum(2, (L / 0.6).astype(int) + 1)
    off = np.r_[0, np.cumsum(k)[:-1]]
    ei = np.repeat(np.arange(len(sel)), k)
    t = (np.arange(k.sum()) - off[ei]) / (k[ei] - 1)
    q = S[a[ei]] * (1 - t)[:, None] + S[b[ei]] * t[:, None]
    z = P[a[ei], 2] * (1 - t) + P[b[ei], 2] * t
    part, dq = R.lookup(q)
    vis = (z >= dq - eps) | (part < 0)
    cos_soft = math.cos(math.radians(soft))
    segs = []
    for j in range(len(sel)):
        v = vis[off[j]:off[j] + k[j]]
        if not v.any():
            continue
        i = sel[j]
        role = 'edge' if (sil[i] or cosang[i] < cos_soft) else 'soft'
        qq = q[off[j]:off[j] + k[j]]
        if v.all():
            segs.append((role, qq[[0, -1]]))
            continue
        idx = np.flatnonzero(np.diff(np.r_[0, v.astype(int), 0]))
        for s0, s1 in idx.reshape(-1, 2):
            if s1 - s0 >= 2:
                segs.append((role, qq[s0:s1]))
    out = []
    for role in ('edge', 'soft'):
        polys = [draw.simplify(p, 0.05) for r, p in segs if r == role]
        for p in draw.chain(polys, tol=0.12):
            p = draw.simplify(p, 0.25)
            if draw.length(p) < 2.2:
                continue
            out.append(dict(p=p, role=role, kind='sharp' if len(p) == 2 else 'mesh', part=pid))
    return out


def outline(R, ids, ss, min_len=6.0):
    """The heavy line: the edge of the region these meshes cover, against the paper."""
    mask = np.isin(R.part, ids).astype(float)
    out = []
    for c in measure.find_contours(np.pad(mask, 1), 0.5):
        c = (c[:, ::-1] - 1) / ss
        if draw.draw_len(c) < min_len:
            continue
        k = 3
        if len(c) > 2 * k:
            ker = np.ones(k) / k
            c = np.c_[np.convolve(np.r_[c[:k, 0][::-1], c[:, 0], c[-k:, 0][::-1]], ker, 'same')[k:-k],
                      np.convolve(np.r_[c[:k, 1][::-1], c[:, 1], c[-k:, 1][::-1]], ker, 'same')[k:-k]]
        out.append(dict(p=draw.simplify(c, 0.3), role='heavy', kind='mesh', part=-1))
    return out


def render(meshes, cam, s, pad=(8, 8, 8, 8), seed=1, bbox=None, hatch_k=1.0, ss=3, wob=0.3, outlines=None,
           crease=38.0, extra=None, under=None):
    """meshes: [dict(V, F, mat='print'|'pine'|'steel', group=name)] in world mm. Returns dict(view, svg body, P of
    the camera) for a standalone drawing. outlines: lists of groups each with its own heavy outline (default: one per
    group, so touching parts keep their own silhouettes)."""
    parts = []
    Ps = []
    for m in meshes:
        P = m['V'] @ cam.T
        Ps.append(P)
        parts.append(dict(v=P, f=m['F'], own=True, mat=m.get('mat', 'print'), grp=m.get('group', ''), id=m.get('group', '')))
    if bbox is None:
        allp = np.concatenate([P[:, :2] for P in Ps])
        bbox = (allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())
    view = draw.View.fit(bbox, s, pad)
    lay = draw.Layer(dict(parts=parts, edges={}), view, ss=ss, seed=seed)
    R = lay.R
    lines = []
    for i, (m, P) in enumerate(zip(meshes, Ps)):
        lines += mesh_lines(m['V'], m['F'], P, R, view, i, crease=m.get('crease', crease))
    groups = outlines or sorted({m.get('group', '') for m in meshes})
    for g in groups:
        gs = g if isinstance(g, (list, tuple)) else [g]
        ids = [i for i, m in enumerate(meshes) if m.get('group', '') in gs]
        lines += outline(R, ids, ss)
    tone, mats = lay.tone()
    hat = lay.hatch(tone, mats, families(hatch_k))
    fill = lay.fill()
    rng = np.random.default_rng(seed + 101)
    pl = draw.pencil_lines(lines, rng, wobble=wob, over=(0.6, 1.8), echo=0.25)
    body = [under(view, R)] if under else []
    if fill:
        body.append(f'<path class="fill" fill-rule="evenodd" d="{draw.d_of(fill, closed=True)}"/>')
    by = {}
    for p, cls, _ in hat:
        by.setdefault(cls, []).append(p)
    body.append('<g class="hx">' + ''.join(f'<path class="{c}" d="{draw.d_of(ps)}"/>' for c, ps in by.items()) + '</g>')
    lw = {}
    for l in sorted(pl, key=lambda l: {'heavy': 0, 'edge': 1, 'soft': 2, 'echo': 3}[l['role']]):
        lw.setdefault(ROLE_W[l['role']], []).append(l['p'])
    body.append('<g class="lx">' + ''.join(f'<path class="ln {w}" d="{draw.d_of(ps)}"/>' for w, ps in lw.items()) + '</g>')
    if extra:
        body.append(extra(view, R))
    return dict(view=view, body=''.join(body), R=R)


# the site's stroke styles (draw.STYLE), plus what these sheets add: dimension lines and small mono labels
STYLE = draw.STYLE + """
.dim{fill:none;stroke:#454545;stroke-width:.7}
.dimt{font:400 12px 'Geist Mono',ui-monospace,Menlo,monospace;fill:#454545}
.brk{fill:#f6f6f6;stroke:none}
.bed{fill:none;stroke:#2a2a2a;stroke-width:1}
.hwl{fill:none;stroke:#1d1d1d;stroke-width:1.05;stroke-linecap:round;stroke-linejoin:round}
.hwt{fill:none;stroke:#5c5c5c;stroke-width:.6;stroke-linecap:round}
"""


def svg(w, h, body, title, cls='kv'):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" class="{cls}" '
            f'role="img"><title>{title}</title><style>{STYLE}</style>{body}</svg>\n')

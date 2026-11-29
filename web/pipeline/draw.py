"""Python side of the drawing pipeline: HLR edges + tessellation -> graphite-pencil SVG layers.

Everything is deterministic (fixed seeds). Monochrome by construction: the SVG only carries classes, the page
(or the standalone style block) decides the greys.

A layer becomes:
  fill   paper-coloured shape of what this layer owns (so layers can be stacked and moved like cut-outs)
  hatch  tonal pencil hatching, chunked in reveal order
  lines  one <path> per chained stroke, weight by role: silhouette against paper (heavy), edges, tangent edges
"""
import math
import numpy as np
from skimage import measure
from shapely.geometry import LineString, Polygon

# material -> (base, gain, gamma) of pencil tone from the Lambert term
MAT_TONE = {'print': (0.12, 0.88, 1.2), 'stone': (0.05, 0.75, 1.6), 'pine': (0.0, 0.95, 1.8), 'board': (0.0, 0.5, 2.0),
            'steel': (0.02, 0.5, 1.8), 'plug': (0.0, 0.35, 1.8), 'wallsec': (0.55, 0.0, 1.0), 'obj': (0.08, 0.62, 1.4),
            'book': (0.12, 0.7, 1.3), 'fabric': (0.05, 0.55, 1.3), 'wool': (0.30, 0.62, 1.1), 'cloth': (0.10, 0.55, 1.3), 'felt': (0.22, 0.62, 1.1), 'plant': (0.35, 0.6, 1.0), 'metal': (0.2, 0.7, 1.2),
            'wall': (0.2, 0.0, 1.0), 'floor': (0.45, 0.0, 1.0), 'frame': (0.02, 0.4, 1.5)}
LIGHT = np.array([-0.42, 0.72, 0.55])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


# ----------------------------------------------------------------------------------------------- geometry
class View:
    """mm (camera x right, y up) -> SVG units (x right, y down)."""

    def __init__(self, s, x0, y1, w, h):
        self.s, self.x0, self.y1, self.w, self.h = s, x0, y1, w, h

    def px(self, xy):
        xy = np.asarray(xy, float)
        return np.c_[(xy[:, 0] - self.x0) * self.s, (self.y1 - xy[:, 1]) * self.s]

    @staticmethod
    def fit(bbox, s, pad):
        """bbox = (xmin, ymin, xmax, ymax) in camera mm; pad in SVG units (l, t, r, b)."""
        x0 = bbox[0] - pad[0] / s
        y1 = bbox[3] + pad[1] / s
        w = (bbox[2] - bbox[0]) * s + pad[0] + pad[2]
        h = (bbox[3] - bbox[1]) * s + pad[1] + pad[3]
        return View(s, x0, y1, math.ceil(w), math.ceil(h))


def flat(a, k):
    return np.asarray(a, float).reshape(-1, k)


# ----------------------------------------------------------------------------------------------- raster
# Opt-in (off for the page's own hero, so its drawings stay byte-identical): split every triangle whose screen edges
# are longer than SPLIT_PX raster pixels before splatting. A triangle's samples are capped at 6000 per edge, so a
# triangle wider than ~3300 px (a wall seen from close by) was sampled with gaps: empty pixels in the wall.
SPLIT_PX = None
BUDGET = 4_000_000                  # raster samples splatted at once (a run's arrays: about 0.7 GB)


def split_big(A, AB, AC, normals, part_of_tri, limit, W, H, rounds=16):
    """midpoint-split screen-space triangles (x, y, depth key: all affine on screen) until every edge is <= limit px;
    pieces wholly off the canvas are dropped on the way"""
    B, C = A + AB, A + AC
    for _ in range(rounds):
        e = np.maximum(np.linalg.norm(B[:, :2] - A[:, :2], axis=1),
                       np.maximum(np.linalg.norm(C[:, :2] - B[:, :2], axis=1), np.linalg.norm(A[:, :2] - C[:, :2], axis=1)))
        lo = np.minimum(A[:, :2], np.minimum(B[:, :2], C[:, :2]))
        hi = np.maximum(A[:, :2], np.maximum(B[:, :2], C[:, :2]))
        on = (hi[:, 0] >= 0) & (hi[:, 1] >= 0) & (lo[:, 0] < W) & (lo[:, 1] < H)
        big = on & (e > limit)
        if not big.any():
            keep = on
            A, B, C, normals, part_of_tri = A[keep], B[keep], C[keep], normals[keep], part_of_tri[keep]
            break
        small = on & ~big
        a, b, c = A[big], B[big], C[big]
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        A = np.concatenate([A[small], a, ab, ca, ab])
        B = np.concatenate([B[small], ab, b, bc, bc])
        C = np.concatenate([C[small], ca, bc, c, ca])
        n4, p4 = normals[big], part_of_tri[big]
        normals = np.concatenate([normals[small], n4, n4, n4, n4])
        part_of_tri = np.concatenate([part_of_tri[small], p4, p4, p4, p4])
    return A, B - A, C - A, normals, part_of_tri


class Raster:
    """Splat z-buffer: depth, part index and normal per pixel, at `ss` x the SVG resolution."""

    def __init__(self, parts, view, ss=2, offsets=None, persp=None):
        self.ss = ss
        self.persp = persp
        self.parts_meta = [{'grp': p.get('grp', ''), 'id': p.get('id', '')} for p in parts]
        W, H = view.w * ss, view.h * ss
        self.W, self.H = W, H
        depth = np.full(W * H, -np.inf, np.float32)
        tri_of = np.full(W * H, -1, np.int64)
        normals, part_of_tri = [], []
        base = 0
        allA, allAB, allAC, allZ = [], [], [], []
        for pi, p in enumerate(parts):
            v = flat(p['v'], 3).copy()
            if offsets is not None:
                v += offsets[pi]
            f = np.asarray(p['f'], np.int64).reshape(-1, 3)
            if len(f) == 0:
                continue
            if persp:                                   # pinhole: eye at z = f; depth key 1/D is linear on screen
                D = np.maximum(persp - v[:, 2], 1.0)
                xy = view.px(v[:, :2] * (persp / D)[:, None]) * ss
                P = np.c_[xy, 1.0 / D]
            else:
                xy = view.px(v[:, :2]) * ss
                P = np.c_[xy, v[:, 2]]
            A, B, C = P[f[:, 0]], P[f[:, 1]], P[f[:, 2]]
            n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
            ln = np.linalg.norm(n, axis=1, keepdims=True)
            n = n / np.where(ln == 0, 1, ln)
            if persp:
                look = np.array([0, 0, persp]) - (v[f[:, 0]] + v[f[:, 1]] + v[f[:, 2]]) / 3
                n[(n * look).sum(1) < 0] *= -1
            else:
                n[n[:, 2] < 0] *= -1                   # only front faces win the depth test anyway
            normals.append(n)
            part_of_tri.append(np.full(len(f), pi))
            allA.append(A); allAB.append(B - A); allAC.append(C - A)
            base += len(f)
        A = np.concatenate(allA); AB = np.concatenate(allAB); AC = np.concatenate(allAC)
        self.normals = np.concatenate(normals)
        self.part_of_tri = np.concatenate(part_of_tri)
        if SPLIT_PX:
            A, AB, AC, self.normals, self.part_of_tri = split_big(A, AB, AC, self.normals, self.part_of_tri, SPLIT_PX, W, H)
        B, C = A + AB, A + AC
        # cull triangles fully outside the canvas
        lo = np.minimum(A[:, :2], np.minimum(B[:, :2], C[:, :2]))
        hi = np.maximum(A[:, :2], np.maximum(B[:, :2], C[:, :2]))
        live = np.flatnonzero((hi[:, 0] >= 0) & (hi[:, 1] >= 0) & (lo[:, 0] < W) & (lo[:, 1] < H))
        V = np.stack([A, B, C], axis=1)[live]                                  # (n, 3, 3)
        # sample each triangle on a grid aligned with its longest edge: a rectangle of twice its area
        e = np.stack([V[:, 2] - V[:, 1], V[:, 0] - V[:, 2], V[:, 1] - V[:, 0]], axis=1)
        el = np.linalg.norm(e[..., :2], axis=2)
        k_long = np.argmax(el, axis=1)                                         # edge opposite vertex k_long
        idx = np.arange(len(V))
        P0 = V[idx, (k_long + 1) % 3]; P1 = V[idx, (k_long + 2) % 3]; Q = V[idx, k_long]
        L1 = np.maximum(el[idx, k_long], 1e-9)
        e1 = (P1 - P0)[:, :2] / L1[:, None]
        e2 = np.c_[-e1[:, 1], e1[:, 0]]
        hq = ((Q - P0)[:, :2] * e2).sum(1)
        e2 *= np.sign(hq + 1e-12)[:, None]
        hq = np.abs(hq)
        step = 0.5
        n1 = np.minimum(np.ceil(L1 / step), 8000).astype(np.int64) + 1
        n2 = np.minimum(np.ceil(hq / step), 8000).astype(np.int64) + 1
        k = n1 * n2
        # barycentric solve in 2D per triangle
        T = np.stack([(B - A)[live, :2], (C - A)[live, :2]], axis=2)           # columns AB, AC
        det = T[:, 0, 0] * T[:, 1, 1] - T[:, 0, 1] * T[:, 1, 0]
        det = np.where(np.abs(det) < 1e-12, 1e-12, det)
        Ti = np.stack([np.stack([T[:, 1, 1], -T[:, 0, 1]], 1), np.stack([-T[:, 1, 0], T[:, 0, 0]], 1)], 1) / det[:, None, None]
        # the samples in their order (triangle by triangle, each grid row by row), BUDGET at a time: a triangle with more
        # (a wall across the drawing has tens of millions) is split over several runs instead of held whole, which took
        # 10 GB. The result is the same: per pixel the nearest sample wins and, at a tie, the earlier one, within a run
        # (the stable sort) and across runs (a later run must be strictly nearer)
        ends = np.cumsum(k)
        total = int(ends[-1]) if len(k) else 0
        for g0 in range(0, total, BUDGET):
            g = np.arange(g0, min(g0 + BUDGET, total), dtype=np.int64)
            rep = np.searchsorted(ends, g, side='right')
            local = g - (ends[rep] - k[rep])
            del g
            i1 = local // n2[rep]; i2 = local % n2[rep]
            a = i1 / np.maximum(n1[rep] - 1, 1) * L1[rep]
            b = i2 / np.maximum(n2[rep] - 1, 1) * hq[rep]
            xy = P0[rep, :2] + a[:, None] * e1[rep] + b[:, None] * e2[rep]
            rel = xy - V[rep, 0, :2]
            uw = np.einsum('nij,nj->ni', Ti[rep], rel)
            inside = (uw[:, 0] >= -1e-6) & (uw[:, 1] >= -1e-6) & (uw.sum(1) <= 1 + 1e-6)
            rep, xy, uw = rep[inside], xy[inside], uw[inside]
            zz = V[rep, 0, 2] + uw[:, 0] * (V[rep, 1, 2] - V[rep, 0, 2]) + uw[:, 1] * (V[rep, 2, 2] - V[rep, 0, 2])
            t = live[rep]
            x = np.floor(xy[:, 0]).astype(np.int64); y = np.floor(xy[:, 1]).astype(np.int64)
            ok = (x >= 0) & (y >= 0) & (x < W) & (y < H)
            pix = (y * W + x)[ok]; z = zz[ok].astype(np.float32); t = t[ok]
            if len(pix) == 0:
                continue
            order = np.lexsort((-z, pix))
            ps = pix[order]
            first = np.r_[True, ps[1:] != ps[:-1]]
            sel = order[first]
            better = z[sel] > depth[pix[sel]]
            depth[pix[sel][better]] = z[sel][better]
            tri_of[pix[sel][better]] = t[sel][better]
        self.depth = depth.reshape(H, W)
        self.tri = tri_of.reshape(H, W)
        self.part = np.where(self.tri >= 0, self.part_of_tri[np.maximum(self.tri, 0)], -1)
        nz = self.normals[np.maximum(self.tri, 0)]
        nz[self.tri < 0] = 0
        self.normal = nz

    def lookup(self, pts_svg):
        """Part index and depth at SVG points (nearest raster pixel); -1 / -inf outside."""
        q = np.floor(np.asarray(pts_svg) * self.ss).astype(np.int64)
        ok = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < self.W) & (q[:, 1] < self.H)
        part = np.full(len(q), -1); d = np.full(len(q), -np.inf)
        part[ok] = self.part[q[ok, 1], q[ok, 0]]
        d[ok] = self.depth[q[ok, 1], q[ok, 0]]
        return part, d


# ----------------------------------------------------------------------------------------------- strokes
def chain(polys, tol=0.08):
    """Join polylines that share end points into longer strokes (HLR returns one curve per edge piece)."""
    polys = [p for p in polys if len(p) >= 2]
    key = lambda q: (round(q[0] / tol), round(q[1] / tol))
    ends = {}
    for i, p in enumerate(polys):
        for side in (0, -1):
            ends.setdefault(key(p[side]), []).append((i, side))
    used = [False] * len(polys)
    out = []
    for i in range(len(polys)):
        if used[i]:
            continue
        used[i] = True
        line = list(map(tuple, polys[i]))
        for direction in (1, 0):                         # grow at the tail, then at the head
            while True:
                tip = line[-1] if direction else line[0]
                nxt = None
                for j, side in ends.get(key(tip), []):
                    if not used[j]:
                        nxt = (j, side); break
                if nxt is None:
                    break
                j, side = nxt
                used[j] = True
                seg = list(map(tuple, polys[j]))
                if direction:
                    seg = seg if side == 0 else seg[::-1]
                    line += seg[1:]
                else:
                    seg = seg if side == -1 else seg[::-1]
                    line = seg[:-1] + line
        out.append(np.array(line))
    return out


def simplify(p, tol=0.18):
    if len(p) <= 2:
        return p
    return np.array(LineString(p).simplify(tol, preserve_topology=False).coords)


def length(p):
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) if len(p) > 1 else 0.0


def pencil(p, rng, wobble=0.35, overshoot=(0.0, 0.0)):
    """Hand-drawn character: low-frequency wobble along the stroke and an optional overshoot at both ends."""
    p = np.asarray(p, float)
    L = length(p)
    if L < 1e-6:
        return p
    if len(p) == 2 and L > 6:                            # straight edge: resample so it can bend a little
        n = max(2, min(8, int(L / 40) + 2))
        p = np.linspace(p[0], p[1], n)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    tang = np.gradient(p, axis=0)
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
    nrm = np.c_[-tang[:, 1], tang[:, 0]]
    ph = rng.uniform(0, 2 * math.pi, 2)
    lam = rng.uniform(60, 140)
    off = wobble * (np.sin(d / lam * 2 * math.pi + ph[0]) * 0.7 + np.sin(d / (lam * 0.37) * 2 * math.pi + ph[1]) * 0.3)
    off *= np.clip(np.minimum(d, L - d) / 6, 0, 1)       # ends stay on their corners
    q = p + nrm * off[:, None]
    a, b = overshoot
    if a > 0:
        q = np.r_[[q[0] - tang[0] * a], q]
    if b > 0:
        q = np.r_[q, [q[-1] + tang[-1] * b]]
    return q


def draw_len(p):
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) if len(p) > 1 else 0.0


def fmt(v):
    s = f'{v:.1f}'
    if s.endswith('.0'):
        s = s[:-2]
    if s.startswith('0.'):
        s = s[1:]
    elif s.startswith('-0.'):
        s = '-' + s[2:]
    return '0' if s in ('', '-0', '-') else s


def d_of(polys, closed=False):
    """Compact path data: absolute move, relative lines, one decimal."""
    out = []
    for p in polys:
        p = np.round(np.asarray(p, float), 1)
        if len(p) < 2:
            continue
        parts = [f'M{fmt(p[0, 0])} {fmt(p[0, 1])}l']
        dd = np.diff(p, axis=0)
        nums = []
        for dx, dy in dd:
            sx, sy = fmt(dx), fmt(dy)
            nums.append(sx + ('' if sy.startswith('-') else ' ') + sy)
        joined = ''
        for n in nums:
            if joined and not n.startswith('-'):
                joined += ' '
            joined += n
        parts.append(joined)
        if closed:
            parts.append('z')
        out.append(''.join(parts))
    return ''.join(out)


# ----------------------------------------------------------------------------------------------- layer
class Layer:
    def __init__(self, raw, view, ss=2, seed=1, sil_gap=0.0):
        self.raw, self.view, self.ss = raw, view, ss
        self.rng = np.random.default_rng(seed)
        self.parts = raw['parts']
        self.R = Raster(self.parts, view, ss, persp=raw.get('persp'))
        self.own = np.array([p['own'] for p in self.parts] + [False])  # index -1 -> background
        self.mat = [p['mat'] for p in self.parts]
        self.mat_arr = np.array(['room' if m in ('wall', 'floor', 'frame') else m for m in self.mat] + ['room'])
        self.sil_gap = sil_gap
        self.mesh_ids = [i for i, p in enumerate(self.parts) if p.get('mesh')]

    # ---- lines
    def lines(self, min_len=1.2):
        """Visible HLR edges, split where ownership changes, classed by role."""
        out = []
        for kind in ('outline', 'sharp', 'smooth'):
            polys = [self.view.px(flat(p, 2)) for p in self.raw['edges'].get(kind, [])]
            for p in chain(polys, tol=0.06):
                p = simplify(p, 0.15)
                if len(p) < 2 or length(p) < min_len:
                    continue
                # resample long segments so ownership is judged along the whole stroke, not at one midpoint
                seg_len = np.linalg.norm(np.diff(p, axis=0), axis=1)
                if seg_len.max() > 10:
                    q = [p[0]]
                    for a0, b0, sl in zip(p[:-1], p[1:], seg_len):
                        n = max(1, int(math.ceil(sl / 8)))
                        q += list(a0 + (b0 - a0) * (np.arange(1, n + 1) / n)[:, None])
                    p = np.array(q)
                # sample each segment's midpoint on both sides
                a, b = p[:-1], p[1:]
                m = (a + b) / 2
                t = b - a
                tl = np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
                n = np.c_[-t[:, 1], t[:, 0]] / tl
                off = 1.3 / self.ss + 0.6
                p1, d1 = self.R.lookup(m + n * off)
                p2, d2 = self.R.lookup(m - n * off)
                owner = np.where(d1 >= d2, p1, p2)
                against_paper = (p1 < 0) | (p2 < 0)
                if self.mesh_ids:
                    # a mesh part (the simulated coat) is not in the hidden-line pass: a CAD line with the mesh on both
                    # sides lies behind it (dropped); with the mesh on one side, it belongs to the part on the other
                    m1, m2 = np.isin(p1, self.mesh_ids), np.isin(p2, self.mesh_ids)
                    owner = np.where(m1 & ~m2, p2, np.where(m2 & ~m1, p1, owner))
                    against_paper &= ~(m1 | m2)
                    hidden = m1 & m2
                if self.R.persp:                             # an outline in front of something much farther
                    with np.errstate(divide='ignore'):
                        D1, D2 = 1 / np.maximum(d1, 1e-12), 1 / np.maximum(d2, 1e-12)
                    against_paper |= (p1 != p2) & (np.abs(D1 - D2) > self.sil_gap) & (self.mat_arr[np.maximum(owner, 0)] != 'room')
                elif self.sil_gap:
                    against_paper |= (p1 != p2) & (np.abs(d1 - d2) > self.sil_gap)
                mine = self.own[owner]
                if self.mesh_ids:
                    mine = mine & ~hidden
                mat = np.array([self.mat[o] if o >= 0 else '' for o in owner])
                # split into runs of constant (mine, against_paper, mat)
                start = 0
                for i in range(1, len(owner) + 1):
                    if i == len(owner) or (mine[i], against_paper[i], mat[i]) != (mine[start], against_paper[start], mat[start]):
                        if mine[start]:
                            seg = simplify(p[start:i + 1], 0.12)
                            role = 'heavy' if against_paper[start] else ('soft' if kind == 'smooth' else 'edge')
                            if self.mat_arr[owner[start]] == 'room':
                                role = 'room' if kind != 'smooth' else 'soft'
                            out.append(dict(p=seg, role=role, mat=mat[start], kind=kind, part=int(owner[start])))
                        start = i
        return out

    # ---- the lines of a mesh part: outline, open edges (hem, cuffs, neck, lapels) and fold silhouettes
    def mesh_lines(self, rel=0.0025, fold_min=22.0, edge_min=4.0, fold_t=0.30, fold_len=26.0, crease_deg=50.0):
        out = []
        persp = self.R.persp
        for pi in self.mesh_ids:
            p = self.parts[pi]
            V = flat(p['v'], 3)
            F = np.asarray(p['f'], np.int64).reshape(-1, 3)
            D = persp - V[:, 2]
            P = self.view.px(V[:, :2] * (persp / D)[:, None])
            key = 1.0 / D
            n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            c = V[F].mean(1)
            front = (n * (np.array([0, 0, persp]) - c)).sum(1) > 0
            e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
            fid = np.tile(np.arange(len(F)), 3)
            e.sort(1)
            order = np.lexsort((e[:, 1], e[:, 0]))
            e, fid = e[order], fid[order]
            same = np.r_[False, (e[1:] == e[:-1]).all(1)]
            starts = np.flatnonzero(~same)
            counts = np.diff(np.r_[starts, len(e)])
            E = e[starts]
            f0 = fid[starts]
            f1 = np.where(counts > 1, fid[np.minimum(starts + 1, len(fid) - 1)], -1)
            boundary = counts == 1
            sil = (counts > 1) & (front[f0] != front[np.maximum(f1, 0)])
            nu = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
            crease = (counts > 1) & ((nu[f0] * nu[np.maximum(f1, 0)]).sum(1) < math.cos(math.radians(crease_deg))) & ~sil
            if p['mat'] not in ('felt',):
                crease &= False                                  # cloth: no creases, its folds come from its form
            for kind, sel in (('edge', boundary | crease), ('fold', sil)):
                ids = np.flatnonzero(sel)
                if not len(ids):
                    continue
                a, b = E[ids, 0], E[ids, 1]
                vis = np.ones(len(ids), bool)
                for t in (0.2, 0.5, 0.8):                       # visible where it is not behind anything
                    q = P[a] * (1 - t) + P[b] * t
                    kq = key[a] * (1 - t) + key[b] * t
                    _, dq = self.R.lookup(q)
                    vis &= kq >= dq * (1 - rel)
                ids = ids[vis]
                adj = {}
                for i in ids:
                    u, v = E[i]
                    adj.setdefault(u, []).append(v)
                    adj.setdefault(v, []).append(u)
                used = set()

                def walk(a, b):
                    chain = [a, b]
                    used.add((min(a, b), max(a, b)))
                    while True:
                        tip, prev = chain[-1], chain[-2]
                        d0 = P[tip] - P[prev]
                        best, bc = None, 0.5                       # continue only within 60 degrees
                        for w in adj[tip]:
                            if (min(tip, w), max(tip, w)) in used:
                                continue
                            d1 = P[w] - P[tip]
                            c = (d0 @ d1) / max(np.linalg.norm(d0) * np.linalg.norm(d1), 1e-9)
                            if c > bc:
                                best, bc = w, c
                        if best is None:
                            return chain
                        used.add((min(tip, best), max(tip, best)))
                        chain.append(best)

                starts = sorted(adj, key=lambda v: len(adj[v]) == 2)   # ends and branches first
                for a in starts:
                    for b in adj[a]:
                        if (min(a, b), max(a, b)) in used:
                            continue
                        path = walk(a, b)
                        pts = P[path]
                        L = length(pts)
                        if L < (fold_min if kind == 'fold' else edge_min) * (2.0 if p['mat'] == 'cloth' else 1.0):
                            continue
                        if len(pts) > 4:                         # soften the mesh's zigzag
                            sm = pts.copy()
                            sm[1:-1] = (pts[:-2] + 2 * pts[1:-1] + pts[2:]) / 4
                            pts = sm
                        pts = simplify(pts, 0.35)
                        if len(pts) < 2:
                            continue
                        # interior lines only (both sides are this coat): the outline comes from the visible region
                        m = (pts[:-1] + pts[1:]) / 2
                        tdir = pts[1:] - pts[:-1]
                        tl = np.maximum(np.linalg.norm(tdir, axis=1, keepdims=True), 1e-9)
                        nn = np.c_[-tdir[:, 1], tdir[:, 0]] / tl
                        s1, _ = self.R.lookup(m + nn * 1.6)
                        s2, _ = self.R.lookup(m - nn * 1.6)
                        if np.mean((s1 != pi) | (s2 != pi)) > 0.4:
                            continue
                        role = 'edge' if kind == 'edge' or length(pts) > 60 else 'soft'   # long ones: sleeves, lapels
                        out.append(dict(p=pts, role=role, mat=p['mat'], kind='mesh', part=pi))
            # drape folds: where the cloth turns away from the eye (n . v crosses fold_t), drawn sparingly
            vn = np.zeros_like(V)
            np.add.at(vn, F[:, 0], n)
            np.add.at(vn, F[:, 1], n)
            np.add.at(vn, F[:, 2], n)
            vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
            to_eye = np.array([0, 0, persp]) - V
            to_eye /= np.linalg.norm(to_eye, axis=1, keepdims=True)
            g = np.abs((vn * to_eye).sum(1)) - fold_t
            segs = []
            for (i0, i1), (j0, j1) in (((0, 1), (1, 2)), ((1, 2), (2, 0)), ((2, 0), (0, 1))):
                a0, a1, b0, b1 = F[:, i0], F[:, i1], F[:, j0], F[:, j1]
                ca = (g[a0] * g[a1]) < 0
                cb = (g[b0] * g[b1]) < 0
                sel = np.flatnonzero(ca & cb)
                ta = g[a0[sel]] / (g[a0[sel]] - g[a1[sel]])
                tb = g[b0[sel]] / (g[b0[sel]] - g[b1[sel]])
                pa = V[a0[sel]] + (V[a1[sel]] - V[a0[sel]]) * ta[:, None]
                pb = V[b0[sel]] + (V[b1[sel]] - V[b0[sel]]) * tb[:, None]
                segs += list(zip(pa, pb))
            if segs:
                A = np.array([q[0] for q in segs]); B = np.array([q[1] for q in segs])
                proj = lambda X: self.view.px(X[:, :2] * (persp / (persp - X[:, 2]))[:, None])
                PA, PB = proj(A), proj(B)
                km = 1.0 / (persp - (A[:, 2] + B[:, 2]) / 2)
                own_, dm = self.R.lookup((PA + PB) / 2)
                ok = (km >= dm * (1 - rel)) & (own_ == pi)
                polys = chain([np.array([a, b]) for a, b, o in zip(PA, PB, ok) if o], tol=0.05)
                for q in polys:
                    if length(q) < fold_len * (2.2 if p['mat'] == 'cloth' else 1.0) or len(q) < 4:
                        continue
                    sm = q.copy()
                    sm[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
                    out.append(dict(p=simplify(sm, 0.4), role='soft', mat=p['mat'], kind='mesh', part=pi))
            # the outline: the edge of what is visible of the coat and the things on it (loop, buttons)
            grp = p.get('grp')
            ids_g = [i for i, q in enumerate(self.parts) if q.get('grp') == grp]
            mask = np.isin(self.R.part, ids_g).astype(float)
            for c in measure.find_contours(np.pad(mask, 1), 0.5):
                c = (c[:, ::-1] - 1) / self.ss
                if draw_len(c) < 10:
                    continue
                k_ = 5
                if len(c) > 2 * k_:
                    ker = np.ones(k_) / k_
                    c = np.c_[np.convolve(np.r_[c[:k_, 0][::-1], c[:, 0], c[-k_:, 0][::-1]], ker, 'same')[k_:-k_],
                              np.convolve(np.r_[c[:k_, 1][::-1], c[:, 1], c[-k_:, 1][::-1]], ker, 'same')[k_:-k_]]
                c = simplify(c, 0.45)
                out.append(dict(p=c, role='heavy', mat=p['mat'], kind='mesh', part=pi))
        return out

    # ---- paper fill
    def fill(self, smooth=1.0):
        mask = self.own[self.R.part].astype(float)
        mask = np.pad(mask, 1)
        polys = []
        for c in measure.find_contours(mask, 0.5):
            c = (c[:, ::-1] - 1) / self.ss
            if len(c) < 4:
                continue
            poly = Polygon(c)
            if abs(poly.area) < 4:
                continue
            polys.append(np.array(LineString(c).simplify(0.35 * smooth).coords))
        return polys

    # ---- tone
    def tone(self):
        """Pencil tone per raster pixel: 0 = paper, 1 = darkest. Material decides the base."""
        n = self.R.normal
        lam = np.clip(n @ LIGHT, 0, 1)
        t = 1 - lam
        mats = np.array(self.mat + ['none'])
        m = mats[self.R.part]
        tone = np.zeros_like(t)
        for mat, (b, g, gam) in MAT_TONE.items():
            sel = m == mat
            tone[sel] = b + g * t[sel] ** gam
        tone[~self.own[self.R.part]] = 0
        return tone, m

    def hatch(self, tone, mats, families, region=None):
        """Hatch strokes: families of parallel lines, kept where tone >= threshold, broken into strokes."""
        H, W = tone.shape
        ss = self.ss
        strokes = []
        for fam in families:
            ang, spacing, thr, lo, hi, which = fam['angle'], fam['spacing'], fam['thr'], fam['len'][0], fam['len'][1], fam['mats']
            a = math.radians(ang)
            d = np.array([math.cos(a), -math.sin(a)])          # along the hatch (SVG y down)
            nrm = np.array([-d[1], d[0]])
            corners = np.array([[0, 0], [W, 0], [0, H], [W, H]]) / ss
            cs = corners @ nrm; ts = corners @ d
            offs = np.arange(cs.min(), cs.max(), spacing)
            offs = offs + self.rng.uniform(-0.18, 0.18, len(offs)) * spacing
            tt = np.arange(ts.min(), ts.max(), 0.5)
            P = offs[:, None, None] * nrm + tt[None, :, None] * d                     # (lines, samples, 2) in SVG units
            q = np.floor(P * ss).astype(np.int64)
            ok = (q[..., 0] >= 0) & (q[..., 1] >= 0) & (q[..., 0] < W) & (q[..., 1] < H)
            qx = np.clip(q[..., 0], 0, W - 1); qy = np.clip(q[..., 1], 0, H - 1)
            thr_map = thr if np.isscalar(thr) else thr
            thr_line = thr_map + self.rng.uniform(-0.07, 0.07, (len(offs), 1))
            keep = ok & (tone[qy, qx] >= thr_line) & np.isin(mats[qy, qx], which)
            if region is not None:
                keep &= region[qy, qx]
            pad = np.zeros((keep.shape[0], 1), bool)
            k = np.concatenate([pad, keep, pad], axis=1).astype(np.int8)
            dk = np.diff(k, axis=1)
            rs, cs_ = np.nonzero(dk == 1)
            re, ce = np.nonzero(dk == -1)
            for r, c0, c1 in zip(rs, cs_, ce):
                L = (c1 - c0) * 0.5
                if L < fam.get('min', 2.0):
                    continue
                pos = 0.0
                while pos < L - 1.0:
                    seg = self.rng.uniform(lo, hi)
                    e = min(L, pos + seg)
                    if e - pos >= 1.5:
                        p0 = P[r, c0] + d * (pos + self.rng.uniform(0, 0.8))
                        p1 = P[r, c0] + d * e
                        j = self.rng.normal(0, fam.get('jit', 0.35), 2)
                        p0 = p0 + nrm * j[0]; p1 = p1 + nrm * j[1]
                        mid = (p0 + p1) / 2 + nrm * self.rng.normal(0, 0.25)
                        strokes.append((np.array([p0, mid, p1]), fam.get('cls', 'h')))
                    pos = e + self.rng.uniform(*fam.get('gap', (0.8, 2.6)))
        if not strokes:
            return []
        mids = np.array([st[0][1] for st in strokes])
        part, _ = self.R.lookup(mids)
        return [(st[0], st[1], int(pp)) for st, pp in zip(strokes, part)]


def chunk_hatch(strokes, chunks=12, axis=(1, 1)):
    """Reveal order: a diagonal sweep, top-left to bottom-right, like a hand shading across the part."""
    if not strokes:
        return []
    ax = np.array(axis, float); ax /= np.linalg.norm(ax)
    keyv = np.array([st[0][1] @ ax for st in strokes])
    order = np.argsort(keyv, kind='stable')
    out = []
    for ci, b in enumerate(np.array_split(order, chunks)):
        by = {}
        for i in b:
            by.setdefault(strokes[i][1], []).append(strokes[i][0])
        for cls, ps in by.items():
            out.append((ci, cls, ps))
    return out


# ----------------------------------------------------------------------------------------------- svg out
STYLE = """
.fill{fill:#f6f6f6}
.ln{fill:none;stroke:#1d1d1d;stroke-linecap:round;stroke-linejoin:round}
.w3{stroke-width:1.55}.wr{stroke-width:.8;stroke:#3a3a3a}.w2{stroke-width:1.05}.w1{stroke-width:.6;stroke:#5c5c5c}.w0{stroke-width:.45;stroke:#8c8c8c}
.e2{opacity:.38;stroke-width:.6}
.h,.hd,.hp,.hg{fill:none;stroke:#3a3a3a;stroke-linecap:round;stroke-width:.55}
.h{opacity:.62}.hd{opacity:.72;stroke-width:.6}.hp{opacity:.42;stroke-width:.5}.hg{opacity:.33;stroke-width:.5}
.cn{fill:none;stroke:#9a9a9a;stroke-width:.6;stroke-linecap:round}
.cl{fill:none;stroke:#8a8a8a;stroke-width:.6;stroke-dasharray:18 4 3 4}
.ph{fill:none;stroke:#6a6a6a;stroke-width:.8;stroke-dasharray:16 4 3 4;stroke-linecap:round}
.ring{fill:none;stroke:#2a2a2a;stroke-width:1}
.lbl{font:500 15px ui-monospace,monospace;fill:#3a3a3a}
.gr{fill:none;stroke:#c4c4c4;stroke-width:.5}
.ly{fill:none;stroke:#3c3c3c;stroke-width:.55;opacity:.8}
.st{fill:none;stroke:#6a6a6a;stroke-width:.32;stroke-linecap:round}
.paper{fill:#f6f6f6}
.hw{fill:none;stroke:#3a3a3a;stroke-linecap:round;stroke-width:.5;opacity:.42}
.fb{fill:none;stroke:#5a5a5a;stroke-width:.55;opacity:.7;stroke-linecap:round}
.lk{fill:none;stroke:#8a8a8a;stroke-width:.7;stroke-dasharray:2 5;stroke-linecap:round}
.gh{fill:none;stroke:#555;stroke-width:1;stroke-dasharray:7 5;stroke-linecap:round}
.qm{fill:#1d1d1d}
"""


def layer_svg(name, fill, hatches, lines, rng, cls='lyr', ordered=True, delay_buckets=10):
    """Return the <g> markup for one layer. Lines get one element each (so each can draw itself)."""
    g = [f'<g class="{cls} lyr-{name}" data-layer="{name}">']
    if fill:
        g.append(f'<path class="fill" fill-rule="evenodd" d="{d_of(fill, closed=True)}"/>')
    if hatches:
        g.append('<g class="hx">')
        for ci, hcls, ps in hatches:
            g.append(f'<path class="{hcls} k{ci}" d="{d_of(ps)}"/>')
        g.append('</g>')
    if lines:
        g.append('<g class="lx">')
        # drawing order: heavy silhouettes first, long before short, then edges, then tangent edges
        rank = {'heavy': 0, 'edge': 1, 'soft': 2, 'echo': 3}
        Ls = sorted(lines, key=lambda l: (rank[l['role']], -length(l['p'])))
        n = len(Ls)
        for i, l in enumerate(Ls):
            b = min(delay_buckets - 1, int(i / max(n, 1) * delay_buckets))
            w = {'heavy': 'w3', 'edge': 'w2', 'soft': 'w1', 'echo': 'e2'}[l['role']]
            g.append(f'<path class="ln {w} b{b}" pathLength="1" d="{d_of([l["p"]])}"/>')
        g.append('</g>')
    g.append('</g>')
    return ''.join(g)


def pencil_lines(lines, rng, wobble=0.35, over=(1.5, 4.5), echo=0.35):
    """Apply the hand: wobble, overshoot on straight edges, and a faint second pass on some silhouettes."""
    out = []
    for l in lines:
        p = l['p']
        L = length(p)
        straight = len(p) == 2 and L > 14 and l['kind'] == 'sharp'
        o = (rng.uniform(*over), rng.uniform(*over)) if straight else (0, 0)
        q = pencil(p, rng, wobble=wobble * (0.6 if l['role'] == 'soft' else 1.0), overshoot=o)
        out.append(dict(l, p=q))
        if l['role'] == 'heavy' and L > 20 and rng.random() < echo:
            e = pencil(p, rng, wobble=wobble * 1.8, overshoot=(rng.uniform(0, 3), rng.uniform(0, 3)))
            e = e + rng.normal(0, 0.45, 2)
            out.append(dict(l, p=e, role='echo'))
    return out

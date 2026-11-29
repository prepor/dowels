// scripts/rail_clamp.py (RC): the rail pieces and the key coupon, thin section only (the 'flush' S1
// section is not ported: RC keeps it as a parameter setting, nothing prints it). Same tools and order of operations as
// RC piece(); every number comes from railParams(rodDiameter, fits, options). Coordinates as RC: x along the wall
// (rod 1 at x = 0), rod axis y = 0, the wall at WALL_Y, z up with z = 0 at the rail centre.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { deserializeShape, makeCompound, makePolygon, makeSolid } from 'replicad';
import { runCache } from '../../lib/family.ts';
import { loadShape, storeShape } from '../../lib/shapeCache.ts';
import type { Face, Shape3D } from 'replicad';
import { booleanMany, box, chamferWhere, coneY, cyl, extrudeProfile, moved, polygon } from '../../lib/geom.ts';
import type { Segment, V2, V3 } from '../../lib/geom.ts';
import { buildSupport } from '../band/parts.ts';
import { couponSpecs } from './params.ts';
import type { PieceSpec, RailParams } from './params.ts';

const X: V3 = [1, 0, 0], Y: V3 = [0, 1, 0], Z: V3 = [0, 0, 1];

/** RC poly_xz(): a prism along +y from y0 to y1 from a closed (x, z) polyline. */
const polyXZ = (pts: V2[], y0: number, y1: number) => polygon(pts, [0, y1, 0], X, Z, y1 - y0);

/** The band support at x = 0, built once per rod and fits in a process (each piece fuses moved copies of it, as RC
 *  reads it once from its STEP; a sweep worker keeps it across its jobs at the same rod). The last few are kept. */
const supports = new Map<string, Shape3D>();
/** Where a sweep keeps the support of a rod (its prepare step built it), as BREP text. */
export const supportFile = (D: number, fits: unknown) =>
  runCache.dir ? join(runCache.dir, `band-support-${createHash('sha1').update(JSON.stringify([D, fits])).digest('hex')}.brep`) : '';
export function station(p: RailParams): Shape3D {
  const key = JSON.stringify([p.band.D, p.fits]);
  let s = supports.get(key);
  if (!s) {
    // this run's prepared support, else one an earlier stage of these sources built and checked (the band sweep), else
    // build it (and leave it for the next stage)
    const file = supportFile(p.band.D, p.fits);
    const shared = ['band', 'band-support', p.band.D, p.fits];
    s = file && existsSync(file) ? deserializeShape(readFileSync(file, 'utf8')) as Shape3D : loadShape(shared) ?? undefined;
    if (!s) { s = buildSupport(p.band); storeShape(shared, s); }
    supports.set(key, s);
    if (supports.size > 4) { const [k, old] = supports.entries().next().value!; supports.delete(k); old.delete(); }
  }
  return s;
}

/** The sweep's prepare step at one rod: build the band support (default fits) and leave it for the rod's piece jobs. */
export function prepareSupport(p: RailParams) {
  const file = supportFile(p.band.D, p.fits);
  if (!file || existsSync(file)) return;
  writeFileSync(`${file}.tmp`, station(p).serialize());
  renameSync(`${file}.tmp`, file);
}

/** RC web_bar(): the (y, z) section web_h tall, web_d deep, rounded R web_r on its two room-side edges, along x. */
export function webBar(p: RailParams, x0: number, x1: number): Shape3D {
  const h = p.SEC.web_h / 2, r = p.SEC.web_r, yr = p.WALL_Y + p.SEC.web_d, q = r * (1 - Math.sqrt(0.5));
  const segs: Segment[] = [[[p.WALL_Y, h], [p.WALL_Y, -h]], [[p.WALL_Y, -h], [yr - r, -h]],
    [[yr - r, -h], [yr - q, -h + q], [yr, -h + r]], [[yr, -h + r], [yr, h - r]],
    [[yr, h - r], [yr - q, h - q], [yr - r, h]], [[yr - r, h], [p.WALL_Y, h]]];
  return extrudeProfile(segs, [x0, 0, 0], Y, Z, x1 - x0);         // plane (u = y, v = z): normal +x
}

/** RC cove(): the R3 cove where the web's room face meets a support's side face x = xs (side +1: the web runs to +x),
 *  over the web's flat room face only. */
export function cove(p: RailParams, xs: number, side: 1 | -1): Shape3D {
  const r = p.COVE_R, h = p.SEC.web_h / 2 - p.SEC.web_r, yw = p.WALL_Y + p.SEC.web_d;
  const c: V2 = [xs + side * r, yw + r];
  const m: V2 = [c[0] - side * r * Math.sqrt(0.5), c[1] - r * Math.sqrt(0.5)];
  const segs: Segment[] = [[[xs - side * 0.5, yw - 0.5], [xs + side * r, yw - 0.5]],
    [[xs + side * r, yw - 0.5], [xs + side * r, yw]], [[xs + side * r, yw], m, [xs, yw + r]],
    [[xs, yw + r], [xs - side * 0.5, yw + r]], [[xs - side * 0.5, yw + r], [xs - side * 0.5, yw - 0.5]]];
  return extrudeProfile(segs, [0, 0, -h], X, Y, 2 * h);
}

/** RC tongue_outline(): the dovetail at the seam x = s in x-z, pointing +x, from 1 behind the seam to the tip. */
export function tongueOutline(p: RailParams, s: number): V2[] {
  const { neck: n, tip: w, length: L } = p.SEC;
  return [[s - 1, -n], [s, -n], [s + L, -w], [s + L, w], [s, n], [s - 1, n]];
}

/** RC flanks(): [start, end, outward unit normal] of the two flanks in x-z. */
export function flanks(p: RailParams, s: number): [V2, V2, V2][] {
  const { neck: n, tip: w, length: L } = p.SEC;
  const k = Math.hypot(L, w - n);
  return [1, -1].map((g) => [[s, g * n], [s + L, g * w], [-(w - n) / k, g * L / k]] as [V2, V2, V2]);
}

/** RC tongue(): from the wall face key_d - roof_clear deep (2.45), its tip corners chamfered so only the flanks fit,
 *  a 45-deg lead-in on its top edges past the seam; `ribs`: two crush ribs a flank with a lead cone at the top. */
export function tongue(p: RailParams, s: number, roofClear: number, ribs = false): Shape3D {
  const { neck: n, tip: w, length: L, tip_chamfer: ch } = p.SEC;
  const k = Math.hypot(L, w - n);
  const pts: V2[] = [[s - 1, -n], [s, -n], [s + L - ch * L / k, -(w - ch * (w - n) / k)], [s + L, -(w - ch)],
    [s + L, w - ch], [s + L - ch * L / k, w - ch * (w - n) / k], [s, n], [s - 1, n]];
  const y1 = p.WALL_Y + p.SEC.key_d - roofClear;
  let t = polyXZ(pts, p.WALL_Y, y1);
  if (p.LEAD_IN > 0) {
    t = chamferWhere(t, p.LEAD_IN, (b) => b.yLen < 1e-6 && Math.abs(b.yMin - y1) < 1e-6 && b.xMin > s - 1e-6,
      'TongueLeadIn');
  }
  if (ribs) {
    const items: Shape3D[] = [];
    for (const [a, b, nrm] of flanks(p, s)) {
      for (const f of p.RIB.at) {
        const c: V2 = [a[0] + f * (b[0] - a[0]) + nrm[0] * (p.RIB.protrude - p.RIB.r),
          a[1] + f * (b[1] - a[1]) + nrm[1] * (p.RIB.protrude - p.RIB.r)];
        const top = y1 - 0.05;                    // the cone's apex stays inside the tongue (no tangent point)
        items.push(cyl(p.RIB.r, top - p.RIB.lead - p.WALL_Y, [c[0], p.WALL_Y, c[1]], Y));
        items.push(coneY(p.RIB.r, 0, p.RIB.lead, [c[0], top - p.RIB.lead, c[1]]));
      }
    }
    t = booleanMany('fuse', t, items);
  }
  return t;
}

/** RC offset_polygon(): a counter-clockwise (x, z) polygon offset outward by d, mitred corners, same vertices. */
export function offsetPolygon(pts: V2[], d: number): V2[] {
  const n = pts.length;
  const lines = pts.map((a, i) => {
    const b = pts[(i + 1) % n];
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const nx = (b[1] - a[1]) / L, nz = -(b[0] - a[0]) / L;
    return [[a[0] + nx * d, a[1] + nz * d], [b[0] - a[0], b[1] - a[1]]] as [V2, V2];
  });
  return pts.map((_, i) => {
    const [p1, d1] = lines[(i - 1 + n) % n], [p2, d2] = lines[i];
    const den = d1[0] * d2[1] - d1[1] * d2[0];
    if (Math.abs(den) < 1e-12 * Math.hypot(...d1) * Math.hypot(...d2)) return p2;
    const t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den;
    return [p1[0] + t * d1[0], p1[1] + t * d1[1]] as V2;
  });
}

/** RC socket_outline(): the tongue outline grown by `fit` a side, its tip pushed out by tip_clear (only flanks fit). */
export function socketOutline(p: RailParams, s: number, fit: number): V2[] {
  const g = offsetPolygon(tongueOutline(p, s), fit);
  const [tx, tlz] = g[2], tuz = g[3][1];
  return [...g.slice(0, 3), [tx + p.SEC.tip_clear, tlz], [tx + p.SEC.tip_clear, tuz], ...g.slice(3)];
}

/** RC frustum(): the solid between two parallel-edged polygons (same order) in the planes y0 and y1, planar faces. */
function frustum(lower: V2[], upper: V2[], y0: number, y1: number): Shape3D {
  const lo: V3[] = lower.map(([x, z]) => [x, y0, z]), up: V3[] = upper.map(([x, z]) => [x, y1, z]);
  const faces: Face[] = [makePolygon(lo), makePolygon(up)];
  lo.forEach((_, i) => {
    const j = (i + 1) % lo.length;
    faces.push(makePolygon([lo[i], lo[j], up[j], up[i]]));
  });
  return makeSolid(faces) as unknown as Shape3D;
}

/** RC socket(): the void, open on the wall face with a 45-deg LEAD_IN at the mouth, roof at key_d (a bridge). */
export function socketVoid(p: RailParams, s: number, fit: number): Shape3D {
  const o = socketOutline(p, s, fit);
  let v = polyXZ(o, p.WALL_Y - 1, p.WALL_Y + p.SEC.key_d);
  if (p.LEAD_IN > 0) {
    const wide = offsetPolygon(o, p.LEAD_IN);
    v = booleanMany('fuse', v, [frustum(wide, o, p.WALL_Y, p.WALL_Y + p.LEAD_IN), polyXZ(wide, p.WALL_Y - 1, p.WALL_Y)]);
  }
  return v;
}

/** RC groove_tool(): a 45-deg V across the web at x = xg on the room face and the top and bottom faces. */
export function grooveTool(p: RailParams, xg: number, depth = p.GROOVE): Shape3D {
  const g = depth, h = p.SEC.web_h / 2, yr = p.WALL_Y + p.SEC.web_d, e = 1.0;
  const room = polygon([[xg - g - e, yr + e], [xg + g + e, yr + e], [xg, yr - g]], [0, 0, -h - e], X, Y, 2 * h + 2 * e);
  const tops = [1, -1].map((sg) => polyXZ([[xg - g - e, sg * (h + e)], [xg + g + e, sg * (h + e)], [xg, sg * (h - g)]],
    p.WALL_Y - e, yr + e));
  return booleanMany('fuse', room, tops);
}

/** RC notch_tools(). */
const notchTools = (p: RailParams, xs: number[]) => xs.map((x) => box([p.COUPON.NOTCH.w, p.RAIL_D + 2, p.COUPON.NOTCH.d + 1],
  [x - p.COUPON.NOTCH.w / 2, p.WALL_Y - 1, -p.SEC.web_h / 2 - 1]));

/** RC piece(): one rail piece. A seam end gets the knob or socket and half of a V-groove (the same tool as the dummy
 *  grooves); a 'stub' end is a plain web end (coupon only). */
export function buildPiece(p: RailParams, spec: PieceSpec, o: { fit?: number; roofClear?: number; stationDx?: number } = {}): Shape3D {
  const fit = o.fit ?? p.FIT, roofClear = o.roofClear ?? p.ROOF_CLEAR, dx = o.stationDx ?? p.STATION_DX;
  const { rods, x0, x1 } = spec;
  const spans: [number, number][] = [];
  if (spec.left !== 'end') spans.push(rods.length ? [x0, rods[0] - p.HW + p.OVERLAP] : [x0, x1]);
  rods.slice(1).forEach((b, i) => spans.push([rods[i] + p.HW - p.OVERLAP, b - p.HW + p.OVERLAP]));
  if (spec.right !== 'end' && rods.length) spans.push([rods[rods.length - 1] + p.HW - p.OVERLAP, x1]);
  const parts = [...spans.map(([a, b]) => webBar(p, a, b)), ...rods.map((x) => moved(station(p), [x + dx, 0, 0]))];
  if (p.COVE_R > 0) {
    rods.forEach((x, i) => {
      if (i > 0 || spec.left !== 'end') parts.push(cove(p, x + dx - p.HW, -1));
      if (i < rods.length - 1 || spec.right !== 'end') parts.push(cove(p, x + dx + p.HW, +1));
    });
  }
  let body = parts.length > 1 ? booleanMany('fuse', parts[0], parts.slice(1), false) : parts[0];
  if (spec.right === 'knob') body = body.fuse(tongue(p, x1, roofClear, spec.ribs ?? false), { simplify: false });
  if (spec.left === 'socket') body = body.cut(socketVoid(p, x0, fit), { simplify: false });
  const cuts = [...spec.grooves.map((g) => grooveTool(p, g)),
    ...([[x0, spec.left], [x1, spec.right]] as [number, string][]).filter(([, k]) => k === 'socket' || k === 'knob')
      .map(([x]) => grooveTool(p, x)),
    ...notchTools(p, spec.notches ?? [])];
  return cuts.length ? booleanMany('cut', body, cuts) : body.simplify();
}

/** RC coupon(): the coupon pairs assembled at the seam x = 0, laid out as one plate (a compound of 2 x 4 solids). The
 *  pieces' plate offsets are returned for the checks. */
export function keyCoupon(p: RailParams) {
  const reach = p.SEC.length + p.SEC.tip_clear;
  let z = 0;
  const pairs = couponSpecs(p).map((c) => {
    const hz = c.socket.rods.length || c.knob.rods.length ? p.HH : p.SEC.web_h / 2;
    const knob = buildPiece(p, c.knob, { fit: c.fit }), socket = buildPiece(p, c.socket, { fit: c.fit });
    z += hz;
    const offsets = { knob: [0, 0, z] as V3, socket: [reach + p.COUPON.GAP, 0, z] as V3 };
    z += hz + p.COUPON.GAP;
    return { ...c, knobSolid: knob, socketSolid: socket, offsets };
  });
  return pairs;
}

export function buildKeyCoupon(p: RailParams): Shape3D {
  const pairs = keyCoupon(p);
  const plate = pairs.flatMap((c) => [moved(c.knobSolid, c.offsets.knob), moved(c.socketSolid, c.offsets.socket)]);
  for (const c of pairs) { c.knobSolid.delete(); c.socketSolid.delete(); }
  return makeCompound(plate) as unknown as Shape3D;
}

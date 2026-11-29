// scripts/build.py (FB), frame A: end-spine, middle-spine, cuff (the end cap), dot, cb-depth-ring. Same features and
// order of operations as FB's native objects (every Part::Cut / MultiFuse refined); every number from frameParams(D).
import type { Shape3D } from 'replicad';
import { booleanMany, box, chamferWhere, coneY, coneZ, cyl, loop, polygon, profilePlane, rad, Z } from '../../lib/geom.ts';
import type { Segment, V3 } from '../../lib/geom.ts';
import type { FrameParams } from './params.ts';
import { capEdge } from '../../lib/features/capEdge.ts';

const Y: V3 = [0, 1, 0];
const side = (s: number) => (s > 0 ? 1 : -1);

/** FB box(): from (x0, y0, z0) to (x1, y1, z1). */
const box2 = (x0: number, x1: number, y0: number, y1: number, z0: number, z1: number) => box([x1 - x0, y1 - y0, z1 - z0], [x0, y0, z0]);

/** FB rbox(): a box of `dims` centred at `centre`, turned `deg` about `axis` (z or y) through its centre. */
function rbox(dims: V3, centre: V3, deg: number, axis: V3 = Z): Shape3D {
  let b = box(dims, [-dims[0] / 2, -dims[1] / 2, -dims[2] / 2]);
  if (deg) b = b.rotate(deg, [0, 0, 0], axis);
  return b.translate(centre);
}

/** FB radial_box(): a box centred `radius` from the rod axis at `deg` from -y (positive toward +x); local x
 *  tangential, local y radial. */
function radialBox(p: FrameParams, dims: V3, radius: number, deg: number, zMid: number): Shape3D {
  const a = rad(deg);
  return rbox(dims, [radius * Math.sin(a), p.AXIS_Y - radius * Math.cos(a), zMid], deg);
}

/** FB seat_lands(): two flat lands tangent to the true rod at +-30 deg; the cradle between them is relieved. */
const seatLands = (p: FrameParams, z0: number, z1: number) =>
  [1, -1].map((s) => radialBox(p, [p.LAND_W, 0.8, z1 - z0], p.LAND_R + 0.4, s * p.LAND_ANGLE, (z0 + z1) / 2));

/** FB front_rounds(): R1.5 rounds where the side faces meet the cradle (a block minus a rod, per side). */
function frontRounds(p: FrameParams, z0: number, z1: number): Shape3D[] {
  const r = p.FRONT_ROUND_R, cx = p.HW - r;
  const cy = p.AXIS_Y - Math.sqrt((p.CRADLE_R + r) ** 2 - cx ** 2);
  return [1, -1].map((s) => {
    const [xa, xb] = [s * (cx - 0.9), s * (p.HW + 0.5)].sort((a, b) => a - b);
    return box2(xa, xb, cy, p.AXIS_Y - 5, z0, z1).cut(cyl(r, z1 - z0 + 2, [s * cx, cy, z0 - 1], Z));
  });
}

/** FB end_face_refinements(): R2 side corners and the 1 mm cradle chamfer at an exposed end face. */
function endFaceRefinements(p: FrameParams, zFace: number, outward: 1 | -1): Shape3D[] {
  const r = p.END_CORNER_R, c = p.CRADLE_CHAMFER, zc = zFace - outward * r;
  const out = [1, -1].map((s) => {
    const [xa, xb] = [s * (p.HW - r), s * (p.HW + 0.5)].sort((a, b) => a - b);
    const [za, zb] = [zc, zFace + outward * 0.5].sort((a, b) => a - b);
    return box2(xa, xb, -1, p.AXIS_Y, za, zb).cut(cyl(r, p.AXIS_Y + 1 + 2, [s * (p.HW - r), -2, zc], Y));
  });
  const big = p.CRADLE_R + c + 0.5;
  out.push(outward > 0 ? coneZ(p.CRADLE_R, big, c + 0.5, [0, p.AXIS_Y, zFace - c])
    : coneZ(big, p.CRADLE_R, c + 0.5, [0, p.AXIS_Y, zFace - 0.5]));
  return out;
}

/** FB support_hole(): the printed Ø5.9 screw hole (vertical in print, the rod's drill template) and its 0.4 x 45-deg
 *  chamfer at the wall face (the bed). */
function supportHole(p: FrameParams, z: number): Shape3D[] {
  const r = p.SUPPORT_HOLE_PRINT_D / 2, c = p.SUPPORT_HOLE_CHAMFER;
  return [cyl(r, p.SPINE_BLOCK_Y + 1 - (p.SUPPORT_BACK_Y - 1), [0, p.SUPPORT_BACK_Y - 1, z], Y),
    coneY(r + c + 0.5, r, c + 0.5, [0, p.SUPPORT_BACK_Y - 0.5, z])];
}

/** The END support: ledge, flat sides with the cap's two detent grooves, flat wall face, the printed screw hole. */
export function buildEndSpine(p: FrameParams): Shape3D {
  const blank = box2(-p.HW, p.HW, p.SUPPORT_BACK_Y, p.SPINE_BLOCK_Y, p.END_FREE_Z, 0);
  const z0 = p.END_FREE_Z - 1;
  const cradle = cyl(p.CRADLE_R, -p.LEDGE_T - z0, [0, p.AXIS_Y, z0], Z);
  let body = booleanMany('fuse', blank.cut(cradle), seatLands(p, p.END_FREE_Z, -p.LEDGE_T));
  body = booleanMany('cut', body, [...frontRounds(p, p.END_FREE_Z - 1, p.END_ROUND_TOP_Z), ...endFaceRefinements(p, p.END_FREE_Z, -1)]);
  const tools = supportHole(p, p.END_HOLE_Z);
  const edge = p.GROOVE_DEPTH * Math.SQRT2;
  for (const s of [1, -1]) {
    // 90-deg V-groove 0.5 further from the ledge than the cap's ridge: the finger preload pulls the cap onto the ledge
    tools.push(rbox([edge, p.GROOVE_Y1 - p.GROOVE_Y0, edge], [s * p.HW, (p.GROOVE_Y0 + p.GROOVE_Y1) / 2, p.GROOVE_Z], 45, Y));
  }
  return booleanMany('cut', body, tools);
}

/** The MIDDLE support: flat sides, flat wall face, the printed screw hole at z 0. */
export function buildMiddleSpine(p: FrameParams): Shape3D {
  const blank = box2(-p.HW, p.HW, p.SUPPORT_BACK_Y, p.SPINE_BLOCK_Y, p.MID_BOTTOM_Z, p.MID_TOP_Z);
  const cradle = cyl(p.CRADLE_R, p.MID_TOP_Z - p.MID_BOTTOM_Z + 2, [0, p.AXIS_Y, p.MID_BOTTOM_Z - 1], Z);
  const body = booleanMany('fuse', blank.cut(cradle), seatLands(p, p.MID_BOTTOM_Z, p.MID_TOP_Z));
  return booleanMany('cut', body, [...frontRounds(p, p.MID_BOTTOM_Z - 1, p.MID_TOP_Z + 1),
    ...endFaceRefinements(p, p.MID_TOP_Z, 1), ...endFaceRefinements(p, p.MID_BOTTOM_Z, -1), ...supportHole(p, 0)]);
}

/** The end cap Ø(D + 5) x 33, printed closed end down: the mouth chamfer, the end-face edge (R1.5 to 45 deg, then a
 *  45-deg run-out), the bore with its lead-in, the spine slot, two flexure slits, two detent ridges on the fingers. */
export function buildCuff(p: FrameParams): Shape3D {
  const R = p.CUFF_D / 2;
  let outer = cyl(R, p.CUFF_H, [0, p.AXIS_Y, p.CUFF_MOUTH_Z], Z);
  outer = chamferWhere(outer, p.CUFF_MOUTH_CHAMFER, (b) => b.zMax < p.CUFF_MOUTH_Z + 1e-6 && b.xLen > 20, 'CuffMouthChamfer');
  // FB cuts the shared end-face edge (src/lib/features/capEdge.ts, the band cap's too) with a revolved cutter: the round,
  // then the run-out line on past the face (through (faceR, top) to (faceR - 0.5, top + 0.5)).
  const zt = p.CUFF_TOP_Z, e = capEdge(R, zt, p.CUFF_EDGE_R), b = e.faceR;
  const segs: Segment[] = [[[R + 0.5, e.side[1]], e.side], [e.side, e.mid, e.end], [e.end, [b - 0.5, zt + 0.5]],
    [[b - 0.5, zt + 0.5], [R + 0.5, zt + 0.5]], [[R + 0.5, zt + 0.5], [R + 0.5, e.side[1]]]];
  const base: V3 = [0, p.AXIS_Y, 0];
  const cutter = loop(segs).sketchOnPlane(profilePlane(base, [1, 0, 0], Z)).revolve(Z, { origin: base }) as Shape3D;
  const rounded = outer.cut(cutter);
  const rb = p.CUFF_BORE_D / 2;
  const tools: Shape3D[] = [cyl(rb, 50, [0, p.AXIS_Y, -50], Z),
    box2(-p.CUFF_SLOT_HALF, p.CUFF_SLOT_HALF, -1, p.AXIS_Y, -50, 0),
    coneZ(rb + p.CUFF_LEADIN + 0.2, rb, p.CUFF_LEADIN + 0.2, [0, p.AXIS_Y, p.CUFF_MOUTH_Z - 0.2])];
  for (const s of [1, -1]) {
    tools.push(radialBox(p, [p.SLIT_W, 4.0, p.SLIT_TOP_Z + 40], p.SLIT_R, s * p.SLIT_ANGLE, (p.SLIT_TOP_Z - 40) / 2));
  }
  const body = booleanMany('cut', rounded, tools);
  const tip = p.CUFF_SLOT_HALF - p.RIDGE_H, rbase = p.CUFF_SLOT_HALF + 0.2, half = rbase - tip;
  const ridges = [1, -1].map((s) => polygon([[side(s) * rbase, p.DETENT_Z - half], [side(s) * tip, p.DETENT_Z],
    [side(s) * rbase, p.DETENT_Z + half]], [0, p.RIDGE_Y1, 0], [1, 0, 0], Z, p.RIDGE_Y1 - p.RIDGE_Y0));
  return booleanMany('fuse', body, ridges);
}

/** The optional cover dot for the Ø11 counterbore: Ø10.9, three 0.12 crush ribs along the rod, its top the rod's crown. */
export function buildDot(p: FrameParams): Shape3D {
  const y0 = p.DOT_BOTTOM_Y, y1 = p.CROWN_Y + 1;
  const rc = p.DOT_D / 2 + p.DOT_RIB_H - 0.21;
  const ribs = [0, 1, 2].map((k) => {
    const phi = 120 * k;
    return rbox([p.DOT_RIB_W, y1 - y0 - 0.6, 0.42], [rc * Math.sin(rad(phi)), (y0 + 0.6 + y1) / 2, rc * Math.cos(rad(phi))], phi, Y);
  });
  const ribbed = booleanMany('fuse', cyl(p.DOT_D / 2, y1 - y0, [0, y0, 0], Y), ribs);
  return ribbed.intersect(cyl(p.R, 30, [0, p.AXIS_Y, -15], Z));
}

/** The counterbore depth ring Ø16 x 15 on the rod crown: the DIN 705 collar stops on it. */
export function buildDepthRing(p: FrameParams): Shape3D {
  const ri = p.CB_D / 2 + 0.3;
  return cyl(p.CB_COLLAR_D / 2, p.CB_RING_L, [0, p.CROWN_Y, 0], Y).cut(cyl(ri, p.CB_RING_L + 0.2, [0, p.CROWN_Y - 0.1, 0], Y));
}

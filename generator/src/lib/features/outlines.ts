// The clamp outlines in the x-z plane (looking along the bolts), each with a 45-degree print foot so the part prints
// upright on its bed flat without supports: nothing faces down at less than 45 deg.
//   band          W.band_segments(): a rounded rectangle (R8 corners) whose two bed corners run out at 45 deg below
//                 their R8 (the end caps' edge trick). The band fronts and covers.
//   support-free  ACC support_free_outline_segments(): the round Ø46 clamp disc above, a flat bed foot below: the flat,
//                 a short vertical skirt, an R4 concave blend and a 45-deg flank tangent to the disc. The hook clamp
//                 front and cover.
// Both are closed loops of lines and three-point arcs, counter-clockwise from the bed, extruded along -y.
import { extrudeProfile } from '../geom.ts';
import type { Segment, V2 } from '../geom.ts';
import type { Shape3D } from 'replicad';

/** W.band_segments(): half width a, half height b (along z), corner radius r; bed at z = -b. */
export function bandSegments(a: number, b: number, r: number): Segment[] {
  const q = r / Math.SQRT2;
  const c22 = r * Math.cos(Math.PI / 8), s22 = r * Math.sin(Math.PI / 8);
  const p45: V2 = [a - r + q, -b + r - q];          // (20.657, -11.657) at 22: the bed-side R8 at 45 deg
  const bed: V2 = [p45[0] - (p45[1] + b), -b];      // (18.314, -14): its 45 deg run-out meets the bed
  const m = (pt: V2): V2 => [-pt[0], pt[1]];
  return [[bed, p45], [p45, [a - r + c22, -b + r - s22], [a, -b + r]], [[a, -b + r], [a, b - r]],
    [[a, b - r], [a - r + q, b - r + q], [a - r, b]], [[a - r, b], m([a - r, b])],
    [m([a - r, b]), m([a - r + q, b - r + q]), m([a, b - r])], [m([a, b - r]), m([a, -b + r])],
    [m([a, -b + r]), m([a - r + c22, -b + r - s22]), m(p45)], [m(p45), m(bed)], [m(bed), bed]];
}

export interface SupportFreeOutline { radius: number; flatHalfWidth: number; bottomZ: number; blend: number }

/** The vertical skirt height between the bed flat and the R4 blend: positive, or the 45-deg flank (with its blend)
 *  would run below the bed and the outline breaks. 0.816 at Ø46 / 24 flat. */
export function skirtHeight(c: SupportFreeOutline): number {
  const t = c.radius / Math.SQRT2, centreX = c.flatHalfWidth + c.blend;
  return centreX - 2 * t - c.blend * Math.SQRT2 - c.bottomZ;
}

/** ACC support_free_outline_segments(): flat x = +-flatHalfWidth at z = bottomZ (sharp bed edge), vertical skirt,
 *  R(blend) concave blend, tangent 45-deg flank, the disc arc over the top. */
export function supportFreeSegments(c: SupportFreeOutline): Segment[] {
  if (!(skirtHeight(c) > 1e-6)) throw new Error(`support-free outline: no skirt (${skirtHeight(c).toFixed(3)}) at R${c.radius}`);
  const r = c.radius, half = c.flatHalfWidth, blend = c.blend;
  const t = r / Math.sqrt(2);
  const centreX = half + blend;
  const skirtZ = centreX - 2 * t - blend * Math.sqrt(2);
  const tangent: V2 = [centreX - blend / Math.sqrt(2), skirtZ + blend / Math.sqrt(2)];
  const mid: V2 = [centreX - blend * Math.cos(Math.PI / 8), skirtZ + blend * Math.sin(Math.PI / 8)];
  return [[[-half, c.bottomZ], [half, c.bottomZ]],
    [[half, c.bottomZ], [half, skirtZ]],
    [[half, skirtZ], mid, tangent], [tangent, [t, -t]],
    [[t, -t], [0, r], [-t, -t]],
    [[-t, -t], [-tangent[0], tangent[1]]],
    [[-tangent[0], tangent[1]], [-mid[0], mid[1]], [-half, skirtZ]],
    [[-half, skirtZ], [-half, c.bottomZ]]];
}

/** The outline prism from y to y + depth (profile on the x-z plane at y + depth, normal -y), as W.band_outline()
 *  and ACC upright_outline(). */
export const outlinePrism = (segments: Segment[], y: number, depth: number): Shape3D =>
  extrudeProfile(segments, [0, y + depth, 0], [1, 0, 0], [0, 0, 1], depth);

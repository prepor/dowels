// W build(): the nut-pocket coupon, one specimen per grip (boss, neck, notched foot, the shared M4 pocket), as one
// compound of separate solids.
import { makeCompound } from 'replicad';
import type { Shape3D } from 'replicad';
import { booleanMany, box, cyl } from '../../lib/geom.ts';
import { nutPocketsM4 } from '../../lib/features/nutPocketM4.ts';
import type { NutCouponParams } from './params.ts';

/** Specimen i (0-based): grip GRIPS[i], i + 1 notches (`notches` overrides, for the negative). */
export function buildSpecimen(p: NutCouponParams, i: number, notches = i + 1): Shape3D {
  const x = p.xs[i], { halfW: tw, reach, h: th } = p.TAB, { w: nw, d: nd, pitch } = p.NOTCH;
  const boss = cyl(p.BOSS_R, p.ROOF_Y + p.SHOULDER - p.WALL_Y, [x, p.WALL_Y, 0]);
  const neck = cyl(p.NECK_R, p.ENTRY_Y - p.WALL_Y, [x, p.WALL_Y, 0]);
  const tabZ0 = -p.BOSS_R - reach;
  const foot = box([2 * tw, th, reach + 2], [x - tw, p.WALL_Y, tabZ0]);
  let body = booleanMany('fuse', boss, [neck, foot]);
  const tools = Array.from({ length: notches }, (_, j) => box([nw, th + 0.2, nd], [x + (j - (notches - 1) / 2) * pitch - nw / 2, p.WALL_Y - 0.1, tabZ0 - 0.1]));
  body = booleanMany('cut', body, tools);
  return nutPocketsM4(body, [x], p.WALL_Y, p.ROOF_Y, p.ENTRY_Y, p.GRIPS[i]);
}

export function buildNutCoupon(p: NutCouponParams): Shape3D {
  return makeCompound(p.GRIPS.map((_, i) => buildSpecimen(p, i))) as unknown as Shape3D;
}

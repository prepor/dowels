// The nut-pocket coupon (scripts/wall_clamp.py, W: COUPON_*): the band support's captive M4 pocket at four crush-rib
// grips, one specimen each, notched 1..4, in the band support's own frame (mouth on the wall face, roof at Y 9.1, the
// bolt's entry face = the support's room face). Every number from bandParams(D, fits); D = 22 reproduces FreeCAD.
import { bandParams } from '../band/params.ts';
import type { Fits } from '../../lib/fits.ts';
import { NP } from '../../lib/features/constants.ts';

export type NutCouponParams = ReturnType<typeof nutCouponParams>;

export function nutCouponParams(rodDiameter = 22, fitOverrides: Partial<Fits> = {}, options: { grips?: number[] } = {}) {
  const band = bandParams(rodDiameter, fitOverrides);
  const GRIPS = options.grips ?? [...NP.COUPON_GRIPS];   // W/NP.NUT_GRIP_COUPON 0.3 / 0.5 / 0.8 / 1.1 (notches 1..4)
  if (!GRIPS.length || GRIPS.some((g) => !(g > 0 && g < NP.NUT_AF / 2 - 1))) throw new Error(`coupon grips ${GRIPS}: 0 .. 2.5`);
  const PITCH = 18.0;                          // W.COUPON_PITCH: specimen spacing along x
  const BOSS_R = 7.0;                          // W: Ø14 boss, 2.9 outside the hex corners (the support's >= 2.8)
  const NECK_R = 4.6, SHOULDER = 1.0;          // W: a Ø9.2 neck above the roof (+1.0) carries the bolt hole and countersink
  const TAB = { halfW: 4.5, reach: 5.0, h: 3.0 };   // W.COUPON_TAB: the label foot
  const NOTCH = { w: 0.8, d: 1.5, pitch: 1.6 };     // W.COUPON_NOTCH
  const xs = GRIPS.map((_, i) => (i - (GRIPS.length - 1) / 2) * PITCH);
  return { D: band.D, fits: band.fits, band, WALL_Y: band.WALL_Y, ROOF_Y: band.ROOF_Y, ENTRY_Y: band.SUP_FRONT, GRIPS,
    PITCH, BOSS_R, NECK_R, SHOULDER, TAB, NOTCH, xs,
    production: GRIPS.findIndex((g) => Math.abs(g - band.fits.nutGrip) < 1e-9) };
}

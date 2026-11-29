// The shared clamp owns the seam; these are the matching accessory plate dimensions.
import { HOOK_IF, HEAD_RECESS_R } from '../../lib/features/constants.ts';
import { hookClampParams } from '../hookClamp/params.ts';
import type { Fits } from '../../lib/fits.ts';
const clamp = hookClampParams();
export const PLATE = {
  sideGap: .3,
  half: clamp.COVER_SEAM_HALF - .3,
  back: HOOK_IF.FACE_Y + HOOK_IF.TONGUE_BACK_GAP,
  thickness: clamp.COVER_T - HOOK_IF.TONGUE_BACK_GAP,
  front: HOOK_IF.FACE_Y + clamp.COVER_T,
} as const;
export function minimumRod(fits: Fits) {
  return clamp.D + 2 * (PLATE.half + HEAD_RECESS_R + fits.coverPlugCrush - clamp.BOLT_X);
}

export function plugClearance(p:{D:number;fits:Fits}) { return (p.D-minimumRod(p.fits))/2; }
export function plugWarnings(p:{D:number;fits:Fits}) {
  const gap=plugClearance(p);
  return gap>=-1e-8&&gap<PLATE.sideGap-1e-8?
    [`CAD plug removal clearance ${gap.toFixed(3)} mm is below the ${PLATE.sideGap} mm clearance screen, with no CAD overlap. A coupon-proven loose printer fit is accepted.`]:[];
}

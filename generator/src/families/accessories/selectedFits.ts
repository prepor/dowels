// The accessories' fits: the shared accepted ranges (src/lib/fits.ts, from the calibration coupons) and two geometric
// sanity limits of this family's builders. The shared validator accepts
// every coupon-reachable value itself, so the hook clamp is built with the selected fits directly.
import { CALIBRATION_ADVICE, FITS, fitWarnings, fitsWith } from '../../lib/fits.ts';
import type { Fits } from '../../lib/fits.ts';
import { HOOK_IF, FLANK_NORMAL, HEAD_RECESS_R, PLUG } from '../../lib/features/constants.ts';
import { validateCalibratedFits } from './calibrationParams.ts';
import { hookClampParams } from '../hookClamp/params.ts';

export function selectedFits(overrides:Partial<Fits>={}):Fits {
  const f={...FITS,...overrides};
  if(!Object.values(f).every(Number.isFinite))throw new Error('Fits must be finite');
  validateCalibratedFits(f);
  fitsWith(f);
  const front=HOOK_IF.FRONT_HALF-HOOK_IF.TONGUE_BACK_GAP*FLANK_NORMAL[1]/FLANK_NORMAL[0]-f.dovetail/FLANK_NORMAL[0];
  if(front<=0)throw new Error('Dovetail fit collapses the tongue front: invalid geometry');
  if(HEAD_RECESS_R+f.coverPlugCrush-PLUG.RIB_R<=0)throw new Error('Plug fit collapses the rib placement: invalid geometry');
  return f;
}
export const calibrationAdvice=CALIBRATION_ADVICE;
export const selectedFitWarnings=(f:Fits):string[]=>fitWarnings(f);
/** The hook clamp at these (bounded) fits: hookClampParams itself, after the coupon-range check with its message. */
export function selectedClampParams(D:number,fits:Fits) {
  validateCalibratedFits(fits);
  return hookClampParams(D,fits);
}

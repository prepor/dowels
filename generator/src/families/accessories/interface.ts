// One local back-plate feature for all hooks/holders (only they use it, so it stays here); the shared library provides
// the tongue (every fit) and the nut.
// Legacy coordinates, as hookInterface.ts. Do not duplicate the tongue or M3 geometry here.
import { box, cyl } from '../../lib/geom.ts';
import { m3CaptiveNut, tongue, tongueFitAllowance } from '../../lib/features/hookInterface.ts';
import { HOOK_IF } from '../../lib/features/constants.ts';
import { CALIBRATED_FITS, requireCalibrated } from './calibrationParams.ts';
import { PLATE } from './interfaceParams.ts';
export function backPlate() {
  return box([2*PLATE.half, PLATE.thickness, HOOK_IF.HEIGHT], [-PLATE.half, PLATE.back, HOOK_IF.Z0])
    .intersect(cyl(HOOK_IF.TONGUE_ARC_R, PLATE.thickness, [0, PLATE.back, 0]));
}
/** The shared tongue (positive fits included), after the coupon-range check with its message. */
export function selectedTongue(fit:number) {
  requireCalibrated('Dovetail fit',fit,CALIBRATED_FITS.dovetail);
  return tongue(fit);
}
export const selectedTongueAllowance=(fit:number)=>(requireCalibrated('Dovetail fit',fit,CALIBRATED_FITS.dovetail),tongueFitAllowance(fit));
export function hookBase(fit: number) { return m3CaptiveNut(selectedTongue(fit).fuse(backPlate())).body; }

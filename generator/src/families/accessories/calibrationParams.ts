// One source for coupon seeds, steps and the production fit envelope: kept in src/lib/calibrationParams.ts (the
// definitions) and src/lib/fits.ts (the seeds, the ranges, FIT_QUALIFIED). Never extend this envelope by
// recursively centring another coupon on a previously selected extreme.
import { CALIBRATED_FITS, CALIBRATION_SEEDS, FIT_QUALIFIED } from '../../lib/fits.ts';
import type { Fits } from '../../lib/fits.ts';
import { ringGripShift } from './holderParams.ts';
export { CALIBRATED_FITS, CALIBRATION_SEEDS, FIT_OFFSETS, GRIP_OFFSETS } from '../../lib/fits.ts';

export const RING_RANGE = { itemDiameter:[FIT_QUALIFIED.ringItemDiameter.min,FIT_QUALIFIED.ringItemDiameter.max],
  preload:[FIT_QUALIFIED.ringPreload.min,FIT_QUALIFIED.ringPreload.max],
  opening:[FIT_QUALIFIED.ringOpening.min,FIT_QUALIFIED.ringOpening.max] } as const;
export function requireCalibrated(name:string,value:number,r:{min:number;max:number}) {
  if(!Number.isFinite(value)||value<r.min-1e-9||value>r.max+1e-9)
    throw new Error(`${name} ${value} is outside the calibration coupon reachable range ${r.min.toFixed(3)}..${r.max.toFixed(3)} mm/side; geometry beyond this bounded fit allowance is not accepted`);
}
export function validateCalibratedFits(f:Pick<Fits,'dovetail'|'coverPlugCrush'>) {
  requireCalibrated('Dovetail fit',f.dovetail,CALIBRATED_FITS.dovetail);
  requireCalibrated('Cover plug grip',f.coverPlugCrush,CALIBRATED_FITS.coverPlugCrush);
}
/** The calibration bands a side at this item: CALIBRATED_FITS carried relative to the rule (0 shift from Ø35 up). */
export function ringCalibrated(itemDiameter:number) {
  const s=ringGripShift(itemDiameter),{preload:p,opening:o}=CALIBRATED_FITS;
  const e=s.preload||s.opening?1e-6:0;              // (below Ø35: +-1 µm, the page keeps bore and mouth to the micrometre)
  return { preload:{min:p.min+s.preload-e,max:p.max+s.preload+e}, opening:{min:o.min+s.opening-e,max:o.max+s.opening+e} };
}
export function validateRingFit(bore:number,mouth:number,itemDiameter:number) {
  if(![bore,mouth,itemDiameter].every(Number.isFinite)||mouth<=0||bore<=mouth||itemDiameter<=0)
    throw new Error('Ring geometry requires 0 < mouth < bore and a positive itemDiameter diameter');
  const band=ringCalibrated(itemDiameter);
  requireCalibrated('Ring bore preload',(itemDiameter-bore)/2,band.preload);
  requireCalibrated('Ring mouth opening',(itemDiameter-mouth)/2,band.opening);
}

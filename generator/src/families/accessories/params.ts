import { FITS } from '../../lib/fits.ts';
import type { Fits } from '../../lib/fits.ts';
import { rodFrame } from '../../lib/rod.ts';
import { HOOK_IF, FLANK_NORMAL } from '../../lib/features/constants.ts';
import { selectedFits, selectedFitWarnings, selectedClampParams, calibrationAdvice } from './selectedFits.ts';
import { validateCalibratedFits, validateRingFit } from './calibrationParams.ts';
export { RING_RANGE } from './calibrationParams.ts';
import { plugWarnings } from './interfaceParams.ts';
import { PLATE } from './interfaceParams.ts';
import { uDimensions, ringDimensions, ringQualified, ringRetarget, ringSection, U_DEFAULTS, U_RANGES, RING_DEFAULTS, RING_RANGES,
  RING_FULL_FROM } from './holderParams.ts';
import type { UDimensions } from './holderParams.ts';
export * from './holderParams.ts';

export type HookKind = 'j' | 'horn' | 'soft';
export const ROOT_STRESS_LIMIT_MPA = 7; // 5 kg nominal beam screen; accepts the existing Soft J 55 (6.77 MPa).
export const REACH_RANGE = { min: 35, max: 55 } as const;
/** UI parameters: D is an installation datum only, so do not show a rod slider for these prints. Their print-pose
 * geometry is independent of D; assembled compatibility starts at Ø19.0 with the current cover plugs. */
export const PARAMETERS = {
  hooks: {reach:{default:35,...REACH_RANGE,unit:'mm'},rootStressLimitMPa:ROOT_STRESS_LIMIT_MPA},
  ring: { defaults: RING_DEFAULTS, ranges: RING_RANGES },
  u: { defaults: U_DEFAULTS, ranges: U_RANGES },
} as const;
const { min: RING_MIN, max: RING_MAX } = RING_RANGES.itemDiameter;
/** The fit band the CAD checks qualify at this item (holderParams ringQualified: the full section's from Ø35 up, the rule's below). */
const bandText=(itemDiameter:number,v:number)=>v.toFixed(itemDiameter<RING_FULL_FROM?3:2);
export function ringRangeReason(bore:number,mouth:number,itemDiameter:number):string|null {
  if(![bore,mouth,itemDiameter].every(Number.isFinite))return 'Ring dimensions must be finite numbers';
  const preload=(itemDiameter-bore)/2,opening=(itemDiameter-mouth)/2;
  if(itemDiameter<RING_MIN-1e-9||itemDiameter>RING_MAX+1e-9)return `Item diameter outside ${RING_MIN}..${RING_MAX} mm qualified envelope`;
  const q=ringQualified(itemDiameter),f=(v:number)=>bandText(itemDiameter,v);
  if(preload<q.preload.min-1e-9||preload>q.preload.max+1e-9)return `Bore requires ${f(q.preload.min)}..${f(q.preload.max)} mm preload per side: coupon grip / 0.5% hold strain`;
  if(opening<q.opening.min-1e-9||opening>q.opening.max+1e-9)return `Mouth requires ${f(q.opening.min)}..${f(q.opening.max)} mm opening per arm: coupon grip / 80 N insertion / 1.5% snap strain`;
  return null;
}
/** Advisory only: fit calibration compensates print error, so CAD screen failures do not reject a selection. */
export function ringWarnings(bore:number,mouth:number,itemDiameter:number):string[] {
  const preload=(itemDiameter-bore)/2,opening=(itemDiameter-mouth)/2,out:string[]=[];
  if(itemDiameter<RING_MIN-1e-9||itemDiameter>RING_MAX+1e-9)out.push(`Item diameter ${itemDiameter} mm is outside the CAD load/contact qualification at ${RING_MIN}..${RING_MAX} mm`);
  const q=ringQualified(itemDiameter),f=(v:number)=>bandText(itemDiameter,v);
  if(preload<q.preload.min-1e-9)out.push(`CAD preload ${preload.toFixed(3)} mm/side is below the ${f(q.preload.min)} mm grip screen; retention/hug may be insufficient in CAD`);
  if(preload>q.preload.max+1e-9)out.push(`CAD preload ${preload.toFixed(3)} mm/side exceeds the ${f(q.preload.max)} mm qualified envelope for the 0.5% sustained-strain screen`);
  if(opening<q.opening.min-1e-9)out.push(`CAD opening ${opening.toFixed(3)} mm/arm is below the ${f(q.opening.min)} mm retention screen`);
  if(opening>q.opening.max+1e-9)out.push(`CAD opening ${opening.toFixed(3)} mm/arm exceeds the ${f(q.opening.max)} mm qualified envelope for 80 N push-in / 1.5% snap strain`);
  return out.map(s=>`${s}. ${calibrationAdvice}`);
}
export interface Options extends Partial<UDimensions> { reach?: number; bore?: number; mouth?: number; itemDiameter?: number; ringReach?: number; ringHeight?: number }
export function accessoryParams(D = 22, fits: Partial<Fits> = {}, options: Options = {}) {
  const frame = rodFrame(D);
  const reach = options.reach ?? 35;
  if (!Number.isFinite(reach) || reach < REACH_RANGE.min || reach > REACH_RANGE.max)
    throw new Error('Hook reach outside 35..55 mm: 7 MPa root-stress screen at 5 kg; shorter profiles not qualified');
  // The ring: options (the local sweeps' corners) over the fits (Fits.ringItemDiameter / ringBore / ringMouth, the page). A
  // changed itemDiameter alone keeps the chosen fit a side relative to the rule (holderParams ringRetarget: from Ø35 to 40
  // the same preload / opening, as before) unless explicit bore/mouth fits override it.
  const itemDiameter = options.itemDiameter ?? fits.ringItemDiameter ?? FITS.ringItemDiameter;
  const fitDiameter = fits.ringItemDiameter ?? FITS.ringItemDiameter;
  const fitBore = fits.ringBore ?? FITS.ringBore, fitMouth = fits.ringMouth ?? FITS.ringMouth;
  const full = !(itemDiameter < RING_FULL_FROM) && !(fitDiameter < RING_FULL_FROM);
  const moved = full ? { bore: itemDiameter - (fitDiameter - fitBore), mouth: itemDiameter - (fitDiameter - fitMouth) }
    : ringRetarget(fitDiameter, fitBore, fitMouth, itemDiameter);
  const bore = options.bore ?? moved.bore;
  const mouth = options.mouth ?? moved.mouth;
  validateRingFit(bore,mouth,itemDiameter);
  const u = uDimensions(options), ring = ringDimensions(itemDiameter, bore, options.ringReach, options.ringHeight);
  const chosen=selectedFits({...fits,ringItemDiameter:itemDiameter,ringBore:bore,ringMouth:mouth});
  const warnings=[...selectedFitWarnings(chosen),...ringWarnings(bore,mouth,itemDiameter),...plugWarnings({D,fits:chosen})];
  const stress=rootStress(reach,chosen.dovetail).stressMPa;
  if(stress>ROOT_STRESS_LIMIT_MPA)warnings.push(`CAD root stress ${stress.toFixed(3)} MPa exceeds ${ROOT_STRESS_LIMIT_MPA} MPa at 5 kg. ${calibrationAdvice}`);
  return { D, fits: chosen, reach, bore, mouth, itemDiameter, u, ring, warnings,
    // Explicit: receiver floor = saddle bore + 4.85 web; hook interface follows that floor without scaling.
    DY: selectedClampParams(D, chosen).DY,
    WALL_Y: frame.WALL_Y,
    BOLT_X: frame.BOLT_X,
  };
}
export type AccessoryParams = ReturnType<typeof accessoryParams>;

/** Exact Green-theorem properties of the unchanged tongue+plate section above each arm root. A coarse-to-fine
 * section sweep verified this governs throughout the offered reach interval. No load rating. */
export function rootStress(reach:number,fit=-.05) {
  const slope=(HOOK_IF.REAR_HALF-HOOK_IF.FRONT_HALF)/(HOOK_IF.FACE_Y-HOOK_IF.FLOOR_Y);
  const inset=fit/FLANK_NORMAL[0]+slope*HOOK_IF.TONGUE_BACK_GAP;
  const a=HOOK_IF.REAR_HALF-inset,b=HOOK_IF.FRONT_HALF-inset,y=HOOK_IF.FLOOR_Y+HOOK_IF.TONGUE_BACK_GAP;
  const {half:w,back,front}=PLATE;
  const pts=[[-a,y],[a,y],[b,back],[w,back],[w,front],[-w,front],[-w,back],[-b,back]];
  let area=0,my=0,iy=0;
  for(let i=0;i<pts.length;i++) {
    const [x,y]=pts[i],[u,v]=pts[(i+1)%pts.length],c=x*v-u*y;
    area+=c/2;my+=(y+v)*c/6;iy+=(y*y+y*v+v*v)*c/12;
  }
  const cy=my/area,I=iy-area*cy*cy;
  return {stressMPa:49.05*reach*(PLATE.front-cy)/I,area,centroidY:cy,inertia:I,limitMPa:ROOT_STRESS_LIMIT_MPA};
}

export function validateAccessorySelection(p:AccessoryParams) {
  validateCalibratedFits(p.fits);
  validateRingFit(p.bore,p.mouth,p.itemDiameter);
  uDimensions(p.u);
  const ring = ringDimensions(p.itemDiameter,p.bore,p.ring.reach,p.ring.height);
  // the section first: a wrong section also moves the extension, which would hide the cause
  const rule = ringSection(p.itemDiameter);
  if(Object.entries(rule).some(([k,v])=>p.ring.section?.[k as keyof typeof rule]!==v))
    throw new Error(`Ring section is not the rule's for a Ø${p.itemDiameter} mm item (holderParams ringSection)`);
  if(Math.abs(ring.extension-p.ring.extension)>1e-9)throw new Error('Ring extension does not match the requested reach');
}

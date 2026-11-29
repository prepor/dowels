// The fit settings: every value that a printer prints differently, as one named parameter each. The defaults are
// Andrey's coupon results (../../../AGENTS.md, the project's: "Fits on the printer", README "Fits" and "Calibration prints");
// another printer finds its own values with the same coupons (the generator's library builds them, src/families/
// calibration; the page does not offer them).
//
// Two ranges per fit:
//   FIT_QUALIFIED  the CAD qualification band: the values the CAD checks were designed around (a snug slide with no
//                  positive clearance, a real plug interference, the ring's grip and strain screens). Outside it a
//                  value is still accepted, with a warning (fitWarnings): fits compensate a printer's error, so a value
//                  the coupon proved is right for that printer even when the CAD screen says otherwise.
//   FIT_RANGES     what the generator accepts: for the calibrated fits exactly what the calibration coupons can offer
//                  (src/lib/calibrationParams.ts, the one source; it can't widen itself), for the others the coupon's
//                  own range. Outside it a value is refused with the reason (fitsWith throws).
//
// Extension point: a family that needs a new fit adds one field here (its default, the coupon that sets it, its bands)
// and reads it from the `fits` argument of its params(); it never hard-codes it.
import { RING_RANGES, ringGripShift } from '../families/accessories/holderParams.ts';
import { calibratedRanges, calibrationSeeds } from './calibrationParams.ts';
import type { Band, Qualified } from './calibrationParams.ts';
export type { Band, Qualified, Seed } from './calibrationParams.ts';
export { FIT_OFFSETS, GRIP_OFFSETS } from './calibrationParams.ts';

export interface Fits {
  /** Hook dovetail, normal clearance per flank of the hook tongue in the clamp receiver (mm; negative = press fit).
   *  fit-coupon-2: pair 3 (-0.05, three notches) is Andrey's pick. 0 selects pair 4, exact size with two 0.15 mm ramped
   *  flank ribs (scripts/accessories.py HOOK_FLANK_CLEARANCE; the ribs come with 0 automatically). */
  dovetail: number;
  /** M4 nut pocket, radial interference a side of each crush-rib tip with a 7.0 AF nut's flat (mm).
   *  nut-pocket-coupon prints 0.3 / 0.5 / 0.8 / 1.1; 0.5 (two notches) is the production value until Andrey picks
   *  (scripts/nut_pocket.py NUT_GRIP: one number for every part with a captive M4 nut). */
  nutGrip: number;
  /** Cover plugs, radial crush of each plug rib in its Ø7.5 house recess (mm). fit-coupon-2: 0.25, Andrey's pick
   *  (scripts/wall_clamp.py COVER_RIB_CRUSH and scripts/accessories.py COVER_PLUG_CRUSH, both 0.25). From 0.50 the ribs
   *  stand off the plug core and attachment webs join them (src/lib/features/coverPlug.ts). */
  coverPlugCrush: number;
  /** Rail C key, normal clearance per flank of the dovetail tongue in its socket between two rail pieces (mm; negative
   *  = press). scripts/rail_clamp.py FIT -0.05, the maintainer's hook dovetail value (README: chosen for the hook and the
   *  rail dovetail); rail-key-coupon prints 0 / -0.05 / -0.10 and a ribbed 0. Its own number: the joint differs. */
  railKey: number;
  /** The Ring holder's ring: the round item it holds (offered Ø23 .. 40, the holder's design value 35.1), the
   *  ring's bore (itemDiameter - 2 x preload a side; 33.4 = 0.85 preload) and its mouth (itemDiameter - 2 x opening an arm; 27.1 =
   *  4.00). Below Ø35 the rule's preload / opening are smaller (holderParams ringSection), and every band here is carried
   *  a side relative to the rule (ringGripShift). ring calibration coupon: six rings 0.20 a side apart. */
  ringItemDiameter: number;
  ringBore: number;
  ringMouth: number;
}

export const FITS: Readonly<Fits> = Object.freeze({ dovetail: -0.05, nutGrip: 0.5, coverPlugCrush: 0.25, railKey: -0.05,
  ringItemDiameter: 35.1, ringBore: 33.4, ringMouth: 27.1 });

export interface FitBand extends Band { why: string }

/** The CAD qualification band (warn outside). The ring's bore and mouth bands are a side: preload and opening, at the
 *  full section (Ø35 up); at another item, holderParams ringQualified. */
export const FIT_QUALIFIED: Record<keyof Qualified | 'nutGrip' | 'railKey', FitBand> = {
  dovetail: { min: -0.85, max: 0, why: 'no positive clearance on a snug slide (AGENTS.md); 0 = the ribbed exact fit' },
  coverPlugCrush: { min: 0.1, max: 0.45, why: 'W.COVER_RIB_CRUSH_MIN 0.10 (a real interference) .. fit-coupon-2\'s tightest plug' },
  nutGrip: { min: 0.3, max: 1.1, why: 'nut_pocket.py NUT_GRIP_MIN 0.3 (real interference) .. the coupon\'s tightest' },
  railKey: { min: -0.5, max: 0, why: 'no positive clearance on a press fit (AGENTS.md) .. well past the key coupon\'s -0.10' },
  ringItemDiameter: { ...RING_RANGES.itemDiameter },
  ringPreload: { min: 0.8, max: 0.85, why: 'CAD grip / retention (>= 0.80) and the 0.5 % sustained-strain screen (<= 0.85)' },
  ringOpening: { min: 3.95, max: 4.0, why: 'CAD retention (>= 3.95) and the 80 N push-in / 1.5 % snap-strain screen (<= 4.00)' },
};

/** The calibration coupons' three seeds (src/lib/calibrationParams.ts) and every value they can offer. */
export const CALIBRATION_SEEDS = calibrationSeeds(FITS, FIT_QUALIFIED);
export const CALIBRATED_FITS = calibratedRanges(CALIBRATION_SEEDS);

const COUPON_WHY = 'the calibration coupons\' reachable range (every variant of the default, loose and tight seed)';
/** What the generator accepts. ringBore / ringMouth: at the default itemDiameter (fitRange gives them at any itemDiameter). */
export const FIT_RANGES: Record<keyof Fits, FitBand> = {
  dovetail: { ...CALIBRATED_FITS.dovetail, why: `dovetail-coupon variants: ${COUPON_WHY}` },
  nutGrip: { min: 0.3, max: 1.1, why: 'the nut-pocket coupon\'s 0.3 .. 1.1 (nut_pocket.py NUT_GRIP_MIN 0.3: real interference)' },
  coverPlugCrush: { ...CALIBRATED_FITS.coverPlugCrush, why: `cover-plug coupon variants: ${COUPON_WHY}` },
  railKey: { min: -0.5, max: 0, why: 'no positive clearance on a press fit (AGENTS.md) .. well past the key coupon\'s -0.10' },
  ringItemDiameter: { ...CALIBRATED_FITS.itemDiameter, why: RING_RANGES.itemDiameter.why },
  ringBore: { min: FITS.ringItemDiameter - 2 * CALIBRATED_FITS.preload.max, max: FITS.ringItemDiameter - 2 * CALIBRATED_FITS.preload.min,
    why: `itemDiameter - 2 x preload ${CALIBRATED_FITS.preload.min.toFixed(2)} .. ${CALIBRATED_FITS.preload.max.toFixed(2)} a side: ${COUPON_WHY}` },
  ringMouth: { min: FITS.ringItemDiameter - 2 * CALIBRATED_FITS.opening.max, max: FITS.ringItemDiameter - 2 * CALIBRATED_FITS.opening.min,
    why: `itemDiameter - 2 x opening ${CALIBRATED_FITS.opening.min.toFixed(2)} .. ${CALIBRATED_FITS.opening.max.toFixed(2)} an arm: ${COUPON_WHY}` },
};

/** The accepted range of fit `k` at these fits (the ring's bore and mouth follow the itemDiameter and its rule). */
export function fitRange(k: keyof Fits, f: Fits = FITS): FitBand {
  const r = FIT_RANGES[k], s = ringGripShift(f.ringItemDiameter), e = s.preload || s.opening ? 2e-6 : 0;   // (below Ø35: +-1 µm a side)
  if (k === 'ringBore') return { ...r, min: f.ringItemDiameter - 2 * (CALIBRATED_FITS.preload.max + s.preload) - e, max: f.ringItemDiameter - 2 * (CALIBRATED_FITS.preload.min + s.preload) + e };
  if (k === 'ringMouth') return { ...r, min: f.ringItemDiameter - 2 * (CALIBRATED_FITS.opening.max + s.opening) - e, max: f.ringItemDiameter - 2 * (CALIBRATED_FITS.opening.min + s.opening) + e };
  return r;
}

const fmt = (v: number) => String(Math.round(v * 1e4) / 1e4);
/** Why fits `f` are refused ('' when accepted): the first value outside its accepted range. */
export function fitRefusal(f: Fits): string {
  for (const k of Object.keys(FIT_RANGES) as (keyof Fits)[]) {
    const r = fitRange(k, f), v = f[k];
    if (!(v >= r.min - 1e-9 && v <= r.max + 1e-9)) return `fit ${k} = ${v} outside ${fmt(r.min)}..${fmt(r.max)} (${r.why})`;
  }
  if (!(f.ringMouth < f.ringBore)) return `fit ringMouth ${f.ringMouth} must be smaller than the bore ${f.ringBore}`;
  return '';
}

/** The fits with `overrides`, each checked against its accepted range (throws on a value outside it). */
export function fitsWith(overrides: Partial<Fits> = {}): Fits {
  const out = { ...FITS, ...overrides };
  const why = fitRefusal(out);
  if (why) throw new Error(why);
  return out;
}

/** The advice every out-of-band warning carries. */
export const CALIBRATION_ADVICE = 'Accepted for a printer-calibrated fit; it is fine if the coupon proved your printer prints this fit loose. '
  + 'The CAD screen is not a measured printed-part result.';

/** One warning per calibrated fit outside its CAD qualification band (the values are accepted: see FIT_RANGES). */
export function fitWarnings(f: Fits, keys: (keyof Fits)[] = ['dovetail', 'coverPlugCrush']): string[] {
  const out: string[] = [];
  for (const k of keys) {
    if (k === 'dovetail' || k === 'coverPlugCrush') {
      const r = FIT_QUALIFIED[k];
      if (f[k] < r.min - 1e-9 || f[k] > r.max + 1e-9) out.push(`${k} ${f[k]} mm is outside the shared CAD fit screen ${r.min}..${r.max} mm. ${CALIBRATION_ADVICE}`);
    }
  }
  return out;
}

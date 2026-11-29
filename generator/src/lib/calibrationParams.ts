// The calibration coupons' definitions: the one source of the fits the generator accepts (src/lib/fits.ts FIT_RANGES).
// Each coupon prints six variants around a seed (FIT_OFFSETS / GRIP_OFFSETS, loose to tight, 0.20 a step over 1.00, the
// calculated optimum second: AGENTS.md "Coupons must span a wide range"). Three seeds exist: Andrey's values (the
// default) and the loose and tight ends of the CAD qualification band. A printer's pick is any variant of any seed, so
// the accepted range is the extreme variants over the three seeds. The seeds come from the qualification band and the
// defaults, never from an accepted value, so an extreme pick can't widen the range recursively.
import type { Fits } from './fits.ts';

export interface Band { min: number; max: number }
/** The CAD qualification band of the calibrated fits (a value outside it is accepted with a warning). */
export interface Qualified { dovetail: Band; coverPlugCrush: Band; ringItemDiameter: Band; ringPreload: Band; ringOpening: Band }

export const FIT_OFFSETS = [0.2, 0, -0.2, -0.4, -0.6, -0.8] as const;    // dovetail clearance, ring preload / opening
export const GRIP_OFFSETS = [-0.2, 0, 0.2, 0.4, 0.6, 0.8] as const;      // cover-plug grip

/** A seed's ring preload / opening a side are at the full section (Ø35 up); a coupon at another item carries them
 *  relative to the rule (holderParams ringGripShift), so the seeds and the accepted bands mean the same at every Ø. */
export interface Seed { dovetail: number; coverPlugCrush: number; itemDiameter: number; preload: number; opening: number }
const r9 = (v: number) => Math.round(v * 1e9) / 1e9;

/** The three coupon seeds: the defaults (Andrey's picks), the qualification band's loose and its tight end. */
export function calibrationSeeds(f: Fits, q: Qualified): { default: Seed; loose: Seed; tight: Seed } {
  return {
    default: { dovetail: f.dovetail, coverPlugCrush: f.coverPlugCrush, itemDiameter: f.ringItemDiameter,
      preload: r9((f.ringItemDiameter - f.ringBore) / 2), opening: r9((f.ringItemDiameter - f.ringMouth) / 2) },
    loose: { dovetail: q.dovetail.max, coverPlugCrush: q.coverPlugCrush.min, itemDiameter: q.ringItemDiameter.max,
      preload: q.ringPreload.min, opening: q.ringOpening.min },
    tight: { dovetail: q.dovetail.min, coverPlugCrush: q.coverPlugCrush.max, itemDiameter: q.ringItemDiameter.min,
      preload: q.ringPreload.max, opening: q.ringOpening.max },
  };
}

const range = (values: number[]): Band => ({ min: Math.min(...values), max: Math.max(...values) });
/** Every value a coupon of these seeds can offer: the accepted fits. Ring preload / opening a side (mm): the bore is
 *  itemDiameter - 2 preload, the mouth itemDiameter - 2 opening. */
export function calibratedRanges(seeds: Record<string, Seed>) {
  const s = Object.values(seeds);
  return {
    dovetail: range(s.flatMap((x) => FIT_OFFSETS.map((o) => x.dovetail + o))),
    coverPlugCrush: range(s.flatMap((x) => GRIP_OFFSETS.map((o) => x.coverPlugCrush + o))),
    preload: range(s.flatMap((x) => FIT_OFFSETS.map((o) => x.preload - o))),
    opening: range(s.flatMap((x) => FIT_OFFSETS.map((o) => x.opening - o))),
    itemDiameter: range(s.map((x) => x.itemDiameter)),
  };
}

// Holder dimensions are independent of the unscaled hook interface. Mechanical qualification and its boundary
// cases live in holder_check.py; these same rules are used by the page, kits, exports and cache keys.
export const U_DEFAULTS = { pocketWidth: 70, mouthGap: 40, pocketDepth: 100, standOff: 4.7, height: 15 };
export type UDimensions = typeof U_DEFAULTS;
export const U_RANGES = {
  pocketWidth: { min: 40, max: 90, why: 'back-wall bending, arm spreading and the sealed rear cavities' },
  mouthGap: { min: 10, max: 60, why: 'retaining lips, R6 corners and 6.5 mm tips' },
  pocketDepth: { min: 40, max: 100, why: 'arm bending and clamp moment at the front load line' },
  standOff: { min: 4.7, max: 14.7, why: '4 mm cover removal travel, neck bending and clamp moment' },
  height: { min: 15, max: 25, why: 'cavity roofs, rim stiffness and the qualified print envelope' },
};
/** A pocket wider than the default's 70 mm spreads more under the generic front load (FE, holder_check.py: d40 6.79
 * mm at 90 x 100 x 15 against the default's 6.21): it needs a taller collar to open no more than the default. */
export const uMinimumHeight = (pocketWidth: number) => U_RANGES.height.min + Math.max(0, pocketWidth - 70) / 10;
export const U_SPREAD_WHY = 'arm spreading: a pocket wider than 70 mm needs a height of at least 15 + (width − 70)/10 mm '
  + 'to open no more than the default holder under the generic front load';
export const RING_DEFAULTS = { itemDiameter: 35.1, reach: 53.2, height: 37 };
export const RING_RANGES = {
  itemDiameter: { min: 23, max: 40, why: 'frictionless retention at the minimum (ring_holder_check.py); snap and held strain, '
    + 'retention and hanging-load bending over the range' },
  reach: { max: 53.2, why: 'neck clearance at the minimum; sag and clamp moment at the maximum' },
  height: { min: 34, max: 37, why: 'hanging-load torsion and sag at the minimum; push force at the maximum' },
};

// ------------------------------------------------------------------------------------- the ring's section by item Ø
// The ring rule (README "Generic holder dimensions"): one rule, the same as scripts/ring_holder.py ring_section (the FreeCAD side; the holder suite compares
// the two on every specimen). From Ø35 up the section is today's (RING_SECTION_FULL, the default part byte for byte, Ø35..40
// today's parts). Below Ø35 each dimension is interpolated between the study's Ø24 anchor and today's values placed at
// Ø35, linear in the diameter, then the floors (preload 0.40, opening 0.90, top round 0.05) and the throat radius at least
// the tip wall + 0.5. Preload and opening a side are at the default ring fit. The other values never scale: the 0.8 neck
// round, the 0.3 straight neck, the 50° lips, the cover's 4 mm travel and the taper (0.5° past the root fillet, 40° before
// the throat). Below Ø35 the height and the reach are the rule's (ringDimensions), and the fit band the checks qualify is
// the rule's preload and opening (ringQualified): neither is a free choice there.
export interface RingSection { preload: number; opening: number; tRoot: number; tTip: number; throatR: number; rootRound: number;
  neckHalf: number; lipLength: number; height: number; reach: number; topRound: number; bedChamfer: number;
  neckRound: number; neckClear: number; lipAngle: number; coverTravel: number; taperStart: number; taperEnd: number }
type Scaled = Omit<RingSection, 'neckRound' | 'neckClear' | 'lipAngle' | 'coverTravel' | 'taperStart' | 'taperEnd'>;
const FIXED = { neckRound: .8, neckClear: .3, lipAngle: 50, coverTravel: 4, taperStart: .5, taperEnd: 40 };
/** Today's section (scripts/ring_holder.py DESIGN at its RING_FIT): from Ø35 up. */
export const RING_SECTION_FULL: Readonly<RingSection> = Object.freeze({ preload: .85, opening: 4, tRoot: 3.4, tTip: 2, throatR: 3.2,
  rootRound: 2.5, neckHalf: 3, lipLength: 8, height: 37, reach: 53.2, topRound: .6, bedChamfer: .5, ...FIXED });
/** The study's Ø24 anchor. */
const RING_SECTION_24: Scaled = { preload: .46, opening: 2, tRoot: 2.5, tTip: 1.65, throatR: 2.2, rootRound: 1.7, neckHalf: 2.5,
  lipLength: 5.65, height: 42, reach: 36.4, topRound: .1, bedChamfer: .35 };
const RING_FLOORS = { preload: .4, opening: .9, topRound: .05 };
/** The offered diameters in load classes, each its own range, anchors and design mass (FreeCAD ring_holder.py
 *  RING_CLASSES, the load checks' LOAD_MASS): one class today; a lighter class below its lower end is one more entry. */
export const RING_CLASSES = [{ name: 'standard', items: [RING_RANGES.itemDiameter.min, RING_RANGES.itemDiameter.max] as const,
  anchors: [24, 35] as const, small: RING_SECTION_24, full: RING_SECTION_FULL, loadKg: 2.5 }];
/** The full-section diameter: from here up the section, height / reach ranges and fit band are today's. */
export const RING_FULL_FROM = 35;
export const ringClass = (D: number) => RING_CLASSES.find((c) => D >= c.items[0] - 1e-9 && D <= c.items[1] + 1e-9);
/** The rule: the ring's section for an item of diameter D (outside the offered range: the standard rule extrapolated). */
export function ringSection(D: number): RingSection {
  const c = ringClass(D) ?? RING_CLASSES[0], [lo, hi] = c.anchors;
  if (D >= hi) return { ...c.full, reach: c.full.reach - 1.5 * Math.max(0, D - 38) };
  const a = (D - lo) / (hi - lo), s = { ...FIXED } as RingSection;
  for (const k of Object.keys(c.small) as (keyof Scaled)[]) s[k] = c.full[k] * a + c.small[k] * (1 - a);
  for (const [k, floor] of Object.entries(RING_FLOORS) as [keyof typeof RING_FLOORS, number][]) s[k] = Math.max(floor, s[k]);
  s.throatR = Math.max(s.tTip + .5, s.throatR);
  return s;
}
/** How much the rule's preload / opening at D differ from today's (0 from Ø35 up, exactly): the printer's ring fit and the
 *  calibration bands are carried a side relative to the rule, so the fit has one meaning at every diameter. */
export function ringGripShift(D: number) {
  if (!(D < RING_FULL_FROM)) return { preload: 0, opening: 0 };
  const s = ringSection(D);
  return { preload: s.preload - RING_SECTION_FULL.preload, opening: s.opening - RING_SECTION_FULL.opening };
}
/** The fit band the CAD checks qualify at D, a side (outside it a value is accepted with a warning): today's from Ø35 up;
 *  below, the rule's own preload and opening (the band's loose corner fails retention at Ø23: ring_holder_check.py). */
export function ringQualified(D: number) {
  if (!(D < RING_FULL_FROM)) return { preload: { min: .8, max: .85 }, opening: { min: 3.95, max: 4 } };
  const s = ringSection(D), e = 1e-6;              // (+-1 µm: the page keeps bore and mouth to the micrometre)
  return { preload: { min: s.preload - e, max: s.preload + e }, opening: { min: s.opening - e, max: s.opening + e } };
}
/** The page's one ring fit (mm a side, lower is tighter; the default -0.4 gives the rule's preload and opening) and the
 *  bore / mouth it means at D. It moves bore and mouth together; its meaning is the same at every diameter. */
export const RING_FIT_DEFAULT = -.4;
export const ringFitOf = (D: number, bore: number) => (bore - D) / 2 + ringSection(D).preload + RING_FIT_DEFAULT;
const r6 = (v: number) => Math.round(v * 1e6) / 1e6;
export function ringBoreMouth(D: number, fit = RING_FIT_DEFAULT) {
  const s = ringSection(D), q = fit - RING_FIT_DEFAULT;
  return { bore: r6(D - 2 * (s.preload - q)), mouth: r6(D - 2 * (s.opening - q)) };
}
/** Bore and mouth for a new item diameter, each keeping its offset a side from the rule (both at the default fit: the
 *  rule's). From Ø35 to 40 that is today's: the same preload and opening. */
export function ringRetarget(D0: number, bore: number, mouth: number, D: number) {
  const a = ringSection(D0), b = ringSection(D);
  const qb = a.preload - (D0 - bore) / 2, qm = a.opening - (D0 - mouth) / 2;
  return { bore: r6(D - 2 * (b.preload - qb)), mouth: r6(D - 2 * (b.opening - qm)) };
}

export function uDimensions(options: Partial<UDimensions> = {}): UDimensions {
  const d = Object.fromEntries(Object.entries(U_DEFAULTS).map(([key, value]) =>
    [key, options[key as keyof UDimensions] ?? value])) as UDimensions;
  for (const key of Object.keys(U_RANGES) as (keyof UDimensions)[]) {
    const r = U_RANGES[key], v = d[key];
    if (!Number.isFinite(v) || v < r.min - 1e-9 || v > r.max + 1e-9)
      throw new Error(`U holder ${key} ${v} outside ${r.min}..${r.max} mm: ${r.why}`);
  }
  if (d.mouthGap > d.pocketWidth - 18.5 + 1e-9)
    throw new Error('U holder mouth gap must be at most pocket width − 18.5 mm: R6 corners must end before the rounded lips');
  if (d.height < uMinimumHeight(d.pocketWidth) - 1e-9)
    throw new Error(`U holder height ${d.height} below ${uMinimumHeight(d.pocketWidth).toFixed(2)} mm for a ${d.pocketWidth} mm pocket: ${U_SPREAD_WHY}`);
  return d;
}
export const uReach = (d: UDimensions) => d.standOff + 12 + d.pocketDepth + 6.5;
export const uDimensionKey = (d: UDimensions) => [d.pocketWidth, d.mouthGap, d.pocketDepth, d.standOff, d.height];

/** Plate front to item axis at zero extension: enough neck between the section's rounds and the cover removal path,
 * from the real section (its root wall, root fillet and neck), the cover's root guarded for a ring wholly inside the
 * cover seam. Round in the installed frame, just as the FreeCAD layout; the generator's legacy frame is 5 mm farther out. */
export function ringMinimumReach(bore: number, s: RingSection = RING_SECTION_FULL): number {
  const ro = bore / 2 + s.tRoot;
  const cover = 27.3 + s.coverTravel + Math.sqrt(Math.max(0, ro ** 2 - 11.3 ** 2));
  const neck = 27.3 + s.neckRound + s.neckClear + Math.sqrt((ro + s.rootRound) ** 2 - (s.neckHalf + s.rootRound) ** 2);
  return Math.ceil(Math.max(cover, neck) * 2) / 2 - 27.3;
}
// Conservative boundary segments checked at their ends, interior stations and adverse fit corners (from Ø35 up).
export const ringMinimumHeight = (itemDiameter: number) => 34 + .6 * (itemDiameter - 35);
export const ringMaximumReach = (itemDiameter: number) => 53.2 - 1.5 * Math.max(0, itemDiameter - 38);
/** Below Ø35 the height and the reach are the rule's for the item (qualified as the rule's, not as free values). */
export const ringFixedBelow = (itemDiameter: number) => itemDiameter < RING_FULL_FROM;
export const RING_FIXED_WHY = 'for items under Ø35 mm the item diameter sets the ring height and reach (only those are checked)';
/** The height and reach a Ring holder for this item is built with: the requested ones from Ø35 up, the rule's below. */
export function ringShown(itemDiameter: number, ring: { reach: number; height: number }) {
  if (!ringFixedBelow(itemDiameter) || !Number.isFinite(itemDiameter)) return { reach: ring.reach, height: ring.height };
  const s = ringSection(itemDiameter);
  return { reach: s.reach, height: s.height };
}
export function ringDimensions(itemDiameter: number, bore: number, reach?: number, height?: number) {
  const s = ringSection(itemDiameter), fixed = ringFixedBelow(itemDiameter);
  reach ??= fixed ? s.reach : Math.min(RING_DEFAULTS.reach, ringMaximumReach(itemDiameter));
  height ??= fixed ? s.height : RING_DEFAULTS.height;
  const min = ringMinimumReach(bore, s);
  if (!Number.isFinite(itemDiameter) || itemDiameter < RING_RANGES.itemDiameter.min - 1e-9 || itemDiameter > RING_RANGES.itemDiameter.max + 1e-9)
    throw new Error(`Ring holder item diameter ${itemDiameter} outside ${RING_RANGES.itemDiameter.min.toFixed(2)}..${RING_RANGES.itemDiameter.max} mm: ${RING_RANGES.itemDiameter.why}`);
  if (fixed) {
    for (const [key, value, want] of [['reach', reach, s.reach], ['height', height, s.height]] as const)
      if (!Number.isFinite(value) || Math.abs(value - want) > 1e-6)
        throw new Error(`Ring holder ${key} ${value} is not the rule's ${want.toFixed(3)} mm for a Ø${itemDiameter} mm item: ${RING_FIXED_WHY}`);
    if (reach < min - 1e-9) throw new Error(`Ring holder reach ${reach} below the neck minimum ${min} mm: ${RING_RANGES.reach.why}`);
  } else {
    for (const [key, value, lo, hi, why] of [
      ['reach', reach, min, ringMaximumReach(itemDiameter), RING_RANGES.reach.why],
      ['height', height, ringMinimumHeight(itemDiameter), RING_RANGES.height.max, RING_RANGES.height.why],
    ] as const) {
      if (!Number.isFinite(value) || value < lo - 1e-9 || value > hi + 1e-9)
        throw new Error(`Ring holder ${key} ${value} outside ${lo.toFixed(2)}..${hi} mm: ${why}`);
    }
  }
  return { reach, height, extension: Math.max(0, reach - min), minimumReach: min, section: s };
}

/** Adjacent holders can sit level only when their complete footprints have 1 mm between them. Otherwise the
 * lower collar/ring needs its own height plus 50 mm lift-off and 1 mm clearance. Held objects need extra space. */
export function pairedHolderSeparation(widthA: number, widthB: number, lowerHeight: number, pitch = 90): number {
  return (widthA + widthB) / 2 + 1 <= pitch ? 0 : lowerHeight + 50 + 1;
}

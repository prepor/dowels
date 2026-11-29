// Selected boundary and adverse cases; no exhaustive sweep in the default gate.
import { U_DEFAULTS, uMinimumHeight, ringMinimumHeight, ringMaximumReach, ringMinimumReach, ringSection, RING_RANGES } from './holderParams.ts';
import type { Options } from './params.ts';
import type { RingSection, UDimensions } from './holderParams.ts';
/** A Ring holder built past what the generator offers (its validation bypassed only here, holder_build.ts), for the
 *  FreeCAD checks to reject: another item diameter (the rule's section extrapolated), another section (the default's, or
 *  the rule's with some values changed), or the rule's section with another height / reach / preload / opening / neck
 *  reach, or the ring moved toward the plate into the cover's removal path (`shift`). `expect`: the screens that must be among its failures (holder_check.py), `mating`: a generator mating check
 *  that must fail instead (the cover's path). */
export interface RingBeyond { itemDiameter?: number; defaultSection?: boolean; section?: Partial<RingSection>; height?: number;
  reach?: number; preload?: number; opening?: number; shift?: 'into-cover'; expect?: string[]; mating?: string;
  /** Why the generator refuses it (holder_build.ts asserts that reason, not any refusal). */
  refuse?: RegExp }
/** Each negative's unbroken case is the specimen of its item at the rule's part (ring-23, ring-25), which must pass. */
export const HOLDER_CASES: Record<string, { code: 'u-holder' | 'ring-holder'; options: Options; beyond?: Partial<UDimensions>;
  ringBeyond?: RingBeyond; sweep?: boolean }> = {
  'u-default': { code: 'u-holder', options: { ...U_DEFAULTS } },
  'u-narrow-long': { code: 'u-holder', options: { pocketWidth: 40, mouthGap: 10, pocketDepth: 100, standOff: 14.7, height: 15 } },
  'u-small': { code: 'u-holder', options: { pocketWidth: 40, mouthGap: 10, pocketDepth: 40, standOff: 4.7, height: 15 } },
  // the least spreading margins of the --full sweep (u_sweep_summary.py): stand-off 12.7, and 13.7 (it once
  // failed a zero-tolerance limit), each at the default's width, mouth, depth, height
  'u-standoff-12.7': { code: 'u-holder', options: { ...U_DEFAULTS, standOff: 12.7 } },
  'u-standoff-13.7': { code: 'u-holder', options: { ...U_DEFAULTS, standOff: 13.7 } },
  // the widest, longest pocket at its spreading minimum height (holderParams uMinimumHeight: 17 at 90 mm)
  'u-wide-long': { code: 'u-holder', options: { pocketWidth: 90, mouthGap: 60, pocketDepth: 100, standOff: 14.7, height: 17 } },
  'u-tall-narrow-mouth': { code: 'u-holder', options: { pocketWidth: 90, mouthGap: 10, pocketDepth: 100, standOff: 14.7, height: 25 } },
  'u-lip-boundary': { code: 'u-holder', options: { pocketWidth: 40, mouthGap: 21.5, pocketDepth: 40, standOff: 14.7, height: 25 } },
  'ring-default': { code: 'ring-holder', options: {} },
  // A negative past the offered range (the generator's validation bypassed only here): the former u-wide-long, a
  // 90 mm pocket at height 15, must fail the generic-load screen (it spreads more than the default holder).
  'u-beyond-wide-low': { code: 'u-holder', options: { pocketWidth: 90, mouthGap: 60, pocketDepth: 100, standOff: 14.7, height: 17 },
    beyond: { height: 15 } },
};
for (const itemDiameter of [35, 36.5, 38, 40]) {
  HOLDER_CASES[`ring-${itemDiameter}-thin-long`] = { code: 'ring-holder', options: {
    itemDiameter, ringHeight: ringMinimumHeight(itemDiameter), ringReach: ringMaximumReach(itemDiameter) } };
  HOLDER_CASES[`ring-${itemDiameter}-short`] = { code: 'ring-holder', options: {
    itemDiameter, ringHeight: 37, ringReach: ringMinimumReach(itemDiameter - 1.7) } };
}

// Boundary negatives: the first step past the offered region must still fail the spreading
// screen with its mesh tolerance: a 72 mm pocket at height 15 (the rule wants 15.2) and the default 1 mm deeper.
HOLDER_CASES['u-beyond-step-height'] = { code: 'u-holder', options: { pocketWidth: 72, mouthGap: 40, pocketDepth: 100,
  standOff: 14.7, height: 15.2 }, beyond: { height: 15 } };
HOLDER_CASES['u-beyond-deep'] = { code: 'u-holder', options: { ...U_DEFAULTS }, beyond: { pocketDepth: 101 } };

// The --full sweep of the offered U region for the spreading screen (run.py u-dimensions --full; the default gate
// skips u-sweep-*): depth 100 and the smallest offered height (spreading grows with depth, falls with height) over
// widths 40..90, a fine stand-off x mouth grid at width 70 (the default's width, where the margin is least), and
// depth / height interiors at widths 70 and 90. Results: u_sweep_summary.py.
const r1 = (v: number) => Math.round(v * 10) / 10;
const sweep = (w: number, m: number, d: number, so: number, h: number) => {
  const name = `u-sweep-w${w}-m${m}-d${d}-s${so}-h${h}`;
  // a sweep point: built, mated and exported; in FreeCAD read, metrology, the FE and its screens (holder_check.py)
  HOLDER_CASES[name] = { code: 'u-holder', options: { pocketWidth: w, mouthGap: m, pocketDepth: d, standOff: so, height: h },
    sweep: true };
};
for (const w of [40, 55, 65, 71, 72.5, 75, 80, 85, 90]) {
  const mMax = Math.min(60, w - 18.5);
  for (const so of [4.7, 9.7, 13.7, 14.7]) for (const m of [10, r1((10 + mMax) / 2), mMax]) sweep(w, m, 100, so, uMinimumHeight(w));
}
for (const so of [4.7, 5.7, 6.7, 7.7, 8.7, 9.7, 10.7, 11.7, 12.7, 13.2, 13.7, 14.2, 14.7])
  for (const m of [10, 25, 40, 51.5]) if (!(so === 4.7 && m === 40)) sweep(70, m, 100, so, 15);
for (const w of [70, 90]) {
  const h = uMinimumHeight(w), m = r1((10 + Math.min(60, w - 18.5)) / 2);
  for (const [d, hh] of [[70, h], [85, h], [100, h + 1], [100, h + 3]]) sweep(w, m, d, 9.7, hh);
}

// Adverse independent fit corners retain the original qualified preload/opening bands.
for (const itemDiameter of [35, 40]) for (const [preload, opening] of [[.8,3.95],[.8,4],[.85,3.95]]) {
  HOLDER_CASES[`ring-${itemDiameter}-p${preload}-o${opening}`] = { code: 'ring-holder', options: {
    itemDiameter, bore: itemDiameter-2*preload, mouth: itemDiameter-2*opening,
    ringHeight: ringMinimumHeight(itemDiameter), ringReach: ringMaximumReach(itemDiameter) } };
}

for (const [preload, opening] of [[.8,3.95],[.8,4],[.85,3.95]]) {
  HOLDER_CASES[`ring-35-tall-p${preload}-o${opening}`] = { code: 'ring-holder', options: {
    itemDiameter: 35, bore: 35-2*preload, mouth: 35-2*opening, ringHeight: 37, ringReach: 53.2 } };
}

// The ring rule (README "Generic holder dimensions"): the offered items below Ø35, each the rule's part (its section, preload and opening at the default fit, its
// height and reach): the lower limit, just above it, an interior size, Ø30 and the last size before today's section.
const LOWER = RING_RANGES.itemDiameter.min;
for (const itemDiameter of [LOWER, LOWER + .1, 25, 30, 34.9])
  HOLDER_CASES[`ring-${itemDiameter}`] = { code: 'ring-holder', options: { itemDiameter } };
// Its negatives, each built past the offered range and caught by the FreeCAD screens named (or, the cover's path, by the
// generator's own mating check): the first size below the limit, the study's rejected Ø20 and Ø15, too much preload, too
// little opening, thin arms, too little height, too much reach, a ring in the cover's path and the default section reused
// for a smaller ring. (The throat under the tip + 0.5 cannot be built: holder_values_check.ts; the stale record and the
// default STL's bytes: holder_check.py on ring-default.)
const S = (D: number) => ringSection(D);
const ringNegatives: Record<string, [Options, RingBeyond]> = {
  // (the screens' edge is noisy: they hold to about Ø22.8 and fail from 22.75; Ø22.5 fails on every build, 7.85 N)
  'below-22.5': [{ itemDiameter: LOWER }, { itemDiameter: 22.5, expect: ['retention'], refuse: /Ring holder item diameter 22\.5 outside 23\.00\.\.40 mm/ }],
  'study-20': [{ itemDiameter: LOWER }, { itemDiameter: 20, expect: ['retention', 'wrap', 'head bearing face'], refuse: /Ring holder item diameter 20 outside/ }],
  'study-15': [{ itemDiameter: LOWER }, { itemDiameter: 15, expect: ['snap/held strain', 'wrap', 'head bearing face'], refuse: /Ring holder item diameter 15 outside/ }],
  'preload-23': [{ itemDiameter: LOWER }, { preload: S(LOWER).preload + .25, expect: ['snap/held strain'] }],
  'opening-23': [{ itemDiameter: LOWER }, { opening: S(LOWER).opening - .24, expect: ['retention'] }],
  'thin-arms-25': [{ itemDiameter: 25 }, { section: { tRoot: S(25).tRoot - .4, tTip: S(25).tTip - .4 }, expect: ['retention', 'section'],
    refuse: /Ring section is not the rule's for a Ø25 mm item/ }],
  'short-23': [{ itemDiameter: LOWER }, { height: S(LOWER).height - 12, expect: ['hanging'], refuse: /Ring holder height [\d.]+ is not the rule's 42\.455 mm/ }],
  'far-23': [{ itemDiameter: LOWER }, { reach: S(LOWER).reach + 40, expect: ['clamp_load'], refuse: /Ring holder reach [\d.]+ is not the rule's 34\.873 mm/ }],
  'cover-path-23': [{ itemDiameter: LOWER }, { shift: 'into-cover', mating: 'cover continuous forward path', expect: ['cover'] }],
  'default-section-25': [{ itemDiameter: 25 }, { defaultSection: true, expect: ['section', 'record'], refuse: /Ring section is not the rule's for a Ø25 mm item/ }],
};
for (const [name, [options, ringBeyond]] of Object.entries(ringNegatives))
  HOLDER_CASES[`ring-beyond-${name}`] = { code: 'ring-holder', options, ringBeyond };
// The --full sweep of the rule below Ø35 (run.py ring-dimensions --full; the default gate skips ring-sweep-*): every
// 0.25 mm from the lower limit, each the rule's part through every screen (the retention near the limit is noisy, the
// contact model's +-0.1 N: a dense sweep shows that no interior size falls under a screen).
for (let D = LOWER; D < 35 - 1e-9; D += .25) HOLDER_CASES[`ring-sweep-${Math.round(D * 100) / 100}`] = { code: 'ring-holder',
  options: { itemDiameter: Math.round(D * 100) / 100 } };

import assert from 'node:assert/strict';
import { performance } from 'node:perf_hooks';
import { accessoryParams, rootStress, ROOT_STRESS_LIMIT_MPA } from './params.ts';
import { U_DEFAULTS, U_RANGES, ringMinimumHeight, ringMaximumReach, ringMinimumReach, uReach, ringSection, RING_SECTION_FULL,
  ringBoreMouth, ringFitOf, ringRetarget, ringQualified } from './holderParams.ts';
import { ringSolid } from './ring.ts';
import { calibrationParts } from './calibration.ts';
import { initOcct } from '../../lib/occt.ts';
import { bounds } from '../../lib/geom.ts';
import { fitRange, FITS } from '../../lib/fits.ts';
import { DEFAULT_KIT, DEFAULT_SELECTION, PRODUCTS, holderFileStem, kitPlan, plan, uReachText } from '../../../demo/catalog.ts';

const start = performance.now();
let refused = 0;
const reject = (options: Parameters<typeof accessoryParams>[2], expected: RegExp) => {
  assert.throws(() => accessoryParams(22, {}, options), expected); refused++;
};
for (const [key, r] of Object.entries(U_RANGES)) {
  reject({ [key]: r.min - .01 }, new RegExp(`U holder ${key}`));
  reject({ [key]: r.max + .01 }, new RegExp(`U holder ${key}`));
  reject({ [key]: NaN }, new RegExp(`U holder ${key}`));
}
reject({ pocketWidth: 40, mouthGap: 21.51 }, /18.5/);
reject({ pocketWidth: 90, height: 16.99 }, /spreading/);
reject({ pocketWidth: 80, height: 15.99 }, /spreading/);
assert.equal(accessoryParams(22, {}, { pocketWidth: 90, mouthGap: 60, height: 17 }).u.height, 17);
assert.equal(accessoryParams(22, {}, { pocketWidth: 70, height: 15 }).u.height, 15);
reject({ itemDiameter: 22.99 }, /item diameter/);
reject({ itemDiameter: 40.01 }, /item diameter/);
reject({ itemDiameter: NaN }, /item ?diameter/i);
// The ring rule (README "Generic holder dimensions"): below Ø35 the height and reach are the rule's, any other refused with the reason
reject({ itemDiameter: 30, ringHeight: ringSection(30).height - .1 }, /not the rule's .*: for items under Ø35 mm the item diameter sets the ring height and reach/);
reject({ itemDiameter: 23, ringReach: ringSection(23).reach + .1 }, /not the rule's/);
reject({ itemDiameter: 34.9, ringHeight: 37, ringReach: 53.2 }, /not the rule's/);
reject({ ringReach: ringMinimumReach(33.4) - .01 }, /neck clearance/);
reject({ ringReach: 53.21 }, /sag/);
reject({ itemDiameter: 40, ringHeight: 36.99 }, /torsion/);
reject({ ringHeight: 37.01 }, /push force/);
reject({ itemDiameter: 40, ringReach: 50.21 }, /sag/);
assert.equal(uReach(U_DEFAULTS), 123.2);
for (const diameter of [35, 35.1, 36.5, 38, 40]) {
  const p = accessoryParams(22, {}, { itemDiameter: diameter, ringHeight: ringMinimumHeight(diameter), ringReach: ringMaximumReach(diameter) });
  assert.ok(Math.abs(diameter-p.bore-1.7) < 1e-9 && Math.abs(diameter-p.mouth-8) < 1e-9, 'grip carries per side');
  assert.ok(Math.abs(p.ring.minimumReach+p.ring.extension-p.ring.reach) < 1e-9, 'reach derived from neck minimum');
  assert.deepEqual(p.ring.section, { ...RING_SECTION_FULL, reach: ringMaximumReach(diameter) }, 'today\'s section from Ø35 up');
}
// The rule (holderParams ringSection = scripts/ring_holder.py ring_section; the holder suite compares the two on every
// specimen): its Ø24 anchor, today's values from Ø35, monotone between, the floors and the throat over the tip + 0.5
const s24 = ringSection(24), s23 = ringSection(23), s15 = ringSection(15);
assert.deepEqual([s24.preload, s24.opening, s24.tRoot, s24.tTip, s24.throatR, s24.height, s24.reach], [.46, 2, 2.5, 1.65, 2.2, 42, 36.4]);
assert.ok(Math.abs(s23.throatR - (s23.tTip + .5)) < 1e-12 && s23.throatR > 2.2 - 1 / 11, 'Ø23: the throat radius held at the tip + 0.5');
assert.ok(s15.preload === .4 && s15.opening === .9 && s15.topRound === .05, 'the floors (Ø15, refused anyway)');
for (let D = 23; D < 35; D += .5) {
  const a = ringSection(D), b = ringSection(D + .5);
  assert.ok(b.tRoot > a.tRoot && b.preload > a.preload && b.height < a.height && b.reach > a.reach, `rule monotone at Ø${D}`);
}
assert.equal(ringSection(34.999999).tRoot < 3.4 && ringSection(35).tRoot === 3.4, true);
// the one ring fit: the default (-0.4) gives the rule's preload and opening at every Ø; it moves bore and mouth together;
// a new item keeps each offset a side from the rule (from Ø35 to 40: the same preload / opening as before)
for (const D of [23, 25, 30, 35.1, 40]) {
  const r = ringSection(D), bm = ringBoreMouth(D);
  assert.ok(Math.abs((D - bm.bore) / 2 - r.preload) < 1e-6 && Math.abs((D - bm.mouth) / 2 - r.opening) < 1e-6, `Ø${D}: the default fit is the rule`);
  assert.ok(Math.abs(ringFitOf(D, bm.bore) + .4) < 1e-6, `Ø${D}: the field reads -0.4`);
  const t = ringBoreMouth(D, -.6);
  assert.ok(Math.abs(bm.bore - t.bore - .4) < 1e-6 && Math.abs(bm.mouth - t.mouth - .4) < 1e-6, `Ø${D}: -0.2 a side tighter moves both`);
}
assert.deepEqual(ringRetarget(35.1, 33.4, 27.1, 23), ringBoreMouth(23));
assert.deepEqual(ringRetarget(23, ringBoreMouth(23, -.6).bore, ringBoreMouth(23, -.6).mouth, 35.1), { bore: 33, mouth: 26.7 });
assert.deepEqual(accessoryParams(22, { ringItemDiameter: 23, ...(({ bore, mouth }) => ({ ringBore: bore, ringMouth: mouth }))(ringBoreMouth(23)) }).warnings, [],
  'Ø23 at the default fit: no warning');
assert.ok(accessoryParams(22, {}, { itemDiameter: 23, ...ringBoreMouth(23, -.45) }).warnings.some((w) => /CAD preload 0\.475 mm\/side exceeds the 0\.425 mm/.test(w)),
  'Ø23: a fit other than the rule\'s is outside the checked band (accepted, warned)');
assert.deepEqual(ringQualified(35.1), { preload: { min: .8, max: .85 }, opening: { min: 3.95, max: 4 } });
// the accepted bore follows the rule: at Ø23 the default bore is inside, the old fixed-preload bore (23 - 1.7) is not
const f23 = { ...FITS, ringItemDiameter: 23, ringBore: ringBoreMouth(23).bore, ringMouth: ringBoreMouth(23).mouth };
assert.ok(f23.ringBore >= fitRange('ringBore', f23).min && f23.ringBore <= fitRange('ringBore', f23).max);
// negatives, today's fixed grip at Ø23: its 0.85 preload is a much tighter fit (accepted, warned), its 4.00 opening refused
assert.ok(accessoryParams(22, {}, { itemDiameter: 23, bore: 21.3, mouth: 23 - 2 * ringSection(23).opening }).warnings
  .some((w) => /^CAD preload 0\.850 mm\/side exceeds the 0\.425 mm/.test(w)), 'Ø23 with 0.85 preload: warned');
assert.throws(() => accessoryParams(22, {}, { itemDiameter: 23, bore: 21.3, mouth: 15 }), /Ring mouth opening 4 is outside the calibration coupon reachable range 1\.568\.\.2\.618/);
assert.ok(15 < fitRange('ringMouth', f23).min, 'Ø23: the mouth of a 4 mm opening is outside the accepted range');
// negatives that cannot be built: a throat radius under the tip wall + 0.5, the rule's section with it
assert.throws(() => ringSolid(22.15, 19.36, 19, -14, 42.45, true, { ...s23, throatR: s23.tTip + .45 }), /throat radius .* under the tip wall/);
const s = structuredClone(DEFAULT_SELECTION);
s.product = 'u-holder'; s.u = { pocketWidth: 40, mouthGap: 20, pocketDepth: 40, standOff: 14.7, height: 25 };
const pp = plan(s);
assert.equal(pp.refusal, ''); assert.equal(pp.sets[0].options.height, 25);
// the page shows the derived reach under the U holder's dimensions (it was in the plan's notes before 2026-11-28): the
// same number, from the dimensions the part is built with
assert.equal(uReachText(s.u), 'Total reach: 73.2 mm from clamp.'); assert.equal(uReach(pp.sets[0].options as typeof U_DEFAULTS), 73.2);
// the stagger note only when two U holders need one: none for this narrow one, 66 mm for the default
assert.ok(!pp.notes.some((x) => /U holders/.test(x)));
assert.ok(plan({ ...structuredClone(DEFAULT_SELECTION), product: 'u-holder' }).notes.some((x) => /stagger two U holders by 66 mm/.test(x)));
s.u.mouthGap = 22; assert.match(plan(s).refusal, /18.5/);
s.product = 'ring-holder'; s.ring.height = 30; assert.match(plan(s).refusal, /twists and sags under load/);
// the Ring holder's limit is its blurb, under the picker, not a note under the parts
s.ring.height = 37; assert.ok(!plan(s).notes.some((x) => /shoulder/.test(x)));
assert.match(PRODUCTS.find((x) => x.id === 'ring-holder')!.blurb, /resting on the ring by a shoulder or head; grip alone is not proven/);
const k = structuredClone(DEFAULT_KIT);
k.u = { ...U_DEFAULTS, pocketDepth: 40 }; k.ring = { height: 35, reach: 30 };
k.items.find((x) => x.id === 'u-holder')!.qty = 1; k.items.find((x) => x.id === 'ring-holder')!.qty = 1;
const kit = kitPlan(k); assert.equal(kit.refusal, '');
assert.equal(kit.lines.find((x) => x.code === 'u-holder')!.set.options.pocketDepth, 40);
assert.equal(kit.lines.find((x) => x.code === 'ring-holder')!.set.options.ringHeight, 35);
assert.match(kit.text['parts-and-hardware.txt'], /Item must rest on the ring by a shoulder or head; grip alone is not proven\./);
k.u.mouthGap = 61; assert.match(kitPlan(k).refusal, /Mouth gap 61 mm is outside 10 to 60 mm/);
// Only the U holder's own dimensions reach a part's options (page and kit); a holder the kit takes none of is not
// described in its text; non-default holders' file names carry their dimensions (kit lines here, downloads: smoke.mjs).
const U_KEYS = ['height', 'mouthGap', 'only', 'pocketDepth', 'pocketWidth', 'standOff'];
const extra = structuredClone(DEFAULT_KIT); (extra.u as unknown as Record<string, number>).fits = 1;
extra.items.find((x) => x.id === 'u-holder')!.qty = 1;
assert.deepEqual(Object.keys(kitPlan(extra).lines.find((x) => x.code === 'u-holder')!.set.options).sort(), U_KEYS);
const one = structuredClone(DEFAULT_SELECTION); one.product = 'u-holder'; (one.u as unknown as Record<string, number>).fits = 1;
assert.deepEqual(Object.keys(plan(one).sets[0].options).sort(), U_KEYS);
assert.doesNotMatch(kitPlan(DEFAULT_KIT).text['parts-and-hardware.txt'], /U holder|Ring holder/);
const onlyU = structuredClone(DEFAULT_KIT); onlyU.items.find((x) => x.id === 'u-holder')!.qty = 1;
assert.match(kitPlan(onlyU).text['parts-and-hardware.txt'], /U holder: pocket 70 × 100, mouth 40, stand-off 4\.7, height 15 mm \(reach 123\.2 mm\)/);
assert.doesNotMatch(kitPlan(onlyU).text['parts-and-hardware.txt'], /Ring holder/);
assert.ok(kitPlan(onlyU).lines.some((x) => x.file === '1x-u-holder.stl'), 'default U holder keeps its plain name');
assert.ok(kit.lines.some((x) => x.file === '1x-u-holder-w70-m40-d40-s4.7-h15.stl'), 'non-default U holder name');
assert.ok(kit.lines.some((x) => x.file === '1x-ring-holder-d35.1-r30-h35.stl'), 'non-default Ring holder name');
assert.equal(holderFileStem('ring-holder', U_DEFAULTS, { reach: 53.2, height: 37 }, 38), 'ring-holder-d38-r53.2-h37');
// below Ø35 the file name carries the rule's height and reach (what the part is built with), whatever the fields held
assert.equal(holderFileStem('ring-holder', U_DEFAULTS, { reach: 53.2, height: 37 }, 23), 'ring-holder-d23-r34.873-h42.455');
const small = structuredClone(DEFAULT_SELECTION); small.product = 'ring-holder';
Object.assign(small.fits, { ringItemDiameter: 23, ringBore: ringBoreMouth(23).bore, ringMouth: ringBoreMouth(23).mouth });
// below Ø35 a height or reach other than the rule's is refused, by the page and the kit as by the library (the page's
// fields are fixed there and a diameter change sets them: demo/app.ts syncRing)
assert.equal(plan(small).refusal, 'Ring height 37 mm is not the 42.455 mm a Ø23 mm item sets: for items under Ø35 mm the item diameter sets the ring height and reach.');
small.ring = { reach: ringSection(23).reach, height: 40 };
assert.match(plan(small).refusal, /^Ring height 40 mm is not the 42\.455 mm a Ø23 mm item sets/);
small.ring = { reach: 30, height: ringSection(23).height };
assert.equal(plan(small).refusal, 'Reach 30 mm is not the 34.873 mm a Ø23 mm item sets: for items under Ø35 mm the item diameter sets the ring height and reach.');
small.ring = { reach: ringSection(23).reach, height: ringSection(23).height };
const sp = plan(small);
assert.equal(sp.refusal, ''); assert.equal(sp.sets[0].options.ringReach, ringSection(23).reach); assert.equal(sp.sets[0].options.ringHeight, ringSection(23).height);
small.fits.ringItemDiameter = 22.9;
assert.equal(plan(small).refusal, 'Item Ø22.9 mm is outside 23 to 40 mm: a smaller ring would not hold the item without friction.');
small.fits.ringItemDiameter = 40.1; assert.equal(plan(small).refusal, 'Item Ø40.1 mm is outside 23 to 40 mm: larger rings are not checked.');
const kitSmall = structuredClone(DEFAULT_KIT); kitSmall.fits = { ...kitSmall.fits, ringItemDiameter: 23, ringBore: ringBoreMouth(23).bore, ringMouth: ringBoreMouth(23).mouth };
kitSmall.items.find((x) => x.id === 'ring-holder')!.qty = 1;
assert.match(kitPlan(kitSmall).refusal, /^Ring height 37 mm is not the 42\.455 mm a Ø23 mm item sets/, 'kit: a forced height refused');
kitSmall.ring = { reach: ringSection(23).reach, height: ringSection(23).height };
const ks = kitPlan(kitSmall);
// The kit's warnings, every part's: a looser Ø23 ring, a fit outside its band, a longer
// bolt, a cover close to the hook; no root-stress (reach) warning can occur in the offered range (Ø55 at the loosest
// accepted dovetail: under 7 MPa)
const loose = { ...kitSmall, fits: { ...kitSmall.fits, ringBore: 22.250909, ringMouth: 19.463636 } };
assert.deepEqual(kitPlan(loose).warnings, ['Ring grips 0.375 mm/side (below checked 0.425 mm): item may not stay held unless your printer prints tight.',
  'Ring mouth opens 1.768 mm/arm (below checked 1.818 mm): item may slip out unless your printer prints tight.']);
assert.ok(rootStress(55, 0.2).stressMPa < ROOT_STRESS_LIMIT_MPA, 'no reach warning possible within 35..55 and the accepted dovetail');
assert.equal(ks.refusal, ''); assert.ok(ks.lines.some((x) => x.file === '1x-ring-holder-d23-r34.873-h42.455.stl'), 'kit: the small ring\'s name');
assert.match(ks.text['parts-and-hardware.txt'], /Ring holder: item Ø23, reach 34\.873, height 42\.455 mm\. .*Not print-tested for items under Ø35 mm\./);
// the library's ring calibration coupon at a small item: the item's own section (its throat round, its walls), or a refusal
await initOcct();
const cal = calibrationParts(accessoryParams(22, {}, { itemDiameter: 25, ...ringBoreMouth(25) }), 'ring', [1]);
const calLayout = ringSection(25);
assert.ok(cal.length === 1 && Math.abs(cal[0].fit.bore - ringBoreMouth(25).bore) < 1e-9, 'Ø25 calibration ring at the default fit');
// its width is its own section's ring (its lips), not the default section's
const width = (x: Parameters<typeof bounds>[0]) => { const b = bounds(x, true); return b.xMax - b.xMin; };
const own = width(ringSolid(cal[0].fit.bore, cal[0].fit.mouth, 0, 0, 8, true, calLayout));
const reused = width(ringSolid(cal[0].fit.bore, cal[0].fit.mouth, 0, 0, 8, true, RING_SECTION_FULL));
const slice = width(cal[0].shape);
assert.ok(Math.abs(slice - own) < 1e-6 && Math.abs(reused - own) > 1, `Ø25 calibration ring built with its own section (${slice.toFixed(2)} mm wide, `
  + `its section's ring ${own.toFixed(2)}, the default section's ${reused.toFixed(2)})`);
assert.throws(() => calibrationParts(accessoryParams(22, {}, { itemDiameter: 23, ...ringBoreMouth(23, -1.2) }), 'ring'), /outside the calibration reachable range/);
console.log(`PASS holder parameter, page and kit contract; ${refused} refusal cases (${((performance.now()-start)/1000).toFixed(2)} s)`);

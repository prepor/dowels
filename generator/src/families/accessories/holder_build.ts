// Qualified-dimension specimens, exported for independent FreeCAD metrology and mechanics (holder_check.py).
//   node --import ./deps.mjs src/families/accessories/holder_build.ts <case> [<case> ...]   build these in turn
//   node --import ./deps.mjs src/families/accessories/holder_build.ts --serve               one case a stdin line, BYE at its end
// One process builds many cases on one OCCT (run.py feeds each worker the next case when it is idle): the wasm is
// compiled once, not once a case. Every case is two named checks, each on its own line as it starts and ends
// (BEGIN / PASS / FAIL, written synchronously, so run.py times and stops each check by itself): `generator` (the
// build, its requested dimensions, the mating checks and a requested-dimension negative) and `export` (STEP, the
// production STL writer, the record). Writes $DOWEL_OUT/holders (default out/holders).
import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync, writeSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { performance } from 'node:perf_hooks';
import { initOcct } from '../../lib/occt.ts';
import { isValid, countTopo } from '../../lib/geom.ts';
import { stepBytes, printPose } from '../../lib/export.ts';
import { stlBytes } from '../../lib/stl.ts';
import { HOLDER_CASES } from './holderCases.ts';
import { accessories } from './index.ts';
import { holderGeometry } from './holderGeometry.ts';
import { accessoryMating as accessoryMatingOf } from './mating.ts';
import { uHolderSolid } from './uHolder.ts';
import { ringHolderOf, ringLayout, ringSolid } from './ring.ts';
import { hookBase } from './interface.ts';
import { ringFixedBelow, ringMinimumReach, ringSection, RING_SECTION_FULL } from './holderParams.ts';
import type { AccessoryParams } from './params.ts';
import type { RingBeyond } from './holderCases.ts';

/** A Ring holder past the offered range (holderCases RingBeyond): the generator refuses it (asserted), the same
 *  construction (ring.ts ringHolderOf) builds it with what the case says, its record says what it was built with. */
function ringBeyond(valid: AccessoryParams, b: RingBeyond): AccessoryParams {
  const D = b.itemDiameter ?? valid.itemDiameter, rule = ringSection(D);
  const section = { ...(b.defaultSection ? RING_SECTION_FULL : rule), ...b.section };
  const preload = b.preload ?? rule.preload, opening = b.opening ?? rule.opening;
  const bore = D - 2 * preload, mouth = D - 2 * opening;
  const reach = b.reach ?? (b.defaultSection ? rule.reach : section.reach), height = b.height ?? rule.height;
  const minimumReach = ringMinimumReach(bore, section);
  return { ...valid, itemDiameter: D, bore, mouth, fits: { ...valid.fits, ringItemDiameter: D, ringBore: bore, ringMouth: mouth },
    ring: { reach, height, extension: Math.max(0, reach - minimumReach), minimumReach, section } };
}

const OUT = resolve(process.env.DOWEL_OUT ?? 'out', 'holders');
const say = (line: string) => writeSync(1, line + '\n');
await initOcct();
mkdirSync(OUT, { recursive: true });
say('READY');

async function check<T>(name: string, fn: () => Promise<T> | T): Promise<T> {
  say(`BEGIN ${name}`);
  const t = performance.now();
  try {
    const r = await fn();
    say(`PASS ${name} (${((performance.now() - t) / 1000).toFixed(2)} s)`);
    return r;
  } catch (e) {
    say(`FAIL ${name} (${((performance.now() - t) / 1000).toFixed(2)} s): ${(e as Error).message}`);
    throw e;
  }
}

async function build(name: string) {
  const c = HOLDER_CASES[name];
  if (!c) throw new Error(`Unknown holder case ${name}`);
  const t = performance.now();
  const valid = accessories.params(22, {}, { ...c.options });
  // A negative (c.beyond, c.ringBeyond): an offered part's parameters moved past the range, refused by the generator,
  // built by the same construction (uHolderSolid, ringHolderOf) for the FreeCAD screens to reject.
  const p = c.beyond ? { ...valid, u: { ...valid.u, ...c.beyond } } : c.ringBeyond ? ringBeyond(valid, c.ringBeyond) : valid;
  const negative = !!(c.beyond || c.ringBeyond);
  let shift = 0;
  const spec = accessories.parts.find((s) => s.code === c.code)!;
  const { s, checks } = await check(`${name} generator`, () => {
    if (c.beyond) assert.throws(() => accessories.params(22, {}, { ...c.options, ...c.beyond }), /U holder/);
    // the generator refuses it (its item, its height / reach or its section not the rule's), or, a fit a printer may need
    // (preload, opening), accepts it with its CAD warning; a part moved by hand (shift) is no parameter at all
    const b = c.ringBeyond;
    if (b && (b.preload !== undefined || b.opening !== undefined))
      assert.ok(accessories.params(22, {}, { itemDiameter: p.itemDiameter, bore: p.bore, mouth: p.mouth }).warnings
        .some((w) => /^CAD (preload|opening)/.test(w)), `${name}: no CAD warning for its fit`);
    else if (b && !b.shift) assert.throws(() => spec.build(p), b.refuse!, `${name}: not refused for its reason`);
    // a broken part: the ring moved toward the plate until its root wall circle stands 3 mm in the cover's removal path (the
    // arm tapers, so its real outline less: it must still block the path), the interface unchanged
    const into = () => { const d = ringLayout(p.bore, p.mouth, p.ring.extension, p.ring.section), sec = p.ring.section;
      return -((d.oy - 5) - (27.3 + sec.coverTravel + Math.sqrt(Math.max(0, d.ro ** 2 - 11.3 ** 2))) + 3); };
    if (b?.shift) shift = into();
    const s = c.beyond ? uHolderSolid(p) : b?.shift
      ? hookBase(p.fits.dovetail).fuse(ringSolid(p.bore, p.mouth, p.ring.extension, -14, p.ring.height, true, p.ring.section)
        .translate([0, shift, 0])).translate([0, p.DY, 0])
      : b ? ringHolderOf(p, p.ring.section) : spec.build(p);
    if (!isValid(s) || countTopo(s, 'SOLID') !== 1) throw new Error(`${name}: invalid solid`);
    if (c.ringBeyond?.mating) {                     // its generator mating check must fail (the cover's path)
      const named = accessoryMatingOf(p, s).filter((r) => r.name.includes(c.ringBeyond!.mating!));
      if (!named.length || named.some((r) => r.ok)) throw new Error(`${name}: mating '${c.ringBeyond.mating}' did not fail`);
      return { s, checks: named };
    }
    // (a negative: its requested dimensions measured on it; the mating checks refuse its out-of-range selection)
    const checks = negative ? holderGeometry(p, s, c.code) : accessories.mating!(p, { [c.code]: s });
    const bad = checks.filter((r) => !r.ok);
    if (bad.length) throw new Error(JSON.stringify(bad));
    if (negative || c.sweep) return { s, checks };
    // The same geometry gate must reject a requested value different from the built part.
    // (below Ø35 the rule fixes the reach, so the wrong request is made by hand: the generator would refuse it)
    const wrong = c.code === 'ring-holder' && ringFixedBelow(p.itemDiameter) ? { ...p, ring: { ...p.ring, reach: p.ring.reach - 1 } }
      : accessories.params(22, {}, c.code === 'u-holder'
        ? { ...c.options, pocketDepth: p.u.pocketDepth === 40 ? 41 : p.u.pocketDepth - 1 }
        : { ...c.options, ringReach: p.ring.reach + (Math.abs(p.ring.reach - p.ring.minimumReach) < 1e-9 ? 1 : -1) });
    if (!holderGeometry(wrong, s, c.code).some((r) => !r.ok)) throw new Error('Requested-dimension negative escaped');
    return { s, checks };
  });
  await check(`${name} export`, async () => {
    writeFileSync(join(OUT, `${name}.step`), await stepBytes(s));
    // Export through the production STL writer, with its zero-area triangle guard.
    const pose = printPose(s, spec.printRotation);
    writeFileSync(join(OUT, `${name}.stl`), stlBytes(pose.shape, spec.mesh.tolerance, spec.mesh.angularTolerance).bytes);
    writeFileSync(join(OUT, `${name}.json`), JSON.stringify({ name, ...c, requested: p, ...(shift ? { ringShift: shift } : {}), checks,
      seconds: (performance.now() - t) / 1000 }, null, 2));
  });
  s.delete();
}

let failed = false;
const names = process.argv.slice(2).filter((a) => a !== '--serve');
if (!names.length && !process.argv.includes('--serve')) throw new Error('holder_build.ts: name a case, or --serve');   // nothing to build is never a pass
for (const name of names) await build(name).catch(() => { failed = true; });
if (process.argv.includes('--serve')) {
  for await (const line of createInterface({ input: process.stdin })) {
    if (line.trim()) await build(line.trim()).catch(() => { failed = true; });
    say(`IDLE`);
  }
  say('BYE');                                        // the end of its input: the runner asked it to finish
}
process.exit(failed ? 1 : 0);

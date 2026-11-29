// The generator page's words: what a visitor reads on the page and in the kit, in plain words (README "The rules", the page's words:
// short, direct, no project terms; every number exact). The families (src/) write their messages for the
// checks; the page says them here in plain words, keeping every number. A library message with no plain form here is
// shown as it is, never hidden. Pure code: the page, catalog.ts and the worker all read it.
import type { Fits } from '../src/lib/fits.ts';

const r3 = (v: number) => Math.round(v * 1000) / 1000;
import type { KitProgress } from './protocol.ts';
export const num = (v: number) => String(r3(v));
/** "a to b mm" */
export const span = (a: number, b: number, unit = ' mm') => `${num(a)} to ${num(b)}${unit}`;

/** The fits a visitor may set: label, what it does, its step. */
export const FIT_TEXT: Record<keyof Fits, { label: string; what: string }> = {
  dovetail: { label: 'Hook dovetail, mm/side', what: 'Lower is tighter.' },
  coverPlugCrush: { label: 'Cover plug grip, mm', what: 'Higher is tighter.' },
  nutGrip: { label: 'M4 nut grip, mm', what: 'Higher is tighter.' },
  railKey: { label: 'Rail key, mm/side', what: 'Lower is tighter.' },
  ringItemDiameter: { label: 'Ring item Ø, mm', what: 'Item diameter.' },
  ringBore: { label: 'Ring bore Ø, mm', what: 'Lower is tighter.' },
  ringMouth: { label: 'Ring mouth, mm', what: 'Lower is tighter.' },
};
/** A fit's short name, for sentences. */
export const fitName = (k: keyof Fits) => FIT_TEXT[k].label.replace(/, mm(\/side)?$/, '');

/** The family behind a set, in the page's words. */
export const FAMILY_NAME: Record<string, string> = { band: 'Wall clamp', rail: 'Rail', 'hook-clamp': 'Hook clamp',
  accessories: 'Hooks and holders' };

/** The printer note, inside Fits (where a visitor can act on it; "Not load-rated." is in the page's footer and the
 *  kit's text file: README "The rules"). */
export const FITS_NOTE = 'Tuned for one printer; adjust if parts print tight or loose.';

/** The one line a page of a revision that is gone shows. */
// a file of the page's revision did not load before the page was whole: the site updated, or the connection dropped
export const INCOMPLETE = "This page didn't load completely. Reload it.";

/** Why a download, an export or the kit is off. */
export const OFF = {
  typing: 'editing a value',
  // shown only while a build of the new settings is waiting or running (a stopped builder says so instead: stopped)
  changed: 'settings changed; rebuilding',
  building: 'building parts',
  notBuilt: 'not built',
  // the page fails closed: nothing is handed over until every file of its revision has loaded (app.ts, establishWhole)
  loading: 'page still loading',
  // shown only once a build is done (while one runs: building) and a set's check did not run, which the worker skips
  // exactly when a part of the set failed ("checking fit" would be false then: nothing is checking)
  notChecked: 'fit not checked: a part failed',
  // a part shown with the product (the hook clamp a hook hangs in) failed to build: the table says which and why
  contextFailed: (label: string) => `${label} (shown with it) failed to build`,
  stopped: 'builder stopped; reload the page',
  // the page's revision is gone (a deploy since it loaded): its worker, wasm or a drawing answers 404
  incomplete: 'the page did not load completely; reload it',
  checkCouldNotRun: (e: string) => `fit check failed to run: ${plainWords(e)}`,
  checkFails: (name: string) => `fit check failed: ${plainWords(name)}`,
  refused: 'fix refused setting above',
  kitBusy: 'building kit',
  late: 'settings changed during build',
};

/** The library's warnings in plain words (the numbers kept). `rodFor`: the rod from which the hook clamp's cover clears
 *  the hook by the full margin. Anything not matched is returned as it is. */
export function plainWarning(w: string, rodFor?: number): string {
  let m: RegExpMatchArray | null;
  if ((m = w.match(/^(dovetail|coverPlugCrush) (-?[\d.]+) mm is outside the shared CAD fit screen (-?[\d.]+)\.\.(-?[\d.]+) mm\./))) {
    return `${fitName(m[1] as keyof Fits)} ${m[2]} mm is outside the checked ${m[3]} to ${m[4]} mm: use only to offset a tight or loose printer.`;
  }
  if ((m = w.match(/^CAD plug removal clearance (-?[\d.]+) mm is below the ([\d.]+) mm clearance screen/))) {
    return `Cover clears the hook by ${m[1]} mm (below ${m[2]} mm), so it may scrape on removal`
      + `${rodFor ? `; Ø${num(rodFor)} mm or thicker clears it` : ''}.`;
  }
  if ((m = w.match(/^CAD preload ([\d.]+) mm\/side exceeds the ([\d.]+) mm/))) {
    return `Ring grips ${m[1]} mm/side (over checked ${m[2]} mm): sustained strain over 0.5 % may crack it unless your printer prints loose.`;
  }
  if ((m = w.match(/^CAD preload ([\d.]+) mm\/side is below the ([\d.]+) mm/))) {
    return `Ring grips ${m[1]} mm/side (below checked ${m[2]} mm): item may not stay held unless your printer prints tight.`;
  }
  if ((m = w.match(/^CAD opening ([\d.]+) mm\/arm exceeds the ([\d.]+) mm/))) {
    return `Ring mouth opens ${m[1]} mm/arm (over checked ${m[2]} mm): push-in exceeds 80 N and snap strain exceeds 1.5 % unless your printer prints loose.`;
  }
  if ((m = w.match(/^CAD opening ([\d.]+) mm\/arm is below the ([\d.]+) mm/))) {
    return `Ring mouth opens ${m[1]} mm/arm (below checked ${m[2]} mm): item may slip out unless your printer prints tight.`;
  }
  if ((m = w.match(/^Item diameter ([\d.]+) mm is outside the CAD load\/contact qualification at ([\d.]+)\.\.([\d.]+) mm/))) {
    return `Item Ø${m[1]} mm is outside the checked ${m[2]} to ${m[3]} mm: the ring may not hold it.`;
  }
  if ((m = w.match(/^CAD root stress ([\d.]+) MPa exceeds ([\d.]+) MPa at 5 kg/))) {
    return `Root stress is ${m[1]} MPa at 5 kg (over checked ${m[2]} MPa): use a shorter reach.`;
  }
  return plainWords(w);
}

/** A bolt that differs from the usual one, as a warning: `usual` is the usual length, `rule` why this rod takes another. */
export const boltWarning = (item: string, usual: number, rule: string) =>
  `Use ${item.replace(/^ISO 4762 /, '').replace(/ x /g, ' × ')} bolts instead of M4 × ${usual}: ${rule}.`;


/** Why each range is what it is, in plain words (the families' own reasons: holderParams.ts U_RANGES / RING_RANGES, the
 *  rail's and the hooks' offered ranges, fits.ts). Every range refusal ends with its reason (two had
 *  once lost theirs); the page check refusal-reasons holds each refusal to this table. */
export const REASONS = {
  rod: 'only this range is checked',
  rodHooks: 'the cover hits the hook when removed',
  railRods: 'rail splits are checked only for 1 to 10 dowels',
  spacingLow: 'the rail joint would hit the next clamp',
  spacingHigh: 'a one-dowel piece would not fit a 200 mm bed',
  pictureSpacing: 'the drawing uses the rail spacing range',
  bedLow: 'the rail pieces would not fit',
  bedHigh: 'larger beds are not checked, so enter 340',
  reachLow: 'shorter hooks are not checked',
  reachHigh: 'longer hooks exceed 7 MPa root stress at 5 kg',
  pocketWidth: 'back-wall bending, arm spread and internal cavities are checked only in this range',
  mouthGap: 'lips, inner corners and 6.5 mm tips are checked only in this range',
  pocketDepth: 'arm bending and clamp load are checked only in this range',
  standOffLow: 'the cover needs 4 mm to come off',
  standOffHigh: 'farther out the neck bends and loads the clamp too much',
  height: 'cavity roofs, rim stiffness and printability are checked only in this range',
  mouthVsWidth: 'R6 inner corners must end before the rounded lips',
  heightVsWidth: 'shorter walls let the arms spread more than the default under load',
  ringReachLow: 'closer, the neck hits the cover',
  ringReachHigh: 'farther out the ring sags and loads the clamp too much',
  ringHeightLow: 'a shorter ring twists and sags under load',
  ringHeightHigh: 'a taller ring takes too much push-in force',
  ringItemLow: 'a smaller ring would not hold the item without friction',
  ringItemHigh: 'larger rings are not checked',
  // the item Ø field's hint (said where the visitor sets the diameter) and the fixed fields' hint. 35 is a
  // boundary inside the 23 to 40 range, never said as a limit of the item: "item Ø below 35" was read as the
  // largest item (the page check `texts` catches "below 35" / "below Ø35")
  ringUntested: 'sizes under 35 not print-tested',
  ringFixed: 'Follows item Ø; adjustable for items Ø35 mm and up',
  // a height or reach other than the rule's for an item under Ø35 (only a forced one: the fields are fixed there)
  ringFixedWhy: 'for items under Ø35 mm the item diameter sets the ring height and reach',
  fit: 'only this range is checked',
  mouthBore: 'the item goes in through the mouth and is held by the bore',
  kitCount: 'limit is 50 per item',
  kitRods: 'rail splits are checked only for 1 to 10 dowels',
  perRod: 'one at each end, then at most 730 mm apart',
};

/** A part's name as the library gives it, said plainly: the rail's pieces by where they go ("Rail piece, left end,
 *  2 dowels", not "Rail piece E2K (2 rods)"), the hook clamp's halves ("Back half", not "Rear saddle"). */
export function partName(label: string): string {
  const m = label.match(/^Rail piece ([ES])(\d+)([EK]) \((\d+) rods?\)$/);
  if (m) {
    const where = m[1] === 'E' ? (m[3] === 'E' ? 'whole row' : 'left end') : m[3] === 'E' ? 'right end' : 'middle';
    return `${where === 'whole row' ? 'Full-row rail' : `${where[0].toUpperCase()}${where.slice(1).replace(' end', '')} rail piece`} (${m[4]} dowel${m[4] === '1' ? '' : 's'})`;
  }
  // the J hook's library label names the default reach whatever the reach (the page shows the reach in its own field)
  return ({ 'Rear saddle': 'Back half', 'Front saddle': 'Front half', 'J hook (reach 35)': 'J hook' } as Record<string, string>)[label]
    ?? plainWords(label);
}
/** A hardware line as the library gives it, said plainly (the same item, its sizes with ×, a short note of where it
 *  goes). */
export const plainItem = (item: string) => item
  .replace('SPAX pan head 5 x 50, T20 (heads <= Ø10.5, <= 3.4 high)', 'SPAX pan head 5 × 50, T20 (head ≤ Ø10.5 × 3.4 mm)')
  .replace('fischer DuoPower 6 x 30 (Ø6 x 50 wall hole)', 'fischer DuoPower 6 × 30 (Ø6 × 50 mm hole)')
  .replace('(captive in the support)', '(wall support)').replace('(captive in the rear saddle)', '(hook clamp)')
  .replace('(hook lock, from below)', '(hook lock)').replace('(pressed into the tongue)', '(hook)')
  .replace(/ x (\d)/g, ' × $1');

/** Any text from the library or the worker (a check's name, an error, a part's label, a warning the page has no plain
 *  form for) in the page's words: the project is dowels.prepor.dev, so a rod is a dowel and the rod spacing the dowel
 *  spacing (README "The rules"); the rail's pieces and the hook clamp's halves by their plain names.
 *  The page passes every text the worker sends through it (app.ts onMessage). */
export const plainWords = (s: string) => s
  .replace(/Rail piece [ES]\d+[EK] \(\d+ rods?\)/g, (m) => partName(m))
  .replace(/\b([Rr])ear saddle/g, (_m, r: string) => (r === 'R' ? 'Back half' : 'back half'))
  .replace(/\b([Ff])ront saddle/g, (_m, f: string) => (f === 'F' ? 'Front half' : 'front half'))
  .replace(/\bsaddles\b/g, 'halves').replace(/\bsaddle\b/g, 'half').replace(/\bSaddle\b/g, 'Half')
  .replace(/\bpitch\b/g, 'dowel spacing').replace(/\bPitch\b/g, 'Dowel spacing')
  .replace(/\brods\b/g, 'dowels').replace(/\brod\b/g, 'dowel').replace(/\bRods\b/g, 'Dowels').replace(/\bRod\b/g, 'Dowel');
/** A kit's progress (the worker's data) as the page says it. */
export function kitProgressText(p: KitProgress): string {
  return p.step === 'part' ? `Building ${p.index}/${p.count}: ${partName(p.label)}`
    : p.step === 'check' ? `Checking fit (${FAMILY_NAME[p.family] ?? plainWords(p.family)})` : 'Packing zip';
}

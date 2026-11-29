// What the generator page offers: the products a person picks (the registry's families seen as things to print),
// their parameters within the offered ranges, the reason for anything refused, the warnings, the hardware, and the
// whole-wall kit. Pure parameter code (no OCCT): the page runs it on every change; the worker builds the plan's sets.
// Every number comes from the families (src/families/*): params(), offeredFor(), hardware(), notes(); the words a
// visitor reads come from texts.ts. The library keeps frame A and the coupon families; the page offers neither.
import { family } from '../src/families/index.ts';
import { offeredOf, partsOf } from '../src/lib/family.ts';
import type { HardwareItem } from '../src/lib/family.ts';
import { FITS, FIT_QUALIFIED, FIT_RANGES, fitRange, fitRefusal, fitWarnings } from '../src/lib/fits.ts';
import type { Fits } from '../src/lib/fits.ts';
import { RAIL_DEFAULTS, RAIL_OFFERED } from '../src/families/rail/params.ts';
import { U_DEFAULTS, U_RANGES, RING_DEFAULTS, RING_RANGES, uMinimumHeight, uReach, pairedHolderSeparation, ringMinimumHeight,
  ringMinimumReach, ringMaximumReach, ringQualified, ringSection, ringShown, ringBoreMouth, RING_FULL_FROM } from '../src/families/accessories/holderParams.ts';
import type { UDimensions } from '../src/families/accessories/holderParams.ts';
import { REACH_RANGE, rootStress } from '../src/families/accessories/params.ts';
import type { BuildSet, KitLine } from './protocol.ts';
import { partKey } from './protocol.ts';
import { REASONS, boltWarning, plainWords, fitName, num, partName, plainItem, plainWarning, span } from './texts.ts';

export type ProductId = 'band' | 'rail' | 'hook-clamp' | 'hooks' | 'ring-holder' | 'u-holder';
export type HookKind = 'j' | 'horn' | 'soft';
type V3 = [number, number, number];

export interface Selection {
  product: ProductId; rod: number; fits: Fits;
  rail: { n: number; pitch: number; maxLen: number };
  hook: { kind: HookKind; reach: number };
  u: UDimensions; ring: { reach: number; height: number };
}

export const DEFAULT_SELECTION: Selection = { product: 'band', rod: 22, fits: { ...FITS },
  rail: { n: RAIL_DEFAULTS.n, pitch: RAIL_DEFAULTS.pitch, maxLen: RAIL_DEFAULTS.maxLen },
  hook: { kind: 'j', reach: 35 }, u: { ...U_DEFAULTS }, ring: { reach: RING_DEFAULTS.reach, height: RING_DEFAULTS.height } };

/** rod: 'slider' for parts that touch the rod; 'datum' where D only places the hook clamp they hang in. */
export const PRODUCTS: { id: ProductId; label: string; rod: 'slider' | 'datum'; blurb: string }[] = [
  { id: 'band', label: 'Wall clamp', rod: 'slider', blurb: 'Mounts one dowel to the wall. Usually 3 per dowel.' },
  { id: 'rail', label: 'Rail', rod: 'slider', blurb: 'One wall-mounted row for several dowels, keyed in pieces.' },
  { id: 'hook-clamp', label: 'Hook clamp', rod: 'slider', blurb: 'Clamps onto a dowel to hold any hook or holder.' },
  { id: 'hooks', label: 'Hook', rod: 'datum', blurb: 'Slides into a hook clamp.' },
  { id: 'ring-holder', label: 'Ring holder', rod: 'datum', blurb: 'Holds a round item resting on the ring by a shoulder or head; grip alone is not proven.' },
  { id: 'u-holder', label: 'U holder', rod: 'datum', blurb: 'Two arms that hold an item by its neck.' },
];

export const HOOK_KINDS: { id: HookKind; label: string; code: string }[] = [
  { id: 'j', label: 'J', code: 'hook-j' }, { id: 'horn', label: 'Horn', code: 'hook-horn' }, { id: 'soft', label: 'Soft J', code: 'hook-soft' }];
export const ROD_PRESETS = [19.05, 22, 22.225, 25.4];

/** The fits a person may set (texts.ts FIT_TEXT has their words). */
export const FIT_FIELDS: { key: keyof Fits; step: number }[] = [
  { key: 'dovetail', step: 0.05 }, { key: 'coverPlugCrush', step: 0.05 }, { key: 'nutGrip', step: 0.05 },
  { key: 'railKey', step: 0.05 }, { key: 'ringBore', step: 0.05 }, { key: 'ringMouth', step: 0.05 },
];

const fmt = num;
const U_KEYS = Object.keys(U_DEFAULTS) as (keyof UDimensions)[];
export const U_LABELS: Record<keyof UDimensions, string> = { pocketWidth: 'Pocket width', mouthGap: 'Mouth gap',
  pocketDepth: 'Pocket depth', standOff: 'Stand-off', height: 'Height' };
/** How far a U holder sticks out, as the page shows it under its dimensions (and holder_values_check.ts asserts). */
export const uReachText = (u: UDimensions) => `Total reach: ${fmt(uReach(u))} mm from clamp.`;
/** Only the U holder's own dimensions, whatever else an object carries (a part's options take nothing more). */
export const uOptions = (u: UDimensions): UDimensions =>
  Object.fromEntries(U_KEYS.map((key) => [key, u[key]])) as unknown as UDimensions;
/** A holder's file name: its code, then its dimensions when they are not the defaults (U: width, mouth, depth,
 *  stand-off, height; Ring: item diameter, reach, height), so files of different holders never share a name. */
export function holderFileStem(code: string, u: UDimensions, given: { reach: number; height: number }, itemDiameter: number): string {
  if (code === 'u-holder' && U_KEYS.some((key) => u[key] !== U_DEFAULTS[key]))
    return `${code}-w${fmt(u.pocketWidth)}-m${fmt(u.mouthGap)}-d${fmt(u.pocketDepth)}-s${fmt(u.standOff)}-h${fmt(u.height)}`;
  const ring = ringShown(itemDiameter, given);                 // below Ø35: the rule's height and reach, as built
  if (code === 'ring-holder' && (itemDiameter !== FITS.ringItemDiameter || ring.reach !== RING_DEFAULTS.reach
    || ring.height !== RING_DEFAULTS.height))
    return `${code}-d${fmt(itemDiameter)}-r${fmt(ring.reach)}-h${fmt(ring.height)}`;
  return code;
}
const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

export interface PlanPart { key: string; family: string; code: string; label: string; role: 'main' | 'context'; offset: V3; color: string }
export interface Plan {
  refusal: string;
  sets: BuildSet[];
  parts: PlanPart[];
  warnings: string[];
  notes: string[];
  hardware: HardwareItem[];
  rods: { x: number; y?: number; R: number; z: [number, number] }[];
  wallY: number;
  pieces?: { code: string; perRow: number; perWall: number; length: number }[];
  stress?: { reach: number; mpa: number; j35: number; ratio: number; equalKg: number };
}

const COLORS = ['#aab3bb', '#c9bfae', '#a7bba9', '#bcaebb', '#b9b39f', '#a9b6c4', '#c4aeae', '#aec4bd'];

// ------------------------------------------------------------------------------------------- refusals, in plain words
// Each one sentence: what is wrong, its range, and why (texts.ts REASONS; the page check refusal-reasons holds them to it).
const outside = (what: string, lo: number, hi: number, why: string, unit = ' mm') => `${what} is outside ${span(lo, hi, unit)}: ${why}.`;

/** Why the fits are refused ('' when accepted). The library's fitRefusal decides; this says it plainly. */
export function fitRefusalText(f: Fits): string {
  const why = fitRefusal(f);
  if (!why) return '';
  for (const k of Object.keys(FIT_RANGES) as (keyof Fits)[]) {
    const r = fitRange(k, f), v = f[k];
    if (!Number.isFinite(v)) return `${fitName(k)} must be a number (${span(r.min, r.max)}).`;
    if (!(v >= r.min - 1e-9 && v <= r.max + 1e-9)) {
      return outside(k === 'ringItemDiameter' ? `Item Ø${fmt(v)} mm` : `${fitName(k)} ${fmt(v)} mm`, r.min, r.max, k !== 'ringItemDiameter' ? REASONS.fit
        : v < r.min ? REASONS.ringItemLow : REASONS.ringItemHigh);
    }
  }
  if (!(f.ringMouth < f.ringBore)) return `Ring mouth (${fmt(f.ringMouth)} mm) must be smaller than ring bore (${fmt(f.ringBore)} mm): ${REASONS.mouthBore}.`;
  return `Fits refused: ${plainWords(why)}.`;
}

/** Why the rod is refused for family `id` at these fits ('' when offered). */
function rodRefusal(id: string, rod: number, fits: Fits): string {
  const o = offeredOf(family(id), fits);
  if (!Number.isFinite(rod)) return `Dowel Ø must be a number (Ø${fmt(o.min)} to ${fmt(o.max)} mm).`;
  if (rod >= o.min - 1e-9 && rod <= o.max + 1e-9) return '';
  if (id === 'accessories' && rod < o.min) {
    return `Dowel Ø${fmt(rod)} mm is too thin for the hook clamp (Ø${fmt(o.min)} to ${fmt(o.max)} mm): ${REASONS.rodHooks}.`;
  }
  return `Dowel Ø${fmt(rod)} mm is outside Ø${fmt(o.min)} to ${fmt(o.max)} mm: ${REASONS.rod}.`;
}

/** Why rail settings are refused ('' when offered). */
function railRefusal(o: Selection['rail']): string {
  const R = RAIL_OFFERED;
  if (!(Number.isInteger(o.n) && o.n >= R.n.min && o.n <= R.n.max)) return `Rail takes ${R.n.min} to ${R.n.max} dowels, not ${o.n}: ${REASONS.railRods}.`;
  return spacingRefusal(o.pitch) || bedRefusal(o.maxLen);
}
/** The rod spacing (rod to rod) a rail is checked for. */
function spacingRefusal(pitch: number): string {
  const R = RAIL_OFFERED.pitch;
  if (!Number.isFinite(pitch)) return `Dowel spacing must be a number (${span(R.min, R.max)}).`;
  if (pitch < R.min || pitch > R.max) return outside(`Dowel spacing ${fmt(pitch)} mm`, R.min, R.max, pitch < R.min ? REASONS.spacingLow : REASONS.spacingHigh);
  return '';
}
/** Why the kit's picture does not draw a wall of wall clamps at this dowel spacing ('' when it does): for wall clamps
 *  the spacing sets only the picture, which draws the spacings the rail is made for. */
export function pictureSpacingRefusal(pitch: number): string {
  const R = RAIL_OFFERED.pitch;
  if (!Number.isFinite(pitch)) return `Dowel spacing must be a number (${span(R.min, R.max)}).`;
  if (pitch < R.min || pitch > R.max) return outside(`Dowel spacing ${fmt(pitch)} mm`, R.min, R.max, REASONS.pictureSpacing);
  return '';
}
function bedRefusal(maxLen: number): string {
  const R = RAIL_OFFERED.maxLen;
  if (!Number.isFinite(maxLen)) return `Printer bed must be a number (${span(R.min, R.max)}).`;
  if (maxLen < R.min || maxLen > R.max) return outside(`Printer bed ${fmt(maxLen)} mm`, R.min, R.max, maxLen < R.min ? REASONS.bedLow : REASONS.bedHigh);
  return '';
}

function reachRefusal(reach: number): string {
  if (!Number.isFinite(reach)) return `Reach must be a number (${span(REACH_RANGE.min, REACH_RANGE.max)}).`;
  if (reach < REACH_RANGE.min || reach > REACH_RANGE.max) {
    return outside(`Reach ${fmt(reach)} mm`, REACH_RANGE.min, REACH_RANGE.max, reach < REACH_RANGE.min ? REASONS.reachLow : REASONS.reachHigh);
  }
  return '';
}

/** A U holder dimension's reason, at the end it is past. */
const uReason = (key: keyof UDimensions, low: boolean) => (key === 'standOff' ? (low ? REASONS.standOffLow : REASONS.standOffHigh) : REASONS[key]);
/** Why U holder dimensions are refused ('' when offered): the library's rules (holderParams.ts uDimensions), its order. */
export function uRefusal(u: UDimensions): string {
  for (const key of U_KEYS) {
    const r = U_RANGES[key], v = u[key], name = U_LABELS[key].toLowerCase();
    if (!Number.isFinite(v)) return `${U_LABELS[key]} must be a number (${span(r.min, r.max)}).`;
    if (v < r.min - 1e-9 || v > r.max + 1e-9) return outside(`${U_LABELS[key]} ${fmt(v)} mm`, r.min, r.max, uReason(key, v < r.min));
  }
  if (u.mouthGap > u.pocketWidth - 18.5 + 1e-9) {
    return `Mouth gap ${fmt(u.mouthGap)} mm is too wide for a ${fmt(u.pocketWidth)} mm pocket (max ${fmt(u.pocketWidth - 18.5)} mm, 18.5 mm narrower): ${REASONS.mouthVsWidth}.`;
  }
  const h = uMinimumHeight(u.pocketWidth);
  if (u.height < h - 1e-9) return `A ${fmt(u.pocketWidth)} mm pocket needs at least ${fmt(h)} mm height, not ${fmt(u.height)} mm: ${REASONS.heightVsWidth}.`;
  return '';
}

/** Why Ring holder dimensions are refused ('' when offered): the library's rules (holderParams.ts ringDimensions). Below
 *  Ø35 the height and reach are the rule's (ringShown), so nothing there can be refused. */
export function ringRefusal(itemDiameter: number, bore: number, given: { reach: number; height: number }): string {
  const ring = given;
  const lo = ringMinimumReach(bore, ringSection(itemDiameter)), hi = ringMaximumReach(itemDiameter), hlo = ringMinimumHeight(itemDiameter), hhi = RING_RANGES.height.max;
  if (itemDiameter < RING_FULL_FROM) {
    // the rule's height and reach, which the page's fields show (fixed) and a diameter change sets: anything else is refused
    const r = ringSection(itemDiameter);
    for (const [what, v, want] of [['Ring height', ring.height, r.height], ['Reach', ring.reach, r.reach]] as const)
      if (!(Math.abs(v - want) <= 1e-6))
        return `${what} ${fmt(v)} mm is not the ${fmt(want)} mm a Ø${fmt(itemDiameter)} mm item sets: ${REASONS.ringFixedWhy}.`;
    return '';
  }
  if (!Number.isFinite(ring.reach)) return `Reach must be a number (${span(lo, hi)}).`;
  if (ring.reach < lo - 1e-9 || ring.reach > hi + 1e-9) {
    return outside(`Reach ${fmt(ring.reach)} mm`, lo, hi, ring.reach < lo ? REASONS.ringReachLow : REASONS.ringReachHigh).replace(' mm:', ' mm for this ring:');
  }
  if (!Number.isFinite(ring.height)) return `Ring height must be a number (${span(hlo, hhi)}).`;
  if (ring.height < hlo - 1e-9 || ring.height > hhi + 1e-9) {
    return outside(`Ring height ${fmt(ring.height)} mm`, hlo, hhi, ring.height < hlo ? REASONS.ringHeightLow : REASONS.ringHeightHigh)
      .replace(' mm:', ` mm for a Ø${fmt(itemDiameter)} mm item:`);
  }
  return '';
}

/** Sum the hardware lines with the same item. */
export function sumHardware(lines: HardwareItem[]): HardwareItem[] {
  const out = new Map<string, HardwareItem>();
  for (const l of lines) {
    const o = out.get(l.item);
    if (o) o.qty += l.qty; else out.set(l.item, { ...l });
  }
  return [...out.values()];
}

/** The hardware of `qty` of part `code` of a set. */
function hardwareOf(set: BuildSet, code: string, qty = 1): HardwareItem[] {
  const f = family(set.family);
  if (!f.hardware) return [];
  const p = f.params(set.rod, set.fits, set.options);
  return f.hardware(p, code).map((h) => ({ ...h, family: set.family, rod: set.rod, qty: h.qty * qty }) as HardwareItem);
}
/** A hardware line that differs from the usual one (its `why`), as a warning in plain words. */
function hardwareWarning(h: HardwareItem): string {
  const x = h as HardwareItem & { family?: string; rod?: number };
  const L = Number(/M4 x (\d+)/.exec(h.item)?.[1]);
  if (x.family === 'band' && L) return boltWarning(h.item, 20, `below Ø21.5 mm, M4 × 20 hits the cover`);
  if (x.family === 'hook-clamp' && L) return boltWarning(h.item, 30, `on a Ø${fmt(x.rod!)} mm dowel, M4 × 30 is too ${L > 30 ? 'short' : 'long'}`);
  return `${h.item}: ${h.why}.`;
}
/** Hardware lines as the page and the kit list them: no family, rod or reason (the warnings say those). */
const listed = (lines: HardwareItem[]) => sumHardware(lines.map((h) => ({ item: plainItem(h.item), qty: h.qty })));

function hookCode(kind: HookKind) { return HOOK_KINDS.find((k) => k.id === kind)!.code; }

/** Everything the page shows for a selection. Never throws: a refused selection has its reason. */
export function plan(sel: Selection): Plan {
  const out: Plan = { refusal: '', sets: [], parts: [], warnings: [], notes: [], hardware: [], rods: [], wallY: 0 };
  const why = fitRefusalText(sel.fits);
  if (why) { out.refusal = why; return out; }
  const add = (set: BuildSet, codes: string[], offsets: Record<string, V3> = {}) => {
    out.sets.push(set);
    const f = family(set.family), p = f.params(set.rod, set.fits, set.options);
    const specs = partsOf(f, p);
    for (const code of codes) {
      const s = specs.find((x) => x.code === code);
      out.parts.push({ key: partKey(set.family, code), family: set.family, code, label: partName(s?.label ?? code), role: set.role,
        offset: offsets[code] ?? [0, 0, 0], color: COLORS[out.parts.length % COLORS.length] });
    }
    return p;
  };
  const fits = sel.fits, rod = sel.rod;
  const hw: HardwareItem[] = [];
  try {
    // the hook clamp the hooks and holders hang in (the preview's context, its hardware too)
    const clamp = (role: 'main' | 'context'): BuildSet => ({ family: 'hook-clamp', rod, fits, options: {}, codes: ['clamp-rear', 'clamp-front', 'cover'], role });
    if (sel.product === 'band' || sel.product === 'hook-clamp') {
      const id = sel.product;
      out.refusal = rodRefusal(id, rod, fits);
      if (out.refusal) return out;
      const f = family(id);
      const p = f.params(rod, fits, {});
      const codes = partsOf(f, p).filter((s) => !s.feature).map((s) => s.code);
      add({ family: id, rod, fits, options: {}, codes, role: 'main' }, codes);
      if (id === 'hook-clamp') add({ family: 'accessories', rod, fits, options: { only: ['hook-j'] }, codes: ['hook-j'], role: 'context' }, ['hook-j']);
      for (const c of codes) hw.push(...hardwareOf(out.sets[0], c));
      out.warnings.push(...fitWarnings(p.fits).map((w) => plainWarning(w)));
      out.wallY = p.WALL_Y; out.rods.push({ x: 0, R: p.R, z: id === 'band' ? [-38, 20] : [-40, 34] });
    } else if (sel.product === 'rail') {
      const o = sel.rail;
      out.refusal = railRefusal(o) || rodRefusal('rail', rod, fits);
      if (out.refusal) return out;
      const f = family('rail');
      const p = f.params(rod, fits, { n: o.n, pitch: o.pitch, maxLen: o.maxLen });
      const codes = partsOf(f, p).map((s) => s.code).filter((c) => c !== 'rail-key-coupon');
      add({ family: 'rail', rod, fits, options: { n: o.n, pitch: o.pitch, maxLen: o.maxLen }, codes, role: 'main' }, codes);
      const counts = new Map<string, number>();
      for (const x of p.pieces) counts.set(x.code, (counts.get(x.code) ?? 0) + 1);
      out.pieces = [...counts].map(([code, k]) => {
        const x = p.pieces.find((q: { code: string }) => q.code === code);
        return { code: `rail-${code.toLowerCase()}`, perRow: k, perWall: 3 * k, length: Math.round((x.x1 - x.x0 + (x.right === 'knob' ? p.SEC.length : 0)) * 1000) / 1000 };
      });
      for (const pc of out.pieces) hw.push(...hardwareOf(out.sets[0], pc.code, pc.perWall));
      hw.push(...hardwareOf({ family: 'band', rod, fits, options: {}, codes: [], role: 'main' }, 'band-front', 3 * o.n));
      out.notes.push(`For 3 rows, also print ${3 * o.n} fronts, ${3 * o.n} covers and ${o.n} top caps from Wall clamp.`);
      out.warnings.push(...fitWarnings(p.fits).map((w) => plainWarning(w)));
      out.wallY = p.WALL_Y;
      for (const x of p.pieces) for (const rx of x.rods) out.rods.push({ x: rx, R: p.band.R, z: [-38, 20] });
    } else {
      const code = sel.product === 'hooks' ? hookCode(sel.hook.kind) : sel.product;
      const reach = sel.hook.reach;
      out.refusal = (sel.product === 'hooks' ? reachRefusal(reach) : '') || rodRefusal('accessories', rod, fits)
        || (sel.product === 'u-holder' ? uRefusal(sel.u) : '')
        || (sel.product === 'ring-holder' ? ringRefusal(fits.ringItemDiameter, fits.ringBore, sel.ring) : '');
      if (out.refusal) return out;
      const ring = ringShown(fits.ringItemDiameter, sel.ring);
      const options = sel.product === 'hooks' ? { only: [code], reach } : sel.product === 'u-holder'
        ? { only: [code], ...uOptions(sel.u) } : { only: [code], ringReach: ring.reach, ringHeight: ring.height };
      const p = add({ family: 'accessories', rod, fits, options, codes: [code], role: 'main' }, [code]);
      add(clamp('context'), ['clamp-rear', 'clamp-front', 'cover']);
      hw.push(...hardwareOf(out.sets[0], code), ...hardwareOf(out.sets[1], 'clamp-front'));
      const rodFor = Number(family('accessories').notes(p).rod_for_0_30_mm_clearance);
      out.warnings.push(...p.warnings.map((w: string) => plainWarning(w, rodFor)));
      if (sel.product === 'hooks') {
        const s = rootStress(reach, fits.dovetail), j = rootStress(35, fits.dovetail);
        out.stress = { reach, mpa: s.stressMPa, j35: j.stressMPa, ratio: s.stressMPa / j.stressMPa, equalKg: 5 * j.stressMPa / s.stressMPa };
      }
      // the Ring holder's limit (its item rests on the ring by a shoulder or head) is in its blurb, under the picker
      if (sel.product === 'u-holder') {
        const sep = pairedHolderSeparation(p.u.pocketWidth + 24, p.u.pocketWidth + 24, p.u.height);
        if (sep) out.notes.push(`At 90 mm dowel spacing, stagger two U holders by ${fmt(sep)} mm vertically.`);
      }
      out.wallY = p.WALL_Y; out.rods.push({ x: 0, R: rod / 2, z: [-40, 34] });
    }
    for (const h of hw) if (h.why) out.warnings.push(hardwareWarning(h));
    out.hardware = listed(hw);
  } catch (e) {
    out.refusal = `Could not build: ${plainWords(msg(e))}.`;
    out.sets = []; out.parts = []; out.hardware = [];
  }
  return out;
}

/** The fit field's accepted range and its checked range (outside it a warning), at these fits. */
export function fitBands(key: keyof Fits, f: Fits) {
  const r = fitRange(key, f), g = ringQualified(f.ringItemDiameter);
  const q = key === 'ringBore' ? { min: f.ringItemDiameter - 2 * g.preload.max, max: f.ringItemDiameter - 2 * g.preload.min }
    : key === 'ringMouth' ? { min: f.ringItemDiameter - 2 * g.opening.max, max: f.ringItemDiameter - 2 * g.opening.min }
    : FIT_QUALIFIED[key as keyof typeof FIT_QUALIFIED];
  // the default a fit field shows: the ring's bore and mouth at this item at the default fit (the rule's)
  const d = key === 'ringBore' || key === 'ringMouth' ? ringBoreMouth(f.ringItemDiameter)[key === 'ringBore' ? 'bore' : 'mouth'] : FITS[key];
  return { accepted: r, qualified: q, default: d };
}

// ---------------------------------------------------------------------------------------------------------- the kit
export type KitItemId = 'hook-j' | 'hook-horn' | 'hook-soft' | 'ring-holder' | 'u-holder';
export interface KitSelection {
  mount: 'band' | 'rail'; n: number; pitch: number; rod: number; fits: Fits; covers: boolean; caps: boolean;
  /** Wall mounts on each rod: wall clamps, or rows of rail (PER_ROD). */
  perRod: number;
  u: UDimensions; ring: { reach: number; height: number };
  maxLen: number; items: { id: KitItemId; qty: number; reach: number }[];
}
export const KIT_MOUNTS: { id: KitSelection['mount']; label: string }[] = [{ id: 'band', label: 'Wall clamp' }, { id: 'rail', label: 'Rail' }];
export const KIT_ITEMS: { id: KitItemId; label: string; reach: boolean }[] = [
  { id: 'hook-j', label: 'J hook', reach: true }, { id: 'hook-horn', label: 'Horn hook', reach: true },
  { id: 'hook-soft', label: 'Soft J hook', reach: true }, { id: 'ring-holder', label: 'Ring holder', reach: false },
  { id: 'u-holder', label: 'U holder', reach: false }];
/** Wall mounts a rod (README "The generator page"), from the project's own rule for supports along a rod (README, options B
 *  and C): one at each end, then at most 730 mm apart. Its 1500 mm rods take 3 (z 20 / 750 / 1480); the main page's
 *  hero variants put 4 on a 2 m rod and 5 on a whole 2.4 m OBI rod (the longest rod the buying list has, 590 mm apart);
 *  fewer than 2 would not hold a rod at both ends. */
export const PER_ROD = { min: 2, max: 5, default: 3, rule: '2 to 5: ends plus max 730 mm spacing (3 for a 1.5 m dowel).' } as const;
export const DEFAULT_KIT: KitSelection = { mount: 'band', n: 5, pitch: 90, rod: 22, fits: { ...FITS }, covers: true, caps: true, perRod: PER_ROD.default,
  u: { ...U_DEFAULTS }, ring: { reach: RING_DEFAULTS.reach, height: RING_DEFAULTS.height },
  maxLen: RAIL_DEFAULTS.maxLen, items: [{ id: 'hook-j', qty: 4, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 },
    { id: 'hook-soft', qty: 0, reach: 35 }, { id: 'ring-holder', qty: 0, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] };

export interface KitPlan { refusal: string; lines: KitLine[]; text: Record<string, string>; warnings: string[] }

/** How many of one accessory a kit takes: a whole number 0 .. KIT_MAX_EACH. */
export const KIT_MAX_EACH = 50;
/** The most of one part a kit line may hold (the worker refuses more, or a fraction): 5 wall mounts a rod x 10 rods, and
 *  5 kinds of accessory x KIT_MAX_EACH on their own hook clamps. */
export const KIT_MAX_LINE = 5 * KIT_MAX_EACH;

/** The whole wall: its mount for n rods, the chosen accessories each on its own hook clamp; per part how many, and
 *  the parts and hardware list (the zip's text files). */
export function kitPlan(k: KitSelection): KitPlan {
  const out: KitPlan = { refusal: '', lines: [], text: {}, warnings: [] };
  const fits = k.fits, rod = k.rod, hw: HardwareItem[] = [];
  const why = fitRefusalText(fits);
  if (why) { out.refusal = why; return out; }
  const mount = KIT_MOUNTS.find((m) => m.id === k.mount);
  if (!mount) { out.refusal = `Wall mount '${k.mount}' is not offered: choose Wall clamp or Rail.`; return out; }
  if (!(Number.isInteger(k.n) && k.n >= 1 && k.n <= 10)) { out.refusal = `Kit takes 1 to 10 dowels, not ${k.n}: ${REASONS.kitRods}.`; return out; }
  const per = k.perRod, what = k.mount === 'rail' ? 'rows of rail' : 'wall clamps per dowel';
  if (!(Number.isInteger(per) && per >= PER_ROD.min && per <= PER_ROD.max)) {
    out.refusal = `Kit takes ${PER_ROD.min} to ${PER_ROD.max} ${what}, not ${per}: ${REASONS.perRod}.`;
    return out;
  }
  for (const i of k.items) {
    if (!(Number.isInteger(i.qty) && i.qty >= 0 && i.qty <= KIT_MAX_EACH)) {
      out.refusal = `${KIT_ITEMS.find((x) => x.id === i.id)?.label ?? i.id} count must be a whole number from 0 to ${KIT_MAX_EACH}, not ${i.qty}: ${REASONS.kitCount}.`;
      return out;
    }
  }
  const line = (set: BuildSet, code: string, qty: number, name = code) => {
    if (qty <= 0) return;
    out.lines.push({ set, code, qty, file: `${qty}x-${name}.stl` });
    hw.push(...hardwareOf(set, code, qty));
  };
  try {
    out.refusal = (k.mount === 'rail' ? railRefusal({ n: k.n, pitch: k.pitch, maxLen: k.maxLen }) : '') || rodRefusal(k.mount, rod, fits);
    if (out.refusal) return out;
    // every set is built whole and its family's mating checks run before any of its parts is exported (worker.ts)
    const band: BuildSet = { family: 'band', rod, fits, options: {}, codes: ['band-support', 'band-front', 'band-cover', 'band-cap'], role: 'main' };
    if (k.mount === 'band') {
      line(band, 'band-support', per * k.n); line(band, 'band-front', per * k.n);
      if (k.covers) line(band, 'band-cover', per * k.n);
      if (k.caps) line(band, 'band-cap', k.n);
    } else {
      const options = { n: k.n, pitch: k.pitch, maxLen: k.maxLen, extras: false };
      const p = family('rail').params(rod, fits, options);
      const counts = new Map<string, number>();
      for (const x of p.pieces) counts.set(`rail-${x.code.toLowerCase()}`, (counts.get(`rail-${x.code.toLowerCase()}`) ?? 0) + 1);
      const rail: BuildSet = { family: 'rail', rod, fits, options, codes: [...counts.keys()], role: 'main' };
      for (const [code, c] of counts) line(rail, code, per * c);
      line(band, 'band-front', per * k.n);
      if (k.covers) line(band, 'band-cover', per * k.n);
      if (k.caps) line(band, 'band-cap', k.n);
    }
    const items = k.items.filter((i) => i.qty > 0);
    const total = items.reduce((s, i) => s + i.qty, 0);
    if (total) {
      const r = rodRefusal('accessories', rod, fits)
        || (items.some((i) => i.id === 'u-holder') ? uRefusal(k.u) : '')
        || (items.some((i) => i.id === 'ring-holder') ? ringRefusal(fits.ringItemDiameter, fits.ringBore, k.ring) : '');
      if (r) { out.refusal = r; return out; }
      const clamp: BuildSet = { family: 'hook-clamp', rod, fits, options: {}, codes: ['clamp-rear', 'clamp-front', 'cover'], role: 'main' };
      for (const i of items) {
        const hook = i.id.startsWith('hook');
        if (hook && reachRefusal(i.reach)) { out.refusal = reachRefusal(i.reach); return out; }
        const ring = ringShown(fits.ringItemDiameter, k.ring);
        const options = hook ? { only: [i.id], reach: i.reach } : i.id === 'u-holder'
          ? { only: [i.id], ...uOptions(k.u) } : { only: [i.id], ringReach: ring.reach, ringHeight: ring.height };
        line({ family: 'accessories', rod, fits, options, codes: [i.id], role: 'main' }, i.id, i.qty,
          hook ? `${i.id}-r${fmt(i.reach)}` : holderFileStem(i.id, k.u, k.ring, fits.ringItemDiameter));
        const p = family('accessories').params(rod, fits, options);
        const rodFor = Number(family('accessories').notes(p).rod_for_0_30_mm_clearance);
        out.warnings.push(...p.warnings.map((w: string) => plainWarning(w, rodFor)));
      }
      line(clamp, 'clamp-rear', total); line(clamp, 'clamp-front', total);
      if (k.covers) line(clamp, 'cover', total, 'hook-clamp-cover');
    }
    out.warnings.push(...fitWarnings(fits).map((w) => plainWarning(w)));
    for (const h of hw) if (h.why) out.warnings.push(hardwareWarning(h));
    out.warnings = [...new Set(out.warnings)];
    const sum = listed(hw);
    const shownRing = ringShown(fits.ringItemDiameter, k.ring);
    const fitLine = (Object.keys(FIT_RANGES) as (keyof Fits)[]).map((key) => `${fitName(key).replace(/^[A-Z](?=[a-z])/, (c) => c.toLowerCase())} ${fmt(fits[key])}`).join(', ');
    const lines = [`Dowel wall kit · dowels.prepor.dev (${new Date().toISOString().slice(0, 10)})`, '',
      `Wall mount: ${mount.label}, ${k.n} dowels, ${per} ${k.mount === 'rail' ? 'rows of rail' : 'wall clamps per dowel'}, Ø${fmt(rod)} mm${k.mount === 'rail' ? `, dowel spacing ${fmt(k.pitch)} mm, printer bed ${fmt(k.maxLen)} mm` : ''}`,
      `Fits (mm): ${fitLine}`, '', 'Print (file names start with count):',
      ...out.lines.map((l) => `  ${l.qty} × ${l.file.replace(/^\d+x-/, '').replace(/\.stl$/, '')}`), '', 'Hardware:',
      ...sum.map((h) => `  ${h.qty} × ${h.item}`), '',
      ...(out.warnings.length ? ['Warnings:', ...out.warnings.map((w) => `  - ${w}`), ''] : []),
      // a holder the kit takes none of is not described
      ...(items.some((i) => i.id === 'ring-holder') ? [
        `Ring holder: item Ø${fmt(fits.ringItemDiameter)}, reach ${fmt(shownRing.reach)}, height ${fmt(shownRing.height)} mm. `
          + 'Item must rest on the ring by a shoulder or head; grip alone is not proven.'
          + (fits.ringItemDiameter < RING_FULL_FROM ? ' Not print-tested for items under Ø35 mm.' : '')] : []),
      ...(items.some((i) => i.id === 'u-holder') ? [`U holder: pocket ${fmt(k.u.pocketWidth)} × ${fmt(k.u.pocketDepth)}, `
        + `mouth ${fmt(k.u.mouthGap)}, stand-off ${fmt(k.u.standOff)}, height ${fmt(k.u.height)} mm (reach ${fmt(uReach(k.u))} mm).`] : []),
      ...(total ? ['Includes one hook clamp per hook or holder.'] : []),
      'Not load-rated.'];
    out.text['parts-and-hardware.txt'] = lines.join('\n') + '\n';
    out.text['kit.json'] = JSON.stringify({ mount: k.mount, dowels: k.n, perDowel: per, dowel: rod, spacing: k.pitch, maxLen: k.maxLen, fits, covers: k.covers, caps: k.caps,
      u: uOptions(k.u), ring: { reach: shownRing.reach, height: shownRing.height }, items, parts: out.lines.map((l) => ({ file: l.file, family: l.set.family, code: l.code, qty: l.qty, options: l.set.options })), hardware: sum }, null, 2) + '\n';
  } catch (e) {
    out.refusal = `Could not build kit: ${plainWords(msg(e))}.`;
    out.lines = [];
  }
  return out;
}


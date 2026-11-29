// The hooks and holders (a port of scripts/accessories.py's hooks, hook_shapes.py, ring_holder.py,
// u_holder.py and the historical fit coupons): the shared registry entry. Every part drops into the hook clamp's
// receiver; D is only where that receiver sits (the hooks' print geometry does not change with it). The smallest rod
// depends on the cover plugs' grip (offeredFor): the hook clamp's cover must clear the hook plate when it comes off.
import type { Family, Mating, PartSpec, SweepMode, SweepVariant } from '../../lib/family.ts';
import type { AccessoryParams, HookKind } from './params.ts';
import { buildHook } from './hooks.ts';
import { buildRingHolder } from './ring.ts';
import { buildUHolder, uCavities, uRightCollar } from './uHolder.ts';
import { buildFitCoupon, buildFitCoupon2, buildRingCoupon } from './coupons.ts';
import { accessoryParams, REACH_RANGE, rootStress, ringRangeReason, ROOT_STRESS_LIMIT_MPA } from './params.ts';
import { accessoryMating } from './mating.ts';
import { box } from '../../lib/geom.ts';
import { FITS } from '../../lib/fits.ts';
import type { Fits } from '../../lib/fits.ts';
import { HOOK_IF } from '../../lib/features/constants.ts';
import { M3 } from '../../lib/hardware.ts';
import { minimumRod, PLATE } from './interfaceParams.ts';
import { selectedFits } from './selectedFits.ts';
import { stageShape, storeStage } from './stages.ts';
import { uDimensionKey, uReach } from './holderParams.ts';
export { accessoryParams, REACH_RANGE, ROOT_STRESS_LIMIT_MPA } from './params.ts';
export { buildHook, buildRingHolder, buildUHolder, buildFitCoupon, buildFitCoupon2, buildRingCoupon };

/** A part of this family; `solids`: the historical coupon plates' specimens (11 / 12 / 3), `innerShells`: the
 *  U holder's two sealed pockets. */
export interface AccessorySpec extends PartSpec<AccessoryParams> { solids: number; innerShells?: number }
const MANIFEST: Record<string, string> = { 'hook-horn-35': 'hook-shapes', 'hook-horn-45': 'hook-shapes',
  'hook-soft-35': 'hook-shapes', 'hook-soft-45': 'hook-shapes', 'hook-soft-55': 'hook-shapes',
  'u-holder': 'u-holder', 'ring-holder': 'ring-holder', 'ring-coupon': 'ring-holder' };
function spec(code: string, label: string, build: AccessorySpec['build'], solids = 1, freecad = true): AccessorySpec {
  const j = code.startsWith('hook-j'), coupon = code.startsWith('fit-coupon');
  const swept = !(j || coupon);
  return { code, label, build, solids, printRotation: [0, 0, 0],
    mesh: { tolerance: j || coupon ? .08 : .02, angularTolerance: j || coupon ? .15 : code.startsWith('ring-holder') ? .1 : .05 },
    volumeRange: () => [100, 120000], parity: swept ? 'swept' : 'prismatic', ...(swept ? { printBudget: 'summed' as const } : {}),
    // the print pose of the FreeCAD original: manifest.json, else its own report (hook-shapes.json, u-holder.json),
    // else (ring-holder.json has none) derived from its print STL by the mesh parity
    ...(freecad ? { freecad: { step: `cad/accessories/${code}.step`, stl: `print/accessories/${code}.stl`,
      manifest: `cad/accessories/${MANIFEST[code] ?? 'manifest'}.json` } } : {}),
    ...(code.startsWith('u-holder') ? { innerShells: 2 } : {}) };
}
/** The U holder from the build's / sweep's prepared stages (right collar, cavities, then the body: never one
 *  worker), else built here (the page, a single part). */
const uKey = (p: AccessoryParams) => [p.D, p.fits.dovetail, p.DY, ...uDimensionKey(p.u)];
function uHolder(p: AccessoryParams) {
  return stageShape('u-holder-body', uKey(p)) ?? buildUHolder(p);
}
export const accessoryParts: AccessorySpec[] = [
  spec('hook-j', 'J hook (reach 35)', (p) => buildHook(p, 'j')),
  spec('hook-j-deep', 'J hook, deep (reach 45)', (p) => buildHook(p, 'j', 45)),
  ...([35, 45] as const).map((r) => spec(`hook-horn-${r}`, `Horn hook (reach ${r})`, (p) => buildHook(p, 'horn', r))),
  ...([35, 45, 55] as const).map((r) => spec(`hook-soft-${r}`, `Soft J hook (reach ${r})`, (p) => buildHook(p, 'soft', r))),
  spec('ring-holder', 'Ring holder', buildRingHolder), spec('u-holder', 'U holder', uHolder),
  spec('fit-coupon', 'Historical fit coupon (record)', buildFitCoupon, 11),
  spec('fit-coupon-2', 'Historical fit coupon 2 (record)', buildFitCoupon2, 12),
  spec('ring-coupon', 'Historical ring coupon (record)', buildRingCoupon, 3),
];
/** The page's hooks at any reach 35..55 (p.reach): J (hook-j above), Horn and Soft J. Not FreeCAD parts: their checks
 *  are the sweep's (mating) and the local `hooks` group (reach 35 / 45 / 55, root stress, mechanics). */
const reachParts: AccessorySpec[] = [
  spec('hook-horn', 'Horn hook', (p) => buildHook(p, 'horn'), 1, false),
  spec('hook-soft', 'Soft J hook', (p) => buildHook(p, 'soft'), 1, false),
];
const ALL = [...accessoryParts, ...reachParts];
const HOOKS = ['hook-j', 'hook-j-deep', 'hook-horn-35', 'hook-horn-45', 'hook-soft-35', 'hook-soft-45', 'hook-soft-55'];
const HISTORICAL = ['fit-coupon', 'fit-coupon-2', 'ring-coupon'];
/** The parts that hang in the hook clamp (the mating checks' subjects); the coupons don't. */
const mounted = (code: string) => !HISTORICAL.includes(code);

export type AccessoryFamilyParams = AccessoryParams & { only?: string[] };

function variants(mode: SweepMode): SweepVariant[] {
  const all = mode !== 'default';
  return [
    { label: 'J hooks', options: { only: ['hook-j', 'hook-j-deep'] }, offered: true },
    { label: 'Horn hooks', options: { only: ['hook-horn-35', 'hook-horn-45'] }, offered: true },
    { label: 'Soft J hooks', options: { only: ['hook-soft-35', 'hook-soft-45', 'hook-soft-55'] }, offered: true },
    { label: 'Ring holder', options: { only: ['ring-holder'] }, offered: true },
    { label: 'U holder (staged)', options: { only: ['u-holder'] }, offered: true, rods: all ? [19, 22, 26] : [22] },
    { label: 'historical coupons', options: { only: HISTORICAL }, offered: true, rods: [22] },
    // the accepted fits' ends (a printer's calibrated pick): the grip moves the smallest rod (offeredFor)
    { label: 'grip 1.25 (J, ring)', options: { only: ['hook-j', 'ring-holder'] }, fits: { coverPlugCrush: 1.25 }, offered: true,
      rods: [21, 22, 26] },
    { label: 'grip -0.10 (J, ring)', options: { only: ['hook-j', 'ring-holder'] }, fits: { coverPlugCrush: -0.1 }, offered: true,
      rods: [18.3, 22] },
    { label: 'dovetail +0.20 (J, ring)', options: { only: ['hook-j', 'ring-holder'] }, fits: { dovetail: 0.2 }, offered: true, rods: [22] },
    { label: 'dovetail -1.65 (J, ring)', options: { only: ['hook-j', 'ring-holder'] }, fits: { dovetail: -1.65 }, offered: true, rods: [22] },
    { label: 'reach 55 (Horn, Soft J)', options: { only: ['hook-horn', 'hook-soft'], reach: 55 }, offered: true, rods: [19, 22, 26] },
  ];
}

/** The hardware one part needs: the hook lock (M3 x 12 from below into the captive M3 nut). */
const lockHardware = () => [{ item: `ISO 4762 M3 x ${M3.length} (hook lock, from below)`, qty: 1 },
  { item: 'ISO 4032 M3 nut (pressed into the tongue)', qty: 1 }];

export const accessories: Family<AccessoryFamilyParams> = {
  id: 'accessories', label: 'Hooks and holders',
  params: (D, fits, options) => ({ ...accessoryParams(D, fits, options),
    ...((options as { only?: string[] } | undefined)?.only ? { only: (options as { only: string[] }).only } : {}) }),
  rod: (p) => p.D,
  parts: accessoryParts,
  partsFor: (p) => (p.only ? ALL.filter((s) => p.only!.includes(s.code)) : accessoryParts),
  offered: { min: minimumRod(FITS), max: 26 },
  offeredFor: (fits: Fits) => ({ min: minimumRod(selectedFits(fits)), max: 26 }),
  // the cover plugs clear the hook plate from the offered minimum (0 clearance), the 0.30 warning ends at + 0.6
  breakpoints: (p) => { const m = minimumRod(p.fits); return [m, m + 2 * PLATE.sideGap, m + 2 * PLATE.sideGap - 0.01].map((d) => Math.round(d * 1000) / 1000); },
  notes: (p) => ({ root_stress_5kg_MPa: rootStress(p.reach, p.fits.dovetail).stressMPa, root_stress_limit_MPa: ROOT_STRESS_LIMIT_MPA,
    root_stress_vs_j35: rootStress(p.reach, p.fits.dovetail).stressMPa / rootStress(35, p.fits.dovetail).stressMPa,
    minimum_compatible_rod_mm: minimumRod(p.fits),
    rod_for_0_30_mm_clearance: minimumRod(p.fits) + 2 * PLATE.sideGap,
    u_reach_mm: uReach(p.u), u_dimensions: JSON.stringify(p.u), ring_reach_mm: p.ring.reach, ring_height_mm: p.ring.height,
    reach_mm: p.reach, ring_bore_mm: p.bore, ring_mouth_mm: p.mouth, item_diameter_mm: p.itemDiameter,
    warnings: p.warnings.join('; '), ring_range: ringRangeReason(p.bore, p.mouth, p.itemDiameter) ?? 'qualified' }),
  hardware: (p, code) => (mounted(code) ? lockHardware() : []),
  mating: (p, parts) => Object.entries(parts).filter(([code]) => mounted(code))
    .flatMap(([code, s]): Mating[] => accessoryMating(p, s, code)),
  sweep: {
    // in halves (check-accessories.sh): the spline-heavy Horn and Soft J hooks, then everything else and the negatives
    secondHalf: (v) => !['Horn hooks', 'Soft J hooks'].includes(v.label),
    rods: (mode) => (mode === 'default' ? [19, 19.05, 19.59, 19.6, 22, 22.225, 25.4, 26]
      : [18.99, 19, 19.05, 19.59, 19.6, 20, 21, 22, 22.225, 23, 24, 25, 25.4, 26]),
    variants,
    // the U holder in stages: its right collar and its cavities (in parallel), then the body
    stages: { waves: [['u-holder-right', 'u-holder-cavities'], ['u-holder-body']], rods: (mode) => (mode === 'default' ? [22] : [19, 22, 26]),
      for: (v) => v.label.startsWith('U holder') },          // only the U holder's jobs wait for its stages
    prepare: (rod, stage, fits, options) => {
      const p = accessoryParams(rod, fits, options);
      if (stage === 'u-holder-right') storeStage('u-holder-right', uDimensionKey(p.u), stageShape('u-holder-right', uDimensionKey(p.u)) ?? uRightCollar(p.u));
      else if (stage === 'u-holder-cavities') storeStage('u-holder-cavities', uDimensionKey(p.u), stageShape('u-holder-cavities', uDimensionKey(p.u)) ?? uCavities(p.u));
      else if (stage === 'u-holder-body') {
        const right = stageShape('u-holder-right', uDimensionKey(p.u)), cavities = stageShape('u-holder-cavities', uDimensionKey(p.u));
        if (!right || !cavities) throw new Error('u-holder-body: its collar / cavities stages left nothing');
        storeStage('u-holder-body', uKey(p), buildUHolder(p, { right, cavities }));
      }
    },
  },
  negatives: [
    { label: 'cover plugs enter the plate at Ø18', rod: 18, options: { only: ['hook-j'] }, mustFail: 'hook-j: moving cover plug clears plate' },
    { label: 'plate widened beyond cover seam', rod: 22, options: { only: ['hook-j'] }, mustFail: 'hook-j: cover continuous forward path',
      shapes: (s, p) => ({ ...s, 'hook-j': s['hook-j'].fuse(box([23, 4, 10], [-11.5, 28.3 + p.DY, 0])) }) },
    // The negatives of the family's own sweep that are mating checks (its sweep.ts --negative low-arm / behind-plate)
    { label: 'an arm below the plate\'s cover seam (low arm)', rod: 22, options: { only: ['hook-j'] },
      mustFail: 'hook-j: cover continuous forward path',
      shapes: (s, p) => ({ ...s, 'hook-j': s['hook-j'].fuse(box([8, 4, 1], [-4, 29 + p.DY, -14.8])) }) },
    { label: 'material behind the plate beside the tongue', rod: 22, options: { only: ['hook-j'] },
      mustFail: 'hook-j: lift tongue only behind plate',
      shapes: (s, p) => ({ ...s, 'hook-j': s['hook-j'].fuse(box([2, 4, 4], [8, 25 + p.DY, 1])) }) },
    { label: 'grip 1.25 at Ø20.99 (its minimum is Ø21.0)', rod: 20.99, options: { only: ['hook-j'] }, fits: { coverPlugCrush: 1.25 },
      mustFail: 'hook-j: moving cover plug clears plate' },
  ],
  datums: (p) => ({ DY: p.DY, LOCK_Y: HOOK_IF.LOCK_Y + p.DY }),
};

export { calibrationParts, buildCalibration } from './calibration.ts';
export type { CalibrationKind } from './calibration.ts';

export { buildSelectedPart, buildSelectedCover } from './production.ts';
export type { HookKind };

/** Registry view when a printer's selected fit changes: range and params use the same plug geometry (the registry's
 *  offeredFor gives the same range). */
export function accessoriesForFits(fits: Partial<Fits> = {}): Family<AccessoryFamilyParams> {
  const selected = accessoryParams(22, fits).fits;
  return { ...accessories, offered: accessories.offeredFor!(selected),
    params: (D, overrides = {}, options = {}) => accessories.params(D, { ...selected, ...overrides }, options) };
}

// The calibration coupons a printer finds its fits with (src/families/accessories/calibration.ts): six
// numbered variants each, loose to tight, around the selected fit (the seed): the hook dovetail (six receiver / tongue
// pairs), the cover plugs (six plugs, one common socket) and the ring (six rings). They don't touch the rod; the
// rod is only the registry's datum. Their full CAD inspection (exact fit probes, notches, first-layer rules) is the
// accessories' calibration-check group; the registry checks the coupon rules (AGENTS.md) and every specimen.
// The ring coupon builds in three stages of two rings (src/lib/family.ts prepare), never in one worker.
import { makeCompound } from 'replicad';
import type { Shape3D } from 'replicad';
import type { Family, Mating, PartSpec } from '../../lib/family.ts';
import { mate } from '../../lib/family.ts';
import { bounds, isValid, solidsOf } from '../../lib/geom.ts';
import { FIT_OFFSETS, FIT_RANGES, GRIP_OFFSETS } from '../../lib/fits.ts';
import { accessoryParams } from '../accessories/params.ts';
import type { AccessoryParams } from '../accessories/params.ts';
import { calibrationParts } from '../accessories/calibration.ts';
import type { CalibrationKind } from '../accessories/calibration.ts';
import { stageShape, storeStage } from '../accessories/stages.ts';

const KINDS: { code: string; kind: CalibrationKind; label: string; solids: number }[] = [
  { code: 'calibration-dovetail', kind: 'dovetail', label: 'Dovetail calibration (6 numbered receiver / tongue pairs)', solids: 12 },
  { code: 'calibration-cover-plug', kind: 'cover-plug', label: 'Cover-plug calibration (6 numbered plugs, one socket)', solids: 7 },
  { code: 'calibration-ring', kind: 'ring', label: 'Ring calibration (6 numbered rings)', solids: 6 },
];
const ringKey = (p: AccessoryParams, g: number) => [g, p.fits.ringItemDiameter, p.fits.ringBore, p.fits.ringMouth];
const ringGroup = (p: AccessoryParams, g: number) => makeCompound(calibrationParts(p, 'ring', [2 * g, 2 * g + 1])
  .map((s) => s.shape)) as unknown as Shape3D;

function build(p: AccessoryParams, kind: CalibrationKind): Shape3D {
  if (kind !== 'ring') return makeCompound(calibrationParts(p, kind).map((s) => s.shape)) as unknown as Shape3D;
  // the prepared groups of two rings (the build, the sweep), else all six here (the page)
  const groups = [0, 1, 2].map((g) => stageShape(`ring-${g}`, ringKey(p, g)));
  if (groups.some((g) => !g)) return makeCompound(calibrationParts(p, 'ring').map((s) => s.shape)) as unknown as Shape3D;
  return makeCompound(groups.flatMap((g) => solidsOf(g!))) as unknown as Shape3D;
}

const parts: PartSpec<AccessoryParams>[] = KINDS.map(({ code, kind, label, solids }) => ({
  code, label, build: (p) => build(p, kind), solids, printRotation: [0, 0, 0],
  mesh: { tolerance: 0.02, angularTolerance: 0.1 },                 // as calibration_build.ts
  volumeRange: () => [500, 200000], parity: 'swept',
}));

/** The variants a coupon offers at these fits (calibration.ts's values, without building the specimens). */
function calibrationValues(p: AccessoryParams, kind: CalibrationKind): number[] {
  const offsets = kind === 'cover-plug' ? GRIP_OFFSETS : FIT_OFFSETS;
  return offsets.map((x) => (kind === 'dovetail' ? p.fits.dovetail + x : kind === 'cover-plug' ? p.fits.coverPlugCrush + x
    : (p.itemDiameter - p.bore) / 2 - x));
}

function calibrationMating(p: AccessoryParams, s: Record<string, Shape3D>): Mating[] {
  const out: Mating[] = [];
  for (const { code, kind, solids } of KINDS) {
    const shape = s[code];
    if (!shape) continue;
    const specimens = solidsOf(shape);
    out.push(mate(`${code}: ${solids} specimens`, specimens.length, specimens.length === solids, `${solids} separate solids`));
    // every specimen one valid solid standing on the bed (z 0)
    const off = specimens.map((q) => (isValid(q) ? Math.abs(bounds(q, true).zMin) : Infinity));
    const worst = Math.max(0, ...off);
    out.push(mate(`${code}: every specimen valid, on the bed`, worst, worst < 1e-6, 'z min 0 for each'));
    // AGENTS.md coupon rules: six variants, >= 0.2 a step, >= 0.8 over all, the selected value in the looser half,
    // every variant inside the accepted range (the coupon can't offer a value the generator refuses)
    const v = calibrationValues(p, kind);
    const steps = v.slice(1).map((x, i) => Math.abs(x - v[i])), span = Math.abs(v[5] - v[0]);
    const at = v.findIndex((x) => Math.abs(x - (kind === 'dovetail' ? p.fits.dovetail : kind === 'cover-plug'
      ? p.fits.coverPlugCrush : (p.itemDiameter - p.bore) / 2)) < 1e-9);
    out.push(mate(`${code}: wide coupon, the pick in its looser half`, span,
      v.length === 6 && Math.min(...steps) >= 0.2 - 1e-9 && span >= 0.8 - 1e-9 && at >= 0 && at <= 2,
      '6 variants, >= 0.2 a step, >= 0.8 span, the selected value 1st..3rd from the loose end', v.map((x) => x.toFixed(2)).join(' / ')));
    const range = kind === 'dovetail' ? FIT_RANGES.dovetail : kind === 'cover-plug' ? FIT_RANGES.coverPlugCrush : null;
    const inside = range ? v.every((x) => x >= range.min - 1e-9 && x <= range.max + 1e-9) : true;
    out.push(mate(`${code}: every variant an accepted fit`, v.length, inside, range ? `${range.min.toFixed(2)} .. ${range.max.toFixed(2)}` : 'the ring\'s preload range'));
  }
  return out;
}

export const calibration: Family<AccessoryParams> = {
  id: 'calibration', label: 'Calibration coupons (dovetail, cover plug, ring)',
  params: (d, fits, options) => accessoryParams(d, fits, options as Record<string, number>),
  rod: (p) => p.D,
  parts,
  offered: { min: 18, max: 26 },
  breakpoints: () => [],
  notes: (p) => Object.fromEntries(KINDS.map(({ code, kind }) => [code, calibrationValues(p, kind).map((x) => x.toFixed(2)).join(' / ')])),
  mating: calibrationMating,
  sweep: {
    rods: () => [22],
    stages: { waves: [['ring-0', 'ring-1', 'ring-2']] },
    prepare: (rod, stage) => {
      const p = accessoryParams(rod), g = Number(stage!.slice(5));
      storeStage(stage!, ringKey(p, g), ringGroup(p, g));
    },
  },
  negatives: [
    { label: 'the dovetail coupon with its third pair\'s tongue left out', rod: 22, mustFail: 'calibration-dovetail: 12 specimens',
      shapes: (s) => ({ ...s, 'calibration-dovetail': makeCompound(solidsOf(s['calibration-dovetail']).filter((_, i) => i !== 5)) as unknown as Shape3D }) },
    { label: 'a specimen lifted 0.2 off the bed', rod: 22, mustFail: 'calibration-cover-plug: every specimen valid, on the bed',
      shapes: (s) => { const q = solidsOf(s['calibration-cover-plug']); return { ...s, 'calibration-cover-plug':
        makeCompound([...q.slice(0, 6), q[6].translate([0, 0, 0.2])]) as unknown as Shape3D }; } },
  ],
  datums: () => ({}),
};

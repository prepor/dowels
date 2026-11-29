// The nut-pocket coupon (cad/wall-clamp/nut-pocket-coupon.step): parts, print pose, parity files, the rod sweep's
// checks. Its pocket is the band support's at the same rod (the shared feature), so a printed pick transfers.
import { makeCompound } from 'replicad';
import type { Shape3D } from 'replicad';
import type { Family, Mating, PartSpec } from '../../lib/family.ts';
import { mate } from '../../lib/family.ts';
import { intervals } from '../../lib/geom.ts';
import { nutPocket } from '../../lib/mating.ts';
import { NP } from '../../lib/features/constants.ts';
import { nutCouponParams } from './params.ts';
import type { NutCouponParams } from './params.ts';
import { buildNutCoupon, buildSpecimen } from './parts.ts';

/** FreeCAD's volume at Ø22 (cad/wall-clamp/nut-pocket-coupon.step); the guards scale it by the neck height. */
const V22 = 6028.9;
const parts: PartSpec<NutCouponParams>[] = [
  { code: 'nut-pocket-coupon', label: 'Nut-pocket coupon (4 grips, notched 1..4)', build: buildNutCoupon, solids: 4,
    printRotation: [90, 0, 0], mesh: { tolerance: 0.03, angularTolerance: 0.1 }, parity: 'prismatic',
    volumeRange: (p) => [0.7 * V22 * p.GRIPS.length / 4 * (p.ENTRY_Y - p.WALL_Y) / 14.5,
      1.3 * V22 * p.GRIPS.length / 4 * (p.ENTRY_Y - p.WALL_Y) / 14.5],
    freecad: { step: 'cad/wall-clamp/nut-pocket-coupon.step', stl: 'print/wall-clamp/nut-pocket-coupon.stl',
      manifest: 'cad/wall-clamp/manifest.json' } },
];

function couponMating(p: NutCouponParams, s: Record<string, Shape3D>): Mating[] {
  const c = s['nut-pocket-coupon'];
  const out: Mating[] = [];
  const tabZ0 = -p.BOSS_R - p.TAB.reach;
  p.xs.forEach((x, i) => {
    const label = `specimen ${i + 1}`;
    const n = nutPocket(label, c, x, p.WALL_Y, p.GRIPS[i]);
    out.push(...n.mating.map((m) => ({ ...m, name: m.name.replace(/ x [+-]$/, '') })));
    out.push(mate(`${label}: nut roof = the band support's`, n.roof - p.WALL_Y, Math.abs(n.roof - p.ROOF_Y) < 1e-6,
      `Y ${(p.ROOF_Y - p.WALL_Y).toFixed(2)}`));
    // the notches: cuts through the foot's bottom, counted along x inside their depth
    const foot = intervals(c, [x - p.TAB.halfW - 0.5, p.WALL_Y + p.TAB.h / 2, tabZ0 + 0.5], [x + p.TAB.halfW + 0.5, p.WALL_Y + p.TAB.h / 2, tabZ0 + 0.5]);
    out.push(mate(`${label}: ${i + 1} notches`, foot.length - 1, foot.length - 1 === i + 1, `${i + 1} (the grip's order)`));
    // the boss round the pocket: the ligament from the hex flat to the boss side (the support's gate 2.8)
    const hits = intervals(c, [x, p.ROOF_Y - NP.NUT_M / 2, 0], [x + p.PITCH / 2, p.ROOF_Y - NP.NUT_M / 2, 0]);
    const lig = hits.length ? hits[0][1] - NP.POCKET_AF / 2 : 0;
    out.push(mate(`${label}: boss ligament`, lig, lig >= 2.8 - 1e-6, '>= 2.8 (the support\'s)'));
    // the bolt guide between the stepped roof and the countersink, open Ø4.3
    const guide = p.ENTRY_Y - NP.BOLT_LEAD - (p.ROOF_Y + 3 * NP.BRIDGE_LAYER);
    const wall = intervals(c, [x + NP.HOLE_D / 2 - 0.01, p.ROOF_Y + 3 * NP.BRIDGE_LAYER + 0.05, 0],
      [x + NP.HOLE_D / 2 - 0.01, p.ENTRY_Y - NP.BOLT_LEAD - 0.05, 0]);
    out.push(mate(`${label}: bolt guide hole`, guide, guide > 0.5 && wall.length === 0, '> 0.5, open Ø4.3'));
  });
  out.push(mate('coupon: the production grip is a specimen', p.production + 1, p.production >= 0,
    `Fits.nutGrip ${p.fits.nutGrip} among ${p.GRIPS.join(' / ')}`));
  return out;
}

export const nutCoupon: Family<NutCouponParams> = {
  id: 'nut-coupon',
  label: 'Nut-pocket coupon (the band support\'s M4 pocket at four grips)',
  params: (d, fits, options) => nutCouponParams(d, fits, options as { grips?: number[] }),
  rod: (p) => p.D,
  parts,
  offered: { min: 18, max: 26 },
  breakpoints: () => [],
  hardware: () => [{ item: 'ISO 4032 M4 nut (one a specimen, pressed in)', qty: 4 },
    { item: 'ISO 4762 M4 x 20 (to start in each nut)', qty: 1 }],
  notes: (p) => ({ grips: p.GRIPS.join(' / '), production: `${p.fits.nutGrip} (${p.production + 1} notches)` }),
  mating: couponMating,
  negatives: [
    { label: 'a specimen at 0.18 grip (the loose first pocket)', rod: 22, mustFail: 'specimen 1: nut grip',
      params: (p) => ({ ...p, GRIPS: [0.18, ...p.GRIPS.slice(1)] }) },
    { label: 'specimen 2 notched once', rod: 22, mustFail: 'specimen 2: 2 notches',
      shapes: (s, p) => ({ ...s, 'nut-pocket-coupon': makeCompound(p.GRIPS.map((_, i) => buildSpecimen(p, i, i === 1 ? 1 : i + 1))) as unknown as Shape3D }) },
  ],
  datums: (p) => ({ WALL_Y: p.WALL_Y, ROOF: p.ROOF_Y, ENTRY: p.ENTRY_Y, XS: p.xs, GRIPS: p.GRIPS, BOSS_R: p.BOSS_R,
    NECK_R: p.NECK_R, TAB: p.TAB, NOTCH: p.NOTCH }),
};

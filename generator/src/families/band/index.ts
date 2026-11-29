// Family B: the band wall clamp (support, front, cover, cap). Parts, print poses, parity files, mating checks.
import type { Family, PartSpec } from '../../lib/family.ts';
import { mate } from '../../lib/family.ts';
import { intervals, moved, ray } from '../../lib/geom.ts';
import { boltReach, coverSeat, frontMouth, headSeat, ligament, m4Heads, nutPocket, plugCrush, plugRibEnvelopes, plugsClearHeads,
  raisedSeat, rodSeat } from '../../lib/mating.ts';
import { NP } from '../../lib/features/nutPocketM4.ts';
import { M4, WALL_SCREW } from '../../lib/hardware.ts';
import { BAND_GATES, bandBreakpoints, bandParams } from './params.ts';
import type { BandParams } from './params.ts';
import { buildCap, buildCover, buildFront, buildSupport } from './parts.ts';

/** FreeCAD volumes at Ø22 (cad/wall-clamp/*.step). The guards' sanity range: that volume scaled by the part's own size
 *  rule (outline width x depth), +-30 %: a part that lost a boolean, or a whole feature, falls outside. */
const V22 = { 'band-support': 14629.329, 'band-front': 14775.579, 'band-cover': 5609.244, 'band-cap': 3042.100 };
const SCALE: Record<keyof typeof V22, (p: BandParams) => number> = {
  'band-support': (p) => (p.BAND_HALF_W / 23) * (p.SUP_FRONT - p.WALL_Y) / 14.5,
  'band-front': (p) => (p.BAND_HALF_W / 23) * (p.FRONT_FACE - p.FRONT_BACK) / 20.3,
  'band-cover': (p) => p.BAND_HALF_W / 23,
  'band-cap': (p) => (p.CAP_R / 13.5) ** 2,
};
const range = (code: keyof typeof V22) => (p: BandParams): [number, number] =>
  [0.7 * V22[code] * SCALE[code](p), 1.3 * V22[code] * SCALE[code](p)];
const MESH = { tolerance: 0.03, angularTolerance: 0.1 };   // W build(): MeshPart LinearDeflection .03, AngularDeflection .1

const parts: PartSpec<BandParams>[] = [
  { code: 'band-support', label: 'Wall support', build: buildSupport, printRotation: [90, 0, 0], mesh: MESH,
    volumeRange: range('band-support'), parity: 'prismatic',
    freecad: { step: 'cad/wall-clamp/band-support.step', stl: 'print/wall-clamp/band-support.stl',
      manifest: 'cad/wall-clamp/manifest.json' } },
  { code: 'band-front', label: 'Front', build: buildFront, printRotation: [0, 0, 0], mesh: MESH,
    volumeRange: range('band-front'), parity: 'prismatic',
    freecad: { step: 'cad/wall-clamp/band-front.step', stl: 'print/wall-clamp/band-front.stl',
      manifest: 'cad/wall-clamp/manifest.json' } },
  { code: 'band-cover', label: 'Cover', build: buildCover, printRotation: [-90, 0, 0], mesh: MESH,
    volumeRange: range('band-cover'), parity: 'prismatic',
    freecad: { step: 'cad/wall-clamp/band-cover.step', stl: 'print/wall-clamp/band-cover.stl',
      manifest: 'cad/wall-clamp/manifest.json' } },
  { code: 'band-cap', label: 'Top cap', build: buildCap, printRotation: [180, 0, 0], mesh: MESH,
    volumeRange: range('band-cap'), parity: 'prismatic',
    freecad: { step: 'cad/wall-clamp/band-cap.step', stl: 'print/wall-clamp/band-cap.stl',
      manifest: 'cad/wall-clamp/manifest.json' } },
];

export const band: Family<BandParams> = {
  id: 'band',
  label: 'Band wall clamp (option B)',
  params: bandParams,
  rod: (p) => p.D,
  parts,
  offered: { min: 18, max: 26 },
  sweep: { share: ['band-support'] ,   // the checked supports, for rail C's sweep (src/lib/shapeCache.ts)
    // the accepted fits' ends (a printer's calibrated pick, src/lib/fits.ts): the loosest and tightest plug grip and
    // nut grip the coupons offer, at the rod range's ends and the default 22
    variants: () => [{ label: '', options: {}, offered: true },
      { label: 'fits loosest (grip -0.10, nut 0.3)', options: {}, fits: { coverPlugCrush: -0.1, nutGrip: 0.3 }, offered: true, rods: [18, 22, 26] },
      { label: 'fits tightest (grip 1.25, nut 1.1)', options: {}, fits: { coverPlugCrush: 1.25, nutGrip: 1.1 }, offered: true, rods: [18, 22, 26] }] },
  breakpoints: bandBreakpoints,
  // one clamp: the support screwed to the wall under the rod, the front bolted over it (README option B)
  hardware: (p, code) => (code === 'band-support' ? [
    { item: `SPAX pan head ${WALL_SCREW.d} x ${WALL_SCREW.length}, T20 (heads <= Ø10.5, <= 3.4 high)`, qty: 1 },
    { item: 'fischer DuoPower 6 x 30 (Ø6 x 50 wall hole)', qty: 1 }]
    : code === 'band-front' ? [{ item: `ISO 4762 M4 x ${p.BOLT_L}`, qty: 2, why: p.BOLT_L === 20 ? undefined
      : `below Ø21.5 an M4 x 20 head meets the cover plugs: M4 x ${p.BOLT_L}` }, { item: 'ISO 4032 M4 nut (captive in the support)', qty: 2 }]
    : []),
  notes: (p) => ({ bolts: `2 x ISO 4762 M4 x ${p.BOLT_L}`, band_mm: `${(2 * p.BAND_HALF_W).toFixed(2)} x 28`,
    cap_d_mm: +(2 * p.CAP_R).toFixed(3) }),
  mating(p, s) {
    const sup = s['band-support'], front = s['band-front'], cover = s['band-cover'], cap = s['band-cap'];
    const xs = [-p.BOLT_X, p.BOLT_X];
    const out = [
      // probes clear of the wall-screw recess (Ø11.5 along y, |z| < 5.75): the z 10 torus and the long rib at z 5
      ...rodSeat('support', sup, p, [5, -70], [[10, -75], [5, -60]]),
      ...rodSeat('front', front, p, [0, 45], []),
      frontMouth('front', front, p),
    ];
    // Bolts: each head bearing measured on its own seat of the front, each nut roof in the support.
    const bearings = xs.map((x) => {
      const seat = headSeat('front', front, x, p.FRONT_FACE + 1, p.BOLT_BEARING);
      out.push(...seat.mating);
      return seat.bearing;
    });
    xs.forEach((x, i) => {
      const side = `band x ${x > 0 ? '+' : '-'}`;
      const n = nutPocket('support', sup, x, p.WALL_Y, p.fits.nutGrip);
      out.push(...n.mating, ...boltReach(side, p.WALL_Y, bearings[i], n.roof, p.BOLT_L,
        { band: { tipOffWallMin: BAND_GATES.TIP_OFF_WALL_MIN } }));
      const headTop = bearings[i] + M4.headK;
      out.push(mate(`${side}: M4 head below the front face`, p.FRONT_FACE - headTop, p.FRONT_FACE - headTop > 0, '> 0'));
      // The cover on the front face: plugs vs this head (W gate 3.0), rib crush.
      out.push(plugsClearHeads(side, cover, m4Heads([x], bearings[i]), BAND_GATES.PLUG_TO_HEAD_MIN));
      out.push(plugCrush('cover', cover, x, p.COVER_BACK - p.COVER_PLUG_L / 2, p.HEAD_RECESS_R, p.COVER_RIB_CRUSH));
    });
    out.push(ligament('support', sup, p.BOLT_X, p.WALL_Y + 2, BAND_GATES.LIGAMENT_MIN));
    // The cover's back face on the front face at four frame points clear of plugs and notch; contact only at the ribs.
    out.push(...coverSeat(cover, front, p.FRONT_FACE, [[-p.BOLT_X, 9], [p.BOLT_X, 9], [-8, -9], [8, -9]],
      plugRibEnvelopes(xs, p.COVER_BACK - p.COVER_PLUG_L, p.HEAD_RECESS_R, p.COVER_RIB_CRUSH), p.COVER_RIB_CRUSH));
    // Wall screw: the floor stays at Y 5.25 (W's head clearance to the rod back, which stays at Y 10, holds).
    const floor = p.SUP_FRONT + 1 - ray(sup, [0, p.SUP_FRONT + 1, 3.5], [0, -1, 0], 30);
    const headGap = (p.WALL_Y + p.WALL_GAP) - (floor + WALL_SCREW.headK);
    out.push(mate('support: SPAX head under the rod', headGap, Math.abs(floor - p.WS_FLOOR) < 1e-6 && headGap >= 1.35 - 1e-6,
      '1.35 nominal (W gate 0.3 worst case)', `floor Y ${(floor - p.WALL_Y).toFixed(3)}`));
    // The support's bolt guide between the countersink and the stepped roof.
    const guide = p.SUP_FRONT - NP.BOLT_LEAD - (p.ROOF_Y + 3 * NP.BRIDGE_LAYER);
    const holeHits = intervals(sup, [p.BOLT_X + 2.15 - 0.01, p.ROOF_Y + 3 * NP.BRIDGE_LAYER + 0.05, 0],
      [p.BOLT_X + 2.15 - 0.01, p.SUP_FRONT - NP.BOLT_LEAD - 0.05, 0]);
    out.push(mate('support: bolt guide hole', guide, guide > 0.5 && holeHits.length === 0, '> 0.5, open Ø4.3'));
    // The cap on the rod top.
    out.push(...rodSeat('cap', cap, p, [(p.cap.ribZ0 + p.cap.roofZ) / 2, 30],
      p.CAP_RIB_ANGLES.map((a) => [(p.cap.ribZ0 + p.cap.roofZ) / 2, a] as [number, number])));
    return out;
  },
  negatives: [
    { label: 'the FreeCAD M4 x 20 kept at Ø18 (heads at Y 25)', rod: 18, mustFail: 'band x +: cover plugs clear the M4 heads',
      params: (p) => ({ ...p, BOLT_L: 20, BOLT_BEARING: p.BOLT_TIP_Y + 20 }) },
    { label: 'nut grip 0.18 (the loose first pocket)', rod: 22, mustFail: 'support: nut grip x +',
      params: (p) => ({ ...p, fits: { ...p.fits, nutGrip: 0.18 } }) },
    // Regression cases (kept for good): one seat raised, the cover floating or pushed in.
    { label: 'the left head seat raised 1 mm (3.1 engaged, plugs 2.5 off the head)', rod: 22,
      mustFail: 'band x -: M4 x 20 engages the whole nut', shapes: (s, p) => ({ ...s,
        'band-front': s['band-front'].fuse(raisedSeat(-p.BOLT_X, p.BOLT_BEARING)) }) },
    { label: 'the left head seat raised 1 mm, the plug check', rod: 22, mustFail: 'band x -: cover plugs clear the M4 heads',
      shapes: (s, p) => ({ ...s, 'band-front': s['band-front'].fuse(raisedSeat(-p.BOLT_X, p.BOLT_BEARING)) }) },
    { label: 'the cover 0.2 off the front face', rod: 22, mustFail: 'cover: seated on the front face',
      shapes: (s) => ({ ...s, 'band-cover': moved(s['band-cover'], [0, 0.2, 0]) }) },
    { label: 'the cover 0.1 into the front face', rod: 22, mustFail: 'cover: seated on the front face',
      shapes: (s) => ({ ...s, 'band-cover': moved(s['band-cover'], [0, -0.1, 0]) }) },
  ],
  datums: (p) => ({ WALL_Y: p.WALL_Y, SUP_FRONT: p.SUP_FRONT, FRONT_BACK: p.FRONT_BACK, FRONT_FACE: p.FRONT_FACE,
    BOLT_X: p.BOLT_X, ROOF: p.ROOF_Y, WS_FLOOR: p.WS_FLOOR, COVER_BACK: p.COVER_BACK, PLUG_L: p.COVER_PLUG_L,
    HEAD_RECESS_R: p.HEAD_RECESS_R, CAP_PROBE_Z: (p.cap.ribZ0 + p.cap.roofZ) / 2, CAP_TOP_Z: p.cap.topZ,
    CAP_RIB_ANGLES: p.CAP_RIB_ANGLES, NUT_GRIP: p.fits.nutGrip, COVER_RIB_CRUSH: p.COVER_RIB_CRUSH }),
};

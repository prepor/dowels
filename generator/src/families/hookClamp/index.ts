// The hook clamp (clamp-rear, clamp-front, cover): parts, print poses, parity files, mating checks. The hooks that
// drop into its receiver (hook-j, hook-j-deep, horn, soft J, Ring and U holders) are the accessories family; the sweep
// checks the receiver against the shared tongue feature (src/lib/features/hookInterface.ts) they all use.
import type { Family, PartSpec } from '../../lib/family.ts';
import { mate } from '../../lib/family.ts';
import { box, intervals, moved, overlap, polygon, ray, volume } from '../../lib/geom.ts';
import type { V2 } from '../../lib/geom.ts';
import { boltReach, coverSeat, frontMouth, headSeat, ligament, m4Heads, nutPocket, plugCrush, plugRibEnvelopes, plugsClearHeads,
  raisedSeat, rodSeat } from '../../lib/mating.ts';
import { FLANK_NORMAL, HOOK_IF, m3CaptiveNut, tongue, tongueFitAllowance } from '../../lib/features/hookInterface.ts';
import { HEAD_RECESS_R } from '../../lib/features/boltHoles.ts';
import { HOOK_GATES, hookClampBreakpoints, hookClampParams } from './params.ts';
import type { HookClampParams } from './params.ts';
import { buildCover, buildFront, buildRear } from './parts.ts';

/** FreeCAD volumes at Ø22 (cad/accessories/*.step). The guards' sanity range: that volume scaled by the part's own
 *  size rule (disc area x depth), +-30 %: a part that lost a boolean, or a whole feature, falls outside. */
const V22 = { 'clamp-rear': 11785.891, 'clamp-front': 28471.261, cover: 4027.890 };
const SCALE: Record<keyof typeof V22, (p: HookClampParams) => number> = {
  'clamp-rear': (p) => (p.DISC_R / 23) ** 2 * (p.REAR_FRONT - p.REAR_BACK) / 9,
  'clamp-front': (p) => (p.DISC_R / 23) ** 2 * (p.FACE_Y - p.FRONT_BACK) / 28.3,
  cover: (p) => (p.DISC_R / 23) ** 2,
};
const range = (code: keyof typeof V22) => (p: HookClampParams): [number, number] =>
  [0.7 * V22[code] * SCALE[code](p), 1.3 * V22[code] * SCALE[code](p)];

const parts: PartSpec<HookClampParams>[] = [
  // ACC mesh_data(): clamp-front 0.03 / 0.1 ("finer front meshes"), cover 0.01 / 0.03 (the 45-deg bed bevel), others
  // 0.08 / 0.15.
  { code: 'clamp-rear', label: 'Rear saddle', build: buildRear, printRotation: [90, 0, 0],
    mesh: { tolerance: 0.08, angularTolerance: 0.15 }, volumeRange: range('clamp-rear'), parity: 'prismatic',
    freecad: { step: 'cad/accessories/clamp-rear.step', stl: 'print/accessories/clamp-rear.stl',
      manifest: 'cad/accessories/manifest.json' } },
  { code: 'clamp-front', label: 'Front saddle', build: buildFront, printRotation: [0, 0, 0],
    mesh: { tolerance: 0.03, angularTolerance: 0.1 }, volumeRange: range('clamp-front'), parity: 'prismatic',
    freecad: { step: 'cad/accessories/clamp-front.step', stl: 'print/accessories/clamp-front.stl',
      manifest: 'cad/accessories/manifest.json' } },
  { code: 'cover', label: 'Cover', build: buildCover, printRotation: [-90, 0, 0],
    mesh: { tolerance: 0.01, angularTolerance: 0.03 }, volumeRange: range('cover'), parity: 'prismatic',
    freecad: { step: 'cad/accessories/cover.step', stl: 'print/accessories/cover.stl',
      manifest: 'cad/accessories/manifest.json' } },
  // The shared hook-side interface (every hook is built on it): the tongue at Fits.dovetail with the captive M3
  // nut, in the clamp frame, against the tongue region of FreeCAD's hook-j (y below its plate: 28.3 - 5).
  { code: 'hook-tongue', label: 'Hook tongue + captive M3 nut (shared feature)', feature: true,
    build: (p) => m3CaptiveNut(tongue(p.fits.dovetail)).body.translate([0, p.DY, 0]), printRotation: [0, 0, 0],
    mesh: { tolerance: 0.03, angularTolerance: 0.1 }, volumeRange: () => [2500, 3800], parity: 'prismatic',   // 3154.65 mm³ at fit -0.05
    freecad: { step: 'cad/accessories/hook-j.step', stl: 'print/accessories/hook-j.stl',
      manifest: 'cad/accessories/manifest.json', clip: [[-12, 10, -15], [12, 23.25, 30]] } },
];

const EPS = 1e-6;

export const hookClamp: Family<HookClampParams> = {
  id: 'hook-clamp',
  label: 'Hook clamp (M4)',
  params: hookClampParams,
  rod: (p) => p.D,
  parts,
  offered: { min: 18, max: 26 },
  breakpoints: () => hookClampBreakpoints(),
  // the accepted fits' ends (a printer's calibrated pick, src/lib/fits.ts): the loosest and tightest plug grip, nut grip
  // and hook dovetail the coupons offer (+0.20: no press contact at all, the clearance as selected)
  sweep: { secondHalf: (v) => v.label.startsWith('fits'), variants: () => [{ label: '', options: {}, offered: true },
    { label: 'fits loosest (grip -0.10, nut 0.3, dovetail +0.20)', options: {}, fits: { coverPlugCrush: -0.1, nutGrip: 0.3, dovetail: 0.2 },
      offered: true, rods: [18, 22, 26] },
    { label: 'fits tightest (grip 1.25, nut 1.1, dovetail -1.65)', options: {}, fits: { coverPlugCrush: 1.25, nutGrip: 1.1, dovetail: -1.65 },
      offered: true, rods: [18, 22, 26] }] },
  // one clamp: the rear saddle and the front closed over the rod with two M4 into the rear's captive nuts
  hardware: (p, code) => (code === 'clamp-front' ? [{ item: `ISO 4762 M4 x ${p.BOLT_L}`, qty: 2,
    why: p.BOLT_L === 30 ? undefined : `the nut stays at a fixed distance from the wall while the head seat follows the rod: M4 x ${p.BOLT_L} at Ø${p.D}` },
  { item: 'ISO 4032 M4 nut (captive in the rear saddle)', qty: 2 }] : []),
  notes: (p) => ({ bolts: `2 x ISO 4762 M4 x ${p.BOLT_L}`, disc_d_mm: +(2 * p.DISC_R).toFixed(3),
    foot_flat_mm: +(2 * p.OUTLINE.flatHalfWidth).toFixed(3), bolt_rule: p.BOLT_RULE,
    nut_engaged_at_minus_0_65_mm: +p.BOLT_SHORT_ENGAGEMENT.toFixed(3), head_seat_deepened_mm: +p.SEAT_SHIFT.toFixed(3) }),
  mating(p, s) {
    const rear = s['clamp-rear'], front = s['clamp-front'], cover = s.cover;
    const xs = [-p.BOLT_X, p.BOLT_X];
    const out = [
      ...rodSeat('rear', rear, p, [5, -80], [[0, -75], [5, -60]]),
      ...rodSeat('front', front, p, [0, 45], []),
      frontMouth('front', front, p),
    ];
    // Bolts: each head bearing measured on its own seat of the front, each nut roof in the rear.
    xs.forEach((x) => {
      const side = `hook clamp x ${x > 0 ? '+' : '-'}`;
      const seat = headSeat('front', front, x, p.FACE_Y + 1, p.BOLT_BEARING);
      const n = nutPocket('rear', rear, x, p.REAR_BACK, p.fits.nutGrip);
      out.push(...seat.mating, ...n.mating,
        ...boltReach(side, p.WALL_Y, seat.bearing, n.roof, p.BOLT_L, { shortMin: p.BOLT_SHORT_MIN }));
      // The cover's plugs vs this head: ACC's 1.1 (plus the seat shift where the bolt rule deepens the seat).
      out.push(plugsClearHeads(side, cover, m4Heads([x], seat.bearing), HOOK_GATES.PLUG_TO_HEAD));
      out.push(plugCrush('cover', cover, x, p.FACE_Y - p.PLUG_L / 2, HEAD_RECESS_R, p.COVER_PLUG_CRUSH));
    });
    out.push(ligament('rear', rear, p.BOLT_X, p.NUT_ROOF_Y - 1.6, HOOK_GATES.LIGAMENT_MIN));
    // The cover's back face on the front face at three frame points clear of plugs and the open top; contact only at
    // the plug ribs. The open top clears the 22 mm hook plate by 0.3 a side.
    out.push(...coverSeat(cover, front, p.FACE_Y, [[-18, -5], [18, -5], [0, -18]],
      plugRibEnvelopes(xs, p.FACE_Y - p.PLUG_L, HEAD_RECESS_R, p.COVER_PLUG_CRUSH), p.COVER_PLUG_CRUSH));
    const seam = ray(cover, [0, p.FACE_Y + 2, 0], [1, 0, 0]);
    out.push(mate('cover: open top clears the 22 mm plate', seam - 11, Math.abs(seam - 11 - 0.3) < EPS, '0.3 a side'));
    // The receiver: the 4.85 web behind the slot, the unchanged 16/10/7 dovetail section at the floor.
    const web = intervals(front, [0, 0, 0], [0, 40, 0])[0];
    out.push(mate('front: web behind the slot', web[1] - web[0], Math.abs(web[1] - web[0] - p.RECEIVER_WEB) < EPS
      && Math.abs(web[0] - p.BORE_R) < EPS, `= ${p.RECEIVER_WEB} (ACC RECEIVER_WEB_THICKNESS)`));
    const expected = polygon(([[-8, 21], [8, 21], [5, 28], [-5, 28]] as V2[]).map(([x, y]) => [x, y + p.DY] as V2),
      [0, 0, 0], [1, 0, 0], [0, 1, 0], 0.2);
    const actual = box([20, 7, 0.2], [-10, 21 + p.DY, 0]).cut(front);
    const delta = volume(actual.clone().cut(expected)) + volume(expected.cut(actual));
    out.push(mate('front: receiver is the 16/10/7 dovetail', delta, delta < EPS, '< 1e-6 mm³ section difference'));
    // The hook tongue (the shared feature, at Fits.dovetail) in the receiver: the flank gap is the fit at every rod,
    // contact only inside the fit allowance, and the receiver bottom stops it.
    const t = moved(tongue(p.fits.dovetail), [0, p.DY, 0]);
    const yProbe = 24.8 + p.DY;
    const slotX = ray(front, [0, yProbe, 0], [1, 0, 0]);
    const tongueX = intervals(t, [0, yProbe, 0], [20, yProbe, 0]).at(-1)?.[1] ?? 0;
    const gap = (slotX - tongueX) * FLANK_NORMAL[0];
    out.push(mate('dovetail: tongue flank gap = Fits.dovetail', gap, Math.abs(gap - p.fits.dovetail) < 1e-5,
      `= ${p.fits.dovetail} normal to the flank`));
    const contact = front.clone().intersect(t.clone());
    const outside = volume(contact.clone().cut(moved(tongueFitAllowance(p.fits.dovetail), [0, p.DY, 0])));
    const stop = overlap(front, moved(t, [0, 0, -0.1]));
    // a positive fit (the dovetail coupon's loose variants, for a printer that prints the slide tight): no contact at all
    const press = p.fits.dovetail <= 0, touch = volume(contact);
    out.push(mate('dovetail: contact only in the fit allowance', outside, (press ? touch > 0.02 : touch < EPS) && outside < EPS && stop > 1,
      `${press ? 'press contact > 0.02 mm³' : 'no contact (a positive fit)'}, none outside, stop at z -14`,
      `contact ${touch.toFixed(3)} mm³, stop ${stop.toFixed(2)}`));
    // The hidden M3 lock: bore on the lock axis (floor + 3.5), bearing at z -19, the head recessed in the foot.
    const lockL = ray(front, [0, p.LOCK_Y, -16], [-1, 0, 0]), lockR = ray(front, [0, p.LOCK_Y, -16], [1, 0, 0]);
    out.push(mate('front: M3 lock bore on its axis', lockR - lockL, Math.abs(lockL - HOOK_IF.LOCK_BORE_R) < EPS
      && Math.abs(lockR - HOOK_IF.LOCK_BORE_R) < EPS, `R ${HOOK_IF.LOCK_BORE_R} both sides at y floor + 3.5`));
    const bearingZ = -40 + ray(front, [2.5, p.LOCK_Y, -40], [0, 0, 1], 40);
    const recessed = (bearingZ - p.M3_HEAD_K) - (-p.DISC_R);
    out.push(mate('front: M3 head recessed in the foot', recessed, Math.abs(bearingZ - HOOK_IF.LOCK_BEARING_Z) < EPS
      && recessed >= HOOK_GATES.LOCK_HEAD_RECESS_MIN - EPS, `>= ${HOOK_GATES.LOCK_HEAD_RECESS_MIN} (bearing z -19)`));
    return out;
  },
  negatives: [
    { label: 'the FreeCAD M4 x 30 kept at Ø26', rod: 26, mustFail: 'hook clamp x +: M4 x 30 engages the whole nut',
      params: (p) => ({ ...p, BOLT_L: 30, BOLT_TIP: p.BOLT_BEARING - 30 }) },
    // Regression cases (kept for good): the short bolt, one seat raised, the cover floating.
    { label: 'M4 x 30 kept at Ø22.5 (2.55 engaged at -0.65)', rod: 22.5,
      mustFail: 'hook clamp x +: M4 x 30 engages the nut at -0.65',
      params: (p) => ({ ...p, BOLT_L: 30, BOLT_TIP: p.BOLT_BEARING - 30, BOLT_SHORT_MIN: 3.2 }) },
    { label: 'the left head seat raised 1 mm', rod: 22, mustFail: 'hook clamp x -: M4 x 30 engages the whole nut',
      shapes: (s, p) => ({ ...s, 'clamp-front': s['clamp-front'].fuse(raisedSeat(-p.BOLT_X, p.BOLT_BEARING)) }) },
    { label: 'the cover 0.2 off the front face', rod: 22, mustFail: 'cover: seated on the front face',
      shapes: (s) => ({ ...s, cover: moved(s.cover, [0, 0.2, 0]) }) },
    { label: 'the cover 0.1 into the front face', rod: 22, mustFail: 'cover: seated on the front face',
      shapes: (s) => ({ ...s, cover: moved(s.cover, [0, -0.1, 0]) }) },
    { label: 'the FreeCAD Ø46 disc kept at Ø26 (pocket ligament)', rod: 26, mustFail: 'rear: nut pocket ligament',
      params: (p) => ({ ...p, DISC_R: 23, OUTLINE: { ...p.OUTLINE, radius: 23, flatHalfWidth: 12, bottomZ: -23 },
        COVER_TIP_Z: 0.2 + Math.sqrt(22.8 ** 2 - 12.7 ** 2) }) },
    { label: 'the receiver tools 0.1 forward of the floor datum (web 4.95)', rod: 22, mustFail: 'front: web behind the slot',
      params: (p) => ({ ...p, DY: p.DY + 0.1 }) },
    { label: 'the front 0.05 off centre in x', rod: 22, mustFail: 'dovetail: tongue flank gap = Fits.dovetail',
      shapes: (s) => ({ ...s, 'clamp-front': moved(s['clamp-front'], [0.05, 0, 0]) }) },
  ],
  datums: (p) => ({ WALL_Y: p.WALL_Y, BORE_R: p.BORE_R, BOLT_X: p.BOLT_X, REAR_BACK: p.REAR_BACK, REAR_FRONT: p.REAR_FRONT,
    NUT_ROOF: p.NUT_ROOF_Y, FRONT_BACK: p.FRONT_BACK, FLOOR_Y: p.FLOOR_Y, FACE_Y: p.FACE_Y, LOCK_Y: p.LOCK_Y,
    BOLT_BEARING: p.BOLT_BEARING, DISC_R: p.DISC_R, DY: p.DY, PLUG_L: p.PLUG_L, HEAD_RECESS_R, COVER_T: p.COVER_T,
    COVER_TIP_Z: p.COVER_TIP_Z, NUT_GRIP: p.fits.nutGrip, COVER_PLUG_CRUSH: p.COVER_PLUG_CRUSH,
    DOVETAIL_FIT: p.fits.dovetail }),
};

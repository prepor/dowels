// Frame A (scripts/build.py): the screw-through-the-rod frame's printed parts. Parts, print poses (FB: rotation, then
// the minimum corner at the origin), parity files, the rod sweep's mating checks.
import type { Shape3D } from 'replicad';
import type { Family, Mating, PartSpec } from '../../lib/family.ts';
import { mate } from '../../lib/family.ts';
import { bounds, box, cyl, distance, intervals, moved, overlap, rad, ray, volume, Z } from '../../lib/geom.ts';
import { frameBreakpoints, frameParams } from './params.ts';
import type { FrameParams } from './params.ts';
import { buildCuff, buildDepthRing, buildDot, buildEndSpine, buildMiddleSpine } from './parts.ts';

const MESH = { tolerance: 0.05, angularTolerance: 0.12 };   // FB: MeshPart LinearDeflection 0.05, AngularDeflection 0.12

/** FreeCAD volumes at Ø22 (cad/*.step). The guards' range: scaled by each part's own size rule, +-30 %. */
const V22 = { 'end-spine': 8237.176, 'middle-spine': 6696.031, cuff: 4977.597, dot: 257.117, 'cb-depth-ring': 1430.681 };
const SCALE: Record<keyof typeof V22, (p: FrameParams) => number> = {
  'end-spine': (p) => (p.SPINE_W / 18) * (p.AXIS_Y / 21),
  'middle-spine': (p) => (p.SPINE_W / 18) * (p.AXIS_Y / 21),
  cuff: (p) => p.CUFF_D / 27,
  dot: () => 1,
  'cb-depth-ring': () => 1,
};
const range = (code: keyof typeof V22) => (p: FrameParams): [number, number] =>
  [0.7 * V22[code] * SCALE[code](p), 1.3 * V22[code] * SCALE[code](p)];
const fc = (code: string) => ({ step: `cad/${code}.step`, stl: `print/${code}.stl`, manifest: 'cad/model.json' });

const parts: PartSpec<FrameParams>[] = [
  { code: 'end-spine', label: 'END support (ledge, cap grooves, printed Ø5.9 screw hole)', build: buildEndSpine,
    printRotation: [90, 0, 0], pose: 'corner', mesh: MESH, volumeRange: range('end-spine'), parity: 'prismatic', freecad: fc('end-spine') },
  { code: 'middle-spine', label: 'MIDDLE support (printed Ø5.9 screw hole)', build: buildMiddleSpine,
    printRotation: [90, 0, 0], pose: 'corner', mesh: MESH, volumeRange: range('middle-spine'), parity: 'prismatic', freecad: fc('middle-spine') },
  { code: 'cuff', label: 'End cap (click-on, closed end down)', build: buildCuff,
    printRotation: [180, 0, 0], pose: 'corner', mesh: MESH, volumeRange: range('cuff'), parity: 'prismatic', freecad: fc('cuff') },
  { code: 'dot', label: 'Cover dot for the Ø11 counterbore', build: buildDot,
    printRotation: [90, 0, 0], pose: 'corner', mesh: MESH, volumeRange: range('dot'), parity: 'prismatic', freecad: fc('dot') },
  { code: 'cb-depth-ring', label: 'Counterbore depth ring (tool)', build: buildDepthRing,
    printRotation: [90, 0, 0], pose: 'corner', mesh: MESH, volumeRange: range('cb-depth-ring'), parity: 'prismatic', freecad: fc('cb-depth-ring') },
];

const EPS = 1e-6;
const fromMinusY = (deg: number): [number, number, number] => [Math.sin(rad(deg)), -Math.cos(rad(deg)), 0];

/** The rod seat of a support: the two lands on the rod (radius R at +-30 deg), the relieved cradle between them, the
 *  largest and the smallest rod seated on the lands clear of the cradle; the support hidden behind the rod. */
function seat(label: string, part: Shape3D, p: FrameParams, z: number): Mating[] {
  const o: [number, number, number] = [0, p.AXIS_Y, z];
  const lands = [p.LAND_ANGLE, -p.LAND_ANGLE].map((a) => ray(part, o, fromMinusY(a), 20));
  const cradle = ray(part, o, fromMinusY(0), 20);
  // a rod of radius R + d on the two lands: its axis moves d / cos 30 along +y; its gap to the cradle bottom
  const gap = (d: number) => cradle + d / Math.cos(rad(p.LAND_ANGLE)) - (p.R + d);
  const width = bounds(part, true).xLen;
  return [
    mate(`${label}: lands on the rod`, Math.max(...lands.map((l) => Math.abs(l - p.R))), lands.every((l) => Math.abs(l - p.R) < EPS),
      `R ${p.R} at +-${p.LAND_ANGLE} deg`, `lands R ${lands.map((l) => l.toFixed(4)).join(', ')}`),
    mate(`${label}: cradle clear of the rod`, Math.min(gap(p.ROD_TOL / 2), gap(-p.ROD_TOL / 2)),
      Math.abs(cradle - p.CRADLE_R) < EPS && Math.min(gap(p.ROD_TOL / 2), gap(-p.ROD_TOL / 2)) >= 0.3 - EPS,
      '>= 0.3 for D +- 0.2 seated on the lands (cradle R + 0.4)', `cradle R ${cradle.toFixed(4)}`),
    mate(`${label}: hidden behind the rod`, p.R - width / 2, p.R - width / 2 >= 2 - EPS, '>= 2 a side inside the rod'),
  ];
}

function frameMating(p: FrameParams, s: Record<string, Shape3D>): Mating[] {
  const end = s['end-spine'], mid = s['middle-spine'], cuff = s.cuff, dot = s.dot, ring = s['cb-depth-ring'];
  const out: Mating[] = [...seat('end support', end, p, -20), ...seat('middle support', mid, p, 8)];
  // The printed screw holes: Ø5.9 on the screw axis (the drill's template), at the end's hole z and the middle's z 0.
  for (const [label, part, z] of [['end support', end, p.END_HOLE_Z], ['middle support', mid, 0]] as const) {
    const y = p.SUPPORT_BACK_Y + 3;
    const d = ray(part, [0, y, z], [1, 0, 0], 10) + ray(part, [0, y, z], [-1, 0, 0], 10);
    out.push(mate(`${label}: printed screw hole`, d, Math.abs(d - p.SUPPORT_HOLE_PRINT_D) < EPS, `Ø${p.SUPPORT_HOLE_PRINT_D}`));
  }
  // The cap over the rod end and the end support (both in the END support's local frame: the cap seated).
  // The largest rod (D + 0.2) seated on the lands sits d / cos 30 off the axis toward the room (the cradle check above):
  // the cap's bore, centred on the nominal axis, clears it by 0.25 - 0.1 - 0.115 = 0.035 at every rod (an earlier
  // version reported 0.15). Measured as the distance from the cap to that rod.
  const boreR = ray(cuff, [0, p.AXIS_Y, -20], [0, 1, 0], 20);
  const dBig = p.ROD_TOL / 2, shift = dBig / Math.cos(rad(p.LAND_ANGLE));
  const seated = cyl(p.R + dBig, 40, [0, p.AXIS_Y + shift, -p.LEDGE_T - 40], Z);   // its end grain on the ledge (z -3)
  const seatedGap = distance(cuff, seated);
  out.push(mate('cap: bore clears the largest rod seated on the lands', seatedGap, seatedGap > 0.02 - EPS && boreR - p.R - dBig >= 0.15 - EPS,
    '> 0.02 to D + 0.2 seated (0.035 by design), 0.15 to it on the axis',
    `bore R ${boreR.toFixed(4)}, seated rod ${shift.toFixed(4)} off the axis`));
  seated.delete();
  const yr = (p.RIDGE_Y0 + p.RIDGE_Y1) / 2;        // the fingers' height (below the bore), clear of the ridges at z -5
  const slot = ray(cuff, [0, yr, -5], [1, 0, 0], 20);
  out.push(mate('cap: spine slot clears the support', slot - p.HW, Math.abs(slot - p.HW - p.SLOT_CLEAR) < EPS,
    `${p.SLOT_CLEAR} a side`, `slot half ${slot.toFixed(4)}`));
  // The detent, per side on the solids: the ridge (cap) and the groove (support) along x at three heights around the
  // ridge tip: the ridge presses the groove's ledge-side flank by the preload (0.15), not its far flank.
  for (const sg of [1, -1]) {
    const dx = (z: number) => {
      const ridge = ray(cuff, [0, yr, z], [sg, 0, 0], 20);                          // the ridge (or the slot wall)
      const face = intervals(end, [0, yr, z], [sg * 20, yr, z]).at(-1)?.[1] ?? 0;   // the support's side (groove)
      return face - ridge;                          // > 0: the ridge would sit inside the support (finger deflection)
    };
    const zs = [p.DETENT_Z - 0.1, p.DETENT_Z, p.DETENT_Z + 0.1];
    const d = zs.map(dx);
    const release = p.HW - (p.CUFF_SLOT_HALF - p.RIDGE_H);
    out.push(mate(`cap: detent x ${sg > 0 ? '+' : '-'} preload on the ledge-side flank`, d[1],
      Math.abs(d[1] - p.DETENT_PRELOAD) < 1e-5 && Math.abs(d[2] - p.DETENT_PRELOAD) < 1e-5 && d[0] < p.DETENT_PRELOAD - 0.05,
      `= ${p.DETENT_PRELOAD.toFixed(2)} at the ridge tip and toward the ledge, less away from it; release ${release.toFixed(2)}`,
      `deflection ${d.map((v) => v.toFixed(4)).join(' / ')} at z ${zs.join(' / ')}`));
  }
  // Seated: the cap's end wall on the ledge (z 0), nothing but the two ridges touching the support.
  const touching = overlap(cuff, end);
  const ridgeZone = (sg: number) => cyl(1.5, 6, [sg * p.CUFF_SLOT_HALF, yr, p.DETENT_Z - 3], Z);
  const outsideRidges = overlap(cuff.clone().cut(ridgeZone(1)).cut(ridgeZone(-1)), end);
  const onLedge = overlap(moved(cuff, [0, 0, -0.02]).cut(ridgeZone(1)).cut(ridgeZone(-1)), end);
  out.push(mate('cap: seated on the ledge, only the ridges press the support', outsideRidges,
    outsideRidges < 1e-6 && touching > 1e-4 && onLedge > 1e-3, 'ridges press (> 0), nothing else; the end wall blocks at z 0',
    `ridge contact ${touching.toFixed(4)} mm³, end wall 0.02 lower ${onLedge.toFixed(4)} mm³`));
  // The cap covers the end screw's counterbore and head, measured on the cap (FreeCAD check.py
  // end_caps_cover_end_screws: >= 1.0 past the recess's far edge, the head hidden, >= 1.0 from cap to head): the mouth
  // found by rays from below in the wall (round the crown), rays from the room over the recess's footprint must meet
  // the cap before the rod, the distance from the cap to the screw head.
  const zb = p.END_HOLE_Z, rc = p.CB_D / 2;
  const mouth = Math.max(...[-30, 0, 30].map((deg) => {
    const rr = p.R + 1.2, o: [number, number, number] = [rr * Math.sin(rad(deg)), p.AXIS_Y + rr * Math.cos(rad(deg)), -60];
    return -60 + ray(cuff, o, [0, 0, 1], 60);
  }));
  const over = [-rc, 0, rc].flatMap((x) => [zb - rc, zb, zb + rc].map((z) => {
    const rod = p.AXIS_Y + Math.sqrt(p.R ** 2 - x ** 2);
    return (p.AXIS_Y + 30 - ray(cuff, [x, p.AXIS_Y + 30, z], [0, -1, 0], 30)) > rod;   // cap material above the rod there
  }));
  const head = cyl(p.SCREW_HEAD_D_USE / 2, p.SCREW_HEAD_K, [0, p.CB_FLOOR_Y, zb]);
  const toHead = distance(cuff, head);
  head.delete();
  // Complete coverage (a strip trimmed between the rays once exposed 0.29 of the recess): the cap's wall
  // must fill a shell R + 1.0 .. R + 1.5 (mid-wall: clear of the bore's lead-in and the mouth chamfer) over the whole
  // recess footprint plus the 1.0 margin all round (a Ø(CB_D + 2) cylinder along y toward the room). Any cap material
  // missing through the wall there leaves a volume deficit.
  const shell = cyl(p.R + 1.5, 4 * rc + 8, [0, p.AXIS_Y, zb - 2 * rc - 4], Z)
    .cut(cyl(p.R + 1.0, 4 * rc + 10, [0, p.AXIS_Y, zb - 2 * rc - 5], Z));
  const footprint = shell.intersect(cyl(rc + 1.0, p.R + 5, [0, p.AXIS_Y, zb]));
  const deficit = volume(footprint) - volume(footprint.clone().intersect(cuff.clone()));
  footprint.delete();
  const cover = (zb - rc) - mouth;
  out.push(mate('cap: covers the end screw\'s counterbore', Math.min(cover, -deficit), cover >= 1.0 - EPS && over.every(Boolean)
    && deficit < 1e-3 && toHead >= 1.0 - EPS,
  '>= 1.0 past the recess, the wall complete over all of it + 1.0, >= 1.0 from the head (check.py)',
  `mouth z ${mouth.toFixed(3)}, wall missing ${deficit.toFixed(4)} mm³ over the recess + 1.0, ${over.filter(Boolean).length} / 9 rays, `
  + `head ${toHead.toFixed(3)}`));
  // The dot in the Ø11 counterbore: body 0.05 a side, ribs crush, seated on the screw head, its top the rod's crown.
  const body = ray(dot, [8, (p.DOT_BOTTOM_Y + p.CROWN_Y) / 2, -8], [-1, 0, 1].map((v) => v / Math.SQRT2) as [number, number, number], 20);
  const bodyR = Math.hypot(8, 8) - body;
  const tips = [0, 120, 240].map((phi) => {
    const d: [number, number, number] = [Math.sin(rad(phi)), 0, Math.cos(rad(phi))];
    return 8 - ray(dot, [8 * d[0], p.DOT_BOTTOM_Y + 1.2, 8 * d[2]], [-d[0], 0, -d[2]], 8);
  });
  const crush = Math.min(...tips) - p.CB_D / 2;
  out.push(mate('dot: in the Ø11 recess', crush, Math.abs(p.CB_D / 2 - bodyR - 0.05) < 1e-4 && crush > 0.05 && crush < 0.1,
    'body 0.05 a side, ribs 0.05 .. 0.1 into the wall', `body R ${bodyR.toFixed(4)}, rib tips ${tips.map((t) => t.toFixed(4)).join(', ')}`));
  const bb = bounds(dot, true);
  const crown = [0, 3, 5].map((x) => p.CROWN_Y + 2 - ray(dot, [x, p.CROWN_Y + 2, 0], [0, -1, 0], 10)
    - (p.AXIS_Y + Math.sqrt(p.R ** 2 - x ** 2)));
  out.push(mate('dot: on the screw head, its top the crown', Math.max(...crown.map(Math.abs)),
    Math.abs(bb.yMin - p.HEAD_TOP_Y) < EPS && crown.every((c) => Math.abs(c) < 1e-5), `bottom Y ${p.HEAD_TOP_Y.toFixed(2)}, top = R ${p.R}`));
  // The screw stack: the head below the counterbore's lowest rim, the plug reached, the tip inside the wall hole.
  const rimY = p.AXIS_Y + Math.sqrt(p.R ** 2 - (p.CB_D / 2) ** 2);
  out.push(mate('screw: head below the counterbore rim', rimY - p.HEAD_TOP_Y, rimY - p.HEAD_TOP_Y >= 1.0 - EPS, '>= 1.0 (1.63 at Ø22)'));
  const embed = p.SCREW_L - p.FIXTURE_T, tipDepth = embed;
  out.push(mate(`screw: SPAX 5 x ${p.SCREW_L} through the plug, inside the Ø6 x 50 hole`, tipDepth,
    embed >= p.PLUG_L + p.SCREW_D - EPS && tipDepth <= p.WALL_HOLE_DEPTH - 5 + EPS,
    `${p.PLUG_L + p.SCREW_D} .. ${p.WALL_HOLE_DEPTH - 5} into the wall`, `fixture ${p.FIXTURE_T.toFixed(2)}`));
  // The depth ring on the crown sets the counterbore depth: collar face to cutter face = ring + depth.
  const rb = bounds(ring, true);
  out.push(mate('depth ring: on the crown, 15 long', rb.yLen, Math.abs(rb.yMin - p.CROWN_Y) < EPS && Math.abs(rb.yLen - p.CB_RING_L) < EPS,
    `${p.CB_RING_L} from the crown (collar at ${p.CB_RING_L + p.CB_DEPTH})`));
  return out;
}

export const frame: Family<FrameParams> = {
  id: 'frame',
  label: 'Frame A (screw through the rod)',
  params: (d) => frameParams(d),
  rod: (p) => p.D,
  parts,
  offered: { min: 18, max: 26 },
  breakpoints: frameBreakpoints,
  // one support: one SPAX through the rod and the support into a wall plug, a tape flat on its back (README option A)
  hardware: (p, code) => (code === 'end-spine' || code === 'middle-spine' ? [
    { item: `SPAX pan head 5 x ${p.SCREW_L}, T20 (heads <= Ø10.0, threads <= 5.1)`, qty: 1,
      why: p.SCREW_L === 70 ? undefined : `the fixture is ${p.FIXTURE_T.toFixed(1)} mm (<= 25): 5 x 60 meets the plug's rule, 5 x 70 would reach past the hole` },
    { item: 'fischer DuoPower 6 x 30 (Ø6 x 50 wall hole)', qty: 1 },
    { item: 'tesa Powerbond Indoor 19 x 1.1 mm, 18 mm piece', qty: 1 }] : []),
  notes: (p) => ({ screws: `SPAX 5 x ${p.SCREW_L} + fischer DuoPower 6 x 30`, spine_mm: p.SPINE_W, cap_d_mm: +p.CUFF_D.toFixed(3) }),
  mating: frameMating,
  negatives: [
    { label: 'the FreeCAD SPAX 5 x 70 kept at Ø18 (tip 48.5 into the 50 mm hole)', rod: 18,
      mustFail: 'screw: SPAX 5 x 70 through the plug, inside the Ø6 x 50 hole', params: (p) => ({ ...p, SCREW_L: 70 }) },
    // (kept at Ø18 the 18 mm spine falls apart: the cradle cuts through its sides, the middle support is 3 solids)
    { label: 'the FreeCAD 18 mm spine kept at Ø20 (1 mm inside the rod)', rod: 20, mustFail: 'end support: hidden behind the rod',
      params: (p) => ({ ...p, SPINE_W: 18, HW: 9 }) },
    { label: 'the grooves centred on the ridges (the first design\'s geometry: no preload)', rod: 22,
      mustFail: 'cap: detent x + preload on the ledge-side flank', params: (p) => ({ ...p, GROOVE_Z: p.DETENT_Z }) },
    { label: 'the cap 0.1 off the ledge', rod: 22, mustFail: 'cap: seated on the ledge, only the ridges press the support',
      shapes: (s) => ({ ...s, cuff: moved(s.cuff, [0, 0, 0.1]) }) },
    { label: 'the lands 0.1 into the rod', rod: 22, mustFail: 'end support: lands on the rod',
      params: (p) => ({ ...p, LAND_R: p.R - 0.1 }) },
    // Regression case (kept for good): the cap's mouth trimmed 2 mm, 0.5 of the counterbore exposed.
    { label: 'the cap mouth trimmed 2 mm (the counterbore 0.5 exposed)', rod: 22, mustFail: 'cap: covers the end screw\'s counterbore',
      shapes: (s, p) => ({ ...s, cuff: s.cuff.cut(box([60, 60, 2], [-30, 0, p.CUFF_MOUTH_Z])) }) },
    // A 4 mm strip trimmed 2 mm off one side of the mouth, between the rays (0.29 of the recess bare)
    { label: 'a 4 mm strip of the cap mouth trimmed 2 mm at x 1 .. 5 (0.29 of the counterbore exposed)', rod: 22,
      mustFail: 'cap: covers the end screw\'s counterbore',
      shapes: (s, p) => ({ ...s, cuff: s.cuff.cut(box([4, 60, 2], [1, 0, p.CUFF_MOUTH_Z])) }) },
    { label: 'the cap bore 0.05 tighter (the seated rod touches)', rod: 22, mustFail: 'cap: bore clears the largest rod seated on the lands',
      params: (p) => ({ ...p, CUFF_BORE_D: p.CUFF_BORE_D - 0.1 }) },
  ],
  datums: (p) => ({ AXIS_Y: p.AXIS_Y, R: p.R, HW: p.HW, CRADLE_R: p.CRADLE_R, LAND_ANGLE: p.LAND_ANGLE,
    SUPPORT_BACK_Y: p.SUPPORT_BACK_Y, END_HOLE_Z: p.END_HOLE_Z, END_FREE_Z: p.END_FREE_Z, MID_TOP_Z: p.MID_TOP_Z,
    MID_BOTTOM_Z: p.MID_BOTTOM_Z, LEDGE_T: p.LEDGE_T, CUFF_SLOT_HALF: p.CUFF_SLOT_HALF, CUFF_MOUTH_Z: p.CUFF_MOUTH_Z,
    CUFF_TOP_Z: p.CUFF_TOP_Z, DETENT_Z: p.DETENT_Z, GROOVE_Z: p.GROOVE_Z, RIDGE_Y: (p.RIDGE_Y0 + p.RIDGE_Y1) / 2,
    GROOVE_Y0: p.GROOVE_Y0, GROOVE_Y1: p.GROOVE_Y1, CROWN_Y: p.CROWN_Y, CB_D: p.CB_D, DOT_BOTTOM_Y: p.DOT_BOTTOM_Y,
    HEAD_TOP_Y: p.HEAD_TOP_Y, CB_RING_L: p.CB_RING_L }),
};

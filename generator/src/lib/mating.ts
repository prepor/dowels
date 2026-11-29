// Mating checks shared by the clamp families, measured on the built parts with line probes and distances (not read
// back from the parameters): a variant is usable only if its parts meet the rod, the hardware and each other as at 22.
import type { Shape3D } from 'replicad';
import { cyl, distance, house, intervals, rad, ray, volume } from './geom.ts';
import type { V3 } from './geom.ts';
import { mate } from './family.ts';
import type { Mating } from './family.ts';
import { M4 } from './hardware.ts';
import { HEAD_RECESS_R, NP, PLUG } from './features/constants.ts';
import { plugWebs } from './features/coverPlug.ts';
import { FIT_RANGES } from './fits.ts';
import type { RodFrame } from './rod.ts';

const xy = (deg: number): V3 => [Math.cos(rad(deg)), Math.sin(rad(deg)), 0];
const TOL = 1e-6;

/** The rod seat of a rib-gripping half: the smooth bore clears the largest rod (D + 0.2) and the rib tips bite the
 *  smallest (D - 0.2), both measured from the rod axis. `bore` = [z, azimuth] of a probe between the ribs; `ribs` = the
 *  [z, azimuth] of rib tips (a torus at z 0, a long rib). Design at 22: bore R + 0.15, tips R - 0.2. */
export function rodSeat(label: string, part: Shape3D, r: RodFrame, bore: [number, number], ribs: [number, number][]): Mating[] {
  const big = r.R + r.ROD_TOL / 2, small = r.R - r.ROD_TOL / 2;
  const boreR = ray(part, [0, 0, bore[0]], xy(bore[1]));
  const tips = ribs.map(([z, az]) => ray(part, [0, 0, z], xy(az)));
  const out = [mate(`${label}: bore clears the largest rod`, boreR - big, boreR - big >= 0.05 - TOL,
    '>= 0.05 radial (bore R + 0.15, rod D + 0.2)', `bore R ${boreR.toFixed(4)}`)];
  if (tips.length) {
    const bite = Math.min(...tips.map((t) => small - t)), maxBite = Math.max(...tips.map((t) => big - t));
    out.push(mate(`${label}: ribs bite the smallest rod`, bite, bite >= 0.1 - TOL && maxBite <= 0.3 + TOL,
      '0.1 on D - 0.2 .. 0.3 on D + 0.2 (tips R - 0.2)', `tips R ${tips.map((t) => t.toFixed(4)).join(', ')}`));
  }
  return out;
}

/** A front's entry: the mouth below the rod (y -3) is wider than the largest rod by 0.8 (0.4 a side), so the front
 *  slides on straight over the rod. */
export function frontMouth(label: string, front: Shape3D, r: RodFrame): Mating {
  const w = ray(front, [0, -3, 0], [1, 0, 0]) + ray(front, [0, -3, 0], [-1, 0, 0]);
  return mate(`${label}: mouth slides over the largest rod`, w - (r.D + r.ROD_TOL), w - (r.D + r.ROD_TOL) >= 0.8 - TOL,
    '>= 0.8 (23 mm entry on a 22.2 rod)', `mouth ${w.toFixed(4)}`);
}

/** Where a captive M4 nut sits and how far the rib tips grip it, measured in the nut-holding half: the roof from a
 *  probe up the pocket between the ribs (60 deg), the grip from a probe to the 0-deg rib at the nut's middle. */
export function nutPocket(label: string, part: Shape3D, x: number, mouthY: number, grip: number): { roof: number; mating: Mating[] } {
  const o: V3 = [x + 2.8 * Math.cos(rad(60)), mouthY - 1, 2.8 * Math.sin(rad(60))];
  const roof = o[1] + ray(part, o, [0, 1, 0], 40);
  const tip = ray(part, [x, roof - NP.NUT_M / 2, 0], [1, 0, 0], 8);
  const got = NP.NUT_AF / 2 - tip;
  return { roof, mating: [mate(`${label}: nut grip x ${x > 0 ? '+' : '-'}`, got, got >= NP.GRIP_MIN - TOL && Math.abs(got - grip) < 1e-4,
    `>= ${NP.GRIP_MIN} and = Fits.nutGrip ${grip}`, `rib tip R ${tip.toFixed(4)}`)] };
}

/** The ligament from a nut pocket's +x flat to the part's outer face (along +x at the nut middle). */
export function ligament(label: string, part: Shape3D, x: number, y: number, min: number): Mating {
  const hits = intervals(part, [x, y, 0], [x + 30, y, 0]);
  const value = hits.length ? hits[hits.length - 1][1] - NP.POCKET_AF / 2 : 0;
  return mate(`${label}: nut pocket ligament`, value, value >= min - TOL, `>= ${min}`);
}

/** The bearing face of a front's head recess, from probes down the recess beside the hole (r 3 from the bolt axis at
 *  x - 3, x + 3 and z - 3: inside the Ø7.5 recess, outside the Ø4.3 hole). Each bolt is probed on its own: the head
 *  sits on the highest point of its seat, and a seat that is not one flat face fails `seatFlat`. */
export function headSeat(label: string, front: Shape3D, x: number, fromY: number, expected: number):
  { bearing: number; mating: Mating[] } {
  const ys = ([[3, 0], [-3, 0], [0, -3]] as [number, number][])
    .map(([dx, dz]) => fromY - ray(front, [x + dx, fromY, dz], [0, -1, 0], 40));
  const bearing = Math.max(...ys), spread = bearing - Math.min(...ys);
  const side = x > 0 ? '+' : '-';
  return { bearing, mating: [mate(`${label}: head seat x ${side} = the bolt rule`, bearing - expected,
    Math.abs(bearing - expected) < 1e-6 && spread < 1e-6, '0 (one flat seat at the rule\'s bearing)',
    `seat y ${ys.map((y) => y.toFixed(4)).join(', ')}`)] };
}

/** Bolt reach through the nut: an M4 x L seated on `bearing`, its nut on `roof`, at the nominal length and at both
 *  ends of the agreed +-0.65 length tolerance (every family): the whole nut engaged nominally, at least `shortMin` of
 *  it engaged by a bolt 0.65 short (default the whole nut; a family states a lower bound only where FreeCAD's own
 *  geometry has one, and reports it), the tip clear of the wall by a bolt 0.65 long. `band`: W's rules on top, the tip
 *  >= 5 off the wall and past the nut at -0.65. */
export function boltReach(label: string, wallY: number, bearing: number, roof: number, L: number,
  opts: { shortMin?: number; band?: { tipOffWallMin: number } } = {}): Mating[] {
  const tol = M4.lengthTol, nutLo = roof - M4.nutM, shortMin = opts.shortMin ?? M4.nutM;
  const engaged = (len: number) => Math.min(bearing, roof) - Math.max(bearing - len, nutLo);
  const tip = bearing - L, wall = tip - wallY, past = nutLo - tip;
  const out = [
    mate(`${label}: M4 x ${L} engages the whole nut`, engaged(L), engaged(L) >= M4.nutM - 1e-4, `>= ${M4.nutM}`,
      `bearing Y ${(bearing - wallY).toFixed(3)}, nut Y ${(nutLo - wallY).toFixed(3)}..${(roof - wallY).toFixed(3)}, tip Y ${wall.toFixed(3)}`),
    mate(`${label}: M4 x ${L} engages the nut at -${tol}`, engaged(L - tol), engaged(L - tol) >= shortMin - 1e-4,
      `>= ${shortMin}${shortMin < M4.nutM ? ` (bounded: the whole nut is ${M4.nutM})` : ''}`),
    mate(`${label}: M4 x ${L} tip clear of the wall at +${tol}`, wall - tol, wall - tol > 0, '> 0'),
  ];
  if (opts.band) {
    out.push(mate(`${label}: tip off the wall (W gate)`, wall, wall >= opts.band.tipOffWallMin - TOL, `>= ${opts.band.tipOffWallMin}`));
    out.push(mate(`${label}: tip past the nut at -${tol} (W gate)`, past - tol, past - tol > 0, '> 0'));
  }
  return out;
}

/** The M4 head envelopes (ISO 4762, Ø7.22 x 4) seated at `bearing` at each bolt x, axis +y. */
export const m4Heads = (xs: number[], bearing: number): Shape3D[] => xs.map((x) => cyl(M4.headR, M4.headK, [x, bearing, 0]));

/** The cover's plugs clear one bolt's head by at least `min` (measured: the minimum distance cover to that head). */
export function plugsClearHeads(label: string, cover: Shape3D, heads: Shape3D[], min: number): Mating {
  const d = Math.min(...heads.map((h) => distance(cover, h)));
  return mate(`${label}: cover plugs clear the M4 heads`, d, d >= min - TOL, `>= ${min}`);
}

/** The cover seated on the front face, measured face to face and not through the plugs: at each (x, z) probe point of
 *  the cover's frame (clear of plugs, notches and openings) a line along y finds the cover's back face and the front's
 *  face; the gap must be 0 at every point (positive: floating, negative: pushed into the front). Then the only contact
 *  of cover and front is the plug ribs' crush: contact > 0.01 mm³ and none of it outside `ribs` (the ribs' envelopes). */
export function coverSeat(cover: Shape3D, front: Shape3D, faceY: number, points: [number, number][], ribs: Shape3D[],
  crush = 0.25): Mating[] {
  const gaps = points.map(([x, z]) => {
    const back = intervals(cover, [x, faceY + 10, z], [x, faceY - 5, z])[0];
    const face = ray(front, [x, faceY + 10, z], [0, -1, 0], 20);
    return back ? face - back[1] : NaN;
  });
  const worst = gaps.reduce((w, g) => (Math.abs(g) > Math.abs(w) || Number.isNaN(g) ? g : w), 0);
  const contact = cover.clone().intersect(front.clone());
  const all = volume(contact);
  const outside = ribs.reduce((c, r) => c.cut(r.clone()), contact);
  const stray = volume(outside);
  return [
    mate('cover: seated on the front face', worst, gaps.every((g) => Math.abs(g) < 1e-6),
      '0 at every probe (> 0 floating, < 0 penetrating)', `gaps ${gaps.map((g) => g.toFixed(4)).join(', ')}`),
    // a grip <= 0 (the plug coupon's loosest variants, for a printer that prints the ribs fat) touches nothing in CAD
    crush > 0 ? mate('cover: touches the front only at its plug ribs', stray, all > 0.01 && stray < 1e-3,
      'rib contact > 0.01 mm³, < 0.001 mm³ elsewhere', `contact ${all.toFixed(4)} mm³`)
      : mate('cover: touches the front only at its plug ribs', all, all < 1e-3,
        `no contact at a grip of ${crush} (<= 0), < 0.001 mm³`, `contact ${all.toFixed(4)} mm³`),
  ];
}

/** The envelopes of the plug ribs (with their lead cones) of plugs at `xs`, tip y0, `length` long: where a cover may
 *  touch the front's recess. */
export function plugRibEnvelopes(xs: number[], y0: number, recessR: number, crush: number): Shape3D[] {
  const c = recessR + crush - PLUG.RIB_R;
  return [...xs.flatMap((x) => PLUG.RIB_ANGLES.map((deg) =>
    cyl(PLUG.RIB_R + 0.01, PLUG.LENGTH + 0.02, [x + c * Math.cos(rad(deg)), y0 - 0.01, c * Math.sin(rad(deg))]))),
  ...plugWebs(xs, y0, crush, 0.01)];               // from a 0.50 grip the webs join the ribs and press with them
}

/** The plug rib crush: from outside each rib (0 / 180 / 270 deg) at the plug's mid length, the first material is the
 *  rib tip; crush = tip radius - the Ø7.5 recess radius. */
export function plugCrush(label: string, cover: Shape3D, x: number, yMid: number, recessR: number, crush: number): Mating {
  const tips = [0, 180, 270].map((deg) => {
    const d: V3 = [Math.cos(rad(deg)), 0, Math.sin(rad(deg))];
    return 6 - ray(cover, [x + 6 * d[0], yMid, 6 * d[2]], [-d[0], 0, -d[2]], 6);
  });
  const got = Math.min(...tips) - recessR, spread = Math.max(...tips) - Math.min(...tips);
  // Below W's 0.10 (the CAD qualification band) is a printer's calibrated pick: accepted, with the params' warning
  const min = FIT_RANGES.coverPlugCrush.min;
  return mate(`${label}: plug rib crush x ${x > 0 ? '+' : '-'}`, got, Math.abs(got - crush) < 1e-4 && spread < 1e-4 && got >= min - TOL,
    `= Fits.coverPlugCrush ${crush}, >= ${min.toFixed(2)} (the coupons' loosest)`);
}

/** A broken variant for the families' negatives: a 1 mm house-shaped ring that raises ONE
 *  head seat (the part stays one valid solid). */
export const raisedSeat = (x: number, bearing: number): Shape3D =>
  house(HEAD_RECESS_R, 1, [x, bearing, 0]).cut(house(M4.clearance / 2, 1.2, [x, bearing - 0.1, 0]));

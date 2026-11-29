// Every number of rail C (one horizontal rail = the rear half of the clamp for N rods), as a function of the rod
// diameter D, the fits and the rail's own options (rod count, pitch, longest printable piece).
// Source: scripts/rail_clamp.py (RC). At every rod the rail IS the band support (src/families/band: bandParams and
// buildSupport, fused whole), so every station number comes from bandParams(D, fits); between the rods the thin web.
// D = 22, N = 5, pitch 90, 300 mm reproduce FreeCAD exactly (rail-e2k + rail-s3e). Rule tags as in src/lib/rod.ts.
import { bandParams } from '../band/params.ts';
import type { Fits } from '../../lib/fits.ts';

export type RailParams = ReturnType<typeof railParams>;

/** The rail's own parameters (beyond the rod and the fits). */
export interface RailOptions {
  /** Rods on the wall (one rail row): 1 .. 10. */
  n: number;
  /** Rod spacing (mm). RC uses params.PITCH 90. */
  pitch: number;
  /** The longest printed piece (mm, along the rail, tongue included): RC L_MAX 300 (H2S 340 / H2D 325 beds). */
  maxLen: number;
  /** Which rod counts' pieces to build: default [n]. The sweep passes 1 .. 10 to check every layout at once (each
   *  distinct piece is built once), or 'worst' (worstLayouts()). */
  layouts?: number[] | 'worst';
  /** Build the key coupon too (it depends on D and the fits only; the sweep builds it once a rod). */
  extras?: boolean;
  /** Build only these piece codes of the layouts (the sweep: one piece a job, its checks run on what is built). */
  only?: string[];
  /** Run the checks that are once a case: every rod count's split from the specs, the fronts at the pitch (default). */
  global?: boolean;
}

export const RAIL_DEFAULTS: Readonly<RailOptions> = Object.freeze({ n: 5, pitch: 90, maxLen: 300 });

/** What the generator offers (the sweep's verdict, README "Rail C"). */
export const RAIL_OFFERED = { n: { min: 1, max: 10 }, pitch: { min: 62, max: 195 }, maxLen: { min: 200, max: 340 } } as const;

/** One printed rail piece (RC wall_pieces / coupon_specs): rod x list, extent, end kinds, dummy grooves, notches. */
export interface PieceSpec {
  code: string;
  rods: number[];
  x0: number;
  x1: number;
  left: 'end' | 'socket' | 'stub';
  right: 'end' | 'knob' | 'stub';
  grooves: number[];
  notches?: number[];
  ribs?: boolean;
}

/** The web section between the supports and the joint in it: RC SECTIONS['thin'] (the maintainer's choice, 2026-10-28). All [wall]:
 *  the web lies on the wall, 6 deep (the rod's back stays at Y 10), 14 tall; the joint is fixed by the web. */
export const THIN = {
  web_h: 14.0, web_d: 6.0, neck: 3.5, tip: 4.9, length: 5.0, key_d: 2.6, tip_clear: 0.3, tip_chamfer: 0.5,
} as const;

/** RC groups(): rods per piece, the fewest pieces of <= kmax rods, as even as possible and symmetric about the middle
 *  (an odd extra rod goes to the middle piece, or to the last piece when the count is even; pairs go to both ends). */
export function groups(n: number, kmax: number): number[] {
  const m = Math.ceil(n / kmax);
  const base = Math.floor(n / m);
  let r = n - base * m;
  const g = Array.from({ length: m }, () => base);
  if (r % 2) {
    g[m % 2 ? Math.floor(m / 2) : m - 1] += 1;
    r -= 1;
  }
  for (let i = 0; r; i++) {
    if (g[i] < kmax && g[m - 1 - i] < kmax && i !== m - 1 - i) {
      g[i] += 1; g[m - 1 - i] += 1; r -= 2;
    }
    if (i > m) throw new Error(`groups(${n}, ${kmax}): cannot place the extra rods`);
  }
  if (g.reduce((a, b) => a + b, 0) !== n || Math.max(...g) > kmax) throw new Error(`groups(${n}, ${kmax}) = ${g}`);
  return g;
}

/** RC wall_pieces(): the pieces of one rail row of n rods split into the groups g. */
export function wallPieces(n: number, pitch: number, end: number, g: number[]): PieceSpec[] {
  const rods = Array.from({ length: n }, (_, i) => pitch * i);
  const out: PieceSpec[] = [];
  let i0 = 0;
  g.forEach((k, j) => {
    const r = rods.slice(i0, i0 + k);
    i0 += k;
    const left = j === 0 ? 'end' : 'socket', right = j === g.length - 1 ? 'end' : 'knob';
    const x0 = r[0] - (left === 'end' ? end : pitch / 2), x1 = r[r.length - 1] + (right === 'end' ? end : pitch / 2);
    out.push({ code: `${left === 'end' ? 'E' : 'S'}${k}${right === 'end' ? 'E' : 'K'}`, rods: r, x0, x1, left, right,
      grooves: r.slice(1).map((b, q) => (r[q] + b) / 2) });
  });
  return out;
}

/** The printed length of a piece along the rail: its extent plus the tongue past a knob end (RC layout check). */
export const printedLength = (s: PieceSpec) => s.x1 - s.x0 + (s.right === 'knob' ? THIN.length : 0);

/** The hanging piece (RC rail_clamp_check hang_on_tongue): while its holes are marked the next piece hangs on the
 *  tongue; RC proves 8.74 MPa von Mises in the neck at 3 x the weight of rail-s3e, limit 15. The joint is the same at
 *  every D and pitch, so the neck stress scales with the hanging piece's moment about its seam (volume x lever,
 *  mm³·mm): at most 15 / 8.74 x rail-s3e's 6.939e6 (FreeCAD's STEP). */
export const HANG = { MOMENT_DESIGN: 6939186.5, SIGMA_DESIGN: 8.74, SIGMA_MAX: 15.0, MARGIN: 1.03 } as const;
export const HANG_MOMENT_MAX = HANG.MOMENT_DESIGN * HANG.SIGMA_MAX / HANG.SIGMA_DESIGN;

/** A socket piece's hanging moment from its specs (no geometry): every station the band support's volume at its rod,
 *  the webs 83 mm² (14 x 6 less the two R1.5 rounds). 1.4 % above FreeCAD's rail-s3e (the grooves and the socket are
 *  not taken off); the sweep measures the built piece. */
export function hangMomentEstimate(s: PieceSpec, supportVolume: number, hw: number, overlap: number): number {
  let m = s.rods.reduce((a, x) => a + supportVolume * (x - s.x0), 0);
  const spans: [number, number][] = [];
  if (s.left !== 'end') spans.push([s.x0, s.rods.length ? s.rods[0] - hw + overlap : s.x1]);
  s.rods.slice(1).forEach((b, i) => spans.push([s.rods[i] + hw - overlap, b - hw + overlap]));
  if (s.right !== 'end' && s.rods.length) spans.push([s.rods[s.rods.length - 1] + hw - overlap, s.x1]);
  for (const [a, b] of spans) m += 83 * (b - a) * ((a + b) / 2 - s.x0);
  return m;
}

/** [derived rule] The split: the fewest rods per piece limit kmax, from n down, whose layout prints every piece within
 *  maxLen and keeps every hanging (socket) piece within RC's neck bound (`hangOk`, with a 3 % margin on the estimate).
 *  RC splits with K_MAX = 3 and checks L_MAX 300; at pitch 90 this gives exactly that (a 3-rod middle piece is 275 long,
 *  any 4-rod piece >= 338; the heaviest hanging piece is 0.63 of the bound), so it reproduces RC for every n (2 + 3 at
 *  n = 5). At another pitch or bed it fits as many rods a piece as the bed and the neck take. */
export function splitRule(n: number, pitch: number, maxLen: number, end: number, hangOk: (s: PieceSpec) => boolean = () => true):
  { kmax: number; pieces: PieceSpec[] } {
  for (let k = n; k >= 1; k--) {
    const pieces = wallPieces(n, pitch, end, groups(n, k));
    if (pieces.every((s) => printedLength(s) <= maxLen + 1e-9 && (s.left !== 'socket' || hangOk(s)))) return { kmax: k, pieces };
  }
  throw new Error(`no split of ${n} rods at pitch ${pitch} prints within ${maxLen} mm (a one-rod piece is too long or too heavy)`);
}

/** The rod counts a default-gate case builds: n, and the largest few whose split uses the most rods a piece (they hold
 *  the longest and heaviest pieces and every end kind), plus 10. The other counts are checked from their specs there
 *  and built in --full. */
export function worstLayouts(split: (n: number) => { pieces: PieceSpec[] }, n: number = RAIL_DEFAULTS.n): number[] {
  const ks = Array.from({ length: 10 }, (_, i) => {
    try { return { n: i + 1, k: Math.max(...split(i + 1).pieces.map((x) => x.rods.length)) }; }
    catch { return { n: i + 1, k: 0 }; }
  });
  const top = Math.max(...ks.map((x) => x.k));
  const big = ks.filter((x) => x.k === top).map((x) => x.n).slice(-3);
  return [...new Set([n, ...big, 10])].filter((x) => ks[x - 1].k > 0).sort((a, b) => a - b);
}

export function railParams(rodDiameter = 22, fitOverrides: Partial<Fits> = {}, options: Partial<RailOptions> = {}) {
  const band = bandParams(rodDiameter, fitOverrides);
  const o: RailOptions = { ...RAIL_DEFAULTS, ...options };
  if (!(Number.isInteger(o.n) && o.n >= 1 && o.n <= 10)) throw new Error(`rod count ${o.n}: 1 .. 10`);
  if (!(o.pitch > 0 && o.maxLen > 0)) throw new Error(`pitch ${o.pitch}, piece length ${o.maxLen}: must be positive`);
  const { fits, WALL_Y } = band;

  // ---------------------------------------------------------------- the band support the rail repeats (W)
  const ROOM_Y = band.SUP_FRONT;                 // the support's room face (Y 14.5 at 22): [axis] the clamp split
  const RAIL_D = ROOM_Y - WALL_Y;                // 14.5 at 22 (3.5 + R)
  const HW = band.BAND_HALF_W, HH = band.BAND_HALF_H;   // 23 / 14 at 22: the band (HW grows with D, HH fixed)
  const RIM = band.RIM_ROUND;                    // R1.5 on the room-side rims

  // ---------------------------------------------------------------- the rail (RC)
  const END = HW;                                // rail end flush with the outer front's side (the support's own end)
  const OVERLAP = 2.0;                           // a web runs this far into the support it joins
  const GROOVE = 0.8;                            // every gap: a 45-deg V, 0.8 deep (1.6 wide), room face + top + bottom
  const FIT = fits.railKey;                      // dovetail flank fit per side (RC FIT -0.05)
  const ROOF_CLEAR = 0.15;                       // tongue top to socket roof (one layer at 0.2 mm before sag)
  const RIB = { r: 0.3, protrude: 0.10, lead: 0.4, at: [1 / 3, 2 / 3] } as const;   // coupon pair 4's flank ribs
  const LEAD_IN = 0.2;                           // 45-deg lead-in on the tongue's top edges and the socket's mouth
  const COVE_R = 3.0;                            // R3 cove where the web's room face meets a support
  const SEC = { ...THIN, web_r: RIM };

  // ---------------------------------------------------------------- the layout
  // The band support's volume at D, scaled from FreeCAD's 14629.3 at 22 by its width x depth (the guards' and the hang
  // estimate's number; the sweep measures the built pieces).
  const SUPPORT_VOLUME = 14629.329 * (HW / 23) * (RAIL_D / 14.5);
  const hangOk = (s: PieceSpec) => HANG.MARGIN * hangMomentEstimate(s, SUPPORT_VOLUME, HW, OVERLAP) <= HANG_MOMENT_MAX;
  const split = (n: number) => splitRule(n, o.pitch, o.maxLen, END, hangOk);
  const { kmax, pieces } = split(o.n);
  const which = o.layouts === 'worst' ? worstLayouts(split, o.n) : o.layouts ?? [o.n];
  const layouts = [...new Set(which)].sort((a, b) => a - b).map((n) => ({ n, ...split(n) }));
  // Every rod count 1 .. 10 from its specs (the sweep's arithmetic check; a count without a split records why).
  const allLayouts = Array.from({ length: 10 }, (_, i) => {
    try { return { n: i + 1, pieces: split(i + 1).pieces }; }
    catch (e) { return { n: i + 1, pieces: null, error: (e as Error).message }; }
  });

  // ---------------------------------------------------------------- the key coupon (RC)
  // Flank fit per side; notches 1..4 on the stubs' bottom face. The design pair (at Fits.railKey) is the real joint: its
  // socket stub ends in a whole band support COUPON_ROD past the seam, its tongue stub carries a dummy groove.
  // [kept] RC's four variants (0 / -0.05 / -0.10 / ribbed 0); a railKey outside them takes the design slot (-0.05).
  const variants = [{ fit: 0, ribs: false }, { fit: -0.05, ribs: false }, { fit: -0.10, ribs: false }, { fit: 0, ribs: true }];
  if (!variants.some((v) => !v.ribs && Math.abs(v.fit - FIT) < 1e-9)) variants[1] = { fit: FIT, ribs: false };
  const COUPON = { STUB: 25.0, DESIGN_KNOB: 40.0, ROD: 45.0, GAP: 8.0, NOTCH: { w: 1.0, d: 0.8, pitch: 2.5 }, variants };
  // [kept] The design socket stub's rod stays 45 past the seam at every pitch (it qualifies the joint, the nut pockets
  // and the SPAX recess; the seam-to-rod distance is the rail's own business). Its notches at 13 / 15.5 stay in the web:
  // the support starts at 45 - HW (>= 20 up to Ø26).

  return {
    D: band.D, fits, band, options: o, WALL_Y, ROOM_Y, RAIL_D, HW, HH, RIM, END, OVERLAP, GROOVE, FIT, ROOF_CLEAR, RIB,
    LEAD_IN, COVE_R, SEC, SUPPORT_VOLUME, kmax, pieces, layouts, allLayouts, COUPON,
    STATION_DX: 0,                               // a test hook (RC station_dx): the supports moved along the rail, webs not
  };
}

/** RC notch_xs(). */
const notchXs = (start: number, count: number, direction = 1, pitch = 2.5) =>
  Array.from({ length: count }, (_, k) => start + direction * k * pitch);

/** RC coupon_specs(): per variant a tongue stub and a socket stub at the seam x = 0. */
export function couponSpecs(p: RailParams) {
  const C = p.COUPON;
  return C.variants.map((v, i) => {
    const tag = `${v.fit >= 0 ? '+' : '-'}${Math.abs(v.fit).toFixed(2)}${v.ribs ? '-ribs' : ''}`;
    const design = Math.abs(v.fit - p.FIT) < 1e-9 && !v.ribs;
    const k0 = -(design ? C.DESIGN_KNOB : C.STUB);
    const knob: PieceSpec = { code: `tongue${tag}`, rods: [], x0: k0, x1: 0, left: 'stub', right: 'knob', ribs: v.ribs,
      grooves: design ? [k0 / 2] : [], notches: notchXs(k0 + 3, i + 1, 1, C.NOTCH.pitch) };
    const socket: PieceSpec = design
      ? { code: `socket${tag}`, rods: [C.ROD], x0: 0, x1: C.ROD + p.END, left: 'socket', right: 'end', grooves: [],
        notches: notchXs(13.0, i + 1, 1, C.NOTCH.pitch) }
      : { code: `socket${tag}`, rods: [], x0: 0, x1: C.STUB, left: 'socket', right: 'stub', grooves: [],
        notches: notchXs(C.STUB - 3, i + 1, -1, C.NOTCH.pitch) };
    return { fit: v.fit, ribs: v.ribs, tag, notches: i + 1, design, knob, socket };
  });
}

/** The rods where a rail rule switches: none depends on D alone (the band's bolt rule is the band family's), so the
 *  sweep's own rods and pitches carry the rail's limits. */
export const railBreakpoints = (): number[] => [];

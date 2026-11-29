// Rail C (scripts/rail_clamp.py): the rail pieces of one row for N rods and the key coupon. Parts, print
// poses, parity files, the D x N x pitch sweep and its mating checks.
import { makeCompound, measureShapeVolumeProperties } from 'replicad';
import type { Shape3D } from 'replicad';
import type { Family, Mating, PartSpec, SweepMode, SweepVariant } from '../../lib/family.ts';
import { mate } from '../../lib/family.ts';
import { bounds, box, cyl, distance, intervals, moved, polygon, preciseVolume, ray, solidsOf, volume, volumeArea } from '../../lib/geom.ts';
import type { V2 } from '../../lib/geom.ts';
import { boltReach, nutPocket } from '../../lib/mating.ts';
import { FITS } from '../../lib/fits.ts';
import { buildFront as buildBandFront } from '../band/parts.ts';
import { buildFront as buildHookFront } from '../hookClamp/parts.ts';
import { hookClampParams } from '../hookClamp/params.ts';
import { HANG, HANG_MOMENT_MAX, RAIL_DEFAULTS, RAIL_OFFERED, groups, printedLength, railBreakpoints, railParams, wallPieces }
  from './params.ts';
import type { PieceSpec, RailOptions, RailParams } from './params.ts';
import { buildKeyCoupon, buildPiece, prepareSupport, station } from './parts.ts';

const MESH = { tolerance: 0.03, angularTolerance: 0.1 };   // RC MESH: LinearDeflection .03, AngularDeflection .1
const ROT = [90, 0, 0] as const;                            // RC PRINT_ROTATION: the wall face on the bed

/** The gates of the rail's mating checks (the hanging-piece bound: params.ts HANG). */
export const RAIL_GATES = {
  ROOF_MIN: 2.5,               // RC rail_clamp_check ROOF_MIN: the socket roof measured on the finished solid
  FRONT_GAP_MIN: 1.0,          // [design choice] fronts on neighbouring rods: two printed sides never touch (print +-0.2
  //                              a side and the rail's own pitch error over a few hundred mm)
} as const;

const pieceCode = (s: PieceSpec) => `rail-${s.code.toLowerCase()}`;
/** The negatives' small case: 3 rods split by a 200 mm bed into E1K + S2E (a seam, a dummy groove, two-rod piece). */
const SMALL = { n: 3, maxLen: 200, layouts: [3], extras: false };

/** The band support's volume at D, scaled from FreeCAD's 14629.3 at 22 by width x depth (the guards' estimate). */
const supportVolume = (p: RailParams) => p.SUPPORT_VOLUME;

function isDefault(p: RailParams) {
  const o = p.options;
  return p.D === 22 && o.n === RAIL_DEFAULTS.n && o.pitch === RAIL_DEFAULTS.pitch && o.maxLen === RAIL_DEFAULTS.maxLen
    && JSON.stringify(p.fits) === JSON.stringify(FITS);
}

/** The distinct pieces of the layouts (first occurrence of each code) and the coupon. */
function railParts(p: RailParams): PartSpec<RailParams>[] {
  const seen = new Map<string, PieceSpec>();
  for (const l of p.layouts) for (const s of l.pieces) if (!seen.has(s.code)) seen.set(s.code, s);
  // the sweep builds one piece a job (options.only); a build builds them all
  if (p.options.only) for (const c of [...seen.keys()]) if (!p.options.only.includes(c)) seen.delete(c);
  const fc = isDefault(p);
  const pieces = [...seen.values()].map((s): PartSpec<RailParams> => {
    const webs = s.x1 - s.x0 - s.rods.length * 2 * (p.HW - p.OVERLAP);
    const estimate = s.rods.length * supportVolume(p) + Math.max(0, webs) * 84;
    return { code: pieceCode(s), label: `Rail piece ${s.code} (${s.rods.length} rods)`, build: (q) => buildPiece(q, s),
      printRotation: ROT, mesh: MESH, volumeRange: () => [0.7 * estimate, 1.3 * estimate], parity: 'prismatic',
      ...(fc ? { freecad: { step: `cad/rail-clamp/${pieceCode(s)}.step`, stl: `print/rail-clamp/${pieceCode(s)}.stl`,
        manifest: 'cad/rail-clamp/manifest.json' } } : {}) };
  });
  if (p.options.extras === false) return pieces;
  const coupon: PartSpec<RailParams> = { code: 'rail-key-coupon', label: 'Key coupon (4 fits, 8 pieces)', solids: 8,
    build: buildKeyCoupon, printRotation: ROT, mesh: MESH, parity: 'prismatic',
    volumeRange: (q) => [0.7 * 32040.6 * q.HW / 23, 1.3 * 32040.6 * q.HW / 23],
    ...(fc ? { freecad: { step: 'cad/rail-clamp/rail-key-coupon.step', stl: 'print/rail-clamp/rail-key-coupon.stl',
      manifest: 'cad/rail-clamp/manifest.json' } } : {}) };
  return [...pieces, coupon];
}

/** The station envelope at rod x: the whole band support's box. */
const stationBox = (p: RailParams, x: number) => box([2 * p.HW, p.RAIL_D + 2, 2 * p.HH], [x - p.HW, p.WALL_Y - 1, -p.HH]);

/** Room-face depth probe at x: how far below a line 1 mm over the web's room face the material starts (1 = flat web,
 *  1 + groove at the bottom of a V, < 1 where a cove rises). `shape`: the piece's room-face strip (roomStrip). */
const roomProbe = (p: RailParams, shape: Shape3D, x: number) =>
  ray(shape, [x, p.WALL_Y + p.SEC.web_d + 1, 0], [0, -1, 0], 3);

/** The piece's thin strip around the web's room face at z = 0 (the probes' only material): each ray is then a boolean
 *  with a few faces instead of a whole piece. */
function roomStrip(p: RailParams, shape: Shape3D, x: PieceSpec): Shape3D {
  const yr = p.WALL_Y + p.SEC.web_d;          // the spec's extent (a bounding box of a whole piece costs seconds)
  return shape.clone().intersect(box([x.x1 - x.x0 + 12, 3.5, 1], [x.x0 - 1, yr - 2, -0.5]));
}

/** Volume (adaptive), area and centre of mass: RC station_identical's fingerprint. */
function fingerprint(shape: Shape3D) {
  const props = measureShapeVolumeProperties(shape);
  const out = { volume: preciseVolume(shape, 1e-6), area: volumeArea(shape).area, com: props.centerOfMass };
  props.delete();
  return out;
}

/** The hanging piece's moment about its seam (volume x lever, mm³·mm). */
function hangMoment(shape: Shape3D, seam: number): number {
  const props = measureShapeVolumeProperties(shape);
  const m = props.volume * (props.centerOfMass[0] - seam);
  props.delete();
  return m;
}

/** The design half-width of the tongue at dx past the seam (its flank line, RC tongue_outline). */
const tongueHalf = (p: RailParams, dx: number) => p.SEC.neck + (p.SEC.tip - p.SEC.neck) * dx / p.SEC.length;
/** The flank's normal component along z (gap along z x this = the normal gap). */
const flankCos = (p: RailParams) => p.SEC.length / Math.hypot(p.SEC.length, p.SEC.tip - p.SEC.neck);
const JOINT_XS = [0.05, 0.5, 2.5, 4.0];   // probe stations along the flanks, past the seam (inside the tip chamfer)
/** Where the tongue's section is measured: the neck just past the seam, every half mm, then through the tip's corner
 *  chamfers and its 0.2 lead-in to 0.05 short of the tip face (the last mm was once unprobed). */
const SECTION_XS = [0.05, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.25, 4.5, 4.7, 4.85, 4.95];

/** The tongue's plan past the seam s (x-z), from RC's numbers: neck n at the seam, tip w at s + L, the tip's two
 *  corners chamfered by tip_chamfer along the outline (RC tongue()). Convex; counter-clockwise from the lower neck. */
function tonguePlan(p: RailParams, s: number): V2[] {
  const { neck: n, tip: w, length: L, tip_chamfer: ch } = p.SEC;
  const k = Math.hypot(L, w - n);
  return [[s, -n], [s + L - ch * L / k, -(w - ch * (w - n) / k)], [s + L, -(w - ch)], [s + L, w - ch],
    [s + L - ch * L / k, w - ch * (w - n) / k], [s, n]];
}
/** The plan's half-width at s + dx (the flank line, then the corner chamfer to the tip face). */
function planHalf(p: RailParams, dx: number): number {
  const q = tonguePlan(p, 0);
  return dx <= q[1][0] ? tongueHalf(p, dx) : -(q[1][1] + (q[2][1] - q[1][1]) * (dx - q[1][0]) / (q[2][0] - q[1][0]));
}
/** The design thickness at (s + dx, z): key_d - roof_clear on the wall face, less the 45-deg lead-in on the top edges
 *  past the seam (flanks, corner chamfers, tip): t - max(0, LEAD_IN - distance to the nearest of those edges). */
function sectionAt(p: RailParams, dx: number, z: number): number {
  const q = tonguePlan(p, 0), t = p.SEC.key_d - p.ROOF_CLEAR;
  let worst = 0;
  for (let i = 0; i < q.length - 1; i++) {        // every edge but the seam line (x = s, inside the web)
    const [a, b] = [q[i], q[i + 1]], ex = b[0] - a[0], ez = b[1] - a[1], len = Math.hypot(ex, ez);
    const d = (ex * (z - a[1]) - ez * (dx - a[0])) / len;   // inward distance (counter-clockwise plan)
    worst = Math.max(worst, p.LEAD_IN - d);
  }
  return t - worst;
}
/** The plan moved inward by c (a convex polygon: each edge line shifted, consecutive lines intersected); the seam edge
 *  stays (the region starts at the seam). */
function insetPlan(q: V2[], c: number): V2[] {
  const lines = q.map((a, i) => {
    const b = q[(i + 1) % q.length], ex = b[0] - a[0], ez = b[1] - a[1], len = Math.hypot(ex, ez);
    const nx = -ez / len, nz = ex / len, o = i === q.length - 1 ? 0 : c;   // inward normal; the seam edge is last
    return { p: [a[0] + nx * o, a[1] + nz * o] as V2, d: [ex, ez] as V2 };
  });
  return lines.map((l, i) => {
    const m = lines[(i + lines.length - 1) % lines.length];
    const den = m.d[0] * l.d[1] - m.d[1] * l.d[0];
    const u = ((l.p[0] - m.p[0]) * l.d[1] - (l.p[1] - m.p[1]) * l.d[0]) / den;
    return [m.p[0] + u * m.d[0], m.p[1] + u * m.d[1]] as V2;
  });
}

/** One mating row over many measured items: passes when every item passes; the value and the detail are the worst's. */
function worstOf(name: string, items: { ok: boolean; value: number; where: string }[], limit: string, empty = 'none built'): Mating {
  if (!items.length) return mate(name, 0, true, limit, empty);
  const bad = items.filter((x) => !x.ok);
  const w = bad[0] ?? items.reduce((a, b) => (Math.abs(b.value) < Math.abs(a.value) ? b : a));
  return mate(name, w.value, !bad.length, limit, `${items.length} measured; ${bad.length ? 'fails at' : 'worst'} ${w.where}`);
}

/** The band support's station-region fingerprint and its region box at rod x (cached per parameter set). */
const regionAt = (p: RailParams, x: number, dz = 0) => box([2 * (p.HW - p.OVERLAP), p.RAIL_D + 0.01, 2 * p.HH + 0.02],
  [x - p.HW + p.OVERLAP, p.WALL_Y, -p.HH - 0.01 + dz]);
const supportPrints = new WeakMap<object, ReturnType<typeof fingerprint>>();
function supportPrint(p: RailParams) {
  let f = supportPrints.get(p.band);
  if (!f) { const c = station(p).clone().intersect(regionAt(p, 0)); f = fingerprint(c); c.delete(); supportPrints.set(p.band, f); }
  return f;
}

/** Every station of a built shape (rods `xs`, at height dz): cropped in one boolean, each crop compared with the band
 *  support (RC station_identical's fingerprint: adaptive volume, area, centre of mass) and its two nut pockets measured
 *  (the grip, the roof) with the band bolt's reach through them at +-0.65 (the band front's bearing, M4 x L). */
function checkStations(p: RailParams, shape: Shape3D, xs: number[], label: string, dz = 0) {
  const prints: { ok: boolean; value: number; where: string }[] = [], nuts: typeof prints = [], reach: typeof prints = [];
  if (!xs.length) return { prints, nuts, reach };
  const ref = supportPrint(p);
  const crops = shape.clone().intersect(makeCompound(xs.map((x) => regionAt(p, x, dz))) as unknown as Shape3D);
  // each crop solid's fingerprint once; a station owns the solids whose centre of mass lies in its region
  const solids = solidsOf(crops).map((q) => ({ q, f: fingerprint(q) }));
  xs.forEach((x, i) => {
    const where = `${label} rod ${i + 1} (x ${x})`;
    const own = solids.filter((o) => Math.abs(o.f.com[0] - x) < p.HW - p.OVERLAP);
    if (own.length !== 1) { prints.push({ ok: false, value: own.length, where: `${where}: ${own.length} solids in the station` }); return; }
    const f = own[0].f;
    const dCom = Math.hypot(f.com[0] - x - ref.com[0], f.com[1] - ref.com[1], f.com[2] - dz - ref.com[2]);
    const dv = f.volume - ref.volume, da = f.area - ref.area;
    prints.push({ ok: Math.abs(dv) < 1e-3 && Math.abs(da) < 1e-3 && dCom < 1e-5, value: dv,
      where: `${where}: volume ${dv.toExponential(1)}, area ${da.toExponential(1)}, centre of mass ${dCom.toExponential(1)}` });
    for (const sg of [-1, 1]) {
      const bx = x + sg * p.band.BOLT_X;
      const n = nutPocketAt(own[0].q, bx, p.WALL_Y, p.fits.nutGrip, dz);
      nuts.push({ ok: n.ok && Math.abs(n.roof - p.band.ROOF_Y) < 1e-6, value: n.grip,
        where: `${where} nut x ${sg > 0 ? '+' : '-'}: grip ${n.grip.toFixed(4)}, roof Y ${(n.roof - p.WALL_Y).toFixed(4)}` });
      for (const m of boltReach('r', p.WALL_Y, p.band.BOLT_BEARING, n.roof, p.band.BOLT_L, { band: { tipOffWallMin: 5 } })) {
        reach.push({ ok: m.ok, value: m.value, where: `${where} nut x ${sg > 0 ? '+' : '-'}: ${m.name.slice(3)} ${m.value}` });
      }
    }
  });
  crops.delete();
  return { prints, nuts, reach };
}

/** nutPocket() of src/lib/mating.ts at height dz (the coupon plate's rows). */
function nutPocketAt(shape: Shape3D, x: number, mouthY: number, grip: number, dz: number) {
  const s = dz ? moved(shape, [0, 0, -dz]) : shape;
  const n = nutPocket('n', s, x, mouthY, grip);
  if (dz) s.delete();
  return { roof: n.roof, grip: n.mating[0].value, ok: n.mating[0].ok };
}

/** The socket of a built socket piece (seam x0): flank half-widths, the roof on the finished solid (groove included),
 *  the void's far end clear of the piece's first band support. All measured on the solid. */
function checkSocket(p: RailParams, sh: Shape3D, x: PieceSpec) {
  const crop = sh.clone().intersect(box([10, p.RAIL_D + 4, 16], [x.x0 - 1, p.WALL_Y - 2, -8]));
  const { neck: n, tip: w, length: L } = p.SEC;
  const y = p.WALL_Y + 1.2;
  const flanks = JOINT_XS.map((dx) => {
    const hw = ray(crop, [x.x0 + dx, y, 0], [0, 0, 1], 10), lw = ray(crop, [x.x0 + dx, y, 0], [0, 0, -1], 10);
    return { dx, gap: (hw - tongueHalf(p, dx)) * flankCos(p), gapL: (lw - tongueHalf(p, dx)) * flankCos(p) };
  });
  const y0 = p.WALL_Y + p.SEC.key_d - 0.01, y1 = p.ROOM_Y + 1;
  const roofs: { th: number; at: string }[] = [];
  for (const dx of [0.05, 1, 2, 3, 4, 5]) {
    const half = n + (w - n) * Math.min(dx, L) / L + p.fits.railKey - 0.1;
    for (const z of [-half, -half / 2, 0, half / 2, half]) {
      const hit = intervals(crop, [x.x0 + dx, y0, z], [x.x0 + dx, y1, z])[0];
      roofs.push({ th: hit && Math.abs(hit[0] - 0.01) < 1e-4 ? hit[1] - hit[0] : 0, at: `seam + ${dx}, z ${z.toFixed(2)}` });
    }
  }
  crop.delete();
  // the void's far end: rays along +x from inside it, through the mouth's lead-in and at mid-depth, centre and flanks
  const tips = [p.WALL_Y + 0.1, p.WALL_Y + 1.2].flatMap((yy) => [0, w - 0.4, -(w - 0.4)].map((z) =>
    x.x0 + 1 + ray(sh, [x.x0 + 1, yy, z], [1, 0, 0], 30)));
  return { flanks, roofs, tip: Math.max(...tips), side: x.rods[0] - p.HW };
}

/** The tongue of a built knob piece (seam x1): flank half-widths, its top under the roof, its tip clear of the next
 *  piece's first band support (half a pitch on), its root inside its own web. */
function checkTongue(p: RailParams, sh: Shape3D, x: PieceSpec) {
  const crop = sh.clone().intersect(box([14, p.RAIL_D + 4, 16], [x.x1 - 4, p.WALL_Y - 2, -8]));
  const y = p.WALL_Y + 1.2;
  const flanks = JOINT_XS.map((dx) => {
    const up = intervals(crop, [x.x1 + dx, y, 0], [x.x1 + dx, y, 10])[0]?.[1] ?? 0;
    const down = intervals(crop, [x.x1 + dx, y, 0], [x.x1 + dx, y, -10])[0]?.[1] ?? 0;
    return { dx, dev: Math.max(Math.abs(up - tongueHalf(p, dx)), Math.abs(down - tongueHalf(p, dx))) };
  });
  const top = p.WALL_Y + 5 - ray(crop, [x.x1 + 2.5, p.WALL_Y + 5, 0], [0, -1, 0], 6);
  const tip = x.x1 + 20 - ray(crop, [x.x1 + 20, p.WALL_Y + 1, 0], [-1, 0, 0], 30);
  // The section RC's neck check is computed on (and the hanging bound scaled from): on the wall face, key_d - roof_clear
  // thick, at the neck and along the whole tongue to its tip, across its plan; where the 0.2 lead-in runs off the top
  // edges (the tip, its corner chamfers) the design thickness is that chamfer's (sectionAt). Rays up through it.
  const section = SECTION_XS.flatMap((dx) => {
    const zz = planHalf(p, dx) - 0.45;
    return [-zz, -zz / 2, 0, zz / 2, zz].map((z) => {
      const want = sectionAt(p, dx, z);
      const hits = intervals(crop, [x.x1 + dx, p.WALL_Y - 1, z], [x.x1 + dx, p.WALL_Y + 4, z]);
      const bottom = hits.length === 1 ? hits[0][0] - 1 : NaN, th = hits.length === 1 ? hits[0][1] - hits[0][0] : 0;
      return { ok: Math.abs(bottom) < 1e-6 && Math.abs(th - want) < 1e-6, value: th,
        where: `seam + ${dx}, z ${z.toFixed(2)}: ${th.toFixed(4)} thick (design ${want.toFixed(4)}), bottom `
          + `${Number.isNaN(bottom) ? 'gone' : bottom.toFixed(4)} off the wall face` };
    });
  });
  // Between the rays: the material the tongue must have, everywhere past the seam, from its plan and RC's numbers
  // (independent of the builder): the plan on the wall face up to the lead-in's foot, and the plan moved in by the
  // lead-in up to the full thickness. Any of it missing (a pocket, a shaved strip) is a deficit.
  const t = p.SEC.key_d - p.ROOF_CLEAR, plan = tonguePlan(p, x.x1).map(([u, v]) => [u, v] as V2);
  const seamIn = (q: V2[]) => q.map(([u, v]) => [Math.max(u, x.x1 + 0.02), v] as V2);
  const need = polygon(seamIn(plan), [0, p.WALL_Y + t - p.LEAD_IN, 0], [1, 0, 0], [0, 0, 1], t - p.LEAD_IN)
    .fuse(polygon(seamIn(insetPlan(plan, p.LEAD_IN)), [0, p.WALL_Y + t, 0], [1, 0, 0], [0, 0, 1], t));
  const missing = need.cut(crop), deficit = volume(missing);
  missing.delete(); need.delete(); crop.delete();
  return { flanks, top, tip, section, deficit, next: x.x1 + p.options.pitch / 2 - p.HW,
    root: (x.x1 - 1) - (x.rods[x.rods.length - 1] + p.HW) };
}

function railMating(p: RailParams, s: Record<string, Shape3D>): Mating[] {
  const out: Mating[] = [];
  const specs = new Map<string, PieceSpec>();
  for (const l of p.layouts) for (const x of l.pieces) if (!specs.has(x.code)) specs.set(x.code, x);
  // the pieces this job built (the sweep builds them one a job; a build builds them all)
  const built = [...specs.values()].filter((x) => s[pieceCode(x)]);
  const L = (x: PieceSpec) => s[pieceCode(x)];
  // ------------------------------------------------------------ every built piece: length, grooves, stations
  const lengths = built.map((x) => {
    const sh = L(x), far = x.x1 + 20;
    // two rays along x at z 0: the left end above the socket's roof, the right end at mid-tongue height (OCCT's optimal
    // bounding box of a whole piece costs seconds)
    const left = x.x0 - 10 + ray(sh, [x.x0 - 10, p.WALL_Y + p.SEC.key_d + 1.4, 0], [1, 0, 0], 40);
    const right = far - ray(sh, [far, p.WALL_Y + 1, 0], [-1, 0, 0], 40);
    const len = right - left;
    return { ok: len <= p.options.maxLen + 1e-6 && Math.abs(len - printedLength(x)) < 1e-6, value: len,
      where: `${x.code}: ${len.toFixed(3)} (spec ${printedLength(x)})` };
  });
  out.push(worstOf('pieces: printed length within the bed', lengths, `<= ${p.options.maxLen}, = the spec (measured)`));
  const grooves: { ok: boolean; value: number; where: string }[] = [], flats: typeof grooves = [];
  for (const x of built) {
    const st = roomStrip(p, L(x), x);
    // every mid-gap between the piece's rods (from its rods, not its groove list) and half a V at each seam end
    const gapsIn = x.rods.slice(1).map((b, i) => (x.rods[i] + b) / 2);
    for (const g of gapsIn) {
      const d = roomProbe(p, st, g) - 1;
      grooves.push({ ok: Math.abs(d - p.GROOVE) < 1e-6, value: d, where: `${x.code} gap x ${g}` });
    }
    for (const [xe, k, sg] of [[x.x0, x.left, 1], [x.x1, x.right, -1]] as [number, string, number][]) {
      if (k !== 'socket' && k !== 'knob') continue;
      const d = roomProbe(p, st, xe + sg * 0.02) - 1;
      grooves.push({ ok: Math.abs(d - (p.GROOVE - 0.02)) < 1e-6, value: d, where: `${x.code} seam x ${xe}` });
      flats.push({ ok: Math.abs(roomProbe(p, st, xe + sg * (p.GROOVE + 0.05)) - 1) < 1e-6, value: 0, where: `${x.code} seam x ${xe}` });
    }
    for (const g of gapsIn) for (const sg of [-1, 1]) {
      const v = roomProbe(p, st, g + sg * (p.GROOVE + 0.05)) - 1;
      flats.push({ ok: Math.abs(v) < 1e-6, value: v, where: `${x.code} gap x ${g}` });
    }
    st.delete();
  }
  out.push(worstOf('pieces: a V-groove in every gap', grooves, `${p.GROOVE} deep at every mid-gap, ${(p.GROOVE - 0.02).toFixed(2)} 0.02 off a seam face`));
  out.push(worstOf('grooves: on the flat web, clear of the coves', flats, '0 (the room face flat beside every V)'));
  const st = { prints: [] as { ok: boolean; value: number; where: string }[], nuts: [] as { ok: boolean; value: number; where: string }[],
    reach: [] as { ok: boolean; value: number; where: string }[] };
  for (const x of built) {
    const r = checkStations(p, L(x), x.rods, x.code);
    st.prints.push(...r.prints); st.nuts.push(...r.nuts); st.reach.push(...r.reach);
  }
  // ------------------------------------------------------------ every built socket and tongue
  const roofs: { ok: boolean; value: number; where: string }[] = [], fits: typeof roofs = [], clear: typeof roofs = [];
  const tongues: typeof roofs = [], sections: typeof roofs = [], material: typeof roofs = [];
  for (const x of built.filter((q) => q.left === 'socket')) {
    const c = checkSocket(p, L(x), x);
    for (const r of c.roofs) roofs.push({ ok: r.th >= RAIL_GATES.ROOF_MIN - 1e-6, value: r.th, where: `${x.code} ${r.at}` });
    for (const f of c.flanks) for (const g of [f.gap, f.gapL]) {
      fits.push({ ok: Math.abs(g - p.fits.railKey) < 1e-5, value: g, where: `${x.code} seam + ${f.dx}` });
    }
    clear.push({ ok: c.tip < c.side - 1e-6, value: c.side - c.tip, where: `${x.code}: socket end x ${c.tip.toFixed(3)}, support side ${c.side}` });
  }
  for (const x of built.filter((q) => q.right === 'knob')) {
    const c = checkTongue(p, L(x), x);
    for (const f of c.flanks) tongues.push({ ok: f.dev < 1e-5, value: f.dev, where: `${x.code} seam + ${f.dx}` });
    const roofGap = p.WALL_Y + p.SEC.key_d - c.top;
    tongues.push({ ok: Math.abs(roofGap - p.ROOF_CLEAR) < 1e-6, value: roofGap, where: `${x.code}: top ${roofGap.toFixed(4)} under the roof` });
    clear.push({ ok: c.tip < c.next - 1e-6 && c.root > 1e-6, value: Math.min(c.next - c.tip, c.root),
      where: `${x.code}: tongue tip x ${c.tip.toFixed(3)}, next support side ${c.next}, root ${c.root.toFixed(3)}` });
    for (const q of c.section) sections.push({ ...q, where: `${x.code} ${q.where}` });
    material.push({ ok: c.deficit < 1e-6, value: c.deficit, where: `${x.code}: ${c.deficit.toExponential(2)} mm³ missing` });
  }
  out.push(worstOf('joint: socket roof >= 2.5', roofs, `>= ${RAIL_GATES.ROOF_MIN} over every socket (RC ROOF_MIN)`, 'no socket built'));
  out.push(worstOf('joint: flank gap = Fits.railKey', fits, `= ${p.fits.railKey} normal to the flank, every socket against the tongue's flank`,
    'no socket built'));
  out.push(worstOf('joint: tongue on its flanks, 0.15 under the roof', tongues, `the flank line; ${p.ROOF_CLEAR} under the ${p.SEC.key_d} roof`,
    'no tongue built'));
  out.push(worstOf('joint: tongue section = RC\'s neck (the hanging bound\'s)', sections,
    `${(p.SEC.key_d - p.ROOF_CLEAR).toFixed(2)} thick on the wall face, the neck to the tip (the tip's lead-in as designed; `
    + `${SECTION_XS.length} x 5 rays)`, 'no tongue built'));
  out.push(worstOf('joint: tongue material between the probes', material,
    '0 mm³ missing from the plan x the section past the seam (the lead-in excluded)', 'no tongue built'));
  out.push(worstOf('joint: socket and tongue clear of the band supports', clear, '> 0 (the socket, the tongue and its root inside the web)',
    'no joint built'));
  // The hanging piece: each socket piece's moment about its seam against RC's checked rail-s3e.
  const hang = built.filter((q) => q.left === 'socket').map((x) => {
    const r = hangMoment(L(x), x.x0) / HANG.MOMENT_DESIGN;
    return { ok: r * HANG.MOMENT_DESIGN <= HANG_MOMENT_MAX + 1e-6, value: r * HANG.SIGMA_DESIGN, where: `${x.code}: ${r.toFixed(3)} x rail-s3e's moment` };
  });
  out.push(worstOf('hang: tongue neck stress (scaled from RC)', hang.length ? [hang.reduce((a, b) => (b.value > a.value ? b : a))] : [],
    `<= ${HANG.SIGMA_MAX} MPa at 3 x weight`, 'no hanging piece built'));
  // ------------------------------------------------------------ the key coupon
  if (s['rail-key-coupon']) {
    const coupon = s['rail-key-coupon'];
    const C = p.COUPON, reach = p.SEC.length + p.SEC.tip_clear;
    let z = 0;
    const gaps: number[] = [], wants: number[] = [];
    for (const v of C.variants) {
      const design = !v.ribs && Math.abs(v.fit - p.FIT) < 1e-9;
      const hz = design ? p.HH : p.SEC.web_h / 2;
      z += hz;
      // the pair as printed: knob at x 0, socket moved by reach + gap; assembled the socket sits at the seam x 0
      const tz = intervals(coupon, [2.5, p.WALL_Y + 1.2, z], [2.5, p.WALL_Y + 1.2, z + 10])[0]?.[1] ?? 0;
      const sz = ray(coupon, [reach + C.GAP + 2.5, p.WALL_Y + 1.2, z], [0, 0, 1], 10);
      if (!v.ribs) { gaps.push((sz - tz) * flankCos(p)); wants.push(v.fit); }
      // the design pair's socket stub ends in a whole band support: its station checked as the rail's
      if (design) {
        const r = checkStations(p, coupon, [C.ROD + reach + C.GAP], 'key coupon', z);
        st.prints.push(...r.prints); st.nuts.push(...r.nuts); st.reach.push(...r.reach);
      }
      z += hz + C.GAP;
    }
    out.push(mate('key coupon: flank gap of every plain pair = its fit', Math.max(...gaps.map((g, i) => Math.abs(g - wants[i]))),
      gaps.every((g, i) => Math.abs(g - wants[i]) < 1e-5), `= ${wants.join(' / ')}`, gaps.map((g) => g.toFixed(4)).join(', ')));
  }
  out.push(worstOf('stations: the band support, whole', st.prints,
    'volume < 0.001 mm³, area < 0.001 mm², centre of mass < 1e-5 mm off the band support in |x - rod| <= HW - 2, every station',
    'no station built'));
  out.push(worstOf('stations: nut grip = Fits.nutGrip, roof at Y 9.1', st.nuts, `grip ${p.fits.nutGrip}, the band support's roof, every pocket`,
    'no station built'));
  out.push(worstOf(`stations: the band's M4 x ${p.band.BOLT_L} through every nut at +-0.65`, st.reach,
    'the whole nut engaged nominally and at -0.65, tip clear of the wall at +0.65 (W gates)', 'no station built'));
  // ------------------------------------------------------------ the layouts and the neighbours (once a case)
  if (p.options.global !== false) {
    // Every rod count 1 .. 10 from its specs: a split exists, every piece fits, the pieces tile the row, every gap is a
    // dummy groove or a seam (the built pieces above are measured).
    const tiled = p.allLayouts.map((l) => {
      if (!l.pieces) return { ok: false, value: Infinity, where: `n=${l.n}: ${l.error}` };
      const rods = l.pieces.flatMap((x) => x.rods), gaps = rods.slice(1).map((b, i) => (rods[i] + b) / 2);
      const seams = l.pieces.slice(1).map((x) => x.x0), dummies = l.pieces.flatMap((x) => x.grooves);
      const contiguous = l.pieces.slice(1).every((x, i) => Math.abs(x.x0 - l.pieces[i].x1) < 1e-9);
      const covered = gaps.every((g) => [...seams, ...dummies].some((q) => Math.abs(q - g) < 1e-9))
        && seams.length + dummies.length === gaps.length;
      const long = Math.max(...l.pieces.map(printedLength));
      return { ok: long <= p.options.maxLen + 1e-9 && contiguous && covered && rods.length === l.n
        && rods.every((x, i) => Math.abs(x - i * p.options.pitch) < 1e-9), value: long,
      where: `n=${l.n}: ${l.pieces.map((x) => x.code).join('+')}` };
    });
    out.push(worstOf('layouts 1..10: split within the bed, every gap a groove or a seam (specs)', tiled, `<= ${p.options.maxLen}`));
    const fronts: [string, Shape3D][] = [['band front', buildBandFront(p.band)], ['hook-clamp front', buildHookFront(hookClampParams(p.D, p.fits))]];
    for (const [name, f] of fronts) {
      const next = moved(f, [p.options.pitch, 0, 0]);
      const gap = distance(f, next);
      out.push(mate(`pitch: ${name}s on neighbouring rods clear`, gap, gap >= RAIL_GATES.FRONT_GAP_MIN - 1e-6,
        `>= ${RAIL_GATES.FRONT_GAP_MIN}`));
      f.delete(); next.delete();
    }
  }
  return out;
}

/** The sweep jobs of one case (a rod, a pitch, a bed, the layouts built): one job a distinct piece (its own checks),
 *  one for the once-a-case checks (every N's split from the specs, the fronts), one for the coupon. A
 *  case without a split is one job that fails at its parameters (the explore sweep's limit). */
function caseVariants(rod: number, pitch: number, o: { maxLen?: number; layouts: number[] | 'worst'; extras?: boolean;
  offered?: boolean }): SweepVariant[] {
  const label = `Ø${rod} pitch ${pitch}${o.maxLen ? ` len ${o.maxLen}` : ''}`;
  const base = { pitch, layouts: o.layouts, ...(o.maxLen ? { maxLen: o.maxLen } : {}) };
  const v = (tag: string, extra: Partial<RailOptions>): SweepVariant => ({ label: `${label} ${tag}`, offered: o.offered ?? true,
    rods: [rod], options: { ...base, extras: false, global: false, ...extra } });
  let codes: string[];
  try {
    const q = railParams(rod, {}, base);
    codes = [...new Set(q.layouts.flatMap((l) => l.pieces.map((x) => x.code)))];
  } catch {
    return [v('(no split)', { global: true })];
  }
  return [...codes.map((c) => v(c, { only: [c] })), v('specs + fronts', { only: [], global: true }),
    ...(o.extras ? [v('coupon', { only: [], extras: true })] : [])];
}

/** The sweep. Default: the worst cases of the offered ranges, each building worstLayouts(): the default Ø22 at pitch 90
 *  (with the coupon), the largest station at the smallest pitch on the longest bed (the most rods a piece,
 *  the heaviest hanging pieces, the tightest web gap), the smallest at the largest pitch on the shortest bed (the
 *  longest webs, one-rod pieces). --full: every rod count at every 10-20 mm of pitch and the bed ends, Ø18 / 22 / 26.
 *  --explore: pitch 50 .. 300 (where the rules stop). */
function railVariants(mode: SweepMode): SweepVariant[] {
  const all = Array.from({ length: 10 }, (_, i) => i + 1);
  const { min, max } = RAIL_OFFERED.pitch, bed = RAIL_OFFERED.maxLen;
  if (mode === 'default') {
    return [...caseVariants(22, 90, { layouts: 'worst', extras: true }),
      ...caseVariants(26, min, { layouts: 'worst', maxLen: bed.max }), ...caseVariants(18, max, { layouts: 'worst', maxLen: bed.min })];
  }
  const rods = [18, 22, 26];
  if (mode === 'full') {
    return rods.flatMap((r) => [
      ...[min, 70, 80, 90, 110, 130, 150, max].flatMap((q) => caseVariants(r, q, { layouts: all, extras: q === 90 })),
      ...caseVariants(r, 90, { layouts: all, maxLen: bed.min }), ...caseVariants(r, 90, { layouts: all, maxLen: bed.max }),
      ...caseVariants(r, min, { layouts: all, maxLen: bed.max }), ...caseVariants(r, max, { layouts: all, maxLen: bed.min })]);
  }
  return rods.flatMap((r) => [50, 52, 54, 56, 58, 60, 62, 64, 66, 195, 250, 290, 295, 296, 300]
    .flatMap((q) => caseVariants(r, q, { layouts: 'worst', offered: q >= min && q <= max })));
}

export const rail: Family<RailParams> = {
  id: 'rail',
  label: 'Rail C (rear clamp rail for N rods)',
  params: railParams as Family<RailParams>['params'],
  rod: (p) => p.D,
  parts: railParts(railParams(22)),
  partsFor: railParts,
  offered: { min: 18, max: 26 },
  sweep: {
    rods: () => [18, 22, 26],   // every variant runs at its own rod (caseVariants)
    prepare: (rod) => prepareSupport(railParams(rod)),
    variants: railVariants,
    negativesPerJob: 1,          // a piece's mating (every station, socket, tongue) costs as much as its build
  },
  breakpoints: railBreakpoints,
  // one piece: a SPAX 5 x 50 + plug under every rod it holds (the band support's; the fronts' M4 are the band family's)
  hardware: (p, code) => {
    const x = p.pieces.find((q) => pieceCode(q) === code);
    return x ? [{ item: 'SPAX pan head 5 x 50, T20 (heads <= Ø10.5, <= 3.4 high)', qty: x.rods.length },
      { item: 'fischer DuoPower 6 x 30 (Ø6 x 50 wall hole)', qty: x.rods.length }] : [];
  },
  notes: (p) => ({ pieces: p.pieces.map((x) => `rail-${x.code.toLowerCase()}`).join(' + '), rods_per_piece_max: p.kmax,
    per_wall: `3 rows: ${p.pieces.length * 3} pieces, ${3 * p.options.n} band fronts, ${6 * p.options.n} x M4 x ${p.band.BOLT_L}`,
    longest_piece_mm: Math.max(...p.pieces.map(printedLength)) }),
  mating: railMating,
  negatives: [
    { label: 'pitch 56 at Ø22: the socket reaches into the next support', rod: 22,
      options: { pitch: 56, maxLen: 100, layouts: [3], extras: false }, mustFail: 'joint: socket and tongue clear of the band supports' },
    { label: 'pitch 46.5 at Ø22: the band fronts 0.5 apart', rod: 22, options: { pitch: 46.5, layouts: [1], extras: false },
      mustFail: 'pitch: band fronts on neighbouring rods clear' },
    { label: 'maxLen 250 with RC\'s K_MAX 3 kept (S3K 275 long)', rod: 22, options: { maxLen: 250, layouts: [10], extras: false },
      mustFail: 'pieces: printed length within the bed',
      params: (p) => { const q = railParams(22, {}, { layouts: [10], extras: false }); return { ...p, layouts: q.layouts }; } },
    { label: 'a dummy groove left out (n = 3, len 200: E1K + S2E)', rod: 22, options: SMALL,
      mustFail: 'pieces: a V-groove in every gap',
      params: (p) => ({ ...p, layouts: p.layouts.map((l) => ({ ...l, pieces: l.pieces.map((x) => (x.code === 'S2E'
        ? { ...x, grooves: [] } : x)) })) }) },
    { label: 'the socket built at 0.00, declared -0.05 (RC key_fit negative)', rod: 22, options: SMALL,
      mustFail: 'joint: flank gap = Fits.railKey', params: (p) => ({ ...p, FIT: 0 }) },
    { label: 'the socket roof shaved to 2.3 mm (RC roof negative)', rod: 22, options: SMALL,
      mustFail: 'joint: socket roof >= 2.5',
      shapes: (s, p) => ({ ...s, 'rail-s2e': s['rail-s2e'].cut(box([14, 5, 12], [p.pieces[1].x0 + 0.5, p.WALL_Y + p.SEC.key_d + 2.3, -6])) }) },
    { label: 'a station shifted 0.1 mm (RC station negative)', rod: 22, options: SMALL,
      mustFail: 'stations: the band support, whole', params: (p) => ({ ...p, STATION_DX: 0.1 }) },
    // Regression cases (kept for good): a nut seat at a station other than the checked one, the roof of a
    // socket other than the first, and the hanging-piece bound with the split by the bed alone.
    { label: 'E1K\'s left nut roof 1 mm toward the wall (2.45 engaged at -0.65)', rod: 22, options: SMALL,
      mustFail: 'stations: the band\'s M4 x 20 through every nut at +-0.65',
      shapes: (s, p) => {
        const x = -p.band.BOLT_X, y = p.band.ROOF_Y;
        return { ...s, 'rail-e1k': s['rail-e1k'].fuse(box([8, 1.1, 8], [x - 4, y - 1, -4]).cut(cyl(2.15, 1.3, [x, y - 1.1, 0]))) };
      } },
    { label: 'the second socket\'s roof thinned to 2.3 (Ø26, pitch 62, 340 bed, N 10 = E3K + S4K + S3E)', rod: 26,
      options: { pitch: 62, maxLen: 340, layouts: [10], extras: false, global: false, only: ['S4K', 'S3E'] },
      mustFail: 'joint: socket roof >= 2.5',   // S4K is the first socket, S3E the second (E3K has none)
      shapes: (s, p) => {
        const q = p.layouts[0].pieces.find((x) => x.code === 'S3E')!;
        return { ...s, 'rail-s3e': s['rail-s3e'].cut(box([3, 5, 6], [q.x0 + 1.5, p.WALL_Y + p.SEC.key_d + 2.3, -3])) };
      } },
    // The tongue thinned from its wall side (the section the hanging bound is scaled from)
    { label: 'S4K\'s whole tongue 0.6 thinner from its wall side (1.85 instead of 2.45)', rod: 26,
      options: { pitch: 62, maxLen: 340, layouts: [10], extras: false, global: false, only: ['S4K'] },
      mustFail: 'joint: tongue section = RC\'s neck (the hanging bound\'s)',
      shapes: (s, p) => {
        const q = p.layouts[0].pieces.find((x) => x.code === 'S4K')!;
        return { ...s, 'rail-s4k': s['rail-s4k'].cut(box([7, 0.7, 20], [q.x1 + 0.1, p.WALL_Y - 0.1, -10])) };
      } },
    { label: 'S4K\'s neck 0.6 thinner over seam + 0.1 .. 2.1 only (the top probe at + 2.5 still sees 2.45)', rod: 26,
      options: { pitch: 62, maxLen: 340, layouts: [10], extras: false, global: false, only: ['S4K'] },
      mustFail: 'joint: tongue section = RC\'s neck (the hanging bound\'s)',
      shapes: (s, p) => {
        const q = p.layouts[0].pieces.find((x) => x.code === 'S4K')!;
        return { ...s, 'rail-s4k': s['rail-s4k'].cut(box([2, 0.6, 12], [q.x1 + 0.1, p.WALL_Y + 1.85, -6])) };
      } },
    // The last 0.9 mm of the tongue shaved 0.6 from its wall side (past the old
    // +4 probes), and a pocket between the section rays (only the material gate sees it)
    { label: 'S4K\'s tongue 0.6 thinner from its wall side over seam + 4.1 .. 5 only (1.85 at + 4.5)', rod: 26,
      options: { pitch: 62, maxLen: 340, layouts: [10], extras: false, global: false, only: ['S4K'] },
      mustFail: 'joint: tongue section = RC\'s neck (the hanging bound\'s)',
      shapes: (s, p) => {
        const q = p.layouts[0].pieces.find((x) => x.code === 'S4K')!;
        return { ...s, 'rail-s4k': s['rail-s4k'].cut(box([1.0, 0.7, 20], [q.x1 + 4.1, p.WALL_Y - 0.1, -10])) };
      } },
    { label: 'S4K\'s tongue with a 0.3 x 0.3 pocket 0.6 deep from its wall side between the section rays', rod: 26,
      options: { pitch: 62, maxLen: 340, layouts: [10], extras: false, global: false, only: ['S4K'] },
      mustFail: 'joint: tongue material between the probes',
      shapes: (s, p) => {
        const q = p.layouts[0].pieces.find((x) => x.code === 'S4K')!;
        return { ...s, 'rail-s4k': s['rail-s4k'].cut(box([0.3, 0.7, 0.3], [q.x1 + 3.1, p.WALL_Y - 0.1, 0.5])) };
      } },
    { label: 'Ø26, pitch 62, 340 bed, N 10 split by the bed alone (5 + 5: S5E hangs at 1.25 x the bound)', rod: 26,
      options: { pitch: 62, maxLen: 340, layouts: [10], extras: false, global: false, only: ['S5E'] },
      mustFail: 'hang: tongue neck stress (scaled from RC)',
      params: (p) => ({ ...p, layouts: [{ n: 10, kmax: 5, pieces: wallPieces(10, p.options.pitch, p.END, groups(10, 5)) }] }) },
  ],
  datums: (p) => ({ WALL_Y: p.WALL_Y, ROOM_Y: p.ROOM_Y, HW: p.HW, HH: p.HH, OVERLAP: p.OVERLAP, GROOVE: p.GROOVE,
    FIT: p.FIT, ROOF_CLEAR: p.ROOF_CLEAR, LEAD_IN: p.LEAD_IN, COVE_R: p.COVE_R, SEC: p.SEC, PITCH: p.options.pitch,
    PIECES: Object.fromEntries(p.pieces.map((x) => [pieceCode(x), x])),
    COUPON: { ...p.COUPON, reach: p.SEC.length + p.SEC.tip_clear },
    // every rod count's split at these options, for parity/layout_rail.py (RC's own wall_pieces)
    ALL_LAYOUTS: p.allLayouts.map((l) => ({ n: l.n, pieces: l.pieces })), MAX_LEN: p.options.maxLen,
    BAND: { WALL_Y: p.WALL_Y, SUP_FRONT: p.band.SUP_FRONT, BOLT_X: p.band.BOLT_X, ROOF: p.band.ROOF_Y,
      WS_FLOOR: p.band.WS_FLOOR, NUT_GRIP: p.fits.nutGrip } }),
};

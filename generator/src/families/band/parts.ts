// scripts/wall_clamp.py build(), the four band parts (M4 only): support, front, cover, cap. Same order of operations,
// same tools, same fits as FreeCAD; every number comes from bandParams(rodDiameter, fits).
import { draw, type Shape3D } from 'replicad';
import { add, box, cyl, filletWhere, fuseAll, mul, polygon, rad, Z } from '../../lib/geom.ts';
import type { V3 } from '../../lib/geom.ts';
import { bandSegments, outlinePrism } from '../../lib/features/outlines.ts';
import { saddleBore, woodGripRibs } from '../../lib/features/rodSeat.ts';
import { nutPocketsM4 } from '../../lib/features/nutPocketM4.ts';
import { m4HouseHoles } from '../../lib/features/boltHoles.ts';
import { fusePlugs, plugPrimitives, plugWebs } from '../../lib/features/coverPlug.ts';
import { capEdge } from '../../lib/features/capEdge.ts';
import type { BandParams } from './params.ts';

/** W.band_outline(): the band prism from y to y + depth. */
const bandOutline = (p: BandParams, y: number, depth: number) =>
  outlinePrism(bandSegments(p.BAND_HALF_W, p.BAND_HALF_H, p.BAND_R), y, depth);

/** The wall support (rear): Y 0 -> 14.5 at 22, back on the wall; captive M4 nuts. */
export function buildSupport(p: BandParams): Shape3D {
  const blank = bandOutline(p, p.WALL_Y, p.SUP_FRONT - p.WALL_Y);
  let body = filletWhere(blank, p.RIM_ROUND, (b) => b.yLen < 0.01 && b.yMin > p.SUP_FRONT - 0.5, 'FrontSoftRim');
  body = body.cut(saddleBore(p));
  body = body.fuse(woodGripRibs(p, p.LONG_RIB_Z).intersect(blank));
  // Wall screw: Ø5.5 through, Ø11.5 recess from the floor at Y 5.25 up into the bore (through the ribs).
  const hole = cyl(p.WS_HOLE_D / 2, p.WS_FLOOR - p.WALL_Y + 1.5, [0, p.WALL_Y - 1, 0]);
  const recess = cyl(p.WS_RECESS_D / 2, p.SUP_FRONT + 0.1 - p.WS_FLOOR, [0, p.WS_FLOOR, 0]);
  body = body.cut(hole).cut(recess);
  return nutPocketsM4(body, [-p.BOLT_X, p.BOLT_X], p.WALL_Y, p.ROOF_Y, p.SUP_FRONT, p.fits.nutGrip);
}

/** The slim front: Y 15.7 -> 36.0 at 22, upright on its bed flat; R1.5 rims except the bed edges. */
export function buildFront(p: BandParams): Shape3D {
  const outline = bandOutline(p, p.FRONT_BACK, p.FRONT_FACE - p.FRONT_BACK);
  const blank = filletWhere(outline, p.RIM_ROUND, (b) => b.yLen < 0.01 && b.zMax > p.bedZ + 0.01, 'SoftRims');
  const [my0, my1] = p.MOUTH_Y;
  const mouth = box([p.MOUTH_W, my1 - my0, 60], [-p.MOUTH_W / 2, my0, -30]);
  const front = blank.cut(saddleBore(p)).cut(mouth);
  return m4HouseHoles(front, [-p.BOLT_X, p.BOLT_X], p.FRONT_BACK - 1, p.FRONT_FACE + 1 - (p.FRONT_BACK - 1),
    p.BOLT_BEARING, p.FRONT_FACE + 0.5 - p.BOLT_BEARING);
}

/** The optional cover: on the front face, two house-shaped plugs with three ribs each, a prising notch. */
export function buildCover(p: BandParams): Shape3D {
  const notch = box([6, 1.1, 1.5], [-3, p.COVER_BACK - 0.1, p.bedZ - 0.5]);
  const cover = bandOutline(p, p.COVER_BACK, p.COVER_T).cut(notch);
  // Fuse one primitive at a time without refining, as the FreeCAD cover (tangent rib/cone seams).
  let out = fusePlugs(cover, plugPrimitives([-p.BOLT_X, p.BOLT_X], p.COVER_BACK - p.COVER_PLUG_L,
    { crush: p.COVER_RIB_CRUSH, leadTipR: 0 }));
  // From a 0.50 grip the webs join the standing-off ribs to the core (none at Andrey's 0.25)
  for (const web of plugWebs([-p.BOLT_X, p.BOLT_X], p.COVER_BACK - p.COVER_PLUG_L, p.COVER_RIB_CRUSH)) out = out.fuse(web);
  return out;
}

/** The optional top cap: turned Ø(D + 5), closed end down, flat mouth on the band top, three crush ribs. */
export function buildCap(p: BandParams): Shape3D {
  const { topZ: top, roofZ: roof, lowZ: low, ribZ0: z0, seatZ } = p.cap;
  const e = capEdge(p.CAP_R, top, p.CUFF_EDGE_R);              // the shared end-face edge (frame A's cuff too)
  const profile = draw([0, low]).lineTo([p.CAP_R, low]).lineTo(e.side).threePointsArcTo(e.end, e.mid)
    .lineTo([e.faceR, top]).lineTo([0, top]).close();
  let cap = profile.sketchOnPlane('XZ').revolve(Z, { origin: [0, 0, 0] }) as Shape3D;
  cap = cap.cut(cyl(p.CAP_BORE_R, roof - low + 1, [0, 0, low - 1], Z));
  const h = p.CAP_MOUTH_HALF;
  cap = cap.cut(box([2 * h, 2 * h, seatZ - low + 1], [-h, -h, low - 1]));   // sits on the band's flat top
  const ribs = p.CAP_RIB_ANGLES.map((angle) => {
    const a = rad(angle);
    const radial: V3 = [Math.cos(a), Math.sin(a), 0], tangent: V3 = [-Math.sin(a), Math.cos(a), 0];
    const centre = mul(radial, p.CAP_RIB_TIP + p.CAP_RIB_R);
    const stem = cyl(p.CAP_RIB_R, roof + 0.1 - z0, [centre[0], centre[1], z0], Z);
    // The "45 deg lead-in" tool exactly as wall_clamp.py places it. Its sketch normal is radial x z = -tangent, so it
    // extrudes from -0.6 to -1.8 along the tangent and misses the R0.4 stem: the FreeCAD cap ribs have no lead-in
    // (ramped volume = stem volume there too). Kept as built: a FreeCAD bug, reported, not fixed (README "Found in the FreeCAD model").
    const lead = polygon([[-0.6, z0 - 0.1], [0.15, z0 - 0.1], [-0.6, z0 + 0.65]], add(centre, mul(tangent, -0.6)),
      radial, Z, 1.2);
    return stem.cut(lead);
  });
  return cap.fuse(fuseAll(ribs));
}

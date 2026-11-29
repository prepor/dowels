// scripts/nut_pocket.py: the captive M4 nut pocket shared by every clamp half that holds a nut (band support, hook
// clamp rear, the rail pieces and the nut-pocket coupon). A 7.2 AF hex shaft with R0.5 corners, three R1.0
// crush ribs with 45 deg ramps that grip a 7.0 AF nut by `grip` a side, the Ø4.3 bolt hole with its 0.8 x 45 deg
// countersink, and the two-layer stepped roof. The bolt axis runs along +y; x = the bolt x, z = 0.
// The grip is the fit setting Fits.nutGrip (one number for every part).
import { NP } from './constants.ts';
import { add, booleanMany, box, coneY, cyl, filletWhere, hexagon, moved, mul, polygon, rad } from '../geom.ts';
import type { V3 } from '../geom.ts';
import type { Shape3D } from 'replicad';

export { NP };

/** Radius of a rib tip from the bolt axis. */
export const ribTip = (grip: number) => NP.NUT_AF / 2 - grip;
/** Radius of a rib's axis from the bolt axis. */
export const ribCentre = (grip: number) => ribTip(grip) + NP.RIB_R;
/** How far a rib tip stands proud of the pocket flat (the ramp rises this much). */
export const ribProud = (grip: number) => NP.POCKET_AF / 2 - ribTip(grip);
/** The rib's width where it meets the pocket flat. */
export function ribWidth(grip: number) {
  const behind = ribCentre(grip) - NP.POCKET_AF / 2;
  return behind > 0 ? 2 * Math.sqrt(NP.RIB_R ** 2 - behind ** 2) : 2 * NP.RIB_R;
}

/** (ramp start, full rib start) along the bolt axis, as NP.rib_span: the full rib from RIB_BELOW under a seated nut,
 *  its ramp below that, never below the mouth. */
export function ribSpan(mouth: number, roof: number, grip: number): [number, number] {
  const full = Math.max(roof - NP.NUT_M - NP.RIB_BELOW, mouth + ribProud(grip));
  return [full - ribProud(grip), full];
}

/** NP.build(): cut the pockets at bolt x in `xs` into `body`. mouth: the nut's entry face (y); roof: its bearing face;
 *  entry: the face the bolt comes in through (y > roof). Same tools and the same three stages as the FreeCAD module
 *  (cut hole + pocket + lead-in, fuse the ramped crush ribs, cut the stepped roof). The tools are built once at x = 0
 *  and moved to each bolt, and each stage is one boolean with all bolts' tools: the same set operations in the same
 *  order (cuts commute), so the same solid, at about half the cost (the fillets and the sequential booleans were most
 *  of a band support's build). */
export function nutPocketsM4(body: Shape3D, xs: number[], mouth: number, roof: number, entry: number, grip: number): Shape3D {
  const centre = ribCentre(grip);
  const [ramp0] = ribSpan(mouth, roof, grip);
  // ---- stage 1: the bolt hole, the hex shaft with its R0.5 corners, the countersink
  const hole = cyl(NP.HOLE_D / 2, entry + 0.5 - (mouth - 1), [0, mouth - 1, 0]);
  const length = roof - (mouth - 1);
  const pocket = filletWhere(hexagon(NP.POCKET_AF, length, [0, mouth - 1, 0]), NP.POCKET_CORNER_R,
    (b) => b.yLen > length - 0.01, 'NutCornerRadius');
  const lead = coneY(NP.HOLE_D / 2, NP.HOLE_D / 2 + NP.BOLT_LEAD + 0.1, NP.BOLT_LEAD + 0.1, [0, entry - NP.BOLT_LEAD, 0]);
  const at = (tools: Shape3D[]) => xs.flatMap((x) => tools.map((t) => moved(t, [x, 0, 0])));
  body = booleanMany('cut', body, at([hole, pocket, lead]));
  // ---- stage 2: the three crush ribs, each a stem with its 45-deg ramp tool taken off below
  const ribs = NP.RIB_ANGLES.map((angle) => {
    const a = rad(angle);
    const radial: V3 = [Math.cos(a), 0, Math.sin(a)], tangent: V3 = [-Math.sin(a), 0, Math.cos(a)];
    const c = mul(radial, centre);
    const stem = cyl(NP.RIB_R, roof + 0.1 - ramp0, [c[0], ramp0, c[2]]);
    // The 45 deg ramp: in the (radial offset from the rib axis, y) plane it runs from the pocket flat at ramp0 to
    // the rib tip at ramp0 + proud; the tool takes the rib away below it.
    const aFlat = NP.POCKET_AF / 2 - centre, aTip = -NP.RIB_R;
    const tool = polygon([[aFlat + 0.1, ramp0 - 0.1], [aTip - 0.1, ramp0 - 0.1], [aTip - 0.1, ramp0 + aFlat - aTip + 0.1]],
      add(c, mul(tangent, -(NP.RIB_R + 0.1))), radial, [0, 1, 0], 2 * NP.RIB_R + 0.2);
    return stem.cut(tool);
  });
  body = booleanMany('fuse', body, at(ribs));
  // ---- stage 3: the two-layer stepped roof (a hole-wide strip across the hex, then a hole-sized square)
  const w = NP.HOLE_D, L = NP.BRIDGE_LAYER;
  const tall = filletWhere(hexagon(NP.POCKET_AF, 3 * L, [0, roof - L, 0]), NP.POCKET_CORNER_R,
    (b) => b.yLen > 3 * L - 0.01, 'BridgeHexCorner');
  const strip = box([NP.POCKET_AF + 1, L, w], [-NP.POCKET_AF / 2 - 0.5, roof, -w / 2]).intersect(tall);
  const square = box([w, L, w], [-w / 2, roof + L, -w / 2]);
  return booleanMany('cut', body, at([strip.fuse(square)]));
}

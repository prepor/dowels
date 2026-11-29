// The ribbed friction plugs of a cover: a house-shaped core 0.2 clear of the front's Ø7.5 head recess, with three
// R0.35 ribs (at 0, 180, 270 deg: both sides and under) that crush `crush` into the recess wall, each starting with a
// short conical lead. W build() cover plugs and ACC friction_plug_variant(). Plug axes along +y at z = 0; the plug
// runs from its tip y0 to y0 + length (the cover's back face).
// Fits.coverPlugCrush is the crush (one number for the band and the hook covers). From 0.50 the ribs stand off the core
// (a rib's inner edge past the core's), so radial webs join them (plugWebs).
import { box, coneY, cyl, house, rad } from '../geom.ts';
import type { V3 } from '../geom.ts';
import { HEAD_RECESS_R, PLUG } from './constants.ts';
import type { Shape3D } from 'replicad';

export { PLUG };

export interface PlugOptions {
  crush: number;
  /** The lead cone's tip radius: 0 (a true apex, the band cover) or 0.15 (a small flat tip that overlaps the core,
   *  the hook cover: "avoiding an exact cone-apex tangent that STEP cannot round-trip after placement"). */
  leadTipR: number;
  recessR?: number;
}

/** The plug primitives in the FreeCAD union order: per plug the core, then rib and lead per angle. The cover fuses
 *  them one at a time without refining (both FreeCAD covers: pre-fused tangent rib/cone seams fail in OCC). */
export function plugPrimitives(xs: number[], y0: number, o: PlugOptions): Shape3D[] {
  const recessR = o.recessR ?? HEAD_RECESS_R;
  const ribCentre = recessR + o.crush - PLUG.RIB_R;      // W.COVER_RIB_CENTRE 3.65 at 0.25
  const items: Shape3D[] = [];
  for (const x of xs) {
    items.push(house(recessR - PLUG.CORE_GAP, PLUG.LENGTH, [x, y0, 0]));
    for (const angle of PLUG.RIB_ANGLES) {
      const a = rad(angle);
      const centre: V3 = [x + ribCentre * Math.cos(a), y0 + PLUG.LEAD_H, ribCentre * Math.sin(a)];
      items.push(cyl(PLUG.RIB_R, PLUG.LENGTH - PLUG.LEAD_H + 0.1, centre));
      items.push(coneY(o.leadTipR, PLUG.RIB_R, PLUG.LEAD_H, [centre[0], y0, centre[2]]));
    }
  }
  return items;
}

/** Fuse the plug primitives onto the cover body one at a time, unrefined. */
export function fusePlugs(body: Shape3D, items: Shape3D[]): Shape3D {
  for (const o of items) body = body.fuse(o, { simplify: false });
  return body;
}

/** The plug webs from WEB_GRIP up: per plug and rib a 0.4 thick radial web from inside the core to the rib's axis,
 *  over the rib's straight length: the same feature in the
 *  calibration coupon's plugs and in every production cover. `grow`: every side out by that much (an envelope). */
export const WEB_GRIP = 0.5;
export function plugWebs(xs: number[], tipY: number, grip: number, grow = 0): Shape3D[] {
  if (grip < WEB_GRIP - 1e-9) return [];
  const start = HEAD_RECESS_R - PLUG.CORE_GAP - 0.1, end = HEAD_RECESS_R + grip - PLUG.RIB_R;
  return xs.flatMap((x) => PLUG.RIB_ANGLES.map((a) =>
    box([end - start + 2 * grow, PLUG.LENGTH - PLUG.LEAD_H + 0.2 + 2 * grow, 0.4 + 2 * grow],
      [start - grow, tipY + PLUG.LEAD_H - 0.1 - grow, -0.2 - grow])
      .rotate(-a, [0, 0, 0], [0, 1, 0]).translate([x, 0, 0])));
}

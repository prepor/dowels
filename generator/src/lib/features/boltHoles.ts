// The M4 clamp-bolt holes of a clamp front: a house-shaped clearance hole (round below, a 45-deg roof up, so it prints
// upright without support) and a house-shaped head recess above the bearing face. W build() front tools and
// ACC FrontM4Through / FrontCounterbore. Bolt axes along +y at z = 0.
import { house } from '../geom.ts';
import { M4 } from '../hardware.ts';
import type { Shape3D } from 'replicad';
import { HEAD_RECESS_R } from './constants.ts';


export { HEAD_RECESS_R };

/** Cut, at each x: the Ø4.3 house hole from y0 over `throughL`, then the head recess from the bearing face over
 *  `headL`. Lengths are passed as the FreeCAD code computes them, so the solids match exactly. */
export function m4HouseHoles(body: Shape3D, xs: number[], y0: number, throughL: number, bearing: number, headL: number): Shape3D {
  for (const x of xs) {
    body = body.cut(house(M4.clearance / 2, throughL, [x, y0, 0])).cut(house(HEAD_RECESS_R, headL, [x, bearing, 0]));
  }
  return body;
}

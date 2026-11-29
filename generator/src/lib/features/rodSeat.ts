// The rod seat every clamp half shares: the smooth saddle bore and the crossed wood-grip ribs (three tori around the
// rod, two long ribs along it with spherical ends), R0.6 at R + 0.4, so each rib bites 0.2 mm into the wood.
// Sources: scripts/accessories.py (rear saddle) and scripts/wall_clamp.py ribs() (band support, front bore).
import { cyl, fuzzyFuseAll, isValid, preciseVolume, sphere, torus, Z } from '../geom.ts';
import type { RodFrame } from '../rod.ts';
import type { Shape3D } from 'replicad';

/** The saddle bore: Ø 2 BORE_R along z, 70 long from z -35 (both builders' DowelClearance / Bore). */
export const saddleBore = (r: RodFrame): Shape3D => cyl(r.BORE_R, 70, [0, 0, -35], Z);

/** The analytic volume of the crossed ribs (each long rib crosses each torus tube once: a Steinmetz overlap). */
export function woodRibsVolume(r: RodFrame, longZ: number): number {
  const t = r.RIB_R, steinmetz = (16 / 3) * t ** 3;      // straight-cylinder overlap; the torus is ~0.005 off
  return r.CROSS_RIB_Z.length * 2 * Math.PI ** 2 * r.RIB_CENTRE_R * t * t + 2 * Math.PI * t * t * 2 * longZ
    + 4 * (2 / 3) * Math.PI * t ** 3 - 2 * r.CROSS_RIB_Z.length * steinmetz;
}

/** The crossed wood-grip ribs, long ribs from z -longZ to +longZ (band 11, hook rear 14). Unclipped: the caller
 *  intersects them with its blank, as both builders (`common(ribs, blank)`). */
export function woodGripRibs(r: RodFrame, longZ: number): Shape3D {
  if (r.CROSS_RIB_Z.some((z) => Math.abs(z) > longZ)) throw new Error(`long ribs (${longZ}) shorter than the cross ribs`);
  const items: Shape3D[] = r.CROSS_RIB_Z.map((z) => torus(r.RIB_CENTRE_R, r.RIB_R, z));
  for (const x of [-r.LONG_RIB_X, r.LONG_RIB_X]) {
    items.push(cyl(r.RIB_R, 2 * longZ, [x, r.LONG_RIB_Y, -longZ], Z));
    for (const z of [-longZ, longZ]) items.push(sphere(r.RIB_R, [x, r.LONG_RIB_Y, z]));
  }
  // Each long rib crosses each torus tube at equal radius with intersecting axes (a Steinmetz crossing, tangent at the
  // rib tip). In this OCCT build that boolean is fragile: replicad's fuse (with or without SimplifyResult) loses the
  // tori at some rod diameters (22: invalid with simplify; 22.225: 52 instead of 290 mm³). A 1e-5 mm fuzzy fuse, not
  // simplified, gives the analytic volume (found by the first replicad experiment); this guard keeps it so.
  // The guard integrates adaptively: OCCT's default volume rule is ~0.2 mm³ off on these torus faces at some rods.
  const ribs = fuzzyFuseAll(items, 1e-5);
  const expected = woodRibsVolume(r, longZ), got = preciseVolume(ribs);
  if (!isValid(ribs) || Math.abs(got - expected) > 0.05) {
    throw new Error(`wood-grip ribs ${got.toFixed(3)} mm³, expected ${expected.toFixed(3)} (the fragile Steinmetz fuse)`);
  }
  return ribs;
}

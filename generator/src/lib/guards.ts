// Per-part guards: every built part must be ONE valid solid with a sane volume, or the build fails loudly. Booleans in
// this OCCT build can silently return an invalid or partial solid (the wood-grip ribs once came back as 21 mm³ instead
// of 288), so nothing leaves a builder unchecked.
import type { Shape3D } from 'replicad';
import { bounds, countTopo, isValid, volumeArea } from './geom.ts';

export interface Audit {
  valid: boolean; solids: number; faces: number; volume: number; area: number;
  bbox: [[number, number, number], [number, number, number]];
}

const r6 = (v: number) => Math.round(v * 1e6) / 1e6;

export function audit(shape: Shape3D): Audit {
  const b = bounds(shape, true);
  const { volume, area } = volumeArea(shape);
  return { valid: isValid(shape), solids: countTopo(shape, 'SOLID'), faces: countTopo(shape, 'FACE'),
    volume: r6(volume), area: r6(area), bbox: [[b.xMin, b.yMin, b.zMin].map(r6), [b.xMax, b.yMax, b.zMax].map(r6)] as Audit['bbox'] };
}

/** Volume sanity of a part: [min, max] mm³ for the current parameters (see each family's `volumeRange`). */
export type VolumeRange = [number, number];

export class GuardError extends Error {}

/** Throw unless `shape` is one valid solid (or exactly `solids` of them: a coupon plate) with exactly `innerShells`
 *  sealed cavities (default none), whose volume lies in `range`
 *  and fills a plausible share of its bounding box (a part that lost a boolean typically fails one of the two). Returns
 *  the audit. */
export function guardPart(label: string, shape: Shape3D, range: VolumeRange, solids = 1, innerShells = 0): Audit & { shells: number } {
  const a = { ...audit(shape), shells: countTopo(shape, 'SHELL') };
  if (!a.valid) throw new GuardError(`${label}: not a valid solid (BRepCheck)`);
  if (a.solids !== solids) throw new GuardError(`${label}: ${a.solids} solids, expected ${solids === 1 ? 'one' : solids}`);
  // a sealed cavity is its own closed shell inside the solid (the U holder's pockets): exactly the declared ones
  if (a.shells !== solids + innerShells) {
    throw new GuardError(`${label}: ${a.shells} shells, expected ${solids + innerShells} (${innerShells} inner)`);
  }
  const [lo, hi] = a.bbox;
  const boxVolume = (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2]);
  if (!(a.volume >= range[0] && a.volume <= range[1])) {
    throw new GuardError(`${label}: volume ${a.volume.toFixed(3)} mm³ outside its sanity range ${range[0].toFixed(1)}..${range[1].toFixed(1)}`);
  }
  if (!(a.volume > 0.05 * boxVolume && a.volume <= boxVolume * (1 + 1e-6))) {
    throw new GuardError(`${label}: volume ${a.volume.toFixed(3)} mm³ is not a plausible share of its ${boxVolume.toFixed(1)} mm³ box`);
  }
  return a;
}

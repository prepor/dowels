// The end-face edge of a turned cap printed closed end down (scripts/params.py CUFF_EDGE_R / CUFF_EDGE_RUNOUT, used by
// frame A's cuff, scripts/build.py, and the band clamp's top cap, scripts/wall_clamp.py): from the cylinder side an R
// round down to 45 deg, then a 45-deg run-out to the end face, which it meets RUNOUT inside the outer radius. Nothing
// between the bed and the round faces down at less than 45 deg, and the run-out hides elephant foot. In the (radius, z)
// half-plane of the cap, end face at `topZ`, outer radius `R`.
import type { V2 } from '../geom.ts';

export interface CapEdge {
  /** The round's start on the side (R, topZ - r), its 22.5-deg mid point and its 45-deg end (the run-out's start). */
  side: V2; mid: V2; end: V2;
  /** Where the run-out meets the end face (radius R - RUNOUT at topZ). */
  faceR: number;
  centre: V2;
}

export const capEdgeRunout = (r: number) => r * (2 - Math.SQRT2);   // PP.CUFF_EDGE_RUNOUT: 0.88 at R1.5

export function capEdge(R: number, topZ: number, r: number): CapEdge {
  const centre: V2 = [R - r, topZ - r];
  return {
    centre, side: [R, centre[1]],
    mid: [centre[0] + r * Math.cos(Math.PI / 8), centre[1] + r * Math.sin(Math.PI / 8)],
    end: [centre[0] + r / Math.SQRT2, centre[1] + r / Math.SQRT2],
    faceR: R - capEdgeRunout(r),
  };
}

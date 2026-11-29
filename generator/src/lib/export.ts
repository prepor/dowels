// Export helpers: print pose (rotate, centre on x/y, stand on z = 0), binary STL (stl.ts), and STEP (clamp-local).
import type { Shape3D } from 'replicad';
import { bounds } from './geom.ts';
import type { V3 } from './geom.ts';
import { stlBytes } from './stl.ts';

export type Rotation = readonly [number, number, number];
/** Per-part STL tessellation deflection parameters. */
export interface Tessellation { tolerance: number; angularTolerance: number }

/** Rotate about x, y, z in turn (degrees), then centre on x/y and place zMin = 0 on the tight bounding box. */
export function printPose(shape: Shape3D, rotation: Rotation): { shape: Shape3D; translation: V3 } {
  let s = shape.clone();
  ([[1, 0, 0], [0, 1, 0], [0, 0, 1]] as V3[]).forEach((axis, i) => {
    if (rotation[i]) s = s.rotate(rotation[i], [0, 0, 0], axis);
  });
  const b = bounds(s, true);
  const translation: V3 = [-(b.xMin + b.xMax) / 2, -(b.yMin + b.yMax) / 2, -b.zMin];
  return { shape: s.translate(translation), translation };
}

/** Print-pose binary STL bytes and count of degenerate zero-area triangles dropped. */
export function printStl(shape: Shape3D, rotation: Rotation, mesh: Tessellation, header?: string) {
  const { shape: posed, translation } = printPose(shape, rotation);
  const out = stlBytes(posed, mesh.tolerance, mesh.angularTolerance, header);
  posed.delete();
  return { ...out, translation };
}

/** STEP bytes (AP242 with PCURVEs). */
export async function stepBytes(shape: Shape3D): Promise<Uint8Array> {
  return new Uint8Array(await shape.blobSTEP().arrayBuffer());
}

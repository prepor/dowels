// Export: the print pose (rotation, then centred on x and y, standing on z = 0, as both FreeCAD builders), the binary
// STL from stl.ts and the STEP file (clamp-local frame, as cad/**/*.step).
import type { Shape3D } from 'replicad';
import { bounds } from './geom.ts';
import type { V3 } from './geom.ts';
import { stlBytes } from './stl.ts';

export type Rotation = readonly [number, number, number];
/** STL tessellation, as FreeCAD's MeshPart.meshFromShape(LinearDeflection, AngularDeflection): per part, so the
 *  print STL is meshed as finely as its FreeCAD original. */
export interface Tessellation { tolerance: number; angularTolerance: number }

/** Rotate about x, y, z in turn (degrees), then centre on x and y and stand on z = 0 ('centre', as wall_clamp.py,
 *  accessories.py, rail_clamp.py) or put the minimum corner at the origin ('corner', as scripts/build.py), both on the
 *  optimal bounding box. Returns the posed copy and the translation (the FreeCAD manifests' print_translation). */
export function printPose(shape: Shape3D, rotation: Rotation, pose: 'centre' | 'corner' = 'centre'): { shape: Shape3D; translation: V3 } {
  let s = shape.clone();
  ([[1, 0, 0], [0, 1, 0], [0, 0, 1]] as V3[]).forEach((axis, i) => {
    if (rotation[i]) s = s.rotate(rotation[i], [0, 0, 0], axis);
  });
  const b = bounds(s, true);
  const translation: V3 = pose === 'corner' ? [-b.xMin, -b.yMin, -b.zMin]
    : [-(b.xMin + b.xMax) / 2, -(b.yMin + b.yMax) / 2, -b.zMin];
  return { shape: s.translate(translation), translation };
}

/** The print-pose STL bytes and how many zero-area triangles were dropped. */
export function printStl(shape: Shape3D, rotation: Rotation, mesh: Tessellation, header?: string,
  pose: 'centre' | 'corner' = 'centre') {
  const { shape: posed, translation } = printPose(shape, rotation, pose);
  const out = stlBytes(posed, mesh.tolerance, mesh.angularTolerance, header);
  posed.delete();
  return { ...out, translation };
}

/** STEP bytes (AP242 with PCURVEs; reads back as the same solid as FreeCAD's AP214). */
export async function stepBytes(shape: Shape3D): Promise<Uint8Array> {
  return new Uint8Array(await shape.blobSTEP().arrayBuffer());
}

// scripts/accessories.py build(), the hook clamp (M4 only): clamp-rear, clamp-front, cover. Same order of operations,
// same tools, same fits as FreeCAD; every number comes from hookClampParams(rodDiameter, fits).
import type { Shape3D } from 'replicad';
import { box, chamferWhere, cyl, filletWhere } from '../../lib/geom.ts';
import { outlinePrism, supportFreeSegments } from '../../lib/features/outlines.ts';
import { saddleBore, woodGripRibs } from '../../lib/features/rodSeat.ts';
import { nutPocketsM4 } from '../../lib/features/nutPocketM4.ts';
import { m4HouseHoles } from '../../lib/features/boltHoles.ts';
import { fusePlugs, plugPrimitives, plugWebs } from '../../lib/features/coverPlug.ts';
import { HOOK_IF, receiver } from '../../lib/features/hookInterface.ts';
import type { HookClampParams } from './params.ts';

/** The round rear saddle: 9 deep at 22, crossed wood-grip ribs, two captive M4 nuts loaded from the back face (the
 *  shared crush-rib pocket; the roof at Y 9.1 as the band support, the nut 0.4 inside the back face). */
export function buildRear(p: HookClampParams): Shape3D {
  const blank = cyl(p.DISC_R, p.REAR_FRONT - p.REAR_BACK, [0, p.REAR_BACK, 0]);
  let rear = filletWhere(blank, 1.5, (b) => b.yLen < 0.01 && b.yMin > p.REAR_FRONT - 0.5, 'RearFrontSoftRim');
  rear = rear.cut(saddleBore(p));
  rear = rear.fuse(woodGripRibs(p, p.LONG_RIB_Z).intersect(blank));
  return nutPocketsM4(rear, [-p.BOLT_X, p.BOLT_X], p.REAR_BACK, p.NUT_ROOF_Y, p.REAR_FRONT, p.fits.nutGrip);
}

/** The upright front: the disc plus the support-free foot (24 mm flat at 22), R1.5 rims except the bed edges, the
 *  23 mm entry, house-shaped M4 holes and head recesses, the dovetail receiver with the hidden M3 lock. */
export function buildFront(p: HookClampParams): Shape3D {
  const depth = 33.3 + p.DY;                   // ACC 33.3 - FRONT_SETBACK: back face -5.3 to the face
  // ACC fuses the disc with the outline's foot below z -14 (FrontLowerFoot). That union IS the outline prism: the
  // outline is the disc's arc above its 45-deg tangent points (z -R / sqrt 2 < -14 for every disc >= Ø40). replicad's
  // refined fuse of the two coincident cylinder faces returns an invalid solid here (48186.97 instead of 47868.59 mm³,
  // FreeCAD's FrontUprightBlank), so the port extrudes the outline directly: the same solid, no fragile boolean.
  if (!(p.DISC_R / Math.SQRT2 > -p.FRONT_FOOT_TOP)) throw new Error(`disc R${p.DISC_R}: the foot reaches above z ${p.FRONT_FOOT_TOP}`);
  let front = outlinePrism(supportFreeSegments(p.OUTLINE), p.FRONT_BACK, depth);
  front = filletWhere(front, 1.5, (b) => b.yLen < 0.01 && !(b.zLen < 0.01 && Math.abs(b.zMin + p.DISC_R) < 0.01),
    'FrontOuterSoftEdge');
  front = front.cut(saddleBore(p));
  const [my0, my1] = p.MOUTH_Y;
  front = front.cut(box([p.MOUTH_W, my1 - my0, 60], [-p.MOUTH_W / 2, my0, -30]));
  front = m4HouseHoles(front, [-p.BOLT_X, p.BOLT_X], -6, p.FACE_Y + 7 - -6, p.BOLT_BEARING, p.HEAD_RECESS_L);
  return receiver(front, p.DY, true);
}

/** The open-top U cover: 4.3 on the front face, built in ACC's legacy frame (face at y 28) and moved by DY, as
 *  FreeCAD's App::Link. */
export function buildCover(p: HookClampParams): Shape3D {
  const faceY = HOOK_IF.FACE_Y, bedY = faceY + p.COVER_T;
  let cover = outlinePrism(supportFreeSegments(p.OUTLINE), faceY, p.COVER_T);
  const s = p.COVER_SEAM_HALF;
  cover = cover.cut(box([2 * s, 6, 50], [-s, faceY - 0.1, p.COVER_SEAM_Z0]));   // CoverHookSeam: the open top
  cover = cover.intersect(box([60, 6, p.COVER_TIP_Z + p.DISC_R], [-30, faceY - 0.1, -p.DISC_R]));   // truncated tips
  cover = chamferWhere(cover, p.COVER_CHAMFER, (b) => b.yLen < 1e-6 && Math.abs(b.yMin - bedY) < 1e-6, 'CoverBedFaceChamfer');
  cover = filletWhere(cover, p.COVER_TIP_R, (b) => b.yLen > p.COVER_T - p.COVER_CHAMFER - 0.01
    && b.zLen < 1e-5 && Math.abs(b.zMin - p.COVER_TIP_Z) < 1e-5, 'CoverTipRounds');
  // ACC: "Retain the primitive-by-primitive union: OCC fails when refined, pre-fused tangent rib/cone seams are joined
  // at the seating plane." The hook cover's leads have a 0.15 flat tip.
  cover = fusePlugs(cover, plugPrimitives([-p.BOLT_X, p.BOLT_X], faceY - p.PLUG_L, { crush: p.COVER_PLUG_CRUSH, leadTipR: 0.15 }));
  // From a 0.50 grip the webs join the standing-off ribs to the core (none at Andrey's 0.25)
  for (const web of plugWebs([-p.BOLT_X, p.BOLT_X], faceY - p.PLUG_L, p.COVER_PLUG_CRUSH)) cover = cover.fuse(web);
  return cover.translate([0, p.DY, 0]);
}

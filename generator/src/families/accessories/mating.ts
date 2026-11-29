import type { Shape3D } from 'replicad';
import { mate } from '../../lib/family.ts';
import { bounds, box, moved, overlap, volume } from '../../lib/geom.ts';
import { tongueBlank } from '../../lib/features/hookInterface.ts';
import { HEAD_RECESS_R } from '../../lib/features/constants.ts';
import { validateAccessorySelection } from './params.ts';
import type { AccessoryParams } from './params.ts';
import { selectedClampParams } from './selectedFits.ts';
import { selectedTongueAllowance } from './interface.ts';
import { holderGeometry } from './holderGeometry.ts';
import { PLATE } from './interfaceParams.ts';

/** Continuous cover-forward prism and the invariant tongue cross-section during upward removal.
 * The tests also exercise the actual clamp and cover at Ø19/19.6/26 and z 0/20/50, and Ø18 as a negative; see sweep.ts. */
export function accessoryMating(p:AccessoryParams,s:Shape3D,prefix='hook') {
  validateAccessorySelection(p);
  const cp=selectedClampParams(p.D,p.fits),y0=cp.FACE_Y,travel=cp.PLUG_L+.5;
  const outside=box([80,cp.COVER_T+travel,80],[-40,y0,-40])
    .cut(box([2*cp.COVER_SEAM_HALF,cp.COVER_T+travel+.2,60],[-cp.COVER_SEAM_HALF,y0-.1,cp.COVER_SEAM_Z0]));
  const collision=overlap(s,outside);
  const plate=s.intersect(box([30,PLATE.thickness,20],[-15,PLATE.back+p.DY,-10])),bb=bounds(plate,true);
  const seam=cp.COVER_SEAM_HALF-Math.max(bb.xMax,-bb.xMin);
  const behind=s.intersect(box([80,40,100],[-40,PLATE.back+p.DY-40,-20]));
  const allowed=moved(tongueBlank(0).fuse(selectedTongueAllowance(p.fits.dovetail)),[0,p.DY,0]);
  const unexpected=volume(behind.cut(allowed));
  // Unlike the cover shell, the plugs start behind its face. During removal they cross the back plate's depth.
  // Their innermost side-rib point is at bolt x - (socket radius + crush), at the plate's full-width z = 0.
  const plugGap=p.BOLT_X-(HEAD_RECESS_R+p.fits.coverPlugCrush)-PLATE.half;
  return [mate(`${prefix}: cover continuous forward path`,collision,collision<1e-6,`zero overlap for full ${travel} mm travel`),
    mate(`${prefix}: cover seam per side`,seam,Math.abs(seam-.3)<1e-6,'0.30 mm each side'),
    mate(`${prefix}: moving cover plug clears plate`,plugGap,plugGap>=-1e-8,'>= 0 mm; warn below 0.30 mm throughout removal'),
    mate(`${prefix}: lift tongue only behind plate`,unexpected,unexpected<1e-6,'only the shared tongue section behind the plate'), ...holderGeometry(p,s,prefix)];
}

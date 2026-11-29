// Parametric fit-calibration coupons (dovetail, cover-plug, ring): 6 numbered variants each.
import { makeCompound } from 'replicad';
import type { Shape3D } from 'replicad';
import { box, house, moved } from '../../lib/geom.ts';
import { tongue, tongueBlank, receiverGroove } from '../../lib/features/hookInterface.ts';
import { fusePlugs, plugPrimitives, plugWebs } from '../../lib/features/coverPlug.ts';
import { HEAD_RECESS_R, HOOK_IF } from '../../lib/features/constants.ts';
import { ringSolid } from './ring.ts';
import type { AccessoryParams } from './params.ts';

function notch(s: Shape3D, count: number, y: number, z: number, depth: number, pitch = 1.6) {
  for (let j = 0; j < count; j++) s = s.cut(box([.8, 1, depth], [(j - (count - 1) / 2) * pitch - .4, y, z]));
  return s;
}
function plug(crush: number, x: number, y: number) {
  return fusePlugs(box([10, 1, 12], [-5, 28, -6]), plugPrimitives([0], 24.5, { crush, leadTipR: .15 }))
    .rotate(-90, [0, 0, 0], [1, 0, 0]).translate([x, y, 29]);
}

export type CalibrationKind = 'dovetail' | 'cover-plug' | 'ring';
export interface Specimen { shape:Shape3D; notches:number; role:string; fit:Record<string,number> }
import { FIT_OFFSETS, GRIP_OFFSETS, CALIBRATED_FITS, ringCalibrated } from './calibrationParams.ts';
import { ringSection } from './holderParams.ts';
export { FIT_OFFSETS, GRIP_OFFSETS } from './calibrationParams.ts';

export function calibrationParts(p:AccessoryParams,kind:CalibrationKind,indices?:readonly number[]):Specimen[] {
  const out:Specimen[]=[];
  const offsets=kind==='cover-plug'?GRIP_OFFSETS:FIT_OFFSETS;
  // the ring's bands at its item: carried a side relative to the rule (calibrationParams ringCalibrated)
  const r=CALIBRATED_FITS,ring=ringCalibrated(p.itemDiameter);
  const values=offsets.map(x=>kind==='dovetail'?p.fits.dovetail+x:kind==='cover-plug'?p.fits.coverPlugCrush+x:(p.itemDiameter-p.bore)/2-x);
  const band=kind==='dovetail'?r.dovetail:kind==='cover-plug'?r.coverPlugCrush:ring.preload;
  if(values.some(v=>v<band.min-1e-9||v>band.max+1e-9)||kind==='ring'&&FIT_OFFSETS.some(x=>(p.itemDiameter-p.mouth)/2-x<ring.opening.min-1e-9||(p.itemDiameter-p.mouth)/2-x>ring.opening.max+1e-9))
    throw new Error('Coupon seed would offer values outside the calibration reachable range; use a defined calibration seed');
  if(kind==='dovetail') {
    FIT_OFFSETS.forEach((offset,i)=>{
      const fit=p.fits.dovetail+offset,n=i+1,x=(i-2.5)*26;
      let t=fit===0?tongue(0).intersect(box([30,15,3.2],[-15,18,HOOK_IF.Z0])):tongueBlank(fit,3.2,false);
      t=notch(t.fuse(box([16,3,1.2],[-8,HOOK_IF.FACE_Y+.2,HOOK_IF.Z0])),n,HOOK_IF.FACE_Y+2.2,HOOK_IF.Z0-.1,1.4);
      const receiver=notch(box([22,11,4.4],[-11,18,0]).cut(moved(receiverGroove(0),[0,0,15.2])),n,17.99,-.1,4.6);
      out.push({shape:receiver.translate([x,0,0]),notches:n,role:'receiver',fit:{dovetail:fit}},
        {shape:t.translate([x,18,-HOOK_IF.Z0]),notches:n,role:'tongue',fit:{dovetail:fit}});
    });
  } else if(kind==='cover-plug') {
    out.push({shape:box([14,8,12],[-7,0,0]).cut(house(HEAD_RECESS_R,9,[0,-1,5])),
      notches:0,role:'shared socket',fit:{socketRadius:HEAD_RECESS_R}});
    GRIP_OFFSETS.forEach((offset,i)=>{
      const grip=p.fits.coverPlugCrush+offset,n=i+1;
      // Ribs remain attached to the flat pad even when their shafts stand separately from the core.
      // All rise vertically off the bed; the shared conical leads narrow toward their free tips.
      let s=plug(grip,0,0);
      for(const web of plugWebs([0],24.5,grip))
        s=s.fuse(web.rotate(-90,[0,0,0],[1,0,0]).translate([0,0,29]));
      s=notch(s,n,-6.01,-.1,1.2);
      out.push({shape:s.translate([(i-2)*16,24,0]),notches:n,role:'plug',fit:{coverPlugCrush:grip}});
    });
  } else {
    FIT_OFFSETS.forEach((offset,i)=>{
      if(indices&&!indices.includes(i))return;
      const n=i+1,bore=p.bore+2*offset,mouth=p.mouth+2*offset;
      // The item's own section (holderParams ringSection: the full section from Ø35 up), its bed chamfer and top round as production:
      // first-layer fit must also match. An 8 mm slice: it calibrates the contour, never the full-height grip.
      const ring=ringSolid(bore,mouth,0,0,8,true,ringSection(p.itemDiameter)).translate([0,-5,0]);
      const block=notch(box([22,6,8],[-11,21.3,0]),n,21.29,-1,10,2.4);
      out.push({shape:block.fuse(ring).translate([(i%3-1)*(55+Math.max(0,p.itemDiameter-35.1)),Math.floor(i/3)*(65+Math.max(0,p.itemDiameter-35.1)),0]),notches:n,
        role:'ring',fit:{itemDiameter:p.itemDiameter,bore,mouth,offsetPerSide:offset}});
    });
  }
  return out;
}
export function buildCalibration(p:AccessoryParams,kind:CalibrationKind) {
  return makeCompound(calibrationParts(p,kind).map(s=>s.shape)) as Shape3D;
}

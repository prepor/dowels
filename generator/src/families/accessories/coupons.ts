import { makeCompound } from 'replicad';
import type { Shape3D } from 'replicad';
import { box, house, moved } from '../../lib/geom.ts';
import { m3CaptiveNut, receiver, receiverGroove, tongue, tongueBlank } from '../../lib/features/hookInterface.ts';
import { fusePlugs, plugPrimitives } from '../../lib/features/coverPlug.ts';
import type { AccessoryParams } from './params.ts';
import { ringSolid } from './ring.ts';

const compound=(parts:Shape3D[])=>makeCompound(parts) as Shape3D;
export function notch(s:Shape3D,count:number,y:number,z:number,depth:number,pitch=1.6) {
  for(let j=0;j<count;j++)s=s.cut(box([.8,1,depth],[(j-(count-1)/2)*pitch-.4,y,z]));
  return s;
}
export function plug(crush:number,x:number,y:number) {
  return fusePlugs(box([10,1,12],[-5,28,-6]),plugPrimitives([0],24.5,{crush,leadTipR:.15}))
    .rotate(-90,[0,0,0],[1,0,0]).translate([x,y,29]);
}
/** Historical coupons are immutable records. Selected fits affect only the new calibration coupons. */
export function fitCouponParts(p:AccessoryParams,second=false):Shape3D[] {
  const out:Shape3D[]=[], delta=0, crushDelta=0;
  const xs=second?[-36,-12,12,36]:[-28,0,28];
  const gaps=(second?[.05,0,-.05,0]:[.1,.15,.2]).map(g=>g+delta);
  if(second)gaps[3]=0; // The ribbed zero-fit control stays the shared production tongue(0) at every selected fit.
  for(let i=0;i<xs.length;i++) {
    let stub=box(second?[20,10,4.4]:[22,11,6.2],second?[-10,19,0]:[-11,18,0])
      .cut(moved(receiverGroove(0),[0,0,15.2]));
    if(second)stub=notch(stub,i+1,18.8,-.1,4.6);
    let t=tongueBlank(gaps[i],second?3.2:i===1?9.2:5.2,false);
    if(!second&&i===1)t=m3CaptiveNut(t).body;
    if(second) {
      // Reuse the shared production rib feature by subtracting its blank and clipping to this short specimen.
      if(i===3)t=t.fuse(tongue(0).cut(tongueBlank(0)).intersect(box([30,15,3.2],[-15,18,-14])));
      t=notch(t.fuse(box([8,2.8,1.2],[-4,28.2,-14])),i+1,30.2,-14.1,1.4);
    }
    out.push(stub.translate([xs[i],0,0]),t.translate([xs[i],second?18:20,14]));
  }
  if(!second)out.push(receiver(box([10,10,8],[-5,19.5,-23]),0,true).translate([-24,40,23]));
  out.push(second?box([12,8,12],[-43,55,0]).cut(house(3.75,9,[-37,54,5])):
    box([12,8,12],[-6,61,0]).cut(house(3.75,9,[0,60,5])));
  (second?[.25,.35,.45]:[.05,.15,.25]).forEach((c,i)=>out.push(plug(c+crushDelta,second?-15+20*i:18+14*i,second?60:66)));
  return out;
}
export const buildFitCoupon=(p:AccessoryParams)=>compound(fitCouponParts(p));
export const buildFitCoupon2=(p:AccessoryParams)=>compound(fitCouponParts(p,true));
export function ringCouponParts(p:AccessoryParams) {
  // Original +.20 / 0 / -.20 ring fits, relative to today's -.40; the coupon has no 30 mm extension.
  return [.6,.4,.2].map((offset,i)=> {
    const ring=ringSolid(33.4+2*offset,27.1+2*offset,0,0,8).translate([0,-5,0]);
    const block=notch(box([22,6,8],[-11,21.3,0]),i+1,21.29,-1,10,2.4);
    return block.fuse(ring).translate([(i-1)*60,0,0]);
  });
}
export const buildRingCoupon=(p:AccessoryParams)=>compound(ringCouponParts(p));

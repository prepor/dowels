import { validateAccessorySelection } from './params.ts';
import { assembleWire, makeLine, makeThreePointArc } from 'replicad';
import type { Edge } from 'replicad';
import { chamferWhere, filletWhere } from '../../lib/geom.ts';
import type { V2, V3 } from '../../lib/geom.ts';
import { arc2, interpolate, prism } from './curves.ts';
import { hookBase } from './interface.ts';
import type { AccessoryParams } from './params.ts';
import { RING_SECTION_FULL } from './holderParams.ts';
import type { RingSection } from './holderParams.ts';
const PI=Math.PI, PF=32.3;
const u=(t:number):V2=>[Math.sin(t),-Math.cos(t)];
const add=(a:V2,b:V2,k=1):V2=>[a[0]+k*b[0],a[1]+k*b[1]];
const xyz=(p:V2):V3=>[p[0],p[1],0];

/** ring_holder.derive, legacy frame. Bore and mouth are independent diameters; the itemDiameter is a check input.
 *  s: the ring's section (holderParams.ts ringSection of the item; default today's, the historical coupons' too). */
export function ringLayout(bore:number,mouth:number,extension=30,s:RingSection=RING_SECTION_FULL) {
  const ri=bore/2,rho=s.throatR,tt=s.tTip,tr=s.tRoot,ro=ri+tr,wn=s.neckHalf,rf=s.rootRound,rp=s.neckRound;
  if(!(rho>=tt+.5-1e-12)) throw new Error(`Ring throat radius ${rho} under the tip wall ${tt} + 0.5 mm: the outer bend needs 0.5 mm`);
  if(!(2*s.topRound<tt)) throw new Error('Ring top rounds would consume the thinnest wall');
  const th1=PI-Math.asin((mouth/2+rho)/(ri+rho));
  if(!Number.isFinite(th1)) throw new Error(`Ring mouth cannot meet the bore with the R${rho} throat`);
  // Round in the installed frame exactly as FreeCAD (the legacy frame is +5); the cover's root guarded (a small ring).
  const cover=27.3+s.coverTravel+Math.sqrt(Math.max(0,ro**2-11.3**2));
  const neck=27.3+rp+s.neckClear+Math.sqrt((ro+rf)**2-(wn+rf)**2);
  const oy=Math.ceil(Math.max(cover,neck)*2)/2+extension+5;
  const cf:V2=[wn+rf,oy-Math.sqrt((ro+rf)**2-(wn+rf)**2)];
  const thT=Math.atan2(cf[0],oy-cf[1]);
  const ths=thT+s.taperStart*PI/180,the=th1-s.taperEnd*PI/180;
  const cb=add([0,oy],u(th1),ri+rho);
  const phi0=Math.atan2(Math.cos(th1),-Math.sin(th1));
  return {ri,rho,tt,tr,ro,wn,rf,rp,oy,cf,thT,ths,the,th1,cb,phi0,turn:s.lipAngle*PI/180+th1-PI/2};
}
export function ringSolid(bore:number,mouth:number,extension=30,z0=-14,height=37,bedChamfer=true,sec:RingSection=RING_SECTION_FULL) {
  const d=ringLayout(bore,mouth,extension,sec), {ri,rho,tt,tr,ro,wn,rf,rp,oy,cf,thT,ths,the,th1,cb,phi0,turn}=d;
  const O:V2=[0,oy], h:V2=[Math.sin(sec.lipAngle*PI/180),Math.cos(sec.lipAngle*PI/180)], L=sec.lipLength;
  const right:Edge[]=[arc2([wn+rp,PF+rp],rp,1.5*PI,PI),makeLine([wn,PF+rp,0],[wn,cf[1],0]),
    arc2(cf,rf,PI,Math.atan2(oy-cf[1],-cf[0])),arc2(O,ro,thT-PI/2,ths-PI/2)];
  const points:V3[]=Array.from({length:31},(_,i)=>{
    const th=ths+(the-ths)*i/30,t=tt+(tr-tt)*.5*(1+Math.cos(PI*(th-ths)/(the-ths)));
    return xyz(add(O,u(th),ri+t));
  });
  right.push(interpolate(points,[Math.cos(ths),Math.sin(ths),0],[Math.cos(the),Math.sin(the),0]),
    arc2(O,ri+tt,the-PI/2,th1-PI/2),arc2(cb,rho-tt,phi0,phi0-turn));
  const dend:V2=[Math.cos(phi0-turn),Math.sin(phi0-turn)];
  const po=add(cb,dend,rho-tt),pi=add(cb,dend,rho),ce=add(add(cb,dend,rho-tt/2),h,L);
  right.push(makeLine(xyz(po),xyz(add(po,h,L))),
    makeThreePointArc(xyz(add(po,h,L)),xyz(add(ce,h,tt/2)),xyz(add(pi,h,L))),
    makeLine(xyz(add(pi,h,L)),xyz(pi)),arc2(cb,rho,phi0-turn,phi0));
  const left=right.toReversed().map(e=>e.clone().mirror([1,0,0]));
  const wire=assembleWire([...right,arc2(O,ri,th1-PI/2,-th1-PI/2),...left,
    makeLine([-wn-rp,PF,0],[wn+rp,PF,0])]);
  let s=prism(wire,[0,0,height]).translate([0,0,z0]);
  s=filletWhere(s,sec.topRound,b=>Math.abs(b.zMin-z0-height)<1e-6&&b.zLen<1e-6&&b.yMax>=PF+1e-4,'Ring top');
  return bedChamfer?chamferWhere(s,sec.bedChamfer,b=>Math.abs(b.zMax-z0)<1e-6&&b.zLen<1e-6&&b.yMax>=PF+1e-4,'Ring bed'):s;
}
/** The Ring holder: the hook interface and the ring of the item's section (p.ring.section, the rule). */
export function buildRingHolder(p:AccessoryParams) {
  validateAccessorySelection(p);
  return ringHolderOf(p,p.ring.section);
}
/** The same construction with any section: the holder suite's negative (the default section on a smaller ring). */
export const ringHolderOf=(p:AccessoryParams,sec:RingSection)=>
  hookBase(p.fits.dovetail).fuse(ringSolid(p.bore,p.mouth,p.ring.extension,-14,p.ring.height,true,sec)).translate([0,p.DY,0]);

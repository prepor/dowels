import { validateAccessorySelection } from './params.ts';
import { assembleWire, makeLine, makeThreePointArc } from 'replicad';
import type { Edge, Shape3D } from 'replicad';
import { box, fuseAll } from '../../lib/geom.ts';
import type { V2, V3 } from '../../lib/geom.ts';
import { loft, prism, revolve, wirePolygon } from './curves.ts';
import { hookBase } from './interface.ts';
import type { AccessoryParams } from './params.ts';

import { U_DEFAULTS } from './holderParams.ts';
import type { UDimensions } from './holderParams.ts';

function geometry(d: UDimensions) {
const BED=-14, TOP=BED+d.height, PF=32.3, BACK=PF+d.standOff, YB=BACK+6;
const XIN=d.pocketWidth/2, XC=XIN-6, XE=d.mouthGap/2+3.25;
const ROOT=BACK+18, TIP=BACK+12+d.pocketDepth-6, TAPER=(ROOT+TIP)/2, YL=BACK+12+d.pocketDepth+3.25;
const RT=3,RB=2.1,TH=50*Math.PI/180;
const ZB=BED+.5+RB*Math.cos(TH),ZT=TOP-RT,SETBACK=RB*(1-Math.sin(TH))+.5/Math.tan(TH);
type Place=(u:number,z:number)=>V3;
function section(w:number,place:Place,half=false) {
  const w2=w/2,ub=w2-SETBACK,beta=Math.PI/2-TH,s=Math.SQRT1_2;
  const line=(a:V2,b:V2)=>makeLine(place(...a),place(...b));
  const arc=(a:V2,m:V2,b:V2)=>makeThreePointArc(place(...a),place(...m),place(...b));
  function side(sg:number):Edge[] {
    const c:V2=[sg*(w2-RB),ZB],pr:V2=[c[0]+sg*RB*Math.cos(beta),c[1]-RB*Math.sin(beta)];
    const ct:V2=[sg*(w2-RT),ZT];
    return [line([sg*ub,BED],pr),arc(pr,[c[0]+sg*RB*Math.cos(-beta/2),c[1]+RB*Math.sin(-beta/2)],[sg*w2,ZB]),
      line([sg*w2,ZB],[sg*w2,ZT]),arc([sg*w2,ZT],[ct[0]+sg*RT*s,ct[1]+RT*s],[sg*(w2-RT),TOP])];
  }
  const edges=side(1);
  if(half) edges.push(line([w2-RT,TOP],[0,TOP]),line([0,TOP],[0,BED]),line([0,BED],[ub,BED]));
  else edges.push(line([w2-RT,TOP],[-(w2-RT),TOP]),...side(-1).reverse(),line([-ub,BED],[ub,BED]));
  return assembleWire(edges);
}
const alongY=(x:number,y:number):Place=>(u,z)=>[x,y+u,z];
const alongX=(y:number,x:number):Place=>(u,z)=>[x+u,y,z];
function rightCollar() {
  const sections=Array.from({length:9},(_,k)=>{
    const t=k/8,w=6.5+(12-6.5)*(1+Math.cos(Math.PI*t))/2;
    return section(w,alongX(ROOT+t*(TAPER-ROOT),XIN+w/2));
  });
  const pieces=[prism(section(12,alongY(0,YB)),[XC,0,0]),
    revolve(section(12,alongY(XC,YB)),[XC,ROOT,0],90),loft(sections),
    prism(section(6.5,alongX(TAPER,XIN+3.25)),[0,TIP-TAPER,0]),
    revolve(section(6.5,alongX(TIP,XIN+3.25)),[XC,TIP,0],90),
    ...(XC-XE>1e-9?[prism(section(6.5,alongY(XC,YL)),[XE-XC,0,0])]:[]),
    revolve(section(6.5,alongY(XE,YL),true),[XE,YL,0],180),
    box([11,BACK+1-(PF-.5),TOP-BED],[0,PF-.5,BED])];
  return fuseAll(pieces);
}
function collar(right=rightCollar()) {
  return right.fuse(right.clone().mirror([1,0,0]));
}
function cavities() {
  const hw=3,z0=BED+3,ridge=TOP-3,zs=ridge-hw*Math.tan(TH);
  const sec=(place:Place)=>wirePolygon(([[-hw,z0],[hw,z0],[hw,zs],[0,ridge],[-hw,zs]] as V2[]).map(p=>place(...p)));
  const right=prism(sec(alongY(12,YB)),[XC-12,0,0]).fuse(revolve(sec(alongY(XC,YB)),[XC,ROOT,0],90));
  return right.fuse(right.clone().mirror([1,0,0]));
}
return {rightCollar, collar, cavities};
}
export const uRightCollar = (d:UDimensions=U_DEFAULTS) => geometry(d).rightCollar();
export const uCavities = (d:UDimensions=U_DEFAULTS) => geometry(d).cavities();
export function buildUHolder(p:AccessoryParams,pieces?:{right:Shape3D;cavities:Shape3D}) {
  validateAccessorySelection(p);
  return uHolderSolid(p,pieces);
}
/** The construction alone, unvalidated: buildUHolder after its range checks, and holder_build.ts's negatives built
 *  past the offered range (which the FreeCAD screens must then reject). */
export function uHolderSolid(p:AccessoryParams,pieces?:{right:Shape3D;cavities:Shape3D}) {
  return hookBase(p.fits.dovetail).fuse(geometry(p.u).collar(pieces?.right)).cut(pieces?.cavities??uCavities(p.u)).translate([0,p.DY,0]);
}

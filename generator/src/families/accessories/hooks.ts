import { validateAccessorySelection } from './params.ts';
import { assembleWire, makeBezierCurve, makeLine, makeThreePointArc } from 'replicad';
import type { V2, V3, Segment } from '../../lib/geom.ts';
import { extrudeProfile, filletWhere, polygon } from '../../lib/geom.ts';
import { hookBase } from './interface.ts';
import { interpolate, prism } from './curves.ts';
import type { AccessoryParams, HookKind } from './params.ts';
import { REACH_RANGE, rootStress, ROOT_STRESS_LIMIT_MPA } from './params.ts';

const PF = 32.3, BED = -14; // Legacy coordinates (final translation follows the receiver).
export function jArm(reach: number) {
  const t = PF + reach;
  const segs: Segment[] = [ [[28.3,-14],[t-5,-14]], [[t-5,-14],[t,-9]], [[t,-9],[t,3]],
    [[t,3],[t-3,6],[t-6,3]], [[t-6,3],[t-6,-1]], [[t-6,-1],[t-10,-5]], [[t-10,-5],[42.3,-5]],
    [[42.3,-5],[42.3-10/Math.SQRT2,5-10/Math.SQRT2],[32.3,5]], [[32.3,5],[28.3,5]], [[28.3,5],[28.3,-14]] ];
  return extrudeProfile(segs, [-11,0,0], [0,1,0], [0,0,1], 22);
}
type Side = [kind: 'l' | 'b', points: V2[]];
function sidePrism(items: Side[]) {
  return prism(assembleWire(items.map(([kind, pts]) => {
    const p = pts.map(([y,z]): V3 => [-14,y,z]);
    return kind === 'l' ? makeLine(p[0],p[1]) : makeBezierCurve(p);
  })), [28,0,0]);
}
function softArm(reach: number) {
  const t=PF+reach, run=5/Math.tan(48*Math.PI/180);
  const side = sidePrism([
    ['l',[[PF-2,BED],[t-run,BED]]], ['l',[[t-run,BED],[t,BED+5]]], ['l',[[t,BED+5],[t,2]]],
    ['b',[[t,2],[t,7.6],[t-6.6,7.6],[t-6.6,2]]], ['b',[[t-6.6,2],[t-7,-4],[t-10,-5],[t-13,-5]]],
    ['l',[[t-13,-5],[PF+13,-5]]], ['b',[[PF+13,-5],[PF+4.5,-5],[PF,0],[PF,7]]],
    ['l',[[PF,7],[PF-2,7]]], ['l',[[PF-2,7],[PF-2,BED]]],
  ]);
  let plan=polygon([[-11,PF],[-9.5,t+.5],[9.5,t+.5],[11,PF]], [0,0,-18],[1,0,0],[0,1,0],60);
  plan=filletWhere(plan,5,b=>b.zLen>59.99 && Math.abs(b.yMax-t-.5)<1e-6,'Soft plan tip');
  return filletWhere(side.intersect(plan),2.4,b=>b.zMax>=BED+.02 && b.yMax>=PF+.3,'Soft arm');
}
function hornArm(reach: number) {
  const t=PF+reach,d=reach-35,run=9/Math.tan(48*Math.PI/180);
  const side=sidePrism([
    ['l',[[PF-2,BED],[t+1.2-run,BED]]], ['l',[[t+1.2-run,BED],[t+1.2,BED+9]]],
    ['l',[[t+1.2,BED+9],[t+1.2,3]]], ['b',[[t+1.2,3],[t+1.2,9.4],[t-6.4,9.4],[t-6.4,3.5]]],
    ['b',[[t-6.4,3.5],[t-7,-4.8],[t-11-d*.3,-5.5],[t-17-d,-5.5]]],
    ['b',[[t-17-d,-5.5],[PF+4+d*.25,-5.5],[PF,2],[PF,16]]],
    ['l',[[PF,16],[PF-2,16]]], ['l',[[PF-2,16],[PF-2,BED]]],
  ]);
  const pts: V3[]=[[-10.5,PF-2,-18],[-10.4,PF+2,-18],[-8.4,PF+12+d*.3,-18],[-6.6,t-13,-18],[-5.8,t-5.8,-18]];
  const right=pts.toReversed().map(([x,y,z]): V3=>[-x,y,z]);
  const plan=prism(assembleWire([interpolate(pts,[0,1,0],[0,1,0]),
    makeThreePointArc(pts.at(-1)!,[0,t,-18],right[0]), interpolate(right,[0,-1,0],[0,-1,0]),
    makeLine(right.at(-1)!,pts[0])]),[0,0,60]);
  return filletWhere(side.intersect(plan),2.4,b=>b.zMax>=BED+.02 && b.yMax>=PF+.3,'Horn arm');
}
export function buildHook(p: AccessoryParams, kind: HookKind='j', reach=p.reach) {
  validateAccessorySelection(p);
  if(!Number.isFinite(reach)||reach<REACH_RANGE.min||reach>REACH_RANGE.max)
    throw new Error('Reach outside supported 35..55 mm profile construction');
  const arm=kind==='j'?jArm(reach):kind==='horn'?hornArm(reach):softArm(reach);
  return hookBase(p.fits.dovetail).fuse(arm).translate([0,p.DY,0]);
}

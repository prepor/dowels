// Independent workers: one named build/mating gate per call, no geometry duplicated from shared features.
import { mkdirSync, writeFileSync } from 'node:fs';
import { loadavg } from 'node:os';
import { initOcct } from '../../lib/occt.ts';
import { box, countTopo, intervals, isValid, moved, overlap, ray, volume } from '../../lib/geom.ts';
import { stepBytes } from '../../lib/export.ts';
import { selectedTongueAllowance } from './interface.ts';
import { hookClampParams } from '../hookClamp/params.ts';
import { buildFront, buildCover } from '../hookClamp/parts.ts';
import { accessoryParams } from './params.ts';
import type { HookKind } from './params.ts';
import { buildHook } from './hooks.ts';
import { buildRingHolder, ringSolid } from './ring.ts';
import { hookBase } from './interface.ts';
import { accessoryMating } from './mating.ts';
import { HOOK_IF, FLANK_NORMAL } from '../../lib/features/constants.ts';
const start=performance.now(),load0=loadavg()[0];
const arg=(k:string,d:string)=>process.argv.includes(k)?process.argv[process.argv.indexOf(k)+1]:d;
const kind=arg('--kind','j'),reach=Number(arg('--reach','35')),rod=Number(arg('--rod','22'));
const itemDiameter=Number(arg('--itemDiameter','35.1')),preload=Number(arg('--preload','.85')),opening=Number(arg('--opening','4'));
const p=accessoryParams(rod,{}, {reach,itemDiameter,bore:itemDiameter-2*preload,mouth:itemDiameter-2*opening});
// the kind and the negative: each one of those this worker builds (anything else would build something else, or nothing)
const KINDS=['j','horn','soft','ring-holder'],NEGATIVES=['tight-ring','wide-plate','low-arm','behind-plate','lift-obstruction','dovetail','thin-root','small-rod'];
const negative=arg('--negative','');
if(kind==='u-holder')throw new Error('The U holder is checked by the shared sweep on its staged body');
if(!KINDS.includes(kind))throw new Error(`--kind ${kind}: ${KINDS.join(', ')}`);
if(negative&&!NEGATIVES.includes(negative))throw new Error(`--negative ${negative}: ${NEGATIVES.join(', ')}`);
await initOcct();
let s=negative==='tight-ring'?hookBase(p.fits.dovetail).fuse(ringSolid(p.bore,p.mouth)).translate([0,p.DY,0]):
  kind==='ring-holder'?buildRingHolder(p):buildHook(p,kind as HookKind);
// (the U holder: the shared sweep, src/sweep.ts --family accessories, on its staged body; never one worker here: above)
if(negative==='wide-plate')s=s.fuse(box([23,4,10],[-11.5,28.3+p.DY,0]));
if(negative==='low-arm')s=s.fuse(box([8,4,1],[-4,29+p.DY,-14.8]));
if(negative==='behind-plate')s=s.fuse(box([2,4,4],[8,25+p.DY,1]));
if(negative==='lift-obstruction')s=s.fuse(box([2,5,80],[7,HOOK_IF.FACE_Y-1+p.DY,-60]));
if(negative==='dovetail')s=buildHook(accessoryParams(rod,{dovetail:-.25},{reach}),kind as HookKind);
if(negative==='thin-root')s=s.cut(box([40,4,2],[-20,HOOK_IF.FLOOR_Y+HOOK_IF.TONGUE_BACK_GAP+p.DY,1]));
const checks:Record<string,{value:number;ok:boolean}>={};
const check=(k:string,v:number,ok:boolean)=>{checks[k]={value:v,ok};};
check('one valid solid',countTopo(s,'SOLID'),isValid(s)&&countTopo(s,'SOLID')===1);
const cp=hookClampParams(rod);
for(const m of accessoryMating(p,s,''))check(m.name.slice(2),m.value,m.ok);
// Actual clamp/cover geometry at the two rod endpoints; shifts through the removal travel exclude only the
// intentional flank press allowance. This is additional to the continuous cross-section proof above.
if(process.argv.includes('--mate')) {
  const front=buildFront(cp),cover=buildCover(cp);
  for(const dy of [.5,2,4]) {
    const hit=overlap(s,moved(cover,[0,dy,0]));
    check(`cover forward clear at ${dy}`,hit,hit<1e-6);
  }
  for(const dz of [0,20,50]) {
    const raised=moved(s,[0,0,dz]),fit=moved(selectedTongueAllowance(p.fits.dovetail),[0,p.DY,dz]);
    const hit=volume(raised.intersect(front).cut(fit))+overlap(raised,cover);
    check(`lift clear at ${dz}`,hit,hit<1e-5);
  }
  const slotX=ray(front,[0,24.8+p.DY,5],[1,0,0]);
  const tipX=intervals(s,[0,24.8+p.DY,5],[20,24.8+p.DY,5]).at(-1)?.[1]??0;
  const gap=(slotX-tipX)*FLANK_NORMAL[0];
  check('measured dovetail gap',gap,Math.abs(gap-p.fits.dovetail)<1e-6);
}
const key=`${kind}-${reach}-d${rod}-b${itemDiameter}-p${preload}-o${opening}${negative?'-'+negative:''}`;
const OUT=process.env.DOWEL_OUT??'out';mkdirSync(`${OUT}/accessories/sweep`,{recursive:true});
writeFileSync(`${OUT}/accessories/sweep/${key}.step`,await stepBytes(s));
const bad=Object.entries(checks).filter(([,v])=>!v.ok);
const required:Record<string,string[]>={
  'small-rod':['moving cover plug clears plate',... [.5,2,4].map(d=>`cover forward clear at ${d}`)],
  'wide-plate':['cover continuous forward path'],'low-arm':['cover continuous forward path'],
  'behind-plate':['lift tongue only behind plate'],
  'lift-obstruction':['lift tongue only behind plate',... [0,20,50].map(d=>`lift clear at ${d}`)],
  dovetail:['measured dovetail gap'],
};
const ok=checks['one valid solid'].ok && (required[negative]?
  required[negative].every(k=>checks[k]&&!checks[k].ok):!bad.length);
const report={kind,reach,rod,itemDiameter,ringReach:p.ring.reach,ringHeight:p.ring.height,bore:p.bore,mouth:p.mouth,checks,negative,ok,seconds:(performance.now()-start)/1000,load:[load0,loadavg()[0]]};
writeFileSync(`${OUT}/accessories/sweep/${key}.json`,JSON.stringify(report,null,2));
console.log(`${ok?'PASS':'FAIL'} ${key}: ${report.seconds.toFixed(2)} s, load ${load0.toFixed(1)} -> ${loadavg()[0].toFixed(1)}`,JSON.stringify(bad));
if(!ok)process.exitCode=1;

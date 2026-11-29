// Registry policy and public production API must agree, including a measured collision just below the boundary.
import { mkdirSync, writeFileSync } from 'node:fs';
import { loadavg } from 'node:os';
import { initOcct } from '../../src/lib/occt.ts';
import { moved, overlap } from '../../src/lib/geom.ts';
import { accessoriesForFits } from '../../src/families/accessories/index.ts';
import { buildHook } from '../../src/families/accessories/hooks.ts';
import { buildSelectedCover, buildSelectedPart } from './production.ts';
import { PLATE, plugClearance } from '../../src/families/accessories/interfaceParams.ts';
const t=performance.now(),load0=loadavg()[0],rod=Number(process.argv[2]),grip=Number(process.argv[3]??'.25');
const family=accessoriesForFits({coverPlugCrush:grip}),p=family.params(rod),gap=plugClearance(p);
if(Math.abs(family.offered.min-(rod-2*gap))>1e-8)throw new Error('Offered rod minimum disagrees with collision boundary');
await initOcct();const hook=buildHook(p,'j'),cover=buildSelectedCover(p),checks=family.mating(p,{'hook-j':hook});
const measured=[.5,2,4].map(dy=>overlap(hook,moved(cover,[0,dy,0])));
let warnings:string[]=[];let error='';
try{const built=buildSelectedPart(p,'j');warnings=built.warnings;built.shape.delete();}catch(e){error=String(e);}
if(gap<-1e-8) {
  if(!error.includes('collision')||!checks.some(c=>!c.ok&&c.name.endsWith('moving cover plug clears plate'))||!measured.every(v=>v>1e-6))
    throw new Error('Actual plug overlap must fail registry, production, and all removal positions');
} else {
  if(error||checks.some(c=>!c.ok)||measured.some(v=>v>1e-6))throw new Error('Non-colliding assembly rejected');
  const warn=gap<PLATE.sideGap-1e-8;
  if(warnings.some(w=>w.includes('plug removal clearance'))!==warn||family.notes(p).warnings.toString().includes('plug removal clearance')!==warn)
    throw new Error('Registry / production clearance warning disagreement');
}
const result={ok:true,rod,grip,gap,offered:family.offered,measured,checks,warnings,error,
  seconds:(performance.now()-t)/1000,load:[load0,loadavg()[0]]};
const OUT=process.env.DOWEL_OUT??'out';mkdirSync(`${OUT}/accessories`,{recursive:true});writeFileSync(`${OUT}/accessories/clearance-${rod}-${grip}.json`,JSON.stringify(result,null,2));
console.log(`PASS clearance Ø${rod} grip ${grip}: ${result.seconds.toFixed(2)} s, load ${result.load}; gap ${gap}`);

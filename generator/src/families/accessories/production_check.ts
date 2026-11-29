// Feed a measured coupon choice into the public production API, including choices outside CAD-qualified screens.
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { loadavg } from 'node:os';
import { initOcct } from '../../lib/occt.ts';
import { printStl, stepBytes } from '../../lib/export.ts';
import { accessoryParams } from './params.ts';
import { buildSelectedPart } from './production.ts';
import { ringLayout } from './ring.ts';
const t=performance.now(),load0=loadavg()[0],kind=process.argv[2],i=Number(process.argv[3]),endpoint=process.argv[4]??'default';
if(!['dovetail','cover-plug','ring'].includes(kind))throw new Error(`production_check.ts ${kind}: dovetail, cover-plug or ring`);
const OUT=process.env.DOWEL_OUT??'out';
const coupon=JSON.parse(readFileSync(`${OUT}/accessories/calibration/${kind}-${endpoint}.json`,'utf8'));
const role=kind==='dovetail'?'tongue':kind==='cover-plug'?'plug':'ring';
const variant=coupon.specimens.filter((r:{role:string})=>r.role===role)[i];
if(!variant)throw new Error('Missing coupon selection');
const chosen=coupon.selected,fit=variant.fit;
const p=accessoryParams(22,{dovetail:fit.dovetail??chosen.dovetail,coverPlugCrush:fit.coverPlugCrush??chosen.coverPlugCrush},
  {itemDiameter:chosen.itemDiameter,bore:fit.bore??chosen.bore,mouth:fit.mouth??chosen.mouth});
if(Object.entries(fit).some(([k,v])=>k in p.fits&&p.fits[k as keyof typeof p.fits]!==v))throw new Error('Selected fit was silently clamped');
await initOcct();
const {shape,warnings}=buildSelectedPart(p,kind==='dovetail'?'j':kind==='cover-plug'?'cover':'ring-holder');
// The former +0.8 root-stress advisory case now exceeds the bounded coupon range (fit_policy_check.ts).
if(kind==='cover-plug'&&i===0&&endpoint==='default') {
  const close=buildSelectedPart(accessoryParams(19.2),'cover');
  if(!close.warnings.some(w=>w.includes('clearance')))throw new Error('Positive sub-budget clearance must be advisory');
  close.shape.delete();
}
if(kind==='ring'&&i!==1&&!warnings.length)throw new Error('Unqualified ring choice has no CAD warning');
if(warnings.some(w=>!w.includes('coupon')||!w.includes('CAD')))throw new Error('Fit warning lost calibration context');
// Hard geometric/assembly negatives remain fatal; CAD-load failure alone is advisory.
for(const bad of [()=>accessoryParams(22,{}, {bore:20,mouth:21}),()=>accessoryParams(22,{dovetail:NaN}),
  ()=>buildSelectedPart(accessoryParams(18), 'j'),
  ()=>buildSelectedPart(accessoryParams(22,{coverPlugCrush:1.8}), 'cover')]) {
  let rejected=false;try{bad();}catch{rejected=true;}
  if(!rejected)throw new Error('Invalid geometry / colliding assembly was accepted');
}
const key=`${kind}-${endpoint}-${i}`,dir=`${OUT}/accessories/production`;mkdirSync(dir,{recursive:true});
const mesh=printStl(shape,kind==='cover-plug'?[-90,0,0]:[0,0,0],{tolerance:.02,angularTolerance:.1});
writeFileSync(`${dir}/${key}.step`,await stepBytes(shape));writeFileSync(`${dir}/${key}.stl`,mesh.bytes);
const record={kind,endpoint,fit,params:p,warnings,ringY:kind==='ring'?ringLayout(p.bore,p.mouth,p.ring.extension,p.ring.section).oy+p.DY:null,
  seconds:(performance.now()-t)/1000,load:[load0,loadavg()[0]],ok:true};
writeFileSync(`${dir}/${key}.json`,JSON.stringify(record,null,2));
console.log(`PASS production selection ${key}: ${record.seconds.toFixed(2)} s, load ${record.load}; ${warnings.join(' ')}`);

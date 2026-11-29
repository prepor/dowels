// Range negatives use the public parameter API and deliberately bypass it to exercise both mating entrypoints.
import { mkdirSync, writeFileSync } from 'node:fs';
import { loadavg } from 'node:os';
import { initOcct } from '../../src/lib/occt.ts';
import { accessoryParams } from '../../src/families/accessories/params.ts';
import { CALIBRATED_FITS, CALIBRATION_SEEDS, FIT_OFFSETS } from '../../src/families/accessories/calibrationParams.ts';
import { ringGripShift } from '../../src/families/accessories/holderParams.ts';
import { buildRingHolder } from '../../src/families/accessories/ring.ts';
import { buildUHolder } from '../../src/families/accessories/uHolder.ts';
import { buildHook } from '../../src/families/accessories/hooks.ts';
import { buildSelectedPart } from './production.ts';
import { accessories } from '../../src/families/accessories/index.ts';
import { selectedTongueAllowance } from '../../src/families/accessories/interface.ts';
const t=performance.now(),load0=loadavg()[0],base=accessoryParams(),seed=CALIBRATION_SEEDS.tight,shift=ringGripShift(seed.itemDiameter);
// the tight seed at its own item (Ø23 since the ring rule): its preload / opening carried relative to the rule
const tight={...seed,preload:seed.preload+shift.preload,opening:seed.opening+shift.opening};
const offset=Math.min(...FIT_OFFSETS)-.001;
const rows:Record<string,string>={};
function rejects(name:string,fn:()=>unknown,reason=/calibration coupon reachable range/) {
  try{fn();}catch(e){if(reason.test(String(e))){rows[name]=String(e);return;}throw e;}
  throw new Error(`${name} was accepted`);
}
for(const value of [-1.7,-5,.8,6])rejects(`dovetail ${value}`,()=>accessoryParams(22,{dovetail:value}));
for(const value of [1.3,1.6,1.8])rejects(`plug ${value}`,()=>accessoryParams(22,{coverPlugCrush:value}));
rejects('ring past tight bore',()=>accessoryParams(22,{},
  {itemDiameter:tight.itemDiameter,bore:tight.itemDiameter-2*tight.preload+2*offset,mouth:tight.itemDiameter-2*tight.opening}));
rejects('ring past tight mouth',()=>accessoryParams(22,{},
  {itemDiameter:tight.itemDiameter,bore:tight.itemDiameter-2*tight.preload,mouth:tight.itemDiameter-2*tight.opening+2*offset}));
rejects('8 mm mouth',()=>accessoryParams(22,{}, {mouth:8}));
await initOcct();const shape=buildHook(base,'j');
for(const [name,p] of [
  ['dovetail -5',{...base,fits:{...base.fits,dovetail:-5}}],
  ['plug 1.3',{...base,fits:{...base.fits,coverPlugCrush:1.3}}],
  ['8 mm mouth',{...base,mouth:8}],
] as const) {
  rejects(`production bypass ${name}`,()=>buildSelectedPart(p,'j'));
  rejects(`registry bypass ${name}`,()=>accessories.mating(p,{'hook-j':shape}));
  rejects(`hook builder bypass ${name}`,()=>buildHook(p,'j'));
  rejects(`Ring builder bypass ${name}`,()=>buildRingHolder(p));
  rejects(`U builder bypass ${name}`,()=>buildUHolder(p));
}
rejects('unbounded tongue allowance',()=>selectedTongueAllowance(-5));
// Every endpoint is accepted by params; the 54 exported production choices are checked separately.
for(const dovetail of Object.values(CALIBRATED_FITS.dovetail))accessoryParams(22,{dovetail});
for(const coverPlugCrush of Object.values(CALIBRATED_FITS.coverPlugCrush))accessoryParams(22,{coverPlugCrush});
for(const preload of Object.values(CALIBRATED_FITS.preload))for(const opening of Object.values(CALIBRATED_FITS.opening))
  accessoryParams(22,{}, {bore:base.itemDiameter-2*preload,mouth:base.itemDiameter-2*opening});
const result={ok:true,limits:CALIBRATED_FITS,negatives:rows,seconds:(performance.now()-t)/1000,load:[load0,loadavg()[0]]};
const OUT=process.env.DOWEL_OUT??'out';mkdirSync(`${OUT}/accessories`,{recursive:true});writeFileSync(`${OUT}/accessories/fit-policy.json`,JSON.stringify(result,null,2));
console.log(`PASS bounded calibration fits: ${result.seconds.toFixed(2)} s, load ${result.load}; ${Object.keys(rows).length} negatives`);

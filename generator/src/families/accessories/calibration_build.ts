import { mkdirSync, writeFileSync } from 'node:fs';
import { loadavg } from 'node:os';
import { makeCompound } from 'replicad';
import type { Shape3D } from 'replicad';
import { initOcct } from '../../lib/occt.ts';
import { bounds, countTopo, isValid, volume } from '../../lib/geom.ts';
import { printStl, stepBytes } from '../../lib/export.ts';
import { CALIBRATION_SEEDS } from './calibrationParams.ts';
import { ringGripShift } from './holderParams.ts';
import { accessoryParams } from './params.ts';
import { calibrationParts } from './calibration.ts';
import type { CalibrationKind } from './calibration.ts';
const t=performance.now(),load0=loadavg()[0],kind=process.argv[2] as CalibrationKind;
if(!['dovetail','cover-plug','ring'].includes(kind))throw new Error(`calibration_build.ts ${kind}: dovetail, cover-plug or ring`);
const endpoint=process.argv[3]??'default';
const group=process.argv[4]===undefined?undefined:Number(process.argv[4]);
if(group!==undefined&&(kind!=='ring'||![0,1,2].includes(group)))throw new Error('Invalid calibration specimen group');
const seed=CALIBRATION_SEEDS[endpoint as keyof typeof CALIBRATION_SEEDS];
if(!seed)throw new Error('Unknown calibration seed');
// the seed's preload / opening are at the full section; at its item they are carried relative to the rule
const shift=ringGripShift(seed.itemDiameter);
const p=accessoryParams(22,{dovetail:seed.dovetail,coverPlugCrush:seed.coverPlugCrush},
  {itemDiameter:seed.itemDiameter,bore:seed.itemDiameter-2*(seed.preload+shift.preload),mouth:seed.itemDiameter-2*(seed.opening+shift.opening)});
await initOcct();
const specimens=calibrationParts(p,kind,group===undefined?undefined:[2*group,2*group+1]),dir=`${process.env.DOWEL_OUT??'out'}/accessories/calibration`;
mkdirSync(dir,{recursive:true});
for(const {shape,role,notches} of specimens) {
  if(!isValid(shape)||countTopo(shape,'SOLID')!==1||Math.abs(bounds(shape,true).zMin)>1e-6)
    throw new Error(`${kind} ${role} ${notches}: specimen invalid, disconnected, or off the bed`);
}
const s=makeCompound(specimens.map(q=>q.shape.clone())) as Shape3D;
const mesh=printStl(s,[0,0,0],{tolerance:.02,angularTolerance:.1}),key=`${kind}-${endpoint}${group===undefined?'':'-group-'+group}`;
writeFileSync(`${dir}/${key}.step`,await stepBytes(s));writeFileSync(`${dir}/${key}.stl`,mesh.bytes);
const record={kind,endpoint,group,solids:specimens.length,translation:mesh.translation,
  selected:{dovetail:p.fits.dovetail,coverPlugCrush:p.fits.coverPlugCrush,bore:p.bore,mouth:p.mouth,itemDiameter:p.itemDiameter},
  specimens:specimens.map(({shape,...row})=>({...row,volume:volume(shape),bounds:bounds(shape,true)})),
  seconds:(performance.now()-t)/1000,load:[load0,loadavg()[0]]};
writeFileSync(`${dir}/${key}.json`,JSON.stringify(record,null,2));
console.log(`PASS calibration ${key}: ${record.seconds.toFixed(2)} s, load ${load0.toFixed(1)} -> ${loadavg()[0].toFixed(1)}`);

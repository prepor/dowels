// CAD-screen advisories, geometry rejection and frozen historical coupons at selected-fit endpoints.
import { loadavg } from 'node:os';
import { initOcct } from '../../lib/occt.ts';
import { isValid, countTopo, volume, bounds } from '../../lib/geom.ts';
import { accessoryParams, ringRangeReason, rootStress } from './params.ts';
import { fitCouponParts, ringCouponParts } from './coupons.ts';
const start=performance.now(),load0=loadavg()[0],which=process.argv[2];
// exactly one of the three: any other name (or none: at(-1) was the script's own path) checked the zero endpoint under it
if(process.argv.length!==3||!['tight','zero','ring-holder'].includes(which))throw new Error(`controls.ts ${process.argv.slice(2).join(' ')||'(nothing)'}: one of tight, zero, ring-holder`);
function valid(parts:ReturnType<typeof fitCouponParts>) {
  if(parts.some(s=>!isValid(s)||countTopo(s,'SOLID')!==1))throw new Error('Coupon endpoint is not one valid solid per specimen');
}
function frozen(parts:ReturnType<typeof fitCouponParts>,reference:ReturnType<typeof fitCouponParts>) {
  valid(parts);
  for(let i=0;i<parts.length;i++) {
    const a=parts[i],b=reference[i];
    // The default historical shape has its own source parity gate. Here detect any selected-fit drift
    // using exact mass and optimal bounds, avoiding the known coincident-spline boolean failure.
    const ab=bounds(a,true),bb=bounds(b,true);
    if(Math.abs(volume(a)-volume(b))>1e-6||Object.keys(ab).some(k=>Math.abs(ab[k as keyof typeof ab]-bb[k as keyof typeof bb])>1e-8))
      throw new Error(`Historical specimen ${i} changes with selected fit`);
  }
}
// The original loose/tight rings must still trigger CAD advisories, and 57 mm must exceed the root screen.
if(!ringRangeReason(35.5,32.9,35.1)||!ringRangeReason(33.2,26.9,35.1)||!ringRangeReason(NaN,27.1,35.1)
  ||rootStress(57).stressMPa<=7)throw new Error('CAD screen failed to flag its negative');
for(const reach of [34,56,NaN]) {
  let rejected=false;try{accessoryParams(22,{}, {reach});}catch{rejected=true;}
  if(!rejected)throw new Error('Reach outside offered range accepted');
}
await initOcct();
if(which==='ring-holder') {
  const reference=ringCouponParts(accessoryParams());
  for(const [bore,mouth,itemDiameter] of [[33.3,27,35],[33.6,27.3,35.2]])frozen(ringCouponParts(accessoryParams(22,{}, {bore,mouth,itemDiameter})),reference);
}else {
  const dovetail=which==='tight'?-.85:0;
  for(const second of [false,true])frozen(fitCouponParts(accessoryParams(22,{dovetail,coverPlugCrush:which==='tight'?.45:.1}),second),
    fitCouponParts(accessoryParams(),second));
}
console.log(`PASS coupon controls ${which}: ${((performance.now()-start)/1000).toFixed(2)} s, load ${load0.toFixed(1)} -> ${loadavg()[0].toFixed(1)}`);

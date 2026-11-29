import { countTopo, isValid } from '../../src/lib/geom.ts';
import { buildCover } from '../../src/families/hookClamp/parts.ts';
import { selectedClampParams } from '../../src/families/accessories/selectedFits.ts';
import { buildHook } from '../../src/families/accessories/hooks.ts';
import { buildRingHolder } from '../../src/families/accessories/ring.ts';
import { buildUHolder } from '../../src/families/accessories/uHolder.ts';
import { accessoryMating } from '../../src/families/accessories/mating.ts';
import { plugClearance } from '../../src/families/accessories/interfaceParams.ts';
import { validateAccessorySelection } from '../../src/families/accessories/params.ts';
import type { AccessoryParams, HookKind } from '../../src/families/accessories/params.ts';

/** The hook clamp's cover at the selected (bounded) fits: the hook-clamp family's own buildCover, which
 *  carries the selected grip and, from 0.50, the plug webs. */
export function buildSelectedCover(p:AccessoryParams) {
  validateAccessorySelection(p);
  return buildCover(selectedClampParams(p.D,p.fits));
}
/** Printable production entrypoint: calibrated-fit warnings are advisory; geometry/assembly failures are fatal. */
export function buildSelectedPart(p:AccessoryParams,kind:HookKind|'ring-holder'|'u-holder'|'cover') {
  validateAccessorySelection(p);
  const plugGap=plugClearance(p);
  if(plugGap<-1e-8)throw new Error('Cover plug / back-plate collision during removal; increase rod diameter');
  const warnings=[...p.warnings];
  const shape=kind==='ring-holder'?buildRingHolder(p):kind==='u-holder'?buildUHolder(p):kind==='cover'?buildSelectedCover(p):buildHook(p,kind);
  if(!isValid(shape)||countTopo(shape,'SOLID')!==1)throw new Error('Selected fit produces invalid or disconnected production geometry');
  if(kind!=='cover') {
    const bad=accessoryMating(p,shape,kind).filter(c=>!c.ok);
    if(bad.length)throw new Error(`Selected fit cannot assemble: ${bad.map(c=>c.name).join(', ')}`);
  }
  return {shape,warnings};
}

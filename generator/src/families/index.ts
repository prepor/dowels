// The registry: every family the generator builds; build.ts, sweep.ts, the parity harness and the generator page pick
// it up from here.
import type { Family } from '../lib/family.ts';
import { band } from './band/index.ts';
import { hookClamp } from './hookClamp/index.ts';
import { rail } from './rail/index.ts';
import { frame } from './frame/index.ts';
import { nutCoupon } from './nutCoupon/index.ts';
import { accessories } from './accessories/index.ts';
import { calibration } from './calibration/index.ts';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const FAMILIES: Family<any>[] = [band, hookClamp, rail, frame, nutCoupon, accessories, calibration];

export function family(id: string): Family<any> {   // eslint-disable-line @typescript-eslint/no-explicit-any
  const f = FAMILIES.find((x) => x.id === id);
  if (!f) throw new Error(`unknown family ${id} (${FAMILIES.map((x) => x.id).join(', ')})`);
  return f;
}

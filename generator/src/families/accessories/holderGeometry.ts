import type { Shape3D } from 'replicad';
import { bounds, box, intervals, ray } from '../../lib/geom.ts';
import { mate } from '../../lib/family.ts';
import type { AccessoryParams } from './params.ts';
import { ringLayout } from './ring.ts';
import { uReach } from './holderParams.ts';

/** Measure requested dimensions on the actual part. The default probes remain separately pinned by parity. */
export function holderGeometry(p: AccessoryParams, s: Shape3D, code: string) {
  if (code !== 'u-holder' && code !== 'ring-holder') return [];
  const pf = 32.3 + p.DY;
  const head = s.intersect(box([300, 300, 100], [-150, pf + .01, -30]));
  const bb = bounds(head, true);
  const measured: [string, number, number][] = [['bed', bb.zMin, -14]];
  if (code === 'u-holder') {
    const d = p.u, back = pf + d.standOff, y0 = back + 12, y1 = y0 + d.pocketDepth;
    const z = -14 + d.height / 2;
    const across = (y: number) => ray(s, [0, y, z], [1, 0, 0], 100) + ray(s, [0, y, z], [-1, 0, 0], 100);
    const x = ((d.mouthGap / 2 + 3.25) + (d.pocketWidth / 2 - 6)) / 2;
    const along = intervals(s, [x, 0, z], [x, 250, z]);
    const gaps = along.slice(1).map((iv, i) => iv[0] - along[i][1]);
    const rear = intervals(s, [11.5, pf, z], [11.5, 250, z])[0]?.[0] ?? NaN;
    measured.push(['pocket width', across((y0 + y1) / 2), d.pocketWidth],
      ['mouth gap', across(y1 + 3.25), d.mouthGap], ['pocket depth', Math.max(...gaps), d.pocketDepth],
      ['stand-off', rear, d.standOff], ['height', bb.zMax - bb.zMin, d.height],
      ['derived reach', bb.yMax - pf, uReach(d)]);
  } else {
    const d = ringLayout(p.bore, p.mouth, p.ring.extension, p.ring.section), z = -14 + p.ring.height / 2;
    measured.push(['bore', 2 * ray(s, [0, d.oy + p.DY, z], [1, 0, 0], 100), p.bore],
      ['throat', 2 * ray(s, [0, d.cb[1] + p.DY, z], [1, 0, 0], 100), p.mouth],
      ['ring height', bb.zMax - bb.zMin, p.ring.height]);
    // The back of the circular bore lies on the symmetry plane; the measured bore radius locates its axis.
    const back = ray(s, [0, d.oy + p.DY, z], [0, -1, 0], 100);
    measured.push(['axis reach', d.oy + p.DY - back + p.bore / 2 - pf, p.ring.reach]);
  }
  return measured.map(([name, value, expected]) => mate(`${code}: requested ${name}`, value,
    Math.abs(value - expected) < .01, `${expected.toFixed(3)} mm ±0.01`));
}

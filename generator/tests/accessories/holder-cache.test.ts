// Regression for the former dimension-blind staged cache: leave a default body, then request another pocket.
// The default's stages are prepared here into one run cache; each other-dimension request is then built from that
// same cache in its own process, all at once (one U build each), and must come out at its own dimensions, while the
// cached default body must fail that request's dimension check.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { initOcct } from '../../src/lib/occt.ts';
import { runCache } from '../../src/lib/family.ts';
import { accessories } from '../../src/families/accessories/index.ts';
import { holderGeometry } from '../../src/families/accessories/holderGeometry.ts';

const VARIANTS = [{ pocketWidth: 69 }, { mouthGap: 41 }, { pocketDepth: 99 }, { standOff: 5.7 }, { height: 16 }];
const start = performance.now();
const child = process.argv.indexOf('--variant');
if (child > 0 && !VARIANTS[Number(process.argv[child + 1])]) { console.error(`--variant ${process.argv[child + 1]}: 0 .. ${VARIANTS.length - 1}`); process.exit(1); }
await initOcct();
const spec = accessories.parts.find((x) => x.code === 'u-holder')!;
if (child > 0) {
  // one request against the shared run cache the parent left (its default stages)
  runCache.dir = process.argv[child + 2];
  const options = VARIANTS[Number(process.argv[child + 1])];
  const wrong = spec.build(accessories.params(22, {}, {}));            // the cached default body
  const p = accessories.params(22, {}, { ...options });
  const s = spec.build(p);
  const bad = holderGeometry(p, s, spec.code).filter((r) => !r.ok);
  if (bad.length) throw new Error(`Default cache reused for ${JSON.stringify(options)}: ${JSON.stringify(bad)}`);
  if (!holderGeometry(p, wrong, spec.code).some((r) => !r.ok)) throw new Error(`Wrong cached shape not detected for ${JSON.stringify(options)}`);
  console.log(`PASS ${JSON.stringify(options)}: built at its dimensions; the cached default body caught (${((performance.now() - start) / 1000).toFixed(2)} s)`);
  process.exit(0);
}
runCache.dir = mkdtempSync(join(tmpdir(), 'holder-cache-'));
try {
  for (const stage of ['u-holder-right', 'u-holder-cavities', 'u-holder-body']) accessories.sweep!.prepare!(22, stage);
  const t = performance.now();
  const runs = VARIANTS.map((_, i) => new Promise<[number, string]>((resolve) => {
    const c = spawn(process.execPath, [...process.execArgv, process.argv[1], '--variant', String(i), runCache.dir], { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '';
    c.stdout.on('data', (d) => (out += d)); c.stderr.on('data', (d) => (out += d));
    c.on('close', (code) => resolve([code ?? 1, out.trim()]));
  }));
  const results = await Promise.all(runs);
  for (const [, out] of results) console.log(out.split('\n').slice(-3).join('\n'));
  const failed = results.filter(([code]) => code !== 0);
  if (failed.length) throw new Error(`${failed.length} of ${VARIANTS.length} cache requests failed`);
  console.log(`PASS U cache retains dimensions; substituted default body caught: stages ${((t - start) / 1000).toFixed(2)} s, `
    + `${VARIANTS.length} requests at once ${((performance.now() - t) / 1000).toFixed(2)} s (${((performance.now() - start) / 1000).toFixed(2)} s)`);
} finally {
  rmSync(runCache.dir, { recursive: true }); runCache.dir = '';
}

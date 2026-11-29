// The shared build's orchestration against its own failures (src/build.ts), every run of check.sh: the real build of a
// one-part family (the nut coupon) into a scratch out/, three ways at once:
//   clean                     must pass (the control)
//   signal after its record   the part process writes a successful record, then dies by SIGTERM: must FAIL (a record
//                             proves nothing when the process did not finish)
//   exit 0 without a record   must FAIL
//   node --import ./deps.mjs src/buildNegatives.ts
import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { loadavg, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const T0 = performance.now(), load0 = loadavg()[0];
const HERE = dirname(fileURLToPath(import.meta.url));
const CODE = 'nut-coupon/nut-pocket-coupon';
const cases = [{ name: 'clean', inject: '', pass: true },
  { name: 'signal after its record', inject: `signal-after-record:${CODE}`, pass: false },
  { name: 'exit 0 without a record', inject: `exit-before-record:${CODE}`, pass: false }];

const run = (inject: string) => new Promise<{ code: number | null; out: string; dir: string }>((done) => {
  const dir = mkdtempSync(join(tmpdir(), 'dowel-build-negative-'));
  const c = spawn(process.execPath, [...process.execArgv, join(HERE, 'build.ts'), '--family', 'nut-coupon', '--out', dir],
    { env: { ...process.env, DOWEL_BUILD_INJECT: inject }, stdio: ['ignore', 'pipe', 'pipe'] });
  let out = '';
  c.stdout.on('data', (b) => (out += b)); c.stderr.on('data', (b) => (out += b));
  c.on('close', (code) => done({ code, out, dir }));
});

let failed = 0;
const results = await Promise.all(cases.map(async (k) => ({ k, r: await run(k.inject) })));
for (const { k, r } of results) {
  let rec: { ok?: boolean; error?: string } = {};
  try { rec = JSON.parse(readFileSync(join(r.dir, 'nut-coupon', 'build.json'), 'utf8')).parts['nut-pocket-coupon']; }
  catch { rec = { ok: false, error: 'no build.json' }; }
  rmSync(r.dir, { recursive: true, force: true });
  const ok = k.pass ? r.code === 0 && rec.ok === true : r.code !== 0 && rec.ok === false;
  if (!ok) failed++;
  console.log(`${ok ? 'PASS' : 'FAIL'} build orchestration, ${k.name}: exit ${r.code}, part ${rec.ok ? 'ok' : `failed (${rec.error})`}`
    + ` (must ${k.pass ? 'pass' : 'fail'})${ok ? '' : `\n${r.out.slice(-800)}`}`);
}
console.log(`${failed ? 'FAIL' : 'PASS'} build orchestration negatives: ${cases.length - failed} of ${cases.length} `
  + `(${((performance.now() - T0) / 1000).toFixed(1)} s, load ${load0.toFixed(1)} -> ${loadavg()[0].toFixed(1)})`);
process.exitCode = failed ? 1 : 0;

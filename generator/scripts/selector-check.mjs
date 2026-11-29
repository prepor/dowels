// Verify that every script taking a selector refuses unknown names and empty selections with a non-zero exit,
// and that --full only comes from a script's own --full argument (never an inherited FULL env var).
//   node --import ./deps.mjs scripts/selector-check.mjs scripts     (run from generator/; scripts/check.sh runs it)
import { spawn } from 'node:child_process';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const T0 = performance.now(), GEN = resolve(fileURLToPath(new URL('..', import.meta.url))), ROOT = join(GEN, '..');
const NODE = [process.execPath, '--import', './deps.mjs'];
const SETS = {
  scripts: () => [
    ['smoke.mjs --check nope', GEN, [...NODE, 'demo/smoke.mjs', '--check', 'nope'], /no such check: "nope"/],
    ['smoke.mjs --group nope', GEN, [...NODE, 'demo/smoke.mjs', '--group', 'nope'], /no such group: "nope"/],
    ['smoke.mjs --check (empty)', GEN, [...NODE, 'demo/smoke.mjs', '--check', ''], /no such check: ""/],
    ['sitecheck.mjs whole --only nope', GEN, [...NODE, 'demo/sitecheck.mjs', 'whole', GEN, '--part', '1', '--only', 'nope'], /--only nope: up, deleted/],
    ['sitecheck.mjs whole --part 2 --only mutant (no such visit in part 2)', GEN, [...NODE, 'demo/sitecheck.mjs', 'whole', GEN, '--part', '2', '--only', 'mutant'], /selects no visit/],
    ['sitecheck.mjs nope (a mode)', GEN, [...NODE, 'demo/sitecheck.mjs', 'nope'], /usage: sitecheck\.mjs/],
    ['sweep.ts --family nope', GEN, [...NODE, 'src/sweep.ts', '--family', 'nope'], /unknown family nope/],
    ['sweep.ts --half nope', GEN, [...NODE, 'src/sweep.ts', '--family', 'band', '--half', 'nope'], /--half nope/],
    ['sweep.ts --rods (empty)', GEN, [...NODE, 'src/sweep.ts', '--family', 'band', '--rods', ''], /--rods : rod diameters/],
    ['sweep.ts --slice 3/2', GEN, [...NODE, 'src/sweep.ts', '--family', 'rail', '--half', 'negatives', '--slice', '3/2'], /--slice 3\/2/],
    ['build.ts --family nope', GEN, [...NODE, 'src/build.ts', '--family', 'nope'], /unknown family nope/],
    ['build.ts --prepare accessories/not_a_stage', GEN, [...NODE, 'src/build.ts', '--prepare', 'accessories/not_a_stage'], /not a stage of accessories/],
    ['build.ts --prepare accessories (no stage)', GEN, [...NODE, 'src/build.ts', '--prepare', 'accessories'], /not a stage of accessories/],
    ['build.ts --prepare rail/a_stage (rail has none)', GEN, [...NODE, 'src/build.ts', '--prepare', 'rail/a_stage'], /rail has no stages/],
    ['build.ts --part band/not_a_part', GEN, [...NODE, 'src/build.ts', '--part', 'band/not_a_part'], /FAIL band not_a_part/],
    ['holder-cache.test.ts --variant 99', GEN, [...NODE, 'tests/accessories/holder-cache.test.ts', '--variant', '99', '/nonexistent'], /--variant 99: 0 \.\. 4/],
    ['check-full.sh <a pattern no job has>', ROOT, ['sh', 'check-full.sh', 'no-job-is-called-this'], /no job's label contains/],
    ['scripts/lib.sh with FULL=--full inherited', GEN, ['sh', '-c', '. ./scripts/lib.sh; echo "full mode: [$FULL]"'], /full mode: \[\]\s*$/, { FULL: '--full' }, 0],
    ['scripts/lib.sh with --full given', GEN, ['sh', '-c', '. ./scripts/lib.sh; echo "full mode: [$FULL]"', 'sh', '--full'], /full mode: \[--full\]\s*$/, {}, 0],
    ['../web/lib.sh with FULL=--full inherited', join(ROOT, 'web'), ['sh', '-c', '. ./lib.sh; echo "full mode: [$FULL]"'], /full mode: \[\]\s*$/, { FULL: '--full' }, 0],
  ],
};

const set = process.argv[2];
if (!SETS[set]) { console.log(`selector-check.mjs ${set ?? ''}: choose ${Object.keys(SETS).join(' or ')}`); process.exit(2); }

const run = (cwd, cmd, env = {}) => new Promise((ok) => {
  const t = performance.now(), p = spawn(cmd[0], cmd.slice(1), { cwd, env: { ...process.env, ...env } });
  let out = '';
  p.stdout.on('data', (b) => { out += b; }); p.stderr.on('data', (b) => { out += b; });
  p.on('close', (code) => ok({ code, out, s: (performance.now() - t) / 1000 }));
});

const cases = SETS[set]();
const got = await Promise.all(cases.map(([, cwd, cmd, , env]) => run(cwd, cmd, env)));
let good = true;
cases.forEach(([label, , , want, , wantCode], i) => {
  const r = got[i], last = r.out.trim().split('\n').filter((l) => !/^\s+at |^Node\.js|^\s*\^+\s*$/.test(l)).pop() ?? '';
  const pass = (wantCode === 0 ? r.code === 0 : r.code !== 0) && want.test(r.out);
  good &&= pass;
  console.log(`    ${pass ? 'ok  ' : 'FAIL'} ${label}: exit ${r.code}, ${pass ? 'as required' : 'NOT as required'} (${last.slice(0, 120)}) (${r.s.toFixed(1)} s)`);
});
console.log(`selectors (${set}): ${good ? 'OK' : 'FAIL'}: ${cases.length} cases (${((performance.now() - T0) / 1000).toFixed(1)} s)`);
process.exit(good ? 0 : 1);

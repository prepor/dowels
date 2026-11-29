// Every check script and wrapper that takes a selector (a name of gates, checks, visits, rods, slices, parts, an
// endpoint, a pattern) refuses a name it does not know and a selection that runs nothing, with a non-zero exit: "0
// checks ran" is never a pass. A run of a subset says so in its verdict line, and writes no committed record (the two
// holder audits: scripts/records.py's selection, self-tested on every run of theirs). The full mode comes from a
// script's own --full argument only, never from an inherited FULL (lib.sh, ../web/lib.sh). Each case runs the real
// script, which refuses before any heavy work; each prints its time.
//   node --import ./deps.mjs selector_check.mjs scripts     (check.sh: Node and plain Python only)
//   node --import ./deps.mjs selector_check.mjs parity      (parity.sh: the FreeCAD scripts' and workers' selectors,
//                                                            mesh.py with the parity venv)
//   node --import ./deps.mjs selector_check.mjs web         (../web/check.sh: the hero tools, in the site's venv)
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DEPS } from './deps.mjs';

const T0 = performance.now(), GEN = resolve(fileURLToPath(new URL('.', import.meta.url))), ROOT = join(GEN, '..');
const FC = '/Applications/FreeCAD.app/Contents/Resources/bin/python', PY = join(DEPS, 'venv', 'bin', 'python');
const NODE = [process.execPath, '--import', './deps.mjs'];
const ACC = 'src/families/accessories/';   // (A/ in the cases below)
// a calibration record of two specimens (one group), for calibration_check.py's --group: a folder of this check's own,
// removed at its end
const scratch = [];
const calibrationOut = () => {
  const d = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-selectors-'));
  scratch.push(d);
  mkdirSync(join(d, 'accessories', 'calibration'), { recursive: true });
  writeFileSync(join(d, 'accessories', 'calibration', 'ring-default.json'), JSON.stringify({ specimens: [{}, {}] }));
  return d;
};
const SETS = {
  scripts: () => [
    ['u_holder_check.py --gates not_a_gate', ROOT, ['python3', '-B', 'scripts/u_holder_check.py', '--gates', 'not_a_gate'], /not a gate: 'not_a_gate'/],
    ['u_holder_check.py --gates (empty)', ROOT, ['python3', '-B', 'scripts/u_holder_check.py', '--gates', ''], /--gates \(nothing\)/],
    ['ring_holder_check.py --gates not_a_gate', ROOT, ['python3', '-B', 'scripts/ring_holder_check.py', '--gates', 'not_a_gate'], /not a gate: 'not_a_gate'/],
    ['ring_holder_check.py --gates (no value)', ROOT, ['python3', '-B', 'scripts/ring_holder_check.py', '--gates'], /--gates \(nothing\)/],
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
    ['run.py nope (a group)', GEN, ['python3', '-B', 'src/families/accessories/run.py', 'nope'], /choose build, parity/],
    ['run.py --endpoint nope', GEN, ['python3', '-B', 'src/families/accessories/run.py', 'calibration-fits', '--endpoint', 'nope'], /--endpoint 'nope'/],
    ['check-full.sh <a pattern no job has>', ROOT, ['sh', 'check-full.sh', 'no-job-is-called-this'], /no job's label contains/],
    ['lib.sh with FULL=--full inherited', GEN, ['sh', '-c', '. ./lib.sh; echo "full mode: [$FULL]"'], /full mode: \[\]\s*$/, { FULL: '--full' }, 0],
    ['lib.sh with --full given', GEN, ['sh', '-c', '. ./lib.sh; echo "full mode: [$FULL]"', 'sh', '--full'], /full mode: \[--full\]\s*$/, {}, 0],
    ['../web/lib.sh with FULL=--full inherited', join(ROOT, 'web'), ['sh', '-c', '. ./lib.sh; echo "full mode: [$FULL]"'], /full mode: \[\]\s*$/, { FULL: '--full' }, 0],
    ['build.ts --prepare accessories/not_a_stage', GEN, [...NODE, 'src/build.ts', '--prepare', 'accessories/not_a_stage'], /not a stage of accessories/],
    ['build.ts --prepare accessories (no stage)', GEN, [...NODE, 'src/build.ts', '--prepare', 'accessories'], /not a stage of accessories/],
    ['build.ts --prepare rail/a_stage (rail has none)', GEN, [...NODE, 'src/build.ts', '--prepare', 'rail/a_stage'], /rail has no stages/],
    ['build.ts --part band/not_a_part', GEN, [...NODE, 'src/build.ts', '--part', 'band/not_a_part'], /FAIL band not_a_part/],
    ['accessories sweep.ts --kind not_a_kind', GEN, [...NODE, 'A/sweep.ts', '--kind', 'not_a_kind'], /--kind not_a_kind: j, horn/],
    ['accessories sweep.ts --negative not_a_negative', GEN, [...NODE, 'A/sweep.ts', '--negative', 'not_a_negative'], /--negative not_a_negative: tight-ring/],
    ['calibration_build.ts not_a_kind', GEN, [...NODE, 'A/calibration_build.ts', 'not_a_kind'], /not_a_kind: dovetail, cover-plug or ring/],
    ['calibration_build.ts ring not_an_endpoint', GEN, [...NODE, 'A/calibration_build.ts', 'ring', 'not_an_endpoint'], /Unknown calibration seed/],
    ['production_check.ts not_a_kind', GEN, [...NODE, 'A/production_check.ts', 'not_a_kind', '0', 'default'], /not_a_kind: dovetail, cover-plug or ring/],
    ['production_check.ts ring 0 not_an_endpoint', GEN, [...NODE, 'A/production_check.ts', 'ring', '0', 'not_an_endpoint'], /ring-not_an_endpoint\.json/],
    ['holder_cache_check.ts --variant 99', GEN, [...NODE, 'A/holder_cache_check.ts', '--variant', '99', '/nonexistent'], /--variant 99: 0 \.\. 4/],
    ['collect.py --families not_a_family', GEN, ['python3', '-B', 'parity/collect.py', '--families', 'not_a_family'], /not a family built/],
    ['timing.mjs --runs 0', GEN, [...NODE, 'demo/timing.mjs', '--runs', '0'], /a whole number of runs/],
    ['controls.ts not_a_control', GEN, [...NODE, 'A/controls.ts', 'not_a_control'], /controls\.ts not_a_control: one of tight, zero, ring-holder/],
    ['controls.ts (nothing)', GEN, [...NODE, 'A/controls.ts'], /controls\.ts \(nothing\): one of tight, zero, ring-holder/],
    ['holder_build.ts (nothing, no --serve)', GEN, [...NODE, 'A/holder_build.ts'], /holder_build\.ts: name a case, or --serve/],
  ],
  parity: () => [
    ['brep.py --family nope', GEN, [FC, '-B', 'parity/brep.py', '--family', 'nope'], /no such family here/],
    ['mesh.py --parts nope', GEN, [PY, '-B', 'parity/mesh.py', '--family', 'band', '--parts', 'nope'], /not a part of band/],
    ['mesh.py --parts (empty)', GEN, [PY, '-B', 'parity/mesh.py', '--family', 'band', '--parts', ''], /not a part of band|--parts  *:/],
    ['mesh.py --merge not_a_tag', GEN, [PY, '-B', 'parity/mesh.py', '--family', 'band', '--merge', 'not_a_tag'], /parity-mesh-not_a_tag\.json/],
    ['brep.py --part not_a_part (a worker)', GEN, [FC, '-B', 'parity/brep.py', '--family', 'band', '--part', 'not_a_part'], /KeyError: 'not_a_part'/],
    ['brep.py --fine-mesh not_a_source (a worker)', GEN, [FC, '-B', 'parity/brep.py', '--family', 'band', '--part', 'band-cap', '--fine-mesh', 'not_a_source'], /--fine-mesh not_a_source: freecad or replicad/],
    ['brep.py --family-negative not_a_negative (a worker)', GEN, [FC, '-B', 'parity/brep.py', '--family', 'accessories', '--family-negative', 'not_a_negative'], /KeyError: 'not_a_negative'|has no attribute 'NEGATIVES'/],
    ['calibration_check.py not_a_key', GEN, [FC, '-B', 'A/calibration_check.py', 'not_a_key'], /not_a_key\.json/],
    ['calibration_check.py ring-default --group 99 (of one group)', GEN, [FC, '-B', 'A/calibration_check.py', 'ring-default', '--group', '99'], /--group 99: 0 \.\. 0/, { DOWEL_OUT: calibrationOut() }],
    ['brep.py --negative band-cap not_a_kind (a worker)', GEN, [FC, '-B', 'parity/brep.py', '--family', 'band', '--negative', 'band-cap', 'not_a_kind'], /--negative band-cap not_a_kind: a part of band, then one of moved, extra/],
    ['holder_check.py (nothing, no --serve)', GEN, [FC, '-B', 'A/holder_check.py'], /holder_check\.py: name a STEP file, or --serve/],
    ['calibration_export.py not_an_endpoint', GEN, [FC, '-B', 'A/calibration_export.py', 'not_an_endpoint'], /ring-not_an_endpoint/],
    ['entry.py <a ring> not_a_case', GEN, [FC, '-B', 'A/entry.py', '/nonexistent.step', 'not_a_case', '1', 'push'], /entry\.py not_a_case push: a case of/],
    ['entry.py <a ring> nominal 1 not_a_direction', GEN, [FC, '-B', 'A/entry.py', '/nonexistent.step', 'nominal', '1', 'not_a_direction'], /a direction push or pull/],
    ['integrate.py --worker not_a_worker', ROOT, [FC, '-B', 'scripts/integrate.py', '--worker', 'not_a_worker', '[]'], /KeyError: 'not_a_worker'/],
    ['wall_clamp_check.py --step-worker not_a_part', ROOT, [FC, '-B', 'scripts/wall_clamp_check.py', '--step-worker', 'not_a_part'], /KeyError: 'not_a_part'/],
    ['accessories_check.py --step-worker not_a_part', ROOT, [FC, '-B', 'scripts/accessories_check.py', '--step-worker', 'not_a_part'], /KeyError: 'not_a_part'/],
  ],
  web: () => [
    ['hero-variants/h2.py not_a_command', join(ROOT, 'web'), ['sh', 'py.sh', 'hero-variants/h2.py', 'not_a_command'], /h2\.py not_a_command: spec, frame/],
    ['hero-variants/capture_variants.py not_a_variant', join(ROOT, 'web'), ['sh', 'py.sh', 'hero-variants/capture_variants.py', 'not_a_variant'], /capture_variants\.py not_a_variant: not a variant/],
    ['hero-variants/variants.py not_a_command', join(ROOT, 'web'), ['sh', 'py.sh', 'hero-variants/variants.py', 'not_a_command'], /variants\.py not_a_command: stats, spec/],
  ],
};
const set = process.argv[2];
if (!SETS[set]) { console.log(`selector_check.mjs ${set ?? ''}: choose ${Object.keys(SETS).join(' or ')}`); process.exit(2); }
/** One case: { code, out, s }. */
const run = (cwd, cmd, env = {}) => new Promise((ok) => {
  const t = performance.now(), p = spawn(cmd[0], cmd.slice(1).map((a) => (a.startsWith('A/') ? ACC + a.slice(2) : a)), { cwd, env: { ...process.env, ...env } });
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
for (const d of scratch) rmSync(d, { recursive: true, force: true });
console.log(`selectors (${set}): ${good ? 'OK' : 'FAIL'}: ${cases.length} cases (${((performance.now() - T0) / 1000).toFixed(1)} s)`);
process.exit(good ? 0 : 1);

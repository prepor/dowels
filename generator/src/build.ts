// Build every part of the chosen families at one rod diameter (Node), guard each, export it:
//   node --import ./deps.mjs src/build.ts [--family band|hook-clamp|all] [--rod 22] [--options '{"n": 7}'] [--out out]
//     [--serial] [--if-stale]
// --options: the family's own parameters (rail C: n, pitch, maxLen), JSON, default the family's defaults.
// Per part: the STEP file in the clamp-local frame (as cad/**/*.step) and the print-pose STL at the FreeCAD part's own
// tessellation (as print/**/*.stl), in out/<family>/; out/<family>/build.json records the audit, the timings, the
// print translation and the datums the parity harness needs. Exits 1 if any part fails its guard.
// Every part builds in its own process (`--part <family>/<code>`), all in parallel: the stage takes its slowest part's
// time, not its slowest family's (the machine is often loaded by other work; AGENTS.md budgets). --serial: one process.
// A family with prepare steps (src/lib/family.ts sweep.prepare: rail C's band support; the U holder's collar,
// cavities and body, the ring coupon's ring groups) runs them first, each stage in its own process, the waves in
// turn, into a run cache its parts read (never one worker for the whole U holder). Each process stops at 30 s (a failed
// part, not a hung stage).
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { cpus, loadavg } from 'node:os';

const T0 = performance.now();
const ms = (t: number) => Math.round((performance.now() - t) * 10) / 10;
const argv = process.argv.slice(2);
const arg = (name: string, dflt: string) => (argv.includes(name) ? argv[argv.indexOf(name) + 1] : dflt);
const HERE = dirname(fileURLToPath(import.meta.url));
// DOWEL_OUT: another out/ (a run beside another, a test): every stage reads and writes there
const OUT = resolve(arg('--out', process.env.DOWEL_OUT ?? join(HERE, '..', 'out')));
const ROD = Number(arg('--rod', '22'));
const OPTIONS = JSON.parse(arg('--options', '{}')) as Record<string, unknown>;
const load0 = loadavg()[0];

const { FAMILIES, family } = await import('./families/index.ts');
const { partsOf, runCache } = await import('./lib/family.ts');
// DOWEL_BUILD_LIMIT_MS: a shorter limit, for the orchestration's own negative (src/families/accessories/runner_check.py)
const PROCESS_LIMIT_MS = Number(process.env.DOWEL_BUILD_LIMIT_MS ?? 30_000);
const which = arg('--family', 'all');
const ids = which === 'all' ? FAMILIES.map((f) => f.id) : which.split(',');
const partFile = (id: string, code: string) => join(OUT, id, `part-${code}.json`);

/** Build, guard and export one part in this process; its record goes to out/<family>/part-<code>.json. */
async function buildOne(id: string, code: string) {
  const f = family(id), p = f.params(ROD, undefined, OPTIONS);
  const spec = partsOf(f, p).find((s) => s.code === code)!;
  const { guardPart } = await import('./lib/guards.ts');
  const { printStl, stepBytes } = await import('./lib/export.ts');
  const dir = join(OUT, id);
  let t = performance.now();
  let rec: Record<string, unknown>;
  try {
    const shape = spec.build(p);
    const buildMs = ms(t);
    const audit = guardPart(`${id} ${code} Ø${ROD}`, shape, spec.volumeRange(p), spec.solids ?? 1, spec.innerShells ?? 0);
    t = performance.now();
    const step = await stepBytes(shape);
    writeFileSync(join(dir, `${code}.step`), step);
    const { bytes: stl, dropped, translation } = printStl(shape, spec.printRotation, spec.mesh, `dowel generator ${code}`,
      spec.pose ?? 'centre');
    writeFileSync(join(dir, `${code}.stl`), stl);
    const exportMs = ms(t);
    rec = { ok: true, build_ms: buildMs, export_ms: exportMs, ...audit, print_rotation: spec.printRotation,
      print_translation: translation, mesh: spec.mesh, step: `${id}/${code}.step`, stl: `${id}/${code}.stl`,
      step_bytes: step.length, stl_bytes: stl.length, stl_triangles: stl.readUInt32LE(80),
      stl_zero_area_triangles_dropped: dropped, freecad: spec.freecad ?? null, parity: spec.parity,
      expected_solids: spec.solids ?? 1, inner_shells: spec.innerShells ?? 0, print_budget: spec.printBudget ?? 'one',
      pose: spec.pose ?? 'centre', ...(spec.feature ? { feature: true } : {}),
      // the params' warnings (the accessories': fits outside the CAD qualification band, the plug clearance)
      ...((p as { warnings?: string[] }).warnings?.length ? { warnings: (p as { warnings: string[] }).warnings } : {}) };
    console.log(`PASS ${id} ${code}: build ${buildMs} ms, export ${exportMs} ms, volume ${audit.volume.toFixed(3)} mm³, `
      + `${audit.faces} faces, ${stl.readUInt32LE(80)} triangles`);
    shape.delete();
  } catch (err) {
    rec = { ok: false, error: String((err as Error).message ?? err) };
    console.log(`FAIL ${id} ${code} Ø${ROD}: ${(err as Error).message ?? err}`);
  }
  // test hooks (src/buildNegatives.ts): exit 0 without a record; die after a successful record. Neither may pass.
  if (process.env.DOWEL_BUILD_INJECT === `exit-before-record:${id}/${code}`) process.exit(0);
  writeFileSync(partFile(id, code), JSON.stringify(rec));
  // test hook (src/buildNegatives.ts): the process dies after its successful record, which must not pass the part
  if (process.env.DOWEL_BUILD_INJECT === `signal-after-record:${id}/${code}`) process.kill(process.pid, 'SIGTERM');
  return rec.ok === true;
}

/** out/<family>/build.json from its parts' records. A part passes only when its record says so AND its process
 *  exited 0 (`exits`: each part process's exit, 'ok' or why not; a record written before a crash proves nothing). */
function writeReport(id: string, codes: string[], occt: unknown, familyMs: number, exits?: Map<string, string>) {
  const f = family(id), p = f.params(ROD, undefined, OPTIONS);
  const parts: Record<string, unknown> = {};
  for (const c of codes) {
    try { parts[c] = JSON.parse(readFileSync(partFile(id, c), 'utf8')); rmSync(partFile(id, c)); }
    catch { parts[c] = { ok: false, error: 'the part process left no record' }; }
    const exit = exits?.get(`${id}/${c}`);
    if (exits && exit !== 'ok') {
      const rec = parts[c] as { ok: boolean; error?: string };
      parts[c] = { ...rec, ok: false, error: `the part process ${exit ?? 'was not run'}${rec.error ? `; ${rec.error}` : ''}` };
    }
  }
  const report = { family: id, label: f.label, rod_d: ROD, options: OPTIONS, fits: (p as { fits: unknown }).fits,
    notes: f.notes(p), datums: f.datums(p), node: process.version, replicad: '1.2.0', 'replicad-opencascadejs': '1.1.0',
    load_1min: [load0, loadavg()[0]], timing_ms: { family: familyMs, occt }, parts };
  writeFileSync(join(OUT, id, 'build.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(`${id}: ${familyMs} ms -> ${join(OUT, id, 'build.json')}`);
  return Object.values(parts).every((x) => (x as { ok: boolean }).ok);
}

// --if-stale (parity.sh after check.sh): reuse out/ when every family's build.json is at these parameters, lists exactly
// the family's parts at them, every one built ok, and every part's STEP and STL exists and is newer than every source file
// of the generator (src/, package-lock.json); else build. A self-test runs every time: the same out/ with one expected
// STEP missing must be stale.
if (argv.includes('--if-stale')) {
  const { existsSync, readdirSync, statSync } = await import('node:fs');
  const newest = (dir: string): number => readdirSync(dir, { withFileTypes: true }).reduce((m, e) => Math.max(m,
    e.isDirectory() ? newest(join(dir, e.name)) : statSync(join(dir, e.name)).mtimeMs), 0);
  const src = Math.max(newest(join(HERE)), statSync(join(HERE, '..', 'package-lock.json')).mtimeMs);
  const mtime = (file: string, gone: Set<string>) => (gone.has(file) || !existsSync(file) ? -1 : statSync(file).mtimeMs);
  /** Why out/<id> cannot be reused ('' when it can); `gone`: files to treat as missing (the self-test). */
  const staleReason = (id: string, gone = new Set<string>()): string => {
    const f = family(id), file = join(OUT, id, 'build.json');
    if (mtime(file, gone) <= src) return `${id}/build.json missing or older than a source`;
    const b = JSON.parse(readFileSync(file, 'utf8'));
    if (b.rod_d !== ROD || JSON.stringify(b.options) !== JSON.stringify(OPTIONS)) return `${id}: built at other parameters`;
    const want = partsOf(f, f.params(ROD, undefined, OPTIONS)).map((x) => x.code).sort();
    if (JSON.stringify(Object.keys(b.parts).sort()) !== JSON.stringify(want)) return `${id}: other parts than the family's`;
    for (const [code, rec] of Object.entries(b.parts) as [string, { ok: boolean; step?: string; stl?: string }][]) {
      if (!rec.ok || !rec.step || !rec.stl) return `${id} ${code}: not built`;
      for (const out of [rec.step, rec.stl]) if (mtime(join(OUT, out), gone) <= src) return `${out} missing or older than a source`;
    }
    return '';
  };
  const reasons = ids.map((id) => staleReason(id)).filter(Boolean);
  // self-test: the first family's first STEP treated as deleted must make it stale
  const probe = JSON.parse(existsSync(join(OUT, ids[0], 'build.json')) ? readFileSync(join(OUT, ids[0], 'build.json'), 'utf8') : '{"parts":{}}');
  const first = Object.values(probe.parts as Record<string, { step?: string }>)[0]?.step;
  if (!reasons.length && first && !staleReason(ids[0], new Set([join(OUT, first)]))) {
    console.log(`FAIL build --if-stale self-test: ${first} missing would still be reused`);
    process.exit(1);
  }
  if (!reasons.length) {
    console.log(`PASS build Ø${ROD}: ${ids.join(', ')} fresh in ${OUT} (every part's STEP and STL newer than every source): `
      + `reused; self-test: ${first} missing -> stale`);
    process.exit(0);
  }
  console.log(`build: ${reasons[0]}${reasons.length > 1 ? ` (+${reasons.length - 1} more)` : ''}: building`);
}

runCache.dir = arg('--run-cache', '');
if (argv.includes('--part')) {                 // a child: one part
  const [id, code] = arg('--part', '').split('/');
  const { initOcct } = await import('./lib/occt.ts');
  await initOcct();
  process.exit((await buildOne(id, code)) ? 0 : 1);
}
if (argv.includes('--prepare')) {              // a child: one prepare stage of a family
  const [id, stage] = arg('--prepare', '').split('/');
  // a family with stages prepares one of them, named; one without takes none (a stage it does not have prepares nothing)
  const named = family(id).sweep?.stages?.waves.flat() ?? [];
  if (!family(id).sweep?.prepare || (named.length ? !named.includes(stage) : !!stage)) {
    console.log(`FAIL ${id} prepare ${stage ?? ''}: ${!family(id).sweep?.prepare ? 'the family prepares nothing' : named.length ? `not a stage of ${id}: ${named.join(', ')}` : `${id} has no stages`}`);
    process.exit(1);
  }
  const { initOcct } = await import('./lib/occt.ts');
  await initOcct();
  const t = performance.now();
  try {
    family(id).sweep!.prepare!(ROD, stage || undefined, undefined, OPTIONS);
    console.log(`PASS ${id} prepare ${stage || 'Ø' + ROD}: ${ms(t)} ms`);
    process.exit(0);
  } catch (err) {
    console.log(`FAIL ${id} prepare ${stage || 'Ø' + ROD}: ${(err as Error).message ?? err}`);
    process.exit(1);
  }
}

const jobs = ids.flatMap((id) => {
  mkdirSync(join(OUT, id), { recursive: true });
  const f = family(id);
  return partsOf(f, f.params(ROD, undefined, OPTIONS)).map((s) => ({ id, code: s.code }));
});
let ok: boolean;
if (argv.includes('--serial')) {
  const { initOcct } = await import('./lib/occt.ts');
  const occt = await initOcct();
  console.log(`import ${occt.importMs} ms, wasm init ${occt.initMs} ms (load ${load0.toFixed(1)} on ${cpus().length} cores)`);
  for (const j of jobs) await buildOne(j.id, j.code);
  ok = ids.map((id) => writeReport(id, jobs.filter((j) => j.id === id).map((j) => j.code), occt, ms(T0))).every(Boolean);
} else {
  const { spawn } = await import('node:child_process');
  const { mkdtempSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const done = new Map<string, number>();
  const cache = mkdtempSync(join(tmpdir(), 'dowel-build-'));
  const rest = argv.filter((a, i) => !['--family', '--part', '--if-stale', '--run-cache'].includes(a)
    && !['--family', '--part', '--run-cache'].includes(argv[i - 1]));
  /** One child process (a part or a prepare stage): its output, its exit ('ok' or why not); killed at PROCESS_LIMIT_MS. */
  const child = (what: string[]) => new Promise<string>((resolveJob) => {
    const c = spawn(process.execPath, [...process.execArgv, fileURLToPath(import.meta.url), ...what, '--run-cache', cache, ...rest],
      { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '';
    const timer = setTimeout(() => { out += `FAIL ${what.join(' ')}: stopped after ${PROCESS_LIMIT_MS / 1000} s\n`; c.kill('SIGKILL'); },
      PROCESS_LIMIT_MS);
    c.stdout.on('data', (b) => (out += b)); c.stderr.on('data', (b) => (out += b));
    c.on('close', (code, signal) => {
      clearTimeout(timer); process.stdout.write(out);
      resolveJob(code === 0 ? 'ok' : signal ? `was killed by ${signal}` : `exited with code ${code}`);
    });
  });
  // per family: its prepare waves (each stage its own process), then its parts; the families in parallel. A record a
  // killed run left behind must never pass for this run's part: every part's record goes before its process starts.
  for (const j of jobs) rmSync(partFile(j.id, j.code), { force: true });
  const prepared = new Map<string, boolean>(), exits = new Map<string, string>();
  await Promise.all(ids.map(async (id) => {
    const f = family(id);
    let fine = true;
    if (f.sweep?.prepare && (!f.sweep.stages?.rods || f.sweep.stages.rods('default').includes(ROD))) {
      for (const wave of f.sweep.stages?.waves ?? [['']]) {
        if (!fine) break;
        fine = (await Promise.all(wave.map((stage) => child(['--prepare', `${id}/${stage}`])))).every((x) => x === 'ok');
      }
    }
    prepared.set(id, fine);
    // a failed stage: its parts still build (each falls back to building itself), within their own limit
    await Promise.all(jobs.filter((j) => j.id === id).map(async (j) => {
      exits.set(`${j.id}/${j.code}`, await child(['--part', `${j.id}/${j.code}`]));
    }));
    done.set(id, ms(T0));
  }));
  rmSync(cache, { recursive: true, force: true });
  ok = ids.map((id) => writeReport(id, jobs.filter((j) => j.id === id).map((j) => j.code), 'one process a part',
    done.get(id) ?? 0, exits)).every(Boolean) && [...prepared.values()].every(Boolean);
}
console.log(`${ok ? 'PASS' : 'FAIL'} build Ø${ROD}: ${ids.join(', ')}, ${jobs.length} parts in ${argv.includes('--serial') ? 'one process'
  : 'parallel processes'} (${(ms(T0) / 1000).toFixed(1)} s, load ${load0.toFixed(1)} -> ${loadavg()[0].toFixed(1)})`);
if (!ok) process.exitCode = 1;

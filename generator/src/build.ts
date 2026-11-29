// Build and export STEP + print-pose STL files for one or more families at a given dowel diameter:
//   node --import ./deps.mjs src/build.ts [--family band|hook-clamp|all] [--rod 22] [--options '{"n": 7}']
//     [--out out] [--serial] [--if-stale]
// Each part builds in its own child process with a 30 s limit (or sequentially with --serial) and writes
// out/<family>/{<code>.step,<code>.stl,build.json}. Exits 1 if any part fails its geometry guard.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { cpus, loadavg } from 'node:os';

const T0 = performance.now();
const ms = (t: number) => Math.round((performance.now() - t) * 10) / 10;
const argv = process.argv.slice(2);
const arg = (name: string, dflt: string) => (argv.includes(name) ? argv[argv.indexOf(name) + 1] : dflt);
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = resolve(arg('--out', process.env.DOWEL_OUT ?? join(HERE, '..', 'out')));
const ROD = Number(arg('--rod', '22'));
const OPTIONS = JSON.parse(arg('--options', '{}')) as Record<string, unknown>;
const load0 = loadavg()[0];

const { FAMILIES, family } = await import('./families/index.ts');
const { partsOf, runCache } = await import('./lib/family.ts');
const PROCESS_LIMIT_MS = Number(process.env.DOWEL_BUILD_LIMIT_MS ?? 30_000);
const which = arg('--family', 'all');
const ids = which === 'all' ? FAMILIES.map((f) => f.id) : which.split(',');
const partFile = (id: string, code: string) => join(OUT, id, `part-${code}.json`);

/** Build, guard and export one part in this process; writes out/<family>/part-<code>.json. */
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
    const { bytes: stl, dropped, translation } = printStl(shape, spec.printRotation, spec.mesh, `dowel generator ${code}`);
    writeFileSync(join(dir, `${code}.stl`), stl);
    const exportMs = ms(t);
    rec = { ok: true, build_ms: buildMs, export_ms: exportMs, ...audit, print_rotation: spec.printRotation,
      print_translation: translation, mesh: spec.mesh, step: `${id}/${code}.step`, stl: `${id}/${code}.stl`,
      step_bytes: step.length, stl_bytes: stl.length, stl_triangles: stl.readUInt32LE(80),
      stl_zero_area_triangles_dropped: dropped, expected_solids: spec.solids ?? 1, inner_shells: spec.innerShells ?? 0,
      ...((p as { warnings?: string[] }).warnings?.length ? { warnings: (p as { warnings: string[] }).warnings } : {}) };
    console.log(`PASS ${id} ${code}: build ${buildMs} ms, export ${exportMs} ms, volume ${audit.volume.toFixed(3)} mm³, `
      + `${audit.faces} faces, ${stl.readUInt32LE(80)} triangles`);
    shape.delete();
  } catch (err) {
    rec = { ok: false, error: String((err as Error).message ?? err) };
    console.log(`FAIL ${id} ${code} Ø${ROD}: ${(err as Error).message ?? err}`);
  }
  // Test hooks for tests/build-negatives.ts.
  if (process.env.DOWEL_BUILD_INJECT === `exit-before-record:${id}/${code}`) process.exit(0);
  writeFileSync(partFile(id, code), JSON.stringify(rec));
  if (process.env.DOWEL_BUILD_INJECT === `signal-after-record:${id}/${code}`) process.kill(process.pid, 'SIGTERM');
  return rec.ok === true;
}

/** Combine per-part records into out/<family>/build.json. A part passes only if its record is ok AND its process exited 0. */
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
    notes: f.notes(p), node: process.version, replicad: '1.2.0', 'replicad-opencascadejs': '1.1.0',
    load_1min: [load0, loadavg()[0]], timing_ms: { family: familyMs, occt }, parts };
  writeFileSync(join(OUT, id, 'build.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(`${id}: ${familyMs} ms -> ${join(OUT, id, 'build.json')}`);
  return Object.values(parts).every((x) => (x as { ok: boolean }).ok);
}

// --if-stale: reuse out/ when every family's build.json matches these parameters, lists every expected part as ok,
// and all STEP/STL files are newer than generator sources (src/, package-lock.json); otherwise rebuild.
// Includes an automatic self-test that missing STEP files are detected as stale.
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

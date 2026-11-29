// The parameter sweep: build every part of a family over its rod range, each guarded (one valid solid, sane volume),
// and run the family's mating checks (rod seat vs rod, bolt reach through the nut, cover plugs vs bolt heads, tongue
// vs slot, ...). Fails loudly: exit 1 if any rod in the family's offered range fails, or a self-test does not fail.
//   node --import ./deps.mjs src/sweep.ts --family band|hook-clamp [--full] [--explore] [--rods 18,22] [--jobs 4]
// Default rods: SWEEP_RODS plus the family's rule breakpoints (both sides). --full: every 0.25 mm over the offered
// range as well (opt-in, AGENTS.md). --explore: 14 .. 32 every 0.5 mm, reported (where the rules stop holding and why),
// failing only inside the offered range. Every run also runs the self-tests: the aggregation catches a builder that
// throws and one that returns two solids, and each of the family's broken variants fails its named check.
// Rods are spread over worker threads (each with its own OCCT). Writes out/<family>/sweep.json.
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { cpus, loadavg, tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Worker } from 'node:worker_threads';
import { family } from './families/index.ts';
import type { Job, RodRow } from './sweepWorker.ts';
import type { SweepMode, SweepVariant } from './lib/family.ts';
import { offeredOf } from './lib/family.ts';
import { fitsWith } from './lib/fits.ts';

const T0 = performance.now();
const sec = (t: number) => ((performance.now() - t) / 1000).toFixed(1);
const argv = process.argv.slice(2);
const arg = (name: string, dflt: string) => (argv.includes(name) ? argv[argv.indexOf(name) + 1] : dflt);
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = resolve(arg('--out', process.env.DOWEL_OUT ?? join(HERE, '..', 'out')));
/** The rods every default sweep builds: the page's presets, the default 22, the ends of the 18 .. 26 aim, steps between. */
export const SWEEP_RODS = [18, 19.05, 20, 22, 22.225, 24, 25.4, 26];

const f = family(arg('--family', ''));
const full = argv.includes('--full'), explore = argv.includes('--explore');
const mode: SweepMode = explore ? 'explore' : full ? 'full' : 'default';
const { min, max } = f.offered;
const r3 = (d: number) => Math.round(d * 1000) / 1000;
const chosen = argv.includes('--rods') ? arg('--rods', '').split(',').map((x) => (x.trim() === '' ? NaN : Number(x))) : null;
if (chosen && chosen.some((d) => !Number.isFinite(d) || d <= 0)) throw new Error(`--rods ${arg('--rods', '')}: rod diameters in mm, separated by commas`);
let rods = chosen ? chosen
  : f.sweep?.rods ? f.sweep.rods(mode)
  : [...SWEEP_RODS, ...f.breakpoints(f.params(22)).filter((d) => d >= min && d <= max)];
if (!f.sweep?.rods && full) for (let d = min; d <= max + 1e-9; d += 0.25) rods.push(r3(d));
if (!f.sweep?.rods && explore) for (let d = 14; d <= 32 + 1e-9; d += 0.5) rods.push(r3(d));
rods = [...new Set(rods.map(r3))].sort((a, b) => a - b);
// Per rod, the family's variants (rail C: pitches); one plain variant for the others.
const variants: SweepVariant[] = f.sweep?.variants?.(mode) ?? [{ label: '', options: {}, offered: true }];
// A variant with its own rods runs at exactly those (they need not be among the family's: a fit's smallest rod).
const familyRods = rods;
rods = [...new Set([...rods, ...variants.flatMap((v) => v.rods ?? []).map(r3)])].sort((a, b) => a - b);
/** The rods a variant offers: the family's at the variant's fits. */
const rangeOf = (v: SweepVariant) => (v.fits ? offeredOf(f, fitsWith(v.fits)) : f.offered);

// Negatives that change only the built shapes share one build per rod and options (one job); the others build their own.
const shapeOnly = new Map<string, number[]>();
f.negatives.forEach((n, index) => {
  const key = `${n.rod}|${JSON.stringify(n.options ?? {})}|${JSON.stringify(n.fits ?? {})}`;
  if (n.shapes && !n.params) shapeOnly.set(key, [...(shapeOnly.get(key) ?? []), index]);
});
// at most two a job (the family's negativesPerJob): each job then stays short, and they run in parallel
const perJob = f.sweep?.negativesPerJob ?? 2;
for (const [key, idx] of [...shapeOnly]) {
  shapeOnly.delete(key);
  for (let k = 0; k < idx.length; k += perJob) shapeOnly.set(`${key}|${k}`, idx.slice(k, k + perJob));
}
const at = (v: SweepVariant, rod: number) => (v.rods ?? familyRods).some((r) => Math.abs(r - rod) < 1e-9);
// --half cases | negatives: half of a heavy sweep (rail C, the hook clamp) as its own stage, its own 30 s; each half
// writes its own report (sweep.json, sweep-negatives.json) and fails on its own. Default: both, one report.
const half = arg('--half', 'all');
if (!['all', 'cases', 'negatives'].includes(half)) throw new Error(`--half ${half}: all, cases or negatives`);
const withCases = half !== 'negatives', withNegatives = half !== 'cases';
// --slice k/n (with --half negatives): every n-th negative from the k-th (rail C's negatives in two stages)
const [sliceK, sliceN] = arg('--slice', '1/1').split('/').map(Number);
if (![sliceK, sliceN].every(Number.isInteger) || sliceK < 1 || sliceK > sliceN) throw new Error(`--slice ${arg('--slice', '')}: k/n, 1 <= k <= n`);
const mine = (index: number) => index % sliceN === sliceK - 1;
// a family may move some variants' cases to the negatives' half (the hook clamp: its fit-end cases), to balance them
const inHalf = (v: SweepVariant) => half === 'all' || (f.sweep?.secondHalf?.(v) ? half === 'negatives' : half === 'cases');
const jobs: Job[] = [...rods.flatMap((rod) => variants.flatMap((v, variant) => (at(v, rod) && inHalf(v) ? [{ kind: 'rod', rod, variant } as Job] : []))),
  { kind: 'selftest' },
  ...(withNegatives ? f.negatives.flatMap((n, index) => (n.shapes && !n.params || !mine(index) ? [] : [{ kind: 'negative', index } as Job])) : []),
  ...(withNegatives ? [...shapeOnly.values()].map((indices) => indices.filter(mine)).filter((indices) => indices.length)
    .map((indices) => ({ kind: 'negatives', rod: f.negatives[indices[0]].rod, indices }) as Job) : [])];
if (!jobs.some((j) => j.kind !== 'selftest') || (half === 'negatives' && !jobs.some((j) => j.kind !== 'selftest' && j.kind !== 'rod'))) {
  throw new Error(`the selection (--half ${half}, --slice ${sliceK}/${sliceN}${chosen ? `, --rods ${chosen.join(',')}` : ''}) runs no case or no negative: a run of nothing is never a pass`);
}
const SUBSET = [chosen ? `--rods ${chosen.join(',')}` : '', sliceN > 1 ? `--slice ${sliceK}/${sliceN}` : ''].filter(Boolean).join(', ');
// The negatives' rows by index, filled from either kind of job.
const negativeRows = new Map<number, RodRow>();
// Workers: one a job, up to twice the cores (36 on the M5 Pro; each holds its own OCCT, ~0.2 GB). The machine is often
// loaded by other work, and then each worker gets a share of a core: all jobs in one round keep the stage near one job's
// time (AGENTS.md budgets; rail C's default is ~33 jobs). On an idle machine the extra threads cost little.
// --full and --explore (opt-in, hundreds of jobs; --explore once peaked at 14.1 GB too): an OCCT worker's memory grows with every job it runs (the full rail sweep peaked at
// 10.8 to 14.1 GB with 36 workers, each running ~10 jobs), so there fewer workers, each retired and replaced after
// --retire jobs (as holder_runner.py does), keep the process under the 6 GB rule (AGENTS.md); the default keeps its own.
const wide = full || explore;                                 // the opt-in modes: many more jobs than the default
const nJobs = Math.max(1, Math.min(Number(arg('--jobs', String(wide ? Math.min(12, 2 * cpus().length) : 2 * cpus().length))), jobs.length));
const RETIRE = Number(arg('--retire', wide ? '3' : '0'));    // jobs a worker runs before it is replaced (0: never)
const RSS_LIMIT_GB = 6;
let peakRss = process.memoryUsage().rss;
const sampler = setInterval(() => { peakRss = Math.max(peakRss, process.memoryUsage().rss); }, 250);
const load0 = loadavg()[0];
console.log(`sweep ${f.id}: ${rods.length} rods (${rods.join(', ')})${variants.length > 1 ? ` x ${variants.length} variants `
  + `(${variants.map((v) => v.label).join(', ')})` : ''}, ${f.negatives.length} negatives, ${nJobs} workers${RETIRE ? ` (each replaced after ${RETIRE} jobs)` : ''}, `
  + `load ${load0.toFixed(1)} on ${cpus().length} cores`);

// The family's prepare steps (one a rod, or one a rod and stage, the stages in waves) first; the other jobs start when
// they are done, a wave's stages when the waves before are. The run's scratch directory holds what they build
// (src/lib/family.ts runCache), deleted at the end.
const waves = f.sweep?.stages?.waves ?? [[undefined as unknown as string]];
const stageRods = f.sweep?.stages?.rods?.(mode);
const prepares: Job[] = f.sweep?.prepare ? [...new Set(jobs.filter((j) => 'rod' in j).map((j) => (j as { rod: number }).rod))]
  .filter((rod) => !stageRods || stageRods.some((r) => Math.abs(r - rod) < 1e-9))
  .flatMap((rod) => waves.flatMap((stages, wave) => stages.map((stage) => ({ kind: 'prepare', rod, wave,
    ...(stage ? { stage } : {}) }) as Job)))
  .sort((a, b) => ((a as { wave: number }).wave - (b as { wave: number }).wave)) : [];   // a wave's stages queue together
jobs.unshift(...prepares);
const cacheDir = mkdtempSync(join(tmpdir(), `dowel-sweep-${f.id}-`));
// What a job waits for: a stage, the earlier waves of its rod; a rod job, its rod's stages (only a variant that needs
// them, when the family says which: the accessories' U holder); the negatives and the self-test, every stage
// (unless the family says which variants need them). Every other job runs at once, alongside the stages.
const left = new Map<string, number>();                       // `${rod}|${wave}` -> stages not yet done
for (const j of prepares) if (j.kind === 'prepare') left.set(`${j.rod}|${j.wave ?? 0}`, (left.get(`${j.rod}|${j.wave ?? 0}`) ?? 0) + 1);
const leftAt = (rod: number, below = Infinity) => waves.some((_, w) => w < below && (left.get(`${rod}|${w}`) ?? 0) > 0);
const stagesFor = f.sweep?.stages?.for;
const isReady = (j: Job): boolean => {
  if (j.kind === 'prepare') return !leftAt(j.rod, j.wave ?? 0);
  if (!prepares.length) return true;
  if (j.kind === 'rod') return (stagesFor && !stagesFor(variants[j.variant ?? 0])) || !leftAt(j.rod);
  return !!stagesFor || [...left.values()].every((n) => n === 0);
};
// one compile of the OCCT wasm, its machine code shared by every worker (src/lib/occt.ts)
const { compileOcct } = await import('./lib/occt.ts');
const wasm = await compileOcct();
const results = new Map<Job, RodRow>();
const prepareFailures: string[] = [];
await new Promise<void>((done, fail) => {
  const queue = [...jobs];                                   // the stages first, then the jobs in order
  let running = 0;
  const waiting: (() => void)[] = [];
  const spawn = (): void => {
    const w = new Worker(new URL('./sweepWorker.ts', import.meta.url), { workerData: { family: f.id, mode, cacheDir, wasm } });
    let lastRod: number | undefined, ran = 0, gone = false;
    const end = (): void => { if (!gone) { gone = true; void w.terminate(); } };
    const feed = (): void => {
      if (gone) return;
      if (!queue.length) { end(); if (!running) done(); return; }
      // retired after RETIRE jobs: its memory goes with it, a fresh worker takes its place
      if (RETIRE && ran >= RETIRE) { end(); spawn(); return; }
      // a ready stage first (jobs wait for it), then (affinity) a ready job at this worker's last rod (its cached
      // shapes: rail C's band support), then the first ready job
      let k = queue.findIndex((j) => j.kind === 'prepare' && isReady(j));
      if (k < 0) k = queue.findIndex((j) => j.kind !== 'prepare' && 'rod' in j && j.rod === lastRod && isReady(j));
      if (k < 0) k = queue.findIndex(isReady);
      if (k < 0) { waiting.push(feed); return; }
      const job = queue.splice(k, 1)[0];
      if ('rod' in job) lastRod = job.rod;
      running++; ran++; w.postMessage(job);
    };
    w.on('message', (m: { ready?: true; job?: Job; row?: RodRow; rows?: RodRow[] }) => {
      if (m.ready) { feed(); return; }
      running--;
      const job = jobs.find((j) => JSON.stringify(j) === JSON.stringify(m.job))!;
      if (job.kind === 'prepare') {
        if (!m.row!.ok) {
          console.log(`FAIL ${f.id} prepare Ø${job.rod}${job.stage ? ` ${job.stage}` : ''}: ${m.row!.failures[0]}`);
          prepareFailures.push(`prepare Ø${job.rod}${job.stage ? ` ${job.stage}` : ''}: ${m.row!.failures[0]}`);
        }
        left.set(`${job.rod}|${job.wave ?? 0}`, left.get(`${job.rod}|${job.wave ?? 0}`)! - 1);
      }
      if (job.kind === 'negatives') job.indices.forEach((index, i) => negativeRows.set(index, m.rows![i]));
      else results.set(job, m.row!);
      if (job.kind === 'negative') negativeRows.set(job.index, m.row!);
      if (job.kind === 'rod') {
        const row = m.row!;
        const vr = rangeOf(variants[job.variant ?? 0]);
        const inRange = row.rod >= vr.min - 1e-9 && row.rod <= vr.max + 1e-9 && variants[job.variant ?? 0].offered;
        console.log(`${row.ok ? 'PASS' : inRange ? 'FAIL' : 'out '} ${f.id} Ø${row.rod}${row.variant ? ` ${row.variant}` : ''}: ${Object.entries(row.parts).map(([c, p]) =>
          `${c} ${p.ok ? Math.round(p.ms) + ' ms' : 'FAIL'}`).join(', ')}; ${row.mating.length} mating checks`
          + `${row.notes ? `; ${row.notes.bolts ?? Object.values(row.notes)[0]}` : ''} (${(row.ms / 1000).toFixed(1)} s)`);
        for (const x of row.failures.slice(0, 6)) console.log(`      ${x}`);
      }
      feed();
      for (const go of waiting.splice(0)) go();                 // what waited may be ready now (or all is done)
      if (!queue.length && running === 0) done();
    });
    w.on('error', fail);
  };
  for (let i = 0; i < nJobs; i++) spawn();
});
clearInterval(sampler);
peakRss = Math.max(peakRss, process.memoryUsage().rss);
const peakGb = peakRss / 1024 ** 3;
console.log(`${peakGb <= RSS_LIMIT_GB ? 'PASS' : 'FAIL'} memory: peak RSS ${peakGb.toFixed(2)} GB (limit ${RSS_LIMIT_GB} GB), ${nJobs} workers`
  + `${RETIRE ? `, each replaced after ${RETIRE} jobs` : ''}`);

// ------------------------------------------------------------------ verdicts
const failures: string[] = [...prepareFailures];
if (peakGb > RSS_LIMIT_GB) failures.push(`peak RSS ${peakGb.toFixed(2)} GB over the ${RSS_LIMIT_GB} GB rule`);
const rowsOf = (v: number) => (inHalf(variants[v]) ? rods : []).filter((rod) => at(variants[v], rod)).map((rod) => results.get(jobs.find((j) =>
  j.kind === 'rod' && j.rod === rod && (j.variant ?? 0) === v)!)!);
const byVariant = variants.map((_, v) => rowsOf(v));
const rows = byVariant.flat();
byVariant.forEach((vr, v) => {
  for (const r of vr) {
    const vr = rangeOf(variants[v]);
    if (!r.ok && r.rod >= vr.min - 1e-9 && r.rod <= vr.max + 1e-9 && variants[v].offered) {
      failures.push(`Ø${r.rod}${r.variant ? ` ${r.variant}` : ''}: ${r.failures[0]}`);
    }
  }
});

const self = results.get(jobs.find((j) => j.kind === 'selftest')!)!;
const caught = Object.entries(self.parts).filter(([, p]) => !p.ok).map(([c]) => c).sort();
const selfOk = JSON.stringify(caught) === JSON.stringify(['throws', 'two solids']) && self.parts['valid box']?.ok === true;
console.log(`${selfOk ? 'PASS' : 'FAIL'} self-test: the aggregation caught ${JSON.stringify(caught)} and passed the valid box`);
if (!selfOk) failures.push('self-test: the aggregation does not catch failing builders');
const negatives = (withNegatives ? f.negatives : []).flatMap((n, index) => (mine(index) ? [{ n, index }] : [])).map(({ n, index }) => {
  const row = negativeRows.get(index)!;
  const failed = row.mating.filter((m) => !m.ok).map((m) => m.name);
  const ok = failed.includes(n.mustFail);
  console.log(`${ok ? 'PASS' : 'FAIL'} negative, ${n.label} (Ø${n.rod}, ${(row.ms / 1000).toFixed(1)} s): fails ${JSON.stringify(failed)} (must fail '${n.mustFail}')`
    + (!ok && !failed.length && row.failures.length ? `; ${row.failures[0]}` : ''));
  if (!ok) failures.push(`negative '${n.label}' did not fail '${n.mustFail}' (${row.failures.join('; ') || 'nothing failed'})`);
  return { label: n.label, rod: n.rod, must_fail: n.mustFail, failed, failed_as_required: ok, seconds: row.ms / 1000,
    ...(row.error ? { error: row.error } : {}) };
});

// The passing range per variant: the contiguous run of passing rods around 22 (or the rod nearest it), and what stops it.
function passingOf(vr: RodRow[], label: string, range = f.offered) {
  const centre = vr.reduce((best, r, i) => (Math.abs(r.rod - 22) < Math.abs(vr[best].rod - 22) ? i : best), 0);
  let lo = centre, hi = centre;
  while (lo > 0 && vr[lo - 1].ok) lo--;
  while (hi < vr.length - 1 && vr[hi + 1].ok) hi++;
  const limit = (i: number) => (i >= 0 && i < vr.length ? { rod: vr[i].rod, reasons: vr[i].failures.slice(0, 4) } : null);
  const out = vr[centre].ok ? { min: vr[lo].rod, max: vr[hi].rod, below: limit(lo - 1), above: limit(hi + 1) } : null;
  const tag = label ? ` (${label})` : '';
  console.log(out ? `passing Ø${out.min} .. Ø${out.max} of the swept rods${tag} (offered ${r3(range.min)} .. ${r3(range.max)})`
    + (out.below ? `; Ø${out.below.rod} fails: ${out.below.reasons[0]}` : '')
    + (out.above ? `; Ø${out.above.rod} fails: ${out.above.reasons[0]}` : '')
    : `no passing run around Ø${vr[centre].rod}${tag}: ${vr[centre].failures[0]}`);
  return out;
}
const passingByVariant = byVariant.flatMap((vr, v) => (vr.length ? [{ variant: variants[v].label, offered: variants[v].offered,
  passing: passingOf(vr, variants[v].label, rangeOf(variants[v])) }] : []));
const passing = passingByVariant[0]?.passing ?? null;

rmSync(cacheDir, { recursive: true, force: true });
mkdirSync(join(OUT, f.id), { recursive: true });
const report = { family: f.id, jobs: half, offered: f.offered, rods, variants, full, explore, workers: nJobs, passing,
  memory: { peak_rss_gb: Number(peakGb.toFixed(3)), limit_gb: RSS_LIMIT_GB, retire_after_jobs: RETIRE || null },
  ...(variants.length > 1 ? { passing_by_variant: passingByVariant } : {}),
  status: failures.length ? 'FAIL' : 'PASS', failures, self_test_caught: caught, negatives,
  load_1min: [load0, loadavg()[0]], seconds: Number(sec(T0)), results: rows };
const name = half === 'negatives' ? `sweep-negatives${sliceN > 1 ? `-${sliceK}` : ''}.json` : 'sweep.json';
writeFileSync(join(OUT, f.id, name), JSON.stringify(report, null, 1) + '\n');
console.log(`${report.status} sweep ${f.id}${half === 'all' ? '' : ` (${half})`}${SUBSET ? ` (a subset: ${SUBSET})` : ''}: ${rows.filter((r) => r.ok).length} of ${rows.length} `
  + `${variants.length > 1 ? 'cases' : 'rods'} pass, ${negatives.filter((n) => n.failed_as_required).length} of ${negatives.length} negatives `
  + `fail as required, ${failures.length} failures (${sec(T0)} s, load ${loadavg()[0].toFixed(1)}) -> ${join(OUT, f.id, name)}`);
if (failures.length) process.exitCode = 1;

// A sweep worker thread (src/sweep.ts): its own OCCT wasm; builds a family's parts at one rod, guards each, runs the
// mating checks. Jobs arrive as messages, results go back as messages.
import { parentPort, workerData } from 'node:worker_threads';
import type { Shape3D } from 'replicad';
import { initOcct } from './lib/occt.ts';
import { family } from './families/index.ts';
import { guardPart } from './lib/guards.ts';
import { storeShape } from './lib/shapeCache.ts';
import { box } from './lib/geom.ts';
import { partsOf, runCache } from './lib/family.ts';
import type { Family, Mating, SweepVariant } from './lib/family.ts';

export type Job =
  | { kind: 'prepare'; rod: number; stage?: string; wave?: number }   // the family's prepare(rod, stage), before the rod's jobs
  | { kind: 'rod'; rod: number; variant?: number }
  | { kind: 'negative'; index: number }
  | { kind: 'negatives'; rod: number; indices: number[] }   // shape-only negatives of one rod: its parts built once
  | { kind: 'selftest' };

export interface PartRow { ok: boolean; ms: number; volume?: number; error?: string }
export interface RodRow {
  rod: number; variant?: string; ok: boolean; ms: number; parts: Record<string, PartRow>; mating: Mating[]; failures: string[];
  notes?: Record<string, string | number>; error?: string;
}

const ms = (t: number) => Math.round((performance.now() - t) * 10) / 10;
const msg = (e: unknown) => (e instanceof Error ? e.message : `OCCT exception ${String(e)}`);

/** Build every part (each guarded: one valid solid, sane volume) into `shapes`; every failure is a reason in `row`. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function buildAll(f: Family<any>, p: any, rod: number, row: RodRow, builders?: Record<string, (p: any) => Shape3D>, share = false) {
  const shapes: Record<string, Shape3D> = {};
  const specs = partsOf(f, p), printed = specs.filter((s) => !s.feature);
  for (const [code, build] of Object.entries(builders ?? Object.fromEntries(printed.map((s) => [s.code, s.build])))) {
    const t = performance.now();
    try {
      const shape = build(p);
      const spec = specs.find((s) => s.code === code);
      const a = guardPart(`${code} Ø${rod}`, shape, spec ? spec.volumeRange(p) : [0, Infinity], spec?.solids ?? 1, spec?.innerShells ?? 0);
      shapes[code] = shape;
      row.parts[code] = { ok: true, ms: ms(t), volume: a.volume };
      if (share && f.sweep?.share?.includes(code)) storeShape([f.id, code, rod, p.fits], shape);
    } catch (e) {
      row.parts[code] = { ok: false, ms: ms(t), error: msg(e) };
      row.failures.push(`${code}: ${msg(e)}`);
    }
  }
  return shapes;
}

function runMating(f: Family<any>, p: any, shapes: Record<string, Shape3D>, row: RodRow) {   // eslint-disable-line @typescript-eslint/no-explicit-any
  try {
    row.mating = f.mating(p, shapes);
    for (const m of row.mating) if (!m.ok) row.failures.push(`${m.name}: ${m.value} (${m.limit})${m.detail ? `, ${m.detail}` : ''}`);
  } catch (e) {
    row.failures.push(`mating checks: ${msg(e)}`);
  }
}

/** Build every part (each guarded: one valid solid, sane volume), then the mating checks. Every failure is collected
 *  as a reason; nothing throws out of here. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function runRod(f: Family<any>, rod: number, mutate?: { params?: (p: any) => any;
  shapes?: (s: Record<string, Shape3D>, p: any) => Record<string, Shape3D>; options?: Record<string, unknown>; fits?: Record<string, number> },
  builders?: Record<string, (p: any) => Shape3D>, variant?: SweepVariant): RodRow {
  const t0 = performance.now();
  const row: RodRow = { rod, ok: false, ms: 0, parts: {}, mating: [], failures: [], ...(variant ? { variant: variant.label } : {}) };
  let p;
  try {
    p = f.params(rod, { ...variant?.fits, ...mutate?.fits }, { ...variant?.options, ...mutate?.options });
    if (mutate?.params) p = mutate.params(p);
    row.notes = f.notes(p);
  } catch (e) {
    row.error = `parameters: ${msg(e)}`;
    row.failures.push(row.error);
    row.ms = ms(t0);
    return row;
  }
  // a plain rod job (no mutation, the family's own builders) shares its guarded parts with later stages
  let shapes = buildAll(f, p, rod, row, builders, !mutate && !builders && !Object.keys(variant?.options ?? {}).length
    && !Object.keys(variant?.fits ?? {}).length);
  if (!row.failures.length && !builders) {
    try {
      if (mutate?.shapes) shapes = mutate.shapes(shapes, p);
    } catch (e) {
      row.failures.push(`mutation: ${msg(e)}`);
    }
    if (!row.failures.length) runMating(f, p, shapes, row);
  }
  for (const s of Object.values(shapes)) s.delete();
  row.ok = row.failures.length === 0;
  row.ms = ms(t0);
  return row;
}

/** Shape-only negatives of one rod: the parts are built once, each negative's mutation applied to them in turn (the
 *  mutations copy: moved(), booleans keep their operands). One row per negative. */
export function runShapeNegatives(f: Family<any>, rod: number, indices: number[]): RodRow[] {   // eslint-disable-line @typescript-eslint/no-explicit-any
  const t0 = performance.now();
  const base: RodRow = { rod, ok: false, ms: 0, parts: {}, mating: [], failures: [] };
  let p: unknown;
  try {
    p = f.params(rod, f.negatives[indices[0]].fits, f.negatives[indices[0]].options);
  } catch (e) {
    base.failures.push(`parameters: ${msg(e)}`);
  }
  const shapes = base.failures.length ? {} : buildAll(f, p, rod, base);
  const buildMs = ms(t0);
  const rows = indices.map((index) => {
    const t = performance.now();
    const row: RodRow = { ...base, parts: { ...base.parts }, mating: [], failures: [...base.failures], ms: 0 };
    if (!row.failures.length) {
      let mutated: Record<string, Shape3D> = shapes;
      try {
        mutated = f.negatives[index].shapes!({ ...shapes }, p);
      } catch (e) {
        row.failures.push(`mutation: ${msg(e)}`);
      }
      if (!row.failures.length) runMating(f, p, mutated, row);
      for (const [code, s] of Object.entries(mutated)) if (s !== shapes[code]) s.delete();
    }
    row.ok = row.failures.length === 0;
    row.ms = Math.round((buildMs + performance.now() - t) * 10) / 10;
    return row;
  });
  for (const s of Object.values(shapes)) s.delete();
  return rows;
}

if (parentPort) {
  const port = parentPort;
  const { family: id, mode, cacheDir, wasm } = workerData as { family: string; mode: 'default' | 'full' | 'explore'; cacheDir: string;
    wasm?: WebAssembly.Module };
  await initOcct(wasm);                                         // the sweep's one compile of the OCCT wasm, shared
  runCache.dir = cacheDir;
  const f = family(id);
  const variants = f.sweep?.variants?.(mode);
  port.on('message', (job: Job) => {
    if (job.kind === 'prepare') {
      const t = performance.now();
      try { f.sweep!.prepare!(job.rod, job.stage); port.postMessage({ job, row: { rod: job.rod, ok: true, ms: ms(t), parts: {}, mating: [], failures: [] } }); }
      catch (e) { port.postMessage({ job, row: { rod: job.rod, ok: false, ms: ms(t), parts: {}, mating: [], failures: [`prepare: ${msg(e)}`] } }); }
    } else if (job.kind === 'rod') {
      port.postMessage({ job, row: runRod(f, job.rod, undefined, undefined, variants?.[job.variant ?? 0]) });
    } else if (job.kind === 'negative') {
      const n = f.negatives[job.index];
      port.postMessage({ job, row: runRod(f, n.rod, n) });
    } else if (job.kind === 'negatives') {
      port.postMessage({ job, rows: runShapeNegatives(f, job.rod, job.indices) });
    } else {
      // The harness itself: a builder that throws and one that returns two solids must both be caught as failures,
      // and a valid one must pass.
      const two = (): Shape3D => box([1, 1, 1], [0, 0, 0]).fuse(box([1, 1, 1], [5, 0, 0]));
      const row = runRod(f, 22, undefined, {
        'valid box': () => box([10, 10, 10], [0, 0, 0]),
        'throws': () => { throw new Error('injected builder failure'); },
        'two solids': two,
      });
      port.postMessage({ job, row });
    }
  });
  port.postMessage({ ready: true });
}

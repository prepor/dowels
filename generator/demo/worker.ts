// The generator page's Web Worker: the registry's families (src/families/index.ts) run off the UI thread.
//   build   per set: the family's params() and each part's builder (the builders' own guards throw), then guardPart as
//           src/build.ts (the part's solids and sealed cavities, a sane volume); every main set then runs the family's
//           mating checks on its built parts (the sweep's checks, here at the chosen values), always. Parts built before
//           at the same values come from a cache; each step is reported ('step'); a newer build cancels an older one
//           between two parts ('cancel')
//   view    replicad mesh() + meshEdges() of each part, clamp-local frame
//   export  the STL in the print pose at the part's own tessellation (src/lib/export.ts, as build.ts) and the STEP
//   kit     every kit set had whole (cached or built), its checks run, each line's print STL into a stored ZIP with the
//           parts and hardware list
import opencascade from 'replicad-opencascadejs';
import { makeCompound, setOC } from 'replicad';
import type { Shape3D } from 'replicad';
import { family } from '../src/families/index.ts';
import { partsOf } from '../src/lib/family.ts';
import type { PartSpec } from '../src/lib/family.ts';
import { box, volumeArea } from '../src/lib/geom.ts';
import { guardPart } from '../src/lib/guards.ts';
import { printStl } from '../src/lib/export.ts';
import type { BuildSet, FromWorker, Inject, PartMesh, ToWorker } from './protocol.ts';
import { partKey } from './protocol.ts';
import { zip } from './zip.ts';
import { KIT_MAX_LINE, kitPlan } from './catalog.ts';
import { FAMILY_NAME, plainWords } from './texts.ts';

// src/lib/stl.ts writes into a Node Buffer, which a worker does not have. This is the part of Buffer it uses (alloc, the
// ASCII header, little-endian uint32 and float32), so the bytes still come from the generator's writer.
class StlBuffer extends Uint8Array {
  #view?: DataView;
  static alloc(n: number) { return new StlBuffer(n); }
  get #dv() { return (this.#view ??= new DataView(this.buffer, this.byteOffset, this.byteLength)); }
  write(s: string, offset: number) {
    for (let i = 0; i < s.length; i++) this[offset + i] = s.charCodeAt(i) & 0x7f;
    return s.length;
  }
  writeUInt32LE(v: number, o: number) { this.#dv.setUint32(o, v, true); return o + 4; }
  writeFloatLE(v: number, o: number) { this.#dv.setFloat32(o, v, true); return o + 4; }
  readUInt32LE(o: number) { return this.#dv.getUint32(o, true); }
}
const g = globalThis as unknown as { Buffer?: unknown };
g.Buffer ??= StlBuffer;

const ctx = self as unknown as {
  onmessage: ((e: MessageEvent<ToWorker>) => void) | null;
  postMessage(message: FromWorker, transfer?: Transferable[]): void;
};
const post = (m: FromWorker, transfer: Transferable[] = []) => ctx.postMessage(m, transfer);
const ms = (t: number) => Math.round((performance.now() - t) * 10) / 10;
const message = (err: unknown) => (err instanceof Error ? err.message : `geometry error (${String(err)})`);
const VIEW_MESH = { tolerance: 0.05, angularTolerance: 0.2 };

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type AnySpec = PartSpec<any>;
/** A part built and guarded at one set's values: its shape, spec, volume and (once drawn) its view mesh. */
interface Built { shape: Shape3D; spec: AnySpec; volume: number; solids: number; buildMs: number; meshMs: number; mesh?: PartMesh }
type Check = { name: string; ok: boolean; value: number; limit: string };

// The cache: parts already built at the same values (family, rod, fits, options, code), newest last, at most CACHE_MAX
// (the OCCT shapes live in the wasm heap). Going back to settings seen before is then instant, and a part that did not
// change (the hook clamp a hook hangs in, when only the hook changes) is not built again. A part is cached only when it
// built and passed its guards; an injected failure (the test hook) is never looked up or kept.
const CACHE_MAX = 28;
const cache = new Map<string, Built>();
/** The mating verdict of a main set, with the very parts it was run on: the same parts are not checked twice (the page's
 *  builds; a kit always runs its checks). */
const verdicts = new Map<string, { parts: Built[]; checks: Check[] }>();
/** Parts a kit is using while it runs (never evicted meanwhile). */
const pinned = new Set<Built>();
const keyOf = (set: BuildSet) => JSON.stringify([set.family, set.rod, set.fits, set.options]);
const cacheKey = (set: BuildSet, code: string) => JSON.stringify([set.family, set.rod, set.fits, set.options, code]);
function cached(set: BuildSet, code: string): Built | undefined {
  const k = cacheKey(set, code), b = cache.get(k);
  if (b) { cache.delete(k); cache.set(k, b); }                            // the newest again
  return b;
}
function keep(set: BuildSet, code: string, b: Built) {
  cache.set(cacheKey(set, code), b);
  const inUse = new Set(current ? current.shapes.values() : []);
  for (const [k, x] of cache) {
    if (cache.size <= CACHE_MAX) break;
    if (inUse.has(x) || pinned.has(x)) continue;
    cache.delete(k);
    x.shape.delete();
    for (const [vk, v] of verdicts) if (v.parts.includes(x)) verdicts.delete(vk);
  }
}

/** The last build: its id and the parts it showed (kept for the downloads). */
let current: { id: number; shapes: Map<string, Built> } | null = null;
/** Builds up to this id are cancelled (a newer one is waiting): they stop after the part they are making. */
let cancelled = 0;
/** Requests waiting behind a build ahead (anything the visitor asked for), and the page's own stop: either stops it. */
let waiting = 0, stopAhead = false;
// a pause for the messages that came meanwhile (a cancel) between two parts: one macrotask
const channel = new MessageChannel();
let wake: (() => void) | null = null;
channel.port1.onmessage = () => { const w = wake; wake = null; w?.(); };
const breath = () => new Promise<void>((resolve) => { wake = resolve; channel.port2.postMessage(0); });

/** One part of a set: built and guarded, or an error. */
function buildPart(set: BuildSet, code: string, inject?: Inject): { shape: Shape3D; spec: AnySpec } {
  const f = family(set.family), p = f.params(set.rod, set.fits, set.options);
  const spec = partsOf(f, p).find((s) => s.code === code);
  if (!spec) throw new Error(`unknown part ${code}`);
  if (inject?.code === code && inject.kind === 'throw') throw new Error('injected failure (test hook)');
  let shape = spec.build(p);
  // Test hook, as the sweep's self-test: a second solid next to the part must trip the one-valid-solid guard below.
  if (inject?.code === code && inject.kind === 'two-solids') shape = makeCompound([shape, box([1, 1, 1], [400, 0, 0])]) as unknown as Shape3D;
  try {
    guardPart(`${set.family} ${code}`, shape, spec.volumeRange(p), spec.solids ?? 1, spec.innerShells ?? 0);
  } catch (err) {
    shape.delete();
    throw err;
  }
  return { shape, spec };
}
/** A part of a set, from the cache or built now (and kept); `fresh` when built now. */
function partOf(set: BuildSet, code: string, inject?: Inject): { b: Built; fresh: boolean } {
  const hit = inject?.code === code ? undefined : cached(set, code);
  if (hit) return { b: hit, fresh: false };
  const t = performance.now();
  const part = buildPart(set, code, inject);
  const b: Built = { ...part, buildMs: ms(t), meshMs: 0, volume: volumeArea(part.shape).volume, solids: part.spec.solids ?? 1 };
  if (inject?.code !== code) keep(set, code, b);
  return { b, fresh: true };
}
function meshOf(b: Built): PartMesh {
  if (!b.mesh) {
    const t = performance.now();
    const m = b.shape.mesh(VIEW_MESH), e = b.shape.meshEdges(VIEW_MESH);
    b.mesh = { vertices: Float32Array.from(m.vertices), normals: Float32Array.from(m.normals),
      triangles: Uint32Array.from(m.triangles), edges: Float32Array.from(e.lines) };
    b.meshMs = ms(t);
  }
  return b.mesh;
}

/** A main set's family and params for its mating checks. No option may switch any of them off: rail's `global` (the
 *  sweep's once-a-case flag, Node's own) is refused here whoever sends it, so its layout checks always run. */
function checked(set: BuildSet) {
  if ('global' in set.options) throw new Error(`Refused: fit checks cannot be disabled.`);
  const f = family(set.family);
  return { f, p: f.params(set.rod, set.fits, set.options) };
}
const checksOf = (f: ReturnType<typeof family>, p: unknown, shapes: Record<string, Shape3D>): Check[] =>
  f.mating(p, shapes).map((m) => ({ name: m.name, ok: m.ok, value: m.value, limit: m.limit }));

async function build(id: number, sets: BuildSet[], inject?: Inject) {
  const t0 = performance.now();
  current = { id, shapes: new Map() };
  let buildMs = 0, index = 0;
  const count = sets.reduce((s, x) => s + x.codes.length, 0);
  const stop = () => { post({ type: 'done', id, buildMs: Math.round(buildMs * 10) / 10, totalMs: ms(t0), cancelled: true }); };
  for (const set of sets) {
    const built: Record<string, Built> = {};
    for (const code of set.codes) {
      await breath();
      if (cancelled >= id) { stop(); return; }
      const key = partKey(set.family, code);
      post({ type: 'step', id, kind: 'part', key, index: ++index, count });
      const t = performance.now();
      try {
        const { b, fresh } = partOf(set, code, inject);
        if (fresh) buildMs += b.buildMs;
        current.shapes.set(key, b);
        built[code] = b;
        // a copy of the cached mesh goes to the page (not transferred: the cache keeps its own)
        post({ type: 'part', id, key, ok: true, buildMs: b.buildMs, meshMs: b.meshMs, volume: b.volume, solids: b.solids, mesh: meshOf(b), cached: !fresh });
      } catch (err) {
        post({ type: 'part', id, key, ok: false, buildMs: ms(t), error: message(err) });
      }
    }
    // the family's mating checks on every main set, always, when every part of the set built (the page shows nothing
    // as downloadable without them); the verdict of these very parts when they were checked before
    if (set.role === 'main' && Object.keys(built).length === set.codes.length) {
      const t = performance.now();
      try {
        const { f, p } = checked(set);
        const vk = keyOf(set) + JSON.stringify(set.codes), parts = set.codes.map((c) => built[c]);
        const v = verdicts.get(vk);
        if (v && v.parts.length === parts.length && v.parts.every((x, i) => x === parts[i])) {
          post({ type: 'mating', id, family: set.family, checks: v.checks, ms: ms(t), cached: true });
        } else {
          post({ type: 'step', id, kind: 'check', family: set.family });
          await breath();
          if (cancelled >= id) { stop(); return; }
          const checks = checksOf(f, p, Object.fromEntries(set.codes.map((c) => [c, built[c].shape])));
          verdicts.set(vk, { parts, checks });
          post({ type: 'mating', id, family: set.family, checks, ms: ms(t) });
        }
      } catch (err) {
        post({ type: 'mating', id, family: set.family, checks: [], ms: ms(t), error: message(err) });
      }
    }
  }
  post({ type: 'done', id, buildMs: Math.round(buildMs * 10) / 10, totalMs: ms(t0) });
}

/** Build ahead: the sets' parts into the cache (meshed, as a pick would need them), saying nothing on the way; it gives
 *  way to any request after the part in hand. Its parts are used only through the cache, under the cache's rules. */
async function ahead(id: number, sets: BuildSet[]) {
  const t = performance.now();
  let built = 0, hits = 0;
  stopAhead = false;
  for (const set of sets) {
    for (const code of set.codes) {
      await breath();
      if (waiting > 0 || stopAhead) { post({ type: 'ahead', id, built, hits, ms: ms(t), stopped: true }); return; }
      try {
        const { b, fresh } = partOf(set, code);
        meshOf(b);
        if (fresh) built++; else hits++;
      } catch {
        post({ type: 'ahead', id, built, hits, ms: ms(t), stopped: true });
        return;
      }
    }
  }
  post({ type: 'ahead', id, built, hits, ms: ms(t), stopped: false });
}

function stl(shape: Shape3D, spec: AnySpec, code: string) {
  return printStl(shape, spec.printRotation, spec.mesh, `dowel generator ${code}`, spec.pose ?? 'centre').bytes as unknown as Uint8Array;
}

function exportPart(req: Extract<ToWorker, { type: 'export' }>) {
  const { reqId, buildId, key, format } = req;
  const part = current?.id === buildId ? current.shapes.get(key) : undefined;
  if (!part) { post({ type: 'file', reqId, ok: false, error: 'part not built yet' }); return; }
  const t = performance.now();
  try {
    const blob = format === 'stl' ? new Blob([stl(part.shape, part.spec, part.spec.code) as Uint8Array<ArrayBuffer>], { type: 'model/stl' })
      : part.shape.blobSTEP();
    post({ type: 'file', reqId, ok: true, blob, ms: ms(t) });
  } catch (err) {
    post({ type: 'file', reqId, ok: false, error: message(err) });
  }
}

/** A kit, from its settings alone: the worker plans it itself (kitPlan, the page's own code: the sets, the counts, the
 *  files, the list), so no caller can hand it lines, sets, options or a way round its checks. Every set is had whole
 *  (all its family's parts at those values, built now or built and guarded before at the same values) and its family's
 *  mating checks run, always, here; nothing is zipped when a count is not a whole number 1 .. KIT_MAX_LINE, a check
 *  fails, or anything throws. */
function kit(req: Extract<ToWorker, { type: 'kit' }>) {
  const t = performance.now();
  try {
    const plan = kitPlan(req.selection);
    if (plan.refusal) throw new Error(`Kit refused: ${plan.refusal}`);
    for (const l of plan.lines) {
      if (!(Number.isInteger(l.qty) && l.qty >= 1 && l.qty <= KIT_MAX_LINE)) {
        throw new Error(`Kit refused: ${l.qty} of ${l.code} is not a whole number from 1 to ${KIT_MAX_LINE}.`);
      }
    }
    const sets = new Map<string, { set: BuildSet; shapes: Record<string, Built> }>();
    for (const l of plan.lines) if (!sets.has(keyOf(l.set))) sets.set(keyOf(l.set), { set: l.set, shapes: {} });
    const whole = [...sets.values()].map((s) => {
      const { f, p } = checked(s.set);
      return { s, f, p, specs: partsOf(f, p).filter((x) => !x.feature) };
    });
    const total = whole.reduce((n, w) => n + w.specs.length, 0);
    let n = 0;
    for (const { s, f, p, specs } of whole) {
      // the whole set: every printed part of the family at these values, whatever the kit takes of it
      for (const spec of specs) {
        post({ type: 'progress', reqId: req.reqId, progress: { step: 'part', index: ++n, count: total, label: spec.label } });
        const { b } = partOf(s.set, spec.code);
        pinned.add(b);
        s.shapes[spec.code] = b;
      }
      post({ type: 'progress', reqId: req.reqId, progress: { step: 'check', family: s.set.family } });
      const failed = checksOf(f, p, Object.fromEntries(Object.entries(s.shapes).map(([c, x]) => [c, x.shape]))).filter((m) => !m.ok);
      if (failed.length) {
        throw new Error(`Kit refused: fit check failed (${FAMILY_NAME[s.set.family] ?? s.set.family}): ${plainWords(failed.map((m) => m.name).join('; '))}.`);
      }
    }
    post({ type: 'progress', reqId: req.reqId, progress: { step: 'zip' } });
    const files: [string, Uint8Array][] = [];
    const enc = new TextEncoder();
    for (const l of plan.lines) {
      const part = sets.get(keyOf(l.set))!.shapes[l.code];
      if (!part) throw new Error(`Kit refused: missing part ${l.code}.`);
      files.push([l.file, stl(part.shape, part.spec, l.code)]);
    }
    for (const [name, text] of Object.entries(plan.text)) files.push([name, enc.encode(text)]);
    const blob = new Blob([zip(files) as Uint8Array<ArrayBuffer>], { type: 'application/zip' });
    post({ type: 'file', reqId: req.reqId, ok: true, blob, ms: ms(t) });
  } catch (err) {
    post({ type: 'file', reqId: req.reqId, ok: false, error: message(err) });
  } finally {
    pinned.clear();
  }
}

// Messages are handled one at a time, after the wasm is loaded.
const ready = (async () => {
  const t = performance.now();
  // the wasm sits next to worker.js (generator/ on the site); print / printErr: the OCCT STEP writer reports its transfer
  // statistics on stdout.
  const oc = await (opencascade as unknown as (m: object) => Promise<unknown>)({
    locateFile: () => new URL('replicad_single.wasm', self.location.href).href, print: () => {}, printErr: () => {},
  });
  setOC(oc as Parameters<typeof setOC>[0]);
  post({ type: 'ready', wasmMs: ms(t) });
})();
// a wasm that did not load (gone since the page loaded, or the connection dropped: it does not answer) is the page's
// "didn't load completely" state, not an error; a wasm that answers and still fails is the builder's own error
ready.catch(async (err) => {
  let missing = false;
  try { missing = !(await fetch(new URL('replicad_single.wasm', self.location.href), { method: 'HEAD', cache: 'no-store' })).ok; } catch { missing = true; }
  post(missing ? { type: 'fatal', error: 'the page did not load completely', incomplete: true } : { type: 'fatal', error: `could not load builder: ${message(err)}` });
});
let queue: Promise<void> = Promise.resolve();

ctx.onmessage = (e) => {
  const m = e.data;
  if (m.type === 'cancel') { cancelled = Math.max(cancelled, m.id); return; }          // at once, not queued
  if (m.type === 'stop-ahead') { stopAhead = true; return; }
  if (m.type !== 'ahead') waiting++;                                     // a build ahead gives way to it
  queue = queue.then(() => ready)
    .then(() => {
      if (m.type === 'ahead') return ahead(m.id, m.sets);
      waiting--;
      return m.type === 'build' ? build(m.id, m.sets, m.inject) : m.type === 'export' ? exportPart(m) : kit(m);
    })
    .catch((err) => post({ type: 'fatal', error: message(err) }));
};

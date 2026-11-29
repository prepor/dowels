// Messages between the generator page (app.ts) and its worker (worker.ts). Every build names a registry family
// (src/families/index.ts), its rod, fits and options, and the part codes to build; the worker runs the family's own
// params() and builders, the same guards as src/build.ts, and (when every part of the set is built) its mating checks.
import type { Fits } from '../src/lib/fits.ts';
import type { KitSelection } from './catalog.ts';

/** Test hook: make one part's build throw, or add a second solid so the one-valid-solid guard trips. */
export interface Inject { code: string; kind: 'throw' | 'two-solids' }

export interface PartMesh { vertices: Float32Array; normals: Float32Array; triangles: Uint32Array; edges: Float32Array }

/** One family's build: these parts of `family` at (rod, fits, options); `role` 'main' (the chosen parts) or 'context'
 *  (the mating parts the preview shows them with). The worker runs the family's mating checks on every main set, always:
 *  nothing a caller sends can switch them off. */
export interface BuildSet { family: string; rod: number; fits: Partial<Fits>; options: Record<string, unknown>; codes: string[];
  role: 'main' | 'context' }

/** One kit line: `qty` of part `code` of a set (demo/catalog.ts kitPlan; computed in the worker for the zip). */
export interface KitLine { set: BuildSet; code: string; qty: number; file: string }

export type ToWorker =
  | { type: 'build'; id: number; sets: BuildSet[]; inject?: Inject }
  /** Stop build `id` after the part it is making (a newer one is waiting): it ends with a cancelled 'done'. */
  | { type: 'cancel'; id: number }
  /** Build ahead (README "The generator page"): these sets' parts into the cache, silently; any other request stops it
   *  after the part in hand, and so does 'stop-ahead' (the page hidden). Answered by one 'ahead' message. */
  | { type: 'ahead'; id: number; sets: BuildSet[] }
  | { type: 'stop-ahead' }
  | { type: 'export'; reqId: number; buildId: number; key: string; format: 'stl' | 'step' }
  /** A kit: the kit's settings only; the worker plans it itself (demo/catalog.ts kitPlan: the sets, counts, files and
   *  the list), builds every set whole and runs its mating checks before zipping anything. */
  | { type: 'kit'; reqId: number; selection: KitSelection };

export type FromWorker =
  | { type: 'ready'; wasmMs: number }
  | { type: 'fatal'; error: string; incomplete?: boolean }
  /** What build `id` does now: make part `key` (its `index` of `count`), or run the fit checks of `family`. */
  | { type: 'step'; id: number; kind: 'part'; key: string; index: number; count: number }
  | { type: 'step'; id: number; kind: 'check'; family: string }
  /** cached: the part was built and checked before at these values (the worker's cache), so it was not built again. */
  | { type: 'part'; id: number; key: string; ok: true; buildMs: number; meshMs: number; volume: number; solids: number; mesh: PartMesh; cached: boolean }
  | { type: 'part'; id: number; key: string; ok: false; buildMs?: number; error: string }
  | { type: 'mating'; id: number; family: string; checks: { name: string; ok: boolean; value: number; limit: string }[]; ms: number; error?: string; cached?: boolean }
  | { type: 'done'; id: number; buildMs: number; totalMs: number; cancelled?: boolean }
  /** A build ahead ended: how many parts it built, how many were in the cache already, and whether it was stopped. */
  | { type: 'ahead'; id: number; built: number; hits: number; ms: number; stopped: boolean }
  | { type: 'file'; reqId: number; ok: true; blob: Blob; ms: number }
  | { type: 'file'; reqId: number; ok: false; error: string }
  | { type: 'progress'; reqId: number; progress: KitProgress };

/** How far a kit is, as data, never as text: the page says it in its own words (texts.ts kitProgressText;
 *  the worker's own text once showed "Rail piece E2K (2 rods)" and "Rear saddle"). `label` is the
 *  library's part label, which the page says by its plain name. */
export type KitProgress = { step: 'part'; index: number; count: number; label: string } | { step: 'check'; family: string } | { step: 'zip' };

/** A built part's key in a build: its family and code (a code is unique within a family). */
export const partKey = (family: string, code: string) => `${family}/${code}`;

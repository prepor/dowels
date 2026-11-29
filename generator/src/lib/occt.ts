// Load the OCCT wasm in Node and hand it to replicad. The browser worker (demo/worker.ts) does the same with
// locateFile pointing at the served wasm.
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { setOC } from 'replicad';

export interface OcctTiming { importMs: number; initMs: number }

/** The OCCT wasm compiled once (23 MB): a sweep compiles it in its main thread and hands the module to every worker
 *  thread, which then shares its machine code. Compiled in each of 36 workers it cost 36 copies of the code, all
 *  compiled at once at the start; on a machine short of memory a worker once died of SIGILL in the wasm JIT. */
export async function compileOcct(): Promise<WebAssembly.Module> {
  return WebAssembly.compile(await readFile(fileURLToPath(import.meta.resolve('replicad-opencascadejs/wasm'))));
}

/** Initialise replicad's OpenCascade once per process (or worker thread), from `module` when given (compileOcct's).
 *  print / printErr are silenced: the OCCT STEP writer reports its transfer statistics on stdout. */
export async function initOcct(module?: WebAssembly.Module): Promise<OcctTiming> {
  let t = performance.now();
  const { default: opencascade } = await import('replicad-opencascadejs');
  const importMs = performance.now() - t;
  t = performance.now();
  const shared = module ? {
    instantiateWasm: (imports: WebAssembly.Imports, receive: (i: WebAssembly.Instance, m: WebAssembly.Module) => void) => {
      WebAssembly.instantiate(module, imports).then((instance) => receive(instance, module));
      return {};
    } } : {};
  const oc = await (opencascade as unknown as (m: object) => Promise<unknown>)({ print: () => {}, printErr: () => {}, ...shared });
  setOC(oc as Parameters<typeof setOC>[0]);
  return { importMs: Math.round(importMs * 10) / 10, initMs: Math.round((performance.now() - t) * 10) / 10 };
}

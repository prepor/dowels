// Shapes one stage built and checked, kept for a later stage of the same sources (as OCCT BREP text, in
// ~/.cache/dowel-replicad/shapes/<source hash>/): check.sh's band sweep builds the band supports at Ø18 / 22 / 26 that
// rail C's sweep then fuses into every piece. The key is a hash of every file under src/ plus the shape's own key (the
// family, the part, the rod, the fits), so any change to any source makes new keys; a stage that finds nothing builds
// the shape itself. DOWEL_NO_SHAPE_CACHE=1 turns it off; it is off in the browser (the generator page's worker, where
// node:* are stubs: nothing here runs). Only the newest source hash's directory is kept.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { deserializeShape } from 'replicad';
import type { Shape3D } from 'replicad';

const NODE = typeof process !== 'undefined' && !!process.versions?.node;
const OFF = !NODE || process.env.DOWEL_NO_SHAPE_CACHE === '1';
let SRC = '', ROOT = '';
function roots() {
  if (!SRC) {
    SRC = join(dirname(fileURLToPath(import.meta.url)), '..');
    ROOT = join(process.env.DOWEL_REPLICAD_DEPS ?? join(process.env.HOME ?? '', '.cache/dowel-replicad'), 'shapes');
  }
}

let hash = '';
/** The hash of every file under src/ (paths and contents), once a process. */
function sourceHash(): string {
  if (hash) return hash;
  roots();
  const h = createHash('sha256');
  const walk = (dir: string) => {
    for (const e of readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const p = join(dir, e.name);
      if (e.isDirectory()) walk(p);
      else { h.update(p.slice(SRC.length)); h.update(readFileSync(p)); }
    }
  };
  walk(SRC);
  hash = h.digest('hex').slice(0, 20);
  return hash;
}

const fileOf = (key: unknown) => { const h = sourceHash(); return join(ROOT, h, `${createHash('sha1').update(JSON.stringify(key)).digest('hex')}.brep`); };

/** The shape stored under `key` by an earlier stage of these sources, or null. */
export function loadShape(key: unknown): Shape3D | null {
  if (OFF) return null;
  const file = fileOf(key);
  return existsSync(file) ? deserializeShape(readFileSync(file, 'utf8')) as Shape3D : null;
}

/** Store a built (and checked) shape under `key` for later stages of these sources. */
export function storeShape(key: unknown, shape: Shape3D) {
  if (OFF) return;
  const file = fileOf(key);
  if (existsSync(file)) return;
  const dir = dirname(file);
  if (!existsSync(dir)) {
    mkdirSync(dir, { recursive: true });
    for (const old of readdirSync(ROOT)) {           // older source hashes: never read again
      const p = join(ROOT, old);
      if (old !== sourceHash() && statSync(p).isDirectory()) rmSync(p, { recursive: true, force: true });
    }
  }
  const tmp = `${file}.${process.pid}.${Math.random().toString(36).slice(2)}.tmp`;
  writeFileSync(tmp, shape.serialize());
  renameSync(tmp, file);
}

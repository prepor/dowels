// The build's / sweep's prepared stages of the accessories (src/lib/family.ts runCache: a run's scratch directory, as
// OCCT BREP text): the U holder's collar, cavities and body, each built in its own worker. Outside a run (the
// page, a plain process) runCache.dir is empty: nothing is read or written, every part builds itself.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { deserializeShape } from 'replicad';
import type { Shape3D } from 'replicad';
import { runCache } from '../../lib/family.ts';

const fileOf = (stage: string, key: unknown) => (runCache.dir
  ? join(runCache.dir, `accessories-${stage}-${createHash('sha1').update(JSON.stringify(key)).digest('hex')}.brep`) : '');

/** The shape a prepare stage left for these parameters (`key`), or null. */
export function stageShape(stage: string, key: unknown): Shape3D | null {
  const file = fileOf(stage, key);
  return file && existsSync(file) ? deserializeShape(readFileSync(file, 'utf8')) as Shape3D : null;
}

/** Leave a stage's shape for the run's later stages and parts (no-op outside a run). */
export function storeStage(stage: string, key: unknown, shape: Shape3D) {
  const file = fileOf(stage, key);
  if (!file || existsSync(file)) return;
  const tmp = `${file}.${process.pid}.${Math.random().toString(36).slice(2)}.tmp`;   // sweep workers share a pid
  writeFileSync(tmp, shape.serialize());
  renameSync(tmp, file);
}

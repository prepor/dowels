// Type-check src/ and demo/ with the pinned TypeScript from the dependency cache. The tsconfig is generated in the
// cache (it needs the cache's absolute node_modules path), so nothing machine-specific is committed here.
//   node typecheck.mjs
import { spawnSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const DEPS = process.env.DOWEL_REPLICAD_DEPS ?? `${homedir()}/.cache/dowel-replicad`;
const config = join(DEPS, 'tsconfig.generator.json');
writeFileSync(config, JSON.stringify({
  compilerOptions: {
    target: 'es2023', module: 'esnext', moduleResolution: 'bundler', lib: ['es2023', 'dom'], strict: true,
    noEmit: true, allowImportingTsExtensions: true, erasableSyntaxOnly: true, skipLibCheck: true,
    types: ['node'], typeRoots: [join(DEPS, 'node_modules/@types')],
    // three ships no types: they come from @types/three, whose addons live under examples/jsm.
    paths: { 'three': [join(DEPS, 'node_modules/@types/three')],
      'three/addons/*': [join(DEPS, 'node_modules/@types/three/examples/jsm/*')], '*': [join(DEPS, 'node_modules/*')] },
  },
  include: [join(HERE, 'src/**/*.ts'), join(HERE, 'demo/**/*.ts')],
}, null, 2));
const t = performance.now();
const r = spawnSync(join(DEPS, 'node_modules/.bin/tsc'), ['-p', config], { stdio: 'inherit' });
console.log(`typecheck ${r.status === 0 ? 'PASS' : 'FAIL'} (${((performance.now() - t) / 1000).toFixed(1)} s)`);
process.exit(r.status ?? 1);

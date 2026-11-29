// Every script that reads or writes the generator's out/ takes it from DOWEL_OUT (another out/: a run beside another,
// a test, a copy), its default generator/out. Read from the files (no Git: a plain copy reads the same): every Python,
// TypeScript, JavaScript and shell file of generator/ (node_modules, out/ and the reports aside) and ../web/pipeline/,
// its comments and docstrings taken out; a line of code that names the out folder as a path (a string 'out', 'out/...',
// 'generator/out...', or 'generator' / 'out') must read DOWEL_OUT on that same line (the default of the variable it
// defines); every other path into out/ is made from that variable.
//   node out_check.mjs            (from generator/; check.sh runs it)
// Negatives: the same rule on lines that write out/ by its name (TypeScript, Python, a join, a project path).
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const T0 = performance.now();
const HERE = dirname(fileURLToPath(import.meta.url)), PROJECT = join(HERE, '..');
const SKIP = new Set(['node_modules', 'out', 'reports', 'screenshots', '__pycache__', '.git', 'dist']);
const KINDS = /\.(py|ts|mjs|js|sh)$/;
/** The files read: [path relative to the project]. */
function filesUnder(dir) {
  return readdirSync(dir).flatMap((n) => {
    if (SKIP.has(n) || n.startsWith('.')) return [];
    const p = join(dir, n);
    return statSync(p).isDirectory() ? filesUnder(p) : KINDS.test(n) ? [relative(PROJECT, p)] : [];
  });
}
/** `text`'s lines of code (comments and docstrings blanked, line numbers kept). */
export function codeLines(text, file) {
  let t = text;
  if (file.endsWith('.py')) t = t.replace(/("""|''')[\s\S]*?\1/g, (m) => m.replace(/[^\n]/g, ' '));
  if (/\.(ts|mjs|js)$/.test(file)) t = t.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' '));
  const lead = file.endsWith('.py') || file.endsWith('.sh') ? /^\s*#/ : /^\s*\/\//;
  const tail = file.endsWith('.py') || file.endsWith('.sh') ? /\s#\s.*$/ : /\s\/\/\s.*$/;
  return t.split('\n').map((l) => (lead.test(l) ? '' : l.replace(tail, '')));
}
const NAMES_OUT = /(['"`])out(?:\/[^'"`]*)?\1|(['"`])generator\/out(?:\/[^'"`]*)?\2|['"]generator['"]\s*\/\s*['"]out['"]/;
/** The lines of `text` (file `file`) that name the out folder without DOWEL_OUT: [problem]. */
export function outProblems(file, text) {
  return codeLines(text, file).flatMap((l, i) => (NAMES_OUT.test(l) && !l.includes('DOWEL_OUT')
    ? [`${file}:${i + 1}: names out/ without DOWEL_OUT: ${l.trim().slice(0, 110)}`] : []));
}

const files = [...filesUnder(HERE), ...filesUnder(join(PROJECT, 'web', 'pipeline'))]
  .filter((f) => f !== 'generator/out_check.mjs');   // this check (its negatives name out/ on purpose)
const got = files.flatMap((f) => outProblems(f, readFileSync(join(PROJECT, f), 'utf8')));
const readers = files.filter((f) => readFileSync(join(PROJECT, f), 'utf8').includes('DOWEL_OUT')).length;
for (const p of got) console.log(`    ${p}`);
let good = got.length === 0 && readers > 10;
console.log(`    ${files.length} files read, ${readers} of them read DOWEL_OUT; ${got.length} lines name out/ by itself`);
for (const [label, file, line] of [
  ['TypeScript writing out/ by name', 'generator/src/x.ts', "writeFileSync('out/accessories/x.json', s);"],
  ['TypeScript in a template', 'generator/src/x.ts', 'mkdirSync(`out/accessories/sweep`, { recursive: true });'],
  ['Python reading out/ by name', 'generator/src/x.py', "root = Path('out/accessories/calibration')"],
  ['a join to out', 'generator/demo/x.mjs', "const OUT = join(HERE, '..', 'out');"],
  ['the project path to out', 'web/pipeline/x.py', "OUT = DWS / 'generator' / 'out'"],
  ['a path string from the project', 'generator/src/x.py', "(ROOT / 'generator/out/holders/x.json').write_text(t)"],
]) {
  const caught = outProblems(file, `${line}\n`).length === 1;
  good &&= caught;
  console.log(`    negative, ${label}: ${caught ? 'caught' : 'MISSED'}`);
}
const control = outProblems('generator/src/x.ts', "const OUT = process.env.DOWEL_OUT ?? join(HERE, '..', 'out');\n// writes out/x\nconsole.log('the same as out/band');\n");
good &&= control.length === 0;
console.log(`    control, the variable's default, a comment and a message: ${control.length ? `REFUSED (${control.join('; ')})` : 'allowed'}`);
console.log(`out folder: ${good ? 'OK' : 'FAIL'} (${((performance.now() - T0) / 1000).toFixed(1)} s)`);
process.exit(good ? 0 : 1);

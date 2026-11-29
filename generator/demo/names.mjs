// The static name scan of a built site (the page check `names`, demo/smoke.mjs, runs it too): no maintainer's name, no
// login name or home folder of the machine that built it, no absolute home path (/Users/<name>/, /home/<name>/,
// C:\Users\; the one allowed: /home/web_user, the OCCT wasm's own virtual home) in any file's name or bytes.
//   node demo/names.mjs --root <built folder>          (prints its time; negatives on the same files, in memory)
// It reads only the built files. It does NOT cover what the page makes in a browser (a kit zip, an STL, a STEP and
// their names): the full check is `names` in page.sh (headless Chrome), a local gate before a push.
import { readFileSync, readdirSync } from 'node:fs';
import { homedir, userInfo } from 'node:os';
import { join, relative, sep } from 'node:path';
import { pathToFileURL } from 'node:url';

export const HOME_PATH = /\/Users\/[^/\s"'`]+\/|\/home\/(?!web_user\b)[^/\s"'`]+\/|[A-Za-z]:\\Users\\/;
/** Logins too common to name anyone (GitHub's runner is `runner`), as check-public.mjs: not looked for. */
const COMMON_LOGINS = new Set(['runner', 'user', 'root', 'admin', 'ubuntu', 'vagrant', 'node', 'builder']);
/** This machine's home folder and login name (longer than 2 characters, the login unless a common one). */
export const LOCAL = [homedir(), ...[userInfo().username].filter((x) => !COMMON_LOGINS.has(x))].filter((x) => x && x.length > 2);
/** The first name or path found in a file's name and bytes, or '' (`local`: the machine's home and login). */
export const nameProblem = (name, bytes, local = LOCAL) => {
  const text = `${name}\n${Buffer.from(bytes).toString('latin1')}`;
  const m = text.match(/andrey|rudenko/i) ?? text.match(HOME_PATH) ?? local.map((x) => (text.includes(x) ? [x] : null)).find(Boolean);
  return m ? m[0] : '';
};
export const named = (name, bytes) => !!nameProblem(name, bytes);
export function filesUnder(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? filesUnder(join(dir, e.name)) : [join(dir, e.name)]));
}
/** Every file of a built folder with what was found in it: [[path relative to the folder, found]]. */
export function scan(root) {
  return filesUnder(root).map((f) => { const rel = relative(root, f).split(sep).join('/'); return [rel, nameProblem(`/${rel}`, readFileSync(f))]; });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const at = process.argv.indexOf('--root');
  if (at < 0) { console.error('usage: node demo/names.mjs --root <built folder>'); process.exit(2); }
  const root = process.argv[at + 1], t = performance.now();
  const all = scan(root), hits = all.filter(([, w]) => w);
  for (const [f, w] of hits) console.log(`    '${w}' in ${f}`);
  console.log(`  the built site: ${all.length} files, ${hits.length ? `${hits.length} with a name or a home path` : 'no name, no home path, no login name'}`);
  const appAt = all.map(([f]) => f).find((f) => /(^|\/)generator\/app\.js$/.test(f));     // (in the revision folder, r/<digest>/)
  const page = readFileSync(join(root, 'generator', 'index.html')), app = readFileSync(join(root, appAt), 'utf8');
  const caught = [named('generator/index.html', Buffer.concat([page, Buffer.from('<p>Andrey</p>')])),
    named('generator/app.js', Buffer.from(`${app}\n// ../../Users/someone/.cache/dowel-replicad/node_modules/three/build/three.module.js\n`)),
    named('generator/worker.js', Buffer.from('var x = "/home/builder/.cache/x";')), !!nameProblem('generator/app.js', Buffer.from('// /srv/ci-home/x'), ['/srv/ci-home']),   // a machine's home of no home shape
    named('assets/andrey.svg', Buffer.from(''))];
  console.log(`  negatives, the name in a page, a module path from another home, a /home path, a machine's home (synthetic, /srv/ci-home), the name in a file name: ${caught.map((c) => (c ? 'caught' : 'MISSED')).join(', ')}`);
  const ok = all.length > 20 && hits.length === 0 && caught.every(Boolean);
  console.log(`names (static, the built files only; the downloads are page.sh's names check): ${ok ? 'OK' : 'FAIL'} (${((performance.now() - t) / 1000).toFixed(1)} s)`);
  process.exit(ok ? 0 : 1);
}

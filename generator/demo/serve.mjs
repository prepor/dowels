// The site, dowels.prepor.dev, with its generator page, as plain static files: buildSite() is the one build, used by
// the build-only command (what is deployed), site.sh and demo.sh (which serve what it wrote with a plain static file
// server: files only, no server logic) and the checks:
//   /                 the site folder's files (../web, tracked): the main page, 404.html, the licences page, robots.txt,
//                     sitemap.xml, _headers (Cloudflare Pages' response headers), the favicons, and assets/
//   /generator/       the generator page: demo/index.html (the kit's default wall drawn into it) and demo/gen.css on the
//                     site's own assets/site.css and fonts, demo/app.ts and demo/worker.ts bundled by esbuild, the OCCT
//                     wasm next to them, the kit picture's drawings (demo/kit/*.svg) in kit/
//   /licences/        the licences page, its list of what the site ships from others filled in from demo/notices.mjs,
//                     which must agree with the bundles just built (or the build fails)
// The site folder's site.json holds the site's settings: its origin, and the source link ("source": the repository's
// URL, or "" for none): when set, the footer's "Open source." on every page links to it.
//   node --import ./deps.mjs demo/serve.mjs --build-only [--out-dir <dir>]   build only (default: the project's dist/)
//   node --import ./deps.mjs demo/serve.mjs [--port 8770]      build into the cache and serve (sh site.sh; sh demo.sh: 8765)
// demo/smoke.mjs calls startDemo({ port: 0, outDir }) for a free port and its own build directory, or serveStatic() on a
// folder already built (--site <dir>).
import { build } from 'esbuild';
import { createHash } from 'node:crypto';
import { createServer } from 'node:http';
import { constants, copyFileSync, createReadStream, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import { basename, dirname, extname, join, parse, posix, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { DEPS } from '../deps.mjs';
import { components, noticeProblems, noticesHTML } from './notices.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
export const DEFAULT_PORT = 8765;
/** The site folder: the main page (index.html) and its assets (the stylesheet, the fonts and the drawings the generator
 *  page shares). DOWEL_SITE overrides it. */
export const SITE = resolve(process.env.DOWEL_SITE ?? join(HERE, '..', '..', 'web'));
/** The project's own dist/: the build-only command's default folder (what the workflow deploys). */
export const DIST = resolve(HERE, '..', '..', 'dist');
/** The site folder's files the build copies to the site's root as they are (with assets/, whole). */
export const ROOT_FILES = ['index.html', '404.html', 'licences/index.html', 'robots.txt', 'sitemap.xml', '_headers',
  'favicon.ico', 'favicon.svg', 'apple-touch-icon.png', 'icon-192.png'];
/** The pages; each footer says "Open source." once, linked to the source when site.json names one. */
export const PAGES = ['index.html', 'generator/index.html', '404.html', 'licences/index.html'];
/** The site's settings (site.json): { origin, source }. */
export const settingsOf = (site = SITE) => JSON.parse(readFileSync(join(site, 'site.json'), 'utf8'));

// The families' Node-only paths (a build's or a sweep's run cache, the shape cache across stages: src/lib/shapeCache.ts,
// src/families/rail/parts.ts, src/families/accessories/stages.ts) never run in the browser (no run cache there), but
// their modules import node:fs / path / url / crypto. These stubs stand in: each function throws if it is ever called.
// A name not listed here fails the bundle (esbuild: no matching export), never the page.
const NODE_STUBS = {
  'node:fs': ['existsSync', 'readFileSync', 'writeFileSync', 'renameSync', 'mkdirSync', 'readdirSync', 'rmSync', 'statSync'],
  'node:path': ['join', 'dirname', 'resolve'],
  'node:url': ['fileURLToPath'],
  'node:crypto': ['createHash'],
};
const nodeStubs = { name: 'node-stubs', setup(b) {
  b.onResolve({ filter: /^node:/ }, (a) => ({ path: a.path, namespace: 'node-stub' }));
  b.onLoad({ filter: /.*/, namespace: 'node-stub' }, (a) => ({ loader: 'js', contents: (NODE_STUBS[a.path] ?? [])
    .map((n) => `export const ${n} = () => { throw new Error('${a.path} ${n}: not available in the browser'); };`).join('\n') }));
} };

// ------------------------------------------------------------------------------------------------ the output
// The build never deletes, replaces or renames over anything (README "Building and deploying the site"): no rm, unlink
// or rmdir and no overwriting write anywhere on its path (sitecheck.mjs build reads this file for them). It makes the
// whole site in memory first (Site); then every file it writes is an exclusive create in a folder this run created.
// - buildCached(): into the dependency cache, built/<digest>/, named by the build's own content (the digest of its
//   record). An existing complete built/<digest>/ is verified file by file against the record and reused: nothing is
//   written. Otherwise the files go into a fresh temporary folder beside it (mkdtemp), which one rename moves into
//   place once the name is checked free. A build stopped half-way leaves its temporary folder; the next one makes another.
// - buildSite(outDir): an output folder that is absent, or an existing empty real folder, receives the files (copied
//   from built/<digest>/, cloned where the file system can). One that holds a complete build of exactly these bytes
//   (verified) is left as it is: nothing written. Anything else, and a link anywhere on its path, is refused before
//   anything is touched: remove it yourself and build again. A build that fails leaves what it wrote.
// The record (MARKER) lists every file and its sha256: it is how a build is verified, never what anything is removed by.
export const MARKER = '.dowels-site-build';
const RECORD_HEAD = 'A site built by generator/demo/serve.mjs: every file of it, its sha256 and its path. It is checked against the files, and nothing else.\n';
const sha256 = (b) => createHash('sha256').update(b).digest('hex');
/** A record's text: [path, sha256] for every file, sorted. */
export const recordText = (entries) => RECORD_HEAD + [...entries].sort((x, y) => (x[0] < y[0] ? -1 : 1)).map(([p, h]) => `${h}  ${p}\n`).join('');
/** Why `rel` is not a normalised path inside the folder ('' when it is): no absolute path, no empty, . or .. segment. */
export function relPathProblem(rel) {
  if (typeof rel !== 'string' || rel === '') return 'is empty';
  if (rel.startsWith('/') || /^[A-Za-z]:/.test(rel) || rel.includes('\\')) return 'is absolute or not a plain path';
  if (/[\0\n\r]/.test(rel)) return 'holds a control character';
  const parts = rel.split('/');
  if (parts.some((x) => x === '')) return 'has an empty segment';
  if (parts.some((x) => x === '.' || x === '..')) return 'has a . or .. segment';
  return '';
}
/** A record's entries, Map(path -> sha256), or { why }. */
export function recordEntries(text) {
  if (!text.startsWith(RECORD_HEAD)) return { why: 'is not a record this build wrote' };
  const body = text.slice(RECORD_HEAD.length), entries = new Map();
  if (body && !body.endsWith('\n')) return { why: 'does not end its last line' };
  for (const line of body ? body.slice(0, -1).split('\n') : []) {
    const m = line.match(/^([0-9a-f]{64}) {2}(.+)$/);
    const bad = !m ? 'does not parse' : relPathProblem(m[2]) || (m[2] === MARKER || entries.has(m[2]) ? 'is listed twice or is the record' : '');
    if (bad) return { why: `has a line that ${bad === 'does not parse' ? bad : `lists a path that ${bad}`} (${JSON.stringify(line.slice(0, 70))})` };
    entries.set(m[2], m[1]);
  }
  return { entries };
}
/** Every entry under `dir`, never following a link: [[path relative to dir, 'dir' | 'file' | 'link' | 'other']]. */
function entriesOf(dir) {
  const out = [];
  const walk = (rel) => {
    for (const e of readdirSync(rel ? join(dir, rel) : dir, { withFileTypes: true })) {
      const r = rel ? `${rel}/${e.name}` : e.name;
      const kind = e.isSymbolicLink() ? 'link' : e.isDirectory() ? 'dir' : e.isFile() ? 'file' : 'other';
      out.push([r, kind]);
      if (kind === 'dir') walk(r);
    }
  };
  walk('');
  return out;
}
const ancestors = (rel) => rel.split('/').slice(0, -1).map((_, i, a) => a.slice(0, i + 1).join('/'));
const lstatExists = (p) => { try { lstatSync(p); return true; } catch { return false; } };
/** Why `dir` is not a complete build with the record `record` ('' when it is): walked without following a link, it
 *  holds exactly the record's files, the record and the folders on their way, each file with the bytes listed. */
export function verifyBuild(dir, record) {
  const m = recordEntries(record);
  if (m.why) return `its record ${m.why}`;
  let mark = '';
  try { if (lstatSync(join(dir, MARKER)).isFile()) mark = readFileSync(join(dir, MARKER), 'utf8'); } catch { /* none */ }
  if (mark !== record) return mark ? 'its record is another build\'s' : `it holds no ${MARKER} (not complete)`;
  const ways = new Set([...m.entries.keys()].flatMap(ancestors)), seen = new Set();
  for (const [r, kind] of entriesOf(dir)) {
    if (r === MARKER) continue;
    if (kind === 'dir' && ways.has(r)) continue;
    if (kind !== 'file' || !m.entries.has(r)) return `${r} is not part of it`;
    if (sha256(readFileSync(join(dir, r))) !== m.entries.get(r)) return `${r} is not the bytes it lists`;
    seen.add(r);
  }
  const missing = [...m.entries.keys()].filter((f) => !seen.has(f));
  return missing.length ? `${missing[0]} is missing` : '';
}

/** The site in memory: path -> { data: Buffer } or { from: a file to copy } (the wasm, 22 MB: cloned, never read in). */
class Site {
  constructor() { this.files = new Map(); }
  at(rel) { const why = relPathProblem(rel); if (why) throw new Error(`the build would make ${rel}, which ${why}`); return rel; }
  put(rel, data) { this.files.set(this.at(rel), { data: Buffer.from(data) }); }
  copy(from, rel, skip = () => false) {                         // a file, or a folder's files (.DS_Store left out)
    if (statSync(from).isDirectory()) { for (const n of readdirSync(from).sort()) if (n !== '.DS_Store' && !skip(n)) this.copy(join(from, n), `${rel}/${n}`, skip); }
    else this.files.set(this.at(rel), { from });
  }
  has(rel) { return this.files.has(rel); }
  read(rel) { const f = this.files.get(rel); return f ? (f.data ?? readFileSync(f.from)) : null; }
  size(rel) { const f = this.files.get(rel); return f.data ? f.data.length : statSync(f.from).size; }
  move(from, to) { const f = this.files.get(from); this.files.delete(from); this.files.set(this.at(to), f); }   // (in memory)
  record() { return recordText([...this.files.keys()].map((f) => [f, sha256(this.read(f))])); }
}
/** Write `files` (Map path -> { data } | { from }) into `dir`, a folder this run created or found empty: every folder
 *  below it made here, every file an exclusive create (a file or folder that appears meanwhile stops the build and is
 *  left as it is), the record last (a folder without it is not a complete build). */
function writeInto(dir, files, record) {
  const made = new Set();
  for (const [rel, f] of [...files].sort((x, y) => (x[0] < y[0] ? -1 : 1))) {
    for (const a of ancestors(rel)) if (!made.has(a)) { mkdirSync(join(dir, a)); made.add(a); }
    if (f.from) copyFileSync(f.from, join(dir, rel), constants.COPYFILE_EXCL | constants.COPYFILE_FICLONE);
    else writeFileSync(join(dir, rel), f.data, { flag: 'wx' });
  }
  writeFileSync(join(dir, MARKER), record, { flag: 'wx' });
}
/** Where the build writes in the dependency cache (site.sh, demo.sh, the checks): built/<digest>/, one a build. */
export const BUILT = join(DEPS, 'built');
/** The site built into the cache (made, or found there and verified): { dir, digest, record, reused, ...the build }. */
export async function buildCached({ settings = settingsOf(), cache = BUILT } = {}) {
  const t = performance.now();
  for (const f of ['site.json', 'assets/site.css', 'assets/fonts', ...ROOT_FILES]) {
    if (!existsSync(join(SITE, f))) throw new Error(`the site folder has no ${f} (${SITE}): the build copies it (page.py writes the pages, pipeline/site_images.py the favicons)`);
  }
  const site = new Site(), r = await makeSite(site, settings, t), record = site.record();
  const digest = sha256(record).slice(0, 16), dir = join(cache, digest);
  mkdirSync(cache, { recursive: true });                          // the cache folder and its parents (a fresh dependency folder)
  const info = { ...r, files: site.files.size + 1, bytes: r.bytes + Buffer.byteLength(record), digest, record, site };
  if (lstatExists(dir)) {
    const why = lstatSync(dir).isDirectory() ? verifyBuild(dir, record) : 'it is not a folder (a link, or a file)';
    if (why) throw new Error(`${dir} is there but is not this build (${why}): remove it yourself and build again`);
    return { ...info, dir, reused: true };
  }
  const tmp = mkdtempSync(join(cache, `.${digest}.tmp-`));       // this run's own folder: written whole, then moved
  writeInto(tmp, site.files, record);
  if (lstatExists(dir)) {                                          // another build of the same bytes got there first
    const why = verifyBuild(dir, record);
    if (why) throw new Error(`${dir} appeared and is not this build (${why}); this build is in ${tmp}`);
    return { ...info, dir, reused: true, left: tmp };
  }
  renameSync(tmp, dir);                                            // the one rename: onto a name checked free just above
  return { ...info, dir, reused: false };
}

/** The real path of `p`: its existing part resolved (every symbolic link on the way followed), the rest appended. */
export function realOf(p) {
  let cur = resolve(p);
  const rest = [];
  while (!existsSync(cur)) {
    const up = dirname(cur);
    if (up === cur) break;
    rest.unshift(basename(cur));
    cur = up;
  }
  return join(existsSync(cur) ? realpathSync(cur) : cur, ...rest);
}

/** What `outDir` is, decided before anything is touched: { why } when the build must refuse it; else { dir, state }:
 *  'absent', 'empty' or 'built' (a complete build: its record). The rule: no symbolic link anywhere on its path (every
 *  existing component lstat-ed); not the home folder or a filesystem root; not inside the sources nor holding them
 *  (inside the project only its dist/); absent, an empty real folder, or a complete build (verified). */
export function outDirState(outDir) {
  const dir = resolve(outDir);
  for (let a = dir, up = dirname(a); ; a = up, up = dirname(a)) {
    let st = null;
    try { st = lstatSync(a); } catch { /* not there (yet) */ }
    if (st?.isSymbolicLink()) return { why: `${a} is a symbolic link: name a folder with no link on its path` };
    if (st && a !== dir && !st.isDirectory()) return { why: `${a} is not a folder` };
    if (up === a) break;
  }
  const project = realOf(resolve(HERE, '..', '..')), dist = join(project, 'dist');
  if (dir === realOf(homedir())) return { why: `${dir} is the home folder` };
  if (dir === parse(dir).root) return { why: `${dir} is a filesystem root` };
  for (const src of [project, realOf(SITE), realOf(resolve(HERE, '..'))]) {
    if (dir === src || src.startsWith(dir + sep)) return { why: `${dir} holds the sources (${src})` };
    if (dir.startsWith(src + sep) && dir !== dist) return { why: `${dir} is inside the sources (${src}); inside the project only its dist/ may be built into` };
  }
  if (!lstatExists(dir)) return { dir, state: 'absent' };
  if (!lstatSync(dir).isDirectory()) return { why: `${dir} is not a folder` };
  if (!readdirSync(dir).length) return { dir, state: 'empty' };
  let record = '';
  try { if (lstatSync(join(dir, MARKER)).isFile()) record = readFileSync(join(dir, MARKER), 'utf8'); } catch { /* none */ }
  const why = record ? verifyBuild(dir, record) : `it holds no ${MARKER}`;
  if (!why) return { dir, state: 'built', record };
  return { why: `${dir} is not empty and not a complete build (${why}): remove it yourself and build again, or name another folder` };
}
/** Why the build may not write `outDir`, or '' (outDirState's verdict). */
export const outDirProblem = (outDir) => outDirState(outDir).why ?? '';

/** The whole site as static files in `outDir`, which must be absent or an empty real folder, or hold this very build
 *  (then nothing is written). Returns the build's numbers and digest, and `wrote`. */
export async function buildSite(outDir, { settings = settingsOf(), cache = BUILT } = {}) {
  const before = outDirState(outDir);
  if (before.why) throw new Error(`refusing to build the site into ${outDir}: ${before.why}`);
  const c = await buildCached({ settings, cache });
  const now = outDirState(outDir);                                 // what is there now, after the build in memory
  if (now.why) throw new Error(`refusing to build the site into ${outDir}: ${now.why}`);
  if (now.state === 'built') {
    if (now.record !== c.record) throw new Error(`refusing to build the site into ${outDir}: it holds another build: remove it yourself and build again`);
    return { ...c, outDir: now.dir, wrote: false };
  }
  try {
    if (now.state === 'absent') { mkdirSync(dirname(now.dir), { recursive: true }); mkdirSync(now.dir); }   // this run's folder
    writeInto(now.dir, new Map([...c.site.files.keys()].map((f) => [f, { from: join(c.dir, f) }])), c.record);
  } catch (err) {
    throw new Error(`the build stopped writing into ${now.dir} (${err.message}); what it wrote is left there: remove it yourself and build again`);
  }
  const why = verifyBuild(now.dir, c.record);
  if (why) throw new Error(`${now.dir} is not this build after writing it (${why}): something else wrote into it; it is left as it is`);
  return { ...c, outDir: now.dir, wrote: true };
}

/** A page's footer with the source link: "Open source." linked to `source`, or left as it is when there is none. */
export function withSource(html, source, page) {
  const at = '<p class="cap">Open source.';
  const n = html.split(at).length - 1;
  if (n !== 1) throw new Error(`${page}: its footer must say "Open source." once (found ${n})`);
  if (source && !/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(source)) throw new Error(`site.json: the source is not a GitHub repository's URL: ${source}`);
  return source ? html.replace(at, `<p class="cap"><a href="${source}">Open source.</a>`) : html;
}

/** Every file of a built folder, relative and sorted. */
export function filesOf(dir) {
  const walk = (d) => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
  return walk(dir).map((f) => relative(dir, f).split(sep).join('/')).sort();
}
/** One sha256 over every file's path and bytes: two builds with the same digest are byte for byte the same. */
export function digestOf(dir) {
  const h = createHash('sha256');
  for (const f of filesOf(dir)) h.update(`${f}\0`).update(readFileSync(join(dir, f))).update('\0');
  return h.digest('hex');
}

/** The site's files, made in `site` (in memory). */
async function makeSite(site, settings, t) {
  const VIRTUAL = '/dowels-site';                                 // esbuild's output folder, never written (write: false)
  for (const f of ROOT_FILES) site.copy(join(SITE, f), f);
  site.copy(join(SITE, 'assets'), 'assets');
  site.copy(join(SITE, 'licences'), 'licences', (n) => n === 'index.html');   // the licence texts no package carries (the page: above)
  // the page, with the kit's default wall drawn into it (the kit picture, demo/kitpic.ts: what a visitor without
  // scripts sees; with scripts the page draws it again from the settings on screen) and the kit's drawings
  const { DEFAULT_KIT, kitPlan } = await import('./catalog.ts');
  const { wallPicture, wallHTML } = await import('./kitpic.ts');
  const wall = wallPicture(DEFAULT_KIT);
  const page = readFileSync(join(HERE, 'index.html'), 'utf8');
  if (!page.includes('<!--kit-wall-->') || !wall || kitPlan(DEFAULT_KIT).refusal) throw new Error('the kit\'s default wall could not be drawn into the page');
  site.put('generator/index.html', page.replace('<!--kit-wall-->', `<p class="kv-lead">${wall.lead}</p>${wallHTML(wall)}`
    + wall.notes.map((n) => `<p class="fine">${n}</p>`).join('')));
  site.copy(join(HERE, 'gen.css'), 'generator/gen.css');
  site.copy(join(HERE, 'kit'), 'generator/kit', (n) => n === 'sprites.ts');   // the drawings' data: in the bundle
  // the bundles must not depend on where they were built: paths relative to the generator folder whatever the working
  // directory, and esbuild's module-path comments (which name the folders the modules came from, the dependency cache
  // in the home folder among them) taken out
  const { metafile, outputFiles } = await build({ entryPoints: { app: join(HERE, 'app.ts'), worker: join(HERE, 'worker.ts') }, bundle: true,
    format: 'esm', platform: 'browser', target: 'es2022', outdir: join(VIRTUAL, 'generator'), nodePaths: [join(DEPS, 'node_modules')],
    absWorkingDir: resolve(HERE, '..'), logLevel: 'error', plugins: [nodeStubs], metafile: true, write: false,
    external: ['module', 'fs', 'path', 'url', 'worker_threads', 'crypto'] });
  const packages = [...new Set(Object.keys(metafile.inputs).map((f) => f.match(/node_modules\/((?:@[^/]+\/)?[^/]+)\//)?.[1]).filter(Boolean))].sort();
  for (const o of outputFiles) {
    const rel = relative(VIRTUAL, o.path).split(sep).join('/');
    site.put(rel, /\.js$/.test(rel) ? o.text.replace(/^\/\/ [^\n]*\.(?:[cm]?[jt]sx?|json)\n/gm, '') : o.contents);
  }
  const wasm = join(dirname(createRequire(join(DEPS, 'package.json')).resolve('replicad-opencascadejs')), 'replicad_single.wasm');
  site.copy(wasm, 'generator/replicad_single.wasm');
  // the licences page: the site's own terms and what it ships from others (demo/notices.mjs); then every page's footer
  // with the source link, if site.json names one
  const read = (rel) => site.read(rel);
  for (const c of components()) for (const tx of c.texts.filter((x) => x.text)) {   // the texts the packages carry, beside the page
    if (site.has(tx.file)) throw new Error(`${tx.file}: written from ${c.name}'s package, and also committed in the site folder`);
    site.put(tx.file, tx.text());
  }
  const lic = site.read('licences/index.html').toString('utf8');
  if (lic.split('<!--notices-->').length !== 2) throw new Error('licences/index.html must hold <!--notices--> once (web/pipeline/page.py writes it)');
  site.put('licences/index.html', lic.replace('<!--notices-->', noticesHTML(settings.source, read)));
  for (const pg of PAGES) site.put(pg, withSource(site.read(pg).toString('utf8'), settings.source, pg));
  const revision = revise(site);
  // the list of what ships from others must be what the bundles hold (it reads them), or nothing is built
  const prefix = `${REVISIONS}/${revision}/`, physical = (rel) => (REVISIONED(rel) ? prefix + rel : rel);
  const names = [...site.files.keys()].map((f) => (f.startsWith(prefix) ? f.slice(prefix.length) : f)).sort();
  const wrong = noticeProblems({ digest: revision, files: names, read: (rel) => site.read(physical(rel)), physical }, { packages });
  if (wrong.length) throw new Error(`the third-party notices (demo/notices.mjs) and the built site disagree:\n  ${wrong.join('\n  ')}`);
  const bytes = [...site.files.keys()].reduce((n, f) => n + site.size(f), 0);
  return { bundleMs: Math.round(performance.now() - t), packages, bytes, revision };
}


// ------------------------------------------------------------------------------------------------ the revision
// Everything a page loads that must match it (a deploy between a page's requests once mixed a
// page, its worker and its wasm of two revisions) lives in one folder named by its content, r/<digest>/, with the same
// layout inside (assets/site.css and its fonts, assets/site.js, generator/gen.css, app.js, worker.js, the wasm, kit/),
// so the relative addresses between those files keep working; the pages point into it. A page can then never load
// another revision's script, worker, wasm, stylesheet, font or kit drawing; those files are cached for good (_headers),
// and a page whose revision is gone says so (app.ts). Stable names: the pages, the favicons, robots.txt, sitemap.xml,
// _headers, the licence texts, the social preview, and the main page's drawings (assets/svg/: an image is complete in
// itself, so a newer drawing in an older page breaks nothing, and a stable name is never gone).
export const REVISIONS = 'r';
export const REVISIONED = (rel) => !rel.endsWith('/') && !rel.endsWith('.html')            // a page (a folder) never
  && ((/^assets\//.test(rel) && !/^assets\/(svg\/|social\.png$)/.test(rel)) || /^generator\/./.test(rel));
/** The revision folder's name in a built site ('' when it has none). */
export function revisionOf(root) {
  const d = join(root, REVISIONS);
  if (!existsSync(d)) return '';
  const names = readdirSync(d).filter((n) => n !== '.DS_Store');
  if (names.length !== 1) throw new Error(`${d}: ${names.length} revisions, a build writes one`);
  return names[0];
}
/** A built site read by the names the pages and the notices use (generator/app.js), wherever the build put them:
 *  { digest, files (those names), read(name) -> Buffer | null, physical(name) }. */
export function siteFiles(root) {
  const digest = revisionOf(root), prefix = digest ? `${REVISIONS}/${digest}/` : '';
  const physical = (rel) => (digest && REVISIONED(rel) ? prefix + rel : rel);
  const files = filesOf(root).map((f) => (prefix && f.startsWith(prefix) ? f.slice(prefix.length) : f));
  const read = (rel) => { const p = join(root, physical(rel)); return rel && existsSync(p) && statSync(p).isFile() ? readFileSync(p) : null; };
  return { digest, files, read, physical };
}
/** A page's address `url` pointed into the revision when it names a revisioned file (from the page at `page`). */
function intoRevision(page, url, digest) {
  if (!url || /^([a-z][a-z0-9+.-]*:|\/\/|#)/i.test(url)) return url;
  const m = url.match(/^([^?#]*)(.*)$/);
  const path = m[1].startsWith('/') ? m[1].slice(1) : posix.normalize(posix.join(posix.dirname(page), m[1])).replace(/^\.\//, '');
  return REVISIONED(path) ? `/${REVISIONS}/${digest}/${path}${m[2]}` : url;
}
/** Move the revisioned files into r/<digest>/ and point the pages at them (in memory); returns the digest. */
function revise(site) {
  const moving = [...site.files.keys()].filter(REVISIONED).sort();
  const h = createHash('sha256');
  for (const f of moving) h.update(`${f}\0`).update(site.read(f)).update('\0');
  const digest = h.digest('hex').slice(0, 16);
  for (const f of moving) site.move(f, `${REVISIONS}/${digest}/${f}`);
  for (const page of PAGES) {
    let html = site.read(page).toString('utf8')
      .replace(/(\s(?:href|src|srcset)=")([^"]*)(")/g, (_, a, v, z) => a + v.split(',').map((part) => {
        const [u, ...rest] = part.trim().split(/\s+/);
        return [intoRevision(page, u, digest), ...rest].join(' ');
      }).join(', ') + z);
    if (page === 'generator/index.html') {                     // the page's own script that starts the worker
      if (html.split("new Worker('worker.js'").length !== 2) throw new Error("generator/index.html must start its worker with new Worker('worker.js' once");
      html = html.replace("new Worker('worker.js'", `new Worker('/${REVISIONS}/${digest}/generator/worker.js'`);
    }
    site.put(page, html);
  }
  return digest;
}

const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8',
  '.mp4': 'video/mp4', '.ico': 'image/x-icon', '.xml': 'application/xml; charset=utf-8' };

/** A plain static file server over `root`, as Cloudflare Pages serves it: a folder's index.html, a folder asked without its
 *  slash sent to it with one, 404 for anything else (with the site's 404.html when it has one), and _headers (Pages'
 *  own settings) never served. */
export async function serveStatic(root, port) {
  const server = createServer((req, res) => {
    const url = new URL(req.url, 'http://x');
    let path;
    try { path = decodeURIComponent(url.pathname); } catch { path = ''; }
    const file = resolve(root, '.' + path);
    if (!path.startsWith('/') || (file !== resolve(root) && !file.startsWith(resolve(root) + sep))) {
      res.writeHead(400, { 'content-type': 'text/plain' }).end('bad path'); return;
    }
    let target = file;
    if (existsSync(file) && statSync(file).isDirectory()) {
      if (!path.endsWith('/')) { res.writeHead(301, { location: `${url.pathname}/${url.search}` }).end(); return; }
      target = join(file, 'index.html');
    }
    if (!existsSync(target) || !statSync(target).isFile() || path === '/_headers') {
      const page = join(root, '404.html');
      if (existsSync(page)) res.writeHead(404, { 'content-type': TYPES['.html'], 'cache-control': 'no-store' }).end(readFileSync(page));
      else res.writeHead(404, { 'content-type': 'text/plain' }).end('not found');
      return;
    }
    res.writeHead(200, { 'content-type': TYPES[extname(target).toLowerCase()] ?? 'application/octet-stream', 'cache-control': 'no-store' });
    createReadStream(target).on('error', () => res.destroy()).pipe(res);
  });
  await new Promise((ok, fail) => {
    server.once('error', fail);
    server.listen(port, '127.0.0.1', ok);
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  // close: also the open keep-alive connections (a browser's), which server.close() alone would wait out
  return { origin, close: () => new Promise((r) => { server.close(r); server.closeAllConnections(); }) };
}

/** Build the site into the cache (built/<digest>/: made, or reused when this very build is there) and serve it;
 *  `url` is the generator page, `home` the main page, `outDir` the folder served. */
export async function startDemo({ port = DEFAULT_PORT, cache = BUILT } = {}) {
  const r = await buildCached({ cache });
  const { origin, close } = await serveStatic(r.dir, port);
  return { url: `${origin}/generator/`, home: `${origin}/`, outDir: r.dir, bundleMs: r.bundleMs, build: r, close };
}

/** What a build holds, for the terminal: files, bytes, the largest files, the digest. */
export function summary(outDir, r) {
  const largest = filesOf(outDir).map((f) => [statSync(join(outDir, f)).size, f]).sort((a, b) => b[0] - a[0]).slice(0, 4);
  return [`${r.files} files, ${(r.bytes / 1e6).toFixed(2)} MB; largest: ${largest.map(([n, f]) => `${f} ${(n / 2 ** 20).toFixed(2)} MiB`).join(', ')}`,
    `digest ${r.digest} (of its record: every path and the sha256 of its bytes; equal digests, equal builds)`];
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const argv = process.argv.slice(2);
  if (argv.includes('--build-only')) {
    const at = argv.indexOf('--out-dir');
    const outDir = at >= 0 ? resolve(argv[at + 1]) : DIST;
    try {
      const t = performance.now();
      const r = await buildSite(outDir);
      console.log(r.wrote ? `site built into ${outDir} in ${((performance.now() - t) / 1000).toFixed(1)} s (node ${process.version}; no server)`
        : `site already built in ${outDir}: this very build, verified file by file; nothing written (${((performance.now() - t) / 1000).toFixed(1)} s)`);
      for (const l of summary(outDir, r)) console.log(`  ${l}`);
      process.exit(0);
    } catch (err) {
      console.error(`site build FAILED: ${err.message ?? err}`);
      process.exit(1);
    }
  }
  if (argv.includes('--build-cached')) {                         // the cache's build (the checks): its folder, last
    try {
      const r = await buildCached();
      console.log(`site ${r.reused ? 'found, verified,' : 'built'} in the cache in ${r.bundleMs} ms${r.left ? ` (a build of the same bytes got there first; this one is left in ${r.left})` : ''}`);
      console.log(r.dir);
      process.exit(0);
    } catch (err) {
      console.error(`site build FAILED: ${err.message ?? err}`);
      process.exit(1);
    }
  }
  const port = argv.includes('--port') ? Number(argv[argv.indexOf('--port') + 1]) : DEFAULT_PORT;
  try {
    const r = await startDemo({ port });
    const { url, home, outDir, bundleMs } = r;
    console.log(`${r.build.reused ? 'found (this very build, verified)' : 'built'} in ${bundleMs} ms: ${outDir} (plain static files: the whole site, as the build-only command writes it)`);
    for (const l of summary(outDir, r.build)) console.log(`  ${l}`);
    console.log(`site:      ${home}`);
    console.log(`generator: ${url}   (Ctrl-C stops it; restart it after a change)`);
  } catch (err) {
    if (err.code === 'EADDRINUSE') {
      console.error(`port ${port} is in use: is the site already running? Open http://127.0.0.1:${port}/ or stop it first.`);
    } else {
      console.error(err.message ?? err);
    }
    process.exit(1);
  }
}

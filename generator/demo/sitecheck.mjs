// Checks on the built site (the folder the build-only command writes, what is deployed). Each part prints its time and
// runs its negatives on the same files changed in memory (nothing on disk is touched). The links and hosts are
// ../web/links.mjs --root, the names demo/names.mjs --root; site-check.sh runs them all, one stage each.
//   node --import ./deps.mjs demo/sitecheck.mjs static <folder>     no browser, no FreeCAD: the deploy workflow runs it
//     limits      no file over 25 MiB, fewer than 20,000 files (Cloudflare Pages' limits), the sizes printed
//     essentials  404.html, the favicons (ico 16/32/48, svg, 180 and 192 px), robots.txt, the sitemap and the 1200 x 630
//                 preview picture are there; on the main page and the generator the canonical address, og:url and
//                 og:image are absolute on the site's origin (site.json) and name a file of the folder; robots.txt names
//                 the sitemap, the sitemap the pages, absolutely; 404.html uses only root-relative addresses
//     headers     _headers: every file has a Cache-Control; a long one (max-age above 0, immutable) only for a file whose
//                 name carries a hash of its content, so a visitor never runs an old script against a new page
//     source      the source link (site.json): every page's "Open source." links to it when set; with none set, no
//                 page links to the maintainer's repositories
//     notices     demo/notices.mjs against the built bundles (what really ships is what the licences page lists, with
//                 its complete licence texts), and the repository's THIRD_PARTY_NOTICES.md as the list writes it
//   node --import ./deps.mjs demo/sitecheck.mjs build      the build never deletes or overwrites: the real build traced
//                 (every export of node:fs, node:fs/promises, node:child_process and worker_threads wrapped, every call
//                 but the reads recorded and of an allowed kind, inside this run's folders by real path, esbuild the
//                 one process; negatives: each kind of change, the calls Node has but no list named, a/../b, a shell), and
//                 read (serve.mjs and every project module it imports), then folders of the check's own: someone else's
//                 folder refused untouched, a link at any level refused, a file saved into the output while the build
//                 runs (and one saved over a built file) left alone and the build failed, a second build writing
//                 nothing, a changed input giving a new built/<digest>/, a build killed half-way leaving its temporary
//                 folder and the next one working; the build-only command twice into two new folders: the same bytes;
//                 the site.sh / demo.sh build (startDemo, built/<digest>/) the same bytes again, and its server hands
//                 every file over unchanged (404.html for a missing one)
//   node --import ./deps.mjs demo/sitecheck.mjs browser <folder>     the generator page of that folder, served from its
//                 root by the plain static server, builds the wall clamp in headless Chrome and the main page's links
//                 reach it (demo/smoke.mjs --site <folder>: the page checks defaults-band and site-link, not a copy);
//                 negative: the same folder without the wasm must fail
//   node --import ./deps.mjs demo/sitecheck.mjs race <folder>       a deploy landing while the page loads: never a file
//                 of the other revision, the one line when its own are gone
//   node --import ./deps.mjs demo/sitecheck.mjs gone <folder>       each revision file gone before the page is whole:
//                 the one line, every control off, nothing handed over
//   node --import ./deps.mjs demo/sitecheck.mjs fresh      site.sh (PORT=0) on a dependency folder holding only
//                 node_modules: it builds into built/<digest>/ and serves; negative: no cache folder made (ENOENT)
//   node --import ./deps.mjs demo/sitecheck.mjs whole <folder> --part 1|2 [--only up|deleted|offline|mutant|late|icons]
//                 the page once whole: from the moment it says, no request to its revision and none by its scripts (the
//                 icon, once in the visit, at a link of the page as served, the one allowed); it works with its
//                 revision deleted and offline, the same bytes
import { execFileSync, spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { constants, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, renameSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { basename, dirname, join, posix, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DEPS } from '../deps.mjs';
import { OCCT_MD, noticeProblems, noticesMarkdown, components } from './notices.mjs';
import { PAGES, REVISIONED, REVISIONS, SITE, buildCached, buildSite, digestOf, filesOf, outDirProblem, revisionOf, serveStatic, settingsOf, siteFiles, startDemo, verifyBuild } from './serve.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const T0 = performance.now();
const [mode, dirArg] = process.argv.slice(2);
let ok = true;
/** Every call in `src` (serve.mjs: the build path) that could delete, truncate, replace or overwrite: [problem]. The
 *  rule: no rm, rmdir, unlink, truncate, append, cp, link or rename call of any form and no node:fs/promises (their
 *  async twins); every writeFileSync an exclusive create (flag 'wx' on its line), every copyFileSync with
 *  COPYFILE_EXCL; exactly one renameSync, the move into place onto a name checked free (renameSync(tmp, dir)); no file
 *  opened or streamed for writing. Read with its comments taken out: JSDoc blocks, // lines and aligned // tails. */
export function buildPathProblems(src) {
  const code = src.replace(/^[ \t]*\/\*[\s\S]*?\*\/[ \t]*$/gm, '').replace(/^[ \t]*\/\/.*$/gm, '').replace(/ {2,}\/\/ .*$/gm, '');
  const out = [];
  for (const m of code.matchAll(/\b(rmSync|rmdirSync|unlinkSync|truncateSync|ftruncateSync|appendFileSync|cpSync|symlinkSync|linkSync|rm|rmdir|unlink|truncate|ftruncate|appendFile|cp|rename|writeFile|copyFile|symlink|link|createWriteStream|openSync|open)\s*\(/g)) {
    out.push(`${m[1]}(: a call that removes, truncates, links or may overwrite`);
  }
  if (/from ['"](node:)?fs\/promises['"]|\.promises\b/.test(code)) out.push('node:fs/promises: the asynchronous calls, none of which the rule reads');
  const calls = (name) => [...code.matchAll(new RegExp(`\\b${name}\\s*\\(`, 'g'))].map((m) => {
    let depth = 0, i = m.index + m[0].length - 1;
    for (; i < code.length; i++) { if (code[i] === '(') depth++; else if (code[i] === ')' && --depth === 0) break; }
    return code.slice(m.index, i + 1);
  });
  calls('writeFileSync').filter((c) => !/\{ flag: 'wx' \}\)$/.test(c)).forEach((c) => out.push(`writeFileSync without an exclusive create (flag 'wx'): ${c.slice(0, 70)}`));
  calls('copyFileSync').filter((c) => !/constants\.COPYFILE_EXCL\b/.test(c)).forEach((c) => out.push(`copyFileSync without COPYFILE_EXCL: ${c.slice(0, 70)}`));
  const renames = calls('renameSync');
  if (renames.length !== 1 || renames[0] !== 'renameSync(tmp, dir)') out.push(`renameSync: ${renames.length} calls (${renames.join('; ').slice(0, 80)}); the one allowed is renameSync(tmp, dir)`);
  return out;
}
// ------------------------------------------------------------------------------------------------ the build's trace
/** The preload a traced build runs first (node --import <it> --import ./deps.mjs ...). It wraps every function and
 *  class that node:fs, node:fs/promises, node:child_process and worker_threads export, and every method of the
 *  FileHandles node:fs/promises opens, before any of the build's modules load (syncBuiltinESMExports: their named
 *  imports see the wrappers too). A call is let through unrecorded only when it is on READS (a stat, a read, a
 *  listing, an existence or access test, a real path, an open, a close, a read stream) and its arguments only read
 *  (READ_ARGS): the names that take a flag or options that can make them create, truncate or write (readFile in its
 *  three forms, open and openSync and the promise open, createReadStream, a read stream constructed) pass only with
 *  the flag absent or exactly a read flag, and a stream only without a file system of its own. Every other call is
 *  recorded, with its arguments, the real paths of its first two (resolved, the existing part's real path taken), the
 *  caller (the first frame outside node and this file) and what it returned, and is judged by traceProblems: a kind
 *  it does not know fails. So a function Node adds later is caught by default. What a recorded call does itself (the
 *  opens writeFileSync makes) is its own and not recorded again; a call made while an allowed read runs (inside Node's
 *  own code, or a getter of its options) is judged by itself, recorded unless it reads too, and marked as made within
 *  that read. A read's work that Node does without an export (the callback and promise readFile open through
 *  internal bindings) is judged by the read's arguments alone. The calls still run: the trace records what the build
 *  does, it does not stop it. */
export const TRACE_MODULE = String.raw`import fs from 'node:fs'; import fsp from 'node:fs/promises'; import cp from 'node:child_process';
import wt from 'node:worker_threads'; import path from 'node:path'; import { syncBuiltinESMExports } from 'node:module';
const log = globalThis.__buildTrace = [], lstat = fs.lstatSync.bind(fs), realpath = fs.realpathSync.bind(fs);
let inside = 0, within = null, reads = 0;   // inside: a recorded call running; within: the outermost allowed read running
globalThis.__buildTraceReads = () => reads;
// what only reads, by name (with READ_ARGS: an open only for reading); the classes whose construction reads or writes nothing
const READS = new Set(['access', 'accessSync', 'exists', 'existsSync', 'stat', 'statSync', 'lstat', 'lstatSync', 'fstat', 'fstatSync',
  'readFile', 'readFileSync', 'readdir', 'readdirSync', 'readlink', 'readlinkSync', 'realpath', 'realpathSync', 'read', 'readSync',
  'open', 'openSync', 'close', 'closeSync', 'createReadStream', 'opendir', 'opendirSync']);
const HANDLE_READS = new Set(['read', 'readFile', 'stat', 'close', 'createReadStream']);
const READ_CLASSES = new Set(['Dirent', 'Stats', 'Dir', 'ReadStream', 'FileReadStream']);
const show = (a) => (typeof a === 'string' ? a : Buffer.isBuffer(a) || ArrayBuffer.isView(a) ? '<' + a.byteLength + ' bytes>' : a instanceof URL ? a.href
  : a && typeof a === 'object' ? JSON.stringify(a, (k, v) => (typeof v === 'function' ? '<fn>' : v)) : typeof a === 'function' ? '<fn>' : String(a));
const caller = () => (new Error().stack.split('\n').slice(2).find((l) => !l.includes('build-trace.mjs') && !/\(node:|at node:/.test(l)) || '').trim().replace(/^at /, '');
// a flag that only reads (Node's file system flags): absent, 'r', 'rs' (or 'sr', the same: synchronous), O_RDONLY (with
// O_SYNC: 'rs'). Anything else ('r+', 'a', 'w+', O_CREAT, O_TRUNC, a flag Node may add) can create, truncate or write.
const READ_FLAGS = new Set([undefined, null, 'r', 'rs', 'sr', fs.constants.O_RDONLY, fs.constants.O_RDONLY | (fs.constants.O_SYNC ?? 0)]);
// a read's options: absent, a callback in their place, an encoding, or an object whose flag (its key) is a read flag
const readOptions = (o, key) => o === undefined || o === null || typeof o === 'function' || typeof o === 'string' || (typeof o === 'object' && READ_FLAGS.has(o[key]));
// a read stream's: the same, under 'flags', and no file system of its own (options.fs: the stream opens through it)
const streamReads = (o) => readOptions(o, 'flags') && !(o && typeof o === 'object' && o.fs != null);
// the reads whose arguments can make them write, by name (node:fs and node:fs/promises alike); the rest of READS
// take none (access's mode only tests, a stat's, a listing's, a real path's and a link's options only shape the answer)
const READ_ARGS = { readFile: (a) => readOptions(a[1], 'flag'), readFileSync: (a) => readOptions(a[1], 'flag'),
  open: (a) => typeof a[1] === 'function' || READ_FLAGS.has(a[1]), openSync: (a) => READ_FLAGS.has(a[1]),
  createReadStream: (a) => streamReads(a[1]), ReadStream: (a) => streamReads(a[1]), FileReadStream: (a) => streamReads(a[1]) };
const onlyReads = (name, a) => READ_ARGS[name]?.(a) ?? true;
// a path as the file system will see it: resolved, the real path of its existing part, the rest appended
const real = (p) => {
  if (!(typeof p === 'string' && p.length < 4096) && !(p instanceof URL)) return null;
  let cur = path.resolve(p instanceof URL ? p.pathname : p);
  const rest = [];
  for (;;) {
    try { return path.join(realpath(cur), ...rest); } catch { /* not there (yet) */ }
    const up = path.dirname(cur);
    if (up === cur) return path.resolve(String(p));
    rest.unshift(path.basename(cur)); cur = up;
  }
};
const record = (from, call, a) => {
  const e = { from, call, args: a.map(show), paths: [real(a[0]), real(a[1])], at: caller(), ...(within ? { within } : {}) };
  if (/^rename/.test(call)) { try { lstat(String(a[1])); e.targetThere = true; } catch { e.targetThere = false; } }
  log.push(e);
  return e;
};
const isRead = (name, a) => READS.has(name) && onlyReads(name, a);
// run f: as an allowed read (what it calls is judged by itself), or recorded (what it calls is its own)
const asRead = (label, f) => { const outer = within; if (outer === null) reads++; within ??= label; try { return f(); } finally { within = outer; } };
const asRecorded = (f) => { inside++; try { return f(); } finally { inside--; } };
// a FileHandle: its methods that only read pass (they take no flag: the handle's was the open's); every other one is recorded
const handle = (h) => (h && typeof h === 'object' ? new Proxy(h, { get(t, k) {
  const v = Reflect.get(t, k, t);
  if (typeof v !== 'function' || k === 'constructor') return v;
  if (typeof k === 'symbol') return v.bind(t);
  if (HANDLE_READS.has(k)) return (...a) => (inside > 0 ? v.apply(t, a) : asRead('FileHandle ' + k, () => v.apply(t, a)));
  return (...a) => { if (inside > 0) return v.apply(t, a); record('FileHandle', String(k), a); return asRecorded(() => v.apply(t, a)); };
} }) : h);
const unwrapped = globalThis.__buildTraceUnwrapped = [];
// one export wrapped: a plain value replaced, a getter (an export loaded on first use) made to hand out the wrapper
const wrap = (obj, from, name, readable) => {
  const d = Object.getOwnPropertyDescriptor(obj, name);
  if (!d || (!d.get && typeof d.value !== 'function')) return;
  if (!d.configurable && !(d.writable && !d.get)) { unwrapped.push(from + ' ' + name); return; }
  let w = null;
  const of = (f) => (typeof f !== 'function' ? f : (w ??= proxy(f, from, name, readable)));
  if (d.get) Object.defineProperty(obj, name, { configurable: true, enumerable: d.enumerable, get() { return of(d.get.call(obj)); }, ...(d.set ? { set: d.set } : {}) });
  else Object.defineProperty(obj, name, { configurable: d.configurable, enumerable: d.enumerable, writable: d.writable, value: of(d.value) });
};
const proxy = (f, from, name, readable) => {
  return new Proxy(f, {
    apply(t, self, a) {
      const handed = (r) => (from === 'node:fs/promises' && name === 'open' ? r.then(handle) : r);
      if (inside > 0) return handed(Reflect.apply(t, self, a));
      if (readable && isRead(name, a)) return asRead(from + ' ' + name, () => handed(Reflect.apply(t, self, a)));
      const e = record(from, name, a);
      return asRecorded(() => { const r = Reflect.apply(t, self, a); if (typeof r === 'string') e.result = real(r); return handed(r); });
    },
    construct(t, a, nt) {
      if (inside > 0) return Reflect.construct(t, a, nt);
      if (readable && READ_CLASSES.has(name) && onlyReads(name, a)) return asRead(from + ' new ' + name, () => Reflect.construct(t, a, nt));
      record(from, 'new ' + name, a);
      return asRecorded(() => Reflect.construct(t, a, nt));
    },
  });
};
// every process an asynchronous start makes goes through ChildProcess's spawn: spawn, exec, execFile, fork, and the
// promise forms util.promisify takes from exec and execFile (their [util.promisify.custom], which call the functions
// unwrapped: a proxy must hand that property out as it is, read-only and fixed). Recorded there, unless a recorded call
// made it. (The other functions that hang on wrapped ones, exists's promise form and realpath's .native, only read.)
const CP = cp.ChildProcess.prototype, cpSpawn = CP.spawn;
CP.spawn = function spawn(...a) {
  if (inside > 0) return cpSpawn.apply(this, a);
  const o = a[0] ?? {};
  record('node:child_process', 'ChildProcess spawn', [o.file, o.args, { shell: o.shell, cwd: o.cwd }]);   // (its environment left out)
  return asRecorded(() => cpSpawn.apply(this, a));
};
for (const n of Object.keys(fs)) wrap(fs, 'node:fs', n, true);
for (const n of Object.keys(fsp)) wrap(fsp, 'node:fs/promises', n, true);
for (const n of Object.keys(cp)) wrap(cp, 'node:child_process', n, false);
for (const n of Object.keys(wt)) wrap(wt, 'node:worker_threads', n, false);
syncBuiltinESMExports();
`;
/** The child a traced build runs in: the real build, twice. Phase 'build': buildSite into a new folder with a cache of
 *  its own (the cache build writes built/<digest>/, then the folder is copied from it); phase 'again': the same build
 *  into the same folder (nothing to write: this very build is there, and in the cache). The trace on stdout, last. */
const TRACE_RUN = (out, cache) => `const { buildSite } = await import('./demo/serve.mjs');
const t = globalThis.__buildTrace;
t.push({ phase: 'build' }); await buildSite(${JSON.stringify(out)}, { cache: ${JSON.stringify(cache)} });
t.push({ phase: 'again' }); await buildSite(${JSON.stringify(out)}, { cache: ${JSON.stringify(cache)} });
t.push({ phase: 'end', reads: globalThis.__buildTraceReads(), unwrapped: globalThis.__buildTraceUnwrapped });
process.stdout.write('\\nTRACE ' + JSON.stringify(t) + '\\n');`;
/** A negative's child when its change runs as the build's modules load (a module's top level): the build's modules
 *  loaded (serve.mjs imported, so all it imports), no build (it would add nothing: the call has run). The trace, last. */
const LOAD_RUN = () => `await import('./demo/serve.mjs');
const t = globalThis.__buildTrace;
t.push({ phase: 'end', reads: globalThis.__buildTraceReads(), unwrapped: globalThis.__buildTraceUnwrapped });
process.stdout.write('\\nTRACE ' + JSON.stringify(t) + '\\n');`;
/** The one process the build may start: esbuild's own binary, at its real path in the dependency folder (this
 *  platform's package), without a shell, with exactly its service's arguments (it bundles with write: false and hands
 *  the files back over its pipe; it writes no file). */
export function esbuildService(deps = DEPS) {
  const pkg = join(deps, 'node_modules', 'esbuild');
  const version = JSON.parse(readFileSync(join(pkg, 'package.json'), 'utf8')).version;
  let bin = '';
  try { bin = realpathSync(join(deps, 'node_modules', '@esbuild', `${process.platform}-${process.arch}`, 'bin', 'esbuild')); } catch { /* not installed */ }
  return { bin, args: JSON.stringify([`--service=${version}`, '--ping']) };
}
/** Each call of a traced build sorted into the kinds the rule allows, and the problems: { kinds: Map(kind -> n), problems }.
 *  Allowed: make a folder (the cache folder or one on its way, the output folder or its parent, or one inside a folder
 *  this run made); make a temporary folder (inside the cache); an exclusive-create write and an exclusive copy (into a
 *  folder this run made); the one rename of this run's temporary folder onto a free built/<digest> name, once a cache
 *  build; esbuild's service process, once. Every place is judged by its real path (the existing part's real path:
 *  a/../b is b). Anything else is a problem, with its caller. */
export function traceProblems(trace, { out, cache, service = esbuildService() }) {
  const kinds = new Map(), problems = [], made = new Set(), temps = new Set();
  const count = (phase, k) => kinds.set(`${phase}: ${k}`, (kinds.get(`${phase}: ${k}`) ?? 0) + 1);
  const realOf = (p) => { let cur = resolve(p); const rest = []; for (;;) { try { return join(realpathSync(cur), ...rest); } catch { /* not there */ } const up = dirname(cur); if (up === cur) return resolve(p); rest.unshift(basename(cur)); cur = up; } };
  const OUT = realOf(out), CACHE = realOf(cache);
  const inside = (p) => !!p && [...made].some((d) => p.startsWith(`${d}/`));
  const ways = (p) => { const a = []; for (let x = p; x !== dirname(x); x = dirname(x)) a.push(x); return a; };
  let phase = 'start', renames = 0, services = 0;
  for (const e of trace) {
    if (e.phase) { for (const u of e.unwrapped ?? []) problems.push(`${u}: an export the trace could not wrap`); phase = e.phase; continue; }
    const [, a1, a2] = e.args ?? [], [p0, p1] = e.paths ?? [];
    const bad = (why) => problems.push(`${phase}: ${e.from} ${e.call}(${(e.args ?? []).slice(0, 2).join(', ').slice(0, 120)}) ${why} (from ${e.at || 'node itself'}${e.within ? `, within ${e.within}` : ''})`);
    if (e.from === 'node:fs' && e.call === 'mkdirSync') {
      const recursive = /"recursive":true/.test(a1 ?? '');
      if (recursive && (ways(CACHE).includes(p0) || p0 === dirname(OUT))) {   // the cache folder, or the output's parent: not this run's to write in
        count(phase, e.result ? 'make a folder (the cache, or the output\'s parent)' : 'make a folder (there already: nothing made)');
        continue;
      }
      if (!recursive && (p0 === OUT || inside(p0))) { made.add(p0); count(phase, 'make a folder'); continue; }
      bad('makes a folder outside this run\'s folders');
    } else if (e.from === 'node:fs' && e.call === 'mkdtempSync') {
      if (dirname(p0) !== CACHE || !e.result) { bad('makes a temporary folder outside the cache'); continue; }
      made.add(e.result); temps.add(e.result); count(phase, 'make a temporary folder');
    } else if (e.from === 'node:fs' && e.call === 'writeFileSync') {
      if (!/"flag":"wx"/.test(a2 ?? '')) { bad('without an exclusive create (flag wx)'); continue; }
      if (!inside(p0)) { bad('writes outside the folders this run made'); continue; }
      count(phase, 'an exclusive-create write');
    } else if (e.from === 'node:fs' && e.call === 'copyFileSync') {
      if (!(Number(a2) & constants.COPYFILE_EXCL)) { bad('without COPYFILE_EXCL'); continue; }
      if (!inside(p1)) { bad('copies outside the folders this run made'); continue; }
      count(phase, 'an exclusive copy');
    } else if (e.from === 'node:fs' && e.call === 'renameSync') {
      if (!temps.has(p0) || dirname(p1) !== CACHE || !/^[0-9a-f]{16}$/.test(basename(p1)) || e.targetThere) { bad('is not the move of this run\'s temporary folder onto a free built/<digest>'); continue; }
      if (++renames > 1) { bad('is a second rename'); continue; }
      count(phase, 'the rename of this run\'s temporary folder onto a free name');
    } else if (e.from === 'node:child_process' && e.call === 'spawn') {
      const opts = (() => { try { return JSON.parse(a2 ?? '{}') ?? {}; } catch { return { unreadable: true }; } })();
      if (!service.bin || p0 !== service.bin) { bad(`starts a program that is not esbuild's binary in the dependency folder (${service.bin || 'none there'})`); continue; }
      if (a1 !== service.args) { bad(`starts esbuild with other arguments than its service's (${service.args})`); continue; }
      if (opts.unreadable || opts.shell) { bad('starts esbuild through a shell'); continue; }
      if (++services > 1) { bad('starts esbuild\'s service a second time'); continue; }
      count(phase, 'esbuild\'s service process');
    } else bad('is not a kind the build may make');
  }
  return { kinds, problems };
}

/** The project's modules the build runs in Node: serve.mjs and every module it imports, statically or by a dynamic
 *  import of a literal path, followed through the graph (paths relative to generator/). */
export function importGraph(entry, readText, exists) {
  const seen = new Set(), queue = [entry];
  const resolveFrom = (from, spec) => {
    const base = posix.normalize(posix.join(posix.dirname(from), spec));
    return [base, `${base}.ts`, `${base}.mjs`, `${base}.js`, `${base}/index.ts`].find(exists) ?? null;
  };
  while (queue.length) {
    const f = queue.pop();
    if (seen.has(f)) continue;
    seen.add(f);
    for (const m of readText(f).matchAll(/(?:^|\n)\s*(?:import|export)\s[^;]*?from\s*['"](\.{1,2}\/[^'"]+)['"]|import\(\s*['"](\.{1,2}\/[^'"]+)['"]\s*\)|(?:^|\n)\s*import\s*['"](\.{1,2}\/[^'"]+)['"]/g)) {
      const r = resolveFrom(f, m[1] ?? m[2] ?? m[3]);
      if (r) queue.push(r);
    }
  }
  return [...seen].sort();
}
/** The modules of the graph that hold calls which can change a file or start a process, and the build never reaches:
 *  their calls by name, counted, and why (the trace shows none of them runs). */
export const GRAPH_KNOWN = {
  'demo/notices.mjs': [{ writeFileSync: 2 }, 'its command line (--write, --library-changed) only, when run as a script'],
  'src/lib/shapeCache.ts': [{ mkdirSync: 1, rmSync: 1, writeFileSync: 1, renameSync: 1 }, 'the shape cache of src/build.ts and the sweeps; the site build builds no shape'],
  'src/families/rail/parts.ts': [{ writeFileSync: 1, renameSync: 1 }, 'the rail\'s station cache, for src/build.ts; the site build builds no shape'],
  'src/families/accessories/stages.ts': [{ writeFileSync: 1, renameSync: 1 }, 'the staged U holder\'s cache, for src/build.ts; the site build builds no shape'],
};
const MUTATING = /\b(writeFileSync|writeFile|appendFileSync|appendFile|copyFileSync|copyFile|cpSync|renameSync|rmSync|rmdirSync|unlinkSync|mkdirSync|mkdtempSync|truncateSync|ftruncateSync|createWriteStream|symlinkSync|linkSync|chmodSync|chownSync|utimesSync|writeSync|spawn|spawnSync|execSync|execFile|execFileSync|fork)\s*\(/g;
const RISKY_IMPORT = /from\s*['"](?:node:)?(fs\/promises|child_process|worker_threads)['"]|import\(\s*['"](?:node:)?(fs\/promises|child_process|worker_threads)['"]\s*\)|require\(\s*['"](?:node:)?(fs\/promises|child_process|worker_threads)['"]\s*\)/g;
/** Every module of the graph but serve.mjs (whose own rule is buildPathProblems): its calls that can change a file or
 *  start a process, and its imports of node:fs/promises, node:child_process and worker_threads, must be exactly the
 *  known ones (GRAPH_KNOWN): [problem]. Read with the comments taken out. */
export function graphProblems(files, readText, known = GRAPH_KNOWN) {
  const out = [];
  for (const f of files.filter((x) => x !== 'demo/serve.mjs')) {
    const code = readText(f).replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    const calls = {};
    for (const m of code.matchAll(MUTATING)) calls[m[1]] = (calls[m[1]] ?? 0) + 1;
    for (const m of code.matchAll(RISKY_IMPORT)) out.push(`${f}: imports node:${m[1] ?? m[2] ?? m[3]}`);
    const want = known[f]?.[0] ?? {};
    for (const k of new Set([...Object.keys(calls), ...Object.keys(want)])) {
      if ((calls[k] ?? 0) !== (want[k] ?? 0)) out.push(`${f}: ${calls[k] ?? 0} ${k}, the known ${want[k] ?? 0}${known[f] ? ` (${known[f][1]})` : ''}`);
    }
  }
  return out;
}

/** The icon links of a page as the server sent it: the full addresses (origin, path, query) of every <link> whose rel
 *  holds the token icon, resolved against the page's address `base`, in document order. */
export const iconLinks = (html, base) => [...html.matchAll(/<link\b[^>]*>/gi)].map((m) => m[0])
  .filter((t) => (/\brel\s*=\s*["']([^"']*)["']/i.exec(t)?.[1] ?? '').toLowerCase().split(/\s+/).includes('icon'))
  .map((t) => new URL(/\bhref\s*=\s*["']([^"']*)["']/i.exec(t)?.[1] ?? '', base).href);
const part = (name, fn) => {
  const t = performance.now();
  const lines = [];
  const good = fn((l) => lines.push(l));
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} ${name}`);
  ok &&= good;
};
/** One negative: the check on broken input must find the expected problem. */
const neg = (say, label, got, want) => {
  const caught = got.some((p) => want.test(p));
  say(`negative, ${label}: ${caught ? 'caught' : 'MISSED'}${caught ? ` (${got.find((p) => want.test(p))})` : ` (${got.join('; ') || 'no problem'})`}`);
  return caught;
};

// ------------------------------------------------------------------------------------------------ the checks, pure
const MiB = 2 ** 20;
export function limitProblems(sizes) {
  const out = [];
  if (sizes.length >= 20_000) out.push(`${sizes.length} files: Cloudflare Pages takes fewer than 20,000`);
  for (const [f, n] of sizes) if (n > 25 * MiB) out.push(`${f}: ${(n / MiB).toFixed(2)} MiB, over Cloudflare Pages' 25 MiB a file`);
  return out;
}

const meta = (html, key) => html.match(new RegExp(`<meta (?:property|name)="${key.replace(/[.:]/g, '\\$&')}" content="([^"]*)"`))?.[1];
const canonical = (html) => html.match(/<link rel="canonical" href="([^"]*)"/)?.[1];
const pngSize = (b) => (b && b.subarray(1, 4).toString() === 'PNG' ? [b.readUInt32BE(16), b.readUInt32BE(20)] : null);
const icoSizes = (b) => (b && b.readUInt16LE(2) === 1 ? Array.from({ length: b.readUInt16LE(4) }, (_, i) => b[6 + 16 * i] || 256).sort((x, y) => x - y) : null);
export const ESSENTIAL = ['404.html', 'favicon.ico', 'favicon.svg', 'apple-touch-icon.png', 'icon-192.png', 'robots.txt', 'sitemap.xml',
  'assets/social.png', '_headers', 'licences/index.html'];
export function essentialProblems(read, origin) {
  const out = [];
  for (const f of ESSENTIAL) if (!read(f)) out.push(`${f}: not in the built site`);
  const fileOfUrl = (u) => { if (!u?.startsWith(`${origin}/`)) return null; const p = u.slice(origin.length + 1); return p === '' || p.endsWith('/') ? `${p}index.html` : p; };
  for (const [page, path] of [['index.html', '/'], ['generator/index.html', '/generator/']]) {
    const html = read(page)?.toString('utf8') ?? '';
    const want = `${origin}${path}`;
    if (canonical(html) !== want) out.push(`${page}: its canonical address is ${canonical(html) ?? 'missing'}, not ${want}`);
    if (meta(html, 'og:url') !== want) out.push(`${page}: og:url is ${meta(html, 'og:url') ?? 'missing'}, not ${want}`);
    const img = meta(html, 'og:image');
    if (img !== `${origin}/assets/social.png`) out.push(`${page}: og:image is ${img ?? 'missing'}, not ${origin}/assets/social.png`);
    const size = pngSize(read(fileOfUrl(img) ?? ''));
    if (!size) out.push(`${page}: og:image ${img} is not a PNG of the built site`);
    else if (`${size}` !== '1200,630' || meta(html, 'og:image:width') !== '1200' || meta(html, 'og:image:height') !== '630')
      out.push(`${page}: the preview picture is ${size.join(' x ')} (tags ${meta(html, 'og:image:width')} x ${meta(html, 'og:image:height')}), not 1200 x 630`);
    for (const k of ['og:title', 'og:description', 'og:image:alt', 'description']) if (!meta(html, k)) out.push(`${page}: no ${k}`);
    if (meta(html, 'twitter:card') !== 'summary_large_image') out.push(`${page}: twitter:card is not summary_large_image`);
    for (const icon of ['favicon.ico', 'favicon.svg', 'icon-192.png', 'apple-touch-icon.png'])
      if (!new RegExp(`<link rel="(?:icon|apple-touch-icon)" href="(?:\\.\\./|/)?${icon.replace('.', '\\.')}"`).test(html)) out.push(`${page}: no link to ${icon}`);
  }
  const ico = icoSizes(read('favicon.ico'));
  if (`${ico}` !== '16,32,48') out.push(`favicon.ico holds ${ico ?? 'no icon'}, not 16, 32 and 48 px`);
  for (const [f, w] of [['apple-touch-icon.png', 180], ['icon-192.png', 192]]) if (`${pngSize(read(f))}` !== `${w},${w}`) out.push(`${f} is ${pngSize(read(f)) ?? 'not a PNG'}, not ${w} x ${w}`);
  if (!/^<svg [^>]*viewBox=/.test(read('favicon.svg')?.toString('utf8') ?? '')) out.push('favicon.svg is not an SVG with a viewBox');
  const robots = read('robots.txt')?.toString('utf8') ?? '';
  if (!robots.includes(`Sitemap: ${origin}/sitemap.xml`)) out.push(`robots.txt does not name ${origin}/sitemap.xml`);
  if (/^Disallow: \/\s*$/m.test(robots)) out.push('robots.txt disallows the whole site');
  const locs = [...(read('sitemap.xml')?.toString('utf8') ?? '').matchAll(/<loc>([^<]*)<\/loc>/g)].map((m) => m[1]);
  for (const path of ['/', '/generator/']) if (!locs.includes(`${origin}${path}`)) out.push(`the sitemap does not list ${origin}${path}`);
  for (const l of locs) if (!fileOfUrl(l) || !read(fileOfUrl(l))) out.push(`the sitemap lists ${l}, which is no page of the built site`);
  const nf = read('404.html')?.toString('utf8') ?? '';
  for (const m of nf.matchAll(/\s(?:href|src)="([^"]*)"/g)) if (!/^(\/|#|https:)/.test(m[1])) out.push(`404.html: ${m[1]} is relative (the page is served at any depth)`);
  if (!/<a href="\/">/.test(nf)) out.push('404.html: no link back to the main page');
  return out;
}

/** _headers as Cloudflare Pages reads it: [{ pattern, headers: { name: value } }]. */
export function parseHeaders(text) {
  const rules = [], out = [];
  for (const line of text.split('\n')) {
    if (!line.trim() || line.trimStart().startsWith('#')) continue;
    if (!/^\s/.test(line)) { rules.push({ pattern: line.trim(), headers: {}, ops: [] }); continue; }
    const detach = line.trim().match(/^!\s*([A-Za-z0-9-]+)$/);
    const m = line.trim().match(/^([A-Za-z0-9-]+):\s*(.*)$/);
    if ((!m && !detach) || !rules.length) { out.push(`_headers: a line that is neither a path nor a header under one: '${line.trim()}'`); continue; }
    rules.at(-1).ops.push(detach ? [detach[1].toLowerCase(), null] : [m[1].toLowerCase(), m[2]]);
    if (m) rules.at(-1).headers[m[1].toLowerCase()] = m[2];
  }
  return { rules, out };
}
const matches = (pattern, path) => new RegExp(`^${pattern.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*').replace(/:\w+/g, '[^/]+')}$`).test(path);
/** The URL paths a file is served at (a page also at its folder). */
const pathsOf = (f) => [`/${f}`, ...(f.endsWith('index.html') ? [`/${f.slice(0, -'index.html'.length)}`] : [])];
const long = (cc) => /immutable/.test(cc) || Number(cc.match(/max-age=(\d+)/)?.[1] ?? 0) > 0;
const digests = new Map();
/** The digest a revision folder's files give (as serve.mjs names it: sha256 over each path and its bytes, 16 digits). */
export function revisionDigest(files, read, d) {
  const key = `${d}:${files.length}`;
  if (!digests.has(key)) {
    const h = createHash('sha256');
    for (const f of files.filter((x) => x.startsWith(`r/${d}/`)).sort()) h.update(`${f.slice(d.length + 3)}\0`).update(read(f)).update('\0');
    digests.set(key, h.digest('hex').slice(0, 16));
  }
  return digests.get(key);
}
/** The revision: one folder, named by its content; no script, worker, wasm, stylesheet or
 *  font under a stable name; every page loads its scripts, stylesheets, fonts and worker from it. */
export function revisionProblems(files, read) {
  const out = [];
  const revs = [...new Set(files.filter((f) => f.startsWith('r/')).map((f) => f.split('/')[1]))];
  if (revs.length !== 1) out.push(`${revs.length} revision folders, not one`);
  for (const d of revs) if (revisionDigest(files, read, d) !== d) out.push(`r/${d}/: its name is not the digest of its content (${revisionDigest(files, read, d)})`);
  for (const f of files) if (/\.(m?js|wasm|css|woff2?)$/.test(f) && !f.startsWith('r/')) out.push(`${f}: a script, wasm, stylesheet or font under a stable name`);
  const d = revs[0];
  for (const p of PAGES) {
    const html = read(p)?.toString('utf8') ?? '';
    const loads = [...html.matchAll(/<(?:script|link)\b[^>]*\s(?:src|href)="([^"]+)"/g)].map((m) => m[1]).filter((u) => /\.(m?js|css|woff2?)$/.test(u));
    loads.push(...[...html.matchAll(/new Worker\(\s*'([^']+)'/g)].map((m) => m[1]));
    for (const u of loads) if (!u.startsWith(`/r/${d}/`)) out.push(`${p}: loads ${u}, not from its revision /r/${d}/`);
  }
  return out;
}
export function headerProblems(text, files, read) {
  const { rules, out } = parseHeaders(text);
  for (const f of files) {
    if (f === '_headers') continue;
    for (const path of pathsOf(f)) {
      // the rules in order, as Pages applies them: a header joins the values set before it, "! Name" removes them
      const eff = {};
      for (const r of rules.filter((x) => matches(x.pattern, path))) {
        for (const [k, v] of r.ops) { if (v === null) delete eff[k]; else eff[k] = eff[k] ? `${eff[k]}, ${v}` : v; }
      }
      const cc = eff['cache-control'];
      if (!cc) { out.push(`${path}: no Cache-Control from _headers`); continue; }
      if (long(cc) && /no-cache|no-store/.test(cc)) out.push(`${path}: Cache-Control both long and no-cache (${cc})`);
      if (!long(cc)) continue;
      // a long cache only for a name that changes with the content: the revision folder named by its files' digest
      // (r/<digest>/...), or a file whose own name carries a hash of its bytes
      const d = f.match(/^r\/([0-9a-f]{16})\//)?.[1], h = f.match(/[.-]([0-9a-f]{8,})\.[a-z0-9]+$/)?.[1];
      const named = d ? revisionDigest(files, read, d) === d : h && createHash('sha256').update(read(f)).digest('hex').startsWith(h);
      if (!named) out.push(`${path}: cached long (${cc}) but its name does not change with its content`);
      if (f.endsWith('.html')) out.push(`${path}: a page cached long (${cc})`);
    }
  }
  return out;
}

/** The source link: set, every page's "Open source." links to it; not set, no page links to the maintainer's repositories. */
export function sourceProblems(pages, source) {
  const out = [];
  for (const [p, html] of pages) {
    const cap = html.match(/<p class="cap">([\s\S]*?)<\/p>/)?.[1] ?? '';
    const linked = cap.match(/^<a href="([^"]*)">Open source\.<\/a>/)?.[1];
    if (source && linked !== source) out.push(`${p}: "Open source." ${linked ? `links to ${linked}` : 'is not linked'}, not to ${source}`);
    if (!source && linked) out.push(`${p}: "Open source." links to ${linked} while site.json names no source`);
    for (const m of html.matchAll(/href="(https:\/\/github\.com\/prepor\/[^"]*)"/g)) {
      if (!source) out.push(`${p}: a link to the repository (${m[1]}) while site.json names no source: a dead link for visitors`);
      else if (m[1] !== source && !m[1].startsWith(`${source}/`)) out.push(`${p}: a link to another repository (${m[1]}) than the source ${source}`);
    }
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ the modes
if (mode === 'static') {
  const root = resolve(dirArg ?? '');
  if (!dirArg || !existsSync(join(root, 'index.html'))) { console.error(`usage: sitecheck.mjs static <built folder> (no site in '${dirArg ?? ''}')`); process.exit(2); }
  const files = filesOf(root);
  const read = (rel) => (rel && existsSync(join(root, rel)) && statSync(join(root, rel)).isFile() ? readFileSync(join(root, rel)) : null);
  const { origin, source } = settingsOf();
  console.log(`the built site in ${root}: origin ${origin}, source ${source || '(none)'}`);

  part('limits: no file over 25 MiB, fewer than 20,000 files', (say) => {
    const sizes = files.map((f) => [f, statSync(join(root, f)).size]);
    const total = sizes.reduce((n, [, x]) => n + x, 0);
    say(`${sizes.length} files, ${(total / 1e6).toFixed(2)} MB; largest: ${[...sizes].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([f, n]) => `${f} ${(n / MiB).toFixed(2)} MiB`).join(', ')}`);
    const got = limitProblems(sizes);
    for (const p of got) say(p);
    return got.length === 0
      & neg(say, 'a 26 MiB file', limitProblems([...sizes, ['generator/big.wasm', 26 * MiB]]), /generator\/big\.wasm: 26\.00 MiB/)
      & neg(say, '20,000 files', limitProblems(Array.from({ length: 20_000 }, (_, i) => [`f${i}`, 1])), /20000 files/);
  });

  part('essentials: 404, favicons, robots.txt, sitemap, preview picture, absolute tags on both pages', (say) => {
    const got = essentialProblems(read, origin);
    for (const p of got) say(p);
    say(`${ESSENTIAL.length} files there; canonical, og:url and og:image absolute on ${origin} on both pages; robots.txt and the sitemap absolute`);
    const edit = (f, fn) => (rel) => (rel === f ? Buffer.from(fn(read(f).toString('utf8'))) : read(rel));
    return got.length === 0
      & neg(say, 'the 404 page taken away', essentialProblems((rel) => (rel === '404.html' ? null : read(rel)), origin), /404\.html: not in the built site/)
      & neg(say, 'a relative canonical address', essentialProblems(edit('index.html', (h) => h.replace(`href="${origin}/"`, 'href="/"')), origin), /index\.html: its canonical address is \//)
      & neg(say, 'og:image on another host', essentialProblems(edit('generator/index.html', (h) => h.replace(`${origin}/assets/social.png`, 'https://cdn.example.com/social.png')), origin), /og:image is https:\/\/cdn\.example\.com/)
      & neg(say, 'a preview picture of another size', essentialProblems((rel) => (rel === 'assets/social.png' ? read('apple-touch-icon.png') : read(rel)), origin), /preview picture is 180 x 180/)
      & neg(say, 'the sitemap without the generator', essentialProblems(edit('sitemap.xml', (x) => x.replace(`<url><loc>${origin}/generator/</loc></url>`, '')), origin), /sitemap does not list .*\/generator\//)
      & neg(say, 'robots.txt without the sitemap', essentialProblems(edit('robots.txt', () => 'User-agent: *\nAllow: /\n'), origin), /robots\.txt does not name/)
      & neg(say, 'a relative address on the 404 page', essentialProblems(edit('404.html', (h) => h.replace(/href="\/r\/([0-9a-f]+)\/assets\/site\.css"/, 'href="r/$1/assets/site.css"')), origin), /404\.html: r\/[0-9a-f]+\/assets\/site\.css is relative/)
      & neg(say, 'favicon.ico with one size', essentialProblems((rel) => (rel === 'favicon.ico' ? Buffer.concat([read(rel).subarray(0, 4), Buffer.from([1, 0]), read(rel).subarray(6)]) : read(rel)), origin), /favicon\.ico holds 16, not/);
  });

  part('headers: no file cached long unless its name changes with its content', (say) => {
    const text = read('_headers')?.toString('utf8') ?? '';
    const got = headerProblems(text, files, read);
    for (const p of got) say(p);
    const { rules } = parseHeaders(text);
    say(`${rules.length} rule(s): ${rules.map((r) => `${r.pattern} ${r.headers['cache-control'] ?? '(no Cache-Control)'}`).join('; ')}; every one of ${files.length - 1} files covered; long only in the revision folder, named by its content`);
    const hashed = (b) => `assets/x.${createHash('sha256').update(b).digest('hex').slice(0, 10)}.svg`;
    const b = read('favicon.svg');
    const readX = (rel) => (rel.startsWith('assets/x.') ? b : read(rel));
    const immutable = '\n/assets/x.*\n  ! Cache-Control\n  Cache-Control: public, max-age=31536000, immutable\n';
    const control = headerProblems(text + immutable, [...files, hashed(b)], readX);
    say(`control, a file named by its content's hash and cached immutable: ${control.length ? `REFUSED (${control.join('; ')})` : 'allowed'}`);
    return got.length === 0 && control.length === 0
      & neg(say, 'the generator page cached a year', headerProblems(`${text}\n/generator/*\n  ! Cache-Control\n  Cache-Control: public, max-age=31536000, immutable\n`, files, read), /\/generator\/index\.html: cached long/)
      & neg(say, 'the revision\'s long cache without taking no-cache away', headerProblems(text.replace('  ! Cache-Control\n', ''), files, read), /both long and no-cache/)
      & neg(say, 'a stale hash in a name', headerProblems(text + immutable, [...files, 'assets/x.0123456789.svg'], readX), /assets\/x\.0123456789\.svg: cached long/)
      & neg(say, 'the pages cached an hour', headerProblems(`${text}\n/*.html\n  Cache-Control: max-age=3600\n`, files, read), /\/index\.html: cached long/)
      & neg(say, 'a file with no rule', headerProblems('/assets/*\n  Cache-Control: no-cache\n', files, read), /\/generator\/app\.js: no Cache-Control/);
  });

  part('source: the footer\'s "Open source." links to the source (site.json); none named, no link to the repository', (say) => {
    const pages = PAGES.map((p) => [p, read(p)?.toString('utf8') ?? '']);
    const got = sourceProblems(pages, source);
    for (const p of got) say(p);
    say(source ? `${pages.length} pages link "Open source." to ${source}` : `${pages.length} pages, no source named and no link to it`);
    const unlinked = pages.map(([p, h]) => [p, h.replace(/<p class="cap"><a href="[^"]*">Open source\.<\/a>/, '<p class="cap">Open source.')]);
    const linked = pages.map(([p, h]) => [p, h.replace('<p class="cap">Open source.', '<p class="cap"><a href="https://github.com/prepor/dowels">Open source.</a>')]);
    return got.length === 0
      & neg(say, 'the pages as built with a repository link, the setting empty', sourceProblems(source ? pages : linked, ''), /while site\.json names no source/)
      & neg(say, 'a footer not linked while the source is set', sourceProblems(unlinked, 'https://github.com/prepor/dowels'), /"Open source\." is not linked/)
      & neg(say, 'a link to another repository of the maintainer', sourceProblems(pages.map(([p, h]) => [p, h.replace('</main>', '<a href="https://github.com/prepor/other">x</a></main>')]), 'https://github.com/prepor/dowels'), /another repository/);
  });

  part('revision: one folder named by its content holds every script, worker, wasm, stylesheet and font', (say) => {
    const got = revisionProblems(files, read);
    for (const p of got) say(p);
    const d = revisionOf(root);
    say(`r/${d}/: ${files.filter((f) => f.startsWith(`r/${d}/`)).length} files, its name the digest of their content; the pages load from it`);
    const app = `r/${d}/generator/app.js`;
    const renamed = files.map((f) => f.replace(`r/${d}/`, 'r/0123456789abcdef/'));
    const readRenamed = (f) => read(f.replace('r/0123456789abcdef/', `r/${d}/`));
    return got.length === 0
      & neg(say, 'the app\'s script also under its stable name', revisionProblems([...files, 'generator/app.js'], (f) => (f === 'generator/app.js' ? read(app) : read(f))), /generator\/app\.js: a script, wasm, stylesheet or font under a stable name/)
      & neg(say, 'a revision folder whose name is not its content\'s', revisionProblems(renamed, readRenamed), /r\/0123456789abcdef\/: its name is not the digest/)
      & neg(say, 'a page loading its stylesheet by a stable name', revisionProblems(files, (f) => (f === 'index.html' ? Buffer.from(read(f).toString().replace(`/r/${d}/assets/site.css`, 'assets/site.css')) : read(f))), /index\.html: loads assets\/site\.css, not from its revision/)
      & neg(say, 'the worker started by a stable name', revisionProblems(files, (f) => (f === 'generator/index.html' ? Buffer.from(read(f).toString().replace(`/r/${d}/generator/worker.js`, 'worker.js')) : read(f))), /generator\/index\.html: loads worker\.js, not from its revision/);
  });

  part('notices: what the bundles hold is what the licences page lists, with each licence text whole', (say) => {
    const site = siteFiles(root);
    const got = noticeProblems(site);
    for (const p of got) say(p);
    const list = components();
    say(`${list.length} components (${list.map((c) => c.name).join(', ')}): each found in the bundles it is listed in, every licence comment accounted for, the wasm the package's own, every font listed, every text on the page`);
    const text = (f, fn) => ({ files: site.files, read: (rel) => (rel === f ? Buffer.from(fn(site.read(f).toString('utf8'))) : site.read(rel)) });
    const root2 = join(HERE, '..', '..');
    const md = existsSync(join(root2, 'THIRD_PARTY_NOTICES.md')) ? readFileSync(join(root2, 'THIRD_PARTY_NOTICES.md'), 'utf8') : '';
    const fresh = noticesMarkdown(root2, site.read);
    say(`THIRD_PARTY_NOTICES.md: ${md === fresh ? 'as the list writes it' : 'NOT as the list writes it (node --import ./deps.mjs demo/notices.mjs --write)'}`);
    const mdStale = md.replace('Copyright (c) 2022, Vladimir Agafonkin', 'Copyright (c) 2022') !== fresh;
    return got.length === 0 && md === fresh
      & neg(say, 'three taken out of the list', noticeProblems(site, { list: list.filter((c) => c.id !== 'three') }), /generator\/app\.js: holds three, and no notice lists it there/)
      & neg(say, 'flatbush\'s code gone from the worker', noticeProblems(text('generator/worker.js', (js) => js.replaceAll('Flatbush = class', 'Flat_bush = class'))), /flatbush: listed as shipped in generator\/worker\.js, but it is not found there/)
      & neg(say, 'an unknown licence comment in a bundle', noticeProblems(text('generator/app.js', (js) => `/*! left-pad v1.3.0 | (c) 2018 Someone | WTFPL */\n${js}`)), /a licence comment no notice accounts for: \/\*! left-pad/)
      & neg(say, 'a package the bundler read and no notice lists', noticeProblems(site, { packages: ['replicad', 'replicad-opencascadejs', 'three', 'left-pad'] }), /read the package left-pad/)
      & neg(say, 'a licence text cut short on the page', noticeProblems(text('licences/index.html', (h) => h.replace('Preamble', 'Preface'))), /does not carry Open CASCADE Technology's licence text licences\/lgpl-2\.1\.txt whole/)
      & neg(say, 'a font no notice lists', noticeProblems({ files: [...site.files, 'assets/fonts/Inter.woff2'], read: (rel) => (rel === 'assets/fonts/Inter.woff2' ? Buffer.from('x') : site.read(rel)) }), /assets\/fonts\/Inter\.woff2: a font no notice lists/)
      & neg(say, 'a wasm that is not the package\'s', noticeProblems({ files: site.files, read: (rel) => (rel === 'generator/replicad_single.wasm' ? Buffer.from('\0asm') : site.read(rel)) }), /not the file the OpenCascade notice names/)
      & neg(say, 'THIRD_PARTY_NOTICES.md with a copyright line cut', [mdStale ? 'stale' : ''], /stale/)
      & neg(say, 'the notice without what a rebuild did not check', noticeProblems(site, { notice: OCCT_MD().replace("**Reconstructed from upstream's build files, not checked by a rebuild:**", '**From upstream:**') }), /does not say what is reconstructed/)
      & neg(say, 'the notice claiming the build as plain fact', noticeProblems(site, { notice: OCCT_MD().replace('According to those build files, the two files were built from three layers:', 'These two files were built from three layers, each at one exact revision:') }), /states the layers' revisions as plain fact/)
      & neg(say, 'the Open CASCADE notice dropped from the page', noticeProblems(text('licences/index.html', (h) => h.replaceAll('This site makes use of, and is based on, facilities', 'This site uses facilities'))), /does not carry the Open CASCADE exception's notice/)
      & neg(say, 'a source archive\'s checksum missing from the page', noticeProblems(text('licences/index.html', (h) => h.replace('dba62b81078dd43cec23feba89432be301582341001edad1b93342ad8bda35ea', ''))), /does not name the source archive occt-V8_0_1/)
      & neg(say, 'mimalloc taken out of the list (it is in the wasm)', noticeProblems(site, { list: list.filter((c) => c.id !== 'mimalloc') }), /replicad_single\.wasm: holds mimalloc, and no notice lists it/);
  });
} else if (mode === 'build') {
  // The build never deletes, replaces or renames over anything (serve.mjs, README "Building and deploying the site").
  // Two layers. The trace: the real build (buildSite into a new folder, with a cache build of its own, then the same
  // build again) in a child whose node:fs, node:fs/promises, node:child_process and worker_threads are wrapped before
  // its modules load (TRACE_MODULE); every call that can change a file or start a process must be of a kind the rule
  // allows (traceProblems). What the trace cannot see: native code. The build runs one native process, esbuild's
  // service binary (its own file calls are not seen; it bundles with write: false and hands the files back over its
  // pipe); it runs no worker thread (the trace would record one), and nothing that calls node:fs's internal bindings
  // directly. The read: serve.mjs by its own rule (buildPathProblems), and every other project module the build
  // imports (importGraph) for any call that can change a file or start a process, beyond the known ones the build
  // never reaches (GRAPH_KNOWN; the trace shows none of them runs). Then the rule tried on folders of this check's own
  // (in the system's temporary folder, removed by this check at its end; the build itself never removes anything).
  const t0 = performance.now(), lines0 = [], say0 = (l) => lines0.push(l);
  let good0 = true;
  const GEN = resolve(HERE, '..'), readGen = (f) => readFileSync(join(GEN, f), 'utf8');
  const src = readGen('demo/serve.mjs'), graph = importGraph('demo/serve.mjs', readGen, (f) => existsSync(join(GEN, f)) && statSync(join(GEN, f)).isFile());
  const got = [...buildPathProblems(src), ...graphProblems(graph, readGen)];
  for (const p of got) say0(p);
  say0(`read: serve.mjs (no rm, unlink, rmdir, truncate, append or overwriting write; every write an exclusive create; one rename, onto a name checked free) and the ${graph.length - 1} project modules it imports (no call that changes a file or starts a process but the known ones the build never reaches: ${Object.entries(GRAPH_KNOWN).map(([f, [c]]) => `${f} ${Object.entries(c).map(([k, n]) => `${n} ${k}`).join(', ')}`).join('; ')})`);
  good0 &&= got.length === 0 && graph.length > 20;
  for (const [label, extra, want] of [['a recursive remove added', '\nrmSync(dir, { recursive: true });\n', /^rmSync/],
    ['an unlink added', '\nunlinkSync(join(dir, f));\n', /^unlinkSync/], ['the asynchronous remove', "\nimport { rm } from 'node:fs/promises';\nawait rm(dir);\n", /fs\/promises|^rm\(/],
    ['a write that may overwrite', '\nwriteFileSync(join(dir, f), data);\n', /writeFileSync without/], ['a write with another flag', "\nwriteFileSync(join(dir, f), data, { flag: 'w' });\n", /writeFileSync without/],
    ['a copy that may overwrite', '\ncopyFileSync(a, b, constants.COPYFILE_FICLONE);\n', /copyFileSync without/], ['a second rename', '\nrenameSync(a, b);\n', /^renameSync: 2/],
    ['a write stream', "\nconst s = createWriteStream(f);\n", /^createWriteStream/]]) {
    const caught = buildPathProblems(src + extra).some((p) => want.test(p));
    good0 &&= caught;
    say0(`negative, serve.mjs, ${label}: ${caught ? 'caught' : 'MISSED'}`);
  }
  const withText = (file, extra) => (f) => (f === file ? readGen(f) + extra : readGen(f));
  for (const [label, file, extra, want] of [
    ['an imported module overwriting a file (notices.mjs)', 'demo/notices.mjs', "\nwriteFileSync(process.env.X, 'replaced');\n", /notices\.mjs: 3 writeFileSync/],
    ['an imported module deleting a file', 'demo/kitpic.ts', "\nunlinkSync(process.env.X);\n", /kitpic\.ts: 1 unlinkSync/],
    ['an imported module writing through node:fs/promises', 'demo/catalog.ts', "\nimport { writeFile } from 'node:fs/promises';\n", /catalog\.ts: imports node:fs\/promises/],
    ['an imported module starting a process', 'src/lib/geom.ts', "\nimport { spawnSync } from 'node:child_process';\nspawnSync('rm', [process.env.X]);\n", /geom\.ts: (imports node:child_process|1 spawnSync)/]]) {
    const caught = graphProblems(graph, withText(file, extra)).some((p) => want.test(p));
    good0 &&= caught;
    say0(`negative, read: ${label}: ${caught ? 'caught' : 'MISSED'}`);
  }
  for (const l of lines0) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t0) / 1000).toFixed(1).padStart(5)} s] ${good0 ? 'PASS' : 'FAIL'} the build path, read: no call that deletes or overwrites, in serve.mjs or any module it imports`);
  ok &&= good0;

  await (async () => {
    const t = performance.now(), lines = [], say = (l) => lines.push(l);
    let good = true;
    const w = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-build-trace-'));   // the check's own folder
    writeFileSync(join(w, 'build-trace.mjs'), TRACE_MODULE);
    /** One traced build in `gen` (a generator folder): { trace, code, out, cache, err }. */
    const traced = (gen, name, env = {}, run = TRACE_RUN) => new Promise((done) => {
      const out = join(w, name, 'site'), cache = join(w, name, 'cache');
      mkdirSync(join(w, name));
      const child = spawn(process.execPath, ['--import', join(w, 'build-trace.mjs'), '--import', './deps.mjs', '--input-type=module', '-e', run(out, cache)],
        { cwd: gen, env: { ...process.env, DOWEL_SITE: SITE, ...env } });
      let so = '', se = '';
      child.stdout.on('data', (b) => { so += b; }); child.stderr.on('data', (b) => { se += b; });
      child.on('close', (code) => {
        const line = so.split('\n').find((l) => l.startsWith('TRACE '));
        done({ code, out, cache, err: se.trim().split('\n').slice(-2).join(' '), trace: line ? JSON.parse(line.slice(6)) : null });
      });
    });
    // negatives: a copy of the generator's code (demo/, src/, deps.mjs) with one module changed, traced (its build, or
    // its modules loaded: below)
    const copyGen = (name, file, extra, edit = (src) => src + extra) => {
      const gen = join(w, name, 'project', 'generator');
      for (const d of ['demo', 'src']) cpSync(join(GEN, d), join(gen, d), { recursive: true, filter: (f) => !/\/reports(\/|$)/.test(f) });
      cpSync(join(GEN, 'deps.mjs'), join(gen, 'deps.mjs'));
      const text = edit(readGen(file));
      if (text === readGen(file)) throw new Error(`the negative could not be set up in ${file}`);
      writeFileSync(join(gen, file), text);
      return gen;
    };
    const victim = (name) => { const p = join(w, `${name}-outside.txt`); writeFileSync(p, 'not the build\'s'); return p; };
    const NEG = [
      ['an imported module overwriting a file outside the output (notices.mjs)', 'demo/notices.mjs', "\nwriteFileSync(process.env.DOWEL_TRACE_VICTIM, 'replaced by an import');\n", /writeFileSync\(.*outside\.txt.*without an exclusive create/],
      ['an imported module deleting a file', 'demo/notices.mjs', "\nimport { unlinkSync as _u } from 'node:fs';\n_u(process.env.DOWEL_TRACE_VICTIM);\n", /unlinkSync\(.*outside\.txt.*is not a kind/],
      ['an append', 'demo/notices.mjs', "\nimport { appendFileSync as _a } from 'node:fs';\n_a(process.env.DOWEL_TRACE_VICTIM, 'more');\n", /appendFileSync\(.*is not a kind/],
      ['a write through node:fs/promises', 'demo/notices.mjs', "\nawait (await import('node:fs/promises')).writeFile(process.env.DOWEL_TRACE_VICTIM, 'x');\n", /node:fs\/promises writeFile\(.*is not a kind/],
      ['a write stream', 'demo/notices.mjs', "\nimport { createWriteStream as _s } from 'node:fs';\n_s(process.env.DOWEL_TRACE_VICTIM).end('x');\n", /createWriteStream\(.*is not a kind/],
      ['a spawned rm', 'demo/notices.mjs', "\nimport { spawnSync as _p } from 'node:child_process';\n_p('rm', [process.env.DOWEL_TRACE_VICTIM]);\n", /spawnSync\(rm, .*is not a kind/],
      ['a FileHandle\'s chmod after an open for reading', 'demo/notices.mjs', "\nconst _h = await (await import('node:fs/promises')).open(process.env.DOWEL_TRACE_VICTIM, 'r'); await _h.chmod(0o600); await _h.close();\n", /FileHandle chmod\(.*is not a kind/],
      ['the callback form of lutimes', 'demo/notices.mjs', "\nimport _f from 'node:fs';\nawait new Promise((ok, no) => _f.lutimes(process.env.DOWEL_TRACE_VICTIM, 1234567890, 1234567890, (e) => (e ? no(e) : ok())));\n", /node:fs lutimes\(.*is not a kind/],
      ['a disposable temporary folder removed', 'demo/notices.mjs', "\nimport _f from 'node:fs';\n_f.mkdtempDisposableSync(process.env.DOWEL_TRACE_VICTIM + '-temp-').remove();\n", /mkdtempDisposableSync\(.*is not a kind/],
      ['a class Node added (Utf8Stream)', 'demo/notices.mjs', "\nimport _f from 'node:fs';\nif (_f.Utf8Stream) { const _u = new _f.Utf8Stream({ dest: process.env.DOWEL_TRACE_VICTIM, sync: true }); _u.write('x'); _u.end(); } else _f.symlinkSync('x', process.env.DOWEL_TRACE_VICTIM + '-link');\n", /new Utf8Stream\(.*is not a kind|symlinkSync\(/],
      ['readFileSync with flag w+ (it empties the file)', 'demo/notices.mjs', "\nimport _f from 'node:fs';\n_f.readFileSync(process.env.DOWEL_TRACE_VICTIM, { flag: 'w+' });\n", /node:fs readFileSync\(.*outside\.txt.*is not a kind/],
      ['the callback readFile with flag w+', 'demo/notices.mjs', "\nimport _f from 'node:fs';\nawait new Promise((ok, no) => _f.readFile(process.env.DOWEL_TRACE_VICTIM, { flag: 'w+' }, (e) => (e ? no(e) : ok())));\n", /node:fs readFile\(.*outside\.txt.*is not a kind/],
      ['the promise readFile with flag w+', 'demo/notices.mjs', "\nimport _f from 'node:fs';\nawait _f.promises.readFile(process.env.DOWEL_TRACE_VICTIM, { flag: 'w+' });\n", /node:fs\/promises readFile\(.*outside\.txt.*is not a kind/],
      ['a read stream with a writing flag (w+)', 'demo/notices.mjs', "\nimport _f from 'node:fs';\nawait new Promise((ok) => _f.createReadStream(process.env.DOWEL_TRACE_VICTIM, { flags: 'w+' }).on('error', ok).on('close', ok).resume());\n", /node:fs createReadStream\(.*outside\.txt.*is not a kind/],
      ['an a+ open', 'demo/notices.mjs', "\nimport _f from 'node:fs';\n_f.closeSync(_f.openSync(process.env.DOWEL_TRACE_VICTIM, 'a+'));\n", /node:fs openSync\(.*outside\.txt, a\+\) is not a kind/],
      ['a write made inside an allowed read (a getter of its options)', 'demo/notices.mjs', "\nimport _f from 'node:fs';\n_f.readFileSync(new URL(import.meta.url), { get encoding() { _f.writeFileSync(process.env.DOWEL_TRACE_VICTIM, 'replaced inside a read'); return 'utf8'; } });\n", /node:fs writeFileSync\(.*outside\.txt.*without an exclusive create.*within node:fs readFileSync/],
      ['a write beside this run\'s folder (dir/../name)', 'demo/serve.mjs', '', /writeFileSync\(.*outside\.extra.*writes outside the folders this run made/, (src) => src.replace('function writeInto(dir, files, record) {\n', 'function writeInto(dir, files, record) {\n  writeFileSync(`${dir}/../${basename(dir)}.outside.extra`, \'beside the folder\', { flag: \'wx\' });\n')],
    ];
    // the allow-list's arguments, name by name, in one traced child of their own (no build: the rule is the trace's):
    // each variant that can create, truncate or write must be recorded and judged, each read-only one must pass
    // unrecorded and leave its file as it was. [label, what a writing variant's problem says (null: a read-only one), code
    // run on V, a file of its own]
    const ARG_CASES = [
      ['readFileSync, flag w+', /node:fs readFileSync\(/, "fs.readFileSync(V, { flag: 'w+' })"],
      ['readFileSync, flag a+ and an encoding (utf8: Node reads it in one native call)', /node:fs readFileSync\(/, "fs.readFileSync(V, { encoding: 'utf8', flag: 'a+' })"],
      ['readFileSync, the number O_RDONLY | O_CREAT', /node:fs readFileSync\(/, "fs.readFileSync(V + '.new', { flag: fs.constants.O_RDONLY | fs.constants.O_CREAT })"],
      ['readFile (callback), flag w+', /node:fs readFile\(/, "await new Promise((ok) => fs.readFile(V, { flag: 'w+' }, ok))"],
      ['readFile (node:fs/promises), flag r+', /node:fs\/promises readFile\(/, "await fsp.readFile(V, { flag: 'r+' })"],
      ['readFile (fs.promises), flag w', /node:fs\/promises readFile\(/, "await fs.promises.readFile(V, { flag: 'w' })"],
      ['openSync, a+', /node:fs openSync\(/, "fs.closeSync(fs.openSync(V, 'a+'))"],
      ['openSync, rs+', /node:fs openSync\(/, "fs.closeSync(fs.openSync(V, 'rs+'))"],
      ['openSync, the number O_RDONLY | O_TRUNC', /node:fs openSync\(/, "fs.closeSync(fs.openSync(V, fs.constants.O_RDONLY | fs.constants.O_TRUNC))"],
      ['open (callback), a+', /node:fs open\(/, "await new Promise((ok) => fs.open(V, 'a+', (e, fd) => (e ? ok() : fs.close(fd, ok))))"],
      ['open (node:fs/promises), a+', /node:fs\/promises open\(/, "await (await fsp.open(V, 'a+')).close()"],
      ['createReadStream, flags w+', /node:fs createReadStream\(/, "await drain(fs.createReadStream(V, { flags: 'w+' }))"],
      ['createReadStream, flags a', /node:fs createReadStream\(/, "await drain(fs.createReadStream(V, { flags: 'a' }))"],
      ['a read stream constructed, flags w+', /node:fs new ReadStream\(/, "await drain(new fs.ReadStream(V, { flags: 'w+' }))"],
      ['createReadStream with a file system of its own', /node:fs createReadStream\(/, "await drain(fs.createReadStream(V, { fs: { open: fs.open, read: fs.read, close: fs.close } }))"],
      ['a write inside an allowed read (a getter of its options)', /node:fs writeFileSync\(.*within node:fs readFileSync/, "fs.readFileSync(V, { get encoding() { fs.writeFileSync(V + '.b', 'x'); return 'utf8'; } })"],
      ['execFile in the promise form util.promisify takes from it (a property of the function)', /node:child_process ChildProcess spawn\(/, "await promisify(cp.execFile)(process.execPath, ['-e', '0', V])"],
      ['readFileSync: no options, an encoding, flag r, flag rs', null, "fs.readFileSync(V); fs.readFileSync(V, 'utf8'); fs.readFileSync(V, { flag: 'r' }); fs.readFileSync(V, { encoding: 'utf8', flag: 'rs' })"],
      ['readFile, callback and promise: no options, an encoding, flag r', null, "await new Promise((ok) => fs.readFile(V, ok)); await new Promise((ok) => fs.readFile(V, 'utf8', ok)); await fsp.readFile(V, { flag: 'r' }); await fs.promises.readFile(V)"],
      ['open, openSync, the promise open: no flag, r, O_RDONLY; the FileHandle read, stat, close', null, "fs.closeSync(fs.openSync(V)); fs.closeSync(fs.openSync(V, 'r')); fs.closeSync(fs.openSync(V, fs.constants.O_RDONLY)); await new Promise((ok) => fs.open(V, (e, fd) => fs.close(fd, ok))); await new Promise((ok) => fs.open(V, 'r', (e, fd) => fs.close(fd, ok))); const h = await fsp.open(V); await h.readFile(); await h.stat(); await h.close()"],
      ['read streams: no options, an encoding, flags r, one constructed', null, "await drain(fs.createReadStream(V)); await drain(fs.createReadStream(V, 'utf8')); await drain(fs.createReadStream(V, { flags: 'r' })); await drain(new fs.ReadStream(V))"],
      ['the other reads: stat, lstat, access W_OK, exists, real path, a listing, a directory', null, "fs.statSync(V); fs.lstatSync(V); fs.accessSync(V, fs.constants.W_OK); fs.existsSync(V); fs.realpathSync(V); fs.readdirSync(V.replace(/[^/]*$/, '')); fs.opendirSync(V.replace(/[^/]*$/, '')).closeSync(); await new Promise((ok) => fs.exists(V, ok)); fs.realpathSync.native(V); await promisify(fs.exists)(V)"],
    ];
    const argDir = join(w, 'arg-files'), argFile = (i) => join(argDir, `arg-${i}.txt`);
    mkdirSync(argDir);
    ARG_CASES.forEach((c, i) => writeFileSync(argFile(i), 'not the build\'s'));
    const ARGS_RUN = () => `import fs from 'node:fs'; import fsp from 'node:fs/promises'; import cp from 'node:child_process'; import { promisify } from 'node:util';
const drain = (s) => new Promise((ok) => s.on('error', ok).on('close', ok).resume());
${ARG_CASES.map(([, , code], i) => `try { await (async (V) => { ${code}; })(${JSON.stringify(argFile(i))}); } catch { /* the call ran: what it did is in the trace */ }`).join('\n')}
process.stdout.write('\\nTRACE ' + JSON.stringify(globalThis.__buildTrace) + '\\n');`;
    // a negative changed at a module's top level loads the build's modules (LOAD_RUN); one changed inside the build's
    // own code (an edit of serve.mjs's write loop) runs the build (TRACE_RUN)
    const [clean, args, ...negs] = await Promise.all([traced(GEN, 'clean'), traced(GEN, 'args', {}, ARGS_RUN),
      ...NEG.map(([, file, extra, , edit], i) => traced(copyGen(`neg${i}`, file, extra, edit), `neg${i}/run`, { DOWEL_TRACE_VICTIM: victim(`neg${i}`) }, edit ? TRACE_RUN : LOAD_RUN))]);
    if (!clean.trace || clean.code !== 0) { good = false; say(`the traced build FAILED (exit ${clean.code}): ${clean.err}`); }
    else {
      const { kinds, problems } = traceProblems(clean.trace, clean);
      for (const p of problems) say(p);
      const calls = clean.trace.filter((e) => !e.phase).length;
      say(`the build, traced: ${calls} calls recorded (every call but the ${clean.trace.find((e) => e.phase === 'end')?.reads ?? '?'} that only read); ${[...kinds].map(([k, n]) => `${n} ${k}`).join('; ')}`);
      // the one process, judged on the same trace changed in memory: through a shell, a binary of that name elsewhere, twice
      const svc = clean.trace.findIndex((e) => e.from === 'node:child_process' && e.call === 'spawn');
      const variant = (f) => clean.trace.flatMap((e, i) => (i === svc ? f(e) : [e]));
      for (const [label, trace, want] of [
        ['esbuild started through a shell', variant((e) => [{ ...e, args: [e.args[0], e.args[1], JSON.stringify({ ...JSON.parse(e.args[2]), shell: true })] }]), /through a shell/],
        ['a binary of the same name elsewhere', variant((e) => [{ ...e, paths: [join(w, 'elsewhere', 'bin', 'esbuild'), null] }]), /not esbuild's binary/],
        ['esbuild\'s service started twice', variant((e) => [e, e]), /a second time/]]) {
        const caught = svc >= 0 && traceProblems(trace, clean).problems.some((x) => want.test(x));
        good &&= caught;
        say(`negative, judged: ${label}: ${caught ? 'caught' : 'MISSED'}`);
      }
      const writes = (kinds.get('build: an exclusive-create write') ?? 0) + (kinds.get('build: an exclusive copy') ?? 0);
      const again = [...kinds].filter(([k]) => k.startsWith('again:') && !/nothing made/.test(k));
      good &&= problems.length === 0 && writes > 150 && kinds.get('build: the rename of this run\'s temporary folder onto a free name') === 1 && again.length === 0;
      if (again.length) say(`the second build wrote: ${again.map(([k, n]) => `${n} ${k}`).join(', ')}`);
    }
    if (!args.trace) { good = false; say(`the arguments' traced child FAILED (exit ${args.code}): ${args.err}`); }
    else {
      ARG_CASES.forEach(([label, want], i) => {
        // this case's calls: the ones naming its file (in any argument, whole); judged by themselves
        const mine = (x) => typeof x === 'string' && x.includes(`/arg-${i}.`);
        const entries = args.trace.filter((e) => !e.phase && [...(e.args ?? []), ...(e.paths ?? [])].some(mine));
        const seen = traceProblems(entries, args).problems, recorded = entries.length > 0;
        if (want) {
          const caught = seen.some((x) => want.test(x));
          good &&= caught;
          say(`negative, call by call: ${label}: ${caught ? 'caught' : `MISSED (${seen.join('; ').slice(0, 150) || 'not recorded'})`}`);
        } else {
          const right = !recorded && readFileSync(argFile(i), 'utf8') === 'not the build\'s';
          good &&= right;
          say(`control, call by call: ${label}: ${right ? 'unrecorded, the file as it was' : `FAILED (${seen.join('; ').slice(0, 150) || 'recorded, or the file changed'})`}`);
        }
      });
    }
    NEG.forEach(([label, , , want], i) => {
      const r = negs[i], p = r.trace ? traceProblems(r.trace, r).problems : [];
      const caught = p.some((x) => want.test(x));
      good &&= caught;
      say(`negative, traced: ${label}: ${caught ? `caught (${p.find((x) => want.test(x)).replace(w, '<check>').slice(0, 150)})` : `MISSED (exit ${r.code}${r.trace ? `; ${p.join('; ').slice(0, 150) || 'no problem found'}` : `: ${r.err}`})`}`);
    });
    rmSync(w, { recursive: true, force: true });                    // this check's own folder
    for (const l of lines) console.log(`    ${l}`);
    console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} the build path, traced: every call that can change a file or start a process is of a kind the rule allows`);
    ok &&= good;
  })();

  await (async () => {
    const t = performance.now(), lines = [], say = (l) => lines.push(l);
    let good = true;
    const g = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-build-check-')), cache = join(g, 'cache');
    const tree = (d) => { try { return filesOf(d).map((f) => `${f}:${createHash('sha256').update(readFileSync(join(d, f))).digest('hex').slice(0, 12)}`).join(','); } catch { return 'GONE'; } };
    const inodes = (d) => filesOf(d).map((f) => { const st = statSync(join(d, f)); return `${f}:${st.ino}:${st.mtimeMs}`; }).join(',');
    const tryBuild = async (d, opts = {}) => { try { return await buildSite(d, { cache, ...opts }); } catch (e) { return { error: String(e.message ?? e) }; } };
    const check = (label, pass, detail) => { good &&= pass; say(`${label}: ${pass ? detail : `FAIL (${detail})`}`); };
    // a non-empty folder of anyone else: refused, byte for byte as it was
    mkdirSync(join(g, 'foreign', 'Documents'), { recursive: true });
    writeFileSync(join(g, 'foreign', 'notes.txt'), 'mine'); writeFileSync(join(g, 'foreign', 'Documents', 'letter.txt'), 'mine too');
    let was = tree(join(g, 'foreign'));
    let r = await tryBuild(join(g, 'foreign'));
    check('a folder with someone else\'s files', /refusing/.test(r.error ?? '') && tree(join(g, 'foreign')) === was, `refused, its files byte for byte as they were`);
    // a link at any level: the folder itself, and a folder on its way
    mkdirSync(join(g, 'real'));
    symlinkSync(join(g, 'real'), join(g, 'via'));
    symlinkSync(join(g, 'real', 'x'), join(g, 'outlink'));
    r = await tryBuild(join(g, 'via', 'site'));
    const r2 = await tryBuild(join(g, 'outlink'));
    check('a link on the folder\'s way, and the folder a link', /via is a symbolic link/.test(r.error ?? '') && /outlink is a symbolic link/.test(r2.error ?? '') && tree(join(g, 'real')) === '',
      'both refused, nothing written through them');
    // an editor at work in the output: a file saved into the output while the build runs, and one saved over a built file
    mkdirSync(join(g, 'editor'));
    const run = tryBuild(join(g, 'editor'));
    mkdirSync(join(g, 'editor', 'assets')); writeFileSync(join(g, 'editor', 'assets', 'social.png.editor'), 'EDITOR');
    renameSync(join(g, 'editor', 'assets', 'social.png.editor'), join(g, 'editor', 'assets', 'social.png'));
    r = await run;
    check('a file saved into the output while the build runs', /refusing|stopped/.test(r.error ?? '') && tree(join(g, 'editor')) === `assets/social.png:${createHash('sha256').update('EDITOR').digest('hex').slice(0, 12)}`,
      'the build failed and left the editor\'s file alone (and wrote nothing beside it)');
    r = await tryBuild(join(g, 'saved'));
    const editor = Buffer.concat([readFileSync(join(g, 'saved', 'assets', 'social.png')), Buffer.from('EDITOR')]);
    writeFileSync(join(g, 'saved', 'assets', 'social.png.editor'), editor);
    renameSync(join(g, 'saved', 'assets', 'social.png.editor'), join(g, 'saved', 'assets', 'social.png'));
    was = tree(join(g, 'saved'));
    r = await tryBuild(join(g, 'saved'));
    check('a file saved over a built one, then the next build', /refusing/.test(r.error ?? '') && /social\.png is not the bytes/.test(r.error ?? '') && tree(join(g, 'saved')) === was && readFileSync(join(g, 'saved', 'assets', 'social.png')).equals(editor),
      'refused, the editor\'s file kept, nothing written');
    // the same sources twice: nothing written the second time
    await tryBuild(join(g, 'twice'));
    const before = inodes(join(g, 'twice')), cacheBefore = readdirSync(cache).sort().join(',');
    r = await tryBuild(join(g, 'twice'));
    check('a second build of the same sources', r.wrote === false && r.reused === true && inodes(join(g, 'twice')) === before && readdirSync(cache).sort().join(',') === cacheBefore,
      'it says so and writes nothing (the output and the cache as they were, file by file)');
    // a source change: a new folder in the cache, the old one as it was
    const old = tree(join(cache, r.digest));
    const changed = await buildCached({ cache, settings: { ...settingsOf(), source: 'https://github.com/example/changed' } }).catch((e) => ({ error: e.message }));
    check('a build after its input changed (site.json\'s source link)', changed.digest && changed.digest !== r.digest && existsSync(join(cache, changed.digest)) && tree(join(cache, r.digest)) === old,
      `a new folder, built/${changed.digest ?? '?'}/; the earlier one untouched`);
    // an interrupted build (killed after 20 files): its temporary folder stays; the next build works
    const cache2 = join(g, 'cache2');
    // (the kill: the child counts the build's writes into its cache, through node:fs, and kills itself at the 20th)
    const killer = `import fs from 'node:fs'; import { syncBuiltinESMExports } from 'node:module';
      const at = ${JSON.stringify(cache2)}; let n = 0;
      for (const [k, i] of [['writeFileSync', 0], ['copyFileSync', 1]]) { const f = fs[k]; fs[k] = (...a) => { const r = f(...a); if (String(a[i]).startsWith(at) && ++n === 20) process.kill(process.pid, 'SIGKILL'); return r; }; }
      syncBuiltinESMExports();
      const { buildCached } = await import('./demo/serve.mjs'); await buildCached({ cache: at });`;
    const killed = spawnSync(process.execPath, ['--import', './deps.mjs', '--input-type=module', '-e', killer], { cwd: join(HERE, '..'), encoding: 'utf8', timeout: 30_000 });
    const temps = existsSync(cache2) ? readdirSync(cache2) : [];
    const next = await buildCached({ cache: cache2 }).catch((e) => ({ error: e.message }));
    const after = readdirSync(cache2);
    check('a build killed half-way, then the next build', killed.signal === 'SIGKILL' && temps.length === 1 && /\.tmp-/.test(temps[0]) && filesOf(join(cache2, temps[0])).length === 20
      && !next.error && after.includes(temps[0]) && after.includes(next.digest) && !verifyBuild(join(cache2, next.digest), next.record),
      `the killed one left ${temps[0] ?? '?'} with 20 files; the next one built built/${next.digest ?? '?'}/ beside it`);
    // never the sources, the home folder or a root (decided before anything is touched)
    const gen = resolve(HERE, '..'), project = resolve(HERE, '..', '..');
    for (const [label, d, want] of [['the project root', project, /holds the sources/], ['generator/', gen, /holds the sources|inside the sources/],
      ['the site folder', SITE, /holds the sources|inside the sources/], ['a folder inside the project other than dist/', join(project, 'cad', 'x'), /inside the sources/],
      ['the home folder', homedir(), /is the home folder/], ['a filesystem root', '/', /is a filesystem root|holds the sources/]]) {
      const why = outDirProblem(d);
      check(`negative, ${label}`, want.test(why), `refused (${why.replaceAll(project, '<project>').slice(0, 80)})`);
    }
    check('control, the project\'s dist/', !/inside the sources|holds the sources/.test(outDirProblem(join(project, 'dist'))), 'allowed by place');
    rmSync(g, { recursive: true, force: true });                    // this check's own folders
    for (const l of lines) console.log(`    ${l}`);
    console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} the output: refused unless absent, empty or this very build; nothing removed, nothing replaced`);
    ok &&= good;
  })();
  // the build-only command twice, as a stranger runs it, into two new folders: the same bytes
  const w = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-build-twice-')), a = join(w, 'a'), b = join(w, 'b');
  const cli = (out) => execFileSync(process.execPath, ['--import', './deps.mjs', 'demo/serve.mjs', '--build-only', '--out-dir', out],
    { cwd: join(HERE, '..'), stdio: 'pipe', timeout: 30_000 }).toString();
  let da;
  /** The files of two folders that differ (missing on either side, or other bytes); readB stands for folder b. */
  const differing = (fa, fb, readA, readB) => [...new Set([...fa, ...fb])].filter((f) => !fa.includes(f) || !fb.includes(f) || !readA(f).equals(readB(f)));
  part('the build-only command twice, into two new folders: the same bytes', (say) => {
    say(cli(a).trim().split('\n')[0]);
    say(cli(b).trim().split('\n')[0]);
    da = digestOf(a);
    const db = digestOf(b), fa = filesOf(a), fb = filesOf(b), ra = (f) => readFileSync(join(a, f)), rb = (f) => readFileSync(join(b, f));
    const differ = differing(fa, fb, ra, rb);
    say(`${fa.length} and ${fb.length} files, ${differ.length ? `differ: ${differ.join(', ')}` : 'byte for byte the same'}; digest ${da.slice(0, 16)}`);
    return da === db && differ.length === 0 && fa.length > 20
      & neg(say, 'one byte more in one file of the second build', differing(fa, fb, ra, (f) => (f === 'robots.txt' ? Buffer.concat([rb(f), Buffer.from(' ')]) : rb(f))), /^robots\.txt$/)
      & neg(say, 'a file missing from the second build', differing(fa, fb.filter((f) => f !== 'favicon.svg'), ra, rb), /^favicon\.svg$/);
  });
  // site.sh / demo.sh: startDemo builds into the cache (built/<digest>/) the same bytes, and its server hands each file over
  const demo = await startDemo({ port: 0 });
  let served = 0;
  const bad = [];
  const t = performance.now();
  for (const f of filesOf(a)) {
    if (f === '_headers') continue;
    const r = await fetch(`${demo.home}${f}`);
    const body = Buffer.from(await r.arrayBuffer());
    if (r.status !== 200 || !body.equals(readFileSync(join(a, f)))) bad.push(`${f}: ${r.status}`);
    else served++;
  }
  const miss = await fetch(`${demo.home}generator/no-such-page/`);
  const missBody = await miss.text();
  const headers = await fetch(`${demo.home}_headers`);
  await demo.close();
  const dc = digestOf(demo.outDir);
  console.log(`    site.sh's build (startDemo, ${demo.outDir.replace(homedir(), '~')}): digest ${dc.slice(0, 16)}, ${dc === da ? 'the same bytes as the build-only command' : 'DIFFERENT from the build-only command'}`);
  console.log(`    served: ${served} files byte for byte${bad.length ? `; wrong: ${bad.join(', ')}` : ''}; a missing page: ${miss.status}, ${/Nothing at this address/.test(missBody) ? 'the site\'s 404.html' : 'NOT the site\'s 404.html'}; _headers: ${headers.status} (Pages does not serve it)`);
  const good = dc === da && bad.length === 0 && served > 20 && miss.status === 404 && /Nothing at this address/.test(missBody) && headers.status === 404;
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} site.sh and demo.sh serve exactly what the build-only command writes`);
  ok &&= good;
  rmSync(w, { recursive: true, force: true });                      // this check's own folders
} else if (mode === 'browser') {
  const root = resolve(dirArg ?? '');
  const smoke = (dir, checks) => {
    try {
      return { code: 0, out: execFileSync(process.execPath, ['--import', './deps.mjs', 'demo/smoke.mjs', '--site', dir, '--check', checks],
        { cwd: join(HERE, '..'), stdio: 'pipe', timeout: 60_000 }).toString() };
    } catch (e) { return { code: e.status ?? 1, out: `${e.stdout ?? ''}${e.stderr ?? ''}` }; }
  };
  part(`the generator page of ${root} in headless Chrome: the wall clamp built, the main page's links reach it`, (say) => {
    const r = smoke(root, 'defaults-band,site-link');
    for (const l of r.out.trim().split('\n').filter((l) => /^(PASS|FAIL)|^  (ok|FAIL)/.test(l)).slice(0, 14)) say(l);
    return r.code === 0 && /PASS generator page smoke: 2 of 2/.test(r.out);
  });
  part('negative: the same folder without the wasm', (say) => {
    const work = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-nowasm-')), broken = join(work, 'site');   // the check's own copy
    cpSync(root, broken, { recursive: true, filter: (f) => !f.endsWith('replicad_single.wasm') });
    const r = smoke(broken, 'defaults-band');
    rmSync(work, { recursive: true, force: true });
    const caught = r.code !== 0 && /FAIL defaults-band/.test(r.out);
    say(`negative, the wasm taken away: ${caught ? 'caught' : 'MISSED'} (${(r.out.match(/FAIL defaults-band[^\n]*\n[^\n]*/)?.[0] ?? r.out.trim().split('\n').at(-1) ?? '').replace(/\s+/g, ' ').slice(0, 160)})`);
    return caught;
  });
} else if (mode === 'race') {
  // A deploy racing a page: the generator page of revision A, and a deploy of revision B landing while it
  // loads: A's page must never load a file of B, and when a file of A is gone before the page is whole it shows one
  // plain line with downloads off, never a raw error. (Landing after the page is whole changes nothing for it:
  // sitecheck.mjs whole.) B is A's site under another revision name (as a deploy of
  // other content gives); its server serves B only, A's files gone (Cloudflare need not keep them), unless kept.
  const root = resolve(dirArg ?? '');
  const t = performance.now(), lines = [], say = (l) => lines.push(l);
  const dA = revisionOf(root), dB = [...dA].map((c) => '0123456789abcdef'[(parseInt(c, 16) + 1) % 16]).join('');
  const workB = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-race-')), rootB = join(workB, 'b');   // the check's own copy
  cpSync(root, rootB, { recursive: true });
  renameSync(join(rootB, REVISIONS, dA), join(rootB, REVISIONS, dB));
  for (const pg of PAGES) writeFileSync(join(rootB, pg), readFileSync(join(rootB, pg), 'utf8').replaceAll(`/r/${dA}/`, `/r/${dB}/`));
  const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
  const { createServer } = await import('node:http');
  const { default: puppeteer } = await import('puppeteer-core');
  const UPDATED = "This page didn't load completely. Reload it.";
  // one visit: deploy(path) says when B lands (the request it lands with), keep: A's files stay reachable after it
  async function visit(browser, { deploy, keep = false, after, swapWasm = null }) {
    let deployed = false;
    const requests = [];
    const server = createServer((req, res) => {
      const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      if (!deployed && deploy?.(path)) deployed = true;
      const roots = deployed ? (keep ? [rootB, root] : [rootB]) : [root];
      requests.push({ path, deployed });
      if (swapWasm && deployed && path.endsWith('replicad_single.wasm')) { res.writeHead(200, { 'content-type': 'application/wasm', 'cache-control': 'no-store' }).end(swapWasm); return; }
      const file = roots.map((r) => join(r, path.endsWith('/') ? `${path}index.html` : path)).find((f) => existsSync(f) && statSync(f).isFile());
      if (!file || path === '/_headers') { res.writeHead(404, { 'content-type': 'text/html' }).end(readFileSync(join(roots[0], '404.html'))); return; }
      res.writeHead(200, { 'content-type': TYPE[file.slice(file.lastIndexOf('.'))] ?? 'application/octet-stream', 'cache-control': 'no-store' }).end(readFileSync(file));
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    const origin = `http://127.0.0.1:${server.address().port}`;
    const ctx = await browser.createBrowserContext(), page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(String(e.message ?? e)));
    try {
      await page.goto(`${origin}/generator/?idle`);
      if (after) await after(page, () => { deployed = true; });
      await page.waitForFunction((u) => window.__gen?.state().fatal || document.getElementById('status').textContent === u, { timeout: 15_000, polling: 50 }, UPDATED).catch(() => {});
      const seen = await page.evaluate(() => ({ status: document.getElementById('status').textContent, card: document.getElementById('loaderRefusal')?.textContent ?? '',
        fatal: window.__gen?.state().fatal ?? '', kitOff: document.getElementById('kitGo')?.disabled ?? null, text: document.body.innerText }));
      return { ...seen, errors, requests, ready: await page.evaluate(() => !!window.__gen?.state().ready) };
    } finally { await ctx.close(); server.closeAllConnections(); server.close(); }
  }
  /** What is wrong with a visit whose revision went away: [] when it shows the one line, downloads off, no raw error,
   *  and it asked for no file of B. */
  const problems = (v) => {
    const out = [];
    if (v.status !== UPDATED) out.push(`the status says '${v.status.slice(0, 120)}'`);
    if (v.card && v.card !== UPDATED) out.push(`the card says '${v.card}'`);
    if (!v.fatal || v.kitOff !== true) out.push('downloads and the kit are not off');
    const raw = v.text.match(/[^\n]*(CompileError|Aborted|WebAssembly|Import #|LinkError|could not load builder)[^\n]*/);
    if (raw) out.push(`a raw error on screen: '${raw[0].slice(0, 120)}'`);
    const mixed = v.requests.filter((r) => r.path.startsWith(`/r/${dB}/`));
    if (mixed.length) out.push(`A's page asked for B's ${mixed.map((r) => r.path).join(', ')}`);
    return out;
  };
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
  let good = true;
  try {
    const cases = [
      ['B lands as A\'s page asks for its worker', { deploy: (p) => p === `/r/${dA}/generator/worker.js` }],
      ['B lands as A\'s worker asks for its wasm', { deploy: (p) => p.endsWith(`/r/${dA}/generator/replicad_single.wasm`) }],
      ['B lands as A\'s page fetches its kit drawings', { deploy: (p) => p.endsWith(`/r/${dA}/generator/kit/c-hook-horn.svg`) }],
    ];
    for (const [label, c] of cases) {
      const v = await visit(browser, c);
      const p = problems(v);
      good &&= p.length === 0;
      say(`${label}: ${p.length ? `FAIL: ${p.join('; ')}` : `'${v.status}', downloads off, no raw error, nothing of B asked for (${v.requests.filter((r) => r.path.startsWith('/r/')).length} revision requests)`}`);
    }
    // B lands while A's files are kept (as a host may): A's page goes on with A's own files only, and works
    const kept = await visit(browser, { deploy: (p) => p.startsWith(`/r/${dA}/generator/worker.js`), keep: true, after: async (page) => {
      await page.waitForFunction(() => window.__gen?.state().ready || window.__gen?.state().fatal, { timeout: 15_000, polling: 50 });
    } });
    const keptOk = kept.ready && !kept.fatal && !kept.requests.some((r) => r.path.startsWith(`/r/${dB}/`));
    good &&= keptOk;
    say(`B lands with A's files kept: A's page ${kept.ready ? 'ready' : 'NOT ready'}${kept.fatal ? `, stopped: ${kept.fatal}` : ''}, nothing of B asked for: ${!kept.requests.some((r) => r.path.startsWith(`/r/${dB}/`))}`);
    // negative: the old layout's race (a wasm of other content served under the name A's worker asks for: what stable
    // names allowed): the visit is a raw error, not the one line, and these checks say so
    const wasm = Buffer.from(readFileSync(siteFiles(root).physical('generator/replicad_single.wasm') ? join(root, siteFiles(root).physical('generator/replicad_single.wasm')) : ''));
    let at = 8;
    const leb = () => { let n = 0, sh = 0, b; do { b = wasm[at++]; n += (b & 127) * 2 ** sh; sh += 7; } while (b & 128); return n; };
    while (at < wasm.length) { const id = wasm[at++], len = leb(), end = at + len; if (id === 2) { leb(); leb(); wasm[at] = 90; break; } at = end; }
    const swapped = await visit(browser, { deploy: (p) => p.endsWith('replicad_single.wasm'), keep: true, swapWasm: wasm });
    const caught = problems(swapped).some((x) => /raw error|status says/.test(x));
    good &&= caught;
    say(`negative, another revision's wasm under the same name (the race stable names allowed): ${caught ? `caught (${problems(swapped).find((x) => /raw error|status says/.test(x))})` : 'MISSED'}`);
  } finally { await browser.close(); rmSync(workB, { recursive: true, force: true }); }
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} a page never mixes revisions; a revision gone before the page is whole shows the one line`);
  ok &&= good;
} else if (mode === 'gone') {
  // The page fails closed (README "The generator page"): each kind of revision file made to disappear on its own, the
  // others in the browser's cache, before the page is whole: each ends in the one line, every control off and nothing
  // handed over, through the buttons or the test hooks; one case per kind of kit drawing (a wall drawing, which the
  // page's HTML also shows, and a contents drawing, which only the page's fetch asks for). After the page is whole
  // nothing it can need is asked for again (sitecheck.mjs whole). Negatives: the page failing open as it once did (the
  // kit button enabled in the HTML; the stylesheets and fonts gone with the page's own checks switched off), and the
  // main page without its line.
  const root = resolve(dirArg ?? ''), phase = 'before';
  const t = performance.now(), lines = [], say = (l) => lines.push(l);
  const d = revisionOf(root), rev = `/${REVISIONS}/${d}/`;
  const UPDATED = "This page didn't load completely. Reload it.";
  const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
  const revFiles = filesOf(join(root, REVISIONS, d)).map((f) => `${rev}${f}`);
  const { createServer } = await import('node:http');
  const { default: puppeteer } = await import('puppeteer-core');
  // the page as it once was, for the negatives: the kit button on in the HTML, the page's checks switched off
  const failOpenHTML = (h) => {
    const out = h.replace(' disabled title="page still loading"', '').replace(/<script>\n {2}\/\/ The page fails closed[\s\S]*?<\/script>\n/, '');
    if (out.length > h.length - 200) throw new Error('the page\'s head recorder was not found (the negative could not be set up)');
    return out;
  };
  const failOpenApp = (js) => {
    const out = js.replace(/var revision(\d*) = \{ whole: false \};/, 'var revision$1 = { whole: true };')
      .replace(/establishWhole(\d*)\(\)\.then\(/, 'Promise.resolve().then(')
      .replace(/document\.addEventListener\("error", notLoaded(\d*), true\);/, 'void 0;');
    if ((out.match(/void 0;|whole: true \}|Promise\.resolve\(\)\.then\(/g) ?? []).length < 3) throw new Error('the page\'s fail-closed code was not found in app.js (the negative could not be set up)');
    return out;
  };
  async function visit(browser, { target, failOpen, main }) {
    const gone = new Set();
    if (phase === 'before') for (const g of [target].flat()) gone.add(`${rev}${g}`);
    const server = createServer((req, res) => {
      const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      if (path === '/warm') { res.writeHead(200, { 'content-type': 'text/html' }).end('<!doctype html><title>warm</title>'); return; }
      if (gone.has(path)) { res.writeHead(404, { 'content-type': 'text/html', 'cache-control': 'no-cache' }).end(readFileSync(join(root, '404.html'))); return; }
      const file = join(root, path.endsWith('/') ? `${path}index.html` : path);
      if (!existsSync(file) || !statSync(file).isFile()) { res.writeHead(404).end(); return; }
      let body = readFileSync(file);
      if (failOpen && path === '/generator/') body = Buffer.from(failOpenHTML(body.toString()));
      if (failOpen && main && path === '/') body = Buffer.from(body.toString().replace(/<script>document\.addEventListener\('error'[\s\S]*?<\/script>\n?/, ''));
      if (failOpen && path === `${rev}generator/app.js`) body = Buffer.from(failOpenApp(body.toString()));
      res.writeHead(200, { 'content-type': TYPE[file.slice(file.lastIndexOf('.'))] ?? 'application/octet-stream',
        'cache-control': path.startsWith(rev) ? 'public, max-age=31536000, immutable' : 'no-cache' }).end(body);
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    const origin = `http://127.0.0.1:${server.address().port}`;
    const ctx = await browser.createBrowserContext(), page = await ctx.newPage();
    try {
      await page.evaluateOnNewDocument(() => {                    // saves recorded, never written to disk
        window.__saves = [];
        HTMLAnchorElement.prototype.click = function () { window.__saves.push(this.download); };
      });
      if (phase === 'before') {                                   // the others in the browser's cache first
        await page.goto(`${origin}/warm`);
        await page.evaluate(async (urls) => { for (const u of urls) await (await fetch(u)).arrayBuffer(); }, revFiles.filter((u) => !gone.has(u)));
        if (main) {                                               // the main page: no downloads; its one line, readable
          await page.goto(`${origin}/`, { waitUntil: 'load' });
          await page.waitForFunction((u) => document.getElementById('gone')?.textContent === u, { timeout: 5_000, polling: 50 }, UPDATED).catch(() => {});
          return { main: true, line: await page.evaluate(() => document.getElementById('gone')?.textContent ?? ''), text: await page.evaluate(() => document.body.innerText.length) };
        }
        await page.goto(`${origin}/generator/`, { waitUntil: 'domcontentloaded' });
      }
      await page.waitForFunction((u) => document.getElementById('status')?.textContent === u, { timeout: 12_000, polling: 50 }, UPDATED).catch(() => {});
      await new Promise((r) => setTimeout(r, 300));
      return await page.evaluate(async () => {
        const hooks = !!window.__gen;
        const exp = hooks ? await window.__gen.exportFile('band/band-support', 'stl').then((b) => `handed over ${b.length} bytes`, (e) => `refused: ${e.message}`) : 'no hooks';
        const kit = hooks ? await window.__gen.kit({}).then((z) => (z ? 'a kit handed over' : 'refused'), (e) => `refused: ${e.message}`) : 'no hooks';
        return { status: document.getElementById('status')?.textContent ?? '', partsOn: document.querySelectorAll('#parts button:not([disabled])').length,
          kitOn: !document.getElementById('kitGo')?.disabled, saves: window.__saves.length, exp, kit, font: getComputedStyle(document.body).fontFamily.split(',')[0] };
      });
    } finally { await ctx.close(); server.closeAllConnections(); server.close(); }
  }
  const problems = (v) => (v.main ? (v.line === UPDATED && v.text > 500 ? [] : [`the main page says '${v.line}' (${v.text} characters of text)`]) : [
    ...(v.status !== UPDATED ? [`the status says '${v.status.slice(0, 80)}'`] : []),
    ...(v.partsOn ? [`${v.partsOn} part buttons on`] : []), ...(v.kitOn ? ['the kit button on'] : []),
    ...(v.saves ? [`${v.saves} files saved through the buttons`] : []),
    ...(/handed over/.test(v.exp) ? [`the export hook ${v.exp}`] : []), ...(/handed over/.test(v.kit) ? [`the kit hook: ${v.kit}`] : []),
  ]);
  const KINDS = [['the main stylesheet', 'assets/site.css'], ['the generator\'s stylesheet', 'generator/gen.css'], ['a font', 'assets/fonts/GeistMono.woff2'],
    ['the page\'s script', 'generator/app.js'], ['the worker', 'generator/worker.js'], ['the wasm', 'generator/replicad_single.wasm'],
    ['a wall drawing (in the page\'s HTML too)', 'generator/kit/w-band.svg'], ['a contents drawing (only fetched)', 'generator/kit/c-hook-horn.svg']];
  const cases = KINDS.map(([label, target]) => ({ label: `${label} gone before the page is whole`, target }));
  if (phase === 'before') {
    cases.push({ label: 'the main page\'s stylesheet gone (no downloads there): readable, unstyled, its one line at the top', target: 'assets/site.css', main: true });
    cases.push({ label: 'negative, the main page without its line', target: 'assets/site.css', main: true, failOpen: true, negative: true });
    cases.push({ label: 'negative, the page failing open, app.js gone (the kit button on in the HTML)', target: 'generator/app.js', failOpen: true, negative: true });
    cases.push({ label: 'negative, the page failing open, the stylesheets and fonts gone (the page\'s checks off)', failOpen: true, negative: true,
      target: ['assets/site.css', 'generator/gen.css', 'assets/fonts/GeistMono.woff2', 'assets/fonts/InstrumentSerif-Regular.woff2', 'assets/fonts/InstrumentSerif-Italic.woff2'] });
  }
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true,
    args: ['--disable-background-timer-throttling', '--disable-renderer-backgrounding'] });
  let good = true;
  try {
    const queue = [...cases], results = new Map();
    await Promise.all(Array.from({ length: 4 }, async () => { while (queue.length) { const c = queue.shift(); results.set(c, await visit(browser, c).catch((e) => ({ error: e.message }))); } }));
    for (const c of cases) {
      const v = results.get(c), p = v.error ? [v.error] : problems(v);
      const pass = c.negative ? p.length > 0 && !v.error : p.length === 0;
      good &&= pass;
      say(c.negative ? `${c.label}: ${pass ? `caught (${p.join('; ')})` : `MISSED (${v.error ?? 'no problem'})`}`
        : c.main ? `${c.label}: ${pass ? `'${v.line}', ${v.text} characters of text` : `FAIL: ${p.join('; ')}`}`
        : `${c.label}: ${pass ? `the line, ${v.partsOn} part buttons and the kit off, ${v.saves} saved, hooks ${v.exp === 'no hooks' ? 'absent (no script)' : 'refused'}` : `FAIL: ${p.join('; ')}`}`);
    }
  } finally { await browser.close(); }
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} the page fails closed: each revision file gone before the page is whole ends in the one line, nothing handed over`);
  ok &&= good;
} else if (mode === 'whole') {
  // Once the page is whole it asks its revision for nothing more (README "The generator page"). Visits at once, each its
  // own server and browser context; once the page is whole: products picked and built, an STL of each exported (the
  // hook), a part's button and the kit's button used, a kit built (the hook), and both kit views shown for the kits that
  // between them show every drawing a kit can show. Every request of the visit is recorded from navigation with its time
  // (Chrome's own, the page's and its worker's, cache hits too), and the page says when it became whole
  // (window.__rev.wholeAt, on its own clock, mapped onto Chrome's by the document's request timing). The rule, counted
  // from exactly that moment: no request to the revision (/r/<digest>/) and none made by the page's scripts. The icon,
  // the one exception: across the whole visit the browser may request an icon at most once, at an address among the
  // page's icon links as the server sent them (read from the HTML it served, not from the page); that one request may
  // fall after the moment if the browser, not a script, made it; and at the end of the visit the document's icon links
  // must be exactly those served (a script that changes or adds one fails, whether or not the browser fetched it).
  //   up       the server as it was
  //   deleted  the revision deleted from the server as soon as the page is whole (its files answer 404)
  //   offline  the browser offline as soon as the page is whole
  // Each works as up does, with the same bytes (every STL, the kit zip). Two parts (`--part 1|2`, each a stage of its
  // own), every scenario in each: 1 the wall clamp, the rail, the hook clamp, the hooks and the Ring holder, and the
  // negatives; 2 the U holder, the kit and its views. Negatives (part 1): the page fetching a drawing right after it
  // became whole (in the same task: caught, though a count from when the check sees whole misses it); the page showing
  // its drawings from the network as an earlier version did, its revision deleted; a script replacing the icon links
  // after whole (the browser then fetches another icon); the icon asked for twice (the links taken out and put back);
  // an icon link added by a script before whole. `--only <scenario>` runs one visit.
  const root = resolve(dirArg ?? ''), t = performance.now(), lines = [], say = (l) => lines.push(l);
  const only = process.argv.includes('--only') ? process.argv[process.argv.indexOf('--only') + 1] : '';
  const partArg = process.argv.includes('--part') ? process.argv[process.argv.indexOf('--part') + 1] : '';
  if (!['1', '2'].includes(partArg)) throw new Error('sitecheck.mjs whole <folder> --part 1|2 [--only up|deleted|offline|mutant|late|icons]');
  if (process.argv.includes('--only') && !['up', 'deleted', 'offline', 'mutant', 'late', 'icons'].includes(only)) throw new Error(`--only ${only}: up, deleted, offline, mutant, late or icons`);
  const plan = [{ scenario: 'up' }, { scenario: 'deleted' }, { scenario: 'offline' },
    ...(partArg === '1' ? [{ scenario: 'up', mutant: true }, { scenario: 'deleted', late: true },
      { scenario: 'up', icons: 'replaced' }, { scenario: 'up', icons: 'twice' }, { scenario: 'up', icons: 'added' }, { scenario: 'up', icons: 'query' }] : [])]
    .filter((v) => !only || (only === 'late' ? v.late : only === 'mutant' ? v.mutant : only === 'icons' ? v.icons : v.scenario === only && !v.late && !v.mutant && !v.icons));
  if (!plan.length) throw new Error(`--only ${only} with --part ${partArg} selects no visit: a run of nothing is never a pass`);
  const d = revisionOf(root), rev = `/${REVISIONS}/${d}/`;
  const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
  // the kits whose two views between them show every drawing a kit can show (from the page's own kitpic.ts)
  const { DEFAULT_KIT, kitPlan } = await import('./catalog.ts');
  const { wallPicture, kitContents, DRAWINGS } = await import('./kitpic.ts');
  const base = (x) => x.slice(x.lastIndexOf('/') + 1), cands = [];
  for (const rod of [18, 19.05, 20, 21, 22, 22.5, 24, 26]) for (const mount of ['band', 'rail']) for (const perRod of [2, 3, 4, 5]) for (const covers of [true, false]) {
    const k = { ...structuredClone(DEFAULT_KIT), rod, mount, perRod, covers, items: DEFAULT_KIT.items.map((i) => ({ ...i, qty: 1 })) };
    const plan = kitPlan(k);
    if (plan.refusal) continue;
    const c = kitContents(k, plan);
    cands.push({ k: { rod, mount, perRod, covers }, set: new Set([...(wallPicture(k)?.imgs ?? []).map((q) => base(q.src)),
      ...c.groups.flatMap((g) => g.items.map((i) => i.drawing)), ...c.hardware.map((h) => h.drawing)].filter(Boolean).map(base)) });
  }
  const showable = new Set(cands.flatMap((c) => [...c.set])), need = new Set(showable), kits = [];
  while (need.size) {
    const [best] = cands.map((c) => [c, [...c.set].filter((x) => need.has(x)).length]).sort((x, y) => y[1] - x[1]);
    kits.push(best[0].k);
    for (const x of best[0].set) need.delete(x);
  }
  const never = DRAWINGS.filter((x) => !showable.has(x));
  // every product the page offers (the rail at two dowels: one piece; the hooks' other kinds are in the kit views), in
  // two parts; the kit and its views in the second
  const ALL_PICKS = [['the wall clamp', { product: 'band' }], ['the rail', { product: 'rail', rail: { n: 2 } }], ['the hook clamp', { product: 'hook-clamp' }],
    ['the hooks', { product: 'hooks', hook: { kind: 'j' } }], ['the Ring holder', { product: 'ring-holder' }], ['the U holder', { product: 'u-holder' }]];
  const PICKS = partArg === '1' ? ALL_PICKS.slice(0, 5) : ALL_PICKS.slice(5), KIT = partArg === '2';
  const { createServer } = await import('node:http');
  const { default: puppeteer } = await import('puppeteer-core');
  async function visit(browser, { scenario, late = false, mutant = false, icons = '' }) {
    let gone = false, setup = '', servedIcons = null;
    const server = createServer((req, res) => {
      const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      if (gone && path.startsWith(rev)) { res.writeHead(404, { 'content-type': 'text/html', 'cache-control': 'no-cache' }).end(readFileSync(join(root, '404.html'))); return; }
      const file = join(root, path.endsWith('/') ? `${path}index.html` : path);
      if (!existsSync(file) || !statSync(file).isFile()) { res.writeHead(404).end(); return; }
      let body = readFileSync(file);
      if (late && path === `${rev}generator/app.js`) {                    // the page as an earlier version had it: drawings from the network
        const js = body.toString(), out = js.replace(/const drawings(\d*) = DRAWINGS(\d*)\.map\(/, 'const drawings$1 = [].map(')
          .replace(/held(\d*)\.get\(path\.slice\(path\.lastIndexOf\("\/"\) \+ 1\)\) \?\? path/, 'path');
        if (out.length > js.length - 20) { setup = 'the page\'s held drawings were not found in app.js (the negative could not be set up)'; res.writeHead(500).end(); return; }
        body = Buffer.from(out);
      }
      if (icons && path === `${rev}generator/app.js`) {                  // a script at the page's icon links
        const js = body.toString(), at = /head(\d*)\.whole = true;/;
        const out = icons === 'added' ? `document.head.append(Object.assign(document.createElement("link"), { rel: "icon", href: "/icon-192.png" }));\n${js}`
          : icons === 'query' ? `for (const l of document.querySelectorAll("link[rel~=icon]")) l.href += "?changed=1";\n${js}`
          : js.replace(at, icons === 'replaced'
            ? 'head$1.whole = true; setTimeout(() => { for (const l of document.querySelectorAll("link[rel~=icon]")) l.remove(); document.head.append(Object.assign(document.createElement("link"), { rel: "icon", href: "/icon-192.png" })); }, 300);'
            : 'head$1.whole = true; setTimeout(() => { const ls = [...document.querySelectorAll("link[rel~=icon]")]; for (const l of ls) l.remove(); setTimeout(() => { for (const l of ls) document.head.append(l); }, 50); }, 300);');
        if (out === js) { setup = 'the moment the page becomes whole was not found in app.js (the negative could not be set up)'; res.writeHead(500).end(); return; }
        body = Buffer.from(out);
      }
      if (path === '/generator/') servedIcons = iconLinks(body.toString(), `${origin}${path}`);   // the page as the server sends it
      if (mutant && path === `${rev}generator/app.js`) {                  // a fetch of a drawing right after the page became whole
        const js = body.toString(), out = js.replace(/head(\d*)\.whole = true;/, 'head$1.whole = true; fetch(new URL("kit/w-band.svg", import.meta.url));');
        if (out === js) { setup = 'the moment the page becomes whole was not found in app.js (the negative could not be set up)'; res.writeHead(500).end(); return; }
        body = Buffer.from(out);
      }
      res.writeHead(200, { 'content-type': TYPE[file.slice(file.lastIndexOf('.'))] ?? 'application/octet-stream',
        'cache-control': path.startsWith(rev) ? 'public, max-age=31536000, immutable' : 'no-cache' }).end(body);
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    const origin = `http://127.0.0.1:${server.address().port}`;
    const ctx = await browser.createBrowserContext(), page = await ctx.newPage();
    let whole = false;
    const seen = [], errors = [], timed = new Map();             // seen: what the check saw after it saw whole (the earlier count)
    page.on('request', (r) => { if (r.url().startsWith(origin)) timed.has(r.id) || timed.set(r.id, { url: r.url(), at: null, by: '?', from: 'puppeteer' }); if (whole && r.url().startsWith(origin)) seen.push(r.url().slice(origin.length)); });
    // every request from navigation with Chrome's time (seconds on its monotonic clock), the page's and its worker's
    const note = (from) => (e) => timed.set(e.requestId, { url: e.request.url, at: e.timestamp * 1000, by: e.initiator?.type ?? '?', from });
    const cdp = await page.createCDPSession();
    await cdp.send('Network.enable');
    let docTiming = null;
    cdp.on('Network.requestWillBeSent', note('page'));
    cdp.on('Network.responseReceived', (e) => { if (e.type === 'Document' && !docTiming && e.response.timing) docTiming = e.response.timing; });
    page.on('workercreated', (wk) => wk.client.on('Network.requestWillBeSent', note('worker')));
    page.on('pageerror', (e) => errors.push(String(e.message ?? e)));
    const ev = (fn, ...a) => page.evaluate(fn, ...a);
    const built = (before) => page.waitForFunction((b) => { const s = window.__gen?.state(); return s && s.doneId > b && !s.busy && s.buildId === s.doneId; }, { timeout: 20_000, polling: 50 }, before);
    try {
      await page.evaluateOnNewDocument(() => {                    // saves recorded with their blobs, never written to disk
        window.__saves = [];
        const blobs = new Map(), make = URL.createObjectURL;
        URL.createObjectURL = (b) => { const u = make.call(URL, b); blobs.set(u, b); return u; };
        HTMLAnchorElement.prototype.click = function () { window.__saves.push({ name: this.download, blob: blobs.get(this.href) }); };
      });
      await page.goto(`${origin}/generator/`, { waitUntil: 'domcontentloaded' });
      await page.waitForFunction(() => { const s = window.__gen?.state(); return s && (s.whole ?? true) && s.doneId > 0 && !s.busy && !!document.querySelector('#parts button:not([disabled])'); }, { timeout: 20_000, polling: 50 });
      whole = true;                                               // (the check sees it: the earlier count began here)
      if (scenario === 'deleted') gone = true;
      if (scenario === 'offline') await page.setOfflineMode(true);
      const hashes = {};
      const digest = (b64) => ev(async (x) => { const b = Uint8Array.from(atob(x), (c) => c.charCodeAt(0)); return [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map((v) => v.toString(16).padStart(2, '0')).join('').slice(0, 16); }, b64);
      for (const [label, selection] of late || mutant || icons ? [] : PICKS) {
        const before = await ev(() => window.__gen.state().doneId);
        await ev((x) => window.__gen.select(x), selection);
        await built(before);
        const key = await ev(() => window.__gen.state().plan[0].key);
        hashes[`${label} (${key}.stl)`] = await digest(await ev((k) => window.__gen.exportFile(k, 'stl'), key));
      }
      if (!late && !mutant && !icons) {
        await ev(() => document.querySelector('#parts button[data-f="stl"]:not([disabled])')?.click());
        await page.waitForFunction(() => window.__saves.length >= 1, { timeout: 10_000, polling: 50 });
      }
      if (KIT && !late && !mutant && !icons) {
        await ev(() => document.getElementById('kitGo').click()); // the kit, made and saved by its button
        await page.waitForFunction(() => window.__saves.length >= 2, { timeout: 15_000, polling: 50 });
        hashes['the default kit (its zip, saved by the button)'] = await ev(async () => { const b = window.__saves[1].blob;
          return b ? [...new Uint8Array(await crypto.subtle.digest('SHA-256', await b.arrayBuffer()))].map((v) => v.toString(16).padStart(2, '0')).join('').slice(0, 16) : 'NO BLOB'; });
      }
      // both views of every kit that shows a drawing the others don't; the dowel typed in (an edit: nothing rebuilt)
      let imgs = 0, broken = 0;
      const committed = await ev(() => document.getElementById('dnum').value);
      for (const k of (KIT && !mutant && !icons) || late ? kits : []) {
        await ev((k) => {
          const set = (el, v, type = 'change') => { if (el.type === 'checkbox') el.checked = v; else el.value = String(v); el.dispatchEvent(new Event(type, { bubbles: true })); };
          set(document.getElementById('kitMount'), k.mount); set(document.getElementById('kitPerRod'), k.perRod); set(document.getElementById('kitCovers'), k.covers);
          for (const i of document.querySelectorAll('#kitItems input[data-f="qty"]')) set(i, 1);
          set(document.getElementById('dnum'), k.rod, 'input');
        }, k);
        for (const view of ['wall', 'contents']) {
          await page.click(`label[for="kv-${view}"]`);
          const r = await ev(async (box) => {
            const list = [...document.querySelectorAll(`${box} img`)];
            for (const i of list) i.loading = 'eager';            // (lazy: an image out of view would never load)
            await Promise.all(list.map((i) => (i.complete ? null : new Promise((ok) => { i.onload = i.onerror = ok; setTimeout(ok, 5000); }))));
            return { n: list.length, bad: list.filter((i) => !i.naturalWidth).length };
          }, view === 'wall' ? '#kitWall' : '#kitContents');
          imgs += r.n; broken += r.bad;
        }
      }
      await ev((v) => { const el = document.getElementById('dnum'); el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); }, committed);
      if (mutant || icons) await new Promise((r) => setTimeout(r, icons ? 1500 : 500));
      const end = await ev(() => ({ status: document.getElementById('status').textContent, fatal: window.__gen.state().fatal,
        partsOn: document.querySelectorAll('#parts button:not([disabled])').length, saves: window.__saves.length,
        wholeAt: window.__rev?.wholeAt ?? null, requestStart: performance.getEntriesByType('navigation')[0]?.requestStart ?? null,
        docIcons: [...document.querySelectorAll('link[rel~="icon"]')].map((l) => new URL(l.href).href) }));
      if (setup) throw new Error(setup);
      // the page's clock onto Chrome's: the document's request was sent at requestTime + sendStart (Chrome) = requestStart (page)
      if (end.wholeAt == null || end.requestStart == null || !docTiming) throw new Error(`the moment the page became whole could not be read (wholeAt ${end.wholeAt}, timing ${!!docTiming})`);
      const zero = docTiming.requestTime * 1000 + docTiming.sendStart - end.requestStart, at = zero + end.wholeAt;
      const all = [...timed.values()].filter((r) => /^https?:/.test(r.url)).map((r) => ({ ...r, path: r.url.startsWith(origin) ? r.url.slice(origin.length) : r.url, ms: r.at == null ? null : r.at - zero }));   // any host
      const SLACK = 0.2;                                          // ms: the page's clock is coarsened to 0.1 ms; counted early, never late
      const afterAll = all.filter((r) => r.ms == null || r.ms >= end.wholeAt - SLACK);
      // the icon: at most one request in the whole visit, to a link of the page as served; after whole only the browser's
      if (!servedIcons) throw new Error('the page was not served (its icon links could not be read)');
      const iconReqs = all.filter((r) => servedIcons.includes(r.url)), iconProblems = [];   // the full address: origin, path, query
      const rel = (u) => (u.startsWith(origin) ? u.slice(origin.length) : u);              // (for the messages only)
      const iconAfter = iconReqs.filter((r) => r.ms == null || r.ms >= end.wholeAt - SLACK);
      if (iconReqs.length > 1) iconProblems.push(`${iconReqs.length} icon requests in the visit (${iconReqs.map((r) => `${r.path} ${r.by}`).join(', ')}): at most one`);
      if (iconAfter.some((r) => r.by !== 'other')) iconProblems.push('an icon asked for by a script after whole');
      if (JSON.stringify(end.docIcons) !== JSON.stringify(servedIcons)) iconProblems.push(`the document's icon links at the end (${end.docIcons.map(rel).join(', ') || 'none'}) are not those served (${servedIcons.map(rel).join(', ')})`);
      const allowed = iconReqs.length === 1 && iconAfter.length === 1 && iconAfter[0].by === 'other' ? iconAfter : [];
      const after = afterAll.filter((r) => !allowed.includes(r));
      const before = all.filter((r) => r.ms != null && r.ms < end.wholeAt - SLACK);
      const lastBefore = before.reduce((m, r) => Math.max(m, r.ms), -Infinity);
      const doc = all.find((r) => r.path === '/generator/');
      const fav = iconReqs.map((r) => `${r.path} ${r.ms == null ? 'untimed' : `${r.ms >= end.wholeAt ? '+' : ''}${(r.ms - end.wholeAt).toFixed(1)} ms`}`);
      return { scenario, late, mutant, after: after.map((r) => `${r.path} (${r.ms == null ? 'untimed' : `${r.ms >= end.wholeAt ? '+' : ''}${(r.ms - end.wholeAt).toFixed(1)} ms`}, ${r.by}, ${r.from})`),
        afterPaths: after.map((r) => r.path), iconProblems, servedIcons: servedIcons.map(rel), allowed: allowed.map((r) => `${r.path} +${(r.ms - end.wholeAt).toFixed(1)} ms (${r.by})`), seen,
        log: { fav, n: all.length, before: before.length, untimed: all.filter((r) => r.ms == null).length, gap: end.wholeAt - lastBefore, wholeAt: end.wholeAt, doc: doc?.ms ?? null },
        hashes, imgs, broken, errors, ...end, icons };
    } finally { await ctx.close(); server.closeAllConnections(); server.close(); }
  }
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true,
    protocolTimeout: 40_000, args: ['--disable-background-timer-throttling', '--disable-renderer-backgrounding'] });
  let good = true;
  try {
    const got = await Promise.all(plan.map((v) => visit(browser, v).catch((e) => ({ ...v, error: e.message }))));
    const up = got.find((v) => v.scenario === 'up' && !v.late && !v.mutant && !v.icons);
    const kinds = (list) => Object.entries(list.reduce((m, u) => { const k = u.includes('/kit/') ? 'kit drawing' : u.replace(/.*\./, '.'); m[k] = (m[k] ?? 0) + 1; return m; }, {})).map(([k, n]) => `${n} ${k}`).join(', ') || 'none';
    const saves = KIT ? 2 : 1;
    for (const v of got) {
      const p = v.error ? [v.error] : [
        ...(v.after.length ? [`${v.after.length} requests to the site after whole (${kinds(v.afterPaths)}: ${v.after.slice(0, 2).join(', ')})`] : []), ...v.iconProblems,
        ...(v.broken ? [`${v.broken} of ${v.imgs} drawings did not show`] : []), ...(v.fatal ? [`the page stopped: '${v.status}'`] : []),
        ...(!v.late && !v.mutant && !v.icons && v.saves < saves ? [`${v.saves} saves through the buttons, not ${saves}`] : []),
        ...(up && v !== up && !v.late && !v.mutant && !v.icons ? Object.entries(up.hashes).filter(([k, h]) => v.hashes[k] !== h).map(([k]) => `${k}: other bytes than with the server up`) : []),
      ];
      const WANT = { replaced: /icon requests in the visit|icon links at the end/, twice: /icon requests in the visit/, added: /icon links at the end/, query: /icon links at the end/ };
      const neg = v.late || v.mutant || v.icons, pass = neg ? p.length > 0 && !v.error && (!v.icons || p.some((x) => WANT[v.icons].test(x))) : p.length === 0;
      good &&= pass;
      const name = v.icons ? `negative, ${{ replaced: 'a script replacing the icon links after whole', twice: 'the browser asking for the icon twice (the links taken out and put back, the same at the end)', added: 'an icon link added by a script before whole', query: 'a query added to the icon links before the app starts' }[v.icons]}`
        : v.mutant ? 'negative, the page fetching a drawing right after it became whole (the same task)'
        : v.late ? 'negative, the page showing its drawings from the network as an earlier version did, its revision deleted'
          : `${v.scenario === 'up' ? 'the server up' : v.scenario === 'deleted' ? 'the revision deleted from the server once whole' : 'the browser offline once whole'}`;
      const L = v.log ? `${v.log.n} requests from navigation (the document at ${v.log.doc?.toFixed(1)} ms), whole at ${v.log.wholeAt.toFixed(1)} ms, the last before it ${v.log.gap.toFixed(1)} ms earlier, ${v.log.untimed} untimed; the icon links served: ${v.servedIcons.join(', ')}; icon requests: ${v.log.fav.join(', ') || 'none'} (from whole); after whole: ${v.allowed.length ? `the browser's ${v.allowed.join(', ')}` : 'nothing'}` : '';
      say(neg ? `${name}: ${pass ? `caught (${p.join('; ')})${v.mutant ? `; counted from when the check saw whole (the earlier count): ${v.seen.length} requests` : ''}` : `MISSED (${v.error ?? 'nothing wrong found'})`}`
        : `${name}: ${pass ? `0 requests after whole but the favicon; ${PICKS.length} products built and exported${KIT ? ' and the kit' : ''}, ${Object.keys(v.hashes).length} files${v === up ? '' : ', the same bytes as with the server up'}, ${saves} saves${KIT ? `, ${v.imgs} drawings shown in ${kits.length * 2} views, all from memory` : ''}` : `FAIL: ${p.join('; ')}`}`);
      if (L && !neg) say(`  ${L}`);
    }
    if (KIT) say(`the kits shown: ${kits.map((k) => `${k.mount} Ø${k.rod} ${k.perRod} a dowel${k.covers ? '' : ' no covers'}`).join('; ')}: every one of the ${showable.size} drawings a kit can show; held but shown by no kit: ${never.join(', ') || 'none'}`);
  } finally { await browser.close(); }
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} once whole the page asks its revision for nothing (${PICKS.map(([l]) => l).join(', ')}${KIT ? ', the kit and its views' : ''}): it works with the revision deleted and offline, the same bytes${only ? ` (a subset: --only ${only})` : ''}`);
  ok &&= good;
} else if (mode === 'fresh') {
  // The preview's build path on a fresh dependency folder (setup.sh just run: only its node_modules): site.sh, as typed
  // (PORT=0 for a free port: the maintainer's 8765 and 8770 are never touched; demo.sh is the same command on 8765),
  // must build into <deps>/built/<digest>/, making the folders on its way, and serve the generator page. Negative: the
  // same start with the build not making its cache folder (ENOENT on its temporary folder) must fail.
  const t = performance.now(), lines = [], say = (l) => lines.push(l);
  const work = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-fresh-deps-'));   // the check's own folder
  /** A fresh dependency folder: only node_modules (a link to the real one; setup.sh would install it there). */
  const freshDeps = (name) => { const d = join(work, name); mkdirSync(d); symlinkSync(join(DEPS, 'node_modules'), join(d, 'node_modules')); return d; };
  const deps = freshDeps('deps');
  const patch = join(work, 'no-cache-folder.mjs');
  writeFileSync(patch, `import fs from 'node:fs'; import { syncBuiltinESMExports } from 'node:module';
const f = fs.mkdirSync; fs.mkdirSync = (p, o) => (String(p).endsWith('/built') ? undefined : f(p, o)); syncBuiltinESMExports();\n`);
  /** site.sh started with `env`; resolves when it serves (or exits): { code, out, url, dir, page }. */
  const preview = (env, at = deps) => new Promise((done) => {
    const child = spawn('sh', ['site.sh'], { cwd: join(HERE, '..'), env: { ...process.env, PORT: '0', DOWEL_REPLICAD_DEPS: at, ...env } });
    let out = '', settled = false;
    const finish = (r) => { if (settled) return; settled = true; clearTimeout(timer); child.kill('SIGTERM'); done({ out, ...r }); };
    const timer = setTimeout(() => finish({ code: 'timeout' }), 30_000);
    const read = async (b) => {
      out += b;
      const url = out.match(/generator: (http:\/\/\S+)/)?.[1], dir = out.match(/in \d+ ms: (\S+) \(plain static files/)?.[1];
      if (!url || settled) return;
      const r = await fetch(url).catch((e) => ({ status: String(e.message) }));
      finish({ code: 'serving', url, dir, page: r.status });
    };
    child.stdout.on('data', read); child.stderr.on('data', read);
    child.on('exit', (code) => finish({ code }));
  });
  const up = await preview({});
  const built = up.dir ?? '';
  const good = up.code === 'serving' && up.page === 200 && /^[0-9a-f]{16}$/.test(built.slice(join(deps, 'built').length + 1)) && built.startsWith(join(deps, 'built') + '/') && !verifyBuild(built, readFileSync(join(built, '.dowels-site-build'), 'utf8'));
  say(`sh site.sh (PORT=0) on a dependency folder holding only node_modules: ${up.code === 'serving' ? `served ${up.url.replace(/\d+\/generator\/$/, '<port>/generator/')}: ${up.page}; built into ${built.replace(deps, '<deps>')}` : `FAILED (${up.code}: ${up.out.trim().split('\n').pop()})`}`);
  const bug = await preview({ NODE_OPTIONS: `--import=${patch}` }, freshDeps('deps-bug'));
  const caught = bug.code !== 'serving' && bug.code !== 0 && /ENOENT/.test(bug.out);
  say(`negative, the build not making its cache folder: ${caught ? `caught (exit ${bug.code}: ${bug.out.trim().split('\n').pop().replace(deps, '<deps>').slice(0, 110)})` : `MISSED (${bug.code})`}`);
  rmSync(work, { recursive: true, force: true });
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good && caught ? 'PASS' : 'FAIL'} the preview on a fresh dependency folder builds into built/<digest>/ and serves`);
  ok &&= good && caught;
} else if (mode === 'replace') {
  // the OpenCascade notice's replacement steps, as published, with a changed library (a
  // valid custom section appended to the wasm, 00 02 01 58): from a copy of the project, in a dependency folder of its
  // own (the block's DOWEL_REPLICAD_DEPS, its value set here; the real cache is never touched)
  const t = performance.now(), lines = [], say = (l) => lines.push(l);
  const work = mkdtempSync(join(realpathSync(tmpdir()), 'dowels-replace-')), proj = join(work, 'project'), deps = join(work, 'deps'), mine = join(work, 'your-build');
  const root = resolve(HERE, '..', '..');
  const skip = (f) => /\/(out|node_modules|reports|screenshots|__pycache__|dist)(\/|$)|\.DS_Store$/.test(f);
  for (const d of ['generator', 'web', 'drawings/textures/LICENSE.json', 'THIRD_PARTY_NOTICES.md']) cpSync(join(root, d), join(proj, d), { recursive: true, filter: (f) => !skip(f) });
  const pkg = join(DEPS, 'node_modules', 'replicad-opencascadejs', 'dist');
  mkdirSync(mine, { recursive: true });
  cpSync(join(pkg, 'replicad_single.js'), join(mine, 'replicad_single.js'));
  const changed = Buffer.concat([readFileSync(join(pkg, 'replicad_single.wasm')), Buffer.from([0x00, 0x02, 0x01, 0x58])]);
  writeFileSync(join(mine, 'replicad_single.wasm'), changed);
  say(`your build: the package's loader and its wasm with a custom section added (${changed.length} bytes, valid: ${WebAssembly.validate(changed)})`);
  const block = OCCT_MD().match(/```sh\n( *# from the project root\n[\s\S]*?)\n *```/)?.[1];
  if (!block) throw new Error('the OpenCascade notice has no replacement block ("# from the project root")');
  const steps = block.split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#'))
    .map((l) => (l.startsWith('export DOWEL_REPLICAD_DEPS=') ? `export DOWEL_REPLICAD_DEPS="${deps}"` : l));
  const WHAT = 'One custom section added to the wasm, for the replacement check';
  const run = (cmds) => spawnSync('sh', ['-ec', cmds.join('\n')], { cwd: proj, encoding: 'utf8', timeout: 60_000,
    env: { ...process.env, YOUR_BUILD: mine, WHAT_CHANGED: WHAT, DOWEL_REPLICAD_DEPS: deps } });
  say(`the published steps (${steps.length}): ${steps.map((l) => l.split(' ').slice(0, 2).join(' ')).join('; ')}`);
  // negative: every step but the notice's: a replaced wasm with a stale notice must not build
  const stale = run(steps.filter((l) => !/notices\.mjs --library-changed/.test(l)));
  const staleOut = `${stale.stdout}${stale.stderr}`;
  const caught = stale.status !== 0 && /not the file the OpenCascade notice names/.test(staleOut);
  say(`negative, the replaced wasm with the notice not updated: ${caught ? 'the build refused it' : `NOT refused (exit ${stale.status})`}`);
  const r = run(steps);
  const out = `${r.stdout}${r.stderr}`;
  const wasms = r.status === 0 ? filesOf(join(proj, 'dist')).filter((f) => f.endsWith('replicad_single.wasm')) : [];
  const shipped = wasms.length === 1 && readFileSync(join(proj, 'dist', wasms[0])).equals(changed);
  const notice = readFileSync(join(proj, 'generator', 'demo', 'notice-opencascade.md'), 'utf8');
  const page = r.status === 0 ? readFileSync(join(proj, 'dist', 'licences', 'index.html'), 'utf8') : '';
  const said = notice.includes(`a changed build of the library: ${WHAT}.`) && page.includes(`a changed build of the library: ${WHAT}.`)
    && notice.includes(changed.length.toLocaleString('en-US'));
  say(`the steps as published: exit ${r.status}${r.status ? `: ${out.trim().split('\n').slice(-2).join(' | ')}` : ''}; the built site ships your wasm: ${shipped}; the notice and the licences page say it is changed, with its size: ${said}`);
  const good = caught && r.status === 0 && shipped && said;
  rmSync(work, { recursive: true, force: true });
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} the OpenCascade notice's replacement steps build the site with a changed library`);
  ok &&= good;
} else {
  console.error('usage: sitecheck.mjs static <built folder> | build | browser <built folder> | replace');
  process.exit(2);
}
console.log(`site check ${mode}: ${ok ? 'OK' : 'FAIL'} (${((performance.now() - T0) / 1000).toFixed(1)} s)`);
process.exit(ok ? 0 : 1);

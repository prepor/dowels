// What this repository publishes, checked before every push (check-public.sh; AGENTS.md). Everything tracked here is
// public for good. Two tiers, each promising only what it does; every part has negatives (broken inputs, in memory,
// that it must refuse) and prints its time.
//
// THE PRIVACY GUARD (strict, fails closed; no dependency): what it promises, of every tracked file:
//   links out  every tracked path is a regular file on disk (one deleted, or only in the index, fails); no tracked
//              symbolic link or submodule, and no tracked path under a folder that is one: every component of every
//              path, from the root down, is lstat-ed and must be a real folder or a regular file; every part reads
//              only those files, nothing through a link
//   committed  in a Git checkout, the project folder's tracked files have no uncommitted change, staged or unstaged
//              (git status, limited to the project folder), and no tracked path carries the index flag
//              assume-unchanged or skip-worktree (git ls-files -v), under which git status reports no change: the
//              check reads the files on disk, and they must be what a push sends, so commit first
//   documents  every document (Markdown, plain text, PDF, HTML, a file with no extension) is on DOCUMENTS below, by
//              path, and every listed one is tracked: adding a document is a deliberate act, done in the same commit
//   moved      no working-notes material: a reports folder, a concept or an experiment, the old documentation site, a
//              retired part
//   kinds      every file is of a kind on KINDS below, by its name and its first bytes (text: valid UTF-8 with no
//              NUL; STEP, STL, PNG, JPEG, PDF, an icon, the FreeCAD document, the woff2 fonts), and so is every member
//              of a FreeCAD document, the one container read as one: a zip whose every member is stored or deflated,
//              plain, and of a kind a FreeCAD document holds by name and first bytes (its XML, shapes and string lists
//              as text, its property lists with nothing packed in them, its thumbnail as a PNG). Any other kind of file
//              or member, or one that is not what its name says, is refused: a new kind is added on purpose. The six
//              woff2 fonts are pinned by path and sha256 on FONTS. The kinds are a gate only: no format is parsed
//   paths      no real home path (/Users/<name>/, /home/<name>/, C:\Users\<name>\, or one written into a folder's
//              name, -Users-<name>-), and not this machine's home folder or login name, in any file's path or bytes,
//              read as ASCII and as UTF-16 of both byte orders; in every zlib stream found in those bytes by brute
//              force (an inflate tried at every position that holds a valid zlib header, knowing nothing of the
//              format around it) and in every member of a FreeCAD document; and in every zlib stream inside those:
//              the raw bytes and two layers of inflation (a FreeCAD document's members are its first), and what a
//              third layer of compression holds is not read; and decoded: a JSON file's strings, any text's escapes
//              (\u002f, \x2f, \/, &#47;). Not read: data packed in any other way (another PDF filter, a zlib stream
//              with a preset dictionary or split across PNG image chunks, brotli inside the fonts, base64). The test
//              fixtures that need a home path are on FIXTURES, with why
//   secrets    nothing shaped like a credential (cloud and API keys, tokens, private keys, a secret assigned in code)
//              in a file's path, a text file, or a JSON file's strings after decoding. Only contiguous shapes: a
//              credential split across strings or lines, or encoded, is not caught (GitHub's secret scanning is the
//              second net)
//   sizes      no tracked file over 25 MB (25,000,000 bytes)
//   licences   every FreeCAD document says CC BY 4.0 (its License and LicenseURL) and names no one; no STEP header
//              names an author or an organisation, or carries a path
//
// THE DOCUMENT QUALITY (best effort): it finds mistakes in the docs. It is not a guard against anything private, and
// it reads only what is said here; other forms are not read:
//   links      the Markdown documents, parsed as CommonMark (markdown-it, from the dependency folder: without it this
//              part fails and says what to run): every relative link, image and reference definition the parser
//              reports leads to a file here (a #fragment to a heading); raw HTML carrying href or src in a Markdown
//              document is refused (write it as a Markdown link). The HTML pages are web/links.mjs's, not read here
//   pointers   every path a Markdown document writes in a code span (outside its commands), normalised first: one
//              that leaves the repository, or is not there after normalising, fails; what a run writes (an out, dist,
//              built or screenshots folder) is allowed after normalising; licences/<name> is one of the licence texts
//              the site has (committed, or written by the build from demo/notices.mjs); and every Markdown document
//              named anywhere in a Markdown document's text, or in a tracked source file (a comment, a message), is one here
//   commands   every command the docs give (README, CONTRIBUTING, AGENTS, generator/README: code blocks and code spans)
//              resolves from where they say to run it: its script, its --import, its npm script with or without
//              --prefix, the files it copies
//   wording    no AI agent or model name, brief, round N, phase N, review round, hand-off, orchestrator, owner or
//              agent in any tracked text file, unless the file is allowed that term (BANNED_OK, with why)
//
//   node check-public.mjs            (sh check-public.sh; about two seconds)
// The tracked files come from `git ls-files`, and in a Git checkout they must be on disk and committed (links out,
// committed); outside a Git checkout (a copy of the tree) every file is read as it is, except what the repository
// ignores by convention (out/, dist/, node_modules/, caches).
import { execFileSync, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, realpathSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir, userInfo } from 'node:os';
import { dirname, join, posix, relative, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { deflateRawSync, deflateSync, inflateRawSync, inflateSync } from 'node:zlib';
const deflate = (t) => deflateSync(Buffer.from(t, 'latin1'));

const ROOT = dirname(fileURLToPath(import.meta.url));
const T0 = performance.now();
let ok = true;
const part = (name, fn) => {
  const t = performance.now();
  const lines = [];
  const good = fn((l) => lines.push(l));
  for (const l of lines) console.log(`    ${l}`);
  console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${good ? 'PASS' : 'FAIL'} ${name}`);
  ok &&= good;
};
const neg = (say, label, got) => {
  say(`negative, ${label}: ${got.length ? `caught (${got[0]})` : 'MISSED'}`);
  return got.length > 0;
};

// ------------------------------------------------------------------------------------------------ the files
const IGNORED_DIRS = new Set(['.git', 'node_modules', 'out', 'dist', '__pycache__', '.ruff_cache', '.pytest_cache', 'screenshots']);
/** The tracked paths with git's mode for each: [[mode, path]]; outside a checkout, every file of the tree (a symbolic
 *  link reported as one, never followed). */
function trackedEntries() {
  try {
    const out = execFileSync('git', ['ls-files', '-s', '-z'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'ignore'] }).toString();
    const byPath = new Map(out.split('\0').filter(Boolean).map((l) => { const tab = l.indexOf('\t'); return [l.slice(tab + 1), l.split(' ')[0]]; }));
    // what a push sends is what is committed: the project folder's tracked files, staged or not, against HEAD
    const status = execFileSync('git', ['--no-optional-locks', 'status', '--porcelain=v1', '-z', '--untracked-files=no', '--', '.'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'ignore'] }).toString();
    const flags = execFileSync('git', ['ls-files', '-v', '-z'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'ignore'] }).toString();   // the index's own flags
    return { how: 'git ls-files', entries: [...byPath].map(([f, mode]) => [mode, f]), status, flags };
  } catch {
    const walk = (d) => readdirSync(join(ROOT, d), { withFileTypes: true }).flatMap((e) => {
      const rel = d ? `${d}/${e.name}` : e.name;
      if (e.isDirectory()) return IGNORED_DIRS.has(e.name) ? [] : walk(rel);
      return e.name === '.DS_Store' ? [] : [[e.isSymbolicLink() ? '120000' : '100644', rel]];
    });
    return { how: 'every file (not a git checkout)', entries: walk(''), status: null, flags: null };
  }
}
/** The tracked paths sorted: regular files, read by the parts below, and what is not one (a symbolic link by git's mode
 *  or in the working tree now, a submodule, a path that is not on disk: deleted, or only in the index), never read. */
export function sortEntries(entries, lstat) {
  const files = [], others = [], folders = new Map();
  // every folder on the way, from the root down, must be a real folder (lstat: a link at any level is never followed)
  const folder = (a) => {
    if (!folders.has(a)) { let k = 'gone'; try { const st = lstat(a); k = st.isSymbolicLink() ? 'link' : st.isDirectory() ? 'dir' : 'other'; } catch { /* not there */ } folders.set(a, k); }
    return folders.get(a);
  };
  for (const [mode, f] of entries) {
    const parts = f.split('/'), up = parts.slice(0, -1).map((_, i) => parts.slice(0, i + 1).join('/')).find((a) => folder(a) !== 'dir');
    if (up && folder(up) === 'link') { others.push([f, `under ${up}, a symbolic link`]); continue; }
    if (up && folder(up) === 'other') { others.push([f, `under ${up}, not a folder`]); continue; }
    if (up) { others.push([f, `under ${up}, which is not on disk: tracked but not read (commit first)`]); continue; }
    let st = null;
    try { st = lstat(f); } catch { others.push([f, 'tracked, but not a file on disk (deleted, or only in the index): the check reads the files on disk, and a push sends what is tracked (commit first)']); continue; }
    if (mode === '120000' || st?.isSymbolicLink()) others.push([f, 'a symbolic link']);
    else if (mode === '160000') others.push([f, 'a submodule']);
    else if (st?.isFile()) files.push(f);
    else if (st) others.push([f, 'not a regular file']);
  }
  return { files, others };
}
const { how, entries, status, flags } = trackedEntries();
/** Every tracked path that carries an index flag under which git status does not report a change (git ls-files -v:
 *  a lower-case tag is assume-unchanged, S or s skip-worktree): [problem]. */
export function flagProblems(lsFilesV) {
  return lsFilesV.split('\0').filter(Boolean).flatMap((l) => {
    const tag = l[0], f = l.slice(2), why = [tag !== tag.toUpperCase() ? 'assume-unchanged' : '', /[Ss]/.test(tag) ? 'skip-worktree' : ''].filter(Boolean);
    return why.length ? [`${f}: the index flag ${why.join(' and ')}, under which git status does not report a change: clear it (git update-index --no-${why[0]} ${f}), commit, and run again`] : [];
  });
}
/** git ls-files -v of a scratch repository (under the system temp folder, removed after) with one tracked file flagged
 *  assume-unchanged and one skip-worktree: the flags as git writes them, for the negatives. */
function scratchFlags() {
  const d = mkdtempSync(join(realpathSync(tmpdir()), 'check-public-index-'));
  const git = (...a) => execFileSync('git', ['-c', 'user.name=check', '-c', 'user.email=check@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', ...a],
    { cwd: d, stdio: ['ignore', 'pipe', 'ignore'] }).toString();
  try {
    git('init', '-q');
    writeFileSync(join(d, 'masked.json'), '{}\n'); writeFileSync(join(d, 'skipped.json'), '{}\n'); writeFileSync(join(d, 'plain.json'), '{}\n');
    git('add', '.'); git('commit', '-q', '-m', 'scratch');
    git('update-index', '--assume-unchanged', 'masked.json'); git('update-index', '--skip-worktree', 'skipped.json');
    return git('ls-files', '-v', '-z');
  } finally { rmSync(d, { recursive: true, force: true }); }
}
/** Every uncommitted change of git status's porcelain output (NUL-separated: XY, a space, the path; a rename's or a
 *  copy's source after it): [problem]. */
export function statusProblems(porcelain) {
  const out = [], items = porcelain.split('\0').filter(Boolean);
  for (let i = 0; i < items.length; i++) {
    const xy = items[i].slice(0, 2), f = items[i].slice(3);
    out.push(`${f}: an uncommitted change (${xy[0] !== ' ' ? 'staged' : ''}${xy[0] !== ' ' && xy[1] !== ' ' ? ' and ' : ''}${xy[1] !== ' ' ? 'not staged' : ''}: ${xy.trim()}): commit first, so the files read are what a push sends`);
    if (/[RC]/.test(xy[0])) i++;
  }
  return out;
}
const { files, others } = sortEntries(entries, (f) => lstatSync(join(ROOT, f)));
const bytes = new Map();
const read = (f) => { if (!bytes.has(f)) bytes.set(f, readFileSync(join(ROOT, f))); return bytes.get(f); };

/** The members of a zip (a FreeCAD document) whose names match `want`: [[name, bytes]]. */
function zipMembers(b, want) {
  const out = [];
  let eocd = b.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
  if (eocd < 0) return out;
  let at = b.readUInt32LE(eocd + 16);
  const n = b.readUInt16LE(eocd + 10);
  for (let i = 0; i < n && b.readUInt32LE(at) === 0x02014b50; i++) {
    const method = b.readUInt16LE(at + 10), size = b.readUInt32LE(at + 20), nameLen = b.readUInt16LE(at + 28);
    const extra = b.readUInt16LE(at + 30), comment = b.readUInt16LE(at + 32), local = b.readUInt32LE(at + 42);
    const name = b.subarray(at + 46, at + 46 + nameLen).toString('utf8');
    if (want.test(name)) {
      const start = local + 30 + b.readUInt16LE(local + 26) + b.readUInt16LE(local + 28);
      const raw = b.subarray(start, start + size);
      if (method === 8) { try { out.push([name, inflateRawSync(raw)]); } catch { out.push([name, raw]); } } else out.push([name, raw]);
    }
    at += 46 + nameLen + extra + comment;
  }
  return out;
}

const PNG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
// ------------------------------------------------------------------------------------------------ the kinds of file
/** The six fonts the site ships (third-party, with their licences), pinned by path and sha256: the one kind the check
 *  does not read inside (woff2 tables are Brotli-compressed). Another woff2, or one of these changed, is refused. */
export const FONTS = new Map([
  ['web/assets/fonts/GeistMono.woff2', 'af1f7dbd6c6cb00d176d013e4da7cff848497a6561005951e2cd0c2f61491368'],
  ['web/assets/fonts/InstrumentSerif-Italic.woff2', 'ec31c7fd6b878cb8cb1b0816147c1969f5bef9a3f3e0ac0f074b084bfa08fdaf'],
  ['web/assets/fonts/InstrumentSerif-Regular.woff2', 'f4c2d9c6e6590975a3c8e7b008d4c97fdbe34a44bdf717aacf787b0e7579b043'],
  ['web/hero-variants/pages/h2-frozen/fonts/GeistMono.woff2', 'af1f7dbd6c6cb00d176d013e4da7cff848497a6561005951e2cd0c2f61491368'],
  ['web/hero-variants/pages/h2-frozen/fonts/InstrumentSerif-Italic.woff2', 'ec31c7fd6b878cb8cb1b0816147c1969f5bef9a3f3e0ac0f074b084bfa08fdaf'],
  ['web/hero-variants/pages/h2-frozen/fonts/InstrumentSerif-Regular.woff2', 'f4c2d9c6e6590975a3c8e7b008d4c97fdbe34a44bdf717aacf787b0e7579b043'],
]);
const utf8 = new TextDecoder('utf-8', { fatal: true });
/** Text: valid UTF-8 with no NUL (a compressed or binary file under a text name fails both). */
const isUtf8Text = (b) => { if (b.includes(0)) return false; try { utf8.decode(b); return true; } catch { return false; } };
const isPng = (b) => b.subarray(0, 8).equals(PNG);
const PACKED_MAGIC = [[0x1f, 0x8b], [0x50, 0x4b], [0x42, 0x5a], [0x28, 0xb5], [0xfd, 0x37], [0x37, 0x7a]];
/** The members a FreeCAD document holds, by name and first bytes: [name, is it, what]: its XML, its shapes (OpenCascade
 *  BREP text) and string lists as text, its property lists (edges, placements, scales: raw numbers, nothing packed),
 *  its thumbnail as a PNG. */
const FC_MEMBERS = [[/^(Document|GuiDocument)\.xml$/, isUtf8Text, 'text'], [/\.(brp|brep)$/, isUtf8Text, 'text'], [/\.txt$/, isUtf8Text, 'text'],
  [/^(Edges|PlacementList|ScaleList)\d*$/, (b) => !PACKED_MAGIC.some(([x, y]) => b[0] === x && b[1] === y), 'property list (raw numbers, nothing packed)'],
  [/^thumbnails\/Thumbnail\.png$/, isPng, 'PNG']];
/** A zip's members: [{ name, data }] (stored, or deflated and inflated) or { why }. Every entry of the central
 *  directory, each checked against its local header; anything but stored or deflated, plain, is refused. */
function zipEntries(b) {
  const eocd = b.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
  if (eocd < 0 || eocd + 22 > b.length) return { why: 'no end of central directory' };
  const n = b.readUInt16LE(eocd + 10), out = [];
  let at = b.readUInt32LE(eocd + 16);
  for (let i = 0; i < n; i++) {
    if (at + 46 > b.length || b.readUInt32LE(at) !== 0x02014b50) return { why: `central directory entry ${i} unreadable` };
    const flags = b.readUInt16LE(at + 8), method = b.readUInt16LE(at + 10), csize = b.readUInt32LE(at + 20), usize = b.readUInt32LE(at + 24);
    const nameLen = b.readUInt16LE(at + 28), extra = b.readUInt16LE(at + 30), comment = b.readUInt16LE(at + 32), local = b.readUInt32LE(at + 42);
    const name = b.subarray(at + 46, at + 46 + nameLen).toString('utf8');
    if (local + 30 > b.length || b.readUInt32LE(local) !== 0x04034b50) return { why: `${name}: no local header` };
    const start = local + 30 + b.readUInt16LE(local + 26) + b.readUInt16LE(local + 28), raw = b.subarray(start, start + csize);
    let data = raw;
    if (flags & 1) return { why: `${name}: encrypted` };
    if (method === 8) { try { data = inflateRawSync(raw); } catch { return { why: `${name}: its deflate data does not inflate` }; } }
    else if (method !== 0) return { why: `${name}: compression method ${method} (only stored, 0, or deflated, 8, are read)` };
    if (data.length !== usize) return { why: `${name}: ${data.length} bytes, not the ${usize} its entry says` };
    out.push({ name, data });
    at += 46 + nameLen + extra + comment;
  }
  return { entries: out };
}
/** Every zlib stream in `b`, found by brute force: an inflate tried at every position that holds a valid zlib header
 *  (deflate, a window up to 32K, the header's check, no preset dictionary), knowing nothing of the format around it;
 *  the ones that inflate to their end, checksum included: [[offset, data]]. */
export function zlibStreams(b) {
  const out = [];
  for (let i = 0; i + 2 < b.length; i++) {
    const c = b[i], f = b[i + 1];
    if ((c & 0x0f) !== 8 || c >> 4 > 7 || ((c << 8) | f) % 31 !== 0 || f & 0x20) continue;
    try { out.push([i, inflateSync(b.subarray(i))]); } catch { /* not a stream that ends here */ }
  }
  return out;
}
/** How deep the scan goes: a file's raw bytes (1), what is inflated in them (2), and what is inflated in that (3): the
 *  raw bytes and two layers of inflation. */
const DEPTH = 3;
/** The kinds of file the repository may hold, by name and first bytes: [kind, the names it covers, is it]. Any other
 *  tracked file is refused: a new kind is added here on purpose. They are a gate only: every kind but the fonts is read
 *  the same way (contentsOf). */
export const KINDS = [
  ['text', /\.(md|txt|json|py|ts|mjs|js|sh|css|html|svg|xml|yml|gitignore|node-version)$|(^|\/)(LICENSE|_headers)$/, isUtf8Text],
  ['STEP', /\.(step|stp)$/i, (b) => b.subarray(0, 13).toString('latin1') === 'ISO-10303-21;' && isUtf8Text(b)],
  ['STL', /\.stl$/i, (b) => (b.length >= 84 && b.length === 84 + 50 * b.readUInt32LE(80)) || (b.subarray(0, 6).toString('latin1') === 'solid ' && isUtf8Text(b))],
  ['PNG', /\.png$/i, isPng],
  ['JPEG', /\.jpe?g$/i, (b) => b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff],
  ['PDF', /\.pdf$/i, (b) => b.subarray(0, 5).toString('latin1') === '%PDF-'],
  ['icon', /\.ico$/i, (b) => b.length >= 6 && b.readUInt16LE(0) === 0 && b.readUInt16LE(2) === 1],
  ['FreeCAD document', /\.FCStd$/, (b) => b.length > 4 && b.readUInt32LE(0) === 0x04034b50],
  ['font', /\.woff2$/i, (b) => b.subarray(0, 4).toString('latin1') === 'wOF2'],
];
/** What the scans read of a file, and why its kind refuses it: { kind, parts: [[label, bytes]], problems }. The parts:
 *  the file's bytes; every zlib stream found in them by brute force, inflated; a FreeCAD document's every member (of a
 *  kind it holds, by name and first bytes); and the same again inside whatever was inflated, to DEPTH. A font: its
 *  bytes only, and it must be on FONTS with its sha256. */
export function contentsOf(f, b) {
  const kind = KINDS.find(([, names]) => names.test(f)), parts = [[f, b]], problems = [];
  if (!kind) return { kind: null, parts, problems: [`${f}: a kind of file the check does not know (${posix.extname(f) || 'no extension'}): a new kind is added on purpose, to KINDS in check-public.mjs`] };
  const [name, , is] = kind;
  if (!is(b)) return { kind: name, parts, problems: [`${f}: not a ${name} file, though its name says so (its first bytes, or text that is not UTF-8)`] };
  if (name === 'font') {
    if (!FONTS.has(f)) problems.push(`${f}: a font not on FONTS (check-public.mjs): the check does not read inside fonts, so each is pinned by path and sha256`);
    else if (createHash('sha256').update(b).digest('hex') !== FONTS.get(f)) problems.push(`${f}: not the font FONTS pins (its sha256 changed)`);
    return { kind: name, parts, problems };
  }
  const dig = (label, x, depth) => {
    if (depth >= DEPTH) return;
    for (const [at, y] of zlibStreams(x)) { const l = `${label} (a zlib stream at byte ${at})`; parts.push([l, y]); dig(l, y, depth + 1); }
  };
  dig(f, b, 1);
  if (name === 'FreeCAD document') {
    const z = zipEntries(b);
    if (z.why) problems.push(`${f}: a zip that the check does not read whole (${z.why})`);
    for (const { name: m, data } of z.entries ?? []) {
      const as = FC_MEMBERS.find(([re]) => re.test(m)), label = `${f}/${m}`;
      if (!as) { problems.push(`${label}: a member a FreeCAD document does not hold: a new kind is added on purpose`); continue; }
      if (!as[1](data)) { problems.push(`${label}: not a ${as[2]}, though its name says so (packed data inside, or binary)`); continue; }
      parts.push([label, data]);
      dig(label, data, 2);
    }
  }
  return { kind: name, parts, problems };
}

// ------------------------------------------------------------------------------------------------ the checks, pure
/** Every document of the repository, by path: Markdown, plain text, PDF, HTML and files with no extension. A document
 *  not on this list fails the check: adding one to what is public is a deliberate act, done here in the same commit. */
export const DOCUMENTS = new Set([
  'README.md', 'AGENTS.md', 'CONTRIBUTING.md', 'ACCESSORIES.md', 'THIRD_PARTY_NOTICES.md', 'LICENSE', 'LICENSE-CC-BY-4.0.txt',
  'generator/README.md', 'generator/demo/notice-opencascade.md', 'generator/demo/index.html', 'generator/parity/requirements.txt',
  'references/sources.md', 'drawings/drilling-howto.pdf',
  'web/index.html', 'web/404.html', 'web/licences/index.html', 'web/robots.txt', 'web/requirements.txt', 'web/_headers',
  'web/assets/fonts/GeistMono-OFL.txt', 'web/assets/fonts/InstrumentSerif-OFL.txt',
  ...['compiler-rt', 'emscripten', 'libcxx', 'libcxxabi', 'mimalloc', 'musl', 'occt-lgpl-exception'].map((n) => `web/licences/${n}.txt`),
  'web/hero-variants/live-before-h2/README.md', 'web/hero-variants/live-before-h2/index-hero.html', 'web/hero-variants/pages/h2.html',
  'web/hero-variants/pages/h2-frozen/README.md', 'web/hero-variants/pages/h2-frozen/fonts/GeistMono-OFL.txt',
  'web/hero-variants/pages/h2-frozen/fonts/InstrumentSerif-OFL.txt',
]);
const DOC_EXT = /\.(md|markdown|mdx|txt|text|rst|adoc|asciidoc|org|tex|pdf|html?|rtf|docx?|odt|pages)$/i;
export const isDocument = (f) => DOC_EXT.test(f) || !posix.basename(f).includes('.');
/** Documents tracked and not on the list, and listed ones not tracked. */
export function documentProblems(list, documents = DOCUMENTS) {
  const tracked = new Set(list);
  return [...list.filter((f) => isDocument(f) && !documents.has(f)).map((f) => `${f}: a document not on DOCUMENTS (check-public.mjs); adding a document to the public repository is a deliberate act: put it on the list in the same commit`),
    ...[...documents].filter((f) => !tracked.has(f)).map((f) => `${f}: on DOCUMENTS but not tracked: take it off the list`)];
}
/** What belongs with the maintainer's notes, outside this repository, by where it is. */
export const MOVED = [
  [(f) => /(^|\/)reports\//.test(f), 'a reports folder'],
  [(f) => /(^|\/)(concepts|experiments)\//.test(f), 'a concept or an experiment'],
  [(f) => /^site\//.test(f), 'the old documentation site'],
  [(f) => /^cad\/accessories\/archive\/(peg|scoop|tile)\.step$/.test(f), 'a retired part'],
];
export const movedProblems = (list) => list.flatMap((f) => MOVED.filter(([is]) => is(f)).map(([, what]) => `${f}: ${what}`));

/** Files that must hold a home path to test the scans that refuse them, and why. */
export const FIXTURES = {
  'generator/demo/names.mjs': 'the site\'s name scan: its pattern and its negatives (a module path from another home)',
  'generator/demo/smoke.mjs': 'the page check names: its negatives (a module path from another home, a /home path)',
};
// a home path, also as tools write one into a folder's name: its slashes as dashes, -Users-<name>-... (a session's cache)
const HOME_RE = /\/Users\/(?!Shared\/|<)[^/\s"'`<>()]+\/|\/home\/(?!web_user\b|<)[^/\s"'`<>()]+\/|[A-Za-z]:\\Users\\[^\\\s"'`<>]+\\|(?<![\w-])-Users-[A-Za-z0-9._]+-/;
const COMMON_LOGINS = new Set(['runner', 'user', 'root', 'admin', 'ubuntu', 'vagrant', 'node', 'builder']);
/** What the scan looks for of a machine: its home folder, also as a folder name (its slashes and dots as dashes), and
 *  its login with any of . - _ between its words (a.b is a-b in a folder name made from a path), unless the login is
 *  too common to name anyone; and the byte patterns that find them (needles): the generic home shapes, the home
 *  folder and its folder-name form, the login's forms. The real scan uses this machine's (MACHINE); the negatives use
 *  a synthetic one, so they test the same thing on every machine. */
export function machineOf(home, login) {
  const slug = home.replace(/[/.]/g, '-');
  const re = login && login.length > 2 && !COMMON_LOGINS.has(login)
    ? new RegExp(`(?<![\\w.-])${login.split(/[._-]/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[._-]')}(?![\\w])`) : null;
  const forms = re ? [...new Set(['.', '-', '_'].map((c) => login.replace(/[._-]/g, c)))] : [];
  return { home: home.length > 3 ? home : '', slug: slug.length > 7 ? slug : '', re, forms,
    needles: [...new Set(['/Users/', '/home/', ':\\Users\\', '-Users-', ...(home.length > 3 ? [home] : []), ...(slug.length > 7 ? [slug] : []), ...forms])] };
}
const MACHINE = machineOf(homedir(), userInfo().username);
/** A real home path, or the machine's home folder or login, in a file's name or text; fixtures may hold home paths. */
export function pathProblem(name, text, fixtures = FIXTURES, machine = MACHINE) {
  if (machine.home && text.includes(machine.home)) return `this machine's home folder`;
  if (machine.slug && text.includes(machine.slug)) return `this machine's home folder, as a folder name`;
  if (machine.re && (machine.re.test(text) || machine.re.test(name))) return `this machine's login name`;
  const m = text.match(HOME_RE);
  if (m && !(name in fixtures)) return `a home path: ${m[0]}`;
  return '';
}

/** The forms a home path takes in bytes: ASCII (and UTF-8, Latin-1) and UTF-16 of both byte orders. */
const ENCODINGS = [
  ['ASCII', 1, (t) => Buffer.from(t, 'latin1'), (b) => b.toString('latin1')],
  ['UTF-16LE', 2, (t) => Buffer.from(t, 'utf16le'), (b) => b.toString('utf16le')],
  ['UTF-16BE', 2, (t) => Buffer.from(t, 'utf16le').swap16(), (b) => Buffer.from(b).swap16().toString('utf16le')],
];

/** The text around every place a file's bytes hold the start of a home path or this machine's login, decoded in the
 *  encoding it was found in: [[encoding, text]]. (A search of the raw bytes, so a whole 168 MB tree takes well under a
 *  second; only the few places found are decoded.) */
export function windowsOf(b, m = MACHINE) {
  const out = [];
  for (const [enc, w, to, from] of ENCODINGS) for (const n of m.needles) {
    const nb = to(n);
    for (let i = b.indexOf(nb); i >= 0; i = b.indexOf(nb, i + nb.length)) {
      const back = Math.min(i, 64 * w) - (Math.min(i, 64 * w) % w), s = i - back;
      out.push([enc, from(b.subarray(s, s + Math.floor((Math.min(b.length, i + nb.length + 256 * w) - s) / w) * w))]);
    }
  }
  return out;
}
/** A text with its escapes decoded (\uXXXX, \xXX, \/, \\, &#NN;, &#xNN;), or '' when it has none. */
export function unescaped(text) {
  if (!/\\[ux/\\]|&#/.test(text)) return '';
  return text.replace(/\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})|\\([/\\])|&#x([0-9a-fA-F]{1,6});|&#(\d{1,7});/g, (_, u, x, c, hx, d) => {
    if (c) return c;
    const n = parseInt(u ?? x ?? hx ?? d, u || x || hx ? 16 : 10);
    return n <= 0x10ffff ? String.fromCodePoint(n) : '';
  });
}
/** A JSON file's strings, keys and values, decoded, one per line; null when it is not JSON. */
export function jsonStrings(text) {
  let v;
  try { v = JSON.parse(text); } catch { return null; }
  const out = [];
  const walk = (x) => {
    if (typeof x === 'string') out.push(x);
    else if (Array.isArray(x)) x.forEach(walk);
    else if (x && typeof x === 'object') for (const [k, y] of Object.entries(x)) { out.push(k); walk(y); }
  };
  walk(v);
  return out.join('\n');
}
const isText = (b) => !b.subarray(0, 8000).includes(0);
/** Every home path, home folder or login name of this machine in a file: its name, its bytes (ASCII, UTF-16), all the
 *  kinds part reads of it (contentsOf: members, chunks, streams), and its decoded text (a JSON file's strings, any
 *  text's escapes). */
export function pathsIn(f, b, fixtures = FIXTURES, parts = contentsOf(f, b).parts, m = MACHINE) {
  const out = new Set();
  const hit = (where, text) => { const w = pathProblem(f, text, fixtures, m); if (w) out.add(`${where}: ${w}`); };
  hit(`${f} (its name)`, `/${f}`);                                 // every shape in the path's name too
  for (const [enc, text] of windowsOf(b, m)) hit(`${f} (${enc})`, text);
  for (const [label, x] of parts.slice(1)) {
    for (const [enc, text] of windowsOf(x, m)) hit(`${label} (${enc})`, text);
    if (isText(x)) { const u = unescaped(x.toString('utf8')); if (u) hit(`${label} (its escapes decoded)`, u); }
  }
  if (isText(b)) {
    const text = b.toString('utf8'), json = /\.json$/i.test(f) ? jsonStrings(text) : null;
    const decoded = json ?? unescaped(text);
    if (decoded) hit(`${f} (${json !== null ? 'its JSON strings decoded' : 'its escapes decoded'})`, decoded);
  }
  return [...out];
}

const SECRETS = [
  [/AKIA[0-9A-Z]{16}/, 'an AWS access key'],
  [/\bgh[pousr]_[A-Za-z0-9]{36,}/, 'a GitHub token'],
  [/\bgithub_pat_[A-Za-z0-9_]{40,}/, 'a GitHub token'],
  [/\bxox[abposr]-[A-Za-z0-9-]{10,}/, 'a Slack token'],
  [/-----BEGIN [A-Z ]*PRIVATE KEY-----/, 'a private key'],
  [/\bAIza[0-9A-Za-z_-]{35}\b/, 'a Google API key'],
  [/\b[sr]k_live_[0-9A-Za-z]{16,}/, 'a Stripe key'],
  [/\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/, 'a JSON web token'],
  [/(?<![A-Za-z0-9])(?:api[_-]?key|api[_-]?token|secret|password|passwd|auth[_-]?token|access[_-]?token)["']?\s*[:=]\s*["'][A-Za-z0-9+/_.=-]{16,}["']/i, 'a secret assigned in code'],
];
export const secretProblem = (text) => SECRETS.find(([re]) => re.test(text))?.[1] ?? '';
/** A credential's shape in a text file, or in a JSON file's strings after decoding. */
export function secretsIn(f, b) {
  const named = secretProblem(f);
  if (named) return `${named} (in its name)`;
  if (!isText(b)) return '';
  const text = b.toString('utf8'), w = secretProblem(text);
  if (w) return w;
  const json = /\.json$/i.test(f) ? jsonStrings(text) : null;
  return json ? (secretProblem(json) && `${secretProblem(json)} (in its JSON strings, decoded)`) : '';
}

/** GitHub's anchor for a Markdown heading. */
const slug = (h) => h.trim().toLowerCase().replace(/<[^>]*>/g, '').replace(/[^\p{L}\p{N}\s_-]/gu, '').replace(/\s/g, '-');
function anchorsOf(text, md) {                                  // the headings as the Markdown parser reads them (# and Setext)
  const seen = new Map(), out = new Set(), tokens = md.parse(text, {});
  tokens.forEach((t, i) => {
    if (t.type !== 'heading_open') return;
    const s = slug(tokens[i + 1].content.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')), n = seen.get(s) ?? 0;
    out.add(n ? `${s}-${n}` : s);
    seen.set(s, n + 1);
  });
  for (const m of text.matchAll(/\sid="([^"]+)"/g)) out.add(m[1]);
  return out;
}
/** A site path, as the site build lays out its pages (generator/demo/serve.mjs): web/ is the site's root,
 *  generator/demo/ is /generator/; the build writes the bundles, the wasm and the licence texts (`licences`). */
const BUILT = new Set(['generator/app.js', 'generator/worker.js', 'generator/replicad_single.wasm']);
function siteFile(sitePath, has, licences = new Set()) {
  const p = sitePath === '' || sitePath.endsWith('/') ? `${sitePath}index.html` : sitePath;
  if (p === '..' || p.startsWith('../')) return false;
  if (BUILT.has(p) || licences.has(p)) return true;                 // what the build writes: the bundles, the wasm, the licence texts
  if (p.startsWith('generator/')) return has(`generator/demo/${p.slice(10)}`);
  return has(`web/${p}`) || has(`web/${p}/index.html`);
}
/** Every relative link, image and reference definition of a Markdown document, as CommonMark (markdown-it, `md`)
 *  reads it, that leads nowhere here; and raw HTML carrying an address, which it refuses (a Markdown link instead). */
export function linkProblems(f, text, has, readText, md) {
  const out = [], env = {}, targets = [];
  const walk = (list) => {
    for (const t of list) {
      if (t.type === 'link_open') targets.push(t.attrGet('href'));
      if (t.type === 'image') targets.push(t.attrGet('src'));
      if ((t.type === 'html_block' || t.type === 'html_inline') && /\b(href|src|srcset)\s*=/i.test(t.content)) out.push(`${f}: raw HTML with an address (${JSON.stringify(t.content.trim().slice(0, 60))}): write it as a Markdown link`);
      if (t.children) walk(t.children);
    }
  };
  walk(md.parse(text, env));
  for (const r of Object.values(env.references ?? {})) targets.push(r.href);   // every definition, used or not
  for (const t of targets) {
    if (!t || /^[a-z][a-z0-9+.-]*:|^\/\//i.test(t)) continue;          // another scheme or host: not a file here
    let [path, frag] = t.split('#');
    try { path = decodeURIComponent(path.split('?')[0]); } catch { out.push(`${f}: ${t} (an address that does not decode)`); continue; }
    const target = path === '' ? f : posix.normalize(path.startsWith('/') ? path.slice(1) : posix.join(posix.dirname(f), path)).replace(/\/$/, '');
    if (target === '..' || target.startsWith('../')) { out.push(`${f}: ${t} (outside the repository)`); continue; }
    if (!has(target) && !has(`${target}/`)) { out.push(`${f}: ${t} (no ${target})`); continue; }
    if (frag && target.endsWith('.md') && has(target) && !anchorsOf(readText(target), md).has(frag)) out.push(`${f}: ${t} (no heading #${frag} in ${target})`);
  }
  return out;
}
/** markdown-it from the dependency folder (the quality tier's one dependency): { md } or { why }. */
async function markdownIt() {
  const deps = process.env.DOWEL_REPLICAD_DEPS || join(homedir(), '.cache', 'dowel-replicad'), at = join(deps, 'node_modules', 'markdown-it');
  try {
    const entry = JSON.parse(readFileSync(join(at, 'package.json'), 'utf8')).exports['.'].import.default;
    const { default: MarkdownIt } = await import(pathToFileURL(join(at, entry)).href);
    return { md: new MarkdownIt({ html: true }) };
  } catch {
    return { why: `no markdown-it in the dependency folder (${deps.replace(homedir(), '~')}): run sh generator/setup.sh, which installs generator/package-lock.json there` };
  }
}


/** Where each document's commands run: its default, and a fenced block's own `# from <folder>` line. */
const DOC_BASE = { 'README.md': '', 'CONTRIBUTING.md': '', 'AGENTS.md': '', 'generator/README.md': 'generator' };
const baseOf = (text, dflt) => {
  const m = text.match(/\bfrom (the project root|`([\w./-]+?)\/?`)/);       // "from the project root", "from `generator/`"
  return !m ? dflt : m[1] === 'the project root' ? '' : posix.normalize(posix.join(dflt, m[2])).replace(/^\.$/, '');
};
const COMMAND = /^(?:[A-Z_]+=\S+\s+)*(?:sh|bash|node|npm|python3|\$FC)\s/;
/** The commands of a Markdown document: [{ cmd, base, where }]. */
export function docCommands(f, md) {
  const out = [], dflt = DOC_BASE[f] ?? posix.dirname(f).replace(/^\.$/, '');
  for (const m of md.matchAll(/^```(?:sh|bash|shell)?\n([\s\S]*?)^```/gm)) {
    const base = baseOf(m[1].split('\n').slice(0, 3).join('\n'), dflt);
    for (const line of m[1].split('\n')) {
      const cmd = line.replace(/\s+#.*$/, '').trim();
      if (COMMAND.test(cmd + ' ') || /^(cp|mkdir|cd)\s/.test(cmd)) out.push({ cmd, base, where: `${f} (a code block)` });
    }
  }
  const prose = md.replace(/^```[\s\S]*?^```/gm, '');
  for (const m of prose.matchAll(/`([^`\n]+)`/g)) {
    if (!COMMAND.test(m[1] + ' ')) continue;
    const before = prose.slice(Math.max(0, m.index - 40), m.index);
    out.push({ cmd: m[1], base: /\bfrom\b/.test(before) ? baseOf(before + ' ', dflt) : dflt, where: f });
  }
  return out;
}
const words = (cmd) => [...cmd.matchAll(/"([^"]*)"|'([^']*)'|(\S+)/g)].map((m) => m[1] ?? m[2] ?? m[3]);
const literal = (w) => w && !/[<>$*{}|]|\.\.\./.test(w);
/** What a documented command names that is not there, run from its base: [problem]. */
export function commandProblems({ cmd, base, where }, exists, scriptsOf) {
  const out = [];
  let at = base;
  for (const part of cmd.split(/\s*(?:&&|;|\|\|)\s*/)) {
    let w = words(part);
    while (w.length && /^[A-Z_]+=/.test(w[0])) w = w.slice(1);
    const [head, ...args] = w;
    const need = (p, what) => { if (literal(p) && !exists(posix.normalize(posix.join(at, p)))) out.push(`${where}: \`${cmd}\` (from ${at || 'the project root'}): no ${what} ${p}`); };
    if (head === 'cd') { if (literal(args[0])) { need(args[0], 'folder'); at = posix.normalize(posix.join(at, args[0])).replace(/^\.$/, ''); } continue; }
    if (head === 'sh' || head === 'bash') { if (args[0] && !args[0].startsWith('-')) need(args[0], 'script'); continue; }
    if (head === 'python3' || head === '$FC') { const s = args.find((a) => !a.startsWith('-')); if (s && /\.py$/.test(s)) need(s, 'script'); continue; }
    if (head === 'node') {
      for (let i = 0; i < args.length; i++) {
        if (args[i] === '--import') { need(args[++i], 'module'); continue; }
        if (args[i] === '-e' || args[i] === '--input-type=module') break;
        if (!args[i].startsWith('-')) { if (/\.(m?js|ts)$/.test(args[i])) need(args[i], 'script'); break; }
      }
      continue;
    }
    if (head === 'npm') {
      const eq = args.find((a) => a.startsWith('--prefix=')), pi = args.indexOf('--prefix');
      const prefix = eq ? eq.slice(9) : pi >= 0 ? args[pi + 1] : '';
      const rest = args.filter((a, i) => !a.startsWith('-') && !(pi >= 0 && i === pi + 1));
      // npm run <script> (or run-script), npm test, npm start: with --prefix or from where the command runs
      const script = /^(run|run-script)$/.test(rest[0]) ? rest[1] : /^(test|start)$/.test(rest[0]) ? rest[0] : null;
      if (script && literal(script) && (!prefix || literal(prefix))) {
        const dir = posix.normalize(posix.join(at, prefix || '.')).replace(/^\.$/, '');
        const scripts = scriptsOf(dir);
        if (!scripts) out.push(`${where}: \`${cmd}\`: no package.json in ${dir || 'the project root'}`);
        else if (!(script in scripts)) out.push(`${where}: \`${cmd}\`: ${dir || 'the project root'}/package.json has no script ${script}`);
      }
      continue;
    }
    if (head === 'cp') for (const a of args.slice(0, -1)) if (!a.startsWith('-')) need(a, 'file');
  }
  return out;
}

const CC_BY = { License: 'CC BY 4.0', LicenseURL: 'https://creativecommons.org/licenses/by/4.0/' };
/** A FreeCAD document's licence fields (Document.xml), and a STEP header's author, organisation and paths. */
export function licenceProblems(f, b) {
  const out = [];
  if (f.endsWith('.FCStd')) {
    const doc = zipMembers(b, /^Document\.xml$/)[0]?.[1]?.toString('utf8') ?? '';
    for (const [k, want] of Object.entries(CC_BY)) {
      const got = doc.match(new RegExp(`<Property name="${k}" type="App::PropertyString"[^>]*>\\s*<String value="([^"]*)"`))?.[1];
      if (got !== want) out.push(`${f}: ${k} is ${got === undefined ? 'missing' : `"${got}"`}, not "${want}"`);
    }
    for (const k of ['CreatedBy', 'LastModifiedBy', 'Company']) {
      const got = doc.match(new RegExp(`<Property name="${k}" type="App::PropertyString"[^>]*>\\s*<String value="([^"]*)"`))?.[1];
      if (got) out.push(`${f}: ${k} names someone ("${got}")`);
    }
  } else if (/\.(step|stp)$/i.test(f)) {
    const head = b.subarray(0, 2000).toString('latin1');
    const name = head.match(/FILE_NAME\(([\s\S]*?)\);/)?.[1] ?? '';
    const fields = [...name.matchAll(/'([^']*)'/g)].map((m) => m[1]);
    const [author = '', org = ''] = [...name.matchAll(/\(([^()]*)\)/g)].map((m) => m[1].replace(/'/g, '').trim());   // FILE_NAME's author and organisation
    for (const v of [author, org]) if (v && !/^(FreeCAD|Author|Unknown|Open CASCADE|)$/i.test(v.trim())) out.push(`${f}: its STEP header names "${v}"`);
    if (fields.some((v) => HOME_RE.test(v) || /[\\/]/.test(v) && v.length > 1 && !/^\d{4}-/.test(v))) out.push(`${f}: a path in its STEP header`);
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ the run
const contentsCache = new Map();
const contents = (f) => { if (!contentsCache.has(f)) contentsCache.set(f, contentsOf(f, read(f))); return contentsCache.get(f); };
const has = (() => { const set = new Set(files); const dirs = new Set(files.flatMap((f) => f.split('/').slice(0, -1).map((_, i, a) => `${a.slice(0, i + 1).join('/')}/`))); return (p) => set.has(p) || dirs.has(p); })();
const readText = (f) => read(f).toString('utf8');
console.log(`check-public: ${files.length} files (${how}) in ${ROOT.split(sep).slice(-1)[0]}/`);
console.log('THE PRIVACY GUARD (strict, fails closed): every tracked path a file on disk and committed, no link, every document listed, no notes, every file of a known kind, no home path or login in any file\'s bytes or the zlib streams and zip members in them, no credential shape, no file over 25 MB, the licence fields');

/** A zip of [[name, bytes]], its members deflated as FreeCAD writes them (the negatives' FreeCAD documents). */
function deflatedZip(members) {
  const locals = [], centrals = [];
  let off = 0;
  for (const [n, raw] of members) {
    const name = Buffer.from(n), head = Buffer.alloc(30), cd = Buffer.alloc(46), data = deflateRawSync(raw);
    head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(8, 8); head.writeUInt32LE(data.length, 18); head.writeUInt32LE(raw.length, 22); head.writeUInt16LE(name.length, 26);
    cd.writeUInt32LE(0x02014b50, 0); cd.writeUInt16LE(8, 10); cd.writeUInt32LE(data.length, 20); cd.writeUInt32LE(raw.length, 24); cd.writeUInt16LE(name.length, 28); cd.writeUInt32LE(off, 42);
    locals.push(head, name, data); centrals.push(cd, name);
    off += 30 + name.length + data.length;
  }
  const eo = Buffer.alloc(22);
  eo.writeUInt32LE(0x06054b50, 0); eo.writeUInt16LE(members.length, 8); eo.writeUInt16LE(members.length, 10); eo.writeUInt32LE(off, 16);
  return Buffer.concat([...locals, ...centrals, eo]);
}
const chunk = (type, data) => { const h = Buffer.alloc(8); h.writeUInt32BE(data.length, 0); h.write(type, 4, 'latin1'); return Buffer.concat([h, data, Buffer.alloc(4)]); };

part('links out: every tracked path a regular file on disk, no symbolic link, no submodule', (say) => {
  const got = others.map(([f, what]) => {
    let to = '';
    try { to = readlinkSync(join(ROOT, f)); } catch { /* not a link in the working tree */ }
    const leaves = to && posix.normalize(posix.join(posix.dirname(f), to)).startsWith('..') || to.startsWith('/');
    return `${f}: ${what}${to ? ` to ${to}${leaves ? ', out of the tree' : ''}` : ''}`;
  });
  for (const p of got) say(p);
  say(`${entries.length} tracked paths, ${files.length} regular files read by the parts below; nothing is read through a link`);
  const fake = (mode, isLink) => sortEntries([[mode, 'external.txt']], () => ({ isSymbolicLink: () => isLink, isFile: () => !isLink, isDirectory: () => false })).others.map(([f, w]) => `${f}: ${w}`);
  const st = (link, dir) => ({ isSymbolicLink: () => link, isDirectory: () => dir, isFile: () => !link && !dir });
  const ancestor = sortEntries([['100644', 'references/sources.md'], ['100644', 'README.md']], (p) => (p === 'references' ? st(true, false) : st(false, false))).others.map(([f, w]) => `${f}: ${w}`);
  const deep = sortEntries([['100644', 'web/assets/fonts/x.woff2']], (p) => (p === 'web/assets' ? st(true, false) : p === 'web' ? st(false, true) : st(false, false))).others.map(([f, w]) => `${f}: ${w}`);
  const absent = sortEntries([['100644', 'cad/publication-probe.json']], (p) => { if (p === 'cad') return st(false, true); throw new Error('ENOENT'); }).others.map(([f, w]) => `${f}: ${w}`);
  return got.length === 0
    & neg(say, 'a path in the index only, with no file on disk', absent)
    & neg(say, 'a tracked link out of the tree (git mode 120000)', fake('120000', true))
    & neg(say, 'a file tracked as regular that is a link in the working tree now', fake('100644', true))
    & neg(say, 'a submodule', fake('160000', false))
    & neg(say, 'a tracked file under a folder that is now a symbolic link (references/ linked outside)', ancestor)
    & neg(say, 'a link two levels up (web/assets/ a link, web/ a folder)', deep);
});

part('committed: in a Git checkout, the project\'s tracked files as committed (no change staged or unstaged, no index flag hiding one)', (say) => {
  const got = status === null ? [] : [...statusProblems(status), ...flagProblems(flags)];
  for (const p of got) say(p);
  say(status === null ? 'not a Git checkout: the files on disk are read as they are' : `git status of the project folder and the index's flags: ${got.length ? `${got.length} problems` : 'nothing uncommitted, nothing flagged'}`);
  const scratch = scratchFlags(), flagged = flagProblems(scratch);
  return got.length === 0
    & neg(say, 'a tracked file flagged assume-unchanged (a scratch repository)', flagged.filter((x) => /^masked\.json: .*assume-unchanged/.test(x)))
    & neg(say, 'a tracked file flagged skip-worktree (a scratch repository)', flagged.filter((x) => /^skipped\.json: .*skip-worktree/.test(x)))
    & (!flagged.some((x) => x.startsWith('plain.json')) || (say('control, an unflagged file: REFUSED'), false))
    & neg(say, 'an unstaged edit', statusProblems(' M README.md\0'))
    & neg(say, 'a staged change reverted on disk', statusProblems('MM cad/checks.json\0'))
    & neg(say, 'a staged new file', statusProblems('A  cad/probe.json\0'))
    & (statusProblems('').length === 0 || (say('control, a clean status: REFUSED'), false));
});

part('documents: every document is on the list, every listed one is tracked', (say) => {
  const got = documentProblems(files);
  for (const p of got) say(p);
  say(`${files.filter(isDocument).length} documents tracked, all on DOCUMENTS (${DOCUMENTS.size})`);
  return got.length === 0
    & neg(say, 'a brief under another name (generator/brief.md)', documentProblems([...files, 'generator/brief.md']))
    & neg(say, 'a brief by the old naming', documentProblems([...files, 'generator/PLAN.md']))
    & neg(say, 'a notes file in plain text', documentProblems([...files, 'web/notes.txt']))
    & neg(say, 'a review as a PDF', documentProblems([...files, 'drawings/review.pdf']))
    & neg(say, 'a handoff with no extension', documentProblems([...files, 'HANDOFF']))
    & neg(say, 'a listed document that is gone', documentProblems(files.filter((f) => f !== 'ACCESSORIES.md')));
});

part('moved: no reports folder, concept, experiment, old site or retired part', (say) => {
  const got = movedProblems(files);
  for (const p of got) say(p);
  return got.length === 0
    & neg(say, 'a reports folder', movedProblems(['generator/src/families/accessories/reports/run-build.json']))
    & neg(say, 'a concept', movedProblems(['concepts/kit-visual/a-wall.html']))
    & neg(say, 'the old site', movedProblems(['site/index.html']))
    & neg(say, 'a retired part', movedProblems(['cad/accessories/archive/peg.step']));
});

part('kinds: every file, and every member of a FreeCAD document, of a kind the check knows', (say) => {
  const got = [], count = new Map();
  for (const f of files) { const c = contents(f); got.push(...c.problems); count.set(c.kind, (count.get(c.kind) ?? 0) + 1); }
  for (const p of got) say(p);
  say(`${files.length} files: ${[...count].map(([k, n]) => `${n} ${k ?? 'unknown'}`).join(', ')}; ${[...files].reduce((n, f) => n + contents(f).parts.length - 1, 0)} zip members and zlib streams found inside them`);
  const K = (f, b) => contentsOf(f, b).problems;
  const home = ['', 'Users', 'workshop.person', 'x.FCStd'].join('/');
  const stored = (members, method = 0) => {               // a zip with one method for every member (Codex's: bzip2, 12)
    const locals = [], centrals = []; let off = 0;
    for (const [n, raw] of members) {
      const name = Buffer.from(n), head = Buffer.alloc(30), cd = Buffer.alloc(46);
      head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(method, 8); head.writeUInt32LE(raw.length, 18); head.writeUInt32LE(raw.length, 22); head.writeUInt16LE(name.length, 26);
      cd.writeUInt32LE(0x02014b50, 0); cd.writeUInt16LE(method, 10); cd.writeUInt32LE(raw.length, 20); cd.writeUInt32LE(raw.length, 24); cd.writeUInt16LE(name.length, 28); cd.writeUInt32LE(off, 42);
      locals.push(head, name, raw); centrals.push(cd, name); off += 30 + name.length + raw.length;
    }
    const eo = Buffer.alloc(22); eo.writeUInt32LE(0x06054b50, 0); eo.writeUInt16LE(members.length, 8); eo.writeUInt16LE(members.length, 10); eo.writeUInt32LE(off, 16);
    return Buffer.concat([...locals, ...centrals, eo]);
  };
  const gz = (t) => Buffer.concat([Buffer.from([0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 3]), deflateRawSync(Buffer.from(t)), Buffer.alloc(8)]);
  const png = (...chunks) => Buffer.concat([PNG, chunk('IHDR', Buffer.alloc(13)), ...chunks, chunk('IEND', Buffer.alloc(0))]);
  return got.length === 0
    & neg(say, 'a kind the check does not know (a zip archive)', K('drawings/x.zip', stored([['a.txt', Buffer.from('a')]])))
    & neg(say, 'a kind the check does not know (an svgz drawing)', K('drawings/x.svgz', gz('<svg/>')))
    & neg(say, 'gzip data under a text name', K('drawings/x.svg', gz(`<svg><text>${home}</text></svg>`)))
    & neg(say, 'a FreeCAD document with a bzip2 member (method 12), a home path inside', K('cad/x.FCStd', stored([['Document.xml', Buffer.from(`<a>${home}</a>`)]], 12)))
    & neg(say, 'a FreeCAD document with a gzip member, a home path inside', K('cad/x.FCStd', deflatedZip([['Document.xml', Buffer.from('<Document/>')], ['GuiDocument.xml', gz(`<File value="${home}"/>`)]])))
    & neg(say, 'a FreeCAD document with a member of another kind', K('cad/x.FCStd', deflatedZip([['Document.xml', Buffer.from('<Document/>')], ['notes.zip', Buffer.from('PK')]])))
    & neg(say, 'a woff2 font not on FONTS, in the fonts folder', K('web/assets/fonts/Other-Regular.woff2', Buffer.from('wOF2abcdefgh')))
    & neg(say, 'a file that is not what its name says (a PNG that is text)', K('drawings/x.png', Buffer.from('not a png')))
    & neg(say, 'a FreeCAD document whose thumbnail is not a PNG (a bad signature)', K('cad/x.FCStd', deflatedZip([['Document.xml', Buffer.from('<Document/>')], ['thumbnails/Thumbnail.png', Buffer.concat([Buffer.from('NOT PNG!'), chunk('IEND', Buffer.alloc(0))])]])))
    & neg(say, 'a font changed under its pinned path', K('web/assets/fonts/GeistMono.woff2', Buffer.concat([Buffer.from('wOF2'), Buffer.from(home)])))
    & neg(say, 'a home path in a zlib stream of a PDF whose dictionary nests another (the paths part finds it by brute force)', pathsIn('drawings/x.pdf', Buffer.concat([Buffer.from('%PDF-1.4\n4 0 obj\n<< /Filter /FlateDecode /DecodeParms << /Predictor 1 >> /Length 40 >>\nstream\n', 'latin1'), deflate(`% ${home}\n0 0 m 1 1 l S\n`), Buffer.from('\nendstream\nendobj\n%%EOF\n', 'latin1')])))
    & neg(say, 'a home path in a FreeCAD document\'s thumbnail (a tEXt chunk)', pathsIn('cad/x.FCStd', deflatedZip([['Document.xml', Buffer.from('<Document/>')], ['thumbnails/Thumbnail.png', png(chunk('tEXt', Buffer.from(`Source\0${home}`)))]])))
    & neg(say, 'a home path compressed in an iTXt chunk under an unknown compression flag', pathsIn('drawings/x.png', png(chunk('iTXt', Buffer.concat([Buffer.from('Source\0\x02\0\0\0', 'latin1'), deflate(home)])))))
    & neg(say, 'a home path in a PNG\'s compressed colour profile', pathsIn('drawings/x.png', png(chunk('iCCP', Buffer.concat([Buffer.from('icc\0\0'), deflate(home)])))))
    & (K('cad/x.FCStd', deflatedZip([['Document.xml', Buffer.from('<Document/>')], ['PartShape.brp', Buffer.from('DBRep_DrawableShape')], ['Edges1', Buffer.from([1, 0, 0, 0])]])).length === 0
      || (say('control, a FreeCAD document of the kinds it holds: REFUSED'), false));
});

part('paths: no real home path, no home folder or login name of this machine, in any file\'s bytes', (say) => {
  const got = [];
  let packed = 0, mb = 0;
  for (const f of files) {
    const b = read(f), c = contents(f);
    mb += b.length / 1e6;
    packed += c.parts.length - 1;
    got.push(...pathsIn(f, b, FIXTURES, c.parts));
  }
  for (const p of got) say(p);
  say(`${files.length} files, ${mb.toFixed(1)} MB, read as ASCII and UTF-16; ${packed} zip members and zlib streams inside them read; JSON strings and escapes decoded; fixtures allowed a home path: ${Object.keys(FIXTURES).join(', ')}`);
  const J = (...p) => p.join('');
  const layer = (x) => deflateSync(Buffer.concat([Buffer.alloc(4096, 0x20), x, Buffer.alloc(4096, 0x20)]));   // one layer of zlib that hides x
  const SYNTH = machineOf(['', 'home', 'workshop.person'].join('/'), 'workshop.person');   // a machine of a person, not this one
  const home = ['', 'Users', 'workshop.person', 'Documents', 'source.FCStd'].join('/'), linux = ['', 'home', 'builder', '.cache', 'x'].join('/');
  const stl = Buffer.alloc(84); stl.write(home, 0, 'latin1');
  const u16 = Buffer.concat([Buffer.alloc(16), Buffer.from(home, 'utf16le'), Buffer.alloc(16)]);
  const zip = deflatedZip([['Document.xml', Buffer.from('<Document/>')], ['GuiDocument.xml', Buffer.from(`<File value="${home}"/>`)]]);
  const png = Buffer.concat([PNG, chunk('zTXt', Buffer.concat([Buffer.from('Source\0\0'), deflate(home)])), chunk('IEND', Buffer.alloc(0))]);
  const pdf = Buffer.from(`%PDF-1.4\n1 0 obj<< /Filter /FlateDecode /Length 9 >>stream\n${deflate(home).toString('latin1')}\nendstream\nendobj\n`, 'latin1');
  const slash = J('\\', 'u002f'), escaped = `{"source":"${home.split('/').join(slash)}"}`;
  return got.length === 0
    & neg(say, 'a macOS home path in a script', pathsIn('scripts/x.py', Buffer.from(`ROOT = '${home}'`)))
    & neg(say, 'a Linux home path in a record', pathsIn('cad/x.json', Buffer.from(`{"source": "${linux}"}`)))
    & neg(say, 'a Windows home path', pathsIn('cad/y.json', Buffer.from(JSON.stringify({ at: ['C:', 'Users', 'someone', 'x'].join('\\') }))))
    & neg(say, 'an STL whose 80-byte header holds a home path', pathsIn('print/x.stl', stl))
    & neg(say, 'a home path in UTF-16LE in a binary file', pathsIn('drawings/x.bin', u16))
    & neg(say, 'a home path in UTF-16BE in a binary file', pathsIn('drawings/x.bin', Buffer.from(u16).swap16()))
    & neg(say, 'a home path in escaped JSON', pathsIn('generator/probe.json', Buffer.from(escaped)))
    & neg(say, 'a home path in a script\'s \\x escapes', pathsIn('generator/x.mjs', Buffer.from(`const p = '${home.split('/').join(J('\\', 'x2f'))}';`)))
    & neg(say, 'a home path in an SVG\'s character references', pathsIn('drawings/x.svg', Buffer.from(`<text>${home.split('/').join(J('&', '#47;'))}</text>`)))
    & neg(say, 'a home path in a member of a FreeCAD document', pathsIn('cad/x.FCStd', zip))
    & neg(say, 'a home path in a PNG\'s compressed text', pathsIn('drawings/x.png', png))
    & neg(say, 'a home path in a PDF\'s Flate stream', pathsIn('drawings/x.pdf', pdf))
    // (each layer padded, so zlib codes it: compressed bytes alone it would store as they are, the inner stream in sight)
    & neg(say, 'a home path two layers of zlib deep (the last layer read)', pathsIn('drawings/x.jpg', Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), layer(layer(Buffer.from(home)))])))
    & (pathsIn('drawings/x.jpg', Buffer.concat([Buffer.from([0xff, 0xd8, 0xff, 0xe0]), layer(layer(layer(Buffer.from(home))))])).length === 0
      || (say('control, a home path three layers deep: FOUND, though the header says a third layer is not read'), false))
    & neg(say, 'the machine\'s home folder, even in a fixture (a synthetic machine, /home/workshop.person)', pathsIn('generator/demo/names.mjs', Buffer.from(`// ${SYNTH.home}/x`), FIXTURES, undefined, SYNTH))
    & neg(say, 'the machine\'s login name in UTF-16 in a binary file', pathsIn('drawings/x.bin', Buffer.from('by workshop.person ', 'utf16le'), FIXTURES, undefined, SYNTH))
    & neg(say, 'a fixture\'s home path in a file not listed', pathsIn('generator/demo/app.ts', Buffer.from(`// ${home}`)))
    & neg(say, 'a Windows home path as a file name', pathsIn(['C:', 'Users', 'workshop.person', 'probe.bin'].join('\\'), Buffer.alloc(4)))
    & neg(say, 'a POSIX home path in folder names', pathsIn(['drawings', 'home', 'workshop.person', 'probe.bin'].join('/'), Buffer.alloc(4)))
    & neg(say, 'a home path as a folder name (a session\'s cache)', pathsIn('web/x.py', Buffer.from(`p = '/private/tmp/x/${home.split('/').slice(0, 3).join('-')}-My-Drive/fonts/'`)))
    & neg(say, 'the machine\'s home folder as a folder name (-home-workshop-person)', pathsIn('web/x.py', Buffer.from(`p = '/tmp/x${SYNTH.slug}-Projects/'`), FIXTURES, undefined, SYNTH))
    & neg(say, 'the machine\'s login with another separator', pathsIn('web/x.py', Buffer.from('# by workshop-person'), FIXTURES, undefined, SYNTH));
});

part('secrets: nothing shaped like a credential, in text or in JSON after decoding', (say) => {
  const got = files.flatMap((f) => { const w = secretsIn(f, read(f)); return w ? [`${f}: ${w}`] : []; });
  for (const p of got) say(p);
  const A = (...p) => p.join('');
  const t = (text, f = 'x.txt') => [secretsIn(f, Buffer.from(text))].filter(Boolean);
  const token = A('ghp', '_', 'a'.repeat(36));
  return got.length === 0
    & neg(say, 'an AWS key', t(A('id = ', 'AKIA', 'ABCDEFGHIJKLMNOP')))
    & neg(say, 'a GitHub token', t(token))
    & neg(say, 'a GitHub token as a file name', [secretsIn(`generator/${token}.txt`, Buffer.from('x'))].filter(Boolean))
    & neg(say, 'a GitHub token in escaped JSON', t(JSON.stringify({ token: token.replace('_', A('\\', 'u005f')) }).replace(/\\\\/g, '\\'), 'cad/x.json'))
    & neg(say, 'a private key', t(A('-----BEGIN ', 'OPENSSH PRIVATE KEY', '-----')))
    & neg(say, 'an API token assigned in code', t(A('const api', '_token = "', 'x9'.repeat(12), '"')))
    & neg(say, 'a Cloudflare token in YAML', t(A('CLOUDFLARE_API_', 'TOKEN: "', 'aB3'.repeat(14), '"')));
});

part('sizes: no tracked file over 25 MB', (say) => {
  const sizes = files.map((f) => [f, statSync(join(ROOT, f)).size]);
  const over = (list) => list.filter(([, n]) => n > 25e6).map(([f, n]) => `${f}: ${(n / 1e6).toFixed(1)} MB`);
  const got = over(sizes);
  for (const p of got) say(p);
  const total = sizes.reduce((s, [, n]) => s + n, 0);
  say(`${sizes.length} files, ${(total / 1e6).toFixed(1)} MB; largest ${[...sizes].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([f, n]) => `${f} ${(n / 1e6).toFixed(1)} MB`).join(', ')}`);
  return got.length === 0 & neg(say, 'a 26 MB file', over([...sizes, ['print/huge.stl', 26e6]]));
});

/** What a run writes (ignored: .gitignore), anywhere a path names it, after normalising; and, in the two OpenCascade
 *  notices, paths of the OpenCascade.js repository. */
const OUTPUT_DIRS = new Set(['out', 'dist', 'built', 'screenshots']);
const ELSEWHERE = { 'THIRD_PARTY_NOTICES.md': ['src/patches/', 'src/patches/libembind-overloading.patch', 'packages/replicad-opencascadejs/build-config', 'MANIFEST.md'] };
ELSEWHERE['generator/demo/notice-opencascade.md'] = ELSEWHERE['THIRD_PARTY_NOTICES.md'];
/** The licence texts the site has: committed in web/licences/, or written by the build (demo/notices.mjs's `file:`s). */
export const licenceTexts = (files, readText) => new Set([...files.filter((f) => /^web\/licences\/[\w.-]+\.txt$/.test(f)).map((f) => f.slice(4)),
  ...(files.includes('generator/demo/notices.mjs') ? [...readText('generator/demo/notices.mjs').matchAll(/file: '(licences\/[\w.-]+\.txt)'/g)].map((m) => m[1]) : [])]);
/** Every repository path a document writes in a code span (outside its command blocks and its command spans: the
 *  commands part reads those) that is not there. Normalised first, then judged: from the document's folder or the
 *  root (never above it), or from the site's root web/ (never above it); a path that leaves them all fails, and so does
 *  one that is not there after normalising; an output folder is allowed after normalising. */
export function pointerProblems(d, text, has, licences = new Set()) {
  const out = [];
  for (const m of text.replace(/^```[\s\S]*?^```/gm, '').matchAll(/`([^`\n]+)`/g)) {
    if (COMMAND.test(`${m[1]} `)) continue;
    for (const tok of m[1].split(/[\s,;()[\]|=]+/)) {
      if (!tok.includes('/') || /[:<>*{}$~@]|\.\.\./.test(tok) || /^[/-]/.test(tok) || /^[\w-]+(\.[\w-]+)+\//.test(tok) || /\/\d+(\.\d+)?$/.test(tok)) continue;
      const t = tok.replace(/^['"]|['".]+$/g, '');
      if ((ELSEWHERE[d] ?? []).includes(t)) continue;
      const inside = (base, x) => x !== '..' && !x.startsWith('../') && (!base || x === base || x.startsWith(`${base}/`));
      const at = [[posix.dirname(d) === '.' ? '' : posix.dirname(d), ''], ['', ''], ['web', 'web']].map(([from, base]) => [base, posix.normalize(posix.join(from || '.', t))])
        .filter(([base, x]) => inside(base, x)).map(([, x]) => (x === '.' ? '' : x.replace(/^\.\//, '')));
      if (!at.length) { out.push(`${d}: \`${t}\` leaves the repository`); continue; }
      if (at.some((x) => x.split('/').some((seg) => OUTPUT_DIRS.has(seg)))) continue;
      const site = posix.normalize(t);
      if (at.some((x) => has(x) || has(`${x.replace(/\/$/, '')}/`)) || siteFile(site, has, licences) || siteFile(posix.normalize(posix.join('generator', t)), has, licences)) continue;
      out.push(`${d}: \`${t}\` is not a file or folder here, after normalising (write the path from the document's folder or the root)`);
    }
  }
  return out;
}
/** Every Markdown document a tracked source file names (a comment, a message) that is not one here: from the file's
 *  folder, the root, a package's folder (the end of a document's path), or by its name among the tracked documents. */
export function mdNameProblems(f, text, mds, elsewhere = ELSEWHERE[f] ?? []) {
  const names = new Set([...mds.map((m) => posix.basename(m)), ...elsewhere]);
  return [...new Set([...text.matchAll(/(?<![\w./-])((?:\.\.?\/)*[\w./-]*?[\w-]+\.md)\b/g)].map((m) => m[1]))]
    .filter((n) => !mds.includes(posix.normalize(posix.join(posix.dirname(f), n))) && !mds.includes(posix.normalize(n)) && !(n === posix.basename(n) && names.has(n))
      && !mds.some((m) => m.endsWith(`/${posix.normalize(n)}`)))                     // (a path from a package's own folder)
    .map((n) => `${f}: names ${n}, which is not a document here`);
}

/** Words of a project's working process that a stranger would stumble on (an earlier tree carried each): never in a
 *  tracked text file, unless the file is allowed that term below, with why. */
const BANNED = [
  ['agent-model', /\b(codex|claude|chatgpt|openai|anthropic|gpt-?\d[\w.-]*)\b/i, 'an AI agent or model name'],
  ['brief', /\bbriefs?\b/i, 'a brief (working notes)'],
  ['round', /\b(?:fix )?round[ -]?\d+\b(?![.,]\d|\s*mm)/i, 'a review or design round'],
  ['phase', /\bphases?[ -]?\d+\b/i, 'a project phase'],
  ['review', /\b(?:re-)?reviews? (?:of|round)\b|\bre-review/i, 'a review round'],
  ['hand-off', /\bhand-?offs?\b/i, 'a hand-off'],
  ['orchestrator', /\borchestrators?\b/i, 'an orchestrator'],
  ['owner', /\bowner(?:'s)?\b/i, 'the owner (say: the maintainer)'],
  ['agent', /(?<![\w-])agents?\b(?!\.md)/i, 'an agent'],
];
/** Files allowed a term, and why: [file pattern, terms, why]. */
const BANNED_OK = [
  [/^(THIRD_PARTY_NOTICES\.md|web\/licences\/[\w.-]+\.txt)$/, ['owner', 'brief'], 'third-party licence texts, verbatim ("copyright owner", "a brief idea")'],
  [/^(scripts\/(accessories|rail_clamp)\.py|cad\/(accessories|rail-clamp)\/manifest\.json)$/, ['owner'], 'the owner\'s decisions as these producers record them in their models\' records (rewording them rebuilds the models)'],
  [/^AGENTS\.md$/, ['agent', 'brief'], 'the rules for people and for coding agents, and the working notes (briefs) they keep out'],
  [/^scripts\/(params|accessories_render)\.py$/, ['owner'], 'its source is pinned by the models\' and the renders\' records (rewording it rebuilds them)'],
  [/^web\/pipeline\/draw\.py$/, ['owner'], 'a variable: the part that owns an edge'],
  [/^check-public\.mjs$/, BANNED.map(([k]) => k), 'this list and its negatives'],
];
export function bannedProblems(f, text) {
  const ok = new Set(BANNED_OK.filter(([re]) => re.test(f)).flatMap(([, terms]) => terms));
  return BANNED.filter(([k, re]) => !ok.has(k) && re.test(text)).map(([k, re, what]) => `${f}: ${what}, "${text.match(re)[0]}"`);
}

part('licences: the FreeCAD documents say CC BY 4.0, no STEP header names anyone', (say) => {
  const fc = files.filter((f) => f.endsWith('.FCStd')), steps = files.filter((f) => /\.(step|stp)$/i.test(f));
  const got = [...fc, ...steps].flatMap((f) => licenceProblems(f, read(f)));
  for (const p of got) say(p);
  say(`${fc.length} FreeCAD documents, ${steps.length} STEP headers`);
  const doc = fc[0] && read(fc[0]);
  const step = steps[0] && read(steps[0]).toString('latin1');
  const swap = (b, from, to) => {           // the same document with one value changed in Document.xml (a stored zip)
    const x = zipMembers(b, /^Document\.xml$/)[0][1].toString('utf8').replace(from, to);
    const head = Buffer.alloc(30); head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(9, 26);
    const name = Buffer.from('Document.xml'), data = Buffer.from(x);
    const cd = Buffer.alloc(46); cd.writeUInt32LE(0x02014b50, 0); cd.writeUInt32LE(data.length, 20); cd.writeUInt16LE(12, 28); cd.writeUInt32LE(0, 42);
    const eo = Buffer.alloc(22); eo.writeUInt32LE(0x06054b50, 0); eo.writeUInt16LE(1, 10); eo.writeUInt32LE(30 + 12 + data.length, 16);
    head.writeUInt16LE(12, 26);
    return Buffer.concat([head, name, data, cd, name, eo]);
  };
  return got.length === 0 && fc.length > 0
    & neg(say, '"All rights reserved" in a document', doc ? licenceProblems('cad/x.FCStd', swap(doc, /(<Property name="License" type="App::PropertyString"[^>]*>\s*<String value=")[^"]*/, '$1All rights reserved')) : [])
    & neg(say, 'an author in a document', doc ? licenceProblems('cad/x.FCStd', swap(doc, /(<Property name="CreatedBy" type="App::PropertyString"[^>]*>\s*<String value=")[^"]*/, '$1Someone')) : [])
    & neg(say, 'an author in a STEP header', step ? licenceProblems('cad/x.step', Buffer.from(step.replace(/FILE_NAME\('([^']*)','([^']*)',\('[^']*'\)/, "FILE_NAME('$1','$2',('Someone Somebody')"))) : [])
    & neg(say, 'a path in a STEP header', step ? licenceProblems('cad/x.step', Buffer.from(step.replace(/FILE_NAME\('[^']*'/, `FILE_NAME('${['', 'Users', 'someone', 'x.step'].join('/')}'`))) : []);
});

const privacy = ok;
console.log(`the privacy guard: ${privacy ? 'OK' : 'FAIL'}`);
ok = true;
console.log('THE DOCUMENT QUALITY (best effort: it finds mistakes in the docs, it guards nothing private): the Markdown links, the paths in code spans, the commands, the wording');
const parser = await markdownIt();
const licences = licenceTexts(files, readText);
part('links: every relative link of a Markdown document, as CommonMark reads it, leads to a file here', (say) => {
  if (parser.why) { say(parser.why); return false; }
  const pages = files.filter((f) => /\.md$/i.test(f));
  const got = pages.flatMap((f) => linkProblems(f, readText(f), has, readText, parser.md));
  for (const p of got) say(p);
  say(`${pages.length} Markdown documents, parsed by markdown-it (CommonMark); the HTML pages are web/links.mjs's`);
  const fake = (f, text) => linkProblems(f, text, has, readText, parser.md);
  return got.length === 0
    & neg(say, 'a link to a moved brief', fake('generator/README.md', 'See [the plan](PLAN.md).'))
    & neg(say, 'a link to the old site', fake('references/sources.md', 'See the [list](../site/index.html#shopping).'))
    & neg(say, 'a heading that is not there', fake('README.md', 'See [it](generator/README.md#no-such-heading).'))
    & neg(say, 'an image that is not there', fake('ACCESSORIES.md', '![x](drawings/no-such.png)'))
    & neg(say, 'a link into the parent folder', fake('README.md', 'See [the rules](../AGENTS.md).'))
    & neg(say, 'a reference-style link out of the tree', fake('generator/probe.md', '[x][outside]\n\n[outside]: ../../outside.txt\n'))
    & neg(say, 'a reference definition to a file that is not there', fake('README.md', 'See [the plan][p].\n\n[p]: generator/PLAN.md "the plan"\n'))
    & neg(say, 'a reference definition with its destination on the next line', fake('README.md', '[outside][p]\n\n[p]:\n  ../outside.dat "title"\n'))
    & neg(say, 'an inline link whose destination is on the next line', fake('README.md', 'See [the rules](\n../AGENTS.md).\n'))
    & neg(say, 'a link whose text runs over two lines', fake('README.md', 'See [the\nrules](../AGENTS.md).\n'))
    & neg(say, 'a link with a single-quoted title, out of the tree', fake('README.md', "See [the rules](../AGENTS.md 'the rules')."))
    & neg(say, 'raw HTML with a single-quoted href', fake('README.md', "See <a href='../outside.txt'>it</a>."))
    & neg(say, 'a raw HTML image', fake('ACCESSORIES.md', '<img src="drawings/hook-j.png" width="300">'))
    & neg(say, 'a reference definition with an angle-bracket destination, out of the tree', fake('README.md', '[x]\n\n[x]: <../out side.txt>\n'))
    & (linkProblems('README.md', 'See [the part](probe.md#a-setext-heading).', (q) => q === 'probe.md' || has(q), (q) => (q === 'probe.md' ? 'A Setext heading\n================\n' : readText(q)), parser.md).length === 0
      || (say('control, a link to a Setext heading: REFUSED'), false))
    & (fake('README.md', 'See [the rules](AGENTS.md#rules-for-this-repository "t"), [x][r], ![m](drawings/drilling-howto.pdf), <https://example.org/>.\n\n[r]: CONTRIBUTING.md\n').length === 0
      || (say('control, real links (a title, a reference, an image, an autolink): REFUSED'), false));
});

part('pointers: every path a document writes in code and every document a source names is here', (say) => {
  const mds = files.filter((f) => f.endsWith('.md'));
  const sources = files.filter((f) => !isDocument(f) && !/\.(json|svg|png|jpe?g|stl|step|FCStd|woff2|ico|wasm)$/i.test(f) && f !== 'check-public.mjs' && isText(read(f)));
  const got = [...mds.flatMap((d) => [...pointerProblems(d, readText(d), has, licences), ...mdNameProblems(d, readText(d), mds)]), ...sources.flatMap((f) => mdNameProblems(f, readText(f), mds))];
  for (const p of got) say(p);
  say(`${mds.length} documents' code spans and ${sources.length} source files read; outputs allowed: the ${[...OUTPUT_DIRS].join(', ')} folders; ${licences.size} licence texts`);
  return got.length === 0
    & neg(say, 'a document naming a script that is not there', pointerProblems('generator/README.md', 'See `parity/nope.py` for it.', has))
    & neg(say, 'a document naming a folder that is not there', pointerProblems('README.md', 'In `cad/accessories/retired/` they remain.', has))
    & neg(say, 'a source comment naming a Markdown document that is not there', mdNameProblems('generator/src/x.ts', '// see RESULTS.md section 3', mds))
    & neg(say, 'a document\'s prose naming a Markdown document that is not there', mdNameProblems('generator/README.md', 'as-is it fails its one known gate (RESULTS.md section 3)', mds))
    & neg(say, 'a source naming another folder\'s missing document', mdNameProblems('generator/src/lib/x.ts', '// (experiments/replicad-wall-clamp/RESULTS.md)', mds))
    & neg(say, 'a path into the parent folder', pointerProblems('README.md', 'The rules: `../AGENTS.md`.', has, licences))
    & neg(say, 'an output prefix climbing out to a missing file', pointerProblems('README.md', 'See `out/../cad/missing.step`.', has, licences))
    & neg(say, 'a licence text the site does not have', pointerProblems('THIRD_PARTY_NOTICES.md', 'In `licences/nonexistent.txt`.', has, licences))
    & (pointerProblems('generator/README.md', 'It writes `out/records/` and `../dist/`; see `demo/serve.mjs`, `licences/three.txt` and `../scripts/records.py`.', has, licences).length === 0 || (say('control, outputs, a licence text and real paths: REFUSED'), false));
});

part('commands: every command the docs give resolves from where they say to run it', (say) => {
  const docs = Object.keys(DOC_BASE).filter((f) => files.includes(f));
  // only what the files part validated (a regular file, every folder on its way a real one): nothing through a link
  const exists = (p) => p === '' || has(p.replace(/\/$/, '')) || has(`${p.replace(/\/$/, '')}/`);
  const scriptsOf = (d) => { const pj = d ? `${d}/package.json` : 'package.json'; try { return files.includes(pj) ? JSON.parse(readText(pj)).scripts ?? {} : null; } catch { return null; } };
  const cmds = docs.flatMap((f) => docCommands(f, readText(f)));
  const got = cmds.flatMap((c) => commandProblems(c, exists, scriptsOf));
  for (const p of got) say(p);
  say(`${cmds.length} commands in ${docs.join(', ')}`);
  const fake = (f, cmd, base) => commandProblems({ cmd, base, where: f }, exists, scriptsOf);
  return got.length === 0
    & neg(say, 'a generator command documented from generator/ with the root\'s path', fake('generator/README.md', 'sh generator/site-check.sh dist', 'generator'))
    & neg(say, 'an npm script that does not exist', fake('README.md', 'npm --prefix generator run build:nope', ''))
    & neg(say, 'npm run without --prefix, a script that does not exist', fake('generator/README.md', 'npm run build:nope', 'generator'))
    & neg(say, 'npm --prefix=<folder> run, a script that does not exist', fake('README.md', 'npm --prefix=generator run build:nope', ''))
    & neg(say, 'npm test where the package has no test script', fake('generator/README.md', 'npm test', 'generator'))
    & neg(say, 'a missing --import', fake('generator/README.md', 'node --import ./nope.mjs demo/serve.mjs', 'generator'))
    & neg(say, 'a FreeCAD script that is not there', fake('README.md', '$FC scripts/nope.py', ''))
    & neg(say, 'a file to copy that is not there', fake('CONTRIBUTING.md', 'cp generator/package.json generator/nope.json ~/x/', ''));
});

part('wording: no agent or model name, brief, round, phase, review round, hand-off, orchestrator, owner or agent', (say) => {
  const texts = files.filter((f) => isText(read(f)));
  const got = texts.flatMap((f) => bannedProblems(f, readText(f)));
  for (const p of got) say(p);
  say(`${texts.length} text files; allowed: ${BANNED_OK.map(([re, terms, why]) => `${re.source} (${terms.join(', ')}: ${why})`).join('; ')}`);
  const W = (...p) => p.join('');
  return got.length === 0
    & neg(say, 'an agent named in a comment', bannedProblems('generator/src/x.ts', W('// ', 'Cod', 'ex\'s case: a strip trimmed')))
    & neg(say, 'a review round in a label', bannedProblems('scripts/x.py', W("label = 'fix ", "round 2: the cap'")))
    & neg(say, 'the brief in a document', bannedProblems('README.md', W('Rules from the ', 'brief.')))
    & neg(say, 'a phase in a document', bannedProblems('generator/README.md', W('Since ', 'phase 3 the page ...')))
    & neg(say, 'the owner in a script', bannedProblems('scripts/x.py', W('# the ', 'owner chose it')))
    & neg(say, 'the owner in a producer\'s manifest is allowed, Codex is not', bannedProblems('cad/accessories/manifest.json', W('"x": "owner; ', 'Cla', 'ude\'s"')))
    & (bannedProblems('generator/README.md', 'top round 0.6 mm, a round 2 mm wide, User-agent: *, see AGENTS.md').length === 0
      || (say('control, real words (a round 0.6, User-agent, AGENTS.md): REFUSED'), false));
});

const quality = ok;
console.log(`the document quality: ${quality ? 'OK' : 'FAIL'}`);
console.log(`check-public: ${privacy && quality ? 'OK' : 'FAIL'} (the privacy guard ${privacy ? 'OK' : 'FAIL'}, the document quality ${quality ? 'OK' : 'FAIL'}; ${((performance.now() - T0) / 1000).toFixed(1)} s)`);
process.exit(privacy && quality ? 0 : 1);

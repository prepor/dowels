// What the built site ships from others: each component with its licence, its copyright lines, its source and its
// COMPLETE licence texts, and the check that this list is what the site really holds. One list, three uses:
//   - the build (demo/serve.mjs) fills the licences page (/licences/: web/licences/index.html's <!--notices-->) from it,
//     writes each licence text the packages carry beside it (/licences/*.txt; the texts no package carries are
//     committed there: web/licences/*.txt), and refuses to finish when the list and the built site disagree;
//   - the repository's THIRD_PARTY_NOTICES.md is written from it (`--write`) and checked against it (`--check`), with
//     what the repository uses beside the site (the Wood096 textures of the renders);
//   - demo/sitecheck.mjs runs noticeProblems on a built folder, with negatives.
// The check reads what ships, not package.json: each component has marks, pieces of its own code or strings that
// survive bundling and linking, in the bundles (generator/app.js, worker.js) and in the OpenCascade wasm (its strings:
// Emscripten's runtime and system libraries are linked into it). Every file a component's mark is found in must be one
// it is listed in, and the other way round; every licence or copyright comment left in a bundle must belong to a
// listed component; with the bundler's metafile (the build), every package the bundler read must be listed; the wasm
// and its loader must be the ones the OpenCascade notice names (its SHA-256); every font file must be listed; the
// licences page must carry every licence text whole, the Open CASCADE exception's notice and the source archives.
//   node --import ./deps.mjs demo/notices.mjs --write | --check
//   node --import ./deps.mjs demo/notices.mjs --library-changed "<what your build changes>"   (the notice's replacement steps)
// The OpenCascade section is demo/notice-opencascade.md (its revisions, the upstream changes, the corresponding source
// and how to rebuild or replace the library), from the source work of 2026-11-28; {{lgpl}} and {{own}} are its links.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { DEPS } from '../deps.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const NM = join(DEPS, 'node_modules');
const pkg = (name) => JSON.parse(readFileSync(join(NM, name, 'package.json'), 'utf8'));
const pkgFile = (name, rel) => readFileSync(join(NM, name, rel), 'utf8');
export const BUNDLES = ['generator/app.js', 'generator/worker.js'];
export const WASM = 'generator/replicad_single.wasm';
const SCANNED = [...BUNDLES, WASM];
/** Where the corresponding source of the OpenCascade build is offered (a release of the project's repository). */
export const OCCT_SOURCES = 'https://github.com/prepor/dowels/releases/tag/third-party-sources';
/** The Open CASCADE exception's condition: this notice, prominent, wherever the site documents what it uses. */
export const OCCT_NOTICE = 'This site makes use of, and is based on, facilities provided by the Open CASCADE Technology software.';
export const OCCT_MD = () => readFileSync(join(HERE, 'notice-opencascade.md'), 'utf8');

/** Each component's marks: what of it survives in each file it ships in (regular expressions over the file's bytes). */
export const MARKS = {
  occt: { 'generator/worker.js': /replicad_single\.wasm/, [WASM]: /Open CASCADE 8\.0/ },
  emscripten: { 'generator/worker.js': /emscripten::val/, [WASM]: /\/emsdk\/emscripten\/system\/lib\// },
  mimalloc: { [WASM]: /mimalloc: / },
  musl: { [WASM]: /Not a tty/ },
  llvm: { [WASM]: /\/emsdk\/emscripten\/system\/lib\/libcxxabi\// },
  replicad: { 'generator/app.js': /\bvar makeCylinder = /, 'generator/worker.js': /\bvar makeCylinder = / },
  flatbush: { 'generator/app.js': /\bFlatbush = class\b/, 'generator/worker.js': /\bFlatbush = class\b/ },
  flatqueue: { 'generator/app.js': /\bFlatQueue = class\b/, 'generator/worker.js': /\bFlatQueue = class\b/ },
  opentype: { 'generator/app.js': /\[opentype\.js\]/, 'generator/worker.js': /\[opentype\.js\]/ },
  'tiny-inflate': { 'generator/app.js': /\bTINF_DATA_ERROR\b/, 'generator/worker.js': /\bTINF_DATA_ERROR\b/ },
  variation: { 'generator/app.js': /\bVariationProcessor = class\b/, 'generator/worker.js': /\bVariationProcessor = class\b/ },
  three: { 'generator/app.js': /Three\.js Authors/ },
};

/** A licence's notice as vendored code carries it, from opentype.js's own source map (its sources, whole). */
function vendored(file) {
  const map = JSON.parse(pkgFile('opentype.js', 'dist/opentype.min.mjs.map'));
  const i = map.sources.indexOf(file);
  if (i < 0) throw new Error(`opentype.js's source map has no ${file}`);
  return map.sourcesContent[i];
}

/** The components, in the order the page shows them. texts: [{ file in the built site, title, text() }]: a text with
 *  text() is written there by the build from the package; one without it is committed (web/licences/, the fonts'). */
export function components() {
  const occt = pkg('replicad-opencascadejs');
  const tinyInflate = vendored('../src/tiny-inflate@1.0.3.esm.mjs').match(/^\/\*\n([\s\S]*?)\n\*\//)[1].trim();
  const variation = vendored('../src/variationprocessor.mjs').match(/\/\*\*\n( \* Part of the code[\s\S]*?)\n \*\//)[1]
    .split('\n').map((l) => l.replace(/^ \* ?/, '')).join(' ');
  const mitBody = tinyInflate.slice(tinyInflate.indexOf('Permission is hereby granted'));
  const inBundles = 'In generator/app.js and generator/worker.js';
  const inWasm = 'Linked into the OpenCascade file, generator/replicad_single.wasm, by its upstream build with Emscripten 5.0.1';
  const list = [
    { id: 'occt', name: 'Open CASCADE Technology', version: `8.0.1, as built in replicad-opencascadejs ${occt.version}`, pkg: 'replicad-opencascadejs',
      ships: [WASM, 'generator/worker.js'], notice: true,
      what: 'The geometry kernel that builds each part the page offers, in the browser: generator/replicad_single.wasm and its loader, bundled into generator/worker.js.',
      licence: 'GNU LGPL 2.1 with the Open CASCADE exception 1.0 (OCCT); LGPL-2.1-only as packaged (replicad-opencascadejs)',
      copyright: ['Copyright © OPEN CASCADE SAS'], source: [['corresponding source', OCCT_SOURCES]],
      texts: [{ file: 'licences/lgpl-2.1.txt', title: 'GNU Lesser General Public License 2.1 (replicad-opencascadejs\'s LICENSE)', text: () => pkgFile('replicad-opencascadejs', 'LICENSE') },
        { file: 'licences/occt-lgpl-exception.txt', title: 'Open CASCADE exception 1.0 (OCCT_LGPL_EXCEPTION.txt at V8_0_1)' }] },
    { id: 'emscripten', name: 'Emscripten runtime', version: '5.0.1', ships: [WASM, 'generator/worker.js'],
      what: `The runtime the OpenCascade file is compiled with, in the wasm and its loader (whose embind part its upstream build patches, as the OpenCascade notice says). ${inWasm}.`,
      licence: 'MIT or University of Illinois/NCSA Open Source License', copyright: ['Copyright (c) 2010-2014 Emscripten authors, see AUTHORS file'],
      source: [['source', 'https://github.com/emscripten-core/emscripten/tree/5.0.1']],
      texts: [{ file: 'licences/emscripten.txt', title: 'Emscripten\'s LICENSE at 5.0.1' }] },
    { id: 'mimalloc', name: 'mimalloc', version: 'as Emscripten 5.0.1 carries it', ships: [WASM],
      what: `A memory allocator. ${inWasm}.`, licence: 'MIT', copyright: ['Copyright (c) 2018-2021 Microsoft Corporation, Daan Leijen'],
      source: [['source', 'https://github.com/emscripten-core/emscripten/tree/5.0.1/system/lib/mimalloc']],
      texts: [{ file: 'licences/mimalloc.txt', title: 'mimalloc\'s LICENSE' }] },
    { id: 'musl', name: 'musl libc', version: 'as Emscripten 5.0.1 carries it', ships: [WASM],
      what: `The C library. ${inWasm}.`, licence: 'MIT', copyright: ['Copyright © 2005-2020 Rich Felker, et al.'],
      source: [['source', 'https://github.com/emscripten-core/emscripten/tree/5.0.1/system/lib/libc/musl']],
      texts: [{ file: 'licences/musl.txt', title: 'musl\'s COPYRIGHT' }] },
    { id: 'llvm', name: 'LLVM libc++, libc++abi and compiler-rt', version: 'as Emscripten 5.0.1 carries them', ships: [WASM],
      what: `The C++ standard library, its ABI support and the compiler's runtime. ${inWasm}.`,
      licence: 'Apache License 2.0 with LLVM Exceptions', copyright: ['Copyright the LLVM project contributors (see each LICENSE.TXT)'],
      source: [['source', 'https://github.com/emscripten-core/emscripten/tree/5.0.1/system/lib']],
      texts: [{ file: 'licences/libcxx.txt', title: 'libc++\'s LICENSE.TXT' }, { file: 'licences/libcxxabi.txt', title: 'libc++abi\'s LICENSE.TXT' },
        { file: 'licences/compiler-rt.txt', title: 'compiler-rt\'s LICENSE.TXT' }] },
    { id: 'replicad', name: 'replicad', pkg: 'replicad', version: pkg('replicad').version, ships: BUNDLES,
      what: `The modelling library the parts are written in. ${inBundles}.`, licence: 'MIT', copyright: ['Copyright 2023 QuaroTech Sàrl'],
      source: [['homepage', 'https://replicad.xyz'], ['source', 'https://github.com/sgenoud/replicad']],
      texts: [{ file: 'licences/replicad.txt', title: 'replicad\'s LICENSE', text: () => pkgFile('replicad', 'LICENSE') }] },
    { id: 'flatbush', name: 'flatbush', pkg: 'flatbush', via: 'replicad', version: `inside replicad ${pkg('replicad').version} (${pkg('flatbush').version} installed beside it)`,
      ships: BUNDLES, what: `A spatial index, inside replicad's own build. ${inBundles}.`, licence: 'ISC',
      copyright: ['Copyright (c) 2022, Vladimir Agafonkin'], source: [['source', 'https://github.com/mourner/flatbush']],
      texts: [{ file: 'licences/flatbush.txt', title: 'flatbush\'s LICENSE', text: () => pkgFile('flatbush', 'LICENSE') }] },
    { id: 'flatqueue', name: 'flatqueue', pkg: 'flatqueue', via: 'replicad', version: `inside replicad ${pkg('replicad').version} (${pkg('flatqueue').version} installed beside it)`,
      ships: BUNDLES, what: `A priority queue, inside replicad's own build. ${inBundles}.`, licence: 'ISC',
      copyright: ['Copyright (c) 2025, Volodymyr Agafonkin'], source: [['source', 'https://github.com/mourner/flatqueue']],
      texts: [{ file: 'licences/flatqueue.txt', title: 'flatqueue\'s LICENSE', text: () => pkgFile('flatqueue', 'LICENSE') }] },
    { id: 'opentype', name: 'opentype.js', pkg: 'opentype.js', via: 'replicad', version: `inside replicad ${pkg('replicad').version} (${pkg('opentype.js').version} installed beside it)`,
      ships: BUNDLES, what: `A font reader, inside replicad's own build. ${inBundles}.`, licence: 'MIT',
      copyright: ['Copyright (c) 2020 Frederik De Bleser'], source: [['source', 'https://github.com/opentypejs/opentype.js']],
      texts: [{ file: 'licences/opentype.js.txt', title: 'opentype.js\'s LICENSE', text: () => pkgFile('opentype.js', 'LICENSE') }] },
    { id: 'tiny-inflate', name: 'tiny-inflate', via: 'opentype.js', version: '1.0.3, inside opentype.js', ships: BUNDLES,
      what: `A decompressor, inside opentype.js. ${inBundles}.`, licence: 'MIT', copyright: ['Copyright (c) 2015-present Devon Govett'],
      source: [['source', 'https://github.com/foliojs/tiny-inflate']],
      texts: [{ file: 'licences/tiny-inflate.txt', title: 'the notice tiny-inflate carries in opentype.js', text: () => tinyInflate }] },
    { id: 'variation', name: 'fontkit\'s glyph variation processor', via: 'opentype.js', version: 'part of opentype.js\'s VariationProcessor', ships: BUNDLES,
      what: `Code in opentype.js based on fontkit. ${inBundles}.`, licence: 'MIT', copyright: ['Copyright (c) 2014 Devon Govett'],
      source: [['source', 'https://github.com/foliojs/fontkit/blob/a5fe0a1834241dbc6eb02beea3b7414c118c5ac9/src/glyph/GlyphVariationProcessor.js']],
      detail: [`The notice as opentype.js carries it: "${variation}" The text below is the MIT licence with that copyright line.`],
      texts: [{ file: 'licences/fontkit-variation.txt', title: 'MIT licence', text: () => `MIT License\n\nCopyright (c) 2014 Devon Govett\n\n${mitBody}` }] },
    { id: 'three', name: 'three.js', pkg: 'three', version: pkg('three').version, ships: ['generator/app.js'], legal: /Three\.js Authors/,
      what: 'The preview\'s 3D drawing, with its orbit controls and wide lines. In generator/app.js.', licence: 'MIT',
      copyright: ['Copyright © 2010-2026 three.js authors'], source: [['source', 'https://github.com/mrdoob/three.js']],
      texts: [{ file: 'licences/three.txt', title: 'three.js\'s LICENSE', text: () => pkgFile('three', 'LICENSE') }] },
    { id: 'instrument-serif', name: 'Instrument Serif', version: 'regular and italic', font: true,
      ships: ['assets/fonts/InstrumentSerif-Regular.woff2', 'assets/fonts/InstrumentSerif-Italic.woff2'],
      what: 'The headings\' typeface. Its licence ships beside it.', licence: 'SIL Open Font License 1.1',
      copyright: ['Copyright 2022 The Instrument Serif Project Authors'], source: [['source', 'https://github.com/Instrument/instrument-serif']],
      texts: [{ file: 'assets/fonts/InstrumentSerif-OFL.txt', title: 'its OFL.txt' }] },
    { id: 'geist-mono', name: 'Geist Mono', version: 'variable', font: true, ships: ['assets/fonts/GeistMono.woff2'],
      what: 'The text typeface. Its licence ships beside it.', licence: 'SIL Open Font License 1.1',
      copyright: ['Copyright 2024 The Geist Project Authors'], source: [['source', 'https://github.com/vercel/geist-font']],
      texts: [{ file: 'assets/fonts/GeistMono-OFL.txt', title: 'its OFL.txt' }] },
  ];
  for (const c of list) c.marks = MARKS[c.id] ?? {};
  return list;
}

/** Every outside address the notices link (navigation only): the components' sources and the OpenCascade notice's. */
export function noticeLinks(list = components()) {
  const md = [...OCCT_MD().matchAll(/\]\((https:[^)\s]+)\)|(?:^|[\s(])(https:\/\/[^\s<)`*]+[^\s<).,`*])/gm)].map((m) => m[1] ?? m[2]);
  return [...new Set([...list.flatMap((c) => c.source.map(([, u]) => u)), ...md])];
}

/** A licence text as the built site holds it (or, before the site is written, as the package or the commit has it). */
const textOf = (t, read) => (t.text ? t.text() : read(t.file)?.toString('utf8') ?? '');

/** Comments in a bundle that carry a licence or a copyright (@license, @preserve, /*!, "Copyright", SPDX). */
function legalComments(js) {
  const out = [];
  for (const m of js.matchAll(/\/\*[\s\S]*?\*\/|(?:^[ \t]*\/\/.*\n?)+/gm)) {
    if (/@license|@preserve|^\/\*!|copyright|\(c\)\s*\d|SPDX-License-Identifier/i.test(m[0])) out.push(m[0]);
  }
  return out;
}
const sha = (b) => createHash('sha256').update(b).digest('hex');

/** Every disagreement between the list and a built site. site: { read(rel) -> Buffer | null, files: [rel] };
 *  packages: the packages the bundler read (its metafile), when known; list: the components (default: components()). */
export function noticeProblems(site, { packages = null, list = components(), notice = OCCT_MD() } = {}) {
  const out = [];
  for (const f of SCANNED) {
    const bytes = site.read(f);
    if (!bytes) { out.push(`${f}: not in the built site`); continue; }
    const text = bytes.toString('latin1');
    for (const c of list) {
      const claims = c.ships.includes(f), mark = c.marks[f];
      if (claims && !(mark && mark.test(text))) out.push(`${c.name}: listed as shipped in ${f}, but it is not found there`);
    }
    // what is in the file and no listed component claims (a component taken out of the list is still found)
    for (const [id, marks] of Object.entries(MARKS)) {
      if (marks[f]?.test(text) && !list.some((c) => c.id === id && c.ships.includes(f))) out.push(`${f}: holds ${id}, and no notice lists it there`);
    }
    if (f !== WASM) for (const comment of legalComments(text)) {
      if (!list.some((c) => c.legal?.test(comment))) out.push(`${f}: a licence comment no notice accounts for: ${comment.trim().slice(0, 120).replace(/\s+/g, ' ')}`);
    }
  }
  if (packages) {
    for (const p of packages) if (!list.some((c) => c.pkg === p && !c.via)) out.push(`the bundles read the package ${p}, and no notice lists it`);
    for (const c of list) if (c.pkg && !c.via && !packages.includes(c.pkg)) out.push(`${c.name}: listed, but the bundles did not read ${c.pkg}`);
  }
  // the OpenCascade files are the ones its notice names
  const wasm = site.read(WASM);
  const wantWasm = notice.match(/replicad_single\.wasm`: the compiled library\. ([\d,]+) bytes, SHA-256\s+`([0-9a-f]{64})`/);
  const wantLoader = notice.match(/`replicad_single\.js` \(SHA-256\s+`([0-9a-f]{64})`\)/);
  if (!wantWasm || !wantLoader) out.push('the OpenCascade notice does not name the wasm\'s and the loader\'s SHA-256');
  else {
    if (wasm && (sha(wasm) !== wantWasm[2] || wasm.length !== Number(wantWasm[1].replace(/,/g, ''))))
      out.push(`${WASM}: sha256 ${sha(wasm).slice(0, 12)} (${wasm.length} bytes), not the file the OpenCascade notice names (${wantWasm[2].slice(0, 12)})`);
    const loader = join(NM, 'replicad-opencascadejs', 'dist', 'replicad_single.js');
    if (existsSync(loader) && sha(readFileSync(loader)) !== wantLoader[1]) out.push(`the loader bundled into generator/worker.js (the package's replicad_single.js) is not the one the OpenCascade notice names`);
  }
  // what the notice may claim: what was checked here, apart from what is reconstructed
  // from upstream's build files with no rebuild; never the provenance as plain fact
  const flat = notice.replace(/\s+/g, ' ');
  for (const [re, why] of [[/\*\*Checked here:\*\* the two files are byte for byte the npm package's|\*\*Changed here:\*\* the two files are not the npm package's/, 'what was checked here (or changed)'],
    [/\*\*Reconstructed from upstream's build files, not checked by a rebuild:\*\*/, 'what is reconstructed from upstream\'s build files'],
    [/No one has rebuilt the wasm here to compare it byte for byte/, 'that no byte-for-byte rebuild was done']]) {
    if (!re.test(flat)) out.push(`the OpenCascade notice does not say ${why}`);
  }
  for (const [re, why] of [[/each at one exact revision/, 'the layers\' revisions as plain fact'], [/The compiler is Emscripten/, 'the compiler as plain fact']]) {
    if (re.test(flat)) out.push(`the OpenCascade notice states ${why}, though no rebuild checked it`);
  }
  if (!notice.replace(/\s+/g, ' ').includes(OCCT_NOTICE)) out.push(`the OpenCascade notice does not say "${OCCT_NOTICE}"`);
  const fonts = site.files.filter((f) => /^assets\/fonts\/.*\.(woff2?|ttf|otf)$/.test(f));
  for (const f of fonts) if (!list.some((c) => c.ships.includes(f))) out.push(`${f}: a font no notice lists`);
  for (const c of list) {
    for (const f of c.ships) if (!site.read(f)) out.push(`${c.name}: ${f} is listed and not in the built site`);
    for (const t of c.texts) {
      const got = site.read(t.file);
      if (!got) out.push(`${c.name}: its licence text ${t.file} is not in the built site`);
      else if (t.text && got.toString('utf8') !== t.text()) out.push(`${c.name}: ${t.file} is not the package's licence text`);
    }
  }
  const page = site.read('licences/index.html')?.toString('utf8');
  if (!page) out.push('licences/index.html: the licences page is not in the built site');
  else {
    for (const c of list) {
      if (!page.includes(`id="n-${c.id}"`)) { out.push(`the licences page does not list ${c.name}`); continue; }
      for (const t of c.texts) if (!page.includes(escape(textOf(t, site.read)).trim())) out.push(`the licences page does not carry ${c.name}'s licence text ${t.file} whole`);
    }
    if (!page.includes(escape(OCCT_NOTICE))) out.push('the licences page does not carry the Open CASCADE exception\'s notice');
    for (const m of notice.matchAll(/`([\w.-]+\.tar\.gz)`[^|]*\| `([0-9a-f]{64})`/g)) if (!page.includes(m[1]) || !page.includes(m[2])) out.push(`the licences page does not name the source archive ${m[1]} with its SHA-256`);
  }
  return out;
}


/** The notice for a changed library (the replacement steps of its "Rebuild it, or use your own"): the shipped loader's
 *  and wasm's sizes and SHA-256 from the dependency folder, and in every place that said the files are the package's,
 *  that they are a changed build and how. Idempotent: run it again after another change. */
export function libraryChanged(md, what) {
  if (!what || !what.trim()) throw new Error('--library-changed needs one sentence on what the build changes');
  const dist = join(NM, 'replicad-opencascadejs', 'dist');
  const wasm = readFileSync(join(dist, 'replicad_single.wasm')), loader = readFileSync(join(dist, 'replicad_single.js'));
  const text = what.trim().replace(/\.?$/, '.');
  const steps = [
    [/(`generator\/replicad_single\.wasm`: the compiled library\. )[\d,]+ bytes, SHA-256\s+`[0-9a-f]{64}`/, `$1${wasm.length.toLocaleString('en-US')} bytes, SHA-256\n  \`${sha(wasm)}\``],
    [/(`replicad_single\.js` \(SHA-256\s+)`[0-9a-f]{64}`/, `$1\`${sha(loader)}\``],
    [/Their bytes\s+are exactly as published there\.|They are a changed build, not the package's as published: [^\n]*(?:\n[^\n-][^\n]*)*?(?=\n\n)/, `They are a changed build, not the package's as published: ${text}`],
    [/This site makes no changes of its own\. It ships the published files as they are\.|This site ships a changed build of the library: [^\n]*(?:\n[^\n]+)*?(?=\n\n)/, `This site ships a changed build of the library: ${text} The changes listed below are upstream's, before that.`],
    [/- \*\*Checked here:\*\*[\s\S]*?(?=\n- \*\*Reconstructed)|- \*\*Changed here:\*\*[\s\S]*?(?=\n- \*\*Reconstructed)/,
      `- **Changed here:** the two files are not the npm package's: ${text} Their sizes and SHA-256 are above. The package\n  they replace matches its entry in this site's lock file, and the three source archives below have the SHA-256\n  listed.`],
  ];
  for (const [re, to] of steps) {
    if (!re.test(md)) throw new Error(`the OpenCascade notice has no place for: ${re.source.slice(0, 60)}`);
    md = md.replace(re, to);
  }
  return md;
}

export const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const link = ([label, url]) => `${escape(label)}: <a href="${escape(url)}">${escape(url.replace(/^https:\/\//, ''))}</a>`;

/** The subset of Markdown the OpenCascade notice uses, as HTML: headings (### and deeper), paragraphs, lists (also
 *  ordered and nested, with code in them), tables, quotes, fenced code, `code`, **bold**, [links](url), {{tokens}}. */
export function mdToHtml(md, tokens, depth = 0) {
  const inline = (s) => escape(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2">$1</a>').replace(/\{\{(\w+)\}\}/g, (_, k) => tokens[k] ?? '')
    .replace(/(^|[\s(>])(https:\/\/[^\s<)]+[^\s<).,])/g, '$1<a href="$2">$2</a>');
  const lines = md.replace(/\s+$/, '').split('\n');
  const out = [];
  const isList = (l) => /^(?:[-*]|\d+\.) /.test(l);
  for (let i = 0; i < lines.length;) {
    const l = lines[i];
    if (!l.trim()) { i++; continue; }
    let m;
    if ((m = l.match(/^(#{2,6}) (.*)$/))) { const n = Math.min(6, m[1].length + depth); out.push(`<h${n}>${inline(m[2])}</h${n}>`); i++; continue; }
    if (l.startsWith('```')) {
      const body = [];
      for (i++; i < lines.length && !lines[i].startsWith('```'); i++) body.push(lines[i]);
      i++;
      out.push(`<pre><code>${escape(body.join('\n'))}</code></pre>`);
      continue;
    }
    if (l.startsWith('|')) {
      const rows = [];
      for (; i < lines.length && lines[i].startsWith('|'); i++) rows.push(lines[i].slice(1, lines[i].trimEnd().length - 1).split(' | ').map((x) => x.trim()));
      const [head, , ...body] = rows;
      out.push(`<table><thead><tr>${head.map((x) => `<th>${inline(x)}</th>`).join('')}</tr></thead><tbody>${body.map((r) => `<tr>${r.map((x) => `<td>${inline(x)}</td>`).join('')}</tr>`).join('')}</tbody></table>`);
      continue;
    }
    if (l.startsWith('>')) {
      const body = [];
      for (; i < lines.length && lines[i].startsWith('>'); i++) body.push(lines[i].replace(/^> ?/, ''));
      out.push(`<blockquote>${mdToHtml(body.join('\n'), tokens, depth)}</blockquote>`);
      continue;
    }
    if (isList(l)) {
      const ordered = /^\d/.test(l), items = [];
      while (i < lines.length && isList(lines[i])) {
        const width = lines[i].match(/^(?:[-*]|\d+\.) /)[0].length;
        const body = [lines[i].slice(width)];
        for (i++; i < lines.length && (!lines[i].trim() || lines[i].startsWith(' '.repeat(width))); i++) body.push(lines[i].slice(width));
        while (body.length && !body.at(-1).trim()) body.pop();
        const html = mdToHtml(body.join('\n'), tokens, depth);
        items.push(`<li>${html.startsWith('<p>') && html.indexOf('<p>', 1) < 0 ? html.slice(3).replace('</p>', '') : html}</li>`);
        while (i < lines.length && !lines[i].trim() && isList(lines[i + 1] ?? '')) i++;
      }
      out.push(ordered ? `<ol>${items.join('')}</ol>` : `<ul>${items.join('')}</ul>`);
      continue;
    }
    const para = [];
    for (; i < lines.length && lines[i].trim() && !/^(#{2,6} |```|\||>)/.test(lines[i]) && !(para.length && isList(lines[i])); i++) para.push(lines[i].trim());
    out.push(`<p>${inline(para.join(' '))}</p>`);
  }
  return out.join('\n');
}

/** The licences page's body (for <!--notices-->): the site's own terms, then each component with its texts. */
export function noticesHTML(source, read) {
  const own = source
    ? `<p>Its own code is under the MIT licence; its parts, drawings, pictures and texts, and the files the generator makes, under CC BY 4.0: <a href="${escape(source)}/blob/main/LICENSE">LICENSE</a> and <a href="${escape(source)}/blob/main/LICENSE-CC-BY-4.0.txt">LICENSE-CC-BY-4.0.txt</a> in <a href="${escape(source)}">its source</a>.</p>`
    : '<p>Its own code is under the MIT licence; its parts, drawings, pictures and texts, and the files the generator makes, under CC BY 4.0.</p>';
  const texts = (c) => c.texts.map((t) => `    <details><summary>${escape(t.title)} (<a href="/${t.file}">${escape(t.file.split('/').pop())}</a>)</summary><pre>${escape(textOf(t, read)).trim()}</pre></details>\n`).join('');
  const items = components().map((c) => {
    if (c.notice) {
      // the OpenCascade notice: its own words (demo/notice-opencascade.md), its first heading as the article's
      const [first, ...rest] = OCCT_MD().split('\n');
      return `  <article class="notice" id="n-${c.id}">
    <h3>${escape(first.replace(/^## /, ''))}</h3>
${mdToHtml(rest.join('\n'), { lgpl: '<a href="/licences/lgpl-2.1.txt">lgpl-2.1.txt</a>, and below', own: '<a href="#l1">this site, above</a>' }, 1)}
${texts(c)}  </article>`;
    }
    return `  <article class="notice" id="n-${c.id}">
    <h3>${escape(c.name)} <small>${escape(c.version)}</small></h3>
    <p>${escape(c.what)}</p>
    <p>${escape(c.licence)}. ${c.copyright.map(escape).join('. ')}${/[.]$/.test(c.copyright.at(-1)) ? '' : '.'}</p>
${(c.detail ?? []).map((d) => `    <p>${escape(d)}</p>\n`).join('')}    <p>${c.source.map(link).join('<br>')}</p>
${texts(c)}  </article>`;
  }).join('\n');
  return `<section class="sec lic" aria-labelledby="l1">
  <div class="head"><span class="idx">01</span><h2 id="l1">This site</h2></div>
  ${own}
  <p>${escape(OCCT_NOTICE)}</p>
  <p>What it ships from others keeps its own licence, listed below.</p>
</section>
<section class="sec lic" aria-labelledby="l2">
  <div class="head"><span class="idx">02</span><h2 id="l2">From others</h2></div>
  <p>This site changes none of them: each ships as published (the bundler joins and re-formats the JavaScript). Open CASCADE's own upstream build changes its sources, as its notice says. Each with its licence's complete text, also as a file beside this page.</p>
${items}
</section>`;
}

/** The repository's THIRD_PARTY_NOTICES.md: the same list, and what the repository uses beside the site. */
export function noticesMarkdown(root, read) {
  const tex = JSON.parse(readFileSync(join(root, 'drawings', 'textures', 'LICENSE.json'), 'utf8'));
  const fence = (s) => ['```text', s.trim(), '```'];
  const parts = ['# Third-party notices', '',
    'This project\'s own code is under the MIT licence (`LICENSE`); its parts, drawings, pictures and texts, and the files',
    'the generator makes, under CC BY 4.0 (`LICENSE-CC-BY-4.0.txt`). Everything below keeps its own licence.', '', OCCT_NOTICE, '',
    'Written by `generator/demo/notices.mjs --write` from the list the site build checks against what it ships; the',
    'website shows the same list, with the same texts, at `/licences/`.', '', '## Shipped by the website', ''];
  for (const c of components()) {
    if (c.notice) {
      parts.push(OCCT_MD().replace(/^(#{2,5}) /gm, '#$1 ')
        .replace('{{lgpl}}', 'below in this file, and beside the licences page as `/licences/lgpl-2.1.txt`')
        .replace('{{own}}', '`LICENSE`').trim(), '');
    } else {
      parts.push(`### ${c.name} (${c.version})`, '', c.what, '', `- Licence: ${c.licence}.`, ...c.copyright.map((x) => `- ${x}${/[.]$/.test(x) ? '' : '.'}`),
        ...c.source.map(([l, u]) => `- ${l[0].toUpperCase()}${l.slice(1)}: ${u}`), '', ...(c.detail ?? []).flatMap((d) => [d, '']));
    }
    for (const t of c.texts) parts.push(`#### ${t.title}`, '', ...fence(textOf(t, read)), '');
  }
  parts.push('## Used by the repository, not shipped by the website', '',
    `### ${tex.asset} textures (${tex.author})`, '', `Used for ${tex.use}. Not part of the website.`, '',
    `- Licence: ${tex.license} (${tex.license_url}).`, `- Source: ${tex.source}`, `- Download: ${tex.download}`,
    ...tex.files.map((f) => `- \`drawings/textures/${f.file}\`: sha256 ${f.sha256}`), '');
  return parts.join('\n');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = join(HERE, '..', '..');
  const site = process.env.DOWEL_SITE ?? join(root, 'web');
  const read = (rel) => (existsSync(join(site, rel)) ? readFileSync(join(site, rel)) : null);
  const file = join(root, 'THIRD_PARTY_NOTICES.md');
  if (process.argv.includes('--library-changed')) {
    // the OpenCascade loader and wasm replaced in the dependency folder: the notice says what ships now, then the file
    const at = process.argv.indexOf('--library-changed');
    writeFileSync(join(HERE, 'notice-opencascade.md'), libraryChanged(OCCT_MD(), process.argv[at + 1]));
    console.log(`the OpenCascade notice now names the changed library (${join(HERE, 'notice-opencascade.md')})`);
    process.argv.push('--write');
  }
  const text = noticesMarkdown(root, read);
  if (process.argv.includes('--write')) { writeFileSync(file, text); console.log(`wrote ${file} (${text.length} bytes)`); }
  else {
    const same = existsSync(file) && readFileSync(file, 'utf8') === text;
    console.log(`THIRD_PARTY_NOTICES.md: ${same ? 'as the list writes it' : 'NOT as the list writes it: node --import ./deps.mjs demo/notices.mjs --write'}`);
    process.exit(same ? 0 : 1);
  }
}

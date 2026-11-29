// The site's links (check.sh, and the built-folder checks: ../generator/site-check.sh and the deploy workflow): on every
// page of the built site (the main page, the generator, 404.html, the licences page) every reference must resolve:
// each href / src / srcset / poster (the <noscript> drawings too) to a file of the built site (a folder to its
// index.html, as the static server and any static host do; a root-relative /path from the site's root; an absolute
// URL on the site's own origin, site.json's, such as the canonical address and the social preview, likewise), each
// #fragment to an id on the page it names, each url() of every stylesheet the pages link, and the files the scripts
// load (new Worker, new URL: the generator's worker and its OCCT wasm). Nothing may load from another host. A link to
// another host (<a href>, a visitor's choice, never a load) is allowed only when approved: the source (site.json) and
// its files, and the sources of what the site ships from others (../generator/demo/notices.mjs, noticeLinks). Negatives: a missing
// drawing, one inside <noscript>, a missing anchor here and on the other page, a font and the wasm taken away, a CDN
// stylesheet, a root-relative file missing on the 404 page, a canonical address with no page, a link to another host
// not approved, an image from an approved host (a load, still refused); each must be caught. And (2026-11-28, the
// maintainer: the main page says "dowel" as the generator does) no "rod" or "rods" in anything a visitor or a screen reader
// meets on the main page: its text, alt and title texts, ARIA labels, the meta description (code, file names and the
// drawings themselves aside); negatives: the headline and an alt text with "rod". Prints the time of every step.
//   node --import ../generator/deps.mjs links.mjs                     the site built afresh (into the dependency cache)
//   node --import ../generator/deps.mjs links.mjs --root <folder>     a site already built (the deploy's dist/)
import { existsSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, posix, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { DEPS } from '../generator/deps.mjs';
import { noticeLinks } from '../generator/demo/notices.mjs';
import { buildCached, revisionOf } from '../generator/demo/serve.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
export const PAGES = ['index.html', 'generator/index.html', '404.html', 'licences/index.html'];
export const SETTINGS = JSON.parse(readFileSync(join(HERE, 'site.json'), 'utf8'));
/** Links to another host a page may carry (navigation only): the source and its files, the shipped components' sources. */
let LINKS;
export function approved(url, { source = SETTINGS.source, links = (LINKS ??= noticeLinks()) } = {}) {
  if (source && (url === source || url.startsWith(`${source}/`))) return true;
  return links.includes(url);
}

/** The words a visitor or a screen reader meets on a page: its text (no script, style or comment), its alt, title and
 *  ARIA label texts, the meta description. */
function words(html) {
  const text = html.replace(/<(script|style)\b[\s\S]*?<\/\1>/g, ' ').replace(/<!--[\s\S]*?-->/g, ' ');
  const attrs = [...text.matchAll(/\s(alt|title|aria-label)="([^"]*)"/g), ...text.matchAll(/<meta name="description" content="([^"]*)"/g)]
    .map((m) => m[m.length - 1]);
  return [text.replace(/<[^>]*>/g, ' '), ...attrs].join(' \n ').replace(/\s+/g, ' ');
}

/** Every problem in the built site as `files` shows it: { read(rel), exists(rel), isDir(rel) } over site-relative paths. */
export function problems(files, { pages = PAGES, origin = SETTINGS.origin, source = SETTINGS.source } = {}) {
  const out = [];
  const refs = [];                                         // [from, kind, url, tag]
  const ids = new Map();
  const fileOf = (rel) => (rel === '' || rel.endsWith('/') ? `${rel}index.html` : files.isDir(rel) ? `${rel}/index.html` : rel);
  const idsOf = (rel) => {
    if (!ids.has(rel)) ids.set(rel, new Set([...(files.read(rel) ?? '').matchAll(/\sid="([^"]+)"/g)].map((m) => m[1])));
    return ids.get(rel);
  };
  // a reference from a file to a site path: relative to the file, root-relative from the site's root, or on the
  // site's own origin
  const resolveRef = (from, url) => {
    let path = url.split('#')[0].split('?')[0];
    if (path.startsWith(`${origin}/`)) path = path.slice(origin.length);
    const joined = path.startsWith('/') ? posix.normalize(`.${path}`) : posix.normalize(posix.join(posix.dirname(from), path));
    return joined.replace(/^\.\/?/, '').replace(/^\.$/, '') + (path.endsWith('/') && !joined.endsWith('/') && joined !== '.' ? '/' : '');
  };
  const sheets = new Set();
  const scripts = new Set();
  for (const page of pages) {
    const html = files.read(page);
    if (html == null) { out.push(`${page}: the page itself is missing`); continue; }
    // the page's own scripts (the generator's starts its worker): their workers are scripts too
    for (const m of html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)) {
      for (const w of m[1].matchAll(/new Worker\(\s*["'`]([^"'`]+)["'`]/g)) { refs.push([page, 'new Worker', w[1], '']); scripts.add(resolveRef(page, w[1])); }
    }
    if (page === 'index.html') for (const m of words(html).matchAll(/.{0,30}\b(rods?)\b.{0,30}/gi))
      out.push(`${page}: a visitor meets "${m[1]}" ('${m[0].trim()}'): the main page says dowel`);
    for (const m of html.matchAll(/\s(href|src|srcset|poster|content)="([^"]*)"/g)) {
      const tag = html.slice(html.lastIndexOf('<', m.index), html.indexOf('>', m.index));
      if (m[1] === 'content' && !/^<meta\b/.test(tag)) continue;
      if (m[1] === 'content' && !/^https?:\/\//.test(m[2])) continue;          // a meta's text, not an address
      const urls = m[1] === 'srcset' ? m[2].split(',').map((s) => s.trim().split(/\s+/)[0]) : [m[2]];
      for (const u of urls) refs.push([page, m[1], u, tag]);
      if (m[1] === 'href' && /rel="stylesheet"/.test(tag)) sheets.add(resolveRef(page, m[2]));
      if (m[1] === 'src' && /^<script/.test(tag)) scripts.add(resolveRef(page, m[2]));
    }
  }
  for (const css of sheets) {
    // (a quoted url() is read whole: the paper grain's data: SVG holds a url(#n) of its own)
    for (const m of (files.read(css) ?? '').matchAll(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]*))\s*\)/g)) refs.push([css, 'url()', m[1] ?? m[2] ?? m[3], '']);
  }
  for (const js of scripts) {                              // (a Set: the workers added below are read too)
    // new Worker('x'), new URL('x', ...), and new Worker(new URL('x', import.meta.url)): each relative to the script
    for (const m of (files.read(js) ?? '').matchAll(/new (Worker|URL)\(\s*(?:new URL\(\s*)?["'`]([^"'`]+)["'`]/g)) {
      const worker = m[1] === 'Worker';
      refs.push([js, `new ${m[1]}`, m[2], '']);
      if (worker) scripts.add(resolveRef(js, m[2]));                 // the worker's own loads (its wasm)
    }
  }
  let n = 0, outside = 0;
  for (const [from, kind, url, tag] of refs) {
    if (/^(data|blob|mailto|javascript):/.test(url)) continue;
    if (kind === 'new URL' && /(^|\/)\.?$/.test(url)) continue;     // a folder the script resolves files against, not a load
    n++;
    const own = url.startsWith(`${origin}/`) || url === origin;
    if (!own && /^[a-z][a-z0-9+.-]*:|^\/\//i.test(url)) {
      // another host: a link a visitor follows may be approved; anything the page would load never is
      if (kind === 'href' && /^<a\b/.test(tag) && approved(url, { source })) { outside++; continue; }
      out.push(`${from}: ${kind} ${url}: ${kind === 'href' && /^<a\b/.test(tag) ? 'a link to another host that is not approved' : 'from another host'}`);
      continue;
    }
    const [path, frag] = url.split('#');
    const target = path === '' ? from : fileOf(resolveRef(from, path));
    if (!files.exists(target)) { out.push(`${from}: ${kind} ${url}: no such file (${target})`); continue; }
    if (frag && !idsOf(target).has(frag)) out.push(`${from}: ${kind} ${url}: no id "${frag}" on ${target}`);
  }
  return { out, n, outside };
}

/** The built site in `root` as problems() reads it. */
export const folder = (root) => ({
  read: (rel) => (existsSync(join(root, rel)) && statSync(join(root, rel)).isFile() ? readFileSync(join(root, rel), 'utf8') : null),
  exists: (rel) => existsSync(join(root, rel)) && statSync(join(root, rel)).isFile(),
  isDir: (rel) => existsSync(join(root, rel)) && statSync(join(root, rel)).isDirectory(),
});

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const T0 = performance.now();
  const step = (msg, t) => console.log(`  [${((performance.now() - t) / 1000).toFixed(1).padStart(5)} s] ${msg}`);
  let t = performance.now();
  const at = process.argv.indexOf('--root');
  let root;
  if (at >= 0) {
    root = resolve(process.argv[at + 1]);
    step(`the site already built in ${root}`, t);
  } else {
    const b = await buildCached();                                // built/<digest>/ in the dependency cache
    root = b.dir;
    step(`the site ${b.reused ? 'found (this very build, verified)' : 'built'} in ${root} (bundles ${b.bundleMs} ms)`, t);
  }
  const real = folder(root);
  const rev = (rel) => { const d = revisionOf(root); return d ? `r/${d}/${rel}` : rel; };   // a file of the revision folder

  t = performance.now();
  const { out, n, outside } = problems(real);
  for (const p of out) console.log(`    ${p}`);
  step(`${PAGES.length} pages: ${n} references (${outside} approved links to other hosts), ${out.length} problems`, t);
  let ok = out.length === 0 && n > 0;

  // negatives: the same check on the built site with one thing broken, in memory (the files are not touched)
  t = performance.now();
  const patched = (page, edit) => ({ ...real, read: (rel) => (rel === page ? edit(real.read(rel)) : real.read(rel)) });
  const hidden = (gone) => ({ ...real, exists: (rel) => rel !== gone && real.exists(rel), read: (rel) => (rel === gone ? null : real.read(rel)) });
  const NEG = [
    ['a missing drawing on the main page', /no such file \(assets\/svg\/nope\.svg\)/,
      patched('index.html', (h) => h.replace('</main>', '<img src="assets/svg/nope.svg" alt=""></main>'))],
    ['a missing drawing inside <noscript>', /no such file \(assets\/svg\/hero-room-gone\.svg\)/,
      patched('index.html', (h) => h.replace('srcset="assets/svg/hero-room_m-frame.svg"', 'srcset="assets/svg/hero-room-gone.svg"'))],
    ['a missing anchor on the main page', /no id "nowhere" on index\.html/,
      patched('index.html', (h) => h.replace('href="#build"', 'href="#nowhere"'))],
    ['a missing anchor on the other page', /no id "nowhere" on index\.html/,
      patched('generator/index.html', (h) => h.replace('href="../#build"', 'href="../#nowhere"'))],
    ['a font of site.css taken away', /url\(\) fonts\/GeistMono\.woff2: no such file/, hidden(rev('assets/fonts/GeistMono.woff2'))],
    ['the generator\'s wasm taken away', /new URL replicad_single\.wasm: no such file/, hidden(rev('generator/replicad_single.wasm'))],
    ['the headline back to "Wooden rods"', /a visitor meets "rods" \('.*Wooden rods on the wall/,
      patched('index.html', (h) => h.replace('Wooden dowels on the wall. <i>', 'Wooden rods on the wall. <i>'))],
    ['an alt text with "rod"', /a visitor meets "rod" \('.*hook clamp on a rod in the middle/,
      patched('index.html', (h) => h.replace('One hook clamp on a dowel in the middle', 'One hook clamp on a rod in the middle'))],
    ['a CDN stylesheet', /from another host/,
      patched('generator/index.html', (h) => h.replace('</head>', '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter"></head>'))],
    ['a root-relative stylesheet missing on the 404 page', /404\.html: href \/assets\/gone\.css: no such file \(assets\/gone\.css\)/,
      patched('404.html', (h) => h.replace('</head>', '<link rel="stylesheet" href="/assets/gone.css"></head>'))],
    ['a canonical address with no page', /generator\/index\.html: href https:\/\/dowels\.prepor\.dev\/generatr\/: no such file/,
      patched('generator/index.html', (h) => h.replace('<link rel="canonical" href="https://dowels.prepor.dev/generator/">', '<link rel="canonical" href="https://dowels.prepor.dev/generatr/">'))],
    ['the social preview picture taken away', /og:image|content https:\/\/dowels\.prepor\.dev\/assets\/social\.png: no such file/, hidden('assets/social.png')],
    ['a link to another host not approved', /href https:\/\/example\.com\/: a link to another host that is not approved/,
      patched('licences/index.html', (h) => h.replace('</main>', '<p><a href="https://example.com/">x</a></p></main>'))],
    ['an image from the approved source host (a load)', /src https:\/\/github\.com\/prepor\/dowels\/raw\/main\/x\.png: from another host/,
      patched('index.html', (h) => h.replace('</main>', '<img src="https://github.com/prepor/dowels/raw/main/x.png" alt=""></main>'))],
  ];
  for (const [label, want, files] of NEG) {
    const got = problems(files).out;
    const caught = got.some((p) => want.test(p));
    console.log(`    negative, ${label}: ${caught ? 'caught' : 'MISSED'} (${got.join('; ') || 'no problem'})`);
    ok &&= caught;                                          // (the site itself has none: each comes from the break)
  }
  step(`${NEG.length} negatives`, t);
  console.log(`links: ${ok ? 'OK' : 'FAIL'} (${((performance.now() - T0) / 1000).toFixed(1)} s)`);
  process.exit(ok ? 0 : 1);
}

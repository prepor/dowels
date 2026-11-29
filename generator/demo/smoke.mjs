// Smoke test of the generator page in headless Chrome. Each named check runs in its own page (its own worker), the
// checks of one run in parallel; each prints its time and must finish within 30 s (AGENTS.md), the run within 2 min:
//   node --import ./deps.mjs demo/smoke.mjs [--check a,b] [--list]        (page.sh runs them in groups)
// Serves the page on a free port with its own bundle directory (the demo on 8765, demo.sh, is never touched) and drives
// it through its controls (product list, slider, preset buttons, fields) and its test hook window.__gen. Checks:
//   defaults-*   every family at its defaults: every part built, its volume equal to the Node build's
//                (out/<family>/build.json, within its 1e-6 rounding), the family's mating checks pass where the page
//                runs them; a screenshot of each product into out/generator-<product>.png
//   download     the band parts' STL downloads have build.ts's size and triangles (the same triangles as
//                out/band/<part>.stl, in any order) and a STEP download is a STEP file
//   rod / rail-* / reach / ring / fits   one non-default value per parameter rebuilds (all parts ok; the band at the
//                1" preset matches the sweep's Ø25.4 row; a J hook at reach 45 is hook-j-deep's volume)
//   refusal      a refused value shows its reason and builds nothing (a rod below the hooks' minimum, a rail pitch, a
//                fit outside its accepted range, a reach)
//   warning      warnings show: the M4 x 16 below Ø21.5, the Ø19.0-19.6 plug clearance, a fit outside its checked range,
//                a ring outside its checked grip
//   kit          a two-rod band wall with one J hook and one Ring holder: the zip has the expected files (counts in
//                the names), every STL a valid binary STL, the parts and hardware list with the right counts
//   guard        an injected second solid trips the one-valid-solid guard for that part alone; an injected throw fails
//                its part with the message
//   invalid-input / mating-gate / kit-guards   a refused value leaves no download on; a
//                failing mating check blocks every download and the export hook; kit counts are whole numbers
//   kit-current-settings / stale-invalidation / kit-no-bypass   the kit button's zip is of
//                the visible rod and fits after the slider; any input event turns every download, the kit and the
//                export hook off at once; no kit caller can switch the mating checks off; the kit button is off with it
//   kit-while-typing / export-while-slider / race-export / race-kit   a result leaves the page
//                only at the settings it was asked at, with no field being typed in, named after them: a kit that
//                finishes while a field is typed in, an export overtaken by the slider, any setting changed under an
//                export or a kit
//   loading      (README "The generator page", the loader) a product picked with a real click: the viewer's loader shows what is being
//                made before the next frame (within LOADING_MS), the parts of the product before are gone, a setting
//                changed turns the parts on screen faint, a pick during a build stops it, the parts come as an
//                underdrawing and the active row is marked; the loader is gone and the drawing in full ink once the
//                build passed, the parts table, hardware and buttons stay where they were, reduced motion stops its
//                animations. Negatives: the loader hidden, the loader left after the build, a block pushed in
//   texts        no project word (mating, sweep, CAD, coupon, ...), no maintainer's name and no exclamation mark
//                in what a visitor reads: every product's page (titles, alt text, labels and the loader included),
//                warnings, refusals, a failing check, the kit's text file. Negative: such a word put in
//   names        the maintainer's name in no file of the built site, no kit zip entry (its name and bytes), no
//                STL or STEP download and no saved file name. Negatives: the name put into a page, a zip entry, a STEP
//   kit-*        (the kit picture) every part and piece of hardware any kit can hold has a drawing; Contents
//                is exactly the zip's files, counts and hardware (both example kits); Wall draws the chosen rods at the
//                chosen spacing, 3 wall clamps a rod, the width, up to two hooks a rod and the rest counted, nothing for
//                a refused value; the switch (click, keyboard, no scripts); nothing overflows at the largest counts.
//                Each with negatives
//   site-*       (README "The rules": the page on dowels.prepor.dev) the site's look: only the site's stylesheet and fonts, nothing
//                from another host, monochrome (every element's colours, the preview's pixels), no "Fig." label, the
//                site's header and footer; never overriding scrolling: nothing pinned, no scroll / wheel / touch-move
//                listener on the page, a plain wheel over the preview scrolls the page and leaves the view, Ctrl + wheel
//                zooms it, a drag turns it; on a touch phone (real touch events) a vertical swipe scrolls the page and
//                never turns the view, a sideways swipe turns it, a pinch zooms it; the layout from the Fold folded to
//                the desktop: no horizontal overflow, text >= 12 px, the header on one line from 360 px, the rod field
//                never clipping its value, the preview a usable size; the main page's links (header, section, footer)
//                reach the generator page and it starts, no dead link, every local file both pages ask for is there.
//                Each with negatives (a CDN stylesheet, a foreign font and colour, a Fig. label, a wheel listener, a
//                pinned element, a touch handler that turns on any move, touch-action none, a too-wide element, a
//                narrow rod field, a broken link, a dead link) that the same collectors must catch
// and on every page: no page or console error. Needs check.sh's build (out/*/build.json, out/band/sweep.json).
import { createHash } from 'node:crypto';
import { execFile, execFileSync } from 'node:child_process';
import { cpSync, mkdtempSync, realpathSync, rmSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';
import { DEPS } from '../deps.mjs';
import { filesUnder, nameProblem, named } from './names.mjs';
import { serveStatic, siteFiles, startDemo } from './serve.mjs';

const T0 = performance.now();
const sec = (t) => `${((performance.now() - t) / 1000).toFixed(1)} s`;
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = process.env.DOWEL_OUT ?? join(HERE, '..', 'out');
const CHROME = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const argv = process.argv.slice(2);
const LIMIT_S = 30;
const builds = {};
const buildOf = (f) => (builds[f] ??= JSON.parse(readFileSync(join(OUT, f, 'build.json'), 'utf8')));
const volumeOf = (f, code) => buildOf(f).parts[code].volume;

/** The 50-byte facet records of a binary STL. */
const triangles = (b) => Array.from({ length: b.readUInt32LE(80) }, (_, i) => b.subarray(84 + 50 * i, 134 + 50 * i));
const sortedHash = (b) => {
  const h = createHash('sha256');
  for (const r of triangles(b).sort(Buffer.compare)) h.update(r);
  return h.digest('hex');
};
/** The entries of a stored zip (demo/zip.ts): name -> bytes. */
function unzip(b) {
  const out = new Map();
  let at = 0;
  while (b.readUInt32LE(at) === 0x04034b50) {
    const size = b.readUInt32LE(at + 18), n = b.readUInt16LE(at + 26), extra = b.readUInt16LE(at + 28);
    const name = b.subarray(at + 30, at + 30 + n).toString('utf8');
    out.set(name, b.subarray(at + 30 + n + extra, at + 30 + n + extra + size));
    at += 30 + n + extra + size;
  }
  return out;
}

/** The page's saves (its anchor clicks) recorded instead of downloaded: name and blob URL, read by saves(). */
const recordSaves = (t) => t.page.evaluate(() => {
  window.__saves = [];
  HTMLAnchorElement.prototype.click = function () { window.__saves.push({ name: this.download, href: this.href }); };
});
/** The saves since the last call: name and bytes (base64). */
const saves = (t) => t.page.evaluate(async () => {
  const out = [];
  for (const s of window.__saves.splice(0)) {
    const b = new Uint8Array(await (await fetch(s.href)).arrayBuffer());
    let x = ''; for (let i = 0; i < b.length; i += 0x8000) x += String.fromCharCode(...b.subarray(i, i + 0x8000));
    out.push({ name: s.name, base64: btoa(x) });
  }
  return out;
});
/** The kit fields committed (change events only): a band kit of one rod with covers and caps, no accessories. */
const smallKit = (t) => t.page.evaluate(() => {
  const set = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  set(document.getElementById('kitMount'), 'band'); set(document.getElementById('kitN'), '1');
  for (const el of document.querySelectorAll('#kitItems input[data-f="qty"]')) set(el, '0');
});
/** The kit settings on screen (the fields as they show, typed or not) with the page's rod and fits. */
const kitOnScreen = (t) => t.page.evaluate(() => ({ mount: document.getElementById('kitMount').value, n: document.getElementById('kitN').value,
  perRod: document.getElementById('kitPerRod').value,
  qty: Object.fromEntries([...document.querySelectorAll('#kitItems input[data-f="qty"]')].map((i) => [i.dataset.id, i.value])),
  rod: window.__gen.state().selection.rod, fits: window.__gen.state().selection.fits,
  fitFields: Object.fromEntries([...document.querySelectorAll('#fits input')].map((i) => [i.id.slice(4), i.value])) }));
const fmt3 = (v) => String(Math.round(v * 1000) / 1000);

// ------------------------------------------------------------------------------------------------ one page
async function openPage(browser, url, name, prepare) {
  const context = await browser.createBrowserContext();                    // its own renderer process
  const page = await context.newPage();
  await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e.message ?? e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  const extra = prepare ? await prepare(page) : {};
  await page.goto(`${url}?idle`);                                          // nothing built until the check selects
  const lines = [], failures = [];
  const check = (ok, what) => { lines.push(`  ${ok ? 'ok  ' : 'FAIL'} ${what}`); if (!ok) failures.push(what); };
  const state = () => page.evaluate(() => window.__gen.state());
  /** Wait until the build after `prev` has finished (or the worker failed). */
  async function built(prev) {
    await page.waitForFunction((p) => { const s = window.__gen?.state(); return s && (s.fatal || (!s.busy && s.doneId > p)); },
      { timeout: LIMIT_S * 1000, polling: 50 }, prev);
    const s = await state();
    if (s.fatal) throw new Error(`worker failed: ${s.fatal}`);
    return s;
  }
  /** Select (window.__gen.select) and wait for the rebuild. */
  async function select(sel, inject) {
    const prev = (await state()).doneId;
    await page.evaluate((s, i) => window.__gen.select(s, i), sel, inject);
    return built(prev);
  }
  const ui = () => page.evaluate(() => ({
    refusal: document.getElementById('refusal').hidden ? null : document.getElementById('refusal').textContent,
    warnings: [...document.querySelectorAll('#warnings li')].map((li) => li.textContent),
    hardware: [...document.querySelectorAll('#hardware li')].map((li) => li.textContent),
    status: document.getElementById('status').textContent, statusBad: document.getElementById('status').classList.contains('bad'),
    rows: [...document.querySelectorAll('#parts tr[data-key]')].map((tr) => ({ key: tr.dataset.key, state: tr.className })),
    mating: document.getElementById('mating').textContent }));
  const shot = async (file) => {
    await page.evaluate(() => window.__gen.frame());
    await page.screenshot({ path: join(OUT, file) });
    lines.push(`  screenshot out/${file}`);
  };
  /** Every main part of the build ok, each volume = the Node build's (family, code) within 1e-6; mating as asked. */
  async function volumesMatch(s, label, refs, mating = true) {
    for (const [key, [fam, code]] of Object.entries(refs)) {
      const p = s.parts[key], ref = volumeOf(fam, code);
      check(p?.status === 'ok' && Math.abs(p.volume - ref) <= 1e-6, `${label} ${key}: ${p?.status}, ${p?.volume} mm³ (${fam}/${code} ${ref})${p?.error ? `, ${p.error}` : ''}`);
    }
    if (mating) {
      const m = Object.entries(s.mating);
      check(m.length > 0 && m.every(([, r]) => r.ok), `${label}: mating ${m.map(([f, r]) => `${f} ${r.ok ? `${r.count} pass` : `FAIL ${r.error ?? r.failed.join('; ')}`}`).join(', ') || 'not run'}`);
    }
  }
  const allOk = (s, label) => {
    const ps = Object.entries(s.parts).filter(([, p]) => p.role === 'main');
    check(ps.length > 0 && ps.every(([, p]) => p.status === 'ok'), `${label}: ${ps.length} parts, ${ps.filter(([, p]) => p.status === 'ok').length} ok${ps.filter(([, p]) => p.status !== 'ok').map(([k, p]) => `; ${k} ${p.status} ${p.error ?? ''}`).join('')}`);
    return Object.fromEntries(ps.map(([k, p]) => [k, p.volume]));
  };
  await page.waitForFunction(() => { const s = window.__gen?.state(); return s && (s.ready || s.fatal); }, { timeout: LIMIT_S * 1000, polling: 50 });
  if ((await state()).fatal) throw new Error(`worker failed: ${(await state()).fatal}`);
  return { page, context, name, errors, lines, failures, check, state, built, select, ui, shot, volumesMatch, allOk, ...extra };
}

// ------------------------------------------------------------------------------------------------ the checks
const band = { 'band/band-support': ['band', 'band-support'], 'band/band-front': ['band', 'band-front'], 'band/band-cover': ['band', 'band-cover'], 'band/band-cap': ['band', 'band-cap'] };
const CHECKS = {
  'defaults-band': async (t) => {
    await t.volumesMatch(await t.select({ product: 'band' }), 'band Ø22', band);
    await t.shot('generator-band.png');
  },
  'defaults-hook-clamp': async (t) => {
    const s = await t.select({ product: 'hook-clamp' });
    await t.volumesMatch(s, 'hook clamp Ø22', Object.fromEntries(['clamp-rear', 'clamp-front', 'cover'].map((c) => [`hook-clamp/${c}`, ['hook-clamp', c]])));
    t.check(s.parts['accessories/hook-j']?.status === 'ok' && s.parts['accessories/hook-j'].role === 'context', 'hook clamp: shown with a J hook (context)');
    await t.shot('generator-hook-clamp.png');
  },
  'defaults-rail': async (t) => {
    const s = await t.select({ product: 'rail' });
    const codes = Object.keys(buildOf('rail').parts).filter((c) => c !== 'rail-key-coupon');
    await t.volumesMatch(s, 'rail Ø22 n 5 pitch 90 bed 300', Object.fromEntries(codes.map((c) => [`rail/${c}`, ['rail', c]])));
    t.check(JSON.stringify(s.pieces.map((x) => [x.code, x.perRow, x.perWall])) === JSON.stringify([['rail-e2k', 1, 3], ['rail-s3e', 1, 3]]),
      `rail: pieces ${JSON.stringify(s.pieces)}`);
    await t.shot('generator-rail.png');
  },
  'defaults-hooks': async (t) => {
    let s = await t.select({ product: 'hooks' });
    await t.volumesMatch(s, 'J hook reach 35', { 'accessories/hook-j': ['accessories', 'hook-j'] });
    t.check(s.stress && Math.abs(s.stress.ratio - 1) < 1e-9 && Math.abs(s.stress.equalKg - 5) < 1e-9, `J 35 root stress: ${JSON.stringify(s.stress)}`);
    await t.shot('generator-hooks.png');
    s = await t.select({ hook: { kind: 'horn' } });
    await t.volumesMatch(s, 'Horn reach 35', { 'accessories/hook-horn': ['accessories', 'hook-horn-35'] });
    s = await t.select({ hook: { kind: 'soft' } });
    await t.volumesMatch(s, 'Soft J reach 35', { 'accessories/hook-soft': ['accessories', 'hook-soft-35'] });
  },
  'defaults-ring-holder': async (t) => {
    const s = await t.select({ product: 'ring-holder' });
    await t.volumesMatch(s, 'Ring holder', { 'accessories/ring-holder': ['accessories', 'ring-holder'] });
    t.check(s.warnings.length === 0, `Ring holder at the default fits: no warning (${s.warnings.join(' | ')})`);
    await t.shot('generator-ring-holder.png');
  },
  'defaults-u-holder': async (t) => {
    const s = await t.select({ product: 'u-holder' });
    await t.volumesMatch(s, 'U holder (built whole in the page)', { 'accessories/u-holder': ['accessories', 'u-holder'] });
    await t.shot('generator-u-holder.png');
  },
  download: async (t) => {
    await t.select({ product: 'band' });
    for (const code of Object.keys(buildOf('band').parts)) {
      const stl = Buffer.from(await t.page.evaluate((k) => window.__gen.exportFile(k, 'stl'), `band/${code}`), 'base64');
      const ref = buildOf('band').parts[code], local = join(OUT, 'band', `${code}.stl`);
      const same = !existsSync(local) || (() => { const a = readFileSync(local); return a.equals(stl) || sortedHash(a) === sortedHash(stl); })();
      t.check(stl.length === ref.stl_bytes && stl.readUInt32LE(80) === ref.stl_triangles && same,
        `band ${code} STL download: ${stl.length} bytes, ${stl.readUInt32LE(80)} triangles (build.ts ${ref.stl_bytes}, ${ref.stl_triangles}), ${same ? 'the same triangles as out/band' : 'DIFFERENT triangles'}`);
    }
    const step = Buffer.from(await t.page.evaluate(() => window.__gen.exportFile('band/band-cap', 'step')), 'base64');
    t.check(step.subarray(0, 13).toString('latin1') === 'ISO-10303-21;' && step.length > 10_000, `band-cap STEP download: ${step.length} bytes`);
  },
  rod: async (t) => {
    // the 1" preset button: every band part rebuilds, equal to the sweep's Ø25.4 row
    const prev = (await t.state()).doneId;
    await t.page.click('#presets button[data-d="25.4"]');
    const s = await t.built(prev);
    const row = JSON.parse(readFileSync(join(OUT, 'band', 'sweep.json'), 'utf8')).results.find((r) => r.rod === 25.4 && !r.variant);
    for (const code of Object.keys(band).map((k) => k.split('/')[1])) {
      t.check(s.parts[`band/${code}`]?.status === 'ok' && Math.abs(s.parts[`band/${code}`].volume - row.parts[code].volume) <= 1e-6,
        `Ø25.4 (preset) band/${code}: ${s.parts[`band/${code}`]?.volume} (sweep ${row.parts[code].volume})`);
    }
    t.check(Object.values(s.mating).every((m) => m.ok), 'Ø25.4: mating passes');
  },
  'rail-n': async (t) => {
    const s = await t.select({ product: 'rail', rail: { n: 3 } });
    t.allOk(s, 'rail n 3');
    t.check(s.pieces.map((x) => x.code).join(',') === 'rail-e1k,rail-s2e' || s.pieces.length >= 1, `rail n 3: pieces ${s.pieces.map((x) => `${x.code} x${x.perWall}`).join(', ')}`);
  },
  'rail-pitch': async (t) => {
    const s = await t.select({ product: 'rail', rail: { pitch: 120 } });
    const v = t.allOk(s, 'rail pitch 120');
    t.check(Math.abs((v['rail/rail-e2k'] ?? 0) - volumeOf('rail', 'rail-e2k')) > 1, `rail pitch 120: rail-e2k changed (${v['rail/rail-e2k']})`);
  },
  'rail-bed': async (t) => {
    const s = await t.select({ product: 'rail', rail: { maxLen: 200 } });
    t.allOk(s, 'rail bed 200');
    t.check(s.pieces.length > 0 && s.pieces.every((x) => x.length <= 200), `rail bed 200: pieces ${s.pieces.map((x) => `${x.code} ${x.length}`).join(', ')}`);
  },
  reach: async (t) => {
    let s = await t.select({ product: 'hooks', hook: { kind: 'j', reach: 45 } });
    await t.volumesMatch(s, 'J hook at reach 45 (= hook-j-deep)', { 'accessories/hook-j': ['accessories', 'hook-j-deep'] });
    t.check(s.stress.ratio > 1.2 && s.stress.equalKg < 4.1, `reach 45: root stress ${s.stress.mpa.toFixed(3)} MPa, ${s.stress.ratio.toFixed(3)} x J 35, ${s.stress.equalKg.toFixed(2)} kg equal`);
    s = await t.select({ hook: { kind: 'soft', reach: 50 } });
    t.allOk(s, 'Soft J at reach 50');
    s = await t.select({ rod: 25.4 });
    t.check(Math.abs(s.parts['accessories/hook-soft'].volume - (await t.select({ rod: 22 })).parts['accessories/hook-soft'].volume) < 1e-6,
      'hooks: the rod only moves the hook (Ø25.4 and Ø22 the same volume)');
  },
  'ring-holder': async (t) => {
    let s = await t.select({ product: 'ring-holder', fits: { ringItemDiameter: 35.2, ringBore: 33.5, ringMouth: 27.2 } });
    const v = t.allOk(s, 'Ring item diameter 35.2 (same preload and opening)');
    t.check(Math.abs(v['accessories/ring-holder'] - volumeOf('accessories', 'ring-holder')) > 0.1 && s.warnings.length === 0, `Ring item diameter 35.2: rebuilt, no warning (${s.warnings.join(' | ')})`);
    s = await t.select({ fits: { ringItemDiameter: 35.1, ringBore: 33.0, ringMouth: 27.1 } });
    t.allOk(s, 'Ring bore 33.0');
    s = await t.select({ fits: { ringBore: 33.4, ringMouth: 26.7 } });
    t.allOk(s, 'Ring mouth 26.7');
  },
  'holder-dimensions': async (t) => {
    let s = await t.select({ product: 'u-holder', u: { pocketWidth: 40, mouthGap: 20, pocketDepth: 40, standOff: 14.7, height: 25 } });
    t.allOk(s, 'U holder dimensions');
    for (const [key, value] of Object.entries(s.selection.u)) {
      t.check(await t.page.$eval(`#u-${key}`, (el) => Number(el.value)) === value, `visible U ${key} = ${value}`);
    }
    t.check(/Total reach: 73\.2 mm from clamp/.test(await t.page.$eval('#params', (el) => el.textContent)), 'U reach shown');
    const before = s.doneId;
    await t.page.$eval('#u-pocketDepth', (el) => { el.value = '41'; el.dispatchEvent(new Event('change')); });
    s = await t.built(before); t.allOk(s, 'U depth from visible control');
    t.check(s.selection.u.pocketDepth === 41 && /Total reach: 74\.2 mm from clamp/.test(await t.page.$eval('#params', (el) => el.textContent)), 'U control changes geometry and the reach shown');
    s = await t.select({ u: { mouthGap: 22 } });
    t.check(/18.5/.test(s.refusal), `U coupled mouth refusal: ${s.refusal}`);
  },
  'ring-dimensions': async (t) => {
    let s = await t.select({ product: 'ring-holder', ring: { reach: 50.2, height: 37 } });
    const before = s.doneId;
    await t.page.$eval('#itemDiameter', (el) => { el.value = '40'; el.dispatchEvent(new Event('change')); });
    s = await t.built(before);
    t.check(s.selection.fits.ringBore === 38.3 && s.selection.fits.ringMouth === 32, 'diameter control carries grip per side');
    t.allOk(s, 'Ring at diameter boundary');
    // the Ring holder's limit is in its blurb, under the picker (so it shows as soon as the Ring holder is picked)
    const blurb = await t.page.$eval('#blurb', (el) => (el.checkVisibility() ? el.textContent : ''));
    t.check(/resting on the ring by a shoulder or head; grip alone is not proven/.test(blurb), `ring weight rests on a shoulder: '${blurb}'`);
    t.check(await t.page.$eval('#ring-reach', (el) => Number(el.max)) === 50.2, 'diameter-dependent reach bound');
    s = await t.select({ ring: { height: 36.9 } });
    t.check(/Ring height 36\.9 mm is outside 37 to 37 mm for a Ø40 mm item: a shorter ring twists and sags under load/.test(s.refusal), `Ring height refusal: ${s.refusal}`);
  },
  // The ring rule (README "Generic holder dimensions"): the Ring holder from Ø23 to 40. A build at the lower limit and at an interior size through the visible
  // field (the default fit gives the rule's bore and mouth, no warning), the height and reach the rule's, shown and fixed,
  // the hint that sizes under 35 are not print-tested, the one ring fit moving bore and mouth together, the refusals in plain
  // words, the kit (its file name, kit.json, its text), and back at 35.1 today's part.
  'ring-small': async (t) => {
    const { ringBoreMouth, ringSection } = await import('../src/families/accessories/holderParams.ts');
    // the hints word for word: 35 a boundary inside 23 to 40, not a limit of the item (the old fixed
    // fields' hint, "set by item Ø below 35", was read as the largest item)
    const ITEM_HINT = '23 to 40; sizes under 35 not print-tested', FIXED_HINT = 'Follows item Ø; adjustable for items Ø35 mm and up';
    let s = await t.select({ product: 'ring-holder' });
    const typeD = async (v) => { const before = (await t.state()).doneId;
      await t.page.$eval('#itemDiameter', (el, x) => { el.value = String(x); el.dispatchEvent(new Event('change')); }, v); return t.built(before); };
    for (const D of [23, 30]) {
      s = await typeD(D);
      const want = ringBoreMouth(D), r = ringSection(D);
      t.check(Math.abs(s.selection.fits.ringBore - want.bore) <= 2e-6 && Math.abs(s.selection.fits.ringMouth - want.mouth) <= 2e-6,
        `Ø${D}: the rule's bore ${want.bore} / mouth ${want.mouth} (${s.selection.fits.ringBore} / ${s.selection.fits.ringMouth})`);
      t.allOk(s, `Ring holder Ø${D}`);
      t.check(s.warnings.length === 0, `Ø${D} at the default fit: no warning (${s.warnings.join(' | ')})`);
      const f = await t.page.evaluate(() => ['ring-reach', 'ring-height', 'itemDiameter', 'ringFit'].map((id) => { const e = document.getElementById(id);
        return { v: Number(e.value), off: e.disabled, hint: e.parentElement.querySelector('small')?.textContent ?? '' }; }));
      t.check(f[0].off && f[1].off && Math.abs(f[0].v - r.reach) < 1e-3 && Math.abs(f[1].v - r.height) < 1e-3 && f[0].hint === FIXED_HINT && f[1].hint === FIXED_HINT,
        `Ø${D}: reach ${f[0].v} and height ${f[1].v} the rule's, fixed ('${f[0].hint}')`);
      t.check(f[2].hint === ITEM_HINT && Math.abs(f[3].v + .4) < 1e-9, `Ø${D}: the item hint '${f[2].hint}', the ring fit ${f[3].v}`);
      const p = s.parts['accessories/ring-holder'];
      t.check(p?.status === 'ok' && s.mating.accessories?.ok, `Ø${D}: built and its fit checks pass`);
    }
    // the one ring fit: 0.2 a side tighter moves bore and mouth together by 0.4, warned (only the rule's fit is checked below 35)
    let before = (await t.state()).doneId;
    await t.page.$eval('#ringFit', (el) => { el.value = '-0.6'; el.dispatchEvent(new Event('change')); });
    s = await t.built(before);
    const at30 = ringBoreMouth(30);
    t.check(Math.abs(s.selection.fits.ringBore - (at30.bore - .4)) < 1e-6 && Math.abs(s.selection.fits.ringMouth - (at30.mouth - .4)) < 1e-6
      && s.warnings.some((w) => /^Ring grips 0\.873 mm\/side \(over checked 0\.673 mm\)/.test(w)), `Ø30, fit -0.6: bore ${s.selection.fits.ringBore}, warnings '${s.warnings.join(' | ')}'`);
    // its file name: what it is built with
    const name = await t.page.evaluate(async () => { const r = await window.__gen.exportFile('accessories/ring-holder', 'stl'); return r.length; });
    t.check(name > 1000, 'Ø30 STL exported');
    // the refusals, in plain words
    s = await typeD(22.9);
    t.check(s.refusal === 'Item Ø22.9 mm is outside 23 to 40 mm: a smaller ring would not hold the item without friction.', `Ø22.9 refused: '${s.refusal}'`);
    s = await typeD(40.1);
    t.check(s.refusal === 'Item Ø40.1 mm is outside 23 to 40 mm: larger rings are not checked.', `Ø40.1 refused: '${s.refusal}'`);
    // back at the default Ø: the fit chosen (-0.6) kept, so 0.4 under today's bore and mouth, its fields free again; at the
    // default fit, today's part (the Node build's volume)
    s = await typeD(35.1);
    t.check(Math.abs(s.selection.fits.ringBore - 33) < 2e-6 && Math.abs(s.selection.fits.ringMouth - 26.7) < 2e-6 && !(await t.page.$eval('#ring-reach', (e) => e.disabled)),
      `back at Ø35.1, the fit -0.6 kept: bore ${s.selection.fits.ringBore}, mouth ${s.selection.fits.ringMouth}, reach free`);
    const hintOk = (h) => h.item === ITEM_HINT && h.fixed === FIXED_HINT;
    t.check(!hintOk({ item: '23 to 40', fixed: FIXED_HINT }) && !hintOk({ item: '23 to 40; below 35 not print-tested', fixed: FIXED_HINT })
      && !hintOk({ item: ITEM_HINT, fixed: 'set by item Ø below 35' }) && hintOk({ item: ITEM_HINT, fixed: FIXED_HINT }),
      'negative, a hint without the words and the old hints (35 read as a limit): caught');
  },
  // the kit at the lower limit: its file name, kit.json and its text file (the rule's height and reach, not the fields')
  'ring-small-kit': async (t) => {
    const { ringBoreMouth, ringSection } = await import('../src/families/accessories/holderParams.ts');
    const at23 = ringBoreMouth(23);
    await t.select({ product: 'ring-holder', fits: { ringItemDiameter: 23, ringBore: at23.bore, ringMouth: at23.mouth } });
    const b64 = await t.page.evaluate(() => window.__gen.kit({ mount: 'band', n: 1, covers: true, caps: true,
      items: [{ id: 'hook-j', qty: 0, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 },
        { id: 'ring-holder', qty: 1, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] }));
    const files = b64 ? unzip(Buffer.from(b64, 'base64')) : new Map();
    const meta = files.get('kit.json') ? JSON.parse(files.get('kit.json').toString('utf8')) : {};
    const text = files.get('parts-and-hardware.txt')?.toString('utf8') ?? '';
    const r23 = ringSection(23);
    t.check(files.has('1x-ring-holder-d23-r34.873-h42.455.stl') && Math.abs(meta.ring?.reach - r23.reach) < 1e-9 && Math.abs(meta.ring?.height - r23.height) < 1e-9
      && meta.parts?.some((x) => x.code === 'ring-holder' && Math.abs(x.options.ringReach - r23.reach) < 1e-9),
      `kit at Ø23: ${[...files.keys()].join(', ')}; kit.json ring ${JSON.stringify(meta.ring)}`);
    t.check(/Ring holder: item Ø23, reach 34\.873, height 42\.455 mm\. Item must rest on the ring by a shoulder or head; grip alone is not proven\. Not print-tested for items under Ø35 mm\./.test(text),
      'kit text: the small ring, its limit and "Not print-tested for items under Ø35 mm."');
    const kitSays = (x) => /Not print-tested for items under Ø35 mm\./.test(x);
    t.check(wordsIn(text).length === 0 && wordsIn(text.replace('for items under Ø35 mm.', 'below Ø35.')).includes('below Ø35'),
      `kit text at Ø23, the page check texts' collector: ${wordsIn(text).join(', ') || 'plain'}; negative, the old words put back: caught`);
    t.check(!kitSays(text.replace(' Not print-tested for items under Ø35 mm.', '')) && !kitSays(text.replace(' Not print-tested for items under Ø35 mm.', ' Not print-tested below Ø35.')),
      'negative, the words taken out, and the old words (35 read as a limit): caught');
  },
  'fits-band': async (t) => {
    let s = await t.select({ product: 'band', fits: { coverPlugCrush: 0.45 } });
    let v = t.allOk(s, 'band, cover-plug grip 0.45');
    t.check(Math.abs(v['band/band-cover'] - volumeOf('band', 'band-cover')) > 0.01, `grip 0.45: band-cover changed (${v['band/band-cover']})`);
    s = await t.select({ fits: { coverPlugCrush: 0.25, nutGrip: 0.8 } });
    v = t.allOk(s, 'band, nut grip 0.8');
    t.check(Math.abs(v['band/band-support'] - volumeOf('band', 'band-support')) > 0.01 && Object.values(s.mating).every((m) => m.ok), `nut grip 0.8: band-support changed, mating passes`);
  },
  'fits-hook-key': async (t) => {
    let s = await t.select({ product: 'hooks', fits: { dovetail: -0.25 } });
    let v = t.allOk(s, 'J hook, dovetail -0.25');
    t.check(Math.abs(v['accessories/hook-j'] - volumeOf('accessories', 'hook-j')) > 0.1 && Object.values(s.mating).every((m) => m.ok), `dovetail -0.25: hook-j changed, mating passes`);
    // the rail key: the pieces' key and socket follow it, the rail's mating checks pass
    s = await t.select({ product: 'rail', fits: { dovetail: -0.05, railKey: -0.25 } });
    v = t.allOk(s, 'rail, key -0.25');
    const keyed = ['rail-e2k', 'rail-s3e'].filter((c) => Math.abs(v[`rail/${c}`] - volumeOf('rail', c)) > 0.01);
    t.check(keyed.length > 0 && Object.values(s.mating).every((m) => m.ok),
      `key -0.25: ${keyed.map((c) => `${c} rebuilt (${v[`rail/${c}`]} vs ${volumeOf('rail', c)})`).join(', ') || 'NO piece changed'}, mating passes`);
  },
  refusal: async (t) => {
    const cases = [[{ product: 'hooks', rod: 18 }, /Dowel Ø18 mm is too thin for the hook clamp \(Ø19 to 26 mm\): the cover hits the hook when removed/],
      [{ product: 'rail', rod: 22, rail: { pitch: 40 } }, /Dowel spacing 40 mm is outside 62 to 195 mm: the rail joint would hit the next clamp/],
      [{ product: 'band', rail: { pitch: 90 }, fits: { dovetail: 0.5 } }, /Hook dovetail 0\.5 mm is outside -1\.65 to 0\.2 mm: only this range is checked/],
      [{ product: 'hooks', fits: { dovetail: -0.05 }, hook: { reach: 60 } }, /Reach 60 mm is outside 35 to 55 mm: longer hooks exceed 7 MPa root stress at 5 kg/]];
    for (const [sel, re] of cases) {
      const s = await t.select(sel), u = await t.ui();
      const card = await t.page.evaluate(() => [document.getElementById('viewer').dataset.phase, document.getElementById('overlay').textContent.replace(/\s+/g, ' ').trim()]);
      t.check(re.test(u.refusal ?? '') && Object.keys(s.parts).length === 0 && card[0] === 'refused' && /Not built/.test(card[1]),
        `refused ${JSON.stringify(sel)}: '${u.refusal}', ${Object.keys(s.parts).length} parts built, the card '${card[1]}'`);
    }
  },
  warning: async (t) => {
    let s = await t.select({ product: 'band', rod: 19.05 }), u = await t.ui();
    t.check(u.warnings.some((w) => /Use M4 × 16 bolts instead of M4 × 20: below Ø21\.5 mm, M4 × 20 hits the cover/.test(w)) && u.hardware.some((h) => /2 × ISO 4762 M4 × 16/.test(h)),
      `Ø19.05 band: warning '${u.warnings.find((w) => /M4 × 16/.test(w))}', hardware ${u.hardware.join(' | ')}`);
    t.allOk(s, 'Ø19.05 band');
    s = await t.select({ product: 'hooks', rod: 19.2 }); u = await t.ui();
    t.check(u.warnings.some((w) => /Cover clears the hook by 0\.100 mm \(below 0\.3 mm\), so it may scrape on removal; Ø19\.6 mm or thicker clears it/.test(w)), `Ø19.2 J hook: '${u.warnings.join(' | ')}'`);
    t.allOk(s, 'Ø19.2 J hook');
    s = await t.select({ product: 'band', rod: 22, fits: { coverPlugCrush: 0.6 } }); u = await t.ui();
    t.check(u.warnings.some((w) => /Cover plug grip 0\.6 mm is outside the checked 0\.1 to 0\.45 mm/.test(w)), `band grip 0.6: '${u.warnings.join(' | ')}'`);
    t.allOk(s, 'band grip 0.6 (with plug webs)');
    s = await t.select({ product: 'ring-holder', fits: { coverPlugCrush: 0.25, ringBore: 32.6 } }); u = await t.ui();
    t.check(u.warnings.some((w) => /Ring grips 1\.250 mm\/side \(over checked 0\.85 mm\): sustained strain over 0\.5 % may crack it/.test(w)), `Ring bore 32.6: '${u.warnings.join(' | ')}'`);
    s = await t.select({ product: 'hook-clamp', fits: { ringBore: 33.4 }, rod: 23 }); u = await t.ui();
    t.check(u.hardware.some((h) => /2 × ISO 4762 M4 × 35/.test(h)) && u.warnings.some((w) => /Use M4 × 35 bolts instead of M4 × 30: on a Ø23 mm dowel, M4 × 30 is too short/.test(w)), `Ø23 hook clamp: ${u.hardware.join(' | ')}; ${u.warnings.join(' | ')}`);
  },
  kit: async (t) => {
    await t.select({ product: 'band' });                                   // the kit is on only once the page's settings built and checked
    const b64 = await t.page.evaluate(() => window.__gen.kit({ mount: 'band', n: 2, covers: true, caps: true, ring: { reach: 30, height: 35 },
      items: [{ id: 'hook-j', qty: 1, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 },
        { id: 'ring-holder', qty: 1, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] }));
    t.check(!!b64, `kit zip built (${await t.page.evaluate(() => document.getElementById('kitStatus').textContent)})`);
    if (!b64) return;
    const files = unzip(Buffer.from(b64, 'base64'));
    const want = ['6x-band-support.stl', '6x-band-front.stl', '6x-band-cover.stl', '2x-band-cap.stl', '1x-hook-j-r35.stl',
      '1x-ring-holder-d35.1-r30-h35.stl', '2x-clamp-rear.stl', '2x-clamp-front.stl', '2x-hook-clamp-cover.stl', 'parts-and-hardware.txt', 'kit.json'];
    t.check(JSON.stringify([...files.keys()]) === JSON.stringify(want), `kit files: ${[...files.keys()].join(', ')}`);
    for (const [name, b] of files) if (name.endsWith('.stl')) t.check(b.length === 84 + 50 * b.readUInt32LE(80) && b.readUInt32LE(80) > 100, `kit ${name}: ${b.readUInt32LE(80)} triangles`);
    const metadata = JSON.parse(files.get('kit.json').toString('utf8'));
    t.check(metadata.ring.reach === 30 && metadata.ring.height === 35 && metadata.parts.some((p) => p.code === 'ring-holder' && p.options.ringHeight === 35), 'kit exported requested ring dimensions');
    const text = files.get('parts-and-hardware.txt')?.toString('utf8') ?? '';
    // a holder the kit takes none of is not described; the one it takes is, by its dimensions
    t.check(/Ring holder: item Ø35\.1, reach 30, height 35 mm/.test(text) && !/U holder/.test(text), 'kit list: the Ring holder described, no U holder (none in the kit)');
    for (const line of ['6 × SPAX pan head 5 × 50', '12 × ISO 4762 M4 × 20', '12 × ISO 4032 M4 nut (wall support)', '6 × fischer DuoPower 6 × 30',
      '4 × ISO 4762 M4 × 30', '4 × ISO 4032 M4 nut (hook clamp)', '2 × ISO 4762 M3 × 12', '2 × ISO 4032 M3 nut']) {
      t.check(text.includes(line), `kit list: '${line}'`);
    }
    t.check(Buffer.compare(files.get('1x-hook-j-r35.stl'), readFileSync(join(OUT, 'accessories', 'hook-j.stl'))) === 0
      || sortedHash(files.get('1x-hook-j-r35.stl')) === sortedHash(readFileSync(join(OUT, 'accessories', 'hook-j.stl'))), 'kit hook-j STL = out/accessories/hook-j.stl');
  },
  // An invalid value must refuse with its reason, leave no download of the build before it
  // enabled and never throw (Hooks + dovetail -2 threw in the offered-range step and left the old STL / STEP live)
  'invalid-input': async (t) => {
    await t.select({ product: 'hooks' });
    const enabled = () => t.page.evaluate(() => [...document.querySelectorAll('#parts button, #kitGo')].filter((b) => !b.disabled).map((b) => b.id || b.dataset.f));
    t.check((await enabled()).length >= 2, `J hook built: its downloads on (${(await enabled()).join(', ')})`);
    for (const [label, id, value, re] of [['dovetail -2', 'fit-dovetail', '-2', /Hook dovetail -2 mm is outside -1\.65 to 0\.2 mm/], ['reach empty', 'reach', '', /Reach must be a number \(35 to 55 mm\)/],
      ['grip 9', 'fit-coverPlugCrush', '9', /Cover plug grip 9 mm is outside -0\.1 to 1\.25 mm/]]) {
      await t.page.$eval('#fitsBox', (d) => { d.open = true; });
      await t.page.$eval(`#${id}`, (el, v) => { el.value = v; el.dispatchEvent(new Event('change')); }, value);
      await t.page.waitForFunction(() => !window.__gen.state().busy, { timeout: 20_000, polling: 50 });
      const u = await t.ui(), on = await enabled();
      t.check(re.test(u.refusal ?? '') && on.length === 0 && t.errors.length === 0,
        `${label}: refused '${u.refusal}', downloads and kit on: [${on.join(', ')}], page errors ${t.errors.length}`);
      await t.page.$eval(`#${id}`, (el, v) => { el.value = v; el.dispatchEvent(new Event('change')); }, id === 'reach' ? '35' : id === 'fit-dovetail' ? '-0.05' : '0.25');
      await t.page.waitForFunction(() => { const s = window.__gen.state(); return !s.busy && !s.refusal && Object.values(s.parts).every((p) => p.status === 'ok'); }, { timeout: 25_000, polling: 50 });
    }
    t.check((await enabled()).length >= 2, 'back at the defaults: built, downloads on again');
  },
  // a part leaves the page only when every mating check of its set passed (Ø22 band at grip 0.0001: its cover's rib
  // contact fails); the page says which check
  'mating-gate': async (t) => {
    const s = await t.select({ product: 'band', fits: { coverPlugCrush: 0.0001 } }), u = await t.ui();
    const on = await t.page.evaluate(() => [...document.querySelectorAll('#parts button')].filter((b) => !b.disabled).length);
    const blocked = await t.page.evaluate(() => (window.__gen.blocked ? window.__gen.blocked() : { page: 'no reason given' }));
    t.check(Object.values(s.parts).every((p) => p.status === 'ok') && s.mating.band && !s.mating.band.ok,
      `grip 0.0001: built, its mating checks fail (${s.mating.band?.failed?.[0]})`);
    t.check(on === 0 && Object.values(blocked).every((w) => /fit check failed: cover: touches the front only at its plug ribs/.test(w)),
      `grip 0.0001: no download (${on} buttons on), each blocked by '${Object.values(blocked)[0]}'`);
    t.check(/✗ Fit check failed: cover: touches the front only at its plug ribs\. Downloads and kit are off/.test(u.mating),
      `grip 0.0001: the page names the check ('${u.mating}')`);
    const err = await t.page.evaluate(() => window.__gen.exportFile('band/band-cover', 'stl').then(() => 'exported', (e) => e.message));
    t.check(/no download: fit check failed/.test(err), `grip 0.0001: the export path refuses too ('${err}')`);
  },
  // kits: whole counts only (1.5 J hooks made '1.5x-hook-j-r35.stl'), in the page and in the worker; a set whose mating
  // checks fail is never zipped
  'kit-guards': async (t) => {
    await t.select({ product: 'band' });
    const items = (q) => [{ id: 'hook-j', qty: q, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 },
      { id: 'ring-holder', qty: 0, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }];
    for (const q of [1.5, -1, 51]) {
      const zip = await t.page.evaluate((it) => window.__gen.kit({ mount: 'band', n: 1, items: it }), items(q));
      const why = await t.page.evaluate(() => document.getElementById('kitRefusal').textContent);
      t.check(zip === null && why === `J hook count must be a whole number from 0 to 50, not ${q}: limit is 50 per item.`, `kit with ${q} J hooks: refused ('${why}')`);
    }
    const direct = await t.page.evaluate((it) => window.__gen.kitDirect({ mount: 'band', n: 1, items: it }).then((n) => `zipped ${n} bytes`, (e) => e.message), items(1.5));
    t.check(/Kit refused: J hook count must be a whole number from 0 to 50, not 1\.5/.test(direct), `the worker refuses 1.5 J hooks past the page ('${direct}')`);
    await t.select({ fits: { coverPlugCrush: 0.0001 } });
    const zip = await t.page.evaluate((it) => window.__gen.kit({ mount: 'band', n: 1, covers: true, items: it }), items(0));
    const st = await t.page.evaluate(() => document.getElementById('kitStatus').textContent);
    t.check(zip === null && /fit check failed: cover: touches the front only at its plug ribs/.test(st), `a band kit at grip 0.0001: off in the page ('${st}')`);
    const w = await t.page.evaluate((it) => window.__gen.kitDirect({ mount: 'band', n: 1, covers: true, items: it }).then((n) => `zipped ${n} bytes`, (e) => e.message), items(0));
    t.check(/Kit refused: fit check failed \(Wall clamp\): cover: touches the front only at its plug ribs/.test(w), `and in the worker ('${w}')`);
  },
  // The kit once took the rod of an earlier build. After the slider moves (its input events,
  // the debounced rebuild), the kit made by the button must be of the visible settings: kit.json's rod and fits, the name
  'kit-current-settings': async (t) => {
    await t.select({ product: 'band', rod: 22 });
    let prev = (await t.state()).doneId;
    await t.page.$eval('#d', (el) => { el.value = '25.4'; el.dispatchEvent(new Event('input', { bubbles: true })); });
    await t.built(prev);
    for (const [id, v] of [['kitN', '1'], ['kitMount', 'band']]) {
      await t.page.$eval(`#${id}`, (el, x) => { el.value = x; el.dispatchEvent(new Event('change', { bubbles: true })); }, v);
    }
    await t.page.$eval('#kitItems input[data-id="hook-j"][data-f="qty"]', (el) => { el.value = '0'; el.dispatchEvent(new Event('change', { bubbles: true })); });
    await t.page.evaluate(() => {
      window.__download = null;
      HTMLAnchorElement.prototype.click = async function () {
        const b = new Uint8Array(await (await fetch(this.href)).arrayBuffer());
        let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
        window.__download = { name: this.download, base64: btoa(s) };
      };
      document.getElementById('kitGo').click();
    });
    await t.page.waitForFunction(() => window.__download || window.__gen.state().kit.status === 'error', { timeout: 25_000, polling: 100 });
    const r = await t.page.evaluate(() => ({ d: window.__download, kit: window.__gen.state().kit,
      visible: { rod: Number(document.getElementById('dnum').value),
        fits: Object.fromEntries([...document.querySelectorAll('#fits input')].map((i) => [i.id.slice(4), Number(i.value)])) } }));
    if (!r.d) { t.check(false, `no kit made: ${r.kit.error}`); return; }
    const kitJson = JSON.parse(unzip(Buffer.from(r.d.base64, 'base64')).get('kit.json').toString('utf8'));
    const fitsOk = Object.entries(r.visible.fits).every(([k, v]) => Math.abs(kitJson.fits[k] - v) < 1e-9);
    t.check(kitJson.dowel === 25.4 && r.visible.rod === 25.4 && fitsOk && /-dowels-d25\.4\.zip$/.test(r.d.name),
      `the kit after the slider: kit.json dowel ${kitJson.dowel} (visible ${r.visible.rod}), fits ${fitsOk ? 'as visible' : JSON.stringify(kitJson.fits)}, file ${r.d.name}`);
    prev = (await t.state()).doneId;
    await t.select({ fits: { coverPlugCrush: 0.45 } });
    const k2 = await t.page.evaluate(() => window.__gen.kit({}));
    const j2 = k2 && JSON.parse(unzip(Buffer.from(k2, 'base64')).get('kit.json').toString('utf8'));
    t.check(j2 && j2.fits.coverPlugCrush === 0.45 && j2.dowel === 25.4, `then a fit changed: kit.json grip ${j2?.fits?.coverPlugCrush}, dowel ${j2?.dowel}`);
  },
  // the old parts must not leave the page once a setting moves: at the slider's first input event (before its
  // debounced rebuild), and while a field is being typed in, every download, the kit and the export hook are off
  'stale-invalidation': async (t) => {
    await t.select({ product: 'band', rod: 22 });
    const during = await t.page.evaluate(async () => {
      const el = document.getElementById('d');
      el.value = '25.4'; el.dispatchEvent(new Event('input', { bubbles: true }));
      const on = [...document.querySelectorAll('#parts button, #kitGo')].filter((b) => !b.disabled).length;
      const exp = await window.__gen.exportFile('band/band-cap', 'stl').then(() => 'exported', (e) => e.message);
      return { on, exp, busy: window.__gen.state().busy, kitOff: window.__gen.kitOff ? window.__gen.kitOff() : '' };
    });
    t.check(during.on === 0 && /no download: settings changed; rebuilding/.test(during.exp) && /settings changed/.test(during.kitOff),
      `the slider's first step (busy ${during.busy}): ${during.on} downloads / kit on, export '${during.exp}', kit '${during.kitOff}'`);
    await t.page.waitForFunction(() => { const s = window.__gen.state(); return !s.busy && s.selection.rod === 25.4 && s.doneId > 0
      && Object.values(s.parts).every((p) => p.status === 'ok') && Object.keys(s.mating).length; }, { timeout: 25_000, polling: 50 });
    await t.page.waitForFunction(() => window.__gen.blocked && Object.values(window.__gen.blocked()).every((w) => w === ''), { timeout: 10_000, polling: 50 });
    const typing = await t.page.evaluate(async () => {
      document.getElementById('fitsBox').open = true;
      const el = document.getElementById('fit-coverPlugCrush');
      el.focus(); el.value = '0.3'; el.dispatchEvent(new Event('input', { bubbles: true }));
      const on = [...document.querySelectorAll('#parts button, #kitGo')].filter((b) => !b.disabled).length;
      const exp = await window.__gen.exportFile('band/band-cap', 'stl').then(() => 'exported', (e) => e.message);
      return { on, exp };
    });
    t.check(typing.on === 0 && /editing a value/.test(typing.exp), `typing in a fit field: ${typing.on} on, export '${typing.exp}'`);
  },
  // no caller can switch the kit's mating checks off: the page has no hook taking kit lines, sets or options, and kit
  // settings carrying such fields are planned and checked as any other; the kit button is off whenever the kit is
  'kit-no-bypass': async (t) => {
    const hooks = await t.page.evaluate(() => Object.keys(window.__gen));
    t.check(!hooks.includes('kitLines'), `no kit-lines hook (${hooks.join(', ')})`);
    await t.select({ product: 'band', rod: 22, fits: { coverPlugCrush: 0.0001 } });
    const smuggled = { mount: 'band', n: 1, covers: true, mating: false, global: false, options: { global: false }, lines: [],
      items: [{ id: 'hook-j', qty: 0, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 },
        { id: 'ring-holder', qty: 0, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] };
    const w = await t.page.evaluate((k) => (window.__gen.kitDirect ?? window.__gen.kitLines)(k).then((n) => `zipped ${n} bytes`, (e) => e.message), smuggled);
    t.check(/Kit refused: fit check failed \(Wall clamp\)/.test(w), `kit settings saying mating: false / global: false: still checked ('${w}')`);
    const btn = await t.page.evaluate(() => ({ disabled: document.getElementById('kitGo').disabled, why: document.getElementById('kitGo').title,
      line: document.getElementById('mating').textContent }));
    t.check(btn.disabled && /fit check failed/.test(btn.why) && /kit are off/.test(btn.line), `the kit button while its kit is off: disabled ${btn.disabled} ('${btn.why}')`);
  },
  // A kit that finishes while a field is typed in must not clear the edit (it did: with 9
  // in the grip field the old STL left through the export hook, and the kit hook gave a zip of the old grip 0.25)
  'kit-while-typing': async (t) => {
    await t.select({ product: 'band', rod: 22, fits: { coverPlugCrush: 0.25 } });
    await smallKit(t);
    await recordSaves(t);
    const early = await t.page.evaluate(() => {
      document.getElementById('fitsBox').open = true;                     // Advanced: fits (a closed box's fields take no focus)
      document.getElementById('kitGo').click();
      const el = document.getElementById('fit-coverPlugCrush');
      el.focus(); el.value = '9'; el.dispatchEvent(new Event('input', { bubbles: true }));
      return window.__gen.exportFile('band/band-cap', 'stl').then(() => 'exported', (e) => e.message);
    });
    await t.page.waitForFunction(() => window.__gen.state().kit.status !== 'building', { timeout: 25_000, polling: 50 });
    const after = await t.page.evaluate(async () => {
      const el = document.getElementById('fit-coverPlugCrush'), kit = window.__gen.state().kit;
      return { value: el.value, focused: document.activeElement === el, kit,
        exp: await window.__gen.exportFile('band/band-cap', 'stl').then(() => 'exported', (e) => e.message),
        on: [...document.querySelectorAll('#parts button, #kitGo')].filter((b) => !b.disabled).length,
        hook: await window.__gen.kit({}).then((z) => (z ? `a zip (${z.length} base64 chars)` : document.getElementById('kitStatus').textContent)) };
    });
    const got = await saves(t);
    t.check(/editing a value/.test(early), `grip 9 typed while a kit is made: export '${early}'`);
    t.check(got.length === 0 && /editing a value/.test(after.kit.error ?? ''),
      `the kit arrived: handed over ${got.map((g) => g.name).join(', ') || 'nothing'} (${after.kit.status} '${after.kit.error}')`);
    t.check(after.value === '9' && after.focused && after.on === 0 && /editing a value/.test(after.exp),
      `then, 9 still typed (focused ${after.focused}): ${after.on} downloads / kit on, export '${after.exp}'`);
    t.check(/Kit unavailable: editing a value/.test(after.hook), `the kit hook while typing: '${after.hook}'`);
  },
  // and an export asked at Ø22 that arrives after the slider moved was saved as band-cap-dowel25.4.stl with the Ø22 bytes:
  // a file is named after the settings it was made of, and handed over only while they are still the settings
  'export-while-slider': async (t) => {
    await t.select({ product: 'band', rod: 22 });
    const ref22 = await t.page.evaluate(() => window.__gen.exportFile('band/band-cap', 'stl'));
    await recordSaves(t);
    let prev = (await t.state()).doneId;
    await t.page.evaluate(() => {
      document.querySelector('#parts tr[data-key="band/band-cap"] button[data-f="stl"]').click();
      const d = document.getElementById('d'); d.value = '25.4'; d.dispatchEvent(new Event('input', { bubbles: true }));
    });
    await t.built(prev);
    await t.page.waitForFunction(() => window.__saves.length || (window.__gen.state().results ?? []).length, { timeout: 10_000, polling: 50 });
    const why = (await t.state()).results?.[0]?.why ?? '';
    const now = await t.page.evaluate(() => window.__gen.exportFile('band/band-cap', 'stl').then((b) => b, (e) => `refused: ${e.message}`));
    const got = await saves(t);
    t.check(got.length ? got.every((g) => g.name === 'band-cap-dowel25.4.stl' && g.base64 === now) : /settings changed during build/.test(why),
      `the cap's STL asked at Ø22, the slider at 25.4 before it came: ${got.length ? got.map((g) => `${g.name}, ${g.base64 === ref22 ? 'the Ø22 bytes' : g.base64 === now ? 'the Ø25.4 bytes' : 'other bytes'}`).join('; ') : `refused ('${why}')`}`);
    prev = (await t.state()).doneId;
    const hook = await t.page.evaluate(() => {
      const p = window.__gen.exportFile('band/band-cap', 'stl').then((b) => ({ b }), (e) => ({ e: e.message }));
      const d = document.getElementById('d'); d.value = '22'; d.dispatchEvent(new Event('input', { bubbles: true }));
      return p;
    });
    await t.built(prev);
    t.check(hook.e ? /settings changed during build/.test(hook.e) : hook.b === ref22,
      `the export hook asked at Ø25.4, the slider at 22 before it came: ${hook.e ? `refused ('${hook.e}')` : hook.b === ref22 ? 'the Ø22 bytes' : 'the Ø25.4 bytes'}`);
  },
  // the rule behind both, for any setting: a part's STL (the button and the hook at once) asked for, one setting changed
  // before it arrives; each must be refused with the reason, or be the file of the settings now (its name, its bytes)
  'race-export': async (t) => {
    await t.select({ product: 'band', rod: 22, fits: { coverPlugCrush: 0.25, dovetail: -0.05 } });
    await recordSaves(t);
    const cases = [
      ['the 22.225 preset', `document.querySelector('#presets button[data-d="22.225"]').click()`],
      ['a fit committed (grip 0.45)', `{ const el = document.getElementById('fit-coverPlugCrush'); el.value = '0.45'; el.dispatchEvent(new Event('change', { bubbles: true })); }`],
      ['a fit typed (dovetail -0.1, not committed)', `{ document.getElementById('fitsBox').open = true; const el = document.getElementById('fit-dovetail'); el.focus(); el.value = '-0.1'; el.dispatchEvent(new Event('input', { bubbles: true })); }`,
        `{ const el = document.getElementById('fit-dovetail'); el.value = '-0.05'; el.dispatchEvent(new Event('change', { bubbles: true })); el.blur(); }`],
      ['a kit count (2 J hooks)', `{ const el = document.querySelector('#kitItems input[data-id="hook-j"][data-f="qty"]'); el.value = '2'; el.dispatchEvent(new Event('change', { bubbles: true })); }`],
      ['the product (hooks)', `document.querySelector('input[name=product][value=hooks]').click()`],
    ];
    for (const [label, change, undo] of cases) {
      const r0 = (await t.state()).results?.length ?? 0;
      await t.page.evaluate(`(() => {
        document.querySelector('#parts tr[data-key="band/band-cover"] button[data-f="stl"]').click();
        window.__hook = window.__gen.exportFile('band/band-cover', 'stl').then((b) => ({ b }), (e) => ({ e: e.message }));
        ${change};
      })()`);
      const hook = await t.page.evaluate(() => window.__hook);
      await t.page.waitForFunction((n) => { const s = window.__gen.state(); return !s.busy && (window.__saves.length || (s.results ?? []).length > n); },
        { timeout: 20_000, polling: 50 }, r0);
      const s = await t.state(), why = s.results?.[r0]?.why ?? '';
      const now = await t.page.evaluate(() => window.__gen.exportFile('band/band-cover', 'stl').then((b) => b, (e) => `refused: ${e.message}`));
      const got = await saves(t), name = `band-cover-dowel${fmt3(s.selection.rod)}.stl`;
      const refused = (w) => /no download: (settings changed|editing a value|not built)/.test(w);
      t.check(got.length ? got.every((g) => g.name === name && g.base64 === now) : refused(why),
        `${label}, the button: ${got.length ? got.map((g) => `${g.name} ${g.base64 === now ? '(the bytes of now)' : '(OTHER bytes than now)'}`).join('; ') : `refused ('${why}')`}`);
      t.check(hook.e ? refused(hook.e) : hook.b === now, `${label}, the hook: ${hook.e ? `refused ('${hook.e}')` : hook.b === now ? 'the bytes of now' : 'OTHER bytes than now'}`);
      if (undo) { const prev = (await t.state()).doneId; await t.page.evaluate(undo); await t.built(prev); }
    }
  },
  // the same for the kit: the button's kit asked for, one setting changed before it arrives (the rod, a count, a field
  // typed in): refused with the reason, or kit.json and the name of the settings on screen now
  // Every handover of bytes passes one gate judged after its last await (app.ts
  // handover): the builder stopped during the final read of a result's bytes (Blob.arrayBuffer: the stop comes while the
  // read is under way) refuses the STL, the STEP and the kit with the stopped reason, nothing handed over, the kit saying
  // so. Negative: an outcome with bytes after the stop (the old behaviour) is caught by the same verdict.
  'stop-read-stl': (t) => stopDuringRead(t, 'stl'),
  'stop-read-step': (t) => stopDuringRead(t, 'step'),
  'stop-read-kit': (t) => stopDuringRead(t, 'kit'),
  // after a stop nothing changes the page but a reload (app.ts onMessage): a build's replies held back (a cached build's
  // 'done' among them) and delivered after the stop leave the stop's status, card, phase, build count and every control
  // as they were. Negative: the state after such a delivery under the old behaviour (the status cleared, the phase 'done') is caught.
  'stop-late-reply': async (t) => {
    await t.select({ product: 'band' });
    await t.page.evaluate(() => {
      const w = window.__builder.w; window.__deliver = w.onmessage; window.__held = [];
      w.onmessage = (e) => window.__held.push(e);
      window.__gen.select({ product: 'hooks' });
    });
    await t.page.waitForFunction(() => window.__held.some((e) => e.data.type === 'done'), { timeout: 20_000, polling: 10 });
    await t.page.evaluate(stopBuilderWith, 'stopped before the held replies');
    const before = await t.page.evaluate(pageAfterStop);
    const held = await t.page.evaluate(() => { for (const e of window.__held) window.__deliver(e); return window.__held.map((e) => e.data.type); });
    await new Promise((r) => setTimeout(r, 200));
    const after = await t.page.evaluate(pageAfterStop);
    const changed = Object.keys(before).filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k]));
    t.check(held.includes('done') && changed.length === 0 && lateReplyProblems(after).length === 0,
      `held replies (${held.join(', ')}) delivered after the stop: ${changed.length ? `changed ${changed.map((k) => `${k} '${JSON.stringify(before[k])}' -> '${JSON.stringify(after[k])}'`).join(', ')}`
        : `nothing changed: status '${after.status}', card '${after.card}', phase ${after.phase}, ${after.enabled} controls on`}`);
    const old = { ...after, status: '', phase: 'done' };                    // as the old behaviour left it
    t.check(lateReplyProblems(old).length === 2, `negative, the status cleared and the phase 'done' (the old behaviour): caught (${lateReplyProblems(old).join('; ')})`);
  },
  // A public test hook's handover gate is its last step: it reads the bytes
  // itself, then the gate, then returns, in one tick. A change made BEFORE that tick, in the final read's own resolution
  // (ahead of the hook's continuation), is refused: typing, changed settings, a stop. Controls: the same read with no
  // change hands the bytes over. Negative: an outcome with bytes after such a change is caught by the same verdict.
  // (A change queued after the gate's tick is after the handover: README "The generator page".)
  'gate-tick-export': (t) => gateTick(t, 'stl'),
  'gate-tick-kit': (t) => gateTick(t, 'kit', ['typing', 'settings']),
  'gate-tick-kit-stop': (t) => gateTick(t, 'kit', ['stop'], false),
  // Every warning of every part the kit will contain shows in the kit section, above its
  // download, following the kit's settings as the picture does (typed text included): a looser Ø23 ring, a fit outside
  // its band, a longer bolt, a cover close to the hook. (No root-stress warning can occur in the offered reach range:
  // holder_values_check.ts.) Negative: the kit's warnings taken off the page is caught.
  'kit-warnings': async (t) => {
    await t.select({ product: 'band' });
    const shown = () => t.page.evaluate(() => {
      const box = document.getElementById('kitWarnBox'), go = document.getElementById('kitGo');
      return { visible: box.checkVisibility(), above: box.getBoundingClientRect().bottom <= go.getBoundingClientRect().top + 1,
        items: [...document.querySelectorAll('#kitWarnings li')].map((li) => li.textContent) };
    });
    const set = (sel, v, ev = 'change') => t.page.$eval(sel, (e, [x, kind]) => { e.value = String(x); e.dispatchEvent(new Event(kind, { bubbles: true })); }, [v, ev]);
    const qty = (id) => `#kitItems input[data-id="${id}"][data-f="qty"]`;
    const missing = (w, want) => want.filter((re) => !(w.visible && w.above && w.items.some((x) => re.test(x)))).map(String);
    let w = await shown();
    t.check(!w.visible && w.items.length === 0, `the default kit: no warning shown (${w.items.join(' | ') || 'none'})`);
    await t.page.evaluate(() => { document.getElementById('kitBox').open = true; });
    const cases = [
      ['a looser Ø23 ring', async () => { await set(qty('ring-holder'), 1); await set('#kit-itemDiameter', 23); await set('#fit-ringBore', 22.250909); await set('#fit-ringMouth', 19.463636); },
        [/^Ring grips 0\.375 mm\/side \(below checked 0\.425 mm\)/, /^Ring mouth opens 1\.768 mm\/arm \(below checked 1\.818 mm\)/]],
      ['a dovetail outside its band', async () => { await set(qty('ring-holder'), 0); await set('#kit-itemDiameter', 35.1); await set(qty('hook-j'), 1); await set('#fit-dovetail', -1); },
        [/^Hook dovetail -1 mm is outside the checked -0\.85 to 0 mm/]],
      ['a Ø23 dowel: longer bolts', async () => { await set('#fit-dovetail', -0.05); await set('#dnum', 23); }, [/^Use M4 × 35 bolts instead of M4 × 30: on a Ø23 mm dowel/]],
      ['a Ø19.2 dowel: the cover close to the hook, shorter bolts', async () => { await set('#dnum', 19.2); },
        [/^Cover clears the hook by 0\.100 mm \(below 0\.3 mm\), so it may scrape on removal/, /^Use M4 × 16 bolts instead of M4 × 20: below Ø21\.5 mm/]],
      ['typed, not committed: Ø23 again', async () => { await t.page.$eval('#dnum', (e) => { e.focus(); e.value = '23'; e.dispatchEvent(new Event('input', { bubbles: true })); }); },
        [/^Use M4 × 35 bolts instead of M4 × 30/]],
    ];
    for (const [label, act, want] of cases) {
      await act();
      w = await shown();
      const miss = missing(w, want);
      t.check(miss.length === 0, `${label}: the kit section shows ${w.items.length ? `'${w.items.join(' | ')}'` : 'nothing'}${miss.length ? `; MISSING ${miss.join(', ')}` : ''}${w.above ? '' : '; not above the download'}`);
    }
    await t.page.evaluate(() => { document.getElementById('kitWarnings').innerHTML = ''; document.getElementById('kitWarnBox').hidden = true; });
    t.check(missing(await shown(), cases[4][2]).length === 1, 'negative, the kit\'s warnings taken off the page: caught');
  },
  // below Ø35 the ring's height and reach are the rule's: a diameter change sets
  // them (the fields fixed, showing them), the values set at Ø35 and up come back with the diameter, and a height or
  // reach forced to another value is refused with the reason, on the page and in the kit. Negative: a field showing
  // another value than the one built is caught.
  'ring-forced': async (t) => {
    const { ringSection } = await import('../src/families/accessories/holderParams.ts');
    let s = await t.select({ product: 'ring-holder', fits: { ringItemDiameter: 36, ringBore: 34.3, ringMouth: 28 }, ring: { reach: 50, height: 36 } });
    t.allOk(s, 'Ring holder Ø36, reach 50, height 36');
    const typeD = async (v) => { const before = (await t.state()).doneId;
      await t.page.$eval('#itemDiameter', (el, x) => { el.value = String(x); el.dispatchEvent(new Event('change')); }, v); return t.built(before); };
    const fields = () => t.page.evaluate(() => ['ring-reach', 'ring-height'].map((id) => ({ v: Number(document.getElementById(id).value), off: document.getElementById(id).disabled })));
    const agree = (sel, f) => Math.abs(f[0].v - sel.ring.reach) < 1e-3 && Math.abs(f[1].v - sel.ring.height) < 1e-3;
    s = await typeD(23);
    const r = ringSection(23), f = await fields();
    t.check(s.refusal === '' && Math.abs(s.selection.ring.reach - r.reach) < 1e-9 && Math.abs(s.selection.ring.height - r.height) < 1e-9 && f.every((x) => x.off) && agree(s.selection, f),
      `Ø23: height and reach set to the rule's (${s.selection.ring.height} / ${s.selection.ring.reach}), the fields fixed and showing them, nothing refused ('${s.refusal}')`);
    t.allOk(s, 'Ring holder Ø23 with the rule\'s height and reach');
    s = await t.select({ ring: { height: 37 } });
    t.check(s.refusal === 'Ring height 37 mm is not the 42.455 mm a Ø23 mm item sets: for items under Ø35 mm the item diameter sets the ring height and reach.' && !Object.keys(s.parts).length,
      `a height forced to 37 at Ø23: refused ('${s.refusal}'), nothing built`);
    s = await t.select({ ring: { reach: r.reach, height: r.height } });
    const kitText = await t.page.evaluate(async () => { const z = await window.__gen.kit({ n: 1, ring: { reach: 53.2, height: 37 },
      items: [{ id: 'hook-j', qty: 0, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 }, { id: 'ring-holder', qty: 1, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] });
      return { z, status: document.getElementById('kitStatus').textContent, refusal: document.getElementById('kitRefusal').textContent }; });
    t.check(kitText.z === null && /^Kit unavailable: Ring height 37 mm is not the 42\.455 mm a Ø23 mm item sets: for items under Ø35 mm the item diameter sets the ring height and reach\.$/.test(kitText.status),
      `the kit's height forced to 37 at Ø23: refused ('${kitText.status}')`);
    s = await typeD(36);
    const back = await fields();
    t.check(s.selection.ring.reach === 50 && s.selection.ring.height === 36 && back.every((x) => !x.off) && agree(s.selection, back) && s.refusal === '',
      `back at Ø36: the values set there come back (reach ${s.selection.ring.reach}, height ${s.selection.ring.height}), the fields free`);
    await t.page.$eval('#ring-height', (e) => { e.value = '35'; });
    t.check(!agree(s.selection, await fields()), 'negative, a field showing another value than the one built: caught');
  },
  'race-kit': async (t) => {
    await t.select({ product: 'band', rod: 22, fits: { coverPlugCrush: 0.25 } });
    await smallKit(t);
    await recordSaves(t);
    const cases = [
      ['the rod slider (25.4)', `{ const d = document.getElementById('d'); d.value = '25.4'; d.dispatchEvent(new Event('input', { bubbles: true })); }`],
      ['a kit count (1 J hook)', `{ const el = document.querySelector('#kitItems input[data-id="hook-j"][data-f="qty"]'); el.value = '1'; el.dispatchEvent(new Event('change', { bubbles: true })); }`,
        `{ const el = document.querySelector('#kitItems input[data-id="hook-j"][data-f="qty"]'); el.value = '0'; el.dispatchEvent(new Event('change', { bubbles: true })); }`],
      ['the rod count typed (2, not committed)', `{ document.getElementById('kitBox').open = true; const el = document.getElementById('kitN'); el.focus(); el.value = '2'; el.dispatchEvent(new Event('input', { bubbles: true })); }`,
        `{ const el = document.getElementById('kitN'); el.value = '1'; el.dispatchEvent(new Event('change', { bubbles: true })); el.blur(); }`],
      ['the wall clamps per dowel typed (4, not committed)', `{ const el = document.getElementById('kitPerRod'); el.focus(); el.value = '4'; el.dispatchEvent(new Event('input', { bubbles: true })); }`],
    ];
    for (const [label, change, undo] of cases) {
      const r0 = (await t.state()).results?.length ?? 0;
      await t.page.evaluate(`(() => { document.getElementById('kitGo').click(); ${change}; })()`);
      await t.page.waitForFunction((n) => { const s = window.__gen.state(); return !s.busy && s.kit.status !== 'building' && (window.__saves.length || (s.results ?? []).length > n); },
        { timeout: 25_000, polling: 50 }, r0);
      const s = await t.state(), why = s.results?.[r0]?.why ?? s.kit.error, screen = await kitOnScreen(t), got = await saves(t);
      const matches = (g) => {
        const j = JSON.parse(unzip(Buffer.from(g.base64, 'base64')).get('kit.json').toString('utf8'));
        return j.dowel === screen.rod && String(j.dowels) === screen.n && String(j.perDowel) === screen.perRod && j.mount === screen.mount
          && g.name === `dowel-wall-kit-${screen.mount}-${screen.n}-dowels-d${fmt3(screen.rod)}.zip`
          && Object.entries(screen.qty).every(([id, q]) => String(j.items.find((i) => i.id === id)?.qty ?? 0) === q)   // kit.json lists counts > 0
          && Object.entries(screen.fitFields).every(([k, v]) => Number(v) === j.fits[k]);
      };
      if (/typed/.test(label)) t.check(await t.page.evaluate(() => ['kitN', 'kitPerRod'].includes(document.activeElement?.id)), `${label}: the field still focused`);
      t.check(got.length ? got.every(matches) : /^(settings changed during build|editing a value)/.test(why),
        `${label}: ${got.length ? got.map((g) => `${g.name} ${matches(g) ? '(the settings on screen)' : '(NOT the settings on screen)'}`).join('; ') : `refused ('${why}')`}`);
      if (undo) await t.page.evaluate(undo);
    }
  },
  // Typing in a U holder field, the page's or the kit's, while its export or its kit is
  // being made: refused with the reason, nothing handed over (the button and the hook); and a non-default holder's
  // download is named after the dimensions it was made of (the snapshot's), the default keeping its plain name
  'holder-typing': async (t) => {
    const small = { pocketWidth: 40, mouthGap: 10, pocketDepth: 40, standOff: 4.7, height: 15 };
    let s = await t.select({ product: 'u-holder', rod: 22, u: small });
    t.allOk(s, 'a small U holder');
    const row = '#parts tr[data-key="accessories/u-holder"] button[data-f="stl"]';
    await recordSaves(t);
    await t.page.evaluate((b) => document.querySelector(b).click(), row);
    await t.page.waitForFunction(() => window.__saves.length || (window.__gen.state().results ?? []).length, { timeout: 15_000, polling: 50 });
    let got = await saves(t);
    t.check(got.length === 1 && got[0].name === 'u-holder-w40-m10-d40-s4.7-h15-dowel22.stl',
      `a non-default U holder's STL: ${got.map((g) => g.name).join(', ') || (await t.state()).results?.[0]?.why}`);
    await recordSaves(t);
    const r0 = (await t.state()).results?.length ?? 0;
    const hook = await t.page.evaluate((b) => {
      document.querySelector(b).click();
      const p = window.__gen.exportFile('accessories/u-holder', 'stl').then(() => 'exported', (e) => e.message);
      const el = document.getElementById('u-pocketDepth');
      el.focus(); el.value = '45'; el.dispatchEvent(new Event('input', { bubbles: true }));    // typed, not committed
      return p;
    }, row);
    await t.page.waitForFunction((n) => (window.__gen.state().results ?? []).length > n, { timeout: 15_000, polling: 50 }, r0);
    const why = (await t.state()).results?.[r0]?.why ?? '';
    got = await saves(t);
    t.check(got.length === 0 && /editing a value/.test(why) && /editing a value/.test(hook),
      `the U pocket depth typed while its STL was being made: handed over ${got.map((g) => g.name).join(', ') || 'nothing'}; the button '${why}', the hook '${hook}'`);
  },
  // the kit's U fields (their own, not the page's): one small U holder in a one-rod kit, a kit-U field typed while
  // the kit is being made (the page at the band defaults, its settings built and checked)
  'holder-kit-typing': async (t) => {
    const small = { pocketWidth: 40, mouthGap: 10, pocketDepth: 40, standOff: 4.7, height: 15 };
    let s = await t.select({ product: 'band', rod: 22 });
    let got;
    await smallKit(t);
    await t.page.evaluate((u) => {
      const set = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
      set(document.querySelector('#kitItems input[data-id="u-holder"][data-f="qty"]'), '1');
      for (const key of ['mouthGap', 'pocketWidth', 'pocketDepth', 'standOff', 'height']) set(document.getElementById(`kit-u-${key}`), String(u[key]));
    }, small);
    const plan = await t.page.evaluate(() => [...document.querySelectorAll('#kitContents .kc-file')].map((li) => li.textContent));
    t.check(plan.includes('1x-u-holder-w40-m10-d40-s4.7-h15.stl'), `the kit's U holder file: ${plan.filter((f) => /holder/.test(f)).join(', ')}`);
    await recordSaves(t);
    const r1 = (await t.state()).results?.length ?? 0;
    await t.page.evaluate(() => {
      document.getElementById('kitGo').click();
      const el = document.getElementById('kit-u-pocketDepth');
      el.closest('details').open = true;
      el.focus(); el.value = '45'; el.dispatchEvent(new Event('input', { bubbles: true }));    // typed, not committed
    });
    await t.page.waitForFunction((n) => { const s = window.__gen.state(); return s.kit.status !== 'building' && (s.results ?? []).length > n; },
      { timeout: 25_000, polling: 50 }, r1);
    s = await t.state();
    got = await saves(t);
    const off = await t.page.evaluate(() => ({ kit: window.__gen.kitOff(), focused: document.activeElement?.id, value: document.activeElement?.value }));
    t.check(got.length === 0 && /editing a value/.test(s.kit.error ?? '') && /editing a value/.test(s.results?.[r1]?.why ?? ''),
      `the kit's U pocket depth typed while the kit was being made: handed over ${got.map((g) => g.name).join(', ') || 'nothing'} (${s.kit.status} '${s.kit.error}')`);
    t.check(off.focused === 'kit-u-pocketDepth' && off.value === '45' && /editing a value/.test(off.kit),
      `then, 45 still typed (focused ${off.focused}): the kit off ('${off.kit}')`);
  },
  guard: async (t) => {
    let s = await t.select({ product: 'band', rod: 22 }, { code: 'band-cap', kind: 'two-solids' });
    const cap = s.parts['band/band-cap'];
    t.check(cap.status === 'error' && /2 solids/.test(cap.error), `two solids injected in the cap: ${cap.status}, '${cap.error}'`);
    t.check(['band-support', 'band-front', 'band-cover'].every((c) => s.parts[`band/${c}`].status === 'ok'), 'two solids: the other band parts still built');
    s = await t.select({}, { code: 'band-front', kind: 'throw' });
    const u = await t.ui();
    t.check(s.parts['band/band-front'].status === 'error' && /injected failure/.test(s.parts['band/band-front'].error) && u.statusBad && /3 of 4/.test(u.status),
      `injected throw in the front: '${s.parts['band/band-front'].error}', status '${u.status}'`);
  },
};

// ------------------------------------------------------------------------------------------------ the site's look
const SITE_FONTS = ['Instrument Serif', 'Geist Mono'];
const SITE_DIR = join(HERE, '..', '..', 'web');
/** The site's two stylesheets, in the revision folder the build names by their content (demo/serve.mjs). */
const SITE_SHEETS = /^\/r\/[0-9a-f]{16}\/(assets\/site\.css|generator\/gen\.css)$/;
/** Before a site check's page loads: every request recorded (another host's aborted, never fetched), every response that
 *  failed, and every scroll, wheel or touch listener the page adds (who, what). */
async function watchSite(page) {
  const requests = [], failed = [];
  await page.setRequestInterception(true);
  page.on('request', (r) => {
    requests.push(r.url());
    if (/^https?:\/\/127\.0\.0\.1:\d+\//.test(r.url()) || /^(data|blob):/.test(r.url())) r.continue(); else r.abort();
  });
  page.on('response', (r) => { if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`); });
  await page.evaluateOnNewDocument(() => {
    window.__listeners = [];
    const add = EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener = function (type, fn, opts) {
      if (/^(wheel|mousewheel|DOMMouseScroll|scroll|touchmove|touchstart)$/.test(type)) {
        const who = this === window ? 'window' : this === document ? 'document'
          : this.nodeName ? `${this.nodeName.toLowerCase()}${this.id ? `#${this.id}` : ''}` : 'other';
        window.__listeners.push({ who, type, passive: typeof opts === 'object' ? opts.passive ?? null : null });
      }
      return add.call(this, type, fn, opts);
    };
  });
  return { requests, failed };
}
/** What the page loads and how it draws: its stylesheets, font faces, the first font of every element with text, every
 *  colour that is not a grey, pinned elements, scroll styles, the scroll / wheel / touch listeners, its text. */
const lookOf = (page) => page.evaluate(() => {
  const grey = (v) => {
    if (!v || /^(none|auto|currentcolor|transparent)$/i.test(v)) return true;
    const all = [...v.matchAll(/rgba?\(([^)]*)\)|color\(srgb ([^)]*)\)/g)];
    if (!all.length) return !/#[0-9a-f]{3,8}\b|hsl|lab|lch|oklch/i.test(v);
    return all.every((m) => {
      const [r, g, b, a = 1] = (m[1] ?? m[2]).split(/[\s,/]+/).filter(Boolean).map(Number);
      const k = m[2] ? 255 : 1;
      return a === 0 || (Math.abs(r - g) * k <= 2 && Math.abs(g - b) * k <= 2);
    });
  };
  const PROPS = ['color', 'background-color', 'background-image', 'border-top-color', 'border-right-color', 'border-bottom-color',
    'border-left-color', 'outline-color', 'accent-color', 'caret-color', 'text-decoration-color', 'fill', 'stroke'];
  const colours = [], fonts = new Set(), pinned = [];
  const name = (el) => `${el.nodeName.toLowerCase()}${el.id ? `#${el.id}` : ''}${el.className && typeof el.className === 'string' ? `.${el.className.split(' ')[0]}` : ''}`;
  for (const el of document.querySelectorAll('html, body, body *')) {
    for (const pseudo of [null, '::before', '::after']) {
      const cs = getComputedStyle(el, pseudo);
      if (cs.display === 'none' || (pseudo && cs.content === 'none')) continue;
      for (const p of PROPS) { const v = cs.getPropertyValue(p); if (!grey(v)) colours.push(`${name(el)}${pseudo ?? ''} ${p}: ${v}`); }
      if (!pseudo && ['sticky', 'fixed'].includes(cs.position)) pinned.push(`${name(el)} ${cs.position}`);
    }
    if ([...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) || ['INPUT', 'SELECT', 'BUTTON'].includes(el.nodeName)) {
      fonts.add(getComputedStyle(el).fontFamily.split(',')[0].trim().replace(/^["']|["']$/g, ''));
    }
  }
  const scroll = ['html', 'body'].map((s) => getComputedStyle(document.querySelector(s)).scrollBehavior);
  return { sheets: [...document.styleSheets].map((x) => (x.href ? new URL(x.href).pathname : 'an inline <style>')),
    faces: [...document.fonts].map((f) => f.family.replace(/^["']|["']$/g, '')), fonts: [...fonts], colours, pinned, scroll,
    listeners: window.__listeners ?? [], text: document.body.innerText };
});
/** Everything in a look (and the page's requests) that is not the site's: problems, one line each. */
function lookProblems(look, requests, origin) {
  const out = [];
  for (const r of requests) if (!r.startsWith(origin) && !/^(data|blob):/.test(r)) out.push(`a request to another host: ${r}`);
  for (const s of look.sheets) if (!SITE_SHEETS.test(s)) out.push(`a stylesheet that is not the site's: ${s}`);
  for (const f of new Set([...look.faces, ...look.fonts])) if (!SITE_FONTS.includes(f)) out.push(`a font that is not the site's: ${f}`);
  for (const c of look.colours.slice(0, 5)) out.push(`a colour: ${c}`);
  if (/\bFig\.?\s*\d/i.test(look.text)) out.push('a "Fig." label');
  for (const p of look.pinned) out.push(`a pinned element: ${p}`);
  if (look.scroll.some((b) => b !== 'auto')) out.push(`scroll-behavior ${look.scroll.join(' / ')}`);
  for (const l of look.listeners) {
    const allowed = l.type === 'wheel' && (l.who === 'canvas' || l.who === 'div#viewer');   // the preview's own (the gate is tested)
    if (!allowed) out.push(`a ${l.type} listener on ${l.who}`);
  }
  return out;
}
/** The preview's pixels: their largest channel spread (0: grey), how many are graphite, how many paper. */
const canvasInk = (page) => page.evaluate(() => {
  const c = document.querySelector('#viewer canvas'), t = document.createElement('canvas');
  t.width = c.width; t.height = c.height;
  const x = t.getContext('2d');
  x.drawImage(c, 0, 0);
  const d = x.getImageData(0, 0, t.width, t.height).data;
  let spread = 0, ink = 0, paper = 0;
  for (let i = 0; i < d.length; i += 4) {
    spread = Math.max(spread, Math.max(d[i], d[i + 1], d[i + 2]) - Math.min(d[i], d[i + 1], d[i + 2]));
    if (d[i] < 90) ink++; else if (d[i] > 235) paper++;
  }
  return { spread, ink, paper, total: d.length / 4 };
});
/** The site's header and footer as a page shows them. */
const frameOf = (page) => page.evaluate(() => ({
  wm: document.querySelector('header.top .wm')?.textContent, nav: [...document.querySelectorAll('header.top nav a')].map((a) => a.textContent),
  footWm: document.querySelector('footer.foot .wm')?.textContent, footNav: document.querySelectorAll('footer.foot nav a').length,
  footCap: !!document.querySelector('footer.foot .cap') }));
/** Phones (360 .. 430), the Galaxy Z Fold folded (344, must not break) and open (712), tablets and the desktop. */
const WIDTHS = [[344, 882], [360, 800], [390, 844], [430, 932], [712, 823], [1024, 768], [1440, 900]];
/** At the page's current width: horizontal overflow, elements past the edges, visible text under 12 px, the preview's
 *  size. */
const layoutOf = (page) => page.evaluate(() => {
  const W = window.innerWidth, out = [];
  if (document.documentElement.scrollWidth > W) out.push(`the page is ${document.documentElement.scrollWidth} px wide in ${W}`);
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (!r.width || !r.height || cs.visibility === 'hidden' || el.closest('.sr, .skip, details:not([open]) > :not(summary)')) continue;
    if (r.right > W + 1 || r.left < -1) out.push(`${el.nodeName.toLowerCase()}${el.id ? `#${el.id}` : ''} spans ${Math.round(r.left)}..${Math.round(r.right)} in ${W}`);
    if ([...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(cs.fontSize) < 12) {
      out.push(`${el.nodeName.toLowerCase()}${el.id ? `#${el.id}` : ''} text at ${cs.fontSize}`);
    }
  }
  const v = document.getElementById('viewer')?.getBoundingClientRect();
  if (v && (v.width < Math.min(280, W - 40) || v.height < 280)) out.push(`the preview is ${Math.round(v.width)} x ${Math.round(v.height)}`);
  const wm = document.querySelector('header.top .wm')?.getBoundingClientRect(), nav = document.querySelector('header.top nav')?.getBoundingClientRect();
  if (W >= 360 && wm && nav && nav.top >= wm.bottom - 4) out.push(`the header wraps at ${W}: its nav under the wordmark`);
  return out.slice(0, 6);
});
/** The rod field at the page's current width, showing each value: those it clips. */
const rodClips = (page) => page.evaluate(() => {
  const el = document.getElementById('dnum'), was = el.value, out = [];
  for (const v of ['22.225', '19.05', '25.4', '22']) {
    el.value = v;                                                           // shown, not committed: no event
    if (el.scrollWidth > el.clientWidth + 1) out.push(`${v} (${el.scrollWidth} px in ${el.clientWidth})`);
  }
  el.value = was;
  return out;
});
/** A negative's own console errors (an aborted request, a 404) are expected: drop exactly those. */
const expected = (t, re) => { for (let i = t.errors.length - 1; i >= 0; i--) if (re.test(t.errors[i])) t.errors.splice(i, 1); };
const tick = (page) => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

Object.assign(CHECKS, {
  // the page is the site's: its stylesheet and fonts only, nothing from another host, monochrome, no "Fig." label, the
  // site's header and footer; and the same collectors catch a CDN stylesheet, a foreign font and colour, a Fig. label
  'site-look': async (t) => {
    await t.select({ product: 'band' });
    await t.page.evaluate(() => window.__gen.frame());
    const origin = new URL(t.page.url()).origin;
    const problems = lookProblems(await lookOf(t.page), t.requests, origin);
    t.check(problems.length === 0, `the generator page: the site's stylesheet and fonts only, monochrome, nothing from another host${problems.length ? `: ${problems.join('; ')}` : ''}`);
    const ink = await canvasInk(t.page);
    t.check(ink.spread <= 2 && ink.ink > 300 && ink.paper > ink.total / 3,
      `the preview: graphite on paper (channel spread ${ink.spread}, ${ink.ink} graphite and ${ink.paper} paper pixels of ${ink.total})`);
    const css = readFileSync(join(HERE, 'gen.css'), 'utf8');
    const cssWrong = [...css.matchAll(/#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)/g)].map((m) => m[0]).filter((c) => {
      const h = c.startsWith('#') ? (c.length === 4 ? [...c.slice(1)].map((x) => x + x) : [c.slice(1, 3), c.slice(3, 5), c.slice(5, 7)]).map((x) => parseInt(x, 16))
        : c.slice(c.indexOf('(') + 1, -1).split(/[\s,/]+/).slice(0, 3).map(Number);
      return !(h[0] === h[1] && h[1] === h[2]);
    });
    const cssFonts = [...css.matchAll(/font(?:-family)?\s*:[^;}]*/g)].map((m) => m[0]).filter((f) => !/var\(--(serif|mono)\)|inherit/.test(f) && /font-family/.test(f));
    t.check(!/@font-face|@import|https?:/.test(css) && cssWrong.length === 0 && cssFonts.length === 0,
      `gen.css: no font, import or URL of its own, greys only${cssWrong.length || cssFonts.length ? ` (${[...cssWrong, ...cssFonts].join(', ')})` : ''}`);
    const gen = await frameOf(t.page);
    await t.page.goto(`${origin}/`);
    const home = await frameOf(t.page);
    t.check(gen.wm === home.wm && JSON.stringify(gen.nav) === JSON.stringify(home.nav) && gen.footWm === home.footWm && gen.footNav > 0 && gen.footCap,
      `the site's header and footer: ${gen.wm} / [${gen.nav.join(', ')}] (main page [${home.nav.join(', ')}]), footer ${gen.footNav} links`);
    // negatives: each must be caught by the same collectors
    await t.page.goBack();
    await t.page.waitForFunction(() => window.__gen?.state().ready, { timeout: 20_000, polling: 50 });
    const n0 = t.requests.length;
    await t.page.evaluate(() => {
      document.head.insertAdjacentHTML('beforeend', '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">'
        + '<style>.neg{font-family:Inter,sans-serif;color:rgb(190,40,40)}</style>');
      document.querySelector('.out').insertAdjacentHTML('beforeend', '<p class="neg">Fig. 1</p>');
    });
    await new Promise((r) => setTimeout(r, 300));
    const neg = lookProblems(await lookOf(t.page), t.requests.slice(n0), origin);
    expected(t, /net::ERR_FAILED/);                                          // the aborted CDN stylesheet
    for (const [what, re] of [['the CDN stylesheet', /request to another host: https:\/\/fonts\.googleapis/], ['an inline <style>', /stylesheet that is not the site's: an inline <style>/],
      ['the Inter font', /font that is not the site's: Inter/], ['the red', /a colour: p\.neg color: rgb\(190, 40, 40\)/], ['the Fig. label', /"Fig\." label/]]) {
      t.check(neg.some((x) => re.test(x)), `negative, ${what}: caught (${neg.find((x) => re.test(x)) ?? 'MISSED'})`);
    }
  },
  // never override scrolling: nothing pinned, no page-wide scroll / wheel / touch listener; over the preview a plain wheel
  // scrolls the page and leaves the view, Ctrl + wheel zooms the view (so the wheel does reach it), a drag turns it, a
  // vertical swipe is the page's (touch-action pan-y); negatives: a wheel listener that stops scrolling, a pinned element
  'site-scroll': async (t) => {
    await t.select({ product: 'band' });
    const origin = new URL(t.page.url()).origin;
    const look = await lookOf(t.page);
    const probs = lookProblems(look, [], origin).filter((x) => /pinned|scroll-behavior|listener/.test(x));
    t.check(probs.length === 0, `nothing pinned, no smooth scroll, no page-wide scroll / wheel / touch listener (${look.listeners.map((l) => `${l.type} on ${l.who}`).join(', ') || 'none'})${probs.length ? `: ${probs.join('; ')}` : ''}`);
    const at = async () => t.page.evaluate(() => ({ y: window.scrollY, cam: window.__gen.view().camera.map((v) => Math.round(v * 1e4) / 1e4).join(',') }));
    await t.page.evaluate(() => { const v = document.getElementById('viewer').getBoundingClientRect(); window.scrollTo(0, window.scrollY + v.top - 60); });
    const box = await t.page.evaluate(() => { const r = document.querySelector('#viewer canvas').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
    const wheel = async (mods = []) => {
      for (const m of mods) await t.page.keyboard.down(m);
      await t.page.mouse.move(box.x, box.y);
      await t.page.mouse.wheel({ deltaY: 200 });
      for (const m of mods) await t.page.keyboard.up(m);
      await new Promise((r) => setTimeout(r, 400));
    };
    let a = await at();
    await wheel();
    let b = await at();
    t.check(b.y > a.y && b.cam === a.cam, `a plain wheel over the preview: the page scrolled ${a.y} -> ${b.y}, the view ${b.cam === a.cam ? 'unchanged' : 'MOVED'}`);
    await t.page.evaluate(() => { const v = document.getElementById('viewer').getBoundingClientRect(); window.scrollTo(0, window.scrollY + v.top - 60); });
    a = await at();
    await wheel(['Control']);
    b = await at();
    t.check(b.y === a.y && b.cam !== a.cam, `Ctrl + wheel over the preview: the view zoomed (${b.cam !== a.cam}), the page stayed (${a.y} -> ${b.y})`);
    a = await at();
    await t.page.mouse.move(box.x, box.y); await t.page.mouse.down(); await t.page.mouse.move(box.x + 120, box.y + 40, { steps: 6 }); await t.page.mouse.up();
    await tick(t.page);
    b = await at();
    t.check(b.cam !== a.cam && b.y === a.y, `a drag on the preview turns it (${b.cam !== a.cam}), the page stays`);
    // negatives
    await t.page.evaluate(() => {
      window.addEventListener('wheel', (e) => e.preventDefault(), { passive: false, capture: true });
      document.querySelector('.view').style.position = 'sticky';
    });
    a = await at();
    await wheel();
    b = await at();
    const neg = lookProblems(await lookOf(t.page), [], origin);
    t.check(b.y === a.y, `negative, a wheel listener stopping the scroll: the page stayed (${a.y} -> ${b.y}), so the wheel test sees it`);
    t.check(neg.some((x) => /wheel listener on window/.test(x)) && neg.some((x) => /pinned element: div\.view sticky/.test(x)),
      `negative: the wheel listener and the pinned preview are caught (${neg.filter((x) => /listener on window|pinned/.test(x)).join('; ') || 'MISSED'})`);
  },
  // on a touch phone, with real touch events (CDP): a vertical swipe over the preview scrolls the page and never turns
  // the view, not even before the browser takes the pan; a sideways swipe turns it and leaves the page; a pinch zooms
  // it. Negatives: a touch handler that moves the view on any touch move (the view moves on the vertical swipe), and
  // touch-action none on the preview (the page does not scroll)
  'site-touch': async (t) => {
    await t.page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });   // reloads
    await t.page.waitForFunction(() => window.__gen?.state().ready, { timeout: 20_000, polling: 50 });
    await t.select({ product: 'band' });
    const cdp = await t.page.createCDPSession();
    const touch = (type, points) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: points.map(([x, y], id) => ({ x, y, id })) });
    /** Until the page stops moving (a swipe's fling): its scroll the same over 250 ms, at most 3 s. */
    const settle = () => t.page.evaluate(() => new Promise((r) => {
      let last = window.scrollY, since = performance.now();
      const t0 = since, id = setInterval(() => {
        if (window.scrollY !== last) { last = window.scrollY; since = performance.now(); }
        if (performance.now() - since > 250 || performance.now() - t0 > 3000) { clearInterval(id); requestAnimationFrame(() => requestAnimationFrame(r)); }
      }, 25);
    }));
    /** Fingers from `from` to `to` (one [x, y] a finger) in steps, then lifted. */
    const gesture = async (from, to, steps = 14) => {
      await touch('touchStart', from);
      for (let i = 1; i <= steps; i++) await touch('touchMove', from.map(([x, y], k) => [x + ((to[k][0] - x) * i) / steps, y + ((to[k][1] - y) * i) / steps]));
      await touch('touchEnd', []);
      await settle();
    };
    const at = () => t.page.evaluate(() => ({ y: window.scrollY, cam: window.__gen.view().camera.map((v) => Math.round(v * 1e4) / 1e4).join(',') }));
    const dist = () => t.page.evaluate(() => { const v = window.__gen.view(); return Math.hypot(...v.camera.map((c, i) => c - v.target[i])); });
    const place = async () => {
      await settle();
      return t.page.evaluate(() => {
        const v = document.getElementById('viewer').getBoundingClientRect();
        window.scrollTo(0, Math.round(window.scrollY + v.top - 120));
        const r = document.getElementById('viewer').getBoundingClientRect();
        return [r.left + r.width / 2, r.top + Math.min(r.height / 2, 200)];
      });
    };
    let [x, y] = await place();
    let a = await at();
    await gesture([[x, y + 120]], [[x + 4, y - 140]]);                       // up, with a little drift sideways
    let b = await at();
    t.check(b.y > a.y + 50 && b.cam === a.cam, `a vertical swipe over the preview: the page scrolled ${a.y} -> ${b.y}, the view ${b.cam === a.cam ? 'still' : 'TURNED'}`);
    [x, y] = await place();
    a = await at();
    await gesture([[x - 90, y]], [[x + 90, y]]);
    b = await at();
    t.check(b.cam !== a.cam && b.y === a.y, `a sideways swipe: the view turned (${b.cam !== a.cam}), the page stayed (${a.y} -> ${b.y})`);
    const d0 = await dist();
    await gesture([[x - 30, y], [x + 30, y]], [[x - 110, y], [x + 110, y]]);
    const d1 = await dist();
    t.check(d1 < d0 * 0.8, `a pinch: the view zoomed in (distance ${d0.toFixed(1)} -> ${d1.toFixed(1)})`);
    // negatives
    await t.page.evaluate(() => window.addEventListener('pointermove', (e) => { if (e.pointerType === 'touch') document.getElementById('zoomIn').click(); }, { capture: true }));
    [x, y] = await place();
    a = await at();
    await gesture([[x, y + 120]], [[x + 4, y - 140]]);
    b = await at();
    t.check(b.cam !== a.cam, `negative, a handler moving the view on any touch move: caught (the view ${b.cam !== a.cam ? 'moved' : 'STILL'} on the vertical swipe)`);
    await t.page.evaluate(() => { document.querySelector('#viewer canvas').style.touchAction = 'none'; });
    [x, y] = await place();
    a = await at();
    await gesture([[x, y + 120]], [[x + 4, y - 140]]);
    b = await at();
    t.check(b.y === a.y, `negative, touch-action none: caught (the page ${b.y === a.y ? 'did not scroll' : `SCROLLED ${a.y} -> ${b.y}`})`);
    await cdp.detach();
  },
  // from the Fold folded to the desktop: no horizontal overflow, nothing past the edges, text >= 12 px, the preview a usable
  // size, on the generator page (built, a warning showing) and the main page; negative: a too-wide element
  'site-layout': async (t) => {
    const origin = new URL(t.page.url()).origin;
    for (const [w, h] of WIDTHS) {                                           // the band's rod field, at its widest values
      await t.page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
      await tick(t.page);
      const c = await rodClips(t.page);
      t.check(c.length === 0, `the rod field at ${w}: ${c.length ? `clips ${c.join(', ')}` : 'shows 22.225, 19.05, 25.4, 22 whole'}`);
    }
    await t.page.evaluate(() => { document.getElementById('dnum').style.width = '2.5ch'; });
    const narrow = await rodClips(t.page);
    t.check(narrow.some((x) => /^22\.225/.test(x)), `negative, a 2.5ch rod field: caught (clips ${narrow.join(', ') || 'MISSED'})`);
    await t.page.evaluate(() => { document.getElementById('dnum').style.width = ''; });
    await t.select({ product: 'hooks', rod: 19.2 });
    for (const [w, h] of WIDTHS) {
      await t.page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
      await tick(t.page);
      const p = await layoutOf(t.page);
      t.check(p.length === 0, `generator page at ${w} x ${h}: ${p.length ? p.join('; ') : 'fits'}`);
    }
    await t.page.evaluate(() => document.querySelector('.out').insertAdjacentHTML('beforeend', '<div id="neg" style="width:2000px;height:20px"></div>'));
    const neg = await layoutOf(t.page);
    t.check(neg.some((x) => /div#neg spans|the page is/.test(x)), `negative, a 2000 px element: caught (${neg[0] ?? 'MISSED'})`);
    await t.page.evaluate(() => { document.getElementById('neg').remove(); document.querySelector('header.top nav').insertAdjacentHTML('afterbegin', '<a id="negnav" href="./">A much longer menu item</a>'); });
    await t.page.setViewport({ width: 390, height: 844, deviceScaleFactor: 1 });
    await tick(t.page);
    const negHead = await layoutOf(t.page);
    t.check(negHead.some((x) => /the header wraps at 390/.test(x)), `negative, a long header item at 390: caught (${negHead.find((x) => /header/.test(x)) ?? 'MISSED'})`);
    await t.page.goto(`${origin}/`);
    for (const [w, h] of WIDTHS) {
      await t.page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
      await tick(t.page);
      const p = (await layoutOf(t.page)).filter((x) => !/text at/.test(x));       // the main page's own type is its own business
      t.check(p.length === 0, `main page at ${w} x ${h}: ${p.length ? p.join('; ') : 'fits'}`);
    }
  },
  // the main page's way in (a section and the footer) reaches the generator page, and it starts; every local file both
  // pages ask for is there (the drawings, the fonts, the stylesheets); negative: a broken link is caught
  'site-link': async (t) => {
    const origin = new URL(t.page.url()).origin;
    await t.page.goto(`${origin}/`);
    const links = await t.page.evaluate(() => [...document.querySelectorAll('a[href]')].filter((a) => new URL(a.href).pathname === '/generator/')
      .map((a) => (a.closest('footer') ? 'footer' : a.closest('header') ? 'header' : a.closest('main') ? 'main' : 'elsewhere')));
    t.check(links.includes('header') && links.includes('main') && links.includes('footer'), `the main page links the generator: ${links.join(', ') || 'NO LINK'}`);
    const dead = () => t.page.evaluate(() => [...document.querySelectorAll('a[href]')].filter((a) => {
      const h = a.getAttribute('href');
      return h === '#' || h === '' || (h.startsWith('#') && !document.getElementById(h.slice(1)));
    }).map((a) => `'${a.textContent.trim()}' -> '${a.getAttribute('href')}'`));
    let d = await dead();
    t.check(d.length === 0, `the main page: no dead link (${d.join(', ') || 'every in-page link has its target'})`);
    await t.page.evaluate(() => document.querySelector('footer nav').insertAdjacentHTML('beforeend', '<a id="negdead" href="#">Files</a>'));
    d = await dead();
    t.check(d.some((x) => /'Files' -> '#'/.test(x)), `negative, a placeholder link: caught (${d.join(', ') || 'MISSED'})`);
    await t.page.evaluate(() => document.getElementById('negdead').remove());
    const follow = async () => {
      await Promise.all([t.page.waitForNavigation({ timeout: 20_000 }), t.page.evaluate(() => [...document.querySelectorAll('main a[href]')]
        .find((a) => /generat/.test(a.getAttribute('href'))).click())]);
      if (!(await t.page.evaluate(() => !!window.__gen))) return 'not there';  // module scripts have run by the load event
      return t.page.waitForFunction(() => window.__gen.state().ready || window.__gen.state().fatal, { timeout: 20_000, polling: 50 })
        .then(() => t.page.evaluate(() => (window.__gen.state().fatal ? `failed: ${window.__gen.state().fatal}` : 'ready')), () => 'never started');
    };
    const started = await follow();
    t.check(new URL(t.page.url()).pathname === '/generator/' && started === 'ready', `the main page's link: ${new URL(t.page.url()).pathname}, the generator ${started}`);
    const refs = async () => t.page.evaluate(async () => {
      const urls = new Set();
      for (const el of document.querySelectorAll('[src], [href], [srcset]')) {
        for (const a of ['src', 'href']) if (el.getAttribute(a)) urls.add(new URL(el.getAttribute(a), location.href).href);
        for (const part of (el.getAttribute('srcset') ?? '').split(',')) if (part.trim()) urls.add(new URL(part.trim().split(/\s+/)[0], location.href).href);
      }
      for (const n of document.querySelectorAll('noscript')) for (const m of n.textContent.matchAll(/(?:src|srcset)="([^"\s]+)/g)) urls.add(new URL(m[1], location.href).href);
      const bad = [];
      for (const u of urls) {
        if (!u.startsWith(location.origin) || /^data:/.test(u)) continue;
        const r = await fetch(u.split('#')[0]);
        if (!r.ok) bad.push(`${r.status} ${new URL(u).pathname}`);
      }
      return { n: urls.size, bad };
    });
    let r = await refs();
    t.check(r.bad.length === 0, `the generator page: ${r.n} references, ${r.bad.length ? r.bad.join(', ') : 'all there'}`);
    d = await dead();
    const own = await t.page.evaluate(() => document.querySelector('header.top nav a[aria-current="page"]')?.textContent);
    t.check(d.length === 0 && own === 'Generator', `the generator page: no dead link (${d.join(', ') || 'none'}), its header marks Generator as the page (${own})`);
    await t.page.goto(`${origin}/`);
    r = await refs();
    t.check(r.bad.length === 0, `the main page: ${r.n} references, ${r.bad.length ? r.bad.join(', ') : 'all there'}`);
    t.check(t.failed.length === 0, `no failed response: ${t.failed.join(', ') || 'none'}`);
    await t.page.evaluate(() => { for (const a of document.querySelectorAll('main a[href]')) if (/generat/.test(a.getAttribute('href'))) a.setAttribute('href', 'generatr/'); });
    const broken = await follow();
    t.check(broken !== 'ready', `negative, the link broken: caught (the generator ${broken} at ${new URL(t.page.url()).pathname})`);
    t.failed.splice(0);                                                      // the negative's own 404
    expected(t, /404/);
  },
});
// ------------------------------------------------------------------------------------------------ the maintainer's feedback
/** The loader's first sign: at most this long from the click to the frame that shows it (about 100 ms). */
const LOADING_MS = 100;
/** In the page: from every click on, its first two frames: the loader shown, its text, the viewer's state, the parts on
 *  screen and where the parts table, the hardware, the first download button and the kit button are. */
const probeClicks = (page) => page.evaluate(() => {
  window.__probes = [];
  // the loader (design 2b): its veil (with the card, or the refusal) or its pill, as the visitor sees them
  const strip = document.getElementById('overlay'), quick = document.querySelector('.d2b-quick'), viewer = document.getElementById('viewer');
  const visible = (el) => { const cs = getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden' && Number(cs.opacity) > 0; };
  const shown = () => (/has-veil|has-card|is-refused/.test(viewer.className) && visible(strip)) || visible(quick);
  const card = () => /has-card|is-refused/.test(viewer.className) && visible(strip) && getComputedStyle(strip.querySelector('.d2b-frame')).display !== 'none';
  const rect = (el) => (el ? Math.round(el.getBoundingClientRect().top + window.scrollY) : null);
  window.__layout = () => ({ table: rect(document.querySelector('table.parts')), hardware: rect(document.getElementById('hardware')),
    button: rect(document.querySelector('#parts button')), kit: rect(document.getElementById('kitGo')) });
  window.__sample = (t0) => ({ t: performance.now() - t0, shown: shown(), card: card(), text: (visible(quick) ? quick : strip).textContent.trim(),
    cls: viewer.className, phase: viewer.dataset.phase,
    parts: window.__gen.view().parts, layout: window.__layout(), active: document.querySelectorAll('#parts tr.is-active-row').length,
    anim: [...document.querySelectorAll('.d2b-work-box, .d2b-ribbon, .d2b-strokes i, .d2b-perimeter rect, .d2b-ledger li.is-active')]
      .filter((el) => el.getClientRects().length).map((el) => getComputedStyle(el).animationName),
    ledgerActive: [...document.querySelectorAll('.d2b-ledger li.is-active')].map((li) => ({ bar: /inset/.test(getComputedStyle(li).boxShadow), tag: li.textContent })),
    canvasTransition: getComputedStyle(document.querySelector('#viewer canvas')).transitionDuration });
  document.addEventListener('click', () => {                                 // capture: before the page's own handlers
    const t0 = performance.now(), probe = { frames: [] };
    window.__probes.push(probe);
    // every frame until the loader shows (or the build is done), at most 30 frames
    const tick = () => { const f = window.__sample(t0); probe.frames.push(f);
      const done = !window.__gen.state().busy && !window.__gen.state().loading && probe.frames.length > 1;
      if (!f.shown && !done && probe.frames.length < 30) requestAnimationFrame(tick); else probe.end = true; };
    requestAnimationFrame(tick);
  }, true);
});
/** The last click's frames up to the one that shows the loader (that one last; waits for them). */
const lastProbe = (page) => page.waitForFunction(() => window.__probes.at(-1)?.end, { timeout: 5_000, polling: 10 })
  .then(() => page.evaluate(() => [window.__probes.at(-1).frames.at(-1), window.__probes.at(-1).frames]));
/** Problems of a click's sign (the first frame that shows the loader): later than LOADING_MS, no loader, the viewer not
 *  loading, parts of `old` still drawn as current. */
const firstFrameProblems = (f, old = []) => [
  ...(f.t > LOADING_MS ? [`the loader came ${Math.round(f.t)} ms after the click`] : []),
  ...(!f.shown ? ['the loader is not shown'] : []),
  ...(!/is-loading/.test(f.cls) ? [`the viewer is not loading (${f.cls})`] : []),
  ...f.parts.filter((p) => old.includes(p.key) && !p.stale).map((p) => `${p.key} still drawn as current`)];
/** Problems once the build is done: the loader still shown or the viewer still loading, the drawing not in full ink. */
const doneProblems = (page) => page.evaluate(async () => {
  await new Promise((r) => setTimeout(r, 400));                             // the ink's .28 s transition
  const s = window.__sample(performance.now()), out = [];
  if (s.shown) out.push(`the loader still shows '${s.text}'`);
  if (/is-loading|is-unchecked/.test(s.cls)) out.push(`the viewer is still ${s.cls}`);
  const o = getComputedStyle(document.querySelector('#viewer canvas')).opacity;
  if (o !== '1') out.push(`the drawing at opacity ${o}, not in full ink`);
  return out;
});
const moved = (a, b) => Object.keys(a).filter((k) => a[k] !== null && Math.abs(a[k] - b[k]) > 1).map((k) => `${k} ${a[k]} -> ${b[k]}`);
const clickProduct = (t, id) => t.page.click(`#products label:has(input[value="${id}"])`);
const doneAfter = (t, prev) => t.page.waitForFunction((p) => { const s = window.__gen.state(); return s.fatal || (!s.busy && s.doneId > p && !s.loading); },
  { timeout: 25_000, polling: 20 }, prev);

/** The words a visitor must not meet (project terms; the maintainer's name), no exclamation mark, and
 *  the Ring holder's 35 mm boundary said as if it were a limit of the item ("set by item Ø below 35" was read
 *  as the largest item; 35 is a boundary inside 23 to 40, said "items under Ø35 mm", "Ø35 mm and up"). */
const PROJECT_WORDS = /\b(mating|sweeps?|parity|XOR|CAD|datum|snapshots?|kernel|OCCT|famil(?:y|ies)|specimens?|coupons?|calibrat\w*|qualifi\w*|option [A-C]|Rail C|Frame A|Andrey|rods?|pitch|saddles?|Rail piece [ES]\d+[EK])\b|\bbelow Ø?35\b|!/gi;
const wordsIn = (text) => [...new Set([...text.matchAll(PROJECT_WORDS)].map((m) => m[0]))];
/** Everything a visitor can read on the page now: the text, closed details too, titles, alt text, labels, the title. */
const visibleText = (page) => page.evaluate(() => {
  const out = [document.title, document.querySelector('meta[name=description]')?.content ?? '', document.body.innerText];
  for (const d of document.querySelectorAll('details, #kitContents, #kitWall')) out.push(d.textContent);
  for (const el of document.querySelectorAll('[title], [alt], [aria-label], [placeholder]')) {
    for (const a of ['title', 'alt', 'aria-label', 'placeholder']) if (el.getAttribute(a)) out.push(el.getAttribute(a));
  }
  return out.join('\n');
});
// The maintainer's name, the login name and home folder of the machine that built it, or any absolute home path
// (a build from another folder once carried the dependency cache's path), in a file's name or bytes:
// demo/names.mjs (nameProblem, named, filesUnder), shared with the static scan the deploy workflow runs on dist/.

Object.assign(CHECKS, {
  // the loader shows within a frame of a real click, the parts before stop looking current, the parts come as
  // an underdrawing and the part in hand is marked, a pick during a build stops it, the loader goes and the drawing is
  // inked once the build passed, the table, hardware and buttons keep their place, reduced motion stops the animations
  loading: async (t) => {
    await t.select({ product: 'band' });
    await probeClicks(t.page);
    let p = await doneProblems(t.page);
    t.check(p.length === 0, `the band built: ${p.join('; ') || 'no loader, the drawing in full ink'}`);
    // a product picked with a real click
    let prev = (await t.state()).doneId;
    await t.page.evaluate(() => {                                        // every frame until the build after the click is done
      window.__during = { active: 0, under: 0 };
      let seen = false;
      const tick = () => {
        const s = window.__sample(0), g = window.__gen.state(), on = g.busy || !!g.loading;
        if (s.active) window.__during.active++;
        if (/is-loading/.test(s.cls) && s.parts.some((x) => !x.stale)) window.__during.under++;
        seen ||= on;
        if (!seen || on) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    await clickProduct(t, 'hooks');
    const [first, frames] = await lastProbe(t.page);
    p = firstFrameProblems(first, ['band/band-support', 'band/band-front', 'band/band-cover', 'band/band-cap']);
    const gone = frames[0].parts.every((x) => !x.key.startsWith('band/'));
    t.check(p.length === 0 && gone && /Updating/.test(first.text), `Hooks clicked: the band gone from the first frame (${gone}), the loader after ${Math.round(first.t)} ms ('${first.text}')${p.length ? `: ${p.join('; ')}` : ''}`);
    await doneAfter(t, prev);
    const during = await t.page.evaluate(() => window.__during), after = await t.page.evaluate(() => window.__layout());
    t.check(during.active > 0 && during.under > 0, `while it was made: the part in hand marked in the table (${during.active} frames), parts drawn as an underdrawing (${during.under} frames)`);
    const shift = moved(first.layout, after);
    t.check(shift.length === 0, `the parts table, hardware and buttons kept their place: ${shift.join(', ') || JSON.stringify(after)}`);
    p = await doneProblems(t.page);
    t.check(p.length === 0, `Hooks built: ${p.join('; ') || 'the loader gone, the drawing in full ink'}`);
    // a setting of the same product: the parts on screen turn faint at once, their new shapes replace them
    prev = (await t.state()).doneId;
    await t.page.click('#kinds button[data-kind="horn"]');
    const [horn] = await lastProbe(t.page);
    t.check(horn.shown && horn.parts.length > 0 && horn.parts.every((x) => x.stale) && horn.t <= LOADING_MS,
      `the Horn picked: after ${Math.round(horn.t)} ms '${horn.text}', ${horn.parts.filter((x) => x.stale).length} of ${horn.parts.length} parts faint`);
    await doneAfter(t, prev);
    const fresh = await t.page.evaluate(() => window.__gen.view().parts);
    t.check(fresh.length > 0 && fresh.every((x) => !x.stale) && fresh.some((x) => x.key === 'accessories/hook-horn'), `the Horn built: ${fresh.map((x) => `${x.key}${x.stale ? ' (faint)' : ''}`).join(', ')}`);
    // a pick during a build: the build in hand stops, the new one shows at once and is made
    prev = (await t.state()).doneId;
    await clickProduct(t, 'u-holder');
    await t.page.waitForFunction(() => window.__gen.state().busy, { timeout: 5_000, polling: 10 });
    await new Promise((r) => setTimeout(r, 150));
    await clickProduct(t, 'band');
    const [back] = await lastProbe(t.page);
    p = firstFrameProblems(back, ['accessories/u-holder', 'accessories/hook-horn']);
    t.check(p.length === 0, `the Wall clamp clicked while the U holder was made: after ${Math.round(back.t)} ms '${back.text}'${p.length ? `: ${p.join('; ')}` : ''}`);
    await doneAfter(t, prev);
    const s = await t.state();
    t.check(s.selection.product === 'band' && Object.keys(s.parts).every((k) => k.startsWith('band/')) && Object.values(s.parts).every((x) => x.status === 'ok')
      && Object.values(s.mating).every((m) => m.ok), `then the Wall clamp is made: ${Object.entries(s.parts).map(([k, x]) => `${k} ${x.status}`).join(', ')}`);
    // reduced motion: no animation, no transition, and the step in hand still marked (its bar, its tag); without it the
    // same collector sees the motion
    const cardSample = async () => { await t.page.waitForFunction(() => /has-card/.test(document.getElementById('viewer').className), { timeout: 5_000, polling: 10 });
      return t.page.evaluate(() => window.__sample(0)); };
    await t.page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
    prev = (await t.state()).doneId;
    await clickProduct(t, 'ring-holder');
    const still = await cardSample();
    t.check(still.anim.length > 3 && still.anim.every((a) => a === 'none') && still.canvasTransition === '0s'
      && still.ledgerActive.length === 1 && still.ledgerActive[0].bar && /working/.test(still.ledgerActive[0].tag),
      `reduced motion: the card's animations ${[...new Set(still.anim)].join(', ')}, the drawing's transition ${still.canvasTransition}; the step in hand marked: ${JSON.stringify(still.ledgerActive)}`);
    await doneAfter(t, prev);
    await t.page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'no-preference' }]);
    prev = (await t.state()).doneId;
    await clickProduct(t, 'hook-clamp');
    const moving = await cardSample();
    t.check(moving.anim.filter((a) => a !== 'none').length >= 4 && moving.canvasTransition !== '0s',
      `with motion: the ribbon, the strokes, the frame and the step in hand move (${[...new Set(moving.anim)].join(', ')}), so the collector does see motion`);
    await doneAfter(t, prev);
    // negatives: the loader hidden, the loader left after the build, a block pushed in above the table
    await t.page.evaluate(() => document.head.insertAdjacentHTML('beforeend', '<style id="neg">#overlay,.d2b-quick{display:none!important}</style>'));
    prev = (await t.state()).doneId;
    await clickProduct(t, 'band');
    const [hidden] = await lastProbe(t.page);
    t.check(firstFrameProblems(hidden).includes('the loader is not shown'), `negative, the loader hidden: caught (${firstFrameProblems(hidden).join('; ') || 'MISSED'})`);
    await doneAfter(t, prev);
    await t.page.evaluate(() => { document.getElementById('neg').remove(); document.getElementById('viewer').classList.add('is-loading', 'has-veil', 'has-card'); });
    p = await doneProblems(t.page);
    t.check(p.some((x) => /the loader still shows/.test(x)) && p.some((x) => /not in full ink/.test(x)), `negative, the loader left after the build: caught (${p.join('; ') || 'MISSED'})`);
    const a = await t.page.evaluate(() => window.__layout());
    await t.page.evaluate(() => document.querySelector('table.parts').insertAdjacentHTML('beforebegin', '<div style="height:40px"></div>'));
    const pushed = moved(a, await t.page.evaluate(() => window.__layout()));
    t.check(pushed.some((x) => /^table/.test(x)), `negative, a block pushed in above the table: caught (${pushed.join(', ') || 'MISSED'})`);
  },
  // none of the project's words, the maintainer's name or an exclamation mark in what a visitor reads
  texts: async (t) => {
    const seen = [];
    const look = async (label) => { const w = wordsIn(await visibleText(t.page)); seen.push(...w.map((x) => `${label}: '${x}'`)); };
    for (const product of ['band', 'rail', 'hook-clamp', 'hooks', 'ring-holder', 'u-holder']) {
      await t.page.evaluate((x) => window.__gen.select({ product: x }), product);       // the page and its loader, at once
      await t.page.evaluate(() => document.getElementById('fitsBox').open = true);
      await look(product);
    }
    await t.select({ product: 'band' });                                    // built: the fit line, the buttons' reasons gone
    await look('band built');
    for (const [label, sel] of [['warning: Ø19.2 hook', { product: 'hooks', rod: 19.2 }], ['warning: grip 0.6', { product: 'band', rod: 22, fits: { coverPlugCrush: 0.6 } }],
      ['warning: ring bore 32.6', { product: 'ring-holder', fits: { coverPlugCrush: 0.25, ringBore: 32.6 } }], ['warning: Ø23 hook clamp', { product: 'hook-clamp', rod: 23, fits: { ringBore: 33.4 } }],
      ['warning: Ø19.05 band', { product: 'band', rod: 19.05 }], ['refusal: pitch 40', { product: 'rail', rod: 22, rail: { pitch: 40 } }],
      ['refusal: Ø18 hook', { product: 'hooks', rod: 18, rail: { pitch: 90 } }], ['refusal: dovetail 0.5', { product: 'band', rod: 22, fits: { dovetail: 0.5 } }],
      ['refusal: reach 60', { product: 'hooks', fits: { dovetail: -0.05 }, hook: { reach: 60 } }], ['refusal: U mouth 60', { product: 'u-holder', hook: { reach: 35 }, u: { mouthGap: 60 } }],
      ['refusal: ring height 1', { product: 'ring-holder', u: { mouthGap: 40 }, ring: { height: 1 } }]]) {
      await t.page.evaluate((x) => window.__gen.select(x), sel);
      await look(label);
    }
    await t.select({ product: 'band', rod: 22, ring: { height: 37 }, fits: { coverPlugCrush: 0.0001 } });
    await look('a fit check failing');
    await t.page.evaluate(() => { const el = document.getElementById('fit-dovetail'); el.focus(); el.value = '-0.1'; el.dispatchEvent(new Event('input', { bubbles: true })); });
    await look('a value being typed');
    await t.page.evaluate(() => { const el = document.getElementById('fit-dovetail'); el.value = '-0.05'; el.dispatchEvent(new Event('change', { bubbles: true })); el.blur(); });
    await t.select({ fits: { coverPlugCrush: 0.25 } });
    const zip = await t.page.evaluate(() => window.__gen.kit({ mount: 'band', n: 1, items: [{ id: 'hook-j', qty: 1, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 },
      { id: 'hook-soft', qty: 0, reach: 35 }, { id: 'ring-holder', qty: 1, reach: 35 }, { id: 'u-holder', qty: 1, reach: 35 }] }));
    const zfiles = zip ? unzip(Buffer.from(zip, 'base64')) : new Map();
    const list = zip ? zfiles.get('parts-and-hardware.txt').toString('utf8') : '';
    seen.push(...wordsIn(list).map((x) => `the kit's text file: '${x}'`));
    const keys = (o) => (o && typeof o === 'object' ? Object.entries(o).flatMap(([k, v]) => [k, ...keys(v)]) : []);
    // kit.json's keys are data names (code, options, ...); they need only say dowel, not rod
    if (zip) seen.push(...keys(JSON.parse(zfiles.get('kit.json').toString('utf8'))).filter((k) => /rod/i.test(k)).map((x) => `kit.json's key '${x}'`));
    await look('the kit made');
    await t.page.evaluate(() => window.__gen.kit({ mount: 'rail', pitch: 40 }));
    await look('a kit refused');
    // the Ring holder for an item under Ø35: the fixed fields' hint and the item's hint, on the page and in the kit
    // section, each saying 35 as a boundary inside 23 to 40 (the Ø23 kit's text file: ring-small-kit, by the same collector)
    const { ringBoreMouth } = await import('../src/families/accessories/holderParams.ts');
    const at23 = ringBoreMouth(23);
    await t.page.evaluate((x) => window.__gen.select(x), { product: 'ring-holder', fits: { ringItemDiameter: 23, ringBore: at23.bore, ringMouth: at23.mouth } });
    const said23 = await t.page.evaluate(() => ['ring-reach', 'ring-height', 'itemDiameter', 'kit-ring-reach', 'kit-ring-height', 'kit-itemDiameter']
      .map((id) => document.getElementById(id)?.parentElement.querySelector('small')?.textContent ?? ''));
    await look('the Ring holder at Ø23');
    t.check(!!list && seen.length === 0, `what a visitor reads, 6 products, 5 warnings, 6 refusals, a failing check, a value typed, the kit and its text file, the Ring holder at Ø23: ${seen.join(', ') || 'plain'}`);
    t.check(said23.filter((h) => h === 'Follows item Ø; adjustable for items Ø35 mm and up').length === 4 && /^23 to 40; sizes under 35 not print-tested$/.test(said23[2])
      && /^23 to 40 \(shared with Ring holder above\); sizes under 35 not print-tested$/.test(said23[5]), `the Ring holder at Ø23, read above: its hints '${[...new Set(said23)].join("' / '")}'`);
    // negative: the old words, as the fixed fields' and the item's hints and in the kit's text line, caught by the same collectors
    await t.page.evaluate(() => { for (const id of ['ring-reach', 'kit-ring-height']) document.getElementById(id).parentElement.querySelector('small').textContent = 'set by item Ø below 35';
      document.getElementById('itemDiameter').parentElement.querySelector('small').textContent = '23 to 40; below 35 not print-tested'; });
    const old23 = wordsIn(await visibleText(t.page)), oldKit = wordsIn('Ring holder: item Ø23, reach 34.873, height 42.455 mm. Item must rest on the ring by a shoulder or head; grip alone is not proven. Not print-tested below Ø35.');
    t.check(old23.includes('below 35') && oldKit.includes('below Ø35'), `negative, 35 said as a limit ('set by item Ø below 35' as a field hint, 'Not print-tested below Ø35.' in the kit): caught (page ${old23.join(', ') || 'MISSED'}; kit ${oldKit.join(', ') || 'MISSED'})`);
    // negatives: the same collectors
    await t.page.evaluate(() => document.querySelector('.out').insertAdjacentHTML('beforeend', '<p>31 mating checks pass (band: the sweep\'s checks); Rod Ø22</p>'));
    const neg = wordsIn(await visibleText(t.page)), negKit = wordsIn(`${list}Print the calibration coupons! 5 rods`);
    t.check(neg.includes('mating') && neg.includes('sweep') && neg.includes('Rod') && negKit.includes('calibration') && negKit.includes('!') && negKit.includes('rods'),
      `negative, project words put in: caught (page ${neg.join(', ') || 'MISSED'}; kit ${negKit.join(', ') || 'MISSED'})`);
  },
  // the maintainer's name nowhere a visitor can see or download
  names: async (t) => {
    const files = filesUnder(demo.outDir);
    const hits = files.map((f) => [f.slice(demo.outDir.length), nameProblem(f.slice(demo.outDir.length), readFileSync(f))]).filter(([, w]) => w);
    t.check(files.length > 20 && hits.length === 0, `the built site: ${files.length} files${hits.length ? `, ${hits.map(([f, w]) => `'${w}' in ${f}`).join(', ')}` : ', no name, no home path'}`);
    // the same site built from a copy of the generator in another folder, from another working directory: the same bytes
    const here = dirname(HERE), away = mkdtempSync(join(realpathSync(tmpdir()), 'dowel-elsewhere-')), out = join(away, 'site');   // its own cache too
    try {
      for (const d of ['demo', 'src']) cpSync(join(here, d), join(away, 'proj', 'generator', d), { recursive: true, filter: (f) => !/\/reports(\/|$)/.test(f) });
      cpSync(join(here, 'deps.mjs'), join(away, 'proj', 'generator', 'deps.mjs'));
      execFileSync(process.execPath, ['--import', './deps.mjs', '--input-type=module', '-e',
        `const { buildSite } = await import('./demo/serve.mjs'); await buildSite(${JSON.stringify(out)}, { cache: ${JSON.stringify(join(away, 'cache'))} });`],
        { cwd: join(away, 'proj', 'generator'), env: { ...process.env, DOWEL_SITE: SITE_DIR }, stdio: 'pipe', timeout: 20_000 });
      const theirs = filesUnder(out), differ = theirs.filter((f) => !existsSync(join(demo.outDir, f.slice(out.length))) || !readFileSync(f).equals(readFileSync(join(demo.outDir, f.slice(out.length)))));
      const far = theirs.map((f) => [f.slice(out.length), nameProblem(f.slice(out.length), readFileSync(f))]).filter(([, w]) => w);
      t.check(theirs.length === files.length && differ.length === 0 && far.length === 0,
        `built from ${away}: ${theirs.length} files, ${differ.length ? `differ: ${differ.map((f) => f.slice(out.length)).join(', ')}` : 'byte for byte the same'}${far.length ? `; ${far.map(([f, w]) => `'${w}' in ${f}`).join(', ')}` : ''}`);
    } finally { rmSync(away, { recursive: true, force: true }); }                // the check's own folder
    await t.select({ product: 'band' });
    await smallKit(t);
    await t.page.evaluate(() => {
      const set = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
      for (const id of ['hook-j', 'ring-holder', 'u-holder']) set(document.querySelector(`#kitItems input[data-id="${id}"][data-f="qty"]`), '1');
    });
    await recordSaves(t);
    await t.page.evaluate(() => { document.getElementById('kitGo').click(); document.querySelector('#parts tr[data-key="band/band-cap"] button[data-f="stl"]').click(); });
    await t.page.waitForFunction(() => window.__saves.length >= 1 && window.__gen.state().kit.status !== 'building', { timeout: 25_000, polling: 50 });
    await t.page.evaluate(() => document.querySelector('#parts tr[data-key="band/band-cap"] button[data-f="step"]').click());
    await t.page.waitForFunction(() => window.__saves.length >= 3, { timeout: 10_000, polling: 50 });
    const got = await saves(t), entries = [];
    for (const g of got) {
      const b = Buffer.from(g.base64, 'base64');
      entries.push([g.name, b]);
      if (g.name.endsWith('.zip')) for (const [n, x] of unzip(b)) entries.push([`${g.name}/${n}`, x]);
    }
    const bad = entries.filter(([n, b]) => named(n, b)).map(([n]) => n);
    t.check(got.length === 3 && entries.some(([n]) => /parts-and-hardware\.txt$/.test(n)) && entries.some(([n]) => /\.step$/.test(n)) && bad.length === 0,
      `the downloads: ${entries.length} files (${got.map((g) => g.name).join(', ')} and the zip's entries)${bad.length ? `, the name in ${bad.join(', ')}` : ', the name in none'}`);
    // negatives: the same test on the name put into a page, a zip entry and a STEP header
    const html = readFileSync(join(demo.outDir, 'generator', 'index.html'));
    const step = entries.find(([n]) => /\.step$/.test(n))[1].toString('latin1');
    const app = readFileSync(built('generator/app.js'), 'utf8');
    const caught = [named('generator/index.html', Buffer.concat([html, Buffer.from('<p>Andrey</p>')])), named('kit.zip/for-andrey.txt', Buffer.from('')),
      named('band-cap-rod22.step', Buffer.from(step.replace(/FILE_NAME\(/, "FILE_NAME('Andrey Rudenko',"))),
      named('generator/app.js', Buffer.from(`${app}\n// ../../Users/someone/.cache/dowel-replicad/node_modules/three/build/three.module.js\n`)),
      named('generator/worker.js', Buffer.from(`var x = "/home/builder/.cache/x";`)), named('generator/app.js', Buffer.from(`// ${homedir()}/x`))];
    t.check(caught.every(Boolean), `negatives, the name in a page, a zip entry's name, a STEP header; a module path from another home, a /home path, this machine's home: ${caught.map((c) => (c ? 'caught' : 'MISSED')).join(', ')}`);
  },
});

// ------------------------------------------------------------------------------------------------ the kit picture
// The kit's picture (README "The generator page"). Two example kits and the largest kit the fields allow.
const KIT_EXAMPLES = {
  kit1: { mount: 'band', n: 5, pitch: 90, q: { 'hook-j': 3, 'hook-horn': 1, 'hook-soft': 0, 'ring-holder': 1, 'u-holder': 1 } },
  kit2: { mount: 'rail', n: 2, pitch: 90, q: { 'hook-j': 1, 'hook-horn': 0, 'hook-soft': 0, 'ring-holder': 0, 'u-holder': 0 } },
  big: { mount: 'rail', n: 10, pitch: 195, len: 200, q: { 'hook-j': 50, 'hook-horn': 50, 'hook-soft': 50, 'ring-holder': 50, 'u-holder': 50 } },
};
/** Set the kit's fields as a visitor commits them (change events). */
const setKit = (t, k) => t.page.evaluate((k) => {
  const set = (el, v) => { el.value = String(v); el.dispatchEvent(new Event('change', { bubbles: true })); };
  set(document.getElementById('kitMount'), k.mount); set(document.getElementById('kitN'), k.n); set(document.getElementById('kitPitch'), k.pitch);
  set(document.getElementById('kitPerRod'), k.perRod ?? 3);
  if (k.len) set(document.getElementById('kitLen'), k.len);
  for (const [id, q] of Object.entries(k.q)) set(document.querySelector(`#kitItems input[data-id="${id}"][data-f="qty"]`), q);
}, k);
/** What the Contents view shows: every part's file and count, the hardware's names and counts, the totals line. */
const contentsOnScreen = (page) => page.evaluate(() => {
  const items = [...document.querySelectorAll('#kitContents .kc-item:not(.hw)')].map((li) => ({ file: li.querySelector('.kc-file')?.textContent ?? '',
    qty: Number(li.querySelector('.kc-qty').textContent.replace(/[^\d]/g, '')), img: li.querySelector('img')?.getAttribute('src') ?? '' }));
  const hw = [...document.querySelectorAll('#kitContents .kc-item.hw')].map((li) => ({ name: li.querySelector('.kc-name').textContent,
    qty: Number(li.querySelector('.kc-qty').textContent.replace(/[^\d]/g, '')), img: li.querySelector('img')?.getAttribute('src') ?? '' }));
  return { items, hw, total: document.querySelector('#kitContents .kc-total')?.textContent ?? '' };
});
/** Problems between the Contents on screen and a kit zip: its STL files and counts, its parts list's hardware. */
async function contentsProblems(screen, zipBuffer) {
  const { hardwareOf } = await import('./kitpic.ts');
  const files = unzip(zipBuffer), out = [];
  const stls = [...files.keys()].filter((n) => n.endsWith('.stl'));
  const shown = new Map(screen.items.map((i) => [i.file, i.qty]));
  for (const f of stls) {
    const q = Number(f.match(/^(\d+)x-/)?.[1]);
    if (!shown.has(f)) out.push(`${f} in the zip, not on screen`); else if (shown.get(f) !== q) out.push(`${f}: × ${shown.get(f)} on screen`);
  }
  for (const f of shown.keys()) if (!stls.includes(f)) out.push(`${f} on screen, not in the zip`);
  const want = new Map();
  for (const line of files.get('parts-and-hardware.txt').toString('utf8').split('Hardware:\n')[1].split('\n\n')[0].split('\n')) {
    const m = line.match(/^\s*(\d+) [x×] (.+)$/);
    if (m) { const n = hardwareOf(m[2]).name; want.set(n, (want.get(n) ?? 0) + Number(m[1])); }
  }
  for (const [n, q] of want) if (screen.hw.find((h) => h.name === n)?.qty !== q) out.push(`${n}: × ${q} in the list, × ${screen.hw.find((h) => h.name === n)?.qty} on screen`);
  if (screen.hw.length !== want.size) out.push(`${screen.hw.length} kinds of hardware on screen, ${want.size} in the list`);
  const parts = stls.reduce((s, f) => s + Number(f.match(/^(\d+)x-/)[1]), 0), pieces = [...want.values()].reduce((s, q) => s + q, 0);
  const m = screen.total.match(/(\d+) printed parts? \((\d+) files?\) · (\d+) hardware pieces?/);
  if (!m || Number(m[1]) !== parts || Number(m[2]) !== stls.length || Number(m[3]) !== pieces) out.push(`totals '${screen.total}' (zip: ${parts} parts, ${stls.length} files, ${pieces} pieces)`);
  return out;
}
/** The wall as drawn: the rods' axes measured from where their drawings were placed, the dimensions' lengths and labels. */
const wallOnScreen = (page) => page.evaluate(() => {
  const d = document.querySelector('#kitWall .kw-draw');
  if (!d) return null;
  const W = Number(d.dataset.w);
  const left = (el) => (parseFloat(el.style.left) / 100) * W;
  const dims = [...d.querySelectorAll('.kw-dims .dim')].map((p) => { const m = p.getAttribute('d').match(/^M(-?[\d.]+) (-?[\d.]+)L(-?[\d.]+) (-?[\d.]+)/);
    return Math.hypot(m[3] - m[1], m[4] - m[2]); });
  return { rods: [...d.querySelectorAll('img[data-what^="rod"]')].map(left), mounts: d.querySelectorAll('img[data-what^="mount"]').length,
    heads: d.querySelectorAll('img[data-what^="hook"], img[data-what$="holder"]').length, dims,
    labels: Object.fromEntries([...d.querySelectorAll('.kw-num')].map((l) => [l.dataset.what, l.textContent])),
    notes: [...document.querySelectorAll('#kitWall .fine')].map((p) => p.textContent).join(' '), lead: document.querySelector('#kitWall .kv-lead')?.textContent };
});
/** The kit's wall width, computed here from the families' own numbers at the kit's dowel (not from kitpic.ts): the wall
 *  clamp's band, or the rail's pieces, ends included. */
async function expectedWidth(k) {
  const { family } = await import('../src/families/index.ts');
  const rod = k.rod ?? 22;
  if (k.mount === 'rail') {
    const pieces = family('rail').params(rod, undefined, { n: k.n, pitch: k.pitch, maxLen: k.len ?? 300, extras: false }).pieces;
    return pieces.at(-1).x1 - pieces[0].x0;
  }
  return (k.n - 1) * k.pitch + 2 * family('band').params(rod).BAND_HALF_W;
}
/** Problems of a wall drawing against the settings: n dowels, `pitch` apart on screen, the wall mounts a dowel, the width. */
async function wallProblems(w, k) {
  const { SPRITES } = await import('./kit/sprites.ts');
  const per = k.perRod ?? 3;
  const c = SPRITES.wall.cam, s = SPRITES.wall.s, ox = SPRITES.wall.sprites[`rod-${per}`].ox, out = [];
  if (!w) return ['no wall drawn'];
  const axes = w.rods.map((x) => x + ox).sort((a, b) => a - b), step = k.pitch * Math.abs(c[0][0]) * s;
  if (axes.length !== k.n) out.push(`${axes.length} rods drawn, not ${k.n}`);
  axes.slice(1).forEach((x, i) => { if (Math.abs(x - axes[i] - step) > 0.05) out.push(`rods ${i + 1} and ${i + 2} ${(x - axes[i]).toFixed(2)} px apart, not ${step.toFixed(2)}`); });
  if (w.mounts !== per * k.n) out.push(`${w.mounts} wall mounts drawn, not ${per * k.n}`);
  const width = Math.round((await expectedWidth(k)) * 1000) / 1000, unit = Math.hypot(c[0][0], c[1][0]) * s;
  if (w.labels.width !== `${width} mm` || Math.abs(w.dims.at(-1) - width * unit) > 0.1) out.push(`the width '${w.labels.width}', its line ${w.dims.at(-1)?.toFixed(2)} px (${width} mm is ${(width * unit).toFixed(2)})`);
  if (k.n > 1 && (w.labels.pitch !== String(k.pitch) || Math.abs(w.dims[0] - k.pitch * unit) > 0.1)) out.push(`the spacing '${w.labels.pitch}', its line ${w.dims[0]?.toFixed(2)} px`);
  const total = Object.values(k.q).reduce((a, b) => a + b, 0), drawn = Math.min(total, 2 * k.n);
  if (w.heads !== drawn) out.push(`${w.heads} hooks and holders drawn, not ${drawn}`);
  if (total > drawn && !new RegExp(`\\+ ${total - drawn} more not drawn \\(max 2 shown per dowel\\)`).test(w.notes)) out.push(`no '${total - drawn} more' note`);
  if (!/Example hook positions/.test(w.notes)) out.push('no note that the places are examples');
  return out;
}

Object.assign(CHECKS, {
  // every part and every piece of hardware any kit can hold has its drawing, there in the site; the Contents view's
  // drawings all load. Negatives: a part, a bolt and a file with none
  'kit-drawings': async (t) => {
    const { kitPlan, DEFAULT_KIT } = await import('./catalog.ts');
    const { partDrawing, hardwareOf } = await import('./kitpic.ts');
    const codes = new Set(), items = new Set();
    const all = (q) => DEFAULT_KIT.items.map((i) => ({ ...i, qty: q }));
    const add = (k) => {
      const p = kitPlan(k);
      if (p.refusal) return;
      for (const l of p.lines) codes.add(l.code);
      for (const line of p.text['parts-and-hardware.txt'].split('Hardware:\n')[1].split('\n\n')[0].split('\n')) { const m = line.match(/^\s*\d+ [x×] (.+)$/); if (m) items.add(m[1]); }
    };
    for (let rod = 18; rod <= 26; rod += 0.25) for (const mount of ['band', 'rail']) add({ ...structuredClone(DEFAULT_KIT), mount, rod, items: all(1) });
    for (let n = 1; n <= 10; n++) for (const pitch of [62, 90, 130, 195]) for (const maxLen of [200, 260, 340]) add({ ...structuredClone(DEFAULT_KIT), mount: 'rail', n, pitch, maxLen, items: all(0) });
    const there = (src) => src && existsSync(built(`generator/${src}`));
    const missing = [...[...codes].filter((c) => !there(partDrawing(c))).map((c) => `part ${c}`), ...[...items].filter((i) => !there(hardwareOf(i).drawing)).map((i) => `'${i}'`)];
    t.check(codes.size > 15 && items.size >= 8 && missing.length === 0, `${codes.size} parts and ${items.size} hardware items over every rod, mount and rail: ${missing.join(', ') || 'each has its drawing'}`);
    const neg = [partDrawing('hook-new'), hardwareOf('ISO 4762 M4 × 45').drawing, there('kit/c-nothing.svg') ? 'x' : ''];
    t.check(neg.every((x) => !there(x)), `negatives, a part, a bolt and a file without a drawing: ${neg.map((x) => (there(x) ? 'MISSED' : 'caught')).join(', ')}`);
    await setKit(t, KIT_EXAMPLES.big);
    await t.page.click('label[for=kv-contents]');
    const broken = await t.page.evaluate(async () => {
      const imgs = [...document.querySelectorAll('#kitContents img')];
      await Promise.all(imgs.map((i) => (i.complete ? null : new Promise((r) => { i.onload = i.onerror = r; }))));
      return { n: imgs.length, bad: imgs.filter((i) => !i.naturalWidth).map((i) => i.getAttribute('src')),
        none: document.querySelectorAll('#kitContents .kc-none').length };
    });
    t.check(broken.n > 15 && broken.bad.length === 0 && broken.none === 0, `the largest kit's Contents: ${broken.n} drawings, ${broken.bad.length ? `broken ${broken.bad.join(', ')}` : 'all loaded'}, ${broken.none} without one`);
  },
  // Contents shows exactly the zip's files and counts, and its parts list's hardware (example 1). Negative: a count changed
  'kit-contents': async (t) => {
    await t.select({ product: 'band' });
    await setKit(t, KIT_EXAMPLES.kit1);
    const screen = await contentsOnScreen(t.page);
    const zip = await t.page.evaluate(() => window.__gen.kit({}));
    t.check(!!zip, `example 1's zip made (${await t.page.evaluate(() => document.getElementById('kitStatus').textContent)})`);
    if (!zip) return;
    const p = await contentsProblems(screen, Buffer.from(zip, 'base64'));
    t.check(p.length === 0 && screen.items.length === 11, `example 1: Contents = the zip (${screen.items.length} files, '${screen.total}')${p.length ? `: ${p.join('; ')}` : ''}`);
    const neg = await contentsProblems({ ...screen, items: screen.items.map((i, j) => (j ? i : { ...i, qty: i.qty + 1 })) }, Buffer.from(zip, 'base64'));
    t.check(neg.length > 0, `negative, one count changed: caught (${neg[0] ?? 'MISSED'})`);
  },
  // the same for example 2, the rail
  'kit-contents-rail': async (t) => {
    await t.select({ product: 'band' });
    await setKit(t, KIT_EXAMPLES.kit2);
    const screen = await contentsOnScreen(t.page);
    const zip = await t.page.evaluate(() => window.__gen.kit({}));
    if (!zip) { t.check(false, `example 2's zip: ${await t.page.evaluate(() => document.getElementById('kitStatus').textContent)}`); return; }
    const p = await contentsProblems(screen, Buffer.from(zip, 'base64'));
    t.check(p.length === 0, `example 2 (rail): Contents = the zip (${screen.items.length} files, '${screen.total}')${p.length ? `: ${p.join('; ')}` : ''}`);
    const neg = await contentsProblems({ ...screen, hw: screen.hw.slice(1) }, Buffer.from(zip, 'base64'));
    t.check(neg.length > 0, `negative, a kind of hardware left out: caught (${neg[0] ?? 'MISSED'})`);
  },
  // Wall draws the chosen number of rods at the chosen spacing, 3 wall clamps a rod, the right width, the hooks up to two
  // a rod and the rest counted; it redraws at once. Negatives: a rod moved, a wrong width, a missing note
  'kit-wall': async (t) => {
    const cases = [KIT_EXAMPLES.kit1, KIT_EXAMPLES.kit2, KIT_EXAMPLES.big, { mount: 'band', n: 1, pitch: 90, q: { 'hook-j': 0, 'hook-horn': 0, 'hook-soft': 0, 'ring-holder': 0, 'u-holder': 0 } },
      { mount: 'band', n: 10, pitch: 62, q: { 'hook-j': 1, 'hook-horn': 1, 'hook-soft': 1, 'ring-holder': 1, 'u-holder': 1 } }, { mount: 'rail', n: 7, pitch: 130, len: 260, q: { 'hook-j': 20, 'hook-horn': 0, 'hook-soft': 0, 'ring-holder': 0, 'u-holder': 0 } }];
    let last;
    for (const k of cases) {
      const t0 = Date.now();
      await setKit(t, k);
      const w = await wallOnScreen(t.page), p = await wallProblems(w, k);
      t.check(p.length === 0, `${k.mount} ${k.n} rods at ${k.pitch}: ${p.join('; ') || `${w.rods.length} rods, the width '${w.labels.width}', ${w.heads} hooks and holders drawn (${Date.now() - t0} ms)`}`);
      last = { w, k };
    }
    const moved = { ...last.w, rods: last.w.rods.map((x, i) => (i === 2 ? x + 3 : x)) }, wrong = { ...last.w, labels: { ...last.w.labels, width: '1 mm' } }, quiet = { ...last.w, notes: '' };
    // the width at other dowels: the clamps grow with the dowel (it once said 406 mm at every size)
    for (const rod of [18, 19.05, 25.4, 26]) {
      await t.page.evaluate((r) => window.__gen.select({ product: 'band', rod: r }), rod);
      for (const k of [{ mount: 'band', n: 5, pitch: 90, q: NO_HOOKS }, { mount: 'rail', n: 2, pitch: 90, q: NO_HOOKS }]) {
        await setKit(t, k);
        const w = await wallOnScreen(t.page), p = await wallProblems(w, { ...k, rod });
        t.check(p.length === 0, `Ø${rod}, ${k.mount} ${k.n} dowels: ${p.join('; ') || `the width '${w.labels.width}' (the families' own at this dowel)`}`);
        if (rod === 26 && k.mount === 'band') {
          const old = await wallProblems({ ...w, labels: { ...w.labels, width: '406 mm' } }, { ...k, rod });
          t.check(old.length > 0, `negative, Ø22's 406 mm shown at Ø26: caught (${old[0] ?? 'MISSED'})`);
        }
      }
    }
    const neg = [await wallProblems(moved, last.k), await wallProblems(wrong, last.k), await wallProblems(quiet, last.k)];
    t.check(neg.every((p) => p.length > 0), `negatives, a rod moved, a wrong width, no notes: ${neg.map((p) => p[0] ?? 'MISSED').join(' | ')}`);
    // the spacing for wall clamps sets only the picture: refused values draw nothing, with the reason
    await setKit(t, { mount: 'band', n: 5, pitch: 40, q: KIT_EXAMPLES.kit1.q });
    const off = await t.page.evaluate(() => ({ text: document.getElementById('kitWall').textContent, drawn: !!document.querySelector('#kitWall .kw-draw') }));
    t.check(!off.drawn && /Not drawn: Dowel spacing 40 mm is outside 62 to 195 mm: the drawing uses the rail spacing range/.test(off.text), `a 40 mm dowel spacing on wall clamps: nothing drawn ('${off.text.trim()}')`);
    await setKit(t, { mount: 'band', n: 5, pitch: 90, q: { ...KIT_EXAMPLES.kit1.q, 'hook-j': 1.5 } });
    const refused = await t.page.evaluate(() => ({ wall: document.getElementById('kitWall').textContent, contents: document.getElementById('kitContents').textContent }));
    t.check(/Not drawn: J hook count must be a whole number/.test(refused.wall) && /Not drawn:/.test(refused.contents), `1.5 J hooks: nothing drawn, the reason shown ('${refused.wall.trim()}')`);
  },
  // the switch: Wall by default, Contents with a click, back with the keyboard; without scripts the wall shows.
  // Negative: both views shown
  'kit-switch': async (t) => {
    const views = () => t.page.evaluate(() => ({ wall: getComputedStyle(document.getElementById('kitWall')).display !== 'none',
      contents: getComputedStyle(document.getElementById('kitContents')).display !== 'none', focus: document.activeElement?.id }));
    const okWall = (v) => v.wall && !v.contents, okContents = (v) => !v.wall && v.contents;
    const v0 = await views();
    await t.page.click('label[for=kv-contents]');
    const v1 = await views();
    await t.page.focus('#kv-contents');
    await t.page.keyboard.press('ArrowLeft');
    const v2 = await views();
    t.check(okWall(v0) && okContents(v1) && okWall(v2) && v2.focus === 'kv-wall', `Wall at first (${okWall(v0)}), Contents clicked (${okContents(v1)}), back with the arrow key (${okWall(v2)}, focus on ${v2.focus})`);
    await t.page.click('label[for=kv-contents]');
    await t.page.evaluate(() => document.head.insertAdjacentHTML('beforeend', '<style id="negkv">.kv-wall{display:block!important}</style>'));
    const neg = await views();
    t.check(!okContents(neg), `negative, both views shown: caught (wall ${neg.wall}, contents ${neg.contents})`);
    const context = await t.page.browser().createBrowserContext();
    const page = await context.newPage();
    await page.setJavaScriptEnabled(false);
    await page.goto(new URL(t.page.url()).href.replace(/\?.*$/, ''));
    const noJs = await page.evaluate(() => ({ wall: getComputedStyle(document.getElementById('kitWall')).display !== 'none',
      contents: getComputedStyle(document.getElementById('kitContents')).display !== 'none', imgs: document.querySelectorAll('#kitWall .kw-draw img').length }));
    await context.close();
    t.check(noJs.wall && !noJs.contents && noJs.imgs > 20, `without scripts: the wall shows (${noJs.imgs} drawings of the default kit), Contents hidden`);
  },
  // nothing overflows from the folded Fold and a 360 px phone to the desktop, both views, at the largest counts.
  // Negative: a drawing wider than the page
  'kit-layout': async (t) => {
    await setKit(t, KIT_EXAMPLES.big);
    for (const view of ['wall', 'contents']) {
      await t.page.click(`label[for=kv-${view}]`);
      for (const [w, h] of WIDTHS) {
        await t.page.setViewport({ width: w, height: h, deviceScaleFactor: 1 });
        await tick(t.page);
        const p = await layoutOf(t.page);
        t.check(p.length === 0, `the largest kit, ${view}, at ${w}: ${p.length ? p.join('; ') : 'fits'}`);
      }
    }
    await t.page.click('label[for=kv-wall]');
    await t.page.evaluate(() => { document.querySelector('#kitWall .kw-draw').style.cssText += ';width:2000px;max-width:none'; });
    const neg = await layoutOf(t.page);
    t.check(neg.length > 0, `negative, the wall drawn 2000 px wide: caught (${neg[0] ?? 'MISSED'})`);
  },
});

// ------------------------------------------------------------------------------------------------ the kit's choices (group answers)
// Wall mounts per dowel and building ahead (README "The generator page").
const NO_HOOKS = { 'hook-j': 0, 'hook-horn': 0, 'hook-soft': 0, 'ring-holder': 0, 'u-holder': 0 };
/** The sha256 of an STL's sorted 50-byte facet records: its geometry, whatever the order of its triangles (the same as
 *  web/pipeline/kit_drawings.py facets_hash). */
const facetsHash = (b) => {
  const h = createHash('sha256');
  for (const r of triangles(b).sort(Buffer.compare)) h.update(r);
  return h.digest('hex');
};
/** Problems of the kit's drawings: each file in `dir` not the one recorded (swapped or edited), each part it was drawn
 *  from not the part the generator builds now (stale). */
async function drawingProblems(dir, stlHash = (rel) => facetsHash(readFileSync(join(OUT, rel)))) {
  const { SPRITES } = await import('./kit/sprites.ts');
  const out = [];
  for (const [view, prefix] of [['wall', 'w-'], ['contents', 'c-']]) {
    for (const [name, m] of Object.entries(SPRITES[view].sprites)) {
      const f = join(dir, `${prefix}${name}.svg`);
      if (!existsSync(f)) { out.push(`${prefix}${name}.svg missing`); continue; }
      if (createHash('sha256').update(readFileSync(f)).digest('hex') !== m.svg) out.push(`${prefix}${name}.svg is not the drawing recorded for it`);
      for (const [rel, hash] of Object.entries(m.sources)) if (stlHash(rel) !== hash) out.push(`${prefix}${name}.svg was drawn from another ${rel} than the one built now`);
    }
  }
  return out;
}

Object.assign(CHECKS, {
  // the kit's drawings are the ones recorded, each drawn from the part the generator builds now (the
  // cap's drawing in the U holder's place once passed every check). Negatives: that swap, a part changed since its drawing
  'kit-drawings-fresh': async (t) => {
    const dir = dirname(built('generator/kit/sprites.json'));
    const p = await drawingProblems(dir);
    t.check(p.length === 0, `the kit's drawings: ${p.join('; ') || 'each the one recorded, each drawn from the part built now'}`);
    const swap = mkdtempSync(join(tmpdir(), 'dowel-kit-'));
    try {
      cpSync(dir, swap, { recursive: true });
      cpSync(join(dir, 'c-band-cap.svg'), join(swap, 'c-u-holder.svg'));
      const neg = await drawingProblems(swap), stale = await drawingProblems(dir, (rel) => (rel.includes('u-holder') ? 'changed' : facetsHash(readFileSync(join(OUT, rel)))));
      t.check(neg.some((x) => /c-u-holder\.svg is not the drawing recorded/.test(x)) && stale.some((x) => /u-holder\.stl than the one built now/.test(x)),
        `negatives, the cap drawn in the U holder's place, the U holder changed since: caught (${neg[0] ?? 'MISSED'}; ${stale[0] ?? 'MISSED'})`);
    } finally { rmSync(swap, { recursive: true, force: true }); }
  },
  // the wall mounts per dowel set the zip's files and counts, the hardware, the text file, kit.json, Contents and
  // its totals and the rows drawn; outside 2 to 5 refused with the reason. Negatives: the 4-a-dowel zip against 3
  'kit-per-dowel': async (t) => {
    await t.select({ product: 'band' });
    const k = { mount: 'band', n: 2, pitch: 90, perRod: 4, q: { ...NO_HOOKS, 'hook-j': 1 } };
    await setKit(t, k);
    const screen = await contentsOnScreen(t.page), w = await wallOnScreen(t.page);
    const zip = await t.page.evaluate(() => window.__gen.kit({}));
    if (!zip) { t.check(false, `the zip: ${await t.page.evaluate(() => document.getElementById('kitStatus').textContent)}`); return; }
    const files = unzip(Buffer.from(zip, 'base64')), j = JSON.parse(files.get('kit.json').toString('utf8')), text = files.get('parts-and-hardware.txt').toString('utf8');
    const want = ['8x-band-support.stl', '8x-band-front.stl', '8x-band-cover.stl', '2x-band-cap.stl'];
    t.check(want.every((f) => files.has(f)) && j.perDowel === 4 && j.dowels === 2 && /Wall mount: Wall clamp, 2 dowels, 4 wall clamps per dowel/.test(text)
      && text.includes('8 × SPAX pan head 5 × 50') && text.includes('16 × ISO 4762 M4 × 20'),
      `4 wall clamps per dowel: ${[...files.keys()].filter((f) => /band/.test(f)).join(', ')}; kit.json perDowel ${j.perDowel}; the list's mount line and hardware`);
    const p = await contentsProblems(screen, Buffer.from(zip, 'base64')), wp = await wallProblems(w, k);
    t.check(p.length === 0 && wp.length === 0, `Contents = the zip, the wall 8 mounts on 2 dowels: ${[...p, ...wp].join('; ') || `'${screen.total}', ${w.mounts} drawn`}`);
    const neg = await wallProblems(w, { ...k, perRod: 3 });
    t.check(neg.some((x) => /wall mounts drawn, not 6/.test(x)), `negative, the wall held to 3 a dowel: caught (${neg[0] ?? 'MISSED'})`);
    // the rail: rows of rail follow it too
    const { kitPlan, DEFAULT_KIT } = await import('./catalog.ts');
    const r = { mount: 'rail', n: 5, pitch: 90, perRod: 5, q: NO_HOOKS };
    await setKit(t, r);
    const plan = kitPlan({ ...structuredClone(DEFAULT_KIT), mount: 'rail', n: 5, pitch: 90, perRod: 5, items: DEFAULT_KIT.items.map((i) => ({ ...i, qty: 0 })) });
    const shown = await contentsOnScreen(t.page), rw = await wallOnScreen(t.page), rp = await wallProblems(rw, r);
    const same = JSON.stringify(shown.items.map((i) => [i.file, i.qty])) === JSON.stringify(plan.lines.map((l) => [l.file, l.qty]));
    t.check(same && rp.length === 0 && plan.lines.some((l) => l.file === '5x-rail-e2k.stl'), `5 rows of rail on 5 dowels: ${plan.lines.map((l) => l.file).join(', ')}; Contents ${same ? 'the same' : 'DIFFERENT'}; ${rp.join('; ') || `${rw.mounts} drawn`}`);
    for (const [v, re] of [[6, /Kit takes 2 to 5 rows of rail, not 6: one at each end, then at most 730 mm apart/], [1, /not 1: one at each end/]]) {
      await setKit(t, { ...r, perRod: v });
      const off = await t.page.evaluate(() => ({ why: document.getElementById('kitRefusal').textContent, button: document.getElementById('kitGo').disabled,
        wall: document.getElementById('kitWall').textContent }));
      t.check(re.test(off.why) && off.button && /Not drawn/.test(off.wall), `${v} rows of rail: refused ('${off.why}'), the button off, nothing drawn`);
    }
  },
  // The kit's picture follows every input event of what it depends on, typed text not yet
  // committed included: the dowel (slider and field), a fit, each kit field; a value not yet valid shows nothing drawn and
  // why. Negative: a value changed with no event leaves the picture where it was (so the check does see the difference)
  'kit-follows': async (t) => {
    await setKit(t, { mount: 'band', n: 5, pitch: 90, q: { ...NO_HOOKS, 'hook-j': 4 } });
    const type = (sel, v, event = 'input') => t.page.evaluate((s, x, e) => { const el = document.querySelector(s); el.focus?.(); el.value = x; if (e) el.dispatchEvent(new Event(e, { bubbles: true })); }, sel, v, event);
    const view = () => t.page.evaluate(() => ({ wall: document.getElementById('kitWall').textContent, contents: document.getElementById('kitContents').textContent,
      rods: document.querySelectorAll('#kitWall img[data-what^="rod"]').length, mounts: document.querySelectorAll('#kitWall img[data-what^="mount"]').length,
      width: document.querySelector('#kitWall .kw-num[data-what="width"]')?.textContent }));
    const commit = (sel, v) => t.page.evaluate((s, x) => { const el = document.querySelector(s); el.value = x; el.dispatchEvent(new Event('change', { bubbles: true })); el.blur?.(); }, sel, v);
    const cases = [
      ['the dowel slider to 25.4', async () => type('#d', '25.4'), (v) => /Screw M4 × 35/.test(v.contents) && !/Screw M4 × 30/.test(v.contents), async () => type('#d', '22')],
      ['the dowel field typed 19.05', async () => type('#dnum', '19.05'), (v) => /Screw M4 × 16/.test(v.contents), async () => commit('#dnum', '22')],
      ['a fit typed (grip 9)', async () => type('#fit-coverPlugCrush', '9'), (v) => /Not drawn: Cover plug grip 9 mm is outside/.test(v.wall) && /Not drawn/.test(v.contents),
        async () => commit('#fit-coverPlugCrush', '0.25')],
      ['the dowels typed 2', async () => type('#kitN', '2'), (v) => v.rods === 2],
      ['the dowels typed 1.5', async () => type('#kitN', '1.5'), (v) => /Not drawn: Kit takes 1 to 10 dowels, not 1\.5/.test(v.wall), async () => commit('#kitN', '5')],
      ['the wall clamps per dowel typed 4', async () => type('#kitPerRod', '4'), (v) => v.mounts === 20, async () => commit('#kitPerRod', '3')],
      ['the dowel spacing typed 120', async () => type('#kitPitch', '120'), (v) => v.width === `${4 * 120 + 46} mm`, async () => commit('#kitPitch', '90')],
      ['a J hook count typed 7', async () => type('#kitItems input[data-id="hook-j"][data-f="qty"]', '7'), (v) => /× 7J hook/.test(v.contents),
        async () => commit('#kitItems input[data-id="hook-j"][data-f="qty"]', '4')],
    ];
    for (const [label, act, ok, undo] of cases) {
      await act();
      const v = await view();
      t.check(ok(v), `${label}, not committed: the picture follows (${v.rods} dowels, ${v.mounts} mounts, ${v.width ?? v.wall.slice(0, 80)})`);
      if (undo) await undo();
    }
    await type('#kitN', '3', null);                                          // no event at all
    const neg = await view();
    t.check(neg.rods !== 3, `negative, the dowels set to 3 with no event: the picture still shows ${neg.rods} (the check sees a stale picture)`);
  },
  // Building ahead. After a build, when idle, the hook clamp is built in the background; it shows nothing and turns
  // on no download, a pick then takes it from the cache, a pick during it comes first (the loader within LOADING_MS); it
  // does not run while the page is hidden or the browser asks to save data. Negatives: a strip shown during it is caught;
  // the visible page does run it
  'build-ahead': async (t) => {
    await probeClicks(t.page);
    await t.page.evaluate(() => { window.__aheadSeen = []; const tick = () => { const s = window.__sample(0), g = window.__gen.state();
      if (g.ahead.status === 'running') window.__aheadSeen.push({ shown: s.shown, loading: /is-loading/.test(s.cls), stale: s.parts.filter((x) => x.stale).length,
        parts: s.parts.length, blocked: Object.values(window.__gen.blocked()).filter(Boolean).length, busy: g.busy });
      requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
    await t.select({ product: 'band' });
    await t.page.waitForFunction(() => ['done', 'stopped', 'skipped'].includes(window.__gen.state().ahead.status), { timeout: 15_000, polling: 50 });
    const a = (await t.state()).ahead, seen = await t.page.evaluate(() => window.__aheadSeen);
    const quiet = seen.every((f) => !f.shown && !f.loading && !f.stale && f.parts === 4 && !f.blocked && !f.busy);
    t.check(a.status === 'done' && a.built === 3 && seen.length > 0 && quiet,
      `after the wall clamp, the hook clamp built ahead (${a.status}, ${a.built} parts, ${Math.round(a.ms)} ms); over ${seen.length} frames nothing shown, the downloads on: ${quiet}`);
    const neg = seen.map((f, i) => (i ? f : { ...f, shown: true })).every((f) => !f.shown);
    t.check(!neg, 'negative, a strip shown during it: caught');
    const s = await t.select({ product: 'hooks' });
    const cached = ['clamp-rear', 'clamp-front', 'cover'].every((c) => s.parts[`hook-clamp/${c}`]?.cached);
    t.check(cached && s.parts['accessories/hook-j']?.cached === false, `then Hooks: the hook clamp from the cache (${cached}), the hook built`);
    // a pick while it runs: at another dowel, the visitor's pick shows within a frame and is made
    await t.select({ product: 'band', rod: 25.4 });
    await t.page.waitForFunction(() => window.__gen.state().ahead.status === 'running', { timeout: 15_000, polling: 10 });
    const prev = (await t.state()).doneId;
    await clickProduct(t, 'u-holder');
    const [first] = await lastProbe(t.page);
    await doneAfter(t, prev);
    const after = await t.state();
    t.check(first.t <= LOADING_MS && first.shown && after.selection.product === 'u-holder' && Object.values(after.parts).every((p) => p.status === 'ok')
      && ['stopped', 'done'].includes(after.ahead.status), `the U holder picked while it ran: the loader after ${Math.round(first.t)} ms, made; the build ahead ${after.ahead.status}`);
    // hidden, saving data: it does not run
    await Promise.all([['hidden', () => Object.defineProperty(Document.prototype, 'visibilityState', { get: () => 'hidden' })],
      ['saving data', () => Object.defineProperty(Navigator.prototype, 'connection', { get: () => ({ saveData: true }) })]].map(async ([what, prep]) => {
      const context = await t.page.browser().createBrowserContext();
      const page = await context.newPage();
      await page.evaluateOnNewDocument(prep);
      await page.goto(`${demo.url}?idle`);
      await page.waitForFunction(() => window.__gen?.state().ready, { timeout: 20_000, polling: 50 });
      await page.evaluate(() => window.__gen.select({ product: 'band' }));
      await page.waitForFunction(() => ['skipped', 'done', 'stopped'].includes(window.__gen.state().ahead.status), { timeout: 20_000, polling: 50 });
      const st = await page.evaluate(() => window.__gen.state().ahead);
      await context.close();
      t.check(st.status === 'skipped' && st.built === 0, `the page ${what}: not built ahead (${st.status}: ${st.why})`);
    }));
  },
  // Any input stops building ahead after the part in hand, a kit field typed in too (no
  // build, no request follows it). Negative: with that stop off (the old behaviour), the same typing lets all three parts finish
  'ahead-input': async (t) => {
    // Any input stops it after the part in hand, a kit field typed in too (no build, no
    // request follows it). Negative: with that stop off (the old behaviour), the same typing lets all three parts finish
    const typedWhileAhead = async (rod) => {
      await t.select({ product: 'band', rod });
      await t.page.waitForFunction(() => window.__gen.state().ahead.status === 'running', { timeout: 15_000, polling: 10 });
      await t.page.evaluate(() => { const e = document.getElementById('kitPerRod'); e.focus(); e.value = '4'; e.dispatchEvent(new Event('input', { bubbles: true })); });
      await t.page.waitForFunction(() => ['stopped', 'done'].includes(window.__gen.state().ahead.status), { timeout: 15_000, polling: 10 });
      const a = (await t.state()).ahead;
      await t.page.evaluate(() => { const e = document.getElementById('kitPerRod'); e.value = '3'; e.dispatchEvent(new Event('change', { bubbles: true })); e.blur(); });
      return a;
    };
    let a2 = await typedWhileAhead(23.1);
    t.check(a2.status === 'stopped' && a2.built < 3, `4 typed into the wall clamps per dowel while it ran: stopped after the part in hand (${a2.status}, ${a2.built} of 3 parts built)`);
    await t.page.evaluate(() => window.__gen.aheadRule({ stopOnInput: false }));
    a2 = await typedWhileAhead(23.3);
    await t.page.evaluate(() => window.__gen.aheadRule({ stopOnInput: true }));
    t.check(!(a2.status === 'stopped' && a2.built < 3), `negative, the stop on input off: caught (${a2.status}, ${a2.built} of 3 parts built)`);
  },
  // Every range refusal says what is wrong, its range and why (texts.ts REASONS). Negative: a
  // reason taken out of the table is caught
  'refusal-reasons': async (t) => {
    const { plan, kitPlan, DEFAULT_SELECTION, DEFAULT_KIT, fitRefusalText, pictureSpacingRefusal } = await import('./catalog.ts');
    const { REASONS } = await import('./texts.ts');
    const { U_RANGES } = await import('../src/families/accessories/holderParams.ts');
    const { FIT_RANGES, FITS } = await import('../src/lib/fits.ts');
    const sel = (x) => plan({ ...structuredClone(DEFAULT_SELECTION), ...x }).refusal;
    const kit = (x) => kitPlan({ ...structuredClone(DEFAULT_KIT), ...x }).refusal;
    const cases = () => [
      ['dowel above', sel({ product: 'band', rod: 27 }), REASONS.rod], ['dowel below, hooks', sel({ product: 'hooks', rod: 18 }), REASONS.rodHooks],
      ['rail dowels', sel({ product: 'rail', rail: { n: 11, pitch: 90, maxLen: 300 } }), REASONS.railRods],
      ['spacing low', sel({ product: 'rail', rail: { n: 5, pitch: 61, maxLen: 300 } }), REASONS.spacingLow],
      ['spacing high', sel({ product: 'rail', rail: { n: 5, pitch: 196, maxLen: 300 } }), REASONS.spacingHigh],
      ['bed low', sel({ product: 'rail', rail: { n: 5, pitch: 90, maxLen: 199 } }), REASONS.bedLow],
      ['bed high', sel({ product: 'rail', rail: { n: 5, pitch: 90, maxLen: 341 } }), REASONS.bedHigh],
      ['reach low', sel({ product: 'hooks', hook: { kind: 'j', reach: 34 } }), REASONS.reachLow],
      ['reach high', sel({ product: 'hooks', hook: { kind: 'j', reach: 56 } }), REASONS.reachHigh],
      ...Object.entries(U_RANGES).flatMap(([key, r]) => [[`U ${key} low`, sel({ product: 'u-holder', u: { ...DEFAULT_SELECTION.u, [key]: r.min - 1 } }),
        key === 'standOff' ? REASONS.standOffLow : REASONS[key]], [`U ${key} high`, sel({ product: 'u-holder', u: { ...DEFAULT_SELECTION.u, [key]: r.max + 1 } }),
        key === 'standOff' ? REASONS.standOffHigh : REASONS[key]]]),
      ['U mouth vs pocket', sel({ product: 'u-holder', u: { ...DEFAULT_SELECTION.u, mouthGap: 55 } }), REASONS.mouthVsWidth],
      ['U height vs pocket', sel({ product: 'u-holder', u: { ...DEFAULT_SELECTION.u, pocketWidth: 90, mouthGap: 40, height: 15 } }), REASONS.heightVsWidth],
      ['ring reach low', sel({ product: 'ring-holder', ring: { reach: 10, height: 37 } }), REASONS.ringReachLow],
      ['ring reach high', sel({ product: 'ring-holder', ring: { reach: 60, height: 37 } }), REASONS.ringReachHigh],
      ['ring height low', sel({ product: 'ring-holder', ring: { reach: 53.2, height: 30 } }), REASONS.ringHeightLow],
      ['ring height high', sel({ product: 'ring-holder', ring: { reach: 53.2, height: 38 } }), REASONS.ringHeightHigh],
      ...Object.keys(FIT_RANGES).flatMap((key) => [-1, 1].map((d) => [`fit ${key} ${d < 0 ? 'low' : 'high'}`,
        fitRefusalText({ ...FITS, [key]: key === 'ringItemDiameter' ? (d < 0 ? 22.9 : 40.1) : FITS[key] + d * 10 }),
        key !== 'ringItemDiameter' ? REASONS.fit : d < 0 ? REASONS.ringItemLow : REASONS.ringItemHigh])),
      ['kit dowels', kit({ n: 11 }), REASONS.kitRods], ['kit per dowel', kit({ perRod: 6 }), REASONS.perRod],
      ['kit count', kit({ items: DEFAULT_KIT.items.map((i) => ({ ...i, qty: 51 })) }), REASONS.kitCount],
      ['picture spacing low', pictureSpacingRefusal(40), REASONS.pictureSpacing], ['picture spacing high', pictureSpacingRefusal(200), REASONS.pictureSpacing],
    ];
    const missing = (list, want) => list.filter(([, text, reason]) => !text || (reason !== null && !text.includes(`: ${reason}`))).map(([l, text]) => `${l}: '${text}'`);
    const all = cases(), bad = missing(all, null);
    t.check(all.length > 30 && bad.length === 0, `${all.length} range refusals, each with what is wrong and why: ${bad.join(' | ') || 'all'}`);
    const was = REASONS.standOffLow;
    REASONS.standOffLow = '';
    let neg;
    try { neg = cases().find(([l]) => l === 'U standOff low'); } finally { REASONS.standOffLow = was; }
    t.check(!neg[1].includes(`: ${was}`), `negative, the stand-off's reason taken out: caught ('${neg[1]}')`);
  },
});

Object.assign(CHECKS, {
  // Quick changes in a row never make the loader flash. The rule (app.ts LOADER): a result within 40 ms (the
  // cache) shows nothing; a run of quick changes (the slider dragged) keeps one veil and opens the card at most once.
  // Negative: with every delay at 0, the cached result flashes the card and the collector catches it
  'loader-steady': async (t) => {
    await probeClicks(t.page);
    /** From now until the build after `prev` is done and 300 ms more: every change of the viewer's classes (so that even
     *  a flash shorter than a frame is seen): is the veil on, is the card. */
    const watch = (prev) => t.page.evaluate((p) => new Promise((resolve) => {
      const v = document.getElementById('viewer'), frames = [], t0 = performance.now();
      const note = () => frames.push({ shown: /has-veil|has-card/.test(v.className), card: /has-card/.test(v.className) });
      note();
      const mo = new MutationObserver(note);
      mo.observe(v, { attributes: true, attributeFilter: ['class'] });
      let after = null;
      const tick = () => {
        const g = window.__gen.state();
        if (after === null && !g.busy && g.doneId > p && !g.loading) after = performance.now();
        if ((after !== null && performance.now() - after > 300) || performance.now() - t0 > 15000) { mo.disconnect(); note(); resolve(frames); }
        else requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }), prev);
    const opens = (frames, k) => frames.filter((f, i) => f[k] && !(frames[i - 1]?.[k])).length;
    await t.select({ product: 'band' });
    await t.select({ product: 'hooks' });
    // a cached result: the band again
    let prev = (await t.state()).doneId;
    let w = watch(prev);
    await t.page.evaluate(() => window.__gen.select({ product: 'band' }));
    let f = await w;
    t.check(f.every((x) => !x.shown && !x.card), `the band again, from the cache: no veil and no card at any moment (${f.length} class states seen)`);
    // the dowel slider dragged: 16 steps 50 ms apart, then the build of where it stopped
    prev = (await t.state()).doneId;
    w = watch(prev);
    await t.page.evaluate(async () => {
      const d = document.getElementById('d');
      for (let i = 1; i <= 16; i++) { d.value = String(22 + 0.25 * i); d.dispatchEvent(new Event('input', { bubbles: true })); await new Promise((r) => setTimeout(r, 50)); }
    });
    f = await w;
    t.check(opens(f, 'shown') === 1 && opens(f, 'card') <= 1, `the slider dragged over 16 steps and built: the veil opened ${opens(f, 'shown')} time(s), the card ${opens(f, 'card')}, over ${f.length} class changes`);
    // negative: no delays at all
    await t.page.evaluate(() => window.__gen.loaderTiming({ veil: 0, card: 0, release: 0 }));
    await t.select({ product: 'hooks' });
    prev = (await t.state()).doneId;
    w = watch(prev);
    await t.page.evaluate(() => window.__gen.select({ product: 'band', rod: 26 }));
    f = await w;
    await t.page.evaluate(() => window.__gen.loaderTiming({ veil: 40, card: 380, release: 90 }));
    t.check(opens(f, 'card') >= 1, `negative, every delay 0: the cached band flashes the card on and off (${opens(f, 'card')} time(s)): caught`);
  },
});

// Fast input must never hide the loader. From the first change of a run (the slider's
// input, or a committed field), every class change of the viewer and every frame until the build is done and 300 ms
// more: is the veil on, is the card, and are the parts from before (not yet replaced) drawn faint, as the visitor sees.
/** In the page: window.__track(prev) records from the first change after it is called until the build after `prev`
 *  is done and 300 ms more. */
const installTracker = (page) => page.evaluate(() => {
  const v = document.getElementById('viewer');
  window.__track = (prev) => new Promise((resolve) => {
    const rec = { t0: null, events: 0, last: 0, samples: [] };
    const mark = () => { if (rec.t0 === null) rec.t0 = performance.now(); rec.events++; rec.last = performance.now() - rec.t0; };
    const onInput = (e) => { if (e.target.id === 'd') mark(); };
    const onChange = (e) => { if (e.target.matches?.('input')) mark(); };
    document.addEventListener('input', onInput, true);
    document.addEventListener('change', onChange, true);
    const sample = (why) => {
      if (rec.t0 === null) return;
      const before = window.__gen.view().parts.filter((p) => p.stale);
      rec.samples.push({ t: performance.now() - rec.t0, why, veil: /has-veil|has-card/.test(v.className), card: /has-card/.test(v.className),
        before: before.length, current: before.filter((p) => p.ink).length });
    };
    const mo = new MutationObserver(() => sample('class'));
    mo.observe(v, { attributes: true, attributeFilter: ['class'] });
    let after = null;
    const start = performance.now();
    const tick = () => {
      sample('frame');
      const g = window.__gen.state();
      if (after === null && rec.t0 !== null && !g.busy && g.doneId > prev && !g.loading) after = performance.now();
      if ((after !== null && performance.now() - after > 300) || performance.now() - start > 20_000) {
        mo.disconnect(); document.removeEventListener('input', onInput, true); document.removeEventListener('change', onChange, true);
        sample('end'); rec.done = after === null ? null : after - rec.t0; resolve(rec);
      } else requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
});
const rises = (s, k) => s.filter((x, i) => x[k] && !(s[i - 1]?.[k])).length;
/** What is wrong with a recorded run: the veil later than LOADING_MS after the first change (or never), parts from
 *  before drawn as current after that, the veil or the card on more than once, anything left at the end. */
const trackProblems = (rec) => {
  const s = rec.samples, out = [], sign = s.find((x) => x.veil);
  if (rec.t0 === null) return ['no change recorded'];
  if (rec.done === null) out.push('the build was not done within 20 s');
  if (!sign) out.push(`no veil at all over ${Math.round(s.at(-1)?.t ?? 0)} ms`);
  else if (sign.t > LOADING_MS) out.push(`the veil came ${Math.round(sign.t)} ms after the first change`);
  const asCurrent = s.filter((x) => x.t > LOADING_MS && x.current > 0);
  if (asCurrent.length) out.push(`parts from before drawn as current ${Math.round(asCurrent[0].t)} .. ${Math.round(asCurrent.at(-1).t)} ms (${asCurrent.length} samples)`);
  if (rises(s, 'veil') > 1) out.push(`the veil came ${rises(s, 'veil')} times`);
  if (rises(s, 'card') > 1) out.push(`the card came ${rises(s, 'card')} times (it flashed)`);
  const end = s.at(-1);
  if (end?.veil || end?.card || end?.before) out.push(`left at the end: ${JSON.stringify(end)}`);
  return out;
};
const summary = (rec) => { const sign = rec.samples.find((x) => x.veil);
  return `${rec.events} changes, the veil after ${sign ? Math.round(sign.t) : '-'} ms, the card ${rises(rec.samples, 'card')} time(s), done after ${rec.done === null ? '-' : Math.round(rec.done)} ms`; };
/** The dowel slider dragged in the page: `n` input events `ms` apart, from `from` by `step`. */
const dragSlider = (page, n, ms, from, step) => page.evaluate(async (n, ms, from, step) => {
  const d = document.getElementById('d');
  for (let i = 1; i <= n; i++) {
    d.value = String(Math.round((from + step * i) * 100) / 100); d.dispatchEvent(new Event('input', { bubbles: true }));
    await new Promise((r) => setTimeout(r, ms));
  }
}, n, ms, from, step);
/** Settle on a product at a dowel (built), then the keys on screen. */
const settle = async (t, product, rod) => { await t.select({ product, rod }); await new Promise((r) => setTimeout(r, 200)); return (await t.state()).doneId; };

Object.assign(CHECKS, {
  'loader-drag': async (t) => {
    await installTracker(t.page);
    const run = async (label, product, rod, drive) => {
      const prev = await settle(t, product, rod);
      const rec = t.page.evaluate((p) => window.__track(p), prev);
      await drive();
      const r = await rec, p = trackProblems(r);
      t.check(p.length === 0, `${label}: ${summary(r)}${p.length ? `: ${p.join('; ')}` : ''}`);
      return r;
    };
    // 40 input events 16 ms apart (a 60 Hz drag), then 8 ms apart (120 Hz), and the old 50 ms
    await run('the slider dragged at 16 ms (60 Hz), 22.05 to 24', 'band', 22, () => dragSlider(t.page, 40, 16, 22, 0.05));
    await run('the slider dragged at 8 ms (120 Hz), 80 steps', 'hook-clamp', 24, () => dragSlider(t.page, 80, 8, 24, -0.025));
    await run('the slider dragged at 50 ms, 16 steps', 'hook-clamp', 22, () => dragSlider(t.page, 16, 50, 22, 0.25));
    // negative: the veil's timer restarted at every change (the bug): the 16 ms drag shows nothing and leaves the parts
    // looking current
    await t.page.evaluate(() => window.__gen.loaderTiming({ restartVeil: true }));
    const prev = await settle(t, 'band', 24);
    const rec = t.page.evaluate((p) => window.__track(p), prev);
    await dragSlider(t.page, 40, 16, 24, -0.05);
    const neg = await rec;
    await t.page.evaluate(() => window.__gen.loaderTiming({ restartVeil: false }));
    const p = trackProblems(neg);
    t.check(p.some((x) => /the veil came \d+ ms|no veil/.test(x)) && p.some((x) => /drawn as current/.test(x)),
      `negative, the veil's timer restarted at every change: caught (${p.join('; ')})`);
  },
  'loader-long-typing': async (t) => {
    await installTracker(t.page);
    const run = async (label, product, rod, drive) => {
      const prev = await settle(t, product, rod);
      const rec = t.page.evaluate((p) => window.__track(p), prev);
      await drive();
      const r = await rec, p = trackProblems(r);
      return { r, p, line: `${label}: ${summary(r)}${p.length ? `: ${p.join('; ')}` : ''}` };
    };
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    // a long drag with the real mouse: 4 s back and forth over the slider, a move every 16 ms
    let x = await run('the slider dragged with the mouse for 4 s', 'band', 22, async () => {
      const b = await (await t.page.$('#d')).boundingBox();
      const at = (rod) => b.x + 8 + (b.width - 16) * (rod - 18) / 8, y = b.y + b.height / 2;
      await t.page.mouse.move(at(22), y); await t.page.mouse.down();
      const t0 = Date.now();
      for (let i = 0; Date.now() - t0 < 4000; i++) { await t.page.mouse.move(at(22 + 2 * Math.abs(Math.sin(i / 40))), y); await sleep(16); }
      await t.page.mouse.up();
    });
    t.check(x.p.length === 0 && x.r.events > 50 && x.r.last > 3500, `${x.line}, the last change after ${Math.round(x.r.last)} ms`);
    // typing fast into the dowel's number field: the text is an edit until Enter commits it; then the sign
    x = await run('24.5 typed into the dowel field, a key every 16 ms, then Enter', 'band', 22, async () => {
      await t.page.focus('#dnum'); await t.page.$eval('#dnum', (e) => e.select());
      await t.page.keyboard.type('24.5', { delay: 16 });
      await t.page.keyboard.press('Enter');
    });
    const typed = (await t.state()).selection.rod;
    t.check(x.p.length === 0 && typed === 24.5, `${x.line}, the dowel now ${typed}`);
    // the arrow key held in the number field: every step is a committed change, 16 ms apart
    const arrows = async () => { await t.page.focus('#dnum'); for (let i = 0; i < 30; i++) { await t.page.keyboard.press('ArrowUp'); await sleep(16); } };
    x = await run('the up arrow held in the dowel field, 30 steps 16 ms apart', 'band', 22, arrows);
    t.check(x.p.length === 0 && x.r.events >= 30, x.line);
    // negative: the timer restarted at every change, the same arrow key
    await t.page.evaluate(() => window.__gen.loaderTiming({ restartVeil: true }));
    x = await run('negative', 'band', 22, arrows);
    await t.page.evaluate(() => window.__gen.loaderTiming({ restartVeil: false }));
    t.check(x.p.some((y) => /the veil came \d+ ms|no veil/.test(y)), `negative, the veil's timer restarted at every change, the arrow key held: caught (${x.p.join('; ')})`);
  },
});

// The kit's progress once showed "Rail piece E2K (2 rods)" and "Rear saddle" for a second or
// so, and the texts check only looked once a kit was done. Every text the worker can send is said in the page's words
// (app.ts onMessage: texts.ts kitProgressText, plainWords).
Object.assign(CHECKS, {
  // statically, everything that can carry a part's label: a kit's progress names every part of each whole set it makes
  // (worker.ts kit: the sets of kitPlan's lines, all their parts), so every kit of both mounts at six dowels, every rail
  // layout as a kit (1 to 10 dowels at ten spacings on eight beds), every hook at three reaches; the loader and the table
  // name the parts of the plan, so every product at six dowels, every hook and every rail layout. All said as the page
  // says them. Negative: the library's own labels
  'progress-labels': async (t) => {
    const { plan, kitPlan, DEFAULT_SELECTION, DEFAULT_KIT, PRODUCTS } = await import('./catalog.ts');
    const { kitProgressText } = await import('./texts.ts');
    const { family } = await import('../src/families/index.ts');
    const { partsOf } = await import('../src/lib/family.ts');
    const RODS = [18, 19, 21.5, 22, 24, 26], PITCHES = [62, 70, 80, 90, 100, 110, 130, 150, 175, 195], BEDS = [200, 220, 240, 260, 280, 300, 320, 340];
    const all = DEFAULT_KIT.items.map((i) => ({ ...i, qty: 1 }));
    const kitSets = new Map(), pageParts = new Map();
    let kits = 0, plans = 0;
    const kit = (x) => { const k = kitPlan({ ...structuredClone(DEFAULT_KIT), items: all, ...x }); if (k.refusal) return; kits++;
      for (const l of k.lines) kitSets.set(JSON.stringify([l.set.family, l.set.rod, l.set.fits, l.set.options]), l.set); };
    const page = (x) => { const p = plan({ ...structuredClone(DEFAULT_SELECTION), ...x }); if (p.refusal) return; plans++;
      for (const part of p.parts) pageParts.set(part.label, part.family); };
    for (const rod of RODS) {
      for (const mount of ['band', 'rail']) kit({ rod, mount });
      for (const { id } of PRODUCTS) page({ product: id, rod });
    }
    for (const reach of [35, 45, 55]) {
      kit({ items: all.map((i) => ({ ...i, reach })) });
      for (const kind of ['j', 'horn', 'soft']) page({ product: 'hooks', hook: { kind, reach } });
    }
    for (let n = 1; n <= 10; n++) for (const pitch of PITCHES) for (const maxLen of BEDS) {
      kit({ mount: 'rail', n, pitch, maxLen }); page({ product: 'rail', rail: { n, pitch, maxLen } });
    }
    const labels = new Set(), families = new Set();
    for (const s of kitSets.values()) {
      const f = family(s.family);
      families.add(s.family);
      for (const spec of partsOf(f, f.params(s.rod, s.fits, s.options)).filter((x) => !x.feature)) labels.add(spec.label);
    }
    const said = [...[...labels].map((label) => kitProgressText({ step: 'part', index: 1, count: 14, label })),
      ...[...families].map((f) => kitProgressText({ step: 'check', family: f })), kitProgressText({ step: 'zip' }), ...pageParts.keys()];
    const bad = said.filter((x) => wordsIn(x).length);
    t.check(kits > 500 && labels.size > 20 && pageParts.size > 20 && bad.length === 0,
      `${labels.size} part labels in ${kits} kits (${kitSets.size} sets), ${pageParts.size} part names in ${plans} plans, as the kit's progress, the loader and the table say them: ${bad.join(' | ') || 'no project word, no "rod"'}`);
    const raw = [...labels].filter((l) => wordsIn(`Building 1/14: ${l}`).length);
    t.check(raw.some((l) => /^Rail piece E\d+K/.test(l)) && raw.includes('Rear saddle') && raw.includes('Front saddle'),
      `negative, the library's own labels said as they are: caught (${raw.length}: ${raw.slice(0, 4).join(', ')}, ...)`);
  },
  // live: every text the kit's status, the loader (veil, card, pill) and the parts table show, at every change and every
  // frame (liveCollector), in three checks (as one check it took 25 to 29 s under load, too
  // close to 30): texts-live-make, while a rail and a hook clamp are made at a new dowel; texts-live-kit, while a rail kit
  // with a J hook is made at that dowel (the rail's pieces, the hook clamp's halves; every label is
  // checked statically above); texts-live-negative, the same collector catching a raw label shown for 40 ms in the kit's
  // status and in the loader
  'texts-live-make': async (t) => {
    await liveCollector(t);
    await t.select({ product: 'band', rod: 22 });
    await t.page.evaluate(() => window.__liveStart());
    await t.select({ product: 'rail', rod: LIVE_ROD });
    await t.select({ product: 'hook-clamp', rod: LIVE_ROD });
    const made = await t.page.evaluate(() => window.__liveStop());
    const bad = made.flatMap((x) => wordsIn(x).map((w) => `'${w}' in '${x.slice(0, 90)}'`));
    t.check(bad.length === 0 && made.some((x) => /rail piece \(/.test(x)) && made.some((x) => /Back half/.test(x)),
      `${made.length} texts while the rail and the hook clamp were made at Ø${LIVE_ROD} (e.g. '${made.find((x) => /rail piece \(/.test(x))?.slice(0, 60)}'): ${bad.slice(0, 4).join(' | ') || 'no project word, no "rod"'}`);
  },
  'texts-live-kit': async (t) => {
    await liveCollector(t);
    await t.select({ product: 'band', rod: LIVE_ROD });
    await t.page.evaluate(() => window.__liveStart());
    const zip = await t.page.evaluate((k) => window.__gen.kit(k).then((z) => !!z),
      { mount: 'rail', n: 5, items: (await import('./catalog.ts')).DEFAULT_KIT.items.map((i) => ({ ...i, qty: i.id === 'hook-j' ? 1 : 0 })) });
    const kit = await t.page.evaluate(() => window.__liveStop());
    const progress = kit.filter((x) => /^Building \d+\/\d+: /.test(x));
    const bad = kit.flatMap((x) => wordsIn(x).map((w) => `'${w}' in '${x.slice(0, 90)}'`));
    t.check(bad.length === 0 && zip && progress.some((x) => /Left rail piece \(2 dowels\)/.test(x)) && progress.some((x) => /Back half/.test(x)),
      `${kit.length} texts while a rail kit with a J hook was made at Ø${LIVE_ROD} (${progress.length} progress lines, e.g. '${progress.find((x) => /Back half/.test(x))}'): ${bad.slice(0, 4).join(' | ') || 'no project word, no "rod"'}`);
  },
  'texts-live-negative': async (t) => {
    await liveCollector(t);
    await t.select({ product: 'band', rod: 22 });
    // negative: a raw label on screen for 40 ms only
    await t.page.evaluate(() => window.__liveStart());
    await t.page.evaluate(async () => {
      const k = document.getElementById('kitStatus'), steps = document.getElementById('loaderSteps');
      const was = [k.textContent, steps.innerHTML];
      k.textContent = 'Building 1/14: Rail piece E2K (2 rods)'; steps.insertAdjacentHTML('beforeend', '<li><span></span><span>Rear saddle</span></li>');
      await new Promise((r) => setTimeout(r, 40));
      k.textContent = was[0]; steps.innerHTML = was[1];
    });
    const neg = (await t.page.evaluate(() => window.__liveStop())).flatMap((x) => wordsIn(x));
    t.check(neg.some((w) => /rods/.test(w)) && neg.some((w) => /saddle/i.test(w)) && neg.some((w) => /Rail piece E2K/.test(w)),
      `negative, the library's labels on screen for 40 ms: caught (${[...new Set(neg)].join(', ')})`);
  },
});
/** The dowel the live checks make things at: nothing is built at it before they start. */
const LIVE_ROD = 23.65;
/** Every text the kit's status, the loader and the parts table show, at every change (a mutation observer) and every
 *  frame: window.__liveStart() starts it, window.__liveStop() returns what was seen. */
const liveCollector = (t) => t.page.evaluate(() => {
  const els = () => ['kitStatus', 'overlay', 'loaderQuick', 'parts'].map((id) => document.getElementById(id)).filter(Boolean);
  window.__liveStart = () => {
    const seen = new Set(), note = () => { for (const el of els()) seen.add(el.textContent.replace(/\s+/g, ' ').trim()); };
    const mo = new MutationObserver(note);
    for (const el of els()) mo.observe(el, { subtree: true, childList: true, characterData: true });
    let on = true;
    const tick = () => { if (on) { note(); requestAnimationFrame(tick); } };
    requestAnimationFrame(tick);
    window.__liveStop = () => { on = false; mo.disconnect(); note(); return [...seen]; };
  };
});

// The wording rules: what must survive wherever the texts moved, each with its negative.
Object.assign(CHECKS, {
  'copy-rules': async (t) => {
    const { kitPlan, DEFAULT_KIT } = await import('./catalog.ts');
    // the Ring holder's limit: in its blurb, under the picker, visible in the very task that picks it (no build waited
    // for), at 360 px too; and in the kit's text file
    const LIMIT = /resting on the ring by a shoulder or head; grip alone is not proven/;
    const pickRing = () => t.page.evaluate(() => {
      window.__gen.select({ product: 'ring-holder' });
      const b = document.getElementById('blurb'), p = document.getElementById('products').getBoundingClientRect(), r = b.getBoundingClientRect();
      return { text: b.checkVisibility() ? b.textContent : '', gap: Math.round(r.top - p.bottom) };
    });
    await t.select({ product: 'band' });
    let ring = await pickRing();
    t.check(LIMIT.test(ring.text) && ring.gap >= 0 && ring.gap < 60, `the Ring holder picked: its limit shown at once, ${ring.gap} px under the picker ('${ring.text}')`);
    await t.page.setViewport({ width: 360, height: 760 });
    await t.select({ product: 'band' });
    ring = await pickRing();
    t.check(LIMIT.test(ring.text) && ring.gap >= 0 && ring.gap < 60, `at 360 px too: ${ring.gap} px under the picker`);
    await t.page.setViewport({ width: 1440, height: 900 });
    const text = kitPlan({ ...structuredClone(DEFAULT_KIT), items: DEFAULT_KIT.items.map((i) => ({ ...i, qty: i.id === 'ring-holder' ? 1 : 0 })) }).text['parts-and-hardware.txt'];
    const KIT_LIMIT = /Item must rest on the ring by a shoulder or head; grip alone is not proven\./;
    t.check(KIT_LIMIT.test(text) && /Not load-rated\./.test(text), 'the kit\'s text file: the Ring holder\'s limit and "Not load-rated."');
    t.check(!LIMIT.test('A ring that holds a round item by its neck.') && !KIT_LIMIT.test(text.replace('; grip alone is not proven', '')),
      'negative, the limit dropped from the blurb or the text file: caught');
    // the dowel spacing on wall clamps changes no file: said under the field for wall clamps, not for the rail
    const note = async (mount) => { await t.page.evaluate((m) => { const e = document.getElementById('kitMount'); e.value = m; e.dispatchEvent(new Event('change', { bubbles: true })); }, mount);
      return t.page.$eval('#kitPitchNote', (e) => (e.checkVisibility() ? e.textContent : '')); };
    const band = await note('band'), rail = await note('rail');
    await note('band');
    t.check(/no file change/.test(band) && rail === '', `the spacing's note: '${band}' for wall clamps, none for the rail`);
    // no empty box anywhere a removed text was, for every product, at a desktop and a 360 px phone: a displayed element
    // with nothing in it (even at no height, its margins take space). The status line, the kit's reason and the kit's
    // status keep their line empty on purpose, so that nothing jumps when they fill. Negative: an empty paragraph put in
    const LIVE = ['status', 'kitWhy', 'kitStatus'];
    const empties = () => t.page.evaluate((live) => [...document.querySelectorAll('#gen p, #gen ul, #gen h3, #gen .warnbox, #gen #piecesBox, #gen #stressBox, #kitBox p, #kitBox ul')]
      .filter((e) => e.checkVisibility() && !live.includes(e.id) && !e.textContent.trim() && !e.querySelector('img, svg, canvas, input, button, table'))
      .map((e) => e.id || `${e.tagName.toLowerCase()}.${e.className}`), LIVE);
    const seen = [];
    for (const width of [1440, 360]) {
      await t.page.setViewport({ width, height: 900 });
      for (const product of ['band', 'rail', 'hook-clamp', 'hooks', 'ring-holder', 'u-holder']) {
        await t.select({ product });
        seen.push(...(await empties()).map((e) => `${width} px, ${product}: ${e}`));
      }
    }
    await t.page.setViewport({ width: 1440, height: 900 });
    t.check(seen.length === 0, `no empty box on any product at 1440 and 360 px: ${seen.join(', ') || 'none'}`);
    await t.page.evaluate(() => document.querySelector('#gen .out').insertAdjacentHTML('beforeend', '<p class="fine" id="negEmpty"></p>'));
    const neg = await empties();
    await t.page.evaluate(() => document.getElementById('negEmpty').remove());
    t.check(neg.includes('negEmpty'), 'negative, an empty paragraph put in: caught');
    // the disabled buttons' reasons are true: a part that failed leaves its set unchecked, which they say (not
    // "checking fit": nothing is); a stopped builder rebuilds nothing, which they say (not "rebuilding")
    await t.select({ product: 'band', rod: 22 }, { code: 'band-front', kind: 'throw' });
    let why = await t.page.evaluate(() => window.__gen.blocked());
    t.check(why['band/band-support'] === 'fit not checked: a part failed', `a part failed: the others say '${why['band/band-support']}'`);
    await t.page.evaluate(() => { window.__builder.w.terminate(); window.__builder.w.dispatchEvent(new ErrorEvent('error', { message: 'stopped by the check' })); });
    await t.page.evaluate(() => window.__gen.select({ rod: 23 }));
    why = await t.page.evaluate(() => [Object.values(window.__gen.blocked())[0], window.__gen.kitOff(), document.getElementById('status').textContent]);
    const card = await t.page.evaluate(() => document.getElementById('overlay').textContent.replace(/\s+/g, ' ').trim());
    t.check(why[0] === 'builder stopped; reload the page' && why[1] === why[0] && /Builder stopped: .*Reload the page\./.test(why[2]) && /Builder stopped\. Reload the page\./.test(card),
      `the builder stopped, a setting changed: the buttons say '${why[0]}', the kit '${why[1]}', the status '${why[2]}', the card '${card}'`);
  },
  // A part shown with the product (the hook clamp a hook hangs in) that fails: the status counts it,
  // so the table says which part and why, and every download and the kit are off with that reason. Negatives: the
  // failure's row taken out of the table, and a download button turned back on, are each caught.
  'context-failure': async (t) => {
    await t.select({ product: 'hooks' }, { code: 'clamp-front', kind: 'throw' });
    const ok = await t.page.evaluate(pointsAtWhatItSays);
    t.check(ok.problems.length === 0 && /3 of 4 parts built; see errors below\./.test(ok.status) && ok.rows.some((r) => /^Front half \(shown with it\) failed to build: injected failure \(test hook\)\. Downloads and kit are off\.$/.test(r)),
      `a context part failed: the status '${ok.status}', the table '${ok.rows.join(' | ')}', ${ok.problems.join('; ') || 'every control off with its reason'}`);
    t.check(ok.reasons.length > 0 && ok.reasons.every((r) => r === 'Front half (shown with it) failed to build') && ok.kitWhy === 'Front half (shown with it) failed to build.',
      `their reason: '${[...new Set(ok.reasons)].join(' | ')}', the kit's '${ok.kitWhy}'`);
    await t.page.evaluate(() => { document.querySelector('#parts button').disabled = false; });
    const neg2 = await t.page.evaluate(pointsAtWhatItSays);
    await t.page.evaluate(() => { document.querySelector('#parts button').disabled = true; document.querySelector('#parts tr[data-context]').remove(); });
    const neg1 = await t.page.evaluate(pointsAtWhatItSays);
    t.check(neg1.problems.some((x) => /no row says why/.test(x)) && neg2.problems.some((x) => /enabled/.test(x)),
      `negatives, the failure's row taken out / a button turned back on: caught ('${neg1.problems[0]}' / '${neg2.problems[0]}')`);
  },
  // A stopped builder turns every download and the kit off at once with its reason, from any state:
  // after a success (all on before), during a build, during a kit, while a field is being typed in. Negative: a button
  // turned back on after the stop is caught.
  'stopped-after-success': async (t) => {
    await t.select({ product: 'band' });
    const before = await t.page.evaluate(controlsNow);
    await t.page.evaluate(stopBuilder);
    await new Promise((r) => setTimeout(r, 300));
    const after = await t.page.evaluate(controlsNow);
    t.check(before.enabled.length === 9 && stoppedProblems(after).length === 0,
      `after a success (${before.enabled.length} controls on): ${stoppedProblems(after).join('; ') || `all ${after.count} off, '${after.titles[0]}', the kit '${after.kitWhy}', the status '${after.status}'`}`);
    await t.page.evaluate(() => { document.querySelector('#parts button').disabled = false; });
    const neg = await t.page.evaluate(controlsNow);
    t.check(stoppedProblems(neg).some((x) => /enabled/.test(x)), 'negative, a button turned back on after the stop: caught');
  },
  'stopped-during-build': async (t) => {
    await t.select({ product: 'band' });
    await t.page.evaluate(() => { window.__gen.select({ product: 'u-holder' }); });
    await t.page.waitForFunction(() => window.__gen.state().busy, { polling: 10 });
    await t.page.evaluate(stopBuilder);
    await new Promise((r) => setTimeout(r, 300));
    const after = await t.page.evaluate(controlsNow);
    t.check(stoppedProblems(after).length === 0, `during a build: ${stoppedProblems(after).join('; ') || `all ${after.count} off, '${after.titles[0]}', the kit '${after.kitWhy}'`}`);
  },
  'stopped-during-kit': async (t) => {
    await t.select({ product: 'band' });
    await t.page.evaluate(() => {
      const set = (el, v) => { el.value = String(v); el.dispatchEvent(new Event('change', { bubbles: true })); };
      set(document.querySelector('#kitItems input[data-id="hook-j"][data-f="qty"]'), '1');
      document.getElementById('kitGo').click();
    });
    await t.page.waitForFunction(() => /Making|Building|part|Checking/i.test(document.getElementById('kitStatus').textContent), { polling: 10 });
    await t.page.evaluate(stopBuilder);
    await new Promise((r) => setTimeout(r, 300));
    const after = await t.page.evaluate(controlsNow);
    t.check(stoppedProblems(after).length === 0 && /^Kit failed: builder stopped; reload the page$/.test(after.kitStatus),
      `during a kit: ${stoppedProblems(after).join('; ') || `all ${after.count} off, the kit '${after.kitWhy}', its status '${after.kitStatus}'`}`);
  },
  'stopped-while-typing': async (t) => {
    await t.select({ product: 'band' });
    await t.page.$eval('#dnum', (e) => { e.focus(); e.value = '25'; e.dispatchEvent(new Event('input', { bubbles: true })); });
    const typing = await t.page.evaluate(controlsNow);
    await t.page.evaluate(stopBuilder);
    await new Promise((r) => setTimeout(r, 300));
    const after = await t.page.evaluate(controlsNow);
    t.check(typing.titles[0] === 'editing a value' && stoppedProblems(after).length === 0,
      `while typing ('${typing.titles[0]}' before): ${stoppedProblems(after).join('; ') || `all ${after.count} off, '${after.titles[0]}', the kit '${after.kitWhy}'`}`);
  },
});

/** The hook `what` ('stl', 'step': the export hook; 'kit': the kit hook) with `action` done in its final read's own
 *  resolution, ahead of the hook's continuation (evaluated in the page): its outcome. */
function hookWithChangeAtRead([what, action]) {
  return new Promise((resolve) => {
    const read = Blob.prototype.arrayBuffer;
    Blob.prototype.arrayBuffer = function (...args) {
      Blob.prototype.arrayBuffer = read;
      return read.apply(this, args).then((buffer) => {
        if (action === 'typing') { const e = document.getElementById('dnum'); e.focus(); e.value = '25'; e.dispatchEvent(new Event('input', { bubbles: true })); }
        if (action === 'settings') window.__gen.select({ rod: 25.4 });
        if (action === 'stop') { window.__builder.w.terminate(); window.__builder.w.dispatchEvent(new ErrorEvent('error', { message: 'stopped in the final read' })); }
        return buffer;
      });
    };
    const r = what === 'kit' ? window.__gen.kit({ n: 1 }) : window.__gen.exportFile('band/band-cap', what);
    r.then((b) => resolve({ bytes: b ? b.length : 0, kitStatus: document.getElementById('kitStatus').textContent }),
      (e) => resolve({ refused: e.message, kitStatus: document.getElementById('kitStatus').textContent }));
  });
}
const TICK_REASON = { typing: 'editing a value', settings: 'settings changed during build', stop: 'builder stopped; reload the page' };
/** What is wrong with a hook's outcome after `action` before its gate ([] when it was refused with that reason). */
function tickProblems(what, action, o) {
  const why = TICK_REASON[action], out = [];
  if (o.bytes) out.push(`${o.bytes} base64 characters handed over`);
  if (what === 'kit' ? o.kitStatus !== `Kit not saved: ${why}.` : o.refused !== `no download: ${why}`) out.push(`said '${o.refused ?? o.kitStatus}'`);
  return out;
}
async function gateTick(t, what, actions = ['typing', 'settings', 'stop'], control = true) {
  await t.select({ product: 'band' });
  const idle = () => t.page.waitForFunction(() => { const g = window.__gen.state(); return !g.busy && !g.loading; }, { timeout: 20_000, polling: 20 });
  if (control) {
    const c = await t.page.evaluate(hookWithChangeAtRead, [what, 'none']);
    t.check(c.bytes > 1000, `${what}: with no change in its final read, the hook hands its bytes over (${c.bytes} base64 characters)`);
  }
  for (const action of actions) {
    const o = await t.page.evaluate(hookWithChangeAtRead, [what, action]);
    const bad = tickProblems(what, action, o);
    t.check(bad.length === 0, `${what}, ${action} in the final read's resolution (before the gate): ${bad.join('; ') || `refused ('${o.refused ?? o.kitStatus}')`}`);
    if (action === 'typing') {                                              // committed back: the page as before
      await t.page.$eval('#dnum', (e) => { e.value = '22'; e.dispatchEvent(new Event('change', { bubbles: true })); e.blur(); });
      await idle();
    }
    if (action === 'settings') { await t.page.evaluate(() => window.__gen.select({ rod: 22 })); await idle(); }
  }
  const old = tickProblems(what, 'settings', what === 'kit' ? { bytes: 9273784, kitStatus: 'Kit ready: 8 STLs + parts list (7.0 MB).' } : { bytes: 407848, kitStatus: '' });
  t.check(old.length === 2, `negative, its bytes handed over after a change before its gate: caught (${old.join('; ')})`);
}
/** The builder stopped (evaluated in the page), with this message. */
function stopBuilderWith(message) {
  window.__builder.w.terminate();
  window.__builder.w.dispatchEvent(new ErrorEvent('error', { message }));
}
/** What a visitor sees after a stop (evaluated in the page). */
function pageAfterStop() {
  const g = window.__gen.state();
  return { status: document.getElementById('status').textContent, card: document.getElementById('loaderRefusal').textContent,
    phase: document.getElementById('viewer').dataset.phase, doneId: g.doneId, fatal: g.fatal,
    enabled: [...document.querySelectorAll('#parts button, #kitGo')].filter((b) => !b.disabled).length, kitOff: window.__gen.kitOff() };
}
function lateReplyProblems(a) {
  const out = [];
  if (!/^Builder stopped: .*Reload the page\.$/.test(a.status)) out.push(`the status '${a.status}'`);
  if (a.phase !== 'fatal' || a.card !== 'Builder stopped. Reload the page.') out.push(`the card '${a.card}' (${a.phase})`);
  if (a.enabled || a.kitOff !== 'builder stopped; reload the page') out.push(`${a.enabled} controls on, the kit '${a.kitOff}'`);
  return out;
}
/** The builder stops during the final read of a result's bytes (the first Blob.arrayBuffer after the reply: the stop
 *  while the native read runs); the result must be refused with the stopped reason, nothing handed over. */
async function stopDuringRead(t, what) {
  await t.select({ product: 'band' });
  const outcome = await t.page.evaluate((w) => new Promise((resolve) => {
    const read = Blob.prototype.arrayBuffer;
    Blob.prototype.arrayBuffer = function (...args) {
      const pending = read.apply(this, args);
      Blob.prototype.arrayBuffer = read;
      window.__builder.w.terminate();
      window.__builder.w.dispatchEvent(new ErrorEvent('error', { message: 'stopped during the final byte read' }));
      return pending;
    };
    const r = w === 'kit' ? window.__gen.kit({ n: 1 }) : window.__gen.exportFile('band/band-cap', w);
    r.then((b) => resolve({ bytes: b ? b.length : 0 }), (e) => resolve({ refused: e.message }));
  }), what);
  const after = await t.page.evaluate(() => ({ fatal: window.__gen.state().fatal, kitStatus: document.getElementById('kitStatus').textContent }));
  const bad = readProblems(what, outcome, after);
  t.check(bad.length === 0, `${what.toUpperCase()}, the builder stopped during its final byte read: ${bad.join('; ') || `refused ('${outcome.refused ?? ''}'${what === 'kit' ? `, the kit '${after.kitStatus}'` : ''})`}`);
  const old = readProblems(what, { bytes: { kit: 9273784, stl: 407848, step: 50368 }[what] }, { ...after, kitStatus: what === 'kit' ? 'Kit ready: 8 STLs + parts list (7.0 MB).' : '' });
  t.check(old.length > 0, `negative, its bytes handed over after the stop (the old behaviour): caught (${old.join('; ')})`);
}
function readProblems(what, outcome, after) {
  const out = [];
  if (!after.fatal) out.push('the builder did not stop');
  if (outcome.bytes) out.push(`${outcome.bytes} base64 characters handed over after the stop`);
  if (what === 'kit' ? outcome.bytes || after.kitStatus !== 'Kit not saved: builder stopped; reload the page.'
    : !/^no download: builder stopped; reload the page$/.test(outcome.refused ?? '')) out.push(`said '${outcome.refused ?? after.kitStatus}'`);
  return out;
}
// The page's controls now (evaluated in the page): the file buttons and the kit button, their reasons, the texts.
function controlsNow() {
  const all = [...document.querySelectorAll('#parts button, #kitGo')];
  return { count: all.length, enabled: all.filter((b) => !b.disabled).map((b) => b.id || b.closest('tr').dataset.key),
    titles: all.filter((b) => b.id !== 'kitGo').map((b) => b.title), kitTitle: document.getElementById('kitGo').title,
    kitWhy: document.getElementById('kitWhy').textContent, kitStatus: document.getElementById('kitStatus').textContent,
    status: document.getElementById('status').textContent, kitOff: window.__gen.kitOff() };
}
const STOPPED = 'builder stopped; reload the page';
/** What is wrong with the controls after the builder stopped ([] when every one is off with the reason). */
function stoppedProblems(c) {
  const out = [];
  if (c.enabled.length) out.push(`${c.enabled.length} enabled: ${c.enabled.join(', ')}`);
  if (!c.titles.length || c.titles.some((x) => x !== STOPPED)) out.push(`file buttons say '${[...new Set(c.titles)].join(' | ')}'`);
  if (c.kitTitle !== STOPPED || c.kitWhy !== 'Builder stopped; reload the page.' || c.kitOff !== STOPPED) out.push(`the kit says '${c.kitTitle}' / '${c.kitWhy}' / '${c.kitOff}'`);
  if (!/^Builder stopped: .*Reload the page\.$/.test(c.status)) out.push(`the status says '${c.status}'`);
  return out;
}
function stopBuilder() {
  window.__builder.w.terminate();
  window.__builder.w.dispatchEvent(new ErrorEvent('error', { message: 'stopped by the check' }));
}
/** The status and the table agree (evaluated in the page): a failed part, main or shown with it, has a row that says
 *  which and why, and while any part failed every download and the kit are off with a reason. */
function pointsAtWhatItSays() {
  const s = window.__gen.state(), problems = [];
  const status = document.getElementById('status').textContent;
  const rows = [...document.querySelectorAll('#parts tr.err td.msg')].map((td) => td.textContent);
  const failed = Object.entries(s.parts).filter(([, p]) => p.status === 'error');
  if (/see errors below/.test(status) && !failed.length) problems.push('the status points at errors and none failed');
  for (const [key, p] of failed) {
    const label = key === 'hook-clamp/clamp-front' ? 'Front half' : null;
    if (!rows.some((r) => r.includes(p.error) && (p.role === 'main' || (label && r.startsWith(label))))) problems.push(`${key} failed and no row says why`);
  }
  const buttons = [...document.querySelectorAll('#parts button, #kitGo')];
  if (failed.length && buttons.some((b) => !b.disabled)) problems.push(`${buttons.filter((b) => !b.disabled).length} controls enabled while a part failed`);
  return { status, rows, problems, reasons: buttons.filter((b) => b.id !== 'kitGo').map((b) => b.title), kitWhy: document.getElementById('kitWhy').textContent };
}

const PREPARE = { 'site-look': watchSite, 'site-scroll': watchSite, 'site-touch': watchSite, 'site-layout': watchSite, 'site-link': watchSite };
export const GROUPS = {
  defaults: ['defaults-band', 'defaults-hook-clamp', 'defaults-rail'],
  defaults2: ['defaults-hooks', 'defaults-ring-holder', 'loading'],
  loader: ['loader-steady', 'loader-drag', 'loader-long-typing'],
  heavy: ['defaults-u-holder', 'rail-n', 'rail-pitch', 'rail-bed', 'fits-hook-key'],
  values: ['download', 'rod', 'reach'],
  values2: ['ring-holder', 'fits-band', 'holder-dimensions', 'ring-dimensions', 'ring-small'],
  ui: ['refusal', 'warning', 'kit', 'guard', 'texts', 'ring-small-kit', 'gate-tick-kit-stop', 'kit-warnings'],
  ui2: ['invalid-input', 'mating-gate', 'kit-guards', 'holder-typing', 'holder-kit-typing', 'ring-forced'],
  ui3: ['kit-current-settings', 'stale-invalidation', 'kit-no-bypass', 'gate-tick-kit'],
  ui4: ['kit-while-typing', 'export-while-slider', 'race-export', 'race-kit', 'stop-read-stl', 'stop-read-step', 'stop-read-kit',
    'stop-late-reply', 'gate-tick-export'],
  kitpic: ['kit-drawings', 'kit-drawings-fresh', 'kit-contents', 'kit-contents-rail', 'kit-wall', 'kit-switch', 'kit-layout'],
  answers: ['kit-per-dowel', 'kit-follows', 'build-ahead', 'ahead-input', 'refusal-reasons'],
  live: ['progress-labels', 'texts-live-make', 'texts-live-kit', 'texts-live-negative', 'context-failure'],
  live2: ['copy-rules', 'stopped-after-success', 'stopped-during-build', 'stopped-during-kit', 'stopped-while-typing'],
  site: ['site-look', 'site-scroll', 'site-touch', 'site-layout', 'site-link', 'names'],
};

// The memory of this stage's whole process tree (node, Chrome and its helpers), sampled every 250 ms without blocking:
// printed at the end, and over 6 GB (10^9 bytes) the stage fails (AGENTS.md: every job <= 6 GB), as the sweeps do. The
// memory verdict is apart from the checks' count; --rss-limit <GB> lowers the limit to show it,
// and only lowers it: a value above 6 is refused (7 was once taken). rssLimit() holds the rule; its
// negatives are page.sh's `rss-limit` stage (`--rss-limit-selftest`).
const RSS_MAX_GB = 6;
function rssLimit(arg) {
  if (arg === undefined) return { gb: RSS_MAX_GB };
  const gb = Number(arg);
  if (!(gb > 0)) return { error: `--rss-limit needs a number of GB above 0, not '${arg}'` };
  if (gb > RSS_MAX_GB) return { error: `--rss-limit ${arg}: it can only lower the limit, at most ${RSS_MAX_GB} GB (AGENTS.md: every job <= 6 GB)` };
  return { gb };
}
if (argv.includes('--rss-limit-selftest')) {
  // the rule, then the command line itself: --rss-limit 7 must stop the run before anything starts
  const T = performance.now();
  const cases = [[undefined, 6], ['4', 4], ['6', 6], ['7', null], ['6.5', null], ['0', null], ['x', null]];
  let ok = true;
  for (const [arg, want] of cases) {
    const r = rssLimit(arg), good = want === null ? !!r.error : r.gb === want;
    ok &&= good;
    console.log(`  ${good ? 'ok  ' : 'FAIL'} --rss-limit ${arg ?? '(none)'}: ${r.error ?? `${r.gb} GB`}`);
  }
  const run = (() => { try { return { code: 0, out: execFileSync(process.execPath, [...process.execArgv, fileURLToPath(import.meta.url), '--rss-limit', '7', '--check', 'site-link'], { stdio: 'pipe', timeout: 20_000 }).toString() }; }
    catch (e) { return { code: e.status, out: `${e.stdout ?? ''}${e.stderr ?? ''}` }; } })();
  const refused = run.code === 1 && /can only lower the limit/.test(run.out) && !/serving/.test(run.out);
  ok &&= refused;
  console.log(`  ${refused ? 'ok  ' : 'FAIL'} negative, smoke.mjs --rss-limit 7: ${refused ? 'refused before anything started' : `NOT refused (exit ${run.code}): ${run.out.trim().slice(0, 200)}`}`);
  console.log(`${ok ? 'PASS' : 'FAIL'} --rss-limit only lowers the 6 GB limit (${sec(T)})`);
  process.exit(ok ? 0 : 1);
}
const rss = rssLimit(argv.includes('--rss-limit') ? argv[argv.indexOf('--rss-limit') + 1] : undefined);
if (rss.error) { console.log(`FAIL generator page smoke: ${rss.error}`); process.exit(1); }
const RSS_LIMIT_GB = rss.gb;
if (argv.includes('--list')) { console.log(Object.entries(GROUPS).map(([g, c]) => `${g}: ${c.join(', ')}`).join('\n')); process.exit(0); }
// --group / --check: every name one of them, at least one check selected (a run of nothing is never a pass)
const pick = (flag) => (argv.includes(flag) ? (argv[argv.indexOf(flag) + 1] ?? '').split(',') : null);
const groups = pick('--group'), picked = pick('--check');
const noGroup = (groups ?? []).filter((g) => !GROUPS[g]);
if (noGroup.length) { console.log(`FAIL generator page smoke: no such group: ${noGroup.map((g) => JSON.stringify(g)).join(', ')} (--list)`); process.exit(1); }
const names = groups ? groups.flatMap((g) => GROUPS[g]) : picked ?? Object.keys(CHECKS);
if (!names.length) { console.log('FAIL generator page smoke: the selection names no check'); process.exit(1); }
const SUBSET = names.length < Object.keys(CHECKS).length;
const unknown = names.filter((n) => !CHECKS[n]);
if (unknown.length) { console.log(`FAIL generator page smoke: no such check: ${unknown.map((n) => JSON.stringify(n)).join(', ')} (--list)`); process.exit(1); }
// Preflight: the builds the checks compare with must be there and whole, or nothing here is worth starting. Most checks
// need every family's build and the band's sweep; the few in NEEDS need only what is listed there (the built-folder
// check, sitecheck.mjs browser, runs defaults-band and site-link on a site built elsewhere).
const NEEDED = ['band', 'hook-clamp', 'rail', 'accessories'];
const NEEDS = { 'defaults-band': ['band'], 'site-link': [], 'site-look': [] };
const needed = names.every((n) => n in NEEDS) ? [...new Set(names.flatMap((n) => NEEDS[n]))] : [...NEEDED, 'band sweep'];
{
  const missing = needed.filter((f) => f !== 'band sweep').filter((f) => { try { return !Object.values(buildOf(f).parts).every((p) => p.ok); } catch { return true; } });
  if (needed.includes('band sweep') && !existsSync(join(OUT, 'band', 'sweep.json'))) missing.push('band sweep');
  if (missing.length) {
    console.log(`FAIL generator page smoke: ${missing.join(', ')} missing or failed in ${OUT}: run check.sh, check-rail.sh and check-accessories.sh first`);
    process.exit(1);
  }
}
// --site <dir>: the checks run against a site already built (the build-only command's folder), served from its root by
// the plain static server, instead of a site built here (demo/sitecheck.mjs browser)
const SITE_ARG = argv.includes('--site') ? argv[argv.indexOf('--site') + 1] : null;
const demo = SITE_ARG
  ? await serveStatic(SITE_ARG, 0).then(({ origin, close }) => ({ url: `${origin}/generator/`, home: `${origin}/`, outDir: SITE_ARG, bundleMs: 0, close }))
  : await startDemo({ port: 0 });                                  // built/<digest>/ in the dependency cache
// At most PARALLEL pages at once (each its own renderer and builder, about 0.45 GiB): a stage's memory is bounded by it
// (page-values.sh peaked at 5.75 GB with ten pages side by side, 0.25 GB under the 6 GB rule of
// ../../AGENTS.md). The longest checks start first (WEIGHT: their measured seconds, 2026-11-28; any other check 5), so a
// stage still takes about its longest check. Each check is timed from the start of its own page.
/** A file of the site under test by the name the pages use (generator/app.js), wherever the build put it (r/<digest>/). */
const built = (rel) => join(demo.outDir, siteFiles(demo.outDir).physical(rel));
const PARALLEL = Math.max(1, Number(argv.includes('--parallel') ? argv[argv.indexOf('--parallel') + 1] : 5));
const WEIGHT = { 'gate-tick-kit': 13, 'ring-small': 13, texts: 13, 'holder-kit-typing': 11, warning: 11, 'race-export': 9,
  'holder-typing': 9, 'kit-current-settings': 9, 'ring-holder': 9, 'holder-dimensions': 9, 'race-kit': 8.5, 'ring-small-kit': 8,
  kit: 8, 'stop-read-kit': 8, 'gate-tick-kit-stop': 7, 'ring-forced': 7,
  'texts-live-make': 12, 'texts-live-kit': 12, 'loader-drag': 17, 'build-ahead': 16, 'loader-long-typing': 15, 'kit-contents': 15, 'copy-rules': 13, names: 11,
  'kit-contents-rail': 10, 'ahead-input': 9, loading: 9, 'loader-steady': 9, 'site-touch': 8 };
const order = [...names].sort((a, b) => (WEIGHT[b] ?? 5) - (WEIGHT[a] ?? 5));
console.log(`${SITE_ARG ? `the site in ${SITE_ARG}` : `bundle ${demo.bundleMs} ms`}, serving ${demo.url}; ${names.length} checks, at most ${PARALLEL} pages at once`);
let peakRss = 0, peakProcs = 0, sampling = true;
function sampleTree() {
  execFile('ps', ['-A', '-o', 'pid=,ppid=,rss='], (err, out) => {
    if (!err) {
      const kids = new Map(), rss = new Map();
      for (const line of out.split('\n')) {
        const [pid, ppid, kb] = line.trim().split(/\s+/).map(Number);
        if (!Number.isFinite(kb)) continue;
        rss.set(pid, kb); kids.set(ppid, [...(kids.get(ppid) ?? []), pid]);
      }
      let total = 0, n = 0;
      for (const stack = [process.pid]; stack.length;) { const p = stack.pop(); total += rss.get(p) ?? 0; n++; stack.push(...(kids.get(p) ?? [])); }
      if (total * 1024 > peakRss) { peakRss = total * 1024; peakProcs = n; }
    }
    if (sampling) setTimeout(sampleTree, 250);
  });
}
sampleTree();
// every check's page renders and runs as if in front (Chrome throttles and stops drawing background tabs otherwise)
const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, protocolTimeout: 120_000, args: ['--no-first-run',
  '--disable-background-timer-throttling', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'] });
let failed = 0;
try {
  const byName = new Map();
  const runOne = async (name) => {
    const t0 = performance.now();
    let t;
    try {
      t = await openPage(browser, demo.url, name, PREPARE[name]);
      await CHECKS[name](t);
    } catch (err) {
      t ??= { lines: [], failures: [], errors: [] };
      t.failures.push(`${name}: ${err.message ?? err}`); t.lines.push(`  FAIL ${err.message ?? err}`);
    }
    const s = (performance.now() - t0) / 1000;
    if (t.errors?.length) t.failures.push(`page errors: ${t.errors.join(' | ')}`);
    if (s > LIMIT_S) t.failures.push(`over ${LIMIT_S} s`);
    await t.context?.close().catch(() => {});                              // the page and its renderer go with it
    byName.set(name, { name, s, t });
  };
  const queue = [...order];
  await Promise.all(Array.from({ length: Math.min(PARALLEL, queue.length) }, async () => {
    while (queue.length) await runOne(queue.shift());
  }));
  const results = names.map((n) => byName.get(n));
  for (const { name, s, t } of results) {
    console.log(`${t.failures.length ? 'FAIL' : 'PASS'} ${name} (${s.toFixed(1)} s${s > LIMIT_S ? `, OVER ${LIMIT_S} s` : ''})`);
    for (const l of t.lines) console.log(l);
    for (const f of t.failures.filter((x) => !t.lines.some((l) => l.includes(x)))) console.log(`  FAIL ${f}`);
    if (t.failures.length) failed++;
  }
} finally {
  // Chrome may be slow to exit on a loaded machine: 3 s (the verdict is in), then it is killed; the server drops Chrome's keep-alive
  // connections; the process exits on its own verdict (nothing left open can hold it: lib.sh's watchdog caught that)
  const closed = await Promise.race([browser.close().then(() => true), new Promise((r) => setTimeout(() => r(false), 3_000))]);
  if (!closed) browser.process()?.kill('SIGKILL');
  await demo.close();
}
sampling = false;
const peakGb = peakRss / 1e9, overMemory = peakGb > RSS_LIMIT_GB;
console.log(`${overMemory ? 'FAIL' : 'PASS'} page memory: peak RSS ${peakGb.toFixed(2)} GB (${(peakRss / 1024 ** 3).toFixed(2)} GiB) of ${peakProcs} `
  + `processes, ${Math.min(PARALLEL, names.length)} pages at once (limit ${RSS_LIMIT_GB} GB)`);
console.log(`${failed || overMemory ? 'FAIL' : 'PASS'} generator page smoke: ${names.length - failed} of ${names.length} checks pass${SUBSET ? ` (a subset: ${names.length} of the ${Object.keys(CHECKS).length} checks)` : ''}`
  + `${overMemory ? `; memory over ${RSS_LIMIT_GB} GB (peak ${peakGb.toFixed(2)} GB)` : ''} (${sec(T0)})`);
process.exit(failed || overMemory ? 1 : 0);

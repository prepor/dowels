// Screenshots of the site's generator page: the band clamp at its defaults, a hook with a
// warning showing, a refusal and the kit, on the desktop and on a Galaxy Z Fold folded and open; then the main page with
// its way in. --pages: both pages' first screens (the header) and footers on the desktop and a 390 px phone. --steps:
// the desktop and a 390 px phone: the defaults, each step of the loader, a warning, a refusal, the
// kit, the main page's section 05, and the kit's picture (Wall and Contents for the two example kits and the
// largest kit). Viewport shots (the site's paper grain is
// a fixed layer: a full-page shot would carry it on the first screen only). Not a check: a picture of the checked page.
// --copy (the wording rules): the desktop and a 390 px phone, into steps/copy/: the defaults (and the parts, the
// hardware and the footer), the Ring holder with Fits open, a warning, a refusal, the loader's card, the kit in both views.
//   node --import ./deps.mjs demo/shots.mjs [--pages | --steps | --copy] [--out <folder>]
//   (default: the site folder's screenshots/generator/, with --pages its pages/, with --steps its steps/: there the
//   loader's steps too: 2a the tool loading on a first visit, 2b a part in hand, 2c the fit check, 2d a pick while a
//   part is being made, 2e the dowel slider being dragged)
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import puppeteer from 'puppeteer-core';
import { DEPS } from '../deps.mjs';
import { SITE, startDemo } from './serve.mjs';

const T0 = performance.now();
const argv = process.argv.slice(2);
const PAGES = argv.includes('--pages'), COPY = argv.includes('--copy'), STEPS = argv.includes('--steps');
const OUT = argv.includes('--out') ? argv[argv.indexOf('--out') + 1]
  : join(SITE, 'screenshots', 'generator', ...(PAGES ? ['pages'] : COPY ? ['steps', 'copy'] : STEPS ? ['steps'] : []));
const CHROME = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
// the Fold's screens in CSS px (Galaxy Z Fold6: cover 968 x 2376, inner 1856 x 2160 at 2.625)
const DEVICES = PAGES || STEPS || COPY ? [
  ['desktop', { width: 1440, height: 900, deviceScaleFactor: 2 }],
  ['phone-390', { width: 390, height: 844, deviceScaleFactor: 3, isMobile: true, hasTouch: true }],
] : [
  ['desktop', { width: 1440, height: 900, deviceScaleFactor: 2 }],
  ['fold-folded', { width: 369, height: 905, deviceScaleFactor: 2, isMobile: true, hasTouch: true }],
  ['fold-open', { width: 707, height: 823, deviceScaleFactor: 2, isMobile: true, hasTouch: true }],
];
mkdirSync(OUT, { recursive: true });
const demo = await startDemo({ port: 0 });                         // built/<digest>/ in the dependency cache
const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, args: ['--no-first-run',
  '--disable-background-timer-throttling', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'] });
const saved = [];
try {
  await Promise.all(DEVICES.map(async ([device, viewport]) => {
    const context = await browser.createBrowserContext();
    const page = await context.newPage();
    await page.setViewport(viewport);
    const errors = [];
    page.on('pageerror', (e) => errors.push(String(e.message ?? e)));
    const shot = async (name) => {
      await page.evaluate(() => window.__gen?.frame());
      const file = join(OUT, `${device}-${name}.png`);
      await page.screenshot({ path: file });
      saved.push(file);
    };
    /** Scroll so that `sel` sits `top` px under the top of the screen (or its bottom on screen, with `bottom`). */
    const scrollTo = (sel, { top = 0, bottom = false } = {}) => page.evaluate((s, t, b) => {
      const r = document.querySelector(s).getBoundingClientRect();
      window.scrollTo(0, Math.max(0, window.scrollY + (b ? r.bottom - window.innerHeight + t : r.top - t)));
    }, sel, top, bottom);
    const select = async (sel) => {
      const prev = await page.evaluate(() => window.__gen.state().doneId);
      await page.evaluate((s) => window.__gen.select(s), sel);
      await page.waitForFunction((p) => { const s = window.__gen.state(); return s.fatal || (!s.busy && s.doneId > p); }, { timeout: 60_000, polling: 50 }, prev);
    };
    await page.goto(`${demo.url}?idle`);
    await page.waitForFunction(() => window.__gen?.state().ready, { timeout: 60_000, polling: 50 });
    const phone = viewport.width <= 760;
    const bottom = async () => {
      await page.evaluate(() => { for (const el of document.querySelectorAll('.reveal')) el.classList.add('in'); window.scrollTo(0, document.documentElement.scrollHeight); });
      await new Promise((r) => setTimeout(r, 600));
    };
    if (COPY) {
      const settle = () => page.waitForFunction(() => { const s = window.__gen.state(); return !s.busy && !s.loading; }, { timeout: 60_000, polling: 50 });
      const pause = (ms) => new Promise((r) => setTimeout(r, ms));
      // 1. the defaults: the top, then the parts, the hardware and (on the desktop, at the bottom) the footer
      await select({ product: 'band' }); await settle(); await pause(400);
      await page.evaluate(() => window.scrollTo(0, 0));
      await shot('1-defaults');
      await scrollTo('table.parts', { top: phone ? 40 : 300 });
      await shot('1b-defaults-parts');
      await bottom();
      await shot('1c-footer');
      // 2. the Ring holder, its blurb under the picker, then Fits open
      await select({ product: 'ring-holder' }); await settle();
      await page.evaluate(() => window.scrollTo(0, 0));
      await shot('2-ring-holder');
      await page.evaluate(() => { document.getElementById('fitsBox').open = true; });
      await scrollTo('#fitsBox', { top: phone ? 8 : 120 });
      await shot('2b-ring-holder-fits');
      await page.evaluate(() => { document.getElementById('fitsBox').open = false; });
      // 3. a warning: a J hook on a Ø19.2 dowel
      await select({ product: 'hooks', rod: 19.2 }); await settle();
      await scrollTo('#warnBox', { top: 24, bottom: true });
      await shot('3-warning');
      // 4. a refusal: the rail at a 40 mm dowel spacing (the card in the viewer and the reason under it)
      await select({ product: 'rail', rod: 22, rail: { pitch: 40 } });
      await scrollTo(phone ? '.view' : '#viewer', { top: phone ? 8 : 12 });
      await shot('4-refusal');
      if (phone) { await scrollTo('#refusal', { top: 40, bottom: true }); await shot('4b-refusal-text'); }
      // 5. the loader's card: the rail made at a new dowel, a piece in hand
      await page.evaluate(() => window.__gen.select({ product: 'rail', rod: 23.4, rail: { pitch: 90 } }));
      await page.waitForFunction(() => /has-card/.test(document.getElementById('viewer').className) && window.__gen.state().loading?.ok.length >= 1,
        { timeout: 30_000, polling: 5 });
      await scrollTo('#viewer', { top: 12 });
      await shot('5-loader-card');
      await settle();
      await select({ product: 'band', rod: 22 }); await settle();
      // 6. the kit: its fields, then Wall and Contents (the first example kit)
      await page.evaluate(() => {
        const set = (el, v) => { el.value = String(v); el.dispatchEvent(new Event('change', { bubbles: true })); };
        set(document.getElementById('kitMount'), 'band'); set(document.getElementById('kitN'), 5); set(document.getElementById('kitPitch'), 90);
        for (const [id, q] of Object.entries({ 'hook-j': 3, 'hook-horn': 1, 'hook-soft': 0, 'ring-holder': 1, 'u-holder': 1 })) {
          set(document.querySelector(`#kitItems input[data-id="${id}"][data-f="qty"]`), q);
        }
      });
      for (const v of ['wall', 'contents']) {
        await page.click(`label[for=kv-${v}]`); await pause(500);
        await scrollTo(phone ? '#kitBox' : '#kitBox', { top: phone ? 8 : 40 });
        await shot(`6-kit-${v}`);
        if (phone) { await scrollTo('.kitpic', { top: 8 }); await shot(`6b-kit-${v}-picture`); }
      }
      await page.click('label[for=kv-wall]');
    } else if (STEPS) {
      const sec05 = async () => {
        await page.goto(demo.home);
        await page.evaluate(() => { for (const el of document.querySelectorAll('.reveal')) el.classList.add('in'); });
        await scrollTo('#h5', { top: phone ? 120 : 260 });
        await new Promise((r) => setTimeout(r, 600));
      };
      // the loader, step by step: the first visit (the tool loading), then the default built in full ink
      // (the tool's file held back 4 s, so that the step is there long enough for the picture)
      await page.setRequestInterception(true);
      const hold = (r) => (/replicad_single\.wasm$/.test(r.url()) ? setTimeout(() => r.continue(), 4000) : r.continue());
      page.on('request', hold);
      await page.goto(demo.url, { waitUntil: 'domcontentloaded' });
      await page.waitForFunction(() => window.__gen && !window.__gen.state().ready, { timeout: 10_000, polling: 5 });
      if (phone) await scrollTo('.view', { top: 8 });
      await shot('2a-loader-tool');
      await page.waitForFunction(() => window.__gen.state().ready, { timeout: 30_000, polling: 50 });
      page.off('request', hold);
      await page.setRequestInterception(false);
      await page.waitForFunction(() => { const s = window.__gen.state(); return s.doneId > 0 && !s.busy && !s.loading; }, { timeout: 60_000, polling: 50 });
      await page.evaluate(() => window.scrollTo(0, 0));
      if (phone) await scrollTo('.view', { top: 8 });
      await new Promise((r) => setTimeout(r, 400));                          // the ink's transition
      await shot('1-defaults');
      // a part in hand: the rail, its first pieces drawn as an underdrawing, the piece in hand marked in the table
      await page.evaluate(() => window.__gen.select({ product: 'rail' }));
      await page.waitForFunction(() => window.__gen.state().loading?.ok.length >= 2, { timeout: 30_000, polling: 5 });
      await scrollTo('#viewer', { top: 12 });
      await shot('2b-loader-part');
      await page.waitForFunction(() => window.__gen.state().loading?.checking, { timeout: 30_000, polling: 5 });
      await shot('2c-loader-fit-check');
      await page.waitForFunction(() => !window.__gen.state().busy, { timeout: 60_000, polling: 50 });
      // a pick while a part is being made: the part in hand finishes, then the new one
      await page.evaluate(() => window.__gen.select({ product: 'u-holder' }));
      await page.waitForFunction(() => window.__gen.state().busy, { timeout: 10_000, polling: 5 });
      await new Promise((r) => setTimeout(r, 200));
      await page.evaluate(() => window.__gen.select({ product: 'hook-clamp' }));
      await page.waitForFunction(() => /has-card/.test(document.getElementById('viewer').className), { timeout: 10_000, polling: 10 });
      await shot('2d-loader-stopping');
      await page.waitForFunction(() => !window.__gen.state().busy, { timeout: 60_000, polling: 50 });
      // the dowel slider being dragged: one steady veil and the small pill, no card
      await page.evaluate(() => window.__gen.select({ product: 'band' }));
      await page.waitForFunction(() => !window.__gen.state().busy && !window.__gen.state().loading, { timeout: 60_000, polling: 50 });
      await page.evaluate(async () => {
        const d = document.getElementById('d');
        for (let i = 1; i <= 6; i++) { d.value = String(22 + 0.4 * i); d.dispatchEvent(new Event('input', { bubbles: true })); await new Promise((r) => setTimeout(r, 60)); }
      });
      await shot('2e-loader-slider-drag');
      await page.waitForFunction(() => !window.__gen.state().busy && !window.__gen.state().loading, { timeout: 60_000, polling: 50 });
      await page.evaluate(() => window.__gen.select({ rod: 22 }));
      await page.waitForFunction(() => !window.__gen.state().busy, { timeout: 60_000, polling: 50 });
      await page.evaluate(() => window.scrollTo(0, 0));
      // 3. a warning: a J hook on a Ø19.2 rod (its cover clears the hook by 0.10 mm)
      await select({ product: 'hooks', rod: 19.2 });
      await scrollTo('#warnBox', { top: 24, bottom: true });
      await shot('3-warning');
      // 4. a refusal: the rail at a 40 mm pitch
      await select({ product: 'rail', rod: 22, rail: { pitch: 40 } });
      if (phone) await scrollTo('.view', { top: 8 }); else await scrollTo('#refusal', { top: 40, bottom: true });
      await shot('4-refusal');
      if (phone) { await scrollTo('#refusal', { top: 40, bottom: true }); await shot('4b-refusal-text'); }
      // 5. the kit: a two-rod wall with a J hook and a Ring holder, made
      await select({ product: 'band', rail: { pitch: 90 } });
      await page.evaluate(() => window.__gen.kit({ mount: 'band', n: 2, covers: true, caps: true,
        items: [{ id: 'hook-j', qty: 1, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 },
          { id: 'ring-holder', qty: 1, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] }));
      await scrollTo('#kitBox', { top: phone ? 8 : 40 });
      await shot('5-kit');
      if (phone) { await scrollTo('#kitGo', { top: 60 }); await shot('5b-kit-files'); }
      // 7. the kit's picture: both views, for the two example kits and the largest kit
      const kit = (k) => page.evaluate((k) => {
        const set = (el, v) => { el.value = String(v); el.dispatchEvent(new Event('change', { bubbles: true })); };
        set(document.getElementById('kitMount'), k.mount); set(document.getElementById('kitN'), k.n); set(document.getElementById('kitPitch'), k.pitch);
        set(document.getElementById('kitLen'), k.len ?? 300); set(document.getElementById('kitPerRod'), k.perRod ?? 3);
        for (const [id, q] of Object.entries(k.q)) set(document.querySelector(`#kitItems input[data-id="${id}"][data-f="qty"]`), q);
      }, k);
      const view = async (v) => { await page.click(`label[for=kv-${v}]`); await new Promise((r) => setTimeout(r, 500)); };
      const KITS = [['kit1', { mount: 'band', n: 5, pitch: 90, q: { 'hook-j': 3, 'hook-horn': 1, 'hook-soft': 0, 'ring-holder': 1, 'u-holder': 1 } }],
        ['kit2', { mount: 'rail', n: 2, pitch: 90, q: { 'hook-j': 1, 'hook-horn': 0, 'hook-soft': 0, 'ring-holder': 0, 'u-holder': 0 } }],
        ['kit1-4-per-dowel', { mount: 'band', n: 5, pitch: 90, perRod: 4, q: { 'hook-j': 3, 'hook-horn': 1, 'hook-soft': 0, 'ring-holder': 1, 'u-holder': 1 } }],
        ['largest', { mount: 'rail', n: 10, pitch: 195, len: 200, q: { 'hook-j': 50, 'hook-horn': 50, 'hook-soft': 50, 'ring-holder': 50, 'u-holder': 50 } }]];
      for (const [name, k] of KITS) {
        await kit(k);
        for (const v of ['wall', 'contents']) {
          await view(v);
          await scrollTo(phone ? '.kitpic' : '#kitBox', { top: phone ? 8 : 40 });
          await shot(`7-kit-${name}-${v}`);
          if (v === 'wall') {                                                 // the whole picture, past the screen's bottom
            const file = join(OUT, `${device}-7-kit-${name}-wall-whole.png`);
            await (await page.$('.kitpic')).screenshot({ path: file });
            saved.push(file);
          }
        }
      }
      await view('wall');
      // 6. the main page's section 05
      await sec05();
      await shot('6-main-section-05');
      if (errors.length) throw new Error(`${device}: page errors: ${errors.join(' | ')}`);
      await context.close();
      return;
    }
    if (PAGES) {
      // both pages as a visitor meets them: the first screen with the header, then the end with the footer
      await select({ product: 'band' });
      await page.evaluate(() => window.scrollTo(0, 0));
      await shot('generator-1-top');
      await bottom();
      await shot('generator-2-footer');
      await page.goto(demo.home);
      await page.evaluate(() => document.fonts.ready);
      await new Promise((r) => setTimeout(r, 1500));                        // the hero's one fade-in
      await shot('main-1-top');
      await bottom();
      await shot('main-2-footer');
      if (errors.length) throw new Error(`${device}: page errors: ${errors.join(' | ')}`);
      await context.close();
      return;
    }
    // 1. the band clamp at its defaults: the first screen (on a phone: the preview under what to make)
    await select({ product: 'band' });
    await page.evaluate(() => window.scrollTo(0, 0));
    await shot('1-band-defaults');
    if (phone) { await scrollTo('.view', { top: 8 }); await shot('1b-band-preview'); await scrollTo('table.parts', { top: 60 }); await shot('1c-band-parts'); }
    // 2. a hook with a warning: a J hook on a Ø19.2 rod (the cover plugs pass the hook's plate with 0.10 mm)
    await select({ product: 'hooks', rod: 19.2 });
    if (phone) await scrollTo('.view', { top: 8 }); else await scrollTo('#warnBox', { top: 24, bottom: true });
    await shot('2-hook-warning');
    if (phone) { await scrollTo('#warnBox', { top: 24, bottom: true }); await shot('2b-hook-warning-text'); }
    // 3. a refusal: the rail at a 40 mm pitch (below the 62 it is checked for)
    await select({ product: 'rail', rod: 22, rail: { pitch: 40 } });
    if (phone) await scrollTo('#params', { top: 80 }); else await scrollTo('#refusal', { top: 40, bottom: true });
    await shot('3-refusal');
    // 4. the kit: a two-rod band wall with a J hook and a Ring holder, made
    await select({ product: 'band', rail: { pitch: 90 } });
    await page.evaluate(() => window.__gen.kit({ mount: 'band', n: 2, covers: true, caps: true,
      items: [{ id: 'hook-j', qty: 1, reach: 35 }, { id: 'hook-horn', qty: 0, reach: 35 }, { id: 'hook-soft', qty: 0, reach: 35 },
        { id: 'ring-holder', qty: 1, reach: 35 }, { id: 'u-holder', qty: 0, reach: 35 }] }));
    await scrollTo('#kitBox', { top: phone ? 8 : 40 });
    await shot('4-kit');
    if (phone) { await scrollTo('#kitGo', { top: 60 }); await shot('4b-kit-files'); }
    // the main page with its way in: its section 05 and the footer link (and its first screen on the desktop)
    await page.goto(demo.home);
    if (!phone) { await page.evaluate(() => window.scrollTo(0, 0)); await new Promise((r) => setTimeout(r, 1200)); await shot('main-1-top'); }
    await bottom();
    await shot('main-2-link');
    if (errors.length) throw new Error(`${device}: page errors: ${errors.join(' | ')}`);
    await context.close();
  }));
} finally {
  await browser.close();
  await demo.close();
}
console.log(saved.sort().map((f) => `  ${f}`).join('\n'));
console.log(`${saved.length} screenshots in ${OUT} (${((performance.now() - T0) / 1000).toFixed(1)} s)`);

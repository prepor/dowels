// How long the generator page takes to show a part: a measurement, not a gate (it builds every product
// one after another, in one page at a time, so the numbers are not skewed by parallel pages).
//   node --import ./deps.mjs demo/timing.mjs [--out out/loading.json] [--runs 1]
// For each product at its defaults, three times from the click (window.__gen.select, what the product list's change
// handler runs), measured in the page on its animation frames:
//   sign       the viewer shows that the new part is being made (the loader's veil or pill on, or a part of it drawn)
//   first      the first part of the new product drawn
//   complete   every part built and checked (the downloads may come on)
// in three cases: first visit (the page loads and builds its default, the tool's wasm included), first pick (the tool
// ready, the product not built before in this page), back (the product picked again after another one).
// Serves the site on a free port in its own folder (never 8765 / 8770).
import { writeFileSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { join } from 'node:path';
import puppeteer from 'puppeteer-core';
import { DEPS } from '../deps.mjs';
import { startDemo } from './serve.mjs';

const argv = process.argv.slice(2);
const OUT = argv.includes('--out') ? argv[argv.indexOf('--out') + 1] : '';
const RUNS = argv.includes('--runs') ? Number(argv[argv.indexOf('--runs') + 1]) : 1;
if (!Number.isInteger(RUNS) || RUNS < 1) { console.error(`timing.mjs --runs ${argv[argv.indexOf('--runs') + 1]}: a whole number of runs, at least 1`); process.exit(1); }
// --ahead: only the products that hang on a hook clamp, first picked with the tool ready and nothing built (as below),
// and first picked after the page built its default and sat idle, so that the hook clamp was built ahead
const AHEAD = argv.includes('--ahead');
const CHROME = process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PRODUCTS = AHEAD ? ['hook-clamp', 'hooks', 'ring-holder', 'u-holder'] : ['band', 'rail', 'hook-clamp', 'hooks', 'ring-holder', 'u-holder'];
const load = () => execSync('sysctl -n vm.loadavg').toString().trim().split(/\s+/)[1];

/** In the page: a sampler on every animation frame, from `t0` (performance.now() of the click, or 0: navigation),
 *  for the parts `keys` (or the current plan's main parts once there is one), until the build after `done0` is done. */
const SAMPLER = `(t0, done0, keys, timeout) => new Promise((resolve) => {
  let sign = null, first = null, complete = null;
  const visible = (el) => { if (!el || el.hidden) return false; const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && Number(cs.opacity) > 0 && el.textContent.trim() !== ''; };
  const tick = () => {
    const t = performance.now() - t0, g = window.__gen, s = g?.state();
    // the loader (design 2b): its veil (with or without the card) or its pill; the page's own HTML shows it too
    const v = document.getElementById('viewer');
    if (sign === null && (/has-veil|has-card|is-refused/.test(v?.className ?? '') || visible(document.querySelector('.d2b-quick')))) sign = t;
    if (s) {
      const main = keys ?? s.plan.filter((p) => p.role === 'main').map((p) => p.key);
      const drawn = main.some((k) => s.parts[k]?.status === 'ok');
      if (sign === null && drawn) sign = t;
      if (first === null && drawn) first = t;
      if (complete === null && !s.busy && s.doneId > done0) complete = t;
    }
    if (complete !== null || t > timeout) resolve({ sign, first, complete, wasmMs: s?.wasmMs, buildMs: s?.buildMs, totalMs: s?.totalMs,
      fatal: s?.fatal || '', ok: s ? Object.values(s.parts).filter((p) => p.status === 'ok').length : 0, all: s ? Object.keys(s.parts).length : 0 });
    else requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})`;

const demo = await startDemo({ port: 0 });                         // built/<digest>/ in the dependency cache
const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, protocolTimeout: 180_000, args: ['--no-first-run',
  '--disable-background-timer-throttling', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding'] });
const rows = [];
async function fresh(query) {
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
  await page.goto(`${demo.url}${query}`);
  return { context, page };
}
const ready = (page) => page.waitForFunction(() => window.__gen?.state().ready || window.__gen?.state().fatal, { timeout: 60_000, polling: 50 });
/** Pick `product` and measure. */
const pick = (page, product) => page.evaluate(`(async () => {
  const g = window.__gen, done0 = g.state().doneId, t0 = performance.now();
  g.select({ product: ${JSON.stringify(product)} });
  const keys = g.state().plan.filter((p) => p.role === 'main').map((p) => p.key);
  return (${SAMPLER})(t0, done0, keys, 90000);
})()`);
try {
  for (let run = 0; run < RUNS; run++) {
    // first visit: the page builds its default (the wall clamp) as it loads, the wasm included
    if (!AHEAD) {
      const context = await browser.createBrowserContext();
      const page = await context.newPage();
      await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
      await page.evaluateOnNewDocument(`window.__timing = (${SAMPLER})(0, 0, null, 90000)`);
      await page.goto(demo.url);
      const r = await page.evaluate(() => window.__timing);
      rows.push({ run, product: 'band', case: 'first visit (page load, wasm included)', ...r, load: load() });
      await context.close();
    }
    for (const product of PRODUCTS) {
      const { context, page } = await fresh('?idle');
      await ready(page);
      rows.push({ run, product, case: 'first pick (the tool ready)', ...(await pick(page, product)), load: load() });
      if (!AHEAD) {
        await pick(page, product === 'band' ? 'hooks' : 'band');
        rows.push({ run, product, case: 'back to it (after another product)', ...(await pick(page, product)), load: load() });
      }
      await context.close();
      if (AHEAD) {
        const { context: c2, page: p2 } = await fresh('');
        await p2.waitForFunction(() => ['done', 'stopped', 'skipped'].includes(window.__gen?.state().ahead.status), { timeout: 60_000, polling: 50 });
        const ahead = await p2.evaluate(() => window.__gen.state().ahead);
        rows.push({ run, product, case: `first pick after building ahead (${ahead.status}, ${Math.round(ahead.ms)} ms in the background)`, ...(await pick(p2, product)), load: load() });
        await c2.close();
      }
    }
  }
} finally {
  await browser.close().catch(() => {});
  await demo.close();
}
const ms = (v) => (v === null || v === undefined ? '-' : `${Math.round(v)}`);
console.log('| product | case | first sign, ms | first part, ms | complete, ms | parts ok | load |');
console.log('|---|---|---:|---:|---:|---:|---:|');
for (const r of rows) console.log(`| ${r.product} | ${r.case} | ${ms(r.sign)} | ${ms(r.first)} | ${ms(r.complete)} | ${r.ok} / ${r.all}${r.fatal ? ` (${r.fatal})` : ''} | ${r.load} |`);
if (OUT) writeFileSync(OUT, JSON.stringify({ when: new Date().toISOString(), rows }, null, 2) + '\n');
process.exit(0);

// The kit's picture (README "The generator page"), from the kit's settings alone, so it redraws at once on every change:
//   Wall      the wall these settings make: the rods at their spacing (broken: the kit has no rod length), the wall
//             clamps or the rail in its pieces, the hooks and holders on their hook clamps at example places, the
//             spacing and the width as dimensions. Drawn by placing the site's pencil drawings of the real parts
//             (kit/w-*.svg, web/pipeline/kit_drawings.py) where the settings put them, back to front.
//   Contents  each different part of the zip once (kit/c-*.svg) with its count, name and file name, grouped; the
//             hardware to buy; the totals. From the same plan the zip is made from (catalog.ts kitPlan).
// Pure code (no DOM): the page renders it (app.ts), the site's build writes the default wall into the page's HTML for
// a visitor without scripts (serve.mjs), the page checks compare it with the zip (smoke.mjs).
import { family } from '../src/families/index.ts';
import { partsOf } from '../src/lib/family.ts';
import { U_DEFAULTS, RING_DEFAULTS } from '../src/families/accessories/holderParams.ts';
import { KIT_ITEMS, uOptions } from './catalog.ts';
import type { KitItemId, KitPlan, KitSelection } from './catalog.ts';
import { SPRITES } from './kit/sprites.ts';
import { partName } from './texts.ts';

/** Where the kit drawings are: kit/ next to the page at the site's build (drawn into the page, then moved into the
 *  revision with it); in the browser, next to the page's script (app.ts: setKitDir), in its revision folder. */
export let KIT_DIR = 'kit/';
export const setKitDir = (dir: string) => { KIT_DIR = dir; };
/** Every drawing the kit picture can show, by file name (the build ships each in kit/): the page fetches them all
 *  before it calls itself whole and shows them from memory after (app.ts). */
export const DRAWINGS = [...Object.keys(SPRITES.wall.sprites).map((n) => `w-${n}.svg`), ...Object.keys(SPRITES.contents.sprites).map((n) => `c-${n}.svg`)];
/** An image's address for a drawing's path: the path itself (the site's build, the checks in Node), or, in the page,
 *  the copy the page holds (app.ts: setDrawingSrc). The drawing stays its path in the data (Contents, WallImg). */
let drawingSrc = (path: string) => path;
export const setDrawingSrc = (f: (path: string) => string) => { drawingSrc = f; };
const W = SPRITES.wall;
type V3 = [number, number, number];
const dot = (a: readonly number[], p: V3) => a[0] * p[0] + a[1] * p[1] + a[2] * p[2];
/** World mm (x along the wall, y out of it, z up) -> drawing px (x right, y down), before the drawing's offset. */
const proj = (p: V3): [number, number] => [dot(W.cam[0], p) * W.s, -dot(W.cam[1], p) * W.s];
const depth = (p: V3) => dot(W.cam[2], p);
const r2 = (v: number) => Math.round(v * 100) / 100;
const fmt = (v: number) => String(Math.round(v * 1000) / 1000);

/** The order hooks and holders take the example places, a kind at a time: the wide holders first. */
const HEAD_ORDER: KitItemId[] = ['u-holder', 'ring-holder', 'hook-horn', 'hook-soft', 'hook-j'];

export interface WallImg { src: string; x: number; y: number; w: number; h: number; what: string }
export interface WallPicture {
  w: number; h: number; imgs: WallImg[];
  /** The rail's webs (their faces) and its joints, and the dimension lines, as SVG paths in drawing px. */
  webs: string[]; joints: string[]; dims: string[];
  labels: { text: string; x: number; y: number; what: 'pitch' | 'width' }[];
  n: number; pitch: number; widthMm: number; mount: KitSelection['mount'];
  /** Each rod's axis, at the top of its drawing, in drawing px (the checks measure the spacing on these). */
  rodsX: number[];
  heads: number; drawn: number;
  /** The plain lines above and under the drawing. */
  lead: string; notes: string[];
}

type Layout = { top: number; row1: number; row2: number; mids: readonly number[]; brk0: number; brk1: number; bot: number; end: number };
/** The drawing's heights for `per` wall mounts a rod (the kit's field, 2 .. 5): the top one, two rows of hooks, the
 *  middle ones, the rod's break, the bottom one. */
const layoutOf = (per: number): Layout => (W.layouts as unknown as Record<string, Layout>)[String(per)];

/** Where the example hooks and holders go: two rows a rod, alternating between neighbouring rods first. */
function slots(n: number, R: Layout) {
  const out: { rod: number; z: number }[] = [];
  for (const pass of [0, 1]) for (let i = 0; i < n; i++) out.push({ rod: i, z: (i + pass) % 2 ? R.row2 : R.row1 });
  return out;
}

/** The kit's wall width: from the first rod's mount to the last one's, from the families' own numbers at this rod (the
 *  wall clamp's band; the rail's pieces, ends included). */
export function wallWidth(k: KitSelection): number {
  if (k.mount === 'rail') {
    const pieces = family('rail').params(k.rod, k.fits, { n: k.n, pitch: k.pitch, maxLen: k.maxLen, extras: false }).pieces as { x0: number; x1: number }[];
    return Math.max(...pieces.map((x) => x.x1)) - Math.min(...pieces.map((x) => x.x0));
  }
  return (k.n - 1) * k.pitch + 2 * family('band').params(k.rod, k.fits, {}).BAND_HALF_W;
}

/** The kit's heads, one per item, the kinds in turn (HEAD_ORDER), so that the places drawn show every kind chosen. */
function headsOf(k: KitSelection): KitItemId[] {
  const left = new Map(HEAD_ORDER.map((id) => [id, k.items.find((x) => x.id === id)?.qty ?? 0]));
  const out: KitItemId[] = [];
  while ([...left.values()].some((q) => q > 0)) {
    for (const id of HEAD_ORDER) if (left.get(id)! > 0) { out.push(id); left.set(id, left.get(id)! - 1); }
  }
  return out;
}

/** What is drawn at another size than the settings (the drawings are of the defaults), in a few words. */
function drawnAt(k: KitSelection): string {
  const differs: string[] = [];
  if (k.rod !== 22) differs.push('Ø22 dowel');
  if (k.items.some((i) => i.qty > 0 && i.id.startsWith('hook') && i.reach !== 35)) differs.push('35 mm reach');
  if (k.items.some((i) => i.qty > 0 && i.id === 'u-holder') && Object.entries(uOptions(k.u)).some(([key, v]) => v !== U_DEFAULTS[key as keyof typeof U_DEFAULTS])
    || k.items.some((i) => i.qty > 0 && i.id === 'ring-holder') && (k.fits.ringItemDiameter !== 35.1 || k.ring.reach !== RING_DEFAULTS.reach
      || k.ring.height !== RING_DEFAULTS.height)) differs.push('default holders');
  return differs.length ? `Drawn at default sizes (${differs.join(', ')}).` : '';
}

/** The wall these kit settings make (null when there is nothing to draw: no rods, or a value that is not a number). */
export function wallPicture(k: KitSelection): WallPicture | null {
  const n = k.n, pitch = k.pitch, per = k.perRod;
  if (!(Number.isInteger(n) && n >= 1 && n <= 10 && Number.isFinite(pitch) && pitch > 0 && Number.isInteger(per) && layoutOf(per))) return null;
  const xs = Array.from({ length: n }, (_, i) => -i * pitch);              // +x is the viewer's left: rod 0 leftmost
  const R = layoutOf(per), rows = [R.top, ...R.mids, R.bot];
  type Item = { sprite: keyof typeof W.sprites; at: V3; layer: number; what: string };
  const items: Item[] = [];
  xs.forEach((x, i) => items.push({ sprite: `rod-${per}` as keyof typeof W.sprites, at: [x, 0, 0], layer: 0, what: `rod ${i + 1}` }));
  for (const [i, x] of xs.entries()) {
    for (const z of rows) items.push({ sprite: k.covers ? 'band' : 'band-bare', at: [x, 0, z], layer: 2, what: `mount ${i + 1}` });
    if (k.caps) items.push({ sprite: 'cap', at: [x, 0, R.top], layer: 2, what: `cap ${i + 1}` });
  }
  const heads = headsOf(k), places = slots(n, R), drawn = Math.min(heads.length, places.length);
  for (let j = 0; j < drawn; j++) {
    const s = `hc-${heads[j]}${k.covers ? '' : '-bare'}` as keyof typeof W.sprites;
    items.push({ sprite: s, at: [xs[places[j].rod], 0, places[j].z], layer: 3, what: heads[j] });
  }
  items.sort((a, b) => a.layer - b.layer || depth(a.at) - depth(b.at));
  const placed = items.map((it) => {
    const m = W.sprites[it.sprite], [X, Y] = proj(it.at);
    return { src: `${KIT_DIR}w-${it.sprite}.svg`, x: X - m.ox, y: Y - m.oy, w: m.w, h: m.h, what: it.what };
  });
  // the rail: its web between neighbouring supports on each of the three rows, and the joints between its pieces
  const webs: string[] = [], joints: string[] = [];
  const P = (p: V3) => proj(p);
  const path = (pts: [number, number][], close = true) => `M${pts.map((q) => `${r2(q[0])} ${r2(q[1])}`).join('L')}${close ? 'Z' : ''}`;
  if (k.mount === 'rail') {
    const { y0, y1, z0, z1 } = W.web;
    const rail = family('rail').params(k.rod, k.fits, { n, pitch, maxLen: k.maxLen, extras: false });
    const lo = -Math.max(...rail.pieces.map((x: { x1: number }) => x.x1)), hi = -Math.min(...rail.pieces.map((x: { x0: number }) => x.x0));
    for (const z of rows) {
      // the web from end to end (the supports are drawn over it): its room face and its top
      webs.push(path([P([hi, y1, z + z0]), P([lo, y1, z + z0]), P([lo, y1, z + z1]), P([hi, y1, z + z1])]));
      webs.push(path([P([hi, y1, z + z1]), P([lo, y1, z + z1]), P([lo, y0, z + z1]), P([hi, y0, z + z1])]));
      for (const piece of rail.pieces.slice(0, -1)) {
        const x = -piece.x1;
        joints.push(path([P([x, y1, z + z0]), P([x, y1, z + z1]), P([x, y0, z + z1])], false));
      }
    }
  }
  // the dimensions under the rods: the spacing of the first two, then the whole width (the families' own at this rod)
  const width = wallWidth(k), half = (width - (n - 1) * pitch) / 2;
  const dims: string[] = [], labels: WallPicture['labels'] = [];
  const dim = (x0: number, x1: number, z: number, text: string, what: 'pitch' | 'width') => {
    const p0 = P([x0, 0, z]), p1 = P([x1, 0, z]), e0 = P([x0, 0, R.bot - 14]), e1 = P([x1, 0, R.bot - 14]);
    const L = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]), d = [(p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L], nn = [-d[1], d[0]];
    const tick = (p: [number, number]) => `M${r2(p[0] - 3.2 * (d[0] + nn[0]))} ${r2(p[1] - 3.2 * (d[1] + nn[1]))}L${r2(p[0] + 3.2 * (d[0] + nn[0]))} ${r2(p[1] + 3.2 * (d[1] + nn[1]))}`;
    dims.push(`${path([p0, p1], false)}${tick(p0)}${tick(p1)}${path([[e0[0], e0[1] + 4], [p0[0], p0[1] + 5]], false)}${path([[e1[0], e1[1] + 4], [p1[0], p1[1] + 5]], false)}`);
    labels.push({ text, x: (p0[0] + p1[0]) / 2, y: (p0[1] + p1[1]) / 2 - 4, what });
  };
  if (n >= 2) dim(xs[0], xs[1], R.end - 26, fmt(pitch), 'pitch');
  dim(xs[0] + half, xs[n - 1] - half, R.end - 62, `${fmt(width)} mm`, 'width');
  // the drawing's extent: every drawing placed and the dimensions, with room for their labels
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const q of placed) { x0 = Math.min(x0, q.x); y0 = Math.min(y0, q.y); x1 = Math.max(x1, q.x + q.w); y1 = Math.max(y1, q.y + q.h); }
  for (const l of labels) { x0 = Math.min(x0, l.x - 40); x1 = Math.max(x1, l.x + 40); y0 = Math.min(y0, l.y - 16); y1 = Math.max(y1, l.y + 8); }
  const pts = [...dims.join(' ').matchAll(/(-?[\d.]+) (-?[\d.]+)/g)].map((m) => [Number(m[1]), Number(m[2])]);
  for (const [x, y] of pts) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  const pad = 8, dx = pad - x0, dy = pad - y0;
  const shift = (d: string) => d.replace(/(-?[\d.]+) (-?[\d.]+)/g, (_, a, b) => `${r2(Number(a) + dx)} ${r2(Number(b) + dy)}`);
  const total = heads.length;
  const pieces = k.mount === 'rail' ? family('rail').params(k.rod, k.fits, { n, pitch, maxLen: k.maxLen, extras: false }).pieces.length : 0;
  const lead = k.mount === 'band' ? `${n} dowel${n > 1 ? 's' : ''}, ${per} wall clamps each`
    : `${n} dowel${n > 1 ? 's' : ''}, ${per} rail rows (${pieces} piece${pieces > 1 ? 's' : ''}/row)`;
  return {
    w: Math.ceil(x1 - x0 + 2 * pad), h: Math.ceil(y1 - y0 + 2 * pad),
    imgs: placed.map((q) => ({ ...q, x: r2(q.x + dx), y: r2(q.y + dy) })),
    webs: webs.map(shift), joints: joints.map(shift), dims: dims.map(shift),
    labels: labels.map((l) => ({ ...l, x: r2(l.x + dx), y: r2(l.y + dy) })),
    n, pitch, widthMm: width, mount: k.mount, rodsX: xs.map((x) => r2(proj([x, 0, 0])[0] + dx)), heads: total, drawn,
    lead: `${lead}${total > 1 ? ` · ${total} hooks and holders.` : total ? ' · 1 hook or holder.' : '.'}`,
    notes: ['Example hook positions. Dowels not included (any length).',
      ...(total > drawn ? [`+ ${total - drawn} more not drawn (max 2 shown per dowel).`] : []),
      // (for wall clamps the spacing changes no file: said once, under the spacing field)
      ...(drawnAt(k) ? [drawnAt(k)] : [])],
  };
}

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);
const pct = (v: number, of: number) => `${Math.round((1e6 * v) / of) / 1e4}%`;
/** The wall as HTML: the drawings at their places (in % of the drawing, so it scales), the rail and the dimensions in
 *  one SVG over them, the numbers as labels. */
export function wallHTML(p: WallPicture): string {
  const imgs = p.imgs.map((q) => `<img src="${drawingSrc(q.src)}" alt="" loading="lazy" decoding="async" data-what="${esc(q.what)}" `
    + `style="left:${pct(q.x, p.w)};top:${pct(q.y, p.h)};width:${pct(q.w, p.w)}">`);
  // the rail's webs go under the supports: drawn first, in the same stack
  const firstMount = p.imgs.findIndex((q) => q.what.startsWith('mount'));
  const svg = (paths: string, cls: string) => `<svg class="${cls}" viewBox="0 0 ${p.w} ${p.h}" preserveAspectRatio="none" aria-hidden="true">${paths}</svg>`;
  const webs = p.webs.length ? svg(p.webs.map((d) => `<path class="web" d="${d}"/>`).join('') + p.joints.map((d) => `<path class="joint" d="${d}"/>`).join(''), 'kw-rail') : '';
  const dims = svg(p.dims.map((d) => `<path class="dim" d="${d}"/>`).join(''), 'kw-dims');
  const labels = p.labels.map((l) => `<span class="kw-num" data-what="${l.what}" style="left:${pct(l.x, p.w)};top:${pct(l.y, p.h)}">${esc(l.text)}</span>`);
  const at = firstMount < 0 ? imgs.length : firstMount;
  return `<div class="kw-draw" style="aspect-ratio:${p.w}/${p.h};max-width:${p.w}px" data-n="${p.n}" data-pitch="${p.pitch}" `
    + `data-width="${p.widthMm}" data-rods="${p.rodsX.join(' ')}" data-w="${p.w}">`
    + imgs.slice(0, at).join('') + webs + imgs.slice(at).join('') + dims + labels.join('') + '</div>';
}

// --------------------------------------------------------------------------------------------------------- contents
export interface ContentsItem { code: string; file: string; qty: number; name: string; drawing: string; note: string }
export interface Contents {
  groups: { title: string; count: string; items: ContentsItem[] }[];
  hardware: { name: string; qty: number; drawing: string; items: string[] }[];
  parts: number; files: number; pieces: number; notes: string[];
}
/** A kit line's part drawing (every part the kit can hold has one: a rail piece of any length is drawn as one). */
export function partDrawing(code: string): string {
  const name = code.startsWith('rail-') ? 'rail-piece' : code;
  return name in SPRITES.contents.sprites ? `${KIT_DIR}c-${name}.svg` : '';
}
/** A hardware line in plain words and its drawing ('' when there is none). */
export function hardwareOf(item: string): { name: string; drawing: string } {
  const has = (k: string) => (`hw-${k}` in SPRITES.contents.sprites ? `${KIT_DIR}c-hw-${k}.svg` : '');
  let m: RegExpMatchArray | null;
  if (/^SPAX pan head 5 [x×] 50\b/.test(item)) return { name: 'Wood screw 5 × 50', drawing: has('screw-5x50') };
  if (/^fischer DuoPower 6 [x×] 30\b/.test(item)) return { name: 'Wall plug 6 × 30', drawing: has('plug-6x30') };
  if ((m = item.match(/^ISO 4762 M([34]) [x×] (\d+)/))) return { name: `Screw M${m[1]} × ${m[2]}`, drawing: has(`m${m[1]}x${m[2]}`) };
  if ((m = item.match(/^ISO 4032 M([34]) nut/))) return { name: `Nut M${m[1]}`, drawing: has(`m${m[1]}-nut`) };
  return { name: item, drawing: '' };
}
const GROUPS: [string, (code: string, family: string) => boolean][] = [
  ['Wall mount', (c, f) => f === 'band' || f === 'rail'], ['Hook clamps', (_, f) => f === 'hook-clamp'], ['Hooks and holders', (_, f) => f === 'accessories']];

/** What's in the zip, from its plan (the very lines and hardware the zip and its text file are made from). */
export function kitContents(k: KitSelection, plan: KitPlan): Contents {
  const items: (ContentsItem & { family: string })[] = plan.lines.map((l) => {
    const f = family(l.set.family), spec = partsOf(f, f.params(l.set.rod, l.set.fits, l.set.options)).find((s) => s.code === l.code);
    const hook = l.code.startsWith('hook-'), reach = Number((l.set.options as { reach?: number }).reach ?? 35);
    const note = l.set.family === 'rail' && l.code !== 'rail-e2k' ? 'shown as 2-dowel piece'
      : hook && reach !== 35 ? 'shown at 35 mm reach'
      : (l.code === 'u-holder' || l.code === 'ring-holder') && l.file !== `${l.qty}x-${l.code}.stl` ? 'shown at default size' : '';
    const name = l.set.family === 'hook-clamp' && l.code === 'cover' ? 'Hook clamp cover' : partName(spec?.label ?? l.code);
    return { code: l.code, file: l.file, qty: l.qty, name, drawing: partDrawing(l.code), note, family: l.set.family };
  });
  const hw = new Map<string, Contents['hardware'][number]>();
  // the hardware as the zip's text file lists it (the plan's own sums), merged by what is bought (one nut, two uses)
  for (const line of (plan.text['parts-and-hardware.txt'] ?? '').split('Hardware:\n')[1]?.split('\n\n')[0].split('\n') ?? []) {
    const m = line.match(/^\s*(\d+) [x×] (.+)$/);
    if (!m) continue;
    const h = hardwareOf(m[2]), key = h.drawing || h.name, was = hw.get(key);
    if (was) { was.qty += Number(m[1]); was.items.push(m[2]); } else hw.set(key, { ...h, qty: Number(m[1]), items: [m[2]] });
  }
  const groups = GROUPS.map(([title, test]) => {
    const list = items.filter((i) => test(i.code, i.family));
    const clamps = title === 'Hook clamps' ? list.find((i) => i.code === 'clamp-rear')?.qty ?? 0 : 0;
    return { title, count: title === 'Hook clamps' && clamps ? `${clamps} clamp${clamps > 1 ? 's' : ''}` : '',
      items: list.map(({ family: _f, ...rest }) => rest) };
  }).filter((g) => g.items.length);
  const parts = items.reduce((s, i) => s + i.qty, 0), pieces = [...hw.values()].reduce((s, h) => s + h.qty, 0);
  return { groups, hardware: [...hw.values()], parts, files: items.length, pieces,
    notes: ['Printed parts to one scale, as printed; hardware at 2×.',
      ...(drawnAt(k) ? [drawnAt(k)] : [])] };
}

/** The contents as HTML. */
export function contentsHTML(c: Contents): string {
  const size = (drawing: string) => {
    const m = (SPRITES.contents.sprites as Record<string, { w: number; h: number }>)[drawing.replace(/^.*\/c-(.*)\.svg$/, '$1')];
    return m ? ` width="${m.w}" height="${m.h}"` : '';
  };
  const cell = (drawing: string, qty: number, name: string, file = '', note = '', hw = false) =>
    `<li class="kc-item${hw ? ' hw' : ''}">${drawing ? `<img src="${drawingSrc(drawing)}" alt=""${size(drawing)} loading="lazy" decoding="async">` : '<span class="kc-none"></span>'}`
    + `<span class="kc-qty">× ${qty}</span><span class="kc-name">${esc(name)}</span>`
    + (file ? `<span class="kc-file">${esc(file)}</span>` : '') + (note ? `<span class="kc-note">${esc(note)}</span>` : '') + '</li>';
  return `<p class="kc-total"><b>${c.parts}</b> printed part${c.parts === 1 ? '' : 's'} (${c.files} file${c.files === 1 ? '' : 's'}) · `
    + `${c.pieces} hardware piece${c.pieces === 1 ? '' : 's'}.</p>`
    + c.groups.map((g) => `<div class="kc-group"><h3 class="lab">${esc(g.title)}${g.count ? `<small>${esc(g.count)}</small>` : ''}</h3><ul class="kc-list">`
      + g.items.map((i) => cell(i.drawing, i.qty, i.name, i.file, i.note)).join('') + '</ul></div>').join('')
    + `<div class="kc-group"><h3 class="lab">Hardware</h3><ul class="kc-list">${c.hardware.map((h) => cell(h.drawing, h.qty, h.name, '', '', true)).join('')}</ul></div>`
    + c.notes.map((n) => `<p class="fine">${esc(n)}</p>`).join('');
}

/** Every item a kit line can carry, for the checks: the kit's item ids. */
export const KIT_HEADS = KIT_ITEMS.map((i) => i.id);

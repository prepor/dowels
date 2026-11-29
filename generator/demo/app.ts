// The generator page: the controls, the three.js viewer and the test hook window.__gen (demo/smoke.mjs). What can be
// picked, its ranges, refusals, warnings, hardware and the kit come from catalog.ts (the families' own parameter code,
// run on this thread on every change); the parts are built by worker.ts.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js';
import { FITS } from '../src/lib/fits.ts';
import type { Fits } from '../src/lib/fits.ts';
import { offeredOf } from '../src/lib/family.ts';
import { family } from '../src/families/index.ts';
import { RAIL_OFFERED } from '../src/families/rail/params.ts';
import { U_RANGES, RING_RANGES, uReach, uMinimumHeight, ringMinimumReach, ringMinimumHeight, ringMaximumReach, ringSection, ringShown,
  ringFixedBelow, ringFitOf, ringRetarget, ringBoreMouth, RING_FULL_FROM, RING_DEFAULTS } from '../src/families/accessories/holderParams.ts';
import type { UDimensions } from '../src/families/accessories/holderParams.ts';
import { REACH_RANGE } from '../src/families/accessories/params.ts';
import { DEFAULT_KIT, DEFAULT_SELECTION, FIT_FIELDS, HOOK_KINDS, KIT_ITEMS, PER_ROD, PRODUCTS, U_LABELS, fitBands, uReachText,
  holderFileStem, kitPlan, pictureSpacingRefusal, plan } from './catalog.ts';
import type { KitSelection, Plan, PlanPart, ProductId, Selection } from './catalog.ts';
import type { BuildSet, FromWorker, Inject, PartMesh, ToWorker } from './protocol.ts';
import { FIT_TEXT, FITS_NOTE, INCOMPLETE, OFF, REASONS, kitProgressText, plainWords, span } from './texts.ts';
import { DRAWINGS, KIT_DIR, contentsHTML, kitContents, setDrawingSrc, setKitDir, wallHTML, wallPicture } from './kitpic.ts';

// This script, the worker, its wasm and the kit drawings are one revision of the site (r/<digest>/ on the site, named by
// their content: generator/demo/serve.mjs): each is found next to this script, never next to the page, so a page can't
// load another revision's files.
setKitDir(new URL('kit/', import.meta.url).pathname);

// The page fails closed, and once whole it asks its revision for nothing more (README "The generator page"). Every
// download control arrives off in the HTML and comes on only once the page is whole: everything it can ever need from
// r/<digest>/ is loaded and held by the page: both stylesheets (their load and error events, recorded by the page's
// head as they happen), every font they declare (document.fonts), this script (it runs), the worker and its wasm (the
// worker's 'ready'), and every kit drawing (DRAWINGS, fetched here and kept as blobs: the picture shows them from
// memory). Until then every gate, the handover gate included, says "page still loading"; any of them failing first, by
// any route (an element's error, a font, a fetch, the worker), is the one "didn't load completely" state. Once whole,
// the page is one consistent revision in memory: every download is made here from it, so it keeps working when that
// revision is deleted from the server and when the visitor is offline, and nothing it does later can fail to load.
const revision = { whole: false };
const head = (window as unknown as { __rev?: { failed: string[]; loaded: string[]; whole: boolean; wholeAt?: number } }).__rev ?? { failed: [], loaded: [], whole: false };
let workerUp: () => void = () => {};
const workerReady = new Promise<void>((ok) => { workerUp = ok; });
const loaded = (el: HTMLLinkElement, url: string) => new Promise<void>((ok, no) => {
  el.addEventListener('load', () => ok(), { once: true }); el.addEventListener('error', () => no(new Error(url)), { once: true });
});
/** The kit drawings the page holds: file name -> the object URL of its copy in memory. */
const held = new Map<string, string>();
setDrawingSrc((path) => held.get(path.slice(path.lastIndexOf('/') + 1)) ?? path);
async function establishWhole() {
  if (head.failed.length) throw new Error(head.failed[0]);
  // (a module script runs after the stylesheets before it have loaded or failed; the events cover any still pending)
  const sheets = [...document.querySelectorAll<HTMLLinkElement>('link[rel=stylesheet]')].map((l) =>
    (head.failed.includes(l.href) ? Promise.reject(new Error(l.href)) : head.loaded.includes(l.href) || l.sheet ? Promise.resolve() : loaded(l, l.href)));
  await Promise.all(sheets);
  const fonts: Promise<unknown>[] = [];
  document.fonts.forEach((f) => { fonts.push(f.load()); });
  const drawings = DRAWINGS.map(async (name) => {
    const r = await fetch(`${KIT_DIR}${name}`);
    if (!r.ok) throw new Error(name);
    held.set(name, URL.createObjectURL(await r.blob()));
  });
  await Promise.all([...fonts, ...drawings, workerReady]);
}

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const fmt = (v: number) => String(Math.round(v * 1000) / 1000);
/** A reason as the end of a sentence: one full stop. */
const stop = (s: string) => (/[.]$/.test(s) ? s : `${s}.`);
const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);

// ------------------------------------------------------------------------------------------------ state
type Status = 'idle' | 'building' | 'ok' | 'error';
interface PartState { status: Status; buildMs?: number; volume?: number; solids?: number; error?: string; role: string; cached?: boolean }
const sel: Selection = structuredClone(DEFAULT_SELECTION);
const kitSel: KitSelection = structuredClone(DEFAULT_KIT);
let current: Plan = plan(sel);
const state = {
  ready: false, fatal: '', incomplete: false, wasmMs: 0, buildId: 0, doneId: 0, buildMs: 0, totalMs: 0, frames: 0,
  /** What the viewer's loader shows while the settings on screen are being made (null once their build is done): the
   *  product, whether the tool was still loading when it began, the parts in the worker's order with those made (ok or
   *  failed), the part in hand (`active`, from the worker's step), the fit checks running or passed, and whether an
   *  older build is being stopped first. `message`: the loader's line when nothing is being made (refused, failed). */
  loading: null as null | { what: string; tool: boolean; keys: string[]; ok: string[]; failed: string[]; active: string;
    label: string; checking: boolean; checked: boolean; stopping: boolean; since: number },
  loaderMessage: '' as '' | 'refused' | 'none' | 'fatal',
  /** Building ahead: the hook clamp at the current dowel and fits, built in the background once the page is
   *  idle; 'skipped' with why when it may not run (hidden, saving data). Shown nowhere: for the checks and the report. */
  ahead: { status: 'off', why: '', key: '', built: 0, hits: 0, ms: 0 } as { status: 'off' | 'waiting' | 'running' | 'stopping' | 'done' | 'stopped' | 'skipped';
    why: string; key: string; built: number; hits: number; ms: number },
  parts: {} as Record<string, PartState>,
  mating: {} as Record<string, { ok: boolean; failed: string[]; count: number; error?: string }>,
  kit: { status: '', files: [] as string[], error: '' } as { status: string; files: string[]; error: string; selection?: KitSelection },
  /** Every download and kit asked for by a button: the file handed over, or why not. */
  results: [] as { what: string; name?: string; why?: string }[],
};
let pending: { plan: Plan; inject?: Inject; key: string } | null = null;
/** The settings as one key: a download is of the settings it was built at, or of nothing. */
const selKey = () => JSON.stringify(sel);
/** The settings the last finished build (or refusal) was of; buildingKey: of the build in flight. */
let builtKey = '', buildingKey = '';
/** The fields holding typed text not yet committed (id -> the text): every download and the kit are off meanwhile. Set
 *  by a field's input event, cleared only by that field's commit (its change event; leaving it commits what it shows):
 *  no render, kit or worker reply touches it. */
const edits = new Map<string, string>();
const editing = () => (edits.size ? OFF.typing : '');
/** What a result (an export, a kit) was made of, taken when it was asked for: the page's settings, and the kit's for a
 *  kit. Its file name and kit.json come from here; it leaves the page only while these are still the settings. */
interface Snapshot { key: string; sel: Selection; kit?: KitSelection; kitKey?: string }
/** A render is replacing fields (a field it removes is not "left" by the user: nothing is committed). */
let rendering = 0;
let inFlight: number | null = null;
const busy = () => inFlight !== null || pending !== null;

// ------------------------------------------------------------------------------------------------ viewer
// Drawn as the site draws its parts: on paper, a graphite outline round every solid (an edge pass over the depth and the
// normals of the solids), the part's own CAD edges as finer lines, a light hatch on the faces turned from the light, wood
// grain on the rods, and the mating parts it is shown with as a faint grey ghost. No colour, no gloss. Never takes the
// page's scrolling: a plain wheel and a vertical swipe scroll the page; a drag turns the view, a pinch, Ctrl/⌘ + wheel
// or the +/− buttons zoom it.
const PAPER = new THREE.Color(0xf6f6f6), INK = new THREE.Color(0x151515);
// the same two as the shaders' sRGB output values (a ShaderMaterial writes what it computes: no colour-space step)
const srgb = (c: THREE.Color) => new THREE.Vector3(...c.clone().convertLinearToSRGB().toArray());
const PAPER_RGB = srgb(PAPER), INK_RGB = srgb(INK);
const SOLID = 1, LINES = 2, WALL = 3;                  // layers: the outline pass sees the solids alone
const viewer = $('viewer');
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.autoClear = false;
viewer.prepend(renderer.domElement);
const scene = new THREE.Scene();                       // the parts, the rods, the wall
const ghosts = new THREE.Scene();                      // the mating parts they are shown with
const camera = new THREE.PerspectiveCamera(30, 1, 1, 8000);
camera.up.set(0, 0, 1);                               // clamp frame: rod axis z, wall at -y, room at +y
const controls = new OrbitControls(camera, renderer.domElement);
renderer.domElement.style.touchAction = 'pan-y';      // a vertical swipe is the browser's: it scrolls the page
// Touch is the page's first: the controls never see a touch. One finger turns the view only once its move is clearly
// sideways (past TOUCH_SLOP px, 1.5 x more across than down); until then, and for any other move, nothing turns, so a
// vertical swipe scrolls the page with the model still. Two fingers pinch to zoom.
const TOUCH_SLOP = 10;
const touches = new Map<number, { x0: number; y0: number; x: number; y: number }>();
let touchMode: '' | 'turn' | 'page' | 'pinch' = '', pinchFrom = 0;
const spread = () => { const [a, b] = [...touches.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
viewer.addEventListener('pointerdown', (e) => {
  if (e.pointerType !== 'touch') return;
  e.stopPropagation();
  touches.set(e.pointerId, { x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY });
  if (touches.size === 2) { touchMode = 'pinch'; pinchFrom = spread(); } else if (touches.size === 1) touchMode = '';
}, { capture: true });
viewer.addEventListener('pointermove', (e) => {
  if (e.pointerType !== 'touch') return;
  e.stopPropagation();
  const t = touches.get(e.pointerId);
  if (!t) return;
  const was = t.x;
  t.x = e.clientX; t.y = e.clientY;
  if (touchMode === 'pinch') {
    const d = touches.size === 2 ? spread() : 0;
    if (d > 0 && pinchFrom > 0) zoom(pinchFrom / d);
    pinchFrom = d;
  } else if (touchMode === '') {
    const dx = t.x - t.x0, dy = t.y - t.y0;
    if (Math.hypot(dx, dy) >= TOUCH_SLOP) touchMode = Math.abs(dx) > 1.5 * Math.abs(dy) ? 'turn' : 'page';
  } else if (touchMode === 'turn') {
    turn((-2 * Math.PI * (t.x - was)) / viewer.clientHeight);
  }
}, { capture: true });
for (const type of ['pointerup', 'pointercancel'] as const) {
  viewer.addEventListener(type, (e) => {
    if (e.pointerType !== 'touch') return;
    e.stopPropagation();
    touches.delete(e.pointerId);
    if (!touches.size) touchMode = '';
    else if (touchMode === 'pinch') touchMode = 'page';                  // one finger left of a pinch: nothing more
  }, { capture: true });
}
// a plain wheel scrolls the page and never reaches the controls; Ctrl/⌘ + wheel (a trackpad pinch) zooms the view
viewer.addEventListener('wheel', (e) => { if (!e.ctrlKey && !e.metaKey) e.stopPropagation(); }, { capture: true, passive: true });
controls.addEventListener('change', () => requestRender());

/** A face's fill: paper, hatched where it turns from the light (upper left, as in the site's drawings), cross-hatched in
 *  the deepest shade; `grain` draws wood grain along a rod (its local y axis). */
const fill = (strength: number, grain = 0) => new THREE.ShaderMaterial({
  uniforms: { paper: { value: PAPER_RGB }, ink: { value: INK_RGB }, dpr: { value: renderer.getPixelRatio() }, strength: { value: strength },
    grain: { value: grain } },
  vertexShader: `varying vec3 vN; varying vec3 vP; varying vec3 vO;
    void main() {
      vN = normalize(normalMatrix * normal); vP = position; vO = normal;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }`,
  fragmentShader: `uniform vec3 paper; uniform vec3 ink; uniform float dpr; uniform float strength; uniform float grain;
    varying vec3 vN; varying vec3 vP; varying vec3 vO;
    // a line every 'spacing' along v (in px), 'width' px wide, antialiased
    float lines(float v, float spacing, float width) {
      float d = (0.5 - abs(fract(v / spacing) - 0.5)) * spacing;
      return 1.0 - smoothstep(width * 0.5, width * 0.5 + 0.9, d);
    }
    void main() {
      vec3 n = normalize(vN);
      if (!gl_FrontFacing) n = -n;
      float lit = dot(n, normalize(vec3(-0.5, 0.65, 0.6)));
      vec2 p = gl_FragCoord.xy / dpr;
      float a = (1.0 - smoothstep(0.02, 0.22, lit)) * lines(p.x + p.y, 6.0, 0.6) * 0.5;
      a = max(a, (1.0 - smoothstep(-0.5, -0.3, lit)) * lines(p.x - p.y, 6.0, 0.6) * 0.42);
      if (grain > 0.0 && abs(vO.y) < 0.5) {             // along the rod's side, never on its end faces
        float g = atan(vP.x, vP.z) * 7.0 + sin(vP.y * 0.05 + atan(vP.x, vP.z) * 3.0) * 0.3;
        float d = (0.5 - abs(fract(g) - 0.5)) / max(fwidth(g), 1e-4);
        float facing = smoothstep(0.15, 0.6, abs(n.z));      // thinned out where the side turns away
        a = max(a, (1.0 - smoothstep(0.15, 0.9, d)) * grain * facing * (0.5 + 0.5 * fract(floor(g) * 0.618)));
      }
      gl_FragColor = vec4(mix(paper, ink, a * strength), 1.0);
    }`,
  side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
});
const PART_FILL = fill(1), ROD_FILL = fill(0.8, 0.32);
/** The wall behind the rods: a light wash that fades out toward its edges (no hard rectangle in the drawing). */
const WALL_FILL = new THREE.ShaderMaterial({
  uniforms: { paper: { value: PAPER_RGB }, ink: { value: INK_RGB } },
  vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform vec3 paper; uniform vec3 ink; varying vec2 vUv;
    void main() {
      vec2 e = min(vUv, 1.0 - vUv);
      float a = smoothstep(0.0, 0.3, e.x) * smoothstep(0.0, 0.3, e.y) * 0.06;
      gl_FragColor = vec4(mix(paper, ink, a), 1.0);
    }`,
  side: THREE.DoubleSide, depthWrite: false,
});
const lineMaterial = (color: number, linewidth: number, opacity = 1) =>
  new LineMaterial({ color, linewidth, transparent: opacity < 1, opacity, depthWrite: false });
const PART_LINE = lineMaterial(0x2b2b2b, 1.0), GHOST_LINE = lineMaterial(0x8c8c8c, 1.0, 0.85);
// a ghost hides its own back edges (its depth first, no colour), then lays a thin veil of paper over what is behind it
const GHOST_DEPTH = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
const GHOST_VEIL = new THREE.MeshBasicMaterial({ color: PAPER, transparent: true, opacity: 0.5, depthWrite: false, side: THREE.DoubleSide,
  depthFunc: THREE.LessEqualDepth, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
// a part on screen whose settings changed: faint and without its outline until its new shape comes, so it never looks
// current (and gone at once when the product changes)
const STALE_FILL = fill(0.22), STALE_LINE = lineMaterial(0xb8b8b8, 1.0);
const LINE_MATERIALS = [PART_LINE, GHOST_LINE, STALE_LINE];

// the outline: the solids' view normals and depth into a target, then an edge pass over it laid on the drawing
const NORMALS = new THREE.MeshNormalMaterial({ side: THREE.DoubleSide });
const normalTarget = new THREE.WebGLRenderTarget(1, 1, { depthTexture: new THREE.DepthTexture(1, 1), minFilter: THREE.NearestFilter,
  magFilter: THREE.NearestFilter });
const OUTLINE = new THREE.ShaderMaterial({
  uniforms: { tN: { value: normalTarget.texture }, tD: { value: normalTarget.depthTexture }, texel: { value: new THREE.Vector2() },
    r: { value: 1 }, near: { value: 1 }, far: { value: 100 }, ink: { value: INK_RGB } },
  vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
  fragmentShader: `uniform sampler2D tN; uniform sampler2D tD; uniform vec2 texel; uniform float r; uniform float near; uniform float far;
    uniform vec3 ink; varying vec2 vUv;
    float z(vec2 uv) { return (near * far) / (far - (far - near) * texture2D(tD, uv).x); }
    vec3 n(vec2 uv) { return texture2D(tN, uv).xyz * 2.0 - 1.0; }
    void main() {
      vec2 ox = vec2(texel.x * r, 0.0), oy = vec2(0.0, texel.y * r);
      float c = z(vUv), l = z(vUv - ox), rt = z(vUv + ox), d = z(vUv - oy), u = z(vUv + oy);
      float near4 = min(c, min(min(l, rt), min(d, u)));
      float e = max(abs(l + rt - 2.0 * c), abs(d + u - 2.0 * c)) / near4;
      float edge = smoothstep(0.004, 0.012, e);
      if (texture2D(tN, vUv).a > 0.5) {
        vec3 nc = n(vUv);
        float k = max(max(1.0 - dot(nc, n(vUv - ox)), 1.0 - dot(nc, n(vUv + ox))), max(1.0 - dot(nc, n(vUv - oy)), 1.0 - dot(nc, n(vUv + oy))));
        edge = max(edge, smoothstep(0.3, 0.55, k) * 0.75);
      }
      gl_FragColor = vec4(ink, edge * 0.92);
    }`,
  transparent: true, depthTest: false, depthWrite: false,
});
const overlayScene = new THREE.Scene(), overlayCamera = new THREE.OrthographicCamera();
const outlineQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), OUTLINE);
outlineQuad.frustumCulled = false;
overlayScene.add(outlineQuad);

const drawSize = new THREE.Vector2();
function draw() {
  renderer.getDrawingBufferSize(drawSize);
  if (normalTarget.width !== drawSize.x || normalTarget.height !== drawSize.y) normalTarget.setSize(drawSize.x, drawSize.y);
  // 1. the solids' normals and depth (parts and rods; not the wall, not the lines, not the ghosts)
  renderer.setRenderTarget(normalTarget);
  renderer.setClearColor(0x000000, 0);
  renderer.clear();
  camera.layers.set(SOLID);
  scene.overrideMaterial = NORMALS;
  renderer.render(scene, camera);
  scene.overrideMaterial = null;
  // 2. the drawing: hatched faces and their CAD edges, then the outline over them, then the ghosts
  renderer.setRenderTarget(null);
  renderer.setClearColor(PAPER, 1);
  renderer.clear();
  camera.layers.set(SOLID); camera.layers.enable(LINES); camera.layers.enable(WALL);
  renderer.render(scene, camera);
  OUTLINE.uniforms.texel.value.set(1 / drawSize.x, 1 / drawSize.y);
  OUTLINE.uniforms.r.value = Math.max(1, Math.round(renderer.getPixelRatio()));
  OUTLINE.uniforms.near.value = camera.near; OUTLINE.uniforms.far.value = camera.far;
  renderer.render(overlayScene, overlayCamera);
  camera.layers.enableAll();
  renderer.render(ghosts, camera);
}
let renderQueued = false;
function requestRender() {
  if (renderQueued) return;
  renderQueued = true;
  requestAnimationFrame(() => { renderQueued = false; draw(); state.frames++; });
}
new ResizeObserver(() => {
  const w = viewer.clientWidth, h = viewer.clientHeight;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  for (const m of LINE_MATERIALS) m.resolution.set(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  requestRender();
}).observe(viewer);

const layered = <T extends THREE.Object3D>(o: T, layer: number) => { o.layers.set(layer); return o; };
const edgeLines = (positions: ArrayLike<number>, material: LineMaterial) =>
  new LineSegments2(new LineSegmentsGeometry().setPositions(positions as Float32Array), material);
const groups = new Map<string, THREE.Group>();
/** The parts on screen that are not of the settings shown (drawn faint), and the product the parts on screen are of. */
const staleKeys = new Set<string>();
let shownProduct = '';
const stage = new THREE.Group();                       // the rod stubs and the wall
scene.add(stage);

function dispose(g: THREE.Object3D) {
  for (const c of [...g.children]) {
    g.remove(c);
    dispose(c);
    if (c instanceof THREE.Mesh) c.geometry.dispose();
  }
}
function clearScene() {
  for (const g of groups.values()) { g.parent?.remove(g); dispose(g); }
  groups.clear();
  staleKeys.clear();
  dispose(stage);
}
function removePart(key: string) {
  const g = groups.get(key);
  if (g) { g.parent?.remove(g); dispose(g); }
  groups.delete(key);
  staleKeys.delete(key);
}
/** A setting changed (the plan `p` is now on screen): the parts drawn stop looking current at once. Another product: they
 *  go; the same product: they turn faint until their new shapes replace them. The rods and wall are the new plan's. */
function showChange(p: Plan): boolean {
  const fresh = sel.product !== shownProduct;
  if (fresh) { clearScene(); shownProduct = sel.product; }
  else for (const key of groups.keys()) staleKeys.add(key);           // not of these settings: replaced, or gone at done
  placeContext(p);
  if (fresh) resetView(); else requestRender();
  return fresh;
}
/** The parts still on screen from before turn faint (when the loader's veil comes: a result in one frame never dims). */
function dimStale() {
  for (const key of staleKeys) {
    groups.get(key)?.traverse((o) => {
      if (o instanceof THREE.Mesh && o.material === PART_FILL) { o.material = STALE_FILL; o.layers.set(WALL); }
      else if (o instanceof LineSegments2 && o.material === PART_LINE) o.material = STALE_LINE;
    });
  }
  requestRender();
}

/** The rod stubs and the wall of the plan (drawn behind the parts). */
function placeContext(p: Plan) {
  dispose(stage);
  let x0 = Infinity, x1 = -Infinity;
  for (const r of p.rods) {
    const geo = new THREE.CylinderGeometry(r.R, r.R, r.z[1] - r.z[0], 96);
    const rod = new THREE.Group();
    rod.add(layered(new THREE.Mesh(geo, ROD_FILL), SOLID), layered(edgeLines(new THREE.EdgesGeometry(geo, 30).attributes.position.array, PART_LINE), LINES));
    rod.rotation.x = Math.PI / 2;
    rod.position.set(r.x, r.y ?? 0, (r.z[0] + r.z[1]) / 2);
    stage.add(rod);
    x0 = Math.min(x0, r.x - 40); x1 = Math.max(x1, r.x + 40);
  }
  if (p.rods.length) {
    const wall = layered(new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, 120), WALL_FILL), WALL);
    wall.rotation.x = -Math.PI / 2;
    wall.position.set((x0 + x1) / 2, p.wallY - 0.05, Math.max(...p.rods.map((r) => r.z[1])) - 60);
    stage.add(wall);
  }
}

function setMesh(part: PlanPart, m: PartMesh) {
  const ghost = part.role === 'context';
  staleKeys.delete(part.key);
  let g = groups.get(part.key);
  if (!g) { g = new THREE.Group(); groups.set(part.key, g); (ghost ? ghosts : scene).add(g); }
  dispose(g);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(m.vertices, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(m.normals, 3));
  geo.setIndex(new THREE.BufferAttribute(m.triangles, 1));
  geo.computeBoundingBox();
  if (ghost) {
    const depth = new THREE.Mesh(geo, GHOST_DEPTH), veil = new THREE.Mesh(geo, GHOST_VEIL), lines = edgeLines(m.edges, GHOST_LINE);
    depth.renderOrder = 0; veil.renderOrder = 1; lines.renderOrder = 2;
    g.add(depth, veil, lines);
  } else {
    g.add(layered(new THREE.Mesh(geo, PART_FILL), SOLID), layered(edgeLines(m.edges, PART_LINE), LINES));
  }
  g.position.set(...part.offset);
}

const DEFAULT_DIRECTION = new THREE.Vector3(0.62, 1, 0.5).normalize();
function resetView() {
  const box = new THREE.Box3();
  for (const g of groups.values()) box.expandByObject(g);
  // no part yet: a clamp's size round the first rod (the wall's plane would frame far too wide)
  if (box.isEmpty()) box.set(new THREE.Vector3(-25, -21, -14), new THREE.Vector3(25, 20, 27));
  const sphere = box.getBoundingSphere(new THREE.Sphere());
  const vfov = THREE.MathUtils.degToRad(camera.fov);
  const fov = camera.aspect < 1 ? 2 * Math.atan(Math.tan(vfov / 2) * camera.aspect) : vfov;
  const distance = (sphere.radius / Math.sin(fov / 2)) * 1.08;
  controls.target.copy(sphere.center);
  camera.position.copy(DEFAULT_DIRECTION).multiplyScalar(distance).add(sphere.center);
  camera.near = Math.max(0.5, distance / 100); camera.far = distance * 20; camera.updateProjectionMatrix();
  controls.update();
  requestRender();
}
function zoom(f: number) {
  camera.position.sub(controls.target).multiplyScalar(f).add(controls.target);
  controls.update();
  requestRender();
}
/** Turn the view about the vertical (the rod axis) through the target, as the controls' sideways drag does. */
function turn(angle: number) {
  camera.position.sub(controls.target).applyAxisAngle(camera.up, angle).add(controls.target);
  controls.update();
  requestRender();
}
$('reset').addEventListener('click', resetView);
$('zoomIn').addEventListener('click', () => zoom(0.8));
$('zoomOut').addEventListener('click', () => zoom(1.25));

// ------------------------------------------------------------------------------------------------ controls
const product = () => PRODUCTS.find((p) => p.id === sel.product)!;
function renderProducts() {
  const box = $('products');
  box.innerHTML = PRODUCTS.map((p) => `<label class="${p.id === sel.product ? 'on' : ''}"><input type="radio" name="product" value="${p.id}"`
    + `${p.id === sel.product ? ' checked' : ''}><span>${esc(p.label)}</span></label>`).join('');
  for (const i of box.querySelectorAll<HTMLInputElement>('input')) {
    i.addEventListener('change', () => { sel.product = i.value as ProductId; renderAll(); requestBuild(); });
  }
  $('blurb').textContent = product().blurb;
}

const slider = $<HTMLInputElement>('d'), num = $<HTMLInputElement>('dnum');
function rodRange() {
  const id = sel.product === 'hooks' || sel.product === 'ring-holder' || sel.product === 'u-holder' ? 'accessories' : sel.product;
  try { return offeredOf(family(id), sel.fits); } catch { return { min: 18, max: 26 }; }   // refused fits: the plan says why
}
function renderRod() {
  const kind = product().rod;
  $('rodPanel').hidden = kind !== 'slider';
  const r = rodRange();
  slider.min = num.min = String(Math.min(18, r.min)); slider.max = num.max = String(Math.max(26, r.max));
  slider.value = String(sel.rod); num.value = fmt(sel.rod);
  for (const b of $('presets').querySelectorAll<HTMLButtonElement>('button')) b.classList.toggle('on', Number(b.dataset.d) === sel.rod);
  const datum = $('rodDatum');
  datum.hidden = kind !== 'datum';
  if (kind === 'datum') {
    // "(preview Ø..)" only when that dowel is shown: outside the range nothing is built (the refusal says why)
    const shown = sel.rod >= r.min && sel.rod <= r.max;
    datum.innerHTML = `Same part for Ø${fmt(r.min)} to ${fmt(r.max)} mm dowels${shown ? ` (preview Ø${fmt(sel.rod)})` : ''}.`;
  }
}
let debounce = 0;
slider.addEventListener('input', () => {
  sel.rod = Number(slider.value); num.value = fmt(sel.rod);
  refreshPlan();
  renderKitPicture();                                                     // the kit uses this dowel too
  showLoading();                                                          // at once: the build waits for the slider to rest
  clearTimeout(debounce);
  debounce = window.setTimeout(() => requestBuild(), 250);
});
num.addEventListener('change', () => { const d = Number(num.value); if (Number.isFinite(d)) sel.rod = d; renderAll(); requestBuild(); });
for (const b of $('presets').querySelectorAll<HTMLButtonElement>('button')) {
  b.addEventListener('click', () => { sel.rod = Number(b.dataset.d); renderAll(); requestBuild(); });
}

/** A number field: label, value, its accepted range and step; onChange gets the new value. */
function field(id: string, label: string, value: number, min: number, max: number, step: number, hint = '') {
  return `<div class="field"><label for="${id}">${esc(label)}</label><input type="number" id="${id}" value="${fmt(value)}" `
    + `min="${fmt(min)}" max="${fmt(max)}" step="${step}">${hint ? `<small>${hint}</small>` : ''}</div>`;
}
/** A field's new value: whatever was typed (an empty or non-numeric entry is NaN, which the plan refuses with its
 *  reason: a refused value is never silently replaced by the last good one). */
function bind(id: string, set: (v: number) => void) {
  const el = $<HTMLInputElement>(id);
  el.addEventListener('change', () => { set(el.value.trim() === '' ? NaN : Number(el.value)); renderAll(); requestBuild(); });
}

function uFields(prefix: string, d: UDimensions) {
  return (Object.keys(U_RANGES) as (keyof UDimensions)[]).map((key) => {
    const r = U_RANGES[key], max = key === 'mouthGap' ? Math.min(r.max, d.pocketWidth - 18.5) : r.max;
    const min = key === 'height' ? Math.min(r.max, uMinimumHeight(d.pocketWidth)) : r.min;
    return field(`${prefix}-${key}`, `${U_LABELS[key]}, mm`, d[key], min, max, .1, `${span(min, max, '')}${key === 'height' && min > r.min
      ? ' (raised for wide pocket)' : key === 'mouthGap' ? ' (≤ pocket − 18.5 mm)' : ''}`);
  }).join('') + `<p class="fine">${uReachText(d)}</p>`;
}
function ringFields(prefix: string, d: Selection['ring']) {
  const D = sel.fits.ringItemDiameter;
  if (ringFixedBelow(D)) {                         // below Ø35 the rule's height and reach, shown and fixed (README "Generic holder dimensions")
    const r = ringShown(D, d), fixed = (id: string, label: string, v: number) => field(id, label, v, v, v, .01, REASONS.ringFixed)
      .replace('<input ', '<input disabled ');
    return fixed(`${prefix}-reach`, 'Reach, mm', r.reach) + fixed(`${prefix}-height`, 'Height, mm', r.height);
  }
  const minHeight = ringMinimumHeight(D), maxReach = ringMaximumReach(D), minReach = ringMinimumReach(sel.fits.ringBore, ringSection(D));
  return field(`${prefix}-reach`, 'Reach, mm', d.reach, minReach, maxReach, .1,
    `${span(minReach, maxReach, '')} (clamp to item centre)`)
    + field(`${prefix}-height`, 'Height, mm', d.height, minHeight, RING_RANGES.height.max, .01, span(minHeight, RING_RANGES.height.max, ''));
}
/** A new item Ø: bore and mouth keep their fit a side relative to the rule (from Ø35 to 40: the same preload and
 *  opening, as before the ring rule). */
function movedItem(f: Fits, v: number): Partial<Fits> {
  if (!Number.isFinite(v)) return { ringItemDiameter: v };                 // refused as typed; the bore and mouth wait
  if (![f.ringItemDiameter, f.ringBore, f.ringMouth].every(Number.isFinite)) {
    const t = ringBoreMouth(v);                                             // after a refused value: the default fit
    return { ringItemDiameter: v, ringBore: t.bore, ringMouth: t.mouth };
  }
  if (v < RING_FULL_FROM || f.ringItemDiameter < RING_FULL_FROM) {
    const t = ringRetarget(f.ringItemDiameter, f.ringBore, f.ringMouth, v);
    return { ringItemDiameter: v, ringBore: t.bore, ringMouth: t.mouth };
  }
  const pre = f.ringItemDiameter - f.ringBore, open = f.ringItemDiameter - f.ringMouth;
  return { ringItemDiameter: v, ringBore: Math.round((v - pre) * 1e6) / 1e6, ringMouth: Math.round((v - open) * 1e6) / 1e6 };
}
/** Below Ø35 the ring's height and reach are the rule's (README "Generic holder dimensions"): a diameter change below Ø35 sets them, the
 *  page's and the kit's; the values set at Ø35 and up come back when the diameter does. A height or reach other than the
 *  rule's below Ø35 (only a forced one: the fields are fixed there) is refused, as the library refuses it. */
let ringAbove: { page: Selection['ring']; kit: Selection['ring'] } | null = null;
const below35 = (D: number) => Number.isFinite(D) && D < RING_FULL_FROM;
function ringsFor(oldD: number, D: number, page: Selection['ring'], kit: Selection['ring']) {
  if (below35(D)) { const r = ringSection(D), v = { reach: r.reach, height: r.height }; return { page: { ...v }, kit: { ...v } }; }
  if (below35(oldD) && Number.isFinite(D)) return ringAbove ?? { page: { reach: RING_DEFAULTS.reach, height: RING_DEFAULTS.height },
    kit: { reach: RING_DEFAULTS.reach, height: RING_DEFAULTS.height } };
  return { page, kit };
}
function syncRing(oldD: number, D: number) {
  if (below35(D) && !below35(oldD)) ringAbove = { page: { ...sel.ring }, kit: { ...kitSel.ring } };
  const r = ringsFor(oldD, D, sel.ring, kitSel.ring);
  sel.ring = { ...r.page }; kitSel.ring = { ...r.kit };
}
function setItemDiameter(v: number) {
  const old = sel.fits.ringItemDiameter;
  Object.assign(sel.fits, movedItem(sel.fits, v));
  syncRing(old, v);
}
/** The one ring fit field (mm a side; the default -0.4 is the rule's preload and opening at every Ø). */
const ringFit = (f: Fits) => ringFitOf(f.ringItemDiameter, f.ringBore);

function renderParams() {
  const box = $('params');
  let html = '';
  if (sel.product === 'rail') {
    const r = RAIL_OFFERED;
    html = `${field('railN', 'Dowels', sel.rail.n, r.n.min, r.n.max, 1, span(r.n.min, r.n.max, ''))}`
      + field('railPitch', 'Dowel spacing, mm', sel.rail.pitch, r.pitch.min, r.pitch.max, 1, span(r.pitch.min, r.pitch.max, ''))
      + field('railLen', 'Printer bed, mm', sel.rail.maxLen, r.maxLen.min, r.maxLen.max, 1, `${span(r.maxLen.min, r.maxLen.max, '')} (max piece length)`);
  } else if (sel.product === 'hooks') {
    html = `<div class="segb" id="kinds">${HOOK_KINDS.map((k) => `<button type="button" data-kind="${k.id}" class="${k.id === sel.hook.kind ? 'on' : ''}">${k.label}</button>`).join('')}</div>`
      + `<div class="field"><label for="reach">Reach, mm</label><input type="number" id="reach" value="${fmt(sel.hook.reach)}" min="${REACH_RANGE.min}" max="${REACH_RANGE.max}" step="1">`
      + `<input type="range" id="reachSlider" min="${REACH_RANGE.min}" max="${REACH_RANGE.max}" step="1" value="${sel.hook.reach}" aria-label="Reach (mm)"><small>${span(REACH_RANGE.min, REACH_RANGE.max, '')}</small></div>`;
  } else if (sel.product === 'u-holder') {
    html = uFields('u', sel.u);
  } else if (sel.product === 'ring-holder') {
    const fit = ringFit(sel.fits);
    html = `${field('itemDiameter', 'Item Ø, mm', sel.fits.ringItemDiameter, RING_RANGES.itemDiameter.min, RING_RANGES.itemDiameter.max, .1, `${span(RING_RANGES.itemDiameter.min, RING_RANGES.itemDiameter.max, '')}; ${REASONS.ringUntested}`)}`
      + ringFields('ring', sel.ring)
      + field('ringFit', 'Ring fit, mm/side', fit, -1.2, -.15, .05, 'Default -0.4; lower is tighter (moves bore and mouth).');
  }
  box.innerHTML = html;
  if (sel.product === 'rail') {
    bind('railN', (v) => (sel.rail.n = v)); bind('railPitch', (v) => (sel.rail.pitch = v)); bind('railLen', (v) => (sel.rail.maxLen = v));
  } else if (sel.product === 'hooks') {
    for (const b of box.querySelectorAll<HTMLButtonElement>('#kinds button')) {
      b.addEventListener('click', () => { sel.hook.kind = b.dataset.kind as Selection['hook']['kind']; renderAll(); requestBuild(); });
    }
    bind('reach', (v) => (sel.hook.reach = v));
    const rs = $<HTMLInputElement>('reachSlider');
    rs.addEventListener('input', () => { sel.hook.reach = Number(rs.value); $<HTMLInputElement>('reach').value = rs.value; refreshPlan();
      showLoading(); clearTimeout(debounce); debounce = window.setTimeout(() => requestBuild(), 300); });
  } else if (sel.product === 'u-holder') {
    for (const key of Object.keys(U_RANGES) as (keyof UDimensions)[]) bind(`u-${key}`, (v) => (sel.u[key] = v));
  } else if (sel.product === 'ring-holder') {
    bind('itemDiameter', setItemDiameter);
    bind('ring-reach', (v) => (sel.ring.reach = v)); bind('ring-height', (v) => (sel.ring.height = v));
    bind('ringFit', (v) => {
      const previous = ringFit(sel.fits);
      sel.fits.ringBore += 2 * (v - previous); sel.fits.ringMouth += 2 * (v - previous);
    });
  }
}

function renderFits() {
  const box = $('fits');
  box.innerHTML = FIT_FIELDS.map((f) => {
    const b = fitBands(f.key, sel.fits), t = FIT_TEXT[f.key];
    return field(`fit-${f.key}`, t.label, sel.fits[f.key], b.accepted.min, b.accepted.max, f.step,
      `${esc(t.what)} ${span(b.accepted.min, b.accepted.max, '')}, default ${fmt(b.default)}.`);
  }).join('');
  for (const f of FIT_FIELDS) bind(`fit-${f.key}`, (v) => { (sel.fits as Fits)[f.key] = v; });
}
$('fitsReset').addEventListener('click', () => { sel.fits = { ...FITS }; renderAll(); requestBuild(); });
$('fitsNote').textContent = FITS_NOTE;

/** The plan of the current selection into the page (no build). */
function refreshPlan() {
  current = plan(sel);
  const ref = $('refusal');
  ref.hidden = !current.refusal;
  ref.textContent = current.refusal;
  // a field outside its accepted range is marked
  for (const f of FIT_FIELDS) {
    const el = document.getElementById(`fit-${f.key}`) as HTMLInputElement | null;
    const b = fitBands(f.key, sel.fits).accepted;
    el?.classList.toggle('bad', !(sel.fits[f.key] >= b.min - 1e-9 && sel.fits[f.key] <= b.max + 1e-9));
  }
  $('warnBox').hidden = !current.warnings.length;
  $('warnings').innerHTML = current.warnings.map((w) => `<li>${esc(w)}</li>`).join('');
  $('hardware').innerHTML = current.hardware.length ? current.hardware.map((h) => `<li>${h.qty} × ${esc(h.item)}</li>`).join('') : '<li class="fine">None</li>';
  $('notes').hidden = !current.notes.length;
  $('notes').innerHTML = current.notes.map((n) => `<li>${esc(n)}</li>`).join('');
  $('piecesBox').hidden = !current.pieces;
  $('pieces').innerHTML = (current.pieces ?? []).map((x) => `<tr><td>${esc(current.parts.find((p) => p.code === x.code)?.label ?? x.code)}</td>`
    + `<td class="r">${fmt(x.length)} mm</td><td class="r">${x.perRow}</td></tr>`).join('');
  // the strength of a longer hook, against the 35 mm one (nothing to say at 35 mm)
  const s = current.stress;
  $('stressBox').hidden = !s || Math.abs(s.ratio - 1) < 1e-6;
  if (s) $('stress').textContent = `At ${fmt(s.reach)} mm reach, ${s.equalKg.toFixed(1)} kg bends the hook as much as 5 kg at 35 mm.`;
  const context = current.parts.some((x) => x.role === 'context');
  $('hint').textContent = `Drag to turn · Ctrl/⌘ + scroll or pinch to zoom${!context ? '.'
    : sel.product === 'hook-clamp' ? ' · Grey: J hook.' : ' · Grey: hook clamp.'}`;
  renderTable();
}

/** The whole page's settings from the selection. Never throws: whatever fails is a refusal with its reason (every download
 *  and the kit then off), never a stale page. */
function renderAll() {
  rendering++;
  for (const step of [renderProducts, renderRod, renderParams, renderFits, refreshPlan, renderKit]) {
    try { step(); } catch (err) {
      current = { ...current, refusal: `Could not build: ${plainWords(String((err as Error).message ?? err))}.`, sets: [], parts: [] };
      $('refusal').hidden = false; $('refusal').textContent = current.refusal;
    }
  }
  rendering--;
}

/** A built part leaves the page (STL, STEP) only when nothing is refused, nothing is building and every mating check
 *  of its family's set passed; otherwise why not. */
function blocked(key: string): string {
  const s = state.parts[key], part = current.parts.find((p) => p.key === key);
  // a stopped builder first: nothing is rebuilt or exported any more, whatever else holds
  if (state.fatal) return state.incomplete ? OFF.incomplete : OFF.stopped;
  if (!revision.whole) return OFF.loading;                                   // the page fails closed
  if (current.refusal) return current.refusal;
  // any change of a setting (the slider's first step, before its debounced build) turns every download off at once
  if (editing()) return editing();
  if (builtKey !== selKey()) return OFF.changed;
  if (busy()) return OFF.building;
  const ctx = failedContext();
  if (ctx) return OFF.contextFailed(ctx.label);
  if (!s || s.status !== 'ok' || !part) return OFF.notBuilt;
  const why = matingOff(part.family);
  return why;
}
/** A part shown with the product (the hook clamp a hook hangs in) that failed to build: it turns every download and
 *  the kit off, and the table says which and why (not only counted in the status). */
const failedContext = () => current.parts.find((p) => p.role === 'context' && state.parts[p.key]?.status === 'error');
/** Why the mating checks of a main set don't clear its parts ('' when they pass). */
function matingOff(fam: string): string {
  const m = state.mating[fam];
  if (!m) return OFF.notChecked;
  if (m.error) return OFF.checkCouldNotRun(m.error);
  if (!m.ok) return OFF.checkFails(m.failed[0]);
  return '';
}
/** The kit's settings: the kit's own fields with the page's current rod and fits (never a copy taken earlier). */
const kitSelection = (): KitSelection => ({ ...kitSel, u: { ...kitSel.u }, ring: { ...kitSel.ring }, items: kitSel.items.map((i) => ({ ...i })), rod: sel.rod, fits: { ...sel.fits } });
const snapshot = (kit = false): Snapshot => {
  const s: Snapshot = { key: selKey(), sel: structuredClone(sel) };
  if (kit) { s.kit = kitSelection(); s.kitKey = JSON.stringify(s.kit); }
  return s;
};
/** Why a result of `s` may not leave the page now ('' when it may): a field being edited, or the settings no longer
 *  the ones it was made of. Part of the handover gate. */
function late(s: Snapshot): string {
  if (editing()) return editing();
  if (selKey() !== s.key || (s.kitKey !== undefined && JSON.stringify(kitSelection()) !== s.kitKey)) return OFF.late;
  return '';
}
/** THE handover gate ('' when the bytes of `s` may leave the page now, else why not). Every handover of bytes passes it
 *  (an STL, a STEP, the kit; the buttons and the test hooks alike), judged at the moment of the handover: after the last
 *  await, with nothing asynchronous between it and the bytes leaving (save(), or the hook's return). It refuses when the
 *  builder has stopped, a field holds uncommitted text, or the settings are no longer the snapshot's; `also`: the
 *  path's own gate, judged at the same moment (a part: blocked(key); the kit: kitGate). A stop during the final byte
 *  read once let the bytes through, the read's check knowing only edits and settings. */
function handover(s: Snapshot, also: () => string = () => ''): string {
  if (state.fatal) return state.incomplete ? OFF.incomplete : OFF.stopped;   // a stopped builder, or a page not whole
  if (!revision.whole) return OFF.loading;                                   // the page fails closed
  return late(s) || also();
}
/** Why the kit is off ('' when it is on): the page's settings refused, being edited, changed and not yet built and
 *  checked, building, a mating check of the page's build failing, the kit's own plan refused; kitOff: or a kit being made. */
function kitGate(): string {
  if (state.fatal) return state.incomplete ? OFF.incomplete : OFF.stopped;
  if (!revision.whole) return OFF.loading;                                   // the page fails closed
  if (current.refusal) return OFF.refused;
  if (editing()) return editing();
  if (builtKey !== selKey()) return OFF.changed;
  if (busy()) return OFF.building;
  const ctx = failedContext();
  if (ctx) return OFF.contextFailed(ctx.label);
  for (const set of current.sets.filter((x) => x.role === 'main')) {
    const why = matingOff(set.family);
    if (why) return why;
  }
  const k = kitPlan(kitSelection());
  if (k.refusal) return k.refusal;
  return '';
}
const kitOff = () => kitGate() || (state.kit.status === 'building' ? OFF.kitBusy : '');

// ------------------------------------------------------------------------------------------------ parts table
function renderTable() {
  const tbody = $('parts');
  const main = current.parts.filter((p) => p.role === 'main');
  tbody.innerHTML = main.map((p) => {
    const s = state.parts[p.key] ?? { status: 'idle' };
    const why = blocked(p.key), dis = why ? ` disabled title="${esc(why)}"` : '';
    return `<tr data-key="${p.key}" class="${s.status === 'error' ? 'err' : s.status === 'ok' ? '' : 'wait'}"><td>${esc(p.label)}</td>`
      + `<td class="dl"><button type="button" data-f="stl"${dis}>STL</button><button type="button" data-f="step"${dis}>STEP</button></td></tr>`
      + (s.status === 'error' ? `<tr class="err"><td colspan="2" class="msg">Build failed: ${esc(s.error ?? '')}</td></tr>` : '');
  }).join('')
    // a part shown with it that failed (the status counts it): which, why, and that the downloads are off
    + current.parts.filter((p) => p.role === 'context' && state.parts[p.key]?.status === 'error').map((p) =>
      `<tr class="err" data-context="${p.key}"><td colspan="2" class="msg">${esc(p.label)} (shown with it) failed to build: `
      + `${esc(state.parts[p.key]?.error ?? '')}. Downloads and kit are off.</td></tr>`).join('');
  for (const tr of tbody.querySelectorAll<HTMLTableRowElement>('tr[data-key]')) {
    for (const f of ['stl', 'step'] as const) tr.querySelector<HTMLButtonElement>(`[data-f=${f}]`)!.addEventListener('click', () => download(tr.dataset.key!, f));
  }
  const m = Object.values(state.mating);
  const failed = m.flatMap((r) => r.failed), error = m.find((r) => r.error)?.error;
  // only a failure or an error is said (a pass: the downloads come on and the drawing is inked)
  const matingHTML = error ? `<span class="status bad">Fit check failed to run: ${esc(error)}. Downloads and kit are off.</span>`
    : failed.length ? `<span class="status bad">✗ Fit check failed: ${esc(plainWords(failed.join('; ')))}. Downloads and kit are off.</span>` : '';
  $('mating').innerHTML = matingHTML;
  $('mating').hidden = !matingHTML;
  renderKitButton();
  drawLoader();
}
/** The kit button: on exactly when kitOff() says so, its reason on it. */
function renderKitButton() {
  const why = kitOff(), b = $<HTMLButtonElement>('kitGo');
  b.disabled = !!why;
  b.title = why;
  $('kitWhy').textContent = why ? `${stop(why[0].toUpperCase() + why.slice(1))}` : '';
}

function setStatus(text: string, bad = false) {
  if (state.incomplete && text !== INCOMPLETE) return;                     // the "didn't load" state keeps its one line
  const el = $('status');
  el.textContent = text;
  el.classList.toggle('bad', bad);
}

// ------------------------------------------------------------------------------------------------ the loader
// The "title block" design,
// on the plumbing below it (state.loading, driven by the worker's step, part, mating and done messages). Within a frame
// of any change the parts on screen stop being current (showChange). The timing rule (LOADER), so that quick changes
// never make it flash: a result that comes within `veil` ms (the cache: one frame) shows nothing at all; `veil` ms after
// the first change of a run (later changes never push it back: a dragged slider sends an input every frame) a hatched
// veil over the drawing, the parts before turned faint, and a small pill at the top left; from `card` ms after the last
// change the card in
// the middle with the real steps, the one in hand moving; once done, the card goes at once and a veil without a card
// lingers `release` ms, so that a run of quick changes (the slider dragged) keeps one steady veil. The first visit (the
// tool still loading) shows the card at once. drawLoader() and gen.css's block are the whole look.
// restartVeil: the page check's negative only (the old bug: every change restarted the veil's timer, so a drag
// at 60 Hz showed nothing and the parts before looked current for as long as it went on)
const LOADER = { veil: 40, card: 380, release: 90, restartVeil: false };
const overlay = $('overlay');
let veilOpen = false, cardOpen = false, veilTimer = 0, cardTimer = 0, releaseTimer = 0;
const whatOf = () => product().label;
const metaOf = () => (product().rod === 'slider' ? `Dowel Ø${fmt(sel.rod)}` : `Preview Ø${fmt(sel.rod)}`);
function drawLoader() {
  const l = state.loading, m = state.loaderMessage;
  const phase = l ? (!state.ready ? 'tool' : l.checking ? 'checking' : 'building') : m || 'done';
  viewer.dataset.phase = phase;
  viewer.classList.toggle('is-loading', !!l);
  viewer.classList.toggle('is-refused', !l && !!m);
  viewer.classList.toggle('has-veil', !m && veilOpen);
  viewer.classList.toggle('has-card', !!l && cardOpen);
  for (const tr of document.querySelectorAll<HTMLTableRowElement>('#parts tr[data-key]')) {
    tr.classList.toggle('is-active-row', !!l && state.ready && !l.checking && tr.dataset.key === l.active);
  }
  if (m) {
    $('loaderName').textContent = 'Not built';
    $('loaderMeta').textContent = '';
    $('loaderBadge').textContent = m === 'refused' ? 'Refused' : 'Stopped';
    $('loaderRefusal').textContent = m === 'refused' ? 'See reason below.' : m === 'none' ? 'No parts built. See table below.' : (state.incomplete ? INCOMPLETE : 'Builder stopped. Reload the page.');
    $('loaderFoot').textContent = 'Downloads are off.';
    return;
  }
  if (!l) return;                                                         // a veil lingering: it keeps its last words
  const n = l.keys.length, made = l.ok.length + l.failed.length;
  const label = (k: string) => (building.parts.find((p) => p.key === k) ?? current.parts.find((p) => p.key === k))?.label ?? k;
  const row = (cls: string, text: string, tag = '') => `<li class="${cls}"><span class="d2b-glyph">${cls === 'is-active'
    ? '<span class="d2b-work-box"></span>' : cls === 'is-done' ? '✓' : cls === 'is-failed' ? '✗' : '·'}</span><span>${esc(text)}</span><span class="d2b-tag">${esc(tag)}</span></li>`;
  const rows = [
    ...(l.tool ? [row(state.ready ? 'is-done' : 'is-active', 'Loading builder', state.ready ? 'done' : 'once')] : []),
    ...(l.stopping ? [row('is-active', 'Stopping previous build', 'working')] : []),
    ...l.keys.map((k, i) => (l.ok.includes(k) ? row('is-done', label(k), 'done') : l.failed.includes(k) ? row('is-failed', label(k), 'failed')
      : state.ready && !l.stopping && !l.checking && k === l.active ? row('is-active', label(k), `working · ${i + 1}/${n}`) : row('', label(k)))),
    row(l.checking ? 'is-active' : l.checked ? 'is-done' : '', 'Checking fit', l.checking ? 'working' : l.checked ? 'done' : ''),
  ];
  $('loaderName').textContent = l.what;
  $('loaderMeta').textContent = metaOf();
  $('loaderBadge').textContent = !state.ready ? 'Loading' : l.stopping ? 'Stopping' : l.checking ? 'Checking' : `Building ${Math.min(n, made + 1)}/${n}`;
  $('loaderSteps').innerHTML = rows.join('');
  $('loaderQuickText').innerHTML = !state.ready ? 'Loading builder' : l.checking ? 'Checking fit'
    : `Updating<span class="d2b-quick-sub"> · ${esc(l.what)}, ${esc(metaOf())}</span>`;
}
function openVeil() { veilTimer = 0; veilOpen = true; dimStale(); drawLoader(); }
function stopTimers(release = false) {
  clearTimeout(veilTimer); clearTimeout(cardTimer); veilTimer = cardTimer = 0;
  if (release) { clearTimeout(releaseTimer); releaseTimer = 0; }
}
/** The settings changed: show that their parts are being made, under the timing rule (before the build is even sent). */
function showLoading() {
  if (state.fatal) { renderTable(); return; }                             // "Builder stopped" stays: nothing is updating
  const fresh = showChange(current);
  viewer.classList.remove('is-unchecked');
  clearTimeout(releaseTimer);
  if (current.refusal) {
    stopTimers(); veilOpen = cardOpen = false;
    state.loading = null; state.loaderMessage = 'refused'; renderTable(); return;
  }
  state.loaderMessage = '';
  if (!current.sets.length) { state.loading = null; doneLoading(); return; }
  // the tool's step stays until the first build is done
  const tool = !state.ready || (!!state.loading?.tool && state.doneId === 0);
  const keys = current.parts.map((p) => p.key);
  state.loading = { what: whatOf(), tool, keys, ok: [], failed: [], active: keys[0], label: current.parts[0]?.label ?? '',
    checking: false, checked: false, stopping: inFlight !== null, since: performance.now() };
  if (!state.ready || cardOpen) { cardOpen = true; openVeil(); }             // the tool takes seconds; an open card stays
  else {
    if (fresh) dimStale();                                                  // (nothing left to dim: another product)
    // the veil's timer runs from the first change since the last result: a change while it runs leaves it be
    if (!veilOpen && (!veilTimer || LOADER.restartVeil)) { clearTimeout(veilTimer); veilTimer = window.setTimeout(openVeil, LOADER.veil); }
    clearTimeout(cardTimer);
    cardTimer = window.setTimeout(() => { if (state.loading) { cardOpen = true; drawLoader(); } }, LOADER.card);
  }
  renderTable();                                                          // the rows of the new plan, then the loader
}
/** The build shown is done: the card goes at once, a veil without a card after LOADER.release ms (unless another change
 *  comes first); the drawing is inked only when every part built and every check passed. */
function doneLoading(inked = true) {
  stopTimers();
  state.loading = null;
  state.loaderMessage = '';
  const quick = veilOpen && !cardOpen;
  cardOpen = false;
  if (quick) { clearTimeout(releaseTimer); releaseTimer = window.setTimeout(() => { veilOpen = false; drawLoader(); }, LOADER.release); }
  else veilOpen = false;
  viewer.classList.toggle('is-unchecked', !inked);
  drawLoader();
}
function overlayMessage(kind: 'refused' | 'none' | 'fatal') {
  stopTimers(true);
  veilOpen = cardOpen = false;
  state.loading = null;
  state.loaderMessage = kind;
  drawLoader();
}

// ------------------------------------------------------------------------------------------------ worker
// The worker is started by the page's head (index.html), before this script loads, so the tool loads while the page
// does; what it said meanwhile is replayed here.
const boot = (window as unknown as { __builder?: { w: Worker; early: Event[] } }).__builder;
const worker = boot?.w ?? new Worker(new URL('worker.js', import.meta.url), { type: 'module' });
const send = (m: ToWorker) => worker.postMessage(m);
const files = new Map<number, { resolve: (b: Blob) => void; reject: (e: Error) => void; progress?: (t: string) => void }>();
let fileSeq = 0;

// ------------------------------------------------------------------------------------------------ building ahead
// Building ahead (README "The generator page"): once a build is done and the page has been idle for AHEAD_IDLE_MS, the worker builds the hook
// clamp at the dowel and fits on screen, so that the first pick of a hook or a holder is faster. It never gets in the
// way: any input on the page (a field typed in, a slider, a box, a list, the kit's fields: holdAhead, from the input
// listener on <main>), a pick, a download or the kit cancels the wait, and stops work already begun after the part in
// hand (typing into the kit's fields once let it run on); the page's first sign does not wait
// for the worker at all. It shows nothing (no loader, no part, no download turned on): its parts are used only through
// the worker's cache. It does not run while the page is hidden or the browser asks to save data. Stopped, it may run
// again after a later build (the parts it finished stay in the cache).
const AHEAD_IDLE_MS = 1500;
/** stopOnInput: false is the page check's negative only (the old behaviour). */
const AHEAD_RULE = { stopOnInput: true };
let aheadTimer = 0, aheadSeq = 0;
const aheadAsked = new Set<string>();
const idleSoon = (f: () => void) => {
  const w = window as unknown as { requestIdleCallback?: (f: () => void, o: { timeout: number }) => void };
  if (w.requestIdleCallback) w.requestIdleCallback(f, { timeout: 1000 }); else setTimeout(f, 0);
};
function aheadOff(): string {
  const nav = navigator as unknown as { connection?: { saveData?: boolean } };
  if (document.visibilityState !== 'visible') return 'the page is hidden';
  if (nav.connection?.saveData || matchMedia('(prefers-reduced-data: reduce)').matches) return 'the browser asks to save data';
  if (!state.ready || busy() || edits.size || state.kit.status === 'building' || current.refusal) return 'the page is busy';
  return '';
}
function scheduleAhead() {
  clearTimeout(aheadTimer);
  aheadTimer = window.setTimeout(() => idleSoon(startAhead), AHEAD_IDLE_MS);
}
function holdAhead() {
  clearTimeout(aheadTimer);
  if (state.ahead.status === 'waiting') state.ahead.status = 'off';
  if (state.ahead.status === 'running' && AHEAD_RULE.stopOnInput) { state.ahead.status = 'stopping'; send({ type: 'stop-ahead' }); }
}
function startAhead() {
  const set: BuildSet = { family: 'hook-clamp', rod: sel.rod, fits: sel.fits, options: {}, codes: ['clamp-rear', 'clamp-front', 'cover'], role: 'context' };
  const key = JSON.stringify([set.rod, set.fits]);
  if (aheadAsked.has(key) || current.sets.some((x) => x.family === 'hook-clamp')) return;   // built ahead, or by this pick
  const why = aheadOff();
  if (why) { Object.assign(state.ahead, { status: 'skipped', why, key }); return; }
  aheadAsked.add(key);
  Object.assign(state.ahead, { status: 'running', why: '', key, built: 0, hits: 0, ms: 0 });
  send({ type: 'ahead', id: ++aheadSeq, sets: [set] });
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') return;
  clearTimeout(aheadTimer);
  if (state.ahead.status === 'running') { state.ahead.status = 'stopping'; send({ type: 'stop-ahead' }); }
});

function requestBuild(inject?: Inject) {
  holdAhead();
  pending = { plan: current, inject, key: selKey() };
  showLoading();
  if (inFlight !== null) send({ type: 'cancel', id: inFlight });       // the worker stops it after the part in hand
  pump();
}

function pump() {
  if (state.fatal) { pending = null; renderTable(); return; }             // a stopped builder builds nothing: its card stays
  if (!state.ready || inFlight !== null || !pending) { renderTable(); return; }
  const { plan: p, inject, key } = pending;
  pending = null;
  state.parts = {}; state.mating = {};
  if (p.refusal || !p.sets.length) {
    clearScene(); placeContext(p); shownProduct = '';
    setStatus('', false);                                                 // the refusal says why, under the drawing
    if (p.refusal) overlayMessage('refused'); else doneLoading();
    state.doneId = ++state.buildId;
    builtKey = key;
    renderTable(); requestRender();
    return;
  }
  inFlight = ++state.buildId;
  buildingKey = key;
  for (const part of p.parts) state.parts[part.key] = { status: 'building', role: part.role };
  building = p;
  setStatus('');
  if (state.loading) Object.assign(state.loading, { stopping: false, keys: p.parts.map((x) => x.key), ok: [], failed: [], checking: false, checked: false });
  renderTable(); requestRender();
  send({ type: 'build', id: inFlight, sets: p.sets, inject });
}
let building: Plan = current;
/** The build in flight is not of the settings shown (they changed since it was sent): nothing of it is drawn. */
const superseded = () => pending !== null || buildingKey !== selKey();

function fatal(text: string, incomplete = false) {
  if (state.fatal) return;                                                // the first stop is the page's last state
  state.fatal = text;
  state.incomplete = incomplete;
  setStatus(incomplete ? INCOMPLETE : `Builder stopped: ${text}. Reload the page.`, true);
  overlayMessage('fatal');
  // every download and the kit off at once, with the reason, from any state (after a success they once
  // stayed on); a file or kit being made never comes, so it ends with that reason
  for (const [id, f] of [...files]) { files.delete(id); f.reject(new Error(incomplete ? OFF.incomplete : OFF.stopped)); }
  renderTable();
}

/** A file of this revision failed to load before the page was whole: the one "didn't load completely" state. */
function incomplete() { fatal('the page did not load completely', true); }
// an error with no message: the worker's script did not load (before the page is whole: a file of the revision), or
// the worker died (after: the builder stopped)
const onError = (e: ErrorEvent) => (e.message ? fatal(plainWords(e.message)) : revision.whole ? fatal('the builder stopped') : incomplete());
// an element of the page that fails to load before the page is whole (a stylesheet, a font, a script, a drawing)
const notLoaded = (e: Event) => {
  if (e.target instanceof HTMLImageElement || e.target instanceof HTMLLinkElement || e.target instanceof HTMLScriptElement) incomplete();
};
document.addEventListener('error', notLoaded, true);
establishWhole().then(() => {
  if (state.fatal) return;
  revision.whole = true;                                        // whole: nothing more is asked of the revision
  head.wholeAt = performance.now(); head.whole = true;          // the moment, for the check (sitecheck.mjs whole counts from it)
  document.removeEventListener('error', notLoaded, true);
  renderKitPicture();                                           // the drawings from memory from now on
  renderTable();
}, () => incomplete());
// Every text the worker sends is said in the page's words here (texts.ts plainWords, kitProgressText): an error, a
// check's name, a kit's progress (data, never text), whatever it says and however briefly it is on screen.
const onMessage = (e: MessageEvent<FromWorker>) => {
  // after a stop nothing changes the page but a reload: every late message (a held 'done', a part, a file) is dropped
  // (a cached 'done' delivered after the stop once cleared the stop card and the status)
  if (state.fatal) return;
  const m = e.data;
  if (m.type === 'ready') {
    state.ready = true; state.wasmMs = m.wasmMs;
    workerUp();
    drawLoader();
    pump();
  } else if (m.type === 'fatal') {
    fatal(plainWords(m.error), !!m.incomplete);
  } else if (m.type === 'step') {
    if (m.id !== inFlight || superseded() || !state.loading) return;
    if (m.kind === 'part') Object.assign(state.loading, { active: m.key, checking: false, label: building.parts.find((p) => p.key === m.key)?.label ?? '' });
    else state.loading.checking = true;
    drawLoader();
  } else if (m.type === 'part') {
    if (m.id !== inFlight || superseded()) return;
    const part = building.parts.find((p) => p.key === m.key)!;
    if (m.ok) {
      state.parts[m.key] = { status: 'ok', buildMs: m.buildMs, volume: m.volume, solids: m.solids, role: part.role, cached: m.cached };
      const first = !groups.size;
      setMesh(part, m.mesh);
      if (first) resetView();
      state.loading?.ok.push(m.key);
    } else {
      state.parts[m.key] = { status: 'error', buildMs: m.buildMs, error: plainWords(m.error), role: part.role };
      removePart(m.key);                                                    // its old shape is not what was asked
      state.loading?.failed.push(m.key);
    }
    renderTable(); requestRender();
  } else if (m.type === 'mating') {
    if (m.id !== inFlight || superseded()) return;
    state.mating[m.family] = { ok: !m.error && m.checks.every((c) => c.ok), failed: m.checks.filter((c) => !c.ok).map((c) => plainWords(c.name)),
      count: m.checks.length, ...(m.error ? { error: plainWords(m.error) } : {}) };
    if (state.loading) {
      state.loading.checking = false;
      state.loading.checked = building.sets.filter((x) => x.role === 'main').every((x) => state.mating[x.family]);
    }
    renderTable();
  } else if (m.type === 'done') {
    if (m.id !== inFlight) return;
    inFlight = null;
    if (m.cancelled) { pump(); return; }                                   // a newer build is waiting: nothing was finished
    const old = superseded();
    builtKey = buildingKey;
    Object.assign(state, { doneId: m.id, buildMs: m.buildMs, totalMs: m.totalMs });
    if (old) { pump(); renderTable(); return; }                           // not of the settings shown: the next build is

    for (const key of [...staleKeys]) removePart(key);                     // what this build did not make again
    const all = building.parts.length, ok = building.parts.filter((p) => state.parts[p.key]?.status === 'ok').length;
    const failing = Object.values(state.mating).filter((r) => !r.ok);
    setStatus(ok !== all ? `${ok} of ${all} parts built; see errors below.` : '', ok !== all);   // a failing check: the line under the table
    if (!pending) { if (ok) doneLoading(ok === all && !failing.length); else overlayMessage('none'); }
    if (!pending && ok === all) scheduleAhead();
    resetView();
    pump();
    renderTable(); requestRender();
  } else if (m.type === 'ahead') {
    if (m.id === aheadSeq) {
      Object.assign(state.ahead, { status: m.stopped ? 'stopped' : 'done', built: m.built, hits: m.hits, ms: m.ms });
      if (m.stopped) aheadAsked.delete(state.ahead.key);                    // a later idle time may finish it
    }
  } else if (m.type === 'file') {
    const f = files.get(m.reqId);
    files.delete(m.reqId);
    if (m.ok) f?.resolve(m.blob); else f?.reject(new Error(plainWords(m.error)));
  } else if (m.type === 'progress') {
    files.get(m.reqId)?.progress?.(kitProgressText(m.progress));
  }
};
worker.onerror = onError;
worker.onmessage = onMessage;
for (const e of boot?.early ?? []) {
  if (e.type === 'error') onError(e as ErrorEvent); else onMessage(e as MessageEvent<FromWorker>);
}

async function request(m: ToWorker & { reqId: number }, progress?: (t: string) => void): Promise<Blob> {
  holdAhead();
  send(m);
  return new Promise<Blob>((resolve, reject) => files.set(m.reqId, { resolve, reject, progress }));
}
/** An export of a part nothing blocks (the buttons and the test hook alike), with the snapshot it was asked at; it is
 *  handed over only if nothing blocks it when it arrives either and the settings are still that snapshot's. */
async function requestExport(key: string, format: 'stl' | 'step'): Promise<{ blob: Blob; snap: Snapshot }> {
  const why = blocked(key);
  if (why) throw new Error(`no download: ${why}`);
  const snap = snapshot();
  const blob = await request({ type: 'export', reqId: ++fileSeq, buildId: state.doneId, key, format });
  const after = handover(snap, () => blocked(key));                       // (the reply: told at once; the handover judges again)
  if (after) throw new Error(`no download: ${after}`);
  return { blob, snap };
}

function save(blob: Blob, name: string) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

async function download(key: string, format: 'stl' | 'step') {
  try {
    const code = key.split('/')[1];
    const { blob, snap } = await requestExport(key, format);
    // the name of what it was made of: the snapshot's rod, and its holder dimensions when they are not the defaults
    const name = `${holderFileStem(code, snap.sel.u, snap.sel.ring, snap.sel.fits.ringItemDiameter)}-dowel${fmt(snap.sel.rod)}.${format}`;
    const why = handover(snap, () => blocked(key));                       // the handover: after the last await
    if (why) throw new Error(`no download: ${why}`);
    save(blob, name);
    state.results.push({ what: `${key} ${format}`, name });
  } catch (err) {
    state.results.push({ what: `${key} ${format}`, why: (err as Error).message });
    const label = current.parts.find((p) => p.key === key)?.label ?? key;
    setStatus(`${label} ${format.toUpperCase()} not saved: ${stop((err as Error).message.replace(/^no download: /, ''))}`, true);
  }
}

// ------------------------------------------------------------------------------------------------ kit
function renderKit() {
  rendering++;
  try { renderKitFields(); } finally { rendering--; }
}
function renderKitFields() {
  $<HTMLSelectElement>('kitMount').value = kitSel.mount;
  $<HTMLInputElement>('kitN').value = String(kitSel.n);
  $<HTMLInputElement>('kitPerRod').value = String(kitSel.perRod);
  $<HTMLInputElement>('kitPitch').value = String(kitSel.pitch);
  $<HTMLInputElement>('kitLen').value = String(kitSel.maxLen);
  $<HTMLInputElement>('kitCovers').checked = kitSel.covers;
  $<HTMLInputElement>('kitCaps').checked = kitSel.caps;
  railOnly();
  $('kitItems').innerHTML = KIT_ITEMS.map((it) => {
    const s = kitSel.items.find((i) => i.id === it.id)!;
    return `<div class="kitrow"><span>${esc(it.label)}</span><input type="number" min="0" max="50" step="1" data-id="${it.id}" data-f="qty" value="${s.qty}">`
      + (it.reach ? `<input type="number" min="35" max="55" step="1" data-id="${it.id}" data-f="reach" value="${s.reach}">` : '<span></span>') + '</div>'
      + (it.id === 'u-holder' ? `<details><summary>U holder size</summary>${uFields('kit-u', kitSel.u)}</details>`
        : it.id === 'ring-holder' ? `<details><summary>Ring holder size</summary>${field('kit-itemDiameter', 'Item Ø, mm', sel.fits.ringItemDiameter,
          RING_RANGES.itemDiameter.min, RING_RANGES.itemDiameter.max, .1, `${span(RING_RANGES.itemDiameter.min, RING_RANGES.itemDiameter.max, '')} (shared with Ring holder above); ${REASONS.ringUntested}`)}${ringFields('kit-ring', kitSel.ring)}</details>` : '');
  }).join('');
  for (const i of $('kitItems').querySelectorAll<HTMLInputElement>('input[data-id]')) {
    i.addEventListener('change', () => {
      const s = kitSel.items.find((x) => x.id === i.dataset.id)!;
      (s as unknown as Record<string, number>)[i.dataset.f!] = i.value.trim() === '' ? NaN : Number(i.value);   // blank: refused
      renderKitPlan();
    });
  }
  const kitBind = (id: string, set: (v: number) => void) => {
    const input = $<HTMLInputElement>(id);
    input.addEventListener('change', () => { set(input.value.trim() === '' ? NaN : Number(input.value)); renderKit(); });
  };
  for (const key of Object.keys(U_RANGES) as (keyof UDimensions)[]) kitBind(`kit-u-${key}`, (v) => (kitSel.u[key] = v));
  $<HTMLInputElement>('kit-itemDiameter').addEventListener('change', (event) => {
    const v = (event.target as HTMLInputElement).value; setItemDiameter(v.trim() === '' ? NaN : Number(v));
    renderAll(); requestBuild();
  });
  kitBind('kit-ring-reach', (v) => (kitSel.ring.reach = v)); kitBind('kit-ring-height', (v) => (kitSel.ring.height = v));
  renderKitPlan();
}
/** The printer bed is the rail's only (hidden for the wall clamp); the pitch is both mounts', and for wall clamps it
 *  says that it sets only the picture. */
function railOnly() {
  ($('kitLen').closest('.field') as HTMLElement).hidden = kitSel.mount !== 'rail';
  $('kitPitchNote').hidden = kitSel.mount === 'rail';
  $('kitPerRodLabel').textContent = kitSel.mount === 'rail' ? 'Rows of rail' : 'Wall clamps per dowel';
  $('kitPerRodNote').textContent = PER_ROD.rule;
}
function renderKitPlan() {
  const k = kitPlan(kitSelection());
  $('kitRefusal').hidden = !k.refusal;
  $('kitRefusal').textContent = k.refusal;
  renderKitPicture();
  renderKitButton();
  return k;
}
/** The kit's settings as the fields show them now, typed text not yet committed included (the
 *  picture once showed five dowels while "2" was typed). Only the picture reads this; what the kit delivers still waits for
 *  the fields to commit (kitSelection, the snapshot rule). */
function shownKit(): KitSelection {
  const k = kitSelection();
  for (const [id, text] of edits) {
    const v = text.trim() === '' ? NaN : Number(text);
    const f = k.fits as unknown as Record<string, number>;
    if (id === 'dnum') k.rod = v;
    else if (id.startsWith('fit-')) f[id.slice(4)] = v;
    else if (id === 'itemDiameter' || id === 'kit-itemDiameter') {
      const old = k.fits.ringItemDiameter;
      Object.assign(k.fits, movedItem(k.fits, v));
      k.ring = { ...ringsFor(old, v, sel.ring, k.ring).kit };              // as the commit will set them
    } else if (id === 'ringFit') {
      const was = ringFit(k.fits);
      Object.assign(k.fits, { ringBore: k.fits.ringBore + 2 * (v - was), ringMouth: k.fits.ringMouth + 2 * (v - was) });
    } else if (id === 'kitN') k.n = v;
    else if (id === 'kitPerRod') k.perRod = v;
    else if (id === 'kitPitch') k.pitch = v;
    else if (id === 'kitLen') k.maxLen = v;
    else if (id.startsWith('kit-u-')) (k.u as unknown as Record<string, number>)[id.slice(6)] = v;
    else if (id === 'kit-ring-reach') k.ring.reach = v;
    else if (id === 'kit-ring-height') k.ring.height = v;
    else {
      const [item, what] = id.split('.'), it = k.items.find((i) => i.id === item);
      if (it && (what === 'qty' || what === 'reach')) it[what] = v;
    }
  }
  return k;
}
/** The kit's picture (kitpic.ts): the wall these kit settings make and what's in the zip, from the settings as the
 *  fields show them, at once, on every input event. It promises nothing about a download (the kit's gates do that);
 *  with a refused value, or one not yet valid, it draws nothing and says why. */
function renderKitPicture() {
  const ks = shownKit(), k = kitPlan(ks);
  const off = (why: string) => `<p class="kv-off">Not drawn: ${esc(why)}</p>`;
  const pitchOff = ks.mount === 'band' ? pictureSpacingRefusal(ks.pitch) : '';
  const wall = k.refusal || pitchOff ? null : wallPicture(ks);
  $('kitWall').innerHTML = k.refusal ? off(k.refusal) : pitchOff ? off(pitchOff) : !wall ? off('nothing to draw.')
    : `<p class="kv-lead">${esc(wall.lead)}</p>${wallHTML(wall)}${wall.notes.map((n) => `<p class="fine">${esc(n)}</p>`).join('')}`;
  $('kitContents').innerHTML = k.refusal ? off(k.refusal) : contentsHTML(kitContents(ks, k));
  // every warning of every part the kit will contain, before the download, following the kit's settings as the picture
  // does (a looser Ø23 ring's warning was once only in the zip's text file)
  const warn = k.refusal ? [] : k.warnings;
  $('kitWarnBox').hidden = !warn.length;
  $('kitWarnings').innerHTML = warn.map((w) => `<li>${esc(w)}</li>`).join('');
}
for (const [id, key] of [['kitN', 'n'], ['kitPerRod', 'perRod'], ['kitPitch', 'pitch'], ['kitLen', 'maxLen']] as const) {
  $<HTMLInputElement>(id).addEventListener('change', (e) => {
    const v = (e.target as HTMLInputElement).value;
    (kitSel as unknown as Record<string, number>)[key] = v.trim() === '' ? NaN : Number(v);       // blank: refused
    renderKitPlan();
  });
}
$<HTMLSelectElement>('kitMount').addEventListener('change', (e) => { kitSel.mount = (e.target as HTMLSelectElement).value as KitSelection['mount']; railOnly(); renderKitPlan(); });
$<HTMLInputElement>('kitCovers').addEventListener('change', (e) => { kitSel.covers = (e.target as HTMLInputElement).checked; renderKitPlan(); });
$<HTMLInputElement>('kitCaps').addEventListener('change', (e) => { kitSel.caps = (e.target as HTMLInputElement).checked; renderKitPlan(); });

/** A kit of the snapshot of the settings now (the kit's, with the page's rod and fits), or null with the reason shown:
 *  off now, failed, or (when it arrives) a field being edited, the settings changed since, or the kit off. */
async function buildKit(): Promise<{ blob: Blob; snap: Snapshot } | null> {
  renderKitPlan();
  const refused = kitOff();
  if (refused) { state.kit = { status: 'refused', files: [], error: refused }; $('kitStatus').textContent = `Kit unavailable: ${stop(refused)}`; return null; }
  const snap = snapshot(true), selection = snap.kit!, k = kitPlan(selection);
  state.kit = { status: 'building', files: [...k.lines.map((l) => l.file), ...Object.keys(k.text)], error: '', selection };
  renderKitButton();
  try {
    // the settings only: the worker plans, builds and checks the kit itself
    const blob = await request({ type: 'kit', reqId: ++fileSeq, selection }, (t) => { $('kitStatus').textContent = t; });
    const after = handover(snap, kitGate);                                  // (the reply: told at once; the handover judges again)
    if (after) {
      state.kit = { ...state.kit, status: 'refused', error: after };
      $('kitStatus').textContent = `Kit not saved: ${stop(after)}`;
      return null;
    }
    $('kitStatus').textContent = `Kit ready: ${k.lines.length} STLs + parts list (${(blob.size / 1e6).toFixed(1)} MB).`;
    state.kit.status = 'ok';
    return { blob, snap };
  } catch (err) {
    state.kit = { ...state.kit, status: 'error', error: (err as Error).message };
    const text = (err as Error).message;
    $('kitStatus').textContent = /^Kit /.test(text) ? text : `Kit failed: ${text}`;
    return null;
  } finally {
    renderKitPlan();                                                        // on again only if nothing is refused
  }
}
const kitName = (k: KitSelection) => `dowel-wall-kit-${k.mount}-${k.n}-dowels-d${fmt(k.rod)}.zip`;
/** A kit made, refused at its handover: said where the kit says its state, the button with its reason. */
function kitNotSaved(why: string) {
  state.kit = { ...state.kit, status: 'refused', error: why };
  $('kitStatus').textContent = `Kit not saved: ${stop(why.replace(/^no kit: /, ''))}`;
  renderKitButton();
}
$('kitGo').addEventListener('click', async () => {
  const r = await buildKit();
  const why = r ? handover(r.snap, kitGate) : '';                           // the handover: after the last await
  if (why) kitNotSaved(why);
  if (r && !why) save(r.blob, kitName(r.snap.kit!));                        // the name of what it was made of
  state.results.push(r && !why ? { what: 'kit', name: kitName(r.snap.kit!) } : { what: 'kit', why: why || state.kit.error });
});


// Typing in a field of the page's settings (the tool's and the kit's) turns every download and the kit off at once, until
// that field commits: its change event (capture: before its own handler commits the value and rebuilds), or leaving it,
// which commits what it shows. Sliders, lists and boxes commit in the event that changes them.
const settings = document.getElementById('main')!;
const typed = (t: EventTarget | null): t is HTMLInputElement => t instanceof HTMLInputElement && (t.type === 'number' || t.type === 'text');
const fieldId = (el: HTMLInputElement) => el.id || `${el.dataset.id}.${el.dataset.f}`;
settings.addEventListener('input', (e) => { holdAhead(); if (typed(e.target)) { edits.set(fieldId(e.target), e.target.value); renderTable(); renderKitPicture(); } }, true);
settings.addEventListener('change', (e) => { if (typed(e.target)) edits.delete(fieldId(e.target)); }, true);
settings.addEventListener('focusout', (e) => {
  if (typed(e.target) && edits.has(fieldId(e.target)) && !rendering && e.target.isConnected) e.target.dispatchEvent(new Event('change', { bubbles: true }));
}, true);

// ------------------------------------------------------------------------------------------------ test hook
const base64 = (b: Uint8Array) => {
  let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return btoa(s);
};
(window as unknown as { __gen: unknown }).__gen = {
  state: () => JSON.parse(JSON.stringify({ ...state, whole: revision.whole, busy: busy(), refusal: current.refusal, warnings: current.warnings,
    hardware: current.hardware, notes: current.notes, pieces: current.pieces, stress: current.stress,
    plan: current.parts.map((p) => ({ key: p.key, role: p.role })), selection: sel })),
  /** Change the selection (any field, past the controls' ranges too) and rebuild. */
  select: (s: Partial<Selection> & { fits?: Partial<Fits>; rail?: Partial<Selection['rail']>; hook?: Partial<Selection['hook']>; u?: Partial<Selection['u']>; ring?: Partial<Selection['ring']> }, inject?: Inject) => {
    const oldD = sel.fits.ringItemDiameter;
    Object.assign(sel, { ...s, fits: { ...sel.fits, ...s.fits }, rail: { ...sel.rail, ...s.rail }, hook: { ...sel.hook, ...s.hook }, u: { ...sel.u, ...s.u }, ring: { ...sel.ring, ...s.ring } });
    // a diameter set here moves the ring's height and reach as the field does, unless they are given (then as given)
    if (s.fits?.ringItemDiameter !== undefined && !s.ring) syncRing(oldD, sel.fits.ringItemDiameter);
    renderAll(); requestBuild(inject);
  },
  /** A part's file as the buttons give it (the same gates and snapshot), base64; rejects with the reason. The hook reads
   *  the bytes itself, then the handover gate is its last step: nothing asynchronous between the gate and the return, so
   *  the bytes are handed over in the tick the gate passes (README "The generator page"). */
  exportFile: async (key: string, format: 'stl' | 'step') => {
    const r = await requestExport(key, format);
    const text = base64(new Uint8Array(await r.blob.arrayBuffer()));      // the final read: the last await
    const why = handover(r.snap, () => blocked(key));                       // the gate, then the return, in one tick
    if (why) throw new Error(`no download: ${why}`);
    return text;
  },
  /** Build the kit of this selection as the button does; resolves to the zip (base64) or null (the reason in kitStatus). */
  kit: async (k: Partial<KitSelection>) => {
    Object.assign(kitSel, k); renderKit();
    const r = await buildKit();
    if (!r) return null;
    const text = base64(new Uint8Array(await r.blob.arrayBuffer()));      // the final read: the last await
    const why = handover(r.snap, kitGate);                                  // the gate, then the return, in one tick
    if (why) { kitNotSaved(why); return null; }
    return text;
  },
  /** The worker's own kit guard, past the page's: kit settings only (the worker plans, builds and checks the kit itself:
   *  nothing here can hand it lines, sets or options, or switch a check off). Resolves to the zip's size (never its
   *  bytes), or rejects; as every result, only while no field is edited and the settings are still the ones sent. */
  kitDirect: async (k: Partial<KitSelection>) => {
    const snap = snapshot(true);
    const blob = await request({ type: 'kit', reqId: ++fileSeq, selection: { ...snap.kit!, ...k } });
    const after = handover(snap);                                           // (past the page's kit gate, on purpose)
    if (after) throw new Error(`no kit: ${after}`);
    return blob.size;
  },
  /** Why the kit is off ('' when it is on). */
  kitOff: () => kitOff(),
  /** The building ahead rule (the page check's negative turns its stop on input off). */
  aheadRule: (r?: Partial<typeof AHEAD_RULE>) => Object.assign(AHEAD_RULE, r ?? {}),
  /** The loader's timing rule (the page check's negative sets every delay to 0 and must see the card flash). */
  loaderTiming: (t?: Partial<typeof LOADER>) => Object.assign(LOADER, t ?? {}),
  /** Whether the loader's veil and card are open now. */
  loader: () => ({ veil: veilOpen, card: cardOpen, phase: viewer.dataset.phase }),
  /** Why each main part can't be downloaded ('' when it can). */
  blocked: () => Object.fromEntries(current.parts.filter((p) => p.role === 'main').map((p) => [p.key, blocked(p.key)])),
  frame: () => new Promise((r) => requestAnimationFrame(() => { requestRender(); requestAnimationFrame(() => r(state.frames)); })),
  /** The camera (the page-scroll checks: a plain wheel must not move it). */
  view: () => ({ camera: camera.position.toArray(), target: controls.target.toArray(), touchAction: renderer.domElement.style.touchAction,
    parts: [...groups.keys()].map((key) => {
      let ink = false;                                                    // drawn in full ink, as a current part (not faint, not a ghost)
      groups.get(key)!.traverse((o) => { if (o instanceof THREE.Mesh && o.material === PART_FILL) ink = true; });
      return { key, stale: staleKeys.has(key), ink };
    }) }),
};

renderAll();
// ?idle (the smoke test): load the tool, build nothing until a selection comes
if (!new URLSearchParams(location.search).has('idle')) requestBuild(); else doneLoading();

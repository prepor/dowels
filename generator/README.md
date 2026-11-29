# Dowel generator (replicad)

Most of the system's printable parts as parametric [replicad](https://replicad.xyz) code (OpenCascade, in Node and in
the browser), checked against the FreeCAD parts they replace: the band wall clamp, rail C, frame A, the hook clamp,
every hook and holder, the nut-pocket coupon and the historical fit coupons; the calibration coupons are the
generator's own, with no FreeCAD original. The shelf bracket (on two hook clamps), its two fork adapters and its fork
coupon are FreeCAD-only (`../scripts/shelf_bracket.py`; their STLs are in `../print/accessories/`). The generator page offers the wall clamp, the rail, the hook clamp, the hooks and the two
holders; frame A and the coupons stay in the library (section "The generator page"). Its rules:
[The rules](#the-rules). FreeCAD stays the source of truth for the full checks; this package is the generator.

- **The band wall clamp** (option B: support, front, cover, cap) and **the hook clamp** (rear and front saddles,
  cover), on the shared library and its parity and sweep harnesses. At Ø22 every part is the FreeCAD part: B-rep XOR
  0.000 mm³, every functional dimension equal. Every rod Ø18–26 passes the sweep; its mating checks are in "The rod
  diameter".
- **Rail C** (any rod count 1–10, pitch, bed length; the pieces and the key coupon), **frame A** (end and middle
  supports, end cap, cover dot, counterbore depth ring) and the **nut-pocket coupon**. At their FreeCAD defaults (Ø22;
  rail N = 5, pitch 90, 300 mm) every part is the FreeCAD part: XOR 0.000 mm³, every functional dimension equal
  (sections "Rail C", "Frame A", "Nut-pocket coupon").
- **The hooks and holders and the calibration coupons**, on the shared fit schema (a warning-only CAD qualification
  band, an acceptance range that is exactly what the calibration coupons can offer), the shared features (positive
  dovetail fits, plug webs from a 0.50 grip in every cover) and the shared harness (the U holder and the ring coupon
  built in stages, swept parity, sealed cavities, the summed print budget).
- **The generator page**, `/generator/` on dowels.prepor.dev, in the site's look (its stylesheet and fonts, graphite on
  paper, a pencil-drawn preview): pick a part, set its values within the offered ranges, see refusals with their
  reason and every warning, preview, hardware, STL / STEP and a whole-wall kit zip, with every guarantee below;
  `sh site.sh` builds and serves the whole site (section "The generator page").

## The rules

What every change keeps, in few words; the sections below say how each one is checked.

- **Parity with the FreeCAD parts.** At the default parameters every part matches its FreeCAD part: prismatic parts
  within 0.001 mm³ of XOR; parts built from sweeps or splines (the hook arms, the Ring and U holders) within 0.02 mm
  Hausdorff and 0.1 % of volume, the reason stated; every functional dimension (fits, pockets, holes, seats, plugs,
  slots, tongues) within 0.01 mm; a watertight print-pose STL; one valid solid. A FreeCAD bug found on the way is
  reported, never fixed silently in one of the two. FreeCAD stays the source of truth for the full checks.
- **Only what passes is offered.** Every dowel-dependent number follows D by an explicit rule, nothing is scaled. A
  value outside the range its checks qualify is refused with its reason, and nothing is built. Families share one
  library and never fork its geometry. Dropped parts stay dropped (the round wall clamp, the M3 clamps, rectangular
  accessories, the screw base, the peg, scoop and tile, the rail's shims).
- **Holders: the checks set the ranges.** A holder's range is what its screens pass at the range's ends and in adverse
  combinations (strain, snap, push, sag, the clamp budgets, support-free printing checked on the STL, the bed); the
  defaults stay as regressions; a limit is never moved to make a size pass. These are screens, not load ratings. The
  Ring holder's weight rests on a shoulder or head of the item: grip alone is not proven.
- **The Ring holder's rule.** One rule sets the ring's section from the item's diameter, the same in FreeCAD and here.
  At the default (Ø35.1, the default fit) the part is today's byte for byte, and from Ø35 to 40 it is today's part;
  below Ø35 its height and reach are the rule's, fixed. The printer's ring fit is one field that moves bore and mouth
  together. Nothing below Ø35 has been printed ([Generic holder dimensions](#generic-holder-dimensions)).
- **The page hands over only what is on screen.** A part leaves the page only when it built and every mating check of
  its set passed; any input turns every download and the kit off until the settings shown have built and passed; a
  result is handed over only at the settings it was asked at, with no field mid-edit; a kit runs every mating check;
  refusals and warnings are always shown with their reason ([The generator page](#the-generator-page-demo-sh-sitesh)).
- **The page's words.** What a visitor reads or downloads uses plain words: no project terms (mating, sweep, parity,
  XOR, CAD, datum, kernel, OCCT, family, specimen, coupon, option letters, Rail C, Frame A), "dowel", not "rod", and no
  maintainer's name. Each text earns its place and is true in every state it shows in. A warning or refusal is one
  sentence, what is wrong and what to do, with its numbers. Numbers and units exact, sentence case, no "!", no selling;
  and, in a line: nothing is load-rated, and fits depend on the printer.
- **The site's look.** One generator page, its logic shared, never forked; the site's stylesheet and its two fonts,
  graphite on paper, no colour, no "Fig." labels; never overriding scrolling; desktop first, phones from 360 px, the
  folded Galaxy Z Fold (344 px) not breaking; plain static files, nothing loaded from another host.

## Layout

```
generator/
  src/lib/            the shared library (every family uses it; none forks its geometry)
    rod.ts            the rod, the wall and the clamp saddle: every rod-dependent number, each with its rule
    fits.ts           the fit settings (Andrey's coupon picks as defaults), their CAD qualification band (warns) and
                      their accepted range (refuses), the warnings
    calibrationParams.ts  the calibration coupons' definitions (offsets, seeds): the one source of the accepted fits
    hardware.ts       bought parts: M4 / M3 bolts and nuts, the SPAX wall screw
    features/         reusable features. constants.ts holds their numbers with no geometry import (params modules
                      and the browser's UI thread read it without loading replicad)
      rodSeat.ts      saddle bore + crossed wood-grip ribs (fuzzy fuse + volume guard)
      nutPocketM4.ts  the captive M4 nut pocket (scripts/nut_pocket.py), grip = Fits.nutGrip; its tools built once
                      and moved to each bolt, each stage one boolean (the same solid, half the cost)
      boltHoles.ts    house-shaped M4 clearance holes and head recesses
      coverPlug.ts    ribbed friction plugs, crush = Fits.coverPlugCrush; from a 0.50 grip the attachment webs
      hookInterface.ts  receiver groove + hidden M3 lock (clamp side); tongue at Fits.dovetail (every coupon fit, a
                      positive one the plain blank) + captive M3 nut (hook side); the tongue's fit allowance
      outlines.ts     the band outline and the support-free clamp outline, both with a 45-deg print foot
      capEdge.ts      a turned cap's end-face edge (R round to 45 deg, then a 45-deg run-out): frame cuff, band cap
    shapeCache.ts     shapes a stage built and checked, for a later stage of the same sources (the band sweep's supports
                      for rail C's), keyed by a hash of every source file
    geom.ts           primitives in the FreeCAD helpers' conventions, fillet/chamfer with guards, line probes,
                      booleanMany (one OCCT boolean with many tools: FreeCAD's multiFuse / cut by a tool list)
    guards.ts         one valid solid + volume sanity, or the build fails
    mating.ts         shared mating checks, measured on the parts (seat, mouth, nut grip, each bolt's own head seat
                      and reach at ±0.65, plugs, the cover's seating face)
    export.ts, stl.ts print pose, STL writer (drops zero-area triangles), STEP
    family.ts         the Family / PartSpec interfaces every family implements: params(D, fits, options), partsFor
                      (parts that depend on the options), offeredFor(fits), hardware(p, code), sweep variants (with
                      fits), prepare stages in waves (runCache), solids (coupon plates), innerShells (sealed
                      cavities), printBudget, pose (centre/corner)
  src/families/       one folder per family: params.ts (numbers), parts.ts (builders), index.ts (the Family)
    band/             option B band wall clamp
    hookClamp/        the hook clamp (+ the shared hook tongue as a parity-checked feature)
    rail/             rail C: the split rule, the pieces (the band support fused whole at every rod), key coupon
    frame/            frame A: supports, end cap, dot, depth ring
    nutCoupon/        the nut-pocket coupon (the band support's M4 pocket at four grips)
    accessories/      the hooks (J, Horn, Soft J), Ring holder, U holder, historical fit coupons; its own
                      check groups (run.py)
    calibration/      the calibration coupons (dovetail, cover plug, ring), six variants each
    index.ts          the registry
  src/build.ts        build + guard + export every part at one rod (out/<family>/), one process a part (30 s each),
                      a family's prepare stages first (rail C's support, the U holder, the ring coupon); a
                      part passes only when its record is ok AND its process exited 0 (src/buildNegatives.ts, check.sh:
                      a part killed after writing a good record, and one exiting 0 without a record, must fail)
  src/sweep.ts        the rod sweep (worker threads: src/sweepWorker.ts, one a job up to twice the cores; a family's
                      prepare step once a rod first: rail C's band support, or the band sweep's own via shapeCache.ts)
  parity/             FreeCAD-side B-rep parity (brep.py, probes.py, dims_<family>.py), trimesh mesh parity
                      (mesh.py), wall_clamp_check.py on the generator's band parts (band_gates*.py, --full),
                      collect.py (the parity and sweep summary of out/, and a copy of the records worth keeping)
  demo/               the generator page (sh site.sh): index.html + gen.css (the page, on the site's stylesheet and
                      fonts), app.ts (UI, the pencil viewer, the loader), catalog.ts (what it offers, refusals, warnings,
                      hardware, the kit), texts.ts (the words a visitor reads), worker.ts (the builds, their cache),
                      kitpic.ts (the kit's picture: the wall and the contents, from the settings), kit/ (its pencil
                      drawings and their data, made by ../web/pipeline/kit_drawings.py), zip.ts; serve.mjs (builds the whole site as static files: the build-only command, and site.sh's
                      server), notices.mjs (what the site ships from others, checked against the bundles; the licences
                      page and ../THIRD_PARTY_NOTICES.md; notice-opencascade.md its OpenCascade section), names.mjs (the
                      name scan of a built site), sitecheck.mjs (the built site's checks), smoke.mjs (headless
                      Chrome), shots.mjs (screenshots to look at), timing.mjs (the loading times, not a gate)
  check.sh, check-accessories.sh, page.sh, parity.sh, parity-mesh.sh, lib.sh, site.sh, demo.sh, site-check.sh, setup.sh
  out/                every gate's builds and records (regenerated by every run, not committed)
```

## Running

Dependencies live in `~/.cache/dowel-replicad`, outside the checkout (it stays small, and a folder that syncs or
backs up never holds `node_modules`): `sh setup.sh` once (npm ci + the trimesh
venv). FreeCAD 1.1.4 at `/Applications/FreeCAD.app` runs the B-rep parity. Every stage prints its time and the
1-minute load average (the workshop Mac is often busy; see Timings).

| command | what | budget |
|---|---|---|
| `sh check.sh` | typecheck, build the clamps, frame A, the nut coupon at Ø22, their sweeps (the band and hook clamp also at the accepted fits' ends; the hook clamp's rods and its fit ends + negatives as separate stages, `src/sweep.ts --half`); then every script's out/ from `DOWEL_OUT` (`out_check.mjs`), and every selector refusing an unknown name and a selection that runs nothing (`selector_check.mjs scripts`: the holder audits' `--gates`, smoke's `--check` and `--group`, sitecheck's `--only`, the sweep's `--family`, `--half`, `--rods` and `--slice`, the build's `--family`, `--prepare` and `--part`, run.py's group and `--endpoint`, the accessories jobs' `--kind`, `--negative`, kinds and endpoints, `controls.ts`'s control, `holder_build.ts` given nothing, `collect.py --families`, `timing.mjs --runs`, `check-full.sh <pattern>`, and `FULL` never inherited; the FreeCAD scripts' and workers' selectors (`brep.py`'s `--negative` kind among them, `calibration_check.py --group`, `holder_check.py` given nothing) and `mesh.py`'s in parity.sh, `selector_check.mjs parity`; the hero tools' commands and `capture_variants.py`'s names in `../web/check.sh`, `selector_check.mjs web`) | each stage <= 30 s, <= 2 min: an overrun fails the run, a hung stage is stopped at 120 s and fails (`lib.sh`) |
| `sh check-rail.sh` | build rail C at Ø22, its sweep's cases and its negatives (two stages) | the same |
| `sh check-accessories.sh` | build the hooks and holders (U holder staged), then the calibration coupons (ring staged) at Ø22, their sweeps (the accessories' in halves: the Horn and Soft J hooks; the rest and the negatives) | the same |
| `sh page.sh`, `sh page-values.sh`, `sh page-kit.sh` | the generator page (on the site, `/generator/`) in headless Chrome, 77 checks in three scripts: page.sh the page itself (the defaults and the heavy parts, the loader, the site's look, scrolling, layout, link and the maintainer's name, the loader under fast input); page-values.sh its values and gates (values, refusals, warnings, kit, guards, texts, the download gates and their races); page-kit.sh the kit and the words on screen (the kit's picture, the kit's questions, every text however briefly shown, the wording rules). Five, four and four stages, after the check scripts (page.sh's fifth: `--rss-limit` only lowers the 6 GB limit, a value above it is refused, `--rss-limit-selftest`); the stages of parallel checks two groups share a stage where no check in them measures time; at most five pages at once in a stage (`demo/smoke.mjs --parallel`, the longest checks first), so a stage stays near 4 GB or less: each stage prints its whole process tree's peak RSS and fails over 6 GB (said apart from the count of checks that pass; `--rss-limit <GB>` lowers the limit, never raises it), and each script prints its peak (56.7, 65.2 and 63.7 s on 2026-11-28 at load 14-36 with another session busy, about 51, 53 and 50 s at load 4-8 before; peaks 3.8, 4.5 and 3.5 GB) | the same |
| `sh parity.sh` | build (reused when out/ holds every part's STEP and STL newer than every source; a self-test checks a missing STEP rebuilds), then per family the B-rep parity (six families); rail C's split rule against rail_clamp.py | the same |
| `sh parity-mesh.sh` | the mesh parity of the clamps, rail C, frame A and the nut coupon (after parity.sh: its fine meshes) | the same |
| `sh parity-mesh-accessories.sh` | the hooks and holders' mesh parity in four stages (J and Horn hooks; Soft J hooks; holders; the historical ring coupon per specimen), merged | the same |
| `DOWEL_OUT=/some/dir sh <script>` | every stage reads and writes that out/ (and its own fine-mesh cache) instead: two runs side by side never touch each other's build.json. Every script that reads or writes out/ takes it from `DOWEL_OUT` (the band adapter, the accessories' groups and the kit drawings too; `node out_check.mjs`, check.sh's last stage: no line of code names out/ without it; negatives: out/ named in TypeScript, Python, a join, a project path) | |
| `python3 -B src/families/accessories/run.py <group>` | the accessories' own budgeted groups: `hooks`, `ring-holder`, `ring-entry` (after `ring-holder`), `calibration-build`, `calibration-check`, `calibration-fits [--endpoint loose\|tight]`; `build` / `parity` / `parity-mesh` run the shared steps above plus the family's controls | each worker <= 30 s, each group <= 2 min |
| `parity/brep.py --family <id> --no-cache` | the B-rep parity with FreeCAD's side measured afresh (forwarded to every worker; a cached record then fails the run) | |
| `sh ../check-full.sh` (from the project root, `sh check-full.sh`) | every opt-in path for real, one at a time: the `--full` modes below, the explore sweeps, `brep.py --no-cache`, the accessories' groups, the FreeCAD checks' `--full` and `--fresh`, the study tools; each line its result, time and peak memory (a job over 6 GB fails). Its list is the list of opt-in paths. Run it before a push that changes what they read | not a default gate: an hour or two |
| `sh check.sh --full`, `sh check-rail.sh --full` | the rod sweeps also every 0.25 mm over 18–26; rail C every rod count built at pitches 62–195 and the bed ends (opt-in, minutes; with `--full` at most 12 sweep workers, each replaced after 3 jobs, every sweep printing and recording its peak RSS and failing over 6 GB: `src/sweep.ts --family rail --full` 2.72 GB in 56 s, it was 10.8 to 14.1 GB with 36 workers; measured 2026-11-28) | |
| `sh parity.sh --full` | also a 0.01 mm shift control per part, and `scripts/wall_clamp_check.py` on the generator's band parts | |
| `node --import ./deps.mjs src/build.ts [--family band] [--rod 25.4] [--options '{"n":7,"pitch":80}']` | build and export one rod (and the family's options) to `out/<family>/` | |
| `node --import ./deps.mjs src/sweep.ts --family hook-clamp [--rods 18,22] [--explore]` | sweep; `--explore` 14–32 every 0.5 (reports the limits) | |
| `npm run build:site` (`node --import ./deps.mjs demo/serve.mjs --build-only [--out-dir <dir>]`; from the project root, `npm --prefix generator run build:site`) | build the whole site as static files into `../dist/` (or `<dir>`), which must not exist or be empty (or hold this very build: then nothing is written); no server: what is deployed (section "Building and deploying the site") | under a second |
| `sh site-check.sh [<folder>]` | the built site's checks: the build never deleting or overwriting, the build-only command twice (the same bytes) and site.sh's build and server (the same bytes, served as they are), site.sh on a fresh dependency folder; then on the folder (default: the cache's build, `built/<digest>/`) the links and hosts of every page, the names, the limits, the public-site files and tags, `_headers`, the source link, the third-party notices, and the generator page in headless Chrome (`demo/smoke.mjs --site`); each with negatives | each stage <= 30 s, <= 2 min |
| `sh site.sh` | the whole site (main page + generator) built as static files into the dependency cache (`built/<digest>/`), by the same build as the build-only command (the same bytes: site-check.sh), and served on http://127.0.0.1:8770/ (generator: `/generator/`; built at start: restart it after a change) | |
| `sh demo.sh` | the same on the old port: http://127.0.0.1:8765/generator/ | |
| `node --import ./deps.mjs demo/shots.mjs [--pages \| --steps] [--out <dir>]` | screenshots of the page on the desktop and a Galaxy Z Fold folded and open (default: the site folder's `screenshots/generator/`); `--steps`: the desktop and a 390 px phone, each step of the loader, a warning, a refusal, the kit, the main page's section 05 (`screenshots/generator/steps/`) | |
| `sh ../web/py.sh ../web/pipeline/kit_drawings.py` (from `../web`: `sh py.sh pipeline/kit_drawings.py`) | the kit picture's drawings, `demo/kit/*.svg` and `sprites.ts`, from the STLs in `out/` (after check.sh, check-rail.sh, check-accessories.sh) | a build step, 13 s |
| `node --import ./deps.mjs demo/timing.mjs [--runs 2] [--out f.json]` | the page's loading times per product: click to first sign, to first part, to complete (written where `--out` says) | not a gate |

## Parity (Ø22, `parity.sh`, `parity-mesh.sh`)

The hooks and holders' parity is in their section below. `parity/brep.py` (FreeCAD's Python) compares each part's replicad STEP with its FreeCAD STEP: one valid solid each,
the exact XOR (both cuts; prismatic parts <= 0.001 mm³, [The rules](#the-rules)), every functional dimension of
`parity/dims_<family>.py` within 0.01 mm, the bounding box, and EXPECT, the design values both models must show (the
4.85 web behind the slot, the 0.5 nut grip, the 0.25 plug crush, the -0.05 tongue fit...). `parity/mesh.py` compares the
print STLs (watertight, consistently wound, outward, one body; the same print pose as the FreeCAD manifest; sampled
distance both ways) and the 0.005 mm tessellations of both B-reps (sampled Hausdorff both ways: prismatic <= 0.01, two
tessellations of the same B-rep; swept <= 0.02, [The rules](#the-rules)). Negatives every run: the part moved 0.02 mm, an extra solid,
one STL triangle removed, one flipped. Each must fail, or the run fails.

| part | XOR mm³ | worst dimension mm | B-rep sampled Hausdorff mm | print STL sampled max mm (deflection) | faces replicad / FreeCAD |
|---|---|---|---|---|---|
| band-support | 0.000 | 1.5e-12 | 0.0017 | 0.0068 (0.03) | 122 / 132 |
| band-front | 0.000 | 1.2e-14 | 0.0000 | 0.0000 (0.03) | 51 / 51 |
| band-cover | 0.000 | 1.7e-13 | 0.0000 | 0.0001 (0.03) | 40 / 40 |
| band-cap | 0.000 | 0 | 0.0000 | 0.0001 (0.03) | 13 / 13 |
| clamp-rear | 0.000 | 1.5e-12 | 0.0050 | 0.0368 (0.08) | 105 / 117 |
| clamp-front | 0.000 | 7.1e-14 | 0.0048 | 0.0170 (0.03) | 70 / 76 |
| cover | 0.000 | 1.8e-12 | 0.0000 | 0.0000 (0.01) | 80 / 80 |
| hook-tongue (shared feature, vs hook-j's tongue region) | 0.000 | 8.1e-11 | (B-rep only) | | 24 / 24 |
| rail-e2k (rail N = 5, pitch 90, 300 mm) | 0.000 | 8.4e-07 (centre-of-mass lever) | 0.0016 | 0.0068 (0.03) | 290 / 310 |
| rail-s3e | 0.000 | 1.3e-06 (centre-of-mass lever) | 0.0017 | 0.0068 (0.03) | 435 / 465 |
| rail-key-coupon (8 solids) | 0.000 | 0 | 0.0016 | 0.0068 (0.03) | 414 / 426 |
| end-spine | 0.000 | 2.2e-14 | 0.0002 | 0.0012 (0.05) | 37 / 37 |
| middle-spine | 0.000 | 0 | 0.0001 | 0.0011 (0.05) | 30 / 30 |
| cuff | 0.000 | 1.8e-15 | 0.0025 | 0.0061 (0.05) | 31 / 33 |
| dot | 0.000 | 0 | 0.0003 | 0.0030 (0.05) | 15 / 15 |
| cb-depth-ring | 0.000 | 0 | 0.0000 | 0.0027 (0.05) | 4 / 4 |
| nut-pocket-coupon (4 solids) | 0.000 | 1.2e-14 | 0.0022 | 0.0022 (0.03) | 212 / 212 |

Harness notes. The exact XOR comes from **one general fuse** of the two solids (`xor_gf`: it splits both, and
the pieces that lie in only one model are the two differences; every solid its own argument, so a coupon plate's
specimens are attributed; a disjoint extra solid counts): the same OCCT machinery as two cuts at a third of the CPU
(rail-s3e 31 vs 93 s, a 0.02 mm shift agrees to 3e-4 mm³). A part of more than 200 faces (the rail pieces) is summed
over x slabs, each slab and the replicad fine tessellation in their own FreeCAD processes (fed BREP files) while the
probes run. FreeCAD's side of a part never changes between runs: its probe record and its fine tessellation are cached
in `~/.cache/dowel-replicad`, keyed by FreeCAD's STEP bytes, the clip box, the datums, the FreeCAD version and every
probe source (`brep.py`, `probes.py`, `dims_*.py`, `scripts/nut_pocket.py`); `brep.py --no-cache` recomputes. When the cache
misses (any probe source changed), FreeCAD's probe record and its fine tessellation are each computed in their own
process alongside the replicad side, so a cold run costs about what a warm one does (rail-s3e 16.0 s cold at load 160,
was 33.2 s with the record measured in line). The self-tests
also run on the smallest coupon plate, each in its own process, and the extra solid must breach the XOR too. Frame A's
FreeCAD STLs were posed by `build.py` on the rotated shape's loose `BoundBox` (the cuff's is 1.11 mm too big a side),
so `mesh.py` moves FreeCAD's STL onto the optimal-box corner build.py intended (computed by `brep.py` from FreeCAD's
own STEP, recorded) and requires the generator's pose there; each part's mesh comparison is five parallel tasks (the
STLs and the pose, then each distance and direction, the same seeds); the mesh negative moves 0.02 mm along x, y and z
(a flat plate moved along x alone hardly shows).

Every design value in EXPECT matches on both models (to the reports' 1e-6 rounding): the 4.85 web, receiver floor 16 / face 23 / bottom z -14,
lock bearing z -19 with the head 1.0 inside the foot, the 0.5 nut grip, the 0.25 plug crush, the -0.05 tongue fit at
three flank heights, the 24 mm foot, the M4 head seats at Y 25.0 / 35.4. `parity.sh --full` also runs
`scripts/wall_clamp_check.py` on the generator's band parts: as-is it fails exactly its one known gate (2.8e-12 mm of
vertex noise on one replicad roof edge against EDGE_ALONG 1e-12, in `bridge_spans_anchored_or_short_cantilever`:
`parity/band_gates.py` KNOWN), with EDGE_ALONG 1e-9 every gate passes.

The topology differs where replicad's booleans merge faces differently (clamp-rear 105 faces vs 117, clamp-front 70 vs
76), so those tessellations differ; the geometry does not (XOR 0).

## The rod diameter

`rodFrame(D)` in `src/lib/rod.ts` and each family's `params.ts` compute every number from D; at 22 they are FreeCAD's.
Each value carries its rule: **explicit** (the FreeCAD code writes the relation), **commented** (a literal whose comment
ties it to the rod), **inferred** (a literal that must move with the rod; the rule keeps its 22 mm margin), **wall**
(fixed from the wall: the 10 mm gap behind the rod is frozen), **axis** (fixed from the rod axis).

| quantity | at 22 | rule |
|---|---|---|
| rod axis from the wall | 21 | 10 + D/2 (explicit) |
| saddle bore / wood-grip rib tips | R11.15 / R10.80 | D/2 + 0.15 / D/2 - 0.2 (commented) |
| bolt x | ±16.5 | bore + 5.35 (inferred: the 3.2 web from the Ø4.3 hole to the bore) |
| band width / hook disc | 46 / Ø46 | 2 (bolt x + 6.5) (inferred: the 2.9 nut-pocket ligament); the disc never below Ø46 (the M3 lock head stays recessed) |
| clamp split, front mouth | y -6.5 / -5.3, 23 | axis; D + 1 (inferred: 0.5 a side) |
| M4 nut roof / seated nut | Y 9.1 / 5.9 | wall |
| band front face | bore + 3.85 | commented |
| band bolt | M4 x 20, head at Y 25 | **derived:** the tip stays at Y 5.0 (W's reach gate), the bolt is the longest standard M4 whose head clears the cover plugs by 3.0: M4 x 20 from Ø21.5, M4 x 16 below. At the agreed ±0.65 length tolerance the tip lies at Y 5.65 / 4.35: the whole nut engaged, the wall clear, at every rod |
| hook receiver floor, face, lock, head seat | 16 / 23 / 19.5 / 14.4 | bore + 4.85 (explicit: FRONT_SETBACK), + 7, + 3.5, - 1.6 |
| hook bolt, head seat | M4 x 30, seat Y 35.4 | **derived, with the ±0.65 length tolerance** (a bolt 0.65 short engages the whole nut, one 0.65 long clears the wall): (i) FreeCAD's seat and the shortest standard M4 that meets both: M4 x 30 up to Ø21.85, M4 x 35 from Ø22.26; (ii) Ø21.86–22.0: FreeCAD's seat and M4 x 30 with **at least 3.05 engaged at -0.65** (FreeCAD's own Ø22 value, the bound; see below); (iii) Ø22.01–22.25: M4 x 30 with the head seat deepened just enough for the whole nut at -0.65 (0.375 at 22.225) |
| hook front foot flat | 24 | **derived:** 24 + 2 (sqrt 2 - 1)(disc R - 23), so the 45-deg flank keeps its 0.82 skirt (a fixed 24 breaks at ~Ø25.9) |
| cap bore / outer | Ø22.5 / Ø27 | D + 0.5 (explicit, cuff_bore) / + 4.5 (inferred: the 2.25 wall) |

**The known below-22 plug collision is resolved** by the band bolt rule above: with the FreeCAD M4 x 20 the cover plugs
reach the heads below Ø21.5 (they collide at Ø18); the generator switches to M4 x 16 there, so the plugs keep at least
3.0 mm at every rod. The sweep keeps that FreeCAD M4 x 20 at Ø18 as a negative that must fail.

**Mating checks measure each side on its own**: each bolt's head seat is probed in its own
recess (three probes, one flat face at the rule's bearing), and its reach, head-below-face and plug clearance use that
seat; the cover's back face is probed against the front face at frame points clear of the plugs (gap and penetration
both fail), and cover-to-front contact must lie inside the plug ribs' envelopes. Reproductions of faults these checks once missed
are permanent negatives: one head seat raised 1 mm (band and hook), either cover 0.2 off or 0.1 into the front face, the hook's M4 x 30
kept at Ø22.5 (2.55 engaged at -0.65). Shape-only negatives of one rod share one build (`src/sweep.ts`).

**The hook clamp at Ø22 (FreeCAD) does not meet the ±0.65 tolerance rule**: its M4 x 30 tip
sits at Y 5.4, so a bolt 0.65 short (29.35) ends at Y 6.05 and engages **3.05 of the 3.2 mm nut** (95 %). No standard
ISO 4762 M4 fits the window there: the bolt must be 30.15–34.75 long; an M4 x 35 0.65 long ends 0.25 inside the wall.
Full engagement at Ø22 needs either the head seat 0.15 deeper (Y 35.25) or a non-standard M4 x 32. The generator keeps
the FreeCAD geometry at Ø22 (parity) and uses 3.05 as an explicit lower bound only for Ø21.86–22.0; it never offers less.
Andrey's call. The band clamp is not affected (tip fixed at Y 5.0).

**Range.** Offered: **Ø18–26** for both families, presets 19.05, 22, 22.225, 25.4. All of it passes (`check.sh`: the
default rods per family including the rule breakpoints, band 21.49 / 21.5, hook 21.85 / 21.86, 22.0 / 22.01, 22.25 /
22.26; `--full`: every 0.25 mm). The
explore sweep (`--explore`, every 0.5 mm over 14–32) finds where the rules stop holding:

| family | passes | what fails below |
|---|---|---|
| band | Ø15.5–32 (to the end of the explore range) | Ø15 and smaller: the long wood-grip rib tips lie in front of the support's split face (no bite on the rod); Ø14.5 and smaller also: no bolt guide left between the countersink and the stepped roof |
| hook clamp | Ø16.5–32 | Ø16 and smaller: the M4 head recesses (bolt x = bore + 5.35) cut into the dovetail receiver; Ø15 and smaller also the long-rib tips |

Above 26 the checks still pass (to 32); the range stops at 26 because that was the plan's aim and nothing beyond it has
been looked at (hook plates and covers are drawn for the Ø46 disc; neighbours at the rail pitch are rail C's).

## Rail C (`src/families/rail`, scripts/rail_clamp.py)

Parameters: rod Ø (the band family's 18–26), rod count N 1–10, pitch, the longest printable piece (the bed). At every rod the rail **is** the band support at that Ø (the band
family's builder, fused whole: seat, wood-grip ribs, both captive M4 nut pockets, the SPAX recess), so the band front,
cover and cap fit unchanged; between the rods RC's thin web (14 x 6, R1.5 rims, an R3 cove into each support) with a
0.8 V-groove in every gap; the dovetail key (tongue / socket at `Fits.railKey`, -0.05 a flank) under a 2.6 roof in every
seam. RC's 'flush' section (S1, a parameter setting nobody prints) is not ported.

**Split rule** (`splitRule`, [derived]): the fewest rods a piece, from N down, whose layout (RC's `groups()`: even,
symmetric) prints every piece within the bed **and** keeps every hanging piece within RC's neck check. RC splits with
K_MAX 3 and checks L_MAX 300; at pitch 90 the bed alone gives exactly that (a 3-rod middle piece is 275 long, any 4-rod
piece >= 338), so N = 5 is RC's E2K + S3E and N = 1–10 are RC's own: `parity.sh` compares them with
`rail_clamp.py`'s `wall_pieces(1..10)` (codes, rods, extents, ends, grooves; `parity/layout_rail.py`, its negative RC at
K_MAX 2). The neck limit: RC proves 8.74 MPa von Mises in the tongue's neck at 3 x the weight of rail-s3e
hanging on it (limit 15); the joint is the same at every Ø and pitch, so the neck stress scales with the hanging piece's
moment about its seam, and a piece may carry 15 / 8.74 x rail-s3e's 6.94e6 mm³·mm. At RC's defaults the heaviest hanging
piece over N 1–10 is 0.63 of that (inactive); at Ø22, pitch 90 on a 340 mm bed the bed alone would allow a 4-rod
hanging piece at 1.07 of it, so the split takes one rod less there (Ø26, pitch 62, 340 mm: N = 10 is 3 + 4 + 3, not
5 + 5). The estimate in the rule (supports + 83 mm² webs) is 1.4 % above FreeCAD's
rail-s3e; the sweep measures every built piece's moment.

Mating checks (`sh check.sh` sweep_rail; one job a built piece, `--full` builds every N 1–10), on **every built piece**:
its printed length (rays) within the bed and = its spec; a V-groove at every mid-gap between its rods (from its rods,
not its groove list) and half a V at each seam end, the room face flat beside every V (clear of the coves); **every
station** (all stations of a piece cropped in one boolean): the band support's fingerprint (RC station_identical:
adaptive volume, area, centre of mass), both nut pockets' grip and roof, and the band's M4 x L reach through each nut
at ±0.65 (the band front's bearing); **every socket**: its roof >= 2.5 on the finished solid over a 6 x 5 grid, groove
included (RC ROOF_MIN), its flanks against the tongue's flank line = `Fits.railKey` at three stations both sides, its
void's far end (rays through the mouth's lead-in and at mid-depth) short of the piece's first support; **every
tongue**: on its flank line (from the neck at seam + 0.05), 0.15 under the 2.6 roof, its section RC's (2.45 thick on the
wall face, 14 stations from the neck to 0.05 short of the tip face x 5 across, through the tip's corner chamfers and its
0.2 lead-in, each ray against the design thickness there: the section RC's neck check and so the hanging bound are
computed on), and between the rays its material (the plan x the section past the seam, the lead-in excluded, from RC's
numbers: 0 mm³ missing), its tip short of the next piece's first support, its root in its own web; every hanging (socket) piece's moment; the key coupon's flank gap per pair and its design socket's station.
Once a case: every N 1–10's split from the specs (within the bed, the pieces tiling the row, every gap a dummy groove or
a seam); band fronts and hook-clamp fronts on neighbouring rods >= 1.0 apart ([design choice]). Negatives (each must
fail its check): pitch 56 at Ø22 (the socket in the next support), pitch 46.5 (fronts 0.5 apart), RC's K_MAX 3 kept on
a 250 bed, a dummy groove left out, the socket at 0.00 declared -0.05, the roof shaved to 2.3, a station shifted 0.1
(those four from rail_clamp_check.py); faults the checks once missed: E1K's left nut roof 1 mm toward the wall (2.45 engaged at -0.65), the
second socket's roof thinned to 2.3 at Ø26 / pitch 62 / 340 (E3K + S4K + S3E), the bound on the hanging piece with
the split by the bed alone (5 + 5: S5E at 1.25 x the bound), S4K's tongue 0.6 thinner from its
wall side (1.85 instead of 2.45) and its neck alone 0.6 thinner over seam + 0.1 .. 2.1, its last 0.9 mm alone 0.6 thinner (seam + 4.1 .. 5, past the old + 4 probes), and a 0.3 x 0.3 pocket 0.6 deep between
the rays (only the material gate sees it).

The default gate runs the worst cases of the offered ranges, each building the layouts with the most rods a piece:
Ø22 pitch 90 (with the coupon), Ø26 pitch 62 on a 340 bed, Ø18 pitch 195 on a 200 bed. **Offered: N 1–10, pitch
62–195 mm, bed 200–340 mm.** What limits them (`src/sweep.ts --family rail --explore`: Ø18 / 22 / 26 x
pitch 50–300 on the 300 bed, 45 cases, 96.9 s at load 70):

| limit | rule | Ø18 | Ø22 | Ø26 |
|---|---|---|---|---|
| smallest pitch (passes in the 2 mm explore steps) | the socket void (5.45 past the seam with its 0.2 lead-in) and the tongue stay out of the next band support: pitch > 2 HW + 10.9, HW = R + 12 | 54 (52.9) | 58 (56.9) | **62** (60.9) |
| then | the fronts on neighbouring rods 1.0 apart: band 2 HW, hook-clamp disc max(46, 2 HW) | 47 | 47 | 51 |
| then | the V-grooves on the flat web clear of the R3 coves: pitch >= 2 (HW + 3.85) | 49.7 | 53.7 | 57.7 |
| largest pitch | a one-rod middle piece (S1K) on the bed: pitch <= bed - 5, at every Ø | 295 on the 300 bed | 335 on 340 | **195** on the 200 bed |
| neck (hanging piece) | never limits the pitch: the split rule takes a rod off a piece instead | | | |

Below the smallest pitch the narrow webs also stop building as one valid solid (Ø22 pitch 50, Ø26 pitch 52–54). The
offered 62–195 holds at every offered Ø and bed; a Ø-dependent minimum (2 HW + 11) would offer Ø18 down to 54.

## Frame A (`src/families/frame`, scripts/build.py + params.py)

| quantity | at 22 | rule |
|---|---|---|
| rod axis from the wall | 21 | 10 + R (explicit) |
| spine width | 18 | D - 4 (inferred: the hidden support stays 2 a side inside the rod; a fixed 18 is as wide as a Ø18 rod and its middle support falls apart into 3 solids there) |
| cradle / lands | R11.4 / R11 at ±30° | R + 0.4 (commented) / R (explicit), land 1.6 wide (fixed) |
| cap bore / outer / slot | Ø22.5 / Ø27 / 18.5 | D + 0.5 (explicit, cuff_bore) / + 4.5 (inferred: the 2.25 wall, as the band cap) / spine + 0.5 (explicit) |
| flexure slits | 75°, cutter centre R12.4 | angle fixed; R + 1.4 (inferred: the cutter cuts the whole wall) |
| detent ridge / groove y | 11.5–13.8 / 10–15.5 | move with the wood at the ridge tip (inferred: the ridge top stays 0.405 off the rod, the groove open into the cradle) |
| z (rows, end distance, cap length, detent z) | | fixed along the rod |
| counterbore, dot, depth ring | Ø11 x 6.5, Ø10.9, Ø16 x 15 | fixed tools; the dot's top is the rod's crown (R), its bottom the screw head (crown - 3.1) |
| **SPAX** | 5 x 70 | **derived (new hardware rule):** the fixture is 3.5 + D, a 5 x 70 must reach through the fischer 6 x 30 (fixture + 35) with its tip >= 5 short of the Ø6 x 50 hole's bottom (PP). Below Ø21.5 a 5 x 70 ends 45.5–48.5 into the wall: **SPAX 5 x 60 up to Ø21.5** (PP allows it "only if the fixture is <= 25 mm"), 5 x 70 above |

Mating checks (`sweep_frame`): both supports' lands on the rod (R), the cradle >= 0.3 off a rod D ± 0.2 seated on the
lands, hidden 2 a side; the printed Ø5.9 screw holes; the cap's bore 0.15 off D + 0.2 on the axis and **0.035 off it
seated** (see below), its slot 0.25 a side over the
spine, the detent measured on both solids per side (the ridge presses the groove's ledge-side flank by RC's 0.15 preload,
not its far flank; release 0.35), seated on the ledge with only the ridges touching, covering the end counterbore
(measured on the cap: the mouth by rays, >= 1.0 past the recess's far edge, >= 1.0 from the cap to the screw head:
check.py's gates; and complete: the cap's wall must fill a mid-wall shell, R + 1.0 .. R + 1.5, over the recess's whole
footprint plus 1.0 all round, so a through-wall trim anywhere over it leaves a volume deficit); the
dot 0.05 a side in the Ø11 recess, ribs 0.07 into its wall, on the screw head, its top the crown; the screw head >= 1.0
below the counterbore rim; the screw through the plug and inside the hole; the depth ring on the crown. Negatives: the
FreeCAD 5 x 70 kept at Ø18, the 18 mm spine kept at Ø20, the grooves centred on the ridges (the first design's
geometry, no preload), the cap 0.1 off the ledge, the lands 0.1 into the rod, the cap mouth trimmed 2 mm (0.5 of the counterbore
exposed) and a 4 mm strip of it trimmed 2 mm on one side only (0.29 exposed, between the old rays), the bore 0.05 tighter
(the seated rod touches). **Offered Ø18–26**; the explore sweep passes Ø18–31.5:
below Ø18 the front-round cutters (block + R1.5, FB) eat the seat lands (Ø17.5: the ray at 30 deg finds the cradle, not a
land), above 31.5 no SPAX 5 x 70 reaches through the plug (the fixture is 3.5 + D).

**The cap's bore clears the largest rod by only 0.035 mm** (not the 0.15 once stated). The rod sits on
the two lands, so a D + 0.2 rod's axis is 0.1 / cos 30 = 0.115 off the nominal axis toward the room, and the cap's Ø(D +
0.5) bore is centred on the nominal axis: 0.25 - 0.1 - 0.115 = 0.035 a side on the room side, at every rod (FreeCAD the
same: PP's cuff_bore is D + 0.3 + 0.2). Positive, so the gate passes (> 0.02); but PP's own notes say vertical FDM holes
print up to ~0.2 small and its rod tolerance has 0.2 of ovality, so a thick or oval rod may need the cap pressed or eased
on. Not changed (parity); Andrey's call: a Ø(D + 0.7) bore would give 0.135.

The cap's end-face edge (R1.5 down to 45 deg, then a 45-deg run-out) is one shared feature
(`src/lib/features/capEdge.ts`), used by the frame cuff and the band cap.

## Nut-pocket coupon (`src/families/nutCoupon`, scripts/wall_clamp.py COUPON_*)

The band support's own M4 pocket (the shared `nutPocketsM4`, its frame at that Ø: mouth on the wall face, roof Y 9.1,
the bolt's entry the support's room face) at grips 0.3 / 0.5 / 0.8 / 1.1 (options.grips), one specimen each, notched 1..4;
the production grip (`Fits.nutGrip`) must be one of them. Checks per specimen: the grip measured, the roof the band
support's, the notch count, the boss ligament >= 2.8, the bolt guide. Negatives: a 0.18 specimen, specimen 2 notched
once. **Offered Ø18–26** (with the band family; the explore passes Ø15–32).

## Hooks and holders (`src/families/accessories`) and the calibration coupons

A family of the shared registry: the twelve
FreeCAD print parts (`hook-j`, `hook-j-deep`, Horn 35 / 45, Soft J 35 / 45 / 55, `ring-holder`, `u-holder`, the
historical `fit-coupon` (11 solids), `fit-coupon-2` (12) and `ring-coupon` (3), kept as parity records), and for
the page the Horn and Soft J at any reach 35–55 (`options.only`, `options.reach`). The parts' geometry does not depend
on the rod: D only places the hook clamp's receiver (`DY`). **The offered rods depend on the cover-plug grip**
(`offeredFor(fits)`): the hook clamp's cover plugs must clear the hook's back plate as the cover comes off, from
**Ø19.0** at Andrey's 0.25 (Ø18.3 at -0.10, Ø21.0 at 1.25) to Ø26; below Ø19.6 the plug clearance is under 0.30 mm,
a warning. The U holder builds in stages (its right collar and its cavities in parallel, then the body: the
build's and the sweep's prepare steps, `src/families/accessories/stages.ts`), never in one worker; in the page it
builds whole in the Web Worker.

The sweep (`check-accessories.sh`): J, Horn and Soft J hooks and the Ring holder at Ø19, 19.05, 19.59, 19.6, 22,
22.225, 25.4, 26 (each with the cover path, seam, plug clearance and lift checks), the U holder at Ø22 on its
staged body, the historical coupons at Ø22 (guards), the accepted fits' ends (grip 1.25 at Ø21 / 22 / 26, grip -0.10 at
Ø18.3 / 22, dovetail +0.20 and -1.65), reach 55 at Ø19 / 22 / 26; negatives: Ø18 (plugs enter the plate), a widened
plate, a low arm, material behind the plate, grip 1.25 at Ø20.99. The family's own groups stay separate budgeted
commands (`run.py hooks` with reach 35 / 45 / 55, root stress and the FreeCAD mechanics; `ring-holder` and `ring-entry` with
the ring's eight CAD-qualified corners; `calibration-*`). B-rep parity (`parity/dims_accessories.py`): prismatic parts
by XOR, swept parts by volume (0.1 %), every functional dimension and design value (no XOR by default: the spline
solids' B-rep Hausdorff is the mesh parity's; `--full` adds it), the historical ring coupon by a per-specimen fuzzy
XOR (1e-4 mm, each ring its own process, gated at 0.001 mm³); its controls: the swept comparator on a small spline
extrusion (shift, scale, extra solid, a shared drift against a design value) and a ring slice moved 0.005 mm that must
lose a bounded sliver both ways. These controls run on the production comparators (`brep.compare_part` as `run_part`
calls it for a swept part, `brep.slab_xor` on a specimen slab and `compare_part`'s fuzzy gate), and a self-test breaks
each of the two so it finds nothing and requires every control through it to notice (the controls once tested an
older copy). Mesh parity: the U holder's two pockets as inward shells, the swept parts' print
maxima against the summed budget (two tessellations' chord errors, 0.04), means and poses at one deflection; the FreeCAD
print poses from manifest.json, hook-shapes.json, u-holder.json, or (ring-holder.json has none) its print STL. The
historical ring coupon (three rings, 458k fine triangles a model) has its own stage: each mesh is split once into
its rings (cached by the mesh's bytes and the code), then every direction runs per ring (the print ones in three runs)
against the other model's same ring: the same points and exactly the distances of the whole meshes (a point keeps its
ring's distance only where no other ring's box is nearer, else it is measured against the whole; split vs whole on all
four directions: max, mean, p95 and count equal). Its own negative: ring 1's points moved 0.02 mm along x, y, z must
breach both distances through that path; the stage also holds fit-coupon-2 for the generic negatives.

| part | XOR mm³ (or volume difference) | worst dimension mm | B-rep sampled Hausdorff mm | print STL sampled max mm (budget) |
|---|---|---|---|---|
| hook-j, hook-j-deep | 0.000 | 8.1e-11 | 0.0000 | 0.0000 (0.08) |
| hook-horn-35 / 45 | (2.0e-4 / 4.8e-4 %) | 8.1e-11 | 0.0065 / 0.0063 | 0.0247 / 0.0249 (0.04 summed) |
| hook-soft-35 / 45 / 55 | (2.2e-4 / 2.2e-4 / 2.4e-4 %) | 8.1e-11 | 0.0068 / 0.0073 / 0.0073 | 0.0221 / 0.0221 / 0.0169 (0.04 summed) |
| ring-holder | (4.0e-5 %) | 8.1e-11 | 0.0123 | 0.0196 (0.04 summed) |
| u-holder (3 shells, 2 inward) | (3.2e-7 %) | 8.1e-11 | 0.0065 | 0.0143 (0.04 summed) |
| fit-coupon (11 solids), fit-coupon-2 (12) | 0.000 | 4.4e-13 / 2.1e-12 | 0.0000 / 0.0002 | 0.0002 / 0.0005 (0.08) |
| ring-coupon (3 solids) | 0.000 (fuzzy, per ring) | 1.0e-07 | 0.0034 | 0.0199 (0.04 summed) |

**Calibration coupons** (`src/families/calibration`, from `src/families/accessories/calibration.ts`): the dovetail (six receiver / tongue
pairs), the cover plug (six plugs, one socket) and the ring (six rings, built in three stages of two), six numbered
variants each around the selected fit, 0.20 a step over 1.00, the selected value second from the loose end (AGENTS.md
coupon rules, checked by the sweep together with each specimen's validity and bed contact). No FreeCAD original: their
CAD inspection is the accessories' `calibration-check` group.

## Fits

`src/lib/fits.ts`: one named parameter per fit, Andrey's coupon picks as defaults (AGENTS.md, README "Fits"):
`dovetail` -0.05 a flank (fit-coupon-2 pair 3; 0 selects the ribbed pair 4), `nutGrip` 0.5 a side (nut-pocket-coupon
production value, pending the pick), `coverPlugCrush` 0.25 (fit-coupon-2), `railKey` -0.05 a flank (rail C's dovetail
key: RC FIT, the hook dovetail's value but its own joint), and the Ring holder's ring: `ringItemDiameter` 35.1 (the measured
item diameter, 23–40), `ringBore` 33.4 and `ringMouth` 27.1 (0.85 preload a side, 4.00 opening an arm; below Ø35 the
rule's smaller grip, every ring band carried a side relative to the rule: "Generic holder dimensions"). Every family reads
fits from its `params(D, fits)`, never a literal.

Two ranges per fit. `FIT_QUALIFIED`, the CAD qualification band, only warns (`fitWarnings`): dovetail -0.85..0,
plug grip 0.10..0.45, ring preload 0.80..0.85 and opening 3.95..4.00 (below Ø35 the rule's own), item diameter 23..40. `FIT_RANGES`, what the
generator accepts (`fitsWith` / `fitRefusal` refuse with the reason), is for the calibrated fits exactly what the
calibration coupons can offer (`src/lib/calibrationParams.ts`, the one source: every variant of the default, loose and
tight seed, the seeds from the qualification band, so an extreme pick can't widen it): **dovetail -1.65..+0.20, plug grip
-0.10..1.25, ring preload 0.60..1.65 (bore 31.8..33.9 at 35.1), opening 3.75..4.80 (mouth 25.5..27.6)**; nut grip
0.3..1.1 (the nut coupon), rail key -0.5..0, item diameter 23..40. A fit outside the band is a printer's calibrated pick:
the parts take it as it is. A positive dovetail is the plain tongue blank (no press contact, the clearance as selected);
a grip from 0.50 adds the plug webs (the ribs stand off the core) in every cover; a grip <= 0 touches nothing in CAD.
The band and hook clamp sweeps run both ends of every range they use.

## The generator page (`demo/`, `sh site.sh`)

The generator is a page of the site, dowels.prepor.dev: **`/generator/`**. `sh site.sh` builds the whole site as plain
static files into the dependency cache (`~/.cache/dowel-replicad/built/<digest>/`, the folder it prints: the main page and its `assets/` copied
from the site folder `../web/` (tracked; its own checks are `../web/check.sh`); `generator/` with `demo/index.html`,
`demo/gen.css`, the esbuild bundles of `demo/app.ts` and `demo/worker.ts` and the OCCT wasm) and serves it on
**http://127.0.0.1:8770/** with a plain static file server (no server logic: the folder is deployable as it is; the
build-only command writes the same bytes into `dist/`, which the workflow deploys: section "Building and deploying the
site"). `sh demo.sh` is the same on the old port, http://127.0.0.1:8765/generator/. Ctrl-C stops either; restart
after a change (the build is made at start). The parts are built by the generator's own families in a Web Worker (the
page never freezes); the page runs the families' parameter code on every change.

**One page, in the site's look** ([The rules](#the-rules)). There is one generator page, `demo/index.html`: it links the site's own
`../assets/site.css` and fonts (Instrument Serif, Geist Mono), its header and footer, and lays the tool out with
`demo/gen.css` (the site's tokens only: no other font, no colour). The title and the settings sit left and the preview
right, as the main page's hero; on phones one column: what to make, the preview, the rod and the values, what it
made. Desktop first, then phones of 360 .. 430 px; the folded Fold (344) must not break. Every text is short and plain
([The rules](#the-rules), the page's words): no project word, no maintainer's
name, a passing check in a few words; the fits are quiet (under Fits); refusals and warnings are never hidden, each
one sentence with its reason. **The preview is drawn in the site's hand**: paper, a
graphite outline round every solid (an edge pass over the depth and normals), the part's CAD edges as fine lines, a
light hatch on the faces turned from the light, wood grain on the rods, the mating parts as a grey ghost; no colour, no
gloss, no "Fig." label. **It never takes the page's scrolling**: nothing pinned, no scroll library, no page-wide wheel,
scroll or touch-move listener; over the preview a plain wheel scrolls the page (a capture gate keeps it from the
controls), Ctrl/⌘ + wheel or the +/− buttons zoom, a drag turns. On touch the controls see nothing (touch-action pan-y):
one finger turns the view only once its move is clearly sideways, so a vertical swipe scrolls the page with the view
still; two fingers pinch to zoom; tilting is a desktop thing. **The way in**: "Generator" in the site's header on
both pages (boxed like the hero's switch, filled on its own page; `assets/site.css`), a short section 05 ("Generator
→", a plain link) and the footer of the main page. "Build it" points at the main page's section 02 (every screw, in the order it
goes in); the placeholder "Files" is gone (the generator is where the files are).

- **Part** (the picker; the page's names): Wall clamp (band, option B), Rail (rail C), Hook clamp, Hook (J, Horn, Soft
  J), Ring holder, U holder. **Frame A and the calibration coupons are not offered** (the maintainer's call): the
  library keeps them (`src/families/frame`, `calibration`, `nutCoupon`, rail C's key coupon, with their builds,
  sweeps and parity checks), the page and the kit offer neither. The historical fit coupons stay parity records.
- **Parameters, only within the offered ranges** (anything else is refused, with its reason, and nothing is built):
  rod Ø (slider, number, presets 19.05 / 22 (default) / 22.225 / 25.4) for the parts that touch the rod: wall clamp,
  rail, hook clamp **Ø18–26**; hooks and holders show D only as the rod their hook clamp is shown on, with its offered
  range (**Ø19–26** at the default grip, from `offeredFor(fits)`). Hook kind and **reach 35–55**; past 35 mm, the load
  that bends the hook as hard as 5 kg at 35 mm (the root stress, a comparison). Rail: **rods 1–10, pitch 62–195,
  printer bed 200–340**, with the pieces it makes and how many of each a row and a wall. Ring holder: **item diameter
  23–40** (its hint: "23 to 40; sizes under 35 not print-tested"), reach and height (for items under Ø35 the rule's,
  shown and fixed: "Follows item Ø; adjustable for items Ø35 mm and up") and a ring fit that moves the bore and the
  mouth together. 35 is a boundary inside the range, never said as a limit of the item. Fits (quiet, under Fits): hook
  dovetail, cover plug grip, nut pocket grip, rail key, ring bore and mouth, the defaults the maintainer's coupon picks, each
  with what it does, its accepted range and its default, and one line: the defaults suit the printer they were tuned
  on, another printer may need other values.
- **Warnings** next to the parts, never hidden, each one sentence (what is wrong, what to do): fits outside their
  checked range, the ring's grip or opening outside its checked range, the Ø19.0–19.6 plug clearance, the bolt lengths
  by rod (band M4 x 16 below Ø21.5; hook clamp M4 x 35 from Ø22.5, M4 x 30 with the seat deepened at Ø22.0–22.25). The
  library's messages are said in plain words with their numbers (`demo/texts.ts`); one the page does not know is shown
  as it is. **The kit's own warnings** (every part the kit will contain: its fits, ring, bolts, the cover's clearance)
  show in the kit section above "Download kit", following the kit's fields as the picture does (typed text included),
  not only in its `parts-and-hardware.txt` (a looser Ø23 ring in a kit once showed no warning).
- **Preview** (three.js, drawn as above): the parts in their clamp frame on a rod stub before the wall; hooks and
  holders hang in their hook clamp (a grey ghost), the hook clamp holds a J hook; rail C's pieces as a row on their rods.
  **The loader** (the "title block" design: the processing state made explicit):
  within a frame of any change (before the build is even sent) the parts on screen stop being current: another
  product's go at once, the same product's are marked and turn faint when the veil comes; then, on the real steps the
  worker reports (`step` messages: loading the builder, the first time only; part k of n; the fit check; stopping the
  build before), a hatched veil over the drawing with a small "Updating" pill, and for anything longer a card in the
  middle: a moving hatch ribbon on top, a marching dashed frame, an inverted badge with three pencil strokes ("Building
  2/4", "Checking"), the ledger of the steps ("Loading builder", each part, "Checking fit") with the one in hand
  hatched, barred and moving; a refused or stopped card ends "Downloads are off." No percentage, no invented bar. **The timing rule** (app.ts `LOADER`), so quick changes never
  make it flash: a result within 40 ms (the cache: one frame) shows nothing at all; 40 ms after the first change of a
  run the veil and the pill, and the parts on screen turn faint (later changes never push this back: a dragged slider
  sends an input every frame: when every change restarted that timer, a 60 Hz drag showed nothing for 750 ms with the
  parts before looking current); from 380 ms after the last change the
  card; once done the card goes at once and a veil without a card stays 90 ms, so a dragged slider keeps one steady
  veil; the first visit (the tool loading) shows the card at once. A number typed into a field is an edit until the
  field commits (Enter, leaving it, an arrow key's step), as the delivery rules say: the downloads go off at once, and
  the drawing turns faint from the commit. The parts come
  as soon as each is ready, faint under the veil; the part in hand is marked in the table; nothing moves the table,
  the hardware or the buttons; with reduced motion nothing moves and the step in hand keeps its bar, hatch and
  "working" tag. The look is one CSS block and `drawLoader()`. **Faster:** the worker is started in the page's head, so
  the tool loads with the page; it keeps up to 28 parts it built (and the verdict of each main set's checks, with the
  very parts they ran on), so settings already seen come back in a frame and an unchanged part (the hook clamp of a
  hook) is not built again; a pick during a build stops it after the part in hand (`cancel`). **Building ahead**:
  once a build is done and the page has been idle 1.5 s, the worker builds the hook clamp at the dowel and
  fits on screen into its cache (`ahead`, about 1.5 s), so the first pick of a hook, a holder or the hook clamp gains
  1.7–2.2 s; it shows nothing and turns on no download (its parts are used only through the cache). It waits for the
  page to be idle, and once running it stops after the part in hand at any input on the page (a field typed in, even
  one of the kit's, a slider, a box, a list), any pick, download or kit, or the page being hidden (typing into the kit's
  fields once let it run on); stopped, it may run again after a later build, the parts it finished
  already in the cache. It does not start while the page is hidden or the browser asks to save data. Times:
  `demo/timing.mjs`.
  The family's mating checks
  (every family's, the rail's too) run on the built parts; a failing check is named under the parts ("✗ Fit check
  failed: <the check>. Downloads and kit are off."), a pass says nothing (the downloads come on, the drawing is inked).
  **A part leaves
  the page only when it built and every mating check of its set passed**: otherwise its STL / STEP buttons (and the
  test hook's export) are off and the page names the failing check (Ø22 at a plug grip of 0.0001: the cover's rib
  contact). Any refused or invalid value (out of range, empty, not a number) shows its reason, turns every download and
  the kit off, and never throws. **Any input event in the side panel** (the slider's first step, a key typed in a
  field) turns every download, the kit and the test hook's export off at once, until the settings shown have built and
  passed their mating checks: what leaves the page is always of the settings on screen. One rule covers every result
  (`demo/app.ts`, `Snapshot` / `late`): an export or a kit takes a snapshot of the settings when it is asked for, its
  file name and kit.json come only from that snapshot, and its bytes are handed over (the buttons and the test hooks
  alike) only if, when they arrive, no field holds typed text not yet committed and the settings are still the
  snapshot's; otherwise it is refused with the reason. A field's typed text counts as an edit until that field commits
  (its change event, or leaving it, which commits what it shows): no render, kit or worker reply clears it. The mating checks have no off
  switch: no part of a main set leaves the page without a verdict of the checks run on those very parts. The worker runs
  them on every main set whose parts it builds, and a set whose parts all come back from its cache (the same objects)
  brings the verdict those parts got (a part built again is checked again); a kit runs its checks on every set, every
  time; the worker refuses a set carrying rail's `global` option (the sweep's once-a-case flag, Node's own). A build whose settings are no longer the ones on screen draws nothing and clears nothing.
- **The page fails closed, and once whole it asks its revision for nothing more.** Every download control arrives
  off in the HTML (the kit button `disabled`, the part buttons drawn by the script) and only the page's script turns
  them on, once the page is whole: everything it can ever need from its revision (`/r/<digest>/`, section "Building
  and deploying the site") is loaded and held by the page. That is both stylesheets (their load and error events,
  recorded as they happen by an inline script in the page's head, listening on the document's capture phase), every
  font they declare (`document.fonts`), its own script (it runs), the worker and its wasm (the worker's `ready`), and
  every kit drawing (`kitpic.ts` `DRAWINGS`, all 42: fetched at once and kept as blobs; the kit picture shows them
  from memory). Until then every gate, the handover gate included, says "page still loading", and any of those
  files failing, by any route (an element's error event, a font, a fetch, the worker that cannot start or load its
  wasm), is the one state "This page didn't load completely. Reload it." (whatever the cause: the site updated, or
  the connection dropped) on the status line and the card, nothing else said over it, every control off; the head's
  script says it even when the page's script never runs. **Once whole, the page asks its revision for nothing more**:
  it is one consistent revision in memory, every download (an STL, a STEP, a kit) is made in the browser from it,
  and it keeps working, with the same bytes, when that revision is deleted from the server and when the visitor is
  offline. Nothing it does later can fail to load, so it never re-checks the server. The rule, from the moment the
  page becomes whole (it says when: `window.__rev.wholeAt`): no request to its revision (`/r/<digest>/`) and no
  request made by its scripts. The icon is the one exception, and a narrow one: across the whole visit the browser may
  ask for an icon at most once, at an address among the page's icon links as the server sent them (read from the HTML
  served, not from the page; the full address: origin, path and query); that one request may fall after the moment only if the browser, not a script, made it;
  and at the end of the visit the document's icon links must be exactly those served, so a script that replaces or
  adds one fails whether or not the browser fetched it. Headless Chrome asks for `/favicon.svg` a few hundred
  milliseconds before or after the moment. The main page, the 404 page and
  the licences page hand nothing over: if their stylesheet fails they stay readable, unstyled, and put the same one
  line at their top (`web/pipeline/page.py`).
- **Hardware** from the same rules as the parts (`Family.hardware`): bolts, nuts, SPAX and plugs per part.
- **Downloads:** STL (print pose, the part's own tessellation, as `src/build.ts`) and STEP per part; a **whole-wall kit**
  (zip): wall mount (wall clamp or rail), rod count, pitch and bed (the rail), the rod Ø and fits above, covers / top
  caps, and the accessories with counts (whole numbers 0 .. 50) and reach; a mount the page does not offer (frame A) is
  refused by the plan, so by the worker too. Each STL's name starts with how many to print
  (`6x-band-support.stl`); the zip has `parts-and-hardware.txt` (parts, hardware, warnings, the honesty line) and
  `kit.json`. The kit is always of the current settings: the page sends the worker the kit's settings with the rod and
  fits on screen, nothing else (no lines, sets or options), and the worker plans the kit itself (`kitPlan`, the page's
  own code), builds every set whole and runs its family's mating checks before anything is zipped: a failing check, or
  a count that is not a whole number 1 .. 250 a line, refuses the kit with the reason. The kit button is disabled,
  its reason on it, whenever the kit is off. **Every handover of bytes** (an STL, a STEP, the kit; the buttons and the
  test hooks alike) passes one gate, `handover()` in `demo/app.ts`: it refuses when the builder has stopped, a field
  holds uncommitted text or the settings are no longer those the result was asked at (then the path's own gate: the
  part's or the kit's), and it is the last step before the bytes leave, after the last await. Bytes are handed over at
  the moment the gate passes: for a button that is the synchronous `save()` right after it; for a test hook
  (`__gen.exportFile`, `__gen.kit`, which read the bytes themselves and then gate them) it is the tick the hook's
  promise resolves in, nothing asynchronous between the gate and the return. What the page's state becomes after that
  moment is after the handover, exactly like typing into a field right after a file was saved. The hooks exist for the
  tests; a visitor's downloads go through the buttons. Once the builder has stopped, nothing but a reload changes the
  page: every late message from it is dropped.
- **Honesty**, where it is read: "Not load-rated." in the page's footer and as the kit's text file's last
  line; the printer note inside Fits ("Tuned for one printer; adjust if parts print tight or loose."); the Ring holder's
  limit in its blurb, under the picker ("Holds a round item resting on the ring by a shoulder or head; grip alone is
  not proven.") and in the kit's text file.
- **No maintainer's name** anywhere a visitor can see or download: checked over every file of
  the built site and every download (page check `names`).
- **The kit's picture** (chosen from three mock-ups): a two-way switch built like the main page's hero's (radios: the keyboard works, and
  without scripts the wall shows, drawn into the page at the site's build for the default kit), **Wall** by default and
  **Contents**. Both follow the kit's settings as the fields show them, on every input event, typed text not yet
  committed included (the dowel, every fit, every kit field; `demo/kitpic.ts`, pure code, 2–3 ms
  even for the largest kit); the picture is never a promise about a download (the kit's gates and the snapshot rule are
  the same), and with a refused value, or one not yet valid, it draws nothing and says why. **Wall:** the wall these
  settings make, seen from the front and a little from the side: the dowels at their spacing (drawn broken: the kit has
  no dowel length), the wall clamps per dowel (or the rows of rail with their webs and the joints between pieces), the
  caps, and the hooks and holders on their hook clamps at example places (two per dowel, the kinds in turn; past that "+
  N more not drawn (max 2 shown per dowel)"; "Example hook positions. Dowels not included (any length)."), with the
  spacing and the width as dimensions; the width is the families' own at the
  dowel on screen (the band's width, or the rail's pieces: 402 mm at Ø18, 410 at Ø26 for five dowels at 90). The dowel
  spacing applies to both mounts: for wall clamps it sets only the picture and the width, never a file (said once, under
  the field: "For wall clamps, preview only (no file change)."; outside 62–195 mm nothing is drawn, with the reason,
  and the kit still downloads). **Contents:** each different
  part of the zip once, with its count, plain name and file name, grouped (wall mount, hook clamps, hooks and holders),
  the hardware to buy, and the totals ("74 printed parts (11 files) · 126 hardware pieces."); it replaces the plain
  file list. Its lines are the very plan the zip is made from (`kitPlan`'s lines and its text file's hardware). The
  drawings are the site's pencil (`web/pipeline/draw.py` through `web/pipeline/pencil_mesh.py`, moved from the mock-ups)
  of the generator's own STLs at Ø22 and the defaults, made once by `web/pipeline/kit_drawings.py` into `demo/kit/` (42
  files, 261 KB): each records where the dowel's axis falls in it, the sha256 of its SVG and of the geometry of every
  STL it was drawn from, so a swapped or stale drawing fails `kit-drawings-fresh`; where a size differs from the
  drawing a few words say so.
- **Wall mounts per dowel**: the kit asks how many wall clamps each dowel gets (with the rail: rows of rail),
  default 3, 2 to 5, "2 to 5: ends plus max 730 mm spacing (3 for a 1.5 m dowel)." From the project's own rule
  for supports along a rod (the top-level README, options B and C: three clamps on its 1500 mm rods at z 20 / 750 /
  1480, the middle 730 mm from the top; the main page's hero variants put 4 on a 2 m rod and 5 on a whole 2.4 m OBI
  rod, the longest the buying list has; fewer than 2 would not hold a dowel at both ends). Every count follows it: the
  zip's files and the counts in their names, the hardware, the text file, `kit.json` (`perDowel`), Contents and its
  totals, the rows drawn in Wall; the caps stay one a dowel; outside 2 to 5 the kit is refused with the reason; the
  field is a kit field like the others under the delivery rules (typed text counts as an edit, the snapshot holds it).
- **Words**: the generator says "dowel", not "rod", in everything a visitor can see or download (labels,
  hints, warnings, refusals, the kit's text file, `kit.json`'s keys `dowel`, `dowels`, `perDowel`, `spacing`, the file
  names `...-dowel22.stl` and `dowel-wall-kit-band-5-dowels-d22.zip`); code identifiers stay. Every text the worker can
  send is said in the page's words where it arrives (app.ts `onMessage`): a kit's progress is data, never text (the part's
  label, which the page says by its plain name, `texts.ts` `kitProgressText`: "Building 1/14: Left rail piece (2
  dowels)", "Back half"; the worker's own "Rail piece E2K (2 rods)" and "Rear saddle" were once on
  screen while a kit was made), and an error or a check's name goes through `texts.ts` `plainWords` (dowel for rod,
  dowel spacing for pitch, the rail pieces and the hook clamp's halves by their plain names). Every refusal ends
  with its reason (`texts.ts` `REASONS`, the families' own reasons in plain words).

`sh page.sh`, `sh page-values.sh` and `sh page-kit.sh` (headless Chrome, `demo/smoke.mjs`, a free port, never 8765; after check.sh,
check-rail.sh and check-accessories.sh, whose out/ they compare with: a missing or failed build.json stops them at once
with that advice): every product builds at its defaults with the
Node build's volumes (within 1e-6) and its mating checks, a screenshot of each product (`out/generator-*.png`); the
band's STL downloads are build.ts's triangles, a STEP is a STEP; one non-default value per parameter rebuilds (the 1"
preset equals the sweep's Ø25.4 row, a J at reach 45 is `hook-j-deep`'s volume, rail rods / pitch / bed, ring item diameter /
bore / mouth, each fit: the rail key now through the rail's pieces, since its coupon is no longer offered); refusals
show their reason and build nothing; warnings show; a kit zip (two rods, a J hook, a
Ring holder) has the expected file list, valid STLs and the hardware counts; injected failures trip the guards; an invalid value (dovetail -2, an empty reach, grip 9) refuses with no download or kit left
on and no page error, a failed mating check blocks every download and the export path and is named, a kit of 1.5 /
-1 / 51 hooks is refused by the page and 1.5 by the worker itself, a band kit whose mating checks fail is refused;
(group `ui3`) after the slider moves Ø22 -> Ø25.4 the kit button's zip has kit.json's rod
and fits equal to the visible ones and `d25.4` in its name, then a changed fit is in kit.json too; right after the
slider's input event (busy still false) and while a fit is typed, no download or kit is on and the export hook
refuses; the page has no kit-lines hook, kit settings carrying `mating: false` / `global: false` / `options` are still
checked (band at grip 0.0001: refused by its mating checks), and the kit button is disabled while the kit is off;
(group `ui4`, in page.sh) a kit that finishes while grip 9 is typed (not committed) is
not handed over and leaves the edit in place (the export and kit hooks still refuse, 9 still in the focused field); an
STL asked at Ø22 and overtaken by the slider (and the hook's, the other way) is refused, never saved as
`band-cap-rod25.4.stl` with the Ø22 bytes; and for any setting changed under a request (a preset, a committed fit, a
fit typed in, a kit count, the product; under a kit: the slider, a count, the rod count typed in) the button's file
and the hook's bytes are refused with the reason or are those of the settings on screen (name, bytes, kit.json).
Every check runs against the page as the site serves it (`/generator/`). Group `site` (in page.sh): **the
site's look**: only the site's two stylesheets (`assets/site.css`, `generator/gen.css`, from the revision folder), only the site's two fonts (every element with text),
no request to another host (the two stylesheets from the revision folder), every element's colours grey, the preview's pixels graphite on paper (channel spread 0),
gen.css without a font, import, URL or colour of its own, no "Fig." label, the main page's header and footer; **never
overriding scrolling**: nothing pinned, no smooth scroll, the only wheel listeners the preview's own, a plain wheel
over the preview scrolls the page and leaves the camera, Ctrl + wheel zooms it, a drag turns it; **touch** (a 390 px
touch phone, real touch events through CDP): a vertical swipe over the preview scrolls the page and leaves the camera
exactly where it was, a sideways swipe turns it and leaves the page, a pinch zooms it; **the layout** at 344 / 360 /
390 / 430 / 712 / 1024 / 1440 px, the generator page built with a warning showing and the main page: no horizontal
overflow, nothing past the edges, text >= 12 px, the preview at least 280 px, the header on one line from 360 px, the
rod field showing 22.225, 19.05, 25.4 and 22 unclipped; **the way in**: the main page's header, section and footer
link the generator, its link reaches `/generator/` and the generator starts, no dead link on either page (`#`, or an
in-page link without its target), the generator page's header marks it as the page, every local file either page
asks for is there. Negatives, each caught by the same collectors: a CDN stylesheet (aborted, never fetched), an inline
style with a foreign font and a red, a "Fig. 1" label, a capture wheel listener on the window that stops the scroll,
the preview made sticky, a touch handler that moves the view on any touch move, touch-action none, a 2000 px element,
a long header item, a 2.5ch rod field, the main page's link broken, a placeholder `#` link.

**`loading`** (page.sh): a product picked with a real
click: the parts of the product before are gone from the first frame and the loader shows within 100 ms
(`LOADING_MS`); while it is made the part in hand is marked in the table and the parts come faint under the veil;
once built the loader is gone and the drawing in full ink; the parts table, the hardware, the first download button
and the kit button stay where they were; a setting of the same product marks every part on screen at once and the new
shapes replace them; the Wall clamp picked while the U holder is being made shows at once and is made; with reduced
motion the card has no animation and no transition and its step in hand keeps its bar and "working" tag. Negatives:
the loader hidden, the loader left after the build, a block pushed in above the table, and motion allowed (the
collector sees the ribbon, the strokes, the frame and the step in hand move). **`loader-steady`** (page.sh):
the viewer's classes watched at every change (a flash shorter than a frame is seen too): a result from the cache shows
no veil and no card at any moment; the dowel slider dragged over 16 steps and built opens the veil once and the card
at most once; negative: every delay set to 0 makes the cached result flash the card. **`loader-drag`** and
**`loader-long-typing`** (page.sh, group `loader`): from the first change, every class change of the
viewer and every frame until the build is done: the veil within 100 ms, no part from before drawn in full ink after
that, the veil on once and the card at most once, nothing left at the end; for the dowel slider dragged 40 steps 16 ms
apart (60 Hz), 80 steps 8 ms apart and 16 steps 50 ms apart, dragged with the mouse for 4 s, 24.5 typed into the dowel
field a key every 16 ms and Enter, and the up arrow held there (30 steps 16 ms apart); negatives: the veil's timer
restarted at every change (the bug) is caught on the 16 ms drag (the veil after about 770 ms, the parts before current
until then) and on the arrow key. **`texts`**
(page-values.sh): what a visitor reads (the text, closed details, titles, alt text, labels, the page title and
description) on every product, five warnings, six refusals, a failing check, a value being typed, the kit made and
refused, and the kit's text file holds no project word (mating, sweep, parity, XOR, CAD, datum, snapshot, kernel,
OCCT, family, specimen, coupon, calibration, qualified, option A/B/C, Rail C, Frame A, saddle, pitch, a rail piece's
code), no "rod" (nor in `kit.json`'s keys), no maintainer's name, no "!" and no "below 35" / "below Ø35" (the
Ring holder's boundary said as a limit of the item; it also reads the Ring holder at Ø23, its four fixed fields' and
two item hints, and `ring-small-kit` runs the same collector over a Ø23 kit's text file); negatives: such words put
into the page and the kit text, and the old "set by item Ø below 35" as a field hint and "Not print-tested below Ø35."
in the kit. **`progress-labels`** and **`texts-live-make`**, **`texts-live-kit`**, **`texts-live-negative`** (page-kit.sh, group `live`; three checks, the same scenes and negative, because as one they took up to 28.9 s under load): every
part label a kit's progress can carry (every part of every whole set of 813 kits: both mounts at six dowels, every rail
layout of 1 to 10 dowels at ten spacings on eight beds, every hook at three reaches) and every part name of 842 plans
(the loader and the table), as the page says them: no project word, no "rod" (negative: the library's own labels);
every text the kit's status, the loader and the parts table show, at every change and every frame, while a rail and a
hook clamp are made at a new dowel (Ø23.65, `texts-live-make`), and while a rail kit with a J hook is made at it
(`texts-live-kit`) (negative, `texts-live-negative`: a raw label on screen for 40 ms is caught by the same collector).
**`copy-rules`** (page-kit.sh, group `live2` with the stopped-builder checks, the wording rules): the Ring holder's limit
("…resting on the ring by a shoulder or head; grip alone is not proven.") in its blurb, visible in the very task that
picks it, within 60 px under the picker at 1440 and 360 px, and in the kit's text file with "Not load-rated."; the
spacing's note ("no file change") for wall clamps and none for the rail; no empty box (a displayed paragraph, list or
heading with nothing in it) on any product at 1440 and 360 px, the three live status lines aside; a part that failed
leaves its set's buttons saying "fit not checked: a part failed", and once the builder has stopped a changed setting
leaves them, the kit, the status and the card saying so (not "rebuilding"); negatives: the limit dropped from the blurb
or the text file, an empty paragraph put in. **`names`** (page.sh, group `site`): no maintainer's name, no login name, no home folder of this machine
and no absolute home path (`/Users/<name>/`, `/home/<name>/`; only the wasm's own virtual `/home/web_user` is allowed)
in any file of the built site (95 files: pages, styles, scripts, the wasm, fonts, drawings, favicons, the licence texts) or any download (a kit
zip's name, every entry's name and bytes, an STL and a STEP with their names); and the site built again from a copy of
the generator in a temporary folder, from another working directory, is byte for byte the same (esbuild's module-path comments
carried the dependency cache's path; the build strips them and resolves from the generator folder); negatives: the name in a page, a zip entry's name, a STEP header, a module path from another home,
a `/home` path, this machine's home folder. **`kit-*`** (page-kit.sh, group `kitpic`): every part and every hardware item any kit can hold
(every rod 18–26 by 0.25 and both mounts, every rail of 1–10 rods at 4 pitches and 3 beds) has its drawing in the built
site, and the largest kit's Contents loads all of them (negatives: a part, a bolt and a file without one); Contents is
exactly the zip's STL files and counts, its text file's hardware and the totals, for both example kits (a band wall and a rail wall)
(negatives: a count changed, a kind of hardware left out); Wall draws n rods, measured from where their drawings were
placed, the pitch apart on screen, 3 wall clamps a rod, the width's label and line, the hooks drawn and the "more" and
"Example hook positions" notes, for six kits from 1 rod to the largest, and nothing for a spacing of 40 mm or 1.5 hooks, with the
reason (negatives: a rod moved 3 px, a wrong width, no notes); the switch shows Wall first, Contents on a click, Wall
again with the arrow key, and the wall without scripts (negative: both views shown); nothing overflows at 344 .. 1440 px
in either view at the largest counts (negative: the wall 2000 px wide); the wall's width at Ø18, 19.05, 25.4 and 26 for
both mounts, the expectation computed in the check from the families' own numbers (negative: Ø22's 406 mm shown at
Ø26). **`kit-drawings-fresh`**: every drawing is the one recorded for it and was drawn from the part the generator
builds now (negatives: the cap's drawing in the U holder's place, the U holder changed since). **`kit-per-dowel`**
(page-kit.sh, group `answers`): 4 wall clamps per dowel on 2 dowels gives `8x-band-support.stl` and the rest,
`perDowel` 4, the list's mount line and hardware (8 screws, 16 M4 x 20), Contents equal to the zip and 8 mounts drawn;
5 rows of rail on 5 dowels plan and show `5x-rail-e2k.stl` and the rest; 6 and 1 refused with the reason, the button off,
nothing drawn; negative: the wall held to 3 per dowel. **`kit-follows`**: the picture follows, without a commit, the
dowel slider and field, a fit typed in, the dowels typed 2 and 1.5 (not drawn, with the reason), the wall clamps per
dowel, the spacing and a hook count; negative: a value changed with no event leaves the picture as it was (the check
sees a stale picture). **`build-ahead`**: after the wall clamp the hook clamp is built ahead (3 parts), over every frame
of it nothing shown, no part marked, the downloads on; then Hooks take the hook clamp from the cache; the U holder
picked while it runs shows the loader within 100 ms and is made; a hidden page and one saving data do not build ahead;
negative: a strip shown during it is caught. **`ahead-input`**: 4 typed into the wall clamps per dowel while it runs
stops it after the part in hand (negative: with that stop off, all three parts finish).
**`refusal-reasons`**: 44 range refusals (dowels, rail, spacing, bed, the kit picture's spacing,
reach, every U holder and Ring holder range at both ends, every fit at both ends, the kit's counts, dowels and wall
mounts per dowel) each end with their reason; negative: a reason taken out of the table. `race-kit` also types the wall
clamps per dowel while a kit is made. The page tests of frame A and the coupons went with them (`defaults-frame-hook-clamp` is now
`defaults-hook-clamp`; `defaults-calibration`, `defaults-ring-coupon` and the ring coupon in `ring-dimensions` are
gone); every other test and negative stays, with the new words in its expectations.

## Building and deploying the site

The website, https://dowels.prepor.dev, is plain static files: the main page (`../web/`), the generator page
(`demo/`) with its two bundles and the OpenCascade wasm, and the licences page. Building it needs Node only (the
version in `../.node-version`): no Python, no FreeCAD, nothing macOS-only. Every drawing it shows is committed.

```sh
# from the project root
# once: the dependencies, from the lock file, outside the working tree (the folder is a setting)
export DOWEL_REPLICAD_DEPS=~/.cache/dowel-replicad          # the default
mkdir -p "$DOWEL_REPLICAD_DEPS"
cp generator/package.json generator/package-lock.json "$DOWEL_REPLICAD_DEPS/"
npm ci --prefix "$DOWEL_REPLICAD_DEPS"
# (sh generator/setup.sh does the same, and also makes the Python venv the parity tools need)

rm -rf dist                                  # after a change: the build writes only into a new or empty folder
npm --prefix generator run build:site        # the whole site into dist/ (no server)
sh generator/site.sh                         # or: build it and serve it on http://127.0.0.1:8770/
sh generator/site-check.sh dist              # the built site's checks (macOS, Chrome: a local gate)
```

- **The build** (`demo/serve.mjs`, `buildSite`; `--build-only --out-dir <dir>`) copies the site folder's pages and
  files (`../web/`: the main page, `404.html`, the licences page and its licence texts, `robots.txt`, `sitemap.xml`,
  `_headers`, the favicons, `assets/`), bundles the generator with esbuild, copies the wasm, fills the licences page
  from `demo/notices.mjs` and links "Open source." to the source. It prints the files, the largest ones and one
  digest (sha256 over every path and its bytes): two builds give the same bytes, from any folder, on any machine with
  the same lock file. **It never deletes, replaces or renames over anything** (`demo/serve.mjs`; `demo/sitecheck.mjs
  build` traces the real build's every call that can change a file or start a process, reads `serve.mjs` and every
  module it imports for such calls, and tries the rule on folders of its own). It makes the whole site in
  memory first; every file it then writes is an exclusive create, in a folder this run created:
  - **Into a folder you name** (`--out-dir`, default the project's `dist/`): the folder must not exist, or be an empty
    real folder, with no symbolic link anywhere on its path; never the home folder, a filesystem root, or a folder
    inside the sources or holding them (inside the project only its `dist/`). If it holds a complete build of exactly
    these bytes (checked file by file against its record), the build says so and writes nothing. Anything else there
    is refused before anything is touched: remove it yourself (`rm -r dist`) and build again. **Locally, remove
    `dist/` before building again** after a change; the workflow builds into a fresh `dist/`, then again into a
    second fresh folder, and compares the two. A build that fails half-way leaves what it wrote and names the folder.
  - **Into the dependency cache** (site.sh, demo.sh and the checks): `built/<digest>/`, named by the build's own content.
    The build is written into a fresh temporary folder beside it, then moved into place by one rename onto a name
    checked free; an existing `built/<digest>/` is checked file by file and reused (nothing written). A build stopped
    half-way leaves its temporary folder (`.<digest>.tmp-*`); the next build makes a new one. The 22 MB wasm is cloned
    where the file system can (APFS: copy on write). **`built/` only grows**: one folder for each different build,
    about 29 MB each as `du` counts them (about 6 MB of it new on disk on APFS, where the 23 MB wasm shares its blocks).
    Remove `~/.cache/dowel-replicad/built/` by hand whenever you like; the next build makes what it needs.
  - **The record**, `.dowels-site-build` in the folder, lists every file and its sha256. It is how a build is checked,
    never what anything is removed by.
- **The settings** are in `../web/site.json`: `origin` (the canonical address the tags, the sitemap and robots.txt
  use) and `source` (the repository's URL, or `""`: then "Open source." links nowhere, and a check refuses any link to
  the repository).
- **The public-site files:** a favicon drawn from the generator's hook clamp in the site's pencil (`favicon.ico` 16 /
  32 / 48 px, `favicon.svg`, 180 and 192 px PNGs) and the 1200 x 630 social preview from the hero drawing, both made by
  `../web/pipeline/site_images.py` and committed; `404.html` (served for any address the site does not have, with
  root-relative links), `robots.txt`, `sitemap.xml`, the canonical address and the social tags on both pages, all
  written by `../web/pipeline/page.py` (checked byte for byte by `page_check.py`), the generator page's by hand.
- **One revision a page**: everything a page loads that must match it (the stylesheets
  and their fonts, `site.js`, `gen.css`, `app.js`, the worker, the OpenCascade wasm, the kit drawings) is moved by the
  build into one folder named by the digest of its content, `/r/<digest>/`, with the same layout inside (so `site.css`
  finds its fonts and the worker its wasm by their relative addresses); the pages point into it, and the page's script
  finds the worker and the kit drawings next to itself. A page can never load another revision's files, and a deploy of
  other content is another folder. A generator page whose revision goes before the page is whole says one line, "This
  page didn't load completely. Reload it.", with every download off; once whole it needs nothing more from it (section
  "The generator page"). Stable names: the pages,
  the favicons, robots.txt, the sitemap, the licence texts, the social preview, and the main page's drawings (an image
  is complete in itself: a newer drawing in an older page breaks nothing, and a stable name is never gone).
- **Caching** (`../web/_headers`, Cloudflare Pages): `/r/*` a year, immutable; everything else `no-cache` (asked again
  each visit, a 304 while unchanged). The check refuses a long cache for any file whose name does not change with its
  content, and a revision folder whose name is not the digest of its content.
- **Third-party notices:** `demo/notices.mjs` lists everything the site ships from others (OpenCascade and the
  Emscripten runtime and libraries linked into its wasm, replicad with what its build carries, three.js, the fonts)
  with its licence, copyright, source and complete licence text. The build refuses to finish when the list and what
  it built disagree; the licences page (`/licences/`) and `../THIRD_PARTY_NOTICES.md` (`node --import ./deps.mjs
  demo/notices.mjs --write`) are written from it.

**The checks on the built folder** (`sh site-check.sh [<folder>]`, each stage <= 30 s, each with negatives): the
build never deleting or overwriting (`demo/sitecheck.mjs build`: the real build, `buildSite` into a new folder with a
cache build of its own and then again, run in a child in which every export of `node:fs`, `node:fs/promises`,
`node:child_process` and `worker_threads`, and every method of the FileHandles it opens, is wrapped before its modules
load; every call is recorded but the ones on a short list that only read (a stat, a read, a listing, an existence or
access test, a real path, an open, a close, a read stream), and those only with arguments that only read: the ones
that take a flag or options that can make them create, truncate or write (`readFile` in its three forms, the three
opens, `createReadStream`, a read stream constructed) pass with the flag absent or exactly a read flag (`r`, `rs`,
`O_RDONLY`), and a stream without a file system of its own. So a function Node adds later is recorded by default, and
`readFileSync(f, { flag: 'w+' })` is recorded. What a recorded call does itself (the opens of a `writeFileSync`) is its
own; a call made while an allowed read runs (in Node's code, or in a getter of its options) is judged by itself. Each
recorded call must make a folder of this run's, make a temporary folder in the cache, write as an exclusive create or
copy exclusively into a folder this run made, or be the one rename of this run's temporary folder onto a free
`built/<digest>` name, every place judged by its real path (a/../b is b); the one process allowed is esbuild's
binary at its real path in the dependency folder, started once, without a shell, with its service's arguments (it
bundles with `write: false`; its own file calls, as native code, the trace cannot see); no worker thread runs; any
other call fails. Negatives, each a copy of the code with one module changed: an imported module overwriting a file
outside the output, deleting one, an append, a write through `node:fs/promises`, a write stream, a spawned `rm`, a
FileHandle's `chmod` after an open for reading, the callback form of `lutimes`, a disposable temporary folder removed,
a `Utf8Stream`, `readFileSync`, the callback `readFile` and the promise `readFile` with flag `w+`, a read stream with
flag `w+`, an `a+` open, a write made in a getter of an allowed read's options, a write to `<this run's
folder>/../<name>` (that one runs the build; the others load its modules, where their change runs); the allow-list's
arguments name by name in one traced child: 16 writing variants recorded, and `execFile` in the promise form
`util.promisify` takes from it (a property of the function, unwrapped: recorded where every asynchronous process
start goes, `ChildProcess`'s `spawn`), 5 sets of read-only ones unrecorded with
their files unchanged; and, judged on the same trace changed: esbuild through a shell, a binary of that name
elsewhere, its service started twice. Then `serve.mjs` read by its own rule and every module it imports read for
such calls beyond the known ones the build never reaches, negatives: each kind added; then in folders of its own: someone else's non-empty folder refused byte for byte untouched, a link at
any level refused, a file saved into the output while the build runs and one saved over a built file left alone with
the build failed, a second build writing nothing, a changed input giving a new `built/<digest>/`, a build killed
half-way leaving its temporary folder and the next build working); the build-only command twice into two new folders
(the same bytes) and site.sh's build and server (the same bytes, served as they are, 404.html for a missing page);
site.sh on a dependency folder holding only `node_modules` (`demo/sitecheck.mjs fresh`: it makes `built/<digest>/` and
serves; negative: the build not making its cache folder); every local address of every page resolves to a file of the folder, and nothing loads from
another host (`../web/links.mjs --root`: outside links only where approved, the source and the notices' sources); no
name, login or home path in any built file (`demo/names.mjs --root`); no file over 25 MiB and fewer than 20,000 files;
the 404 page, the favicons, robots.txt, the sitemap and the preview picture there, the tags absolute on the origin;
`_headers`; the source link; the notices against the bundles (`demo/sitecheck.mjs static`); the generator page of the
folder builds the wall clamp in headless Chrome, served from its root (`demo/sitecheck.mjs browser`, the page checks
`defaults-band` and `site-link` with `demo/smoke.mjs --site`; negative: the folder without its wasm); the
revision (one folder named by its content holds every script, worker, wasm, stylesheet and font; negatives: a
stable-name copy, a misnamed folder, a page loading a stable name); a deploy racing a page (`demo/sitecheck.mjs race`: revision
A's page while B lands at its worker, at its wasm, and as it fetches its kit drawings: never a file of B, the one line
with downloads off and no raw error; with A's files kept A's page works; negative: another wasm under the old name, the
race stable names allowed, is caught as a raw error); the page failing closed (`demo/sitecheck.mjs gone`: each
stylesheet, a font, `app.js`, the worker, the wasm, a wall drawing and a contents drawing made to disappear on its own,
the others cached, before the page is whole: each ends in the one line with every control off and nothing handed over
through the buttons or the test hooks; the main page's stylesheet gone: its line; negatives: the page failing open as
it once did (the kit button on in the HTML; the stylesheets and fonts gone with the page's own checks off), and the
main page without its line); the page once whole (`demo/sitecheck.mjs whole --part 1` and `--part 2`, two stages,
each with the server up, the revision deleted from the server once whole, and the browser offline once whole, at once:
part 1 the wall clamp, the rail, the hook clamp, the hooks and the Ring holder picked, built and exported, a part saved
through its button; part 2 the U holder, a part and a kit saved through their buttons, both kit views shown for
the four kits that between them show every drawing a kit can show. Every request is recorded from navigation with
Chrome's time, cache hits and the worker's included, and counted from the moment the page says it became whole, its
clock mapped onto Chrome's by the document's request timing: none to the revision and none by a script after it; the
icon once in the visit, at a link of the page as served, the document's icon links at the end those served; the same
bytes in all three. Negatives, in part 1: the page fetching a
drawing in the same task it becomes whole, caught (within 0.1 ms of that moment), which a count started when the check sees
whole misses;
the page showing its drawings from the network as it did before, its revision deleted: its late requests and the
drawings that do not show caught; a script replacing the icon links after whole, the browser asking for the icon twice
(the links taken out and put back), an icon link added by a script before whole, a query added to the icon links before
the app starts); and the
OpenCascade notice's replacement steps, run as published from a copy of the project with a changed wasm, end in a
built site that ships it and says so (`demo/sitecheck.mjs replace`; negative: the replaced wasm with the notice not
updated is refused).

**The deploy workflow** (`../.github/workflows/deploy.yml`, GitHub Actions): on every push to `main`, every pull
request and every manual run, it sets up Node from `.node-version`, runs `../check-public.mjs` (what the repository
publishes), installs from the lock file, typechecks, builds
`dist/`, builds it again and compares, and runs the checks that need neither FreeCAD nor a Mac: links, names (the
built files only), and `demo/sitecheck.mjs static`. Only a push to `main` or a manual run on `main` deploys `dist/` to
Cloudflare Pages (project `prepor-dev-dowels`, domain `dowels.prepor.dev`), in a job of its own that runs nothing from
the repository; pull requests never deploy and never see the secrets. It needs two repository secrets:
`CLOUDFLARE_API_TOKEN` (a token that may deploy to Cloudflare Pages) and `CLOUDFLARE_ACCOUNT_ID`. The Pages project,
its custom domain and the DNS record are made once by hand. The timed check scripts stay local gates: their 30 s
limits are tuned for the workshop Mac, and the full `names` check (in page.sh: every download, in Chrome) is not in
the workflow, so run page.sh before a push.

**A content security policy** (none is set now: `../web/_headers` sends only `nosniff` and the referrer policy). The
pages need no event-handler attributes (no `onload` / `onerror`: the generator page's head listens on the document's
capture phase, and so does the main pages' stylesheet line), so a strict policy needs no `'unsafe-hashes'`. It would
have to allow the pages' inline scripts, by their hashes in `script-src` (`'sha256-...'`, which the build could
compute): the generator page's two in its head (the load recorder, the worker start), the stylesheet line before the
stylesheet of the main page, the 404 page and the licences page, and the main page's fade-in script (its second
inline script). The generator's worker is a module script from the same origin, and the policy that covers it needs
both `'wasm-unsafe-eval'` (the wasm) and JavaScript's `'unsafe-eval'`: the OpenCascade loader bundled into it builds
its bindings with `new Function`. No policy is set here.

## Adding a family

1. `src/families/<name>/params.ts`: a `<name>Params(D, fits)` returning every number, built on `rodFrame(D)`, tagged
   with its rule; no geometry imports (constants come from `src/lib/features/constants.ts`).
2. `parts.ts`: one builder per part, in the FreeCAD script's order of operations, from the shared features. Keep
   FreeCAD's lengths as it computes them (`entry + 0.5 - (mouth - 1)`), so the solids match exactly.
3. `index.ts`: the `Family` (see `src/lib/family.ts`): per part the print rotation, the FreeCAD tessellation, a volume
   sanity range, the FreeCAD STEP/STL/manifest and the parity kind (`prismatic`, or `swept` with the 0.02 mm of [The rules](#the-rules) /
   0.1 % tolerance); the offered rod range, the rule breakpoints, the mating checks (use `src/lib/mating.ts`), at least
   one broken variant per rule that must fail its check, the datums the probes need, notes (bolt length, sizes).
   A shared feature can be parity-checked inside its FreeCAD part with `feature: true` and a `freecad.clip` box.
   Parameters beyond the rod (rail C is the example): `params(D, fits, options)`, `partsFor(p)` when the part set
   depends on them, `sweep.variants(mode)` (per-rod options; `rods` on a variant runs it at those rods only: a worst
   case) and `sweep.rods(mode)`; `negatives[].options`. A coupon plate of separate specimens: `solids: n`. A FreeCAD
   source that posed its STL on the minimum corner (scripts/build.py): `pose: 'corner'`. Also: `fits` on a
   sweep variant or a negative (the accepted fits' ends), `offeredFor(fits)` when the rod range depends on a fit,
   `hardware(p, code)` (the page's hardware list and the kit), `innerShells` (sealed cavities), `printBudget: 'summed'`
   (a swept part whose FreeCAD print is meshed at its own deflection), and `sweep.prepare(rod, stage)` with
   `sweep.stages.waves` for a part too slow for one worker (each stage in its own worker, in the build and the sweep,
   its result in `runCache.dir`; the part reads it there and builds itself where there is none: the page).
4. One line in `src/families/index.ts`; `parity/dims_<id>.py` with `DIMS` (per part a probe function) and `EXPECT`
   (design values; optionally `SWEPT_XOR`, `FUZZY_XOR`, `NEGATIVES`: see brep.py); add the family to the loops in
   `parity.sh` and `parity-mesh.sh`, a build and a sweep stage to a check script, and a product to `demo/catalog.ts`.
5. Run the check scripts, `sh page.sh`, `sh parity.sh` and `sh parity-mesh.sh`; then `src/sweep.ts --family <id>
   --explore` for the range.

Features a new family can reuse are in the library: the hook tongue and captive M3 nut (parity-checked against
hook-j), the receiver, the M4 nut pocket at any grip (the nut-pocket coupon), the band support builder (rail C fuses
it), the support-free outline, the rod frame (frame A's numbers derive from it too).
Anything else belongs in the shared library too: families never fork its geometry.

## Gotchas found (replicad 1.2.0 / replicad-opencascadejs 1.1.0)

- **A node crash under memory pressure (2026-11-01).** The accessories sweep (`src/sweep.ts`, 36 worker threads, each
  then compiling the 23 MB OCCT wasm itself) died 3 s in with SIGILL: `EXC_ARM_UNDEFINED` on the instruction word
  0xd2800650 (a valid `movz x16, #50`) inside JIT-compiled wasm on a worker thread, with the machine's 30 GB swap
  nearly full from other work: a V8 wasm-JIT failure under memory pressure, not a geometry fault, and not seen again.
  It can't make a gate pass (the whole process dies by a signal: `lib.sh` reports "killed by signal 4" and FAILS); it
  can fail one flakily. Since then a sweep compiles the wasm once and hands the module to its workers (their code
  shared: one compile instead of 36, the accessories sweep 31 -> 14 s), and `lib.sh`'s watchdog stops a stage that
  hangs (120 s, --full 3600) and FAILS it.

- **Fragile booleans.** The wood-grip ribs' equal-radius crossings need a fuzzy fuse (`fuzzyFuseAll`, 1e-5): the plain
  fuse loses the tori at some rods (Ø16.5: -203 mm³, Ø22.225: -239). The refined fuse of the hook front's disc with its
  foot (coincident cylinder faces) returns an invalid solid (48186.97 instead of 47868.59 mm³), so the front extrudes
  the outline, which is the same solid.
- **Volumes.** OCCT's default volume integral is up to ~0.2 mm³ off on the ribs' trimmed torus faces (Ø25: +0.194);
  `preciseVolume` (adaptive, 1e-4) gives the analytic value. FreeCAD shows the same noise: its stored FCStd shapes and
  its STEP files differ by up to 0.036 mm³ in `Volume` for the same solid (XOR 0). Compare solids by XOR, not volume.
- `translate`, `rotate`, `mirror` delete their receiver: clone first (`moved()`). Booleans keep their operands.
- `blobSTL` keeps zero-area triangles at cone apexes: use `src/lib/stl.ts`. No cone or torus maker: `coneY`/`coneZ`
  revolve, `torus` is raw OCCT.

## Found in the FreeCAD model (reported, not fixed; parity kept)

- The band cap's rib "45-deg lead-in" misses the ribs (known since the first replicad experiment).
- The hook clamp's cover plugs leave exactly 1.1 mm to the M4 x 30 heads at Ø22 (accessories_check.py asks exactly
  that), the band cover's >= 3.0 (wall_clamp_check.py). The plug profile is shared, but the two covers sit on different
  fronts with different bolts: two assemblies with their own rule, not an inconsistency.
- The hook clamp's M4 x 30 engages only 3.05 mm of the nut at the -0.65 length tolerance at Ø22 (above).
- `scripts/params.py`: stale comments, the values are right and consistent with the solids: `END_HOLE_Z  # -19` is
  -24 (END_EDGE_DIST is 21, was 16), `END_FREE_Z  # -37.5` is -42.5, the bottom row's `HOLE_Z  # 16` is 21 and its
  free face `# 34.5` is 39.5 (the top row's 1484 / 1465.5 are right).
- `scripts/build.py` poses each print STL on the rotated shape's `BoundBox`, which OCCT computes loosely for revolved
  and coned faces: `print/cuff.stl` sits 1.11 mm off the corner in x and y (dot 0.0007, ring 0). Harmless (slicers place
  parts), but not the intended corner; the generator uses the optimal box.
- `cad/rail-clamp` key coupon: 0 / -0.05 / -0.10 and a ribbed 0, i.e. 0.05 steps over 0.10. AGENTS.md now asks a fit
  coupon for >= 0.2 steps over >= 0.8, skewed tight. Kept for parity (the variants are in `railParams`); Andrey's call.
- Frame A at other rods (generator rules, not FreeCAD bugs): a fixed 18 mm spine is as wide as a Ø18 rod and its middle
  support falls apart into 3 solids (the cradle cuts through its sides); the SPAX 5 x 70 ends 45.5–48.5 into the Ø6 x 50
  wall hole below Ø21.5 (PP wants <= 45): the generator's spine is D - 4 and its screw 5 x 60 there.
- `cad/accessories/*.step` are dated 2026-10-30, `accessories.FCStd` and the print STLs 2026-10-31. The solids
  are the same (FCStd shape vs STEP: XOR 0 for clamp-rear, clamp-front and cover), but FreeCAD's `Volume` of the two
  differs by up to 0.036 mm³ (clamp-front 28471.2258 vs 28471.2614): integration noise, not geometry.

## Timings

Apple M5 Pro (18 cores: 6 performance, 12 efficiency), usually shared with other jobs, so every number carries its
load. On 2026-11-28 (load 6 .. 28, one script after another, all ALL PASS; peak memory of the whole process tree
where the script measures it): `check.sh` 20.5 s (1.9 GB), `check-rail.sh` 14.9 s (slowest stage 5.4 s),
`check-accessories.sh` 28.8 s (7.6 s), `check-u-holder.sh` 47.1 s (slowest check 10.2 s), `check-ring-holder.sh`
49.8 s (10.1 s), `parity.sh` 21.9 s (6.7 s), `page.sh` 63.0 s (20.6 s, 3.8 GB), `page-values.sh` 78.9 s (21.0 s,
4.5 GB), `page-kit.sh` 64.2 s (18.0 s, 3.6 GB), `site-check.sh` 53.2 s (17.7 s), `../web/check.sh` 26.4 s (8.4 s).
On 2026-11-29 (load 9 .. 31): `check.sh` 25.6 s (out_check 0.2 s; in a plain copy with no `.git` and a fresh dependency
folder 30.7 s), `page.sh` 61.5 s (19.2 s, 3.8 GB), `page-values.sh` 65.7 s (18.1 s, 4.5 GB), `page-kit.sh` 68.6 s
(20.7 s, 3.6 GB), `site-check.sh` 71.8 s (17.6 s; the whole check in two stages, 11.3 and 12.4 s), `parity.sh` 19.8 s
(6.4 s), `../web/check.sh` 25.4 s (8.3 s), `../check-public.sh` 1.1 s; `../check-full.sh` 39 jobs in 1998.5 s, the
largest process tree 5.20 GB (`check-accessories.sh --full`).
The kit drawings (`web/pipeline/kit_drawings.py`, a build step) take 13–17 s and 1.9 GB. At load 200 and more the CPU-heavy stages vary 2–3x from minute to minute: their 30 s holds with room up to
about load 150, and only just above 200. The harness is built for a loaded machine: one sweep worker a job (up to twice the cores), one build
process a part, shapes one stage checked reused by the next (shapeCache.ts), the B-rep XOR from one general fuse in
parallel slabs, FreeCAD's side cached by input hash, the mesh comparison in parallel tasks.

B-rep parity runs at most four part/control workers (`parity/brep.py` WORKERS), and each part runs all its mesh/probe/XOR helpers at once, up to nine (HELPERS): the historical ring
coupon's six fuzzy cuts (each ring's two cuts in two processes, the same booleans and the same volumes) no longer
queue behind its meshes, so its part is 4.6 s warm instead of 6.3-7.0 s and the accessories stage 8-10 s at load
30-45 (it failed once at 30.8 s at load 85-92). Peak process-tree memory: accessories 2.9 GB cold, rail 3.1 GB.
OCCT uses one thread per process (`scripts/check_runtime.py`; 8 threads saved 5 % on the U audit, so it stays).

Mesh parity memory (parity-mesh.sh / parity-mesh-accessories.sh once peaked at 9.2 / 11.7 GB over the
process tree against the 6 GB rule, `/usr/bin/time -l` 1.9 / 2.4 GB for the largest process). `parity/mesh.py` asks
trimesh's closest_point QUERY_BATCH = 500 points at a time: a point's distance is its own, so every distance is the
same (3346 recorded values compared equal), but closest_point builds all its points' candidate triangles at once,
and on long sliver triangles that was 2.2 GB for one print direction of the Ring holder (0.5 GB batched). At most
WORKERS = 8 task processes (was cores − 2 = 16); each task's peak memory is in the report (tasks[].peak_rss_mb). After:
3.0 / 4.1 GB peaks (`/usr/bin/time -l` 0.56 / 0.77 GB), the slowest stage 20.9 s at load 88 .. 129.

## Generic holder dimensions

The canonical part IDs are `u-holder`, `ring-holder`, `ring-coupon` (the historical three-slice print), and
`calibration-ring` (the current six-specimen calibration). There are no compatibility aliases. The default
U and Ring solids retain the existing geometry. Dimensions are millimetres and use the fixed clamp interface.

| U holder control | Default | Offered range | Limiting screen |
|---|---:|---|---|
| Pocket width | 70 | 40–90 | rear box bending, arm spreading and cavity geometry |
| Mouth gap | 40 | 10–60; also ≤ pocket width − 18.5 | R6 pocket corners and rounded retaining lips |
| Pocket depth | 100 | 40–100 | front-load bending, sag and clamp moment |
| Stand-off | 4.7 | 4.7–14.7 | cover removal at the minimum; neck bending and clamp moment |
| Height | 15 | 15–25; also ≥ 15 + (pocket width − 70)/10 | sealed cavity roofs, stiffness, bed and removal envelope; arm spreading (a 90 mm pocket needs 17) |

Reach is displayed as `standOff + 12 + pocketDepth + 6.5`, 123.2 at the defaults. Structural wall thicknesses,
rounds, taper and cavity skins stay fixed. Generic screens apply 1.2 kg either at the front or distributed over
four contact strips fitting the chosen pocket, with a 30° neck wedge and zero friction. Shallower neck slopes
are outside that assumption. The original racket cases and comparison with the printed historical part stay
as default regressions. These are mechanical screens, not tested load ratings.

**Spreading limit.** A non-default U holder may open no more
than the qualified default does under the same generic front load, within the FE's own mesh variation: d70 ≤ 4.9545
and d40 ≤ 6.2183 mm (`holder_check.py`: SPREAD_DEFAULT, u-default's own 4.944639 / 6.205915 on its production mesh,
plus MESH_TOL 0.2 %; u-default must reproduce SPREAD_DEFAULT within MESH_TOL). The tolerance is measured, not chosen:
`fe_mesh_noise.py` meshes one geometry 16 times with gmsh's Mesh.RandomSeed 1..16 (the same algorithm and element
size; seed 1 is the production mesh) and solves each: d40 / d70 range 0.083 / 0.100 % on u-default, 0.100 / 0.122 % on
u-standoff-12.7, 0.106 / 0.127 % on u-standoff-13.7, 0.178 / 0.117 % on u-wide-long (`fe_mesh_noise.py`,
402 s); two parts whose
spreading differs by less than that cannot be told apart by this model, so the limit is the default's value plus the
widest range, rounded up to 0.2 %. An earlier limit (the default's value rounded up 0.01 mm, a 0.004 mm margin)
was inside that variation: 70 / 40 / 100 / 13.7 / 15, an offered holder, measured d40 6.210051 > 6.21. It now
passes, and the first step past the offered region still fails: `u-beyond-step-height` (72 / 40 / 100 / 14.7 at
height 15, the rule wants 15.2: d70 4.999) and `u-beyond-deep` (the default 1 mm deeper: d70 5.081), beside
`u-beyond-wide-low` (90 / 60 / 100 / 14.7 / 15: 5.450). **The offered region, swept** (`sh check-u-holder.sh --full`:
167 points, the default gate's specimens beside them; summarised by `u_sweep_summary.py`): at depth
100 and each width's smallest offered height, widths 40 / 55 / 65 / 71 / 72.5 / 75 / 80 / 85 / 90 with stand-off 4.7 /
9.7 / 13.7 / 14.7 and mouth smallest / middle / largest, a 13 x 4 stand-off x mouth grid at width 70, and shallower or
taller interiors at widths 70 and 90: every point passes. The least margin is at width 70 (70 / 40 / 100 / 12.7 / 15:
d40 6.2109, 0.0074 mm under the limit; d70 4.9496, 0.0049 under), where the 52 stand-off x mouth points span d40
6.2044 .. 6.2109 (0.10 %, the mesh variation itself); width 71 leaves 0.018 / 0.011 mm, 65 and 75 more than 0.03, the
interiors (depth 70 / 85, height +1 / +3) at most 5.84. The two least-margin points, 70 / 40 / 100 / 12.7 / 15 and
70 / 40 / 100 / 13.7 / 15, are default-gate specimens (`u-standoff-12.7`, `u-standoff-13.7`). The offered region
is unchanged by the tolerance. Probed by FE (generic front load): spreading follows the pocket
width, depth and height only (the mouth gap and stand-off change it by under 0.01 mm); at depth 100 and height 15 a
pocket of 60 / 70 / 80 / 90 mm opens its mouth 5.91 / 6.21 / 6.50 / 6.79 mm. **Range change:** a pocket wider than
70 mm needs a height of at least 15 + (width − 70)/10 mm (17 at 90; at 90 / 100 / 17 it opens 6.04 mm, at 80 / 16
6.12, at 71 / 15.1 6.20). The former u-wide-long case (90 / 60 / 100 / 14.7 / 15, mouth 6.79 mm) is now the negative
`u-beyond-wide-low`, built past the range by the same construction (`uHolderSolid`) and required to fail the generic
screen; u-wide-long is the new boundary at height 17.

| Ring holder control | Default | Offered range | Limiting screen |
|---|---:|---|---|
| Item diameter D | 35.1 | **23–40** | frictionless retention at Ø23 (8.30 N, limit 8); snap / held strain, push, retention and hanging-load bending over the range |
| Reach to item axis | 53.2 | Ø35–40: geometry minimum to `53.2 − 1.5 × max(0, D − 38)`; **below Ø35: the rule's, fixed** | cover/neck clearance; sag and clamp moment |
| Ring height | 37 | Ø35–40: `34 + 0.6 × (D − 35)` to 37; **below Ø35: the rule's, fixed** | hanging-load torsion and sag; insertion force |

**The ring's section by item diameter (2026-11-28).** One rule, the same in FreeCAD
(`scripts/ring_holder.py` `ring_section` / `ring_design`) and here (`holderParams.ts` `ringSection`): from Ø35 up the
section is today's (bore preload 0.85 and opening 4.00 a side at the default fit, arms 3.4 → 2.0, throat R3.2, neck ±3,
root fillet R2.5, 8 mm lips, height 37, reach 53.2 cut by 1.5 × (D − 38) above Ø38, top round 0.6, bed chamfer 0.5):
the default part is today's byte for byte (STL, STEP, hero drawing) and Ø35–40 are today's parts. Below Ø35 each of
those twelve values is linear in D between the range study's Ø24 anchor (preload 0.46, opening 2.00,
arms 2.50 → 1.65, throat R2.20, neck ±2.50, fillet R1.70, lips 5.65, height 42, reach 36.4, top round 0.10, chamfer 0.35)
and today's values placed at Ø35, then the floors (preload 0.40, opening 0.90, top round 0.05: they bind only below
about Ø20) and the throat radius at least the tip wall + 0.5 (it binds below Ø24). The study placed its upper anchor
at Ø35.1 (`a = (min(D, 35.1) − 24)/11.1`); placing it at Ø35 keeps Ø35–35.1 today's parts, and moves no value by more
than 0.9 % of its step. Never scaled: the hook interface, the 0.8 neck round, the 0.3 straight neck, the 50° lips, the
cover's 4 mm travel, the taper (0.5° past the root fillet, 40° before the throat). The minimum reach comes from the
real section, `ringMinimumReach(bore, section)`: with `r = bore/2 + t_root`,
`ceil(2 × max(27.3 + 4 + sqrt(max(0, r² − 11.3²)), 28.4 + sqrt((r + R_fillet)² − (neck + R_fillet)²)))/2 − 27.3`
(the cover's root guarded for a ring wholly inside the cover seam); 23.2 at the defaults. A small ring is taller and
closer: Ø23 is 42.45 high at reach 34.87, Ø30 39.27 at 45.56. The rule is a table of load classes
(`RING_CLASSES`, one today, 2.5 kg): a lighter class below its lower end is one more entry.

Below Ø35 the height and reach are the rule's (the checks qualify the rule's values, not free sliders), and every
side says the same: the library refuses any other value with that reason (`ringDimensions`); on the page and in the
kit a diameter change below Ø35 sets them to the rule's, the two fields are fixed and show them ("Follows item Ø;
adjustable for items Ø35 mm and up"), the values set at Ø35 and up come back when the diameter does, and a height or
reach forced to another value (only the test hooks can) is refused with "… is not the … mm a Ø… mm item sets: for
items under Ø35 mm the item diameter sets the ring height and reach." Nothing else is ever used in their place. The page shows the conditional limits; invalid, empty and
nonfinite settings refuse with their reason and disable downloads; a diameter outside 23–40 is refused in the page's
words ("a smaller ring would not hold the item without friction", "larger rings are not checked"). Kit exports, the
file names and `kit.json` carry the dimensions the part is built with.

**The printer's ring fit is one field with one meaning at every diameter** (the page's "Ring fit, mm/side", default
−0.4, lower is tighter): it moves the bore and the mouth together, a side, relative to the rule's preload and opening
(`ringBoreMouth`, `ringFitOf`), so its default gives the rule's grip at every Ø and nothing is applied on top of it; a
new item keeps each offset (from Ø35 to 40 the same preload and opening as before). The bands are carried the same way
(`ringGripShift`): the accepted range (the calibration coupons' reach, preload 0.60–1.65 and opening 3.75–4.80 at the
full section) at every Ø; the CAD-qualified band (warn outside) is p = 0.80–0.85, δ = 3.95–4.00 from Ø35 up and
**only the rule's own preload and opening below Ø35** (the band's loose corner, 0.05 a side looser on both, fails
retention at Ø23: 7.75 N; it passes from about Ø24, 9.22 N at Ø25). Coupon-accepted fits outside the band keep their
CAD warnings: printer calibration, not mechanical qualification. The library's ring calibration coupon (no longer on
the page) is made of the item's own section (`calibration.ts`, its FreeCAD inspection reads the item's throat radius),
in six notched specimens 0.2 mm/side apart over 1.0 mm/side, biased toward tight; at a seed that would offer a value
outside the accepted range it refuses with that reason (`holder_values_check.ts` tests both). Its 8 mm slices need a
production-height confirmation.

**Not print-tested for items under Ø35 mm.** Nothing smaller than the maintainer's Ø35.1 pump ring has been printed; the
page says so in the item field's hint ("23 to 40; sizes under 35 not print-tested") and the kit's text file ("Not
print-tested for items under Ø35 mm."). Every text says 35 as a boundary inside 23 to 40: a reader took the fixed
fields' first hint, "set by item Ø below 35", as the largest item, and the page check `texts` now catches "below 35"
and "below Ø35" anywhere a visitor reads. **Checked (CAD screens, not a rating):** the FreeCAD audit
(`scripts/ring_holder_check.py`) builds Ø23, 23.1, 25, 30 and 40 fresh and runs every screen of the default part at its
own limit with the item's tolerance cases (item ±0.1, the print offsets, the ±0.15 wall error, the ±10 % modulus):
the seven snap cases, the full catch range of hand entry, hold and no wobble, the bore / throat spec, the section on
its analytic cylinders, hanging torsion and bearing, web / plate / tongue / lock, sag, the clamp budgets, the cover,
rod and item clearances, the print pose, the cover root (guarded: a ring wholly inside the cover seam leaves the cover's
travel alone); and 19 negatives, each counted only when its check fails for the reason it names and the same check
passes on its unbroken case (Ø22.5 retention; the study's Ø20 retention, wrap and bearing face; Ø15 snap and held
strain, wrap and bearing face; too much preload: held strain; too little opening and thin arms: retention; too little
height: torsion; too much reach: the clamp budget; a throat radius under the tip + 0.5; the ring 3 mm into the cover's
path; the default section on a Ø25 ring; the cover root 1 mm off at Ø15 and at Ø23; a stale rule record), plus the
default STL's pinned bytes. The screens' edge below the limit is noisy (the contact model, ±0.1 N of retention):
they hold to about Ø22.8 and fail from Ø22.75; 23.0 is offered, the range's aim, with 0.30 N of margin.
`check-ring-holder.sh` builds Ø23, 23.1, 25, 30 and 34.9 in the generator and checks them in FreeCAD (the record's
section against the FreeCAD rule, the section measured on the part, the seven contact cases, the hand entry, envelope,
clearances), with the
generator-built negatives (`ring-beyond-*`, each required to fail the screens its case names). Opt-in,
`check-ring-holder.sh --full` adds the rule's part every 0.25 mm from Ø23 to 34.75 (48 sizes, 81 s, peak 2.95 GB): every
size passes, the least margins retention 8.30 N at Ø23, push 79.4 N (limit 80) at Ø34.75, held strain 0.488 % at
Ø34.

**Weight rests on a shoulder or head on top of the ring.** The pump shown is an example. Friction-only
suspension of a smooth item without a shoulder is not qualified.

Neighbour and pair rules use the selected footprints. At 90 mm rod pitch, two heads can share a height when
half their summed widths plus 1 mm fits the pitch. Otherwise the lower head needs its height + 50 mm lift +
1 mm clearance: 66 mm for two default U holders. Empty Ring holders fit side by side. Held objects need their
own envelopes.

Run `sh check-u-holder.sh` and `sh check-ring-holder.sh` for boundary and adverse combinations exported by the
generator and inspected in FreeCAD: requested dimensions, closed support-free STL, bed, neighbours/pairs,
strain, push/retention, sag, spreading and clamp budgets. Both are a pipeline of long-lived workers
(`src/families/accessories/holder_runner.py`): three generator workers (`holder_build.ts --serve`, one OCCT each,
handed the next specimen when idle) and three (U) or four (Ring) FreeCAD workers (`holder_check.py --serve`), a
specimen's FreeCAD checks starting as soon as its export passes. Every check is its own line as it starts and ends
and is timed and stopped at 30 s from its own start (the worker and its solvers killed: that check fails); a
worker's start is a check too; every check prints its time and the load. A U specimen's checks: read, metrology,
STL support-free, neighbours and pairs, FE mesh, one CalculiX solve a load case (both at once, in three solver slots
shared by the workers for memory, while the interface and clamp loads are computed), FE screens; a Ring specimen's:
read, metrology, STL, neighbours, the section and its record (the FreeCAD rule's), the seven contact cases of the
source (nominal friction 0 / 0.3 / 0.5, loose 0 / 0.3, tight 0.5 centred and 0.5 mm off-centre) with their screens,
below Ø35 the hand entry over the full catch range (its solver's calls counted: a run where it is not called once a
row fails; at the lower limit two negatives, a solver that raises and a sweep that never calls it), envelope screens,
cover / rod / item clearances (ring-default: the pinned STL bytes and its five negatives, each a check; a
`ring-beyond-*` negative: refused by the generator for its own reason, then every screen run, those its case names
required among the failures; its unbroken case is the rule's part of its item, `ring-23` or `ring-25`, which must pass). Each suite first runs the runner's own negatives (`holder_runner_check.py`, fake workers and a 1 s limit,
~10 s): a check past the limit is stopped with its worker and the worker's child, a worker dying inside a check, a
specimen that never ends, a generator failure, a check reporting more than the limit, and a
FreeCAD worker killed by SIGKILL between checks, a generator exiting 1 after its last IDLE and a worker exiting 0
without being asked each fail the run: any worker exit other than status 0 after the runner closed its input fails
it, with the exit as the reason. Shutdown is a handshake: the runner closes a worker's input and
records when; the worker, seeing its input end, answers BYE and exits 0, and only that is an expected exit. An exit
or a BYE that came before the request (its output ended before it, or the process was already gone when it was made),
an exit without BYE, or a nonzero status fails the run, whatever the timing: a worker that exited 0 by itself just
before its retirement had been taken for a requested shutdown (its negative now fails three times in three). A worker is retired after a quota of specimens and a fresh one takes its place (U: 4 generator / 12 FreeCAD
specimens, Ring: 8 / 20): a long-lived OCCT worker leaks about 70 MB of wasm heap a U build (0.63 to 1.36 GB over
12) and crashed after about 55 in the first --full sweep. Every worker process counts against its stage's slots until
it has exited (busy on its quota's last specimen, retired, or stopped), so the slots are a real cap: the
replacement starts after the exit (four generators were alive on one slot before). A worker's end is its process's
exit, never the end of its output: it stays watched, with no unbounded wait anywhere, until it
has exited, and once asked to finish (or its output has ended) it has the check limit to exit, else it is stopped
and fails the run (a worker that answered BYE, closed its output and lingered or hung had been waited for without
a deadline: their two negatives now fail at 0.41 s against their 0.4 s budget, the hung process killed by the
runner). Every deadline is judged when its result is accepted (a worker that exited 31 s after
being asked to finish once passed, because another worker's result callback held the loop for 4 s past the 30 s limit
and the overrun was checked only while the process was still running). The rule: a result first observed after its
deadline is late and fails, conservatively, even if the worker may have exited or reported in time while the runner
was busy. One helper, `overdue()`, judges every deadline: a worker's start until READY, each check from its BEGIN,
its shutdown from the request or the end of its output (the earlier), the end-of-output grace of an exited process,
and the script budget. Each is judged by the watchdog while it waits and by `finish()` when its result (READY,
PASS / FAIL, the exit) is accepted; an exit is accepted before its worker's watchdog runs; the budget is judged at
every turn of the loop and at the verdict. Its negative now fails ("its exit first seen 33.02 s exceeds 30 s").
The self-test retires every
worker after one specimen and requires a clean, complete run, has the early exits (just before retirement at the
production U quota with a 50 ms recording delay, just before the final close, generator and FreeCAD worker, three times
each), counts the live processes at every start and every specimen handed over (one slot and two), and has BYE,
closed output and then a late exit or a hang, at retirement and at the final close, generator and FreeCAD worker,
three times each, and results that came in time but are first seen after their deadline behind a held result
callback: a shutdown exit at retirement and at the final close, a PASS and a READY (caught by the watchdog's turn
after the hold, and by `finish()` with no turn between), and the run past its budget, three times each (60 cases,
ten at a time, ~10 s). The suites
run one at a time, each script ≤120 s. Both write `$DOWEL_OUT/holders` and
`$DOWEL_OUT/accessories/run-*.json` (default `out/`). The dimension-cache regression and refusal cases also run in
`sh check-accessories.sh` (`holder_cache_check.ts`: the default's stages prepared once, then its five
other-dimension requests each built from that same run cache in its own process, at once: 28.6 s sequential at load
~55 before). Existing default-source negatives remain in `scripts/u_holder_check.py` and
`scripts/ring_holder_check.py`.

The U holder's FE (`scripts/u_holder.py` fe_prepare / fe_solve / fe_collect, used by the build, both audits and these
suites) solves every load case in its own single-threaded CalculiX process (FE_PARALLEL 3 at once) on the one mesh:
the same deck and solver; a one-step job is byte-identical, and every FE number in `cad/accessories/u-holder.json`
came out bitwise the same as the six-step job's (regenerated, not relabelled). The build's FE went from 26.2 to 7.8 s
(cdad0bb 15.1 to 4.4 s), the whole build 65.9 to 23.8 s. `u_holder_check.py` reuses the build's saved FE results and
bed-edge rows only when their seals (u_holder.results_seal) verify: a hand-edited block fails
(`saved_results_sealed` and its negatives, through the real reuse paths); `--fresh` reuses nothing (53 s; its
fresh solves reproduce the saved numbers exactly). The top-level `stiffer` summary is never reused; the same gate
recomputes it from the two sealed FE blocks and requires it equal (a hand-edited summary is a negative). cdad0bb, the
printed part the audit compares with, is read from its byte-for-byte copy `cad/accessories/archive/cdad0bb-racket-holder.step`
(sha256-pinned in u_holder.py), so an export without git (`git archive`) reuses and seals exactly as the repository
does; no check reads git for it. If that copy is missing or changed, the part is rebuilt from DESIGN_CDAD0BB instead,
and nothing saved for it is reused (its FE identity differs). `ring_holder_check.py` runs its seven snap cases and six entry
simulations each in its own process (the source functions themselves, the model pickled: the same results, every
gate's evidence and negatives byte-identical): snap_entry_full_catch_range 12.3 to 3.6 s. Both audits run their gates
in three independent groups, each its own process, at once (ORDER / GROUPS at the top of each; the FE gates, and the
snap gates, share a group and its cache; `--serial`: one process), merged into the same checks record in the same
order, every gate's evidence and negatives identical: the U audit 62.2 to 20.6 s (load 30-38), the Ring audit 47.7 to
13.0 s.

The dependent shelf audit reuses only unchanged CAD reference tessellations and surface samples, keyed by full
STEP bytes, checker source and runtime versions. The native shelf build prepares those references; comparisons
and all saved-file mutations run fresh. Its conforming refinement batches the same seven edge-split patterns.

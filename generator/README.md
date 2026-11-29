# Generator

The printable parts as parametric [replicad](https://replicad.xyz) code (OpenCascade compiled to wasm, in Node and in
the browser), the checks that keep them printable, and the build of the website, https://dowels.prepor.dev, whose
`/generator/` page runs this same code in a Web Worker.

## Layout

```
src/lib/              the shared library: every family uses it, none forks its geometry
  rod.ts              rodFrame(D): the dowel, the wall gap and the clamp saddle; every dowel-dependent number
  fits.ts             the fit defaults (FITS), the band that only warns (FIT_QUALIFIED), the range accepted (FIT_RANGES)
  calibrationParams.ts  the calibration coupons' variants: the one source of the accepted fit ranges
  hardware.ts         bought parts: M4 and M3 bolts and nuts, the wall screw and plug
  features/           dowel seat and grip ribs, M4 nut pocket, bolt holes, cover plugs, the hook dovetail and M3
                      lock, outlines, cap edges; constants.ts holds their numbers with no geometry import
  family.ts           the Family and PartSpec interfaces every family implements
  geom.ts, guards.ts, mating.ts, export.ts, stl.ts, shapeCache.ts, occt.ts
src/families/         one folder per family: params.ts (numbers), parts.ts (builders), index.ts (the Family)
  band/               band wall clamp
  hookClamp/          hook clamp
  rail/               rail wall mount and its key coupon
  nutCoupon/          nut-pocket coupon
  accessories/        hooks, Ring holder, U holder
  calibration/        calibration coupons (dovetail, cover plug, ring)
  index.ts            the registry
src/build.ts          build, check and export every part of the chosen families at one dowel diameter
src/sweep.ts          build every part over the offered diameters and fits, and its negatives
demo/                 the generator page and the site build (serve.mjs), its checks (smoke.mjs, sitecheck.mjs,
                      names.mjs) and the third-party notices (notices.mjs)
tests/                tests that are not sweeps: build orchestration, holder values and cache, fit policy, clearance
scripts/              setup, the check scripts and their shared runner (lib.sh), the local site server
out/                  what builds and checks write (ignored; DOWEL_OUT moves it)
```

Dependencies live outside the checkout, in `~/.cache/dowel-replicad` (`$DOWEL_REPLICAD_DEPS`): `sh scripts/setup.sh`
installs them from the lock file. `deps.mjs` resolves imports from there.

## Build parts

```sh
node --import ./deps.mjs src/build.ts --family hook-clamp --rod 25
node --import ./deps.mjs src/build.ts --family rail --options '{"n": 7, "pitch": 80, "maxLen": 250}'
node --import ./deps.mjs src/build.ts --family all --out /tmp/parts
```

Families: `band`, `hook-clamp`, `rail`, `nut-coupon`, `accessories`, `calibration`, comma-separated or `all`. The
dowel diameter `--rod` is offered from 18 to 26 mm. Rail options: `n` dowels (1 to 10), `pitch` between them (62 to
195 mm), `maxLen`, the longest piece your bed prints (200 to 340 mm). Each part builds in its own process and must
pass its guard (one valid solid, a sane volume); a family's mating checks run in the sweep. Output per family:
`<code>.step` (clamp-local frame), `<code>.stl` (print pose) and `build.json`.

## Customize

- **The dowel.** `rodFrame(D)` in `src/lib/rod.ts` and each family's `params.ts` compute every number from D by an
  explicit rule (axis 10 + D/2 from the wall, saddle bore D/2 + 0.15, bolt positions and lengths derived from the
  bore). Nothing is scaled. A diameter outside a family's `offered` range is refused with its reason.
- **Fits.** One named parameter per fit in `src/lib/fits.ts`: `dovetail` (hook tongue, mm a flank), `coverPlugCrush`,
  `nutGrip`, `railKey`, and the Ring holder's `ringItemDiameter`, `ringBore`, `ringMouth`. Families read fits from
  `params(D, fits)`, never a literal. Outside `FIT_QUALIFIED` a fit warns; outside `FIT_RANGES` (exactly what the
  calibration coupons offer) it is refused. The defaults are coupon picks on one printer (see `../AGENTS.md`).
- **The Ring holder.** One rule sets the ring's section from the item's diameter (`ringSection` in
  `src/families/accessories/holderParams.ts`): the full section from Ø35 to 40, scaled down to Ø23 below that. Sizes
  below Ø35 pass every check but have not been printed.
- **A hook or holder.** Start from `hookBase(fit)` in `src/families/accessories/interface.ts` (the dovetail tongue from
  `src/lib/features/hookInterface.ts`, the back plate and the captive M3 lock nut), as `src/families/accessories/hooks.ts`
  does, so it fits every hook clamp.

## Add a part family

1. `src/families/<name>/params.ts`: `<name>Params(D, fits)` returns every number, built on `rodFrame(D)`. No geometry
   imports (shared numbers come from `src/lib/features/constants.ts`), so the page's UI thread can run it.
2. `parts.ts`: one builder per part, from the shared features.
3. `index.ts`: the `Family` (`src/lib/family.ts`). Per part: print rotation, tessellation, volume range. Then the
   offered diameters, the mating checks (`src/lib/mating.ts`), sweep variants, and at least one broken variant per rule
   in `negatives` that must fail its check. Optional: `options` with `partsFor` (rail), `hardware(p, code)` for the
   page's list and kit, `solids` for a coupon plate, `innerShells` for sealed cavities, `sweep.prepare` stages for a
   part too slow for one process.
4. Register it in `src/families/index.ts`, add a build and a sweep stage to a check script, and a product in
   `demo/catalog.ts` to offer it on the page.
5. Run the checks below, then `node --import ./deps.mjs src/sweep.ts --family <id> --explore` to see where its rules
   stop holding.

## Checks

Each script prints the time and load of every stage and fails a stage over 30 s or a script over 2 minutes; `--full`
lifts the limits for the dense sweeps. They run on macOS (Chrome's path, `sysctl`, `/usr/bin/time -l`).

| Command | What |
|---|---|
| `sh scripts/check.sh` | typecheck; band, hook clamp and nut coupon at Ø22; their sweeps and negatives; `DOWEL_OUT` use; selector refusals |
| `sh scripts/check-rail.sh` | the rail at Ø22, its sweep and negatives |
| `sh scripts/check-accessories.sh` | hooks, holders and calibration coupons at Ø22, their sweeps and negatives; `tests/accessories/` |
| `sh scripts/page.sh`, `sh scripts/page-values.sh`, `sh scripts/page-kit.sh` | the generator page in headless Chrome (after the three above) |
| `sh scripts/site-check.sh` | the built site: reproducible build, links, names, limits, headers, notices, the page in Chrome |
| `sh scripts/check.sh --full` (and the other two) | the dense sweeps: every 0.25 mm, every rail pitch and dowel count |
| `node --import ./deps.mjs src/sweep.ts --family <id> --explore` | sweep past the offered range, to report the limits |

Every opt-in path runs in `../check-full.sh`. Every check has negatives: broken inputs it must fail on.

## The generator page

`demo/index.html` on the site's stylesheet and fonts: pick a part, set the dowel and the values within their offered
ranges, preview it in pencil, download STL or STEP, or a whole wall as a zip with its hardware list. What it keeps:

- A part leaves the page only when it built and every mating check of its set passed. Any input turns the downloads
  off until the settings on screen have built; a result is handed over only at the settings it was asked at.
- Refusals and warnings are always shown, one sentence each, with their numbers.
- Plain words: "dowel", no project terms, no maintainer's name in anything a visitor reads or downloads (the `names`
  check reads every download).
- The site's look: graphite on paper, two fonts, no colour, no scroll override; phones down to 344 px wide.

The kit picture's drawings (`demo/kit/`) are drawn from the STLs in `out/` by `../web/pipeline/kit_drawings.py`.

## The website

```sh
npm run dev                  # build the whole site and serve it on http://127.0.0.1:8770/ (restart after a change)
npm run build:site           # build it into ../dist/ (must not exist or be empty)
sh scripts/site-check.sh     # check the build
```

The site is static files: the main page from `../web/`, this page with its two esbuild bundles and the OpenCascade
wasm, and the licences page filled from `demo/notices.mjs`. The build needs Node only, gives the same bytes on any
machine with the same lock file, never deletes or overwrites a file (it writes into a new or empty folder), and loads
nothing from another host. Every push to `main` builds and checks it on Linux and deploys it to Cloudflare Pages
(`../.github/workflows/deploy.yml`). A new third-party component gets its notice in `demo/notices.mjs`, then
`node --import ./deps.mjs demo/notices.mjs --write` updates `../THIRD_PARTY_NOTICES.md`.

## replicad notes

- `translate`, `rotate` and `mirror` delete their receiver: clone first (`moved()` in `src/lib/geom.ts`). Booleans keep
  their operands.
- The dowel seat's equal-radius rib crossings need a fuzzy fuse (`fuzzyFuseAll`); the plain fuse drops tori at some
  diameters.
- OCCT's default volume is up to 0.2 mm³ off on trimmed torus faces: use `preciseVolume`. Compare solids by XOR, not
  volume.
- `blobSTL` keeps zero-area triangles at cone apexes: export with `src/lib/stl.ts`.

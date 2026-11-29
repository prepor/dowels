# Dowel Wall Storage

A wall storage system you print yourself. Wooden dowels stand 10 mm off the wall on printed clamps, and a printed hook
clamp holds hooks and holders anywhere along a dowel, with no hole in the dowel. Every part is parametric code.
Nothing here is load-rated.

- **How it works and how to mount it:** https://dowels.prepor.dev
- **Make the parts for your dowel** (STL, STEP, or a whole wall as a zip, built in your browser):
  https://dowels.prepor.dev/generator/

This repository is the source of both. It is meant to be changed: every part is code you can edit and rebuild.

| Folder | What it holds |
|---|---|
| `generator/` | the parts as parametric TypeScript ([replicad](https://replicad.xyz), OpenCascade), their checks, and the website's build |
| `shelf-bracket/` | the shelf bracket and its two fork adapters (FreeCAD Python), with their STEP files |
| `print/` | ready-to-print STLs at the defaults (Ø22 dowel): the generator's default build, and the shelf bracket's from `shelf-bracket/build.py` |
| `web/` | the website's main page and the pipeline that draws its pictures |

## The parts

| Part | Family (`generator/src/families/`) |
|---|---|
| Band wall clamp: support, front, cover, and the dowel's end cap | `band` |
| Rail wall mount: one printed rail for 1 to 10 dowels, split to fit the bed, and its key coupon | `rail` |
| Hook clamp: rear and front halves, cover (takes every hook and holder) | `hookClamp` |
| Hooks (J, deep J, Horn 35/45, Soft J 35/45/55), Ring holder (items Ø23 to 40), U holder | `accessories` |
| Calibration coupons: hook dovetail, cover plug, ring | `calibration` |
| Nut-pocket coupon (the wall clamp's M4 nut pocket at four grips) | `nutCoupon` |
| Shelf bracket on two hook clamps, its fork adapters and fork coupon (FreeCAD only, Ø22 only) | `shelf-bracket/` |

## Customize

| To change | Edit |
|---|---|
| The dowel diameter (every dowel-dependent number follows it by a rule) | `--rod`, or the generator page; the rules are in `generator/src/lib/rod.ts` |
| The fits for your printer (dovetail, cover plug grip, nut pocket, rail key, ring bore and mouth) | the generator page's settings, or the defaults in `generator/src/lib/fits.ts` |
| One part's shape | its family: `params.ts` (numbers), `parts.ts` (geometry), `index.ts` (checks) |
| Shared features (dowel seat, nut pocket, bolt holes, cover plugs, the hook dovetail) | `generator/src/lib/features/` |
| A new hook or holder | a builder on the shared hook interface; see [generator/README.md](generator/README.md#customize) |
| The shelf bracket | the constants at the top of `shelf-bracket/build.py` |

The default fits were tuned on one PETG printer that prints fits loose; yours may differ. Print the calibration coupons
first and pick the variant that fits.

## Build

Node at the version in `.node-version`; the dependencies install outside the working tree, in
`~/.cache/dowel-replicad`.

```sh
sh generator/scripts/setup.sh                                  # once
npm --prefix generator run build -- --family hook-clamp --rod 25
npm --prefix generator run build -- --family rail --options '{"n": 7, "pitch": 80}'
npm --prefix generator run dev                                 # the website on http://127.0.0.1:8770/
```

Each build writes STEP files, print-pose STLs and a `build.json` record to `generator/out/<family>/` (or
`$DOWEL_OUT`). Families: `band`, `hook-clamp`, `rail`, `nut-coupon`, `accessories`, `calibration`, or `all`. The
generator's layout, its rules and its checks: [generator/README.md](generator/README.md).

The shelf bracket needs FreeCAD 1.1.4. Its check reads the hook clamp and J hook from `generator/out/`, so build those
first:

```sh
FC=/Applications/FreeCAD.app/Contents/Resources/bin/python
$FC -B shelf-bracket/build.py                  # STEP to shelf-bracket/cad/, STL to print/accessories/
npm --prefix generator run build -- --family hook-clamp,accessories
$FC -B shelf-bracket/check.py                  # geometry, fit, clearance and stress checks
```

## Contributing

Setup, checks and pull requests: [CONTRIBUTING.md](CONTRIBUTING.md). The rules behind them: [AGENTS.md](AGENTS.md).

## Licence

The code is MIT (`LICENSE`). The parts, drawings and the website's texts and pictures, including the files the
generator makes, are CC BY 4.0 (`LICENSE-CC-BY-4.0.txt`). Third-party components keep their own licences:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and https://dowels.prepor.dev/licences/.

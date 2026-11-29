# Rules for this repository

For people and for every coding agent working here. [CONTRIBUTING.md](CONTRIBUTING.md) says how to set up and what a
pull request needs; this file holds the rules behind it.

## Git: commit locally, never push

- Work on `main`. Commit locally, with a message that says what changed and why.
- **Never push.** A push to `main` deploys the website (`.github/workflows/deploy.yml`). Only the maintainer pushes,
  after a review has passed.
- Stage only the files you changed (`git add <paths>`, never `git add -A`): several sessions may work in one checkout.
- No `Co-Authored-By` trailers and no "Generated with" footers in commits.
- **Before every push, `sh check-public.sh`** (a few seconds), after committing: everything tracked here is public for
  good, and the check reads the files on disk, which must be what a push sends. Its two tiers, each promising exactly
  what the header of `check-public.mjs` says:
  - **The privacy guard** (strict, fails closed): no tracked symbolic link or submodule; every document on its list;
    no working notes; every file of a known kind (`KINDS`; the three fonts pinned by sha256); no home path or login
    name in any file's path or bytes, in UTF-16, in the zlib streams inside them, or in JSON and escaped text after
    decoding; no credential shape; no file over 25 MB; no name or path in a STEP header.
  - **The document quality** (best effort): the Markdown documents' links, the paths in their code spans, the
    documented commands, and the wording.
- **A new document is a deliberate act.** Every Markdown, plain-text, PDF and HTML document (and every file with no
  extension) is on `DOCUMENTS` in `check-public.mjs`; adding one means adding it there in the same commit.
- **Plain words for strangers:** no AI agent or model name and none of a working process's own words in any tracked
  text, and "the maintainer" for the project's person (`BANNED` and `BANNED_OK` in `check-public.mjs`).
- **Working notes don't belong here:** briefs, plans, studies, review logs, mock-ups and screenshots stay outside the
  repository. What a rule needs lives in the README it belongs to; what a run writes goes to an ignored `out/`.

## Checks must be fast

The maintainer runs these checks and waits for them. A check that takes minutes is a bug.

- **One check: at most 30 s**, on the maintainer's Mac (Apple M5 Pro). **A whole check script: at most 2 minutes** in
  its default mode. **Print the time of every check.**
- **Exhaustive sweeps are opt-in**, behind an explicit flag (`--full`), never in the default gate. Every opt-in path is
  a job in `check-full.sh`: run it before a push that changes what those paths read. No switch makes a check skip its
  work: no dry run.
- **Make a slow check fast; don't accept it:** analytic geometry instead of sampling, coarse-to-fine sampling,
  bounding-box pre-filters before booleans, fewer but well-chosen worst cases, caching shapes that don't change,
  testing a part once instead of once per placement, splitting a long check.
- **Keep the check honest.** Every check has negatives: broken inputs it must fail on. A faster check still fails on
  them.
- **A selection of nothing is never a pass.** A script that takes a selector refuses an unknown name and a selection
  that runs nothing, with a non-zero exit; the full mode comes only from the script's own `--full` argument, never from
  an inherited variable. `generator/scripts/selector-check.mjs` tries each.
- **Memory: every job at most 6 GB.** A sweep or a page stage measures its peak and fails over 6 GB.
- The local gates run on macOS (FreeCAD's and Chrome's paths, `sysctl`, `/usr/bin/time -l`). The site's build and the
  checks the workflow runs also run on Linux.

## Fits

The fit defaults come from coupons printed in PETG on one printer, which prints fits **loose**:

- Hook and rail dovetails at +0.10 / +0.15 / +0.20 mm a side: all loose. Chosen: **−0.05 mm a side**.
- A round knob joint at +0.10 to +0.20 mm: loose.
- Press-in cover plug: chosen grip **0.25 mm**.
- Ring holder with +0.20 mm a side bore play: far too loose. A ring coupon at +0.20 / 0 / −0.20 mm a side: all too
  loose. A ring that grips a tube gets preload: its bore is smaller than the tube.
- M4 nut pocket with crush ribs: too loose; the nut dropped and tilted. Nut pockets must hold the nut firmly, square
  and at a fixed depth.
- A fork gripping a 12 mm plate (an upright-printed gap between two walls), coupon −0.05 to −0.85 mm a side: chosen
  **−0.05, the loosest**. A gap between two printed walls prints narrow, so it grips more than its nominal value.
- M3 nut pocket as an undersized hex (printed upright), coupon 0.15 to 0.95 mm a side: chosen **0.15, the loosest**.
- From another project on the same printer: a 92 mm dovetail guide in a printed channel, coupon +0.15 to −0.65 mm a
  side: chosen **+0.15, the only one that slid**. A long guide in a printed channel needs running clearance.
- From the same project: a printed U keeper bolted round a Ø22 dowel, clamp gap coupon 0.2 to 1.0 mm: chosen **0.6**.

Rules:

- **No positive clearance on anything that should grip, snap, press or slide snugly.** Start from the values above.
  The exception is a long sliding guide in a printed channel; there the maintainer's coupon pick wins.
- **Every new fit type gets a quick coupon** with several variants, notched so they can be told apart, and one named
  parameter for the chosen value (`generator/src/lib/fits.ts`).
- **Coupons must span a wide range, skewed toward tight:** steps of at least 0.2 mm a side over 0.8 mm or more, the
  calculated optimum in the looser half. For a printed gap gripping a part or an undersized-hex nut pocket, also one
  variant at zero or slightly positive. For a long sliding guide, start at about +0.15 and go both ways.
- Clearance is fine only where nothing should touch: screw clearance holes and parts that must not rub.
- Another printer may need other values: the generator page offers its parts' fits as settings, with these as
  defaults. The shelf bracket's fork gap and M3 nut grip are `FORK_GAP` and `NUT_GRIP` in `shelf-bracket/build.py`.

## The website

- What a visitor sees or downloads carries no maintainer's name, no login name and no home path (the `names` check of
  `generator/scripts/page.sh`, and the scan of the built site).
- The site never overrides scrolling and keeps its pencil look: graphite on paper, its two fonts, no colour.
- [generator/README.md](generator/README.md) lists what the generator page and the site build guarantee.

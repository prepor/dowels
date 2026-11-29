# Rules for this repository

For people and for every coding agent working here. `CONTRIBUTING.md` says how to set up and what a pull request
needs; this file holds the rules behind it.

## Git: commit locally, never push

- Work on `main`. Commit locally, with a message that says what changed and why.
- **Never push.** A push to `main` deploys the website (`.github/workflows/deploy.yml`). Only the maintainer pushes,
  after a review has passed.
- Stage only the files you changed (`git add <paths>`, never `git add -A`): several sessions may work in one checkout.
- No `Co-Authored-By` trailers and no "Generated with" footers in commits.
- **Before every push, `sh check-public.sh`** (a few seconds): everything tracked here is public for good. **Commit
  first:** in a Git checkout it reads the files on disk and requires them to be what a push sends, so every tracked
  path must be a file on disk and the project folder's tracked files must have no uncommitted change, staged or
  unstaged. It has two tiers, and each promises only what it does (`check-public.mjs`'s header says exactly what):
  - **The privacy guard** (strict, fails closed, no dependency): no tracked symbolic link or submodule (or a path under
    a folder that is one); every document on its list; no working-notes material (a reports folder, a concept or an
    experiment, a retired part); every file of a kind the check knows (`KINDS`: by its name and first bytes, a gate
    only), and any other kind refused: the FreeCAD document is the one container (every member stored or deflated, of
    a kind a FreeCAD document holds), the six woff2 fonts are pinned by path and sha256; no real home path or login
    name in any file's path or bytes (UTF-16 too), in every zlib stream found in those bytes by brute force and every
    member of a FreeCAD document, and in every zlib stream inside those (the raw bytes and two layers of inflation), and in JSON and escaped text
    after decoding; no contiguous credential shape; no file over 25 MB; the licence fields. Not read: data packed in
    any other way (another PDF filter, a zlib stream with a preset dictionary or split across PNG image chunks,
    brotli inside the fonts, base64). A new kind of file is added to `KINDS` on purpose.
  - **The document quality** (best effort: it finds mistakes in the docs and guards nothing private): the Markdown
    documents' relative links, images and reference definitions as CommonMark reads them (markdown-it, from the
    dependency folder; raw HTML with an address refused), the paths in their code spans (normalised first), the
    documented commands, and the wording. It reads nothing else: the HTML pages are `web/links.mjs`'s.
- **A new document is a deliberate act.** Every Markdown, plain-text, PDF and HTML document (and every file with no
  extension) is on `DOCUMENTS` in `check-public.mjs`, by path; adding one means putting it on that list in the same
  commit.
- **Plain words for strangers:** no AI agent or model name and none of a working process's own words in any tracked
  text, and "the maintainer" for the project's person; `check-public.mjs` holds the list (BANNED) and the few files
  allowed a term, with why (BANNED_OK).
- **What the credential scan promises:** only contiguous credential shapes, in text and in JSON after decoding. A
  credential split across strings or lines, or encoded, is not caught; GitHub's secret scanning is the second net.
- **Working notes don't belong in this repository:** briefs, plans, studies, review rounds, saved run logs, mock-ups
  and screenshots stay with the maintainer, outside it. What a rule needs lives in the README it belongs to, in a few
  words; what a check needs is a fixture named for what it is (as `cad/accessories/archive/`); what a run writes goes
  to an ignored `out/`.

## Checks must be fast

The maintainer runs these checks and waits for them. A check that takes minutes is a bug.

- **One check: at most 30 s.** Every named check or stage in a default check run finishes within 30 seconds on the
  workshop Mac (Apple M5 Pro).
- **A whole check script: at most 2 minutes** in its default mode.
- **Print the time of every check** in its output, so slow ones are visible.
- **Exhaustive sweeps are opt-in.** A dense sweep, a fine sampling grid or a brute-force search exists only behind an
  explicit flag (for example `--full`), never in the default gate.
- **Every opt-in path runs in `sh check-full.sh`**, for real, one at a time, with its time and peak memory: run it
  before a push that changes what those paths read (an hour or two; not a default gate, no time limit as a whole). A
  new opt-in path goes on its list, which is the list of opt-in paths. **No switch of any kind makes a check skip its
  work**: no dry run, no mode that only says where it would look.
- **Make a slow check fast; don't accept it.** Typical fixes: analytic geometry instead of sampling, coarse-to-fine
  sampling, bounding-box or distance pre-filters before boolean operations, fewer but well-chosen worst cases, caching
  shapes that don't change between cases, testing a part once instead of once per placement, splitting a long check.
- **Keep the check honest.** Every check has negatives: broken inputs it must fail on. A faster check still fails on
  the same broken inputs.
- **A selection of nothing is never a pass.** A check script or wrapper that takes a selector of any kind (`--gates`,
  `--check`, `--group`, `--only`, `--part`, `--rods`, `--slice`, `--parts`, `--endpoint`, `check-full.sh <pattern>`)
  refuses an unknown name and a selection that runs nothing, with a non-zero exit; a run of a subset says so in its
  verdict line and writes no committed record (only `out/records/`). The full mode comes only from a script's own
  `--full` argument, never from an inherited variable. `generator/selector_check.mjs` tries each.
- **Memory: every job at most 6 GB.** A sweep or a page stage measures its peak and fails over 6 GB.
- The local gates are Mac-only for now (FreeCAD's path, `sysctl`, Chrome's path, `/usr/bin/time -l`). The site's build
  and the checks the workflow runs are not: they run on Linux too.

## Fits on the printer the defaults were tuned on

The design's fit defaults come from coupons printed in PETG on one printer, which prints fits **loose**. Every coupon
so far proved it:

- Sliding dovetails at +0.10 / +0.15 / +0.20 mm per side: all loose. Chosen fit: **−0.05 mm per side** (hook dovetail
  and rail dovetail).
- A round knob joint at +0.10 to +0.20 mm: loose.
- Press-in cover plug: the chosen grip is **0.25 mm**.
- Pump-holder ring with +0.20 mm per side bore play: "way too loose".
- Pump-ring coupon at RING_FIT +0.20 / 0 / −0.20 mm per side: all too loose; even the tightest was not aggressive
  enough.
- M4 nut pocket (crush ribs) in the band wall support: too loose. The nut drops and tilts in the pocket, so the bolt is
  hard to start. Nut pockets must hold the nut firmly, square and at a fixed depth.
- Exception, a fork gripping a plate: an upright-printed fork (a gap between two printed walls) on a 12 mm
  flat-printed plate, coupon −0.05 to −0.85 mm per side. Chosen: **−0.05 mm per side, the loosest variant**; the
  tighter ones were too tight. A gap between two printed walls prints narrow, so it grips more than its nominal value.
- M3 nut pocket as an undersized hex (shelf adapter, printed upright), coupon 0.15 to 0.95 mm grip per side. Chosen:
  **0.15 mm per side, the loosest variant**; it holds the nut fine.
- From another project on the same printer, a long drawer dovetail: a printed channel in a flat-printed drawer floor
  running over a 92 mm dovetail guide printed on a flat tile, coupon +0.15 to −0.65 mm per side. Chosen: **+0.15 mm
  per side, the loosest variant and the only one that worked**; the tighter ones did not slide. Unlike the short hook
  dovetail, a long guide in a printed channel needs running clearance.
- From the same project, a keeper clamp gap: a printed U keeper bolted round a Ø22 pine dowel with 2 × M3 into captive
  nuts, its posts stopping short of the pad by the clamp gap the bolts close. Coupon 0.2 / 0.4 / 0.6 / 0.8 / 1.0 mm.
  Chosen: **0.6 mm, the middle variant**.

Rules:

- **No positive clearance on anything that should grip, snap, press or slide snugly.** Start from the values above. A
  ring that grips a tube gets preload, so its bore is smaller than the tube. The exception is a long sliding guide in a
  printed channel (the drawer dovetail above): there a positive coupon pick is right, and the maintainer's pick always
  wins over this rule.
- **Every new fit type gets a quick coupon** with several tight variants, notched so they can be told apart. Make the
  chosen value a single parameter (`generator/src/lib/fits.ts` holds them).
- **Coupons must span a wide range.** Most picks land at or beyond the tightest variant. Use steps of at least about
  0.2 mm per side, over 0.8 mm per side or more, skewed toward tight. Put the calculated optimum in the looser half, not
  the middle. Better one variant too tight than a whole coupon too loose. For a fit like the fork above (a printed gap
  gripping a part) or an undersized-hex nut pocket, also include one variant at zero or slightly positive, because the
  pick can land at the loose end. For a long sliding guide in a printed channel, start at about +0.15 per side and
  include variants beyond it, both tighter and looser.
- Clearance is fine only where nothing should touch: screw clearance holes and parts that must not rub.
- Another printer may need other values: the generator page offers its parts' fits as settings (the hook dovetail, the
  cover plug grip, the nut pocket grip, the rail key, the ring's bore and mouth), with these as defaults; the shelf
  bracket's fork gap and M3 nut grip are FreeCAD-only (`FORK_GAP` and `NUT_GRIP` in `scripts/shelf_bracket.py`).

## The website

- What a visitor sees or downloads carries no maintainer's name, no login name and no home path (the page check
  `names`, `generator/page.sh`, and the static scan of the built site).
- The site never overrides scrolling; it keeps its pencil look (graphite on paper, its two fonts, no colour).
- `generator/README.md`, "The generator page" and "Building and deploying the site", list every guarantee and its check.

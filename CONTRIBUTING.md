# Contributing

Thanks for helping. The rules behind this page are in `AGENTS.md`.

## Set up

- Node at the version in `.node-version`. The dependencies live outside the working tree, in
  `~/.cache/dowel-replicad` (or `$DOWEL_REPLICAD_DEPS`): `sh generator/setup.sh` installs them from the lock file and
  also makes the Python venv the parity tools use (it needs `uv`). For the website alone, the npm part is enough:
  `mkdir -p ~/.cache/dowel-replicad && cp generator/package.json generator/package-lock.json ~/.cache/dowel-replicad/ && npm ci --prefix ~/.cache/dowel-replicad`.
- The CAD checks need FreeCAD 1.1.4 at `/Applications/FreeCAD.app`; the page checks Google Chrome; the main page's
  pipeline its own venv (`sh web/setup.sh`).
- Build and serve the whole site locally: `sh generator/site.sh` (http://127.0.0.1:8770/). Build it only:
  `npm --prefix generator run build:site` (into `dist/`, which must not exist yet or be empty: the build never deletes
  anything, so remove `dist/` yourself before building again).

## Checks

Run the checks of what you changed, one script at a time; each prints the time of every stage (at most 30 s each, 2
minutes a script). The local gates are Mac-only for now: they use FreeCAD's and Chrome's macOS paths, `sysctl` and
`/usr/bin/time -l`.

- The parts: `sh generator/check.sh`, `check-rail.sh`, `check-accessories.sh`; against the FreeCAD parts:
  `sh generator/parity.sh` and `parity-mesh*.sh`.
- The generator page: `sh generator/page.sh`, `page-values.sh`, `page-kit.sh` (after the three check scripts).
- The built site: `sh generator/site-check.sh`. The main page: `sh web/check.sh`.
- Every opt-in path (the `--full` sweeps and audits, the explore sweeps, the band adapter, the accessories' groups, the
  study tools): `sh check-full.sh`, for real, one at a time; run it before a push that changes what those paths read
  (an hour or two, not a default gate).
- What the repository publishes: `sh check-public.sh`, before every push and after committing (in a Git checkout every
  tracked file must be on disk and committed: it reads what a push sends): the privacy guard (strict: no symbolic link,
  every document on its list, no notes, every file of a known kind, no home path in its bytes or the zlib streams and
  zip members in them, no credential shape, no
  file over 25 MB, the licence fields) and the document quality (best effort: the Markdown links, the paths in code
  spans, the commands, the wording). AGENTS.md says what each tier promises.

The workflow runs only what needs neither FreeCAD nor a Mac: the typecheck, the site build and its static checks
(links, names, limits, the public-site files, `_headers`, the source link, the third-party notices). The full `names`
check, which also reads every download in Chrome, stays a local gate before a push.

## Pull requests

- Say what changed and why, and paste the output of the gates you ran, with their times.
- A new check comes with its negatives; a new fit with its coupon and one named parameter; a new third-party component
  with its notice (`generator/demo/notices.mjs`; then, from `generator/`, `node --import ./deps.mjs demo/notices.mjs --write`).
- Keep the READMEs in step with the code. Pull requests are built and checked, never deployed: merging to `main`
  deploys the site.

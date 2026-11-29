# Contributing

Thanks for helping. The rules behind this page are in [AGENTS.md](AGENTS.md).

## Set up

- Node at the version in `.node-version`. `sh generator/scripts/setup.sh` installs the dependencies from the lock file
  into `~/.cache/dowel-replicad` (or `$DOWEL_REPLICAD_DEPS`), outside the working tree.
- The page checks need Google Chrome; the shelf bracket and the main page's drawings need FreeCAD 1.1.4 at
  `/Applications/FreeCAD.app`; the main page's pipeline needs its own Python (`sh web/setup.sh`, needs `uv`).
- Serve the whole site locally: `npm --prefix generator run dev` (http://127.0.0.1:8770/). Build it only:
  `npm --prefix generator run build:site` (into `dist/`, which must not exist or be empty).

## Checks

Run the checks of what you changed. Each prints the time of every stage (at most 30 s each, 2 minutes a script). The
local gates run on macOS for now.

- The parts: `sh generator/scripts/check.sh`, `sh generator/scripts/check-rail.sh`,
  `sh generator/scripts/check-accessories.sh`.
- The generator page, after those three: `sh generator/scripts/page.sh`, `sh generator/scripts/page-values.sh`,
  `sh generator/scripts/page-kit.sh`.
- The built site: `sh generator/scripts/site-check.sh`. The main page: `sh web/check.sh`.
- The shelf bracket: `shelf-bracket/check.py` in FreeCAD's Python (see [README.md](README.md#build)).
- Every opt-in path (the `--full` sweeps, the explore sweeps, the main page's full collision check): `sh check-full.sh`,
  before a push that changes what those paths read.
- What the repository publishes: `sh check-public.sh`, after committing and before every push. [AGENTS.md](AGENTS.md)
  says what it checks.

The workflow (`.github/workflows/deploy.yml`) runs only what needs neither FreeCAD nor a Mac: `check-public.mjs`, the
typecheck, the site build twice (the same bytes) and the built site's static checks.

## Pull requests

- Say what changed and why, and paste the output of the checks you ran, with their times.
- A new check comes with its negatives; a new fit with its coupon and one named parameter; a new third-party component
  with its notice (`generator/demo/notices.mjs`).
- Keep the READMEs in step with the code. Pull requests are built and checked, never deployed: a merge to `main`
  deploys the site.

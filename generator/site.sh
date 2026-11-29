#!/bin/sh
# The whole site, dowels.prepor.dev, locally: the main page (from the site folder, ../web) and
# the generator page, built into the dependency cache as plain static files (deployable as they are: the folder it
# prints is the whole site) and served on http://127.0.0.1:8770/ (the generator: /generator/). Ctrl-C stops it; restart
# it after a change. PORT=... for another port. Needs `sh setup.sh` once. Nothing is deployed.
set -eu
cd "$(dirname "$0")"
exec node --import ./deps.mjs demo/serve.mjs --port "${PORT:-8770}"

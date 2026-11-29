#!/bin/sh
# The generator page as before on http://127.0.0.1:8765/generator/ : the whole site (sh site.sh) on the old port, built
# at start (restart it after a change), Ctrl-C stops it. Needs `sh setup.sh` once. Its checks: page.sh, page-values.sh, page-kit.sh.
set -eu
cd "$(dirname "$0")"
exec node --import ./deps.mjs demo/serve.mjs --port 8765 "$@"

#!/bin/sh
# Build the full static site (../web + /generator/) into the dependency cache and serve locally on http://127.0.0.1:8770/.
# Restart after edits; override port with PORT=... Requires `sh generator/scripts/setup.sh` once.
set -eu
cd "$(dirname "$0")/.."
exec node --import ./deps.mjs demo/serve.mjs --port "${PORT:-8770}"

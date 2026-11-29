#!/bin/sh
# Install pinned npm dependencies outside the working tree into $DOWEL_REPLICAD_DEPS (default: ~/.cache/dowel-replicad).
# deps.mjs resolves bare imports from that directory.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
DEPS=${DOWEL_REPLICAD_DEPS:-$HOME/.cache/dowel-replicad}
mkdir -p "$DEPS"
cp "$HERE/package.json" "$HERE/package-lock.json" "$DEPS/"
(cd "$DEPS" && npm ci --no-audit --no-fund)
echo "dependencies in $DEPS"

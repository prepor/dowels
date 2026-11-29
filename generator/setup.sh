#!/bin/sh
# Install the pinned dependencies OUTSIDE the project folder: node_modules and the venv stay out of the source tree.
# deps.mjs resolves bare imports from the cache (the ESM stand-in for NODE_PATH); parity/*.py use the venv there (trimesh) or FreeCAD's own Python.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
DEPS=${DOWEL_REPLICAD_DEPS:-$HOME/.cache/dowel-replicad}
mkdir -p "$DEPS"
cp "$HERE/package.json" "$HERE/package-lock.json" "$DEPS/"
(cd "$DEPS" && npm ci --no-audit --no-fund)
[ -x "$DEPS/venv/bin/python" ] || uv venv --python 3.13 "$DEPS/venv"
uv pip install --python "$DEPS/venv/bin/python" -r "$HERE/parity/requirements.txt"
echo "dependencies in $DEPS"

#!/bin/sh
# The site's Python: a fresh venv in ~/.cache/dowel-web/venv (outside the checkout; DOWEL_WEB_CACHE overrides
# the cache) with exactly the packages pinned in requirements.txt, on Python 3.14.7. Needs uv. Run it once, and again
# after requirements.txt changes: py.sh and check.sh refuse a venv that does not match it. The checks also need
# FreeCAD (/Applications/FreeCAD.app), Google Chrome, and the generator's dependencies (sh ../generator/scripts/setup.sh).
set -eu
. "$(dirname "$0")/lib.sh"
command -v uv > /dev/null || { echo "setup.sh needs uv (brew install uv)" >&2; exit 1; }
mkdir -p "$CACHE"
rm -rf "$VENV"
uv venv --quiet --python "$PYTHON_VERSION" "$VENV"
uv pip sync --quiet --python "$PY" "$WEB/requirements.txt"
stamp > "$VENV/.dowel-web-stamp"
echo "the site's Python: $PY ($("$PY" --version); $(uv pip freeze --python "$PY" 2> /dev/null | wc -l | tr -d ' ') packages, as pinned)"

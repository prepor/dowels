#!/bin/sh
# Run the site's Python (the pinned venv from setup.sh), e.g. sh py.sh hero-variants/h2.py check
. "$(dirname "$0")/lib.sh"
need_venv
exec "$PY" "$@"

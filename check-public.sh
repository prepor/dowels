#!/bin/sh
# What this repository publishes, checked before every push (AGENTS.md), in two tiers. The privacy guard (strict,
# fails closed, no dependency): no symbolic link, every document on its list, no notes, every file of a kind the check
# knows, no home path or login name in any file's path or bytes or the zlib streams and zip members in them, no contiguous credential
# shape, no file over 25 MB, the licence fields. The document quality (best effort; markdown-it from the dependency
# folder): the Markdown links, the paths in code spans, the documented commands, the wording. Each part prints its
# time and runs its negatives; about a second. check-public.mjs's header states exactly what each tier promises.
set -eu
cd "$(dirname "$0")"
exec node check-public.mjs

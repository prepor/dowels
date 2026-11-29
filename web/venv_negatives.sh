#!/bin/sh
# need_venv's negatives (check.sh), on a disposable copy of the venv setup.sh built: an APFS clone (cp -c: no space),
# removed afterwards. Nothing is installed, so they need nothing setup.sh did not provision: no uv cache, no network
# (they once installed packaging 25.0 and six, which only a lucky uv cache held). The fixtures
# are made in the copy: a version edited in its METADATA, a small dist-info of our own. The good copy must pass; then
# each break must fail with its own problem, and is put right before the next:
#   - a directory in a recorded module file's place (exists() let it pass);
#   - files of a package deleted, its dist-info kept;
#   - a package at another version (its METADATA says 25.0);
#   - a package not in requirements.txt (dowel-extra, a dist-info of our own);
#   - the stamp changed;
#   - the guard pinned to another Python than the venv's (PYTHON_VERSION);
#   - the interpreter swapped for another Python (the first other one on the machine);
#   - and last, fonttools really uninstalled (uv pip uninstall).
# Prints the time of every case.
set -eu
cd "$(dirname "$0")"
. ./lib.sh
need_venv                                        # the copy is made from the pinned venv
T=$(mktemp -d "${TMPDIR:-/tmp}/dowel-venv-negatives.XXXXXX")
trap 'rm -rf "$T"' EXIT
t=$(now)
cp -cR "$VENV" "$T/venv" 2> /dev/null || { rm -rf "$T/venv"; cp -R "$VENV" "$T/venv"; }
VENV=$T/venv
PY=$VENV/bin/python
SP=$VENV/lib/python${PYTHON_VERSION%.*}/site-packages
mkdir "$T/aside"
echo "  a copy of the venv in $VENV ($(perl -e "printf '%.2f', $(now) - $t") s)"
fail=0
ms() { perl -MTime::HiRes=time -e 'printf "%.3f", time'; }
# case <label> <the problem it must report: a grep pattern, or PASS> (need_venv runs in a subshell: it exits)
case_() {
  t=$(ms)
  if out=$( (need_venv) 2>&1 ); then got=passed; else got=failed; fi
  dt=$(perl -e "printf '%.3f', $(ms) - $t")
  if [ "$2" = PASS ]; then
    [ $got = passed ] && echo "  $1: passes ($dt s)" || { echo "  $1: FAILS: $out"; fail=1; }
  elif [ $got = failed ] && printf '%s\n' "$out" | grep -q -- "$2"; then
    echo "  negative, $1: caught: $(printf '%s\n' "$out" | grep -- "$2" | head -1) ($dt s)"
  else
    echo "  negative, $1: MISSED (need_venv $got: $(printf '%s' "$out" | tr '\n' ' '))"; fail=1
  fi
}
case_ 'the copy as setup.sh built it' PASS

M=$SP/fontTools/ttLib/__init__.py
mv "$M" "$T/aside/init.py"; mkdir "$M"
case_ 'a directory in fontTools/ttLib/__init__.py'"'"'s place' \
  '^fonttools: 1 of its recorded files missing or not a file, e.g. fontTools/ttLib/__init__.py (a directory)'
rmdir "$M"; mv "$T/aside/init.py" "$M"

mv "$SP/fontTools/ttLib" "$T/aside/ttLib"
case_ 'fontTools/ttLib deleted, its dist-info kept' \
  '^fonttools: [0-9]* of its recorded files missing or not a file, e.g. fontTools/ttLib/.* (missing)'
mv "$T/aside/ttLib" "$SP/fontTools/ttLib"

D=$(ls -d "$SP"/packaging-*.dist-info)
cp "$D/METADATA" "$T/aside/METADATA"
sed 's/^Version: .*/Version: 25.0/' "$T/aside/METADATA" > "$D/METADATA"
mv "$D" "$SP/packaging-25.0.dist-info"
case_ 'packaging at 25.0 (its METADATA)' '^packaging: 25.0 installed, pinned 26.3'
mv "$SP/packaging-25.0.dist-info" "$D"; cp "$T/aside/METADATA" "$D/METADATA"

X=$SP/dowel_extra-1.0.dist-info
mkdir "$X"
printf 'Metadata-Version: 2.1\nName: dowel-extra\nVersion: 1.0\n\n' > "$X/METADATA"
echo uv > "$X/INSTALLER"
echo 'print("dowel-extra")' > "$SP/dowel_extra.py"
printf 'dowel_extra.py,,\ndowel_extra-1.0.dist-info/METADATA,,\ndowel_extra-1.0.dist-info/INSTALLER,,\ndowel_extra-1.0.dist-info/RECORD,,\n' > "$X/RECORD"
case_ 'dowel-extra installed, not in requirements.txt' '^dowel-extra: installed (1.0) but not in requirements.txt'
rm -rf "$X" "$SP/dowel_extra.py"

cp "$VENV/.dowel-web-stamp" "$T/aside/stamp"
echo changed >> "$VENV/.dowel-web-stamp"
case_ 'the stamp changed' 'its stamp is not'
cp "$T/aside/stamp" "$VENV/.dowel-web-stamp"

pinned=$PYTHON_VERSION
PYTHON_VERSION=3.14.6
case_ "the guard pinned to Python 3.14.6, the venv's is $pinned" "^Python $pinned, not 3.14.6"
PYTHON_VERSION=$pinned

was=$(readlink "$PY")
other=""
for c in "$(uv python find 3.13 2> /dev/null || true)" "$(uv python find 3.12 2> /dev/null || true)" /usr/bin/python3; do
  if [ -n "$c" ] && [ -x "$c" ] && v=$("$c" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2> /dev/null) &&
     [ "$v" != "$PYTHON_VERSION" ]; then other=$c; break; fi
done
if [ -n "$other" ]; then
  ln -sf "$other" "$PY"
  case_ "the interpreter swapped for Python $v ($other)" "^Python $v, not $PYTHON_VERSION"
  ln -sf "$was" "$PY"
else
  echo "  negative, the interpreter swapped: no other Python on this machine to swap in (the pinned-Python case covers the comparison)"
fi

case_ 'the copy put right again' PASS
uv pip uninstall --quiet --offline --python "$PY" fonttools
case_ 'fonttools uninstalled (uv pip uninstall)' '^fonttools: missing'
[ $fail = 0 ] && echo "venv guard: OK" || { echo "venv guard: FAIL"; exit 1; }

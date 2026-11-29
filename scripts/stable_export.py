"""Exports that change only when the geometry does, and the licence every native model carries.

A STEP written again holds a new timestamp (FILE_NAME's date) and the OpenCascade translator's export counter (how many
exports came before it in the session) even when nothing else changed. write_step() keeps the file already there in
that case, so a rebuild that changes nothing leaves every STEP byte for byte (rail_clamp.py and shelf_bracket.py keep
their own copy of this rule). Call it where the STEP is written, before anything hashes the file.

set_licence() gives a FreeCAD document the project's licence for its parts and drawings: CC BY 4.0, in FreeCAD's own
License and LicenseURL fields (LICENSE-CC-BY-4.0.txt; check-public.sh checks every tracked document).
"""
import re
from pathlib import Path

LICENSE = 'CC BY 4.0'
LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/'


def set_licence(doc):
    doc.License = LICENSE
    doc.LicenseURL = LICENSE_URL


def undated(b):
    """A STEP's bytes without its timestamp and the translator's export counter."""
    return re.sub(rb"(STEP translator [\d.]+) \d+'", rb"\1 #'", re.sub(rb"FILE_NAME\('([^']*)','[^']*'", rb"FILE_NAME('\1',''", b))


def write_step(path, export, normalize=None):
    """export(file name) writes a STEP; it lands at `path` unless the file there differs from it only by the timestamp
    and the export counter (after `normalize`, if given, on the new bytes). Returns True when the file changed."""
    path = Path(path)
    new = path.with_name(path.stem + '.new.step')
    export(str(new))
    if normalize:
        new.write_bytes(normalize(new.read_bytes()))
    if path.exists() and undated(path.read_bytes()) == undated(new.read_bytes()):
        new.unlink()
        return False
    new.replace(path)
    return True

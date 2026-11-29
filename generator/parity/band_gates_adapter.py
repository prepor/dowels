"""Run scripts/wall_clamp_check.py against the generator's band parts: the gate logic unchanged, the source patched in
memory (the file on disk is never touched). FreeCAD's Python (parity.sh --full runs it through band_gates.py):

    /Applications/FreeCAD.app/Contents/Resources/bin/python parity/band_gates_adapter.py

The check reopens cad/wall-clamp/wall-clamp.FCStd and measures `parts[code]` (the native solids), the print STLs and
the STEP files named in the manifest. This adapter executes the check's source with three substitutions, each asserted
to match exactly once, so a changed check fails here instead of silently testing something else:
  1. after `parts = {...}`: the four band parts become the replicad solids (out/band/band-*.step), and the manifest's
     STL and STEP paths for them point to out/band/ (the nut-pocket coupon stays FreeCAD's: the generator's, family nut-coupon, has its own parity);
  2. the STEP round-trip workers run this adapter (so they see the same substitution);
  3. the report goes, whole, to out/band/checks-replicad.json, never to the committed record (scripts/records.py).
(out/ is $DOWEL_OUT when set, as for every script that reads or writes it.)
Everything else (construction-tool references, hardware, the coupon) still comes from the FreeCAD document, so the gates
that measure those are partial for the replicad parts. Nothing outside out/ is written; the document is never saved.

--edge-along 1e-9 (opt-in) also replaces the check's EDGE_ALONG = 1e-12 mm (a roof edge whose ends differ less than
this runs along the layer lines) and writes out/band/checks-replicad-edge-along.json: one replicad roof edge carries
2.8e-12 mm of vertex noise, which the as-is gate rejects (parity/band_gates.py KNOWN).

Exit status: 0 / 1 as the check itself (PASS / FAIL); 3 for any crash outside the check's own sys.exit (a plain
Python traceback would also exit 1 and look like the check's FAIL); 2 if the check returns without exiting.
Test hook: --inject-crash-after-report raises right after the report is written (parity/band_gates.py must
then fail).
"""
import os
import traceback
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]          # generator/
ROOT = HERE.parent                                  # Dowel Wall Storage
OUT = Path(os.environ.get('DOWEL_OUT', HERE / 'out')).resolve() / 'band'   # DOWEL_OUT: another out/
CHECK = ROOT / 'scripts/wall_clamp_check.py'
CODES = ('band-support', 'band-front', 'band-cover', 'band-cap')


def override(parts, PARTS, Part):
    for code in CODES:
        step = OUT / f'{code}.step'
        shape = Part.read(str(step))
        parts[code] = shape.Solids[0] if len(shape.Solids) == 1 else shape
        PARTS[code]['step'] = here(step)
        PARTS[code]['stl'] = here(OUT / f'{code}.stl')
    print('adapter: band parts, STLs and STEPs replaced by the replicad output in', here(OUT), flush=True)


def here(p):
    """`p` as the check reads it (ROOT / it): relative inside the project, whole outside it (DOWEL_OUT elsewhere)."""
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


SUBSTITUTIONS = [
    ("parts = {code: doc.getObject(rec['object']).Shape for code, rec in PARTS.items()}\n",
     "parts = {code: doc.getObject(rec['object']).Shape for code, rec in PARTS.items()}\n"
     "_replicad_override(parts, PARTS, Part)\n"),
    ("[sys.executable, str(Path(__file__).resolve()), '--step-worker', ','.join(job)]",
     "[sys.executable, _ADAPTER, '--step-worker', ','.join(job)]"),
    ("print(records.say(CAD / 'checks.json', records.write(CAD / 'checks.json', report, ok=not failed, commit=not FULL, default=str)))\n",
     "(_OUT / 'checks-replicad.json').write_text(json.dumps(report, indent=2, default=str) + '\\n')\n"),
]

EDGE_ALONG = sys.argv[sys.argv.index('--edge-along') + 1] if '--edge-along' in sys.argv else None
if '--inject-crash-after-report' in sys.argv:
    SUBSTITUTIONS.append(("print(f\"{report['status']}: {len(results) - len(failed)} pass",
                          "raise RuntimeError('injected crash after the report (--inject-crash-after-report)')\n"
                          "print(f\"{report['status']}: {len(results) - len(failed)} pass"))
if EDGE_ALONG:
    float(EDGE_ALONG)
    SUBSTITUTIONS += [('EDGE_ALONG = 1e-12 ', f'EDGE_ALONG = {EDGE_ALONG} '),
                      ("(_OUT / 'checks-replicad.json')", "(_OUT / 'checks-replicad-edge-along.json')")]
source = CHECK.read_text()
for old, new in SUBSTITUTIONS:                        # each on the text the ones before it made
    if source.count(old) != 1:
        sys.exit(f'adapter: the check changed, expected exactly one {old[:60]!r}')
    source = source.replace(old, new)
glob = dict(__name__='__main__', __file__=str(CHECK), _replicad_override=override, _ADAPTER=str(Path(__file__).resolve()),
            _OUT=OUT)
try:
    exec(compile(source, str(CHECK), 'exec'), glob)
except SystemExit:
    raise                                   # the check's own verdict (or a worker's)
except BaseException:                       # noqa: BLE001 -- a crash must not look like the check's FAIL
    traceback.print_exc()
    sys.exit(3)
sys.exit(2)                                 # the check always ends with sys.exit

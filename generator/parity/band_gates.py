"""wall_clamp_check.py on the generator's band parts (parity.sh --full).   python3 parity/band_gates.py [--edge-along 1e-9]

As-is (default): runs parity/band_gates_adapter.py (FreeCAD's Python) without the EDGE_ALONG relaxation and passes
only if BOTH hold:
  - the adapter exits with status 1, the check's own FAIL (a crash anywhere outside the gates exits 3, a check that
    returns without its verdict 2, a clean PASS 0: each fails here);
  - the freshly written out/band/checks-replicad.json (the old one is deleted first) lists exactly KNOWN as failed.
With --edge-along 1e-9: the adapter must exit 0, every gate passing (the first replicad experiment found which gates that makes partial).
A gate that crashes is recorded by the check as a failed gate, so it shows up in the report's list.
Extra arguments go to the adapter: `--inject-crash-after-report` must make this script fail (the review's injection).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FREECAD_PY = '/Applications/FreeCAD.app/Contents/Resources/bin/python'
RELAXED = '--edge-along' in sys.argv
OUT = Path(os.environ.get('DOWEL_OUT', HERE / 'out')).resolve()   # DOWEL_OUT: another out/ (the adapter writes there too)
REPORT = OUT / 'band' / ('checks-replicad-edge-along.json' if RELAXED else 'checks-replicad.json')
KNOWN = [] if RELAXED else ['bridge_spans_anchored_or_short_cantilever']   # 2.76e-12 mm vertex noise vs EDGE_ALONG 1e-12

REPORT.unlink(missing_ok=True)
run = subprocess.run([FREECAD_PY, str(HERE / 'parity/band_gates_adapter.py'), *sys.argv[1:]], capture_output=True, text=True)
print('\n'.join(run.stdout.splitlines()[-3:]))
failed = json.loads(REPORT.read_text())['failed'] if REPORT.exists() else None
problems = []
if run.returncode != (0 if RELAXED else 1):
    problems.append(f'adapter exit status {run.returncode}, expected {0 if RELAXED else 1}')
    print(run.stderr[-1500:])
if failed != KNOWN:
    problems.append(f'report failed {failed}, expected exactly {KNOWN}' if failed is not None else 'no fresh report')
print(f"{'FAIL' if problems else 'PASS'} {'EDGE_ALONG 1e-9' if RELAXED else 'as-is'}: exit {run.returncode}, failed {failed}"
      + ''.join(f'\n    {p}' for p in problems))
sys.exit(1 if problems else 0)

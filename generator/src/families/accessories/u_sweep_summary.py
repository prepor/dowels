"""The --full sweep of the offered U region (check-u-holder.sh --full), summarised: every u-sweep-* specimen's verdict
and generic front spreading, the worst points (the least margin to the spreading limit), into
out/holders/sweep-u-summary.json (ignored). The worst become default-gate specimens (holderCases.ts).

    python3 -B src/families/accessories/u_sweep_summary.py            (from generator/, after the --full run)
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
GEN = Path(__file__).resolve().parents[3]
OUT = Path(os.environ.get('DOWEL_OUT', GEN / 'out')).resolve()
run = json.loads((OUT / 'accessories/run-u-dimensions.json').read_text())
if not run.get('full'):
    sys.exit('run-u-dimensions.json is not a --full run')
rows, failed = [], []
for path in sorted((OUT / 'holders').glob('u-*.json')):
    if path.name.endswith('.checks.json') or path.stem.startswith('u-beyond'):
        continue
    checks = path.with_suffix('.checks.json')
    rec = json.loads(path.read_text())
    if not checks.exists():
        failed.append(path.stem)
        continue
    c = json.loads(checks.read_text())
    spread = c['gates']['mechanics']['screens']['spread']
    front = c['gates']['mechanics']['fe']['cases']['generic-front/none']
    rows.append(dict(case=path.stem, dimensions=rec['requested']['u'], ok=c['ok'], d40=spread['measured']['d40'],
                     d70=spread['measured']['d70'], margin_d40=spread['margin']['d40'], margin_d70=spread['margin']['d70'],
                     down=front['down'], sigma_along=front['sigma_along']))
failed += [r['case'] for r in rows if not r['ok']]
worst = {k: sorted(rows, key=lambda r: r[f'margin_{k}'])[:5] for k in ('d40', 'd70')}
limit = json.loads((OUT / 'holders/u-default.checks.json').read_text())['gates']['mechanics']['screens']['spread']
out = dict(run=dict(ok=run['ok'], seconds=run['seconds'], uptime=run['uptime'], checks=len(run['checks'])),
           limit=limit['limit'], default=limit['default'], mesh_tolerance=limit['mesh_tolerance'], points=len(rows),
           sweep_points=sum(r['case'].startswith('u-sweep-') for r in rows), failed=failed,
           least_margin=dict(d40=worst['d40'][0]['margin_d40'], d70=worst['d70'][0]['margin_d70']),
           worst=worst, rows=sorted(rows, key=lambda r: r['case']))
(OUT / 'holders/sweep-u-summary.json').write_text(json.dumps(out, indent=1) + '\n')
print(f"{'FAIL' if failed or not run['ok'] else 'PASS'} U sweep: {len(rows)} specimens ({out['sweep_points']} sweep points), "
      f"failed {failed}; least margin d40 {out['least_margin']['d40']:.4f} mm ({worst['d40'][0]['case']}), d70 "
      f"{out['least_margin']['d70']:.4f} mm ({worst['d70'][0]['case']})")
sys.exit(1 if failed or not run['ok'] else 0)

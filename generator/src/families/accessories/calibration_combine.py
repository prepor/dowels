"""Require all six independently checked ring specimens; preserve full per-face sampling and global fit rules."""
import json
import os
from pathlib import Path
import time
t=time.time();load0=os.getloadavg()[0]
here=Path(__file__).resolve().parent;root=Path(os.environ.get('DOWEL_OUT','out'))/'accessories/calibration'
for endpoint in ('default','loose','tight'):
    key=f'ring-{endpoint}'
    parts=[json.loads((root/f'{key}-check-{i}.json').read_text()) for i in range(3)]
    inputs={name:(root/f'{key}.{name}').stat().st_mtime_ns for name in ('step','stl','json')}
    inputs.update(check=(here/'calibration_check.py').stat().st_mtime_ns,
                  source=(here.parents[3]/'scripts/ring_holder_check.py').stat().st_mtime_ns)
    assert all(p['ok'] and p['group']==i and p['inputs']==inputs and len(p['specimens'])==2 for i,p in enumerate(parts))
    rows=[row for p in parts for row in p['specimens']]
    assert [r['notches'] for r in rows]==list(range(1,7))
    ordered=sorted((r['fit']['offsetPerSide'] for r in rows),reverse=True)
    assert ordered[0]-ordered[-1]>=.8-1e-9 and all(a-b>=.2-1e-9 for a,b in zip(ordered,ordered[1:]))
    index=min(range(6),key=lambda i:abs(ordered[i]));assert abs(ordered[index])<1e-9 and index<3
    result=dict(ok=True,specimens=rows,inputs=inputs,group_seconds=[p['seconds'] for p in parts])
    (root/f'{key}-check.json').write_text(json.dumps(result,indent=1)+'\n')
print(f'PASS combine all calibration ring specimens: {time.time()-t:.2f} s, load {[load0,os.getloadavg()[0]]}')

"""Require both complete directions per entry case, then combine their source-model maxima."""
import json
import os
from pathlib import Path
import sys
import time
from entry_signature import signature
t=time.time();load0=os.getloadavg()[0];cases=json.loads(sys.argv[1])
for name,case,fraction in cases:
    path=Path(name);stem=f'.entry-{case}-{float(fraction):g}'
    halves=[json.loads(path.with_suffix(f'{stem}-{d}.json').read_text()) for d in ('push','pull')]
    sig=signature(path,case,fraction)
    assert all(r['ok'] and r['signature']==sig and r['direction']==d and r['stations']==110
               for r,d in zip(halves,('push','pull'))),'Missing/stale/incomplete entry direction'
    peak=max(halves,key=lambda r:r['entry']['eps'])  # push wins ties, as in the source's strict > comparison
    entry={k:max(r['entry'][k] for r in halves) for k in ('eps','push','pull','x_max')}
    entry['peak_station']=peak['entry']['peak_station']
    record={k:v for k,v in halves[0].items() if k not in ('direction','entry','seconds','load')}
    record.update(entry=entry,directions=['push','pull'],direction_seconds=[r['seconds'] for r in halves])
    path.with_suffix(f'{stem}.json').write_text(json.dumps(record,indent=1)+'\n')
print(f'PASS combine {len(cases)} complete entry cases: {time.time()-t:.2f} s, load {[load0,os.getloadavg()[0]]}')

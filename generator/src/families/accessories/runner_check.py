"""The shared build's orchestration (src/build.ts) with a part process that runs out of time: a clean failed part and a
non-zero exit, never a traceback, and a record a killed earlier run left behind never revives it. The real
orchestration runs, with DOWEL_BUILD_LIMIT_MS short enough that every process is stopped."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
here=Path(__file__).resolve().parent;gen=here.parents[2]
start=time.time();load0=os.getloadavg()[0];rows=[]
for stale in (False,True):
    with tempfile.TemporaryDirectory(prefix='accessories-runner-') as tmp:
        out=Path(tmp)/'run';(out/'accessories').mkdir(parents=True)
        if stale:(out/'accessories/part-u-holder.json').write_text(json.dumps({'ok':True,'step':'accessories/u-holder.step'}))
        r=subprocess.run(['node','--import','./deps.mjs','src/build.ts','--family','accessories','--out',str(out)],cwd=gen,
                         env={**os.environ,'DOWEL_BUILD_LIMIT_MS':'300'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
        build=json.loads((out/'accessories/build.json').read_text())
        assert r.returncode==1,r.stdout[-2000:]
        assert not build['parts']['u-holder']['ok'],build['parts']['u-holder']
        assert 'stopped after' in r.stdout and 'Traceback' not in r.stdout,r.stdout[-2000:]
        rows.append(dict(stale_prior_record=stale,exit_code=r.returncode,u_holder=build['parts']['u-holder'],ok=True))
result=dict(ok=True,cases=rows,seconds=time.time()-start,load=[load0,os.getloadavg()[0]])
dest=Path(os.environ.get('DOWEL_OUT',gen/'out'))/'accessories';dest.mkdir(parents=True,exist_ok=True)
(dest/'runner-negatives.json').write_text(json.dumps(result,indent=1)+'\n')
print(f'PASS shared build timeout / stale-record negatives: {result["seconds"]:.2f} s, load {result["load"]}')

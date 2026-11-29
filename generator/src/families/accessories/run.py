"""The accessories' check groups, each its own budgeted command. Run from generator/:
  python3 -B src/families/accessories/run.py build|parity|parity-mesh|hooks|u-dimensions|ring-dimensions|ring-holder|ring-entry|calibration-build|calibration-check|calibration-fits [--full]
Each check <=30s (for most groups one worker process; for u-dimensions / ring-dimensions every check inside the
long-lived workers of holder_runner.py, timed from its own start); each default command <=120s. Load recorded.
Build, parity and parity-mesh run the shared harness (src/build.ts with the U holder in stages,
parity/brep.py, parity/mesh.py in two parts); the others are this family's own groups.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
GEN=HERE.parents[2]
os.chdir(GEN)
BASE='src/families/accessories/'
FC='/Applications/FreeCAD.app/Contents/Resources/bin/python'
PY=str(Path(os.environ.get('DOWEL_REPLICAD_DEPS') or Path.home()/'.cache/dowel-replicad')/'venv/bin/python')   # the parity venv, in the dependency folder
OUT=Path(os.environ.get('DOWEL_OUT',GEN/'out')).resolve()   # the dimension suites read and write here (DOWEL_OUT)
NODE=['node','--import','./deps.mjs']
CODES=['hook-j','hook-j-deep','hook-horn-35','hook-horn-45','hook-soft-35','hook-soft-45','hook-soft-55',
       'ring-holder','u-holder','fit-coupon','fit-coupon-2','ring-coupon']
CALIBRATIONS=[(k,e) for k in ('dovetail','cover-plug','ring') for e in ('default','loose','tight')]
start=time.time();full='--full' in sys.argv
endpoint=sys.argv[sys.argv.index('--endpoint')+1] if '--endpoint' in sys.argv and sys.argv.index('--endpoint')+1<len(sys.argv) else ('' if '--endpoint' in sys.argv else 'default')
if endpoint not in ('default','loose','tight'):raise SystemExit(f'FAIL run.py --endpoint {endpoint!r}: default, loose or tight')
timings=[]
uptime=subprocess.check_output(['uptime'],text=True,timeout=10).strip()
print(uptime,flush=True)


def run(job):
    label,cmd=job;t=time.time();load=os.getloadavg()[0]
    try:
        r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=30,
                         env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','VECLIB_MAXIMUM_THREADS':'1'})
        success,output=r.returncode==0,r.stdout
        if not success:output+=f"\nWorker exit code: {r.returncode}"
    except subprocess.TimeoutExpired as e:
        success=False
        output=(e.stdout.decode(errors='replace') if isinstance(e.stdout,bytes) else e.stdout or '')+'\nCheck exceeded 30 seconds; worker stopped.'
    dt=time.time()-t
    ok=success and dt<=30
    return {'check':label,'command':cmd,'ok':ok,'seconds':round(dt,2),'load':[load,os.getloadavg()[0]],'output':output}


def batch(jobs,workers=4):
    failed=False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for f in as_completed([pool.submit(run,j) for j in jobs]):
            r=f.result();timings.append(r)
            print(f'{"PASS" if r["ok"] else "FAIL"} {r["check"]}: {r["seconds"]} s, load {r["load"]}',flush=True)
            if not r['ok']:print(r['output'],flush=True);failed=True
    return not failed


mode=sys.argv[1]
ok=True
if mode=='build':
    # the shared build (every part its own process, the U holder in stages: src/build.ts), then this family's
    # controls; the build's own timeout / stale-record negative runs the real orchestration with a short limit
    ok=batch([('typecheck',['node','typecheck.mjs']),('build accessories (shared, U staged)',NODE+['src/build.ts','--family','accessories'])])
    if ok:ok=batch([(f'coupon controls {c}',NODE+[BASE+'controls.ts',c]) for c in ['tight','zero','ring-holder']]
             +[('fit policy',NODE+[BASE+'fit_policy_check.ts']),('build timeout negatives',[sys.executable,'-B',BASE+'runner_check.py'])])
elif mode in ('u-dimensions','ring-dimensions'):
    # Long-lived workers (holder_runner.py): the generator's specimens on three OCCT workers, each specimen's FreeCAD
    # checks as soon as its export passes; every check timed and stopped at 30 s on its own, from its own start.
    # The U holder's load cases solve at once in three shared CalculiX slots (memory), its interface loads meanwhile.
    sys.path.insert(0,str(HERE))
    from holder_runner import pipeline
    prefix=mode.split('-')[0]+'-'
    specimens=json.loads(subprocess.check_output(NODE+['--input-type=module','-e',
        f"import {{HOLDER_CASES}} from './{BASE}holderCases.ts'; console.log(JSON.stringify(Object.keys(HOLDER_CASES).filter(k=>k.startsWith('{prefix}'))))"],
        text=True,timeout=30))                              # (bounded, as every wait here)
    # the region sweeps (u-sweep-*) only with --full
    specimens=[s for s in specimens if full or not s.startswith(prefix+'sweep-')]
    # the slowest first: the tallest U and the default ring with its negatives
    specimens.sort(key=lambda s:(s not in ('u-tall-narrow-mouth','ring-default'),s.startswith('u-beyond')))
    def keep(row):
        timings.append(row)
        print(f'{"PASS" if row["ok"] else "FAIL"} {row["check"]}: {row["seconds"]} s, load {[round(x,1) for x in row["load"]]}',flush=True)
        if not row['ok']:print(row.get('output',''),flush=True)
    u=mode=='u-dimensions'
    # the runner's own negatives first (fake workers, a 1 s limit): an overrun is stopped, a death or a failure fails
    summary='the runner negatives failed'
    ok=batch([('holder runner negatives',[sys.executable,'-B',BASE+'holder_runner_check.py'])])
    # --full (the U region sweep, minutes): fewer workers and solver slots, so its process tree stays under 6 GB
    # (8.0 GB with the default's three, three and three); each check then may take up to 120 s
    if ok:ok,summary=pipeline(specimens,NODE+[BASE+'holder_build.ts','--serve'],[FC,'-B',BASE+'holder_check.py','--serve'],
                        lambda s:str(OUT/'holders'/f'{s}.step'),gen_workers=2 if full else 3,
                        fc_workers=(2 if full else 3) if u else 4,
                        fe_slots=2 if full else 3,deadline=3600 if full else 120,record=keep,
                        check_limit=120 if full else None,
                        quota=((3,6) if full else (4,12)) if u else (8,20))   # retired and replaced: OCCT leaks ~70 MB a U build
    if not ok:print('FAIL',json.dumps(summary),flush=True)
elif mode=='calibration-build':
    ok=batch([(f'calibration {k}/{e}',NODE+[BASE+'calibration_build.ts',k,e]) for k,e in CALIBRATIONS if k!='ring']
             +[(f'calibration ring {e}/{g}',NODE+[BASE+'calibration_build.ts','ring',e,str(g)])
               for e in ('default','loose','tight') for g in range(3)])
    if ok:ok=batch([(f'assemble calibration ring {e}',[FC,'-B',BASE+'calibration_export.py',e]) for e in ('default','loose','tight')])
elif mode=='calibration-check':
    ok=batch([(f'calibration print {k}/{e}',[FC,'-B',BASE+'calibration_check.py',f'{k}-{e}']) for k,e in CALIBRATIONS if k!='ring']
             +[(f'calibration ring print {e}/{g}',[FC,'-B',BASE+'calibration_check.py',f'ring-{e}','--group',str(g)])
               for e in ('default','loose','tight') for g in range(3)])
    if ok:ok=batch([('combine calibration rings',[sys.executable,'-B',BASE+'calibration_combine.py'])])
elif mode=='calibration-fits':
    ok=batch([(f'production {k}/{i}',NODE+[BASE+'production_check.ts',k,str(i),endpoint])
              for k in ('dovetail','cover-plug','ring') for i in range(6)])
    if ok:ok=batch([(f'production meshes {k}/{endpoint}',[FC,'-B',BASE+'production_mesh.py',k,endpoint])
                    for k in ('dovetail','cover-plug','ring')])
elif mode=='parity':
    # the shared B-rep harness: every part its own process, the swept path and the ring coupon's per-specimen fuzzy
    # XOR (parity/dims_accessories.py), its own controls alongside
    ok=batch([('parity brep accessories (shared)',[FC,'-B','parity/brep.py','--family','accessories']+(['--full'] if full else []))])
elif mode=='parity-mesh':
    # the shared mesh harness in two parts (each its own 30 s budget), merged; B-rep parity first (its fine meshes)
    hooks=[c for c in CODES if c.startswith('hook-')]
    soft=[c for c in hooks if c.startswith('hook-soft')]
    ok=batch([('parity mesh accessories J and Horn hooks',[PY,'-B','parity/mesh.py','--family','accessories','--parts',','.join(c for c in hooks if c not in soft),'--tag','hooks']),
              ('parity mesh accessories Soft J hooks',[PY,'-B','parity/mesh.py','--family','accessories','--parts',','.join(soft),'--tag','soft-hooks']),
              ('parity mesh accessories holders and fit coupons',[PY,'-B','parity/mesh.py','--family','accessories','--parts',
               ','.join(c for c in CODES if c not in hooks and c not in ('ring-coupon','fit-coupon-2')),'--tag','holders']),
              ('parity mesh accessories ring coupon',[PY,'-B','parity/mesh.py','--family','accessories','--parts','ring-coupon,fit-coupon-2','--tag','ring'])],workers=1)
    if ok:ok=batch([('merge accessories mesh parity',[PY,'-B','parity/mesh.py','--family','accessories','--merge','hooks,soft-hooks,holders,ring'])])
elif mode in ('hooks','ring-holder'):
    reaches=[35,45,55] if not full else sorted(set(list(range(35,56,2))+[40.5,50.5,55]))
    jobs=[]
    for kind in (['j','horn','soft'] if mode=='hooks' else []):
        for reach in reaches:
            jobs.append((f'{kind} reach {reach}',NODE+[BASE+'sweep.ts','--kind',kind,'--reach',str(reach)]))
    if mode=='hooks':
        jobs += [(f'rod {d}',NODE+[BASE+'sweep.ts','--rod',str(d),'--mate']) for d in ([19,19.2,19.6,26] if not full else [19,19.05,19.2,19.6,20,22,22.225,24,25.4,26])]
        jobs += [('small rod negative',NODE+[BASE+'sweep.ts','--rod','18','--mate','--negative','small-rod'])]
        jobs += [(f'negative {n}',NODE+[BASE+'sweep.ts','--negative',n]) for n in ['wide-plate','low-arm','behind-plate','thin-root']]
        jobs += [(f'negative {n}',NODE+[BASE+'sweep.ts','--negative',n,'--mate']) for n in ['lift-obstruction','dovetail']]
        jobs += [(f'clearance {d}/{g}',NODE+[BASE+'clearance_check.ts',str(d),str(g)])
                 for d,g in [(19,.25),(19.2,.25),(19.6,.25),(18.99,.25),(21,1.25),(21.2,1.25),(20.99,1.25),(18.3,-.1)]]
        # the U holder's mating runs in the shared sweep (src/sweep.ts --family accessories: 'U holder
        # (staged)' at Ø22), on the body its prepare stages built
    else:
        jobs += [('tight ring negative',NODE+[BASE+'sweep.ts','--kind','ring-holder','--preload','.95','--opening','4.1','--negative','tight-ring'])]
    # Corners of the independent bore / mouth / itemDiameter envelope, plus centre. Ring mechanics is the slow stage.
    for b in (([35,36.5,38,40] if full else [35,40]) if mode=='ring-holder' else []):
        for p in ([.8,.825,.85] if full else [.8,.85]):
            for o in ([3.95,3.975,4] if full else [3.95,4]):jobs.append((f'ring {b}/{p}/{o}',NODE+[BASE+'sweep.ts','--kind','ring-holder','--itemDiameter',str(b),'--preload',str(p),'--opening',str(o)]))
    ok=batch(jobs)
    if ok:
        files=sorted((OUT/'accessories/sweep').glob('*.step'))
        # Only these jobs' cases, excluding negative solids and previous experimental runs.
        selected=[]
        for f in files:
            d=json.loads(f.with_suffix('.json').read_text())
            if (d['kind']=='ring-holder') != (mode=='ring-holder'):continue
            if (d['negative'] and d['negative'] not in ('tight-ring','thin-root')) or d['kind']=='u-holder' or d['rod']!=22:continue
            if d['kind']!='ring-holder' and d['reach'] not in reaches:continue
            if d['kind']=='ring-holder' and not d['negative'] and not full:
                preload=(d['itemDiameter']-d['bore'])/2;opening=(d['itemDiameter']-d['mouth'])/2
                if d['itemDiameter'] not in (35,40) or min(abs(preload-x) for x in (.8,.85))>1e-8 or min(abs(opening-x) for x in (3.95,4))>1e-8:continue
            selected.append((f'mechanics {f.stem}',[FC,'-B',BASE+'mechanics.py',str(f)]+(['--expect-failure'] if d['negative'] in ('tight-ring','thin-root') else [])))
        ok=batch(selected)
elif mode=='ring-entry':
    entries=[];entry_cases=[]
    for itemDiameter in ([35,36.5,38,40] if full else [35,40]):
        for preload in ([.8,.825,.85] if full else [.8,.85]):
            for opening in ([3.95,3.975,4] if full else [3.95,4]):
                path=OUT/f'accessories/sweep/ring-holder-35-d22-b{itemDiameter:g}-p{preload:g}-o{opening:g}.step'
                for case in ('nominal','tight'):
                    for fraction in ((1/3,2/3,1) if full else (1,)):
                        entry_cases.append([str(path),case,fraction])
                        for direction in ('push','pull'):
                            entries.append((f'entry {path.stem}/{case}/{fraction:g}/{direction}',
                                            [FC,'-B',BASE+'entry.py',str(path),case,str(fraction),direction]))
    ok=batch(entries,workers=6)
    if ok:ok=batch([('combine entry directions',[sys.executable,'-B',BASE+'entry_combine.py',json.dumps(entry_cases)])])
else:raise SystemExit('choose build, parity, parity-mesh, hooks, u-dimensions, ring-dimensions, ring-holder, ring-entry, calibration-build, calibration-check, calibration-fits')
seconds=time.time()-start
if not full and seconds>120:ok=False
record={'mode':mode,'full':full,'ok':ok,'seconds':round(seconds,2),'uptime':uptime,'checks':timings}
# every group honours DOWEL_OUT end to end (its scripts do too)
root=OUT/'accessories';root.mkdir(parents=True,exist_ok=True)
(root/f'run-{mode}{"-"+endpoint if mode=="calibration-fits" else ""}.json').write_text(json.dumps(record,indent=1)+'\n')
print(f'{"PASS" if ok else "FAIL"} {mode}: {seconds:.2f} s total',flush=True)
sys.exit(not ok)

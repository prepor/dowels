"""The original FreeCAD section/beam models applied read-only to the generated STEP, one case per timed check."""
import json
import os
from pathlib import Path
import sys
import time
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
GEN=HERE.parents[2]
sys.path.insert(0,str(GEN.parent/'scripts'))
import check_runtime
import hook_shapes as HS
import ring_holder as PH
import Part
from mechanics_fast import summary
from source_checks import load
SCREENS=load('ring_holder_check.py',[],['HUG_MIN','RETAIN_MIN','PULL_MIN','PUSH_NOMINAL_MAX','PUSH_MAX'])
start,load0=time.time(),os.getloadavg()[0]
path=Path(sys.argv[1])
s=Part.read(str(path))
params=json.loads(path.with_suffix('.json').read_text()) if path.with_suffix('.json').exists() else {}
kind=params.get('kind','hook')
if kind=='ring-holder':
    itemDiameter=params['itemDiameter']
    # the rule's design for the item (ring_holder.ring_design: DESIGN from Ø35 up), its requested fit, height and reach
    rule=PH.ring_section(itemDiameter)
    design=PH.ring_design(itemDiameter,preload=(itemDiameter-params['bore'])/2,delta=(itemDiameter-params['mouth'])/2,
                          height=params.get('ringHeight',rule['height']),reach=params.get('ringReach',rule['reach']))
    d=PH.derive(design,fit=0)
    model=PH.snap_model(s,d)
    rows={}
    cases=[('nominal',0.,0),('nominal',.3,0),('nominal',.5,0),('loose',0.,0),('loose',.3,0),('tight',.5,0),('tight',.5,.5)]
    for name,mu,e in cases:
        kw=dict(PH.CASES[name]);kw['d_barrel']=itemDiameter+(-.1 if name=='loose' else .1 if name=='tight' else 0)
        rows[f'{name}-mu{mu}-e{e}']=summary(model,mu=mu,e=e,**kw)
    failures=[]
    for k,v in rows.items():
        if v['eps_max']>PH.STRAIN_SNAP_MAX: failures.append(f'{k} snap strain {v["eps_max"]} > {PH.STRAIN_SNAP_MAX}')
        if v['seat_eps']>PH.STRAIN_HOLD_MAX: failures.append(f'{k} hold strain {v["seat_eps"]} > {PH.STRAIN_HOLD_MAX}')
    if rows['nominal-mu0.3-e0']['push_max']>SCREENS['PUSH_NOMINAL_MAX']:failures.append(f"nominal push > {SCREENS['PUSH_NOMINAL_MAX']} N")
    if max(rows['tight-mu0.5-e0']['push_max'],rows['tight-mu0.5-e0.5']['push_max'])>SCREENS['PUSH_MAX']:failures.append(f"tight push > {SCREENS['PUSH_MAX']} N")
    if rows['loose-mu0.0-e0']['hug_per_arm']<SCREENS['HUG_MIN'] or rows['loose-mu0.0-e0']['pull_max']<SCREENS['RETAIN_MIN']:failures.append('loose hold/hug')
    if rows['nominal-mu0.3-e0']['pull_max']<SCREENS['PULL_MIN']:failures.append(f"nominal pull < {SCREENS['PULL_MIN']} N")
    report={'cases':rows,'failures':failures,'limits':{k:SCREENS[k] for k in ('HUG_MIN','RETAIN_MIN','PULL_MIN','PUSH_NOMINAL_MAX','PUSH_MAX')}}
    report['limits'].update(snap_strain=PH.STRAIN_SNAP_MAX,hold_strain=PH.STRAIN_HOLD_MAX)
    # One live centred case per worker catches changes in PH.simulate/snap_summary, without a hidden fixture.
    kw=dict(PH.CASES['nominal'],d_barrel=itemDiameter)
    live=PH.snap_summary(model,mu=.3,e=0,**kw)
    delta=max(abs(v-live[k]) for k,v in rows['nominal-mu0.3-e0'].items())
    report['live_source_solver']={'case':'nominal-mu0.3-e0','max_difference':delta}
    if delta>1e-9:failures.append(f'symmetry reduction differs from source solver: {delta}')
    from source_checks import ring_checks
    report['envelope']=ring_checks(s,d,itemDiameter,model)
    failures.extend(report['envelope']['failures'])

else:
    # Translation in y follows rod diameter; restore the source frame before evaluating its fixed PF datum.
    s.translate(HS.V(0,-(params.get('rod',22)-22)/2,0))
    from source_checks import hook_checks
    reference_s=Part.read(str(Path(os.environ.get('DOWEL_OUT',GEN/'out'))/'accessories/hook-j.step'))
    reference_sec=HS.Sections(reference_s)
    reference=dict(HS.root_stress(reference_s,reference_sec),throat=HS.lip_report(reference_s,reference_sec)['throat'])
    report=hook_checks(s,HS.Sections(s),reference)
    report.update(reference_j35=reference,ratio=report['root']['stress_5kg']/reference['stress_5kg'],limit_MPa=7)
expected_failure='--expect-failure' in sys.argv
ok=bool(report['failures']) if expected_failure else not report['failures']
if params.get('negative')=='thin-root':ok='5 kg root stress > 7 MPa' in report['failures']
report.update(seconds=time.time()-start,load=[load0,os.getloadavg()[0]],expected_failure=expected_failure,ok=ok)
path.with_suffix('.mechanics.json').write_text(json.dumps(report,indent=1)+'\n')
print(f'{"PASS" if ok else "FAIL"} mechanics {path.stem}: {report["seconds"]:.2f} s, load {load0:.1f} -> {os.getloadavg()[0]:.1f}')
print(report['failures'] or ({k:round(v['push_max'],2) for k,v in report['cases'].items()} if 'cases' in report else report['root']))
sys.exit(not ok)

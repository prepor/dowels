"""One source hand-held entry case/offset; split so every named check remains <=30 s."""
import json
import os
from pathlib import Path
import sys
import time
import ast
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[3]/'scripts'))
import check_runtime
import ring_holder as PH
import Part
from source_checks import load
from entry_signature import signature
t=time.time();load0=os.getloadavg()[0]
path=Path(sys.argv[1]);case=sys.argv[2];fraction=float(sys.argv[3])
direction=sys.argv[4] if len(sys.argv)>4 else None
if case not in PH.CASES or direction not in (None,'push','pull'):   # a case or direction it does not have: nothing to simulate
    sys.exit(f"entry.py {case} {direction}: a case of {', '.join(PH.CASES)}, a direction push or pull")
p=json.loads(path.with_suffix('.json').read_text());itemDiameter=p['itemDiameter']
rule=PH.ring_section(itemDiameter)                   # the rule's design for the item (DESIGN from Ø35 up)
s=Part.read(str(path));d=PH.derive(PH.ring_design(itemDiameter,preload=(itemDiameter-p['bore'])/2,delta=(itemDiameter-p['mouth'])/2,
              height=p.get('ringHeight',rule['height']),reach=p.get('ringReach',rule['reach'])),fit=0)
model=PH.snap_model(s,d)
mouth=load('ring_holder_check.py',['measure_ring'])['measure_ring'](s,d,PH.Z0+d['height']/2)['mouth']
catch=PH.catch_range(d)
assert catch>=mouth/2-itemDiameter/2-.05,'source catch sweep misses part of the measured mouth'
kw=dict(PH.CASES[case],d_barrel=itemDiameter+(.1 if case=='tight' else 0))
simulate=PH.simulate_entry
if direction is not None:
    assert direction in ('push','pull')
    # Change only the outer direction tuple in the actual source function. Both complete loops run as workers;
    # no contact solver, tolerance, station, travel order or aggregation operation is approximated.
    fn=next(n for n in ast.parse(Path(PH.__file__).read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='simulate_entry')
    loops=[n for n in ast.walk(fn) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='direction']
    assert len(loops)==1 and ast.literal_eval(loops[0].iter)==('push','pull'),'Source direction loop changed'
    loops[0].iter=ast.Tuple(elts=[ast.Constant(direction)],ctx=ast.Load())
    module=ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[]));env=dict(vars(PH))
    exec(compile(module,str(PH.__file__),'exec'),env)
    simulate=env['simulate_entry']
row=simulate(model,catch*fraction,PH.K_HAND,mu=.5 if case=='tight' else .3,**kw)
ok=row['eps']<=PH.STRAIN_SNAP_MAX
record=dict(ok=bool(ok),case=case,fraction=fraction,catch=catch,mouth=mouth,entry=row,direction=direction,
            signature=signature(path,case,fraction),stations=110,
            seconds=time.time()-t,load=[load0,os.getloadavg()[0]])
path.with_suffix(f'.entry-{case}-{fraction:g}{"-"+direction if direction else ""}.json').write_text(json.dumps(record,indent=1)+'\n')
print(f'{"PASS" if ok else "FAIL"} entry {path.stem}/{case}/{fraction:g}/{direction or "both"}: {record["seconds"]:.2f} s, load {record["load"]}, eps={row["eps"]:.6f}')
sys.exit(not ok)

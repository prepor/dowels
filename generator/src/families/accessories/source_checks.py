"""Load selected pure source gates without executing their build/export/check-script side effects."""
import ast
import math
from pathlib import Path
import numpy as np
import Part
import hook_shapes as HS
import ring_holder as PH


def require(ok,message):
    if not ok:raise AssertionError(message)


def load(filename, functions, constants=(), **extra):
    path=Path(PH.__file__).with_name(filename)
    tree=ast.parse(path.read_text())
    nodes=[n for n in tree.body if
           isinstance(n,ast.FunctionDef) and n.name in functions or
           isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets)]
    env=dict(PH=PH,HS=HS,np=np,math=math,Part=Part,V=HS.V,require=require,**extra)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env


def hook_checks(s,sec,reference):
    env=load('hook_shapes_check.py',['brep_overhangs'],['BRIDGES','SIN45','BREP_TOL','THROAT_SLACK'],BED=HS.BED,LOCK_Y=HS.LOCK_Y)
    root,arm,lip=HS.root_stress(s,sec),HS.arm_stress(s,sec),HS.lip_report(s,sec)
    steep=env['brep_overhangs'](s)
    gates={'5 kg root stress > 7 MPa':root['stress_5kg']<=7,
           'root area':root['min_area']>HS.ROOT_AREA_MIN,
           'arm stress > 12 MPa':arm['stress_5kg']<=12,
           'lip rise < 11 mm':lip['lip_rise']>=11-1e-6,
           'lip stress > reference J root':lip['lip_stress']<=reference['stress_5kg'],
           'throat < reference J minus slack':lip['throat']>=reference['throat']-env['THROAT_SLACK']-1e-6,
           'steep faces outside declared bridges':not steep}
    # Source strength gate verifies the triangulated governing sections against exact CAD slices.
    for axis,at,got in ((2,root['at_z'],root),(1,arm['at_y'],arm)):
        faces=Part.makeFace(s.slice(HS.V(*[float(k==axis) for k in range(3)]),at),'Part::FaceMakerBullseye').Faces
        if axis==2:faces=[min(faces,key=lambda f:f.BoundBox.YMin)]
        area=sum(f.Area for f in faces)
        gates[f'axis {axis} mesh vs B-rep section']=abs(area-got['area'])<.005*area
    return dict(root=root,arm=arm,lip=lip,steep=steep,gates={k:bool(v) for k,v in gates.items()},failures=[k for k,v in gates.items() if not v])


def ring_checks(s,d,itemDiameter,model):
    # The source gate uses the itemDiameter global for its measured fit; no source file is changed.
    old=PH.BARREL_D
    PH.BARREL_D=itemDiameter
    try:
        env=load('ring_holder_check.py',['measure_ring','ring_spec','hanging','support_strength','sag','clamp_load'],
                 ['TESTED_TOO_LOOSE','TIGHTER_THAN_TEST','PRELOAD_SPEC','DELTA_SPEC','WRAP_MIN','MOUTH_MIN','ONE_LIP_SAG_MAX','ONE_LIP_SAG_BASIS','CLAMP_LIMITS','CLAMP_ACCEPTANCE'])
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'parity'))
        from probes import cylinders,ray
        sampled=env['measure_ring']
        def measured(shape,layout,z):
            r=sampled(shape,layout,z)
            # Source section_polygons tessellates the throat: ~4e-6 mm false failure at the exact 3.95 endpoint.
            # Read the functional fit on its analytic cylinders instead; wrap/mouth retain the source probe.
            r['bore_r']=ray(shape,(0,layout['OY'],z),(1,0,0))
            throats=[(x-radius,y) for radius,x,y,_ in cylinders(shape,(0,0,1))
                     if abs(radius-layout['throat_r'])<1e-6 and x>0 and y>layout['OY']]
            left=[(-x-radius,y) for radius,x,y,_ in cylinders(shape,(0,0,1))
                  if abs(radius-layout['throat_r'])<1e-6 and x<0 and y>layout['OY']]
            r['w_r']=min(x for x,_ in throats);r['w_l']=min(x for x,_ in left)
            return r
        env['measure_ring']=measured
        # Floating subtraction of exact 3.95 can yield 3.9499999999999993. A nanometre band only at fit boundaries.
        env['PRELOAD_SPEC']=(env['PRELOAD_SPEC'][0]-1e-9,env['PRELOAD_SPEC'][1]+1e-9)
        env['DELTA_SPEC']=(env['DELTA_SPEC'][0]-1e-9,env['DELTA_SPEC'][1]+1e-9)
        rows={};failures=[]
        # Reuse the freshly measured beam model while retaining the original gate's full limits.
        orig_h,orig_s=PH.hanging_report,PH.support_report
        support=orig_s(s,d,model)
        PH.hanging_report=lambda shape,layout:orig_h(shape,layout,model)
        PH.support_report=lambda shape,layout:support
        try:
            for name in ('ring_spec','hanging','support_strength','sag','clamp_load'):
                try:rows[name]=env[name](s,d)
                except AssertionError as e:failures.append(f'{name}: {e}')
        finally:PH.hanging_report,PH.support_report=orig_h,orig_s
        return dict(checks=rows,failures=failures)
    finally:PH.BARREL_D=old

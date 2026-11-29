"""Per-specimen solids, measured notch counts, support-free CAD faces and closed print meshes."""
import json
import math
import os
from pathlib import Path
import sys
import time
import ast
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'scripts'))
import check_runtime
sys.path.insert(0,'/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD
import Part
import Mesh
import ring_holder as RH  # noqa: E402  (the ring's section by item diameter: ring_section)
start=time.time();load0=os.getloadavg()[0]
group=int(sys.argv[sys.argv.index('--group')+1]) if '--group' in sys.argv else None
key=sys.argv[1];root=Path(os.environ.get('DOWEL_OUT','out'))/'accessories/calibration'
record=json.loads((root/f'{key}.json').read_text())
groups=(len(record['specimens'])+1)//2                    # a group is two specimens; one of none would check nothing
if group is not None and not 0<=group<groups:sys.exit(f'FAIL calibration_check.py {key} --group {group}: 0 .. {groups-1}')
s=Part.read(str(root/f'{key}.step'));mesh=Mesh.Mesh(str(root/f'{key}.stl'))
assert s.isValid() and len(s.Solids)==record['solids']
assert mesh.isSolid() and mesh.hasNonManifolds()==False
assert mesh.countComponents()==record['solids'] and not mesh.hasNonUniformOrientedFacets()
assert abs(mesh.BoundBox.ZMin)<1e-6
assert abs(mesh.Volume-s.Volume)<.002*s.Volume
rows=[]
fits=[]
# Read the source's first-layer allowance without executing its build/export entrypoint.
source=Path(__file__).resolve().parents[4]/'scripts/ring_holder_check.py'
tree=ast.parse(source.read_text())
first_layers=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and
                  any(isinstance(t,ast.Name) and t.id=='FIRST_LAYERS' for t in n.targets))
for index,row in enumerate(record['specimens']):
    if group is not None and index//2!=group:continue
    b=row['bounds']
    part=min(s.Solids,key=lambda a:abs(a.BoundBox.XMin-b['xMin'])+abs(a.BoundBox.YMin-b['yMin']))
    assert part.isValid() and len(part.Solids)==1
    bb=part.optimalBoundingBox(False,False)
    notches=sum(bb.YMin+1e-5<f.CenterOfMass.y<bb.YMax-1e-5 and
                f.Surface.TypeId=='Part::GeomPlane' and abs(f.BoundBox.XLength-.8)<1e-5 and
                f.BoundBox.YLength<1e-5 and abs(f.normalAt(0,0).y)>.999999 for f in part.Faces)
    assert notches==row['notches'],f'{key} {row["role"]}: {notches} notches != {row["notches"]}'
    cx=(bb.XMin+bb.XMax)/2
    if row['role']=='tongue':
        gaps=[(119-7*abs(f.CenterOfMass.x-cx)-3*(f.CenterOfMass.y-18))/math.sqrt(58)
              for f in part.Faces if f.Surface.TypeId=='Part::GeomPlane' and
              abs(abs(f.normalAt(0,0).x)-7/math.sqrt(58))<1e-6 and abs(f.normalAt(0,0).z)<1e-6]
        assert len(gaps)==2 and all(abs(g-row['fit']['dovetail'])<.01 for g in gaps)
        fits.append(row['fit']['dovetail'])
    elif row['role']=='plug':
        ribs=[f.Surface for f in part.Faces if f.Surface.TypeId=='Part::GeomCylinder' and abs(f.Surface.Radius-.35)<1e-6]
        grip=max(max(abs(r.Center.x-cx),abs(r.Center.y-24))+r.Radius-3.75 for r in ribs)
        assert abs(grip-row['fit']['coverPlugCrush'])<.01
        fits.append(-grip)
    elif row['role']=='ring':
        cylinders=[f.Surface for f in part.Faces if f.Surface.TypeId=='Part::GeomCylinder' and abs(f.Surface.Axis.z)>.99999]
        # the item's own section (ring_holder.ring_section: R3.2 from Ø35 up): its throat round, the bore the largest radius
        rho=RH.ring_section(row['fit']['itemDiameter'])['throat_r']
        bore=2*min(c.Radius for c in cylinders if c.Radius>row['fit']['bore']/2-1)
        mouth=2*min(abs(c.Center.x-cx)-c.Radius for c in cylinders if abs(c.Radius-rho)<1e-6)
        assert abs(bore-row['fit']['bore'])<.01 and abs(mouth-row['fit']['mouth'])<.01
        fits.append(row['fit']['offsetPerSide'])
    # Exact CAD normals avoid the slightly steeper chord triangles on 45-degree curved bed chamfers.
    bad=[];bed_worst=0.
    for i,f in enumerate(part.Faces):
        u0,u1,v0,v1=f.ParameterRange
        for j in range(17):
            for k in range(17):
                u=u0+(u1-u0)*j/16;v=v0+(v1-v0)*k/16
                if not f.isPartOfDomain(u,v):continue
                p=f.valueAt(u,v)
                nz=f.normalAt(u,v).z
                first=row['role']=='ring' and p.z<=first_layers
                if first and p.z>1e-6:bed_worst=max(bed_worst,math.degrees(math.asin(max(0,min(1,-nz)))))
                if p.z>1e-6 and not first and nz<-math.sqrt(.5)-1e-8:bad.append(i);break
            if bad and bad[-1]==i:break
        # Match ring_holder_check's separate analytic 3x3 check of complete first-layer faces.
        fb=f.BoundBox
        if row['role']=='ring' and fb.ZMax<=first_layers and fb.ZMax>1e-6:
            for j in range(3):
                for k in range(3):
                    u=u0+(u1-u0)*j/2;v=v0+(v1-v0)*k/2;point=f.valueAt(u,v)
                    if f.isInside(point,1e-6,True):
                        assert f.normalAt(u,v).z>=-math.sqrt(.5)-1e-6,'first-layer CAD face exceeds source limit'
    assert not bad,f'{key} {row["role"]}: unsupported CAD faces {bad}'
    rows.append(dict(role=row['role'],notches=notches,fit=row['fit'],support_free=True,valid=True,
                     first_layer_dense_max_deg=bed_worst))
if group is None:
    ordered=sorted(fits,reverse=True)
    assert ordered[0]-ordered[-1]>=.8-1e-9 and all(a-b>=.2-1e-9 for a,b in zip(ordered,ordered[1:]))
    selected=record['selected']
    optimum=selected['dovetail'] if record['kind']=='dovetail' else -selected['coverPlugCrush'] if record['kind']=='cover-plug' else 0
    index=min(range(len(ordered)),key=lambda i:abs(ordered[i]-optimum))
    assert abs(ordered[index]-optimum)<1e-9 and index<len(ordered)/2,'optimum must be in the looser half'
inputs={name:(root/f'{key}.{name}').stat().st_mtime_ns for name in ('step','stl','json')}
inputs.update(check=Path(__file__).stat().st_mtime_ns,source=source.stat().st_mtime_ns)
result=dict(ok=True,specimens=rows,group=group,inputs=inputs,seconds=time.time()-start,load=[load0,os.getloadavg()[0]])
(root/f'{key}-check{"-"+str(group) if group is not None else ""}.json').write_text(json.dumps(result,indent=1)+'\n')
print(f'PASS calibration {key}/{group if group is not None else "all"} print/solid/notches: {result["seconds"]:.2f} s, load {result["load"]}')

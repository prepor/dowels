"""Assemble three already-exported two-ring groups; no remeshing or geometry approximation."""
import json
import os
from pathlib import Path
import sys
import time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'scripts'))
import check_runtime
sys.path.insert(0,'/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD  # Initialize the runtime before importing Part in the bundled Python.
import Part
import Mesh
t=time.time();load0=os.getloadavg()[0];endpoint=sys.argv[1]
root=Path(os.environ.get('DOWEL_OUT','out'))/'accessories/calibration';key=f'ring-{endpoint}'
groups=[json.loads((root/f'{key}-group-{g}.json').read_text()) for g in range(3)]
assert all(r['group']==g and r['solids']==2 and r['selected']==groups[0]['selected'] for g,r in enumerate(groups))
specimens=[s for r in groups for s in r['specimens']]
assert [s['notches'] for s in specimens]==list(range(1,7))
solids=[]
for g in range(3):
    s=Part.read(str(root/f'{key}-group-{g}.step'))
    assert s.isValid() and len(s.Solids)==2
    solids.extend(s.Solids)
s=Part.makeCompound(solids)
# Same centred XY / bed Z pose as shared printPose, calculated from its original optimal specimen bounds.
bounds={k:(min if k.endswith('Min') else max)(r['bounds'][k] for r in specimens)
        for k in ('xMin','xMax','yMin','yMax','zMin','zMax')}
translation=[-(bounds['xMin']+bounds['xMax'])/2,-(bounds['yMin']+bounds['yMax'])/2,-bounds['zMin']]
mesh=Mesh.Mesh()
for g,r in enumerate(groups):
    m=Mesh.Mesh(str(root/f'{key}-group-{g}.stl'))
    m.translate(*(a-b for a,b in zip(translation,r['translation'])))
    mesh.addMesh(m)
assert mesh.isSolid() and mesh.countComponents()==6 and not mesh.hasNonManifolds()
assert not mesh.hasNonUniformOrientedFacets() and abs(mesh.BoundBox.ZMin)<1e-6
assert abs(mesh.Volume-s.Volume)<.002*s.Volume
s.exportStep(str(root/f'{key}.step'));mesh.write(str(root/f'{key}.stl'))
record=dict(kind='ring',endpoint=endpoint,solids=6,translation=translation,selected=groups[0]['selected'],
            specimens=specimens,group_seconds=[r['seconds'] for r in groups],seconds=time.time()-t,
            load=[load0,os.getloadavg()[0]])
(root/f'{key}.json').write_text(json.dumps(record,indent=1)+'\n')
print(f'PASS assemble six calibration rings {endpoint}: {record["seconds"]:.2f} s, load {record["load"]}')

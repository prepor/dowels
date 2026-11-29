"""One kind/endpoint: six selected production STEPs and print STLs, with measured chosen fits."""
import json
import os
from pathlib import Path
import sys
import time
sys.dont_write_bytecode=True
GEN=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(GEN.parent/'scripts'))
import check_runtime
sys.path.insert(0,str(GEN/'parity'))
from probes import Part,ray,cylinders,intervals
import Mesh
import ring_holder as RH  # noqa: E402  (the ring's section by item diameter: ring_section)
t=time.time();load0=os.getloadavg()[0];kind,endpoint=sys.argv[1:3]
out=Path(os.environ.get('DOWEL_OUT',GEN/'out'))/'accessories/production';rows=[]
for i in range(6):
    key=f'{kind}-{endpoint}-{i}';record=json.loads((out/f'{key}.json').read_text());p=record['params']
    s=Part.read(str(out/f'{key}.step'));m=Mesh.Mesh(str(out/f'{key}.stl'))
    assert s.isValid() and len(s.Solids)==1
    assert m.isSolid() and m.countComponents()==1 and not m.hasNonUniformOrientedFacets() and not m.hasNonManifolds()
    assert abs(m.BoundBox.ZMin)<1e-6
    assert abs(m.Volume-s.Volume)<.002*s.Volume
    if kind=='ring':
        measured={'bore':2*ray(s,(0,record['ringY'],-14+p['ring']['height']/2),(1,0,0)),
                  'mouth':2*min(abs(x)-r for r,x,y,z in cylinders(s,(0,0,1))
                                if abs(r-RH.ring_section(p['itemDiameter'])['throat_r'])<1e-6 and y>record['ringY'])}
    elif kind=='dovetail':
        x=intervals(s,(0,24.8+p['DY'],5),(20,24.8+p['DY'],5))[-1][1]
        measured={'dovetail':(119-7*x-3*24.8)/(58**.5)}
    else:
        ribs=[(r,x,z) for r,x,y,z in cylinders(s,(0,1,0)) if abs(r-.35)<1e-6]
        measured={'coverPlugCrush':max(max(min(abs(x-p['BOLT_X']),abs(x+p['BOLT_X'])),abs(z))+r-3.75 for r,x,z in ribs)}
    assert all(abs(v-record['fit'][k])<.01 for k,v in measured.items()),(key,measured,record['fit'])
    rows.append(dict(key=key,measured=measured,ok=True,warnings=record['warnings']))
result=dict(ok=True,rows=rows,seconds=time.time()-t,load=[load0,os.getloadavg()[0]])
(out/f'checks-{kind}-{endpoint}.json').write_text(json.dumps(result,indent=1)+'\n')
print(f'PASS production meshes/fits {kind}/{endpoint}: {result["seconds"]:.2f} s, load {result["load"]}')

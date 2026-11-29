"""Composition thumbnails, step 1 (FreeCAD, once): v1b's wall "In use" (2000 mm rods, the pump hanging) and three
rooms, tessellated in world coordinates -> comps/build/mesh.json. The thumbnails (thumbs.py) only z-buffer these, so
any camera costs a second instead of a hidden-line pass.

    DOWELS_SPEC=../build/spec_full.json freecadcmd tessellate.py
"""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else os.getcwd()
HV = os.path.dirname(HERE)
PIPE = os.path.join(os.path.dirname(HV), 'pipeline')
sys.argv = [sys.argv[0]]
exec(open(os.path.join(PIPE, 'fc_extract.py')).read().split("only = [x for x")[0])
sys.path.insert(0, PIPE)
sys.path.insert(0, HV)
import scenes
import variants as VAR

t0 = time.time()
# the rooms: a door at the far end along the wall, either way, or none; corner walls close both ends of the back wall
ROOMS = {
    'door_minus': dict(door=True, corner=-2600.0, far_wall=True, depth=4000.0, door_x1=-325.0, switch_x=-190.0),
    'door_plus': dict(door=True, corner=-2600.0, far_wall=True, depth=4000.0, door_dx=-100.0, switch_x=600.0),
    'none': dict(door=False, corner=-2600.0, far_wall=True, depth=4000.0, switch_x=-190.0),
    # the door 1.4-1.5 m farther along the wall, so perspective makes it small; the switch stays beside the system
    'door_far_minus': dict(door=True, corner=-3400.0, far_wall=True, depth=4000.0, door_x1=-1700.0, switch_x=-190.0),
    'door_far_plus': dict(door=True, corner=-2600.0, far_wall=True, depth=4000.0, door_dx=1100.0, switch_x=640.0),
    'door_mid_minus': dict(door=True, corner=-3400.0, far_wall=True, depth=4000.0, door_x1=-1050.0, switch_x=-190.0),
}


def tess_part(p, tol):
    s = solid(p)
    pts, tris = s.tessellate(tol)
    return dict(id=p.get('id', ''), grp=p.get('grp', ''), mat=p.get('mat', ''),
                v=[round(c, 3) for q in pts for c in (q.x, q.y, q.z)], f=[i for t in tris for i in t])


ROOMS_ONLY = os.environ.get('ROOMS_ONLY') == '1'          # keep the system mesh, redo the rooms
out = json.load(open(os.path.join(HERE, 'build', 'mesh.json'))) if ROOMS_ONLY else {'system': [], 'rooms': {}}
with scenes.variant(**VAR.V1B_LAYOUT):
    for p in ([] if ROOMS_ONLY else scenes.wall_parts('use')):
        out['system'].append(tess_part(p, 0.25 if p.get('grp', '').startswith('rod') else 0.8))   # thumbnails: 0.8 mm is plenty
    for name, room in ROOMS.items():
        parts = VAR.room_parts(room, VAR.V1B_LAYOUT)
        if not room['door']:                        # no door: the switch alone, beside the system
            sx, sz = room['switch_x'], VAR.V1B_F + VAR.SWITCH['h']
            parts += [scenes.box((sx - 40, sx + 40), (0, 10), (sz - 40, sz + 40), 'frame', 'switch-plate', tess=0.8),
                      scenes.box((sx - 27, sx + 27), (10, 14), (sz - 27, sz + 27), 'frame', 'switch-rocker', tess=0.8)]
        out['rooms'][name] = [tess_part(p, 1.0) for p in parts]
    import h2 as H2                                  # h2: the live hero's own room, the window replaced by a door
    with scenes.variant(**{k: v for k, v in H2.LAYOUT.items() if k in ('CEIL', 'OPENING', 'LIGHT')}):
        out['rooms']['h2'] = [tess_part(p, 1.0) for p in scenes.room_parts(scenes.ROOM_DEPTH)]
os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
json.dump(out, open(os.path.join(HERE, 'build', 'mesh.json'), 'w'), separators=(',', ':'))
n = sum(len(p['f']) // 3 for p in out['system'])
print(f'tessellated: {len(out["system"])} system parts ({n} triangles), rooms {list(out["rooms"])} ({time.time() - t0:.1f} s)', flush=True)
os._exit(0)

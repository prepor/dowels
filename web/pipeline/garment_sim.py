"""Garment options for the hero's top hook (rod 5, the Horn), for the comparison sheet: real assets, re-hung.

    blender -b --factory-startup --python pipeline/garment_sim.py -- <option> <asset.obj> garment/sim_in.json
    (sim_in.json: the loop and scenes.hook_colliders(), written by the build; for the options sheet only)

Options:
  hoodie   a hooded sweat jacket hung by its hood over the hook, its back to the room: Blender cloth at real scale
           (metres). The jacket comes in fitted on a body in an A-pose; it is scaled to ~44 cm across the shoulders and
           ~72 cm long, pressed flat (an empty jacket), then carried onto the hook over 40 frames (pins at the hood's
           top follow), and it drapes onto the hook, the rods and the clamps.
  fedora   a felt hat hung by its crown: the hook goes into the hat, the crown's inside rests on the Horn's lip, the
  cap      brim's back against the hook clamp. Posed here; settle.py lowers it onto the real Horn solid.
Assets are MakeHuman OBJ files (decimetres, y up, front +z). Writes garment/<option>.obj (mm, wall frame) and
garment/<option>.json (what it rests on). Headless; prints the time of every step.
"""
import bpy, bmesh, json, math, os, sys, time
from mathutils import Vector, Matrix

t0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:]
OPT, ASSET, SIM_IN = argv[0], argv[1], json.load(open(os.path.join(HERE, argv[2])))
OUT = os.path.join(HERE, 'garment')
os.makedirs(OUT, exist_ok=True)
HOOK = Vector((0.380, 0.069, 1.3545))                    # the Horn's bowl: arm top, clamp-local y 48, z -5.5


def log(msg):
    print(f'  [{time.time() - t0:5.1f} s] {msg}', flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ------------------------------------------------------------------ colliders (stand-ins), plus the Horn's lip
def collider(o, rigid=False):
    if rigid:
        bpy.context.view_layer.objects.active = o
        bpy.ops.rigidbody.object_add(type='PASSIVE')
        o.rigid_body.collision_shape = 'BOX' if o.get('box') else 'MESH'
        o.rigid_body.collision_margin = 0.0005
        o.rigid_body.friction = 0.8
    else:
        o.modifiers.new('collision', 'COLLISION')
        o.collision.thickness_outer = 0.0025
        o.collision.cloth_friction = 4.0
        o.collision.damping = 0.5


RIGID = False                                            # hats are posed, not dropped: see settle.py
boxes = list(SIM_IN['colliders']['boxes'])
boxes.append(((370.0, 85.5, 1354.0), (390.0, 94.5, 1369.0)))      # the Horn's lip at its tip (local y 64..73)

for lo, hi in boxes:
    c = [(a + b) / 2000 for a, b in zip(lo, hi)]
    d = [max(1e-4, (b - a) / 1000) for a, b in zip(lo, hi)]
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=c)
    o = bpy.context.object
    o.scale = d
    bpy.ops.object.transform_apply(scale=True)
    o['box'] = True
    collider(o, RIGID)
for x, y, z0, z1, r in SIM_IN['colliders']['cyls']:
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r / 1000, depth=(z1 - z0) / 1000,
                                        location=(x / 1000, y / 1000, (z0 + z1) / 2000))
    o = bpy.context.object
    if RIGID:
        bpy.context.view_layer.objects.active = o
        bpy.ops.rigidbody.object_add(type='PASSIVE')
        o.rigid_body.collision_shape = 'CYLINDER'
        o.rigid_body.collision_margin = 0.0005
    else:
        collider(o)
log(f'colliders: {len(boxes)} boxes, {len(SIM_IN["colliders"]["cyls"])} cylinders')

# ------------------------------------------------------------------ the asset
bpy.ops.wm.obj_import(filepath=ASSET)                    # OBJ y-up, front +z  ->  Blender z-up, front -y
g = bpy.context.selected_objects[0]
bpy.context.view_layer.objects.active = g
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)   # bake the importer's axis conversion
bm = bmesh.new()
bm.from_mesh(g.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)   # MakeHuman splits UV seams: weld them for cloth
bm.to_mesh(g.data)
bm.free()
g.data.update()
log(f'{os.path.basename(ASSET)}: {len(g.data.vertices)} vertices after welding')

if OPT == 'hoodie':
    # drop the zip pull (a loose island at the front, against the wall when hung)
    bm = bmesh.new()
    bm.from_mesh(g.data)
    bm.verts.ensure_lookup_table()
    seen, islands = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, comp = [v], []
        seen.add(v.index)
        while stack:
            w = stack.pop()
            comp.append(w)
            for e in w.link_edges:
                o = e.other_vert(w)
                if o.index not in seen:
                    seen.add(o.index)
                    stack.append(o)
        islands.append(comp)
    islands.sort(key=len)
    bmesh.ops.delete(bm, geom=[v for comp in islands[:-1] for v in comp], context='VERTS')
    # arms down: the A-pose sleeves rotated about each shoulder in the frontal plane, blended in over the armhole
    import math as _m
    SHX, SHZ, ANG = 1.45, 4.70, _m.radians(38)               # shoulder joint (dm, asset units), how far the arms come down
    for v in bm.verts:
        ax = abs(v.co.x)
        t = min(1.0, max(0.0, (ax - 1.05) / (SHX + 0.55 - 1.05)))
        t = t * t * (3 - 2 * t)
        if t <= 0:
            continue
        sgn = 1 if v.co.x > 0 else -1
        a = -sgn * ANG * t
        dx, dz = v.co.x - sgn * SHX, v.co.z - SHZ
        v.co.x = sgn * SHX + dx * _m.cos(a) - dz * _m.sin(a)
        v.co.z = SHZ + dx * _m.sin(a) + dz * _m.cos(a)
    bm.to_mesh(g.data)
    bm.free()
    S = Matrix.Diagonal((0.130, 0.12, 0.115, 1.0))      # dm -> m: ~42 cm across the shoulders, ~72 cm long
    g.data.transform(S)
    V = [v.co.copy() for v in g.data.vertices]
    ymid = sum(v.y for v in V) / len(V)
    for v in g.data.vertices:                            # an empty jacket: pressed flat to a fifth of its depth
        v.co.y = ymid + (v.co.y - ymid) * 0.22
    V = [v.co.copy() for v in g.data.vertices]
    xc = sum(v.x for v in V) / len(V)
    back = [v for v in V if abs(v.x - xc) < 0.025 and v.y > ymid]
    top = max(back, key=lambda v: v.z)                   # the top of the hood, behind the neck
    shift = Vector((HOOK.x, HOOK.y - 0.010, HOOK.z + 0.0025)) - top   # the hood on the Horn's arm, inside its lip
    for v in g.data.vertices:
        v.co += shift
    g.data.update()
    pin_c = top + shift
    # pin only the hood above the arm (the rest of it drapes round the arm against its stand-in)
    def in_arm(c):                                        # the Horn's arm and lip stand-ins, 1.5 mm generous
        return ((0.3655 < c.x < 0.3945 and 0.0450 < c.y < 0.0975 and 1.3415 < c.z < 1.3600) or
                (0.3655 < c.x < 0.3945 and 0.0825 < c.y < 0.0975 and 1.3510 < c.z < 1.3725))
    pins = [i for i, v in enumerate(g.data.vertices) if (v.co - pin_c).length < 0.03]
    vg = g.vertex_groups.new(name='pin')
    vg.add(pins, 1.0, 'REPLACE')
    # carried onto the hook: start 9 cm out into the room and 3 cm up, keyframed to its place
    g.location = (0, 0.09, 0.03)
    g.keyframe_insert('location', frame=1)
    g.location = (0, 0, 0)
    g.keyframe_insert('location', frame=40)
    cl = g.modifiers.new('cloth', 'CLOTH')
    st = cl.settings
    st.quality = 12
    st.mass = float(os.environ.get('MASS', 0.008))      # heavy enough that the hood's sides and shoulders fall
    st.air_damping = 1.5
    st.tension_stiffness = st.compression_stiffness = 40.0
    st.shear_stiffness = 3.0
    st.bending_stiffness = 0.02
    st.tension_damping = st.compression_damping = st.shear_damping = 10.0
    st.vertex_group_mass = 'pin'
    cs = cl.collision_settings
    cs.collision_quality = 4
    cs.distance_min = 0.003
    cs.use_self_collision = os.environ.get('SELF', '0') == '1'
    cs.self_distance_min = 0.003
    frames = int(os.environ.get('FRAMES', 240))
    cl.point_cache.frame_start, cl.point_cache.frame_end = 1, frames
    log(f'cloth: {len(pins)} vertices pinned at the top of the hood; self-collision {cs.use_self_collision}')
else:
    # a hat hung by its crown: crown toward the room, opening toward the wall, front of the brim down
    g.data.transform(Matrix.Rotation(math.pi, 4, 'Y') @ Matrix.Rotation(-math.pi / 2, 4, 'X') @ Matrix.Scale(0.1, 4))
    # (crown toward the room, front of the brim / the cap's peak pointing down)
    sub = g.modifiers.new('sub', 'SUBSURF')
    sub.levels = 2
    bpy.ops.object.modifier_apply(modifier='sub')
    V = [v.co for v in g.data.vertices]
    lo = Vector((min(v.x for v in V), min(v.y for v in V), min(v.z for v in V)))
    hi = Vector((max(v.x for v in V), max(v.y for v in V), max(v.z for v in V)))
    c = (lo + hi) / 2
    # the crown: its upper part, beyond the brim; its radius about the hat's axis (one surface: inside = outside)
    crown = [v for v in V if v.y > lo.y + 0.6 * (hi.y - lo.y)]
    ax_x = sum(v.x for v in crown) / len(crown)
    ax_z = sum(v.z for v in crown) / len(crown)
    r_c = max(v.z - ax_z for v in crown if abs(v.x - ax_x) < 0.015)
    # hung by its crown: the opening against the hook's clamp (y 49), the crown's inside just above the Horn's lip
    # (z 1367.8); settle.py then lowers it onto the real Horn
    shift = Vector((HOOK.x - ax_x, 0.0495 - lo.y, 1.3678 + 0.003 - (ax_z + r_c)))
    g.data.transform(Matrix.Translation(shift))
    frames = 1
    log(f'hat: crown radius {r_c * 1000:.0f} mm, depth {(hi.y - lo.y) * 1000:.0f} mm, brim {(hi.x - lo.x) * 1000:.0f} mm across')

scene.frame_start, scene.frame_end = 1, frames
for fr in range(1, frames + 1):
    scene.frame_set(fr)
    if fr % 20 == 0:
        ev = g.evaluated_get(bpy.context.evaluated_depsgraph_get())
        W = [g.matrix_world @ v.co for v in ev.data.vertices] if RIGID else [v.co + g.location for v in ev.data.vertices]
        log(f'frame {fr}: x {min(p.x for p in W) * 1000:.0f}..{max(p.x for p in W) * 1000:.0f} '
            f'y {min(p.y for p in W) * 1000:.0f}..{max(p.y for p in W) * 1000:.0f} '
            f'z {min(p.z for p in W) * 1000:.0f}..{max(p.z for p in W) * 1000:.0f}')

dg = bpy.context.evaluated_depsgraph_get()
ev = g.evaluated_get(dg)
mesh = bpy.data.meshes.new_from_object(ev)
M = g.matrix_world.copy()
bm = bmesh.new()
bm.from_mesh(mesh)
bm.transform(M)
if not RIGID:
    inner = [v for v in bm.verts if not v.is_boundary]
    for _ in range(2):
        bmesh.ops.smooth_vert(bm, verts=inner, factor=0.4, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    # contact resolution on the hook: cloth faces may cut through the 10 mm arm between their vertices; move every
    # vertex of a face that touches the arm's (generous) box just above it, or below it if it hangs under the arm
    ARM = ((0.3665, 0.0460, 1.3425), (0.3935, 0.0965, 1.3590))     # the Horn's arm, 3 mm to spare (m)
    LIP = ((0.3665, 0.0835, 1.3520), (0.3935, 0.0965, 1.3715))     # its lip at the tip
    def inside(c, box):
        return all(box[0][j] < c[j] < box[1][j] for j in range(3))
    moved = set()
    for _ in range(3):
        for f in bm.faces:
            vs = [v.co for v in f.verts]
            pts = vs + [f.calc_center_median()] + [(vs[i] * (1 - t) + vs[(i + 1) % len(vs)] * t)
                                                    for i in range(len(vs)) for t in (0.25, 0.5, 0.75)]
            for box in (ARM, LIP):
                if any(inside(c, box) for c in pts):
                    mid = (box[0][2] + box[1][2]) / 2
                    above = f.calc_center_median().z > mid - 0.002
                    for v in f.verts:
                        if box[0][0] - 0.006 < v.co.x < box[1][0] + 0.006 and box[0][1] - 0.006 < v.co.y < box[1][1] + 0.006:
                            z = box[1][2] + 0.0015 if above else box[0][2] - 0.0015
                            if (above and v.co.z < z) or (not above and v.co.z > z):
                                v.co.z = z
                                moved.add(v.index)
    log(f'contact on the hook: {len(moved)} vertices moved out of the arm')
bmesh.ops.triangulate(bm, faces=bm.faces)
with open(os.path.join(OUT, f'{OPT}.obj'), 'w') as fh:
    fh.write(f'# dowels.prepor.dev garment option {OPT}: {os.path.basename(ASSET)} re-hung in Blender; mm, wall frame\n')
    for v in bm.verts:
        fh.write(f'v {v.co.x * 1000:.2f} {v.co.y * 1000:.2f} {v.co.z * 1000:.2f}\n')
    for f in bm.faces:
        fh.write('f ' + ' '.join(str(v.index + 1) for v in f.verts) + '\n')
lo = [min(v.co[j] for v in bm.verts) * 1000 for j in range(3)]
hi = [max(v.co[j] for v in bm.verts) * 1000 for j in range(3)]
json.dump({'option': OPT, 'asset': os.path.basename(ASSET), 'bbox': [lo, hi], 'vertices': len(bm.verts)},
          open(os.path.join(OUT, f'{OPT}.json'), 'w'), indent=1)
log(f'wrote garment/{OPT}.obj: {len(bm.verts)} vertices, x {lo[0]:.0f}..{hi[0]:.0f} y {lo[1]:.0f}..{hi[1]:.0f} '
    f'z {lo[2]:.0f}..{hi[2]:.0f}')
sys.stdout.flush()
os._exit(0)

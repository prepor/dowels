"""Render actual FreeCAD meshes with headless Blender; launch via FreeCAD Python.

No GUI, slicing, replacement product geometry, or hand-edited mesh files.
Blender is only a material/lighting/camera stage for geometry.json.
"""
import json
import math
import hashlib
import subprocess
import sys
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRAW = ROOT / 'drawings/accessories'
TEXTURES = ROOT / 'drawings/textures'    # ambientCG Wood096 pine (CC0), shared with the frame renders
# 2026-10-29 (Andrey): M4 and round only; the M3 and rectangular renders are gone (RETIRED_RENDERS, deleted on a run).
NAMES = ['hero-hook-j', 'exploded', 'side-hook-j',
         'colour-options', 'print-poses',
         'hero-hook-j-deep', 'side-hook-j-deep', 'hero-ring-holder']
RETIRED_RENDERS = ['hero-hook-j-m3', 'side-hook-j-m3', 'hero-hook-j-rect', 'hero-hook-j-rect-m3', 'side-hook-j-rect',
                   'side-hook-j-rect-m3']
# The Ring holder is built by scripts/ring_holder.py (cad/accessories/ring-holder.step, clamp-local). Its pump is a
# stand-in only: a Ø35.1 barrel (the owner's measurement) and a plain head on the ring top, in a 'prop' material that
# the brightness gates never sample.
EXTRA = Path(__file__).resolve().parent.parent / 'drawings/accessories/extra-geometry.json'   # temporary, removed


def selected_names():
    if '--only' not in sys.argv:
        return set(NAMES)
    names = set(sys.argv[sys.argv.index('--only') + 1].split(','))
    assert names and names <= set(NAMES), f'Unknown render names: {names - set(NAMES)}'
    return names


def render_worker():
    import bpy
    from mathutils import Vector
    data = json.loads((DRAW / 'geometry.json').read_text())
    data.update(json.loads(EXTRA.read_text()))
    manifest = json.loads((ROOT / 'cad/accessories/manifest.json').read_text())
    shared = manifest['shared_constants']
    materials, lighting_samples = {}, {}

    def material(name, color, roughness=.48, metal=0):
        mat = bpy.data.materials.new(name); mat.use_nodes = True
        bs = mat.node_tree.nodes.get('Principled BSDF')
        bs.inputs['Base Color'].default_value = (*color, 1)
        bs.inputs['Roughness'].default_value = roughness
        bs.inputs['Metallic'].default_value = metal
        if name in ('graphite', 'stone'):
            noise = mat.node_tree.nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 950
            noise.inputs['Detail'].default_value = 2
            bump = mat.node_tree.nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value = .15
            bump.inputs['Distance'].default_value = .00008
            mat.node_tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
            mat.node_tree.links.new(bump.outputs['Normal'], bs.inputs['Normal'])
        materials[name] = mat
        return mat

    material('graphite', (.055, .061, .059), .43)
    material('stone', (.63, .59, .51), .53)
    wall = material('wall', (.80, .78, .72), .78)
    # A camera-only backdrop fill preserves the wall's display brightness
    # while the product/wood receive the actual broad studio lighting. It
    # does not illuminate the product or alter its material colours.
    nodes, links = wall.node_tree.nodes, wall.node_tree.links
    path = nodes.new('ShaderNodeLightPath')
    gain = nodes.new('ShaderNodeMath'); gain.operation = 'MULTIPLY'; gain.inputs[1].default_value = 3.8
    links.new(path.outputs['Is Camera Ray'],gain.inputs[0])
    fill = nodes.new('ShaderNodeEmission'); fill.inputs['Color'].default_value = (.80,.78,.72,1)
    links.new(gain.outputs[0],fill.inputs['Strength'])
    add = nodes.new('ShaderNodeAddShader')
    links.new(nodes.get('Principled BSDF').outputs[0],add.inputs[0]); links.new(fill.outputs[0],add.inputs[1])
    links.new(add.outputs[0],nodes.get('Material Output').inputs['Surface'])
    material('steel', (.42, .46, .49), .27, .88)
    material('brass', (.55, .32, .10), .28, .78)
    material('prop', (.20, .23, .27), .35, .6)     # stand-in pump: not a product material, never sampled
    pine = material('pine', (.71, .62, .52), .55)
    nodes, links = pine.node_tree.nodes, pine.node_tree.links
    colour = nodes.new('ShaderNodeTexImage')
    colour.image = bpy.data.images.load(str(TEXTURES / 'Wood096_2K-JPG_Color.jpg'))
    links.new(colour.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])
    normal = nodes.new('ShaderNodeTexImage')
    normal.image = bpy.data.images.load(str(TEXTURES / 'Wood096_2K-JPG_NormalGL.jpg'))
    normal.image.colorspace_settings.name = 'Non-Color'
    bump = nodes.new('ShaderNodeNormalMap'); bump.inputs['Strength'].default_value = .22
    links.new(normal.outputs['Color'], bump.inputs['Color'])
    links.new(bump.outputs['Normal'], nodes.get('Principled BSDF').inputs['Normal'])

    def clear():
        bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)

    def item(code, mat='graphite', offset=(0, 0, 0)):
        rec = data[code]
        mesh = bpy.data.meshes.new(code)
        mesh.from_pydata([tuple((p[i] + offset[i]) / 1000 for i in range(3)) for p in rec['vertices']], [], rec['triangles'])
        mesh.update()
        if code == 'dowel':
            # Cylindrical UVs on the exact CAD surface; seam faces the wall.
            # The photographic grain stays vertical, with no geometry changes.
            uv = mesh.uv_layers.new(name='Pine cylindrical grain')
            for poly in mesh.polygons:
                points = [rec['vertices'][mesh.loops[i].vertex_index] for i in poly.loop_indices]
                turns = [math.atan2(p[0],p[1])/(2*math.pi)+.5 for p in points]
                if max(turns)-min(turns) > .5:
                    turns = [t+1 if t < .5 else t for t in turns]
                for i, p, t in zip(poly.loop_indices,points,turns):
                    uv.data[i].uv = (.21+offset[0]/900+t*22*math.pi/450, .1+(p[2]+120)/450)
        obj = bpy.data.objects.new(code, mesh); bpy.context.collection.objects.link(obj)
        obj.data.materials.append(materials[mat])
        # Geometry is unmodified. Smooth only normals within continuous surfaces;
        # angle-based edge splitting preserves holes, nut flats and interfaces.
        for poly in mesh.polygons: poly.use_smooth = True
        mod = obj.modifiers.new('Preserve CAD hard edges', 'EDGE_SPLIT')
        mod.split_angle = .55; mod.use_edge_angle = True
        return obj

    def plane_wall(y=-shared['dowel_wall_axis']):
        bpy.ops.mesh.primitive_plane_add(size=200, location=(0, y / 1000, 0), rotation=(1.57079632679, 0, 0))
        bpy.context.object.data.materials.append(materials['wall'])

    def light(name, xyz, power, size, target):
        ld = bpy.data.lights.new(name, 'AREA'); ld.energy = power; ld.shape = 'DISK'; ld.size = size
        ob = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(ob)
        ob.location = Vector(xyz); ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()

    def setup(eye, target, span, size):
        scene = bpy.context.scene
        scene.render.engine = 'CYCLES'; scene.cycles.samples = 64
        scene.cycles.use_denoising = True
        scene.render.resolution_x, scene.render.resolution_y = size
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'PNG'
        scene.world.use_nodes = True
        scene.world.node_tree.nodes.get('Background').inputs['Color'].default_value = (.80,.78,.72,1)
        scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value = .8
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.exposure = -2
        target = Vector(target) / 1000
        cam = bpy.data.cameras.new('Camera'); obj = bpy.data.objects.new('Camera', cam)
        bpy.context.collection.objects.link(obj); scene.camera = obj
        direction = (Vector(eye)/1000-target).normalized()
        obj.location = target + direction * (span/1000 * 55/36)
        obj.rotation_euler = (target - obj.location).to_track_quat('-Z', 'Y').to_euler()
        cam.type = 'PERSP'; cam.lens = 55; cam.sensor_width = 36; cam.sensor_fit = 'HORIZONTAL'
        cam.clip_start = .001; cam.clip_end = 1000
        # Keep the complete product and visible wall in front of each emitter.
        # Close, grazing emitters previously cut a sharp dark half-plane across
        # the side and exploded views where the wall crossed their back sides.
        light('Raking window', (-.6, .6, .9), 42, .45, target)
        light('Soft fill', (.65, .8, .35), 20, .7, target)
        light('Top softbox', (.02, .3, 1.2), 25, .6, target)
        scene.render.film_transparent = False

    def assembly(base='clamp', mat='graphite', offset=(0, 0, 0), fitted=True, head=None):
        item('dowel', 'pine', offset)
        if base == 'clamp':
            for code in ('clamp-rear', 'clamp-front'): item(code, mat, offset)
            for i in range(2):
                item(f'clamp-bolt-{i}', 'steel', offset); item(f'clamp-nut-{i}', 'steel', offset)
            if fitted: item('cover',mat,offset)
        if fitted:
            mount=offset
            item(head or 'hook-j', mat, mount)
            for code in ('lock-bolt', 'lock-nut'): item(code, 'steel', mount)


    def save(name):
        if name not in selected_names():
            return
        bpy.context.scene.render.filepath = str(DRAW / (name + '.png'))
        bpy.ops.render.render(write_still=True)
        # Classify a regular pixel grid by primary camera-ray material hits.
        # Neighbour agreement excludes antialiased silhouettes; measurements
        # use the saved display-referred PNG, never shader input colours.
        scene = bpy.context.scene; cam = scene.camera
        width = scene.render.resolution_x*scene.render.resolution_percentage//100
        height = scene.render.resolution_y*scene.render.resolution_percentage//100
        frame = cam.data.view_frame(scene=scene)
        xmin,xmax = min(v.x for v in frame),max(v.x for v in frame)
        ymin,ymax = min(v.y for v in frame),max(v.y for v in frame)
        rotation = cam.matrix_world.to_3x3(); deps = bpy.context.evaluated_depsgraph_get()
        def hit_material(x,y):
            direction = rotation @ Vector((xmin+(xmax-xmin)*(x+.5)/width,
                            ymax-(ymax-ymin)*(y+.5)/height,frame[0].z))
            hit = scene.ray_cast(deps,cam.location,direction.normalized())
            return hit[4].data.materials[0].name if hit[0] and hit[4].data.materials else None
        samples = {}
        for y in range(8,height-8,16):
            for x in range(8,width-8,16):
                mat = hit_material(x,y)
                if mat not in ('wall','graphite','stone','pine'): continue
                if all(hit_material(x+dx,y+dy)==mat for dx,dy in ((-3,0),(3,0),(0,-3),(0,3))):
                    samples.setdefault(mat,[]).append([x,y])
        lighting_samples[name] = dict(size=[width,height],materials=samples)
        (DRAW / 'lighting-samples.json').write_text(json.dumps(lighting_samples))
        print('RENDERED', name, flush=True)

    for base,tag in [('clamp','hook-j')]:
        clear(); plane_wall(); assembly(base)
        setup((128, 220, 100), (0, 24, 0), 150, (1200, 1200)); save('hero-' + tag)
        clear(); plane_wall(); assembly(base)
        setup((330, 180, 32), (0, 28, 0), 136, (1400, 1000)); save('side-' + tag)

    clear(); plane_wall(); assembly('clamp', head='hook-j-deep')
    setup((128, 220, 100), (0, 28, 0), 165, (1200, 1200)); save('hero-hook-j-deep')
    clear(); plane_wall(); assembly('clamp', head='hook-j-deep')
    setup((330, 180, 32), (0, 32, 0), 150, (1400, 1000)); save('side-hook-j-deep')
    clear(); plane_wall(); assembly('clamp', head='ring-holder')
    item('pump-barrel', 'prop'); item('pump-head', 'prop')
    setup((220, 300, 120), (0, 42, -20), 250, (1200, 1400)); save('hero-ring-holder')

    clear(); plane_wall(-95)
    item('clamp-rear', offset=(0, -40, 0)); item('clamp-front')
    item('hook-j', offset=(0, 44, 0)); item('cover', offset=(0, 112, 0))
    for i in range(2):
        item(f'clamp-nut-{i}', 'steel', (0, -48, 0))
        item(f'clamp-bolt-{i}', 'steel', (0, 10, 0))
    item('lock-bolt', 'steel', (0, 0, -24))
    item('lock-nut', 'steel', (0, 44, 0))
    # A less grazing view keeps the visible wall close enough to receive the
    # same studio illumination across the complete exploded assembly.
    setup((340, 260, 170), (0, 65, -2), 295, (1700, 1100)); save('exploded')

    clear(); plane_wall()
    for x,base,mat in [(-65,'clamp','graphite'),(65,'clamp','stone')]:
        assembly(base,mat=mat,offset=(x,0,0))
    setup((130, 550, 150), (0, 23, 0), 285, (1800, 1050)); save('colour-options')

    clear()
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -.0002))
    bpy.context.object.data.materials.append(materials['wall'])
    positions = [('clamp-rear',-150,95),('clamp-front',-80,95),('cover',-10,95),('hook-j',65,95),
                 ('hook-j-deep',-150,-15),('fit-coupon',-55,-15),('fit-coupon-2',75,-15)]
    assert {code for code,_,_ in positions} == set(json.loads((ROOT/'cad/accessories/manifest.json').read_text())['parts'])
    for code, x, y in positions: item(code + '-print', offset=(x, y, 0))
    setup((140, -310, 420), (0, 30, 9), 500, (1700, 1400))
    # Upward-facing parts receive more direct light in the flat lay; match
    # their charcoal brightness to the mounted views without changing material.
    for obj in bpy.context.scene.objects:
        if obj.type=='LIGHT': obj.data.energy *= .7
    bpy.context.scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value *= .7
    save('print-poses')


def write_extra_geometry():
    """Mesh the Ring holder (cad/accessories/ring-holder.step, clamp-local) and its stand-in pump for the worker."""
    sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
    import FreeCAD as A
    import Part
    import MeshPart
    report = json.loads((ROOT / 'cad/accessories/ring-holder.json').read_text())
    assert report['source_sha256'] == hashlib.sha256((ROOT / 'scripts/ring_holder.py').read_bytes()).hexdigest(), \
        'Stale Ring holder: run ring_holder.py first'
    lay, V = report['layout'], A.Vector
    oy, top = lay['OY'], 23.0                         # barrel axis (clamp-local y) and the ring top
    shapes = {'ring-holder': Part.read(str(ROOT / 'cad/accessories/ring-holder.step')),
              'pump-barrel': Part.makeCylinder(35.1 / 2, top + 105, V(0, oy, -105)),
              'pump-head': Part.makeCylinder(27, 26, V(0, oy + 4, top))}
    out = {}
    for code, shape in shapes.items():
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=.05, AngularDeflection=.15, Relative=False)
        points, tris = mesh.Topology
        out[code] = dict(vertices=[[q.x, q.y, q.z] for q in points], triangles=[list(t) for t in tris])
    EXTRA.write_text(json.dumps(out))


def main():
    if '--render-worker' in sys.argv:
        render_worker(); return
    manifest = json.loads((ROOT / 'cad/accessories/manifest.json').read_text())
    assert manifest['build_source_sha256'] == hashlib.sha256((ROOT / 'scripts/accessories.py').read_bytes()).hexdigest(), 'Stale build: run accessories.py first'
    texture_license = json.loads((TEXTURES / 'LICENSE.json').read_text())
    for texture in texture_license['files']:
        assert hashlib.sha256((TEXTURES / texture['file']).read_bytes()).hexdigest() == texture['sha256'], 'Pine texture hash mismatch'
    write_extra_geometry()
    for name in RETIRED_RENDERS:
        (DRAW / (name + '.png')).unlink(missing_ok=True)
    command = ['/Applications/Blender.app/Contents/MacOS/Blender', '-b', '--python', str(Path(__file__).resolve()), '--', '--render-worker']
    selected = selected_names()
    if '--only' in sys.argv:
        command += ['--only', ','.join(sorted(selected))]
    (DRAW / 'lighting-samples.json').unlink(missing_ok=True)
    with (DRAW / 'render.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    EXTRA.unlink(missing_ok=True)
    if result.returncode:
        print((DRAW / 'render.log').read_text()[-5000:]); raise SystemExit(result.returncode)
    from PIL import Image, ImageDraw, ImageFont
    samples = json.loads((DRAW / 'lighting-samples.json').read_text())
    previous = json.loads((DRAW / 'renders.json').read_text()) if selected != set(NAMES) else {}
    previous_renders = {r['file']: r for r in previous.get('renders', [])}
    brightness = {name: row for name, row in previous.get('brightness', {}).get('measurements', {}).items() if name in NAMES}
    failures = []
    for name in NAMES:
        if name not in selected:
            assert name in brightness and all(r['target_pass'] for r in brightness[name].values()), name
            continue
        with Image.open(DRAW / (name+'.png')) as source:
            pixels = source.convert('RGB')
            assert list(pixels.size)==samples[name]['size'], 'Lighting sample dimensions'
            rows = {}
            for mat,points in samples[name]['materials'].items():
                rgb = [pixels.getpixel(tuple(p)) for p in points]
                assert len(rgb)>=20, (name,mat,'Too few material samples')
                med = [statistics.median(p[i] for p in rgb) for i in range(3)]
                luma = sorted(.2126*r+.7152*g+.0722*b for r,g,b in rgb)
                median = statistics.median(luma)
                rows[mat] = dict(sample_count=len(rgb),median_rgb=med,median_luminance=median,
                                  p10_luminance=luma[int(.1*(len(luma)-1))],p90_luminance=luma[int(.9*(len(luma)-1))])
                ok = (200<=median<=215 if mat=='wall' else 50<=median<=85 if mat=='graphite'
                      else 120<=median<=195 and med[0]>med[1]+8 and med[1]>med[2]+8 if mat=='pine'
                      else 155<=median<=205)
                rows[mat]['target_pass'] = ok
                if not ok: failures.append(dict(render=name,material=mat,measured=rows[mat]))
            assert 'wall' in rows and 'graphite' in rows, 'Missing background or product samples'
            if name not in ('exploded','print-poses'): assert 'pine' in rows, 'Missing pine samples'
            if name=='colour-options': assert 'stone' in rows, 'Missing stone samples'
            brightness[name] = rows
    captions = {
        'hero-hook-j': ('J HOOK / M4 CLAMP', '35 mm reach  /  R10 root + R3 tip  /  graphite + wood'),
        'exploded': ('ONE INTERFACE', 'Rear saddle  /  front receiver  /  integral J hook  /  friction cover'),
        'side-hook-j': ('J HOOK / PROFILE', '22 mm wide  /  9 mm floor  /  10 mm wall gap'),
        'colour-options': ('STONE / GRAPHITE', 'M4 hook clamp  /  two palettes on wood'),
        'print-poses': ('SEVEN PRINT JOBS', 'M4 hook clamp / Integral hooks / Both fit coupons'),
        'hero-hook-j-deep': ('DEEP J HOOK / M4 CLAMP', '45 mm reach  /  same tongue, plate and lock  /  graphite + wood'),
        'side-hook-j-deep': ('DEEP J HOOK / PROFILE', '+10 mm on the straight floor  /  R10 root + R3 lip unchanged'),
        'hero-ring-holder': ('RING HOLDER / TEST PRINT', 'C-ring for the floor pump on hook-j\'s interface  /  '
                                                         'the dark pump is a stand-in, not product'),
    }
    fonts = Path('/System/Library/Fonts/Supplemental')
    for name in NAMES:
        if name not in selected:
            continue
        path = DRAW / (name + '.png')
        with Image.open(path) as source:
            source.load(); w, h = source.size
            canvas = Image.new('RGB', (w, h + 130), (237, 234, 225))
            canvas.paste(source, (0, 0))
            draw = ImageDraw.Draw(canvas)
            title, detail = captions[name]
            draw.text((42, h + 22), title, font=ImageFont.truetype(str(fonts / 'Arial.ttf'), 27), fill=(44, 48, 45))
            draw.text((42, h + 67), detail, font=ImageFont.truetype(str(fonts / 'Arial.ttf'), 19), fill=(93, 94, 87))
            canvas.save(path)
    record = dict(status='FAIL' if failures else 'PASS', geometry_sha256=hashlib.sha256((DRAW / 'geometry.json').read_bytes()).hexdigest(), build_source_sha256=manifest['build_source_sha256'], source='FreeCAD geometry.json; geometry unchanged in Blender',
                  renderer_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  pine_texture=texture_license, camera='Perspective, 55 mm lens', lighting='Raking area key, soft fill, full wall plane',
                  exposure_ev=-2, camera_only_backdrop_fill=3.8, print_pose_light_scale=.7,
                  brightness=dict(method='Median display-referred Rec.709 luminance (0-255), regular 16-pixel grid classified by camera-ray material with 3-pixel neighbour agreement; excludes caption.',
                    targets=dict(wall_luminance=[200,215],graphite_luminance=[50,85],pine_luminance=[120,195],
                                 pine_colour='Median R > G+8 and G > B+8',stone_luminance=[155,205]),
                    measurements=brightness,failures=failures),
                  renders=[dict(file=name + '.png', bytes=(DRAW / (name + '.png')).stat().st_size)
                           if name in selected else previous_renders[name + '.png'] for name in NAMES],
                  limitations='Digital prototypes. No physical fit, load or printing claims.')
    (DRAW / 'renders.json').write_text(json.dumps(record, indent=2) + '\n')
    (DRAW / 'lighting-samples.json').unlink()
    if failures:
        print(json.dumps(failures,indent=2)); raise SystemExit(1)
    print(f'PASS: rendered, reopened and measured {len(selected)} PNGs headlessly; {len(NAMES) - len(selected)} unchanged PNGs retain their measurements.')


if __name__ == '__main__':
    main()

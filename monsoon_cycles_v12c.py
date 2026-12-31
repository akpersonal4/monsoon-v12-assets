"""Blender 4.5.18 LTS Cycles v12 — real CC0 assets + baked AO pass + decals — calibrated monsoon dusk street (8-9/10 path).
Env: MONSOON_ROOT, MONSOON_GLB, MONSOON_OUT, MONSOON_X, MONSOON_Y, MONSOON_SPP, MONSOON_PREVIEW
"""
import bpy, os, math
from mathutils import Vector

ROOT = os.environ.get('MONSOON_ROOT', r'C:\Users\aleckhan\AppData\Local\Temp\opencode')
GLB = os.environ.get('MONSOON_GLB', os.path.join(ROOT, 'monsoon_frame.glb'))
OUT = os.environ.get('MONSOON_OUT', os.path.join(ROOT, 'cycles_frame_####.png'))
RX = int(os.environ.get('MONSOON_X', '1280'))
RY = int(os.environ.get('MONSOON_Y', '720'))
SPP = int(os.environ.get('MONSOON_SPP', '64'))
PREVIEW = os.environ.get('MONSOON_PREVIEW', '0') == '1'

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
print('IMPORT:', GLB, os.path.exists(GLB))
bpy.ops.import_scene.gltf(filepath=GLB)
bpy.context.view_layer.update()  # v12b: resolve parented world matrices before bbox checks
with open('/content/materials_map.txt','w',encoding='utf-8') as mf:
    for i,m in enumerate(list(bpy.data.materials)):
        bs = m.node_tree.nodes.get('Principled BSDF') if m.use_nodes else None
        bc = [round(x,2) for x in bs.inputs['Base Color'].default_value[:3]] if bs else []
        ims = [n.image.name for n in m.node_tree.nodes if n.type=='TEX_IMAGE' and n.image] if m.use_nodes else []
        mf.write(f"{i} | {m.name} | {bc} | {ims[:2]}\n")
if os.environ.get('MONSOON_MAPONLY')=='1':
    import sys; sys.exit(0)


# ---------- color spaces ----------
for img in bpy.data.images:
    n = img.name.lower()
    if n.endswith('.hdr') or n.endswith('.exr'):
        img.colorspace_settings.name = 'Linear Rec.709'
    elif any(k in n for k in ('diff', 'color', 'emissive', 'albedo')):
        img.colorspace_settings.name = 'sRGB'
    else:
        img.colorspace_settings.name = 'Non-Color'

# ---------- HDRI world + Volume Scatter (post-rain dusk mist) ----------
world = bpy.data.worlds.new('MonsoonSky'); scene.world = world
world.use_nodes = True
nt = world.node_tree; nt.nodes.clear()
cloud = nt.nodes.new('ShaderNodeTexEnvironment')
cloud.image = bpy.data.images.load(os.path.join(ROOT, 'assets', 'hdri', 'kloofendal_38d_partly_cloudy_puresky_1k.hdr'))
dusk = nt.nodes.new('ShaderNodeTexEnvironment')
dusk.image = bpy.data.images.load(os.path.join(ROOT, 'assets', 'hdri', 'qwantani_dusk_1_puresky_1k.hdr'))
bg_vis = nt.nodes.new('ShaderNodeBackground'); bg_vis.inputs['Strength'].default_value = 0.75
bg_lit = nt.nodes.new('ShaderNodeBackground'); bg_lit.inputs['Strength'].default_value = 0.60
lp = nt.nodes.new('ShaderNodeLightPath')
mix = nt.nodes.new('ShaderNodeMixShader')
out = nt.nodes.new('ShaderNodeOutputWorld')
vol = nt.nodes.new('ShaderNodeVolumeScatter')
vol.inputs['Density'].default_value = 0.0045
vol.inputs['Anisotropy'].default_value = 0.70
vol.inputs['Color'].default_value = (0.62, 0.70, 0.82, 1)
nt.links.new(cloud.outputs['Color'], bg_vis.inputs['Color'])
nt.links.new(dusk.outputs['Color'], bg_lit.inputs['Color'])
nt.links.new(lp.outputs['Is Camera Ray'], mix.inputs[0])
nt.links.new(bg_lit.outputs['Background'], mix.inputs[1])
nt.links.new(bg_vis.outputs['Background'], mix.inputs[2])
nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
# World Volume Scatter removed: infinite optical depth absorbs all light in Cycles.
# Finite MonsoonMist cube below provides localized mist instead.

# ---------- full ground to kill horizon leak ----------
bpy.ops.mesh.primitive_plane_add(size=1200, location=(0, 0, -0.02))
g = bpy.context.active_object; g.name = 'FullGround'
gm = bpy.data.materials.new('GroundAsphalt'); gm.use_nodes = True
gb = gm.node_tree.nodes.get('Principled BSDF')
gb.inputs['Base Color'].default_value = (0.035, 0.038, 0.042, 1)
gb.inputs['Roughness'].default_value = 0.62
g.data.materials.append(gm)

# ---------- wet asphalt + sharp noise-masked puddles + transmissive glass ----------
for mat in bpy.data.materials:
    if not mat.use_nodes: continue
    nodes = mat.node_tree.nodes
    bsdf = next((x for x in nodes if x.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: continue
    n = mat.name.lower()
    if 'road' in n or 'asphalt' in n:
        tc = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 0.28
        noise.inputs['Detail'].default_value = 6.0
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].position = 0.48
        ramp.color_ramp.elements[0].color = (0.015, 0.015, 0.015, 1)
        ramp.color_ramp.elements[1].position = 0.53
        ramp.color_ramp.elements[1].color = (0.82, 0.82, 0.82, 1)
        mat.node_tree.links.new(tc.outputs['Object'], noise.inputs['Vector'])
        mat.node_tree.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        mat.node_tree.links.new(ramp.outputs['Color'], bsdf.inputs['Roughness'])
        bsdf.inputs['Coat Weight'].default_value = 1.0
        bsdf.inputs['Coat Roughness'].default_value = 0.03
        bsdf.inputs['IOR'].default_value = 1.45
        print('WET ROAD:', mat.name)
    elif bsdf.inputs['Roughness'].default_value < 0.10 and bsdf.inputs['Metallic'].default_value < 0.3:
        # blue-grey window glass -> transmissive so warm interiors show
        bsdf.inputs['Transmission Weight'].default_value = 0.88
        bsdf.inputs['Roughness'].default_value = 0.03
        bsdf.inputs['IOR'].default_value = 1.45
        print('GLASS:', mat.name)

# ---------- finite volumetric mist cube (localized, not infinite world volume) ----------
if not PREVIEW:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 12))
    vc = bpy.context.active_object; vc.name = 'MonsoonMist'
    vc.scale = (180, 180, 28)
    vm = bpy.data.materials.new('MistVolume'); vm.use_nodes = True
    vn = vm.node_tree.nodes; vn.clear()
    pv = vn.new('ShaderNodeVolumePrincipled')
    pv.inputs['Density'].default_value = 0.0022
    pv.inputs['Anisotropy'].default_value = 0.68
    pv.inputs['Color'].default_value = (0.62, 0.71, 0.82, 1)
    vo = vn.new('ShaderNodeOutputMaterial')
    vm.node_tree.links.new(pv.outputs['Volume'], vo.inputs['Volume'])
    vc.data.materials.append(vm)

# ---------- warm interior emissive planes + 2700K window/street lights ----------
# Three.js (x,y,z) -> Blender (x,-z,y); house front face Three z = hz+3.52*s
HOUSES = [
    (4.5, -7.6, 1.00, [1, 2, 0, 3]),
    (-15.0, -8.2, 0.94, [1, 0, 1, 1]),
    (-31.0, -8.0, 0.90, [0, 1, 1, 0]),
    (19.0, -8.5, 0.86, [1, 0, 0, 1]),
    (-48.0, -9.0, 0.88, [0, 1, 0, 1]),
    (-63.0, -9.5, 0.92, [1, 0, 0, 1]),
]
WIN_POS = [(-2.55, 5.15), (2.55, 5.15), (-2.55, 2.15), (2.55, 2.15)]
em_mat = bpy.data.materials.new('WarmInterior'); em_mat.use_nodes = True
en = em_mat.node_tree.nodes; en.clear()
em = en.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (1.0, 0.62, 0.28, 1)
em.inputs['Strength'].default_value = 1.2
eo = en.new('ShaderNodeOutputMaterial'); em_mat.node_tree.links.new(em.outputs['Emission'], eo.inputs['Surface'])

def add_point(name, loc, energy, color, radius=0.25):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.shape = 'RECTANGLE'; ld.size = 0.9; ld.size_y = 0.9
    ld.energy = energy * 1.6; ld.color = color
    ld.spread = math.radians(65)
    lo = bpy.data.objects.new(name, ld); lo.location = loc
    lo.rotation_euler = (math.radians(90), 0, 0)  # faces outward (-Y) toward street
    scene.collection.objects.link(lo)

for hi, (hx, hz, s, pat) in enumerate(HOUSES):
    for wi, ((wx, wy), lvl) in enumerate(zip(WIN_POS, pat)):
        if not lvl: continue
        x = hx + wx * s
        y_front = -(hz + 3.52 * s)   # wall front in Blender Y
        z = wy * s
        # interior warm quad just behind glass
        bpy.ops.mesh.primitive_plane_add(size=1, location=(x, y_front - 0.06, z))
        q = bpy.context.active_object; q.name = f'WarmRoom_{hi}_{wi}'
        q.rotation_euler = (math.radians(90), 0, 0)
        q.scale = (1.32 * s, 1.38 * s, 1)
        q.data.materials.append(em_mat)
        add_point(f'WinLight_{hi}_{wi}', (x, y_front - 0.12, z),
                  35 + 25 * lvl, (1.0, 0.68, 0.36), 0.25)

for lx in (-35, -24, -13):
    add_point(f'StreetLamp_{lx}', (lx + 0.85, 2.70, 5.0), 110, (1.0, 0.74, 0.42), 0.30)

# ---------- cool overcast sky fill (reveals black hatchback contours) ----------
fill_sky = bpy.data.lights.new('SkyFill', 'AREA')
fill_sky.shape = 'RECTANGLE'; fill_sky.size = 5.0; fill_sky.size_y = 3.0
fill_sky.energy = 90.0; fill_sky.color = (0.75, 0.84, 1.0)
fso = bpy.data.objects.new('SkyFill', fill_sky)
fso.location = (7.5, -6.5, 4.2)
fso.rotation_euler = (target_track := (Vector((1.8, -0.55, 0.8)) - Vector((7.5, -6.5, 4.2))).to_track_quat('-Z','Y')).to_euler()
scene.collection.objects.link(fso)

# ---------- warm low dusk sun ----------
sun_data = bpy.data.lights.new('DuskSun', 'SUN')
sun_data.energy = 2.2; sun_data.color = (1.0, 0.72, 0.45)
sun_data.angle = math.radians(3.0)
sun_obj = bpy.data.objects.new('DuskSun', sun_data)
scene.collection.objects.link(sun_obj)
sun_obj.rotation_euler = (math.radians(72), math.radians(15), math.radians(-35))

# ---------- DIRECT BLENDER WEATHERING (glTF index-based + world-Z damp) ----------
import random as _rnd
_rnd.seed(7)

def load_tex(path, srgb=True):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = 'sRGB' if srgb else 'Non-Color'
    return img

dp_diff = load_tex(os.path.join(ROOT, 'assets', 'damaged_plaster', 'damaged_plaster_diff_1k.jpg'), True)
dp_norm = load_tex(os.path.join(ROOT, 'assets', 'damaged_plaster', 'damaged_plaster_nor_gl_1k.jpg'), False)
allm = list(bpy.data.materials)
print('MAT COUNT', len(allm), 'MAT3', allm[3].name if len(allm)>3 else None)

def apply_wall_weather(mat):
    if not mat or not mat.use_nodes: return
    nd = mat.node_tree.nodes; lk = mat.node_tree.links
    bsdf = next((x for x in nd if x.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: return
    tc = nd.new('ShaderNodeTexCoord')
    # vertical rain streaks (stretched along Z)
    mp = nd.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.2, 1.2, 0.45)
    lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    n1 = nd.new('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 1.8; n1.inputs['Detail'].default_value = 4.0
    lk.new(mp.outputs['Vector'], n1.inputs['Vector'])
    streak = nd.new('ShaderNodeValToRGB')
    streak.color_ramp.elements[0].position = 0.30
    streak.color_ramp.elements[0].color = (0.62, 0.58, 0.52, 1)
    streak.color_ramp.elements[1].position = 0.68
    streak.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    lk.new(n1.outputs['Fac'], streak.inputs['Fac'])
    # rising damp from ground (world Z 0..1.4 m)
    geo = nd.new('ShaderNodeNewGeometry'); sep = nd.new('ShaderNodeSeparateXYZ')
    lk.new(geo.outputs['Position'], sep.inputs['Vector'])
    zr = nd.new('ShaderNodeMapRange'); zr.inputs['From Min'].default_value = 0.0
    zr.inputs['From Max'].default_value = 1.6; zr.inputs['To Min'].default_value = 0.52
    zr.inputs['To Max'].default_value = 1.0
    lk.new(sep.outputs['Z'], zr.inputs['Value'])
    # localized exposed-brick patches
    n2 = nd.new('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 0.55; n2.inputs['Detail'].default_value = 4.0
    lk.new(tc.outputs['Object'], n2.inputs['Vector'])
    pr = nd.new('ShaderNodeValToRGB')
    pr.color_ramp.elements[0].position = 0.68; pr.color_ramp.elements[0].color = (0,0,0,1)
    pr.color_ramp.elements[1].position = 0.80; pr.color_ramp.elements[1].color = (0.38,0.38,0.38,1)
    lk.new(n2.outputs['Fac'], pr.inputs['Fac'])
    dp = nd.new('ShaderNodeTexImage'); dp.image = dp_diff
    dmap = nd.new('ShaderNodeMapping'); dmap.inputs['Scale'].default_value = (0.55,0.55,0.55)
    lk.new(tc.outputs['Object'], dmap.inputs['Vector']); lk.new(dmap.outputs['Vector'], dp.inputs['Vector'])
    mix = nd.new('ShaderNodeMixRGB'); mix.blend_type = 'MIX'
    lk.new(pr.outputs['Color'], mix.inputs[0])
    orig = bsdf.inputs['Base Color'].links[0] if bsdf.inputs['Base Color'].links else None
    if orig:
        src = orig.from_socket; lk.remove(orig); lk.new(src, mix.inputs[1])
    else:
        mix.inputs[1].default_value = bsdf.inputs['Base Color'].default_value
    lk.new(dp.outputs['Color'], mix.inputs[2])
    dark1 = nd.new('ShaderNodeMixRGB'); dark1.blend_type = 'MULTIPLY'; dark1.inputs[0].default_value = 0.34
    lk.new(mix.outputs['Color'], dark1.inputs[1]); lk.new(streak.outputs['Color'], dark1.inputs[2])
    dark2 = nd.new('ShaderNodeMixRGB'); dark2.blend_type = 'MULTIPLY'; dark2.inputs[0].default_value = 0.75
    lk.new(dark1.outputs['Color'], dark2.inputs[1]); lk.new(zr.outputs['Result'], dark2.inputs[2])
    lk.new(dark2.outputs['Color'], bsdf.inputs['Base Color'])
    dn = nd.new('ShaderNodeTexImage'); dn.image = dp_norm
    lk.new(dmap.outputs['Vector'], dn.inputs['Vector'])
    nm = nd.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.55
    lk.new(dn.outputs['Color'], nm.inputs['Color'])
    nmix = nd.new('ShaderNodeMixRGB'); nmix.inputs[0].default_value = 0.22
    orig_n = bsdf.inputs['Normal'].links[0].from_socket if bsdf.inputs['Normal'].links else None
    if orig_n: lk.new(orig_n, nmix.inputs[1])
    lk.new(nm.outputs['Normal'], nmix.inputs[2])
    lk.new(nmix.outputs['Color'], bsdf.inputs['Normal'])
    print('WEATHERED WALL:', mat.name)

# v12: detect warm-tan plaster materials by linear base color (robust to new car/human mats)
# v12b: glTF importer puts baseColorFactor in a Multiply node (BSDF Base Color stays white),
# so target names from verified GLB warm-tan plaster indices [2,3,43,69,95,121,147,175,201,227].
WALL_NAMES = {'Material_%d'%i for i in (2,3,43,69,95,121,147,175,201,227)}
wall_mats = [m for m in bpy.data.materials if m.name in WALL_NAMES]
print('WALL MATS DETECTED:', len(wall_mats), [m.name for m in wall_mats])
for m in wall_mats:
    apply_wall_weather(m)

# plinth / white stone -> darker damp rubble
for m in bpy.data.materials:
    if m.name not in ('Material_0', 'Material_1', 'Material_2', 'Material_4', 'Material_19'):
        continue
    if not m.use_nodes: continue
    bsdf = next((x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: continue
    bc = bsdf.inputs['Base Color'].default_value[:3]
    if min(bc) > 0.82 and bsdf.inputs['Metallic'].default_value < 0.2:
        nd = m.node_tree.nodes; lk = m.node_tree.links
        dm = nd.new('ShaderNodeMixRGB'); dm.blend_type = 'MULTIPLY'; dm.inputs[0].default_value = 0.60
        orig = bsdf.inputs['Base Color'].links[0] if bsdf.inputs['Base Color'].links else None
        if orig:
            src = orig.from_socket; lk.remove(orig); lk.new(src, dm.inputs[1])
        else:
            dm.inputs[1].default_value = bc + (1,)
        dm.inputs[2].default_value = (0.45, 0.43, 0.40, 1)
        lk.new(dm.outputs['Color'], bsdf.inputs['Base Color'])
        print('DAMP PLINTH:', m.name)

# ---------- GEMINI v10: AO grime + bevel sharp edges + horizon enclosure ----------
for m in bpy.data.materials:
    if m.name not in WALL_NAMES or not m.use_nodes: continue
    nd = m.node_tree.nodes; lk = m.node_tree.links
    bsdf = next((x for x in nd if x.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: continue
    ao = nd.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.6
    ao_r = nd.new('ShaderNodeValToRGB')
    ao_r.color_ramp.elements[0].position = 0.25; ao_r.color_ramp.elements[0].color = (0.45, 0.43, 0.40, 1)
    ao_r.color_ramp.elements[1].position = 0.90; ao_r.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    lk.new(ao.outputs['AO'], ao_r.inputs['Fac'])
    orig = bsdf.inputs['Base Color'].links[0] if bsdf.inputs['Base Color'].links else None
    mul = nd.new('ShaderNodeMixRGB'); mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 0.55
    if orig:
        src = orig.from_socket; lk.remove(orig); lk.new(src, mul.inputs[1])
    else:
        mul.inputs[1].default_value = bsdf.inputs['Base Color'].default_value
    lk.new(ao_r.outputs['Color'], mul.inputs[2])
    lk.new(mul.outputs['Color'], bsdf.inputs['Base Color'])
    print('AO GRIME:', m.name)

bev_count = 0
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name.startswith(('Box', 'Mesh', 'Cylinder')):
        bb = o.dimensions
        if max(bb) > 3.0 and min(bb) > 0.15:
            bv = o.modifiers.new('Bevel', 'BEVEL')
            bv.width = 0.018; bv.segments = 2; bv.limit_method = 'ANGLE'
            bev_count += 1
print('BEVELLED:', bev_count)

# v12: DistantHouse boxes removed — real horizon houses + compound wall in GLB

# ---------- CAR GROUNDING: snap tires to road, level tilt, tire contact AO ----------
CAR_TOKENS = ('Body', 'Tire', 'Rim', 'Chassis', 'Engine', 'Interior', 'License', 'Door', 'Wheel', 'Brake', 'Disc')
def wb(o):
    return [o.matrix_world @ Vector(c) for c in o.bound_box]
car_objs = []
for o in bpy.data.objects:
    if o.type != 'MESH' or o.name.startswith(('Icosphere','Plane','Sphere','Circle')): continue
    vs = wb(o)
    xs = [v.x for v in vs]; ys = [v.y for v in vs]; zs = [v.z for v in vs]
    cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
    h = max(zs) - min(zs)
    if (abs(cx-1.8) < 2.6 and abs(cy+0.55) < 2.0 and min(zs) < 0.75
            and max(zs) < 2.2 and h > 0.25 and (max(xs)-min(xs)) < 5.5):
        car_objs.append(o)
print('MINT HATCHBACK MESHES:', len(car_objs))
if len(car_objs) < 5:
    print('CAR DIAG:', [(o.name, [round(v,2) for v in ((min(x for x in [p.x for p in wb(o)]), max(x for x in [p.x for p in wb(o)])))]) for o in car_objs[:8]])
if car_objs:
    zs = [v.z for o in car_objs for v in wb(o)]
    min_z = min(zs)
    print('CAR MIN Z BEFORE:', round(min_z, 4), 'objects:', len(car_objs))
    dz = 0.016 - min_z
    for o in car_objs:
        o.location.z += dz
        if abs(o.rotation_euler.x) > 1e-4 or abs(o.rotation_euler.y) > 1e-4:
            o.rotation_euler.x = 0.0
            o.rotation_euler.y = 0.0
    xs = [v.x for o in car_objs for v in wb(o)]
    ys = [v.y for o in car_objs for v in wb(o)]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    # tight dark contact shadow under tires (radial alpha plane)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(cx, cy, 0.012))
    ao = bpy.context.active_object; ao.name = 'CarContactAO'
    ao.scale = ((max(xs) - min(xs)) * 1.05, (max(ys) - min(ys)) * 1.05, 1)
    print('HATCHBACK BBOX:', [round(v,2) for v in (min(xs),max(xs),min(ys),max(ys))])
    am = bpy.data.materials.new('CarAO'); am.use_nodes = True
    an = am.node_tree.nodes; an.clear()
    tc = an.new('ShaderNodeTexCoord'); grad = an.new('ShaderNodeTexGradient')
    grad.gradient_type = 'SPHERICAL'
    ramp = an.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 0.72)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 0.0)
    tr = an.new('ShaderNodeBsdfTransparent')
    mixs = an.new('ShaderNodeMixShader')
    outm = an.new('ShaderNodeOutputMaterial')
    am.node_tree.links.new(tc.outputs['Generated'], grad.inputs['Vector'])
    am.node_tree.links.new(grad.outputs['Fac'], ramp.inputs['Fac'])
    am.node_tree.links.new(ramp.outputs['Alpha'], mixs.inputs[0])
    dif = an.new('ShaderNodeBsdfDiffuse'); dif.inputs['Color'].default_value = (0.015, 0.015, 0.015, 1)
    am.node_tree.links.new(tr.outputs['BSDF'], mixs.inputs[1])
    am.node_tree.links.new(dif.outputs['BSDF'], mixs.inputs[2])
    am.node_tree.links.new(mixs.outputs['Shader'], outm.inputs['Surface'])
    ao.data.materials.append(am)
    print('CAR GROUNDED at', round(cx,2), round(cy,2))

# ---------- cinematic camera (~50 mm, eye-level, flatter perspective, DOF) ----------
cam_data = bpy.data.cameras.new('MainCam')
cam_data.sensor_fit = 'VERTICAL'; cam_data.sensor_height = 24.0; cam_data.lens = 32.9
cam_data.dof.use_dof = False
cam_data.dof.aperture_fstop = 4.0
cam_obj = bpy.data.objects.new('MainCam', cam_data)
scene.collection.objects.link(cam_obj)
cam_obj.location = Vector((8.3, -4.4, 1.75))
target = Vector((-3.5, 5.0, 2.1))
cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat('-Z', 'Y').to_euler()
cam_data.dof.focus_distance = (cam_obj.location - Vector((1.8, -0.55, 0.8))).length
scene.camera = cam_obj

# ---------- Cycles + OptiX/CUDA + OIDN ----------
scene.render.engine = 'CYCLES'
scene.render.resolution_x = RX; scene.render.resolution_y = RY
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = OUT
prefs = bpy.context.preferences.addons['cycles'].preferences
for backend in ('CUDA', 'OPTIX'):
    try:
        prefs.compute_device_type = backend; prefs.get_devices()
        if any(d.type == backend for d in prefs.devices): break
    except Exception: pass
for d in prefs.devices:
    d.use = (d.type != 'CPU')
    print('DEVICE:', d.name, d.type, d.use)
scene.cycles.device = 'GPU' if any(d.type in ('OPTIX', 'CUDA') and d.use for d in prefs.devices) else 'CPU'
scene.cycles.samples = SPP
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'
scene.cycles.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 6
scene.cycles.volume_bounces = 2
scene.cycles.sample_clamp_indirect = 10.0
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.0

try:
    scene.use_nodes = True
    cn = scene.node_tree.nodes; cn.clear()
    vl = scene.view_layers[0]
    vl.use_pass_ambient_occlusion = True
    try: vl.ao_distance = 0.8
    except Exception: pass
    rl = cn.new('CompositorNodeRLayers')
    aomix = cn.new('CompositorNodeMixRGB')
    aomix.blend_type = 'MULTIPLY'; aomix.inputs[0].default_value = 0.38
    glare = cn.new('CompositorNodeGlare')
    glare.glare_type = 'FOG_GLOW'; glare.threshold = 1.2; glare.mix = -0.85
    comp = cn.new('CompositorNodeComposite')
    scene.node_tree.links.new(rl.outputs['Image'], aomix.inputs[1])
    scene.node_tree.links.new(rl.outputs['AO'], aomix.inputs[2])
    scene.node_tree.links.new(aomix.outputs['Image'], glare.inputs['Image'])
    scene.node_tree.links.new(glare.outputs['Image'], comp.inputs['Image'])
    print('BAKED AO PASS COMPOSITED (0.38)')
except Exception as e:
    print('COMPOSITOR NOTE:', e)

print('RENDER START', RX, 'x', RY, 'spp', SPP, 'device', scene.cycles.device)
bpy.ops.render.render(write_still=True)
print('RENDER DONE', scene.render.filepath)

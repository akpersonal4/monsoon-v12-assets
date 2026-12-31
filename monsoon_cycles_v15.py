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
# v13: Mint GLB ships a flat 4.7x4.7 pure-black "shadow" quad under the car (Material_264)
for o in list(bpy.data.objects):
    if o.type == 'MESH' and any(s.material and s.material.name == 'Material_264' for s in o.material_slots):
        print('V13 DELETE BLACK CAR QUAD:', o.name)
        bpy.data.objects.remove(o, do_unlink=True)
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
bg_vis = nt.nodes.new('ShaderNodeBackground'); bg_vis.inputs['Strength'].default_value = 0.95
bg_lit = nt.nodes.new('ShaderNodeBackground'); bg_lit.inputs['Strength'].default_value = 0.80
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

# ---------- v13: REAL wet asphalt PBR + glossy puddle decals + glossy car paint ----------
def tex(path, srgb=True):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = 'sRGB' if srgb else 'Non-Color'
    return im

asph_col = tex(os.path.join(ROOT, 'assets', 'Asphalt033', 'Asphalt033_1K-JPG_Color.jpg'), True)
asph_nrm = tex(os.path.join(ROOT, 'assets', 'Asphalt033', 'Asphalt033_1K-JPG_NormalGL.jpg'), False)
asph_rgh = tex(os.path.join(ROOT, 'assets', 'Asphalt033', 'Asphalt033_1K-JPG_Roughness.jpg'), False)

def get_bsdf(mat):
    return next((x for x in mat.node_tree.nodes if x.type == 'BSDF_PRINCIPLED'), None) if mat and mat.use_nodes else None

road_mat = bpy.data.materials.get('Material_0')
if road_mat and road_mat.use_nodes:
    nd = road_mat.node_tree.nodes; lk = road_mat.node_tree.links
    bsdf = get_bsdf(road_mat)
    # clear existing Base Color / Normal / Roughness links
    for sock in ('Base Color', 'Normal', 'Roughness'):
        for l in list(bsdf.inputs[sock].links): lk.remove(l)
    tc = nd.new('ShaderNodeTexCoord')
    mp = nd.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.45, 0.45, 0.45)
    lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    ac = nd.new('ShaderNodeTexImage'); ac.image = asph_col; lk.new(mp.outputs['Vector'], ac.inputs['Vector'])
    tint = nd.new('ShaderNodeMixRGB'); tint.blend_type = 'MULTIPLY'; tint.inputs[0].default_value = 1.0
    tint.inputs[2].default_value = (0.46, 0.48, 0.52, 1)  # wet dark asphalt
    lk.new(ac.outputs['Color'], tint.inputs[1]); lk.new(tint.outputs['Color'], bsdf.inputs['Base Color'])
    an = nd.new('ShaderNodeTexImage'); an.image = asph_nrm; lk.new(mp.outputs['Vector'], an.inputs['Vector'])
    nm = nd.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.75
    lk.new(an.outputs['Color'], nm.inputs['Color']); lk.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    # v15: high-contrast irregular puddle mask (rough grainy asphalt + isolated mirror puddles)
    ar = nd.new('ShaderNodeTexImage'); ar.image = asph_rgh; lk.new(mp.outputs['Vector'], ar.inputs['Vector'])
    dryr = nd.new('ShaderNodeValToRGB')
    dryr.color_ramp.elements[0].position = 0.15; dryr.color_ramp.elements[0].color = (0.52,0.52,0.52,1)
    dryr.color_ramp.elements[1].position = 0.85; dryr.color_ramp.elements[1].color = (0.82,0.82,0.82,1)
    lk.new(ar.outputs['Color'], dryr.inputs['Fac'])
    pn = nd.new('ShaderNodeTexNoise'); pn.inputs['Scale'].default_value = 0.24
    pn.inputs['Detail'].default_value = 6.0; pn.inputs['Roughness'].default_value = 0.62
    lk.new(tc.outputs['Object'], pn.inputs['Vector'])
    pr = nd.new('ShaderNodeValToRGB')
    pr.color_ramp.elements[0].position = 0.54; pr.color_ramp.elements[0].color = (0.0,0.0,0.0,1)
    pr.color_ramp.elements[1].position = 0.66; pr.color_ramp.elements[1].color = (1.0,1.0,1.0,1)
    lk.new(pn.outputs['Fac'], pr.inputs['Fac'])
    mixr = nd.new('ShaderNodeMixRGB'); mixr.blend_type = 'MIX'
    lk.new(pr.outputs['Color'], mixr.inputs[0])
    lk.new(dryr.outputs['Color'], mixr.inputs[1])
    mixr.inputs[2].default_value = (0.018,0.018,0.018,1)
    lk.new(mixr.outputs['Color'], bsdf.inputs['Roughness'])
    # clearcoat ONLY inside puddle patches (was global 0.90 = flooded mirror)
    cw = nd.new('ShaderNodeMapRange'); cw.inputs['To Min'].default_value = 0.02
    cw.inputs['To Max'].default_value = 0.95; cw.clamp = True
    lk.new(pr.outputs['Color'], cw.inputs['Value']); lk.new(cw.outputs['Result'], bsdf.inputs['Coat Weight'])
    cr = nd.new('ShaderNodeValToRGB')
    cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = (0.35,0.35,0.35,1)
    cr.color_ramp.elements[1].position = 1.0; cr.color_ramp.elements[1].color = (0.015,0.015,0.015,1)
    lk.new(pr.outputs['Color'], cr.inputs['Fac']); lk.new(cr.outputs['Color'], bsdf.inputs['Coat Roughness'])
    # damp darkening in puddles
    bc_link = bsdf.inputs['Base Color'].links[0].from_socket if bsdf.inputs['Base Color'].links else None
    if bc_link:
        pd = nd.new('ShaderNodeMixRGB'); pd.blend_type = 'MULTIPLY'
        lk.new(pr.outputs['Color'], pd.inputs[0]); lk.new(bc_link, pd.inputs[1])
        pd.inputs[2].default_value = (0.72,0.75,0.80,1)
        lk.new(pd.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['IOR'].default_value = 1.45
    print('V13 WET ASPHALT PBR:', road_mat.name)

# existing puddle decal planes (alpha BLEND, ~8x1.8 at y=0) -> mirror-wet water
for m in bpy.data.materials:
    if not m.use_nodes: continue
    bsdf = get_bsdf(m)
    if not bsdf: continue
    if m.name in ('Material_%d'%i for i in (42,68,94,120,146,172,200,226,252)):
        bsdf.inputs['Roughness'].default_value = 0.018
        bsdf.inputs['Metallic'].default_value = 0.0
        bsdf.inputs['Coat Weight'].default_value = 1.0
        bsdf.inputs['Coat Roughness'].default_value = 0.01
        bsdf.inputs['IOR'].default_value = 1.33
        print('V13 WET PUDDLE DECAL:', m.name)

# v14: remove unlit BLEND alpha puddle decal planes (procedural wet-road puddle mask replaces them)
PUDDLE_MATS = {'Material_%d'%i for i in (42,68,94,120,146,172,200,226,252)}
for o in list(bpy.data.objects):
    if o.type == 'MESH' and any(s.material and s.material.name in PUDDLE_MATS for s in o.material_slots):
        print('V14 DELETE UNLIT PUDDLE DECAL:', o.name)
        bpy.data.objects.remove(o, do_unlink=True)

# v15: Mint hatchback atlas separation — G channel of metallicRoughness texture
# encodes glass (G~80-120), body paint (G~120-200), rubber tires/trim (G~200-256).
car_mat = bpy.data.materials.get('Material_259')
if car_mat and car_mat.use_nodes:
    nd = car_mat.node_tree.nodes; lk = car_mat.node_tree.links
    bsdf = get_bsdf(car_mat)
    for sk in ('Base Color', 'Metallic', 'Roughness', 'Coat Weight', 'Coat Roughness'):
        for l in list(bsdf.inputs[sk].links): lk.remove(l)
    atlas_col = next((n for n in nd if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name == 'sRGB'), None)
    bc_out = atlas_col.outputs['Color'] if atlas_col else None
    if bc_out: lk.new(bc_out, bsdf.inputs['Base Color'])
    mr = nd.new('ShaderNodeTexImage')
    mr.image = tex(os.path.join(ROOT, 'assets', 'MintHatchback', 'car_metallicRoughness.jpg'), False)
    if atlas_col and atlas_col.inputs['Vector'].links:
        lk.new(atlas_col.inputs['Vector'].links[0].from_socket, mr.inputs['Vector'])
    sep = nd.new('ShaderNodeSeparateColor'); lk.new(mr.outputs['Color'], sep.inputs['Color'])
    def ramp(stops):
        r = nd.new('ShaderNodeValToRGB'); cr = r.color_ramp
        cr.elements[0].position = stops[0][0]; cr.elements[0].color = (stops[0][1],)*3 + (1,)
        cr.elements[1].position = stops[-1][0]; cr.elements[1].color = (stops[-1][1],)*3 + (1,)
        for pos, val in stops[1:-1]:
            e = cr.elements.new(pos); e.color = (val,)*3 + (1,)
        lk.new(sep.outputs['Green'], r.inputs['Fac'])
        return r
    rough_r = ramp([(0.0,0.04),(0.38,0.04),(0.46,0.14),(0.74,0.18),(0.82,0.84),(1.0,0.90)])
    metal_r = ramp([(0.0,0.05),(0.40,0.05),(0.48,0.72),(0.76,0.72),(0.84,0.0),(1.0,0.0)])
    coat_r  = ramp([(0.0,1.0),(0.42,1.0),(0.78,1.0),(0.85,0.0),(1.0,0.0)])
    rub_r   = ramp([(0.0,0.0),(0.78,0.0),(0.86,1.0),(1.0,1.0)])
    lk.new(rough_r.outputs['Color'], bsdf.inputs['Roughness'])
    lk.new(metal_r.outputs['Color'], bsdf.inputs['Metallic'])
    lk.new(coat_r.outputs['Color'], bsdf.inputs['Coat Weight'])
    bsdf.inputs['Coat Roughness'].default_value = 0.045
    bsdf.inputs['IOR'].default_value = 1.50
    if bc_out:
        tint = nd.new('ShaderNodeMixRGB'); tint.blend_type = 'MULTIPLY'; tint.inputs[0].default_value = 1.0
        tint.inputs[2].default_value = (0.55,0.74,1.25,1)  # deep dark-blue metallic paint
        lk.new(bc_out, tint.inputs[1])
        rdark = nd.new('ShaderNodeMixRGB'); rdark.blend_type = 'MULTIPLY'
        lk.new(rub_r.outputs['Color'], rdark.inputs[0]); lk.new(tint.outputs['Color'], rdark.inputs[1])
        rdark.inputs[2].default_value = (0.45,0.46,0.48,1)  # matte black rubber
        lk.new(rdark.outputs['Color'], bsdf.inputs['Base Color'])
    print('V15 CAR ATLAS SEPARATION:', car_mat.name)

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
wd_diff = load_tex(os.path.join(ROOT, 'assets', 'dark_wooden_planks', 'dark_wooden_planks_diff_1k.jpg'), True)
wd_norm = load_tex(os.path.join(ROOT, 'assets', 'dark_wooden_planks', 'dark_wooden_planks_nor_gl_1k.jpg'), False)
wm = bpy.data.materials.get('Material_4')
if wm and wm.use_nodes:
    wnd = wm.node_tree.nodes; wlk = wm.node_tree.links
    wbs = get_bsdf(wm)
    for sk in ('Base Color', 'Normal'):
        for l in list(wbs.inputs[sk].links): wlk.remove(l)
    wtc = wnd.new('ShaderNodeTexCoord')
    wmp = wnd.new('ShaderNodeMapping'); wmp.inputs['Scale'].default_value = (1.3, 1.3, 1.3)
    wlk.new(wtc.outputs['Object'], wmp.inputs['Vector'])
    wt = wnd.new('ShaderNodeTexImage'); wt.image = wd_diff; wlk.new(wmp.outputs['Vector'], wt.inputs['Vector'])
    wbright = wnd.new('ShaderNodeMixRGB'); wbright.blend_type = 'MULTIPLY'; wbright.inputs[0].default_value = 1.0
    wbright.inputs[2].default_value = (1.45, 1.35, 1.25, 1)
    wlk.new(wt.outputs['Color'], wbright.inputs[1]); wlk.new(wbright.outputs['Color'], wbs.inputs['Base Color'])
    wn = wnd.new('ShaderNodeTexImage'); wn.image = wd_norm; wlk.new(wmp.outputs['Vector'], wn.inputs['Vector'])
    wnm = wnd.new('ShaderNodeNormalMap'); wnm.inputs['Strength'].default_value = 0.55
    wlk.new(wn.outputs['Color'], wnm.inputs['Color']); wlk.new(wnm.outputs['Normal'], wbs.inputs['Normal'])
    print('V13 WOOD GRAIN:', wm.name)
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
    streak.color_ramp.elements[0].color = (0.78, 0.75, 0.70, 1)
    streak.color_ramp.elements[1].position = 0.68
    streak.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    lk.new(n1.outputs['Fac'], streak.inputs['Fac'])
    # rising damp from ground (world Z 0..1.4 m)
    geo = nd.new('ShaderNodeNewGeometry'); sep = nd.new('ShaderNodeSeparateXYZ')
    lk.new(geo.outputs['Position'], sep.inputs['Vector'])
    zr = nd.new('ShaderNodeMapRange'); zr.inputs['From Min'].default_value = 0.0
    zr.inputs['From Max'].default_value = 1.6; zr.inputs['To Min'].default_value = 0.72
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
    dark1 = nd.new('ShaderNodeMixRGB'); dark1.blend_type = 'MULTIPLY'; dark1.inputs[0].default_value = 0.20
    lk.new(mix.outputs['Color'], dark1.inputs[1]); lk.new(streak.outputs['Color'], dark1.inputs[2])
    dark2 = nd.new('ShaderNodeMixRGB'); dark2.blend_type = 'MULTIPLY'; dark2.inputs[0].default_value = 0.40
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

# v13: bogus DAMP PLINTH pass removed (root cause of grey/dark flat scene)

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
    mul = nd.new('ShaderNodeMixRGB'); mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 0.22
    if orig:
        src = orig.from_socket; lk.remove(orig); lk.new(src, mul.inputs[1])
    else:
        mul.inputs[1].default_value = bsdf.inputs['Base Color'].default_value
    lk.new(ao_r.outputs['Color'], mul.inputs[2])
    lk.new(mul.outputs['Color'], bsdf.inputs['Base Color'])
    print('AO GRIME:', m.name)

# v15: stone masonry plinth (Material_2) — visible damp stone instead of solid black block
pm = bpy.data.materials.get('Material_2')
if pm and pm.use_nodes:
    nd = pm.node_tree.nodes; lk = pm.node_tree.links
    bsdf = get_bsdf(pm)
    for sk in ('Base Color', 'Normal'):
        for l in list(bsdf.inputs[sk].links): lk.remove(l)
    ptc = nd.new('ShaderNodeTexCoord')
    pmp = nd.new('ShaderNodeMapping'); pmp.inputs['Scale'].default_value = (0.85, 0.85, 0.85)
    lk.new(ptc.outputs['Object'], pmp.inputs['Vector'])
    pc = nd.new('ShaderNodeTexImage'); pc.image = dp_diff; lk.new(pmp.outputs['Vector'], pc.inputs['Vector'])
    ptint = nd.new('ShaderNodeMixRGB'); ptint.blend_type = 'MULTIPLY'; ptint.inputs[0].default_value = 1.0
    ptint.inputs[2].default_value = (0.78, 0.79, 0.80, 1)
    lk.new(pc.outputs['Color'], ptint.inputs[1]); lk.new(ptint.outputs['Color'], bsdf.inputs['Base Color'])
    pn2 = nd.new('ShaderNodeTexImage'); pn2.image = dp_norm; lk.new(pmp.outputs['Vector'], pn2.inputs['Vector'])
    pnm = nd.new('ShaderNodeNormalMap'); pnm.inputs['Strength'].default_value = 0.85
    lk.new(pn2.outputs['Color'], pnm.inputs['Color']); lk.new(pnm.outputs['Normal'], bsdf.inputs['Normal'])
    print('V15 STONE MASONRY PLINTH:', pm.name)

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
    # v13: no fake black shadow plane — Cycles raytraced shadows ground the car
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
    aomix.blend_type = 'MULTIPLY'; aomix.inputs[0].default_value = 0.20
    glare = cn.new('CompositorNodeGlare')
    glare.glare_type = 'FOG_GLOW'; glare.threshold = 1.2; glare.mix = -0.85
    comp = cn.new('CompositorNodeComposite')
    scene.node_tree.links.new(rl.outputs['Image'], aomix.inputs[1])
    scene.node_tree.links.new(rl.outputs['AO'], aomix.inputs[2])
    scene.node_tree.links.new(aomix.outputs['Image'], glare.inputs['Image'])
    scene.node_tree.links.new(glare.outputs['Image'], comp.inputs['Image'])
    print('BAKED AO PASS COMPOSITED (0.20)')
except Exception as e:
    print('COMPOSITOR NOTE:', e)

# v14: keep exported leg/hip walk pose (feet on ground), reset ONLY the twisted arm/shoulder chain
ARM_BONES = ('LeftShoulder','LeftArm','LeftForeArm','LeftHand','RightShoulder','RightArm','RightForeArm','RightHand')
for o in bpy.data.objects:
    if o.type != 'ARMATURE': continue
    bnames = {b.name for b in o.pose.bones}
    if not {'Hips', 'LeftUpLeg', 'LeftArm'}.issubset(bnames): continue
    fixed = 0
    for bn in ARM_BONES:
        if bn in o.pose.bones:
            pb = o.pose.bones[bn]; pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = (1, 0, 0, 0); fixed += 1
    bpy.context.view_layer.update()
    print('V14 HUMAN ARM CHAIN RESET:', o.name, fixed, 'of', len(o.pose.bones))

print('RENDER START', RX, 'x', RY, 'spp', SPP, 'device', scene.cycles.device)
bpy.ops.render.render(write_still=True)
print('RENDER DONE', scene.render.filepath)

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
    # v17: organic isolated puddle mask (no circular discs, no uniform mirror flood)
    ar = nd.new('ShaderNodeTexImage'); ar.image = asph_rgh; lk.new(mp.outputs['Vector'], ar.inputs['Vector'])
    dryr = nd.new('ShaderNodeValToRGB')
    dryr.color_ramp.elements[0].position = 0.15; dryr.color_ramp.elements[0].color = (0.55,0.55,0.55,1)
    dryr.color_ramp.elements[1].position = 0.85; dryr.color_ramp.elements[1].color = (0.85,0.85,0.85,1)
    lk.new(ar.outputs['Color'], dryr.inputs['Fac'])
    pn = nd.new('ShaderNodeTexNoise'); pn.inputs['Scale'].default_value = 0.22; pn.inputs['Detail'].default_value = 6.0; pn.inputs['Roughness'].default_value = 0.62
    lk.new(tc.outputs['Object'], pn.inputs['Vector'])
    pr = nd.new('ShaderNodeValToRGB')
    pr.color_ramp.elements[0].position = 0.56; pr.color_ramp.elements[0].color = (0.0,0.0,0.0,1)
    pr.color_ramp.elements[1].position = 0.68; pr.color_ramp.elements[1].color = (1.0,1.0,1.0,1)
    lk.new(pn.outputs['Fac'], pr.inputs['Fac'])
    mixr = nd.new('ShaderNodeMixRGB'); mixr.blend_type = 'MIX'
    lk.new(pr.outputs['Color'], mixr.inputs[0])
    lk.new(dryr.outputs['Color'], mixr.inputs[1])
    mixr.inputs[2].default_value = (0.018,0.018,0.018,1)
    lk.new(mixr.outputs['Color'], bsdf.inputs['Roughness'])
    # coat ONLY inside puddle patches
    cw = nd.new('ShaderNodeMath'); cw.operation = 'MULTIPLY'
    lk.new(pr.outputs['Color'], cw.inputs[0]); cw.inputs[1].default_value = 0.95
    lk.new(cw.outputs['Value'], bsdf.inputs['Coat Weight'])
    cr = nd.new('ShaderNodeValToRGB')
    cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = (0.35,0.35,0.35,1)
    cr.color_ramp.elements[1].position = 1.0; cr.color_ramp.elements[1].color = (0.02,0.02,0.02,1)
    lk.new(pr.outputs['Color'], cr.inputs['Fac']); lk.new(cr.outputs['Color'], bsdf.inputs['Coat Roughness'])
    # damp darkening in puddles
    bc_link = bsdf.inputs['Base Color'].links[0].from_socket if bsdf.inputs['Base Color'].links else None
    if bc_link:
        pd = nd.new('ShaderNodeMixRGB'); pd.blend_type = 'MULTIPLY'; pd.inputs[0].default_value = 1.0
        lk.new(bc_link, pd.inputs[1]); pd.inputs[2].default_value = (0.72,0.75,0.80,1)
        # use puddle mask as factor
        pd2 = nd.new('ShaderNodeMixRGB'); pd2.blend_type = 'MIX'
        lk.new(pr.outputs['Color'], pd2.inputs[0]); lk.new(bc_link, pd2.inputs[1]); lk.new(pd.outputs['Color'], pd2.inputs[2])
        lk.new(pd2.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['IOR'].default_value = 1.45
    print('V17 WET ASPHALT PBR (organic puddles):', road_mat.name)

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

# v18: replace embedded car with better Mint blue hatchback asset (CC0)
# Remove old embedded car meshes (Material_259 etc)
for o in list(bpy.data.objects):
    if o.type == 'MESH':
        mats = [s.material.name for s in o.material_slots if s.material]
        if 'Material_259' in mats or any('car' in (m or '').lower() for m in mats):
            print('V18 DELETE OLD CAR MESH:', o.name, mats)
            bpy.data.objects.remove(o, do_unlink=True)

# Import better car asset
car_glb = os.path.join(ROOT, 'assets', 'mint_blue_hatchback_car.glb')
if os.path.exists(car_glb):
    before = set(bpy.data.objects.keys())
    bpy.ops.import_scene.gltf(filepath=car_glb)
    imported = [bpy.data.objects[n] for n in bpy.data.objects.keys() if n not in before]
    car_meshes = [o for o in imported if o.type == 'MESH']
    print('V18 IMPORTED CAR:', car_glb, 'meshes=', len(car_meshes))
    if car_meshes:
        # compute bounds
        minv = Vector((1e9,1e9,1e9)); maxv = Vector((-1e9,-1e9,-1e9))
        for o in car_meshes:
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                minv.x=min(minv.x,w.x); minv.y=min(minv.y,w.y); minv.z=min(minv.z,w.z)
                maxv.x=max(maxv.x,w.x); maxv.y=max(maxv.y,w.y); maxv.z=max(maxv.z,w.z)
        size = maxv-minv
        target_len = 4.2
        scale = target_len / max(size.x, size.y, 0.001)
        for o in imported:
            o.scale = (o.scale[0]*scale, o.scale[1]*scale, o.scale[2]*scale)
        bpy.context.view_layer.update()
        # recompute bounds after scale
        minv = Vector((1e9,1e9,1e9)); maxv = Vector((-1e9,-1e9,-1e9))
        for o in car_meshes:
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                minv.x=min(minv.x,w.x); minv.y=min(minv.y,w.y); minv.z=min(minv.z,w.z)
                maxv.x=max(maxv.x,w.x); maxv.y=max(maxv.y,w.y); maxv.z=max(maxv.z,w.z)
        center = (minv+maxv)/2
        tx, ty = 1.8, -0.55
        tz = -minv.z + 0.01
        for o in imported:
            o.location.x += (tx - center.x)
            o.location.y += (ty - center.y)
            o.location.z += tz
        bpy.context.view_layer.update()
        for o in imported:
            o.rotation_euler[2] = 2.35
        bpy.context.view_layer.update()
        print('V18 CAR PLACED len=', target_len, 'scale=', scale)
        # material tuning: make it realistic (dark blue metallic, glass, rubber)
        for o in car_meshes:
            for s in o.material_slots:
                m = s.material
                if not m or not m.use_nodes: continue
                bsdf = next((n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'), None)
                if not bsdf: continue
                name = (m.name or '').lower()
                if any(k in name for k in ['glass','window','windshield']):
                    bsdf.inputs['Base Color'].default_value = (0.02,0.03,0.04,1)
                    bsdf.inputs['Metallic'].default_value = 0.0
                    bsdf.inputs['Roughness'].default_value = 0.05
                    if 'Transmission Weight' in bsdf.inputs:
                        bsdf.inputs['Transmission Weight'].default_value = 0.0
                    bsdf.inputs['IOR'].default_value = 1.5
                elif any(k in name for k in ['tire','tyre','rubber','wheel_black']):
                    bsdf.inputs['Base Color'].default_value = (0.03,0.03,0.03,1)
                    bsdf.inputs['Metallic'].default_value = 0.0
                    bsdf.inputs['Roughness'].default_value = 0.9
                elif any(k in name for k in ['chrome','metal','rim','silver']):
                    bsdf.inputs['Metallic'].default_value = 0.9
                    bsdf.inputs['Roughness'].default_value = 0.2
                else:
                    # body paint
                    bsdf.inputs['Base Color'].default_value = (0.05, 0.10, 0.22, 1)
                    bsdf.inputs['Metallic'].default_value = 0.7
                    bsdf.inputs['Roughness'].default_value = 0.25
                    bsdf.inputs['Coat Weight'].default_value = 0.6
                    bsdf.inputs['Coat Roughness'].default_value = 0.06
                    bsdf.inputs['IOR'].default_value = 1.5
                print('V18 CAR MAT:', m.name)
else:
    print('V18 CAR ASSET MISSING:', car_glb)

# v18: skip old MR atlas split (replaced by real car asset)
car_mat = None
mr_atlas = os.path.join(ROOT, 'assets', 'MintHatchback', 'car_metallicRoughness.jpg')
mr_atlas = os.path.join(ROOT, 'assets', 'MintHatchback', 'car_metallicRoughness.jpg')
if car_mat and car_mat.use_nodes and os.path.exists(mr_atlas):
    nd = car_mat.node_tree.nodes; lk = car_mat.node_tree.links
    bsdf = get_bsdf(car_mat)
    if bsdf:
        # clear existing material links on key sockets
        for sk in ('Base Color', 'Metallic', 'Roughness', 'Coat Weight', 'Coat Roughness', 'IOR', 'Normal'):
            for l in list(bsdf.inputs[sk].links): lk.remove(l)
        # base color: keep atlas if present, else dark blue
        atlas_col = next((n for n in nd if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name == 'sRGB'), None)
        if atlas_col:
            lk.new(atlas_col.outputs['Color'], bsdf.inputs['Base Color'])
        else:
            bsdf.inputs['Base Color'].default_value = (0.08, 0.12, 0.20, 1)
        # load MR atlas as Non-Color
        mr_img = bpy.data.images.load(mr_atlas, check_existing=True)
        mr_img.colorspace_settings.name = 'Non-Color'
        mr = nd.new('ShaderNodeTexImage'); mr.image = mr_img
        # reuse UV from atlas if available
        if atlas_col and atlas_col.inputs.get('Vector') and atlas_col.inputs['Vector'].links:
            lk.new(atlas_col.inputs['Vector'].links[0].from_socket, mr.inputs['Vector'])
        else:
            tc2 = nd.new('ShaderNodeTexCoord'); lk.new(tc2.outputs['UV'], mr.inputs['Vector'])
        sep = nd.new('ShaderNodeSeparateColor'); lk.new(mr.outputs['Color'], sep.inputs['Color'])

        # Roughness ramp (G): glass=low, body=mid, rubber=high
        r_ramp = nd.new('ShaderNodeValToRGB')
        r_ramp.color_ramp.elements[0].position = 0.0; r_ramp.color_ramp.elements[0].color = (0.05,0.05,0.05,1)  # glass
        e1 = r_ramp.color_ramp.elements[1]; e1.position = 0.38; e1.color = (0.05,0.05,0.05,1)
        e2 = r_ramp.color_ramp.elements.new(0.46); e2.color = (0.22,0.22,0.22,1)  # body paint
        e3 = r_ramp.color_ramp.elements.new(0.74); e3.color = (0.22,0.22,0.22,1)
        e4 = r_ramp.color_ramp.elements.new(0.82); e4.color = (0.88,0.88,0.88,1)  # rubber
        e5 = r_ramp.color_ramp.elements.new(1.0); e5.color = (0.92,0.92,0.92,1)
        lk.new(sep.outputs['Green'], r_ramp.inputs['Fac'])
        lk.new(r_ramp.outputs['Color'], bsdf.inputs['Roughness'])

        # Metallic ramp (B): body metallic, glass low, rubber zero
        m_ramp = nd.new('ShaderNodeValToRGB')
        m_ramp.color_ramp.elements[0].position = 0.0; m_ramp.color_ramp.elements[0].color = (0.05,0.05,0.05,1)
        m1 = m_ramp.color_ramp.elements[1]; m1.position = 0.40; m1.color = (0.05,0.05,0.05,1)
        m2 = m_ramp.color_ramp.elements.new(0.48); m2.color = (0.75,0.75,0.75,1)  # body
        m3 = m_ramp.color_ramp.elements.new(0.76); m3.color = (0.75,0.75,0.75,1)
        m4 = m_ramp.color_ramp.elements.new(0.84); m4.color = (0.0,0.0,0.0,1)    # rubber
        m5 = m_ramp.color_ramp.elements.new(1.0); m5.color = (0.0,0.0,0.0,1)
        lk.new(sep.outputs['Blue'], m_ramp.inputs['Fac'])
        lk.new(m_ramp.outputs['Color'], bsdf.inputs['Metallic'])

        # Coat: only on body paint band (G mid)
        c_ramp = nd.new('ShaderNodeValToRGB')
        c_ramp.color_ramp.elements[0].position = 0.0; c_ramp.color_ramp.elements[0].color = (0.0,0.0,0.0,1)
        c1 = c_ramp.color_ramp.elements[1]; c1.position = 0.42; c1.color = (0.0,0.0,0.0,1)
        c2 = c_ramp.color_ramp.elements.new(0.50); c2.color = (0.55,0.55,0.55,1)
        c3 = c_ramp.color_ramp.elements.new(0.72); c3.color = (0.55,0.55,0.55,1)
        c4 = c_ramp.color_ramp.elements.new(0.80); c4.color = (0.0,0.0,0.0,1)
        c5 = c_ramp.color_ramp.elements.new(1.0); c5.color = (0.0,0.0,0.0,1)
        lk.new(sep.outputs['Green'], c_ramp.inputs['Fac'])
        lk.new(c_ramp.outputs['Color'], bsdf.inputs['Coat Weight'])
        bsdf.inputs['Coat Roughness'].default_value = 0.08
        bsdf.inputs['IOR'].default_value = 1.50
        print('V17 CAR MR-ATLAS SPLIT:', car_mat.name, 'atlas=', mr_atlas)
else:
    # fallback: safe dark blue paint if atlas missing
    car_mat = bpy.data.materials.get('Material_259')
    if car_mat and car_mat.use_nodes:
        bsdf = get_bsdf(car_mat)
        if bsdf:
            for sk in ('Metallic','Roughness','Coat Weight','Coat Roughness'):
                for l in list(bsdf.inputs[sk].links): lk = car_mat.node_tree.links; lk.remove(l) if False else None
            bsdf.inputs['Base Color'].default_value = (0.08, 0.12, 0.20, 1)
            bsdf.inputs['Metallic'].default_value = 0.75
            bsdf.inputs['Roughness'].default_value = 0.22
            bsdf.inputs['Coat Weight'].default_value = 0.55
            bsdf.inputs['Coat Roughness'].default_value = 0.08
            bsdf.inputs['IOR'].default_value = 1.50
            print('V17 CAR FALLBACK (no atlas):', car_mat.name)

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


# v22: door spill aimed at right building facade
add_point('DoorSpill_1', (5.2, -3.0, 1.8), 120, (1.0, 0.68, 0.38), 0.25)
add_point('DoorSpill_2', (-15.0, -3.2, 1.4), 60, (1.0, 0.68, 0.38), 0.35)
add_point('DoorSpill_3', (-2.5, -2.8, 1.5), 40, (1.0, 0.72, 0.42), 0.3)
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


# ---------- v19: simple street dressing (wires + pole) ----------
def add_pole(x, y, h=5.2):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.07, depth=h, location=(x, y, h/2))
    pole = bpy.context.active_object; pole.name = f'Pole_{x}_{y}'
    mat = bpy.data.materials.new(name=f'PoleMat_{x}_{y}')
    mat.use_nodes=True; b=mat.node_tree.nodes.get('Principled BSDF')
    if b: b.inputs['Base Color'].default_value=(0.18,0.18,0.18,1); b.inputs['Roughness'].default_value=0.6; b.inputs['Metallic'].default_value=0.3
    pole.data.materials.append(mat)
    return pole

def add_wire(p1, p2, sag=0.4):
    # simple sagging wire as thin cylinder segments
    import math
    mid = ((p1[0]+p2[0])/2, (p1[1]+p2[1])/2, (p1[2]+p2[2])/2 - sag)
    pts = [p1, mid, p2]
    for i in range(len(pts)-1):
        a,b = pts[i], pts[i+1]
        dx,dy,dz = b[0]-a[0], b[1]-a[1], b[2]-a[2]
        dist = math.sqrt(dx*dx+dy*dy+dz*dz)
        if dist < 0.01: continue
        cx,cy,cz = (a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2
        bpy.ops.mesh.primitive_cylinder_add(radius=0.012, depth=dist, location=(cx,cy,cz))
        w = bpy.context.active_object; w.name='Wire'
        # orient along vector
        up = Vector((0,0,1))
        v = Vector((dx,dy,dz)).normalized()
        axis = up.cross(v)
        if axis.length > 1e-6:
            axis.normalize()
            angle = up.angle(v)
            w.rotation_mode='AXIS_ANGLE'
            w.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
        mat = bpy.data.materials.new(name='WireMat')
        mat.use_nodes=True; bs=mat.node_tree.nodes.get('Principled BSDF')
        if bs: bs.inputs['Base Color'].default_value=(0.08,0.08,0.08,1); bs.inputs['Roughness'].default_value=0.7; bs.inputs['Metallic'].default_value=0.2
        w.data.materials.append(mat)

# poles along road (kept away from right-building window area)
for px in [-35, -24, -13, 14]:
    add_pole(px, 3.9, 5.4)
# wires
add_wire((-35,3.9,5.2), (-24,3.9,5.2), 0.35)
add_wire((-24,3.9,5.2), (-13,3.9,5.2), 0.35)
add_wire((-13,3.9,5.2), (14,3.9,5.2), 0.45)
print('V19 STREET DRESSING: poles+wires added')

# ---------- v21: simple tree canopy (upper-left depth) ----------
def add_tree(x,y,z,scale=1.0):
    # trunk
    bpy.ops.mesh.primitive_cylinder_add(radius=0.18*scale, depth=2.8*scale, location=(x,y,z+1.4*scale))
    trunk=bpy.context.active_object; trunk.name='TreeTrunk'
    tm=bpy.data.materials.new(name='TrunkMat')
    tm.use_nodes=True; tb=tm.node_tree.nodes.get('Principled BSDF')
    if tb:
        tb.inputs['Base Color'].default_value=(0.12,0.09,0.07,1); tb.inputs['Roughness'].default_value=0.9
    trunk.data.materials.append(tm)
    # canopy blobs
    lm=bpy.data.materials.new(name='LeafMat')
    lm.use_nodes=True; lb=lm.node_tree.nodes.get('Principled BSDF')
    if lb:
        lb.inputs['Base Color'].default_value=(0.08,0.20,0.06,1); lb.inputs['Roughness'].default_value=0.95
        lb.inputs['Specular IOR Level'].default_value=0.1
    for dx,dy,dz,ss in [(0,0,2.8,1.2),( -0.5,0.3,2.4,0.9),(0.6,-0.2,2.5,0.95),(0.1,0.5,3.2,0.8)]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=ss*scale, location=(x+dx*scale,y+dy*scale,z+dz*scale))
        leaf=bpy.context.active_object; leaf.name='Leaf'
        leaf.data.materials.append(lm)

# place trees visible in frame (left foreground/background edge)
add_tree(-10, -6.2, 0.0, 1.8)
add_tree(-22, -6.8, 0.0, 1.5)
add_tree(12, -6.5, 0.0, 1.2)

# v23: removed misplaced emissive cube (coordinate bug)

print('V21 TREES+LAMP added')

# ---------- v29: OBJECT-LEVEL hero plinth (Material_2 is shared across whole scene) ----------
# v28 debug proved Material_2 is used across full frame. So do NOT edit material globally.
# Target only mesh objects with Material_2 whose world bounds are in front facade plinth band.
def bounds_center(o):
    vs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    return (mn+mx)/2, (mx-mn), mn, mx

def make_stone_plinth_mat(name='HeroPlinthMatV29'):
    m=bpy.data.materials.new(name=name); m.use_nodes=True
    nd=m.node_tree.nodes; lk=m.node_tree.links
    bs=nd.get('Principled BSDF')
    tc=nd.new('ShaderNodeTexCoord'); mp=nd.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value=(1.5,1.5,1.5)
    lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    noise=nd.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=8.0; noise.inputs['Detail'].default_value=10.0
    lk.new(mp.outputs['Vector'], noise.inputs['Vector'])
    ramp=nd.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position=0.35; ramp.color_ramp.elements[0].color=(0.45,0.41,0.36,1)
    ramp.color_ramp.elements[1].position=0.75; ramp.color_ramp.elements[1].color=(0.68,0.62,0.54,1)
    lk.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    bs.inputs['Base Color'].default_value=(0.62,0.56,0.48,1)
    lk.new(ramp.outputs['Color'], bs.inputs['Base Color'])
    bs.inputs['Roughness'].default_value=0.72
    bs.inputs['Specular IOR Level'].default_value=0.18
    bump=nd.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=0.12
    lk.new(noise.outputs['Fac'], bump.inputs['Height']); lk.new(bump.outputs['Normal'], bs.inputs['Normal'])
    return m

hero_plinth_mat = make_stone_plinth_mat()
hero_plinth_count = 0
for o in bpy.data.objects:
    if o.type != 'MESH': continue
    mats = [ms.material.name for ms in o.material_slots if ms.material]
    if 'Material_2' not in mats: continue
    c,s,mn,mx = bounds_center(o)
    # front facade plinth band (audit): y ~ -7.6, z 0.05-1.85, x across facade
    if -15 <= c.x <= 20 and -8.2 <= c.y <= -7.0 and 0.0 <= c.z <= 2.2 and s.z > 1.0 and s.y < 1.0:
        # replace Material_2 slot on this object only
        for si,sl in enumerate(o.material_slots):
            if sl.material and sl.material.name == 'Material_2':
                o.material_slots[si].material = hero_plinth_mat
        hero_plinth_count += 1
        print('V29 HERO PLINTH OBJ', o.name, 'ctr', (round(c.x,2),round(c.y,2),round(c.z,2)))
print('V29 HERO PLINTH OBJECTS:', hero_plinth_count)

# ---------- v29: hero door (front of wall) + confirm marker ----------
def add_door(x=5.0, y=-6.95, z0=0.18):
    w,h,d = 1.10, 2.25, 0.12
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z0 + h/2))
    door = bpy.context.active_object; door.name='HeroDoorV29'
    door.scale=(w, d, h)
    bpy.ops.object.transform_apply(scale=True)
    mat=bpy.data.materials.new(name='HeroDoorMatV29'); mat.use_nodes=True
    nd=mat.node_tree.nodes; lk=mat.node_tree.links
    bsdf=nd.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value=(0.34,0.19,0.10,1)
    bsdf.inputs['Roughness'].default_value=0.45
    bsdf.inputs['Metallic'].default_value=0.0
    bsdf.inputs['Specular IOR Level'].default_value=0.35
    tc=nd.new('ShaderNodeTexCoord'); mp=nd.new('ShaderNodeMapping')
    lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    br=nd.new('ShaderNodeTexBrick')
    br.inputs['Scale'].default_value=3.4
    br.inputs['Mortar Size'].default_value=0.02
    br.inputs['Mortar Smooth'].default_value=0.02
    br.inputs['Brick Width'].default_value=0.62
    br.inputs['Row Height'].default_value=0.40
    br.inputs['Color1'].default_value=(0.38,0.21,0.11,1)
    br.inputs['Color2'].default_value=(0.30,0.17,0.09,1)
    br.inputs['Mortar'].default_value=(0.12,0.07,0.04,1)
    lk.new(mp.outputs['Vector'], br.inputs['Vector'])
    mix=nd.new('ShaderNodeMixRGB'); mix.blend_type='MIX'; mix.inputs[0].default_value=0.70
    mix.inputs[1].default_value=(0.34,0.19,0.10,1)
    lk.new(br.outputs['Color'], mix.inputs[2]); lk.new(mix.outputs['Color'], bsdf.inputs['Base Color'])
    bump=nd.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=0.25
    lk.new(br.outputs['Fac'], bump.inputs['Height']); lk.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    door.data.materials.append(mat)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y-0.04, z0 + h/2 + 0.04))
    frame=bpy.context.active_object; frame.name='HeroDoorFrameV29'
    frame.scale=(w+0.18, d+0.05, h+0.14)
    bpy.ops.object.transform_apply(scale=True)
    fm=bpy.data.materials.new(name='HeroDoorFrameMatV29'); fm.use_nodes=True
    fbs=fm.node_tree.nodes.get('Principled BSDF')
    fbs.inputs['Base Color'].default_value=(0.46,0.40,0.33,1); fbs.inputs['Roughness'].default_value=0.62
    frame.data.materials.append(fm)
    bpy.ops.object.light_add(type='POINT', location=(x, y+0.55, z0 + 1.7))
    L=bpy.context.active_object; L.name='HeroDoorLightV29'
    L.data.energy=260; L.data.color=(1.0,0.68,0.38); L.data.shadow_soft_size=0.25
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, location=(x+0.45, y+0.10, z0 + h - 0.12))
    bulb=bpy.context.active_object; bulb.name='HeroDoorBulbV29'
    bm=bpy.data.materials.new(name='HeroDoorBulbMatV29'); bm.use_nodes=True
    bbs=bm.node_tree.nodes.get('Principled BSDF')
    bbs.inputs['Base Color'].default_value=(1.0,0.85,0.55,1)
    bbs.inputs['Emission Color'].default_value=(1.0,0.72,0.42,1)
    bbs.inputs['Emission Strength'].default_value=22.0
    bulb.data.materials.append(bm)
    print('V29 HERO DOOR ADDED at', x,y,z0)

add_door(x=5.0, y=-6.95, z0=0.18)

# ---------- v30: fix human asset (char1 in GLB is microscopic 0.017m) ----------
# Hide broken tiny char1
for o in list(bpy.data.objects):
    if o.name.lower().startswith(('char1','armature')) or (o.type=='ARMATURE'):
        # keep only if it's the real armature; but char1 is tiny
        if o.name == 'char1' or (o.type=='MESH' and 'char' in o.name.lower()):
            o.hide_render = True
            o.hide_viewport = True
            print('V30 HID char1:', o.name)
# Also hide tiny mesh objects
for o in bpy.data.objects:
    if o.type=='MESH' and o.name.lower().startswith('char'):
        o.hide_render = True; o.hide_viewport = True
        print('V30 HID char mesh:', o.name)

# Import proper human (CC0 vibe boss walk)
boss_path = os.path.join(ROOT, 'assets', 'vibe_boss_walk.glb')
if os.path.exists(boss_path):
    before = set(bpy.data.objects.keys())
    try:
        bpy.ops.import_scene.gltf(filepath=boss_path)
    except Exception as e:
        print('V30 BOSS IMPORT ERROR', e)
    new_objs = [bpy.data.objects[n] for n in bpy.data.objects.keys() if n not in before]
    boss_meshes = [o for o in new_objs if o.type=='MESH']
    boss_arm = [o for o in new_objs if o.type=='ARMATURE']
    print('V30 BOSS imported meshes', len(boss_meshes), 'armatures', len(boss_arm))
    # scale/position: place on sidewalk, natural walking direction
    # sidewalk is y around -5.0 to -4.2 (between building and road), z ground ~0.22
    target_loc = Vector((-2.0, -4.8, 0.22))
    target_height = 1.75
    # compute current bounds
    all_vs = []
    for o in boss_meshes:
        for c in o.bound_box:
            all_vs.append(o.matrix_world @ Vector(c))
    if all_vs:
        minz = min(v.z for v in all_vs); maxz = max(v.z for v in all_vs)
        minx = min(v.x for v in all_vs); maxx = max(v.x for v in all_vs)
        miny = min(v.y for v in all_vs); maxy = max(v.y for v in all_vs)
        hcur = maxz-minz if (maxz-minz)>0.01 else 1.0
        scale = target_height / hcur
        cx = (minx+maxx)/2; cy=(miny+maxy)/2
        for o in (boss_arm + [o for o in new_objs if o.parent is None]):
            o.scale = (o.scale[0]*scale, o.scale[1]*scale, o.scale[2]*scale)
        bpy.context.view_layer.update()
        # recompute after scale
        all_vs2=[]
        for o in boss_meshes:
            for c in o.bound_box:
                all_vs2.append(o.matrix_world @ Vector(c))
        if all_vs2:
            minz2=min(v.z for v in all_vs2); cx2=(min(v.x for v in all_vs2)+max(v.x for v in all_vs2))/2; cy2=(min(v.y for v in all_vs2)+max(v.y for v in all_vs2))/2
            dx = target_loc.x - cx2
            dy = target_loc.y - cy2
            dz = target_loc.z - minz2
            for o in (boss_arm + [o for o in new_objs if o.parent is None]):
                o.location.x += dx
                o.location.y += dy
                o.location.z += dz
            # face along sidewalk (+X direction)
            for o in (boss_arm + [o for o in new_objs if o.parent is None]):
                o.rotation_euler.z += 1.5708
        bpy.context.view_layer.update()
        print('V30 BOSS placed at sidewalk, scale', scale)
    # set a natural pose frame if animated
    if boss_arm:
        arm=boss_arm[0]
        if arm.animation_data and arm.animation_data.action:
            bpy.context.scene.frame_set(30)
            print('V30 BOSS pose frame 30')
else:
    print('V30 BOSS NOT FOUND', boss_path)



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
    for sk in ('Base Color', 'Normal', 'Roughness'):
        for l in list(wbs.inputs[sk].links): wlk.remove(l)
    wtc = wnd.new('ShaderNodeTexCoord')
    wmp = wnd.new('ShaderNodeMapping'); wmp.inputs['Scale'].default_value = (1.2, 1.8, 1.2)
    wlk.new(wtc.outputs['Object'], wmp.inputs['Vector'])
    wt = wnd.new('ShaderNodeTexImage'); wt.image = wd_diff; wlk.new(wmp.outputs['Vector'], wt.inputs['Vector'])
    wbright = wnd.new('ShaderNodeMixRGB'); wbright.blend_type = 'MULTIPLY'; wbright.inputs[0].default_value = 1.0
    wbright.inputs[2].default_value = (0.45, 0.30, 0.18, 1)
    wlk.new(wt.outputs['Color'], wbright.inputs[1])
    wp = wnd.new('ShaderNodeTexBrick')
    wp.inputs['Scale'].default_value = 2.8
    wp.inputs['Mortar Size'].default_value = 0.03
    wp.inputs['Mortar Smooth'].default_value = 0.02
    wp.inputs['Bias'].default_value = 0.0
    wp.inputs['Brick Width'].default_value = 0.45
    wp.inputs['Row Height'].default_value = 0.55
    wp.inputs['Color1'].default_value = (0.55,0.45,0.35,1)
    wp.inputs['Color2'].default_value = (0.50,0.40,0.30,1)
    wp.inputs['Mortar'].default_value = (0.18,0.14,0.10,1)
    wlk.new(wtc.outputs['Object'], wp.inputs['Vector'])
    wpanel = wnd.new('ShaderNodeMixRGB'); wpanel.blend_type='MULTIPLY'; wpanel.inputs[0].default_value=0.85
    wlk.new(wbright.outputs['Color'], wpanel.inputs[1]); wlk.new(wp.outputs['Color'], wpanel.inputs[2])
    wdark = wnd.new('ShaderNodeMixRGB'); wdark.blend_type='MULTIPLY'; wdark.inputs[0].default_value=0.20
    wdark.inputs[2].default_value = (0.28,0.20,0.14,1)
    wlk.new(wpanel.outputs['Color'], wdark.inputs[1])
    wlk.new(wdark.outputs['Color'], wbs.inputs['Base Color'])
    wn = wnd.new('ShaderNodeTexImage'); wn.image = wd_norm; wlk.new(wmp.outputs['Vector'], wn.inputs['Vector'])
    wnm = nd.new('ShaderNodeNormalMap'); wnm.inputs['Strength'].default_value = 0.9
    wlk.new(wn.outputs['Color'], wnm.inputs['Color'])
    wbump = wnd.new('ShaderNodeBump'); wbump.inputs['Strength'].default_value = 0.25
    wlk.new(wp.outputs['Fac'], wbump.inputs['Height']); wlk.new(wnm.outputs['Normal'], wbump.inputs['Normal'])
    wlk.new(wbump.outputs['Normal'], wbs.inputs['Normal'])
    wbs.inputs['Roughness'].default_value = 0.62
    wbs.inputs['Specular IOR Level'].default_value = 0.35
    print('V20 DOOR PANEL FIX:', wm.name)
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
    dark1 = nd.new('ShaderNodeMixRGB'); dark1.blend_type = 'MULTIPLY'; dark1.inputs[0].default_value = 0.08
    lk.new(mix.outputs['Color'], dark1.inputs[1]); lk.new(streak.outputs['Color'], dark1.inputs[2])
    dark2 = nd.new('ShaderNodeMixRGB'); dark2.blend_type = 'MULTIPLY'; dark2.inputs[0].default_value = 0.15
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

bev_count = 0
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name.startswith(('Box', 'Mesh', 'Cylinder')):
        bb = o.dimensions
        if max(bb) > 3.0 and min(bb) > 0.15:
            bv = o.modifiers.new('Bevel', 'BEVEL')
            bv.width = 0.018; bv.segments = 2; bv.limit_method = 'ANGLE'
            bev_count += 1
print('BEVELLED:', bev_count)

# v27 fix: AO grime darkens Material_2 after our plinth lift; re-force readable stone here.
plinth_mat = bpy.data.materials.get('Material_2')
if plinth_mat and plinth_mat.use_nodes:
    ndp = plinth_mat.node_tree.nodes; lkp = plinth_mat.node_tree.links
    bsdfp = get_bsdf(plinth_mat)
    if bsdfp:
        for l in list(bsdfp.inputs['Base Color'].links):
            lkp.remove(l)
        bsdfp.inputs['Base Color'].default_value = (0.60, 0.54, 0.46, 1)
        bsdfp.inputs['Roughness'].default_value = 0.74
        bsdfp.inputs['Specular IOR Level'].default_value = 0.16
        print('V27 PLINTH REFORCED POST-GRIME: Material_2')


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

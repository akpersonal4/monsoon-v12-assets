import bpy, os, math
from mathutils import Vector

ROOT = os.environ.get('MONSOON_ROOT', '/content/monsoon_v12')
GLB = os.environ.get('MONSOON_GLB', os.path.join(ROOT,'monsoon_frame.glb'))
OUT = os.environ.get('MONSOON_OUT', '/content/glb_audit.txt')

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
print('IMPORTED', GLB)

lines=[]
def log(*a):
    s=' '.join(str(x) for x in a)
    print(s); lines.append(s)

# camera
for o in bpy.data.objects:
    if o.type=='CAMERA':
        log('CAMERA', o.name, 'loc', tuple(round(x,3) for x in o.location), 'rot', tuple(round(x,3) for x in o.rotation_euler))

# target materials
targets={'Material_2','Material_4'}
for o in bpy.data.objects:
    if o.type!='MESH': continue
    mats=[s.material.name for s in o.material_slots if s.material]
    if not any(m in targets for m in mats):
        continue
    bb=[o.matrix_world @ Vector(c) for c in o.bound_box]
    minv=(min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb))
    maxv=(max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb))
    ctr=((minv[0]+maxv[0])/2,(minv[1]+maxv[1])/2,(minv[2]+maxv[2])/2)
    size=(maxv[0]-minv[0], maxv[1]-minv[1], maxv[2]-minv[2])
    # flag hero area: right building near camera (x around -10..15, y around -10..0)
    hero = (minv[0] < 15 and maxv[0] > -10 and minv[1] < 0 and maxv[1] > -10)
    log('MATOBJ', 'HERO' if hero else 'far', o.name, 'mats=', mats, 'min=', tuple(round(x,3) for x in minv), 'max=', tuple(round(x,3) for x in maxv), 'ctr=', tuple(round(x,3) for x in ctr), 'size=', tuple(round(x,3) for x in size))

# list objects near front building facade (hero area)
log('--- FRONT FACADE x -15..20 y -9..-3 z 0..4 ---')
for o in bpy.data.objects:
    if o.type!='MESH': continue
    bb=[o.matrix_world @ Vector(c) for c in o.bound_box]
    minv=(min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb))
    maxv=(max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb))
    ctr=((minv[0]+maxv[0])/2,(minv[1]+maxv[1])/2,(minv[2]+maxv[2])/2)
    if -15 < ctr[0] < 20 and -9 < ctr[1] < -3 and -0.2 < ctr[2] < 4.5:
        mats=[s.material.name for s in o.material_slots if s.material]
        sz=(maxv[0]-minv[0], maxv[1]-minv[1], maxv[2]-minv[2])
        log('NEAR', o.name, 'mats=', mats[:5], 'ctr=', tuple(round(x,3) for x in ctr), 'size=', tuple(round(x,3) for x in sz), 'min=', tuple(round(x,3) for x in minv), 'max=', tuple(round(x,3) for x in maxv))

with open(OUT,'w') as f: f.write('\n'.join(lines))
print('AUDIT SAVED', OUT)

"""Restore the shaded openings and painted steel of Old Building on Clare Market."""

from math import radians
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_old_exterior194 import shape_state
from refine_old_exterior201 import registration
from refine_portsmouth_exterior207 import material_fingerprint
from refine_shf_front_glazing317 import optical_material, triangles
from review_old_houghton286 import review_scene

BASE = ROOT / 'result/blender/v320-verified/LSE_campus_detailed_v320.blend'
BASE_SHA = 'bdd18da035854fd630aff0f08b1e963f93b2bf86fa3163ebc1223f6eb425c824'
OUT = ROOT / 'result/blender/old-clare321'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'OLD_EXTERIOR'
GLASS = 'OLD295_CLARE_neutral_ordinary_panes'
WALL = 'OLD295_CLARE_limestone_ashlar'
STEEL = ('OLD270_Clare_lower_six_column_eight_row_casements', 'OLD292_CLARE_retained_blue_joinery',
         'OLD201_CLARE_blue_portal_lining', 'OLD201_CLARE_transom')
SOURCES = (GLASS, WALL, *STEEL)
PREFIX = 'OLD321_Clare_'
PANES, RECESSES, ASHLAR = (PREFIX + role for role in ('window_glazing', 'window_recesses', 'ashlar'))
PAINT = PREFIX + 'cobalt_steel'
FRAMES = dict(zip(STEEL, (PREFIX + role for role in ('casements','window_surrounds','portal_lining','portal_transom')), strict=True))
REPLACEMENTS = {GLASS:PANES, WALL:ASHLAR, **FRAMES}
STONE_VARIANTS = ('OLD313_limestone_ashlar_warm', 'OLD313_limestone_ashlar', 'OLD313_limestone_ashlar_light')
ORIGIN, RIGHT, OUTWARD, _, _ = registration()
RECESS_DEPTH = .33
VIEW = {'position':[5.0408158302,7.8,19.1258106232], 'target':[-6.5178899765,5.8,37.4821815491], 'fov':42}
PHOTO_SOURCES = [
    {'path':'data/collections/old-ssc-2026/clare-market-entrance-survey.jpg',
     'url':'https://www.accessable.co.uk/london-school-of-economics/access-guides/student-services-centre-london',
     'observed':'Survey view of painted blue steel, shadowed stone returns and neutral reflected light.'},
    {'path':'data/collections/public-realm-2026/user-references/reference-04.png',
     'source':'User-provided photograph of the Student Services Centre frontage.',
     'observed':'Blue-grey steel, lighter sill and inner faces, lightly warm stone and restrained pane tint.'},
    {'path':'data/collections/public-realm-2026/user-references/reference-08.png',
     'source':'User-provided oblique photograph of all four ground-floor bays.',
     'observed':'Each opening uses a wider stone reveal and a tinted recess. Existing six-by-eight steel grid matches.'},
]


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()


def world_coordinates(obj, face):
    return tuple(obj.matrix_world @ obj.data.vertices[index].co for index in face.vertices)


def original_panes():
    glass = bpy.data.objects[GLASS]
    fronts, transom = [], []
    for face in glass.data.polygons:
        points = world_coordinates(glass,face)
        d = max((point-ORIGIN).dot(OUTWARD) for point in points)
        if d < -.4:
            transom.append((face,points))
        elif (glass.matrix_world.to_3x3() @ face.normal).normalized().dot(OUTWARD) > .999:
            assert len(points)==4 and abs(d+.2225)<.0001
            fronts.append((face,points))
    assert len(glass.data.polygons)==60 and len(fronts)==9 and len(transom)==6
    return fronts, transom


def create_mesh(name, vertices, faces, materials, slots):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    for material in materials:
        mesh.materials.append(material)
    for face,slot in zip(mesh.polygons,slots,strict=True):
        face.material_index = slot
    mesh.update()
    obj = bpy.data.objects.new(name,mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def windows():
    front, transom = original_panes()
    source = bpy.data.objects[GLASS]
    lower = optical_material(PREFIX+'lower_glass',(.172,.190,.185),.18,.46,.53)
    upper = optical_material(PREFIX+'upper_glass',(.165,.188,.215),.20,.46,.56)
    lining = optical_material(PREFIX+'return_shade',(.200,.205,.188),.87)
    lower_back = optical_material(PREFIX+'lower_recess_shade',(.240,.242,.221),.90)
    upper_back = optical_material(PREFIX+'upper_recess_shade',(.190,.210,.226),.89)
    pane_points,pane_faces,pane_slots = [],[],[]
    well_points,well_faces,well_slots = [],[],[]
    for index,(face,points) in enumerate((*front,*transom)):
        start = len(pane_points)
        pane_points.extend(points)
        pane_faces.append(tuple(range(start,start+4)))
        if index>=len(front):
            pane_slots.append(face.material_index)
            continue
        upper_level = min(p.z for p in points)>6
        pane_slots.append(3 if upper_level else 2)
        start = len(well_points)
        well_points.extend(p-OUTWARD*step for step in (.014,RECESS_DEPTH) for p in points)
        well_faces.append(tuple(range(start+4,start+8)))
        well_slots.append(2 if upper_level else 1)
        for edge in range(4):
            a,b = start+edge,start+(edge+1)%4
            well_faces.append((a,b,b+4,a+4))
            well_slots.append(0)
    panes = create_mesh(PANES,pane_points,pane_faces,(*list(source.data.materials)[:2],lower,upper),pane_slots)
    for source_uv in source.data.uv_layers:
        target_uv = panes.data.uv_layers.new(name=source_uv.name)
        for (source_face,_),face in zip((*front,*transom),panes.data.polygons,strict=True):
            for source_loop,target_loop in zip(source_face.loop_indices,face.loop_indices,strict=True):
                target_uv.data[target_loop].uv = source_uv.data[source_loop].uv
    panes['originalObject'] = GLASS
    panes['webGeometrySource'] = geometry_policy_name(source)
    recesses = create_mesh(RECESSES,well_points,well_faces,(lining,lower_back,upper_back),well_slots)
    return [panes,recesses], [lower,upper,lining,lower_back,upper_back]


def clone_finish(name, new_name, materials):
    source = bpy.data.objects[name]
    clone = source.copy()
    clone.data = source.data.copy()
    clone.name = clone.data.name = new_name
    clone['originalObject'] = name
    clone['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(clone)
    assert len(clone.data.materials)==len(materials)
    for index,material in enumerate(materials):
        clone.data.materials[index] = material
    return clone


def visibility(improved):
    for name in (*SOURCES,*REPLACEMENTS.values(),RECESSES):
        obj = bpy.data.objects[name]
        obj.hide_render = improved if name in SOURCES else not improved
        set_layer_hidden(obj,obj.hide_render)
    bpy.context.view_layer.update()


def ray_tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                [tuple(face.vertices) for face in obj.data.polygons])


def verify_fit():
    update_scene()
    panes,recesses = (bpy.data.objects[name] for name in (PANES,RECESSES))
    assert not panes.hide_render and not recesses.hide_render
    assert all(bpy.data.objects[name].hide_render for name in SOURCES)
    fronts,transom = original_panes()
    assert len(panes.data.polygons)==15 and len(recesses.data.polygons)==45
    glass_tree, shadow_tree = ray_tree(panes), ray_tree(recesses)
    samples = 0
    for index,(source_face,points) in enumerate(fronts):
        p,q,r,s = points
        assert panes.data.polygons[index].normal.dot(OUTWARD)>.999
        for u,v in ((.19,.24),(.48,.37),(.68,.63),(.81,.78)):
            center = (1-v)*((1-u)*p+u*q)+v*((1-u)*s+u*r)
            glass_hit = glass_tree.ray_cast(center+.04*OUTWARD,-OUTWARD,.40)
            recess_hit = shadow_tree.ray_cast(center+.04*OUTWARD,-OUTWARD,.40)
            assert glass_hit[2]==index and abs(glass_hit[3]-.04)<.00010
            assert recess_hit[2]==index*5 and abs(recess_hit[3]-(RECESS_DEPTH+.04))<.00010
            samples += 1
    for (old_face,points),new_face in zip(transom,list(panes.data.polygons)[9:],strict=True):
        assert all((a-b).length<.00002 for a,b in zip(points,world_coordinates(panes,new_face),strict=True))
        assert new_face.material_index==old_face.material_index
    finish_faces = 0
    for old_name, new_name in {WALL:ASHLAR,**FRAMES}.items():
        old,new = (bpy.data.objects[name] for name in (old_name,new_name))
        assert not new.hide_render and shape_state(old)==shape_state(new)
        assert old.matrix_world==new.matrix_world and geometry_policy_name(old)==new['webGeometrySource']
        finish_faces += len(new.data.polygons)
    assert tuple(bpy.data.objects[ASHLAR].data.materials.keys())==STONE_VARIANTS
    assert all(tuple(bpy.data.objects[name].data.materials.keys())==(PAINT,) for name in FRAMES.values())
    assert triangles(panes)+triangles(recesses)==triangles(bpy.data.objects[GLASS])
    assert panes.data.materials[2]['webClosedGlazing'] and panes.data.materials[3]['webClosedGlazing']
    return {'ordinaryGlazingBays':len(fronts),'glazingAndRecessRays':samples,'recessDepthMetres':RECESS_DEPTH,
            'unchangedRecessedPortalFaces':len(transom),'finishOnlyFaces':finish_faces,
            'glazingOpacities':[.53,.56],'netTriangles':0,'addedImageTextures':0}


def gallery_camera(scene):
    for role in ('position','target'):
        x,y,z = VIEW[role]
        if role=='position':
            scene.camera.location = (x,-z,y)
        else:
            target = Vector((x,-z,y))
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = radians(VIEW['fov'])
    scene.camera.rotation_euler = (target-scene.camera.location).to_track_quat('-Z','Y').to_euler()


def build():
    open_base()
    assert not COMPONENT.exists()
    OUT.mkdir(parents=True,exist_ok=True)
    objects,materials = windows()
    paint = optical_material(PAINT,(.020,.058,.167),.34)
    materials.append(paint)
    objects.append(clone_finish(WALL,ASHLAR,[bpy.data.materials[name] for name in STONE_VARIANTS]))
    objects.extend(clone_finish(source,name,[paint]) for source,name in FRAMES.items())
    visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    references = [row['path'] for row in PHOTO_SOURCES] + ['result/blender/stage49/old-clare-audit.json']
    write(OUT/'audit.json',{
        'version':321,'building':'OLD','baselineSha256':BASE_SHA,'destinationCollection':COLLECTION,
        'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'addedObjects':[o.name for o in objects],'archivedObjects':list(SOURCES),'changedObjects':[],
        'addedFingerprints':{o.name:object_fingerprint(o) for o in objects},
        'replacementMaterialBindings':{o.name:list(o.data.materials.keys()) for o in objects},
        'newMaterialGraphs':{m.name:material_fingerprint(m) for m in materials},
        'sourceHashes':{path:sha(ROOT/path) for path in references},'sources':PHOTO_SOURCES,'fit':fit,
        'scope':'Clare Market’s nine main window bays, satin cobalt steel, and fine Portland stone finish.',
        'limitations':['Glass hue, steel paint, and depth are photo-informed estimates.',
                       'Glass cavity shading represents the visible window recess only. The Student Services entrance and sculptural reliefs are retained.'],
        'gallerySuggestions':[],'updatedExistingGallery':['old-clare-market','old-clare-doors'],
    })
    print('OLD321_BUILT',fit,flush=True)


def review():
    open_base()
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT)==audit['componentSha256']
    collection = bpy.data.collections[COLLECTION]
    protected = {obj.name:object_fingerprint(obj) for obj in collection.objects}
    existing_materials = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects)==set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        collection.objects.link(obj)
        for index,name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
    for mat in list(bpy.data.materials):
        if mat.name not in existing_materials and mat.name not in audit['newMaterialGraphs'] and mat.users==0:
            bpy.data.materials.remove(mat)
    visibility(True)
    assert all(object_fingerprint(bpy.data.objects[name])==digest for name,digest in protected.items())
    assert all(object_fingerprint(obj)==audit['addedFingerprints'][obj.name] for obj in loaded.objects)
    assert all(material_fingerprint(bpy.data.materials[name])==digest for name,digest in audit['newMaterialGraphs'].items())
    assert verify_fit()==audit['fit']
    scene = review_scene(collection,{'frame':{'right':list(RIGHT),'outward':list(OUTWARD)}})
    scene.render.engine = 'CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising = 8,True
    scene.render.resolution_x,scene.render.resolution_y = 1000,800
    gallery_camera(scene)
    views = {}
    for state in ('before','after'):
        visibility(state=='after')
        path = OUT/f'{state}-clare-market.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-old-clare-glazing-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':sha(COMPONENT),'fit':audit['fit'],
        'protectedSourceObjects':len(protected),'views':views,
    })


if __name__=='__main__':
    review() if COMPONENT.exists() else build()

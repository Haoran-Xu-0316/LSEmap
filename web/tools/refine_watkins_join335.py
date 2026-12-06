"""Partition duplicate paving faces at the Portugal Street approach to Watkins Plaza."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v334-verified/LSE_campus_detailed_v334.blend'
BASE_SHA = 'b137e0d5c1f032403133a05e9d096d876acfcbecde9baad886e116204141c255'
DATA = ROOT / 'data/collections/watkins-cafe335/sources.json'
OUT = ROOT / 'result/blender/watkins-join335'
PLAN = OUT / 'partition-plan.json'
COMPONENT = OUT / 'component.blend'
COLLECTION = '00_SITE'
PROOF_STATUS = 'passed-watkins-join-reopen'
BOUNDS = (4.35, 13.85, 8.08, 17.40)
REPLACEMENTS = {
    'SITE296_Watkins_diagonal_granite_courses': 'SITE335_Watkins_granite_at_Portugal',
    'SITE299_Portsmouth_paving_at_OCS_inlet': 'SITE335_Portsmouth_setts_at_Watkins',
}
FLOORS = (.04, .05)
MIN_OVERLAP = 8e-8


def planar_faces(obj):
    bounds = BOUNDS
    vertices = [obj.matrix_world @ v.co for v in obj.data.vertices]
    result = []
    for face in obj.data.polygons:
        if face.normal.z < .995:
            continue
        points = [vertices[i] for i in face.vertices]
        for level in FLOORS:
            if max(abs(p.z-level) for p in points) < 1e-6:
                break
        else:
            continue
        if (min(p.x for p in points) > bounds[2] or max(p.x for p in points) < bounds[0]
                or min(p.y for p in points) > bounds[3] or max(p.y for p in points) < bounds[1]):
            continue
        result.append({'sourceFace':face.index, 'level':level, 'sourceCorners':[list(v) for v in points],
                       'material':obj.data.materials[face.material_index].name})
    return result


def capture():
    import bpy
    from integrate_exterior_round194 import object_fingerprint, update_scene
    from integrate_campus284 import sha

    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    return {name: {'fingerprint':object_fingerprint(bpy.data.objects[name]),
                  'faces':planar_faces(bpy.data.objects[name])}
            for name in REPLACEMENTS}


def process_planes(rows, create_plan):
    from shapely import Polygon, STRtree, box, union_all
    from plan_portsmouth285 import triangulate

    boundary = box(*BOUNDS)
    repairs, overlaps, opinions = [], [], []
    for level in FLOORS:
        facets = [row for row in rows if row['level']==level]
        polys = [Polygon([v[:2] for v in row['sourceCorners']]) for row in facets]
        index = STRtree(polys)
        for i, polygon in enumerate(polys):
            if not polygon.is_valid or polygon.area < MIN_OVERLAP or not polygon.intersects(boundary):
                continue
            earlier = [polys[j] for j in index.query(polygon, predicate='intersects') if j < i and polys[j].is_valid]
            if not earlier:
                continue
            owner = union_all(earlier).intersection(boundary)
            repeated = polygon.intersection(owner)
            if repeated.area < MIN_OVERLAP:
                continue
            overlaps.append(repeated)
            if not create_plan:
                continue
            witness = repeated.representative_point()
            if repeated.area > .00035:
                opinions.append([witness.x,witness.y,level])
            repairs.append(facets[i] | {'trianglesXY':triangulate(polygon.difference(owner))})
    return repairs, sum(piece.area for piece in overlaps), opinions


def plan_partition(capture_data):
    assert set(capture_data) == set(REPLACEMENTS)
    batches = {}
    for name,record in capture_data.items():
        repairs, area, witnesses = process_planes(record['faces'],True)
        assert repairs and area > .025 and len(witnesses) > 5, (name,len(repairs),area)
        batches[name] = {'repairs':repairs, 'fingerprint':record['fingerprint'],
                         'measuredOverlapSquareMetres':round(area,8), 'witnesses':witnesses}
    return {'baselineSha256':BASE_SHA,'bounds':list(BOUNDS),'batches':batches}


def apply_partitions(source, replacement, batch):
    """Keep the metric UVs of both triangular and larger planar stone faces."""
    import bmesh
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform

    old_mesh = source.data
    old_mesh.calc_loop_triangles()
    anchors = {}
    for triangle in old_mesh.loop_triangles:
        if triangle.area > 1e-9:
            anchors.setdefault(triangle.polygon_index, triangle.loops[:])
    mesh = bmesh.new()
    mesh.from_mesh(replacement.data)
    mesh.faces.ensure_lookup_table()
    original_faces = list(mesh.faces)
    old_layers = list(old_mesh.uv_layers)
    new_layers = [mesh.loops.layers.uv[layer.name] for layer in old_layers]
    to_world = source.matrix_world
    to_local = to_world.inverted()
    removed = []
    for repair in batch['repairs']:
        index = repair['sourceFace']
        face = old_mesh.polygons[index]
        assert [list(to_world @ old_mesh.vertices[i].co) for i in face.vertices] == repair['sourceCorners']
        assert source.data.materials[face.material_index].name == repair['material']
        removed.append(original_faces[index])
        if not repair['trianglesXY']:
            continue
        corners = anchors[index]
        basis = [to_world @ old_mesh.vertices[old_mesh.loops[i].vertex_index].co for i in corners]
        uv_basis = [[Vector((*layer.data[i].uv,0)) for i in corners] for layer in old_layers]
        for loop in face.loop_indices:
            point = to_world @ old_mesh.vertices[old_mesh.loops[loop].vertex_index].co
            for layer,values in zip(old_layers,uv_basis,strict=True):
                uv = barycentric_transform(point,*basis,*values).xy
                assert (layer.data[loop].uv-uv).length < .000035, (source.name,index)
        z = repair['sourceCorners'][0][2]
        for triangle in repair['trianglesXY']:
            points = [Vector((x,y,z)) for x,y in triangle]
            if (points[1]-points[0]).cross(points[2]-points[0]).z < 0:
                points.reverse()
            addition = mesh.faces.new([mesh.verts.new(to_local @ point) for point in points])
            addition.material_index,addition.smooth = face.material_index,face.use_smooth
            for loop,point in zip(addition.loops,points,strict=True):
                for layer,values in zip(new_layers,uv_basis,strict=True):
                    loop[layer].uv = barycentric_transform(point,*basis,*values).xy
    bmesh.ops.delete(mesh,geom=removed,context='FACES_ONLY')
    mesh.normal_update()
    mesh.to_mesh(replacement.data)
    mesh.free()
    replacement.data.update()


def build():
    import bpy
    from refine_cow_exterior255 import face_records
    from integrate_campus284 import read, sha, write
    from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
    from refine_portsmouth_exterior207 import material_fingerprint

    plan = read(PLAN)
    assert sha(BASE) == plan['baselineSha256'] == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    created, optics = [], {}
    for name, output in REPLACEMENTS.items():
        old = bpy.data.objects[name]
        batch = plan['batches'][name]
        assert object_fingerprint(old) == batch['fingerprint']
        source = face_records(old)
        cut = {piece['sourceFace'] for piece in batch['repairs']}
        retained = Counter(face for i,face in enumerate(source) if i not in cut)
        new = old.copy()
        new.data = old.data.copy()
        new.name = new.data.name = output
        new['originalObject'],new['webGeometrySource'] = name,geometry_policy_name(old)
        bpy.data.collections[COLLECTION].objects.link(new)
        apply_partitions(old,new,batch)
        assert not (retained-Counter(face_records(new))), name
        assert len(new.data.polygons) == len(source)-len(cut)+sum(len(i['trianglesXY']) for i in batch['repairs'])
        old.hide_render = True
        set_layer_hidden(old,True)
        assert object_fingerprint(old) == batch['fingerprint']
        created.append(new)
        optics.update({mat.name:material_fingerprint(mat) for mat in new.data.materials})
    bpy.context.view_layer.update()
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT),set(created),fake_user=True,compress=True)
    reference = read(DATA)['references'][0]
    write(OUT/'audit.json',{
        'version':335,'building':'SITE','destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256':sha(COMPONENT),'addedObjects':list(REPLACEMENTS.values()),
        'archivedObjects':list(REPLACEMENTS),'changedObjects':[],
        'scope':'Remove duplicate coplanar granite and Yorkstone triangles at the plaza approach.',
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in created},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in created},
        'newMaterialGraphs':{},'reusedMaterialGraphs':optics,'sources':[reference],
        'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in (Path(__file__),PLAN,DATA,ROOT/reference['path'])},
        'fit':fit, 'gallerySuggestions':[],
    })
    print('WATKINS335_JOIN_BUILT',fit,flush=True)


def verify_fit():
    import bpy
    from integrate_campus284 import read
    from mathutils import Vector
    from refine_lakatos_frontages334 import surface_tree

    batches = read(PLAN)['batches']
    count = 0
    for old,name in REPLACEMENTS.items():
        obj = bpy.data.objects[name]
        assert bpy.data.objects[old].hide_render and not obj.hide_render
        tree,_ = surface_tree([obj])
        for x,y,z in batches[old]['witnesses']:
            hit,normal,_,_ = tree.ray_cast(Vector((x,y,.11)),(0,0,-1),.12)
            assert hit is not None and hit.z >= z-1e-5 and normal.z >= .7, (name,x,y,z,hit)
            count += 1
    return {'supportedSamples':count,'replacedFaces':sum(len(b['repairs']) for b in batches.values()),
            'duplicateAreaSquareMetres':round(sum(b['measuredOverlapSquareMetres'] for b in batches.values()),6)}


def verify_partition(rows_by_surface):
    report = {}
    for name,rows in rows_by_surface.items():
        _,area,_ = process_planes(rows,False)
        assert area < .000015, (name,area)
        report[name] = round(area,9)
    return report


def review():
    import bpy
    from integrate_campus284 import read, sha, write
    from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene

    report = read(OUT/'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == report['componentSha256']
    assert all(sha(ROOT/path) == digest for path,digest in report['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    with bpy.data.libraries.load(str(COMPONENT)) as (source, staged):
        assert set(source.objects) == set(REPLACEMENTS.values())
        staged.objects = report['addedObjects']
    for obj in staged.objects:
        for index,name in enumerate(report['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == report['addedFingerprints'][obj.name]
    for name in REPLACEMENTS:
        old=bpy.data.objects[name]
        old.hide_render=True
        set_layer_hidden(old,True)
    bpy.context.view_layer.update()
    assert verify_fit()==report['fit']
    rows = {name:planar_faces(bpy.data.objects[name]) for name in REPLACEMENTS.values()}
    write(OUT/'reopened-plane-capture.json', rows)
    views = render_join()
    write(OUT/'fresh-process-verification.json',{
        'status':PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':report['componentSha256'],'fit':report['fit'],'views':views,
        'reopenedPlaneCaptureSha256':sha(OUT/'reopened-plane-capture.json'),
    })


def render_join():
    import bpy
    import math
    from mathutils import Vector
    from refine_lakatos_frontages334 import Facade
    from integrate_campus284 import sha

    facade = Facade(0)
    scene = bpy.data.scenes.new('SITE335_approach_review')
    for obj in bpy.data.scenes['00_CAMPUS_COMPLETE'].objects:
        if obj.type!='MESH' or (obj.hide_render and obj.name not in REPLACEMENTS):
            continue
        points=[facade.local(obj.matrix_world @ Vector(p)) for p in obj.bound_box]
        if all(min(p[i] for p in points)<hi and max(p[i] for p in points)>lo
               for i,lo,hi in ((0,-9,18),(1,-2,8),(2,-.2,11))):
            scene.collection.objects.link(obj)
    scene.world = bpy.data.worlds.new('SITE335_review_daylight')
    scene.world.use_nodes=True
    background=scene.world.node_tree.nodes['Background']
    background.inputs[0].default_value,background.inputs[1].default_value=(.75,.83,.95,1),.73
    sun=bpy.data.objects.new('SITE335_sun',bpy.data.lights.new('SITE335_sun','SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy,sun.data.angle=1.7,.20
    sun.rotation_euler=Vector((.31,-.65,-.77)).to_track_quat('-Z','Y').to_euler()
    camera=bpy.data.objects.new('SITE335_camera',bpy.data.cameras.new('SITE335_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit=camera,'VERTICAL'
    camera.location=facade.point(.35,4.6,2.25)
    centre=facade.point(7.6,1.55,.08)
    camera.rotation_euler=(centre-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.angle_y=math.radians(40)
    bpy.context.window.scene=scene
    scene.render.engine='CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising=12,True
    scene.render.resolution_x,scene.render.resolution_y=1050,750
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    views={}
    for filename,before in (('before-watkins-join.png',True),('watkins-join.png',False)):
        for old,new in REPLACEMENTS.items():
            bpy.data.objects[old].hide_render = not before
            bpy.data.objects[new].hide_render = before
        path=OUT/filename
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))]=sha(path)
    return views

"""Register the photographed Strand entrance to the two Clement's Inn paths."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_park_boundary211 import FenceBatch
from refine_portsmouth_exterior207 import material_fingerprint


BASE = ROOT / 'result/blender/v308-verified/LSE_campus_detailed_v308.blend'
BASE_SHA = '8bd544379c61bf9f8f1f1675527643cb1324eefbbb1f4d8f402a6a6d5602dad9'
OUT = ROOT / 'result/blender/clements-inn-gateway309'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/clements-inn-gateway309/sources.json'
COLLECTION = '03_PUBLIC_REALM'
IRON = 'SITE_V47_iron'
RED = 'OLD_LSE_red'
WHITE = 'OLD_Sign_white'
METAL = 'SITE309_Clements_Inn_gate_and_bollards'
BADGES = 'SITE309_Clements_Inn_two_red_plates'
LETTERS = 'SITE309_Clements_Inn_gate_letters'
OBJECTS = (METAL, BADGES, LETTERS)
SUPPORT = ('STREET227_Asphalt_clipped_beneath_retained_stone', 'SITE217_mapped_footway_body',
           'SITE217_mapped_footway_edge', 'SITE211_Strand_forecourt_stone_courses',
           'SITE211_Strand_forecourt_joint_bed', 'SITE294_footways_outside_northwest_forecourt')
CONTEXT = ('CONTEXT199_wall_stone', 'CONTEXT199_wall_brick_brick')
COPIED_LOGO = 'COL_V100_vector_logo'
LOGO_FRAME = 'COL_V99_garrick_lettering'
VEHICLE_WAY = 'way/23659750'
STRAND_WAY = 'way/1377758645'
PEDESTRIAN_WAY = 'way/1386976365'
VEHICLE_GATE = 'node/25497908'
PEDESTRIAN_GATE = 'node/12839778775'
UP = Vector((0, 0, 1))
GATE_Z = .024
GATE_SETBACK = .14
CLEAR_WIDTH = 1.07
POST_SIDE = .12
PEDESTRIAN_POST = .072
BOLLARD_X = 1.51
BOLLARD_OFFSET = -.36
BOLLARD_RADIUS = .071
VERTICAL_FOV = 40
CAMPUS_SCENE = '00_CAMPUS_COMPLETE'


def evidence():
    references = read(SOURCES)['references']
    hashes = {row['path']: row['sha256'] for row in references if 'path' in row}
    assert all(sha(ROOT / path) == checksum for path, checksum in hashes.items())
    hashes[str(SOURCES.relative_to(ROOT))] = sha(SOURCES)
    return references, hashes


def registration():
    site = read(ROOT / 'result/blender/site_geometry.json')
    roads = {row['id']: row for row in site['roads'] if row['id'] in {VEHICLE_WAY, STRAND_WAY, PEDESTRIAN_WAY}}
    survey = read(ROOT / 'data/collections/streets/derived/street_objects.geojson')
    nodes = {row['id']: row for row in survey['features'] if row['id'] in {VEHICLE_GATE, PEDESTRIAN_GATE}}
    service = roads[VEHICLE_WAY]
    footway = roads[PEDESTRIAN_WAY]
    vehicle_point = service['geometry']['coordinates'][-1]
    assert vehicle_point == roads[STRAND_WAY]['geometry']['coordinates'][0]
    assert footway['geometry']['coordinates'][0] == roads[STRAND_WAY]['geometry']['coordinates'][1]
    assert service['properties']['access'] == 'private' and service['properties']['surface'] == 'asphalt'
    assert footway['properties']['access'] == 'permissive' and footway['properties']['surface'] == 'paved'
    assert nodes[VEHICLE_GATE]['properties']['motor_vehicle'] == 'private'
    assert nodes[PEDESTRIAN_GATE]['properties']['access'] == 'permissive'
    archived = read(ROOT / 'data/collections/streets/derived/roads.geojson')
    ways = {row['id']: row['geometry']['coordinates'] for row in archived['features'] if row['id'] in roads}
    assert ways[VEHICLE_WAY][-1] == nodes[VEHICLE_GATE]['geometry']['coordinates']
    assert ways[PEDESTRIAN_WAY][1] == nodes[PEDESTRIAN_GATE]['geometry']['coordinates']
    vehicle = Vector((*vehicle_point, 0))
    pedestrian = Vector((*footway['geometry']['coordinates'][1], 0))
    across = (vehicle - pedestrian).normalized()
    inward = UP.cross(across)
    assert inward.dot((Vector((*footway['geometry']['coordinates'][2], 0)) - pedestrian).normalized()) > .99
    assert 2.35 < (vehicle - pedestrian).length < 2.39
    return vehicle, pedestrian, across, inward


def point(frame, x, y, z):
    vehicle, _, across, inward = frame
    return vehicle + across * x + inward * (GATE_SETBACK + y) + UP * z


def stations(frame):
    vehicle, pedestrian, _, _ = frame
    centre = -(vehicle - pedestrian).length
    inner = centre + CLEAR_WIDTH / 2
    return centre, (centre - CLEAR_WIDTH / 2 - PEDESTRIAN_POST / 2,
                    inner + POST_SIDE / 2, -inner - POST_SIDE / 2)


def lathe(batch, centre, profile, sectors):
    start = len(batch.vertices)
    for h, radius in profile:
        batch.vertices.extend(centre + Vector((radius * math.cos(angle), radius * math.sin(angle), h))
                              for angle in (math.tau * i / sectors for i in range(sectors)))
    batch.faces.append(tuple(reversed(range(start, start + sectors))))
    for ring in range(len(profile) - 1):
        a = start + ring * sectors
        b = a + sectors
        batch.faces.extend((a+i, a+(i+1)%sectors, b+(i+1)%sectors, b+i) for i in range(sectors))
    batch.faces.append(tuple(range(start + (len(profile)-1)*sectors, start + len(profile)*sectors)))


def spear(batch, centre, axis):
    depth = UP.cross(axis)
    start = len(batch.vertices)
    batch.vertices.extend(centre + axis*x + depth*y for x,y in ((-.015,-.015),(.015,-.015),(.015,.015),(-.015,.015)))
    batch.vertices.append(centre + UP*.107)
    batch.faces.append(tuple(start+i for i in (3,2,1,0)))
    batch.faces.extend((start+i,start+(i+1)%4,start+4) for i in range(4))


def leaf(batch, start, axis, length, pickets):
    for z, depth, height in ((.13, .056, .061), (.268, .051, .037), (2.04, .060, .055), (2.27, .053, .039)):
        batch.box(start + axis * (length / 2) + UP * z, (length, depth, height), axis)
    for station in (.029, length -.029):
        batch.box(start + axis * station + UP * 1.223, (.061, .072, 2.276), axis)
    for index in range(1, pickets+1):
        fraction = index / (pickets+1)
        foot = start + axis * (length * fraction)
        batch.box(foot + UP * 1.231, (.025, .028, 2.238), axis)
        spear(batch,foot + UP*2.344,axis)


def ironwork(frame):
    _, _, across, inward = frame
    _, (west, divider, east) = stations(frame)
    batch = FenceBatch(METAL)
    for x,side in ((west,PEDESTRIAN_POST),(divider,POST_SIDE),(east,POST_SIDE)):
        batch.box(point(frame,x,0,GATE_Z + 1.195), (side, POST_SIDE, 2.40), across)
        batch.box(point(frame,x,0,GATE_Z + .029), (side, .114, .064), across)
        batch.box(point(frame,x,0,GATE_Z + 2.405), (side+.024, .146, .046), across)
        lathe(batch, point(frame,x,0,GATE_Z), ((2.417, side*.44), (2.485, side*.33), (2.552, .004)), 8)
    for left, right in ((divider+.058, -.013), (.013, east-.058)):
        leaf(batch, point(frame,left,0,GATE_Z), across, right-left, 9)
    # The side leaf rests alongside the west edge. Its top and bottom rails
    # stay outside the recorded pedestrian aperture in the daytime view.
    leaf(batch, point(frame,west-.008,.064,GATE_Z), inward, CLEAR_WIDTH, 5)
    for x in (-BOLLARD_X, BOLLARD_X):
        lathe(batch, point(frame,x,BOLLARD_OFFSET,GATE_Z-.003),
              ((0, BOLLARD_RADIUS), (.048, BOLLARD_RADIUS), (.065, .060), (.659, .048),
               (.681, .052), (.707, .047), (.745, .011)), 8)
    return batch.finish(bpy.data.materials[IRON], bpy.data.collections[COLLECTION])


def badge_stations(frame):
    _, (_, divider, east) = stations(frame)
    return divider + .055, east - .055


def badges(frame):
    _, _, across, _ = frame
    batch = FenceBatch(BADGES)
    for x in badge_stations(frame):
        batch.box(point(frame, x, -.074, GATE_Z+2.171), (.206, .028, .206), across)
    return batch.finish(bpy.data.materials[RED], bpy.data.collections[COLLECTION])


def lettering(frame):
    _, _, across, inward = frame
    front, up = -inward, UP
    material = bpy.data.materials[WHITE]
    source = bpy.data.objects[COPIED_LOGO]
    reference = bpy.data.objects[LOGO_FRAME].matrix_world.to_3x3()
    right, outward = reference.col[0].normalized(), reference.col[2].normalized()
    base = [(v.co.dot(right), v.co.dot(outward), v.co.z) for v in source.data.vertices]
    # The two plaques need the original vector silhouettes, with no hidden
    # back or perimeter faces from the extruded sign copied onto the plate.
    forward = max(p[1] for p in base)
    caps = [list(face.vertices) for face in source.data.polygons if all(abs(base[i][1]-forward)<2e-5 for i in face.vertices)]
    assert sum(len(face)-2 for face in caps) == 237
    indices = sorted({index for face in caps for index in face})
    order = {old: new for new,old in enumerate(indices)}
    x0,x1 = min(base[i][0] for i in indices),max(base[i][0] for i in indices)
    z0,z1 = min(base[i][2] for i in indices),max(base[i][2] for i in indices)
    vertices, faces = [], []
    for station in badge_stations(frame):
        offset = len(vertices)
        for i in indices:
            x, _, z = base[i]
            vertices.append(point(frame, station + ((x-x0)/(x1-x0)-.5)*.146, -.0896, GATE_Z+2.09+(z-z0)/(z1-z0)*.162))
        faces.extend(tuple(offset+order[i] for i in face) for face in caps)
    label = bpy.data.curves.new(LETTERS, 'FONT')
    label.body = 'CLEMENTS INN'
    label.align_x = 'CENTER'
    label.resolution_u, label.size = 2, .136
    preview = bpy.data.objects.new(LETTERS, label)
    collection = bpy.data.collections[COLLECTION]
    collection.objects.link(preview)
    preview.rotation_euler = Matrix((across, up, front)).transposed().to_euler()
    preview.location = point(frame,0,-.046,GATE_Z+2.002)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    obj = preview.evaluated_get(graph)
    mesh = obj.to_mesh()
    offset = len(vertices)
    vertices.extend(obj.matrix_world @ v.co for v in mesh.vertices)
    faces.extend(tuple(i+offset for i in face.vertices) for face in mesh.polygons)
    obj.to_mesh_clear()
    bpy.data.objects.remove(preview, do_unlink=True)
    bpy.data.curves.remove(label)
    mesh = bpy.data.meshes.new(LETTERS)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.update()
    obj = bpy.data.objects.new(LETTERS, mesh)
    collection.objects.link(obj)
    obj['wording'] = 'CLEMENTS INN'
    obj['sourceMark'] = COPIED_LOGO
    return obj


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                [face.vertices[:] for face in obj.data.polygons])


def fit_sample(frame, x, y, height):
    return point(frame, x, y, GATE_Z + height)


def supports(frame, scene, graph, gate=None):
    pedestrian, posts = stations(frame)
    feet = [(x+side*offset, y) for x,side in zip(posts,(PEDESTRIAN_POST,POST_SIDE,POST_SIDE))
            for offset in (-.45,.45) for y in (-.055,.055)]
    feet += [(x+u,BOLLARD_OFFSET+v) for x in (-BOLLARD_X,BOLLARD_X) for u,v in ((.045,0),(-.045,0),(0,.045),(0,-.045))]
    path = [(pedestrian + x, y) for x in (-.50, -.25, 0, .25, .50) for y in (-.12, 0, .18, .42)]
    surfaces = [tree(bpy.data.objects[name]) for name in SUPPORT] if gate else None
    for x, y in feet + path:
        p = fit_sample(frame,x,y,.95)
        if surfaces:
            contacts = [hit[0].z for surface in surfaces if (hit := surface.ray_cast(p,-UP,1.1))[0] is not None]
            assert contacts and abs(max(contacts)-GATE_Z)<.00006, (x,y,contacts)
        else:
            hit,q,_,_,obj,_ = scene.ray_cast(graph,p,-UP,distance=1.1)
            assert hit and obj.name in SUPPORT and abs(q.z-GATE_Z)<.00006, (x,y,obj,q)
    return len(feet),len(path)


def verify_fit():
    scene = bpy.data.scenes[CAMPUS_SCENE]
    bpy.context.window.scene = scene
    update_scene()
    frame = registration()
    _, _, across, inward = frame
    pedestrian,(west,divider,east) = stations(frame)
    assert abs((divider - POST_SIDE/2) - (west + PEDESTRIAN_POST/2) - CLEAR_WIDTH) < 1e-9
    objects = [bpy.data.objects[name] for name in OBJECTS]
    assert all(not obj.hide_render and set(obj.users_collection)=={bpy.data.collections[COLLECTION]} for obj in objects)
    assert [bpy.data.objects[name].data.materials[0].name for name in OBJECTS] == [IRON,RED,WHITE]
    feet, path = supports(frame,scene,bpy.context.evaluated_depsgraph_get(),objects[0])
    gates = [tree(obj) for obj in objects]
    context = [tree(bpy.data.objects[name]) for name in CONTEXT]
    assert not any(a.overlap(b) for a in gates for b in context), 'Ironwork collides with surrounding walls'
    letters = objects[2].data
    letters.calc_loop_triangles()
    for triangle in letters.loop_triangles:
        centre = sum((letters.vertices[i].co for i in triangle.vertices),Vector()) / 3
        start = centre - inward*.24
        for surface in gates[:2]:
            _,_,_,distance = surface.ray_cast(start,inward,.24)
            assert distance is None or distance > .2399, ('Obstructed lettering', triangle.index, distance)
    graph = bpy.context.evaluated_depsgraph_get()
    crossers = [pedestrian + x for x in (-.50,-.32,-.16,0,.16,.32,.50)]
    heights = (.12,.50,.93,1.35,1.80,2.10)
    for x in crossers:
        for height in heights:
            start = fit_sample(frame,x,-.12,height)
            assert not scene.ray_cast(graph,start,inward,distance=1.20)[0], (x,height)
    pickets, gaps = 0,0
    for left,right in ((divider+.058,-.013),(.013,east-.058)):
        spacing = (right-left)/10
        for index in range(1,10):
            x=left+spacing*index
            for height in (.73,1.44):
                assert gates[0].ray_cast(fit_sample(frame,x,-.18,height),inward,.35)[0] is not None
                assert gates[0].ray_cast(fit_sample(frame,x-spacing*.5,-.18,height),inward,.35)[0] is None
                pickets += 1
                gaps += 1
    triangles = 0
    for obj in objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert triangles <= 1800, triangles
    return {'pedestrianClearWidthM': CLEAR_WIDTH, 'vehicleHingeSpanM': round(east-divider-POST_SIDE, 5),
            'footprintContactProbes': feet, 'approachSurfaceProbes': path,
            'walkingClearanceProbes':len(crossers)*len(heights), 'gateBarProbes':pickets, 'openGateBarGaps':gaps,
            'letterFaceVisibilityProbes':len(letters.loop_triangles), 'bollards':2, 'triangles':triangles}


def camera_record(frame):
    position = point(frame,-1.25,-7.9,1.87)
    target = point(frame,-.52,.12,1.28)
    return {'blenderPosition': list(position),'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': VERTICAL_FOV, 'aspectRatio': 1.25}


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def build():
    assert not COMPONENT.exists()
    references, hashes = evidence()
    open_base()
    frame = registration()
    scene = bpy.data.scenes[CAMPUS_SCENE]
    _, _ = supports(frame,scene,bpy.context.evaluated_depsgraph_get())
    objects = [ironwork(frame),badges(frame),lettering(frame)]
    for obj in objects:
        obj['destinationCollection'] = COLLECTION
        obj['scope'] = 'Photographed Clement’s Inn gateway at the Strand, in a daytime pedestrian-open configuration'
    fit = verify_fit()
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    write(OUT/'audit.json', {
        'version':309, 'building':'SITE', 'destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':str(COMPONENT.relative_to(ROOT)),
        'componentSha256':sha(COMPONENT),'addedObjects':list(OBJECTS),'archivedObjects':[], 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:[mat.name for mat in obj.data.materials] for obj in objects},
        'newMaterialGraphs':{},'reusedMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name]) for name in (IRON,RED,WHITE)},
        'sourceHashes':hashes,'sources':references,'photographs':[references[0]],'fit':fit,'camera':camera_record(frame),
        'gateSetbackInwardM':GATE_SETBACK,
        'scope':'Clement’s Inn Strand gateway with the photographed black vehicle gates, a separate open pedestrian leaf, two bollards and red plates. Existing road and paving geometry retained.',
        'limitations':['The field guide gives the pedestrian width. Other metalwork dimensions and positions within the mapped gate plane are photo estimates.',
                       'Appearance uses the photographed existing gateway. The 2026 sources reconfirm the connection and do not date the older photograph.'],
    })
    print('CLEMENTS309_GATEWAY_COMPONENT',fit,flush=True)


def render_views(camera):
    campus = bpy.data.scenes[CAMPUS_SCENE]
    scene = bpy.data.scenes.new('SITE309_Clements_Inn_review')
    centre,_,_,_ = registration()
    for obj in campus.objects:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        bounds = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
        if all(min(p[i] for p in bounds) < centre[i]+19 and max(p[i] for p in bounds) > centre[i]-19 for i in (0,1)):
            scene.collection.objects.link(obj)
    bpy.context.window.scene = scene
    data = bpy.data.cameras.new('SITE309_gate_camera')
    lens = bpy.data.objects.new(data.name,data)
    scene.collection.objects.link(lens)
    lens.location = camera['blenderPosition']
    lens.rotation_euler = (Vector(camera['blenderTarget']) - lens.location).to_track_quat('-Z','Y').to_euler()
    lens.data.sensor_fit = 'VERTICAL'
    lens.data.angle_y = math.radians(camera['verticalFovDegrees'])
    scene.camera = lens
    scene.world = bpy.data.worlds.new('SITE309_gate_daylight')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.72,.78,.85,1)
    background.inputs['Strength'].default_value = .68
    sunlight = bpy.data.lights.new('SITE309_gate_sun','SUN')
    sunlight.energy, sunlight.angle = 1.8,.18
    sun = bpy.data.objects.new(sunlight.name,sunlight)
    sun.rotation_euler = Vector((.20,.65,-1)).to_track_quat('-Z','Y').to_euler()
    scene.collection.objects.link(sun)
    scene.render.engine,scene.cycles.device = 'CYCLES','CPU'
    scene.cycles.samples,scene.cycles.use_denoising = 12,True
    scene.render.threads_mode,scene.render.threads = 'FIXED',2
    scene.render.resolution_x, scene.render.resolution_y = 900,720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    for label in ('before','after'):
        for name in OBJECTS:
            bpy.data.objects[name].hide_render = label == 'before'
        path = OUT/f'{label}-gateway.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_base()
    audit = read(OUT/'audit.json')
    _, hashes = evidence()
    assert audit['sourceHashes'] == hashes and sha(COMPONENT) == audit['componentSha256']
    protected = {name:object_fingerprint(bpy.data.objects[name]) for name in (*SUPPORT,*CONTEXT)}
    visibility = {obj.name:obj.hide_render for obj in bpy.data.objects}
    materials = set(bpy.data.materials.keys())
    images = set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (library,loaded):
        assert set(library.objects) == set(OBJECTS)
        loaded.objects = list(OBJECTS)
    for obj in loaded.objects:
        obj.data.materials[0] = bpy.data.materials[audit['replacementMaterialBindings'][obj.name][0]]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    for name in set(bpy.data.materials.keys())-materials:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    assert set(bpy.data.images.keys()) == images and set(bpy.data.materials.keys()) == materials
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name,digest in audit['reusedMaterialGraphs'].items())
    fit = verify_fit()
    assert fit == audit['fit']
    assert {name:object_fingerprint(bpy.data.objects[name]) for name in protected} == protected
    assert {obj.name:obj.hide_render for obj in bpy.data.objects if obj.name not in OBJECTS} == visibility
    views = render_views(audit['camera'])
    assert sha(BASE) == BASE_SHA
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-clements-inn-gateway-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],
        'fit':fit,'views':views,'protectedNeighborFingerprints':len(protected),'protectedVisibilityRecords':len(visibility),
    })
    print('CLEMENTS309_GATEWAY_REOPENED',fit,flush=True)


if __name__ == '__main__':
    build()

"""Close the missing asphalt at the southwest Lincoln's Inn Fields junction."""

from collections import Counter
from itertools import pairwise
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import interpolate_bezier

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
import refine_lincoln_fields_approaches310 as crossings
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v310-verified/LSE_campus_detailed_v310.blend'
BASE_SHA = '0c8ee35da6c9ff6aee4d159d235cd97c6f2680f7dfb09e90f04ce7c182f2a7a6'
OUT = ROOT / 'result/blender/lincoln-road-join311'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/lincoln-road-join311/sources.json'
COLLECTION = '00_SITE'
PATCH = 'SITE311_Lincoln_southwest_asphalt_join'
DATUM = 'SITE216_Expanded_flat_map_datum'
ANCHOR_FACES = 587, 162
TIP_XY = (-66.5663986, 67.2899017)
LIP_XY = ((-67.6903992, 70.375), (-66.9574966, 70.5501022))
SEGMENTS = 10
UP = Vector((0, 0, 1))


def edge_key(a, b):
    return tuple(sorted((tuple(a), tuple(b))))


def boundary(obj):
    vertices = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    edges = Counter()
    for face in obj.data.polygons:
        points = [vertices[index] for index in face.vertices]
        edges.update(edge_key(a, b) for a, b in pairwise(points + points[:1]))
    return vertices, [edge for edge, count in edges.items() if count == 1]


def fit_join():
    road = bpy.data.objects[crossings.ASPHALT]
    verts, edges = boundary(road)
    tip = Vector((*TIP_XY, crossings.ROAD_Z))
    lips = [Vector((*xy, crossings.ROAD_Z)) for xy in LIP_XY]
    source_faces = [road.data.polygons[i] for i in ANCHOR_FACES]
    points = [[verts[i] for i in face.vertices] for face in source_faces]
    tip1, tip2 = [min(face, key=lambda v: (v - tip).length) for face in points]
    assert tip1 == tip2 and (tip1 - tip).length < .00001
    a, b = [min(face, key=lambda v: (v - lip).length) for face, lip in zip(points, lips)]
    assert all((model - reference).length < .00001 for model, reference in zip((a, b), lips))
    assert {edge_key(a, tip1), edge_key(b, tip1)} <= set(edges)
    neighbors = []
    for lip in (a, b):
        neighbor, = [Vector(edge[edge.index(tuple(lip)) ^ 1]) for edge in edges
                     if tuple(lip) in edge and tuple(tip1) not in edge]
        neighbors.append(neighbor)
    grade = a.z
    assert all(abs(p.z - grade) < .000001 for p in [b, tip1, *neighbors])
    material_index, = {face.material_index for face in source_faces}
    uv_name = road.data.uv_layers.active.name
    for face in source_faces:
        for index in face.loop_indices:
            vertex = verts[road.data.loops[index].vertex_index]
            assert (road.data.uv_layers.active.data[index].uv - vertex.xy).length < .00001
    tangent_a, tangent_b = (a - neighbors[0]).normalized(), (neighbors[1] - b).normalized()
    span = (b - a).length
    fitted = interpolate_bezier(a, a + tangent_a * span / 3, b - tangent_b * span / 3, b, SEGMENTS + 1)
    fitted[0], fitted[-1] = a, b
    tangent_error = max(tangent_a.angle(fitted[1] - a), tangent_b.angle(b - fitted[-2]))
    assert math.degrees(tangent_error) < 1.6
    return tip1, list(fitted), road.data.materials[material_index], uv_name, math.degrees(tangent_error)


def build_mesh(tip, curve, material, uv_name):
    vertices = [tip, *curve]
    faces = [(0, i + 1, i) for i in range(1, len(curve))]
    mesh = bpy.data.meshes.new(PATCH)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.update()
    assert all(face.normal.z > .999 for face in mesh.polygons)
    uvs = mesh.uv_layers.new(name=uv_name)
    for loop in mesh.loops:
        uvs.data[loop.index].uv = mesh.vertices[loop.vertex_index].co.xy
    obj = bpy.data.objects.new(PATCH, mesh)
    obj['destinationCollection'] = COLLECTION
    obj['scope'] = 'Continuous asphalt join along the two retained road edges and original road grade'
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def samples(tip, curve):
    for a, b in pairwise(curve):
        for inward, along in ((.24, .19), (.49, .47), (.70, .69), (.91, .80)):
            yield tip.lerp(a.lerp(b, along), inward)


def ray(scene, graph, point):
    top = Vector((point.x, point.y, .20))
    hit, position, normal, _, obj, _ = scene.ray_cast(graph, top, -UP, distance=.30)
    assert hit and normal.z > .99, tuple(point)
    return obj.name, position.z


def patch_profile(installed):
    scene = crossings.activate()
    graph = bpy.context.evaluated_depsgraph_get()
    tip, curve, material, uv_name, tangent_error = fit_join()
    if installed:
        obj = bpy.data.objects[PATCH]
        assert obj.data.materials[0] == material and obj.data.uv_layers.active.name == uv_name
        assert len(obj.data.polygons) == SEGMENTS
        for loop in obj.data.loops:
            xy = obj.data.vertices[loop.vertex_index].co.xy
            assert obj.data.uv_layers.active.data[loop.index].uv == xy
    hits = list(samples(tip, curve))
    for point in hits:
        name, z = ray(scene, graph, point)
        assert name == (PATCH if installed else DATUM), (name, list(point))
        assert abs(z - (crossings.ROAD_Z if installed else -.05)) < .00002
    seams = 0
    for lip in (curve[0], curve[-1]):
        tangent = (lip - tip).normalized()
        left = UP.cross(tangent)
        for station in range(1, 9):
            anchor = tip.lerp(lip, station / 9)
            points = [anchor + left * offset for offset in (-.003, .003)]
            observed = {ray(scene, graph, point)[0] for point in points}
            assert observed == {crossings.ASPHALT, PATCH if installed else DATUM}, (station, observed)
            seams += 2
    if installed:
        for a, b in pairwise(curve):
            centre = a.lerp(b, .5)
            point = centre + UP.cross((b - a).normalized()) * .02
            assert ray(scene, graph, point)[0] == DATUM
    area = sum((a - tip).cross(b - tip).length / 2 for a, b in pairwise(curve))
    assert 1 < area < 1.4
    return {'surfaceProbes': len(hits), 'seamProbes': seams, 'roadGradeM': round(tip.z, 5),
            'asphaltAreaM2': round(area, 5), 'returnLengthM': round(sum((b - a).length for a, b in pairwise(curve)), 5),
            'maximumBoundaryTangentErrorDegrees': round(tangent_error, 5), 'triangles': SEGMENTS}


def verify_fit():
    join = patch_profile(True)
    frames, road = crossings.plan_crossings(), crossings.RoadSurface()
    landings, markings = crossings.topology(frames, road)
    checks = crossings.check_fit(frames, landings, markings, True)
    previous = read(ROOT / 'result/blender/lincolns-inn-fields310/audit.json')['fit']
    assert checks == previous
    return join | {'crossingClearanceProbes': checks['clearApproachRays'],
                   'crossingSupportProbes': checks['existingPathConnections'] + checks['paintSupportRays']}


def previous_camera():
    gallery = read(ROOT / 'result/blender/lincolns-inn-fields310/audit.json')
    return gallery['camera']


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    sources = read(SOURCES)['references']
    hashes = {item['path']: item['sha256'] for item in sources if 'path' in item}
    hashes[str(SOURCES.relative_to(ROOT))] = sha(SOURCES)
    assert all(sha(ROOT / name) == digest for name, digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    before = patch_profile(False)
    tip, curve, material, uv_name, _ = fit_join()
    repair = build_mesh(tip, curve, material, uv_name)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {repair}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 311, 'building': 'SITE', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT), 'fit': fit,
        'scope': read(SOURCES)['scope'], 'limitations': read(SOURCES)['limitations'], 'sources': sources,
        'sourceHashes': hashes, 'preExistingSurfaceFit': before, 'camera': previous_camera(),
        'addedObjects': [PATCH], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {PATCH: object_fingerprint(repair)}, 'newMaterialGraphs': {},
        'replacementMaterialBindings': {PATCH: [material.name]},
        'reusedMaterialGraphs': {material.name: material_fingerprint(material)},
    })
    print('LINCOLN311_JOIN_SAVED', fit, flush=True)


def render_views(camera, repair):
    campus = bpy.data.scenes['00_CAMPUS_COMPLETE']
    scene = bpy.data.scenes.new('SITE311_join_review')
    target = Vector(camera['blenderTarget'])
    for obj in campus.objects:
        if obj.type == 'MESH' and not obj.hide_render:
            bounds = [obj.matrix_world @ Vector(point) for point in obj.bound_box]
            if all(min(p[i] for p in bounds) < target[i] + 25 and max(p[i] for p in bounds) > target[i] - 25 for i in (0, 1)):
                scene.collection.objects.link(obj)
    view = bpy.data.objects.new('SITE311_review_camera', bpy.data.cameras.new('SITE311_review_camera'))
    scene.collection.objects.link(view)
    view.location = camera['blenderPosition']
    view.rotation_euler = (target - view.location).to_track_quat('-Z', 'Y').to_euler()
    view.data.sensor_fit = 'VERTICAL'
    view.data.angle_y = math.radians(camera['verticalFovDegrees'])
    scene.camera = view
    scene.world = bpy.data.worlds.new('SITE311_review_world')
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes['Background']
    sky.inputs['Color'].default_value, sky.inputs['Strength'].default_value = (.71, .78, .85, 1), .65
    sun_data = bpy.data.lights.new('SITE311_review_sun', 'SUN')
    sun_data.energy, sun_data.angle = 1.85, .16
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    sun.rotation_euler = Vector((.26, .48, -1)).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(sun)
    bpy.context.window.scene = scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1100, 880, 100
    images = {}
    for label, hidden in (('before', True), ('after', False)):
        repair.hide_render = hidden
        path = OUT / f'{label}-join.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        images[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(images.values())) == 2
    return images


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert patch_profile(False) == audit['preExistingSurfaceFit']
    with bpy.data.libraries.load(str(COMPONENT)) as (source, loaded):
        assert source.objects == [PATCH]
        loaded.objects = [PATCH]
    repair, = loaded.objects
    material_name, = audit['replacementMaterialBindings'][PATCH]
    repair.data.materials[0] = bpy.data.materials[material_name]
    bpy.data.collections[COLLECTION].objects.link(repair)
    assert object_fingerprint(repair) == audit['addedFingerprints'][PATCH]
    assert verify_fit() == audit['fit']
    views = render_views(audit['camera'], repair)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-lincoln-road-join-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': audit['fit'], 'views': views, 'camera': audit['camera'],
    })
    print('LINCOLN311_JOIN_REOPENED', flush=True)


if __name__ == '__main__':
    build()

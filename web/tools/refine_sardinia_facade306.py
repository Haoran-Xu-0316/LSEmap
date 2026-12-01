"""Give the four Sardinia House jack arches their photographed clay finish."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v305-verified/LSE_campus_detailed_v305.blend'
BASE_SHA = 'f6525ef1447a8be19e0b8459d14b7dda5880f796009ceb62d3f554982913a32e'
OUT = ROOT / 'result/blender/sardinia-exterior306'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'SAR_EXTERIOR'
ORIGINAL = 'SAR298_retained_brick_frontage'
REPLACEMENT = 'SAR306_retained_frontage_with_jack_arch_finish'
BRICK = 'SAR_V119_brick'
CLAY = 'SAR306_rubbed_red_clay_jack_arches'
FINISH = (.228, .082, .053, 1)
REGISTRATION = 'result/blender/stage119/sardinia-frontage-audit.json'
REFERENCES = 'data/collections/sardinia-exterior306/sources.json'


def focus_campus():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return focus_campus()


def source_hashes():
    references = read(ROOT / REFERENCES)
    hashes = {item['path']: item['sha256'] for item in references['registeredPhotographs']}
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    return hashes | {REGISTRATION: sha(ROOT / REGISTRATION), REFERENCES: sha(ROOT / REFERENCES)}


def registration():
    record = read(ROOT / REGISTRATION)
    frame = tuple(Vector(record[name]) for name in ('origin', 'axis', 'normal'))
    openings = [item for item in record['openings'] if item['kind'] == 'ground-arch']
    assert [item['bay'] for item in openings] == [0, 1, 3, 4]
    return frame, openings


def jack_arch_wedges(obj, frame, openings):
    origin, axis, normal = frame
    by_bay = {opening['bay']: [] for opening in openings}
    for part in components(obj):
        if len(part) != 8:
            continue
        points = [obj.matrix_world @ obj.data.vertices[index].co - origin for index in part]
        depths = [point.dot(normal) for point in points]
        heights = [point.z for point in points]
        if not all(abs(value - expected) < 2e-5 for value, expected in zip(
            (min(depths), max(depths), min(heights), max(heights)), (-.015, .055, 3.25, 4.46)
        )):
            continue
        position = sum(point.dot(axis) for point in points) / 8
        opening = next(item for item in openings if abs(position - item['x']) < item['width'] / 2)
        by_bay[opening['bay']].append(part)
    assert all(len(parts) == 9 for parts in by_bay.values()), {bay: len(parts) for bay, parts in by_bay.items()}
    return by_bay


def wedge_faces(mesh, wedges):
    indices = {index for bay in wedges.values() for part in bay for index in part}
    selected = {face.index for face in mesh.polygons if set(face.vertices) <= indices}
    assert len(selected) == 216
    return selected


def same_geometry(before, after):
    assert len(before.vertices) == len(after.vertices)
    assert len(before.polygons) == len(after.polygons)
    assert all(a.co == b.co for a, b in zip(before.vertices, after.vertices))
    assert all(tuple(a.vertices) == tuple(b.vertices) for a, b in zip(before.polygons, after.polygons))
    assert list(before.uv_layers.keys()) == list(after.uv_layers.keys())
    for layer in before.uv_layers:
        copied = after.uv_layers[layer.name]
        assert all(a.uv == b.uv for a, b in zip(layer.data, copied.data))


def verify_fit():
    scene = focus_campus()
    old, new = (bpy.data.objects[name] for name in (ORIGINAL, REPLACEMENT))
    assert old.hide_render and not new.hide_render and old.matrix_world == new.matrix_world
    assert list(old.data.materials.keys()) == [BRICK] and list(new.data.materials.keys()) == [BRICK, CLAY]
    same_geometry(old.data, new.data)
    frame, openings = registration()
    wedges = jack_arch_wedges(new, frame, openings)
    expected = wedge_faces(old.data, wedges)
    assert {face.index for face in new.data.polygons if face.material_index == 1} == expected
    origin, axis, normal = frame
    graph = bpy.context.evaluated_depsgraph_get()
    for part in (part for bay in wedges.values() for part in bay):
        centre = sum((new.matrix_world @ new.data.vertices[i].co for i in part), Vector()) / 8
        hit, point, _, face, obj, _ = scene.ray_cast(graph, centre + normal * .30, -normal, distance=.40)
        assert hit and obj.name == REPLACEMENT and new.data.polygons[face].material_index == 1
        assert abs((point - origin).dot(normal) - .055) < 2e-5
    for opening in openings:
        # Probe a glazed corner light above the curved centre sash and below
        # the retained fixed head. The centre arc itself is solid ironwork.
        start = origin + axis * (opening['x'] + .32) + normal * .30 + Vector((0, 0, 3.12))
        hit, _, _, _, obj, _ = scene.ray_cast(graph, start, -normal, distance=.50)
        assert hit and obj.name == 'SAR298_retained_front_glass', (opening['bay'], obj.name if hit else None)
    return {'registeredArches': len(openings), 'existingClayBlocks': sum(map(len, wedges.values())),
            'reassignedFaces': len(expected), 'preservedOpeningRays': len(openings), 'addedTriangles': 0}


def archive():
    original = bpy.data.objects[ORIGINAL]
    original.hide_render = True
    set_layer_hidden(original, True)


def build():
    assert not COMPONENT.exists()
    evidence = source_hashes()
    open_source()
    original = bpy.data.objects[ORIGINAL]
    assert not original.hide_render and original.parent is None and not original.modifiers
    frame, openings = registration()
    faces = wedge_faces(original.data, jack_arch_wedges(original, frame, openings))
    clay = bpy.data.materials.new(CLAY)
    clay.use_nodes = True
    clay.diffuse_color = FINISH
    shader = clay.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = FINISH
    shader.inputs['Roughness'].default_value = .81
    replacement = original.copy()
    replacement.data = original.data.copy()
    replacement.name = replacement.data.name = REPLACEMENT
    replacement['originalObject'] = ORIGINAL
    replacement['webGeometrySource'] = geometry_policy_name(original)
    replacement.data.materials.append(clay)
    for index in faces:
        replacement.data.polygons[index].material_index = 1
    bpy.data.collections[COLLECTION].objects.link(replacement)
    archive()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {replacement}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 306, 'building': 'SAR', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'sourceHashes': evidence,
        'addedObjects': [REPLACEMENT], 'archivedObjects': [ORIGINAL], 'changedObjects': [],
        'addedFingerprints': {REPLACEMENT: object_fingerprint(replacement)},
        'replacementMaterialBindings': {REPLACEMENT: [BRICK, CLAY]},
        'newMaterialGraphs': {CLAY: material_fingerprint(clay)},
        'reusedMaterialGraphs': {BRICK: material_fingerprint(bpy.data.materials[BRICK])},
        'fit': fit,
        'scope': 'The four five-bay frontage jack arches retain every vertex and UV. Their existing tapered clay blocks receive a uniform muted red finish so brick courses no longer run across them. The finish is a photographic estimate.',
    })
    print('SAR306_COMPONENT_SAVED', fit, flush=True)


def render_pair():
    scene = bpy.data.scenes.new('SAR306_jack_arch_review')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    (origin, axis, outward), openings = registration()
    target = origin + axis * ((openings[2]['x'] + openings[3]['x']) / 2) + Vector((0, 0, 3.41))
    camera_data = bpy.data.cameras.new('SAR306_review_camera')
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = target + outward * 11.6 + axis * 1.6 + Vector((0, 0, -.76))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera_data.lens, scene.camera = 53, camera
    scene.world = bpy.data.worlds.new('SAR306_review_daylight')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.78, .82, .87, 1)
    background.inputs['Strength'].default_value = .65
    lamp = bpy.data.lights.new('SAR306_review_sun', 'SUN')
    lamp.energy, lamp.angle = 2.05, .12
    sun = bpy.data.objects.new(lamp.name, lamp)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (-outward + .72 * axis + Vector((0, 0, -.66))).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'CYCLES'
    scene.cycles.device, scene.cycles.samples = 'CPU', 10
    scene.cycles.use_denoising = True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 3
    scene.render.resolution_x, scene.render.resolution_y = 860, 540
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    for label in ('before', 'after'):
        bpy.data.objects[ORIGINAL].hide_render = label == 'after'
        bpy.data.objects[REPLACEMENT].hide_render = label == 'before'
        path = OUT / f'{label}-jack-arches.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    audit = read(OUT / 'audit.json')
    assert audit['sourceHashes'] == source_hashes()
    assert audit['componentSha256'] == sha(COMPONENT)
    open_source()
    original_fingerprint = object_fingerprint(bpy.data.objects[ORIGINAL])
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert source.objects == [REPLACEMENT]
        target.objects = [REPLACEMENT]
    replacement = target.objects[0]
    appended_brick = replacement.data.materials[0]
    replacement.data.materials[0] = bpy.data.materials[BRICK]
    appended_brick.use_fake_user = False
    assert appended_brick.name != BRICK and not appended_brick.users
    bpy.data.materials.remove(appended_brick)
    bpy.data.collections[COLLECTION].objects.link(replacement)
    archive()
    fit = verify_fit()
    assert fit == audit['fit']
    assert object_fingerprint(replacement) == audit['addedFingerprints'][REPLACEMENT]
    assert object_fingerprint(bpy.data.objects[ORIGINAL]) == original_fingerprint
    assert material_fingerprint(bpy.data.materials[CLAY]) == audit['newMaterialGraphs'][CLAY]
    views = render_pair()
    assert sha(BASE) == BASE_SHA
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-sardinia-facade-jack-arches', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': fit, 'views': views,
    })
    print('SAR306_COMPONENT_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

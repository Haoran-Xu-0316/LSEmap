"""Adjust OCS glazing and restore the documented heritage display behind it."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint
from refine_ocs_exterior208 import surface_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v305-verified/LSE_campus_detailed_v305.blend'
BASE_SHA = 'f6525ef1447a8be19e0b8459d14b7dda5880f796009ceb62d3f554982913a32e'
SOURCE = ROOT / 'data/collections/ocs-exterior306/sources.json'
OUT = ROOT / 'result/blender/ocs-exterior306'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'OCS_EXTERIOR'
GLASS_PREFIX = 'OCS_NEXT_EXTERIOR168_'
SUFFIXES = ('upper_sash_glass', 'shop_display_glass', 'glazed_door_pane')
PANES = {GLASS_PREFIX + suffix: 'OCS306_' + suffix for suffix in SUFFIXES}
DISPLAY = 'OCS306_heritage_display_boards'
RECESS = 'OCS_D3_shop_window_dark_recess'
GLASS_TINT = (.056, .063, .060, 1)
DISPLAY_COLOR = (.025, .119, .106, 1)
FRONT_DEPTH = .093
BACK_DEPTH = .106
UP = Vector((0, 0, 1))


def activate():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def glass_plane(obj, face):
    lower_left, lower_right, upper_right, upper_left = [obj.matrix_world @ obj.data.vertices[i].co
                                                        for i in face.vertices]
    edge = lower_right - lower_left
    outward = edge.normalized().cross(UP)
    assert abs(edge.z) < 1e-5 and (upper_right - lower_right).normalized().dot(UP) > .9999
    assert 0 < (upper_left - lower_left).z and (obj.matrix_world.to_3x3() @ face.normal).dot(outward) > .9999
    return lower_left, edge.normalized(), outward, edge.length, (upper_left - lower_left).z


def panels():
    obj = bpy.data.objects[GLASS_PREFIX + 'shop_display_glass']
    # Photo registration is to two existing bays. The clear bay by the right
    # door and the short return remain untouched by the heritage display.
    for index, columns in ((1, 3), (2, 1)):
        origin, across, outward, width, height = glass_plane(obj, obj.data.polygons[index])
        assert outward.dot(Vector((-.2744, -.9616, 0))) > .9999
        for column in range(columns):
            for row in range(2):
                x = column * width / columns + .014
                z = row * height / 2 + .014
                yield origin + across*x + UP*z, across, outward, width/columns - .028, height/2 - .028


def display_boards():
    vertices, faces = [], []
    for origin, across, outward, width, height in panels():
        start = len(vertices)
        corners = (origin, origin + across*width, origin + across*width + UP*height, origin + UP*height)
        vertices.extend(point - outward*depth for depth in (FRONT_DEPTH, BACK_DEPTH) for point in corners)
        faces.extend(tuple(start+i for i in face) for face in (
            (0, 1, 2, 3), (7, 6, 5, 4), (4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3),
        ))
    mesh = bpy.data.meshes.new(DISPLAY)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    finish = bpy.data.materials.new('OCS306_heritage_display_matte_teal')
    finish.use_nodes = True
    finish.diffuse_color = DISPLAY_COLOR
    shader = finish.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = DISPLAY_COLOR
    shader.inputs['Roughness'].default_value = .84
    mesh.materials.append(finish)
    return bpy.data.objects.new(DISPLAY, mesh)


def verify_fit():
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    pane_count = 0
    for old, name in PANES.items():
        original, current = bpy.data.objects[old], bpy.data.objects[name]
        assert original.hide_render and not current.hide_render and current.name in bpy.data.collections[COLLECTION].objects
        assert surface_fingerprint(original) == surface_fingerprint(current), name
        original_material, material = original.data.materials[0], current.data.materials[0]
        optical = ('Transmission Weight', 'Roughness', 'Metallic', 'IOR')
        old_shader, shader = [m.node_tree.nodes['Principled BSDF'] for m in (original_material, material)]
        assert all(shader.inputs[prop].default_value == old_shader.inputs[prop].default_value for prop in optical)
        assert material['webOpacity'] == original_material['webOpacity'] and not material.get('webClosedGlazing')
        assert all(abs(a - b) < 1e-6 for a, b in zip(shader.inputs['Base Color'].default_value, GLASS_TINT))
        for face in current.data.polygons:
            origin, across, outward, width, height = glass_plane(current, face)
            point = origin + across * width * .19 + UP * height * .22
            hit, _, _, _, obj, _ = scene.ray_cast(graph, point + outward * .23, -outward, distance=.26)
            assert hit and obj.name == name, (name, face.index, obj.name if hit else None)
            pane_count += 1
    assert pane_count == 8

    board = bpy.data.objects[DISPLAY]
    assert board.name in bpy.data.collections[COLLECTION].objects
    mesh = bmesh.new()
    try:
        mesh.from_mesh(board.data)
        assert len(mesh.faces) == 48 and all(edge.is_manifold and edge.is_contiguous for edge in mesh.edges)
        assert mesh.calc_volume(signed=True) > 0
    finally:
        mesh.free()
    support_gaps = []
    for origin, across, outward, width, height in panels():
        for horizontal, vertical in ((.31, .34), (.68, .67)):
            point = origin + across*width*horizontal + UP*height*vertical
            hit, face, _, _, obj, _ = scene.ray_cast(graph, point - outward*.035, -outward, distance=.07)
            assert hit and obj.name == DISPLAY and abs((point - face).dot(outward) - FRONT_DEPTH) < 1e-4
            rear = point - outward * BACK_DEPTH
            hit, support, _, _, obj, _ = scene.ray_cast(graph, rear - outward*.00035, -outward, distance=.003)
            assert hit and obj.name == RECESS
            support_gaps.append(float((rear - support).dot(outward)))
    board.data.calc_loop_triangles()
    return {'glazingSheetsPreserved': pane_count, 'glazingBatches': len(PANES),
            'glassGeometryAndOpticsPreserved': True, 'displayCards': 8,
            'displayFitRays': len(support_gaps), 'trianglesAdded': len(board.data.loop_triangles),
            'displayRecessGapM': [round(min(support_gaps), 5), round(max(support_gaps), 5)]}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    scope = bpy.data.collections[COLLECTION]
    glass = bpy.data.objects[next(iter(PANES))].data.materials[0].copy()
    glass.name = 'OCS306_neutral_street_glass'
    glass.diffuse_color = GLASS_TINT
    glass.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = GLASS_TINT
    glass['opticsBasis'] = 'Photo-guided neutral tint on the original translucent single plane. Opacity and polished finish retained.'
    objects = []
    for old, name in PANES.items():
        original = bpy.data.objects[old]
        assert not original.hide_render and len(original.data.materials) == 1
        replacement = original.copy()
        replacement.data = original.data.copy()
        replacement.name = replacement.data.name = name
        replacement.data.materials[0] = glass
        replacement['originalObject'] = old
        replacement['webGeometrySource'] = geometry_policy_name(original)
        scope.objects.link(replacement)
        original.hide_render = True
        original.hide_set(True)
        objects.append(replacement)
    display = display_boards()
    scope.objects.link(display)
    objects.append(display)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    sources = [SOURCE] + [SOURCE.parent / ref['file'] for ref in read(SOURCE)['references'] if 'file' in ref]
    write(OUT / 'audit.json', {
        'version': 306, 'building': 'OCS', 'baselineSha256': BASE_SHA, 'destinationCollection': COLLECTION,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in sources}, 'fit': fit,
        'addedObjects': [obj.name for obj in objects], 'changedObjects': [], 'archivedObjects': list(PANES),
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {m.name: material_fingerprint(m) for m in (glass, display.data.materials[0])},
        'scope': 'Dark neutral glazing and two photo-registered bays of teal display boards. Board faces model the backing only. No typography, source images or fictional room geometry are included.'
    })
    print('OCS306_COMPONENT_SAVED', fit, flush=True)


def render_front(label):
    scene = bpy.data.scenes.new('OCS306_REVIEW_' + label)
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new('OCS306_REVIEW_WORLD')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs[0].default_value = (.68, .74, .80, 1)
    background.inputs[1].default_value = .5
    sun = bpy.data.objects.new('OCS306_REVIEW_SUN', bpy.data.lights.new('OCS306_REVIEW_SUN', 'SUN'))
    sun.data.energy, sun.data.angle = 2.3, .15
    sun.rotation_euler = (.64, -.5, -.08)
    camera = bpy.data.objects.new('OCS306_REVIEW_CAMERA', bpy.data.cameras.new('OCS306_REVIEW_CAMERA'))
    for obj in (camera, sun):
        scene.collection.objects.link(obj)
    camera.location = (-48.8, 27.1, 2.25)
    target = Vector((-43.2, 40.75, 2.75))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = 49
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 910
    scene.render.resolution_y = 670
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'
    scene.render.image_settings.file_format = 'PNG'
    path = OUT / ('registered-front-' + label + '.png')
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    activate()
    bpy.data.scenes.remove(scene)
    for obj in (camera, sun):
        bpy.data.objects.remove(obj, do_unlink=True)
    return path


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    scope = bpy.data.collections[COLLECTION]
    reference = {o.name: (object_fingerprint(o), o.hide_render) for o in scope.objects}
    before = render_front('before')
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = source.objects
    for obj in target.objects:
        scope.objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
        if 'originalObject' in obj:
            original = bpy.data.objects[obj['originalObject']]
            original.hide_render = True
            original.hide_set(True)
    fit = verify_fit()
    assert fit == audit['fit']
    for name, (fingerprint, hidden) in reference.items():
        obj = bpy.data.objects[name]
        assert object_fingerprint(obj) == fingerprint and obj.hide_render == (hidden or name in PANES)
    after = render_front('after')
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-ocs-exterior306-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': fit,
        'existingExteriorObjectsProtected': len(reference),
        'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)},
    })
    print('OCS306_COMPONENT_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

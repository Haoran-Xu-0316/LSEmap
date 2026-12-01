"""Register the photographed raised names on Old Building's main entrance piers."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v305-verified/LSE_campus_detailed_v305.blend'
BASE_SHA = 'f6525ef1447a8be19e0b8459d14b7dda5880f796009ceb62d3f554982913a32e'
EVIDENCE = ROOT / 'data/collections/old-houghton-signs306/sources.json'
OUT = ROOT / 'result/blender/old-houghton-signs306'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'OLD_EXTERIOR'
RED_BOARDS = 'OLD_V112_entry_V97_LSE_entrance_signs'
TANGENT = Vector((.455415, .890279, 0)).normalized()
OUTWARD = Vector((.890279, -.455415, 0)).normalized()
UP = Vector((0, 0, 1))
SIDES = {'left': -1, 'right': 1}
PHOTO_NAME_WIDTH = 2.05
NAME_HEIGHT = .335
# The model has narrower uninterrupted stone strips between its piers and sash
# openings. Keep the outward offset, and limit the footprint to those strips.
SUPPORTED_NAME_WIDTH = 1.02
OFFSET_X = {'left': .44, 'right': .33}
OFFSET_Z = 1.23
SEATING = .004


def activate():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def world(x, y, z):
    return x * TANGENT + y * OUTWARD + z * UP


def local(point):
    return (point.dot(TANGENT), point.dot(OUTWARD), point.z)


def limits(points):
    return tuple((min(values), max(values)) for values in zip(*points))


def original_name(side):
    return f'OLD185_{side}_name'


def replacement_name(side):
    return f'OLD306_Houghton_{side}_raised_name'


def name_targets():
    boards = bpy.data.objects[RED_BOARDS]
    positions = [local(boards.matrix_world @ vertex.co) for vertex in boards.data.vertices]
    mid = .5 * sum(limits(positions)[0])
    targets = {}
    for side, direction in SIDES.items():
        bounds = limits([point for point in positions if (point[0] - mid) * direction > 0])
        (xmin, xmax), (_, front), (zmin, zmax) = bounds
        width, height = xmax - xmin, zmax - zmin
        centre_x = (xmin + xmax) / 2 + direction * OFFSET_X[side] * width
        centre_z = (zmin + zmax) / 2 - OFFSET_Z * height
        targets[side] = (centre_x, front, centre_z, min(PHOTO_NAME_WIDTH * width, SUPPORTED_NAME_WIDTH),
                         NAME_HEIGHT * height)
    return targets


def stone_hits(scene, points, facade):
    graph = bpy.context.evaluated_depsgraph_get()
    depths = []
    for x, z in points:
        hit, location, _, _, obj, _ = scene.ray_cast(graph, world(x, facade + .25, z), -OUTWARD, distance=.86)
        assert hit and obj.type == 'MESH' and any('stone' in slot.material.name.lower()
                                               for slot in obj.material_slots if slot.material), (x, z, obj.name if hit else None)
        depths.append(local(location)[1])
    return depths


def archive():
    for side in SIDES:
        old = bpy.data.objects[original_name(side)]
        old.hide_render = True
        old.hide_set(True)
    activate()


def construct():
    output = []
    scene = activate()
    for side, (x, facade, z, width, height) in name_targets().items():
        source = bpy.data.objects[original_name(side)]
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(source.evaluated_get(graph), depsgraph=graph)
        points = [local(source.matrix_world @ vertex.co) for vertex in mesh.vertices]
        (lo, hi), _, (bottom, top) = limits(points)
        glyph_depths = [vertex.co.z for vertex in mesh.vertices]
        rear, front = min(glyph_depths), max(glyph_depths)
        assert front > rear, side
        xscale, zscale = width / (hi - lo), height / (top - bottom)
        face_locations = [(x + (horizontal - (hi + lo) / 2) * xscale,
                           z + (vertical - (top + bottom) / 2) * zscale)
                          for horizontal, _, vertical in points]
        supports = stone_hits(scene, face_locations, facade)
        face_plane = max(supports) + .031
        assert face_plane - min(supports) < .105, (side, min(supports), max(supports))
        # Keep every visible letter face on a common plane and follow the two
        # existing stone courses at the rear. No backing extends into a sash.
        for vertex, glyph_depth, (tangent, up), support in zip(mesh.vertices, glyph_depths, face_locations, supports):
            back = support + SEATING
            fraction = (glyph_depth - rear) / (front - rear)
            vertex.co = world(tangent, back + (face_plane - back) * fraction, up)
        mesh.update()
        name = replacement_name(side)
        mesh.name = name
        obj = bpy.data.objects.new(name, mesh)
        obj['originalObject'] = source.name
        obj['scope'] = 'Existing editable glyphs resized and seated to the photographed name position.'
        output.append(obj)
    return output


def verify_fit():
    scene = activate()
    fits = {}
    for side, (x, facade, z, width, height) in name_targets().items():
        old = bpy.data.objects[original_name(side)]
        obj = bpy.data.objects[replacement_name(side)]
        assert old.hide_render and not obj.hide_render and obj.name in bpy.data.collections[COLLECTION].objects
        assert list(obj.data.materials.keys()) == list(old.data.materials.keys())
        points = [local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
        (lo, hi), (_, front), (bottom, top) = limits(points)
        assert abs(hi-lo-width) < .0001 and abs(top-bottom-height) < .0001
        assert abs((hi+lo)/2-x) < .0001 and abs((top+bottom)/2-z) < .0001
        obj.hide_set(True)
        bpy.context.view_layer.update()
        try:
            depths = stone_hits(scene, [(tangent, up) for tangent, _, up in points], facade)
        finally:
            obj.hide_set(False)
            bpy.context.view_layer.update()
        gaps = [point[1] - hit for point, hit in zip(points, depths)]
        seating = [gap for gap in gaps if abs(gap - SEATING) < .00003]
        assert min(gaps) > .0038 and max(gaps) < .105 and len(seating) > 100, (side, min(gaps), max(gaps), len(seating))
        assert sum(1 for point in points if abs(point[1] - front) < .000025) > 100
        obj.data.calc_loop_triangles()
        fits[side] = {'widthM': round(width, 4), 'heightM': round(height, 4), 'stoneProbes': len(gaps),
                      'rearSeatContacts': len(seating), 'maxFrontProjectionM': round(max(gaps), 5),
                      'triangles': len(obj.data.loop_triangles)}
    return fits


def render(label):
    scene = bpy.data.scenes.new(f'OLD306_Houghton_{label}')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    scene.world = bpy.data.worlds.new(scene.name)
    scene.world.use_nodes = True
    ambient = scene.world.node_tree.nodes['Background']
    ambient.inputs['Color'].default_value = (.78, .82, .87, 1)
    ambient.inputs['Strength'].default_value = .55
    sun_data = bpy.data.lights.new(scene.name, 'SUN')
    sun_data.energy = 2.15
    sun_data.angle = .12
    sun = bpy.data.objects.new(scene.name, sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (-OUTWARD + .34 * TANGENT - 1.1 * UP).to_track_quat('-Z', 'Y').to_euler()
    camera_data = bpy.data.cameras.new(scene.name)
    camera_data.sensor_fit = 'VERTICAL'
    camera_data.lens = camera_data.sensor_height / (2 * math.tan(math.radians(32) / 2))
    camera = bpy.data.objects.new(scene.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    target = world(-83.22, 34.4, 3.55)
    camera.location = target + 13.8 * OUTWARD + .3 * UP
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = 1100
    scene.render.resolution_y = 660
    scene.render.resolution_percentage = 100
    path = OUT / f'{label}.png'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    bpy.data.scenes.remove(scene)
    return path


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    evidence = read(EVIDENCE)
    sources = {str(EVIDENCE.relative_to(ROOT)): sha(EVIDENCE)}
    for item in evidence['crops'].values():
        assert sha(ROOT / item['file']) == item['sha256']
        sources[item['file']] = item['sha256']
    objects = construct()
    archive()
    for obj in objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT/'audit.json', {
        'version': 306, 'building': 'OLD', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'sourceHashes': sources, 'fit': fit,
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [original_name(side) for side in SIDES],
        'changedObjects': [], 'newMaterialGraphs': {},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'scope': 'Name size and outward offset follow the October/November 2026 report photo. Width is fitted to the narrower supported stone strips of the native model. Capture date unknown.',
    })
    print('OLD306_SIGN_COMPONENT', fit, flush=True)


def review():
    audit = read(OUT/'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    before = render('before')
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert set(library.objects) == set(audit['addedObjects'])
        loaded.objects = library.objects
    for obj in loaded.objects:
        obj.data.materials[0] = bpy.data.materials[audit['replacementMaterialBindings'][obj.name][0]]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    archive()
    fit = verify_fit()
    assert fit == audit['fit']
    after = render('after')
    write(OUT/'fresh-process-verification.json', {
        'status': 'passed-old-houghton-signs', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': fit,
        'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)},
    })
    print('OLD306_SIGN_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

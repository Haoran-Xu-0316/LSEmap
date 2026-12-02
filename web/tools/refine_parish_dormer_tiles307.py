"""Restore clay tile on the photographed Parish Hall dormer slopes."""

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
BASE = ROOT / 'result/blender/v306-verified/LSE_campus_detailed_v306.blend'
BASE_SHA = '6633079ffe6747c4cccd0ab5b51d3faeeeb067586a7e3f80396cd5ab09b1a4f0'
SOURCE = ROOT / 'data/collections/parish-exterior307/sources.json'
OUT = ROOT / 'result/blender/parish-dormer-tiles307'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'PAR_EXTERIOR'
ORIGINAL = 'PAR_D5_dormer_pitched_roof_tile'
REPLACEMENT = 'PAR307_sheffield_dormer_roof_covering'
TILE, SLATE = 'PAR_V66_tile', 'PAR_V66_slate'
ENTRANCE_GABLE = 'PAR_D5_entrance_gable_brick'


def activate():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def centre(obj, points):
    return sum((obj.matrix_world @ point for point in points), Vector()) / len(points)


def entrance_facing_slopes(roof):
    """Derive each pair from its common high edge and select its near slope."""
    entrance = bpy.data.objects[ENTRANCE_GABLE]
    entrance_centre = centre(entrance, [v.co for v in entrance.data.vertices])
    pairs = {}
    for face in roof.data.polygons:
        points = [roof.data.vertices[index].co for index in face.vertices]
        assert len(points) == 4 and face.normal.z > 0
        ridge = max(point.z for point in points)
        high = tuple(sorted(tuple(round(float(value), 5) for value in point)
                            for point in points if abs(point.z - ridge) < .00001))
        assert len(high) == 2
        offset = centre(roof, points) - entrance_centre
        pairs.setdefault(high, []).append((offset.x**2 + offset.y**2, face.index))

    assert len(pairs) == 4 and all(len(pair) == 2 for pair in pairs.values())
    faces = sorted(min(pair)[1] for pair in pairs.values())
    # The recorded model was authored in pairs from the far slope to the slope
    # toward the Sheffield Street entrance. Stop if that registration drifts.
    assert faces == [1, 3, 5, 7], faces
    return faces


def geometry(mesh):
    return (tuple(tuple(vertex.co) for vertex in mesh.vertices),
            tuple(tuple(face.vertices) for face in mesh.polygons),
            tuple(tuple(item.uv) for item in mesh.uv_layers.active.data))


def verify_fit():
    activate()
    original, updated = (bpy.data.objects[name] for name in (ORIGINAL, REPLACEMENT))
    assert original.hide_render and not updated.hide_render
    assert updated.name in bpy.data.collections[COLLECTION].objects
    assert original.matrix_world == updated.matrix_world and geometry(original.data) == geometry(updated.data)
    selected = entrance_facing_slopes(original)
    assert list(original.data.materials.keys()) == [SLATE]
    assert list(updated.data.materials.keys()) == [SLATE, TILE]
    assert all(face.material_index == int(face.index in selected) for face in updated.data.polygons)
    return {'registeredDormers': len(selected), 'tileFaces': selected, 'retainedSlateFaces': 4, 'addedTriangles': 0}


def attach(obj):
    bpy.data.collections[COLLECTION].objects.link(obj)
    original = bpy.data.objects[ORIGINAL]
    original.hide_render = True
    original.hide_set(True)
    activate()


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    source = read(SOURCE)['photograph']
    image = ROOT / source['localFile']
    assert source['captureDate'] == '2023-08-04' and sha(image) == source['sha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    original = bpy.data.objects[ORIGINAL]
    assert not original.hide_render and list(original.data.materials.keys()) == [SLATE]
    updated = original.copy()
    updated.data = original.data.copy()
    updated.name = updated.data.name = REPLACEMENT
    updated['webGeometrySource'] = ORIGINAL
    updated.data.materials.append(bpy.data.materials[TILE])
    for index in entrance_facing_slopes(original):
        updated.data.polygons[index].material_index = 1
    attach(updated)

    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {updated}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 307, 'building': 'PAR', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'fit': fit, 'addedObjects': [REPLACEMENT],
        'archivedObjects': [ORIGINAL], 'changedObjects': [], 'newMaterialGraphs': {},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in (SOURCE, image)},
        'addedFingerprints': {REPLACEMENT: object_fingerprint(updated)},
        'replacementMaterialBindings': {REPLACEMENT: [SLATE, TILE]},
        'scope': 'Four photographed roof slopes toward the entrance. The capping, braced gables and other slopes require further verification.',
    })
    print('PAR_DORMER_TILES307_SAVED', fit, flush=True)


def review_camera():
    original = bpy.data.objects[ORIGINAL]
    roof_centre = centre(original, [vertex.co for vertex in original.data.vertices])
    face_centres = [centre(original, [original.data.vertices[i].co for i in face.vertices])
                    for face in original.data.polygons]
    tangent = face_centres[1] - face_centres[0]
    tangent.z = 0
    tangent.normalize()
    outward = Vector((-tangent.y, tangent.x, 0))
    entrance = bpy.data.objects[ENTRANCE_GABLE]
    if (centre(entrance, [vertex.co for vertex in entrance.data.vertices]) - roof_centre).dot(outward) < 0:
        outward.negate()
    span = max(point.dot(tangent) for point in face_centres) - min(point.dot(tangent) for point in face_centres)
    target = roof_centre + Vector((0, 0, -.6))
    position = target + outward * (1.41 * span) + tangent * (.64 * span) + Vector((0, 0, 2.5))
    return position, target, tangent, outward


def gallery_view():
    position, target, _, _ = review_camera()
    vertical_fov = math.degrees(2 * math.atan(math.tan(math.radians(42) / 2) / 1.25))
    return {'position': [position.x, position.z, -position.y], 'target': [target.x, target.z, -target.y],
            'fov': vertical_fov}


def render(view, folder=OUT):
    position, target, tangent, outward = review_camera()
    scene = bpy.data.scenes.new(f'Parish 307 {view}')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    scene.world = bpy.data.worlds.new(scene.name)
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.80, .86, .92, 1)
    background.inputs['Strength'].default_value = .65
    sun_data = bpy.data.lights.new(scene.name, 'SUN')
    sun_data.energy = 2.15
    sun_data.angle = .16
    sun = bpy.data.objects.new(scene.name, sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (-outward - tangent * .28 + Vector((0, 0, -1.15))).to_track_quat('-Z', 'Y').to_euler()
    camera_data = bpy.data.cameras.new(scene.name)
    camera_data.sensor_fit = 'HORIZONTAL'
    camera_data.angle = math.radians(42)
    camera = bpy.data.objects.new(scene.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = position
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = 1100
    scene.render.resolution_y = 660
    scene.render.resolution_percentage = 100
    path = folder / f'{view}.png'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    bpy.data.scenes.remove(scene)
    return path


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    before = render('before')
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert library.objects == [REPLACEMENT]
        loaded.objects = library.objects
    obj = loaded.objects[0]
    for index, name in enumerate(audit['replacementMaterialBindings'][REPLACEMENT]):
        obj.data.materials[index] = bpy.data.materials[name]
    attach(obj)
    assert object_fingerprint(obj) == audit['addedFingerprints'][REPLACEMENT]
    assert verify_fit() == audit['fit']
    after = render('after')
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-parish-dormer-tiles-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)},
    })
    print('PAR_DORMER_TILES307_REOPENED', flush=True)


if __name__ == '__main__':
    build()

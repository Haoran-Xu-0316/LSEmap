"""Match the glass finish directly beside the shared Pankhurst entrance.

The LSE tour photograph shows this first return under the silver fascia. The
five-bay display wall shown in the Property Handbook follows a second turn.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v306-verified/LSE_campus_detailed_v306.blend'
BASE_SHA = '6633079ffe6747c4cccd0ab5b51d3faeeeb067586a7e3f80396cd5ab09b1a4f0'
OUT = ROOT / 'result/blender/pankhurst-return307'
COMPONENT = OUT / 'component.blend'
SITE = ROOT / 'result/blender/site_geometry.json'
PHOTO_MANIFEST = ROOT / 'data/collections/tower_photos_round4/sources.json'
HANDBOOK_MANIFEST = ROOT / 'data/collections/pankhurst-exterior307/sources.json'
COLLECTION = 'PAN_EXTERIOR'
ORIGINAL = 'GLASS181_PAN166_PAN_D5_entry88_retained_ground_glass'
REPLACEMENT = 'PAN307_entrance_return_glass'
FINISH = 'PAN307_smoked_reflective_glass'
MULLIONS = 'PAN_D5_entry88_retained_ground_mullions'
DOORS = ('GLASS181_PAN166_PAN_D5_entry88_door_glazing',
         'GLASS181_PAN166_PAN_D5_entry88_fixed_glass', 'PAN_D5_entry88_dark_door_frame',
         'PAN_D5_entry88_revolving_door_rings', 'PAN256_horizontal_diamond_entrance_mesh')
PARTY_WALL = 'PAN_D3_shared_party_walls'
CBG_GLASS = ('CBG203_ROOF_CBG204_OFFICE_retained_CBG203_WING_retained_CBG202_'
             'CBG194_GLASS181_CBG_NEXT_EXTERIOR166_curtain_with_door_apertures')
UP = Vector((0, 0, 1))
VERTICAL_FOV = 43
COLOR = (.086, .108, .103, 1)
NATIVE_TRANSMISSION = .40
WEB_OPACITY = .88
ROUGHNESS = .17


def corners():
    building = next(item for item in read(SITE)['buildings'] if item['code'] == 'PAN')
    footprint, = building['rings']
    return tuple(Vector((*footprint[index], 0)) for index in (1, 0, -1))


def axes(start, end):
    tangent = (end - start).normalized()
    return tangent, tangent.cross(UP)


def panel_faces(original):
    start, corner, _ = corners()
    tangent, outward = axes(start, corner)
    mesh = original.data
    vertices = [original.matrix_world @ vertex.co - start for vertex in mesh.vertices[:8]]
    positions = [point.dot(tangent) for point in vertices]
    assert abs(min(positions) - .06) < .005 and abs(max(positions) - (corner - start).length + .06) < .005, positions
    assert all(-.165 < point.dot(outward) < -.135 for point in vertices)
    assert abs(min(point.z for point in vertices) - .13) < .001
    assert abs(max(point.z for point in vertices) - 3.85) < .001
    faces = [face for face in mesh.polygons if min(face.vertices) < 8]
    assert len(mesh.vertices) == 80 and len(mesh.polygons) == 60
    assert [face.index for face in faces] == list(range(6))
    assert all(max(face.vertices) < 8 and mesh.materials[face.material_index]['webClosedGlazing'] for face in faces)
    return faces


def geometry(mesh):
    return (tuple(tuple(vertex.co) for vertex in mesh.vertices),
            tuple((tuple(edge.vertices), edge.use_edge_sharp) for edge in mesh.edges),
            tuple((tuple(face.vertices), face.use_smooth) for face in mesh.polygons),
            tuple((layer.name, tuple(tuple(item.uv) for item in layer.data)) for layer in mesh.uv_layers))


def optical_state(material):
    shader = next(node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
    return {'baseColor': [round(value, 4) for value in shader.inputs['Base Color'].default_value],
            'transmission': round(shader.inputs['Transmission Weight'].default_value, 4),
            'roughness': round(shader.inputs['Roughness'].default_value, 4),
            'ior': round(shader.inputs['IOR'].default_value, 4),
            'webOpacity': float(material['webOpacity']), 'closedShell': bool(material['webClosedGlazing'])}


def source_evidence():
    photos = read(PHOTO_MANIFEST)['sources']
    by_id = {photo['id']: photo for photo in photos}
    evidence = []
    for index, observation in (
        ('tour_p16_0', 'Automatic door and adjacent dark full-height glass below the silver fascia'),
        ('realm_p47_0', 'Silver-clad first return and separate five-bay wall beyond the next corner'),
        ('realm_p67_1', 'Reverse view connects the second wall to the first return at the next corner'),
        ('realm_p67_2', 'Low base and individual bays on the second wall'),
    ):
        photo = by_id['tower_round4_' + index]
        original = ROOT / photo['local_file']
        if index == 'tour_p16_0':
            path = original
        else:
            # The indexed copy is available locally even when the raw collection is offloaded.
            path = (ROOT / 'data/建筑图片/PAN_Pankhurst House/01_建筑实拍' /
                    ('tower_photos_round4_tower_round4_' + original.name))
        assert sha(path) == photo['sha256'], path
        evidence.append({'path': str(path.relative_to(ROOT)), 'sha256': photo['sha256'],
                         'url': photo['url'], 'date': photo['source_date'], 'observation': observation})
    handbook = read(HANDBOOK_MANIFEST)['reference']
    image = HANDBOOK_MANIFEST.parent / handbook['photo']
    assert sha(image) == handbook['photoSha256']
    evidence.append({'path': str(image.relative_to(ROOT)), 'sha256': handbook['photoSha256'],
                     'url': handbook['url'], 'documentCreationDate': handbook['pdfCreationDate'],
                     'photoCaptureDate': handbook['photoCaptureDate'],
                     'observation': 'Five separate display bays below a charcoal header on the second wall'})
    return evidence


def mesh_tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in obj.data.vertices],
                                [face.vertices[:] for face in obj.data.polygons])


def second_wall_registration():
    _, start, end = corners()
    tangent, outward = axes(start, end)
    length = (end - start).length
    obstructions = {name: mesh_tree(bpy.data.objects[name]) for name in (CBG_GLASS, PARTY_WALL)}
    tests = []
    for station in (.4, 1.5, 3.5, 6.5, 9.5, 11.5, 12.5):
        for height in (.15, 1.9, 3.65):
            origin = start + tangent * station + outward * 4 + UP * height
            cbg = obstructions[CBG_GLASS].ray_cast(origin, -outward, 4.5)[3]
            pan = obstructions[PARTY_WALL].ray_cast(origin, -outward, 4.5)[3]
            assert cbg is not None and pan is not None and cbg < pan
            tests.append([station, height, round(pan - cbg, 4)])
    return {'status': 'ground-geometry-conflict', 'edgeWorldXY': [list(p)[:2] for p in (start, end)],
            'edgeLengthM': round(length, 5), 'panWall': PARTY_WALL, 'obstructingCbgGlazing': CBG_GLASS,
            'probesStationHeightAndCbgOffsetInMetres': tests}


def neighbours():
    return {name: object_fingerprint(bpy.data.objects[name]) for name in (MULLIONS, *DOORS)}


def verify_fit():
    original, edited = (bpy.data.objects[name] for name in (ORIGINAL, REPLACEMENT))
    assert original.hide_render and not edited.hide_render
    assert edited.users_collection == original.users_collection == (bpy.data.collections[COLLECTION],)
    assert original.matrix_world == edited.matrix_world and geometry(original.data) == geometry(edited.data)
    assert edited['originalObject'] == ORIGINAL and edited['webGeometrySource'] == geometry_policy_name(original)
    faces = panel_faces(original)
    baseline_slots = list(original.data.materials)
    assert list(edited.data.materials) == baseline_slots + [bpy.data.materials[FINISH]]
    edited_faces = {face.index for face in faces}
    assert all(edited.data.polygons[face.index].material_index ==
               (len(baseline_slots) if face.index in edited_faces else face.material_index)
               for face in original.data.polygons)
    old_optics = optical_state(baseline_slots[faces[0].material_index])
    new_optics = optical_state(edited.data.materials[-1])
    assert old_optics['closedShell'] and new_optics['closedShell']
    assert new_optics['transmission'] == NATIVE_TRANSMISSION < old_optics['transmission']
    assert new_optics['webOpacity'] == WEB_OPACITY > old_optics['webOpacity']
    assert new_optics['baseColor'] == list(COLOR) and new_optics['roughness'] == ROUGHNESS
    assert new_optics['ior'] == old_optics['ior']

    start, corner, _ = corners()
    tangent, outward = axes(start, corner)
    length = (corner - start).length
    mullions = bpy.data.objects[MULLIONS]
    divisions = []
    assert not mullions.hide_render and len(mullions.data.vertices) == 448
    for index in range(0, len(mullions.data.vertices), 8):
        points = [mullions.matrix_world @ vertex.co - start for vertex in mullions.data.vertices[index:index + 8]]
        centre = sum(points, Vector()) / 8
        station = centre.dot(tangent)
        if .1 < station < length - .1 and -.12 < centre.dot(outward) < .02:
            divisions.append(station)
    assert len(divisions) == 7
    boundaries = sorted([0, *divisions, length])
    tree, bars = mesh_tree(edited), mesh_tree(mullions)
    for left, right in zip(boundaries, boundaries[1:]):
        origin = start + tangent * ((left + right) / 2) + outward * .5 + UP * 1.9
        _, normal, face, distance = tree.ray_cast(origin, -outward, 1)
        assert face in edited_faces and abs(distance - .636) < .005 and normal.dot(outward) > .999
        assert bars.ray_cast(origin, -outward, .7)[0] is None
    return {'editedFaces': sorted(edited_faces), 'preservedGlassFaces': len(original.data.polygons) - len(faces),
            'preservedGlassComponents': 9, 'retainedDivisions': len(divisions), 'surfaceFitRays': len(boundaries) - 1,
            'addedTriangles': 0, 'beforeOptics': old_optics, 'afterOptics': new_optics}


def camera_record():
    start, corner, _ = corners()
    tangent, outward = axes(start, corner)
    target = start + tangent * 4.05 + UP * 3.05
    position = target + outward * 12.65 - tangent * 2.50 - UP * .65
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': VERTICAL_FOV, 'aspectRatio': 1.25}


def attach(edited):
    bpy.data.collections[COLLECTION].objects.link(edited)
    original = bpy.data.objects[ORIGINAL]
    original.hide_render = True
    set_layer_hidden(original, True)
    bpy.context.view_layer.update()


def build():
    assert not COMPONENT.exists() and sha(BASE) == BASE_SHA
    sources = source_evidence()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    original = bpy.data.objects[ORIGINAL]
    assert not original.hide_render
    protected_objects = neighbours()
    faces = panel_faces(original)
    material = original.data.materials[faces[0].material_index].copy()
    material.name = FINISH
    material.diffuse_color = COLOR
    shader = next(node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = COLOR
    shader.inputs['Roughness'].default_value = ROUGHNESS
    shader.inputs['Transmission Weight'].default_value = NATIVE_TRANSMISSION
    material['webOpacity'] = WEB_OPACITY
    material['scope'] = 'Photo-estimated first return glazing at the shared PAN/FAW entrance'
    edited = original.copy()
    edited.data = original.data.copy()
    edited.name = edited.data.name = REPLACEMENT
    edited['originalObject'] = ORIGINAL
    edited['webGeometrySource'] = geometry_policy_name(original)
    edited['reference'] = sources[0]['path']
    edited['sourcePhotoSha256'] = sources[0]['sha256']
    edited['dimensionStatus'] = 'Source geometry retained; glass finish and transmission estimated from photography'
    edited.data.materials.append(material)
    for face in faces:
        edited.data.polygons[face.index].material_index = len(edited.data.materials) - 1
    attach(edited)
    fit = verify_fit()
    assert neighbours() == protected_objects
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {edited}, fake_user=True, compress=True)
    source_hashes = {record['path']: record['sha256'] for record in sources}
    source_hashes.update({str(path.relative_to(ROOT)): sha(path) for path in (PHOTO_MANIFEST, HANDBOOK_MANIFEST, SITE)})
    write(OUT / 'audit.json', {
        'version': 307, 'building': 'PAN', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'fit': fit, 'addedObjects': [REPLACEMENT],
        'archivedObjects': [ORIGINAL], 'changedObjects': [],
        'sourceHashes': source_hashes, 'photographs': sources,
        'addedFingerprints': {REPLACEMENT: object_fingerprint(edited)},
        'newMaterialGraphs': {FINISH: material_fingerprint(material)},
        'replacementMaterialBindings': {REPLACEMENT: [mat.name for mat in edited.data.materials]},
        'webGeometrySources': {REPLACEMENT: edited['webGeometrySource']},
        'protectedObjects': protected_objects, 'camera': camera_record(),
        'deferredFiveBayWall': second_wall_registration(),
        'scope': 'Street-level glass on the first return next to the automatic door. The optical finish is estimated.',
    })
    print('PAN_RETURN307_SAVED', fit, flush=True)


def review_camera():
    scene = bpy.data.scenes['11_PAN_FAW_DETAIL_REVIEW']
    bpy.context.window.scene = scene
    record = camera_record()
    camera = scene.camera.copy()
    camera.data = scene.camera.data.copy()
    scene.collection.objects.link(camera)
    camera.location = record['blenderPosition']
    camera.rotation_euler = (Vector(record['blenderTarget']) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.angle_y = math.radians(VERTICAL_FOV)
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 4
    scene.render.resolution_x = 900
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    return scene


def render(scene, view):
    path = OUT / f'{view}.png'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return path


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert neighbours() == audit['protectedObjects'] and second_wall_registration() == audit['deferredFiveBayWall']
    scene = review_camera()
    before = render(scene, 'before')
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert library.objects == [REPLACEMENT]
        loaded.objects = library.objects
    edited, = loaded.objects
    for index, name in enumerate(audit['replacementMaterialBindings'][REPLACEMENT]):
        edited.data.materials[index] = bpy.data.materials[name]
    attach(edited)
    assert edited.name in scene.objects and not edited.hide_get()
    assert object_fingerprint(edited) == audit['addedFingerprints'][edited.name]
    assert material_fingerprint(bpy.data.materials[FINISH]) == audit['newMaterialGraphs'][FINISH]
    assert verify_fit() == audit['fit'] and neighbours() == audit['protectedObjects']
    after = render(scene, 'after')
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-pankhurst-return-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'camera': audit['camera'], 'deferredFiveBayWallProbeCount': len(audit['deferredFiveBayWall']['probesStationHeightAndCbgOffsetInMetres']),
        'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)},
    })
    print('PAN_RETURN307_REOPENED', flush=True)


if __name__ == '__main__':
    build()

"""Correct the clear sash glazing on Cowdray House's photographed street faces."""

import math
import sys
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components
from refine_pankhurst_return307 import geometry, mesh_tree
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


BASE = ROOT / 'result/blender/v307-verified/LSE_campus_detailed_v307.blend'
BASE_SHA = '5d5afa1009470d194efa57bf0d95723cbfe5d4e82a386a7c8806e3459b52d645'
OUT = ROOT / 'result/blender/cowdray-street-glazing308'
COMPONENT = OUT / 'component.blend'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = 'COW_EXTERIOR'
ORIGINAL = 'COW217_COW_NEXT_EXTERIOR177_glass_outward'
REPLACEMENT = 'COW308_street_glazing'
FINISH = 'COW308_neutral_sash_glass'
COLOR = (.215, .228, .220, 1.0)
TRANSMISSION = .47
OPACITY = .78
ROUGHNESS = .145
FOV = 43
UP = Vector((0, 0, 1))
PHOTO_ROOT = 'data/建筑图片/COW_Cowdray House/01_建筑实拍/'
PHOTOS = (
    ('data/collections/cowdray-exterior299/cowdray-corner-2022.jpg',
     '8f74dc5d463ccb1b48b64a00b6bb2c361bfdf8b5ab84133646810acb7355a5d2',
     'https://commons.wikimedia.org/wiki/File:6_and_7_Portugal_Street_and_5_St_Clement%27s_Lane%2C_December_2022_01.jpg',
     '2022-12-04', 'Neutral window glass across the two street faces and corner, with reflected sky and visible sash divisions.'),
    (PHOTO_ROOT + 'campus_photos_round2_COW_cow_russell_05.jpg',
     'fff714ad913ae43b1a723ee939e0a591dc83a4c148cb7985525a92107a22f068',
     'https://www.russellcawberry.com/projects/cowdray-house', None,
     '2019 project gallery. Glazing and frame contrast in unobstructed daylight; capture date unconfirmed.'),
    (PHOTO_ROOT + 'exteriors_lse_estate_006.jpg',
     'd060af00eed3ce7211926d8b4eb90ef44f7c19b15b211860ad43c061a1ad97c6',
     'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/lse-estate', None,
     'LSE estate image confirms the same corner, sash divisions and pale reflections; capture date unconfirmed.'),
)


def street_edges():
    ring = next(item['rings'][0] for item in read(SITE)['buildings'] if item['code'] == 'COW')
    result = {}
    for index in (3, 4, 5):
        start, end = (Vector((*ring[i], 0)) for i in (index, index + 1))
        tangent = (end - start).normalized()
        result[index] = start, tangent, UP.cross(tangent), (end - start).length
    return result


def selected_panes(obj):
    mesh = obj.data
    runs = components(obj)
    assert len(runs) == 110 and len(mesh.polygons) == 660
    assert all(len(run) == 8 for run in runs) and all(len(face.vertices) == 4 for face in mesh.polygons)
    edges = street_edges()
    selected = []
    for run in runs:
        points = [obj.matrix_world @ mesh.vertices[i].co for i in sorted(run)]
        if min(point.z for point in points) < 5.7:
            continue
        centre = sum(points, Vector()) / len(points)
        registration = []
        for edge, (start, tangent, outward, length) in edges.items():
            offset = centre - start
            if .3 < offset.dot(tangent) < length - .3 and -.225 < offset.dot(outward) < -.174:
                registration.append((edge, outward))
        if registration:
            (edge, outward), = registration
            faces = [face.index for face in mesh.polygons if set(face.vertices) <= run]
            assert len(faces) == 6
            selected.append((edge, centre, outward, faces))
    assert Counter(item[0] for item in selected) == {3: 43, 4: 4, 5: 18}
    return selected


def optical_state(material):
    shader = material.node_tree.nodes['Principled BSDF']
    return {
        'color': [round(value, 4) for value in shader.inputs['Base Color'].default_value],
        'transmission': round(shader.inputs['Transmission Weight'].default_value, 4),
        'roughness': round(shader.inputs['Roughness'].default_value, 4),
        'ior': round(shader.inputs['IOR'].default_value, 4),
        'webOpacity': float(material.get('webOpacity', 1.0)),
        'closedShell': bool(material.get('webClosedGlazing')),
    }


def retained_exterior():
    return {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].all_objects
            if obj.name not in (ORIGINAL, REPLACEMENT)}


def verify_fit():
    old, new = (bpy.data.objects[name] for name in (ORIGINAL, REPLACEMENT))
    assert old.hide_render and not new.hide_render
    assert old.users_collection == new.users_collection == (bpy.data.collections[COLLECTION],)
    assert old.matrix_world == new.matrix_world and geometry(old.data) == geometry(new.data)
    assert len(new.modifiers) == len(old.modifiers)
    assert new['originalObject'] == ORIGINAL and new['webGeometrySource'] == geometry_policy_name(old)
    before, = old.data.materials
    after = bpy.data.materials[FINISH]
    assert list(new.data.materials) == [before, after]
    old_optics, new_optics = optical_state(before), optical_state(after)
    assert old_optics['transmission'] == 0 and old_optics['webOpacity'] == 1
    assert new_optics == {'color': list(COLOR), 'transmission': TRANSMISSION, 'roughness': ROUGHNESS,
                          'ior': old_optics['ior'], 'webOpacity': OPACITY, 'closedShell': True}
    panes = selected_panes(old)
    changed = {index for _, _, _, faces in panes for index in faces}
    assert all(new.data.polygons[face.index].material_index == int(face.index in changed)
               and face.material_index == 0 for face in old.data.polygons)
    tree = mesh_tree(new)
    for _, centre, outward, faces in panes:
        for height in (-.20, .2):
            origin = centre + outward * .5 + UP * height
            _, normal, index, distance = tree.ray_cast(origin, -outward, .7)
            assert index in faces and normal.dot(outward) > .999
            assert math.isclose(distance, .48, abs_tol=.00002)
    return {'sashPanes': len(panes), 'touchedWallEdges': {str(edge): count for edge, count in
                                                        sorted(Counter(pane[0] for pane in panes).items())},
            'surfaceFitRays': len(panes) * 2, 'preservedPaneCount': 110 - len(panes),
            'beforeOptics': old_optics, 'afterOptics': new_optics, 'addedTriangles': 0}


def attach(obj):
    bpy.data.collections[COLLECTION].objects.link(obj)
    original = bpy.data.objects[ORIGINAL]
    original.hide_render = True
    set_layer_hidden(original, True)
    bpy.context.view_layer.update()


def camera_record():
    start, tangent, outward, length = street_edges()[5]
    target = start + tangent * (length * .23) + UP * 11.2
    position = target + outward * 26 - tangent * 14 - UP * 6
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    sources = [{'path': path, 'sha256': digest, 'url': url, 'photoCaptureDate': date, 'observation': note}
               for path, digest, url, date, note in PHOTOS]
    assert all(sha(ROOT / item['path']) == item['sha256'] for item in sources)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    original = bpy.data.objects[ORIGINAL]
    assert not original.hide_render
    protected = retained_exterior()
    material = original.data.materials[0].copy()
    material.name = FINISH
    material.diffuse_color = COLOR
    shader = material.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = COLOR
    shader.inputs['Transmission Weight'].default_value = TRANSMISSION
    shader.inputs['Roughness'].default_value = ROUGHNESS
    material['webClosedGlazing'] = True
    material['webOpacity'] = OPACITY
    material['scope'] = 'Photograph-estimated neutral glazing on Cowdray House upper street sashes.'
    edited = original.copy()
    edited.data = original.data.copy()
    edited.name = edited.data.name = REPLACEMENT
    edited['originalObject'] = ORIGINAL
    edited['webGeometrySource'] = geometry_policy_name(original)
    edited['sourcePhotoSha256'] = sources[0]['sha256']
    edited.data.materials.append(material)
    for _, _, _, faces in selected_panes(original):
        for index in faces:
            edited.data.polygons[index].material_index = 1
    attach(edited)
    fit = verify_fit()
    assert retained_exterior() == protected
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {edited}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 308, 'building': 'COW', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT), 'fit': fit,
        'addedObjects': [REPLACEMENT], 'archivedObjects': [ORIGINAL], 'changedObjects': [],
        'sourceHashes': {item['path']: item['sha256'] for item in sources} | {str(SITE.relative_to(ROOT)): sha(SITE)},
        'photographs': sources, 'addedFingerprints': {REPLACEMENT: object_fingerprint(edited)},
        'newMaterialGraphs': {FINISH: material_fingerprint(material)},
        'replacementMaterialBindings': {REPLACEMENT: [slot.name for slot in edited.data.materials]},
        'webGeometrySources': {REPLACEMENT: edited['webGeometrySource']}, 'protectedObjects': protected,
        'camera': camera_record(), 'scope': 'Street-facing sashes and dormers above the ground story. Optical values are photo estimates.',
    })
    print('COW308_GLAZING_COMPONENT', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert retained_exterior() == audit['protectedObjects']
    _, tangent, outward, _ = street_edges()[5]
    scene = review_scene(bpy.data.collections[COLLECTION], {'frame': {'right': list(-tangent), 'outward': list(outward)}})
    record = camera_record()
    scene.camera.location = record['blenderPosition']
    target = Vector(record['blenderTarget'])
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = math.radians(FOV)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 900, 720
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.78, .80, .83, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .65

    views = {}
    for label in ('before', 'after'):
        if label == 'after':
            with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
                assert library.objects == [REPLACEMENT]
                loaded.objects = library.objects
            edited, = loaded.objects
            for index, name in enumerate(audit['replacementMaterialBindings'][REPLACEMENT]):
                edited.data.materials[index] = bpy.data.materials[name]
            attach(edited)
            assert object_fingerprint(edited) == audit['addedFingerprints'][REPLACEMENT]
            assert material_fingerprint(bpy.data.materials[FINISH]) == audit['newMaterialGraphs'][FINISH]
            assert verify_fit() == audit['fit'] and retained_exterior() == audit['protectedObjects']
        path = OUT / f'{label}-street.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-cowdray-street-glazing-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
    })
    print('COW308_GLAZING_REOPENED', flush=True)


if __name__ == '__main__':
    build()

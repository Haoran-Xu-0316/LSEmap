"""Restore the low-contrast Portland stone finish on Old Building's existing shell."""

import hashlib
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_kgs_surface237 import normal_record
from refine_old_exterior194 import shape_state
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v312-verified/LSE_campus_detailed_v312.blend'
BASE_SHA = 'a89bb90b6c7431212a2f0a72e015f4f4fa3d7d5c77fedf91c55f7e80cd5ead13'
OUT = ROOT / 'result/blender/old-portland-finish313'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/old-portland-finish313/sources.json'
COLLECTION = 'OLD_EXTERIOR'
CAMPUS = '00_CAMPUS_COMPLETE'
PREFIX = 'OLD313_limestone_'
LEGACY = 'OLD194_STONE_'
ARCH = 'OLD194_STONE_OLD_V112_entry_V103_curved_limestone_arch'
ARCH_STONES = 'OLD286_Houghton_raised_outer_arch_stones'
CAMERAS = {
    'houghton': {'position': [14.206282, 6.491428, 98.128189], 'target': [-5.152934, 6.007143, 89.861243], 'fov': 42},
    'clare': {'position': [5.040816, 7.80, 19.125811], 'target': [-6.517890, 5.80, 37.482182], 'fov': 42},
}
SURFACES = {
    'ashlar': (.997, .043, 15),
    'ashlar_warm': (.976, .043, 15),
    'ashlar_light': (1.019, .043, 15),
    'cut_stone': (1.014, .032, 19),
    'relief': (1.005, .024, 19),
    'window_reveal': (.979, .030, 18),
} | {f'arch_{i}': (tone, .033, 19) for i, tone in enumerate((.982, .991, 1, 1.008, 1.018))}


def activate():
    scene = bpy.data.scenes[CAMPUS]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def source_role(material):
    name = material.name
    if not name.startswith(LEGACY):
        return None
    if 'arch_limestone_' in name:
        return 'arch_' + name.rsplit('_', 1)[1]
    if 'V52_ashlar_' in name:
        return ('ashlar', 'ashlar_warm', 'ashlar_light', 'ashlar',
                'ashlar_warm', 'ashlar_light', 'ashlar')[int(name.rsplit('_', 1)[1])]
    if any(term in name for term in ('V53_edge', 'V74_stone')):
        return 'relief'
    if any(term in name for term in ('V16_OLD_finish', 'V17_OLD_finish', 'stone_reveals')):
        return 'window_reveal'
    if any(term in name for term in ('Cut_stone', 'V77_stone', 'V78_stone', 'stone_sills', 'stone_lintels')):
        return 'cut_stone'
    return 'ashlar'


def previous_map(source):
    image = bpy.data.images[source['nativeImage']]
    assert image.packed_file and hashlib.sha256(bytes(image.packed_file.data)).hexdigest() == source['sha256']
    return image


def has_visible_map(scene, image):
    def uses_image(material):
        return material and material.get('webBaseColorMap') and material.use_nodes and any(
            node.type == 'TEX_IMAGE' and node.image == image for node in material.node_tree.nodes)

    return sorted(obj.name for obj in scene.objects if not obj.hide_render and obj.type == 'MESH'
                  and any(uses_image(material) for material in obj.data.materials))


def stone_materials(mean):
    materials = {}
    for role, (tone, contrast, scale) in SURFACES.items():
        color = tuple(channel * tone for channel in mean)
        material = bpy.data.materials.new(PREFIX + role)
        material.diffuse_color = (*color, 1)
        material.use_nodes = True
        nodes, links = material.node_tree.nodes, material.node_tree.links
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = (*color, 1)
        shader.inputs['Roughness'].default_value = .89
        shader.inputs['Metallic'].default_value = 0
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = 2
        ramp = nodes.new('ShaderNodeValToRGB')
        for element, offset in zip(ramp.color_ramp.elements, (-contrast / 2, contrast / 2)):
            element.color = tuple(channel * (1 + offset) for channel in color) + (1,)
        grain = nodes.new('ShaderNodeBump')
        grain.inputs['Distance'].default_value = .0022
        grain.inputs['Strength'].default_value = .18
        links.new(nodes.new('ShaderNodeNewGeometry').outputs['Position'], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
        links.new(noise.outputs['Fac'], grain.inputs['Height'])
        links.new(grain.outputs['Normal'], shader.inputs['Normal'])
        material['finishScope'] = 'Pale Portland stone with photo-informed fine diffuse variation.'
        materials[role] = material
    return materials


def recolor(source, materials):
    revised = source.copy()
    revised.data = source.data.copy()
    revised.name = revised.data.name = 'OLD313_finish_' + source.name.removeprefix(LEGACY)
    revised['originalObject'] = source.name
    revised['webGeometrySource'] = geometry_policy_name(source)
    if 'destinationCollection' in revised:
        del revised['destinationCollection']
    assert len(source.users_collection) == 1 and source.users_collection[0].name == COLLECTION
    source.users_collection[0].objects.link(revised)
    for index, material in enumerate(source.data.materials):
        role = source_role(material)
        if role:
            revised.data.materials[index] = materials[role]
    return revised


def archive(names):
    for name in names:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def verify_fit():
    collection = bpy.data.collections[COLLECTION]
    replacements = [obj for obj in collection.objects if obj.name.startswith('OLD313_finish_')]
    assert len(replacements) == 61
    material_roles, changed_slots, faces = set(), 0, 0
    original_names = set()
    for revised in replacements:
        original = bpy.data.objects[revised['originalObject']]
        assert original.hide_render and not revised.hide_render and original.users_collection == revised.users_collection
        assert shape_state(original) == shape_state(revised), original.name
        assert normal_record(original.data) == normal_record(revised.data), original.name
        assert revised.matrix_world == original.matrix_world and revised['webGeometrySource'] == geometry_policy_name(original)
        assert len(original.data.materials) == len(revised.data.materials)
        for source, material in zip(original.data.materials, revised.data.materials):
            role = source_role(source)
            if role:
                assert material.name == PREFIX + role and not material.get('webBaseColorMap')
                assert not any(node.type == 'TEX_IMAGE' for node in material.node_tree.nodes)
                material_roles.add(role)
                changed_slots += 1
            else:
                assert material == source
        original_names.add(original.name)
        faces += len(revised.data.polygons)
    assert {ARCH, ARCH_STONES} <= original_names and material_roles == set(SURFACES)
    source = read(SOURCES)['previousFinish']
    image = previous_map(source)
    assert not has_visible_map(bpy.data.scenes[CAMPUS], image)
    return {'revisedMeshBatches': len(replacements), 'revisedMaterialSlots': changed_slots,
            'protectedFaces': faces, 'materialRoles': len(material_roles), 'addedTriangles': 0,
            'retiredMappedFinishBytes': image.packed_file.size,
            'archProfilesAndReliefsPreserved': True}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    source = read(SOURCES)
    hashes = {row['path']: row['sha256'] for row in source['references']}
    hashes[str(SOURCES.relative_to(ROOT))] = sha(SOURCES)
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    scene = activate()
    baseline_image = previous_map(source['previousFinish'])
    names = has_visible_map(scene, baseline_image)
    assert len(names) == 61 and all(name in bpy.data.collections[COLLECTION].objects for name in names)
    materials = stone_materials(source['previousFinish']['linearMean'])
    candidates = [recolor(bpy.data.objects[name], materials) for name in names]
    archive(names)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(candidates), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 313, 'building': 'OLD', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'addedObjects': [obj.name for obj in candidates], 'archivedObjects': names, 'changedObjects': [],
        'sourceHashes': hashes, 'photographs': source['references'], 'fit': fit, 'scope': source['scope'],
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for mat in materials.values()},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in candidates},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in candidates},
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in candidates},
        'retiredImageSha256': source['previousFinish']['sha256'], 'camera': CAMERAS,
    })
    print('OLD313_FINISH_SAVED', fit, flush=True)


def blender_coordinates(web):
    return Vector((web[0], -web[2], web[1]))


def matched_views(scene, label):
    paths = {}
    for name, shot in CAMERAS.items():
        position, target = (blender_coordinates(shot[key]) for key in ('position', 'target'))
        scene.camera.location = position
        scene.camera.rotation_euler = (target - position).to_track_quat('-Z', 'Y').to_euler()
        scene.camera.data.angle_y = math.radians(shot['fov'])
        path = OUT / f'{label}-{name}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        paths[str(path.relative_to(ROOT))] = sha(path)
    return paths


def reopen(audit, collection):
    activate()
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert set(library.objects) == set(audit['addedObjects'])
        loaded.objects = audit['addedObjects']
    for obj in loaded.objects:
        for index, material in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material]
        collection.objects.link(obj)
    archive(audit['archivedObjects'])
    assert {obj.name: object_fingerprint(obj) for obj in loaded.objects} == audit['addedFingerprints']
    assert all(material_fingerprint(bpy.data.materials[name]) == signature
               for name, signature in audit['newMaterialGraphs'].items())
    assert verify_fit() == audit['fit']


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == audit['baselineSha256'] == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    collection = bpy.data.collections[COLLECTION]
    plan = {'frame': {'right': [.455415, .890279, 0], 'outward': [.890279, -.455415, 0]}}
    scene = review_scene(collection, plan)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 800
    scene.camera.data.type, scene.camera.data.sensor_fit = 'PERSP', 'VERTICAL'
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.78, .81, .84, 1)
    background.inputs['Strength'].default_value = .68
    before = matched_views(scene, 'before')
    reopen(audit, collection)
    bpy.context.window.scene = scene
    after = matched_views(scene, 'after')
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-old-portland-finish-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'views': before | after, 'cameras': CAMERAS,
    })
    print('OLD313_FINISH_REOPENED', flush=True)


if __name__ == '__main__':
    build()

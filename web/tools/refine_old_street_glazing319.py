"""Replace the pale opaque Houghton Street panes with recessed glazing."""

import ast
import json
from math import radians
from pathlib import Path
import re
import struct
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint
from refine_shf_front_glazing317 import object_tree, optical_material, triangles
from review_old_houghton286 import review_scene

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v318-verified/LSE_campus_detailed_v318.blend'
BASE_SHA = 'af8d2e70689a90fbe32d225b680cfcd85b52bbcf7b53ff9c916c957bddd78cdc'
OUT = ROOT / 'result/blender/old-glazing319'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'OLD_EXTERIOR'
PANE = 'OLD319_Houghton_glazing'
RECESS = 'OLD319_Houghton_window_recess'
SOURCES = {
    'OLDGLASS217_GLASS181_OLD_V112_entry_D5_portal78_pane_glass': 2,
    'OLDGLASS217_GLASS181_OLD_V112_entry_D5_portal79_Window_glazing': 2,
    'OLDGLASS217_GLASS181_OLD_V112_entry_Window_glazing': 12,
    'GLASS181_OLD_D5_houghton112_middle_glass': 48,
    'GLASS181_OLD_D5_houghton112_corner_glass': 20,
}
OUTWARD = Vector((.890279, -.455415, 0)).normalized()
RIGHT = Vector((.455415, .890279, 0)).normalized()
UP = Vector((0, 0, 1))
REAR_DEPTH = .28
OPACITY = .54
FIELD_OF_VIEW = 51
PHOTO_SET = ROOT / 'data/collections/campus-photo-evidence-2026'
HANDBOOK = OUT / 'handbook-page32.png'
PROTECTED = ('OLDPORTAL218_glass', 'OLD_NEXT_ARTWORK_front_glazing',
             'GLASS181_OLD_D5_houghton112_mansard_glass', 'GLASS181_OLD_V112_retained_Window_glazing',
             'OLD295_CLARE_neutral_ordinary_panes')


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def panes():
    for name, count in SOURCES.items():
        source = bpy.data.objects[name]
        transform = source.matrix_world
        normal = transform.to_3x3().inverted().transposed()
        fronts = [face for face in source.data.polygons if (normal @ face.normal).normalized().dot(OUTWARD) > .998]
        assert len(fronts) == count and len(source.data.polygons) == 6 * count, (name, len(fronts), count)
        for face in fronts:
            points = tuple(transform @ source.data.vertices[index].co for index in face.vertices)
            outward = (normal @ face.normal).normalized()
            stations = [point.dot(RIGHT) for point in points]
            depths = [point.dot(outward) for point in points]
            assert len(points) == 4 and max(depths) - min(depths) < .00009 and abs(outward.z) < .0001
            assert -92 < min(stations) < max(stations) < -33 and 33 < points[0].dot(OUTWARD) < 36.4
            material = source.data.materials[face.material_index]
            shader = material.node_tree.nodes['Principled BSDF']
            assert shader.inputs['Transmission Weight'].default_value == 0 and shader.inputs['Alpha'].default_value == 1
            yield source, face, points, outward


def make_object(name, vertices, faces, materials):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    for material in materials:
        mesh.materials.append(material)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj['destinationCollection'] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def build_meshes(originals):
    glass = optical_material(PANE, (.092, .107, .111), .21, .46, OPACITY)
    lining = optical_material(RECESS + '_lining', (.029, .032, .034), .92)
    rear = optical_material(RECESS + '_dark', (.058, .062, .065), .89)
    warm = optical_material(RECESS + '_warm', (.199, .138, .059), .88)
    glass_vertices, glass_faces, recess_vertices, recess_faces, warm_backs = [], [], [], [], []
    for index, (source, _, points, outward) in enumerate(originals):
        start = len(glass_vertices)
        glass_vertices.extend(points)
        glass_faces.append(tuple(range(start, start + 4)))
        start = len(recess_vertices)
        recess_vertices.extend(point - outward * depth for depth in (.021, REAR_DEPTH) for point in points)
        recess_faces.append(tuple(range(start + 4, start + 8)))
        for edge in range(4):
            next_edge = (edge + 1) % 4
            recess_faces.append((start + edge, start + next_edge, start + 4 + next_edge, start + 4 + edge))
        centre = sum(points, Vector()) / 4
        if 'portal79' in source.name and centre.dot(RIGHT) < -88:
            warm_backs.append(index * 5)
    assert len(warm_backs) == 1
    pane = make_object(PANE, glass_vertices, glass_faces, (glass,))
    cavity = make_object(RECESS, recess_vertices, recess_faces, (lining, rear, warm))
    for index in range(0, len(recess_faces), 5):
        cavity.data.polygons[index].material_index = 2 if index in warm_backs else 1
    layer_names = sorted({layer.name for source, _, _, _ in originals for layer in source.data.uv_layers})
    for name in layer_names:
        target = pane.data.uv_layers.new(name=name)
        target.active_render = any(source.data.uv_layers[name].active_render
                                   for source, _, _, _ in originals if name in source.data.uv_layers)
        for face, (source, original, _, _) in zip(pane.data.polygons, originals):
            if name in source.data.uv_layers:
                layer = source.data.uv_layers[name]
                for dst, src in zip(face.loop_indices, original.loop_indices):
                    target.data[dst].uv = layer.data[src].uv
    return pane, cavity


def visible_objects():
    return [obj for obj in bpy.data.collections[COLLECTION].all_objects if obj.type == 'MESH' and not obj.hide_render]


def visibility(improved):
    for name in (*SOURCES, PANE, RECESS):
        obj = bpy.data.objects[name]
        obj.hide_render = improved if name in SOURCES else not improved
        set_layer_hidden(obj, obj.hide_render)
    bpy.context.view_layer.update()


def verify_fit():
    pane, cavity = (bpy.data.objects[name] for name in (PANE, RECESS))
    assert all(bpy.data.objects[name].hide_render for name in SOURCES) and not pane.hide_render and not cavity.hide_render
    assert all(not bpy.data.objects[name].hide_render for name in PROTECTED)
    originals = list(panes())
    assert len(pane.data.polygons) == len(originals) and len(cavity.data.polygons) == len(originals) * 5
    front_tree, front_names = object_tree(visible_objects())
    depth_tree, depth_names = object_tree([obj for obj in visible_objects() if obj != pane])
    base_tree, base_names = object_tree([obj for obj in visible_objects() if obj not in (pane, cavity)])
    checked = 0
    for face, (source, original, points, outward) in zip(pane.data.polygons, originals):
        assert face.normal.dot(outward) > .9999
        assert all((pane.matrix_world @ pane.data.vertices[i].co - point).length < .00001
                   for i, point in zip(face.vertices, points))
        for layer in source.data.uv_layers:
            saved = pane.data.uv_layers[layer.name]
            assert all((saved.data[dst].uv - layer.data[src].uv).length < .000001
                       for dst, src in zip(face.loop_indices, original.loop_indices))
        centre = sum(points, Vector()) / 4
        right = UP.cross(outward).normalized()
        width = max(point.dot(right) for point in points) - min(point.dot(right) for point in points)
        height = max(point.z for point in points) - min(point.z for point in points)
        passed = 0
        for x, z in ((-.28, -.29), (-.26, .17), (-.12, .35), (.12, -.19), (.27, .23), (.29, -.35)):
            point = centre + right * width * x + UP * height * z
            _, _, slot, distance = front_tree.ray_cast(point + outward * .65, -outward, 1.)
            if slot is None or front_names[slot] != PANE:
                continue
            assert abs(distance - .65) < .0001
            _, _, original_slot, distance = base_tree.ray_cast(point - outward * .005, -outward, REAR_DEPTH - .0051)
            assert original_slot is None, (source.name, face.index, base_names[original_slot], distance)
            _, _, depth_slot, distance = depth_tree.ray_cast(point - outward * .005, -outward, .5)
            assert depth_slot is not None and depth_names[depth_slot] == RECESS, (source.name, face.index)
            assert abs(distance - (REAR_DEPTH - .005)) < .0001
            passed += 1
        assert passed >= 2, (source.name, original.index, passed)
        checked += passed
    delta = triangles(pane) + triangles(cavity) - sum(triangles(bpy.data.objects[name]) for name in SOURCES)
    assert delta == 0
    return {'streetPanes': len(originals), 'frontAndDepthProbePairs': checked,
            'recessDepthMetres': REAR_DEPTH, 'estimatedWebOpacity': OPACITY,
            'netTriangles': delta, 'newImages': 0}


def camera_pose():
    return (-RIGHT * 91 + OUTWARD * 68 + UP * 10.2,
            -RIGHT * 70 + OUTWARD * 35 + UP * 9.4)


def gallery_camera():
    location, focus = camera_pose()
    return {'position':[location.x, location.z, -location.y],
            'target':[focus.x, focus.z, -focus.y], 'fov':FIELD_OF_VIEW}


def photographs():
    registry = PHOTO_SET / 'sources.json'
    refs = [entry for entry in read(registry)['references'] if entry['file'] in (
            'old-houghton-2026-09-21-2848860537-preview.jpg', 'old-houghton-2026-09-21-2848859977-preview.jpg')]
    assert len(refs) == 2 and all(sha(PHOTO_SET / ref['file']) == ref['sha256'] for ref in refs)
    handbook = {'publication':'2026/27 handbook, PDF created 8 October 2026', 'captureDate':None,
                'url':'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=32',
                'scope':'Entrance photograph identifies three distinct blue window bays, recess shadows and reflection.'}
    paths = [registry, HANDBOOK, *(PHOTO_SET / ref['file'] for ref in refs)]
    return [handbook, *refs], {str(path.relative_to(ROOT)):sha(path) for path in paths}


def build():
    open_base()
    OUT.mkdir(parents=True, exist_ok=True)
    references, hashes = photographs()
    additions = build_meshes(list(panes()))
    visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(additions), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version':319, 'building':'OLD', 'baselineSha256':BASE_SHA, 'destinationCollection':COLLECTION,
        'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in additions], 'archivedObjects':list(SOURCES), 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in additions},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in additions},
        'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in additions for mat in obj.data.materials},
        'sourceHashes':hashes, 'photographs':references, 'fit':fit, 'camera':gallery_camera(),
        'scope':'Recessed translucent glass in 84 ordinary blue-framed windows along Houghton Street.',
        'limitations':['Glass tint, opacity and 0.28 m recess depth are visual estimates.',
                       'Window recesses terminate in shade surfaces; the warmer left entrance-side opening follows September 2026 photography. No room geometry is inferred.'],
        'gallerySuggestions':[{'code':'OLD', 'name':'old-houghton-glazing', 'label':'Houghton Street窗框与内收玻璃', 'view':gallery_camera()}],
    })
    print('OLD319_GLAZING_BUILT', fit, flush=True)


def verify_web_export(pane):
    """Run the production material mapping in isolation and inspect glTF output."""
    exporter = ROOT / 'web/tools/export_scene.py'
    selected = [node for node in ast.parse(exporter.read_text()).body if isinstance(node, ast.FunctionDef)
                and node.name in ('web_material', 'surface_descriptor')]
    assert len(selected) == 2
    namespace = {'bpy':bpy, 're':re, 'material_cache':{}, 'full_detail':True}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(exporter), 'exec'), namespace)
    web = namespace['web_material'](pane.data.materials[0])
    scene = bpy.data.scenes.new('OLD319_WEB_PROBE')
    probe = pane.copy()
    probe.data = pane.data.copy()
    probe.data.materials[0] = web
    scene.collection.objects.link(probe)
    saved_scene = bpy.context.window.scene
    bpy.context.window.scene = scene
    with TemporaryDirectory(dir=OUT) as folder:
        file = Path(folder) / 'glass.glb'
        bpy.ops.export_scene.gltf(filepath=str(file), export_format='GLB', use_active_scene=True, export_extras=True)
        raw = file.read_bytes()
        size = struct.unpack_from('<I', raw, 12)[0]
        gltf = json.loads(raw[20:20 + size])
    material, = gltf['materials']
    assert material['alphaMode'] == 'BLEND' and abs(material['pbrMetallicRoughness']['baseColorFactor'][3] - OPACITY) < .000001
    assert material['extras']['webClosedGlazing'] and material['extras']['webSurfaceRole'] == 'glazing'
    assert not gltf.get('images') and 'KHR_materials_transmission' not in gltf.get('extensionsUsed', [])
    bpy.context.window.scene = saved_scene
    return {'alphaMode':'BLEND', 'opacity':OPACITY, 'frontFaceOnly':True, 'embeddedImages':0,
            'realTimeTransmissionExtension':False}


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    snapshots = {name:object_fingerprint(bpy.data.objects[name]) for name in (*SOURCES, *PROTECTED)}
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == {PANE, RECESS}
        loaded.objects = [PANE, RECESS]
    collection = bpy.data.collections[COLLECTION]
    for obj in loaded.objects:
        collection.objects.link(obj)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(obj) == audit['addedFingerprints'][obj.name] for obj in loaded.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name, digest in audit['newMaterialGraphs'].items())
    visibility(True)
    assert verify_fit() == audit['fit']
    web = verify_web_export(bpy.data.objects[PANE])
    scene = review_scene(collection, {'frame':{'right':list(RIGHT), 'outward':list(OUTWARD)}})
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 960, 768
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = radians(FIELD_OF_VIEW)
    location, target = camera_pose()
    scene.camera.location = location
    scene.camera.rotation_euler = (target - location).to_track_quat('-Z', 'Y').to_euler()
    views = {}
    for name, improved in (('before', False), ('after', True)):
        visibility(improved)
        path = OUT / f'{name}-street-glazing.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in snapshots.items())
    audit['camera'] = gallery_camera()
    audit['gallerySuggestions'][0]['view'] = audit['camera']
    write(OUT / 'audit.json', audit)
    write(OUT / 'fresh-process-verification.json', {
        'status':'passed-old-houghton-glazing-reopen', 'freshBlenderProcess':True,
        'baselineSha256':BASE_SHA, 'componentSha256':sha(COMPONENT),
        'fit':audit['fit'], 'webExport':web, 'views':views,
    })
    print('OLD319_GLAZING_REOPENED', audit['fit'], web, flush=True)


if __name__ == '__main__':
    review() if COMPONENT.exists() else build()

"""Restore the photographed glazing at 9–10 Sheffield Street."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint
from refine_shf_exterior255 import ORIGIN, RIGHT, OUTSIDE
from review_old_houghton286 import review_scene

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v316-verified/LSE_campus_detailed_v316.blend'
BASE_SHA = '2c702213f299204bea2b1342744044f59a9a69fa3f1e6b68fbb38e73e478060f'
OUT = ROOT / 'result/blender/shf-glazing317'
COMPONENT = OUT / 'component.blend'
REFERENCES = ROOT / 'data/collections/shf-glazing317/sources.json'
COLLECTION = 'SHF_EXTERIOR'
SOURCE = 'SHF255_GLASS181_SHF_NEXT_GLAZING149_V50_window_glass_glass'
PANE = 'SHF317_neutral_glass'
RECESS = 'SHF317_window_recess'
UP = Vector((0, 0, 1))
RECESS_DEPTH = .28


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def facade_panes():
    """The front-most quad of each existing window is the retained glazing plane."""
    source = bpy.data.objects[SOURCE]
    normal = source.matrix_world.to_3x3().inverted().transposed()
    planes = []
    for face in source.data.polygons:
        if (normal @ face.normal).normalized().dot(OUTSIDE) > .99999:
            assert len(face.vertices) == 4
            corners = tuple(source.matrix_world @ source.data.vertices[index].co for index in face.vertices)
            width = [round((corner - ORIGIN).dot(RIGHT), 4) for corner in corners]
            depth = [round((corner - ORIGIN).dot(OUTSIDE), 4) for corner in corners]
            assert len(set(width)) == 2 and len(set(depth)) == 1, face.index
            assert 0 < min(width) < max(width) < 15.15 and abs(depth[0]) < .65, (width, depth)
            planes.append((face, corners))
    assert len(planes) == 17 and len(source.data.polygons) == len(planes) * 6
    assert len({(round((corners[0] - ORIGIN).dot(RIGHT), 3), round(corners[0].z, 3))
                for _, corners in planes}) == len(planes)
    return planes


def optical_material(name, color, roughness, transmission=0., opacity=1.):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.diffuse_color = (*color, opacity)
    shader = material.node_tree.nodes['Principled BSDF']
    for channel, value in {
        'Base Color': (*color, 1), 'Roughness': roughness, 'Metallic': 0,
        'Transmission Weight': transmission, 'Alpha': opacity,
    }.items():
        shader.inputs[channel].default_value = value
    if transmission:
        material['webOpacity'] = opacity
        # The saved panes are single front surfaces by construction.
        material['webClosedGlazing'] = True
        material.surface_render_method = 'DITHERED'
    return material


def mesh(name, vertices, faces, material):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.materials.append(material)
    data.update()
    obj = bpy.data.objects.new(name, data)
    obj['destinationCollection'] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def build_meshes(planes):
    glass = optical_material(PANE, (.248, .264, .262), .19, .46, .57)
    shadow = optical_material(RECESS, (.073, .074, .067), .91)
    upper = optical_material(RECESS + '_upper', (.209, .213, .201), .91)
    front, walls, faces, backs = [], [], [], []
    source = bpy.data.objects[SOURCE]
    for _, corners in planes:
        face_start = len(front)
        front.extend(corners)
        faces.append(tuple(range(face_start, face_start + 4)))
        start = len(walls)
        walls.extend(corner - OUTSIDE * depth for depth in (.018, RECESS_DEPTH) for corner in corners)
        backs.append(tuple(range(start + 4, start + 8)))
        for index in range(4):
            following = (index + 1) % 4
            backs.append((start + index, start + following, start + 4 + following, start + 4 + index))
    pane = mesh(PANE, front, faces, glass)
    cavity = mesh(RECESS, walls, backs, shadow)
    cavity.data.materials.append(upper)
    for index, (_, corners) in enumerate(planes):
        if min(corner.z for corner in corners) > 5.6:
            cavity.data.polygons[index * 5].material_index = 1
    for original in source.data.uv_layers:
        copied = pane.data.uv_layers.new(name=original.name)
        copied.active_render = original.active_render
        for saved, (old, _) in zip(pane.data.polygons, planes):
            for destination, before in zip(saved.loop_indices, old.loop_indices):
                copied.data[destination].uv = original.data[before].uv
    return pane, cavity


def object_tree(objects):
    vertices, faces, names = [], [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset + index for index in face.vertices) for face in obj.data.polygons)
        names.extend([obj.name] * len(obj.data.polygons))
    return BVHTree.FromPolygons(vertices, faces), names


def triangles(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def visible_objects():
    return [obj for obj in bpy.data.collections[COLLECTION].all_objects
            if obj.type == 'MESH' and not obj.hide_render]


def verify_fit():
    panes, cavity = (bpy.data.objects[name] for name in (PANE, RECESS))
    source = bpy.data.objects[SOURCE]
    assert source.hide_render and not panes.hide_render and not cavity.hide_render
    originals = facade_panes()
    assert len(panes.data.polygons) == len(originals) and len(cavity.data.polygons) == len(originals) * 5
    front_tree, front_names = object_tree(visible_objects())
    behind_tree, behind_names = object_tree([obj for obj in visible_objects() if obj != panes])
    checked = 0
    for face, (original, corners) in zip(panes.data.polygons, originals):
        assert all((pane - old).length < 1e-5
                   for pane, old in zip((panes.matrix_world @ panes.data.vertices[i].co for i in face.vertices), corners))
        assert face.normal.dot(OUTSIDE) > .99999
        for layer in source.data.uv_layers:
            copied = panes.data.uv_layers[layer.name]
            assert all((copied.data[dst].uv - layer.data[src].uv).length < 1e-6
                       for dst, src in zip(face.loop_indices, original.loop_indices))
        center = sum(corners, Vector((0, 0, 0))) / 4
        for horizontal, vertical in ((-.19, -.07), (.19, .09)):
            point = center + RIGHT * horizontal + UP * vertical
            _, _, front, distance = front_tree.ray_cast(point + OUTSIDE*.65, -OUTSIDE, 1.3)
            assert front is not None and front_names[front] == PANE, (face.index, front)
            assert abs(distance-.65) < 1e-4
            _, _, behind, distance = behind_tree.ray_cast(point - OUTSIDE*.005, -OUTSIDE, .5)
            assert behind is not None and behind_names[behind] == RECESS, (face.index, behind)
            assert abs(distance - (RECESS_DEPTH-.005)) < 1e-4
            checked += 1
    delta = triangles(panes) + triangles(cavity) - triangles(source)
    assert delta == 0
    return {'mainStreetPanes': len(originals), 'frontAndDepthProbePairs': checked,
            'recessDepthMetres': RECESS_DEPTH, 'netTriangles': delta, 'newImageMaps': 0}


def visibility(improved):
    for name, hidden in ((SOURCE, improved), (PANE, not improved), (RECESS, not improved)):
        obj = bpy.data.objects[name]
        obj.hide_render = hidden
        set_layer_hidden(obj, hidden)
    bpy.context.view_layer.update()


def camera_pose():
    focus = ORIGIN + RIGHT * 8.4 + UP * 6.2
    return focus + OUTSIDE * 18.5 + RIGHT * 3.2 + UP * 1.1, focus


def gallery_camera():
    pose = camera_pose()
    return {'position': [pose[0].x, pose[0].z, -pose[0].y],
            'target': [pose[1].x, pose[1].z, -pose[1].y], 'fov': 39}


def build():
    OUT.mkdir(exist_ok=True, parents=True)
    open_base()
    evidence = read(REFERENCES)
    source_paths = [REFERENCES, *(ROOT / row['path'] for row in evidence['references'])]
    additions = build_meshes(facade_panes())
    visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(additions), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version':317, 'building':'SHF', 'baselineSha256':BASE_SHA, 'destinationCollection':COLLECTION,
        'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in additions], 'archivedObjects':[SOURCE], 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in additions},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in additions},
        'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in additions for mat in obj.data.materials},
        'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in source_paths},
        'photographs':evidence['references'], 'scope':evidence['scope'], 'limitations':evidence['limitations'],
        'fit':fit, 'camera':gallery_camera(), 'gallerySuggestions':[
            {'code':'SHF', 'name':'shf-street-glazing', 'label':'Sheffield Street沿街窗与窗洞深度',
             'view':gallery_camera()},
        ],
    })
    print('SHF317_BUILT', fit, flush=True)


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    original = bpy.data.objects[SOURCE]
    before = object_fingerprint(original)
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == {PANE, RECESS}
        loaded.objects = [PANE, RECESS]
    col = bpy.data.collections[COLLECTION]
    for obj in loaded.objects:
        col.objects.link(obj)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(obj) == audit['addedFingerprints'][obj.name] for obj in loaded.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name,digest in audit['newMaterialGraphs'].items())
    scene = review_scene(col, {'frame':{'right':list(RIGHT), 'outward':list(OUTSIDE)}})
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 860, 720
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = .6806784
    location, target = camera_pose()
    scene.camera.location = location
    scene.camera.rotation_euler = (target - location).to_track_quat('-Z','Y').to_euler()
    views = {}
    for name, improved in (('before', False), ('after', True)):
        visibility(improved)
        path = OUT / f'{name}-street-glazing.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert verify_fit() == audit['fit'] and object_fingerprint(original) == before
    write(OUT / 'fresh-process-verification.json', {
        'status':'passed-shf-front-glazing-reopen', 'freshBlenderProcess':True,
        'baselineSha256':BASE_SHA, 'componentSha256':audit['componentSha256'],
        'fit':audit['fit'], 'views':views,
    })


if __name__ == '__main__':
    review() if COMPONENT.exists() else build()

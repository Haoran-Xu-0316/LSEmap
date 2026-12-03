"""Restore Pethick-Lawrence House's silver screen and recessed upper window."""

import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_pankhurst_fascia308 import texture_bytes
from refine_pel_exterior238 import AXIS, NORMAL, ORIGIN
from refine_portsmouth_exterior207 import material_fingerprint
from refine_shf_front_glazing317 import object_tree, optical_material, triangles
from review_old_houghton286 import review_scene

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v317-verified/LSE_campus_detailed_v317.blend'
BASE_SHA = '8ad88d34eec219d8848bee30780f89429494ef9a60d2d9636f669b58fceac707'
OUT = ROOT / 'result/blender/pethick-entrance318'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'PEL_EXTERIOR'
CHEEKS = 'PEL238_PEL_D5_entry61_box_cheek_silver'
SPANDRELS = 'PEL238_PEL_D5_entry61_box_spandrel_silver'
FASCIA = 'PEL238_PEL_D5_entry61_canopy_fascia_silver'
GLASS = 'PEL238_GLASS181_PEL_D5_entry61_upper_glass_glass'
SLOTS = 'PEL_D5_entry61_fascia_slots_dark'
ARCHIVED = (CHEEKS, SPANDRELS, FASCIA, GLASS, SLOTS)
SCREEN = 'PEL318_folded_screen_surround'
CANOPY = 'PEL318_screen_fascia'
PANE = 'PEL318_upper_entrance_glass'
RECESS = 'PEL318_upper_window_recess'
FINISH = 'PEL318_expanded_silver_screen'
IMAGE = 'PEL318_silver_screen_tile'
UV = 'PEL318_screen_metric'
UP = Vector((0, 0, 1))
PITCH_X, PITCH_Y = .065, .10
RECESS_DEPTH = .19
NEW_OBJECTS = (SCREEN, CANOPY, PANE, RECESS)
PROTECTED = (
    'PEL_D5_entry61_window_reveal_yellow',
    'PEL_D5_entry61_upper_mullion_dark',
    'PEL_D5_entry61_box_panel_seam_dark',
    'PEL257_yellow_canopy_lower_face',
    'PEL238_GLASS181_PEL_D5_entry61_revolving_glass',
    'PEL238_GLASS181_PEL_D5_entry61_back_glass_glass',
)
REFERENCES = [
    {'path': str((OUT / 'handbook-frontage.png').relative_to(ROOT)),
     'url': 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=36',
     'publication': '2026 edition, PDF created 8 October 2026', 'captureDate': None,
     'scope': 'Identifies PEL and shows the silver screen continuing across the window surround and canopy front, plus dark reflective upper glazing.'},
    {'path': 'data/建筑图片/PEL_Pethick-Lawrence House/01_建筑实拍/exteriors_lse_estate_023.jpg',
     'url': 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/Pethick-Lawrence-web.jpg',
     'captureDate': None,
     'scope': 'A second view confirms the silver return, continuous canopy finish and reflections in the yellow-framed window.'},
]


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def screen_material():
    raw = texture_bytes()
    with TemporaryDirectory(prefix='lse-pel-screen318-') as directory:
        path = Path(directory) / f'{IMAGE}.png'
        path.write_bytes(raw)
        image = bpy.data.images.load(str(path))
        image.name = IMAGE
        image.pack()
        image.filepath = f'//{path.name}'
    material = bpy.data.objects[CHEEKS].data.materials[0].copy()
    material.name = FINISH
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes.get('Principled BSDF')
    texture = nodes.new('ShaderNodeTexImage')
    texture.image = image
    texture.extension = 'REPEAT'
    texture.interpolation = 'Linear'
    uv_map = nodes.new('ShaderNodeUVMap')
    uv_map.uv_map = UV
    links.new(uv_map.outputs['UV'], texture.inputs['Vector'])
    links.new(texture.outputs['Color'], shader.inputs['Base Color'])
    material['webBaseColorMap'] = True
    material['webBaseColorUV'] = UV
    return material


def world_vertices(obj, face):
    return [obj.matrix_world @ obj.data.vertices[index].co for index in face.vertices]


def world_normal(obj, face):
    return (obj.matrix_world.to_3x3().inverted().transposed() @ face.normal).normalized()


def local(point):
    relative = point - ORIGIN
    return relative.dot(AXIS), relative.dot(NORMAL), point.z


def bounds(obj):
    points = [local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
    return tuple((min(values), max(values)) for values in zip(*points))


def screened_faces(obj):
    (low, high), (_, front), _ = bounds(obj)
    for face in obj.data.polygons:
        points = [local(point) for point in world_vertices(obj, face)]
        if all(abs(depth - front) < .0001 for _, depth, _ in points):
            yield face, AXIS
        elif any(all(abs(station - edge) < .0001 for station, _, _ in points) for edge in (low, high)):
            yield face, NORMAL


def finish_screen(obj, material):
    slot = len(obj.data.materials)
    obj.data.materials.append(material)
    layer = obj.data.uv_layers.new(name=UV)
    layer.active_render = True
    for face, horizontal in screened_faces(obj):
        face.material_index = slot
        for loop, vertex in zip(face.loop_indices, world_vertices(obj, face)):
            layer.data[loop].uv = ((vertex - ORIGIN).dot(horizontal) / PITCH_X,
                                   (vertex.z - 3.085) / PITCH_Y)


def recalculate_shell(obj):
    editable = bmesh.new()
    editable.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(editable, faces=list(editable.faces))
    assert all(edge.is_manifold for edge in editable.edges)
    assert editable.calc_volume(signed=True) > 0
    editable.to_mesh(obj.data)
    editable.free()
    obj.data.update()


def surround(material):
    """Replace overlapping left/right and top/bottom blocks with one closed ring."""
    original = bpy.data.objects[CHEEKS]
    (left, right), (back, front), (bottom, top) = bounds(original)
    (inner_left, inner_right), _, (inner_bottom, inner_top) = bounds(bpy.data.objects[GLASS])
    perimeter = [(left, bottom), (right, bottom), (right, top), (left, top)]
    opening = [(inner_left, inner_bottom), (inner_right, inner_bottom),
               (inner_right, inner_top), (inner_left, inner_top)]
    points = [ORIGIN + AXIS * station + NORMAL * depth + UP * height
              for depth in (back, front) for station, height in perimeter + opening]
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        faces.extend([(i, j, j + 4, i + 4), (i + 8, j + 8, j + 12, i + 12),
                      (i, j, j + 8, i + 8), (i + 4, j + 4, j + 12, i + 12)])
    obj = mesh(SCREEN, points, faces, original.data.materials[0])
    recalculate_shell(obj)
    finish_screen(obj, material)
    return obj


def canopy(material):
    original = bpy.data.objects[FASCIA]
    clone = original.copy()
    clone.data = original.data.copy()
    clone.name = clone.data.name = CANOPY
    clone['originalObject'] = original.name
    clone['webGeometrySource'] = geometry_policy_name(original)
    recalculate_shell(clone)
    finish_screen(clone, material)
    return clone


def front_face():
    source = bpy.data.objects[GLASS]
    face, = [face for face in source.data.polygons if world_normal(source, face).dot(NORMAL) > .999]
    assert len(face.vertices) == 4 and len(source.data.polygons) == 6
    return world_vertices(source, face)


def mesh(name, vertices, faces, material):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.materials.append(material)
    data.update()
    return bpy.data.objects.new(name, data)


def window():
    front = front_face()
    glass = optical_material(PANE, (.235, .266, .253), .145, .68, .59)
    dark = optical_material(RECESS, (.057, .063, .059), .89)
    pane = mesh(PANE, front, [(0, 1, 2, 3)], glass)
    walls = [point - NORMAL * depth for depth in (.018, RECESS_DEPTH) for point in front]
    side_faces = [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)]
    reveal = mesh(RECESS, walls, [(4, 5, 6, 7), *side_faces], dark)
    return pane, reveal


def attach(objects):
    for obj in objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        obj['destinationCollection'] = COLLECTION
    bpy.context.view_layer.update()


def apply_visibility(improved):
    for names, hide_render in ((ARCHIVED, improved), (NEW_OBJECTS, not improved)):
        for name in names:
            obj = bpy.data.objects[name]
            obj.hide_render = hide_render
            set_layer_hidden(obj, hide_render)
    bpy.context.view_layer.update()


def image_record():
    image = bpy.data.images[IMAGE]
    raw = bytes(image.packed_file.data)
    assert raw == texture_bytes() and tuple(image.size) == (64, 64)
    return {'name': IMAGE, 'size': list(image.size), 'bytes': len(raw),
            'sha256': hashlib.sha256(raw).hexdigest(), 'repeatMetres': [PITCH_X, PITCH_Y]}


def verify_fit():
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVED)
    assert all(not bpy.data.objects[name].hide_render for name in NEW_OBJECTS)
    screened = 0
    for name, original_name, expected_faces in ((SCREEN, CHEEKS, 6), (CANOPY, FASCIA, 3)):
        original, obj = (bpy.data.objects[object_name] for object_name in (original_name, name))
        assert all(abs(a - b) < .0001 for pair, old_pair in zip(bounds(obj), bounds(original))
                   for a, b in zip(pair, old_pair))
        selection = list(screened_faces(obj))
        assert len(selection) == expected_faces
        assert all(obj.data.materials[face.material_index].name == FINISH for face, _ in selection)
        for face, horizontal in selection:
            normal = world_normal(obj, face)
            assert normal.dot(NORMAL) > .999 if horizontal == AXIS else abs(normal.dot(AXIS)) > .999
            for loop, point in zip(face.loop_indices, world_vertices(obj, face)):
                target = Vector(((point - ORIGIN).dot(horizontal) / PITCH_X, (point.z - 3.085) / PITCH_Y))
                assert (obj.data.uv_layers[UV].data[loop].uv - target).length < .0001
        editable = bmesh.new()
        editable.from_mesh(obj.data)
        assert all(edge.is_manifold for edge in editable.edges) and editable.calc_volume(signed=True) > 0
        editable.free()
        screened += expected_faces
    pane, recess = (bpy.data.objects[name] for name in (PANE, RECESS))
    foot = front_face()
    assert world_vertices(pane, pane.data.polygons[0]) == foot
    assert pane.data.polygons[0].normal.dot(NORMAL) > .999
    assert pane.data.materials[0]['webOpacity'] == .59 and pane.data.materials[0]['webClosedGlazing']
    scene_meshes = [obj for obj in bpy.data.collections[COLLECTION].all_objects
                    if obj.type == 'MESH' and not obj.hide_render]
    opaque_meshes = [obj for obj in scene_meshes if obj != pane]
    first_hits, first_names = object_tree(scene_meshes)
    behind_hits, behind_names = object_tree(opaque_meshes)
    center = sum(foot, Vector()) / 4
    probes = 0
    for offset in (-.99, 0, .99):
        for height in (-.53, 0, .53):
            point = center + AXIS * offset + UP * height
            _, _, entry, distance = first_hits.ray_cast(point + NORMAL * .60, -NORMAL, .75)
            assert entry is not None and first_names[entry] == PANE, (offset, height, first_names[entry])
            assert abs(distance - .6) < .0001
            _, _, back, distance = behind_hits.ray_cast(point - NORMAL * .004, -NORMAL, .25)
            assert back is not None and behind_names[back] == RECESS, (offset, height, behind_names[back])
            assert abs(distance - (RECESS_DEPTH - .004)) < .0001
            probes += 1
    delta = sum(triangles(bpy.data.objects[name]) for name in NEW_OBJECTS)
    delta -= sum(triangles(bpy.data.objects[name]) for name in ARCHIVED)
    assert delta == -1456
    return {'screenedFaces': screened, 'windowProbePairs': probes, 'windowDepthMetres': RECESS_DEPTH,
            'netTriangles': delta, 'image': image_record()}


def gallery_camera():
    target = ORIGIN + AXIS * 3.44 + UP * 3.3
    position = target + NORMAL * 11 + AXIS * 3.0 - UP * 1
    return {'position': [position.x, position.z, -position.y],
            'target': [target.x, target.z, -target.y], 'fov': 43}


def build():
    open_base()
    material = screen_material()
    additions = [surround(material), canopy(material), *window()]
    attach(additions)
    apply_visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(additions), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 318, 'building': 'PEL', 'baselineSha256': BASE_SHA, 'destinationCollection': COLLECTION,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'addedObjects': [obj.name for obj in additions], 'archivedObjects': list(ARCHIVED), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in additions},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in additions},
        'newMaterialGraphs': {name: material_fingerprint(bpy.data.materials[name]) for name in (FINISH, PANE, RECESS)},
        'sourceHashes': {source['path']: sha(ROOT / source['path']) for source in REFERENCES},
        'photographs': REFERENCES,
        'scope': 'One silver expanded-metal surround replaces overlapping cheek and spandrel meshes within the original envelope. Canopy fascia receives the same screen finish. Upper yellow-framed window becomes single-surface tinted glazing with a shallow dark reveal.',
        'limitations': ['Screen pitch and reflectance, optical coefficients and reveal depth are estimated from photographs.',
                        'The 2026 handbook publication does not date the photograph. The compact generated texture contains no reference imagery.',
                        'Existing yellow trim, mullions, rotating door, floor layout and upper levels are outside the component.'],
        'fit': fit, 'camera': gallery_camera(),
    })
    print('PEL318_BUILT', fit, flush=True)


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    protected = {name: object_fingerprint(bpy.data.objects[name]) for name in (*ARCHIVED, *PROTECTED)}
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, loaded):
        assert set(source.objects) == set(NEW_OBJECTS)
        loaded.objects = list(NEW_OBJECTS)
    for obj in loaded.objects:
        for index, material in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material]
    attach(loaded.objects)
    assert all(object_fingerprint(obj) == audit['addedFingerprints'][obj.name] for obj in loaded.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name, digest in audit['newMaterialGraphs'].items())
    scene = review_scene(bpy.data.collections[COLLECTION], {'frame': {'right': list(AXIS), 'outward': list(NORMAL)}})
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x, scene.render.resolution_y = 960, 800
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = .7504916
    camera = gallery_camera()
    x, z, south = camera['position']
    focus_x, focus_z, focus_south = camera['target']
    position = Vector((x, -south, z))
    target = Vector((focus_x, -focus_south, focus_z))
    scene.camera.location = position
    scene.camera.rotation_euler = (target - position).to_track_quat('-Z', 'Y').to_euler()
    views = {}
    for name, improved in (('before', False), ('after', True)):
        apply_visibility(improved)
        path = OUT / f'{name}-entrance.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert verify_fit() == audit['fit']
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in protected.items())
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-pel-entrance-reopen', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
    })
    print('PEL318_REVIEWED', flush=True)


if __name__ == '__main__':
    review() if COMPONENT.exists() else build()

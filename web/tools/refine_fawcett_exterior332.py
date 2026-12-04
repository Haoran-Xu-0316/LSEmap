"""Restore Fawcett House's photographed roof forms and two glazing ribbons.

Open in Blender's Text Editor to build the component. The accepted campus is
read-only. The measured native parapet locates photo-estimated roof details.
"""

from collections import Counter
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint, sha, uv_sha

BASE = ROOT / 'result/blender/v331-verified/LSE_campus_detailed_v331.blend'
BASE_SHA = 'dd69c1944c63d05e1b025f5926c44fda635dae38afc9004f9768cb22ea8a2bf5'
OUT = ROOT / 'result/blender/fawcett-exterior332'
COMPONENT = OUT / 'component.blend'
REGISTRATION = ROOT / 'data/collections/fawcett-exterior332/registration.json'
COLLECTION = 'FAW_EXTERIOR'
PROOF_STATUS = 'passed-fawcett-exterior-reopen'
PREFIX = 'FAW332_'
ORIGINAL_GLASS = 'GLASS181_FAW_D3_recessed_window_bands'
ROOF = 'FAW_D3_flat_roof'
SECONDARY_FACETS = (0, 9)
STOREYS = 12


def read(path):
    return json.loads(path.read_bytes())


def write(path, details):
    path.write_text(json.dumps(details, ensure_ascii=False, indent=2) + '\n')


class RoofFrame:
    def __init__(self, measured):
        self.origin = Vector(measured['origin'])
        self.along = (Vector(measured['northEdgeEnd']) - self.origin).normalized()
        self.inward = Vector((self.along.y, -self.along.x, 0))
        reference = bpy.data.objects[ROOF]
        vertices = [reference.matrix_world @ vertex.co for vertex in reference.data.vertices]
        for target in (self.origin, Vector(measured['northEdgeEnd'])):
            assert min((present - target).length for present in vertices) < .0001
        self.surface = BVHTree.FromPolygons(vertices, [list(face.vertices) for face in reference.data.polygons])

    def world(self, u, v, height):
        return self.origin + u * self.along + v * self.inward + Vector((0, 0, height))

    def supports(self, point):
        hit, _, _, _ = self.surface.ray_cast(point + Vector((0, 0, 6)), Vector((0, 0, -1)), 12)
        return hit is not None and abs(hit.z - self.origin.z) < .0001


class RoofMeshes:
    """Combine the closed parts of each roof assembly in a single mesh."""

    def __init__(self, frame):
        self.frame = frame
        self.vertices, self.faces, self.finishes = [], [], []

    def prism(self, boundary, lower, upper, face, side=None):
        first = len(self.vertices)
        count = len(boundary)
        self.vertices.extend(self.frame.world(u, v, lower) for u, v in boundary)
        heights = [upper(u, v) for u, v in boundary] if callable(upper) else [upper] * count
        self.vertices.extend(self.frame.world(u, v, z) for (u, v), z in zip(boundary, heights))
        self.faces.extend((tuple(first + index for index in reversed(range(count))),
                           tuple(first + count + index for index in range(count))))
        self.finishes.extend((side or face, face))
        for index in range(count):
            next_index = (index + 1) % count
            self.faces.append((first + index, first + next_index, first + count + next_index,
                               first + count + index))
            self.finishes.append(side or face)

    def block(self, u0, u1, v0, v1, z0, z1, material):
        self.prism([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], z0, z1, material)

    def finish(self, title):
        name = PREFIX + title
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for finish in dict.fromkeys(self.finishes):
            mesh.materials.append(finish)
        for polygon, finish in zip(mesh.polygons, self.finishes, strict=True):
            polygon.material_index = list(mesh.materials).index(finish)
        editable = bmesh.new()
        editable.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(editable, faces=list(editable.faces))
        editable.to_mesh(mesh)
        editable.free()
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def new_finish(label, colour, roughness, metallic=0):
    material = bpy.data.materials.new(PREFIX + label)
    material.use_nodes = True
    material.diffuse_color = (*colour, 1)
    surface = material.node_tree.nodes.get('Principled BSDF')
    surface.inputs['Base Color'].default_value = material.diffuse_color
    surface.inputs['Roughness'].default_value = roughness
    surface.inputs['Metallic'].default_value = metallic
    return material


def roof_objects(frame, spec):
    slate = new_finish('dark_mineral_roof', (.072, .086, .083), .87)
    concrete = new_finish('warm_grey_core', (.38, .375, .341), .84)
    terrace = new_finish('service_roof_membrane', (.22, .205, .179), .92)
    trim = new_finish('dull_steel_capping', (.35, .367, .369), .55, .25)
    housing = new_finish('galvanised_plant_housing', (.43, .45, .45), .52, .28)
    dark = bpy.data.materials['FAW_D3_joint']

    roof = RoofMeshes(frame)
    roof.prism(spec['pitchOutline'], -.004, lambda _, v: .105 + (v - .54) * .323, slate, concrete)
    roof.block(-2.41, 13.76, 5.37, 5.44, 1.665, 1.734, trim)
    pitch = roof.finish('north_roof_pitch')

    service = RoofMeshes(frame)
    service.prism(spec['serviceDeck'], -.004, .132, terrace, concrete)
    service.block(-3.1, 11.94, 11.55, 11.67, .11, .40, concrete)
    service.block(-3.1, 11.94, 11.53, 11.69, .398, .43, trim)
    deck = service.finish('inset_service_deck')

    shaft = RoofMeshes(frame)
    outline = spec['eastHeadHouse']
    centre = tuple(sum(point[i] for point in outline) / len(outline) for i in range(2))
    eaves = [[c + (p - c) * 1.018 for p, c in zip(point, centre)] for point in outline]
    shaft.prism(outline, -.004, 2.23, concrete)
    shaft.prism(eaves, 2.214, 2.33, trim)
    core = shaft.finish('east_head_house')

    plant = RoofMeshes(frame)
    for u0, u1, station in ((-.45, 2.15, 7.27), (3.06, 5.62, 7.61)):
        plant.block(u0 - .15, u1 + .15, station - .13, station + 1.88, .126, .247, concrete)
        plant.block(u0, u1, station, station + 1.75, .24, 1.075, housing)
        for d in (station - .025, station + 1.72):
            for z in (.46, .58, .70, .82):
                plant.block(u0 + .11, u1 - .11, d, d + .065, z, z + .039, dark)
        for fraction in (.29, .72):
            centre_u = u0 + fraction * (u1 - u0)
            def vent_outline(radius):
                return [(centre_u + radius * math.cos(math.tau * i / 12),
                         station + .87 + radius * math.sin(math.tau * i / 12)) for i in range(12)]
            plant.prism(vent_outline(.437), 1.064, 1.113, trim)
            plant.prism(vent_outline(.363), 1.105, 1.123, dark)
    equipment = plant.finish('two_service_units')
    return [pitch, deck, core, equipment]


def is_selected_pane(polygon):
    bands = {index // 8 // STOREYS for index in polygon.vertices}
    assert len(bands) == 1
    return bands.pop() in SECONDARY_FACETS


def revised_glazing():
    source = bpy.data.objects[ORIGINAL_GLASS]
    assert len(source.data.vertices) == 8 * STOREYS * 12
    selected = [p for p in source.data.polygons if is_selected_pane(p)]
    glass = source.copy()
    glass.data = source.data.copy()
    glass.name = PREFIX + 'north_south_clear_glazing'
    glass.data.name = glass.name
    glass.parent = None
    glass.matrix_world = source.matrix_world
    glass['originalObject'] = source.name
    glass['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(glass)

    replacement = {}
    for index in sorted({face.material_index for face in selected}):
        old = source.data.materials[index]
        finish = old.copy()
        role = 'closed_clear_pane' if old.get('webClosedGlazing') else 'clear_pane'
        finish.name = PREFIX + role
        finish.diffuse_color = (.234, .268, .278, 1)
        surface = finish.node_tree.nodes.get('Principled BSDF')
        surface.inputs['Base Color'].default_value = finish.diffuse_color
        surface.inputs['Transmission Weight'].default_value = .67
        surface.inputs['Roughness'].default_value = .17
        finish['webOpacity'] = .64
        glass.data.materials.append(finish)
        replacement[index] = len(glass.data.materials) - 1
    for face in selected:
        glass.data.polygons[face.index].material_index = replacement[face.material_index]
    return glass


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def archive_glass():
    original = bpy.data.objects[ORIGINAL_GLASS]
    original.hide_render = True
    set_layer_hidden(original, True)


def verify_fit():
    """Confirm the added roofs sit on the existing wing and retained panes agree."""
    frame = RoofFrame(read(REGISTRATION)['registration'])
    wing = bpy.data.collections[COLLECTION]
    source = bpy.data.objects[ORIGINAL_GLASS]
    glass = wing.objects[PREFIX + 'north_south_clear_glazing']
    assert source.hide_render and not glass.hide_render
    assert source.matrix_world == glass.matrix_world
    assert uv_sha(source) == uv_sha(glass)
    assert len(source.data.vertices) == len(glass.data.vertices)
    assert all(a.co == b.co for a, b in zip(source.data.vertices, glass.data.vertices))
    selected = set()
    for old, new in zip(source.data.polygons, glass.data.polygons, strict=True):
        assert tuple(old.vertices) == tuple(new.vertices)
        before, after = source.data.materials[old.material_index], glass.data.materials[new.material_index]
        if is_selected_pane(old):
            assert after.name.startswith(PREFIX)
            assert bool(before.get('webClosedGlazing')) == bool(after.get('webClosedGlazing'))
            assert abs(after['webOpacity'] - .64) < .000001
            selected.add(int(old.vertices[0]) // 8)
        else:
            assert before == after
    assert len(selected) == 24
    objects = [wing.objects[PREFIX + label] for label in
               ('north_roof_pitch', 'inset_service_deck', 'east_head_house', 'two_service_units')]
    triangles = 0
    vertices = 0
    for obj in objects:
        assert not obj.hide_render
        assert all(frame.supports(vertex.co) for vertex in obj.data.vertices), obj.name
        assert min(v.co.z for v in obj.data.vertices) >= frame.origin.z - .006
        edges = Counter(edge for polygon in obj.data.polygons for edge in polygon.edge_keys)
        assert set(edges.values()) == {2}, obj.name
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
        vertices += len(obj.data.vertices)
    assert triangles < 920
    return {'recolouredRibbonCells': len(selected), 'originalGlazingCells': 144,
            'retainedGlazingCells': 144 - len(selected), 'roofMeshes': len(objects),
            'newRoofTriangles': triangles, 'projectedOnOriginalRoof': vertices,
            'geometryAndUVsPreserved': True, 'imageTexturesAdded': 0}


CAMERAS = (
    ('fawcett-south-roof-and-ribbon', '南侧窗带与屋顶服务平台', (104, -126, 69), (87.8, -86.5, 35.5), 36),
    ('fawcett-north-roof-line', '北侧屋脊与屋面机房', (99, -48, 68), (88.8, -86.1, 43.9), 38),
)


def gallery():
    def web(point):
        return [point[0], point[2], -point[1]]
    return [{'code': 'FAW', 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in CAMERAS]


def build():
    assert not COMPONENT.exists()
    open_baseline()
    registration = read(REGISTRATION)
    references = [item for item in registration['references'] if 'path' in item]
    for item in references:
        assert sha(ROOT / item['path']) == item['sha256']
    previous_materials = set(bpy.data.materials.keys())
    spec = registration['registration']
    glass = revised_glazing()
    objects = [glass, *roof_objects(RoofFrame(spec), spec)]
    archive_glass()
    bpy.context.view_layer.update()
    fit = verify_fit()
    materials = {material.name: material_fingerprint(material) for obj in objects
                 for material in obj.data.materials if material.name not in previous_materials}
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 332, 'building': 'FAW', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in objects],
        'archivedObjects': [ORIGINAL_GLASS], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': materials, 'addedImages': [],
        'webGeometrySources': {glass.name: glass['webGeometrySource']},
        'sourceHashes': {path.relative_to(ROOT).as_posix(): sha(path) for path in
                         [Path(__file__), REGISTRATION, *(ROOT / item['path'] for item in references)]},
        'sources': registration['references'], 'scope': registration['scope'],
        'limitations': registration['limitations'], 'gallerySuggestions': gallery(), 'fit': fit,
    })
    print('FAW332_ROOF_AND_RIBBONS_SAVED', fit, flush=True)


def review_scene():
    scene = bpy.data.scenes.new(PREFIX + 'review')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    world = bpy.data.worlds.new(PREFIX + 'daylight')
    world.use_nodes = True
    background = world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.72, .76, .83, 1)
    background.inputs['Strength'].default_value = .58
    scene.world = world
    camera = bpy.data.objects.new(PREFIX + 'camera', bpy.data.cameras.new(PREFIX + 'camera'))
    scene.collection.objects.link(camera)
    camera.data.sensor_fit = 'VERTICAL'
    scene.camera = camera
    light = bpy.data.objects.new(PREFIX + 'sun', bpy.data.lights.new(PREFIX + 'sun', 'SUN'))
    scene.collection.objects.link(light)
    light.data.energy, light.data.angle = 2.0, .15
    light.rotation_euler = Vector((.44, .33, -.85)).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 6, True
    scene.render.resolution_x, scene.render.resolution_y = 1080, 820
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    return scene


def render(scene, label, camera_index=0):
    _, _, eye, target, fov = CAMERAS[camera_index]
    scene.camera.location = eye
    scene.camera.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.angle_y = math.radians(fov)
    path = OUT / (label + '.png')
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return {path.relative_to(ROOT).as_posix(): sha(path)}


def review():
    open_baseline()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / name) == value for name, value in audit['sourceHashes'].items())
    baseline = {obj.name: (object_fingerprint(obj), obj.hide_render) for obj in bpy.context.scene.objects}
    original_images = set(bpy.data.images.keys())
    scene = review_scene()
    views = render(scene, 'before-fawcett-south')
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert set(available.objects) == set(audit['addedObjects'])
        incoming.objects = audit['addedObjects']
    for obj in incoming.objects:
        for slot, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    archive_glass()
    bpy.context.view_layer.update()
    assert verify_fit() == audit['fit']
    assert original_images == set(bpy.data.images.keys())
    assert all(material_fingerprint(bpy.data.materials[name]) == value
               for name, value in audit['newMaterialGraphs'].items())
    assert all((object_fingerprint(bpy.data.objects[name]), bpy.data.objects[name].hide_render)
               == (digest, hidden or name in audit['archivedObjects'])
               for name, (digest, hidden) in baseline.items())
    views.update(render(scene, 'after-fawcett-south'))
    views.update(render(scene, 'after-fawcett-north', 1))
    write(OUT / 'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'baselineCampusObjectsChecked': len(baseline), 'views': views,
        'gallerySuggestions': audit['gallerySuggestions'],
    })
    print('FAW332_INDEPENDENT_REVIEW_PASSED', audit['fit'], flush=True)


if __name__ == '__main__':
    build()

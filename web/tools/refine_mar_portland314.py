"""Rebuild the photographed north entrance inscription and façade finishes."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_mar_exterior174 import N, U, world
from refine_mar_frontage297 import REGISTRATION, frontage
from refine_old_exterior194 import shape_state
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v313-verified/LSE_campus_detailed_v313.blend'
BASE_SHA = '08789f72529ac0aa15c30ec30c7529959e65b9cffe9caf8cfd293243a0c2d8de'
OUT = ROOT / 'result/blender/mar-portland314'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/mar-portland314/sources.json'
COLLECTION = 'MAR_EXTERIOR'
PREFIX = 'MAR314_'
UP = Vector((0, 0, 1))
ENTRY_WALL = PREFIX + 'entrance_portland_stone_bay'
PODIUM = 'MAR174_north_podium_nonoverlapping_walls'
GROOVE_DEPTH = .014
STONE_BASE, STONE_TOP = 6.98, 12.78
PANELS = {
    'MAR188_north_walls': 'precast_panels',
    'MAR188_middle_walls': 'precast_panels',
    'MAR_north_screen_horizontal_edges': 'precast_panels',
    'MAR_FINISH258_upper_screen_shafts': 'precast_fins',
    'MAR_FINISH258_upper_screen_hammerheads': 'precast_fins',
    'MAR_FINISH258_north_lower_fins': 'precast_fins',
    PODIUM: 'portland_stone',
    'MAR217_retained_upper_MAR187_podium_window_surround': 'portland_stone',
    'MAR297_north_sloped_stone_head': 'portland_stone',
    'MAR297_north_cut_sills': 'portland_stone',
    'MAR297_north_fixed_glass_at_jambs': 'fixed_clear_glass',
    'MAR297_north_sloped_upper_glass': 'upper_clear_glass',
    'MAR297_north_swing_door_glass': 'door_clear_glass',
}
RETIRED = ('MAR_podium_formwork_joints', 'MAR_podium_tie_holes')
ARCHIVE = (*PANELS, *RETIRED)
# Three separate glyphs traced at low resolution from the existing brand mark.
# Coordinates use the lettering's own height; the stone panel sets its scale.
GLYPHS = (
    ((0, 0), (.264, 0), (.264, .110), (.106, .110), (.106, 1), (0, 1)),
    ((.356, 0), (.356, .110), (.392, .110), (.450, .125), (.500, .164), (.518, .210),
     (.521, .265), (.507, .324), (.475, .392), (.433, .466), (.389, .544), (.354, .620),
     (.333, .694), (.339, .792), (.366, .879), (.418, .939), (.479, .977), (.548, .997),
     (.611, 1), (.611, .891), (.578, .891), (.525, .882), (.476, .851), (.451, .805),
     (.443, .749), (.449, .694), (.470, .640), (.501, .578), (.553, .484), (.605, .394),
     (.635, .318), (.641, .242), (.626, .159), (.591, .090), (.539, .042), (.473, .011),
     (.405, 0)),
    ((.741, 0), (1.01, 0), (1.01, .110), (.847, .110), (.847, .450), (.999, .450),
     (.999, .566), (.847, .566), (.847, .891), (1.01, .891), (1.01, 1), (.741, 1)),
)
GLYPH_PROBES = ((.053, .45), (.389, .73), (.794, .45))
SHOTS = {
    'north': (world(11, 81, 25), world(-3, 18, 18), 45),
    'entry': (world(-3, 32, 4.5), world(-3.3, 17.8, 6.8), 49),
}


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def shader(material):
    return next(node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')


def finishes():
    def make(role, color, roughness, source=None):
        material = source.copy() if source else bpy.data.materials.new(PREFIX + role)
        material.name = PREFIX + role
        material.use_nodes = True
        node = shader(material)
        material.diffuse_color = (*color, 1)
        node.inputs['Base Color'].default_value = material.diffuse_color
        node.inputs['Roughness'].default_value = roughness
        return material

    materials = {
        'precast_panels': make('precast_panels', (.845, .831, .794), .77),
        'precast_fins': make('precast_fins', (.799, .786, .751), .77),
        'portland_stone': make('portland_stone', (.846, .817, .763), .87),
        'stone_recess': make('stone_recess', (.774, .747, .697), .92),
    }
    glazing = {'fixed_clear_glass': ((.855, .886, .869), .15),
               'upper_clear_glass': ((.88, .907, .888), .18),
               'door_clear_glass': ((.90, .926, .908), .16)}
    for name, role in PANELS.items():
        if role in glazing:
            color, roughness = glazing[role]
            materials[role] = make(role, color, roughness, bpy.data.objects[name].data.materials[0])
    return materials


def copy_panel(name, material):
    source = bpy.data.objects[name]
    assert not source.hide_render and not source.parent and len(source.data.materials) == 1
    assert len(source.users_collection) == 1
    panel = source.copy()
    panel.data = source.data.copy()
    panel.name = panel.data.name = PREFIX + name.removeprefix('MAR_')
    panel['originalObject'] = name
    panel['webGeometrySource'] = geometry_policy_name(source)
    if 'destinationCollection' in panel or source.users_collection[0].name != COLLECTION:
        panel['destinationCollection'] = COLLECTION
    panel.data.materials[0] = material
    bpy.data.collections[COLLECTION].objects.link(panel)
    return panel


def entrance_stone(stone, recess):
    (facet, _), _ = frontage()
    origin, right, normal = facet.world(.065, .016, 0), facet.axis, facet.outward
    # The bay stops just before the retained return of the first-floor loggia.
    width = facet.length * .42
    border = [Vector((0, STONE_BASE)), Vector((width, STONE_BASE)),
              Vector((width, STONE_TOP)), Vector((0, STONE_TOP))]

    def scale(x, z):
        return Vector((.87 + x * 1.69, 8.51 + z * 1.69))

    contours = [border, *[[scale(x, z) for x, z in glyph] for glyph in GLYPHS]]
    projected = []
    loops = []
    for contour in contours:
        signed_area = sum(a.cross(b) for a, b in zip(contour, contour[1:] + contour[:1]))
        if signed_area < 0:
            contour.reverse()
        loops.append(list(range(len(projected), len(projected) + len(contour))))
        projected.extend(contour)
    vertices, _, triangles, _, _, owners = delaunay_2d_cdt(projected, [], loops, 1, .00001)
    edge_users = {}
    points, faces, material_indices = [], [], []

    def add_face(corners, slot):
        faces.append(tuple(range(len(points), len(points) + len(corners))))
        points.extend(corners)
        material_indices.append(slot)

    def world_point(x, z, recessed):
        return origin + right * x + UP * z - normal * (GROOVE_DEPTH if recessed else 0)

    def place(index, recessed):
        return world_point(*vertices[index], recessed)

    glyphs = set()
    for triangle, face_owners in zip(triangles, owners):
        inside = next((owner for owner in face_owners if owner > 0), 0)
        assert 0 in face_owners, face_owners
        corners = [place(index, inside) for index in triangle]
        if (corners[1] - corners[0]).cross(corners[2] - corners[0]).dot(normal) < 0:
            triangle.reverse()
            corners.reverse()
        add_face(corners, int(bool(inside)))
        if inside:
            glyphs.add(inside)
            for a, b in zip(triangle, triangle[1:] + triangle[:1]):
                edge_users.setdefault(tuple(sorted((a, b))), []).append((a, b))

    for users in edge_users.values():
        if len(users) == 1:
            a, b = users[0]
            add_face((place(b, True), place(a, True), place(a, False), place(b, False)), 0)

    outer = [origin + right * x + UP * z for x, z in border]
    inner = [point - normal * .162 for point in outer]
    add_face(list(reversed(inner)), 0)
    for index in range(len(border)):
        following = (index + 1) % len(border)
        add_face((outer[following], outer[index], inner[index], inner[following]), 0)

    model = bpy.data.meshes.new(ENTRY_WALL)
    model.from_pydata(points, [], faces)
    model.materials.append(stone)
    model.materials.append(recess)
    for face, slot in zip(model.polygons, material_indices):
        face.material_index = slot
    model.update()
    panel = bpy.data.objects.new(ENTRY_WALL, model)
    bpy.data.collections[COLLECTION].objects.link(panel)
    assert glyphs == {1, 2, 3}, glyphs
    panel['inscriptionSamples'] = [tuple(world_point(*scale(x, z), True)) for x, z in GLYPH_PROBES]
    panel['inscriptionOutward'] = list(normal)
    return panel


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def verify_fit():
    collection = bpy.data.collections[COLLECTION]
    panels = [obj for obj in collection.objects if obj.name.startswith(PREFIX)]
    assert len(panels) == len(PANELS) + 1
    inscription = collection.objects[ENTRY_WALL]
    glazing_faces = 0
    for panel in panels:
        if panel == inscription:
            continue
        original = bpy.data.objects[panel['originalObject']]
        assert original.hide_render and not panel.hide_render and panel.matrix_world == original.matrix_world
        assert panel['webGeometrySource'] == geometry_policy_name(original)
        role = PANELS[original.name]
        assert panel.data.materials[0].name == PREFIX + role
        assert shape_state(panel) == shape_state(original), panel.name
        if role.endswith('_glass'):
            glazing_faces += len(panel.data.polygons)
            material, source = panel.data.materials[0], original.data.materials[0]
            assert material['webOpacity'] == source['webOpacity']
            for key in ('Alpha', 'Transmission Weight', 'IOR'):
                assert shader(material).inputs[key].default_value == shader(source).inputs[key].default_value
    for name in RETIRED:
        assert bpy.data.objects[name].hide_render

    def tree(obj):
        return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                   [list(face.vertices) for face in obj.data.polygons])

    after = tree(inscription)
    (facet, _), _ = frontage()
    normal = Vector(inscription['inscriptionOutward'])
    assert facet.outward.dot(normal) > .9999
    assert all(facet.measure(vertex.co)[2] >= STONE_BASE - .00005 for vertex in inscription.data.vertices)
    baseline = bpy.data.objects['MAR297_north_sloped_stone_head']
    assert abs(max((baseline.matrix_world @ vertex.co).z for vertex in baseline.data.vertices) - STONE_BASE) < .00005
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    depths = []
    for sample in (Vector(point) for point in inscription['inscriptionSamples']):
        origin = sample + normal * .18
        point, _, face, _ = after.ray_cast(origin, -normal, .2)
        assert point and (point - sample).length < .0001
        assert abs(.016 - facet.measure(point)[1] - GROOVE_DEPTH) < .0001
        camera = SHOTS['entry'][0]
        sightline = sample - camera
        visible, _, _, _, surface, _ = scene.ray_cast(graph, camera, sightline.normalized(), distance=sightline.length + .015)
        assert visible and surface.original == inscription, getattr(surface, 'name', None)
        assert inscription.data.polygons[face].material_index == 1
        depths.append(round(.016 - facet.measure(point)[1], 4))
    for obj in panels + [bpy.data.objects[name] for name in ARCHIVE]:
        obj.data.calc_loop_triangles()
    delta = sum(len(obj.data.loop_triangles) for obj in panels)
    delta -= sum(len(bpy.data.objects[name].data.loop_triangles) for name in ARCHIVE)
    assert delta < 350
    return {'revisedSurfaces': len(panels), 'glyphRecessesMetres': depths, 'netTriangles': delta,
            'reusedTransparentPaneGeometry': glazing_faces, 'newImageMaps': 0}


def build():
    assert not COMPONENT.exists()
    open_source()
    source = read(SOURCES)
    references = [SOURCES, REGISTRATION, *(ROOT / row['path'] for row in source['references'] if 'path' in row)]
    materials = finishes()
    objects = [copy_panel(name, materials[role]) for name, role in PANELS.items()]
    objects.append(entrance_stone(materials['portland_stone'], materials['stone_recess']))
    archive()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 314, 'building': 'MAR', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': list(ARCHIVE), 'changedObjects': [],
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in references},
        'photographs': source['references'], 'scope': source['scope'], 'limitations': source['limitations'],
        'newMaterialGraphs': {material.name: material_fingerprint(material) for material in materials.values()},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in objects if 'webGeometrySource' in obj},
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'fit': fit, 'camera': {name: {'position': [p.x, p.z, -p.y], 'target': [t.x, t.z, -t.y], 'fov': fov}
                               for name, (p, t, fov) in SHOTS.items()},
    })
    print('MAR314_PORTLAND_SAVED', fit, flush=True)


def review():
    open_source()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / name) == digest for name, digest in audit['sourceHashes'].items())
    collection = bpy.data.collections[COLLECTION]
    scene = review_scene(collection, {'frame': {'right': list(U), 'outward': list(N)}})
    scene.collection.children.link(bpy.data.collections['MAR_PUBLIC_INTERIOR_study'])
    scene.collection.objects.link(bpy.data.objects['SITE216_Expanded_flat_map_datum'])
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 760
    camera = scene.camera
    camera.data.type, camera.data.sensor_fit = 'PERSP', 'VERTICAL'
    lamp = next(obj for obj in scene.objects if obj.type == 'LIGHT')
    lamp.rotation_euler = (-N - U * .55 - UP * .95).to_track_quat('-Z', 'Y').to_euler()
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.76, .8, .85, 1)
    background.inputs['Strength'].default_value = .72

    def render(phase):
        views = {}
        for name, (position, target, fov) in SHOTS.items():
            camera.location = position
            camera.rotation_euler = (target - position).to_track_quat('-Z', 'Y').to_euler()
            camera.data.angle_y = math.radians(fov)
            path = OUT / f'{phase}-{name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
        return views

    before = render('before')
    with bpy.data.libraries.load(str(COMPONENT)) as (available, loaded):
        assert set(available.objects) == set(audit['addedObjects'])
        loaded.objects = audit['addedObjects']
    for obj in loaded.objects:
        collection.objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    archive()
    assert all(material_fingerprint(bpy.data.materials[name]) == value
               for name, value in audit['newMaterialGraphs'].items())
    assert verify_fit() == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-mar-portland-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': audit['fit'], 'views': before | render('after'),
    })


if __name__ == '__main__':
    build()

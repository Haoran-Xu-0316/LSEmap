"""Register CBG's square-side glazing and verify the retained red and orange fins."""

from collections import Counter
from math import atan2, radians
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import (
    discard_unused_component_materials, geometry_policy_name, object_fingerprint,
    set_layer_hidden, update_scene,
)
from refine_cbg_roof203 import frame
from refine_ground_orientation199 import closed_islands, signed_volume
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v325-verified/LSE_campus_detailed_v325.blend'
BASE_SHA = 'e5020d0741abba04ae8570ad29ac2e7816f6fbb67865858268a2a4124c8cab71'
OUT = BASE.parent.with_name('cbg-exterior326')
COMPONENT = OUT / 'component.blend'
COLLECTION = 'CBG_EXTERIOR'
PREFIX = 'CBG326_square_end_'
STEP = 25 / 6
TARGET_EDGE = 7
MAP = 'result/blender/cbg-georegistration202/rebuild-mapping.json'
WING = 'result/blender/cbg-teaching204/audit.json'
GLASS, MULLIONS, TRANSOMS = (
    'CBG284_teaching_closed_glazing',
    'CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_teaching_mullions',
    'CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_teaching_transoms',
)
ARCHIVE = dict(zip((GLASS, MULLIONS, TRANSOMS), (0., .05, .07), strict=True))
STRUCTURAL_COLUMNS = 'CBG203_WING_registered_teaching_columns'
FLOOR_BEAMS = 'CBG203_WING_registered_teaching_floor_beams'
ARCHIVED_OBJECTS = (*ARCHIVE, STRUCTURAL_COLUMNS, FLOOR_BEAMS)
COLOURED_BLADES = 'CBG287_L1_L2_courtyard_coloured_blades'
PROTECTED = (
    'CBG204_TEACHING_end_two_storey_HSS_X_braces',
    'CBG204_TEACHING_end_brace_cruciform_plates',
    'CBG204_TEACHING_end_brace_connection_plates',
    COLOURED_BLADES,
    'CBG287_L1_L2_courtyard_pale_blades',
    'CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_solar_blade_red_inner',
    'CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_solar_blade_orange_inner',
    'CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_solar_blade_neutral_outer',
)
REFERENCES = (
    ('data/collections/cbg-exterior326/lse-current-estate-cbg.jpg',
     'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate',
     'Current Estates image locates the braced teaching-wing end beside the tall square façade.'),
    ('data/collections/cbg_facade_contractor/photo-5.jpg',
     'https://www.dobler-metallbau.com/projekte/london-school-of-economics-london/?lang=en',
     'Front photograph resolves three glazed columns, upper transoms and charcoal floor bands below the X braces.'),
    ('data/collections/cbg_facade_contractor/photo-3.jpg',
     'https://www.dobler-metallbau.com/projekte/london-school-of-economics-london/?lang=en',
     'Oblique built detail shows neutral sky-reflecting glass, silver caps and the sash recess.'),
    ('data/collections/exteriors/images/cbg_rshp_020.jpg',
     'https://rshp.com/projects/education/lse-centre-building/',
     'Architect photography confirms the tower and shorter braced teaching wing meet at the LSE Square corner.'),
)


class BracedEnd:
    """World axes of the original teaching wing and the photographed short face."""

    def __init__(self):
        _, world = frame(read(ROOT / MAP))
        outline = read(ROOT / WING)['registeredWingPolygon']
        start, end = (world(Vector((*outline[n], 0))) for n in (TARGET_EDGE, TARGET_EDGE + 1))
        self.start = start
        self.length = (end - start).length
        self.along = (end - start).normalized()
        self.outward = Vector((-self.along.y, self.along.x, 0))
        # This side opens into the square, towards local x < -13.
        local, _ = frame(read(ROOT / MAP))
        assert local(start + self.outward).x < local(start).x
        self.angle = atan2(self.along.y, self.along.x)
        self.axes = (.35 * self.length, .66 * self.length)
        assert 10.59 < self.length < 10.61

    def point(self, station, depth, height):
        return self.start + self.along * station + self.outward * depth + Vector((0, 0, height))

    def local(self, point):
        offset = point - self.start
        return Vector((offset.dot(self.along), offset.dot(self.outward), point.z))

    def divisions(self):
        boundaries = (.096, *self.axes, self.length - .096)
        return tuple(zip(boundaries, boundaries[1:]))


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()


def target_fragments(obj, end):
    """Identify complete lower-face prisms by their registered depth and span."""
    original = obj.data
    bm = bmesh.new()
    bm.from_mesh(original)
    bm.faces.ensure_lookup_table()
    drop = set()
    count = 0
    for faces, sealed in closed_islands(bm):
        vertex_set = {v for face in faces for v in face.verts}
        coordinates = [end.local(obj.matrix_world @ v.co) for v in vertex_set]
        center = sum(coordinates, Vector()) / len(coordinates)
        if not (.12 < center.x < end.length - .12 and
                abs(center.y - ARCHIVE[obj.name]) < .018 and
                max(p.z for p in coordinates) < 3 * STEP + .004):
            continue
        assert sealed and len(faces) == 6 and len(vertex_set) == 8, (obj.name, center)
        drop.update(f.index for f in faces)
        count += 1
    bm.free()
    assert 7 <= count <= 22, (obj.name, count)
    return drop, count


def retained_faces(source, end):
    """Keep all faces outside the photographed lower end, including their UVs."""
    drop, _ = target_fragments(source, end)
    mesh = source.data
    faces = [face for face in mesh.polygons if face.index not in drop]
    used_indices = sorted({i for face in faces for i in face.vertices})
    remap = {old: new for new, old in enumerate(used_indices)}
    name = PREFIX + 'retained_' + ('glass' if source.name == GLASS else
                                  'mullions' if source.name == MULLIONS else 'transoms')
    result = bpy.data.meshes.new(name)
    result.from_pydata([mesh.vertices[i].co for i in used_indices], [],
                       [[remap[i] for i in face.vertices] for face in faces])
    for material in mesh.materials:
        result.materials.append(material)
    for face, retained in zip(faces, result.polygons, strict=True):
        retained.material_index = face.material_index
        retained.use_smooth = face.use_smooth
    for layer in mesh.uv_layers:
        uv = result.uv_layers.new(name=layer.name)
        for face, retained in zip(faces, result.polygons, strict=True):
            for before, after in zip(face.loop_indices, retained.loop_indices, strict=True):
                uv.data[after].uv = layer.data[before].uv
    obj = bpy.data.objects.new(name, result)
    obj.matrix_world = source.matrix_world
    obj['webGeometrySource'] = geometry_policy_name(source)
    obj['originalObject'] = source.name
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def face_records(obj, excluded=frozenset()):
    mesh = obj.data
    return Counter(
        (mesh.materials[f.material_index].name, f.use_smooth,
         tuple(tuple(mesh.vertices[i].co) for i in f.vertices),
         tuple(tuple(tuple(layer.data[i].uv) for i in f.loop_indices) for layer in mesh.uv_layers))
        for f in mesh.polygons if f.index not in excluded
    )


def lower_center_column(source, end):
    """Locate the v203 placeholder on the short face's centre axis."""
    vertices = {}
    for v in source.data.vertices:
        point = end.local(source.matrix_world @ v.co)
        if abs(point.x - end.length/2) < .25 and .096 < point.y < .524:
            vertices[v.index] = point.z
    assert len(vertices) == 8, vertices
    assert sum(height < .001 for height in vertices.values()) == 4
    assert sum(height > 24.999 for height in vertices.values()) == 4
    return {index for index, z in vertices.items() if z < .001}


def copy_assembly(source_name, name):
    source = bpy.data.objects[source_name]
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + name
    obj['webGeometrySource'] = geometry_policy_name(source)
    obj['originalObject'] = source_name
    bpy.data.collections[COLLECTION].objects.link(obj)
    return source, obj


def columns_without_lower_center(end):
    source, obj = copy_assembly(STRUCTURAL_COLUMNS, 'retained_side_and_upper_columns')
    inverse = obj.matrix_world.inverted()
    for i in lower_center_column(source, end):
        point = obj.matrix_world @ obj.data.vertices[i].co
        point.z = 3 * STEP
        obj.data.vertices[i].co = inverse @ point
    obj.data.update()
    return obj


def exposed_floor_bands(source, end):
    indices = []
    normal_matrix = source.matrix_world.inverted().transposed().to_3x3()
    for face in source.data.polygons:
        center = end.local(source.matrix_world @ face.center)
        normal = (normal_matrix @ face.normal).normalized()
        if (abs(center.x - end.length/2) < .02 and abs(center.y - .39) < .002 and
                -.02 < center.z < 3 * STEP and normal.dot(end.outward) > .999):
            indices.append(face.index)
    assert len(indices) == 3, indices
    return indices


def charcoal_beam_faces(end):
    source, obj = copy_assembly(FLOOR_BEAMS, 'retained_beams_with_charcoal_faces')
    obj.data.materials.append(bpy.data.objects[MULLIONS].data.materials[0])
    for index in exposed_floor_bands(source, end):
        obj.data.polygons[index].material_index = len(obj.data.materials) - 1
    return obj


def new_glazing(end):
    glass = bpy.data.objects[GLASS].data.materials[0].copy()
    glass.name = PREFIX + 'clear_glass'
    glass.diffuse_color = (.49, .54, .58, 1)
    shader = glass.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = glass.diffuse_color
    shader.inputs['Roughness'].default_value = .105
    glass['webOpacity'] = .34
    glass['webClosedGlazing'] = True
    geometry = RoomGeometry(bpy.data.collections[COLLECTION], PREFIX)
    geometry.materials.update(
        pane=glass,
        charcoal=bpy.data.objects[MULLIONS].data.materials[0],
        cap=bpy.data.materials['CBG_D_silver_aluminium.001'],
    )

    def box(family, key, station, depth, height, w, d, h):
        geometry.box(family, key, end.point(station, depth, height), (w, d, h), end.angle)

    for level in range(3):
        base = level * STEP
        head = (level + 1) * STEP
        transom = base + .76 * STEP
        for left, right in end.divisions():
            for lower, upper in ((base + .115, transom - .022), (transom + .022, head - .116)):
                box('vision_glass', 'pane', (left + right) / 2, 0., (lower + upper) / 2,
                    right - left - .058, .035, upper - lower)
        span = end.length - .192
        box('thermal_mullions', 'charcoal', end.length / 2, .046, transom, span, .09, .066)
        box('silver_sightline_caps', 'cap', end.length / 2, .101, transom, span, .024, .042)
        for station in end.axes:
            box('thermal_mullions', 'charcoal', station, .038, (head + base) / 2,
                .083, .105, STEP - .21)
            box('silver_sightline_caps', 'cap', station, .102, (head + base) / 2,
                .047, .023, STEP - .21)
        box('silver_sightline_caps', 'cap', end.length / 2, .401, base + .225,
            span, .026, .036)
    return geometry.finish(), glass


def square_shade_areas(source):
    """Measure the existing red-orange balance by surface area, not face count."""
    local, _ = frame(read(ROOT / MAP))
    slots = {i: key for i, mat in enumerate(source.data.materials)
             for key in ('red', 'orange') if key + '_powdercoat' in mat.name}
    bm = bmesh.new()
    bm.from_mesh(source.data)
    areas = Counter()
    for faces, _ in closed_islands(bm):
        vertices = {v for f in faces for v in f.verts}
        center = sum((local(source.matrix_world @ v.co) for v in vertices), Vector()) / len(vertices)
        if not (-42.15 < center.x < .12 and center.y < -.18):
            continue
        for face in faces:
            areas[slots[face.material_index]] += face.calc_area()
    bm.free()
    assert areas['red'] > areas['orange'] > 0, areas
    return {key: round(areas[key], 3) for key in ('red', 'orange')}


def visibility(active):
    for obj in bpy.data.collections[COLLECTION].objects:
        if obj.name.startswith(PREFIX):
            hidden = not active
        elif obj.name in ARCHIVED_OBJECTS:
            hidden = active
        else:
            continue
        obj.hide_render = hidden
        set_layer_hidden(obj, hidden)


def mesh_tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [tuple(f.vertices) for f in obj.data.polygons],
    )


def verify_fit():
    update_scene()
    end = BracedEnd()
    objects = bpy.data.objects
    selected = {}
    for source_name, ending in ((GLASS, 'glass'), (MULLIONS, 'mullions'), (TRANSOMS, 'transoms')):
        original, retained = objects[source_name], objects[PREFIX + 'retained_' + ending]
        removed, selected[ending] = target_fragments(original, end)
        assert original.hide_render and not retained.hide_render
        assert face_records(original, removed) == face_records(retained)
    windows = objects[PREFIX + 'vision_glass']
    assert objects[GLASS].data.materials[0]['webOpacity'] > windows.data.materials[0]['webOpacity']
    assert windows.data.materials[0]['webClosedGlazing'] is True
    bm = bmesh.new()
    bm.from_mesh(windows.data)
    shells = closed_islands(bm)
    assert len(shells) == 18 and all(closed and signed_volume(faces) > .01 for faces, closed in shells)
    bm.free()
    glazing = mesh_tree(windows)
    grid = mesh_tree(objects[PREFIX + 'silver_sightline_caps'])
    through_rays = 0
    for level in range(3):
        for left, right in end.divisions():
            for relative_height in (.42, .865):
                height = (level + relative_height) * STEP
                station = (left + right) / 2
                near, facing, _, _ = glazing.ray_cast(end.point(station, .45, height), -end.outward, .7)
                assert near and facing.dot(end.outward) > .999 and abs(end.local(near).y - .0175) < .00004
                far, facing, _, _ = glazing.ray_cast(near - end.outward*.001, -end.outward, .15)
                assert far and facing.dot(end.outward) < -.999 and abs(end.local(far).y + .0175) < .00004
                assert grid.ray_cast(end.point(station, .45, height), -end.outward, .7)[0] is None
                through_rays += 1
        for station in end.axes:
            assert grid.ray_cast(end.point(station, .25, (level + .42) * STEP), -end.outward, .18)[0]
        assert grid.ray_cast(end.point(end.length * .5, .25, (level + .76) * STEP), -end.outward, .18)[0]
    old_post, new_posts = (objects[name] for name in
                           (STRUCTURAL_COLUMNS, PREFIX + 'retained_side_and_upper_columns'))
    assert old_post.hide_render and not new_posts.hide_render
    altered = lower_center_column(old_post, end)
    assert all((new_posts.matrix_world @ new_posts.data.vertices[i].co).z == 3 * STEP
               for i in altered)
    assert all(tuple(a.co) == tuple(b.co) for a, b in zip(old_post.data.vertices, new_posts.data.vertices, strict=True)
               if a.index not in altered)
    column_tree = mesh_tree(new_posts)
    for height in (1.0, 4.7, 8.8):
        assert column_tree.ray_cast(end.point(end.length/2, .8, height), -end.outward, 1.1)[0] is None
    assert column_tree.ray_cast(end.point(end.length/2, .8, 17), -end.outward, 1.1)[0]
    old_beams, new_beams = (objects[name] for name in
                           (FLOOR_BEAMS, PREFIX + 'retained_beams_with_charcoal_faces'))
    band_faces = set(exposed_floor_bands(old_beams, end))
    charcoal = bpy.data.objects[MULLIONS].data.materials[0]
    assert old_beams.hide_render and not new_beams.hide_render
    assert face_records(old_beams, band_faces) == face_records(new_beams, band_faces)
    assert all(new_beams.data.materials[new_beams.data.polygons[i].material_index] == charcoal
               for i in band_faces)
    new = [obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX)]
    areas = square_shade_areas(objects[COLOURED_BLADES])
    for name in PROTECTED:
        assert not objects[name].hide_render, name
    assert sum(len(obj.data.polygons) for obj in new) - sum(len(objects[name].data.polygons) for name in ARCHIVED_OBJECTS) < 70
    return {
        'bracedEndWidthMetres': round(end.length, 4),
        'registeredStoreys': 3, 'columnsPerStorey': 3, 'smallerSourcePrisms': selected,
        'closedGlassPanels': len(shells), 'nearAndFarSurfaceChecks': through_rays * 2,
        'lowerCenterPostClearanceChecks': 3, 'charcoalBeamFaces': len(band_faces),
        'galleryGlassOpacity': float(windows.data.materials[0]['webOpacity']),
        'retainedSquareShadeColourAreaM2': areas,
        'redShareOfSquareShadeColour': round(areas['red'] / sum(areas.values()), 4),
        'addedImageTextures': 0,
    }


def gallery_view(end):
    target = end.point(end.length * .5, 0, 6.65)
    eye = end.point(end.length * .54, 14.6, 6.03)
    to_web = lambda p: [p.x, p.z, -p.y]
    return {'position': to_web(eye), 'target': to_web(target), 'fov': 49}


def build():
    open_baseline()
    end = BracedEnd()
    OUT.mkdir(parents=True, exist_ok=True)
    originals = {name: object_fingerprint(bpy.data.objects[name]) for name in (*ARCHIVED_OBJECTS, *PROTECTED)}
    objects = [retained_faces(bpy.data.objects[name], end) for name in ARCHIVE]
    new_objects, glass = new_glazing(end)
    objects += [*new_objects, columns_without_lower_center(end), charcoal_beam_faces(end)]
    visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 326, 'building': 'CBG', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in objects],
        'archivedObjects': list(ARCHIVED_OBJECTS), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'protectedFingerprints': originals,
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {glass.name: material_fingerprint(glass)},
        'sourceHashes': {path: sha(ROOT / path) for path in (MAP, WING, *(item[0] for item in REFERENCES))},
        'sources': [{'path': path, 'url': url, 'captureDate': None, 'observed': fact}
                    for path, url, fact in REFERENCES],
        'scope': 'Lower three storeys of the teaching-wing braced glazing at LSE Square.',
        'limitations': ['Photo-fit frame dimensions, transom positions and glass appearance. '
                        'Photo capture dates are unlisted. Retained axes are not an as-built measurement.',
                        'The surveyed image establishes the direction of the warm and neutral fin faces. '
                        'Red and orange material assignments follow the retained project palette.'],
        'fit': fit, 'gallerySuggestions': [{'code': 'CBG', 'name': 'cbg-square-braced-glazing',
                                           'label': 'Centre Building广场侧X撑与三列玻璃',
                                           'view': gallery_view(end)}],
    })
    print('CBG326_BUILT', fit, flush=True)


def review_scene(end):
    scene = bpy.data.scenes.new(PREFIX + 'review')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    world = bpy.data.worlds.new(PREFIX + 'daylight')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.64, .70, .82, 1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .67
    scene.world = world
    view = gallery_view(end)
    x, z, north = view['position']
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    camera.location = (x, -north, z)
    x, z, north = view['target']
    target = Vector((x, -north, z))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.angle_y = radians(view['fov'])
    scene.camera = camera
    sun = bpy.data.objects.new(PREFIX + 'review_sun', bpy.data.lights.new(PREFIX + 'review_sun', 'SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy = 2.1
    sun.data.angle = .11
    sun.rotation_euler = (target - end.point(end.length*.19, 12, 13)).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x, scene.render.resolution_y = 896, 896
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    return scene


def review():
    open_baseline()
    audit = read(OUT / 'audit.json')
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    original_materials = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, loaded):
        assert set(source.objects) == set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        for slot, material in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[material]
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    discard_unused_component_materials(original_materials, audit)
    assert all(material_fingerprint(bpy.data.materials[name]) == checksum
               for name, checksum in audit['newMaterialGraphs'].items())
    visibility(True)
    assert all(object_fingerprint(bpy.data.objects[name]) == checksum
               for name, checksum in audit['protectedFingerprints'].items())
    assert verify_fit() == audit['fit']

    scene = review_scene(BracedEnd())
    views = {}
    for state in ('before', 'after'):
        visibility(state == 'after')
        path = OUT / f'{state}-square-braced-glazing.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-cbg-square-glazing-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': audit['fit'], 'views': views,
    })
    print('CBG326_INDEPENDENT_REOPEN_VERIFIED', audit['fit'], flush=True)


if __name__ == '__main__':
    build()

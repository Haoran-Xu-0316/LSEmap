"""Continue Sheffield Street's documented frontage paving beside the white shop."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene


BASE = ROOT / 'result/blender/v314-verified/LSE_campus_detailed_v314.blend'
BASE_SHA = 'd59ac33ac86e345603f038c6ccd26290d3c06a9795e2a4c2b73cc1453638c01a'
OUT = ROOT / 'result/blender/sheffield-realm315'
COMPONENT = OUT / 'component.blend'
EVIDENCE = ROOT / 'data/collections/sheffield-realm315'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '00_SITE'
CAMPUS = '00_CAMPUS_COMPLETE'
SOURCE = 'SITE297_Sheffield_north_setts_and_retained_stone'
LOW_STONE = 'SITE211_Sheffield_Street_stone_courses'
LOW_JOINTS = 'SITE211_Sheffield_Street_joint_bed'
REPLACEMENT = 'SITE315_Sheffield_retained_Yorkstone_and_joint_bed'
FRONTAGE = 'SITE315_Sheffield_shop_clay_and_granite_edge'
GULLY = 'SITE315_Sheffield_shop_gully_grate'
CLAY = 'SITE297_Sheffield_red_clay_setts'
STONES = ('SITE_V47_edge_1.001', 'SITE_V47_edge_2.001')
IRON = 'SITE_V47_iron'
EXISTING_INSET = 'SITE297_Sheffield_north_clay_surface'
BEARINGS = 'SHEFFIELD262_painted_planter_shells_seats_and_root_clear_baseplates'
FOOTPRINT = 'way/23613992'
SURFACE_Z = .05
LOW_EDGE_Z = .028
END_TAPER = .65
START, END = .32, 14.82
WALL_GAP, CLAY_EDGE, BAND_EDGE = .28, 2.03, 2.31
DRAIN_BOUNDS = (11.94, 12.28, CLAY_EDGE, BAND_EDGE)
MIN_AREA = 1e-9
DOWN = Vector((0, 0, -1))


class Frontage:
    """Chainage and outward offset measured from the mapped shop frontage."""

    def __init__(self):
        footprint = next(row for row in read(SITE)['buildings'] if row['id'] == FOOTPRINT)
        assert footprint['code'] == 'SHF'
        ring = footprint['rings'][0]
        self.origin = Vector(ring[-1])
        self.along = Vector(ring[0]) - self.origin
        self.length = self.along.length
        assert 15.1 < self.length < 15.3
        self.along.normalize()
        self.outward = Vector((-self.along.y, self.along.x))

    def local(self, point):
        xy = Vector(point[:2]) - self.origin
        return self.along.dot(xy), self.outward.dot(xy), point[2]

    def world(self, u, v, height):
        xy = self.origin + self.along * u + self.outward * v
        return Vector((xy.x, xy.y, height))


class Surface:
    def __init__(self, name, materials):
        self.name = name
        self.materials = materials
        self.vertices, self.indices, self.faces, self.slots = [], {}, [], []

    def face(self, corners, material):
        face = []
        for point in map(tuple, corners):
            if point not in self.indices:
                self.indices[point] = len(self.vertices)
                self.vertices.append(point)
            index = self.indices[point]
            if index in face:
                index = len(self.vertices)
                self.vertices.append(point)
            face.append(index)
        self.faces.append(face)
        self.slots.append(material)

    def rectangle(self, frame, u0, u1, v0, v1, height, slot):
        self.face([frame.world(u, v, height) for u, v in
                   ((u0, v0), (u1, v0), (u1, v1), (u0, v1))], slot)

    def finish(self, uv_frame=None):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for material in self.materials:
            mesh.materials.append(bpy.data.materials[material])
        for face, slot in zip(mesh.polygons, self.slots, strict=True):
            face.material_index = slot
        if uv_frame:
            uv = mesh.uv_layers.new(name='MetricUV')
            for loop in mesh.loops:
                uv.data[loop.index].uv = uv_frame.local(mesh.vertices[loop.vertex_index].co)[:2]
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def cross2(a, b):
    return a[0] * b[1] - a[1] * b[0]


def area(polygon):
    return abs(sum(cross2(a, b) for a, b in zip(polygon, polygon[1:] + polygon[:1]))) * .5


def spatial_area(polygon):
    if len(polygon) < 3:
        return 0.0
    origin = Vector(polygon[0])
    vectors = [Vector(point) - origin for point in polygon[1:]]
    return sum(a.cross(b).length for a, b in zip(vectors, vectors[1:])) / 2


def split(polygon, dimension, limit, sign):
    """Split a planar triangle or convex fragment by one rectangle edge."""
    inside, outside = [], []
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        a_dist = (a[dimension] - limit) * sign
        b_dist = (b[dimension] - limit) * sign
        if a_dist >= 0:
            inside.append(a)
        if a_dist <= 0:
            outside.append(a)
        if (a_dist < 0 < b_dist) or (b_dist < 0 < a_dist):
            ratio = a_dist / (a_dist - b_dist)
            point = tuple(x + (y - x) * ratio for x, y in zip(a, b))
            inside.append(point)
            outside.append(point)
    return inside, outside


def cut_frontage(polygon):
    outside = []
    for dimension, limit, side in (
        (0, START, 1), (0, END, -1), (1, WALL_GAP, 1), (1, BAND_EDGE, -1),
    ):
        polygon, fragment = split(polygon, dimension, limit, side)
        if spatial_area(polygon) < MIN_AREA:
            return None, []
        if spatial_area(fragment) > MIN_AREA:
            outside.append(fragment)
    return polygon, outside


def paving_triangles(source, frame):
    points = [tuple(vertex.co) for vertex in source.data.vertices]
    local = [frame.local(point) for point in points]
    for face in source.data.polygons:
        corners = [points[index] for index in face.vertices]
        patch = None
        outside = []
        polygon = [local[index] for index in face.vertices]
        if (min(point[0] for point in polygon) < END and max(point[0] for point in polygon) > START
                and min(point[1] for point in polygon) < BAND_EDGE and max(point[1] for point in polygon) > WALL_GAP):
            patch, outside = cut_frontage(polygon)
        yield face, corners, patch, outside


def rebuild_surface(source, frame):
    assert source.matrix_world == Matrix.Identity(4) and not source.modifiers and not source.data.uv_layers
    assert all(len(face.vertices) == 3 for face in source.data.polygons)
    stone = Surface(REPLACEMENT, [material.name for material in source.data.materials])
    for face, corners, patch, outside in paving_triangles(source, frame):
        if patch is None:
            stone.face(corners, face.material_index)
            continue
        for fragment in outside:
            for index in range(1, len(fragment) - 1):
                triangle = [fragment[0], fragment[index], fragment[index+1]]
                if spatial_area(triangle) > MIN_AREA:
                    stone.face([frame.world(*point) for point in triangle], face.material_index)
    revised = stone.finish()
    revised['originalObject'] = SOURCE
    revised['webGeometrySource'] = source.get('webGeometrySource', SOURCE)
    return revised


def build_strip(frame, old_paving):
    strip = Surface(FRONTAGE, (CLAY, *STONES))
    low = tree(bpy.data.objects[LOW_STONE])
    joints = tree(bpy.data.objects[LOW_JOINTS])
    upper = tree(old_paving)

    def edge_height(station, offset):
        existing = ground_at((upper, low, joints), frame, station, offset)
        return max(LOW_EDGE_Z, min(existing.z, SURFACE_Z))

    def grade(offset):
        crossfall = min(1, max(0, (offset-.74) / (1.80-.74)))
        return LOW_EDGE_Z + (SURFACE_Z - LOW_EDGE_Z) * crossfall

    stations = (START, START+END_TAPER, END-END_TAPER, END)
    offsets = (WALL_GAP, .53, .74, .98, 1.22, 1.46, 1.68, 1.80, CLAY_EDGE)
    for s0, s1 in zip(stations, stations[1:]):
        for v0, v1 in zip(offsets, offsets[1:]):
            corners = []
            for station, offset in ((s0,v0), (s1,v0), (s1,v1), (s0,v1)):
                z = (edge_height(station, offset) if station in (START, END)
                     else grade(offset))
                corners.append(frame.world(station, offset, z))
            strip.face(corners[:3], 0)
            strip.face([corners[0], *corners[2:]], 0)
    drain_start, drain_end, inner, outer = DRAIN_BOUNDS
    for index, (first, last) in enumerate(((START, drain_start), (drain_end, END))):
        leads = math.ceil((last - first) / .8)
        for step in range(leads):
            a, b = first + (last-first)*step/leads, first + (last-first)*(step+1)/leads
            strip.rectangle(frame, a, b, inner, outer, SURFACE_Z, 1 + (step + index) % 2)
    return strip.finish(frame)


def build_gully(frame):
    drain = Surface(GULLY, (IRON,))
    u0, u1, v0, v1 = DRAIN_BOUNDS
    edge, bar = .021, .008
    drain.rectangle(frame, u0, u0+edge, v0, v1, SURFACE_Z, 0)
    drain.rectangle(frame, u1-edge, u1, v0, v1, SURFACE_Z, 0)
    drain.rectangle(frame, u0+edge, u1-edge, v0, v0+edge, SURFACE_Z, 0)
    drain.rectangle(frame, u0+edge, u1-edge, v1-edge, v1, SURFACE_Z, 0)
    # Continuous transverse rails. The longitudinal rails fit between them without coplanar overlaps.
    rows, columns = 6, 5
    depth = v1-v0-2*edge
    step = (u1-u0-2*edge)/rows
    for index in range(rows):
        row_start = u0+edge+step*index
        start = row_start if index == 0 else row_start+bar
        end = row_start+step
        if index:
            drain.rectangle(frame, row_start, start, v0+edge, v1-edge, SURFACE_Z, 0)
        for column in range(1, columns):
            across = v0+edge+column*depth/columns
            drain.rectangle(frame, start, end, across-bar/2, across+bar/2, SURFACE_Z, 0)
    drain.rectangle(frame, u0, u1, v0, v1, .043, 0)
    return drain.finish()


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in obj.data.vertices],
                               [tuple(face.vertices) for face in obj.data.polygons])


def height_at(tree, frame, u, v):
    return tree.ray_cast(frame.world(u, v, .24), DOWN, .29)[0]


def ground_at(layers, frame, u, v):
    return max((hit for layer in layers if (hit := height_at(layer, frame, u, v)) is not None),
               key=lambda point: point.z, default=None)


def verify_fit():
    frame = Frontage()
    source = bpy.data.objects[SOURCE]
    objects = [bpy.data.objects[name] for name in (REPLACEMENT, FRONTAGE, GULLY)]
    assert source.hide_render and all(not obj.hide_render for obj in objects)
    existing_clay = tree(bpy.data.objects[EXISTING_INSET])
    retained, inset, gully = map(tree, objects)
    old = tree(source)
    support = tuple(tree(bpy.data.objects[name]) for name in (LOW_STONE, LOW_JOINTS))
    current = tree(bpy.data.objects[BEARINGS])
    patched_area = 0.0
    original, exposed_faces = 0, 0
    polygons = iter(objects[0].data.polygons)
    for face, corners, patch, outside in paving_triangles(source, frame):
        if patch is None:
            match = next(polygons)
            assert match.material_index == face.material_index
            actual = [tuple(objects[0].data.vertices[i].co) for i in match.vertices]
            assert actual == corners, (face.index, match.index, corners, actual)
            original += 1
        else:
            if all(abs(point[2] - SURFACE_Z) < 1e-6 for point in corners):
                patched_area += area(patch)
            exposed_faces += 1
            for fragment in outside:
                for index in range(1, len(fragment)-1):
                    triangle = [fragment[0], fragment[index], fragment[index+1]]
                    if spatial_area(triangle) > MIN_AREA:
                        match = next(polygons)
                        assert match.material_index == face.material_index
                        actual = [objects[0].data.vertices[i].co for i in match.vertices]
                        assert all((point - frame.world(*expected)).length < .000015
                                   for point, expected in zip(actual, triangle, strict=True))
    assert next(polygons, None) is None
    full_patch = (END - START) * (BAND_EDGE - WALL_GAP)
    assert 13.8 < patched_area <= full_patch + .001, (patched_area, full_patch)
    for obj in objects[1:]:
        assert all(face.normal.z > .994 for face in obj.data.polygons)
    finish_probes, walking_probes, outside_probes, underlying_stone_probes = 0, 0, 0, 0
    for station in (START + .10 + index*.34 for index in range(43)):
        for outward in (.34, .65, 1.03, 1.61, 2.00, 2.18, 2.26):
            if DRAIN_BOUNDS[0]-.01 < station < DRAIN_BOUNDS[1]+.01 and outward > CLAY_EDGE:
                continue
            old_floor = ground_at((old, *support), frame, station, outward)
            new_floor = height_at(inset, frame, station, outward)
            assert old_floor is not None and .0209 <= old_floor.z <= SURFACE_Z + 1e-5, (station, outward, old_floor)
            assert new_floor is not None and LOW_EDGE_Z - 1e-5 <= new_floor.z <= SURFACE_Z + 1e-5
            assert height_at(retained, frame, station, outward) is None
            underlying = ground_at(support, frame, station, outward)
            if underlying is not None:
                assert new_floor.z - underlying.z > .003, (station, outward, underlying)
                underlying_stone_probes += 1
            assert height_at(existing_clay, frame, station, outward) is None
            assert height_at(current, frame, station, outward) is None
            finish_probes += 1
        # The flush clay and granite are part of the usable pavement. The
        # old tree seats remain outside this tested strip along the wall.
        for outward in (.42, .87, 1.32, 1.77, 2.22):
            before = ground_at((old, *support), frame, station, outward)
            after = height_at(inset, frame, station, outward)
            if after is None:
                after = height_at(gully, frame, station, outward)
            assert before is not None and after is not None, (station, outward, before, after)
            assert height_at(current, frame, station, outward) is None
            walking_probes += 1
        for outward in (.16, BAND_EDGE+.052):
            before, after = (height_at(layer, frame, station, outward) for layer in (old, retained))
            assert (before is None and after is None) or (before and after and abs(before.z-after.z)<1e-6)
            outside_probes += 1

    u0, u1, v0, v1 = DRAIN_BOUNDS
    metal = height_at(gully, frame, u0+.008, (v0+v1)/2)
    recess = height_at(gully, frame, u0+.027, v0+.030)
    assert metal is not None and abs(metal.z - SURFACE_Z) < 1e-5
    assert recess is not None and abs(recess.z - .043) < 1e-5
    assert height_at(inset, frame, (u0+u1)/2, (v0+v1)/2) is None
    for obj in (source, *objects):
        obj.data.calc_loop_triangles()
    delta = sum(len(obj.data.loop_triangles) for obj in objects) - len(source.data.loop_triangles)
    assert delta < 725
    return {
        'clayPavingM2': round((END-START)*(CLAY_EDGE-WALL_GAP), 3),
        'graniteEdgeLengthM': round(END - START, 3),
        'originalStoneTrianglesRetained': original,
        'clippedStoneTriangles': exposed_faces,
        'oldStoneSurfaceReplacedM2': round(patched_area, 4),
        'frontagePavingElevationRangeM': [LOW_EDGE_Z, SURFACE_Z],
        'endTransitionLengthM': END_TAPER,
        'flushPavingProbes': finish_probes,
        'lowerStoneSeparationProbes': underlying_stone_probes,
        'checkedClearWalkSectionWidthM': 1.8,
        'walkSectionProbes': walking_probes,
        'outsideEdgeProbes': outside_probes,
        'gullySizeM': [round(u1-u0, 3), round(v1-v0, 3)],
        'netTriangleDelta': delta,
        'newImageTextures': 0,
    }


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes[CAMPUS]
    bpy.context.preferences.filepaths.save_version = 0
    update_scene()


def archive_source():
    source = bpy.data.objects[SOURCE]
    source.hide_render = True
    set_layer_hidden(source, True)
    update_scene()


def view_record(frame):
    def web(point):
        return [round(point[0], 5), round(point[2], 5), round(-point[1], 5)]
    position = frame.world(16.2, 4.34, 4.8)
    target = frame.world(7.0, 2.14, .32)
    return {
        'position': web(position),
        'target': web(target),
        'fov': 48,
        'blenderPosition': list(position),
        'blenderTarget': list(target),
    }


def build():
    assert not COMPONENT.exists()
    open_source()
    frame = Frontage()
    refs = read(EVIDENCE/'sources.json')
    source_paths = [SITE, EVIDENCE/'sources.json']
    source_paths += [EVIDENCE/row['localPhoto'] for row in refs['sources'] if 'localPhoto' in row]
    source = bpy.data.objects[SOURCE]
    assert not source.hide_render and [folder.name for folder in source.users_collection] == [COLLECTION]
    previous = {obj: object_fingerprint(bpy.data.objects[obj]) for obj in (SOURCE, EXISTING_INSET, BEARINGS)}
    objects = [rebuild_surface(source, frame), build_strip(frame, source), build_gully(frame)]
    archive_source()
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == before for name, before in previous.items())
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    view = view_record(frame)
    write(OUT/'audit.json', {
        'version': 315, 'building': 'SITE', 'baselineSha256': BASE_SHA,
        'destinationCollection': COLLECTION, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT),
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [SOURCE], 'changedObjects': [],
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in source_paths},
        'scope': refs['scope'], 'limitations': refs['limitations'], 'sources': refs['sources'],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'webGeometrySources': {REPLACEMENT: objects[0]['webGeometrySource']},
        'protectedFingerprints': previous, 'fit': fit,
        'camera': view,
        'gallerySuggestions': [{'code': 'CAMPUS', 'name': 'sheffield-shop-frontage',
            'label': 'Sheffield Street店前红砖与约克石步道',
            'view': {key: view[key] for key in ('position', 'target', 'fov')}}],
    })
    print('SHEFFIELD315_SAVED', fit, flush=True)


def review_scene(view):
    scene = bpy.data.scenes.new('Sheffield Street paving comparison')
    for group in (COLLECTION, '03_PUBLIC_REALM', 'SHF_EXTERIOR', 'SAW_EXTERIOR', 'POR_EXTERIOR', 'OCS_EXTERIOR'):
        scene.collection.children.link(bpy.data.collections[group])
    scene.world = bpy.data.worlds.new('Sheffield Street clear sky')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.78, .81, .86, 1)
    background.inputs['Strength'].default_value = .81
    data = bpy.data.lights.new('Sheffield sun', 'SUN')
    data.energy, data.angle = 2.05, .14
    light = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(light)
    light.rotation_euler = Vector((-.41, .42, -.85)).to_track_quat('-Z', 'Y').to_euler()
    lens = bpy.data.cameras.new('Sheffield Street camera')
    camera = bpy.data.objects.new(lens.name, lens)
    scene.collection.objects.link(camera)
    camera.location = view['blenderPosition']
    camera.rotation_euler = (Vector(view['blenderTarget']) - camera.location).to_track_quat('-Z','Y').to_euler()
    lens.sensor_fit, lens.angle_y = 'VERTICAL', math.radians(view['fov'])
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1024, 768, 100
    return scene


def review():
    open_source()
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT/path) == digest for path, digest in audit['sourceHashes'].items())
    materials, images = set(bpy.data.materials.keys()), set(bpy.data.images.keys())
    scene = review_scene(audit['camera'])

    def render(phase):
        bpy.context.window.scene = scene
        path = OUT/f'{phase}-sheffield-shop-frontage.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return {str(path.relative_to(ROOT)): sha(path)}

    before = render('before')
    bpy.context.window.scene = bpy.data.scenes[CAMPUS]
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == set(audit['addedObjects'])
        loaded.objects = audit['addedObjects']
    for obj in loaded.objects:
        for index, material in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    for duplicate in set(bpy.data.materials.keys()) - materials:
        assert not bpy.data.materials[duplicate].users
        bpy.data.materials.remove(bpy.data.materials[duplicate])
    archive_source()
    assert set(bpy.data.images.keys()) == images and set(bpy.data.materials.keys()) == materials
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in audit['protectedFingerprints'].items())
    fit = verify_fit()
    assert fit == audit['fit'] and sha(BASE) == BASE_SHA
    views = before | render('after')
    assert len(set(views.values())) == len(views)
    write(OUT/'fresh-process-verification.json', {
        'status': 'passed-sheffield-realm-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': fit, 'views': views,
    })


if __name__ == '__main__':
    build()

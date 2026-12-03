"""Reconstruct the photographed Grange Court approach beside Centre Building."""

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
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_park_boundary211 import FenceBatch
from refine_sheffield_realm315 import review_scene, spatial_area, split


BASE = ROOT / 'result/blender/v315-verified/LSE_campus_detailed_v315.blend'
BASE_SHA = '1f05b23d1d3dabaab072ef579eb3578ca787f3467ad73e3cb39fb82d3f173a68'
OUT = ROOT / 'result/blender/clements-passage316'
COMPONENT = OUT / 'component.blend'
EVIDENCE = ROOT / 'data/collections/clements-passage316/sources.json'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '00_SITE'
SCENE = '00_CAMPUS_COMPLETE'
COURT = 'way/4075812'
STAIRS = 'way/4255477'
BODY = 'SITE217_mapped_footway_body'
EDGE = 'SITE217_mapped_footway_edge'
RETAINED = {BODY: 'SITE316_footway_outside_Grange_Court'}
STONE = 'SITE316_Grange_Court_paving_and_access_covers'
PLINTH = 'SITE316_Grange_Court_stone_plinth'
RAILING = 'SITE316_Grange_Court_iron_railing'
SLABS = 'SITE213_SITE_V47_slab_footway_courses'
FOUNDATION = 'Pale campus paving.002'
IRON = 'SITE_V47_iron'

START, END = 1.70, 16.80
WEST, EAST = -.95, 1.28
SURFACE_Z = .024
WALL_WIDTH, WALL_TOP = .34, .53
CAP_WIDTH, CAP_TOP, REAR = .42, .615, EAST + .38
RAIL_Y, RAIL_TOP, PITCH = EAST + .17, 1.91, .121
COVERS = ((3.42, .34, .18), (5.25, -.30, .23), (7.10, .17, .20), (9.85, .58, .18))
DOWN = Vector((0, 0, -1))
MIN_AREA = 1e-9


class CourtFrame:
    def __init__(self):
        site = read(SITE)
        roads = {row['id']: row for row in site['roads'] if row['id'] in (COURT, STAIRS)}
        path, steps = (roads[name]['geometry']['coordinates'] for name in (COURT, STAIRS))
        assert path[0] == steps[0] and roads[STAIRS]['properties']['highway'] == 'steps'
        self.origin = Vector((*path[0], 0))
        self.axis = Vector((*path[1], 0)) - self.origin
        assert 17.9 < self.axis.length < 18.0
        self.axis.normalize()
        self.right = Vector((self.axis.y, -self.axis.x, 0))

    def local(self, point):
        delta = Vector(point) - self.origin
        return (self.axis.dot(delta), self.right.dot(delta), point[2])

    def world(self, station, offset, height):
        return self.origin + station*self.axis + offset*self.right + Vector((0, 0, height))


class Surface:
    def __init__(self):
        self.points, self.faces, self.material_indices, self.uv = [], [], [], []

    def triangle(self, points, uvs, material):
        if (Vector(points[1])-Vector(points[0])).cross(Vector(points[2])-Vector(points[0])).z < 0:
            points, uvs = list(reversed(points)), list(reversed(uvs))
        start = len(self.points)
        self.points.extend(points)
        self.faces.append((start, start+1, start+2))
        self.material_indices.append(material)
        self.uv.extend(uvs)

    def finish(self, name, materials):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], self.faces)
        for material in materials:
            mesh.materials.append(bpy.data.materials[material])
        uv = mesh.uv_layers.new(name='MetricUV')
        for face, slot in zip(mesh.polygons, self.material_indices, strict=True):
            face.material_index = slot
        for loop in mesh.loops:
            uv.data[loop.index].uv = self.uv[loop.vertex_index]
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def clip(polygon):
    outside = []
    for dimension, boundary, side in ((0, START, 1), (0, END, -1), (1, WEST, 1), (1, REAR, -1)):
        polygon, removed = split(polygon, dimension, boundary, side)
        if spatial_area([point[:3] for point in removed]) > MIN_AREA:
            outside.append(removed)
    return polygon, outside


def retained_paving(source, frame):
    assert source.matrix_world == Matrix.Identity(4) and not source.modifiers
    surface = Surface()
    old_uv = source.data.uv_layers['MetricUV'].data
    vertices = [tuple(vertex.co) for vertex in source.data.vertices]
    local_points = [frame.local(point) for point in vertices]
    old_area, new_area, replaced_faces = 0.0, 0.0, 0
    for face in source.data.polygons:
        coordinates = [vertices[index] for index in face.vertices]
        uvs = [tuple(old_uv[index].uv) for index in face.loop_indices]
        uv_points = [local_points[index] + uv for index, uv in zip(face.vertices, uvs, strict=True)]
        assert len(coordinates) == 3 and all(abs(p[2] - SURFACE_Z) < 1e-6 for p in coordinates)
        if (min(p[0] for p in uv_points) >= END or max(p[0] for p in uv_points) <= START
                or min(p[1] for p in uv_points) >= REAR or max(p[1] for p in uv_points) <= WEST):
            surface.triangle(coordinates, uvs, face.material_index)
            continue
        inside, fragments = clip(uv_points)
        area = spatial_area([point[:3] for point in inside])
        if area <= MIN_AREA:
            surface.triangle(coordinates, uvs, face.material_index)
            continue
        old_area += area
        replaced_faces += 1
        for fragment in fragments:
            for index in range(1, len(fragment) - 1):
                points = [fragment[0], fragment[index], fragment[index+1]]
                xyz = [frame.world(*point[:3]) for point in points]
                if spatial_area(xyz) > MIN_AREA:
                    surface.triangle(xyz, [point[3:] for point in points], face.material_index)
                    new_area += spatial_area(xyz)
        new_area -= spatial_area(coordinates) - area
    assert .3 < old_area < 31 and abs(new_area) < .001, (source.name, old_area, new_area)
    result = surface.finish(RETAINED[source.name], list(source.data.materials.keys()))
    result['originalObject'] = source.name
    result['webGeometrySource'] = source.get('webGeometrySource', source.name)
    return result, (round(old_area, 5), replaced_faces)


def intervals(first, last, cut_points):
    stops = sorted({first, last, *cut_points})
    return zip(stops[:-1], stops[1:])


def court_paving(frame):
    surface = Surface()
    spans = [(station-side/2, station+side/2, offset-side/2, offset+side/2)
             for station, offset, side in COVERS]
    for a, b in intervals(START, END, (value for span in spans for value in span[:2])):
        active = next((span for span in spans if span[:2] == (a, b)), None)
        cuts = active[2:] if active else ()
        for c, d in intervals(WEST, EAST, cuts):
            material = int(active is not None and active[2:] == (c, d))
            corners = ((a, c), (b, c), (b, d), (a, d))
            for indices in ((0, 1, 2), (0, 2, 3)):
                face = [corners[i] for i in indices]
                points = [frame.world(s, v, SURFACE_Z) for s, v in face]
                uv = [(s*1.3, v*1.3) for s, v in face]
                surface.triangle(points, uv, material)
    return surface.finish(STONE, (SLABS, IRON))


def wall_and_rail(frame):
    wall, rail = FenceBatch(PLINTH), FenceBatch(RAILING)
    centre = (START + END) / 2
    length = END - START

    def box(batch, station, offset, size, lower):
        batch.box(frame.world(station, offset, lower + size[2]/2), size, frame.axis)

    wall_centre = EAST + WALL_WIDTH/2
    bottom = -.067
    box(wall, centre, wall_centre, (length, WALL_WIDTH, WALL_TOP-bottom), bottom)
    box(wall, centre, wall_centre, (length, CAP_WIDTH, CAP_TOP-WALL_TOP), WALL_TOP)
    for elevation in (.745, 1.824):
        box(rail, centre, RAIL_Y, (length, .032, .034), elevation)
    bays = math.ceil(length / 2.4)
    for index in range(bays + 1):
        s = START + .034 + (length-.068)*index/bays
        box(rail, s, RAIL_Y, (.066, .066, RAIL_TOP-CAP_TOP+.016), CAP_TOP-.008)
    pickets = 0
    for bay in range(bays):
        start = START + .034 + (length-.068)*bay/bays
        span = (length-.068)/bays
        count = round(span / PITCH)
        for i in range(1, count):
            box(rail, start+span*i/count, RAIL_Y, (.018, .018, 1.875-CAP_TOP+.007), CAP_TOP-.006)
            pickets += 1
    target = bpy.data.collections[COLLECTION]
    plinth = wall.finish(bpy.data.materials[FOUNDATION], target)
    railing = rail.finish(bpy.data.materials[IRON], target)
    railing['picketCount'] = pickets
    railing['railBayCount'] = bays
    return plinth, railing


def tree(obj, material_index=None):
    faces = [list(face.vertices) for face in obj.data.polygons
             if material_index is None or face.material_index == material_index]
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices], faces)


def verify_fit():
    frame = CourtFrame()
    source = [bpy.data.objects[old] for old in RETAINED]
    assert all(obj.hide_render for obj in source)
    retained = [bpy.data.objects[name] for name in RETAINED.values()]
    paving, wall, railing = (bpy.data.objects[name] for name in (STONE, PLINTH, RAILING))
    retained_trees = [tree(obj) for obj in (*retained, bpy.data.objects[EDGE])]
    paving_tree, wall_tree, rail_tree = (tree(obj) for obj in (paving, wall, railing))
    cover_tree = tree(paving, 1)
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    graph = bpy.context.evaluated_depsgraph_get()
    probes = 0
    for index in range(60):
        station = START + (index+.5)*(END-START)/60
        for offset in (WEST+.01, -.69, -.38, -.04, .32, .67, .96, EAST-.05):
            origin = frame.world(station, offset, 2.10)
            p = paving_tree.ray_cast(origin, DOWN)[0]
            assert p is not None and abs(p.z-SURFACE_Z) < .00004
            assert all(geometry.ray_cast(origin, DOWN)[0] is None for geometry in retained_trees)
            hit, point, _, _, obj, _ = scene.ray_cast(graph, origin, DOWN, distance=2.12)
            assert hit and obj.name == STONE and abs(point.z-SURFACE_Z) < .00004, (station, offset, obj.name if obj else None)
            probes += 1
        root = frame.world(station, RAIL_Y, 2.2)
        cut = wall_tree.ray_cast(root, DOWN)[0]
        assert cut is not None and abs(cut.z-CAP_TOP) < .00004
        support = wall_tree.ray_cast(frame.world(station, RAIL_Y, -.10), -DOWN)[0]
        assert support is not None and support.z < -.065
        # The rail and plinth join with a tolerance smaller than their footing penetration.
        assert rail_tree.ray_cast(frame.world(station, RAIL_Y, .79), DOWN)[0] is not None
    for station, offset, side in COVERS:
        origin = frame.world(station, offset, 1)
        assert abs(cover_tree.ray_cast(origin, DOWN)[0].z - SURFACE_Z) < 1e-6
        assert cover_tree.ray_cast(frame.world(station, offset + side/2 + .025, 1), DOWN)[0] is None
    for obj in (*source, *retained, paving, wall, railing):
        obj.data.calc_loop_triangles()
    delta = sum(len(obj.data.loop_triangles) for obj in (*retained, paving, wall, railing))
    delta -= sum(len(obj.data.loop_triangles) for obj in source)
    assert 1000 < delta < 2500
    return {'pavingLengthM': round(END-START, 2), 'pavingWidthM': round(EAST-WEST, 2),
            'maintainedClearWidthM': round(EAST-WEST-.06, 2), 'pavingAreaM2': round((END-START)*(EAST-WEST), 3),
            'pavementProbes': probes, 'plinthAnchoringProbes': 60, 'flushUtilityCovers': len(COVERS),
            'railingPickets': railing['picketCount'], 'railingBays': railing['railBayCount'],
            'netTriangleDelta': delta, 'newImageTextures': 0}


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes[SCENE]
    bpy.context.preferences.filepaths.save_version = 0


def archive():
    for name in RETAINED:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def camera(frame):
    position = frame.world(2.02, .20, 3.75)
    target = frame.world(10.15, .22, .75)
    def web(p):
        return [round(p.x, 5), round(p.z, 5), round(-p.y, 5)]
    return {'position': web(position), 'target':web(target), 'fov': 46,
            'blenderPosition': list(position), 'blenderTarget': list(target)}


def build():
    assert not COMPONENT.exists()
    open_source()
    frame = CourtFrame()
    refs = read(EVIDENCE)
    sources = [SITE, EVIDENCE] + [ROOT/row['local'] for row in refs['sources'] if 'local' in row]
    protected = {name: object_fingerprint(bpy.data.objects[name]) for name in (*RETAINED, EDGE)}
    footprints = {}
    objects = []
    for name in RETAINED:
        retained, trim = retained_paving(bpy.data.objects[name], frame)
        footprints[name] = {'trimmedAreaM2': trim[0], 'trimmedOriginalFaces': trim[1]}
        objects.append(retained)
    objects.extend((court_paving(frame), *wall_and_rail(frame)))
    archive()
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == before for name, before in protected.items())
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    view = camera(frame)
    write(OUT/'audit.json', {
        'version':316, 'building':'SITE', 'baselineSha256':BASE_SHA, 'destinationCollection':COLLECTION,
        'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in objects], 'archivedObjects':list(RETAINED), 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'webGeometrySources':{obj.name:obj['webGeometrySource'] for obj in objects if 'webGeometrySource' in obj},
        'protectedFingerprints': protected, 'trimmedExistingFootways':footprints, 'fit':fit, 'camera':view,
        'scope':refs['scope'], 'limitations':refs['limitations'], 'sources':refs['sources'],
        'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in sources},
        'gallerySuggestions':[{'code':'CBG', 'name':'grange-court-cbg', 'label':'Grange Court石板步道与铁栏',
                               'view':{key:view[key] for key in ('position', 'target', 'fov')}}],
    })
    print('GRANGE_COURT316_SAVED', fit, flush=True)


def review():
    open_source()
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT/path) == digest for path, digest in audit['sourceHashes'].items())
    original_materials, original_images = set(bpy.data.materials.keys()), set(bpy.data.images.keys())
    scene = review_scene(audit['camera'])
    for name in ('CBG_EXTERIOR', 'LRB_EXTERIOR', 'PAN_EXTERIOR', 'FAW_EXTERIOR'):
        scene.collection.children.link(bpy.data.collections[name])
    scene.render.resolution_x, scene.render.resolution_y = 960, 710

    def render(phase):
        bpy.context.window.scene = scene
        path = OUT/f'{phase}-grange-court.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return {str(path.relative_to(ROOT)):sha(path)}

    before = render('before')
    bpy.context.window.scene = bpy.data.scenes[SCENE]
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == set(audit['addedObjects'])
        loaded.objects = audit['addedObjects']
    for obj in loaded.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    for name in set(bpy.data.materials.keys()) - original_materials:
        duplicate = bpy.data.materials[name]
        assert not duplicate.users
        bpy.data.materials.remove(duplicate)
    archive()
    assert set(bpy.data.materials.keys()) == original_materials and set(bpy.data.images.keys()) == original_images
    for name, digest in audit['protectedFingerprints'].items():
        assert object_fingerprint(bpy.data.objects[name]) == digest
    fit = verify_fit()
    assert fit == audit['fit'] and sha(BASE) == BASE_SHA
    views = before | render('after')
    assert len(set(views.values())) == 2
    write(OUT/'fresh-process-verification.json', {
        'status':'passed-grange-court-passage-reopen', 'freshBlenderProcess':True, 'fit':fit, 'views':views,
        'baselineSha256':BASE_SHA, 'componentSha256':audit['componentSha256'],
    })


if __name__ == '__main__':
    build()

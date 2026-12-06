"""Join photographed flush paving at Portsmouth Street to the retained road grade."""
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v332-verified/LSE_campus_detailed_v332.blend'
BASE_SHA = 'c285dd08dbf9612f04c809f88a6cd2bd9f279dfecc261d98890725b0c4544179'
SITE = ROOT / 'result/blender/site_geometry.json'
SOURCE = ROOT / 'data/collections/portsmouth-walk333/sources.json'
OUT = ROOT / 'result/blender/portsmouth-crossing333'
COMPONENT = OUT / 'component.blend'
COLLECTION = '00_SITE'
PROOF_STATUS = 'passed-portsmouth-crossing-reopen'
PREFIX = 'SITE333_'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
STONE = 'SITE299_Portsmouth_paving_at_OCS_inlet'
JOIN = PREFIX + 'Portsmouth_flush_Yorkstone_threshold'
FLAT_PARTS = ('GROUND199_Road_Portsmouth Street', ROAD)
STONE_MATERIALS = ('SITE_V47_yorkstone_3.001', 'SITE_V47_yorkstone_4.001', 'SITE_V47_edge_1.001')
HALF_CLEARANCE = 3.
TILE_COUNT = 28
ROAD_GRADE = .024
UP = Vector((0, 0, 1))


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                               [poly.vertices[:] for poly in obj.data.polygons])


class Crossing:
    def __init__(self):
        road = next(way for way in read(SITE)['roads'] if way['id'] == 'way/148386203')
        assert road['properties']['name'] == 'Portsmouth Street'
        self.anchor, control = (Vector((*xy, 0)) for xy in road['geometry']['coordinates'][:2])
        self.along = (control - self.anchor).normalized()
        self.across = UP.cross(self.along)
        self.road, self.paving = (tree(bpy.data.objects[object_name]) for object_name in (ROAD, STONE))

    def world(self, station, offset, z=0):
        return self.anchor + self.along*station + self.across*offset + UP*z

    def surface(self, mesh, station, offset):
        hit, _, _, _ = mesh.ray_cast(self.world(station, offset, .24), -UP, .40)
        return hit.z if hit is not None else None

    def edge_station(self, offset):
        low, high = -1.04, -.62
        assert self.surface(self.paving, low, offset) is None, offset
        assert self.surface(self.paving, high, offset) is not None, offset
        for _ in range(20):
            mean = (low + high) / 2
            if self.surface(self.paving, mean, offset) is None:
                low = mean
            else:
                high = mean
        return (low + high) / 2

    def section(self, offset):
        edge = self.edge_station(offset)
        back = edge + .0009
        end = edge - .67
        assert abs(self.surface(self.road, end, offset) - ROAD_GRADE) < 1e-5
        top = self.surface(self.paving, back, offset)
        assert .039 < top < .052, (offset, top)
        intermediate = edge - .16
        z_half = ROAD_GRADE + (top - ROAD_GRADE) * (intermediate - end) / (back - end)
        return (self.world(end, offset, ROAD_GRADE), self.world(intermediate, offset, z_half),
                self.world(back, offset, top))


def sections(crossing):
    return [crossing.section(-HALF_CLEARANCE + k * 2 * HALF_CLEARANCE / TILE_COUNT)
            for k in range(TILE_COUNT + 1)]


def make_mesh(crossing):
    vertices = [point for section in sections(crossing) for point in section]
    faces, finishes = [], []
    for index in range(TILE_COUNT):
        for row in (0, 1):
            v = index * 3 + row
            faces.extend(((v, v+1, v+4), (v, v+4, v+3)))
            finish = 2 if row else int(index % 7 in (2, 4, 5))
            finishes.extend((finish, finish))
    mesh = bpy.data.meshes.new(JOIN)
    mesh.from_pydata(vertices, [], faces)
    for mat in STONE_MATERIALS:
        mesh.materials.append(bpy.data.materials[mat])
    mesh.update()
    assert all(face.normal.z > .996 for face in mesh.polygons)
    for face, material in zip(mesh.polygons, finishes, strict=True):
        face.material_index = material
    layer = mesh.uv_layers.new(name='PlanarWorldXY')
    for loop in mesh.loops:
        layer.data[loop.index].uv = vertices[loop.vertex_index].xy
    obj = bpy.data.objects.new(JOIN, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj['scope'] = 'Flush transition from the existing Lincoln’s Inn Fields asphalt to the Portsmouth Street Yorkstone.'
    return obj


def verify_fit():
    crossing = Crossing()
    obj = bpy.data.objects[JOIN]
    strip = tree(obj)
    assert tuple(mat.name for mat in obj.data.materials) == STONE_MATERIALS
    z_up, max_step, max_slope = 0., 0., 0.
    tests = 0
    for k in range(TILE_COUNT):
        offset = -HALF_CLEARANCE + (k+.5)*2*HALF_CLEARANCE/TILE_COUNT
        edge = crossing.edge_station(offset)
        positions = (edge-.705, edge-.665, edge-.49, edge-.245, edge-.071, edge+.012)
        survey = []
        for station in positions:
            heights = [crossing.surface(candidate, station, offset) for candidate in (crossing.road, crossing.paving, strip)]
            survey.append(max(grade for grade in heights if grade is not None))
        max_step = max(max_step, abs(survey[1] - survey[0]), abs(survey[-1] - survey[-2]))
        max_slope = max(max_slope, max(abs(right-left)/(b-a) for left, right, a, b in
                                      zip(survey, survey[1:], positions, positions[1:])))
        reach = survey[-1] - survey[0]
        z_up = max(z_up, reach)
        assert .014 <= reach <= .028 and all(a <= b+.002 for a, b in zip(survey, survey[1:])), (offset, survey)
        assert crossing.surface(strip, edge-.245, offset) > ROAD_GRADE + .007, offset
        assert crossing.surface(strip, edge+.039, offset) is None, offset
        tests += len(positions)
    for loop in obj.data.loops:
        assert (obj.data.uv_layers.active.data[loop.index].uv - obj.data.vertices[loop.vertex_index].co.xy).length < 1e-6
    assert max_step < .012 and max_slope < .10
    return {'usableSpanMetres': HALF_CLEARANCE*2, 'profiles': TILE_COUNT, 'surfaceProbes': tests,
            'maximumPriorRiseMetres': round(z_up,5), 'maximumNewProbeStepMetres': round(max_step,5),
            'maximumNewSampleSlope': round(max_slope,5), 'newTriangles': len(obj.data.polygons),
            'crossingMarkings': 0, 'textureAdditions': 0}


def gallery():
    crossing = Crossing()
    cameras = (('50L','portsmouth-flush-crossing', 'Portsmouth Street无标线路缘接驳',
               (-7.5, -2.05, 3.05), (2.1, .65, .27), 46),
               ('CAMPUS','portsmouth-lincoln-connection', 'Lincoln’s Inn Fields至Portsmouth Street步道',
                (-10.2, -1.25, 6.7), (5.5, 0., 1.25), 46))
    records = []
    for code, name, title, eye, target, fov in cameras:
        position, centre = crossing.world(*eye), crossing.world(*target)
        records.append({'code': code, 'name': name, 'label': title, 'context': True,
                        'view': {'position': [position.x, position.z, -position.y],
                                 'target': [centre.x, centre.z, -centre.y], 'fov': fov}})
    return records


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    evidence = read(SOURCE)
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    obj = make_mesh(Crossing())
    fit, views = verify_fit(), gallery()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {obj}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 333, 'building': 'SITE', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [JOIN], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {JOIN: object_fingerprint(obj)}, 'newMaterialGraphs': {},
        'replacementMaterialBindings': {JOIN: list(obj.data.materials.keys())},
        'reusedMaterialGraphs': {mat.name: material_fingerprint(mat) for mat in obj.data.materials},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in
                         [Path(__file__), SITE, SOURCE,
                          *(ROOT / ref['path'] for ref in evidence['references'] if 'path' in ref)]},
        'sources': evidence['references'], 'limitations': evidence['limitations'], 'scope': evidence['scope'],
        'fit': fit, 'gallerySuggestions': views,
    })
    print('PORTSMOUTH333_THRESHOLD_BUILT', fit, flush=True)


def render_views(audit, join):
    campus = bpy.data.scenes['00_CAMPUS_COMPLETE']
    site = Crossing()
    scene = bpy.data.scenes.new(PREFIX + 'paving_review')
    for obj in campus.objects:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        if all(min(p[i] for p in points) < site.anchor[i]+23 and max(p[i] for p in points) > site.anchor[i]-23
               for i in (0, 1)):
            scene.collection.objects.link(obj)
    scene.world = bpy.data.worlds.new(PREFIX + 'daylight')
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes['Background']
    sky.inputs['Color'].default_value, sky.inputs['Strength'].default_value = (.74, .82, .92, 1.), .64
    sun_data = bpy.data.lights.new(PREFIX + 'sun', 'SUN')
    sun_data.energy, sun_data.angle = 2.0, .20
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = Vector((.24, -.38, -.86)).to_track_quat('-Z','Y').to_euler()
    camera = bpy.data.objects.new(PREFIX+'camera', bpy.data.cameras.new(PREFIX+'camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    bpy.context.window.scene = scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x, scene.render.resolution_y = 1024, 760
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    before, overview = audit['gallerySuggestions']
    for preset, label, hidden in ((before, 'before-portsmouth', True), (before, before['name'], False),
                                   (overview, overview['name'], False)):
        join.hide_render = hidden
        view = preset['view']
        x, y, z = view['position']
        camera.location = (x, -z, y)
        x, y, z = view['target']
        camera.rotation_euler = (Vector((x, -z, y)) - camera.location).to_track_quat('-Z','Y').to_euler()
        camera.data.angle_y = math.radians(view['fov'])
        path = OUT / (label + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256'] and sha(BASE) == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    surfaces = {name: object_fingerprint(bpy.data.objects[name]) for name in (*FLAT_PARTS, STONE)}
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert available.objects == [JOIN]
        incoming.objects = [JOIN]
    obj, = incoming.objects
    for slot, name in enumerate(audit['replacementMaterialBindings'][JOIN]):
        obj.data.materials[slot] = bpy.data.materials[name]
    bpy.data.collections[COLLECTION].objects.link(obj)
    assert object_fingerprint(obj) == audit['addedFingerprints'][JOIN] and verify_fit() == audit['fit']
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in surfaces.items())
    views = render_views(audit, obj)
    write(OUT / 'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
        'gallerySuggestions': audit['gallerySuggestions'],
    })
    print('PORTSMOUTH333_THRESHOLD_REOPENED', flush=True)


if __name__ == '__main__':
    build()

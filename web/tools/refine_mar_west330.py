"""Reconstruct the photographed folded loggias above MAR's north entrance."""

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
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_mar_exterior174 import N, U, local, world
from refine_mar_portsmouth291 import MeshBatch
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


BASE = ROOT / 'result/blender/v329-verified/LSE_campus_detailed_v329.blend'
BASE_SHA = '755964a4320bd2621ee4df37b4c5ae7edb844732b6968102560ddb098f63fbb7'
OUT = ROOT / 'result/blender/mar-west330'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/mar-west330/sources.json'
COLLECTION = 'MAR_EXTERIOR'
PREFIX = 'MAR330_north_'
PROOF_STATUS = 'passed-mar-folded-loggias-reopen'
UP = Vector((0, 0, 1))
STONE = 'MAR314_portland_stone'
GLASS = 'MAR314_fixed_clear_glass'
FRAME = 'MAR_D3_metal'
SILL = 7.18
ROWS = (SILL, 8.55, 10.09, 12.19)
ARCHIVE = (
    'MAR217_retained_upper_MAR_MAR_entrance_oblique_return_pierced_wall',
    'MAR217_retained_upper_MAR209_neutral_glass_05',
    'MAR217_retained_upper_MAR209_neutral_glass_06',
    'MAR217_retained_upper_MAR_D5_left_recess_glazing_mullion',
    'MAR217_retained_upper_MAR_D5_left_recess_glazing_transom',
    'MAR217_retained_upper_MAR_D5_right_recess_glazing_mullion',
    'MAR217_retained_upper_MAR_D5_right_recess_glazing_transom',
)
EAST = ((.84, 19.91), (3.90, 14.91), (8.96, 20.16))
WEST = ((-7.96, 20.17), (-5.62, 14.86), (-3.60, 15.83))
EAST_GUARD = ((.85, 20.65), (8.94, 20.65))
WEST_GUARD = ((-7.95, 20.65), (-5.85, 20.65), (-3.57, 17.58))
EAST_DECK = ((.80, 20.80), (9.0, 20.80), (9.0, 19.98), (3.90, 14.77), (.80, 19.77))
WEST_DECK = ((-8.0, 20.80), (-5.82, 20.80), (-3.52, 17.63), (-3.52, 15.68),
             (-5.62, 14.69), (-8.0, 19.97))
SHOTS = {
    'loggias': (world(0, 60, 5.6), world(.30, 18, 7.2), 26),
    'returns': (world(21.5, 38, 5.6), world(.90, 18.5, 8), 42),
}


class Run:
    """A straight part of a glazed fold or rail in the registered podium axes."""

    def __init__(self, start, end):
        self.start = world(*start, 0)
        span = world(*end, 0) - self.start
        self.length = span.length
        self.axis = span / self.length
        self.outward = UP.cross(self.axis)

    def world(self, along, depth, height):
        return self.start + along * self.axis - depth * self.outward + height * UP


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def runs(path):
    return [Run(start, stop) for start, stop in zip(path, path[1:])]


def glazing(panes, frames, run, lights):
    panes.frontage = frames.frontage = run
    pitch = run.length / lights
    for light in range(lights):
        left, right = light * pitch + .025, (light + 1) * pitch - .025
        for bottom, top in zip(ROWS, ROWS[1:]):
            panes.surface([(left, .015, bottom + .021), (left, .015, top - .021),
                           (right, .015, top - .021), (right, .015, bottom + .021)])
    for light in range(lights + 1):
        middle = light * pitch
        frames.box(middle - .035, middle + .035, -.032, .071, SILL, ROWS[-1] + .025)
    for row in ROWS:
        frames.box(-.022, run.length + .022, -.031, .070, row - .033, row + .033)


def rail(batch, run):
    batch.frontage = run
    batch.box(0, run.length, -.021, .021, SILL + .78, SILL + .82)
    batch.box(0, run.length, -.015, .015, SILL + .085, SILL + .112)
    count = math.ceil(run.length / .135)
    pitch = run.length / count
    for row in range(count):
        centre = (row + .5) * pitch
        batch.box(centre - .011, centre + .011, -.012, .012, SILL, SILL + .79)


def masonry_prism(batch, ring, low, high):
    area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(ring, (*ring[1:], ring[0])))
    if area < 0:
        ring = tuple(reversed(ring))
    bottom = [world(*corner, low) for corner in ring]
    top = [world(*corner, high) for corner in ring]
    batch.face(top, 0)
    batch.face(list(reversed(bottom)), 0)
    for index in range(len(ring)):
        next_index = (index + 1) % len(ring)
        batch.face([bottom[index], bottom[next_index], top[next_index], top[index]], 0)


def construct():
    objects = []
    for name, path, counts in (('east', EAST, (4, 4)), ('west', WEST, (3, 2))):
        panes, frames = MeshBatch(None), MeshBatch(None)
        for run, lights in zip(runs(path), counts, strict=True):
            glazing(panes, frames, run, lights)
        glass = panes.finish(PREFIX + name + '_fold_glass', [GLASS], COLLECTION)
        glass['singleSurfaceGlazing'] = True
        objects.extend((glass, frames.finish(PREFIX + name + '_window_frames', [FRAME], COLLECTION)))

    for name, path in (('east', EAST_GUARD), ('west', WEST_GUARD)):
        batch = MeshBatch(None)
        for run in runs(path):
            rail(batch, run)
        objects.append(batch.finish(PREFIX + name + '_picket_guard', [FRAME], COLLECTION))

    masonry = MeshBatch(None)
    masonry_prism(masonry, EAST_DECK, 6.98, SILL)
    masonry_prism(masonry, WEST_DECK, 6.98, SILL)
    masonry_prism(masonry, ((.80, 20.80), (9.0, 20.80), (9.0, 20.42), (.80, 20.42)), 6.55, 6.98)
    masonry_prism(masonry, ((-7.99, 20.23), (-7.99, 19.99), (-8.19, 19.99), (-8.19, 20.23)), SILL, 12.2)
    masonry_prism(masonry, ((.82, 19.86), (.82, 20.19), (.65, 20.19), (.65, 19.86)), SILL, 12.2)
    masonry.frontage = Run((-3.62, 15.82), (-1.62, 17.65))
    masonry.box(0, masonry.frontage.length, 0, .24, 6.98, 12.78)
    objects.append(masonry.finish(PREFIX + 'stone_sills_and_return', [STONE], COLLECTION))
    for obj in objects:
        # The upper external loggias are outside the independent Great Hall detail.
        del obj['publicInteriorComponent']
    return objects


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert obj in list(bpy.data.collections[COLLECTION].all_objects), name
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                [tuple(face.vertices) for face in obj.data.polygons])


def triangle_count(objects):
    for obj in objects:
        obj.data.calc_loop_triangles()
    return sum(len(obj.data.loop_triangles) for obj in objects)


def verify_fit():
    collection = bpy.data.collections[COLLECTION]
    objects = {obj.name.removeprefix(PREFIX): obj for obj in collection.objects if obj.name.startswith(PREFIX)}
    assert len(objects) == 7 and all(not obj.hide_render for obj in objects.values())
    sources = [bpy.data.objects[name] for name in ARCHIVE]
    assert all(obj.hide_render for obj in sources)
    stone = objects['stone_sills_and_return']
    stone_tree = tree(stone)
    frame_material = bpy.data.materials[FRAME]
    clear_glass = bpy.data.materials[GLASS]
    shader = next(node for node in clear_glass.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
    color = tuple(shader.inputs['Base Color'].default_value[:3])
    assert max(color) - min(color) < .06 and shader.inputs['Transmission Weight'].default_value > .4
    assert 0 < clear_glass['webOpacity'] < .65

    campus = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = campus
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    probes, visible, support, setbacks = 0, {}, 0, []
    for side, path, guard_path, counts in (('east', EAST, EAST_GUARD, (4, 4)),
                                           ('west', WEST, WEST_GUARD, (3, 2))):
        glass = objects[side + '_fold_glass']
        assert glass['singleSurfaceGlazing'] and glass.data.materials[0] == clear_glass
        assert len(glass.data.polygons) == 3 * sum(counts)
        assert objects[side + '_window_frames'].data.materials[0] == frame_material
        glass_tree = tree(glass)
        visible[side] = 0
        for segment, count in zip(runs(path), counts, strict=True):
            for light in range(count):
                along = segment.length * (light + .5) / count
                for bottom, top in zip(ROWS, ROWS[1:]):
                    pane = segment.world(along, .015, (bottom + top) / 2)
                    outward = segment.outward
                    point, normal, _, reach = glass_tree.ray_cast(pane + outward * .10, -outward, .20)
                    assert point and (pane - point).length < .0001 and abs(reach - .10) < .0001
                    assert normal.dot(outward) > .9999
                    probes += 1
                    origin = pane + N * (22 - local(pane).y)
                    found, _, _, _, hit, _ = campus.ray_cast(graph, origin, -N, distance=(origin - pane).length + .03)
                    visible[side] += bool(found and hit.original == glass)
                    setbacks.append(round(20.8 - local(point).y, 4))
        for segment in runs(guard_path):
            for ratio in (.08, .27, .50, .73, .92):
                foot = segment.world(segment.length * ratio, 0, SILL + .08)
                point, _, _, reach = stone_tree.ray_cast(foot, -UP, .15)
                assert point and abs(reach - .08) < .0001, (side, ratio, reach)
                support += 1

    assert visible['east'] >= 19 and visible['west'] >= 9, visible
    added = triangle_count(objects.values())
    retired = triangle_count(sources)
    assert added - retired <= 2700, (added, retired)
    return {'glassLights': {'east': 8, 'west': 5}, 'glassSurfaceProbes': probes,
            'visiblePanelProbes': visible, 'guardSupportProbes': support,
            'setbacksMetres': [min(setbacks), max(setbacks)],
            'webOpacity': round(clear_glass['webOpacity'], 4),
            'nativeTransmission': round(shader.inputs['Transmission Weight'].default_value, 4),
            'addedTriangles': added, 'retiredTriangles': retired,
            'netRawTriangles': added - retired, 'newImageMaps': 0}


def build():
    assert not COMPONENT.exists()
    open_base()
    sources = read(SOURCES)
    objects = construct()
    archive()
    fit = verify_fit()
    snapshots = {obj.name: object_fingerprint(obj) for obj in objects}
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    paths = [SOURCES, *(ROOT / row['path'] for row in sources['references'])]
    gallery = [{'code': 'MAR', 'name': 'mar-lincolns-inn-loggias',
                'label': 'Lincoln’s Inn Fields折角窗与石材', 'view': view('loggias')},
               {'code': 'MAR', 'name': 'mar-lincolns-inn-returns',
                'label': '广场侧内退玻璃与栏杆', 'view': view('returns')}]
    write(OUT / 'audit.json', {
        'version': 330, 'building': 'MAR', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in objects],
        'archivedObjects': list(ARCHIVE), 'changedObjects': [], 'addedFingerprints': snapshots,
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {}, 'addedImages': [], 'webGeometrySources': {},
        'sourceHashes': {path.relative_to(ROOT).as_posix(): sha(path) for path in paths},
        'sources': sources['references'], 'scope': sources['scope'], 'limitations': sources['limitations'],
        'gallerySuggestions': gallery, 'fit': fit,
    })
    print('MAR330_FOLDED_LOGGIAS_SAVED', fit, flush=True)


def view(name):
    position, target, fov = SHOTS[name]
    return {'position': [position.x, position.z, -position.y], 'target': [target.x, target.z, -target.y], 'fov': fov}


def render_scene(collection):
    scene = review_scene(collection, {'frame': {'right': list(U), 'outward': list(N)}})
    scene.collection.children.link(bpy.data.collections['MAR_PUBLIC_INTERIOR_study'])
    scene.collection.objects.link(bpy.data.objects['SITE216_Expanded_flat_map_datum'])
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 1100, 740
    scene.camera.data.type, scene.camera.data.sensor_fit = 'PERSP', 'VERTICAL'
    lamp = next(obj for obj in scene.objects if obj.type == 'LIGHT')
    lamp.rotation_euler = (-N - U * .55 - UP * .95).to_track_quat('-Z', 'Y').to_euler()
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.77, .81, .86, 1)
    background.inputs['Strength'].default_value = .70
    return scene


def render(scene, phase):
    views = {}
    for name, (position, target, fov) in SHOTS.items():
        camera = scene.camera
        camera.location = position
        camera.rotation_euler = (target - position).to_track_quat('-Z', 'Y').to_euler()
        camera.data.angle_y = math.radians(fov)
        path = OUT / f'{phase}-{name}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[path.relative_to(ROOT).as_posix()] = sha(path)
    return views


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / name) == digest for name, digest in audit['sourceHashes'].items())
    collection = bpy.data.collections[COLLECTION]
    objects = {obj.name: (object_fingerprint(obj), obj.hide_render) for obj in bpy.context.scene.objects}
    materials = {name: material_fingerprint(bpy.data.materials[name]) for name in (FRAME, GLASS, STONE)}
    images = set(bpy.data.images.keys())
    scene = render_scene(collection)
    views = render(scene, 'before')
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert set(available.objects) == set(audit['addedObjects'])
        incoming.objects = audit['addedObjects']
    for obj in incoming.objects:
        for index, material_name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material_name]
        collection.objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    archive()
    assert verify_fit() == audit['fit']
    assert images == set(bpy.data.images.keys())
    assert all(material_fingerprint(bpy.data.materials[name]) == value for name, value in materials.items())
    assert all((object_fingerprint(bpy.data.objects[name]), bpy.data.objects[name].hide_render)
               == (digest, hidden or name in ARCHIVE) for name, (digest, hidden) in objects.items())
    views.update(render(scene, 'after'))
    write(OUT / 'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
        'baselineCampusObjectsChecked': len(objects), 'materialGraphsChecked': materials,
        'gallerySuggestions': audit['gallerySuggestions'],
    })


if __name__ == '__main__':
    build()

"""Restore the No. 6 Portugal Street office frontage from photographs and listing."""
from collections import Counter
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_cow_exterior255 import components, face_records, registration
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v332-verified/LSE_campus_detailed_v332.blend'
BASE_SHA = 'c285dd08dbf9612f04c809f88a6cd2bd9f279dfecc261d98890725b0c4544179'
DATA = ROOT / 'data/collections/cowdray333'
OUT = ROOT / 'result/blender/cowdray-shopfront333'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'COW_EXTERIOR'
PREFIX = 'COW333_'
PROOF_STATUS = 'passed-cowdray-shopfront-reopen'
WINDOW_BOTTOM, WINDOW_TOP = .51, 3.99
ARCHIVED = (
    'COW_D5_V16_glazing_seal',
    'COW_D5_V16_sill_end_joint',
    'COW_D5_V17_parting_groove',
    'COW_D5_V17_sill_undercut',
    'COW217_COW_D5_sash_outer_frame_frame',
    'COW217_COW_D5_sash_meeting_rail_frame',
    'COW217_COW_D5_projecting_sill_trim',
    'COW217_COW_D5_window_lintel_stone',
    'COW217_COW_D5_V16_reveal_bead',
    'COW217_COW_D5_V16_timber_weatherboard',
    'COW217_COW_D5_V17_sash_box_lining',
    'COW217_COW_D5_V17_inner_sash_stop',
    'COW217_COW_D5_V17_head_lining',
    'COW217_COW_D5_V17_sill_apron',
    'COW217_COW_V98_retained_sash_bars',
    'COW217_COW_NEXT_ground_partition_piers',
    'COW217_COW_NEXT_ground_partition_spandrels',
    'COW255_short_street_brick_head_continuous_joints',
    'COW308_street_glazing',
)
SCOPE = 'Photo-registered No. 6 Portugal Street ground-floor frontage. One shallow bowed window, two flanking sections, cream joinery and retained sandstone surround.'


class StreetFront:
    def __init__(self):
        self.start, end, self.along, self.outward = registration()
        self.length = (end - self.start).length
        assert abs(self.length - 13.36186) < .001
        self.windows = ((.88, 2.86, 4, 0.), (3.16, 10.21, 10, .38),
                        (10.51, self.length - .84, 4, 0.))
        self.transform = Matrix(((self.along.x, self.outward.x, 0, self.start.x),
                                 (self.along.y, self.outward.y, 0, self.start.y),
                                 (0, 0, 1, 0), (0, 0, 0, 1)))

    def point(self, along, depth, height):
        return self.start + self.along * along + self.outward * depth + Vector((0, 0, height))

    def local(self, point):
        delta = point - self.start
        return (delta.dot(self.along), delta.dot(self.outward), delta.z)

    def obsolete_components(self, obj):
        positions = [self.local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
        removed = set()
        for island in components(obj):
            if all(-.03 < positions[i][0] < self.length + .025
                   and -.37 < positions[i][1] < .32 and -.03 < positions[i][2] < 4.905
                   for i in island):
                removed.update(island)
        return removed


def protected_remainder(front, source):
    removed = front.obsolete_components(source)
    assert 0 < len(removed) < len(source.data.vertices), source.name
    before = face_records(source)
    retained = [data for polygon, data in zip(source.data.polygons, before, strict=True)
                if set(polygon.vertices).isdisjoint(removed)]
    new = source.copy()
    new.data = source.data.copy()
    new.name = new.data.name = f'{PREFIX}retained_{source.name}'
    new['originalObject'] = source.name
    new['webGeometrySource'] = geometry_policy_name(source)
    editable = bmesh.new()
    editable.from_mesh(new.data)
    editable.verts.ensure_lookup_table()
    bmesh.ops.delete(editable, geom=[editable.verts[i] for i in removed], context='VERTS')
    editable.to_mesh(new.data)
    editable.free()
    bpy.data.collections[COLLECTION].objects.link(new)
    assert Counter(face_records(new)) == Counter(retained), source.name
    source.hide_render = True
    set_layer_hidden(source, True)
    return new


def finish(g, name, colour, roughness, optical=False):
    material = bpy.data.materials.new(PREFIX + name)
    material.diffuse_color = (*colour, 1.)
    material.use_nodes = True
    shader = material.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = material.diffuse_color
    shader.inputs['Roughness'].default_value = roughness
    if optical:
        shader.inputs['Transmission Weight'].default_value = .96
        material['webClosedGlazing'] = True
        material['webOpacity'] = .23
    g.materials[name] = material


def block(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def window_profile(window, direction=.0):
    left, right, intervals, bow = window
    return [(left + (right - left) * i / intervals,
             .025 + bow * (1 - (2 * i / intervals - 1)**2) + direction)
            for i in range(intervals + 1)]


def ribbon(g, family, material, path, back, front, height, thickness):
    top = [(x, y + front) for x, y in path]
    bottom = [(x, y + back) for x, y in reversed(path)]
    g.prism(family, material, top + bottom, height, thickness)


def new_frontage(front):
    g = RoomGeometry(bpy.data.collections[COLLECTION], PREFIX)
    finish(g, 'Portland_stone', (.495, .469, .400), .76)
    finish(g, 'cream_painted_timber', (.642, .630, .561), .61)
    finish(g, 'neutral_closed_glazing', (.70, .736, .720), .145, optical=True)
    finish(g, 'interior_shadow', (.147, .152, .137), .84)
    windows = front.windows
    piers = [(0., windows[0][0]), (windows[-1][1], front.length)]
    piers.extend((a[1], b[0]) for a, b in zip(windows, windows[1:]))
    for left, right in piers:
        is_end = left == 0 or right == front.length
        key = 'Portland_stone' if is_end else 'cream_painted_timber'
        family = 'stone_end_pilasters' if is_end else 'timber_pilasters'
        block(g, family, key, left, right, -.35, .115, 0., WINDOW_TOP)
        for height, width in ((.18, .14), (3.80, .145), (3.95, .13)):
            block(g, 'pilaster_caps_and_feet', key, left, right, -.035, width, height, height + .076)
    for z0, z1, depth in ((3.99, 4.29, .105), (4.29, 4.40, .18), (4.40, 4.67, .085),
                           (4.67, 4.765, .211), (4.765, 4.805, .175), (4.805, 4.90, .045)):
        block(g, 'moulded_entablature', 'Portland_stone', 0, front.length, -.35, depth, z0, z1)
    for x in [0.30 + .24 * index for index in range(int((front.length - .60) / .24) + 1)]:
        block(g, 'modillions', 'Portland_stone', x - .038, x + .038, .08, .171, 4.585, 4.67)

    for window in windows:
        left, right, _, bow = window
        path = window_profile(window)
        ribbon(g, 'curved_stone_plinths', 'Portland_stone', path, -.39 - bow, .026, -.012, WINDOW_BOTTOM + .012)
        ribbon(g, 'stone_sills', 'Portland_stone', path, -.12, .125, WINDOW_BOTTOM - .045, .085)
        ribbon(g, 'bowed_window_glazing', 'neutral_closed_glazing', path, -.024, -.004,
               WINDOW_BOTTOM + .03, WINDOW_TOP - WINDOW_BOTTOM - .07)
        block(g, 'recessed_room_shadow', 'interior_shadow', left, right, -.67, -.63, WINDOW_BOTTOM, WINDOW_TOP)
        for z in (.54, 1.08, 1.62, 2.19, 2.77, 3.36, 3.94):
            half = .046 if z in (1.62, 2.77) else .026
            ribbon(g, 'glazing_rails', 'cream_painted_timber', path, -.035, .051, z - half, half * 2)
        for index, (x, depth) in enumerate(path):
            previous = path[max(0, index - 1)]
            following = path[min(len(path) - 1, index + 1)]
            angle = math.atan2(following[1] - previous[1], following[0] - previous[0])
            width = .087 if index in (0, len(path) - 1) else .05
            g.box('glazing_mullions', 'cream_painted_timber', (x, depth + .015, (WINDOW_BOTTOM + WINDOW_TOP) / 2),
                  (width, .105, WINDOW_TOP - WINDOW_BOTTOM), angle)
    objects = g.finish()
    for obj in objects:
        obj.data.transform(front.transform)
        obj.data.update()
        obj['buildingCode'] = 'COW'
    return objects


def mesh_tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                               [p.vertices[:] for p in obj.data.polygons])


def visible_hits(trees, move_from, direction):
    hits = []
    for name, tree in trees.items():
        point, _, _, distance = tree.ray_cast(move_from, direction, 2.3)
        if point is not None:
            hits.append((distance, name, point))
    return sorted(hits, key=lambda hit: hit[0])


def verify_fit():
    front = StreetFront()
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVED)
    objects = [obj for obj in bpy.data.collections[COLLECTION].objects if obj.type == 'MESH' and not obj.hide_render]
    trees = {obj.name: mesh_tree(obj) for obj in objects}
    tested, depths = 0, []
    for window in front.windows:
        path = window_profile(window)
        for (left, _), (right, _) in zip(path, path[1:]):
            for z in (.83, 1.33, 1.88, 2.50, 3.08, 3.65):
                x = (left + right) / 2
                hits = visible_hits(trees, front.point(x, 1.18, z), -front.outward)
                assert hits and hits[0][1] == PREFIX + 'bowed_window_glazing', (x, z, hits[:2])
                depths.append(front.local(hits[0][2])[1])
                tested += 1
    probes = ((.40, 'stone_end_pilasters'), (3.01, 'timber_pilasters'),
              (10.36, 'timber_pilasters'), (front.length - .38, 'stone_end_pilasters'))
    for x, family in probes:
        hits = visible_hits(trees, front.point(x, 1.18, 2.1), -front.outward)
        assert hits and hits[0][1] == PREFIX + family, (x, hits[:2])
    assert max(depths) - min(depths) > .35
    new_parts = [obj for obj in objects if obj.name.startswith(PREFIX) and not obj.name.startswith(PREFIX + 'retained_')]
    for obj in new_parts:
        obj.data.calc_loop_triangles()
    return {'frontageMetres': round(front.length, 4), 'windowSections': len(front.windows),
            'glassSightlines': tested, 'maximumBowProjectionMetres': round(max(depths), 4),
            'retainedPartBatches': len(ARCHIVED), 'retainedUpperAndSideFaces': True,
            'newTriangles': sum(len(obj.data.loop_triangles) for obj in new_parts)}


def gallery():
    front = StreetFront()
    views = (('cow-portugal-bowed-window', 'Portugal Street凸窗与浅石门面', (6.85, 13.7, 4.4), (6.75, .0, 3.05), 31.),
             ('cow-portugal-shopfront', 'Cowdray House沿街三分窗群', (2.6, 10.9, 2.6), (6.8, .0, 2.8), 43.))
    result = []
    for name, label, eye, target, fov in views:
        xyz, centre = front.point(*eye), front.point(*target)
        result.append({'code': 'COW', 'name': name, 'label': label,
                       'view': {'position': [xyz.x, xyz.z, -xyz.y],
                                'target': [centre.x, centre.z, -centre.y], 'fov': fov}})
    return result


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    baseline = set(bpy.data.materials.keys())
    front = StreetFront()
    objects = [protected_remainder(front, bpy.data.objects[name]) for name in ARCHIVED]
    objects.extend(new_frontage(front))
    bpy.context.view_layer.update()
    for obj in objects:
        obj.data.calc_loop_triangles()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    evidence = read(DATA / 'sources.json')
    write(OUT / 'audit.json', {
        'version': 333, 'building': 'COW', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in objects],
        'archivedObjects': list(ARCHIVED), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects
                              for mat in obj.data.materials if mat.name not in baseline},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in
                         [Path(__file__), DATA / 'sources.json',
                          *(ROOT / ref['path'] for ref in evidence['references'] if 'path' in ref)]},
        'sources': evidence['references'], 'limitations': evidence['limitations'],
        'scope': SCOPE, 'gallerySuggestions': gallery(), 'fit': fit,
    })
    print('COW333_FRONTAGE_BUILT', fit, flush=True)


def daylight_scene():
    scene = bpy.data.scenes.new(PREFIX + 'frontage_review')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new(PREFIX + 'sky')
    scene.world.use_nodes = True
    ambient = scene.world.node_tree.nodes['Background']
    ambient.inputs['Color'].default_value = (.76, .83, .93, 1.)
    ambient.inputs['Strength'].default_value = .62
    sun = bpy.data.objects.new(PREFIX+'sun', bpy.data.lights.new(PREFIX+'sun', 'SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy, sun.data.angle = 1.85, .22
    sun.rotation_euler = Vector((.53, -.25, -.82)).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX+'camera', bpy.data.cameras.new(PREFIX+'camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 14, True
    scene.render.resolution_x, scene.render.resolution_y = 1120, 775
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    return scene


def render(scene, view, label):
    def native(point):
        return Vector((point[0], -point[2], point[1]))
    camera = scene.camera
    camera.location = native(view['position'])
    camera.rotation_euler = (native(view['target']) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.angle_y = math.radians(view['fov'])
    path = OUT / (label + '.png')
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return {path.relative_to(ROOT).as_posix(): sha(path)}


def review():
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256'] and sha(BASE) == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    originals = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].all_objects}
    scene = daylight_scene()
    presets = audit['gallerySuggestions']
    views = render(scene, presets[0]['view'], 'before-cowdray-portugal')
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert set(available.objects) == set(audit['addedObjects'])
        incoming.objects = audit['addedObjects']
    for obj in incoming.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    for name in ARCHIVED:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name], True)
    bpy.context.view_layer.update()
    assert verify_fit() == audit['fit']
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in originals.items())
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name, digest in audit['newMaterialGraphs'].items())
    for preset in presets:
        views.update(render(scene, preset['view'], preset['name']))
    write(OUT / 'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
        'gallerySuggestions': presets,
    })
    print('COW333_FRONTAGE_REOPENED', flush=True)


if __name__ == '__main__':
    build()

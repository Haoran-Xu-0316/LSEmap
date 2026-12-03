"""Model CLM.4.02 from the paired LSE archive and date-verified survey photograph."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v315-verified/LSE_campus_detailed_v315.blend'
BASE_SHA = '1f05b23d1d3dabaab072ef579eb3578ca787f3467ad73e3cb39fb82d3f173a68'
OUT = ROOT / 'result/blender/clm402-room316'
SOURCE = ROOT / 'data/collections/clm402-room316/sources.json'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'CLM402_ROOM316_study'
SCENE = 'ROOM316_CLM402'
PREFIX = 'CLM402_316_'
SPACE_ID, ROOM = 'clm-402', 'CLM.4.02'
LABEL = 'CLM.4.02四层教室'
SCOPE = '依据LSE同房号平面和实拍还原120座、两道纵向过道、绿侧墙、双木门和教学白板。现有资料确认2026年仍在使用，图示为照片所见布局，尺寸为估算。'

# Reading coordinates follow the LSE 372×292 raster plan. The fitted metric
# scale uses 0.52 m per student place and the double-door clear width as checks.
SCALE = .040
PERIMETER = ((24, 37), (347, 37), (347, 151), (355, 151), (355, 259),
             (276, 247), (266, 251), (24, 246))
XMIN, XMAX = (24 - 185) * SCALE, (347 - 185) * SCALE
FRONT, BACK = (37 - 143) * SCALE, (246 - 143) * SCALE
HEIGHT = 3.04
DOORS = ((63, 96), (279, 311))
ROWS = (77, 103, 129, 155, 181, 207)
BANKS = ((33, 86, 2), (109, 268, 6), (289, 342, 2))
AISLES = ((86.5, 108.5), (268.5, 288.5))
BLIND = (-2.84, -1.18, 1.37, 2.31)
VIEWS = (
    ('clm-402-teaching-wall-interior', '白板、木门与纵向过道',
     (4.79, 3.77, 1.70), (-.84, -2.66, 1.44), 52),
    ('clm-402-seating-interior', '120席、六排双人桌与侧墙百叶',
     (-4.68, 3.37, 1.72), (2.10, -1.89, 1.41), 51),
)
FINISHES = {
    'wall': ((.80, .78, .71), .83),
    'ceiling': ((.81, .80, .75), .85),
    'green': ((.145, .155, .035), .86),
    'plenum': ((.654, .641, .60), .76),
    'carpet': ((.099, .107, .120), .98),
    'baseboard': ((.334, .314, .265), .78),
    'oak': ((.238, .090, .031), .55),
    'oak_dark': ((.167, .055, .021), .6),
    'board': ((.87, .876, .84), .24),
    'table': ((.731, .722, .675), .57),
    'seat': ((.674, .697, .698), .54),
    'dark': ((.046, .046, .048), .43),
    'steel': ((.498, .501, .474), .39),
    'screen': ((.044, .049, .049), .26),
    'blind': ((.855, .859, .811), .7),
    'glass': ((.824, .882, .898), .16),
    'light': ((.923, .898, .805), .53),
    'exit': ((.057, .281, .142), .56),
}


def plan(x, y):
    return (x - 185) * SCALE, (y - 143) * SCALE


def box(g, family, finish, x0, x1, y0, y1, z0, z1):
    g.box(family, finish, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def materials(g):
    for material in g.materials.values():
        bpy.data.materials.remove(material)
    g.materials.clear()
    for key, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key == 'glass':
            shader.inputs['Transmission Weight'].default_value = .94
            material['webOpacity'], material['webClosedGlazing'] = .16, True
        if key == 'steel':
            shader.inputs['Metallic'].default_value = .48
        if key == 'light':
            shader.inputs['Emission Color'].default_value = (*color, 1)
            shader.inputs['Emission Strength'].default_value = 1.4
            material['webEmission'] = True
        g.materials[key] = material


def wall_span(g, family, finish, a, b, height, thickness=.15):
    start, stop = Vector(a), Vector(b)
    direction = stop - start
    mid = (start + stop) / 2
    g.box(family, finish, (mid.x, mid.y, height / 2), (direction.length, thickness, height),
          math.atan2(direction.y, direction.x))


def fitout_shell(g):
    footprint = [plan(*pixel) for pixel in PERIMETER]
    g.prism('closed_plan_floor', 'carpet', footprint, -.14, .14)
    g.prism('full_lecture_ceiling', 'ceiling', footprint, HEIGHT, .13)
    # A blind with an inner reveal records the bright side treatment visible in
    # the survey photo without guessing the corresponding external window.
    y0, y1, z0, z1 = BLIND
    for a, b in ((FRONT, y0), (y1, plan(0, 151)[1])):
        box(g, 'green_right_wall', 'green', XMAX, XMAX + .17, a, b, 0., HEIGHT)
    for a, b in ((0., z0), (z1, HEIGHT)):
        box(g, 'green_right_wall', 'green', XMAX, XMAX + .17, y0, y1, a, b)
    box(g, 'blind_reveal_back', 'wall', XMAX + .11, XMAX + .17, y0, y1, z0, z1)
    box(g, 'blind_frame', 'blind', XMAX + .006, XMAX + .074, y0 - .024, y1 + .024, z1 - .024, z1 + .025)
    for index in range(21):
        sy = y0 + (index + .5) * (y1 - y0) / 21
        g.box('recessed_vertical_blind_slats', 'blind', (XMAX + .067, sy, (z0 + z1) / 2),
              (.013, .078, z1 - z0 - .039), .08 * math.pi)
    for a, b in zip(footprint[2:], footprint[3:] + footprint[:1]):
        finish = 'green' if a[0] == b[0] == XMIN else 'wall'
        wall_span(g, 'outer_teaching_room_walls', finish, a, b, HEIGHT)
        wall_span(g, 'perimeter_baseboards', 'baseboard', a, b, .095, .171)


def door(g, a, b):
    x0, x1 = plan(a, 37)[0], plan(b, 37)[0]
    middle = (x0 + x1) / 2
    box(g, 'teaching_wall_lintels', 'wall', x0, x1, FRONT - .17, FRONT, 2.15, HEIGHT)
    for x in (x0, middle, x1):
        box(g, 'timber_door_stops', 'oak_dark', x - .019, x + .019, FRONT - .055, FRONT + .021, 0, 2.17)
    for lo, hi in ((x0 + .019, middle - .010), (middle + .010, x1 - .019)):
        centre = (lo + hi) / 2
        glass0, glass1 = centre - .049, centre + .049
        for xl, xh, zl, zh in ((lo, glass0, 0.012, 2.127), (glass1, hi, .012, 2.127),
                               (glass0, glass1, .012, 1.08), (glass0, glass1, 1.89, 2.127)):
            box(g, 'double_oak_door_leaves', 'oak', xl, xh, FRONT - .059, FRONT - .018, zl, zh)
        box(g, 'narrow_vision_glass', 'glass', glass0, glass1, FRONT - .052, FRONT - .042, 1.08, 1.89)
        x = middle + (.060 if centre > middle else -.060)
        g.tube('brushed_door_pulls', 'steel', (x, FRONT + .016, .88), (x, FRONT + .016, 1.14), .009)
    box(g, 'oak_double_door_heads', 'oak_dark', x0, x1, FRONT - .055, FRONT + .021, 2.126, 2.17)
    box(g, 'green_exit_faces', 'exit', middle - .154, middle + .154, FRONT, FRONT + .034, 2.266, 2.394)
    box(g, 'exit_symbol_inlay', 'light', middle - .085, middle + .089, FRONT + .035, FRONT + .039, 2.317, 2.344)


def teaching_wall(g):
    for a, b, finish in ((24, 63, 'wall'), (96, 279, 'wall'), (311, 347, 'wall')):
        box(g, 'front_wall_masonry', finish, plan(a, 37)[0], plan(b, 37)[0], FRONT - .17, FRONT, 0, HEIGHT)
    for a, b in DOORS:
        door(g, a, b)
    box(g, 'whiteboard_recess_frame', 'steel', -3.39, 3.48, FRONT + .006, FRONT + .048, .62, 2.49)
    box(g, 'wide_whiteboard_surface', 'board', -3.37, 3.46, FRONT + .048, FRONT + .054, .648, 2.465)
    box(g, 'whiteboard_marker_tray', 'steel', -3.36, 3.43, FRONT + .056, FRONT + .104, .63, .652)
    for x in (-1.83, 1.91):
        g.box('retracted_screen_housings', 'ceiling', (x, FRONT + .065, 2.695), (2.62, .13, .107))
    box(g, 'corner_monitor', 'dark', XMAX - .118, XMAX - .005, -3.90, -3.04, 2.02, 2.55)
    box(g, 'corner_monitor_screen', 'screen', XMAX - .127, XMAX - .118, -3.876, -3.064, 2.041, 2.53)
    box(g, 'lectern_plinth', 'dark', 5.68, 6.25, -3.90, -3.34, 0., .992)
    box(g, 'lectern_oak_sides', 'oak', 5.67, 6.26, -3.876, -3.84, .12, .988)
    box(g, 'lectern_work_surface', 'table', 5.57, 6.34, -3.96, -3.24, .992, 1.032)
    box(g, 'lectern_display', 'screen', 5.71, 6.08, -3.77, -3.72, 1.103, 1.359)
    box(g, 'lectern_display_stand', 'dark', 5.83, 5.97, -3.82, -3.68, 1.032, 1.135)


def seat(g, x, y):
    outline = [(-.181, -.211), (.181, -.211), (.213, -.172), (.210, .139), (.169, .166),
               (-.169, .166), (-.210, .139), (-.213, -.172)]
    g.prism('pale_molded_seat_pans', 'seat', [(x + u, y + v) for u, v in outline], .425, .042)
    # A closed molded panel surrounds a real gap rather than painting a dark bar
    # on the chair. The outer section flares and leans back toward the top.
    outer = ((-.145, .485), (.145, .485), (.205, .574), (.212, .743),
             (.155, .801), (-.155, .801), (-.212, .743), (-.205, .574))
    inner = ((-.114, .528), (.114, .528), (.147, .549), (.149, .577),
             (.121, .596), (-.121, .596), (-.149, .577), (-.147, .549))
    vertices = [(x + u, y + .139 + lean + .35 * (z - .486) - .23 * u * u, z)
                for lean in (0., .026) for profile in (outer, inner) for u, z in profile]
    faces = []
    for i in range(8):
        j = (i + 1) % 8
        faces.extend(((i, j, j + 8, i + 8), (i + 16, i + 24, j + 24, j + 16),
                      (i, i + 16, j + 16, j), (i + 8, j + 8, j + 24, i + 24)))
    g.add('curved_slotted_seat_backs', 'seat', vertices, faces)
    for side in (-1, 1):
        for offset in (-.147, .117):
            g.box('steel_chair_feet', 'dark', (x + side * .173, y + offset, .2125), (.021, .021, .425))
        g.box('seat_back_brackets', 'dark', (x + side * .136, y + .144, .476), (.029, .045, .111))


def desks_and_seats(g):
    tables, chairs = [], []
    for row, py in enumerate(ROWS, start=1):
        for a, b, count in BANKS:
            step = (b - a) / count
            for desk in range(count):
                x, y = plan(a + (desk + .5) * step, py)
                width = step * SCALE - .020
                g.box('sixty_double_desktops', 'table', (x, y, .751), (width, .590, .041))
                for dx in (-width / 2 + .056, width / 2 - .056):
                    for dy in (-.218, .218):
                        g.box('desktop_steel_supports', 'steel', (x + dx, y + dy, .365), (.030, .031, .731))
                tables.append((row, x, y, width))
                for side in (-1, 1):
                    cx = x + side * step * SCALE / 4
                    cy = y + .488
                    seat(g, cx, cy)
                    chairs.append((row, cx, cy))
    return tables, chairs


def ceiling_services(g):
    for y in (-2.35, 1.07):
        g.box('continuous_ceiling_slot_trims', 'plenum', (0, y, HEIGHT - .008), (12.18, .102, .018))
        for offset in (-.025, 0., .025):
            g.box('linear_vent_dark_slots', 'dark', (0, y + offset, HEIGHT - .019), (12.10, .0075, .007))
    for y in (-3.54, -2.90, -1.58, -.05, 1.86, 3.35):
        for x in (-5.10, -3.27, -1.09, 1.09, 3.27, 5.1):
            rim = [(x + .041 * math.cos(i * math.tau / 12), y + .041 * math.sin(i * math.tau / 12))
                   for i in range(12)]
            g.prism('recessed_round_downlights', 'light', rim, HEIGHT - .013, .012)
    for x in (-3.84, .85):
        g.tube('projector_ceiling_plates', 'steel', (x, -1.92, 2.845), (x, -1.92, HEIGHT - .014), .027)
        g.box('dual_projector_bodies', 'ceiling', (x, -1.92, 2.817), (.374, .276, .116))
        g.tube('projector_optics', 'screen', (x + .081, -2.079, 2.814), (x + .081, -2.051, 2.814), .033)


def camera_views():
    def web(point):
        x, y, z = point
        return [x, z, -y]

    return [{'code': 'CLM', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def geometry_proof(tables, chairs):
    scene = active_scene()
    objects = tuple(bpy.data.collections[COLLECTION].objects)
    assert set(objects) == set(scene.objects) and all(o.type == 'MESH' for o in objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def ray(start, end, family=None):
        start, end = Vector(start), Vector(end)
        distance = (end - start).length
        hit, _, _, _, obj, _ = scene.ray_cast(graph, start, (end - start) / distance, distance=distance)
        if family is None:
            assert not hit, (start, end, obj.name if obj else None)
        else:
            assert hit and obj.name.startswith(PREFIX + family), (start, end, family, obj)

    assert len(tables) == 60 and len(chairs) == 120
    assert [sum(row == i for row, *_ in chairs) for i in range(1, 7)] == [20] * 6
    for _, x, y, _ in tables:
        ray((x, y, .92), (x, y, .72), 'sixty_double_desktops')
    for _, x, y in chairs:
        ray((x, y - .025, .65), (x, y - .025, .40), 'pale_molded_seat_pans')
        ray((x, y + .112, .686), (x, y + .334, .686), 'curved_slotted_seat_backs')
        ray((x, y + .112, .56), (x, y + .329, .56))
    for a, b in AISLES:
        left, right = plan(a, 0)[0], plan(b, 0)[0]
        assert all(x + width / 2 <= left or x - width / 2 >= right for _, x, _, width in tables)
        assert all(x + .213 <= left or x - .213 >= right for _, x, _ in chairs)
        for x in (left + .037, (left + right) / 2, right - .037):
            for z in (.23, .588, 1.41):
                ray((x, FRONT + .18, z), (x, BACK - .19, z))
            ray((x, .11, .13), (x, .11, -.085), 'closed_plan_floor')
    for a, b in DOORS:
        middle = plan((a + b) / 2, 37)[0]
        for x in (middle - (b - a) * SCALE / 4, middle + (b - a) * SCALE / 4):
            ray((x, FRONT + .10, 1.52), (x, FRONT - .084, 1.52), 'narrow_vision_glass')
    for _, _, eye, target, _ in VIEWS:
        ray(eye, Vector(eye).lerp(Vector(target), .055))
    support_counts = {}
    for name, count in (('steel_chair_feet', 480), ('desktop_steel_supports', 240)):
        feet = bpy.data.objects[PREFIX + name].data.vertices
        assert sum(abs(v.co.z) < .00052 for v in feet) == count * 4
        support_counts[name] = count
    triangles = sum(len(p.vertices) - 2 for obj in objects for p in obj.data.polygons)
    images = {node.image.name for obj in objects for mat in obj.data.materials
              for node in mat.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image}
    assert triangles <= 27500 and not images, (triangles, images)
    return {'triangles': triangles, 'objects': len(objects), 'addedImages': 0, 'studentSeats': 120,
            'doubleTables': 60, 'rows': 6, 'seatsPerBank': [4, 12, 4], 'independentAisles': 2,
            'aisleClearWidthsMetres': [(hi - lo) * SCALE for lo, hi in AISLES],
            'aisleClearanceRays': 18, 'floorRays': 6, 'seatAndSlotRays': 360, 'tableRays': 60,
            'doorVisionRays': 4, 'cameraNearRays': 2, 'floorSupports': support_counts}


def verify_fit():
    audit = read(OUT / 'audit.json')
    return geometry_proof(audit['tables'], audit['seats'])


def build():
    assert sha(BASE) == BASE_SHA
    evidence = read(SOURCE)
    assert evidence['roomCode'] == ROOM and evidence['spaceId'] == SPACE_ID
    hashes = {item['path']: item['sha256'] for item in evidence['evidence']}
    assert all(sha(ROOT / path) == checksum for path, checksum in hashes.items())
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM
    g = RoomGeometry(collection, PREFIX)
    materials(g)
    fitout_shell(g)
    teaching_wall(g)
    ceiling_services(g)
    tables, chairs = desks_and_seats(g)
    objects = g.finish()
    proof = geometry_proof(tables, chairs)
    gallery = camera_views()
    space = {'code': 'CLM', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': gallery[0]['view'], 'gallery': gallery[0]['name']}
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 316, 'building': 'CLM', 'roomCode': ROOM, 'level': '4',
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'name': COLLECTION, 'scene': SCENE, 'kind': 'independent-room'},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {str(SOURCE.relative_to(ROOT)): sha(SOURCE), **hashes},
        'sources': evidence['evidence'], 'additionalSources': evidence['additionalSources'],
        'limitations': evidence['limitations'], 'space': space, 'gallerySuggestions': gallery,
        'fit': proof, 'tables': tables, 'seats': chairs,
        'planRegistration': {'unitsPerPixel': SCALE, 'outline': PERIMETER, 'rows': ROWS, 'deskBanks': BANKS,
                             'doorSpans': DOORS, 'coordinates': 'Standalone room-local; not campus registration.'},
    })
    print('CLM402_ROOM_BUILT', proof, flush=True)


def render_review(scene):
    world = bpy.data.worlds.new(PREFIX + 'web_review_world')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .25
    scene.world = world
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.50
    for index, (position, power, size, color) in enumerate((
        ((-3., -.9, 2.99), 248, 2.65, (1., .94, .84)), ((3., -.9, 2.99), 234, 2.65, (1., .94, .84)),
        ((-3., 2.36, 2.99), 203, 2.40, (1., .96, .89)), ((3., 2.36, 2.99), 207, 2.40, (1., .96, .89)),
        ((5.9, -2.05, 2.07), 192, 1.3, (.88, .95, 1.)), ((0., -3.29, 2.94), 131, 2.8, (1., .95, .87)),
    )):
        light = bpy.data.lights.new(PREFIX + f'area_{index}', 'AREA')
        light.energy, light.size, light.color = power, size, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        if index == 4:
            obj.rotation_euler = (Vector((2.6, -.39, 1.05)) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1100, 800, 100
    scene.render.image_settings.file_format = 'PNG'
    results = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        results[str(path.relative_to(ROOT))] = sha(path)
    return results


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256']
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = active_scene()
    assert set(scene.objects) == set(bpy.data.objects) and len(bpy.data.scenes) == 1
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    proof = verify_fit()
    assert proof == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': proof,
        'views': render_review(scene), 'gallerySuggestions': camera_views(),
    })
    print('CLM402_ROOM_REOPENED', proof, flush=True)


if __name__ == '__main__':
    build()

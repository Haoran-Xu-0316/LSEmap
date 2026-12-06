"""Build the photographed 2025 Vera Anstey Room as a detached room study."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import component_destination, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v332-verified/LSE_campus_detailed_v332.blend'
BASE_SHA = 'c285dd08dbf9612f04c809f88a6cd2bd9f279dfecc261d98890725b0c4544179'
DATA = ROOT / 'data/collections/old-vera-anstey333'
OUT = ROOT / 'result/blender/old-vera-anstey333'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'OLD_VERA_333_study'
SCENE = 'ROOM333_OLD_VERA_ANSTEY'
PREFIX = 'OLD_VAR333_'
SPACE_ID = 'old-vera-anstey'
LABEL = 'Vera Anstey Room'
PROOF_STATUS = 'passed-independent-native-room'
SCOPE = '按2025年完工照还原OLD.MG.01A的木饰窗墙、U形桌和110英寸屏幕。室内尺寸、部分座位与未见墙面按照片估算。'
HALF_WIDTH, HALF_LENGTH, CEILING = 4.20, 4.60, 3.50
DADO, SILL, WINDOW_HEAD = 2.17, 1.06, 2.98
WEST_WINDOWS = ((-2.95, -1.42), (1.29, 2.82))
EAST_WINDOWS = ((1.74, 3.26),)
VIEWS = (
    ('old-vera-anstey', 'Vera Anstey Room与U形会议桌', (2.16, -3.92, 1.62), (-.53, 2.18, 1.68), 51.),
    ('old-vera-screen-wall', '窗边木墙及2025年更新的显示屏', (-1.98, -2.92, 1.68), (.13, 4.28, 1.99), 47.),
)


def material_palette(g):
    finishes = {
        'painted_plaster': ((.70, .676, .625), .78, 0.),
        'coffer_white': ((.81, .786, .739), .68, 0.),
        'oak_dado': ((.241, .119, .041), .53, 0.),
        'oak_trim': ((.311, .169, .067), .50, 0.),
        'oak_inset': ((.208, .101, .036), .56, 0.),
        'oak_table': ((.535, .324, .139), .42, 0.),
        'oak_chair': ((.326, .190, .078), .52, 0.),
        'warm_linen': ((.329, .122, .055), .89, 0.),
        'linen_warp': ((.251, .083, .038), .86, 0.),
        'window_frame': ((.059, .071, .082), .42, .30),
        'clear_window_glazing': ((.765, .817, .837), .12, 0.),
        'carpet': ((.251, .251, .234), .91, 0.),
        'carpet_light': ((.259, .257, .241), .91, 0.),
        'carpet_dark': ((.237, .238, .220), .91, 0.),
        'navy_upholstery': ((.030, .047, .093), .92, 0.),
        'dark_electronics': ((.037, .043, .052), .53, .05),
        'screen_glass': ((.052, .083, .125), .23, .08),
        'brushed_brass': ((.413, .299, .112), .37, .57),
        'linear_light': ((.93, .90, .81), .36, 0.),
        'vents': ((.136, .132, .114), .72, 0.),
        'pale_ash_door': ((.514, .422, .291), .60, 0.),
    }
    for name, (colour, rough, metal) in finishes.items():
        if name in g.materials:
            bpy.data.materials.remove(g.materials[name])
        mat = bpy.data.materials.new(PREFIX + name)
        mat.use_nodes, mat.diffuse_color = True, (*colour, 1.)
        shader = mat.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = mat.diffuse_color
        shader.inputs['Roughness'].default_value = rough
        shader.inputs['Metallic'].default_value = metal
        if name == 'clear_window_glazing':
            shader.inputs['Transmission Weight'].default_value = .96
            mat['webOpacity'], mat['webClosedGlazing'] = .16, True
        if name == 'linear_light':
            shader.inputs['Emission Color'].default_value = mat.diffuse_color
            shader.inputs['Emission Strength'].default_value = 2.2
            mat['webEmission'] = True
        if name.startswith(('oak', 'carpet', 'warm_linen')):
            nodes = mat.node_tree.nodes
            noise, bump = nodes.new('ShaderNodeTexNoise'), nodes.new('ShaderNodeBump')
            noise.inputs['Scale'].default_value = 98 if name.startswith('carpet') else 125
            noise.inputs['Detail'].default_value = 2.
            bump.inputs['Strength'].default_value = .15
            bump.inputs['Distance'].default_value = .002
            mat.node_tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
            mat.node_tree.links.new(bump.outputs['Normal'], shader.inputs['Normal'])
        g.materials[name] = mat


def block(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def carpet_floor(g):
    block(g, 'floor_support', 'carpet', -HALF_WIDTH, HALF_WIDTH, -HALF_LENGTH, HALF_LENGTH, -.16, -.002)
    finishes = ('carpet', 'carpet_light', 'carpet', 'carpet_dark')
    for row in range(12):
        y0 = -HALF_LENGTH + row * HALF_LENGTH / 6
        y1 = y0 + HALF_LENGTH / 6
        for col in range(10):
            x0 = -HALF_WIDTH + col * HALF_WIDTH / 5
            x1 = x0 + HALF_WIDTH / 5
            block(g, 'carpet_tiles', finishes[(row * 3 + col * 7 + row // 3) % 4],
                  x0 + .0005, x1 - .0005, y0 + .0005, y1 - .0005, -.002, 0.)


def window_wall(g, sign, windows):
    x_low, x_high = sorted((sign * HALF_WIDTH, sign * (HALF_WIDTH + .32)))
    x_in = sign * HALF_WIDTH
    wall = 'painted_plaster'
    boundary = [-HALF_LENGTH]
    for low, high in windows:
        boundary.extend((low, high))
    boundary.append(HALF_LENGTH)
    for y0, y1 in zip(boundary[::2], boundary[1::2]):
        block(g, 'window_wall', wall, x_low, x_high, y0, y1, 0., CEILING)
        for index in range(max(1, math.ceil((y1 - y0) / .44))):
            pieces = max(1, math.ceil((y1 - y0) / .44))
            a, b = y0 + (y1 - y0) * index / pieces, y0 + (y1 - y0) * (index + 1) / pieces
            depths = sorted((x_in, x_in - .042 * sign))
            block(g, 'vertical_oak_panels', 'oak_dado', *depths, a + .004, b - .004, .10, DADO)
            inset = sorted((x_in - .041 * sign, x_in - .056 * sign))
            block(g, 'recessed_oak_insets', 'oak_inset', *inset, a + .041, b - .041, .235, DADO - .118)
        for z, depth, height in ((.055, .09, .11), (2.13, .10, .095)):
            block(g, 'dado_bands', 'oak_trim', *sorted((x_in, x_in - depth * sign)), y0, y1, z, z + height)
    for y0, y1 in windows:
        block(g, 'window_wall', wall, x_low, x_high, y0, y1, 0., SILL)
        block(g, 'window_wall', wall, x_low, x_high, y0, y1, WINDOW_HEAD, CEILING)
        block(g, 'panels_under_windows', 'oak_dado', *sorted((x_in, x_in - .055 * sign)), y0, y1, 0., SILL)
        position = sign * (HALF_WIDTH + .16)
        block(g, 'window_glazing', 'clear_window_glazing', position - .012, position + .012, y0, y1, SILL, WINDOW_HEAD)
        for i in range(4):
            y = y0 + (y1 - y0) * i / 3
            block(g, 'window_mullions', 'window_frame', position - .038, position + .038, y - .021, y + .021, SILL, WINDOW_HEAD)
        for i in range(5):
            z = SILL + (WINDOW_HEAD - SILL) * i / 4
            block(g, 'window_transoms', 'window_frame', position - .038, position + .038, y0, y1, z - .017, z + .017)
        block(g, 'window_sills', 'oak_trim', *sorted((x_in + .22 * sign, x_in - .18 * sign)),
              y0 - .07, y1 + .07, SILL - .065, SILL + .01)
        radiator_x = x_in - sign * .141
        block(g, 'cast_iron_radiators', 'vents', radiator_x - .071, radiator_x + .071, y0 + .12, y1 - .12, .16, .92)
        for i in range(13):
            y = y0 + .14 + (y1 - y0 - .28) * i / 12
            block(g, 'radiator_grille', 'oak_trim', radiator_x - .082, radiator_x + .082, y - .013, y + .013, .20, .91)
        curtain(g, sign, y0, y1)


def curtain(g, sign, low, high):
    # Fold amplitude grows below the tiebacks and is visible in silhouette.
    for end, direction in ((low + .04, 1), (high - .04, -1)):
        profile = ((0., .39), (.82, .27), (1.26, .15), (2.76, .39))
        stations = 10
        vertices = []
        for back in (False, True):
            for z, width in profile:
                for i in range(stations + 1):
                    fraction = i / stations
                    x = sign * (HALF_WIDTH - .194 + .036 * math.cos(fraction * math.pi * 8) + (.016 if back else 0))
                    vertices.append((x, end + direction * width * fraction, z + .078))
        ring = len(profile) * (stations + 1)
        faces = []
        for base in (0, ring):
            for row in range(len(profile) - 1):
                for col in range(stations):
                    i = base + row * (stations + 1) + col
                    face = (i, i + 1, i + stations + 2, i + stations + 1)
                    faces.append(face if base == 0 else tuple(reversed(face)))
        edge = list(range(stations + 1))
        edge.extend(row * (stations + 1) + stations for row in range(1, len(profile)))
        edge.extend(range(ring - 2, ring - stations - 2, -1))
        edge.extend(row * (stations + 1) for row in reversed(range(1, len(profile) - 1)))
        faces.extend((j, i, i + ring, j + ring) for i, j in zip(edge, edge[1:] + edge[:1]))
        if sign * direction > 0:
            faces = [tuple(reversed(face)) for face in faces]
        g.add('pleated_window_curtains', 'warm_linen', vertices, faces)
        x = sign * (HALF_WIDTH - .231)
        g.box('curtain_tiebacks', 'brushed_brass', (x, end + direction * .062, 1.337), (.018, .17, .027))
    g.box('curtain_pelmets', 'linen_warp', (sign * (HALF_WIDTH - .17), (low + high) / 2, 2.94),
          (.235, high - low + .20, .215))


def end_walls_and_coffers(g):
    block(g, 'rear_wall', 'painted_plaster', -HALF_WIDTH, HALF_WIDTH, -HALF_LENGTH - .26, -HALF_LENGTH, 0., CEILING)
    block(g, 'rear_dado', 'oak_dado', -HALF_WIDTH, HALF_WIDTH, -HALF_LENGTH, -HALF_LENGTH + .052, 0., DADO)
    block(g, 'rear_dado_cap', 'oak_trim', -HALF_WIDTH, HALF_WIDTH, -HALF_LENGTH, -HALF_LENGTH + .088, DADO - .03, DADO + .034)
    block(g, 'front_wall', 'painted_plaster', -HALF_WIDTH, HALF_WIDTH, 4.34, 4.60, 0., CEILING)
    block(g, 'screen_recess_lintel', 'painted_plaster', -2.82, 2.91, 4.02, 4.34, 2.95, 3.43)
    for a, b in ((-4.20, -2.82), (2.91, 4.20)):
        block(g, 'front_oak_panels', 'oak_dado', a, b, 4.20, 4.34, .04, DADO)
        block(g, 'front_oak_cap', 'oak_trim', a, b, 4.16, 4.35, DADO - .05, DADO + .065)
    for x, material in ((-3.36, 'oak_inset'), (2.18, 'pale_ash_door')):
        g.box('photographed_front_doors', material, (x, 4.17 if x < 0 else 4.314, 1.04), (.82, .036, 2.08))
        g.box('door_handles', 'brushed_brass', (x + .30, 4.116 if x < 0 else 4.26, 1.01), (.108, .03, .031))
    block(g, 'continuous_ceiling', 'coffer_white', -HALF_WIDTH - .05, HALF_WIDTH + .05, -HALF_LENGTH, HALF_LENGTH,
          CEILING, CEILING + .16)
    for y in (-2.25, 2.10):
        g.box('two_ceiling_coffers', 'coffer_white', (0., y, CEILING - .073), (5.44, 3.56, .146))
        for x in (-2.47, 2.47):
            g.box('coffer_light_strips', 'linear_light', (x, y, CEILING - .151), (.039, 3.16, .011))
        for offset in (-1.58, 1.58):
            g.box('coffer_light_strips', 'linear_light', (0., y + offset, CEILING - .151), (4.94, .039, .011))
        g.box('coffer_vent_slots', 'vents', (-2.22, y, CEILING - .151), (.10, 1.35, .012))
        g.box('ceiling_microphones', 'coffer_white', (.74, y, CEILING - .185), (.59, .59, .077))


def table(g, x, y, width, length):
    g.box('oak_tabletops', 'oak_table', (x, y, .75), (width, length, .053))
    for dx in (-1, 1):
        for dy in (-1, 1):
            px, py = x + dx * (width / 2 - .094), y + dy * (length / 2 - .105)
            g.box('meeting_table_legs', 'oak_chair', (px, py, .366), (.048, .047, .732))


def chair(g, x, y, angle):
    c, s = math.cos(angle), math.sin(angle)
    def point(u, v, z):
        return (x + c*u - s*v, y + s*u + c*v, z)
    for sx in (-1, 1):
        for sy in (-1, 1):
            g.box('oak_chair_legs', 'oak_chair', point(sx*.190, sy*.172, .218), (.033, .037, .436), angle)
    for side in (-1, 1):
        g.box('chair_back_stiles', 'oak_chair', point(side*.207, .196, .672), (.031, .036, .483), angle)
        g.box('chair_lower_rails', 'oak_chair', point(side*.19, 0, .218), (.033, .345, .023), angle)
    g.box('chair_top_rails', 'oak_chair', point(0, .198, .897), (.443, .042, .041), angle)
    g.box('chair_seats', 'navy_upholstery', point(0, 0, .451), (.435, .398, .046), angle)
    g.box('chair_backs', 'navy_upholstery', point(0, .197, .770), (.384, .043, .205), angle)


def seating_and_displays(g):
    positions = []
    for side in (-1, 1):
        for y in (-1.93, -.38, 1.17):
            table(g, side * 2.58, y, .77, 1.542)
        for i in range(8):
            positions.append((side * 3.17, -2.43 + i * .55, -side * math.pi / 2))
    for x in (-1.91, -.028, 1.854):
        table(g, x, 2.31, 1.874, .77)
    positions.extend((-2.49 + i * .704, 2.92, 0.) for i in range(8))
    for pose in positions:
        chair(g, *pose)
    # The diagonal specifies the screen size. Other fittings use photo proportions.
    display(g, (0., 4.268, 2.075), 110, 0.)
    for placement, angle in (((-4.078, -.09, 2.03), math.pi / 2),
                             ((4.078, -.07, 2.03), -math.pi / 2),
                             ((1.90, -4.481, 2.03), math.pi)):
        display(g, placement, 65, angle)
    for x in (-4.06, 4.06):
        g.box('wall_speakers', 'coffer_white', (x, 2.84, 2.49), (.108, .196, .84))
    for z, width, height in ((.032, .684, .064), (.51, .579, .932), (.999, .715, .055), (1.106, .682, .144)):
        g.box('front_lectern', 'dark_electronics', (-1.94, 3.81, z), (width, .539, height))
    g.box('lectern_oak_edge', 'oak_trim', (-1.94, 3.81, 1.030), (.725, .549, .024))
    g.box('lectern_control_screen', 'screen_glass', (-2.10, 3.80, 1.186), (.275, .181, .024))
    g.box('reading_plate', 'coffer_white', (-1.18, 2.39, .7795), (.29, .205, .006))
    return positions


def display(g, center, inches, angle):
    diag = inches * .0254
    width, height = diag * 16 / math.sqrt(337), diag * 9 / math.sqrt(337)
    x, y, z = center
    dx, dy = math.sin(angle), -math.cos(angle)
    g.box('display_mounts', 'dark_electronics', (x, y - dy*.038, z), (width*.47, .112, height*.45), angle)
    g.box('display_bezels', 'dark_electronics', center, (width + .036, .071, height + .036), angle)
    g.box('display_panels', 'screen_glass', (x + dx*.038, y + dy*.038, z), (width, .013, height), angle)
    g.box('screen_camera_bases', 'dark_electronics', (x, y, z + height/2 + .052), (.128, .11, .061), angle)
    g.box('display_camera_heads', 'dark_electronics', (x + dx*.022, y + dy*.022, z + height/2 + .121),
          (.101, .084, .092), angle)


def bvh(objects):
    vs, fs = [], []
    for obj in objects:
        offset = len(vs)
        vs.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        fs.extend(tuple(offset + index for index in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vs, fs)


def verify_fit():
    objects = list(bpy.data.collections[COLLECTION].objects)
    surfaces = {obj.name.removeprefix(PREFIX): obj for obj in objects}
    for obj in objects:
        obj.data.calc_loop_triangles()
    furniture = bvh(obj for obj in objects if any(keyword in obj.name for keyword in (
        'chair_', 'meeting_table_legs', 'oak_tabletops', 'lectern')))
    floor = bvh(obj for obj in objects if obj.name.startswith((PREFIX+'carpet_tiles', PREFIX+'floor_support')))
    ceiling = bvh([surfaces['continuous_ceiling']])
    sides = bvh([surfaces['window_wall']])
    route_samples = 0
    for position in ((-.6, -3.75), (0., -2.88), (0., -1.93), (0., -.38), (0., 1.17), (-1.75, 1.56), (1.75, 1.56)):
        for xo in (-.19, 0., .19):
            for yo in (-.19, 0., .19):
                x, y = position[0]+xo, position[1]+yo
                assert floor.ray_cast((x, y, .3), (0, 0, -1), .35)[0] is not None
                assert furniture.ray_cast((x, y, .015), (0, 0, 1), 1.99)[0] is None
                assert abs(ceiling.ray_cast((x, y, 1.50), (0, 0, 1), 3.)[0].z - CEILING) < .001
                route_samples += 1
    for sign, openings in ((-1, WEST_WINDOWS), (1, EAST_WINDOWS)):
        for low, high in openings:
            for z in (1.23, 1.64, 2.12, 2.55, 2.84):
                assert sides.ray_cast((sign*3.7, (low+high)/2, z), (sign, 0, 0), 1.)[0] is None
    seat = surfaces['chair_seats'].data
    screens = surfaces['display_panels'].data
    assert len(seat.polygons) == 24 * 6 and len(screens.polygons) == 4 * 6
    assert all(mat.get('webClosedGlazing') and mat['webOpacity'] == .16 for mat in surfaces['window_glazing'].data.materials)
    floor_samples = 0
    for name in ('meeting_table_legs', 'oak_chair_legs'):
        for vertex in surfaces[name].data.vertices:
            x, y, z = vertex.co
            if abs(z) < .0001:
                assert abs(floor.ray_cast((x, y, .041), (0, 0, -1), .08)[0].z) < .0031
                floor_samples += 1
    triangles = sum(len(obj.data.loop_triangles) for obj in objects)
    assert triangles < 10500
    return {'photographedArrangementSeats': 24, 'screens': 4, 'mainDisplayDiagonalInches': 110,
            'windowOpenings': 3, 'furnitureFootSamples': floor_samples, 'interiorClearanceSamples': route_samples,
            'triangles': triangles, 'textures': 0, 'approximateRoomDimensionsMetres': [8.4, 9.2, 3.50]}


def gallery():
    def web(point):
        return [point[0], point[2], -point[1]]
    return [{'code': 'OLD', 'spaceId': SPACE_ID, 'name': name, 'label': title,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, title, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    evidence = read(DATA / 'sources.json')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    scene.unit_settings.system = 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, 'OLD.MG.01A'
    g = RoomGeometry(collection, PREFIX)
    material_palette(g)
    carpet_floor(g)
    window_wall(g, -1, WEST_WINDOWS)
    window_wall(g, 1, EAST_WINDOWS)
    end_walls_and_coffers(g)
    seating_and_displays(g)
    objects = g.finish()
    for obj in objects:
        obj['buildingCode'], obj['floorId'], obj['study'] = 'OLD', 'MG', 'OLD.MG.01A'
    bpy.context.view_layer.update()
    fit, views = verify_fit(), gallery()
    space = {'code': 'OLD', 'id': SPACE_ID, 'label': LABEL, 'scope': SCOPE, 'collection': COLLECTION,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 333, 'building': 'OLD', 'roomCode': 'OLD.MG.01A', 'level': 'MG', 'scope': SCOPE,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in
                         [Path(__file__), DATA / 'sources.json',
                          *(ROOT / ref['path'] for ref in evidence['references'] if 'path' in ref)]},
        'sources': evidence['references'], 'limitations': evidence['limitations'], 'space': space,
        'fit': fit, 'gallerySuggestions': views,
    })
    print('OLD333_VERA_ROOM_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'natural_daylight')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.78, .845, .94, 1.)
    background.inputs['Strength'].default_value = .35
    scene.view_settings.view_transform = 'AgX'
    lamps = (((-4.02, -2.05, 2.44), (0, -.72, 1.3), 135., 1.56, (.91,.953,1.)),
             ((-4.02, 1.99, 2.42), (0, .25, 1.3), 150., 1.55, (.91,.953,1.)),
             ((4.02, 2.43, 2.38), (0, 2.04, 1.23), 98., 1.46, (.91,.953,1.)),
             ((0, -2.16, 3.29), (0, -1.24, .65), 224., 3.16, (1.,.969,.89)),
             ((0, 2.17, 3.29), (0, 2.63, .78), 232., 3.18, (1.,.969,.89)))
    for index, (point, target, amount, size, colour) in enumerate(lamps):
        name = PREFIX + f'light_{index}'
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = amount, size, colour
        obj = bpy.data.objects.new(name, lamp)
        scene.collection.objects.link(obj)
        obj.location = point
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX+'camera', bpy.data.cameras.new(PREFIX+'camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 20, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 760
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256'] and sha(BASE) == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    assert verify_fit() == audit['fit'] and not any(image.source == 'FILE' for image in bpy.data.images)
    views = render_views(scene)
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus = bpy.data.scenes['00_CAMPUS_COMPLETE']
    campus_members = set(campus.objects.keys())
    room = component_destination(audit, COLLECTION)
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert set(available.objects) == set(audit['addedObjects'])
        incoming.objects = audit['addedObjects']
    for obj in incoming.objects:
        room.objects.link(obj)
    bpy.context.window.scene = bpy.data.scenes[SCENE]
    bpy.context.view_layer.update()
    assert set(campus.objects.keys()) == campus_members and verify_fit() == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
        'gallerySuggestions': audit['gallerySuggestions'],
    })
    print('OLD333_VERA_ROOM_REOPENED', flush=True)


if __name__ == '__main__':
    build()

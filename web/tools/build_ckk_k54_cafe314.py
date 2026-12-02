"""Build the Cheng Kin Ku Building ground-floor K54 café in Blender."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


BASE = ROOT / 'result/blender/v313-verified/LSE_campus_detailed_v313.blend'
BASE_SHA = '08789f72529ac0aa15c30ec30c7529959e65b9cffe9caf8cfd293243a0c2d8de'
OUT = ROOT / 'result/blender/ckk-k54-cafe314'
COMPONENT = OUT / 'component.blend'
SOURCE = ROOT / 'data/collections/ckk-k54-cafe314/sources.json'
COLLECTION = 'CKK_K54_CAFE314_study'
SCENE = 'ROOM314_CKK_K54_CAFE'
PREFIX = 'CKK314_K54_'
SPACE_ID = 'ckk-k54'
ROOM_CODE = 'CKK.G K54'
LABEL = 'K54 · 首层'
SCOPE = ('根据LSE Food官方视频复原沿街座席、深色格栅柜台、玻璃展柜和木吧凳。'
         '房间尺度、家具摆位和短门厅衔接为估算。')

WIDTH, DEPTH, CEILING = 13.80, 9.86, 3.53
STREET_DOOR = (.51, 1.60, 2.62)
LOBBY_DOOR = (.49, 1.36, 2.21)
WINDOWS = (1.94, 4.29, 6.54, 8.75, 10.98, 13.57)
TABLES = ((3.25, 1.52), (5.73, 1.57), (8.21, 1.52), (10.69, 1.57), (12.58, 3.55))
STOOLS = (6.05, 6.82, 7.58)
VIEWS = (
    ('ckk-k54-counter-interior', '深色格栅与玻璃展柜',
     (5.13, .88, 1.67), (8.68, 6.04, 1.76), 53),
    ('ckk-k54-window-interior', '沿街玻璃与用餐座席',
     (12.25, 5.46, 1.65), (5.10, .97, 1.56), 58),
)
FINISHES = {
    'stone': ((.61, .59, .535), .83), 'wall': ((.529, .508, .465), .79),
    'lintel': ((.567, .587, .585), .74), 'soffit': ((.748, .742, .689), .78),
    'floor_a': ((.557, .509, .426), .84), 'floor_b': ((.529, .486, .407), .83),
    'floor_c': ((.585, .538, .453), .84), 'joint': ((.231, .219, .185), .86),
    'paving': ((.291, .317, .315), .82), 'granite': ((.228, .247, .241), .79),
    'charcoal': ((.027, .030, .028), .74), 'black_metal': ((.018, .024, .027), .43),
    'stainless': ((.373, .419, .448), .34), 'charcoal_wood': ((.026, .019, .016), .72),
    'rib_a': ((.032, .026, .022), .61), 'rib_b': ((.029, .023, .019), .64),
    'rib_c': ((.036, .028, .024), .61), 'case_base': ((.154, .190, .189), .40),
    'limestone_top': ((.815, .803, .747), .34), 'white_top': ((.788, .779, .737), .43),
    'oak': ((.486, .266, .094), .55), 'red': ((.326, .007, .005), .61),
    'glass': ((.961, .984, .978), .047), 'partition': ((.695, .813, .835), .25),
    'opal': ((.956, .832, .639), .47), 'sign': ((.778, .957, .963), .35),
    'menu_blue': ((.040, .065, .585), .55), 'menu_accent': ((.665, .045, .204), .57),
    'paper': ((.607, .480, .301), .77), 'bottle': ((.639, .257, .086), .39),
    'leaf': ((.132, .296, .079), .68), 'amber': ((.680, .410, .128), .47),
}


def finishes(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for name, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1.)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name in ('stainless', 'amber', 'black_metal'):
            shader.inputs['Metallic'].default_value = .72 if name != 'black_metal' else .31
        if name in ('glass', 'partition'):
            shader.inputs['Transmission Weight'].default_value = .97 if name == 'glass' else .67
            shader.inputs['IOR'].default_value = 1.45
            material['webOpacity'] = .14 if name == 'glass' else .38
            material['webClosedGlazing'] = True
        if name in ('opal', 'sign', 'menu_blue', 'menu_accent'):
            shader.inputs['Emission Color'].default_value = (*color, 1.)
            shader.inputs['Emission Strength'].default_value = .40 if name.startswith('menu') else .85
            material['webEmission'] = True
        geometry.materials[name] = material


def rectangle(geometry, family, material, x0, x1, y0, y1, z0, z1):
    geometry.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
                 (x1 - x0, y1 - y0, z1 - z0))


def cylinder(geometry, family, material, x, y, z, radius, height, sides=16):
    outline = [(x + radius * math.cos(i * math.tau / sides),
                y + radius * math.sin(i * math.tau / sides)) for i in range(sides)]
    geometry.prism(family, material, outline, z, height)


def flooring(geometry):
    rectangle(geometry, 'floor_substrate', 'joint', 0, WIDTH, 0, DEPTH, -.148, -.004)
    pitch, gap = .572, .004
    for row in range(math.ceil(DEPTH / pitch)):
        for col in range(math.ceil(WIDTH / pitch)):
            x0, y0 = col * pitch, row * pitch
            x1, y1 = min(x0 + pitch, WIDTH), min(y0 + pitch, DEPTH)
            if min(x1 - x0, y1 - y0) <= gap:
                continue
            key = ('porcelain_floor_tiles', ('floor_a', 'floor_b', 'floor_c')[(13 * col + 19 * row) % 3])
            vertices, faces = geometry.batches.setdefault(key, ([], []))
            start = len(vertices)
            vertices.extend(((x0 + gap, y0 + gap, 0.), (x1, y0 + gap, 0.),
                             (x1, y1, 0.), (x0 + gap, y1, 0.)))
            faces.append(tuple(range(start, start + 4)))
    rectangle(geometry, 'vestibule_floor', 'paving', 0, 2.62, DEPTH, 11.28, -.12, 0)
    rectangle(geometry, 'street_paving', 'paving', -.31, WIDTH + .30, -2.01, -.16, -.27, -.154)
    rectangle(geometry, 'street_step', 'granite', .29, 1.80, -.42, .02, -.154, 0)
    for x in range(1, 13):
        rectangle(geometry, 'street_joints', 'joint', x, x + .010, -2.01, -.43, -.154, -.151)


def opened_leaf(geometry, x, y, width, height, direction):
    thin = .055
    geometry.box('open_door_glazing', 'glass', (x, y + direction * width * .5, height * .52),
                 (.022, width - .078, height - .20))
    for dy in (.019, width - .021):
        geometry.box('open_door_stiles', 'black_metal', (x, y + direction * dy, height * .50),
                     (thin, .048, height))
    for z in (.055, height - .044):
        geometry.box('open_door_rails', 'black_metal', (x, y + direction * width * .5, z),
                     (thin, width, .104 if z < 1. else .090))
    for offset in (-.064, .064):
        position = x + offset, y + direction * (width - .125)
        geometry.tube('open_door_handles', 'stainless', (*position, .87), (*position, 1.31), .017)
        for z in (.90, 1.28):
            geometry.tube('open_door_handles', 'stainless', (*position, z), (x, position[1], z), .014)


def frontage(geometry):
    lo, hi, door_top = STREET_DOOR
    rectangle(geometry, 'street_stone_piers', 'stone', -.08, lo - .027, -.29, .07, -.157, CEILING)
    rectangle(geometry, 'street_stone_piers', 'stone', hi + .027, WINDOWS[0], -.29, .07, -.157, CEILING)
    rectangle(geometry, 'street_stone_piers', 'stone', WINDOWS[-1], WIDTH + .08, -.29, .07, -.157, CEILING)
    rectangle(geometry, 'stone_window_header', 'stone', lo, WIDTH, -.27, .07, 3.22, CEILING)
    rectangle(geometry, 'granite_window_base', 'granite', WINDOWS[0], WINDOWS[-1], -.19, .12, -.151, .284)
    for x in WINDOWS:
        rectangle(geometry, 'street_mullions', 'black_metal', x - .033, x + .033, -.082, .084, .284, 3.22)
    for a, b in zip(WINDOWS, WINDOWS[1:]):
        for z in (.307, 2.37, 3.197):
            rectangle(geometry, 'street_transoms', 'black_metal', a, b, -.053, .077, z - .027, z + .027)
        for low, high in ((.334, 2.343), (2.397, 3.17)):
            rectangle(geometry, 'street_glazing', 'glass', a + .034, b - .034, -.017, .007, low, high)
    for x in (lo - .022, hi + .022):
        rectangle(geometry, 'street_door_jambs', 'black_metal', x - .024, x + .024, -.17, .10, 0, 3.19)
    for z in (door_top, 3.18):
        rectangle(geometry, 'street_door_transom', 'black_metal', lo, hi, -.09, .093, z, z + .054)
    rectangle(geometry, 'street_door_fanlight', 'glass', lo, hi, -.014, .009, door_top + .055, 3.179)
    opened_leaf(geometry, lo - .035, .025, hi - lo - .026, door_top - .022, 1)


def enclosure(geometry):
    rectangle(geometry, 'painted_side_wall', 'wall', WIDTH - .06, WIDTH + .12, .084, DEPTH, 0, CEILING)
    rectangle(geometry, 'partition_curb', 'lintel', -.115, .054, .083, 7.06, 0, .139)
    rectangle(geometry, 'painted_side_return', 'wall', -.12, .06, 7.06, 11.28, 0, CEILING)
    rectangle(geometry, 'partition_head', 'wall', -.13, .077, .06, 7.06, 2.99, CEILING)
    for y in (.09, 1.71, 3.42, 5.21, 7.04):
        rectangle(geometry, 'partition_jambs', 'black_metal', -.075, .058, y - .028, y + .028, .14, 2.99)
    for lo, hi in ((.118, 1.683), (1.738, 3.393), (3.448, 5.183), (5.238, 7.012)):
        rectangle(geometry, 'side_frosted_glass', 'partition', -.021, .001, lo, hi, .14, 2.99)
    lo, hi, top = LOBBY_DOOR
    for a, b in ((0., lo - .036), (hi + .036, WIDTH)):
        rectangle(geometry, 'arrival_partition', 'wall', a, b, DEPTH - .063, DEPTH + .108, 0, CEILING)
    rectangle(geometry, 'arrival_partition', 'wall', lo, hi, DEPTH - .063, DEPTH + .108, top + .05, CEILING)
    for x in (lo - .019, hi + .019):
        rectangle(geometry, 'arrival_door_jambs', 'black_metal', x - .018, x + .018,
                  DEPTH - .079, DEPTH + .112, 0, top + .050)
    rectangle(geometry, 'arrival_door_head', 'black_metal', lo, hi, DEPTH - .079, DEPTH + .112, top, top + .05)
    opened_leaf(geometry, lo - .039, DEPTH - .062, hi - lo - .025, top - .025, -1)
    rectangle(geometry, 'vestibule_wall', 'wall', 2.61, 2.77, DEPTH, 11.28, 0, CEILING)
    rectangle(geometry, 'vestibule_ceiling', 'soffit', 0, 2.66, DEPTH, 11.28, CEILING, CEILING + .115)
    rectangle(geometry, 'room_ceiling', 'soffit', -.082, WIDTH + .085, -.085, DEPTH, CEILING, CEILING + .117)


def ribbed_perimeter(geometry, name, bounds, z0, z1, skip=()):
    x0, x1, y0, y1 = bounds
    ribs = ('rib_a', 'rib_b', 'rib_c')
    bands = ((x0, x1, y0, 0), (x0, x1, y1, 0), (y0, y1, x0, 1), (y0, y1, x1, 1))
    for index, (a, b, across, axis) in enumerate(bands):
        if index in skip:
            continue
        spacing = .063
        for item in range(int((b - a) / spacing)):
            along = a + .035 + item * spacing
            x, y = (along, across) if axis == 0 else (across, along)
            geometry.box(name, ribs[(item * 7 + index) % 3], (x, y, (z0 + z1) * .5),
                         (.028, .026, z1 - z0))


def ceiling(geometry):
    for y0, y1 in ((.24, 3.22), (4.39, DEPTH - .14)):
        rectangle(geometry, 'black_acoustic_ceiling', 'charcoal', .18, WIDTH - .13, y0, y1, 3.474, CEILING)
        for index in range(118):
            x = .23 + index * .114
            rectangle(geometry, 'black_ceiling_ribs', 'black_metal', x, x + .029, y0, y1, 3.455, 3.474)
    for y in (3.56, 3.64, 3.72):
        rectangle(geometry, 'ceiling_return_air_slots', 'black_metal', 3.03, 9.72, y, y + .023, 3.513, 3.532)
    for x in (1.26, 3.84, 6.39, 8.94, 11.50, 12.86):
        for y in (1.14, 4.86):
            cylinder(geometry, 'black_downlight_housings', 'black_metal', x, y, 3.285, .118, .172)
            cylinder(geometry, 'downlight_diffusers', 'opal', x, y, 3.277, .087, .011)


def service_counter(geometry):
    x0, x1, y0, y1 = 5.16, 10.98, 5.60, 8.25
    rectangle(geometry, 'servery_toe_kick', 'case_base', x0 + .015, x1 - .015, y0 + .016, y1 - .016, 0, .106)
    rectangle(geometry, 'servery_cabinets', 'charcoal_wood', x0, x1, y0, y1, .100, .911)
    ribbed_perimeter(geometry, 'servery_timber_ribs', (x0, x1, y0, y1), .109, .897)
    rectangle(geometry, 'ivory_counter_surface', 'limestone_top', x0 - .076, x1 + .073, y0 - .066, y1 + .066, .909, .960)
    for x in (5.35, 10.72):
        rectangle(geometry, 'canopy_anchor_posts', 'charcoal', x - .145, x + .145, 7.99, 8.27, .960, 3.50)
    a, b, c, d = 5.04, 11.14, 5.52, 8.41
    rectangle(geometry, 'canopy_body', 'charcoal_wood', a, b, c, d, 2.42, 3.46)
    ribbed_perimeter(geometry, 'canopy_timber_ribs', (a, b, c, d), 2.445, 3.455)
    for y in (c + .23, d - .24):
        rectangle(geometry, 'canopy_light_channels', 'opal', a + .237, b - .23, y, y + .047, 2.410, 2.424)
    for x in (a + .222, b - .25):
        rectangle(geometry, 'canopy_light_channels', 'opal', x, x + .042, c + .241, d - .24, 2.410, 2.424)

    rectangle(geometry, 'window_perch_counter', 'oak', 4.62, x0, 5.68, 7.99, 1.044, 1.095)
    rectangle(geometry, 'perch_timber_trim', 'charcoal_wood', 5.063, x0, 5.69, 7.98, .96, 1.044)
    for y in STOOLS:
        geometry.box('square_oak_stool_seats', 'oak', (4.17, y, .754), (.39, .37, .041))
        for dx, dy in ((-.163, -.155), (-.163, .155), (.163, -.155), (.163, .155)):
            foot_x, foot_y = 4.17 + dx * 1.15, y + dy * 1.15
            geometry.tube('stool_slender_oak_legs', 'oak',
                          (foot_x, foot_y, .018),
                          (4.17 + dx, y + dy, .749), .020)
            cylinder(geometry, 'stool_floor_glides', 'charcoal', foot_x, foot_y, 0, .022, .022, 8)
        for side in (-1, 1):
            geometry.tube('stool_oak_cross_braces', 'oak', (3.993, y + side * .166, .251),
                          (4.347, y + side * .166, .251), .014)
    for x in (6.64, 8.15, 9.66):
        geometry.box('rear_cabinet_bases', 'charcoal', (x, 9.31, .438), (1.48, .67, .874))
    rectangle(geometry, 'rear_stainless_worktop', 'stainless', 5.84, 10.45, 8.96, 9.70, .862, .919)
    rectangle(geometry, 'rear_washable_splashback', 'stainless', 5.84, 10.45, 9.72, 9.747, .919, 2.11)


def cases(geometry):
    a, b, c, d = 7.69, 10.82, 5.63, 6.37
    rectangle(geometry, 'display_case_plinth', 'case_base', a, b, c, d, .960, 1.021)
    for x in (a, a + (b - a) / 2, b):
        rectangle(geometry, 'display_case_uprights', 'stainless', x - .017, x + .017, c, c + .046, 1.021, 1.775)
    for x in (a, b - .012):
        rectangle(geometry, 'display_case_end_glass', 'glass', x, x + .012, c + .034, d, 1.021, 1.764)
    for z in (1.014, 1.38, 1.76):
        rectangle(geometry, 'display_shelf_glass', 'glass', a, b, c + .008, d, z, z + .014)
        rectangle(geometry, 'display_shelf_chrome', 'stainless', a, b, c, c + .034, z, z + .022)
        if z > 1.10:
            rectangle(geometry, 'display_shelf_lighting', 'opal', a + .020, b - .020, c + .045, c + .062, z - .013, z)
    rectangle(geometry, 'display_case_front_glass', 'glass', a + .014, b - .015, c + .015, c + .027, 1.040, 1.76)
    for index in range(12):
        x = a + .155 + .241 * index
        for y, z in ((c + .213, 1.030), (c + .485, 1.394)):
            cylinder(geometry, 'display_takeaway_cups', 'paper' if z > 1.2 else 'bottle', x, y, z, .081, .124, 10)
            cylinder(geometry, 'display_takeaway_lids', 'white_top', x, y, z + .124, .086, .018, 10)
    for x in (5.59, 6.16, 6.73, 7.30):
        rectangle(geometry, 'flush_hot_tray_rims', 'stainless', x - .252, x + .252, 5.79, 6.24, .957, .977)
        rectangle(geometry, 'hot_tray_insets', 'charcoal', x - .209, x + .209, 5.83, 6.20, .977, .991)
        for index in range(5):
            geometry.box('hot_tray_colour', 'leaf' if x > 6.5 else 'amber',
                         (x - .136 + index * .066, 5.998, 1.004), (.058, .225, .035), index % 3 * .09)
    for x in (5.22, 7.55):
        geometry.tube('hot_case_supports', 'stainless', (x, 5.71, .962), (x, 5.71, 1.51), .034)
    rectangle(geometry, 'hot_case_glass', 'glass', 5.22, 7.55, 5.710, 5.724, 1.19, 1.50)
    rectangle(geometry, 'hot_case_shelf', 'glass', 5.22, 7.55, 5.71, 6.25, 1.491, 1.514)


def seating(geometry):
    for index, (x, y) in enumerate(TABLES):
        radius = .454 if index != 4 else .426
        cylinder(geometry, 'pale_cafe_tabletops', 'white_top', x, y, .724, radius, .038, 28)
        cylinder(geometry, 'cafe_table_steel_pedestals', 'stainless', x, y, .035, .043, .695)
        cylinder(geometry, 'cafe_table_pedestal_feet', 'stainless', x, y, 0., .255, .035, 22)
        for direction in (-1., 1.):
            cx = x + direction * .743
            geometry.box('cafe_red_chair_seats', 'red', (cx, y, .451), (.416, .425, .042))
            geometry.box('cafe_red_chair_backs', 'red', (cx + direction * .201, y, .677), (.045, .432, .386))
            for dx, dy in ((-.158, -.163), (-.158, .163), (.158, -.163), (.158, .163)):
                foot_x, foot_y = cx + 1.10 * dx, y + 1.10 * dy
                geometry.tube('cafe_chair_chrome_legs', 'stainless', (foot_x, foot_y, .013),
                              (cx + dx, y + dy, .446), .014)
                cylinder(geometry, 'cafe_chair_floor_glides', 'charcoal', foot_x, foot_y, 0., .015, .016, 8)
                if direction * dx > 0:
                    geometry.tube('cafe_chair_back_stays', 'stainless', (cx + dx, y + dy, .434),
                                  (cx + direction * .203, y + dy, .675), .014)
        if index in (0, 2, 3):
            cylinder(geometry, 'table_lamp_brass_bases', 'amber', x, y, .762, .073, .018)
            geometry.tube('table_lamp_brass_stems', 'amber', (x, y, .78), (x, y, 1.006), .009)
            cylinder(geometry, 'table_lamp_shades', 'opal', x, y, .993, .074, .096, 12)


def lettering(collection, material, name, body, x, y, z, size, slant=0.):
    curve = bpy.data.curves.new(PREFIX + name, 'FONT')
    curve.body, curve.size, curve.shear, curve.extrude = body, size, slant, .0025
    curve.resolution_u = 5
    curve.materials.append(material)
    temp = bpy.data.objects.new(curve.name, curve)
    collection.objects.link(temp)
    temp.rotation_euler[0] = math.pi / 2
    temp.location = (x, y, z)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(temp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    mesh.name = PREFIX + name
    surface = bpy.data.objects.new(mesh.name, mesh)
    collection.objects.link(surface)
    surface.matrix_world = temp.matrix_world.copy()
    bpy.data.objects.remove(temp, do_unlink=True)
    bpy.data.curves.remove(curve)
    return surface


def signs(geometry, collection):
    rectangle(geometry, 'portrait_menu_frame', 'black_metal', 8.91, 9.43, 6.59, 6.646, 1.858, 2.414)
    rectangle(geometry, 'portrait_menu_screen', 'menu_blue', 8.925, 9.415, 6.580, 6.589, 1.875, 2.398)
    rectangle(geometry, 'portrait_menu_footer', 'menu_accent', 8.925, 9.415, 6.575, 6.580, 1.875, 1.937)
    items = (
        ('canopy_monogram', 'K', 7.001, 5.503, 2.689, .590, .18),
        ('canopy_name_top', 'Fifty', 7.477, 5.503, 2.889, .196, .13),
        ('canopy_name_bottom', 'Four', 7.436, 5.503, 2.701, .196, .13),
        ('menu_title', 'K-Fusion Bowl', 8.950, 6.572, 2.301, .057, .0),
        ('menu_first_line', 'Build your own', 8.950, 6.572, 2.222, .047, .0),
        ('menu_foot', 'K Fifty Four', 8.953, 6.569, 1.893, .038, .08),
    )
    return [lettering(collection, geometry.materials['sign'], *item) for item in items]


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def fit():
    scene = activate()
    objects = set(bpy.data.collections[COLLECTION].objects)
    assert objects == set(scene.objects) and all(obj.type == 'MESH' for obj in objects)
    campus = bpy.data.scenes.get('00_CAMPUS_COMPLETE')
    assert campus is None or all(obj.name not in campus.objects for obj in objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def cast(a, b, family=''):
        start, end = Vector(a), Vector(b)
        direction = end - start
        hit, position, _, _, obj, _ = scene.ray_cast(graph, start, direction.normalized(), distance=direction.length)
        if family:
            assert hit and obj.name.startswith(PREFIX + family), (a, b, family, obj)
        else:
            assert not hit, (a, b, obj)
        return position

    for (lo, hi, top), y in ((STREET_DOOR, .0), (LOBBY_DOOR, DEPTH)):
        for part in (.18, .50, .82):
            x = lo + part * (hi - lo)
            for z in (.105, .77, 1.52, top - .11):
                cast((x, y - .28, z), (x, y + .30, z))
        cast(((lo + hi) * .5, y + .23, .098), ((lo + hi) * .5, y + .23, -.034),
             'porcelain_floor_tiles' if y == 0 else 'vestibule_floor')
    for a, b in zip(WINDOWS, WINDOWS[1:]):
        for z in (1.21, 2.82):
            cast(((a + b) * .5, .26, z), ((a + b) * .5, -.28, z), 'street_glazing')
        cast((b, .27, 1.72), (b, -.27, 1.72), 'street_mullions')
    for x in (.88, 1.18, 1.48):
        for z in (.18, 1., 1.66):
            cast((x, 1.71, z), (x, DEPTH - .50, z))
    for y in (4.11, 4.46, 4.83):
        for z in (.18, 1., 1.66):
            cast((2.03, y, z), (10.90, y, z))
    for x, y in TABLES:
        cast((x + .138, y, .837), (x + .138, y, .705), 'pale_cafe_tabletops')
        cast((x - .11, y, .46), (x + .11, y, .46), 'cafe_table_steel_pedestals')
        for direction in (-1., 1.):
            cx = x + direction * .743
            cast((cx, y, .579), (cx, y, .395), 'cafe_red_chair_seats')
            cast((cx + .118, y + .172, .214), (cx + .225, y + .172, .214), 'cafe_chair_chrome_legs')
    for y in STOOLS:
        cast((4.17, y, .838), (4.17, y, .704), 'square_oak_stool_seats')
        cast((4.29, y + .170, .282), (4.402, y + .170, .282), 'stool_slender_oak_legs')
    for part, count in (('cafe_chair_floor_glides', 8 * len(TABLES)), ('stool_floor_glides', 4 * len(STOOLS))):
        glides = bpy.data.objects[PREFIX + part].data.vertices
        assert len(glides) == count * 16
        assert sum(abs(vertex.co.z) < .00001 for vertex in glides) == count * 8
    for x in (8.14, 9.46, 10.36):
        cast((x, 5.39, 1.23), (x, 5.65, 1.23), 'display_case_front_glass')
        cast((x, 5.41, .48), (x, 5.65, .48), 'servery_')
    for _, _, eye, target, _ in VIEWS:
        cast(eye, Vector(eye).lerp(Vector(target), .05))
    triangles = sum(len(poly.vertices) - 2 for obj in objects for poly in obj.data.polygons)
    assert 6500 < triangles < 26000, triangles
    return {'clearDoorwayProbes': 24, 'thresholdFloorProbes': 2, 'streetWindowProbes': 10,
            'mullionProbes': 5, 'clearPublicAisleProbes': 18, 'modeledTables': len(TABLES),
            'modeledDiningChairs': 2 * len(TABLES), 'modeledPerchStools': len(STOOLS),
            'furnitureSupportProbes': len(TABLES) * 3 + len(STOOLS),
            'floorContactGlides': 8 * len(TABLES) + 4 * len(STOOLS),
            'clearCaseAndBaseProbes': 6, 'cameraNearProbes': len(VIEWS),
            'triangles': triangles, 'objects': len(objects), 'addedImages': 0}


def gallery():
    def web(point):
        return [point[0], point[2], -point[1]]

    return [{'code': 'CKK', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    sources = read(SOURCE)
    assert sources['roomCode'] == ROOM_CODE and sources['spaceId'] == SPACE_ID
    assert all(sha(ROOT / item['path']) == item['sha256'] for item in sources['evidence'])
    OUT.mkdir(parents=True, exist_ok=True)
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM_CODE
    bpy.context.window.scene = scene
    geometry = RoomGeometry(collection, PREFIX)
    finishes(geometry)
    for category in (flooring, frontage, enclosure, ceiling, service_counter, cases, seating):
        category(geometry)
    text_objects = signs(geometry, collection)
    objects = geometry.finish() + text_objects
    views = gallery()
    space = {'code': 'CKK', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    proof = fit()
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 314, 'building': 'CKK', 'roomCode': ROOM_CODE, 'level': 'G',
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'name': COLLECTION, 'scene': SCENE, 'kind': 'independent-room'},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {str(SOURCE.relative_to(ROOT)): sha(SOURCE),
                         **{item['path']: item['sha256'] for item in sources['evidence']}},
        'sources': sources['evidence'], 'additionalSources': sources['additionalSources'],
        'limitations': sources['limitations'], 'space': space, 'gallerySuggestions': views, 'fit': proof,
    })
    print('CKK314_K54_BUILT', proof, flush=True)


def render_review(scene):
    world = bpy.data.worlds.new(PREFIX + 'review_daylight')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (.65, .77, .92, 1.)
    world.node_tree.nodes['Background'].inputs[1].default_value = .46
    scene.world = world
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.23
    for index, (position, target, power, width, color) in enumerate((
        ((3.67, -.81, 2.21), (4.36, 5.03, 1.12), 704, 3.20, (.91, .952, 1.)),
        ((8.16, -.91, 2.34), (8.23, 5.67, 1.18), 897, 3.73, (.93, .971, 1.)),
        ((12.10, -.75, 2.40), (11.93, 4.92, 1.07), 586, 2.58, (.93, .970, 1.)),
        ((3.82, 3.36, 3.34), (5.03, 4.15, .85), 476, 2.45, (1., .956, .878)),
        ((9.28, 3.70, 3.23), (8.88, 4.71, 1.06), 576, 2.70, (1., .963, .906)),
        ((8.45, 6.66, 2.371), (8.46, 6.26, .96), 212, 1.95, (1., .884, .727)),
        ((7.61, 8.96, 3.27), (7.81, 8.74, 1.19), 383, 2.36, (1., .944, .845)),
        ((1.77, 10.68, 3.23), (.72, 9.58, 1.15), 188, 1.43, (1., .932, .894)),
    )):
        lamp = bpy.data.lights.new(PREFIX + f'review_light_{index}', 'AREA')
        lamp.energy, lamp.size, lamp.color = power, width, color
        obj = bpy.data.objects.new(lamp.name, lamp)
        scene.collection.objects.link(obj)
        obj.visible_camera = False
        obj.visible_glossy = False
        obj.visible_transmission = False
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y = 1200, 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    finished = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        finished[str(path.relative_to(ROOT))] = sha(path)
    return finished


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256']
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(scene.objects) == set(bpy.data.objects)
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects
            for mat in obj.data.materials} == audit['newMaterialGraphs']
    proof = fit()
    assert proof == audit['fit']
    views = render_review(scene)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': proof,
        'views': views, 'gallerySuggestions': gallery(),
    })
    print('CKK314_K54_REOPENED', proof, flush=True)


if __name__ == '__main__':
    build()

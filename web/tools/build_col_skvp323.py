"""Build and independently reopen the photographed SKVP service bay at Garrick."""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v322-verified/LSE_campus_detailed_v322.blend'
BASE_SHA = 'd5f482c227133c937016ac220df42917f2520bcdab9d3c76341d8a8dd55c365c'
OUT = ROOT / 'result/blender/col-skvp323'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'COL_SKVP323_study'
SCENE = 'ROOM323_COL_SKVP'
PREFIX = 'COL_SKVP323_'
ROOM = 'SKVP, Garrick lower-ground service bay'
SPACE_ID = 'col-skvp'
LABEL = 'Garrick地下层SKVP'
SCOPE = '依据校方同址实照复原Columbia House地下层SKVP的点餐窗、木货架和近侧餐桌。'
PHOTO_PAGE = 'https://food.lse.ac.uk/story/23552679/lse-food-outlets-are-open-to-the-public'
MENU_PAGE = 'https://food.lse.ac.uk/story/29549250/find-your-weekly-menu'
GUIDE = 'https://info.lse.ac.uk/current-students/estates-division/Assets/Documents/26-0096-Facilities-Guide-2026-27-high-res.PDF#page=41'
SOURCES = (
    ('data/collections/col-skvp323/food-lse-skvp-hall.jpg',
     '322c1e3da4b4e768d00912183013a16fb6929034aed6757f1b1059ec05c0548c',
     'https://campuslife-browzer-platform.s3.eu-west-2.amazonaws.com/images/9a1bd9628ecdb945404369ab72977d70',
     'LSE Food photograph of the service bays, cart and tables; EXIF original 2025-11-05'),
    ('data/collections/col-skvp323/skvp-operator.jpg',
     '7940a61285e385ecef9996be2d001a833668d2c7ddec29c28833f9f11fb2fa8c',
     'https://skvp.co.uk/wp-content/uploads/2025/10/IMG-20251118-WA0005.jpg',
     'Operator site identifies the Garrick branch, its street-level access and SKVP markings'),
)
VIEWS = (
    ('col-skvp-interior', 'SKVP点餐窗、木货架与餐桌', (1.65, -3.82, 1.76), (.15, 1.15, 1.40), 51),
    ('col-skvp-cart-interior', '带轮木货架与冷饮柜', (-.85, -2.40, 1.55), (1.05, 1.33, 1.30), 46),
)
TABLES = ((-2.63, -.76, .52), (.77, -2.12, .60))
CHAIRS = ((-3.11, -1.35, -2.42), (-1.99, -.99, -1.92), (.23, -2.70, 2.31),
          (.03, -1.83, 1.10), (1.53, -2.30, -1.70))
FLOOR_WOOD = ('floor_oak', 'floor_tan', 'floor_natural', 'floor_sand')
CART_ROWS = ((-.05, .77, (.23, .70, 1.15, 1.61)),
             (.80, 3.12, (.76, 1.19, 1.61)))


def linear_colour(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels)


def materials(geometry):
    palette = {
        'orange': ('dd521c', .83), 'black': ('262422', .67), 'flutes': ('332d27', .77),
        'adjacent': ('ebe7dd', .80), 'shadow': ('4a433a', .86), 'frosted': ('bbd3d5', .55),
        'counter': ('373431', .53), 'cabinet': ('ad7544', .62), 'shelf': ('bf8750', .61),
        'dark_oak': ('966038', .67), 'hood': ('684a41', .76), 'brick': ('975c45', .89),
        'brick_dark': ('794d3c', .92), 'brick_light': ('ac6e54', .91), 'mortar': ('8c7a68', .88),
        'floor_oak': ('ae967c', .77), 'floor_tan': ('a78b72', .77),
        'floor_natural': ('b29a81', .77), 'floor_sand': ('b9a48a', .77),
        'furniture_oak': ('be885a', .59), 'floor_base': ('725e4e', .85),
        'sign': ('ba4c4e', .56), 'lettering': ('fff0d7', .58), 'order_sign': ('e6a447', .67),
        'screen_warm': ('d99653', .62), 'screen_cool': ('89a4a3', .58),
        'paper': ('e9dfcf', .72), 'saffron': ('d9a342', .64), 'tomato': ('a43f34', .56),
        'blue': ('3e5d86', .58), 'green': ('558059', .64), 'purple': ('54475d', .65),
        'duct': ('84817a', .47), 'duct_band': ('95948d', .47), 'chrome': ('b3b2a8', .33),
        'fridge_glass': ('e2eef0', .15), 'fridge_white': ('b9ccd0', .49),
        'shelf_light': ('f6d6a0', .58), 'cool_light': ('daedf5', .60),
    }
    timber = {'cabinet', 'shelf', 'dark_oak', 'furniture_oak', *FLOOR_WOOD}
    for key, (hex_colour, roughness) in palette.items():
        color = linear_colour(hex_colour)
        material = bpy.data.materials.new(PREFIX + key)
        material.diffuse_color = (*color, 1)
        material.use_nodes = True
        nodes, links = material.node_tree.nodes, material.node_tree.links
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key in ('duct', 'duct_band', 'chrome'):
            shader.inputs['Metallic'].default_value = .56 if key == 'chrome' else .39
        if key == 'fridge_glass':
            shader.inputs['Transmission Weight'].default_value = .92
            shader.inputs['IOR'].default_value = 1.47
            material['webOpacity'] = .18
        if key in ('shelf_light', 'cool_light', 'screen_warm', 'screen_cool'):
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = .48 if 'light' in key else .19
            material['webEmission'] = True
        if key in timber:
            coord = nodes.new('ShaderNodeTexCoord')
            stretch = nodes.new('ShaderNodeVectorMath')
            stretch.operation = 'MULTIPLY'
            stretch.inputs[1].default_value = (.45, 12, 4) if key in FLOOR_WOOD else (9, 13, .40)
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 10.5
            noise.inputs['Detail'].default_value = 2.1
            tone = nodes.new('ShaderNodeValToRGB')
            for i, factor in enumerate((.80, 1.19)):
                tone.color_ramp.elements[i].color = (*(v * factor for v in color), 1)
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value = .18
            bump.inputs['Distance'].default_value = .0015
            links.new(coord.outputs['Object'], stretch.inputs[0])
            links.new(stretch.outputs['Vector'], noise.inputs['Vector'])
            links.new(noise.outputs['Fac'], tone.inputs['Fac'])
            links.new(tone.outputs[0], shader.inputs['Base Color'])
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
        geometry.materials[key] = material


def round_bar(g, family, key, start, end, radius, segments=16):
    start, end = Vector(start), Vector(end)
    axis = (end - start).normalized()
    u = axis.cross(Vector((0, 0, 1)))
    if u.length < .01:
        u = axis.cross(Vector((0, 1, 0)))
    u.normalize()
    v = axis.cross(u)
    vertices = [origin + radius * (u * math.cos(i * math.tau / segments) +
                                   v * math.sin(i * math.tau / segments))
                for origin in (start, end) for i in range(segments)]
    faces = [tuple(reversed(range(segments))), tuple(range(segments, 2 * segments))]
    faces.extend((i, (i + 1) % segments, (i + 1) % segments + segments, i + segments)
                 for i in range(segments))
    g.add(family, key, vertices, faces)


def wheel_rim(g, x, y, z, radius):
    segments = 28
    vertices = [(x + r * math.cos(i * math.tau / segments), depth,
                 z + r * math.sin(i * math.tau / segments))
                for depth in (y - .015, y + .015) for r in (radius + .016, radius - .016)
                for i in range(segments)]
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        a, b, c, d = i, i + segments, i + 2 * segments, i + 3 * segments
        w, x2, y2, z2 = j, j + segments, j + 2 * segments, j + 3 * segments
        faces.extend(((a, w, x2, b), (c, d, z2, y2), (w, a, c, y2), (b, x2, z2, d)))
    g.add('cart_wheel_rims', 'black', vertices, faces)


def floor(g):
    g.box('floor_base', 'floor_base', (-.13, -.85, -.104), (8.02, 6.08, .168))
    for row in range(24):
        y = -3.78 + .246 * row
        x = -4.16 - .43 * (row % 3)
        index = 0
        while x < 3.86:
            a, b = max(-4.14, x), min(3.88, x + 1.34)
            if b - a > .025:
                shade = FLOOR_WOOD[(row * 7 + index * 11 + index // 3) % len(FLOOR_WOOD)]
                g.box('wood_planks', shade, ((a + b) / 2, y, -.02), (b - a - .004, .242, .04))
            x += 1.34
            index += 1


def brick_pier(g):
    g.box('brick_pier_bedding', 'mortar', (3.40, 1.58, 1.46), (.58, .60, 2.92))
    bricks = ('brick', 'brick_dark', 'brick', 'brick_light', 'brick')
    for row in range(32):
        for i in range(4):
            x = 3.10 + .196 * i - .098 * (row % 2)
            a, b = max(3.11, x), min(3.69, x + .188)
            if b - a > .015:
                key = bricks[(row * 3 + i * 2) % len(bricks)]
                g.box('exposed_brick_pier', key, ((a + b) / 2, 1.270, .048 + .090 * row),
                      (b - a, .035, .080))


def service_wall(g):
    g.box('orange_header', 'orange', (-.48, 1.90, 2.485), (7.18, .30, .97))
    for left, right in ((-4.07, -3.97), (-3.30, -3.03), (-1.20, 3.11)):
        g.box('orange_jambs', 'orange', ((left + right) / 2, 1.90, 1.475),
              (right - left, .30, 1.05))
    g.box('orange_counter_apron', 'orange', (-.48, 1.83, .48), (7.18, .27, .96))
    g.box('black_counter_ledge', 'counter', (-2.47, 1.574, .935), (3.20, .38, .055))
    g.box('black_ribbed_counter', 'black', (-2.48, 1.687, .46), (3.20, .19, .92))
    for i in range(42):
        g.box('counter_vertical_flutes', 'flutes', (-4.041 + i * .076, 1.576, .463), (.019, .054, .865))
    for a, b in ((-3.98, -3.29), (-3.045, -1.186)):
        for z in (.953, 2.000):
            g.box('black_opening_rails', 'black', ((a + b) / 2, 1.717, z), (b - a, .065, .028))
        for x in (a, b):
            g.box('black_opening_jambs', 'black', (x, 1.717, 1.478), (.028, .065, 1.048))
    g.box('frosted_side_lite', 'frosted', (-3.64, 1.754, 1.48), (.656, .019, 1.018))
    g.box('frosted_lite_transom', 'black', (-3.64, 1.711, 1.385), (.678, .046, .026))
    g.box('recess_seen_through_counter', 'adjacent', (-2.188, 2.29, 1.50), (1.85, .08, 1.13))
    g.box('recess_shaded_right', 'shadow', (-1.38, 2.18, 1.49), (.28, .18, 1.06))
    g.box('card_reader_body', 'paper', (-1.55, 1.598, .984), (.19, .153, .054))
    g.box('order_here_board', 'order_sign', (-1.018, 1.727, 1.636), (.302, .035, .57))
    for i, x in enumerate((-3.44, -2.57, -1.70)):
        g.box('menu_monitor_bezels', 'black', (x, 1.666, 2.270), (.862, .114, .475))
        g.box('menu_monitor_panels', 'screen_warm' if i == 0 else 'screen_cool',
              (x, 1.601, 2.270), (.829, .020, .438))
        if i:
            for offset, key in ((-.215, 'paper'), (.03, 'saffron'), (.245, 'green')):
                g.box('menu_panel_product_shapes', key, (x + offset, 1.584, 2.252), (.11, .014, .17))
    brick_pier(g)


def corrugated_hood(g):
    segments = 104
    # A single continuous sheet keeps the round seams and a clean shadow edge.
    lower, upper = [], []
    for i in range(segments + 1):
        x = -1.00 + 4.17 * i / segments
        wave = .026 * math.sin(i * math.tau / 4)
        lower.extend(((x, .875, 2.085 + wave), (x, 1.84, 2.195 + wave)))
        upper.extend(((x, .875, 2.098 + wave), (x, 1.84, 2.208 + wave)))
    n = len(lower)
    faces = [(1, 0, n, n + 1), (n - 2, n - 1, 2 * n - 1, 2 * n - 2)]
    for i in range(segments):
        a, b, c, d = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        faces.extend(((a, b, d, c), (a + n, c + n, d + n, b + n),
                      (a, c, c + n, a + n), (d, b, b + n, d + n)))
    g.add('continuous_corrugated_hood', 'hood', lower + upper, faces)


def refreshments(g):
    g.box('fridge_stainless_case', 'duct', (-.576, 1.445, 1.002), (.66, .65, 1.982))
    g.box('fridge_dark_inset', 'black', (-.576, 1.104, 1.235), (.579, .028, 1.475))
    g.box('fridge_inner_back', 'fridge_white', (-.576, 1.079, 1.24), (.514, .028, 1.34))
    for z in (.61, .92, 1.23, 1.54):
        g.box('fridge_shelf_trays', 'fridge_white', (-.576, .984, z), (.514, .22, .019))
        g.box('fridge_shelf_lights', 'cool_light', (-.576, .869, z), (.472, .010, .012))
        for i in range(4):
            key = ('blue', 'tomato', 'green', 'saffron')[(i + round(z * 4)) % 4]
            round_bar(g, 'fridge_cans', key, (-.770 + i * .124, .948, z + .012),
                      (-.770 + i * .124, .948, z + .155), .044, 10)
    g.box('clear_fridge_door', 'fridge_glass', (-.576, .852, 1.235), (.55, .012, 1.445))
    for x in (-.873, -.279):
        g.box('fridge_door_frames', 'duct', (x, .852, 1.244), (.033, .043, 1.483))
    g.box('fridge_bottom_vent', 'shadow', (-.576, 1.113, .360), (.567, .049, .182))


def shelf_products(g, a, b, z, row):
    """Low-poly boxes and folded packets support the shelf's observed colour blocks."""
    colours = ('tomato', 'blue', 'green', 'paper', 'saffron', 'purple')
    count = round((b - a) / .157)
    for i in range(count):
        x = a + (b - a) * (i + .5) / count
        key = colours[(i // 2 + row * 3 + i // 5) % len(colours)]
        h = .128 + .021 * ((i * 17 + row * 7) % 6)
        if row == 0 and b - a > 2 and i >= count - 4:
            jar = (x, 1.155)
            round_bar(g, 'preserve_jars', key, (*jar, z), (*jar, z + .096), .046, 8)
            round_bar(g, 'preserve_jar_lids', 'tomato' if i % 2 else 'green',
                      (*jar, z + .096), (*jar, z + .112), .047, 8)
            continue
        if row == 2:
            rings = ((0., .048, .029), (.54 * h, .057, .059), (h, .046, .019))
            vertices = [(x + w * u, 1.125 + d * v, z + dz) for dz, w, d in rings
                        for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            faces = [(3, 2, 1, 0), (8, 9, 10, 11)]
            faces.extend((4 * j + i, 4 * j + (i + 1) % 4,
                          4 * (j + 1) + (i + 1) % 4, 4 * (j + 1) + i)
                         for j in (0, 1) for i in range(4))
            g.add('folded_crisp_packets', key, vertices, faces)
        elif row == 0:
            g.box('shelf_snack_boxes', key, (x, 1.161, z + h / 2), (.111, .114, h))
        else:
            outline = [(x - .054, 1.08), (x + .057, 1.081), (x + .055, 1.15), (x - .049, 1.163)]
            g.prism('shelf_snack_packets', key, outline, z, h)
        g.box('packet_label_strips', 'paper', (x + .007, 1.075 if row else 1.099, z + .063),
              (.058, .012, .025))


def cart(g):
    for index, (a, b, levels) in enumerate(CART_ROWS):
        bottom = .098 if index == 0 else .716
        g.box('cabinet_backboards', 'cabinet', ((a + b) / 2, 1.725, (2.08 + bottom) / 2),
              (b - a, .089, 2.08 - bottom))
        for row, z in enumerate(levels):
            g.box('wood_shelf_tops', 'shelf', ((a + b) / 2, 1.383, z), (b - a, .61, .058))
            g.box('wood_shelf_edge_rails', 'dark_oak', ((a + b) / 2, 1.059, z + .016), (b - a, .043, .084))
            shelf_products(g, a + .052, b - .052, z + .029, row)
            if z < 1.60:
                g.box('warm_shelf_recess_lamps', 'shelf_light', ((a + b) / 2, 1.237, z - .034),
                      (b - a - .079, .023, .008))
    for x, bottom in ((-.055, .008), (.782, .008), (3.106, .671)):
        g.box('cabinet_posts', 'shelf', (x, 1.389, (2.109 + bottom) / 2),
              (.067, .656, 2.109 - bottom))
    g.box('small_cabinet_plinth', 'dark_oak', (.36, 1.397, .08), (.818, .67, .16))
    g.box('cart_broad_apron', 'shelf', (1.96, 1.035, .744), (2.395, .098, .160))
    for x in (1.18, 2.66):
        r, y, z = .355, 1.185, .355
        wheel_rim(g, x, y, z, r)
        for i in range(12):
            t = i * math.tau / 12
            g.tube('cart_wheel_spokes', 'black', (x, y, z), (x + r * math.cos(t), y, z + r * math.sin(t)), .0092)
        round_bar(g, 'cart_wheel_hubs', 'black', (x, y - .05, z), (x, y + .063, z), .049, 12)
    corrugated_hood(g)
    g.box('general_store_sign', 'sign', (1.020, 1.719, 2.460), (2.710, .038, .414))


def chair(g, x, y, angle):
    c, s = math.cos(angle), math.sin(angle)

    def at(u, v, z):
        return x + c * u - s * v, y + s * u + c * v, z

    seat_outline = [at(u, v, 0)[:2] for u, v in ((-.202, -.157), (-.151, -.201), (.154, -.201),
                    (.202, -.157), (.202, .152), (.160, .186), (-.170, .186), (-.202, .148))]
    g.prism('bentwood_chair_seats', 'furniture_oak', seat_outline, .427, .034)

    def back_band(x0, x1, z0, z1):
        v = lambda z: .169 + (z - .42) * .25
        vs = [at(u, v(z) + skin, z) for u in (x0, x1) for skin in (0, .021) for z in (z0, z1)]
        g.add('bentwood_chair_backs', 'furniture_oak', vs,
              [(2, 6, 4, 0), (5, 7, 3, 1), (4, 5, 1, 0), (3, 7, 6, 2), (1, 3, 2, 0), (6, 7, 5, 4)])

    back_band(-.193, .193, .437, .681)
    for left, right in ((-.193, -.115), (-.069, -.022), (.022, .068), (.116, .193)):
        back_band(left, right, .681, .725)
    back_band(-.193, .193, .725, .829)
    for u in (-1, 1):
        for v in (-1, 1):
            g.tube('chrome_chair_legs', 'chrome', at(.188 * u, .188 * v, .016),
                   at(.151 * u, .130 * v, .435), .0117)


def dining(g):
    for x, y, radius in TABLES:
        round_bar(g, 'round_wood_tabletops', 'furniture_oak', (x, y, .721), (x, y, .761), radius, 36)
        round_bar(g, 'table_pedestals', 'dark_oak', (x, y, .038), (x, y, .725), .119)
        round_bar(g, 'table_foot_plates', 'black', (x, y, .003), (x, y, .038), .253, 24)
        g.box('table_menu_stands', 'tomato', (x + .042, y + .10, .852), (.150, .046, .18), -.16)
        g.box('table_menu_inserts', 'paper', (x + .044, y + .073, .854), (.119, .012, .136), -.16)
    for x, y, angle in CHAIRS:
        chair(g, x, y, angle)


def duct_and_track(g):
    g.box('retained_ceiling_soffit', 'black', (-.45, 1.608, 2.980), (7.3, 1.21, .116))
    for x in (-2.63, 1.45):
        for y0, y1, z0, z1 in ((.35, .70, 2.56, 2.70), (.70, 1.14, 2.70, 2.81),
                                (1.14, 2.17, 2.81, 2.84)):
            round_bar(g, 'galvanised_extract_ducts', 'duct', (x, y0, z0), (x, y1, z1), .146, 18)
            round_bar(g, 'extract_duct_clamps', 'duct_band', (x, y0, z0),
                      (x, y0 + .024, z0 + .008), .150, 18)
    g.box('charcoal_spot_track', 'black', (-.21, .62, 2.885), (6.762, .091, .066))
    for i in range(9):
        x = -3.35 + i * .753
        g.tube('spotlight_pivot_stems', 'black', (x, .62, 2.853), (x, .62, 2.798), .029)
        round_bar(g, 'adjustable_spotlight_heads', 'black', (x, .62, 2.802), (x, .694, 2.722), .047, 10)
        round_bar(g, 'spotlight_lenses', 'shelf_light', (x, .693, 2.724), (x, .700, 2.715), .039, 10)


def lettering(collection, material, name, body, location, size):
    curve = bpy.data.curves.new(PREFIX + name, 'FONT')
    curve.body, curve.size, curve.align_x, curve.align_y = body, size, 'CENTER', 'CENTER'
    curve.extrude, curve.resolution_u = 0, 3
    obj = bpy.data.objects.new(curve.name, curve)
    collection.objects.link(obj)
    obj.location, obj.rotation_euler.x = location, math.pi / 2
    curve.materials.append(material)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    bpy.context.object.select_set(False)


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene = active_scene()
    graph = bpy.context.evaluated_depsgraph_get()
    collection = bpy.data.collections[COLLECTION]
    assert collection.name in scene.collection.children and set(scene.objects) == set(collection.objects)
    assert all(obj.type == 'MESH' and obj.name.startswith(PREFIX) for obj in collection.objects)

    def cast(origin, direction, distance):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector(origin), Vector(direction), distance=distance)
        return (obj.name.removeprefix(PREFIX), point) if hit else (None, point)

    for x, y, _ in TABLES:
        item, point = cast((x - .12, y, 1.10), (0, 0, -1), .75)
        assert item == 'round_wood_tabletops' and abs(point.z - .761) < .0001
    for x in (-2.86, -2.14, -1.41):
        first, point = cast((x, 1.39, 1.49), (0, 1, 0), 1.15)
        assert first.startswith('recess_') and point.y > 2.06, (x, first, point)
    for left, right, levels in CART_ROWS:
        for z in levels:
            item, point = cast(((left + right) / 2, 1.418, z + .10), (0, 0, -1), .088)
            assert item == 'wood_shelf_tops' and abs(point.z - z - .029) < .0001, (z, item)
    for x in (1.18, 2.66):
        item, _ = cast((x, .963, .355), (0, 1, 0), .195)
        assert item == 'cart_wheel_hubs', (x, item)
    glass, _ = cast((-.56, .747, 1.40), (0, 1, 0), .124)
    assert glass == 'clear_fridge_door'
    material = bpy.data.materials[PREFIX + 'fridge_glass']
    glass_shader = material.node_tree.nodes['Principled BSDF']
    assert glass_shader.inputs['Transmission Weight'].default_value > .90 and material['webOpacity'] < .2
    for x in (-2.2, -1.66, -1.12, -.59, .42, 1.0, 1.59, 2.17, 2.72):
        for y in (-.16, .16, .53):
            name, point = cast((x, y, .085), (0, 0, -1), .110)
            assert name.startswith('wood_planks') and abs(point.z) < .001
            for z in (.28, .97, 1.62):
                name, _ = cast((x, y, z), (0, 1, 0), .195)
                assert name is None, (x, y, z, name)
    for _, _, eye, target, _ in VIEWS:
        blocking, _ = cast(eye, (Vector(target) - Vector(eye)).normalized(), .20)
        assert blocking is None, (eye, blocking)
    triangles = 0
    for obj in collection.objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert triangles <= 13600, triangles
    assert not any(image.packed_file for image in bpy.data.images if image.name.startswith(PREFIX))
    return {'triangles': triangles, 'objects': len(collection.objects), 'orderOpeningProbes': 3,
            'cartShelfProbes': sum(len(levels) for _, _, levels in CART_ROWS), 'wheelHubProbes': 2,
            'clearFridgeDoor': True, 'tabletopProbes': len(TABLES), 'clearCounterAisleProbes': 81,
            'addedImages': 0}


def gallery_views():
    def to_gltf(point):
        x, y, z = point
        return [x, z, -y]

    return [{'code': 'COL', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': to_gltf(eye), 'target': to_gltf(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest, _, _ in SOURCES)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM
    geometry = RoomGeometry(collection, PREFIX)
    materials(geometry)
    floor(geometry)
    service_wall(geometry)
    refreshments(geometry)
    cart(geometry)
    dining(geometry)
    duct_and_track(geometry)
    for name, body, location, size, key in (
        ('skvp_letters', 'SKVP', (.078, 1.696, 2.479), .237, 'lettering'),
        ('general_store_letters', 'GENERAL STORE', (1.463, 1.696, 2.492), .176, 'lettering'),
        ('general_store_subtitle', 'CRISPS   SNACKS   BISCUITS   SWEETS', (1.469, 1.695, 2.361), .059, 'order_sign'),
        ('order_letters', 'ORDER', (-1.018, 1.706, 1.708), .102, 'black'),
        ('here_letters', 'HERE', (-1.018, 1.706, 1.576), .10, 'sign'),
    ):
        lettering(collection, geometry.materials[key], name, body, location, size)
    geometry.finish()
    objects = list(collection.objects)
    fit, views = verify_fit(), gallery_views()
    space = {'code': 'COL', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 323, 'building': 'COL', 'roomCode': ROOM, 'level': 'LG', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'changedObjects': [], 'archivedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {path: digest for path, digest, _, _ in SOURCES},
        'sources': [{'path': path, 'sha256': digest, 'url': url, 'role': role}
                    for path, digest, url, role in SOURCES],
        'additionalSources': [
            {'url': PHOTO_PAGE, 'role': 'LSE publishes the named outlet photograph'},
            {'url': 'https://skvp.co.uk/', 'role': 'Operator confirms the branch and address'},
            {'url': MENU_PAGE, 'role': '30 November 2026 menu confirms the basement outlet'},
            {'url': GUIDE, 'role': '2026/27 LSE facilities guide confirms the building and level'},
        ],
        'registration': {'wallArrangement': 'compared with visible spatial order and proportions in the published photograph',
                         'datum': 'detached floor-relative metres',
                         'dimensionBasis': 'standard-height service counter and seating proportions'},
        'limitations': ['The LSE source has an original date of 5 November 2025 and an edit date of '
                        '17 February 2026. The current menu independently confirms the outlet, not later finishes.',
                        'The model covers only the photographed lower-ground service counter and seating strip. '
                        'Table and shelf dimensions, wall depth and product placement are photo estimates.',
                        'No complete floor plan, kitchen, staircase, capacity claim or exterior registration.'],
        'fit': fit, 'space': space, 'gallerySuggestions': views,
    })
    print('COL_SKVP323_BUILT', fit, flush=True)


def render_views(scene):
    world = scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (.325, .302, .276, 1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .29
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = .18
    lights = (
        ((1.50, -1.50, 2.83), (.8, 1.10, 1.18), 150, 2.4, (1., .904, .791)),
        ((-2.76, -.32, 2.71), (-2.24, 1.51, 1.30), 115, 1.9, (1., .927, .829)),
        ((2.90, 1.05, 2.72), (2.12, 1.04, 1.0), 70, 1.05, (1., .850, .647)),
    )
    for i, (position, target, power, size, color) in enumerate(lights):
        light = bpy.data.lights.new(PREFIX + f'review_light_{i}', 'AREA')
        light.energy, light.size, light.color = power, size, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 18, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y = 1080, 736
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    rendered = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        rendered[str(path.relative_to(ROOT))] = sha(path)
    return rendered


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = active_scene()
    assert len(bpy.data.scenes) == 1 and set(scene.objects) == set(bpy.data.objects)
    assert {o.name: object_fingerprint(o) for o in scene.objects} == audit['addedFingerprints']
    assert {m.name: material_fingerprint(m) for o in scene.objects for m in o.data.materials} == audit['newMaterialGraphs']
    fit = verify_fit()
    assert fit == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': fit,
        'views': render_views(scene), 'gallerySuggestions': gallery_views(),
    })
    print('COL_SKVP323_REOPENED', fit, flush=True)


if __name__ == '__main__':
    review() if '--review' in sys.argv else build()

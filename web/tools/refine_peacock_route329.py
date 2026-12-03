"""Build and verify the photographed Peacock Theatre stalls approach in Blender."""

from pathlib import Path
import json
import math
import random
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_peacock_ticket_foyer311 as foyer
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import component_destination, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


BASE = ROOT / 'result/blender/v328-verified/LSE_campus_detailed_v328.blend'
BASE_SHA = '29aa360e96595ddaa1310287009c57300c6bc9b787326791480f45f54a1f85aa'
SOURCE = ROOT / 'data/collections/peacock-route329/sources.json'
AUDITORIUM = ROOT / 'result/blender/pea-interior207/audit.json'
OUT = ROOT / 'result/blender/peacock-route329'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'PEA_STALLS_APPROACH329_study'
SCENE = 'ROOM329_PEA_STALLS_APPROACH'
PREFIX = 'PEA_ROUTE329_'
ROOM = 'PEA.STALLS-APPROACH'
SPACE_ID = 'pea-stalls-approach'
LABEL = 'Peacock Theatre楼梯、电梯与池座酒吧'
SCOPE = ('依据场馆导览与实拍重建折返楼梯、跨层电梯、池座酒吧和通往Row Y入口的三级台阶。'
         '两部电梯净尺寸来自AccessAble，楼层标高及其余平面尺寸为估算。')

MAIN_DOOR = .87
MAIN_CABIN = (.97, 1.44)
MAIN_Y = 3.40
SHORT_DOOR = .78
SHORT_CABIN = (.76, 1.41)
SHORT_X = 1.12
SHORT_Y = -5.48
SHORT_EXIT = SHORT_Y - SHORT_CABIN[1]
GATE_Y = .27
GATE_WIDTH = 1.56
CEILING = 2.63
LANDING_END = 2.05
HALF_STEPS, LONG_GOING, LONG_RISE = 11, .292, .150
TURN_START = LANDING_END + HALF_STEPS * LONG_GOING
TURN_END = 7.05
MID_LANDING = HALF_STEPS * LONG_RISE
CIRCLE = 2 * MID_LANDING
GROUND = 2 * CIRCLE
MAIN_LEVELS = (0., CIRCLE, GROUND)
NEAR_STAIR, FAR_STAIR = (.27, 2.38), (2.54, 4.61)
SHORT_STEPS, SHORT_GOING, SHORT_RISE = 3, .305, .153
DOOR_DATUM = SHORT_STEPS * SHORT_RISE
SHORT_STAIR_X = (1.83, 3.64)
SHORT_STAIR_END = SHORT_Y - SHORT_STEPS * SHORT_GOING
DOOR_Y = -7.91
VIEWS = (
    ('pea-stair-lift-switchback', '池座折返楼梯与电梯层站', (6.50, .13, 4.78), (2.86, 2.66, 2.56), 54),
    ('pea-stalls-bar-threshold', '池座酒吧与通往Row Y入口的三级台阶', (1.16, -.34, 1.66), (2.67, -4.78, 1.17), 53),
)

FINISHES = {
    'carpet': ((.172, .008, .019), .91), 'edge': ((.63, .50, .31), .43),
    'wall': ((.135, .122, .113), .84), 'low_wall': ((.069, .062, .061), .77),
    'soffit': ((.105, .101, .095), .81), 'dado': ((.037, .033, .030), .66),
    'black': ((.024, .023, .023), .46), 'handrail': ((.079, .027, .015), .38),
    'brass': ((.49, .31, .123), .32), 'glass': ((.84, .91, .87), .105),
    'cabin': ((.69, .656, .59), .51), 'cabin_floor': ((.064, .068, .071), .72),
    'steel': ((.46, .43, .376), .42), 'opal': ((.96, .837, .61), .31),
    'sign': ((.77, .73, .66), .68), 'blue': ((.027, .099, .244), .64),
    'oak_light': ((.26, .173, .091), .58), 'oak': ((.227, .136, .070), .62),
    'oak_dark': ((.180, .107, .057), .64), 'oak_warm': ((.246, .142, .072), .63),
    'floor_seam': ((.097, .054, .032), .85), 'leather': ((.37, .154, .052), .67),
    'leather_button': ((.256, .091, .027), .57), 'counter': ((.048, .042, .034), .51),
    'counter_top': ((.030, .025, .023), .33), 'bottle_green': ((.070, .143, .063), .32),
    'bottle_amber': ((.315, .096, .022), .29), 'bottle_clear': ((.367, .333, .247), .25),
    'laminate': ((.121, .073, .042), .51), 'red_post': ((.41, .012, .018), .44),
}


def box(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def configure_materials(g):
    for material in g.materials.values():
        bpy.data.materials.remove(material)
    g.materials.clear()
    for name, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1.)
        nodes, links = material.node_tree.nodes, material.node_tree.links
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name in ('brass', 'steel'):
            shader.inputs['Metallic'].default_value = .65
        if name == 'glass':
            shader.inputs['Transmission Weight'].default_value = .95
            material['webOpacity'], material['webClosedGlazing'] = .22, True
        if name == 'opal':
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = 2.2
            material['webEmission'] = True
        if name == 'carpet' or name.startswith('oak'):
            coordinates = nodes.new('ShaderNodeTexCoord')
            stretch = nodes.new('ShaderNodeVectorMath')
            stretch.operation = 'MULTIPLY'
            stretch.inputs[1].default_value = (1., 1., 1.) if name == 'carpet' else (9., .22, 1.)
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 113 if name == 'carpet' else 18
            noise.inputs['Detail'].default_value = 2.3
            tone = nodes.new('ShaderNodeValToRGB')
            for stop, factor in zip(tone.color_ramp.elements, (.74, 1.19)):
                stop.color = (*(value * factor for value in color), 1.)
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value = .19
            bump.inputs['Distance'].default_value = .004
            links.new(coordinates.outputs['Object'], stretch.inputs[0])
            links.new(stretch.outputs['Vector'], noise.inputs['Vector'])
            links.new(noise.outputs['Fac'], tone.inputs['Fac'])
            links.new(tone.outputs['Color'], shader.inputs['Base Color'])
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
        g.materials[name] = material


def square_bar(g, family, material, start, end, half_width):
    direction = (end - start).normalized()
    lateral = direction.cross(Vector((0, 0, 1)))
    if lateral.length < .01:
        lateral = direction.cross(Vector((0, 1, 0)))
    u = lateral.normalized() * half_width
    v = direction.cross(u)
    vertices = [point + offset for point in (start, end) for offset in (-u-v, u-v, u+v, -u+v)]
    g.add(family, material, vertices,
          [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])


def rail(g, start, end):
    start, end = Vector(start), Vector(end)
    height = Vector((0, 0, .91))
    g.tube('mahogany_handrails', 'handrail', start + height, end + height, .038)
    g.tube('brass_handrail_trim', 'brass', start + .93 * height, end + .93 * height, .020)
    sections = max(2, round((end - start).length / .49))
    for index in range(sections + 1):
        foot = start.lerp(end, index / sections)
        square_bar(g, 'slim_guard_posts', 'black', foot - Vector((0, 0, .126)), foot + height, .015)
    for index in range(sections):
        a = start.lerp(end, (index + .20) / sections)
        b = start.lerp(end, (index + .80) / sections)
        low, high = .21 * height, .82 * height
        for p, q in ((a + low, b + low), (a + low, a + high), (b + low, b + high)):
            square_bar(g, 'inset_brass_guard', 'brass', p, q, .009)


def sloping_slab(g, family, material, start, end, y0, y1, depth):
    vertices = [(x, y, z + offset) for x, z in sorted((start, end)) for y in (y0, y1) for offset in (-depth, 0.)]
    g.add(family, material, vertices, [(2, 6, 4, 0), (5, 7, 3, 1), (4, 5, 1, 0),
                                      (3, 7, 6, 2), (1, 3, 2, 0), (6, 7, 5, 4)])


def long_flight(g, name, start, direction, y_range, base):
    y0, y1 = y_range
    run = direction * HALF_STEPS * LONG_GOING
    sloping_slab(g, 'stair_carriage', 'low_wall', (start, base - .011), (start + run, base + MID_LANDING - .011),
                 y0 + .016, y1 - .016, .216)
    for index in range(HALF_STEPS):
        leading = start + direction * index * LONG_GOING
        a, b = sorted((leading, leading + direction * LONG_GOING))
        z = base + (index + 1) * LONG_RISE
        box(g, name, 'carpet', a, b, y0, y1, z - .224, z)
        edge = leading + direction * .023
        box(g, 'long_stair_nosings', 'edge', edge - .022, edge + .026, y0 + .037, y1 - .036, z - .008, z + .002)
    for y in (y0 + .072, y1 - .071):
        rail(g, (start, y, base + .057), (start + run, y, base + MID_LANDING + .057))


def staircase(g):
    for z, family in zip(MAIN_LEVELS, ('stalls_lift_landing', 'circle_lift_landing', 'foyer_lift_landing')):
        box(g, family, 'carpet', 0, LANDING_END, GATE_Y, FAR_STAIR[1], z - .185, z)
    box(g, 'stair_turn_landing', 'carpet', TURN_START, TURN_END, NEAR_STAIR[0], FAR_STAIR[1],
        MID_LANDING - .185, MID_LANDING)
    long_flight(g, 'lower_switchback_treads', LANDING_END, 1, NEAR_STAIR, 0.)
    long_flight(g, 'upper_switchback_treads', TURN_START, -1, FAR_STAIR, MID_LANDING)
    rail(g, (TURN_START + .015, NEAR_STAIR[1] - .060, MID_LANDING),
         (TURN_START + .015, FAR_STAIR[0] + .060, MID_LANDING))
    rail(g, (LANDING_END - .027, GATE_Y + .085, CIRCLE),
         (LANDING_END - .027, FAR_STAIR[0] + .072, CIRCLE))
    rail(g, (LANDING_END - .027, GATE_Y + .085, GROUND),
         (LANDING_END - .027, FAR_STAIR[1] - .072, GROUND))
    for level in (CIRCLE, GROUND):
        rail(g, (.052, GATE_Y + .085, level), (LANDING_END - .027, GATE_Y + .085, level))

    far_y, high = FAR_STAIR[1], GROUND + 2.29
    box(g, 'stairwell_walls', 'wall', -.04, TURN_END + .135, far_y, far_y + .14, -.22, high)
    box(g, 'stairwell_walls', 'wall', TURN_END, TURN_END + .135, GATE_Y, far_y, MID_LANDING - .20, high)
    box(g, 'stairwell_ceiling', 'soffit', -.08, TURN_END + .12, GATE_Y, far_y + .12, high, high + .15)
    for z in MAIN_LEVELS:
        box(g, 'landing_dado', 'dado', .04, LANDING_END, far_y - .035, far_y, z + .872, z + .913)
    bottom = (TURN_START, far_y - .019, MID_LANDING + .88)
    top = (LANDING_END, far_y - .019, CIRCLE + .88)
    sloping_slab(g, 'stair_wall_dado_panels', 'low_wall', (bottom[0], bottom[2]), (top[0], top[2]),
                 far_y - .021, far_y, .92)
    g.tube('raking_stair_dado', 'dado', bottom, top, .026)
    g.tube('raking_stair_dado', 'brass', (bottom[0], bottom[1] - .010, bottom[2] + .020),
           (top[0], top[1] - .010, top[2] + .020), .006)
    for x, z in ((2.30, 4.80), (3.71, 4.11), (5.13, 3.37), (.92, 1.92), (.91, 7.89)):
        box(g, 'stair_sconce_housings', 'brass', x - .054, x + .054, far_y - .08, far_y + .001, z - .071, z + .071)
        box(g, 'stair_sconce_apertures', 'opal', x - .045, x + .045, far_y - .075, far_y - .018, z + .071, z + .077)


def main_lift(g):
    width, depth = MAIN_CABIN
    low_y, high_y = MAIN_Y - width / 2, MAIN_Y + width / 2
    z0, z1 = -.205, GROUND + 2.205
    box(g, 'main_shaft_back', 'cabin', -depth - .070, -depth, low_y - .055, high_y + .055, z0, z1)
    for a, b in ((low_y - .068, low_y), (high_y, high_y + .068)):
        box(g, 'main_shaft_sides', 'cabin', -depth, .002, a, b, z0, z1)
    door_low, door_high = MAIN_Y - MAIN_DOOR / 2, MAIN_Y + MAIN_DOOR / 2
    for bounds in ((GATE_Y, door_low - .068), (door_high + .068, FAR_STAIR[1])):
        box(g, 'main_lift_lobby_wall', 'wall', -.145, 0., *bounds, z0, z1)
    for z in (-.205, 2.04, CIRCLE + 2.04):
        top = z + .205 if z < 0 else z + CIRCLE - 2.04
        box(g, 'shaft_spandrels', 'wall', -.145, 0., door_low - .068, door_high + .068, z, top)
    for z in MAIN_LEVELS:
        for a, b in ((door_low - .068, door_low), (door_high, door_high + .068)):
            box(g, 'main_lift_jambs', 'black', -.058, .039, a, b, z, z + 2.045)
        box(g, 'main_lift_headers', 'black', -.06, .040, door_low, door_high, z + 2.000, z + 2.045)
        box(g, 'main_lift_sills', 'steel', -.013, .048, door_low, door_high, z - .009, z + .001)
        box(g, 'main_lift_controls', 'steel', .002, .031, door_high + .112, door_high + .184, z + .99, z + 1.13)
        g.tube('main_lift_control_button', 'opal', (.032, door_high + .15, z + 1.06),
               (.037, door_high + .15, z + 1.06), .014)
        if z > 0:
            for floor, head in ((.065, 1.008), (1.069, 1.954)):
                box(g, 'main_glazed_doors', 'glass', -.024, -.011, door_low, door_high, z + floor, z + head)
            for floor, head in ((0., .065), (1.008, 1.069), (1.954, 2.00)):
                box(g, 'main_glazed_door_rails', 'black', -.034, .008, door_low, door_high, z + floor, z + head)
    box(g, 'main_platform_deck', 'cabin_floor', -depth, 0., low_y, high_y, -.065, 0.)
    box(g, 'main_platform_canopy', 'cabin', -depth, -.025, low_y, high_y, 2.025, 2.091)
    box(g, 'main_platform_light', 'opal', -1.03, -.41, low_y + .275, high_y - .275, 2.021, 2.025)
    g.tube('main_lift_inner_rail', 'steel', (-depth + .066, low_y + .067, .93),
           (-depth + .066, high_y - .067, .93), .019)


def bar_entrance(g):
    left, right = SHORT_X - GATE_WIDTH / 2, SHORT_X + GATE_WIDTH / 2
    box(g, 'bar_floor_threshold', 'steel', left, right, GATE_Y - .053, GATE_Y + .047, -.010, .001)
    for start, end in ((-2.62, left), (right, 6.17)):
        box(g, 'bar_entrance_walls', 'wall', start, end, GATE_Y - .087, GATE_Y + .078, -.10, CEILING)
    box(g, 'bar_entrance_lintel', 'wall', left, right, GATE_Y - .087, GATE_Y + .078, 2.09, CEILING)
    for x, side in ((left, -1), (right, 1)):
        bounds = sorted((x, x + side * .058))
        box(g, 'bar_black_doorframe', 'black', *bounds, GATE_Y - .103, GATE_Y + .095, 0., 2.12)
        leaf = x + side * .033
        box(g, 'open_charcoal_double_doors', 'low_wall', leaf - .024, leaf + .024,
            GATE_Y - GATE_WIDTH / 2, GATE_Y, .022, 2.074)
        inside = leaf - side * .025
        bounds = sorted((inside, inside - side * .007))
        box(g, 'brass_door_kickplates', 'brass', *bounds, GATE_Y - GATE_WIDTH / 2 + .037, GATE_Y - .028, .024, .243)
        box(g, 'brass_door_push_plates', 'brass', *bounds, GATE_Y - .70, GATE_Y - .56, .93, 1.14)


def short_access(g):
    left, right = SHORT_STAIR_X
    for index in range(SHORT_STEPS):
        y = SHORT_Y - index * SHORT_GOING
        z = (index + 1) * SHORT_RISE
        box(g, 'three_stalls_treads', 'carpet', left, right, y - SHORT_GOING, y, z - .218, z)
        box(g, 'stalls_stair_nosings', 'edge', left + .025, right - .026, y - .044, y - .003, z - .009, z + .002)
    box(g, 'raised_stalls_landing', 'carpet', left - .064, 4.15, SHORT_EXIT, SHORT_STAIR_END,
        DOOR_DATUM - .15, DOOR_DATUM)
    box(g, 'raised_stalls_landing', 'carpet', .60, 4.15, DOOR_Y - .04, SHORT_EXIT,
        DOOR_DATUM - .15, DOOR_DATUM)
    for x in (left + .06, right - .06):
        rail(g, (x, SHORT_Y + .03, .040), (x, SHORT_STAIR_END + .012, DOOR_DATUM + .040))

    half = SHORT_CABIN[0] / 2
    a, b = SHORT_X - half, SHORT_X + half
    for side in (-1, 1):
        x = SHORT_X + side * half
        bounds = sorted((x, x + side * .051))
        box(g, 'short_lift_clear_lining', 'cabin', *bounds, SHORT_EXIT, SHORT_Y, -.045, 2.40)
        x = SHORT_X + side * (half + .069)
        box(g, 'short_lift_corner_frame', 'black', x - .025, x + .025, SHORT_EXIT - .027, SHORT_Y + .027, -.052, 2.47)
    box(g, 'short_platform_deck', 'cabin_floor', a, b, SHORT_EXIT, SHORT_Y, -.063, 0.)
    box(g, 'short_lift_canopy', 'black', a - .063, b + .063, SHORT_EXIT - .031, SHORT_Y + .042, 2.40, 2.48)
    box(g, 'short_lift_cabin_light', 'opal', a + .18, b - .18, SHORT_EXIT + .46, SHORT_Y - .46, 2.397, 2.40)
    for y, z, sign in ((SHORT_Y, 0., 1), (SHORT_EXIT, DOOR_DATUM, -1)):
        door_low, door_high = SHORT_X - SHORT_DOOR / 2, SHORT_X + SHORT_DOOR / 2
        for c, d in ((door_low - .061, door_low), (door_high, door_high + .061)):
            box(g, 'short_lift_jambs', 'black', c, d, y - .035, y + .035, z, z + 1.995)
        box(g, 'short_lift_top_frame', 'black', door_low, door_high, y - .035, y + .035, z + 1.948, z + 1.995)
        box(g, 'short_lift_sills', 'steel', door_low, door_high, y - .029, y + .029, z - .009, z + .001)
        box(g, 'short_lift_call_panel', 'steel', door_low - .143, door_low - .077, y + sign * .021 - .008,
            y + sign * .021 + .008, z + 1.007, z + 1.13)
    box(g, 'short_lift_upper_leaf', 'glass', a - .01, b + .01, SHORT_EXIT + .005, SHORT_EXIT + .017,
        DOOR_DATUM + .105, DOOR_DATUM + 1.943)
    box(g, 'short_lift_upper_rail', 'black', a - .01, b + .01, SHORT_EXIT + .003, SHORT_EXIT + .021,
        DOOR_DATUM + .075, DOOR_DATUM + .105)
    box(g, 'black_lift_control_pedestal', 'black', a - .244, a - .083, SHORT_Y + .036, SHORT_Y + .192, 0., 1.04)
    box(g, 'lift_control_faceplate', 'steel', a - .221, a - .104, SHORT_Y + .193, SHORT_Y + .201, .888, .999)
    g.tube('lift_pedestal_button', 'opal', (a - .163, SHORT_Y + .201, .940),
           (a - .163, SHORT_Y + .208, .940), .016)
    for z in (.97, .62):
        g.tube('short_lift_brass_rail', 'brass', (a + .056, SHORT_EXIT + .091, z),
               (a + .056, SHORT_Y - .155, z), .016)

    x0, x1 = 1.77, 3.27
    box(g, 'terminal_stalls_threshold', 'steel', x0, x1, DOOR_Y - .039, DOOR_Y + .046,
        DOOR_DATUM - .011, DOOR_DATUM + .001)
    for c, d in ((.57, x0), (x1, 4.17)):
        box(g, 'stalls_door_surround', 'low_wall', c, d, DOOR_Y - .114, DOOR_Y - .038, DOOR_DATUM - .16, CEILING)
    mid = (x0 + x1) / 2
    for a, b in ((x0, mid - .005), (mid + .005, x1)):
        box(g, 'terminal_pair_of_auditorium_doors', 'black', a, b, DOOR_Y - .067, DOOR_Y - .037,
            DOOR_DATUM + .012, DOOR_DATUM + 2.004)
        box(g, 'terminal_door_brass_inlay', 'brass', a + .06, b - .061, DOOR_Y - .038, DOOR_Y - .033,
            DOOR_DATUM + 1.02, DOOR_DATUM + 1.043)
    for x in (mid - .084, mid + .084):
        g.tube('terminal_door_pull', 'brass', (x, DOOR_Y + .008, DOOR_DATUM + .88),
               (x, DOOR_Y + .008, DOOR_DATUM + 1.14), .013)
    box(g, 'terminal_door_header', 'black', x0, x1, DOOR_Y - .114, DOOR_Y - .018, DOOR_DATUM + 2.004, CEILING)


def bar_floor_and_walls(g):
    x0, x1 = -2.60, 6.16
    box(g, 'bar_floor_structure', 'floor_seam', x0, x1, SHORT_Y, GATE_Y, -.137, -.0018)
    rng = random.Random(329)
    boards = ('oak', 'oak_warm', 'oak_light', 'oak_dark')
    count = 46
    for index in range(count):
        a = x0 + (x1 - x0) * index / count
        b = x0 + (x1 - x0) * (index + 1) / count
        length = 1.18 + rng.random() * .42
        cuts = sorted({GATE_Y, SHORT_Y, *(min(GATE_Y, SHORT_Y + length * j + .27 * (index % 4)) for j in range(6))})
        for start, end in zip(cuts, cuts[1:]):
            if end - start > .007:
                box(g, 'timber_bar_boards', rng.choice(boards), a + .0008, b - .0008,
                    start + .0008, end - .0008, -.022, 0.)
    box(g, 'bar_ceiling', 'soffit', x0, x1, DOOR_Y - .10, GATE_Y, CEILING, CEILING + .10)
    box(g, 'bar_side_walls', 'wall', x0 - .115, x0, SHORT_Y, GATE_Y, -.14, CEILING)
    box(g, 'bar_side_walls', 'wall', x1, x1 + .115, SHORT_Y, GATE_Y, -.14, CEILING)
    box(g, 'bar_end_wall', 'low_wall', x0, .582, SHORT_Y - .118, SHORT_Y, -.12, CEILING)
    box(g, 'bar_end_wall', 'low_wall', 3.66, x1, SHORT_Y - .118, SHORT_Y, -.12, CEILING)
    box(g, 'short_stair_side_wall', 'low_wall', 4.15, 4.27, DOOR_Y - .099, SHORT_Y, -.12, CEILING)
    box(g, 'platform_wall_return', 'wall', .381, .522, DOOR_Y - .10, SHORT_Y, -.12, CEILING)
    for x, y in ((-.05, -2.64), (-1.91, -4.51), (-1.91, -1.92)):
        box(g, 'charcoal_bar_columns', 'low_wall', x - .215, x + .215, y - .228, y + .228, 0., CEILING)
        box(g, 'column_brass_rule', 'brass', x - .222, x + .222, y - .233, y + .233, 1.045, 1.052)
        box(g, 'column_plinths', 'black', x - .232, x + .232, y - .241, y + .241, 0., .063)
    for x in (-1.28, 1.35, 4.16):
        for y in (-.45, -1.60, -2.75, -3.90, -5.05):
            g.tube('recessed_warm_downlights', 'opal', (x, y, CEILING - .007), (x, y, CEILING), .054)
    for x in (SHORT_X - .86, SHORT_X + .86):
        g.tube('red_door_stanchions', 'red_post', (x, .48, .023), (x, .48, .87), .025)
        g.tube('red_door_stanchions', 'red_post', (x, .48, .003), (x, .48, .027), .093)


def bar_counter(g):
    ys = [-5.04 + .395 * index for index in range(13)]
    xs = [4.62 - .30 * math.sin(math.pi * index / (len(ys) - 1)) for index in range(len(ys))]
    curve = list(zip(xs, ys))
    g.prism('rounded_panelled_bar', 'counter', curve + [(5.17, ys[-1]), (5.17, ys[0])], .025, 1.033)
    top = [(x - .085, y) for x, y in curve] + [(5.29, ys[-1]), (5.29, ys[0])]
    g.prism('dark_bar_counter_top', 'counter_top', top, 1.057, .046)
    g.prism('bar_lower_skirt', 'dado', [(x - .023, y) for x, y in curve] + [(5.17, ys[-1]), (5.17, ys[0])], 0., .098)
    for index in range(0, len(ys) - 1, 2):
        a = Vector(curve[index])
        b = Vector(curve[index + 2])
        run = b - a
        line = (a + b) / 2
        g.box('bar_panel_beading', 'dado', (line.x - .014, line.y, .555),
              (.017, run.length - .037, .702), math.atan2(-run.x, run.y))
        g.box('bar_panels', 'counter', (line.x - .027, line.y, .555),
              (.018, run.length - .072, .652), math.atan2(-run.x, run.y))
    box(g, 'recessed_bar_back', 'black', 5.922, 6.156, ys[0], ys[-1], .92, 2.07)
    for z in (1.22, 1.65):
        box(g, 'bar_display_shelves', 'laminate', 5.60, 5.925, ys[0], ys[-1], z - .022, z)
        box(g, 'recessed_shelf_light', 'opal', 5.887, 5.92, ys[0] + .036, ys[-1] - .036, z + .281, z + .298)
        for index in range(22):
            y = ys[0] + .17 + .193 * index
            height = .142 + .025 * (index % 4)
            bottle = ('bottle_amber', 'bottle_green', 'bottle_clear')[index % 3]
            g.tube('back_bar_bottles', bottle, (5.733, y, z), (5.733, y, z + height), .035 + .005 * (index % 2))
            g.tube('back_bar_bottlenecks', bottle, (5.733, y, z + height), (5.733, y, z + height + .054), .014)
    for y in (-4.47, -2.51, -.62):
        box(g, 'warm_bar_mullions', 'brass', 5.53, 5.59, y - .014, y + .014, 1.13, 2.04)
    for y in (-3.98, -1.33):
        box(g, 'bar_tills', 'black', 4.78, 4.96, y - .16, y + .16, 1.103, 1.314)
        box(g, 'bar_till_screen', 'blue', 4.762, 4.78, y - .136, y + .136, 1.15, 1.28)


def lounge_seating(g):
    box(g, 'buttoned_banquette_base', 'black', -2.60, -2.06, -4.88, -.98, 0., .31)
    box(g, 'buttoned_banquette_seat', 'leather', -2.56, -1.991, -4.87, -.99, .306, .456)
    box(g, 'buttoned_banquette_back', 'leather', -2.584, -2.419, -4.87, -.99, .439, 1.133)
    for row in range(3):
        z = .57 + row * .192
        for index in range(18):
            y = -4.71 + .197 * index + .095 * (row % 2)
            points = [(-2.425, y - .097, z), (-2.425, y, z - .095),
                      (-2.425, y + .097, z), (-2.425, y, z + .095),
                      (-2.385, y, z), (-2.452, y, z)]
            g.add('banquette_rhombus_tufts', 'leather', points,
                  [(index, (index + 1) % 4, 4) for index in range(4)] +
                  [((index + 1) % 4, index, 5) for index in range(4)])
            g.tube('banquette_buttons', 'leather_button', (-2.43, y - .097, z), (-2.416, y - .097, z), .012)
    for y in (-4.06, -2.89, -1.45):
        g.tube('bar_cafe_table_tops', 'counter_top', (-1.407, y, .717), (-1.407, y, .747), .328)
        g.tube('bar_cafe_table_bases', 'black', (-1.407, y, .019), (-1.407, y, .722), .048)
        g.tube('bar_cafe_table_bases', 'black', (-1.407, y, .005), (-1.407, y, .041), .205)
        g.box('oak_chair_seats', 'oak_light', (-.807, y, .431), (.401, .417, .044))
        g.box('oak_chair_backs', 'oak_light', (-.616, y, .681), (.044, .402, .216))
        for side in (-1, 1):
            g.tube('slim_chair_frames', 'black', (-.981, y + .193 * side, .025), (-.958, y + .172 * side, .44), .010)
            g.tube('slim_chair_frames', 'black', (-.624, y + .196 * side, .025), (-.622, y + .173 * side, .788), .011)


def sign_mesh(scene, collection, name, body, position, turn, size, material):
    curve = bpy.data.curves.new(PREFIX + name, 'FONT')
    curve.body, curve.size, curve.align_x, curve.align_y = body, size, 'CENTER', 'CENTER'
    source = bpy.data.objects.new(PREFIX + name + '_type', curve)
    scene.collection.objects.link(source)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(source.evaluated_get(graph))
    bpy.data.objects.remove(source, do_unlink=True)
    bpy.data.curves.remove(curve)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(PREFIX + name, mesh)
    obj.location, obj.rotation_euler = position, (math.pi / 2, 0., turn)
    collection.objects.link(obj)
    return obj


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    """Measure the saved surfaces and trace each covered route from its landing."""
    scene = active_scene()
    collection = bpy.data.collections[COLLECTION]
    objects = list(collection.all_objects)
    campus = bpy.data.scenes.get('00_CAMPUS_COMPLETE')
    assert set(scene.objects) == set(objects)
    assert not campus or all(obj.name not in campus.objects for obj in objects)
    assert all(obj.type == 'MESH' and obj.name.startswith(PREFIX) and not obj.hide_render for obj in objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def cast(start, end, expected=()):
        start, end = Vector(start), Vector(end)
        direction = end - start
        result = scene.ray_cast(graph, start, direction.normalized(), distance=direction.length)
        if not expected:
            assert not result[0], (tuple(start), tuple(end), result[4])
            return None
        assert result[0] and result[4].name.startswith(tuple(PREFIX + key for key in expected)), (start, end, expected, result[4])
        return result[1]

    def floor(x, y, z, *names, headroom=False):
        hit = cast((x, y, z + .062), (x, y, z - .027), names)
        assert abs(hit.z - z) < .003, (x, y, z, hit.z)
        if headroom:
            cast((x, y, z + .17), (x, y, z + 1.96))
        return hit.z

    flight_count = 0
    for family, start, step, base, y_range in (
        ('lower_switchback_treads', LANDING_END, LONG_GOING, 0., NEAR_STAIR),
        ('upper_switchback_treads', TURN_START, -LONG_GOING, MID_LANDING, FAR_STAIR),
    ):
        for i in range(HALF_STEPS):
            for fraction in (.28, .72):
                y = y_range[0] + fraction * (y_range[1] - y_range[0])
                floor(start + step * (i + .57), y, base + (i + 1) * LONG_RISE, family, headroom=True)
                flight_count += 1
    for x in (TURN_START + .078, TURN_START + .50, TURN_END - .12):
        for y in (1.25, 2.46, 3.59):
            floor(x, y, MID_LANDING, 'stair_turn_landing', headroom=x > TURN_START + .20)
    for i in range(SHORT_STEPS):
        for x in (2.23, 3.22):
            floor(x, SHORT_Y - (i + .53) * SHORT_GOING, (i + 1) * SHORT_RISE, 'three_stalls_treads', headroom=True)

    # Probe both sides of each threshold. A gap, a covered opening or a lip
    # larger than 3mm fails the saved-scene test.
    for y in (GATE_Y + .085, GATE_Y, GATE_Y - .087):
        for x in (SHORT_X - .39, SHORT_X, SHORT_X + .39):
            floor(x, y, 0., 'stalls_lift_landing', 'bar_floor_threshold', 'timber_bar_boards', headroom=True)
    for x in (SHORT_X - .36, SHORT_X, SHORT_X + .36):
        cast((x, GATE_Y + .75, 1.00), (x, GATE_Y - .77, 1.00))
    timber_samples = 0
    for i in range(1, 41):
        y = GATE_Y + (SHORT_Y - GATE_Y) * i / 41
        for x in (SHORT_X - .351, SHORT_X + .033, SHORT_X + .361):
            floor(x, y, 0., 'timber_bar_boards', 'bar_floor_structure', 'bar_floor_threshold', headroom=True)
            timber_samples += 1

    def opening(start, along, width, frame):
        origin, delta = Vector(start), Vector(along)
        hits = [cast(origin, origin + side * delta, (frame,)) for side in (-1, 1)]
        measured = (hits[1] - hits[0]).length
        assert abs(measured - width) < .0015, (frame, measured, width)
        return round(measured, 3)

    main_widths = []
    for z, family in zip(MAIN_LEVELS, ('stalls_lift_landing', 'circle_lift_landing', 'foyer_lift_landing')):
        for x in (.019, .082, .72, 1.17):
            floor(x, MAIN_Y, z, family, 'main_lift_sills', headroom=x > .05)
        main_widths.append(opening((.021, MAIN_Y, z + .72), (0, .65, 0), MAIN_DOOR, 'main_lift_jambs'))
    for i in range(18):
        x = .08 + (SHORT_X - .08) * i / 17
        floor(x, MAIN_Y, 0., 'stalls_lift_landing', headroom=True)
    for i in range(21):
        y = MAIN_Y + (GATE_Y - MAIN_Y) * i / 20
        floor(SHORT_X, y, 0., 'stalls_lift_landing', 'bar_floor_threshold', headroom=True)
    depth_hit = cast((-.92, MAIN_Y, .24), (-1.52, MAIN_Y, .24), ('main_shaft_back',))
    assert abs(depth_hit.x + MAIN_CABIN[1]) < .001
    opening((-.73, MAIN_Y, .24), (0, .65, 0), MAIN_CABIN[0], 'main_shaft_sides')
    for y in (MAIN_Y - .30, MAIN_Y, MAIN_Y + .30):
        for x in (-1.16, -.28):
            floor(x, y, 0., 'main_platform_deck', headroom=True)
            cast((x, y, 2.105), (x, y, GROUND + 1.996))

    short_widths = [opening((SHORT_X, y, z + .70), (.56, 0, 0), SHORT_DOOR, 'short_lift_jambs')
                    for y, z in ((SHORT_Y + .019, 0.), (SHORT_EXIT - .019, DOOR_DATUM))]
    opening((SHORT_X, (SHORT_Y + SHORT_EXIT) / 2, .22), (.57, 0, 0), SHORT_CABIN[0], 'short_lift_clear_lining')
    for y, z, family in ((SHORT_Y, 0., 'short_lift_sills'), (SHORT_EXIT, DOOR_DATUM, 'short_lift_sills'),
                         (SHORT_Y - .053, 0., 'short_platform_deck'),
                         (SHORT_EXIT - .071, DOOR_DATUM, 'raised_stalls_landing')):
        floor(SHORT_X, y, z, family)
    deck = bpy.data.objects[PREFIX + 'short_platform_deck']
    for index, span in enumerate(SHORT_CABIN):
        coordinates = [(deck.matrix_world @ vertex.co)[index] for vertex in deck.data.vertices]
        assert abs(max(coordinates) - min(coordinates) - span) < .001
    for x in (SHORT_X - .289, SHORT_X + .291):
        for y in (SHORT_Y - .20, SHORT_EXIT + .20):
            cast((x, y, .062), (x, y, DOOR_DATUM + 1.86))
    for y in (SHORT_STAIR_END - .007, SHORT_EXIT + .003, SHORT_EXIT - .004, DOOR_Y + .109, DOOR_Y):
        for x in (2.17, 3.00):
            floor(x, y, DOOR_DATUM, 'raised_stalls_landing', 'terminal_stalls_threshold')
    for x in (SHORT_X, 1.45, 1.78, 2.11, 2.44):
        floor(x, SHORT_EXIT - .20, DOOR_DATUM, 'raised_stalls_landing', headroom=True)
    cast((2.44, DOOR_Y + .23, DOOR_DATUM + 1.16), (2.44, DOOR_Y - .12, DOOR_DATUM + 1.16),
         ('terminal_pair_of_auditorium_doors',))
    triangles = sum(len(face.vertices) - 2 for obj in objects for face in obj.data.polygons)
    assert triangles < 17500, triangles
    return {
        'floorDatumsM': {'G': GROUND, '-1': CIRCLE, '-2': 0., 'stallsDoor': DOOR_DATUM},
        'mainLiftDoorWidthsM': main_widths, 'mainLiftCabinM': list(MAIN_CABIN),
        'platformClearWidthsM': short_widths, 'platformCabinM': list(SHORT_CABIN),
        'lowerLiftToPlatformRouteM': round(SHORT_X + MAIN_Y - SHORT_Y, 2),
        'fullLevelSwitchbackRisers': [HALF_STEPS, HALF_STEPS], 'longStairRiserM': LONG_RISE,
        'longStairSupportProbes': flight_count, 'switchbackLandingProbes': 9,
        'stallsRisers': SHORT_STEPS, 'stallsRiserM': SHORT_RISE, 'shortStairSupportProbes': 6,
        'barWalkingSurfaceProbes': timber_samples, 'carpetToTimberThresholdProbes': 9,
        'liftTravelEnvelopeProbes': 10, 'terminalLandingProbes': 15,
        'objects': len(objects), 'triangles': triangles, 'addedImages': 0,
    }


def audit_existing_peacock():
    historic = read(AUDITORIUM)
    collection = bpy.data.collections[historic['destinationCollection']]
    campus = bpy.data.scenes['00_CAMPUS_COMPLETE']
    visible = [obj for obj in collection.objects if not obj.hide_render and obj.name.startswith('PEA207_')]
    assert set(historic['addedObjects']) == {obj.name for obj in visible}
    assert all(obj.name not in campus.objects for obj in visible)
    named = {obj.name: obj for obj in visible}
    seats = {name: len(named[f'PEA207_{name}_seat_cushions'].data.polygons) // 6 for name in ('stalls', 'circle')}
    assert sum(seats.values()) == historic['seatCount'] == 846
    rear_walk = named['PEA207_rear_stalls_crosswalk']
    upper_z = max((rear_walk.matrix_world @ vertex.co).z for vertex in rear_walk.data.vertices)
    foyer_fit = foyer.fit()
    foyer_objects = list(bpy.data.collections[foyer.COLLECTION].objects)
    assert foyer_fit == read(foyer.OUT / 'audit.json')['fit']
    return {
        'historicalAuditoriumSeats': seats, 'historicalCrosswalkLocalZ': round(upper_z, 3),
        'historicalAuditoriumCollection': collection.name, 'ticketFoyerCollection': foyer.COLLECTION,
        'ticketFoyerFit': foyer_fit,
        'roomObjects': {obj.name: object_fingerprint(obj) for obj in visible + foyer_objects},
        'roomMaterialGraphs': {material.name: material_fingerprint(material)
                               for obj in visible + foyer_objects for material in obj.data.materials},
    }


def gallery():
    def web(point):
        x, y, z = point
        return [x, z, -y]
    return [{'code': 'PEA', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA
    evidence = read(SOURCE)
    source_hashes = {item['path']: item['sha256'] for item in evidence['evidence']}
    assert all(sha(ROOT / path) == digest for path, digest in source_hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    assert COLLECTION not in bpy.data.collections and SCENE not in bpy.data.scenes
    existing = audit_existing_peacock()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    scene.unit_settings.system = 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM
    geometry = RoomGeometry(collection, PREFIX)
    for part in (configure_materials, staircase, main_lift, bar_floor_and_walls, bar_entrance,
                 short_access, bar_counter, lounge_seating):
        part(geometry)
    notice = sign_mesh(scene, collection, 'accessible_lift_notice', 'Accessible Use Only',
                       (.011, MAIN_Y, CIRCLE + 1.037), math.pi / 2, .054, geometry.materials['sign'])
    objects = geometry.finish() + [notice]
    for obj in objects:
        obj['buildingCode'] = 'PEA'
        obj['study'] = ROOM
    views = gallery()
    space = {'code': 'PEA', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    fit = verify_fit()
    assert not bpy.data.images or not any(image.source == 'FILE' for image in bpy.data.images)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    for path in (SOURCE, AUDITORIUM, foyer.OUT / 'audit.json'):
        source_hashes[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'audit.json', {
        'version': 329, 'building': 'PEA', 'roomCode': ROOM, 'level': 'G / −1 / −2', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': source_hashes, 'sources': evidence['evidence'], 'additionalSources': evidence['additionalSources'],
        'registration': {'datum': 'Stalls bar finished floor', 'xAxis': 'Across the switchback',
                         'yAxis': 'From stalls bar toward all-level lift landing',
                         'campusPlacement': 'Independent room section with local datums'},
        'existingPeacock': existing, 'limitations': evidence['limitations'],
        'space': space, 'fit': fit, 'gallerySuggestions': views,
    })
    print('PEACOCK_ROUTE329_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.85, .74, .64, 1.)
    background.inputs['Strength'].default_value = .23
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.38
    lamps = (
        ((1.04, 1.40, 4.94), (2.66, 2.6, 2.73), 152, 2.5, (1., .87, .72)),
        ((4.04, .36, 4.77), (3.7, 2.8, 1.67), 198, 3.3, (1., .93, .82)),
        ((.21, 3.03, 5.27), (1.88, 2.0, CIRCLE), 98, .94, (1., .85, .68)),
        ((.21, 3.15, 1.82), (1.41, 2.43, 0.), 138, 1.34, (1., .85, .66)),
        ((.19, 1.70, 2.26), (1.21, .18, .16), 101, 1.18, (1., .83, .71)),
        ((1.31, -1.1, 2.53), (1.12, -2.64, .10), 126, 2.2, (1., .92, .77)),
        ((3.38, -3.04, 2.51), (4.85, -3.66, 1.02), 202, 2.05, (1., .85, .64)),
        ((5.37, -3.21, 2.28), (5.75, -2.37, 1.48), 105, 2.06, (1., .89, .71)),
        ((-.98, -3.35, 2.23), (-2.32, -3.64, .80), 94, 1.15, (1., .85, .67)),
        ((2.07, -5.10, 2.51), (2.82, -6.67, .49), 141, 1.42, (1., .90, .72)),
        ((1.14, -6.11, 2.33), (1.24, -6.25, .42), 66, .51, (.92, .94, 1.)),
        ((2.53, -7.25, 2.51), (2.8, -7.92, 1.49), 67, .64, (1., .86, .69)),
    )
    for index, (position, target, watts, size, colour) in enumerate(lamps):
        light = bpy.data.lights.new(PREFIX + f'review_light_{index}', 'AREA')
        light.energy, light.size, light.color = watts, size, colour
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    for x, z in ((2.30, 4.80), (3.71, 4.11), (5.13, 3.37), (.92, 1.92)):
        for direction in (-1, 1):
            light = bpy.data.lights.new(PREFIX + 'wall_sconce_review', 'SPOT')
            light.energy, light.spot_size = 33, math.radians(78)
            light.spot_blend, light.color = .72, (1., .76, .52)
            obj = bpy.data.objects.new(light.name, light)
            scene.collection.objects.link(obj)
            obj.location = (x, FAR_STAIR[1] - .19, z + direction * .073)
            obj.rotation_euler = Vector((0, .19, direction)).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 16, True
    scene.cycles.max_bounces = 7
    scene.render.threads_mode, scene.render.threads = 'FIXED', 3
    scene.render.resolution_x, scene.render.resolution_y = 1056, 712
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    images = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        images[str(path.relative_to(ROOT))] = sha(path)
    return images


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = active_scene()
    assert list(bpy.data.scenes.keys()) == [SCENE] and set(scene.objects) == set(bpy.data.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    fit = verify_fit()
    assert fit == audit['fit']
    images = render_views(scene)

    # Use the native integration collection and append semantics on exact v328.
    # The parent campus assembler saves and independently reopens the full model.
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    images_before = set(bpy.data.images.keys())
    assert audit_existing_peacock() == audit['existingPeacock']
    collection = component_destination(audit, COLLECTION)
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = audit['addedObjects']
    for obj in target.objects:
        collection.objects.link(obj)
    assert verify_fit() == fit
    assert {obj.name: object_fingerprint(obj) for obj in collection.objects} == audit['addedFingerprints']
    assert audit_existing_peacock() == audit['existingPeacock']
    assert set(bpy.data.images.keys()) == images_before
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': fit, 'embeddedInBaselineSession': True,
        'existingPeacockObjectsProtected': len(audit['existingPeacock']['roomObjects']),
        'views': images, 'gallerySuggestions': gallery(),
    })
    print('PEACOCK_ROUTE329_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

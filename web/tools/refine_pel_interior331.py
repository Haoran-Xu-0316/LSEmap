"""Model the surveyed public entrance, reception and main lift at Pethick-Lawrence House."""

from pathlib import Path
import json
import math
import sys

import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import component_destination, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v330-verified/LSE_campus_detailed_v330.blend'
BASE_SHA = 'cb1cf827e2c804f56fd05359a1707dd44b18141cbd0aa02f232009a571449876'
SOURCE = ROOT / 'data/collections/pel-interior331/sources.json'
OUT = ROOT / 'result/blender/pel-interior331'
COMPONENT = OUT / 'component.blend'
BUILDING = 'PEL'
COLLECTION = 'PEL_ENTRY_RECEPTION331_study'
SCENE = 'ROOM331_PEL_ENTRY_RECEPTION'
PREFIX = 'PEL_ENTRY331_'
SPACE_ID = 'pel-entrance-reception'
LABEL = '首层入口、接待与客梯'
SCOPE = '入口取自校方照片，接待与客梯动线和净宽依据AccessAble。室内墙线、台体和饰面为估算。'
EXISTING = ('PEL_EXTERIOR', 'PEL_Pethick-Lawrence House', 'PEL_PUBLIC_INTERIOR_study')

ENTRY_WIDTH = 1.04
ENTRY_HEIGHT = 2.265
WALL_HEIGHT = 2.76
LIFT_Y = 10.0
LIFT_APERTURE_WIDTH = .80
LIFT_INSIDE_WIDTH = 1.22
LIFT_INSIDE_DEPTH = 1.33
LIFT_HEIGHT = 2.15
DESK_Y = 4.70
DESK_APPROACH_X = 1.70
DESK_HIGH = 1.12
DESK_LOW = .75
LEFT_WALL, RIGHT_WALL = -3.10, 2.91
LEFT_PASSAGE, RIGHT_PASSAGE = -1.48, 1.68

VIEWS = (
    ('pel-entrance-reception', 'Clement’s Inn入口与接待台', (-.10, -.32, 1.61), (.08, 5.25, 1.40), 63.),
    ('pel-reception-lift', '接待台至客梯通道', (.91, 6.92, 1.59), (-.10, 10.06, 1.28), 56.),
    ('pel-entry-photographed-approach', 'Clement’s Inn入口正面', (-.31, -4.14, 1.65), (-.40, .48, 1.49), 56.5),
)


def configure_materials(g):
    palette = {
        'eggshell': ((.64, .631, .582), .79, 0.),
        'ceiling': ((.788, .783, .738), .79, 0.),
        'grey_shell': ((.368, .399, .412), .55, .32),
        'roadstone': ((.242, .249, .246), .81, 0.),
        'photocrop_grey': ((.263, .284, .294), .72, .05),
        'yellow_reveal': ((.876, .506, .019), .52, .02),
        'warm_red': ((.294, .045, .031), .69, 0.),
        'lse_red': ((.511, .008, .016), .57, 0.),
        'sign_white': ((.940, .921, .878), .67, 0.),
        'brushed_aluminium': ((.586, .602, .605), .34, .73),
        'dark_aluminium': ((.106, .117, .112), .42, .58),
        'door_glass': ((.85, .905, .898), .073, 0.),
        'glass_marking': ((.83, .83, .77), .78, 0.),
        'entrance_carpeting': ((.148, .134, .112), .91, 0.),
        'stone_grout': ((.258, .253, .219), .87, 0.),
        'stone_skirt': ((.358, .349, .305), .73, 0.),
        'aluminium_inlay': ((.542, .519, .477), .44, .67),
        'dark_reveal': ((.044, .043, .039), .76, .05),
        'pale_oak': ((.521, .317, .135), .47, 0.),
        'counter_surface': ((.804, .768, .672), .37, 0.),
        'seat_fabric': ((.136, .154, .146), .86, 0.),
        'seat_frame': ((.152, .163, .151), .40, .59),
        'lift_mirror': ((.822, .865, .882), .075, 1.),
        'lift_display': ((.019, .030, .028), .29, .17),
        'lighting': ((.988, .948, .837), .36, 0.),
        'number': ((.865, .890, .754), .57, 0.),
        'sign': ((.068, .066, .059), .58, 0.),
    }
    for index, tone in enumerate((.317, .333, .351, .373, .391)):
        palette[f'stone_{index}'] = ((tone, tone * .967, tone * .858), .65, 0.)
    for key, (color, roughness, metallic) in palette.items():
        old = g.materials.get(key)
        if old is not None:
            bpy.data.materials.remove(old)
        material = bpy.data.materials.new(PREFIX + key)
        g.materials[key] = material
        material.diffuse_color = (*color, 1.)
        material.use_nodes = True
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        shader.inputs['Metallic'].default_value = metallic
        if key == 'door_glass':
            shader.inputs['Transmission Weight'].default_value = .95
            material['webOpacity'] = .18
        if key in ('lighting', 'number'):
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = 1.82 if key == 'lighting' else .3
        if key.startswith('stone_') or key in ('pale_oak', 'seat_fabric', 'entrance_carpeting', 'grey_shell'):
            coords = nodes.new('ShaderNodeTexCoord')
            texture = nodes.new('ShaderNodeTexNoise')
            texture.inputs['Scale'].default_value = 98 if key == 'pale_oak' else 160
            texture.inputs['Detail'].default_value = 2.2
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Distance'].default_value = .0038
            bump.inputs['Strength'].default_value = .23
            links = material.node_tree.links
            links.new(coords.outputs['Object'], texture.inputs['Vector'])
            links.new(texture.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
            if key == 'pale_oak':
                scale = nodes.new('ShaderNodeVectorMath')
                scale.operation = 'MULTIPLY'
                scale.inputs[1].default_value = (4., 2., .062)
                links.new(coords.outputs['Object'], scale.inputs[0])
                links.new(scale.outputs['Vector'], texture.inputs['Vector'])
                colors = nodes.new('ShaderNodeValToRGB')
                for element, factor in zip(colors.color_ramp.elements, (.75, 1.14)):
                    element.color = (*(channel * factor for channel in color), 1.)
                links.new(texture.outputs['Fac'], colors.inputs[0])
                links.new(colors.outputs[0], shader.inputs['Base Color'])


def span(g, family, material, bounds):
    xmin, xmax, ymin, ymax, zmin, zmax = bounds
    g.box(family, material, ((xmin + xmax) * .5, (ymin + ymax) * .5, (zmin + zmax) * .5),
          (xmax - xmin, ymax - ymin, zmax - zmin))


def floors(g):
    span(g, 'entry_approach_ground', 'roadstone', (-3.80, 3.62, -4.38, -.79, -.128, -.001))
    areas = ((-3.80, 3.62, -.79, .0), (LEFT_WALL, RIGHT_WALL, 0., 6.50),
             (LEFT_PASSAGE, RIGHT_PASSAGE, 6.50, LIFT_Y))
    for xmin, xmax, ymin, ymax in areas:
        span(g, 'floor_substrate', 'stone_grout', (xmin, xmax, ymin, ymax, -.13, -.006))
        row_count = math.ceil((ymax - ymin) / .54)
        column_count = math.ceil((xmax - xmin) / .68)
        for row in range(row_count):
            for column in range(column_count + 1):
                x = xmin + (column - .5 * (row % 2)) * .68
                y = ymin + row * .54
                xl, xr = max(xmin + .001, x + .0015), min(xmax - .001, x + .6785)
                yt, yb = y + .0015, min(ymax - .001, y + .5385)
                if xr - xl <= .019 or yb - yt <= .019:
                    continue
                material = f'stone_{(column * 7 + row * 3 + row // 2) % 5}'
                span(g, 'stone_floor_tiles', material, (xl, xr, yt, yb, -.007, 0.))
    span(g, 'lift_floor', 'stone_skirt', (-.61, .61, LIFT_Y, LIFT_Y + LIFT_INSIDE_DEPTH, -.10, 0.))
    span(g, 'entrance_mat', 'entrance_carpeting', (-2.48, 1.71, .135, 1.53, .001, .008))
    for x in (-2.48, 1.71):
        span(g, 'entrance_mat_trim', 'aluminium_inlay', (x - .008, x + .008, .122, 1.537, .001, .009))
    for y in (.132, 1.535):
        span(g, 'entrance_mat_trim', 'aluminium_inlay', (-2.488, 1.718, y - .008, y + .008, .001, .009))


def framed_glazing(g, start, end, zbottom, ztop):
    start, end = Vector(start), Vector(end)
    axis = end - start
    center = (start + end) * .5
    angle = math.atan2(axis.y, axis.x)
    material = 'dark_aluminium'
    g.box('entrance_door_glazing', 'door_glass', (center.x, center.y, (zbottom + ztop) * .5),
          (axis.length - .035, .016, ztop - zbottom - .045), angle)
    for point in (start, end):
        g.box('entrance_glazing_stiles', material, (point.x, point.y, (zbottom + ztop) * .5),
              (.039, .043, ztop - zbottom), angle)
    for z in (zbottom + .019, ztop - .019):
        g.box('entrance_glazing_rails', material, (center.x, center.y, z), (axis.length, .062, .038), angle)
    n = max(3, math.floor(axis.length / .100))
    for index in range(1, n):
        p = start.lerp(end, index / n)
        g.box('entrance_glass_safety_marks', 'glass_marking', (p.x, p.y, 1.3), (.014, .018, .016), angle)


def photographed_entrance_surround(g):
    span(g, 'upper_entrance_base', 'grey_shell', (-2.81, 2.07, -.836, -.745, 2.90, 3.18))
    for xa, xb in ((-2.81, -1.96), (1.18, 2.07)):
        span(g, 'upper_entrance_cheeks', 'grey_shell', (xa, xb, -.819, -.698, 3.18, 4.16))
    span(g, 'upper_window_lower_yellow_reveal', 'yellow_reveal', (-1.96, 1.18, -.819, -.691, 3.18, 3.239))
    for x in (-1.952, 1.169):
        span(g, 'upper_window_side_yellow_reveal', 'yellow_reveal', (x - .029, x + .029, -.822, -.707, 3.21, 4.13))
    span(g, 'upper_window_glazing', 'door_glass', (-1.918, 1.132, -.729, -.705, 3.24, 4.13))
    span(g, 'upper_window_dark_room', 'dark_aluminium', (-1.955, 1.167, -.553, -.484, 3.192, 4.18))
    for x in (-1.906, -.871, .177, 1.121):
        span(g, 'upper_window_mullions', 'dark_aluminium', (x - .019, x + .019, -.770, -.738, 3.232, 4.143))
    for xa, xb in ((-3.80, -2.78), (2.041, 3.62)):
        span(g, 'flanking_cladding_crop', 'photocrop_grey', (xa, xb, -.791, -.641, 0., 4.20))
        for y in (1.03, 2.093, 3.155):
            span(g, 'flanking_cladding_joints', 'dark_aluminium', (xa, xb, -.792, -.790, y - .004, y + .004))


def entrance(g):
    photographed_entrance_surround(g)
    for xa, xb in ((-2.78, -2.42), (1.67, 2.04)):
        span(g, 'photographed_yellow_cheeks', 'yellow_reveal', (xa, xb, -.82, .175, 0., 2.58))
    span(g, 'photographed_yellow_soffit', 'yellow_reveal', (-2.78, 2.04, -.83, .15, 2.49, 2.62))
    span(g, 'silver_entry_fascia', 'grey_shell', (-2.81, 2.07, -.87, -.75, 2.58, 2.91))
    span(g, 'photo_entry_lse_tile', 'lse_red', (-2.31, -2.103, -.893, -.867, 2.626, 2.837))
    span(g, 'photo_building_name_panel', 'lse_red', (-2.648, -2.257, -.864, -.815, .18, 2.462))
    span(g, 'entry_head', 'dark_aluminium', (-2.42, 1.67, -.048, .067, ENTRY_HEIGHT, ENTRY_HEIGHT + .061))
    for x1, x2 in ((-2.42, -.52), (.52, 1.67)):
        span(g, 'entry_transom_pane', 'door_glass', (x1 + .026, x2 - .026, .003, .017, 2.329, 2.477))
    span(g, 'entry_transom_pane', 'door_glass', (-.49, .49, .003, .017, 2.329, 2.477))
    span(g, 'entry_transom_top', 'dark_aluminium', (-2.42, 1.67, -.024, .049, 2.478, 2.51))
    for side in (-1, 1):
        jaw = side * (ENTRY_WIDTH / 2 + .032)
        g.box('step_free_door_jamb', 'dark_aluminium', (jaw, .031, ENTRY_HEIGHT / 2),
              (.064, .10, ENTRY_HEIGHT))
    for lo, hi in ((-2.42, -2.18), (-.68, -.576), (.588, 1.095), (1.095, 1.66)):
        framed_glazing(g, (lo, .03), (hi, .03), .023, ENTRY_HEIGHT)
    framed_glazing(g, (.558, -.039), (.558, -1.045), .018, ENTRY_HEIGHT - .026)
    g.tube('entry_swing_pull', 'brushed_aluminium', (.592, -.977, .89), (.592, -.977, 1.29), .015)
    span(g, 'step_free_threshold', 'brushed_aluminium', (-.52, .52, -.055, .061, -.006, .010))
    span(g, 'right_entry_return', 'eggshell', (1.67, RIGHT_WALL + .145, .15, .32, 0., 2.76))
    span(g, 'left_entry_return', 'eggshell', (LEFT_WALL - .145, -2.42, .15, .32, 0., 2.76))

    drum_x, drum_y, radius = -1.49, .165, .784
    g.tube('revolving_door_axis', 'brushed_aluminium', (drum_x, drum_y, .022),
           (drum_x, drum_y, 2.26), .025)
    outline = [(drum_x + (radius + .044) * math.cos(i * math.tau / 36),
                drum_y + (radius + .044) * math.sin(i * math.tau / 36)) for i in range(36)]
    g.prism('drum_head', 'brushed_aluminium', outline, ENTRY_HEIGHT - .185, .21)
    for start, end in ((21., 159.), (201., 339.)):
        arc = [math.radians(start + (end - start) * index / 9) for index in range(10)]
        points = [(drum_x + radius * math.sin(turn), drum_y + radius * math.cos(turn)) for turn in arc]
        for a, b in zip(points, points[1:]):
            a, b = Vector(a), Vector(b)
            center, axis = (a + b) * .5, b - a
            angle = math.atan2(axis.y, axis.x)
            g.box('revolving_door_cylindrical_glazing', 'door_glass', (center.x, center.y, 1.055),
                  (axis.length + .001, .014, 2.03), angle)
            g.box('revolving_door_sill', 'brushed_aluminium', (center.x, center.y, .045),
                  (axis.length + .003, .035, .040), angle)
        for px, py in (points[0], points[-1]):
            g.box('revolving_door_post', 'brushed_aluminium', (px, py, 1.052), (.039, .039, 2.06))
    for degrees in (29., 149., 269.):
        angle = math.radians(degrees)
        a = (drum_x + .03 * math.cos(angle), drum_y + .03 * math.sin(angle))
        b = (drum_x + .726 * math.cos(angle), drum_y + .726 * math.sin(angle))
        framed_glazing(g, a, b, .042, ENTRY_HEIGHT - .19)


def walls_and_ceiling(g):
    span(g, 'lobby_wall', 'eggshell', (LEFT_WALL - .15, LEFT_WALL, .28, 6.50, 0., WALL_HEIGHT))
    span(g, 'lobby_wall', 'eggshell', (RIGHT_WALL, RIGHT_WALL + .15, .28, 6.50, 0., WALL_HEIGHT))
    span(g, 'observed_red_colour_at_glazing', 'warm_red', (LEFT_WALL, LEFT_WALL + .026, .56, 5.92, .11, 2.698))
    span(g, 'first_return_wall', 'eggshell', (LEFT_WALL - .15, LEFT_PASSAGE, 6.50, 6.65, 0., WALL_HEIGHT))
    span(g, 'second_return_wall', 'eggshell', (RIGHT_PASSAGE, RIGHT_WALL + .15, 6.50, 6.65, 0., WALL_HEIGHT))
    span(g, 'lift_passage_wall', 'eggshell', (LEFT_PASSAGE - .15, LEFT_PASSAGE, 6.65, 10.11, 0., 2.59))
    span(g, 'lift_passage_wall', 'eggshell', (RIGHT_PASSAGE, RIGHT_PASSAGE + .15, 6.65, 10.11, 0., 2.59))
    for x, y0, y1 in ((LEFT_WALL + .026, .32, 6.49), (RIGHT_WALL - .023, .32, 6.49),
                    (LEFT_PASSAGE + .021, 6.65, 9.99), (RIGHT_PASSAGE - .021, 6.65, 9.99)):
        span(g, 'low_stone_skirting', 'stone_skirt', (x - .014, x + .014, y0, y1, 0., .106))
    span(g, 'lobby_ceiling', 'ceiling', (LEFT_WALL - .14, RIGHT_WALL + .14, .16, 6.54, WALL_HEIGHT, WALL_HEIGHT + .13))
    span(g, 'passage_ceiling', 'ceiling', (LEFT_PASSAGE - .14, RIGHT_PASSAGE + .14, 6.54, LIFT_Y + .13, 2.59, 2.74))
    span(g, 'lobby_to_passage_soffit', 'ceiling',
         (LEFT_PASSAGE, RIGHT_PASSAGE, 6.45, 6.56, 2.59, WALL_HEIGHT + .02))
    for x in (-2.15, -.53, 1.93):
        for y in (1.17, 3.15, 5.14):
            g.tube('downlight_trim', 'brushed_aluminium', (x, y, 2.721), (x, y, 2.761), .066)
            g.tube('downlight_diffusers', 'lighting', (x, y, 2.717), (x, y, 2.723), .045)
    for y in (7.28, 8.85):
        span(g, 'passage_light_housing', 'brushed_aluminium', (-.493, .517, y - .083, y + .083, 2.566, 2.599))
        span(g, 'passage_light_bar', 'lighting', (-.445, .469, y - .051, y + .051, 2.562, 2.568))


def desk_and_seating(g):
    for y0, y1, height in ((3.55, 4.28, DESK_LOW), (4.28, 5.86, DESK_HIGH)):
        outline = ((DESK_APPROACH_X + .045, y0 + .12), (DESK_APPROACH_X + .17, y0 + .012),
                   (2.58, y0 + .012), (2.58, y1 - .012),
                   (DESK_APPROACH_X + .17, y1 - .012), (DESK_APPROACH_X + .045, y1 - .125))
        g.prism('solid_counter_body', 'pale_oak', outline, .081, height - .13)
        foot = ((DESK_APPROACH_X + .14, y0 + .105), (2.47, y0 + .105),
                (2.47, y1 - .102), (DESK_APPROACH_X + .14, y1 - .102))
        g.prism('counter_recessed_plinth', 'dark_reveal', foot, 0., .081)
        top_outline = ((DESK_APPROACH_X, y0 + .11), (DESK_APPROACH_X + .125, y0),
                       (2.62, y0), (2.62, y1), (DESK_APPROACH_X + .125, y1),
                       (DESK_APPROACH_X, y1 - .115))
        family = 'accessible_counter_low' if height == DESK_LOW else 'reception_counter_high'
        g.prism(family, 'counter_surface', top_outline, height - .049, .049)
    for y in (3.78, 3.995, 4.50, 4.76, 5.02, 5.28, 5.54):
        g.box('veneered_counter_panel_joints', 'dark_reveal', (DESK_APPROACH_X + .044, y, .390),
              (.003, .0055, .61))
    g.box('desk_monitor_housing', 'dark_aluminium', (2.33, 4.73, 1.37), (.062, .48, .284), .09)
    g.box('desk_monitor_back_inset', 'sign', (2.291, 4.726, 1.37), (.013, .43, .247), .09)
    g.tube('desk_monitor_support', 'dark_aluminium', (2.33, 4.73, DESK_HIGH), (2.33, 4.73, 1.30), .026)
    g.box('desk_monitor_support', 'dark_aluminium', (2.32, 4.73, DESK_HIGH + .010), (.243, .277, .020), .09)
    for y in (2.69, 3.33, 3.97):
        g.box('waiting_seats', 'seat_fabric', (-2.54, y, .456), (.550, .574, .105), 0.)
        g.box('waiting_backrests', 'seat_fabric', (-2.806, y, .731), (.091, .573, .435), 0.)
    g.tube('waiting_link_beam', 'seat_frame', (-2.54, 2.39, .346), (-2.54, 4.271, .346), .039)
    for y in (2.55, 4.10):
        g.tube('waiting_seat_legs', 'seat_frame', (-2.60, y, .051), (-2.54, y, .407), .023)
        g.tube('waiting_seat_ground_feet', 'seat_frame', (-2.82, y, .031), (-2.30, y, .031), .026)


def main_lift(g):
    far = LIFT_Y + LIFT_INSIDE_DEPTH
    opening_half = LIFT_APERTURE_WIDTH * .5
    cabin_half = LIFT_INSIDE_WIDTH * .5
    for side in (-1, 1):
        a, b = sorted((side * opening_half, side * (cabin_half + .035)))
        span(g, 'lift_clear_jambs', 'brushed_aluminium', (a, b, LIFT_Y - .052, LIFT_Y + .073, 0., LIFT_HEIGHT))
        a, b = sorted((side * (cabin_half + .035), side * (abs(LEFT_PASSAGE) if side < 0 else RIGHT_PASSAGE)))
        span(g, 'lift_portal_wall', 'eggshell', (a, b, LIFT_Y - .036, LIFT_Y + .193, 0., 2.59))
        a, b = sorted((side * cabin_half, side * (cabin_half + .046)))
        span(g, 'lift_cabin_sides', 'brushed_aluminium', (a, b, LIFT_Y + .071, far, 0., 2.285))
    span(g, 'lift_portal_header', 'brushed_aluminium',
         (-.645, .645, LIFT_Y - .052, LIFT_Y + .061, LIFT_HEIGHT, LIFT_HEIGHT + .145))
    span(g, 'lift_surround_top', 'eggshell', (-.645, .645, LIFT_Y - .029, LIFT_Y + .156, LIFT_HEIGHT + .145, 2.59))
    span(g, 'lift_sill', 'brushed_aluminium', (-.40, .40, LIFT_Y - .031, LIFT_Y + .082, -.012, .001))
    for y in (9.99, 10.004, 10.029, 10.057):
        span(g, 'lift_sill_guide_slots', 'dark_reveal', (-.399, .399, y - .0018, y + .0018, .001, .003))
    span(g, 'lift_cabin_back', 'brushed_aluminium', (-.656, .656, far, far + .045, 0., 2.285))
    span(g, 'cabin_mirror_trim', 'dark_aluminium', (-.49, .49, far - .027, far, 1.08, 2.05))
    span(g, 'cabin_mirror', 'lift_mirror', (-.477, .477, far - .030, far - .025, 1.094, 2.035))
    span(g, 'cabin_ceiling', 'brushed_aluminium', (-.652, .652, LIFT_Y + .055, far + .036, 2.27, 2.32))
    span(g, 'cabin_ceiling_diffuser', 'lighting', (-.46, .46, LIFT_Y + .31, far - .287, 2.258, 2.272))
    for side in (-1, 1):
        x = side * .552
        g.tube('cabin_grab_rail', 'brushed_aluminium', (x, LIFT_Y + .25, .891), (x, far - .126, .891), .021)
        for y in (LIFT_Y + .31, far - .188):
            g.tube('cabin_rail_brackets', 'brushed_aluminium', (x, y, .891), (side * .612, y, .891), .017)
    span(g, 'lift_digit_panel', 'lift_display', (-.116, .116, LIFT_Y - .072, LIFT_Y - .049, 2.184, 2.263))
    span(g, 'lift_landing_information_frame', 'dark_aluminium', (-1.116, -.742, LIFT_Y - .052, LIFT_Y - .035, 1.31, 1.811))
    span(g, 'lift_landing_information_card', 'sign_white', (-1.102, -.756, LIFT_Y - .054, LIFT_Y - .051, 1.324, 1.796))
    for index, line_width in enumerate((.198, .240, .170, .213)):
        z = 1.558 - index * .041
        span(g, 'lift_landing_information_rules', 'stone_skirt', (-1.07, -1.07 + line_width, LIFT_Y - .055, LIFT_Y - .053, z, z + .010))
    span(g, 'lift_call_plate', 'brushed_aluminium', (.765, .883, LIFT_Y - .064, LIFT_Y - .036, 1.004, 1.215))
    g.tube('lift_call_button', 'dark_aluminium', (.824, LIFT_Y - .069, 1.102), (.824, LIFT_Y - .059, 1.102), .024)
    g.tube('lift_call_button_indicator', 'lighting', (.824, LIFT_Y - .073, 1.102),
           (.824, LIFT_Y - .067, 1.102), .013)
    span(g, 'cabin_control_face', 'dark_aluminium', (.591, .611, LIFT_Y + .12, LIFT_Y + .218, .902, 1.218))
    for z in (.945, .995, 1.045, 1.095, 1.145):
        g.tube('cabin_control_buttons', 'brushed_aluminium', (.578, LIFT_Y + .163, z),
               (.593, LIFT_Y + .163, z), .013)


def sign_mesh(g, family, words, xyz, rotation, size, material):
    sign = bpy.data.curves.new(PREFIX + family, 'FONT')
    sign.body, sign.align_x, sign.align_y, sign.size = words, 'CENTER', 'CENTER', size
    temp = bpy.data.objects.new(sign.name, sign)
    g.collection.objects.link(temp)
    mesh = bpy.data.meshes.new_from_object(temp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(temp)
    bpy.data.curves.remove(sign)
    mesh.materials.append(g.materials[material])
    mesh.transform(Matrix.Translation(Vector(xyz)) @ Euler(rotation).to_matrix().to_4x4())
    obj = bpy.data.objects.new(PREFIX + family, mesh)
    g.collection.objects.link(obj)
    return obj


def signs(g):
    bpy.context.view_layer.update()
    return [
        sign_mesh(g, 'entrance_lse', 'LSE', (-2.204, -.894, 2.728),
                  (math.pi / 2, 0., 0.), .090, 'sign_white'),
        sign_mesh(g, 'entrance_name_panel', 'PETHICK-LAWRENCE HOUSE', (-2.446, -.865, 1.333),
                  (math.pi / 2, math.pi / 2, 0.), .106, 'sign_white'),
        sign_mesh(g, 'entrance_building_name', 'Pethick-Lawrence House', (-.33, -.873, 2.74),
                  (math.pi / 2, 0., 0.), .173, 'sign'),
        sign_mesh(g, 'reception_wall_caption', 'Reception', (RIGHT_WALL - .004, 4.63, 1.74),
                  (math.pi / 2, 0., -math.pi / 2), .155, 'sign'),
        sign_mesh(g, 'lift_landing_information_title', 'Lift', (-.928, LIFT_Y - .055, 1.698),
                  (math.pi / 2, 0., 0.), .101, 'sign'),
        sign_mesh(g, 'lift_floor_readout', 'G', (0., LIFT_Y - .074, 2.223),
                  (math.pi / 2, 0., 0.), .055, 'number'),
    ]


def ray_tree(objects):
    vertices, polygons = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(tuple(obj.matrix_basis @ v.co) for v in obj.data.vertices)
        polygons.extend(tuple(offset + vertex for vertex in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, polygons, all_triangles=False)


def related(collection, *families):
    matches = [obj for obj in collection.objects if obj.name.startswith(tuple(PREFIX + family for family in families))]
    assert matches, families
    return matches


def approach_view_proof(collection, scene_geometry):
    _, _, eye, target, fov = VIEWS[-1]
    eye, target = Vector(eye), Vector(target)
    view = (target - eye).to_track_quat('-Z', 'Y').inverted()
    slope = math.tan(math.radians(fov) / 2)
    samples = (
        ('red building panel', 'photo_building_name_panel', (-2.59, -.864, 1.54)),
        ('yellow left cheek', 'photographed_yellow_cheeks', (-2.72, -.82, 1.57)),
        ('yellow right cheek', 'photographed_yellow_cheeks', (1.86, -.82, 1.57)),
        ('revolving door', 'drum_head', (-1.49, -.64, 2.185)),
    )
    for label, family, point in samples:
        ray = Vector(point) - eye
        x, y, z = view @ ray
        assert z < 0 and abs(x) < -z * slope * 1120 / 772 and abs(y) < -z * slope, label
        visible = ray_tree(related(collection, family)).ray_cast(eye, ray.normalized(), ray.length + .025)[3]
        first = scene_geometry.ray_cast(eye, ray.normalized(), ray.length + .025)[3]
        assert visible is not None and first is not None and abs(visible - first) < .008, (label, visible, first)
    for x in (-.30, 0., .30):
        portal = Vector((x, .17, 1.44)) - eye
        assert scene_geometry.ray_cast(eye, portal.normalized(), portal.length)[0] is None, x
    return [label for label, _, _ in samples]


def verify_fit():
    """Measure real surfaces and test the visible passage in an appended or standalone scene."""
    collection = bpy.data.collections[COLLECTION]
    assert collection.get('roomSample') and collection.get('roomCode') == LABEL
    front_jambs = ray_tree(related(collection, 'step_free_door_jamb'))
    lift_jambs = ray_tree(related(collection, 'lift_clear_jambs'))
    cabin_walls = ray_tree(related(collection, 'lift_cabin_sides', 'lift_cabin_back'))
    floor = ray_tree(related(collection, 'entry_approach_ground', 'floor_substrate', 'stone_floor_tiles', 'entrance_mat', 'lift_floor', 'step_free_threshold', 'lift_sill'))
    scene_geometry = ray_tree(collection.objects)
    measured_openings = []
    for tree, position, requested in ((front_jambs, .031, ENTRY_WIDTH), (lift_jambs, LIFT_Y + .01, LIFT_APERTURE_WIDTH)):
        probes = []
        for z in (.27, .89, 1.56, 2.04):
            edges = [tree.ray_cast((0., position, z), (side, 0., 0.), 1.)[3] for side in (-1., 1.)]
            assert all(edge is not None and abs(edge - requested / 2) < .000025 for edge in edges), (position, z, edges)
            probes.append(sum(edges))
        measured_openings.append(round(min(probes), 3))
    cabin_edges = [cabin_walls.ray_cast((0., LIFT_Y + .65, .6), (side, 0., 0.), 1.)[3] for side in (-1., 1.)]
    cabin_back = cabin_walls.ray_cast((0., LIFT_Y, .6), (0., 1., 0.), 1.6)[3]
    assert all(distance is not None and abs(distance - LIFT_INSIDE_WIDTH / 2) < .000025 for distance in cabin_edges)
    assert cabin_back is not None and abs(cabin_back - LIFT_INSIDE_DEPTH) < .000025
    probes = 0
    for lateral in (-.31, 0., .31):
        for step in range(63):
            y = -1.36 + .20 * step
            ground = floor.ray_cast((lateral, y, .022), (0., 0., -1.), .06)[0]
            assert ground is not None and -.0061 <= ground.z <= .0101, (lateral, y, ground)
            obstructed = scene_geometry.ray_cast((lateral, y, .023), (0., 0., 1.), 2.03)[0]
            assert obstructed is None, (lateral, y, obstructed)
            probes += 1
    heights = []
    for family, y, documented_range in (('accessible_counter_low', 3.93, (0., .76)),
                                        ('reception_counter_high', DESK_Y, (1.10, 1.4))):
        countertop = ray_tree(related(collection, family))
        for x in (1.81, 2.04, 2.48):
            hit = countertop.ray_cast((x, y, 1.5), (0., 0., -1.), 1.0)[0]
            assert hit is not None and documented_range[0] <= hit.z <= documented_range[1], (family, x, hit)
        heights.append(round(hit.z, 3))
    desk_front_distance = math.hypot(DESK_APPROACH_X, DESK_Y)
    assert abs(desk_front_distance - 5.) < .025
    clear_view = scene_geometry.ray_cast((0., .22, 1.40), Vector((DESK_APPROACH_X, DESK_Y - .22, -.34)).normalized(), 4.60)[0]
    assert clear_view is None, clear_view
    approach_checks = approach_view_proof(collection, scene_geometry)
    triangles = sum(len(face.vertices) - 2 for obj in collection.objects for face in obj.data.polygons)
    assert len(collection.objects) <= 100 and triangles < 11000, (len(collection.objects), triangles)
    return {
        'stepFreeEntranceWidthMetres': measured_openings[0], 'liftOpeningMetres': measured_openings[1],
        'liftCabinMetres': [round(sum(cabin_edges), 3), round(cabin_back, 3)],
        'liftFromEntryMetresApproximate': LIFT_Y, 'counterSightlineClear': True,
        'counterFromEntryMetresApproximate': round(desk_front_distance, 2),
        'counterHeightsMetresRepresentative': {'low': heights[0], 'high': heights[1]},
        'routeFloorProbes': probes, 'routeHeadroomProbes': probes,
        'approachViewVisibleFeatures': approach_checks, 'approachUnobstructedPortalRays': 3,
        'meshObjects': len(collection.objects), 'triangles': triangles, 'addedImages': 0,
    }


def protected_pel():
    objects = {obj.name: obj for name in EXISTING for obj in bpy.data.collections[name].all_objects}
    assert sum(obj.name.startswith('PEL_V20_INTB_') for obj in objects.values()) == 19
    return {
        'memberships': {name: sorted(bpy.data.collections[name].all_objects.keys()) for name in EXISTING},
        'objects': {name: object_fingerprint(obj) for name, obj in sorted(objects.items())},
        'materials': {mat.name: material_fingerprint(mat) for obj in objects.values()
                      if obj.type == 'MESH' for mat in obj.data.materials if mat},
    }


def gallery():
    def as_web(point):
        x, y, z = point
        return [x, z, -y]
    return [{'code': BUILDING, 'spaceId': SPACE_ID, 'name': name, 'label': heading,
             'view': {'position': as_web(eye), 'target': as_web(target), 'fov': fov}}
            for name, heading, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA
    evidence = read(SOURCE)
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    existing = protected_pel()
    assert COLLECTION not in bpy.data.collections and SCENE not in bpy.data.scenes
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    scene.unit_settings.system = 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, LABEL
    geometry = RoomGeometry(collection, PREFIX)
    configure_materials(geometry)
    for stage in (floors, entrance, walls_and_ceiling, desk_and_seating, main_lift):
        stage(geometry)
    signage = signs(geometry)
    objects = [*geometry.finish(), *signage]
    for obj in objects:
        obj['buildingCode'], obj['floorId'], obj['study'] = BUILDING, 'G', LABEL
    views = gallery()
    space = {'code': BUILDING, 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    bpy.context.view_layer.update()
    fit = verify_fit()
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 331, 'building': BUILDING, 'roomCode': LABEL, 'level': 'G', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'existingPel': existing, 'sourceHashes': {str(SOURCE.relative_to(ROOT)): sha(SOURCE)},
        'sources': evidence['evidence'], 'additionalSources': evidence['additionalSources'], 'limitations': evidence['limitations'],
        'registration': {'localDatum': 'Centre of finished step-free doorway at Clement’s Inn = (0, 0, 0)',
                         'longAxis': 'Into reception and toward main public lift from doorway',
                         'campusPlacement': 'Independent interior study, not asserted as co-registered to the exterior',
                         'confirmedMeasuresMetres': {'entrance': ENTRY_WIDTH, 'liftDoor': LIFT_APERTURE_WIDTH,
                                                    'liftCabin': [LIFT_INSIDE_WIDTH, LIFT_INSIDE_DEPTH]}},
        'space': space, 'fit': fit, 'gallerySuggestions': views,
    })
    print('PEL_INTERIOR331_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.76, .85, 1., 1.)
    background.inputs['Strength'].default_value = .26
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    lamps = (
        ((-2.95, -4.98, 4.26), (-.61, -.58, 1.73), 313, 4.30, (.91, .94, 1.)),
        ((-.38, -2.78, 2.36), (-.12, 4.1, .78), 440, 3.1, (.82, .91, 1.)),
        ((-.76, 1.78, 2.67), (-.22, 2.52, .67), 56, 2.46, (1., .936, .842)),
        ((.96, 4.18, 2.68), (1.9, 4.76, .72), 99, 1.90, (1., .938, .86)),
        ((-1.84, 4.82, 2.67), (-2.1, 3.90, .65), 72, 1.77, (1., .93, .82)),
        ((-.10, 7.28, 2.54), (.18, 8.05, .71), 42, 1.36, (1., .959, .90)),
        ((.12, 9.22, 2.53), (.07, 10.05, .92), 29, 1.14, (1., .956, .89)),
        ((0., 10.63, 2.23), (0., 10.58, .78), 16, .75, (.95, .961, 1.)),
    )
    for index, (eye, target, energy, size, color) in enumerate(lamps):
        light = bpy.data.lights.new(PREFIX + f'review_light_{index}', 'AREA')
        light.energy, light.size, light.color = energy, size, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = eye
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 18, True
    scene.cycles.max_bounces = 7
    scene.render.threads_mode, scene.render.threads = 'FIXED', 3
    scene.render.resolution_x, scene.render.resolution_y = 1120, 772
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    images = {}
    for name, _, eye, target, fov in VIEWS:
        scene.view_settings.exposure = -.67 if name == 'pel-entry-photographed-approach' else -.34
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
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    assert list(bpy.data.scenes.keys()) == [SCENE] and set(scene.objects) == set(bpy.data.objects)
    assert all(obj.type == 'MESH' for obj in scene.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    fit = verify_fit()
    assert fit == audit['fit']
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    initial_images = set(bpy.data.images.keys())
    assert protected_pel() == audit['existingPel']
    room = component_destination(audit, COLLECTION)
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = audit['addedObjects']
    for obj in target.objects:
        room.objects.link(obj)
    assert verify_fit() == fit
    assert {obj.name: object_fingerprint(obj) for obj in room.objects} == audit['addedFingerprints']
    assert protected_pel() == audit['existingPel']
    assert set(bpy.data.images.keys()) == initial_images
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    images = render_views(scene)
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'embeddedInBaselineSession': True, 'fit': fit,
        'existingPelObjectsProtected': len(audit['existingPel']['objects']),
        'views': images, 'gallerySuggestions': gallery(),
    })
    print('PEL_INTERIOR331_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

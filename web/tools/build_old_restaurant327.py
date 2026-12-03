"""Build and reopen the photograph-supported OLD.4.FFR servery study in Blender."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v326-verified/LSE_campus_detailed_v326.blend'
BASE_SHA = '0284f9c237c725245a1b06edc852e7b921b06d12b52a1a50358ace24f61e9601'
EVIDENCE = ROOT / 'data/collections/old-restaurant327'
SOURCE_RECORD = EVIDENCE / 'sources.json'
OUT = ROOT / 'result/blender/old-restaurant327'
COMPONENT = OUT / 'component.blend'
PREFIX = 'OLD_FFR327_'
COLLECTION = 'OLD_FOURTH_FLOOR_RESTAURANT327_study'
SCENE = 'ROOM327_OLD_FOURTH_FLOOR_RESTAURANT'
ROOM = 'OLD.4.FFR'
SPACE_ID = 'old-fourth-floor-restaurant'
LABEL = 'Old Building四层餐厅取餐区'
SCOPE = ('依据LSE与AccessAble照片还原四层取餐区的弧形沙拉台、玻璃罩、立柱和通道。'
         '两道取餐闸门净宽各0.85米，其余尺寸按照片估算。')

FLOOR = (-5.24, 5.36, -3.92, 8.72)
CEILING = 2.61
GATE_Y = -1.91
GATE_WIDTH = .85
GATES = (('left', -1.26), ('right', .47))
ISLAND_X, ISLAND_Y = 1.08, 1.60
ISLAND_WIDTH, ISLAND_LENGTH = 1.62, 4.12
ISLAND_TOP = .939
GLASS_Y = (.12, 3.12)
GLASS_Z = 1.53
GLASS_THICKNESS = .009
VIEWS = (
    ('old-ffr-servery-interior', LABEL, (1.72, -3.70, 1.68), (.34, 4.37, 1.15), 54),
    ('old-ffr-salad-counter', '弧形沙拉台与玻璃罩', (-1.34, -.10, 1.65), (1.17, 2.24, 1.41), 49),
)

FINISHES = {
    'floor': ((.294, .310, .286), .35), 'threshold_floor': ((.247, .266, .247), .43),
    'joint': ((.216, .234, .217), .51), 'inlay': ((.022, .031, .029), .40),
    'wall': ((.663, .676, .638), .76), 'ceiling': ((.690, .702, .645), .42),
    'ceiling_gap': ((.341, .351, .331), .76), 'porcelain': ((.885, .892, .841), .27),
    'laminate': ((.688, .702, .652), .33), 'laminate_warm': ((.664, .648, .587), .36),
    'steel': ((.470, .489, .465), .29), 'steel_trim': ((.530, .558, .542), .20),
    'gate_post': ((.095, .110, .110), .28), 'rubber': ((.033, .042, .041), .63),
    'solid_surface': ((.024, .031, .028), .28), 'glass': ((.922, .982, .962), .058),
    'emitter': ((.988, .951, .840), .25), 'orange_sign': ((.638, .153, .022), .63),
    'burgundy_sign': ((.272, .040, .042), .57), 'sage_sign': ((.196, .345, .330), .53),
    'blue_sign': ((.043, .228, .333), .58), 'paper': ((.882, .864, .788), .70),
    'screen': ((.043, .080, .088), .27), 'walnut': ((.206, .144, .113), .46),
    'lettuce': ((.203, .383, .041), .64), 'basil': ((.058, .235, .026), .67),
    'chive': ((.103, .317, .037), .64), 'carrot': ((.857, .215, .033), .52),
    'tomato': ((.562, .046, .023), .53), 'lemon': ((.834, .613, .074), .53),
    'cucumber': ((.346, .502, .112), .56), 'amber': ((.361, .127, .031), .23),
    'bottle_green': ((.032, .162, .071), .30),
}


def configure_materials(g):
    for material in g.materials.values():
        bpy.data.materials.remove(material)
    g.materials.clear()
    for key, (colour, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.use_nodes = True
        material.diffuse_color = (*colour, 1)
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key in ('steel', 'steel_trim', 'gate_post'):
            shader.inputs['Metallic'].default_value = .73 if key != 'gate_post' else .37
            shader.inputs['Anisotropic'].default_value = .28
        if key in ('solid_surface', 'floor'):
            shader.inputs['Specular IOR Level'].default_value = .32
        if key == 'glass':
            shader.inputs['Transmission Weight'].default_value = .97
            shader.inputs['IOR'].default_value = 1.46
            material['webOpacity'], material['webClosedGlazing'] = .19, True
        if key == 'emitter':
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = 3.1
            material['webEmission'] = True
        if key in ('floor', 'threshold_floor', 'steel', 'walnut'):
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 120 if key != 'walnut' else 43
            noise.inputs['Detail'].default_value = 2
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Distance'].default_value = .003 if key == 'floor' else .0014
            bump.inputs['Strength'].default_value = .21
            links = material.node_tree.links
            links.new(nodes.new('ShaderNodeTexCoord').outputs['Object'], noise.inputs['Vector'])
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
            if key in ('floor', 'threshold_floor'):
                ramp = nodes.new('ShaderNodeValToRGB')
                ramp.color_ramp.elements[0].position = .24
                ramp.color_ramp.elements[0].color = (*(v * .71 for v in colour), 1)
                ramp.color_ramp.elements[1].position = .80
                ramp.color_ramp.elements[1].color = (*(v * 1.17 for v in colour), 1)
                links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
                links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
        g.materials[key] = material


def rounded_outline(x, y, width, length, front, back, steps=6):
    corners = ((1, -1, front), (1, 1, back), (-1, 1, back), (-1, -1, front))
    return [(x + sx * (width / 2 - radius) + radius * math.cos(angle),
             y + sy * (length / 2 - radius) + radius * math.sin(angle))
            for i, (sx, sy, radius) in enumerate(corners)
            for angle in (math.pi / 2 * (i - 1 + step / steps) for step in range(steps + 1))]


def ring_solid(g, name, material, rings):
    count = len(rings[0])
    vertices = [point for ring in rings for point in ring]
    top = count * (len(rings) - 1)
    faces = [tuple(reversed(range(count))), tuple(range(top, top + count))]
    for offset in range(0, top, count):
        for i in range(count):
            a, b = offset + i, offset + (i + 1) % count
            faces.append((a, b, b + count, a + count))
    g.add(name, material, vertices, faces)


def eased_plate(g, name, material, x, y, width, length, front, back, z, thickness, bevel=.004):
    sections = ((z, bevel), (z + bevel, 0), (z + thickness - bevel, 0),
                (z + thickness, bevel))
    rings = [[(px, py, level) for px, py in rounded_outline(
        x, y, width - 2 * inset, length - 2 * inset, front - inset, back - inset)]
        for level, inset in sections]
    ring_solid(g, name, material, rings)


def circular_profile(g, name, material, x, y, profile, segments=16):
    rings = [[(x + radius * math.cos(i * math.tau / segments),
               y + radius * math.sin(i * math.tau / segments), z)
              for i in range(segments)] for radius, z in profile]
    ring_solid(g, name, material, rings)


def floor_fragment(g):
    x0, x1, y0, y1 = FLOOR
    mid_x = (x0 + x1) / 2
    g.box('floor_underside', 'joint', (mid_x, (y0 + y1) / 2, -.082), (x1 - x0, y1 - y0, .136))
    for a, b, material in ((y0, GATE_Y, 'threshold_floor'), (GATE_Y, y1, 'floor')):
        g.box('floor_finish', material, (mid_x, (a + b) / 2, -.009), (x1 - x0, b - a, .018))
    g.box('flush_gate_threshold', 'steel', (mid_x, GATE_Y, -.0005), (x1 - x0, .023, .003))
    for a, b, width in (((-2.92, -1.64), (-2.92, 4.33), .044),
                         ((2.19, -.99), (2.19, 6.58), .057),
                         ((3.76, -1.65), (3.76, 6.51), .066),
                         ((3.77, -.79), (5.29, -.79), .044),
                         ((-.06, -.27), (.61, -.27), .047)):
        dx, dy = b[0] - a[0], b[1] - a[1]
        g.box('dark_floor_inlays', 'inlay', ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, .0007),
              (math.hypot(dx, dy), width, .0021), math.atan2(dy, dx))
    for x in (-4.12, -1.97, .10, 2.79, 4.61):
        g.box('floor_control_joints', 'joint', (x, (GATE_Y + y1) / 2, .00015),
              (.0025, y1 - GATE_Y, .0008))


def ceiling_and_visible_backdrop(g):
    x0, x1, y0, y1 = FLOOR
    g.box('suspended_soffit', 'ceiling_gap', ((x0 + x1) / 2, (y0 + y1) / 2, CEILING + .077),
          (x1 - x0, y1 - y0, .080))
    for row in range(11):
        for col in range(8):
            width, length = (x1 - x0) / 8, (y1 - y0) / 11
            g.box('ceiling_panels', 'ceiling', (x0 + width * (col + .5),
                  y0 + length * (row + .5), CEILING + .013), (width - .005, length - .004, .026))
    g.box('visible_service_back_wall', 'wall', (-1.07, 6.00, 1.31), (8.34, .13, 2.62))
    g.box('visible_till_back_wall', 'wall', (3.86, 8.66, 1.31), (2.98, .12, 2.62))
    g.box('visible_side_wall', 'wall', (5.29, 3.29, 1.31), (.14, 10.73, 2.62))
    g.box('short_service_wall_return', 'wall', (-5.17, 3.40, 1.31), (.14, 5.25, 2.62))
    g.box('warm_casework_end', 'walnut', (5.15, -.06, 1.30), (.18, 1.01, 2.60))
    for x, y, size in ((0, GATE_Y, .56), (-2.48, 1.85, .63), (-1.02, 5.89, .42)):
        g.box('white_square_columns', 'wall', (x, y, CEILING / 2), (size, size, CEILING))
        g.box('stainless_column_skirtings', 'steel', (x, y, .048), (size + .014, size + .014, .096))
    g.box('threshold_beam', 'wall', (-.89, GATE_Y, 2.54), (2.94, .59, .14))
    for x, y, z, width, height, colour in ((0, GATE_Y - .29, 1.98, .46, .40, 'blue_sign'),
                                           (-2.48, 1.527, 1.52, .34, .21, 'paper')):
        g.box('column_notice_frames', 'rubber', (x, y, z), (width + .026, .014, height + .026))
        g.box('column_notice_faces', colour, (x, y - .009, z), (width, .009, height))
        for line in range(4):
            g.box('column_notice_rules', 'wall' if colour == 'blue_sign' else 'gate_post',
                  (x, y - .014, z + height * (.25 - line * .15)), (width * (.78 - line * .06), .001, .004))
    lights = ((-3.9, -2.0), (-.87, -.44), (2.35, -1.28), (4.18, -.46), (-3.48, 1.09),
              (-1.63, 1.72), (1.65, 2.08), (3.72, 2.45), (2.33, 4.2), (3.84, 4.48),
              (3.67, 6.38), (4.54, 7.45), (4.32, 8.14))
    for x, y in lights:
        circular_profile(g, 'recessed_light_trim', 'steel_trim', x, y,
                         ((.066, CEILING - .009), (.066, CEILING + .003)))
        circular_profile(g, 'recessed_diffusers', 'emitter', x, y,
                         ((.054, CEILING - .012), (.054, CEILING - .007)))
    for x, y in ((-4.18, 4.54), (-2.94, 4.96), (-.85, 4.62), (1.34, 4.64), (3.51, 5.70)):
        g.box('square_ceiling_diffusers', 'emitter', (x, y, CEILING - .005), (.56, .56, .010))
    for x, y in ((3.28, -.47), (3.34, 5.31)):
        g.box('cassette_trim', 'ceiling', (x, y, CEILING - .018), (.82, .88, .046))
        g.box('cassette_intake', 'gate_post', (x, y, CEILING - .044), (.51, .51, .012))
        for i in range(17):
            g.box('cassette_louvres', 'steel', (x + (i - 8) * .028, y, CEILING - .052),
                  (.009, .48, .009))
        for trim in (-.34, .34):
            g.box('cassette_outlets', 'gate_post', (x + trim, y, CEILING - .043), (.035, .64, .010))
    for y in (3.50, 4.5, 5.5):
        g.box('service_linear_air_grille', 'gate_post', (-3.67, y, CEILING - .006), (.038, .99, .012))


def servery_gates(g):
    for name, left in GATES:
        right = left + GATE_WIDTH
        hinge_x, latch_x = left - .054, right + .026
        g.box(f'{name}_gate_hinge_post', 'gate_post', (hinge_x, GATE_Y, .488), (.108, .17, .976))
        g.box(f'{name}_gate_hinge_cap', 'steel', (hinge_x, GATE_Y, .985), (.108, .183, .018))
        g.box(f'{name}_gate_receiver', 'steel', (latch_x, GATE_Y, .421), (.052, .058, .842))
        g.box('gate_floor_mounts', 'steel', (hinge_x, GATE_Y, .014), (.108, .22, .028))
        g.box('gate_floor_mounts', 'steel', (latch_x, GATE_Y, .013), (.052, .11, .026))
        # Open swing arms keep the measured clearance between the fixed posts.
        arm_x = hinge_x + .010
        for z in (.685, .802):
            g.tube('open_gate_arms', 'steel_trim', (arm_x, GATE_Y + .067, z),
                   (arm_x, GATE_Y + .80, z), .012)
        g.tube('open_gate_arms', 'steel_trim', (arm_x, GATE_Y + .80, .685),
               (arm_x, GATE_Y + .80, .802), .012)
    for a, b in ((-2.18, -1.36), (1.38, 2.25)):
        for x in (a, b):
            g.tube('fixed_threshold_rails', 'steel_trim', (x, GATE_Y, .016), (x, GATE_Y, .818), .016)
        for z in (.705, .818):
            g.tube('fixed_threshold_rails', 'steel_trim', (a, GATE_Y, z), (b, GATE_Y, z), .013)


def rolled_salad_glass(g):
    # A shallow roll at both customer edges, with thickness on its inner and outer skins.
    half = [(.45 + .19 * math.sin(a), GLASS_Z - .19 * (1 - math.cos(a)))
            for a in (math.radians(12 * i) for i in range(7))]
    profile = [(-x, z) for x, z in reversed(half)] + half
    section = profile + [(x, z - GLASS_THICKNESS) for x, z in reversed(profile)]
    rings = [[(ISLAND_X + x, y, z) for x, z in section] for y in GLASS_Y]
    ring_solid(g, 'rolled_salad_canopy_glass', 'glass', rings)
    for y in (GLASS_Y[0] + .067, 1.64, GLASS_Y[1] - .055):
        for side in (-1, 1):
            x = ISLAND_X + side * .494
            g.tube('polished_glass_posts', 'steel_trim', (x, y, ISLAND_TOP), (x, y, GLASS_Z - .006), .020)
            circular_profile(g, 'polished_post_feet', 'steel_trim', x, y,
                             ((.034, ISLAND_TOP), (.034, ISLAND_TOP + .012)))
    for side in (-1, 1):
        x = ISLAND_X + side * .633
        g.tube('canopy_rolled_edge_trims', 'steel_trim', (x, GLASS_Y[0], profile[0][1] - .004),
               (x, GLASS_Y[1], profile[0][1] - .004), .007)


def salad_island(g, rng):
    x, y, width, length = ISLAND_X, ISLAND_Y, ISLAND_WIDTH, ISLAND_LENGTH
    eased_plate(g, 'rounded_salad_plinth', 'steel', x, y, width - .087, length - .087, .725, .31, .017, .151)
    eased_plate(g, 'rounded_salad_body', 'laminate', x, y, width, length, .800, .36, .164, .736)
    eased_plate(g, 'rounded_dark_countertop', 'solid_surface', x, y, width + .056, length + .048,
                .832, .39, .895, .044, .008)
    for side in (-1, 1):
        for offset in (.85, .935, 1.023):
            rail_x = x + side * offset
            g.tube('stainless_tray_runner_rails', 'steel_trim', (rail_x, .16, .825), (rail_x, 3.05, .825), .011)
        for support_y in (.18, 1.47, 2.98):
            g.tube('stainless_tray_runner_brackets', 'steel', (x + side * .79, support_y, .77),
                   (x + side * 1.023, support_y, .822), .010)
    rolled_salad_glass(g)
    pans = (('lettuce', 'tomato'), ('cucumber', 'carrot'), ('lemon', 'lettuce'),
            ('basil', 'tomato'), ('carrot', 'cucumber'), ('porcelain', 'lettuce'))
    for index, food in enumerate(pans):
        tray_y = .37 + index * .46
        for column, product in enumerate(food):
            tray_x = x + (column - .5) * .465
            wells = ((.402, .369, .914), (.446, .431, .950), (.415, .399, .950), (.355, .320, .923))
            rings = [[(px, py, z) for px, py in rounded_outline(tray_x, tray_y, w, l, .024, .024, 3)]
                     for w, l, z in wells]
            ring_solid(g, 'stainless_salad_pans', 'porcelain' if column == 0 and index < 2 else 'steel', rings)
            for _ in range(12):
                dx, dy = rng.uniform(-.139, .139), rng.uniform(-.125, .125)
                size = rng.uniform(.027, .053)
                z = .938 + rng.uniform(.003, .018)
                g.box('illustrative_salad_contents', product, (tray_x + dx, tray_y + dy, z),
                      (size, size * rng.uniform(.55, 1.4), .019), rng.uniform(0, math.tau))
            g.tube('salad_tongs', 'rubber', (tray_x - .10, tray_y + .095, .956),
                   (tray_x + .068, tray_y + .157, .994), .008)
    for px, py in ((.76, .02), (1.14, -.10), (1.39, -.022)):
        circular_profile(g, 'stainless_utensil_cups', 'steel_trim', px, py,
                         ((.070, .940), (.092, 1.029), (.083, 1.029), (.065, .946)))
    for px, py in ((1.50, .15), (1.50, .24), (.78, 3.29), (.78, 3.39)):
        circular_profile(g, 'dressing_bottles', 'amber', px, py,
                         ((.024, .940), (.025, 1.073), (.012, 1.105), (.012, 1.131)), 12)
        circular_profile(g, 'bottle_caps', 'rubber', px, py, ((.015, 1.129), (.015, 1.143)), 12)
    for px, py, z in ((.82, .46, GLASS_Z), (1.28, 1.24, GLASS_Z),
                       (.94, 2.18, GLASS_Z), (1.34, 2.81, GLASS_Z), (1.21, 3.39, ISLAND_TOP)):
        circular_profile(g, 'herb_planters', 'steel', px, py,
                         ((.072, z), (.091, z + .10), (.084, z + .10), (.072, z + .079)))
        circular_profile(g, 'planter_soil', 'rubber', px, py, ((.072, z + .081), (.081, z + .089)))
        for leaf in range(28):
            a = rng.random() * math.tau
            root = Vector((px + .05 * math.cos(a), py + .05 * math.sin(a), z + .086))
            tip = root + Vector((rng.uniform(.018, .073) * math.cos(a),
                                 rng.uniform(.018, .073) * math.sin(a), rng.uniform(.074, .191)))
            side = Vector((-math.sin(a), math.cos(a), 0)) * rng.uniform(.0035, .0075)
            mid = root.lerp(tip, .48)
            g.add('herb_leaves', ('basil', 'chive', 'lettuce')[leaf % 3],
                  (root, mid + side, tip, mid - side, mid + Vector((0, 0, .005))),
                  ((0, 1, 2, 3), (1, 0, 4), (2, 1, 4), (3, 2, 4), (0, 3, 4)))


def service_counters(g):
    for x, y, width, length, front, colour in ((-3.56, 4.61, 3.22, 1.04, .34, 'laminate_warm'),
                                                (-.58, 4.90, 2.70, 1.08, .33, 'laminate'),
                                                (1.28, 5.10, 1.12, 1.10, .30, 'laminate'),
                                                (4.58, 2.05, 1.22, 5.27, .41, 'laminate'),
                                                (4.26, 7.88, 1.97, .85, .16, 'laminate_warm')):
        eased_plate(g, 'perimeter_counter_plinths', 'steel', x, y, width - .076, length - .076,
                    front - .043, .10, .014, .14)
        eased_plate(g, 'perimeter_counter_bodies', colour, x, y, width, length, front, .14, .151, .747)
        eased_plate(g, 'perimeter_counter_worktops', 'solid_surface', x, y, width + .049, length + .049,
                    front + .017, .16, .892, .047, .007)
    for x0, x1, y in ((-4.91, -2.10, 4.42), (-1.65, .53, 4.72), (.83, 1.71, 4.96)):
        g.box('service_case_glass', 'glass', ((x0 + x1) / 2, y, 1.24), (x1 - x0, .009, .32))
        g.box('service_case_top', 'glass', ((x0 + x1) / 2, y + .14, 1.408), (x1 - x0, .29, .009))
        for x in (x0, x1):
            g.tube('service_case_posts', 'steel_trim', (x, y - .004, .94), (x, y - .004, 1.417), .016)
        n = int((x1 - x0) / .37)
        for i in range(n):
            x = x0 + (i + .5) * (x1 - x0) / n
            g.box('hot_service_pan_rims', 'steel', (x, y + .12, .953), (.32, .38, .026))
            g.box('illustrative_hot_tray_contents', ('lemon', 'basil', 'carrot')[i % 3],
                  (x, y + .12, .969), (.269, .31, .012))
    for x in (-3.54, -.56):
        g.box('stainless_back_bar', 'steel', (x, 5.74, .651), (2.55, .41, 1.302))
        g.box('illuminated_prep_splashback', 'steel', (x, 5.907, 1.73), (2.51, .023, .81))
        g.box('extract_hood', 'steel', (x, 5.67, 2.41), (2.58, .54, .282))
        g.box('extract_hood_soffit', 'gate_post', (x, 5.67, 2.262), (2.47, .42, .016))
    for y in (.63, 2.48):
        for x in (4.33, 4.71):
            g.tube('right_counter_tier_posts', 'steel_trim', (x, y, .94), (x, y, 1.56), .014)
    for z in (1.23, 1.54):
        g.box('right_counter_display_tiers', 'solid_surface', (4.52, 1.555, z), (.43, 1.88, .026))
    for i in range(8):
        y = .76 + i * .185
        circular_profile(g, 'right_counter_green_bottles', 'bottle_green', 4.45, y,
                         ((.026, 1.243), (.027, 1.374), (.014, 1.401), (.014, 1.422)), 10)
        circular_profile(g, 'bottle_caps', 'rubber', 4.45, y,
                         ((.015, 1.420), (.015, 1.432)), 10)
    for y in (-.14, .22, 1.64, 1.95, 3.02):
        g.box('right_run_dark_stock_trays', 'solid_surface', (4.47, y, .964), (.40, .26, .05))
        for i in range(4):
            x = 4.35 + i * .082
            circular_profile(g, 'right_run_cups', 'porcelain', x, y,
                             ((.025, .989), (.034, 1.091), (.029, 1.091), (.024, 1.005)), 10)
    for x in (3.85, 4.73):
        g.box('till_mounts', 'gate_post', (x, 7.86, 1.042), (.083, .11, .206))
        g.box('till_screen_housings', 'rubber', (x, 7.84, 1.199), (.32, .063, .238))
        g.box('till_screen_faces', 'screen', (x, 7.805, 1.199), (.285, .008, .205))


def hanging_signs(g, scene):
    signs = (
        ('salad', 'SALAD, FRUIT\n& VEGETABLES', 'orange_sign', (.98, 1.49, 2.14), 1.26, .38, -math.pi / 2),
        ('world_food', 'WORLD FOOD', 'burgundy_sign', (-3.81, 4.663, 2.21), 1.37, .26, 0),
        ('british', 'BRITISH', 'sage_sign', (-.78, 4.94, 2.21), 1.25, .23, 0),
        ('tills', 'TILLS', 'blue_sign', (4.23, 7.90, 2.23), 1.19, .22, 0),
    )
    labels = []
    for name, text, finish, centre, width, height, angle in signs:
        g.box('hanging_service_signs', finish, centre, (width, .026, height), angle)
        for offset in (-.43 * width, .43 * width):
            x = centre[0] + offset * math.cos(angle)
            y = centre[1] + offset * math.sin(angle)
            g.tube('sign_hangers', 'steel', (x, y, centre[2] + height / 2), (x, y, CEILING), .003)
        name = PREFIX + name + '_sign_letters'
        font = bpy.data.curves.new(name, 'FONT')
        font.body, font.align_x, font.align_y = text, 'CENTER', 'CENTER'
        font.size, font.space_line, font.resolution_u = .152, .93, 3
        font.materials.append(g.materials['paper'])
        temp = bpy.data.objects.new(name, font)
        scene.collection.objects.link(temp)
        bpy.context.view_layer.update()
        mesh = bpy.data.meshes.new_from_object(temp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(temp, do_unlink=True)
        bpy.data.curves.remove(font)
        letters_w = max(v.co.x for v in mesh.vertices) - min(v.co.x for v in mesh.vertices)
        letters_h = max(v.co.y for v in mesh.vertices) - min(v.co.y for v in mesh.vertices)
        scale = min(width * .89 / letters_w, height * .77 / letters_h, 1.28)
        face = Vector(centre) + Vector((math.sin(angle), -math.cos(angle), 0)) * .0138
        mesh.transform(Matrix.Translation(face) @ Matrix.Rotation(angle, 4, 'Z') @
                       Matrix.Rotation(math.pi / 2, 4, 'X') @ Matrix.Scale(scale, 4))
        obj = bpy.data.objects.new(name, mesh)
        g.collection.objects.link(obj)
        labels.append(obj)
        if finish == 'orange_sign':
            reverse = mesh.copy()
            reverse.transform(Matrix.Translation(centre) @ Matrix.Rotation(math.pi, 4, 'Z') @
                              Matrix.Translation(-Vector(centre)))
            obj = bpy.data.objects.new(name + '_reverse', reverse)
            g.collection.objects.link(obj)
            labels.append(obj)
    return labels


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene = active_scene()
    collection = bpy.data.collections[COLLECTION]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    members = set(scene.objects)
    assert members == set(collection.objects)
    campus = bpy.data.scenes.get('00_CAMPUS_COMPLETE')
    if campus is not None:
        assert members.isdisjoint(campus.objects)
    else:
        assert members == set(bpy.data.objects)
        assert not bpy.data.images and not bpy.data.libraries
    assert scene.unit_settings.system == 'METRIC' and scene.unit_settings.scale_length == 1

    widths = {}
    path_probes = 0
    for name, left in GATES:
        centre = left + GATE_WIDTH / 2
        edges = []
        for direction, part in ((-1, 'hinge_post'), (1, 'receiver')):
            hit, point, _, _, obj, _ = scene.ray_cast(depsgraph, (centre, GATE_Y, .734), (direction, 0, 0),
                                                        distance=.47)
            assert hit and obj.name == PREFIX + f'{name}_gate_{part}', (name, part, point, obj)
            edges.append(point.x)
        width = round(edges[1] - edges[0], 5)
        assert width == GATE_WIDTH, (name, width)
        widths[name] = width
        for x in (left + .03, centre, left + GATE_WIDTH - .03):
            for z in (.038, .74, 1.48, 2.02):
                hit, point, *_ = scene.ray_cast(depsgraph, (x, GATE_Y - .35, z), (0, 1, 0), distance=1.32)
                assert not hit, (name, x, z, point)
                path_probes += 1

    aisle_probes = ((-.85, -.47), (-.55, .68), (-.61, 1.88), (-.57, 3.28),
                    (2.61, -.64), (2.75, .63), (2.82, 2.04), (2.83, 3.72), (2.83, 5.59))
    for x, y in aisle_probes:
        hit, point, *_ = scene.ray_cast(depsgraph, (x, y, .35), (0, 0, -1), distance=.38)
        assert hit and abs(point.z) < .004, (x, y, point)
        hit, point, *_ = scene.ray_cast(depsgraph, (x, y, .025), (0, 0, 1), distance=2.11)
        assert not hit, (x, y, point)

    canopy = collection.objects[PREFIX + 'rolled_salad_canopy_glass']
    roll = []
    for dx in (-.619, -.53, 0, .53, .619):
        origin = Vector((ISLAND_X + dx, .83, 1.66))
        hit, top, *_ = canopy.ray_cast(origin, (0, 0, -1), distance=.30)
        assert hit, dx
        hit, bottom, *_ = canopy.ray_cast(top - Vector((0, 0, .0002)), (0, 0, -1), distance=.035)
        assert hit and abs(top.z - bottom.z - GLASS_THICKNESS) < .00002, (dx, top, bottom)
        roll.append(round(top.z, 4))
    assert roll[0] < roll[1] < roll[2] > roll[3] > roll[4], roll
    assert abs(roll[0] - roll[4]) < .0002
    glass = canopy.data.materials[0]
    transmission = round(glass.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value, 2)
    assert transmission >= .94 and glass['webClosedGlazing'] and 0 < glass['webOpacity'] < .30
    island = collection.objects[PREFIX + 'rounded_salad_body']
    extents = [island.dimensions[i] for i in (0, 1)]
    assert math.isclose(extents[0], ISLAND_WIDTH, abs_tol=.0001)
    assert math.isclose(extents[1], ISLAND_LENGTH, abs_tol=.0001)
    materials = {m for obj in collection.objects for m in obj.data.materials}
    assert all(m.name.startswith(PREFIX) for m in materials)
    assert not any(node.type == 'TEX_IMAGE' for m in materials for node in m.node_tree.nodes)
    for obj in collection.objects:
        assert obj.type == 'MESH' and obj.name.startswith(PREFIX), obj.name
        obj.data.calc_loop_triangles()
    triangles = sum(len(obj.data.loop_triangles) for obj in collection.objects)
    assert triangles < 24000, triangles
    return {'surveyedGateOpeningsMetres': widths, 'openGatePathProbes': path_probes,
            'clearAisleFloorAndHeadroomProbes': len(aisle_probes), 'canopyGlazingDepthProbes': len(roll),
            'canopyHeightsAcrossRollMetres': roll, 'canopyGlassThicknessMetres': GLASS_THICKNESS,
            'canopyTransmission': transmission, 'estimatedIslandPlanMetres': [round(v, 3) for v in extents],
            'estimatedCeilingUndersideMetres': CEILING, 'objects': len(collection.objects),
            'triangles': triangles, 'newImageTextures': 0}


def gallery_views():
    return [{'code': 'OLD', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': [eye[0], eye[2], -eye[1]], 'target': [target[0], target[2], -target[1]],
                      'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def source_records():
    evidence = read(SOURCE_RECORD)
    assert evidence['roomCode'] == ROOM and evidence['survey']['used']['serveryGatesClearWidthMetres'] == GATE_WIDTH
    sources = []
    for photo in evidence['photographs']:
        source = EVIDENCE / photo['file']
        assert sha(source) == photo['sha256'], source
        sources.append({'path': str(source.relative_to(ROOT)), **photo})
    sources.append({'path': str(SOURCE_RECORD.relative_to(ROOT)), 'sha256': sha(SOURCE_RECORD),
                    'url': evidence['survey']['url'], 'role': 'Source register and surveyed threshold dimensions.'})
    return evidence, sources


def build():
    assert sha(BASE) == BASE_SHA
    evidence, sources = source_records()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    scene.unit_settings.system = 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM
    geometry = RoomGeometry(collection, PREFIX)
    configure_materials(geometry)
    floor_fragment(geometry)
    ceiling_and_visible_backdrop(geometry)
    servery_gates(geometry)
    salad_island(geometry, random.Random(327))
    service_counters(geometry)
    labels = hanging_signs(geometry, scene)
    objects = geometry.finish() + labels
    smooth = ('rounded_', 'rolled_salad_', 'perimeter_counter_', 'polished_', 'herb_planters', 'dressing_')
    for obj in objects:
        if obj.name.removeprefix(PREFIX).startswith(smooth):
            for face in obj.data.polygons:
                face.use_smooth = True
            obj.data.set_sharp_from_angle(angle=math.radians(36))
    views = gallery_views()
    space = {'code': 'OLD', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 327, 'building': 'OLD', 'roomCode': ROOM, 'level': '4', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {m.name: material_fingerprint(m) for obj in objects for m in obj.data.materials},
        'sourceHashes': {s['path']: s['sha256'] for s in sources}, 'sources': sources,
        'additionalSources': [evidence['visitContext']], 'survey': evidence['survey'],
        'registration': {'datum': 'Local finished servery floor, positive Y from gates towards tills',
                         'scale': 'Two photographed 0.85m openings, remaining dimensions estimated from photographs',
                         'coverage': 'Gate threshold, immediate servery and visible till-side return',
                         'campusPlacement': 'Detached fourth-floor fragment with no surveyed campus transform'},
        'limitations': [evidence['limits'],
                        'Gate arms are shown open for checking the surveyed width. Articulation, inventory, lighting and sign mounting are approximate.',
                        'The lift lobby, both restaurant entrance groups, dining room and terrace are outside the study.'],
        'space': space, 'fit': fit, 'gallerySuggestions': views,
    })
    print('OLD_FFR327_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.81, .87, .94, 1)
    background.inputs['Strength'].default_value = .14
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.78
    lights = (
        ((.30, -3.36, 2.48), (.86, -.45, .88), 93, 1.90, (.90, .96, 1.0)),
        ((-2.10, -.53, 2.49), (-.52, 1.43, .62), 130, 1.71, (.96, .98, 1.0)),
        ((1.46, .60, 2.54), (1.06, 1.42, .94), 147, 1.15, (1.0, .94, .83)),
        ((.91, 2.84, 2.53), (1.15, 1.95, .98), 165, 1.37, (.98, .95, .87)),
        ((-3.68, 4.83, 2.45), (-3.21, 4.32, 1.04), 185, 1.62, (1.0, .87, .67)),
        ((-.79, 4.95, 2.50), (-.21, 4.59, .92), 184, 1.63, (1.0, .89, .72)),
        ((3.34, 1.51, 2.50), (3.66, 2.10, .73), 98, 1.39, (.90, .95, 1.0)),
        ((3.38, 4.50, 2.48), (3.72, 3.96, .74), 125, 1.39, (.90, .96, 1.0)),
        ((3.95, 7.37, 2.48), (4.18, 7.99, 1.12), 165, 1.4, (.80, .90, 1.0)),
    )
    for index, (position, target, watts, size, colour) in enumerate(lights):
        name = PREFIX + f'review_light_{index + 1}'
        light = bpy.data.lights.new(name, 'AREA')
        light.energy, light.size, light.color = watts, size, colour
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 18, True
    scene.cycles.max_bounces = 8
    scene.render.threads_mode, scene.render.threads = 'FIXED', 3
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1080, 680, 100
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
    assert sha(BASE) == BASE_SHA == audit['baselineSha256']
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == hash_value for path, hash_value in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = active_scene()
    assert list(bpy.data.scenes.keys()) == [SCENE]
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {m.name: material_fingerprint(m) for obj in scene.objects for m in obj.data.materials} == audit['newMaterialGraphs']
    fit = verify_fit()
    assert fit == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': fit, 'views': render_views(scene), 'gallerySuggestions': gallery_views(),
    })
    print('OLD_FFR327_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

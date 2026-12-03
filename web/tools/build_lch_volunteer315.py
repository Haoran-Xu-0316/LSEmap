"""Reconstruct the public Lincoln Chambers Volunteer Centre from the LSE launch photographs."""

import math
from pathlib import Path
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
BASE = ROOT / 'result/blender/v314-verified/LSE_campus_detailed_v314.blend'
BASE_SHA = 'd59ac33ac86e345603f038c6ccd26290d3c06a9795e2a4c2b73cc1453638c01a'
OUT = ROOT / 'result/blender/lch-volunteer315'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/lch-volunteer315/sources.json'
FRONTAGE = ROOT / 'result/blender/lch_exterior148/audit.json'
COLLECTION, SCENE, PREFIX = 'LCH_VOLUNTEER315_study', 'ROOM315_LCH_VOLUNTEER', 'LCH315_VC_'
SPACE_ID, ROOM_CODE = 'lch-volunteer-centre', 'LCH.G Volunteer Centre'
LABEL = 'Volunteer Centre首层'
SCOPE = '依据LSE 2025年开幕实拍复原首层志愿服务台、临街玻璃、青绿檐线和木地板休息区。2026年校方确认使用位置，空间尺寸及家具位置为照片估算。'

WIDTH, DEPTH, HEIGHT = 5.38, 7.38, 3.50
STREET_BAYS = ((.27, 2.576), (2.706, 5.146))
COURT_BAYS = ((.34, 1.67), (1.92, 3.38), (3.65, 5.12))
DOOR_START, DOOR_END, DOOR_SPRING = .47, 1.52, 2.12
STOOL_XS = (1.10, 2.07, 3.49)
LOUNGE_CHAIRS = ((.79, 6.21, .10), (2.03, 6.54, -.33), (.71, 4.74, math.pi * .48))
VIEWS = (
    ('lch-volunteer-reception-interior', '拱形门、志愿服务台和沿街座位',
     (1.15, 3.72, 1.61), (4.55, 1.47, 1.55), 56),
    ('lch-volunteer-lounge-interior', '内院高窗、木框软椅与活动桌',
     (3.45, 3.23, 1.61), (2.30, 6.29, 1.47), 59),
)
FINISHES = {
    'plaster': ((.75, .733, .687), .77),
    'ceiling': ((.82, .804, .763), .86),
    'trim': ((.84, .834, .788), .48),
    'coving': ((.100, .250, .236), .60),
    'sage': ((.332, .473, .350), .78),
    'stone': ((.365, .355, .327), .88),
    'granite': ((.213, .124, .092), .60),
    'glass': ((.874, .925, .946), .065),
    'brushed_metal': ((.482, .384, .192), .36),
    'dark_metal': ((.027, .032, .035), .49),
    'slate': ((.127, .144, .151), .56),
    'oak': ((.504, .315, .147), .51),
    'light_oak': ((.594, .412, .229), .48),
    'floor_joint': ((.252, .158, .082), .74),
    'pine_0': ((.553, .373, .210), .56),
    'pine_1': ((.594, .408, .230), .56),
    'pine_2': ((.638, .459, .278), .53),
    'sill_letter': ((.533, .108, .035), .58),
    'upholstery': ((.109, .139, .153), .82),
    'ochre': ((.654, .311, .080), .76),
    'cork': ((.456, .289, .129), .89),
    'leaf': ((.095, .232, .102), .81),
    'leaf_light': ((.166, .315, .089), .81),
    'lamp': ((.89, .855, .76), .46),
    'brick': ((.431, .447, .445), .84),
    'brick_alt': ((.473, .48, .47), .84),
    'mortar': ((.396, .409, .407), .9),
}


def registration():
    """Register the photographed 4.88 m storefront bay to the v314 LCH frontage."""
    source = read(FRONTAGE)['registration']
    origin, axis, outward = (Vector(source[key]) for key in ('origin', 'axis', 'normal'))
    left, right = source['leftBandX']
    assert abs((right - left) - 4.88) < .005
    up = Vector((0, 0, 1))
    frame = Matrix((-axis, -outward, up)).transposed().to_4x4()
    frame.translation = origin + axis * 12.14 + outward * .093 + up * .06
    return frame


def materials(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for name, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name == 'glass':
            shader.inputs['Transmission Weight'].default_value = .96
            material['webOpacity'], material['webClosedGlazing'] = .16, True
        if name in ('brushed_metal', 'dark_metal'):
            shader.inputs['Metallic'].default_value = .56 if name == 'brushed_metal' else .16
        if name == 'lamp':
            shader.inputs['Emission Color'].default_value = (*color, 1)
            shader.inputs['Emission Strength'].default_value = .62
            material['webEmission'] = True
        if name.startswith('pine_'):
            add_pine_grain(material, shader, color)
        geometry.materials[name] = material


def add_pine_grain(material, shader, color):
    nodes, links = material.node_tree.nodes, material.node_tree.links
    coordinates = nodes.new('ShaderNodeTexCoord')
    grain_axis = nodes.new('ShaderNodeVectorMath')
    grain_axis.operation = 'MULTIPLY'
    grain_axis.inputs[1].default_value = (1.6, .077, .8)
    grain = nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 41.
    grain.inputs['Detail'].default_value = 2.0
    tones = nodes.new('ShaderNodeValToRGB')
    for element, factor in zip(tones.color_ramp.elements, (.89, 1.07)):
        element.color = tuple(value * factor for value in color) + (1,)
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .18
    bump.inputs['Distance'].default_value = .004
    links.new(coordinates.outputs['Object'], grain_axis.inputs[0])
    links.new(grain_axis.outputs['Vector'], grain.inputs['Vector'])
    links.new(grain.outputs['Fac'], tones.inputs['Fac'])
    links.new(tones.outputs['Color'], shader.inputs['Base Color'])
    links.new(grain.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], shader.inputs['Normal'])


def ellipse(g, family, material, x, y, a, b, z, thickness, sides=24):
    outline = [(x + a * math.cos(i * math.tau / sides), y + b * math.sin(i * math.tau / sides))
               for i in range(sides)]
    g.prism(family, material, outline, z, thickness)


def box(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def flooring(g):
    box(g, 'wood_floor_foundation', 'floor_joint', 0, WIDTH, 0, DEPTH, -.16, -.003)
    for row in range(math.ceil(WIDTH / .146)):
        x0, x1 = row * .146, min(WIDTH, (row + 1) * .146)
        if x1 - x0 < .01:
            continue
        y0 = 0.
        y1 = .92 + (row % 5) * .192
        index = 0
        while y0 < DEPTH - .008:
            stop = min(y1, DEPTH)
            key = ('pine_floorboards', f'pine_{(row + index * 2) % 3}')
            points, faces = g.batches.setdefault(key, ([], []))
            offset = len(points)
            points.extend(((x0 + .0014, y0 + .0012, 0.), (x1 - .0014, y0 + .0012, 0.),
                           (x1 - .0014, stop - .0012, 0.), (x0 + .0014, stop - .0012, 0.)))
            faces.append(tuple(range(offset, offset + 4)))
            y0, y1, index = stop, stop + 1.92, index + 1
    box(g, 'stone_threshold', 'stone', WIDTH, WIDTH + .25, DOOR_START, DOOR_END, -.14, 0.)
    box(g, 'porch_floor', 'stone', WIDTH + .25, WIDTH + .98, .07, 2.1, -.18, -.006)


def radiator(g, a, b, y, direction):
    cy = y - direction * .105
    box(g, 'white_radiator_core', 'trim', a, b, cy - .04, cy + .04, .177, .653)
    for i in range(int((b - a) / .041)):
        pos = a + (i + .5) * .041
        g.tube('white_radiator_fluting', 'trim', (pos, cy - direction * .040, .202),
               (pos, cy - direction * .040, .629), .009)
    for x in (a + .073, b - .073):
        g.tube('radiator_pipes', 'trim', (x, cy, .03), (x, cy, .18), .012)


def window_wall(g, y, bays, sill, head, court=False):
    side = 1 if court else -1
    thickness = .16
    y0, y1 = sorted((y, y + side * thickness))
    wall = 'court_wall' if court else 'street_wall'
    box(g, wall + '_plinth', 'plaster', 0, WIDTH, y0, y1, 0, sill)
    box(g, wall + '_head', 'plaster', 0, WIDTH, y0, y1, head, HEIGHT)
    left = 0.
    for a, b in bays:
        box(g, wall + '_pier', 'plaster', left, a, y0, y1, sill, head)
        box(g, wall + '_sill', 'trim', a - .039, b + .039, y - .178, y + .168, sill - .022, sill + .028)
        for x in (a + .028, (a + b) / 2, b - .028):
            box(g, wall + '_sash', 'trim', x - .025, x + .025, y - .045, y + .053, sill, head)
        middle = 2.30 if court else 2.45
        for z in (sill + .031, middle, head - .023):
            box(g, wall + '_rail', 'trim', a, b, y - .052, y + .075, z - .025, z + .023)
        for start, end in ((a + .057, (a + b) / 2 - .027), ((a + b) / 2 + .026, b - .056)):
            box(g, wall + '_glass', 'glass', start, end, y - .011, y + .010, sill + .062, middle - .028)
            pane_count = 1 if court else 3
            for i in range(pane_count):
                t0 = start + (end - start) * i / pane_count
                t1 = start + (end - start) * (i + 1) / pane_count
                box(g, wall + '_glass', 'glass', t0 + .014, t1 - .014, y - .011, y + .010,
                    middle + .024, head - .050)
                if i:
                    box(g, wall + '_vent_bar', 'trim', t0 - .014, t0 + .014, y - .052, y + .061,
                        middle, head)
        left = b
        radiator(g, a + .12, b - .11, y, side)
    box(g, wall + '_pier', 'plaster', left, WIDTH, y0, y1, sill, head)


def arch_points(centre, z, radius, count=18):
    return [(centre + radius * math.cos(i * math.pi / count), z + radius * math.sin(i * math.pi / count))
            for i in range(count + 1)]


def east_prism(g, family, material, yz, inner, outer):
    """Extrude a CCW y-z outline along the wall normal."""
    points = [(x, y, z) for x in (inner, outer) for y, z in yz]
    n = len(yz)
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces.extend((i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n))
    g.add(family, material, points, faces)


def entry(g):
    centre = (DOOR_START + DOOR_END) * .5
    r = (DOOR_END - DOOR_START) * .5
    opening = arch_points(centre, DOOR_SPRING, r)
    for (a, z0), (b, z1) in zip(opening[1:], opening):
        east_prism(g, 'east_arch_spandrel', 'plaster',
                   [(a, z0), (b, z1), (b, HEIGHT), (a, HEIGHT)], WIDTH, WIDTH + .19)
    outer = arch_points(centre, DOOR_SPRING, r + .060)
    for index in range(len(opening) - 1):
        inner_right, inner_left = opening[index:index+2]
        outer_right, outer_left = outer[index:index+2]
        east_prism(g, 'arched_inner_moulding', 'trim',
                   [inner_right, outer_right, outer_left, inner_left], WIDTH - .033, WIDTH + .038)
    glass = arch_points(centre, DOOR_SPRING + .014, r - .043)
    east_prism(g, 'arched_fanlight_glass', 'glass', glass, WIDTH + .048, WIDTH + .071)
    box(g, 'arch_spring_rail', 'trim', WIDTH - .038, WIDTH + .09, DOOR_START, DOOR_END,
        DOOR_SPRING - .030, DOOR_SPRING + .034)
    for a, b in ((0, DOOR_START), (DOOR_END, DEPTH)):
        box(g, 'east_solid_wall', 'plaster', WIDTH, WIDTH + .19, a, b, 0, HEIGHT)
    for y in (DOOR_START + .024, DOOR_END - .024):
        box(g, 'door_jamb', 'trim', WIDTH - .026, WIDTH + .125, y - .024, y + .024, 0., DOOR_SPRING)
    for y in (.06, 1.91):
        box(g, 'outside_granite_pilaster', 'stone', WIDTH + .15, WIDTH + .37, y - .12, y + .14, .78, 3.05)
        box(g, 'outside_granite_base', 'granite', WIDTH + .13, WIDTH + .40, y - .13, y + .151, -.006, .78)
    # Park the inner door against the end jamb so the modeled entrance is open.
    for x in (WIDTH - .086, WIDTH - .986):
        box(g, 'open_inner_leaf_stile', 'trim', x - .023, x + .023, 1.483, 1.529, .023, 2.064)
    for z in (.073, .84, 1.995):
        box(g, 'open_inner_leaf_rail', 'trim', WIDTH - 1.009, WIDTH - .063, 1.483, 1.529, z-.043, z+.043)
    box(g, 'open_inner_leaf_lower_panel', 'trim', WIDTH - .96, WIDTH - .113, 1.491, 1.515, .10, .80)
    box(g, 'open_inner_leaf_glass', 'glass', WIDTH - .96, WIDTH - .113, 1.491, 1.515, .885, 1.95)
    g.tube('inner_door_handle', 'brushed_metal', (WIDTH - .91, 1.463, 1.03), (WIDTH - .79, 1.463, 1.03), .012)


def shell(g):
    window_wall(g, 0., STREET_BAYS, .83, 3.16)
    window_wall(g, DEPTH, COURT_BAYS, .82, 3.09, court=True)
    entry(g)
    box(g, 'west_sage_wall', 'sage', -.16, 0, .72, 4.42, 0, HEIGHT)
    for a, b in ((0., .72), (4.42, DEPTH)):
        box(g, 'west_plaster_wall', 'plaster', -.16, 0, a, b, 0, HEIGHT)
    box(g, 'white_ceiling', 'ceiling', -.15, WIDTH + .16, -.18, DEPTH + .16, HEIGHT, HEIGHT + .12)
    for y in (.070, DEPTH - .070):
        box(g, 'teal_cornice', 'coving', 0, WIDTH, y - .073, y + .073, 3.25, HEIGHT)
        box(g, 'stepped_cornice_edge', 'coving', 0, WIDTH, y - .089, y + .089, 3.423, 3.48)
    for x in (.070, WIDTH - .070):
        box(g, 'teal_cornice', 'coving', x - .073, x + .073, 0., DEPTH, 3.25, HEIGHT)
        box(g, 'stepped_cornice_edge', 'coving', x - .089, x + .089, 0., DEPTH, 3.423, 3.48)
    for x in (1.79, 3.56):
        box(g, 'court_window_pilaster', 'plaster', x - .115, x + .115, DEPTH - .151, DEPTH,
            .010, 3.25)
        box(g, 'teal_capital', 'coving', x - .138, x + .138, DEPTH - .175, DEPTH, 3.12, 3.27)
    for x in (.012, WIDTH - .012):
        path = ((0., DOOR_START), (DOOR_END, DEPTH)) if x > WIDTH/2 else ((0., DEPTH),)
        for a, b in path:
            box(g, 'painted_skirting', 'trim', x - .014, x + .014, a, b, .008, .139)


def court_background(g):
    # A short wall excerpt supplies the pale masonry visible through the rear glass.
    y = DEPTH + 1.14
    slots = ((.76, 1.66), (3.37, 4.61))
    for row in range(36):
        z0, z1 = row * .102, (row + 1) * .102
        if .82 < z0 < 3.00:
            spans = [(0., slots[0][0]), (slots[0][1], slots[1][0]), (slots[1][1], WIDTH)]
        else:
            spans = [(0., WIDTH)]
        for a, b in spans:
            x0 = a
            x1 = a + (.110 if row % 2 else .225)
            while b - x0 > .009:
                stop = min(b, x1)
                material = 'brick_alt' if (row + round(x0 * 11.)) % 3 == 0 else 'brick'
                points, faces = g.batches.setdefault(('court_brick_faces', material), ([], []))
                start = len(points)
                points.extend(((x0, y, z0 + .003), (stop - .005, y, z0 + .003),
                               (stop - .005, y, z1 - .003), (x0, y, z1 - .003)))
                faces.append(tuple(range(start, start + 4)))
                x0, x1 = stop, stop + .225
    for a, b in slots:
        box(g, 'court_window_shadow', 'slate', a, b, y + .091, y + .117, .81, 3.05)
        for x in (a + .026, (a + b) * .5, b - .026):
            box(g, 'court_opposite_frames', 'trim', x - .022, x + .022, y - .012, y + .004, .81, 3.04)
        for z in (.839, 2.12, 3.017):
            box(g, 'court_opposite_frames', 'trim', a, b, y - .012, y + .004, z - .024, z + .021)
    box(g, 'court_background_mortar', 'mortar', 0, WIDTH, y + .130, y + .190, 0, 3.69)


def street_foreground(g):
    # Register the silhouette of the photographed street planter to the window view.
    box(g, 'street_paving_excerpt', 'stone', -.26, WIDTH + .96, -2.53, -.16, -.19, -.065)
    box(g, 'street_planter_body', 'slate', 3.58, 4.47, -2.13, -1.31, -.065, .588)
    box(g, 'street_planter_soil', 'floor_joint', 3.64, 4.41, -2.07, -1.37, .587, .623)
    for i in range(13):
        angle = i * 2.399963
        radius = .12 + .04 * (i % 5)
        x = 4.04 + radius * math.cos(angle)
        y = -1.72 + radius * math.sin(angle)
        z = .735 + .102 * (i % 5)
        material = 'leaf_light' if i % 3 == 0 else 'leaf'
        points = [(x + .24 * math.cos(k * math.tau / 10),
                   y + .215 * math.sin(k * math.tau / 10), z) for k in range(10)]
        points += [(x - .045, y + .027, z - .168), (x + .029, y - .034, z + .189)]
        faces = [(10, (k + 1) % 10, k) for k in range(10)]
        faces.extend((11, k, (k + 1) % 10) for k in range(10))
        g.add('street_shrub_canopy', material, points, faces)


def ceilings(g):
    for x in (1.28, 3.83):
        for dx in (-.063, .063):
            box(g, 'twin_light_housings', 'trim', x + dx - .031, x + dx + .031, .43, 6.91, 3.266, 3.311)
            box(g, 'twin_light_diffusers', 'lamp', x + dx - .023, x + dx + .023, .47, 6.87, 3.261, 3.267)
        for y in (.74, 3.49, 6.51):
            g.tube('ceiling_suspensions', 'dark_metal', (x, y, 3.305), (x, y, 3.48), .006)
        for y in (1.42, 4.15, 6.18):
            ellipse(g, 'ceiling_spot_housing', 'trim', x, y, .064, .064, 3.164, .109, 16)
            ellipse(g, 'ceiling_spot_lens', 'lamp', x, y, .053, .053, 3.162, .006, 16)
    g.tube('pendant_rope', 'dark_metal', (2.40, 5.66, 2.17), (2.40, 5.66, 3.48), .008)
    ellipse(g, 'pendant_outer_cap', 'brushed_metal', 2.40, 5.66, .099, .099, 2.140, .082)
    ellipse(g, 'pendant_smoked_shade', 'glass', 2.40, 5.66, .148, .148, 1.96, .183)
    ellipse(g, 'pendant_bulb', 'lamp', 2.40, 5.66, .032, .032, 2.00, .087, 16)


def service_desk(g):
    centre_x, centre_y = 4.18, 2.69
    edge = []
    for i in range(17):
        angle = math.pi / 2 + (i / 16) * math.pi
        edge.append((centre_x + .79 * math.cos(angle), centre_y + .70 * math.sin(angle)))
    desk = [(5.18, 1.99), (5.18, 3.39)] + edge
    g.prism('curved_reception_top', 'light_oak', desk, .730, .047)
    foundation = [(centre_x + (x - centre_x) * .94, centre_y + (y - centre_y) * .92) for x, y in desk]
    g.prism('curved_reception_front', 'oak', foundation, .105, .626)
    g.prism('reception_recessed_plinth', 'slate', [(centre_x + (x - centre_x) * .82, centre_y + (y - centre_y) * .84)
                                                  for x, y in desk], .006, .10)
    box(g, 'reception_monitor_foot', 'dark_metal', 4.51, 4.74, 2.63, 2.84, .775, .809)
    box(g, 'reception_monitor_stand', 'dark_metal', 4.59, 4.64, 2.70, 2.75, .801, .928)
    box(g, 'reception_monitor', 'slate', 4.574, 4.619, 2.48, 2.99, .922, 1.241)
    ellipse(g, 'reception_lamp_base', 'dark_metal', 4.83, 2.12, .064, .064, .777, .024, 12)
    g.tube('reception_lamp_stem', 'dark_metal', (4.83, 2.12, .79), (4.78, 2.13, 1.13), .010)
    ellipse(g, 'reception_lamp_shade', 'brushed_metal', 4.76, 2.14, .067, .067, 1.101, .049, 16)
    box(g, 'cork_notice_board_frame', 'light_oak', WIDTH - .072, WIDTH - .010,
        1.88, 3.38, 1.368, 2.427)
    box(g, 'cork_notice_board', 'cork', WIDTH - .077, WIDTH - .070, 1.914, 3.346, 1.404, 2.391)
    box(g, 'volunteer_display', 'dark_metal', .025, .09, 2.18, 3.39, 1.51, 2.23)
    box(g, 'street_perch_top', 'light_oak', .43, 4.48, .112, .565, .938, .986)
    for x in (.46, 2.68, 4.45):
        box(g, 'street_perch_end_supports', 'oak', x - .031, x + .031, .132, .524, 0., .94)
    for x in STOOL_XS:
        ellipse(g, 'perch_stool_wood_seats', 'light_oak', x, 1.064, .166, .146, .663, .039)
        for side in (-1, 1):
            a = (x + side * .136, .910, .017)
            b = (x + side * .112, .950, .666)
            c = (x + side * .112, 1.178, .666)
            d = (x + side * .136, 1.228, .017)
            for p, q in ((a, b), (b, c), (c, d)):
                g.tube('perch_stool_metal_supports', 'dark_metal', p, q, .013)
            for foot in (a, d):
                ellipse(g, 'perch_floor_glides', 'dark_metal', *foot[:2], .014, .014, .0, .021, 8)


def seat_transform(x, y, angle):
    c, s = math.cos(angle), math.sin(angle)
    return lambda u, v, z: (x + c * u - s * v, y + s * u + c * v, z)


def lounge_chair(g, x, y, angle):
    at = seat_transform(x, y, angle)
    for side in (-1, 1):
        u = side * .324
        g.tube('lounge_oak_front_legs', 'oak', at(u, -.318, .014), at(u, -.235, .656), .030)
        g.tube('lounge_oak_rear_legs', 'oak', at(u, .37, .014), at(u, .238, .570), .030)
        g.tube('lounge_oak_seat_rails', 'oak', at(u, -.269, .331), at(u, .278, .419), .031)
        g.box('lounge_oak_arms', 'light_oak', at(u, .025, .662), (.084, .535, .043), angle)
        for x0, y0, _ in (at(u, -.318, 0.), at(u, .37, 0.)):
            ellipse(g, 'lounge_floor_glides', 'oak', x0, y0, .028, .028, .0, .017, 8)
    g.box('lounge_charcoal_seats', 'upholstery', at(0, -.018, .414), (.595, .528, .127), angle)
    g.box('lounge_charcoal_backs', 'upholstery', at(0, .266, .661), (.600, .124, .501), angle)
    # A lofted cushion gives the ochre covers soft corners without a bevel modifier.
    profile = ((0.0, .083), (.17, .16), (.88, .143), (1., .060))
    loops = []
    for t, half_depth in profile:
        z = .452 + t * .405
        width = .222 - .032 * abs(t - .5)
        centre = .145 + t * .071
        loops.append([at(width * math.cos(i * math.tau / 12), centre + half_depth * .44 *
                         math.sin(i * math.tau / 12), z) for i in range(12)])
    vertices = [point for ring in loops for point in ring]
    faces = [tuple(reversed(range(12))), tuple(range(36, 48))]
    for ring in range(3):
        offset = ring * 12
        faces.extend((offset + i, offset + (i + 1) % 12, offset + (i + 1) % 12 + 12,
                      offset + i + 12) for i in range(12))
    g.add('ochre_lounge_cushions', 'ochre', vertices, faces)


def meeting_chair(g, x, y, angle):
    at = seat_transform(x, y, angle)
    g.box('meeting_chair_seat', 'upholstery', at(0, -.022, .445), (.43, .411, .069), angle)
    # Molded backs wrap towards the front at both ends as in the lounge photo.
    outline = [at(.224 * math.cos(i * math.tau / 20),
                  .186 + .046 * math.sin(i * math.tau / 20) -
                  .028 * math.cos(i * math.tau / 20) ** 2, .641)[:2] for i in range(20)]
    g.prism('meeting_chair_ochre_back', 'ochre', outline, .623, .172)
    for side in (-1, 1):
        u = side * .17
        points = [at(u, .186, .680), at(u, .193, .395), at(u, .225, .011), at(u, -.259, .011), at(u, -.186, .409)]
        for a, b in zip(points, points[1:]):
            g.tube('meeting_chair_sled', 'dark_metal', a, b, .011)


def furniture(g):
    for x, y, angle in LOUNGE_CHAIRS:
        lounge_chair(g, x, y, angle)
    ellipse(g, 'low_oak_table_top', 'light_oak', 1.51, 5.55, .493, .367, .409, .055)
    for dx, dy in ((-.289, -.111), (.280, -.121), (.028, .209)):
        g.box('low_oak_table_legs', 'oak', (1.51 + dx, 5.55 + dy, .206), (.095, .082, .412))
    box(g, 'volunteer_brochures', 'coving', 1.53, 1.78, 5.53, 5.71, .466, .487)
    ellipse(g, 'charcoal_round_table', 'slate', 3.90, 5.66, .608, .608, .727, .034, 28)
    for angle in (math.pi / 2, math.pi * 7 / 6, math.pi * 11 / 6):
        dx, dy = math.cos(angle), math.sin(angle)
        g.tube('round_table_oak_legs', 'oak', (3.90 + .441 * dx, 5.66 + .441 * dy, .015),
               (3.90 + .307 * dx, 5.66 + .307 * dy, .73), .044)
        ellipse(g, 'round_table_floor_glides', 'oak', 3.90 + .441 * dx, 5.66 + .441 * dy, .034, .034, .0, .024, 8)
    for angle in (.113, 1.65, 4.64):
        x, y = 3.90 + .862 * math.cos(angle), 5.66 + .862 * math.sin(angle)
        meeting_chair(g, x, y, angle - math.pi / 2)
    ellipse(g, 'small_plant_pot', 'plaster', 1.29, 5.46, .063, .063, .466, .100, 16)
    for i in range(6):
        angle = i * math.tau / 6
        g.tube('small_plant_leaves', 'leaf', (1.29, 5.46, .535),
               (1.29 + .069 * math.cos(angle), 5.46 + .069 * math.sin(angle), .639), .021)


def sign(collection, material):
    curve = bpy.data.curves.new(PREFIX + 'orange_LSE_letters', 'FONT')
    curve.body, curve.size, curve.extrude = 'LSE', .38, .021
    curve.resolution_u = 4
    curve.materials.append(material)
    source = bpy.data.objects.new(curve.name, curve)
    collection.objects.link(source)
    source.rotation_euler.x = math.pi / 2
    source.location = (2.02, DEPTH - .155, .851)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(source.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    mesh.name = curve.name
    letters = bpy.data.objects.new(mesh.name, mesh)
    collection.objects.link(letters)
    letters.matrix_world = source.matrix_world.copy()
    bpy.data.objects.remove(source, do_unlink=True)
    bpy.data.curves.remove(curve)
    return letters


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
    graph, frame = bpy.context.evaluated_depsgraph_get(), registration()

    def ray(start, end, expected=None):
        a, b = frame @ Vector(start), frame @ Vector(end)
        direction = b - a
        hit, _, _, _, obj, _ = scene.ray_cast(graph, a, direction.normalized(), distance=direction.length)
        if expected is None:
            assert not hit, (start, end, obj.name)
        else:
            assert hit and obj.name.startswith(PREFIX + expected), (start, end, expected, obj)

    for y in (.60, .81, 1.00, 1.20, 1.39):
        for z in (.10, .89, 1.76, 2.04):
            ray((WIDTH + .56, y, z), (WIDTH - .62, y, z))
        ray((WIDTH + .107, y, .21), (WIDTH + .107, y, -.033), 'stone_threshold')
    centre = (DOOR_START + DOOR_END) / 2
    ray((WIDTH + .36, centre, 2.40), (WIDTH - .09, centre, 2.40), 'arched_fanlight_glass')
    for bays, inward, y, family in ((STREET_BAYS, 1., 0., 'street_wall'),
                                     (COURT_BAYS, -1., DEPTH, 'court_wall')):
        for a, b in bays:
            for z in (1.64, 2.72):
                x = a + (b - a) * .255
                ray((x, y + inward * .26, z), (x, y - inward * .18, z), family + '_glass')
            middle = (a + b) / 2
            ray((middle, y + inward * .16, 1.68), (middle, y - inward * .17, 1.68), family + '_sash')
    for y in (2.18, 2.46, 2.72, 3.05):
        for z in (.18, .91, 1.63):
            ray((2.06, y, z), (3.29, y, z))
    ray((4.02, 2.81, .88), (4.02, 2.81, .710), 'curved_reception_top')
    ray((1.51, 5.65, .601), (1.51, 5.65, .386), 'low_oak_table_top')
    ray((3.85, 5.41, .93), (3.85, 5.41, .69), 'charcoal_round_table')
    for family, count in (('lounge_floor_glides', 4 * len(LOUNGE_CHAIRS)),
                          ('perch_floor_glides', 4 * len(STOOL_XS)), ('round_table_floor_glides', 3)):
        vertices = bpy.data.objects[PREFIX + family].data.vertices
        assert len(vertices) == count * 16
        assert sum(abs(vertex.co.z) < .00001 for vertex in vertices) == count * 8
    ray((4.03, -.98, .38), (4.03, -2.34, .38), 'street_planter_body')
    for _, _, eye, target, _ in VIEWS:
        ray(eye, Vector(eye).lerp(Vector(target), .07))
    triangles = sum(len(poly.vertices) - 2 for obj in objects for poly in obj.data.polygons)
    assert triangles < 16000, triangles
    return {'modeledThresholdM': DOOR_END - DOOR_START, 'clearDoorwayProbes': 20, 'thresholdFloorProbes': 5,
            'archedFanlightProbe': 1, 'streetAndCourtGlassProbes': 10, 'whiteMullionProbes': 5,
            'clearReceptionApproachProbes': 12, 'furnitureTopProbes': 3,
            'floorContactGlides': 4 * (len(LOUNGE_CHAIRS) + len(STOOL_XS)) + 3, 'outsidePlanterProbe': 1,
            'cameraNearProbes': len(VIEWS),
            'triangles': triangles, 'objects': len(objects), 'addedImages': 0}


def gallery():
    frame = registration()

    def web(p):
        x, y, z = frame @ Vector(p)
        return [x, z, -y]

    return [{'code': 'LCH', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    source = read(SOURCES)
    assert source['roomCode'] == ROOM_CODE and source['spaceId'] == SPACE_ID
    expected_photos = {item['path']: item['sha256'] for item in source['evidence']}
    assert all(sha(ROOT / path) == checksum for path, checksum in expected_photos.items())
    OUT.mkdir(parents=True, exist_ok=True)
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM_CODE
    bpy.context.window.scene = scene
    geometry = RoomGeometry(collection, PREFIX)
    materials(geometry)
    for category in (flooring, shell, court_background, street_foreground, ceilings, service_desk, furniture):
        category(geometry)
    lettering = sign(collection, geometry.materials['sill_letter'])
    objects = geometry.finish() + [lettering]
    frame = registration()
    for obj in objects:
        obj.matrix_world = frame @ obj.matrix_world
    bpy.context.view_layer.update()
    proof, views = fit(), gallery()
    space = {'code': 'LCH', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 315, 'building': 'LCH', 'roomCode': ROOM_CODE, 'level': 'G',
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'name': COLLECTION, 'scene': SCENE, 'kind': 'independent-room'},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {str(SOURCES.relative_to(ROOT)): sha(SOURCES),
                         str(FRONTAGE.relative_to(ROOT)): sha(FRONTAGE), **expected_photos},
        'sources': source['evidence'], 'additionalSources': source['additionalSources'],
        'limitations': source['limitations'], 'space': space, 'gallerySuggestions': views, 'fit': proof,
    })
    print('LCH315_VOLUNTEER_BUILT', proof, flush=True)


def render_review(scene):
    frame = registration()
    sky = bpy.data.worlds.new(PREFIX + 'review_daylight')
    sky.use_nodes = True
    background = sky.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.71, .81, .93, 1.)
    background.inputs['Strength'].default_value = .55
    scene.world = sky
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    for index, (eye, target, power, width, color) in enumerate((
        ((1.6, -.65, 2.37), (2.48, 3.05, 1.18), 780, 2.80, (.92, .967, 1.)),
        ((4.2, -.52, 2.72), (4.38, 1.81, 1.07), 550, 2.6, (.90, .957, 1.)),
        ((2.45, 8.22, 2.72), (2.20, 5.32, 1.16), 610, 2.8, (.91, .959, 1.)),
        ((1.2, 2.75, 3.29), (3.73, 2.76, .95), 410, 2.26, (1., .948, .874)),
        ((3.70, 5.04, 3.26), (2.49, 5.98, .72), 430, 2.54, (1., .959, .907)),
    )):
        light = bpy.data.lights.new(PREFIX + f'review_light_{index}', 'AREA')
        light.energy, light.size, light.color = power, width, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.visible_camera = obj.visible_glossy = obj.visible_transmission = False
        obj.location = frame @ Vector(eye)
        obj.rotation_euler = (frame @ Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y = 1120, 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    rendered = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = frame @ Vector(eye), math.radians(fov)
        camera.rotation_euler = (frame @ Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        rendered[str(path.relative_to(ROOT))] = sha(path)
    return rendered


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256']
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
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
    print('LCH315_VOLUNTEER_REOPENED', proof, flush=True)


if __name__ == '__main__':
    build()

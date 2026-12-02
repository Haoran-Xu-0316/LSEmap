"""Build the photographed fourth-floor Women's Library Reading Room."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


BASE = ROOT / 'result/blender/v312-verified/LSE_campus_detailed_v312.blend'
BASE_SHA = 'a89bb90b6c7431212a2f0a72e015f4f4fa3d7d5c77fedf91c55f7e80cd5ead13'
OUT = ROOT / 'result/blender/lrb-womens-room313'
COMPONENT = OUT / 'component.blend'
SOURCE = ROOT / 'data/collections/lrb-womens-room313/sources.json'
COLLECTION = 'LRB_WOMENS_READING_ROOM313_study'
SCENE = 'ROOM313_LRB_WOMENS_READING_ROOM'
PREFIX = 'LRB313_'
SPACE_ID = 'lrb-womens-reading-room'
ROOM_CODE = "LRB.4 Women's Library Reading Room"
LABEL = 'Women’s Library Reading Room · 4层'
SCOPE = ('按校方四层导览图、阅览室刊照及桌椅供货商实拍复原Carey Street侧阅览室。'
         '可查看拱窗、实木桌、金字门楣及一段走廊。家具数量与摆位、细部尺寸和门外衔接为估算。')

CEILING = 3.70
RIGHT = (18.05, 0.)
FRONT_RIGHT = (18.18, 9.20)
FRONT_BEND = (9.65, 9.44)
FRONT_LEFT = (4.34, 12.66)
LEFT_RETURN = (.18, 11.35)
ROOM = ((0., 0.), RIGHT, FRONT_RIGHT, FRONT_BEND, FRONT_LEFT, LEFT_RETURN,
        (-.77, 10.03), (-6.56, 6.75), (-4.84, 2.78), (-3.92, 2.70),
        (-2.33, 2.21), (-.94, 1.34), (-.32, .51))
ARRIVAL = (FRONT_BEND, FRONT_RIGHT, (18.18, 16.90), (10.30, 17.55),
           (3.30, 16.40), LEFT_RETURN, FRONT_LEFT)
PORTAL = (3.52, 4.87, 2.32)
ARCHES = ((8.607, 2.32), (16.005, 1.84))
TABLES = ((4.30, 3.76, 1.58, 4.94, 4), (7.88, 3.76, 1.58, 4.94, 4),
          (11.46, 3.76, 1.58, 4.94, 4), (15.04, 3.76, 1.58, 4.94, 4),
          (-1.96, 5.34, 1.48, 2.28, 2), (.86, 3.60, 1.48, 2.28, 2))
VIEWS = (
    ('lrb-womens-reading-room-interior', 'Carey Street拱窗与实木阅览桌',
     (5.61, 8.45, 1.64), (11.15, 1.30, 1.61), 58),
    ('lrb-womens-reading-entry-interior', '金字门楣与玻璃入口',
     (10.76, 16.92, 1.68), (10.95, 9.11, 1.95), 72),
)

PALETTE = {
    'wall': ((.79, .779, .737), .82), 'frame': ((.885, .882, .84), .46),
    'ceiling': ((.842, .829, .786), .84), 'plinth': ((.316, .338, .302), .84),
    'glass': ((.938, .972, .959), .028), 'aluminium': ((.424, .440, .424), .34),
    'manifestation': ((.690, .731, .705), .72), 'bronze': ((.303, .160, .057), .30),
    'oak': ((.515, .341, .170), .58), 'oak_end': ((.437, .264, .112), .55),
    'upholstery': ((.463, .365, .280), .92), 'chrome': ((.554, .577, .579), .27),
    'opal': ((.93, .909, .814), .48), 'screen': ((.029, .040, .046), .52),
    'slate': ((.101, .122, .124), .82),
    'green_1': ((.091, .145, .077), .98), 'green_2': ((.118, .167, .094), .98),
    'green_3': ((.073, .116, .065), .98), 'green_4': ((.106, .149, .092), .98),
    'gray_1': ((.171, .196, .220), .97), 'gray_2': ((.207, .223, .245), .97),
    'gray_3': ((.147, .173, .196), .97), 'gray_4': ((.180, .209, .226), .97),
}


def finishes(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for name, (color, roughness) in PALETTE.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name in ('bronze', 'chrome', 'aluminium'):
            shader.inputs['Metallic'].default_value = .60 if name == 'aluminium' else .71
        if name == 'glass':
            shader.inputs['Transmission Weight'].default_value = .98
            shader.inputs['IOR'].default_value = 1.46
            material['webOpacity'] = .19
            material['webClosedGlazing'] = True
        if name == 'opal':
            shader.inputs['Emission Color'].default_value = (*color, 1)
            shader.inputs['Emission Strength'].default_value = 1.12
            material['webEmission'] = True
        geometry.materials[name] = material


def clip_edge(points, axis, limit, sign):
    result = []
    for a, b in zip(points, points[1:] + points[:1]):
        low, high = (a[axis] - limit) * sign, (b[axis] - limit) * sign
        if low >= 0:
            result.append(a)
        if (low < 0 < high) or (high < 0 < low):
            t = low / (low - high)
            result.append(tuple(a[i] + (b[i] - a[i]) * t for i in (0, 1)))
    return result


def tiled_floor(geometry, outline, palette):
    geometry.prism('floor_substrate', 'slate', outline, -.134, .127)
    pitch = .50
    x0 = math.floor(min(x for x, _ in outline) / pitch)
    x1 = math.ceil(max(x for x, _ in outline) / pitch)
    y0 = math.floor(min(y for _, y in outline) / pitch)
    y1 = math.ceil(max(y for _, y in outline) / pitch)
    for row in range(y0, y1):
        for col in range(x0, x1):
            points = list(outline)
            for axis, limit, sign in ((0, col, 1), (0, col + 1, -1),
                                      (1, row, 1), (1, row + 1, -1)):
                points = clip_edge(points, axis, limit * pitch, sign)
            area = abs(sum(a[0] * b[1] - a[1] * b[0]
                           for a, b in zip(points, points[1:] + points[:1]))) / 2
            if area < .00010:
                continue
            tone = 1 + (row * 953 + col * 593 + row * col * 181) % 4
            key = (palette + '_carpet_tiles', f'{palette}_{tone}')
            vertices, faces = geometry.batches.setdefault(key, ([], []))
            start = len(vertices)
            vertices.extend((x, y, 0.) for x, y in points)
            if sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(points, points[1:] + points[:1])) < 0:
                faces.append(tuple(reversed(range(start, len(vertices)))))
            else:
                faces.append(tuple(range(start, len(vertices))))


class Wall:
    """Create masonry, framing and glass in the same surveyed direction."""

    def __init__(self, geometry, a, b):
        self.geometry = geometry
        self.origin = Vector((*a, 0.))
        self.axis = Vector((b[0] - a[0], b[1] - a[1], 0.))
        self.width = self.axis.length
        self.axis.normalize()
        self.inward = Vector((-self.axis.y, self.axis.x, 0.))

    def point(self, x, depth, z):
        return self.origin + x * self.axis + depth * self.inward + Vector((0., 0., z))

    def section(self, family, material, outline, outer=-.24, inner=0.):
        outline = list(outline)
        if sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(outline, outline[1:] + outline[:1])) < 0:
            outline.reverse()
        count = len(outline)
        vertices = [self.point(x, depth, z) for depth in (outer, inner) for x, z in outline]
        faces = [tuple(range(count)), tuple(reversed(range(count, 2 * count)))]
        faces.extend(((i + 1) % count, i, i + count, (i + 1) % count + count) for i in range(count))
        self.geometry.add(family, material, vertices, faces)

    def rectangle(self, family, material, x0, x1, z0, z1, outer=-.24, inner=0.):
        if x1 - x0 > .0001 and z1 - z0 > .0001:
            self.section(family, material, ((x0, z0), (x1, z0), (x1, z1), (x0, z1)), outer, inner)


def rectangle_window(wall, start, finish, bottom=.69, top=3.20, columns=3, rows=5):
    wall.rectangle('outside_wall', 'wall', start, finish, 0, bottom)
    wall.rectangle('outside_wall', 'wall', start, finish, top, CEILING)
    wall.rectangle('rectangular_panes', 'glass', start, finish, bottom, top, -.184, -.161)
    wall.rectangle('stone_window_sills', 'frame', start - .065, finish + .065, bottom - .05, bottom, -.205, .19)
    for n in range(columns + 1):
        x = start + (finish - start) * n / columns
        width = .037 if n in (0, columns) else .022
        wall.rectangle('white_window_joinery', 'frame', x - width, x + width, bottom, top, -.208, -.084)
    for n in range(rows + 1):
        z = bottom + (top - bottom) * n / rows
        width = .033 if n in (0, rows) else .021
        wall.rectangle('white_window_joinery', 'frame', start, finish, z - width, z + width, -.208, -.083)


def round_window(wall, center, radius, bottom=.72, spring=1.00):
    left, right = center - radius, center + radius
    steps = 20
    arch = [(center + radius * math.cos(i * math.pi / steps),
             spring + radius * math.sin(i * math.pi / steps)) for i in range(steps + 1)]
    wall.section('arched_spandrels', 'wall', [(left, CEILING), (right, CEILING), *arch])
    wall.rectangle('outside_wall', 'wall', left, right, 0, bottom)
    wall.section('arched_glazing', 'glass', [(left, bottom), (right, bottom), *arch], -.184, -.161)
    wall.rectangle('stone_window_sills', 'frame', left - .13, right + .13, bottom - .058, bottom, -.21, .208)
    for index in range(steps):
        a, b = index * math.pi / steps, (index + 1) * math.pi / steps
        band = .075
        corners = [(center + r * math.cos(t), spring + r * math.sin(t))
                   for r, t in ((radius, a), (radius, b), (radius - band, b), (radius - band, a))]
        wall.section('curved_window_casings', 'frame', corners, -.232, -.032)
    for index in range(7):
        x = left + index * 2 * radius / 6
        crest = spring + math.sqrt(max(0., radius**2 - (x - center)**2))
        w = .043 if index in (0, 3, 6) else .023
        wall.rectangle('white_window_joinery', 'frame', x - w, x + w, bottom, crest, -.205, -.094)
    for z in (bottom + .030, 1.09, 1.63, 2.17, 2.70, 3.12):
        span = math.sqrt(max(0., radius**2 - max(0., z - spring)**2))
        if span > .04:
            wall.rectangle('white_window_joinery', 'frame', center - span, center + span,
                           z - .021, z + .021, -.204, -.094)


def outside_enclosure(geometry):
    street = Wall(geometry, ROOM[0], RIGHT)
    openings = [(1.70, 3.43, None)] + [(x - radius, x + radius, x) for x, radius in ARCHES]
    stop = 0.
    for left, right, center in openings:
        street.rectangle('outside_wall', 'wall', stop, left, 0, CEILING)
        if center is None:
            rectangle_window(street, left, right)
        else:
            round_window(street, center, (right - left) / 2)
        stop = right
    street.rectangle('outside_wall', 'wall', stop, street.width, 0, CEILING)
    street.rectangle('low_wall_heating', 'plinth', 0., street.width, .07, .242, .04, .19)
    for index, (a, b) in enumerate(zip(ROOM[6:], (*ROOM[7:], ROOM[0]))):
        wall = Wall(geometry, a, b)
        glazed = index in (1, 3, 4)
        if glazed:
            width = min(1.19, wall.width * .75)
            start, finish = (wall.width - width) / 2, (wall.width + width) / 2
            wall.rectangle('corner_wall', 'wall', 0, start, 0, CEILING)
            rectangle_window(wall, start, finish, top=3.13, columns=2)
            wall.rectangle('corner_wall', 'wall', finish, wall.width, 0, CEILING)
        else:
            wall.rectangle('corner_wall', 'wall', 0, wall.width, 0, CEILING)
    Wall(geometry, RIGHT, FRONT_RIGHT).rectangle('end_wall', 'wall', 0., math.dist(RIGHT, FRONT_RIGHT), 0., CEILING)
    Wall(geometry, LEFT_RETURN, ROOM[6]).rectangle('left_return', 'wall', 0., math.dist(LEFT_RETURN, ROOM[6]), 0., CEILING)


def panel_strip(wall, a, b, height, panels):
    for i in range(panels):
        start, end = a + (b - a) * i / panels, a + (b - a) * (i + 1) / panels
        wall.rectangle('partition_glazing', 'glass', start + .012, end - .012, .05, height, -.031, -.011)
        wall.rectangle('glass_partition_mullions', 'aluminium', start - .016, start + .016, .030, height, -.072, .026)
        for j in range(6):
            x = start + (end - start) * (j + 1) / 7
            wall.rectangle('frosted_safety_marks', 'manifestation', x - .018, x + .018, 1.30, 1.334, -.036, -.033)
    wall.rectangle('glass_partition_mullions', 'aluminium', b - .016, b + .016, .029, height, -.071, .026)
    wall.rectangle('partition_bottom_channels', 'aluminium', a, b, .012, .053, -.068, .024)


def reading_door(wall, start, finish, height, timber=False):
    frame = 'oak' if timber else 'aluminium'
    head = .145 if timber else .045
    kick = .284 if timber else .082
    jamb = .083 if timber else .041
    wall.rectangle('door_leaves_clear_glass', 'glass', start + jamb, finish - jamb, kick, height - head, -.026, -.009)
    for lo, hi in ((start, start + jamb), (finish - jamb, finish)):
        wall.rectangle('door_leaf_frames', frame, lo, hi, .014, height, -.053, .025)
    wall.rectangle('door_leaf_frames', frame, start + jamb, finish - jamb, .014, kick, -.053, .025)
    wall.rectangle('door_leaf_frames', frame, start + jamb, finish - jamb, height - head, height, -.053, .025)
    for depth in (-.091, .069):
        x = finish - jamb - .057
        wall.geometry.tube('door_pull_handles', 'chrome', wall.point(x, depth, .92), wall.point(x, depth, 1.47), .016)
        for z in (.95, 1.44):
            wall.geometry.tube('door_pull_handles', 'chrome', wall.point(x, depth, z), wall.point(x, -.01, z), .013)


def front_wall(geometry):
    straight = Wall(geometry, FRONT_RIGHT, FRONT_BEND)
    angled = Wall(geometry, FRONT_BEND, FRONT_LEFT)
    stub = Wall(geometry, FRONT_LEFT, LEFT_RETURN)
    for wall in (straight, angled, stub):
        wall.rectangle('white_fascia', 'wall', 0., wall.width, 2.36, CEILING, -.16, .02)
        wall.rectangle('under_fascia_trim', 'aluminium', 0., wall.width, 2.33, 2.37, -.147, .025)
    straight.rectangle('frontage_end_pier', 'wall', -.04, .27, 0., 2.33, -.22, .12)
    angled.rectangle('reading_frontage_pier', 'wall', -.20, .26, 0., 2.33, -.31, .17)
    panel_strip(straight, .27, 6.48, 2.34, 5)
    reading_door(straight, 6.48, 7.66, 2.33, timber=True)
    panel_strip(straight, 7.66, straight.width, 2.34, 1)
    start, end, height = PORTAL
    panel_strip(angled, .26, start, height, 2)
    panel_strip(angled, end, angled.width, height, 1)
    panel_strip(stub, 0., stub.width, height, 3)
    hinge = angled.point(start, -.014, 0.)
    angle = math.radians(76)
    end_point = hinge + (end - start - .047) * (angled.axis * math.cos(angle) - angled.inward * math.sin(angle))
    opened = Wall(geometry, hinge.xy, end_point.xy)
    reading_door(opened, .013, opened.width, height)
    return straight


def sign_object(collection, material, wall):
    font = bpy.data.curves.new(PREFIX + 'bronze_room_name_source', 'FONT')
    font.body, font.align_x, font.align_y = 'The Women’s Library Reading Room', 'CENTER', 'CENTER'
    font.size, font.extrude, font.resolution_u, font.offset = .402, .012, 3, .004
    font.materials.append(material)
    temporary = bpy.data.objects.new(font.name, font)
    collection.objects.link(temporary)
    temporary.location = wall.point(wall.width * .51, -.178, 2.925)
    temporary.rotation_euler = Matrix((wall.axis, Vector((0., 0., 1.)), -wall.inward)).transposed().to_euler()
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(temporary.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    mesh.transform(temporary.matrix_world)
    bpy.data.objects.remove(temporary, do_unlink=True)
    bpy.data.curves.remove(font)
    obj = bpy.data.objects.new(PREFIX + 'bronze_room_name', mesh)
    collection.objects.link(obj)
    return obj


def chamfered_rectangle(x, y, width, length, cut):
    a, b = width / 2, length / 2
    return [(x + dx, y + dy) for dx, dy in ((-a + cut, -b), (a - cut, -b), (a, -b + cut),
            (a, b - cut), (a - cut, b), (-a + cut, b), (-a, b - cut), (-a, -b + cut))]


def reading_chair(geometry, x, y, direction):
    angle = math.pi / 2 * direction
    cosine, sine = math.cos(angle), math.sin(angle)

    def point(u, v, h):
        return x + cosine * u - sine * v, y + sine * u + cosine * v, h

    geometry.box('chair_upholstered_seats', 'upholstery', point(0, -.017, .461), (.444, .425, .044), angle)
    geometry.box('chair_oak_seat_rails', 'oak', point(0, 0, .421), (.453, .429, .037), angle)
    geometry.box('chair_upholstered_backs', 'upholstery', point(0, .206, .722), (.358, .040, .306), angle)
    for side in (-1, 1):
        geometry.tube('chair_tapered_back_stiles', 'oak_end', point(side * .183, .216, .012),
                      point(side * .206, .225, .895), .026)
        geometry.tube('chair_oak_front_feet', 'oak', point(side * .195, -.203, .012),
                      point(side * .188, -.165, .427), .023)
    geometry.box('chair_oak_top_rails', 'oak', point(0, .216, .88), (.430, .047, .039), angle)
    geometry.box('chair_oak_lower_back_rails', 'oak_end', point(0, .209, .566), (.411, .047, .039), angle)


def task_lamp(geometry, x, y, direction):
    a, b, c = (x, y, .795), (x + direction * .165, y - .13, 1.195), (x + direction * .465, y + .12, 1.305)
    geometry.box('task_lamp_mounts', 'chrome', (x, y, .771), (.077, .086, .022))
    for p, q in ((a, b), (b, c)):
        geometry.tube('anglepoise_chrome_linkage', 'chrome', p, q, .012)
        geometry.tube('anglepoise_chrome_linkage', 'chrome', (p[0], p[1] + .032, p[2] - .021),
                      (q[0], q[1] + .032, q[2] - .021), .0085)
    geometry.box('flat_task_lamp_heads', 'chrome', (c[0] + direction * .081, c[1], c[2]), (.270, .075, .035), .22 * direction)
    geometry.box('task_lamp_diffusers', 'opal', (c[0] + direction * .081, c[1], c[2] - .019), (.248, .058, .008), .22 * direction)


def furnishings(geometry):
    for table_index, (x, y, width, length, count) in enumerate(TABLES):
        outline = chamfered_rectangle(x, y, width, length, .018)
        geometry.prism('solid_oak_research_tabletops', 'oak', outline, .719, .041)
        for end in (-1, 1):
            base = y + end * (length / 2 - .068)
            geometry.box('oak_table_end_rails', 'oak_end', (x, base, .043), (width - .055, .076, .072))
            geometry.box('oak_table_end_rails', 'oak_end', (x, base, .684), (width - .054, .077, .070))
            for side in (-1, 1):
                geometry.box('oak_table_goalpost_legs', 'oak_end', (x + side * (width / 2 - .073), base, .365), (.074, .080, .706))
        geometry.box('recessed_underdesk_cable_trays', 'slate', (x, y, .651), (.165, length - .37, .071))
        for seat in range(count):
            place = y + ((seat + 1) / (count + 1) - .5) * (length + .69)
            for direction in (-1, 1):
                reading_chair(geometry, x + direction * (width / 2 + .228), place, -direction)
            geometry.box('flush_table_power_plates', 'aluminium', (x, place, .762), (.152, .110, .005))
            alternating = -1 if (seat + table_index) % 2 else 1
            task_lamp(geometry, x - alternating * .123, place + .18, alternating)
        if table_index in (4, 5):
            screen_position = (x + .13, y + length / 2 - .36)
            geometry.box('monitor_feet', 'slate', (*screen_position, .769), (.25, .18, .018))
            geometry.box('monitor_stands', 'slate', (*screen_position, .922), (.057, .050, .284))
            geometry.box('reference_monitors', 'screen', (screen_position[0], screen_position[1] + .033, 1.079), (.50, .033, .303))

    origin = (3.64, 9.61)
    arc = [math.radians(37 + i * 274 / 24) for i in range(25)]

    def counter_outline(outer, inner):
        return [(origin[0] + r * math.cos(t), origin[1] + r * math.sin(t))
                for r, angles in ((outer, arc), (inner, reversed(arc))) for t in angles]

    geometry.prism('curved_supervision_counter_oak', 'oak_end', counter_outline(1.25, .77), .042, .929)
    geometry.prism('curved_supervision_counter_top', 'oak', counter_outline(1.30, .72), .969, .043)
    geometry.prism('curved_supervision_counter_plinth', 'slate', counter_outline(1.224, .801), 0., .046)


def overhead(geometry):
    for outline in (ROOM, ARRIVAL):
        geometry.prism('painted_ceiling_deck', 'ceiling', outline, CEILING, .105)
    for x in (3.0, 9.5, 14.75):
        geometry.box('white_cross_beams', 'ceiling', (x, 4.59, 3.49), (.53, 9.20, .44))
    for x, length, center_y in ((4.82, 6.56, 4.45), (8.34, 6.56, 4.45), (12.08, 6.56, 4.45), (15.84, 6.56, 4.45)):
        geometry.box('suspended_linear_housings', 'aluminium', (x, center_y, 3.15), (.200, length, .071))
        for y in (center_y - 2.14, center_y, center_y + 2.14):
            geometry.box('suspended_linear_diffusers', 'opal', (x, y, 3.106), (.139, 1.78, .022))
        for y in (center_y - 2.81, center_y + 2.81):
            geometry.tube('suspended_ceiling_cables', 'aluminium', (x, y, 3.185), (x, y, 3.70), .008)
    for x, y in ((-3.3, 5.4), (-.62, 5.4), (1.19, 2.65), (.81, 7.9), (-2.48, 7.60)):
        geometry.tube('pendant_ceiling_drops', 'aluminium', (x, y, 3.699), (x, y, 2.945), .012)
        outline = [(x + .143 * math.cos(t * math.tau / 12), y + .143 * math.sin(t * math.tau / 12)) for t in range(12)]
        geometry.prism('white_pendant_shades', 'frame', outline, 2.857, .104)
        geometry.prism('white_pendant_diffusers', 'opal', outline, 2.846, .012)
    for x, y in ((3.0, 13.18), (5.5, 13.57), (8.18, 12.45), (11.1, 11.35), (13.6, 11.4), (16.20, 11.28)):
        outline = [(x + .121 * math.cos(t * math.tau / 12), y + .121 * math.sin(t * math.tau / 12)) for t in range(12)]
        geometry.prism('corridor_recessed_downlights', 'opal', outline, 3.679, .034)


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

    doorway = Wall(None, FRONT_BEND, FRONT_LEFT)
    for s in (4.05, 4.36, 4.65):
        for z in (.16, .88, 1.53, 2.12):
            cast(doorway.point(s, -.90, z), doorway.point(s, .33, z))
        for depth, family in ((-.52, 'gray_carpet_tiles'), (.35, 'green_carpet_tiles')):
            position = cast(doorway.point(s, depth, .104), doorway.point(s, depth, -.04), family)
            assert abs(position.z) < .00001
    for center, radius in ARCHES:
        x0, x1 = center - radius, center + radius
        for x in (center - .58, center + .49):
            for z in (1.31, 1.95, 2.40):
                cast((x, .27, z), (x, -.26, z), 'arched_glazing')
        cast((x0 + .16, .28, 2.75), (x0 + .16, -.28, 2.75), 'arched_spandrels')
        cast((x1 - .14, .28, 2.75), (x1 - .14, -.28, 2.75), 'arched_spandrels')
    for x in (6.09, 9.67, 13.25):
        for dx in (-.25, 0., .25):
            for z in (.12, .78, 1.60):
                cast((x + dx, 1.071, z), (x + dx, 7.14, z))
            cast((x + dx, 6.73, .12), (x + dx, 6.73, -.03), 'green_carpet_tiles')
    seats = sum(count * 2 for _, _, _, _, count in TABLES)
    for x, y, width, length, count in TABLES:
        cast((x + .29, y, .811), (x + .29, y, .693), 'solid_oak_research_tabletops')
        for seat in range(count):
            place = y + ((seat + 1) / (count + 1) - .5) * (length + .69)
            for direction in (-1, 1):
                px = x + direction * (width / 2 + .228)
                cast((px, place, .55), (px, place, .429), 'chair_upholstered_seats')
    for _, _, eye, target, _ in VIEWS:
        cast(eye, Vector(eye).lerp(Vector(target), .030))
    triangles = sum(len(poly.vertices) - 2 for obj in objects for poly in obj.data.polygons)
    assert 8000 < triangles < 29000, triangles
    return {'researchTables': len(TABLES), 'modeledSeats': seats, 'directionalDeskLamps': seats // 2,
            'clearDoorwayProbes': 12, 'supportingThresholdProbes': 6, 'careyCurvedGlazingProbes': 12,
            'careyArchRevealProbes': 4, 'clearAisleProbes': 27, 'aisleFloorProbes': 9,
            'seatProbes': seats, 'deskProbes': len(TABLES), 'cameraNearProbes': len(VIEWS),
            'triangles': triangles, 'objects': len(objects), 'addedImages': 0}


def gallery():
    def web(point):
        return [point[0], point[2], -point[1]]

    return [{'code': 'LRB', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    sources = read(SOURCE)
    elevation = sources['registeredElevation']
    for item in (*sources['evidence'], elevation):
        assert sha(ROOT / item['path']) == item['sha256'], item['path']
    assert sources['roomCode'] == ROOM_CODE and sources['spaceId'] == SPACE_ID
    centerlines = sorted(arch['x'] for arch in read(ROOT / elevation['path'])['arches'])
    assert all(abs(x - known) < .15 for (x, _), known in zip(ARCHES, centerlines))
    OUT.mkdir(parents=True, exist_ok=True)
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM_CODE
    bpy.context.window.scene = scene
    geometry = RoomGeometry(collection, PREFIX)
    finishes(geometry)
    for outline, palette in ((ROOM, 'green'), (ARRIVAL, 'gray')):
        tiled_floor(geometry, outline, palette)
    outside_enclosure(geometry)
    frontage = front_wall(geometry)
    furnishings(geometry)
    overhead(geometry)
    letters = sign_object(collection, geometry.materials['bronze'], frontage)
    objects = geometry.finish() + [letters]
    views = gallery()
    space = {'code': 'LRB', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    proof = fit()
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 313, 'building': 'LRB', 'roomCode': ROOM_CODE, 'level': '4',
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'name': COLLECTION, 'scene': SCENE, 'kind': 'independent-room'},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {str(SOURCE.relative_to(ROOT)): sha(SOURCE),
                         **{item['path']: item['sha256'] for item in (*sources['evidence'], elevation)}},
        'sources': sources['evidence'], 'additionalSources': sources['additionalSources'],
        'limitations': sources['limitations'], 'space': space, 'gallerySuggestions': views, 'fit': proof,
    })
    print('LRB313_WOMENS_READING_ROOM_BUILT', proof, flush=True)


def render_review(scene):
    world = bpy.data.worlds.new(PREFIX + 'review_daylight')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (.76, .84, .94, 1.)
    world.node_tree.nodes['Background'].inputs[1].default_value = .68
    scene.world = world
    for index, (position, target, power, width, color) in enumerate((
        ((3.1, -1.14, 2.54), (5.1, 5.1, .92), 655, 3.2, (.94, .974, 1.)),
        ((8.52, -1.22, 2.50), (9.2, 6.7, .86), 995, 4.05, (.937, .97, 1.)),
        ((16.02, -1.12, 2.36), (13.5, 5.0, .70), 928, 3.98, (.954, .978, 1.)),
        ((.33, 5.63, 3.32), (2.6, 5.4, .90), 450, 3.6, (1., .965, .89)),
        ((9.28, 6.69, 3.38), (10.0, 6.7, .77), 612, 4.8, (1., .974, .92)),
        ((14.2, 12.6, 3.60), (12.8, 9.5, 1.80), 495, 4.3, (1., .964, .886)),
        ((6.31, 14.10, 3.49), (6.48, 11.78, 1.61), 286, 2.75, (1., .952, .868)),
    )):
        lamp = bpy.data.lights.new(PREFIX + f'review_light_{index}', 'AREA')
        lamp.energy, lamp.size, lamp.color = power, width, color
        obj = bpy.data.objects.new(lamp.name, lamp)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y = 1230, 820
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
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
    print('LRB313_WOMENS_READING_ROOM_REOPENED', proof, flush=True)


if __name__ == '__main__':
    build()

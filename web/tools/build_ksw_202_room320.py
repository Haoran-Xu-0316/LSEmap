"""Reconstruct KSW.2.02 from its LSE floor plan and same-room photograph."""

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
BASE = ROOT / 'result/blender/v319-verified/LSE_campus_detailed_v319.blend'
BASE_SHA = '338e37d70d6221e48259324d8b65e29feb11ac9d60d3e170f2879d715ac1052b'
OUT = ROOT / 'result/blender/ksw202-room320'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'KSW202_ROOM320_study'
SCENE = 'ROOM320_KSW202'
PREFIX = 'KSW202_320_'
ROOM, SPACE_ID = 'KSW.2.02', 'ksw-202'
LABEL = 'KSW.2.02二层研讨室'
SCOPE = '依据校方同房号平面图和室内照片，复原五组拨片形桌、30席彩色椅、白板、讲台和吊顶。2026/27校方课表确认继续用于教学，尺寸和局部设备位置为估算。'
SOURCES = (
    ('data/collections/interiors/images/d20b78fbc54b_KSW.2.02.GIF',
     '22e9b5a50be8588626c5c3c46e64b73f7d28cd256884250f313e3f26bb486104',
     'https://www.lse.ac.uk/assets/roomInformation/images/KSW.2.02.GIF',
     'LSE room plan with five six-place tables and two door swings'),
    ('data/collections/interiors/images/bdf8676c8387_KSW.2.02.jpg',
     'c46449dfafc47d7aa21cef69362c5464dc6a86138de16b33e4c94fcbc2c4aa1e',
     'https://www.lse.ac.uk/assets/roomInformation/images/photos/KSW.2.02.jpg',
     'LSE photo of the same room, undated, with the five-table arrangement and teaching fittings'),
)
ROOM_CATALOGUE = 'https://www.lse.ac.uk/admin/timetables/confirmed_old/ttrooms/20_kingsway/6.htm'
OLDER_CATALOGUE = 'https://www.lse.ac.uk/admin/timetables/confirmed/code/KSW.2.02.htm'
TIMETABLE = 'https://www.lse.ac.uk/school/timetables/lecture_seminar_timetable/lecture_seminar_timetable__2026_27/'
AV_LIST = 'https://info.lse.ac.uk/staff/divisions/dts/services/av/teaching-room-equipment'

# The axes refer to the plan image. A 46 px doorway gives a roughly one-metre scale.
SCALE, CEILING, WALL_DEPTH = .022, 2.74, .154
OUTLINE = ((72, 42), (156, 42), (156, 54), (245, 54), (245, 42),
           (402, 42), (402, 60), (424, 60), (424, 164), (412, 164),
           (412, 200), (400, 200), (400, 285), (392, 285), (392, 349),
           (328, 349), (328, 423), (72, 423))
OPENINGS = {
    ((424, 60), (424, 164)): ((64, 111, .94, 2.30, 'window'), (114, 160, 0., 2.10, 'door')),
    ((328, 349), (328, 423)): ((372, 417, 0., 2.10, 'door'),),
    ((72, 423), (72, 42)): ((83, 186, .88, 2.35, 'window'), (234, 285, .95, 2.28, 'window')),
}
TABLES = (
    (((94, 122), (153, 68), (175, 156)), ((98, 96), (126, 72), (178, 92), (182, 127), (140, 158), (104, 145)),
     ('charcoal', 'red', 'charcoal', 'yellow', 'ash', 'red')),
    (((307, 82), (393, 82), (348, 157)), ((329, 68), (365, 68), (393, 114), (373, 146), (322, 145), (303, 110)),
     ('charcoal', 'ash', 'red', 'charcoal', 'ash', 'charcoal')),
    (((199, 196), (269, 152), (269, 238)), ((208, 164), (239, 149), (285, 181), (284, 212), (235, 235), (202, 213)),
     ('lime', 'ash', 'yellow', 'blue', 'red', 'charcoal')),
    (((127, 309), (197, 262), (209, 347)), ((140, 276), (172, 259), (218, 289), (215, 323), (168, 348), (135, 326)),
     ('red', 'charcoal', 'ash', 'red', 'charcoal', 'ash')),
    (((277, 278), (359, 254), (328, 340)), ((298, 256), (334, 246), (367, 286), (360, 315), (304, 333), (283, 306)),
     ('red', 'charcoal', 'red', 'ash', 'charcoal', 'blue')),
)
VIEWS = (
    ('ksw-202-seminar-tables-interior', '五组研讨桌、窗侧白板与讲台', (3.22, 2.55, 1.76), (-2.34, -.52, 1.30), 53),
    ('ksw-202-teaching-wall-interior', '白板、投影和研讨座席', (1.28, -3.90, 1.79), (-2.08, 1.25, 1.34), 54),
)
FINISHES = {
    'wall': ((.63, .635, .609), .87), 'trim': ((.73, .748, .717), .54),
    'ceiling': ((.67, .664, .618), .88), 'grid': ((.58, .574, .525), .73),
    'carpet': ((.087, .080, .068), .96), 'white': ((.76, .773, .747), .45),
    'board': ((.83, .842, .811), .25), 'steel': ((.42, .445, .436), .35),
    'frame': ((.43, .474, .48), .53), 'glass': ((.61, .73, .82), .45),
    'light': ((.94, .955, .918), .45), 'vent': ((.325, .316, .274), .60),
    'dark': ((.044, .052, .052), .53), 'ash': ((.208, .226, .217), .56),
    'charcoal': ((.038, .048, .048), .56), 'red': ((.47, .020, .012), .57),
    'yellow': ((.678, .482, .026), .55), 'lime': ((.342, .473, .067), .56),
    'blue': ((.026, .065, .213), .57),
}


def xy(pixel):
    x, y = pixel
    return Vector(((x - 244) * SCALE, (231 - y) * SCALE))


def configure_materials(geometry):
    for name, (color, roughness) in FINISHES.items():
        material = geometry.materials.get(name)
        if material is None:
            material = bpy.data.materials.new(PREFIX + name)
            material.use_nodes = True
            geometry.materials[name] = material
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name in ('glass', 'light'):
            shader.inputs['Transmission Weight'].default_value = 0
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = .19 if name == 'glass' else .62
            if 'webOpacity' in material:
                del material['webOpacity']

    material = geometry.materials['carpet']
    nodes, links = material.node_tree.nodes, material.node_tree.links
    coordinates = nodes.new('ShaderNodeTexCoord')
    fibres = nodes.new('ShaderNodeTexNoise')
    fibres.inputs['Scale'].default_value = 36
    fibres.inputs['Detail'].default_value = 2
    tint = nodes.new('ShaderNodeValToRGB')
    tint.color_ramp.elements[0].color = (.032, .028, .021, 1)
    tint.color_ramp.elements[1].color = (.138, .129, .113, 1)
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .23
    bump.inputs['Distance'].default_value = .005
    shader = nodes['Principled BSDF']
    links.new(coordinates.outputs['Object'], fibres.inputs['Vector'])
    links.new(fibres.outputs['Fac'], tint.inputs['Fac'])
    links.new(fibres.outputs['Fac'], bump.inputs['Height'])
    links.new(tint.outputs['Color'], shader.inputs['Base Color'])
    links.new(bump.outputs['Normal'], shader.inputs['Normal'])


def wall_run(geometry, start, stop, openings, inside_turn_at_end):
    a, b = xy(start), xy(stop)
    direction = (b - a).normalized()
    outward = Vector((-direction.y, direction.x))
    axis = int(start[0] == stop[0])
    end = stop[axis]
    if inside_turn_at_end:
        # The adjacent wall already fills this part of the envelope.
        end -= math.copysign(WALL_DEPTH / SCALE, end - start[axis])
    p0, p1 = sorted((start[axis], end))
    pixel = list(start)
    angle = math.atan2(direction.y, direction.x)

    def bar(family, material, left, right, low, high, offset=WALL_DEPTH / 2, depth=WALL_DEPTH):
        if right <= left or high <= low:
            return
        pixel[axis] = (left + right) / 2
        point = xy(pixel) + outward * offset
        geometry.box(family, material, (*point, (low + high) / 2),
                     ((right - left) * SCALE, depth, high - low), angle)

    def wall_panel(left, right, bottom=0, top=CEILING):
        bar('plaster_walls', 'wall', left, right, bottom, top)
        if bottom == 0:
            bar('painted_skirting', 'trim', left, right, 0, .115, -.012, .024)

    cursor = p0
    for left, right, bottom, top, kind in openings:
        assert p0 <= left < right <= p1, (start, stop, left, right)
        wall_panel(cursor, left)
        wall_panel(left, right, 0, bottom)
        wall_panel(left, right, top)
        for edge in (left, right):
            bar('window_and_door_frames', 'frame', edge - 1.02, edge + 1.02,
                bottom, top, .010, .052)
        bar('window_and_door_frames', 'frame', left, right, top - .045, top,
            .010, .052)
        if kind == 'door':
            bar('door_thresholds', 'steel', left, right, -.008, .006, .072, .15)
        else:
            bar('sash_glazing', 'glass', left + 1.1, right - 1.1, bottom + .045, top - .044,
                .092, .023)
            middle = (left + right) / 2
            bar('window_and_door_frames', 'frame', middle - .9, middle + .9, bottom, top,
                .049, .042)
            bar('window_and_door_frames', 'frame', left, right, bottom + .53, bottom + .573,
                .049, .042)
            bar('window_sills', 'trim', left - 1, right + 1, bottom, bottom + .047,
                .005, .18)
        cursor = right
    wall_panel(cursor, p1)


def ceiling(geometry):
    # The main ceiling is behind a light suspended 600 mm grid. Trim and panel
    # boundaries use short thickness differences instead of coplanar surfaces.
    geometry.prism('ceiling_backing', 'grid', [xy(p) for p in OUTLINE], CEILING, .115)
    centres = (-2.95, -2.35, -1.75, -1.15, -.55, .05, .65, 1.25, 1.85, 2.45, 3.05)
    panels = {(0, 3), (2, 8), (3, 5), (4, 1), (6, 8), (8, 3), (9, 9)}
    vents = {(0, 8), (2, 2), (3, 9), (5, 6), (6, 0), (8, 8), (9, 4)}
    y_lines = sorted({y for _, y in OUTLINE})
    edges = list(zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]))
    zones = []
    for top, bottom in zip(y_lines, y_lines[1:]):
        mid = (top + bottom) / 2
        crossings = sorted(a[0] for a, b in edges
                           if a[0] == b[0] and min(a[1], b[1]) < mid < max(a[1], b[1]))
        for left, right in zip(crossings[::2], crossings[1::2], strict=True):
            low, high = xy((left, bottom)), xy((right, top))
            zones.append((low, high))

    columns = (-3.55, *centres, 3.65, 4.25)
    rows = (-4.15, -3.55, *centres, 3.65, 4.25)
    for i, x in enumerate(columns, start=-1):
        for j, y in enumerate(rows, start=-2):
            family, material = 'acoustic_ceiling_tiles', 'ceiling'
            if (i, j) in panels:
                family, material = 'square_light_diffusers', 'light'
            if (i, j) in vents:
                family, material = 'diffuser_registers', 'vent'
            for low, high in zones:
                x0, x1 = max(x - .2935, low.x), min(x + .2935, high.x)
                y0, y1 = max(y - .2935, low.y), min(y + .2935, high.y)
                if x1 - x0 > .007 and y1 - y0 > .007:
                    geometry.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, CEILING - .014),
                                 (x1 - x0, y1 - y0, .027))
            if (i, j) in vents:
                for width in (.48, .34, .20):
                    half = width / 2
                    for sign in (-1, 1):
                        geometry.box('diffuser_louvres', 'dark', (x + sign * half, y, CEILING - .031), (.02, width, .010))
                        geometry.box('diffuser_louvres', 'dark', (x, y + sign * half, CEILING - .031), (width - .02, .02, .010))


def wall_turns():
    for i, pixel in enumerate(OUTLINE):
        point = xy(pixel)
        previous = (point - xy(OUTLINE[i - 1])).normalized()
        following = (xy(OUTLINE[(i + 1) % len(OUTLINE)]) - point).normalized()
        inside_turn = previous.x * following.y > previous.y * following.x
        yield pixel, point, Vector((-previous.y, previous.x)), Vector((-following.y, following.x)), inside_turn


def shell(geometry):
    outline = [xy(point) for point in OUTLINE]
    geometry.prism('charcoal_carpeted_floor', 'carpet', outline, -.116, .116)
    turns = {pixel: (point, a, b, inside) for pixel, point, a, b, inside in wall_turns()}
    for start, stop in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
        wall_run(geometry, start, stop, OPENINGS.get((start, stop), ()), turns[stop][-1])
    for point, a, b, inside in turns.values():
        if not inside:
            geometry.prism('plaster_walls', 'wall',
                           (point, point + a * WALL_DEPTH, point + (a + b) * WALL_DEPTH, point + b * WALL_DEPTH),
                           0, CEILING)
    geometry.box('room_door_leaves', 'trim', (4.385, 2.574, 1.047), (.91, .050, 2.084))
    geometry.box('room_door_leaves', 'trim', (1.40, -4.084, 1.047), (.91, .050, 2.084))
    for x, y in ((4.75, 2.622), (1.05, -4.036)):
        geometry.tube('door_steel_handles', 'steel', (x - .055, y, 1.045), (x + .055, y, 1.045), .012)
    ceiling(geometry)


def teaching_fittings(geometry):
    # The west board line and lectern footprint appear on the GIF. Dimensions
    # of the other fixtures are estimated from the corresponding room photo.
    for x, y, width, angle in ((-3.744, .40, 1.12, math.pi / 2),
                                (-1.74, -4.208, 2.75, 0),
                                (-.95, 3.882, 1.84, 0)):
        geometry.box('whiteboard_frames', 'trim', (x, y, 1.49), (width + .05, .046, 1.31), angle)
        inward = Vector((math.sin(angle), math.cos(angle)))
        if y > 3:
            inward.negate()
        geometry.box('teaching_whiteboards', 'board', (x + inward.x * .026, y + inward.y * .026, 1.49),
                     (width, .017, 1.25), angle)
    geometry.box('lectern_cabinet', 'frame', (-3.18, -1.83, .465), (.59, .89, .91))
    geometry.box('lectern_worktop', 'dark', (-3.17, -1.80, .936), (.76, 1.22, .040))
    geometry.box('lectern_monitor', 'dark', (-3.14, -1.65, 1.235), (.060, .48, .30))
    geometry.tube('lectern_monitor_support', 'steel', (-3.13, -1.65, .955), (-3.13, -1.65, 1.12), .026)
    geometry.box('visualiser_base', 'dark', (-3.10, -2.09, .980), (.23, .17, .039))
    geometry.tube('visualiser_arm', 'dark', (-3.14, -2.09, .969), (-3.11, -2.17, 1.19), .019)
    geometry.tube('visualiser_arm', 'dark', (-3.11, -2.17, 1.19), (-2.95, -2.11, 1.19), .018)
    geometry.box('visualiser_head', 'dark', (-2.94, -2.10, 1.177), (.10, .070, .047))
    geometry.box('projection_screen_housing', 'frame', (-3.74, .41, 2.40), (.104, 1.53, .092))
    geometry.box('ceiling_projector', 'white', (-1.62, .40, 2.385), (.31, .38, .105))
    geometry.tube('projector_lens', 'dark', (-1.79, .42, 2.393), (-1.73, .42, 2.393), .040)
    geometry.tube('projector_drop_mount', 'frame', (-1.59, .40, 2.44), (-1.59, .40, CEILING), .021)
    geometry.box('wall_audio_hardware', 'dark', (-3.69, -.47, 2.457), (.13, .19, .16))
    geometry.box('passive_air_grille', 'trim', (-3.753, 2.24, .552), (.037, 1.02, .35))
    for z in (.43, .49, .55, .61, .67):
        geometry.box('passive_air_slots', 'frame', (-3.73, 2.24, z), (.013, .93, .014))


def soft_triangle(corners):
    outline = []
    for index, corner in enumerate(corners):
        before = corner.lerp(corners[index - 1], .24)
        after = corner.lerp(corners[(index + 1) % 3], .24)
        for step in range(6):
            t = step / 5
            outline.append((1 - t) ** 2 * before + 2 * t * (1 - t) * corner + t ** 2 * after)
    return outline


def chair(geometry, point, target, finish, student=True):
    direction = (target - point).normalized()
    angle = math.atan2(direction.y, direction.x) + math.pi / 2
    c, s = math.cos(angle), math.sin(angle)

    def at(x, y, z):
        return (point.x + c * x - s * y, point.y + s * x + c * y, z)

    seat_outline = ((-.152, -.208), (.152, -.208), (.217, -.145), (.216, .104),
                    (.167, .176), (-.167, .176), (-.216, .104), (-.217, -.145))
    chair_kind = 'student' if student else 'lecturer'
    geometry.prism(f'{chair_kind}_chair_seats_{finish}', finish,
                   [at(x, y, 0)[:2] for x, y in seat_outline], .446, .033)

    # Curved injection-moulded back. Narrower lower support and rounded top
    # avoid a flat rectangle while keeping each shell to a few dozen faces.
    profile = ((.16, .457, .121), (.245, .727, .217), (.241, .832, .215), (.215, .864, .152))
    columns = 5
    vertices = []
    for skin in (0, 1):
        for y, z, width in profile:
            for column in range(columns):
                u = (column - 2) / 2
                vertices.append(at(u * width, y - .034 * u * u + skin * .025, z - .019 * u * u))
    count = columns * len(profile)
    faces = []
    for row in range(len(profile) - 1):
        for column in range(columns - 1):
            i = row * columns + column
            front = (i, i + 1, i + columns + 1, i + columns)
            faces.append(front)
            faces.append(tuple(j + count for j in reversed(front)))
        for column in (0, columns - 1):
            i = row * columns + column
            side = (i, i + columns, i + columns + count, i + count)
            faces.append(side if column == 0 else tuple(reversed(side)))
    for row in (0, len(profile) - 1):
        for column in range(columns - 1):
            i = row * columns + column
            end = (i, i + 1, i + 1 + count, i + count)
            faces.append(end if row else tuple(reversed(end)))
    geometry.add(f'{chair_kind}_chair_backs_{finish}', finish, vertices, faces)
    for x in (-1, 1):
        for y in (-1, 1):
            geometry.tube('chair_tubular_legs', 'steel', at(x * .186, y * .19, .012),
                          at(x * .130, y * .14, .447), .010)


def furnishings(geometry):
    for corner_pixels, seats, finishes in TABLES:
        corners = [xy(p) for p in corner_pixels]
        centre = sum(corners, Vector((0, 0))) / 3
        outline = soft_triangle(corners)
        edge = [point.lerp(centre, .012) for point in outline]
        geometry.prism('soft_triangle_tabletops', 'white', outline, .734, .033)
        geometry.prism('tabletop_edge_bands', 'trim', edge, .725, .009)
        for corner in corners:
            upper = centre.lerp(corner, .67)
            lower = centre.lerp(corner, .71)
            geometry.tube('table_tubular_legs', 'steel', (*lower, .014), (*upper, .736), .025)
        for pixel, finish in zip(seats, finishes, strict=True):
            chair(geometry, xy(pixel), centre, finish)
    chair(geometry, Vector((-3.55, -1.03)), Vector((-3.02, -.99)), 'red', student=False)


def gallery_views():
    return [{'code': 'KSW', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': [eye[0], eye[2], -eye[1]],
                      'target': [target[0], target[2], -target[1]], 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    """Probe the saved room, including when its scene is appended to campus."""
    scene = active_scene()
    objects = bpy.data.collections[COLLECTION].all_objects
    assert set(objects) == set(scene.objects) and all(obj.type == 'MESH' for obj in objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def ray(a, b, family=None):
        start, finish = Vector(a), Vector(b)
        delta = finish - start
        hit, _, _, _, obj, _ = scene.ray_cast(graph, start, delta.normalized(), distance=delta.length)
        if family:
            assert hit and obj.name.startswith(PREFIX + family), (a, b, family, obj)
        else:
            assert not hit, (a, b, obj)

    place_counts = []
    for corners, seats, finishes in TABLES:
        place_counts.append(len(seats))
        centre = sum((xy(p) for p in corners), Vector((0, 0))) / 3
        ray((*centre, .85), (*centre, .73), 'soft_triangle_tabletops')
        for pixel, finish in zip(seats, finishes, strict=True):
            point = xy(pixel)
            ray((*point, .59), (*point, .43), 'student_chair_seats_' + finish)
            ray((*point, .008), (*point, -.03), 'charcoal_carpeted_floor')
    assert place_counts == [6] * 5

    doors, windows = 0, 0
    for (start, stop), openings in OPENINGS.items():
        a, b = xy(start), xy(stop)
        direction = (b - a).normalized()
        outward = Vector((-direction.y, direction.x))
        axis = int(start[0] == stop[0])
        for left, right, bottom, top, kind in openings:
            pixel = list(start)
            pixel[axis] = left * .37 + right * .63
            position = xy(pixel)
            origin, end = position - outward * .25, position + outward * .22
            if kind == 'door':
                for z in (.12, 1.06, 1.97):
                    ray((*origin, z), (*end, z))
                    doors += 1
            else:
                ray((*origin, bottom + .35), (*end, bottom + .35), 'sash_glazing')
                windows += 1
    ray((-1.62, .40, 2.24), (-1.62, .40, 2.48), 'ceiling_projector')
    ray((-3.45, .40, 1.50), (-3.78, .40, 1.50), 'teaching_whiteboards')
    ray((-.55, -2.35, 2.56), (-.55, -2.35, 2.75), 'square_light_diffusers')
    ray((-.55, -.55, 2.56), (-.55, -.55, 2.75), 'acoustic_ceiling_tiles')
    corner_probes = 0
    for _, point, a, b, inside in wall_turns():
        if not inside:
            diagonal = (a + b).normalized()
            ray((*(point - diagonal * .07), 2.21), (*(point + diagonal * .12), 2.21), 'plaster_walls')
            corner_probes += 1
    for _, _, eye, target, _ in VIEWS:
        ray(eye, Vector(eye).lerp(Vector(target), .055))

    triangles = sum(len(face.vertices) - 2 for obj in objects for face in obj.data.polygons)
    images = {node.image.name for obj in objects for material in obj.data.materials
              for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image}
    assert triangles < 14_000 and not images, (triangles, images)
    return {'triangles': triangles, 'objects': len(objects), 'addedImages': 0,
            'documentedStudentPlaces': sum(place_counts), 'tableSeats': place_counts,
            'seatAndFloorProbes': sum(place_counts) * 2, 'tableProbes': len(TABLES),
            'openDoorClearanceProbes': doors, 'windowProbes': windows,
            'wallCornerProbes': corner_probes, 'fixtureProbes': 4, 'cameraNearProbes': len(VIEWS)}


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
    configure_materials(geometry)
    shell(geometry)
    teaching_fittings(geometry)
    furnishings(geometry)
    objects = geometry.finish()
    for obj in objects:
        if '_chair_backs_' in obj.name:
            for face in obj.data.polygons:
                face.use_smooth = True
    fit = verify_fit()
    views = gallery_views()
    space = {'code': 'KSW', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 320, 'building': 'KSW', 'roomCode': ROOM, 'level': '2', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION, 'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'changedObjects': [], 'archivedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {path: digest for path, digest, _, _ in SOURCES},
        'sources': [{'path': path, 'sha256': digest, 'url': url, 'role': role} for path, digest, url, role in SOURCES],
        'additionalSources': [ROOM_CATALOGUE, OLDER_CATALOGUE, TIMETABLE + '891.htm', TIMETABLE + '892.htm', AV_LIST],
        'limitations': 'The 2016 catalogue gives 16 seats. The August 2022 catalogue gives 30, agreeing with the five groups in the plan and photograph. '
                       'The 2026/27 timetable refreshed on 3 December 2026 lists KSW.2.02 for LSE100B and LSE100C seminars. '
                       'Current AV lists Zoom audio only and no lecture capture. '
                       'The model follows the undated photo and plan. Ceiling heights, glazing divisions, chair colour distribution and fixture positions are approximate.',
        'planRegistration': {'metresPerPixel': SCALE, 'estimatedCeilingMetres': CEILING,
                             'roomOutlinePixels': OUTLINE, 'documentedTableAndChairPixels': TABLES},
        'fit': fit, 'space': space, 'gallerySuggestions': views,
    })
    print('KSW202_ROOM_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .27
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = .06
    for i, (x, y) in enumerate(((-2.57, -.02), (-1.92, 2.18), (-1.10, -2.33), (.56, -.74), (1.19, 2.31), (2.32, -1.70))):
        name = PREFIX + f'review_ceiling_light_{i}'
        light = bpy.data.lights.new(name, 'AREA')
        light.energy, light.size, light.color = 91, .81, (1., .969, .909)
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = (x, y, 2.694)
    daylight = bpy.data.lights.new(PREFIX + 'review_daylight', 'AREA')
    daylight.energy, daylight.shape, daylight.size, daylight.size_y = 125, 'RECTANGLE', 2.00, 1.36
    daylight.color = (.78, .90, 1.)
    window = bpy.data.objects.new(daylight.name, daylight)
    scene.collection.objects.link(window)
    window.location = (-3.74, 2.15, 1.63)
    window.rotation_euler = (math.pi / 2, 0, math.pi / 2)
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 16, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y = 1024, 758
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
    assert sha(BASE) == BASE_SHA == audit['baselineSha256']
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = active_scene()
    assert set(scene.objects) == set(bpy.data.objects) and len(bpy.data.scenes) == 1
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    fit = verify_fit()
    assert fit == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': fit,
        'views': render_views(scene), 'gallerySuggestions': gallery_views(),
    })
    print('KSW202_ROOM_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

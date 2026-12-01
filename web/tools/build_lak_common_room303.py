"""Build the photographed Lakatos fourth-floor philosophy common room."""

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
BASE = ROOT / "result/blender/v302-verified/LSE_campus_detailed_v302.blend"
BASE_SHA = "04369d48d96cd6348a3f90b0285ee57d4a5f364c0c13ddd91db7d83c9dffef23"
OUT = ROOT / "result/blender/lak-common-room303"
COMPONENT = OUT / "component.blend"
COLLECTION, SCENE, PREFIX = "LAK_PHILOSOPHY303_study", "ROOM303_LAK_PHILOSOPHY", "LAK303_COMMON_"
SPACE_ID, VIEW_NAME = "lak-philosophy-common-room", "lak-philosophy-common-room-interior"
LABEL = "四层哲学博士休息室"
SCOPE = ("依据LSE Estates 2025年10月及2026年1月刊载的同室照片，重建四层休息室可见的拱凹口、"
         "固定卡座、家具、木格栅，以及白框借光窗相连的部分茶水间。"
         "主房间约4.42×4.86×2.68米，尺寸、家具间距和相对位置按照片估算。"
         "资料覆盖可见空间，楼层定位和其余区域待核实。")

PUBLICATIONS = "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/Cap-Dev/"
SOURCE_DIR = "data/collections/lak-common-room303/"
SOURCES = (
    {"path": SOURCE_DIR + "lse-estates-october-2025.pdf",
     "url": PUBLICATIONS + "2025-October-CD-Newsletter-FINAL.pdf#page=2", "datePublished": "2025-10", "page": 2,
     "sha256": "e029cc13a6b4b66a90463005b7dca87db18b0c97bebb8905167988ed8f00c016",
     "subject": "The Lakatos photograph shows the arch, right-hand slats and banquette, orange chairs, sofa and curved floor boundary.",
     "embeddedPhotographSha256": ["76e43e24f4fe3592429480f1ddad3e5dda03713bb0e44c606cd9231ea5d6290d"]},
    {"path": SOURCE_DIR + "lse-estates-january-2026.pdf",
     "url": PUBLICATIONS + "2026-January-CD-Newsletter-FINAL.pdf#page=4", "datePublished": "2026-01", "page": 4,
     "sha256": "f0fa3bf20a5e793814efcf9140dab3095befcd0cf0a4476083e9cc9ecc7d29b1",
     "subject": "Two Lakatos completion photographs show the fitted communal table and pendants, plus the tea counter and borrowed-light glazing from the adjoining side.",
     "embeddedPhotographSha256": ["4db2c845d2aa25684c21756aa60a054ef04725409404a78b03d779cde1b32177",
                                  "e9e0a863bd83c9d6713a5b0ba038d6f46292393a3b35798c4a6013fc43e019df"]},
)

WIDTH, DEPTH, HEIGHT = 4.42, 4.86, 2.68
ARCH_CENTRE, ARCH_RADIUS, ARCH_SPRING, ARCH_RECESS = .99, .86, 1.58, .22
WINDOW_Y0, WINDOW_Y1, WINDOW_Z0, WINDOW_Z1 = 1.34, 3.31, 1.024, 2.32
WINDOW_CENTRE = (WINDOW_Y0 + WINDOW_Y1) / 2
BENCH_Y0, BENCH_Y1, BENCH_FRONT = .54, 4.19, 3.85
CHAIR_X, CHAIR_STATIONS = 2.73, (1.24, 2.05, 2.86, 3.67)
MAIN_VIEW = ((.69, .30, 1.52), (2.25, 3.29, 1.31), 65)
TEA_VIEW = ((-1.53, 3.77, 1.52), (-.41, 2.00, 1.31), 64)

FINISHES = {
    "rose": ((.59, .393, .332), .83), "rose_recess": ((.535, .351, .294), .83),
    "offwhite": ((.79, .78, .72), .76), "door": ((.70, .688, .63), .57),
    "floor": ((.403, .365, .314), .84), "floor_inset": ((.30, .247, .217), .88),
    "oak_dark": ((.25, .141, .065), .64), "oak": ((.435, .269, .132), .59),
    "oak_warm": ((.49, .306, .152), .61), "table_oak": ((.61, .459, .277), .53),
    "light_table": ((.70, .637, .505), .51), "metal_dark": ((.038, .031, .028), .51),
    "fern": ((.038, .134, .075), .81), "fern_back": ((.034, .112, .065), .84),
    "teal": ((.052, .143, .168), .83), "sofa_shell": ((.491, .472, .416), .83),
    "sofa_buttons": ((.244, .23, .198), .81),
    "coral": ((.62, .161, .096), .53), "glass": ((.86, .93, .89), .043),
    "warm_light": ((1.0, .79, .51), .28), "silver": ((.53, .57, .56), .34),
    "mint": ((.326, .50, .444), .54), "sage": ((.137, .249, .207), .64),
    "blue_sign": ((.054, .16, .29), .53),
}


def make_finishes(g):
    for name, (color, roughness) in FINISHES.items():
        material = g.materials.get(name)
        if material is None:
            material = bpy.data.materials.new(PREFIX + name)
            material.use_nodes = True
            g.materials[name] = material
        material.diffuse_color = (*color, 1)
        pbr = material.node_tree.nodes["Principled BSDF"].inputs
        pbr["Base Color"].default_value = material.diffuse_color
        pbr["Roughness"].default_value = roughness
    glass = g.materials["glass"]
    glass.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1.0
    glass["webOpacity"], glass["webClosedGlazing"] = .20, True
    bulb = g.materials["warm_light"].node_tree.nodes["Principled BSDF"].inputs
    bulb["Emission Color"].default_value = (1, .74, .44, 1)
    bulb["Emission Strength"].default_value = 1.25
    g.materials["silver"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = .62


def block(g, family, finish, x0, x1, y0, y1, z0, z1):
    g.box(family, finish, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0))


def loft(g, family, finish, rings):
    """Join consistently ordered cross-sections into a closed solid."""
    n = len(rings[0])
    last = n * (len(rings) - 1)
    faces = [tuple(reversed(range(n))), tuple(range(last, last + n))]
    for layer in range(len(rings) - 1):
        a, b = layer * n, (layer + 1) * n
        for i in range(n):
            j = (i + 1) % n
            faces.append((a + i, a + j, b + j, b + i))
    g.add(family, finish, [p for ring in rings for p in ring], faces)


def rounded(g, family, finish, x, y, width, depth, z, height, corner, bevel=.012):
    def ring(inset, level):
        dx, dy = width / 2 - inset, depth / 2 - inset
        radius = corner - inset
        points = []
        for i, (a, b) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            cx, cy = x + a * (dx - radius), y + b * (dy - radius)
            for j in range(3):
                t = math.pi * (i / 2 + j / 4)
                points.append((cx + radius * math.cos(t), cy + radius * math.sin(t), level))
        return points
    loft(g, family, finish, [ring(inset, level) for inset, level in
         ((bevel, z), (0, z + bevel), (0, z + height - bevel), (bevel, z + height))])


def cross_section(g, family, finish, section, y0, y1):
    """Extrude an x-z profile with counterclockwise section order from the room side."""
    n = len(section)
    vertices = [(x, y, z) for y in (y0, y1) for x, z in section]
    faces = [tuple(range(n)), tuple(reversed(range(n, n * 2)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, i + n, j + n, j))
    g.add(family, finish, vertices, faces)


def shell(g):
    shared_edge = [(1.14 + .84 * math.sin(math.pi * j / 24) + .18 * j / 24, DEPTH * j / 24)
                   for j in range(25)]
    g.prism("two_tone_floor", "floor_inset", [(0, 0), *shared_edge, (0, DEPTH)], -.08, .08)
    g.prism("two_tone_floor", "floor", [*reversed(shared_edge), (WIDTH, 0), (WIDTH, DEPTH)], -.08, .08)
    block(g, "right_wall", "rose", WIDTH, WIDTH + .10, 0, DEPTH, 0, HEIGHT)
    block(g, "ceiling", "offwhite", 0, WIDTH, 0, DEPTH + ARCH_RECESS, HEIGHT, HEIGHT + .09)
    block(g, "white_boxed_beam", "offwhite", 0, WIDTH, .78, 1.05, HEIGHT - .15, HEIGHT)
    block(g, "white_perimeter_soffit", "offwhite", 0, .18, 0, DEPTH, HEIGHT - .12, HEIGHT)
    for y, span in ((2.47, 1.36), (3.86, .98)):
        block(g, "white_surface_conduit", "offwhite", .24, .275, y - span / 2, y + span / 2, HEIGHT - .037, HEIGHT)

    left, right = ARCH_CENTRE - ARCH_RADIUS, ARCH_CENTRE + ARCH_RADIUS
    block(g, "pink_door_wall", "rose", 0, left, DEPTH, DEPTH + ARCH_RECESS, 0, HEIGHT)
    block(g, "pink_door_wall", "rose", right, WIDTH, DEPTH, DEPTH + ARCH_RECESS, 0, HEIGHT)
    curve = [(ARCH_CENTRE + ARCH_RADIUS * math.cos(math.pi - math.pi * i / 28),
              ARCH_SPRING + ARCH_RADIUS * math.sin(math.pi * i / 28)) for i in range(29)]
    cross_section(g, "shallow_pink_arch", "rose", [*curve, (right, HEIGHT), (left, HEIGHT)], DEPTH, DEPTH + ARCH_RECESS)
    block(g, "recess_back_wall", "rose_recess", left, right, DEPTH + ARCH_RECESS, DEPTH + ARCH_RECESS + .08, 0, HEIGHT)
    block(g, "recess_floor", "floor_inset", left, right, DEPTH, DEPTH + ARCH_RECESS, -.08, 0)
    door_y = DEPTH + ARCH_RECESS - .026
    for x in (ARCH_CENTRE - .453, ARCH_CENTRE + .453):
        block(g, "cream_door_casing", "offwhite", x - .027, x + .027, door_y - .016, door_y + .033, .018, 2.048)
    block(g, "cream_door_casing", "offwhite", ARCH_CENTRE - .480, ARCH_CENTRE + .480,
          door_y - .016, door_y + .033, 2.048, 2.086)
    block(g, "cream_door_leaf", "door", ARCH_CENTRE - .42, ARCH_CENTRE + .42, door_y, door_y + .021, .024, 2.048)
    g.tube("small_blue_door_sign", "blue_sign", (ARCH_CENTRE, door_y - .005, 1.56),
           (ARCH_CENTRE, door_y + .001, 1.56), .034)
    g.tube("silver_door_lever", "silver", (ARCH_CENTRE + .335, door_y - .045, 1.02),
           (ARCH_CENTRE + .405, door_y - .045, 1.02), .011)
    g.tube("silver_door_lever", "silver", (ARCH_CENTRE + .405, door_y - .045, 1.02),
           (ARCH_CENTRE + .405, door_y + .002, 1.02), .013)


def borrowed_light(g):
    for y0, y1 in ((0, WINDOW_Y0), (WINDOW_Y1, DEPTH)):
        block(g, "window_partition", "rose", -.10, 0, y0, y1, 0, HEIGHT)
    block(g, "window_partition", "rose", -.10, 0, WINDOW_Y0, WINDOW_Y1, 0, WINDOW_Z0)
    block(g, "window_partition", "rose", -.10, 0, WINDOW_Y0, WINDOW_Y1, WINDOW_Z1, HEIGHT)
    for y0, y1, z0, z1 in ((1.08, WINDOW_Y0, 0, HEIGHT), (WINDOW_Y1, 3.56, 0, HEIGHT),
                           (WINDOW_Y0, WINDOW_Y1, 0, WINDOW_Z0), (WINDOW_Y0, WINDOW_Y1, WINDOW_Z1, HEIGHT)):
        block(g, "white_tea_partition_finish", "offwhite", -.107, -.100, y0, y1, z0, z1)
    for y in (WINDOW_Y0 + .022, WINDOW_CENTRE, WINDOW_Y1 - .022):
        block(g, "white_borrowed_light_frame", "offwhite", -.132, .027, y - .025, y + .025,
              WINDOW_Z0 + .042, WINDOW_Z1 - .042)
    for z in (WINDOW_Z0, WINDOW_Z1 - .042):
        block(g, "white_borrowed_light_frame", "offwhite", -.132, .027, WINDOW_Y0, WINDOW_Y1, z, z + .042)
    for y0, y1 in ((WINDOW_Y0 + .046, WINDOW_CENTRE - .024), (WINDOW_CENTRE + .024, WINDOW_Y1 - .046)):
        block(g, "borrowed_light_panes", "glass", -.058, -.044, y0, y1, WINDOW_Z0 + .042, WINDOW_Z1 - .042)

    block(g, "tea_floor", "floor", -1.84, -.10, 1.08, 3.56, -.075, 0)
    block(g, "tea_back_wall", "offwhite", -1.84, -.10, .99, 1.08, 0, HEIGHT)
    block(g, "tea_side_wall", "offwhite", -1.93, -1.84, 1.08, 3.56, 0, HEIGHT)
    block(g, "tea_ceiling", "offwhite", -1.84, -.10, 1.08, 3.56, HEIGHT, HEIGHT + .09)
    block(g, "mint_counter", "mint", -.53, -.096, 1.26, 3.50, .938, .992)
    block(g, "counter_return", "offwhite", -.474, -.112, 1.46, 3.50, .08, .937)
    block(g, "sage_sink_unit", "sage", -1.838, -1.305, 2.32, 3.16, 0, .848)
    for a, b in ((2.32, 2.51), (2.99, 3.16)):
        block(g, "sage_sink_unit", "sage", -1.838, -1.305, a, b, .848, .897)
        block(g, "pale_sink_counter", "offwhite", -1.843, -1.273, a, b, .897, .932)
    for a, b, c, d in ((-1.838, -1.724, -1.843, -1.724), (-1.412, -1.305, -1.412, -1.273)):
        block(g, "sage_sink_unit", "sage", a, b, 2.51, 2.99, .848, .897)
        block(g, "pale_sink_counter", "offwhite", c, d, 2.51, 2.99, .897, .932)
    block(g, "sink_bowl", "silver", -1.724, -1.412, 2.51, 2.99, .854, .858)
    for a, b in ((-1.724, -1.704), (-1.432, -1.412)):
        block(g, "sink_bowl", "silver", a, b, 2.51, 2.99, .858, .922)
    for a, b in ((2.51, 2.53), (2.97, 2.99)):
        block(g, "sink_bowl", "silver", -1.704, -1.432, a, b, .858, .922)
    g.tube("sink_mixer", "silver", (-1.763, 2.78, .932), (-1.763, 2.78, 1.105), .013)
    g.tube("sink_mixer", "silver", (-1.763, 2.78, 1.105), (-1.650, 2.78, 1.105), .012)
    g.tube("sink_mixer", "silver", (-1.650, 2.78, 1.105), (-1.650, 2.78, 1.065), .011)
    rounded(g, "tea_service_fittings", "metal_dark", -.271, 1.566, .262, .32, .992, .285, .024, .009)
    g.tube("tea_service_spout", "silver", (-.391, 1.566, 1.123), (-.441, 1.566, 1.123), .011)
    rounded(g, "tea_waste_unit", "metal_dark", -.432, 1.351, .412, .378, 0, .776, .045)
    block(g, "tea_linear_light", "warm_light", -1.11, -1.07, 1.43, 3.15, HEIGHT - .035, HEIGHT)


def joinery(g):
    block(g, "slat_backing", "oak_dark", WIDTH - .024, WIDTH, .17, DEPTH, .09, 2.175)
    block(g, "slat_backing", "oak_dark", 1.96, WIDTH - .024, DEPTH - .026, DEPTH, .09, 2.175)
    for i in range(81):
        y, finish = .19 + i * .057, "oak_warm" if i % 4 == 1 else "oak"
        block(g, "vertical_oak_slats", finish, WIDTH - .047, WIDTH - .023, y, y + .031, .098, 2.167)
    for i in range(42):
        x, finish = 1.979 + i * .056, "oak_warm" if i % 5 == 2 else "oak"
        block(g, "return_oak_slats", finish, x, x + .031, DEPTH - .049, DEPTH - .025, .098, 2.167)
    block(g, "banquette_toe_kick", "oak_dark", BENCH_FRONT + .044, WIDTH - .052, BENCH_Y0, BENCH_Y1, 0, .061)
    block(g, "banquette_oak_plinth", "oak", BENCH_FRONT, WIDTH - .052, BENCH_Y0, BENCH_Y1, .061, .402)
    length = (BENCH_Y1 - BENCH_Y0) / 3
    for i in range(3):
        y0 = BENCH_Y0 + i * length + .006
        y1 = y0 + length - .012
        rounded(g, "green_banquette_seat", "fern", 4.085, (y0 + y1) / 2, .494, y1 - y0, .402, .079, .030)
        cross_section(g, "green_banquette_back", "fern_back", ((4.203, .468), (4.353, .468),
                      (4.372, .907), (4.260, .897)), y0, y1)
        block(g, "banquette_outlet_faces", "metal_dark", BENCH_FRONT - .004, BENCH_FRONT,
              (y0 + y1) / 2 - .053, (y0 + y1) / 2 + .053, .178, .225)


def chair(g, x, y):
    # The side profile curves from the moulded orange back into the seat.
    stations = ((-.244, .848, .363), (-.239, .803, .410), (-.211, .650, .430),
                (-.191, .510, .382), (-.148, .456, .362), (-.070, .440, .392),
                (.108, .445, .430), (.222, .425, .397), (.244, .415, .341))
    rings = []
    for i, (depth, z, width) in enumerate(stations):
        a, b = stations[max(0, i - 1)], stations[min(len(stations) - 1, i + 1)]
        normal = Vector((a[1] - b[1], 0, b[0] - a[0])).normalized() * .009
        centre = Vector((x + depth, y, z))
        rings.append([centre + Vector((0, side * width / 2, 0)) + normal * surface
                      for side, surface in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    loft(g, "coral_moulded_chairs", "coral", rings)
    for side in (-1, 1):
        for end in (-1, 1):
            g.tube("coral_splayed_legs", "coral", (x + .218 * end, y + .221 * side, .009),
                   (x + .132 * end, y + .147 * side, .454 if end < 0 else .443), .009)


def furniture(g):
    rounded(g, "long_pale_oak_tabletop", "table_oak", 3.37, 2.454, .819, 3.19, .713, .047, .059, .009)
    for y in (1.155, 3.753):
        g.tube("communal_table_supports", "metal_dark", (3.37, y, .029), (3.37, y, .714), .028)
        g.tube("communal_table_supports", "metal_dark", (3.078, y, .028), (3.662, y, .028), .025)
    for y in CHAIR_STATIONS:
        chair(g, CHAIR_X, y)

    rounded(g, "pale_sofa_case", "sofa_shell", .882, 3.587, 1.56, .79, .104, .251, .062, .022)
    rounded(g, "pale_sofa_case", "sofa_shell", .882, 3.856, 1.56, .229, .336, .477, .063, .024)
    for x in (.170, 1.595):
        rounded(g, "pale_sofa_case", "sofa_shell", x, 3.568, .134, .65, .319, .421, .039, .016)
    rounded(g, "teal_sofa_cushion", "teal", .882, 3.484, 1.290, .501, .337, .127, .052, .022)
    for x in (.447, .881, 1.317):
        g.tube("sofa_back_buttons", "sofa_buttons", (x, 3.737, .657), (x, 3.750, .657), .017)
    for x in (.25, 1.515):
        for y in (3.275, 3.891):
            g.tube("sofa_oak_legs", "oak_warm", (x, y, .113), (x + (x - .882) * .048, y, 0), .026)
    rounded(g, "cream_coffee_tabletop", "light_table", .916, 2.733, 1.237, .608, .400, .043, .063, .008)
    for side in (-1, 1):
        for leaf in (-1, 1):
            g.tube("coffee_table_ash_legs", "light_table", (.916 + side * .48, 2.733 + leaf * .226, .405),
                   (.916 + side * .541, 2.733 + leaf * .239, .008), .019)
    g.tube("round_pedestal_table", "light_table", (2.108, 4.271, .581), (2.108, 4.271, .602), .22)
    g.tube("round_pedestal_table", "light_table", (2.108, 4.271, .024), (2.108, 4.271, .581), .022)
    g.tube("round_pedestal_table", "light_table", (2.108, 4.271, .007), (2.108, 4.271, .024), .132)
    g.tube("black_reading_lamp", "metal_dark", (1.74, 3.922, .003), (1.74, 3.922, .027), .101)
    g.tube("black_reading_lamp", "metal_dark", (1.74, 3.922, .027), (1.74, 3.922, .721), .015)
    g.tube("black_reading_lamp", "metal_dark", (1.74, 3.922, .721), (1.831, 3.889, .861), .014)
    g.tube("black_reading_lamp", "metal_dark", (1.831, 3.889, .861), (1.783, 3.889, .819), .057)


def pendant_lights(g):
    for x, y, z in ((1.399, 3.09, 2.04), (3.29, 2.19, 2.06), (3.29, 3.68, 2.08)):
        g.tube("pendant_cords", "metal_dark", (x, y, z + .172), (x, y, HEIGHT), .0063)
        g.tube("pendant_lampholders", "metal_dark", (x, y, z + .096), (x, y, z + .175), .028)
        rings = [[(x + radius * math.cos(i * math.tau / 12), y + radius * math.sin(i * math.tau / 12), z + h)
                  for i in range(12)] for h, radius in ((-.073, .012), (-.054, .032), (-.009, .052),
                                                       (.037, .046), (.067, .030), (.096, .022))]
        loft(g, "warm_pear_shaped_globes", "warm_light", rings)


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene = activate()
    objects = set(bpy.data.collections[COLLECTION].objects)
    assert objects == set(scene.objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def cast(origin, direction, family, distance, *, x=None, y=None, z=None):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector(origin), Vector(direction), distance=distance)
        assert hit and obj.name.startswith(PREFIX + family), (origin, obj.name if hit else None)
        for actual, expected in zip(point, (x, y, z)):
            assert expected is None or abs(actual - expected) < .002, (point, x, y, z)

    for x in (.43, 1.57, 2.19, 3.62):
        for y in (.37, 1.01, 2.31, 4.08):
            cast((x, y, .04), (0, 0, -1), "two_tone_floor", .09, z=0)
    for y in (.72, 1.72, 2.79, 3.92):
        cast((4.03, y, .55), (0, 0, -1), "green_banquette_seat", .19, z=.481)
        cast((3.65, y, .69), (1, 0, 0), "green_banquette_back", .65)
    for y in CHAIR_STATIONS:
        cast((CHAIR_X + .07, y, .56), (0, 0, -1), "coral_moulded_chairs", .15)
    cast((3.37, 2.30, .83), (0, 0, -1), "long_pale_oak_tabletop", .15, z=.760)
    cast((.91, 3.44, .51), (0, 0, -1), "teal_sofa_cushion", .13, z=.464)
    cast((.92, 2.74, .52), (0, 0, -1), "cream_coffee_tabletop", .14, z=.443)
    cast((ARCH_CENTRE, DEPTH - .13, 2.52), (0, 1, 0), "shallow_pink_arch", .34, y=DEPTH)
    cast((ARCH_CENTRE, DEPTH - .13, 2.21), (0, 1, 0), "recess_back_wall", .44, y=DEPTH + ARCH_RECESS)
    for y in (1.69, 2.93):
        cast((.28, y, 1.74), (-1, 0, 0), "borrowed_light_panes", .6, x=-.044)
        cast((-.49, y, 1.74), (1, 0, 0), "borrowed_light_panes", .6, x=-.058)
        cast((.03, y, 1.74), (1, 0, 0), "vertical_oak_slats", 4.55)
    cast((-.30, 2.62, 1.07), (0, 0, -1), "mint_counter", .14, z=.992)
    cast((-1.57, 2.74, 1.02), (0, 0, -1), "sink_bowl", .2, z=.858)
    for y in (1.02, 1.85, 2.74, 3.32):
        hit, *_ = scene.ray_cast(graph, Vector((1.81, y, .95)), Vector((1, 0, 0)), distance=.54)
        assert not hit, ("clear lounge to table aisle", y)

    triangles = 0
    for obj in objects:
        assert obj.name.startswith(PREFIX) and obj.type == "MESH" and obj.data.uv_layers
        assert all(face.area > 1e-9 for face in obj.data.polygons), obj.name
        assert all(node.type != "TEX_IMAGE" for node in obj.data.materials[0].node_tree.nodes), obj.name
        triangles += sum(len(face.vertices) - 2 for face in obj.data.polygons)
    assert triangles < 6500, triangles
    return {"estimatedMainRoomExtentM": [WIDTH, DEPTH, HEIGHT], "floorProbes": 16,
            "banquetteRays": 8, "coralChairsRepresented": len(CHAIR_STATIONS), "chairSeatRays": 4,
            "tableAndSofaRays": 3, "archAndRecessRays": 2, "borrowedLightAndSlatRays": 6,
            "teaCounterAndSinkRays": 2, "aisleRays": 4, "newImages": 0, "triangles": triangles}


def camera_record(preset):
    eye, aim, fov = preset
    return {"position": [eye[0], eye[2], -eye[1]], "target": [aim[0], aim[2], -aim[1]], "fov": fov}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    assert all(sha(ROOT / source["path"]) == source["sha256"] for source in SOURCES)
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, "LAK Level 4 Philosophy Common Room"
    scene.collection.children.link(collection)
    g = RoomGeometry(collection, PREFIX)
    make_finishes(g)
    shell(g)
    borrowed_light(g)
    joinery(g)
    furniture(g)
    pendant_lights(g)
    objects = g.finish()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    view = camera_record(MAIN_VIEW)
    space = {"code": "LAK", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION,
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE},
             "interiorView": view, "gallery": VIEW_NAME, "scope": SCOPE}
    write(OUT / "audit.json", {
        "version": 303, "building": "LAK", "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "targetCollection": COLLECTION,
        "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "space": space, "scope": SCOPE, "sources": SOURCES,
        "gallerySuggestions": [{"code": "LAK", "spaceId": SPACE_ID, "name": VIEW_NAME, "label": LABEL, "view": view}],
        "sourceHashes": {source["path"]: source["sha256"] for source in SOURCES},
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "fit": fit, "triangles": fit["triangles"],
        "limitations": ["The sources identify the fourth floor and depict the completed seating room and adjoining tea point. The camera-side boundaries are open sections of the sample.",
                        "Room sizes and absolute floor-plan registration are estimates from the photographed door and furniture. The window reveals and tea point are shown only within the visible connections.",
                        "The four movable chairs reflect the October photograph, while the communal table and pendant lights follow the January completion photograph."],
    })
    print("LAK303_COMPONENT_READY", fit, flush=True)


def render_views(scene):
    camera = bpy.data.objects.new(PREFIX + "review_camera", bpy.data.cameras.new(PREFIX + "review_camera"))
    scene.collection.objects.link(camera)
    camera.data.sensor_fit, scene.camera = "VERTICAL", camera
    scene.world = bpy.data.worlds.new(PREFIX + "review_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (.79, .84, .93, 1)
    background.inputs[1].default_value = .52
    for name, position, target, energy, size in (
        ("lounge_daylight", (1.80, -.45, 2.19), (2.00, 3.37, 1.04), 250, 2.62),
        ("lounge_fill", (2.75, 2.04, 2.53), (2.45, 3.35, 1.20), 58, 2.1),
        ("tea_work_light", (-1.03, 2.31, 2.60), (-.89, 2.27, .76), 64, 1.23),
    ):
        lamp_data = bpy.data.lights.new(PREFIX + name, "AREA")
        lamp_data.energy, lamp_data.size = energy, size
        lamp = bpy.data.objects.new(lamp_data.name, lamp_data)
        scene.collection.objects.link(lamp)
        lamp.location = position
        lamp.rotation_euler = (Vector(target) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 14, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 1040, 780
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    views = {}
    for name, (eye, target, fov) in ((VIEW_NAME, MAIN_VIEW), ("borrowed-light-tea-point", TEA_VIEW)):
        camera.location = eye
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.angle_y = math.radians(fov)
        path = OUT / (name + ".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == audit["baselineSha256"] == BASE_SHA and sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(bpy.data.objects) == set(scene.objects)
    assert not any(image.source == "FILE" for image in bpy.data.images)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit["newMaterialGraphs"]
    fit = verify_fit()
    assert fit == audit["fit"]
    views = render_views(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {"status": "passed-independent-native-room", "freshBlenderProcess": True,
          "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views})
    print("LAK303_REOPENED", fit, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ()
    if "--review" in args:
        review()
    else:
        build()

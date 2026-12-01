"""Reconstruct the photographed room in the George IV's upstairs Beaver's Retreat."""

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
BASE = ROOT / "result/blender/v303-verified/LSE_campus_detailed_v303.blend"
BASE_SHA = "2db09b9c6c052825b256975b3dfddf28727a587ae3ce867ed5cd72e156f279ca"
OUT = ROOT / "result/blender/george-iv-beavers-retreat304"
COMPONENT = OUT / "component.blend"
COLLECTION, SCENE, PREFIX = "GIV_BEAVERS_RETREAT304_study", "ROOM304_GIV_BEAVERS_RETREAT", "GIV304_RETREAT_"
SPACE_ID, VIEW_NAME = "giv-beavers-retreat", "giv-beavers-retreat-interior"
LABEL = "一层Beaver’s Retreat活动室"
SCOPE = ("按LSE餐饮部2026年1月发布照片和2024/25年报，复原翻修后的楼上活动室可见范围，"
         "含蓝绿色饰顶、木吧台、壁炉、窗边卡座及曲木椅。"
         "房间约7.28×6.32×3.42米，布局、饰面和家具尺度为照片估计，楼层定位及相邻空间待核实。")
SOURCES = (
    {"path": "data/collections/george-iv-beavers-retreat304/food-at-lse-january-2026.jpg",
     "url": "https://food.lse.ac.uk/story/34779553/book-the-beavers-retreat-for-your-event",
     "datePublished": "2026-01-04", "captureDate": None,
     "sha256": "ac65f623667b3b8d38ece2a19e7431ce510677162a22136dbc44333f767c0b9f",
     "subject": "Upstairs teal room, patterned ceiling, timber back bar, tiled fireplace and bentwood chairs."},
    {"path": "data/collections/george-iv-frontage304/catering-annual-report-george-iv.jpg",
     "url": "https://info.lse.ac.uk/staff/divisions/residential-and-catering-services/assets/documents/residential-and-catering-services-annual-report-2025.pdf#page=11",
     "datePublished": "2025", "captureDate": None,
     "sha256": "e2db7a3650f4ab1adef9c53790489edb32b6bed6f052f3fc59d75084da0d5d9d",
     "subject": "Page 10 photograph and caption distinguish the upstairs room and show window curtains and orange banquette."},
)

WIDTH, DEPTH, HEIGHT = 7.28, 6.32, 3.42
MAIN_VIEW = ((5.72, .57, 1.50), (3.92, 5.16, 1.62), 54)
WINDOW_VIEW = ((.99, 4.27, 1.55), (6.11, 2.76, 1.32), 52)
WINDOW_SILL, WINDOW_HEAD = .66, 2.88
LATERAL_WINDOWS = ((.73, 1.96), (3.11, 4.33))
FIREPLACE_CENTRE = 6.20
TABLE_CHAIRS = tuple((u, v, a) for u in (3.68, 4.44, 5.20)
                     for v, a in ((2.78, math.pi), (4.20, 0)))

PALETTE = {
    "teal_wall": ((.025, .153, .199), .74), "teal_trim": ((.028, .177, .218), .56),
    "teal_ceiling": ((.024, .135, .173), .59), "teal_relief": ((.029, .143, .172), .53),
    "oak_floor": ((.281, .165, .089), .62), "oak_floor_light": ((.322, .201, .111), .63),
    "oak_floor_dark": ((.246, .138, .068), .65), "window_paint": ((.83, .801, .696), .44),
    "curtain": ((.26, .245, .214), .89), "glass": ((.82, .90, .91), .065),
    "bar_wood": ((.119, .035, .020), .51), "bar_flute": ((.147, .046, .023), .54),
    "dark_wood": ((.078, .031, .021), .48), "table_oak": ((.128, .073, .042), .50),
    "chair_wood": ((.121, .048, .030), .45), "table_paint": ((.74, .695, .587), .61),
    "orange": ((.588, .122, .045), .83), "orange_back": ((.448, .079, .029), .86),
    "mantel": ((.133, .118, .102), .43), "mantel_trim": ((.191, .171, .151), .40),
    "ochre_tile": ((.535, .312, .101), .61), "ochre_variation": ((.411, .216, .066), .64),
    "soot": ((.038, .025, .018), .91), "iron": ((.034, .035, .036), .58),
    "brass": ((.325, .209, .083), .35), "lamp": ((.96, .774, .44), .35),
    "silver": ((.54, .54, .49), .29), "bottle_green": ((.071, .191, .096), .25),
    "bottle_amber": ((.343, .133, .035), .33), "bottle_clear": ((.46, .5, .46), .24),
    "paper": ((.75, .64, .46), .82), "paper_white": ((.82, .78, .674), .89),
    "aged_red": ((.42, .121, .082), .86), "charcoal": ((.095, .082, .061), .83),
}


def finishes(g):
    for name, (color, roughness) in PALETTE.items():
        material = g.materials.get(name)
        if material is None:
            material = bpy.data.materials.new(PREFIX + name)
            material.use_nodes = True
            g.materials[name] = material
        material.diffuse_color = (*color, 1)
        surface = material.node_tree.nodes["Principled BSDF"].inputs
        surface["Base Color"].default_value = material.diffuse_color
        surface["Roughness"].default_value = roughness
    glass = g.materials["glass"]
    glass.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = .98
    glass["webOpacity"], glass["webClosedGlazing"] = .25, True
    for finish in ("silver", "brass", "iron"):
        g.materials[finish].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = .63
    bulb = g.materials["lamp"].node_tree.nodes["Principled BSDF"].inputs
    bulb["Emission Color"].default_value, bulb["Emission Strength"].default_value = (1, .73, .41, 1), 1.4


def block(g, family, finish, x0, x1, y0, y1, z0, z1):
    bounds = ((x0, x1), (y0, y1), (z0, z1))
    g.box(family, finish, tuple((a + b) / 2 for a, b in bounds), tuple(b - a for a, b in bounds))


def connect_rings(g, family, finish, rings):
    """Close the first and last ordered sections of a solid."""
    count = len(rings[0])
    end = count * (len(rings) - 1)
    faces = [tuple(reversed(range(count))), tuple(range(end, end + count))]
    for level in range(len(rings) - 1):
        a, b = count * level, count * (level + 1)
        for k in range(count):
            j = (k + 1) % count
            faces.append((a + k, a + j, b + j, b + k))
    g.add(family, finish, [point for ring in rings for point in ring], faces)


def turned(g, family, finish, x, y, profile, sides=8):
    rings = [[(x + r * math.cos(i * math.tau / sides), y + r * math.sin(i * math.tau / sides), z)
              for i in range(sides)] for z, r in profile]
    connect_rings(g, family, finish, rings)


def pipe(g, family, finish, route, radius, reference):
    points = [Vector(point) for point in route]
    reference = Vector(reference)
    rings = []
    for i, centre in enumerate(points):
        tangent = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        side = tangent.cross(reference).normalized()
        up = tangent.cross(side)
        rings.append([centre + radius * (side * math.cos(k * math.tau / 6) + up * math.sin(k * math.tau / 6))
                      for k in range(6)])
    connect_rings(g, family, finish, rings)


def sash(g, edge, a, b, curtains):
    """The frame and glass occupy a real wall opening."""
    def strip(family, finish, start, end, depth0, depth1, z0, z1):
        if edge == "back":
            block(g, family, finish, start, end, DEPTH + depth0, DEPTH + depth1, z0, z1)
        else:
            block(g, family, finish, WIDTH + depth0, WIDTH + depth1, start, end, z0, z1)

    for low, high in ((a, a + .083), (b - .083, b)):
        strip("sash_jamb", "window_paint", low, high, -.073, .14, WINDOW_SILL, WINDOW_HEAD)
    for low, high in ((WINDOW_SILL, WINDOW_SILL + .082), (1.76, 1.81), (WINDOW_HEAD - .079, WINDOW_HEAD)):
        strip("sash_rails", "window_paint", a + .083, b - .083, .020, .106, low, high)
    for low, high in ((WINDOW_SILL + .082, 1.76), (1.81, WINDOW_HEAD - .079)):
        strip("glazed_sash", "glass", a + .083, b - .083, .058, .071, low, high)
    strip("painted_window_sill", "window_paint", a - .047, b + .047, -.135, .151, WINDOW_SILL - .054, WINDOW_SILL)
    for end in (a, b) if curtains else ():
        for i in range(5):
            offset = (i - 2) * .047
            ripple = .032 + .018 * (i % 2)
            strip("curtain_folds", "curtain", end + offset - .026, end + offset + .026,
                  -.123 - ripple, -.12, .32, 3.06)
    if curtains:
        strip("curtain_track", "brass", a - .18, b + .18, -.145, -.121, 3.07, 3.095)


def shell(g):
    block(g, "floor_structure", "oak_floor", 0, WIDTH, 0, DEPTH, -.13, -.015)
    tones = ("oak_floor", "oak_floor_light", "oak_floor", "oak_floor_dark", "oak_floor")
    for i in range(35):
        y0, y1 = i * DEPTH / 35, (i + 1) * DEPTH / 35
        seams = [0, .57 + (i % 4) * .42, 3.12 + (i % 3) * .28, 5.57 + (i % 4) * .18, WIDTH]
        for j, (a, b) in enumerate(zip(seams, seams[1:])):
            block(g, "staggered_oak_boards", tones[(i * 2 + j) % len(tones)], a, b - .002, y0, y1 - .002, -.015, 0)
    block(g, "left_return", "teal_wall", -.14, 0, 0, DEPTH, 0, HEIGHT)
    block(g, "seating_end_return", "teal_wall", 4.31, WIDTH, -.14, 0, 0, HEIGHT)
    block(g, "painted_ceiling", "teal_ceiling", 0, WIDTH, 0, DEPTH, HEIGHT, HEIGHT + .11)
    for a, b in ((0, 2.52), (3.57, WIDTH)):
        block(g, "fireplace_wall", "teal_wall", a, b, DEPTH, DEPTH + .14, 0, HEIGHT)
    for low, high in ((0, WINDOW_SILL), (WINDOW_HEAD, HEIGHT)):
        block(g, "back_window_wall", "teal_wall", 2.52, 3.57, DEPTH, DEPTH + .14, low, high)
    sash(g, "back", 2.52, 3.57, False)
    stops = (0, *(n for pair in LATERAL_WINDOWS for n in pair), DEPTH)
    for low, high in zip(stops[::2], stops[1::2]):
        block(g, "banquette_wall", "teal_wall", WIDTH, WIDTH + .14, low, high, 0, HEIGHT)
    for a, b in LATERAL_WINDOWS:
        for low, high in ((0, WINDOW_SILL), (WINDOW_HEAD, HEIGHT)):
            block(g, "side_window_wall", "teal_wall", WIDTH, WIDTH + .14, a, b, low, high)
        sash(g, "side", a, b, True)
    for height, face, depth in ((.115, .135, .018), (.524, .574, .039), (3.10, 3.17, .072), (3.30, 3.42, .118)):
        for a, b in ((0, 2.52), (3.57, WIDTH)) if height < 2 else ((0, WIDTH),):
            block(g, "painted_wall_mouldings", "teal_trim", a, b, DEPTH - depth, DEPTH, height, face)
        block(g, "painted_wall_mouldings", "teal_trim", WIDTH - depth, WIDTH, 0, DEPTH, height, face)
        block(g, "painted_wall_mouldings", "teal_trim", 0, depth, 0, DEPTH, height, face)
        block(g, "painted_wall_mouldings", "teal_trim", 4.31, WIDTH, 0, depth, height, face)
    for x in (2.30, 4.88):
        block(g, "ceiling_beam", "teal_trim", x - .078, x + .078, 0, DEPTH, 3.30, HEIGHT)
        block(g, "ceiling_beam_crown", "teal_ceiling", x - .102, x + .102, 0, DEPTH, 3.365, HEIGHT)
    for x in (.65, 1.42, 2.88, 3.83, 5.66, 6.42):
        for y in (.68, 1.70, 2.74, 3.76, 4.79, 5.78):
            angles = [i * math.tau / 24 for i in range(24)]
            radii = [.102 + .034 * math.cos(6 * a) for a in angles]
            outline = [(x + r * math.cos(a), y + r * math.sin(a)) for r, a in zip(radii, angles)]
            g.prism("pressed_ceiling_relief", "teal_relief", outline, HEIGHT - .012, .012)


def fireplace(g):
    x, y = FIREPLACE_CENTRE, DEPTH
    block(g, "stone_hearth", "mantel_trim", x - .76, x + .76, y - .75, y, 0, .06)
    for side in (-1, 1):
        at = x + side * .568
        block(g, "stone_fireplace_jambs", "mantel", at - .083, at + .083, y - .287, y - .055, .055, 1.07)
        block(g, "stone_fireplace_bead", "mantel_trim", at - .047, at + .047, y - .30, y - .287, .075, .98)
    mantel_profile = ((.985, 1.25, .264), (1.02, 1.30, .294), (1.067, 1.34, .335),
                      (1.111, 1.35, .342), (1.160, 1.334, .318), (1.205, 1.359, .341),
                      (1.237, 1.386, .365))
    connect_rings(g, "ogee_mantelpiece", "mantel",
                  [[(x - w / 2, y - d, z), (x + w / 2, y - d, z),
                    (x + w / 2, y - .032, z), (x - w / 2, y - .032, z)] for z, w, d in mantel_profile])
    block(g, "mantel_shelf", "mantel_trim", x - .735, x + .735, y - .405, y - .032, 1.237, 1.303)
    spring, radius, surround = .486, .307, .479
    for s in (-1, 1):
        low, high = sorted((x + s * radius, x + s * surround))
        for row in range(4):
            z = .061 + row * .106
            mat = "ochre_variation" if (row + (s == 1)) % 3 == 0 else "ochre_tile"
            block(g, "fireplace_jamb_tiles", mat, low, high, y - .246, y - .14, z, z + .104)
    for i in range(11):
        a, b = math.pi * i / 11 + .007, math.pi * (i + 1) / 11 - .007
        profile = [(x + rad * math.cos(angle), spring + rad * math.sin(angle))
                   for rad, angle in ((radius, a), (radius, b), (surround, b), (surround, a))]
        connect_rings(g, "fireplace_arch_tiles", "ochre_variation" if i % 3 == 0 else "ochre_tile",
                      [[(u, depth, z) for u, z in profile] for depth in (y - .246, y - .138)])
    block(g, "arch_backing", "soot", x - .49, x + .49, y - .132, y - .072, .061, .993)
    block(g, "fire_grate", "iron", x - .22, x + .22, y - .265, y - .154, .089, .137)
    for step in range(7):
        post = x - .194 + step * .0646
        g.tube("fire_grate_bars", "iron", (post, y - .263, .095), (post, y - .296, .25), .012)


def bar(g):
    block(g, "panelled_bar", "bar_wood", .21, 2.47, 4.66, 5.19, 0, 1.03)
    block(g, "dark_bar_plinth", "dark_wood", .176, 2.50, 4.624, 5.19, 0, .101)
    block(g, "polished_bar_top", "table_oak", .153, 2.54, 4.59, 5.23, 1.03, 1.091)
    for panel in (0, 1, 2):
        for j in range(13):
            x = .301 + panel * .735 + j * .045
            block(g, "fluted_bar_front", "bar_flute", x, x + .031, 4.646, 4.66, .139, .99)
    block(g, "back_bar_backboard", "dark_wood", .25, 2.32, 6.119, 6.30, .63, 2.339)
    for x in (.26, .946, 1.631, 2.30):
        block(g, "back_bar_frame", "bar_wood", x - .026, x + .026, 5.864, 6.136, .94, 2.34)
    for z in (.954, 1.424, 1.864, 2.326):
        block(g, "back_bar_shelves", "bar_wood", .24, 2.33, 5.829, 6.146, z - .044, z)
    block(g, "back_bar_cornice", "dark_wood", .18, 2.395, 5.785, 6.17, 2.326, 2.43)
    for row, z in enumerate((.954, 1.424, 1.864)):
        for i in range(12):
            x = .351 + i * .159
            y = 5.963 + (i % 3) * .038
            h = .18 + (.033 * ((i + 2 * row) % 4))
            r = .026 + .006 * (i % 3)
            mat = ("bottle_green", "bottle_amber", "bottle_clear")[(i * 2 + row) % 3]
            turned(g, "back_bar_bottles", mat, x, y, ((z, r), (z + h * .70, r), (z + h * .85, .013), (z + h, .013)), 6)
            block(g, "bottle_paper_labels", "paper_white", x - r * .64, x + r * .64, y - r - .001, y - r + .004,
                  z + .048, z + .101)
    g.tube("beer_tap_rail", "silver", (1.62, 5.03, 1.265), (2.31, 5.03, 1.265), .026)
    for i in range(5):
        x = 1.661 + i * .149
        g.tube("beer_taps", "silver", (x, 5.03, 1.091), (x, 5.03, 1.265), .024)
        g.tube("tap_pull_handles", "brass", (x, 5.022, 1.257), (x, 4.98, 1.382), .014)
    for x in (.54, 1.22, 1.92):
        turned(g, "round_stool_seat", "orange", x, 4.22, ((.682, .162), (.708, .176), (.753, .176), (.77, .157)), 14)
        for sx in (-1, 1):
            for sy in (-1, 1):
                g.tube("stool_legs", "dark_wood", (x + sx * .13, 4.22 + sy * .13, .002),
                       (x + sx * .091, 4.22 + sy * .091, .695), .027)
        for sy in (-1, 1):
            g.tube("stool_footrests", "brass", (x - .113, 4.22 + sy * .114, .276), (x + .113, 4.22 + sy * .114, .276), .010)


def bentwood_chair(g, x, y, angle):
    reference = (-math.sin(angle), math.cos(angle), 0)
    def at(a, b, z):
        return (x + math.cos(angle) * a - math.sin(angle) * b,
                y + math.sin(angle) * a + math.cos(angle) * b, z)

    turned(g, "bentwood_seat_rail", "chair_wood", x, y, ((.411, .20), (.445, .211), (.467, .20)), 12)
    turned(g, "orange_chair_cushion", "orange", x, y, ((.462, .177), (.485, .204), (.516, .190)), 12)
    for s in (-1, 1):
        g.tube("bentwood_front_legs", "chair_wood", at(s * .17, -.178, .002), at(s * .142, -.13, .444), .023)
    outer = [(-.170, .237, .004), (-.192, .162, .436), (-.208, .187, .662)]
    outer += [(.206 * math.cos(j * math.pi / 8), .206, .681 + .265 * math.sin(j * math.pi / 8))
              for j in range(8, -1, -1)]
    outer.extend(((.208, .187, .662), (.192, .162, .436), (.170, .237, .004)))
    pipe(g, "bentwood_loop_backs", "chair_wood", [at(*p) for p in outer], .023, reference)
    for s in (-1, 1):
        scroll = [(s * .13, .181, .46), (s * .142, .186, .62), (s * .117, .195, .815),
                  (s * .080, .204, .881), (s * .031, .20, .846), (s * .047, .196, .776)]
        pipe(g, "bentwood_inner_scrolls", "chair_wood", [at(*p) for p in scroll], .013, reference)


def seating(g):
    table_x, table_y = 4.44, 3.49
    g.box("main_polished_table", "table_oak", (table_x, table_y, .778), (2.17, .89, .063))
    for sx in (-1, 1):
        for sy in (-1, 1):
            turned(g, "white_turned_table_legs", "table_paint", table_x + sx * .911, table_y + sy * .318,
                   ((0, .043), (.102, .049), (.17, .035), (.25, .057), (.37, .046),
                    (.466, .041), (.54, .060), (.58, .063), (.739, .059)), 10)
        g.box("white_table_end_apron", "table_paint", (table_x + sx * .922, table_y, .673), (.06, .68, .148))
    for sy in (-1, 1):
        g.box("white_long_table_apron", "table_paint", (table_x, table_y + sy * .342, .673), (1.875, .063, .148))
    for station in TABLE_CHAIRS:
        bentwood_chair(g, *station)
    block(g, "banquette_timber_base", "dark_wood", 6.76, WIDTH - .091, .314, 3.86, 0, .388)
    for a, b in ((.33, 1.44), (1.449, 2.63), (2.639, 3.84)):
        block(g, "orange_banquette_seat", "orange", 6.68, WIDTH - .08, a, b, .388, .486)
        block(g, "orange_banquette_back", "orange_back", 7.091, WIDTH - .034, a, b, .454, .83)
    for y in (1.01, 2.52):
        g.box("window_table_top", "table_oak", (6.19, y, .746), (.716, .963, .048))
        turned(g, "cast_table_pedestals", "iron", 6.19, y, ((0, .198), (.029, .198), (.101, .057), (.722, .049)), 10)
        bentwood_chair(g, 5.54, y, math.pi / 2)


def wall_frames_and_lighting(g):
    frames = ((3.87, 1.83, .35, .28), (3.78, 1.42, .21, .29), (4.006, 1.42, .21, .29),
              (4.57, 2.20, .52, .66), (4.54, 1.71, .45, .33), (4.54, 1.28, .47, .32),
              (5.13, 2.36, .61, .41), (4.94, 1.88, .23, .34), (5.31, 1.83, .37, .51),
              (5.22, 1.25, .46, .30), (6.20, 2.13, .72, .83))
    for i, (x, z, w, h) in enumerate(frames):
        finish = "brass" if i == len(frames) - 1 else ("bar_wood" if i % 3 else "dark_wood")
        g.box("framed_archive_display", finish, (x, DEPTH - .031, z), (w, .049, h))
        paper = "charcoal" if i == len(frames) - 1 else "paper_white"
        g.box("archive_frame_mats", paper, (x, DEPTH - .057, z), (w - .045, .004, h - .045))
        if i == len(frames) - 1:
            continue
        # Abstract ink fields indicate paper placement without copying archive prints.
        colors = ("paper", "aged_red", "charcoal")
        g.box("archive_ink_fields", colors[i % 3], (x, DEPTH - .061, z + .029), (w * .62, .004, h * .53))
        g.box("archive_caption_fields", "paper", (x, DEPTH - .061, z - .29 * h), (w * .54, .004, .028))
    x, z, _, _ = frames[-1]
    # An original silhouette follows the framed top-hatted mascot in the venue photograph.
    for family, finish, centre_x, centre_z, rx, rz, depth in (
        ("portrait_suit", "soot", x, z - .238, .228, .133, -.060),
        ("portrait_head", "ochre_variation", x + .004, z - .041, .152, .133, -.063),
        ("portrait_muzzle", "paper", x - .107, z - .061, .073, .052, -.066),
        ("portrait_eye", "soot", x - .040, z - .007, .020, .018, -.069),
    ):
        profile = [(centre_x + rx * math.cos(k * math.tau / 16), centre_z - rz * math.sin(k * math.tau / 16))
                   for k in range(16)]
        connect_rings(g, family, finish, [[(u, y, v) for u, v in profile] for y in (DEPTH + depth - .003, DEPTH + depth)])
    block(g, "portrait_hat_crown", "soot", x - .094, x + .120, DEPTH - .071, DEPTH - .065, z + .073, z + .236)
    block(g, "portrait_hat_brim", "soot", x - .171, x + .180, DEPTH - .070, DEPTH - .064, z + .064, z + .105)
    for x, y in ((4.99, 4.49), (5.47, 1.58)):
        g.tube("bronze_chandelier_stems", "brass", (x, y, 2.85), (x, y, HEIGHT), .018)
        turned(g, "chandelier_centre", "brass", x, y, ((2.827, .034), (2.894, .088), (2.994, .045), (3.053, .025)))
        for k in range(6):
            a = k * math.tau / 6
            curve = [(x + r * math.cos(a), y + r * math.sin(a), z)
                     for r, z in ((.047, 2.91), (.15, 2.842), (.272, 2.82), (.36, 2.899), (.375, 2.986))]
            pipe(g, "chandelier_scroll_arms", "brass", curve, .012, (-math.sin(a), math.cos(a), 0))
            px, py, _ = curve[-1]
            turned(g, "chandelier_lamps", "lamp", px, py, ((2.98, .021), (3.065, .016), (3.104, .008)), 6)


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
    counts = {}

    def cast(origin, direction, family, distance):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector(origin), Vector(direction), distance=distance)
        assert hit and obj.name.startswith(PREFIX + family), (origin, obj.name if hit else None)
        counts[family] = counts.get(family, 0) + 1
        return point

    for x in (.22, 2.03, 4.33, 6.53):
        for y in (.10, 1.15, 3.03, 5.51):
            assert abs(cast((x, y, .027), (0, 0, -1), "staggered_oak_boards", .05).z) < .002
    for x, y, _ in TABLE_CHAIRS:
        cast((x, y, .574), (0, 0, -1), "orange_chair_cushion", .13)
    for x in (.54, 1.22, 1.92):
        cast((x, 4.22, .83), (0, 0, -1), "round_stool_seat", .15)
    for y in (.88, 1.80, 3.27):
        cast((6.93, y, .53), (0, 0, -1), "orange_banquette_seat", .12)
    for a, b in LATERAL_WINDOWS:
        cast((WIDTH - .24, (a + b) / 2, 1.37), (1, 0, 0), "glazed_sash", .35)
    cast((3.03, DEPTH - .23, 2.12), (0, 1, 0), "glazed_sash", .35)
    cast((FIREPLACE_CENTRE, DEPTH - .47, .55), (0, 1, 0), "arch_backing", .42)
    cast((FIREPLACE_CENTRE, DEPTH - .46, .876), (0, 1, 0), "fireplace_arch_tiles", .31)
    cast((.78, 4.9, 1.20), (0, 0, -1), "polished_bar_top", .20)
    for y in (.43, 1.53, 2.91, 3.98, 4.48):
        hit, *_ = scene.ray_cast(graph, Vector((2.53, y, .86)), Vector((1, 0, 0)), distance=.66)
        assert not hit, ("clear route past seating", y)
    for x in (1.19, 3.76, 6.75):
        cast((x, 2.45, 3.17), (0, 0, 1), "painted_ceiling", .34)
    triangles = sum(len(face.vertices) - 2 for obj in objects for face in obj.data.polygons)
    assert triangles < 18000, triangles
    assert all(obj.type == "MESH" and obj.data.uv_layers and obj.name.startswith(PREFIX) for obj in objects)
    for obj in sorted(objects, key=lambda item: item.name):
        for face in obj.data.polygons:
            assert face.area > 1e-9, (obj.name, face.index, face.area)
    materials = {material for obj in objects for material in obj.data.materials}
    assert not any(node.type == "TEX_IMAGE" for material in materials for node in material.node_tree.nodes)
    return {"estimatedRoomExtentM": [WIDTH, DEPTH, HEIGHT], "raysByConstruction": counts,
            "clearRouteProbes": 5, "triangles": triangles, "publishedSourceImages": 0}


def camera_record(preset):
    eye, aim, fov = preset
    return {"position": [eye[0], eye[2], -eye[1]], "target": [aim[0], aim[2], -aim[1]], "fov": fov}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    assert all(sha(ROOT / ref["path"]) == ref["sha256"] for ref in SOURCES)
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, "GIV First Floor Beaver’s Retreat"
    scene.collection.children.link(collection)
    g = RoomGeometry(collection, PREFIX)
    finishes(g)
    shell(g)
    fireplace(g)
    bar(g)
    seating(g)
    wall_frames_and_lighting(g)
    objects = g.finish()
    round_shapes = ("bentwood_", "chandelier_", "orange_chair_cushion", "round_stool_seat", "white_turned_table_legs")
    for obj in objects:
        if obj.name.removeprefix(PREFIX).startswith(round_shapes):
            for face in obj.data.polygons:
                face.use_smooth = True
            obj.data.set_sharp_from_angle(angle=math.radians(73))
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    view = camera_record(MAIN_VIEW)
    space = {"code": "GIV", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION,
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE},
             "interiorView": view, "gallery": VIEW_NAME, "scope": SCOPE}
    write(OUT / "audit.json", {
        "version": 304, "building": "GIV", "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "space": space, "scope": SCOPE, "sources": SOURCES,
        "sourceHashes": {ref["path"]: ref["sha256"] for ref in SOURCES},
        "gallerySuggestions": [{"code": "GIV", "name": VIEW_NAME, "label": LABEL, "view": view}],
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "fit": fit, "triangles": fit["triangles"],
    })
    print("GEORGE_IV_UPSTAIRS_COMPONENT", len(objects), fit["triangles"], sha(COMPONENT), flush=True)


def render_views(scene):
    camera = bpy.data.objects.new(PREFIX + "review_camera", bpy.data.cameras.new(PREFIX + "review_camera"))
    scene.collection.objects.link(camera)
    camera.data.sensor_fit, scene.camera = "VERTICAL", camera
    scene.world = bpy.data.worlds.new(PREFIX + "review_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs[0].default_value, background.inputs[1].default_value = (.83, .89, .98, 1), .80
    for name, position, target, power, size, color in (
        ("window_fill", (7.98, 2.18, 2.18), (4.08, 3.44, .97), 715, 2.95, (.83, .91, 1)),
        ("wall_fill", (4.78, 2.03, 2.74), (4.2, 5.7, 1.24), 240, 2.35, (1, .86, .73)),
        ("back_sash_fill", (3.01, 6.90, 2.11), (3.01, 4.8, 1.42), 280, 1.20, (.94, .95, 1)),
    ):
        lamp_data = bpy.data.lights.new(PREFIX + name, "AREA")
        lamp_data.energy, lamp_data.size, lamp_data.color = power, size, color
        lamp = bpy.data.objects.new(lamp_data.name, lamp_data)
        scene.collection.objects.link(lamp)
        lamp.location = position
        lamp.rotation_euler = (Vector(target) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 14, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 1024, 744
    scene.view_settings.view_transform = "AgX"
    views = {}
    for name, (eye, target, fov) in ((VIEW_NAME, MAIN_VIEW), ("giv-beavers-retreat-window-seating", WINDOW_VIEW)):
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
    assert all(sha(ROOT / path) == checksum for path, checksum in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(bpy.data.objects) == set(scene.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit["newMaterialGraphs"]
    fit = verify_fit()
    assert fit == audit["fit"]
    views = render_views(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {"status": "passed-independent-native-room", "freshBlenderProcess": True,
          "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views})


if __name__ == "__main__":
    build()

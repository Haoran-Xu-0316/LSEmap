"""Reconstruct the photographed ground-floor corner of the George IV pub."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_george_iv_beavers_retreat304 import turned
from build_george_iv_frontage304 import Elevation, opening_outline, short_inscription
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v304-verified/LSE_campus_detailed_v304.blend"
BASE_SHA = "c79eeabecb35e562fa61dff2c531a9b2497efb8bf06fbd224fd96ec17b5a4551"
OUT = ROOT / "result/blender/george-iv-ground-bar305"
COMPONENT = OUT / "component.blend"
COLLECTION = "GIV_GROUND_BAR305_study"
SCENE, PREFIX = "ROOM305_GIV_GROUND_BAR", "GIV305_GROUND_"
SPACE_ID, VIEW_NAME = "giv-ground-bar", "giv-ground-bar-interior"
LABEL = "首层George IV酒吧"
SCOPE = ("按LSE2024/25餐饮年报的翻修后实拍重建首层街角顾客区，含木框拱窗、扇形门楣、"
         "芥末色卡座、木桶桌、圆柱及弧形吧台。尺寸、方位和遮挡处布局据照片估算，"
         "范围限于可辨的酒吧一角。")
SOURCES = (
    {"path": "data/collections/george-iv-frontage304/catering-annual-report-george-iv.jpg",
     "url": "https://info.lse.ac.uk/staff/divisions/residential-and-catering-services/assets/documents/residential-and-catering-services-annual-report-2025.pdf#page=11",
     "datePublished": "2025", "captureDate": None,
     "sha256": "e2db7a3650f4ab1adef9c53790489edb32b6bed6f052f3fc59d75084da0d5d9d",
     "subject": "Printed page 10, upper-right photograph. Ground-floor fenestration, furniture, bar and column after the 2025 refurbishment."},
)
SUPPORTING_SOURCES = (
    {"url": "https://blogs.lse.ac.uk/lsehistory/2025/05/13/tariff-reform-and-cocktails-george-iv-pubs-archive-inspired-artwork/",
     "datePublished": "2025-05-13", "subject": "LSE Library curator confirms the locomotive nameplate behind the bar and archival exhibition."},
    {"url": "https://www.londonpubsgroup.camra.org.uk/viewnode.php?id=99555", "surveyContextDate": "2019-08-21",
     "subject": "Earlier survey corroborates retained curved timber bar, glazed fanlights and column. Its finishes were not used for the 2025 refurbishment."},
    {"url": "https://www.westminster.gov.uk/media/document/all---9-may-to-5-june-2022#page=149",
     "decisionDate": "2022-05-10", "subject": "Proposal to connect 2 Portsmouth Street (21/07689/FULL) withdrawn."},
)

HEIGHT = 3.61
PLAN = ((0, 0), (0, 5.25), (1.62, 7.06), (4.56, 7.06),
        (6.05, 6.70), (8.30, 4.43), (8.30, 0))
OPENINGS = {
    0: ((4.06, 1.47, .77, 2.49, .55, "window"),),
    1: ((1.26, 1.77, .77, 2.45, .63, "window"),),
    2: ((1.43, 2.33, .78, 2.50, .67, "picture"),),
    3: ((.77, 1.16, .056, 2.46, .49, "door"),),
    4: ((.91, 1.37, .78, 2.45, .60, "window"), (2.39, 1.31, .78, 2.45, .60, "window")),
}
MAIN_VIEW = ((2.17, .64, 1.52), (4.01, 6.33, 1.62), 39.0)
COLUMN = (4.72, 3.69)
BARREL = (4.11, 4.47)
STOOLS = ((3.45, 4.58, "mustard"), (3.90, 3.79, "sage"), (4.69, 4.38, "mustard"))
TABLES = ((.98, 2.06), (1.06, 3.69), (2.82, 5.88))
BANQUETTE_STATIONS = tuple(2.063 + .402 * index for index in range(6))

FINISHES = {
    "oak": ((.201, .103, .053), .49), "oak_dark": ((.158, .074, .038), .52),
    "oak_light": ((.243, .128, .064), .51), "wood": ((.105, .046, .024), .39),
    "wood_profile": ((.161, .078, .041), .42), "dark_panel": ((.046, .027, .017), .46),
    "walnut": ((.123, .057, .033), .36), "black_wood": ((.028, .021, .016), .37),
    "plaster": ((.335, .260, .174), .76), "ceiling": ((.293, .231, .162), .74),
    "ceiling_trim": ((.386, .310, .213), .69), "column": ((.072, .049, .040), .38),
    "capital": ((.25, .190, .135), .59), "glass": ((.79, .87, .87), .09),
    "mirror": ((.52, .56, .54), .135), "door_plate": ((.066, .056, .052), .47),
    "sign": ((.819, .705, .460), .51), "glass_letter": ((.548, .357, .126), .47),
    "brass": ((.367, .241, .088), .30), "iron": ((.048, .041, .032), .52),
    "bottle_green": ((.068, .163, .104), .26), "bottle_amber": ((.328, .129, .035), .25),
    "bottle_clear": ((.581, .511, .349), .29), "paper": ((.655, .560, .414), .77),
    "mustard": ((.503, .351, .058), .61), "mustard_shadow": ((.406, .248, .033), .66),
    "sage": ((.176, .235, .159), .64), "barrel": ((.345, .177, .074), .55),
    "barrel_honey": ((.420, .236, .106), .48), "lamp": ((.91, .712, .346), .36),
}


def finishes(g):
    for name, (color, roughness) in FINISHES.items():
        material = g.materials.get(name)
        if material is None:
            material = bpy.data.materials.new(PREFIX + name)
            material.use_nodes = True
            g.materials[name] = material
        material.diffuse_color = (*color, 1)
        surface = material.node_tree.nodes["Principled BSDF"].inputs
        surface["Base Color"].default_value, surface["Roughness"].default_value = material.diffuse_color, roughness
    glass = g.materials["glass"]
    glass.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = .97
    glass["webOpacity"], glass["webClosedGlazing"] = .19, True
    for name, metallic in (("mirror", .89), ("brass", .65), ("iron", .38), ("door_plate", .63)):
        g.materials[name].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = metallic
    lamp = g.materials["lamp"].node_tree.nodes["Principled BSDF"].inputs
    lamp["Emission Color"].default_value, lamp["Emission Strength"].default_value = (1, .66, .27, 1), 2.1
    oak = g.materials["oak"].node_tree
    coordinates = oak.nodes.new("ShaderNodeTexCoord")
    stretch = oak.nodes.new("ShaderNodeVectorMath")
    stretch.operation, stretch.inputs[1].default_value = "MULTIPLY", (6, 147, 10)
    grain = oak.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value, grain.inputs["Detail"].default_value = 2.1, 2
    bump = oak.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value, bump.inputs["Strength"].default_value = .0032, .21
    for source, destination in ((coordinates.outputs["Object"], stretch.inputs[0]),
                                (stretch.outputs["Vector"], grain.inputs["Vector"]),
                                (grain.outputs["Fac"], bump.inputs["Height"]),
                                (bump.outputs["Normal"], oak.nodes["Principled BSDF"].inputs["Normal"])):
        oak.links.new(source, destination)


def wall_opening(g, edge, opening):
    centre, width, sill, spring, rise, kind = opening
    radius = width / 2
    left, right = centre - radius, centre + radius
    outer = opening_outline(centre, sill, spring, radius, rise)
    roof_edge = list(reversed(outer[2:]))
    edge.profile(g, "arched_spandrels", "plaster", roof_edge + [(right, HEIGHT), (left, HEIGHT)], -.087, .125)
    edge.box(g, "sill_wall", "dark_panel", left, right, -.095, .126, 0, sill)
    leaf = opening_outline(centre, sill + .065, spring, radius - .058, rise - .05)
    edge.profile(g, "pub_window_glass", "glass", leaf, .005, .016)
    edge.arch(g, "wide_stained_window_arches", "wood", centre, spring, radius - .055, rise - .05, .109, -.146, .031)
    edge.arch(g, "beaded_window_arches", "wood_profile", centre, spring, radius - .066, rise - .06, .028, -.163, -.139)
    for x in (left + .022, right - .022):
        edge.box(g, "timber_jambs", "wood", x - .056, x + .056, -.154, .026, sill, spring)
    for z in (sill + .067, 1.28 if kind == "door" else 1.375, spring):
        edge.box(g, "window_transoms", "wood", left + .03, right - .03, -.095, .036, z - .029, z + .032)
    if kind == "door":
        edge.box(g, "glazed_door_division", "wood", centre - .04, centre + .04, -.105, .044, sill, spring)
        for sign in (-1, 1):
            g.tube("brass_pull_handles", "brass", edge.world(centre + sign * .088, -.138, 1.02),
                   edge.world(centre + sign * .088, -.138, 1.22), .018)
        for index in range(1, 8):
            angle = index * math.pi / 8
            g.tube("radial_door_fanlight", "wood", edge.world(centre, -.061, spring + .008),
                   edge.world(centre + (radius - .063) * math.cos(angle), -.061,
                              spring + (rise - .065) * math.sin(angle)), .021)
    else:
        for factor in (-.60, .60):
            x = centre + (radius - .059) * factor
            head = spring + (rise - .055) * math.sqrt(1 - factor ** 2)
            edge.box(g, "window_mullions", "wood", x - .027, x + .027, -.082, .043, sill, head)
        edge.box(g, "deep_timber_sills", "wood_profile", left - .036, right + .036, -.213, .037, sill - .031, sill + .022)
    if kind == "picture":
        short_inscription(g, edge, "pub_window_lettering", "GEORGE IV", .119, centre, 2.06, .024, "glass_letter")


def shell(g):
    g.prism("floor_substrate", "oak_dark", PLAN, -.106, .085)
    edges = [Elevation(a, b) for a, b in zip(PLAN, PLAN[1:] + PLAN[:1])]
    floor_colors = ("oak", "oak", "oak_dark", "oak", "oak_light")
    rows = 43
    for row in range(rows):
        lower, upper = 7.06 * row / rows, 7.06 * (row + 1) / rows
        spans = []
        for y in (lower + .001, upper - .001):
            intersections = [a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])
                             for a, b in zip(PLAN, PLAN[1:] + PLAN[:1]) if min(a[1], b[1]) < y < max(a[1], b[1])]
            spans.append((min(intersections), max(intersections)))
        left, right = max(a for a, _ in spans), min(b for _, b in spans)
        cuts = (left, *(seam + (row % 4) * .24 for seam in (1.62, 3.79, 5.62)
                        if left + .05 < seam + (row % 4) * .24 < right - .05), right)
        for index, (a, b) in enumerate(zip(cuts, cuts[1:])):
            g.box("jointed_oak_floor", floor_colors[(row * 3 + index) % len(floor_colors)],
                  ((a + b) / 2, (lower + upper) / 2, -.0105), (b - a - .002, upper - lower - .002, .021))
    g.prism("plaster_ceiling", "ceiling", PLAN, HEIGHT, .105)
    for i, edge in enumerate(edges):
        cursor = 0
        for opening in OPENINGS.get(i, ()):
            centre, width, *_ = opening
            edge.box(g, "timber_lower_wall", "dark_panel", cursor, centre - width / 2, -.096, .134, 0, .95)
            edge.box(g, "wall_piers", "plaster", cursor, centre - width / 2, -.085, .134, .95, HEIGHT)
            wall_opening(g, edge, opening)
            cursor = centre + width / 2
        edge.box(g, "timber_lower_wall", "dark_panel", cursor, edge.length, -.096, .134, 0, .95)
        edge.box(g, "wall_piers", "plaster", cursor, edge.length, -.085, .134, .95, HEIGHT)
        for low, high, depth in ((3.42, 3.46, .154), (3.46, 3.52, .125), (3.52, 3.59, .182)):
            edge.box(g, "layered_ceiling_cornice", "ceiling_trim", .014, edge.length - .014, -depth, -.071, low, high)
    for x in (.79, 1.95, 3.11, 4.27, 5.43, 6.59, 7.75):
        for y in (.96, 2.13, 3.30, 4.47, 5.64, 6.81):
            if (x < 1.92 and y > 4.5) or (x > 4.6 and y > 6.1) or (x > 6.0 and y > 4.46):
                continue
            outline = [(x + .46 * math.cos(n * math.tau / 6), y + .46 * math.sin(n * math.tau / 6)) for n in range(6)]
            g.prism("shallow_ceiling_coffers", "ceiling_trim", outline, HEIGHT - .025, .022)
            outline = [(x + .414 * math.cos(n * math.tau / 6), y + .414 * math.sin(n * math.tau / 6)) for n in range(6)]
            g.prism("ceiling_coffer_insets", "ceiling", outline, HEIGHT - .030, .012)
    x, y = COLUMN
    turned(g, "granite_column", "column", x, y, ((.02, .215), (.16, .215), (.28, .184), (.53, .159),
           (2.85, .151), (3.16, .146), (3.20, .172)), 16)
    turned(g, "column_capital", "capital", x, y, ((3.184, .173), (3.219, .195), (3.264, .187), (3.377, .248),
           (3.428, .27), (3.487, .27), (3.508, .226)), 16)
    g.box("capital_top_block", "capital", (x, y, 3.54), (.48, .48, .112))


def bar(g):
    front = ((5.80, .68), (5.80, 3.90), (5.84, 4.16), (5.98, 4.38), (6.22, 4.52),
             (6.49, 4.56), (7.98, 4.56), (7.98, 3.99), (6.52, 3.99), (6.52, .68))
    top = ((5.71, .62), (5.71, 3.91), (5.76, 4.20), (5.92, 4.45), (6.19, 4.61),
           (6.49, 4.66), (8.04, 4.66), (8.04, 3.92), (6.61, 3.92), (6.61, .62))
    g.prism("curved_bar_body", "dark_panel", front, .036, 1.015)
    g.prism("polished_bar_top", "walnut", top, 1.051, .068)
    g.prism("rounded_bar_top_bead", "wood_profile", top, 1.021, .030)
    for a, b in zip(front[:6], front[1:7]):
        axis = Vector(b) - Vector(a)
        width = axis.length
        normal = Vector((-axis.y, axis.x)).normalized()
        for index in range(max(2, round(width / .105))):
            point = Vector(a).lerp(Vector(b), (index + .5) / max(2, round(width / .105))) + .012 * normal
            g.box("bar_tongue_and_groove", "black_wood", (*point, .554),
                  (.071, .035, .873), math.atan2(axis.y, axis.x))
    for a, b in zip(top[:6], top[1:7]):
        g.tube("brass_bar_footrail", "brass", (*a, .18), (*b, .18), .019)

    back = Elevation((7.82, 4.80), (5.92, 5.26))
    back.box(g, "backbar_frame", "wood", .035, 1.94, -.049, .070, .72, 2.49)
    back.box(g, "backbar_mirror", "mirror", .117, 1.855, .072, .085, 1.142, 2.344)
    for x in (.112, .710, 1.286, 1.853):
        back.box(g, "backbar_mullions", "wood_profile", x - .027, x + .027, .086, .167, .91, 2.425)
    for z in (1.13, 1.57, 1.99, 2.43):
        back.box(g, "backbar_shelves", "wood", .065, 1.894, .072, .328, z - .027, z)
    back.arch(g, "arched_gantry_crown", "wood_profile", .990, 2.49, .81, .39, .081, .034, .182)
    back.box(g, "railway_nameplate", "door_plate", .19, 1.79, .125, .197, 2.83, 3.039)
    back.box(g, "railway_nameplate_inner_edge", "iron", .216, 1.764, .197, .206, 2.854, 3.014)
    short_inscription(g, back, "railway_nameplate_lettering", "LONDON SCHOOL OF ECONOMICS", .069, .99, 2.934, .208, "sign")
    bottle_colors = ("bottle_amber", "bottle_green", "bottle_clear", "bottle_amber", "bottle_green")
    for index, z in enumerate((1.13, 1.57, 1.99)):
        for number, x in enumerate((.267, .438, .602, .836, 1.012, 1.235, 1.475, 1.654)):
            p = back.world(x, .204, z)
            height = (.209, .251, .178, .217)[(number + index * 3) % 4]
            turned(g, "backbar_bottles", bottle_colors[(number + index) % len(bottle_colors)], p.x, p.y,
                   ((z, .037), (z + height * .65, .039), (z + height * .77, .020), (z + height, .017)))
    for y in (2.88, 3.12, 3.36, 3.60):
        g.tube("counter_beer_pump_columns", "brass", (6.087, y, 1.118), (6.087, y, 1.438), .031)
        g.tube("counter_beer_pump_spouts", "brass", (6.087, y, 1.408), (5.975, y, 1.408), .016)
        g.box("counter_beer_pump_badges", "paper", (6.006, y, 1.505), (.041, .081, .115))


def furniture(g):
    g.box("window_banquette_base", "dark_panel", (3.07, 6.72, .201), (2.42, .585, .402))
    for x in BANQUETTE_STATIONS:
        g.box("mustard_banquette_seat", "mustard", (x, 6.62, .459), (.388, .572, .123))
        g.box("mustard_banquette_back", "mustard_shadow", (x, 6.892, .676), (.392, .139, .467))
        g.box("mustard_banquette_back_highlight", "mustard", (x, 6.819, .678), (.375, .024, .448))
    for x, y in TABLES:
        g.box("polished_table_tops", "walnut", (x, y, .753), (.849, .711, .066))
        turned(g, "cast_table_pedestals", "iron", x, y, ((.01, .252), (.039, .252), (.105, .053), (.720, .049)), 12)
        for side in (-1, 1):
            u, v = x + .13, y + side * .621
            g.box("low_chair_seats", "black_wood", (u, v, .448), (.423, .393, .066))
            for dx in (-.16, .16):
                for dy in (-.146, .146):
                    g.tube("low_chair_legs", "wood", (u + dx * 1.1, v + dy * 1.13, .008),
                           (u + dx, v + dy, .454), .019)
                g.tube("low_chair_back_posts", "wood", (u + dx, v + side * .151, .422),
                       (u + dx, v + side * .193, .838), .020)
            g.box("low_chair_curved_back_rail", "wood_profile", (u, v + side * .192, .822), (.349, .054, .081))
    x, y = BARREL
    turned(g, "barrel_staves", "barrel", x, y, ((0, .306), (.138, .339), (.405, .389), (.71, .359), (1.024, .306)), 24)
    for z, r in ((.149, .347), (.371, .390), (.755, .359), (.926, .329)):
        turned(g, "dark_barrel_bands", "iron", x, y, ((z, r+.007), (z+.028, r+.003)), 24)
    turned(g, "barrel_table_lip", "barrel_honey", x, y, ((1.009, .475), (1.042, .507), (1.071, .505), (1.083, .469)), 24)
    for x, y, color in STOOLS:
        turned(g, "upholstered_stool_cushions", color, x, y, ((.739, .158), (.761, .185), (.800, .180), (.812, .163)), 14)
        for n in range(4):
            angle = math.pi / 4 + n * math.pi / 2
            dx, dy = math.cos(angle), math.sin(angle)
            g.tube("turned_stool_legs", "wood", (x + .176 * dx, y + .176 * dy, .006),
                   (x + .119 * dx, y + .119 * dy, .751), .024)
        turned(g, "stool_stretcher_hubs", "wood_profile", x, y, ((.268, .139), (.296, .139)), 12)


def pendants(g):
    for x, y in ((1.31, 5.60), (3.13, 6.28), (5.36, 5.74), (7.02, 4.90)):
        g.tube("pendant_drop", "brass", (x, y, 2.984), (x, y, HEIGHT), .013)
        turned(g, "pendant_caps", "brass", x, y, ((2.953, .093), (2.980, .091), (3.022, .047)), 6)
        turned(g, "warm_lantern_diffuser", "lamp", x, y, ((2.770, .069), (2.812, .082), (2.953, .079)), 6)
        turned(g, "pendant_bottom_rings", "brass", x, y, ((2.748, .063), (2.768, .085), (2.782, .085)), 6)
        for angle in (n * math.tau / 6 for n in range(6)):
            dx, dy = .084 * math.cos(angle), .084 * math.sin(angle)
            g.tube("pendant_glazing_bars", "brass", (x + dx, y + dy, 2.775), (x + dx, y + dy, 2.955), .008)


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene = activate()
    objects = set(bpy.data.collections[COLLECTION].objects)
    assert objects and objects == set(scene.objects)
    assert all(obj.name.startswith(PREFIX) and obj.type == "MESH" and obj.data.uv_layers for obj in objects)
    materials = {mat for obj in objects for mat in obj.data.materials}
    assert not any(node.type == "TEX_IMAGE" for mat in materials for node in mat.node_tree.nodes)
    assert all(face.area > 1e-9 for obj in objects for face in obj.data.polygons)
    graph = bpy.context.evaluated_depsgraph_get()
    checks = {}

    def cast(origin, direction, family, distance):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector(origin), Vector(direction), distance=distance)
        assert hit and obj.name.startswith(PREFIX + family), (family, tuple(origin), obj.name if hit else None)
        checks[family] = checks.get(family, 0) + 1
        return point

    for edge_index, openings in OPENINGS.items():
        edge = Elevation(PLAN[edge_index], PLAN[edge_index+1])
        for centre, width, _, spring, rise, _ in openings:
            x = centre + .118 * width
            cast(edge.world(x, -.252, spring + .43 * rise), edge.outward, "pub_window_glass", .32)
    for x, y in ((2.31, 1.77), (2.26, 3.49), (3.14, 4.97), (4.60, 5.29), (5.22, 2.59)):
        assert abs(cast((x, y, .31), (0, 0, -1), "jointed_oak_floor", .38).z) < .002
    for x in BANQUETTE_STATIONS:
        cast((x, 6.54, .72), (0, 0, -1), "mustard_banquette_seat", .27)
    cast((*BARREL, 1.39), (0, 0, -1), "barrel_table_lip", .40)
    cast((6.13, 3.25, 1.32), (0, 0, -1), "polished_bar_top", .33)
    cast((COLUMN[0] - .45, COLUMN[1], 1.85), (1, 0, 0), "granite_column", .64)
    for y in (1.50, 2.28, 3.05, 4.93, 5.32):
        hit, *_ = scene.ray_cast(graph, Vector((2.40, y, .91)), Vector((1, 0, 0)), distance=.64)
        assert not hit, ("clear photographed visitor aisle", y)
    triangles = sum(len(face.vertices) - 2 for obj in objects for face in obj.data.polygons)
    assert triangles < 21000, triangles
    return {"estimatedSampleExtentM": [8.30, 7.06, HEIGHT], "raysByFeature": checks, "clearAisleProbes": 5,
            "triangles": triangles, "sourceImagesUsedAsTextures": 0}


def camera_record():
    eye, target, fov = MAIN_VIEW
    return {"position": [eye[0], eye[2], -eye[1]], "target": [target[0], target[2], -target[1]], "fov": fov}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    assert all(sha(ROOT / source["path"]) == source["sha256"] for source in SOURCES)
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, "GIV Ground Floor Main Bar"
    scene.collection.children.link(collection)
    bpy.context.window.scene = scene
    geometry = RoomGeometry(collection, PREFIX)
    finishes(geometry)
    shell(geometry)
    bar(geometry)
    furniture(geometry)
    pendants(geometry)
    objects = geometry.finish()
    for obj in objects:
        if obj.name.removeprefix(PREFIX).startswith(("granite_column", "column_capital", "barrel_", "upholstered_", "backbar_bottles")):
            for face in obj.data.polygons:
                face.use_smooth = True
            obj.data.set_sharp_from_angle(angle=math.radians(52))
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    view = camera_record()
    space = {"code": "GIV", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION,
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE},
             "interiorView": view, "gallery": VIEW_NAME, "scope": SCOPE}
    write(OUT / "audit.json", {
        "version": 305, "building": "GIV", "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "space": space, "scope": SCOPE, "sources": SOURCES, "supportingSources": SUPPORTING_SOURCES,
        "sourceHashes": {source["path"]: source["sha256"] for source in SOURCES},
        "referenceView": {"source": SOURCES[0]["path"], "pixelBounds": [410, 677, 1005, 945],
                          "method": "Estimated camera aligned to wide window, right fanlight, central column and barrel."},
        "gallerySuggestions": [{"code": "GIV", "name": VIEW_NAME, "label": LABEL, "view": view}],
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "fit": fit, "triangles": fit["triangles"],
        "limitations": ["Detached interpretation of the photographed ground-floor corner. Dimensions, hidden edges and camera are estimated.",
                        "Upstairs lounge, service rooms, 2 Portsmouth Street and original photographs are outside the geometry."],
    })
    print("GEORGE_IV_GROUND_COMPONENT", len(objects), fit["triangles"], sha(COMPONENT), flush=True)


def render_view(scene):
    eye, target, fov = MAIN_VIEW
    camera = bpy.data.objects.new("Reference camera", bpy.data.cameras.new("Reference camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = eye
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.sensor_fit, camera.data.angle_y = "VERTICAL", math.radians(fov)
    world = bpy.data.worlds.new("Cloudy street daylight")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (.84, .91, 1, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = .79
    scene.world = world
    for name, position, point, power, size, color in (
        ("street window daylight", (3.9, 8.97, 2.87), (3.37, 4.43, 1.02), 1210, 4.2, (.90, .95, 1)),
        ("left warm interior fill", (2.59, 2.43, 3.06), (1.85, 4.58, .94), 123, 2.8, (1, .875, .73)),
        ("bar warm interior fill", (6.02, 3.09, 2.83), (6.15, 4.44, 1.14), 114, 1.88, (1, .817, .54)),
        ("left street reflection", (-1.88, 5.31, 2.50), (2.23, 4.71, 1.12), 454, 3.12, (.93, .97, 1)),
    ):
        lamp_data = bpy.data.lights.new(name, "AREA")
        lamp_data.energy, lamp_data.size, lamp_data.color = power, size, color
        lamp = bpy.data.objects.new(name, lamp_data)
        scene.collection.objects.link(lamp)
        lamp.location = position
        lamp.rotation_euler = (Vector(point) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 17, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 1200, 600
    scene.view_settings.view_transform = "AgX"
    path = OUT / (VIEW_NAME + ".png")
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return {str(path.relative_to(ROOT)): sha(path)}


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == audit["baselineSha256"] == BASE_SHA and sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(bpy.data.objects) == set(scene.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit["newMaterialGraphs"]
    fit = verify_fit()
    assert fit == audit["fit"]
    views = render_view(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {"status": "passed-independent-native-room", "freshBlenderProcess": True,
          "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views})


if __name__ == "__main__":
    build()

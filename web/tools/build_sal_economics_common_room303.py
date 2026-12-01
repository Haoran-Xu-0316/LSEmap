"""Photographed lounge and tea point in the SAL.LG.05B undergraduate common room."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v302-verified/LSE_campus_detailed_v302.blend"
BASE_SHA = "04369d48d96cd6348a3f90b0285ee57d4a5f364c0c13ddd91db7d83c9dffef23"
OUT = ROOT / "result/blender/sal-economics-common-room303"
COMPONENT = OUT / "component.blend"
SOURCE = ROOT / "data/collections/sal-economics-common-room303/sources.json"
COLLECTION, SCENE, PREFIX = "SAL_LG05B_ROOM303_study", "ROOM303_SAL_LG05B", "SAL303_"
ROOM_CODE, SPACE_ID = "SAL.LG.05B", "sal-lg05b"
GALLERY = "sal-lg05b-common-room-interior"
LABEL = "经济系本科生休息室"
SCOPE = ("根据LSE地产部2025年10月与2026年1月同房号资料，重建SAL.LG.05B的沿窗座席、"
         "弧形组合沙发和茶水柜。房间于2025年10月完工。"
         "模型覆盖实拍可辨区域，尺寸与茶水柜相对位置按照片及前期方案估算。")
WIDTH, LENGTH, CEILING = 5.84, 10.20, 2.69
WINDOWS = (1.35, 3.15, 4.95, 6.75)
WINDOW_WIDTH = 1.31
CRESCENT = (3.67, 2.75)
MODULE_STARTS = tuple(math.radians(-113 + 37 * i) for i in range(7))
LOUNGE_VIEW = ((5.27, .62, 1.57), (2.25, 3.82, 1.12), 61)
TEA_VIEW = ((3.62, 7.25, 1.62), (3.71, 9.86, 1.1), 49)
FINISHES = {
    "plaster": ((.76, .70, .60), .85), "peach": ((.70, .43, .28), .83),
    "cream": ((.74, .72, .64), .76), "black": ((.024, .022, .021), .64),
    "glass": ((.18, .26, .31), .16), "exterior": ((.27, .35, .40), .78),
    "metal": ((.39, .41, .40), .33), "carpet": ((.139, .177, .084), .96),
    "oak": ((.55, .40, .252), .74), "oak_light": ((.61, .46, .31), .74),
    "oak_dark": ((.49, .346, .216), .74), "sage": ((.44, .50, .27), .88),
    "sage_base": ((.32, .365, .19), .86), "olive": ((.215, .234, .129), .87),
    "orange": ((.66, .235, .047), .87), "sand": ((.60, .377, .235), .86),
    "leaf": ((.105, .16, .066), .87), "white": ((.77, .75, .69), .55),
    "cabinet": ((.089, .125, .088), .65), "opal": ((.87, .85, .78), .49),
    "shade": ((.075, .075, .068), .46), "grid": ((.58, .56, .51), .57),
}


def evidence():
    manifest = read(SOURCE)
    assert manifest["roomCode"] == ROOM_CODE
    for row in manifest["evidence"]:
        assert sha(ROOT / row["path"]) == row["sha256"], row["path"]
    return manifest["evidence"] + [{"path": str(SOURCE.relative_to(ROOT)), "sha256": sha(SOURCE),
                                     "url": manifest["evidence"][0]["url"], "subject": "Source cross-check and scope"}]


def finishes(g):
    for key, (color, roughness) in FINISHES.items():
        old = g.materials.get(key)
        if old is not None:
            bpy.data.materials.remove(old)
        mat = bpy.data.materials.new(PREFIX + key)
        mat.use_nodes = True
        mat.diffuse_color = (*color, 1)
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if key == "glass":
            mat["webOpacity"] = .30
            shader.inputs["Transmission Weight"].default_value = .66
        elif key == "metal":
            shader.inputs["Metallic"].default_value = .58
        elif key == "opal":
            shader.inputs["Emission Color"].default_value = (.9, .83, .70, 1)
            shader.inputs["Emission Strength"].default_value = .64
        g.materials[key] = mat


def box(g, family, mat, x0, x1, y0, y1, z0, z1):
    g.box(family, mat, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def disc(g, family, mat, x, y, z, radius, height, segments=20):
    g.prism(family, mat, [(x + radius * math.cos(i * math.tau / segments),
                            y + radius * math.sin(i * math.tau / segments)) for i in range(segments)], z, height)


def rounded_outline(width, depth, radius):
    outline = []
    for sx, sy, angle in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        cx, cy = (width / 2 - radius) * sx, (depth / 2 - radius) * sy
        for i in range(4):
            a = math.radians(angle + i * 30)
            outline.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return outline


def loft(g, family, mat, layers):
    count = len(layers[0])
    face = [tuple(reversed(range(count)))]
    for level in range(len(layers) - 1):
        a, b = level * count, (level + 1) * count
        face.extend((a + i, a + (i + 1) % count, b + (i + 1) % count, b + i) for i in range(count))
    face.append(tuple(range((len(layers) - 1) * count, len(layers) * count)))
    g.add(family, mat, [vertex for ring in layers for vertex in ring], face)


def upholstery(g, family, mat, center, size, angle=0, tilt=0, radius=.045):
    width, depth, height = size
    radius = min(radius, width * .37, depth * .37)
    outline = rounded_outline(width, depth, radius)
    pivot = Vector(center)
    rotation = Matrix.Rotation(angle, 3, "Z") @ Matrix.Rotation(tilt, 3, "X")
    layers = [[pivot + rotation @ Vector((x * scale, y * scale, height * z)) for x, y in outline]
              for z, scale in ((-.50, .88), (-.29, 1), (.28, 1), (.50, .88))]
    loft(g, family, mat, layers)


def curved_band(g, family, mat, inner, outer, start, end, bottom, top, segments=5):
    cx, cy = CRESCENT
    angles = [start + (end - start) * i / segments for i in range(segments + 1)]
    outline = [(cx + r * math.cos(a), cy + r * math.sin(a))
               for r, sweep in ((outer, angles), (inner, list(reversed(angles)))) for a in sweep]
    g.prism(family, mat, outline, bottom, top - bottom)


def transition(x):
    return 8.53 - .26 * x


def floor(g):
    box(g, "slab", "oak", 0, WIDTH, 0, LENGTH, -.13, -.018)
    g.prism("green_carpet", "carpet", [(0, 0), (WIDTH, 0), (WIDTH, transition(WIDTH)),
                                         (0, transition(0))], -.018, .018)
    # Low-contrast grain direction and joins in the photographed hard floor.
    strip_width = WIDTH / 25
    for i in range(25):
        x0, x1 = strip_width * i, strip_width * (i + 1)
        low, high = transition(x0), transition(x1)
        start = (low + high) / 2
        offsets = [0, .69 + (i % 3) * .18, 1.61 + (i % 3) * .18, 2.48 + (i % 3) * .18]
        cuts = [start + d for d in offsets[1:] if start + d < LENGTH - .12] + [LENGTH]
        for j, end in enumerate(cuts):
            color = ("oak", "oak_light", "oak", "oak_dark", "oak")[(i * 2 + j) % 5]
            g.prism("tea_floor_boards", color, [(x0, low), (x1, high), (x1, end), (x0, end)], -.018, .018)
            low = high = end


def leaf(g, base, tip, width):
    base, tip = Vector(base), Vector(tip)
    axis = tip - base
    cross = axis.cross(Vector((1, 0, 0))).normalized()
    normal = axis.cross(cross).normalized()
    outline = [base, base + axis * .37 - cross * width, tip, base + axis * .52 + cross * width]
    loft(g, "window_foliage", "leaf", [[point + normal * offset for point in outline]
                                       for offset in (-.0014, .0014)])


def windows(g):
    lower, upper, stop = 1.012, 2.39, 8.65
    box(g, "window_wall", "peach", -.245, 0, .012, stop, 0, lower)
    box(g, "window_wall", "peach", -.245, 0, .012, stop, upper, CEILING)
    cursor = .012
    for index, center in enumerate(WINDOWS):
        left, right = center - WINDOW_WIDTH / 2, center + WINDOW_WIDTH / 2
        box(g, "window_wall_piers", "peach", -.245, 0, cursor, left, lower, upper)
        cursor = right
        box(g, "window_sills", "cream", -.243, .125, left - .022, right + .022, .979, 1.027)
        box(g, "window_glazing", "glass", -.167, -.156, left + .027, right - .027, lower + .028, upper - .031)
        for y in (left + .022, center, right - .022):
            box(g, "dark_window_mullions", "black", -.197, -.115, y - .021, y + .021, lower, upper)
        for z in (lower + .022, 1.72, 2.11, upper - .024):
            box(g, "dark_window_transoms", "black", -.197, -.113, left, right, z - .021, z + .021)
        box(g, "window_lightwell", "exterior", -.56, -.53, left, right, lower + .008, upper - .008)
        box(g, "window_boxes", "black", -.078, .084, center - .45, center + .45, 1.027, 1.135)
        for i in range(8):
            y = center + (i - 3.5) * .105
            for side in (-1, 1):
                x = .026 + .093 * math.sin(i * 1.83 + index + side)
                leaf(g, (0, y, 1.107), (x, y + side * .081, 1.23 + (i % 3) * .058), .016)
        if index + 1 < len(WINDOWS):
            y = (center + WINDOWS[index + 1]) / 2
            box(g, "up_down_wall_lights", "black", -.006, .104, y - .132, y + .132, 1.75, 1.88)
    box(g, "window_wall_piers", "peach", -.245, 0, cursor, stop, lower, upper)
    box(g, "window_end_return", "plaster", -.16, 0, stop, LENGTH, 0, CEILING)
    box(g, "lounge_side_wall", "plaster", WIDTH, WIDTH + .12, .86, LENGTH, 0, CEILING)
    box(g, "window_base_trim", "cream", -.001, .024, .012, stop, 0, .077)


def ceiling(g):
    box(g, "suspended_ceiling", "plaster", 0, WIDTH, .50, LENGTH, CEILING, CEILING + .075)
    for i in range(1, 9):
        x = i * .645
        box(g, "ceiling_grid", "grid", x - .011, x + .011, .52, LENGTH, CEILING - .010, CEILING + .001)
    for i in range(1, 15):
        y = .5 + i * .646
        box(g, "ceiling_grid", "grid", 0, WIDTH, y - .009, y + .009, CEILING - .007, CEILING + .001)
    for y in (1.48, 4.67, 7.21):
        disc(g, "round_light_frames", "cream", 3.08, y, CEILING - .038, .287, .042)
        disc(g, "round_light_diffusers", "opal", 3.08, y, CEILING - .041, .261, .011)
    for x, y in ((4.41, 5.36), (4.31, 7.91)):
        disc(g, "painted_columns", "cream", x, y, 0, .102, CEILING)
        for z in (0, CEILING - .063):
            disc(g, "column_collars", "cream", x, y, z, .131, .063)


def crescent(g):
    for index, (start, end) in enumerate(zip(MODULE_STARTS, MODULE_STARTS[1:])):
        curved_band(g, "crescent_plinth", "sage_base", .977, 1.51, start + .003, end - .003, .025, .414)
        curved_band(g, "crescent_seat_modules", "sage", .933, 1.412, start + .009, end - .009, .412, .502)
        curved_band(g, "crescent_back_modules", "sage", 1.36, 1.539, start + .007, end - .007, .442, .895)
        angle = (start + end) / 2
        mat = "orange" if index % 3 != 1 else "sand"
        upholstery(g, "loose_cushions", mat,
                   (CRESCENT[0] + math.cos(angle) * 1.26, CRESCENT[1] + math.sin(angle) * 1.26, .629),
                   (.33, .313, .113), angle + math.pi / 2, .62, .087)


def window_bench(g):
    for i in range(7):
        y = 1.021 + 1.048 * i
        upholstery(g, "window_bench_bases", "olive", (.47, y, .221), (.872, 1.034, .40), radius=.032)
        upholstery(g, "window_bench_backrests", "olive", (.174, y, .693), (.242, 1.032, .449), radius=.03)
        if i in (1, 3, 4, 6):
            color = "orange" if i in (1, 4) else "sand"
            upholstery(g, "window_bench_pillows", color, (.298, y + .169, .568),
                       (.341, .309, .112), math.pi / 2, .58, .08)
        if i in (1, 2, 4, 6):
            g.tube("bench_socket_bezels", "metal", (.900, y + .21, .196), (.916, y + .21, .196), .042)
            g.tube("bench_socket_insets", "black", (.915, y + .21, .196), (.920, y + .21, .196), .031)


def round_table(g, x, y, radius, top):
    disc(g, "table_bases", "black", x, y, 0, radius * .61, .034)
    disc(g, "table_posts", "black", x, y, .027, .046, top - .065, 12)
    disc(g, "round_oak_tables", "oak_light", x, y, top - .035, radius, .035, 24)


def club_chair(g, x, y, angle):
    def local(u, v, z):
        return (x + math.cos(angle) * u - math.sin(angle) * v,
                y + math.sin(angle) * u + math.cos(angle) * v, z)

    upholstery(g, "club_chair_seats", "olive", local(0, 0, .474), (.52, .496, .118), angle, 0, .09)
    upholstery(g, "club_chair_backs", "olive", local(0, .19, .666), (.54, .134, .382), angle, .18, .062)
    for sign in (-1, 1):
        upholstery(g, "club_chair_arms", "olive", local(sign * .236, .021, .611),
                   (.095, .414, .134), angle, 0, .044)
        for fore in (-1, 1):
            g.tube("club_chair_legs", "oak", local(sign * .248, fore * .219, .004),
                   local(sign * .174, fore * .143, .42), .021)


def furniture(g):
    crescent(g)
    window_bench(g)
    for x, y, radius, z in ((3.54, 2.67, .301, .398), (1.367, 2.20, .39, .677),
                            (1.43, 4.61, .403, .684), (1.41, 6.83, .392, .677)):
        round_table(g, x, y, radius, z)
    disc(g, "orange_ottoman", "orange", 3.02, 3.11, 0, .226, .434, 24)
    disc(g, "orange_ottoman_cap", "orange", 3.02, 3.11, .433, .216, .018, 24)
    for x, y, angle in ((2.026, 4.51, -math.pi / 2), (1.73, 5.26, -.18)):
        club_chair(g, x, y, angle)
    disc(g, "arc_lamp_base", "black", 5.49, 2.80, .003, .161, .039)
    segments = [(5.49, 2.80, .034), (5.49, 2.80, 1.34)]
    segments += [(4.70 + .79 * math.cos(t), 2.80, 1.34 + .99 * math.sin(t))
                 for t in (i * math.pi / 16 for i in range(1, 15))]
    for a, b in zip(segments, segments[1:]):
        g.tube("arched_floor_lamp", "black", a, b, .022)
    x, y, head = segments[-1]
    loft(g, "arc_lamp_shade", "shade", [
        [(x + radius * math.cos(i * math.tau / 24), y + radius * math.sin(i * math.tau / 24), head + z)
         for i in range(24)]
        for radius, z in ((.176, -.184), (.171, -.16), (.146, -.066), (.09, .004))])
    disc(g, "arc_lamp_diffuser", "opal", x, y, head - .188, .145, .012)


def tea_point(g):
    x0, x1, y0, y1 = 2.12, 5.25, 9.47, 10.16
    box(g, "tea_alcove", "plaster", x0 - .12, x1 + .29, y1, y1 + .19, 0, CEILING)
    box(g, "tea_alcove", "plaster", x0 - .18, x0 -.067, 9.18, y1, 0, 2.272)
    box(g, "tea_alcove", "plaster", x1 + .15, x1 + .29, 9.16, y1, 0, 2.272)
    box(g, "tea_alcove", "plaster", x0 - .18, x1 + .29, 9.18, y1, 2.265, 2.386)
    for left, right in ((2.13, 2.72), (2.733, 3.30), (4.04, 4.62), (4.633, 5.24)):
        box(g, "green_base_cabinet_doors", "cabinet", left, right, y0 + .042, y0 + .075, .079, .852)
        box(g, "green_base_cabinet_bodies", "cabinet", left + .003, right - .003, y0 + .075,
            y1 - .004, .079, .757)
    box(g, "cabinet_toe_kicks", "black", 2.141, 3.299, y0 + .093, y1, .004, .087)
    box(g, "cabinet_toe_kicks", "black", 4.041, 5.24, y0 + .093, y1, .004, .087)
    sinks = (3.17, 3.776)
    front_edge, back_edge = 9.636, 9.950
    for near, far in ((y0 - .018, front_edge), (back_edge, y1)):
        box(g, "pale_worktop", "white", x0, x1, near, far, .845, .897)
    left = x0
    for x in sinks:
        box(g, "pale_worktop", "white", left, x - .169, front_edge, back_edge, .845, .897)
        left = x + .169
    box(g, "pale_worktop", "white", left, x1, front_edge, back_edge, .845, .897)
    box(g, "pale_backsplash", "white", x0, x1, y1 - .015, y1 + .006, .892, 1.356)
    for x in sinks:
        for near, far in ((front_edge - .020, front_edge + .006), (back_edge - .006, back_edge + .020)):
            box(g, "stainless_sink_rims", "metal", x - .19, x + .19, near, far, .896, .904)
        for a, b in ((x - .19, x - .163), (x + .163, x + .19)):
            box(g, "stainless_sink_rims", "metal", a, b, front_edge + .006, back_edge - .006, .896, .904)
        box(g, "recessed_sink_basins", "metal", x - .166, x + .166, front_edge + .003, back_edge - .003, .763, .778)
        for a, b in ((x - .169, x - .161), (x + .161, x + .169)):
            box(g, "recessed_sink_basins", "metal", a, b, front_edge + .005, back_edge - .005, .775, .897)
        for near, far in ((front_edge, front_edge + .008), (back_edge - .008, back_edge)):
            box(g, "recessed_sink_basins", "metal", x - .161, x + .161, near, far, .775, .897)
        disc(g, "sink_drains", "shade", x, 9.876, .777, .034, .005, 12)
        g.tube("tea_taps", "metal", (x, 9.986, .889), (x, 9.986, 1.235), .016)
        g.tube("tea_taps", "metal", (x, 9.986, 1.235), (x, 9.871, 1.235), .015)
        g.tube("tea_taps", "metal", (x, 9.871, 1.235), (x, 9.871, 1.199), .015)
    for z in (.909, 1.169):
        box(g, "stacked_microwaves", "metal", 4.60, 5.146, 9.66, 10.069, z, z + .251)
        box(g, "microwave_black_doors", "black", 4.618, 5.018, 9.645, 9.677, z + .034, z + .211)
        box(g, "microwave_controllers", "shade", 5.034, 5.115, 9.651, 9.672, z + .032, z + .217)
        g.tube("microwave_pull", "metal", (4.985, 9.636, z + .067), (4.985, 9.636, z + .179), .013)
    for i in range(7):
        box(g, "tea_alcove_oak_lining", "oak", x0 - .08, x0 -.048, 9.481 + i * .073,
            9.516 + i * .073, .024, 2.177)
    for x in (2.77, 4.32):
        disc(g, "tea_alcove_spotlights", "opal", x, 9.63, 2.25, .031, .020, 12)


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def gallery():
    eye, target, fov = LOUNGE_VIEW
    def web(p):
        return [p[0], p[2], -p[1]]
    return {"code": "SAL", "spaceId": SPACE_ID, "name": GALLERY, "label": LABEL,
            "view": {"position": web(eye), "target": web(target), "fov": fov}}


def verify_fit():
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    objects = set(bpy.data.collections[COLLECTION].objects)
    assert objects == set(scene.objects)
    campus = bpy.data.scenes.get("00_CAMPUS_COMPLETE")
    assert campus is None or objects.isdisjoint(campus.objects)
    assert all(obj.type == "MESH" and obj.parent is None and not obj.constraints for obj in objects)

    def probe(origin, direction, family, height=None):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector(origin), Vector(direction), distance=3)
        assert hit and obj.name.startswith(PREFIX + family), (origin, obj.name if hit else None)
        if height is not None:
            assert abs(point.z - height) < .003, (origin, point.z, height)

    for point in ((.37, .17), (2.34, 1.83), (2.21, 3.38), (2.56, 4.9),
                  (4.99, 4.62), (.52, 8.53), (1.79, 9.31), (5.63, 9.33)):
        expected = "green_carpet" if point[1] < transition(point[0]) else "tea_floor_boards"
        probe((*point, .022), (0, 0, -1), expected, 0)
    for y in WINDOWS:
        probe((.33, y + .245, 1.508), (-1, 0, 0), "window_glazing")
    for start, end in zip(MODULE_STARTS, MODULE_STARTS[1:]):
        angle = (start + end) / 2
        point = (CRESCENT[0] + 1.06 * math.cos(angle), CRESCENT[1] + 1.06 * math.sin(angle), .54)
        probe(point, (0, 0, -1), "crescent_seat_modules", .502)
    for x, y, height in ((3.54, 2.67, .398), (1.367, 2.20, .677), (1.43, 4.61, .684), (1.41, 6.83, .677)):
        probe((x, y, height + .04), (0, 0, -1), "round_oak_tables", height)
    for x in (2.30, 2.94, 4.20, 4.75):
        probe((x, 9.35, .46), (0, 1, 0), "green_base_cabinet_doors")
    for x in (3.17, 3.776):
        probe((x, 9.761, 1.02), (0, 0, -1), "recessed_sink_basins", .778)
    probe((4.84, 9.44, 1.3), (0, 1, 0), "microwave_black_doors")
    triangles = sum(len(p.vertices) - 2 for obj in objects for p in obj.data.polygons)
    assert triangles < 15500
    return {"windowBays": len(WINDOWS), "crescentModules": 6, "tables": 4,
            "floorProbes": 8, "cabinetDepthProbes": 4, "sinkBowlProbes": 2, "microwaveStack": 2,
            "triangles": triangles, "objects": len(objects), "addedImages": 0}


def build():
    assert sha(BASE) == BASE_SHA
    assert not COMPONENT.exists()
    OUT.mkdir(parents=True, exist_ok=True)
    sources = evidence()
    scene = bpy.data.scenes.new(SCENE)
    collection = bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, ROOM_CODE
    scene.collection.children.link(collection)
    geometry = RoomGeometry(collection, PREFIX)
    finishes(geometry)
    floor(geometry)
    windows(geometry)
    ceiling(geometry)
    furniture(geometry)
    tea_point(geometry)
    objects = geometry.finish()
    fit = verify_fit()
    view = gallery()
    space = {"code": "SAL", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION,
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE},
             "interiorView": view["view"], "gallery": GALLERY, "scope": SCOPE}
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 303, "building": "SAL", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes": {row["path"]: row["sha256"] for row in sources},
        "sources": sources, "space": space, "gallerySuggestions": [view], "fit": fit,
        "limitations": [
            "Estimated section dimensions and furniture registration follow the handover and completion photographs.",
            "The tea point uses the visible alcove components and approximate location from the preliminary plan.",
            "The precise corridor thresholds, lift, enclosure beyond the view and full layout remain outside the sample.",
            "Publication periods are known. The source documents supply no capture dates.",
        ],
    })
    print("SAL303_COMPONENT_READY", fit, flush=True)


def preview(scene):
    world = bpy.data.worlds.new(PREFIX + "review_daylight")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.72, .78, .88, 1)
    background.inputs["Strength"].default_value = .55
    scene.world = world
    for name, location, target, energy, size, color in (
        ("window_light", (-.12, 3.67, 1.84), (3.58, 3.87, .38), 125, 3.55, (.76, .84, 1)),
        ("window_light_far", (-.10, 6.44, 1.86), (2.86, 6.25, .55), 80, 3.25, (.79, .86, 1)),
        ("ceiling_fill", (3.57, 2.26, 2.56), (2.24, 3.02, 0), 66, 2.69, (1, .91, .76)),
        ("tea_fill", (3.64, 8.46, 2.63), (3.67, 9.8, .94), 92, 2.20, (1, .89, .74)),
    ):
        data = bpy.data.lights.new(PREFIX + name, "AREA")
        data.energy, data.size, data.color = energy, size, color
        light = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(light)
        light.location = location
        light.rotation_euler = (Vector(target) - light.location).to_track_quat("-Z", "Y").to_euler()
    camera = bpy.data.objects.new(PREFIX + "camera", bpy.data.cameras.new(PREFIX + "camera"))
    scene.collection.objects.link(camera)
    camera.data.sensor_fit = "VERTICAL"
    scene.camera = camera
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 1040, 760
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for name, (eye, target, fov) in ((GALLERY, LOUNGE_VIEW), ("sal-lg05b-tea-point", TEA_VIEW)):
        camera.location = eye
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.angle_y = math.radians(fov)
        path = OUT / (name + ".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"]
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(scene.objects) == set(bpy.data.objects)
    assert not any(image.source == "FILE" for image in bpy.data.images)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit["newMaterialGraphs"]
    fit = verify_fit()
    assert fit == audit["fit"]
    views = preview(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-independent-native-room", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views,
    })
    print("SAL303_REOPENED", fit, flush=True)


if __name__ == "__main__":
    build()

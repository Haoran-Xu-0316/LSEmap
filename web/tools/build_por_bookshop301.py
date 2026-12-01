"""Build the photographed window-side display area of the POR bookshop."""

import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v300-verified/LSE_campus_detailed_v300.blend"
BASE_SHA = "98e3cfeb1010b4e3d5f6e5386255f7ff32a6342c130774e441594a9ea948801a"
OUT = ROOT / "result/blender/por-bookshop301"
COLLECTION, SCENE, PREFIX = "POR_BOOKSHOP301_study", "ROOM301_POR_BOOKSHOP", "POR301_"
VIEW_NAME = "por-bookshop-window-interior"
LABEL = "书店窗边陈列区"
SCOPE = ("依据2026年5月29日从Portsmouth Street拍摄的店面照片及同址室内图库，"
         "重建地面层沿窗陈列、端部三列书架及与之相接的侧墙格架。"
         "尺寸和局部柜格依据照片估算，图库拍摄日期未注明。")
SOURCE_DIR = "data/collections/por-bookshop-2026/"
HOST = "https://www.peerspace.com/uk/pages/listings/65e9a7d9f2a87cb4062c938b"
CDN = "https://img.peerspace.com/image/upload/f_auto%2Cq_auto%2Cdpr_auto%2Cw_1920/"
SOURCES = (
    ("portsmouth-shop-window-2026-05-29.jpg",
     "11cb1f1734feae1bbb4d860a553882373e9d4674287705af2b9a11a852509b3a",
     "https://www.palmtreesandpellegrino.com/6-must-visit-bookstores-in-london/", "2026-05-29",
     "Capture date from image metadata. Portsmouth Street glazing shows the full-height pale bookcases."),
    ("peerspace-bookshop-window-and-shelves.jpg",
     "6085f131444d1ad974ef6a9f5b432d8ade3f50c09a67e739cc8843b9f65fadad",
     CDN + "savhkhzzyadmte3aawkg", None,
     "Same host gallery as the Sheffield Street identity photograph. Shows the window, side and end cases, cabinet bases, tracks and display table."),
    ("peerspace-bookshop-end-display.jpg",
     "d6ca681d2b1ad3dfd36f3e34acca1e60d8d0593a1555b1c8f92aab8b93a7f5db",
     CDN + "h6voxgs0btd4u1odcchi", None,
     "Same host gallery. Closer view of the three case divisions, painted ladder and round pedestal table."),
)
WIDTH, DEPTH, HEIGHT = 2.98, 4.22, 3.17
END_FACE, SIDE_FACE = 3.91, 2.67
END_BAYS = ((.39, 1.02), (1.16, 1.79), (1.93, 2.56))
SIDE_BAYS = ((.34, 1.34), (1.48, 2.47), (2.61, 3.61))
SHELVES = (.78, 1.07, 1.36, 1.65, 1.93, 2.21, 2.51, 2.80, 3.07)
EYE, TARGET, FOV = (1.28, -.55, 1.58), (1.42, 3.72, 1.30), 66
BOOKS = {
    "linen": (.67, .61, .46), "charcoal": (.051, .047, .045),
    "blue": (.09, .19, .32), "green": (.18, .27, .17),
    "rust": (.45, .11, .067), "ochre": (.55, .37, .105),
    "faded_red": (.42, .15, .20), "pale_blue": (.45, .54, .58),
}
PALETTE = {
    "joinery": ((.61, .58, .51), .66), "case_interior": ((.43, .41, .36), .75),
    "plaster": ((.71, .70, .66), .83), "cream": ((.76, .72, .64), .73),
    "cabinet_hardware": ((.053, .056, .048), .42), "olive": ((.22, .28, .11), .59),
    "dark_wood": ((.22, .117, .05), .43), "vase": ((.105, .079, .057), .38),
    "leaf": ((.20, .29, .093), .83), "window_glass": ((.83, .89, .91), .13),
    "oak_1": ((.62, .463, .286), .64), "oak_2": ((.55, .397, .238), .69),
    "oak_3": ((.67, .50, .31), .69),
}


def build_materials(g):
    finishes = PALETTE | {"book_" + key: (color, .65) for key, color in BOOKS.items()}
    for name, (color, roughness) in finishes.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if name == "window_glass":
            shader.inputs["Transmission Weight"].default_value = .93
            material["webOpacity"] = .13
            material["webClosedGlazing"] = True
        g.materials[name] = material


def room_shell(g):
    g.box("floor_structure", "oak_2", (WIDTH / 2, DEPTH / 2, -.085), (WIDTH, DEPTH, .16))
    columns = 21
    for column in range(columns):
        x = (column + .5) * WIDTH / columns
        joints = [0, .57 + .31 * (column % 4), 2.14 + .29 * (column % 4), 3.61, DEPTH]
        for row, (a, b) in enumerate(zip(joints, joints[1:])):
            tone = 1 + (column + row * 2) % 3
            g.box(f"oak_floor_boards_{tone}", f"oak_{tone}",
                  (x, (a + b) / 2, -.013), (WIDTH / columns - .002, b - a - .002, .026))

    g.box("window_display_base", "joinery", (.13, DEPTH / 2, .357), (.26, DEPTH, .714))
    g.box("window_display_ledge", "cream", (.16, DEPTH / 2, .736), (.32, DEPTH, .044))
    g.box("ceiling_field", "plaster", (WIDTH / 2, DEPTH / 2, HEIGHT + .027), (WIDTH, DEPTH, .054))
    for x in (.12, WIDTH - .115):
        g.box("ceiling_edge_beams", "plaster", (x, DEPTH / 2, HEIGHT - .075), (.23, DEPTH, .15))
    g.box("ceiling_end_beam", "plaster", (WIDTH / 2, DEPTH - .15, HEIGHT - .073), (WIDTH, .30, .15))

    starts = (.10, 1.05, 2.00, 2.95, 3.90)
    for y in starts:
        g.box("painted_window_mullions", "cream", (.008, y, 1.91), (.106, .058, 2.30))
    for a, b in zip(starts, starts[1:]):
        for z in (.797, 2.615, 3.04):
            g.box("painted_window_transoms", "cream", (.008, (a + b) / 2, z),
                  (.106, b - a - .058, .065))
        g.box("closed_window_panes", "window_glass", (-.021, (a + b) / 2, 1.714),
              (.014, b - a - .058, 1.761))
        g.box("closed_window_panes", "window_glass", (-.021, (a + b) / 2, 2.825),
              (.014, b - a - .058, .352))
        for k in range(1, 5):
            y = a + k * (b - a) / 5
            g.box("upper_leadwork", "cabinet_hardware", (-.008, y, 2.825), (.011, .014, .363))
        for z in (2.765, 2.883):
            g.box("upper_leadwork", "cabinet_hardware", (-.008, (a + b) / 2, z),
                  (.011, b - a - .059, .012))
    g.box("window_end_reveal", "plaster", (.036, 4.06, 1.91), (.15, .31, 2.31))

    for x in (.77, 2.16):
        g.box("white_lighting_tracks", "cream", (x, 2.11, HEIGHT - .023), (.037, 3.76, .046))
        for y in (.63, 1.76, 2.88, 3.62):
            g.tube("track_spots", "cream", (x, y, HEIGHT - .048), (x + .016, y + .027, HEIGHT - .154), .037)


def shelves(g, rng, bays, along_end):
    """Both photographed banks use the same cabinet section and shelf datums."""
    face = END_FACE if along_end else SIDE_FACE
    start, stop = bays[0][0] - .055, bays[-1][1] + .055

    def coords(u, depth, z):
        return (u, face + depth, z) if along_end else (face + depth, u, z)

    def box(family, material, u, depth, z, length, thickness, height):
        size = (length, thickness, height) if along_end else (thickness, length, height)
        g.box(family, material, coords(u, depth, z), size)

    bank = "end" if along_end else "side"
    box(bank + "_cabinet_bases", "joinery", (start + stop) / 2, .137, .349, stop - start, .348, .698)
    box(bank + "_cabinet_counters", "cream", (start + stop) / 2, .135, .734, stop - start + .04, .392, .048)
    box(bank + "_case_backboards", "case_interior", (start + stop) / 2, .282, 1.919, stop - start, .041, 2.288)
    end_panels = [(start, bays[0][0]), *[(a[1], b[0]) for a, b in zip(bays, bays[1:])], (bays[-1][1], stop)]
    for a, b in end_panels:
        box(bank + "_tall_case_dividers", "joinery", (a + b) / 2, .132, 1.92, b - a, .311, 2.324)
    for number, (a, b) in enumerate(bays):
        span = b - a
        for panel in range(2):
            u = a + (panel + .5) * span / 2
            box(bank + "_panelled_cupboards", "joinery", u, -.062, .363, span / 2 - .012, .047, .644)
            knob = u + span * (.18 if panel == 0 else -.18)
            g.tube(bank + "_cupboard_knobs", "cabinet_hardware",
                   coords(knob, -.085, .636), coords(knob, -.108, .636), .014)
        for z in SHELVES:
            box(bank + "_shelf_boards", "joinery", (a + b) / 2, .135, z - .015, span, .291, .030)
        for level, (low, high) in enumerate(zip(SHELVES, SHELVES[1:])):
            u = a + .028
            stack = (number + level) % 3 == 0
            limit = b - (.155 if stack else 0)
            while u < limit - .075:
                front_cover = rng.random() < .13
                width = rng.uniform(.108, .161) if front_cover else rng.uniform(.021, .066)
                if u + width > limit - .016:
                    break
                height = rng.uniform(.15, min(.252, high - low - .045))
                color = rng.choice(tuple(BOOKS))
                front = rng.uniform(.022, .056)
                thickness = .026 if front_cover else rng.uniform(.115, .247 - front)
                box("books_" + color, "book_" + color,
                    u + width / 2, front + thickness / 2, low + height / 2, width, thickness, height)
                u += width + (.020 if front_cover else rng.uniform(.004, .013))
            if stack:
                color = rng.choice(tuple(BOOKS))
                box("books_" + color, "book_" + color, b - .092, .133, low + .016, .123, .179, .032)


def round_profile(g, family, material, center, rings):
    n = 20
    x, y = center
    vertices = [(x + r * math.cos(i * math.tau / n), y + r * math.sin(i * math.tau / n), z)
                for z, r in rings for i in range(n)]
    top = n * (len(rings) - 1)
    faces = [tuple(reversed(range(n))), tuple(range(top, top + n))]
    for s in range(0, top, n):
        faces.extend((s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i) for i in range(n))
    g.add(family, material, vertices, faces)


def displays(g):
    for i in range(12):
        color = tuple(BOOKS)[i % len(BOOKS)]
        height = .102 + .015 * (i % 4)
        g.box("window_display_books_" + color, "book_" + color, (.175, .42 + i * .265, .758 + height / 2),
              (.031, .159, height), angle=(i % 3 - 1) * .13)

    x, y = 1.48, 1.92
    round_profile(g, "round_display_table", "dark_wood", (x, y), ((.732, .418), (.748, .432), (.774, .429)))
    round_profile(g, "display_table_pedestal", "dark_wood", (x, y),
                  ((.112, .104), (.285, .071), (.387, .077), (.531, .057), (.711, .082), (.732, .124)))
    for angle in (0, math.tau / 3, math.tau * 2 / 3):
        c, s = math.cos(angle), math.sin(angle)
        g.tube("tripod_table_feet", "dark_wood", (x + .06 * c, y + .06 * s, .14),
               (x + .31 * c, y + .31 * s, .041), .044)
    for i, (u, v, color) in enumerate(((-.21, .11, "linen"), (.18, .12, "blue"),
                                       (-.16, -.17, "ochre"), (.14, -.19, "pale_blue"))):
        g.box("table_books_" + color, "book_" + color, (x + u, y + v, .787),
              (.195, .138, .026), angle=(i - 1.5) * .23)
    round_profile(g, "display_vase", "vase", (x, y), ((.774, .081), (.84, .108), (1.012, .094), (1.05, .071)))
    for i in range(8):
        angle = i * math.tau / 8
        dx, dy = math.cos(angle), math.sin(angle)
        z = 1.40 + .08 * (i % 4)
        g.tube("vase_branches", "dark_wood", (x, y, 1.01), (x + .22 * dx, y + .22 * dy, z), .009)
        for rank in range(2):
            distance = .15 + .068 * rank
            center = (x + dx * distance, y + dy * distance)
            radius = .075 - rank * .013
            outline = [(center[0] + dx * a - dy * b, center[1] + dy * a + dx * b)
                       for a, b in ((-radius, 0), (-radius * .38, -.023), (radius * .38, -.020),
                                    (radius, 0), (radius * .38, .020), (-radius * .38, .023))]
            g.prism("display_foliage", "leaf", outline, z - .04 + rank * .044, .012)

    ladder_x, foot, head = 1.49, 3.02, 3.88
    for x in (ladder_x - .225, ladder_x + .225):
        g.tube("green_book_ladder", "olive", (x, foot, .033), (x, head, 2.65), .031)
        g.box("green_book_ladder", "olive", (x, foot, .018), (.062, .067, .036))
    for z in (.28, .62, .96, 1.30, 1.64, 1.98, 2.32):
        y = foot + (head - foot) * (z - .033) / (2.65 - .033)
        g.box("green_book_ladder", "olive", (ladder_x, y, z), (.454, .044, .039))


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    objects = list(bpy.data.collections[COLLECTION].objects)
    assert set(objects) == set(scene.objects)

    def first(origin, direction, family, offset=None):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector(origin), Vector(direction), distance=5)
        assert hit and obj.name == PREFIX + family, (origin, obj.name if hit else None)
        if offset is not None:
            assert (point - Vector(offset)).length < .002, (origin, point, offset)

    for x in (.43, 1.30, 2.38):
        for y in (.43, 1.11, 2.49, 3.54):
            hit, point, _, _, obj, _ = scene.ray_cast(graph, Vector((x, y, .05)), Vector((0, 0, -1)), distance=.1)
            assert hit and obj.name.startswith(PREFIX + "oak_floor_boards") and abs(point.z) < .001, (
                x, y, obj.name if hit else None, point,
            )
    for a, b in END_BAYS:
        x = a + (b - a) * .27
        first((x, 3.51, .49), (0, 1, 0), "end_panelled_cupboards")
    for a, b in SIDE_BAYS:
        y = a + (b - a) * .27
        first((2.38, y, .49), (1, 0, 0), "side_panelled_cupboards")
    for y in (.51, 1.49, 2.45, 3.48):
        first((.38, y, 1.63), (-1, 0, 0), "closed_window_panes", (-.014, y, 1.63))
    first((1.48 - .29, 1.92, .91), (0, 0, -1), "round_display_table")
    triangles = 0
    for obj in objects:
        assert obj.name.startswith(PREFIX) and obj.type == "MESH" and obj.data.uv_layers
        assert all(poly.area > 1e-9 for poly in obj.data.polygons)
        assert all(node.type != "TEX_IMAGE" for node in obj.data.materials[0].node_tree.nodes)
        triangles += sum(len(poly.vertices) - 2 for poly in obj.data.polygons)
    assert triangles < 12_000
    return {"sampleExtentM": [WIDTH, DEPTH, HEIGHT], "endCaseBays": 3, "sideCaseBays": 3,
            "shelfLevelsPerBay": len(SHELVES) - 1, "floorProbes": 12, "cupboardProbes": 6,
            "windowProbes": 4, "tableProbes": 1, "triangles": triangles, "newImages": 0}


def gallery():
    def web(p):
        return [p[0], p[2], -p[1]]
    view = {"position": web(EYE), "target": web(TARGET), "fov": FOV}
    return {"code": "POR", "name": VIEW_NAME, "label": LABEL, "spaceId": "por-bookshop", "view": view}


def build():
    assert sha(BASE) == BASE_SHA
    OUT.mkdir(exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    evidence = [dict(path=SOURCE_DIR + img, sha256=digest, url=url, captureDate=date, subject=subject)
                for img, digest, url, date, subject in SOURCES]
    assert all(sha(ROOT / entry["path"]) == entry["sha256"] for entry in evidence)
    scene = bpy.data.scenes.new(SCENE)
    collection = bpy.data.collections.new(COLLECTION)
    collection["roomSample"] = True
    collection["roomCode"] = "POR bookshop"
    scene.collection.children.link(collection)
    g = RoomGeometry(collection, PREFIX)
    build_materials(g)
    room_shell(g)
    rng = random.Random(301)
    shelves(g, rng, END_BAYS, True)
    shelves(g, rng, SIDE_BAYS, False)
    displays(g)
    objects = g.finish()
    fit = verify_fit()
    view = gallery()
    space = {"code": "POR", "id": view["spaceId"], "label": LABEL, "collection": COLLECTION,
             "gallery": VIEW_NAME, "interiorView": view["view"], "scope": SCOPE,
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE}}
    bpy.data.libraries.write(str(component), {scene, collection}, fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 301, "building": "POR", "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "targetCollection": COLLECTION,
        "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "space": space, "gallerySuggestions": [view], "scope": SCOPE,
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes": {entry["path"]: entry["sha256"] for entry in evidence},
        "sources": evidence, "sourceGallery": HOST, "fit": fit,
        "limitations": [
            "Only the photographed display area is modeled. The camera-side boundary is an open section of the sample.",
            "The estimated local dimensions are inferred from ordinary book and furniture sizes and relative photo proportions.",
            "The room sample is isolated from the campus model. The exact position in the building, entry dimensions, other rooms and basement are unresolved.",
            "Book spines and movable display objects are visual approximations based on the host photos. Source photographs remain private.",
        ],
    })
    print("POR301_COMPONENT_READY", fit, flush=True)


def render(scene):
    camera = bpy.data.objects.new(PREFIX + "review_camera", bpy.data.cameras.new(PREFIX + "review_camera"))
    scene.collection.objects.link(camera)
    camera.location = EYE
    camera.rotation_euler = (Vector(TARGET) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.sensor_fit = "VERTICAL"
    camera.data.angle_y = math.radians(FOV)
    scene.camera = camera
    world = bpy.data.worlds.new(PREFIX + "review_sky")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (.76, .82, .90, 1)
    background.inputs[1].default_value = .55
    scene.world = world
    for name, location, target, energy, size in (
        ("window_daylight", (-.78, 1.95, 2.57), (1.7, 2.51, 1.45), 320, 3.0),
        ("room_fill", (1.47, .94, 2.96), (1.88, 2.49, 1.11), 30, 1.64),
    ):
        data = bpy.data.lights.new(PREFIX + name, "AREA")
        data.energy, data.size = energy, size
        lamp = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(lamp)
        lamp.location = location
        lamp.rotation_euler = (Vector(target) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 920, 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    path = OUT / (VIEW_NAME + ".png")
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return {str(path.relative_to(ROOT)): sha(path)}


def review():
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(BASE) == audit["baselineSha256"] == BASE_SHA
    assert sha(component) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(component))
    scene = activate()
    assert set(bpy.data.objects) == set(scene.objects)
    assert not any(image.source == "FILE" for image in bpy.data.images)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit["newMaterialGraphs"]
    fit = verify_fit()
    assert fit == audit["fit"]
    views = render(scene)
    assert sha(component) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-independent-native-room", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views,
    })
    print("POR301_REOPENED", flush=True)


if __name__ == "__main__":
    build()

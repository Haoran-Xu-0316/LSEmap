"""Build and verify the independent CKK.LG.08 theatre room study."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v309-verified/LSE_campus_detailed_v309.blend"
BASE_SHA = "f4e1cfc0eb15b33a9888016b651ea20dffee5ae9d54ae986f603a914f7fd2f4b"
OUT = ROOT / "result/blender/ckk-interior310"
COMPONENT = OUT / "component.blend"
SOURCE = ROOT / "data/collections/ckk-interior310/sources.json"
COLLECTION, SCENE, PREFIX = "CKK_LG08_ROOM310_study", "ROOM310_CKK_LG08", "CKK310_"
ROOM_CODE, SPACE_ID = "CKK.LG.08", "ckk-lg08"
LABEL = "CKK.LG.08 Sheikh Zayed Theatre"
SCOPE = ("按LSE座席示意图及AV改造实拍重建CKK地下层Sheikh Zayed Theatre的三组阶梯座席、"
         "橡木长桌、舞台和投影设备。排数、尺寸、坡度和高差为估算，独立加载。")
HALF_WIDTH, LENGTH, CEILING = 8.63, 20.54, 6.05
START, PITCH, RISE, TIERS = 4.62, .96, .202, 15
REAR = START + PITCH * TIERS
STAGE_HEIGHT = .237
VIEWS = (
    ("ckk-lg08-theatre-interior", "Sheikh Zayed Theatre阶梯座席与舞台", (0, 19.74, 4.39), (0, 2.08, 1.94), 45),
    ("ckk-lg08-stage-interior", "Sheikh Zayed Theatre舞台与投影", (4.22, 9.37, 2.16), (-.19, .45, 2.44), 59),
)
FINISHES = {
    "oak": ((.405, .220, .080), .39), "oak_dark": ((.291, .144, .044), .52),
    "oak_light": ((.431, .254, .094), .44), "stage": ((.439, .243, .079), .47),
    "charcoal": ((.065, .063, .055), .92), "black": ((.027, .030, .034), .66),
    "plastic": ((.019, .022, .024), .59), "carpet": ((.106, .108, .093), .98),
    "red": ((.259, .016, .025), .76), "nosing": ((.291, .065, .045), .75),
    "ceiling": ((.386, .375, .337), .86), "baffle": ((.262, .229, .168), .91),
    "screen": ((.78, .79, .785), .72), "display": ((.031, .047, .059), .30),
    "projector": ((.704, .699, .634), .49), "lamp": ((.94, .90, .745), .44),
    "glass": ((.177, .248, .271), .28), "green": ((.277, .312, .044), .83),
    "steel": ((.418, .389, .341), .49),
}


def box(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def round_disk(g, family, material, x, y, z, radius, height):
    points = [(x + radius * math.cos(i * math.tau / 12), y + radius * math.sin(i * math.tau / 12))
              for i in range(12)]
    g.prism(family, material, points, z, height)


def finishes(g):
    for material in list(g.materials.values()):
        bpy.data.materials.remove(material)
    g.materials.clear()
    for key, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if key == "lamp":
            shader.inputs["Emission Color"].default_value = (*color, 1)
            shader.inputs["Emission Strength"].default_value = 2
        if key == "glass":
            material["webOpacity"] = .62
            shader.inputs["Transmission Weight"].default_value = .36
        g.materials[key] = material


def floor(g):
    box(g, "front_carpet", "carpet", -HALF_WIDTH, HALF_WIDTH, 0, START, -.15, 0)
    for row in range(TIERS):
        y, z = START + row * PITCH, row * RISE
        box(g, "auditorium_treads", "carpet", -HALF_WIDTH, HALF_WIDTH, y, y + PITCH, -.15, z)
        if row == 0:
            continue
        for x in (-4.14, 4.14):
            box(g, "aisle_nosings", "nosing", x - .65, x + .65, y - .005, y + .033, z - .013, z + .004)
    box(g, "rear_landing", "carpet", -HALF_WIDTH, HALF_WIDTH, REAR, LENGTH, -.15, (TIERS - 1) * RISE)


def bank(g, center, depth, height, count, spacing, angle):
    sine, cosine = math.sin(angle), math.cos(angle)

    def part(family, material, x, y, z, width, length, thickness):
        g.box(family, material, (center + x * cosine - y * sine, depth + x * sine + y * cosine, height + z),
              (width, length, thickness), angle)

    width = count * spacing + .023
    part("desk_tops", "oak", 0, -.205, .751, width, .32, .037)
    part("desk_edges", "oak_dark", 0, -.205, .737, width + .01, .341, .024)
    part("desk_fronts", "black", 0, -.331, .383, width - .03, .038, .729)
    for x in (-width / 2 + .036, width / 2 - .036):
        part("desk_end_panels", "oak_dark", x, -.205, .37, .058, .27, .74)
    for index in range(count):
        x = (index - (count - 1) / 2) * spacing
        part("seat_columns", "plastic", x, .152, .231, .10, .128, .462)
        part("seat_cushions", "red", x, .103, .455, spacing - .103, .327, .062)
        part("seat_backs", "red", x, .27, .585, spacing - .101, .072, .396)


def seats(g):
    for row in range(TIERS):
        y, z = START + (row + .5) * PITCH, row * RISE
        if row == 0:
            bank(g, 0, y, z, 6, .492, 0)
            continue
        if row == TIERS - 1:
            for side in (-1, 1):
                bank(g, side * 1.15, y, z, 3, .492, 0)
        else:
            bank(g, 0, y, z, 14, .492, 0)
        for side in (-1, 1):
            bank(g, side * 6.65, y, z, 7, .470, -side * .068)


def envelope(g):
    for side in (-1, 1):
        x = side * HALF_WIDTH
        g.box("side_walls", "charcoal", (x + side * .09, LENGTH / 2, CEILING / 2), (.18, LENGTH, CEILING))
    box(g, "stage_wall", "charcoal", -HALF_WIDTH, HALF_WIDTH, -.19, 0, -.04, CEILING)
    rear_z = (TIERS - 1) * RISE
    for lo, hi in ((-HALF_WIDTH, -5.94), (-4.33, 4.33), (5.94, HALF_WIDTH)):
        box(g, "rear_wall_piers", "charcoal", lo, hi, LENGTH, LENGTH + .17, rear_z, CEILING)
    box(g, "rear_wall_header", "charcoal", -HALF_WIDTH, HALF_WIDTH, LENGTH, LENGTH + .17, rear_z + 2.18, CEILING)
    for x in (-5.135, 5.135):
        g.box("rear_door_sets", "black", (x, LENGTH + .005, rear_z + 1.08), (1.60, .072, 2.16))
        g.box("rear_door_stiles", "oak_dark", (x, LENGTH - .042, rear_z + 1.08), (.041, .04, 2.16))
    box(g, "ceiling_soffit", "ceiling", -HALF_WIDTH, HALF_WIDTH, 0, LENGTH, CEILING, CEILING + .12)
    for x in (-7.25, -4.86, -2.44, 0, 2.44, 4.86, 7.25):
        g.box("longitudinal_ceiling_baffles", "baffle", (x, 10.66, 5.81), (.38, 18.78, .48))
    for x in (-8.01, -6.03, -3.66, -1.22, 1.22, 3.66, 6.03, 8.01):
        for y in (1.68, 4.13, 6.95, 9.69, 12.44, 15.17, 18.20):
            round_disk(g, "ceiling_downlights", "lamp", x, y, CEILING - .019, .122, .022)


def stage(g):
    box(g, "oak_stage", "stage", -6.25, 6.25, .28, 3.33, 0, STAGE_HEIGHT - .011)
    for band in range(13):
        y = .28 + band * (3.33 - .28) / 13
        next_y = .28 + (band + 1) * (3.33 - .28) / 13
        cuts = [-6.25] + [-5.72 + index * 1.67 + (band % 3) * .43 for index in range(7)] + [6.25]
        for index, (lo, hi) in enumerate(zip(cuts, cuts[1:])):
            material = ("stage", "oak", "stage", "oak_light")[(band * 3 + index) % 4]
            box(g, "stage_board_finish", material, lo + .001, hi - .001, y + .001, next_y - .001,
                STAGE_HEIGHT - .012, STAGE_HEIGHT)
    box(g, "stage_apron_edge", "oak_dark", -6.25, 6.25, 3.33, 3.35, .026, STAGE_HEIGHT)
    # The low ramp follows the apron as photographed. Its dimensions are estimated.
    outline = [(-6.49, 3.335), (-1.42, 3.335), (-1.42, 4.43), (-6.49, 4.43)]
    top = (.012, STAGE_HEIGHT, STAGE_HEIGHT, .012)
    points = [(x, y, 0) for x, y in outline] + [(x, y, z) for (x, y), z in zip(outline, top)]
    g.add("stage_apron_ramp", "stage", points, [(3, 2, 1, 0), (4, 5, 6, 7),
          (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    for side in (-1, 1):
        x = side * 7.23
        g.box("timber_stage_portals", "oak", (x, .42, 2.508), (2.07, .92, .48))
        for j in (-1, 1):
            g.box("timber_stage_portals", "oak", (x + j * .849, .42, 1.166), (.369, .92, 2.332))
        g.box("black_stage_door_leaves", "black", (x, .406, 1.087), (1.286, .079, 2.174))
        for j in (-1, 1):
            g.box("stage_door_vision_strips", "display", (x + j * .23, .449, 1.35), (.065, .013, 1.25))
        for j in range(22):
            g.box("portal_oak_slats", "oak_dark", (x + side * .834, .052 + j * .037, 1.14),
                  (.387, .011, 2.27))
    for index in range(4):
        x = -2.33 - .65 * index
        g.box("panel_chair_seats", "green", (x, 1.03, STAGE_HEIGHT + .456), (.47, .43, .075))
        g.box("panel_chair_backs", "green", (x, .829, STAGE_HEIGHT + .697), (.468, .067, .454))
        for dx in (-.172, .172):
            for dy in (-.143, .142):
                g.tube("panel_chair_legs", "oak_light", (x + dx * 1.17, 1.03 + dy * 1.2, STAGE_HEIGHT),
                       (x + dx, 1.03 + dy, STAGE_HEIGHT + .448), .017)


def audiovisual(g):
    box(g, "projection_surface", "screen", -4.55, 4.55, .022, .049, 1.41, 4.51)
    for side in (-1, 1):
        x = side * 8.40
        g.box("auxiliary_display_housings", "black", (x, 2.40, 2.89), (.102, 1.702, .985), side * .24)
        g.box("auxiliary_display_faces", "display", (x - side * .056, 2.40 - .014, 2.89),
              (.019, 1.646, .925), side * .24)
        g.box("stage_wall_speakers", "projector", (side * 5.25, .139, 3.92), (.263, .245, .43))
    for x in (-4.86, 0, 4.86):
        g.box("projector_mounts", "black", (x, 5.31, 5.42), (.066, .075, .48))
        g.box("projector_housings", "projector", (x, 5.30, 5.157), (.618, .466, .235))
        g.box("projector_lenses", "display", (x + .078, 5.055, 5.162), (.177, .043, .146))
    # Positive x is audience-left when looking toward the front wall.
    box(g, "presenter_desk", "black", 1.99, 4.68, 1.52, 2.33, STAGE_HEIGHT, 1.107)
    for z in (STAGE_HEIGHT + .071, 1.005, 1.113):
        box(g, "presenter_oak_trim", "oak_light", 1.938, 4.711, 1.48, 2.373, z, z + .026)
    g.box("presenter_displays", "plastic", (2.54, 1.79, 1.365), (.50, .082, .33), .13)
    g.tube("presenter_monitor_arm", "steel", (2.54, 1.87, 1.107), (2.54, 1.87, 1.36), .022)
    g.box("confidence_monitor", "display", (.25, 2.845, .79), (.63, .087, .43))
    g.tube("confidence_monitor_stand", "plastic", (.25, 2.885, STAGE_HEIGHT), (.25, 2.885, .77), .032)
    z = (TIERS - 1) * RISE
    box(g, "rear_control_booth", "charcoal", -1.82, 1.82, LENGTH - .30, LENGTH + .08, z, z + .84)
    box(g, "rear_control_booth_hood", "black", -1.82, 1.82, LENGTH - .30, LENGTH + .08, z + 2.03, z + 2.40)
    box(g, "rear_control_glazing", "glass", -1.75, 1.75, LENGTH - .275, LENGTH - .252, z + .835, z + 2.03)


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def gallery():
    def web(point):
        return [point[0], point[2], -point[1]]
    return [{"code": "CKK", "spaceId": SPACE_ID, "name": name, "label": label,
             "view": {"position": web(eye), "target": web(target), "fov": fov}}
            for name, label, eye, target, fov in VIEWS]


def fit():
    scene = activate()
    objects = set(bpy.data.collections[COLLECTION].objects)
    assert objects == set(scene.objects) and all(obj.type == "MESH" for obj in objects)
    campus = bpy.data.scenes.get("00_CAMPUS_COMPLETE")
    assert campus is None or objects.isdisjoint(campus.objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def hit(point, target, expected):
        delta = Vector(target) - Vector(point)
        result = scene.ray_cast(graph, Vector(point), delta.normalized(), distance=delta.length)
        assert result[0] and result[4].name.startswith(PREFIX + expected), (point, expected, result[4])
        return result[1]

    aisle_tests = 0
    for row in range(TIERS):
        y, z = START + (row + .5) * PITCH, row * RISE
        for x in (-4.66, -4.14, -3.63, 3.63, 4.14, 4.66):
            floor_hit = hit((x, y, z + 1.20), (x, y, z - .03), "auditorium_treads")
            assert abs(floor_hit.z - z) < .002
            aisle_tests += 1
    for x in (-6.20, -5.40, -4.50, -3.60, -2.70, -1.80):
        result = hit((x, 3.87, .45), (x, 3.87, -.01), "stage_apron_ramp")
        expected = .012 + (STAGE_HEIGHT - .012) * (x + 6.49) / (6.49 - 1.42)
        assert abs(result.z - expected) < .002
    for x, y in ((3.50, .87), (2.73, 1.36), (-.28, 2.34), (-5.32, 2.43)):
        result = hit((x, y, STAGE_HEIGHT + .02), (x, y, STAGE_HEIGHT - .013), "stage_board_finish")
        assert abs(result.z - STAGE_HEIGHT) < .002
    hit((3.04, 2.79, .76), (3.04, 1.54, .76), "presenter_desk")
    sightlines = 0
    for row in (0, 3, 6, 9, 12, 14):
        x_positions = (0,) if row == 0 else (-6.65, 0, 6.65)
        for x in x_positions:
            hit((x, START + (row + .63) * PITCH, row * RISE + 1.23),
                (x * .35, 0, 2.93), "projection_surface")
            sightlines += 1
    triangles = sum(len(polygon.vertices) - 2 for obj in objects for polygon in obj.data.polygons)
    assert triangles < 25500
    return {"tiersModelled": TIERS, "seatBanks": 3, "aisleSurfaceChecks": aisle_tests,
            "stageFloorChecks": 4, "stageRampHeightChecks": 6, "presenterDeskOnAudienceLeft": True,
            "clearProjectionSightlines": sightlines,
            "objects": len(objects), "triangles": triangles, "addedImages": 0}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    OUT.mkdir(parents=True, exist_ok=True)
    sources = read(SOURCE)
    assert sources["roomCode"] == ROOM_CODE and sources["spaceId"] == SPACE_ID
    for item in sources["evidence"]:
        assert sha(ROOT / item["path"]) == item["sha256"], item["path"]
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, ROOM_CODE
    scene.collection.children.link(collection)
    geometry = RoomGeometry(collection, PREFIX)
    finishes(geometry)
    floor(geometry)
    seats(geometry)
    envelope(geometry)
    stage(geometry)
    audiovisual(geometry)
    objects = geometry.finish()
    cameras = gallery()
    space = {"code": "CKK", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION,
             "scope": SCOPE, "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE},
             "interiorView": cameras[0]["view"], "gallery": cameras[0]["name"]}
    proof = fit()
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 310, "building": "CKK", "roomCode": ROOM_CODE, "level": "LG",
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "destinationCollection": COLLECTION,
        "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes": {str(SOURCE.relative_to(ROOT)): sha(SOURCE),
                         **{item["path"]: item["sha256"] for item in sources["evidence"]}},
        "sources": sources["evidence"], "limitations": sources["limitations"],
        "space": space, "gallerySuggestions": cameras, "fit": proof,
    })
    print("CKK310_ROOM_BUILT", proof, flush=True)


def render_review(scene):
    for name, location, target, power, width, color in (
        ("stage_wash", (0, 2.25, 5.82), (0, 1.11, 1.48), 1820, 7.25, (1, .91, .76)),
        ("front_seats", (0, 7.47, 5.61), (0, 6.21, .42), 1240, 8.00, (1, .94, .84)),
        ("middle_seats", (0, 12.47, 5.63), (0, 11.44, 1.7), 1050, 8.16, (.89, .93, 1)),
        ("rear_seats", (0, 17.19, 5.59), (0, 16.55, 2.2), 970, 8.21, (1, .96, .86)),
        ("cross_fill", (7.65, 2.25, 3.81), (1.14, 4.4, 1.82), 210, 2.6, (.89, .94, 1)),
    ):
        light = bpy.data.lights.new(PREFIX + name, "AREA")
        light.energy, light.size, light.color = power, width, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    camera = bpy.data.objects.new(PREFIX + "review", bpy.data.cameras.new(PREFIX + "review"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, "VERTICAL"
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 1120, 840
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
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
    proof = fit()
    assert proof == audit["fit"]
    views = render_review(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-independent-native-room", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": proof, "views": views,
    })
    print("CKK310_ROOM_REOPENED", proof, flush=True)


if __name__ == "__main__":
    build()

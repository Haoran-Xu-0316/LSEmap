"""Independent Lincoln Chambers entrance and first stair sample from AccessAble."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_lincoln_chambers300 import AXIS, OUTWARD, ROOT, local, world
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v302-verified/LSE_campus_detailed_v302.blend"
BASE_SHA = "04369d48d96cd6348a3f90b0285ee57d4a5f364c0c13ddd91db7d83c9dffef23"
OUT = ROOT / "result/blender/lincoln-entry303"
COMPONENT = OUT / "component.blend"
EVIDENCE = ROOT / "data/collections/lincoln-entry303/sources.json"
COLLECTION, SCENE, PREFIX = "LCH_ENTRY303_study", "ROOM303_LCH_ENTRY", "LCH303_"
SPACE_ID, VIEW_NAME, LABEL = "lch-entry", "lincoln-entry-stair", "入口与主楼梯"
SCOPE = ("依据AccessAble同址踏勘照片和测量记录，重建3 Portsmouth Street的中央入口、门后小厅、"
         "首段上行楼梯和相邻可见的下行段与平台。踏勘原页与照片日期未注明，"
         "未标尺寸按照片估算。")

DOOR_CLEAR, DOOR_HEIGHT, CURB_RISE = .99, 2.11, .06
HALF_OPENING = DOOR_CLEAR / 2
PORCH_DEPTH, PORCH_HALF_INNER, PORCH_HALF_OUTER = 1.30, .88, 1.49
LEFT_WALL, RIGHT_WALL, STUDY_END = -1.14, 1.16, 3.94
STAIR_START, ASCENT_RUN, DESCENT_RUN = 1.18, .260, .257
ASCENT_RISE, DESCENT_RISE = .173, .171
ASCENT_COUNT, DESCENT_COUNT = 9, 7
ASCENT_LEFT, ASCENT_RIGHT, DESCENT_LEFT = LEFT_WALL + .024, -.020, .126
UPPER_TOP, LOWER_TOP = ASCENT_COUNT * ASCENT_RISE, -DESCENT_COUNT * DESCENT_RISE
UPPER_START = STAIR_START + ASCENT_RUN * (ASCENT_COUNT - 1)
LOWER_START = STAIR_START + DESCENT_RUN * DESCENT_COUNT
STAIR_VIEW = ((.16, .27, 1.20), (-.23, 2.55, .66), 72)
PORCH_VIEW = ((.045, -2.35, 1.42), (-.05, .57, 1.35), 69)

FINISHES = {
    "paint": ((.76, .75, .71), .75), "plaster": ((.70, .70, .67), .87),
    "hard_floor": ((.24, .206, .171), .76), "stair_stone": ((.265, .246, .223), .71),
    "nosing": ((.39, .405, .402), .41), "non_slip": ((.021, .027, .030), .74),
    "rail_wood": ((.032, .017, .009), .44), "door_wood": ((.22, .069, .028), .49),
    "door_recess": ((.12, .032, .014), .55), "brass": ((.49, .315, .133), .39),
    "glass": ((.73, .84, .87), .23), "stone": ((.53, .50, .44), .83),
    "fan_glass": ((.33, .44, .46), .26),
    "granite": ((.22, .100, .073), .74), "green_tile": ((.036, .136, .110), .39),
    "ivory_tile": ((.81, .76, .67), .45), "sign": ((.40, .41, .40), .68),
}


def evidence():
    manifest = read(EVIDENCE)
    photos = manifest["photographs"]
    assert len({row["sha256"] for row in photos}) == len(photos)
    assert all(sha(ROOT / row["path"]) == row["sha256"] for row in photos)
    return manifest, photos + [{"path": str(EVIDENCE.relative_to(ROOT)), "sha256": sha(EVIDENCE),
                                "url": manifest["surveyPage"], "subject": "Survey measurements and photo provenance"}]


def anchor_to_native_portal():
    """Align the independent sample with the accepted central threshold."""
    threshold = bpy.data.objects["LCH_D5_door_saddle_gold"]
    xs, depths, _ = zip(*(local(threshold.matrix_world @ v.co) for v in threshold.data.vertices))
    centre = (min(xs) + max(xs)) / 2
    assert 1.48 < max(xs) - min(xs) < 1.68
    depth = (min(depths) + max(depths)) / 2 - .035
    matrix = Matrix((-AXIS, -OUTWARD, Vector((0, 0, 1)))).transposed().to_4x4()
    matrix.translation = world(centre, depth, CURB_RISE)
    return matrix


def use_materials(g):
    for name, (rgb, roughness) in FINISHES.items():
        key = PREFIX + name
        mat = bpy.data.materials.get(key) or bpy.data.materials.new(key)
        mat.use_nodes = True
        mat.diffuse_color = (*rgb, 1)
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if name in {"glass", "fan_glass"}:
            mat["webClosedGlazing"] = True
            mat["webOpacity"] = .26 if name == "glass" else .52
            shader.inputs["Transmission Weight"].default_value = .78 if name == "glass" else .53
        g.materials[name] = mat


def box(g, family, mat, x0, x1, y0, y1, z0, z1):
    g.box(family, mat, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def facade_prism(g, family, mat, outline, front, back):
    """Closed slab from an x-z outline with outward face towards the porch."""
    area = sum(x * w - u * z for (x, z), (u, w) in zip(outline, outline[1:] + outline[:1]))
    if area < 0:
        outline = outline[::-1]
    n = len(outline)
    vertices = [(x, y, z) for y in (front, back) for x, z in outline]
    faces = [tuple(range(n)), tuple(reversed(range(n, 2 * n)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, i + n, j + n, j))
    g.add(family, mat, vertices, faces)


def porch_tiles(g):
    box(g, "external_paving", "stone", -1.62, 1.62, -2.66, -PORCH_DEPTH, -.19, -CURB_RISE)
    box(g, "external_step", "stone", -PORCH_HALF_OUTER, PORCH_HALF_OUTER,
        -PORCH_DEPTH, -PORCH_DEPTH + .060, -.10, 0)
    outline = [(-PORCH_HALF_OUTER, -PORCH_DEPTH), (PORCH_HALF_OUTER, -PORCH_DEPTH),
               (PORCH_HALF_INNER, 0), (-PORCH_HALF_INNER, 0)]
    g.prism("porch_bed", "stone", outline, -.105, .078)

    def half_width(y):
        return PORCH_HALF_INNER + (PORCH_HALF_OUTER - PORCH_HALF_INNER) * (-y / PORCH_DEPTH)

    tile = .215
    for row in range(6):
        a, b = -PORCH_DEPTH + .060 + row * tile, min(0, -PORCH_DEPTH + .060 + (row + 1) * tile)
        for column in range(-7, 7):
            u, v = column * tile + .001, (column + 1) * tile - .001
            lo_a, hi_a = max(u, -half_width(a)), min(v, half_width(a))
            lo_b, hi_b = max(u, -half_width(b)), min(v, half_width(b))
            if min(hi_a - lo_a, hi_b - lo_b) < .012:
                continue
            colour = "ivory_tile" if (row + column) % 2 == 0 else "green_tile"
            g.prism("porch_" + colour, colour, [(lo_a, a + .001), (hi_a, a + .001),
                                              (hi_b, b - .001), (lo_b, b - .001)], -.032, .032)
    box(g, "threshold_lip", "brass", -.755, .755, -.042, .034, -.014, .011)


def fixed_door_surround(g):
    head, outer_radius, clear_radius = 2.17, .758, .689
    for sign in (-1, 1):
        def signed(a, b):
            return sorted((sign * a, sign * b))

        box(g, "entrance_jambs", "door_wood", *signed(.495, .553), -.079, .058, 0, head)
        box(g, "fixed_sidelight_stiles", "door_wood", *signed(.704, .770), -.076, .053, 0, head)
        box(g, "fixed_sidelight_bases", "door_wood", *signed(.552, .705), -.061, .032, 0, .967)
        box(g, "fixed_sidelight_panes", "glass", *signed(.552, .705), -.019, -.005, .967, 2.079)
        box(g, "granite_portal_bases", "granite", *signed(.758, 1.130), -.20, .045, -.01, 1.10)
        box(g, "stone_portal_jambs", "stone", *signed(.758, 1.130), -.20, .045, 1.10, 3.04)
    box(g, "door_transom", "door_wood", -.773, .773, -.079, .062, 2.083, head + .026)
    angles = [math.pi * i / 24 for i in range(25)]

    def arc(radius, a):
        return radius * math.cos(a), head + radius * math.sin(a)

    for a, b in zip(angles, angles[1:]):
        i, j, k, l = arc(clear_radius, a), arc(clear_radius, b), arc(outer_radius, b), arc(outer_radius, a)
        facade_prism(g, "curved_portal_frame", "door_wood", [i, j, k, l], -.091, .041)
        facade_prism(g, "stone_arch_spandrel", "stone", [l, k, (k[0], 3.04), (l[0], 3.04)], -.196, .043)
    facade_prism(g, "arched_fanlight", "fan_glass", [arc(clear_radius, a) for a in angles], -.033, -.016)


def opened_leaf(g):
    angle = math.radians(94)
    c, s = math.cos(angle), math.sin(angle)

    def leaf_box(family, mat, x0, x1, d0, d1, z0, z1):
        u, d = (x0 + x1) / 2, (d0 + d1) / 2
        g.box(family, mat, (-HALF_OPENING - .040 + c * u - s * d, .024 + s * u + c * d, (z0 + z1) / 2),
              (x1 - x0, d1 - d0, z1 - z0), angle)

    leaf_box("leaf_lower_timber", "door_wood", .026, .972, -.031, .031, .025, 1.035)
    for a, b in ((.031, .105), (.459, .521), (.891, .968)):
        leaf_box("leaf_glazing_bars", "door_wood", a, b, -.033, .033, 1.035, DOOR_HEIGHT)
    leaf_box("leaf_head", "door_wood", .029, .971, -.031, .031, 2.030, DOOR_HEIGHT)
    for a, b in ((.105, .459), (.521, .891)):
        leaf_box("leaf_upper_glass", "glass", a, b, -.009, .009, 1.036, 2.031)
        leaf_box("leaf_lower_field_shadows", "door_recess", a - .01, b + .01, -.041, -.030, .164, .873)
        leaf_box("leaf_raised_fields", "door_wood", a + .018, b - .019, -.051, -.040, .196, .837)
    leaf_box("leaf_kickplate", "brass", .045, .956, -.037, -.031, .045, .173)
    leaf_box("leaf_pull", "brass", .908, .934, -.078, -.033, .94, 1.230)


def sloped_box(g, family, mat, left, right, near, far, near_z, far_z, height):
    outline = [(left, near, near_z), (right, near, near_z), (right, far, far_z), (left, far, far_z)]
    vertices = outline + [(x, y, z + height) for x, y, z in outline]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    g.add(family, mat, vertices, faces)


def starter_front(left, right, y, radius):
    def points(cx, start):
        return [(cx + radius * math.cos(start + i * math.pi / 12),
                 y + radius + radius * math.sin(start + i * math.pi / 12)) for i in range(7)]

    return points(left + radius, math.pi) + points(right - radius, 1.5 * math.pi)


def stairs(g):
    low_left, low_right = ASCENT_LEFT - .018, ASCENT_RIGHT + .063
    starter = starter_front(low_left, low_right, STAIR_START, .115)
    rear = STAIR_START + ASCENT_RUN
    g.prism("rounded_starter", "stair_stone", starter + [(low_right, rear), (low_left, rear)], 0, ASCENT_RISE)
    band_out = starter_front(low_left + .005, low_right - .005, STAIR_START + .008, .109)
    band_in = starter_front(low_left + .043, low_right - .043, STAIR_START + .046, .078)
    g.prism("rounded_non_slip", "non_slip", band_out + band_in[::-1], ASCENT_RISE, .006)
    for a, b in zip(starter, starter[1:]):
        g.tube("stair_metal_noses", "nosing", (*a, ASCENT_RISE - .015), (*b, ASCENT_RISE - .015), .012)
    for index in range(1, ASCENT_COUNT):
        y = STAIR_START + ASCENT_RUN * index
        z = (index + 1) * ASCENT_RISE
        end = STUDY_END - .065 if index == ASCENT_COUNT - 1 else y + ASCENT_RUN
        box(g, "ascending_stone_treads", "stair_stone", ASCENT_LEFT, ASCENT_RIGHT, y, end, 0, z)
        box(g, "ascending_marked_nosings", "non_slip", ASCENT_LEFT + .005, ASCENT_RIGHT - .005,
            y + .008, y + .048, z, z + .006)
        g.tube("stair_metal_noses", "nosing", (ASCENT_LEFT + .006, y + .008, z - .013),
               (ASCENT_RIGHT - .006, y + .008, z - .013), .014)
    # The source shows the start of a right turn. Only its visible shoulder is represented.
    g.prism("right_turn_shoulder", "stair_stone", [(-.220, 3.78), (-.030, 3.51), (.286, 3.51),
                                                 (.286, 3.92), (-.220, 3.92)], UPPER_TOP, ASCENT_RISE)
    for index in range(DESCENT_COUNT):
        y = STAIR_START + DESCENT_RUN * index
        z = -(index + 1) * DESCENT_RISE
        box(g, "descending_stone_treads", "stair_stone", DESCENT_LEFT, RIGHT_WALL, y, y + DESCENT_RUN, LOWER_TOP - .20, z)
        box(g, "descending_marked_nosings", "non_slip", DESCENT_LEFT + .004, RIGHT_WALL - .005,
            y + DESCENT_RUN - .047, y + DESCENT_RUN - .004, z, z + .006)
    box(g, "lower_visible_landing", "hard_floor", DESCENT_LEFT, RIGHT_WALL,
        LOWER_START, STUDY_END, LOWER_TOP - .185, LOWER_TOP)
    box(g, "descent_landing_edge", "non_slip", DESCENT_LEFT, RIGHT_WALL,
        STAIR_START - .043, STAIR_START, 0, .006)


def guard(g, x, run, rise, base, count, family):
    slope = rise / run
    near, far = STAIR_START, STAIR_START + run * (count - 1) + .087
    rail_base, rail_height = base + .842, .076
    for index in range(count):
        endpoint = index in (0, count - 1)
        y = STAIR_START + run * index + (.045 if endpoint else .021)
        low = base + rise * index + min(0, rise)
        high = rail_base + slope * (y - near) + .036
        width = .088 if endpoint else .030
        g.box(family + "_painted_uprights", "paint", (x, y, (low + high) / 2), (width, width, high - low))
    sloped_box(g, family + "_timber_handrail", "rail_wood", x - .054, x + .054,
               near, far, rail_base, rail_base + slope * (far - near), rail_height)


def room(g):
    box(g, "level_ground_foyer", "hard_floor", LEFT_WALL, RIGHT_WALL, -.010, STAIR_START, -.155, 0)
    box(g, "left_stair_plaster", "plaster", LEFT_WALL - .165, LEFT_WALL, .018, STUDY_END, -.12, 3.46)
    box(g, "right_stair_plaster", "plaster", RIGHT_WALL, RIGHT_WALL + .165, .018, STUDY_END, LOWER_TOP - .18, 3.46)
    box(g, "landing_turn_wall", "plaster", LEFT_WALL - .10, RIGHT_WALL + .10,
        STUDY_END, STUDY_END + .11, LOWER_TOP - .08, 3.50)
    box(g, "foyer_ceiling", "paint", LEFT_WALL, RIGHT_WALL, 0, .980, 2.78, 2.90)
    for x0, x1 in ((LEFT_WALL, LEFT_WALL + .024), (RIGHT_WALL - .024, RIGHT_WALL)):
        box(g, "ground_skirting", "paint", x0, x1, .062, STAIR_START, 0, .093)
    sloped_box(g, "wall_stair_string", "paint", LEFT_WALL, ASCENT_LEFT,
               STAIR_START, UPPER_START, ASCENT_RISE - .021, UPPER_TOP - .023, .095)
    box(g, "floor_directory_board", "sign", LEFT_WALL, LEFT_WALL + .031, .65, 1.08, .91, 1.951)
    box(g, "landing_service_panel", "paint", -.951, -.628, STUDY_END - .010, STUDY_END, UPPER_TOP + .21, 2.425)
    stairs(g)
    guard(g, .033, ASCENT_RUN, ASCENT_RISE, ASCENT_RISE, ASCENT_COUNT, "ascent")
    guard(g, DESCENT_LEFT, DESCENT_RUN, -DESCENT_RISE, 0, DESCENT_COUNT, "descent")


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def frame():
    return bpy.data.objects[PREFIX + "level_ground_foyer"].matrix_world.copy()


def verify_fit():
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    transform = frame()
    inverse = transform.inverted()
    objects = list(bpy.data.collections[COLLECTION].objects)
    assert set(objects) == set(scene.objects)

    def hit(origin, direction, distance):
        found, point, _, _, obj, _ = scene.ray_cast(
            graph, transform @ Vector(origin), transform.to_3x3() @ Vector(direction), distance=distance)
        return (obj.name.removeprefix(PREFIX), inverse @ point) if found else (None, None)

    def down(x, y, z, target):
        name, point = hit((x, y, z + .04), (0, 0, -1), .06)
        assert name == target and abs(point.z - z) < .0001, (x, y, z, target, name, point)

    for x in (-.47, -.25, 0, .25, .47):
        for z in (.35, 1.22, 1.99):
            assert hit((x, -.28, z), (0, 1, 0), .41)[0] is None, (x, z)
    for x in (-.516, .516):
        assert hit((x, -.29, 1.61), (0, 1, 0), .43)[0] == "entrance_jambs"
    for side in (-1, 1):
        jamb, point = hit((0, -.039, 1.61), (side, 0, 0), .55)
        assert jamb == "entrance_jambs" and abs(point.x - side * HALF_OPENING) < .0001
    down(0, -1.43, -CURB_RISE, "external_paving")
    down(0, -1.272, 0, "external_step")
    down(0, .38, 0, "level_ground_foyer")
    for i in range(ASCENT_COUNT):
        y, z = STAIR_START + ASCENT_RUN * i, ASCENT_RISE * (i + 1)
        down(-.58, y + .137, z, "rounded_starter" if i == 0 else "ascending_stone_treads")
        down(-.58, y + .027, z + .006, "rounded_non_slip" if i == 0 else "ascending_marked_nosings")
    for i in range(DESCENT_COUNT):
        y, z = STAIR_START + DESCENT_RUN * i, -DESCENT_RISE * (i + 1)
        down(.614, y + .114, z, "descending_stone_treads")
        down(.614, y + DESCENT_RUN - .023, z + .006, "descending_marked_nosings")
    down(-.644, UPPER_START + .47, UPPER_TOP, "ascending_stone_treads")
    down(.644, LOWER_START + .40, LOWER_TOP, "lower_visible_landing")
    for x, run, rise, base, count, family in (
        (.033, ASCENT_RUN, ASCENT_RISE, ASCENT_RISE, ASCENT_COUNT, "ascent"),
        (DESCENT_LEFT, DESCENT_RUN, -DESCENT_RISE, 0, DESCENT_COUNT, "descent"),
    ):
        for index in (0, 3, count - 1):
            distance = run * index + .045
            top = base + .842 + .076 + (rise / run) * distance
            down(x, STAIR_START + distance, top, family + "_timber_handrail")
    eye, _, _ = STAIR_VIEW
    stair_target = Vector((-.55, STAIR_START + .139, ASCENT_RISE))
    beam = stair_target - Vector(eye)
    assert hit(eye, beam.normalized(), beam.length + .01)[0] == "rounded_starter"
    eye, _, _ = PORCH_VIEW
    centre = Vector((-.52, -.079, 1.61))
    beam = centre - Vector(eye)
    assert hit(eye, beam.normalized(), beam.length + .01)[0] == "entrance_jambs"
    triangles = 0
    for obj in objects:
        assert obj.type == "MESH" and obj.name.startswith(PREFIX) and obj.data.uv_layers
        assert obj.matrix_world == transform
        assert all(face.area > 1e-9 for face in obj.data.polygons)
        assert all(node.type != "TEX_IMAGE" for node in obj.data.materials[0].node_tree.nodes)
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert triangles < 4300, triangles
    return {"surveyDoorClearWidthM": DOOR_CLEAR, "surveyOutsideStepRiseM": CURB_RISE,
            "surveyMaximumStairRiserM": .18, "estimatedAscendingRiserM": ASCENT_RISE,
            "estimatedAscendingGoingM": ASCENT_RUN, "visibleAscendingRisers": ASCENT_COUNT,
            "visibleDescendingRisers": DESCENT_COUNT, "estimatedInteriorWidthM": RIGHT_WALL - LEFT_WALL,
            "estimatedInteriorDepthM": STUDY_END, "visibleLandingRiseM": [UPPER_TOP, LOWER_TOP],
            "streetToDoorProbes": 19, "floorAndStairProbes": 37, "handrailProbes": 6, "cameraSightlines": 2,
            "localOriginInCampusM": [round(c, 5) for c in transform.translation],
            "newImagesEmbedded": 0, "triangles": triangles}


def gallery(transform):
    def web(coords):
        p = transform @ Vector(coords)
        return [p.x, p.z, -p.y]

    eye, aim, fov = STAIR_VIEW
    view = {"position": web(eye), "target": web(aim), "fov": fov}
    return {"code": "LCH", "name": VIEW_NAME, "label": LABEL, "spaceId": SPACE_ID, "view": view}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    source, sources = evidence()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    transform = anchor_to_native_portal()
    OUT.mkdir(parents=True, exist_ok=True)
    scene = bpy.data.scenes.new(SCENE)
    collection = bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, "LCH entrance and stairs"
    scene.collection.children.link(collection)
    g = RoomGeometry(collection, PREFIX)
    use_materials(g)
    porch_tiles(g)
    fixed_door_surround(g)
    opened_leaf(g)
    room(g)
    objects = g.finish()
    for obj in objects:
        obj.matrix_world = transform
    fit = verify_fit()
    proposal = gallery(transform)
    space = {"code": "LCH", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION, "scope": SCOPE,
             "gallery": VIEW_NAME, "interiorView": proposal["view"],
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE}}
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 303, "building": "LCH", "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "targetCollection": COLLECTION,
        "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "space": space, "gallerySuggestions": [proposal], "scope": SCOPE,
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes": {row["path"]: row["sha256"] for row in sources}, "sources": sources,
        "sourceGallery": source["surveyPage"], "pagePublicationDate": source["pagePublicationDate"],
        "sourceRetrievedDate": source["retrievedDate"], "dateBasis": source["dateBasis"], "fit": fit,
        "limitations": ["AccessAble measures .99 m door clearance, .06 m exterior step and up to .18 m stair rise.",
                        "The first flight follows nine visible nosings. All sampled runs and the partial landing footprints are photo estimates.",
                        "The native exterior sill provides the origin and facing. Exact interior registration remains unmeasured.",
                        "The leaf is shown fully open for inspection. The survey photo has the same single leaf shut.",
                        "Visible adjacent descent ends at the photographed landing. The remaining floors, shop and sky bridges are outside this study."],
    })
    print("LCH303_COMPONENT_READY", fit, flush=True)


def render_views(scene):
    transform = frame()
    camera = bpy.data.objects.new(PREFIX + "review_camera", bpy.data.cameras.new(PREFIX + "review_camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new(PREFIX + "review_world")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (.80, .84, .89, 1)
    background.inputs[1].default_value = .38
    for name, location, aim, watts, size in (
        ("portico_fill", (.03, -1.7, 3.15), (0, .8, .92), 145, 2.7),
        ("top_light", (.02, 2.86, 3.29), (-.35, 1.85, .92), 92, 1.9),
        ("lower_stair_fill", (.74, 3.08, 1.86), (.58, 1.9, -.49), 22, 1.25),
    ):
        data = bpy.data.lights.new(PREFIX + name, "AREA")
        data.energy, data.size = watts, size
        lamp = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(lamp)
        lamp.location = transform @ Vector(location)
        lamp.rotation_euler = (transform @ Vector(aim) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 750
    scene.render.resolution_percentage = 100
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for name, (eye, aim, fov) in ((VIEW_NAME, STAIR_VIEW), ("portico-to-foyer", PORCH_VIEW)):
        camera.location = transform @ Vector(eye)
        camera.rotation_euler = (transform @ Vector(aim) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.sensor_fit = "VERTICAL"
        camera.data.angle_y = math.radians(fov)
        path = OUT / (name + ".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == audit["baselineSha256"] == BASE_SHA
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / file) == digest for file, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(bpy.data.objects) == set(scene.objects)
    assert not any(image.source == "FILE" for image in bpy.data.images)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects
            for mat in obj.data.materials} == audit["newMaterialGraphs"]
    fit = verify_fit()
    assert fit == audit["fit"]
    views = render_views(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-independent-native-room", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views,
    })
    print("LCH303_REOPENED", flush=True)


if __name__ == "__main__":
    build()

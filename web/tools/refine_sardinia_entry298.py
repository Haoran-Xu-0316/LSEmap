"""Reconstruct the photographed Sardinia House entrance on the registered street face."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_clm_entrance296 import retained_surfaces
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sar_glazing186 import facade_registration
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v297.blend"
BASE_SHA = "be197bcf18d11593d92eb2ebeb9f99a429303e6463158e179434061d7b1ef230"
OUT = NATIVE / "sar-entrance298-verified"
COLLECTION = "SAR_EXTERIOR"
PREFIX = "SAR298_"
DATUM = "SITE216_Expanded_flat_map_datum"
GUIDE = "https://www.accessable.co.uk/london-school-of-economics/access-guides/sardinia-house"
AZURE = "https://phoenixstoragelive.blob.core.windows.net/sectionimages/"
FRONTAGE = "https://commons.wikimedia.org/wiki/File:Sardinia_House,_London,_March_2022.jpg"
SOURCES = (
    ("entrance-2016.jpg", "6f8ed3ca3de109ada5f306b31caf40f5c8a8c338df94283a3b9b03aeb1d40801", AZURE + "e07c9b90-6449-a440-897f-c691fd516ccb", "2016-07-08", "Recessed timber double doors"),
    ("approach-2016.jpg", "7044000c0f496ae3c4a5a3f569bc03c0fa808acaa539534b5acce69d1084e653", AZURE + "635a2da3-4592-2240-aaad-a6c723b64bdb", "2016-07-08", "Two rows of nine pavement lights"),
    ("steps-2016.jpg", "a7c67f9fb71fafa186ad78ecbcfd255aacd998185b37eefe5b82b3518b0f2bfb", AZURE + "a24e41d9-f31f-ad48-b4f7-4cb3d548ce06", "2016-07-08", "Five pale internal treads and dark mats"),
    ("hanging-sign-2017.jpg", "66c58dcb84a236a4ad2613fe1331512bf32a86c59b281421fad330c4354d930d", "https://www.lse.ac.uk/International-History/Images/Misc/Sardinia-House-PORTRAIT.JPG", "2017-09-27", "School photograph of the curved sign and wrought iron rail"),
    ("frontage-2022.jpg", "37e0637a67d245841563c9d262f28295d18c374bf1eb3f780c63bde18d7a3346", FRONTAGE, "2022-03-22", "Ardfern, CC BY-SA 4.0. Confirms the sign, portal and timber joinery in context."),
)
REFS = ROOT / "data/collections/sar-entrance-298"
REGISTRATION, POINT, AXIS, OUTWARD = facade_registration()
ORIGIN = POINT + AXIS * (REGISTRATION["frontLength"] / 2)
UP = Vector((0, 0, 1))
RAMP_EDGE, RAMP_TOE, THRESHOLD = .70, .91, -.40
STREET_HEIGHT, RAMP_HEAD, LANDING = -.05, .020, .032
FIRST_STEP, TREAD, RISER = -.79, .268, .152
SIGN_X, SIGN_BASE, SIGN_TOP = -.89, .815, 1.675
LIGHT_CENTERS = [(i * .116, d) for d in (.397, .560) for i in range(-4, 5)]
LIGHT_HALF = .035
ARCHIVE = {
    "SAR_D5_front119_metal": ("retained_window_ironwork", set(range(1920, 2048))),
    "SAR_D5_front119_brick": ("retained_brick_frontage", set(range(288, 304))),
    "SAR186_street_glazing": ("retained_front_glass", set(range(232, 248))),
    "SAR_D5_front119_bronze": ("retained_entrance_plaques", set(range(16))),
    "SAR_D5_front119_frame": ("retained_upper_joinery", None),
}
BOX_FACES = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def world(x, depth, height):
    return ORIGIN + AXIS * x + OUTWARD * depth + UP * height


def local(point):
    delta = point - ORIGIN
    return delta.dot(AXIS), delta.dot(OUTWARD), point.z


class Batch:
    def __init__(self):
        self.vertices = []
        self.faces = []

    def add(self, vertices, faces):
        offset = len(self.vertices)
        self.vertices.extend(world(*vertex) for vertex in vertices)
        self.faces.extend(tuple(offset + index for index in face) for face in faces)

    def box(self, x0, x1, d0, d1, z0, z1):
        self.add([(x, d, z) for z in (z0, z1)
                  for x, d in ((x0, d0), (x1, d0), (x1, d1), (x0, d1))], BOX_FACES)

    def pane(self, x0, x1, depth, z0, z1):
        self.add(((x0, depth, z0), (x0, depth, z1), (x1, depth, z1), (x1, depth, z0)),
                 ((0, 1, 2, 3),))

    def prism(self, x0, x1, profile):
        count = len(profile)
        sides = [(i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count)]
        self.add([(x, depth, height) for x in (x0, x1) for depth, height in profile],
                 [tuple(reversed(range(count))), tuple(range(count, 2 * count)), *sides])

    def ring(self, x0, x1, outer, inner):
        count = len(outer)
        vertices = [(x, depth, height) for x in (x0, x1) for depth, height in (*outer, *inner)]
        faces = []
        for i in range(count):
            n = (i + 1) % count
            outer_back, inner_back = (i, n), (i + count, n + count)
            a, b = outer_back
            c, d = inner_back
            front = 2 * count
            faces.extend(((a, c, d, b), (a + front, b + front, d + front, c + front),
                          (a, b, b + front, a + front), (d, c, c + front, d + front)))
        self.add(vertices, faces)

    def object(self, role, material):
        name = PREFIX + role
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(material)
        mesh.update()
        uv = mesh.uv_layers.new(name="SurfaceUV")
        for face in mesh.polygons:
            points = [mesh.vertices[i].co for i in face.vertices]
            along = (points[1] - points[0]).normalized()
            across = face.normal.cross(along)
            for loop, point in zip(face.loop_indices, points):
                uv.data[loop].uv = ((point - points[0]).dot(along), (point - points[0]).dot(across))
        obj = bpy.data.objects.new(name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def finish(role, color, roughness, metal=0, opacity=None):
    material = bpy.data.materials.new(PREFIX + role)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if opacity is not None:
        shader.inputs["Alpha"].default_value = opacity
        shader.inputs["Transmission Weight"].default_value = .70
        material["webOpacity"] = opacity
        material.surface_render_method = "DITHERED"
    return material


def old_vertices(obj, indices):
    if indices is not None:
        return indices
    return {v.index for v in obj.data.vertices if local(obj.matrix_world @ v.co)[1] > 1.13}


def retained_batch(source_name, role, indices):
    source = bpy.data.objects[source_name]
    cut = old_vertices(source, indices)
    assert cut and len(cut) < len(source.data.vertices)
    expected = retained_surfaces(source, cut)
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + role
    obj["originalObject"] = source_name
    obj["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in sorted(cut)], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    assert retained_surfaces(obj) == expected, source.name
    return obj


def doorway(finishes):
    wood, panes, stone, pulls = (Batch() for _ in range(4))
    for left, right in ((-.78, -.60), (.60, .78)):
        stone.box(left, right, -.36, .12, STREET_HEIGHT - .008, 2.66)
        wood.box(left, right, -.50, -.35, LANDING, 2.58)
    stone.box(-.60, .60, -.29, .12, 2.53, 2.66)
    wood.box(-.60, .60, -.50, -.35, 2.48, 2.58)
    for lo, hi in ((-.597, -.003), (.003, .597)):
        left, right = lo + .060, hi - .060
        middle = (left + right) / 2
        for a, b in ((lo, left), (right, hi)):
            wood.box(a, b, -.462, -.367, LANDING + .003, 2.476)
        for bottom, top in ((LANDING + .003, .29), (.68, .88), (2.39, 2.476)):
            wood.box(left, right, -.452, -.383, bottom, top)
        for bottom, top in ((.29, .68), (.88, 2.39)):
            wood.box(middle - .014, middle + .014, -.452, -.378, bottom, top)
        for bottom, top in ((.29, .68), (.88, 1.41), (1.445, 1.920), (1.955, 2.39)):
            for a, b in ((left, middle - .014), (middle + .014, right)):
                panes.pane(a, b, -.409, bottom, top)
        for bottom in (1.41, 1.92):
            wood.box(left, right, -.452, -.378, bottom, bottom + .035)
        pull = hi - .045 if hi < 0 else lo + .045
        pulls.box(pull - .010, pull + .010, -.354, -.323, .993, 1.231)
        for low in (1.001, 1.210):
            pulls.box(pull - .009, pull + .009, -.377, -.329, low, low + .012)
    return [wood.object("recessed_timber_joinery", finishes["timber"]),
            panes.object("door_glazing", finishes["clear"]),
            stone.object("stone_reveals", finishes["stone"]),
            pulls.object("door_pulls", finishes["bronze"])]


def ramp_height(depth):
    fraction = (depth - THRESHOLD) / (RAMP_TOE - THRESHOLD)
    return RAMP_HEAD + fraction * (STREET_HEIGHT + .002 - RAMP_HEAD)


def graded_quad(batch, x0, x1, d0, d1, offset=0):
    batch.add(((x0, d0, ramp_height(d0) + offset), (x1, d0, ramp_height(d0) + offset),
               (x1, d1, ramp_height(d1) + offset), (x0, d1, ramp_height(d1) + offset)),
              ((0, 1, 2, 3),))


def approach(finishes):
    stone, trim, lights = (Batch() for _ in range(3))
    inner = RAMP_EDGE - .035
    for x0, x1 in ((-RAMP_EDGE, -inner), (inner, RAMP_EDGE)):
        graded_quad(trim, x0, x1, THRESHOLD, RAMP_TOE)
    graded_quad(trim, -inner, inner, RAMP_TOE - .035, RAMP_TOE)
    current_depth = THRESHOLD
    for depth in (.397, .560):
        near, far = depth - LIGHT_HALF, depth + LIGHT_HALF
        graded_quad(stone, -inner, inner, current_depth, near)
        x = -inner
        for center in (i * .116 for i in range(-4, 5)):
            left, right = center - LIGHT_HALF, center + LIGHT_HALF
            graded_quad(stone, x, left, near, far)
            graded_quad(lights, left, right, near, far, -.0015)
            corners = ((left, near), (right, near), (right, far), (left, far))
            trim.add([(x, d, ramp_height(d) - offset) for offset in (0, .003) for x, d in corners],
                     ((0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))
            x = right
        graded_quad(stone, x, inner, near, far)
        current_depth = far
    graded_quad(stone, -inner, inner, current_depth, RAMP_TOE - .035)
    for side in (-1, 1):
        x = side * RAMP_EDGE
        wall = ((x, THRESHOLD, STREET_HEIGHT - .008), (x, RAMP_TOE, STREET_HEIGHT - .008),
                (x, RAMP_TOE, ramp_height(RAMP_TOE)), (x, THRESHOLD, RAMP_HEAD))
        stone.add(wall if side > 0 else tuple(reversed(wall)), ((0, 1, 2, 3),))
    for x0, x1 in ((-REGISTRATION["frontLength"] / 2, -.78), (.78, REGISTRATION["frontLength"] / 2)):
        trim.box(x0, x1, -.05, .07, 0, .13)
    return [stone.object("graded_stone_approach", finishes["paving"]),
            trim.object("pavement_and_plinth_borders", finishes["border"]),
            lights.object("eighteen_pavement_lights", finishes["light"])]


def visible_steps(finishes):
    stone, mats, metal = (Batch() for _ in range(3))
    stone.box(-.76, .76, FIRST_STEP, THRESHOLD, STREET_HEIGHT - .01, LANDING)
    for index in range(5):
        front = FIRST_STEP - index * TREAD
        top = LANDING + (index + 1) * RISER
        stone.box(-.76, .76, front - TREAD, front, STREET_HEIGHT - .01, top)
        metal.box(-.74, .74, front - .030, front - .004, top, top + .002)
    end = FIRST_STEP - 5 * TREAD
    top = LANDING + 5 * RISER
    stone.box(-.76, .76, end - .58, end, STREET_HEIGHT - .01, top)
    mats.box(-.48, .48, -.76, -.45, LANDING, LANDING + .010)
    mats.box(-.46, .46, end - .51, end - .08, top, top + .012)
    for x in (-.71, .71):
        for index in (0, 2, 4):
            depth = FIRST_STEP - (index + .5) * TREAD
            base = LANDING + (index + 1) * RISER
            metal.box(x - .012, x + .012, depth - .014, depth + .014, base, base + .84)
        a, b = FIRST_STEP - .5 * TREAD, FIRST_STEP - 4.5 * TREAD
        height = LANDING + RISER + .84
        metal.prism(x - .023, x + .023, ((b, height + 4 * RISER - .032), (a, height - .032),
                                         (a, height + .022), (b, height + 4 * RISER + .022)))
    return [stone.object("five_visible_internal_treads", finishes["stone"]),
            mats.object("landing_mats", finishes["border"]), metal.object("nosing_and_handrails", finishes["iron"])]


def sign_lettering():
    letters = Batch()
    font = bpy.data.objects["SAR_V102_school_name"].data.font
    graph = bpy.context.evaluated_depsgraph_get()
    for body, width, center in (("SARDINIA", .664, 3.457), ("HOUSE", .488, 3.270)):
        curve = bpy.data.curves.new(PREFIX + "temporary_letter_source", "FONT")
        curve.body, curve.font, curve.resolution_u, curve.extrude = body, font, 3, 0
        obj = bpy.data.objects.new(curve.name, curve)
        bpy.data.collections[COLLECTION].objects.link(obj)
        bpy.context.view_layer.update()
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        coords = [v.co.copy() for v in mesh.vertices]
        range_x, range_y = (sorted(v[i] for v in coords) for i in (0, 1))
        scale_x, scale_y = width / (range_x[-1] - range_x[0]), .095 / (range_y[-1] - range_y[0])
        center_x, center_y = ((r[0] + r[-1]) / 2 for r in (range_x, range_y))
        faces = [tuple(p.vertices) for p in mesh.polygons]
        for side in (-1, 1):
            letters.add([(SIGN_X + side * .025, (SIGN_BASE + SIGN_TOP) / 2 + (p.x - center_x) * scale_x * side,
                          center + (p.y - center_y) * scale_y) for p in coords], faces)
        evaluated.to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)
    return letters


def hanging_sign(finishes):
    sign, bracket = Batch(), Batch()
    half = (SIGN_TOP - SIGN_BASE) / 2
    profile = [(SIGN_BASE + i * half / 5, 3.123 + .087 * ((i - 5) / 5) ** 2) for i in range(11)]
    sign.prism(SIGN_X - .023, SIGN_X + .023, [*profile, (SIGN_TOP, 3.639), (SIGN_BASE, 3.639)])
    sign.box(SIGN_X - .033, SIGN_X + .033, SIGN_BASE - .021, SIGN_TOP + .021, 3.617, 3.653)
    bracket.box(SIGN_X - .052, SIGN_X + .052, -.057, .063, 3.695, 3.946)
    for height in (3.738, 3.911):
        bracket.box(SIGN_X - .014, SIGN_X + .014, .037, SIGN_TOP + .040, height, height + .023)
    for d in (SIGN_BASE + .09, SIGN_TOP - .11):
        bracket.box(SIGN_X - .010, SIGN_X + .010, d - .012, d + .012, 3.641, 3.744)
    for d in (.28, .50, .72, .94, 1.16, 1.38, 1.60):
        # Rings lie in the plane of the bracket and connect its two rails.
        ring = [(d + .070 * math.cos(i * math.tau / 12), 3.831 + .084 * math.sin(i * math.tau / 12)) for i in range(12)]
        inner = [(d + .053 * math.cos(i * math.tau / 12), 3.831 + .067 * math.sin(i * math.tau / 12)) for i in range(12)]
        bracket.ring(SIGN_X - .013, SIGN_X + .013, ring, inner)
    return [sign.object("curved_hanging_sign", finishes["iron"]),
            bracket.object("projecting_iron_bracket", finishes["iron"]),
            sign_lettering().object("silver_sign_lettering", finishes["lettering"])]


def construct():
    material = bpy.data.materials
    finishes = {"timber": finish("warm_stained_timber", (.21, .096, .044), .44),
                "clear": finish("neutral_clear_door_glass", (.28, .32, .31), .15, opacity=.29),
                "stone": material["SAR_V119_stone"], "bronze": material["SAR_V119_bronze"],
                "paving": finish("worn_gray_approach", (.292, .290, .277), .89),
                "border": finish("charcoal_granite", (.064, .066, .063), .83),
                "light": finish("smoked_pavement_glass", (.127, .151, .144), .34),
                "iron": finish("matte_cast_iron", (.044, .047, .045), .62, metal=.15),
                "lettering": finish("satin_silver_lettering", (.63, .62, .56), .48, metal=.28)}
    objects = [retained_batch(name, role, indices) for name, (role, indices) in ARCHIVE.items()]
    objects += doorway(finishes) + approach(finishes) + visible_steps(finishes) + hanging_sign(finishes)
    return objects, [value for value in finishes.values() if value.name.startswith(PREFIX)]


def verify_fit():
    update_scene()
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()

    def floor(x, depth, start):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, world(x, depth, start), -UP, distance=2.5)
        assert hit, (x, depth, start)
        return obj.name, point.z

    for x, depth in LIGHT_CENTERS:
        for offset in (-.018, 0, .018):
            name, z = floor(x + offset, depth, .26)
            assert name == PREFIX + "eighteen_pavement_lights" and abs(z - ramp_height(depth) + .0015) < 2e-5
    for depth in (-.305, -.05, .23, .70, .82):
        # The front is 1.40m wide and narrows between the stone jambs.
        edge = .56 if depth < .12 else .632
        for x in (-edge, -.25, 0, .25, edge):
            name, z = floor(x, depth, .22)
            assert name == PREFIX + "graded_stone_approach" and abs(z - ramp_height(depth)) < 2e-5, (x, depth, name, z)
    for x in (-.62, 0, .62):
        name, z = floor(x, RAMP_TOE + .025, .11)
        assert name == DATUM and abs(z - STREET_HEIGHT) < 2e-5, (name, z)
    for index in range(5):
        depth = FIRST_STEP - (index + .5) * TREAD
        for x in (-.54, -.27, 0, .27, .54):
            name, z = floor(x, depth, 1.03)
            assert name == PREFIX + "five_visible_internal_treads" and abs(z - LANDING - (index + 1) * RISER) < 2e-5
    for side in (-1, 1):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, world(0, -.477, 1.67), side * AXIS, distance=.80)
        assert hit and obj.name == PREFIX + "recessed_timber_joinery" and abs(abs(local(point)[0]) - .60) < 2e-5
    for x in (-.48, -.14, .14, .48):
        for height in (.5, 1.1, 1.65, 2.18):
            hit, _, _, _, obj, _ = scene.ray_cast(graph, world(x, .4, height), -OUTWARD, distance=.90)
            assert hit and obj.name == PREFIX + "door_glazing", (x, height, obj.name if hit else None)

    brick = bpy.data.objects[PREFIX + "retained_brick_frontage"]
    tree = BVHTree.FromObject(brick, graph)
    for z in (3.705, 3.80, 3.925):
        inv = brick.matrix_world.inverted()
        hit = tree.ray_cast(inv @ world(SIGN_X, .12, z), inv.to_3x3() @ -OUTWARD, .25)[0]
        assert hit is not None and -.058 < local(brick.matrix_world @ hit)[1] < .064, z
    sign = bpy.data.objects[PREFIX + "curved_hanging_sign"]
    surround = [bpy.data.objects[name] for name in ("SAR_D5_front119_stone", "SAR_D5_front119_roof")]
    sign_back = min(local(sign.matrix_world @ vertex.co)[1] for vertex in sign.data.vertices)
    canopy_front = max(local(obj.matrix_world @ v.co)[1] for obj in surround for v in obj.data.vertices)
    gap = round(sign_back - canopy_front, 4)
    assert gap >= .030, gap
    for source, (role, indices) in ARCHIVE.items():
        original = bpy.data.objects[source]
        assert original.hide_render and retained_surfaces(bpy.data.objects[PREFIX + role]) == retained_surfaces(original, old_vertices(original, indices))
    return {"doorClearWidthM": 1.20, "rampWidthM": 1.40, "thresholdLipM": .012,
            "pavementLights": 18, "pavementLightProbes": 54, "slopeProbes": 25,
            "approachStitchProbes": 3, "interiorTreads": 5, "treadProbes": 25,
            "doorGlassProbes": 16, "signAnchorProbes": 3, "signCanopyClearanceM": gap,
            "originalRetainedBatches": len(ARCHIVE)}


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)


def build():
    open_source()
    OUT.mkdir(exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    evidence = [{"path": str((REFS / name).relative_to(ROOT)), "sha256": digest,
                 "url": url, "captureDate": date, "subject": subject}
                for name, digest, url, date, subject in SOURCES]
    assert all(sha(ROOT / item["path"]) == item["sha256"] for item in evidence)
    originals = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].all_objects}
    objects, materials = construct()
    archive()
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == value for name, value in originals.items())
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    for obj in objects:
        obj.data.calc_loop_triangles()
    write(OUT / "audit.json", {"version":298, "building":"SAR", "destinationCollection":COLLECTION,
        "baselineSha256":BASE_SHA, "componentPath":str(component.relative_to(ROOT)), "componentSha256":sha(component),
        "addedObjects":[obj.name for obj in objects], "archivedObjects":list(ARCHIVE), "changedObjects":[],
        "addedFingerprints":{obj.name:object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings":{obj.name:[mat.name for mat in obj.data.materials] for obj in objects},
        "newMaterialGraphs":{mat.name:material_fingerprint(mat) for mat in materials},
        "sourceHashes":{item["path"]:item["sha256"] for item in evidence}, "sources":evidence,
        "survey":GUIDE, "fit":fit, "triangles":sum(len(obj.data.loop_triangles) for obj in objects),
        "limitations":"2016 entrance survey and 2017 sign photograph with the portal confirmed in a 2022 street image. "
        "Depths, profiles, timber colour, glazing optics, ramp gradient and stair risers are estimates. The reconstructed landing and stair cover only the photographed space visible from the door."})
    print("Sardinia House component saved", fit, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    collection = bpy.data.collections[COLLECTION]
    scene = review_scene(collection, {"frame":{"right":list(-AXIS), "outward":list(OUTWARD)}})
    scene.collection.objects.link(bpy.data.objects[DATUM])
    target = world(-.05, .01, 2.18)
    scene.camera.location = world(-3.85, 9.5, 3.48)
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = 6.50
    scene.render.resolution_x, scene.render.resolution_y = 1000, 900
    views = {}

    def render(label):
        file = OUT / f"{label}-sardinia-entrance.png"
        scene.render.filepath = str(file)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(file.relative_to(ROOT))] = sha(file)

    render("before")
    with bpy.data.libraries.load(str(component)) as (_, selected):
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        for slot, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        collection.objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    archive()
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    assert verify_fit() == audit["fit"]
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {"status":"passed-sardinia-entry-fresh-reopen",
        "freshBlenderProcess":True, "baselineSha256":BASE_SHA, "componentSha256":audit["componentSha256"],
        "fit":audit["fit"], "views":views})


if __name__ == "__main__":
    build()

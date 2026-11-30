"""Photo-register the south entrance of Parish Hall within its existing brick bays."""
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v295.blend"
BASE_SHA = "44e2f63071e215ba1db938c66a3cedb436d278fddd70c8f3ca8872d304d84c06"
OUT = NATIVE / "parish-entrance296"
OWNER = "PAR_EXTERIOR"
PREFIX = "PAR296_"
STREET = "STREET227_Asphalt_clipped_beneath_retained_stone"
PIERS = "PAR_D5_portal_brick_pier_brick"
ARCHIVE = (
    "GLASS181_PAR_NEXT_EXTERIOR180_D5_portal_lower_glass_glass",
    "GLASS181_PAR_NEXT_EXTERIOR180_D5_portal_fanlight_glass",
    "PAR_D5_portal_metal_jamb_metal", "PAR_D5_portal_door_rail_metal",
    "PAR_D5_portal_threshold_stone", "PAR_D5_door_handle_metal",
    "PAR_D5_portal_stone_capital_stone", "PAR_NEXT_D5_fanlight_mullion_frame",
)
GUIDE = "https://www.accessable.co.uk/london-school-of-economics/london-school-of-economics/access-guides/parish-hall"
ESTATE = "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate"
AZURE = "https://phoenixstoragelive.blob.core.windows.net/sectionimages/"
PHOTO_DIR = "data/collections/parish-entrance296/"
SOURCES = (
    (PHOTO_DIR + "survey-front.jpg",
     "729b57811d8612cfd645e25cd22275a569482804fa34c183850b0efe0f59ea7c",
     AZURE + "6e134fe4-b088-d042-8601-08a865b60fce", "2018-05-29", "Double portal and stone band"),
    (PHOTO_DIR + "survey-approach.jpg",
     "ae85a9eb0c04efeffdd6bbdf0ccd330d3fa92ebe64af03b4d413a842a0b76e9d",
     AZURE + "351cd28c-80fa-eb4b-b51a-a3dc289d279d", None, "Charcoal inset and slope"),
    (PHOTO_DIR + "survey-reveals.jpg",
     "e33e2b0136b2875258a2a3b3dbb3bc785931d5aa8b14c356df1b8e7f231739f0",
     AZURE + "81f056e0-af93-d54b-8716-ce6c6f5b2a7b", "2018-05-29", "Dark green leaf, brick reveal and push plate"),
    (PHOTO_DIR + "survey-mat-and-stair.jpg",
     "1d7557974138c2123b22899e286deedf0ea9d86726fe5e8b929d0e8281980c80",
     AZURE + "abd28d83-5cff-1140-b860-0084c19796be", "2018-05-29", "Low lip, ribbed mat and visible stair"),
    ("data/建筑图片/PAR_Parish Hall/01_建筑实拍/exteriors_lse_estate_021.jpg",
     "589acb2fe5a666f42a86128091c502a1d7d08ecc42382615286782d9eb3abc14",
     ESTATE, None, "Single opaque and glazed portals, paired fanlights"),
)
SCENE = "00_CAMPUS_COMPLETE"
UP = Vector((0, 0, 1))
OUTWARD = Vector((0.24640773236751556, 0.9691662192344666, 0))
RIGHT = Vector((-OUTWARD.y, OUTWARD.x, 0))
ORIGIN = Vector((-45.64951705932617, -2.6588637828826904, 0)) - RIGHT * 18.12459
BAYS = ((-1.895, -.355), (.355, 1.895))
ACTIVE = (.66, 1.42)
GLAZED = ((.462, .604), (.708, 1.372), (1.476, 1.790))
GLASS_DEPTH = -.440
TOE, GRADE, SLOPE_HEAD, LIP = .115, .024, .053, .012
FLOOR = SLOPE_HEAD + LIP
HEAD = 2.57
STAIR_START, RISER, TREAD, STEPS = -1.17, .136, .248, 7
BOX_FACES = ((0, 1, 2, 3), (7, 6, 5, 4), (4, 5, 1, 0),
             (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3))


def world(x, depth, z):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * z


def local(point):
    shift = point - ORIGIN
    return shift.dot(RIGHT), shift.dot(OUTWARD), point.z


class Batch:
    """One web-friendly mesh per finish and architectural role."""
    def __init__(self):
        self.points = []
        self.faces = []

    def surface(self, points, faces):
        start = len(self.points)
        self.points.extend(world(*p) for p in points)
        self.faces.extend(tuple(start + index for index in face) for face in faces)

    def block(self, x0, x1, back, front, bottom, near_top, rear_top=None):
        rear_top = near_top if rear_top is None else rear_top
        self.surface(((x0, back, bottom), (x1, back, bottom), (x1, front, bottom), (x0, front, bottom),
                      (x0, back, rear_top), (x1, back, rear_top), (x1, front, near_top),
                      (x0, front, near_top)), BOX_FACES)

    def box(self, low, high):
        self.block(low[0], high[0], low[1], high[1], low[2], high[2])

    def pane(self, x0, x1, depth, z0, z1):
        self.surface(((x0, depth, z0), (x1, depth, z0), (x1, depth, z1), (x0, depth, z1)),
                     ((0, 1, 2, 3),))

    def object(self, role, material):
        mesh = bpy.data.meshes.new(PREFIX + role)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.materials.append(material)
        mesh.update()
        uv = mesh.uv_layers.new(name="SurfaceUV")
        for face in mesh.polygons:
            points = [mesh.vertices[i].co for i in face.vertices]
            axis = (points[1] - points[0]).normalized()
            across = face.normal.cross(axis)
            for loop, point in zip(face.loop_indices, points):
                uv.data[loop].uv = ((point - points[0]).dot(axis), (point - points[0]).dot(across))
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.data.collections[OWNER].objects.link(obj)
        return obj


def finish(role, color, roughness, opacity=None, metallic=0):
    material = bpy.data.materials.new(PREFIX + role)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    surface = material.node_tree.nodes["Principled BSDF"]
    surface.inputs["Base Color"].default_value = material.diffuse_color
    surface.inputs["Roughness"].default_value = roughness
    surface.inputs["Metallic"].default_value = metallic
    if opacity is not None:
        surface.inputs["Alpha"].default_value = opacity
        surface.inputs["Transmission Weight"].default_value = .83
        surface.inputs["IOR"].default_value = 1.47
        material["webOpacity"] = opacity
        material.surface_render_method = "DITHERED"
    return material


def joinery(paint, panel, metal, clear):
    frame, wood, inset, pulls, panes = (Batch() for _ in range(5))
    # The left leaf sits behind both original masonry edges.
    left, right = BAYS[0]
    for a, b in ((left, left + .14), (right - .14, right)):
        frame.box((a, -.515, FLOOR), (b, -.345, HEAD))
    frame.box((left + .14, -.498, HEAD - .14), (right - .14, -.346, HEAD))
    a, b = left + .14, right - .14
    wood.box((a + .009, -.467, FLOOR + .014), (b - .009, -.377, HEAD - .146))
    x0, x1 = a + .11, b - .11
    for z0, z1 in ((.23, .94), (1.10, 1.70), (1.86, 2.31)):
        inset.box((x0, -.378, z0), (x1, -.355, z1))
        for lo, hi in ((x0 - .025, x0 + .015), (x1 - .015, x1 + .025)):
            wood.box((lo, -.356, z0 - .017), (hi, -.337, z1 + .017))
        for low in (z0 - .016, z1 - .012):
            wood.box((x0 + .012, -.356, low), (x1 - .012, -.337, low + .028))
    pull = b - .097
    pulls.box((pull - .016, -.318, .995), (pull + .016, -.283, 1.285))
    for z in (1.007, 1.242):
        pulls.box((pull - .018, -.394, z), (pull + .018, -.305, z + .035))

    # The documented clear width fits within the larger masonry opening.
    left, right = BAYS[1]
    for a, b in ((left, .462), (.604, ACTIVE[0]), (ACTIVE[1], 1.476), (1.79, right)):
        frame.box((a, -.490, FLOOR), (b, -.384, HEAD))
    for a, b in ((.661, .708), (1.372, 1.419)):
        wood.box((a, -.478, FLOOR + .006), (b, -.399, HEAD - .075))
    for z0, z1 in ((FLOOR, .174), (2.468, HEAD)):
        frame.box((.462, -.482, z0), (1.79, -.396, z1))
    for a, b in GLAZED:
        panes.pane(a, b, GLASS_DEPTH, .174, 2.468)
    pulls.box((1.397, -.375, .950), (1.42, -.333, 1.29))
    for z in (.96, 1.255):
        pulls.box((1.397, -.419, z), (1.42, -.350, z + .026))
    pulls.box((.180, .012, .985), (.305, .044, 1.152))
    inset.box((.192, .047, 1.004), (.293, .054, 1.133))
    return [frame.object("olive_frames", paint), wood.object("panelled_leaf_and_glazed_leaf_stiles", paint),
            inset.object("recessed_leaf_panels_and_paddle", panel), pulls.object("pulls_and_push_pad", metal),
            panes.object("single_leaf_and_fixed_lights_glass", clear)]


def upper_lights(paint, glass, plaster):
    frames, panes, backing = (Batch() for _ in range(3))
    z0, z1 = 2.78, 3.345
    for a, b in BAYS:
        for z in (2.729, z1):
            frames.box((a, -.238, z), (b, -.114, z + .052))
        cuts = (a, a + (b - a) / 3, a + 2 * (b - a) / 3, b)
        for x in cuts:
            frames.box((max(x - .027, a), -.222, z0), (min(x + .027, b), -.112, z1))
        for x0, x1 in zip(cuts, cuts[1:]):
            panes.pane(x0 + .027, x1 - .027, -.181, z0, z1)
        backing.box((a + .006, -.826, z0 - .043), (b - .006, -.806, z1 + .022))
    return [frames.object("paired_fanlight_joinery", paint), panes.object("paired_fanlight_glass", glass),
            backing.object("limited_fanlight_backings", plaster)]


def approach_and_visible_stair(asphalt, plaster, metal):
    approaches, threshold, cream, treads, nosings, band = (Batch() for _ in range(6))
    stone = bpy.data.materials["PAR_V66_stone"]
    iron = bpy.data.materials["PAR_V66_metal"]
    for a, b in BAYS:
        approaches.block(a + .006, b - .006, -.425, TOE, .003, GRADE, SLOPE_HEAD)
        threshold.box((a + .007, -.491, SLOPE_HEAD - .002), (b - .007, -.419, FLOOR))
    band.box((-2.249, -.225, HEAD), (2.249, .079, 2.730))
    left, right = BAYS[1]
    cream.box((left - .021, -3.02, .002), (left + .025, -.35, 2.71))
    cream.box((right - .025, -3.02, .002), (right + .021, -.35, 2.71))
    cream.box((left - .021, -3.032, .02), (right + .021, -2.994, 2.72))
    cream.box((left, -3.02, 2.55), (right, -.469, 2.71))
    treads.box((left + .026, -2.995, .002), (right - .026, -.492, FLOOR))
    for i in range(13):
        depth = -.610 - .042 * i
        nosings.box((.487, depth - .012, FLOOR), (1.781, depth + .005, FLOOR + .0035))
    x0, x1 = .502, 1.75
    for index in range(STEPS):
        near = STAIR_START - index * TREAD
        z = FLOOR + (index + 1) * RISER
        treads.box((x0, -2.997, FLOOR), (x1, near, z))
        nosings.box((x0 + .13, near - .034, z), (x1 - .13, near + .001, z + .003))
        for a, b in ((x0, x0 + .13), (x1 - .13, x1)):
            nosings.box((a, near - TREAD, z), (b, near + .001, z + .003))
    return [approaches.object("charcoal_recessed_approaches", asphalt), threshold.object("low_metal_thresholds", metal),
            band.object("continuous_portal_stone_band", stone), cream.object("limited_stair_reveal", plaster),
            treads.object("visible_stair_and_landing", stone), nosings.object("tread_nosings_and_mat_ribs", iron)]


def placed_lettering(material):
    curve = bpy.data.curves.new(PREFIX + "lettering_source", "FONT")
    curve.body = "LSE\nPARISH HALL"
    curve.align_x = "CENTER"
    curve.space_line = .92
    curve.size = .145
    text = bpy.data.objects.new(PREFIX + "glass_manifestation", curve)
    bpy.data.collections[OWNER].objects.link(text)
    text.location = world(1.04, GLASS_DEPTH + .001, 1.486)
    text.rotation_euler = Matrix((RIGHT, UP, OUTWARD)).transposed().to_euler()
    curve.materials.append(material)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(text.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    obj = bpy.data.objects.new(PREFIX + "glass_lettering", mesh)
    obj.matrix_world = text.matrix_world
    bpy.data.collections[OWNER].objects.link(obj)
    bpy.data.objects.remove(text, do_unlink=True)
    bpy.data.curves.remove(curve)
    return obj


def construct():
    paint = finish("olive_joinery", (.091, .104, .073), .64)
    panel = finish("olive_leaf_panel", (.069, .079, .056), .72)
    asphalt = finish("matte_charcoal_approach", (.084, .082, .074), .91)
    plaster = finish("warm_cream_plaster", (.53, .436, .288), .89)
    metal = finish("patinated_threshold_metal", (.183, .171, .146), .56, metallic=.24)
    clear = finish("neutral_door_glass", (.68, .72, .68), .17, .30)
    fanlight = finish("muted_fanlight_glass", (.55, .582, .465), .19, .53)
    lettering = finish("soft_glass_manifestation", (.55, .557, .527), .82, .52)
    objects = (joinery(paint, panel, metal, clear) + upper_lights(paint, fanlight, plaster)
               + approach_and_visible_stair(asphalt, plaster, metal) + [placed_lettering(lettering)])
    return objects, (paint, panel, asphalt, plaster, metal, clear, fanlight, lettering)


def hit(scene, graph, start, direction, distance):
    found, p, normal, _, obj, _ = scene.ray_cast(graph, start, direction, distance=distance)
    assert found, tuple(start)
    return obj.name, local(p), normal


def verify_fit():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    graph = bpy.context.evaluated_depsgraph_get()
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    frame = bpy.data.objects[PREFIX + "olive_frames"]
    for depth in (-.412, -.462):
        for z in (.45, 1.14, 2.09):
            inside = world(sum(ACTIVE) / 2, depth, z)
            for direction, edge in zip((-RIGHT, RIGHT), ACTIVE):
                found, point, _, _ = frame.ray_cast(inside, direction, distance=.60)
                assert found and abs(local(point)[0] - edge) < .0001, (depth, z, edge)
    grade_count = glass_count = 0
    backing_depths = []
    for x in (-2.071, -.175, .175, 2.062):
        name, p, _ = hit(scene, graph, world(x, .48, .60), -OUTWARD, .65)
        assert name == PIERS and abs(p[1] - .01) < .0001, (name, p)
    for a, b in BAYS:
        for x in (a + .225, (a + b) / 2, b - .225):
            for d in (TOE + .020, .02, -.22, -.30):
                name, point, _ = hit(scene, graph, world(x, d, .225), -UP, .5)
                expected = GRADE + (SLOPE_HEAD - GRADE) * max(0, TOE - d) / (TOE + .425)
                assert abs(point[2] - expected) < .0002, (name, point, expected)
                assert (name == PREFIX + "charcoal_recessed_approaches") == (d <= TOE)
                grade_count += 1
            name, point, _ = hit(scene, graph, world(x, -.488, .225), -UP, .5)
            assert name == PREFIX + "low_metal_thresholds" and abs(point[2] - FLOOR) < .0001, (name, point)
            grade_count += 1
    for a, b in GLAZED:
        for x in (a + .027, b - .027):
            for z in (.37, .72, 1.16, 2.19):
                name, p, normal = hit(scene, graph, world(x, .58, z), -OUTWARD, 1.15)
                assert name == PREFIX + "single_leaf_and_fixed_lights_glass", (x, z, name, p)
                assert abs(p[1] - GLASS_DEPTH) < .0001 and normal.dot(OUTWARD) > .999
                name, back, _ = hit(scene, graph, world(x, GLASS_DEPTH - .002, z), -OUTWARD, 2.67)
                assert name in {PREFIX + "visible_stair_and_landing", PREFIX + "limited_stair_reveal",
                                PREFIX + "tread_nosings_and_mat_ribs"}, (name, back)
                assert -.54 > back[1] >= -3.04, (name, back)
                backing_depths.append(back[1] - GLASS_DEPTH)
                glass_count += 1
    for i in range(STEPS):
        depth = STAIR_START - (i + .5) * TREAD
        name, p, _ = hit(scene, graph, world(1.08, depth, 2.2), -UP, 2.4)
        assert name == PREFIX + "visible_stair_and_landing"
        assert abs(p[2] - (FLOOR + (i + 1) * RISER)) < .0001
    assert bpy.data.materials[PREFIX + "neutral_door_glass"]["webOpacity"] == .30
    return {"originalBrickPierProbes": 4, "connectedGradeProbes": grade_count,
            "rightLeafClearOpeningM": .76, "thresholdLipM": LIP, "glassAndBackingPairs": glass_count,
            "nearestBackingFromGlazingM": round(abs(max(backing_depths)), 4),
            "sampledStairTreads": STEPS, "newTextures": 0}


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage295/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def archive():
    for name in ARCHIVE:
        ob = bpy.data.objects[name]
        assert not ob.hide_render
        ob.hide_render = True
        set_layer_hidden(ob, True)


def build():
    open_source()
    component = OUT / "component.blend"
    OUT.mkdir(exist_ok=True)
    assert not component.exists()
    source_hashes = {path: digest for path, digest, *_ in SOURCES}
    assert all(sha(ROOT / name) == digest for name, digest in source_hashes.items())
    collection = bpy.data.collections[OWNER]
    originals = {o.name: object_fingerprint(o) for o in collection.all_objects}
    objects, materials = construct()
    archive()
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == key for name, key in originals.items())
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    for ob in objects:
        ob.data.calc_loop_triangles()
    write(OUT / "audit.json", {
        "version": 296, "building": "PAR", "baselineSha256": BASE_SHA,
        "destinationCollection": OWNER, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedObjects": [obj.name for obj in objects],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in objects},
        "newMaterialGraphs": {m.name: material_fingerprint(m) for m in materials},
        "sourceHashes": source_hashes, "sourceUrls": [GUIDE, ESTATE],
        "evidence": [{"path": p, "imageUrl": url, "captureDateExif": date, "subject": subject}
                     for p, _, url, date, subject in SOURCES],
        "triangleCount": sum(len(ob.data.loop_triangles) for ob in objects), "fit": fit,
        "scope": "South entry: olive panelled left leaf, recessed glazed right leaf, paired lights, stone head, sloped approach and the visible stair.",
        "limitations": "AccessAble reports 0.76m clear width and a lip up to 0.02m. The estimated model lip is 0.012m. Three survey photos carry 2018 metadata, and the Estate photo date is unknown. Frame subdivisions, slope run, limited stair reconstruction and finishes are estimated. The room study, upper facade and street mesh are preserved.",
    })
    print("PAR296_SAVED", fit, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    collection = bpy.data.collections[OWNER]
    before = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    prior_materials = set(bpy.data.materials.keys())
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    scene.collection.objects.link(bpy.data.objects[STREET])
    target = world(.20, -.04, 2.36)
    scene.camera.location = world(-2.25, 9.2, 3.70)
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = 7.15
    scene.render.resolution_x, scene.render.resolution_y = 980, 820
    sun = next(ob for ob in scene.collection.objects if ob.type == "LIGHT")
    sun.rotation_euler = (target - world(-2, 6, 9)).to_track_quat("-Z", "Y").to_euler()
    views = {}

    def render(label):
        path = OUT / (label + "-south-entry.png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    with bpy.data.libraries.load(str(component)) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        collection.objects.link(obj)
    archive()
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == key for name, key in before.items())
    assert all(object_fingerprint(obj) == audit["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == key
               for name, key in audit["newMaterialGraphs"].items())
    for material in list(bpy.data.materials):
        if material.name not in prior_materials and material.name not in audit["newMaterialGraphs"] and not material.users:
            bpy.data.materials.remove(material)
    assert set(bpy.data.materials.keys()) - prior_materials == set(audit["newMaterialGraphs"])
    assert verify_fit() == audit["fit"]
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-parish-south-entry-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "fit": audit["fit"], "views": views, "retainedExteriorOriginalsChecked": len(before),
    })


if __name__ == "__main__":
    build()

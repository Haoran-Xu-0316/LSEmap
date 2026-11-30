"""Register the photographed St Clement's main entrance into the retained facade."""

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
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sal_entrance293 import face_shape
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v293.blend"
BASE_SHA = "e4d072ce35ad01cc31acee1cd47d040378f79d3ebb7b5549db50e04215822302"
OUT = NATIVE / "stc-exterior294"
SOURCE = ROOT / "data/collections/stc-main-entry294/sources.json"
OWNER = "STC_EXTERIOR"
PREFIX = "STC294_"
PLINTH = "STC197_FINISH_STC_D5_ground_plinth_stone"
SCREEN = "STC197_FINISH_GLASS181_STC_D5_entry_rear_glass_glass"
ARCHIVE = (PLINTH, SCREEN, "STC_D5_entry_door_jamb_frame", "STC_D5_entry_door_frame_frame",
           "STC_D5_door_kickplate_metal", "STC_D5_door_pull_metal")

# The entrance camera and the surviving fascia register this facade-local frame.
ORIGIN = Vector((1.9068203417821792, -27.88347163685877, 0))
OUTWARD = Vector((-0.36569246649742126, -0.9307357668876648, 0))
RIGHT = Vector((-OUTWARD.y, OUTWARD.x, 0))
DOWN = Vector((0, 0, -1))
RAMP = (0.0, 1.38)
OPENING = (0.325, 1.225)
LEAVES = ((0.049, 0.257), (0.330, 1.220))
SILL = 0.081
DOOR_HEAD = 2.58
HEADER = 2.855
GLASS = -0.725
RAIL = 1.324
BOX_FACES = ((0, 1, 2, 3), (7, 6, 5, 4), (4, 5, 1, 0), (5, 6, 2, 1), (6, 7, 3, 2), (7, 4, 0, 3))


def world(x, d, z):
    return ORIGIN + x * RIGHT + d * OUTWARD + Vector((0, 0, z))


def local(point):
    delta = point - ORIGIN
    return delta.dot(RIGHT), delta.dot(OUTWARD), point.z


def solid(low, high):
    x0, d0, z0 = low
    x1, d1, z1 = high
    return [(x, d, z) for z in (z0, z1) for x, d in ((x0, d0), (x1, d0), (x1, d1), (x0, d1))]


class Surface:
    def __init__(self):
        self.vertices = []
        self.faces = []

    def add(self, vertices, faces):
        start = len(self.vertices)
        self.vertices.extend(world(*p) for p in vertices)
        self.faces.extend(tuple(start + index for index in face) for face in faces)

    def box(self, low, high):
        self.add(solid(low, high), BOX_FACES)

    def pane(self, left, right, bottom, top):
        self.add(((left, GLASS, bottom), (right, GLASS, bottom), (right, GLASS, top), (left, GLASS, top)), ((0, 1, 2, 3),))

    def object(self, role, material):
        mesh = bpy.data.meshes.new(PREFIX + role)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        mesh.materials.append(material)
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.data.collections[OWNER].objects.link(obj)
        return obj


def finish(role, color, roughness, metal=0, opacity=None):
    material = bpy.data.materials.new(PREFIX + role)
    material.use_nodes = True
    material.diffuse_color = (*color, 1)
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if opacity is not None:
        material["webOpacity"] = opacity
        shader.inputs["Transmission Weight"].default_value = 0.78
        shader.inputs["Alpha"].default_value = opacity
        shader.inputs["IOR"].default_value = 1.47
        material.surface_render_method = "DITHERED"
    return material


def plinth_run(source):
    """Only the original orthogonal stone bar crossing the doorway is in scope."""
    points = [local(source.matrix_world @ v.co) for v in source.data.vertices]
    selected = {i for i, (_, d, z) in enumerate(points)
                if abs(z) < 0.00002 or abs(z - 0.21) < 0.00002
                if abs(d + 0.425) < 0.00005 or abs(d - 0.045) < 0.00005}
    faces = [f for f in source.data.polygons if set(f.vertices) <= selected]
    assert len(selected) == 8 and len(faces) == 6
    x0, x1 = min(points[i][0] for i in selected), max(points[i][0] for i in selected)
    assert x0 < RAMP[0] and x1 > RAMP[1]
    return selected, x0, x1


def retained_plinth():
    source = bpy.data.objects[PLINTH]
    run, x0, x1 = plinth_run(source)
    original_elsewhere = sorted(face_shape(source.data, f) for f in source.data.polygons if run.isdisjoint(f.vertices))
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + "plinth_with_main_entry_opening"
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(run)], context="VERTS")
    uv_layers = [mesh.loops.layers.uv[name] for name in mesh.loops.layers.uv.keys()]
    travelled_faces = []
    inverse = source.matrix_world.inverted()
    for a, b in ((x0, RAMP[0]), (RAMP[1], x1)):
        coordinates = solid((a, -0.425, 0), (b, 0.045, 0.21))
        vertices = [mesh.verts.new(inverse @ world(*point)) for point in coordinates]
        for indices in BOX_FACES:
            face = mesh.faces.new([vertices[i] for i in indices])
            travelled_faces.append(face)
            corners = [world(*coordinates[i]) for i in indices]
            axis = (corners[1] - corners[0]).normalized()
            across = (corners[-1] - corners[0]).normalized()
            for loop, point in zip(face.loops, corners):
                for layer in uv_layers:
                    loop[layer].uv = ((point - corners[0]).dot(axis), (point - corners[0]).dot(across))
    mesh.faces.index_update()
    replaced_faces = {face.index for face in travelled_faces}
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.data.update()
    assert sorted(face_shape(obj.data, f) for f in obj.data.polygons if f.index not in replaced_faces) == original_elsewhere
    bpy.data.collections[OWNER].objects.link(obj)
    obj["originalObject"] = PLINTH
    obj["webGeometrySource"] = geometry_policy_name(source)
    return obj


def door_assembly(silver, clear, smoke, plaster):
    fixed, leaves, light_glass, dark_glass, handles = (Surface() for _ in range(5))
    for a, b in ((0.012, 0.045), (0.264, OPENING[0]), (OPENING[1], 1.276)):
        fixed.box((a, -0.77, SILL), (b, -0.665, DOOR_HEAD + 0.035))
    fixed.box((0.012, -0.77, DOOR_HEAD), (1.276, -0.666, DOOR_HEAD + 0.050))
    for a, b in LEAVES:
        for x0, x1 in ((a, a + 0.041), (b - 0.041, b)):
            leaves.box((x0, -0.756, SILL + 0.008), (x1, -0.681, DOOR_HEAD - 0.008))
        for z0, z1 in ((SILL + 0.008, SILL + 0.078),
                       (RAIL - 0.033, RAIL + 0.034), (DOOR_HEAD - 0.058, DOOR_HEAD - 0.008)):
            leaves.box((a + 0.041, -0.756, z0), (b - 0.041, -0.681, z1))
        light_glass.pane(a + 0.040, b - 0.040, RAIL + 0.033, DOOR_HEAD - 0.057)
        dark_glass.pane(a + 0.040, b - 0.040, SILL + 0.077, RAIL - 0.032)
    for z0 in (1.045, 1.286):
        handles.box((0.340, -0.687, z0), (0.359, -0.608, z0 + 0.026))
    handles.box((0.340, -0.627, 1.045), (0.359, -0.601, 1.312))
    reveal, sensor, sign_backing = Surface(), Surface(), Surface()
    reveal.box((1.276, -0.755, SILL), (1.49, -0.660, HEADER))
    reveal.box((-0.116, -0.755, 0.055), (0.012, -0.663, HEADER))
    reveal.box((0.010, -0.762, DOOR_HEAD + 0.05), (1.276, -0.674, HEADER))
    sensor.box((0.496, -0.67, DOOR_HEAD + 0.014), (0.80, -0.648, DOOR_HEAD + 0.043))
    sensor.box((1.367, -0.66, 1.003), (1.424, -0.639, 1.129))
    sign_backing.box((-1.132, -0.810, 0.05), (-0.116, -0.714, HEADER))
    return [fixed.object("aluminium_jambs", silver), leaves.object("unequal_door_leaves", silver),
            light_glass.object("clear_upper_panes", clear), dark_glass.object("smoke_lower_panes", smoke),
            handles.object("main_leaf_pull", silver), reveal.object("cream_door_surround", plaster),
            sensor.object("sensor_and_card_reader", bpy.data.materials["STC11_metal"]),
            sign_backing.object("opaque_information_panel_backing", bpy.data.materials["STC11_stone"])]


def entrance_surfaces(plaster, silver):
    approach, floor, walls, sill, carpet = (Surface() for _ in range(5))
    left, right = RAMP
    approach.add(((left, -0.688, 0.043), (right, -0.688, 0.043), (right, 0.29, 0.043), (left, 0.29, 0.043),
                  (left, -0.688, 0.074), (right, -0.688, 0.074), (right, 0.29, 0.0504), (left, 0.29, 0.0504)), BOX_FACES)
    sill.box((0.012, -0.775, 0.068), (1.276, -0.686, SILL))
    floor.box((-0.016, -2.63, 0.038), (1.45, -0.773, 0.081))
    carpet.box((0.047, -1.42, 0.0814), (1.253, -0.779, 0.084))
    # Only the short pale wall and floor glimpsed behind the open leaf are modelled.
    walls.box((-0.075, -2.70, 0.072), (0.002, -0.77, 2.74))
    walls.box((1.407, -2.70, 0.072), (1.48, -0.67, 2.74))
    walls.box((-0.075, -2.63, 2.635), (1.48, -0.77, 2.735))
    walls.box((-0.075, -2.70, 0.06), (1.48, -2.62, 2.73))
    stone = bpy.data.materials["STC11_stone"]
    return [approach.object("sloping_stone_approach", stone), sill.object("slim_threshold", silver),
            floor.object("vestibule_floor", stone), walls.object("short_cream_vestibule", plaster),
            carpet.object("recessed_dark_mat", bpy.data.materials["STC11_shadow"])]


def ray_tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                [tuple(f.vertices) for f in obj.data.polygons])


def verify_fit():
    def obj(role):
        return bpy.data.objects[PREFIX + role]

    def tree(role):
        return ray_tree(obj(role))

    jambs = tree("aluminium_jambs")
    x = sum(OPENING) / 2
    location = world(x, -0.718, 1.016)
    width = sum(jambs.ray_cast(location, direction, 1.0)[3] for direction in (-RIGHT, RIGHT))
    assert abs(width - 0.90) < 0.00003
    blocked = ray_tree(bpy.data.objects[PLINTH])
    clear = tree("plinth_with_main_entry_opening")
    slope = tree("sloping_stone_approach")
    street = ray_tree(bpy.data.objects["SITE194_SITE_V47_Clare_Market"])
    opening, supports = 0, 0
    for x in (0.035, 0.24, 0.49, 0.75, 1.02, 1.34):
        for d in (0.022, -0.075, -0.28, -0.39):
            p = world(x, d, 0.45)
            before = blocked.ray_cast(p, DOWN, 0.5)[0]
            assert before is not None and abs(before.z - 0.21) < 0.00003
            assert clear.ray_cast(p, DOWN, 0.5)[0] is None
            hit = slope.ray_cast(p, DOWN, 0.5)[0]
            assert hit is not None and 0.050 < hit.z < 0.074
            opening += 1
        outside = street.ray_cast(world(x, 0.31, 0.5), DOWN, 0.5)[0]
        leading = slope.ray_cast(world(x, 0.289, 0.5), DOWN, 0.5)[0]
        head = slope.ray_cast(world(x, -0.685, 0.5), DOWN, 0.5)[0]
        assert outside is not None and leading is not None and head is not None
        assert abs(leading.z - outside.z) < 0.001 and 0.020 < head.z - leading.z < 0.026
        supports += 3
    for x in (-3.0, -1.4, 1.58, 3.1):
        for d in (-0.05, -0.3):
            start = world(x, d, .45)
            retained = clear.ray_cast(start, DOWN, 0.45)[0]
            source = blocked.ray_cast(start, DOWN, 0.45)[0]
            assert source is not None and retained is not None and abs(source.z - retained.z) < 0.00003
            supports += 1
    left, right = [local(v.co)[0] for v in obj("sloping_stone_approach").data.vertices[:2]]
    assert abs(right - left - 1.38) < 0.00003
    windows = 0
    walls = tree("short_cream_vestibule")
    for role, levels, opacity in (("clear_upper_panes", (1.56, 1.90, 2.30), .21),
                                   ("smoke_lower_panes", (.40, .77, 1.12), .49)):
        glass = tree(role)
        assert obj(role).data.materials[0]["webOpacity"] == opacity
        for x in (.126, .183, .51, .71, .99, 1.12):
            for z in levels:
                p = world(x, .25, z)
                hit = glass.ray_cast(p, -OUTWARD, 2)[0]
                rear = walls.ray_cast(p, -OUTWARD, 4)[0]
                assert hit is not None and abs(local(hit)[1] - GLASS) < .00002
                assert rear is not None and local(rear)[1] < -2.6
                windows += 1
    sign = tree("opaque_information_panel_backing")
    backing = 0
    for x in (-0.93, -0.56, -0.21):
        for z in (0.61, 0.91, 1.73, 2.65):
            hit = sign.ray_cast(world(x, 0.04, z), -OUTWARD, 1.5)[0]
            assert hit is not None and abs(local(hit)[1] + 0.714) < 0.00002
            backing += 1
    return {"activeDoorOpeningMetres": round(width, 5), "approachWidthMetres": round(right - left, 5),
            "plinthClearanceSamples": opening, "retainedSlabAndApproachContactSamples": supports,
            "glazingAndRearSightlineSamples": windows, "informationPanelBackingSamples": backing,
            "thresholdRiseMetres": round(SILL - 0.074, 4),
            "newTextures": 0}


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage293/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    source = read(SOURCE)
    sources = {photo["file"]: photo["sha256"] for photo in source["photos"]}
    assert all(sha(ROOT / path) == digest for path, digest in sources.items())
    before = {o.name: object_fingerprint(o) for o in bpy.data.collections[OWNER].all_objects}
    assert all(not bpy.data.objects[name].hide_render for name in ARCHIVE)
    silver = finish("satin_aluminium", (0.64, 0.643, 0.608), 0.38, 0.44)
    clear = finish("neutral_clear_glass", (0.51, 0.58, 0.54), 0.15, opacity=.21)
    smoke = finish("smoked_lower_glass", (0.124, 0.153, 0.154), 0.22, opacity=.49)
    plaster = finish("warm_painted_reveal", (0.595, 0.510, 0.393), 0.85)
    owned = [retained_plinth(), *door_assembly(silver, clear, smoke, plaster), *entrance_surfaces(plaster, silver)]
    bpy.context.view_layer.update()
    assert all(object_fingerprint(bpy.data.objects[name]) == value for name, value in before.items())
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(owned), fake_user=True, compress=True)
    for o in owned:
        o.data.calc_loop_triangles()
    write(OUT / "audit.json", {"version": 294, "building": "STC", "baselineSha256": BASE_SHA,
        "destinationCollection": OWNER, "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "archivedObjects": list(ARCHIVE), "addedObjects": [o.name for o in owned], "changedObjects": [],
        "addedFingerprints": {o.name: object_fingerprint(o) for o in owned},
        "replacementMaterialBindings": {o.name: [m.name for m in o.data.materials] for o in owned},
        "webGeometrySources": {o.name: o["webGeometrySource"] for o in owned if o.get("webGeometrySource")},
        "newMaterialGraphs": {m.name: material_fingerprint(m) for m in (silver, clear, smoke, plaster)},
        "sourceHashes": {**sources, str(SOURCE.relative_to(ROOT)): sha(SOURCE)}, "sources": source["photos"],
        "triangleCount": sum(len(o.data.loop_triangles) for o in owned), "fit": fit,
        "scope": "St Clement's Lane main entrance: a measured asymmetric aluminium and glass door, lightly sloped stone approach, local opening through the old continuous plinth, and the photographed short vestibule reveal.",
        "limitations": "0.90m opening and 1.38m approach from AccessAble survey. Height, joinery and finish depths, short interior continuation and threshold rise are photograph-guided estimates. The stepped goods-bay entrance is a separate frontage. No assurance of whole-building interior or accessibility compliance."})
    print("STC294_SAVED", fit, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    collection = bpy.data.collections[OWNER]
    before = {o.name: object_fingerprint(o) for o in collection.all_objects}
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    target = world(0.17, -0.42, 1.87)
    scene.camera.location = world(1.4, 7.1, 3.45)
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = 6.0
    scene.render.resolution_x, scene.render.resolution_y = 960, 750
    sun = next(o for o in scene.collection.objects if o.type == "LIGHT")
    sun.rotation_euler = (target - world(-1.0, 4.1, 6.6)).to_track_quat("-Z", "Y").to_euler()
    views = {}

    def render(label):
        path = OUT / f"{label}-entrance.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    with bpy.data.libraries.load(str(component)) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        for i, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        collection.objects.link(obj)
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name], True)
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == value for name, value in before.items())
    assert all(object_fingerprint(obj) == audit["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == value for name, value in audit["newMaterialGraphs"].items())
    assert verify_fit() == audit["fit"]
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {"status": "passed-stc-main-entrance-fresh-reopen",
        "freshBlenderProcess": True, "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "fit": audit["fit"], "views": views, "retainedExteriorOriginalsChecked": len(before)})


if __name__ == "__main__":
    build()

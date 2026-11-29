"""Reconstruct the photographed Sir Arthur Lewis Building entrance screen."""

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
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sal_structure221 import registration
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v292.blend"
BASE_SHA = "934bcd79bb4a484025a3358780bbd888ccd1a19d1f632ae81a72810d1a059664"
OUT = NATIVE / "sal-exterior293"
REFERENCES = ROOT / "data/collections/sal-exterior-2026"
EXTERIOR = "SAL_EXTERIOR"
PUBLIC = "SAL_PUBLIC_INTERIOR222"
PREFIX = "SAL293_"
ARCHIVE = (
    "SAL_Glass_pavilion_dark_frame", "SAL_Glass_pavilion_name_fascia",
    "SAL_Pavilion_name", "SAL_Glass_pavilion_LSE_sign", "SAL_Pavilion_LSE",
    "GLASS181_SAL_Glass_pavilion_door_glass",
)
ORIGINAL_BY_ROLE = {
    "pavilion_structure": ARCHIVE[0], "fixed_door_jambs": ARCHIVE[0],
    "three_leaf_frames": ARCHIVE[0], "door_and_sidelight_glass": ARCHIVE[5],
    "clear_sign_transom": ARCHIVE[1], "three_stainless_pull_handles": ARCHIVE[0],
    "slim_threshold": ARCHIVE[0], "lse_red_square": ARCHIVE[3],
    "current_building_name": ARCHIVE[2], "lse_badge_letters": ARCHIVE[4],
}
LABEL = "Sir Arthur Lewis Building"
FLOOR = 0.10
DOOR_HEAD = 2.465
GLASS_DEPTH = -2.825
HEAD_DEPTH = -2.834
MANUAL_OPENING = (-1.47, 0.13)
AUTOMATIC_OPENING = (0.275, 1.375)


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage292/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def frame_transform():
    origin, right, inward, bounds = registration()
    assert all(abs(x - y) < 0.00003 for x, y in zip(bounds, (-2.35, 2.35, -2.75, 2.75)))

    def world(x, depth, z):
        return origin + x * right + depth * inward + Vector((0, 0, z))

    def local(point):
        q = point - origin
        return q.dot(right), q.dot(inward), q.z

    return world, local, right, inward


def link(obj):
    for owner in (EXTERIOR, PUBLIC):
        bpy.data.collections[owner].objects.link(obj)
    return obj


class Batch:
    def __init__(self, world):
        self.world = world
        self.vertices = []
        self.faces = []

    def part(self, vertices, faces):
        base = len(self.vertices)
        self.vertices.extend(self.world(*point) for point in vertices)
        self.faces.extend(tuple(base + index for index in face) for face in faces)

    def box(self, low, high):
        x0, y0, z0 = low
        x1, y1, z1 = high
        self.part(
            [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))],
            ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)),
        )

    def pane(self, left, right, depth, sill, head):
        self.part([(left, depth, sill), (right, depth, sill), (right, depth, head), (left, depth, head)], [(0, 1, 2, 3)])

    def pull(self, x, z):
        # Three thin U-handle assemblies with radiused corners and two feet each.
        path = [Vector((GLASS_DEPTH + dy, z + dz)) for dy, dz in (
            (0.02, -0.24), (-0.057, -0.24), (-0.088, -0.216), (-0.088, 0.216),
            (-0.057, 0.24), (0.02, 0.24),
        )]
        vertices, faces = [], []
        sides = 8
        for i, point in enumerate(path):
            tangent = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            edge = Vector((-tangent.y, tangent.x))
            for j in range(sides):
                angle = j * math.tau / sides
                sample = point + edge * (0.015 * math.sin(angle))
                vertices.append((x + 0.015 * math.cos(angle), sample.x, sample.y))
        faces.append(tuple(reversed(range(sides))))
        for i in range(len(path) - 1):
            for j in range(sides):
                next_j = (j + 1) % sides
                a, b = i * sides, (i + 1) * sides
                faces.append((a + j, a + next_j, b + next_j, b + j))
        faces.append(tuple(range(len(vertices) - sides, len(vertices))))
        self.part(vertices, faces)

    def make(self, name, material):
        mesh = bpy.data.meshes.new(PREFIX + name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(material)
        mesh.update()
        return link(bpy.data.objects.new(mesh.name, mesh))


def copy_finish(source, name, color, roughness, opacity=None):
    material = bpy.data.materials[source].copy()
    material.name = PREFIX + name
    material.diffuse_color = (*color, 1)
    shader = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    if opacity is not None:
        shader.inputs["Transmission Weight"].default_value = 0.78
        shader.inputs["Alpha"].default_value = opacity
        shader.inputs["IOR"].default_value = 1.46
        material["webOpacity"] = opacity
        material.surface_render_method = "DITHERED"
    return material


def face_shape(mesh, polygon):
    """Canonical original loops, including the inherited per-corner UV data."""
    values = []
    for index in polygon.loop_indices:
        point = mesh.vertices[mesh.loops[index].vertex_index].co
        uvs = tuple(tuple(layer.uv[index].vector) for layer in mesh.uv_layers)
        values.append((tuple(point), uvs))
    first = min(range(len(values)), key=values.__getitem__)
    return polygon.material_index, tuple(values[first:] + values[:first])


def keep_structural_frame(local):
    original = bpy.data.objects[ARCHIVE[0]]
    assert len(original.data.vertices) == 88 and len(original.data.polygons) == 66
    old_stiles = set(range(56, 88))
    for index in old_stiles:
        x, y, z = local(original.matrix_world @ original.data.vertices[index].co)
        assert abs(x) <= 1.291 and -2.856 <= y <= -2.784 and 0.089 <= z <= 2.811
    restored = original.copy()
    restored.data = original.data.copy()
    restored.name = restored.data.name = PREFIX + "pavilion_structure"
    mesh = bmesh.new()
    mesh.from_mesh(restored.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(old_stiles)], context="VERTS")
    mesh.to_mesh(restored.data)
    mesh.free()
    expected = sorted(face_shape(original.data, face) for face in original.data.polygons if old_stiles.isdisjoint(face.vertices))
    assert len(expected) == 42
    assert sorted(face_shape(restored.data, face) for face in restored.data.polygons) == expected
    return link(restored)


def entrance_screen(world, frame, steel, glass, header):
    fixed, leaves, lower, top, pulls, sill = [Batch(world) for _ in range(6)]
    y0, y1 = -2.869, -2.781
    for a, b in ((-1.57, MANUAL_OPENING[0]), (MANUAL_OPENING[1], AUTOMATIC_OPENING[0]), (AUTOMATIC_OPENING[1], 1.48)):
        fixed.box((a, y0, FLOOR), (b, y1, 2.55))
    fixed.box((-2.34, y0, DOOR_HEAD), (2.34, y1, 2.555))
    fixed.box((-2.34, -2.87, 3.267), (2.34, -2.78, 3.30))
    sill.box((-2.34, -2.87, 0.086), (2.34, -2.695, FLOOR))
    top.pane(-2.34, 2.34, HEAD_DEPTH, 2.555, 3.267)
    lower.pane(-2.34, -1.57, GLASS_DEPTH, FLOOR + 0.008, DOOR_HEAD)
    lower.pane(1.48, 2.34, GLASS_DEPTH, FLOOR + 0.008, DOOR_HEAD)
    mid = sum(MANUAL_OPENING) / 2
    for a, b in ((MANUAL_OPENING[0] + 0.006, mid - 0.006),
                 (mid + 0.006, MANUAL_OPENING[1] - 0.006),
                 (AUTOMATIC_OPENING[0] + 0.006, AUTOMATIC_OPENING[1] - 0.006)):
        for edge in (a, b - 0.06):
            leaves.box((edge, -2.855, FLOOR + 0.012), (edge + 0.06, -2.794, DOOR_HEAD - 0.012))
        for base, height in ((FLOOR + 0.012, 0.106), (DOOR_HEAD - 0.072, 0.060)):
            leaves.box((a + 0.06, -2.855, base), (b - 0.06, -2.794, base + height))
        lower.pane(a + 0.060, b - 0.060, GLASS_DEPTH, FLOOR + 0.118, DOOR_HEAD - 0.072)
    # Show the automatic operator without including the temporary construction above it.
    fixed.box((0.300, -2.885, 2.489), (0.965, -2.869, 2.519))
    for x in (mid - 0.035, mid + 0.035, AUTOMATIC_OPENING[0] + 0.033):
        pulls.pull(x, 1.225)
    return [fixed.make("fixed_door_jambs", frame), leaves.make("three_leaf_frames", frame),
            lower.make("door_and_sidelight_glass", glass), top.make("clear_sign_transom", header),
            pulls.make("three_stainless_pull_handles", steel), sill.make("slim_threshold", steel)]


def flat_lettering(world, body, font, x0, x1, z0, z1, depth, finish, name):
    curve = bpy.data.curves.new(PREFIX + name + "_layout", "FONT")
    curve.body, curve.font, curve.resolution_u = body, font, 3
    layout = bpy.data.objects.new(curve.name, curve)
    bpy.context.scene.collection.objects.link(layout)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(layout.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(layout, do_unlink=True)
    bpy.data.curves.remove(curve)
    x_min, x_max = (fn(v.co.x for v in mesh.vertices) for fn in (min, max))
    z_min, z_max = (fn(v.co.y for v in mesh.vertices) for fn in (min, max))
    for vertex in mesh.vertices:
        x = x0 + (x1 - x0) * (vertex.co.x - x_min) / (x_max - x_min)
        z = z0 + (z1 - z0) * (vertex.co.y - z_min) / (z_max - z_min)
        vertex.co = world(x, depth, z)
    mesh.name = PREFIX + name
    mesh.materials.append(finish)
    mesh.update()
    obj = link(bpy.data.objects.new(mesh.name, mesh))
    obj["appliedSignText"] = body
    return obj


def transom_lettering(world, charcoal):
    badge = Batch(world)
    badge.box((-2.16, HEAD_DEPTH - 0.006, 2.743), (-1.75, HEAD_DEPTH, 3.153))
    red = badge.make("lse_red_square", bpy.data.materials["SAL_LSE_red"])
    roboto = bpy.data.fonts.load(str(ROOT / "web/src/fonts/Roboto-variable.ttf"), check_existing=True)
    name = flat_lettering(world, LABEL, roboto, -1.64, 2.16, 2.777, 3.122, HEAD_DEPTH - 0.001, charcoal, "current_building_name")
    white = flat_lettering(world, "LSE", bpy.data.objects["SAL_Pavilion_LSE"].data.font,
                           -2.10, -1.81, 2.803, 3.090, HEAD_DEPTH - 0.007,
                           bpy.data.materials["SAL_Sign_white"], "lse_badge_letters")
    return [red, name, white]


def mesh_tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices], [tuple(f.vertices) for f in obj.data.polygons])


def verify_fit():
    world, local, right, inward = frame_transform()
    tree = lambda suffix: mesh_tree(bpy.data.objects[PREFIX + suffix])
    jambs = tree("fixed_door_jambs")
    leaf_glass = tree("door_and_sidelight_glass")
    sign_glass = tree("clear_sign_transom")
    threshold = tree("slim_threshold")
    widths, clear_rays = [], 0
    for interval in (MANUAL_OPENING, AUTOMATIC_OPENING):
        target = world(sum(interval) / 2, -2.82, 1.15)
        a, b = (jambs.ray_cast(target, direction, 2.0)[3] for direction in (-right, right))
        width = b + a
        assert abs(width - (interval[1] - interval[0])) < 0.00003
        widths.append(round(width, 5))
    for x in (-1.97, -1.10, -0.23, 0.79, 1.92):
        for z in (0.55, 1.67, 2.31):
            hit = leaf_glass.ray_cast(world(x, -3.08, z), inward, 0.42)[0]
            assert hit is not None and abs(local(hit)[1] - GLASS_DEPTH) < 0.00002
            clear_rays += 1
    for x in (-2.12, -1.3, 0, 1.30, 2.12):
        for z in (2.61, 2.93, 3.22):
            hit = sign_glass.ray_cast(world(x, -3.08, z), inward, 0.42)[0]
            assert hit is not None and abs(local(hit)[1] - HEAD_DEPTH) < 0.00002
            clear_rays += 1
    floor = mesh_tree(bpy.data.objects["SAL221_floor"])
    down = Vector((0, 0, -1))
    supports = 0
    for x in (-1.74, -1.14, -0.4, 0.3, 0.9, 1.60):
        for y, surface in ((-2.79, threshold), (-2.698, floor), (-2.55, floor), (-2.15, floor)):
            hit = surface.ray_cast(world(x, y, 0.25), down, 0.4)[0]
            assert hit is not None and abs(hit.z - FLOOR) < 0.00002
            supports += 1
    handles = tree("three_stainless_pull_handles")
    leaf_frame = tree("three_leaf_frames")
    mid = sum(MANUAL_OPENING) / 2
    for x in (mid - 0.035, mid + 0.035, AUTOMATIC_OPENING[0] + 0.033):
        assert handles.ray_cast(world(x, -3.08, 1.225), inward, 0.4)[0] is not None
        for z in (1.225 - 0.24, 1.225 + 0.24):
            handle = handles.ray_cast(world(x, -3.08, z), inward, 0.4)[0]
            frame = leaf_frame.ray_cast(world(x, -3.08, z), inward, 0.4)[0]
            assert handle is not None and frame is not None
    for name, opacity in (("door_and_sidelight_glass", 0.19), ("clear_sign_transom", 0.22)):
        material = bpy.data.objects[PREFIX + name].data.materials[0]
        assert material["webOpacity"] == opacity and not material.get("webClosedGlazing")
    assert bpy.data.objects[PREFIX + "current_building_name"]["appliedSignText"] == LABEL
    return {"clearDoorWidthsM": widths, "doorLeaves": 3, "transparentSurfaceSamples": clear_rays,
            "stainlessPullHandles": 3, "thresholdAndFloorSupportSamples": supports, "buildingName": LABEL}


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    sources = read(REFERENCES / "sources.json")
    source_paths = [REFERENCES / record["file"] for record in sources["photos"]]
    source_hashes = {str(path.relative_to(ROOT)): sha(path) for path in source_paths}
    assert list(source_hashes.values()) == [record["sha256"] for record in sources["photos"]]
    for path in (REFERENCES / "sources.json", ROOT / "web/src/fonts/Roboto-variable.ttf"):
        source_hashes[str(path.relative_to(ROOT))] = sha(path)

    world, local, _, _ = frame_transform()
    originals = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[EXTERIOR].all_objects}
    assert all(not bpy.data.objects[name].hide_render for name in ARCHIVE)
    door = copy_finish("SAL_Entrance_clear_glass", "low_iron_door_glass", (0.56, 0.64, 0.62), 0.17, 0.19)
    top = copy_finish("SAL_Entrance_clear_glass", "low_iron_transom_glass", (0.60, 0.66, 0.65), 0.19, 0.22)
    charcoal = copy_finish("SAL_Dark_painted_iron", "charcoal_vinyl", (0.026, 0.034, 0.044), 0.58)
    painted = bpy.data.materials["SAL_Dark_painted_iron"]
    steel = bpy.data.materials["SAL221_brushed_stainless_gates"]
    owned = [keep_structural_frame(local), *entrance_screen(world, painted, steel, door, top),
             *transom_lettering(world, charcoal)]
    for obj in owned:
        original = bpy.data.objects[ORIGINAL_BY_ROLE[obj.name.removeprefix(PREFIX)]]
        assert {owner.name for owner in original.users_collection} == {EXTERIOR, PUBLIC}
        obj["originalObject"] = original.name
        obj["webGeometrySource"] = geometry_policy_name(original)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(bpy.data.objects[name]) == value for name, value in originals.items())
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(owned), fake_user=True, compress=True)
    all_names = [obj.name for obj in owned]
    triangles = 0
    for obj in owned:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    report = {
        "version": 293, "building": "SAL", "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "destinationCollection": EXTERIOR,
        "archivedObjects": list(ARCHIVE), "addedObjects": all_names, "changedObjects": [],
        "sharedDisplayCollections": [EXTERIOR, PUBLIC],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in owned},
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in owned},
        "webGeometrySources": {obj.name: obj["webGeometrySource"] for obj in owned},
        "newMaterialGraphs": {m.name: material_fingerprint(m) for m in (door, top, charcoal)},
        "retainedSourceFingerprints": len(originals), "triangleCount": triangles, "newTextures": 0,
        "fit": fit, "sourceHashes": source_hashes, "sources": sources["photos"],
        "scope": "June 2026 photographed glass entrance screen with a manual pair and a single automatic leaf, satin handles, glazed sign transom and the current building name. Both display collections share this assembly.",
        "limitations": "Two opening widths are surveyed. The inherited shell width, side lights, transom dimensions and optical parameters are estimates. Inner doors, roof, temporary scaffolding and unseen areas are outside this component.",
    }
    write(OUT / "audit.json", report)
    print("SAL293_SAVED", fit, triangles, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert sha(ROOT / audit["componentPath"]) == audit["componentSha256"]
    world, _, right, inward = frame_transform()
    before = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[EXTERIOR].all_objects}
    scene = review_scene(bpy.data.collections[EXTERIOR], {"frame": {"right": list(right), "outward": list(-inward)}})
    target = world(0, -2.70, 1.83)
    scene.camera.location = world(0.42, -10.3, 2.01)
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = 6.45
    scene.render.resolution_x, scene.render.resolution_y = 900, 740
    sunlight = next(obj for obj in scene.collection.objects if obj.type == "LIGHT")
    sunlight.rotation_euler = (target - world(-2.5, -9.9, 7.2)).to_track_quat("-Z", "Y").to_euler()
    sunlight.data.energy = 1.9
    views = {}

    def render(label):
        file = OUT / f"{label}-entrance.png"
        scene.render.filepath = str(file)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(file.relative_to(ROOT))] = sha(file)

    render("before")
    with bpy.data.libraries.load(str(ROOT / audit["componentPath"])) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        for i, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        link(obj)
        assert {collection.name for collection in obj.users_collection} == {EXTERIOR, PUBLIC}
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name], True)
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == v for name, v in before.items())
    assert all(object_fingerprint(obj) == audit["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == graph for name, graph in audit["newMaterialGraphs"].items())
    assert verify_fit() == audit["fit"]
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-sal-entrance-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "fit": audit["fit"], "views": views, "originalExteriorObjectsMatch": len(before),
        "replacementDisplayCollections": [EXTERIOR, PUBLIC],
    })


if __name__ == "__main__":
    build()

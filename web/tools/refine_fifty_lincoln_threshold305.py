"""Fit the photographed No. 50 threshold and stair nosings to the accepted campus."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components
from refine_cowdray_exterior299 import snapshot
from refine_portsmouth_drainage299 import BED_Z, STONE_Z, REPLACEMENT as FOOTWAY
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v304-verified/LSE_campus_detailed_v304.blend"
BASE_SHA = "c79eeabecb35e562fa61dff2c531a9b2497efb8bf06fbd224fd96ec17b5a4551"
OUT = ROOT / "result/blender/fifty-lincoln-threshold305"
COMPONENT = OUT / "component.blend"
COLLECTION, PREFIX = "50L_EXTERIOR", "50L305_"
STEP, OLD_NOSINGS = "50L_D5_portal72_step", "50L_D5_portal72_steel"
PANEL, NOSINGS = PREFIX + "gridded_pavement_inset", PREFIX + "rolled_tread_nosings"
IRON, GLASS, STEEL = "SAR298_matte_cast_iron", "SAR298_smoked_pavement_glass", "50L_V72_steel"
PHOTO = "data/建筑图片/50L_50 Lincoln_s Inn Fields/01_建筑实拍/small_round5_50L_handbook-000.png"
REGISTRATION = "result/blender/stage72/fifty-lincoln-portal-audit.json"
SOURCES = (
    (PHOTO, "5201a6882d7adffe478176dcfe4b9406232a4e3362d1cbd5cd251a1c2d212a20",
     "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/Property-and-Space/LSE-Property-Handbook.pdf#page=28",
     "2025/26 handbook, page 28. The photo shows the No. 50 timber door, two rounded metal nosings and the gridded inset in the pavement immediately ahead of them."),
    (REGISTRATION, "3150f84ef68a8160835c36a0684c5c3f56f8b9da7c76621a51e0485749426550", None,
     "Previously assessed portal coordinate frame. Tread dimensions and footway support come from the current native model."),
)
frame = read(ROOT / REGISTRATION)["frame"]
ORIGIN, RIGHT, OUTWARD = (Vector(frame[key]) for key in ("origin", "right", "outward"))
UP = Vector((0, 0, 1))
HALF_WIDTH, INSET_DEPTH, CLEARANCE = .72, .29, .004
COLUMNS, ROWS, BORDER, WEB = 9, 2, .037, .010
SECTION = ((-.085, .005), (-.003, .005), (.013, .001), (.024, -.010), (.027, -.026),
           (.020, -.037), (-.006, -.037), (-.006, -.016), (-.085, -.016))


def world(x, depth, z):
    return ORIGIN + x * RIGHT + depth * OUTWARD + z * UP


def local(point):
    offset = point - ORIGIN
    return offset.dot(RIGHT), offset.dot(OUTWARD), offset.z


def focus_campus():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    focus_campus()


def evidence_records():
    records = [{"path": path, "sha256": digest, "url": url, "captureDate": None, "subject": subject}
               for path, digest, url, subject in SOURCES]
    records[0]["publicationEdition"] = "2025/26"
    assert all(sha(ROOT / item["path"]) == item["sha256"] for item in records)
    return records


def tread_edges():
    stone = bpy.data.objects[STEP]
    assert not stone.hide_render and stone.name in bpy.data.collections[COLLECTION].objects
    result = []
    for part in components(stone):
        xs, ds, zs = zip(*(local(stone.matrix_world @ stone.data.vertices[index].co) for index in part))
        assert abs(min(xs) + max(xs)) < .001 and max(xs) - min(xs) > 1.55
        result.append((round(max(ds), 5), round(max(zs), 5)))
    assert len(result) == 2
    lower, upper = sorted(result, key=lambda edge: edge[1])
    assert .12 < lower[0] - upper[0] < .23 and .11 < upper[1] - lower[1] < .17
    return lower, upper


def insert_axes(treads):
    near = treads[0][0] + .038
    far = near + INSET_DEPTH

    def divisions(start, end, count):
        width = (end - start - 2 * BORDER + WEB) / count
        edges = [start]
        for index in range(count):
            left = start + BORDER + index * width
            edges.extend((left, left + width - WEB))
        return (*edges, end)

    return divisions(-HALF_WIDTH, HALF_WIDTH, COLUMNS), divisions(near, far, ROWS)


def cast(graph, x, depth, z, direction=-UP, distance=1.0):
    hit, point, normal, face, obj, _ = bpy.context.scene.ray_cast(
        graph, world(x, depth, z), direction, distance=distance)
    assert hit, (x, depth, z, tuple(direction))
    return point, normal, face, obj


def check_footway(graph, xs, ds):
    # Seat the inset on the slabs while spanning their chamfers and joints.
    for x in (xs[0], 0, xs[-1]):
        slab_hits = 0
        for depth in (ds[0], (ds[0] + ds[-1]) / 2, ds[-1]):
            point, normal, _, obj = cast(graph, x, depth, .42)
            assert obj.name == FOOTWAY and normal.z > 0 and BED_Z - .0002 < point.z < STONE_Z + .0002, (
                obj.name, point, normal)
            if abs(point.z - STONE_Z) < .0002 and normal.z > .98:
                slab_hits += 1
        assert slab_hits, (x, "no level slab support")


def finish(batch, name):
    obj = batch.finish()
    obj.name = obj.data.name = name
    obj.modifiers.clear()
    obj["scope"] = "No. 50 photographed external stair threshold; proportions estimated"
    return obj


def construct():
    treads = tread_edges()
    xs, ds = insert_axes(treads)
    check_footway(bpy.context.evaluated_depsgraph_get(), xs, ds)
    materials.update({name: bpy.data.materials[name] for name in (IRON, GLASS, STEEL)})
    pavement = Geometry("50L", "inset", IRON)
    tile_faces = []
    for row, (d0, d1) in enumerate(zip(ds, ds[1:])):
        for column, (x0, x1) in enumerate(zip(xs, xs[1:])):
            vertices = [world(x, d, STONE_Z + CLEARANCE)
                        for x, d in ((x0, d0), (x0, d1), (x1, d1), (x1, d0))]
            if row % 2 and column % 2:
                tile_faces.append(len(pavement.faces))
            pavement.add(vertices, [(0, 1, 2, 3)])
    panel = finish(pavement, PANEL)
    panel.data.materials.append(materials[GLASS])
    for index in tile_faces:
        panel.data.polygons[index].material_index = 1

    nosings = Geometry("50L", "nosings", STEEL)
    length = len(SECTION)
    faces = [tuple(reversed(range(length))), tuple(range(length, 2 * length))]
    for index in range(length):
        following = (index + 1) % length
        faces.append((index, following, length + following, length + index))
    for (depth, z), half_width in zip(treads, (.68, .70)):
        vertices = [world(x, depth + d, z + dz) for x in (-half_width, half_width) for d, dz in SECTION]
        nosings.add(vertices, faces)
    return [panel, finish(nosings, NOSINGS)]


def archive():
    old = bpy.data.objects[OLD_NOSINGS]
    assert not old.hide_render and old.name in bpy.data.collections[COLLECTION].objects
    old.hide_render = True
    set_layer_hidden(old, True)
    focus_campus()


def verify_fit():
    focus_campus()
    old = bpy.data.objects[OLD_NOSINGS]
    assert old.hide_render and old.hide_get()
    panel, nosings = (bpy.data.objects[name] for name in (PANEL, NOSINGS))
    assert list(panel.data.materials.keys()) == [IRON, GLASS]
    assert list(nosings.data.materials.keys()) == [STEEL] and len(components(nosings)) == 2
    graph = bpy.context.evaluated_depsgraph_get()
    treads = tread_edges()
    xs, ds = insert_axes(treads)
    tile_centres = [((left + right) / 2, (near + far) / 2)
                    for left, right in zip(xs[1::2], xs[2::2])
                    for near, far in zip(ds[1::2], ds[2::2])]
    frame_midpoints = [((left + right) / 2, (ds[0] + ds[-1]) / 2)
                       for left, right in zip(xs[::2], xs[1::2])]
    gaps = []
    for x, depth in (*tile_centres, *frame_midpoints):
        top, normal, index, obj = cast(graph, x, depth, .42)
        assert obj.name == PANEL and normal.z > .98, (x, depth, obj.name)
        assert obj.data.polygons[index].material_index == int((x, depth) in tile_centres)
        support, ground_normal, _, ground = cast(graph, x, depth, top.z - .001, distance=.02)
        assert ground.name == FOOTWAY and ground_normal.z > 0 and BED_Z - .0002 < support.z < STONE_Z + .0002
        gap = top.z - support.z
        assert CLEARANCE - .001 < gap < CLEARANCE + (STONE_Z - BED_Z) + .001, gap
        gaps.append(gap)
    for depth, z in treads:
        for x, name in ((-.77, STEP), (-.46, NOSINGS), (0, NOSINGS), (.46, NOSINGS), (.77, STEP)):
            point, _, _, obj = cast(graph, x, depth + .10, z - .019, -OUTWARD, .14)
            projected = local(point)[1] - depth
            expected = .026 if name == NOSINGS else 0
            assert obj.name == name and abs(projected - expected) < .0015, (x, z, obj.name, projected)
    for obj in (panel, nosings):
        obj.data.calc_loop_triangles()
    return {"treadsRetained": len(treads), "roundedNosings": 2, "treadSectionRayChecks": 10,
            "insetRowsEstimated": ROWS, "insetColumnsEstimated": COLUMNS, "insetFaceProbeCount": len(gaps),
            "insetWidthM": 2 * HALF_WIDTH, "insetDepthM": INSET_DEPTH,
            "insetToFootwayMinMaxM": [round(min(gaps), 5), round(max(gaps), 5)],
            "footwaySupportObject": FOOTWAY,
            "triangles": sum(len(obj.data.loop_triangles) for obj in (panel, nosings))}


def build():
    open_source()
    evidence = evidence_records()
    assert not COMPONENT.exists()
    added = construct()
    archive()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 305, "building": "50L", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in added], "archivedObjects": [OLD_NOSINGS], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in added},
        "newMaterialGraphs": {}, "reusedMaterialGraphs": {
            name: material_fingerprint(bpy.data.materials[name]) for name in (IRON, GLASS, STEEL)},
        "sourceHashes": {item["path"]: item["sha256"] for item in evidence}, "sources": evidence,
        "fit": fit, "triangles": fit["triangles"],
        "limitations": ["Panel dimensions, cell count and tread metal profiles are estimates from the handbook photograph.",
                        "Only the visibly gridded panel surface is represented. The original purpose and construction below the footway require inspection."],
    })
    print("50L305_COMPONENT_SAVED", fit, flush=True)


def append_component(audit):
    assert sha(COMPONENT) == audit["componentSha256"]
    materials_before = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    for name in set(bpy.data.materials.keys()) - materials_before:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    archive()


def render_pair(audit):
    scene = bpy.data.scenes.new(PREFIX + "threshold_review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    ground = bpy.data.objects[audit["fit"]["footwaySupportObject"]]
    if ground.name not in scene.objects:
        scene.collection.objects.link(ground)
    bpy.context.window.scene = scene
    target = world(.04, .27, .51)
    camera_data = bpy.data.cameras.new(PREFIX + "camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = world(-1.95, 4.82, 1.17)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens, scene.camera = 55, camera
    scene.world = bpy.data.worlds.new(PREFIX + "daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.74, .79, .87, 1)
    sky.inputs["Strength"].default_value = .7
    sun = bpy.data.lights.new(PREFIX + "sun", "SUN")
    sun.energy, sun.angle = 2.0, .22
    light = bpy.data.objects.new(sun.name, sun)
    scene.collection.objects.link(light)
    light.rotation_euler = (target - world(-4.0, 7, 8)).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "CYCLES"
    scene.cycles.device, scene.cycles.samples = "CPU", 10
    scene.cycles.use_denoising = True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 860, 510
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.render.image_settings.file_format = "PNG"
    views = {}
    for label in ("before", "after"):
        bpy.data.objects[OLD_NOSINGS].hide_render = label == "after"
        for name in audit["addedObjects"]:
            bpy.data.objects[name].hide_render = label == "before"
        path = OUT / f"{label}-threshold.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    evidence_records()
    assert audit["baselineSha256"] == BASE_SHA and audit["archivedObjects"] == [OLD_NOSINGS]
    before = snapshot()
    names = set(before["objects"])
    visibility = {name: (bpy.data.objects[name].hide_viewport, bpy.data.objects[name].hide_get()) for name in names}
    images = set(bpy.data.images.keys())
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    after = snapshot()
    assert set(after["objects"]) == names | set(audit["addedObjects"])
    for name, state in before["objects"].items():
        assert after["objects"][name] == (state | {"hidden": True} if name == OLD_NOSINGS else state), name
        if name != OLD_NOSINGS:
            obj = bpy.data.objects[name]
            assert (obj.hide_viewport, obj.hide_get()) == visibility[name], name
    assert all(before[field] == after[field] for field in ("materials", "rooms", "campusRooms"))
    assert set(bpy.data.images.keys()) == images
    print("50L305_FRESH_GEOMETRY_PASSED", fit, flush=True)
    views = render_pair(audit)
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-fifty-lincoln-threshold-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views,
        "originalObjectsProtected": len(names), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]),
    })
    print("50L305_COMPONENT_REOPENED", flush=True)


if __name__ == "__main__":
    build()

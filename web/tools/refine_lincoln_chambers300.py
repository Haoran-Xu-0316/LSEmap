"""Correct the eight photographed sash openings flanking Lincoln Chambers' centre bay."""

import sys
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components
from refine_cowdray_exterior299 import snapshot
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v299-verified/LSE_campus_detailed_v299.blend"
BASE_SHA = "44e3a608596f1b79b67d85f6f39ff7730158a7ad61e7b81723fb0ec6e76f4ee9"
OUT = ROOT / "result/blender/lincoln-chambers300"
COMPONENT = OUT / "component.blend"
COLLECTION, PREFIX = "LCH_EXTERIOR", "LCH300_"
BRICK_WALLS = tuple("LCH203_brick_" + part for part in ("heads", "piers", "spandrels"))
OLD_GLASS = "LCH203_sash_glass"
ARCHIVE = BRICK_WALLS + ("LCH203_sash_jambs", "LCH203_sash_rails", "LCH203_upper_sash_bars", OLD_GLASS)
REGISTRATION = "result/blender/lch_exterior148/audit.json"
SOURCES = (
    ("data/collections/lincoln-review/lse-volunteer-may2025.jpg",
     "72d559254bfb8703e01f0a6dc1994a38f51c183d79f95433412a972046a3f3eb",
     "https://blogs.lse.ac.uk/vcb/2025/09/22/welcome-to-lse-or-welcome-back/",
     "LSE Volunteer Centre, published 22 September 2025. Image filename indicates May 2025. Recessed sashes and lower brick fields."),
    ("data/collections/lincoln-chambers300/portsmouth-frontage-2022-12-04.jpg",
     "6d2f5bd2aeefbede58e1f37afa2541832531fd79fab827accd2c4d03de194375",
     "https://commons.wikimedia.org/wiki/File:Lincoln_Chambers,_Portsmouth_Street,_December_2022.jpg",
     "No Swan So Fine, CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/), 4 December 2022. Upper stone fields, leaded upper lights and paired sash rails. Original photograph, unmodified."),
    (REGISTRATION, "befb97c041133c770c418031ba57a647f054bf96d336c9eec1d83e7f79d13ec2", None,
     "Earlier accepted facade axes. Opening measurements come from the current native mesh."),
)
LISTING = "https://historicengland.org.uk/listing/the-list/list-entry/1227132"
MATERIAL_NAMES = {role: "LCH203_material_" + material for role, material in (
    ("painted_sash_frames", "frame"), ("sash_glass", "glass"), ("upper_light_leading", "black_iron"))}
STONE = "LCH203_material_stone"
BRICK = "LCH203_material_brick"
WALL_FACE, STONE_START = .04, 7.55
OUTER_FACE, LINING_WIDTH = -.045, .052
SASH_WIDTH, SASH_DEPTH = .039, .033
PANE_THICKNESS, LEAD_WIDTH = .016, .012
SASH_FACES = (-.082, -.066)
PANE_OFFSET = .022
LEAD_OFFSET = .005

registration = read(ROOT / REGISTRATION)["registration"]
ORIGIN, AXIS, OUTWARD = (Vector(registration[key]) for key in ("origin", "axis", "normal"))
UP = Vector((0, 0, 1))


def world(x, depth, z):
    return ORIGIN + AXIS * x + OUTWARD * depth + UP * z


def local(point):
    delta = point - ORIGIN
    return delta.dot(AXIS), delta.dot(OUTWARD), delta.z


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate_campus()


def activate_campus():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def openings():
    glass = bpy.data.objects[OLD_GLASS]
    vertices = [local(glass.matrix_world @ v.co) for v in glass.data.vertices]
    bounds = []
    for part in components(glass):
        assert len(part) == 8
        x, depth, z = zip(*(vertices[index] for index in part))
        assert abs(max(depth) + .08) < .0001 and abs(min(depth) + .12) < .0001
        bounds.append(tuple(round(value, 5) for value in (min(x), max(x), min(z), max(z))))
    assert len(bounds) == 8 and sum(bottom >= STONE_START for _, _, bottom, _ in bounds) == 4
    return sorted(bounds)


def ring(batch, limits, width, front, back):
    left, right, bottom, top = limits
    outer = ((left, bottom), (right, bottom), (right, top), (left, top))
    inner = ((left + width, bottom + width), (right - width, bottom + width),
             (right - width, top - width), (left + width, top - width))
    vertices = [world(x, depth, z) for depth in (front, back) for x, z in (*outer, *inner)]
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        faces.extend(((i, 4 + i, 4 + j, j), (8 + i, 8 + j, 12 + j, 12 + i),
                      (8 + i, i, j, 8 + j), (12 + i, 12 + j, 4 + j, 4 + i)))
    batch.add(vertices, faces)
    return left + width, right - width, bottom + width, top - width


def box(batch, left, right, bottom, top, front, back):
    outline = ((left, bottom), (right, bottom), (right, top), (left, top))
    vertices = [world(x, depth, z) for depth in (front, back) for x, z in outline]
    faces = ((3, 2, 1, 0), (4, 5, 6, 7), (4, 0, 1, 5), (5, 1, 2, 6), (6, 2, 3, 7), (7, 3, 0, 4))
    batch.add(vertices, faces)


def panels(opening):
    left, right, bottom, top = opening
    centre = (bottom + top) / 2
    return ((left + LINING_WIDTH, right - LINING_WIDTH, bottom + LINING_WIDTH, centre),
            (left + LINING_WIDTH, right - LINING_WIDTH, centre, top - LINING_WIDTH))


def intervals(low, high, count):
    return [low + (high - low) * index / count for index in range(count + 1)]


def add_leading(batch, pane, front):
    left, right, bottom, top = pane
    columns, rows = intervals(left, right, 4), intervals(bottom, top, 4)
    half = LEAD_WIDTH / 2
    back = front - .009
    for z in rows[1:-1]:
        box(batch, left, right, z - half, z + half, front, back)
    for x in columns[1:-1]:
        for index, (low, high) in enumerate(zip(rows, rows[1:])):
            bottom_edge = low + half if index else low
            top_edge = high - half if index < len(rows) - 2 else high
            box(batch, x - half, x + half, bottom_edge, top_edge, front, back)


def wall_finish(source_name):
    """Reuse the accepted mesh and UVs and change only upper disconnected blocks."""
    source = bpy.data.objects[source_name]
    assert list(source.data.materials.keys()) == [BRICK] and not source.modifiers
    replacement = source.copy()
    replacement.data = source.data.copy()
    replacement.name = PREFIX + source_name.removeprefix("LCH203_")
    replacement.data.name = replacement.name
    replacement["originalObject"] = source_name
    replacement["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(replacement)
    replacement.data.materials.append(bpy.data.materials[STONE])
    upper = {index for part in components(source)
             if min(source.data.vertices[i].co.z for i in part) > STONE_START - .0001
             for index in part}
    for face in replacement.data.polygons:
        face.material_index = int(all(index in upper for index in face.vertices))
    assert {face.material_index for face in replacement.data.polygons} == {0, 1}
    return replacement


def construct():
    materials.update({role: bpy.data.materials[name] for role, name in MATERIAL_NAMES.items()})
    groups = [Geometry("LCH", role, role) for role in MATERIAL_NAMES]
    paint, glass, lead = groups
    for opening in openings():
        ring(paint, opening, LINING_WIDTH, OUTER_FACE, -.159)
        for panel, front in zip(panels(opening), SASH_FACES):
            pane = ring(paint, panel, SASH_WIDTH, front, front - SASH_DEPTH)
            left, right, bottom, top = pane
            pane_front = front - PANE_OFFSET
            box(glass, left - .002, right + .002, bottom - .002, top + .002,
                pane_front, pane_front - PANE_THICKNESS)
            if front == SASH_FACES[1]:
                add_leading(lead, pane, pane_front + LEAD_OFFSET)
    result = [wall_finish(name) for name in BRICK_WALLS]
    for geometry, role in zip(groups, MATERIAL_NAMES):
        obj = geometry.finish()
        obj.name = PREFIX + role
        obj.data.name = obj.name
        obj.modifiers.clear()
        result.append(obj)
    return result


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert obj.name in bpy.data.collections[COLLECTION].objects and not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)
    activate_campus()


def verify_fit():
    """First-hit, pane clearance and finish checks in the live campus scene."""
    activate_campus()
    assert all(bpy.data.objects[name].hide_render and bpy.data.objects[name].hide_get() for name in ARCHIVE)
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()

    def ray(x, depth, z, distance):
        return scene.ray_cast(graph, world(x, depth, z), -OUTWARD, distance=distance)

    def front(x, z, role, depth, material=None):
        hit, point, normal, face, obj, _ = ray(x, .40, z, .80)
        assert hit and obj.name == PREFIX + role and abs(local(point)[1] - depth) < .00013, (x, z, role, obj, local(point))
        assert normal.dot(OUTWARD) > .999, (obj.name, face, normal)
        if material:
            assert obj.data.materials[obj.data.polygons[face].material_index].name == material

    counts = Counter()
    for opening in openings():
        left, right, bottom, top = opening
        upper_floor = bottom >= STONE_START
        front((left + right) / 2, top + .15, "brick_heads", WALL_FACE, STONE if upper_floor else BRICK)
        counts["upperStoneHeadProbes" if upper_floor else "lowerBrickHeadProbes"] += 1
        front(left + LINING_WIDTH / 2, (bottom + top) / 2, "painted_sash_frames", OUTER_FACE)
        counts["recessedBoxFrameProbes"] += 1
        for panel, face, row_count in zip(panels(opening), SASH_FACES, (3, 4)):
            p_left, p_right, p_bottom, p_top = panel
            front(p_left + SASH_WIDTH / 2, (p_bottom + p_top) / 2, "painted_sash_frames", face)
            counts["recessedSashStileProbes"] += 1
            columns = intervals(p_left + SASH_WIDTH, p_right - SASH_WIDTH, 4)
            rows = intervals(p_bottom + SASH_WIDTH, p_top - SASH_WIDTH, row_count)
            centre_x = [(a + b) / 2 for a, b in zip(columns, columns[1:])]
            centre_z = [(a + b) / 2 for a, b in zip(rows, rows[1:])]
            glass_depth = face - PANE_OFFSET
            for x in centre_x:
                for z in centre_z:
                    front(x, z, "sash_glass", glass_depth)
                    assert not ray(x, glass_depth - PANE_THICKNESS - .004, z, .80)[0], (x, z)
                    counts["clearPaneProbes"] += 1
            if row_count == 4:
                for x in columns[1:-1]:
                    for z in centre_z:
                        front(x, z, "upper_light_leading", glass_depth + LEAD_OFFSET)
                        counts["verticalLeadProbes"] += 1
                for z in rows[1:-1]:
                    for x in centre_x:
                        front(x, z, "upper_light_leading", glass_depth + LEAD_OFFSET)
                        counts["horizontalLeadProbes"] += 1

    triangles = 0
    faces = Counter()
    for obj in bpy.data.collections[COLLECTION].objects:
        if not obj.name.startswith(PREFIX):
            continue
        mesh = obj.data
        assert not obj.hide_render and not obj.hide_get() and mesh.uv_layers and not obj.modifiers
        assert all(face.area > 1e-9 for face in mesh.polygons)
        assert not any(node.type == "TEX_IMAGE" for material in mesh.materials for node in material.node_tree.nodes)
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        if obj.name == PREFIX + "upper_light_leading":
            for face in mesh.polygons:
                faces[tuple(sorted(tuple(round(c, 6) for c in mesh.vertices[i].co) for i in face.vertices))] += 1
    assert max(faces.values()) == 1 and triangles < 3000, triangles
    return dict(counts, windows=8, upperLeadColumns=4, upperLeadRows=4,
                baselineBoxFrameProjectionM=.020, candidateBoxFrameRecessM=round(WALL_FACE - OUTER_FACE, 3),
                clearBehindPaneDistanceM=.80, triangles=triangles)


def source_records():
    evidence = [{"path": file, "sha256": digest, "url": url, "scope": scope}
                for file, digest, url, scope in SOURCES]
    assert all(sha(ROOT / item["path"]) == item["sha256"] for item in evidence)
    return evidence


def build():
    open_source()
    evidence = source_records()
    OUT.mkdir(parents=True, exist_ok=True)
    assert not COMPONENT.exists()
    added = construct()
    archive()
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    bindings = {obj.name: list(obj.data.materials.keys()) for obj in added}
    reused = {mat.name: material_fingerprint(mat) for mat in {m for obj in added for m in obj.data.materials}}
    write(OUT / "audit.json", {
        "version": 300, "building": "LCH", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in added], "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": bindings, "newMaterialGraphs": {},
        "reusedMaterialGraphs": reused,
        "sourceHashes": {item["path"]: item["sha256"] for item in evidence}, "sources": evidence,
        "heritageListing": LISTING, "fit": fit, "triangles": fit["triangles"],
        "limitations": ["Dimensions, frame set-back and lead widths are photographic estimates on retained openings.",
                        "The reference dates substantiate the visible forms. Paint condition and exact colour require survey.",
                        "Only the flanking rectangular sash fields are addressed by this component."],
    })
    print("LCH300_COMPONENT_SAVED", fit, flush=True)


def append_component(audit):
    assert sha(COMPONENT) == audit["componentSha256"]
    baseline_materials = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    for name in set(bpy.data.materials.keys()) - baseline_materials:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    archive()
    assert all(object_fingerprint(bpy.data.objects[name]) == expected
               for name, expected in audit["addedFingerprints"].items())


def render_views(added):
    scene = bpy.data.scenes.new(PREFIX + "frontage_review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    centre = registration["leftStoreCentreX"] / 2
    target = world(centre, 0, 7.35)
    cam = bpy.data.cameras.new(PREFIX + "camera")
    camera = bpy.data.objects.new(cam.name, cam)
    scene.collection.objects.link(camera)
    camera.location = world(centre + 5.2, 23, 7.6)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    cam.type, cam.ortho_scale, scene.camera = "ORTHO", 14.4, camera
    scene.world = bpy.data.worlds.new(PREFIX + "daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.72, .77, .83, 1)
    sky.inputs["Strength"].default_value = .62
    sun = bpy.data.lights.new(PREFIX + "sun", "SUN")
    sun.energy, sun.angle = 2.1, .17
    light = bpy.data.objects.new(sun.name, sun)
    light.rotation_euler = (target - world(centre - 6, 12, 16)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.threads_mode, scene.render.threads = "FIXED", 4
    scene.render.resolution_x, scene.render.resolution_y = 1180, 680
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.render.image_settings.file_format = "PNG"
    views = {}
    for label in ("before", "after"):
        for name in ARCHIVE:
            bpy.data.objects[name].hide_render = label == "after"
        for name in added:
            bpy.data.objects[name].hide_render = label == "before"
        path = OUT / f"{label}-upper-frontage.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2, "Matched views must show a visible change"
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert audit["baselineSha256"] == BASE_SHA and audit["archivedObjects"] == list(ARCHIVE)
    source_records()
    before = snapshot()
    original_names = set(before["objects"])
    visibility = {name: (bpy.data.objects[name].hide_viewport, bpy.data.objects[name].hide_get())
                  for name in original_names}
    images = set(bpy.data.images.keys())
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    after = snapshot()
    expected_names = original_names | set(audit["addedObjects"])
    assert set(after["objects"]) == expected_names, sorted(set(after["objects"]) ^ expected_names)
    for name, state in before["objects"].items():
        assert after["objects"][name] == (state | {"hidden": True} if name in ARCHIVE else state), name
        if name not in ARCHIVE:
            obj = bpy.data.objects[name]
            assert (obj.hide_viewport, obj.hide_get()) == visibility[name], name
    assert all(before[field] == after[field] for field in ("materials", "rooms", "campusRooms"))
    assert set(bpy.data.images.keys()) == images
    print("LCH300_FRESH_GEOMETRY_PASSED", fit, flush=True)
    views = render_views(audit["addedObjects"])
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-lincoln-chambers-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "originalObjectsProtected": len(original_names), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "fit": fit, "views": views,
    })
    print("LCH300_COMPONENT_REOPENED", flush=True)


if __name__ == "__main__":
    build()

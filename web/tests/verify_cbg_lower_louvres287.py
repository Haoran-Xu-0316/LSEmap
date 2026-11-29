"""Append the saved CBG courtyard shade component in a fresh Blender process."""

import json
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "web/tools"), str(ROOT / "web/tests")]
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_cbg_lower_louvres287 import (
    BASE,
    BASE_SHA,
    FRAME_GAP_Z,
    FRAME_PARTS,
    OUT,
    OWNER,
    authoring_frame,
    room_memberships,
    sha,
)
from refine_portsmouth_exterior207 import material_fingerprint
from verify_cbg274 import groups, signature, tree


def frame_transforms():
    origin, x_axis, y_axis = authoring_frame()

    def local(point):
        offset = point - origin
        return (offset.dot(x_axis), offset.dot(y_axis), offset.z)

    def world(point):
        return origin + x_axis * point[0] + y_axis * point[1] + Vector((0, 0, point[2]))

    return local, world, y_axis


def target(part):
    low, high = part["low"], part["high"]
    return (
        low[0] >= -42.00004
        and high[0] <= -29.99996
        and high[1] < 0
        and low[2] > 4.3
        and high[2] < 11.85
    )


def closed_part(obj, part):
    faces = part["faces"]
    directed = Counter(
        (a, b)
        for face in faces
        for a, b in zip(
            list(face.vertices),
            list(face.vertices)[1:] + list(face.vertices)[:1],
            strict=True,
        )
    )
    assert all(
        count == 1 and directed[(b, a)] == 1 for (a, b), count in directed.items()
    )
    assert len(part["vertices"]) - len(directed) // 2 + len(faces) == 2
    centre = sum(
        (obj.data.vertices[index].co for index in part["vertices"]), Vector()
    ) / len(part["vertices"])
    volume = 0.0
    for face in faces:
        points = [obj.data.vertices[index].co - centre for index in face.vertices]
        volume += sum(points[0].dot(a.cross(b)) / 6 for a, b in pairwise(points[1:]))
    assert volume > 0


def clip_height(points, height, above):
    result = []
    previous = points[-1]
    previous_visible = previous[2] >= height if above else previous[2] <= height
    for point in points:
        visible = point[2] >= height if above else point[2] <= height
        if previous_visible != visible:
            fraction = (height - previous[2]) / (point[2] - previous[2])
            result.append(
                tuple(
                    a + fraction * (b - a) for a, b in zip(previous, point, strict=True)
                )
            )
        if visible:
            result.append(point)
        previous, previous_visible = point, visible
    return result


def actual_bridge_faces(obj, selected, local):
    selected_faces = {face.index for part in selected for face in part["faces"]}
    obj.data.calc_loop_triangles()
    coordinates = [local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
    low, high = FRAME_GAP_Z
    faces = []
    for triangle in obj.data.loop_triangles:
        if triangle.polygon_index not in selected_faces:
            continue
        points = [coordinates[index] for index in triangle.vertices]
        above = clip_height(points, low, above=True)
        if len(above) < 3:
            continue
        inside = clip_height(above, high, above=False)
        if len(inside) >= 3:
            faces.append(inside)
    assert faces
    return faces


def prove_batch(row, source, result, local, world, y_axis):
    original, replacement = groups(source, local), groups(result, local)
    old_target = [part for part in original if target(part)]
    new_target = [part for part in replacement if target(part)]
    expected = len(row["spans"])
    assert len(old_target) == 2 * expected and len(new_target) == expected
    old_outside = Counter(
        signature(source, face)
        for part in original
        if not target(part)
        for face in part["faces"]
    )
    new_outside = Counter(
        signature(result, face)
        for part in replacement
        if not target(part)
        for face in part["faces"]
    )
    assert old_outside == new_outside, source.name
    old_tree, new_tree = tree(source), tree(result)
    sample_count = 0
    for part in new_target:
        closed_part(result, part)
        lo, hi = part["low"], part["high"]
        assert abs(lo[2] - 4.3153846) < 0.00002 and abs(hi[2] - 11.8061538) < 0.00002
        points = [
            local(result.matrix_world @ result.data.vertices[index].co)
            for index in part["vertices"]
        ]
        ring = [(x, y) for x, y, z in points if abs(z - lo[2]) < 0.00002]
        assert len(ring) == 4
        centre_x = sum(point[0] for point in ring) / 4
        for z in (7.85, 8.03, 8.25):
            origin = world((centre_x, lo[1] - 0.05, z))
            depth = hi[1] - lo[1] + 0.1
            assert old_tree.ray_cast(origin, y_axis, depth)[0] is None, (source.name, z)
            assert new_tree.ray_cast(origin, y_axis, depth)[0] is not None, (
                result.name,
                z,
            )
            sample_count += 1
    result.data.calc_loop_triangles()
    assert len(result.data.loop_triangles) == row["newTriangles"]
    if not row["concealedFrameRelief"]:
        assert row["oldTriangles"] - row["newTriangles"] == 12 * expected
    return {
        "object": result.name,
        "connectedTwoStoreySolids": expected,
        "originalSplitSolids": len(old_target),
        "unchangedFacesIncludingUVAndNormals": sum(old_outside.values()),
        "clearanceRaysNowHitBlade": sample_count,
        "trianglesRemoved": row["oldTriangles"] - row["newTriangles"],
    }, actual_bridge_faces(result, new_target, local)


def primary_frame_contacts(campus, bridge_faces, local):
    """Report actual existing structural faces touching the new intermediate span."""
    points, faces = [], []
    for face in bridge_faces:
        start = len(points)
        points.extend(face)
        faces.append(tuple(range(start, start + len(face))))
    bridges = BVHTree.FromPolygons(points, faces, epsilon=0)
    contacts = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for obj in campus:
        if not any(token in obj.name for token in FRAME_PARTS):
            continue
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            vertices = [local(evaluated.matrix_world @ v.co) for v in mesh.vertices]
            triangles = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
        finally:
            evaluated.to_mesh_clear()
        targets = BVHTree.FromPolygons(
            vertices, triangles, all_triangles=True, epsilon=0
        )
        hits = bridges.overlap(targets)
        if hits:
            contacts[obj.name] = len(hits)
    return contacts


def render_comparison(campus, audit, world, y_axis):
    scene = bpy.data.scenes.new("CBG287_COURTYARD_REVIEW")
    for obj in campus:
        scene.collection.objects.link(obj)
    scene.world = bpy.data.worlds.new("CBG287_COURTYARD_REVIEW_WORLD")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.78, 0.84, 0.96, 1)
    background.inputs["Strength"].default_value = 0.65
    sun_data = bpy.data.lights.new("CBG287_COURTYARD_REVIEW_SUN", "SUN")
    sun_data.energy, sun_data.angle = 1.7, 0.14
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (
        (y_axis + Vector((0, 0, -0.65))).to_track_quat("-Z", "Y").to_euler()
    )
    camera_data = bpy.data.cameras.new("CBG287_COURTYARD_REVIEW_CAMERA")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = world((-47, -26, 14.5))
    camera.rotation_euler = (
        (world((-35.7, 0, 8.6)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    camera_data.type, camera_data.ortho_scale = "ORTHO", 19
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 18
    scene.render.resolution_x, scene.render.resolution_y = 1050, 820
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    bpy.context.window.scene = scene
    outputs = {}
    for label in ("before", "after"):
        for name in audit["archivedObjects"]:
            bpy.data.objects[name].hide_render = label == "after"
        for name in audit["addedObjects"]:
            bpy.data.objects[name].hide_render = label == "before"
        bpy.context.view_layer.update()
        path = OUT / f"courtyard-l1-l2-{label}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        outputs[str(path.relative_to(ROOT))] = sha(path)
    return outputs


def main():
    assert bpy.app.background and Path(bpy.data.filepath).resolve() == BASE
    audit = json.loads((OUT / "audit.json").read_text())
    component = ROOT / audit["componentPath"]
    assert sha(BASE) == audit["baselineSha256"] == BASE_SHA
    assert sha(component) == audit["componentSha256"]
    assert sha(Path(__file__)) == audit["verificationScriptSha256"]
    assert all(
        sha(ROOT / name) == value for name, value in audit["sourceHashes"].items()
    )
    local, world, y_axis = frame_transforms()
    rooms_before = room_memberships()
    materials_before = set(bpy.data.materials.keys())
    objects_before = set(bpy.data.objects.keys())
    exterior = bpy.data.collections[OWNER]
    public = bpy.data.collections["CBG_PUBLIC_INTERIOR_study"]
    campus = {
        obj
        for obj in set(exterior.all_objects) | set(public.all_objects)
        if not obj.hide_render and obj.type in {"MESH", "FONT", "CURVE", "SURFACE"}
    }
    with bpy.data.libraries.load(str(component), link=False) as (library, imported):
        assert set(audit["addedObjects"]) == set(library.objects)
        imported.objects = list(audit["addedObjects"])
    for obj in imported.objects:
        for slot, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        exterior.objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
        assert obj["webGeometrySource"] == audit["webGeometrySources"][obj.name]
        assert [collection.name for collection in obj.users_collection] == [OWNER]
    for material in list(bpy.data.materials):
        if material.name not in materials_before:
            assert material.users == 0
            bpy.data.materials.remove(material)
    assert materials_before == set(bpy.data.materials.keys())
    for name, value in audit["reusedMaterialGraphs"].items():
        assert material_fingerprint(bpy.data.materials[name]) == value
    assert set(bpy.data.objects.keys()) - objects_before == set(audit["addedObjects"])
    assert room_memberships() == rooms_before

    checks, bridges = [], []
    for row in audit["louvreBatches"]:
        source = bpy.data.objects[row["originalObject"]]
        assert (
            object_fingerprint(source) == row["originalFingerprint"]
            and not source.hide_render
        )
        result = bpy.data.objects[row["object"]]
        check, batch_bridges = prove_batch(row, source, result, local, world, y_axis)
        checks.append(check)
        bridges.extend(batch_bridges)
    contacts = primary_frame_contacts(campus, bridges, local)
    print("CBG287_FRAME_CONTACTS", contacts, flush=True)
    assert not contacts, contacts
    measured_clearance = audit["frameRelief"]["frontY"] - max(
        p[1] for face in bridges for p in face
    )
    assert measured_clearance > 0.0029, measured_clearance
    views = render_comparison(campus | set(imported.objects), audit, world, y_axis)
    for name in audit["archivedObjects"]:
        set_layer_hidden(bpy.data.objects[name], True)
    assert room_memberships() == rooms_before
    assert sha(BASE) == BASE_SHA
    proof = {
        "status": "passed-bounded-candidate",
        "baselineSha256": BASE_SHA,
        "componentSha256": audit["componentSha256"],
        "freshBlenderProcess": True,
        "verificationScriptSha256": sha(Path(__file__)),
        "authoringScriptSha256": audit["authoringScriptSha256"],
        "roomMembershipsProtected": len(rooms_before),
        "newMidLevelPrimaryFrameIntersections": contacts,
        "minimumMeasuredL2RearClearanceM": measured_clearance,
        "actualGeometry": checks,
        "fixedViews": views,
        "wholeNativeSaved": False,
    }
    (OUT / "fresh-process-verification.json").write_text(
        json.dumps(proof, indent=2) + "\n"
    )
    print("CBG287_LOUVRES_REOPENED", proof["componentSha256"], flush=True)


if __name__ == "__main__":
    main()

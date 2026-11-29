"""Verify the saved Portsmouth mesh against v283 faces, corner UVs and surface hits."""

import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/portsmouth285"
PLAN = OUTPUT / "plan.json"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def face_signature(mesh, face):
    corners = tuple(
        (
            tuple(mesh.vertices[mesh.loops[corner].vertex_index].co),
            tuple(tuple(layer.data[corner].uv) for layer in mesh.uv_layers),
        )
        for corner in face.loop_indices
    )
    oriented = min(corners[i:] + corners[:i] for i in range(len(corners)))
    return face.material_index, face.use_smooth, oriented


def world_triangle_index(obj):
    faces = defaultdict(list)
    for face in obj.data.polygons:
        if len(face.vertices) != 3:
            continue
        points = [
            obj.matrix_world @ obj.data.vertices[index].co for index in face.vertices
        ]
        if not all(abs(point.z - 0.05) < 1e-6 for point in points):
            continue
        x, y = (sum(point[d] for point in points) / 3 for d in range(2))
        bucket = face.material_index, round(x, 4), round(y, 4)
        faces[bucket].append((face, points))
    return faces


def interpolate_uv(point, corners, values):
    a, b, c = corners
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = c[0] - a[0], c[1] - a[1]
    px, py = point.x - a[0], point.y - a[1]
    denominator = vx * wy - vy * wx
    along_b = (px * wy - py * wx) / denominator
    along_c = (vx * py - vy * px) / denominator
    return tuple(
        (1 - along_b - along_c) * values[0][i]
        + along_b * values[1][i]
        + along_c * values[2][i]
        for i in range(2)
    )


def verify_new_corners(source, replacement, plan):
    indexed = world_triangle_index(replacement)
    matched = set()
    uv_error = 0.0
    for repair in plan["repairs"]:
        original = source.data.polygons[repair["sourceFace"]]
        for coords in repair["trianglesXY"]:
            u, v = (sum(point[d] for point in coords) / 3 for d in range(2))
            candidates = indexed[(original.material_index, round(u, 4), round(v, 4))]
            for face, points in candidates:
                if face.index in matched:
                    continue
                actual = sorted((point.x, point.y) for point in points)
                errors = [
                    math.dist(point, expected)
                    for point, expected in zip(actual, sorted(coords))
                ]
                if max(errors) <= 0.00001:
                    break
            else:
                raise AssertionError(
                    f"Saved mesh lacks a planned triangle from face {original.index}"
                )
            assert (points[1] - points[0]).cross(points[2] - points[0]).z > 0
            matched.add(face.index)
            for layer in source.data.uv_layers:
                candidate_uv = replacement.data.uv_layers[layer.name]
                values = [layer.data[index].uv for index in original.loop_indices]
                for loop, point in zip(face.loop_indices, points):
                    expected = interpolate_uv(point, repair["sourceCorners"], values)
                    uv_error = max(
                        uv_error, math.dist(expected, candidate_uv.data[loop].uv)
                    )
    assert len(matched) == plan["measurements"]["replacementFaces"]
    assert uv_error < 0.0001, uv_error
    return matched, uv_error


def surface_tree(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    return BVHTree.FromPolygons(
        [obj.matrix_world @ vertex.co for vertex in mesh.vertices],
        [tuple(face.vertices) for face in mesh.loop_triangles],
        all_triangles=True,
    )


def geometry_proof(audit):
    plan = json.loads(PLAN.read_text())
    source = bpy.data.objects[plan["sourceObject"]]
    replacement = bpy.data.objects[plan["replacementObject"]]
    assert object_fingerprint(source) == audit["sourceFingerprint"]
    assert (
        object_fingerprint(replacement) == audit["addedFingerprints"][replacement.name]
    )
    assert source.matrix_world == replacement.matrix_world
    old_indices = {row["sourceFace"] for row in plan["repairs"]}
    new_indices, max_uv_delta = verify_new_corners(source, replacement, plan)
    old = Counter(
        face_signature(source.data, face)
        for face in source.data.polygons
        if face.index not in old_indices
    )
    new = Counter(
        face_signature(replacement.data, face)
        for face in replacement.data.polygons
        if face.index not in new_indices
    )
    assert old == new, "A face outside the planar repair changed"
    before_tree = surface_tree(source)
    after_tree = surface_tree(replacement)
    maximum_delta = 0.0
    for x, y in plan["proofProbeXY"]:
        origin = Vector((x, y, 0.2))
        down = Vector((0, 0, -1))
        before = before_tree.ray_cast(origin, down, 0.19)[0]
        after = after_tree.ray_cast(origin, down, 0.19)[0]
        assert before is not None and after is not None
        assert abs(before.z - 0.05) < 1e-5 and abs(after.z - 0.05) < 1e-5
        maximum_delta = max(maximum_delta, abs(before.z - after.z))
    return {
        "unchangedFaces": old.total(),
        "interpolatedFaces": len(new_indices),
        "maxCornerUvError": max_uv_delta,
        "unchangedTopSupportProbes": len(plan["proofProbeXY"]),
        "maximumSurfaceDatumDeltaM": maximum_delta,
        "measurementsAtStoredCoordinates": plan["measurements"],
    }


def main():
    audit = json.loads((OUTPUT / "audit.json").read_text())
    baseline = ROOT / audit["baseline"]
    component = ROOT / audit["componentPath"]
    assert sha256(baseline) == audit["baselineSha256"]
    assert sha256(component) == audit["componentSha256"]
    assert all(
        sha256(ROOT / path) == digest for path, digest in audit["sourceHashes"].items()
    )
    if bpy.data.filepath != str(baseline) or any(
        name in bpy.data.objects for name in audit["addedObjects"]
    ):
        bpy.ops.wm.open_mainfile(filepath=str(baseline))
    update_scene()
    materials = set(bpy.data.materials.keys())
    source = bpy.data.objects[audit["archivedObjects"][0]]
    assert not source.hide_render and not source.hide_get()

    with bpy.data.libraries.load(str(component), link=False) as (library, target):
        assert set(library.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        # Appending creates temporary material instances. The final component
        # uses the exact same material datablocks as the original surface.
        for slot, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            assert name in materials
            obj.data.materials[slot] = bpy.data.materials[name]
        bpy.data.collections[audit["targetCollection"]].objects.link(obj)
    update_scene()
    proof = geometry_proof(audit)
    assert not source.hide_render and not source.hide_get()
    proof.update(
        {
            "status": "passed-bounded-saved-component",
            "baselineSha256": audit["baselineSha256"],
            "componentSha256": audit["componentSha256"],
            "verificationScriptSha256": sha256(Path(__file__)),
            "authoringScriptSha256": audit["authoringScriptSha256"],
            "sourceHashesVerified": True,
            "componentReopened": True,
            "freshBlenderProcess": True,
        }
    )
    (OUTPUT / "fresh-process-verification.json").write_text(
        json.dumps(proof, indent=2) + "\n"
    )
    print("PORTSMOUTH285_SAVED_MESH", proof, flush=True)


if __name__ == "__main__":
    main()

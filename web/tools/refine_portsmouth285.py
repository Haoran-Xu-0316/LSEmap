"""Save one bounded Portsmouth edge-paving replacement from the v283 campus."""

import hashlib
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import barycentric_transform

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/portsmouth285"
BASELINE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
PLAN = OUTPUT / "plan.json"
COMPONENT = OUTPUT / "component.blend"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import (
    geometry_policy_name,
    object_fingerprint,
    update_scene,
)


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def clip_paving(source, replacement, plan):
    bm = bmesh.new()
    bm.from_mesh(replacement.data)
    bm.faces.ensure_lookup_table()
    source_faces = list(bm.faces)
    uv_layers = [
        (layer, bm.loops.layers.uv[layer.name]) for layer in source.data.uv_layers
    ]
    to_world = source.matrix_world
    to_local = to_world.inverted()
    removed_faces = []
    for repair in plan["repairs"]:
        index = repair["sourceFace"]
        original = source.data.polygons[index]
        source_points = [
            to_world @ source.data.vertices[v].co for v in original.vertices
        ]
        assert [list(p) for p in source_points] == repair["sourceCorners"]
        assert source.data.materials[original.material_index].name == repair["material"]
        removed_faces.append(source_faces[index])
        corner_uvs = [
            [Vector((*layer.data[i].uv, 0)) for i in original.loop_indices]
            for layer, _ in uv_layers
        ]
        datum = source_points[0].z
        sloped = any(point.z != datum for point in source_points)
        if sloped:
            projected = [Vector((point.x, point.y, 0)) for point in source_points]
        for triangle in repair["trianglesXY"]:
            if sloped:
                corners = [
                    barycentric_transform(Vector((x, y, 0)), *projected, *source_points)
                    for x, y in triangle
                ]
            else:
                corners = [Vector((x, y, datum)) for x, y in triangle]
            if (corners[1] - corners[0]).cross(corners[2] - corners[0]).z < 0:
                corners.reverse()
            face = bm.faces.new([bm.verts.new(to_local @ point) for point in corners])
            face.material_index = original.material_index
            face.smooth = original.use_smooth
            for loop, point in zip(face.loops, corners):
                for (_, target), values in zip(uv_layers, corner_uvs):
                    loop[target].uv = barycentric_transform(
                        point, *source_points, *values
                    ).xy

    bmesh.ops.delete(bm, geom=removed_faces, context="FACES_ONLY")
    bm.normal_update()
    bm.to_mesh(replacement.data)
    bm.free()
    replacement.data.update()


def main():
    plan = json.loads(PLAN.read_text())
    baseline_hash = sha256(BASELINE)
    assert baseline_hash == plan["baselineSha256"]
    assert all(
        sha256(ROOT / path) == digest for path, digest in plan["sourceHashes"].items()
    )
    if bpy.data.filepath != str(BASELINE):
        bpy.ops.wm.open_mainfile(filepath=str(BASELINE))
    update_scene()
    collection = bpy.data.collections[plan["targetCollection"]]
    source = collection.objects[plan["sourceObject"]]
    assert not source.modifiers and source.parent is None and not source.constraints
    assert not source.data.has_custom_normals
    assert [material.name for material in source.data.materials] == plan[
        "sourceMaterials"
    ]
    source_hash = object_fingerprint(source)
    assert source_hash == plan["sourceFingerprint"]
    material_count = len(bpy.data.materials)
    images = set(bpy.data.images.keys())
    assert plan["replacementObject"] not in bpy.data.objects
    replacement = source.copy()
    replacement.data = source.data.copy()
    replacement.name = plan["replacementObject"]
    replacement.data.name = replacement.name
    replacement["originalObject"] = source.name
    replacement["destinationCollection"] = collection.name
    replacement["webGeometrySource"] = geometry_policy_name(source)
    collection.objects.link(replacement)

    clip_paving(source, replacement, plan)
    assert object_fingerprint(source) == source_hash and not source.hide_render
    assert (
        len(bpy.data.materials) == material_count
        and set(bpy.data.images.keys()) == images
    )
    measurements = plan["measurements"]
    assert (
        len(replacement.data.polygons)
        == len(source.data.polygons)
        - measurements["facesReplaced"]
        + measurements["replacementFaces"]
    )
    source.data.calc_loop_triangles()
    replacement.data.calc_loop_triangles()
    triangle_delta = len(replacement.data.loop_triangles) - len(
        source.data.loop_triangles
    )
    assert triangle_delta <= 300
    added_fingerprint = object_fingerprint(replacement)
    bpy.data.libraries.write(
        str(COMPONENT), {replacement}, fake_user=True, compress=True
    )

    authoring = Path(__file__)
    audit = {
        "version": 285,
        "baseline": str(BASELINE.relative_to(ROOT)),
        "baselineSha256": baseline_hash,
        "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha256(COMPONENT),
        "targetCollection": collection.name,
        "destinationCollection": collection.name,
        "addedObjects": [replacement.name],
        "archivedObjects": [source.name],
        "changedObjects": [],
        "addedFingerprints": {replacement.name: added_fingerprint},
        "sourceFingerprint": source_hash,
        "replacementMaterialBindings": {replacement.name: plan["sourceMaterials"]},
        "webGeometrySources": {replacement.name: replacement["webGeometrySource"]},
        "sourceHashes": {
            **plan["sourceHashes"],
            str(PLAN.relative_to(ROOT)): sha256(PLAN),
        },
        "authoringScriptSha256": sha256(authoring),
        "measurements": measurements,
        "sourceSummary": plan["sourceSummary"],
        "newMaterials": 0,
        "newImages": 0,
        "triangleDelta": triangle_delta,
        "scope": "Partition coincident top faces at the central Portsmouth Yorkstone paving join. Preserve the original footprint, heights, materials, every face outside the repair and all fixtures.",
        "status": "saved-candidate-awaiting-independent-mesh-check",
    }
    (OUTPUT / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    assert sha256(BASELINE) == baseline_hash
    print(
        "PORTSMOUTH285_COMPONENT",
        audit["componentSha256"],
        "triangle delta",
        triangle_delta,
        flush=True,
    )


if __name__ == "__main__":
    main()

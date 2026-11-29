"""Save the raised Houghton fan-stone component using the accepted native arch."""

import hashlib
import json
import sys
from itertools import combinations
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import barycentric_transform

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/old-houghton286"
BASELINE = ROOT / "result/blender/LSE_campus_detailed_v284.blend"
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


def world(right, outward, x, depth, z):
    return right * x + outward * depth + Vector((0.0, 0.0, z))


def source_uv_maps(source, face, points):
    # Wide-spaced anchors avoid solving the UV transform on three adjacent
    # corners of a nearly straight sampled arc.
    anchors = max(
        combinations(range(len(points)), 3),
        key=lambda ids: (
            (points[ids[1]] - points[ids[0]])
            .cross(points[ids[2]] - points[ids[0]])
            .length_squared
        ),
    )
    uvs = {}
    for layer in source.data.uv_layers:
        values = [Vector((*layer.data[face.loop_indices[i]].uv, 0.0)) for i in anchors]
        uvs[layer.name] = values
    return [points[i] for i in anchors], uvs


def build_stones(source, plan):
    mesh = bpy.data.meshes.new(plan["addedObject"])
    right, outward = (Vector(plan["frame"][axis]) for axis in ("right", "outward"))
    vertices, faces, face_slots = [], [], []
    uv_by_vertex = {layer.name: [] for layer in source.data.uv_layers}
    for stone in plan["stones"]:
        face = source.data.polygons[stone["sourceFace"]]
        source_points = [
            source.matrix_world @ source.data.vertices[i].co for i in face.vertices
        ]
        assert face.material_index == stone["materialIndex"]
        assert len(source_points) == len(stone["outlineXZ"])
        assert all(
            abs(p.dot(outward) - stone["originalFaceDepthM"]) < 0.00002
            for p in source_points
        )
        for x, z in stone["outlineXZ"]:
            assert (
                min(abs(p.dot(right) - x) + abs(p.z - z) for p in source_points)
                < 0.00002
            )

        anchors, mappings = source_uv_maps(source, face, source_points)
        start = len(vertices)
        perimeter = len(stone["outlineXZ"])
        for outline, depth in (
            (stone["outlineXZ"], stone["rearDepthM"]),
            (stone["frontXZ"], stone["frontDepthM"]),
        ):
            for x, z in outline:
                vertices.append(world(right, outward, x, depth, z))
                point_on_original = world(
                    right, outward, x, stone["originalFaceDepthM"], z
                )
                for layer, values in mappings.items():
                    uv = barycentric_transform(point_on_original, *anchors, *values).xy
                    uv_by_vertex[layer].append(tuple(uv))

        back = list(range(start, start + perimeter))
        front = list(range(start + perimeter, start + 2 * perimeter))
        faces.extend((tuple(reversed(back)), tuple(front)))
        for a, b in zip(range(perimeter), list(range(1, perimeter)) + [0]):
            faces.append((back[a], back[b], front[b], front[a]))
        face_slots.extend([face.material_index] * (perimeter + 2))

    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for material in source.data.materials:
        mesh.materials.append(material)
    for face, slot in zip(mesh.polygons, face_slots):
        face.material_index = slot
    for source_layer in source.data.uv_layers:
        layer = mesh.uv_layers.new(name=source_layer.name)
        values = uv_by_vertex[source_layer.name]
        for loop in mesh.loops:
            layer.data[loop.index].uv = values[loop.vertex_index]
    for source_layer in source.data.uv_layers:
        mesh.uv_layers[source_layer.name].active_render = source_layer.active_render
    mesh.uv_layers.active = mesh.uv_layers[source.data.uv_layers.active.name]

    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert (
        all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > 0
    )
    bm.free()
    mesh.calc_loop_triangles()
    assert len(mesh.loop_triangles) == plan["triangles"]
    return mesh


def main():
    plan = json.loads(PLAN.read_text())
    digest = sha256(BASELINE)
    assert digest == plan["baselineSha256"]
    assert all(
        sha256(ROOT / path) == value for path, value in plan["sourceHashes"].items()
    )
    if bpy.data.filepath != str(BASELINE):
        bpy.ops.wm.open_mainfile(filepath=str(BASELINE))
    update_scene()
    assert plan["addedObject"] not in bpy.data.objects
    for name, fingerprint in plan["sourceFingerprints"].items():
        assert object_fingerprint(bpy.data.objects[name]) == fingerprint
        assert not bpy.data.objects[name].hide_render
    collection = bpy.data.collections[plan["targetCollection"]]
    source = collection.objects[plan["sourceObject"]]
    assert [material.name for material in source.data.materials] == plan["materials"]
    materials_before = set(bpy.data.materials.keys())
    images_before = set(bpy.data.images.keys())

    mesh = build_stones(source, plan)
    addition = bpy.data.objects.new(plan["addedObject"], mesh)
    addition["destinationCollection"] = collection.name
    addition["webGeometrySource"] = geometry_policy_name(source)
    addition["scope"] = (
        "Outer twenty Houghton fan-stone faces with shallow contact-backed raised ashlar."
    )
    collection.objects.link(addition)
    update_scene()
    assert (
        set(bpy.data.materials.keys()) == materials_before
        and set(bpy.data.images.keys()) == images_before
    )
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in plan["sourceFingerprints"].items()
    )
    bpy.data.libraries.write(str(COMPONENT), {addition}, fake_user=True, compress=True)
    audit = {
        "version": 286,
        "building": "OLD",
        "baseline": str(BASELINE.relative_to(ROOT)),
        "baselineSha256": digest,
        "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha256(COMPONENT),
        "targetCollection": collection.name,
        "destinationCollection": collection.name,
        "addedObjects": [addition.name],
        "archivedObjects": [],
        "changedObjects": [],
        "addedFingerprints": {addition.name: object_fingerprint(addition)},
        "replacementMaterialBindings": {addition.name: plan["materials"]},
        "sourceFingerprints": plan["sourceFingerprints"],
        "sourceHashes": {
            **plan["sourceHashes"],
            str(PLAN.relative_to(ROOT)): sha256(PLAN),
        },
        "authoringScriptSha256": sha256(Path(__file__)),
        "sourceEvidence": plan["sourceEvidence"],
        "newMaterials": 0,
        "newImages": 0,
        "triangles": plan["triangles"],
        "scope": "Raise the twenty existing outer radial stone faces by a modest 35 mm at the Houghton portal. Preserve the full native arch and joint mesh beneath them as the seating surface.",
        "status": "saved-candidate-awaiting-independent-section-check",
    }
    (OUTPUT / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    assert sha256(BASELINE) == digest
    print(
        "OLD_HOUGHTON286_COMPONENT",
        audit["componentSha256"],
        plan["triangles"],
        flush=True,
    )


if __name__ == "__main__":
    main()

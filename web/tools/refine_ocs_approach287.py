"""Build the two Old Curiosity Shop threshold seats and east Yorkstone return."""

import hashlib
import json
import sys
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/ocs-approach287"
PLAN = OUTPUT / "plan.json"
BASELINE = ROOT / "result/blender/LSE_campus_detailed_v286.blend"
COMPONENT = OUTPUT / "component.blend"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def build_mesh(plan):
    vertices, faces, slots = [], [], []
    for block in plan["closedBodies"]:
        ring = [tuple(p) for p in block["outlineXY"]]
        lookup = {point: index for index, point in enumerate(ring)}
        start = len(vertices)
        lower = list(range(start, start + len(ring)))
        upper = [index + len(ring) for index in lower]
        vertices.extend(
            (x, y, z) for z in (block["bottomZ"], block["topZ"]) for x, y in ring
        )
        start_face = len(faces)
        for coords in block["capTrianglesXY"]:
            i = [lookup[tuple(point)] for point in coords]
            faces.extend(
                (tuple(lower[j] for j in reversed(i)), tuple(upper[j] for j in i))
            )
        for a in range(len(ring)):
            b = (a + 1) % len(ring)
            faces.append((lower[a], lower[b], upper[b], upper[a]))
        slots.extend(
            [plan["materials"].index(block["material"])] * (len(faces) - start_face)
        )

    mesh = bpy.data.meshes.new(plan["addedObject"])
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for material in plan["materials"]:
        mesh.materials.append(bpy.data.materials[material])
    for polygon, slot in zip(mesh.polygons, slots):
        polygon.material_index = slot

    uv = mesh.uv_layers.new(name="MetricUV")
    for polygon in mesh.polygons:
        for loop_index in polygon.loop_indices:
            point = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            if abs(polygon.normal.z) > 0.5:
                uv.data[loop_index].uv = (point.x, point.y)
            else:
                along = point.x * polygon.normal.y - point.y * polygon.normal.x
                uv.data[loop_index].uv = (along, point.z)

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
    baseline_hash = sha256(BASELINE)
    assert baseline_hash == plan["baselineSha256"]
    assert all(
        sha256(ROOT / path) == digest for path, digest in plan["sourceHashes"].items()
    )
    if bpy.data.filepath != str(BASELINE):
        bpy.ops.wm.open_mainfile(filepath=str(BASELINE))
    update_scene()
    assert plan["addedObject"] not in bpy.data.objects
    for name, fingerprint in plan["sourceFingerprints"].items():
        assert object_fingerprint(bpy.data.objects[name]) == fingerprint
        assert not bpy.data.objects[name].hide_render
    materials_before = set(bpy.data.materials.keys())
    images_before = set(bpy.data.images.keys())

    addition = bpy.data.objects.new(plan["addedObject"], build_mesh(plan))
    owner = bpy.data.collections[plan["targetCollection"]]
    addition["destinationCollection"] = owner.name
    addition["scope"] = (
        "Two OCS threshold seats and the bounded east Yorkstone return at the retained street level."
    )
    owner.objects.link(addition)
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
        "version": 287,
        "building": "SITE",
        "baseline": str(BASELINE.relative_to(ROOT)),
        "baselineSha256": baseline_hash,
        "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha256(COMPONENT),
        "targetCollection": owner.name,
        "destinationCollection": owner.name,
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
        "sourceEvidence": plan["sourceEvidence"],
        "authoringScriptSha256": sha256(Path(__file__)),
        "newMaterials": 0,
        "newImages": 0,
        "triangles": plan["triangles"],
        "pavingDeficitFilledM2": plan["pavingDeficitFilledM2"],
        "scope": addition["scope"],
        "status": "saved-candidate-awaiting-independent-contact-checks",
    }
    (OUTPUT / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    assert sha256(BASELINE) == baseline_hash
    print(
        "OCS_APPROACH287_COMPONENT",
        audit["componentSha256"],
        audit["triangles"],
        flush=True,
    )


if __name__ == "__main__":
    main()

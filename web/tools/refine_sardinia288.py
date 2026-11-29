"""Save the five Sardinia Street road markings as a small site component."""

import hashlib
import json
import sys
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/sardinia-crossing288"
PLAN = OUTPUT / "plan.json"
BASELINE = ROOT / "result/blender/LSE_campus_detailed_v286.blend"
COMPONENT = OUTPUT / "component.blend"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def stripe_mesh(plan):
    vertices, faces = [], []
    for stripe in plan["stripes"]:
        base = len(vertices)
        vertices.extend(
            (x, y, z)
            for z in (plan["paintBottomZ"], plan["paintTopZ"])
            for x, y in stripe["outlineXY"]
        )
        faces.extend(
            tuple(base + i for i in face)
            for face in (
                (3, 2, 1, 0),
                (4, 5, 6, 7),
                (0, 1, 5, 4),
                (1, 2, 6, 5),
                (2, 3, 7, 6),
                (3, 0, 4, 7),
            )
        )
    mesh = bpy.data.meshes.new(plan["addedObject"])
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(bpy.data.materials[plan["material"]])
    uv = mesh.uv_layers.new(name="MetricUV")
    for loop in mesh.loops:
        uv.data[loop.index].uv = mesh.vertices[loop.vertex_index].co.xy
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert (
        all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > 0
    )
    bm.free()
    mesh.calc_loop_triangles()
    assert len(mesh.loop_triangles) == 60 and len(mesh.vertices) == 40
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
    for name, expected in plan["sourceFingerprints"].items():
        obj = bpy.data.objects[name]
        assert object_fingerprint(obj) == expected and not obj.hide_render
    before_materials, before_images = set(bpy.data.materials), set(bpy.data.images)
    addition = bpy.data.objects.new(plan["addedObject"], stripe_mesh(plan))
    collection = bpy.data.collections[plan["targetCollection"]]
    addition["destinationCollection"] = collection.name
    addition["scope"] = (
        "Five white paint bands at the documented Sardinia Street crossing, supported by retained asphalt."
    )
    collection.objects.link(addition)
    update_scene()
    assert (
        set(bpy.data.materials) == before_materials
        and set(bpy.data.images) == before_images
    )
    assert all(
        object_fingerprint(bpy.data.objects[name]) == expected
        for name, expected in plan["sourceFingerprints"].items()
    )
    bpy.data.libraries.write(str(COMPONENT), {addition}, fake_user=True, compress=True)
    audit = {
        "version": 288,
        "building": "SITE",
        "baseline": str(BASELINE.relative_to(ROOT)),
        "baselineSha256": baseline_hash,
        "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha256(COMPONENT),
        "targetCollection": collection.name,
        "destinationCollection": collection.name,
        "addedObjects": [addition.name],
        "archivedObjects": [],
        "changedObjects": [],
        "addedFingerprints": {addition.name: object_fingerprint(addition)},
        "replacementMaterialBindings": {addition.name: [plan["material"]]},
        "sourceFingerprints": plan["sourceFingerprints"],
        "sourceHashes": {
            **plan["sourceHashes"],
            str(PLAN.relative_to(ROOT)): sha256(PLAN),
        },
        "authoringScriptSha256": sha256(Path(__file__)),
        "sourceEvidence": plan["sourceEvidence"],
        "addedTriangles": 60,
        "paintAreaM2": plan["paintAreaM2"],
        "newMaterials": 0,
        "newImages": 0,
        "scope": addition["scope"],
        "status": "saved-candidate-awaiting-independent-paving-check",
    }
    (OUTPUT / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    assert sha256(BASELINE) == baseline_hash
    print(
        "SARDINIA288_COMPONENT",
        audit["componentSha256"],
        audit["addedTriangles"],
        flush=True,
    )


if __name__ == "__main__":
    main()

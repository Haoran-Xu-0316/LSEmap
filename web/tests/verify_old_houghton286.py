"""Reopen the saved Houghton component and verify real stone sections and joints."""

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/old-houghton286"
# Points in the uncovered part of the two crown stones, found by subtracting
# the retained heraldic meshes from the archived face projection.
EXPOSED_CROWN_XZ = {201: (-81.752, 8.638), 222: (-83.151, 8.638)}

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_old_houghton286 import sha256, world


def append_component(audit):
    path = ROOT / audit["componentPath"]
    assert sha256(path) == audit["componentSha256"]
    material_lookup = {
        name: bpy.data.materials[name]
        for name in next(iter(audit["replacementMaterialBindings"].values()))
    }
    with bpy.data.libraries.load(str(path), link=False) as (library, target):
        assert set(library.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    (addition,) = target.objects
    for i, name in enumerate(audit["replacementMaterialBindings"][addition.name]):
        addition.data.materials[i] = material_lookup[name]
    bpy.data.collections[audit["targetCollection"]].objects.link(addition)
    update_scene()
    return addition


def mesh_tree(objects):
    vertices, triangles, owners = [], [], []
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ p.co for p in mesh.vertices)
        triangles.extend(
            tuple(offset + i for i in tri.vertices) for tri in mesh.loop_triangles
        )
        owners.extend([obj.name] * len(mesh.loop_triangles))
    return BVHTree.FromPolygons(vertices, triangles, all_triangles=True), owners


def nearby_stonework(collection, addition, right, outward):
    for obj in collection.all_objects:
        if obj == addition or obj.type != "MESH" or obj.hide_render:
            continue
        corners = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
        along = [point.dot(right) for point in corners]
        depth = [point.dot(outward) for point in corners]
        if max(along) < -87.0 or min(along) > -77.9 or max(depth) < 36.0:
            continue
        if (
            max(point.z for point in corners) < 4.55
            or min(point.z for point in corners) > 9.02
        ):
            continue
        yield obj


def check_saved_rings(addition, plan, right, outward):
    mesh = addition.data
    vertex_cursor = 0
    face_cursor = 0
    for stone in plan["stones"]:
        perimeter = len(stone["outlineXZ"])
        for ring, depth in (
            (stone["outlineXZ"], stone["rearDepthM"]),
            (stone["frontXZ"], stone["frontDepthM"]),
        ):
            for x, z in ring:
                actual = addition.matrix_world @ mesh.vertices[vertex_cursor].co
                assert (actual - world(right, outward, x, depth, z)).length < 0.00002
                vertex_cursor += 1
        section_faces = list(mesh.polygons)[face_cursor : face_cursor + perimeter + 2]
        assert all(
            face.material_index == stone["materialIndex"] for face in section_faces
        )
        assert section_faces[0].normal.dot(outward) < -0.9999
        assert section_faces[1].normal.dot(outward) > 0.9999
        face_cursor += perimeter + 2
    assert vertex_cursor == len(mesh.vertices) and face_cursor == len(mesh.polygons)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(edge.is_manifold for edge in bm.edges)
    assert bm.calc_volume(signed=True) > 0
    bm.free()
    mesh.calc_loop_triangles()
    assert len(mesh.loop_triangles) == plan["triangles"]


def geometry_proof(audit):
    plan = json.loads((OUTPUT / "plan.json").read_text())
    right, outward = (Vector(plan["frame"][key]) for key in ("right", "outward"))
    addition = bpy.data.objects[plan["addedObject"]]
    assert object_fingerprint(addition) == audit["addedFingerprints"][addition.name]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in plan["sourceFingerprints"].items()
    )
    assert [material.name for material in addition.data.materials] == plan["materials"]
    source = bpy.data.objects[plan["sourceObject"]]
    assert [layer.name for layer in source.data.uv_layers] == [
        layer.name for layer in addition.data.uv_layers
    ]
    assert all(
        math.isfinite(value)
        for layer in addition.data.uv_layers
        for uv in layer.data
        for value in uv.uv
    )
    check_saved_rings(addition, plan, right, outward)

    collection = bpy.data.collections[audit["targetCollection"]]
    context, owners = mesh_tree(nearby_stonework(collection, addition, right, outward))
    source_tree, _ = mesh_tree([source])
    new_tree, _ = mesh_tree([addition])
    mortar, _ = mesh_tree([bpy.data.objects[plan["jointObject"]]])
    sections = []
    preserved_crest_hits = []
    for stone in plan["stones"]:
        x, z = stone["centreProbeXZ"]
        ray = world(right, outward, x, stone["frontDepthM"] + 0.5, z)
        old_visible, _, index, _ = context.ray_cast(ray, -outward, 1.0)
        old_face = source_tree.ray_cast(ray, -outward, 1.0)[0]
        new_face = new_tree.ray_cast(ray, -outward, 1.0)[0]
        bed = mortar.ray_cast(ray, -outward, 1.0)[0]
        back_ray = world(right, outward, x, stone["rearDepthM"] - 0.05, z)
        back = new_tree.ray_cast(back_ray, outward, 0.2)[0]
        assert all(
            hit is not None for hit in (old_visible, old_face, new_face, bed, back)
        )
        if owners[index] != source.name:
            # The shield intentionally occludes the middle of two top stones.
            # It must continue to win this ray, while an adjacent cap triangle
            # must remain in front of its own exposed original stone.
            assert stone["sourceFace"] in (201, 222)
            assert owners[index] == "OLD_V112_entry_D5_arch69_recess"
            clearance = (old_visible - new_face).dot(outward)
            assert clearance > 0.4
            u, height = EXPOSED_CROWN_XZ[stone["sourceFace"]]
            visible_ray = world(right, outward, u, stone["frontDepthM"] + 0.5, height)
            visible_before, _, visible_owner, _ = context.ray_cast(
                visible_ray, -outward, 1.0
            )
            visible_candidate = new_tree.ray_cast(visible_ray, -outward, 1.0)[0]
            assert visible_before is not None and owners[visible_owner] == source.name
            assert visible_candidate is not None
            assert (
                abs((visible_candidate - visible_before).dot(outward) - 0.035) < 0.00003
            )
            preserved_crest_hits.append(
                {
                    "sourceFace": stone["sourceFace"],
                    "oldFirstHitRetained": owners[index],
                    "clearanceM": clearance,
                    "visibleAlternativePoint": list(visible_candidate),
                }
            )
        old, face, joint, rear = (
            hit.dot(outward) for hit in (old_face, new_face, bed, back)
        )
        assert all(
            abs(measured - expected) < 0.00003
            for measured, expected in (
                (old, stone["originalFaceDepthM"]),
                (face, stone["frontDepthM"]),
                (joint, stone["originalJointDepthM"]),
                (rear, stone["rearDepthM"]),
            )
        )
        assert rear < joint < old < face
        sections.append(
            {
                "sourceFace": stone["sourceFace"],
                "oldFaceDepthM": old,
                "newFaceDepthM": face,
                "jointDepthM": joint,
                "newRearDepthM": rear,
            }
        )

    assert {row["sourceFace"] for row in preserved_crest_hits} == {201, 222}
    for x, z in plan["clearJointProbeXZ"]:
        ray = world(right, outward, x, 36.75, z)
        assert mortar.ray_cast(ray, -outward, 1.0)[0] is not None
        assert new_tree.ray_cast(ray, -outward, 1.0)[0] is None
    return {
        "sectionChecks": len(sections),
        "visuallyExposedStonesWithVerifiedPositiveProbes": len(sections),
        "crestCentreRayOcclusionsPreserved": preserved_crest_hits,
        "jointOpenChecks": len(plan["clearJointProbeXZ"]),
        "sectionDepths": sections,
        "minimumRaisedProjectionM": min(
            r["newFaceDepthM"] - r["oldFaceDepthM"] for r in sections
        ),
        "minimumBedContactM": min(
            r["jointDepthM"] - r["newRearDepthM"] for r in sections
        ),
        "closedManifold": True,
        "originalStoneAndJointFingerprintsRetained": True,
        "triangles": len(addition.data.loop_triangles),
    }


def main():
    audit = json.loads((OUTPUT / "audit.json").read_text())
    baseline = ROOT / audit["baseline"]
    assert sha256(baseline) == audit["baselineSha256"]
    assert all(
        sha256(ROOT / path) == value for path, value in audit["sourceHashes"].items()
    )
    if bpy.data.filepath != str(baseline):
        bpy.ops.wm.open_mainfile(filepath=str(baseline))
    assert not any(name in bpy.data.objects for name in audit["addedObjects"])
    update_scene()
    append_component(audit)
    proof = geometry_proof(audit)
    proof.update(
        {
            "status": "passed-bounded-saved-stone-section",
            "baselineSha256": audit["baselineSha256"],
            "componentSha256": audit["componentSha256"],
            "verificationScriptSha256": sha256(Path(__file__)),
            "authoringScriptSha256": audit["authoringScriptSha256"],
            "componentReopened": True,
            "freshBlenderProcess": True,
        }
    )
    (OUTPUT / "fresh-process-verification.json").write_text(
        json.dumps(proof, indent=2) + "\n"
    )
    print(
        "OLD_HOUGHTON286_FRESH",
        proof["sectionChecks"],
        proof["jointOpenChecks"],
        flush=True,
    )


if __name__ == "__main__":
    main()

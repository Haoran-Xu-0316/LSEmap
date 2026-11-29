"""Read the saved OCS approach and test real support and radius-bounded passage."""

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/ocs-approach287"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_ocs_approach287 import sha256


def append_component(audit):
    path = ROOT / audit["componentPath"]
    assert sha256(path) == audit["componentSha256"]
    bindings = next(iter(audit["replacementMaterialBindings"].values()))
    materials = [bpy.data.materials[name] for name in bindings]
    with bpy.data.libraries.load(str(path), link=False) as (library, target):
        assert set(library.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    (addition,) = target.objects
    for slot, material in enumerate(materials):
        addition.data.materials[slot] = material
    bpy.data.collections[audit["targetCollection"]].objects.link(addition)
    update_scene()
    return addition


def tree_for(objects):
    vertices, triangles = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        index = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        triangles.extend(
            tuple(index + v for v in face.vertices) for face in obj.data.loop_triangles
        )
    return BVHTree.FromPolygons(vertices, triangles, all_triangles=True)


def check_bodies(addition, plan):
    actual = [
        tuple(addition.matrix_world @ vertex.co) for vertex in addition.data.vertices
    ]
    expected = [
        (x, y, z)
        for body in plan["closedBodies"]
        for z in (body["bottomZ"], body["topZ"])
        for x, y in body["outlineXY"]
    ]
    assert len(actual) == len(expected)
    assert (
        max(math.dist(native, target) for native, target in zip(actual, expected))
        < 0.00001
    )
    addition.data.calc_loop_triangles()
    assert len(addition.data.loop_triangles) == plan["triangles"]
    assert all(
        math.isfinite(c)
        for layer in addition.data.uv_layers
        for loop in layer.data
        for c in loop.uv
    )
    bm = bmesh.new()
    bm.from_mesh(addition.data)
    assert (
        all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > 0
    )
    bm.free()


def height_at(tree, xy, start):
    hit = tree.ray_cast(Vector((*xy, start)), Vector((0, 0, -1)), 0.40)[0]
    return hit.z if hit is not None else None


def geometry_proof(audit):
    plan = json.loads((OUTPUT / "plan.json").read_text())
    capture = json.loads((OUTPUT / "native-surfaces.json").read_text())
    addition = bpy.data.objects[plan["addedObject"]]
    assert object_fingerprint(addition) == audit["addedFingerprints"][addition.name]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in plan["sourceFingerprints"].items()
    )
    assert [material.name for material in addition.data.materials] == plan["materials"]
    check_bodies(addition, plan)

    context = [bpy.data.objects[row["object"]] for row in capture["batches"]]
    ground = [
        bpy.data.objects[row["object"]]
        for row in capture["batches"]
        if "00_SITE" in row["owners"]
    ]
    old_context = tree_for(context)
    old_ground = tree_for(ground)
    new_approach = tree_for([addition])
    after_ground = tree_for(ground + [addition])
    threshold = tree_for([bpy.data.objects[plan["sourceThreshold"]]])
    support_checks, route_changes, controls = [], [], []
    for route in plan["routeWitnesses"]:
        outward = Vector((*route["outwardXY"], 0.0))
        for xy in route["toeProbeXY"]:
            toe = Vector((*xy, 0.0))
            below_threshold = (toe - outward * 0.014).xy
            low_stone = threshold.ray_cast(
                Vector((*below_threshold, 0.11)), Vector((0, 0, 1)), 0.13
            )[0]
            old_ground_z = height_at(old_ground, below_threshold, 0.12)
            top = height_at(new_approach, below_threshold, 0.25)
            assert (
                low_stone is not None and old_ground_z is not None and top is not None
            )
            assert abs(low_stone.z - route["oldThresholdUndersideZ"]) < 0.00002
            assert old_ground_z < low_stone.z - 0.075
            assert 0 < top - low_stone.z < 0.0012
            footing = new_approach.ray_cast(
                Vector((*below_threshold, -0.08)), Vector((0, 0, 1)), 0.07
            )[0]
            assert (
                footing is not None
                and abs(footing.z - (plan["nativeDatumZ"] - 0.001)) < 0.00002
            )
            assert footing.z < old_ground_z
            threshold_top = height_at(threshold, below_threshold, 0.28)
            assert (
                abs(threshold_top - route["oldThresholdTopZ"]) < 0.00002
                and top < threshold_top
            )

            section = toe + outward * 0.15 + Vector((0, 0, 0.11))
            assert old_context.ray_cast(section, -outward, 0.155)[0] is None
            closed = new_approach.ray_cast(section, -outward, 0.155)[0]
            assert (
                closed is not None
                and abs((toe - closed).dot(outward) - plan["thresholdSeatRevealM"])
                < 0.00002
            )
            support_checks.append(
                {
                    "door": route["door"],
                    "xy": list(below_threshold),
                    "formerGapM": low_stone.z - old_ground_z,
                    "thresholdTopZ": threshold_top,
                    "seatTopZ": top,
                    "retainedWalkSurfaceZ": old_ground_z,
                }
            )

            for step in (0.006, 0.020, 0.045, 0.085, 0.13, 0.16, 0.30, 0.45):
                point = (toe + outward * step).xy
                before = height_at(old_ground, point, 0.13)
                after = height_at(after_ground, point, 0.13)
                assert before is not None and after is not None
                assert 0.039 < after <= 0.051
                if before < 0.039:
                    assert route["door"] == "east" and step < 0.16
                    route_changes.append(
                        {"xy": list(point), "beforeZ": before, "afterZ": after}
                    )
                else:
                    assert abs(before - after) < 0.00002
                    controls.append({"xy": list(point), "unchangedZ": after})
    assert (
        len(support_checks) == 18 and len(route_changes) >= 10 and len(controls) >= 60
    )
    return {
        "sectionContactChecks": len(support_checks),
        "closedBodyCount": len(plan["closedBodies"]),
        "minimumFormerUnderThresholdGapM": min(
            row["formerGapM"] for row in support_checks
        ),
        "maximumFormerUnderThresholdGapM": max(
            row["formerGapM"] for row in support_checks
        ),
        "sections": support_checks,
        "supportedApproachSamples": len(route_changes) + len(controls),
        "previouslyDroppedEastApproachSamples": route_changes,
        "unchangedPavingControlSamples": len(controls),
        "pavingDeficitFilledM2": plan["pavingDeficitFilledM2"],
        "outerThresholdsRetained": 2,
        "triangles": len(addition.data.loop_triangles),
    }


def main():
    audit = json.loads((OUTPUT / "audit.json").read_text())
    path = ROOT / audit["baseline"]
    assert sha256(path) == audit["baselineSha256"]
    assert all(
        sha256(ROOT / p) == digest for p, digest in audit["sourceHashes"].items()
    )
    if bpy.data.filepath != str(path):
        bpy.ops.wm.open_mainfile(filepath=str(path))
    assert all(name not in bpy.data.objects for name in audit["addedObjects"])
    update_scene()
    append_component(audit)
    proof = geometry_proof(audit)
    proof.update(
        {
            "status": "passed-bounded-saved-approach-contact",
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
        "OCS_APPROACH287_FRESH",
        proof["sectionContactChecks"],
        proof["supportedApproachSamples"],
        flush=True,
    )


if __name__ == "__main__":
    main()

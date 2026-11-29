"""Check the saved stripes against actual asphalt and the existing crossing route."""

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/sardinia-crossing288"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_sardinia288 import sha256


def append_component(audit):
    path = ROOT / audit["componentPath"]
    assert sha256(path) == audit["componentSha256"]
    (material_name,) = next(iter(audit["replacementMaterialBindings"].values()))
    material = bpy.data.materials[material_name]
    with bpy.data.libraries.load(str(path), link=False) as (library, target):
        assert set(library.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    (addition,) = target.objects
    addition.data.materials[0] = material
    bpy.data.collections[audit["targetCollection"]].objects.link(addition)
    update_scene()
    return addition


def mesh_tree(objects):
    vertices, triangles = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        start = len(vertices)
        vertices.extend(obj.matrix_world @ vert.co for vert in obj.data.vertices)
        triangles.extend(
            tuple(start + index for index in tri.vertices)
            for tri in obj.data.loop_triangles
        )
    return BVHTree.FromPolygons(vertices, triangles, all_triangles=True)


def hit_height(tree, xy, direction):
    z = 0.0 if direction > 0 else 0.1
    hit = tree.ray_cast(Vector((*xy, z)), Vector((0, 0, direction)), 0.20)[0]
    return hit.z if hit is not None else None


def geometry_proof(audit):
    plan = json.loads((OUTPUT / "plan.json").read_text())
    capture = json.loads((OUTPUT / "native-surfaces.json").read_text())
    addition = bpy.data.objects[plan["addedObject"]]
    assert object_fingerprint(addition) == audit["addedFingerprints"][addition.name]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == expected
        for name, expected in plan["sourceFingerprints"].items()
    )
    assert [material.name for material in addition.data.materials] == [plan["material"]]
    expected = [
        (x, y, z)
        for stripe in plan["stripes"]
        for z in (plan["paintBottomZ"], plan["paintTopZ"])
        for x, y in stripe["outlineXY"]
    ]
    actual = [
        tuple(addition.matrix_world @ vertex.co) for vertex in addition.data.vertices
    ]
    assert len(actual) == len(expected) == 40
    assert max(math.dist(x, y) for x, y in zip(actual, expected)) < 0.00001
    bm = bmesh.new()
    bm.from_mesh(addition.data)
    assert (
        all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > 0
    )
    bm.free()

    original_ground = [bpy.data.objects[row["name"]] for row in capture["batches"]]
    asphalt = mesh_tree([bpy.data.objects[name] for name in plan["supportObjects"]])
    before = mesh_tree(original_ground)
    paint = mesh_tree([addition])
    after = mesh_tree(original_ground + [addition])
    seen = 0
    for stripe in plan["stripes"]:
        a, b, c, d = (Vector(point) for point in stripe["outlineXY"])
        for u in (0.015, 0.2, 0.5, 0.8, 0.985):
            for v in (0.015, 0.2, 0.5, 0.8, 0.985):
                point = (a.lerp(b, u)).lerp(d.lerp(c, u), v)
                ground = hit_height(asphalt, point, -1)
                old_first = hit_height(before, point, -1)
                top = hit_height(paint, point, -1)
                bottom = hit_height(paint, point, 1)
                visible = hit_height(after, point, -1)
                assert all(
                    hit is not None for hit in (ground, old_first, top, bottom, visible)
                )
                assert abs(ground - plan["roadSurfaceZ"]) < 0.00002
                assert abs(old_first - ground) < 0.00002
                assert abs(top - plan["paintTopZ"]) < 0.00002
                assert abs(bottom - plan["paintBottomZ"]) < 0.00002
                assert bottom < ground < top and abs(visible - top) < 0.00002
                seen += 1

    # Spaces between stripes and the approach-side support must be retained.
    between = [
        (Vector(left["centreXY"]) + Vector(right["centreXY"])) / 2
        for left, right in zip(plan["stripes"], plan["stripes"][1:])
    ]
    axis = Vector(plan["roadAxisXY"])
    outside = [
        Vector(stripe["centreXY"]) + axis * d
        for stripe in plan["stripes"]
        for d in (-1.33, 1.33)
    ]
    for point in between + outside:
        assert hit_height(paint, point, -1) is None
        assert (
            abs(hit_height(before, point, -1) - hit_height(after, point, -1)) < 0.00002
        )

    support_count = 0
    for point in plan["crossingCentrelineProbes"]:
        original = hit_height(before, point, -1)
        candidate = hit_height(after, point, -1)
        assert original is not None and candidate is not None
        assert original >= 0.0238 and 0 <= candidate - original <= 0.0020
        support_count += 1
    assert support_count == 33 and len(addition.data.loop_triangles) == 60
    return {
        "nativeAsphaltSupportSamples": seen,
        "unchangedControls": len(between + outside),
        "mappedCrossingContinuitySamples": support_count,
        "stripeCount": 5,
        "triangles": len(addition.data.loop_triangles),
        "paintAreaM2": plan["paintAreaM2"],
        "paintRiseM": plan["paintTopZ"] - plan["roadSurfaceZ"],
    }


def main():
    audit = json.loads((OUTPUT / "audit.json").read_text())
    source = ROOT / audit["baseline"]
    assert sha256(source) == audit["baselineSha256"]
    assert all(
        sha256(ROOT / path) == digest for path, digest in audit["sourceHashes"].items()
    )
    if bpy.data.filepath != str(source):
        bpy.ops.wm.open_mainfile(filepath=str(source))
    assert all(name not in bpy.data.objects for name in audit["addedObjects"])
    update_scene()
    append_component(audit)
    proof = geometry_proof(audit)
    proof.update(
        {
            "status": "passed-bounded-saved-crossing-paint",
            "baselineSha256": audit["baselineSha256"],
            "componentSha256": audit["componentSha256"],
            "authoringScriptSha256": audit["authoringScriptSha256"],
            "verificationScriptSha256": sha256(Path(__file__)),
            "freshBlenderProcess": True,
            "componentReopened": True,
        }
    )
    (OUTPUT / "fresh-process-verification.json").write_text(
        json.dumps(proof, indent=2) + "\n"
    )
    print(
        "SARDINIA288_FRESH",
        proof["nativeAsphaltSupportSamples"],
        proof["mappedCrossingContinuitySamples"],
        flush=True,
    )


if __name__ == "__main__":
    main()

"""Capture the two Old Curiosity Shop thresholds and their native surface contacts."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/ocs-approach287"
BASELINE = ROOT / "result/blender/LSE_campus_detailed_v286.blend"
BASELINE_SHA256 = "6b5f14c2fa19db53e1a911e5919fcb4b3dfb7312b81859b84f11d4e39739a412"
THRESHOLDS = "OCS_D3_stone_door_threshold"
BOUNDS = ((-46.55, -40.44), (39.12, 41.75), (-0.105, 0.33))

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def in_bounds(points):
    return all(
        max(p[i] for p in points) >= low and min(p[i] for p in points) <= high
        for i, (low, high) in enumerate(BOUNDS)
    )


def local_surfaces(objects):
    for obj in sorted(objects, key=lambda item: item.name):
        if obj.type != "MESH" or obj.hide_render or obj.hide_get():
            continue
        if not in_bounds(
            [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        ):
            continue
        mesh = obj.data
        points = [obj.matrix_world @ vert.co for vert in mesh.vertices]
        names = [mat.name if mat else None for mat in mesh.materials]
        mesh.calc_loop_triangles()
        triangles = []
        for triangle in mesh.loop_triangles:
            corners = [points[i] for i in triangle.vertices]
            if in_bounds(corners):
                triangles.append(
                    {
                        "corners": [list(p) for p in corners],
                        "material": names[triangle.material_index] if names else None,
                    }
                )
        if triangles:
            yield obj, triangles


def main():
    assert sha256(BASELINE) == BASELINE_SHA256
    if bpy.data.filepath != str(BASELINE):
        bpy.ops.wm.open_mainfile(filepath=str(BASELINE))
    update_scene()
    threshold = bpy.data.collections["OCS_EXTERIOR"].objects[THRESHOLDS]
    assert (
        not threshold.hide_render
        and not threshold.hide_get()
        and not threshold.modifiers
    )
    mesh = threshold.data
    assert len(mesh.materials) == 1
    vertices = [list(threshold.matrix_world @ v.co) for v in mesh.vertices]
    source = {
        "object": threshold.name,
        "fingerprint": object_fingerprint(threshold),
        "verticesWorld": vertices,
        "faces": [list(f.vertices) for f in mesh.polygons],
        "material": mesh.materials[0].name,
    }
    batches = []
    for obj, triangles in local_surfaces(bpy.context.scene.objects):
        batches.append(
            {
                "object": obj.name,
                "fingerprint": object_fingerprint(obj),
                "owners": [collection.name for collection in obj.users_collection],
                "triangles": triangles,
            }
        )
    assert any(row["object"] == THRESHOLDS for row in batches)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    capture = {
        "baselineSha256": BASELINE_SHA256,
        "source": source,
        "boundsWorldM": BOUNDS,
        "batches": batches,
    }
    (OUTPUT / "native-surfaces.json").write_text(
        json.dumps(capture, separators=(",", ":")) + "\n"
    )
    print(
        "OCS_APPROACH287_CAPTURE",
        len(vertices),
        len(batches),
        sum(len(row["triangles"]) for row in batches),
        flush=True,
    )


if __name__ == "__main__":
    main()

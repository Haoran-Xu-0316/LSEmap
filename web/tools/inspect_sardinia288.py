"""Read the saved roadway and crossing datum at the surveyed Sardinia Street crossing."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/sardinia-crossing288"
BASELINE = ROOT / "result/blender/LSE_campus_detailed_v286.blend"
BASELINE_SHA256 = "6b5f14c2fa19db53e1a911e5919fcb4b3dfb7312b81859b84f11d4e39739a412"
BOUNDS = ((-76.0, -67.0), (59.5, 71.5), (-0.06, 0.125))

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def overlaps_bounds(points):
    return all(
        max(point[i] for point in points) >= low
        and min(point[i] for point in points) <= high
        for i, (low, high) in enumerate(BOUNDS)
    )


def main():
    assert sha256(BASELINE) == BASELINE_SHA256
    if bpy.data.filepath != str(BASELINE):
        bpy.ops.wm.open_mainfile(filepath=str(BASELINE))
    update_scene()
    rows = []
    for obj in sorted(bpy.context.scene.objects, key=lambda item: item.name):
        if obj.type != "MESH" or obj.hide_get() or obj.hide_render:
            continue
        if not overlaps_bounds([obj.matrix_world @ Vector(p) for p in obj.bound_box]):
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        vertices = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
        triangles = []
        for triangle in mesh.loop_triangles:
            points = [vertices[index] for index in triangle.vertices]
            if overlaps_bounds(points):
                material = (
                    mesh.materials[triangle.material_index]
                    if len(mesh.materials)
                    else None
                )
                triangles.append(
                    {
                        "corners": [list(p) for p in points],
                        "material": material.name if material else None,
                    }
                )
        if triangles:
            rows.append(
                {
                    "name": obj.name,
                    "fingerprint": object_fingerprint(obj),
                    "collections": [
                        collection.name for collection in obj.users_collection
                    ],
                    "triangles": triangles,
                }
            )
    assert any(
        row["name"] == "STREET227_Asphalt_clipped_beneath_retained_stone"
        for row in rows
    )
    capture = {
        "baselineSha256": BASELINE_SHA256,
        "scene": bpy.context.scene.name,
        "boundsWorldM": BOUNDS,
        "batches": rows,
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "native-surfaces.json").write_text(
        json.dumps(capture, separators=(",", ":")) + "\n"
    )
    print(
        "SARDINIA288_CAPTURE",
        len(rows),
        sum(len(row["triangles"]) for row in rows),
        flush=True,
    )


if __name__ == "__main__":
    main()

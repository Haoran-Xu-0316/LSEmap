"""Read the retained LRB roof below the unbuilt2025lower-roof rail trace.

Fixed read-only native inspection. Run in Blender's Text Editor; no native file
is saved and no objects,materials,UVs or room membership are changed.
"""

import hashlib
import json
import math
import sys
from itertools import pairwise
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
BASE_SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
OUT = ROOT / "result/blender/lrb284/native-rail-inspection.json"
TRACE = [(1272, 1160), (1553, 1062), (1548, 889), (1538, 860), (1521, 416)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(
            tuple(offset + i for i in face.vertices) for face in obj.data.polygons
        )
    return BVHTree.FromPolygons(vertices, faces)


def project(pixel):
    ring = next(
        row
        for row in json.loads((ROOT / "result/blender/site_geometry.json").read_text())[
            "buildings"
        ]
        if row["code"] == "LRB"
    )["rings"][0]
    direction = Vector(ring[7]) - Vector(ring[4])
    angle = math.atan2(direction.y, direction.x) - math.atan2(52, 926)
    shell = bpy.data.objects["LRB_V109_survey_dome_shell"]
    pts = [shell.matrix_world @ vertex.co for vertex in shell.data.vertices]
    centre = Vector(
        tuple((min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(2))
    )
    dx, dy = pixel[0] - 993, pixel[1] - 629
    return Vector(
        (
            centre.x + (math.cos(angle) * dx + math.sin(angle) * dy) / 22.5,
            centre.y + (math.sin(angle) * dx - math.cos(angle) * dy) / 22.5,
            20.24,
        )
    )


def main():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    assert len(bpy.data.objects) == 8780 and len(bpy.data.materials) == 2357
    originals = {obj.name: object_fingerprint(obj) for obj in bpy.data.objects}
    materials = {mat.name: material_fingerprint(mat) for mat in bpy.data.materials}
    exterior = [
        obj
        for obj in bpy.data.collections["LRB_EXTERIOR"].all_objects
        if obj.type == "MESH" and not obj.hide_render
    ]
    roof = [obj for obj in exterior if "roof" in obj.name.lower()]
    rails = [obj for obj in exterior if "rail" in obj.name.lower()]
    roof_trees = {obj.name: tree([obj]) for obj in roof}
    rail_trees = {obj.name: tree([obj]) for obj in rails}
    path = [project(pixel) for pixel in TRACE]
    samples = []
    for segment, (a, b) in enumerate(pairwise(path)):
        count = max(2, math.ceil((b - a).length / 0.25))
        for index in range(count + 1):
            point = a + (b - a) * index / count
            hits = []
            for name, bvh in roof_trees.items():
                hit = bvh.ray_cast(
                    Vector((point.x, point.y, 24.2)), Vector((0, 0, -1)), 5
                )
                if hit[0] is not None:
                    hits.append({"object": name, "z": hit[0].z})
            nearby = []
            for name, bvh in rail_trees.items():
                hit = bvh.find_nearest(point + Vector((0, 0, 0.55)))
                if hit[0] is not None:
                    nearby.append({"object": name, "distance": hit[3]})
            samples.append(
                {
                    "segment": segment,
                    "index": index,
                    "point": list(point),
                    "roofHits": sorted(hits, key=lambda row: -row["z"]),
                    "nearestExistingRails": sorted(
                        nearby, key=lambda row: row["distance"]
                    )[:2],
                }
            )
    report = {
        "version": 284,
        "buildingCode": "LRB",
        "readOnly": True,
        "baseline": str(BASE.relative_to(ROOT)),
        "baselineSha256": BASE_SHA,
        "tracePixels": TRACE,
        "registeredPath": [list(p) for p in path],
        "source": "4556-FBR-LR-ZZ-DR-A-110 P01 As Existing,17April2025",
        "registration": "210accepted roof rigid transform,no refit or arbitrary lateral adjustment",
        "samples": samples,
        "activeRoofAndRailObjects": [obj.name for obj in roof],
        "railMaterials": {
            obj.name: [m.name if m else None for m in obj.data.materials]
            for obj in rails
        },
        "originalObjects": len(originals),
        "originalMaterials": len(materials),
        "nativeSaved": False,
    }
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in originals.items()
    )
    assert all(
        material_fingerprint(bpy.data.materials[name]) == value
        for name, value in materials.items()
    )
    assert sha(BASE) == BASE_SHA
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("LRB284_RAIL_INSPECTED", len(samples), flush=True)


if __name__ == "__main__":
    main()

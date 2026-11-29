"""Capture evaluated v284 triangles around MAR's independently registered lift core."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/LSE_campus_detailed_v284.blend"
BASE_SHA = "7645e79fb70b42062e5b0b96cb5afa59ca2e1f2461f704d79856c6f793064ed8"
OUT = ROOT / "result/blender/mar-core286"
PLAN = ROOT / "result/blender/mar273/plan.json"
AUDIT = ROOT / "result/blender/mar273/audit.json"
OWNER = "MAR_PUBLIC_INTERIOR_study"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def overlaps(points, lower, upper):
    return all(
        min(point[axis] for point in points) <= upper[axis]
        and max(point[axis] for point in points) >= lower[axis]
        for axis in range(3)
    )


def evaluated_triangles(obj, graph, lower, upper):
    evaluated = obj.evaluated_get(graph)
    bounds = [evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box]
    if not overlaps(bounds, lower, upper):
        return None
    mesh = evaluated.to_mesh()
    if mesh is None:
        return None
    try:
        mesh.calc_loop_triangles()
        points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
        rows = []
        for triangle in mesh.loop_triangles:
            corners = [points[index] for index in triangle.vertices]
            if overlaps(corners, lower, upper):
                rows.append([list(corner) for corner in corners])
        if not rows:
            return None
        return {
            "name": obj.name,
            "collections": sorted(collection.name for collection in obj.users_collection),
            "actualObjectTriangleCount": len(mesh.loop_triangles),
            "modifiers": [modifier.type for modifier in obj.modifiers],
            "triangles": rows,
        }
    finally:
        evaluated.to_mesh_clear()


def collection_membership():
    rooms = read(ROOT / "web/tools/building-metadata.json")["spaces"]
    membership = {
        room["collection"]: sorted(
            obj.name for obj in bpy.data.collections[room["collection"]].all_objects
        )
        for room in rooms
    }
    assert len(membership) == 35
    return membership


def main():
    assert bpy.app.background and Path(bpy.data.filepath).resolve() == BASE
    assert sha(BASE) == BASE_SHA
    plan, audit = read(PLAN), read(AUDIT)
    shafts = plan["registration"]["shafts"]
    assert len(shafts) == 4
    xy = [point for shaft in shafts for point in shaft["envelope"]]
    lower = [min(point[axis] for point in xy) - 1.3 for axis in (0, 1)] + [12.39]
    upper = [max(point[axis] for point in xy) + 1.3 for axis in (0, 1)] + [21.96]
    site = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.window.scene = site
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()

    owned = bpy.data.collections[OWNER].all_objects
    expected = audit["addedFingerprints"]
    live = {}
    for name, fingerprint in expected.items():
        obj = owned[name]
        actual = object_fingerprint(obj)
        assert not obj.hide_render and actual == fingerprint, name
        live[name] = actual
    archived = {name: bpy.data.objects[name].hide_render for name in audit["archivedObjects"]}
    assert all(archived.values())
    lid = bpy.data.objects[plan["unmodifiedHigherPlate"]]
    lid_fingerprint = object_fingerprint(lid)
    assert lid_fingerprint == audit["retainedHigherPlateFingerprint"]

    nearby = []
    for obj in site.objects:
        if obj.type != "MESH" or obj.hide_render:
            continue
        mesh = evaluated_triangles(obj, graph, lower, upper)
        if mesh:
            nearby.append(mesh)
    assert set(live) <= {obj["name"] for obj in nearby}
    evidence = {
        "baselineSha256": BASE_SHA,
        "scopeBounds": [lower, upper],
        "sourceRegistrationSha256": sha(PLAN),
        "mar273ObjectsMatched": live,
        "olderObjectsArchived": archived,
        "protectedHigherPlate": {"name": lid.name, "fingerprint": lid_fingerprint},
        "roomMemberships": collection_membership(),
        "objects": sorted(nearby, key=lambda obj: obj["name"]),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "evaluated-core.json").write_text(json.dumps(evidence, separators=(",", ":")) + "\n")
    print("MAR_CORE286_CAPTURED", len(nearby), sum(len(obj["triangles"]) for obj in nearby), flush=True)


if __name__ == "__main__":
    main()

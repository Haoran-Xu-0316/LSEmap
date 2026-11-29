"""Reopen the LRB284 component in a fresh Blender process and inspect real solids.

No construction code runs here. Check closed outward-facing parts,actual guard
height,foot-to-roof support,post/rail contacts,UVs and the protected283campus.
"""

import collections
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import (
    discard_unused_component_materials,
    object_fingerprint,
    update_scene,
)
from refine_lrb284 import (
    BASE,
    BASE_SHA,
    COMPONENT,
    HEIGHT,
    MATERIAL,
    OUT,
    OWNER,
    PREFIX,
    ROOF_Z,
    check_protected,
    protected_state,
    sha,
)


def groups(mesh):
    neighbours = [set() for _ in mesh.vertices]
    for edge in mesh.edges:
        a, b = edge.vertices
        neighbours[a].add(b)
        neighbours[b].add(a)
    unseen, result = set(range(len(mesh.vertices))), []
    while unseen:
        first = unseen.pop()
        ids, pending = {first}, [first]
        while pending:
            for neighbour in neighbours[pending.pop()] & unseen:
                unseen.remove(neighbour)
                ids.add(neighbour)
                pending.append(neighbour)
        result.append(ids)
    return result


def solid_metrics(obj):
    result = []
    for ids in groups(obj.data):
        points = [obj.matrix_world @ obj.data.vertices[i].co for i in ids]
        # Native coordinates are float32. Accumulating large world positions in
        # another float32 Vector introduced30.5micrometre false column/foot
        # differences. Sum the actual vertex values in double precision instead.
        centre_values = [
            math.fsum(float(point[axis]) for point in points) / len(points)
            for axis in range(3)
        ]
        centre = Vector(centre_values)
        edges, directed = collections.Counter(), collections.Counter()
        volume = 0
        faces = [face for face in obj.data.polygons if set(face.vertices) <= ids]
        assert len(faces) == (6 if "feet" in obj.name else 14)
        for face in faces:
            ring = list(face.vertices)
            local = [obj.matrix_world @ obj.data.vertices[i].co - centre for i in ring]
            assert face.area > 1e-8
            volume += sum(
                local[0].dot(local[i].cross(local[i + 1])) / 6
                for i in range(1, len(local) - 1)
            )
            for a, b in zip(ring, ring[1:] + ring[:1]):
                edges[tuple(sorted((a, b)))] += 1
                directed[(a, b)] += 1
            uv = [obj.data.uv_layers[0].data[loop].uv for loop in face.loop_indices]
            assert all(math.isfinite(value) for point in uv for value in point)
            area = sum(a.x * b.y - b.x * a.y for a, b in zip(uv, uv[1:] + uv[:1])) / 2
            assert abs(area) > 1e-8
        assert set(edges.values()) == {2}
        assert all(count == directed[(b, a)] for (a, b), count in directed.items())
        assert volume > 0, (obj.name, volume)
        result.append(
            {
                "centre": centre_values,
                "bounds": [
                    [min(p[i] for p in points), max(p[i] for p in points)]
                    for i in range(3)
                ],
                "positiveVolume": volume,
                "closedFaces": len(faces),
            }
        )
    return result


def tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend(
            tuple(offset + i for i in face.vertices) for face in obj.data.polygons
        )
    return BVHTree.FromPolygons(vertices, faces)


def main():
    audit = json.loads((OUT / "audit.json").read_text())
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"]
    assert sha(COMPONENT) == audit["componentSha256"]
    assert sha(ROOT / "web/tools/refine_lrb284.py") == audit["authoringScriptSha256"]
    assert sha(Path(__file__)) == audit["verificationScriptSha256"]
    assert all(sha(ROOT / p) == h for p, h in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = protected_state()
    assert before == json.loads((OUT / "protected-source-state.json").read_text())
    material_names = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        assert obj.parent is None and not obj.constraints and not obj.modifiers
        bpy.data.collections[OWNER].objects.link(obj)
        assert (
            obj.type == "MESH"
            and not obj.hide_render
            and obj["destinationCollection"] == OWNER
        )
        assert len(obj.data.materials) == len(obj.data.uv_layers) == 1
        obj.data.materials[0] = bpy.data.materials[MATERIAL]
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    removed = discard_unused_component_materials(material_names, audit)
    update_scene()
    protection = check_protected(before)
    objects = {obj.name: obj for obj in target.objects}
    metrics = {name: solid_metrics(obj) for name, obj in objects.items()}
    uprights = metrics[PREFIX + "uprights"]
    feet = metrics[PREFIX + "mounting_feet"]
    assert len(uprights) == len(feet) == audit["postCount"]
    assert len(metrics[PREFIX + "horizontal_rails"]) == 2 * (
        len(audit["registeredPath"]) - 1
    )
    all_points = [
        obj.matrix_world @ v.co for obj in target.objects for v in obj.data.vertices
    ]
    actual_height = max(p.z for p in all_points) - min(p.z for p in all_points)
    assert abs(actual_height - HEIGHT) < 2e-5, actual_height
    rail_tree = tree([objects[PREFIX + "horizontal_rails"]])
    roof_tree = tree(
        [
            obj
            for obj in bpy.data.collections[OWNER].all_objects
            if obj.type == "MESH"
            and not obj.hide_render
            and "roof" in obj.name.lower()
            and not obj.name.startswith(PREFIX)
        ]
    )
    contacts = []
    for row in uprights:
        centre = Vector(row["centre"])
        lo, hi = row["bounds"][2]
        assert (
            abs(lo - (ROOF_Z + 0.01)) < 2e-5
            and abs(hi - (ROOF_Z + HEIGHT - 0.0175)) < 2e-5
        )
        top = Vector((centre.x, centre.y, hi))
        nearest = rail_tree.find_nearest(top)
        assert nearest[0] is not None and nearest[3] < 0.018
        for z in [0.55, HEIGHT - 0.0175]:
            hit = rail_tree.find_nearest(Vector((centre.x, centre.y, ROOF_Z + z)))
            assert hit[0] is not None and hit[3] < 0.018
        support = roof_tree.ray_cast(
            Vector((centre.x, centre.y, ROOF_Z + 0.15)), Vector((0, 0, -1)), 0.3
        )
        assert support[0] is not None and abs(support[0].z - ROOF_Z) < 2e-5
        matching = min(
            feet, key=lambda foot: math.dist(foot["centre"][:2], row["centre"][:2])
        )
        assert math.dist(matching["centre"][:2], row["centre"][:2]) < 2e-5
        assert abs(matching["bounds"][2][0] - ROOF_Z) < 2e-5
        assert abs(matching["bounds"][2][1] - lo) < 2e-5
        contacts.append(
            {
                "postXY": row["centre"][:2],
                "roofZ": support[0].z,
                "topRailSurfaceDistance": nearest[3],
                "footMeetsPost": True,
            }
        )
    assert sha(BASE) == BASE_SHA
    result = {
        "version": 284,
        "buildingCode": "LRB",
        "status": "passed-native-candidate",
        "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA,
        "componentSha256": sha(COMPONENT),
        "authoringScriptSha256": audit["authoringScriptSha256"],
        "verificationScriptSha256": sha(Path(__file__)),
        "actualHeightMetres": actual_height,
        "actualPostCount": len(uprights),
        "closedOutwardParts": sum(map(len, metrics.values())),
        "positiveVolumesAndClosedManifolds": True,
        "finiteNondegenerateUVs": True,
        "postRoofFootAndRailContacts": contacts,
        "realMeshMetrics": metrics,
        "protection": protection,
        "discardedAppendMaterialDuplicates": removed,
        "nativeSaved": False,
    }
    (OUT / "fresh-process-verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print("LRB284_FRESH_NATIVE_VERIFIED", len(uprights), actual_height, flush=True)


if __name__ == "__main__":
    main()

"""Independently verify CBG284 actual saved panes and unchanged optical values."""

import collections
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_architectural_glass import shape_signature
from refine_cbg284 import (
    BASE,
    MATERIAL,
    NEW,
    OUT,
    SHA,
    SOURCE,
    capture,
    load_component,
    protection,
    sha,
    write,
)
from refine_ground_orientation199 import closed_islands, signed_volume
from refine_kgs_surface237 import normal_record
from refine_ksw_exterior219 import modifier_state
from refine_portsmouth_exterior207 import material_fingerprint


def geometry_proof(source, target):
    assert shape_signature(source) == shape_signature(target)
    assert normal_record(source.data) == normal_record(target.data)
    assert modifier_state(source) == modifier_state(target)
    assert len(source.data.materials) == len(target.data.materials) == 1
    old, new = source.data.materials[0], target.data.materials[0]
    assert not old.get("webClosedGlazing") and new.get("webClosedGlazing") is True
    # Full original material graph and every custom property remain identical,
    # with exactly one deliberate near-surface certification property added.
    del new["webClosedGlazing"]
    try:
        assert material_fingerprint(new) == material_fingerprint(old)
    finally:
        new["webClosedGlazing"] = True
    assert abs(new["webOpacity"] - 0.4) < 1e-7
    bm = bmesh.new()
    bm.from_mesh(target.data)
    bm.normal_update()
    islands = closed_islands(bm)
    volumes = []
    for faces, closed in islands:
        assert closed and signed_volume(faces) > 1e-8
        directed = collections.Counter()
        # A consistently outward manifold has opposite traversal at every edge.
        for face in faces:
            indices = [v.index for v in face.verts]
            for a, b in zip(indices, indices[1:] + indices[:1]):
                directed[(a, b)] += 1
        assert all(count == directed[(b, a)] == 1 for (a, b), count in directed.items())
        volumes.append(signed_volume(faces))
    bm.free()
    # Each certified shell has one outward-facing first intersection from each
    # side. A positive volume alone would miss inverted local face patches.
    groups = []
    adjacency = [set() for _ in target.data.vertices]
    for edge in target.data.edges:
        a, b = edge.vertices
        adjacency[a].add(b)
        adjacency[b].add(a)
    remaining = set(range(len(adjacency)))
    while remaining:
        seed = remaining.pop()
        found = {seed}
        queue = [seed]
        while queue:
            for other in adjacency[queue.pop()] & remaining:
                remaining.remove(other)
                found.add(other)
                queue.append(other)
        groups.append(found)
    checked = 0
    double_sided_hits = 0
    for group in groups:
        vertices = [target.matrix_world @ target.data.vertices[i].co for i in group]
        centre = sum(vertices, Vector()) / len(vertices)
        Vector(tuple(min(p[k] for p in vertices) for k in range(3)))
        Vector(tuple(max(p[k] for p in vertices) for k in range(3)))
        faces = [f for f in target.data.polygons if set(f.vertices) <= group]
        face = max(faces, key=lambda f: f.area)
        normal = (
            target.matrix_world.inverted().transposed().to_3x3() @ face.normal
        ).normalized()
        remap = {v: i for i, v in enumerate(sorted(group))}
        tree = BVHTree.FromPolygons(
            [target.matrix_world @ target.data.vertices[i].co for i in sorted(group)],
            [[remap[i] for i in f.vertices] for f in faces],
            all_triangles=False,
        )
        for sign in [-1, 1]:
            start = centre + normal * sign * 0.3
            point, n, _index, distance = tree.ray_cast(start, -normal * sign, 0.6)
            assert point is not None and n.dot(normal * sign) > 0.99
            assert 0.24 < distance < 0.31
            second, n2, _index2, distance2 = tree.ray_cast(
                point - normal * sign * 0.0001, -normal * sign, 0.12
            )
            assert second is not None and n2.dot(normal * sign) < -0.99
            assert 0.025 < distance2 < 0.045
            checked += 1
            double_sided_hits += 2
    return {
        "meshPositionsIndicesNormalsUVAndMatrixExact": True,
        "modifierStateExact": True,
        "materialGraphAndAllOriginalOpticalValuesExact": True,
        "webOpacityRetained": float(new["webOpacity"]),
        "onlyAddedMaterialProperty": "webClosedGlazing",
        "closedOutwardComponents": len(islands),
        "minimumSignedVolumeM3": min(volumes),
        "actualNearOutwardFaceRays": checked,
        "oldDoubleSidedSurfaceHits": double_sided_hits,
        "certifiedFrontSideSurfaceHits": checked,
        "eachShellOppositeFaceTraversal": True,
        "newTriangles": 0,
        "singlePhysicalNearSurfacePolicy": True,
    }


def main():
    audit = json.loads((OUT / "audit.json").read_text())
    assert (
        sha(BASE) == SHA
        and sha(ROOT / audit["componentPath"]) == audit["componentSha256"]
    )
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = capture()
    load_component(audit)
    assert object_fingerprint(bpy.data.objects[NEW]) == audit["addedFingerprints"][NEW]
    assert (
        material_fingerprint(bpy.data.materials[MATERIAL])
        == audit["newMaterialGraphs"][MATERIAL]
    )
    proof = geometry_proof(bpy.data.objects[SOURCE], bpy.data.objects[NEW])
    kept = protection(before, [NEW], [SOURCE], [MATERIAL])
    result = {
        "status": "passed-bounded-candidate",
        "freshBlenderProcess": True,
        "nativeSaved": False,
        "baselineSha256": SHA,
        "componentSha256": audit["componentSha256"],
        "geometry": proof,
        "protection": kept,
        "verifierScriptSha256": sha(Path(__file__)),
    }
    write(OUT / "fresh-process-verification.json", result)
    print(
        "CBG284_FRESH_VERIFIED",
        proof["closedOutwardComponents"],
        proof["actualNearOutwardFaceRays"],
        flush=True,
    )


if __name__ == "__main__":
    main()

"""Reopen the composed campus and verify source preservation and export ownership."""

import sys
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
import integrate_campus284 as config
from integrate_exterior_round194 import object_fingerprint, update_scene
from public_interior_objects import (
    public_interior_display_group,
    public_interior_objects,
)


def verify_saw(audit):
    metadata = config.read(ROOT / "web/tools/building-metadata.json")
    building = next(part for part in metadata["buildings"] if part["code"] == "SAW")
    published = {
        obj.name for obj in public_interior_objects(building) if not obj.hide_render
    }
    groups = audit["publicInteriorDisplayGroups"]
    assert len(groups) == 22 and set(groups) <= published
    for name, group in groups.items():
        assert public_interior_display_group("SAW", bpy.data.objects[name]) == group
    assert all(
        not bpy.data.objects[name].hide_render
        for name in audit["unchangedVisibleObjects"]
    )
    for name, alias in audit["webGeometrySources"].items():
        assert bpy.data.objects[name]["webGeometrySource"] == alias


def surface_probes(components):
    probes = []
    for component in components:
        for name in component.audit["addedObjects"]:
            obj = bpy.data.objects[name]
            if obj.type != "MESH":
                continue
            mesh = obj.data
            mesh.calc_loop_triangles()
            vertices = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
            triangles = list(mesh.loop_triangles)
            indices = [tuple(triangle.vertices) for triangle in triangles]
            tree = BVHTree.FromPolygons(vertices, indices, all_triangles=True)
            sample_count = min(24, len(triangles))
            assert sample_count, name
            sampled = {i * len(triangles) // sample_count for i in range(sample_count)}
            object_probes = []
            # Triangle centroids remain on the rendered face even on twisted quads.
            # A shorter ray keeps thin, closely spaced seals from hiding each other.
            for candidates in (sorted(sampled), range(len(triangles))):
                for index in candidates:
                    a, b, c = (vertices[i] for i in indices[index])
                    normal = (b - a).cross(c - a)
                    if normal.length_squared < 1e-20:
                        continue
                    normal.normalize()
                    centre = (a + b + c) / 3
                    for distance in (0.03, 0.005, 0.001, 0.00025):
                        origin = centre + normal * distance
                        hit = tree.ray_cast(origin, -normal, distance + 0.0001)
                        if hit[2] == index and abs(hit[3] - distance) < 0.0001:
                            object_probes.append(
                                {
                                    "code": component.code,
                                    "object": name,
                                    "origin": list(origin),
                                    "direction": list(-normal),
                                    "distance": hit[3],
                                    "materials": [
                                        mesh.materials[
                                            triangles[index].material_index
                                        ].name
                                    ],
                                    "collection": obj.users_collection[0].name,
                                    "webGeometrySource": obj.get(
                                        "webGeometrySource", name
                                    ),
                                }
                            )
                            break
                    if len(object_probes) == sample_count:
                        break
                if object_probes:
                    break
            assert object_probes, name
            probes.extend(object_probes)
    return probes


def main():
    out = config.OUT
    components = config.accepted_components()
    record = config.read(out / "building-refinement.json")
    manifest = config.read(out / "accepted-components.json")
    native_sha = config.sha(config.DESTINATION)
    assert native_sha == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    assert manifest["rootReviewSha256"] == config.sha(config.REVIEW)
    assert manifest["authoringScriptSha256"] == config.sha(
        ROOT / "web/tools/integrate_campus284.py"
    )
    assert manifest["components"] == {
        part.code: part.audit["componentSha256"] for part in components
    }
    archived = {name for part in components for name in part.audit["archivedObjects"]}
    added = {name for part in components for name in part.audit["addedObjects"]}
    assert added == set(record["addedObjects"]) and archived == set(
        record["archivedObjects"]
    )
    assert not record["changedObjects"]

    preservation = config.load_module(
        "campus284_preservation", "web/tests/verify_campus275.py"
    )
    bpy.ops.wm.open_mainfile(filepath=str(config.BASE))
    update_scene()
    before = preservation.capture_source(config)
    images = sorted(image.name for image in bpy.data.images)
    assert len(before["objects"]) == 8780 and len(before["materials"]) == 2357
    bpy.ops.wm.open_mainfile(filepath=str(config.DESTINATION))
    update_scene()
    after = preservation.capture_source(config)
    for name, original in before["objects"].items():
        expected = dict(original)
        visibility = list(before["visibility"][name])
        if name in archived:
            expected["hidden"] = True
            visibility[0] = visibility[2] = True
        assert after["objects"][name] == expected, name
        assert after["visibility"][name] == visibility, name
    assert set(after["objects"]) == set(before["objects"]) | added
    assert after["rooms"] == before["rooms"] and len(after["rooms"]) == 35
    assert after["campusRooms"] == before["campusRooms"]
    assert sorted(image.name for image in bpy.data.images) == images
    materials = dict(before["materials"])
    for part in components:
        audit = part.audit
        graphs = audit.get(
            "newMaterialGraphs", audit.get("addedMaterialFingerprints", {})
        )
        assert len(graphs) == audit["newMaterials"] and not (
            materials.keys() & graphs.keys()
        )
        materials.update(graphs)
        for name in audit["addedObjects"]:
            obj = bpy.data.objects[name]
            assert not obj.hide_render
            assert (
                object_fingerprint(obj)
                == audit["addedFingerprints"][name]
                == record["addedFingerprints"][name]
            )
            assert [m.name for m in obj.data.materials] == audit[
                "replacementMaterialBindings"
            ][name]
            owner = audit.get("objectOwners", {}).get(name, part.owner)
            assert sorted(collection.name for collection in obj.users_collection) == [
                owner
            ], name
        if part.code == "SAW":
            verify_saw(audit)
        elif part.code == "CBG":
            verifier = config.load_module("campus284_cbg", "web/tests/verify_cbg284.py")
            verifier.geometry_proof(
                bpy.data.objects[verifier.SOURCE], bpy.data.objects[verifier.NEW]
            )
        elif part.code == "SITE":
            verifier = config.load_module(
                "campus284_portsmouth", "web/tests/verify_portsmouth285.py"
            )
            verifier.geometry_proof(audit)
    assert after["materials"] == materials
    assert (
        config.sha(config.BASE) == config.BASE_SHA
        and config.sha(config.DESTINATION) == native_sha
    )

    probes = surface_probes(components)
    config.write(out / "production-probes.json", probes)
    config.write(
        out / "independent-verification.json",
        {
            "status": "passed-bounded-integration",
            "freshBlenderProcess": True,
            "baselineSha256": config.BASE_SHA,
            "sourceModelSha256": native_sha,
            "originalObjectsProtected": len(before["objects"]),
            "originalMaterialGraphsProtected": len(before["materials"]),
            "roomMembershipsProtected": len(before["rooms"]),
            "completeCampusSavedAndReopened": True,
            "productionProbes": len(probes),
            "components": manifest["components"],
            "onlyDeclaredVisibilityChanges": sorted(archived),
        },
    )
    print("CAMPUS284_INDEPENDENTLY_VERIFIED", native_sha, flush=True)


if __name__ == "__main__":
    main()

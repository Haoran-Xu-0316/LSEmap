"""Assemble the reviewed Cowdray, 5 Lincoln's Inn Fields and Portsmouth work."""

import hashlib
import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from public_interior_objects import public_interior_objects
import refine_cowdray_exterior299 as cowdray
import refine_five_lincoln299 as five_lincoln
import refine_portsmouth_drainage299 as portsmouth

BASE, BASE_SHA = portsmouth.BASE, portsmouth.BASE_SHA
NATIVE = ROOT / "result/blender/v299-verified"
OUTPUT = NATIVE / "stage299"
DESTINATION = NATIVE / "LSE_campus_detailed_v299.blend"
COMPONENTS = (("COW", cowdray, "passed-cowdray-exterior-fresh-reopen"),
              ("5LF", five_lincoln, "passed-5lf-fresh-reopen"),
              ("SITE", portsmouth, None))


def accepted_components():
    assert sha(BASE) == BASE_SHA
    reports, audits = [], {}
    for code, module, proof_status in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        assert audit["baselineSha256"] == BASE_SHA and audit["building"] == code
        assert audit["destinationCollection"] == module.COLLECTION and not audit["changedObjects"]
        component = ROOT / audit["componentPath"]
        assert sha(component) == audit["componentSha256"]
        evidence = dict(audit["sourceHashes"])
        if proof_status:
            proof = read(module.OUT / "fresh-process-verification.json")
            assert proof["status"] == proof_status and proof["freshBlenderProcess"]
            assert proof["baselineSha256"] == BASE_SHA and proof["componentSha256"] == audit["componentSha256"]
            assert proof["fit"] == audit["fit"] and len(proof["views"]) >= 2
            evidence.update(proof["views"])
        for relative, checksum in evidence.items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def build():
    reports, _ = accepted_components()
    baseline_proof = BASE.parent / "stage298"
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=baseline_proof, version=299,
              scope="Photographed Cowdray doors and fanlight, 5 Lincoln’s Inn Fields main elevation, and Old Curiosity Shop frontage drainage.")
    path = OUTPUT / "building-refinement.json"
    record, previous = read(path), read(baseline_proof / path.name)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)


def detached_room_membership(room):
    collection, scene = room["collection"], room["scene"]
    members = set(bpy.data.collections[collection].all_objects.keys())
    assert members == set(room["objects"]) == set(bpy.data.scenes[scene].objects.keys()), collection
    assert members.isdisjoint(bpy.data.scenes["00_CAMPUS_COMPLETE"].objects.keys()), collection
    return members


def verify_model_integration(base, baseline_sha, destination, output, components, audits,
                             protected_independent_rooms=(), expected_images=()):
    record = read(output / "building-refinement.json")
    digest = sha(destination)
    assert digest == record["sourceModelSha256"]
    added = {name for audit in audits.values() for name in audit["addedObjects"]}
    archived = {name for audit in audits.values() for name in audit["archivedObjects"]}
    assert added == set(record["addedObjects"]) and archived == set(record["archivedObjects"])
    authoring = read(ROOT / "web/tools/building-metadata.json")
    new_rooms = record["independentRooms"]
    new_collections = {room["collection"] for room in new_rooms}
    authored_rooms = [item["collection"] for item in authoring["spaces"]]
    assert len(authored_rooms) == len(set(authored_rooms))
    rooms = [collection for collection in authored_rooms if collection not in new_collections]

    bpy.ops.wm.open_mainfile(filepath=str(base))
    update_scene()
    before = cowdray.snapshot(rooms)
    for room in protected_independent_rooms:
        detached_room_membership(room)
    assert all(room["collection"] not in bpy.data.collections for room in new_rooms)
    visibility = {obj.name: (obj.hide_viewport, obj.hide_get()) for obj in bpy.data.objects}
    images = set(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(destination))
    update_scene()
    after = cowdray.snapshot(rooms)

    assert set(after["objects"]) == set(before["objects"]) | added
    # Only the links explicitly approved by each source audit may change.
    reused = {}
    for code, audit in audits.items():
        names = audit.get("existingExteriorObjects", [])
        if names:
            building = next(b for b in authoring["buildings"] if b["code"] == code)
            for name in names:
                assert name not in reused and name in before["objects"] and name not in archived
                assert code + "_EXTERIOR" in before["objects"][name]["owners"]
                reused[name] = building["interiorCollection"]
    recorded = {name: link["collection"] for link in record.get("existingPublicLinks", [])
                for name in link.get("existingExteriorObjects", [])}
    assert recorded == reused
    for name, state in before["objects"].items():
        expected = state | {"hidden": True} if name in archived else state
        if name in reused:
            assert reused[name] not in state["owners"] and not state["hidden"]
            expected = state | {"owners": sorted(state["owners"] + [reused[name]])}
        assert after["objects"][name] == expected, name
        if name not in archived:
            obj = bpy.data.objects[name]
            assert (obj.hide_viewport, obj.hide_get()) == visibility[name], name

    fits, new_materials = {}, {}
    for code, module, _ in components:
        audit = audits[code]
        for name in audit["addedObjects"]:
            obj = bpy.data.objects[name]
            assert not obj.hide_render and name in bpy.data.collections[audit["destinationCollection"]].objects
            assert object_fingerprint(obj) == audit["addedFingerprints"][name] == record["addedFingerprints"][name]
        fits[code] = module.verify_fit()
        assert fits[code] == audit["fit"], code
        new_materials.update(audit.get("newMaterialGraphs", {}))
    assert after["materials"] == before["materials"] | new_materials
    assert before["rooms"] == after["rooms"] and before["campusRooms"] == after["campusRooms"]
    retained_independent_rooms = {room["collection"]: len(detached_room_membership(room))
                                  for room in protected_independent_rooms}
    independent_rooms = {}
    for room in new_rooms:
        members = detached_room_membership(room)
        assert members <= added
        independent_rooms[room["collection"]] = len(members)
    linked_public_interiors = {}
    for link in record.get("existingPublicLinks", []):
        collection = link["collection"]
        building = next(item for item in authoring["buildings"] if item.get("interiorCollection") == collection)
        selected = {obj.name for obj in public_interior_objects(building) if not obj.hide_render}
        assert set(link["objects"]) <= selected & added, collection
        original = link.get("existingExteriorObjects", [])
        assert set(original) <= selected & set(reused), collection
        linked_public_interiors[collection] = len(link["objects"]) + len(original)
    expected_images = {image["name"]: image for image in expected_images}
    assert images.isdisjoint(expected_images)
    assert set(bpy.data.images.keys()) == images | expected_images.keys()
    for name, image in expected_images.items():
        packed = bpy.data.images[name].packed_file
        assert packed and packed.size == image["bytes"], name
        assert hashlib.sha256(packed.data).hexdigest() == image["sha256"], name
    assert sha(base) == baseline_sha and sha(destination) == digest
    write(output / "independent-verification.json", {
        "status": "passed-bounded-integration", "completeCampusSavedAndReopened": True,
        "freshBlenderProcess": True, "baselineSha256": baseline_sha, "sourceModelSha256": digest,
        "originalObjectsProtected": len(before["objects"]), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(rooms), "roomMembershipsAdded": len(new_rooms),
        "newIndependentRooms": independent_rooms, "retainedIndependentRooms": retained_independent_rooms,
        "linkedPublicInteriors": linked_public_interiors,
        "addedObjects": len(added),
        "archivedObjects": len(archived), "addedMaterials": len(new_materials), "addedImages": len(expected_images),
        "componentFits": fits,
    })
    print(f"CAMPUS{record['version']}_INDEPENDENT_REOPEN", len(added), len(archived), len(rooms), flush=True)


verify_exterior_integration = verify_model_integration


def verify():
    _, audits = accepted_components()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits)


if __name__ == "__main__":
    build()

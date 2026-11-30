"""Integrate and reopen the documented v295 facades and Marshall classroom."""

import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
import build_mar204_room295 as mar
import refine_lincoln_fronts295 as lincoln
import refine_old_courtyard295 as old

VERSION = 295
NATIVE = mar.NATIVE
BASE, BASE_SHA = mar.BASE, mar.BASE_SHA
OUT = NATIVE / f"stage{VERSION}"
DESTINATION = NATIVE / f"LSE_campus_detailed_v{VERSION}.blend"
METADATA = ROOT / "web/tools/building-metadata.json"
COMPONENTS = (
    ("OLD", "old-courtyard295", old.OWNER, old.verify_fit),
    ("51L", "lincoln-fronts295", lincoln.OWNER, lincoln.verify_fit),
    ("MAR", "mar204-room295", mar.COLLECTION, mar.verify_fit),
)


def accepted_components():
    assert sha(BASE) == BASE_SHA
    paths, audits, accepted = [], {}, {}
    for code, folder, collection, _ in COMPONENTS:
        base = NATIVE / folder
        audit_path, proof_path, review_path = (
            base / name for name in ("audit.json", "fresh-process-verification.json", "acceptance.json")
        )
        audit, proof, review = map(read, (audit_path, proof_path, review_path))
        assert audit["building"] == code and audit["destinationCollection"] == collection
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert not audit["changedObjects"] and proof["freshBlenderProcess"]
        assert proof["status"].startswith("passed") and review["status"] == "passed-local-visual-review"
        assert proof["fit"] == audit["fit"] and proof["fit"]
        assert proof["views"] == review["views"] and len(proof["views"]) >= 2
        assert review["freshProofSha256"] == sha(proof_path)
        digest = sha(ROOT / audit["componentPath"])
        assert audit["componentSha256"] == proof["componentSha256"] == review["componentSha256"] == digest
        for path, expected in {**audit.get("sourceHashes", {}), **proof["views"]}.items():
            assert sha(ROOT / path) == expected, path
        paths.append((code, str(audit_path.relative_to(ROOT)), collection))
        audits[folder] = audit
        accepted[folder] = {
            "componentSha256": digest,
            "auditSha256": sha(audit_path),
            "proofSha256": sha(proof_path),
            "reviewSha256": sha(review_path),
            "fit": proof["fit"],
        }
    return paths, audits, accepted


def build():
    paths, _, accepted = accepted_components()
    integrate(base=BASE, destination=DESTINATION, proof=OUT, reports=paths,
              baseline_proof=NATIVE / "stage294", version=VERSION,
              scope="Old Building Clare Market stone and glazing, the 51L corner entrance and the documented Marshall 2.04 room.")
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage294/building-refinement.json")
    for name in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[name] = previous[name]
    write(path, record)
    write(OUT / "accepted-components.json", {"version": VERSION, "baselineSha256": BASE_SHA,
        "sourceModelSha256": record["sourceModelSha256"], "authoringScriptSha256": sha(Path(__file__)),
        "components": accepted})


def verify():
    _, audits, accepted = accepted_components()
    manifest = read(OUT / "accepted-components.json")
    record = read(OUT / "building-refinement.json")
    digest = sha(DESTINATION)
    assert manifest["components"] == accepted and manifest["authoringScriptSha256"] == sha(Path(__file__))
    assert digest == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    added = {name for audit in audits.values() for name in audit["addedObjects"]}
    archived = {name for audit in audits.values() for name in audit["archivedObjects"]}
    assert added == set(record["addedObjects"]) and archived == set(record["archivedObjects"])
    preservation = load_module("campus295_preservation", "web/tests/verify_campus241.py")
    preservation.BASE_SHA = BASE_SHA
    prior_rooms = [item["collection"] for item in read(METADATA)["spaces"] if item["id"] != "mar-204"]
    assert len(prior_rooms) == len(set(prior_rooms)) == 35

    def capture():
        state = preservation.capture_source(prior_rooms)
        state["visibility"] = {obj.name: (obj.hide_render, obj.hide_viewport, obj.hide_get())
                               for obj in bpy.data.objects}
        return state

    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = capture()
    assert mar.COLLECTION not in bpy.data.collections
    images = set(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    after = capture()
    assert set(after["objects"]) == set(before["objects"]) | added
    for name, original in before["objects"].items():
        if name in archived:
            original = {**original, "hidden": True}
            assert after["visibility"][name][0], name
        else:
            assert after["visibility"][name] == before["visibility"][name], name
        assert after["objects"][name] == original, name
    for audit in audits.values():
        fingerprints = audit.get("addedFingerprints", {})
        for name in audit["addedObjects"]:
            assert not after["visibility"][name][0], name
            actual = object_fingerprint(bpy.data.objects[name])
            assert actual == record["addedFingerprints"][name] == fingerprints.get(name, actual)
    materials = {name: graph for audit in audits.values() for name, graph in audit.get("newMaterialGraphs", {}).items()}
    assert after["materials"] == before["materials"] | materials
    assert not set(materials) & set(before["materials"])
    assert after["rooms"] == before["rooms"] and len(after["rooms"]) == 35
    assert after["campusRooms"] == before["campusRooms"]
    assert set(bpy.data.images.keys()) == images
    room = bpy.data.collections[mar.COLLECTION]
    members = {obj.name for obj in room.all_objects}
    assert members == set(audits["mar204-room295"]["addedObjects"])
    assert members == {obj.name for obj in bpy.data.scenes[mar.SCENE].objects}
    assert not members & set(bpy.data.scenes["00_CAMPUS_COMPLETE"].objects.keys())
    for _, folder, _, check in COMPONENTS:
        assert check() == audits[folder]["fit"], folder
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(OUT / "independent-verification.json", {"status": "passed-bounded-integration",
        "freshBlenderProcess": True, "completeCampusSavedAndReopened": True,
        "baselineSha256": BASE_SHA, "sourceModelSha256": digest,
        "originalObjectsProtected": len(before["objects"]), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "roomMembershipsAdded": 1,
        "newRoomObjects": len(members), "newRoomConfinedToIndependentScene": True,
        "addedObjects": len(added), "archivedObjects": len(archived),
        "addedMaterials": len(materials), "addedImages": 0,
        "componentFits": {name: entry["fit"] for name, entry in accepted.items()}})


if __name__ == "__main__":
    build()

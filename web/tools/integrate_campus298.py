"""Integrate the accepted Sardinia House entrance and verify the complete campus."""

import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
import refine_sardinia_entry298 as sardinia

VERSION = 298
NATIVE = ROOT / "result/blender"
VERIFIED = NATIVE / "v298-verified"
OUTPUT = VERIFIED / f"stage{VERSION}"
DESTINATION = VERIFIED / f"LSE_campus_detailed_v{VERSION}.blend"


def accepted_component():
    audit_path = sardinia.OUT / "audit.json"
    proof_path = sardinia.OUT / "fresh-process-verification.json"
    acceptance = read(sardinia.OUT / "acceptance.json")
    audit, proof = read(audit_path), read(proof_path)
    assert audit["building"] == "SAR" and audit["destinationCollection"] == sardinia.COLLECTION
    assert sha(sardinia.BASE) == audit["baselineSha256"] == proof["baselineSha256"] == sardinia.BASE_SHA
    assert proof["freshBlenderProcess"] and proof["status"] == "passed-sardinia-entry-fresh-reopen"
    assert proof["fit"] == audit["fit"] and len(proof["views"]) == 2
    assert acceptance["status"] == "passed-local-visual-review" and acceptance["freshProofSha256"] == sha(proof_path)
    assert acceptance["views"] == proof["views"]
    assert sha(ROOT / audit["componentPath"]) == audit["componentSha256"] == proof["componentSha256"]
    for relative, expected in (audit["sourceHashes"] | proof["views"]).items():
        assert sha(ROOT / relative) == expected, relative
    return audit_path, audit


def build():
    audit_path, _ = accepted_component()
    integrate(base=sardinia.BASE, destination=DESTINATION, proof=OUTPUT,
              reports=[("SAR", str(audit_path.relative_to(ROOT)), sardinia.COLLECTION)],
              baseline_proof=NATIVE / "stage297", version=VERSION,
              scope="Sardinia House glazed timber entry, pavement lights, five internal treads and projecting iron sign.")
    report_path = OUTPUT / "building-refinement.json"
    report = read(report_path)
    previous = read(NATIVE / "stage297/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        report[key] = previous[key]
    write(report_path, report)


def verify():
    _, audit = accepted_component()
    report = read(OUTPUT / "building-refinement.json")
    digest = sha(DESTINATION)
    assert digest == report["sourceModelSha256"]
    added, archived = set(audit["addedObjects"]), set(audit["archivedObjects"])
    assert added == set(report["addedObjects"]) and archived == set(report["archivedObjects"])
    preservation = load_module("campus298_preservation", "web/tests/verify_campus241.py")
    preservation.BASE_SHA = sardinia.BASE_SHA
    metadata = read(ROOT / "web/tools/building-metadata.json")
    rooms = [item["collection"] for item in metadata["spaces"]]
    assert len(rooms) == len(set(rooms)) == 36

    bpy.ops.wm.open_mainfile(filepath=str(sardinia.BASE))
    update_scene()
    before = preservation.capture_source(rooms)
    visible = {obj.name: (obj.hide_viewport, obj.hide_get()) for obj in bpy.data.objects}
    image_names = set(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    after = preservation.capture_source(rooms)

    assert set(after["objects"]) == set(before["objects"]) | added
    for name, original in before["objects"].items():
        obj = bpy.data.objects[name]
        assert after["objects"][name] == (original | {"hidden": True} if name in archived else original), name
        if name not in archived:
            assert (obj.hide_viewport, obj.hide_get()) == visible[name], name
    for name in added:
        obj = bpy.data.objects[name]
        assert not obj.hide_render and obj.name in bpy.data.collections[sardinia.COLLECTION].objects
        assert object_fingerprint(obj) == audit["addedFingerprints"][name] == report["addedFingerprints"][name]
    assert after["materials"] == before["materials"] | audit["newMaterialGraphs"]
    assert before["rooms"] == after["rooms"] and before["campusRooms"] == after["campusRooms"]
    assert set(bpy.data.images.keys()) == image_names
    fit = sardinia.verify_fit()
    assert fit == audit["fit"] and sha(sardinia.BASE) == sardinia.BASE_SHA and sha(DESTINATION) == digest
    write(OUTPUT / "independent-verification.json", {
        "status": "passed-bounded-integration", "completeCampusSavedAndReopened": True,
        "freshBlenderProcess": True, "baselineSha256": sardinia.BASE_SHA, "sourceModelSha256": digest,
        "originalObjectsProtected": len(before["objects"]), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(rooms), "roomMembershipsAdded": 0, "addedObjects": len(added),
        "archivedObjects": len(archived), "addedMaterials": len(audit["newMaterialGraphs"]), "addedImages": 0,
        "componentFit": fit,
    })


if __name__ == "__main__":
    build()

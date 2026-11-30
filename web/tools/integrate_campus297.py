"""Integrate and reopen the documented v297 entrances and Sheffield Street clay paving."""

import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
import refine_old_front297 as old
import refine_mar_frontage297 as mar
import refine_sheffield_setts297 as sheffield

VERSION = 297
NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v296.blend"
BASE_SHA = "a9857d5dbda33abe8a1b6c5b7dc80333c4bd2d599807b79700f733db06abf1ec"
OUT = NATIVE / f"stage{VERSION}"
DESTINATION = NATIVE / f"LSE_campus_detailed_v{VERSION}.blend"
METADATA = ROOT / "web/tools/building-metadata.json"
COMPONENTS = (
    ("OLD", "old-ssc-front297", "OLD_EXTERIOR", old.verify_fit),
    ("MAR", "mar-north-entry297", "MAR_EXTERIOR", mar.verify_fit),
    ("SITE", "sheffield-setts297", "00_SITE", sheffield.verify_fit),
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
              baseline_proof=NATIVE / "stage296", version=VERSION,
              scope="Clare Market entrance lettering and metalwork, Marshall north entrance glazing and Sheffield Street clay setts.")
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage296/building-refinement.json")
    for name in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[name] = previous[name]
    write(path, record)
    write(OUT / "accepted-components.json", {"version": VERSION, "baselineSha256": BASE_SHA,
        "sourceModelSha256": record["sourceModelSha256"], "authoringScriptSha256": sha(Path(__file__)),
        "components": accepted})


def verify():
    from public_interior_objects import public_interior_objects

    _, audits, accepted = accepted_components()
    manifest = read(OUT / "accepted-components.json")
    record = read(OUT / "building-refinement.json")
    digest = sha(DESTINATION)
    assert manifest["components"] == accepted and manifest["authoringScriptSha256"] == sha(Path(__file__))
    assert digest == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    added = {name for audit in audits.values() for name in audit["addedObjects"]}
    archived = {name for audit in audits.values() for name in audit["archivedObjects"]}
    assert added == set(record["addedObjects"]) and archived == set(record["archivedObjects"])
    preservation = load_module("campus297_preservation", "web/tests/verify_campus241.py")
    preservation.BASE_SHA = BASE_SHA
    metadata = read(METADATA)
    prior_rooms = [item["collection"] for item in metadata["spaces"]]
    mar_record = next(item for item in metadata["buildings"] if item["code"] == "MAR")
    assert len(prior_rooms) == len(set(prior_rooms)) == 36

    def capture():
        state = preservation.capture_source(prior_rooms)
        state["visibility"] = {obj.name: (obj.hide_render, obj.hide_viewport, obj.hide_get())
                               for obj in bpy.data.objects}
        state["marPublicObjects"] = {obj.name for obj in public_interior_objects(mar_record)}
        return state

    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = capture()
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
    assert after["rooms"] == before["rooms"] and len(after["rooms"]) == 36
    assert after["campusRooms"] == before["campusRooms"]
    mar_audit = audits["mar-north-entry297"]
    public_added = set(mar_audit["sharedPublicInteriorObjects"])
    public_archived = set(mar_audit["archivedPublicInteriorObjects"])
    assert after["marPublicObjects"] - before["marPublicObjects"] == public_added
    assert before["marPublicObjects"] - after["marPublicObjects"] == public_archived
    assert set(bpy.data.images.keys()) == images
    for _, folder, _, check in COMPONENTS:
        assert check() == audits[folder]["fit"], folder
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(OUT / "independent-verification.json", {"status": "passed-bounded-integration",
        "freshBlenderProcess": True, "completeCampusSavedAndReopened": True,
        "baselineSha256": BASE_SHA, "sourceModelSha256": digest,
        "originalObjectsProtected": len(before["objects"]), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "roomMembershipsAdded": 0,
        "addedObjects": len(added), "archivedObjects": len(archived),
        "addedMaterials": len(materials), "addedImages": 0,
        "marPublicObjectsAdded": sorted(public_added), "marPublicObjectsArchived": sorted(public_archived),
        "componentFits": {name: entry["fit"] for name, entry in accepted.items()}})


if __name__ == "__main__":
    build()

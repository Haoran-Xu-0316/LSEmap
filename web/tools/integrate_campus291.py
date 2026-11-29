"""Integrate the reviewed entrance, lift and glazing components into edition 291."""

import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_ckk_entrance291 import BASE, BASE_SHA, NATIVE, verify_fit

VERSION = 291
OUT = NATIVE / f"stage{VERSION}"
DESTINATION = NATIVE / f"LSE_campus_detailed_v{VERSION}.blend"
COMPONENTS = (
    ("CKK", "ckk-entrance291", "CKK_EXTERIOR"),
    ("CKK", "ckk-main-lifts291", "CKK_PUBLIC_INTERIOR_study"),
    ("MAR", "mar-portsmouth291", "MAR_EXTERIOR"),
    ("LRB", "lrb-watkins291", "LRB_EXTERIOR"),
)
SCOPE = (
    "Photo-registered CKK east entrance glazing, plaques and glazed public lift bank, "
    "MAR Portsmouth Street operable vents and hall seating, and LRB Watkins entrance canopy and piers."
)


def reviewed_components():
    assert sha(BASE) == BASE_SHA
    paths = []
    audits = {}
    accepted = {}
    for code, name, collection in COMPONENTS:
        directory = NATIVE / name
        audit_path = directory / "audit.json"
        proof_path = directory / "fresh-process-verification.json"
        review_path = directory / "acceptance.json"
        audit, proof, review = map(read, (audit_path, proof_path, review_path))
        assert (
            audit["building"] == code and audit["destinationCollection"] == collection
        )
        assert audit["baselineSha256"] == BASE_SHA and not audit["changedObjects"]
        assert proof.get("baselineSha256", proof.get("sourceModelSha256")) == BASE_SHA
        assert proof["status"].startswith("passed") and proof["freshBlenderProcess"]
        assert proof["fit"]
        if "fit" in audit:
            assert proof["fit"] == audit["fit"]
        assert review["status"] == "passed-local-visual-review"
        assert review["freshProofSha256"] == sha(proof_path)
        assert proof["views"] == review["views"] and len(proof["views"]) >= 2
        assert (
            audit["componentSha256"]
            == proof["componentSha256"]
            == review["componentSha256"]
            == sha(ROOT / audit["componentPath"])
        )
        for path, digest in {**audit.get("sourceHashes", {}), **proof["views"]}.items():
            assert sha(ROOT / path) == digest, path
        paths.append((code, str(audit_path.relative_to(ROOT)), collection))
        audits[name] = audit
        accepted[name] = {
            "componentSha256": audit["componentSha256"],
            "auditSha256": sha(audit_path),
            "proofSha256": sha(proof_path),
            "reviewSha256": sha(review_path),
            "fit": proof["fit"],
        }
    return paths, audits, accepted


def build():
    paths, _, accepted = reviewed_components()
    integrate(
        base=BASE,
        destination=DESTINATION,
        proof=OUT,
        reports=paths,
        baseline_proof=NATIVE / "stage290",
        version=VERSION,
        scope=SCOPE,
    )
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage290/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)
    write(
        OUT / "accepted-components.json",
        {
            "version": VERSION,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": record["sourceModelSha256"],
            "authoringScriptSha256": sha(Path(__file__)),
            "components": accepted,
        },
    )


def verify():
    _, audits, accepted = reviewed_components()
    record = read(OUT / "building-refinement.json")
    manifest = read(OUT / "accepted-components.json")
    digest = sha(DESTINATION)
    assert manifest["components"] == accepted
    assert manifest["authoringScriptSha256"] == sha(Path(__file__))
    assert digest == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    archived = set(record["archivedObjects"])
    added = set(record["addedObjects"])
    assert archived == {
        name for audit in audits.values() for name in audit["archivedObjects"]
    }
    assert added == {
        name for audit in audits.values() for name in audit["addedObjects"]
    }
    preservation = load_module("campus291_full_state", "web/tests/verify_campus275.py")
    config = SimpleNamespace(BASE_SHA=BASE_SHA, load_module=load_module)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = preservation.capture_source(config)
    images = set(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    after = preservation.capture_source(config)
    assert set(after["objects"]) == set(before["objects"]) | added
    for name, original in before["objects"].items():
        if name in archived:
            original = {**original, "hidden": True}
            assert after["visibility"][name][0], name
        else:
            assert after["visibility"][name] == before["visibility"][name], name
        assert after["objects"][name] == original, name
    for name in added:
        assert not after["visibility"][name][0], name
        assert (
            object_fingerprint(bpy.data.objects[name])
            == record["addedFingerprints"][name]
        )
    for audit in audits.values():
        expected = audit.get(
            "addedFingerprints", audit.get("addedObjectFingerprints", {})
        )
        for name, fingerprint in expected.items():
            assert record["addedFingerprints"][name] == fingerprint, name
    materials = {
        name: graph
        for audit in audits.values()
        for name, graph in audit.get("newMaterialGraphs", {}).items()
    }
    assert after["materials"] == before["materials"] | materials
    assert not set(materials) & set(before["materials"])
    assert after["rooms"] == before["rooms"] and len(after["rooms"]) == 35
    assert after["campusRooms"] == before["campusRooms"]
    assert set(bpy.data.images.keys()) == images
    entrance = audits["ckk-entrance291"]
    assert verify_fit(entrance["plaques"]) == entrance["fit"]
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(
        OUT / "independent-verification.json",
        {
            "status": "passed-bounded-integration",
            "freshBlenderProcess": True,
            "completeCampusSavedAndReopened": True,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": digest,
            "originalObjectsProtected": len(before["objects"]),
            "originalMaterialGraphsProtected": len(before["materials"]),
            "roomMembershipsProtected": len(before["rooms"]),
            "addedObjects": len(added),
            "archivedObjects": len(archived),
            "addedMaterials": len(materials),
            "addedImages": 0,
            "componentFits": {name: entry["fit"] for name, entry in accepted.items()},
        },
    )


if __name__ == "__main__":
    build()

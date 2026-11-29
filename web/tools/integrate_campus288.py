"""Integrate the reviewed courtyard facade and street components into edition288."""

import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, update_scene, verify_saved_model

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v286.blend"
BASE_SHA = "6b5f14c2fa19db53e1a911e5919fcb4b3dfb7312b81859b84f11d4e39739a412"
DESTINATION = NATIVE / "LSE_campus_detailed_v288.blend"
OUT = NATIVE / "stage288"
COMPONENTS = (
    (
        "CBG",
        "cbg-courtyard-louvres287",
        "CBG_EXTERIOR",
        "visual-review.json",
        "viewed-bounded-candidate",
        "passed-bounded-candidate",
    ),
    (
        "SITE",
        "ocs-approach287",
        "00_SITE",
        "acceptance.json",
        "passed-local-visual-review",
        "passed-bounded-saved-approach-contact",
    ),
    (
        "SITE",
        "sardinia-crossing288",
        "00_SITE",
        "acceptance.json",
        "passed-local-visual-review",
        "passed-bounded-saved-crossing-paint",
    ),
)


def reviewed_components():
    assert sha(BASE) == BASE_SHA
    reports = []
    accepted = {}
    for (
        code,
        folder,
        collection,
        review_name,
        review_status,
        proof_status,
    ) in COMPONENTS:
        source = NATIVE / folder
        report_path = source / "audit.json"
        proof_path = source / "fresh-process-verification.json"
        review_path = source / review_name
        report, fresh, review = map(read, (report_path, proof_path, review_path))
        assert (
            report["building"] == code and report["destinationCollection"] == collection
        )
        assert report["baselineSha256"] == fresh["baselineSha256"] == BASE_SHA
        assert report["changedObjects"] == [] and report["newMaterials"] == 0
        assert fresh["status"] == proof_status and fresh["freshBlenderProcess"]
        assert review["status"] == review_status
        assert review["freshProofSha256"] == sha(proof_path)
        component_sha = sha(source / "component.blend")
        assert (
            component_sha
            == report["componentSha256"]
            == fresh["componentSha256"]
            == review["componentSha256"]
        )
        assert ROOT / report["componentPath"] == source / "component.blend"
        assert len(review["views"]) == 2
        for path, digest in {
            **report["sourceHashes"],
            **review.get("scripts", {}),
            **review["views"],
        }.items():
            assert sha(ROOT / path) == digest, path
        reports.append((code, str(report_path.relative_to(ROOT)), collection))
        accepted[folder] = {
            "componentSha256": component_sha,
            "auditSha256": sha(report_path),
            "freshProofSha256": sha(proof_path),
            "reviewSha256": sha(review_path),
        }
    return reports, accepted


def build():
    reports, accepted = reviewed_components()
    integrate(
        base=BASE,
        destination=DESTINATION,
        proof=OUT,
        reports=reports,
        baseline_proof=NATIVE / "stage286",
        version=288,
        scope="Continue the two-storey CBG courtyard shading, seat the Old Curiosity Shop thresholds and restore the five Sardinia Street zebra stripes.",
    )
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage286/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)
    write(
        OUT / "accepted-components.json",
        {
            "version": 288,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": record["sourceModelSha256"],
            "components": accepted,
            "authoringScriptSha256": sha(Path(__file__)),
        },
    )


def verify():
    _, accepted = reviewed_components()
    record = read(OUT / "building-refinement.json")
    manifest = read(OUT / "accepted-components.json")
    digest = sha(DESTINATION)
    assert manifest["components"] == accepted
    assert manifest["authoringScriptSha256"] == sha(Path(__file__))
    assert digest == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    archived, added = set(record["archivedObjects"]), set(record["addedObjects"])
    assert len(archived) == 3 and len(added) == 5
    verify_saved_model(DESTINATION, OUT)
    preservation = load_module("campus288_full_state", "web/tests/verify_campus275.py")
    config = SimpleNamespace(BASE_SHA=BASE_SHA, load_module=load_module)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = preservation.capture_source(config)
    images = sorted(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    after = preservation.capture_source(config)
    assert set(after["objects"]) == set(before["objects"]) | added
    for name, original in before["objects"].items():
        if name in archived:
            original = {**original, "hidden": True}
            assert after["visibility"][name][0]
        else:
            assert after["visibility"][name] == before["visibility"][name], name
        assert after["objects"][name] == original, name
    for name in added:
        assert not after["visibility"][name][0], name
    assert len(after["rooms"]) == 35
    for key in ("materials", "rooms", "campusRooms"):
        assert after[key] == before[key], key
    assert sorted(bpy.data.images.keys()) == images
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(
        OUT / "independent-verification.json",
        {
            "status": "passed-bounded-integration",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": digest,
            "originalObjectsProtected": len(before["objects"]),
            "originalMaterialGraphsProtected": len(before["materials"]),
            "detachedRoomsProtected": len(before["rooms"]),
            "addedObjects": len(added),
            "archivedObjects": len(archived),
        },
    )


if __name__ == "__main__":
    build()

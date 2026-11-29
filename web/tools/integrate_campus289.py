"""Merge the photo-registered Houghton Street fanlight with edition288."""

import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_old_fanlight289 import BASE, BASE_SHA, COLLECTION, COMPONENT_NAME, NATIVE
from refine_old_fanlight289 import OUT as PART
from refine_old_fanlight289 import check_fit, __file__ as COMPONENT_SCRIPT

DESTINATION = NATIVE / "LSE_campus_detailed_v289.blend"
OUT = NATIVE / "stage289"


def reviewed_fanlight():
    assert sha(BASE) == BASE_SHA
    audit_path = PART / "audit.json"
    proof_path = PART / "fresh-process-verification.json"
    review_path = PART / "acceptance.json"
    audit, proof, review = map(read, (audit_path, proof_path, review_path))
    assert audit["building"] == "OLD" and audit["destinationCollection"] == COLLECTION
    assert audit["addedObjects"] == [COMPONENT_NAME]
    assert not (
        audit["archivedObjects"]
        or audit["changedObjects"]
        or audit["newMaterials"]
        or audit["newImages"]
    )
    assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
    assert audit["authoringScriptSha256"] == sha(Path(COMPONENT_SCRIPT))
    assert (
        proof["status"] == "passed-bounded-saved-fanlight"
        and proof["freshBlenderProcess"]
    )
    assert (
        review["status"] == "passed-local-visual-review" and len(review["views"]) == 2
    )
    assert review["freshProofSha256"] == sha(proof_path)
    assert (
        proof["seatedPerimeterRayCount"] == 67 and proof["artworkSamplesClear"] > 2900
    )
    assert (
        audit["componentSha256"]
        == proof["componentSha256"]
        == review["componentSha256"]
        == sha(PART / "component.blend")
    )
    for path, digest in {**audit["sourceHashes"], **review["views"]}.items():
        assert sha(ROOT / path) == digest, path
    return audit, sha(review_path)


def build():
    audit, review_sha = reviewed_fanlight()
    integrate(
        base=BASE,
        destination=DESTINATION,
        proof=OUT,
        reports=[("OLD", str((PART / "audit.json").relative_to(ROOT)), COLLECTION)],
        baseline_proof=NATIVE / "stage288",
        version=289,
        scope=audit["scope"],
    )
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage288/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)
    write(
        OUT / "accepted-components.json",
        {
            "version": 289,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": record["sourceModelSha256"],
            "componentSha256": audit["componentSha256"],
            "reviewSha256": review_sha,
            "authoringScriptSha256": sha(Path(__file__)),
        },
    )


def verify():
    audit, review_sha = reviewed_fanlight()
    accepted = read(OUT / "accepted-components.json")
    record = read(OUT / "building-refinement.json")
    digest = sha(DESTINATION)
    assert accepted["authoringScriptSha256"] == sha(Path(__file__))
    assert (
        accepted["reviewSha256"] == review_sha
        and accepted["componentSha256"] == audit["componentSha256"]
    )
    assert digest == accepted["sourceModelSha256"] == record["sourceModelSha256"]
    preservation = load_module("campus289_full_state", "web/tests/verify_campus275.py")
    config = SimpleNamespace(BASE_SHA=BASE_SHA, load_module=load_module)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    original = preservation.capture_source(config)
    images = sorted(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    result = preservation.capture_source(config)
    assert set(result["objects"]) == set(original["objects"]) | {COMPONENT_NAME}
    del result["objects"][COMPONENT_NAME]
    del result["visibility"][COMPONENT_NAME]
    assert result == original and len(result["rooms"]) == 35
    assert sorted(bpy.data.images.keys()) == images
    bead = bpy.data.objects[COMPONENT_NAME]
    assert not bead.hide_render and [c.name for c in bead.users_collection] == [
        COLLECTION
    ]
    assert object_fingerprint(bead) == record["addedFingerprints"][COMPONENT_NAME]
    proof = check_fit(bead)
    assert (
        proof == audit["fit"] and sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    )
    write(
        OUT / "independent-verification.json",
        {
            "status": "passed-bounded-integration",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": digest,
            "originalObjectsProtected": len(original["objects"]),
            "originalMaterialGraphsProtected": len(original["materials"]),
            "detachedRoomsProtected": len(original["rooms"]),
            "addedObjects": 1,
            "archivedObjects": 0,
            "fanlightFit": proof,
        },
    )


if __name__ == "__main__":
    build()

"""Combine the reviewed OLD outer arch with the accepted edition284 campus."""

import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene

BASE = ROOT / "result/blender/LSE_campus_detailed_v284.blend"
BASE_SHA = "7645e79fb70b42062e5b0b96cb5afa59ca2e1f2461f704d79856c6f793064ed8"
DESTINATION = ROOT / "result/blender/LSE_campus_detailed_v286.blend"
OUT = ROOT / "result/blender/stage286"
PART = ROOT / "result/blender/old-houghton286"
REVIEW = PART / "acceptance.json"
REVIEW_SHA = "f1d28b1bcfde5e49eed0309fc6e7e1b5529bdb65f9704ec84cdc4132cecb5005"


def checked_component():
    assert sha(BASE) == BASE_SHA and sha(REVIEW) == REVIEW_SHA
    audit = read(PART / "audit.json")
    review = read(REVIEW)
    fresh_path = PART / "fresh-process-verification.json"
    fresh = read(fresh_path)
    assert (
        audit["baselineSha256"]
        == fresh["baselineSha256"]
        == review["baselineSha256"]
        == BASE_SHA
    )
    assert review["status"] == "passed-local-visual-review"
    assert fresh["status"] == "passed-bounded-saved-stone-section"
    assert fresh["freshBlenderProcess"] and fresh["closedManifold"]
    assert len(fresh["sectionDepths"]) == fresh["sectionChecks"] == 20
    assert (
        fresh["jointOpenChecks"] == 6
        and len(fresh["crestCentreRayOcclusionsPreserved"]) == 2
    )
    assert sha(fresh_path) == review["freshProofSha256"]
    assert sha(PART / "render-manifest.json") == review["nativeRenderManifestSha256"]
    assert (
        sha(ROOT / audit["componentPath"])
        == audit["componentSha256"]
        == fresh["componentSha256"]
        == review["componentSha256"]
    )
    assert not (
        audit["archivedObjects"]
        or audit["changedObjects"]
        or audit["newMaterials"]
        or audit["newImages"]
    )
    paths = {**audit["sourceHashes"], **review["scripts"], **review["views"]}
    for path, expected in paths.items():
        assert sha(ROOT / path) == expected, path
    return audit


def build():
    audit = checked_component()
    integrate(
        base=BASE,
        destination=DESTINATION,
        proof=OUT,
        baseline_proof=ROOT / "result/blender/stage284",
        reports=[
            (
                "OLD",
                str((PART / "audit.json").relative_to(ROOT)),
                audit["destinationCollection"],
            )
        ],
        version=286,
        scope=audit["scope"],
    )
    record_path = OUT / "building-refinement.json"
    record = read(record_path)
    previous = read(ROOT / "result/blender/stage284/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(record_path, record)
    write(
        OUT / "accepted-components.json",
        {
            "version": 286,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": record["sourceModelSha256"],
            "components": {"OLD": audit["componentSha256"]},
            "reviewSha256": REVIEW_SHA,
            "authoringScriptSha256": sha(Path(__file__)),
        },
    )


def verify_saved_campus():
    audit = checked_component()
    record = read(OUT / "building-refinement.json")
    manifest = read(OUT / "accepted-components.json")
    native = sha(DESTINATION)
    assert native == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    assert manifest["authoringScriptSha256"] == sha(Path(__file__))
    assert manifest["components"] == {"OLD": audit["componentSha256"]}
    assert (
        record["addedObjects"] == audit["addedObjects"]
        and not record["archivedObjects"]
    )
    preservation = load_module(
        "campus286_preservation", "web/tests/verify_campus275.py"
    )
    native_config = SimpleNamespace(BASE_SHA=BASE_SHA, load_module=load_module)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = preservation.capture_source(native_config)
    images = sorted(image.name for image in bpy.data.images)
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    after = preservation.capture_source(native_config)
    added = set(audit["addedObjects"])
    assert set(after["objects"]) == set(before["objects"]) | added
    for name, original in before["objects"].items():
        assert (
            after["objects"][name] == original
            and after["visibility"][name] == before["visibility"][name]
        ), name
    assert after["materials"] == before["materials"]
    assert after["rooms"] == before["rooms"] and len(after["rooms"]) == 35
    assert after["campusRooms"] == before["campusRooms"]
    assert sorted(image.name for image in bpy.data.images) == images
    for name in added:
        obj = bpy.data.objects[name]
        assert (
            not obj.hide_render
            and object_fingerprint(obj) == audit["addedFingerprints"][name]
        )
        assert [m.name for m in obj.data.materials] == audit[
            "replacementMaterialBindings"
        ][name]
        assert [c.name for c in obj.users_collection] == [
            audit["destinationCollection"]
        ]
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == native
    write(
        OUT / "independent-verification.json",
        {
            "status": "passed-bounded-integration",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": native,
            "originalObjectsProtected": len(before["objects"]),
            "originalMaterialGraphsProtected": len(before["materials"]),
            "roomMembershipsProtected": len(after["rooms"]),
            "completeCampusSavedAndReopened": True,
            "components": manifest["components"],
        },
    )
    print("CAMPUS286_INDEPENDENTLY_VERIFIED", native, flush=True)


if __name__ == "__main__":
    build()

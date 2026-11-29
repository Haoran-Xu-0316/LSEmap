"""Integrate both photo-reviewed Old Building entrance layers into the campus."""

import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_campus289 import PART as BEAD
from integrate_campus289 import reviewed_fanlight
from integrate_exterior_round194 import integrate, update_scene
from refine_old_fanlight289 import (
    BASE,
    BASE_SHA,
    COLLECTION,
    COMPONENT_NAME,
    NATIVE,
    check_fit,
)
from refine_old_fanlight_backing import MATERIAL, NAME, check_screen
from refine_old_fanlight_backing import OUT as SCREEN

VERSION = 290
DESTINATION = NATIVE / f"LSE_campus_detailed_v{VERSION}.blend"
OUT = NATIVE / f"stage{VERSION}"


def reviewed_components():
    bead, bead_review_sha = reviewed_fanlight()
    screen_path = SCREEN / "audit.json"
    proof_path = SCREEN / "fresh-process-verification.json"
    review_path = SCREEN / "acceptance.json"
    screen, proof, review = map(read, (screen_path, proof_path, review_path))
    assert screen["building"] == "OLD" and screen["destinationCollection"] == COLLECTION
    assert screen["baselineSha256"] == proof["sourceModelSha256"] == BASE_SHA
    assert screen["addedObjects"] == [NAME] and set(screen["newMaterialGraphs"]) == {
        MATERIAL
    }
    assert not (screen["archivedObjects"] or screen["changedObjects"])
    assert proof["status"] == "passed-saved-screen" and proof["fit"] == screen["fit"]
    assert review["status"] == "passed-local-visual-review"
    assert review["freshProofSha256"] == sha(proof_path)
    assert proof["views"] == review["views"] and len(proof["views"]) == 2
    assert screen["sourceHashes"] == bead["sourceHashes"]
    assert (
        screen["componentSha256"]
        == proof["componentSha256"]
        == review["componentSha256"]
        == sha(ROOT / screen["componentPath"])
    )
    for path, digest in proof["views"].items():
        assert sha(ROOT / path) == digest, path
    accepted = {
        "bead": {
            "componentSha256": bead["componentSha256"],
            "reviewSha256": bead_review_sha,
        },
        "screen": {
            "componentSha256": screen["componentSha256"],
            "reviewSha256": sha(review_path),
        },
    }
    return bead, screen, accepted


def build():
    _, _, accepted = reviewed_components()
    integrate(
        base=BASE,
        destination=DESTINATION,
        proof=OUT,
        reports=[
            ("OLD", str((folder / "audit.json").relative_to(ROOT)), COLLECTION)
            for folder in (BEAD, SCREEN)
        ],
        baseline_proof=NATIVE / "stage288",
        version=VERSION,
        scope="Photo-registered Houghton fanlight retaining bead, dark seal, satin sill and matte rear screen behind the Final Sale figures.",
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
            "version": VERSION,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": record["sourceModelSha256"],
            "authoringScriptSha256": sha(Path(__file__)),
            "components": accepted,
        },
    )


def verify():
    bead, screen, accepted = reviewed_components()
    identity = read(OUT / "accepted-components.json")
    record = read(OUT / "building-refinement.json")
    digest = sha(DESTINATION)
    assert identity["authoringScriptSha256"] == sha(Path(__file__))
    assert identity["components"] == accepted
    assert digest == identity["sourceModelSha256"] == record["sourceModelSha256"]
    preservation = load_module("campus290_full_state", "web/tests/verify_campus275.py")
    config = SimpleNamespace(BASE_SHA=BASE_SHA, load_module=load_module)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    original = preservation.capture_source(config)
    image_names = set(bpy.data.images.keys())
    bpy.ops.wm.open_mainfile(filepath=str(DESTINATION))
    update_scene()
    result = preservation.capture_source(config)
    for name in (COMPONENT_NAME, NAME):
        obj = bpy.data.objects[name]
        assert not obj.hide_render and [c.name for c in obj.users_collection] == [
            COLLECTION
        ]
        del result["objects"][name]
        del result["visibility"][name]
    assert result["materials"].pop(MATERIAL) == screen["newMaterialGraphs"][MATERIAL]
    assert result == original and len(result["rooms"]) == 35
    assert set(bpy.data.images.keys()) == image_names
    bead_fit = check_fit(bpy.data.objects[COMPONENT_NAME])
    screen_fit = check_screen(bpy.data.objects[NAME])
    assert bead_fit == bead["fit"] and screen_fit == screen["fit"]
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(
        OUT / "independent-verification.json",
        {
            "status": "passed-bounded-integration",
            "freshBlenderProcess": True,
            "completeCampusSavedAndReopened": True,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": digest,
            "originalObjectsProtected": len(original["objects"]),
            "originalMaterialGraphsProtected": len(original["materials"]),
            "roomMembershipsProtected": len(original["rooms"]),
            "addedObjects": 2,
            "addedMaterials": 1,
            "addedImages": 0,
            "archivedObjects": 0,
            "fanlightFit": bead_fit,
            "screenFit": screen_fit,
        },
    )


if __name__ == "__main__":
    build()

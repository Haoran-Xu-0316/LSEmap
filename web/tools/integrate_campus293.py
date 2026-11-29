"""Integrate and independently verify the surveyed v293 campus work."""

import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
import refine_lincoln_northwest293 as lincoln
import refine_old_foyer_mat293 as foyer
import refine_old_houghton_stone293 as houghton
import refine_sal_entrance293 as sal

VERSION = 293
NATIVE = houghton.NATIVE
BASE, BASE_SHA = houghton.BASE, houghton.BASE_SHA
OUT = NATIVE / f"stage{VERSION}"
DESTINATION = NATIVE / f"LSE_campus_detailed_v{VERSION}.blend"
COMPONENTS = (
    ("OLD", "old-houghton-stone293", houghton.OWNER),
    ("OLD", "old-foyer-mat293", foyer.OWNER),
    ("SAL", "sal-exterior293", "SAL_EXTERIOR"),
    ("SITE", "lincoln-perimeter293", "03_PUBLIC_REALM"),
)


def accepted_components():
    assert sha(BASE) == BASE_SHA
    paths, audits, accepted = [], {}, {}
    for code, folder, collection in COMPONENTS:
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
              baseline_proof=NATIVE / "stage292", version=VERSION,
              scope="Houghton Street entrance stone and foyer grilles, SAL glass pavilion entrance, and the Lincoln's Inn Fields northwest entrance fixtures.")
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage292/building-refinement.json")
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
    preservation = load_module("campus293_preservation", "web/tests/verify_campus275.py")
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
    for audit in audits.values():
        fingerprints = audit.get("addedFingerprints", {})
        for name in audit["addedObjects"]:
            assert not after["visibility"][name][0], name
            actual = object_fingerprint(bpy.data.objects[name])
            assert actual == record["addedFingerprints"][name] == fingerprints.get(name, actual)
    materials = {name: graph for audit in audits.values() for name, graph in audit.get("newMaterialGraphs", {}).items()}
    assert after["materials"] == before["materials"] | materials
    assert not set(materials) & set(before["materials"])
    for key in ("rooms", "campusRooms"):
        expected = {**before[key], foyer.OWNER: sorted([*before[key][foyer.OWNER], foyer.NAME])}
        assert after[key] == expected and len(after[key]) == 35
    assert set(bpy.data.images.keys()) == images
    assert houghton.verify_fit() == audits["old-houghton-stone293"]["fit"]
    assert foyer.verify_fit() == audits["old-foyer-mat293"]["fit"]
    assert sal.verify_fit() == audits["sal-exterior293"]["fit"]
    assert lincoln.verify_fit() == audits["lincoln-perimeter293"]["fit"]
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(OUT / "independent-verification.json", {"status": "passed-bounded-integration",
        "freshBlenderProcess": True, "completeCampusSavedAndReopened": True,
        "baselineSha256": BASE_SHA, "sourceModelSha256": digest,
        "originalObjectsProtected": len(before["objects"]), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "updatedRooms": ["old-foyer"],
        "addedObjects": len(added), "archivedObjects": len(archived),
        "addedMaterials": len(materials), "addedImages": 0,
        "componentFits": {name: entry["fit"] for name, entry in accepted.items()}})


if __name__ == "__main__":
    build()

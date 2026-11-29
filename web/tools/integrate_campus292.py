"""Assemble the verified Clare Market, Sheffield Street and SAW exterior work."""

from pathlib import Path
import sys
from types import SimpleNamespace

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import load_module, read, sha, write
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_old_clare_entrance292 import BASE, BASE_SHA, NATIVE, verify_fit
from refine_portsmouth_exterior207 import material_fingerprint
import refine_saw_entrance292 as saw
import refine_sheffield_lamp292 as sheffield

VERSION = 292
OUT = NATIVE / f"stage{VERSION}"
DESTINATION = NATIVE / f"LSE_campus_detailed_v{VERSION}.blend"
COMPONENTS = (
    ("OLD", "old-clare-entrance292", "OLD_EXTERIOR"),
    ("SAW", "saw-exterior292", "SAW_EXTERIOR"),
    ("SITE", "sheffield292", "03_PUBLIC_REALM"),
)


def reviewed_components():
    assert sha(BASE) == BASE_SHA
    reports, accepted, audits = [], {}, {}
    for code, name, collection in COMPONENTS:
        directory = NATIVE / name
        paths = [directory / file for file in ("audit.json", "fresh-process-verification.json", "acceptance.json")]
        audit, proof, visual = map(read, paths)
        assert audit["building"] == code and audit["destinationCollection"] == collection
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert not audit["changedObjects"] and proof["freshBlenderProcess"]
        assert proof["status"].startswith("passed") and visual["status"] == "passed-local-visual-review"
        assert proof["fit"] == audit["fit"] and proof["fit"]
        assert proof["views"] == visual["views"] and len(proof["views"]) >= 2
        assert visual["freshProofSha256"] == sha(paths[1])
        component = ROOT / audit["componentPath"]
        assert audit["componentSha256"] == proof["componentSha256"] == visual["componentSha256"] == sha(component)
        for path, digest in {**audit.get("sourceHashes", {}), **proof["views"]}.items():
            assert sha(ROOT / path) == digest, path
        accepted[name] = {"componentSha256": sha(component), "fit": proof["fit"],
                          "evidence": {p.name: sha(p) for p in paths}}
        audits[name] = audit
        reports.append((code, str(paths[0].relative_to(ROOT)), collection))
    return reports, accepted, audits


def build():
    reports, accepted, _ = reviewed_components()
    integrate(base=BASE, destination=DESTINATION, proof=OUT, reports=reports,
              baseline_proof=NATIVE / "stage291", version=VERSION,
              scope="Surveyed OLD Clare Market doors, photographed SAW glazing at the entrance, and Sheffield Street street furniture.")
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(NATIVE / "stage291/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)
    write(OUT / "accepted-components.json", {"version": VERSION, "baselineSha256": BASE_SHA,
        "sourceModelSha256": record["sourceModelSha256"], "components": accepted,
        "authoringScriptSha256": sha(Path(__file__))})


def verify():
    _, accepted, audits = reviewed_components()
    record = read(OUT / "building-refinement.json")
    manifest = read(OUT / "accepted-components.json")
    digest = sha(DESTINATION)
    assert manifest["components"] == accepted and manifest["authoringScriptSha256"] == sha(Path(__file__))
    assert digest == record["sourceModelSha256"] == manifest["sourceModelSha256"]
    added = {name for audit in audits.values() for name in audit["addedObjects"]}
    archived = {name for audit in audits.values() for name in audit["archivedObjects"]}
    assert added == set(record["addedObjects"]) and archived == set(record["archivedObjects"])
    preservation = load_module("campus292_preservation", "web/tests/verify_campus275.py")
    config = SimpleNamespace(BASE_SHA=BASE_SHA, load_module=load_module)
    saw_audit = audits["saw-exterior292"]
    saw_finishes = ("SAW292_jatoba_screen_brown", "SAW292_Sheffield_entrance_glazing_clear")
    with bpy.data.libraries.load(str(ROOT / saw_audit["componentPath"]), link=False) as (available, selected):
        assert set(saw_finishes) <= set(available.materials)
        selected.materials = list(saw_finishes)
    saw_graphs = {mat.name: material_fingerprint(mat) for mat in selected.materials}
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
            fingerprint = record["addedFingerprints"][name]
            assert object_fingerprint(bpy.data.objects[name]) == fingerprint, name
            assert fingerprints.get(name, fingerprint) == fingerprint, name
    materials = saw_graphs | {name: graph for audit in audits.values() for name, graph in audit.get("newMaterialGraphs", {}).items()}
    assert after["materials"] == before["materials"] | materials
    assert not set(materials) & set(before["materials"])
    assert after["rooms"] == before["rooms"] and len(after["rooms"]) == 35
    assert after["campusRooms"] == before["campusRooms"]
    assert set(bpy.data.images.keys()) == images
    assert verify_fit() == audits["old-clare-entrance292"]["fit"]
    assert saw.verify_fit(bpy.data.objects[saw.TIMBER], saw_audit["sections"],
                          {role: bpy.data.objects[name] for role, name in saw.NAMES.items()}) == saw_audit["fit"]
    assert sheffield.verify_fit(bpy.data.objects[sheffield.NAME]) == audits["sheffield292"]["fit"]
    assert sha(BASE) == BASE_SHA and sha(DESTINATION) == digest
    write(OUT / "independent-verification.json", {"status": "passed-bounded-integration",
        "freshBlenderProcess": True, "completeCampusSavedAndReopened": True,
        "baselineSha256": BASE_SHA, "sourceModelSha256": digest,
        "originalObjectsProtected": len(before["objects"]), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "addedObjects": len(added), "archivedObjects": len(archived),
        "addedMaterials": len(materials), "addedImages": 0,
        "componentFits": {name: entry["fit"] for name, entry in accepted.items()}})


if __name__ == "__main__":
    verify() if "--verify" in sys.argv else build()

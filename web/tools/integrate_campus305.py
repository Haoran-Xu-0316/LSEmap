"""Assemble the photographed George IV ground bar and No. 50 threshold."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import build_george_iv_ground_bar305 as bar
import refine_fifty_lincoln_threshold305 as threshold
import refine_george_iv_glazing305 as glazing

BASE = ROOT / "result/blender/v304-verified/LSE_campus_detailed_v304.blend"
BASE_SHA = "c79eeabecb35e562fa61dff2c531a9b2497efb8bf06fbd224fd96ec17b5a4551"
BASE_PROOF = BASE.parent / "stage304"
NATIVE = BASE.parent.parent / "v305-verified"
OUTPUT = NATIVE / "stage305"
DESTINATION = NATIVE / "LSE_campus_detailed_v305.blend"
COMPONENTS = (("GIV", bar, None), ("50L", threshold, None), ("GIV-glazing", glazing, None))


def accepted_components():
    assert sha(BASE) == BASE_SHA
    audits, reports = {}, []
    for code, module, _ in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        proof = read(module.OUT / "fresh-process-verification.json")
        assert audit["building"] == code.split("-")[0] and audit["version"] == 305
        assert audit["destinationCollection"] == module.COLLECTION and not audit["changedObjects"]
        assert proof["status"].startswith("passed-") and proof["freshBlenderProcess"]
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert audit["componentSha256"] == proof["componentSha256"] == sha(ROOT / audit["componentPath"])
        assert audit["fit"] == proof["fit"]
        assert proof["views"] or module == glazing
        for relative, checksum in (audit["sourceHashes"] | proof["views"]).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    assert audits["GIV"]["collectionSpec"]["kind"] == "independent-room"
    assert audits["GIV"]["space"]["code"] == "GIV" and not audits["GIV"]["archivedObjects"]
    assert audits["50L"]["archivedObjects"] == [threshold.OLD_NOSINGS]
    assert audits["GIV-glazing"]["archivedObjects"] == list(glazing.PANES)
    return reports, audits


def baseline_rooms():
    previous = read(BASE_PROOF / "building-refinement.json")
    proof = read(BASE_PROOF / "independent-verification.json")
    assert previous["sourceModelSha256"] == proof["sourceModelSha256"] == BASE_SHA
    retained = previous["retainedIndependentRooms"] + previous["independentRooms"]
    assert len(retained) == 5 and len({item["collection"] for item in retained}) == 5
    return previous, retained


def build():
    reports, audits = accepted_components()
    previous, retained = baseline_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=305, scope="George IV street glazing and ground bar, and No. 50 entrance threshold.")
    path = OUTPUT / "building-refinement.json"
    record = read(path)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene", "roomStudy"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = retained
    record["newRoomStudies"] = [audits["GIV"]["space"]]
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, retained = baseline_rooms()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits,
                             protected_independent_rooms=retained)
    proof = read(OUTPUT / "independent-verification.json")
    assert proof["roomMembershipsProtected"] == 38 and proof["roomMembershipsAdded"] == 1
    assert proof["newIndependentRooms"] == {bar.COLLECTION: len(audits["GIV"]["addedObjects"])}


if __name__ == "__main__":
    build()

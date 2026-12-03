"""Assemble the independently verified entrance, lecture room and passage."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))

import build_clm402_room316 as lecture_room
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_ckk_entrance_finish316 as entrance
import refine_clements_passage316 as passage

BASE = ROOT / "result/blender/v315-verified/LSE_campus_detailed_v315.blend"
BASE_SHA = "1f05b23d1d3dabaab072ef579eb3578ca787f3467ad73e3cb39fb82d3f173a68"
BASE_PROOF = BASE.parent / "stage315"
NATIVE = BASE.parent.with_name("v316-verified")
OUTPUT = NATIVE / "stage316"
DESTINATION = NATIVE / "LSE_campus_detailed_v316.blend"
COMPONENTS = (
    ("CKK", entrance, "passed-ckk-entrance-finish-reopen"),
    ("CLM", lecture_room, "passed-independent-native-room"),
    ("SITE", passage, "passed-grange-court-passage-reopen"),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        proof = read(module.OUT / "fresh-process-verification.json")
        assert module.BASE_SHA == audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert audit["version"] == 316 and audit["building"] == code
        assert audit["destinationCollection"] == module.COLLECTION and not audit["changedObjects"]
        assert proof["status"] == status and proof["freshBlenderProcess"]
        assert audit["componentSha256"] == proof["componentSha256"] == sha(ROOT / audit["componentPath"])
        assert audit["fit"] == proof["fit"] and len(proof["views"]) >= 2
        for relative, checksum in (audit["sourceHashes"] | proof["views"]).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    record = read(BASE_PROOF / "building-refinement.json")
    proof = read(BASE_PROOF / "independent-verification.json")
    assert record["sourceModelSha256"] == proof["sourceModelSha256"] == sha(BASE) == BASE_SHA
    rooms = record["retainedIndependentRooms"] + record["independentRooms"]
    assert len(rooms) == len({room["collection"] for room in rooms}) == 12
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=316, scope="Cheng Kin Ku entrance, the CLM.4.02 lecture room and Grange Court public realm.")
    path = OUTPUT / "building-refinement.json"
    record = read(path)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene", "roomStudy"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = retained
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, retained = previous_rooms()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits,
                             protected_independent_rooms=retained)
    proof = read(OUTPUT / "independent-verification.json")
    assert proof["roomMembershipsProtected"] == 45 and proof["roomMembershipsAdded"] == 1
    assert proof["newIndependentRooms"] == {lecture_room.COLLECTION: len(audits["CLM"]["addedObjects"])}
    assert not proof["addedImages"] and not proof["linkedPublicInteriors"]


if __name__ == "__main__":
    build()

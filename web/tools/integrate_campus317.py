"""Integrate the Sheffield Street glazing and the photographed Coopers dining room."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))

import build_coopers_dining317 as dining
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_shf_front_glazing317 as glazing

BASE = ROOT / "result/blender/v316-verified/LSE_campus_detailed_v316.blend"
BASE_SHA = "2c702213f299204bea2b1342744044f59a9a69fa3f1e6b68fbb38e73e478060f"
BASE_PROOF = BASE.parent / "stage316"
NATIVE = BASE.parent.with_name("v317-verified")
OUTPUT = NATIVE / "stage317"
DESTINATION = NATIVE / "LSE_campus_detailed_v317.blend"
COMPONENTS = (
    ("SHF", glazing, "passed-shf-front-glazing-reopen"),
    ("49L", dining, "passed-independent-native-room"),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        proof = read(module.OUT / "fresh-process-verification.json")
        assert module.BASE_SHA == audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert audit["version"] == 317 and audit["building"] == code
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
    assert len(rooms) == len({room["collection"] for room in rooms}) == 13
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=317, scope="9–10 Sheffield Street glazing and the 2026 Coopers dining room.")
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
    assert proof["roomMembershipsProtected"] == 46 and proof["roomMembershipsAdded"] == 1
    assert proof["newIndependentRooms"] == {dining.COLLECTION: len(audits["49L"]["addedObjects"])}
    assert not proof["addedImages"] and not proof["linkedPublicInteriors"]


if __name__ == "__main__":
    build()

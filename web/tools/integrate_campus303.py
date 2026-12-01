"""Integrate the verified Lincoln Chambers entrance and two common-room studies."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import build_lak_common_room303 as lakatos
import build_lincoln_entry303 as lincoln
import build_sal_economics_common_room303 as economics

BASE = ROOT / "result/blender/v302-verified/LSE_campus_detailed_v302.blend"
BASE_SHA = "04369d48d96cd6348a3f90b0285ee57d4a5f364c0c13ddd91db7d83c9dffef23"
BASE_PROOF = BASE.parent / "stage302"
NATIVE = BASE.parent.parent / "v303-verified"
OUTPUT = NATIVE / "stage303"
DESTINATION = NATIVE / "LSE_campus_detailed_v303.blend"
COMPONENTS = (("LCH", lincoln, None), ("LAK", lakatos, None), ("SAL", economics, None))


def accepted_components():
    assert sha(BASE) == BASE_SHA
    reports, audits = [], {}
    for code, module, _ in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        proof = read(module.OUT / "fresh-process-verification.json")
        assert audit["building"] == code and audit["version"] == 303
        assert audit["collectionSpec"]["kind"] == "independent-room" and audit["space"]["code"] == code
        assert not audit["changedObjects"] and not audit["archivedObjects"]
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert proof["status"] == "passed-independent-native-room" and proof["freshBlenderProcess"]
        assert proof["fit"] == audit["fit"] and proof["views"]
        assert sha(ROOT / audit["componentPath"]) == audit["componentSha256"] == proof["componentSha256"]
        for relative, checksum in (audit["sourceHashes"] | proof["views"]).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), audit["destinationCollection"]))
        audits[code] = audit
    return reports, audits


def build():
    reports, audits = accepted_components()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=303,
              scope="Lincoln Chambers entry and first stair flight and photographed Lakatos and SAL common rooms.")
    path = OUTPUT / "building-refinement.json"
    record, previous = read(path), read(BASE_PROOF / path.name)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene", "roomStudy"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = previous["retainedIndependentRooms"] + previous["independentRooms"]
    record["newRoomStudies"] = [audit["space"] for audit in audits.values()]
    write(path, record)


def verify():
    _, audits = accepted_components()
    retained = read(OUTPUT / "building-refinement.json")["retainedIndependentRooms"]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits,
                             protected_independent_rooms=retained)


if __name__ == "__main__":
    build()

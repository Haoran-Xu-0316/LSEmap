"""Integrate the verified street elevations and Old Building ramp wall."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_aldwych_frontage302 as aldwych
import refine_houghton_wall302 as houghton
import refine_peacock_facade302 as peacock

BASE, BASE_SHA = houghton.BASE, houghton.BASE_SHA
BASE_PROOF = BASE.parent / "stage301"
NATIVE = BASE.parent.parent / "v302-verified"
OUTPUT = NATIVE / "stage302"
DESTINATION = NATIVE / "LSE_campus_detailed_v302.blend"
COMPONENTS = (("61A", aldwych, None), ("OLD", houghton, None), ("PEA", peacock, None))


def accepted_components():
    assert sha(BASE) == BASE_SHA
    reports, audits = [], {}
    for code, module, _ in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        proof = read(module.OUT / "fresh-process-verification.json")
        assert audit["building"] == code and audit["version"] == 302 and not audit["changedObjects"]
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert proof["freshBlenderProcess"] and proof["status"].startswith("passed-")
        assert proof["fit"] == audit["fit"] and len(proof["views"]) >= 2
        assert sha(ROOT / audit["componentPath"]) == audit["componentSha256"] == proof["componentSha256"]
        for relative, checksum in (audit["sourceHashes"] | proof["views"]).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), audit["destinationCollection"]))
        audits[code] = audit
    return reports, audits


def build():
    reports, _ = accepted_components()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=302,
              scope="Photograph-guided entrances at 61 Aldwych and Peacock Theatre and the Old Building ramp wall.",
              shared_public_studies={"61A": "61A_PUBLIC_STRUCTURE222_study"})
    path = OUTPUT / "building-refinement.json"
    record, previous = read(path), read(BASE_PROOF / path.name)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene", "roomStudy"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = previous.get("retainedIndependentRooms", []) + previous["independentRooms"]
    write(path, record)


def verify():
    _, audits = accepted_components()
    retained = read(OUTPUT / "building-refinement.json")["retainedIndependentRooms"]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits,
                             protected_independent_rooms=retained)


if __name__ == "__main__":
    build()

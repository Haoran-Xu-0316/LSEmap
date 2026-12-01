"""Integrate and check the Lincoln Chambers, Portsmouth and Clement House work."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_exterior_integration
from integrate_exterior_round194 import integrate
import refine_clm_roof300 as clement
import refine_lincoln_chambers300 as lincoln
import refine_portsmouth_facade300 as portsmouth

BASE, BASE_SHA = clement.BASE, clement.BASE_SHA
NATIVE = ROOT / "result/blender/v300-verified"
OUTPUT = NATIVE / "stage300"
DESTINATION = NATIVE / "LSE_campus_detailed_v300.blend"
COMPONENTS = (("LCH", lincoln, True), ("POR", portsmouth, True), ("CLM", clement, False))


def reviewed_components():
    assert sha(BASE) == BASE_SHA
    records, audits = [], {}
    for code, author, photo_review in COMPONENTS:
        path = author.OUT / "audit.json"
        audit = read(path)
        assert audit["building"] == code and audit["baselineSha256"] == BASE_SHA and not audit["changedObjects"]
        assert sha(ROOT / audit["componentPath"]) == audit["componentSha256"]
        sources = dict(audit["sourceHashes"])
        if photo_review:
            proof = read(author.OUT / "fresh-process-verification.json")
            assert proof["freshBlenderProcess"] and proof["status"].startswith("passed-")
            assert proof["baselineSha256"] == BASE_SHA and proof["componentSha256"] == audit["componentSha256"]
            assert proof["fit"] == audit["fit"] and len(proof["views"]) >= 2
            sources.update(proof["views"])
        for relative, checksum in sources.items():
            assert sha(ROOT / relative) == checksum, relative
        records.append((code, str(path.relative_to(ROOT)), audit["destinationCollection"]))
        audits[code] = audit
    return records, audits


def build():
    reports, _ = reviewed_components()
    baseline_proof = BASE.parent / "stage299"
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=baseline_proof, version=300,
              scope="Lincoln Chambers stone window bays, Portsmouth Street shop return and Clement House roof normals.")
    path = OUTPUT / "building-refinement.json"
    record, previous = read(path), read(baseline_proof / path.name)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)


def verify():
    _, audits = reviewed_components()
    verify_exterior_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits)


if __name__ == "__main__":
    build()

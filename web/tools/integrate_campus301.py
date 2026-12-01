"""Integrate the Lincoln Chambers roof and the independent POR bookshop view."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import build_por_bookshop301 as bookshop
import refine_lincoln_roof301 as lincoln

BASE, BASE_SHA = bookshop.BASE, bookshop.BASE_SHA
NATIVE = ROOT / "result/blender/v301-verified"
OUTPUT = NATIVE / "stage301"
DESTINATION = NATIVE / "LSE_campus_detailed_v301.blend"
COMPONENTS = (("LCH", lincoln, 2), ("POR", bookshop, 1))


def accepted_components():
    assert sha(BASE) == BASE_SHA
    reports, audits = [], {}
    for code, author, view_count in COMPONENTS:
        path = author.OUT / "audit.json"
        audit = read(path)
        proof = read(author.OUT / "fresh-process-verification.json")
        assert audit["building"] == code and audit["version"] == 301
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA and not audit["changedObjects"]
        assert proof["freshBlenderProcess"] and proof["status"].startswith("passed-")
        assert proof["fit"] == audit["fit"] and len(proof["views"]) == view_count
        assert sha(ROOT / audit["componentPath"]) == audit["componentSha256"] == proof["componentSha256"]
        for relative, checksum in (audit["sourceHashes"] | proof["views"]).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), audit["destinationCollection"]))
        audits[code] = audit
    return reports, audits


def build():
    reports, audits = accepted_components()
    baseline_proof = BASE.parent / "stage300"
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=baseline_proof, version=301,
              scope="Photographed Lincoln Chambers roof and the independent Gilded Acorn window-display study.")
    path = OUTPUT / "building-refinement.json"
    record, previous = read(path), read(baseline_proof / path.name)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    record["roomStudy"] = audits["POR"]["space"]
    write(path, record)


def verify():
    _, audits = accepted_components()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits)


if __name__ == "__main__":
    build()

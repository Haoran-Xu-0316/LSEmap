"""Assemble the reviewed campus components in Blender's Text Editor."""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
BASE_SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
DESTINATION = ROOT / "result/blender/LSE_campus_detailed_v284.blend"
OUT = ROOT / "result/blender/stage284"
REVIEW = OUT / "root-review.json"

PROOF_STATUS = {
    "SAW": "fresh-capture-complete-awaiting-independent-geometry-and-visual-review",
    "CBG": "passed-bounded-candidate",
    "LRB": "passed-native-candidate",
    "SITE": "passed-bounded-saved-component",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, record):
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def accepted_components():
    review = read(REVIEW)
    assert review["baselineSha256"] == sha(BASE) == BASE_SHA
    assert review["status"] == "accepted-for-bounded-integration"
    components = []
    for code, item in review["components"].items():
        audit_path, proof_path = ROOT / item["audit"], ROOT / item["freshProof"]
        assert sha(audit_path) == item["auditSha256"]
        assert sha(proof_path) == item["freshProofSha256"]
        audit, proof = read(audit_path), read(proof_path)
        assert audit["changedObjects"] == []
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA
        assert proof["freshBlenderProcess"] and proof["status"] == PROOF_STATUS[code]
        assert (
            sha(ROOT / audit["componentPath"])
            == audit["componentSha256"]
            == proof["componentSha256"]
        )
        for path, checksum in {**audit["sourceHashes"], **item["evidence"]}.items():
            assert sha(ROOT / path) == checksum, path
        if code == "SAW":
            verifier = load_module(
                "saw284_geometry", "web/tests/verify_saw_component284.py"
            )
            verifier.geometry_proof(audit)
            assert (
                read(audit_path.parent / "roof-evaluated-proof.json")["status"]
                == "roof-mesh-checks-passed"
            )
        components.append(
            SimpleNamespace(
                code=code,
                folder=audit_path.parent.name,
                path=item["audit"],
                owner=audit.get("destinationCollection", audit["targetCollection"]),
                audit=audit,
                proof=proof,
            )
        )
    assert components
    return components


def main():
    sys.path.insert(0, str(ROOT / "web/tools"))
    from integrate_exterior_round194 import integrate

    components = accepted_components()
    integrate(
        base=BASE,
        destination=DESTINATION,
        proof=OUT,
        version=284,
        baseline_proof=ROOT / "result/blender/stage283",
        reports=[
            (component.code, component.path, component.owner)
            for component in components
        ],
        scope=" ".join(component.audit["scope"] for component in components),
    )
    path = OUT / "building-refinement.json"
    record = read(path)
    previous = read(ROOT / "result/blender/stage283/building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    write(path, record)
    write(
        OUT / "accepted-components.json",
        {
            "version": 284,
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": record["sourceModelSha256"],
            "rootReviewSha256": sha(REVIEW),
            "components": {
                part.code: part.audit["componentSha256"] for part in components
            },
            "authoringScriptSha256": sha(Path(__file__)),
        },
    )
    print("CAMPUS284_INTEGRATED", record["sourceModelSha256"], flush=True)


if __name__ == "__main__":
    main()

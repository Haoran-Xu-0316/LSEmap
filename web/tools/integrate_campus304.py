"""Assemble the accepted George IV exterior, crossing, and public room sample."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, verify_named_exteriors
import build_george_iv_beavers_retreat304 as retreat
import build_george_iv_frontage304 as frontage
import refine_lincoln_south_crossing304 as crossing

BASE = ROOT / "result/blender/v303-verified/LSE_campus_detailed_v303.blend"
BASE_SHA = "2db09b9c6c052825b256975b3dfddf28727a587ae3ce867ed5cd72e156f279ca"
BASE_PROOF = BASE.parent / "stage303"
NATIVE = BASE.parent.parent / "v304-verified"
OUTPUT = NATIVE / "stage304"
DESTINATION = NATIVE / "LSE_campus_detailed_v304.blend"
EXTERIOR_KEY, CROSSING_KEY, ROOM_KEY = "GIV-exterior", "SITE", "giv-beavers-retreat"
EXTERIOR_ROOT = "GIV_George IV"
COMPONENTS = (
    (EXTERIOR_KEY, frontage, "GIV", "passed-george-iv-exterior-fresh-reopen", 55,
     "f631cb36d7bbf4688b7006cf8dcf655c37b9c0892460608caabe2eee69d6d755"),
    (CROSSING_KEY, crossing, "SITE", "passed-lincoln-south-crossing-fresh-reopen", 1,
     "eefcc850b5b6391be2379751e58b5c3125d05a46ff354182a216dd8483cc9936"),
    (ROOM_KEY, retreat, "GIV", "passed-independent-native-room", 84,
     "e0db0a88ff375e874d5103b7009376bd2e5c15b5c222e98bf5e483b7f654de90"),
)
RETAINED_ROOM_COUNTS = {"POR_BOOKSHOP301_study": 57, "LCH_ENTRY303_study": 47,
                        "LAK_PHILOSOPHY303_study": 58, "SAL_LG05B_ROOM303_study": 64}
PROTECTED_ROOM_COUNT = 38


def accepted_baseline():
    previous = read(BASE_PROOF / "building-refinement.json")
    proof = read(BASE_PROOF / "independent-verification.json")
    assert sha(BASE) == previous["sourceModelSha256"] == proof["sourceModelSha256"] == BASE_SHA
    assert proof["status"] == "passed-bounded-integration" and proof["freshBlenderProcess"]
    retained = previous["retainedIndependentRooms"] + previous["independentRooms"]
    assert len(retained) == len(RETAINED_ROOM_COUNTS)
    assert {room["collection"]: len(room["objects"]) for room in retained} == RETAINED_ROOM_COUNTS
    assert proof["retainedIndependentRooms"] | proof["newIndependentRooms"] == RETAINED_ROOM_COUNTS
    authoring = read(ROOT / "web/tools/building-metadata.json")
    assert authoring["sourceVersion"] in {303, 304}
    assert len(authoring["spaces"]) == len({space["collection"] for space in authoring["spaces"]}) == PROTECTED_ROOM_COUNT
    return previous, retained


def accepted_components():
    reports, audits, owned_names = [], {}, set()
    for key, module, building, status, count, digest in COMPONENTS:
        path = module.OUT / "audit.json"
        audit = read(path)
        proof = read(module.OUT / "fresh-process-verification.json")
        assert audit["building"] == building and audit["version"] == 304, key
        assert audit["destinationCollection"] == module.COLLECTION, key
        assert audit["baselineSha256"] == proof["baselineSha256"] == BASE_SHA, key
        assert not audit["changedObjects"] and not audit["archivedObjects"], key
        component = ROOT / audit["componentPath"]
        assert component == module.COMPONENT, key
        assert sha(component) == audit["componentSha256"] == proof["componentSha256"] == digest, key
        assert proof["status"] == status and proof["freshBlenderProcess"], key
        assert proof["fit"] == audit["fit"] and len(proof["views"]) == 2, key
        names = set(audit["addedObjects"])
        assert len(audit["addedObjects"]) == len(names) == count and not names & owned_names, key
        assert names == set(audit["addedFingerprints"]), key
        owned_names.update(names)
        for relative, checksum in (audit["sourceHashes"] | proof["views"]).items():
            assert sha(ROOT / relative) == checksum, relative
        if key == CROSSING_KEY:
            assert proof["originalSupportFootprintProbes"] == audit["originalAsphaltFootprintProbes"] == 150
        reports.append((key, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[key] = audit

    exterior, mark, room = (audits[key] for key in (EXTERIOR_KEY, CROSSING_KEY, ROOM_KEY))
    assert "collectionSpec" not in exterior and "collectionSpec" not in mark
    assert room["collectionSpec"] == {"name": retreat.COLLECTION, "scene": retreat.SCENE,
                                      "kind": "independent-room"}
    assert room["space"]["code"] == "GIV" and room["space"]["id"] == ROOM_KEY
    assert room["space"]["collection"] == retreat.COLLECTION
    boundary = read(frontage.OUT / "native-boundary-verification.json")
    assert boundary["candidateSha256"] == exterior["componentSha256"]
    assert boundary["candidateSourceSha256"] == BASE_SHA and boundary["testedFootprint"] == "way/308811057"
    assert boundary["originalContextEntitiesOverlappingCore"] == 0
    for neighbour in ("LCH", "KGS"):
        edge = boundary["boundaryClearances"][neighbour]
        assert edge["minimumPlaneClearanceM"] > .05, neighbour
        assert edge["newGeometryClosestInsetM"] == exterior["fit"][neighbour + "BorderInsideM"], neighbour
    return reports, audits


def build():
    previous, retained = accepted_baseline()
    reports, audits = accepted_components()
    scope = ("George IV pub frontage and mansard, Lincoln’s Inn Fields south zebra markings, "
             "and the photographed Beaver’s Retreat room.")
    exterior_roots = {EXTERIOR_KEY: EXTERIOR_ROOT}
    integrate(BASE, DESTINATION, OUTPUT, reports, 304, scope, BASE_PROOF, None, exterior_roots)
    path = OUTPUT / "building-refinement.json"
    record = read(path)
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene", "roomStudy"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = retained
    record["newRoomStudies"] = [audits[ROOM_KEY]["space"]]
    write(path, record)


def verify():
    _, retained = accepted_baseline()
    _, audits = accepted_components()
    path = OUTPUT / "building-refinement.json"
    record = read(path)
    room_objects = audits[ROOM_KEY]["addedObjects"]
    assert record["retainedIndependentRooms"] == retained
    assert record["independentRooms"] == [{"scene": retreat.SCENE, "collection": retreat.COLLECTION,
                                           "objects": room_objects}]
    assert record["namedExteriors"] == [{"building": "GIV", "root": EXTERIOR_ROOT,
                                         "collection": frontage.COLLECTION,
                                         "objects": audits[EXTERIOR_KEY]["addedObjects"]}]
    components = [(key, module, None) for key, module, *_ in COMPONENTS]
    proof_name = "independent-verification.json"
    with TemporaryDirectory(dir=OUTPUT, prefix="reopen-") as directory:
        review = Path(directory)
        write(review / path.name, record)
        verify_model_integration(BASE, BASE_SHA, DESTINATION, review, components, audits,
                                 protected_independent_rooms=retained)
        verify_named_exteriors(record["namedExteriors"])
        mark = bpy.data.objects[audits[CROSSING_KEY]["addedObjects"][0]]
        campus = bpy.data.scenes["00_CAMPUS_COMPLETE"]
        assert mark.name in campus.objects and [item.name for item in mark.users_collection] == [crossing.COLLECTION]
        proof = read(review / proof_name)
        assert proof["roomMembershipsProtected"] == PROTECTED_ROOM_COUNT and proof["roomMembershipsAdded"] == 1
        assert proof["newIndependentRooms"] == {retreat.COLLECTION: len(room_objects)}
        assert proof["retainedIndependentRooms"] == RETAINED_ROOM_COUNTS
        proof["namedExteriorMembership"] = {frontage.COLLECTION: len(audits[EXTERIOR_KEY]["addedObjects"])}
        proof["publicRealmMembership"] = {crossing.COLLECTION: [mark.name]}
        write(review / proof_name, proof)
        (review / proof_name).replace(OUTPUT / proof_name)


if __name__ == "__main__":
    build()

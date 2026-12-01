"""Integrate the independently verified street elevations into edition 306."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_ocs_exterior306 as curiosity_shop
import refine_old_houghton_signs306 as old_building
import refine_sardinia_facade306 as sardinia


BASE = ROOT / 'result/blender/v305-verified/LSE_campus_detailed_v305.blend'
BASE_SHA = 'f6525ef1447a8be19e0b8459d14b7dda5880f796009ceb62d3f554982913a32e'
BASE_PROOF = BASE.parent / 'stage305'
NATIVE = BASE.parent.parent / 'v306-verified'
OUTPUT = NATIVE / 'stage306'
DESTINATION = NATIVE / 'LSE_campus_detailed_v306.blend'
COMPONENTS = (('OCS', curiosity_shop, None), ('OLD', old_building, None), ('SAR', sardinia, None))


def accepted_components():
    audits, reports = {}, []
    for code, module, _ in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit = read(path)
        verification = read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 306 and audit['building'] == code
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert verification['status'].startswith('passed-') and verification['freshBlenderProcess']
        assert audit['baselineSha256'] == verification['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == verification['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == verification['fit'] and verification['views']
        for relative, checksum in (audit['sourceHashes'] | verification['views']).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    previous = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert previous['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    retained = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert len(retained) == len({item['collection'] for item in retained}) == 6
    return previous, retained


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=306,
              scope='Old Building entrance names, Old Curiosity Shop glazing and displays, and Sardinia House brick arches.')
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene', 'roomStudy'):
        record[key] = previous[key]
    record['retainedIndependentRooms'] = retained
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, retained = previous_rooms()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits,
                             protected_independent_rooms=retained)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 39 and proof['roomMembershipsAdded'] == 0
    assert not proof['newIndependentRooms']


if __name__ == '__main__':
    build()

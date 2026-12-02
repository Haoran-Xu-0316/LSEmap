"""Assemble the accepted SAL frontage, St Clement's glazing and Clement's Inn gate."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_clements_street_gateway309 as clements_inn
import refine_sal_north_frontage309 as sal
import refine_st_clements_glazing309 as st_clements


BASE = ROOT / 'result/blender/v308-verified/LSE_campus_detailed_v308.blend'
BASE_SHA = '8bd544379c61bf9f8f1f1675527643cb1324eefbbb1f4d8f402a6a6d5602dad9'
BASE_PROOF = BASE.parent / 'stage308'
NATIVE = BASE.parent.parent / 'v309-verified'
OUTPUT = NATIVE / 'stage309'
DESTINATION = NATIVE / 'LSE_campus_detailed_v309.blend'
COMPONENTS = (('SAL', sal, None), ('STC', st_clements, None), ('SITE', clements_inn, None))


def accepted_components():
    reports, audits = [], {}
    for code, module, _ in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit = read(path)
        proof = read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 309 and audit['building'] == code
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert proof['status'].startswith('passed-') and proof['freshBlenderProcess']
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        assert not audit.get('generatedImage') and not proof.get('generatedImage')
        for relative, checksum in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    previous = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert previous['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    retained = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert len(retained) == len({room['collection'] for room in retained}) == 6
    return previous, retained


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=309, scope='SAL north brick and leadwork, St Clement’s glazing and attic window, and Clement’s Inn gateway.')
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
    assert not proof['addedImages'] and not proof['newIndependentRooms']


if __name__ == '__main__':
    build()

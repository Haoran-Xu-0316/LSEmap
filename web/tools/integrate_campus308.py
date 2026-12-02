"""Assemble the accepted Cowdray, Pankhurst and Columbia street details."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_columbia_garrick308 as columbia
import refine_cowdray_street_glazing308 as cowdray
import refine_pankhurst_fascia308 as pankhurst

BASE = ROOT / 'result/blender/v307-verified/LSE_campus_detailed_v307.blend'
BASE_SHA = '5d5afa1009470d194efa57bf0d95723cbfe5d4e82a386a7c8806e3459b52d645'
BASE_PROOF = BASE.parent / 'stage307'
NATIVE = BASE.parent.parent / 'v308-verified'
OUTPUT = NATIVE / 'stage308'
DESTINATION = NATIVE / 'LSE_campus_detailed_v308.blend'
COMPONENTS = (('COW', cowdray, None), ('PAN', pankhurst, None), ('COL', columbia, None))


def accepted_components():
    reports, audits = [], {}
    for code, module, _ in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit = read(path)
        proof = read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 308 and audit['building'] == code
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert proof['status'].startswith('passed-') and proof['freshBlenderProcess']
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        assert proof.get('generatedImage') == audit.get('generatedImage')
        for relative, checksum in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    assert {code for code, audit in audits.items() if audit.get('generatedImage')} == {'PAN'}
    image = audits['PAN']['generatedImage']
    assert image['name'] == pankhurst.IMAGE and image['bytes'] < 1024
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
              version=308, scope='Cowdray street sash glazing, Pankhurst fascia return and Columbia Garrick entrance.')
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
                             protected_independent_rooms=retained,
                             expected_images=(audits['PAN']['generatedImage'],))
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 39 and proof['roomMembershipsAdded'] == 0
    assert proof['addedImages'] == 1 and not proof['newIndependentRooms']


if __name__ == '__main__':
    build()

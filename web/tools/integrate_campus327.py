"""Assemble the verified 35L, Old Building and Aldwych components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_old_restaurant327 as restaurant
import refine_aldwych327 as aldwych
import refine_hub327 as hub
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE = ROOT / 'result/blender/v326-verified/LSE_campus_detailed_v326.blend'
BASE_SHA = '0284f9c237c725245a1b06edc852e7b921b06d12b52a1a50358ace24f61e9601'
BASE_PROOF = BASE.parent / 'stage326'
NATIVE = BASE.parent.with_name('v327-verified')
OUTPUT = NATIVE / 'stage327'
DESTINATION = NATIVE / 'LSE_campus_detailed_v327.blend'
COMPONENTS = (
    ('35L', hub, 'passed-35l-east-worksite-reopen'),
    ('OLD', restaurant, 'passed-independent-native-room'),
    ('CONTEXT', aldwych, 'passed-aldwych-wings-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 327 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION
        assert proof['freshBlenderProcess'] and proof['status'] == status, code
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        for relative, digest in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == digest, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    record = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert record['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = record['retainedIndependentRooms'] + record['independentRooms']
    assert len(rooms) == len({room['collection'] for room in rooms}) == 23
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=327,
              scope='35 Lincoln’s Inn Fields east worksite, Old Building fourth-floor servery, '
                    'and the two Bush House wings and footways on Aldwych.')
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
    assert proof['roomMembershipsProtected'] == 56 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {restaurant.COLLECTION: len(audits['OLD']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

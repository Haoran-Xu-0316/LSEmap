"""Assemble the independently reviewed v322 campus components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_lrb_blue_booths322 as booths
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_clm_aldwych_walk322 as walk
import refine_firoz_timber_worksite322 as timber

BASE = ROOT / 'result/blender/v321-verified/LSE_campus_detailed_v321.blend'
BASE_SHA = '50966c915c60d49e929ea199974cf3d7c7966d7c01148285f5c9ad4ec8d5b793'
BASE_PROOF = BASE.parent / 'stage321'
NATIVE = BASE.parent.with_name('v322-verified')
OUTPUT = NATIVE / 'stage322'
DESTINATION = NATIVE / 'LSE_campus_detailed_v322.blend'
COMPONENTS = (
    ('35L', timber, 'passed-35l-timber-worksite-reopen'),
    ('LRB', booths, 'passed-independent-native-room'),
    ('SITE', walk, 'passed-clement-aldwych-walk-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = ROOT / 'result/blender' / module.OUT.name / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 322 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION
        assert proof['status'] == status and proof['freshBlenderProcess'], code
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
    assert len(rooms) == len({item['collection'] for item in rooms}) == 18
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=322,
              scope='35 Lincoln’s Inn Fields documented topping-out timber frame, '
                    'the library’s third-floor Blue Booths, and the Clement House to Strand footway.')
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
    assert proof['roomMembershipsProtected'] == 51 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {booths.COLLECTION: len(audits['LRB']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

"""Assemble the Old Building return, Peacock circulation and corrected road surfaces."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import refine_asphalt329 as asphalt
import refine_old_exterior329 as old_building
import refine_peacock_route329 as peacock
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE = ROOT / 'result/blender/v328-verified/LSE_campus_detailed_v328.blend'
BASE_SHA = '29aa360e96595ddaa1310287009c57300c6bc9b787326791480f45f54a1f85aa'
BASE_PROOF = BASE.parent / 'stage328'
NATIVE = BASE.parent.with_name('v329-verified')
OUTPUT = NATIVE / 'stage329'
DESTINATION = NATIVE / 'LSE_campus_detailed_v329.blend'
COMPONENTS = (
    ('OLD', old_building, 'passed-old-clare-return-reopen'),
    ('PEA', peacock, 'passed-independent-native-room'),
    ('SITE', asphalt, 'passed-asphalt-crossings-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        relative = Path('result/blender') / module.OUT.name / 'audit.json'
        path = ROOT / relative
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 329 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION
        assert proof['freshBlenderProcess'] and proof['status'] == status, code
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        for item, digest in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / item) == digest, item
        reports.append((code, relative.as_posix(), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    record = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert record['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = record['retainedIndependentRooms'] + record['independentRooms']
    assert len(rooms) == len({room['collection'] for room in rooms}) == 24
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, rooms = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=329,
              scope='Old Building Clare Market return, Peacock Theatre public circulation, '
                    'and verified same-height asphalt overlaps across the campus district.')
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene', 'roomStudy'):
        record[key] = previous[key]
    record['retainedIndependentRooms'] = rooms
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, rooms = previous_rooms()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 57 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {peacock.COLLECTION: len(audits['PEA']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

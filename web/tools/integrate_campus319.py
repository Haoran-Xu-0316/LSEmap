"""Integrate the approved Old Building glazing and Parish Hall room study."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_par_203_room319 as room
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_old_street_glazing319 as old

BASE = ROOT / 'result/blender/v318-verified/LSE_campus_detailed_v318.blend'
BASE_SHA = 'af8d2e70689a90fbe32d225b680cfcd85b52bbcf7b53ff9c916c957bddd78cdc'
BASE_PROOF = BASE.parent / 'stage318'
NATIVE = BASE.parent.with_name('v319-verified')
OUTPUT = NATIVE / 'stage319'
DESTINATION = NATIVE / 'LSE_campus_detailed_v319.blend'
COMPONENTS = (
    ('OLD', old, 'passed-old-houghton-glazing-reopen'),
    ('PAR', room, 'passed-independent-native-room'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = ROOT / 'result/blender' / module.OUT.name / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert module.BASE_SHA == audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 319 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION
        assert proof['status'] == status and proof['freshBlenderProcess']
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
    assert len(rooms) == len({item['collection'] for item in rooms}) == 15
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=319, scope='Blue-frame Houghton Street windows and Parish Hall PAR.2.03.')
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
    assert proof['roomMembershipsProtected'] == 48 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {room.COLLECTION: len(audits['PAR']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

"""Assemble the independently reviewed v321 campus components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_saw_desert_room321 as room
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_carey_court321 as carey
import refine_old_clare_glazing321 as old
import refine_remnant_street_crossing321 as street

BASE = ROOT / 'result/blender/v320-verified/LSE_campus_detailed_v320.blend'
BASE_SHA = 'bdd18da035854fd630aff0f08b1e963f93b2bf86fa3163ebc1223f6eb425c824'
BASE_PROOF = BASE.parent / 'stage320'
NATIVE = BASE.parent.with_name('v321-verified')
OUTPUT = NATIVE / 'stage321'
DESTINATION = NATIVE / 'LSE_campus_detailed_v321.blend'
COMPONENTS = (
    ('OLD', old, 'passed-old-clare-glazing-reopen'),
    ('SAW', room, 'passed-independent-native-room'),
    ('SITE', street, 'passed-remnant-crossing-reopen'),
    ('CONTEXT', carey, 'passed-carey-court-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = ROOT / 'result/blender' / module.OUT.name / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 321 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION
        assert proof['status'] == status and proof['freshBlenderProcess'], code
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        for relative, digest in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == digest, relative
        reports.append((code,str(path.relative_to(ROOT)),module.COLLECTION))
        audits[code] = audit
    return reports,audits


def previous_rooms():
    record = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert record['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = record['retainedIndependentRooms'] + record['independentRooms']
    assert len(rooms) == len({item['collection'] for item in rooms}) == 17
    return record,rooms


def build():
    reports,_ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,reports=reports,baseline_proof=BASE_PROOF,
              version=321,scope='Clare Market Old Building glazing, SAW.2.02 Desert Room, '
              'Remnant Street crossing and the Carey Street east court facade.')
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','roomStudy'):
        record[key] = previous[key]
    record['retainedIndependentRooms'] = retained
    write(path,record)


def verify():
    _, audits = accepted_components()
    _, retained = previous_rooms()
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,COMPONENTS,audits,
                             protected_independent_rooms=retained)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 50 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {room.COLLECTION:len(audits['SAW']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__=='__main__':
    build()

"""Assemble the independently reviewed v320 campus components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_carey_kiosks320 as carey
import build_ksw_202_room320 as room
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_51l_lincoln_fanlights320 as lincoln
import refine_cbg_east_passage320 as passage

BASE = ROOT / 'result/blender/v319-verified/LSE_campus_detailed_v319.blend'
BASE_SHA = '338e37d70d6221e48259324d8b65e29feb11ac9d60d3e170f2879d715ac1052b'
BASE_PROOF = BASE.parent / 'stage319'
NATIVE = BASE.parent.with_name('v320-verified')
OUTPUT = NATIVE / 'stage320'
DESTINATION = NATIVE / 'LSE_campus_detailed_v320.blend'
COMPONENTS = (
    ('CBG', passage, 'passed-cbg-east-passage-reopen'),
    ('51L', lincoln, 'passed-51l-fanlights-reopen'),
    ('KSW', room, 'passed-independent-native-room'),
    ('SITE', carey, 'passed-carey-kiosks-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = ROOT / 'result/blender' / module.OUT.name / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 320 and audit['building'] == code and not audit['changedObjects']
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
    assert len(rooms) == len({item['collection'] for item in rooms}) == 16
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=320, scope='Centre Building east passage, 51 Lincoln’s Inn Fields fanlights, '
              '20 Kingsway KSW.2.02, and Carey Street K2/K6 kiosks and flagstone footway.')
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
    assert proof['roomMembershipsProtected'] == 49 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {room.COLLECTION: len(audits['KSW']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

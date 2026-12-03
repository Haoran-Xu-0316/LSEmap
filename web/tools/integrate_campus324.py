"""Assemble the verified King’s Chambers portal, Parish Hall classroom and Lincoln Square frontage."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_par_lg03_room324 as classroom
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_kgs_portal324 as portal
import refine_lincoln_square324 as square

BASE = ROOT / 'result/blender/v323-verified/LSE_campus_detailed_v323.blend'
BASE_SHA = 'e4154b41238f94f929b15a509e9a5e2b8680dca8e79a181377afe870ac90694a'
BASE_PROOF = BASE.parent / 'stage323'
NATIVE = BASE.parent.with_name('v324-verified')
OUTPUT = NATIVE / 'stage324'
DESTINATION = NATIVE / 'LSE_campus_detailed_v324.blend'
COMPONENTS = (
    ('KGS', portal, 'passed-kgs-portal-reopen'),
    ('PAR', classroom, 'passed-independent-native-room'),
    ('CONTEXT', square, 'passed-lincoln-square-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = ROOT / 'result/blender' / module.OUT.name / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 324 and audit['building'] == code and not audit['changedObjects']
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
    assert len(rooms) == len({item['collection'] for item in rooms}) == 20
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=324,
              scope='King’s Chambers Portugal Street portal, the PAR.LG.03 case classroom, '
                    'and Lincoln Square along Carey and Portugal Streets.')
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
    assert proof['roomMembershipsProtected'] == 53 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {classroom.COLLECTION: len(audits['PAR']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

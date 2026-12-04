"""Assemble the accepted Fawcett House, Sardinia House and Strand components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import refine_fawcett_exterior332 as fawcett
import refine_lincoln_interior332 as sardinia
import refine_strand_public_realm332 as strand
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE = ROOT / 'result/blender/v331-verified/LSE_campus_detailed_v331.blend'
BASE_SHA = '4f52d2ff797d4d77d365e0ab9f9d3ea05fad97d604e35ede01adeb988edf1517'
BASE_PROOF = BASE.parent / 'stage331'
NATIVE = BASE.parent.with_name('v332-verified')
OUTPUT = NATIVE / 'stage332'
DESTINATION = NATIVE / 'LSE_campus_detailed_v332.blend'
COMPONENTS = (
    ('FAW', fawcett, 'fawcett-exterior332', 'passed-fawcett-exterior-reopen'),
    ('SAR', sardinia, 'lincoln-interior332', 'passed-independent-native-room'),
    ('SITE', strand, 'strand-public-realm332', 'passed-strand-public-realm-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, folder, status in COMPONENTS:
        relative = Path('result/blender') / folder / 'audit.json'
        path = ROOT / relative
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 332 and audit['building'] == code and not audit['changedObjects']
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
    expected = len(proof['retainedIndependentRooms']) + len(proof['newIndependentRooms'])
    assert len(rooms) == len({room['collection'] for room in rooms}) == expected
    return record, rooms


def build():
    reports, audits = accepted_components()
    previous, rooms = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=332,
              scope='Fawcett House exterior, Sardinia House entrance and lift route, and the '
                    'photographed St Clement Danes public garden.')
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = previous[key]
    record['roomStudy'] = audits['SAR']['space']
    record['retainedIndependentRooms'] = rooms
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, rooms = previous_rooms()
    modules = [(code, module, status) for code, module, _, status in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, modules, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 60 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {sardinia.COLLECTION: len(audits['SAR']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

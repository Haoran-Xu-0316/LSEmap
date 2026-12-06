"""Assemble the verified Cowdray, Vera Anstey Room and Portsmouth Street work."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_old_vera_anstey333 as vera
import refine_cowdray_shopfront333 as cow
import refine_portsmouth_crossing333 as crossings
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE, BASE_SHA = cow.BASE, cow.BASE_SHA
BASE_PROOF = BASE.parent / 'stage332'
NATIVE = BASE.parent.with_name('v333-verified')
OUTPUT = NATIVE / 'stage333'
DESTINATION = NATIVE / 'LSE_campus_detailed_v333.blend'
COMPONENTS = (('COW', cow), ('OLD', vera), ('SITE', crossings))


def accepted_components():
    reports, audits = [], {}
    for code, module in COMPONENTS:
        location = module.OUT / 'audit.json'
        audit = read(location)
        proof = read(module.OUT / 'fresh-process-verification.json')
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 333 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION and proof['status'] == module.PROOF_STATUS
        assert proof['freshBlenderProcess'] and len(proof['views']) >= 2
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit']
        for path, digest in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / path) == digest, path
        reports.append((code, location.relative_to(ROOT).as_posix(), module.COLLECTION))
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
              baseline_proof=BASE_PROOF, version=333,
              scope='Reconstruct the Cowdray office frontage, Vera Anstey Room and '
                    'the documented Portsmouth Street connection at Lincoln’s Inn Fields.')
    audit_path = OUTPUT / 'building-refinement.json'
    record = read(audit_path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = previous[key]
    record['roomStudy'] = audits['OLD']['space']
    record['retainedIndependentRooms'] = rooms
    write(audit_path, record)


def verify():
    _, audits = accepted_components()
    _, rooms = previous_rooms()
    modules = [(code, module, module.PROOF_STATUS) for code, module in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, modules, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 61 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {vera.COLLECTION: len(audits['OLD']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

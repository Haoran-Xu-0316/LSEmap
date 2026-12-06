"""Assemble the photo-verified Lakatos frontages and Portugal Street paving."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import refine_lakatos_frontages334 as lakatos
import refine_lakatos_paving334 as paving
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE, BASE_SHA = lakatos.BASE, lakatos.BASE_SHA
BASE_PROOF = BASE.parent / 'stage333'
NATIVE = BASE.parent.with_name('v334-verified')
OUTPUT = NATIVE / 'stage334'
DESTINATION = NATIVE / 'LSE_campus_detailed_v334.blend'
COMPONENTS = (('LAK', lakatos), ('SITE', paving))


def accepted_components():
    reports, audits = [], {}
    for code, module in COMPONENTS:
        location = module.OUT / 'audit.json'
        audit = read(location)
        proof = read(module.OUT / 'fresh-process-verification.json')
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 334 and audit['building'] == code and not audit['changedObjects']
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
    detached = proof['retainedIndependentRooms'].keys() | proof['newIndependentRooms'].keys()
    assert len(rooms) == len(detached) and {room['collection'] for room in rooms} == detached
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, rooms = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=334,
              scope='Restore the Lakatos Portugal Street doors and bowed window, plaza pediment and brick '
                    'roof pavilion. Close the gap between retained stone paving and the building.')
    audit_path = OUTPUT / 'building-refinement.json'
    record = read(audit_path)
    for field in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[field] = previous[field]
    record['retainedIndependentRooms'] = rooms
    write(audit_path, record)


def verify():
    _, audits = accepted_components()
    _, rooms = previous_rooms()
    modules = [(code, module, module.PROOF_STATUS) for code, module in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, modules, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 62 and proof['roomMembershipsAdded'] == 0
    assert not proof['newIndependentRooms'] and not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

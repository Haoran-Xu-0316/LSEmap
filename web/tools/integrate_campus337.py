"""Install the reviewed Sheffield Street frontage in the complete campus."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import refine_sheffield_entry337 as entry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE, BASE_SHA, ROOT = entry.BASE, entry.BASE_SHA, entry.ROOT
BASE_PROOF = BASE.parent/'stage336'
NATIVE = BASE.parent.with_name('v337-verified')
OUTPUT, DESTINATION = NATIVE/'stage337', NATIVE/'LSE_campus_detailed_v337.blend'
COMPONENTS = (('SHF', entry, entry.PROOF_STATUS),)


def reviewed_entry():
    audit = read(entry.OUT/'audit.json')
    proof = read(entry.OUT/'fresh-process-verification.json')
    assert audit['version'] == 337 and audit['building'] == 'SHF'
    assert not audit['changedObjects'] and audit['destinationCollection'] == entry.COLLECTION
    assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
    assert audit['componentSha256'] == proof['componentSha256'] == sha(entry.COMPONENT)
    assert proof['freshBlenderProcess'] and proof['status'] == entry.PROOF_STATUS
    assert proof['fit'] == audit['fit'] and len(proof['views']) == 2
    for relative, digest in (audit['sourceHashes'] | proof['views']).items():
        assert sha(ROOT/relative) == digest, relative
    return audit


def protected_rooms():
    baseline = read(BASE_PROOF/'building-refinement.json')
    reopened = read(BASE_PROOF/'independent-verification.json')
    assert baseline['sourceModelSha256'] == reopened['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = baseline['retainedIndependentRooms'] + baseline['independentRooms']
    observed = reopened['retainedIndependentRooms'].keys() | reopened['newIndependentRooms'].keys()
    assert len(rooms) == len(observed) and {room['collection'] for room in rooms} == observed
    return baseline, rooms


def build():
    audit = reviewed_entry()
    baseline, rooms = protected_rooms()
    reports = [('SHF', (entry.OUT/'audit.json').relative_to(ROOT).as_posix(), entry.COLLECTION)]
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=337, scope=audit['scope'])
    path = OUTPUT/'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = baseline[key]
    record['retainedIndependentRooms'] = rooms
    write(path, record)


def verify():
    audit = reviewed_entry()
    _, rooms = protected_rooms()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, {'SHF': audit},
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT/'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 64 and proof['roomMembershipsAdded'] == 0
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

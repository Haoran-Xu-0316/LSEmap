"""Remove the confirmed Aldwych carriageway overlap from the accepted campus."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import refine_aldwych_asphalt328 as asphalt
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

NATIVE = asphalt.BASE.parent.with_name('v328-verified')
OUTPUT = NATIVE / 'stage328'
DESTINATION = NATIVE / 'LSE_campus_detailed_v328.blend'
STATUS = 'passed-aldwych-asphalt-reopen'
COMPONENTS = (('SITE', asphalt, STATUS),)


def checked_inputs():
    path = asphalt.OUT / 'audit.json'
    audit = read(path)
    proof = read(path.with_name('fresh-process-verification.json'))
    assert audit['version'] == 328 and audit['building'] == 'SITE' and not audit['changedObjects']
    assert proof['status'] == STATUS and proof['freshBlenderProcess']
    assert audit['baselineSha256'] == proof['baselineSha256'] == asphalt.BASE_SHA
    assert audit['destinationCollection'] == asphalt.COLLECTION
    assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
    assert audit['fit'] == proof['fit'] and len(proof['views']) == 2
    for item, digest in (audit['sourceHashes'] | proof['views']).items():
        assert sha(ROOT / item) == digest, item
    accepted = read(asphalt.STAGE / 'independent-verification.json')
    previous = read(asphalt.STAGE / 'building-refinement.json')
    assert accepted['sourceModelSha256'] == previous['sourceModelSha256'] == sha(asphalt.BASE) == asphalt.BASE_SHA
    rooms = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert len(rooms) == len({room['collection'] for room in rooms}) == 24
    return str(path.relative_to(asphalt.ROOT)), audit, previous, rooms


def build():
    path, _, previous, rooms = checked_inputs()
    integrate(base=asphalt.BASE, destination=DESTINATION, proof=OUTPUT,
              reports=[('SITE', path, asphalt.COLLECTION)], baseline_proof=asphalt.STAGE,
              version=328, scope='Remove the confirmed duplicate Aldwych roadway surface.')
    record_path = OUTPUT / 'building-refinement.json'
    record = read(record_path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene', 'roomStudy'):
        record[key] = previous[key]
    record['retainedIndependentRooms'] = rooms
    write(record_path, record)


def verify():
    _, audit, _, rooms = checked_inputs()
    verify_model_integration(asphalt.BASE, asphalt.BASE_SHA, DESTINATION, OUTPUT, COMPONENTS, {'SITE':audit},
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 57 and proof['roomMembershipsAdded'] == 0
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

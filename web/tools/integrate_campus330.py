"""Assemble the accepted Marshall, Library and Clement's Inn components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import refine_clements_connection330 as clements_inn
import refine_library_entry330 as library
import refine_mar_west330 as marshall
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE = ROOT / 'result/blender/v329-verified/LSE_campus_detailed_v329.blend'
BASE_SHA = '755964a4320bd2621ee4df37b4c5ae7edb844732b6968102560ddb098f63fbb7'
BASE_PROOF = BASE.parent / 'stage329'
NATIVE = BASE.parent.with_name('v330-verified')
OUTPUT = NATIVE / 'stage330'
DESTINATION = NATIVE / 'LSE_campus_detailed_v330.blend'
COMPONENTS = (
    ('MAR', marshall, 'mar-west330', 'passed-mar-folded-loggias-reopen'),
    ('LRB', library, 'library-entry330', 'passed-independent-native-room'),
    ('SITE', clements_inn, 'clements-connection330', 'passed-clements-upper-crossing-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, folder, status in COMPONENTS:
        relative = Path('result/blender') / folder / 'audit.json'
        path = ROOT / relative
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 330 and audit['building'] == code and not audit['changedObjects']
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
    expected = proof.get('detachedRoomCollections', 25)
    assert len(rooms) == len({room['collection'] for room in rooms}) == expected
    return record, rooms


def build():
    reports, audits = accepted_components()
    previous, rooms = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=330,
              scope='Recessed glazing at Marshall Building, the Library ground-floor LSE LIFE study, '
                    "and the photographed upper landing at Clement's Inn.")
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = previous[key]
    record['roomStudy'] = audits['LRB']['space']
    record['retainedIndependentRooms'] = rooms
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, rooms = previous_rooms()
    modules = [(code, module, status) for code, module, _, status in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, modules, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 58 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {library.COLLECTION: len(audits['LRB']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

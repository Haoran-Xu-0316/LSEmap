"""Assemble the accepted Centre Building, Pethick-Lawrence and Clement's Inn components."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import refine_cbg_upper331 as centre
import refine_clements_grade331 as clements_inn
import refine_pel_interior331 as pethick_lawrence
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE = ROOT / 'result/blender/v330-verified/LSE_campus_detailed_v330.blend'
BASE_SHA = 'cb1cf827e2c804f56fd05359a1707dd44b18141cbd0aa02f232009a571449876'
BASE_PROOF = BASE.parent / 'stage330'
NATIVE = BASE.parent.with_name('v331-verified')
OUTPUT = NATIVE / 'stage331'
DESTINATION = NATIVE / 'LSE_campus_detailed_v331.blend'
COMPONENTS = (
    ('CBG', centre, 'cbg-upper331', 'passed-cbg-upper-facade-reopen'),
    ('PEL', pethick_lawrence, 'pel-interior331', 'passed-independent-native-room'),
    ('SITE', clements_inn, 'clements-grade331', 'passed-clements-lower-approach-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, folder, status in COMPONENTS:
        relative = Path('result/blender') / folder / 'audit.json'
        path = ROOT / relative
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 331 and audit['building'] == code and not audit['changedObjects']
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
              baseline_proof=BASE_PROOF, version=331,
              scope='Centre Building upper glazing and shade cassettes, the Pethick-Lawrence '
                    "reception and public lift, and the photographed lower approach at Clement's Inn.")
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = previous[key]
    record['roomStudy'] = audits['PEL']['space']
    record['retainedIndependentRooms'] = rooms
    write(path, record)


def verify():
    _, audits = accepted_components()
    _, rooms = previous_rooms()
    modules = [(code, module, status) for code, module, _, status in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, modules, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 59 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {pethick_lawrence.COLLECTION: len(audits['PEL']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

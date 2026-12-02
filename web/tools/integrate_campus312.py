"""Assemble the Coopers frontage, Centre Building auditorium and Clare Market paving."""

from pathlib import Path
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
import build_cbg_auditorium312 as auditorium
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_clare_market_paving312 as paving
import refine_coopers_frontage312 as coopers


BASE, BASE_SHA = coopers.BASE, coopers.BASE_SHA
BASE_PROOF = BASE.parent / 'stage311'
NATIVE = BASE.parent.parent / 'v312-verified'
OUTPUT = NATIVE / 'stage312'
DESTINATION = NATIVE / 'LSE_campus_detailed_v312.blend'
COMPONENTS = (
    ('49L', coopers, 'passed-coopers-frontage-reopen'),
    ('CBG', SimpleNamespace(OUT=auditorium.OUT, COLLECTION=auditorium.COLLECTION, verify_fit=auditorium.fit),
     'passed-independent-native-room'),
    ('SITE', paving, 'passed-clare-market-paving-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit, proof = read(path), read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 312 and audit['building'] == code
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert proof['freshBlenderProcess'] and proof['status'] == status
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        for relative, checksum in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    last = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert last['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = last['retainedIndependentRooms'] + last['independentRooms']
    assert len(rooms) == len({room['collection'] for room in rooms}) == 8
    return last, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=312, scope='Coopers painted masonry and roof crown, Centre Building lower-ground auditorium, and the Clare Market granite join.')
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
    assert proof['roomMembershipsProtected'] == 41 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {auditorium.COLLECTION: len(audits['CBG']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

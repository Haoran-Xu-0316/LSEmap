"""Integrate the Marshall frontage, K54 dining room and The Webster streetfront."""

from pathlib import Path
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
import build_ckk_k54_cafe314 as k54
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_mar_portland314 as marshall
import refine_webster_frontage314 as webster


BASE, BASE_SHA = marshall.BASE, marshall.BASE_SHA
BASE_PROOF = BASE.parent / 'stage313'
NATIVE = BASE.parent.parent / 'v314-verified'
OUTPUT = NATIVE / 'stage314'
DESTINATION = NATIVE / 'LSE_campus_detailed_v314.blend'
COMPONENTS = (
    ('MAR', marshall, 'passed-mar-portland-reopen'),
    ('CKK', SimpleNamespace(OUT=k54.OUT, COLLECTION=k54.COLLECTION, verify_fit=k54.fit),
     'passed-independent-native-room'),
    ('CONTEXT', webster, 'passed-webster-frontage-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit, proof = read(path), read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 314 and audit['building'] == code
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
    assert len(rooms) == len({room['collection'] for room in rooms}) == 10
    return last, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=314, scope='Marshall’s north stone frontage, K54 dining, and The Webster’s park elevation and terrace.')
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
    assert proof['roomMembershipsProtected'] == 43 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {k54.COLLECTION: len(audits['CKK']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

"""Assemble the verified SAL crown, CKK theatre and Lincoln's Inn Fields approaches."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
import build_ckk_sheikh_zayed_theatre310 as theatre
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_lincoln_fields_approaches310 as street
import refine_sal_central_gable310 as gable


BASE, BASE_SHA = gable.BASE, gable.BASE_SHA
BASE_PROOF = BASE.parent / 'stage309'
NATIVE = BASE.parent.parent / 'v310-verified'
OUTPUT = NATIVE / 'stage310'
DESTINATION = NATIVE / 'LSE_campus_detailed_v310.blend'


def verify_crossings():
    frames, road = street.plan_crossings(), street.RoadSurface()
    landings, markings = street.topology(frames, road)
    return street.check_fit(frames, landings, markings, True)


COMPONENTS = (
    ('SAL', gable, 'passed-sal-central-gable-reopen'),
    ('CKK', SimpleNamespace(OUT=theatre.OUT, COLLECTION=theatre.COLLECTION, verify_fit=theatre.fit),
     'passed-independent-native-room'),
    ('SITE', SimpleNamespace(OUT=street.OUT, COLLECTION=street.REALM, verify_fit=verify_crossings),
     'passed-lincoln-crossings-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit = read(path)
        proof = read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 310 and audit['building'] == code
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert proof['status'] == status and proof['freshBlenderProcess']
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        for relative, checksum in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    previous = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert previous['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    retained = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert len(retained) == len({room['collection'] for room in retained}) == 6
    return previous, retained


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=310, scope='SAL central north crown, Sheikh Zayed Theatre and two Lincoln’s Inn Fields crossing approaches.')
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
    assert proof['roomMembershipsProtected'] == 39 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {theatre.COLLECTION: len(audits['CKK']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

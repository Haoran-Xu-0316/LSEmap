"""Integrate the reviewed St Clement's Lane frontage and the GenDen room."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_stc_genden336 as room
import refine_stc_lane336 as lane
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE, BASE_SHA, ROOT = lane.BASE, lane.BASE_SHA, lane.ROOT
BASE_PROOF = BASE.parent/'stage335'
NATIVE = BASE.parent.with_name('v336-verified')
OUTPUT, DESTINATION = NATIVE/'stage336', NATIVE/'LSE_campus_detailed_v336.blend'
COMPONENTS = (('STC', lane), ('GENDEN', room))


def reviewed_components():
    reports, audits = [], {}
    for key, module in COMPONENTS:
        path = module.OUT/'audit.json'
        audit, proof = read(path), read(module.OUT/'fresh-process-verification.json')
        assert audit['version'] == 336 and audit['building'] == 'STC'
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT/audit['componentPath'])
        assert proof['freshBlenderProcess'] and proof['status'] == module.PROOF_STATUS
        assert audit['fit'] == proof['fit'] and len(proof['views']) == 2
        for relative, digest in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT/relative) == digest, relative
        reports.append((key, path.relative_to(ROOT).as_posix(), module.COLLECTION))
        audits[key] = audit
    return reports, audits


def protected_rooms():
    baseline = read(BASE_PROOF/'building-refinement.json')
    reopened = read(BASE_PROOF/'independent-verification.json')
    assert baseline['sourceModelSha256'] == reopened['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = baseline['retainedIndependentRooms'] + baseline['independentRooms']
    observed = reopened['retainedIndependentRooms'].keys() | reopened['newIndependentRooms'].keys()
    assert len(rooms) == len(observed) and {entry['collection'] for entry in rooms} == observed
    return baseline, rooms


def build():
    reports, audits = reviewed_components()
    baseline, rooms = protected_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=336,
              scope='Reconstruct the photographed St Clement’s Lane elevation, relocate the surveyed '
                    'main entrance, restore its footway and add the GenDen collaborative area.')
    path = OUTPUT/'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = baseline[key]
    record['retainedIndependentRooms'] = rooms
    record['roomStudy'] = audits['GENDEN']['space']
    write(path, record)


def verify():
    _, audits = reviewed_components()
    _, rooms = protected_rooms()
    modules = [(key,module,module.PROOF_STATUS) for key,module in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, modules, audits,
                             protected_independent_rooms=rooms)
    proof = read(OUTPUT/'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 63 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {room.COLLECTION:len(audits['GENDEN']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

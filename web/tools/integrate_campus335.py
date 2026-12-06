"""Assemble the verified Watkins approach and Plaza Café exterior and room."""
from pathlib import Path
import sys

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'web/tools'))
import build_plaza_cafe_room335 as room
import refine_plaza_cafe335 as exterior
import refine_watkins_join335 as paving
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE,BASE_SHA=paving.BASE,paving.BASE_SHA
BASE_PROOF=BASE.parent/'stage334'
NATIVE=BASE.parent.with_name('v335-verified')
OUTPUT=NATIVE/'stage335'
DESTINATION=NATIVE/'LSE_campus_detailed_v335.blend'
COMPONENTS=(('LRB',exterior),('CAFE',room),('SITE',paving))


def accepted_components():
    reports,audits=[],{}
    for key,module in COMPONENTS:
        location=module.OUT/'audit.json'
        audit=read(location)
        proof=read(module.OUT/'fresh-process-verification.json')
        assert audit['baselineSha256']==proof['baselineSha256']==BASE_SHA
        assert audit['version']==335 and audit['building']==('LRB' if key=='CAFE' else key)
        assert audit['destinationCollection']==module.COLLECTION and proof['status']==module.PROOF_STATUS
        assert proof['freshBlenderProcess'] and len(proof['views'])>=2
        assert audit['componentSha256']==proof['componentSha256']==sha(ROOT/audit['componentPath'])
        assert audit['fit']==proof['fit'] and not audit['changedObjects']
        for path,digest in (audit['sourceHashes']|proof['views']).items():
            assert sha(ROOT/path)==digest,path
        if key=='SITE':
            partition=read(paving.OUT/'partition-verification.json')
            assert partition['captureSha256']==proof['reopenedPlaneCaptureSha256']==sha(paving.OUT/'reopened-plane-capture.json')
            assert set(partition['residualOverlapSquareMetres'])==set(paving.REPLACEMENTS.values())
            assert all(area<.000015 for area in partition['residualOverlapSquareMetres'].values())
        reports.append((key,location.relative_to(ROOT).as_posix(),module.COLLECTION))
        audits[key]=audit
    return reports,audits


def protected_rooms():
    baseline=read(BASE_PROOF/'building-refinement.json')
    reopened=read(BASE_PROOF/'independent-verification.json')
    assert baseline['sourceModelSha256']==reopened['sourceModelSha256']==sha(BASE)==BASE_SHA
    rooms=baseline['retainedIndependentRooms']+baseline['independentRooms']
    observed=reopened['retainedIndependentRooms'].keys()|reopened['newIndependentRooms'].keys()
    assert len(rooms)==len(observed) and {entry['collection'] for entry in rooms}==observed
    return baseline,rooms


def build():
    reports,audits=accepted_components()
    baseline,rooms=protected_rooms()
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,reports=reports,
              baseline_proof=BASE_PROOF,version=335,
              scope='Partition the Watkins entrance paving, reconstruct the Plaza Café glazed entrance and '
                    'window seating, and add its photographed public room.')
    path=OUTPUT/'building-refinement.json'
    record=read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene'):
        record[key]=baseline[key]
    record['retainedIndependentRooms']=rooms
    record['roomStudy']=audits['CAFE']['space']
    write(path,record)


def verify():
    _,audits=accepted_components()
    _,rooms=protected_rooms()
    modules=[(key,module,module.PROOF_STATUS) for key,module in COMPONENTS]
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,modules,audits,
                             protected_independent_rooms=rooms)
    proof=read(OUTPUT/'independent-verification.json')
    assert proof['roomMembershipsProtected']==62 and proof['roomMembershipsAdded']==1
    assert proof['newIndependentRooms']=={room.COLLECTION:len(audits['CAFE']['addedObjects'])}
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__=='__main__':
    build()

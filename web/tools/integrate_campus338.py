"""Integrate the surveyed Portsmouth Street entry and the two circulation studies."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import refine_portsmouth_entrance338 as entrance
import refine_portsmouth_setts338 as setts
from build_portsmouth_circulation338 import BASE, BASE_SHA, LINK, ROOT, STAIR
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate

BASE_PROOF = BASE.parent/'stage337'
NATIVE = BASE.parent.with_name('v338-verified')
OUTPUT, DESTINATION = NATIVE/'stage338', NATIVE/'LSE_campus_detailed_v338.blend'
COMPONENTS = (
    ('POR',entrance,entrance.PROOF_STATUS),
    ('POR_STAIR',STAIR,STAIR.PROOF_STATUS),
    ('SHF',LINK,LINK.PROOF_STATUS),
    ('SITE',setts,setts.PROOF_STATUS),
)


def reviewed_components():
    reports, audits = [], {}
    for key, component, status in COMPONENTS:
        path = component.OUT/'audit.json'
        audit, proof = read(path), read(component.OUT/'fresh-process-verification.json')
        assert audit['version']==338 and not audit['changedObjects']
        assert audit['building']==('POR' if key=='POR_STAIR' else key)
        assert audit['destinationCollection']==component.COLLECTION
        assert audit['baselineSha256']==proof['baselineSha256']==BASE_SHA
        assert audit['componentSha256']==proof['componentSha256']==sha(ROOT/audit['componentPath'])
        assert proof['freshBlenderProcess'] and proof['status']==status
        assert proof['fit']==audit['fit'] and len(proof['views'])==2
        for relative,digest in (audit['sourceHashes']|proof['views']).items():
            assert sha(ROOT/relative)==digest, relative
        reports.append((key,path.relative_to(ROOT).as_posix(),component.COLLECTION))
        audits[key]=audit
    return reports,audits


def protected_rooms():
    before = read(BASE_PROOF/'building-refinement.json')
    proof = read(BASE_PROOF/'independent-verification.json')
    assert before['sourceModelSha256']==proof['sourceModelSha256']==sha(BASE)==BASE_SHA
    rooms = before['retainedIndependentRooms']+before['independentRooms']
    observed = proof['retainedIndependentRooms'].keys()|proof['newIndependentRooms'].keys()
    assert len(rooms)==len(observed) and {one['collection'] for one in rooms}==observed
    return before,rooms


def build():
    reports,audits = reviewed_components()
    before,rooms = protected_rooms()
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,reports=reports,
              baseline_proof=BASE_PROOF,version=338,
              scope='Surveyed 1 Portsmouth Street door and step, red clay setts, entrance stair '
                    'and third-floor link to Sheffield Street.')
    path = OUTPUT/'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene'):
        record[key]=before[key]
    record['retainedIndependentRooms']=rooms
    record['circulationStudies']=[audits[key]['space'] for key in ('POR_STAIR','SHF')]
    write(path,record)


def verify():
    _,audits = reviewed_components()
    _,rooms = protected_rooms()
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,COMPONENTS,audits,
                             protected_independent_rooms=rooms)
    proof=read(OUTPUT/'independent-verification.json')
    assert (proof['roomMembershipsProtected'],proof['roomMembershipsAdded'])==(64,2)
    assert proof['newIndependentRooms']=={
        module.COLLECTION:len(audits[key]['addedObjects'])
        for key,module in (('POR_STAIR',STAIR),('SHF',LINK))
    }
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']


if __name__=='__main__':
    build()

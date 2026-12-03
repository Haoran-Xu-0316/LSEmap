"""Assemble the verified Houghton, Pethick-Lawrence, St Clement's and Clement's Inn studies."""

from pathlib import Path
from types import SimpleNamespace
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

import build_stc_s08_room318 as room
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_clements_asphalt_apron318 as street
import refine_old_houghton_entry318 as old
import refine_pethick_entrance318 as pethick

BASE = ROOT / 'result/blender/v317-verified/LSE_campus_detailed_v317.blend'
BASE_SHA = '8ad88d34eec219d8848bee30780f89429494ef9a60d2d9636f669b58fceac707'
BASE_PROOF = BASE.parent / 'stage317'
NATIVE = BASE.parent.with_name('v318-verified')
OUTPUT = NATIVE / 'stage318'
DESTINATION = NATIVE / 'LSE_campus_detailed_v318.blend'
COMPONENTS = (
    ('OLD', old, 'passed-old-houghton-entry-reopen'),
    ('PEL', pethick, 'passed-pel-entrance-reopen'),
    ('STC', room, 'passed-independent-native-room'),
    ('SITE', street, 'passed-clements-asphalt-apron-reopen'),
)


def accepted_components():
    reports, audits = [], {}
    for code, module, status in COMPONENTS:
        path = ROOT / 'result/blender' / module.OUT.name / 'audit.json'
        audit = read(path)
        proof = read(path.with_name('fresh-process-verification.json'))
        assert module.BASE_SHA == audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['version'] == 318 and audit['building'] == code and not audit['changedObjects']
        assert audit['destinationCollection'] == module.COLLECTION
        assert proof['status'] == status and proof['freshBlenderProcess']
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and len(proof['views']) >= 2
        for relative, digest in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == digest, relative
        reports.append((code, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[code] = audit
    return reports, audits


def previous_rooms():
    record = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert record['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    rooms = record['retainedIndependentRooms'] + record['independentRooms']
    assert len(rooms) == len({item['collection'] for item in rooms}) == 14
    return record, rooms


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports, baseline_proof=BASE_PROOF,
              version=318, scope="Houghton Street stair and apron, Pethick-Lawrence entrance, STC.S08, and lower Clement's Inn asphalt.")
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene', 'roomStudy'):
        record[key] = previous[key]
    record['retainedIndependentRooms'] = retained
    write(path, record)


def verify_street(audit):
    frame = street.Approach()
    triangles = street.open_area(frame)
    installed, connected = street.verify_fit(frame, triangles, True)
    assert installed == audit['fit']['installedAsphaltProbes'] and connected == audit['fit']['routeProbes']
    return audit['fit']


def verify():
    _, audits = accepted_components()
    _, retained = previous_rooms()
    verifiers = {'STC': lambda: room.geometry_proof(audits['STC']['seats']),
                 'SITE': lambda: verify_street(audits['SITE'])}
    components = [(code, SimpleNamespace(verify_fit=verifiers[code]), status) if code in verifiers
                  else (code, module, status) for code, module, status in COMPONENTS]
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, components, audits,
                             protected_independent_rooms=retained,
                             expected_images=(audits['PEL']['fit']['image'],))
    proof = read(OUTPUT / 'independent-verification.json')
    assert proof['roomMembershipsProtected'] == 47 and proof['roomMembershipsAdded'] == 1
    assert proof['newIndependentRooms'] == {room.COLLECTION: len(audits['STC']['addedObjects'])}
    assert proof['addedImages'] == 1 and not proof['linkedPublicInteriors']


if __name__ == '__main__':
    build()

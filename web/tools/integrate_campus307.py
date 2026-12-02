"""Integrate the photo-verified Parish Hall roof and Pankhurst frontage."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate
import refine_parish_dormer_flashings307 as flashings
import refine_parish_dormer_gables307 as gables
import refine_parish_dormer_tiles307 as tiles
import refine_pankhurst_return307 as glazing


BASE = ROOT / 'result/blender/v306-verified/LSE_campus_detailed_v306.blend'
BASE_SHA = '6633079ffe6747c4cccd0ab5b51d3faeeeb067586a7e3f80396cd5ab09b1a4f0'
BASE_PROOF = BASE.parent / 'stage306'
NATIVE = BASE.parent.parent / 'v307-verified'
OUTPUT = NATIVE / 'stage307'
DESTINATION = NATIVE / 'LSE_campus_detailed_v307.blend'
COMPONENTS = (('PAR-tiles', tiles, None), ('PAR-gables', gables, None),
              ('PAR-flashings', flashings, None), ('PAN', glazing, None))


def accepted_components():
    audits, reports = {}, []
    for scope, module, _ in COMPONENTS:
        path = module.OUT / 'audit.json'
        audit = read(path)
        proof = read(module.OUT / 'fresh-process-verification.json')
        assert audit['version'] == 307 and audit['building'] == scope.split('-')[0]
        assert audit['destinationCollection'] == module.COLLECTION and not audit['changedObjects']
        assert proof['status'].startswith('passed-') and proof['freshBlenderProcess']
        assert audit['baselineSha256'] == proof['baselineSha256'] == BASE_SHA
        assert audit['componentSha256'] == proof['componentSha256'] == sha(ROOT / audit['componentPath'])
        assert audit['fit'] == proof['fit'] and proof['views']
        for relative, checksum in (audit['sourceHashes'] | proof['views']).items():
            assert sha(ROOT / relative) == checksum, relative
        reports.append((scope, str(path.relative_to(ROOT)), module.COLLECTION))
        audits[scope] = audit

    combined = read(gables.OUT / 'combined-preview.json')
    assert combined['componentHashes'] == [audits[key]['componentSha256'] for key in ('PAR-tiles', 'PAR-gables')]
    assert sha(ROOT / combined['file']) == combined['sha256']
    return reports, audits


def previous_rooms():
    previous = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert previous['sourceModelSha256'] == proof['sourceModelSha256'] == sha(BASE) == BASE_SHA
    retained = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert len(retained) == len({item['collection'] for item in retained}) == 6
    return previous, retained


def build():
    reports, _ = accepted_components()
    previous, retained = previous_rooms()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, reports=reports,
              baseline_proof=BASE_PROOF, version=307,
              scope='Photographed Sheffield Street dormer roofs and the automatic-door-side Pankhurst storefront return.')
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
    assert proof['roomMembershipsProtected'] == 39 and proof['roomMembershipsAdded'] == 0
    assert not proof['newIndependentRooms']


if __name__ == '__main__':
    build()

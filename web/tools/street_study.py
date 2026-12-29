"""Build additive street details on a verified campus and check them after reopening."""

from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

import bpy

from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class StreetStudy:
    version: int
    baseline_sha: str
    scope: str
    sources: dict
    references: dict
    collections: dict
    folders: dict
    component: Callable
    fit: Callable
    replacements: dict = field(default_factory=dict)

    def __post_init__(self):
        assert self.collections and self.collections.keys() == self.folders.keys()
        assert len(set(self.folders.values())) == len(self.folders)

    @property
    def base(self):
        v = self.version - 1
        return ROOT / f'result/blender/v{v}-verified/LSE_campus_detailed_v{v}.blend'

    @property
    def prior(self):
        return self.base.parent / f'stage{self.version - 1}'

    @property
    def destination(self):
        v = self.version
        return ROOT / f'result/blender/v{v}-verified/LSE_campus_detailed_v{v}.blend'

    @property
    def output(self):
        return self.destination.parent / f'stage{self.version}'

    def audit(self, code):
        return self.output / self.folders[code] / 'audit.json'

    def baseline(self):
        prior = read(self.prior / 'building-refinement.json')
        proof = read(self.prior / 'independent-verification.json')
        assert proof['freshBlenderProcess'] and proof['completeCampusSavedAndReopened']
        assert sha(self.base) == self.baseline_sha == prior['sourceModelSha256'] == proof['sourceModelSha256']
        assert proof['roomMembershipsProtected'] == 65
        for path, digest in self.references.items():
            assert sha(ROOT / 'data/collections' / path) == digest, path
        return prior

    def build(self):
        prior = self.baseline()
        assert not self.destination.exists()
        bpy.ops.wm.open_mainfile(filepath=str(self.base), load_ui=False)
        update_scene()
        reports = []
        for code, collection in self.collections.items():
            objects = self.component(code)
            update_scene()
            path = self.audit(code)
            native = path.with_name('component.blend')
            native.parent.mkdir(parents=True, exist_ok=True)
            replaced = {obj.name: self.replacements[obj.name] for obj in objects if obj.name in self.replacements}
            bindings = {}
            for name, old in replaced.items():
                original = bpy.data.objects[old]
                obj = bpy.data.objects[name]
                assert obj.get('originalObject') == old and list(obj.data.materials) == list(original.data.materials)
                bindings[name] = [mat.name for mat in original.data.materials]

            # The importer reattaches the accepted materials by name. Omit their packed images
            # from the component so no second copy of the artwork enters the native file.
            try:
                for name, slots in bindings.items():
                    for i in range(len(slots)):
                        bpy.data.objects[name].data.materials[i] = None
                bpy.data.libraries.write(str(native), set(objects), compress=True, fake_user=True)
            finally:
                for name, slots in bindings.items():
                    for i, material in enumerate(slots):
                        bpy.data.objects[name].data.materials[i] = bpy.data.materials[material]
            added = {obj.name: object_fingerprint(obj) for obj in objects}
            finishes = {mat.name: material_fingerprint(mat) for obj in objects if obj.name not in bindings
                        for mat in obj.data.materials}
            write(path, {
                'version': self.version, 'building': code, 'destinationCollection': collection,
                'baselineSha256': self.baseline_sha, 'componentPath': native.relative_to(ROOT).as_posix(),
                'componentSha256': sha(native), 'archivedObjects': list(replaced.values()), 'addedObjects': list(added),
                'replacementMaterialBindings': bindings,
                'changedObjects': [], 'addedFingerprints': added, 'newMaterialGraphs': finishes,
                'sourceHashes': self.references, 'sources': self.sources, 'scope': self.scope, 'fit': self.fit(code),
            })
            reports.append((code, path.relative_to(ROOT).as_posix(), collection))
        assert set(self.replacements).issubset({name for code in self.collections
                                              for name in read(self.audit(code))['addedObjects']})
        integrate(base=self.base, destination=self.destination, proof=self.output, baseline_proof=self.prior,
                  reports=reports, version=self.version, scope=self.scope)
        path = self.output / 'building-refinement.json'
        record = read(path)
        for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene', 'retainedIndependentRooms'):
            record[key] = prior[key]
        write(path, record)

    def verify(self):
        prior = self.baseline()
        audits = {code: read(self.audit(code)) for code in self.collections}
        components = []
        for code, audit in audits.items():
            assert (audit['baselineSha256'], audit['version']) == (self.baseline_sha, self.version)
            assert audit['sourceHashes'] == self.references and audit['sources'] == self.sources
            assert audit['componentSha256'] == sha(ROOT / audit['componentPath'])
            components.append((code, SimpleNamespace(verify_fit=partial(self.fit, code)), None))
        verify_model_integration(self.base, self.baseline_sha, self.destination, self.output, components, audits,
                                 protected_independent_rooms=prior['retainedIndependentRooms'])

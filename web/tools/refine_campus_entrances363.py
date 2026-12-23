"""Fit the Watkins approach and inner doors, Lincoln's Inn Fields reveals and Sheffield Street gallery."""
from math import atan2, cos, sin
from pathlib import Path
from typing import NamedTuple
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
from public_interior_objects import public_interior_objects
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v362-verified/LSE_campus_detailed_v362.blend'
BASE_SHA = 'a1bcab4b33ae241f7f0d9f6a798c54a24a666598b910a19da7b52d687651dc2b'
PRIOR = BASE.parent / 'stage362'
MODEL = BASE.parent.with_name('v363-verified') / 'LSE_campus_detailed_v363.blend'
STAGE = MODEL.parent / 'stage363'
SCOPE = 'LRB plaza approach and double entrance, CKK entrance lighting and recessed windows, SAW street gallery'
UP = Vector((0, 0, 1))


class Frontage(RoomGeometry):
    """Coordinates in metres from the existing door plane, positive into the building."""
    archive = ()
    public_study = None
    handedness = 1

    def __init__(self, edition=363):
        self.u = Vector((*self.axis, 0)).normalized()
        self.v = UP.cross(self.u) * self.handedness
        self.origin = Vector((*self.center, 0))
        self.angle = atan2(self.u.y, self.u.x)
        self.prefix = f'{self.code}{edition}_'
        self.collection = bpy.data.collections[self.code + '_EXTERIOR']
        self.batches, self.solid_proof, self.materials = {}, {}, {}

    def point(self, x, depth, z):
        return self.origin + self.u*x + self.v*depth + UP*z

    def finish_material(self, name, rgb, roughness=.68, metal=0, light=0):
        mat = bpy.data.materials.new(self.prefix + name)
        mat.use_nodes = True
        mat.diffuse_color = (*rgb, 1)
        inputs = mat.node_tree.nodes['Principled BSDF'].inputs
        inputs['Base Color'].default_value = mat.diffuse_color
        inputs['Metallic'].default_value = metal
        inputs['Roughness'].default_value = roughness
        if light:
            mat['webEmission'] = True
            inputs['Emission Color'].default_value = mat.diffuse_color
            inputs['Emission Strength'].default_value = light
        self.materials[name] = mat

    def panel(self, key, left, right, front, back, bottom, top):
        assert left < right and front < back and bottom < top
        center = self.point((left+right)/2, (front+back)/2, (bottom+top)/2)
        self.box(key, key, center, (right-left, back-front, top-bottom), self.angle)

    def distance(self, family, x, depth, z, direction):
        obj = bpy.data.objects[self.prefix + family]
        tree = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
        hit = tree.ray_cast(self.point(x, depth, z), direction, 12)[3]
        assert hit is not None, (family, x, depth, z)
        return round(hit, 4)


class Watkins(Frontage):
    code = 'LRB'
    center = (33.906588, 8.892192)
    axis = (.761272, -.648433)
    archive = ('LRB258_source_SW_paving',)
    evidence = {
        'data/collections/campus-photo-evidence-2026/lrb-entrance-streetscape-2026-09.jpg':
            'https://www.flickr.com/photos/199177136@N04/55587234361/',
        'data/collections/plaza-environment231/official-strategy-existing-watkins.png':
            'https://info.lse.ac.uk/current-students/estates-division/facilities-guide/social-and-green-space',
        'result/blender/lrb-watkins291/reference-entrance-mche-lee.jpg':
            'https://unsplash.com/photos/lse-library-entrance-with-glass-doors-3WV1exEnfck',
    }
    references = ['https://www.accessable.co.uk/london-school-of-economics/access-guides/lionel-robbins-building']
    limits = ('AccessAble describes slight slopes, a central automatic door between two manual pairs and '
              'an inner pair with a 1.80 m clear opening. The approach gradient, lobby depth, side lights, '
              'threshold details and shrubs are estimates. No access certification or route guidance.')

    def approach(self):
        # Continue the plaza from z=.050 to the gallery at .332. The side slopes
        # stop before the picnic bench at x=-3.39 and the island at depth=-7.50.
        for d0, d1, z0, z1 in [(-7.30, -1.40, .053, .332), (-1.40, .04, .332, .332)]:
            for left, right, height in [(-3.30, -2.75, (0, 1)), (-2.75, 2.75, (1, 1)),
                                         (2.75, 5.25, (1, 0))]:
                vertices = [self.point(x, d, .025 if not top else .053 + factor*(z-.053))
                            for top in (False, True)
                            for d, z in [(d0,z0), (d1,z1)]
                            for x, factor in zip((left,right), height)]
                faces = [(0,2,3,1), (4,5,7,6), (0,1,5,4), (1,3,7,5),
                         (3,2,6,7), (2,0,4,6)]
                self.add('approach', 'approach', vertices, faces)

    def build(self):
        self.materials = {
            'approach':bpy.data.materials['SITE172_SITE_V47_slab_2_Watkins.001'],
            'frame':bpy.data.materials['LRB196_FINISH_LRB_NEXT_LRB_V35_graphite_frames'],
            'steel':bpy.data.materials['ATRIA_aluminium'],
        }
        self.finish_material('glass', (.40,.45,.46), .13)
        pane = self.materials['glass']
        pane.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value = .97
        pane['webOpacity'] = .23
        pane['webClosedGlazing'] = True
        self.finish_material('ribbed_mat', (.047, .052, .051), .86)
        self.finish_material('reveal', (.132, .115, .091))
        self.finish_material('downlight', (.98,.85,.62), light=1.9)
        self.finish_material('foliage', (.055,.145,.048), .9)
        self.approach()
        self.panel('ribbed_mat', -2.61, 2.61, -.02, 2.94, .330, .342)
        self.panel('steel', -2.65, 2.65, -.223, -.172, .328, .344)
        self.panel('steel', -2.62, 2.62, 2.94, 2.99, .330, .342)
        # Five retained front leaves and canopy. A separate pair of glazed leaves
        # sits 2.65 m behind them. Narrow returns and a soffit shade the vestibule.
        for x in (-2.65, 2.65):
            self.panel('reveal', x-.028, x+.028, .03, 2.81, .333, 3.18)
        self.panel('reveal', -2.68, 2.68, .03, 2.81, 3.18, 3.24)
        for x in (-1.72, 0, 1.72):
            self.panel('downlight', x-.074, x+.074, 1.22, 1.37, 3.16, 3.18)
        self.panel('frame', -2.63, 2.63, 2.58, 2.71, 2.60, 2.76)
        for x in (-2.60,-1.77,-.94,0,.94,1.77,2.60):
            width = .04 if abs(x) == .94 else .028
            self.panel('frame', x-width, x+width, 2.59, 2.70, .342, 2.60)
        for lo, hi in [(-2.572,-1.798),(-1.742,-.98),(-.90,-.028),
                       (.028,.90),(.98,1.742),(1.798,2.572)]:
            self.panel('frame',lo,hi,2.60,2.69,.342,.445)
            self.panel('frame',lo,hi,2.60,2.69,2.53,2.6)
            self.panel('glass',lo,hi,2.64,2.65,.445,2.53)
        for x in (-.13,.13):
            self.panel('steel',x-.014,x+.014,2.518,2.554,1.08,1.98)
            for z in (1.10,1.94):
                self.panel('steel',x-.014,x+.014,2.554,2.64,z,z+.023)
        self.panel('glass',-2.61,2.61,2.64,2.65,2.76,3.18)
        # Recessed planters either side of the doors, outside the sightline.
        for x in (-3.01,3.01):
            self.panel('frame',x-.22,x+.22,-.73,-.29,.051,.92)
            for j in range(13):
                # Overlapping faceted bunches form a single clipped shrub.
                t = j*2.4
                radius = .14 + .05*cos(2*t)
                p = self.point(x+.145*cos(t),-.51+.145*sin(t),1.02+.027*j)
                ring = [p+radius*(cos(k*1.5708)*self.u + sin(k*1.5708)*self.v) for k in range(4)]
                faces = [(i,(i+1)%4,4) for i in range(4)] + [((i+1)%4,i,5) for i in range(4)]
                self.add('foliage','foliage',ring+[p+.23*UP, p-.21*UP], faces)
        return self.finish()

    def verify_fit(self):
        assert bpy.data.objects[self.archive[0]].hide_render
        assert all(not bpy.data.objects['LRB291_Watkins_'+part].hide_render for part in (
            'doors_mullions_and_canopy','five_leaves_and_transom_glazing','Library_lettering'))
        for x in (-2.50, 0, 2.50):
            levels = [round(1-self.distance('approach',x,-7.29+i*.1,1,-UP),4) for i in range(73)]
            assert .052 < levels[0] < .055 and levels[-1] == .332
            assert all(-.0001 <= b-a <= .005 for a,b in zip(levels,levels[1:])), levels
        for x in (-.52,.52):
            assert self.distance('glass',x,.05,1.57,self.v) == 2.59
        return dict(surfaceHeightRange=[levels[0],levels[-1]],approachSamples=219,
                    innerGlazingDepth=2.64,retainedOuterLeaves=5,innerDoorOpening=1.80)


class LincolnFields(Frontage):
    code = 'CKK'
    center = (-89.351227, 86.101181)
    axis = (-.374607, .927184)
    evidence = {
        'data/collections/ckk-entrance-finish316/handbook-2026-ckk-entry.png':
            'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=17',
        'data/collections/campus-photo-evidence-2026/ckk-lincolns-inn-fields-2026-09-18-2846554239-preview.jpg':
            'https://www.shutterstock.com/image-photo/london-uk-sep-18-2026-entrance-2846554239',
    }
    references = []
    limits = ('The September photograph shows the side lights with their blinds raised. '
              'Roll positions, bronze returns and the depth of the inner door surround are illustrative.')

    def build(self):
        self.materials['metal'] = bpy.data.materials['CKK_V33_entry_bronze']
        self.finish_material('linen', (.39,.421,.366), .91)
        self.finish_material('oak', (.234,.144,.075), .55)
        self.finish_material('reveal', (.093,.081,.059), .82)
        self.finish_material('light', (.99,.87,.60), light=1.24)
        for x,hem in [(-3.5,7.69), (3.5,7.34)]:
            self.panel('linen',x-.79,x+.79,.132,.151,hem,7.996)
            self.panel('metal',x-.798,x+.798,.128,.158,hem-.022,hem)
            for z0,z1 in [(.61,3.31), (5.31,7.99)]:
                for edge in (-.777,.777):
                    self.panel('reveal', x+edge-.018,x+edge+.018,.08,.78,z0,z1)
                self.panel('oak',x-.797,x+.797,.13,.79,z0,z0+.062)
                # Keep the existing wall and light fittings just behind the return.
                self.panel('reveal',x-.746,x+.746,.784,.795,z0+.063,z1)
        self.panel('reveal',-1.04,1.04,2.028,2.046,.61,4.14)
        for x in (-.972,.972):
            self.panel('oak',x-.063,x+.063,.19,2.025,.63,4.14)
        self.panel('oak',-.908,.908,1.834,2.02,3.058,3.245)
        for x in (-.86,0,.86):
            self.panel('metal',x-.025,x+.025,1.856,1.957,.64,3.05)
        self.panel('metal',-.88,.88,1.861,1.95,.67,.781)
        self.panel('light',-.58,.58,1.93,1.99,3.72,3.755)
        for x in (-.51,.51):
            self.panel('light',x-.051,x+.051,1.968,1.986,2.82,2.858)
        return self.finish()

    def verify_fit(self):
        left = self.distance('linen',-3.5,0,7.82,self.v)
        right = self.distance('linen',3.5,0,7.57,self.v)
        assert (left,right) == (.132,.132)
        assert self.distance('reveal',.38,0,1.60,self.v) == 2.028
        return dict(upperHem=[7.69,7.34], blindSetback=left, innerRecess=2.028)


class Sheffield(Frontage):
    code = 'SAW'
    center = (-59.969971,9.372615)
    axis = (-.724543,-.689230)
    handedness = -1
    evidence = {
        'data/collections/saw-entrance-2026/sheffield-entrance.jpg':
            'https://www.accessable.co.uk/london-school-of-economics/access-guides/route-plan-5-sir-arthur-lewis-building-to-the-saw-swee-hock-centre',
        'data/collections/saw-entrance-2026/lse-campus-tour.webp':
            'https://www.lse.ac.uk/alumni-friends-and-partners/news/global-alumni-board-on-campus-for-memorable-final-meeting',
    }
    references = ['https://gemjoinery.ie/projects/lse-saw-swee-hock-student-centre/']
    limits = ('The upper line follows the existing 3.45 m mezzanine. The visible rail, '
              'shaded soffit and lighting rhythm are estimates from outside the glazing.')

    def build(self):
        self.materials['timber'] = bpy.data.materials['SAW_V82_jatoba']
        self.materials['steel'] = bpy.data.materials['ATRIA_aluminium']
        self.finish_material('soffit',(.111,.098,.086),.85)
        self.finish_material('linear',(.94,.86,.68),light=1.18)
        self.panel('soffit',-8.35,-.77,.61,3.16,3.398,3.441)
        self.panel('timber',-8.35,-.77,.56,.61,3.286,3.447)
        self.panel('steel',-8.30,-.88,.671,.718,4.444,4.479)
        self.panel('steel',-8.30,-.88,.679,.71,3.56,3.595)
        for i in range(11):
            x = -8.27+.734*i
            self.panel('steel',x-.014,x+.014,.674,.717,3.449,4.446)
        for x in (-7.42,-5.94,-3.25,-1.81):
            self.panel('linear',x-.341,x+.341,1.867,1.93,3.369,3.397)
        # Low rails behind the side lights. Leave the open leaf and lobby path clear.
        for start,end in ((-8.15,-5.79),(-3.40,-1.02)):
            self.panel('timber',start,end,1.41,1.73,.812,.869)
            for x in (start+.11,end-.11):
                self.panel('steel',x-.026,x+.026,1.53,1.61,.005,.812)
        return self.finish()

    def verify_fit(self):
        assert self.distance('timber',-6.6,0,.84,self.v) == 1.41
        assert self.distance('steel',-2.48,0,4.46,self.v) == .671
        assert not bpy.data.objects['SAW359_glass'].hide_render
        return dict(edgeHeight=3.447,railHeight=4.479,openLeafRetained=True)


FRONTS = (Watkins, LincolnFields, Sheffield)

class EntranceEdition(NamedTuple):
    number: int
    base: Path
    base_sha: str
    prior: Path
    model: Path
    stage: Path
    scope: str
    fronts: tuple


EDITION = EntranceEdition(363, BASE, BASE_SHA, PRIOR, MODEL, STAGE, SCOPE, FRONTS)


def triangles(obj):
    if obj.type == 'MESH':
        return len(obj.data.loop_triangles)
    assert obj.type == 'FONT'
    try:
        return len(obj.to_mesh().loop_triangles)
    finally:
        obj.to_mesh_clear()


def assemble(front, edition=EDITION):
    before = set(bpy.data.materials.keys())
    added = front.build()
    removed_count = sum(triangles(bpy.data.objects[name]) for name in front.archive)
    for name in front.archive:
        obj = bpy.data.objects[name]
        assert not obj.hide_render and obj.name in front.collection.objects
        obj.hide_render = True
        set_layer_hidden(obj,True)
    update_scene()
    fit = front.verify_fit()
    added_count = sum(triangles(o) for o in added)
    # A retained section is compared face by face against its archived source.
    # Only the new fittings consume the geometry budget.
    retained = fit.get('retainedTriangles', 0)
    # Rebuilt profiles have different geometry. Check each one against its own
    # retired mesh before charging the remaining fittings to the addition limit.
    reduced = fit.get('lighterReplacements', {})
    assert len(set(reduced.values())) == len(reduced)
    profiles = 0
    for current, previous in reduced.items():
        assert previous in front.archive and bpy.data.objects[current] in added
        count = triangles(bpy.data.objects[current])
        assert 0 < count < triangles(bpy.data.objects[previous])
        profiles += count
    assert 0 <= retained <= retained + profiles <= removed_count
    assert 0 < added_count - retained - profiles < 1800
    folder = edition.stage/front.code.lower()
    folder.mkdir(exist_ok=True,parents=True)
    part = folder/'component.blend'
    bpy.data.libraries.write(str(part),set(added),fake_user=True,compress=True)
    audit = folder/'audit.json'
    materials = {mat for obj in added for mat in obj.data.materials}
    write(audit, dict(
        version=edition.number, building=front.code, destinationCollection=front.collection.name, baselineSha256=edition.base_sha,
        componentPath=part.relative_to(ROOT).as_posix(),componentSha256=sha(part),
        addedObjects=[obj.name for obj in added],archivedObjects=list(front.archive),changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in added},
        replacementFontBindings={obj.name:{role:getattr(obj.data, role).name for role in
                                 ('font','font_bold','font_italic','font_bold_italic')}
                                 for obj in added if obj.type == 'FONT'},
        replacementMaterialBindings={obj.name:list(obj.data.materials.keys()) for obj in added},
        reusedMaterialGraphs={m.name:material_fingerprint(m) for m in materials if m.name in before},
        newMaterialGraphs={m.name:material_fingerprint(m) for m in materials if m.name not in before},
        sourceHashes={p:sha(ROOT/p) for p in front.evidence},
        sourceUrls=[*front.evidence.values(),*front.references], scope=edition.scope, fit=fit,
        netTriangles=added_count-removed_count,limitations=front.limits))
    print(front.code, fit, added_count-removed_count, flush=True)
    return front.code,audit.relative_to(ROOT).as_posix(),front.collection.name


def build(edition=EDITION):
    assert sha(edition.base)==edition.base_sha and not edition.model.exists()
    bpy.ops.wm.open_mainfile(filepath=str(edition.base),load_ui=False)
    update_scene()
    # Replacements for a shared door must remain visible from both sides.
    # Independent room collections never acquire the street components.
    shared = {cls.code:cls.public_study for cls in edition.fronts if cls.public_study}
    reports = [assemble(cls(edition.number), edition) for cls in edition.fronts]
    integrate(base=edition.base,destination=edition.model,proof=edition.stage,baseline_proof=edition.prior,
              reports=reports,shared_public_studies=shared,version=edition.number,scope=edition.scope)
    previous = read(edition.prior/'building-refinement.json')
    current = read(edition.stage/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key] = previous[key]
    write(edition.stage/'building-refinement.json',current)


def verify(edition=EDITION, *, expected_images=()):
    audits = {}
    for cls in edition.fronts:
        audit = read(edition.stage/cls.code.lower()/'audit.json')
        assert audit['sourceHashes']=={p:sha(ROOT/p) for p in cls.evidence}
        assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
        audits[cls.code] = audit
    prior = read(edition.prior/'building-refinement.json')
    # Factories cannot bind a collection from a previous open Blender file.
    from types import SimpleNamespace
    checks = [(cls.code, SimpleNamespace(verify_fit=lambda cls=cls:cls(edition.number).verify_fit()), None) for cls in edition.fronts]
    verify_model_integration(edition.base,edition.base_sha,edition.model,edition.stage,checks,audits,
                             protected_independent_rooms=prior['retainedIndependentRooms'],
                             expected_images=expected_images)
    for cls in edition.fronts:
        if cls.public_study:
            study = bpy.data.collections[cls.public_study]
            assert all(n in study.all_objects and not bpy.data.objects[n].hide_render
                       for n in audits[cls.code]['addedObjects'])
    result = read(edition.stage/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED', sha(edition.model),flush=True)


if __name__ == '__main__':
    build()

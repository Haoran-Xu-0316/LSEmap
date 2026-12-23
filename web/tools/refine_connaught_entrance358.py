"""Connaught House on Aldwych, registered to its existing bronze and granite portal.

The photos establish open panelled leaves, a dark threshold, the notice on
the left pier and the short view through the glazed inner doors. The recess
depth beyond the inner doors and its finishes are visual estimates.
"""
from math import atan2
from pathlib import Path
from types import SimpleNamespace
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

BASE = ROOT/'result/blender/v357-verified/LSE_campus_detailed_v357.blend'
BASE_SHA = 'df742f5f930058ba7416b55ebf2804d8568ce410873ec4f2fb49cef560951dcb'
PRIOR = BASE.parent/'stage357'
MODEL = BASE.parent.with_name('v358-verified')/'LSE_campus_detailed_v358.blend'
STAGE = MODEL.parent/'stage358'
BOOK = ROOT/'data/collections/cowdray333/property-handbook-2026.pdf'
ENTRY = ROOT/'data/建筑图片/CON_Connaught House/01_建筑实拍/exteriors_lse_estate_005.jpg'
SOURCES = ['https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=20',
           'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate']
SCOPE = 'Aldwych entrance, open panelled doors, fanlight trim and bounded view through the inner doors.'
OWNER = 'CON_EXTERIOR'
ARCHIVE = ['CON_D4_entry_access_panel','CON_D4_entry_notice']

# Local right and outward axes of the retained cut stone, in Blender metres.
O=Vector((-16.17835807800293,-130.22201538085938,0))
U=Vector((.9859890937805176,.16680996119976044,0))
V=Vector((.16680996119976044,-.9859890937805176,0))
UP=Vector((0,0,1))


def world(x, depth, height):
    return O + x*U + depth*V + height*UP


class Entrance(RoomGeometry):
    def __init__(self):
        self.collection = bpy.data.collections[OWNER]
        self.prefix = 'CON358_'
        self.batches = {}
        self.solid_proof = {}
        self.angle = atan2(U.y, U.x)
        self.materials = {key:bpy.data.materials[name] for key,name in {
            'wood':'GIV304_RETREAT_bar_wood', 'bronze':'CON_V68_bronze',
            'metal':'CKK291_satin_bronze', 'granite':'CON208_neutral_gray_granite',
            'mat':'PAN201_R226_cushion', 'border':'PAN201_R226_darkframe',
            'plaster':'CON_NEXT_CON_V68_wall', 'lamp':'CON_V68_light',
            'red':'OLD174_foyer_red', 'ivory':'PAN201_R226_boardwhite',
        }.items()}

    def panel(self, key, left, right, back, front, base, head):
        assert left < right and back < front and base < head
        center = world((left+right)/2, (back+front)/2, (base+head)/2)
        self.box(key, key, center, (right-left,front-back,head-base),self.angle)

    def leaves(self):
        # The leaves open out against the reveals on either side. Rail and
        # stile edges are solid profiles, leaving the panel field recessed.
        for s in (-1,1):
            def side(key, a,b, *extents):
                self.panel(key, *sorted((s*a,s*b)), *extents)
            side('wood', .932,.966, -.085,.823, .146,3.024)
            for a,b in [(-.085,.009),(.729,.823)]:
                side('wood', .909,.932, a,b, .146,3.024)
            for z0,z1 in [(.146,.32),(.976,1.109),(2.875,3.024)]:
                side('wood', .909,.932, .009,.729, z0,z1)
            for z0,z1 in [(.32,.976),(1.109,2.875)]:
                for a,b in [(.009,.036),(.702,.729)]:
                    side('wood', .919,.932, a,b, z0,z1)
                for z in (z0,z1-.027):
                    side('wood', .919,.932, .036,.702, z,z+.027)
                side('wood', .926,.932, .072,.666, z0+.063,z1-.063)
            for z in (.36,1.5,2.61):
                self.tube('metal','metal',world(s*.967,-.097,z),world(s*.967,-.097,z+.15),.014)
            side('metal',.896,.909,.74,.799,1.019,1.286)
            side('bronze',.921,.971,-.175,-.111,.128,3.08)
            side('wood',.891,.972,-.18,-.082,3.081,3.704)
        for z0,z1 in [(3.081,3.155),(3.625,3.704)]:
            self.panel('wood',-.891,.891,-.18,-.082,z0,z1)
        # A backing above the glazed transom, behind the retained heraldry.
        self.panel('border',-.974,.974,-.338,-.18,3.704,3.747)

    def threshold(self):
        self.panel('mat',-.891,.891,-2.631,.159,.1005,.126)
        for d in (-.09,.021,.132):
            self.panel('metal',-.892,.892,d,d+.016,.126,.132)
        for s in (-1,1):
            a,b=sorted((.95*s,.975*s))
            self.panel('border',a,b,-2.658,-.297,.105,.255)
        # Mount the dark directory wholly on the left granite pier. Its
        # information bands suggest the layout without inventing any text.
        self.panel('border',-1.397,-1.126,.50,.529,1.13,1.725)
        self.panel('red',-1.373,-1.303,.529,.534,1.609,1.686)
        self.panel('ivory',-1.375,-1.148,.529,.532,1.156,1.347)
        for z in (1.53,1.487,1.444):
            self.panel('granite',-1.37,-1.207,.529,.533,z,z+.011)

    def recess(self):
        # Bound only the photographed sightline. The separate upper-floor
        # teaching and meeting rooms do not use these street-facing meshes.
        self.panel('mat',-1.045,1.045,-5.24,-3.121,.048,.13)
        self.panel('plaster',-1.15,1.15,-5.34,-5.24,.04,3.08)
        self.panel('plaster',-1.15,1.15,-5.24,-2.906,2.97,3.08)
        for s in (-1,1):
            a,b=sorted((s*1.045,s*1.15))
            self.panel('plaster',a,b,-5.24,-2.891,.04,2.97)
        self.panel('red',-.872,.215,-5.24,-5.204,.135,2.591)
        self.panel('border',.215,.261,-5.24,-5.195,.135,2.591)
        self.panel('lamp',-.452,.452,-4.14,-3.819,2.94,2.97)

    def assemble(self):
        self.leaves()
        self.threshold()
        self.recess()
        return self.finish()

def verify_fit():
    bpy.context.view_layer.update()
    group = bpy.data.collections[OWNER]
    active = [obj for obj in group.objects if not obj.hide_render]
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    for name in ['CON208_neutral_gray_entrance_granite','CON_V19_HIST_shield_relief_gold',
                 'CON_D5_vestibule68_tactile','CON_EXTERIOR180_inner_door_glass']:
        assert name in group.objects and not group.objects[name].hide_render
    deps = bpy.context.evaluated_depsgraph_get()
    trees = {obj.name:BVHTree.FromObject(obj,deps) for obj in active if obj.type in {'MESH','FONT'}}
    inverse = {n:bpy.data.objects[n].matrix_world.inverted() for n in trees}
    probes = []

    def first(position, direction, limit, suffix):
        hits = []
        for n, tree in trees.items():
            o = inverse[n]
            _,_,_,distance = tree.ray_cast(o @ position,o.to_3x3() @ direction,limit)
            if distance is not None:
                hits.append((distance,n))
        hit = min(hits, default=(0,'missing'))
        assert hit[1].endswith(suffix),(tuple(position),suffix,hit)
        probes.append(hit[1])
        return hit[0]

    for s in (-1,1):
        for z in (.23, .6, 1.2, 2.85):
            d = first(world(0,.39,z),s*U,1.2,'358_wood')
            assert .904 < d < .937
        for z in (.50, 1.75, 2.62):
            d = first(world(s*.55,1,z),-V,4,'inner_door_glass')
            assert abs(d-3.757)<.005
        first(world(s*.36,1,3.41),-V,1.3,'fanlight_glass')
        first(world(s*1.25,1,2.4),-V,1,'entrance_granite')
        first(world(s*.36,-1.37,1.62),-UP,1.6,'358_mat')
        first(world(s*.36,-4.34,1.62),-UP,1.6,'358_mat')
    first(world(-1.24,1,1.62),-V,1,'358_border')
    first(world(-.43,-2.99,1.2),-V,3,'358_red')
    first(world(.54,-2.99,1.2),-V,3,'358_plaster')
    first(world(.22,-3.98,1.62),UP,1.8,'358_lamp')
    first(world(0,1,3.375),-V,1.3,'shield_relief_gold')
    return {'portalChecks':len(probes),'hits':sorted(set(probes)),
            'innerDoorPlane':-2.757,'modelledSightlineEnd':-5.24,'leaves':2}


def sources():
    return {p.relative_to(ROOT).as_posix():sha(p) for p in (Path(__file__).resolve(),BOOK,ENTRY)}


def triangle_count(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    total = 0
    for obj in objects:
        evaluated = obj.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        total += len(mesh.loop_triangles)
        evaluated.to_mesh_clear()
    return total


def build():
    assert sha(BASE)==BASE_SHA and not MODEL.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    folder = STAGE/'con'
    folder.mkdir(parents=True, exist_ok=True)
    component = folder/'component.blend'
    old = [bpy.data.objects[n] for n in ARCHIVE]
    old_triangles = triangle_count(old)
    additions = Entrance().assemble()
    for obj in additions:
        obj['buildingCode']='CON'
        obj['scope']=SCOPE
    for obj in old:
        assert not obj.hide_render
        obj.hide_render=True
        set_layer_hidden(obj,True)
    fit = verify_fit()
    delta = triangle_count(additions)-old_triangles
    print('Entrance probes',fit,'Net triangles',delta,flush=True)
    assert delta < 1150,delta
    bpy.data.libraries.write(str(component),set(additions),fake_user=True,compress=True)
    bindings = {obj.name:list(obj.data.materials.keys()) for obj in additions}
    fonts = {obj.name:{r:getattr(obj.data,r).name for r in ('font','font_bold','font_italic','font_bold_italic')}
             for obj in additions if obj.type=='FONT'}
    write(folder/'audit.json',dict(
        version=358,building='CON',destinationCollection=OWNER,baselineSha256=BASE_SHA,
        componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
        addedObjects=list(bindings),archivedObjects=ARCHIVE,changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
        replacementMaterialBindings=bindings,replacementFontBindings=fonts,
        reusedMaterialGraphs={m.name:material_fingerprint(m) for obj in additions for m in obj.data.materials},
        sourceHashes=sources(),sourceUrls=SOURCES,scope=SCOPE,fit=fit,netTriangles=delta,
        limitations='Estimated finishes and recess behind the two existing panes. '
                    'Street detail only. No inference about the rest of the ground floor.'))
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=[('CON',(folder/'audit.json').relative_to(ROOT).as_posix(),OWNER)],
              version=358,scope=SCOPE)
    previous,current=read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key]=previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audit=read(STAGE/'con/audit.json')
    assert audit['sourceHashes']==sources()
    assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
    prior=read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,
        [('CON',SimpleNamespace(verify_fit=verify_fit),None)],{'CON':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result=read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

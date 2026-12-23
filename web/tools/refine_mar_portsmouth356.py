"""Fit the photographed Marshall letters and window seat to Portsmouth Street.

The existing ground plan supplies the joint between the louvred bays and the
3.93 m eastern return. Model distances below are in metres, increasing to the
west along the windows and out towards the pub. No photo pixels are exported.
"""
from collections import Counter
from math import atan2, cos, sin, tau
from pathlib import Path
from random import Random
from types import SimpleNamespace
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import (
    geometry_policy_name, integrate, object_fingerprint, set_layer_hidden, update_scene,
)
from public_interior_objects import public_interior_objects
from refine_cbg_roof_garden323 import mound
from refine_cow_exterior255 import components, face_records
from refine_mar_portsmouth291 import Frontage, GUIDE
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT/'result/blender/v355-verified/LSE_campus_detailed_v355.blend'
BASE_SHA = 'ad4258423fbed6c76d8ba2257e602524ef31a495e83e69b6b688880cdee3c6d1'
PRIOR = BASE.parent/'stage355'
MODEL = BASE.parent.with_name('v356-verified')/'LSE_campus_detailed_v356.blend'
STAGE = MODEL.parent/'stage356'
PROFILES = ROOT/'web/tools/lse-letter-profiles.json'
PHOTO = ROOT/'data/collections/campus-photo-evidence-2026/mar-george-iv-glazing-2026-09.jpg'
SOURCES = [
    'https://www.lse.ac.uk/all-images/lse-logo-outside-marshall.x8e6fc201.jpg',
    'https://www.lse.ac.uk/all-images/istock-2237539363.x9d921110.jpg',
    'https://www.flickr.com/photos/199177136@N04/55587234571/',
]
SCOPE = ('Portsmouth Street stone return, joined red-and-white letters, '
         'window seat, planted tub and connection to the existing setts.')
PREFIX, OWNER = 'MAR356_', 'MAR_EXTERIOR'
RETURN = {'glass': 6, 'frames': 12, 'sills': 1}
OLD_WINDOW = 'MAR297_retained_other_ground_'
ARCHIVE = [OLD_WINDOW+part for part in RETURN] + [
    f'MAR_V48_LSE_{letter}_{part}' for letter in 'LSE' for part in ('body', 'face')
]
FLOOR, LETTER_RIGHT, LETTER_FRONT = .125, -1.23, 1.045


def return_faces(source, frontage):
    """Only complete islands on the short facet, excluding both adjacent walls."""
    removed = set()
    count = 0
    for part in components(source):
        points = [source.matrix_world @ source.data.vertices[i].co for i in part]
        x, depth, _ = zip(*(frontage.measure(p) for p in points))
        # Two sets of jambs meet at zero. Only the one parallel to the short
        # return has a 110 mm projection normal to its 0.72 degree taper.
        limit = .131 if source.name.endswith('sills') else .0552
        on_plane = max(abs(d + .01255*s) for s,d in zip(x, depth)) < limit
        if min(x) > -3.98 and max(x) < .035 and on_plane:
            removed.update(part)
            count += 1
    assert count == RETURN[source.name.removeprefix(OLD_WINDOW)], (source.name, count)
    faces = {p.index for p in source.data.polygons if p.vertices[0] in removed}
    assert sum(len(source.data.polygons[i].vertices) for i in faces) == sum(
        int(loop.vertex_index in removed) for loop in source.data.loops)
    return removed, faces


def verify_remainder(source, obj, excluded):
    # The older glass sheets have no active UV layer. Check every stored
    # channel, including corner normals, without assuming a UV set exists.
    expected = Counter(rec for i,rec in enumerate(face_records(source)) if i not in excluded)
    assert Counter(face_records(obj)) == expected
    assert list(source.data.materials.keys()) == list(obj.data.materials.keys())
    assert source.data.uv_layers.active_index == obj.data.uv_layers.active_index
    assert source.matrix_world == obj.matrix_world


def retain_windows(frontage, part):
    source = bpy.data.objects[OLD_WINDOW+part]
    indices, faces = return_faces(source, frontage)
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX+'retained_ground_'+part
    obj['originalObject'] = source.name
    obj['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[OWNER].objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in sorted(indices)], context='VERTS')
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    verify_remainder(source, obj, faces)
    return obj


class Street(Frontage):
    """Use positive outward offsets for the external stone and lettering."""
    def world(self, along, depth, height):
        return super().world(along, -depth, height)


class FrontGeometry(RoomGeometry):
    """Use the campus finishes, without constructing unused room materials."""
    def __init__(self, frontage):
        self.f = frontage
        self.collection = bpy.data.collections[OWNER]
        self.prefix = PREFIX
        self.batches, self.solid_proof = {}, {}
        self.angle = atan2(frontage.along.y, frontage.along.x)
        self.materials = {key: bpy.data.materials[name] for key, name in {
            'stone':'MAR314_precast_panels', 'trim':'MAR314_portland_stone',
            'seat':'MAR314_precast_fins', 'reveal':'MAR_V75_concrete',
            'shadow':'MAR349_recess', 'metal':'MAR_D3_metal',
            'white':'MAR_V48_LSE_white_sides', 'red':'MAR_V48_LSE_red_face',
            'paving':'Pale campus paving', 'soil':'MAR349_soil',
            'branch':'MAR349_young_bark', 'green':'MAR349_leaves',
            'deep':'MAR349_leaves_deep', 'tip':'MAR349_leaves_lime',
        }.items()}

    def block(self, family, key, a, b, front, back, z0, z1):
        assert b>a and front>back and z1>z0
        centre = self.f.world((a+b)/2, (front+back)/2, (z0+z1)/2)
        self.box(family, key, centre, (b-a, front-back, z1-z0), self.angle)

    def return_wall(self):
        # The gap between the lighter, staggered panels reveals the darker core.
        self.block('return_core', 'reveal', -3.94, -.015, .142, -.086, FLOOR, 6.99)
        for z0,z1,joint in [(FLOOR,2.73,-2.66),(2.744,5.32,-1.94),(6.40,6.99,-2.68)]:
            for a,b in [(-3.943,joint-.007),(joint+.007,-.01)]:
                self.block('return_panels', 'stone', a,b,.188,.139,z0,z1)
        self.block('return_band', 'trim', -3.943,-.01,.193,.138,5.334,6.386)
        # A stone sill above the seat leaves the dark lower transom visible.
        pitch = self.f.length / 22
        for i in range(6):
            a,b = i*pitch+.007,(i+1)*pitch-.007
            self.block('window_upstand','stone',a,b,.166,.048,FLOOR,.927)
            self.block('sill_edge','metal',a,b,.179,.035,.927,.963)
            self.block('seat_toe','shadow',a+.03,b-.03,.58,.17,FLOOR,.188)
            self.block('seat_blocks','seat',a,b,.659,.166,.188,.617)
            self.block('seat_caps','trim',a,b,.666,.16,.617,.660)

    def letters(self):
        # Use one closed LS silhouette. Eliminate the original double internal
        # wall, duplicate endpoints and gap before E. Keep the red on the front.
        letters = read(PROFILES)['letters']
        curve = letters['S']
        corners = {1,2,163,164,165,166,167,327}
        profile = letters['L'][:3]+[curve[i] for i in sorted(corners | set(range(4,327,4)))]
        outline = [(x,max(z,0)) for x,z in profile] + [(0,0)]
        east = [(x-.258,z) for x,z in letters['E'][:-1]]
        for path in (outline,east):
            points = [(LETTER_RIGHT-.925*x, FLOOR+z) for x,z in path]
            area = sum(x*b-a*z for (x,z),(a,b) in zip(points, points[1:]+points[:1]))
            if area < 0:
                points.reverse()
            # Along x and up z span the inward normal, so the street cap
            # faces out when the final ring winds in the reverse direction.
            n=len(points)
            vertices = [self.f.world(x,d,z) for d in (.415,LETTER_FRONT) for x,z in points]
            faces = [tuple(range(n)),tuple(reversed(range(n,2*n)))]
            faces += [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
            self.add('LSE_letters','white',vertices,faces)

    def paving(self):
        # The terrace and the Portsmouth grout bed have different corners.
        # These paired survey points come from the retained top faces in v355.
        inner = [(-4.1992,1.15182),(-.97861,1.10823),(-.98507,1.78478),
                 (24.36504,2.20141),(27.799,2.15576)]
        outer = [(-4.1992,2.25019),(-3.28046,2.16948),(-3.25569,2.45142),
                 (17.65293,2.1311),(24.36558,2.24141),(27.799,2.19577)]
        boundary = [self.f.world(x,d,0).xy for x,d in inner+outer[::-1]]
        self.prism('stone_apron','paving',boundary,-.051,.174)

    def planting(self):
        # Keep the planted box within the settled part of the footway
        # clear of the retained first tree pool and the visual axis of the sign.
        x,d = 1.62,3.35
        self.block('planter_foot', 'shadow', x-.57,x+.57,d+.57,d-.57,.046,.113)
        self.block('planter', 'metal', x-.652,x+.652,d+.652,d-.652,.113,.854)
        self.block('soil', 'soil', x-.625,x+.625,d+.625,d-.625,.854,.867)
        rng = Random(356)
        def leaves(u,v,z,key,r,h):
            mound(self,key,self.f.world(u,v,z),r,r*.86,h,[rng.uniform(.86,1.11) for _ in range(6)])
        leaves(x,d,.9,'deep',.69,.78)
        for i in range(10):
            angle = tau*i/10
            leaves(x+.463*cos(angle),d+.445*sin(angle),.97+rng.uniform(0,.11),
                   ('green','deep','tip','green')[i%4],.31,.47+rng.uniform(-.04,.17))
        def stem(a,b,r):
            self.tube('stems','branch',self.f.world(*a),self.f.world(*b),r)
        stem((x,d,.867),(x-.08,d,3.38),.027)
        for i in range(7):
            angle = i*2.4
            level = 1.69+.2*i
            spread = .46 if i<5 else .31
            tip = (x+spread*cos(angle),d+spread*sin(angle),level+.53)
            stem((x-.045,d,level),tip,.016)
            leaves(*tip, ('green','tip')[i%2],.235,.43)
        leaves(x-.08,d,3.34,'green',.24,.39)

    def assemble(self):
        self.return_wall()
        self.letters()
        self.paving()
        self.planting()
        objects = self.finish()
        for obj in objects:
            if obj.name.startswith(PREFIX+'return_'):
                obj['publicInteriorComponent'] = True
            if obj.name == PREFIX+'LSE_letters':
                mesh = obj.data
                mesh.materials.append(self.materials['red'])
                for p in mesh.polygons:
                    if p.normal.dot(self.f.outward) > .999:
                        p.material_index = 1
                assert sum(p.material_index for p in mesh.polygons)==2
        return objects


def verify_fit():
    f = Street()
    objects = bpy.data.objects
    for part in RETURN:
        source = objects[OLD_WINDOW+part]
        retained = objects[PREFIX+'retained_ground_'+part]
        _, faces = return_faces(source,f)
        verify_remainder(source, retained, faces)
        assert retained['webGeometrySource']==geometry_policy_name(source)
        assert retained.get('publicInteriorComponent')==source.get('publicInteriorComponent')
    assert all(objects[name].hide_render for name in ARCHIVE)
    hall = next(item for item in read(ROOT/'web/tools/building-metadata.json')['buildings']
                if item['code']=='MAR')
    visible = {obj.name for obj in public_interior_objects(hall) if not obj.hide_render}
    assert {PREFIX+'return_core', PREFIX+'return_panels', PREFIX+'retained_ground_glass'} <= visible
    assert not set(ARCHIVE) & visible
    # Cast against the assembled building, including any nearer obstruction.
    meshes = [o for o in bpy.data.collections[OWNER].all_objects
              if o.type=='MESH' and not o.hide_render]
    meshes += [objects['MAR_terrazzo_triangle_'+str(i)] for i in range(3)]
    meshes.append(objects['SITE335_Portsmouth_setts_at_Watkins'])
    trees = []
    for obj in meshes:
        coords = [f.measure(obj.matrix_world @ Vector(v)) for v in obj.bound_box]
        x,d,z = zip(*coords)
        if max(x)<-5 or min(x)>29 or min(z)>7 or min(d)>1 or max(d)<-4.5:
            continue
        points = [obj.matrix_world@v.co for v in obj.data.vertices]
        tree = BVHTree.FromPolygons(points,[list(p.vertices) for p in obj.data.polygons])
        trees.append((obj,tree))
    hits, failures = [], []
    def probe(point, direction, expected):
        results = []
        for obj,tree in trees:
            q,_,i,distance = tree.ray_cast(point,direction,10)
            if q is not None and not (expected == 'terrazzo' and obj.name == PREFIX+'LSE_letters'):
                results.append((distance,obj.name,i,q))
        _,name,index,impact = min(results, key=lambda row:row[0])
        if expected not in name:
            failures.append((tuple(point),name,expected))
        hits.append(name)
        return objects[name],index,impact
    def front(s,z,role):
        return probe(f.world(s,2.65,z), -f.outward, role)
    for s in (-.63,-2.0,-3.65):
        for z in (1.04,3.21,5.69):
            front(s,z,'return_band' if z>5.3 else 'return_panels')
    for s in (.48, 2.0, 4, 7):
        front(s,1.7,'retained_ground_glass')
        front(s,.4,'seat_blocks')
    front(.844,4.19,'vent_frames')
    front(1.03,4.19,'retained_ground_glass')
    for x,z in [(.12,1.49),(1.0,1.81),(1.68,1.6),(2.03,.14)]:
        obj,index,q = front(LETTER_RIGHT-.925*x,FLOOR+z,'LSE_letters')
        if obj.data.polygons[index].material_index != 1 or abs(-f.measure(q)[1]-LETTER_FRONT)>.0001:
            failures.append((x,z,'enamel face'))
    letters = objects[PREFIX+'LSE_letters']
    assert len(components(letters))==2
    assert min((letters.matrix_world @ v.co).z for v in letters.data.vertices)==FLOOR
    down = Vector((0,0,-1))
    for x in (-1.35,-2.08,-2.97):
        for d in (.444,1.032):
            _,_,q = probe(f.world(x,d,FLOOR+.02),down,'terrazzo')
            assert abs(q.z-FLOOR)<.0001
    for s,d in ((-3.8,1.77),(-2,1.85),(-.6,2.04),(2,2.1),(9,2.12),(16,2.1),(24,2.22),(27,2.18)):
        _,_,q = probe(f.world(s,d,.35),down,'stone_apron')
        assert abs(q.z-.123)<.0001
    probe(f.world(1.62,4.1,.4),-f.outward,'planter')
    assert not failures, failures
    return {'firstSurfaceProbes':len(hits),'checkedMeshes':sorted(set(hits)),
            'sculptureIslands':2,'stonePanelWidth':3.933,'letterHeight':2.45,
            'seatBlocks':6,'removedIslands':RETURN,'apronLength':31.9982}


def sources():
    return {p.relative_to(ROOT).as_posix():sha(p)
            for p in (Path(__file__).resolve(),GUIDE,PROFILES,PHOTO)}


def build():
    assert sha(BASE)==BASE_SHA and not MODEL.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    folder=STAGE/'mar'
    folder.mkdir(parents=True, exist_ok=True)
    component=folder/'component.blend'
    f=Street()
    geo=FrontGeometry(f)
    additions=[retain_windows(f,part) for part in RETURN]+geo.assemble()
    for obj in additions:
        obj['buildingCode']='MAR'
        obj['scope']=SCOPE
    for name in ARCHIVE:
        old=bpy.data.objects[name]
        assert not old.hide_render
        old.hide_render=True
        set_layer_hidden(old,True)
    bpy.context.view_layer.update()
    fit=verify_fit()
    def count(obj):
        return sum(len(p.vertices)-2 for p in obj.data.polygons)
    delta=sum(map(count,additions))-sum(count(bpy.data.objects[name]) for name in ARCHIVE)
    assert delta<0, delta
    bpy.data.libraries.write(str(component),set(additions),fake_user=True,compress=True)
    bindings={obj.name:list(obj.data.materials.keys()) for obj in additions}
    write(folder/'audit.json',dict(
        version=356,building='MAR',destinationCollection=OWNER,baselineSha256=BASE_SHA,
        componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
        addedObjects=list(bindings),archivedObjects=ARCHIVE,changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
        replacementMaterialBindings=bindings,
        reusedMaterialGraphs={m.name:material_fingerprint(m) for obj in additions for m in obj.data.materials},
        sourceHashes=sources(),sourceUrls=SOURCES,scope=SCOPE,fit=fit,netTriangles=delta,
        limitations='Street registration and dimensions estimated from the matched wall, official photographs and two user views. Photo date and current movable planting not confirmed.'))
    print('MAR front registered',fit,delta,flush=True)
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=[('MAR',(folder/'audit.json').relative_to(ROOT).as_posix(),OWNER)],
              version=356,scope=SCOPE)
    previous,current=read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key]=previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audit=read(STAGE/'mar/audit.json')
    assert audit['sourceHashes']==sources()
    assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
    prior=read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,
        [('MAR',SimpleNamespace(verify_fit=verify_fit),None)],{'MAR':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result=read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

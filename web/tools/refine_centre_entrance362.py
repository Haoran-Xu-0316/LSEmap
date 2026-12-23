"""LSE Square entrance to the Centre Building, fitted to the retained X braces."""
from pathlib import Path
from math import atan2, cos, pi, sin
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
from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
from public_interior_objects import public_interior_objects
from refine_cbg_exterior326 import BracedEnd, PREFIX as OLD_PREFIX
from integrate_exterior_round194 import geometry_policy_name
from refine_portsmouth_exterior207 import material_fingerprint



BASE = ROOT / 'result/blender/v361-verified/LSE_campus_detailed_v361.blend'
BASE_SHA = 'c62fe091c5b0b1e52c08d1550d6d1de9bcaaabc9afe0207b966bcb7447ce930f'
PRIOR = BASE.parent / 'stage361'
MODEL = BASE.parent.with_name('v362-verified') / 'LSE_campus_detailed_v362.blend'
STAGE = MODEL.parent / 'stage362'
OWNER = 'CBG_EXTERIOR'
SCOPE = 'Centre Building, recessed entrance to the ground-floor commons from LSE Square'
PREFIX = 'CBG362_'
SOURCES = {
    'data/collections/cbg-structure223/ground-plan-rshp.jpg':
        'https://oss.gooood.cn/uploads/2021/11/023-LSE-Centre-Building-by-RSHP.jpg',
    'data/collections/campus_photos_round2/images/CBG/CBG_cbg_joas_35.webp':
        'https://www.joasphotographer.com/lse',
}
REFERENCES = [
    'https://rshp.com/projects/education/lse-centre-building/',
    'https://www.accessable.co.uk/london-school-of-economics/access-guides/centre-building-london',
    'https://desktop.sociability.app/venuedetails/lse-beveridge-cafe-houghton-street-london',
    'https://media.sociability.app/review/58955/4654_1688464860_blob',
    'https://media.sociability.app/review/58955/1159_1688464860_blob',
]
# Only complete closed solids are cut out of the lowest braced bay.
REMOVALS = dict(vision_glass=6, thermal_mullions=3, silver_sightline_caps=4,
                retained_beams_with_charcoal_faces=1)
REPLACED = [OLD_PREFIX + key for key in REMOVALS]
UP = Vector((0, 0, 1))
# The two hub centres on the 1700px ground plan are (930,482) and (930,513).
# At 20m per 285px they are 2.175m apart, 4m behind the braced facade.
DOOR_LINE = 4.0
HUB = 1.09
GRADE = .05


def keep_upper(end, key):
    obj = bpy.data.objects[OLD_PREFIX + key]
    result = obj.copy()
    result.data = obj.data.copy()
    result.name = result.data.name = PREFIX + 'upper_' + key
    result['webGeometrySource'] = geometry_policy_name(obj)
    result['originalObject'] = obj.name
    mesh = bmesh.new()
    mesh.from_mesh(result.data)
    # Preserve the UVs, material slots and normals on every untouched face.
    remaining = set(mesh.verts)
    cut = []
    while remaining:
        part = set()
        stack = [remaining.pop()]
        while stack:
            vertex = stack.pop()
            part.add(vertex)
            for edge in vertex.link_edges:
                other = edge.other_vert(vertex)
                if other in remaining:
                    remaining.remove(other)
                    stack.append(other)
        pts = [end.local(obj.matrix_world@v.co) for v in part]
        if key.startswith('retained_beams'):
            # Adjacent returns share corner coordinates but run perpendicular.
            selected = max(p.z for p in pts) < .26 and max(p.x for p in pts)-min(p.x for p in pts)>10.5 and all(-.04<p.y<.40 for p in pts)
        else:
            selected = max(p.z for p in pts)<4.065
        if selected:
            cut.extend(part)
    assert len(cut) == 8 * REMOVALS[key], (key, len(cut))
    removed = set(cut)
    assert all((a in removed)==(b in removed) for a,b in (e.verts for e in mesh.edges)), key
    bmesh.ops.delete(mesh, geom=cut, context='VERTS')
    mesh.to_mesh(result.data)
    mesh.free()
    result.data.update()
    bpy.data.collections[OWNER].objects.link(result)
    return result


def finish(name, color, roughness, metallic=0, opacity=None):
    material = bpy.data.materials.new(PREFIX + name)
    material.use_nodes = True
    material.diffuse_color = (*color, 1)
    bsdf = material.node_tree.nodes['Principled BSDF'].inputs
    bsdf['Base Color'].default_value = material.diffuse_color
    bsdf['Roughness'].default_value = roughness
    bsdf['Metallic'].default_value = metallic
    if opacity is not None:
        bsdf['Transmission Weight'].default_value = .978
        material['webOpacity'] = opacity
        material['webClosedGlazing'] = True
    return material


class Entrance(RoomGeometry):
    """x to the visitor's right, depth towards the lobby, z above campus datum."""

    def __init__(self):
        self.end = BracedEnd()
        self.origin = self.end.point(self.end.length/2, 0, 0)
        self.axis, self.normal = -self.end.along, -self.end.outward
        self.rotation = atan2(self.axis.y,self.axis.x)
        self.collection = bpy.data.collections[OWNER]
        self.prefix = PREFIX
        self.batches, self.solid_proof = {}, {}
        self.materials = {
            'glass':finish('clear_entry_glass', (.71,.795,.826), .044, opacity=.205),
            'steel':finish('satin_steel', (.55,.57,.55), .28, .55),
            'trim':finish('gasket', (.034,.042,.048), .52),
            'canopy':finish('red_soffit', (.531,.012,.006), .43),
            'column':finish('blue_columns', (.022,.071,.10), .54),
            'walk':finish('stone_pavers', (.393,.372,.333), .82),
            'hall':finish('hall_floor', (.38,.393,.382), .58),
            'mat':finish('ribbed_mat', (.078,.084,.085), .83),
            'oak':finish('oak', (.48,.259,.111), .68),
            'light':finish('opal', (.97,.92,.74), .39),
        }
        lamp = self.materials['light'].node_tree.nodes['Principled BSDF'].inputs
        lamp['Emission Color'].default_value = (1,.91,.70,1)
        lamp['Emission Strength'].default_value = 10.0

    def point(self, x, d, z):
        return self.origin + self.axis*x + self.normal*d + UP*z

    def panel(self, key, x1, x2, d1, d2, z1, z2):
        assert x2 > x1 and d2 > d1 and z2 > z1
        self.box(key, key, self.point((x1+x2)/2, (d1+d2)/2, (z1+z2)/2),
                 (x2-x1,d2-d1,z2-z1), self.rotation)

    def footprint(self, key, pairs, z1, z2):
        self.prism(key, key, [self.point(x,d,0).xy for x,d in pairs], z1, z2-z1)


    def cylinder(self,key,x,y,r,z1,z2,n=16):
        self.footprint(key,[(x+r*cos(i*2*pi/n),y+r*sin(i*2*pi/n))for i in range(n)],z1,z2)

    def rim(self,key,x,y,rad,thickness,z1,z2,start,end,count=10):
        def points(r):
            return [(x+r*cos(t),y+r*sin(t)) for t in
                    (start+(end-start)*i/count for i in range(count+1))]
        self.footprint(key,points(rad)+points(rad-thickness)[::-1],z1,z2)

    def drum(self,side):
        x, y = side*HUB, DOOR_LINE
        self.cylinder('steel',x,y,.049,.057,2.713,12)
        for a in (0,pi):
            # Curved stationary cheeks. Leave both sides of the passage open.
            start,end = a-.874, a+.874
            self.rim('glass',x,y,1.051,.018,.114,2.62,start,end)
            for z1,z2 in ((.055,.115),(2.615,2.642)):
                self.rim('steel',x,y,1.064,.051,z1,z2,start,end)
            for phi in (start,end):
                self.cylinder('steel',x+1.041*cos(phi),y+1.041*sin(phi),.027,.115,2.631,8)
            self.rim('steel',x,y,1.073,.069,2.642,2.703,a,a+pi,16)
            self.rim('trim',x,y,1.055,.022,.054,.061,a,a+pi,16)
        self.cylinder('glass',x,y,1.003,2.67,2.69,32)
        # Separate glass wings, capped outer stiles and waist-height push bars.
        for i in range(4):
            theta = side*.13 + i*pi/2
            def leaf(key,inner,outer,offset,width,lo,hi):
                arm=(inner+outer)/2
                center=self.point(x+arm*cos(theta)-offset*sin(theta),
                                  y+arm*sin(theta)+offset*cos(theta),(lo+hi)/2)
                self.box(key,key,center,(outer-inner,width,hi-lo),self.rotation+theta)
            leaf('glass',.048,.964,0,.016,.129,2.552)
            leaf('trim',.964,.993,0,.026,.077,2.615)
            for lo in (.083,2.552):
                leaf('steel',.047,.965,0,.036,lo,lo+.046)
            leaf('steel',.081,.919,.062,.03,1.095,1.125)
            for s in (.081,.891):
                leaf('steel',s,s+.028,.032,.061,1.095,1.125)

    def surround(self):
        for side in (-1,1):
            def block(key,left,right,y1,y2,lo,hi):
                a,b=sorted((side*left,side*right))
                self.panel(key,a,b,y1,y2,lo,hi)
            self.drum(side)
            # A fixed sidelight on either side of each push-pad door.
            for a,b in ((2.147,2.598),(4.035,5.216)):
                block('glass',a,b,3.98,4.002,.10,2.621)
                block('steel',a,b,3.937,4.048,.054,.103)
            for x in (2.14,2.63,3.997,5.228):
                block('steel',x-.036,x+.036,3.924,4.055,.052,2.626)
            block('glass',2.737,3.894,3.984,4.004,.181,2.54)
            for x in (2.708,3.924):
                block('steel',x-.032,x+.032,3.95,4.042,.08,2.606)
            for lo,hi in ((.076,.181),(2.54,2.607)):
                block('steel',2.74,3.892,3.949,4.043,lo,hi)
            self.tube('steel','steel',self.point(side*2.871,3.818,.414),
                      self.point(side*2.871,3.818,2.198),.021)
            for z in (.514,2.11):
                block('steel',2.853,2.889,3.817,3.988,z,z+.032)
            # Fixed activation bollards sit clear of both leaves.
            block('steel',4.37,4.534,2.311,2.443,.052,1.019)
            block('trim',4.394,4.51,2.293,2.312,.746,.862)
            block('glass',2.173,5.178,3.99,4.015,2.704,3.89)
            block('steel',2.123,2.174,3.952,4.051,2.7,3.89)
            block('steel',2.14,5.252,3.913,4.055,2.618,2.703)
        self.panel('glass',-2.118,2.118,3.99,4.015,2.705,3.891)
        self.panel('steel',-.036,.036,3.922,4.058,.056,2.665)

    def porch(self):
        # The stone courses at LSE Square meet the Houghton Street flags
        # at a skew joint. Fit both existing boundaries in the braced frame.
        def edge(x):
            return -.470532-.014720*x
        turn,corner=(3.440144,-.521174),(3.437271,-.040005)
        self.footprint('trim',[(-5.27,edge(-5.27)),turn,corner,(5.27,corner[1]),
                                (5.27,4.068),(-5.27,4.068)],.005,GRADE-.005)
        for a,b in ((-5.267,-4.12),(-4.114,-2.95),(-2.944,-1.77),(-1.764,-.59),
                    (-.584,.59),(.596,1.77),(1.776,2.95),(2.956,3.434)):
            self.footprint('walk',[(a,edge(a)+.002),(b,edge(b)+.002),
                                   (b,.093),(a,.093)],GRADE-.012,GRADE)
        self.panel('walk',3.441,5.265,-.038,.093,GRADE-.012,GRADE)
        for i in range(8):
            y=.10+i*.496
            for j in range(-5,5):
                start=1.18*j+(i%2)*.59
                a,b=max(start,-5.265),min(start+1.174,5.265)
                if b-a>.035:
                    self.panel('walk',a,b,y,y+.489,GRADE-.012,GRADE)
        self.panel('trim',-5.282,5.282,-.33,4.079,3.916,4.06)
        for i in range(10):
            x=-5.27+i*1.054
            self.panel('canopy',x,x+1.043,.312,4.059,3.891,3.917)
        self.panel('steel',-5.27,5.27,-.332,.311,3.891,3.917)
        for x in (-3.16,0,3.16):
            self.cylinder('trim',x,1.777,.146,3.865,3.892,12)
            self.cylinder('light',x,1.777,.114,3.862,3.866,12)

    def commons(self):
        # Only the first stretch of the commons visible through the doors.
        # The separate teaching spaces keep their own furniture and floor plans.
        self.panel('hall',-5.261,5.27,4.065,16.42,-.02,GRADE)
        self.panel('mat',-4.031,4.031,4.066,5.74,.051,.059)
        self.panel('hall',-5.256,5.256,4.061,16.42,3.896,4.042)
        for side in (-1,1):
            x=side*4.17
            self.panel('column',x-.164,x+.164,6.878,7.193,GRADE,3.897)
            self.panel('column',x-.164,x+.164,12.51,12.825,GRADE,3.897)
            self.panel('column',x-.084,x+.084,4.061,16.42,3.59,3.898)
            self.tube('steel','steel',self.point(x*.683,4.1,3.586),
                      self.point(x*.683,16.42,3.586),.169)
            for d in (6.73,9.96,13.19):
                self.cylinder('canopy',side*1.32,d,.837,3.379,3.444,16)
                self.cylinder('light',side*1.32,d,.124,3.301,3.38,10)
            # Narrow tables and upholstered benches leave the centre aisle clear.
            for d in (9.43,12.12):
                a=side*2.68
                self.panel('oak',a-.487,a+.487,d-.861,d+.861,.781,.849)
                for edge in (-1,1):
                    b=a+edge*.805
                    self.panel('trim',a-.326,a+.326,d+.70*edge-.035,d+.70*edge+.035,GRADE,.782)
                    self.panel('column',b-.177,b+.177,d-.759,d+.759,GRADE,.434)
                    self.panel('canopy',b-.224,b+.224,d-.80,d+.8,.434,.53)

    def build(self):
        updated = [keep_upper(self.end,key) for key in REMOVALS]
        self.surround()
        self.porch()
        self.commons()
        return updated + self.finish()


def verify_fit():
    group = bpy.data.collections[OWNER]
    end = BracedEnd()
    def point(x,d,z):
        return end.point(end.length*.5-x,-d,z)
    assert all(bpy.data.objects[n].hide_render for n in REPLACED)
    assert not bpy.data.objects['CBG204_TEACHING_end_two_storey_HSS_X_braces'].hide_render
    glass = group.objects[PREFIX+'glass'].data.materials[0]
    assert glass['webClosedGlazing'] and abs(glass['webOpacity']-.205)<1e-5
    trees = {}
    for obj in group.all_objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        corners = [end.local(obj.matrix_world@Vector(c)) for c in obj.bound_box]
        if min(p.z for p in corners)>4.3 or max(p.x for p in corners)<0 or min(p.x for p in corners)>end.length:
            continue
        trees[obj.name] = BVHTree.FromPolygons(
            [obj.matrix_world@v.co for v in obj.data.vertices],
            [list(f.vertices)for f in obj.data.polygons])
    probes=[]
    def first(start,direction,part):
        hits=[(distance,name,pos) for name,tree in trees.items()
              for pos,normal,index,distance in [tree.ray_cast(point(*start),direction,15)]
              if pos is not None]
        assert hits,start
        distance,name,pos=min(hits,key=lambda h:h[0])
        assert name==PREFIX+part,(start,name,distance)
        probes.append(start)
        return distance
    for s in (-1,1):
        for x in (2.37,3.3,4.82):
            assert 3.96<first((s*x,0,1.75),-end.outward,'glass')<4.01
        # A wing is slightly in front of each hub when viewed exactly on axis.
        assert 1.73<first((s*HUB,2.2,1.82),-end.outward,'glass')<1.75
        assert 1.74<first((s*(HUB-.024),2.2,1.82),-end.outward,'steel')<1.77
        assert 2.25<first((s*4.464,0,.497),-end.outward,'steel')<2.36
        assert 3.95<first((s*.83,0,3.072),-end.outward,'glass')<4.05
    for x in (-3.31,.176,3.31):
        for d in (-.015,.88,1.088,2.46,3.88,4.57):
            # Check both level side routes all the way through. Beyond the
            # front edge the central line meets a rotating leaf and its shoe.
            if abs(x)<1 and d>2.8:
                continue
            part = 'mat' if d>4.1 else 'trim' if d==1.088 else 'walk'
            height = 1-first((x,d,1),-UP,part)
            expected = {'mat':.059, 'trim':.045, 'walk':.05}[part]
            assert abs(height-expected)<.0002,(x,d,height)
    assert 3.36<first((1.41,1.727,.5),UP,'canopy')<3.41
    for k in ('glass','canopy','walk','steel','trim'):
        mesh=bmesh.new()
        mesh.from_mesh(group.objects[PREFIX+k].data)
        assert all(e.is_manifold and e.is_contiguous for e in mesh.edges),k
        mesh.free()
    return dict(visibleProbes=len(probes),hubCentresMetres=[-HUB,HUB],recessMetres=DOOR_LINE,
                revolvingDoors=2,sideDoors=2,stepFreeThreshold=True,webOpacity=.205,
                groundFloorOnly=True,upperWindowsAndBracesRetained=True)


def triangles(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if obj.type == 'MESH':
        return len(evaluated.data.loop_triangles)
    try:
        return len(evaluated.to_mesh().loop_triangles)
    finally:
        evaluated.to_mesh_clear()


def build():
    assert sha(BASE)==BASE_SHA and not MODEL.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    previous_materials = set(bpy.data.materials.keys())
    prior_triangles = sum(triangles(bpy.data.objects[k]) for k in REPLACED)
    additions = Entrance().build()
    for name in REPLACED:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj,True)
    fit = verify_fit()
    delta = sum(triangles(obj) for obj in additions)-prior_triangles
    assert 0 < delta < 6500, delta
    print('CBG fit',fit,'net triangles',delta,flush=True)

    directory = STAGE/'cbg'
    directory.mkdir(exist_ok=True,parents=True)
    component = directory/'component.blend'
    bpy.data.libraries.write(str(component),set(additions),fake_user=True,compress=True)
    file = directory/'audit.json'
    materials = {mat for obj in additions for mat in obj.data.materials}
    write(file, dict(
        version=362, building='CBG', destinationCollection=OWNER, baselineSha256=BASE_SHA,
        componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
        addedObjects=[obj.name for obj in additions],archivedObjects=REPLACED,changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
        replacementMaterialBindings={obj.name:list(obj.data.materials.keys()) for obj in additions},
        reusedMaterialGraphs={m.name:material_fingerprint(m) for m in materials if m.name in previous_materials},
        newMaterialGraphs={m.name:material_fingerprint(m) for m in materials if m.name not in previous_materials},
        sourceHashes={path:sha(ROOT/path) for path in SOURCES},sourceUrls=[*SOURCES.values(),*REFERENCES],
        scope=SCOPE,fit=fit,netTriangles=delta,
        limitations='The 2021 architect plan and public entrance photographs guide the geometry. The revolving door dimensions, palette and the visible first stretch of the commons are estimates.'))
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=[('CBG',file.relative_to(ROOT).as_posix(),OWNER)],version=362,scope=SCOPE)
    previous,current = read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key] = previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audit = read(STAGE/'cbg/audit.json')
    assert audit['sourceHashes']=={path:sha(ROOT/path) for path in SOURCES}
    assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
    prior = read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,
        [('CBG',SimpleNamespace(verify_fit=verify_fit),None)],{'CBG':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result = read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

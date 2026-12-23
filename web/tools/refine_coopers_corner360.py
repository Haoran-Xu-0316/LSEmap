"""Coopers, 49 Lincoln’s Inn Fields. Run in Blender on the accepted 359 campus."""
from math import cos, sin, pi, atan2
from pathlib import Path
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
from refine_coopers_frontage312 import frontages, CENTRE, UP
from refine_cow_exterior255 import components
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v359-verified/LSE_campus_detailed_v359.blend'
BASE_SHA = '6006476822d1491bd14d38877d8ea111f6201ab9a6605b77ccfdf790d447e1a1'
PRIOR = BASE.parent / 'stage359'
MODEL = BASE.parent.with_name('v360-verified') / 'LSE_campus_detailed_v360.blend'
STAGE = MODEL.parent / 'stage360'
SCOPE = 'Coopers north shutters, corner entrance and Lincoln’s Inn Fields footway'
SOURCES = {
    'data/collections/exteriors/images/lse_estate_042.jpg':
        'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/Coopers-49L.jpg',
    'data/collections/cowdray333/property-handbook-2026.pdf':
        'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=48',
}
NORTH, CORNER, RETURN = frontages()
PREFIX = '49L360_'
SITE_PREFIX = 'SITE360_Coopers_'
C = CENTRE
# Number of disconnected solids on the photographed north face. Keep the
# original return, its rainwater junction and fire exit, material and UVs.
SPLIT = {
    '49L312_revised_49L_NEXT_retained_masonry_piers_blue': 4,
    '49L312_revised_49L_NEXT_retained_masonry_above_blue': 2,
    '49L312_revised_49L_NEXT_retained_masonry_below_blue': 2,
    '49L312_revised_49L_NEXT_retained_blue_rustication_shutter': 19,
    **{f'49L340_retained_{i:02}': count for i, count in enumerate(
        [6, 12, 18, 24, 24, 12, 6, 6, 12, 12, 12, 6, 6, 8, 176, 6])}
}
SHAFT = '49L312_revised_49L_NEXT_GLAZING_corner_pier_true_aperture'
RING = '49L_D5_oculus_frame_white'
LENS = '49L_NEXT_GLAZING_corner_oculus'
ARCHIVE = [*SPLIT, SHAFT, RING, LENS, '49L_D5_door_black', '49L_D5_window_frame_stone',
           '49L_D5_sash_rail_wood', '49L_D5_curved_canopy_black',
           '49L312_canopy_warm_domes', '49L312_canopy_lamp_mounts']


def duplicate(name, label):
    original = bpy.data.objects[name]
    assert not original.hide_render
    obj = original.copy()
    obj.name = PREFIX + label
    obj.data = original.data.copy()
    obj.data.name = obj.name
    bpy.data.collections['49L_EXTERIOR'].objects.link(obj)
    return obj


def keep_return():
    retained = []
    for i, (name, expected) in enumerate(SPLIT.items()):
        obj = duplicate(name, f'return_{i:02}')
        remove = []
        for island in components(obj):
            center = sum((obj.matrix_world @ obj.data.vertices[j].co for j in island), Vector()) / len(island)
            face = min((NORTH, CORNER, RETURN), key=lambda f: abs(f.coordinates(center)[1]))
            if face == NORTH:
                remove.append(island)
        assert len(remove) == expected, (name, len(remove), expected)
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        mesh.verts.ensure_lookup_table()
        vertices = [mesh.verts[j] for island in remove for j in island]
        bmesh.ops.delete(mesh, geom=vertices, context='VERTS')
        mesh.to_mesh(obj.data)
        mesh.free()
        assert len(obj.data.polygons)
        retained.append(obj)
    return retained


def bow(x):
    # Rise estimated from the edges of the stone courses. The original 32-sided
    # oculus, its clear opening and the narrow surround bend as one assembly.
    return .288 * max(0, 1 - ((x-C)/C)**2)


def bowed_corner():
    result = []
    for name, label in [(SHAFT, 'stone_shaft'), (RING, 'oculus_ring'), (LENS, 'oculus_glass')]:
        obj = duplicate(name, label)
        inv = obj.matrix_world.inverted()
        if name == SHAFT:
            mesh = bmesh.new()
            mesh.from_mesh(obj.data)
            for k in range(1, 16):
                x = 2*C*k/16
                bmesh.ops.bisect_plane(mesh, geom=[*mesh.verts, *mesh.edges, *mesh.faces],
                    dist=.00002, plane_co=inv @ CORNER.point(x, 0, 0),
                    plane_no=obj.matrix_world.to_3x3().transposed() @ CORNER.right)
            mesh.to_mesh(obj.data)
            mesh.free()
        for vert in obj.data.vertices:
            x, depth, z = CORNER.coordinates(obj.matrix_world @ vert.co)
            vert.co = inv @ CORNER.point(x, depth+bow(x), z)
        obj.data.update()
        result.append(obj)
    return result


class Batches(RoomGeometry):
    def __init__(self, owner, prefix, materials):
        self.collection = bpy.data.collections[owner]
        self.prefix = prefix
        self.batches, self.solid_proof = {}, {}
        self.materials = {key: bpy.data.materials[value] for key, value in materials.items()}

    def panel(self, frame, key, left, right, bottom, top, back, front):
        assert right > left and top > bottom and front > back
        center = frame.point((left+right)/2, (back+front)/2, (bottom+top)/2)
        self.box(key, key, center, (right-left, front-back, top-bottom), frame.angle)

    def prism_along(self, key, start, end):
        # The two cross-sections are ordered from the outside of the first cap.
        n = len(start)
        faces = [tuple(range(n)), tuple(reversed(range(n, 2*n)))]
        for i in range(n):
            j = (i+1) % n
            faces.append((i, i+n, j+n, j))
        self.add(key, key, start + end, faces)


class Coopers(Batches):
    def __init__(self):
        super().__init__('49L_EXTERIOR', PREFIX, {
            'brick':'49L312_brick', 'blue':'49L312_blue', 'joint':'49L312_blue_joint',
            'stone':'49L312_stone', 'sill':'49L312_dressings',
            'trim':'49L_NEXT_COOPERS_white', 'blade':'49L_NEXT_COOPERS_shutter.001',
            'glass':'GLASS181_shell_49L_NEXT_49L_NEXT_GLAZING_street_glass',
            'lining':'49L_NEXT_V17_49L_shadow', 'fabric':'COOPERS_black',
            'brass':'49L312_lamp_mount', 'glow':'49L312_lamp',
        })

    def north(self, key, *dims):
        self.panel(NORTH, key, *dims)

    def sash(self, x0, x1, z0, z1):
        mid = (z0+z1)/2
        for a,b in ((x0,x0+.054), (x1-.054,x1)):
            self.north('trim', a,b,z0,z1,-.14,.022)
        for z in (z0+.029, mid, z1-.029):
            self.north('trim', x0+.054,x1-.054,z-.029,z+.029,-.122,.016)
        for (lo,hi,depth) in ((z0+.029,mid,-.106),(mid,z1-.029,-.059)):
            # This is the same closed, front-face-only glazing as the return.
            # Stagger the two lights in depth behind the meeting rail.
            self.north('glass',x0+.045,x1-.045,lo,hi,depth-.014,depth)
        self.north('lining',x0-.012,x1+.012,z0-.028,z1+.028,-.86,-.81)
        for x in (x0,x1):
            self.north('lining',x-.012,x+.012,z0,z1,-.814,-.13)
        for z in (z0,z1):
            self.north('lining',x0,x1,z-.012,z+.012,-.814,-.13)

    def shutter(self, a,b,lo,hi):
        self.north('lining',a,b,lo,hi,-.144,-.102)
        for x in (a+.022,b-.022):
            self.north('sill',x-.022,x+.022,lo,hi,-.118,.020)
        for z in (lo+.021,hi-.021):
            self.north('sill',a+.044,b-.044,z-.021,z+.021,-.102,.017)
        pitch = (hi-lo-.084)/22
        for index in range(22):
            z = lo+.042 + (index+.5)*pitch
            def end(x):
                return [NORTH.point(x,d,z+h) for d,h in
                    [(-.074,.027),(.012,-.011),(.012,-.028),(-.074,.010)]]
            self.prism_along('blade',end(a+.041),end(b-.041))

    def upper_floor(self, base, top, low, high, paired):
        spans = [(.335,3.051),(3.732,6.415)]
        for a,b in [(0,spans[0][0]),(spans[0][1],spans[1][0]),(spans[1][1],NORTH.length)]:
            self.north('brick',a,b,base,top,-.245,.005)
        for index,(a,b) in enumerate(spans):
            self.north('brick',a,b,base,low,-.245,.005)
            self.north('brick',a,b,high,top,-.245,.005)
            self.north('sill',a-.025,b+.025,low-.05,low+.004,-.135,.076)
            self.north('sill',a-.015,b+.015,high-.002,high+.039,-.067,.043)
            pitch = (b-a)/3
            for slot in range(3):
                fn = self.sash if slot==1 or (paired and index==slot==0) else self.shutter
                fn(a+slot*pitch, a+(slot+1)*pitch,low,high)

    def north_face(self):
        # The camera looks south. Low station is nearest the Portsmouth corner.
        self.upper_floor(4.30,6.87,4.63,6.73,False)
        self.upper_floor(7.75,10.52,8.02,10.19,True)
        self.north('stone',3.222,3.56,3.87,10.75,-.014,.094)
        for z in (3.95,10.65):
            self.north('sill',3.178,3.604,z-.047,z+.047,.025,.139)
        windows = [(1.14,2.195),(4.64,5.675)]
        for x0,x1 in [(0,1.14),(2.195,4.64),(5.675,NORTH.length)]:
            self.north('blue',x0,x1,0,3.8,-.245,.005)
        for a,b in windows:
            self.north('blue',a,b,0,1.038,-.245,.005)
            self.north('blue',a,b,2.877,3.8,-.245,.005)
            self.sash(a,b,1.038,2.877)
            self.north('trim',a-.045,b+.045,.987,1.038,-.091,.071)
        # Break joints against the jambs. Alternate verticals give the blue
        # painted plinth its larger ashlar courses without a wall texture.
        for row in range(13):
            z = .274*row
            spans = [(0, NORTH.length)]
            if row in range(3,11):
                spans = [(0,1.09),(2.245,4.59),(5.725,NORTH.length)]
            for a,b in spans:
                self.north('joint',a,b,z+.259,z+.273,.004,.012)
                for k in range(9):
                    x = .25 + k*.927 + .464*(row%2)
                    if a+.01 < x < b-.01:
                        self.north('joint',x-.005,x+.005,z,z+.258,.004,.010)
        self.north('lining',3.553,3.627,2.85,3.066,.004,.097)

    def entry(self):
        def place(key,x0,x1,z0,z1,d0,d1):
            self.panel(CORNER,key,C+x0,C+x1,z0,z1,d0,d1)

        # The door in the photograph is in deep shade. Recess a dark leaf
        # rather than inferring a view into the restaurant through it.
        for x0,x1 in ((-.91,-.775),(.775,.91)):
            place('blue',x0,x1,.078,2.805,-.938,-.239)
        place('lining',-.776,.776,2.73,2.805,-.938,.003)
        place('stone',-.775,.775,.049,.088,-.945,.096)
        place('lining',-.775,.775,.088,2.73,-.916,-.858)
        place('fabric',-.67,.67,.092,2.542,-.868,-.811)
        for x in (-.698,.698):
            place('fabric',x-.043,x+.043,.088,2.70,-.858,-.763)
        place('sill',-.66,.66,.106,.19,-.812,-.798)
        place('brass',-.561,-.538,.9,1.17,-.812,-.781)

        # Closed arched fascia and folded front lip. Four low-wattage lamps
        # sit on this fascia, not on a transparent sheet spanning the entrance.
        def arc(depth, radius, rise, i):
            angle = i*pi/24
            return CORNER.point(C+radius*cos(angle),depth,2.71+rise*sin(angle))
        def face(depth):
            return [arc(depth,1.033,.735,i) for i in range(25)]
        self.prism_along('fabric',face(1.045),face(1.084))
        for i in range(24):
            def section(d):
                return [arc(d,r,h,j) for r,h,j in [(1.055,.76,i),(1.055,.76,i+1),
                                                     (1.025,.726,i+1),(1.025,.726,i)]]
            self.prism_along('fabric',section(-.005),section(1.048))
        place('fabric',-1.043,1.043,2.671,2.713,-.005,1.088)
        for i in (4,9,15,20):
            self.tube('brass','brass',arc(1.079,.939,.65,i),arc(1.11,.939,.65,i),.045)
            self.tube('glow','glow',arc(1.101,.939,.65,i),arc(1.126,.939,.65,i),.031)

    def build(self):
        self.north_face()
        self.entry()
        return keep_return() + bowed_corner() + self.finish()


# Top edges of the adjacent footway, kerb, setts and road, projected onto
# NORTH. These polygons bound gaps in the existing meshes, not a new road.
APRON = [(.73241,1.46145),(5.02871,1.75653),(4.97703,2.53442),
         (1.01772,2.72493),(.66344,2.73269)]
WALL_FOOT = [(2.805,.0),(6.775,.0),(6.775,.25485),(5.92617,.21415)]
END = [(6.62630,1.8501),(6.775,1.8572),(6.775,2.60445),(6.5772,2.58948)]
LAMP = (6.45,1.25)


class Street(Batches):
    def __init__(self):
        super().__init__('00_SITE', SITE_PREFIX, {
            'iron':'SITE_V47_iron', 'lantern':'49L312_plate',
            'paving':'SITE213_SITE_V47_slab_footway_courses',
            'bed':'SITE_V47_grout.001', 'curb':'SITE213_SITE_V47_slab_flush_edge_courses',
        })

    def stone(self, material, outline, bottom, top):
        points = [NORTH.point(x,d,0).xy for x,d in outline]
        self.prism(material,material,points,bottom,top-bottom)

    def pave(self):
        self.stone('bed', APRON, .001,.019)
        self.stone('paving', WALL_FOOT, .001,.024)
        self.stone('paving', END, .001,.024)
        a,b,c,d,e = map(Vector,APRON)
        def at(t, across):
            near = a.lerp(b,t)
            far = e.lerp(d,t/.08) if t<.08 else d.lerp(c,(t-.08)/.92)
            return near.lerp(far,across)
        # Fit the split kerb to its two original directions. Stagger the
        # flag joints and leave three millimetres of mortar on each side.
        for key,f0,f1,edges in [('paving',.002,.482,[0,.176,.35,.529,.71,.88,1]),
                                ('paving',.488,.832,[0,.08,.258,.44,.62,.8,1]),
                                ('curb',.838,.998,[0,.08,.309,.54,.77,1])]:
            for i,j in zip(edges,edges[1:]):
                a0,a1 = i+.00070,j-.00070
                self.stone(key,[at(a0,f0),at(a1,f0),at(a1,f1),at(a0,f1)],.018,.024)

    def lamp(self):
        # Square lantern with tapered panes and cast-iron corner rails.
        def point(x,d,z):
            return NORTH.point(LAMP[0]+x,LAMP[1]+d,.024+z)
        def tier(key, lower, upper, bottom, top):
            def rim(half,z):
                return [point(x*half,y*half,z) for x,y in [(-1,-1),(-1,1),(1,1),(1,-1)]]
            self.prism_along(key,rim(lower,bottom),rim(upper,top))
        for first,last,r in [(0,.12,.135),(.12,.94,.105),(.94,1.13,.084),
                             (.90,.958,.119),(1.113,3.93,.047),(3.68,3.79,.082),
                             (3.875,4.02,.075),(4.778,4.89,.033)]:
            self.tube('iron','iron',point(0,0,first),point(0,0,last),r)
        tier('iron',.067,.142,3.98,4.08)
        tier('lantern',.126,.225,4.08,4.489)
        for x in (-1,1):
            for d in (-1,1):
                self.tube('iron','iron',point(x*.124,d*.124,4.07),
                          point(x*.225,d*.225,4.496),.019)
        tier('iron',.261,.26,4.485,4.528)
        tier('iron',.249,.037,4.528,4.79)

    def build(self):
        self.pave()
        self.lamp()
        return self.finish()

def ray_query(objects):
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    trees = {obj.name:(BVHTree.FromObject(obj,deps),obj.matrix_world.inverted())
             for obj in objects if obj.type=='MESH' and not obj.hide_render}

    def first(point, direction, expected, depth=3.0):
        hits = []
        for name,(tree,inv) in trees.items():
            hit,_,_,distance = tree.ray_cast(inv@point,inv.to_3x3()@direction,depth)
            if hit is not None:
                hits.append((distance,name))
        distance,name = min(hits,default=(0,'missing'))
        assert name==expected,(expected,tuple(point),sorted(hits)[:5])
        return distance
    return first


def check_frontage():
    group = bpy.data.collections['49L_EXTERIOR']
    first = ray_query(group.objects)
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    for n in ['49L340_recessed_window_glass','49L340_left_rainwater_pipe',
              '49L312_octagonal_venue_plaque','49L312_corner_crown_masonry']:
        assert n in group.objects and not group.objects[n].hide_render
    def probe(face, x, z, key, depth=1):
        return first(face.point(x,depth,z),-face.outward,PREFIX+key)
    glazing = group.objects[PREFIX+'glass']
    assert glazing.data.materials[0].get('webClosedGlazing')
    mesh = bmesh.new()
    mesh.from_mesh(glazing.data)
    assert len(components(glazing))==14 and all(e.is_manifold and e.is_contiguous for e in mesh.edges)
    mesh.free()
    for x in (1.67,5.15):
        probe(NORTH,x,.725,'blue')
        probe(NORTH,x,1.50,'glass')
        probe(NORTH,x,2.53,'glass')
    for x in (1.7,5.065):
        for z in (5.18,6.22,8.51,9.71):
            probe(NORTH,x,z,'glass')
    probe(NORTH,.78,9.69,'glass')
    for x,z in [(.78,5.70),(2.53,5.17),(4.21,8.65),(6.01,9.40)]:
        # Count the actual pitched blades at their individual midpoints.
        lo,hi = (4.63,6.73) if z < 7 else (8.02,10.19)
        for j in range(22):
            probe(NORTH,x,lo+.042+(j+.5)*(hi-lo-.084)/22,'blade')
    for x in (.246,.896,C,2.496,3.141):
        d = probe(CORNER,x,6.12,'stone_shaft')
        assert abs(d-(.945-bow(x))) < .006, (x,d,.945-bow(x))
    probe(CORNER,C,9.6,'oculus_glass')
    probe(CORNER,C+.33,9.6,'oculus_ring')
    for x in (C-.31,C,C+.31):
        assert abs(probe(CORNER,x,1.44,'fabric',1.7)-2.511) < .002
    assert abs(probe(CORNER,C,3.04,'fabric',1.7)-.616)<.002
    for i in (4,9,15,20):
        probe(CORNER,C+.939*cos(i*pi/24),2.71+.65*sin(i*pi/24),'glow',1.7)
    return dict(glazedSashes=7,lights=14,shutters=7,bladesPerShutter=22,
                counterCheckedBlades=88,archedCanopyLights=4,retainedOculus=True,closedGlassLights=14,
                recessDepth=.811,estimatedBow=.288,retainedReturnBatches=len(SPLIT))


def check_street():
    group = bpy.data.collections['00_SITE']
    old = [bpy.data.objects[n] for n in ('SITE316_footway_outside_Grange_Court',
           'SITE217_mapped_footway_edge','SITE335_Portsmouth_setts_at_Watkins',
           'SITE345_Kingsway_asphalt_at_cutting')]
    existing = ray_query(old)
    sample = ray_query([o for o in group.objects if o.name.startswith(SITE_PREFIX)])
    for dx,dy in [(0,0),(-.128,0),(.128,0),(0,-.128),(0,.128)]:
        p = NORTH.point(LAMP[0]+dx,LAMP[1]+dy,.4)
        depth = existing(p,-UP,old[0].name)
        assert abs(depth-.376)<.001
    sample(NORTH.point(LAMP[0],LAMP[1]+.6,1.27),-NORTH.outward,SITE_PREFIX+'iron')
    sample(NORTH.point(LAMP[0],LAMP[1]+.6,4.32),-NORTH.outward,SITE_PREFIX+'lantern')
    for x,d in [(1.53,1.77),(2.85,2.12),(4.12,2.01),(5.32,.082),(6.713,2.23)]:
        assert abs(sample(NORTH.point(x,d,.324),-UP,SITE_PREFIX+'paving')-.3)<.001
    sample(NORTH.point(2.25,2.576,.4),-UP,SITE_PREFIX+'curb')
    assert abs(existing(CORNER.point(C,.14,.45),-UP,old[2].name)-.4)<.001
    return dict(lampBearings=5,pavingHeight=.024,retainedThresholdPaving=.05,
                lampHeight=4.89,estimatedKerbstones=5,siteDatumPreserved=True)


COMPONENTS = [
    ('49L','49L_EXTERIOR',Coopers,ARCHIVE,check_frontage),
    ('SITE','00_SITE',Street,[],check_street),
]


def sources():
    return {path: sha(ROOT/path) for path in [*SOURCES, 'result/blender/coopers_envelope_next/native-inventory.json']}


def triangle_count(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    return sum(len(obj.evaluated_get(deps).data.loop_triangles) for obj in objects)


def assemble(code,owner,factory,archive,check):
    old = [bpy.data.objects[n] for n in archive]
    before = triangle_count(old)
    new = factory().build()
    for obj in new:
        if code=='49L':
            obj['buildingCode']=code
        obj['scope']=SCOPE
    for obj in old:
        assert not obj.hide_render
        obj.hide_render=True
        set_layer_hidden(obj,True)
    fit = check()
    delta = triangle_count(new)-before
    print('COOPERS',code,len(new),fit,'NET TRIANGLES',delta,flush=True)
    assert delta < (1400 if code=='49L' else 1100),delta
    return new,fit,delta

def build():
    assert sha(BASE)==BASE_SHA and not MODEL.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    reports = []
    for row in COMPONENTS:
        code, owner, _, archive, _ = row
        additions, fit, delta = assemble(*row)
        directory = STAGE/code.lower()
        directory.mkdir(exist_ok=True,parents=True)
        component = directory/'component.blend'
        bpy.data.libraries.write(str(component),set(additions),fake_user=True,compress=True)
        file = directory/'audit.json'
        write(file,dict(
            version=360,building=code,destinationCollection=owner,baselineSha256=BASE_SHA,
            componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
            addedObjects=[obj.name for obj in additions],archivedObjects=archive,changedObjects=[],
            addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
            replacementMaterialBindings={obj.name:list(obj.data.materials.keys()) for obj in additions},
            reusedMaterialGraphs={m.name:material_fingerprint(m) for obj in additions for m in obj.data.materials},
            sourceHashes=sources(),sourceUrls=list(SOURCES.values()),scope=SCOPE,fit=fit,netTriangles=delta,
            limitations='Photographic estimates of windows, wall curvature, entrance depth and lamp. '
                        'The pavement joints use the existing model edges. Photo capture date unknown.'))
        reports.append((code,file.relative_to(ROOT).as_posix(),owner))
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=reports,version=360,scope=SCOPE)
    previous,current=read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key]=previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audits, checks = {}, []
    for code,_,_,_,check in COMPONENTS:
        audit = read(STAGE/code.lower()/'audit.json')
        assert audit['sourceHashes']==sources()
        assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
        audits[code] = audit
        checks.append((code,SimpleNamespace(verify_fit=check),None))
    prior=read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,checks,audits,
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result=read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

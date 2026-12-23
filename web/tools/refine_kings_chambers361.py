"""Recessed Portugal Street entrance to King's Chambers. Run in Blender on v360."""
from pathlib import Path
from math import atan2, asin, cos, pi, sin, sqrt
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
from refine_kgs_portal324 import portal_basis, TITLE, NUMBERS, GLASS, DOOR, PULL
from refine_portsmouth_exterior207 import material_fingerprint
from refine_cow_exterior255 import components

BASE = ROOT / 'result/blender/v360-verified/LSE_campus_detailed_v360.blend'
BASE_SHA = '05a25362449bc30c9aef834c8a87f4326a14d74d2c9f80cac5e0bc252f428b62'
PRIOR = BASE.parent / 'stage360'
MODEL = BASE.parent.with_name('v361-verified') / 'LSE_campus_detailed_v361.blend'
STAGE = MODEL.parent / 'stage361'
OWNER = 'KGS_EXTERIOR'
SCOPE = 'King’s Chambers on Portugal Street, glazed entrance, mosaic niche and threshold'
PREFIX = 'KGS361_'
SOURCES = {
    'data/collections/cowdray333/property-handbook-2026.pdf':
        'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=24',
    'data/collections/exteriors/images/lse_estate_008.jpg':
        'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/Kings-Chambers-300x376.jpg',
}
REFERENCES = [
    'https://historicengland.org.uk/listing/the-list/list-entry/1235528',
    'https://www.accessable.co.uk/london-school-of-economics/access-guides/king-s-chambers',
]
REPLACED = [
    TITLE, NUMBERS, GLASS, 'KGS324_KGS_D5_portal_reeded_pilaster_trim', 'KGS_D5_arched_fanlight_green', 'KGS_D5_fanlight_sunburst_gold',
    'KGS_NEXT_SHOP153_open_recess_perimeter',
    *('KGS324_' + name for name in (*DOOR, PULL, 'lower_curved_tread_stone',
      'upper_curved_tread_stone', 'left_curved_handrail_metal', 'right_curved_handrail_metal')),
]
# The springing and radius belong to the retained voussoirs. The depth is
# estimated from the oblique daylight photograph. Local +x is street left.
RADIUS, SPRING, RIM, DEPTH = 1.70, 3.0, .51, 1.43
UP = Vector((0, 0, 1))
DOOR_HALF = .765
SILL = .22


def recess(x):
    return RIM - DEPTH * sqrt(max(0, 1 - (x / RADIUS)**2))


def finish(name, color, roughness, metallic=0, opacity=None):
    material = bpy.data.materials.new(PREFIX + name)
    material.use_nodes = True
    material.diffuse_color = (*color, 1)
    bsdf = material.node_tree.nodes['Principled BSDF'].inputs
    bsdf['Base Color'].default_value = material.diffuse_color
    bsdf['Roughness'].default_value = roughness
    bsdf['Metallic'].default_value = metallic
    if opacity is not None:
        bsdf['Transmission Weight'].default_value = .91
        material['webOpacity'] = opacity
        material['webClosedGlazing'] = True
    return material


class Entrance(RoomGeometry):
    def __init__(self):
        self.origin, self.axis, self.normal = portal_basis()
        self.rotation = atan2(self.axis.y, self.axis.x)
        self.collection = bpy.data.collections[OWNER]
        self.prefix = PREFIX
        self.batches, self.solid_proof = {}, {}
        self.materials = {k:bpy.data.materials[v] for k,v in {
            'stone':'KGS324_warm_grey_granite_stone',
            'plinth':'KGS324_polished_red_brown_granite_stone',
            'step':'KGS324_worn_pale_granite_steps_stone',
            'bronze':'KGS324_dark_bronze_handrail_metal',
            'lining':'V17_KGS_shadow', 'green':'HERITAGE09_green',
        }.items()}
        self.materials.update({
            'gilt':finish('gold_leaf', (.89,.52,.112), .35, .29),
            'mosaic':finish('green_mosaic', (.020,.060,.034), .47),
            'glass':finish('curved_plate_glass', (.13,.19,.18), .15, opacity=.285),
            'wood':finish('painted_oak', (.419,.078,.025), .39),
        })

    def point(self, x, d, z):
        return self.origin + self.axis*x + self.normal*d + UP*z

    def panel(self, key, x1, x2, d1, d2, z1, z2):
        assert x2 > x1 and d2 > d1 and z2 > z1
        self.box(key, key, self.point((x1+x2)/2, (d1+d2)/2, (z1+z2)/2),
                 (x2-x1,d2-d1,z2-z1), self.rotation)

    def footprint(self, key, pairs, z1, z2):
        self.prism(key, key, [self.point(x,d,0).xy for x,d in pairs], z1, z2-z1)

    def arc(self, key, start, stop, bottom, top, offset, thickness, count=12):
        # Shared ring stations avoid daylight cracks in the curved side lights.
        def face(inset):
            return [((RADIUS-inset)*sin(t), RIM-(DEPTH-inset)*cos(t))
                    for t in (start + (stop-start)*i/count for i in range(count+1))]
        self.footprint(key, face(offset) + face(offset+thickness)[::-1], bottom, top)

    def dome(self):
        # A hollow half-dome joins the arch at its rim, with the letterforms
        # projected onto the actual triangles instead of an idealized sphere.
        columns, rings = 32, 11
        skin, faces = [self.point(0, RIM-DEPTH, SPRING)], []
        for i in range(1, rings+1):
            a = i*pi/(2*rings)
            radius = RADIUS*sin(a)
            for j in range(columns+1):
                b = j*pi/columns
                skin.append(self.point(radius*cos(b), RIM-DEPTH*cos(a), SPRING+radius*sin(b)))
                if not j:
                    continue
                k = len(skin)-1
                if i == 1:
                    faces.append((0,k,k-1))
                else:
                    faces.extend([(k-columns-2,k-columns-1,k), (k-columns-2,k,k-1)])
        self.surface = BVHTree.FromPolygons(skin, faces, all_triangles=True)
        # Close the shell along its single continuous perimeter.
        count = len(skin)
        boundary = set()
        for f in faces:
            for a,b in zip(f,f[1:]+f[:1]):
                if (b,a) in boundary:
                    boundary.remove((b,a))
                else:
                    boundary.add((a,b))
        back = [tuple(v+count for v in reversed(f)) for f in faces]
        edges = [(b,a,a+count,b+count) for a,b in sorted(boundary)]
        self.add('mosaic','mosaic',skin+[p-self.normal*.055 for p in skin],faces+back+edges)

    def seat(self, x, z, relief):
        hit = self.surface.ray_cast(self.point(x,1,z), -self.normal, 3)[0]
        assert hit is not None, (x,z)
        return hit + self.normal*relief

    def letters(self, source, name, scale):
        # Retain the actual two source inscriptions, including their apostrophe.
        obj = bpy.data.objects[source]
        # Do not ship print-quality font tessellation for 18 cm house numbers.
        font = obj.data if obj.type == 'FONT' else None
        if font:
            resolution = font.resolution_u
            font.resolution_u = 4
            bpy.context.view_layer.update()
        try:
            deps = bpy.context.evaluated_depsgraph_get()
            mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
        finally:
            if font:
                font.resolution_u = resolution
                bpy.context.view_layer.update()
        for vertex in mesh.vertices:
            relative = obj.matrix_world @ vertex.co - self.origin
            x, depth = relative.dot(self.axis), relative.dot(self.normal)
            z = relative.z if source == TITLE else 3.87+(relative.z-3.765)*1.23
            vertex.co = self.seat(x*scale,z,.010 + 3*(depth-.001))
        mesh.materials.clear()
        mesh.materials.append(self.materials['gilt'])
        mesh.update()
        new = bpy.data.objects.new(PREFIX+name,mesh)
        self.collection.objects.link(new)
        return new

    def sunburst(self):
        # The gold sun sits just below the keystone with a fringe of narrow rays.
        for i in range(-6,7):
            angle = i*.178
            size = (.69 if i%2 == 0 else .55) - .013*abs(i)
            def tip(t, length):
                return length*sin(t), 4.63-length*cos(t)
            left, right = tip(angle-.087,.249), tip(angle+.087,.249)
            middle = tip(angle, size)
            # Follow the round soffit in three sections along each ray.
            for j in range(3):
                def point(start, section):
                    f = section/3
                    return tuple(a+(b-a)*f for a,b in zip(start,middle))
                ring = [point(left,j),point(right,j),point(right,j+1)]
                if j<2:
                    ring.append(point(left,j+1))
                self.inlay(ring)
        self.inlay([(-.218,4.536),(.218,4.536),(.189,4.459),(.091,4.394),(-.091,4.394),(-.189,4.459)])

    def inlay(self, polygon):
        m = len(polygon)
        area = sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(polygon,polygon[1:]+polygon[:1]))
        if area < 0:
            polygon = polygon[::-1]
        vertices = [self.seat(x,z,d) for d in (.006,.018) for x,z in polygon]
        faces = [tuple(range(m)),tuple(reversed(range(m,m*2)))]
        faces.extend((i,i+m,(i+1)%m+m,(i+1)%m) for i in range(m))
        self.add('gilt','gilt',vertices,faces)

    def doors(self):
        d = recess(DOOR_HALF)
        # Narrow painted leaves with framed, raised lower panels. Glass and
        # the central meeting rail occupy different openings in the timber.
        for side in (-1,1):
            def leaf(key, x1,x2, back,front, z1,z2):
                lo,hi = sorted((side*x1,side*x2))
                self.panel(key,lo,hi,d+back,d+front,z1,z2)
            for left,right in ((.005,.092),(.66,.765)):
                leaf('wood',left,right,-.082,.012,SILL,2.73)
            for base,top in ((SILL,.403),(1.28,1.493),(2.62,2.73)):
                leaf('wood',.092,.66,-.082,.012,base,top)
            leaf('wood',.092,.66,-.07,-.025,.403,1.28)
            leaf('wood',.147,.605,-.025,.022,.47,1.21)
            for x in (.115,.62):
                leaf('wood',x,x+.016,-.025,.002,.437,1.246)
            for z in (.427,1.244):
                leaf('wood',.112,.64,-.025,.002,z,z+.019)
            leaf('glass',.092,.66,-.048,-.026,1.493,2.62)
            leaf('gilt',.017,.096,.012,.026,1.274,1.934)
            for z in (1.37,1.86):
                leaf('gilt',.048,.074,.026,.112,z,z+.029)
            leaf('gilt',.043,.079,.096,.126,1.37,1.889)
            leaf('wood',.766,.813,-.081,.062,SILL,2.76)
        self.panel('wood',-.81,.81,d-.111,d+.08,2.73,2.789)
        self.panel('glass',-.765,.765,d-.046,d-.022,2.789,2.963)
        # A short return behind the glass gives the reflections a dark interior
        # to sit against. Only the two steps documented in the access guide are shown.
        self.panel('step',-.809,.809,-1.35,d,.095,SILL)
        self.panel('step',-.809,.809,-1.69,-1.35,.095,.372)
        self.panel('step',-.809,.809,-2.1,-1.69,.095,.524)
        self.panel('lining',-1.93,1.93,-2.15,-2.101,.06,3.09)
        for side in (-1,1):
            a,b = sorted((side*.809,side*.90))
            self.panel('lining',a,b,-2.1,d-.06,.06,2.99)
        self.panel('lining',-1.708,1.708,-2.11,d-.10,2.985,3.02)

    def shoulders(self):
        # Glass stops either side of the door. The red granite and lower lip
        # follow the same ellipse right out to the retained piers.
        first = asin(.765/RADIUS)
        for s in (-1,1):
            def curve(key,start,end,z1,z2,offset,thickness,divisions=12):
                self.arc(key,s*start,s*end,z1,z2,offset,thickness,divisions)
            curve('plinth', first,pi/2,-.058,1.373,-.148,.148)
            curve('plinth', first,pi/2,1.373,1.433,-.151,.182)
            curve('glass', .703,pi/2,1.433,2.865,-.058,.029)
            if s < 0:
                # Pale inner blind visible behind the right sidelight.
                curve('step',.712,1.531,1.445,2.841,-.156,.012)
            curve('stone',first,.703,1.433,2.865,-.143,.139,4)
            curve('bronze',.695,.716,1.433,2.865,-.081,.089,1)
            curve('bronze',.704,pi/2,2.855,2.914,-.118,.124)
            curve('lining',first,pi/2,2.914,3.003,-.160,.163)
            a,b = sorted((s*1.80,s*1.944))
            self.panel('lining',a,b,-2.10,.41,1.34,3.02)
            # Blind side wall, seat and capping over the covered lobby.
            self.panel('stone',*sorted((s*1.64,s*1.764)),.50,.64,1.433,2.87)
            self.panel('plinth',*sorted((s*1.64,s*1.764)),.50,.64,-.049,1.433)
            # Both signs are visible in the estate photo. No guessed text.
            x = s*2.02
            width = .23 if s>0 else .34
            self.panel('gilt' if s>0 else 'lining', x-width/2,x+width/2,.716,.744,1.51,1.93)
            if s<0:
                self.panel('wood', x+.046,x+.136,.744,.752,1.804,1.89)
                self.panel('step', x-.114,x+.135,.745,.757,1.698,1.718)
            else:
                self.panel('lining', x-.067,x+.067,.744,.755,1.684,1.706)
        self.arc('lining',-first,first,2.963,3.00,-.073,.096)
        self.panel('lining',-.782,.782,-.99,-.727,2.962,2.99)

    def steps(self):
        # Fit the curved landing within the returns. Avoid the old full-width
        # tread which crossed both rails and continued underneath the piers.
        def tread(width, shoulder, crown, bottom, top):
            front = [(width*cos(i*pi/20), shoulder+crown*sin(i*pi/20)) for i in range(21)]
            sides = [(-width,recess(width)+.015)]
            for i in range(1,8):
                x = -width+(width-DOOR_HALF)*i/7
                sides.append((x,recess(x)+.015))
            self.footprint('step',front+sides+[(-x,d) for x,d in reversed(sides)],bottom,top)
        tread(1.495,.446,.499,-.06,.12)
        tread(1.327,.344,.372,.12,SILL)
        # Flush landing at the timber sill, with the rectangular green mat.
        self.panel('step',-.77,.77,-.86,-.74,.013,SILL)
        self.panel('green',-.643,.643,-.713,.036,SILL,.231)
        for x in (-.585,.57):
            self.panel('step',x,x+.015,-.659,-.023,.231,.235)
        for z in (-.664,-.025):
            self.panel('step',-.585,.585,z,z+.015,.231,.235)
        for side in (-1,1):
            stations = [(.718,1.208),(.86,1.209),(1.05,1.207),(1.195,1.191),
                        (1.34,1.14),(1.49,1.048),(1.58,.976)]
            def rail(t,z,inset=.142):
                return self.point(side*(RADIUS-inset)*sin(t),RIM-(DEPTH-inset)*cos(t),z)
            for a,b in zip(stations,stations[1:]):
                self.tube('bronze','bronze',rail(*a),rail(*b),.027)
            for i in (0,3,6):
                t,z = stations[i]
                self.tube('bronze','bronze',rail(t,z),rail(t,z-.035,-.038),.018)
                self.tube('gilt','gilt',rail(t,z-.031,.019),rail(t,z-.035,-.011),.048)


    def pediment(self):
        # A broken pediment is open at the centre light. Its two wings
        # rest on the scrolls and granite cheeks, not on the sash glazing.
        for s in (-1,1):
            def block(key,lo,hi,back,front,z1,z2):
                self.panel(key,*sorted((s*lo,s*hi)),back,front,z1,z2)
            block('plinth',1.744,2.32,.585,.706,.354,1.415)
            block('stone',1.744,2.32,.592,.718,1.426,2.898)
            block('stone',1.843,2.16,.377,.686,3.124,4.63)
            block('stone',1.792,2.208,.37,.755,4.516,4.655)
            block('stone',1.814,2.18,.441,.721,3.194,3.66)
            block('stone',1.864,2.086,.614,.717,4.116,4.515)
            # Each strip is a closed solid and overlaps the underside of
            # the original curved moulding. The centre window stays clear.
            upper, lower = [], []
            for i in range(13):
                x=.553+1.45*i/12
                upper.append((s*x,3.21+sqrt(2.323**2-x*x)))
                lower.append((s*x,3+sqrt(2.053**2-x*x)))
            profile = upper + lower[::-1]
            if s>0:
                profile.reverse()
            count=len(profile)
            points = [self.point(x,d,z) for d in (.117,.563) for x,z in profile]
            faces = [tuple(range(count)),tuple(reversed(range(count,2*count)))]
            faces.extend((i,i+count,(i+1)%count+count,(i+1)%count) for i in range(count))
            self.add('stone','stone',points,faces)

    def build(self):
        self.dome()
        self.sunburst()
        self.doors()
        self.shoulders()
        self.steps()
        self.pediment()
        parts = self.finish()
        parts.append(self.letters(TITLE,'kings_chambers',.977))
        parts.append(self.letters(NUMBERS,'numbers',1.61))
        for obj in parts:
            obj['buildingCode']='KGS'
            obj['scope']=SCOPE
        return parts


def verify_fit():
    bpy.context.view_layer.update()
    origin, u, n = portal_basis()
    group = bpy.data.collections[OWNER]
    deps = bpy.context.evaluated_depsgraph_get()
    trees = {o.name:(BVHTree.FromObject(o,deps),o.matrix_world.inverted()) for o in group.all_objects
             if not o.hide_render and o.type=='MESH'}
    for name in REPLACED:
        assert bpy.data.objects[name].hide_render and name not in trees, name

    def probe(key, x, z, depth):
        start = origin+u*x+n*2+UP*z
        hits = []
        for name,(tree,inv) in trees.items():
            point,_,_,distance = tree.ray_cast(inv@start, inv.to_3x3()@-n, 6)
            if point is not None:
                hits.append((distance,name))
        distance,name = min(hits)
        assert name==PREFIX+key and abs(2-distance-depth)<.013, (key,x,z,sorted(hits)[:3])

    for side in (-1,1):
        probe('wood',side*.31,.81,-.745)
        probe('glass',side*.31,1.90,-.793)
        probe('gilt',side*.051,1.75,-.641)
        probe('glass',side*.31,2.83,-.789)
        probe('stone',side*.945,2.23,-.683)
        probe('glass',side*1.21,2.18,-.532)
        probe('glass',side*1.52,2.18,-.184)
        probe('plinth',side*1.11,.61,-.571)
    probe('gilt',2,1.73,.744)
    probe('lining',-2,1.73,.744)
    probe('step',0,.14,.716)
    probe('step',0,.08,.945)
    probe('mosaic',0,3.20,-.908)
    probe('gilt',.07,4.43,-.223)
    dome = trees[PREFIX+'mosaic'][0]
    for label in ('numbers','kings_chambers'):
        for v in group.objects[PREFIX+label].data.vertices:
            hit = dome.ray_cast(v.co,-n,.025)[0]
            assert hit is not None and .009 < (v.co-hit).length < .018, label
    glass = group.objects[PREFIX+'glass']
    material = glass.data.materials[0]
    assert material['webClosedGlazing'] and abs(material['webOpacity']-.285)<1e-5
    assert len(components(glass))==5
    for name in ('glass','mosaic','plinth','step','wood'):
        mesh = bmesh.new()
        mesh.from_mesh(group.objects[PREFIX+name].data)
        assert all(e.is_manifold and e.is_contiguous for e in mesh.edges)
        mesh.free()
    return dict(visibleProbes=22, closedGlazingShells=5, externalSteps=2, internalSteps=2,
                letteringOnActualSurface=True, streetGlassOpacity=.285, bilateralRails=True)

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
    assert delta < 2000, delta
    print('KGS fit',fit,'net triangles',delta,flush=True)

    directory = STAGE/'kgs'
    directory.mkdir(exist_ok=True,parents=True)
    component = directory/'component.blend'
    bpy.data.libraries.write(str(component),set(additions),fake_user=True,compress=True)
    file = directory/'audit.json'
    materials = {mat for obj in additions for mat in obj.data.materials}
    write(file, dict(
        version=361, building='KGS', destinationCollection=OWNER, baselineSha256=BASE_SHA,
        componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
        addedObjects=[obj.name for obj in additions],archivedObjects=REPLACED,changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
        replacementMaterialBindings={obj.name:list(obj.data.materials.keys()) for obj in additions},
        reusedMaterialGraphs={m.name:material_fingerprint(m) for m in materials if m.name in previous_materials},
        newMaterialGraphs={m.name:material_fingerprint(m) for m in materials if m.name not in previous_materials},
        sourceHashes={path:sha(ROOT/path) for path in SOURCES},sourceUrls=[*SOURCES.values(),*REFERENCES],
        scope=SCOPE,fit=fit,netTriangles=delta,
        limitations='Measured against the existing arch. Profile, stair depths, fittings, '
                    'finishes and the shallow entry behind the glass are photographic estimates.'))
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=[('KGS',file.relative_to(ROOT).as_posix(),OWNER)],version=361,scope=SCOPE)
    previous,current = read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key] = previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audit = read(STAGE/'kgs/audit.json')
    assert audit['sourceHashes']=={path:sha(ROOT/path) for path in SOURCES}
    assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
    prior = read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,
        [('KGS',SimpleNamespace(verify_fit=verify_fit),None)],{'KGS':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result = read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

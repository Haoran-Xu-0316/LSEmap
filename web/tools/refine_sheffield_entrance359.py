"""Register the Sheffield Street doors to the mesh between two Jatoba screens."""
import sys
from math import atan2, cos, sin, radians
from pathlib import Path
from types import SimpleNamespace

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
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT/'result/blender/v358-verified/LSE_campus_detailed_v358.blend'
BASE_SHA = '17c10522bb00440cde4cc43ea47db2ef3a67df371f5a1d271378f04264679672'
PRIOR = BASE.parent/'stage358'
MODEL = BASE.parent.with_name('v359-verified')/'LSE_campus_detailed_v359.blend'
STAGE = MODEL.parent/'stage359'
BOOK = ROOT/'data/collections/cowdray333/property-handbook-2026.pdf'
PHOTOS = ROOT/'data/collections/saw-entrance-2026'
SOURCES = [r['page'] for r in read(PHOTOS/'sources.json')['sources']] + [
    'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=39']
SCOPE = 'Sheffield Street glazed entrance, paired timber leaves, threshold, visible lobby and two V supports.'
OWNER = 'SAW_EXTERIOR'
PREFIX = 'SAW359_'
# Faces refer only to the fingerprinted source. Keep the surrounding UV islands,
# upper curtain, canopy lattice and glass, including the uneven fold at the eaves.
REMOVALS = {
    'panes': ('SAW292_central_return_entrance_glazing', 32, [10, 12]),
    'mullions': ('SAW276_Rebuilt_SAW_D5_curtain82_central_return_mullions', 198, range(66, 72)),
    'seal': ('SAW276_Rebuilt_SAW_D5_curtain82_central_return_seal', 198, range(66, 72)),
    'canopy': ('SAW276_Rebuilt_SAW_NEXT_central_canopy_steel', 156, range(120, 156)),
}
ARCHIVE = [row[0] for row in REMOVALS.values()]
O = Vector((-59.969970703125, 9.372614860534668, 0))
U = Vector((-.7245429158210754, -.6892297863960266, 0))
V = Vector((.6892297863960266, -.7245429158210754, 0))
UP = Vector((0, 0, 1))
# Footings bear on the two different street slab elevations. Head coordinates
# use the ends of the four existing rafters, not a horizontal bounding plane.
SUPPORTS = [
    ((-7.923, 1.951, .050), [(-9.004, 1.946, 3.851), (-6.448, 1.642, 5.754)]),
    ((-2.642, 1.154, .024), [(-5.172, 1.490, 6.705), (-1.313, .795, 9.558)]),
]


def world(x, depth, height):
    return O + x*U + depth*V + height*UP


def cut_opening():
    retained = []
    for key, (name, total, remove) in REMOVALS.items():
        source = bpy.data.objects[name]
        obj = source.copy()
        obj.name = PREFIX + 'retained_' + key
        obj.data = source.data.copy()
        obj.data.name = obj.name
        obj['originalObject'] = name
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        mesh.faces.ensure_lookup_table()
        assert len(mesh.faces) == total
        bmesh.ops.delete(mesh, geom=[mesh.faces[i] for i in remove], context='FACES')
        assert len(mesh.faces) == total - len(remove)
        mesh.to_mesh(obj.data)
        mesh.free()
        obj.data.update()
        bpy.data.collections[OWNER].objects.link(obj)
        retained.append(obj)
    return retained


class Entrance(RoomGeometry):
    def __init__(self):
        self.collection = bpy.data.collections[OWNER]
        self.prefix = PREFIX
        self.batches, self.solid_proof = {}, {}
        self.angle = atan2(U.y, U.x)
        self.materials = {key: bpy.data.materials[name] for key, name in {
            'timber': 'SAW_V82_jatoba', 'shade': 'SAW292_jatoba_screen_brown',
            'steel': 'SAW_NEXT_D2_steel_red', 'bronze': 'CKK291_satin_bronze',
            'seal': 'SAW_V82_seal', 'mat': 'PAN201_R226_cushion',
            'glass': 'SAW292_Sheffield_entrance_glazing_clear',
            'stone': 'CON208_neutral_gray_granite', 'light': 'CON_V68_light',
        }.items()}

    def panel(self, key, x0, x1, back, front, sill, top):
        assert x1 > x0 and front > back and top > sill
        center = world((x0+x1)/2, (back+front)/2, (sill+top)/2)
        self.box(key, key, center, (x1-x0, front-back, top-sill), self.angle)

    def pane(self, corners):
        # Two-sided single sheet like the neighbouring curtain. No second
        # overlapping surface or double attenuation through the door.
        vertices, faces = self.batches.setdefault(('glass', 'glass'), ([], []))
        faces.append(tuple(range(len(vertices), len(vertices)+4)))
        vertices.extend(corners)

    def reveal(self):
        # The shell leans both in plan and in elevation. The reveals span from
        # the retained four corners to a plumb recessed door jamb on each side.
        for (low, high, jamb, inner) in [
            ((-5.5359, .1073), (-6.0118, -.0846), -5.495, -5.418),
            ((-3.2247, .1995), (-3.6911, .0018), -3.720, -3.797),
        ]:
            self.panel('timber', min(jamb, inner), max(jamb, inner), -.209, -.092, .071, 3.385)
            sign = 1 if jamb < inner else -1
            for i in range(2):
                def ring(z, front):
                    t = (z-.035)/3.38
                    x, d = [a+t*(b-a) for a, b in zip(low, high)]
                    return [world(x, d + front, z), world(jamb, -.126 + front, z)]
                z0, z1 = (.060, 2.823) if i == 0 else (2.823, 3.414)
                points = [pt for z in (z0, z1) for front in (-.022, .022) for pt in ring(z, front)]
                # Split both warped skins along the same diagonal so the thin
                # reveal cannot turn inside out when Blender triangulates it.
                faces = [(0,2,3,1), (4,5,7,6), (0,1,5), (0,5,4),
                         (1,3,7,5), (2,6,7), (2,7,3), (2,0,4,6)]
                if (points[1]-points[0]).cross(points[2]-points[0]).z < 0:
                    faces = [tuple(reversed(f)) for f in faces]
                self.add('shade', 'shade', points, faces)
            for z in (.28, 1.52, 2.50):
                base = inner - sign*.024
                self.tube('bronze', 'bronze', world(base,-.083,z), world(base,-.083,z+.105), .016)
        self.panel('timber', -5.418,-3.797, -.210,-.092, 2.708,2.823)
        self.panel('timber', -5.418,-3.797, -.208,.012, 3.352,3.406)
        self.pane([world(x,-.148,z) for x,z in [(-5.418,2.82),(-5.418,3.37),(-3.797,3.37),(-3.797,2.82)]])

    def leaf(self, hinge, swing):
        # One leaf open toward the court, one closed. Handle and bottom shoe
        # move with the leaf rather than sitting on the curtain plane.
        a = radians(swing)
        width = .804
        def local(x, d, z):
            return world(hinge + x*cos(a)-d*sin(a), -.139+x*sin(a)+d*cos(a), z)
        def rail(key, left, right, sill, top, depth=.066):
            self.box(key, key, local((left+right)/2,0,(sill+top)/2),
                     (right-left,depth,top-sill), self.angle+a)
        rail('timber',0,.055,.090,2.70)
        rail('timber',width-.07,width,.090,2.70)
        rail('timber',.055,width-.07,.090,.232)
        rail('timber',.055,width-.07,2.62,2.70)
        rail('stone',0,width,.085,.161,.072)
        self.pane([local(x,0,z) for x,z in [(.055,.232),(.055,2.62),(.734,2.62),(.734,.232)]])
        for s in (-1,1):
            for z in (.88,1.55):
                self.tube('bronze','bronze',local(.771,s*.031,z),local(.771,s*.105,z),.011)
            self.tube('bronze','bronze',local(.771,s*.105,.84),local(.771,s*.105,1.59),.015)

    def inner_bay(self):
        self.panel('stone',-5.557,-3.682,-.31,.52, -.048,.073)
        for offset in (.14,.207,.274):
            self.panel('bronze',-5.39,-3.82,offset,offset+.014,.073,.077)
        self.panel('mat',-5.58,-3.61,-3.27,-.31,.001,.072)
        self.panel('seal',-5.62,-3.57,-3.35,-3.27,0,3.48)
        self.panel('shade',-5.62,-3.57,-3.27,-.208,3.394,3.48)
        for x0,x1 in [(-5.62,-5.49),(-3.73,-3.57)]:
            self.panel('shade',x0,x1,-3.27,-.209,0,3.394)
            self.panel('bronze',x0+.024,x1-.024,-3.23,-.23,.071,.21)
        self.panel('light',-4.90,-4.30,-1.96,-1.73,3.363,3.394)
        # Only the short area visible through the doorway is modelled.
        for x in (-5.38,-4.63,-3.88):
            self.panel('timber',x,x+.045,-3.27,-3.192,.06,2.9)
        self.panel('timber',-5.38,-3.835,-3.27,-3.19,2.9,2.963)

    def assembly(self):
        self.reveal()
        self.leaf(-5.414, 73)
        self.leaf(-3.801, 180)
        self.inner_bay()
        for (x,d,z), heads in SUPPORTS:
            self.panel('steel', x-.103,x+.103,d-.09,d+.09,z-.009,z+.086)
            for offset, head in zip((-.038,.038), heads):
                self.tube('steel','steel',world(x+offset,d,z+.068),world(*head),.072)
        return cut_opening() + self.finish()

def verify_fit():
    bpy.context.view_layer.update()
    group = bpy.data.collections[OWNER]
    assert all(bpy.data.objects[n].hide_render for n in ARCHIVE)
    for n in ['SAW292_Sheffield_jatoba_louvres', 'SAW276_Rebuilt_GLASS181_SAW_NEXT_central_canopy_glass']:
        assert n in group.objects and not group.objects[n].hide_render
    active = [obj for obj in group.objects if not obj.hide_render and obj.type=='MESH']
    deps = bpy.context.evaluated_depsgraph_get()
    trees = {obj.name: (BVHTree.FromObject(obj, deps),obj.matrix_world.inverted()) for obj in active}
    probes = []
    def first(position, direction, limit, target):
        hits = []
        for name, (tree, inv) in trees.items():
            _,_,_,distance = tree.ray_cast(inv@position,inv.to_3x3()@direction,limit)
            if distance is not None:
                hits.append((distance,name))
        distance, name = min(hits,default=(0,'missing'))
        assert name == PREFIX+target,(tuple(position),target,hits[:6])
        probes.append(target)
        return distance

    # The old central mullion, seal and glass must all leave the open aperture.
    for x in (-5.03, -4.92, -4.78, -4.66):
        for height in (.41, 1.48, 2.47):
            distance = first(world(x, .85, height), -V, 4.5, 'seal')
            assert abs(distance-4.12)<.002
    first(world(-4.22,.78,1.75), -V,1.2,'glass')
    first(world(-4.65,.85,3.1), -V,1.2,'glass')
    first(world(-4.81,.24,.6), -UP,.9,'stone')
    first(world(-4.81,-1.6,.7), -UP,.9,'mat')
    first(world(-4.8,-1.8,2.45), UP,1.1,'light')
    first(world(-5.05,.30,1.73), -U,.5,'glass')
    first(world(-4.64,.82,2.78), -V,1.2,'timber')
    # Every support reaches its own canopy rafter and slab.
    canopy, inv = trees[PREFIX+'retained_canopy']
    for foot, heads in SUPPORTS:
        first(world(*foot)+.009*UP, UP,.25,'steel')
        for head in heads:
            assert canopy.find_nearest(inv@world(*head))[3] < .044
    return dict(probes=probes, clearRays=12, timberLeaves=2, retainedFinGroups=3,
                canopyLegs=4, canopyAnchors=4, exposedDoorAngleDegrees=73,
                sourceFacesRemoved={k:len(row[-1]) for k,row in REMOVALS.items()})


def sources():
    refs = [BOOK, PHOTOS/'sheffield-entrance.jpg', PHOTOS/'lse-campus-tour.webp', PHOTOS/'sources.json']
    return {p.relative_to(ROOT).as_posix():sha(p) for p in refs}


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
    folder = STAGE/'saw'
    folder.mkdir(parents=True, exist_ok=True)
    component = folder/'component.blend'
    old = [bpy.data.objects[n] for n in ARCHIVE]
    old_triangles = triangle_count(old)
    additions = Entrance().assembly()
    for obj in additions:
        obj['buildingCode']='SAW'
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
        version=359,building='SAW',destinationCollection=OWNER,baselineSha256=BASE_SHA,
        componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
        addedObjects=list(bindings),archivedObjects=ARCHIVE,changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
        replacementMaterialBindings=bindings,replacementFontBindings=fonts,
        reusedMaterialGraphs={m.name:material_fingerprint(m) for obj in additions for m in obj.data.materials},
        sourceHashes=sources(),sourceUrls=SOURCES,scope=SCOPE,fit=fit,netTriangles=delta,
        limitations='Lateral placement, doorway dimensions, opening angle and canopy footing positions are estimates. '
                    'The bounded reveal does not document a full interior plan.'))
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=[('SAW',(folder/'audit.json').relative_to(ROOT).as_posix(),OWNER)],
              version=359,scope=SCOPE)
    previous,current=read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key]=previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audit=read(STAGE/'saw/audit.json')
    assert audit['sourceHashes']==sources()
    assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
    prior=read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,
        [('SAW',SimpleNamespace(verify_fit=verify_fit),None)],{'SAW':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result=read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

"""Register the shared PAN/FAW doorway to the street, from the 2026 estate photographs.

The existing plan sets the opening, two drum axes and planter pockets. The
shallow foyer is a street-facing study only. Its depth and the fit-out behind
the doors are estimates, separate from the two buildings' teaching rooms.
"""
from math import atan2, cos, sin, tau
from pathlib import Path
from random import Random
from types import SimpleNamespace
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
from public_interior_objects import public_interior_objects
from refine_cbg_roof_garden323 import mound, surface
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT/'result/blender/v356-verified/LSE_campus_detailed_v356.blend'
BASE_SHA = '2d73a6ab49eabbacba8fd23d1a5e1d57d8da73edc726a03666793cf1b457cedc'
PRIOR = BASE.parent/'stage356'
MODEL = BASE.parent.with_name('v357-verified')/'LSE_campus_detailed_v357.blend'
STAGE = MODEL.parent/'stage357'
FRAME = ROOT/'result/blender/stage88/tower-entry-audit.json'
PLANTERS = ROOT/'result/blender/pan256/audit.json'
BOOK = ROOT/'data/collections/cowdray333/property-handbook-2026.pdf'
TOUR = ROOT/'data/建筑图片/PAN_Pankhurst House/01_建筑实拍/tower_photos_round4_tower_round4_tour_p16_0.png'
ENTRY = ROOT/'result/blender/pankhurst-return307/evidence/2816957697-preview.jpg'
HANDBOOK = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf'
SOURCES = [HANDBOOK+'#page=22', HANDBOOK+'#page=33',
           'https://info.lse.ac.uk/current-students/your-first-weeks/assets/documents/Self-Guided-Campus-Tour.pdf#page=16',
           'https://www.shutterstock.com/image-photo/london-uk-may-05-2026-entrance-2816957697']
SCOPE = 'Shared entrance to Pankhurst and Fawcett Houses, fascia, transoms, two revolving drums and visible foyer.'
PREFIX, OWNER = 'PAN357_', 'PAN_EXTERIOR'
ARCHIVE = ['PAN_D5_entry88_revolving_door_rings', 'PAN_D3_entrance_sign', 'PAN_D3_entrance_sign.001']
DRUMS = (5.15, 8.30)
FRAME_DATA = read(FRAME)['frame']
O, U, V = [Vector(FRAME_DATA[k]) for k in ('origin','right','outward')]
UP = Vector((0, 0, 1))
FLOOR, CEILING = .093, 3.67


def world(x, depth, height):
    return O + U*x + V*depth + UP*height


class Entrance(RoomGeometry):
    """Batch by finish. Reuse the campus materials, including single-pass glass."""
    def __init__(self):
        self.collection = bpy.data.collections[OWNER]
        self.prefix = PREFIX
        self.batches, self.solid_proof = {}, {}
        self.angle = atan2(U.y,U.x)
        self.materials = {role:bpy.data.materials[name] for role,name in {
            'glazing':'GLASS181_shell_PAN166_entry_reflective_clear_glass',
            'steel':'PAN_V88_dark_door_frame', 'charcoal':'PAN_D3_dark',
            'red':'PAN_D3_red', 'amber':'PAN_D3_yellow', 'white':'MAR_V48_LSE_white_sides',
            'brushed':'PAN201_R226_metal', 'backing':'PAN201_R226_grid',
            'floor':'PAN201_R226_carpetA', 'plaster':'PAN201_R226_cabinet',
            'lit':'CKK291_warm_linear_lighting', 'dark':'PAN201_R226_cushion',
            'leaves':'MAR349_leaves', 'shade':'MAR349_leaves_deep', 'tip':'MAR349_leaves_lime',
        }.items()}

    def panel(self, material, x0, x1, d0, d1, z0, z1):
        assert x0 < x1 and d0 < d1 and z0 < z1
        center = world((x0+x1)/2, (d0+d1)/2, (z0+z1)/2)
        self.box(material, material, center, (x1-x0,d1-d0,z1-z0), self.angle)

    def ring(self, x, z0, z1, inner, outer, material):
        # Four continuous strips replace the separate closed radial blocks.
        sides = 48
        vertices, faces = [], []
        for i in range(sides):
            a = tau*i/sides
            for r,z in [(inner,z0),(outer,z0),(outer,z1),(inner,z1)]:
                vertices.append(world(x+r*cos(a), -.75+r*sin(a), z))
            for j in range(4):
                n, k = (i+1)%sides, (j+1)%4
                faces.append((4*i+j,4*n+j,4*n+k,4*i+k))
        self.add(material,material,vertices,faces)

    def doorway(self):
        for x in DRUMS:
            self.ring(x,.094,.186,1.056,1.17,'steel')
            self.ring(x,3.114,3.355,1.056,1.17,'steel')
            # A thin drum lid shades the moving wings without blocking the doorway.
            outline = [world(x+1.06*cos(tau*i/48),-.75+1.06*sin(tau*i/48),0).xy for i in range(48)]
            self.prism('charcoal','charcoal',outline,3.305,.048)
            self.panel('glazing',x-1.193,x+1.193,-.164,-.136,3.363,3.69)
            self.panel('steel',x-1.198,x+1.198,-.129,.007,3.355,3.392)
        # Slim dark caps to the existing shopfront mullions; no extra full-height panes.
        for x in (1.435,2.465,3.92,6.38,7.07,9.53,10.75):
            self.panel('charcoal',x-.042,x+.042,.017,.054,.121,3.68)
        self.panel('steel',1.41,2.49,.016,.074,3.155,3.28)
        self.panel('brushed',2.282,2.309,-.042,-.015,.975,1.398)
        for z in (1.01,1.365):
            self.panel('brushed',2.28,2.31,-.125,-.042,z-.013,z+.013)
        # Back the open expanded-metal mesh instead of filling its apertures.
        self.panel('backing',.056,11.756,.481,.486,3.799,4.425)
        for x in (2.398,4.737,7.076,9.415):
            self.panel('brushed',x-.007,x+.007,.493,.504,3.8,4.42)
        self.panel('amber',.054,11.765,.481,.494,3.757,3.798)
        self.panel('amber',.405,11.426,-.12,.48,3.655,3.68)

    def lobby(self):
        # Follow the angled glazing return instead of spanning the adjacent street.
        boundary = [(0,-.125),(11.59,-.125),(11.59,-6.56),(-5.33,-6.56),(-5.33,-5.946)]
        corners = [world(x,d,0).xy for x,d in boundary]
        self.prism('floor','floor',corners,.027,FLOOR-.027)
        self.prism('plaster','plaster',corners,CEILING,.14)
        self.panel('dark',-5.33,11.59,-6.56,-6.44,FLOOR,CEILING)
        self.panel('charcoal',11.425,11.59,-6.44,-.132,FLOOR,CEILING)
        self.panel('charcoal',-5.33,-5.24,-6.44,-5.96,FLOOR,CEILING)
        self.panel('dark',3.79,9.68,-2.53,-.127,FLOOR,.0938)
        for x in (2.0,5.15,8.30,10.43):
            self.panel('lit',x-.205,x+.205,-3.92,-3.844,3.65,CEILING)
            self.panel('lit',x-.072,x+.072,-2.233,-2.089,3.65,CEILING)
        # The approach photograph shows a red lined reception recess and pale counter.
        self.panel('red',-4.24,3.68,-6.44,-6.24,FLOOR,CEILING)
        self.panel('red',-4.24,3.68,-6.24,-3.52,3.34,CEILING)
        for x in (-4.24,3.5):
            self.panel('red',x,x+.18,-6.24,-3.52,FLOOR,3.34)
        self.panel('plaster',-2.8,1.86,-6.24,-6.176,1.14,3.09)
        self.panel('red',-3.86,3.04,-5.05,-4.32,FLOOR,1.095)
        self.panel('white',-3.935,3.113,-5.107,-4.248,1.095,1.16)
        self.panel('steel',-3.86,3.04,-4.32,-4.306,.095,.206)
        for x in (-1.48,1.39):
            self.panel('dark',x-.06,x+.06,-4.812,-4.729,1.16,1.27)
            self.panel('charcoal',x-.256,x+.256,-4.824,-4.761,1.27,1.573)
            self.panel('lit',x-.416,x+.416,-5.50,-5.40,3.314,3.34)
        for x in (4.6,7.97,10.06):
            self.panel('plaster',x,x+.31,-6.435,-6.128,FLOOR,CEILING)

    def plants(self):
        # Keep all three seat caps clear and grow only from the retained soil.
        rng=Random(357)
        for x,d,z,spread in [(1.8,4.4,.634,.29),(4.8,3.5,.56,.44),(6.,2.2,.56,.22)]:
            for i in range(8):
                a = tau*i/8
                p = world(x+.206*cos(a),d+spread*sin(a),z+.01)
                mound(self,('shade','leaves','tip','leaves')[i%4],p,.225,.216,
                      rng.uniform(.31,.56),[rng.uniform(.84,1.16) for _ in range(6)])
        # Curving palm blades in the large central planter.
        for i in range(17):
            a = i*2.4
            length = rng.uniform(.21,.49)
            rise = rng.uniform(.46,.83)
            path = []
            for t in (0.,.31,.64,1.):
                p = world(4.8+length*cos(a)*t,3.5+length*sin(a)*t,.57+rise*(1.68*t-.73*t*t))
                width = .004+.047*sin(t*3.14159265)
                side = (U*sin(a)-V*cos(a))*width
                path.extend((p-side,p+side))
            key = 'tip' if i%3==0 else 'leaves'
            surface(self,key,key,path,[(j,j+1,j+3,j+2) for j in (0,2,4)])

    def caption(self, name, text, pos, along, upwards, width, ink, thickness):
        # Use the campus typeface. Keep the sign editable in the native scene.
        data = bpy.data.curves.new(PREFIX+name, type='FONT')
        data.body = text
        data.align_x = data.align_y = 'CENTER'
        data.font = bpy.data.objects[ARCHIVE[1]].data.font
        data.resolution_u = 3
        data.extrude = thickness
        data.materials.append(self.materials[ink])
        obj = bpy.data.objects.new(PREFIX+name,data)
        self.collection.objects.link(obj)
        bpy.context.view_layer.update()
        data.size *= width / obj.dimensions.x
        obj.matrix_world = Matrix.Translation(pos) @ Matrix(
            (along,upwards,along.cross(upwards))).transposed().to_4x4()
        return obj

    def signs(self):
        self.panel('steel',10.656,10.91,.492,.51,4.045,4.347)
        # The tall white strokes occupy most of the red square.
        logo = self.caption('mark','LSE',world(10.779,.554,4.21),-U,UP,.283,'white',.004)
        logo.scale.y *= 1.81
        title = self.caption('name','Pankhurst House and Fawcett House',
                             world(7.354,.524,4.122),-U,UP,6.093,'charcoal',.031)
        # A movable banner on the first angled bay, as in the campus tour.
        along = Vector((-8.503913,5.585047,0)).normalized()
        normal = along.cross(UP)
        post = O + along*3.22 + normal*.328
        self.box('steel','steel',post+UP*.054,(.495,.37,.06),atan2(along.y,along.x))
        self.tube('steel','steel',post+UP*.084,post+UP*3.39,.022)
        centre = post + along*.495 + UP*1.849
        self.box('red','red',centre,(.938,.026,2.995),atan2(along.y,along.x))
        banner = [self.caption('flag_'+str(i), word,
                   post + along*s + UP*(3.216-width/2) + normal*.015,-UP,along,width,'white',.002)
                  for i,(word,s,width) in enumerate([('PANKHURST',.703,1.337),('HOUSE',.442,.765)])]
        for shift in (.0,.26):
            for sign in (-1,1):
                self.tube('white','white',post+along*(.45+shift)+UP*.88+normal*.019,
                          post+along*(.31+shift)+UP*(.88+sign*.13)+normal*.019,.017)
        return [title,logo,*banner]

    def assemble(self):
        self.doorway()
        self.lobby()
        self.plants()
        lettering = self.signs()
        return self.finish()+lettering


def verify_fit():
    bpy.context.view_layer.update()
    group = bpy.data.collections[OWNER]
    active = [obj for obj in group.objects if not obj.hide_render]
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    assert all(bpy.data.objects[k].name in group.objects and not bpy.data.objects[k].hide_render
               for k in ['PAN256_horizontal_diamond_entrance_mesh','PAN308_silver_return_fascia',
                         'PAN166_PAN_D3_revolving_glass_wings','PAN_D5_entry88_door_push_bars'])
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

    for x in DRUMS:
        first(world(x,1,3.529),-V,1.3,'357_glazing')
        first(world(x,1,3.272),-V,1.3,'357_steel')
        first(world(x,1,.139),-V,1.3,'357_steel')
        first(world(x,-2.184,1.5),UP,3,'357_lit')
    for x in (1.,2.73,4.45,8.92,10.63):
        first(world(x,-3.06,1.9),-UP,2,'357_floor')
        first(world(x,-3.06,1.9),UP,2.5,'357_plaster')
    first(world(2.45,-3.02,.81),-V,2,'357_red')
    first(world(2.45,-3.02,1.127),-V,2,'357_white')
    first(world(1.97,1,1.81),-V,1.27,'door_glazing')
    first(world(2.3,1,1.17),-V,1.27,'357_brushed')
    first(world(7.92,.68,3.778),-V,.28,'357_amber')
    first(world(10.61,.8,4.32),-V,.4,'PAN_D3_LSE_sign')
    for name in ('name','mark'):
        obj = bpy.data.objects[PREFIX+name]
        points = [obj.matrix_world@Vector(c)-O for c in obj.bound_box]
        xx = [q.dot(U) for q in points]
        heights = [q.z for q in points]
        if name=='name':
            assert 4.0<min(xx)<4.5 and 10.31<max(xx)<10.535,(min(xx),max(xx))
            assert min(heights)>3.794 and max(heights)<4.421,(min(heights),max(heights))
        else:
            assert min(xx)>10.589 and max(xx)<10.969 and min(heights)>4.018 and max(heights)<4.402
    return {'frontSurfaceChecks':len(probes),'hits':sorted(set(probes)),'drums':2,
            'transoms':2,'plantingPockets':3,'signFaces':4,'existingSilverScreen':True,
            'receptionDepthEstimate':4.25}


def sources():
    return {p.relative_to(ROOT).as_posix():sha(p)
            for p in (Path(__file__).resolve(),FRAME,PLANTERS,BOOK,TOUR,ENTRY)}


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
    folder = STAGE/'pan'
    folder.mkdir(parents=True, exist_ok=True)
    component = folder/'component.blend'
    old = [bpy.data.objects[n] for n in ARCHIVE]
    old_triangles = triangle_count(old)
    additions = Entrance().assemble()
    for obj in additions:
        obj['buildingCode']='PAN'
        obj['scope']=SCOPE
    for obj in old:
        assert not obj.hide_render
        obj.hide_render=True
        set_layer_hidden(obj,True)
    fit = verify_fit()
    delta = triangle_count(additions)-old_triangles
    print('Entrance probes',fit,'Net triangles',delta,flush=True)
    assert delta < 2600,delta
    bpy.data.libraries.write(str(component),set(additions),fake_user=True,compress=True)
    bindings = {obj.name:list(obj.data.materials.keys()) for obj in additions}
    fonts = {obj.name:{r:getattr(obj.data,r).name for r in ('font','font_bold','font_italic','font_bold_italic')}
             for obj in additions if obj.type=='FONT'}
    write(folder/'audit.json',dict(
        version=357,building='PAN',destinationCollection=OWNER,baselineSha256=BASE_SHA,
        componentPath=component.relative_to(ROOT).as_posix(),componentSha256=sha(component),
        addedObjects=list(bindings),archivedObjects=ARCHIVE,changedObjects=[],
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in additions},
        replacementMaterialBindings=bindings,replacementFontBindings=fonts,
        reusedMaterialGraphs={m.name:material_fingerprint(m) for obj in additions for m in obj.data.materials},
        sourceHashes=sources(),sourceUrls=SOURCES,scope=SCOPE,fit=fit,netTriangles=delta,
        limitations='Depth, dimensions, shading and planting are estimated. The entrance banner is movable. '
                    'A public-facing recess does not establish the full ground-floor layout.'))
    integrate(base=BASE,destination=MODEL,proof=STAGE,baseline_proof=PRIOR,
              reports=[('PAN',(folder/'audit.json').relative_to(ROOT).as_posix(),OWNER)],
              version=357,scope=SCOPE)
    previous,current=read(PRIOR/'building-refinement.json'),read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key]=previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audit=read(STAGE/'pan/audit.json')
    assert audit['sourceHashes']==sources()
    assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
    prior=read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE,BASE_SHA,MODEL,STAGE,
        [('PAN',SimpleNamespace(verify_fit=verify_fit),None)],{'PAN':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    result=read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__=='__main__':
    build()

"""Model the photographed entrance stair and third-floor Sheffield Street link."""

from dataclasses import dataclass
import json
from math import cos, isclose, pi, sin
from pathlib import Path
import sys
from typing import Callable

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_cowdray_shopfront333 import block
from refine_plaza_cafe335 import render_views, visible_finish
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'result/blender/v337-verified/LSE_campus_detailed_v337.blend'
BASE_SHA = 'bf15d30a827f8542af7adeee46525204455e631373d9a79a80c9eecc06d62341'
DATA = ROOT/'data/collections/portsmouth-circulation338/sources.json'
WIDTH, RISER, TREAD = 1.025, .171, .324
FIRST_TREAD, STRAIGHT_COUNT = .92, 11
TURN = FIRST_TREAD + STRAIGHT_COUNT*TREAD
LANDING, RAMP_RUN, RAMP_RISE = 1.27, 1.26, .16
DOOR_ANGLE = 69*pi/180
DOWN = (0, 0, -1)


def source_hashes(photos):
    source = read(DATA)
    hashes = {DATA.relative_to(ROOT).as_posix():sha(DATA)}
    for name in photos:
        path = DATA.parent/name
        digest = sha(path)
        assert digest == source['photos'][name][1], name
        hashes[path.relative_to(ROOT).as_posix()] = digest
    return source, hashes


def palette(g):
    for mat in tuple(g.materials.values()):
        bpy.data.materials.remove(mat)
    g.materials.clear()
    colors = {
        'wall': ((.644, .631, .598), .83, 0),
        'trim': ((.803, .788, .740), .64, 0),
        'ceiling': ((.820, .811, .770), .85, 0),
        'stair_blue': ((.049, .082, .128), .73, 0),
        'threshold': ((.292, .269, .220), .79, 0),
        'sand_floor': ((.297, .241, .172), .71, 0),
        'non_slip': ((.033, .031, .029), .88, 0),
        'rail_oak': ((.119, .044, .015), .43, 0),
        'metal': ((.461, .450, .414), .44, .60),
        'navy': ((.012, .030, .113), .57, 0),
        'olive': ((.085, .083, .064), .56, 0),
        'slate': ((.306, .332, .341), .77, 0),
        'ink': ((.027, .030, .030), .74, 0),
        'red': ((.480, .019, .023), .61, 0),
        'white_sign': ((.821, .825, .772), .62, 0),
    }
    for name, (color, roughness, metal) in colors.items():
        mat = visible_finish(g, name, name, color, roughness, metal)
        if name not in {'stair_blue', 'sand_floor'}:
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        position = nodes.new('ShaderNodeTexCoord')
        grain = nodes.new('ShaderNodeTexNoise')
        grain.inputs['Scale'].default_value = 91 if name == 'stair_blue' else 167
        ramp = nodes.new('ShaderNodeValToRGB')
        for stop, multiplier in zip(ramp.color_ramp.elements, (.72, 1.22), strict=True):
            stop.color = (*(value*multiplier for value in color), 1)
        links.new(position.outputs['Object'], grain.inputs['Vector'])
        links.new(grain.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], nodes['Principled BSDF'].inputs['Base Color'])


def winder_point(angle):
    dx, dy = cos(angle), sin(angle)
    radius = WIDTH/max(dx, dy)
    return radius*dx, TURN+radius*dy


def first_stair(g):
    block(g, 'lower_floor', 'stair_blue', 0, WIDTH, -.05, FIRST_TREAD, -.12, 0)
    block(g, 'recessed_entry_sill', 'threshold', .133, .893, -.18, -.05, -.14, 0)
    block(g, 'left_stair_wall', 'wall', -.136, 0, -.08, TURN, -.14, 4.40)
    block(g, 'right_stair_wall', 'wall', WIDTH, WIDTH+.14, -.08, TURN+WIDTH, -.14, 4.40)
    block(g, 'winder_back_wall', 'wall', -1.19, WIDTH+.14, TURN+WIDTH, TURN+WIDTH+.132, -.14, 4.40)
    block(g, 'return_wall', 'wall', -1.19, -.136, TURN-.13, TURN, 2.34, 4.40)
    for i in range(STRAIGHT_COUNT):
        start = FIRST_TREAD + i*TREAD
        top = (i+1)*RISER
        block(g, 'straight_treads', 'stair_blue', 0, WIDTH, start, start+TREAD, -.045, top)
        block(g, 'black_anti_slip', 'non_slip', .024, WIDTH-.024, start+.012, start+.074, top, top+.004)
        g.tube('rounded_metal_nosings', 'metal', (.013, start+.002, top-.014),
               (WIDTH-.013, start+.002, top-.014), .014)
        for left, right in ((0, .015), (WIDTH-.015, WIDTH)):
            block(g, 'white_stair_strings', 'trim', left, right, start, start+TREAD, top, top+.075)

    for j in range(3):
        a, b = j*pi/6, (j+1)*pi/6
        p, q = winder_point(a), winder_point(b)
        outline = [(0,TURN),p]
        if j == 1:
            outline.append((WIDTH, TURN+WIDTH))
        outline.append(q)
        top = (STRAIGHT_COUNT+j+1)*RISER
        g.prism('winder_treads', 'stair_blue', outline, -.045, top+.045)
        start = Vector((.043*cos(a), TURN+.043*sin(a), top-.013))
        end = Vector((*p, top-.013)).lerp(start, .025)
        g.tube('rounded_metal_nosings', 'metal', start, end, .013)
    high = (STRAIGHT_COUNT+3)*RISER
    block(g, 'upper_landing', 'stair_blue', -1.19, 0, TURN, TURN+WIDTH, high-.15, high)
    block(g, 'upper_blue_door', 'navy', -1.231, -1.18, TURN+.087, TURN+WIDTH-.087, high, high+2.05)
    for first, last in ((TURN,TURN+.087),(TURN+WIDTH-.087,TURN+WIDTH)):
        block(g, 'landing_door_jambs', 'trim', -1.251, -1.18, first, last, high, high+2.05)
    block(g, 'landing_door_head', 'wall', -1.251, -1.18, TURN, TURN+WIDTH, high+2.05, 4.62)

    rail_y0, rail_y1 = FIRST_TREAD, TURN+.05
    rail_x = WIDTH-.084
    for a, b in ((.45, rail_y0), (rail_y0,rail_y1)):
        g.tube('continuous_right_timber_handrail', 'rail_oak',
               (rail_x, a, rail_height(a)), (rail_x, b, rail_height(b)), .027)
    for y in (1.00, 1.78, 2.59, 3.40, 4.14):
        z = rail_height(y)-.025
        g.tube('handrail_wall_brackets', 'metal', (rail_x, y, z), (WIDTH+.001, y, z-.029), .013)
    block(g, 'service_cabinet', 'slate', WIDTH-.128, WIDTH, .15, .536, .81, 1.20)
    block(g, 'cabinet_recess', 'ink', WIDTH-.133, WIDTH-.128, .22, .458, 1.008, 1.103)
    block(g, 'landing_light', 'white_sign', .038, .26, TURN+WIDTH-.05, TURN+WIDTH, 3.43, 3.62)


def rail_height(y):
    return 1.04+max(y-FIRST_TREAD, 0)*RISER/TREAD


def ramp_slab(g):
    underside = [(0,0,-.10), (LANDING,0,-.10), (LANDING,RAMP_RUN,-.10), (0,RAMP_RUN,-.10)]
    surface = [(0,0,0), (LANDING,0,0), (LANDING,RAMP_RUN,RAMP_RISE), (0,RAMP_RUN,RAMP_RISE)]
    g.add('continuous_cast_ramp', 'sand_floor', underside+surface,
          [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)])


def door_pose(u, depth, z):
    return (1.117+u*cos(DOOR_ANGLE)-depth*sin(DOOR_ANGLE),
            .020+u*sin(DOOR_ANGLE)+depth*cos(DOOR_ANGLE), z)


def door_lettering(g):
    for index, (text, height) in enumerate((('Through to',1.391),('Sheffield Street',1.353))):
        name = g.prefix+f'wayfinding_line_{index+1}'
        lettering = bpy.data.curves.new(name,'FONT')
        lettering.body, lettering.size, lettering.resolution_u = text,.021,2
        lettering.materials.append(g.materials['ink'])
        obj = bpy.data.objects.new(name,lettering)
        g.collection.objects.link(obj)
        obj.location = door_pose(-.654,-.031, height)
        obj.rotation_euler = (pi/2,0,DOOR_ANGLE)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.convert(target='MESH')
        obj.select_set(False)


def blue_link(g):
    block(g, 'portsmouth_corridor_floor', 'sand_floor', 0, LANDING, -3.50, -.56, -.10, 0)
    block(g, 'blue_approach_landing', 'stair_blue', 0, LANDING, -.56, 0, -.10, 0)
    ramp_slab(g)
    block(g, 'ramp_top_landing', 'sand_floor', -.92, LANDING, RAMP_RUN, 2.45, .044, RAMP_RISE)
    block(g, 'door_threshold_strip', 'non_slip', .150, 1.120, -.032, 0, -.012, .003)
    block(g, 'low_passage_left_wall', 'wall', -.133, 0, -3.50, RAMP_RUN, -.10, 2.60)
    block(g, 'right_corridor_wall', 'wall', LANDING, LANDING+.14, -3.50, 2.45, -.10, 2.70)
    block(g, 'turn_skirting_wall', 'wall', -.92, -.133, RAMP_RUN-.142, RAMP_RUN, RAMP_RISE-.11, 2.72)
    block(g, 'upper_door_wall', 'wall', -.92, LANDING+.14, 2.45, 2.58, RAMP_RISE-.11, 2.72)
    block(g, 'portsmouth_ceiling', 'ceiling', -.13, LANDING+.14, -3.5, 1.26, 2.56, 2.68)
    block(g, 'upper_ceiling', 'ceiling', -.92, LANDING+.14, 1.26, 2.59, 2.62, 2.75)
    for a, b in ((0,.153),(1.117,LANDING)):
        block(g, 'link_door_reveal', 'trim', a, b, -.048, .067, .005, 2.12)
    block(g, 'link_door_head', 'trim', .153, 1.117, -.048, .067, 2.125, 2.22)
    g.box('open_blue_door', 'navy', door_pose(-.455, 0, 1.065), (.91,.047,2.105), DOOR_ANGLE)
    g.box('blue_door_push_plate', 'metal', door_pose(-.792, -.026, 1.27), (.048,.008,.414), DOOR_ANGLE)
    g.box('link_direction_sign', 'white_sign', door_pose(-.54,-.026,1.39), (.273,.009,.22), DOOR_ANGLE)
    g.box('link_direction_arrow_plate', 'red', door_pose(-.633,-.032,1.446), (.052,.006,.049), DOOR_ANGLE)
    block(g, 'navy_upper_door', 'navy', .257, 1.078, 2.414, 2.450, RAMP_RISE, 2.246)
    block(g, 'navy_side_door', 'navy', -.943, -.920, 1.397, 2.219, RAMP_RISE, 2.246)
    for first, last in ((1.26,1.397),(2.219,2.45)):
        block(g, 'side_door_jambs', 'trim', -1.044, -.920, first, last, RAMP_RISE, 2.246)
    block(g, 'side_door_head', 'wall', -1.044, -.920, 1.26, 2.45, 2.246, 2.72)
    for left, right in ((0,.018),(LANDING-.018,LANDING)):
        block(g, 'low_baseboards', 'trim', left, right, -3.5, -.050, 0, .106)
    for left, right in ((0,.018),(LANDING-.018,LANDING)):
        g.add('raked_ramp_baseboards','trim',
              [(x,y,h+z) for z in (0,.106) for x,y,h in
               ((left,0,0),(right,0,0),(right,RAMP_RUN,RAMP_RISE),(left,RAMP_RUN,RAMP_RISE))],
              [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
    block(g, 'upper_skirting', 'trim', -.918, 0, 1.26, 1.278, RAMP_RISE, RAMP_RISE+.10)
    block(g, 'reader_case', 'slate', LANDING-.023, LANDING, -.256, -.185, 1.160, 1.277)
    block(g, 'brass_skirt_socket', 'metal', -.65, -.59, 1.279, 1.287, .207, .237)
    door_lettering(g)


def floor_hit(tree, x, y, target):
    point, normal, _, _ = tree.ray_cast((x,y,target+.24), DOWN, .44)
    assert point is not None and normal.z > .96 and isclose(point.z,target,abs_tol=.00002), (x,y,target)


def stair_fit(tree):
    steps = tree('straight_treads')
    for i in range(STRAIGHT_COUNT):
        for x in (.23,.78):
            floor_hit(steps, x, FIRST_TREAD+(i+.55)*TREAD, (i+1)*RISER)
    turn = tree('winder_treads')
    for j in range(3):
        a = (j+.5)*pi/6
        floor_hit(turn, .61*cos(a), TURN+.61*sin(a), (STRAIGHT_COUNT+j+1)*RISER)
    floor_hit(tree('upper_landing'), -.54, TURN+.54, (STRAIGHT_COUNT+3)*RISER)
    brackets = tree('handrail_wall_brackets')
    for y in (1.00,1.78,2.59,3.40,4.14):
        assert brackets.ray_cast((WIDTH+.015,y,rail_height(y)-.052),(-1,0,0),.12)[0] is not None
    return {'straightTreads': STRAIGHT_COUNT, 'winders': 3, 'verifiedTreadLandings': 26,
            'riserMetres': RISER, 'treadMetres': TREAD, 'railBrackets': 5}


def link_fit(tree):
    ramp = tree('continuous_cast_ramp')
    for x in (.23,.63,1.04):
        for y in (.07,.36,.71,1.18):
            floor_hit(ramp, x, y, RAMP_RISE*y/RAMP_RUN)
    floor_hit(tree('blue_approach_landing'), .49, -.24, 0.)
    floor_hit(tree('ramp_top_landing'), .47, RAMP_RUN+.052, RAMP_RISE)
    floor_hit(tree('ramp_top_landing'), -.73, 1.91, RAMP_RISE)
    for x in (.33,.51,.68):
        for role in ('link_door_reveal','open_blue_door','right_corridor_wall','low_passage_left_wall'):
            assert tree(role).ray_cast((x,-.23,1.1),(0,1,0),1.72)[0] is None
        assert tree('upper_skirting').ray_cast((x,1.05,RAMP_RISE+.06),(0,1,0),.36)[0] is None
    return {'rampSurfaceProbes': 12, 'landingProbes': 3, 'clearApproachProbes': 12,
            'unobstructedLandingProbes': 3,'estimatedRunMetres': RAMP_RUN, 'estimatedRiseMetres': RAMP_RISE}


@dataclass(frozen=True)
class Study:
    code: str
    name: str
    label: str
    scope: str
    photos: tuple
    views: tuple
    author: Callable
    fit: Callable
    lights: tuple
    primary: bool = False

    @property
    def COLLECTION(self):
        return f'{self.code}338_{self.name.upper().replace("-","_")}'

    @property
    def scene(self):
        return self.COLLECTION+'_STUDY'

    @property
    def OUT(self):
        return BASE.parent.parent/f'{self.name}338'

    @property
    def PROOF_STATUS(self):
        return f'passed-{self.name}-room-reopen'

    def gallery(self):
        def web(p):
            return [p[0],p[2],-p[1]]
        views = []
        for name,label,position,target,fov in self.views:
            view = {'code':self.code,'name':name,'label':label,
                    'view':{'position':web(position),'target':web(target),'fov':fov}}
            if not self.primary:
                view['spaceId'] = self.name
            views.append(view)
        return views

    def verify_fit(self):
        objects = tuple(bpy.data.collections[self.COLLECTION].objects)
        prefix = self.COLLECTION+'_'
        trees = {o.name.removeprefix(prefix):ray_tree(o) for o in objects}
        fit = self.fit(trees.__getitem__)
        triangles = 0
        for obj in objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            for mat in obj.data.materials:
                assert all(node.type != 'TEX_IMAGE' for node in mat.node_tree.nodes)
        assert 200 < triangles < 1550, triangles
        return fit | {'triangles':triangles,'imageTextures':0}

    def build(self):
        assert sha(BASE) == BASE_SHA
        component = self.OUT/'component.blend'
        assert not component.exists()
        source, hashes = source_hashes(self.photos)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.name, scene.unit_settings.system = self.scene, 'METRIC'
        collection = bpy.data.collections.new(self.COLLECTION)
        scene.collection.children.link(collection)
        collection['roomSample'], collection['roomCode'] = True, self.label
        geo = RoomGeometry(collection,self.COLLECTION+'_')
        palette(geo)
        self.author(geo)
        geo.finish()
        objects = tuple(collection.objects)
        for obj in objects:
            obj['buildingCode'], obj['study'] = self.code, self.label
        bpy.context.view_layer.update()
        fit, views = self.verify_fit(), self.gallery()
        space = {'code':self.code,'id':self.name,'label':self.label,'scope':self.scope,'collection':self.COLLECTION,
                 'interiorStudy':{'kind':'room-sample','label':self.label,'scope':self.scope},
                 'interiorView':views[0]['view'],'gallery':views[0]['name']}
        collection['authoringRecord'] = json.dumps(space,ensure_ascii=False)
        self.OUT.mkdir(parents=True,exist_ok=True)
        bpy.data.libraries.write(str(component),{scene,collection},fake_user=True,compress=True)
        paths = (Path(__file__),)
        hashes.update({path.relative_to(ROOT).as_posix():sha(path) for path in paths})
        write(self.OUT/'audit.json',{
            'version':338,'building':self.code,'destinationCollection':self.COLLECTION,
            'baselineSha256':BASE_SHA,'componentPath':component.relative_to(ROOT).as_posix(),'componentSha256':sha(component),
            'collectionSpec':{'kind':'independent-room','name':self.COLLECTION,'scene':self.scene},
            'addedObjects':[obj.name for obj in objects],'archivedObjects':[],'changedObjects':[],
            'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
            'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
            'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
            'reusedMaterialGraphs':{},'sourceHashes':hashes,'sources':[{'url':source['guide']}],
            'fit':fit,'space':space,'gallerySuggestions':views,
        })
        print(self.name,fit,flush=True)

    def review(self):
        claim = read(self.OUT/'audit.json')
        component = ROOT/claim['componentPath']
        assert sha(BASE)==BASE_SHA and sha(component)==claim['componentSha256']
        assert all(sha(ROOT/path)==digest for path,digest in claim['sourceHashes'].items())
        bpy.ops.wm.open_mainfile(filepath=str(component),load_ui=False)
        scene = bpy.data.scenes[self.scene]
        bpy.context.window.scene = scene
        bpy.context.view_layer.update()
        assert set(scene.objects.keys())==set(claim['addedObjects'])
        assert all(object_fingerprint(bpy.data.objects[name])==digest for name,digest in claim['addedFingerprints'].items())
        assert self.verify_fit()==claim['fit']
        for i, (position, energy) in enumerate(self.lights,1):
            lamp = bpy.data.lights.new(self.COLLECTION+f'_review_light_{i}','AREA')
            lamp.energy, lamp.size = energy, .86
            obj = bpy.data.objects.new(lamp.name,lamp)
            scene.collection.objects.link(obj)
            obj.location = position
        images = render_views(scene,claim['gallerySuggestions'],self.OUT)
        write(self.OUT/'fresh-process-verification.json',{
            'status':self.PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
            'componentSha256':claim['componentSha256'],'fit':claim['fit'],'views':images,
        })


STAIR = Study(
    'POR','por-sheffield-stair','Sheffield Street入口楼梯',
    '按踏勘照片复原入口内的蓝色踏步、金属梯鼻、木扶手和可见转折。踏步沿用踏勘区间，梯宽和转折尺寸按照片估算。',
    ('street-door.jpg','stairs-low.jpg','stairs-middle.jpg','stairs-upper.jpg'),
    (('por-sheffield-stair-interior','入口蓝色楼梯与右侧木扶手',(.49,.27,1.49),(.52,3.57,2.28),56),
     ('por-stair-landing-interior','蓝色踏步转角和上平台',(.62,3.34,2.94),(.35,4.92,2.22),56)),
    first_stair,stair_fit,(((.53,1.18,2.41),47),((.62,3.88,3.64),70)),
)
LINK = Study(
    'SHF','shf-portsmouth-link','三楼Portsmouth Street连通坡道',
    '按踏勘照片还原三楼蓝门、短坡和转角。坡道斜率、走廊长度及绝对楼层标高按照片估算。',
    ('approach-door.jpg','third-floor-side-a.jpg','third-floor-side-b.jpg','third-floor-corridor.jpg'),
    (('shf-portsmouth-link-interior','三楼蓝门与连通坡道',(.52,-1.55,1.53),(.63,.86,.85),50),
     ('shf-portsmouth-landing-interior','坡道至三楼转角',(.62,2.16,1.49),(.46,.41,.51),55)),
    blue_link,link_fit,(((.63,-1.11,2.48),53),((.54,1.84,2.55),64)),True,
)


if __name__=='__main__':
    STAIR.build()
    LINK.build()

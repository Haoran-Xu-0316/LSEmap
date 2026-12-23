"""Rebuild the photographed CKK pavilion terrace on its registered floor."""

from math import cos, radians, sin, tau
from pathlib import Path
from random import Random
from types import SimpleNamespace
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_cbg_roof_garden323 import mound, surface
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v349-verified/LSE_campus_detailed_v349.blend'
BASE_SHA = '24ba5965114dcbf168dfbf66ac29a8ef8c944552b1d36de19b95365d00a47538'
BASE_PROOF = BASE.parent / 'stage349'
NATIVE = BASE.parent.with_name('v350-verified')
OUTPUT = NATIVE / 'stage350'
DESTINATION = NATIVE / 'LSE_campus_detailed_v350.blend'
COMPONENT = OUTPUT / 'ckk-roof-terrace/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
SITE = ROOT / 'result/blender/site_geometry.json'
EVIDENCE = ROOT / 'data/collections/ckk-roof-terrace350/sources.json'
COLLECTION, PREFIX = 'CKK_EXTERIOR', 'CKK350_'
TERRACE = 'CKK_D5_pavilion80_terrace_paving'
PARAPET = 'CKK_D5_pavilion80_parapet_paving'
ARCHIVE = (TERRACE, PARAPET)
SCOPE = 'Photographed stone terrace, paneled parapet, white outdoor seating and planted containers beside the CKK roof pavilion.'

ANGLE = radians(22)
RIGHT = Vector((cos(ANGLE), sin(ANGLE), 0))
ALONG = Vector((-sin(ANGLE), cos(ANGLE), 0))
ORIGIN = Vector((*next(building['center'] for building in read(SITE)['buildings']
                      if building['code']=='CKK'), 0))
UP = Vector((0,0,1))
DECK = 25.12
X0, X1, Y0, Y1 = -15.5, -12.7, -14., 14.
DRAIN = X0 + .078
ROWS = 47
EDGES = (DRAIN, -15.19, -14.618, -14.046, -13.474, -12.902, X1)
TABLE_X = -13.63
TABLE_ROWS = (10.75, 6.45, 2.15, -2.25)
BEDS = ((-13.58, -8.90, .84, 1.52), (-13.55, -11.04, .92, 1.62))
WALK = (-15.34, -14.17)
PALETTE = {
    'pale_gray_stone_1': ((.463,.455,.418), .86),
    'pale_gray_stone_2': ((.492,.482,.445), .87),
    'pale_gray_stone_3': ((.433,.427,.396), .87),
    'pale_gray_stone_4': ((.472,.458,.410), .86),
    'pale_gray_stone_5': ((.460,.451,.415), .88),
    'stone_bedding': ((.251,.243,.215), .96),
    'parapet_joint': ((.337,.333,.306), .92),
    'linear_drain': ((.124,.133,.132), .75),
    'drain_steel': ((.255,.263,.264), .62),
    'white_powder_coat': ((.728,.739,.728), .61),
    'pale_table_top': ((.612,.645,.627), .59),
    'planter_charcoal': ((.187,.190,.171), .82),
    'soil': ((.103,.082,.051), .97),
    'leaves_laurel': ((.123,.242,.072), .89),
    'leaves_moss': ((.205,.314,.083), .88),
    'leaves_warm': ((.269,.346,.086), .88),
}
SLAB_FINISHES = ('pale_gray_stone_1', 'pale_gray_stone_2', 'pale_gray_stone_3', 'pale_gray_stone_4')
LEAF_FINISHES = ('leaves_laurel', 'leaves_moss', 'leaves_warm')


def world(x,y,z):
    return ORIGIN + RIGHT*x + ALONG*y + UP*z


def local(point):
    relative = point-ORIGIN
    return Vector((relative.dot(RIGHT),relative.dot(ALONG),point.z))


def finishes(geometry):
    for key,(color,roughness) in PALETTE.items():
        material = bpy.data.materials.new(PREFIX+key)
        material.use_nodes = True
        material.diffuse_color = (*color,1)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        geometry.materials[key] = material


def box(geometry,family,material,centre,size):
    geometry.box(family,material,world(*centre),size,ANGLE)


def stone_floor(geometry):
    # Original structural footprint and walking datum are retained. The high
    # stone faces sit above a continuous screed which remains visible in joints.
    joint_level = DECK-.012
    box(geometry,'terrace_bedding','stone_bedding',((X0+X1)/2,0,(25+joint_level)/2),
        (X1-X0,Y1-Y0,joint_level-25))
    for row in range(ROWS):
        y0,y1 = (Y0+(Y1-Y0)*i/ROWS for i in (row,row+1))
        for column,(left,right) in enumerate(zip(EDGES,EDGES[1:])):
            x0,x1 = left+.003,right-.003
            y_min,y_max = y0+.003,y1-.003
            variation = (row*7 + column*3 + row//8)%13
            stone = SLAB_FINISHES[(variation+1)%4] if variation<5 else SLAB_FINISHES[0]
            surface(geometry,'terrace_slab_tops',stone,
                    [world(x0,y_min,DECK),world(x1,y_min,DECK),
                     world(x1,y_max,DECK),world(x0,y_max,DECK)],[(0,1,2,3)])
    box(geometry,'continuous_threshold_channel','linear_drain',((X0+DRAIN)/2,0,DECK-.009),
        (DRAIN-X0-.002,Y1-Y0,.006))
    for shift in (-.022,.022):
        box(geometry,'continuous_threshold_rails','drain_steel',((X0+DRAIN)/2+shift,0,DECK-.005),
            (.009,Y1-Y0,.004))


def paneled_parapet(geometry):
    # The inner panel joints are recessed from the stone face. The original
    # parapet exterior, top edge and handrail attachment line are retained.
    inside,outside = -12.795,-12.645
    back = inside+.021
    bottom,top = 25.06,25.94
    box(geometry,'parapet_core','parapet_joint',((back+outside)/2,0,(bottom+top)/2),
        (outside-back,Y1-Y0,top-bottom))
    courses = (bottom,25.341,25.633,top-.025)
    for bay in range(24):
        y0,y1 = (Y0+(Y1-Y0)*i/24 for i in (bay,bay+1))
        for low,high in zip(courses,courses[1:]):
            box(geometry,'parapet_stone_panels','pale_gray_stone_5',((inside+back)/2,(y0+y1)/2,(low+high)/2),
                (back-inside,y1-y0-.004,high-low-.004))
    box(geometry,'parapet_inner_cap','pale_gray_stone_5',((inside+back)/2,0,top-.0125),
        (back-inside,Y1-Y0,.025))


def powder_coated_seating(geometry,y):
    def at(x,dy,z):
        return world(TABLE_X+x,y+dy,DECK+z)

    white = 'white_powder_coat'
    radius = .315
    circle = [tuple(at(radius*cos(i*tau/20),radius*sin(i*tau/20),0))[:2] for i in range(20)]
    geometry.prism('round_cafe_tables','pale_table_top',circle,DECK+.715,.030)
    geometry.tube('table_central_stems',white,at(0,0,.071),at(0,0,.717),.031)
    foot_radius = .239
    for index in range(4):
        angle = index*tau/4
        x, dy = foot_radius*cos(angle), foot_radius*sin(angle)
        geometry.tube('table_spider_bases',white,at(0,0,.078),
                      at(x,dy,.026),.014)
        box(geometry,'seating_glides',white,(TABLE_X+x,y+dy,DECK+.014),(.036,.036,.028))
    for sign in (-1,1):
        chair = sign*.632
        for slat in range(7):
            x = (slat-3)*.051
            box(geometry,'chair_seat_slats',white,(TABLE_X+x,y+chair,DECK+.433),(.027,.377,.026))
            corners = [at(x+dx,chair+sign*offset+dy,z)
                       for offset,z in ((.174,.447),(.235,.821))
                       for dx,dy in ((-.011,-.008),(.011,-.008),(.011,.008),(-.011,.008))]
            geometry.add('chair_back_slats',white,corners,
                         [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
        for x in (-.193,.193):
            geometry.tube('chair_frames',white,at(x,chair+sign*.168,.012),at(x,chair+sign*.233,.836),.016)
            geometry.tube('chair_frames',white,at(x,chair-sign*.197,.012),at(x,chair-sign*.169,.434),.015)
            geometry.tube('chair_frames',white,at(x,chair-sign*.174,.429),at(x,chair+sign*.178,.429),.017)
            for dy in (chair+sign*.168,chair-sign*.197):
                box(geometry,'seating_glides',white,(TABLE_X+x,y+dy,DECK+.007),(.035,.035,.014))
        geometry.tube('chair_frames',white,at(-.193,chair+sign*.235,.837),
                      at(.193,chair+sign*.235,.837),.015)


def planter_boxes(geometry):
    rng = Random(350)
    for index,(x,y,width,length) in enumerate(BEDS):
        height,wall = .44,.042
        for sign in (-1,1):
            box(geometry,'roof_planters','planter_charcoal',(x+sign*(width-wall)/2,y,DECK+height/2),
                (wall,length,height))
            box(geometry,'roof_planters','planter_charcoal',(x,y+sign*(length-wall)/2,DECK+height/2),
                (width-2*wall,wall,height))
        box(geometry,'roof_planter_soil','soil',(x,y,DECK+.306),(width-2*wall,length-2*wall,.178))
        for k in range(10):
            dy = (k//2/4-.5)*(length-.35)
            dx = (-1 if k%2 else 1)*width*.193
            centre = world(x+dx,y+dy,DECK+.394)
            seeds = [rng.uniform(.82,1.17) for _ in range(7)]
            mound(geometry,LEAF_FINISHES[(k+index)%3],centre,
                  rng.uniform(.218,.301),rng.uniform(.252,.308),rng.uniform(.28,.57),seeds)


def build_geometry():
    geometry = RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    finishes(geometry)
    stone_floor(geometry)
    paneled_parapet(geometry)
    for y in TABLE_ROWS:
        powder_coated_seating(geometry,y)
    planter_boxes(geometry)
    objects = geometry.finish()
    for obj in objects:
        if any(material.name.startswith(PREFIX+'leaves_') for material in obj.data.materials):
            for face in obj.data.polygons:
                face.use_smooth = True
    return objects


def tree(objects):
    vertices,faces = [],[]
    for obj in objects:
        offset = len(vertices)
        vertices.extend(local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices)
        faces.extend(tuple(offset+i for i in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices,faces)


def verify_fit():
    collection = bpy.data.collections[COLLECTION]
    objects = [obj for obj in collection.objects if obj.name.startswith(PREFIX)]
    terrace = bpy.data.objects[TERRACE]
    original = [local(terrace.matrix_world @ v.co) for v in terrace.data.vertices]
    for axis,limits in enumerate(((X0,X1),(Y0,Y1),(25.,DECK))):
        assert all(abs(fn(v[axis] for v in original)-value)<.00003 for fn,value in zip((min,max),limits))
    tops = [obj for obj in objects if 'terrace_slab_tops' in obj.name]
    assert sum(len(obj.data.polygons) for obj in tops)==ROWS*(len(EDGES)-1)
    floor = tree(tops)
    down = Vector((0,0,-1))
    floor_probes = [
        ((left+right)/2,Y0+(row+.5)*(Y1-Y0)/ROWS)
        for left,right in zip(EDGES,EDGES[1:]) for row in range(ROWS)
    ]
    feet = [(TABLE_X+dx,y+dy) for y in TABLE_ROWS
            for dx,dy in ((.239,0),(-.239,0),(0,.239),(0,-.239),
                          *((x,s*(.632+d)) for x in (-.193,.193)
                            for s in (-1,1) for d in (-.197,.168)))]
    feet.extend((x+sx*(w/2-.022),y+sy*(l/2-.022)) for x,y,w,l in BEDS
                for sx,sy in ((-1,-1),(-1,1),(1,-1),(1,1)))
    for x,y in [*floor_probes,*feet]:
        hits = [floor.ray_cast(Vector((x+dx,y+dy,DECK+.035)),down,.05)[0]
                for dx,dy in ((0,0),(.012,0),(-.012,0),(0,.012),(0,-.012))]
        assert any(p is not None and abs(p.z-DECK)<.00008 for p in hits), (x,y)
    added = tree(objects)
    retained = tree(obj for obj in collection.all_objects if obj.type=='MESH'
                    and not obj.hide_render and not obj.name.startswith(PREFIX))
    furniture = [obj for obj in objects if any(material.name in
                 {PREFIX+name for name in ('pale_table_top','white_powder_coat','planter_charcoal',
                                           'soil',*LEAF_FINISHES)} for material in obj.data.materials)]
    assert all(local(obj.matrix_world @ vertex.co).x>WALK[1]
               for obj in furniture for vertex in obj.data.vertices)
    route_probes = 0
    for x in (WALK[0],sum(WALK)/2,WALK[1]):
        for z in (DECK+.095,DECK+.95,DECK+1.85):
            ray = (Vector((x,Y0+.18,z)),Vector((0,1,0)),Y1-Y0-.36)
            for scene in (added,retained):
                hit = scene.ray_cast(*ray)[0]
                assert hit is None,(x,z,hit)
            route_probes += 1
    area = sum(face.area for obj in tops for face in obj.data.polygons)
    triangles = sum(face.loop_total-2 for obj in objects for face in obj.data.polygons)
    assert 73<area<77 and triangles<7000,(area,triangles)
    return {'terraceDatumMetres':DECK,'slabs':len(floor_probes),'stoneAreaSquareMetres':round(area,3),
            'footSupportProbes':len(feet),'unobstructedRouteWidthMetres':round(WALK[1]-WALK[0],2),
            'routeProbes':route_probes,'roundTables':len(TABLE_ROWS),'slattedChairs':2*len(TABLE_ROWS),
            'planters':len(BEDS),'authoredTriangles':triangles}


def source_hashes():
    files = [EVIDENCE,SITE,*(ROOT / ref['file'] for ref in read(EVIDENCE)['references'] if 'file' in ref)]
    return {path.relative_to(ROOT).as_posix():sha(path) for path in files}


def baseline():
    record = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert sha(BASE)==BASE_SHA==record['sourceModelSha256']==proof['sourceModelSha256']
    assert proof['roomMembershipsProtected']==65
    return record


def build():
    previous = baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    material_names = set(bpy.data.materials.keys())
    objects = build_geometry()
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
    fit = verify_fit()
    COMPONENT.parent.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),compress=True,fake_user=True)
    write(AUDIT,{'version':350,'building':'CKK','destinationCollection':COLLECTION,'scope':SCOPE,
                 'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
                 'componentSha256':sha(COMPONENT),'addedObjects':[obj.name for obj in objects],
                 'archivedObjects':list(ARCHIVE),'changedObjects':[],'fit':fit,
                 'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
                 'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name])
                                      for name in sorted(set(bpy.data.materials.keys())-material_names)},
                 'sourceHashes':source_hashes(),'limitations':read(EVIDENCE)['limitations']})
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,version=350,
              reports=[('CKK',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],scope=SCOPE)
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key] = previous[key]
    write(path,record)


def verify_campus():
    previous,audit = baseline(),read(AUDIT)
    assert sha(COMPONENT)==audit['componentSha256'] and source_hashes()==audit['sourceHashes']
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,
                             [('CKK',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'CKK':audit},protected_independent_rooms=previous['retainedIndependentRooms'])


if __name__=='__main__':
    build()

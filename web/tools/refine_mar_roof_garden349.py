"""Build the photographed planting and seating on Marshall's retained roof deck."""

from math import atan2, cos, sin, tau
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
from refine_cbg_roof_garden323 import mound
from refine_mar_exterior174 import U, local, world
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v348-verified/LSE_campus_detailed_v348.blend'
BASE_SHA = '022e506c98e44d080e832523c4166dcf7c9d69080d2a6ce1a4c64a36d7d5852c'
BASE_PROOF = BASE.parent / 'stage348'
NATIVE = BASE.parent.with_name('v349-verified')
OUTPUT = NATIVE / 'stage349'
DESTINATION = NATIVE / 'LSE_campus_detailed_v349.blend'
COMPONENT = OUTPUT / 'mar-roof-garden/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
EVIDENCE = ROOT / 'data/collections/mar-roof-garden349/sources.json'
COLLECTION, PREFIX = 'MAR_EXTERIOR', 'MAR349_'
SCOPE = 'Photographed rectangular planters, planted trees and green terrace seating on the retained north roof deck.'
DECK = 32.88
ANGLE = atan2(U.y, U.x)
ARCHIVE = ['MAR_V115_retained_D5_V25_' + name for name in (
    'terrace_planters', 'terrace_soil', 'terrace_tree_stems',
    'terrace_leaves0', 'terrace_leaves1', 'terrace_leaves2',
)]
PAVERS = ('MAR188_trim_V115_retained_D5_V25_terrace_pavers', 'MAR188_terrace_paver_infill')
# Footprints are fitted to the existing roof. The photographs provide the forms,
# planting character and finish, without surveying individual furniture locations.
BEDS = ((-25.1, 15.75, 3.60, 2.15), (-22.0, 11.75, 3.20, 2.02), (15.75, 15.05, 4.05, 2.25))
ROUND_BED = (20.75, 13.65, .66)
TABLES = ((-20.7, 15.12), (20.58, 15.93))
AISLES = ((-28.4, -17.9, 17.82), (12.75, 22.7, 17.77))
PALETTE = {
    'planter': ((.49, .48, .425), .79),
    'rim': ((.57, .56, .51), .64),
    'recess': ((.139, .137, .111), .87),
    'soil': ((.103, .076, .048), .98),
    'bark': ((.247, .187, .119), .91),
    'young_bark': ((.302, .253, .170), .91),
    'green_furniture': ((.199, .312, .118), .68),
    'leaves': ((.179, .303, .073), .87),
    'leaves_lime': ((.306, .405, .116), .88),
    'leaves_deep': ((.109, .204, .053), .87),
    'leaves_burgundy': ((.273, .080, .061), .87),
}
GREENS = ('leaves', 'leaves_deep', 'leaves_lime')


def finishes(geometry):
    for key, (color, roughness) in PALETTE.items():
        mat = bpy.data.materials.new(PREFIX + key)
        mat.use_nodes = True
        mat.diffuse_color = (*color, 1)
        shader = mat.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = mat.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        geometry.materials[key] = mat


def box(geometry, family, material, centre, size):
    geometry.box(family, material, world(*centre), size, ANGLE)


def rectangular_bed(geometry, x, y, width, depth):
    height, wall = .44, .062
    for sign in (-1, 1):
        y_edge = y + sign * (depth - wall) / 2
        box(geometry, 'powder_coated_planters', 'planter', (x, y_edge, DECK+height/2), (width, wall, height))
        box(geometry, 'planter_cappings', 'rim', (x, y_edge, DECK+height+.012), (width+.016, wall+.016, .024))
        for shift in (-.26, .26):
            box(geometry, 'planter_drain_slots', 'recess', (x+shift*width, y_edge+sign*(wall/2+.002), DECK+.145),
                (.176, .007, .032))
        x_edge = x + sign * (width - wall) / 2
        box(geometry, 'powder_coated_planters', 'planter', (x_edge, y, DECK+height/2), (wall, depth-2*wall, height))
        box(geometry, 'planter_cappings', 'rim', (x_edge, y, DECK+height+.012), (wall+.016, depth-2*wall-.016, .024))
    box(geometry, 'planting_soil', 'soil', (x, y, DECK+.334), (width-2*wall, depth-2*wall, .14))


def round_bed(geometry, x, y, radius):
    sides = 20
    profile = ((radius, 0), (radius, .55), (radius-.048, .55), (radius-.048, .09))
    vertices = [world(x+r*cos(i*tau/sides), y+r*sin(i*tau/sides), DECK+z)
                for r,z in profile for i in range(sides)]
    faces = [(sides*j+i, sides*j+(i+1)%sides, sides*((j+1)%4)+(i+1)%sides, sides*((j+1)%4)+i)
             for j in range(4) for i in range(sides)]
    geometry.add('round_planter', 'planter', vertices, faces)
    rim = [tuple(world(x+(radius-.048)*cos(i*tau/sides), y+(radius-.048)*sin(i*tau/sides), 0))[:2]
           for i in range(sides)]
    geometry.prism('planting_soil', 'soil', rim, DECK+.32, .14)


def perennial(geometry, rng, x, y, ground, key, width, height):
    mound(geometry, key, world(x, y, ground), width, width*.82, height,
          [rng.uniform(.77, 1.13) for _ in range(7)])


def small_tree(geometry, rng, x, y, soil, height, side):
    roots = (x, y, soil-.018)
    fork = (x+side*.08, y+.03, soil+height*.43)
    geometry.tube('branching_trees', 'bark', world(*roots), world(*fork), .071)
    for dx, dy, length in ((-.52, -.13, .83), (.06, .19, .97), (.43, -.10, .76)):
        crown = (x+side*dx, y+dy, soil+height*length)
        branch = (fork[0]*.39+crown[0]*.61, fork[1]*.39+crown[1]*.61, crown[2]-.25)
        geometry.tube('branching_trees', 'young_bark', world(*fork), world(*branch), .039)
        for index in range(2):
            angle = tau*index/2 + rng.uniform(-.4, .4)
            twig = (crown[0]+cos(angle)*.20, crown[1]+sin(angle)*.21, crown[2]+rng.uniform(-.17,.13))
            geometry.tube('branching_trees', 'young_bark', world(*branch), world(*twig), .015)
            key = GREENS[(index+int(dx>0))%len(GREENS)]
            perennial(geometry, rng, *twig, key, rng.uniform(.40,.56), rng.uniform(.38,.55))


def terrace_seating(geometry, x, y):
    paint = 'green_furniture'
    box(geometry, 'bistro_table_tops', paint, (x, y, DECK+.742), (.69, .67, .032))
    for sx, sy in ((-1,-1), (-1,1), (1,-1), (1,1)):
        geometry.tube('bistro_table_legs', paint, world(x+sx*.269,y+sy*.255,DECK),
                      world(x+sx*.26,y+sy*.246,DECK+.726), .016)
    for sign in (-1, 1):
        cx = x+.655*sign
        for dx in (-.15, -.09, -.03, .03, .09, .15):
            box(geometry, 'slatted_chair_seats', paint, (cx, y+dx, DECK+.455), (.373, .037, .025))
            geometry.tube('raked_chair_slats', paint, world(cx+sign*.172,y+dx,DECK+.46),
                          world(cx+sign*.245,y+dx,DECK+.83), .014)
        for dy in (-.185, .185):
            a, b = world(cx-sign*.19,y+dy,DECK), world(cx-sign*.15,y+dy,DECK+.443)
            c, d = world(cx+sign*.233,y+dy,DECK), world(cx+sign*.169,y+dy,DECK+.443)
            geometry.tube('chair_frames', paint, a, b, .017)
            geometry.tube('chair_frames', paint, c, d, .017)
            geometry.tube('chair_frames', paint, b, d, .017)
            geometry.tube('chair_frames', paint, d, world(cx+sign*.252,y+dy,DECK+.848), .017)
        geometry.tube('chair_frames', paint, world(cx+sign*.252,y-.185,DECK+.848),
                      world(cx+sign*.252,y+.185,DECK+.848), .017)


def build_geometry():
    geometry = RoomGeometry(bpy.data.collections[COLLECTION], PREFIX)
    finishes(geometry)
    rng = Random(349)
    for index, (x, y, width, depth) in enumerate(BEDS):
        rectangular_bed(geometry, x, y, width, depth)
        for shift in (-.24, .23):
            small_tree(geometry, rng, x+shift*width, y+.18, DECK+.404, rng.uniform(2.05,2.42), -1 if shift<0 else 1)
        for column in range(6):
            for side in (-1, 1):
                dx, dy = (column/5-.5)*(width-.72), side*depth*.29
                key = 'leaves_burgundy' if (index+column+side)%7==0 else GREENS[(index+column+side)%3]
                perennial(geometry,rng,x+dx,y+dy,DECK+.398,key,rng.uniform(.235,.36),rng.uniform(.22,.50))
    x, y, radius = ROUND_BED
    round_bed(geometry, x, y, radius)
    for i in range(5):
        a = i*tau/5
        perennial(geometry,rng,x+.265*cos(a),y+.265*sin(a),DECK+.457,GREENS[i%3],.30,.42)
    for x, y in TABLES:
        terrace_seating(geometry, x, y)
    return geometry.finish()


def tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices)
        faces.extend(tuple(offset+i for i in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def verify_fit():
    objects = [obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX)]
    roof = tree(bpy.data.objects[name] for name in PAVERS)
    added = tree(objects)
    retained = tree(obj for obj in bpy.data.collections[COLLECTION].all_objects
                    if obj.type=='MESH' and not obj.hide_render and obj.name not in PAVERS
                    and not obj.name.startswith(PREFIX))
    down = Vector((0,0,-1))
    pads = [(x+sx*(width/2-.1),y+sy*(depth/2-.1)) for x,y,width,depth in BEDS
            for sx,sy in ((0,0),(-1,-1),(-1,1),(1,-1),(1,1))]
    pads.extend((x+shift,y) for x,y in TABLES for shift in (-.86,0,.86))
    pads.append(ROUND_BED[:2])
    for x,y in pads:
        points = [roof.ray_cast(Vector((x+dx,y+dy,DECK+.12)),down,.18)[0]
                  for dx,dy in ((0,0),(.019,0),(-.019,0),(0,.019),(0,-.019))]
        assert any(hit is not None and abs(hit.z-DECK)<.002 for hit in points), (x,y)
    route_probes = 0
    for start,end,y in AISLES:
        for z in (DECK+.11,DECK+1.06,DECK+1.92):
            for margin in (-.56,0,.56):
                ray = Vector((start,y+margin,z)),Vector((1,0,0)),end-start
                for scene in (added,retained):
                    hit = scene.ray_cast(*ray)[0]
                    assert hit is None, (start,end,y,margin,z,hit)
                route_probes += 1
    triangles = sum(p.loop_total-2 for obj in objects for p in obj.data.polygons)
    old_triangles = sum(p.loop_total-2 for name in ARCHIVE for p in bpy.data.objects[name].data.polygons)
    return {'rectangularPlanters':len(BEDS),'roundPlanters':1,'branchingTrees':2*len(BEDS),
            'greenSeatingSets':len(TABLES),'pavingSupportProbes':len(pads),
            'clearPassageWidthMetres':1.12,'clearPassageProbes':route_probes,
            'retiredTriangles':old_triangles,'newTriangles':triangles}


def source_hashes():
    paths = [EVIDENCE, *(ROOT / item['file'] for item in read(EVIDENCE)['references'] if 'file' in item)]
    return {path.relative_to(ROOT).as_posix():sha(path) for path in paths}


def baseline():
    record = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert sha(BASE)==BASE_SHA==record['sourceModelSha256']==proof['sourceModelSha256']
    assert proof['roomMembershipsProtected']==65
    return record


def build():
    previous = baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    materials = set(bpy.data.materials.keys())
    objects = build_geometry()
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
    fit = verify_fit()
    assert fit['newTriangles'] < 8000, fit
    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), compress=True, fake_user=True)
    write(AUDIT, {'version':349,'building':'MAR','destinationCollection':COLLECTION,'scope':SCOPE,
                  'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
                  'componentSha256':sha(COMPONENT),'addedObjects':[obj.name for obj in objects],
                  'archivedObjects':ARCHIVE,'changedObjects':[],'fit':fit,
                  'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
                  'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name])
                                       for name in sorted(set(bpy.data.materials.keys())-materials)},
                  'sourceHashes':source_hashes(),'limitations':read(EVIDENCE)['limitations']})
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,version=349,
              reports=[('MAR',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],scope=SCOPE)
    path = OUTPUT / 'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key] = previous[key]
    write(path, record)


def verify_campus():
    previous, audit = baseline(), read(AUDIT)
    assert sha(COMPONENT)==audit['componentSha256'] and source_hashes()==audit['sourceHashes']
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,
                             [('MAR',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'MAR':audit},protected_independent_rooms=previous['retainedIndependentRooms'])


if __name__=='__main__':
    build()

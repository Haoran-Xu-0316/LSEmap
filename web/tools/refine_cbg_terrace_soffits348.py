"""Rebuild the Centre Building's terrace surface and visible stair ceiling trays."""

from collections import defaultdict
from math import atan2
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
from refine_cbg_lower_louvres287 import parts
from refine_cbg_roof_garden323 import mound, surface
from refine_cbg_upper331 import SquareFace
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'result/blender/v347-verified/LSE_campus_detailed_v347.blend'
BASE_SHA = 'a7398a7e07ad8e27cc18e2f83df0823578f3535a7b469c95ba9792b0db34b635'
BASE_PROOF = BASE.parent/'stage347'
NATIVE = BASE.parent.with_name('v348-verified')
OUTPUT = NATIVE/'stage348'
DESTINATION = NATIVE/'LSE_campus_detailed_v348.blend'
COMPONENT = OUTPUT/'cbg-terrace/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
EVIDENCE = ROOT/'data/collections/cbg-terrace348/sources.json'
MAPPING = ROOT/'result/blender/cbg-georegistration202/rebuild-mapping.json'
COLLECTION = 'CBG_EXTERIOR'
PREFIX = 'CBG348_'
PAVING = 'CBG205_PODIUM_second_floor_terrace_paving'
PLANTERS = 'CBG205_PODIUM_terrace_raised_planter_masses'
FOLIAGE = 'CBG205_PODIUM_terrace_planted_garden_masses'
STAIR_GLASS = 'CBG331_square_tower_stair_wall_glass'
DECK = 'CBG205_PODIUM_registered_podium_floor_roof_plates'
ARCHIVE = [PAVING,PLANTERS,FOLIAGE]
SCOPE = 'Photographed second-floor terrace paving, native planting bays and picnic tables, with red stair ceiling trays registered behind the clear square elevation.'
FOLIAGE_KEYS = ('leaf_olive','leaf_fern','leaf_sage')


class Terrace:
    def __init__(self, facade):
        mapping = read(MAPPING)
        teaching = mapping['houghton_teaching_block']['GIS_polygon_local']
        tower = mapping['tower']['GIS_tower_polygon_local']
        podium = mapping['southern_amenity_podium']['provisional_polygon_local']
        self.a,self.b,self.c,self.d = map(Vector,(teaching[3],teaching[2],tower[3],podium[3]))
        self.length = ((self.a-self.b).length+(self.d-self.c).length)/2
        self.width = ((self.c-self.b).length+(self.d-self.a).length)/2
        self.level = max(point.z for point in facade.coordinates(bpy.data.objects[PAVING]))
        self.angle = atan2(self.a.y-self.b.y,self.a.x-self.b.x)
        assert 37<self.length<40 and 8.9<self.width<10.1 and 8.39<self.level<8.42

    def at(self,u,v):
        return self.b.lerp(self.a,u).lerp(self.c.lerp(self.d,u),v)

    def outline(self,u0,u1,v0,v1):
        return [tuple(self.at(u,v)) for u,v in ((u0,v0),(u1,v0),(u1,v1),(u0,v1))]


def finishes(geometry):
    specs = {
        'paving': ((.659,.639,.572),.89), 'paving_lighter': ((.686,.665,.600),.89),
        'paving_warmer': ((.628,.605,.542),.89), 'paving_shaded': ((.622,.619,.559),.91),
        'joints': ((.311,.299,.267),.95), 'powdercoat': ((.151,.159,.148),.75),
        'soil': ((.086,.074,.049),.98), 'leaf_olive': ((.162,.260,.069),.89),
        'leaf_fern': ((.110,.219,.056),.86), 'leaf_sage': ((.229,.295,.113),.91),
        'timber': ((.360,.262,.165),.83), 'graphite': ((.077,.084,.086),.68),
        'red_ceiling': ((.546,.036,.018),.58), 'deep_red_return': ((.357,.021,.012),.66),
        'linear_light': ((.865,.362,.100),.45), 'downlight': ((.864,.733,.531),.47),
    }
    for key,(color,roughness) in specs.items():
        material=bpy.data.materials.new(PREFIX+key)
        material.use_nodes=True
        node=material.node_tree.nodes.get('Principled BSDF')
        material.diffuse_color=(*color,1.)
        node.inputs['Base Color'].default_value=material.diffuse_color
        node.inputs['Roughness'].default_value=roughness
        if key in ('linear_light','downlight'):
            node.inputs['Emission Color'].default_value=material.diffuse_color
            node.inputs['Emission Strength'].default_value=.85
            material['webEmission']=True
        geometry.materials[key]=material


def pave(geometry, terrace):
    z = terrace.level
    geometry.prism('terrace_grout_bed','joints',terrace.outline(0,1,0,1),z-.074,.064)
    rows,columns=round(terrace.width/.57),round(terrace.length/.91)
    gaps_u,gaps_v=.008/terrace.length,.008/terrace.width
    tones=('paving','paving_lighter','paving','paving_warmer','paving','paving_shaded','paving')
    for row in range(rows):
        bounds=[0]+[(cell+(row%2)*.5)/columns for cell in range(1,columns)]+[1]
        v0,v1=row/rows,(row+1)/rows
        for column,(u0,u1) in enumerate(zip(bounds,bounds[1:])):
            corners=terrace.outline(u0+(gaps_u/2 if u0 else 0),u1-(gaps_u/2 if u1<1 else 0),
                                     v0+(gaps_v/2 if v0 else 0),v1-(gaps_v/2 if v1<1 else 0))
            surface(geometry,'terrace_stone_flags',tones[(row*19+column*5+column//3)%len(tones)],
                    [(x,y,z) for x,y in corners],[(0,1,2,3)])
    return rows,columns


def beds(geometry, terrace):
    rng=Random(3482)
    level=terrace.level
    for v0,v1 in ((.08,.20),(.82,.95)):
        for u0,u1 in ((.035,.24),(.27,.48),(.51,.72),(.75,.965)):
            du,dv=.080/terrace.length,.080/terrace.width
            for a,b,c,d in ((u0,u0+du,v0,v1),(u1-du,u1,v0,v1),
                            (u0+du,u1-du,v0,v0+dv),(u0+du,u1-du,v1-dv,v1)):
                geometry.prism('planter_folded_steel_edges','powdercoat',terrace.outline(a,b,c,d),level,.30)
            geometry.prism('planter_soil','soil',terrace.outline(u0+du,u1-du,v0+dv,v1-dv),level+.06,.18)
            count=round((u1-u0)*terrace.length/.77)
            for index in range(count):
                centre=u0+(u1-u0)*(index+.50)/count
                lateral=(v0+v1)/2+rng.uniform(-.006,.006)
                x,y=terrace.at(centre,lateral)
                texture=FOLIAGE_KEYS[(index+rng.randrange(3))%len(FOLIAGE_KEYS)]
                mound(geometry,texture,(x,y,level+.24),rng.uniform(.25,.39),rng.uniform(.26,.39),
                      rng.uniform(.26,.53),[rng.uniform(.84,1.08) for _ in range(6)])


def furniture(geometry, terrace):
    for v in (.322,.664):
        x,y=terrace.at(.22,v)
        axis=(terrace.a-terrace.b).normalized()
        across=Vector((-axis.y,axis.x))
        def at(length,width,height):
            return (x+length*axis.x+width*across.x,y+length*axis.y+width*across.y,terrace.level+height)
        for strip in range(5):
            geometry.box('picnic_table_tops','timber',at(0.,(strip-2)*.128,.745),(1.72,.116,.052),terrace.angle)
        for side in (-1,1):
            for strip in (-.093,0.,.093):
                geometry.box('picnic_bench_slats','timber',at(0.,side*.57+strip,.444),(1.7,.085,.052),terrace.angle)
            for leg in (-.61,.61):
                geometry.tube('picnic_frames','graphite',at(leg,side*.66,.014),at(leg,side*.26,.718),.026)
                geometry.tube('picnic_frames','graphite',at(leg,side*.72,.409),at(leg,0.,.409),.024)


def clear_openings(facade):
    obj=bpy.data.objects[STAIR_GLASS]
    points=facade.coordinates(obj)
    bands=defaultdict(list)
    for island in parts(obj.data):
        vertices=[points[i] for i in island['vertices']]
        x0,x1=min(v.x for v in vertices),max(v.x for v in vertices)
        z1=max(v.z for v in vertices)
        bay=int(((x0+x1)/2+42)//6)
        floor=round((z1+.70)/(52.2/13))
        bands[bay,floor].append((x0,x1,z1))
    assert len(bands)==7 and all(len(panes)==6 for panes in bands.values())
    return [(min(p[0] for p in panes),max(p[1] for p in panes),max(p[2] for p in panes))
            for _,panes in sorted(bands.items())]


def soffits(geometry, openings):
    for x0,x1,head in openings:
        z=head-.26
        left,right=x0+.12,x1-.12
        front,back=.24,2.83
        middle=(left+right)/2
        width=right-left
        geometry.box('stair_red_ceiling_panels','red_ceiling',
                     (middle,(front+back)/2,z+.018),(width,back-front,.036))
        for y in (front-.006,back+.006):
            geometry.box('stair_ceiling_recess_returns','deep_red_return',(middle,y,z-.035),(width,.052,.076))
        for x in (left-.009,right+.009):
            geometry.box('stair_ceiling_recess_returns','deep_red_return',(x,(front+back)/2,z-.035),(.048,back-front,.076))
            geometry.box('stair_perimeter_light','linear_light',(x,(front+back)/2,z-.028),(.022,back-front-.096,.015))
        for y in (front+.066,back-.066):
            geometry.box('stair_perimeter_light','linear_light',(middle,y,z-.018),(width-.085,.017,.015))
        for x in (left+.75,middle,right-.75):
            geometry.tube('stair_ceiling_downlights','downlight',(x,1.52,z+.002),(x,1.52,z-.008),.061)
        # The photographed tray has a shallow shadow gap above a dark carrier.
        geometry.box('stair_ceiling_head_carriers','graphite',(middle,front+.025,z+.104),(width+.02,.105,.139))


def build_geometry():
    facade=SquareFace()
    terrace=Terrace(facade)
    geometry=RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    finishes(geometry)
    pave(geometry,terrace)
    beds(geometry,terrace)
    furniture(geometry,terrace)
    soffits(geometry,clear_openings(facade))
    objects=geometry.finish()
    for obj in objects:
        for vertex in obj.data.vertices:
            vertex.co=facade.world(*vertex.co)
        obj.data.update()
    return objects


def family(name):
    return sorted((obj for obj in bpy.data.collections[COLLECTION].objects
                   if obj.name.startswith(PREFIX+name)),key=lambda obj:obj.name)


def tree(objects):
    points,faces=[],[]
    for obj in objects:
        start=len(points)
        points.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(start+index for index in polygon.vertices) for polygon in obj.data.polygons)
    return BVHTree.FromPolygons(points,faces)


def verify_fit():
    facade=SquareFace(); terrace=Terrace(facade)
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    tiles=family('terrace_stone_flags'); assert len(tiles)==4
    tiles_tree=tree(tiles)
    for i in range(1,12):
        for j in range(1,7):
            x,y=terrace.at(i/12,j/7)
            result=tiles_tree.ray_cast(facade.world(x,y,terrace.level+.09),Vector((0,0,-1)),.12)[3]
            if result is None:
                # The evenly spaced structural checks can land on a real grout joint.
                result=tiles_tree.ray_cast(facade.world(x+.019,y+.019,terrace.level+.09),Vector((0,0,-1)),.12)[3]
            assert result is not None and abs(result-.09)<.00002,(x,y,result)
    bottoms=family('planter_folded_steel_edges'); assert len(bottoms)==1
    pots=family('planter_soil'); assert len(parts(pots[0].data))==8
    benches=family('picnic_table_tops'); assert len(parts(benches[0].data))==10
    panes=ray_tree(bpy.data.objects[STAIR_GLASS]); panels=tree(family('stair_red_ceiling_panels'))
    traces=[]
    for x0,x1,head in clear_openings(facade):
        for fraction in (.204,.534,.814):
            u=x0+(x1-x0)*fraction
            eye=facade.world(u,-4.6,head-2.40)
            target=facade.world(u,1.20,head-.26)
            direction=(target-eye).normalized()
            a=panes.ray_cast(eye,direction,7.)[3]
            b=panels.ray_cast(eye,direction,7.)[3]
            assert a is not None and b is not None and a+.4<b, (u,head,a,b)
            traces.append(round(b-a,4))
    objects=list(obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX))
    return {'roofTerraceLevel':2,'pavingTop':round(terrace.level,4),'pavingChecks':66,
            'pavingFaces':sum(len(tile.data.polygons) for tile in tiles),'plantedBays':8,'picnicSets':2,
            'ceilingTraysBehindGlazing':7,'windowThroughToCeilingProbes':len(traces),
            'minimumCeilingBehindGlassMetres':min(traces),
            'authoredTriangles':sum(p.loop_total-2 for obj in objects for p in obj.data.polygons)}


def sources():
    paths=[EVIDENCE,MAPPING]
    paths.extend(ROOT/entry['file'] for entry in read(EVIDENCE)['references'] if 'file' in entry)
    return {p.relative_to(ROOT).as_posix():sha(p) for p in paths}


def baseline():
    record=read(BASE_PROOF/'building-refinement.json'); proof=read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE)==BASE_SHA==record['sourceModelSha256']==proof['sourceModelSha256']
    assert proof['roomMembershipsProtected']==65
    return record


def build():
    previous=baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    before=set(bpy.data.materials.keys())
    objects=build_geometry()
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render=True
    fit=verify_fit()
    assert fit['authoredTriangles']<12000
    COMPONENT.parent.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),compress=True,fake_user=True)
    new_materials=sorted(set(bpy.data.materials.keys())-before)
    write(AUDIT,{'version':348,'building':'CBG','destinationCollection':COLLECTION,'baselineSha256':BASE_SHA,
                 'componentPath':COMPONENT.relative_to(ROOT).as_posix(),'componentSha256':sha(COMPONENT),
                 'addedObjects':[obj.name for obj in objects],'archivedObjects':ARCHIVE,'changedObjects':[],
                 'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
                 'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name]) for name in new_materials},
                 'sourceHashes':sources(),'fit':fit,'scope':SCOPE,'limitations':read(EVIDENCE)['limitations']})
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,version=348,
              reports=[('CBG',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],scope=SCOPE)
    path=OUTPUT/'building-refinement.json'; result=read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        result[key]=previous[key]
    write(path,result)


def verify_campus():
    previous=baseline(); audit=read(AUDIT)
    assert sha(COMPONENT)==audit['componentSha256'] and sources()==audit['sourceHashes']
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,[('CBG',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'CBG':audit},protected_independent_rooms=previous['retainedIndependentRooms'])


if __name__=='__main__':
    build()

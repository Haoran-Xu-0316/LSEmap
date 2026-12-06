"""Build the photographed public counter and window seating in Plaza Café."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_cowdray_shopfront333 import block
from refine_lakatos_frontages334 import surface_tree
from refine_plaza_cafe335 import (
    BASE, BASE_SHA, DATA, DOOR_WIDTH, GLASS_DOOR_HEIGHT, LIP, PavilionSide, RING,
    render_views, seating, visible_finish,
)
from refine_portsmouth_exterior207 import material_fingerprint

OUT=ROOT/'result/blender/plaza-cafe-room335'
COMPONENT=OUT/'component.blend'
COLLECTION='LRB_PLAZA_CAFE_ROOM335'
SCENE='LRB_PLAZA_CAFE_ROOM335_STUDY'
PROOF_STATUS='passed-plaza-cafe-room-reopen'
PREFIX='CAF335_ROOM_'
SPACE_ID='lrb-plaza-cafe-seating'
LABEL='Plaza Café吧台与窗边座席'
SCOPE='图书馆外的独立咖啡亭。窗边木椅依据2024年实拍，吧台与铺面依据2016年记录。'
OPACITY=.21
VIEWS=(
    ('plaza-cafe-window-seating-interior','Plaza Café木椅、窗边长凳和落地玻璃',(10.25,-.87,1.64),(3.93,-.92,1.02),44),
    ('plaza-cafe-service-counter-interior','Plaza Café浅色吧台与陈列柜',(9.10,-2.63,1.61),(14.20,-1.64,1.04),45),
)


def palette(g):
    visible_finish(g,'floor','charcoal_tile',(.127,.147,.156),.79)
    visible_finish(g,'grout','graphite_joint',(.065,.073,.078),.9)
    visible_finish(g,'oak','warm_oiled_beech',(.58,.315,.116),.55)
    visible_finish(g,'wood','soffit_timber',(.269,.135,.062),.68)
    visible_finish(g,'frame','graphite_frames',(.035,.047,.046),.47,.24)
    visible_finish(g,'metal','brushed_steel',(.46,.488,.493),.32,.54)
    visible_finish(g,'worktop','dark_countertop',(.059,.063,.064),.35)
    visible_finish(g,'counter','pale_counter_front',(.544,.604,.605),.64)
    visible_finish(g,'wall','pale_service_wall',(.582,.569,.529),.83)
    pane=visible_finish(g,'glass','neutral_glazing',(.68,.77,.78),.17)
    shader=pane.node_tree.nodes['Principled BSDF']
    shader.inputs['Alpha'].default_value=OPACITY
    shader.inputs['Transmission Weight'].default_value=.13
    pane['webOpacity'],pane['webClosedGlazing']=OPACITY,True


def floor(g,frame):
    outline=[frame.local(Vector((*p,0)))[:2] for p in RING]
    g.prism('floor_plate','grout',outline,-.095,.098)
    for contour in ((.032,10.640,-4.24,-.022),(10.74,17.53,-4.43,-.769),(11.15,15.43,-.73,.104)):
        x0,x1,y0,y1=contour
        for i in range(math.ceil((x1-x0)/.53)):
            x=x0+i*.53
            for j in range(math.ceil((y1-y0)/.53)):
                y=y0+j*.53
                right,back=min(x+.526,x1),min(y+.526,y1)
                if right-x>.028 and back-y>.028:
                    block(g,'dark_square_floor_tiles','floor',x,right,y,back,.001,.008)


def window_enclosure(g,frame):
    for i in range(len(RING)):
        edge=PavilionSide(i)
        p=frame.local(edge.world(0,0,0))
        q=frame.local(edge.world(edge.length,0,0))
        angle=math.atan2(q[1]-p[1],q[0]-p[0])

        def local_box(family,mat,x0,x1,y0,y1,z0,z1):
            centre=frame.local(edge.world((x0+x1)/2,(y0+y1)/2,(z0+z1)/2))
            g.box(family,mat,centre,(x1-x0,y1-y0,z1-z0),angle)

        if i==2:
            centre=edge.length/2
            a,b=centre-DOOR_WIDTH/2,centre+DOOR_WIDTH/2
            for left,right in ((a-.045,a),(b,b+.045)):
                local_box('door_jambs','frame',left,right,-.05,.054,.01,2.769)
            for left,right in ((a+.011,a+.068),(b-.068,b-.011)):
                local_box('meeting_door_frames','frame',left,right,-.022,.037,.013,GLASS_DOOR_HEIGHT-LIP)
            local_box('meeting_door_rails','frame',a+.012,b-.012,-.02,.045,.016,.123)
            local_box('meeting_door_rails','frame',a+.012,b-.012,-.02,.045,2.094,2.155)
            local_box('door_transom','frame',a-.042,b+.042,-.05,.052,2.155,2.229)
            local_box('entrance_glass','glass',a+.067,b-.067,-.002,.019,.119,2.097)
            local_box('entrance_glass','glass',a-.043,b+.043,-.013,.012,2.229,2.760)
            for left,right in ((.043,a-.045),(b+.045,edge.length-.043)):
                local_box('return_sidelights','glass',left,right,-.015,.018,.068,2.752)
            continue
        count=max(1,round(edge.length/1.5))
        for j in range(count):
            left,right=edge.length*j/count,edge.length*(j+1)/count
            local_box('full_height_window_glass','glass',left+.041,right-.041,-.027,.002,.073,2.765)
        for j in range(count+1):
            centre=edge.length*j/count
            local_box('narrow_window_mullions','frame',centre-.036,centre+.036,-.065,.032,.038,2.933)
        local_box('window_sill_rail','frame',0,edge.length,-.089,.055,.020,.088)
        local_box('window_head_rail','frame',0,edge.length,-.093,.038,2.747,2.872)


def canopy(g):
    for row in range(25):
        y=-.12-(row+.5)*.16
        g.box('timber_soffit_strips','wood',(5.29,y,3.10),(10.47,.113,.041))
    for x in (1.32,4.90,8.45):
        g.box('transverse_dark_beams','frame',(x,-2.18,2.992),(.135,4.29,.107))
    for x in (11.17,12.57,13.97,15.37,16.77,18.17):
        g.box('service_soffit_strips','wood',(x,-2.37,3.10),(.11,4.94,.04))
    for x in (1.38,3.23,5.08,6.93,8.78,11.79,13.65,15.51,17.38):
        g.box('recessed_lamp_housings','metal',(x,-.97,3.071),(.097,.085,.026))


def counter(g):
    worktop=[(11.43,-2.876),(17.58,-2.876),(17.58,-2.05),(11.74,-2.05),
             (11.61,-2.067),(11.485,-2.133),(11.403,-2.234),(11.366,-2.345),(11.366,-2.694)]
    g.prism('rounded_service_counter_front','counter',worktop,.062,.832)
    outline=[(x+(.026 if x>16 else -.025),y+(.025 if y>-2.4 else -.025)) for x,y in worktop]
    g.prism('dark_rounded_countertop','worktop',outline,.894,.048)
    block(g,'back_cupboard_plinth','frame',11.92,17.62,-3.83,-3.39,.028,.103)
    block(g,'rear_worktop','worktop',11.92,17.62,-3.87,-3.336,.862,.916)
    block(g,'rear_service_backdrop','wall',11.92,17.62,-3.91,-3.86,.06,2.46)
    for x in (12.08,12.91,13.74,14.57,15.40,16.23,17.06):
        g.box('under_counter_cabinet_doors','counter',(x,-3.585,.482),(.77,.31,.754))
        g.box('service_cabinet_pull','metal',(x,-3.411,.745),(.113,.034,.022))
    for z in (1.28,1.67,2.06):
        block(g,'service_wall_shelves','wood',12.75,16.91,-3.864,-3.54,z,z+.061)
    block(g,'espresso_machine_body','metal',14.64,15.44,-2.815,-2.355,.942,1.339)
    block(g,'espresso_machine_front','frame',14.68,15.40,-2.346,-2.324,1.132,1.276)
    block(g,'register_base','frame',11.85,12.19,-2.63,-2.327,.943,.984)
    block(g,'register_screen','frame',11.89,12.14,-2.541,-2.478,.984,1.248)
    block(g,'display_refrigerator_case','frame',12.15,13.254,-.575,-.049,.027,.246)
    block(g,'display_refrigerator_back','metal',12.165,13.24,-.104,-.047,.246,1.925)
    for z in (.417,.776,1.134,1.493):
        block(g,'display_refrigerator_shelves','metal',12.174,13.229,-.563,-.105,z,z+.034)
    block(g,'tall_display_glazing','glass',12.187,13.214,-.584,-.567,.246,1.924)
    for x in (12.159,13.247):
        g.box('display_refrigerator_posts','frame',(x,-.324,1.092),(.032,.52,1.690))


def gallery():
    def web(point):
        return [point[0],point[2],-point[1]]
    return [{'code':'LRB','spaceId':SPACE_ID,'name':name,'label':title,
             'view':{'position':web(eye),'target':web(target),'fov':fov}}
            for name,title,eye,target,fov in VIEWS]


def verify_fit():
    objects=list(bpy.data.collections[COLLECTION].objects)
    membership=set(bpy.data.scenes[SCENE].objects.keys())
    assert membership=={obj.name for obj in objects}
    campus=bpy.data.scenes.get('00_CAMPUS_COMPLETE')
    if campus is not None:
        assert membership.isdisjoint(campus.objects.keys())
    furniture=[obj for obj in objects if obj.name.startswith(PREFIX) and any(
        family in obj.name for family in ('chair','pedestal','bench','counter','door','glazing','shelves','frame'))]
    tree,_=surface_tree(furniture)
    support,_=surface_tree([obj for obj in objects if 'floor_plate' in obj.name or 'floor_tiles' in obj.name])
    count=0
    for x in (1.48,3.71,5.94,8.17,9.91,10.38,11.14):
        for y in (-2.41,-2.71,-3.04):
            assert support.ray_cast((x,y,.15),(0,0,-1),.2)[0] is not None,(x,y)
            for z in (.27,.82,1.26,1.75):
                assert tree.ray_cast((x,y,z),(0,0,1),.09)[0] is None,(x,y,z)
                count+=1
    windows=bpy.data.materials[PREFIX+'neutral_glazing']
    assert windows['webClosedGlazing'] and windows['webOpacity']==OPACITY
    counter_top=bpy.data.objects[PREFIX+'dark_rounded_countertop']
    assert abs(max(v.co.z for v in counter_top.data.vertices)-.942)<1e-5
    for obj in objects:
        obj.data.calc_loop_triangles()
    triangles=sum(len(obj.data.loop_triangles) for obj in objects)
    assert triangles<8500,triangles
    return {'aisleSamples':count,'seatingGroups':4,'counterTopMetres':.942,
            'registeredDoorClearMetres':DOOR_WIDTH,'glazingOpacity':OPACITY,'triangles':triangles,'textures':0}


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    evidence=read(DATA)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name=SCENE
    scene.unit_settings.system='METRIC'
    collection=bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'],collection['roomCode']=True,'Plaza Café'
    frame=PavilionSide(1)
    geometry=RoomGeometry(collection,PREFIX)
    palette(geometry)
    floor(geometry,frame)
    window_enclosure(geometry,frame)
    canopy(geometry)
    seating(geometry)
    counter(geometry)
    objects=geometry.finish()
    for obj in objects:
        obj['buildingCode'],obj['study']='LRB','Plaza Café'
    bpy.context.view_layer.update()
    fit,views=verify_fit(),gallery()
    space={'code':'LRB','id':SPACE_ID,'label':LABEL,'scope':SCOPE,'collection':COLLECTION,
           'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
           'interiorView':views[0]['view'],'gallery':views[0]['name']}
    collection['authoringRecord']=json.dumps(space,ensure_ascii=False)
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    refs=evidence['references'][1:]
    write(OUT/'audit.json',{
        'version':335,'building':'LRB','destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256':sha(COMPONENT),'collectionSpec':{'kind':'independent-room','name':COLLECTION,'scene':SCENE},
        'addedObjects':[obj.name for obj in objects],'archivedObjects':[],'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in
                        [Path(__file__),Path(__file__).with_name('refine_plaza_cafe335.py'),DATA,*(ROOT/r['path'] for r in refs)]},
        'scope':SCOPE,'sources':refs,'limitations':evidence['limitations'],'space':space,
        'fit':fit,'gallerySuggestions':views,
    })
    print('PLAZA_CAFE335_ROOM',fit,flush=True)


def review():
    claim=read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA and sha(COMPONENT)==claim['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT),load_ui=False)
    scene=bpy.data.scenes[SCENE]
    bpy.context.window.scene=scene
    bpy.context.view_layer.update()
    assert set(scene.objects.keys())==set(claim['addedObjects'])
    assert all(object_fingerprint(bpy.data.objects[name])==digest
               for name,digest in claim['addedFingerprints'].items())
    assert verify_fit()==claim['fit']
    for index,(location,energy) in enumerate((((4.5,-1.8,2.8),220),((13.1,-1.6,2.85),270))):
        name=f'{PREFIX}review_fill_{index}'
        lamp=bpy.data.lights.new(name,'AREA')
        lamp.energy,lamp.size,lamp.color=energy,4.6,(1,.951,.857)
        obj=bpy.data.objects.new(name,lamp)
        scene.collection.objects.link(obj)
        obj.location=location
    images=render_views(scene,claim['gallerySuggestions'],OUT)
    write(OUT/'fresh-process-verification.json',{
        'status':PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':claim['componentSha256'],'fit':claim['fit'],'views':images,
    })
    print('PLAZA_CAFE335_ROOM_REOPENED',flush=True)


if __name__=='__main__':
    build()

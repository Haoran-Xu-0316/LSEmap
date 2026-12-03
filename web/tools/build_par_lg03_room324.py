"""Reconstruct the documented lower-ground case teaching room at Parish Hall."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_par_203_room319 import chair
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v323-verified/LSE_campus_detailed_v323.blend'
BASE_SHA = 'e4154b41238f94f929b15a509e9a5e2b8680dca8e79a181377afe870ac90694a'
OUT = ROOT / 'result/blender/par-lg03-room324'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'PAR_LG03_ROOM324_study'
SCENE = 'ROOM324_PAR_LG03'
PREFIX = 'PAR_LG03_324_'
ROOM = 'PAR.LG.03'
SPACE_ID = 'par-lg03'
LABEL = 'PAR.LG.03地下层案例教学室'
SCOPE = '按同房号校方及AccessAble实照重建Parish Hall地下层案例教室，含两排60席白色拨片桌组、双投影与木门。照片反映早期布置，尺度与座位位置为估算。'

CATALOGUE = 'https://www.lse.ac.uk/admin/timetables/confirmed/code/PAR.LG.03.htm'
SURVEY = 'https://www.accessable.co.uk/london-school-of-economics/london-school-of-economics/access-guides/parish-hall'
REPORT = 'https://eprints.lse.ac.uk/66994/1/Rodger_Teaching_Spaces_Report_Author_2016.pdf#page=14'
WELCOME = 'https://www.lse.ac.uk/european-institute/study/offer-holder-information/welcome'
WORKSHOP = 'https://cetic.br/en/capacitacao/ai-sustainability/anteriores/june-2026/'
SOURCES = (
    ('data/collections/interiors/images/6b10716c7f0b_PAR.LG.03.jpg',
     '0f80f9289fbee4d591e6889d0398366a5e8ffae68dfe209291abcbf021432b42',
     'https://www.lse.ac.uk/assets/roomInformation/images/photos/PAR.LG.03.jpg',
     'Same-room LSE photograph, with 2015 edit metadata; camera capture date is not established.'),
    ('data/collections/par-lg03-room324/survey-teaching-wall.jpg',
     '20ca74f67354532d098757bfc31d7a483c00c1b0e7bb99c014f062d5e0dc7a24',
     'https://phoenixstoragelive.blob.core.windows.net/sectionimages/bc5d1e38-b70d-7f4f-a3f6-aa84e5e4b478',
     'AccessAble Getting Around photograph 1, captured 29 May 2018; one teaching-wall end and oak door.'),
    ('data/collections/par-lg03-room324/survey-two-rows.jpg',
     'a37a5ec3062d000f559e9ff94ac5304b671ec936bd0716df3738dc94656c9b0d',
     'https://phoenixstoragelive.blob.core.windows.net/sectionimages/254659a9-6a9e-a94a-b776-7e18aad31baa',
     'AccessAble Getting Around photograph 2, captured 29 May 2018; reverse angle confirms the windows and tables.'),
    ('data/collections/par-lg03-room324/room.htm',
     '6eb79ff3c627f3c7ed28bbd451210ed95c5c5608e896cb7f9be674dd91e0d3ba',
     CATALOGUE, 'Room identifier, lower-ground location and documented 60-seat capacity.'),
)

VIEWS = (
    ('par-lg03-case-tables-interior', 'PAR.LG.03地下层案例教学室',
     (-6.76, -3.34, 1.69), (2.15, 1.56, 1.58), 56),
    ('par-lg03-teaching-wall-interior', '双投影、木门与原窗',
     (6.58, -3.38, 1.71), (-2.16, 2.24, 1.56), 55),
)
HALF_LENGTH, HALF_WIDTH, CEILING = 7.42, 3.82, 2.74
TABLE_X = (-5.72, -2.86, 0, 2.86, 5.72)
ROW_Y = (-2.15, 1.50)
ROOM_WINDOWS = ((-6.59, -5.42), (-3.87, -2.71), (3.14, 4.32), (5.67, 6.82))
DOORS = ((-HALF_LENGTH, -.73, .32), (HALF_LENGTH, -.24, .83))
SCREEN_X = (-4.72, 4.82)

FINISHES = {
    'plaster': ((.76,.735,.675), .83), 'paint': ((.835,.833,.802), .61),
    'trim': ((.637,.642,.609), .62), 'ceiling': ((.786,.784,.740), .82),
    'warm_concrete': ((.742,.728,.667), .82), 'grey_carpet': ((.095,.091,.085), .95),
    'dark': ((.050,.054,.052), .62), 'steel': ((.42,.436,.431), .28),
    'seat': ((.765,.765,.729), .49), 'table_white': ((.83,.826,.799), .49),
    'glass': ((.817,.894,.947), .15), 'door_glass': ((.506,.605,.601), .19),
    'window_light': ((.622,.741,.866), .73), 'outside_brick': ((.320,.142,.102), .89),
    'oak': ((.593,.382,.209), .63), 'oak_edge': ((.355,.222,.106), .61),
    'radiator': ((.668,.673,.632), .53), 'board': ((.811,.838,.820), .22),
    'screen': ((.884,.878,.834), .76), 'led': ((.922,.951,.971), .38),
    'projector': ((.81,.813,.793), .55), 'exit': ((.077,.327,.141), .65),
}


def configure_materials(g):
    for material in g.materials.values():
        bpy.data.materials.remove(material)
    g.materials.clear()
    for key, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.diffuse_color = (*color, 1)
        material.use_nodes = True
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key == 'steel':
            shader.inputs['Metallic'].default_value = .70
        if key in ('glass', 'door_glass'):
            shader.inputs['Transmission Weight'].default_value = .91
            shader.inputs['IOR'].default_value = 1.48
            material['webOpacity'] = .20 if key == 'glass' else .32
            material['webClosedGlazing'] = True
        if key in ('led', 'window_light', 'exit'):
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = {'led':1.3,'window_light':.48,'exit':.21}[key]
            material['webEmission'] = True
        if key in ('grey_carpet', 'oak'):
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 127 if key == 'grey_carpet' else 18
            noise.inputs['Detail'].default_value = 2
            tones = nodes.new('ShaderNodeValToRGB')
            for ramp, multiplier in zip(tones.color_ramp.elements, (.80,1.18), strict=True):
                ramp.color = (*(c*multiplier for c in color), 1)
            material.node_tree.links.new(noise.outputs['Fac'], tones.inputs['Fac'])
            material.node_tree.links.new(tones.outputs['Color'], shader.inputs['Base Color'])
        g.materials[key] = material


def block(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0+x1)/2,(y0+y1)/2,(z0+z1)/2),
          (x1-x0,y1-y0,z1-z0))


def envelope(g):
    length, width = HALF_LENGTH, HALF_WIDTH
    block(g,'loose_laid_carpet','grey_carpet',-length,length,-width,width,-.10,0)
    block(g,'room_ceiling','ceiling',-length-.16,length+.16,-width-.16,width+.16,CEILING,CEILING+.13)
    block(g,'opposite_plastered_wall','plaster',-length,length,-width-.17,-width,0,CEILING)
    block(g,'opposite_skirting','paint',-length,length,-width,-width+.021,0,.108)
    left = -length
    for x0,x1 in ROOM_WINDOWS:
        block(g,'window_wall_piers','plaster',left,x0,width,width+.26,0,CEILING)
        block(g,'window_wall_aprons','plaster',x0,x1,width,width+.26,0,.89)
        block(g,'window_wall_heads','plaster',x0,x1,width,width+.26,2.52,CEILING)
        left = x1
    block(g,'window_wall_piers','plaster',left,length,width,width+.26,0,CEILING)
    block(g,'teaching_wall_skirting','paint',-length,length,width-.024,width,0,.108)
    for x,lo,hi in DOORS:
        n0,n1 = (x-.18,x) if x < 0 else (x,x+.18)
        for y0,y1,z0,z1 in ((-width,lo,0,CEILING),(hi,width,0,CEILING),(lo,hi,2.075,CEILING)):
            block(g,'plastered_end_returns','plaster',n0,n1,y0,y1,z0,z1)
        door(g,x,lo,hi)


def door(g,x,lo,hi):
    inside = x+(.019 if x < 0 else -.019)
    for y in (lo+.038,hi-.038):
        g.box('door_architraves','oak_edge',(inside,y,1.044),(.088,.076,2.088))
    g.box('door_architraves','oak_edge',(inside,(lo+hi)/2,2.055),(.088,hi-lo,.071))
    pane0,pane1 = hi-.29,hi-.18
    xx0,xx1 = sorted((x, inside+(.024 if x < 0 else -.024)))
    for a,b,z0,z1 in ((lo+.043,pane0,.018,2.019),(pane1,hi-.043,.018,2.019),
                      (pane0,pane1,.018,.85),(pane0,pane1,1.82,2.019)):
        block(g,'oak_vision_panel_doors','oak',xx0,xx1,a,b,z0,z1)
    inner = inside+(.025 if x < 0 else -.025)
    g.box('narrow_door_vision_glass','door_glass',
          (inside,(pane0+pane1)/2,1.335),(.013,pane1-pane0,.97))
    g.box('door_handle_plate','steel',(inner,hi-.11,1.04),(.014,.049,.156))
    g.tube('door_pulls','steel',(inner,hi-.10,1.07),
           (inner+(.076 if x < 0 else -.076),hi-.10,1.06),.013)
    g.box('exit_marker','exit',(inner,(lo+hi)/2,2.238),(.040,.278,.106))


def retained_sashes(g):
    width = HALF_WIDTH
    for index,(a,b) in enumerate(ROOM_WINDOWS):
        f = width+.127
        mid = (a+b)/2
        for x in (a+.033,mid,b-.033):
            g.box('white_sash_stiles','paint',(x,f,1.705),(.067,.067,1.63))
        for z in (.926,1.36,1.79,2.485):
            g.box('white_sash_rails','paint',(mid,f,z),(b-a,.067,.063))
        for lo,hi in ((a+.066,mid-.034),(mid+.034,b-.066)):
            for z0,z1 in ((.959,1.328),(1.393,1.758),(1.823,2.451)):
                block(g,'translucent_recessed_window_glass','glass',
                      lo,hi,f+.010,f+.026,z0,z1)
        block(g,'sash_sill','paint',a-.042,b+.042,width-.113,width+.255,.842,.893)
        block(g,'light_well_reveals','trim',a-.027,a,width+.26,width+.48,.84,2.53)
        block(g,'light_well_reveals','trim',b,b+.027,width+.26,width+.48,.84,2.53)
        block(g,'window_light_well_backing','outside_brick' if index in (1,3) else 'window_light',
              a,b,width+.468,width+.501,.874,2.512)
        block(g,'radiator_cases','radiator',a+.10,b-.10,width-.114,width-.018,.186,.696)
        span=b-a-.28
        for i in range(14):
            x=a+.14+span*i/13
            g.box('radiator_ribs','paint',(x,width-.119,.446),(.027,.022,.451))


def ceiling_fittings(g):
    for x in (-5.82,-2.92,0,2.92,5.82):
        g.box('boxed_transverse_beams','warm_concrete',(x,0,2.642),(.42,7.64,.196))
        for y in (-2.65,-.33,1.94):
            g.box('linear_diffuser_housings','trim',(x,y,2.539),(.097,1.61,.042))
            g.box('linear_ceiling_lights','led',(x,y,2.513),(.063,1.53,.012))
    for x in SCREEN_X:
        g.box('projector_drop_stems','trim',(x,1.04,2.652),(.066,.062,.162))
        g.box('ceiling_mounted_projectors','projector',(x,1.04,2.514),(.32,.27,.124))
        g.tube('projector_lenses','dark',(x,1.173,2.514),(x,1.192,2.514),.047)


def teaching_front(g):
    width = HALF_WIDTH
    for x in SCREEN_X:
        g.box('pull_down_screen_casings','paint',(x,width-.239,2.541),(1.96,.108,.093))
        g.box('twin_projection_surfaces','screen',(x,width-.253,1.861),(1.896,.022,1.27))
        g.box('screen_lower_weights','trim',(x,width-.259,1.226),(1.927,.035,.035))
    for x in (-1.45,1.58):
        g.box('whiteboard_trims','trim',(x,width-.044,1.626),(1.742,.054,1.038))
        g.box('whiteboards','board',(x,width-.075,1.626),(1.684,.018,.978))
        g.box('marker_trays','trim',(x,width-.087,1.116),(1.616,.111,.034))
    g.box('teacher_station_base','dark',(0,2.944,.501),(.81,.486,1.002))
    g.box('teacher_station_worktop','trim',(0,2.944,1.012),(.89,.55,.054))
    g.box('av_display_post','dark',(.146,2.941,1.154),(.065,.064,.258))
    g.box('av_display_back','dark',(.146,2.944,1.315),(.406,.051,.262))
    g.box('av_display_face','glass',(.146,2.916,1.315),(.384,.008,.235))
    g.box('keyboard','dark',(-.062,2.756,1.046),(.296,.108,.026))
    for x in (-6.85,-1.97,2.15,6.69):
        g.box('wall_service_plates','paint',(x,width-.015,.283),(.162,.035,.084))


def case_groups():
    """Use the published two-row capacity while deriving layout from the photographed room."""
    for row,y in enumerate(ROW_Y):
        for x in TABLE_X:
            angle = math.pi/2 + x*.013 + row*.038
            centre = Vector((x,y))
            corners = [centre + Vector((math.cos(angle+i*math.tau/3),
                                        math.sin(angle+i*math.tau/3)))*.99 for i in range(3)]
            seats = []
            for i,a in enumerate(corners):
                b=corners[(i+1)%3]
                outward=((a+b)/2-centre).normalized()
                for fraction in (.27,.73):
                    point=a.lerp(b,fraction)+outward*.414
                    orientation=math.atan2(outward.y,outward.x)-math.pi/2
                    seats.append((*point,orientation))
            yield centre,corners,seats


def plectrum_outline(corners):
    outline = []
    for i,corner in enumerate(corners):
        entry=corner.lerp(corners[i-1],.30)
        exit=corner.lerp(corners[(i+1)%3],.30)
        for step in range(7):
            t=step/6
            outline.append(tuple((1-t)**2*entry+2*(1-t)*t*corner+t*t*exit))
    return outline


def furnishings(g):
    for centre,corners,seats in case_groups():
        g.prism('ten_white_plectrum_tabletops','table_white',plectrum_outline(corners),.731,.043)
        for corner in corners:
            foot=centre.lerp(corner,.67)
            g.tube('table_legs','steel',(*foot,.015),(*foot,.732),.027)
        for x,y,orientation in seats:
            chair(g,x,y,orientation)


def active_scene():
    scene=bpy.data.scenes[SCENE]
    bpy.context.window.scene=scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene=active_scene()
    graph=bpy.context.evaluated_depsgraph_get()
    collection=bpy.data.collections[COLLECTION]
    assert collection.name in scene.collection.children and set(scene.objects)==set(collection.objects)
    assert all(obj.type=='MESH' and obj.name.startswith(PREFIX) for obj in collection.objects)

    def cast(origin,direction,distance):
        hit, point, _, _, obj, _ = scene.ray_cast(graph,Vector(origin),Vector(direction),distance=distance)
        return (obj.name.removeprefix(PREFIX),point) if hit else (None,point)

    tables=seats=0
    for centre,_,chairs in case_groups():
        hit,p=cast((*centre,1.04),(0,0,-1),.39)
        assert hit=='ten_white_plectrum_tabletops' and abs(p.z-.774) < 1e-4
        tables+=1
        for x,y,_ in chairs:
            hit,p=cast((x,y,.62),(0,0,-1),.22)
            assert hit=='white_moulded_chair_shells' and .43 < p.z < .50,(x,y,hit,p)
            seats+=1
    assert (tables,seats)==(10,60)

    walkway=0
    for index in range(33):
        x=-6.87+index*13.74/32
        for y in (-.93,-.72,-.51,-.30,-.09,.12):
            hit,p=cast((x,y,.23),(0,0,-1),.29)
            assert hit=='loose_laid_carpet' and abs(p.z)<1e-4,(x,y,hit,p)
            hit,_=cast((x,y,.08),(0,0,1),1.79)
            assert hit is None,(x,y,hit)
            walkway+=1
    for x in SCREEN_X:
        hit,_=cast((x,2.55,1.96),(0,1,0),1.35)
        assert hit=='twin_projection_surfaces',(x,hit)
    for _,_,eye,target,_ in VIEWS:
        hit,_=cast(eye,(Vector(target)-Vector(eye)).normalized(),.24)
        assert hit is None,(eye,hit)
    window_glass=bpy.data.materials[PREFIX+'glass']
    assert window_glass.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value>.85
    triangles=0
    for obj in collection.objects:
        obj.data.calc_loop_triangles()
        triangles+=len(obj.data.loop_triangles)
    assert triangles <= 19000 and not bpy.data.images.get(PREFIX+'texture')
    return {'triangles':triangles,'objects':len(collection.objects),'tableGroups':tables,
            'seats':seats,'benchRows':2,'twinProjectionProbes':2,'aisleFloorAndHeadroomProbes':walkway,
            'translucentSashes':len(ROOM_WINDOWS),'addedImages':0}


def gallery_views():
    def gltf(point):
        x,y,z=point
        return [x,z,-y]
    return [{'code':'PAR','spaceId':SPACE_ID,'name':name,'label':label,
             'view':{'position':gltf(eye),'target':gltf(target),'fov':fov}}
            for name,label,eye,target,fov in VIEWS]


def build():
    assert sha(BASE)==BASE_SHA
    assert all(sha(ROOT/path)==digest for path,digest,_,_ in SOURCES)
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name=SCENE
    collection=bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'],collection['roomCode']=True,ROOM
    g=RoomGeometry(collection,PREFIX)
    configure_materials(g)
    envelope(g)
    retained_sashes(g)
    ceiling_fittings(g)
    teaching_front(g)
    furnishings(g)
    objects=g.finish()
    fit,views=verify_fit(),gallery_views()
    space={'code':'PAR','id':SPACE_ID,'label':LABEL,'collection':COLLECTION,'scope':SCOPE,
           'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
           'interiorView':views[0]['view'],'gallery':views[0]['name']}
    collection['authoringRecord']=json.dumps(space,ensure_ascii=False)
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    write(OUT/'audit.json',{
        'version':324,'building':'PAR','roomCode':ROOM,'level':'LG','scope':SCOPE,
        'baselinePath':str(BASE.relative_to(ROOT)),'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'destinationCollection':COLLECTION,
        'collectionSpec':{'kind':'independent-room','name':COLLECTION,'scene':SCENE},
        'addedObjects':[obj.name for obj in objects],'archivedObjects':[],'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes':{path:digest for path,digest,_,_ in SOURCES},
        'sources':[{'path':path,'sha256':digest,'url':url,'role':role} for path,digest,url,role in SOURCES],
        'additionalSources':[
            {'url':SURVEY,'role':'Identifies room photographs 1 and 2 by exact room number'},
            {'url':REPORT,'role':'Published reconstruction records ten six-seat plectrum tables in two rows and two projection screens'},
            {'url':WELCOME,'role':'September 2026 LSE welcome schedule confirms the same room is still used'},
            {'url':WORKSHOP,'role':'June 2026 event independently confirms the lower-ground space'},
        ],
        'registration':{'datum':'local lower-ground finished floor','furniture':'published two-row case layout and reviewed room photographs','dimensions':'scale estimated against door, chair and window proportions'},
        'limitations':[
            'The linked LSE plan file is a layout-not-available placeholder. Furniture position and shell dimensions are photo estimates.',
            'The dated 2018 photographs and 2015-era LSE reference document the case layout. The 2026 schedules confirm use, not current furniture placement.',
            'Only the room interior is modelled; the window wells are shallow context and no whole-floor connection is inferred.',
        ],
        'fit':fit,'space':space,'gallerySuggestions':views,
    })
    print('PAR_LG03_324_BUILT',fit,flush=True)


def render_views(scene):
    world=scene.world=bpy.data.worlds.new(PREFIX+'review_world')
    world.use_nodes=True
    world.node_tree.nodes['Background'].inputs[0].default_value=(.37,.385,.415,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value=.27
    scene.view_settings.view_transform='AgX'
    lighting=(
        ((-4.8,2.98,2.50),(-4.0,-1,1),200,3.18,(.89,.94,1)),
        ((3.8,3.07,2.49),(3.2,-1.8,1),218,3.30,(.89,.94,1)),
        ((-3.1,-1.75,2.57),(-1.5,1.55,.77),126,3.07,(1,.97,.91)),
        ((3.2,-1.77,2.57),(2.04,1.56,.74),129,3.13,(1,.97,.91)),
    )
    for index,(position,target,energy,size,color) in enumerate(lighting):
        light=bpy.data.lights.new(PREFIX+f'review_light_{index}','AREA')
        light.energy,light.size,light.color=energy,size,color
        obj=bpy.data.objects.new(light.name,light)
        scene.collection.objects.link(obj)
        obj.location=position
        obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    camera=bpy.data.objects.new(PREFIX+'review_camera',bpy.data.cameras.new(PREFIX+'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit=camera,'VERTICAL'
    scene.render.engine,scene.cycles.device='CYCLES','CPU'
    scene.cycles.samples,scene.cycles.use_denoising=20,True
    scene.render.threads_mode,scene.render.threads='FIXED',4
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=1100,750,100
    scene.render.image_settings.file_format='PNG'
    rendered={}
    for name,_,eye,target,fov in VIEWS:
        camera.location,camera.data.angle_y=eye,math.radians(fov)
        camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        image=OUT/(name+'.png')
        scene.render.filepath=str(image)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        rendered[str(image.relative_to(ROOT))]=sha(image)
    return rendered


def review():
    audit=read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA==audit['baselineSha256'] and sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT),load_ui=False)
    scene=active_scene()
    assert len(bpy.data.scenes)==1 and set(scene.objects)==set(bpy.data.objects)
    assert {obj.name:object_fingerprint(obj) for obj in scene.objects}==audit['addedFingerprints']
    assert {mat.name:material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials}==audit['newMaterialGraphs']
    fit=verify_fit()
    assert fit==audit['fit']
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-independent-native-room','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],
        'fit':fit,'views':render_views(scene),'gallerySuggestions':gallery_views(),
    })
    print('PAR_LG03_324_REOPENED',fit,flush=True)


if __name__ == '__main__':
    review() if '--review' in sys.argv else build()

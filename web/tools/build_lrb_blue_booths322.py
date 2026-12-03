"""Build and independently reopen the five open Grange Court library booths."""
from pathlib import Path
import math
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v321-verified/LSE_campus_detailed_v321.blend'
BASE_SHA = '50966c915c60d49e929ea199974cf3d7c7966d7c01148285f5c9ad4ec8d5b793'
OUT = ROOT / 'result/blender/lrb-blue-booths322'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'LRB_BLUE_BOOTHS322_study'
SCENE = 'ROOM322_LRB_BLUE_BOOTHS'
PREFIX = 'LRB_BLUE_BOOTHS322_'
ROOM = 'LRB third floor Blue Booth Seats, Grange Court'
SPACE_ID = 'lrb-blue-booths'
LABEL = '三层蓝色学习卡座'
SCOPE = 'Grange Court一侧的五个开放式学习卡座，按校方楼层图与实照重建局部。'

BOOKING = 'https://lse-uk.libcal.com/space/20735'
ARTICLE = 'https://halls.lse.ac.uk/story/33051638/best-neurodivergent-friendly-study-spots-at-lse'
PLAN = 'https://www.lse.ac.uk/library/assets/documents/library-floor-plans-pdf.pdf#page=6'
SOURCES = (
    ('data/documents/library_floor_plans.pdf',
     '1d6f221a5d891453e96bda937c7ecbf7a5eeb9adfd93c3423ef8426f84c88fcc',
     PLAN, 'Third-floor plan, staggered five-seat grouping and adjacent open reading area'),
    ('data/collections/lrb-blue-booths322/libcal-blue-booths.jpg',
     '4a2d6673421d920ba722d49ab64acf897765085fa9db639fde0855981f5de05d',
     'https://libapps-eu.s3.amazonaws.com/customers/5394/images/bluebooth2.jpg',
     'Library booking photo, blue and grey fabric shells, white worktops and black mesh-back task chairs'),
    ('data/collections/lrb-blue-booths322/halls-life-2025-booth.jpg',
     'f2dde9a7e569af0eaa80583bfcd4fc5e910ef2c862db2fda191166aa11715821',
     'https://campuslife-browzer-platform.s3.eu-west-2.amazonaws.com/images/9f6a85d028e33779b2e97883e7cbe11e',
     'August 2025 LSE Halls article, third-floor booth shell silhouette and study-area finishes'),
)

# The floor-plan glyphs form two interlocking rows with outward-facing openings.
BOOTHS = ((-.69,1.40,-math.pi/2),(-.69,-.19,-math.pi/2),(-.69,-1.78,-math.pi/2),
          (.69,.65,math.pi/2),(.69,-.94,math.pi/2))
VIEWS = (
    ('lrb-blue-booths-interior','Grange Court学习区',(-3.03,-3.16,2.72),(.50,.35,.87),44),
    ('lrb-blue-booth-detail-interior','隔音卡座与转角书桌',(2.87,-2.04,1.59),(.79,-.91,.81),42),
)


def materials(g):
    palette = {
        'slate_fabric':(.225,.300,.388), 'grey_fabric':(.51,.509,.478), 'fabric_stitch':(.38,.391,.385),
        'binding':(.64,.650,.612), 'desk':(.86,.857,.803), 'desk_edge':(.695,.699,.665),
        'chair':(.031,.035,.036), 'mesh':(.051,.055,.057), 'chair_seat':(.112,.123,.129),
        'frame':(.098,.117,.125), 'socket':(.765,.772,.729), 'notice':(.428,.039,.035),
        'carpet_natural':(.126,.135,.137), 'carpet_cool':(.105,.118,.126), 'carpet_warm':(.131,.132,.131),
        'floor_back':(.077,.081,.082), 'plaster':(.774,.766,.703), 'window_light':(.748,.835,.846),
        'pale_oak':(.534,.398,.247), 'shelf':(.584,.545,.459), 'book_oat':(.50,.451,.344),
        'book_red':(.301,.096,.071), 'book_green':(.161,.228,.190), 'book_blue':(.122,.189,.244),
    }
    fabrics = {'slate_fabric','grey_fabric','chair_seat','carpet_natural','carpet_cool','carpet_warm'}
    for key,color in palette.items():
        mat = bpy.data.materials.new(PREFIX+key)
        mat.use_nodes = True
        mat.diffuse_color = (*color,1)
        shader = mat.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = mat.diffuse_color
        shader.inputs['Roughness'].default_value = .88 if key in fabrics else .58
        if key in fabrics:
            nodes,links = mat.node_tree.nodes,mat.node_tree.links
            coordinates = nodes.new('ShaderNodeTexCoord')
            grain = nodes.new('ShaderNodeTexNoise')
            grain.inputs['Scale'].default_value = 235 if key.startswith('carpet') else 285
            grain.inputs['Detail'].default_value = 1.4
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value = .23
            bump.inputs['Distance'].default_value = .0022
            links.new(coordinates.outputs['Object'],grain.inputs['Vector'])
            links.new(grain.outputs['Fac'],bump.inputs['Height'])
            links.new(bump.outputs['Normal'],shader.inputs['Normal'])
        if key == 'window_light':
            shader.inputs['Emission Color'].default_value = (*color,1)
            shader.inputs['Emission Strength'].default_value = .57
        g.materials[key] = mat


def rounded_outline(points, radius):
    """Round each plan corner with a short quadratic segment."""
    result = []
    for index,point in enumerate(points):
        corner = Vector(point)
        previous = Vector(points[index-1])
        following = Vector(points[(index+1)%len(points)])
        distance = min(radius,(corner-previous).length*.40,(corner-following).length*.40)
        a = corner + (previous-corner).normalized()*distance
        b = corner + (following-corner).normalized()*distance
        for t in (0,.25,.50,.75,1):
            result.append(tuple((1-t)**2*a+2*t*(1-t)*corner+t*t*b))
    return result


def place(x,y,angle):
    c,s = math.cos(angle),math.sin(angle)
    return lambda u,v,z=0:(x+c*u-s*v,y+s*u+c*v,z)


def rounded_solid(g,family,key,at,points,z,height,radius=.07):
    outline = [at(x,y)[:2] for x,y in rounded_outline(points,radius)]
    g.prism(family,key,outline,z,height)


def screen(g,at):
    outer = [(-.63,-.60),(-.675,.35),(-.43,.66),(.43,.66),(.675,.35),(.63,-.60)]
    middle = [(-.591,-.60),(-.633,.332),(-.406,.617),(.406,.617),(.633,.332),(.591,-.60)]
    inner = [(-.566,-.60),(-.609,.319),(-.387,.59),(.387,.59),(.609,.319),(.566,-.60)]
    rounded_solid(g,'blue_screen_outer','slate_fabric',at,outer+middle[::-1],.025,1.424,.085)
    rounded_solid(g,'grey_screen_lining','grey_fabric',at,middle+inner[::-1],.027,1.424,.085)
    rounded_solid(g,'screen_top_binding','binding',at,outer+inner[::-1],1.449,.018,.085)
    for x in (-.387,0,.387):
        g.tube('fabric_seams','fabric_stitch',at(x,.589,.039),at(x,.589,1.444),.0023)
    for x in (-.601,.601):
        g.tube('rounded_entry_binding','binding',at(x,-.591,.039),at(x,-.591,1.447),.008)


def desk(g,at,angle,show_notice):
    outline = [(-.552,-.365),(-.552,.304),(-.364,.562),(.364,.562),(.549,.300),
               (.549,.070),(.020,.070),(-.118,.030),(-.443,-.335)]
    rounded_solid(g,'white_worktops','desk',at,outline,.738,.035,.095)
    rounded_solid(g,'worktop_edge','desk_edge',at,outline,.731,.007,.095)
    g.box('desk_supports','frame',at(-.481,.12,.368),(.046,.41,.725),angle)
    g.tube('desk_supports','frame',at(.427,.284,.036),at(.427,.284,.732),.018)
    g.box('desk_socket_housing','socket',at(.309,.470,.804),(.198,.067,.062),angle)
    for x in (.255,.349):
        for dx,h in ((0,.811),(-.011,.794),(.011,.794)):
            g.box('outlet_slots','frame',at(x+dx,.435,h),(.006,.002,.004),angle)
    if show_notice:
        g.box('library_notice','notice',at(.24,.585,1.276),(.134,.006,.112),angle)
        for z in (1.304,1.282,1.266):
            g.box('notice_rules','binding',at(.229,.581,z),(.086,.002,.004),angle)


def chair(g,at):
    seat_y = -.391
    seat = [(-.214,-.19),(-.215,.156),(-.164,.192),(.164,.192),(.215,.156),(.214,-.19)]
    rounded_solid(g,'chair_seat_cushions','chair_seat',at,[(x,y+seat_y) for x,y in seat],.439,.058,.052)
    g.tube('chair_gas_lifts','frame',at(0,seat_y,.087),at(0,seat_y,.443),.024)
    for index in range(5):
        theta = math.tau*index/5
        x,y = .242*math.cos(theta),seat_y+.242*math.sin(theta)
        g.tube('chair_spokes','chair',at(0,seat_y,.103),at(x,y,.069),.017)
        g.tube('chair_castors','chair',at(x-.020*math.sin(theta),y+.020*math.cos(theta),.033),
               at(x+.020*math.sin(theta),y-.020*math.cos(theta),.033),.030)

    def back(u,v):
        x = u*(.160 + .044*math.sin(math.pi*v*.78))
        y = seat_y-.184-.111*v+.081*u*u
        z = .478+.475*v-.056*u*u*v
        return at(x,y,z)

    for side in (-1,1):
        points = [back(side,v/4) for v in range(5)]
        for a,b in zip(points,points[1:]):
            g.tube('chair_back_contour','chair',a,b,.014)
    for v in (0,1):
        points = [back(u/2,v) for u in (-2,-1,0,1,2)]
        for a,b in zip(points,points[1:]):
            g.tube('chair_back_contour','chair',a,b,.012)

    # Flat solid ribbons leave genuine holes and avoid transparency sorting.
    for index in range(1,11):
        v = index/11
        for u in (-1,-.50,0,.50):
            thread(g,back(u,v),back(u+.5,v),.0038)
    for index in range(1,11):
        u = -1+2*index/11
        for v in (0,.5):
            thread(g,back(u,v),back(u,v+.5),.0035)


def thread(g,a,b,width):
    a,b = Vector(a),Vector(b)
    across = Vector((0,0,1)).cross(b-a)
    if across.length < .04:
        across = Vector((1,0,0))
    across.normalize()
    across *= width
    # The triangular section remains closed and is economical in the web model.
    up = (b-a).normalized().cross(across)
    vertices = [point+half for point in (a,b) for half in (across,up,-across)]
    g.add('chair_open_mesh','mesh',vertices,[(2,1,0),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5)])


def study_area(g):
    g.box('floor_substrate','floor_back',(0,.24,-.059),(6.80,7.89,.11))
    size = .52
    carpet = ('carpet_natural','carpet_cool','carpet_warm')
    for row in range(15):
        y = -3.40+row*size
        for column in range(13):
            x = -3.12+column*size
            index = (row*17+column*13+row*column)%9
            key = carpet[min(index//3,2)]
            g.box(f'carpet_tiles_{key}',key,(x,y,-.0085),(size-.002,size-.002,.017))
    # Keep both aisle ends open. Show only the nearest indicative wall and sill.
    g.box('low_wall','plaster',(3.395,.23,.375),(.16,7.70,.75))
    g.box('top_wall','plaster',(3.395,.23,2.56),(.16,7.70,.76))
    g.box('wall_skirting','shelf',(3.305,.23,.060),(.021,7.70,.12))
    for y,width in ((-3.25,.74),(-.15,.59),(3.63,.72)):
        g.box('pale_window_piers','plaster',(3.395,y,1.46),(.16,width,1.423))
    for a,b in ((-2.88,-.445),(.145,3.27)):
        y,width = (a+b)/2,b-a
        g.box('grange_court_window_haze','window_light',(3.415,y,1.46),(.028,width,1.395))
        for yy in (a+.035,y,b-.035):
            g.box('window_mullions','frame',(3.359,yy,1.46),(.054,.047,1.423))
        for z in (.766,2.154):
            g.box('window_mullions','frame',(3.36,y,z),(.054,width,.046))
        g.box('window_sills','plaster',(3.341,y,.743),(.217,width+.055,.029))

    # Adjacent shared tables from the drawing, and shelving visible behind the cubicles.
    for x,y in ((-2.61,1.99),(-2.61,3.08)):
        g.box('shared_study_worktops','pale_oak',(x,y,.739),(1.04,1.035,.045))
        for dx in (-.43,.43):
            for dy in (-.43,.43):
                g.box('shared_table_legs','frame',(x+dx,y+dy,.365),(.038,.040,.728))
    for x,length in ((-.75,1.89),(1.14,1.89)):
        for z in (.17,.50,.83,1.16):
            g.box('bookcase_carcass','shelf',(x,3.64,z),(length,.34,.034))
        for dx in (-length/2,0,length/2):
            g.box('bookcase_carcass','shelf',(x+dx,3.646,.67),(.038,.36,1.31))
        g.box('bookcase_carcass','shelf',(x,3.80,.67),(length,.022,1.30))
        tones = ('book_oat','book_red','book_blue','book_green')
        for level,z in enumerate((.187,.517,.847)):
            for index in range(21):
                if index%8 in (4,5) or index==10:
                    continue
                h = .179+(index*41+level*13)%66*.0015
                tone = tones[(index*(level+2)+level)%4]
                g.box(f'books_{tone}',tone,(x-.852+.084*index,3.573,z+h/2),(.060,.179,h))


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def verify_fit():
    scene = active_scene()
    graph = bpy.context.evaluated_depsgraph_get()
    collection = bpy.data.collections[COLLECTION]
    assert collection.name in scene.collection.children
    assert set(scene.objects) == set(collection.objects)
    assert all(obj.type=='MESH' and obj.name.startswith(PREFIX) for obj in collection.objects)

    def cast(point,direction,distance):
        hit,position,_,_,obj,_ = scene.ray_cast(graph,Vector(point),Vector(direction),distance=distance)
        return (obj.name.removeprefix(PREFIX),position) if hit else (None,position)

    for x,y,angle in BOOTHS:
        at = place(x,y,angle)
        top,point = cast(at(.20,.30,1.40),(0,0,-1),1.1)
        assert top=='white_worktops' and abs(point.z-.773)<.002, (x,y,top)
        top,point = cast(at(0,-.36,.70),(0,0,-1),.40)
        assert top=='chair_seat_cushions' and abs(point.z-.497)<.002, (x,y,top)
        front = Vector(at(.14,-.57,1.18))
        backwards = Vector(at(.14,.60,1.18))-front
        hit,point = cast(front,backwards.normalized(),1.24)
        assert hit=='grey_screen_lining', (x,y,hit)
        assert (point-front).length > 1.11, (x,y,point)
    aisle_probes = 0
    for y in (-2.98,-2.55,-1.87,-1.22,-.34,.29,.92,1.26):
        for x in (-2.52,-2.21,2.15,2.47,2.77):
            top,point = cast((x,y,.035),(0,0,-1),.08)
            assert top.startswith('carpet_tiles_') and abs(point.z)<.002, (x,y,top)
            for z in (.20,.76,1.52):
                hit,_ = cast((x,y,z),(0,1,0),.15)
                assert hit is None, (x,y,z,hit)
                aisle_probes += 1
    for _,_,eye,target,_ in VIEWS:
        hit,_ = cast(eye,(Vector(target)-Vector(eye)).normalized(),.20)
        assert hit is None, (eye,hit)
    triangles = 0
    for obj in collection.objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert triangles < 17800, triangles
    assert not any(image.packed_file for image in bpy.data.images if image.name.startswith(PREFIX))
    return {'triangles':triangles,'objects':len(collection.objects),'boothCount':len(BOOTHS),
            'whiteWorktopProbes':len(BOOTHS),'meshChairSeatProbes':len(BOOTHS),
            'openFrontScreenProbes':len(BOOTHS),'clearAisleProbes':aisle_probes,'addedImages':0}


def gallery_views():
    def gltf(point):
        x,y,z = point
        return [x,z,-y]
    return [{'code':'LRB','spaceId':SPACE_ID,'name':name,'label':label,
             'view':{'position':gltf(eye),'target':gltf(target),'fov':fov}}
            for name,label,eye,target,fov in VIEWS]


def build():
    assert sha(BASE)==BASE_SHA
    assert all(sha(ROOT/path)==digest for path,digest,_,_ in SOURCES)
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'],collection['roomCode'] = True,ROOM
    g = RoomGeometry(collection,PREFIX)
    materials(g)
    study_area(g)
    for index,(x,y,angle) in enumerate(BOOTHS):
        at = place(x,y,angle)
        screen(g,at)
        desk(g,at,angle,show_notice=index==4)
        chair(g,at)
    objects = g.finish()
    fit = verify_fit()
    views = gallery_views()
    space = {'code':'LRB','id':SPACE_ID,'label':LABEL,'collection':COLLECTION,'scope':SCOPE,
             'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
             'interiorView':views[0]['view'],'gallery':views[0]['name']}
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    write(OUT/'audit.json',{'version':322,'building':'LRB','roomCode':ROOM,'level':'3','scope':SCOPE,
          'baselinePath':str(BASE.relative_to(ROOT)),'baselineSha256':BASE_SHA,
          'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
          'destinationCollection':COLLECTION,'collectionSpec':{'kind':'independent-room','name':COLLECTION,'scene':SCENE},
          'addedObjects':[obj.name for obj in objects],'changedObjects':[],'archivedObjects':[],
          'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
          'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
          'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
          'sourceHashes':{path:digest for path,digest,_,_ in SOURCES},
          'sources':[{'path':path,'sha256':digest,'url':url,'role':role} for path,digest,url,role in SOURCES],
          'additionalSources':[{'url':BOOKING,'role':'Current booking names the Grange Court side and labels 25–29'},
                               {'url':ARTICLE,'role':'2025 photo study of third-floor finishes and furniture'}],
          'planRegistration':{'seatGrouping':'five staggered plan glyphs at the Grange Court perimeter',
                              'sceneRegistration':'standalone study sample in local metres'},
          'limitations':['This is an open seating area on level 3, without a separate official room number.',
                         'The booking photo and August 2025 article support furniture type, fabrics and finishes on floor 3. The exact photographed booth numbers are unstated.',
                         'Chair locations and dimensions are estimated. Window divisions, shelves and adjacent tables are indicative context and no external view is reconstructed.',
                         'The floor-plan grouping does not establish the position of the rooflight shown in the article; that rooflight is outside the scope of this model.'],
          'fit':fit,'space':space,'gallerySuggestions':views})
    print('LRB_BLUE_BOOTHS322_BUILT',fit,flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX+'review_world')
    scene.world.use_nodes = True
    nodes,links = scene.world.node_tree.nodes,scene.world.node_tree.links
    ambient = nodes['Background']
    ambient.inputs['Strength'].default_value = .32
    backdrop = nodes.new('ShaderNodeBackground')
    backdrop.inputs['Color'].default_value = (.57,.61,.64,1.)
    backdrop.inputs['Strength'].default_value = .70
    rays = nodes.new('ShaderNodeLightPath')
    balance = nodes.new('ShaderNodeMixShader')
    links.new(rays.outputs['Is Camera Ray'],balance.inputs[0])
    links.new(ambient.outputs[0],balance.inputs[1])
    links.new(backdrop.outputs[0],balance.inputs[2])
    links.new(balance.outputs[0],nodes['World Output'].inputs['Surface'])
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = .11
    for i,(position,target,power,size,color) in enumerate((
        ((2.93,.88,2.34),(0,-.40,.48),180,3.1,(.79,.893,1.)),
        ((-1.62,-1.55,3.45),(.20,-.10,0),99,2.7,(1.,.943,.849)),
        ((-.66,2.71,3.07),(.08,1.31,0),65,2.1,(1.,.953,.889)),
    )):
        light = bpy.data.lights.new(PREFIX+f'review_light_{i}','AREA')
        light.energy,light.size,light.color = power,size,color
        obj = bpy.data.objects.new(light.name,light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    camera = bpy.data.objects.new(PREFIX+'review_camera',bpy.data.cameras.new(PREFIX+'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit = camera,'VERTICAL'
    scene.render.engine,scene.cycles.device = 'CYCLES','CPU'
    scene.cycles.samples,scene.cycles.use_denoising = 18,True
    scene.render.threads_mode,scene.render.threads = 'FIXED',4
    scene.render.resolution_x,scene.render.resolution_y = 1024,716
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    for name,_,eye,target,fov in VIEWS:
        camera.location = eye
        camera.data.angle_y = math.radians(fov)
        camera.rotation_euler = (Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        path = OUT / (name+'.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA==audit['baselineSha256'] and sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT),load_ui=False)
    scene = active_scene()
    assert len(bpy.data.scenes)==1 and set(scene.objects)==set(bpy.data.objects)
    assert {obj.name:object_fingerprint(obj) for obj in scene.objects}==audit['addedFingerprints']
    assert {mat.name:material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials}==audit['newMaterialGraphs']
    fit = verify_fit()
    assert fit==audit['fit']
    write(OUT/'fresh-process-verification.json',{'status':'passed-independent-native-room','freshBlenderProcess':True,
          'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],'fit':fit,
          'views':render_views(scene),'gallerySuggestions':gallery_views()})
    print('LRB_BLUE_BOOTHS322_REOPENED',fit,flush=True)


if __name__ == '__main__':
    review() if '--review' in sys.argv else build()

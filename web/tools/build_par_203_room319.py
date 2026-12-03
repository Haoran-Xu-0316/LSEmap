"""Reconstruct and independently check the documented PAR.2.03 teaching room."""

import math
from pathlib import Path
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
BASE = ROOT / 'result/blender/v318-verified/LSE_campus_detailed_v318.blend'
BASE_SHA = 'af8d2e70689a90fbe32d225b680cfcd85b52bbcf7b53ff9c916c957bddd78cdc'
OUT = ROOT / 'result/blender/par-room319'
COMPONENT = OUT / 'component.blend'
COLLECTION, SCENE, PREFIX = 'PAR203_ROOM319_study', 'ROOM319_PAR203', 'PAR203_319_'
ROOM, SPACE_ID = 'PAR.2.03', 'par-203'
LABEL = 'PAR.2.03二层案例教学室'
SCOPE = '按校方同房号平面、室内实拍与教学空间研究重建56席、八组拨片形桌、双投影和白色木桁架。2026年活动与现行设备名录确认房间仍在使用。家具样式、尺度和屋架构造按历史资料估算。'
SOURCES = (
    ('data/collections/interiors/images/46b8b29dd189_PAR.2.03.GIF',
     'fa829d3edfe0879e38530860acd50a30fa926f1580eda15c5da66a740b200ba1',
     'https://www.lse.ac.uk/assets/roomInformation/images/PAR.2.03.gif',
     'LSE Estates floor plan and 56 marked chairs, catalogue refreshed 2016'),
    ('data/collections/interiors/images/444c802de077_PAR.2.03.jpg',
     'ef5460ef8a15bd7fccc514fdf4ce4a5f930db942175c44f3858e4ae0f8fc5eb1',
     'https://www.lse.ac.uk/assets/roomInformation/images/photos/PAR.2.03.jpg',
     'Same-room photograph of painted roof structure, joinery, and furniture, capture date unlabelled'),
)
ROOM_CATALOGUE = 'https://www.lse.ac.uk/admin/timetables/confirmed/code/PAR.2.03.htm'
DESIGN_REPORT = 'https://eprints.lse.ac.uk/66994/1/Rodger_Teaching_Spaces_Report_Author_2016.pdf#page=14'
CURRENT_USE = 'https://www.lse.ac.uk/pbs/welcome/undergraduate-welcome'
AV_LIST = 'https://info.lse.ac.uk/staff/divisions/dts/services/av/teaching-room-equipment'

# Original GIF coordinates. The 42–43 px doors give an approximate one-metre
# opening. Photograph-based eaves and ridge heights are independent estimates.
SCALE, EAVES, RIDGE = .0235, 2.72, 4.51
ROOM_X = (30, 588)
ROOM_Y = (320, 656)
DOORS = {'west': (489, 528), 'east': (466, 506), 'north': (523, 565)}
WINDOWS = {'north': ((68, 143), (207, 283)),
           'south': ((61, 139), (201, 277), (340, 415), (480, 554))}
TABLES = (
    (((111, 406), (145, 481), (65, 463)), ((70, 438), (90, 414), (137, 428), (147, 452), (120, 486), (90, 481))),
    (((265, 382), (268, 501), (195, 478)), ((227, 401), (209, 428), (197, 458), (210, 495), (242, 506), (273, 484), (283, 452), (283, 419))),
    (((350, 381), (423, 481), (346, 500)), ((334, 419), (334, 449), (340, 482), (376, 505), (405, 494), (425, 459), (412, 428), (391, 398))),
    (((483, 372), (546, 417), (473, 452)), ((465, 397), (466, 428), (506, 372), (531, 389), (533, 436), (500, 451))),
    (((155, 511), (141, 632), (69, 606)), ((114, 524), (89, 548), (67, 576), (78, 614), (107, 630), (141, 617), (155, 585), (166, 552))),
    (((240, 541), (275, 613), (193, 603)), ((219, 550), (203, 576), (212, 618), (245, 627), (276, 592), (267, 559))),
    (((371, 544), (416, 614), (327, 608)), ((352, 554), (338, 585), (354, 626), (388, 625), (413, 587), (398, 557))),
    (((458, 510), (555, 602), (475, 631)), ((455, 553), (466, 585), (475, 615), (507, 629), (540, 615), (549, 574), (528, 552), (506, 526))),
)
VIEWS = (
    ('par-203-tables-and-trusses-interior', '案例桌、分组座位和白色屋架', (-5.92, -2.68, 1.65), (2.9, .28, 2.13), 55),
    ('par-203-dual-screens-interior', '双投影、讲台与原有窗洞', (5.97, -2.38, 1.66), (-2.32, 2.3, 1.95), 51),
)
FINISHES = {
    'wall': ((.63, .61, .55), .80), 'lower_wall': ((.52, .50, .45), .81),
    'ceiling': ((.69, .65, .55), .80), 'trim': ((.81, .80, .75), .56),
    'truss': ((.79, .775, .687), .62), 'light_tray': ((.72, .73, .70), .50),
    'light': ((.89, .915, .90), .44), 'carpet': ((.075, .071, .064), .94),
    'platform': ((.105, .100, .090), .94), 'white': ((.735, .74, .705), .56),
    'seat': ((.696, .708, .675), .48), 'dark': ((.27, .29, .28), .41),
    'steel': ((.39, .412, .398), .32), 'joinery': ((.413, .228, .115), .59),
    'screen': ((.835, .838, .80), .65), 'board': ((.82, .842, .828), .38),
    'equipment': ((.048, .056, .058), .46), 'daylight': ((.583, .69, .765), .62),
    'glass': ((.73, .80, .855), .21),
}


def xy(x, y):
    return (x - 309) * SCALE, (488 - y) * SCALE


X0, Y1 = xy(ROOM_X[0], ROOM_Y[0])
X1, Y0 = xy(ROOM_X[1], ROOM_Y[1])


def block(geometry, part, material, x0, x1, y0, y1, z0, z1):
    geometry.box(part, material, ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2),
                 (x1-x0, y1-y0, z1-z0))


def beam(geometry, part, material, a, b, width, depth):
    start, end = Vector(a), Vector(b)
    axis = (end - start).normalized()
    side = Vector((1, 0, 0))
    up = axis.cross(side)
    vertices = [endpoint + dx * side * width/2 + dy * up * depth/2
                for dx,dy,endpoint in ((-1,-1,start),(-1,-1,end),(-1,1,start),(-1,1,end),
                                       (1,-1,start),(1,-1,end),(1,1,start),(1,1,end))]
    geometry.add(part, material, vertices, ((2,6,4,0),(5,7,3,1),(4,5,1,0),
                                             (3,7,6,2),(1,3,2,0),(6,7,5,4)))


def configure_materials(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for name, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.diffuse_color = (*color, 1)
        material.use_nodes = True
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name == 'steel':
            shader.inputs['Metallic'].default_value = .65
        if name in ('light', 'daylight'):
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = .63 if name == 'light' else .23
        if name == 'glass':
            shader.inputs['Transmission Weight'].default_value = .76
            material['webOpacity'] = .34
        geometry.materials[name] = material


def wall_run(geometry, side, start, end, openings):
    """Build paint, wainscot and moulding around actual opening rectangles."""
    horizontal = side in ('north', 'south')
    edge = {'north': Y1, 'south': Y0, 'west': X0, 'east': X1}[side]
    outside = 1 if side in ('north', 'east') else -1

    def panel(part, material, lo, hi, z0, z1, deep=0, thickness=.19):
        normal = sorted((edge+outside*deep, edge+outside*(deep+thickness)))
        axes = (lo, hi, *normal) if horizontal else (*normal, lo, hi)
        block(geometry, part, material, *axes, z0, z1)

    cuts = sorted({start, end, *(v for v0,v1,_,_,_ in openings for v in (v0,v1))})
    for lo, hi in zip(cuts, cuts[1:]):
        opening = next((o for o in openings if o[0] <= (lo+hi)/2 <= o[1]), None)
        spans = [(0, .78, 'lower_wall'), (.78, EAVES, 'wall')]
        if opening:
            _, _, base, head, _ = opening
            spans = [(a, min(b, base), mat) for a,b,mat in spans] + [(max(a, head), b, mat) for a,b,mat in spans]
        for a, b, mat in spans:
            if b > a:
                panel('plastered_walls', mat, lo, hi, a, b)
        if not opening or opening[2] > .78:
            panel('painted_wainscot_rails', 'trim', lo, hi, .752, .81, -.030, .035)
        if not opening or opening[2] > .09:
            panel('painted_skirting', 'trim', lo, hi, 0, .104, -.022, .03)

    for lo, hi, base, head, feature in openings:
        for a,b in ((lo, lo+.046), (hi-.046, hi)):
            panel(feature+'_frame', 'joinery' if feature == 'door' else 'trim', a,b,base,head,-.032,.16)
        panel(feature+'_frame', 'joinery' if feature == 'door' else 'trim', lo,hi,head-.046,head,-.032,.16)
        if feature == 'window':
            panel('original_window_sills', 'trim', lo-.037,hi+.037,base-.048,base,-.13,.30)
            panel('painted_lower_sash_rebates', 'trim', lo,hi,base,base+.055,-.005,.158)
            panel('painted_sash_rails', 'trim', lo,hi,(base+head)/2-.017,(base+head)/2+.017,.085,.031)
            for t in (.30,.50,.70):
                bar = lo + (hi-lo)*t
                panel('painted_sash_mullions', 'trim', bar-.014,bar+.014,base,head,.085,.027)
            panel('recessed_glazing', 'glass', lo+.045,hi-.045,base+.022,head-.044,.12,.012)
            panel('soft_daylight_beyond_glass', 'daylight', lo+.017,hi-.017,base+.011,head-.020,.205,.021)


def shell(geometry):
    block(geometry, 'continuous_carpeted_floor', 'carpet', X0-.19,X1+.19,Y0-.19,Y1+.19,-.14,0)
    for side in ('north','south'):
        openings = [(*[xy(pixel, 488)[0] for pixel in span], .94,2.40,'window') for span in WINDOWS[side]]
        if side == 'north':
            openings.append((xy(DOORS[side][0],488)[0],xy(DOORS[side][1],488)[0],0,2.095,'door'))
        wall_run(geometry, side,X0,X1,openings)
    for side in ('west','east'):
        a,b = sorted(xy(309,pixel)[1] for pixel in DOORS[side])
        wall_run(geometry, side,Y0,Y1,[(a,b,0,2.095,'door')])
        edge = X0 if side == 'west' else X1
        outside = -1 if side == 'west' else 1
        depth = sorted((edge+.045*outside,edge+.089*outside))
        strip0,strip1 = a+.153,a+.284
        for low,high,base,head in ((a+.044,strip0,0,2.055),(strip1,b-.044,0,2.055),
                                  (strip0,strip1,0,1.05),(strip0,strip1,1.86,2.055)):
            block(geometry,'closed_timber_door_leaves','joinery',*depth,low,high,base,head)
        glazing_depth = sorted((edge+.060*outside,edge+.074*outside))
        block(geometry,'door_vision_panels','daylight',*glazing_depth,strip0,strip1,1.05,1.86)
        handle_depth = sorted((edge+.007*outside,edge+.047*outside))
        block(geometry,'door_pull_hardware','steel',*handle_depth,b-.163,b-.135,.94,1.087)
    # The north door is shown open with a shallow threshold behind the frame.
    block(geometry,'shallow_threshold_landings','carpet',xy(523,488)[0],xy(565,488)[0],Y1,Y1+.47,-.14,0)
    geometry.box('open_timber_door_leaves','joinery',(xy(566,488)[0]-.040,Y1+.49,1.033),(.044,.86,2.058))
    cy=(Y0+Y1)/2
    for y in (Y0,Y1):
        centre=(X0+X1)/2
        beam(geometry,'pitched_plaster_ceiling','ceiling',(centre,y,EAVES+.045),
             (centre,cy,RIDGE+.045),X1-X0+.21,.12)
    block(geometry,'painted_ridge_cap','trim',X0-.09,X1+.09,cy-.042,cy+.042,RIDGE-.069,RIDGE+.045)
    for x in (X0-.09,X1+.09):
        yz=((Y0,EAVES),(Y1,EAVES),(cy,RIDGE))
        pts=[(px,y,z) for px in (x-.095,x+.095) for y,z in yz]
        geometry.add('closed_gable_walls', 'wall', pts,
                     ((2,1,0),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5)))


def teaching_fittings(geometry):
    block(geometry,'low_carpeted_teaching_platform','platform',X0+.05,4.62,Y1-1.03,Y1-.035,0,.153)
    block(geometry,'low_carpeted_teaching_platform','platform',X0+.05,4.62,Y1-1.24,Y1-1.03,0,.067)
    for start,end in ((-3.69,-1.73),(-.14,1.94)):
        block(geometry,'paired_pull_down_projection_screens','screen',start,end,Y1-.125,Y1-.106,1.048,2.373)
        block(geometry,'screen_casings_and_pull_bars','trim',start-.038,end+.038,Y1-.175,Y1-.085,2.374,2.425)
        block(geometry,'screen_casings_and_pull_bars','trim',start,end,Y1-.147,Y1-.107,1.033,1.063)
    block(geometry,'wipe_clean_teaching_boards','board',-4.10,-3.68,Y1-.143,Y1-.109,1.10,2.35)
    x,y=xy(94,372)
    geometry.box('instructor_console','equipment',(x,y,.55),(1.50,.59,.79))
    geometry.box('instructor_console_top','steel',(x,y,.953),(1.60,.66,.047))
    geometry.box('instructor_display','equipment',(x+.42,y+.14,1.15),(.41,.064,.32),math.radians(-12))
    geometry.box('instructor_display','equipment',(x-.42,y+.14,1.122),(.26,.046,.261),math.radians(8))
    for x in (-5.4,-3.0,-.60,1.80,4.20):
        cy=(Y0+Y1)/2
        bearings=((x,Y0+.10,EAVES),(x,Y1-.10,EAVES))
        ridge=(x,cy,RIDGE-.079)
        for end in bearings:
            beam(geometry,'white_roof_principal_rafters','truss',end,ridge,.175,.152)
            halfway=Vector(end).lerp(Vector(ridge),.55)
            beam(geometry,'white_truss_bracing','truss',(x,cy,3.005),halfway,.093,.116)
        beam(geometry,'white_roof_king_posts','truss',(x,cy,3.017),ridge,.12,.12)
        beam(geometry,'white_transverse_tie_beams','truss',*bearings,.135,.124)
        block(geometry,'suspended_lighting_trays','light_tray',x-.124,x+.124,Y0+.43,Y1-.43,2.609,2.673)
        for lo,hi in ((Y0+.66,-1.57),(-1.24,.98),(1.32,Y1-.67)):
            block(geometry,'linear_diffusers','light',x-.034,x+.034,lo,hi,2.598,2.611)
    for x in (-3.0,1.8):
        geometry.box('twin_ceiling_projectors','equipment',(x,Y1-2.63,2.471),(.29,.34,.123))
        geometry.box('projector_mounts','trim',(x,Y1-2.63,2.588),(.032,.036,.121))


def rounded_plectrum(corners):
    """Round each plan-registered triangle while retaining its direction."""
    points=[Vector(xy(*p)) for p in corners]
    contour=[]
    for i, corner in enumerate(points):
        start=corner.lerp(points[i-1],.27)
        end=corner.lerp(points[(i+1)%3],.27)
        for j in range(7):
            t=j/6
            contour.append(tuple((1-t)**2*start+2*(1-t)*t*corner+t*t*end))
    return contour


def chair(geometry,x,y,rotation):
    """Refit a slim shell and polished legs from the room photograph."""
    c,s=math.cos(rotation),math.sin(rotation)

    def at(a,b,z):
        return x+c*a-s*b,y+s*a+c*b,z

    profile=((-.204,.449),(-.096,.443),(.094,.450),(.191,.516),(.225,.694),(.236,.799))
    columns=5
    rows=len(profile)
    count=columns*rows
    vertices=[]
    for skin in (0,1):
        for row,(py,pz) in enumerate(profile):
            for column in range(columns):
                t=column/(columns-1)*2-1
                rounding=.018*t*t if row < 4 else -.025*t*t
                vertices.append(at(t*(.218-.018*(row >= 4)),py+(.021*skin if row >= 3 else 0),
                                   pz+rounding-(.021*skin if row < 3 else 0)))
    faces=[]
    for skin in (0,1):
        for row in range(rows-1):
            for column in range(columns-1):
                a=skin*count+row*columns+column
                face=(a,a+1,a+columns+1,a+columns)
                faces.append(face if skin==0 else tuple(reversed(face)))
    for row in range(rows-1):
        for column in (0,columns-1):
            a=row*columns+column
            b=a+columns
            face=(a,b,b+count,a+count)
            faces.append(face if column==0 else tuple(reversed(face)))
    for row in (0,rows-1):
        for column in range(columns-1):
            a=row*columns+column
            face=(a,a+1,a+1+count,a+count)
            faces.append(tuple(reversed(face)) if row==0 else face)
    geometry.add('white_moulded_chair_shells','seat',vertices,faces)
    for side in (-1,1):
        for fore in (-1,1):
            geometry.tube('polished_chair_legs','steel',at(side*.209,fore*.191,.015),
                          at(side*.163,fore*.146,.438),.011)


def furnishings(geometry):
    chairs=[]
    for group,(corners,marks) in enumerate(TABLES):
        outline=rounded_plectrum(corners)
        geometry.prism('eight_white_plectrum_tables','white',outline,.734,.039)
        anchors=[Vector(xy(*p)) for p in corners]
        centre=sum(anchors,Vector((0,0)))/3
        for corner in anchors:
            p=centre.lerp(corner,.66)
            geometry.tube('table_legs','steel',(*p,.020),(*p,.735),.028)
        for mark in marks:
            x,y=xy(*mark)
            outward=Vector((x,y))-centre
            rotation=math.atan2(outward.y,outward.x)-math.pi/2
            chair(geometry,x,y,rotation)
            chairs.append([x,y,group])
    return chairs


def gallery_views():
    return [{'code':'PAR','spaceId':SPACE_ID,'name':name,'label':label,
             'view':{'position':[eye[0],eye[2],-eye[1]],'target':[target[0],target[2],-target[1]],'fov':fov}}
            for name,label,eye,target,fov in VIEWS]


def active_scene():
    scene=bpy.data.scenes[SCENE]
    bpy.context.window.scene=scene
    bpy.context.view_layer.update()
    return scene


def geometry_proof(chairs):
    scene=active_scene()
    objects=bpy.data.collections[COLLECTION].all_objects
    assert set(objects)==set(scene.objects) and all(obj.type=='MESH' for obj in objects)
    assert [sum(chair[2]==i for chair in chairs) for i in range(8)]==[6,8,8,6,8,6,6,8]
    graph=bpy.context.evaluated_depsgraph_get()

    def ray(a,b,family=None):
        start,end=Vector(a),Vector(b)
        direction=end-start
        hit,_,_,_,obj,_=scene.ray_cast(graph,start,direction.normalized(),distance=direction.length)
        if family:
            assert hit and obj.name.startswith(PREFIX+family),(a,b,family,obj)
        else:
            assert not hit,(a,b,obj)

    for x,y,_ in chairs:
        ray((x,y,.60),(x,y,.397),'white_moulded_chair_shells')
        ray((x,y,.04),(x,y,-.026),'continuous_carpeted_floor')
    for corners,_ in TABLES:
        centre=sum((Vector(xy(*p)) for p in corners),Vector((0,0)))/3
        ray((*centre,.86),(*centre,.70),'eight_white_plectrum_tables')
    for side in ('west','east'):
        low,high=sorted(xy(309,p)[1] for p in DOORS[side])
        edge,sign=(X0,-1) if side=='west' else (X1,1)
        for y in (low+.084,(low+high)/2,high-.084):
            for z in (.20,.87,1.96):
                ray((edge-.19*sign,y,z),(edge+.21*sign,y,z),'closed_timber_door_leaves')
    low,high=(xy(p,488)[0] for p in DOORS['north'])
    for x in (low+.09,(low+high)/2,high-.09):
        for z in (.20,1.0,1.96):
            ray((x,Y1-.25,z),(x,Y1+.24,z))
    for x in (-4.75,-2.35,.07,2.48,4.88):
        ray((x,.32,3.18),(x,.32,4.62),'pitched_plaster_ceiling')
    for start,end in ((-3.69,-1.73),(-.14,1.94)):
        ray(((start+end)/2,Y1-.63,1.57),((start+end)/2,Y1-.096,1.57),'paired_pull_down_projection_screens')
    for x in (-5.4,-3.0,-.60,1.80,4.20):
        ray((x,-.1,2.54),(x,-.1,2.62),'linear_diffusers')
    for _,_,eye,target,_ in VIEWS:
        ray(eye,Vector(eye).lerp(Vector(target),.045))
    triangles=sum(len(p.vertices)-2 for obj in objects for p in obj.data.polygons)
    images={node.image.name for obj in objects for material in obj.data.materials
            for node in material.node_tree.nodes if node.type=='TEX_IMAGE' and node.image}
    assert triangles < 22_500 and not images
    return {'triangles':triangles,'objects':len(objects),'addedImages':0,'documentedStudentPlaces':56,
            'tableSeats':[6,8,8,6,8,6,6,8],'seatAndFloorProbes':112,'tableProbes':8,
            'openDoorClearanceProbes':9,'closedDoorProbes':18,'projectorScreenProbes':2,
            'roofProbes':5,'visibleLightProbes':5,'cameraNearProbes':2}


def verify_fit():
    return geometry_proof(read(OUT / 'audit.json')['seats'])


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
    geometry=RoomGeometry(collection,PREFIX)
    configure_materials(geometry)
    shell(geometry)
    teaching_fittings(geometry)
    chairs=furnishings(geometry)
    objects=geometry.finish()
    fit=geometry_proof(chairs)
    views=gallery_views()
    space={'code':'PAR','id':SPACE_ID,'label':LABEL,'collection':COLLECTION,'scope':SCOPE,
           'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
           'interiorView':views[0]['view'],'gallery':views[0]['name']}
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    write(OUT/'audit.json',{
        'version':319,'building':'PAR','roomCode':ROOM,'level':'2','scope':SCOPE,
        'baselinePath':str(BASE.relative_to(ROOT)),'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'destinationCollection':COLLECTION,'collectionSpec':{'kind':'independent-room','name':COLLECTION,'scene':SCENE},
        'addedObjects':[obj.name for obj in objects],'changedObjects':[],'archivedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs':{material.name:material_fingerprint(material) for obj in objects for material in obj.data.materials},
        'sourceHashes':{path:digest for path,digest,_,_ in SOURCES},
        'sources':[{'path':path,'sha256':digest,'url':url,'role':role} for path,digest,url,role in SOURCES],
        'additionalSources':[ROOM_CATALOGUE,DESIGN_REPORT,CURRENT_USE,AV_LIST],
        'limitations':'The 2026 sources confirm use, while the layout and fit-out follow the historical photograph and plan. '
                      'Room scale, truss dimensions, fixture placement and open door poses are approximate. '
                      'Door and vault probes describe the model, with shallow door landings only.',
        'planRegistration':{'metresPerPixel':SCALE,'roomBoundsPixels':[ROOM_X,ROOM_Y],
                            'doorSpansPixels':DOORS,'windowSpansPixels':WINDOWS,'estimatedEavesMetres':EAVES,
                            'estimatedRidgeMetres':RIDGE,'documentedTableAndChairPixels':TABLES},
        'fit':fit,'seats':chairs,'space':space,'gallerySuggestions':views,
    })
    print('PAR203_ROOM_BUILT',fit,flush=True)


def render_views(scene):
    scene.world=bpy.data.worlds.new(PREFIX+'review_world')
    scene.world.use_nodes=True
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.21
    scene.view_settings.view_transform='AgX'
    scene.view_settings.exposure=.16
    for i,x in enumerate((-5.3,-2.6,0,2.6,5.2)):
        for j,y in enumerate((-1.67,1.66)):
            name=PREFIX+f'review_light_{i}_{j}'
            data=bpy.data.lights.new(name,'AREA')
            data.energy,data.size,data.color=94,1.8,(1,.968,.905)
            fixture=bpy.data.objects.new(name,data)
            scene.collection.objects.link(fixture)
            fixture.location=(x,y,3.025)
    camera=bpy.data.objects.new(PREFIX+'review_camera',bpy.data.cameras.new(PREFIX+'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit=camera,'VERTICAL'
    scene.render.engine,scene.cycles.device='CYCLES','CPU'
    scene.cycles.samples,scene.cycles.use_denoising=12,True
    scene.render.threads_mode,scene.render.threads='FIXED',4
    scene.render.resolution_x,scene.render.resolution_y=1024,760
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    images={}
    for name,_,eye,target,fov in VIEWS:
        camera.location,camera.data.angle_y=eye,math.radians(fov)
        camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        path=OUT/(name+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        images[str(path.relative_to(ROOT))]=sha(path)
    return images


def review():
    audit=read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA==audit['baselineSha256']
    assert sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT),load_ui=False)
    scene=active_scene()
    assert set(scene.objects)==set(bpy.data.objects) and len(bpy.data.scenes)==1
    assert {obj.name:object_fingerprint(obj) for obj in scene.objects}==audit['addedFingerprints']
    assert {material.name:material_fingerprint(material) for obj in scene.objects for material in obj.data.materials}==audit['newMaterialGraphs']
    fit=verify_fit()
    assert fit==audit['fit']
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-independent-native-room','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],'fit':fit,
        'views':render_views(scene),'gallerySuggestions':gallery_views(),
    })
    print('PAR203_ROOM_REOPENED',fit,flush=True)


if __name__ == '__main__':
    build()

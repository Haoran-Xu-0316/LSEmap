"""Build the King’s Chambers charity shop from its measured shell and 2026 fit-out drawings."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v325-verified/LSE_campus_detailed_v325.blend'
BASE_SHA = 'e5020d0741abba04ae8570ad29ac2e7816f6fbb67865858268a2a4124c8cab71'
OUT = ROOT / 'result/blender/room326'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'KGS_RAG_SHOP326_study'
SCENE = 'ROOM326_KGS_RAG_SHOP'
PREFIX = 'KGS_RAG_SHOP326_'
ROOM = 'KGS.G RAG Vintage & Charity Shop'
SPACE_ID = 'kgs-rag-shop'
LABEL = 'King’s Chambers首层RAG慈善店'
SCOPE = ('按Westminster公开实测图重建首层店铺、Portugal Street门面与后院拱窗。'
         '地面、货架和灯轨采用2026年改造图，陈列衣物为示意。')

COUNCIL = 'https://idoxpa.westminster.gov.uk/online-applications'
CONSENT = COUNCIL + '/applicationDetails.do?activeTab=documents&keyVal=TD63VORP2WU00'
SU = 'https://www.lsesu.com/support/cost-of-living/'
SOURCES = (
    ('existing-floor-2026.pdf', 'fc729c6b50d92d4ace21712150c1ce20c900e1ad76fde209f2734f81d9bee871',
     COUNCIL + '/files/2C70BD06CB0FE054B62F142C93DB2161/pdf/26_02125_ADV-EXISTING_GROUND_FLOOR_PLAN-8975435.pdf',
     '439-DWG-002 T1, measured ground floor, street frontage and rear court.'),
    ('existing-sections-2026.pdf', '5573f455092b884b692a39475d5b467ba80dc0eac4fc5da8e08e5b811b963c76',
     COUNCIL + '/files/A9AFC72532D29256DD94E2669B66BF27/pdf/26_02125_ADV-EXISTING_SECTIONS-8975433.pdf',
     '439-DWG-010 T1, four measured sections including arched Section B and shopfront Section D.'),
    ('design-access-2026.pdf', '7af8cb7a5acfe9c6485426dff1198be0291248098eefa9f214b05597b610a30e',
     COUNCIL + '/files/50E00649457EE6276C3F7EE3399A9CB7/pdf/26_02125_ADV-DESIGN_ACCESS_STATEMENT-8960037.pdf',
     'March 2026 design statement and pre-refit shopfront photograph identify this street unit.'),
    ('approved-floor-2026.pdf', '1f06e1abce403fa0b89ae7264dab018c69a4000ae6b02e85797f86051833f65c',
     COUNCIL + '/files/95D01E4C2BA3884B48BCE18A64D35B52/pdf/26_02303_LBC-PROPOSED_GROUND_FLOOR_PLAN-8970989.pdf',
     '439-DWG-101 T1 in listed consent records confirms the perimeter rails, display and enclosure.'),
    ('approved-ceiling-2026.pdf', 'e4fd71af3c8a26c39737aa34aff949c1514fe145f165c0eb004e9ff742c2599e',
     COUNCIL + '/files/3AA2156176B81E9274516029E69C3A4F/pdf/26_02303_LBC-REFLECTED_CEILING_PLAN_-_TRACK_LIGHTING_LAYOUT-8970998.pdf',
     '439-DWG-151 T1 locates two black tracks with five spots each under the mesh ceiling.'),
    ('lse-estates-newsletter-april-2026.pdf', '2b2822ac542540c35f2c9db5842c0d1428e24674b1917cf5e635c558a6f621df',
     'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/Cap-Dev/2026-April-CD-Newsletter-FINAL.pdf#page=5',
     'LSE Estates page 5 concept elevations show cool grey finishes, light oak, dark clothing rails and curtain.'),
)

OUTLINE = (
    (3.885,1.412), (4.385,-2.067), (-1.124,-2.249), (-1.134,-1.930),
    (-3.113,-1.996), (-3.100,-2.377), (-4.163,-2.125), (-4.140,-2.007),
    (-4.384,-1.958), (-4.361,-1.860), (-4.556,-1.815), (-3.849,1.223),
    (-3.782,1.165), (-3.838,.924), (-3.721,.897), (-3.699,.994), (-3.410,.927),
    (-3.282,1.478), (-3.132,1.500), (-2.926,1.551), (-2.749,1.617),
    (-2.596,1.692), (-2.460,1.776), (-2.345,1.860), (-2.207,1.983),
    (.740,2.407), (.944,.989),
)
STREET = OUTLINE[10:12]
COURT = OUTLINE[:2]
DOOR_START, DOOR_WIDTH = 1.990, .885
ARCH_U, ARCH_RADIUS = 1.795, 1.410
ARCH_SILL, ARCH_SPRING = .80, 2.22
SOFFIT, CEILING = 3.825, 2.67
TRACKS = (
    ((-2.63,1.925), (3.44,.777)),
    ((-3.16,-.05), (3.44,.19)),
)
VIEWS = (
    ('kgs-rag-shop-floor-interior', LABEL, (-3.17,-.48,1.61), (2.81,-.11,1.58), 55),
    ('kgs-rag-shop-window-interior', 'RAG慈善店陈列与街面', (3.34,-.12,1.63), (-3.46,-.28,1.52), 54),
)

FINISHES = {
    'wall': ((.680,.680,.644),.89), 'plaster': ((.760,.756,.710),.89),
    'court_brick': ((.400,.270,.201),.94), 'paving': ((.393,.379,.344),.92),
    'skirting': ((.199,.195,.178),.80), 'carpet_bed': ((.235,.235,.215),.98),
    'carpet_a': ((.256,.263,.248),.98), 'carpet_b': ((.269,.273,.258),.98),
    'carpet_c': ((.281,.281,.261),.98), 'ceiling': ((.533,.542,.522),.87),
    'ceiling_bed': ((.370,.384,.371),.91), 'rail': ((.071,.079,.074),.61),
    'frame': ((.762,.765,.713),.68), 'teal': ((.052,.202,.189),.59),
    'glass': ((.891,.961,.945),.055), 'curtain': ((.363,.357,.317),.94),
    'oak': ((.450,.310,.159),.79), 'oak_top': ((.637,.452,.241),.78),
    'weave': ((.570,.429,.238),.85), 'lamp': ((.960,.894,.743),.41),
    'fabric_ochre': ((.469,.253,.100),.91), 'fabric_claret': ((.266,.081,.073),.94),
    'fabric_denim': ((.108,.229,.367),.94), 'fabric_moss': ((.180,.252,.136),.94),
    'fabric_cream': ((.715,.688,.570),.93), 'fabric_charcoal': ((.134,.128,.117),.91),
    'fabric_indigo': ((.146,.162,.260),.95),
}
FABRICS = tuple(key for key in FINISHES if key.startswith('fabric_'))


def source_entries():
    return [{'path':f'data/collections/room326/{name}', 'sha256':digest, 'url':url, 'role':role}
            for name,digest,url,role in SOURCES]


def configure_materials(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for key, (colour, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.diffuse_color = (*colour, 1)
        material.use_nodes = True
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key == 'glass':
            shader.inputs['Transmission Weight'].default_value = .95
            shader.inputs['IOR'].default_value = 1.45
            material['webOpacity'], material['webClosedGlazing'] = .19, True
        if key == 'lamp':
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = 2.2
            material['webEmission'] = True
        if key.startswith(('carpet_', 'fabric_')) or key in ('wall','oak_top','curtain','weave'):
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 175
            noise.inputs['Detail'].default_value = 2
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Distance'].default_value = .0035
            bump.inputs['Strength'].default_value = .21
            links = material.node_tree.links
            links.new(nodes.new('ShaderNodeTexCoord').outputs['Object'], noise.inputs['Vector'])
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
        geometry.materials[key] = material


def plan_length(wall):
    return math.dist(*wall)


def wall_point(wall, u, height=0., inward=0.):
    (x0,y0), (x1,y1) = wall
    length = plan_length(wall)
    dx,dy = (x1-x0)/length, (y1-y0)/length
    return x0 + u*dx + inward*dy, y0 + u*dy - inward*dx, height


def signed_area(outline):
    return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(outline, outline[1:]+outline[:1]))/2


def wall_shape(g, family, key, wall, outline, outward, inward):
    points = list(outline)
    if signed_area(points) < 0:
        points.reverse()
    count = len(points)
    vertices = [wall_point(wall,u,z,d) for d in (outward,inward) for u,z in points]
    faces = [tuple(reversed(range(count))), tuple(range(count,2*count))]
    faces.extend((i,(i+1)%count,(i+1)%count+count,i+count) for i in range(count))
    g.add(family,key,vertices,faces)


def wall_panel(g, family, key, wall, u0, u1, z0, z1, outward=-.17, inward=.005):
    wall_shape(g,family,key,wall,((u0,z0),(u1,z0),(u1,z1),(u0,z1)),outward,inward)


def floor_clip(points, axis, limit, greater):
    clipped = []
    for a,b in zip(points,points[1:]+points[:1]):
        inside_a = (a[axis] >= limit) == greater
        inside_b = (b[axis] >= limit) == greater
        if inside_a:
            clipped.append(a)
        if inside_a != inside_b:
            frac = (limit-a[axis])/(b[axis]-a[axis])
            clipped.append(tuple(a[i]+frac*(b[i]-a[i]) for i in range(2)))
    return clipped


def installed_grid(g, family, paints, spacing, gap, base, thickness, right_edge=None):
    triangles = [tuple(OUTLINE[index] for index in tri)
                 for tri in tessellate_polygon([[Vector(p) for p in OUTLINE]])]
    for ix in range(math.floor(-4.6/spacing),math.ceil(4.5/spacing)):
        for iy in range(math.floor(-2.4/spacing),math.ceil(2.5/spacing)):
            x,y = ix*spacing,iy*spacing
            x_end = (x+spacing-gap) if right_edge is None else min(x+spacing-gap,right_edge)
            if x+gap >= x_end:
                continue
            for triangle in triangles:
                tile = triangle
                for axis, edge, greater in ((0,x+gap,True),(0,x_end,False),
                                            (1,y+gap,True),(1,y+spacing-gap,False)):
                    tile = floor_clip(tile,axis,edge,greater)
                if len(tile) >= 3 and abs(signed_area(tile)) > .0001:
                    g.prism(family,paints[(ix*7+iy*13)%len(paints)],tile,base,thickness)


def shopfront(g):
    a,b = DOOR_START,DOOR_START+DOOR_WIDTH
    end = plan_length(STREET)
    for u0,u1,z0,z1 in ((0,.065,0,SOFFIT),(b,end,0,SOFFIT),
                        (.065,a,0,.265),(.065,b,2.39,SOFFIT)):
        wall_panel(g,'street_reveal','plaster',STREET,u0,u1,z0,z1,-.24,.004)
    for u0,u1 in ((.065,.121), (a-.040,a), (b-.015,b+.035)):
        wall_panel(g,'painted_shopfront_frames','frame',STREET,u0,u1,.245,2.405,-.06,.049)
    for z0,z1 in ((.244,.294),(1.99,2.038),(2.335,2.404)):
        wall_panel(g,'painted_shopfront_frames','frame',STREET,.065,a,z0,z1,-.06,.049)
    wall_panel(g,'street_showcase_glass','glass',STREET,.119,a-.038,.294,1.992,-.022,-.009)
    for u0,u1 in ((.119,.740),(.774,1.354),(1.387,a-.040)):
        wall_panel(g,'street_transom_glass','glass',STREET,u0,u1,2.038,2.335,-.022,-.009)
    for u in (.757,1.370):
        wall_panel(g,'painted_shopfront_frames','frame',STREET,u-.019,u+.019,2.02,2.353,-.06,.049)
    wall_panel(g,'teal_door_transom','teal',STREET,a,b,2.05,2.4,-.052,.039)
    wall_panel(g,'stone_threshold','plaster',STREET,a,b,-.023,.001,-.27,.13)
    angle = math.radians(69)
    hinge = wall_point(STREET,a+.017)[:2]
    door_end = wall_point(STREET,a+.017+.842*math.cos(angle),0,.842*math.sin(angle))[:2]
    door = hinge,door_end
    for u0,u1,z0,z1 in ((0,.065,0,2.055),(.780,.842,0,2.055),
                        (.065,.780,0,.315),(.065,.780,1.990,2.055)):
        wall_panel(g,'open_teal_door','teal',door,u0,u1,z0+.016,z1+.016,-.023,.026)
    wall_panel(g,'door_vision_panel','glass',door,.064,.781,.330,2.007,-.008,.004)
    for side in (-.048,.050):
        g.tube('door_pull','rail',wall_point(door,.753,.845,side),wall_point(door,.753,1.10,side),.012)
    wall_panel(g,'street_paving','paving',STREET,-.9,4.15,-.113,-.022,-2.0,-.16)


def court_window(g):
    left,right = ARCH_U-ARCH_RADIUS,ARCH_U+ARCH_RADIUS
    arch = [(ARCH_U+ARCH_RADIUS*math.cos(math.pi*i/24),
             ARCH_SPRING+ARCH_RADIUS*math.sin(math.pi*i/24)) for i in range(25)]
    for a,b in ((0,left),(right,plan_length(COURT))):
        wall_panel(g,'courtyard_arch_piers','plaster',COURT,a,b,0,SOFFIT,-.28,.004)
    wall_panel(g,'courtyard_arch_sill','plaster',COURT,left,right,0,ARCH_SILL,-.28,.015)
    for p,q in zip(arch,arch[1:]):
        wall_shape(g,'courtyard_arch_head','plaster',COURT,(q,p,(p[0],SOFFIT),(q[0],SOFFIT)),-.28,.004)
    outer = [(ARCH_U+(ARCH_RADIUS+.045)*math.cos(math.pi*i/24),
              ARCH_SPRING+(ARCH_RADIUS+.045)*math.sin(math.pi*i/24)) for i in range(25)]
    for i in range(24):
        wall_shape(g,'courtyard_arch_frame','rail',COURT,(arch[i],arch[i+1],outer[i+1],outer[i]),-.195,-.129)
    wall_shape(g,'courtyard_arch_glass','glass',COURT,[(left,ARCH_SILL),(right,ARCH_SILL),*arch],-.178,-.163)
    for u in (left,ARCH_U-.52,ARCH_U+.52,right):
        ceiling = ARCH_SPRING+math.sqrt(max(0,ARCH_RADIUS**2-(u-ARCH_U)**2))
        wall_panel(g,'courtyard_arch_mullions','rail',COURT,u-.023,u+.023,ARCH_SILL,ceiling,-.202,-.122)
    for height in (ARCH_SILL,1.58,ARCH_SPRING):
        wall_panel(g,'courtyard_arch_mullions','rail',COURT,left,right,height-.022,height+.022,-.202,-.122)
    wall_panel(g,'courtyard_sill_reveal','paving',COURT,left-.09,right+.09,.775,.813,-.30,.105)
    wall_panel(g,'courtyard_paving','paving',COURT,-.2,3.8,-.23,-.12,-2.5,-.23)
    wall_panel(g,'courtyard_context_wall','court_brick',COURT,-.45,4.1,-.12,3.12,-2.70,-2.50)


def build_shell(g):
    g.prism('floor_substrate','carpet_bed',OUTLINE,-.14,.128)
    installed_grid(g,'carpet_tiles',('carpet_a','carpet_b','carpet_c'),.50,.0015,-.010,.010)
    for index,(a,b) in enumerate(zip(OUTLINE,OUTLINE[1:]+OUTLINE[:1])):
        if index in (0,10):
            continue
        wall = a,b
        end = plan_length(wall)
        if 17 <= index <= 23:
            for z0,z1 in ((0,.49),(2.30,SOFFIT)):
                wall_panel(g,'curved_lobby_partition','plaster',wall,0,end,z0,z1)
            wall_panel(g,'curved_lobby_glass','glass',wall,0,end,.49,2.30,-.064,-.047)
            wall_panel(g,'curved_lobby_frame','frame',wall,0,.033,.48,2.315,-.086,-.018)
            wall_panel(g,'lobby_backdrop','wall',wall,-.004,end+.004,.49,2.30,-.52,-.49)
        else:
            wall_panel(g,'existing_plaster_walls','wall',wall,-.007,end+.007,0,SOFFIT,-.144,.001)
        wall_panel(g,'perimeter_skirting','skirting',wall,0,end,.000,.084,-.004,.020)
    shopfront(g)
    court_window(g)
    g.prism('upper_soffit','plaster',OUTLINE,SOFFIT,.135)
    installed_grid(g,'suspended_mesh_panels',('ceiling',),.60,.008,CEILING,.019,3.11)
    ceiling_outline = floor_clip(OUTLINE,0,3.11,False)
    g.prism('mesh_ceiling_backing','ceiling_bed',ceiling_outline,CEILING+.029,.022)
    reveal = [p for p in ceiling_outline if abs(p[0]-3.11)<.001]
    if len(reveal) == 2:
        wall_panel(g,'ceiling_window_reveal','plaster',reveal,0,plan_length(reveal),CEILING-.036,CEILING+.041,-.043,.039)


def rail_points(track):
    start,end = map(Vector,track)
    return [start.lerp(end,t) for t in (.043,.264,.486,.706,.922)]


def ceiling_lights(g):
    for track in TRACKS:
        start,end = map(Vector,track)
        delta = end-start
        middle = (start+end)/2
        g.box('black_lighting_tracks','rail',(*middle,CEILING-.024),
              (delta.length,.042,.035),math.atan2(delta.y,delta.x))
        for i,point in enumerate(rail_points(track)):
            x,y = point
            bulb_end = (x+.051*((i%2)*2-1),y+.039,CEILING-.202)
            bulb_start = (x,y,CEILING-.079)
            g.tube('black_track_spots','rail',bulb_start,bulb_end,.048)
            tip = Vector(bulb_end)+(Vector(bulb_end)-Vector(bulb_start)).normalized()*.005
            g.tube('track_spot_lenses','lamp',bulb_end,tip,.037)


def garment(g, x, y, upper, key, variant):
    hem = .55+.049*(variant%4)
    shoulder = .168+.013*(variant%3)
    sleeve = .07*(variant%4)
    profile = ((-.067,upper),(-shoulder,upper-.06),(-.255,upper-.20-sleeve),(-.207,upper-.26-sleeve),
               (-.159,upper-.19),(-.151,upper-hem),(.157,upper-hem),(.156,upper-.19),
               (.213,upper-.26-sleeve),(.257,upper-.20-sleeve),(shoulder,upper-.06),(.066,upper),(.0,upper-.057))
    turn = (variant%5-2)*.047
    normal = (math.cos(turn),math.sin(turn))
    span = (-normal[1],normal[0])
    start = (x-.32*span[0],y-.32*span[1])
    end = (x+.32*span[0],y+.32*span[1])
    points = list(profile)
    if signed_area(points)<0:
        points.reverse()
    centre = upper-hem*.50
    rings = ((-.031,.90),(-.021,1),(.021,1),(.031,.90))
    vertices = [wall_point((start,end),.32+u*scale,centre+(z-centre)*scale,
                           width+.008*math.sin(u*27+variant))
                for width,scale in rings for u,z in points]
    count = len(points)
    faces = [tuple(reversed(range(count))),tuple(range(3*count,4*count))]
    for ring in range(3):
        for pos in range(count):
            a,b = ring*count+pos, ring*count+(pos+1)%count
            faces.append((a,b,b+count,a+count))
    g.add('illustrative_clothing',key,vertices,faces)
    g.tube('coat_hangers','oak_top',(x,y-.15,upper-.034),(x,y,upper+.047),.008)
    g.tube('coat_hangers','oak_top',(x,y+.15,upper-.034),(x,y,upper+.047),.008)
    g.tube('hanger_hooks','rail',(x,y,upper+.041),(x,y,upper+.078),.0055)


def drawer(g, x, y, width, face):
    g.box('oak_display_units','oak',(x,y,.260),(width,.485,.49))
    g.box('oak_tops','oak_top',(x,y,.522),(width+.035,.516,.034))
    for i in (-.18,.18):
        g.box('woven_drawer_fronts','weave',(x+width*i,y+face*.246,.269),(width*.347,.023,.303))
        g.box('drawer_pulls','rail',(x+width*i,y+face*.266,.337),(.105,.024,.026))


def build_fittings(g):
    rails = ((-2.93,3.23,-1.770,1.68,27),(-2.035,-.99,1.66,1.71,5),
             (1.24,3.29,.70,1.71,8))
    seed = 0
    for start,end,y,height,count in rails:
        g.tube('black_clothing_rails','rail',(start,y,height),(end,y,height),.022)
        for i in range(math.ceil((end-start)/1.12)+1):
            x = start +(end-start)*i/math.ceil((end-start)/1.12)
            g.tube('black_clothing_rail_posts','rail',(x,y,.045),(x,y,height),.019)
            g.box('clothing_rail_foot','rail',(x,y,.023),(.107,.405,.030))
        for i in range(count):
            x = start+(end-start)*(i+.5)/count+.013*math.sin((seed+1)*4.2)
            garment(g,x,y,height-.076,FABRICS[(seed*5+seed//6)%len(FABRICS)],seed)
            seed += 1
    for x in (-.34,2.66):
        drawer(g,x,-1.819,1.01,1)
    drawer(g,2.56,.773,.94,-1)
    for x in (-2.07,-.76):
        g.box('display_island_legs','rail',(x,-.37,.343),(.042,.45,.630))
    g.box('display_island_oak_top','oak_top',(-1.39,-.370,.683),(1.58,.55,.051))
    g.box('display_island_shelf','oak',(-1.39,-.370,.214),(1.51,.49,.039))
    for i in range(5):
        x=-1.973+i*.284
        for j in range(3):
            g.box('illustrative_folded_stock',FABRICS[(i*3+j)%len(FABRICS)],
                  (x,-.37+.012*(j-1),.731+j*.038),(.236-.016*j,.303-.014*j,.037),.042*(i%3-1))
    g.box('fitting_partition','wall',(.194,1.524,1.094),(.050,1.079,2.185),.13)
    curtain_outline = [(x,1.001+.13*x+.034*math.sin(i*math.pi/2))
                       for i in range(40) for x in [-.744+i*.038]]
    g.prism('pleated_fitting_screen','curtain',curtain_outline+
            [(x,y+.022) for x,y in reversed(curtain_outline)],.049,2.118)
    g.tube('fitting_curtain_rail','rail',(-.76,.891,2.18),(.76,1.11,2.18),.014)


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    return scene


def verify_fit():
    scene = active_scene()
    layer = bpy.context.view_layer
    layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    collection = bpy.data.collections[COLLECTION]
    assert set(collection.objects) == set(scene.objects)

    floor_probes = ((-3.48,-.50),(-2.58,.30),(-1.60,.32),(-.58,.26),
                    (.35,.28),(1.42,-.16),(2.55,-.21),(3.66,-.12))
    for x,y in floor_probes:
        found, hit, *_ = scene.ray_cast(depsgraph,(x,y,.26),(0,0,-1),distance=.34)
        assert found and abs(hit.z)<.016, (x,y,hit)
        found, hit, *_ = scene.ray_cast(depsgraph,(x,y,1.25),(0,0,1),distance=.84)
        assert not found, (x,y,hit)

    # This checks modeled doorway geometry, not the compliance of the public route.
    threshold_probes = 0
    for inward in (-.16,.1,.38):
        for shift in (.33,.55,.73):
            x,y,_ = wall_point(STREET,DOOR_START+shift,0,inward)
            found, hit, *_ = scene.ray_cast(depsgraph,(x,y,1.38),(0,0,1),distance=.60)
            assert not found, ('doorway',inward,shift,hit)
            threshold_probes += 1

    # Test transmitted sightlines through the real arched opening without assuming
    # that unrelated materials and images from the campus are absent.
    window_probes = 0
    for u,z in ((.87,1.13),(1.49,1.87),(2.17,2.43),(1.80,3.34)):
        inside = Vector(wall_point(COURT,u,z,.125))
        direction = Vector(wall_point(COURT,u,z,-1))-inside
        hit, entrance, _, _, pane, _ = scene.ray_cast(depsgraph,inside,direction.normalized(),distance=1.)
        assert hit and 'courtyard_arch_glass' in pane.name, (u,z,pane)
        assert .25 < (entrance-inside).length < .35, (u,z,entrance)
        window_probes += 1
    materials = {material for obj in collection.objects for material in obj.data.materials}
    assert all(material.name.startswith(PREFIX) for material in materials)
    assert not {node.image for material in materials if material.use_nodes
                for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image}
    shader = bpy.data.materials[PREFIX+'glass'].node_tree.nodes['Principled BSDF']
    assert shader.inputs['Transmission Weight'].default_value >= .90
    for obj in collection.objects:
        obj.data.calc_loop_triangles()
    triangles = sum(len(obj.data.loop_triangles) for obj in collection.objects)
    assert triangles<22000, triangles
    return {'floorAreaSquareMetres':round(abs(signed_area(OUTLINE)),2),
            'soffitMetres':SOFFIT,'floorToSuspendedCeilingMetres':CEILING,
            'openDoorLeafWidthMetres':DOOR_WIDTH,'courtyardArchWidthMetres':2*ARCH_RADIUS,
            'mainAisleFloorAndHeadroomProbes':len(floor_probes),'doorwayProbes':threshold_probes,
            'courtyardGlazingDepthProbes':window_probes,'litTracks':2,'spotUnits':10,
            'objects':len(collection.objects),'triangles':triangles,'newImageTextures':0}


def gallery_views():
    def web(point):
        x,y,z = point
        return [x,z,-y]
    return [{'code':'KGS','spaceId':SPACE_ID,'name':name,'label':label,
             'view':{'position':web(eye),'target':web(target),'fov':fov}}
            for name,label,eye,target,fov in VIEWS]


def build():
    sources = source_entries()
    assert sha(BASE)==BASE_SHA
    assert all(sha(ROOT/source['path'])==source['sha256'] for source in sources)
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'],collection['roomCode'] = True,ROOM
    geometry = RoomGeometry(collection,PREFIX)
    configure_materials(geometry)
    build_shell(geometry)
    ceiling_lights(geometry)
    build_fittings(geometry)
    objects = geometry.finish()
    fit,views = verify_fit(),gallery_views()
    space = {'code':'KGS','id':SPACE_ID,'label':LABEL,'collection':COLLECTION,'scope':SCOPE,
             'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
             'interiorView':views[0]['view'],'gallery':views[0]['name']}
    collection['authoringRecord'] = json.dumps(space,ensure_ascii=False)
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    write(OUT/'audit.json',{
        'version':326,'building':'KGS','roomCode':ROOM,'level':'G','scope':SCOPE,
        'baselinePath':str(BASE.relative_to(ROOT)),'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'destinationCollection':COLLECTION,
        'collectionSpec':{'kind':'independent-room','name':COLLECTION,'scene':SCENE},
        'addedObjects':[obj.name for obj in objects],'archivedObjects':[],'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes':{source['path']:source['sha256'] for source in sources},
        'sources':sources,
        'additionalSources':[{'url':CONSENT,'role':'26/02303/LBC listed building consent file, granted June 2026.'},
                             {'url':SU,'role':'LSESU confirms summer 2026 refurbishment and announces November 10 reopening.'}],
        'registration':{'datum':'KGS shop finished floor; +X from Portugal Street towards the rear court',
                        'scale':'Calibrated against the 3m printed ground-floor and section bars',
                        'street':'Independent street threshold beside the King’s Chambers main hall',
                        'entry':'Use this ground-floor space directly from KGS; it is a single shop study.'},
        'limitations':[
            'The sixth source is a design illustration. Post-refurbishment interior photography and current dimensions have not been independently documented.',
            'Finish colours and fitting details are design-based estimates. Display stock and short court sightlines are illustrative.',
            'Ray probes verify the room geometry. Public access and wheelchair clearances were not assessed on site.',
        ],
        'space':space,'fit':fit,'gallerySuggestions':views,
    })
    print('KGS_RAG_SHOP326_BUILT',fit,flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX+'review_world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs[0].default_value = (.63,.77,.89,1)
    background.inputs['Strength'].default_value = .36
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.49
    daylight = (
        ((-6.1,-.18,2.21),(-2.3,-.32,.90),760,3.4,(.88,.94,1)),
        ((5.73,-.30,2.88),(2.45,-.18,1.26),870,2.1,(.89,.94,1)),
        ((3.59,-.44,3.31),(1.51,-1.35,.64),88,1.65,(1,.96,.90)),
    )
    retail = [((x,y,CEILING-.21),(x,y+(.47 if row==0 else -.51),.86),48,.32,(1.,.898,.74))
              for row,track in enumerate(TRACKS) for x,y in rail_points(track)]
    for index,(position,target,power,width,colour) in enumerate((*daylight,*retail)):
        label = PREFIX+f'review_light_{index:02d}'
        light = bpy.data.lights.new(label,'AREA')
        light.energy,light.size,light.color = power,width,colour
        obj = bpy.data.objects.new(label,light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    camera = bpy.data.objects.new(PREFIX+'review_camera',bpy.data.cameras.new(PREFIX+'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit = camera,'VERTICAL'
    scene.render.engine,scene.cycles.device = 'CYCLES','CPU'
    scene.cycles.samples,scene.cycles.use_denoising = 18,True
    scene.render.threads_mode,scene.render.threads = 'FIXED',4
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 1120,790,100
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    for name,_,eye,target,fov in VIEWS:
        camera.location,camera.data.angle_y = eye,math.radians(fov)
        camera.rotation_euler = (Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        image = OUT/(name+'.png')
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(image.relative_to(ROOT))] = sha(image)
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
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-independent-native-room','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],
        'fit':fit,'views':render_views(scene),'gallerySuggestions':gallery_views(),
    })
    print('KGS_RAG_SHOP326_REOPENED',fit,flush=True)


if __name__ == '__main__':
    review() if '--review' in sys.argv else build()

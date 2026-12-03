"""Reconstruct the documented Marshall Building B2 sports hall and B1 balcony."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v324-verified/LSE_campus_detailed_v324.blend'
BASE_SHA = '3df23603b9a51c79b1468cba651ddcd6af17d9fa70274b4b64146f3f872eb074'
OUT = ROOT / 'result/blender/mar-sports-room325'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'MAR_SPORTS_HALL325_study'
SCENE = 'ROOM325_MAR_SPORTS_HALL'
PREFIX = 'MAR_SPORTS_HALL325_'
ROOM = 'MAR.B2 Sports Hall'
SPACE_ID = 'mar-sports-hall'
LABEL = 'Marshall Building地下体育馆'
SCOPE = ('按2026年LSESU实照、同址空场照片和Grafton楼层图重建B2多功能体育馆及B1观景廊。'
         '采用校方公布的34.5×20×7.5米场馆尺寸，设备和线位按照片估算。')

SU = 'https://www.lsesu.com/sport/marshall-building/spaces/sports-hall/'
SURVEY = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/marshall-building'
FACILITIES = ('https://info.lse.ac.uk/current-students/estates-division/Assets/Documents/'
              '26-0096-Facilities-Guide-2026-27-high-res.PDF#page=71')
ACOUSTICS = ('https://knauf.com/en-GB/case-studies/knauf-ceiling-solutions/education/'
             'the-marshall-building-london-school-of-economics')
SOURCES = (
    ('data/collections/campus-photo-evidence-2026/mar-sports-hall-2026-09.jpg',
     'd883635dbaf0dfcc0c8c2d8b672c03f2f4dbabfff5f53646fe1b994b6e8544f4',
     'https://www.flickr.com/photos/199177136@N04/55587424109/',
     'LSESU Welcome 2026 with visible September 2026 film imprint. Confirms wall panels, hoops, gathered netting and linear lights.'),
    ('data/collections/mar-sports-room325/lsesu-court-empty.jpg',
     '553ee2e94cb3139955d3b30f3fe2f50c53edde364a65af32c6b39570cdbbb2a8',
     SU, 'Official empty-court photograph, EXIF capture 2021-12-09. Resolves finishes, wall tie pattern, equipment and coloured line families.'),
    ('data/collections/mar-sports-room325/grafton-b1-b2-plan.pdf',
     'f7988815eca1e777dd64f383c0dc967cd719cb831eae86a6f447424d76df34db',
     'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/Marshall-Building/'
     'GRAFTON-ARCHITECTS-LSE-Exhibition-sports-arts-rehearsal-spaces.pdf',
     '2017 design exhibition plans register the double-height B2 rectangle, four court bays and B1 gallery. Built photos govern finishes and door positions.'),
    ('data/collections/architecture_round5/images/MAR/MAR_mar_kane_22.jpg',
     'ee372cb7174867e55a89e8133ee276a9e6935a9155f1360f4af1ed71ca0cfcee',
     'https://nickkane.co.uk/wp-content/uploads/2022/11/lse61_0028_5.jpg',
     'Built B1 photograph confirms open dark steel balustrade, concrete piers, floor grilles and the adjacent glazed squash-court sightline.'),
    ('data/collections/architecture_round5/images/MAR/MAR_mar_kane_23.jpg',
     'c3ddd93ceaefe041f6447bfb518864f52668cacf80613732df59504cdb2af051',
     'https://nickkane.co.uk/wp-content/uploads/2022/11/lse62_0154.jpg',
     'Built floor-level reverse view confirms upper end glazing, finishes, exposed services and open long-side gallery.'),
    ('data/collections/mar-sports-room325/accessable-entrance.jpg',
     '5b75375adf11913b8e5e75dc1f8cea0ca96f7b8953ffc55a3162bdb5afedb0d5',
     SURVEY, 'AccessAble sports hall photo 1, EXIF capture 2022-07-05. Primary leaf width documented at 89 cm.'),
)

HALF_LENGTH, HALF_WIDTH, SOFFIT = 17.25, 10.0, 7.50
BALCONY, GALLERY_EDGE = 3.68, 12.94
COURT_CENTRES = (-12.8, -5.6, 5.6, 12.8)
END_WINDOWS = ((-8.50,-3.20), (-2.71,2.65), (3.16,8.48))
GALLERY_COLUMNS = (-15.95, -5.55, 5.63, 15.92)
VIEWS = (
    ('mar-sports-hall-court-interior', LABEL, (-14.5,-5.85,1.72), (6.6,1.55,3.03), 59),
    ('mar-sports-hall-gallery-interior', 'B1观景廊与多功能球场', (9.85,11.08,5.32), (-6.4,-5.71,2.16), 57),
)
FINISHES = {
    'court': ((.675,.576,.406), .73), 'charcoal_line': ((.043,.054,.063), .77),
    'blue_line': ((.046,.231,.485), .73), 'red_line': ((.510,.058,.062), .75),
    'green_line': ((.058,.229,.144), .77), 'white_line': ((.832,.842,.810), .70),
    'orange_line': ((.731,.322,.092), .72), 'yellow_line': ((.782,.617,.139), .73),
    'concrete': ((.569,.552,.513), .87), 'concrete_light': ((.592,.572,.534), .87),
    'concrete_joint': ((.458,.438,.400), .90), 'tie_recess': ((.315,.305,.278), .92),
    'brick': ((.457,.413,.346), .91), 'deck': ((.312,.306,.290), .64),
    'soffit': ((.695,.677,.628), .90), 'tile_seam': ((.633,.613,.560), .93),
    'slat_bed': ((.194,.153,.111), .92), 'wood': ((.383,.279,.174), .84),
    'wood_light': ((.425,.313,.201), .82), 'bench': ((.542,.400,.239), .74),
    'door': ((.136,.128,.117), .67), 'dark_metal': ((.060,.061,.058), .63),
    'steel': ((.514,.515,.499), .34), 'duct': ((.754,.753,.721), .52),
    'fixture': ((.808,.810,.788), .48), 'lamp': ((.920,.948,.978), .35),
    'exit': ((.056,.463,.313), .48), 'soft_light': ((.716,.776,.821), .78),
    'board_glass': ((.840,.921,.971), .125), 'lightwell_glass': ((.816,.909,.950), .15),
    'vision_glass': ((.751,.857,.897), .17), 'rim': ((.682,.087,.032), .48),
    'net_white': ((.797,.794,.728), .92), 'net_green': ((.034,.269,.220), .92),
    'scoreboard': ((.033,.047,.073), .59), 'squash_white': ((.797,.806,.797), .75),
}


def configure_materials(g):
    for material in g.materials.values():
        bpy.data.materials.remove(material)
    g.materials.clear()
    for key, (colour, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.diffuse_color = (*colour, 1)
        material.use_nodes = True
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key == 'steel':
            shader.inputs['Metallic'].default_value = .70
        if key.endswith('_glass'):
            shader.inputs['Transmission Weight'].default_value = .93
            shader.inputs['IOR'].default_value = 1.47
            material['webOpacity'] = .22 if key != 'vision_glass' else .33
            material['webClosedGlazing'] = True
        if key in ('lamp', 'exit', 'soft_light'):
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = {'lamp':2.0,'exit':.8,'soft_light':.33}[key]
            material['webEmission'] = True
        if key in ('concrete', 'court', 'soffit', 'deck'):
            nodes = material.node_tree.nodes
            noise = nodes.new('ShaderNodeTexNoise')
            coords = nodes.new('ShaderNodeTexCoord')
            noise.inputs['Scale'].default_value = 8 if key == 'concrete' else 23
            noise.inputs['Detail'].default_value = 2
            ramp = nodes.new('ShaderNodeValToRGB')
            for knot, strength in zip(ramp.color_ramp.elements, (.91,1.085), strict=True):
                knot.color = (*(c * strength for c in colour), 1)
            material.node_tree.links.new(coords.outputs['Object'], noise.inputs['Vector'])
            material.node_tree.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
            material.node_tree.links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
        g.materials[key] = material


def box(g, family, material, x0, x1, y0, y1, z0, z1):
    if min(x1-x0, y1-y0, z1-z0) > 1e-6:
        g.box(family,material,((x0+x1)/2,(y0+y1)/2,(z0+z1)/2),(x1-x0,y1-y0,z1-z0))


def aligned_box(g, family, material, axis, u0, u1, n0, n1, z0, z1):
    # u is along the wall and n is normal to it, in the room datum.
    if axis == 'x':
        box(g,family,material,n0,n1,u0,u1,z0,z1)
    else:
        box(g,family,material,u0,u1,n0,n1,z0,z1)


def court_surface(g):
    """Partition one surface into paint regions so no lines can depth-fight."""
    vertices, polygons, paints = [], [], []

    def polygon(points, colour):
        offset = len(vertices)
        vertices.extend(Vector(v) for v in points)
        polygons.append(tuple(range(offset,len(vertices))))
        paints.append(colour)

    def lines(points, colour, width=.050):
        for start,end in zip(points,points[1:]):
            a,b=Vector(start),Vector(end)
            direction=(b-a).normalized()
            side=Vector((-direction.y,direction.x)) * (width/2)
            polygon((a-side,b-side,b+side,a+side),colour)

    def bounds(x0,x1,y0,y1,colour):
        lines(((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)),colour)

    def arc(x,y,r,start,end,colour,steps=38):
        angles=(math.radians(start + (end-start)*i/steps) for i in range(steps+1))
        lines([(x+r*math.cos(a),y+r*math.sin(a)) for a in angles],colour)

    polygon(((-HALF_LENGTH,-HALF_WIDTH),(HALF_LENGTH,-HALF_WIDTH),
             (HALF_LENGTH,HALF_WIDTH),(-HALF_LENGTH,HALF_WIDTH)),'court')
    bounds(-15.1,15.1,-8.5,8.5,'red_line')
    arc(0,0,.44,0,360,'red_line',20)
    bounds(-16.0,16.0,-8.13,8.13,'blue_line')
    lines(((-16,0),(16,0)),'blue_line')
    bounds(-9,9,-4.5,4.5,'green_line')
    for x in (-3.0,3.0):
        lines(((x,-4.5),(x,4.5)),'green_line')
    arc(0,0,3.05,0,360,'orange_line',48)
    for side in (-1,1):
        arc(side*13.98,0,4.8,90,270 if side>0 else -90,'red_line')
        arc(side*13.96,0,5.23,90,270 if side>0 else -90,'yellow_line')
    bounds(-14,14,-7.5,7.5,'charcoal_line')
    lines(((0,-HALF_WIDTH+.12),(0,HALF_WIDTH-.12)),'charcoal_line',.065)
    arc(0,0,1.8,0,360,'charcoal_line',48)
    for side in (-1,1):
        x0,x1=sorted((side*14,side*8.2))
        bounds(x0,x1,-2.45,2.45,'charcoal_line')
        arc(side*8.2,0,1.80,90,270 if side>0 else -90,'charcoal_line',24)
        arc(side*12.4,0,6.72,90,270 if side>0 else -90,'charcoal_line')
    for centre in COURT_CENTRES:
        x0,x1=centre-3.05,centre+3.05
        bounds(x0,x1,-6.70,6.70,'white_line')
        for x in (x0+.46,x1-.46):
            lines(((x,-6.7),(x,6.7)),'white_line',.041)
        for y in (-5.94,-1.98,1.98,5.94):
            lines(((x0,y),(x1,y)),'white_line',.041)
        for lo,hi in ((-6.7,-1.98),(1.98,6.7)):
            lines(((centre,lo),(centre,hi)),'white_line',.041)

    coords,_,faces,_,_,owners=delaunay_2d_cdt(vertices,[],polygons,0,1e-6,True)
    assigned=[(face,paints[max(source)]) for face,source in zip(faces,owners,strict=True) if source]
    mesh=bpy.data.meshes.new(PREFIX+'court_and_inlaid_markings')
    mesh.from_pydata([(xy.x,xy.y,0) for xy in coords],[],[face for face,_ in assigned])
    materials=list(dict.fromkeys(paints))
    for key in materials:
        mesh.materials.append(g.materials[key])
    material_indices={key:i for i,key in enumerate(materials)}
    mesh.update()
    uv=mesh.uv_layers.new(name='SurfaceUV')
    for face,(_,key) in zip(mesh.polygons,assigned,strict=True):
        face.material_index=material_indices[key]
        for index in face.loop_indices:
            uv.data[index].uv=mesh.vertices[mesh.loops[index].vertex_index].co.xy
    obj=bpy.data.objects.new(mesh.name,mesh)
    g.collection.objects.link(obj)


def wall(g, axis, normal, span, top, doors):
    depth=.24
    outward=1 if normal>0 else -1
    n0,n1=sorted((normal,normal+outward*depth))
    starts=[-span,*(a for a,_ in doors),*(b for _,b in doors),span]
    positions=sorted(starts)
    for lo,hi in zip(positions,positions[1:]):
        is_door=(lo,hi) in doors
        aligned_box(g,'board_cast_wall','concrete',axis,lo,hi,n0,n1,2.16 if is_door else 0,top)
        if is_door:
            portal(g,axis,normal,lo,hi)
    for z in (1.12, 2.29, 3.42, 4.60):
        if z>=top:
            break
        for lo,hi in zip(positions,positions[1:]):
            if (lo,hi) in doors and z<2.16:
                continue
            skin=sorted((normal-outward*.002,normal))
            aligned_box(g,'shutter_joints','concrete_joint',axis,lo,hi,*skin,z-.003,z+.003)
    vertices,faces=[],[]
    face_plane=normal-outward*.003
    for step in range(math.ceil(2*span/1.23)):
        u=-span+.35+step*1.23
        if u>=span-.16:
            break
        for z in (.62,1.75,2.86,4.02):
            if z>=top-.16 or (z<2.16 and any(lo-.10<u<hi+.10 for lo,hi in doors)):
                continue
            face=[]
            for corner in range(6):
                angle=corner*math.tau/6
                along,height=u+.012*math.cos(angle),z+.012*math.sin(angle)
                face.append(len(vertices))
                vertices.append((face_plane,along,height) if axis=='x' else (along,face_plane,height))
            reverse=outward>0 if axis=='x' else outward<0
            faces.append(tuple(reversed(face)) if reverse else tuple(face))
    mesh=bpy.data.meshes.new(PREFIX+'form_tie_impressions')
    mesh.from_pydata(vertices,[],faces)
    mesh.materials.append(g.materials['tie_recess'])
    mesh.update()
    obj=bpy.data.objects.new(mesh.name,mesh)
    g.collection.objects.link(obj)


def portal(g, axis, normal, lo, hi):
    outward=1 if normal>0 else -1
    def add(family,material,u0,u1,d0,d1,z0,z1):
        n0,n1=sorted((normal+d0*outward,normal+d1*outward))
        aligned_box(g,family,material,axis,u0,u1,n0,n1,z0,z1)
    for a,b in ((lo,lo+.047),(hi-.047,hi)):
        add('door_jambs','steel',a,b,-.016,.123,0,2.13)
    add('door_jambs','steel',lo,hi,-.016,.123,2.115,2.16)
    leaves=((lo+.047,lo+.937),(lo+.950,hi-.047)) if hi-lo>1.25 else ((lo+.047,hi-.047),)
    for a,b in leaves:
        vision=b-.196
        add('charcoal_doors','door',a,b,.037,.107,.016,.55)
        add('charcoal_doors','door',a,b,.037,.107,1.85,2.112)
        add('charcoal_doors','door',a,vision-.043,.037,.107,.55,1.85)
        add('charcoal_doors','door',vision+.043,b,.037,.107,.55,1.85)
        add('vision_lights','vision_glass',vision-.043,vision+.043,.072,.080,.55,1.85)
        add('door_kick_plates','steel',a+.008,b-.008,.033,.038,.021,.20)
        add('door_pulls','steel',vision-.028,vision+.009,-.018,.031,.85,1.11)
    add('exit_markers','exit',(lo+hi)/2-.166,(lo+hi)/2+.166,-.064,-.021,2.263,2.40)


def glazing(g, axis, normal, spans, sill, head, near_side):
    n0,n1=sorted((normal-.055,normal+.055))
    for lo,hi in spans:
        aligned_box(g,'dark_glazing_frames','dark_metal',axis,lo,hi,n0,n1,sill,sill+.069)
        aligned_box(g,'dark_glazing_frames','dark_metal',axis,lo,hi,n0,n1,head-.069,head)
        for i in range(4):
            along=lo + i*(hi-lo)/3
            aligned_box(g,'dark_glazing_frames','dark_metal',axis,along-.031,along+.031,n0,n1,sill,head)
        for i in range(3):
            a,b=lo + i*(hi-lo)/3,lo + (i+1)*(hi-lo)/3
            aligned_box(g,'clear_lightwell_glazing','lightwell_glass',axis,a+.031,b-.031,
                        normal-.007,normal+.007,sill+.069,head-.069)
        recess=normal+near_side*.96
        aligned_box(g,'daylit_glazing_backdrop','soft_light',axis,lo,hi,
                    min(recess,recess+.035),max(recess,recess+.035),sill+.09,head-.10)


def acoustic_slats(g, axis, normal, spans):
    outward=1 if normal>0 else -1
    for start,end in spans:
        n0,n1=sorted((normal-outward*.016,normal))
        aligned_box(g,'acoustic_panel_backing','slat_bed',axis,start,end,n0,n1,4.87,6.70)
        for i in range(math.floor((end-start)/.087)):
            along=start+.030+i*.087
            n0,n1=sorted((normal-outward*.053,normal-outward*.015))
            aligned_box(g,'oak_acoustic_slats','wood_light' if i%5==0 else 'wood',axis,
                        along,along+.052,n0,n1,4.87,6.70)


def volume_and_gallery(g):
    wall(g,'y',-HALF_WIDTH,HALF_LENGTH,SOFFIT,((-13.44,-11.53),(-4.21,-2.30),(12.82,14.71)))
    wall(g,'y',HALF_WIDTH,HALF_LENGTH,BALCONY+ .01,((-12.30,-10.39),(1.18,3.09),(12.54,14.43)))
    wall(g,'x',-HALF_LENGTH,HALF_WIDTH,SOFFIT,((-7.85,-5.94),(2.96,4.87)))
    wall(g,'x',HALF_LENGTH,HALF_WIDTH,4.39,((-7.43,-5.52),(5.66,7.57)))
    fixed_ends=sorted((-HALF_WIDTH,HALF_WIDTH,*(edge for pair in END_WINDOWS for edge in pair)))
    for lo,hi in zip(fixed_ends,fixed_ends[1:]):
        box(g,'upper_end_facade','concrete',HALF_LENGTH,HALF_LENGTH+.29,lo,hi,
            6.73 if (lo,hi) in END_WINDOWS else 4.39,SOFFIT)
    glazing(g,'x',HALF_LENGTH+.075,END_WINDOWS,4.39,6.73,1)
    acoustic_slats(g,'y',-HALF_WIDTH,((-16.18,-10.22),(-9.68,-2.82),(-2.05,6.20),(6.91,16.21)))
    acoustic_slats(g,'x',-HALF_LENGTH,((-9.68,-5.32),(-4.79,1.97),(2.55,9.43)))
    box(g,'gallery_concrete_slab','concrete',-HALF_LENGTH,HALF_LENGTH,HALF_WIDTH-.045,GALLERY_EDGE,BALCONY-.27,BALCONY-.021)
    box(g,'gallery_walkway','deck',-HALF_LENGTH,HALF_LENGTH,HALF_WIDTH-.045,GALLERY_EDGE,BALCONY-.021,BALCONY)
    box(g,'gallery_guard_toprail','dark_metal',-HALF_LENGTH+.12,HALF_LENGTH-.12,HALF_WIDTH-.059,HALF_WIDTH+.025,BALCONY+1.061,BALCONY+1.136)
    box(g,'gallery_guard_base','dark_metal',-HALF_LENGTH+.12,HALF_LENGTH-.12,HALF_WIDTH-.046,HALF_WIDTH+.018,BALCONY+.03,BALCONY+.075)
    for i in range(238):
        x=-16.96+i*.143
        box(g,'gallery_guard_balusters','dark_metal',x,x+.019,HALF_WIDTH-.029,HALF_WIDTH+.015,BALCONY+.061,BALCONY+1.067)
    for x in GALLERY_COLUMNS:
        box(g,'gallery_concrete_piers','concrete_light',x-.57,x+.57,HALF_WIDTH+.10,HALF_WIDTH+1.24,BALCONY,SOFFIT)
    box(g,'gallery_rear_concrete','concrete',-HALF_LENGTH,HALF_LENGTH,GALLERY_EDGE,GALLERY_EDGE+.25,BALCONY,4.02)
    squash_surfaces=((-14.44,-9.83),(8.21,13.94))
    xends=sorted((-HALF_LENGTH,HALF_LENGTH,*(edge for pair in squash_surfaces for edge in pair)))
    for lo,hi in zip(xends,xends[1:]):
        box(g,'gallery_rear_concrete','concrete',lo,hi,GALLERY_EDGE,GALLERY_EDGE+.25,
            6.70 if (lo,hi) in squash_surfaces else 4.02,SOFFIT)
    glazing(g,'y',GALLERY_EDGE+.08,squash_surfaces,4.02,6.70,1)
    for a,b in squash_surfaces:
        box(g,'squash_court_sightline_stripe','red_line',a+.041,b-.041,GALLERY_EDGE+.991,GALLERY_EDGE+1.006,4.58,4.617)
    for x in (-12.5,-3.1,6.25,14.09):
        box(g,'gallery_floor_grilles','dark_metal',x-1.19,x+1.19,11.83,12.21,BALCONY,BALCONY+.006)
        for i in range(11):
            y=11.845+i*.0315
            box(g,'gallery_grille_bars','steel',x-1.16,x+1.16,y,y+.009,BALCONY+.006,BALCONY+.012)
    for side in (-1,1):
        x0,x1=sorted((side*HALF_LENGTH,side*(HALF_LENGTH+.26)))
        box(g,'gallery_end_walls','concrete',x0,x1,HALF_WIDTH,GALLERY_EDGE+.25,BALCONY,SOFFIT)


def ceiling_and_services(g):
    box(g,'acoustic_ceiling','soffit',-HALF_LENGTH-.19,HALF_LENGTH+.19,-HALF_WIDTH-.23,GALLERY_EDGE+.25,SOFFIT,SOFFIT+.25)
    for x in (-12.83,-6.43,.02,6.43,12.83):
        box(g,'exposed_concrete_bands','concrete',x-.29,x+.29,-HALF_WIDTH-.01,HALF_WIDTH+.06,SOFFIT-.045,SOFFIT)
        for y in (-8.32,-5.10,-1.92,1.30,4.47,7.70):
            box(g,'linear_fixture_casings','fixture',x-.077,x+.077,y-1.13,y+1.13,7.23,7.29)
            box(g,'ceiling_light_diffusers','lamp',x-.064,x+.064,y-1.10,y+1.10,7.215,7.232)
            for end in (-.95,.95):
                g.tube('lighting_suspension','steel',(x,y+end,7.27),(x,y+end,7.49),.012)
    for i in range(28):
        x=-16.61+i*1.215
        box(g,'ceiling_panel_joints','tile_seam',x-.006,x+.006,-9.99,9.98,7.495,7.5)
    for i in range(32):
        y=-9.77+i*.613
        box(g,'ceiling_panel_joints','tile_seam',-17.23,17.22,y-.005,y+.005,7.494,7.499)
    for y in (-9.15,-3.65,3.66,8.94):
        g.tube('white_main_air_ducts','duct',(-16.62,y,7.02),(16.64,y,7.02),.214)
        for x in (-14.37,-8.34,-2.22,3.87,9.99,15.55):
            g.tube('duct_hanger_plates','steel',(x-.024,y,7.023),(x+.024,y,7.023),.224)
    for x in (-14.6,-8.2,-1.75,4.66,11.08,16.41):
        for a,b in ((-8.95,-3.67),(3.66,8.75)):
            g.tube('transverse_round_ducts','duct',(x,a,7.05),(x,b,7.05),.118)
            g.tube('round_air_outlets','duct',(x,b,7.04),(x,b,6.88),.128)
    for y in (-6.84,0,6.57):
        box(g,'retractable_net_rails','steel',-17.10,17.12,y-.021,y+.021,7.33,7.385)
    box(g,'gallery_metal_canopy','dark_metal',-17.22,17.22,10.08,GALLERY_EDGE,7.33,7.49)
    for x in range(-15,17,3):
        box(g,'gallery_recessed_lights','lamp',x-.81,x+.81,12.32,12.40,7.308,7.338)


def basketball_hoop(g, axis, normal, along, projection, reinforced):
    inward=-1 if normal>0 else 1
    face=normal+inward*projection

    def point(u,n,z):
        return (n,u,z) if axis=='x' else (u,n,z)

    def face_box(family,material,u0,u1,n0,n1,z0,z1):
        aligned_box(g,family,material,axis,u0,u1,*sorted((n0,n1)),z0,z1)

    width=.91 if reinforced else .70
    face_box('clear_basketball_backboards','board_glass',along-width,along+width,face-.009,face+.009,3.06,4.08)
    for u in (along-width,along+width):
        face_box('white_backboard_frames','fixture',u-.022,u+.022,face-.025,face+.025,3.046,4.095)
    for z in (3.062,4.077):
        face_box('white_backboard_frames','fixture',along-width,along+width,face-.025,face+.025,z-.024,z+.024)
    for u in (along-.296,along+.296):
        face_box('basketball_target_rectangles','white_line',u-.014,u+.014,face+inward*.012,face+inward*.020,3.21,3.673)
    for z in (3.221,3.664):
        face_box('basketball_target_rectangles','white_line',along-.302,along+.302,face+inward*.012,face+inward*.020,z-.013,z+.013)
    face_box('orange_lower_rail','rim',along-width+.031,along+width-.031,face-.037,face+.037,3.041,3.087)
    centre=face+inward*.276
    circle=[point(along+.226*math.cos(i*math.tau/20),centre+.226*math.sin(i*math.tau/20),3.05) for i in range(21)]
    for a,b in zip(circle,circle[1:]):
        g.tube('orange_basket_rims','rim',a,b,.014)
    for i in range(10):
        angle=i*math.tau/10
        a=point(along+.218*math.cos(angle),centre+.218*math.sin(angle),3.04)
        b=point(along+.122*math.cos(angle+.31),centre+.122*math.sin(angle+.31),2.74)
        g.tube('basket_net_loops','net_white',a,b,.006)
    for side in (-1,1):
        u=along+side*.465
        g.tube('hoop_support_members','fixture',point(u,normal+inward*.025,3.12),point(u,face,3.20),.037)
        g.tube('hoop_support_members','fixture',point(u,normal+inward*.025,3.88),point(u,face,3.20),.030)
    if reinforced:
        for step in range(4):
            a=along-2.34+step*.58
            b=a+.58
            for z in (3.12,3.86):
                g.tube('folded_typical_goal_trusses','fixture',point(a,normal+inward*.235,z),point(b,normal+inward*.235,z),.025)
            g.tube('folded_typical_goal_trusses','fixture',point(a,normal+inward*.235,3.13),point(b,normal+inward*.235,3.86),.025)


def drape(g, family, material, axis, normal, lo, hi, sag, runs=26):
    vertices=[]
    for index in range(runs+1):
        u=index/runs
        along=lo+(hi-lo)*u
        centre=normal+.047*math.sin(u*math.tau*6)
        high=6.63-sag*math.sin(u*math.pi)**.85
        low=high-(.19+.23*math.sin(u*math.pi))
        for n,z in ((centre-.026,low),(centre+.026,low),(centre+.026,high),(centre-.026,high)):
            vertices.append((n,along,z) if axis=='x' else (along,n,z))
    faces=[(0,1,2,3)]
    for row in range(runs):
        for j in range(4):
            a=row*4+j
            b=row*4+(j+1)%4
            faces.append((b,a,a+4,b+4))
    faces.append(tuple(reversed(range(runs*4,(runs+1)*4))))
    if axis=='y':
        faces=[tuple(reversed(face)) for face in faces]
    g.add(family,material,vertices,faces)


def gathered_net(g, family, material, x, y, base):
    vertices=[]
    profile=((base,.15,.11),(base+.53,.20,.13),(3.75,.31,.13),(5.59,.36,.17),(6.79,.43,.18))
    segments=12
    for z,wide,deep in profile:
        for i in range(segments):
            angle=i*math.tau/segments
            fold=1.18 if i%2==0 else .78
            vertices.append((x+wide*fold*math.cos(angle),y+deep*fold*math.sin(angle),z))
    faces=[tuple(reversed(range(segments)))]
    for row in range(len(profile)-1):
        for i in range(segments):
            a=row*segments+i
            b=row*segments+(i+1)%segments
            faces.append((a,b,b+segments,a+segments))
    faces.append(tuple(range((len(profile)-1)*segments,len(profile)*segments)))
    g.add(family,material,vertices,faces)


def fittings(g):
    for x in (-HALF_LENGTH,HALF_LENGTH):
        basketball_hoop(g,'x',x,0,1.18,True)
    for side in (-1,1):
        for x in (-8.62,8.57):
            basketball_hoop(g,'y',side*HALF_WIDTH,x,.47,False)
    drape(g,'gathered_white_end_nets','net_white','x',-16.91,-9.3,-3.48,1.88)
    drape(g,'gathered_white_end_nets','net_white','x',-16.89,4.28,9.27,1.87)
    gathered_net(g,'tied_white_curtains','net_white',-16.61,-9.17,.51)
    gathered_net(g,'tied_white_curtains','net_white',-16.61,9.20,.51)
    gathered_net(g,'tied_green_divider','net_green',-10.25,9.44,1.10)
    gathered_net(g,'tied_green_divider','net_green',9.82,-9.51,1.12)
    box(g,'scoreboard_housing','dark_metal',-.78,.78,-10.005,-9.91,4.42,5.13)
    box(g,'scoreboard_display','scoreboard',-.72,.72,-9.913,-9.894,4.47,5.078)
    for side in (-1,1):
        for x in (-14.44,14.20):
            y=side*9.38
            box(g,'low_timber_benches','bench',x-.98,x+.98,y-.20,y+.20,.34,.405)
            for dx in (-.68,.68):
                box(g,'bench_end_frames','wood',x+dx-.062,x+dx+.062,y-.176,y+.176,.01,.34)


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

    def hit(point,direction,max_distance):
        found,p,_,_,obj,_=scene.ray_cast(graph,Vector(point),Vector(direction),distance=max_distance)
        return (obj.name.removeprefix(PREFIX),p) if found else (None,p)

    floor=collection.objects[PREFIX+'court_and_inlaid_markings']
    assert sorted({m.name.removeprefix(PREFIX) for m in floor.data.materials})==sorted(k for k in FINISHES if k=='court' or k.endswith('_line'))
    assert all(face.normal.z>.999999 for face in floor.data.polygons)
    assert abs(sum(face.area for face in floor.data.polygons)-34.5*20.0)<.005
    floor_points=0
    for i in range(23):
        x=-17.07+i*34.14/22
        for y in (-9,-7.1,-5.2,-3.2,-1.30,.4,2.47,4.58,6.4,8.61,9.73):
            name,p=hit((x,y,.20),(0,0,-1),.3)
            assert name=='court_and_inlaid_markings' and abs(p.z)<1e-5,(x,y,name,p)
            floor_points+=1
            if abs(x)<13.01 and abs(y)<8.57:
                name,_=hit((x,y,.10),(0,0,1),5.72)
                assert name is None,(x,y,name)
    for x in (-15.9,-10.4,-5.6,-.1,5.6,10.4,15.9):
        for y in (11.44,11.72,12.46,12.78):
            name,p=hit((x,y,BALCONY+.19),(0,0,-1),.28)
            assert name=='gallery_walkway' and abs(p.z-BALCONY)<1e-5,(x,y,name,p)
            assert hit((x,y,BALCONY+.08),(0,0,1),2.30)[0] is None
    glazing_probes=0
    for a,b in END_WINDOWS:
        for f in (.17,.48,.79):
            y=a+(b-a)*f
            name,p=hit((16.8,y,5.51),(1,0,0),2)
            assert name=='clear_lightwell_glazing',(y,name)
            back,q=hit((p.x+.030,y,5.51),(1,0,0),2)
            assert back=='daylit_glazing_backdrop' and .8<q.x-p.x<1.1,(y,back,q)
            glazing_probes+=1
    for x,y in ((-16.82,0),(16.82,0),(0,-8.0),(0,8.0)):
        direction=(1,0,0) if x>0 else (-1,0,0) if x else (0,1 if y>0 else -1,0)
        _,p=hit((x,y,2.85),direction,2.5)
        # Door leaves and reveals are intentionally outside these control spans.
        assert abs(abs(p.x if x else p.y)-(HALF_LENGTH if x else HALF_WIDTH))<.014
    name,p=hit((2.3,1.9,6.01),(0,0,1),2)
    assert name=='acoustic_ceiling' and abs(p.z-SOFFIT)<.006,(name,p)
    for _,_,eye,target,_ in VIEWS:
        assert hit(eye,(Vector(target)-Vector(eye)).normalized(),.18)[0] is None
    triangles=0
    for obj in collection.objects:
        assert obj.type=='MESH' and obj.name.startswith(PREFIX)
        obj.data.calc_loop_triangles()
        triangles+=len(obj.data.loop_triangles)
    assert triangles<37500,triangles
    materials = {material for obj in collection.objects for material in obj.data.materials}
    image_textures = {node.image for material in materials if material and material.use_nodes
                      for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image}
    assert not image_textures, image_textures
    shader=bpy.data.materials[PREFIX+'lightwell_glass'].node_tree.nodes['Principled BSDF']
    assert shader.inputs['Transmission Weight'].default_value>.90
    return {'sizeMetres':[34.5,20.0,7.5],'courtAreaSquareMetres':690,'paintedCourtBays':4,
            'floorProbes':floor_points,'balconyFloorAndHeadroomProbes':28,'glazingDepthProbes':glazing_probes,
            'objects':len(collection.objects),'triangles':triangles,'newImageTextures':0}


def gallery_views():
    def web(point):
        x,y,z=point
        return [x,z,-y]
    return [{'code':'MAR','spaceId':SPACE_ID,'name':name,'label':label,
             'view':{'position':web(eye),'target':web(target),'fov':fov}}
            for name,label,eye,target,fov in VIEWS]


def build():
    assert sha(BASE)==BASE_SHA and all(sha(ROOT/p)==digest for p,digest,_,_ in SOURCES)
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name=SCENE
    collection=bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'],collection['roomCode']=True,ROOM
    g=RoomGeometry(collection,PREFIX)
    configure_materials(g)
    court_surface(g)
    volume_and_gallery(g)
    ceiling_and_services(g)
    fittings(g)
    g.finish()
    objects=list(collection.objects)
    fit,views=verify_fit(),gallery_views()
    space={'code':'MAR','id':SPACE_ID,'label':LABEL,'collection':COLLECTION,'scope':SCOPE,
           'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
           'interiorView':views[0]['view'],'gallery':views[0]['name']}
    collection['authoringRecord']=json.dumps(space,ensure_ascii=False)
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    write(OUT/'audit.json',{
        'version':325,'building':'MAR','roomCode':ROOM,'level':'B2','scope':SCOPE,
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
        'additionalSources':[{'url':SU,'role':'Published 34.5 × 20 × 7.5 m hall dimensions with four courts and balcony.'},
                             {'url':FACILITIES,'role':'2026/27 LSE confirms B1/B2 sports facilities are operating.'},
                             {'url':ACOUSTICS,'role':'Supplier case study verifies impact-resistant wood-wool acoustic ceiling.'}],
        'registration':{'datum':'B2 hall finished floor; +X toward the upper lightwell','scale':'LSESU documented clear volume',
                        'balcony':'B1 plan with photographs of built open guard and piers','floor':'one planar mesh with assigned line regions'},
        'limitations':[
            'The 2017 plans verify the room topology; doors, gallery level, ducts and exact coloured marking offsets are estimates from the built photographs.',
            'The September 2026 picture shows an event arrangement; the room shows a sports configuration without temporary exhibition furniture.',
            'The B1 sightline behind the glazing is shallow context. Squash courts, circulation beyond the doors and building registration are outside this room sample.',
        ],
        'fit':fit,'space':space,'gallerySuggestions':views,
    })
    print('MAR_SPORTS_325_BUILT',fit,flush=True)


def render_views(scene):
    scene.world=bpy.data.worlds.new(PREFIX+'review_world')
    scene.world.use_nodes=True
    background=scene.world.node_tree.nodes['Background']
    background.inputs[0].default_value=(.37,.40,.44,1)
    background.inputs['Strength'].default_value=.13
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.view_settings.exposure=-1.1
    for i,x in enumerate((-13,-6.5,0,6.5,13)):
        for j,y in enumerate((-5.0,4.7)):
            name=PREFIX+f'review_light_{i}_{j}'
            light=bpy.data.lights.new(name,'AREA')
            light.energy,light.size,light.color=740,4.2,(.95,.972,1)
            obj=bpy.data.objects.new(name,light)
            scene.collection.objects.link(obj)
            obj.location=(x,y,7.16)
    camera=bpy.data.objects.new(PREFIX+'review_camera',bpy.data.cameras.new(PREFIX+'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit=camera,'VERTICAL'
    scene.render.engine,scene.cycles.device='CYCLES','CPU'
    scene.cycles.samples,scene.cycles.use_denoising=14,True
    scene.render.threads_mode,scene.render.threads='FIXED',4
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=1080,756,100
    scene.render.image_settings.file_format='PNG'
    rendered={}
    for name,_,eye,target,fov in VIEWS:
        camera.location,camera.data.angle_y=eye,math.radians(fov)
        camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        render=OUT/(name+'.png')
        scene.render.filepath=str(render)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        rendered[str(render.relative_to(ROOT))]=sha(render)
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
    print('MAR_SPORTS_325_REOPENED',fit,flush=True)


if __name__ == '__main__':
    review() if '--review' in sys.argv else build()

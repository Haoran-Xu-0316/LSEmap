"""Model the photographed Desert Room as a detached Saw Swee Hock room."""

import math
from pathlib import Path
from random import Random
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
BASE = ROOT / 'result/blender/v320-verified/LSE_campus_detailed_v320.blend'
BASE_SHA = 'bdd18da035854fd630aff0f08b1e963f93b2bf86fa3163ebc1223f6eb425c824'
OUT = ROOT / 'result/blender/saw-desert-room321'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'SAW_DESERT_ROOM321_study'
SCENE = 'ROOM321_SAW_DESERT'
PREFIX = 'SAW_DESERT321_'
ROOM = 'SAW.2.02'
SPACE_ID = 'saw-desert-room'
LABEL = 'SAW.2.02 Desert Room'
SCOPE = '依据校方同址照片复原Faith Centre二层Desert Room的三联彩玻、木地板、暗红圆柱、侧窗和活动座席，局部尺寸及家具布置依图估算。'

REFERENCE = 'data/collections/saw-desert-room321'
FAITH_SITE = 'https://info.lse.ac.uk/current-students/Faith-Centre/'
SOURCES = (
    (REFERENCE + '/desert-room-full.jpg', 'd80f86e6cb4fbb06e517f5cac7b519c3cb85a2591a61aa7f24cabf4254869ba7',
     FAITH_SITE + 'Assets/Images/Desert-Room-interior-with-table.JPG',
     'Official wide view showing the bay sequence, columns, sideboard and movable furniture'),
    (REFERENCE + '/stained-glass-room.jpg', 'd6925b2197582ed3a3da0b514ad476794136c34f13376e5f2ec3822e50fba220',
     FAITH_SITE + 'Assets/Images/Stained-Glass-Window-Header.JPG',
     'Official close view of the three lit glass sheets and the table'),
    (REFERENCE + '/faith-guide-page-12.png', '504c8a23e417fde0a212f11fdf893b72cac0a4b43055a1fd36c8343271d6178d',
     FAITH_SITE + 'Assets/Documents/LSE-Faith-Centre-Religion-and-Belief-Guide-20253.pdf#page=12',
     'Published in 2025 with the public room identity SAW.2.02 and two matching images'),
    ('data/collections/exteriors/images/saw_archdaily_030.jpg', '3adca2710afdf17448e9ab2621f1c96f57be7fc88e4e06ec99d0d020585f1301',
     'https://images.adsttc.com/media/images/5437/26d5/c07a/80a7/4a00/0060/large_jpg/floor_(4).jpg?1412900554',
     'Architect second-floor design, the multi-faith room was labelled 2.01D on this drawing'),
)
ADDITIONAL_SOURCES = (
    FAITH_SITE + 'Faith-Centre-Spaces/Desert-Room',
    FAITH_SITE + 'Faith-Centre-Spaces/Stained-Glass-WIndow',
    'https://www.accessable.co.uk/london-school-of-economics/access-guides/saw-swee-hock-student-centre',
    'https://www.lsesu.com/welcomeback-2026/venues/',
    'https://www.findtheneedle.co.uk/companies/andrew-moor-associates/news/lse-interfaith-chapel',
)
# The external drawing has a 11.535 m dimension over approximately 363px.
# The displayed room follows the photographed near-rectangular interior.
METRES_PER_PIXEL = 11.535 / 363
PLAN_CORNERS = ((173, 1377), (353, 1425), (433, 1125), (252, 1077))
HALF_WIDTH, HALF_LENGTH, CEILING = 2.94, 4.93, 2.76
DOOR = (-4.42, -3.40, 2.16)
SIDE_WINDOWS = ((-1.84, -.56), (.28, 1.56), (2.49, 3.77))
POSTS = ((-1.69, -1.96), (-1.69, 1.01))
PANE_LIMITS = (-2.85, -.99, .99, 2.85)
GLASS_Y, GLASS_BOTTOM, GLASS_TOP = 4.80, .14, 2.68
VIEWS = (
    ('saw-desert-room-interior', 'Desert Room彩玻、圆柱与座席',
     (-.90, -4.43, 1.53), (.13, 3.47, 1.42), 50),
    ('saw-desert-glass-interior', 'Desert Room三联彩色玻璃',
     (1.58, -.60, 1.58), (.03, 4.77, 1.42), 49),
)

FINISHES = {
    'wall': ('bdb7a9', .76), 'ceiling': ('a8a496', .81), 'trim': ('d6d1c2', .61),
    'floor_bed': ('6f5b47', .84), 'joinery': ('bcb7a7', .67), 'recess': ('514a41', .70),
    'column': ('5b2928', .39), 'frame': ('342d26', .37), 'metal': ('63605a', .38),
    'clear': ('8ea5b3', .23), 'brick': ('7b5750', .87), 'light': ('ffedcd', .35),
    'oak_dark': ('94724f', .67), 'oak_base': ('a4835c', .67), 'oak_warm': ('b49167', .63),
    'oak_pale': ('b29878', .66), 'oak_neutral': ('a58c70', .66), 'chair_wood': ('b48d61', .49),
    'table_top': ('333532', .48), 'altar': ('634535', .54), 'candle': ('ead7a7', .67),
}
GLASS_TONES = ('d61219', 'ef2918', 'ff551b', 'fc7a23', 'ffb239', 'ffcf69',
               'ffe28c', 'fff1b0', 'fff5d1', 'fffae7', 'd9f6ff', 'aee9ff',
               '80d3f9', '5bb8f4', '349aec', '2974d9', '2856c3', '2144a8')


def linear_rgb(hex_color):
    srgb = [int(hex_color[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return tuple(value / 12.92 if value < .04045 else ((value + .055) / 1.055) ** 2.4 for value in srgb)


def configure_materials(geometry):
    for key, (hex_color, roughness) in FINISHES.items():
        material = geometry.materials.get(key)
        if material is None:
            material = bpy.data.materials.new(PREFIX + key)
            geometry.materials[key] = material
        material.use_nodes = True
        material.diffuse_color = (*linear_rgb(hex_color), 1)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key == 'clear':
            shader.inputs['Transmission Weight'].default_value = .55
            shader.inputs['Alpha'].default_value = .32
            material.surface_render_method = 'DITHERED'
            material['webOpacity'], material['webClosedGlazing'] = .32, True
        if key == 'light':
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = .5


def surface(name, collection, vertices, faces, materials, assignments):
    mesh = bpy.data.meshes.new(PREFIX + name)
    mesh.from_pydata(vertices, [], faces)
    for material in materials:
        mesh.materials.append(material)
    for face, slot in zip(mesh.polygons, assignments, strict=True):
        face.material_index = slot
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    collection.objects.link(obj)
    return obj


def floor_surface(geometry):
    random = Random(2025)
    vertices, faces, assignments = [], [], []
    oak = [geometry.materials[key] for key in ('oak_dark', 'oak_base', 'oak_warm', 'oak_pale', 'oak_neutral')]
    boards = 48
    width = 2 * HALF_WIDTH / boards
    for row in range(boards):
        x0 = -HALF_WIDTH + row * width
        y0 = -HALF_LENGTH
        joints = [-HALF_LENGTH, -HALF_LENGTH + 1.03 + (row % 4) * .43]
        while joints[-1] < HALF_LENGTH - 1.15:
            joints.append(min(HALF_LENGTH, joints[-1] + random.uniform(1.3, 2.95)))
        joints[-1] = HALF_LENGTH
        for y1 in joints[1:]:
            start = len(vertices)
            vertices.extend(((x0+.001, y0+.001, 0), (x0+width-.001, y0+.001, 0),
                             (x0+width-.001, y1-.001, 0), (x0+.001, y1-.001, 0)))
            faces.append(tuple(range(start, start+4)))
            assignments.append(random.choices(range(len(oak)), weights=(2, 7, 5, 2, 4))[0])
            y0 = y1
    return surface('oak_strip_floor', geometry.collection, vertices, faces, oak, assignments)


def shell(geometry):
    box = geometry.box
    w, length, h = HALF_WIDTH, HALF_LENGTH, CEILING
    box('floor_substrate', 'floor_bed', (0, 0, -.054), (2*w, 2*length, .103))
    box('low_plaster_ceiling', 'ceiling', (0, 0, h+.069), (2*w+.24, 2*length+.24, .138))
    box('entrance_return', 'wall', (0, -length-.065, h/2), (2*w+.25, .13, h))
    box('window_end_return', 'recess', (0, length-.01, h/2), (2*w+.25, .13, h))

    def side(family, material, x, a, b, low, top, thickness):
        if a < b and low < top:
            box(family, material, (x, (a+b)/2, (low+top)/2), (thickness, b-a, top-low))

    a,b,head = DOOR
    side('plaster_side_walls', 'wall', -w-.065, -length, a, 0, h, .13)
    side('plaster_side_walls', 'wall', -w-.065, a, b, head, h, .13)
    side('plaster_side_walls', 'wall', -w-.065, b, length, 0, h, .13)
    for y in (a, b):
        side('entrance_jambs', 'frame', -w-.02, y-.022, y+.022, 0, head, .11)
    side('entrance_head', 'trim', -w-.02, a-.025, b+.025, head-.041, head, .11)
    side('flush_threshold', 'metal', -w+.017, a+.024, b-.024, -.014, 0, .22)
    box('door_held_open', 'joinery', (-w-.502, a+.007, 1.055), (1.01, .048, 2.105))
    box('door_hardware', 'metal', (-w-.93, a+.045, .99), (.13, .049, .027))
    # Small filmed threshold return. No connecting rooms beyond this landing.
    box('threshold_landing', 'floor_bed', (-w-.33, (a+b)/2, -.061), (.66, b-a+.13, .122))

    # Continuous fitted pale storage and the recessed ceiling wash on the photograph's left.
    start, end = -3.32, 4.61
    n = 11
    for i in range(n):
        a, b = (start+(end-start)*k/n for k in (i, i+1))
        side('flush_storage_doors', 'joinery', -w+.117, a+.006, b-.006, .043, 2.47, .205)
        side('storage_pulls', 'metal', -w+.225, b-.089, b-.067, .90, 1.035, .027)
    side('storage_plinth', 'recess', -w+.110, start, end, .005, .047, .175)
    side('ceiling_wash_reveal', 'trim', -w+.139, start-.02, end+.026, 2.465, 2.55, .26)
    side('left_linear_light', 'light', -w+.21, start-.02, end+.026, 2.553, 2.573, .091)
    box('transverse_soffit', 'trim', (0, -2.04, h-.05), (2*w, .186, .103))
    for y in (-3.90, -1.45, .87, 3.19):
        geometry.tube('circular_ceiling_lamps', 'light', (.04,y,h-.029), (.04,y,h-.012), .061)

    cursor = -length
    sill, head = .64, 2.52
    for a,b in SIDE_WINDOWS:
        side('plaster_window_piers', 'wall', w+.065, cursor, a, 0, h, .13)
        side('plaster_window_piers', 'wall', w+.065, a, b, 0, sill, .13)
        side('plaster_window_piers', 'wall', w+.065, a, b, head, h, .13)
        side('window_under_sills', 'trim', w-.020, a-.035, b+.035, sill-.02, sill+.035, .165)
        side('window_top_frame', 'frame', w+.047, a, b, head-.048, head, .08)
        side('window_lower_frame', 'frame', w+.047, a, b, sill, sill+.047, .08)
        for y in (a, (a+b)/2, b):
            side('window_mullions', 'frame', w+.043, y-.026, y+.026, sill, head, .087)
        side('side_facade_glass', 'clear', w+.079, a+.025, b-.025, sill+.06, head-.06, .011)
        # A modest brick-screen recess preserves actual optical depth behind the dark glass.
        side('side_window_brick_shadow', 'recess', w+.244, a, b, sill, head, .057)
        for row in range(13):
            for col in range(4):
                ya = a + .025 + (col+.50*(row%2))*.31
                yb = min(ya+.237, b-.015)
                side('side_window_brick_returns', 'brick', w+.191, ya, yb,
                     sill+.051+row*.132, sill+.124+row*.132, .028)
        for i in range(round((b-a)/.05)):
            y = a + .024 + i*.05
            side('slatted_low_heater_covers', 'trim', w-.023, y-.012, y+.012, .076, sill-.03, .055)
        side('side_wall_uplights', 'column', w-.09, a+.064, a+.33, 1.81, 1.863, .148)
        cursor = b
    side('plaster_window_piers', 'wall', w+.065, cursor, length, 0, h, .13)
    for i in range(22):
        y = -4.48 + i*.102
        side('folding_screen_stack', 'trim', w-.156+.019*(i%2), y-.020, y+.020, 0, h-.16, .071)
    side('folding_screen_track', 'metal', w-.143, -4.55, -2.25, h-.16, h-.039, .10)
    for x,y in POSTS:
        ring = [(x+.147*math.cos(i*math.tau/24),y+.147*math.sin(i*math.tau/24)) for i in range(24)]
        geometry.prism('red_round_columns', 'column', ring, 0, h)
        geometry.tube('column_light_brackets', 'metal', (x+.108,y,2.37), (x+.235,y-.043,2.435), .023)
        box('column_mounted_lights', 'trim', (x+.28,y-.061,2.443), (.199,.199,.161), .37)
        box('column_mounted_diffusers', 'light', (x+.356,y-.099,2.47), (.042,.162,.123), .37)
    return floor_surface(geometry)


def stained_glass(geometry):
    # Three whole panes. The broad colour gradient and enamel-like strokes are
    # generated on the mesh using a small palette and no photographic texture.
    palette = []
    for index, color in enumerate(GLASS_TONES):
        rgb = linear_rgb(color)
        for tone, factor in enumerate((.92, 1.)):
            material = bpy.data.materials.new(PREFIX + f'SacredDesert_{index:02d}_{tone}')
            material.use_nodes = True
            material.diffuse_color = (*[v*factor for v in rgb], 1)
            bsdf = material.node_tree.nodes['Principled BSDF']
            bsdf.inputs['Base Color'].default_value = material.diffuse_color
            bsdf.inputs['Roughness'].default_value = .34
            bsdf.inputs['Emission Color'].default_value = material.diffuse_color
            bsdf.inputs['Emission Strength'].default_value = 1.58 if tone else 1.34
            material['webEmission'] = True
            palette.append(material)
    random = Random(2026)
    result = []
    for pane, (a,b) in enumerate(zip(PANE_LIMITS, PANE_LIMITS[1:])):
        a, b = a+.035, b-.035
        rows, columns = 43, 11
        vertices, faces, slots = [], [], []
        for i in range(rows+1):
            for j in range(columns+1):
                x = a + (b-a) * (j+random.uniform(-.37,.37)*(0<j<columns)) / columns
                z = GLASS_BOTTOM + (GLASS_TOP-GLASS_BOTTOM) * (i+random.uniform(-.06,.06)*(0<i<rows)) / rows
                vertices.append((x, GLASS_Y, z))
        band = [random.uniform(-.65,.65) for _ in range(rows)]
        for i in range(rows):
            for j in range(columns):
                start = i*(columns+1)+j
                faces.append((start, start+1, start+columns+2, start+columns+1))
                x = sum(vertices[k][0] for k in faces[-1])/4
                ramp = (x-PANE_LIMITS[0])/(PANE_LIMITS[-1]-PANE_LIMITS[0])
                tone_offset = band[i] + .45*math.sin(i*.91+j*.59) + .24*math.sin(j*1.53-pane)
                t = min(len(GLASS_TONES)-1, max(0, round(ramp*(len(GLASS_TONES)-1)+tone_offset)))
                slots.append(t*2 + int(math.sin(i*.87+j*.46+pane) > -.47))
        # Each pane only owns the colours that appear on its faces.
        used = sorted(set(slots))
        slots_by_material = {slot:i for i,slot in enumerate(used)}
        result.append(surface(f'stained_pane_{pane+1}', geometry.collection, vertices, faces,
                              [palette[slot] for slot in used], [slots_by_material[slot] for slot in slots]))
    for material in palette:
        if not material.users:
            bpy.data.materials.remove(material)
    for x in PANE_LIMITS:
        geometry.box('dark_glass_frame', 'frame', (x,GLASS_Y-.025,1.423), (.072,.113,2.592))
    for z in (GLASS_BOTTOM-.03,GLASS_TOP+.027):
        geometry.box('dark_glass_frame','frame',(0,GLASS_Y-.026,z),(5.77,.116,.063))
    return result


def furnishings(geometry):
    box, tube = geometry.box, geometry.tube
    # Movable furniture follows one photographed event setup.
    for side in (-1,1):
        for y in (2.10,2.84):
            for distance in (.80,1.42,2.04):
                x = side*distance
                box('plywood_chair_seats','chair_wood',(x,y,.45),(.438,.410,.037))
                back = y-.213
                box('plywood_chair_backs','chair_wood',(x,back,.737),(.437,.035,.326))
                for dx in (-.182,.182):
                    tube('chair_timber_legs','chair_wood',(x+dx,y+.197,.024),(x+dx,y+.166,.445),.0165)
                    tube('chair_timber_legs','chair_wood',(x+dx,y-.233,.026),(x+dx,y-.200,.726),.0165)
    for y in (-.50,.16,.82):
        # A pair of nested bentwood chairs in each storage stack.
        for offset in (0,.065):
            x = 2.58-offset
            box('nested_side_chairs','chair_wood',(x,y,.45+offset),(.409,.432,.030))
            box('nested_side_chairs','chair_wood',(x+.20,y,.71+offset),(.033,.436,.357))
            for dy in (-.181,.181):
                tube('nested_side_chair_legs','chair_wood',(x-.18,y+dy,.028+offset),(x-.165,y+dy,.455+offset),.016)
                tube('nested_side_chair_legs','chair_wood',(x+.197,y+dy,.024+offset),(x+.185,y+dy,.748+offset),.016)
    table_x,table_y = 1.53,-2.73
    ring = [(table_x+.656*math.cos(i*math.tau/40),table_y+.656*math.sin(i*math.tau/40)) for i in range(40)]
    geometry.prism('round_table_rim','chair_wood',ring,.713,.052)
    geometry.prism('dark_laminate_top','table_top',ring,.766,.011)
    for dx,dy in ((-.37,-.39),(.37,-.39),(-.37,.39),(.37,.39)):
        box('round_table_legs','chair_wood',(table_x+dx,table_y+dy,.366),(.065,.064,.731))
    for x,y in ((1.54,-3.82),(2.54,-2.98),(2.18,-1.78),(.84,-2.02)):
        circle = [(x+.17*math.cos(i*math.tau/18),y+.17*math.sin(i*math.tau/18)) for i in range(18)]
        geometry.prism('black_round_stool_seats','table_top',circle,.423,.039)
        for i in range(3):
            angle = math.tau*i/3
            offset = Vector((math.cos(angle),math.sin(angle)))
            tube('bentwood_stool_legs','chair_wood',(x+.156*offset.x,y+.156*offset.y,.017),
                 (x+.120*offset.x,y+.120*offset.y,.429),.019)
    box('open_timber_altar_top','altar',(0,3.99,.91),(1.50,.506,.068))
    for x in (-.68,.68):
        for y in (3.80,4.18):
            box('open_timber_altar_legs','altar',(x,y,.448),(.055,.054,.887))
        box('open_timber_altar_base','altar',(x,3.99,.112),(.050,.44,.048))
    for y in (3.80,4.18):
        box('open_timber_altar_base','altar',(0,y,.112),(1.36,.050,.047))
    for x,y,h in ((-.41,4.06,.208),(-.31,4.065,.253),(-.23,4.08,.126)):
        tube('unlit_candles','candle',(x,y,.945),(x,y,.945+h),.031)
    # A simplified natural fork is visible inside the open table frame.
    for a,b,r in (
        ((-.57,4.05,.16),(-.47,4.02,.36),.070),
        ((-.47,4.02,.36),(-.19,4.01,.47),.053),
        ((-.19,4.01,.47),(.17,3.99,.57),.038),
        ((.17,3.99,.57),(.56,3.96,.61),.021),
        ((-.29,4.01,.438),(-.11,4.01,.67),.024),
        ((-.11,4.01,.67),(.04,4.01,.75),.012),
        ((.12,3.99,.56),(.23,3.99,.81),.015),
        ((-.52,4.05,.22),(-.38,4.11,.123),.032),
    ):
        tube('driftwood_under_table','altar',a,b,r)
    # A small lectern stands near the blue pane in the reference.
    box('lectern_top','altar',(1.89,4.33,1.126),(.43,.291,.062))
    for x in (1.73,2.05):
        box('lectern_frames','altar',(x,4.34,.572),(.041,.044,1.085))
    box('lectern_feet','altar',(1.89,4.34,.052),(.41,.31,.087))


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
        return obj.name.removeprefix(PREFIX) if hit else None, position

    a,b,head = DOOR
    count = 0
    for y in (a+.08,(a+b)/2,b-.08):
        for z in (.14,1.04,head-.095):
            owner,_ = cast((-HALF_WIDTH-.28,y,z),(1,0,0),1.60)
            assert owner is None, (y,z,owner)
            count += 1
    pane_checks = 0
    for i,(a,b) in enumerate(zip(PANE_LIMITS,PANE_LIMITS[1:])):
        for x in (a+.25,(a+b)/2,b-.25):
            for z in (1.29,2.01,2.51):
                owner,p = cast((x,4.64,z),(0,1,0),.32)
                assert owner == f'stained_pane_{i+1}' and abs(p.y-GLASS_Y)<.001
                pane_checks += 1
    for a,b in SIDE_WINDOWS:
        for y in (a+.29,b-.24):
            assert cast((HALF_WIDTH-.20,y,1.34),(1,0,0),.59)[0] == 'side_facade_glass'
    aisle_checks = 0
    for y in (-3.92,-3.20,-2.41,-1.59,-.77,.05,.87,1.69,2.36,3.09,3.56):
        for x in (-.49, .07, .48):
            owner,p = cast((x,y,.05),(0,0,-1),.09)
            assert owner in ('oak_strip_floor','floor_substrate') and abs(p.z)<.003
            for z in (.15,.67,1.52):
                owner,_ = cast((x,y,z),(0,1,0),.075)
                assert owner is None, (x,y,z,owner)
                aisle_checks += 1
    for _,_,eye,target,_ in VIEWS:
        assert cast(eye,(Vector(target)-Vector(eye)).normalized(),.27)[0] is None
    triangles = 0
    for obj in collection.objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert triangles < 14500
    assert not any(image.packed_file for image in bpy.data.images if image.name.startswith(PREFIX))
    return {'triangles':triangles,'objects':len(collection.objects),'stainedPanes':3,'stainedPaneProbes':pane_checks,
            'sideWindowProbes':2*len(SIDE_WINDOWS),'redColumnCount':len(POSTS),'clearDoorProbes':count,
            'clearDoorWidthMetres':round(DOOR[1]-DOOR[0]-.044,3),
            'aisleWidthMetres':.97,'aisleProbes':aisle_checks,'addedImages':0}


def gallery_views():
    def gltf(point):
        x,y,z = point
        return [x,z,-y]
    return [{'code':'SAW','spaceId':SPACE_ID,'name':name,'label':label,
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
    collection['roomSample'], collection['roomCode'] = True, ROOM
    geometry = RoomGeometry(collection,PREFIX)
    configure_materials(geometry)
    floor = shell(geometry)
    panes = stained_glass(geometry)
    furnishings(geometry)
    objects = [floor,*panes,*geometry.finish()]
    for obj in objects:
        if 'round_columns' in obj.name:
            for face in obj.data.polygons:
                if abs(face.normal.z)<.15:
                    face.use_smooth = True
    fit = verify_fit()
    views = gallery_views()
    space = {'code':'SAW','id':SPACE_ID,'label':LABEL,'collection':COLLECTION,'scope':SCOPE,
             'interiorStudy':{'kind':'room-sample','label':LABEL,'scope':SCOPE},
             'interiorView':views[0]['view'],'gallery':views[0]['name']}
    bpy.data.libraries.write(str(COMPONENT),{scene,collection},fake_user=True,compress=True)
    write(OUT/'audit.json',{'version':321,'building':'SAW','roomCode':ROOM,'level':'2','scope':SCOPE,
          'baselinePath':str(BASE.relative_to(ROOT)),'baselineSha256':BASE_SHA,
          'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
          'destinationCollection':COLLECTION,'collectionSpec':{'kind':'independent-room','name':COLLECTION,'scene':SCENE},
          'addedObjects':[obj.name for obj in objects],'changedObjects':[],'archivedObjects':[],
          'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
          'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
          'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
          'sourceHashes':{path:digest for path,digest,_,_ in SOURCES},
          'sources':[{'path':path,'sha256':digest,'url':url,'role':role} for path,digest,url,role in SOURCES],
          'additionalSources':list(ADDITIONAL_SOURCES),
          'planRegistration':{'metresPerDrawingPixel':METRES_PER_PIXEL,'approximateRoomCorners':PLAN_CORNERS,
                              'estimatedModelDimensionsMetres':[2*HALF_WIDTH,2*HALF_LENGTH,CEILING]},
          'limitations':['The 2025 guide identifies current room SAW.2.02. The historic architectural drawing uses 2.01D.',
                         'The 2026 union venues page confirms the centre remains active. Individual photo capture dates are unstated.',
                         'Furniture follows a photographed arrangement. It is movable and conveys no stated capacity.',
                         'Colours and strokes approximate the installed three-piece artwork with authored materials. Room dimensions, door swing and hidden services are estimates.'],
          'fit':fit,'space':space,'gallerySuggestions':views})
    print('SAW_DESERT321_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX+'review_world')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .22
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = .12
    for i,(x,y,power) in enumerate(((-1.76,-3.32,74),(.79,-2.74,81),(-1.81,-.54,60),(.95,1.22,75),(1.65,3.47,47))):
        light = bpy.data.lights.new(PREFIX+f'review_light_{i}','AREA')
        light.energy, light.size, light.color = power, .92, (1.,.91,.77)
        obj = bpy.data.objects.new(light.name,light)
        scene.collection.objects.link(obj)
        obj.location = (x,y,CEILING-.051)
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
        camera.location,camera.data.angle_y = eye,math.radians(fov)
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
    print('SAW_DESERT321_REOPENED',fit,flush=True)


if __name__ == '__main__':
    review() if '--review' in sys.argv else build()

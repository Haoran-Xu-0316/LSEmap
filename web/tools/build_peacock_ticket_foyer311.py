"""Model the published Peacock Theatre ticket foyer as a detached room."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v310-verified/LSE_campus_detailed_v310.blend"
BASE_SHA = "0c8ee35da6c9ff6aee4d159d235cd97c6f2680f7dfb09e90f04ce7c182f2a7a6"
OUT = ROOT / "result/blender/peacock-interior311"
COMPONENT = OUT / "component.blend"
SOURCE = ROOT / "data/collections/peacock-interior311/sources.json"
COLLECTION, SCENE, PREFIX = "PEA_TICKET_FOYER311_study", "ROOM311_PEA_TICKET_FOYER", "PEA311_"
ROOM_CODE, SPACE_ID = "PEA.TICKET-FOYER", "pea-ticket-foyer"
LABEL = "Peacock Theatre售票门厅"
SCOPE = ("按场馆2026年导览的实拍重建Portugal Street售票门厅、红地毯座椅和通往楼座的首段楼梯。"
         "导览复用旧照片，采光及多数尺寸为估算。")

HALF_WIDTH, REAR, HIGH_CEILING = 4.45, 11.60, 4.82
ENTRY_START, ENTRY_TREAD, ENTRY_RISE, ENTRY_STEPS = .94, .305, .182, 4
ENTRY_END = ENTRY_START + ENTRY_TREAD * ENTRY_STEPS
DOWN_LEFT, DOWN_START, DOWN_TREAD, DOWN_RISE, DOWN_STEPS = 2.36, 3.30, .286, .165, 11
DOWN_END = DOWN_START + DOWN_TREAD * DOWN_STEPS
LANDING_END = 7.77
COUNTER_FRONT, COUNTER_TOP, CUSTOMER_LEDGE = 10.00, 1.045, .747
WALL_LIFT_OPENING = (8.78, 9.88)
VIEWS = (
    ("pea-ticket-foyer-interior", "Peacock Theatre弧形吊顶与售票门厅",
     (.66, .60, 1.05), (-1.66, 9.23, 1.65), 57),
    ("pea-ticket-stair-interior", "Peacock Theatre红地毯楼梯与过渡平台",
     (2.73, 2.44, 1.55), (2.72, 6.70, -.48), 60),
)
FINISHES = {
    "red_carpet": ((.176, .005, .014), .94),
    "runner": ((.210, .009, .018), .94),
    "damask_dark": ((.152, .004, .009), .92),
    "damask_warm": ((.289, .023, .025), .92),
    "wine": ((.099, .039, .044), .87),
    "plaster": ((.174, .171, .159), .80),
    "stone_grey": ((.246, .239, .219), .67),
    "deep_grey": ((.124, .119, .112), .77),
    "charcoal": ((.059, .062, .058), .76),
    "counter": ((.031, .029, .025), .57),
    "black": ((.024, .023, .021), .54),
    "brass": ((.547, .333, .113), .32),
    "cream": ((.615, .544, .369), .70),
    "chair": ((.35, .327, .285), .87),
    "chair_light": ((.405, .385, .342), .89),
    "walnut": ((.090, .039, .021), .42),
    "glass": ((.344, .435, .445), .22),
    "opal": ((.915, .769, .506), .36),
    "cabin": ((.65, .641, .578), .71),
    "display": ((.023, .045, .074), .32),
    "matte_poster": ((.300, .284, .252), .78),
}


def box(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2), (x1-x0, y1-y0, z1-z0))


def finishes(g):
    for material in list(g.materials.values()):
        bpy.data.materials.remove(material)
    g.materials.clear()
    for name, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if name == "brass":
            shader.inputs["Metallic"].default_value = .68
        if name == "opal":
            shader.inputs["Emission Color"].default_value = material.diffuse_color
            shader.inputs["Emission Strength"].default_value = 1.50
        if name == "glass":
            shader.inputs["Transmission Weight"].default_value = .56
            material["webOpacity"] = .29
        if name in ("red_carpet", "runner", "damask_dark", "damask_warm"):
            nodes, links = material.node_tree.nodes, material.node_tree.links
            noise = nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = 52
            noise.inputs["Detail"].default_value = 2
            coordinates = nodes.new("ShaderNodeTexCoord")
            shades = nodes.new("ShaderNodeValToRGB")
            for i, shade in enumerate((.84, 1.12)):
                shades.color_ramp.elements[i].color = (*[c * shade for c in color], 1)
            bump = nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = .19
            bump.inputs["Distance"].default_value = .005
            links.new(coordinates.outputs["Object"], noise.inputs["Vector"])
            links.new(noise.outputs["Fac"], shades.inputs["Fac"])
            links.new(noise.outputs["Fac"], bump.inputs["Height"])
            links.new(shades.outputs["Color"], shader.inputs["Base Color"])
            links.new(bump.outputs["Normal"], shader.inputs["Normal"])
        g.materials[name] = material


def treads(g, entry):
    steps = ENTRY_STEPS if entry else DOWN_STEPS
    start, tread, rise = (ENTRY_START, ENTRY_TREAD, ENTRY_RISE) if entry else (DOWN_START, DOWN_TREAD, DOWN_RISE)
    left, right = (-3.08, 2.29) if entry else (DOWN_LEFT, HALF_WIDTH)
    family = "entrance_steps" if entry else "descending_steps"
    for index in range(steps):
        z = (index + 1 - steps if entry else -(index + 1)) * rise
        y = start + index * tread
        box(g, family, "red_carpet", left, right, y, y+tread, z-.23, z)
        edge_y = y if entry else y+tread-.051
        box(g, "stair_nosings", "cream", left+.024, right-.033, edge_y+.002, edge_y+.049, z-.009, z+.003)


def floors(g):
    box(g, "arrival_floor", "charcoal", -HALF_WIDTH, HALF_WIDTH, 0, ENTRY_START, -.88, -ENTRY_STEPS*ENTRY_RISE)
    for x0, x1, y0, y1 in (
        (-HALF_WIDTH, HALF_WIDTH, ENTRY_END, DOWN_START),
        (-HALF_WIDTH, DOWN_LEFT, DOWN_START, LANDING_END),
        (-HALF_WIDTH, HALF_WIDTH, LANDING_END, REAR),
    ):
        box(g, "foyer_floor", "red_carpet", x0, x1, y0, y1, -.17, 0)
    box(g, "stair_landing", "red_carpet", DOWN_LEFT, HALF_WIDTH,
        DOWN_END, LANDING_END, -DOWN_STEPS*DOWN_RISE-.17, -DOWN_STEPS*DOWN_RISE)
    treads(g, True)
    treads(g, False)


def carpet_ornament(g):
    # Integral tonal thread design suggested by the photographed damask runner.
    box(g, "runner_weave", "runner", -1.32, 1.32, ENTRY_END+.035, 9.91, .001, .003)
    for x in (-1.28, 1.28):
        box(g, "runner_selvedge", "damask_dark", x-.013, x+.013, ENTRY_END+.046, 9.89, .0031, .0041)
    for row in range(7):
        y = 2.74 + row * 1.06
        for x in (-.56, .56):
            petals = []
            for i in range(36):
                angle = i * math.tau / 36
                radius = .219 + .061 * math.cos(6 * angle) + .012 * math.cos(12 * angle)
                petals.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
            g.prism("woven_roses", "damask_dark", petals, .0031, .0010)
            points = [(x+.132*math.cos(i*math.tau/20), y+.132*math.sin(i*math.tau/20)) for i in range(20)]
            g.prism("woven_rose_centres", "damask_warm", points, .0042, .0008)
        for side in (-1, 1):
            leaf = [(0, -.44), (.13, -.21), (.21, -.02), (.11, .15), (0, .34),
                    (-.116, .16), (-.19, -.03), (-.091, -.23)]
            g.prism("woven_leaves", "damask_dark", [(a, y + side*(.22+b*.43)) for a,b in leaf], .0031, .0010)
            g.prism("woven_border_leaves", "damask_warm",
                    [(side*(1.04+a*.55), y+b*.61) for a,b in leaf], .0031, .0010)
            curled = [(side*(.87+.105*math.sin(i*math.tau/12)),
                       y+.30+.169*math.cos(i*math.tau/12)) for i in range(12)]
            g.prism("woven_border_leaves", "damask_dark", curled, .0031, .0012)


def soffit_ring(g, family, material, bottom, top, rx, ry, radius_gap=None):
    center_y = 5.62
    half_depth = 5.67
    half_width = HALF_WIDTH
    corners = [math.atan2(y,x)%math.tau for x in (-half_width, half_width) for y in (-half_depth, half_depth)]
    angles = sorted(set(round(a,10) for a in corners + [math.tau*i/64 for i in range(64)]))
    outer, inner = [], []
    for angle in angles:
        x, y = math.cos(angle), math.sin(angle)
        if radius_gap is None:
            length = min(half_width/max(abs(x), 1e-8), half_depth/max(abs(y), 1e-8))
            outer.append((x*length, center_y+y*length))
        else:
            outer.append(((rx+radius_gap)*x, center_y+(ry+radius_gap)*y))
        inner.append((rx*x, center_y+ry*y))
    n = len(angles)
    vertices = [(x,y,z) for z in (bottom,top) for x,y in outer+inner]
    faces = []
    for i in range(n):
        j = (i+1)%n
        faces.extend(((i,i+n,j+n,j), (i+2*n,j+2*n,j+3*n,i+3*n),
                      (i,j,j+2*n,i+2*n), (i+n,i+3*n,j+3*n,j+n)))
    g.add(family, material, vertices, faces)


def bulb(g, family, material, x, y, z, radii, samples=12):
    width, depth, height = radii
    profile = ((-.83,.45),(-.59,.78),(0,1),(.59,.78),(.83,.45))
    vertices = [(x+width*r*math.cos(i*math.tau/samples),
                 y+depth*r*math.sin(i*math.tau/samples),z+height*h)
                for h,r in profile for i in range(samples)]
    top = (len(profile)-1)*samples
    faces = [tuple(reversed(range(samples))), tuple(range(top,top+samples))]
    for row in range(len(profile)-1):
        for i in range(samples):
            a,b = row*samples+i,row*samples+(i+1)%samples
            faces.append((a,b,b+samples,a+samples))
    g.add(family, material, vertices, faces)


def ceiling(g):
    box(g, "upper_ceiling", "deep_grey", -HALF_WIDTH, HALF_WIDTH, 0, REAR, HIGH_CEILING, HIGH_CEILING+.13)
    soffit_ring(g, "wine_soffit", "wine", 2.66, 2.815, 3.29, 3.32)
    soffit_ring(g, "elliptical_fascia", "stone_grey", 2.80, 3.36, 3.26, 3.29, .045)
    soffit_ring(g, "fascia_shadow_joint", "charcoal", 2.956, 2.974, 3.253, 3.283, .009)
    for x in (-.75,.75):
        for rank in range(6):
            y = 3.05 + .94*rank
            z = 3.38 + .10*math.cos(rank*.87)
            g.tube("pendant_cords", "brass", (x,y,z+.10), (x,y,HIGH_CEILING), .006)
            bulb(g, "opal_pendants", "opal", x,y,z,(.145,.145,.14))
            g.tube("pendant_mounts", "brass", (x,y,z+.098), (x,y,z+.143), .031)
    for x in (-3.69,3.68):
        for y in (1.24,3.38,5.74,8.04,9.63):
            g.tube("recessed_downlights", "opal", (x,y,2.635), (x,y,2.661), .079)


def walls_and_doors(g):
    box(g, "foyer_walls", "plaster", -4.63,-4.45,0,REAR,-.21,HIGH_CEILING)
    for y0,y1 in ((0,WALL_LIFT_OPENING[0]), (WALL_LIFT_OPENING[1],REAR)):
        box(g, "foyer_walls", "plaster", 4.45,4.62,y0,y1,-1.99,HIGH_CEILING)
    box(g, "foyer_walls", "plaster", 4.45,4.62,*WALL_LIFT_OPENING,2.27,HIGH_CEILING)
    box(g, "ticket_back_wall", "deep_grey", -4.46,4.46,REAR,REAR+.12,-.11,HIGH_CEILING)
    box(g, "landing_back_wall", "plaster", DOWN_LEFT,HALF_WIDTH,LANDING_END-.012,LANDING_END+.10,
        -DOWN_STEPS*DOWN_RISE,1.02)
    box(g, "stairwell_side_fascia", "charcoal", DOWN_LEFT-.075,DOWN_LEFT-.003,DOWN_START,LANDING_END,
        -DOWN_STEPS*DOWN_RISE-.06,-.006)
    for y0,y1 in ((2.21,9.79),(10.46,REAR)):
        box(g, "charcoal_wall_dado", "deep_grey", -4.449,-4.412,y0,y1,.056,.932)
        box(g, "brass_wall_beads", "brass", -4.448,-4.396,y0,y1,.930,.947)
    for a,b in ((0,3.26),(LANDING_END,8.76),(9.90,REAR)):
        box(g, "charcoal_wall_dado", "deep_grey", 4.415,4.448,a,b,.057,.933)
        box(g, "brass_wall_beads", "brass", 4.401,4.448,a,b,.929,.945)
    for a,b in ((-HALF_WIDTH,-3.07),(3.07,HALF_WIDTH)):
        box(g, "entrance_walls", "plaster", a,b,-.16,0,-.74,HIGH_CEILING)
    ground = -ENTRY_RISE*ENTRY_STEPS
    box(g, "entrance_walls", "plaster", -3.07,3.07,-.16,0,ground+2.44,HIGH_CEILING)
    for center in (-2.0,0,2.0):
        for direction in (-1,1):
            x = center+direction*.47
            for edge in (-.429,.429):
                box(g, "black_entrance_joinery", "black", x+edge-.045,x+edge+.045,-.038,.048,ground,ground+2.45)
            for z in (ground+.095,ground+.774,ground+1.255,ground+2.355):
                box(g, "black_entrance_joinery", "black", x-.44,x+.44,-.037,.049,z-.048,z+.048)
            for low, high in ((.153,.721),(.824,1.201),(1.308,2.303)):
                box(g, "entrance_glazing", "glass", x-.385,x+.385,.012,.030,ground+low,ground+high)
            hx = x-direction*.32
            g.tube("entrance_bronze_pulls", "brass", (hx,.096,ground+.94), (hx,.096,ground+1.24), .022)
    y0,y1 = WALL_LIFT_OPENING
    for y in (y0+.055,y1-.055):
        box(g, "foyer_lift_frame", "black", 4.409,4.518,y-.059,y+.059,.03,2.27)
    for z in (.12,1.07,2.14):
        box(g, "foyer_lift_frame", "black", 4.405,4.516,y0,y1,z-.071,z+.071)
    for low,high in ((.19,1.00),(1.14,2.069)):
        box(g, "foyer_lift_glazing", "glass", 4.476,4.494,y0+.105,y1-.10,low,high)
    box(g, "pale_lift_lining", "cabin", 5.18,5.25,y0,y1,0,2.27)
    for edge in (y0-.018,y1):
        box(g, "pale_lift_lining", "cabin", 4.49,5.25,edge,edge+.023,0,2.27)
    box(g, "pale_lift_lining", "cabin", 4.49,5.25,y0,y1,-.042,.003)
    box(g, "pale_lift_lining", "cabin", 4.49,5.25,y0,y1,2.25,2.29)
    box(g, "lift_light_strip", "opal", 4.86,5.10,y0+.21,y1-.21,2.218,2.244)
    x0,x1 = 2.71,3.50
    box(g, "entrance_lift_platform", "black", x0,x1,1.145,2.145,-.674,-.622)
    box(g, "entrance_lift_side", "black", x1-.037,x1+.018,1.145,2.145,-.622,.29)
    g.tube("entrance_lift_top_rail", "black", (x1,1.155,.302), (x1,2.134,.302), .024)


def rail(g, family, a, b, tube_radius=.039):
    g.tube(family, "walnut", a,b,tube_radius)
    g.tube("rail_bronze_beads", "brass", (a[0]-.015,a[1],a[2]-.026),
           (b[0]-.015,b[1],b[2]-.026), .009)


def rails_and_landing(g):
    rail(g, "entrance_oak_handrail", (-.56,.78,-ENTRY_RISE*ENTRY_STEPS+.86),
         (-.56,ENTRY_END+.09,.899))
    for i in range(4):
        y = ENTRY_START + ENTRY_TREAD*(i+.50)
        top = (i+1-ENTRY_STEPS)*ENTRY_RISE + .79
        g.tube("entrance_rail_posts", "black", (-.56,y,top-.79), (-.56,y,top), .024)
    rail(g, "foyer_stair_guard", (DOWN_LEFT-.03,DOWN_START,.94), (DOWN_LEFT-.03,LANDING_END,.94))
    for i in range(11):
        y = DOWN_START+i*(LANDING_END-DOWN_START)/10
        g.tube("stair_guard_pickets", "black", (DOWN_LEFT-.03,y,.02), (DOWN_LEFT-.03,y,.93), .019)
    rail(g, "descending_wall_handrail", (4.29,DOWN_START,.82),
         (4.29,DOWN_END,-DOWN_RISE*DOWN_STEPS+.86))
    for i in (0,3,6,9,10):
        y = DOWN_START+DOWN_TREAD*(i+.52)
        z = -(i+1)*DOWN_RISE+.87
        g.tube("descending_wall_rail_brackets", "black", (4.442,y,z-.06), (4.289,y,z), .017)
    landing_z = -DOWN_STEPS*DOWN_RISE
    for x in (2.72,3.40,4.09):
        box(g, "landing_artwork_frames", "charcoal", x-.27,x+.27,LANDING_END-.049,LANDING_END-.012,
            landing_z+1.15,landing_z+2.03)
        box(g, "landing_artwork_insets", "matte_poster", x-.248,x+.248,LANDING_END-.056,LANDING_END-.051,
            landing_z+1.173,landing_z+2.009)
    box(g, "landing_dado", "deep_grey", DOWN_LEFT,HALF_WIDTH,LANDING_END-.051,LANDING_END-.006,
        landing_z+.05,landing_z+.898)
    box(g, "landing_light_strip", "opal", 2.60,4.21,LANDING_END-.118,LANDING_END-.06,
        landing_z+2.14,landing_z+2.17)


def ticket_office(g):
    x0,x1 = -2.92,2.47
    box(g, "recessed_ticket_counter", "counter", x0,x1,COUNTER_FRONT,10.65,.066,COUNTER_TOP-.029)
    box(g, "counter_skirting", "charcoal", x0,x1,COUNTER_FRONT+.002,10.64,.019,.117)
    box(g, "counter_top", "deep_grey", x0-.054,x1+.058,9.97,10.72,COUNTER_TOP-.031,COUNTER_TOP)
    for z,width in ((.108,.024),(CUSTOMER_LEDGE,.028),(COUNTER_TOP-.018,.020)):
        box(g, "counter_brass_lines", "brass", x0-.027,x1+.026,COUNTER_FRONT-.018,COUNTER_FRONT+.003,z-width,z)
    box(g, "customer_ledge", "charcoal", x0,x1,COUNTER_FRONT-.137,COUNTER_FRONT+.019,
        CUSTOMER_LEDGE-.031,CUSTOMER_LEDGE)
    box(g, "counter_brass_lines", "brass", x0,x1,COUNTER_FRONT-.147,COUNTER_FRONT-.129,
        CUSTOMER_LEDGE-.017,CUSTOMER_LEDGE+.001)
    for x in (x0-.04,x1+.05):
        box(g, "ticket_alcove_posts", "deep_grey", x-.075,x+.075,10.08,REAR,.00,2.675)
    box(g, "ticket_alcove_header", "charcoal", x0-.125,x1+.13,10.035,10.18,2.513,2.671)
    for x in (-1.89,-.59,.68,1.92):
        box(g, "counter_terminal_backs", "black", x-.23,x+.23,10.57,10.646,1.145,1.464)
        box(g, "counter_terminal_stands", "black", x-.049,x+.049,10.605,10.67,1.048,1.182)
        box(g, "counter_terminal_feet", "black", x-.15,x+.15,10.53,10.701,1.048,1.068)
    for x in (-1.42,.53,3.40):
        box(g, "wall_display_frames", "black", x-.62,x+.62,REAR-.085,REAR-.014,1.452,2.154)
        box(g, "wall_display_surfaces", "display", x-.586,x+.586,REAR-.094,REAR-.084,1.481,2.123)
    for x in (-1.98,-.16,1.43):
        box(g, "desk_strip_lights", "opal", x-.538,x+.538,10.47,10.55,2.445,2.47)
    box(g, "foyer_window_inset", "black", -4.11,-3.34,REAR-.15,REAR-.016,.019,2.081)
    box(g, "foyer_window_glazing", "cabin", -3.94,-3.80,REAR-.169,REAR-.146,.42,1.97)
    box(g, "foyer_artwork_frame", "black", -4.428,-4.399,8.87,9.53,1.07,2.11)
    box(g, "foyer_artwork_inset", "matte_poster", -4.401,-4.390,8.9,9.5,1.10,2.08)
    box(g, "ancillary_cabinet", "deep_grey", 2.51,3.81,10.16,10.78,.003,1.008)
    box(g, "counter_brass_lines", "brass", 2.51,3.81,10.14,10.19,.713,.740)


def seats(g):
    for index in range(6):
        x,y = -3.90,3.78+index*.69
        material = "chair" if index%2 else "chair_light"
        bulb(g,"foyer_seat_cushions",material,x+.035,y,.465,(.265,.273,.080))
        bulb(g,"foyer_seat_backs",material,x-.211,y,.668,(.080,.279,.260))
        for side in (-1,1):
            bulb(g,"foyer_seat_arms",material,x+.011,y+side*.274,.607,(.241,.059,.076))
            for front in (-1,1):
                g.tube("chair_walnut_legs","walnut",(x+front*.234,y+side*.208,.011),
                       (x+front*.172,y+side*.185,.415),.022)


def activate():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def fit():
    scene = activate()
    objects = set(bpy.data.collections[COLLECTION].objects)
    assert objects == set(scene.objects) and all(obj.type == "MESH" for obj in objects)
    campus = bpy.data.scenes.get("00_CAMPUS_COMPLETE")
    assert campus is None or all(obj.name not in campus.objects for obj in objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def cast(a,b, family=None):
        start,end = Vector(a),Vector(b)
        delta = end-start
        result = scene.ray_cast(graph,start,delta.normalized(),distance=delta.length)
        if family is None:
            assert not result[0], (a,b,result[4])
            return
        assert result[0] and result[4].name.startswith(PREFIX+family), (a,b,family,result[4])
        return result[1]

    def floor_hit(x,y,z, family, tolerance=.003):
        location = cast((x,y,z+.14),(x,y,z-.049),family)
        assert abs(location.z-z) < tolerance, (x,y,z,location)

    for index in range(ENTRY_STEPS):
        for x in (-2.13, -.13, 1.43):
            floor_hit(x, ENTRY_START+(index+.50)*ENTRY_TREAD, (index+1-ENTRY_STEPS)*ENTRY_RISE, "entrance_steps")
    for index in range(DOWN_STEPS):
        for x in (2.69,3.32,4.13):
            floor_hit(x, DOWN_START+(index+.52)*DOWN_TREAD, -(index+1)*DOWN_RISE, "descending_steps")
    for x in (2.69,3.28,4.14):
        floor_hit(x,DOWN_END+.75,-DOWN_STEPS*DOWN_RISE,"stair_landing")
    for x in (-2.08,-.77,.62,1.73):
        cast((x,2.36,.64),(x,9.79,.64))
        for y in (2.61,4.96,7.46,9.61):
            result = scene.ray_cast(graph, Vector((x,y,.19)), Vector((0,0,-1)), distance=.25)
            assert result[0] and -.002 < result[1].z < .010
    for x in (-2.68,-1.76,-.61,.52,1.77,2.22):
        floor_hit(x,10.26,COUNTER_TOP,"counter_top")
        floor_hit(x,COUNTER_FRONT-.074,CUSTOMER_LEDGE,"customer_ledge")
    for x in (-.75,.75):
        for rank in range(6):
            y = 3.05+.94*rank
            cast((x,y,2.36),(x,y,3.65),"opal_pendants")
    for y in (9.06,9.59):
        cast((3.72,y,1.56),(4.68,y,1.56),"foyer_lift_glazing")
    triangles = sum(len(polygon.vertices)-2 for obj in objects for polygon in obj.data.polygons)
    assert triangles < 15000
    return {"entranceSteps": ENTRY_STEPS, "stairTreadProbes": 45, "stairLandingProbes": 3,
            "foyerClearApproaches": 4, "foyerFloorProbes": 16, "counterLevelProbes": 12,
            "pendantProbes": 12, "liftGlassProbes": 2, "ticketCounterDistanceM": COUNTER_FRONT,
            "foyerChairs": 6, "objects": len(objects), "triangles": triangles, "addedImages": 0}


def gallery():
    def web(p):
        return [p[0],p[2],-p[1]]
    return [{"code":"PEA", "spaceId":SPACE_ID, "name":name, "label":label,
             "view":{"position":web(eye),"target":web(target),"fov":fov}}
            for name,label,eye,target,fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    OUT.mkdir(parents=True, exist_ok=True)
    sources = read(SOURCE)
    assert sources["roomCode"] == ROOM_CODE and sources["spaceId"] == SPACE_ID
    for item in sources["evidence"]:
        assert sha(ROOT/item["path"]) == item["sha256"], item["path"]
    scene, collection = bpy.data.scenes.new(SCENE), bpy.data.collections.new(COLLECTION)
    collection["roomSample"], collection["roomCode"] = True, ROOM_CODE
    scene.collection.children.link(collection)
    geometry = RoomGeometry(collection, PREFIX)
    for part in (finishes,floors,carpet_ornament,walls_and_doors,ceiling,rails_and_landing,ticket_office,seats):
        part(geometry)
    objects = geometry.finish()
    for obj in objects:
        if obj.name.startswith(tuple(PREFIX+name for name in
                                    ("opal_pendants","foyer_seat_cushions","foyer_seat_backs","foyer_seat_arms"))):
            for polygon in obj.data.polygons:
                polygon.use_smooth = len(polygon.vertices) == 4
    cameras = gallery()
    space = {"code":"PEA", "id":SPACE_ID, "label":LABEL, "collection":COLLECTION, "scope":SCOPE,
             "interiorStudy":{"kind":"room-sample","label":LABEL,"scope":SCOPE},
             "interiorView":cameras[0]["view"], "gallery":cameras[0]["name"]}
    proof = fit()
    bpy.data.libraries.write(str(COMPONENT), {scene,collection}, fake_user=True, compress=True)
    write(OUT/"audit.json", {
        "version":311, "building":"PEA", "roomCode":ROOM_CODE, "level":"G",
        "baselinePath":str(BASE.relative_to(ROOT)), "baselineSha256":BASE_SHA,
        "componentPath":str(COMPONENT.relative_to(ROOT)), "componentSha256":sha(COMPONENT),
        "destinationCollection":COLLECTION,
        "collectionSpec":{"name":COLLECTION,"scene":SCENE,"kind":"independent-room"},
        "addedObjects":[obj.name for obj in objects], "archivedObjects":[], "changedObjects":[],
        "addedFingerprints":{obj.name:object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings":{obj.name:list(obj.data.materials.keys()) for obj in objects},
        "newMaterialGraphs":{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes":{str(SOURCE.relative_to(ROOT)):sha(SOURCE),
                        **{item["path"]:item["sha256"] for item in sources["evidence"]}},
        "sources":sources["evidence"], "additionalSources":sources["additionalSources"],
        "limitations":sources["limitations"], "space":space, "gallerySuggestions":cameras, "fit":proof,
    })
    print("PEA311_FOYER_BUILT", proof, flush=True)


def render_review(scene):
    for name,location,target,power,width,color in (
        ("ceiling_bounce",(0.,4.35,3.18),(-.20,6.65,.15),530,3.0,(1,.89,.75)),
        ("counter_wash",(-.2,9.55,2.56),(-.20,10.91,.97),230,2.9,(1,.95,.78)),
        ("chairs",(-3.49,5.66,2.49),(-3.73,6.39,.63),113,1.0,(1,.95,.87)),
        ("right_fill",(3.15,8.68,2.49),(3.62,7.65,.82),168,1.5,(1,.95,.84)),
        ("stair_landing",(3.56,6.81,1.20),(3.54,6.77,-1.67),110,1.10,(1,.89,.72)),
        ("entrance",(-.61,1.26,2.4),(.17,3.58,.43),126,1.9,(.88,.93,1)),
    ):
        light = bpy.data.lights.new(PREFIX+name, "AREA")
        light.energy,light.size,light.color = power,width,color
        obj = bpy.data.objects.new(light.name,light)
        scene.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
    camera = bpy.data.objects.new(PREFIX+"review",bpy.data.cameras.new(PREFIX+"review"))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit = camera,"VERTICAL"
    scene.render.engine,scene.cycles.device = "CYCLES","CPU"
    scene.cycles.samples,scene.cycles.use_denoising = 12,True
    scene.render.threads_mode,scene.render.threads = "FIXED",4
    scene.render.resolution_x,scene.render.resolution_y = 1120,840
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -.42
    views = {}
    for name,_,eye,target,fov in VIEWS:
        camera.location,camera.data.angle_y = eye,math.radians(fov)
        camera.rotation_euler = (Vector(target)-camera.location).to_track_quat("-Z","Y").to_euler()
        path = OUT/(name+".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT/"audit.json")
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"]
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT/path) == value for path,value in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(scene.objects) == set(bpy.data.objects)
    assert not any(image.source == "FILE" for image in bpy.data.images)
    assert {obj.name:object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name:material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit["newMaterialGraphs"]
    proof = fit()
    assert proof == audit["fit"]
    views = render_review(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT/"fresh-process-verification.json", {
        "status":"passed-independent-native-room", "freshBlenderProcess":True,
        "baselineSha256":BASE_SHA, "componentSha256":audit["componentSha256"], "fit":proof, "views":views,
    })
    print("PEA311_FOYER_REOPENED", proof, flush=True)


if __name__ == "__main__":
    build()

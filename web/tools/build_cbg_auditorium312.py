"""Reconstruct the photographed CBG.B1.02 as a detached Blender room."""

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

BASE = ROOT / "result/blender/v311-verified/LSE_campus_detailed_v311.blend"
BASE_SHA = "7c6717da016bb066d6a29e4ccd380424951c0a71a8af5e9ac4c59db28084e090"
OUT = ROOT / "result/blender/cbg-auditorium312"
COMPONENT = OUT / "component.blend"
SOURCE = ROOT / "data/collections/cbg-auditorium312/sources.json"
COLLECTION = "CBG_B102_AUDITORIUM312_study"
SCENE = "ROOM312_CBG_B102_AUDITORIUM"
PREFIX = "CBG312_"
ROOM_CODE = "CBG.B1.02"
SPACE_ID = "cbg-b102-auditorium"
LABEL = "CBG.B1.02 Malaysia Auditorium"
SCOPE = ("参照LSE及建筑摄影实拍重建平层礼堂、舞台、穿孔木墙、裸露风管与可移动课桌椅。"
         "校方公布容量为200人，图中展示一种教学布置。尺寸与门外过渡区为估算。")

HALF = 6.62
REAR = 15.32
CEILING = 4.35
STAGE_REAR, STAGE_FRONT, STAGE_TOP = .30, 2.86, .31
ENTRANCE_START, ENTRANCE_END, ENTRANCE_TOP = 13.08, 14.67, 2.23
SEAT_X = (-5.12, -4.46, -3.80, -3.14, -1.65, -.99, -.33, .33,
          .99, 1.65, 3.14, 3.80, 4.46, 5.12)
ROW_Y = tuple(4.08 + .99 * row for row in range(10))
AISLE_X = (-5.90, -2.40, 2.40, 5.90)
VIEWS = (
    ("cbg-b102-auditorium-arrival-interior", "入口与舞台",
     (-5.94, 13.95, 1.60), (-.22, 2.09, 2.11), 49),
    ("cbg-b102-auditorium-stage-interior", "从舞台看向座席",
     (3.73, 1.49, 1.86), (-1.65, 12.18, 1.85), 51),
)

PALETTE = {
    "wood": ((.478, .320, .181), .68),
    "wood_light": ((.532, .372, .224), .67),
    "wood_shade": ((.445, .295, .171), .72),
    "curve_edge": ((.358, .233, .124), .59),
    "panel_joint": ((.269, .211, .161), .79),
    "acoustic_hole": ((.025, .028, .031), .93),
    "navy": ((.026, .064, .104), .87),
    "concrete": ((.292, .282, .267), .87),
    "carpet_a": ((.138, .163, .178), .96),
    "carpet_b": ((.116, .138, .153), .96),
    "carpet_c": ((.129, .151, .164), .96),
    "carpet_d": ((.152, .174, .184), .96),
    "stage": ((.111, .129, .134), .94),
    "skirt": ((.024, .029, .035), .93),
    "chair": ((.027, .035, .042), .64),
    "frame": ((.051, .061, .066), .34),
    "chrome": ((.493, .535, .544), .29),
    "metal": ((.498, .547, .565), .38),
    "diffuser": ((.439, .473, .486), .48),
    "opal": ((.90, .93, .99), .34),
    "white": ((.72, .71, .67), .56),
    "display": ((.027, .057, .079), .32),
    "projection": ((.649, .679, .674), .81),
    "vent": ((.288, .308, .316), .62),
    "exit": ((.057, .338, .162), .63),
}


def box(g, family, material, x0, x1, y0, y1, z0, z1):
    center = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    g.box(family, material, center, (x1 - x0, y1 - y0, z1 - z0))


def round_profile(g, family, material, a, b, radii, sides):
    start, end = Vector(a), Vector(b)
    direction = (end - start).normalized()
    across = direction.cross(Vector((0, 0, 1)))
    if across.length < .01:
        across = direction.cross(Vector((0, 1, 0)))
    across.normalize()
    across2 = direction.cross(across)
    vertices = [
        location + radius * (across * math.cos(math.tau * i / sides) +
                             across2 * math.sin(math.tau * i / sides))
        for location, radius in zip((start, end), radii)
        for i in range(sides)
    ]
    faces = [tuple(reversed(range(sides))), tuple(range(sides, 2 * sides))]
    faces.extend((i, (i + 1) % sides, (i + 1) % sides + sides, i + sides)
                 for i in range(sides))
    g.add(family, material, vertices, faces)


def tube(g, family, material, a, b, radius, sides=4):
    round_profile(g, family, material, a, b, (radius, radius), sides)


def surface(g, family, material, vertices):
    """Store low-relief decals as a mesh batch without an unseen back face."""
    batch_vertices, batch_faces = g.batches.setdefault((family, material), ([], []))
    first = len(batch_vertices)
    batch_vertices.extend(vertices)
    batch_faces.append(tuple(range(first, first + len(vertices))))


def finishes(g):
    for material in list(g.materials.values()):
        bpy.data.materials.remove(material)
    g.materials.clear()
    for name, (color, roughness) in PALETTE.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*color, 1)
        shader = material.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if name in ("metal", "chrome"):
            shader.inputs["Metallic"].default_value = .76 if name == "chrome" else .57
        if name in ("opal", "exit"):
            shader.inputs["Emission Color"].default_value = material.diffuse_color
            shader.inputs["Emission Strength"].default_value = 2.0 if name == "opal" else .25
        if name.startswith(("wood", "carpet")) or name in ("concrete", "stage"):
            nodes, links = material.node_tree.nodes, material.node_tree.links
            coords = nodes.new("ShaderNodeTexCoord")
            scale = nodes.new("ShaderNodeVectorMath")
            scale.operation = "MULTIPLY"
            scale.inputs[1].default_value = (10, 16, 1.4) if name.startswith("wood") else (1, 1, 1)
            noise = nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = 4.8 if name.startswith("wood") else 45
            noise.inputs["Detail"].default_value = 2
            shades = nodes.new("ShaderNodeValToRGB")
            for shade, factor in zip(shades.color_ramp.elements, (.78, 1.18)):
                shade.color = (*[channel * factor for channel in color], 1)
            bump = nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = .19
            bump.inputs["Distance"].default_value = .003 if name.startswith("wood") else .008
            links.new(coords.outputs["Object"], scale.inputs[0])
            links.new(scale.outputs["Vector"], noise.inputs["Vector"])
            links.new(noise.outputs["Fac"], shades.inputs[0])
            links.new(noise.outputs["Fac"], bump.inputs["Height"])
            links.new(shades.outputs["Color"], shader.inputs["Base Color"])
            links.new(bump.outputs["Normal"], shader.inputs["Normal"])
        g.materials[name] = material


def floor_and_stage(g):
    box(g, "subfloor", "carpet_b", -HALF, HALF, -.035, REAR, -.19, -.009)
    tile = .565
    carpet = ("carpet_a", "carpet_b", "carpet_c", "carpet_d")
    for j in range(math.ceil(REAR / tile)):
        y0, y1 = j * tile, min((j + 1) * tile, REAR)
        for i in range(math.ceil(2 * HALF / tile)):
            x0, x1 = -HALF + i * tile, min(-HALF + (i + 1) * tile, HALF)
            surface(g, "carpet_tile", carpet[(2 * i + j + i // 3 + j // 4) % 4],
                    [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)])
    box(g, "entrance_floor", "carpet_b", -HALF-1.25, -HALF, ENTRANCE_START, ENTRANCE_END, -.135, 0)
    box(g, "stage_deck", "stage", -4.39, 4.39, STAGE_REAR, STAGE_FRONT, 0, STAGE_TOP)
    for i in range(88):
        x0 = -4.39 + i * (8.78 / 88)
        x1 = -4.39 + (i + 1) * (8.78 / 88)
        near, far = STAGE_FRONT+.002, STAGE_FRONT+.031
        y0, y1 = (far, near) if i % 2 else (near, far)
        surface(g, "dark_stage_skirt", "skirt",
                [(x0, y0, .018), (x0, y0, STAGE_TOP-.026),
                 (x1, y1, STAGE_TOP-.026), (x1, y1, .018)])
    for side in (-1, 1):
        x0, x1 = sorted((side * 3.52, side * 4.36))
        box(g, "stage_access_tread", "stage", x0, x1, STAGE_FRONT, STAGE_FRONT + .34, 0, STAGE_TOP / 2)
        box(g, "tread_nosing", "metal", x0 + .012, x1 - .012, STAGE_FRONT + .302,
            STAGE_FRONT + .334, STAGE_TOP / 2, STAGE_TOP / 2 + .0035)
        for x in (x0, x1):
            g.tube("stage_rails", "frame", (x, 2.25, STAGE_TOP + .92), (x, 3.22, .93), .018)
            g.tube("stage_rails", "frame", (x, 2.26, .58), (x, 3.22, .51), .014)
            for y, floor in ((2.27, STAGE_TOP), (3.20, STAGE_TOP / 2)):
                g.tube("stage_rails", "frame", (x, y, floor), (x, y, min(.95 + floor, 1.23)), .017)
    for x in (-4.79, -2.40, 0., 2.40, 4.79):
        for y in (3.51, 5.65, 7.77, 9.89, 12.02, 14.18):
            surface(g, "floor_supply_grilles", "vent",
                    [(x+.093*math.cos(math.tau*i/12), y+.093*math.sin(math.tau*i/12), .0025)
                     for i in range(12)])
            for i in range(8):
                angle = math.tau * i / 8
                radians = (angle - .11, angle - .034, angle + .034, angle + .11)
                radii = (.030, .079, .079, .030)
                surface(g, "floor_supply_slots", "acoustic_hole",
                        [(x + r * math.cos(a), y + r * math.sin(a), .0038)
                         for a, r in zip(radians, radii)])


def wall_panels(g):
    for side in (-1, 1):
        x0, x1 = sorted((side * HALF, side * (HALF + .13)))
        lengths = ((-.08, ENTRANCE_START), (ENTRANCE_END, REAR)) if side < 0 else ((-.08, REAR),)
        for y0, y1 in lengths:
            box(g, "wall_backing", "panel_joint", x0, x1, y0, y1, 0, 3.49)
        box(g, "navy_perimeter", "navy", x0, x1, -.08, REAR + .13, 3.49, CEILING+.05)
        if side < 0:
            box(g, "entrance_header", "navy", x0, x1, ENTRANCE_START, ENTRANCE_END, ENTRANCE_TOP, 3.49)
        axes = ((.10, 12.94), (14.68, REAR-.03)) if side < 0 else ((.10, REAR-.03),)
        for start, stop in axes:
            span = stop - start
            panel_count = math.ceil(span / 1.23)
            for index in range(panel_count):
                y0, y1 = start + span * index / panel_count, start + span * (index + 1) / panel_count
                for course in range(6):
                    z0, z1 = .018 + course * .578, .018 + (course + 1) * .578
                    finish = ("wood", "wood_light", "wood", "wood_shade")[(index + course * 3) % 4]
                    plane = side * (HALF - .023)
                    corners = [(plane, y0+.003, z0+.003), (plane, y1-.003, z0+.003),
                               (plane, y1-.003, z1-.003), (plane, y0+.003, z1-.003)]
                    surface(g, "side_timber_panels", finish, corners if side < 0 else corners[::-1])
                    # The photo-left door is flush with the timber panel module.
                    flush_door = side > 0 and index == 4 and course < 4
                    if course == 0 or y0 < .85 or y1 - y0 < .55 or flush_door:
                        continue
                    columns, rows, radius = (
                        (0, 0, 0), (10, 4, .020), (7, 3, .034),
                        (7, 3, .035), (6, 2, .066), (6, 2, .072),
                    )[course]
                    x = plane - side * .0038
                    for col in range(columns):
                        y = y0 + (col + .5) * (y1 - y0) / columns
                        for row in range(rows):
                            z = z0 + (row + .5) * (z1 - z0) / rows
                            count = 8 if course > 3 else 6 if course > 1 else 5
                            surface(g, "acoustic_recesses", "acoustic_hole",
                                    [(x, y + radius * math.cos(-side * math.tau * i / count),
                                      z + radius * math.sin(-side * math.tau * i / count))
                                     for i in range(count)])
                if side > 0 and index == 4:
                    box(g, "flush_door_joinery", "panel_joint", HALF-.045, HALF-.01, y0+.022,
                        y0+.037, .031, 2.24)
                    g.tube("flush_door_ironmongery", "frame", (HALF-.056, y1-.165, 1.025),
                           (HALF-.107, y1-.165, 1.025), .015)
                    g.tube("flush_door_ironmongery", "frame", (HALF-.107, y1-.165, 1.025),
                           (HALF-.107, y1-.240, 1.025), .014)
    for label, y0, y1, inside in (("front", -.14, .018, 1.), ("rear", REAR-.025, REAR+.13, -1.)):
        box(g, label + "_wall_backing", "navy", -HALF-.13, HALF+.13, y0, y1, 0, CEILING+.035)
        inner = y1 if inside > 0 else y0
        plane = inner + inside * .035
        # The stage wall has plain timber. The rear is less documented.
        for i in range(12):
            for course in range(6):
                x0 = -HALF + i * (2 * HALF / 12)
                width = 2 * HALF / 12
                z0 = course * .573
                mat = ("wood", "wood_shade", "wood", "wood_light")[(i + 3 * course) % 4]
                xa, xb = x0+.0025, x0+width-.0025
                corners = [(xa, plane, z0+.003), (xb, plane, z0+.003),
                           (xb, plane, z0+.570), (xa, plane, z0+.570)]
                surface(g, label + "_timber_panels", mat, corners[::-1] if inside > 0 else corners)


def entrance(g):
    for y in (ENTRANCE_START, ENTRANCE_END):
        box(g, "arrival_return", "navy", -HALF-1.25, -HALF-.006, y-.095, y+.002, 0, 2.62)
        box(g, "entrance_oak_lining", "wood_light", -HALF-.25, -HALF+.022, y-.026, y+.026, .012, ENTRANCE_TOP)
    box(g, "arrival_soffit", "concrete", -HALF-1.25, -HALF+.02, ENTRANCE_START-.035,
        ENTRANCE_END+.026, 2.56, 2.66)
    box(g, "entrance_oak_lining", "wood_light", -HALF-.25, -HALF+.023, ENTRANCE_START-.031,
        ENTRANCE_END+.033, ENTRANCE_TOP-.04, ENTRANCE_TOP+.025)
    box(g, "entrance_threshold", "metal", -HALF-.028, -HALF+.035, ENTRANCE_START+.03,
        ENTRANCE_END-.03, -.007, .0037)
    for y, direction in ((ENTRANCE_START+.04, 1), (ENTRANCE_END-.04, -1)):
        box(g, "open_timber_leaves", "wood", -HALF-.81, -HALF-.045,
            y-.020, y+.020, .038, ENTRANCE_TOP-.065)
        g.tube("door_pull", "chrome", (-HALF-.68, y+direction*.04, 1.025),
               (-HALF-.68, y+direction*.04, 1.21), .014)
    sign_y = (ENTRANCE_START + ENTRANCE_END) / 2
    box(g, "door_exit_light", "exit", -HALF-.048, -HALF+.054, sign_y-.18, sign_y+.18, 2.34, 2.49)
    box(g, "door_exit_face", "white", -HALF+.055, -HALF+.060, sign_y-.094, sign_y+.098, 2.386, 2.397)


def seating(g):
    # The two aisles beside the central block are visible in the architect's photos.
    for y in ROW_Y:
        for x in SEAT_X:
            seat = [(x-.21, y-.181), (x+.21, y-.181), (x+.237, y-.126), (x+.189, y+.18),
                    (x-.189, y+.18), (x-.237, y-.126)]
            g.prism("moulded_seats", "chair", seat, .418, .040)
            outline = [(-.171, .49), (.171, .49), (.225, .731), (.188, .801),
                       (-.188, .801), (-.225, .731)]
            vertices = [(x+dx, y+.165+(dz-.49)*.22+thickness, dz)
                        for thickness in (0., .037) for dx, dz in outline]
            faces = [tuple(range(6)), (11, 10, 9, 8, 7, 6)]
            faces.extend((i, i+6, (i+1)%6+6, (i+1)%6) for i in range(6))
            g.add("curved_chair_backs", "chair", vertices, faces)
            for side in (-1, 1):
                dx = x + side * .186
                # Closed low-poly bent frame, with rounded top hardware shown by the shell.
                footprint = [(y-.235, .011), (y+.241, .011), (y+.190, .447),
                             (y+.165, .447), (y+.217, .026), (y-.211, .026),
                             (y-.151, .414), (y-.176, .414)]
                vertices = [(dx+thickness, py, pz) for thickness in (-.009, .009) for py, pz in footprint]
                faces = [tuple(reversed(range(8))), tuple(range(8, 16))]
                faces.extend((i, (i+1)%8, (i+1)%8+8, i+8) for i in range(8))
                g.add("chair_sleds", "chrome", vertices, faces)
            y0, y1 = y - .643, y - .363
            top = [(x-.246, y0), (x+.246, y0), (x+.264, y0+.023), (x+.264, y1-.021),
                   (x+.244, y1), (x-.244, y1), (x-.264, y1-.021), (x-.264, y0+.023)]
            for (xa, ya), (xb, yb) in zip(top, top[1:]+top[:1]):
                surface(g, "writing_table_edges", "curve_edge",
                        [(xa, ya, .703), (xb, yb, .703), (xb, yb, .729), (xa, ya, .729)])
            top_light = [(x + (px-x)*.991, (y0+y1)/2 + (py-(y0+y1)/2)*.986) for px, py in top]
            surface(g, "writing_table_laminate", "wood_light", [(px, py, .7305) for px, py in top_light])
            surface(g, "writing_table_edges", "curve_edge", [(px, py, .729) for px, py in top])
            for side in (-1, 1):
                dx = x + side * .220
                tube(g, "table_steel_legs", "frame", (dx, y0+.012, .703), (dx, y1+.032, .014), .0135, 3)
                tube(g, "table_steel_legs", "frame", (dx, y1-.008, .703), (dx, y0-.065, .014), .0135, 3)


def stage_technology(g):
    # The two images in the reference share one panoramic projection surface.
    box(g, "panoramic_projection", "projection", -4.16, 4.16, .058, .070, 1.14, 3.46)
    box(g, "projection_housing", "chrome", -4.22, 4.22, .048, .096, 3.46, 3.51)
    for x in (-4.61, 4.61):
        g.box("stage_speakers", "frame", (x, .29, 3.42), (.32, .23, .39))
    # Teaching desk and freestanding lectern are both visible across the room's event uses.
    box(g, "teaching_desk", "wood_light", 3.58, 4.62, 1.26, 1.78, .022, .89)
    box(g, "teaching_desk_top", "curve_edge", 3.54, 4.66, 1.22, 1.81, .887, .928)
    for x in (3.88, 4.33):
        box(g, "teaching_controls", "frame", x-.156, x+.156, 1.39, 1.428, 1.008, 1.21)
        box(g, "teaching_controls", "frame", x-.027, x+.027, 1.35, 1.461, .933, 1.107)
    lectern_x, lectern_y = -2.43, 1.50
    box(g, "timber_lectern", "wood_shade", lectern_x-.245, lectern_x+.245,
        lectern_y-.162, lectern_y+.162, STAGE_TOP, 1.39)
    box(g, "lectern_writing_cap", "wood_light", lectern_x-.33, lectern_x+.33,
        lectern_y-.254, lectern_y+.254, 1.386, 1.438)
    g.tube("lectern_microphone", "frame", (lectern_x+.16, lectern_y-.11, 1.437),
           (lectern_x+.06, lectern_y+.062, 1.668), .009)
    for x in (-1.47, 1.47):
        for dx in (-.42, .42):
            g.tube("ceiling_display_mounts", "frame", (x+dx, 7.64, 4.15), (x+dx, 7.64, 3.41), .021)
        box(g, "twin_relay_display_cases", "frame", x-.98, x+.98, 7.59, 7.69, 2.67, 3.66)
        box(g, "twin_relay_display_faces", "display", x-.956, x+.956, 7.688, 7.700, 2.692, 3.636)
    for x in (-1.98, 1.98):
        g.tube("ceiling_display_mounts", "frame", (x, 3.64, 3.98), (x, 3.64, 3.23), .020)
        box(g, "projector_housings", "white", x-.20, x+.20, 3.489, 3.79, 3.116, 3.31)
        tube(g, "projector_lenses", "display", (x, 3.473, 3.216), (x, 3.489, 3.216), .051, 10)
    g.tube("lighting_track", "frame", (-4.72, 2.40, 3.74), (4.72, 2.40, 3.74), .029)
    for x in (-3.90, -2.63, -1.22, 1.22, 2.63, 3.90):
        tube(g, "stage_spot_housings", "frame", (x, 2.40, 3.71), (x, 2.26, 3.48), .068, 10)


def ceiling(g):
    box(g, "in_situ_concrete_slab", "concrete", -HALF-.13, HALF+.13, -.15, REAR+.15,
        CEILING, CEILING+.17)
    for x in (-4.44, 4.44):
        box(g, "exposed_concrete_girders", "concrete", x-.24, x+.24, -.15, REAR+.15, 3.80, CEILING)
    for x in (-2.93, 0., 2.93):
        tube(g, "steel_supply_trunks", "metal", (x, .27, 4.050), (x, REAR-.16, 4.05), .255, 18)
        for y in (1.65, 4.04, 6.42, 8.80, 11.18, 13.56):
            round_profile(g, "steel_supply_takeoffs", "metal", (x, y, 4.058), (x, y, 3.725), (.212, .159), 12)
            tube(g, "steel_diffuser_cans", "metal", (x, y, 3.598), (x, y, 3.740), .162, 12)
            tube(g, "swirl_diffuser_lips", "diffuser", (x, y, 3.576), (x, y, 3.601), .186, 12)
            tube(g, "swirl_diffuser_centres", "metal", (x, y, 3.571), (x, y, 3.578), .050, 8)
            for i in range(12):
                angle = math.tau * i / 12
                radians = (angle-.09, angle-.04, angle+.04, angle+.10)
                radii = (.160, .062, .062, .160)
                surface(g, "ceiling_supply_slots", "frame",
                        [(x+r*math.cos(a), y+r*math.sin(a), 3.573)
                         for a, r in zip(radians, radii)])
    for x in (-5.64, -1.50, 1.50, 5.64):
        tube(g, "ceiling_conduits", "frame", (x, .17, 4.21), (x, REAR-.08, 4.21), .022)
        for y in (1.14, 3.26, 5.39, 7.51, 9.64, 11.76, 13.89):
            tube(g, "pendant_suspension", "frame", (x, y, 4.25), (x, y, 3.83), .0135)
            tube(g, "pendant_heat_sinks", "frame", (x, y, 3.805), (x, y, 3.888), .094, 8)
            round_profile(g, "tapered_pendant_shades", "metal", (x, y, 3.589), (x, y, 3.816), (.178, .088), 12)
            tube(g, "pendant_opal_discs", "opal", (x, y, 3.582), (x, y, 3.594), .155, 10)
            if y < 13:
                tube(g, "small_ceiling_cylinders", "white", (x+.54, y+.68, 3.820),
                     (x+.54, y+.68, 4.062), .090, 8)
    for y in (2.22, 4.56, 6.89, 9.21, 11.56, 13.91):
        tube(g, "ceiling_conduits", "frame", (-6.50, y, 4.234), (6.50, y, 4.234), .020)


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

    def cast(a, b, family=None):
        start, end = Vector(a), Vector(b)
        delta = end - start
        hit, point, _, _, obj, _ = scene.ray_cast(graph, start, delta.normalized(), distance=delta.length)
        if family is None:
            assert not hit, (a, b, obj)
        else:
            assert hit and obj.name.startswith(PREFIX+family), (a, b, family, obj)
        return point

    for y in (13.26, 13.92, 14.52):
        for z in (.10, .70, 1.53, 2.12):
            cast((-HALF-1.02, y, z), (-5.66, y, z))
    for x in AISLE_X:
        for dx in (-.27, 0., .27):
            for z in (.18, .80, 1.62):
                cast((x+dx, 3.37, z), (x+dx, 14.70, z))
        for y in (3.89, 5.10, 8.16, 12.68, 13.71):
            hit = cast((x+.038, y, .15), (x+.038, y, -.05), "carpet_tile")
            assert abs(hit.z) < .001
    for y in (1.04, 2.17, 2.76):
        for x in (-2.9, .10, 3.06):
            hit = cast((x, y, .40), (x, y, .245), "stage_deck")
            assert abs(hit.z - STAGE_TOP) < .001
    for x in (-3.95, 3.95):
        hit = cast((x, 3.04, .24), (x, 3.04, .11), "stage_access_tread")
        assert abs(hit.z - STAGE_TOP / 2) < .001
    for y in ROW_Y:
        for x in SEAT_X:
            cast((x, y, .54), (x, y, .40), "moulded_seats")
            cast((x, y-.50, .81), (x, y-.50, .67), "writing_table_laminate")
    for _, _, eye, target, _ in VIEWS:
        border = Vector(eye).lerp(Vector(target), .027)
        cast(eye, border)
    triangles = sum(len(polygon.vertices)-2 for obj in objects for polygon in obj.data.polygons)
    assert triangles <= 45000, triangles
    return {
        "modeledMovableSeats": len(SEAT_X)*len(ROW_Y), "publishedPeopleCapacity": 200,
        "entranceLocationBasis": "photographed rear-side doorway",
        "entranceOpeningModelDimensionsM": [ENTRANCE_END-ENTRANCE_START, ENTRANCE_TOP],
        "clearEntranceProbes": 12, "clearAisleProbes": 36, "flatFloorProbes": 20,
        "stageDeckProbes": 9, "stageAccessProbes": 2, "seatAndDeskProbes": 2*len(SEAT_X)*len(ROW_Y),
        "cameraNearProbes": len(VIEWS), "objects": len(objects), "triangles": triangles, "addedImages": 0,
    }


def gallery():
    def web(vector):
        return [vector[0], vector[2], -vector[1]]

    return [{"code": "CBG", "spaceId": SPACE_ID, "name": name, "label": label,
             "view": {"position": web(eye), "target": web(target), "fov": fov}}
            for name, label, eye, target, fov in VIEWS]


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
    for part in (finishes, floor_and_stage, wall_panels, entrance, seating, stage_technology, ceiling):
        part(geometry)
    objects = geometry.finish()
    smooth = ("steel_supply_trunks", "steel_supply_takeoffs", "steel_diffuser_cans",
              "tapered_pendant_shades", "pendant_heat_sinks")
    for obj in objects:
        if obj.name.startswith(tuple(PREFIX + family for family in smooth)):
            for polygon in obj.data.polygons:
                polygon.use_smooth = len(polygon.vertices) == 4
    views = gallery()
    space = {"code": "CBG", "id": SPACE_ID, "label": LABEL, "collection": COLLECTION, "scope": SCOPE,
             "interiorStudy": {"kind": "room-sample", "label": LABEL, "scope": SCOPE},
             "interiorView": views[0]["view"], "gallery": views[0]["name"]}
    proof = fit()
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT/"audit.json", {
        "version": 312, "building": "CBG", "roomCode": ROOM_CODE, "level": "B1",
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "destinationCollection": COLLECTION,
        "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes": {str(SOURCE.relative_to(ROOT)): sha(SOURCE),
                         **{item["path"]: item["sha256"] for item in sources["evidence"]}},
        "sources": sources["evidence"], "additionalSources": sources["additionalSources"],
        "limitations": sources["limitations"], "space": space, "gallerySuggestions": views, "fit": proof,
    })
    print("CBG312_AUDITORIUM_BUILT", proof, flush=True)


def render_review(scene):
    for index, (position, target, power, width, color) in enumerate((
        ((0., 1.6, 3.44), (0., 1.35, .54), 600, 6.1, (1, .94, .87)),
        ((0., 5.7, 3.49), (0., 5.1, .30), 800, 5.8, (.89, .95, 1)),
        ((0., 10.3, 3.47), (0., 10.6, .29), 850, 6.2, (.95, .98, 1)),
        ((0., 13.96, 3.49), (1.2, 13.95, .65), 650, 4.3, (1, .96, .89)),
        ((-5.12, 11.17, 3.37), (-6.40, 8.2, 1.52), 220, 3.0, (1, .93, .86)),
        ((5.21, 6.22, 3.31), (6.43, 6.3, 1.37), 225, 3.0, (1, .94, .86)),
        ((2.81, 2.61, 3.51), (1.37, .085, 2.1), 134, 2.8, (1, .96, .93)),
    )):
        light = bpy.data.lights.new(PREFIX + "render_fill_" + str(index), "AREA")
        light.energy, light.size, light.color = power, width, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    camera = bpy.data.objects.new(PREFIX+"review", bpy.data.cameras.new(PREFIX+"review"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, "VERTICAL"
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 4
    scene.render.resolution_x, scene.render.resolution_y = 1280, 850
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        path = OUT/(name+".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT/"audit.json")
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"]
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == value for path, value in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT))
    scene = activate()
    assert set(scene.objects) == set(bpy.data.objects)
    assert not any(image.source == "FILE" for image in bpy.data.images)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects
            for mat in obj.data.materials} == audit["newMaterialGraphs"]
    proof = fit()
    assert proof == audit["fit"]
    views = render_review(scene)
    assert sha(COMPONENT) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    write(OUT/"fresh-process-verification.json", {
        "status": "passed-independent-native-room", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": proof, "views": views,
    })
    print("CBG312_AUDITORIUM_REOPENED", proof, flush=True)


if __name__ == "__main__":
    if "--" in sys.argv and "review" in sys.argv[sys.argv.index("--")+1:]:
        review()
    else:
        build()

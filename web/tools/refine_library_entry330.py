"""Build the photographed LSE LIFE reception approach and the near study area."""

from pathlib import Path
import json
import math
import sys

import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import component_destination, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v329-verified/LSE_campus_detailed_v329.blend'
BASE_SHA = '755964a4320bd2621ee4df37b4c5ae7edb844732b6968102560ddb098f63fbb7'
SOURCE = ROOT / 'data/collections/library-entry330/sources.json'
OUT = ROOT / 'result/blender/library-entry330'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'LRB_LIFE_RECEPTION330_study'
SCENE = 'ROOM330_LRB_LIFE_RECEPTION'
PREFIX = 'LRB_LIFE330_'
SPACE_ID = 'lrb-life-reception'
LABEL = 'LSE LIFE闸机、接待与学习区'
SCOPE = '依据校方首层图、2026年迎新实照及AccessAble记录，重建LSE LIFE引道、闸机、接待台和Workspace 1近段。室内采用独立坐标，未实测的距离和家具摆位按图照估算。'
EXISTING = ('LRB_EXTERIOR', 'LRB_PUBLIC_INTERIOR168_study', 'LRB_PUBLIC_INTERIOR_study',
            'LRB_WOMENS_READING_ROOM313_study', 'LRB_BLUE_BOOTHS322_study')

RAMP_START, RAMP_END, RAMP_RISE = -5.10, -2.82, .082
GATE_Y, GATE_EDGES = -1.12, (1.40, 2.35)
COUNTER_HEIGHT = .76
WINDOW_Y, WINDOW_BAYS = 11.28, (2.60, 4.72, 6.84, 8.96, 11.08, 13.20)
FLOOR_AREAS = ((-4.20, 3.06, RAMP_START, .90), (-4.20, 13.20, .90, 6.62),
               (1.55, 13.20, 6.62, WINDOW_Y))
STUDY_GROUPS = ((4.97, 3.22), (8.05, 3.20), (11.25, 3.25),
                (5.35, 7.60), (8.36, 8.23), (11.36, 7.45))
VIEWS = (
    ('lrb-life-entry-gates', 'LSE LIFE引道和闸机', (.55, -4.96, 1.67), (-.76, 3.83, 1.48), 59),
    ('lrb-life-reception-workspace', '弧形接待台与Workspace 1', (.72, -.09, 1.66), (1.76, 6.10, 1.54), 65),
)


def configure_materials(geometry):
    palette = {
        'paint_white': ((.775, .792, .778), .78),
        'blue_wall': ((.047, .124, .174), .73),
        'navy_baffle': ((.022, .037, .059), .84),
        'cyan_baffle': ((.025, .288, .411), .80),
        'green_panel': ((.204, .359, .066), .86),
        'yellow_baffle': ((.651, .389, .064), .85),
        'oak': ((.503, .305, .123), .49),
        'oak_edge': ((.412, .220, .084), .51),
        'soffit': ((.657, .676, .664), .80),
        'formica': ((.873, .869, .829), .41),
        'legs': ((.043, .054, .058), .64),
        'seat': ((.855, .858, .795), .61),
        'seat_liner': ((.712, .194, .098), .71),
        'hardware': ((.487, .510, .515), .35),
        'brushed_steel': ((.535, .542, .539), .28),
        'window_glass': ((.703, .753, .746), .094),
        'lane_glass': ((.912, .949, .942), .076),
        'window_frames': ((.379, .415, .426), .39),
        'charcoal': ((.029, .034, .039), .73),
        'screen': ((.036, .065, .088), .52),
        'reader_indicator': ((.139, .414, .218), .44),
        'white_diffuser': ((.956, .945, .859), .31),
        'signage': ((.888, .908, .869), .62),
        'lse_red': ((.622, .021, .033), .58),
        'carpet_shadow': ((.116, .138, .158), .91),
    }
    for index, value in enumerate((.245, .257, .270, .287, .302, .315, .331)):
        palette[f'carpet_{index}'] = ((value * .955, value, value * 1.015), .92)
    for key, (colour, roughness) in palette.items():
        old = geometry.materials.get(key)
        if old and not old.users:
            bpy.data.materials.remove(old)
        mat = bpy.data.materials.new(PREFIX + key)
        mat.use_nodes = True
        mat.diffuse_color = (*colour, 1.)
        tree = mat.node_tree
        shader = tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = mat.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key in {'hardware', 'brushed_steel', 'window_frames'}:
            shader.inputs['Metallic'].default_value = .77 if key == 'brushed_steel' else .50
        if key.endswith('_glass'):
            shader.inputs['Transmission Weight'].default_value = .94 if key == 'lane_glass' else .88
            mat['webOpacity'] = .18 if key == 'lane_glass' else .29
        if key in {'white_diffuser', 'reader_indicator'}:
            shader.inputs['Emission Color'].default_value = mat.diffuse_color
            shader.inputs['Emission Strength'].default_value = .72 if key == 'white_diffuser' else .15
        if key.startswith('carpet_') or key == 'oak':
            coordinates = tree.nodes.new('ShaderNodeTexCoord')
            grain = tree.nodes.new('ShaderNodeTexNoise')
            grain.inputs['Scale'].default_value = 192 if key.startswith('carpet_') else 92
            grain.inputs['Detail'].default_value = 1.5
            bump = tree.nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value = .19
            bump.inputs['Distance'].default_value = .0019
            tree.links.new(coordinates.outputs['Object'], grain.inputs['Vector'])
            tree.links.new(grain.outputs['Fac'], bump.inputs['Height'])
            tree.links.new(bump.outputs['Normal'], shader.inputs['Normal'])
            if key.startswith('carpet_'):
                mottling = tree.nodes.new('ShaderNodeTexNoise')
                mottling.inputs['Scale'].default_value = 8.0
                mottling.inputs['Detail'].default_value = 2.3
                colours = tree.nodes.new('ShaderNodeValToRGB')
                for element, factor in zip(colours.color_ramp.elements, (.86, 1.13)):
                    element.color = (*[channel * factor for channel in colour], 1.)
                tree.links.new(coordinates.outputs['Object'], mottling.inputs['Vector'])
                tree.links.new(mottling.outputs['Fac'], colours.inputs['Fac'])
                tree.links.new(colours.outputs['Color'], shader.inputs['Base Color'])
        geometry.materials[key] = mat


def level(y):
    rise_fraction = min(1., max(0., (y - RAMP_START) / (RAMP_END - RAMP_START)))
    return -RAMP_RISE * (1. - rise_fraction)


def floor_finish(geometry):
    vertices, faces, finishes = [], [], []
    keys = ['carpet_shadow', *(f'carpet_{index}' for index in range(7))]
    for left, right, near, far in FLOOR_AREAS:
        # Split the mesh at the actual change of grade, then cover each surface with tiles.
        transitions = [near, *([RAMP_END] if near < RAMP_END < far else []), far]
        for start, end in zip(transitions, transitions[1:]):
            tile_columns = math.ceil((right - left) / .52)
            tile_rows = math.ceil((end - start) / .52)
            for row in range(tile_rows):
                y0, y1 = start + row * .52, min(end, start + (row + 1) * .52)
                for column in range(tile_columns):
                    x0, x1 = left + column * .52, min(right, left + (column + 1) * .52)
                    face_start = len(vertices)
                    vertices.extend(((x0, y0, level(y0)), (x1, y0, level(y0)),
                                     (x1, y1, level(y1)), (x0, y1, level(y1))))
                    faces.append(tuple(range(face_start, face_start + 4)))
                    pattern = (column * 29 + row * 13 + (row * column) % 17) % 13
                    finishes.append(0 if y1 <= -.95 else 1 + min(6, (pattern + 2) // 2))
    mesh = bpy.data.meshes.new(PREFIX + 'set_out_carpet_tiles')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for key in keys:
        mesh.materials.append(geometry.materials[key])
    uv = mesh.uv_layers.new(name='SurfaceUV')
    for polygon, material_index in zip(mesh.polygons, finishes):
        polygon.material_index = material_index
        for loop_index in polygon.loop_indices:
            point = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            uv.data[loop_index].uv = point.xy
    obj = bpy.data.objects.new(mesh.name, mesh)
    geometry.collection.objects.link(obj)
    return obj


def wall_surfaces(g):
    g.box('approach_blue_wall', 'blue_wall', (-4.22, -2.15, 1.27), (.19, 5.90, 2.72))
    g.box('right_gate_wall', 'paint_white', (3.12, -2.13, 1.27), (.21, 5.93, 2.72))
    g.box('gate_portal_soffit', 'paint_white', (-.54, -2.00, 2.665), (7.36, 6.14, .17))
    g.box('ceiling_slab', 'soffit', (4.50, 6.05, 3.84), (17.47, 10.31, .20))
    g.box('study_side_wall', 'paint_white', (13.28, 6.04, 1.85), (.16, 10.43, 3.70))
    g.box('atrium_side_return', 'blue_wall', (8.16, .82, 1.85), (10.25, .16, 3.70))
    g.box('reception_side_wall', 'blue_wall', (-4.22, 3.74, 1.85), (.19, 5.78, 3.70))
    for left, right, low, high in ((-4.22, -3.5125, 0., 3.70), (-2.4375, 1.57, 0., 3.70),
                                  (-3.5125, -2.4375, 2.2255, 3.70)):
        g.box('continuous_blue_reception_wall', 'blue_wall', ((left + right) / 2, 6.62, (low + high) / 2),
              (right - left, .16, high - low))
    for x in (-3.48, -2.47):
        g.box('oak_door_frame', 'oak_edge', (x, 6.537, 1.11), (.065, .091, 2.22))
    g.box('oak_door_frame', 'oak_edge', (-2.98, 6.537, 2.193), (1.076, .091, .065))
    for left, right, low, high in ((-3.447, -3.087, 0., 2.14), (-2.872, -2.508, 0., 2.14),
                                  (-3.087, -2.872, 0., 1.255), (-3.087, -2.872, 1.865, 2.14)):
        g.box('oak_staff_door', 'oak', ((left + right) / 2, 6.565, (low + high) / 2),
              (right - left, .045, high - low))
    g.box('oak_staff_door_vision_panel', 'lane_glass', (-2.9795, 6.563, 1.56), (.215, .011, .61))
    g.tube('oak_staff_door_handle', 'hardware', (-2.627, 6.506, 1.00), (-2.70, 6.506, 1.00), .013)
    g.box('reception_backwall_return', 'paint_white', (1.55, 8.92, 1.86), (.18, 4.65, 3.72))
    for x, y in ((4.02, 5.32), (4.02, 10.12), (9.80, 5.32), (9.80, 10.12)):
        g.box('white_structural_columns', 'paint_white', (x, y, 1.85), (.43, .52, 3.70))
        g.box('column_skirts', 'charcoal', (x, y, .029), (.45, .54, .058))
    g.box('short_green_window_panel', 'green_panel', (7.96, 11.14, 1.88), (.33, .13, 2.74))


def window_wall(g):
    left, right = WINDOW_BAYS[0], WINDOW_BAYS[-1]
    y = WINDOW_Y
    g.box('window_lower_wall', 'paint_white', ((left + right) / 2, y, .416), (right - left, .20, .832))
    g.box('window_header_wall', 'paint_white', ((left + right) / 2, y, 3.512), (right - left, .20, .416))
    g.box('stone_window_sill', 'formica', ((left + right) / 2, y - .05, .842), (right - left, .29, .042))
    g.box('west_rear_wall', 'paint_white', ((1.55 + left) / 2, y, 1.85), (left - 1.55, .20, 3.70))
    for x in WINDOW_BAYS:
        g.box('deep_window_jambs', 'window_frames', (x, y, 2.08), (.080, .193, 2.50))
    for x0, x1 in zip(WINDOW_BAYS, WINDOW_BAYS[1:]):
        mid = (x0 + x1) / 2
        g.box('carey_street_window_panes', 'window_glass', (mid, y + .018, 2.08), (x1 - x0 - .080, .012, 2.46))
        g.box('window_mullions', 'window_frames', (mid, y - .015, 2.08), (.040, .117, 2.51))
        for z in (.858, 1.50, 2.18, 2.79, 3.31):
            g.box('window_transoms', 'window_frames', (mid, y - .01, z), (x1 - x0 - .078, .130, .042))
    for x in (4.14, 9.23, 12.38):
        g.box('part_lowered_window_blinds', 'navy_baffle', (x, y - .175, 2.975), (1.12, .024, .69))


def entrance_gates(g):
    for x in (-3.64, -2.60, -1.56, -.52):
        y = GATE_Y
        casing = ((x - .18, y - .54), (x + .18, y - .54), (x + .21, y - .44),
                  (x + .21, y + .44), (x + .18, y + .54), (x - .18, y + .54),
                  (x - .21, y + .44), (x - .21, y - .44))
        g.prism('brushed_tripod_gate_caps', 'brushed_steel', casing, .86, .136)
        for dy in (-.445, .445):
            g.box('brushed_tripod_gate_legs', 'brushed_steel', (x, y + dy, .43), (.30, .19, .86))
        g.box('gate_reader_base', 'charcoal', (x, y - .366, 1.004), (.117, .152, .028))
        g.box('gate_reader_status', 'reader_indicator', (x, y - .348, 1.020), (.068, .032, .004))
    for x in (-3.44, -2.40, -1.36):
        axle = (x, GATE_Y, .83)
        g.tube('tripod_hubs', 'hardware', (x - .06, GATE_Y, .83), (x + .015, GATE_Y, .83), .074)
        for dy, dz in ((-.13, -.26), (.24, .014), (-.105, .245)):
            g.tube('tripod_turning_arms', 'brushed_steel', axle, (x + .34, GATE_Y + dy, .83 + dz), .021)
    for side, edge in zip((-1, 1), GATE_EDGES):
        x = edge + side * .060
        for offset in (-.31, .31):
            g.box('wide_gate_edge_posts', 'brushed_steel', (x, GATE_Y + offset, .49), (.120, .106, .98))
        g.box('wide_gate_open_leaves', 'lane_glass', (x, GATE_Y, .554), (.015, .573, .691))
    for x in (.17, .81, 2.61, 2.94):
        g.tube('glass_divider_posts', 'brushed_steel', (x, GATE_Y - .30, 0), (x, GATE_Y - .30, 1.04), .022)
    for x0, x1 in ((.17, .81), (2.61, 2.94)):
        g.box('gap_side_glass_panels', 'lane_glass', ((x0 + x1) / 2, GATE_Y - .30, .55),
              (x1 - x0 - .04, .015, .76))
    for y in (-4.82, -3.80, -2.85):
        g.tube('approach_left_hand_rail_posts', 'hardware', (-3.90, y, level(y)), (-3.90, y, .88 + level(y)), .025)
    g.tube('approach_left_handrail', 'brushed_steel', (-3.90, -4.82, .88 + level(-4.82)),
           (-3.90, -2.85, .88 + level(-2.85)), .024)


def reception(g):
    # The face turns toward the visitor aisle. The rear remains open for the workstations.
    front = [(-2.34, 3.60), (-1.71, 3.60), (-.81, 3.64), (-.04, 3.78),
             (.53, 4.01), (.89, 4.29), (1.07, 4.69), (1.11, 5.14)]
    inset = [(-2.28, 4.28), (-1.72, 4.24), (-.89, 4.28), (-.22, 4.39),
             (.15, 4.54), (.32, 4.72), (.42, 4.94), (.45, 5.14)]
    outline = front + inset[::-1]
    g.prism('curved_oak_reception_base', 'oak', outline, .039, COUNTER_HEIGHT - .070)
    g.prism('reception_plinth', 'oak_edge', outline, .003, .036)
    g.prism('reception_worktop', 'formica', outline, COUNTER_HEIGHT - .031, .031)
    # Pale vertical joints are visible across the photographed timber frontage.
    for (x0, y0), (x1, y1) in zip(front, front[1:]):
        count = max(1, round(math.hypot(x1-x0, y1-y0) / .18))
        for index in range(1, count):
            t = index / count
            x, y = x0 + (x1-x0) * t, y0 + (y1-y0) * t
            g.prism('subtle_oak_vertical_joints', 'oak_edge', ((x-.0014, y-.0012), (x+.0014, y-.0012),
                    (x+.0014, y+.0012), (x-.0014, y+.0012)), .045, .68)
    for x, y, bearing in ((-1.70, 3.98, -.08), (-.32, 4.12, -.22)):
        g.box('display_stands', 'legs', (x, y, .773), (.24, .17, .026), bearing)
        g.tube('display_stands', 'hardware', (x, y, .782), (x, y, .987), .017)
        g.box('desk_display_bezels', 'charcoal', (x, y, 1.026), (.421, .048, .269), bearing)
        g.box('desk_display_faces', 'screen', (x, y + .024, 1.026), (.39, .005, .240), bearing)
        g.box('desk_keyboards', 'legs', (x, y + .15, .77), (.315, .110, .014), bearing)
        g.chair(x, y + .62, math.pi)
    g.box('brochure_holder', 'lane_glass', (.71, 4.65, .857), (.21, .07, .194), -.41)
    g.box('brochure_block', 'formica', (.704, 4.64, .837), (.163, .021, .151), -.41)


def study_furniture(g):
    for number, (x, y) in enumerate(STUDY_GROUPS):
        for turn in range(4):
            angle = math.tau * turn / 4
            c, s = math.cos(angle), math.sin(angle)
            panel = [(x+c*u-s*v, y+s*u+c*v) for u, v in (
                (.05, .028), (.608, .028), (.775, .165), (.760, .343),
                (.641, .536), (.403, .690), (.212, .701), (.041, .582),
            )]
            g.prism('white_group_table_sectors', 'formica', panel, .724, .031)
            for u, v in ((.151, .150), (.558, .117), (.271, .523)):
                px, py = x+c*u-s*v, y+s*u+c*v
                g.tube('round_group_table_legs', 'legs', (px, py, .008), (px, py, .726), .018)
            distance = 1.00 + (.08 if (number + turn) % 3 == 0 else 0.)
            axis = angle + math.pi / 4
            cx, cy = x + distance*math.cos(axis), y + distance*math.sin(axis)
            pose = axis - math.pi / 2
            g.chair(cx, cy, pose)
            if (number + turn) % 3 == 0:
                g.box('coral_study_chair_liners', 'seat_liner', (cx, cy, .475), (.389, .295, .019), pose)
        g.box('white_table_power_towers', 'formica', (x, y, .868), (.106, .106, .225))
        g.box('power_tower_socket_face', 'charcoal', (x, y - .054, .875), (.070, .007, .116))
        g.box('flush_floor_power_box', 'hardware', (x + .92, y - .70, .002), (.219, .183, .006))
        g.box('flush_floor_power_inset', 'legs', (x + .92, y - .70, .006), (.178, .140, .004))
    for x, y in ((3.81, 6.56), (12.29, 6.58)):
        g.box('mobile_whiteboard_faces', 'formica', (x, y, 1.49), (.88, .046, 1.07))
        for dx in (-.411, .411):
            g.tube('whiteboard_support_frames', 'hardware', (x + dx, y, .20), (x + dx, y, 2.045), .014)
            g.tube('whiteboard_feet', 'hardware', (x + dx, y - .237, .104), (x + dx, y + .237, .104), .016)
            for dy in (-.208, .208):
                g.tube('whiteboard_casters', 'charcoal', (x + dx - .021, y + dy, .037),
                       (x + dx + .021, y + dy, .037), .033)


def ceiling_services(g):
    for index, x in enumerate((-.91, .67, 2.45, 3.64, 5.18, 6.62, 8.00, 9.43, 10.79, 12.17)):
        for y, width in ((3.52 + .26 * (index % 3), 4.10), (8.49 - .29 * (index % 2), 4.42)):
            if x < 1.5 and y > 6:
                continue
            colour = ('navy_baffle', 'soffit', 'navy_baffle', 'cyan_baffle', 'yellow_baffle')[index % 5]
            g.box('suspended_acoustic_baffles', colour, (x, y, 3.166), (.127, width, .247))
            for dy in (-.37 * width, .37 * width):
                g.tube('baffle_suspension_rods', 'hardware', (x, y + dy, 3.290), (x, y + dy, 3.741), .004)
            if index % 2 == 1:
                g.box('strip_light_diffusers', 'white_diffuser', (x, y - .11, 3.038), (.085, width * .62, .014))
    g.tube('galvanised_exposed_ventilation', 'hardware', (-4.05, 5.97, 3.493), (13.05, 5.97, 3.493), .184)
    g.tube('galvanised_exposed_ventilation', 'hardware', (7.38, 5.92, 3.493), (7.38, 10.88, 3.493), .142)
    for x in (-2.0, .2, 2.4, 4.7, 7.38, 9.3, 11.6):
        g.tube('duct_bands', 'brushed_steel', (x - .032, 5.97, 3.493), (x + .032, 5.97, 3.493), .193)
    for x in (.12, 4.72, 9.28, 11.7):
        g.tube('round_downturned_diffuser', 'hardware', (x, 5.97, 3.418), (x, 5.97, 3.256), .118)
    for x in (-2.51, -.62, 1.88):
        for y in (-3.72, -1.82, -.25):
            g.tube('vestibule_downlights', 'white_diffuser', (x, y, 2.588), (x, y, 2.563), .076)


def type_mesh(g, name, text, point, rotation, size):
    source = bpy.data.curves.new(PREFIX + name + '_curve', 'FONT')
    source.body, source.size = text, size
    source.align_x, source.align_y = 'CENTER', 'CENTER'
    source.resolution_u = 4
    text_obj = bpy.data.objects.new(source.name, source)
    g.collection.objects.link(text_obj)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(text_obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(text_obj)
    bpy.data.curves.remove(source)
    mesh.materials.append(g.materials['signage'])
    mesh.transform(Matrix.Translation(Vector(point)) @ Euler(rotation).to_matrix().to_4x4())
    obj = bpy.data.objects.new(PREFIX + name, mesh)
    g.collection.objects.link(obj)
    return obj


def signage(g):
    g.box('reception_red_signage_tile', 'lse_red', (-.647, 6.525, 2.267), (.299, .022, .299))
    g.box('approach_red_signage_tile', 'lse_red', (-4.104, -.578, 2.048), (.022, .406, .406))
    return [type_mesh(g, 'reception_lse', 'LSE', (-.647, 6.512, 2.267), (math.pi / 2, 0, 0), .157),
            type_mesh(g, 'reception_life', 'LIFE', (-.256, 6.517, 2.267), (math.pi / 2, 0, 0), .218),
            type_mesh(g, 'vertical_reception', 'Reception', (.231, 6.517, 1.808), (math.pi / 2, -math.pi / 2, 0), .145),
            type_mesh(g, 'approach_lse', 'LSE', (-4.091, -.578, 2.048), (math.pi / 2, 0, math.pi / 2), .202),
            type_mesh(g, 'approach_life', 'LIFE', (-4.098, -.025, 2.048), (math.pi / 2, 0, math.pi / 2), .285)]


def meshes_with(collection, *families):
    objects = [obj for obj in collection.objects if any(obj.name.startswith(PREFIX + family) for family in families)]
    assert objects and all(obj.type == 'MESH' for obj in objects), families
    return objects


def ray_tree(objects):
    verts, faces = [], []
    for obj in objects:
        offset = len(verts)
        verts.extend(tuple(obj.matrix_basis @ v.co) for v in obj.data.vertices)
        faces.extend(tuple(offset + i for i in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(verts, faces, all_triangles=False)


def verify_fit():
    collection = bpy.data.collections[COLLECTION]
    assert collection.get('roomSample') and collection.get('roomCode') == LABEL
    floor = ray_tree(meshes_with(collection, 'set_out_carpet_tiles'))
    tree = ray_tree(list(collection.objects))
    gate = ray_tree(meshes_with(collection, 'wide_gate_edge_posts'))
    radius = (GATE_EDGES[1] - GATE_EDGES[0]) / 2
    centre = sum(GATE_EDGES) / 2
    gate_widths = []
    for offset in (-.31, .31):
        for z in (.37, .695, .90):
            distances = [gate.ray_cast((centre, GATE_Y + offset, z), (side, 0, 0), 1.)[3] for side in (-1, 1)]
            assert all(distance is not None and abs(distance-radius) < .00002 for distance in distances), distances
            gate_widths.append(sum(distances))
    path = ((centre, -5.01), (centre, -2.66), (centre, -.63), (centre, .72), (2.84, 3.32),
            (2.80, 5.86), (3.00, 8.18), (4.12, 9.30))
    floor_probes, path_probes = 0, 0
    for start, end in zip(path, path[1:]):
        across = Vector((end[1] - start[1], start[0] - end[0])).normalized()
        for step in range(13):
            fraction = step / 12
            point = Vector(start).lerp(Vector(end), fraction)
            for lateral in (-.31, 0, .31):
                x, y = point + across * lateral
                z = level(y)
                footprint = floor.ray_cast((x, y, .24), (0, 0, -1), .45)[0]
                assert footprint is not None and abs(footprint.z-z) < .00002, (x, y, z, footprint)
                floor_probes += 1
                overhead = tree.ray_cast((x, y, z + .022), (0, 0, 1), 2.10)[0]
                assert overhead is None, (x, y, z, 'route has an obstruction', overhead)
                path_probes += 1
    counter = ray_tree(meshes_with(collection, 'reception_worktop'))
    for x, y in ((-2.10, 4.), (-1.45, 4.03), (-.85, 4.03), (-.18, 4.18), (.30, 4.37), (.72, 4.83)):
        hit = counter.ray_cast((x, y, 1.5), (0, 0, -1), 1.)[0]
        assert hit is not None and abs(hit.z - COUNTER_HEIGHT) < .00002, (x, y, hit)
    panes = ray_tree(meshes_with(collection, 'carey_street_window_panes'))
    opaque = ray_tree([obj for obj in collection.objects if not obj.name.startswith(PREFIX + 'carey_street_window_panes')])
    window_probes = 0
    for left, right in zip(WINDOW_BAYS, WINDOW_BAYS[1:]):
        for fraction in (.18, .75):
            x = left + (right-left) * fraction
            for z in (1.20, 1.82, 2.55):
                origin = (x, WINDOW_Y - .10, z)
                assert panes.ray_cast(origin, (0, 1, 0), .26)[0] is not None, (x, z)
                assert opaque.ray_cast(origin, (0, 1, 0), .26)[0] is None, (x, z)
                window_probes += 1
    material = bpy.data.materials[PREFIX + 'window_glass']
    transmission = material.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value
    assert abs(transmission - .88) < .00001 and material['webOpacity'] == .29
    meshes = list(collection.objects)
    triangles = sum(len(face.vertices) - 2 for obj in meshes for face in obj.data.polygons)
    assert len(meshes) <= 110 and triangles <= 21000, (len(meshes), triangles)
    return {'routeFloorProbes': floor_probes, 'routeHeadroomProbes': path_probes, 'transitionFloorRiseMetresEstimated': RAMP_RISE,
            'wideLaneProbes': len(gate_widths), 'wideLaneMetres': round(min(gate_widths), 3),
            'counterHeightProbes': 6, 'counterHeightMetres': COUNTER_HEIGHT, 'unblockedGlazingProbes': window_probes,
            'adjacentStudyGroups': len(STUDY_GROUPS), 'meshObjects': len(meshes), 'triangles': triangles, 'addedImages': 0,
            'windows': {'nativeTransmission': round(transmission, 2), 'webOpacity': material['webOpacity']}}


def protected_library():
    objects = {obj.name: obj for name in EXISTING for obj in bpy.data.collections[name].all_objects}
    assert all(name in objects for name in ('LRB208_G_public_service_counter_bodies', 'LRB208_G_public_service_counter_tops'))
    return {'memberships': {name: sorted(bpy.data.collections[name].all_objects.keys()) for name in EXISTING},
            'objects': {name: object_fingerprint(obj) for name, obj in sorted(objects.items())},
            'materials': {mat.name: material_fingerprint(mat) for obj in objects.values() if obj.type == 'MESH' for mat in obj.data.materials if mat}}


def gallery():
    def web(point):
        x, y, z = point
        return [x, z, -y]
    return [{'code': 'LRB', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA
    evidence = read(SOURCE)
    sources = {item['path']: item['sha256'] for item in evidence['evidence']}
    assert all(sha(ROOT / path) == digest for path, digest in sources.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    existing = protected_library()
    assert COLLECTION not in bpy.data.collections and SCENE not in bpy.data.scenes
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    scene.unit_settings.system = 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, LABEL
    geometry = RoomGeometry(collection, PREFIX)
    configure_materials(geometry)
    floor = floor_finish(geometry)
    for model in (wall_surfaces, window_wall, entrance_gates, reception, study_furniture, ceiling_services):
        model(geometry)
    sign_objects = signage(geometry)
    objects = [floor, *geometry.finish(), *sign_objects]
    for obj in objects:
        obj['buildingCode'], obj['floorId'] = 'LRB', 'G'
        obj['study'] = collection['roomCode']
    views = gallery()
    space = {'code': 'LRB', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    bpy.context.view_layer.update()
    fit = verify_fit()
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    sources[str(SOURCE.relative_to(ROOT))] = sha(SOURCE)
    write(OUT / 'audit.json', {
        'version': 330, 'building': 'LRB', 'roomCode': collection['roomCode'], 'level': 'G', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'existingLibrary': existing, 'sourceHashes': sources, 'sources': evidence['evidence'],
        'additionalSources': evidence['additionalSources'], 'limitations': evidence['limitations'],
        'registration': {'localDatum': 'Finished workspace carpet at reception', 'longAxis': 'From the gate toward the reception and windows',
                         'confirmedMeasuresMetres': {'wideGate': .95, 'receptionWorktop': .76},
                         'campusPlacement': 'Detached public room with independently estimated coordinates'},
        'space': space, 'fit': fit, 'gallerySuggestions': views,
    })
    print('LIBRARY_ENTRY330_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.78, .86, 1., 1.)
    background.inputs['Strength'].default_value = .42
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .22
    lamps = (
        ((4.81, 12.58, 3.11), (3.9, 3.95, .87), 666, 4.2, (.81, .90, 1.)),
        ((10.72, 12.59, 3.22), (7.2, 4.16, 1.10), 694, 4.6, (.79, .90, 1.)),
        ((.59, 4.72, 3.27), (-.42, 4.22, .64), 160, 2.00, (1., .90, .77)),
        ((4.72, 4.33, 3.23), (5.42, 4.38, .72), 153, 2.70, (1., .95, .85)),
        ((8.6, 6.9, 3.21), (8.0, 7.9, .72), 236, 3.6, (1., .95, .86)),
        ((11.46, 3.47, 3.26), (11.45, 2.71, .63), 163, 2.2, (.99, .95, .87)),
        ((-1.62, -1.36, 2.52), (-1.30, -1.63, .74), 131, 2.28, (1., .96, .84)),
        ((1.78, -3.18, 2.53), (1.52, -2.93, .85), 106, 1.89, (1., .94, .83)),
    )
    for index, (eye, target, energy, size, colour) in enumerate(lamps):
        lamp = bpy.data.lights.new(PREFIX + f'reference_area_{index}', 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, colour
        obj = bpy.data.objects.new(lamp.name, lamp)
        scene.collection.objects.link(obj)
        obj.location = eye
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 18, True
    scene.cycles.max_bounces = 7
    scene.render.threads_mode, scene.render.threads = 'FIXED', 3
    scene.render.resolution_x, scene.render.resolution_y = 1120, 772
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    images = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        images[str(path.relative_to(ROOT))] = sha(path)
    return images


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    assert list(bpy.data.scenes.keys()) == [SCENE] and set(scene.objects) == set(bpy.data.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    fit = verify_fit()
    assert fit == audit['fit']
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    initial_images = set(bpy.data.images.keys())
    assert protected_library() == audit['existingLibrary']
    room = component_destination(audit, COLLECTION)
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = audit['addedObjects']
    for obj in target.objects:
        room.objects.link(obj)
    assert verify_fit() == fit
    assert set(room.objects.keys()) == set(audit['addedFingerprints'])
    for obj in room.objects:
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name], obj.name
    assert protected_library() == audit['existingLibrary']
    assert set(bpy.data.images.keys()) == initial_images
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    images = render_views(scene)
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'embeddedInBaselineSession': True, 'fit': fit,
        'existingLibraryObjectsProtected': len(audit['existingLibrary']['objects']),
        'views': images, 'gallerySuggestions': gallery(),
    })
    print('LIBRARY_ENTRY330_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

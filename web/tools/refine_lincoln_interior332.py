"""Build the photographed Sardinia House entrance and ground-floor lift approach."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import component_destination, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v331-verified/LSE_campus_detailed_v331.blend'
BASE_SHA = 'dd69c1944c63d05e1b025f5926c44fda635dae38afc9004f9768cb22ea8a2bf5'
SOURCE = ROOT / 'data/collections/lincoln-interior332/sources.json'
OUT = ROOT / 'result/blender/lincoln-interior332'
COMPONENT = OUT / 'component.blend'
BUILDING = 'SAR'
COLLECTION = 'SAR_ENTRY_LIFTS332_study'
SCENE = 'ROOM332_SAR_ENTRY_LIFTS'
PREFIX = 'SAR_ENTRY332_'
SPACE_ID = 'sar-entrance-lifts'
LABEL = '入口台阶及首层客梯'
SCOPE = '依据踏勘照片复原五级入门梯、右侧平台升降机和首层客梯。通道墙线与部分尺寸为照片估算，装修现状待核实。'

# Coordinates are in metres. The timber doorway centre is the local datum.
# Stair rise, run and position continue the accepted v298 entry model.
ENTRY_WIDTH, ENTRY_HEIGHT = 1.20, 2.45
STAIR_HALF_WIDTH, FIRST_TREAD, TREAD_RUN, RISER = .76, .39, .268, .152
TREAD_COUNT = 5
LANDING_Z = TREAD_COUNT * RISER
STAIR_END = FIRST_TREAD + TREAD_COUNT * TREAD_RUN
PLATFORM_X, PLATFORM_Y = .79, .17
PLATFORM_WIDTH, PLATFORM_LENGTH = .78, 1.00
PLATFORM_DECK_Z, PLATFORM_CONTROL_HEIGHT = .021, .80
PLATFORM_UPPER_Y = STAIR_END + .004
APPROACH_END = PLATFORM_UPPER_Y + PLATFORM_LENGTH
ENTRY_LEFT, ENTRY_RIGHT = -.86, 1.69
HALL_LEFT, HALL_RIGHT = -.93, .94
HALL_START, HALL_CEILING = 3.10, LANDING_Z + 2.48
MAIN_LIFT_X, MAIN_LIFT_Y = -.455, 12.535
MAIN_LIFT_DOOR, CABIN_WIDTH, CABIN_DEPTH = .78, 1., 1.30
CABIN_HEIGHT = 2.16
VIEWS = (
    ('sar-entrance-lifts', '五级石阶与平台升降机',
     (.01, -.62, 1.65), (.30, 1.25, .88), 67.),
    ('sar-platform-landing', '平台升降机与入口门',
     (-.42, 2.53, 2.32), (.85, .56, .94), 55.),
    ('sar-ground-floor-lift', '首层通道与红色客梯轿厢',
     (.06, 10.22, 2.20), (-.48, 12.66, 1.71), 48.),
)


def finishes(g):
    palette = {
        'plaster': ((.72, .696, .627), .78, 0.),
        'ceiling': ((.78, .761, .705), .81, 0.),
        'grout': ((.288, .277, .244), .86, 0.),
        'skirting': ((.337, .338, .301), .62, .04),
        'limestone': ((.55, .525, .453), .47, 0.),
        'mat': ((.037, .039, .034), .97, 0.),
        'black': ((.051, .056, .049), .48, .12),
        'timber': ((.236, .097, .040), .43, 0.),
        'steel': ((.57, .58, .551), .36, .66),
        'brushed_lift_surround': ((.46, .456, .424), .40, .45),
        'stair_nosing': ((.146, .151, .141), .52, .37),
        'glass': ((.78, .841, .811), .10, 0.),
        'lift_alloy': ((.50, .512, .477), .51, .22),
        'lift_floor': ((.17, .180, .176), .68, .30),
        'lift_deck': ((.616, .619, .572), .57, .28),
        'lift_car_red': ((.42, .033, .035), .46, .02),
        'mirror': ((.625, .655, .630), .085, .91),
        'pale_sign': ((.82, .80, .728), .64, 0.),
        'red_sign': ((.525, .025, .018), .56, 0.),
        'display_blue': ((.027, .13, .46), .45, .03),
        'diffuser': ((.987, .953, .864), .39, 0.),
        'stair_rail': ((.06, .089, .101), .56, .04),
    }
    for index, tone in enumerate((.422, .442, .464, .490)):
        palette[f'tile_{index}'] = ((tone, tone * .952, tone * .808), .34, 0.)
    for name, (color, roughness, metal) in palette.items():
        old = g.materials.get(name)
        if old is not None:
            bpy.data.materials.remove(old)
        material = bpy.data.materials.new(PREFIX + name)
        g.materials[name] = material
        material.diffuse_color = (*color, 1.)
        material.use_nodes = True
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        shader.inputs['Metallic'].default_value = metal
        if name == 'glass':
            shader.inputs['Transmission Weight'].default_value = .96
            material['webOpacity'] = .20
        if name in ('diffuser', 'display_blue'):
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = 1.25 if name == 'diffuser' else .36
        if name in ('mat', 'limestone', 'lift_floor', 'lift_deck', 'timber'):
            coords, noise, bump = (nodes.new(kind) for kind in
                                   ('ShaderNodeTexCoord', 'ShaderNodeTexNoise', 'ShaderNodeBump'))
            noise.inputs['Scale'].default_value = 78 if name == 'timber' else 146
            noise.inputs['Detail'].default_value = 2.
            bump.inputs['Distance'].default_value = .0028
            bump.inputs['Strength'].default_value = .21
            links = material.node_tree.links
            links.new(coords.outputs['Object'], noise.inputs['Vector'])
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])


def span(g, family, material, x0, x1, y0, y1, z0, z1):
    g.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def stone_floor(g, x0, x1, y0, y1, surface):
    """The tile field follows a single grid through its stepped boundaries."""
    span(g, 'tile_bed', 'grout', x0, x1, y0, y1, surface - .14, surface - .003)
    pitch, seam = .425, .0013
    for column in range(math.floor(x0 / pitch), math.ceil(x1 / pitch)):
        a, b = max(x0, column * pitch), min(x1, (column + 1) * pitch - seam)
        for row in range(math.floor(y0 / pitch), math.ceil(y1 / pitch)):
            c, d = max(y0, row * pitch), min(y1, (row + 1) * pitch - seam)
            if b - a > .002 and d - c > .002:
                tone = (column + row * 7 + row // 4) % 4
                span(g, 'cream_floor_tiles', f'tile_{tone}', a, b, c, d, surface - .003, surface)


def entrance_and_treads(g):
    span(g, 'approach_stone', 'limestone', -.70, .70, -1.13, .035, -.12, -.005)
    stone_floor(g, -1.73, 1.73, -4.6, -1.13, -.005)
    span(g, 'lower_landing', 'tile_1', ENTRY_LEFT, STAIR_HALF_WIDTH, .035, FIRST_TREAD, -.12, 0.)
    span(g, 'platform_bay_bed', 'tile_1', STAIR_HALF_WIDTH, ENTRY_RIGHT, .034, APPROACH_END, -.12, 0.)
    span(g, 'threshold_sill', 'steel', -.60, .60, -.054, .034, -.020, .007)
    span(g, 'black_entrance_mat', 'mat', -.53, .53, .06, FIRST_TREAD - .006, 0., .008)
    for side in (-1, 1):
        x0, x1 = sorted((side * ENTRY_WIDTH / 2, side * (ENTRY_WIDTH / 2 + .076)))
        span(g, 'entry_clear_jambs', 'timber', x0, x1, -.060, .041, 0., ENTRY_HEIGHT)
        # The survey measures the opening with both doors swung towards the street.
        x0, x1 = sorted((side * .628, side * .683))
        span(g, 'open_timber_leaf', 'timber', x0, x1, -.595, -.553, .018, 2.40)
        span(g, 'open_timber_leaf', 'timber', x0, x1, -.045, -.003, .018, 2.40)
        leaf_x = (x0 + x1) / 2
        for low, high in ((.018, .26), (.64, .83), (1.365, 1.404), (1.885, 1.924), (2.325, 2.40)):
            span(g, 'open_timber_rails', 'timber', x0, x1, -.554, -.044, low, high)
        span(g, 'open_timber_mullions', 'timber', leaf_x - .016, leaf_x + .016, -.312, -.286, .255, 2.327)
        for low, high in ((.26, .64), (.83, 1.365), (1.404, 1.885), (1.924, 2.325)):
            for start, end in ((-.554, -.312), (-.286, -.044)):
                span(g, 'timber_door_glass', 'glass', leaf_x - .005, leaf_x + .005, start, end, low, high)
        g.tube('timber_door_pull', 'steel', (leaf_x, -.535, .985), (leaf_x, -.535, 1.203), .011)
    span(g, 'entry_head', 'timber', -.676, .676, -.06, .041, ENTRY_HEIGHT, ENTRY_HEIGHT + .095)
    span(g, 'entrance_wall', 'plaster', ENTRY_LEFT - .14, -.676, -.05, .041, -.02, 2.86)
    span(g, 'entrance_wall', 'plaster', .676, ENTRY_RIGHT + .12, -.05, .041, -.02, 2.86)
    span(g, 'entrance_wall', 'plaster', -.676, .676, -.05, .041, ENTRY_HEIGHT + .095, 2.86)
    for step in range(TREAD_COUNT):
        front = FIRST_TREAD + step * TREAD_RUN
        top = (step + 1) * RISER
        span(g, 'five_limestone_treads', 'limestone', -STAIR_HALF_WIDTH, STAIR_HALF_WIDTH,
             front, front + TREAD_RUN, -.12, top)
        span(g, 'contrasting_nosings', 'stair_nosing', -.741, .741, front + .001, front + .026, top, top + .002)
        for x in (-.253, .253):
            span(g, 'stair_slab_joints', 'grout', x - .0009, x + .0009,
                 front + .028, front + TREAD_RUN - .001, top, top + .0007)
    stone_floor(g, ENTRY_LEFT, STAIR_HALF_WIDTH, STAIR_END, APPROACH_END, LANDING_Z)
    span(g, 'upper_black_mat', 'mat', -.47, .47, STAIR_END + .07, STAIR_END + .52,
         LANDING_Z, LANDING_Z + .008)
    for side in (-1, 1):
        x = side * .719
        start_y, end_y = FIRST_TREAD + .073, STAIR_END + .16
        start_z, end_z = RISER + .85, LANDING_Z + .85
        g.tube('entry_handrails', 'steel', (x, start_y, start_z), (x, end_y, end_z), .024)
        for index in (0, 2, 4):
            y, floor = FIRST_TREAD + (index + .39) * TREAD_RUN, (index + 1) * RISER
            rail_height = start_z + (end_z - start_z) * (y - start_y) / (end_y - start_y)
            g.tube('entry_handrail_posts', 'steel', (x, y, floor), (x, y, rail_height), .014)
    # A separate glazed edge guard appears beside the left of the photographed stair.
    for index in range(TREAD_COUNT):
        y0 = FIRST_TREAD + index * TREAD_RUN
        z0 = (index + 1) * RISER
        span(g, 'laminated_stair_side_guard', 'glass', -.756, -.746, y0 + .013,
             y0 + TREAD_RUN - .014, z0 + .032, z0 + .72)


def entry_platform(g):
    x0, x1 = PLATFORM_X, PLATFORM_X + PLATFORM_WIDTH
    y0, y1 = PLATFORM_Y, PLATFORM_Y + PLATFORM_LENGTH
    rail_x = 1.615
    for height in (.46, .77):
        g.tube('inclined_lift_tracks', 'steel', (rail_x, y1 - .08, height),
               (rail_x, APPROACH_END - .08, LANDING_Z + height), .019)
        for t in (0., .32, .64, 1.):
            y = y1 - .08 + (APPROACH_END - y1) * t
            z = height + LANDING_Z * t
            g.tube('track_wall_mounts', 'steel', (rail_x, y, z), (ENTRY_RIGHT, y, z), .011)
    control_z = PLATFORM_DECK_Z + PLATFORM_CONTROL_HEIGHT
    span(g, 'platform_deck', 'lift_deck', x0, x1, y0, y1, .001, PLATFORM_DECK_Z)
    span(g, 'platform_inner_back', 'lift_alloy', x1 - .045, x1 - .008, y0 + .035, y1 - .012,
         PLATFORM_DECK_Z, control_z + .051)
    span(g, 'platform_hinge_and_motor', 'lift_alloy', x1 - .044, 1.630, y0 + .061, y1 - .075, .27, .65)
    span(g, 'platform_control', 'black', x1 - .055, x1 - .042, y1 - .148, y1 - .064,
         control_z - .025, control_z + .025)
    g.tube('platform_hand_grip', 'steel', (x1 - .068, y0 + .075, .615),
           (x1 - .068, y1 - .068, .615), .016)
    for j in range(7):
        for i in range(6):
            x = x0 + .086 + .096 * i
            y = y0 + .099 + .124 * j
            span(g, 'deck_pegs', 'steel', x - .006, x + .006, y - .0035, y + .0035, .021, .0227)
    # The open boarding flap bridges the 21 mm deck edge in the lowered pose.
    x = x0 + .029
    y = y0 - .094
    # The short aluminium hinge rests on the threshold-side landing.
    g.add('boarding_flap', 'steel',
          ((x, y, -.001), (x1 - .022, y, -.001), (x1 - .022, y0, .016), (x, y0, .016),
           (x, y, .002), (x1 - .022, y, .002), (x1 - .022, y0, .021), (x, y0, .021)),
          ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))


def ground_floor_hall(g):
    stone_floor(g, ENTRY_LEFT, ENTRY_RIGHT, APPROACH_END, HALL_START + .08, LANDING_Z)
    stone_floor(g, HALL_LEFT, HALL_RIGHT, HALL_START + .08, MAIN_LIFT_Y - 1.13, LANDING_Z)
    stone_floor(g, HALL_LEFT, 1.62, MAIN_LIFT_Y - 1.13, MAIN_LIFT_Y, LANDING_Z)
    for x0, x1 in ((ENTRY_LEFT - .12, ENTRY_LEFT), (ENTRY_RIGHT, ENTRY_RIGHT + .13)):
        span(g, 'entry_wall_linings', 'plaster', x0, x1, .041, HALL_START + .08, -.13, HALL_CEILING)
    span(g, 'hall_return_wall', 'plaster', HALL_RIGHT, ENTRY_RIGHT, HALL_START, HALL_START + .08,
         LANDING_Z, HALL_CEILING)
    walls = ((HALL_LEFT - .12, HALL_LEFT, MAIN_LIFT_Y, -1),
             (HALL_RIGHT, HALL_RIGHT + .12, MAIN_LIFT_Y - 1.13, 1))
    for x0, x1, end, side in walls:
        for c, d in ((HALL_START + .08, 6.12), (7.45, end)):
            span(g, 'hall_wall', 'plaster', x0, x1, c, d, LANDING_Z, HALL_CEILING)
        span(g, 'door_opening_head', 'plaster', x0, x1, 6.12, 7.45, LANDING_Z + 2.12, HALL_CEILING)
        rear = x0 - .14 if side == -1 else x1 + .14
        span(g, 'door_recess_shadow', 'black', rear, rear + .013, 6.12, 7.45,
             LANDING_Z, LANDING_Z + 2.12)
    span(g, 'lift_lobby_wall', 'plaster', 1.62, 1.74, MAIN_LIFT_Y - 1.13, MAIN_LIFT_Y + 1.85,
         LANDING_Z, HALL_CEILING + .62)
    for x0, x1, end in ((HALL_LEFT, HALL_LEFT + .019, MAIN_LIFT_Y),
                        (HALL_RIGHT - .019, HALL_RIGHT, MAIN_LIFT_Y - 1.13)):
        span(g, 'recessed_skirting', 'skirting', x0, x1, HALL_START + .08, end, LANDING_Z, LANDING_Z + .081)
    span(g, 'corridor_ceiling', 'ceiling', ENTRY_LEFT - .12, ENTRY_RIGHT + .13, .041, HALL_START + .08,
         HALL_CEILING, HALL_CEILING + .105)
    span(g, 'corridor_ceiling', 'ceiling', HALL_LEFT - .12, HALL_RIGHT + .12, HALL_START + .08, MAIN_LIFT_Y - 1.13,
         HALL_CEILING, HALL_CEILING + .105)
    span(g, 'corridor_ceiling', 'ceiling', HALL_LEFT - .12, 1.74, MAIN_LIFT_Y - 1.13, MAIN_LIFT_Y,
         HALL_CEILING, HALL_CEILING + .105)
    # One pair of opposed dark double doors and glazed vision panels in the pictured passage.
    # Their placement within the short connecting model is approximate.
    for sign in (-1, 1):
        x = HALL_LEFT + .018 if sign == -1 else HALL_RIGHT - .018
        for y in (6.12, 7.45):
            span(g, 'black_passage_door_frame', 'black', x - .035, x + .035, y - .039, y + .039,
                 LANDING_Z, LANDING_Z + 2.12)
        span(g, 'black_passage_door_frame', 'black', x - .035, x + .035, 6.12, 7.45,
             LANDING_Z + 2.08, LANDING_Z + 2.124)
        for lo, hi in ((6.162, 6.782), (6.790, 7.409)):
            for start, end in ((lo, lo + .262), (lo + .363, hi)):
                span(g, 'black_passage_door', 'black', x - .020, x + .020, start, end,
                     LANDING_Z + .011, LANDING_Z + 2.07)
            for low, high in ((.012, .995), (1.80, 2.071)):
                span(g, 'black_passage_door', 'black', x - .020, x + .020, lo + .262, lo + .363,
                     LANDING_Z + low, LANDING_Z + high)
            span(g, 'door_vision_panel', 'glass', x - .005, x + .005, lo + .262, lo + .363,
                 LANDING_Z + .995, LANDING_Z + 1.80)
            g.tube('passage_door_pull', 'steel', (x - sign * .048, hi - .04, LANDING_Z + .96),
                   (x - sign * .048, hi - .04, LANDING_Z + 1.17), .010)
    for y in (1.18, 2.61, 4.34, 7.57, 10.62, 11.88):
        span(g, 'ceiling_light_trim', 'steel', -.34, .34, y - .129, y + .129,
             HALL_CEILING - .031, HALL_CEILING)
        span(g, 'recessed_diffuser', 'diffuser', -.319, .319, y - .109, y + .109,
             HALL_CEILING - .033, HALL_CEILING - .025)


def main_lift(g):
    x, y, z = MAIN_LIFT_X, MAIN_LIFT_Y, LANDING_Z
    lo, hi = x - MAIN_LIFT_DOOR / 2, x + MAIN_LIFT_DOOR / 2
    for edge, step in ((lo, -1), (hi, 1)):
        xa, xb = sorted((edge, edge + step * .071))
        span(g, 'main_lift_clear_jamb', 'brushed_lift_surround', xa, xb, y - .053, y + .081, z, z + 2.11)
        xa, xb = sorted((edge + step * .071, edge + step * .22))
        span(g, 'lift_wall_reveal', 'plaster', xa, xb, y, y + .079, z, z + 2.25)
    span(g, 'main_lift_head', 'brushed_lift_surround', lo - .071, hi + .071, y - .053, y + .081, z + 2.11, z + 2.184)
    span(g, 'lift_upper_wall', 'plaster', HALL_LEFT - .12, .28, y, y + .12, z + 2.184, HALL_CEILING)
    span(g, 'lift_side_reveal', 'plaster', hi + .071, .27, y, y + .12, z, z + 2.184)
    span(g, 'sill_tracks', 'steel', lo, hi, y - .088, y + .101, z - .035, z + .003)
    for offset in (-.056, -.027, .028, .059):
        span(g, 'sill_grooves', 'black', lo + .006, hi - .006, y + offset, y + offset + .006,
             z + .003, z + .0036)
    span(g, 'lift_floor', 'lift_floor', x - .5, x + .5, y + .101, y + CABIN_DEPTH, z - .093, z)
    for side in (-1, 1):
        xa, xb = sorted((x + side * CABIN_WIDTH / 2, x + side * (CABIN_WIDTH / 2 + .061)))
        span(g, 'cabin_side', 'lift_car_red', xa, xb, y, y + CABIN_DEPTH, z, z + CABIN_HEIGHT)
    span(g, 'cabin_back', 'lift_car_red', x - .56, x + .56, y + CABIN_DEPTH, y + CABIN_DEPTH + .061,
         z, z + CABIN_HEIGHT)
    span(g, 'cabin_ceiling', 'ceiling', x - .56, x + .56, y, y + CABIN_DEPTH + .061,
         z + CABIN_HEIGHT, z + CABIN_HEIGHT + .062)
    span(g, 'lift_mirror', 'mirror', x - .474, x + .474, y + CABIN_DEPTH - .013, y + CABIN_DEPTH - .001,
         z + 1.015, z + 2.02)
    g.tube('lift_rear_handrail', 'steel', (x - .44, y + 1.259, z + .893),
           (x + .44, y + 1.259, z + .893), .015)
    span(g, 'cabin_control', 'steel', x - .501, x - .482, y + .145, y + .261, z + .72, z + 1.38)
    span(g, 'lift_button_panel', 'steel', hi + .131, hi + .209, y - .025, y - .002, z + .946, z + 1.08)
    span(g, 'lift_blue_display', 'display_blue', lo + .028, lo + .101, y - .055, y - .050,
         z + 1.913, z + 1.959)
    span(g, 'cab_downlight', 'diffuser', x - .24, x + .24, y + .60, y + .86,
         z + CABIN_HEIGHT - .012, z + CABIN_HEIGHT)
    # Only the photographed start of the neighbouring stairwell is reconstructed.
    for index in range(6):
        start, top = y + index * .272, z + (index + 1) * .164
        span(g, 'lift_lobby_stair', 'tile_0', .34, 1.58, start, start + .272, z - .11, top)
        span(g, 'lift_lobby_stair_noses', 'stair_nosing', .35, 1.57, start + .002, start + .029, top, top + .002)
    span(g, 'stair_core_separator', 'plaster', .237, .338, y - .04, y + 1.86, z, HALL_CEILING + .62)
    g.tube('dark_stair_wall_rail', 'stair_rail', (1.532, y + .073, z + .94),
           (1.532, y + 1.59, z + 1.81), .024)
    span(g, 'stair_review_ceiling', 'ceiling', .237, 1.74, y, y + 1.74,
         HALL_CEILING + .55, HALL_CEILING + .66)


def ray_tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_basis @ vert.co for vert in obj.data.vertices)
        faces.extend(tuple(offset + vertex for vertex in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces, all_triangles=False)


def related(collection, *families):
    prefixes = tuple(PREFIX + family for family in families)
    chosen = [obj for obj in collection.objects if obj.name.startswith(prefixes)]
    assert chosen, families
    return chosen


def verify_fit():
    """Check the serialized meshes for real tread elevations, clear opens and route support."""
    collection = bpy.data.collections[COLLECTION]
    assert collection.get('roomSample') and collection.get('roomCode') == LABEL
    floor = ray_tree(related(
        collection, 'approach_stone', 'lower_landing', 'threshold_sill', 'black_entrance_mat',
        'five_limestone_treads', 'tile_bed', 'cream_floor_tiles', 'upper_black_mat',
        'lift_floor', 'sill_tracks', 'sill_grooves',
    ))
    scene = ray_tree(collection.objects)
    widths = []
    for family, x, y, z, expected in (
        ('entry_clear_jambs', 0., 0., 0., ENTRY_WIDTH),
        ('main_lift_clear_jamb', MAIN_LIFT_X, MAIN_LIFT_Y + .02, LANDING_Z, MAIN_LIFT_DOOR),
    ):
        jambs = ray_tree(related(collection, family))
        for height in (.23, .92, 1.61, 1.98):
            distances = [jambs.ray_cast((x, y, z + height), (side, 0., 0.), 1.)[3]
                         for side in (-1., 1.)]
            assert all(v is not None and abs(2 * v - expected) < .000025 for v in distances), family
        widths.append(round(sum(distances), 3))

    heights = []
    for step in range(TREAD_COUNT):
        y = FIRST_TREAD + (step + .47) * TREAD_RUN
        want = (step + 1) * RISER
        for x in (-.5, 0., .5):
            head_start = want + .09
            hit = floor.ray_cast((x, y, head_start), (0., 0., -1.), .18)[0]
            assert hit is not None and abs(hit.z - want) < .00003, (step, x, hit)
            assert scene.ray_cast((x, y, head_start), (0., 0., 1.), 1.89)[0] is None, (step, x)
        heights.append(round(hit.z, 3))

    cabin = ray_tree(related(collection, 'cabin_side', 'cabin_back'))
    side_distances = [cabin.ray_cast((MAIN_LIFT_X, MAIN_LIFT_Y + .49, LANDING_Z + .67),
                                    (side, 0., 0.), .75)[3] for side in (-1., 1.)]
    depth = cabin.ray_cast((MAIN_LIFT_X, MAIN_LIFT_Y, LANDING_Z + .67), (0., 1., 0.), 1.6)[3]
    assert all(v is not None and abs(v - CABIN_WIDTH / 2) < .000025 for v in side_distances)
    assert depth is not None and abs(depth - CABIN_DEPTH) < .000025

    route_probes = 0
    for start, end, expected_z, points in ((-.91, .34, 0., 13), (STAIR_END + .06, MAIN_LIFT_Y + 1.17, LANDING_Z, 66)):
        for station in range(points):
            y = start + (end - start) * station / (points - 1)
            centre = MAIN_LIFT_X * min(1., max(0., (y - 10.1) / 1.65))
            for offset in (-.29, 0., .29):
                x = centre + offset
                hit = floor.ray_cast((x, y, expected_z + .020), (0., 0., -1.), .046)[0]
                assert hit is not None and abs(hit.z - expected_z) < .015, (x, y, hit)
                assert scene.ray_cast((x, y, expected_z + .025), (0., 0., 1.), 1.96)[0] is None, (x, y)
                route_probes += 1

    deck, = related(collection, 'platform_deck')
    width = max(v.co.x for v in deck.data.vertices) - min(v.co.x for v in deck.data.vertices)
    length = max(v.co.y for v in deck.data.vertices) - min(v.co.y for v in deck.data.vertices)
    assert abs(width - PLATFORM_WIDTH) < .00003 and abs(length - PLATFORM_LENGTH) < .00003
    control, = related(collection, 'platform_control')
    centred = (min(v.co.z for v in control.data.vertices) + max(v.co.z for v in control.data.vertices)) / 2
    control_from_deck = centred - max(v.co.z for v in deck.data.vertices)
    assert abs(control_from_deck - PLATFORM_CONTROL_HEIGHT) < .00003
    lower_floor = ray_tree(related(collection, 'lower_landing', 'platform_bay_bed', 'platform_deck'))
    boarding_probes = 0
    for step in range(12):
        x = .35 + .071 * step
        y = PLATFORM_Y + .10
        support = lower_floor.ray_cast((x, y, .08), (0., 0., -1.), .081)[0]
        assert support is not None and -.00003 <= support.z < .024, (x, y, support)
        assert scene.ray_cast((x, y, .028), (0., 0., 1.), 1.96)[0] is None, (x, y)
        boarding_probes += 1

    moving_families = ('platform_', 'deck_pegs', 'boarding_flap')
    fixed = ray_tree(obj for obj in collection.objects
                     if not obj.name.startswith(tuple(PREFIX + family for family in moving_families)))
    sweep = 0
    for phase in range(11):
        t = phase / 10
        dy, dz = (PLATFORM_UPPER_Y - PLATFORM_Y) * t, (LANDING_Z - .021) * t
        for x in (PLATFORM_X + .034, PLATFORM_X + .39, PLATFORM_X + .744):
            for y in (PLATFORM_Y + .025, PLATFORM_Y + .50, PLATFORM_Y + .973):
                position = (x, y + dy, dz + .023)
                assert fixed.ray_cast(position, (0., 0., 1.), 1.83)[0] is None, position
                # At the upper stop the end of the deck meets the platform landing.
                crossing = fixed.ray_cast(position, (0., 0., -1.), .016)[0]
                assert crossing is None or crossing.z <= dz + .003, (position, crossing)
                sweep += 1
    upper_access_probes = 0
    for x in (PLATFORM_X + .049, PLATFORM_X + .39, PLATFORM_X + .718):
        for y in (APPROACH_END + .025, APPROACH_END + .095, APPROACH_END + .225):
            hit = floor.ray_cast((x, y, LANDING_Z + .027), (0., 0., -1.), .064)[0]
            assert hit is not None and abs(hit.z - LANDING_Z) < .004, (x, y, hit)
            assert scene.ray_cast((x, y, LANDING_Z + .03), (0., 0., 1.), 1.97)[0] is None, (x, y)
            upper_access_probes += 1

    tris = sum(len(face.vertices) - 2 for obj in collection.objects for face in obj.data.polygons)
    assert tris < 9000 and len(collection.objects) < 90, (tris, len(collection.objects))
    return {
        'entranceClearWidthMetres': widths[0], 'mainLiftClearWidthMetres': widths[1],
        'mainLiftCabinMetres': [round(sum(side_distances), 3), round(depth, 3)],
        'platformDeckMetres': [round(width, 3), round(length, 3)],
        'platformControlHeightMetres': round(control_from_deck, 3),
        'mainLiftFromEntryPlatformMetresApproximate': round(MAIN_LIFT_Y - (PLATFORM_Y + PLATFORM_LENGTH / 2), 2),
        'entryTreadElevationsMetres': heights, 'entryTreadSupportAndHeadroomProbes': 15,
        'walkwaySupportAndHeadroomProbes': route_probes,
        'platformClearanceSweepProbes': sweep, 'lowerPlatformBoardingProbes': boarding_probes,
        'upperPlatformLandingProbes': upper_access_probes,
        'meshObjects': len(collection.objects), 'triangles': tris, 'addedImages': 0,
    }


def protected_sardinia():
    collections = sorted((c for c in bpy.data.collections if c.name.startswith('SAR_') and c.name != COLLECTION),
                         key=lambda c: c.name)
    objects = {obj.name: obj for collection in collections for obj in collection.all_objects}
    assert 'SAR_EXTERIOR' in {coll.name for coll in collections}
    assert any('interior' in coll.name.lower() for coll in collections)
    return {
        'memberships': {c.name: sorted(c.all_objects.keys()) for c in collections},
        'objects': {name: object_fingerprint(obj) for name, obj in sorted(objects.items())},
        'materials': {mat.name: material_fingerprint(mat) for obj in objects.values()
                      if obj.type == 'MESH' for mat in obj.data.materials if mat},
    }


def gallery():
    def as_web(point):
        x, y, z = point
        return [x, z, -y]

    return [{'code': BUILDING, 'spaceId': SPACE_ID, 'name': name, 'label': heading,
             'view': {'position': as_web(eye), 'target': as_web(target), 'fov': fov}}
            for name, heading, eye, target, fov in VIEWS]


def build():
    assert sha(BASE) == BASE_SHA
    evidence = read(SOURCE)
    assert all(sha(ROOT / item['path']) == item['sha256'] for item in evidence['photos'])
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    existing = protected_sardinia()
    assert COLLECTION not in bpy.data.collections and SCENE not in bpy.data.scenes
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    scene.unit_settings.system = 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, LABEL
    geometry = RoomGeometry(collection, PREFIX)
    finishes(geometry)
    for stage in (entrance_and_treads, entry_platform, ground_floor_hall, main_lift):
        stage(geometry)
    objects = geometry.finish()
    for obj in objects:
        obj['buildingCode'], obj['floorId'], obj['study'] = BUILDING, 'G', LABEL
    views = gallery()
    space = {'code': BUILDING, 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    bpy.context.view_layer.update()
    fit = verify_fit()
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 332, 'building': BUILDING, 'roomCode': LABEL, 'level': 'G', 'scope': SCOPE,
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'existingSardinia': existing,
        'sourceHashes': {str(SOURCE.relative_to(ROOT)): sha(SOURCE)}
        | {item['path']: item['sha256'] for item in evidence['photos']},
        'sources': evidence['references'], 'limitations': evidence['limitations'],
        'registration': {'localDatum': 'Centre of street-entry threshold, +Y inward',
                         'stairDatum': 'Treads continue the five modelled levels in v298',
                         'campusPlacement': 'Independent study off the geographic campus scene'},
        'space': space, 'fit': fit, 'gallerySuggestions': views,
    })
    print('SAR_INTERIOR332_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.82, .90, 1., 1.)
    background.inputs['Strength'].default_value = .24
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.15
    lamps = (
        ((-.14, -1.95, 2.84), (.04, .83, 1.17), 185, 1.70, (.88, .94, 1.)),
        ((-.25, 1.41, 3.19), (.49, 1.08, .41), 110, 1.47, (1., .943, .856)),
        ((.20, 2.79, 3.19), (-.14, 3.32, 1.01), 82, 1.12, (1., .955, .887)),
        ((.00, 5.07, 3.18), (.23, 6.14, 1.46), 70, .97, (1., .962, .901)),
        ((.01, 8.31, 3.18), (-.16, 8.65, 1.31), 68, .96, (1., .962, .901)),
        ((.09, 11.54, 3.19), (-.28, 12.43, 1.39), 77, 1.06, (1., .970, .906)),
        ((-.44, 13.16, 2.89), (-.45, 13.28, 1.36), 32, .54, (.97, .97, 1.)),
        ((1.10, 13.66, 3.72), (1.11, 13.02, 1.31), 42, .72, (1., .958, .886)),
    )
    for index, (eye, target, energy, size, color) in enumerate(lamps):
        name = PREFIX + f'review_light_{index}'
        light = bpy.data.lights.new(name, 'AREA')
        light.energy, light.size, light.color = energy, size, color
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = eye
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()

    cam_name = PREFIX + 'review_camera'
    camera = bpy.data.objects.new(cam_name, bpy.data.cameras.new(cam_name))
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
    assert all(obj.type == 'MESH' for obj in scene.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    assert not any(image.source == 'FILE' for image in bpy.data.images)
    fit = verify_fit()
    assert fit == audit['fit']

    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    initial_images = set(bpy.data.images.keys())
    initial_campus = set(bpy.data.scenes['00_CAMPUS_COMPLETE'].objects.keys())
    assert protected_sardinia() == audit['existingSardinia']
    room = component_destination(audit, COLLECTION)
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = audit['addedObjects']
    for obj in target.objects:
        room.objects.link(obj)
    assert verify_fit() == fit
    assert {obj.name: object_fingerprint(obj) for obj in room.objects} == audit['addedFingerprints']
    assert protected_sardinia() == audit['existingSardinia']
    assert set(bpy.data.scenes['00_CAMPUS_COMPLETE'].objects.keys()) == initial_campus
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
        'existingSardiniaObjectsProtected': len(audit['existingSardinia']['objects']),
        'views': images, 'gallerySuggestions': gallery(),
    })
    print('SAR_INTERIOR332_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

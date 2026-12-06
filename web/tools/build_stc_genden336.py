"""Build the street-window work area in LSE's GenDen photographs."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_plaza_cafe335 import render_views, visible_finish
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v335-verified/LSE_campus_detailed_v335.blend'
BASE_SHA = '1fb909d653c72ae2ae983be32af0358c45dcf6453d26930faa02f2d4fd8f4c69'
DATA = ROOT / 'data/collections/stc-lane336/sources.json'
OUT = BASE.parent.parent / 'stc-genden336'
COMPONENT = OUT / 'component.blend'
COLLECTION, SCENE = 'STC_GENDEN_ROOM336', 'STC_GENDEN_ROOM336_STUDY'
PROOF_STATUS = 'passed-stc-genden-room-reopen'
PREFIX = 'GENDEN336_'
SPACE_ID, LABEL = 'stc-genden', 'GenDen共享工作区'
SCOPE = '依据LSE三张室内照重建沿窗协作区。长桌、木椅、窗边绿植与墙面图形可见，空间尺度及照片拍摄日期未获确认。'
LENGTH, WIDTH, HEIGHT = 12.4, 5.28, 2.89
WINDOWS = ((.57, 2.99), (3.55, 5.97), (6.53, 8.95), (9.51, 11.93))
TABLES = ((3.22, -1.99), (8.46, -1.99))
GLASS_OPACITY = .13
VIEWS = (
    ('stc-genden-shared-tables-interior', 'GenDen木长桌、窗带与墙面图形', (.79, -3.57, 1.63), (9.58, -1.65, 1.44), 44),
    ('stc-genden-window-bays-interior', 'GenDen落地窗、木椅与沿窗绿植', (10.82, -4.08, 1.67), (3.90, -1.29, 1.36), 41),
)


def block(g, family, finish, x0, x1, y0, y1, z0, z1):
    g.box(family, finish, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
          (x1 - x0, y1 - y0, z1 - z0))


def palette(g):
    for material in tuple(g.materials.values()):
        bpy.data.materials.remove(material)
    g.materials.clear()
    colors = {
        'wall': ((.76, .747, .712), .83), 'ceiling': ((.86, .847, .800), .82),
        'floor': ((.208, .209, .195), .89), 'mat': ((.133, .143, .140), .92),
        'frame': ((.033, .044, .047), .48), 'steel': ((.071, .077, .071), .59),
        'oak': ((.571, .335, .124), .53), 'oak_pale': ((.618, .388, .169), .55),
        'oak_warm': ((.524, .289, .102), .53), 'seat': ((.619, .420, .211), .61),
        'ruby': ((.265, .026, .028), .74), 'teal': ((.037, .339, .319), .63),
        'sky': ((.020, .381, .627), .65), 'ochre': ((.886, .358, .051), .62),
        'plant': ((.108, .245, .086), .76), 'leaf': ((.202, .351, .105), .70),
        'soil': ((.056, .039, .028), .9), 'white': ((.857, .868, .812), .5),
        'pane': ((.717, .791, .785), .15),
    }
    for key, (color, roughness) in colors.items():
        visible_finish(g, key, key, color, roughness)
    glass = g.materials['pane']
    shader = glass.node_tree.nodes['Principled BSDF']
    shader.inputs['Alpha'].default_value = GLASS_OPACITY
    shader.inputs['Transmission Weight'].default_value = .12
    glass['webOpacity'], glass['webClosedGlazing'] = GLASS_OPACITY, True
    light = g.materials['white'].node_tree.nodes['Principled BSDF']
    light.inputs['Emission Color'].default_value = (.95, .965, .90, 1)
    light.inputs['Emission Strength'].default_value = .8


def enclosure(g):
    block(g, 'floor', 'floor', 0, LENGTH, -WIDTH, .04, -.13, 0)
    block(g, 'ceiling', 'ceiling', 0, LENGTH, -WIDTH, .10, HEIGHT, HEIGHT + .12)
    block(g, 'solid_side', 'wall', 0, LENGTH, -WIDTH - .12, -WIDTH, 0, HEIGHT)
    block(g, 'feature_wall', 'wall', LENGTH, LENGTH + .13, -WIDTH, .10, 0, HEIGHT)
    # Model only the visible end and circulation gap of the photographed area.
    block(g, 'near_wall', 'wall', -.12, 0, -WIDTH, -3.85, 0, HEIGHT)
    block(g, 'near_wall', 'wall', -.12, 0, -2.33, .10, 0, HEIGHT)
    block(g, 'near_wall', 'wall', -.12, 0, -3.85, -2.33, 2.42, HEIGHT)
    for y in (-3.85, -2.33):
        block(g, 'near_opening_frame', 'frame', -.091, .018, y-.025, y+.025, .01, 2.42)
    block(g, 'near_opening_frame', 'frame', -.091, .018, -3.85, -2.33, 2.37, 2.42)
    block(g, 'skirting', 'wall', 0, LENGTH, -WIDTH, -WIDTH + .022, 0, .105)
    for x in (1.42, 3.64, 5.86, 8.08, 10.30):
        for y in (-1.62, -3.68):
            g.box('recessed_light_panel', 'white', (x, y, HEIGHT - .011), (.64, .33, .023))
    cursor = 0
    for left, right in WINDOWS:
        block(g, 'deep_window_piers', 'wall', cursor, left, -.37, .09, 0, HEIGHT)
        block(g, 'window_reveal_heads', 'wall', left, right, -.37, .09, 2.73, HEIGHT)
        block(g, 'window_reveal_sills', 'wall', left, right, -.37, .09, 0, .275)
        mid = (left + right) / 2
        for x in (left, mid, right):
            block(g, 'black_window_mullions', 'frame', x - .024, x + .024, -.022, .056, .270, 2.744)
        for z in (.291, 2.322, 2.716):
            block(g, 'black_window_transoms', 'frame', left, right, -.024, .056, z - .023, z + .023)
        for a, b in ((left + .025, mid - .025), (mid + .025, right - .025)):
            for z0, z1 in ((.316, 2.299), (2.345, 2.692)):
                block(g, 'window_glass', 'pane', a, b, .012, .023, z0, z1)
        cursor = right
    block(g, 'deep_window_piers', 'wall', cursor, LENGTH, -.37, .09, 0, HEIGHT)


def work_tables(g):
    for x, y in TABLES:
        left, right = x - 1.75, x + 1.75
        finishes = ('oak', 'oak_pale', 'oak', 'oak_warm', 'oak_pale', 'oak', 'oak_warm')
        for row, finish in enumerate(finishes):
            a = y - .623 + row * .178
            block(g, 'oiled_wood_table_' + finish, finish, left, right, a, a + .178, .718, .763)
        for end in (left + .24, right - .24):
            block(g, 'table_steel_bases', 'steel', end - .029, end + .029, y - .539, y + .539, .022, .073)
            for side in (-1, 1):
                block(g, 'table_steel_bases', 'steel', end - .029, end + .029,
                      y + side * .509 - .029, y + side * .509 + .029, .039, .718)
        for side in (-1, 1):
            for index, offset in enumerate((-1.16, 0, 1.16)):
                chair(g, x + offset, y + side * (.91 + .035 * index), side,
                      'ruby' if side == -1 and index == (2 if x < 5 else 0) else 'seat')
        g.box('notepads', 'white', (x + .72, y + .23, .774), (.21, .18, .022), .16)
        g.box('closed_laptop', 'steel', (x - .51, y - .23, .775), (.36, .24, .024), -.12)
        g.tube('table_mugs', 'white', (x + .41, y, .765), (x + .41, y, .855), .035)


def chair(g, x, y, side, finish):
    angle = 0 if side > 0 else math.pi
    g.box('chair_seat_' + finish, finish, (x, y, .466), (.454, .410, .046), angle)
    g.box('chair_back_' + finish, finish, (x, y + side * .195, .718), (.457, .032, .242), angle)
    for dx in (-.171, .171):
        for dy in (-.155, .155):
            g.tube('splayed_chair_legs', 'steel', (x + 1.16*dx, y + 1.17*dy, .02),
                   (x + dx, y + dy, .446), .012)
        g.tube('chair_back_support', 'steel', (x + dx, y + side*.16, .443),
               (x + dx, y + side*.196, .743), .011)


def window_planting(g):
    for x, width, high in ((2.99, .62, .54), (6.07, .77, .59), (8.94, .58, .56), (11.32, .54, .67)):
        block(g, 'window_planter_containers', 'teal', x - width/2, x + width/2, -.63, -.21, .015, high)
        block(g, 'plant_soil', 'soil', x - width/2 + .022, x + width/2 - .022, -.607, -.233, high, high + .008)
        for index in range(29):
            angle = index * 2.399963
            cx = x + math.cos(angle)*width*.31
            cy = -.415 + math.sin(angle)*.16
            tip = Vector((cx + math.cos(angle)*.135, cy + math.sin(angle)*.157,
                          high + .19 + (index % 7)*.046))
            base = Vector((cx, cy, high + .006))
            reach = tip - base
            side = Vector((-math.sin(angle), math.cos(angle), 0))
            center = base + reach*.50
            span = .017 + (index % 4)*.004
            bow = reach.normalized().cross(side)*.008
            points = [base, center-side*span, tip, center+side*span, center+bow]
            faces = [(0,3,2,1), (0,1,4), (1,2,4), (2,3,4), (3,0,4)]
            finish = 'plant' if index % 3 else 'leaf'
            g.add('planter_leaves_' + finish, finish, points, faces)


def wall_graphic(g):
    center_y, center_z = -2.17, 1.81
    for radius, inner, start, end, color in ((.91, .0, 0, math.tau, 'sky'),
                                              (.90, .84, -.65, 3.05, 'ochre'),
                                              (.82, .755, 2.98, 5.45, 'teal')):
        span = 36 if inner == 0 else 23
        angles = [start + (end-start)*i/span for i in range(span + (inner > 0))]
        contour = [(center_y + math.cos(a)*radius, center_z + math.sin(a)*radius) for a in angles]
        if inner:
            contour += [(center_y + math.cos(a)*inner, center_z + math.sin(a)*inner) for a in reversed(angles)]
        family = 'feature_mural_' + color
        g.prism(family, color, contour, -.022 if inner else -.014, .004)
        # Convert this locally drawn Y/Z contour to the inside face of the room end wall.
        verts, faces = g.batches[(family, color)]
        verts[:] = [(LENGTH + z, x, y) for x, y, z in verts]


def mural_lettering(collection, material):
    font = bpy.data.curves.new(PREFIX+'mural_lettering', 'FONT')
    font.body, font.size, font.align_x, font.shear = 'Yes', .81, 'CENTER', .24
    font.materials.append(material)
    obj = bpy.data.objects.new(font.name, font)
    collection.objects.link(obj)
    obj.location = (LENGTH-.029, -2.17, 1.62)
    obj.rotation_euler = Matrix(((0, -1, 0), (0, 0, 1), (-1, 0, 0))).transposed().to_euler()
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    obj.select_set(False)
    return obj


def gallery():
    def web(p):
        return [p[0], p[2], -p[1]]

    return [{'code': 'STC', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(position), 'target': web(target), 'fov': fov}}
            for name, label, position, target, fov in VIEWS]


def verify_fit():
    objects = tuple(bpy.data.collections[COLLECTION].objects)
    counts = {}
    triangles = 0
    for obj in objects:
        assert obj.type == 'MESH' and all(vec.co.z >= -.132 for vec in obj.data.vertices)
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
        counts[obj.name.removeprefix(PREFIX)] = len(obj.data.vertices)
    assert counts['window_glass'] == len(WINDOWS)*4*8
    assert counts['table_steel_bases'] == len(TABLES)*2*3*8
    chairs = (counts['chair_seat_seat'] + counts['chair_seat_ruby']) // 8
    assert chairs == 12 and counts['recessed_light_panel'] == 80 and triangles < 10000
    assert bpy.data.materials[PREFIX+'pane']['webClosedGlazing']
    return {'windowBays': len(WINDOWS), 'glassPanels': len(WINDOWS)*4, 'workTables': len(TABLES),
            'chairs': chairs, 'triangles': triangles, 'textures': 0}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    evidence = read(DATA)
    refs = evidence['references'][1:]
    assert all(sha(ROOT/ref['path']) == ref['sha256'] for ref in refs)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name, scene.unit_settings.system = SCENE, 'METRIC'
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, 'GenDen'
    geometry = RoomGeometry(collection, PREFIX)
    palette(geometry)
    enclosure(geometry)
    work_tables(geometry)
    window_planting(geometry)
    wall_graphic(geometry)
    objects = geometry.finish()
    objects.append(mural_lettering(collection, geometry.materials['ochre']))
    for obj in objects:
        obj['buildingCode'], obj['study'] = 'STC', 'GenDen'
    bpy.context.view_layer.update()
    fit, views = verify_fit(), gallery()
    space = {'code': 'STC', 'id': SPACE_ID, 'label': LABEL, 'scope': SCOPE, 'collection': COLLECTION,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name'],
             'closedGlazingMaterials': {PREFIX+'pane': GLASS_OPACITY}}
    collection['authoringRecord'] = json.dumps(space, ensure_ascii=False)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT/'audit.json', {
        'version': 336, 'building': 'STC', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {path.relative_to(ROOT).as_posix(): sha(path) for path in (Path(__file__), DATA, *(ROOT/ref['path'] for ref in refs))},
        'scope': SCOPE, 'sources': refs, 'limitations': evidence['limitations'], 'space': space,
        'fit': fit, 'gallerySuggestions': views,
    })
    print('GEN_DEN336', fit, flush=True)


def review():
    claim = read(OUT/'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == claim['componentSha256']
    assert all(sha(ROOT/path) == digest for path, digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    assert set(scene.objects.keys()) == set(claim['addedObjects'])
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in claim['addedFingerprints'].items())
    assert verify_fit() == claim['fit']
    for x in (3.2, 8.4):
        lamp = bpy.data.lights.new(f'{PREFIX}review_fill_{x}', 'AREA')
        lamp.energy, lamp.shape, lamp.size, lamp.size_y = 178, 'RECTANGLE', 3.0, 1.1
        obj = bpy.data.objects.new(lamp.name, lamp)
        scene.collection.objects.link(obj)
        obj.location = (x, -2.55, 2.80)
    images = render_views(scene, claim['gallerySuggestions'], OUT)
    write(OUT/'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': claim['componentSha256'], 'fit': claim['fit'], 'views': images,
    })
    print('GEN_DEN336_REOPENED', flush=True)


if __name__ == '__main__':
    build()

"""Reconstruct the photographed 2026 Coopers ground-floor dining corner."""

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
BASE = ROOT / 'result/blender/v316-verified/LSE_campus_detailed_v316.blend'
BASE_SHA = '2c702213f299204bea2b1342744044f59a9a69fa3f1e6b68fbb38e73e478060f'
OUT = ROOT / 'result/blender/coopers-dining317'
SOURCE = ROOT / 'data/collections/coopers-dining317/sources.json'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'COOPERS_DINING317_study'
SCENE = 'ROOM317_COOPERS'
PREFIX = 'COOPERS317_'
SPACE_ID = 'coopers-dining-2026'
LABEL = 'Coopers餐厅2026年翻修用餐区'
SCOPE = '按官方翻修后照片还原首层一角的橄榄绿护墙、白柱、暖色壁灯和座席。家具摆位、尺寸和未显示边界为照片估算。'
LEFT, REAR, HEIGHT = -3.18, 2.50, 2.80
COLUMN = (-.47, 1.36)
TABLES = [(-1.91, -1.46), (.90, -1.46), (-1.91, .40), (.90, .40), (-1.91, 2.04), (.90, 2.04)]
VIEWS = (
    ('coopers-2026-dining-interior', '橄榄绿护墙与首层用餐席',
     (2.85, -2.54, 1.60), (-.99, 1.91, 1.49), 47),
    ('coopers-2026-panelling-interior', '暖光壁灯、皮椅与石面餐桌',
     (1.89, -.82, 1.53), (-1.63, 1.46, 1.20), 49),
)
FINISHES = {
    'olive': ((.073, .091, .043), .68), 'panel': ((.066, .083, .040), .60),
    'ceiling': ((.59, .59, .53), .85), 'white': ((.73, .75, .72), .68),
    'floor': ((.181, .095, .043), .72), 'floor_light': ((.214, .118, .058), .70),
    'floor_dark': ((.145, .072, .033), .74), 'stone': ((.285, .256, .216), .41),
    'leather': ((.188, .085, .047), .58), 'taupe': ((.260, .215, .168), .86),
    'black': ((.027, .026, .023), .59), 'brass': ((.51, .283, .093), .34),
    'shade': ((.047, .066, .080), .74), 'lit': ((.97, .73, .38), .60),
    'paper': ((.59, .52, .404), .84), 'ink': ((.108, .16, .116), .89),
    'plate': ((.74, .71, .60), .33), 'linen': ((.81, .82, .78), .85),
    'glass': ((.74, .81, .83), .085),
}


def finishes(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for name, (rgb, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + name)
        material.use_nodes = True
        material.diffuse_color = (*rgb, 1)
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if name == 'brass':
            shader.inputs['Metallic'].default_value = .68
        if name == 'lit':
            shader.inputs['Emission Color'].default_value = (*rgb, 1)
            shader.inputs['Emission Strength'].default_value = 1.4
            material['webEmission'] = True
        if name == 'glass':
            shader.inputs['Transmission Weight'].default_value = .94
            material['webOpacity'], material['webClosedGlazing'] = .24, True
        geometry.materials[name] = material


def round_profile(g, family, material, x, y, levels, segments=12, angle=0, curvature=1):
    """Create a closed elliptical profile through the supplied sections."""
    c, s = math.cos(angle), math.sin(angle)
    vertices = []
    for height, radius_x, radius_y, shift in levels:
        for index in range(segments):
            direction = math.tau * index / segments
            u, v = math.cos(direction), math.sin(direction)
            dx = radius_x * math.copysign(abs(u) ** curvature, u)
            dy = radius_y * math.copysign(abs(v) ** curvature, v) + shift
            vertices.append((x + c * dx - s * dy, y + s * dx + c * dy, height))
    top = (len(levels) - 1) * segments
    faces = [tuple(reversed(range(segments))), tuple(range(top, top + segments))]
    for base in range(0, top, segments):
        for index in range(segments):
            here, following = base + index, base + (index + 1) % segments
            faces.append((here, following, following + segments, here + segments))
    g.add(family, material, vertices, faces)


def panelling(g, start, stop, fixed, axis):
    width = stop - start
    # Build only the two walls visible in the paired photographs.
    def surface(family, material, offset, z, w, h, depth, projection=0):
        if axis == 'rear':
            g.box(family, material, (offset, fixed - projection, z), (w, depth, h))
        else:
            g.box(family, material, (fixed + projection, offset, z), (depth, w, h))

    middle = (start + stop) / 2
    surface('olive_wall', 'olive', middle, HEIGHT / 2, width, HEIGHT, .15)
    for z in (.11, 1.93, 2.58):
        surface('horizontal_rails', 'panel', middle, z, width, .087, .034, .089)
    count = round(width / .75)
    for index in range(count + 1):
        value = start + index * width / count
        for low, high in ((.155, 1.885), (1.975, 2.535)):
            surface('vertical_muntins', 'panel', value, (low + high) / 2, .035, high - low, .034, .089)
    for index in range(1, count, 2):
        value = start + (index + .5) * width / count
        surface('timber_frames', 'brass', value, 1.52, .293, .386, .035, .092)
        surface('print_mats', 'paper', value, 1.52, .255, .346, .018, .116)
        surface('print_silhouettes', 'ink', value, 1.522, .147, .214, .010, .13)
        dx, dy = (value, fixed - .25) if axis == 'rear' else (fixed + .25, value)
        surface('brass_rosettes', 'brass', value, 2.30, .083, .088, .047, .092)
        a = (value, fixed - .12, 2.30) if axis == 'rear' else (fixed + .12, value, 2.30)
        g.tube('brass_lamp_arms', 'brass', a, (dx, dy, 2.35), .013)
        round_profile(g, 'charcoal_lamp_shades', 'shade', dx, dy,
                      [(2.345, .097, .097, 0), (2.499, .070, .070, 0)], 12)
        round_profile(g, 'lamp_diffusers', 'lit', dx, dy,
                      [(2.330, .084, .084, 0), (2.346, .084, .084, 0)], 12)


def shell(g):
    for row in range(30):
        x = LEFT + .102 + row * .213
        for length, y in ((1.75, -1.875), (1.75, -.122), (1.75, 1.63)):
            shift = .19 * (row % 3 - 1)
            low, high = max(y - length / 2 + shift, -2.75), min(y + length / 2 + shift, REAR)
            if high - low > .01:
                finish = ('floor', 'floor_light', 'floor', 'floor_dark')[(row * 11 + int(y * 7)) % 4]
                g.box('walnut_floorboards', finish, (x, (low + high) / 2, -.028), (.211, high - low - .002, .056))
        if row % 3 != 1:
            end = REAR if row % 3 == 0 else -2.75
            y = end + (.092 if row % 3 == 2 else -.092)
            g.box('walnut_floorboards', 'floor', (x, y, -.028), (.211, .181, .056))
    g.box('floor_substrate', 'floor_dark', (0, -.125, -.101), (6.4, 5.25, .14))
    g.box('ceiling_guessed_height', 'ceiling', (0, -.12, HEIGHT + .075), (6.4, 5.25, .15))
    panelling(g, LEFT, 3.2, REAR, 'rear')
    panelling(g, -2.75, REAR - .075, LEFT, 'left')
    round_profile(g, 'white_central_column', 'white', *COLUMN,
                  [(0, .145, .145, 0), (HEIGHT, .145, .145, 0)], 20)


def chair(g, x, y, angle, cover):
    c, s = math.cos(angle), math.sin(angle)
    def point(dx, dy, z):
        return x + c * dx - s * dy, y + s * dx + c * dy, z

    round_profile(g, 'seat_cushion', cover, x, y, [
        (.447, .225, .188, -.028), (.476, .248, .223, -.028), (.521, .234, .205, -.025),
    ], angle=angle)
    round_profile(g, 'upholstered_back', cover, x, y, [
        (.453, .219, .049, .156), (.610, .228, .062, .197),
        (.763, .277, .064, .242), (.842, .246, .060, .251),
        (.856, .215, .047, .250),
    ], angle=angle)
    for sign_x in (-1, 1):
        for sign_y in (-1, 1):
            g.tube('chair_legs', 'black', point(sign_x * .183, sign_y * .143, .466),
                   point(sign_x * .220, sign_y * .220, .003), .017)


def place_setting(g, x, y, side):
    round_profile(g, 'porcelain_plates', 'plate', x, y,
                  [(.764, .092, .092, 0), (.774, .102, .102, 0), (.778, .094, .094, 0)], 12)
    g.box('folded_napkins', 'linen', (x, y, .790), (.105, .081, .022), .13 * side)
    for dx, dy in ((.081, -.074 * side), (-.059, -.103 * side)):
        round_profile(g, 'stemware', 'glass', x + dx, y + dy, [
            (.765, .035, .035, 0), (.772, .035, .035, 0), (.781, .009, .009, 0),
            (.847, .008, .008, 0), (.862, .031, .031, 0), (.901, .042, .042, 0),
            (.952, .034, .034, 0), (.952, .032, .032, 0),
            (.902, .040, .040, 0), (.864, .029, .029, 0), (.854, .012, .012, 0),
        ], 8)


def furniture(g):
    chairs = []
    for index, (x, y) in enumerate(TABLES):
        round_profile(g, 'stone_tabletops', 'stone', x, y, [
            (.709, .652, .386, 0), (.727, .668, .398, 0), (.762, .661, .392, 0),
        ], 20, curvature=1 if index == 1 else .28)
        g.box('table_underside', 'black', (x, y, .689), (.66, .445, .043))
        for dx in (-.335, .335):
            for dy in (-.216, .216):
                g.tube('table_legs', 'black', (x + dx, y + dy, .695),
                       (x + dx * 1.10, y + dy * 1.16, .003), .023)
        sides = (-1, 1) if y < 1.9 else (-1,)
        for side in sides:
            for seat, dx in enumerate((-.302, .302)):
                x_seat, y_seat = x + dx, y + side * .571
                angle = 0 if side > 0 else math.pi
                cover = 'taupe' if (index + seat + (side > 0)) % 3 == 0 else 'leather'
                chair(g, x_seat, y_seat, angle, cover)
                place_setting(g, x + dx, y + side * .185, side)
                chairs.append((x_seat, y_seat))
    return chairs


def camera_views():
    def web(vector):
        x, y, z = vector
        return [x, z, -y]

    return [{'code': '49L', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(eye), 'target': web(target), 'fov': fov}}
            for name, label, eye, target, fov in VIEWS]


def verify_fit():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    objects = tuple(bpy.data.collections[COLLECTION].objects)
    assert set(objects) == set(scene.objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def hit(start, end, family):
        start, end = Vector(start), Vector(end)
        offset = end - start
        success, _, _, _, obj, _ = scene.ray_cast(graph, start, offset.normalized(), distance=offset.length)
        if family is None:
            assert not success, (start, end, obj)
        else:
            assert success and obj.name.startswith(tuple(PREFIX + name for name in family)), (start, end, family, obj)

    for x, y in TABLES:
        hit((x, y, .89), (x, y, .715), ('stone_tabletops',))
    for x in (-.12, .03):
        for z in (.24, .64, 1.25):
            hit((x, -2.50, z), (x, 2.29, z), None)
    hit((COLUMN[0], .90, 2.2), (*COLUMN, 2.2), ('white_central_column',))
    for x in (-2.71, -.39, 1.12, 2.75):
        hit((x, 2.24, 1.70), (x, 2.69, 1.70), ('olive_wall', 'vertical_muntins', 'timber_frames', 'print_mats'))
    for y in (-2.67, -.94, .93, 2.39):
        for x in (-2.88, -.11, 2.67):
            hit((x, y, .08), (x, y, -.135), ('floor_substrate', 'walnut_floorboards'))
    triangles = 0
    for obj in objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert triangles < 22000
    assert not any(node.type == 'TEX_IMAGE' for obj in objects for mat in obj.data.materials
                   for node in mat.node_tree.nodes)
    return {'objects': len(objects), 'triangles': triangles, 'tabletopRays': len(TABLES),
            'clearAisleRays': 6, 'floorRays': 12, 'wallRays': 4, 'addedImages': 0}


def build():
    assert sha(BASE) == BASE_SHA
    references = read(SOURCE)
    hashes = {item['path']: item['sha256'] for item in references['evidence']}
    assert all(sha(ROOT / name) == digest for name, digest in hashes.items())
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    g = RoomGeometry(collection, PREFIX)
    finishes(g)
    shell(g)
    chairs = furniture(g)
    objects = g.finish()
    for obj in objects:
        if obj.name.startswith(tuple(PREFIX + key for key in ('seat_cushion', 'upholstered_back', 'white_central_column'))):
            for polygon in obj.data.polygons:
                polygon.use_smooth = len(polygon.vertices) == 4
    proof = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    gallery = camera_views()
    space = {'code': '49L', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': gallery[0]['view'], 'gallery': gallery[0]['name']}
    write(OUT / 'audit.json', {
        'version': 317, 'building': '49L', 'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'name': COLLECTION, 'scene': SCENE, 'kind': 'independent-room'},
        'addedObjects': [obj.name for obj in objects], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {str(SOURCE.relative_to(ROOT)): sha(SOURCE), **hashes},
        'sources': references['evidence'], 'additionalSources': references['additionalSources'],
        'limitations': references['limitations'], 'space': space, 'gallerySuggestions': gallery,
        'fit': proof, 'visibleTables': len(TABLES), 'modelledChairs': len(chairs),
    })


def render_review(scene):
    world = bpy.data.worlds.new(PREFIX + 'review_world')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .085
    scene.world = world
    scene.view_settings.view_transform = 'AgX'
    for index, (position, target, power, size, color) in enumerate((
        ((.5, -2.7, 2.27), (-1.0, .4, 1.0), 255, 3.0, (1, .89, .72)),
        ((2.6, -.5, 2.55), (-.2, 1.86, .9), 122, 2.2, (1, .86, .67)),
        ((-2.8, .92, 2.2), (-2.7, .93, 1.3), 22, .15, (1, .72, .37)),
        ((-.96, 2.27, 2.2), (-.96, 2.2, 1.3), 22, .15, (1, .75, .43)),
    )):
        light = bpy.data.lights.new(PREFIX + f'review_{index}', 'AREA')
        light.energy, light.size, light.color = power, size, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 880, 630, 100
    scene.render.image_settings.file_format = 'PNG'
    results = {}
    for name, _, eye, target, fov in VIEWS:
        camera.location, camera.data.angle_y = eye, math.radians(fov)
        camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = OUT / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        results[str(path.relative_to(ROOT))] = sha(path)
    return results


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256']
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / name) == digest for name, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = bpy.data.scenes[SCENE]
    assert len(bpy.data.scenes) == 1 and set(scene.objects) == set(bpy.data.objects)
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    proof = verify_fit()
    assert proof == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': proof,
        'views': render_review(scene), 'gallerySuggestions': camera_views(),
    })


if __name__ == '__main__':
    build()

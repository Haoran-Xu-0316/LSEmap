"""Build and independently verify the photographed STC.S08 teaching room."""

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
BASE = ROOT / 'result/blender/v317-verified/LSE_campus_detailed_v317.blend'
BASE_SHA = '8ad88d34eec219d8848bee30780f89429494ef9a60d2d9636f669b58fceac707'
OUT = ROOT / 'result/blender/stc-room318'
COMPONENT = OUT / 'component.blend'
COLLECTION, SCENE, PREFIX = 'STCS08_ROOM318_study', 'ROOM318_STCS08', 'STCS08_318_'
ROOM, SPACE_ID = 'STC.S08', 'stc-s08'
LABEL = 'STC.S08地下计算机教室'
SCOPE = '依据LSE同房号平面和室内照片还原36席计算机教室、六组双面桌岛、教学白板和沿墙显示屏。现行校方名录确认房间用途，照片拍摄日期未标注，尺度和局部构造为估算。'
SOURCES = (
    ('data/collections/interiors/images/ef9e9bc461cc_STC.S08.GIF',
     'dbd2cd7221199b73a64bf75cfdfd76a09472d54904b44a3c9dcc552274eac96c',
     'https://www.lse.ac.uk/assets/roomInformation/images/STC.S08.GIF',
     'LSE Estates room layout, 36 marked places; drawing date unlabelled'),
    ('result/blender/stc-room318/stc-s08-official-room-photo.jpg',
     'd9cf5bcf30d2679cfbae874588c0161b64591c609d30bd92cc6c749742372f72',
     'https://www.lse.ac.uk/assets/roomInformation/images/photos/STC.S08.jpg',
     'LSE timetables same-room photograph, fetched 2026-12-03; capture date unknown'),
)
ROOM_CATALOGUE = 'https://www.lse.ac.uk/admin/timetables/confirmed_old/ttrooms/st_clements/1.htm'
CURRENT_USE = 'https://info.lse.ac.uk/staff/divisions/dts/services/av/teaching-room-equipment'
SCHEDULE = 'https://info.lse.ac.uk/current-students/services/assets/documents/Tuesday-19-May-2026-at-14.30-PM2.pdf#page=1'

# Coordinates traced after rotating the Estates 587×440 plan clockwise 16°.
# A 29 px single-door opening and a 19 px seat module give the same estimated scale.
SCALE, HEIGHT = .034, 2.71
OUTLINE = ((109, 243), (139, 243), (139, 228), (581, 228), (581, 404),
           (558, 404), (558, 419), (458, 419), (458, 393),
           (163, 393), (163, 368), (109, 368))
DOORS = ((2, 410, 436, 1), (3, 230, 257, 2), (3, 385, 403, 1), (11, 258, 298, 2))
ISLANDS = ((150, 335), (223, 306), (295, 305), (368, 305), (443, 304), (514, 303))
VIEWS = (
    ('stc-s08-computer-islands-interior', '双面桌岛、教学白板与沿墙屏幕',
     (-5.30, .86, 1.68), (3.05, -.46, 1.53), 49),
    ('stc-s08-teaching-wall-interior', '教师工位、桌岛与地下教室围合',
     (6.63, -.89, 1.69), (-2.65, 1.48, 1.48), 53),
)
FINISHES = {
    'ceiling': ((.75, .76, .732), .84), 'plenum': ((.68, .686, .66), .79),
    'wall': ((.67, .681, .652), .79), 'warm': ((.60, .527, .379), .82),
    'carpet': ((.127, .131, .135), .98), 'carpet_a': ((.137, .140, .144), .98),
    'carpet_b': ((.116, .120, .123), .98), 'carpet_c': ((.124, .130, .132), .98),
    'board': ((.803, .821, .799), .32), 'silver': ((.50, .521, .519), .46),
    'desk': ((.627, .607, .548), .55), 'oak': ((.640, .486, .239), .60),
    'door': ((.215, .151, .100), .61), 'charcoal': ((.048, .053, .055), .68),
    'monitor': ((.020, .026, .031), .32), 'screen': ((.030, .036, .041), .23),
    'mesh': ((.058, .065, .069), .9), 'glass': ((.836, .884, .878), .10),
    'diffuser': ((.915, .930, .890), .40),
}


def xy(x, y):
    return (x - 341) * SCALE, (y - 319) * SCALE


def deck(geometry, family, material, x0, x1, y0, y1, z0, z1):
    geometry.box(family, material, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
                 (x1 - x0, y1 - y0, z1 - z0))


def configure_materials(geometry):
    for material in geometry.materials.values():
        bpy.data.materials.remove(material)
    geometry.materials.clear()
    for key, (color, roughness) in FINISHES.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.diffuse_color = (*color, 1)
        material.use_nodes = True
        shader = material.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = material.diffuse_color
        shader.inputs['Roughness'].default_value = roughness
        if key == 'glass':
            shader.inputs['Transmission Weight'].default_value = .98
            material['webOpacity'], material['webClosedGlazing'] = .10, True
        if key == 'silver':
            shader.inputs['Metallic'].default_value = .46
        if key == 'diffuser':
            shader.inputs['Emission Color'].default_value = material.diffuse_color
            shader.inputs['Emission Strength'].default_value = 1.2
            material['webEmission'] = True
        geometry.materials[key] = material


def segment(geometry, family, material, start, end, z0, z1, thickness):
    a, b = Vector(start), Vector(end)
    direction = b - a
    normal = Vector((direction.y, -direction.x)).normalized()
    centre = (a + b) / 2 + normal * thickness / 2
    geometry.box(family, material, (*centre, (z0 + z1) / 2),
                 (direction.length, thickness, z1 - z0), math.atan2(direction.y, direction.x))


def shell(geometry):
    perimeter = [xy(*point) for point in OUTLINE]
    geometry.prism('room_floor', 'carpet', perimeter, -.125, .124)
    geometry.prism('continuous_ceiling', 'ceiling', perimeter, HEIGHT, .11)
    # Carpet colours follow the existing floor boundary at its shallow returns.
    patches = ((109, 139, 243, 368), (139, 163, 228, 368), (163, 581, 228, 393),
               (458, 558, 393, 419), (558, 581, 393, 404))
    carpet = ('carpet', 'carpet_a', 'carpet_b', 'carpet_c')
    for x0, x1, y0, y1 in patches:
        for x in range(x0, x1, 18):
            for y in range(y0, y1, 18):
                start, stop = xy(x, y), xy(min(x + 18, x1), min(y + 18, y1))
                color = carpet[(x * 5 + y * 7 + (x * y) // 8) % len(carpet)]
                deck(geometry, 'carpet_tiles_' + color, color, start[0], stop[0],
                     start[1], stop[1], -.002, 0.)
    for edge, a in enumerate(OUTLINE):
        b = OUTLINE[(edge + 1) % len(OUTLINE)]
        finish = 'warm' if edge in (0, 1, 2, 3, 4, 5, 6) else 'wall'
        family = 'warm_wall' if finish == 'warm' else 'white_wall'
        openings = [(lo, hi, leaves) for index, lo, hi, leaves in DOORS if index == edge]
        spans, previous = [], a
        for lo, hi, leaves in openings:
            if a[0] == b[0]:
                p, q = (a[0], lo), (a[0], hi)
                if a[1] > b[1]:
                    p, q = q, p
            else:
                p, q = (lo, a[1]), (hi, a[1])
            spans.append((previous, p))
            previous = q
            start, end = Vector(xy(*p)), Vector(xy(*q))
            segment(geometry, family, finish, start, end, 2.10, HEIGHT, .16)
            segment(geometry, 'door_heads', 'charcoal', start, end, 2.055, 2.10, .081)
            axis = (end - start).normalized()
            normal = Vector((axis.y, -axis.x))
            for hinge in (start, end):
                a_jamb, b_jamb = hinge - axis * .018, hinge + axis * .018
                segment(geometry, 'door_jambs', 'charcoal', a_jamb, b_jamb, .0, 2.10, .081)
            for i in range(leaves):
                step = (end - start).length / leaves
                hinge = end - axis * .023 if i else start + axis * .023
                swing = (-axis if i else axis) * .12 + normal * .993
                leaf = hinge + swing * (step - .046)
                segment(geometry, 'visible_open_door_leaves', 'door', hinge, leaf, .015, 2.052, .047)
        spans.append((previous, b))
        for start, stop in spans:
            if math.dist(start, stop) > .1:
                segment(geometry, family, finish, xy(*start), xy(*stop), 0, HEIGHT, .16)
                inset = Vector(xy(*stop)) - Vector(xy(*start))
                inward = Vector((-inset.y, inset.x)).normalized() * .022
                segment(geometry, 'skirting', 'wall', Vector(xy(*start)) + inward,
                        Vector(xy(*stop)) + inward, .0, .101, .034)


def teaching_and_ceiling(geometry):
    wall_y = xy(0, 393)[1]
    warm_y = xy(0, 228)[1]
    for lo, hi in ((257, 319), (320, 385), (386, 453)):
        x0, x1 = xy(lo, 0)[0], xy(hi, 0)[0]
        deck(geometry, 'whiteboard_frames', 'silver', x0, x1, wall_y - .048, wall_y, .81, 2.18)
        deck(geometry, 'whiteboard_panels', 'board', x0 + .024, x1 - .024,
             wall_y - .056, wall_y - .047, .835, 2.155)
        deck(geometry, 'whiteboard_trays', 'silver', x0 + .070, x1 - .070,
             wall_y - .132, wall_y - .046, .802, .832)
    for px in (492, 538):
        x = xy(px, 0)[0]
        deck(geometry, 'wall_mounted_screen_cases', 'monitor', x - .565, x + .565,
             warm_y + .045, warm_y + .097, 1.25, 1.935)
        deck(geometry, 'wall_mounted_screen_faces', 'screen', x - .536, x + .536,
             warm_y + .097, warm_y + .100, 1.28, 1.91)
    for px in (274, 346, 415, 479, 540):
        x = xy(px, 0)[0]
        for y in (xy(0, 238)[1], xy(0, 377)[1]):
            geometry.box('recessed_round_downlights', 'diffuser', (x, y, 2.467), (.09, .09, .02))
    for y0, y1 in ((228, 246), (376, 393)):
        x0, y0m = xy(140, y0)
        x1, y1m = xy(578 if y0 == 228 else 458, y1)
        deck(geometry, 'linear_bulkheads', 'plenum', x0, x1, y0m, y1m,
             2.48 if y0 == 228 else 2.49, HEIGHT)
    for px in range(159, 578, 18):
        x = xy(px, 0)[0]
        deck(geometry, 'suspended_ceiling_grid', 'plenum', x - .006, x + .006,
             xy(0, 246)[1], xy(0, 366)[1], 2.697, 2.701)
    for py in range(248, 367, 18):
        y = xy(0, py)[1]
        deck(geometry, 'suspended_ceiling_grid', 'plenum', xy(141, 0)[0], xy(579, 0)[0],
             y - .006, y + .006, 2.697, 2.701)
    for px in (182, 245, 319, 397, 475, 550):
        for py in (266, 336):
            x, y = xy(px, py)
            geometry.box('linear_ceiling_light_frames', 'charcoal', (x, y, 2.671), (1.19, .234, .064))
            geometry.box('linear_ceiling_diffusers', 'diffuser', (x, y, 2.633), (1.102, .166, .013))
    for px in (268, 427):
        x, y = xy(px, 299)
        geometry.box('ceiling_air_registers', 'wall', (x, y, 2.679), (.61, .59, .054))
        for i in range(-4, 5):
            geometry.box('air_register_slots', 'silver', (x, y + i * .045, 2.649), (.42, .010, .007))
    for px in (298, 417):
        x, y = xy(px, 301)
        geometry.tube('projector_hanger', 'silver', (x, y, 2.548), (x, y, 2.699), .02)
        geometry.box('projector_chassis', 'wall', (x, y, 2.51), (.39, .28, .088))
        geometry.tube('projector_lens', 'monitor', (x, y + .138, 2.51), (x, y + .146, 2.51), .037)


def workstation(geometry, x, y, facing):
    geometry.box('monitor_housings', 'monitor', (x, y, 1.003), (.058, .436, .274))
    geometry.box('matte_display_faces', 'screen', (x + facing * .030, y, 1.007), (.004, .408, .241))
    geometry.box('monitor_stands', 'charcoal', (x - facing * .016, y, .837), (.056, .06, .076))
    geometry.box('monitor_feet', 'charcoal', (x, y, .790), (.124, .163, .021))
    geometry.box('keyboards', 'charcoal', (x + facing * .204, y, .789), (.121, .344, .018))
    geometry.box('mice', 'charcoal', (x + facing * .187, y + facing * .235, .790), (.063, .038, .020))


def task_chair(geometry, x, y, back):
    outline = ((-.181, -.212), (.166, -.212), (.228, -.153), (.228, .155),
               (.166, .215), (-.181, .215), (-.216, .17), (-.216, -.17))
    geometry.prism('black_task_chair_seats', 'mesh', [(x + dx, y + dy) for dx, dy in outline], .430, .045)
    geometry.box('mesh_chair_backs', 'mesh', (x + back * .197, y, .741), (.049, .419, .367))
    geometry.box('chair_back_spines', 'charcoal', (x + back * .221, y, .599), (.043, .066, .364))
    geometry.tube('seat_gas_lifts', 'charcoal', (x, y, .09), (x, y, .433), .031)
    for i in range(5):
        angle = i * math.tau / 5
        ex, ey = x + .217 * math.cos(angle), y + .217 * math.sin(angle)
        geometry.box('five_star_bases', 'charcoal', ((x + ex) / 2, (y + ey) / 2, .065),
                     (.218, .034, .031), angle)
        geometry.tube('low_profile_casters', 'charcoal', (ex - .016, ey, .031), (ex + .016, ey, .031), .031)


def furniture(geometry):
    stations = []
    for px, py in ISLANDS:
        x, y = xy(px, py)
        for sign in (-1, 1):
            deck(geometry, 'double_sided_island_desktops', 'desk', *sorted((x, x + sign * .652)),
                 y - .938, y + .938, .732, .775)
            geometry.box('pale_wood_worktop_edges', 'oak', (x + sign * .652, y, .752),
                         (.022, 1.88, .045))
            for offset in (-.683, .683):
                geometry.box('panel_legs', 'charcoal', (x + sign * .343, y + offset, .366),
                             (.565, .055, .732))
            for offset in (-.622, 0., .622):
                sy, sx = y + offset, x + sign * .828
                workstation(geometry, x + sign * .192, sy, sign)
                task_chair(geometry, sx, sy, sign)
                stations.append((sx, sy, x + sign * .192, sign))
        geometry.box('acrylic_screens', 'glass', (x, y, .991), (.014, 1.795, .408))
        for offset in (-.616, .616):
            geometry.box('screen_mounts', 'silver', (x, y + offset, .807), (.054, .064, .073))
    x, y = xy(274, 367)
    geometry.box('tutor_desk', 'charcoal', (x, y, .382), (1.12, .58, .764))
    geometry.box('tutor_worktop', 'oak', (x, y, .782), (1.19, .66, .036))
    workstation(geometry, x - .16, y, -1)
    return stations


def gallery_views():
    def web(coords):
        x, y, z = coords
        return [x, z, -y]
    return [{'code': 'STC', 'spaceId': SPACE_ID, 'name': name, 'label': label,
             'view': {'position': web(camera), 'target': web(target), 'fov': fov}}
            for name, label, camera, target, fov in VIEWS]


def active_scene():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def geometry_proof(seats):
    scene = active_scene()
    objects = bpy.data.collections[COLLECTION].all_objects
    assert set(objects) == set(scene.objects) and all(obj.type == 'MESH' for obj in objects)
    graph = bpy.context.evaluated_depsgraph_get()

    def ray(start, end, family=None):
        start, end = Vector(start), Vector(end)
        offset = end - start
        hit, _, _, _, obj, _ = scene.ray_cast(graph, start, offset.normalized(), distance=offset.length)
        if family:
            assert hit and obj.name.startswith(PREFIX + family), (start, end, family, obj)
        else:
            assert not hit, (start, end, obj)

    assert len(seats) == 36
    for x, y, monitor_x, facing in seats:
        ray((x, y, .64), (x, y, .405), 'black_task_chair_seats')
        ray((monitor_x + facing * .12, y, 1.01), (monitor_x, y, 1.01), 'matte_display_faces')
        ray((monitor_x + facing * .218, y, .73), (monitor_x + facing * .218, y, .69))
        ray((x, y, .018), (x, y, -.018), 'carpet_tiles')
    # 0.90 m across the west twin-leaf opening and along the north passage.
    entrance_x = xy(109, 0)[0]
    for centre in (xy(0, 278)[1] - .45, xy(0, 278)[1], xy(0, 278)[1] + .45):
        for z in (.22, 1., 1.91):
            ray((entrance_x - .16, centre, z), (entrance_x + .90, centre, z))
    for y in (xy(0, 240)[1], xy(0, 240)[1] + .45, xy(0, 240)[1] + .90):
        for z in (.22, 1., 1.91):
            ray((xy(182, 0)[0], y, z), (xy(567, 0)[0], y, z))
    board_y = xy(0, 393)[1]
    for px in (273, 338, 417):
        x = xy(px, 0)[0]
        ray((x, board_y - .20, 1.46), (x, board_y, 1.46), 'whiteboard_panels')
        ray((x, board_y - .20, .34), (x, board_y + .10, .34), 'white_wall')
    for _, _, eye, target, _ in VIEWS:
        ray(eye, Vector(eye).lerp(Vector(target), .045))
    triangles = sum(len(face.vertices) - 2 for obj in objects for face in obj.data.polygons)
    images = {node.image.name for obj in objects for mat in obj.data.materials
              for node in mat.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image}
    assert triangles <= 20000 and not images, (triangles, images)
    return {'triangles': triangles, 'objects': len(objects), 'addedImages': 0,
            'documentedStudentPlaces': 36, 'furnitureIslands': len(ISLANDS), 'seatsPerIsland': 6,
            'chairDeskDisplayFloorRays': 144, 'entranceClearanceRays': 9, 'aisleClearanceRays': 9,
            'boardAndWallRays': 6, 'cameraNearRays': 2, 'probedPassageWidthMetres': .9}


def build():
    assert sha(BASE) == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest, _, _ in SOURCES)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = SCENE
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    collection['roomSample'], collection['roomCode'] = True, ROOM
    geometry = RoomGeometry(collection, PREFIX)
    configure_materials(geometry)
    shell(geometry)
    teaching_and_ceiling(geometry)
    seats = furniture(geometry)
    objects = geometry.finish()
    fit = geometry_proof(seats)
    views = gallery_views()
    space = {'code': 'STC', 'id': SPACE_ID, 'label': LABEL, 'collection': COLLECTION, 'scope': SCOPE,
             'interiorStudy': {'kind': 'room-sample', 'label': LABEL, 'scope': SCOPE},
             'interiorView': views[0]['view'], 'gallery': views[0]['name']}
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 318, 'building': 'STC', 'roomCode': ROOM, 'level': 'B',
        'baselinePath': str(BASE.relative_to(ROOT)), 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'destinationCollection': COLLECTION,
        'collectionSpec': {'kind': 'independent-room', 'name': COLLECTION, 'scene': SCENE},
        'addedObjects': [obj.name for obj in objects], 'changedObjects': [], 'archivedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        'sourceHashes': {path: digest for path, digest, _, _ in SOURCES},
        'sources': [{'path': path, 'sha256': digest, 'url': url, 'role': role}
                    for path, digest, url, role in SOURCES],
        'additionalSources': [ROOM_CATALOGUE, CURRENT_USE, SCHEDULE],
        'limitations': 'The 2022 catalogue refresh and 2026 room usage do not date the photo or survey the fit-out. '
                       'Local scale, ceiling height, equipment placement and door display positions are estimated. '
                       'No invented exterior windows or unverified connections to the campus model.',
        'planRegistration': {'clockwiseDegrees': 16, 'metresPerPixel': SCALE, 'outline': OUTLINE,
                             'doorSpans': DOORS, 'deskIslandCentres': ISLANDS, 'estimatedCeilingMetres': HEIGHT},
        'fit': fit, 'seats': seats, 'space': space, 'gallerySuggestions': views,
    })
    print('STCS08_ROOM_BUILT', fit, flush=True)


def render_views(scene):
    scene.world = bpy.data.worlds.new(PREFIX + 'review_world')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .23
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.30
    for i, x in enumerate((-6., -2.4, 1.1, 4.8, 7.2)):
        for j, y in enumerate((-1.18, 1.29)):
            name = PREFIX + f'review_area_{i}_{j}'
            data = bpy.data.lights.new(name, 'AREA')
            data.energy, data.size, data.color = 71, 1.35, (1., .958, .884)
            light = bpy.data.objects.new(name, data)
            scene.collection.objects.link(light)
            light.location = (x, y, 2.595)
    camera = bpy.data.objects.new(PREFIX + 'review_camera', bpy.data.cameras.new(PREFIX + 'review_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.threads_mode, scene.render.threads = 'FIXED', 4
    scene.render.resolution_x, scene.render.resolution_y = 1024, 760
    scene.render.resolution_percentage = 100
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
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(COMPONENT), load_ui=False)
    scene = active_scene()
    assert set(scene.objects) == set(bpy.data.objects) and len(bpy.data.scenes) == 1
    assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit['addedFingerprints']
    assert {mat.name: material_fingerprint(mat) for obj in scene.objects for mat in obj.data.materials} == audit['newMaterialGraphs']
    fit = geometry_proof(audit['seats'])
    assert fit == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-independent-native-room', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': fit, 'views': render_views(scene), 'gallerySuggestions': gallery_views(),
    })
    print('STCS08_ROOM_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

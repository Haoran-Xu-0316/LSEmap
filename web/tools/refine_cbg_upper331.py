"""Register CBG's upper LSE Square curtain wall to the built elevation."""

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
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cbg274 import mesh_object
from refine_cbg_lower_louvres287 import face_record, parts
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v330-verified/LSE_campus_detailed_v330.blend'
BASE_SHA = 'cb1cf827e2c804f56fd05359a1707dd44b18141cbd0aa02f232009a571449876'
OUT = ROOT / 'result/blender/cbg-upper331'
COMPONENT = OUT / 'component.blend'
REGISTRATION = ROOT / 'data/collections/cbg-upper331/registration.json'
PROOF_STATUS = 'passed-cbg-upper-facade-reopen'
COLLECTION = 'CBG_EXTERIOR'
PREFIX = 'CBG331_square_tower_'
STEP = 52.2 / 13
BAY_WIDTH = 6
LEFT = -42
OFFICE_GLASS = 'CBG204_OFFICE_metric_office_glass'
FLOOR_BEAMS = 'CBG320_east_passage_open_CBG_D_external_floor_beams'
SPANDRELS = 'CBG203_ROOF_CBG203_WING_retained_CBG202_CBG_NEXT_FACADE155_floor_edge_spandrels'
CLIP = {FLOOR_BEAMS: 'floor_beams', SPANDRELS: 'spandrels'}
PARTS = {
    OFFICE_GLASS: 'office_glass',
    'CBG203_ROOF_CBG204_OFFICE_retained_circulation_glass': 'circulation_glass',
    'CBG203_ROOF_CBG204_OFFICE_metric_front_jambs': 'jambs',
    'CBG203_ROOF_CBG204_OFFICE_metric_front_heads_sills': 'heads_sills',
    'CBG274_G4_retained_office_solid': 'opening_leaves',
    'CBG274_G4_retained_office_vents': 'vents',
    'CBG274_G4_retained_brackets': 'brackets',
    'CBG274_G4_retained_caps': 'caps',
    'CBG274_G4_retained_bolts': 'fixings',
    'CBG274_G4_retained_tie_rods': 'ties',
    'CBG287_L1_L2_courtyard_coloured_blades': 'coloured_blades',
    'CBG287_L1_L2_courtyard_pale_blades': 'pale_blades',
    'CBG287_L1_L2_courtyard_leading_strips': 'leading_strips',
}
MATERIALS = {
    'glass': 'CBG326_square_end_clear_glass',
    'frame': 'CBG_NEXT_CBG_D_charcoal_thermal_frames.003',
    'cap': 'CBG_D_silver_aluminium.001',
    'leaf': 'CBG_NEXT_CBG_NEXT_office_pale_solid_leaf.001',
    'neutral': 'CBG194_white_powdercoat.004',
    'red': 'CBG194_red_powdercoat.001',
    'orange': 'CBG194_orange_powdercoat.001',
}


class SquareFace:
    """Reproduce the accepted tower coordinate system from its first vision panel."""

    def __init__(self):
        baseline = bpy.data.objects[OFFICE_GLASS]
        a, b = (baseline.matrix_world @ baseline.data.vertices[i].co for i in (0, 4))
        assert abs((a - b).length - 1.93) < .00005
        self.along = (b - a).normalized()
        self.inward = Vector((-self.along.y, self.along.x, 0))
        self.origin = a + 41.965 * self.along + .018 * self.inward
        self.origin.z = 0
        assert (self.origin - Vector((34.78704, -64.61399, 0))).length < .0001

    def local(self, point):
        point = point - self.origin
        return Vector((point.dot(self.along), point.dot(self.inward), point.z))

    def world(self, x, depth, z):
        return self.origin + x * self.along + depth * self.inward + Vector((0, 0, z))

    def coordinates(self, obj):
        return [self.local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]


def elevations():
    data = read(REGISTRATION)['squareElevation']
    cells = {(int(level), bay): state for level, row in data['rows'].items()
             for bay, state in enumerate(row)}
    extension = data['continuation']
    cells[extension['floor'], extension['bay']] = extension['panel']
    openings = [(int(bay), level)
                for bay, levels in data['doubleHeightBottomByBay'].items() for level in levels]
    assert {(level + above, bay) for bay, level in openings for above in (0, 1)} == {
        cell for cell, state in cells.items() if state == 'V'}
    return cells, openings


def upper_facade_group(bounds, cells):
    lower, upper = bounds
    x, depth, height = (lower + upper) / 2
    if not (-42.04 <= x <= .04 and -1.45 < depth < .15 and upper.x - lower.x < 3.04):
        return False
    # Some sashes put the shared jamb exactly on a six-metre axis.
    if abs((x - LEFT) / BAY_WIDTH - round((x - LEFT) / BAY_WIDTH)) < 1e-5:
        return all((int(height / STEP), b) in cells
                   for b in {int((x - LEFT + .01) // BAY_WIDTH),
                             int((x - LEFT - .01) // BAY_WIDTH)} if 0 <= b < 7)
    return (int(height / STEP), int((x - LEFT) // BAY_WIDTH)) in cells


def bounds_of(points):
    return tuple(Vector(tuple(fn(v[axis] for v in points) for axis in range(3)))
                 for fn in (min, max))


def write_part(source, group, coords, output, facade, interval=None):
    points, faces = output
    mapping = {}
    inverse = source.matrix_world.inverted()
    for index in group['vertices']:
        point = source.data.vertices[index].co.copy()
        if interval is not None:
            lx, depth, height = coords[index]
            point = inverse @ facade.world(interval[0] if lx < interval[2] else interval[1],
                                           depth, height)
        mapping[index] = len(points)
        points.append(point)
    faces.extend(face_record(source.data, polygon, [mapping[i] for i in polygon.vertices])
                 for polygon in group['faces'])


def retained_sources(facade, cells, openings):
    sources = {}
    interruptions = {level + 1: (LEFT + bay * BAY_WIDTH + .23, LEFT + (bay + 1) * BAY_WIDTH - .23)
                     for bay, level in openings}
    for name, role in (PARTS | CLIP).items():
        source = bpy.data.objects[name]
        assert not source.hide_render and not source.modifiers and source.users_collection[:][0].name == COLLECTION
        coords = facade.coordinates(source)
        output = ([], [])
        changed = 0
        for group in parts(source.data):
            lower, upper = bounds_of([coords[i] for i in group['vertices']])
            x, depth, height = (lower + upper) / 2
            if name not in CLIP and upper_facade_group((lower, upper), cells):
                assert len(group['vertices']) == 8 and len(group['faces']) == 6, name
                changed += 1
                continue
            floor_axis = round(height / STEP)
            if (name in CLIP and floor_axis in interruptions and -.36 < depth < .02
                    and upper.x - lower.x > 5 and abs(height - floor_axis * STEP) < .61):
                left, right = interruptions[floor_axis]
                if lower.x < right and upper.x > left:
                    assert len(group['vertices']) == 8 and len(group['faces']) == 6, name
                    assert all(min(abs(coords[i].x - lower.x), abs(coords[i].x - upper.x)) < .00006
                               for i in group['vertices'])
                    for lo, hi in ((lower.x, min(left, upper.x)), (max(right, lower.x), upper.x)):
                        if hi - lo > .001:
                            write_part(source, group, coords, output, facade, (lo, hi, x))
                    changed += 1
                    continue
            write_part(source, group, coords, output, facade)
        assert changed, name
        retained = mesh_object(source, PREFIX + 'retained_' + role, *output)
        retained['sourceScope'] = 'Retained geometry outside the registered upper square elevation'
        retained['webGeometrySource'] = geometry_policy_name(source)
        sources[name] = (retained, changed)
    return sources


def construct(facade, cells, openings):
    collection = bpy.data.collections[COLLECTION]
    geometry = RoomGeometry(collection, PREFIX)
    geometry.materials.update({key: bpy.data.materials[name] for key, name in MATERIALS.items()})

    def box(role, material, x0, x1, d0, d1, z0, z1):
        geometry.box(role, material, ((x0 + x1) / 2, (d0 + d1) / 2, (z0 + z1) / 2),
                     (x1 - x0, d1 - d0, z1 - z0))

    def transom(x0, x1, z):
        box('frames', 'frame', x0, x1, -.104, .027, z - .044, z + .044)
        box('sightline_caps', 'cap', x0, x1, -.132, -.105, z - .024, z + .024)

    def jamb(x, z0, z1):
        box('frames', 'frame', x - .043, x + .043, -.102, .025, z0, z1)
        box('sightline_caps', 'cap', x - .022, x + .022, -.13, -.103, z0, z1)

    def vision(x0, x1, z0, z1, role, depth):
        vent = z1 - .54
        for a, b in ((z0, vent - .032), (vent + .032, z1)):
            box(role, 'glass', x0 + .041, x1 - .041, depth, depth + .028, a, b)
        transom(x0 + .034, x1 - .034, vent)

    for bay, floor in openings:
        left = LEFT + bay * BAY_WIDTH
        z0, z1 = floor * STEP + .20, (floor + 2) * STEP - .16
        for x in (left + .22, left + 2.0, left + 4.0, left + 5.78):
            jamb(x, z0 - .05, z1 + .05)
        for x0, x1 in zip((left + .22, left + 2, left + 4), (left + 2, left + 4, left + 5.78),
                          strict=True):
            vision(x0, x1, z0, z1, 'stair_wall_glass', -.014)
        for z in (z0, z1):
            transom(left + .22, left + 5.78, z)

    for (floor, bay), state in cells.items():
        if state == 'V':
            continue
        left = LEFT + bay * BAY_WIDTH
        z0, z1 = floor * STEP + .088, (floor + 1) * STEP - .085
        for x0 in (left, left + 3):
            vision(x0, x0 + 2., z0, z1, 'office_glass', -.016)
            box('casement_leaf', 'leaf', x0 + 2.043, x0 + 2.958, -.061, .016, z0, z1)
        for x in (left + .08, left + 2., left + 3., left + 5., left + 5.92):
            jamb(x, z0, z1)
        for z in (z0, z1):
            transom(left + .045, left + 5.955, z)

        shade_low, shade_high = z0 + .26, z1 - .19
        for z in (shade_low, shade_high):
            box('cassette_rails', 'cap', left + .23, left + 5.77, -1.171, -1.005, z - .046, z + .046)
            box('cassette_rails', 'cap', left + .23, left + 5.77, -.37, -.255, z - .039, z + .039)
            for x in (left + .294, left + 3, left + 5.706):
                box('cassette_supports', 'frame', x - .036, x + .036, -1.118, -.095,
                    z - .034, z + .034)

        for i in range(6):
            x = left + .515 + i * .994
            # The neutral leading cap and the coloured fold face different directions.
            box('fin_outer_faces', 'neutral', x - .049, x + .065, -1.157, -1.114, shade_low, shade_high)
            box('fin_outer_faces', 'neutral', x + .031, x + .064, -1.112, -.306, shade_low, shade_high)
            colour = 'orange' if (i + 2 * bay + floor) % 7 == 0 else 'red'
            fold = [(x - .137, -1.136), (x - .051, -1.136), (x - .039, -.827),
                    (x + .027, -.294), (x - .011, -.273), (x - .093, -.802)]
            geometry.prism(colour + '_fin_returns', colour, fold, shade_low + .035,
                           shade_high - shade_low - .070)

    objects = geometry.finish()
    for obj in objects:
        for vertex in obj.data.vertices:
            vertex.co = facade.world(*vertex.co)
        obj.data.update()
        obj['destinationCollection'] = COLLECTION
    return objects


def tree(objects):
    vertices, polygons, owners = [], [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        polygons.extend(tuple(offset + i for i in polygon.vertices) for polygon in obj.data.polygons)
        owners.extend([obj.name] * len(obj.data.polygons))
    return BVHTree.FromPolygons(vertices, polygons), owners


def verify_fit():
    facade = SquareFace()
    cells, openings = elevations()
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    collection = bpy.data.collections[COLLECTION]
    objects = {obj.name.removeprefix(PREFIX): obj for obj in collection.objects if obj.name.startswith(PREFIX)}
    assert len(objects) == len(PARTS | CLIP) + 10
    assert all(not obj.hide_render and obj.name in scene.objects and tuple(obj.users_collection) == (collection,)
               for obj in objects.values())
    assert all(bpy.data.objects[name].hide_render for name in PARTS | CLIP)
    assert all(not obj.hide_render for obj in collection.objects if obj.name.startswith('CBG326_square_end_'))
    visible = [obj for obj in collection.objects if obj.type == 'MESH' and not obj.hide_render]
    exterior, owners = tree(visible)
    frame, _ = tree([objects['retained_floor_beams'], objects['retained_spandrels']])
    tint = bpy.data.materials[MATERIALS['glass']]
    assert tint['webClosedGlazing'] and 0 < tint['webOpacity'] < .4
    assert len(parts(objects['stair_wall_glass'].data)) == len(openings) * 6

    def ray(index, x, z, depth=-1.52, distance=1.57):
        return index.ray_cast(facade.world(x, depth, z), facade.inward, distance)

    vision_checks = 0
    for bay, floor in openings:
        left = LEFT + bay * BAY_WIDTH
        for x in (left + 1, left + 3, left + 5):
            for z in ((floor + .4) * STEP, (floor + 1) * STEP, (floor + 1.55) * STEP):
                point, normal, index, _ = ray(exterior, x, z)
                assert point and owners[index] == objects['stair_wall_glass'].name, (bay, floor, x, z, owners[index] if point else None)
                assert abs(facade.local(point).y + .014) < .0001 and normal.dot(-facade.inward) > .999
                vision_checks += 1
        z = (floor + 1) * STEP + .09
        assert ray(frame, left + 3, z)[0] is None, (bay, floor)

    office_checks = 0
    for (floor, bay), panel in cells.items():
        if panel != 'S':
            continue
        left = LEFT + bay * BAY_WIDTH
        z = (floor + .46) * STEP
        for x, family in ((left + .515, 'fin_outer_faces'), (left + 1, 'office_glass'),
                          (left + 2.5, 'casement_leaf')):
            point, _, index, _ = ray(exterior, x, z, depth=-1.52 if family == 'fin_outer_faces' else -.19)
            assert point and owners[index] == objects[family].name, (floor, bay, family, owners[index] if point else None)
            office_checks += 1

    shade_modules = list(cells.values()).count('S')
    red = len(parts(objects['red_fin_returns'].data))
    orange = len(parts(objects['orange_fin_returns'].data))
    assert red + orange == 6 * shade_modules and red >= 5 * orange > 0
    tris = lambda selected: sum(len(p.vertices) - 2 for obj in selected for p in obj.data.polygons)
    difference = tris(objects.values()) - tris(bpy.data.objects[name] for name in PARTS | CLIP)
    assert difference <= 3200, difference
    return {'pairedStairOpenings': len(openings), 'clearPaneSightlineChecks': vision_checks,
            'officeModuleSightlineChecks': office_checks, 'officeModules': shade_modules * 2,
            'floorBandCrossingChecks': len(openings), 'redFinReturns': red, 'orangeFinReturns': orange,
            'fullWidthRegisteredFloors': [6, 7, 8, 9, 10], 'nativeSpanMetres': 42,
            'visionPaneOpacity': round(float(tint['webOpacity']), 4),
            'visionSetbackBehindFinFrontMetres': 1.143,
            'netRawTriangles': difference, 'addedImageTextures': 0,
            'linkedExteriorObjectsInCampus': len(objects)}


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def archive():
    for name in PARTS | CLIP:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)


def shot(facade):
    return facade.world(-31.4, -56.3, 31.2), facade.world(-21.8, 0, 34.1), 41


def gallery():
    facade = SquareFace()
    standard = shot(facade)
    close = (facade.world(-33.8, -30.6, 29.9), facade.world(-24.3, 0, 35.2), 39)
    views = [
        ('cbg-square-upper-glazing-shades', '广场塔楼阶梯玻璃与遮阳', standard),
        ('cbg-square-upper-stair-glazing', '双层楼梯窗与外挑遮阳近景', close),
    ]
    result = []
    for name, label, (eye, target, fov) in views:
        web_position = [eye.x, eye.z, -eye.y]
        web_target = [target.x, target.z, -target.y]
        result.append({'code': 'CBG', 'name': name, 'label': label,
                       'view': {'position': web_position, 'target': web_target, 'fov': fov}})
    return result


def build():
    assert not COMPONENT.exists()
    open_base()
    facade = SquareFace()
    cells, openings = elevations()
    registration = read(REGISTRATION)
    references = [item for item in registration['references'] if 'path' in item]
    for item in references:
        assert sha(ROOT / item['path']) == item['sha256']
    retained = retained_sources(facade, cells, openings)
    objects = [row[0] for row in retained.values()] + construct(facade, cells, openings)
    archive()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 331, 'building': 'CBG', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in objects],
        'archivedObjects': list(retained), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {}, 'addedImages': [],
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj, _ in retained.values()},
        'sourceHashes': {path.relative_to(ROOT).as_posix(): sha(path) for path in
                         [Path(__file__), REGISTRATION, *(ROOT / item['path'] for item in references)]},
        'sources': registration['references'],
        'scope': registration['face'], 'limitations': registration['limitations'],
        'sourceGroupsRetiredInTarget': {name: affected for name, (_, affected) in retained.items()},
        'gallerySuggestions': gallery(), 'fit': fit,
    })
    print('CBG331_SQUARE_TOWER_SAVED', fit, flush=True)


def render_scene():
    scene = bpy.data.scenes.new(PREFIX + 'review')
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    visible_public = bpy.data.collections.get('CBG_PUBLIC_INTERIOR_study')
    if visible_public:
        scene.collection.children.link(visible_public)
    bpy.context.window.scene = scene
    world = bpy.data.worlds.new(PREFIX + 'daylight')
    world.use_nodes = True
    background = world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.68, .75, .88, 1)
    background.inputs['Strength'].default_value = .62
    scene.world = world
    facade = SquareFace()
    eye, target, fov = shot(facade)
    camera = bpy.data.objects.new(PREFIX + 'camera', bpy.data.cameras.new(PREFIX + 'camera'))
    scene.collection.objects.link(camera)
    camera.location = eye
    camera.rotation_euler = (target - eye).to_track_quat('-Z', 'Y').to_euler()
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.angle_y = math.radians(fov)
    scene.camera = camera
    sun = bpy.data.objects.new(PREFIX + 'sun', bpy.data.lights.new(PREFIX + 'sun', 'SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy, sun.data.angle = 2.1, .10
    sun.rotation_euler = (facade.inward + .22 * facade.along + Vector((0, 0, -.88))).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.cycles.transmission_bounces = 5
    scene.render.resolution_x, scene.render.resolution_y = 1152, 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    return scene


def render(scene, phase):
    path = OUT / (phase + '-square-tower.png')
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return {path.relative_to(ROOT).as_posix(): sha(path)}


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    for name, digest in audit['sourceHashes'].items():
        assert sha(ROOT / name) == digest
    baseline = {obj.name: (object_fingerprint(obj), obj.hide_render) for obj in bpy.context.scene.objects}
    finishes = {name: material_fingerprint(bpy.data.materials[name]) for name in MATERIALS.values()}
    original_images = set(bpy.data.images.keys())
    scene = render_scene()
    views = render(scene, 'before')
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert set(available.objects) == set(audit['addedObjects'])
        incoming.objects = audit['addedObjects']
    for obj in incoming.objects:
        for slot, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    archive()
    bpy.context.view_layer.update()
    assert verify_fit() == audit['fit']
    assert original_images == set(bpy.data.images.keys())
    assert all(material_fingerprint(bpy.data.materials[name]) == value for name, value in finishes.items())
    assert all((object_fingerprint(bpy.data.objects[name]), bpy.data.objects[name].hide_render)
               == (digest, hidden or name in audit['archivedObjects'])
               for name, (digest, hidden) in baseline.items())
    views.update(render(scene, 'after'))
    write(OUT / 'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'baselineCampusObjectsChecked': len(baseline), 'materialGraphsChecked': finishes, 'views': views,
        'gallerySuggestions': audit['gallerySuggestions'],
    })


if __name__ == '__main__':
    build()

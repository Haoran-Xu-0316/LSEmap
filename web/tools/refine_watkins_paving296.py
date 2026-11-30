"""Re-lay the photographed diagonal granite courses on the retained plaza bed."""

import hashlib
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
NATIVE = ROOT / 'result/blender'
BASE = NATIVE / 'LSE_campus_detailed_v295.blend'
BASE_SHA = '44e2f63071e215ba1db938c66a3cedb436d278fddd70c8f3ca8872d304d84c06'
OUT = NATIVE / 'watkins-paving296'
COMPONENT, PLAN = OUT / 'component.blend', OUT / 'paving-plan.json'
COLLECTION = '00_SITE'
SOURCE = 'SITE194_SITE_V47_John_Watkins_Plaza'
REPLACEMENT = 'SITE296_Watkins_diagonal_granite_courses'
PLANTERS = 'SITE231_Watkins_four_concrete_tree_containers'
SOIL = 'SITE231_Watkins_four_container_soil'
SEATING = 'SITE174_John_Watkins_Plaza_picnic_seating'
STREET_PLAN = NATIVE / 'stage47/street-plan.json'
GIS = NATIVE / 'site_geometry.json'
STRATEGY = ROOT / 'data/collections/streets/raw/public_realm_strategy_2022.pdf'
PHOTO = ROOT / 'data/collections/plaza-environment231/official-strategy-existing-watkins.png'
APPROACH = ROOT / 'data/collections/campus-photo-evidence-2026/lrb-entrance-streetscape-2026-09.jpg'
STRATEGY_URL = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/2022-LSE-Public-Realm-Strategy.pdf'
APPROACH_URL = 'https://www.flickr.com/photos/199177136@N04/55587234361/'
BED_Z, EDGE_Z, TOP_Z = .04, .047, .05
JOINT, BEVEL = .006, .003
COURSE_WIDTH, LENGTHS = .60, (.90, .90, .65)
BORDER_WIDTH, TREE_OPENING = .19, .70


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def open_baseline():
    import bpy

    from integrate_exterior_round194 import update_scene

    assert sha(BASE) == BASE_SHA
    if bpy.data.filepath != str(BASE):
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    assert not bpy.data.objects[SOURCE].hide_render
    return bpy


def surface_records(obj, slots):
    """Exact coordinate/slot records with the original triangle winding."""
    return [[polygon.material_index, [list(obj.data.vertices[i].co) for i in polygon.vertices]]
            for polygon in obj.data.polygons if polygon.material_index in slots]


def capture(capture_path):
    from mathutils import Matrix
    from integrate_exterior_round194 import object_fingerprint

    bpy = open_baseline()
    source = bpy.data.objects[SOURCE]
    assert source.matrix_world == Matrix.Identity(4)
    assert not source.modifiers and not source.data.uv_layers and not source.data.has_custom_normals
    assert not any(face.use_smooth for face in source.data.polygons)
    names = [m.name for m in source.data.materials]
    retained_slots = [i for i, name in enumerate(names) if '_slab_' not in name]
    slab_slots = {int(name.split('_slab_', 1)[1].split('_', 1)[0]): i
                  for i, name in enumerate(names) if '_slab_' in name}
    assert len(retained_slots) == 3 and set(slab_slots) == set(range(5))
    assert '_grout_' in names[0] and 0 in retained_slots
    retained = surface_records(source, retained_slots)
    assert len({len(tri) for _, tri in retained}) == 1 and len(retained[0][1]) == 3
    assert max(max(p[2] for p in v) for _, v in retained) < TOP_Z + 1e-6
    count = len(source.data.polygons)
    write(capture_path, {'baselineSha256': BASE_SHA, 'sourceFingerprint': object_fingerprint(source),
                         'sourceTriangles': count, 'retained': retained, 'retainedSlots': retained_slots,
                         'slabSlots': slab_slots, 'materials': names})
    print('WATKINS296_NATIVE_CAPTURE', count, len(retained), flush=True)


def prepare(capture_path):
    from shapely import constrained_delaunay_triangles, orient_polygons, set_precision
    from shapely.affinity import rotate
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.ops import unary_union

    def triangle_faces(shape):
        return [list(tri.exterior.coords)[:-1]
                for tri in orient_polygons(constrained_delaunay_triangles(shape)).geoms
                if tri.area > 1e-7]

    native = read(capture_path)
    assert native['baselineSha256'] == BASE_SHA
    bed = unary_union([Polygon([v[:2] for v in tri]) for slot, tri in native['retained'] if slot == 0])
    border = unary_union([Polygon([v[:2] for v in tri])
                          for slot, tri in native['retained'] if slot != 0 and
                          Polygon([v[:2] for v in tri]).area > 1e-10])
    older = read(STREET_PLAN)
    archived = next(row for row in older['records'] if row['street'] == 'John Watkins Plaza')
    assert abs(bed.area - archived['area']) < .001
    trees = [row['xy'] for row in older['objects'] if row['kind'] == 'tree'
             and bed.contains(Point(row['xy']))]
    assert len(trees) == 4
    openings = unary_union([Point(tree).buffer(TREE_OPENING) for tree in trees])
    # The preserved border was cut outside the .19 m inner offset. Leave
    # another 2 mm for the Float32 interface and check against its actual faces.
    field = set_precision(bed.buffer(-BORDER_WIDTH - .002).difference(openings.buffer(.001)), .00002)
    facade_axis = archived['angle']
    angle = facade_axis + 45
    local = rotate(field, -angle, origin=(0, 0))
    xmin, ymin, xmax, ymax = local.bounds
    full, fragments = [], []
    rectangle_area = clipped_area = 0.
    pitch = sum(LENGTHS)
    for row in range(math.floor(ymin / COURSE_WIDTH), math.ceil(ymax / COURSE_WIDTH)):
        y = row * COURSE_WIDTH
        shift = (.43 * row) % pitch
        for col in range(math.floor((xmin - shift) / pitch), math.ceil((xmax - shift) / pitch)):
            x = shift + col * pitch
            for lane, length in enumerate(LENGTHS):
                limits = (x + JOINT / 2, y + JOINT / 2,
                          x + length - JOINT / 2, y + COURSE_WIDTH - JOINT / 2)
                x += length
                course = box(*limits)
                shade = (row * 73856093 ^ col * 19349663 ^ lane * 83492791) % 5
                slot = native['slabSlots'][str(shade)]
                if local.covers(course):
                    full.append([slot, *limits])
                    rectangle_area += course.area
                    continue
                cell = course.intersection(local)
                if cell.area < .008:
                    continue
                # Cut stones terminate flush against the retained edging.
                # Keep the hidden-edge boundary flat to avoid bevel slivers.
                for tri in triangle_faces(cell):
                    fragments.append([slot, [[x, y, TOP_Z] for x, y in tri]])
                clipped_area += cell.area

    world = lambda xy: rotate(Point(xy), angle, origin=(0, 0))
    plated = unary_union([rotate(box(*p), angle, origin=(0, 0)) for _, *p in full] +
                         [Polygon([world(p[:2]).coords[0] for p in tri]) for _, tri in fragments])
    assert plated.intersection(border).area < .000002, 'Stone courses overlap the retained border'
    outside_bed, inside_openings = plated.difference(bed).area, plated.intersection(openings).area
    assert outside_bed < .000002 and inside_openings < .000002, (outside_bed, inside_openings)
    assert rectangle_area + clipped_area > field.area * .965
    assert abs(plated.area - rectangle_area - clipped_area) < .0001

    route = next(row for row in read(GIS)['roads'] if row['properties'].get('name') == 'John Watkins Plaza'
                 and row['geometry']['type'] == 'LineString')
    points = route['geometry']['coordinates']
    walkway = LineString(points[2:-1])
    probes = []
    for i in range(1, math.floor(walkway.length / .5)):
        d = .5 * i
        p = walkway.interpolate(d)
        q = walkway.interpolate(d + .1)
        dx, dy = q.x - p.x, q.y - p.y
        norm = math.hypot(dx, dy)
        probes.extend([p.x - dy * offset / norm, p.y + dx * offset / norm] for offset in (-.9, -.45, 0, .45, .9))
    assert len(probes) > 250 and all(bed.covers(Point(p)) for p in probes)

    write(PLAN, {key: native[key] for key in (
        'baselineSha256', 'sourceFingerprint', 'sourceTriangles', 'retainedSlots', 'slabSlots', 'materials')} |
        {'retainedTriangles': len(native['retained']), 'sourceAxisDeg': facade_axis,
         'courseAxisDeg': angle, 'rectangles': full, 'fragments': fragments,
         'fieldAreaM2': round(field.area, 5), 'stoneAreaM2': round(plated.area, 5),
         'bedAreaM2': round(bed.area, 5), 'treeOpenings': trees, 'walkwayProbes': probes,
         'sourceHashes': {str(p.relative_to(ROOT)): sha(p) for p in
                          (STRATEGY, PHOTO, APPROACH, STREET_PLAN, GIS)}})
    print('WATKINS296_PLAN', len(full), len(fragments), len(probes), round(plated.area, 3), flush=True)


def create_mesh(source, plan):
    import bpy

    mesh = bpy.data.meshes.new(REPLACEMENT)
    points, faces, slots = [], [], []

    def add(vertices, face_indices, slot):
        start = len(points)
        points.extend(vertices)
        faces.extend(tuple(start + i for i in face) for face in face_indices)
        slots.extend([slot] * len(face_indices))

    for slot, triangle in surface_records(source, plan['retainedSlots']):
        add(triangle, ((0, 1, 2),), slot)
    angle = math.radians(plan['courseAxisDeg'])
    c, s = math.cos(angle), math.sin(angle)

    def point(x, y, z):
        return (x * c - y * s, x * s + y * c, z)

    ring_faces = ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    for slot, x0, y0, x1, y1 in plan['rectangles']:
        loops = []
        for inset, z in ((0, EDGE_Z), (BEVEL, TOP_Z)):
            a, b, d, e = x0 + inset, y0 + inset, x1 - inset, y1 - inset
            loops.extend(point(x, y, z) for x, y in ((a, b), (d, b), (d, e), (a, e)))
        add(loops, ring_faces, slot)
    for slot, triangle in plan['fragments']:
        add([point(*p) for p in triangle], ((0, 1, 2),), slot)

    mesh.from_pydata(points, [], faces)
    for name in plan['materials']:
        mesh.materials.append(bpy.data.materials[name])
    for polygon, slot in zip(mesh.polygons, slots, strict=True):
        polygon.material_index = slot
    mesh.update()
    return mesh


def verify_fit():
    import bpy
    from mathutils import Vector
    from integrate_exterior_round194 import object_fingerprint
    from refine_public_realm174 import ACROSS, ALONG, CENTRES
    from refine_sheffield_lamp292 import tree_for_object

    plan = read(PLAN)
    source, result = bpy.data.objects[SOURCE], bpy.data.objects[REPLACEMENT]
    assert object_fingerprint(source) == plan['sourceFingerprint']
    retained = surface_records(result, plan['retainedSlots'])
    assert retained == surface_records(source, plan['retainedSlots'])
    assert len(retained) == plan['retainedTriangles']
    assert [m.name for m in result.data.materials] == plan['materials']
    assert all(p.area > 1e-8 and p.normal.z > .20 for p in list(result.data.polygons)[len(retained):])

    downward = Vector((0, 0, -1))
    original_tree, result_tree = map(tree_for_object, (source, result))
    slate_slots = set(plan['slabSlots'].values())

    def height(tree, x, y):
        hit = tree.ray_cast(Vector((x, y, .12)), downward, .10)[0]
        assert hit is not None
        return hit.z

    deviations = [abs(height(result_tree, *p) - height(original_tree, *p)) for p in plan['walkwayProbes']]
    assert max(deviations) <= TOP_Z - BED_Z + .000002
    tree_rays = 0
    for x, y in plan['treeOpenings']:
        for i in range(16):
            azimuth = math.tau * i / 16
            station = (x + .68 * math.cos(azimuth), y + .68 * math.sin(azimuth))
            assert abs(height(result_tree, *station) - BED_Z) < .000002
            tree_rays += 1
    # Broad leg pads still touch the same raised slab level. Sample the nine
    # points used in the accepted furniture placement, including its corners.
    feet = 0
    for xy in CENTRES:
        for u in (-.65, .65):
            for v in (-.66, .66):
                foot = Vector((*xy, 0)) + u * ALONG + v * ACROSS
                sample = [foot + dx * ALONG + dy * ACROSS
                          for dx in (-.05, 0, .05) for dy in (-.04, 0, .04)]
                before = max(height(original_tree, p.x, p.y) for p in sample)
                after = max(height(result_tree, p.x, p.y) for p in sample)
                assert abs(before - after) < .0003, (xy, before, after)
                feet += 1
    # Test the actual long edge of each rectangular slab against the registered
    # direction and the expected two module lengths.
    count = len(retained)
    relative_angles = []
    for index, (_, x0, _, x1, _) in enumerate(plan['rectangles']):
        slab = result.data.polygons[count + index * 5]
        assert slab.material_index in slate_slots and len(slab.vertices) == 4
        a, b = (result.data.vertices[i].co for i in slab.vertices[:2])
        azimuth = math.degrees(math.atan2(b.y-a.y, b.x-a.x))
        relative_angles.append(abs(azimuth - plan['courseAxisDeg']))
        assert abs((b-a).length - (x1-x0 - 2 * BEVEL)) < .000015
    assert max(relative_angles) < .0015
    result.data.calc_loop_triangles()
    triangle_count = len(result.data.loop_triangles)
    assert triangle_count < plan['sourceTriangles']
    return {'retainedBedAndEdgeTriangles': len(retained), 'originalTriangles': plan['sourceTriangles'],
            'replacementTriangles': triangle_count, 'triangleReduction': plan['sourceTriangles'] - triangle_count,
            'fullSlabs': len(plan['rectangles']), 'clippedCourseTriangles': len(plan['fragments']),
            'slabRotationFromBuildingDeg': 45, 'walkwaySupportProbes': len(deviations),
            'retainedWalkwayWidthAtProbesM': 1.8, 'maxWalkwaySurfaceChangeM': round(max(deviations), 5),
            'treeBedProbes': tree_rays, 'unchangedTableFeetSupports': feet,
            'plazaBedAreaM2': plan['bedAreaM2'], 'diagonalGraniteAreaM2': plan['stoneAreaM2'],
            'newMaterials': 0, 'newImageTextures': 0}


def build():
    from integrate_exterior_round194 import object_fingerprint

    bpy = open_baseline()
    plan = read(PLAN)
    assert plan['baselineSha256'] == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest in plan['sourceHashes'].items())
    source = bpy.data.objects[SOURCE]
    assert object_fingerprint(source) == plan['sourceFingerprint'] and REPLACEMENT not in bpy.data.objects
    assert not COMPONENT.exists()
    old_materials, old_images = set(bpy.data.materials.keys()), set(bpy.data.images.keys())
    pinned = {name: object_fingerprint(bpy.data.objects[name]) for name in (PLANTERS, SOIL, SEATING)}
    obj = bpy.data.objects.new(REPLACEMENT, create_mesh(source, plan))
    obj['originalObject'] = SOURCE
    obj['destinationCollection'] = COLLECTION
    obj['webGeometrySource'] = source['webGeometrySource']
    obj['scope'] = '45-degree mixed-size granite courses on the original Watkins Plaza grout bed and stone border.'
    bpy.data.collections[COLLECTION].objects.link(obj)
    bpy.context.view_layer.update()
    fit = verify_fit()
    assert set(bpy.data.materials.keys()) == old_materials and set(bpy.data.images.keys()) == old_images
    assert all(object_fingerprint(bpy.data.objects[name]) == fingerprint for name, fingerprint in pinned.items())
    bpy.data.libraries.write(str(COMPONENT), {obj}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {'building': 'SITE', 'baselineSha256': BASE_SHA, 'destinationCollection': COLLECTION,
          'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
          'sourceHashes': plan['sourceHashes'] | {str(PLAN.relative_to(ROOT)): sha(PLAN)},
          'addedObjects': [obj.name], 'archivedObjects': [SOURCE], 'changedObjects': [],
          'addedFingerprints': {obj.name: object_fingerprint(obj)},
          'replacementMaterialBindings': {obj.name: plan['materials']}, 'newMaterialGraphs': {},
          'webGeometrySources': {obj.name: obj['webGeometrySource']}, 'fit': fit,
          'protectedFurnitureFingerprints': pinned,
          'sources': [{'url': STRATEGY_URL, 'printedPages': '100–101',
                       'supports': 'Existing rectangular granite in large and medium sizes at 45 degrees to the building.'},
                      {'url': APPROACH_URL, 'captured': '2026-09',
                       'supports': 'Street/plaza junction context in use; foreground partly occluded by the parade.'}],
          'scope': obj['scope'],
          'limitations': 'The historic published audit gives the angle and mixed sizes. The .90 and .65 metre lengths, .60 metre course width and stagger phase are geometric estimates. The 2026 photo corroborates the stone forecourt but does not establish its full laying pattern. All source borders, tree openings, grout heights, paving extents and retained furniture stay fixed.'})
    print('WATKINS296_COMPONENT', fit, flush=True)


def review():
    from mathutils import Vector
    from integrate_exterior_round194 import object_fingerprint, set_layer_hidden

    bpy = open_baseline()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    before_materials = set(bpy.data.materials.keys())
    before_images = set(bpy.data.images.keys())
    review_scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    review_scene.render.engine = 'BLENDER_EEVEE'
    review_scene.render.image_settings.file_format = 'PNG'
    review_scene.render.resolution_x, review_scene.render.resolution_y = 980, 735
    review_scene.render.resolution_percentage = 100
    camera_data = bpy.data.cameras.new('Watkins296 matched view')
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    review_scene.collection.objects.link(camera)
    review_scene.camera = camera
    camera_data.sensor_fit = 'VERTICAL'
    camera_data.lens = camera_data.sensor_height / (2 * math.tan(math.radians(55) / 2))
    camera.location = (19, 14, 5.3)
    target = Vector((38, -1, .25))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()

    def render(phase):
        path = OUT / f'{phase}-watkins-paving.png'
        review_scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=review_scene.name)
        return str(path.relative_to(ROOT)), sha(path)

    before = render('before')
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, chosen):
        assert REPLACEMENT in available.objects
        chosen.objects = [REPLACEMENT]
    obj = chosen.objects[0]
    for i, material in enumerate(audit['replacementMaterialBindings'][obj.name]):
        obj.data.materials[i] = bpy.data.materials[material]
    # Duplicate imported references have no users after rebinding the exact
    # material identities already present in the v295 campus.
    imports = set(bpy.data.materials.keys()) - before_materials
    for name in imports:
        material = bpy.data.materials[name]
        assert material.users == 0
        bpy.data.materials.remove(material)
    bpy.data.collections[COLLECTION].objects.link(obj)
    source = bpy.data.objects[SOURCE]
    source.hide_render = True
    set_layer_hidden(source, True)
    bpy.context.view_layer.update()
    assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    assert all(object_fingerprint(bpy.data.objects[name]) == fingerprint
               for name, fingerprint in audit['protectedFurnitureFingerprints'].items())
    assert set(bpy.data.images.keys()) == before_images
    assert verify_fit() == audit['fit']
    after = render('after')
    write(OUT / 'fresh-process-verification.json', {'status': 'passed-watkins-diagonal-paving',
          'freshBlenderProcess': True, 'baselineSha256': BASE_SHA, 'componentSha256': sha(COMPONENT),
          'fit': audit['fit'], 'views': dict((before, after)),
          'renderScope': 'Matched full-campus EEVEE views from the Portugal Street end of John Watkins Plaza.'})
    assert sha(BASE) == BASE_SHA

"""Close the building-line gap between the two retained Portugal Street surfaces."""
from collections import Counter
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'result/blender/lakatos-paving334'
COMPONENT = OUT / 'component.blend'
PLAN = OUT / 'paving-plan.json'
COLLECTION = '00_SITE'
PROOF_STATUS = 'passed-lakatos-paving-reopen'
JOIN = 'SITE334_Lakatos_Portugal_Street_yorkstone'
NEIGHBOURS = ('SITE296_Watkins_diagonal_granite_courses', 'SITE299_Portsmouth_paving_at_OCS_inlet')
STONE = ('SITE_V47_yorkstone_3.001', 'SITE_V47_yorkstone_4.001', 'SITE_V47_edge_1.001')
EXTENT = (.067, .016, 8.322, 2.15)


def extract_constraints():
    """Read the actual exposed stone triangles in facade coordinates."""
    import bpy
    from refine_lakatos_frontages334 import BASE, Facade, update_scene

    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    facade = Facade(0)
    u0, d0, u1, d1 = EXTENT
    result = {}
    for name in NEIGHBOURS:
        obj = bpy.data.objects[name]
        vertices = [facade.local(obj.matrix_world @ v.co) for v in obj.data.vertices]
        obj.data.calc_loop_triangles()
        faces = []
        for face in obj.data.loop_triangles:
            pts = [vertices[i] for i in face.vertices]
            xs, ys, zs = zip(*pts, strict=True)
            if min(xs) > u1+.04 or max(xs) < u0-.04 or min(ys) > d1+.04 or max(ys) < d0-.04:
                continue
            if min(zs) < .03 or max(zs) > .07:
                continue
            (a, b), (c, d), (e, f) = zip(xs, ys, strict=True)
            if abs((c-a)*(f-b) - (d-b)*(e-a)) > 1e-7:
                faces.append([[round(x, 7), round(y, 7)] for x, y in zip(xs, ys, strict=True)])
        result[name] = faces
    return result


def plan_paving(constraints):
    """Clip courses to the surveyed surfaces and retain narrow bedding joints."""
    from shapely import Polygon, box, constrained_delaunay_triangles, orient_polygons, union_all

    assert set(constraints) == set(NEIGHBOURS)
    bounds = box(*EXTENT)
    stone_faces = [Polygon(xy).intersection(bounds.buffer(.035))
                   for faces in constraints.values() for xy in faces]
    actual_stone = union_all(stone_faces, grid_size=.00001)
    # Bridge only the existing joints before determining the edge of the paving.
    existing = actual_stone.buffer(.012, join_style=2).buffer(-.010, join_style=2)
    edge = existing.simplify(.002).buffer(.003, join_style=2)
    footprint = bounds.difference(edge.union(actual_stone))
    assert footprint.is_valid and 5.5 < footprint.area < 9.0, footprint.area
    assert footprint.intersection(actual_stone).area < 1e-7

    flags = []
    u0, d0, u1, d1 = EXTENT
    for row in range(math.ceil((d1-d0)/.31)):
        y = d0 + row*.31
        for column in range(-1, math.ceil((u1-u0)/.49)+1):
            x = u0 + (column + .5*(row%2))*.49
            flag = footprint.intersection(box(x+.004, y+.004, x+.486, y+.306))
            if flag.area < .00055:
                continue
            finish = int((column+row*7)%11 in (0, 3, 6, 9))
            flags.append((flag, finish))
    grout = footprint.difference(union_all([flag for flag, _ in flags]))
    xy_to_index, vertices, faces = {}, [], []
    for shape, material in (*flags, (grout, 2)):
        triangles = constrained_delaunay_triangles(shape)
        for triangle in orient_polygons(triangles).geoms:
            if triangle.area < 1e-9:
                continue
            ring = []
            for x, y in list(triangle.exterior.coords)[:3]:
                z = .050 + .003*max(0, 1-y/.32) - (.004 if material == 2 else 0)
                vertex = (round(x, 6), round(y, 6), round(z, 6))
                if vertex not in xy_to_index:
                    xy_to_index[vertex] = len(vertices)
                    vertices.append(vertex)
                ring.append(xy_to_index[vertex])
            if len(set(ring)) == 3:
                faces.append(ring + [material])
    assert 50 < len(faces) < 1600
    return {'vertices': vertices, 'faces': faces, 'stones': len(flags),
            'areaSquareMetres': round(footprint.area, 4),
            'retainedStoneOverlapSquareMetres': round(footprint.intersection(actual_stone).area, 8)}


def make_mesh(plan):
    import bpy
    from refine_lakatos_frontages334 import Facade

    facade = Facade(0)
    vertices = [facade.point(*point) for point in plan['vertices']]
    mesh = bpy.data.meshes.new(JOIN)
    mesh.from_pydata(vertices, [], [row[:3] for row in plan['faces']])
    for name in STONE:
        mesh.materials.append(bpy.data.materials[name])
    mesh.update()
    for polygon, row in zip(mesh.polygons, plan['faces'], strict=True):
        polygon.material_index = row[3]
        assert polygon.normal.z > .995
    uv = mesh.uv_layers.new(name='PlanarWorldXY')
    for loop in mesh.loops:
        uv.data[loop.index].uv = vertices[loop.vertex_index].xy
    obj = bpy.data.objects.new(JOIN, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def verify_fit():
    import bpy
    from refine_lakatos_frontages334 import Facade, read, surface_tree

    plan = read(PLAN)
    facade = Facade(0)
    patch = bpy.data.objects[JOIN]
    assert tuple(patch.data.materials.keys()) == STONE
    material_counts = Counter(face.material_index for face in patch.data.polygons)
    assert material_counts == Counter(row[3] for row in plan['faces'])
    for loop in patch.data.loops:
        assert (patch.data.uv_layers.active.data[loop.index].uv -
                patch.data.vertices[loop.vertex_index].co.xy).length < 1e-6
    patch_tree, _ = surface_tree([patch])
    old_tree, _ = surface_tree([bpy.data.objects[name] for name in NEIGHBOURS])
    tests = added = 0
    low, high = 1., 0.
    for i in range(36):
        x = .145 + i*.227
        for depth in (.047, .130, .227, .357, .534, .738, .938, 1.148, 1.369, 1.587, 1.786, 2.017):
            origin = facade.point(x, depth, .16)
            hit, _, _, _ = patch_tree.ray_cast(origin, (0, 0, -1), .14)
            retained, _, _, _ = old_tree.ray_cast(origin, (0, 0, -1), .14)
            assert hit is None or retained is None or abs(hit.z-retained.z) > .0028, (x, depth)
            if hit is None and retained is None:
                # Small construction joints at the perimeter may miss both triangle sets.
                continue
            height = max(point.z for point in (hit, retained) if point is not None)
            low, high = min(low, height), max(high, height)
            tests += 1
            added += hit is not None
    assert tests >= 426 and added > 165, (tests, added)
    assert .038 < low <= .046 and .052 <= high < .054, (low, high)
    return {'profiles': 36, 'pavementSurfaceProbes': tests, 'restoredSurfaceProbes': added,
            'footwayAreaSquareMetres': plan['areaSquareMetres'], 'flagstones': plan['stones'],
            'retainedStoneOverlapSquareMetres': plan['retainedStoneOverlapSquareMetres'],
            'newTriangles': len(patch.data.polygons), 'heightRangeMetres': [round(low, 5), round(high, 5)],
            'newTextures': 0}


def build():
    import bpy
    from refine_lakatos_frontages334 import BASE, BASE_SHA, DATA, SITE, material_fingerprint, object_fingerprint, read, sha, update_scene, write

    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    patch = make_mesh(read(PLAN))
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), {patch}, fake_user=True, compress=True)
    evidence = read(DATA)
    write(OUT/'audit.json', {
        'version': 334, 'building': 'SITE', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [JOIN], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {JOIN: object_fingerprint(patch)}, 'newMaterialGraphs': {},
        'replacementMaterialBindings': {JOIN: list(STONE)},
        'reusedMaterialGraphs': {name: material_fingerprint(bpy.data.materials[name]) for name in STONE},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in
                         [Path(__file__), PLAN, DATA, SITE,
                          *(ROOT/ref['path'] for ref in evidence['references'] if 'path' in ref)]},
        'sources': evidence['references'][:2],
        'limitations': ['The added stone edge ties into the registered scene surface. Course spacing and elevations are estimated.'],
        'scope': 'Close the photographed paved gap at the Lakatos building line between two retained Portugal Street stone surfaces.',
        'fit': fit, 'gallerySuggestions': [],
    })
    print('LAKATOS334_PAVING_BUILT', fit, flush=True)


def review():
    import bpy
    from refine_lakatos_frontages334 import BASE, BASE_SHA, COMPONENT as LAKATOS, OUT as LAKATOS_OUT, object_fingerprint, read, sha, update_scene, write
    audit, frontage = read(OUT/'audit.json'), read(LAKATOS_OUT/'audit.json')
    assert sha(COMPONENT) == audit['componentSha256'] and sha(LAKATOS) == frontage['componentSha256']
    assert sha(BASE) == BASE_SHA and all(sha(ROOT/path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    surfaces = {name: object_fingerprint(bpy.data.objects[name]) for name in NEIGHBOURS}
    with bpy.data.libraries.load(str(LAKATOS)) as (available, incoming):
        assert set(available.objects) == set(frontage['addedObjects'])
        incoming.objects = frontage['addedObjects']
    for obj in incoming.objects:
        for i, name in enumerate(frontage['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        bpy.data.collections['LAK_EXTERIOR'].objects.link(obj)
    for name in frontage['archivedObjects']:
        bpy.data.objects[name].hide_render = True
    with bpy.data.libraries.load(str(COMPONENT)) as (available, incoming):
        assert available.objects == [JOIN]
        incoming.objects = [JOIN]
    patch, = incoming.objects
    for i, name in enumerate(STONE):
        patch.data.materials[i] = bpy.data.materials[name]
    bpy.data.collections[COLLECTION].objects.link(patch)
    assert verify_fit() == audit['fit']
    assert object_fingerprint(patch) == audit['addedFingerprints'][JOIN]
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in surfaces.items())
    views = render_paving(patch)
    write(OUT/'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views,
    })
    print('LAKATOS334_PAVING_REOPENED', flush=True)


def render_paving(patch):
    import bpy
    from mathutils import Vector
    from refine_lakatos_frontages334 import Facade, sha

    facade = Facade(0)
    centre = facade.point(4., .6, .65)
    scene = bpy.data.scenes.new('SITE334_paving_review')
    for obj in bpy.data.scenes['00_CAMPUS_COMPLETE'].objects:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        bounds = [facade.local(obj.matrix_world @ Vector(v)) for v in obj.bound_box]
        if all(min(p[i] for p in bounds) < upper and max(p[i] for p in bounds) > lower
               for i, lower, upper in ((0, -9, 14), (1, -1.6, 5.2), (2, -.2, 11))):
            scene.collection.objects.link(obj)
    scene.world = bpy.data.worlds.new('SITE334_daylight')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes['Background']
    bg.inputs[0].default_value, bg.inputs[1].default_value = (.75,.83,.95,1), .73
    sun = bpy.data.objects.new('SITE334_sun', bpy.data.lights.new('SITE334_sun', 'SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy, sun.data.angle = 1.7, .20
    sun.rotation_euler = Vector((.31,-.65,-.77)).to_track_quat('-Z','Y').to_euler()
    camera = bpy.data.objects.new('SITE334_camera', bpy.data.cameras.new('SITE334_camera'))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.sensor_fit = camera, 'VERTICAL'
    camera.location = facade.point(.35, 4.6, 2.25)
    camera.rotation_euler = (centre-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.angle_y = math.radians(52)
    bpy.context.window.scene = scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x, scene.render.resolution_y = 1060, 760
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    views = {}
    for filename, hide in (('before-portugal-footway.png', True), ('portugal-footway.png', False)):
        patch.hide_render = hide
        path = OUT/filename
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views

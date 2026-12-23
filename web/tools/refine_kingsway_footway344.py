"""Register the 61 Aldwych footway to the existing-condition drawing and tree inventory."""

import json
from math import cos, hypot, radians, sin, sqrt, tau
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v343-verified/LSE_campus_detailed_v343.blend'
BASE_SHA = 'b7ef748ade10be344d53c17e1ae8f4bb58694094b9a11b066accfd40621211d8'
BASE_PROOF = BASE.parent / 'stage343'
NATIVE = BASE.parent.with_name('v344-verified')
OUTPUT = NATIVE / 'stage344'
DESTINATION = NATIVE / 'LSE_campus_detailed_v344.blend'
EVIDENCE = ROOT / 'data/collections/kingsway-footway344/sources.json'
CPU = Path('/opt/anaconda3/envs/MachineLearning/bin/python')
ROAD = 'SITE343_Continuous_Kingsway_carriageway'
TRUNKS = '03_PUBLIC_REALM_Plane_tree_trunk'
CROWNS = 'SITE232_Campus_crowns_outside_selected_LIF_trees'
ROAD_REPLACEMENT = 'SITE344_Kingsway_asphalt_at_registered_kerb'
PAVEMENT = 'SITE344_61_Aldwych_flagstones_and_kerb'
TREES = 'SITE344_Kingsway_plane_trunks'
CANOPY = 'SITE344_Kingsway_plane_crowns'
RETAINED_TRUNKS = 'SITE344_Plane_trunks_outside_rebuilt_frontage'
RETAINED_CROWNS = 'SITE344_Plane_crowns_outside_rebuilt_frontage'
CURB_HEIGHT = .079
ROAD_LEVEL = .024
NORTH, SOUTH = -6., 44.5
PAVING_MATERIALS = tuple(f'SITE322_Clement_{role}' for role in (
    'slab_0', 'slab_1', 'slab_2', 'slab_3', 'joint', 'kerb', 'aggregate', 'cover'))
CANOPY_MATERIALS = tuple(f'SITE232_LIF_opaque_foliage_{i}' for i in range(4))


def native_xy(longitude, latitude):
    """Use the same WGS84 local tangent plane as prepare_site.py."""
    base_lon, base_lat = map(radians, (-.1167, 51.5146))

    def ecef(lon, lat):
        eccentricity = .00669437999014
        n = 6378137. / sqrt(1 - eccentricity * sin(lat) ** 2)
        return n * cos(lat) * cos(lon), n * cos(lat) * sin(lon), n * (1 - eccentricity) * sin(lat)

    point = ecef(radians(longitude), radians(latitude))
    x, y, z = (a - b for a, b in zip(point, ecef(base_lon, base_lat), strict=True))
    return (-sin(base_lon) * x + cos(base_lon) * y,
            -sin(base_lat) * (cos(base_lon) * x + sin(base_lon) * y) + cos(base_lat) * z)


def study_geometry(record):
    import numpy as np
    import pdfplumber
    from shapely import constrained_delaunay_triangles, get_parts, orient_polygons
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.ops import unary_union

    evidence = json.loads(EVIDENCE.read_text())
    first, last = map(np.array, record['frontage'])
    length = np.linalg.norm(last - first)
    along = (last - first) / length
    outward = np.array([along[1], -along[0]])
    pdf_first, pdf_last = map(np.array, evidence['pdfFrontageEndpoints'])
    pdf_length = np.linalg.norm(pdf_last - pdf_first)
    pdf_axis = (pdf_last - pdf_first) / pdf_length
    pdf_out = np.array([-pdf_axis[1], pdf_axis[0]])
    scale = length / pdf_length
    sheet = next(reference['file'] for reference in evidence['references'] if reference['file'].endswith('site_plan.pdf'))
    with pdfplumber.open(ROOT / sheet) as document:
        curve = document.pages[0].curves[evidence['kerbVectorIndices'][0]]
        assert len(curve['pts']) == 21 and abs(curve['linewidth'] - .72) < .01
    source = np.array(curve['pts']) - pdf_first
    trace = np.column_stack((source @ pdf_axis, source @ pdf_out)) * scale
    source_kerb = LineString(trace)

    def xsection(shape, station):
        return shape.intersection(LineString(((station, .1), (station, 12))))

    def triangles(shape):
        result = orient_polygons(constrained_delaunay_triangles(shape))
        return [list(face.exterior.coords)[:-1] for face in get_parts(result)
                if face.area > 1e-8]

    road_faces = {int(index): Polygon(points) for index, points in record['road']}
    road = unary_union([face for face in road_faces.values() if face.is_valid and face.area > 1e-8])
    matched = [(NORTH, xsection(road, NORTH).bounds[1]), (-1., xsection(source_kerb, -1.).bounds[1])]
    matched.extend((float(t), float(d)) for t, d in trace if -1. < t < 41.8)
    matched.append((SOUTH, xsection(road, SOUTH).bounds[1]))
    assert len(matched) == 7 and all(np.isfinite(matched).ravel())
    stations, widths = map(list, zip(*matched, strict=True))
    assert stations == sorted(stations) and 5.3 < xsection(source_kerb, length).bounds[1] < 5.5

    # The estimate stops at the adjoining existing surfaces. Carry the inner
    # edge round the accepted chamfer and keep the known door sill height.
    splay = LineString(((-.1, -.22), (length, -.22), (SOUTH, -.22 - (SOUTH - length) * .86)))
    inside = [(NORTH, -.22), (-1., -.22), (length, -.22), tuple(splay.coords[-1])]
    footprint = Polygon(matched + inside[::-1])
    assert footprint.is_valid and 250 < footprint.area < 325
    kerb_band = Polygon(matched + [(t, d - .17) for t, d in reversed(matched)])
    plinth = footprint.intersection(box(NORTH, -20, SOUTH, .56))
    pits, trees = [], []
    for source_tree in evidence['publicTreeInventory']['rows']:
        native = np.array(native_xy(float(source_tree['lon']), float(source_tree['lat'])))
        delta = native - first
        t, d = float(delta @ along), float(delta @ outward)
        mature = float(source_tree['height_m'].removesuffix(' m')) > 8
        half_width, half_length = (.53, .79) if mature else (.46, .58)
        safe_offset = float(min(d, np.interp(t, stations, widths) - half_width - .22))
        assert 0.0 <= d - safe_offset < 2.25 and 0 < t < length
        pit = box(t - half_length, safe_offset - half_width, t + half_length, safe_offset + half_width)
        assert footprint.covers(pit) and not kerb_band.intersects(pit) and all(not other.intersects(pit) for other in pits)
        pits.append(pit)
        trees.append({'id': source_tree['uniqueid'], 't': t, 'd': safe_offset, 'inventoryOffsetM': d,
                      'heightM': float(source_tree['height_m'].removesuffix(' m')),
                      'crownM': float(source_tree['canopy_m'].removesuffix(' m')),
                      'pit': list(pit.bounds), 'retiredStemFirstVertex': source_tree['retiredStemFirstVertex']})
    planted = unary_union(pits)
    field = footprint.difference(kerb_band).difference(plinth).difference(planted)
    joints = footprint.difference(planted)
    # Use a small recess underneath the separate flagstones and existing finishes.
    faces = [(4, -.004, points) for points in triangles(joints)]
    faces.extend((5, 0, points) for points in triangles(kerb_band))
    faces.extend((7, 0, points) for points in triangles(plinth))
    for row in range(10):
        low = .56 + row * .62
        offset = .47 if row % 2 else 0
        for column in range(54):
            start = NORTH - 1 + column * .98 + offset
            cell = box(start + .006, low + .006, start + .974, low + .614)
            faces.extend(((column * 7 + row * 11) % 4, 0, points) for points in triangles(field.intersection(cell)))
    for pit in pits:
        faces.extend((6, -.018, points) for points in triangles(pit))
    road_replacements = {}
    for index, face in road_faces.items():
        if face.is_valid and face.intersection(footprint).area > 1e-8:
            road_replacements[index] = triangles(face.difference(footprint))
    road_cut = float(road.intersection(footprint).area)
    assert 125 < road_cut < 210 and len(faces) < 1400 and road_replacements
    road_checks = [(t, float(np.interp(t, stations, widths) + .09)) for t in range(-3, 41)]
    for p in road_checks:
        assert road.covers(Point(p)), p
    return {'kerb': matched, 'faces': faces, 'roadReplacements': road_replacements, 'trees': trees,
            'probeRoad': road_checks, 'footwayAreaM2': float(footprint.area), 'asphaltCutM2': road_cut,
            'scaleMPerPDFPoint': float(scale), 'modeledWidthRangeM': [float(min(widths[1:-1])), float(max(widths[1:-1]))],
            'existingWidthsM': [float(xsection(road, t).bounds[1]) for t in (0, 10, 20, 30)]}


def local(point):
    from refine_61a_kingsway342 import ORIGIN, OUTWARD, RIGHT

    delta = point - ORIGIN
    return delta.dot(RIGHT), delta.dot(OUTWARD)


def geometry_plan(source):
    from refine_61a_kingsway342 import END, ORIGIN

    points = {v.index: local(v.co) for v in source.data.vertices}
    faces = []
    for face in source.data.polygons:
        ring = [points[index] for index in face.vertices]
        if (min(t for t, _ in ring) <= SOUTH and max(t for t, _ in ring) >= NORTH
                and min(d for _, d in ring) <= 12 and max(d for _, d in ring) >= -10):
            faces.append((face.index, ring))
    record = {'frontage': [tuple(ORIGIN)[:2], tuple(END)[:2]], 'road': faces}
    worker = ('import json,sys;from refine_kingsway_footway344 import study_geometry;'
              'json.dump(study_geometry(json.load(sys.stdin)),sys.stdout)')
    process = subprocess.run([str(CPU), '-B', '-c', worker], cwd=ROOT / 'web/tools',
                             input=json.dumps(record), text=True, capture_output=True, check=False)
    if process.returncode:
        raise RuntimeError(process.stderr)
    return json.loads(process.stdout)


def height(t, d):
    end_grade = min(1., max(0., (t - NORTH) / 5), max(0., (SOUTH - t) / 4))
    crossfall = min(1., max(0., d / .75))
    return ROAD_LEVEL + .001 + end_grade * (.031 + (CURB_HEIGHT - .056) * crossfall)


def copy_mesh(source, name, owner):
    import bpy
    from integrate_exterior_round194 import geometry_policy_name

    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = name
    obj['originalObject'] = source.name
    obj['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[owner].objects.link(obj)
    return obj


def replace_road(source, plan):
    import bmesh
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform
    from refine_61a_kingsway342 import world

    obj = copy_mesh(source, ROAD_REPLACEMENT, '00_SITE')
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    mesh.faces.ensure_lookup_table()
    uv = mesh.loops.layers.uv['MetricUV']
    old_faces = {index: mesh.faces[int(index)] for index in plan['roadReplacements']}
    for index, triangles in plan['roadReplacements'].items():
        old = old_faces[index]
        vertices = [loop.vert.co.copy() for loop in old.loops]
        uvs = [Vector((*loop[uv].uv, 0)) for loop in old.loops]
        assert len(vertices) == 3 and old.normal.z > .9999
        for triangle in triangles:
            coords = [world(t, d, ROAD_LEVEL) for t, d in reversed(triangle)]
            face = mesh.faces.new([mesh.verts.new(coord) for coord in coords])
            face.normal_update()
            assert face.normal.z > .999 and face.calc_area() > 1e-9, (index, triangle)
            face.material_index = old.material_index
            for loop in face.loops:
                loop[uv].uv = barycentric_transform(loop.vert.co, *vertices, *uvs).xy
    bmesh.ops.delete(mesh, geom=list(old_faces.values()), context='FACES')
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.data.update()
    return obj


def make_mesh(name, materials, parts, owner):
    import bpy

    vertices, faces, slots = [], [], []
    for slot, points, polygons in parts:
        start = len(vertices)
        vertices.extend(points)
        faces.extend(tuple(start + index for index in polygon) for polygon in polygons)
        slots.extend([slot] * len(polygons) if isinstance(slot, int) else slot)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    for material in materials:
        mesh.materials.append(bpy.data.materials[material])
    mesh.update()
    uv = mesh.uv_layers.new(name='MetricUV')
    for face, slot in zip(mesh.polygons, slots, strict=True):
        face.material_index = slot
        for index in face.loop_indices:
            uv.data[index].uv = mesh.vertices[mesh.loops[index].vertex_index].co.xy
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[owner].objects.link(obj)
    return obj


def make_paving(plan):
    from refine_61a_kingsway342 import world

    parts = []
    for slot, level, ring in plan['faces']:
        points = [world(t, d, height(t, d) + level) for t, d in reversed(ring)]
        parts.append((slot, points, [(0, 1, 2)]))
    for a, b in zip(plan['kerb'], plan['kerb'][1:]):
        parts.append((5, [world(*a, ROAD_LEVEL), world(*b, ROAD_LEVEL),
                          world(*b, height(*b)), world(*a, height(*a))], [(0, 1, 2, 3)]))
    for info in plan['trees']:
        t0, d0, t1, d1 = info['pit']
        ring = [(t0, d0), (t0, d1), (t1, d1), (t1, d0)]
        for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
            parts.append((7, [world(*a, height(*a) - .018), world(*b, height(*b) - .018),
                              world(*b, height(*b)), world(*a, height(*a))], [(0, 1, 2, 3)]))
    return make_mesh(PAVEMENT, PAVING_MATERIALS, parts, '00_SITE')


def retire_tree_parts(plan):
    import bmesh
    import bpy
    from refine_cow_exterior255 import components

    trunk, crown = bpy.data.objects[TRUNKS], bpy.data.objects[CROWNS]
    trunk_first = {info['retiredStemFirstVertex'] for info in plan['trees']} - {None}
    crown_first = {4914, 4956, 4998, 5292, 5334, 5376, 5418, 5460, 5502}
    output = []
    for source, name, indices in ((trunk, RETAINED_TRUNKS, trunk_first), (crown, RETAINED_CROWNS, crown_first)):
        groups = [group for group in components(source) if min(group) in indices]
        assert len(groups) == len(indices)
        doomed = set().union(*groups)
        obj = copy_mesh(source, name, '03_PUBLIC_REALM')
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        bmesh.ops.delete(mesh, geom=[v for v in mesh.verts if v.index in doomed], context='VERTS')
        mesh.to_mesh(obj.data)
        mesh.free()
        obj.data.update()
        output.append(obj)
    return output


def add_trees(plan):
    import bmesh
    from mathutils import Vector
    from refine_61a_kingsway342 import world

    def tapered_branch(start, end, bottom, top):
        axis = (end - start).normalized()
        u = axis.cross(Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        ring = [u * cos(tau * index / 8) + v * sin(tau * index / 8) for index in range(8)]
        points = [start + direction * bottom for direction in ring] + [end + direction * top for direction in ring]
        faces = [tuple(range(7, -1, -1)), tuple(range(8, 16))]
        faces.extend((i, (i + 1) % 8, (i + 1) % 8 + 8, i + 8) for i in range(8))
        return (0, points, faces)

    branches, foliage = [], []
    for i, info in enumerate(plan['trees']):
        t, d, h, crown = (info[key] for key in ('t', 'd', 'heightM', 'crownM'))
        z = height(t, d) - .027
        radius = (.085 if h < 8 else .24 if h > 16 else .17)
        fork = world(t - .06, d + .10, z + h * .34)
        branches.append(tapered_branch(world(t, d, z), fork, radius, radius * .66))
        for shift_t, shift_d, rise, thickness in ((-.04, .04, .70, .40), (-.12, .10, .65, .29), (.13, .16, .64, .25)):
            tip = world(t + shift_t * crown, d + shift_d * crown, z + rise * h)
            branches.append(tapered_branch(fork, tip, radius * thickness, radius * .11))
        editor = bmesh.new()
        bmesh.ops.create_icosphere(editor, subdivisions=3 if h > 12 else 2, radius=1)
        editor.verts.index_update()
        editor.normal_update()
        points = []
        for vertex in editor.verts:
            x, y, v = vertex.co
            wave = 1 + .12 * sin(5.1 * x + 2.6 * y + i) * cos(4.3 * v - y) + .08 * cos(7.1 * y + 2.8 * v + i)
            extent = crown * .48 if y > 0 else min(crown * .42, d - .42)
            points.append(world(t + x * crown * .45 * wave, d + y * extent * wave,
                                z + h * (.774 + .225 * v * wave)))
        polygons = [tuple(vertex.index for vertex in reversed(tuple(face.verts))) for face in editor.faces]
        shades = [min(3, max(0, round(1.3 + face.normal.z * 1.2 + .45 * sin(face.normal.x * 6 + i))))
                  for face in editor.faces]
        foliage.append((shades, points, polygons))
        editor.free()
    stems = make_mesh(TREES, ('SITE322_Clement_aggregate',), branches, '03_PUBLIC_REALM')
    leaves = make_mesh(CANOPY, CANOPY_MATERIALS, foliage, '03_PUBLIC_REALM')
    for face in leaves.data.polygons:
        face.use_smooth = True
    return stems, leaves


def verify_fit():
    import bmesh
    import bpy
    from mathutils import Vector
    from refine_51l_lincoln_fanlights320 import face_signatures
    from refine_61a_kingsway342 import world
    from refine_stc_entrance294 import ray_tree

    source, road, paving = (bpy.data.objects[name] for name in (ROAD, ROAD_REPLACEMENT, PAVEMENT))
    plan = geometry_plan(source)
    old_mesh, new_mesh = bmesh.new(), bmesh.new()
    old_mesh.from_mesh(source.data)
    new_mesh.from_mesh(road.data)
    for face in list(old_mesh.faces):
        if str(face.index) in plan['roadReplacements']:
            old_mesh.faces.remove(face)
    assert not face_signatures(old_mesh) - face_signatures(new_mesh)
    retained = len(old_mesh.faces)
    old_mesh.free()
    new_mesh.free()

    asphalt, flagstones = ray_tree(road), ray_tree(paving)
    stems = ray_tree(bpy.data.objects[TREES])
    crowns = ray_tree(bpy.data.objects[CANOPY])
    down = Vector((0, 0, -1))
    for t, d in plan['probeRoad']:
        start = world(t, d, .22)
        hit, normal, *_ = asphalt.ray_cast(start, down, .30)
        assert hit and abs(hit.z - ROAD_LEVEL) < .00001 and normal.z > .999, (t, d, hit)
        assert flagstones.ray_cast(start, down, .30)[0] is None, (t, d)
    accepted = 0
    for station in range(-3, 41):
        for offset in (.32, .95, 1.69, 2.55, 3.31, 3.74):
            start = world(station, offset, .26)
            hit, normal, *_ = flagstones.ray_cast(start, down, .30)
            assert hit and normal.z > .97 and .024 < hit.z < .081, (station, offset, hit)
            assert asphalt.ray_cast(start, down, .30)[0] is None, (station, offset)
            accepted += 1
    for entry in plan['trees']:
        t, d = entry['t'], entry['d']
        ground, normal, *_ = flagstones.ray_cast(world(t, d, .24), down, .30)
        assert ground and normal.z > .99 and abs(ground.z - (height(t, d) - .018)) < .001, entry
        bottom = stems.ray_cast(ground - Vector((0, 0, .10)), -down, .20)[0]
        assert bottom and 0 < ground.z - bottom.z < .02, entry
        canopy = crowns.ray_cast(world(t, d, entry['heightM'] + 2), down, entry['heightM'])[0]
        assert canopy and canopy.z > entry['heightM'] * .76, entry
    paving.data.calc_loop_triangles()
    return {key: plan[key] for key in ('footwayAreaM2', 'asphaltCutM2', 'scaleMPerPDFPoint',
                                       'modeledWidthRangeM', 'existingWidthsM', 'trees')} | {
        'asphaltFacesPreserved': retained, 'asphaltProbeCount': len(plan['probeRoad']),
        'footwayProbeCount': accepted, 'pavingTriangles': len(paving.data.loop_triangles),
        'newTextures': 0,
    }


def source_hashes():
    from integrate_campus284 import read, sha

    files = {Path(__file__), EVIDENCE}
    for reference in read(EVIDENCE)['references']:
        path = ROOT / reference['file']
        assert sha(path) == reference['sha256'], path
        files.add(path)
    return {path.relative_to(ROOT).as_posix(): sha(path) for path in sorted(files)}


def accept_base():
    from integrate_campus284 import read, sha

    previous = read(BASE_PROOF / 'building-refinement.json')
    independent = read(BASE_PROOF / 'independent-verification.json')
    assert sha(BASE) == previous['sourceModelSha256'] == independent['sourceModelSha256'] == BASE_SHA
    rooms = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert {room['collection'] for room in rooms} == independent['retainedIndependentRooms'].keys() | independent['newIndependentRooms'].keys()
    return previous, rooms


def build():
    import bpy
    from integrate_campus284 import read, sha, write
    from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
    from refine_portsmouth_exterior207 import material_fingerprint

    previous, rooms = accept_base()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    plan = geometry_plan(bpy.data.objects[ROAD])
    assignments = (
        ('SITE', '00_SITE', 'footway', [ROAD], [replace_road(bpy.data.objects[ROAD], plan), make_paving(plan)]),
        ('LANDSCAPE', '03_PUBLIC_REALM', 'plane-trees', [TRUNKS, CROWNS], [*retire_tree_parts(plan), *add_trees(plan)]),
    )
    reports = []
    for _, _, _, archived, _ in assignments:
        for name in archived:
            obj = bpy.data.objects[name]
            obj.hide_render = True
            set_layer_hidden(obj, True)
    update_scene()
    fit = verify_fit()
    print('KINGSWAY344_NATIVE', {k: v for k, v in fit.items() if k != 'trees'}, flush=True)
    scope = 'Register the Kingsway stone footway, four plane tree pits and carriageway edge beside 61 Aldwych.'
    for code, owner, folder, archived, objects in assignments:
        component = OUTPUT / folder / 'component.blend'
        component.parent.mkdir(parents=True, exist_ok=True)
        bpy.data.libraries.write(str(component), set(objects), compress=True, fake_user=True)
        report = component.with_name('audit.json')
        bindings = {obj.name: list(obj.data.materials.keys()) for obj in objects}
        write(report, {'version': 344, 'building': code, 'destinationCollection': owner,
                       'baselineSha256': BASE_SHA, 'componentPath': component.relative_to(ROOT).as_posix(),
                       'componentSha256': sha(component), 'archivedObjects': archived, 'changedObjects': [],
                       'addedObjects': list(bindings), 'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
                       'replacementMaterialBindings': bindings,
                       'reusedMaterialGraphs': {name: material_fingerprint(bpy.data.materials[name])
                                                for name in sorted({v for names in bindings.values() for v in names})},
                       'sourceHashes': source_hashes(), 'scope': scope, 'fit': fit,
                       'limitations': read(EVIDENCE)['limitations']})
        reports.append((code, report.relative_to(ROOT).as_posix(), owner))
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, baseline_proof=BASE_PROOF,
              version=344, reports=reports, scope=scope)
    merged = read(OUTPUT / 'building-refinement.json')
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        merged[key] = previous[key]
    merged['retainedIndependentRooms'] = rooms
    write(OUTPUT / 'building-refinement.json', merged)


def verify_campus():
    from types import SimpleNamespace
    from integrate_campus284 import read, sha
    from integrate_campus299 import verify_model_integration

    _, rooms = accept_base()
    audits = {code: read(OUTPUT / folder / 'audit.json') for code, folder in (
        ('SITE', 'footway'), ('LANDSCAPE', 'plane-trees'))}
    for record in audits.values():
        assert sha(ROOT / record['componentPath']) == record['componentSha256']
        assert record['sourceHashes'] == source_hashes()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT,
                             [('SITE', SimpleNamespace(verify_fit=verify_fit), None)], audits,
                             protected_independent_rooms=rooms)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    build()

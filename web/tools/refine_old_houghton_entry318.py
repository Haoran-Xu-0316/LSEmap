"""Join the photographed Houghton Street stair courses and their left apron."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene
from refine_ckk_entrance291 import tree
from refine_sheffield_realm315 import split
from review_old_houghton286 import review_scene

BASE = ROOT / 'result/blender/v317-verified/LSE_campus_detailed_v317.blend'
BASE_SHA = '8ad88d34eec219d8848bee30780f89429494ef9a60d2d9636f669b58fceac707'
OUT = ROOT / 'result/blender/old-houghton-entry318'
COLLECTION = 'OLD_EXTERIOR'
SOURCE = 'OLD293_HOUGHTON_granite_stair_courses'
STAIRS = 'OLD318_Houghton_continuous_granite_steps'
APRON = 'OLD318_Houghton_left_stone_apron'
FLOOR = 'SITE216_Expanded_flat_map_datum'
GROUND_MATERIAL = 'SITE172_SITE_V47_edge_1_Houghton.001'
ORIGIN = Vector((-6.28797, -94.82485, 0))
RIGHT = Vector((.45541451, .89027952, 0)).normalized()
OUTWARD = Vector((RIGHT.y, -RIGHT.x, 0))
UP = Vector((0, 0, 1))
WIDTH = 8.08
LEVELS = (.05, .21, .37, .53, .69)
APRON_BOUNDS = (-3.16, .05, -1.25, 2.4)
PHOTOS = (
    'data/collections/old-houghton-approach-2026/entrance-treads-survey.jpg',
    'data/collections/campus-photo-evidence-2026/old-houghton-2026-09-21-2848860537-preview.jpg',
)


def world(x, depth, height):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * height


def local(point):
    offset = point - ORIGIN
    return (RIGHT.dot(offset), OUTWARD.dot(offset), point.z)


def mesh_object(name, vertices, faces, materials):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    for material in materials:
        mesh.materials.append(material)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def metric_uv(mesh):
    uv = mesh.uv_layers.new(name='StoneMetres')
    for face in mesh.polygons:
        for i in face.loop_indices:
            x, depth, height = local(mesh.vertices[mesh.loops[i].vertex_index].co)
            uv.data[i].uv = (x, depth if abs(face.normal.z) > .9 else height)


def continuous_stairs():
    # The front cuts, four 160 mm rises and the landing edge come from v317.
    # Follow the successive outer corners back to the threshold so the stone
    # returns have continuous support along both sides of the treads.
    left = [(-.36 + .12*i, 1.45 - .45*i) for i in range(4)] + [(0, 0)]
    right = [(WIDTH-x, depth) for x, depth in left]
    noses = [[(1.312 + .0744*i, 1.8 - .45*i),
              (WIDTH - 1.312 - .0744*i, 1.8 - .45*i)] for i in range(4)]
    vertices, faces, slots, indices = [], [], [], {}

    def face(points, slot=0):
        ring = []
        for point in points:
            if point not in indices:
                indices[point] = len(vertices)
                vertices.append(world(*point))
            ring.append(indices[point])
        faces.append(ring)
        slots.append(slot)

    def footprint(i):
        return left[i:][::-1] + noses[i] + right[i:]

    face([(*point, LEVELS[0]) for point in footprint(0)])
    for i in range(4):
        lower, upper = LEVELS[i:i+2]
        outline = footprint(i)
        profile = [left[i], *noses[i], right[i]]
        if i < 3:
            profile.extend([right[i+1], *reversed(noses[i+1]), left[i+1]])
        else:
            profile.extend((right[-1], left[-1]))
        face([(*point, upper) for point in profile])
        band = lower + .018 if i else lower
        for a, b in zip(outline, [*outline[1:], outline[0]]):
            if i:
                face([(*a, lower), (*b, lower), (*b, band), (*a, band)], 1)
            face([(*a, band), (*b, band), (*b, upper), (*a, upper)])

    source = bpy.data.objects[SOURCE]
    obj = mesh_object(STAIRS, vertices, faces, [slot.material for slot in source.material_slots][:2])
    for polygon, slot in zip(obj.data.polygons, slots):
        polygon.material_index = slot
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    seams = [WIDTH * t for t in (.16, .30, .43, .56, .69, .83)]
    for seam in seams:
        for x in (seam - .004, seam + .004):
            bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces],
                                  plane_co=world(x, 0, 0), plane_no=RIGHT,
                                  dist=.000008)
    for side in bm.faces:
        x = local(side.calc_center_median())[0]
        if any(abs(x - seam) < .0038 for seam in seams):
            side.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > 0
    bm.to_mesh(obj.data)
    bm.free()
    metric_uv(obj.data)
    obj['originalObject'] = SOURCE
    obj['webGeometrySource'] = source.get('webGeometrySource', SOURCE)
    return obj


def apron_faces(stairs):
    """Triangulate only the existing void between the plinth and street pavers."""
    x0, x1, d0, d1 = APRON_BOUNDS
    polygons = [[(x0, d0), (x1, d0), (x1, d1), (x0, d1)]]
    cutters = [*bpy.data.collections['00_SITE'].all_objects, stairs]
    for obj in cutters:
        if obj.type != 'MESH' or obj.hide_render or obj.name == FLOOR:
            continue
        corners = [local(obj.matrix_world @ Vector(point)) for point in obj.bound_box]
        xs, depths, heights = zip(*corners)
        if max(xs) <= x0 or min(xs) >= x1 or max(depths) <= d0 or min(depths) >= d1 or max(heights) < .015:
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        vertices = [local(obj.matrix_world @ vertex.co) for vertex in mesh.vertices]
        for tri in mesh.loop_triangles:
            polygon = [vertices[i] for i in tri.vertices]
            if max(point[2] for point in polygon) < .015:
                continue
            for dimension, limit, side in ((0, x0, 1), (0, x1, -1), (1, d0, 1), (1, d1, -1)):
                polygon, _ = split(polygon, dimension, limit, side)
                if len(polygon) < 3:
                    break
            ring = list(dict.fromkeys((round(x, 6), round(d, 6)) for x, d, _ in polygon))
            if len(ring) >= 3:
                area = sum(a[0]*b[1] - b[0]*a[1] for a,b in zip(ring, ring[1:]+ring[:1]))
                if abs(area) > 1e-7:
                    polygons.append(ring if area > 0 else ring[::-1])

    verts = list(dict.fromkeys(point for ring in polygons for point in ring))
    indices = {point: i for i, point in enumerate(verts)}
    rings = [[indices[p] for p in ring] for ring in polygons]
    result = delaunay_2d_cdt([Vector(point) for point in verts], [], rings, 0, .000008)
    points, _, triangles, _, _, origins = result
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    world_points = [world(*point, .05) for point in points]
    faces = []
    for tri, domain in zip(triangles, origins):
        if 0 not in domain:
            continue
        a, b, c = [world_points[i] for i in tri]
        signed_area = (b - a).cross(c - a).z
        if abs(signed_area) < 1e-7:
            continue
        center = sum((points[i] for i in tri), Vector((0, 0))) / 3
        hit, _, _, _, first, _ = scene.ray_cast(graph, world(*center, .12), -UP, distance=.3)
        if hit and first.name == FLOOR:
            faces.append(tuple(reversed(tri)) if signed_area < 0 else tuple(tri))
    used = sorted({i for face in faces for i in face})
    local_indices = {index: i for i, index in enumerate(used)}
    return [world_points[i] for i in used], [tuple(local_indices[i] for i in face) for face in faces]


def verify_fit():
    source, stairs, apron = (bpy.data.objects[name] for name in (SOURCE, STAIRS, APRON))
    before, after = tree(source), tree(stairs)
    tread_samples = 0
    for tri in source.data.polygons:
        if tri.normal.z < .99:
            continue
        point = source.matrix_world @ tri.center
        if point.z <= .06:
            continue
        ray = point + .7*UP
        a, *_ = before.ray_cast(ray, -UP, 1.3)
        b, *_ = after.ray_cast(ray, -UP, 1.3)
        assert a is not None and b is not None and abs(a.z-b.z) < .000035, tuple(point)
        tread_samples += 1
    mesh = bmesh.new()
    mesh.from_mesh(stairs.data)
    assert all(edge.is_manifold for edge in mesh.edges)
    mesh.free()
    closure = tree(apron)
    for x, depth in ((-2.114, -.911), (-1.387, 1.52)):
        point, *_ = closure.ray_cast(world(x, depth, .75), -UP, 1)
        assert point is not None and abs(point.z - .05) < .00001, (x, depth, len(apron.data.polygons))
    triangles = 0
    for obj in (stairs, apron):
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    assert 0 < len(apron.data.polygons) < 450
    assert all(face.normal.z > .99 for face in apron.data.polygons)
    assert triangles < 1750 and tread_samples >= 50
    return {'retainedTreadSamples': tread_samples, 'rises': 4, 'oneClosedStair': True,
            'apronAreaMetresSquared': round(sum(face.area for face in apron.data.polygons), 5),
            'apronTriangles': len(apron.data.polygons), 'totalTriangles': triangles}


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def build():
    open_baseline()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / 'component.blend'
    assert not component.exists()
    stairs = continuous_stairs()
    vertices, faces = apron_faces(stairs)
    apron = mesh_object(APRON, vertices, faces, [bpy.data.materials[GROUND_MATERIAL]])
    metric_uv(apron.data)
    fit = verify_fit()
    objects = (stairs, apron)
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    audit = {'version': 318, 'building': 'OLD', 'destinationCollection': COLLECTION,
             'baselineSha256': BASE_SHA, 'componentPath': str(component.relative_to(ROOT)),
             'componentSha256': sha(component), 'fit': fit, 'changedObjects': [],
             'archivedObjects': [SOURCE], 'addedObjects': [obj.name for obj in objects],
             'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
             'retainedFingerprints': {SOURCE: object_fingerprint(bpy.data.objects[SOURCE])},
             'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
             'webGeometrySources': {stairs.name: stairs['webGeometrySource']},
             'sourcePage': 'https://www.accessable.co.uk/london-school-of-economics/access-guides/old-building#entrance-main-entrance',
             'sourceHashes': {path: sha(ROOT / path) for path in PHOTOS},
             'scope': 'Continuous stepped granite returns and restrained riser joints, with left paving infill clipped to the existing surface boundary. Preserves recorded treads and upper landing. Joint thickness and pavement limits estimated from photographs and model geometry.'}
    write(OUT / 'audit.json', audit)
    print('OLD318_ENTRY_SAVED', fit, flush=True)


def review():
    open_baseline()
    audit = read(OUT / 'audit.json')
    component = ROOT / audit['componentPath']
    assert sha(component) == audit['componentSha256']
    owner = bpy.data.collections[COLLECTION]
    scene = review_scene(owner, {'frame': {'right': list(RIGHT), 'outward': list(OUTWARD)}})
    scene.collection.children.link(bpy.data.collections['00_SITE'])
    point = world(3.36, .45, .75)
    scene.camera.location = point + 10*OUTWARD + 2.4*RIGHT + 3.7*UP
    scene.camera.rotation_euler = (point - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.ortho_scale = 12.7
    scene.render.resolution_x, scene.render.resolution_y = 1040, 720

    def render(label):
        path = OUT / f'{label}-houghton-entry.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return str(path.relative_to(ROOT)), sha(path)

    before = render('before')
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(audit['addedObjects']) <= set(available.objects)
        selected.objects = audit['addedObjects']
    for obj in selected.objects:
        owner.objects.link(obj)
        for index, material_name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material_name]
        bpy.context.view_layer.update()
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    source = bpy.data.objects[SOURCE]
    assert object_fingerprint(source) == audit['retainedFingerprints'][SOURCE]
    source.hide_render = True
    set_layer_hidden(source, True)
    assert verify_fit() == audit['fit']
    after = render('after')
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-old-houghton-entry-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': sha(component),
        'fit': audit['fit'], 'views': dict((before, after)),
    })


if __name__ == '__main__':
    build()

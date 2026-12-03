"""Fit the surveyed Old Building student-services glazing and entry hardware."""

from collections import Counter
from math import cos, radians, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import (
    discard_unused_component_materials, geometry_policy_name, object_fingerprint,
    set_layer_hidden, update_scene,
)
from refine_clare_fixtures263 import tree
from refine_old_clare_entrance292 import (
    DOOR_DEPTHS, DOOR_LEFT, DOOR_WIDTHS, HEAD, OUTWARD, RIGHT, SILL, MeshParts, local, world,
)
from refine_portsmouth_exterior207 import material_fingerprint
from refine_shf_front_glazing317 import optical_material, triangles
from review_old_houghton286 import review_scene

BASE = ROOT / 'result/blender/v324-verified/LSE_campus_detailed_v324.blend'
BASE_SHA = '3df23603b9a51c79b1468cba651ddcd6af17d9fa70274b4b64146f3f872eb074'
OUT = BASE.parent.with_name('old-ssc325')
COMPONENT = OUT / 'component.blend'
COLLECTION = 'OLD_EXTERIOR'
PREFIX = 'OLD325_SSC_'
OLD_PANES = 'OLD321_Clare_window_glazing'
OLD_FRAME = 'OLD297_SSC_outer_perimeter_frame'
DOOR_GLASS = 'OLD292_CLARE_clear_leaf_and_sidelights'
ARCHIVE = (OLD_PANES, OLD_FRAME)
TRANSOM, FRAME, FROST, HARDWARE = (PREFIX + name for name in (
    'registered_window_glass', 'retained_frame_and_inner_pull', 'frosted_lse_manifestation',
    'long_round_outer_pull',
))
LOGO_TEMPLATE = 'OLD295_CLARE_white_vector_letters'
PULL_PARTS = frozenset(range(5, 8))
PULL_X = DOOR_LEFT + DOOR_WIDTHS[0] - .068
FRONT = DOOR_DEPTHS[0]
FROST_X, FROST_Z, FROST_SIZE = -.278, 2.49, .375
FROST_PLANE = FRONT + .002
PULL_BOTTOM, PULL_TOP = 1.00, 2.32
PULL_RADIUS = .017
PULL_DEPTH = FRONT + .060
SURVEY_PHOTO = 'data/collections/old-ssc-2026/clare-market-entrance-survey.jpg'
USER_PHOTO = 'data/collections/old-clare-reference/front.png'
SURVEY_PAGE = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/student-services-centre-london'
CURRENT_GUIDE = 'https://www.lse.ac.uk/study-at-lse/Assets/PDF/Open-Day/Open-Day-July-2026-programme.pdf#page=18'


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()


def install(obj):
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def copy_mesh(old_name, name):
    old = bpy.data.objects[old_name]
    assert old.type == 'MESH' and not old.hide_render and not old.modifiers
    obj = old.copy()
    obj.data = old.data.copy()
    obj.name = obj.data.name = name
    obj['originalObject'] = old_name
    obj['webGeometrySource'] = geometry_policy_name(old)
    return install(obj)


def face_points(obj, face):
    return [local(obj.matrix_world @ obj.data.vertices[i].co) for i in face.vertices]


def transom_face(obj, face):
    return max(co[1] for co in face_points(obj, face)) < -.4


def transom_glass(material):
    obj = copy_mesh(OLD_PANES, TRANSOM)
    obj.data.materials.append(material)
    for face in obj.data.polygons:
        if transom_face(obj, face):
            face.material_index = len(obj.data.materials) - 1
    return obj


def kept_frame_face(face):
    parts = {i // 8 for i in face.vertices}
    assert len(parts) == 1
    return parts.isdisjoint(PULL_PARTS)


def retained_frame():
    obj = copy_mesh(OLD_FRAME, FRAME)
    assert len(obj.data.vertices) == 160 and len(obj.data.polygons) == 120
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index // 8 in PULL_PARTS], context='VERTS')
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def mesh_object(name, points, faces, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(material)
    mesh.update()
    return install(bpy.data.objects.new(name, mesh))


def add_round_part(parts, start, end, radius, count):
    start, end = Vector(start), Vector(end)
    axis = (end - start).normalized()
    across = Vector((1, 0, 0))
    other = axis.cross(across)
    section = [radius * (across * cos(tau * i / count) + other * sin(tau * i / count)) for i in range(count)]
    points = [tuple(center + point) for center in (start, end) for point in section]
    faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    for i in range(count):
        j = (i + 1) % count
        faces.append((i, j, j + count, i + count))
    parts.part(points, faces, 0)


def round_pull(material):
    parts = MeshParts()
    add_round_part(parts, (PULL_X, PULL_DEPTH, PULL_BOTTOM), (PULL_X, PULL_DEPTH, PULL_TOP), PULL_RADIUS, 12)
    for z in (PULL_BOTTOM + .075, PULL_TOP - .075):
        add_round_part(parts, (PULL_X, FRONT - .005, z), (PULL_X, PULL_DEPTH, z), .010, 8)
    obj = mesh_object(HARDWARE, parts.points, parts.faces, material)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return obj


def registered_logo_cutouts():
    """Reuse the approved plaque cap contours without importing a photograph."""
    template = bpy.data.objects[LOGO_TEMPLATE]
    points = [local(template.matrix_world @ vertex.co) for vertex in template.data.vertices]
    front = max(p[1] for p in points)
    caps = [tuple(face.vertices) for face in template.data.polygons
            if all(front - points[i][1] < .00004 for i in face.vertices)]
    assert caps
    used = sorted({i for face in caps for i in face})
    width = max(points[i][0] for i in used) - min(points[i][0] for i in used)
    height = max(points[i][2] for i in used) - min(points[i][2] for i in used)
    x_mid = min(points[i][0] for i in used) + width / 2
    z_mid = min(points[i][2] for i in used) + height / 2
    projected = [Vector(((points[i][0] - x_mid) / width * FROST_SIZE * .626,
                         (points[i][2] - z_mid) / height * FROST_SIZE * .616)) for i in used]
    indices = {i: index for index, i in enumerate(used)}
    faces = []
    for cap in caps:
        face = tuple(indices[i] for i in cap)
        border = [projected[i] for i in face]
        area = sum(a.cross(b) for a, b in zip(border, border[1:] + border[:1], strict=True)) / 2
        if abs(area) > 1e-9:
            faces.append(face if area > 0 else tuple(reversed(face)))
    return projected, faces


def frosted_mark(material):
    points, holes = registered_logo_cutouts()
    half = FROST_SIZE / 2
    points.extend(Vector(p) for p in ((-half, -half), (half, -half), (half, half), (-half, half)))
    coords, _, faces, _, _, memberships = delaunay_2d_cdt(points, [], holes, 0, 1e-7, True)
    retained = [tuple(face) for face, source in zip(faces, memberships, strict=True) if not source]
    assert retained and all(len(face) == 3 for face in retained)
    return mesh_object(FROST, [world(FROST_X + p.x, FROST_PLANE, FROST_Z + p.y) for p in coords], retained, material)


def visibility(revised):
    for name in (*ARCHIVE, TRANSOM, FRAME, FROST, HARDWARE):
        obj = bpy.data.objects[name]
        obj.hide_render = revised if name in ARCHIVE else not revised
        set_layer_hidden(obj, obj.hide_render)
    bpy.context.view_layer.update()


def material_face(obj, face):
    return (obj.data.materials[face.material_index].name,
            tuple(tuple(round(c, 6) for c in point) for point in face_points(obj, face)))


def front_hit(bvh, x, z, distance=2.6):
    return bvh.ray_cast(world(x, .2, z), -OUTWARD, distance)[0]


def verify_fit():
    update_scene()
    objects = bpy.data.objects
    old, pane = objects[OLD_PANES], objects[TRANSOM]
    assert len(old.data.polygons) == len(pane.data.polygons) == 15
    revised_glass = 0
    for first, second in zip(old.data.polygons, pane.data.polygons, strict=True):
        before, after = material_face(old, first), material_face(pane, second)
        assert before[1] == after[1]
        if transom_face(old, first):
            assert old.data.materials[first.material_index]['webOpacity'] > .8
            assert abs(pane.data.materials[second.material_index]['webOpacity'] - .58) < 1e-5
            revised_glass += 1
        else:
            assert before == after
    assert revised_glass == 6

    original_frame, frame = objects[OLD_FRAME], objects[FRAME]
    before = Counter(material_face(original_frame, face) for face in original_frame.data.polygons if kept_frame_face(face))
    after = Counter(material_face(frame, face) for face in frame.data.polygons)
    assert before == after and len(frame.data.polygons) == 102
    frame_bvh = tree(frame)
    widths = []
    for d, expected in zip(DOOR_DEPTHS, DOOR_WIDTHS, strict=True):
        start = world(DOOR_LEFT + .03, d, 1.65)
        left = frame_bvh.ray_cast(start, -RIGHT, .12)
        right = frame_bvh.ray_cast(start, RIGHT, 1.1)
        assert left[0] is not None and right[0] is not None
        width = round(left[3] + right[3], 5)
        assert width == expected
        widths.append(width)

    frost = objects[FROST]
    film, glass = tree(frost), tree(objects[DOOR_GLASS])
    for x in (-.44, -.12):
        for z in (2.33, 2.65):
            film_hit, glass_hit = front_hit(film, x, z), front_hit(glass, x, z)
            assert film_hit and glass_hit and abs((film_hit - glass_hit).length - .002) < .00004
    points, cutouts = registered_logo_cutouts()
    for face in cutouts:
        center = sum((points[i] for i in face), Vector((0., 0.))) / len(face)
        assert front_hit(film, FROST_X + center.x, FROST_Z + center.y) is None
        assert front_hit(glass, FROST_X + center.x, FROST_Z + center.y) is not None
    untouched = 0
    for x in (-.68, .30, .64):
        for z in (1.12, 1.66, 2.70):
            first = front_hit(glass, x, z)
            assert first and abs(local(first)[1] - FRONT) < .00004
            second = glass.ray_cast(first - .004 * OUTWARD, -OUTWARD, 1.3)[0]
            assert second and abs(local(second)[1] - DOOR_DEPTHS[1]) < .00004
            assert front_hit(film, x, z) is None
            untouched += 1

    pull = objects[HARDWARE]
    hardware = tree(pull)
    for z in (PULL_BOTTOM + .02, 1.4, 1.9, PULL_TOP - .02):
        hit = front_hit(hardware, PULL_X, z)
        assert hit and abs(local(hit)[1] - (PULL_DEPTH + PULL_RADIUS)) < .00004
    for z in (PULL_BOTTOM + .075, PULL_TOP - .075):
        hit = hardware.ray_cast(world(PULL_X, FRONT - .015, z), OUTWARD, .032)[0]
        assert hit and abs(local(hit)[1] - (FRONT - .005)) < .00004
    assert all(objects[name].hide_render for name in ARCHIVE)
    return {'revisedTransomFaces': revised_glass, 'retainedOrdinaryPanes': 9,
            'retainedFrameFaces': len(frame.data.polygons), 'doorWidthsMetres': widths,
            'clearDoorSightlines': untouched, 'checkedLogoCutoutFaces': len(cutouts),
            'pullLengthMetres': round(PULL_TOP - PULL_BOTTOM, 3), 'pullMounts': 2,
            'netTriangles': sum(triangles(objects[name]) for name in (TRANSOM, FRAME, FROST, HARDWARE)) -
                            sum(triangles(objects[name]) for name in ARCHIVE), 'addedImageTextures': 0}


def gallery_view():
    target = world(-.08, -.43, 2.51)
    position = world(-.47, 3.47, 2.32)
    to_web = lambda p: [p.x, p.z, -p.y]
    return {'position': to_web(position), 'target': to_web(target), 'fov': 43}


def build():
    open_base()
    OUT.mkdir(parents=True, exist_ok=True)
    transom = optical_material(PREFIX + 'clear_neutral_transom_glazing', (.225, .260, .252), .19, .45, .58)
    frost = optical_material(PREFIX + 'frosted_glass_film', (.680, .735, .707), .46, .22, .66)
    silver = bpy.data.materials['OLD297_SSC_satin_silver']
    objects = [transom_glass(transom), retained_frame(), frosted_mark(frost), round_pull(silver)]
    visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 325, 'building': 'OLD', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in objects],
        'archivedObjects': list(ARCHIVE), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs': {m.name: material_fingerprint(m) for m in (transom, frost)},
        'sourceHashes': {path: sha(ROOT / path) for path in (SURVEY_PHOTO, USER_PHOTO, 'web/public/logo-lse.svg')},
        'sources': [
            {'path': SURVEY_PHOTO, 'url': SURVEY_PAGE, 'captureDate': None,
             'observed': 'The clear outer leaf carries a frosted square with LSE cutouts and a long round stainless pull. Survey records the 92 cm and 91 cm door clearances.'},
            {'path': USER_PHOTO, 'captureDate': None, 'observed': 'The frosted mark is visible in the supplied later view with LSE sculpture, below the four neutral reflective transom panes.'},
            {'url': CURRENT_GUIDE, 'publicationDate': 'July 2026', 'observed': 'The LSE Open Day guide confirms the existing Clare Market Student Services Centre. It does not date the detail photographs.'},
        ],
        'fit': fit, 'scope': 'Clearer neutral upper door glazing, round stainless pull and the frosted LSE mark on the original outer door leaf.',
        'limitations': ['Door positions and widths follow the independently surveyed existing assembly. Glass and frost optical values, outline size and pull diameter are photo estimates.'],
        'gallerySuggestions': [{'code': 'OLD', 'name': 'old-ssc-glass-entry',
                                'label': 'Student Services Centre玻璃入口', 'view': gallery_view()}],
        'updatedExistingGallery': ['old-clare-doors', 'old-clare-market'],
    })
    print('OLD_SSC_325_BUILT', fit, flush=True)


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    collection = bpy.data.collections[COLLECTION]
    original_objects = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    original_materials = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, loaded):
        assert set(source.objects) == set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        collection.objects.link(obj)
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    discard_unused_component_materials(original_materials, audit)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name, digest in audit['newMaterialGraphs'].items())
    visibility(True)
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in original_objects.items())
    assert verify_fit() == audit['fit']

    scene = review_scene(collection, {'frame': {'right': list(RIGHT), 'outward': list(OUTWARD)}})
    view = gallery_view()
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = radians(view['fov'])
    x, z, north = view['position']
    scene.camera.location = (x, -north, z)
    x, z, north = view['target']
    scene.camera.rotation_euler = (Vector((x, -north, z)) - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x, scene.render.resolution_y = 896, 896
    views = {}
    for state in ('before', 'after'):
        visibility(state == 'after')
        path = OUT / f'{state}-ssc-glass-entry.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-old-ssc-glass-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': sha(COMPONENT), 'fit': audit['fit'],
        'protectedExteriorObjects': len(original_objects), 'views': views,
    })
    print('OLD_SSC_325_INDEPENDENT_REOPEN_VERIFIED', audit['fit'], flush=True)


if __name__ == '__main__':
    build()

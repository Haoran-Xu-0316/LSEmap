"""Rebuild the tall central north gable at 32 Lincoln's Inn Fields."""

import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components, verify_remainder
from refine_pankhurst_return307 import mesh_tree
from refine_sal_coping184 import swept_chain
from refine_sal_north_frontage309 import ORIGIN, OUTWARD, RIGHT, UP, world
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v309-verified/LSE_campus_detailed_v309.blend'
BASE_SHA = 'f4e1cfc0eb15b33a9888016b651ea20dffee5ae9d54ae986f603a914f7fd2f4b'
OUT = ROOT / 'result/blender/sal-gable310'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/sal-gable310/sources.json'
COLLECTION = 'SAL_EXTERIOR'
PREFIX = 'SAL310_'
PHOTO_AXIS = 749.5
M_PER_X_PIXEL = 5 / 120.5
M_PER_Y_PIXEL = (18.55 - 4.80) / (710 - 432)
FOV = 38
GLASS_SOURCE = 'SAL229_SAL222_opened_SAL184_GLASS181_SAL_NEXT_GLAZING149_retained_frontage_glass'
BRICK_SOURCE = 'SAL309_SAL_NEXT_GLAZING149_opened_six_gable_masonry'
STONE = 'SAL_Cut_stone_edges'

# Counts of connected mesh islands to remove. The other six gables and all
# lower elevations remain exact source mesh, material and UV copies.
REMOVALS = {
    'SAL_Window_stone_lintels': 1,
    'SAL_Gable_finials': 2,
    'SAL_D5_V16_sill_end_return': 2,
    'SAL_D5_V17_lintel_inner_soffit': 1,
    'SAL_D5_V17_sill_bearing': 2,
    'SAL184_SAL_Gable_stone_ogee_coping': 1,
    'SAL222_opened_SAL_Window_stone_reveals': 2,
    'SAL222_opened_SAL_Window_stone_sills': 1,
    'SAL222_opened_SAL_D5_V16_reveal_bead': 4,
    'SAL222_opened_SAL_D5_V16_stone_sill_drip': 1,
    'SAL222_opened_SAL_D5_V17_stepped_jamb_0': 2,
    'SAL222_opened_SAL_D5_V17_stepped_jamb_1': 2,
    'SAL222_opened_SAL_D5_V17_sill_shadow_rebate': 1,
    'SAL222_opened_SAL_NEXT_middle_sash_frames': 4,
    'SAL222_opened_SAL_NEXT_ENVELOPE_retained_stone_mullions': 2,
    'SAL222_opened_SAL_NEXT_ENVELOPE_retained_sash_bars': 12,
    GLASS_SOURCE: 1,
    BRICK_SOURCE: 2,
}
BALCONY = {
    'SAL_Oriel_balcony_deck': 1,
    'SAL_Oriel_balustrade_rails': 2,
    'SAL_Oriel_balustrade_spindles': 6,
}
BALCONY_RISE = .95

# Traced at 1500px photograph width from the axis to the right shoulder.
RIGHT_SCROLL = (
    (749.5, 186), (772, 186), (772, 199), (781, 201), (789, 206),
    (795, 213), (799, 221), (801, 229), (802, 239), (810, 239),
    (810, 252), (820, 257), (829, 264), (836, 273), (841, 283),
    (844, 295), (845, 304), (859, 304),
)
LOWER_OPENINGS = ((664, 679, 348, 404), (712, 786, 347, 390), (821, 837, 348, 404))
ORIEL_OPENING = (721, 778, 255, 288)


def station(pixel):
    return (pixel - PHOTO_AXIS) * M_PER_X_PIXEL


def height(pixel):
    return 18.55 + (432 - pixel) * M_PER_Y_PIXEL


def local(point):
    relative = point - ORIGIN
    return relative.dot(RIGHT), relative.dot(OUTWARD), relative.z


def target_islands(obj):
    points = [local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
    return [group for group in components(obj)
            if all(abs(points[i][0]) < 4.96 and points[i][1] > .46 and points[i][2] > 18.83 for i in group)]


def balcony_vertices(source):
    points = [local(source.matrix_world @ vertex.co) for vertex in source.data.vertices]
    islands = [island for island in components(source)
               if all(abs(points[i][0]) < 2.2 and points[i][2] > 18.15 for i in island)]
    assert len(islands) == BALCONY[source.name]
    return set().union(*islands)


def balcony_delta(source):
    return source.matrix_world.to_3x3().inverted() @ (UP * BALCONY_RISE)


def clone_source(source, role):
    copy = source.copy()
    copy.data = source.data.copy()
    copy.name = copy.data.name = PREFIX + role + source.name
    copy['originalObject'] = source.name
    copy['webGeometrySource'] = geometry_policy_name(source)
    if 'destinationCollection' in copy:
        del copy['destinationCollection']
    for collection in source.users_collection:
        collection.objects.link(copy)
    return copy


def fit_balcony():
    copies = []
    for name in BALCONY:
        source = bpy.data.objects[name]
        copy = clone_source(source, 'registered_')
        delta = balcony_delta(source)
        for index in balcony_vertices(source):
            copy.data.vertices[index].co += delta
        copy.data.update()
        copies.append(copy)
    return copies


def removed_faces(obj, islands):
    selected = set().union(*islands)
    return {face.index for face in obj.data.polygons if all(i in selected for i in face.vertices)}


def trim_originals():
    copies, proof = [], {}
    for name, count in REMOVALS.items():
        source = bpy.data.objects[name]
        assert not source.hide_render and source.name in bpy.data.collections[COLLECTION].objects
        islands = target_islands(source)
        assert len(islands) == count, (name, len(islands), count)
        vertices = set().union(*islands)
        copy = clone_source(source, 'retained_')
        mesh = bmesh.new()
        mesh.from_mesh(copy.data)
        mesh.verts.ensure_lookup_table()
        bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(vertices)], context='VERTS')
        mesh.to_mesh(copy.data)
        mesh.free()
        proof[name] = verify_remainder(source, copy, removed_faces(source, islands))
        copies.append(copy)
    return copies, proof


def archive_originals():
    for name in REMOVALS | BALCONY:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def contour(x0, x1, y0, y1):
    return [(station(x0), height(y1)), (station(x1), height(y1)),
            (station(x1), height(y0)), (station(x0), height(y0))]


def solid(batch, contours, depth_back, depth_front):
    """Extrude a silhouette with open window reveals and no coplanar infill."""
    loops = [[Vector(point) for point in path] for path in contours]
    points = [tuple(point) for loop in loops for point in loop]
    triangles = tessellate_polygon(loops)
    assert triangles
    count = len(points)
    vertices = [world(x, depth, z) for depth in (depth_front, depth_back) for x, z in points]
    faces = [tuple(face) for face in triangles]
    faces += [tuple(count + i for i in reversed(face)) for face in triangles]
    start = 0
    for loop in loops:
        for i in range(len(loop)):
            a, b = start + i, start + (i + 1) % len(loop)
            faces.append((a, b, b + count, a + count))
        start += len(loop)
    batch.add(vertices, faces)


def paired_scroll():
    left = [(2 * PHOTO_AXIS - x, y) for x, y in reversed(RIGHT_SCROLL[1:])]
    return left + list(RIGHT_SCROLL)


def build_masonry(brick, moulding):
    wall = contour(630, 869, 337, 420)
    wall[0], wall[1] = ((wall[0][0], 19.15), (wall[1][0], 19.15))
    solid(brick, [wall] + [list(reversed(contour(*opening))) for opening in LOWER_OPENINGS], -.92, .900)

    scroll = paired_scroll()
    outline = [(640, 336), (859, 336)] + list(reversed(scroll))
    solid(brick, [[(station(x), height(y)) for x, y in outline],
                  list(reversed(contour(*ORIEL_OPENING)))], -.36, .902)
    coping = [world(station(x), .98, height(y)) for x, y in scroll]
    moulding.add(*swept_chain(coping, OUTWARD))

    for x0, x1, y0, y1, depth in (
        (625, 874, 332, 335, 1.22), (627, 872, 335, 338, 1.13),
        (630, 869, 338, 342, 1.03), (639, 860, 308, 313, .96),
        (692, 807, 246, 251, .98), (727, 772, 182, 189, 1.07),
    ):
        solid(moulding, [contour(x0, x1, y0, y1)], .81, depth)


def pane_panel(batch, x0, x1, z0, z1, depth0, depth1, thickness):
    corners = ((x0, depth0, z0), (x1, depth1, z0), (x1, depth1, z1), (x0, depth0, z1))
    vertices = [world(x, depth + setback, z) for setback in (0, -thickness) for x, depth, z in corners]
    batch.add(vertices, ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
                         (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))


def window_stone(moulding, glass, sash, frame, bottom, top):
    """Set each recessed lite and its crossbars behind the dressed mullions."""
    for x, depth in frame:
        pane_panel(moulding, x - .074, x + .074, bottom - .03, top + .03, depth, depth, .24)
    for (x0, d0), (x1, d1) in zip(frame, frame[1:]):
        for z0, z1 in ((bottom - .135, bottom + .003), (top - .003, top + .167)):
            pane_panel(moulding, x0, x1, z0, z1, d0 + .012, d1 + .012, .25)
        pane_panel(glass, x0 + .075, x1 - .075, bottom, top, d0 - .166, d1 - .166, .018)
        for fraction in (.24, .49, .74):
            z = bottom + (top - bottom) * fraction
            pane_panel(sash, x0 + .075, x1 - .075, z - .022, z + .022, d0 - .13, d1 - .13, .05)


def curved_head(moulding, frame, upper):
    for (x0, d0), (x1, d1) in zip(frame, frame[1:]):
        path = []
        for sample in range(9):
            t = sample / 8
            path.append(world(x0 + (x1 - x0) * t, d0 + (d1 - d0) * t + .03,
                              upper + .22 * math.sin(t * math.pi)))
        moulding.add(*swept_chain(path, OUTWARD))


def fit_windows(moulding, glass, sash):
    for x0, x1, y0, y1 in LOWER_OPENINGS:
        lights = 4 if x1 - x0 > 40 else 1
        frame = [(station(x0 + (x1 - x0) * i / lights), .965) for i in range(lights + 1)]
        window_stone(moulding, glass, sash, frame, height(y1), height(y0))
    x0, x1, y0, y1 = ORIEL_OPENING
    frame = [(station(x0), 1.02), (station(738), 1.48), (station(761), 1.48), (station(x1), 1.02)]
    window_stone(moulding, glass, sash, frame, height(y1), height(y0))
    curved_head(moulding, frame, height(y0) + .142)


def support_balcony(moulding):
    section = ((.84, 18.49), (1.36, 18.49), (2.52, 19.07), (2.57, 19.19), (.84, 19.19))
    for x, width in ((-1.76, .35), (0, .28), (1.76, .35)):
        points = [world(x + side * width / 2, depth, z) for side in (-1, 1) for depth, z in section]
        sides = [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)]
        moulding.add(points, [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5), *sides])


def turned(batch, x, depth, section, sides=10):
    vertices = [world(x + radius * math.cos(t * math.tau / sides),
                      depth + radius * math.sin(t * math.tau / sides), z)
                for z, radius in section for t in range(sides)]
    faces = [tuple(reversed(range(sides))), tuple(range(len(vertices) - sides, len(vertices)))]
    for start in range(0, len(vertices) - sides, sides):
        for i in range(sides):
            a, b = start + i, start + (i + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    batch.add(vertices, faces)


def relief(ornament, moulding, metal):
    # The historic royal arms are legible at the model's viewing scale as an
    # inset shield with raised supporters. Fine carving remains simplified.
    solid(moulding, [contour(720, 779, 298, 332),
                     list(reversed(contour(724, 775, 303, 329)))], .92, 1.35)
    solid(ornament, [contour(724, 775, 303, 329)], .92, 1.17)
    shield = [(739, 310), (749.5, 308), (760, 310), (759, 321),
              (754, 326), (749.5, 328), (744, 326), (740, 321)]
    solid(moulding, [[(station(x), height(y)) for x, y in shield]], 1.15, 1.29)
    for side in (-1, 1):
        sign = (lambda x: PHOTO_AXIS + (x - PHOTO_AXIS) * side)
        supporter = [(727, 306), (732, 303), (735, 307), (734, 312), (737, 319),
                     (737, 325), (732, 323), (729, 329), (725, 327), (729, 319),
                     (726, 313), (723, 313), (724, 309), (729, 311)]
        solid(moulding, [[(station(sign(x)), height(y)) for x, y in supporter]], 1.15, 1.25)
        x = station(sign(861))
        turned(moulding, x, .97, [(height(y), r) for y, r in
               ((330, .24), (313, .24), (309, .33), (306, .33), (303, .26),
                (298, .29), (296, .20), (292, .24), (286, .13), (275, .06), (269, .105), (266, .055))])

    cap = [(725, 186), (774, 186), (775, 173), (768, 173), (760, 169), (755, 163),
           (752, 156), (747, 156), (744, 163), (739, 169), (731, 173), (724, 173)]
    solid(moulding, [[(station(x), height(y)) for x, y in cap]], -.30, 1.08)
    tip = [(height(y), radius) for y, radius in
           ((164, .14), (151, .14), (149, .235), (145, .22), (143, .15),
            (139, .13), (137, .06), (134, .085), (131, .14), (127, .08), (126, .033))]
    turned(moulding, 0, .54, tip)
    turned(metal, 0, .54, ((height(127), .027), (height(58), .021)), sides=8)
    upper_cartouche = [(742, 187), (748, 183), (756, 186), (760, 192),
                       (757, 204), (752, 211), (749, 215), (744, 209), (742, 200)]
    solid(ornament, [[(station(x), height(y)) for x, y in upper_cartouche]], .88, 1.09)


def finish(batch):
    obj = batch.finish()
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
    assert all(edge.is_manifold for edge in mesh.edges), obj.name
    assert min(face.calc_area() for face in mesh.faces) > .0000001, obj.name
    mesh.to_mesh(obj.data)
    mesh.free()
    if obj.name == PREFIX + 'central_brick':
        # The long face uses continuous metric UVs across its tessellated
        # openings, so mortar courses do not rotate at triangle boundaries.
        layer = obj.data.uv_layers.active
        for face in obj.data.polygons:
            for loop in face.loop_indices:
                x, depth, z = local(obj.data.vertices[obj.data.loops[loop].vertex_index].co)
                if abs(face.normal.dot(OUTWARD)) > .95:
                    layer.data[loop].uv = (x, z)
                elif abs(face.normal.dot(UP)) > .95:
                    layer.data[loop].uv = (x, depth)
                else:
                    layer.data[loop].uv = (depth, z)
    obj['scope'] = 'Photograph-registered front crown with estimated depth and simplified relief'
    return obj


def build_crown():
    source_glass = bpy.data.objects[GLASS_SOURCE]
    pane_indices = set().union(*target_islands(source_glass))
    material_index, = {face.material_index for face in source_glass.data.polygons
                       if set(face.vertices) <= pane_indices}
    materials.update({
        'gable_brick': bpy.data.objects[BRICK_SOURCE].data.materials[0],
        'gable_stone': bpy.data.materials[STONE],
        'gable_ornament': bpy.data.materials['SAL_Portland_stone'],
        'gable_glass': source_glass.data.materials[material_index],
        'gable_sash': bpy.data.materials['SAL_NEXT_SAL_NEXT_SAL_NEXT_SAL_V70_blue_painted_sash'],
        'gable_metal': bpy.data.materials['SAL_Dark_painted_iron'],
    })
    batches = {part: Geometry('SAL', 'central_' + part, 'gable_' + part)
               for part in ('brick', 'stone', 'ornament', 'glass', 'sash', 'metal')}
    for name, batch in batches.items():
        batch.name = PREFIX + 'central_' + name
    build_masonry(batches['brick'], batches['stone'])
    fit_windows(batches['stone'], batches['glass'], batches['sash'])
    support_balcony(batches['stone'])
    relief(batches['ornament'], batches['stone'], batches['metal'])
    return [finish(batch) for batch in batches.values()]


def hit(index, x, y):
    return index.ray_cast(world(station(x), 3, height(y)), -OUTWARD, 4.4)[0]


def verify_fit():
    brick = mesh_tree(bpy.data.objects[PREFIX + 'central_brick'])
    glass = mesh_tree(bpy.data.objects[PREFIX + 'central_glass'])
    left = [(2 * PHOTO_AXIS - x, y) for x, y in RIGHT_SCROLL[1:] if y not in (186, 199)]
    silhouette_samples = []
    for x, y in left + list(RIGHT_SCROLL[2:]):
        # Use the middle of each scroll stage to confirm both rise and fall.
        if x not in (PHOTO_AXIS, 772, 727, 810, 689, 859, 640) and y not in (186, 199, 239, 252):
            silhouette_samples.append((x, y))
    for x, y in silhouette_samples:
        assert hit(brick, x, y + 1.5) is not None, (x, y)
        assert hit(brick, x, y - 1.5) is None, (x, y)
    aperture_probes = 0
    for x0, x1, y0, y1 in LOWER_OPENINGS + (ORIEL_OPENING,):
        for u in (.13, .39, .62, .87):
            for v in (.15, .42, .83):
                x, y = x0 + (x1 - x0) * u, y0 + (y1 - y0) * v
                assert hit(brick, x, y) is None, (x, y)
                assert hit(glass, x, y) is not None, (x, y)
                aperture_probes += 1
        assert hit(brick, x0 - .6, (y0 + y1) / 2) is not None
        assert hit(brick, x1 + .6, (y0 + y1) / 2) is not None
    built = [obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX)]
    linked_replacements = 0
    for obj in built:
        original_name = obj.get('originalObject')
        if original_name:
            assert set(obj.users_collection) == set(bpy.data.objects[original_name].users_collection), obj.name
            linked_replacements += 1
    triangles = sum(len(face.vertices) - 2 for obj in built for face in obj.data.polygons)
    raised_vertices = 0
    for name in BALCONY:
        source = bpy.data.objects[name]
        copy = bpy.data.objects[PREFIX + 'registered_' + name]
        selected = balcony_vertices(source)
        delta = balcony_delta(source)
        assert copy.matrix_world == source.matrix_world and len(copy.data.vertices) == len(source.data.vertices)
        for original, revised in zip(source.data.vertices, copy.data.vertices):
            if original.index in selected:
                assert (revised.co - original.co - delta).length < .00002, name
            else:
                assert revised.co == original.co, name
        raised_vertices += len(selected)
    stone = mesh_tree(bpy.data.objects[PREFIX + 'central_stone'])
    for x in (-1.76, 0, 1.76):
        point, _, _, _ = stone.ray_cast(world(x, 2.47, 19.22), -UP, .10)
        assert point is not None and abs(point.z - 19.19) < .00002
    old_triangles = sum(len(face.vertices) - 2 for name in REMOVALS | BALCONY
                        for face in bpy.data.objects[name].data.polygons)
    assert triangles - old_triangles < 3700
    return {'restoredUpperStoreys': 1, 'openWindowGroups': 4, 'openGlazedLites': 9,
            'ogeeShoulderStages': 2, 'apertureProbes': aperture_probes,
            'silhouetteProbes': 2 * len(silhouette_samples), 'replacedBatches': len(REMOVALS | BALCONY),
            'balconyLocallyRaisedMetres': BALCONY_RISE, 'balconyVerticesRegistered': raised_vertices,
            'balconySupportProbes': 3,
            'preservedCollectionBindings': linked_replacements,
            'crownTopMetres': round(height(126), 3), 'trianglesDelta': triangles - old_triangles}


def camera_record():
    target = world(0, .9, 27.1)
    position = target + OUTWARD * 34 + RIGHT * 1.3 - UP * 3.0
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV, 'aspectRatio': 1.25}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    references = read(SOURCES)['references']
    hashes = {ref['path']: ref['sha256'] for ref in references} | {str(SOURCES.relative_to(ROOT)): sha(SOURCES)}
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    retained, remaining = trim_originals()
    balcony = fit_balcony()
    crown = build_crown()
    archive_originals()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    added = retained + balcony + crown
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 310, 'building': 'SAL', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT), 'fit': fit,
        'addedObjects': [obj.name for obj in added], 'archivedObjects': list(REMOVALS | BALCONY), 'changedObjects': [],
        'sourceHashes': hashes, 'photographs': references, 'camera': camera_record(), 'remainingSourceFaces': remaining,
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in added},
        'newMaterialGraphs': {}, 'replacementMaterialBindings': {obj.name: [m.name for m in obj.data.materials] for obj in added},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in retained + balcony},
        'scope': read(SOURCES)['limitations']})
    print('SAL310_GABLE_SAVED', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    collection = bpy.data.collections[COLLECTION]
    scene = review_scene(collection, {'frame': {'right': list(RIGHT), 'outward': list(OUTWARD)}})
    camera = camera_record()
    scene.camera.location = camera['blenderPosition']
    target = Vector(camera['blenderTarget'])
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = math.radians(FOV)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1100, 880
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.77, .79, .82, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .63
    views = {}
    for label in ('before', 'after'):
        if label == 'after':
            bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
            with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
                assert set(library.objects) == set(audit['addedObjects'])
                loaded.objects = audit['addedObjects']
            for obj in loaded.objects:
                for index, material_name in enumerate(audit['replacementMaterialBindings'][obj.name]):
                    obj.data.materials[index] = bpy.data.materials[material_name]
                source_name = obj.get('originalObject')
                destinations = bpy.data.objects[source_name].users_collection if source_name else (collection,)
                for destination in destinations:
                    destination.objects.link(obj)
                assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
                if obj.get('originalObject') in REMOVALS:
                    source = bpy.data.objects[obj['originalObject']]
                    indices = removed_faces(source, target_islands(source))
                    assert verify_remainder(source, obj, indices) == audit['remainingSourceFaces'][source.name]
            archive_originals()
            assert verify_fit() == audit['fit']
            bpy.context.window.scene = scene
        path = OUT / f'{label}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-sal-central-gable-reopen', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views, 'camera': camera,
    })
    print('SAL310_CENTRAL_GABLE_REOPENED', flush=True)


if __name__ == '__main__':
    build()

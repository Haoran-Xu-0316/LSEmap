"""Restore the photo-registered Garrick doors on Columbia House's Houghton face."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v307-verified/LSE_campus_detailed_v307.blend'
BASE_SHA = '5d5afa1009470d194efa57bf0d95723cbfe5d4e82a386a7c8806e3459b52d645'
OUT = ROOT / 'result/blender/columbia-garrick308'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/columbia-garrick308/sources.json'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = 'COL_EXTERIOR'
WALL = 'COL252_FINISH_COL249_Houghton_perforated_wall'
BACKING = 'COL249_Houghton_closed_backing'
INFILL = 'COL249_Houghton_opaque_ground_infill'
JOINERY = 'COL252_FINISH_COL249_Houghton_joinery'
RETAINED_INFILL = 'COL308_retained_Houghton_ground_infill'
RETAINED_JOINERY = 'COL308_retained_Houghton_joinery'
DOOR = 'COL308_Garrick_silver_doors_and_circular_pulls'
GLASS = 'COL308_Garrick_clear_door_glass'
HEADER = 'COL308_Garrick_charcoal_fascia'
BADGE = 'COL308_Garrick_red_badge'
LOGO = 'COL308_Garrick_LSE_lettering'
LETTERS = 'COL308_Garrick_white_lettering'
UP = Vector((0, 0, 1))
CLEAR_WIDTH = 1.72
DOOR_HEAD = 2.58
RAILS = (.85, 1.60)
FOV = 44
BADGE_HALF_WIDTH = .132
LETTER_WIDTH = 1.0
LETTER_GAP = .068


def frontage():
    record = next(item for item in read(SITE)['buildings'] if item['code'] == 'COL')
    ring, = record['rings']
    start, end = (Vector((*ring[index], 0)) for index in (12, 13))
    tangent = (end - start).normalized()
    return start, tangent, UP.cross(tangent)


def point(frame, station, depth, height):
    start, tangent, outward = frame
    return start + tangent * station + outward * depth + UP * height


def face_bounds(obj, face, frame):
    start, tangent, outward = frame
    points = [obj.matrix_world @ obj.data.vertices[index].co - start for index in face.vertices]
    return tuple((min(p.dot(axis) for p in points), max(p.dot(axis) for p in points))
                 for axis in (tangent, outward, UP))


def opening(frame):
    infill = bpy.data.objects[INFILL]
    selected = [face for face in infill.data.polygons if face_bounds(infill, face, frame)[2][0] < .025]
    assert len(infill.data.polygons) == 8 and [face.index for face in selected] == [1]
    horizontal, depth, vertical = face_bounds(infill, selected[0], frame)
    assert 19.34 < horizontal[0] < 19.36 and 21.08 < horizontal[1] < 21.10
    assert all(abs(value + .14) < .00002 for value in depth)
    assert abs(vertical[0] - .02) < .00001 and abs(vertical[1] - 3.5772) < .0001
    return selected[0].index, horizontal, vertical


def joinery_in_opening(frame, horizontal, vertical):
    original = bpy.data.objects[JOINERY]
    inside = set()
    for face in original.data.polygons:
        x, depth, z = face_bounds(original, face, frame)
        if (horizontal[0] - .0002 <= x[0] and x[1] <= horizontal[1] + .0002
                and vertical[0] - .0002 <= z[0] and z[1] <= vertical[1] + .0002
                and -.161 <= depth[0] <= depth[1] <= .020):
            inside.add(face.index)
    assert 40 <= len(inside) <= 200 and 10254 in inside and 10272 in inside, len(inside)
    return inside


def face_signature(obj, skip=()):
    """Compare retained corners, material indices, normals and every UV channel."""
    mesh = obj.data
    records = []
    for face in mesh.polygons:
        if face.index in skip:
            continue
        corners = [tuple(mesh.vertices[mesh.loops[index].vertex_index].co)
                   + tuple(value for layer in mesh.uv_layers for value in layer.data[index].uv)
                   for index in face.loop_indices]
        start = min(range(len(corners)), key=corners.__getitem__)
        records.append((face.material_index, face.use_smooth, tuple(corners[start:] + corners[:start])))
    return sorted(records)


def trimmed_clone(source, name, faces):
    edited = source.copy()
    edited.data = source.data.copy()
    edited.name = edited.data.name = name
    edited['originalObject'] = source.name
    edited['webGeometrySource'] = geometry_policy_name(source)
    mesh = bmesh.new()
    mesh.from_mesh(edited.data)
    mesh.faces.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.faces[index] for index in sorted(faces)], context='FACES')
    mesh.to_mesh(edited.data)
    mesh.free()
    edited.data.update()
    bpy.data.collections[COLLECTION].objects.link(edited)
    return edited


def finish_material(name, color, roughness, metallic=0, transmission=0, opacity=None):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.diffuse_color = (*color, 1)
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = material.diffuse_color
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Transmission Weight'].default_value = transmission
    if opacity is not None:
        material['webOpacity'] = opacity
        material['webClosedGlazing'] = True
    return material


def group(name, material):
    materials[name] = material
    return Geometry('COL', name, name)


def box(mesh, frame, x0, x1, d0, d1, z0, z1):
    angle = math.atan2(frame[1].y, frame[1].x)
    mesh.box(point(frame, (x0 + x1) / 2, (d0 + d1) / 2, (z0 + z1) / 2),
             (x1 - x0, d1 - d0, z1 - z0), angle)


def closed_pull(mesh, frame, station, side):
    radius, tube_radius, depth, height = .173, .0135, -.024, 1.08
    segments, cross_section = 10, 6
    vertices = []
    for step in range(segments + 1):
        angle = -math.pi / 2 + math.pi * step / segments
        for section in range(cross_section):
            twist = math.tau * section / cross_section
            ring = radius + tube_radius * math.cos(twist)
            vertices.append(point(frame, station + side * ring * math.cos(angle),
                                  depth + tube_radius * math.sin(twist), height + ring * math.sin(angle)))
    faces = [(row * cross_section + sector, row * cross_section + (sector + 1) % cross_section,
              (row + 1) * cross_section + (sector + 1) % cross_section,
              (row + 1) * cross_section + sector)
             for row in range(segments) for sector in range(cross_section)]
    faces.extend((tuple(reversed(range(cross_section))), tuple(range(segments * cross_section, len(vertices)))))
    mesh.add(vertices, faces if side > 0 else [tuple(reversed(face)) for face in faces])
    for z in (height - radius, height + radius):
        box(mesh, frame, station - .012, station + .012, -.119, depth, z - .0135, z + .0135)


def completed(mesh, name):
    obj = mesh.finish()
    obj.name = obj.data.name = name
    for modifier in tuple(obj.modifiers):
        obj.modifiers.remove(modifier)
    oriented = bmesh.new()
    oriented.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(oriented, faces=list(oriented.faces))
    oriented.to_mesh(obj.data)
    oriented.free()
    obj.data.update()
    return obj


def fascia_text(frame, badge_station):
    original = bpy.data.objects['COL_V100_vector_logo']
    logo = original.copy()
    logo.data = original.data.copy()
    logo.name = logo.data.name = LOGO
    reference = bpy.data.objects['COL_V99_garrick_lettering'].matrix_world.to_3x3()
    logo_right, logo_outward = reference.col[0].normalized(), reference.col[2].normalized()
    coords = [(vertex.co.dot(logo_right), vertex.co.dot(logo_outward), vertex.co.z)
              for vertex in logo.data.vertices]
    bounds = [(min(v[i] for v in coords), max(v[i] for v in coords)) for i in range(3)]
    for vertex, (x, d, z) in zip(logo.data.vertices, coords):
        tx, td, tz = ((v - a) / (b - a) for v, (a, b) in zip((x, d, z), bounds))
        vertex.co = point(frame, badge_station - (tx - .5) * .182, -.115 + td * .003, 2.99 + tz * .228)
    collection = bpy.data.collections[COLLECTION]
    collection.objects.link(logo)
    wording = bpy.data.curves.new(LETTERS, 'FONT')
    wording.body = 'GARRICK'
    wording.align_x = wording.align_y = 'CENTER'
    wording.size = .34
    wording.resolution_u = 4
    wording.materials.append(original.data.materials[0])
    preview = bpy.data.objects.new(LETTERS, wording)
    collection.objects.link(preview)
    text_station = badge_station - BADGE_HALF_WIDTH - LETTER_GAP - LETTER_WIDTH / 2
    preview.location = point(frame, text_station, -.123, 3.10)
    preview.rotation_euler = Matrix((-frame[1], UP, frame[2])).transposed().to_euler()
    bpy.context.view_layer.update()
    wording.size *= LETTER_WIDTH / preview.dimensions.x
    bpy.context.view_layer.update()
    assert abs(preview.dimensions.x - LETTER_WIDTH) < .00002
    mesh = bpy.data.meshes.new_from_object(preview.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    mesh.transform(preview.matrix_world)
    bpy.data.objects.remove(preview, do_unlink=True)
    bpy.data.curves.remove(wording)
    mesh.name = LETTERS
    letters = bpy.data.objects.new(LETTERS, mesh)
    letters['body'] = 'GARRICK'
    collection.objects.link(letters)
    return [logo, letters]


def build_door(frame, horizontal, vertical):
    s0, s1 = horizontal
    bottom, top = vertical
    centre = (s0 + s1) / 2
    near, far = centre - CLEAR_WIDTH / 2, centre + CLEAR_WIDTH / 2
    metal = finish_material('COL308_satin_aluminium', (.44, .45, .44), .31, .62)
    clear = finish_material('COL308_neutral_door_glass', (.58, .63, .60), .105, transmission=.84, opacity=.22)
    charcoal = finish_material('COL308_charcoal_sign_finish', (.021, .024, .025), .58)
    red = bpy.data.materials['COL_V99_garrick_logo_red']
    door, glass, header, badge = [group(name, mat) for name, mat in zip((DOOR, GLASS, HEADER, BADGE),
                                                                    (metal, clear, charcoal, red))]
    box(door, frame, s0 - .027, near, -.208, -.075, bottom, DOOR_HEAD)
    box(door, frame, far, s1 + .027, -.208, -.075, bottom, DOOR_HEAD)
    box(door, frame, near, far, -.206, -.075, DOOR_HEAD - .046, DOOR_HEAD)
    box(door, frame, near, far, -.207, -.075, bottom, bottom + .018)
    for start, end in ((near + .004, centre - .004), (centre + .004, far - .004)):
        stile = .048
        bottom_rail, top_rail = bottom + .082, DOOR_HEAD - .106
        for edge0, edge1 in ((start, start + stile), (end - stile, end)):
            box(door, frame, edge0, edge1, -.197, -.102, bottom + .021, DOOR_HEAD - .050)
        for z0, z1 in ((bottom + .021, bottom_rail), *((z - .025, z + .025) for z in RAILS),
                       (top_rail, DOOR_HEAD - .050)):
            box(door, frame, start + stile, end - stile, -.197, -.102, z0, z1)
        for z0, z1 in zip((bottom_rail, *(z + .025 for z in RAILS)),
                          (*(z - .025 for z in RAILS), top_rail)):
            box(glass, frame, start + stile, end - stile, -.158, -.145, z0, z1)
    for side in (-1, 1):
        closed_pull(door, frame, centre + side * .028, side)
    box(header, frame, s0, s1, -.248, -.128, DOOR_HEAD, top)
    badge_station = s1 - .278
    box(badge, frame, badge_station - BADGE_HALF_WIDTH, badge_station + BADGE_HALF_WIDTH, -.129, -.118, 2.972, 3.236)
    parts = [completed(mesh, name) for mesh, name in zip((door, glass, header, badge), (DOOR, GLASS, HEADER, BADGE))]
    parts.extend(fascia_text(frame, badge_station))
    return parts, [metal, clear, charcoal]


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in obj.data.vertices],
                                [face.vertices[:] for face in obj.data.polygons])


def triangle_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def verify_fit():
    frame = frontage()
    index, (s0, s1), (bottom, top) = opening(frame)
    original_infill, original_joinery = (bpy.data.objects[name] for name in (INFILL, JOINERY))
    remaining_infill, remaining_joinery = (bpy.data.objects[name] for name in (RETAINED_INFILL, RETAINED_JOINERY))
    carved = joinery_in_opening(frame, (s0, s1), (bottom, top))
    assert original_infill.hide_render and original_joinery.hide_render
    assert face_signature(remaining_infill) == face_signature(original_infill, {index})
    assert face_signature(remaining_joinery) == face_signature(original_joinery, carved)
    door, glass, header, badge, logo, letters = (bpy.data.objects[key] for key in (DOOR, GLASS, HEADER, BADGE, LOGO, LETTERS))
    centre = (s0 + s1) / 2
    for replacement, original in ((remaining_infill, original_infill), (remaining_joinery, original_joinery)):
        assert replacement.matrix_world == original.matrix_world
        assert replacement['originalObject'] == original.name
    assert glass['component_count'] == 6 and letters['body'] == 'GARRICK'
    lettering_stations = [(vertex.co - frame[0]).dot(frame[1]) for vertex in letters.data.vertices]
    badge_stations = [(vertex.co - frame[0]).dot(frame[1]) for vertex in badge.data.vertices]
    assert abs(min(badge_stations) - max(lettering_stations) - LETTER_GAP) < .008
    assert s0 + .10 < min(lettering_stations) < max(badge_stations) < s1 - .10

    def cast(mesh, s, h):
        return mesh.ray_cast(point(frame, s, .5, h), -frame[2], 1.2)

    openings = [tree(bpy.data.objects[name]) for name in (WALL, BACKING, DOOR, GLASS, HEADER)]
    wall, backing, joinery, glazing, sign = openings
    for station in (centre - CLEAR_WIDTH / 4, centre + CLEAR_WIDTH / 4):
        for height in (.45, 1.23, 1.97):
            assert cast(wall, station, height)[0] is None
            assert cast(joinery, station, height)[0] is None
            _, normal, face, glass_distance = cast(glazing, station, height)
            assert face is not None and normal.dot(frame[2]) > .999
            assert abs(glass_distance - .645) < .00002
            assert abs(cast(backing, station, height)[3] - 1.10) < .00002
        for height in RAILS:
            assert cast(joinery, station, height)[0] is not None
            assert cast(glazing, station, height)[0] is None
        assert cast(sign, station, 3.36)[0] is not None and cast(wall, station, 3.36)[0] is None

    jamb_margin = (s1 - s0 - CLEAR_WIDTH) / 2
    assert .008 < jamb_margin < .009
    for sign_side in (-1, 1):
        distance = cast(joinery, centre + sign_side * (CLEAR_WIDTH / 2 + jamb_margin / 2), .53)[3]
        assert abs(distance - .575) < .00002
        assert cast(joinery, centre + sign_side * (CLEAR_WIDTH / 2 - .003), .53)[0] is None
    material = glass.data.materials[0]
    assert material['webClosedGlazing'] and material['webOpacity'] == .22
    shader = material.node_tree.nodes.get('Principled BSDF')
    assert abs(shader.inputs['Transmission Weight'].default_value - .84) < .00001
    former = sum(triangle_count(obj) for obj in (original_infill, original_joinery))
    current = sum(triangle_count(obj) for obj in (remaining_infill, remaining_joinery, door, glass, header, badge, logo, letters))
    return {'stoneApertureWidthM': round(s1 - s0, 5), 'clearJambWidthM': CLEAR_WIDTH,
            'thresholdHeightM': round(bottom, 5), 'fasciaTopHeightM': round(top, 5), 'glazedPanes': 6,
            'doorRails': 4, 'circularPullHalves': 2, 'retainedGroundInfillFaces': len(remaining_infill.data.polygons),
            'replacedJoineryFaces': len(carved), 'glazingAndBackWallRays': 6, 'railRays': 4, 'fasciaRays': 2,
            'badgeLetterGapM': round(min(badge_stations) - max(lettering_stations), 5),
            'addedTriangles': current - former, 'webOpacity': .22, 'nativeTransmission': .84}


def camera_record():
    frame = frontage()
    _, (s0, s1), _ = opening(frame)
    target = point(frame, (s0 + s1) / 2 - .3, 0, 1.92)
    position = target + frame[2] * 6.15 + frame[1] * 2.45 + UP * .14
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV, 'aspectRatio': 1.25}


def protected_objects():
    return {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].all_objects
            if not obj.name.startswith('COL308_')}


def archive_sources():
    for name in (INFILL, JOINERY):
        original = bpy.data.objects[name]
        original.hide_render = True
        set_layer_hidden(original, True)
    bpy.context.view_layer.update()


def build():
    assert not COMPONENT.exists() and sha(BASE) == BASE_SHA
    refs = read(SOURCES)['references']
    hashes = {ref['path']: ref['sha256'] for ref in refs}
    hashes.update({str(path.relative_to(ROOT)): sha(path) for path in (SOURCES, SITE)})
    assert all(sha(ROOT / path) == checksum for path, checksum in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    protected = protected_objects()
    frame = frontage()
    index, horizontal, vertical = opening(frame)
    edited = [trimmed_clone(bpy.data.objects[INFILL], RETAINED_INFILL, {index}),
              trimmed_clone(bpy.data.objects[JOINERY], RETAINED_JOINERY, joinery_in_opening(frame, horizontal, vertical))]
    door, new_materials = build_door(frame, horizontal, vertical)
    edited.extend(door)
    archive_sources()
    fit = verify_fit()
    current = protected_objects()
    assert protected == current, sorted(name for name in protected.keys() | current.keys() if protected.get(name) != current.get(name))
    assert fit['addedTriangles'] < 1900, [(obj.name, triangle_count(obj)) for obj in edited]
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(edited), fake_user=True, compress=True)
    write(OUT / 'audit.json', {'version': 308, 'building': 'COL', 'destinationCollection': COLLECTION,
          'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
          'fit': fit, 'addedObjects': sorted(obj.name for obj in edited), 'archivedObjects': [INFILL, JOINERY],
          'changedObjects': [], 'sourceHashes': hashes, 'photographs': refs, 'camera': camera_record(),
          'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in edited},
          'newMaterialGraphs': {item.name: material_fingerprint(item) for item in new_materials},
          'replacementMaterialBindings': {obj.name: [item.name for item in obj.data.materials] for obj in edited},
          'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in edited if 'webGeometrySource' in obj},
          'protectedObjects': protected,
          'scope': 'Photo-matched secondary Garrick entrance on Houghton Street. Existing stone aperture and interior recess backdrop retained. Hardware dimensions, door heights and optical finish are photo estimates.'})
    print('COL_GARRICK308_SAVED', fit, flush=True)


def configure_review():
    scene = bpy.data.scenes['12_COL_DETAIL_REVIEW']
    bpy.context.window.scene = scene
    spec = camera_record()
    camera = scene.camera.copy()
    camera.data = scene.camera.data.copy()
    scene.collection.objects.link(camera)
    camera.location = spec['blenderPosition']
    camera.rotation_euler = (Vector(spec['blenderTarget']) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'PERSP'
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.angle_y = math.radians(FOV)
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 3
    scene.render.resolution_x, scene.render.resolution_y = 900, 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    return scene


def render(scene, name):
    path = OUT / f'{name}.png'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return path


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert protected_objects() == audit['protectedObjects']
    scene = configure_review()
    before = render(scene, 'before')
    with bpy.data.libraries.load(str(COMPONENT)) as (source, loaded):
        assert sorted(source.objects) == audit['addedObjects']
        loaded.objects = audit['addedObjects']
    for obj in loaded.objects:
        for index, material in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material]
        bpy.data.collections[COLLECTION].objects.link(obj)
    archive_sources()
    for obj in loaded.objects:
        assert obj.name in scene.objects and not obj.hide_get(), obj.name
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name], obj.name
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name, digest in audit['newMaterialGraphs'].items())
    assert verify_fit() == audit['fit'] and protected_objects() == audit['protectedObjects']
    after = render(scene, 'after')
    write(OUT / 'fresh-process-verification.json', {'status': 'passed-columbia-garrick-door-reopen',
          'freshBlenderProcess': True, 'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
          'fit': audit['fit'], 'camera': audit['camera'], 'protectedExteriorObjects': len(audit['protectedObjects']),
          'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)}})
    print('COL_GARRICK308_REOPENED', flush=True)


if __name__ == '__main__':
    build()

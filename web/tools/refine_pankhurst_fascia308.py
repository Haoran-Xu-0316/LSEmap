"""Match the photographed silver fascia on the first Pankhurst return."""

import hashlib
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import refine_pankhurst_return307 as previous
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = previous.ROOT
BASE = ROOT / 'result/blender/v307-verified/LSE_campus_detailed_v307.blend'
BASE_SHA = '5d5afa1009470d194efa57bf0d95723cbfe5d4e82a386a7c8806e3459b52d645'
OUT = ROOT / 'result/blender/pankhurst-fascia308'
COMPONENT = OUT / 'component.blend'
COLLECTION = previous.COLLECTION
FASCIA = 'PAN_D3_ground_head'
RETURN = 'PAN308_silver_return_fascia'
TRIM = 'PAN308_yellow_return_edge'
FINISH = 'PAN308_silver_screen_over_backing'
IMAGE = 'PAN308_expanded_silver_tile'
UV = 'PAN308_ScreenMetric'
YELLOW = 'PAN_EXTERIOR170_yellow_canopy_finish'
PITCH = .09
SIZE = 64
FRONT = .21
LOWER = 3.8
UPPER = 4.4
TRIM_HEIGHT = .032
TRIM_PROJECTION = .009
TRIM_INSET = .02
GROUND_PLAN = ROOT / 'data/collections/cbg-structure223/ground-plan-rshp.jpg'
REGISTRATION = ROOT / 'result/blender/cbg-georegistration202/registration.json'


def return_frame():
    start, corner, _ = previous.corners()
    tangent, normal = previous.axes(start, corner)
    return start, tangent, normal, (corner - start).length


def position(station, offset, height):
    start, tangent, normal, _ = return_frame()
    return start + tangent * station + normal * offset + previous.UP * height


def projected(point, start, tangent, normal):
    local = point - start
    return local.dot(tangent), local.dot(normal), local.z


def target_face(obj):
    start, tangent, normal, length = return_frame()
    candidates = []
    expected = [(x, FRONT, z) for x in (0, length) for z in (LOWER, UPPER)]
    for face in obj.data.polygons:
        points = sorted(projected(obj.matrix_world @ obj.data.vertices[i].co, start, tangent, normal)
                        for i in face.vertices)
        if len(points) == len(expected) and all(abs(a - b) < .0001
                                                for point, reference in zip(points, expected)
                                                for a, b in zip(point, reference)):
            candidates.append(face)
    face, = candidates
    assert (obj.matrix_world.to_3x3() @ face.normal).normalized().dot(normal) > .999
    return face


def texture_bytes():
    """A periodic silver/backing colour study with soft diamond boundaries."""
    steel = (190, 193, 193)
    backing = (100, 103, 105)
    rows = []
    for y in range(SIZE):
        row = bytearray([0])
        band, vertical = divmod(2 * (y + .5) / SIZE, 1)
        centre = .25 if band == 0 else .75
        for x in range(SIZE):
            horizontal = ((x + .5) / SIZE - centre + .5) % 1 - .5
            diamond = abs(horizontal) / .35 + abs(vertical - .5) / .31
            opening = min(1, max(0, (1.08 - diamond) / .18))
            row.extend(round(silver + (dark - silver) * opening) for silver, dark in zip(steel, backing))
        rows.append(bytes(row))

    def chunk(kind, payload):
        return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', zlib.crc32(kind + payload))

    header = struct.pack('>IIBBBBB', SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'sRGB', b'\0') +
            chunk(b'IDAT', zlib.compress(b''.join(rows), 9)) + chunk(b'IEND', b''))


def finish(source):
    raw = texture_bytes()
    with tempfile.TemporaryDirectory(prefix='pankhurst-fascia308-') as directory:
        path = Path(directory) / f'{IMAGE}.png'
        path.write_bytes(raw)
        image = bpy.data.images.load(str(path), check_existing=False)
        image.name = IMAGE
        image.colorspace_settings.name = 'sRGB'
        image.pack()
        image.filepath = f'//{path.name}'
    assert bytes(image.packed_file.data) == raw
    material = source.copy()
    material.name = FINISH
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = next(node for node in nodes if node.type == 'BSDF_PRINCIPLED')
    texture = nodes.new('ShaderNodeTexImage')
    texture.image = image
    texture.extension = 'REPEAT'
    texture.interpolation = 'Linear'
    coordinates = nodes.new('ShaderNodeUVMap')
    coordinates.uv_map = UV
    links.new(coordinates.outputs['UV'], texture.inputs['Vector'])
    links.new(texture.outputs['Color'], shader.inputs['Base Color'])
    shader.inputs['Roughness'].default_value = .48
    material['webBaseColorMap'] = True
    material['webBaseColorUV'] = UV
    material['finishScope'] = 'Original periodic tone study of the photographed expanded silver fascia over its retained solid backing'
    return material


def make_fascia(original, material):
    clone = original.copy()
    clone.name = RETURN
    clone.data = original.data.copy()
    clone.data.name = RETURN
    clone['originalObject'] = original.name
    clone['webGeometrySource'] = geometry_policy_name(original)
    clone.data.materials.append(material)
    face = target_face(original)
    clone.data.polygons[face.index].material_index = len(original.data.materials)

    start, tangent, normal, _ = return_frame()
    layer = clone.data.uv_layers.new(name=UV)
    for index in face.loop_indices:
        point = original.matrix_world @ original.data.vertices[original.data.loops[index].vertex_index].co
        station, _, height = projected(point, start, tangent, normal)
        layer.data[index].uv = station / PITCH, (height - LOWER) / PITCH
    layer.active_render = True
    return clone


def make_edge():
    _, _, _, length = return_frame()
    vertices = [position(x, d, z) for x in (TRIM_INSET, length - TRIM_INSET)
                for d in (FRONT - .001, FRONT + TRIM_PROJECTION)
                for z in (LOWER, LOWER + TRIM_HEIGHT)]
    # (tangent, outward, up) is left-handed in this facade coordinate frame.
    faces = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4),
             (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]
    mesh = bpy.data.meshes.new(TRIM)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(bpy.data.materials[YELLOW])
    return bpy.data.objects.new(TRIM, mesh)


def attach(objects):
    for obj in objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
    source = bpy.data.objects[FASCIA]
    source.hide_render = True
    set_layer_hidden(source, True)
    bpy.context.view_layer.update()


def protected_state():
    names = (previous.REPLACEMENT, previous.MULLIONS, *previous.DOORS,
             previous.PARTY_WALL, previous.CBG_GLASS, 'PAN_EXTERIOR170_yellow_canopy_soffit')
    return {name: object_fingerprint(bpy.data.objects[name]) for name in names}


def image_record():
    image = bpy.data.images[IMAGE]
    raw = bytes(image.packed_file.data)
    assert raw == texture_bytes() and tuple(image.size) == (SIZE, SIZE)
    assert image.colorspace_settings.name == 'sRGB'
    return {'name': IMAGE, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
            'width': SIZE, 'height': SIZE, 'colourSpace': 'sRGB', 'repeatMetres': PITCH,
            'purpose': 'Photo-guided silver diamond contrast on the retained opaque fascia backing; no photographic pixels'}


def verify_fit():
    source, edited, trim = (bpy.data.objects[name] for name in (FASCIA, RETURN, TRIM))
    assert source.hide_render and not edited.hide_render and not trim.hide_render
    assert edited.users_collection == trim.users_collection == source.users_collection == (bpy.data.collections[COLLECTION],)
    assert source.matrix_world == edited.matrix_world
    assert previous.geometry(source.data)[:-1] == previous.geometry(edited.data)[:-1]
    assert not source.data.uv_layers and list(edited.data.uv_layers.keys()) == [UV]
    face = target_face(source)
    assert list(edited.data.materials) == list(source.data.materials) + [bpy.data.materials[FINISH]]
    assert all(edited.data.polygons[polygon.index].material_index ==
               (len(source.data.materials) if polygon.index == face.index else polygon.material_index)
               for polygon in source.data.polygons)
    material = edited.data.materials[-1]
    sampler = next(node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE')
    assert sampler.image.name == IMAGE and sampler.extension == 'REPEAT' and sampler.interpolation == 'Linear'
    image = image_record()

    start, tangent, normal, length = return_frame()
    layer = edited.data.uv_layers[UV]
    assert layer.active_render
    for index in face.loop_indices:
        point = source.matrix_world @ source.data.vertices[source.data.loops[index].vertex_index].co
        station, _, height = projected(point, start, tangent, normal)
        uv = Vector((station / PITCH, (height - LOWER) / PITCH))
        assert (layer.data[index].uv - uv).length < .0001

    fascia_tree, trim_tree = (previous.mesh_tree(obj) for obj in (edited, trim))
    for ratio in (.01, .1, .3, .5, .7, .9, .99):
        station = ratio * length
        for height in (LOWER + .065, (LOWER + UPPER) / 2, UPPER - .01):
            point = position(station, FRONT + .4, height)
            _, hit_normal, index, distance = fascia_tree.ray_cast(point, -normal, .5)
            assert index == face.index and abs(distance - .4) < .0001 and hit_normal.dot(normal) > .999
            assert trim_tree.ray_cast(point, -normal, .5)[0] is None
        point = position(station, FRONT + .4, LOWER + TRIM_HEIGHT / 2)
        _, hit_normal, _, distance = trim_tree.ray_cast(point, -normal, .5)
        assert abs(distance - (.4 - TRIM_PROJECTION)) < .0001 and hit_normal.dot(normal) > .999
    assert list(trim.data.materials) == [bpy.data.materials[YELLOW]]
    trim.data.calc_loop_triangles()
    assert len(trim.data.loop_triangles) == 12
    glass = bpy.data.objects[previous.REPLACEMENT]
    optics = previous.optical_state(glass.data.materials[-1])
    assert optics['webOpacity'] == .88 and optics['closedShell']
    return {'matchedFace': face.index, 'retainedOtherFaces': len(source.data.polygons) - 1,
            'returnLengthM': round(length, 5), 'fasciaProbeCount': 21, 'trimProbeCount': 7,
            'trimHeightM': TRIM_HEIGHT, 'addedTriangles': len(trim.data.loop_triangles),
            'packedTextureBytes': image['bytes'], 'glassOptics': optics}


def photograph_evidence():
    return previous.source_evidence()[:2]


def boundary_evidence():
    registration = read(REGISTRATION)
    scale = registration['scale_bar']['metres_per_pixel']
    fit = registration['fixed_true_scale_similarity']
    rotation = fit['rotation_row_matrix_after_y_flip']
    translation = fit['translation_world']
    _, first, second = previous.corners()
    pixels = []
    for point in (first, second):
        local = (point.x - translation[0], point.y - translation[1])
        pixels.append([round(sum(a * b for a, b in zip(local, row)) / scale * sign, 2)
                       for row, sign in zip(rotation, (1, -1))])
    assert all((Vector(point) - Vector(expected)).length < .03
               for point, expected in zip(pixels, ((1099.74, 900.61), (915.97, 877.54))))
    return {'examinedPlan': str(GROUND_PLAN.relative_to(ROOT)), 'projectedEdgePixel': pixels,
            'registrationRmsM': fit['rms_metres'], 'registrationMaxM': fit['max_residual_metres'],
            'routeEvidence': 'https://www.accessable.co.uk/london-school-of-economics/access-guides/route-plan-3-pankhurst-house-fawcett-house-pethick-lawrence-house-to-the-lionel-robbins-building',
            'interpretation': 'The examined edge follows the CBG adjacency. The documented level transition and registration uncertainty leave the five-bay frontage unresolved.',
            'nativeProbes': previous.second_wall_registration()}


def build():
    assert not COMPONENT.exists() and sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    photographs = photograph_evidence()
    boundary = boundary_evidence()
    protected = protected_state()
    source = bpy.data.objects[FASCIA]
    material = finish(source.data.materials[target_face(source).material_index])
    fascia = make_fascia(source, material)
    trim = make_edge()
    attach((fascia, trim))
    fit = verify_fit()
    assert protected_state() == protected and sha(BASE) == BASE_SHA
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {fascia, trim}, fake_user=True, compress=True)
    hashes = {photo['path']: photo['sha256'] for photo in photographs}
    hashes.update({str(path.relative_to(ROOT)): sha(path) for path in (GROUND_PLAN, REGISTRATION, previous.SITE)})
    write(OUT / 'audit.json', {
        'version': 308, 'building': 'PAN', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'addedObjects': [RETURN, TRIM], 'archivedObjects': [FASCIA], 'changedObjects': [],
        'fit': fit, 'photographs': photographs, 'sourceHashes': hashes, 'protectedObjects': protected,
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in (fascia, trim)},
        'newMaterialGraphs': {FINISH: material_fingerprint(material)}, 'generatedImage': image_record(),
        'replacementMaterialBindings': {obj.name: [mat.name for mat in obj.data.materials] for obj in (fascia, trim)},
        'webGeometrySources': {RETURN: fascia['webGeometrySource']},
        'boundaryEvidence': boundary, 'camera': previous.camera_record(),
        'scope': 'Photographed silver diamond contrasts and a narrow yellow edge on the first Pankhurst return. The physical mesh aperture size, trim dimensions and finish are estimates.',
    })
    print('PAN_FASCIA308_SAVED', fit, flush=True)


def render(scene, label, wide=False):
    record = previous.camera_record()
    camera = scene.camera
    camera.location = record['blenderPosition']
    target = Vector(record['blenderTarget'])
    if wide:
        camera.location = target + (camera.location - target) * 2.5 + previous.UP * 4
        target += previous.UP * 3
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    path = OUT / f'{label}.png'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return path


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == checksum for path, checksum in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert protected_state() == audit['protectedObjects'] and boundary_evidence() == audit['boundaryEvidence']
    scene = previous.review_camera()
    views = [render(scene, 'before'), render(scene, 'overview-before', wide=True)]
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert set(library.objects) == {RETURN, TRIM}
        loaded.objects = [RETURN, TRIM]
    for obj in loaded.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
    attach(loaded.objects)
    assert all(obj.name in scene.objects and not obj.hide_get() for obj in loaded.objects)
    assert {obj.name: object_fingerprint(obj) for obj in loaded.objects} == audit['addedFingerprints']
    assert material_fingerprint(bpy.data.materials[FINISH]) == audit['newMaterialGraphs'][FINISH]
    assert verify_fit() == audit['fit'] and image_record() == audit['generatedImage']
    assert protected_state() == audit['protectedObjects']
    views.extend((render(scene, 'after'), render(scene, 'overview-after', wide=True)))
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-pankhurst-fascia-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'generatedImage': image_record(), 'camera': audit['camera'],
        'views': {str(path.relative_to(ROOT)): sha(path) for path in views},
    })
    print('PAN_FASCIA308_REOPENED', flush=True)


if __name__ == '__main__':
    build()

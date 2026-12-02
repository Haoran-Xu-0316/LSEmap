"""Fit the pale ridge and verge finishes on Parish Hall's four street dormers."""

import sys
from pathlib import Path
from typing import NamedTuple

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_parish_dormer_gables307 import OUT as GABLES_OUT, frames, verify_fit as verify_gables
from refine_parish_dormer_tiles307 import (BASE, BASE_SHA, COLLECTION, OUT as TILES_OUT, REPLACEMENT,
                                          ROOT, SOURCE, activate, entrance_facing_slopes, geometry,
                                          render, verify_fit as verify_tiles)
from refine_portsmouth_exterior207 import material_fingerprint


OUT = ROOT / 'result/blender/parish-dormer-flashings307'
COMPONENT = OUT / 'component.blend'
RIDGETOP = 'PAR307_dormer_ridge_flashings'
SOURCE_BOARD = 'PAR_D5_dormer_bargeboard_timber'
BOARD = 'PAR307_dormer_bargeboards'
FLASHING = 'PAR307_pale_dormer_flashing'
PAINT = 'PAR307_weathered_bargeboard_paint'
TIMBER = 'PAR_V66_timber'
UP = Vector((0, 0, 1))
FLANGE = .115
THICKNESS = .009
LANDING_INSET = .003


class Ridge(NamedTuple):
    front: Vector
    rear: Vector
    near_flange: Vector
    far_flange: Vector
    outward: Vector
    near_face: int


def roof_ridges(roof):
    def edges(face_index, outward):
        face = roof.data.polygons[face_index]
        points = [roof.matrix_world @ roof.data.vertices[i].co for i in face.vertices]
        by_height = sorted(points, key=lambda point: point.z)
        front, rear = sorted(by_height[2:], key=lambda point: -point.dot(outward))
        eave = max(by_height[:2], key=lambda point: point.dot(outward))
        return front, rear, (eave - front).normalized()

    for face_index, (_, _, outward, _) in zip(entrance_facing_slopes(roof), frames(), strict=True):
        front, rear, near = edges(face_index, outward)
        far_front, far_rear, far = edges(face_index - 1, outward)
        assert (front - far_front).length < .00001 and (rear - far_rear).length < .00001
        assert 1.44 < (front - rear).length < 1.46
        assert abs(near.dot(outward)) < .00001 and abs(far.dot(outward)) < .00001
        yield Ridge(front, rear, near, far, outward, face_index)


def surface_material(name, color, roughness, metallic=0):
    entry = bpy.data.materials.new(name)
    entry.use_nodes = True
    entry.diffuse_color = (*color, 1)
    shader = entry.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = entry.diffuse_color
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return entry


def build_ridges(ridges, finish):
    materials['dormer_flashing'] = finish
    batch = Geometry('PAR', 'dormer_roof_flashings', 'dormer_flashing')
    for ridge in ridges:
        near, far = ridge.near_flange, ridge.far_flange
        underside = [far * FLANGE - UP * LANDING_INSET, far * .023 + UP * .012,
                     UP * .030, near * .023 + UP * .012, near * FLANGE - UP * LANDING_INSET]
        section = underside + [point + UP * THICKNESS for point in reversed(underside)]
        if (section[1] - section[0]).cross(section[-1] - section[0]).dot(ridge.outward) < 0:
            section.reverse()
        count = len(section)
        front = tuple(range(count))
        back = tuple(reversed(range(count, count * 2)))
        sides = [(i, i + count, (i + 1) % count + count, (i + 1) % count) for i in front]
        batch.add([end + offset for end in (ridge.front, ridge.rear) for offset in section],
                  [front, back, *sides])
    obj = batch.finish()
    obj.name = obj.data.name = RIDGETOP
    return obj


def board_finish(normal, outward):
    facing = normal.dot(outward)
    if normal.z > .55 and facing > .20:
        return 2
    if facing > .65:
        return 1
    return 0


def finish_bargeboards(source, outward, paint, flashing):
    board = source.copy()
    board.data = source.data.copy()
    board.name = board.data.name = BOARD
    board['originalObject'] = board['webGeometrySource'] = SOURCE_BOARD
    board.data.materials.append(paint)
    board.data.materials.append(flashing)
    normal_matrix = source.matrix_world.to_3x3().inverted().transposed()
    for face in board.data.polygons:
        face.material_index = board_finish((normal_matrix @ face.normal).normalized(), outward)
    bpy.data.collections[COLLECTION].objects.link(board)
    return board


def world_surface(obj):
    points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    return BVHTree.FromPolygons(points, [tuple(face.vertices) for face in obj.data.polygons])


def verify_fit():
    activate()
    roof, source, board, caps = (bpy.data.objects[name] for name in (REPLACEMENT, SOURCE_BOARD, BOARD, RIDGETOP))
    assert source.hide_render and not board.hide_render and not caps.hide_render
    assert all(obj.name in bpy.data.collections[COLLECTION].objects for obj in (board, caps))
    assert geometry(source.data) == geometry(board.data) and source.matrix_world == board.matrix_world
    props = ('name', 'type', 'width', 'segments', 'limit_method', 'affect')
    assert [tuple(getattr(modifier, key) for key in props) for modifier in source.modifiers] == [
        tuple(getattr(modifier, key) for key in props) for modifier in board.modifiers]
    assert list(board.data.materials.keys()) == [TIMBER, PAINT, FLASHING]
    assert list(caps.data.materials.keys()) == [FLASHING]
    assert all(face.material_index == 0 for face in source.data.polygons)

    roof_surface, cap_surface, board_surface = map(world_surface, (roof, caps, board))
    ridges = list(roof_ridges(roof))
    landing_inset, cap_exposure, verge_overlap = [], [], []
    for ridge in ridges:
        for fraction in (.15, .5, .85):
            for direction, face_index in ((ridge.near_flange, ridge.near_face), (ridge.far_flange, ridge.near_face - 1)):
                landing = ridge.front.lerp(ridge.rear, fraction) + direction * (FLANGE - .003)
                tile_hit, _, hit_index, _ = roof_surface.ray_cast(landing + UP * .1, -UP, .2)
                cap_base, _, _, _ = cap_surface.ray_cast(landing - UP * .1, UP, .2)
                cap_top, _, _, _ = cap_surface.ray_cast(landing + UP * .1, -UP, .2)
                assert hit_index == face_index and tile_hit is not None and cap_base is not None and cap_top is not None
                inset = tile_hit.z - cap_base.z
                exposure = cap_top.z - tile_hit.z
                assert .001 < inset < .004 and .005 < exposure < .008, (ridge.near_face, inset, exposure)
                landing_inset.append(round(inset * 1000, 2))
                cap_exposure.append(round(exposure * 1000, 2))

        contact = ridge.front - ridge.outward * .15 + ridge.near_flange * .012 + UP * .029
        board_hit, _, _, _ = board_surface.ray_cast(contact, ridge.outward, .15)
        assert board_hit is not None
        overlap = (ridge.front - board_hit).dot(ridge.outward)
        assert .01 < overlap < .08, (ridge.near_face, overlap)
        verge_overlap.append(round(overlap * 1000, 2))

    board.data.calc_loop_triangles()
    caps.data.calc_loop_triangles()
    counts = [sum(face.material_index == material for face in board.data.polygons) for material in range(3)]
    assert counts == [40, 16, 8] and len(caps.data.loop_triangles) == 144
    return {'dormers': len(ridges), 'vergeFaces': counts[2], 'paintedBargeboardFaces': counts[1],
            'addedTriangles': len(caps.data.loop_triangles), 'roofContactSamples': len(landing_inset),
            'flangeInsetMm': [min(landing_inset), max(landing_inset)],
            'flangeExposureMm': [min(cap_exposure), max(cap_exposure)], 'boardOverlapMm': verge_overlap}


def append_component(report):
    path = ROOT / report['componentPath']
    assert sha(path) == report['componentSha256']
    assert report['baselineSha256'] == BASE_SHA and report['destinationCollection'] == COLLECTION
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        assert set(source.objects) == set(report['addedObjects'])
        target.objects = report['addedObjects']
    for obj in target.objects:
        for index, name in enumerate(report['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    bpy.context.view_layer.update()
    for name in report['archivedObjects']:
        original = bpy.data.objects[name]
        original.hide_render = True
        set_layer_hidden(original, True)
    for name, expected in report['addedFingerprints'].items():
        assert object_fingerprint(bpy.data.objects[name]) == expected, name
    for name, expected in report['newMaterialGraphs'].items():
        assert material_fingerprint(bpy.data.materials[name]) == expected, name


def open_with_tiles_and_gables():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    prerequisites = {}
    for folder, verify in ((TILES_OUT, verify_tiles), (GABLES_OUT, verify_gables)):
        audit = read(folder / 'audit.json')
        reopening = read(folder / 'fresh-process-verification.json')
        assert reopening['freshBlenderProcess'] and reopening['componentSha256'] == audit['componentSha256']
        append_component(audit)
        assert verify() == audit['fit'] == reopening['fit']
        prerequisites[audit['componentPath']] = audit['componentSha256']
    return prerequisites


def protected_objects():
    return {obj.name: (object_fingerprint(obj), obj.hide_render, obj.hide_get())
            for obj in bpy.data.collections[COLLECTION].objects if obj.name not in {SOURCE_BOARD, RIDGETOP, BOARD}}


def build():
    assert not COMPONENT.exists()
    photograph = read(SOURCE)['photograph']
    image = ROOT / photograph['localFile']
    assert photograph['captureDate'] == '2023-08-04' and sha(image) == photograph['sha256']
    prerequisites = open_with_tiles_and_gables()
    protected = protected_objects()
    board = bpy.data.objects[SOURCE_BOARD]
    assert not board.hide_render and list(board.data.materials.keys()) == [TIMBER]
    ridges = list(roof_ridges(bpy.data.objects[REPLACEMENT]))
    flashing = surface_material(FLASHING, (.41, .46, .51), .65, .26)
    paint = surface_material(PAINT, (.25, .27, .245), .83)
    caps = build_ridges(ridges, flashing)
    front = finish_bargeboards(board, ridges[0].outward, paint, flashing)
    board.hide_render = True
    set_layer_hidden(board, True)
    fit = verify_fit()
    assert protected_objects() == protected
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {caps, front}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 307, 'building': 'PAR', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'prerequisiteComponents': prerequisites,
        'fit': fit, 'addedObjects': [RIDGETOP, BOARD], 'archivedObjects': [SOURCE_BOARD], 'changedObjects': [],
        'newMaterialGraphs': {material.name: material_fingerprint(material) for material in (flashing, paint)},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in (SOURCE, image)},
        'evidence': {'captureDate': photograph['captureDate'], 'cropPixels': [1300, 850, 2940, 1820]},
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in (caps, front)},
        'replacementMaterialBindings': {RIDGETOP: [FLASHING], BOARD: [TIMBER, PAINT, FLASHING]},
        'scope': 'Four Sheffield Street dormers. Ridge and front verge profile, flange width and finish are estimated '
                 'from the 2023 photograph. Each folded ridge terminates at the existing fascia and laps the '
                 'immediate seam on both sides. Tile faces, gable braces and paired windows retain their geometry.',
    })
    print('PAR_DORMER_FLASHINGS307_SAVED', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    prerequisites = open_with_tiles_and_gables()
    assert audit['prerequisiteComponents'] == prerequisites
    for name, expected in audit['sourceHashes'].items():
        assert sha(ROOT / name) == expected
    combined = read(GABLES_OUT / 'combined-preview.json')
    assert set(combined['componentHashes']) == set(prerequisites.values())
    before = ROOT / combined['file']
    assert sha(before) == combined['sha256']
    protected = protected_objects()
    append_component(audit)
    assert verify_fit() == audit['fit'] and protected_objects() == protected
    after = render('after', OUT)
    assert sha(after) != combined['sha256']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-parish-dormer-flashings-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'preservedExteriorObjects': len(protected), 'fit': audit['fit'],
        'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)},
    })
    print('PAR_DORMER_FLASHINGS307_REOPENED', flush=True)


if __name__ == '__main__':
    build()

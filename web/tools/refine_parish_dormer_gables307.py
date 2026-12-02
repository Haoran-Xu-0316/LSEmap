"""Fit the photographed timber fan braces above the Parish Hall dormer sashes."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_parish_dormer_tiles307 import (BASE, BASE_SHA, COLLECTION, ENTRANCE_GABLE, ORIGINAL,
                                          ROOT, SLATE, SOURCE, activate, centre, entrance_facing_slopes, render)
from refine_portsmouth_exterior207 import material_fingerprint


OUT = ROOT / 'result/blender/parish-dormer-gables307'
COMPONENT = OUT / 'component.blend'
BACKING = 'PAR307_recessed_dormer_gables'
TRIM = 'PAR307_dormer_fan_braces'
PAINT = 'PAR307_weathered_timber_paint'
UP = Vector((0, 0, 1))


def frames():
    roof = bpy.data.objects[ORIGINAL]
    entrance = bpy.data.objects[ENTRANCE_GABLE]
    signed_faces = entrance_facing_slopes(roof)
    entry_centre = centre(entrance, [vertex.co for vertex in entrance.data.vertices])
    for face_id in signed_faces:
        points = [roof.matrix_world @ roof.data.vertices[i].co for i in roof.data.polygons[face_id].vertices]
        height = max(point.z for point in points)
        ridge = [point for point in points if abs(point.z - height) < .00001]
        eave = [point for point in points if point.z < height - .2]
        assert len(ridge) == len(eave) == 2
        outward = (ridge[1] - ridge[0]).normalized()
        if (entry_centre - (ridge[0] + ridge[1]) / 2).dot(outward) < 0:
            outward.negate()
        front = max(ridge, key=lambda point: point.dot(outward))
        tangent = UP.cross(outward)
        base = front - outward * .055
        base.z = sum(point.z for point in eave) / len(eave) + .019
        assert .56 < height - base.z < .60
        yield base, tangent, outward, height - base.z - .10


def prism(batch, face, outward, depth):
    if (face[1] - face[0]).cross(face[-1] - face[0]).dot(outward) < 0:
        face.reverse()
    sides = len(face)
    front = tuple(range(sides))
    back = tuple(reversed(range(sides, sides * 2)))
    edges = [(index, index + sides, (index + 1) % sides + sides, (index + 1) % sides)
             for index in front]
    batch.add(face + [point - outward * depth for point in face], [front, back, *edges])


def build_objects():
    paint = bpy.data.materials.new(PAINT)
    paint.use_nodes = True
    paint.diffuse_color = (.33, .35, .32, 1)
    shader = paint.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = paint.diffuse_color
    shader.inputs['Roughness'].default_value = .84
    materials.update({'gable_backing': bpy.data.materials[SLATE], 'gable_paint': paint})
    backing = Geometry('PAR', 'dormer_gable', 'gable_backing')
    braces = Geometry('PAR', 'dormer_fan_braces', 'gable_paint')

    for base, tangent, outward, height in frames():
        prism(backing, [base - tangent * .49, base + tangent * .49, base + UP * height], outward, .024)
        for x0, z0, x1, z1 in ((0, .024, 0, height - .048),
                                (-.055, .070, -.205, .235), (.055, .070, .205, .235)):
            start = base + tangent * x0 + UP * z0 + outward * .021
            end = base + tangent * x1 + UP * z1 + outward * .021
            half_width = (end - start).cross(outward).normalized() * .026
            prism(braces, [start - half_width, start + half_width,
                           end + half_width, end - half_width], outward, .022)
    objects = (backing.finish(), braces.finish())
    for obj, name in zip(objects, (BACKING, TRIM)):
        obj.name = obj.data.name = name
        obj.modifiers.clear()
    return objects


def verify_fit():
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    tests = 0
    for base, tangent, outward, height in frames():
        for point, name in ((base - tangent * .27 + UP * .09, BACKING), (base + UP * (height * .57), TRIM)):
            hit, _, _, _, obj, _ = scene.ray_cast(graph, point + outward * .38, -outward, distance=.55)
            assert hit and obj.name == name, (name, obj.name if hit else None)
            tests += 1
    objects = [bpy.data.objects[name] for name in (BACKING, TRIM)]
    assert all(obj.name in bpy.data.collections[COLLECTION].objects for obj in objects)
    assert [list(obj.data.materials.keys()) for obj in objects] == [[SLATE], [PAINT]]
    for obj in objects:
        obj.data.calc_loop_triangles()
    return {'gableCount': len(list(frames())), 'paintedBraceCount': 12, 'surfaceFitRays': tests,
            'addedTriangles': sum(len(obj.data.loop_triangles) for obj in objects)}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    photograph = read(SOURCE)['photograph']
    image = ROOT / photograph['localFile']
    assert sha(image) == photograph['sha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    objects = build_objects()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 307, 'building': 'PAR', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'fit': fit, 'addedObjects': [BACKING, TRIM],
        'archivedObjects': [], 'changedObjects': [],
        'newMaterialGraphs': {PAINT: material_fingerprint(bpy.data.materials[PAINT])},
        'sourceHashes': {str(path.relative_to(ROOT)): sha(path) for path in (SOURCE, image)},
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings': {BACKING: [SLATE], TRIM: [PAINT]},
        'scope': 'Photographed Sheffield Street dormer recesses and fan braces. Dimensions and paint tone are estimated.',
    })
    print('PAR_DORMER_GABLES307_SAVED', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    before = render('before', OUT)
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert set(library.objects) == set(audit['addedObjects'])
        loaded.objects = library.objects
    for obj in loaded.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    assert verify_fit() == audit['fit']
    after = render('after', OUT)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-parish-dormer-gables-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'views': {str(path.relative_to(ROOT)): sha(path) for path in (before, after)},
    })
    print('PAR_DORMER_GABLES307_REOPENED', flush=True)


if __name__ == '__main__':
    build()

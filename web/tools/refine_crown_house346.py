"""Rebuild the photographed 1 Kingsway corner within the accepted city footprint."""

from pathlib import Path
from types import SimpleNamespace
import sys

import bmesh
import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_lincoln_square324 import Batch, Edge, wall_opening, window
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v345-verified/LSE_campus_detailed_v345.blend'
BASE_SHA = 'dbdf986656ef6289b3a9018b88ed747fe061b267502d4d4d286c123634422309'
BASE_PROOF = BASE.parent / 'stage345'
NATIVE = BASE.parent.with_name('v346-verified')
OUTPUT = NATIVE / 'stage346'
DESTINATION = NATIVE / 'LSE_campus_detailed_v346.blend'
COMPONENT = OUTPUT / 'crown-house/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
EVIDENCE = ROOT / 'data/collections/crown-house346/sources.json'
COLLECTION = '01_CITY_CONTEXT_estimated_heights'
PREFIX = 'CrownHouse346_'
SOURCE_WALL, SOURCE_ROOF = 'CONTEXT199_wall_sandstone', 'Context_way/123314481_roof'
ARCHIVED = [SOURCE_WALL, SOURCE_ROOF]
SCOPE = 'Registered 1 Kingsway corner, with recessed shopfronts and upper sashes, continuous pilasters, stone cornices and a stepped slate crown.'
EAVES, ATTIC, ROOF = 25.76, 30.45, 34.0
CENTRES = (.076, .25, .50, .75, .924)
WIDTHS = (.046, .173, .173, .173, .046)


def wall_corners(index):
    obj = bpy.data.objects[f'Context_way/123314481_wall_0_{index}']
    return [obj.matrix_world @ obj.data.vertices[i].co for i in obj.data.polygons[0].vertices]


def wall_edges():
    edges = [Edge(*(p for p in wall_corners(index) if abs(p.z) < .0001)) for index in range(3)]
    assert all((left.point(left.length, 0) - right.a).length < .0001
               for left, right in zip(edges, edges[1:]))
    return edges


def profiles():
    approach, corner, wing = wall_edges()
    stations = read(EVIDENCE)['sitePlan']['approachStations']
    start, split, end = stations
    join = approach.point(approach.length * (split-start)/(end-start), 0)
    finish = wing.point(wing.length, 0)
    side_a, side_b = corner.a, wing.a
    ground = (Edge(join, side_a), corner, wing)
    upper = []
    for setback in (1.09, 2.64):
        a, b = side_a - corner.out * setback, side_b - corner.out * setback
        upper.append((Edge(join, a), Edge(a, b), Edge(b, finish)))
    return approach, ground, *upper


def finishes():
    specs = {
        'limestone': ((.607, .563, .471), .87),
        'cut_stone': ((.675, .640, .551), .77),
        'granite': ((.155, .139, .121), .84),
        'dark_metal': ((.072, .058, .046), .47),
        'window_shade': ((.128, .137, .144), .94),
        'glazing': ((.255, .309, .349), .23),
        'slate': ((.093, .104, .109), .81),
    }
    materials = {}
    for key, (colour, roughness) in specs.items():
        material = bpy.data.materials.new(PREFIX + key)
        material.use_nodes = True
        shader = material.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = (*colour, 1.)
        shader.inputs['Roughness'].default_value = roughness
        material.diffuse_color = (*colour, 1.)
        if key == 'glazing':
            material.diffuse_color = (*colour, .48)
            shader.inputs['Alpha'].default_value = .48
            shader.inputs['Transmission Weight'].default_value = .51
            material['webClosedGlazing'], material['webOpacity'] = True, .48
        materials[key] = material
    return materials


def batch(role):
    result = Batch(role)
    result.name = PREFIX + role
    return result


def window_row(body, glass, edge, levels, centres, widths, heights, mats, wall, divides=True):
    for i, (centre, width) in enumerate(zip(centres, widths, strict=True)):
        boundary_left = 0. if i == 0 else (centres[i-1]+centre)/2
        boundary_right = 1. if i == len(centres)-1 else (centre+centres[i+1])/2
        a, b = [(centre+direction*width/2)*edge.length for direction in (-1, 1)]
        bottom, top = heights[i]
        wall_opening(body, edge, (boundary_left*edge.length, boundary_right*edge.length), levels,
                     (a, b, bottom, top), mats, wall)
        window(body, glass, edge, a, b, bottom, top, mats, -.225, divide=divides and b-a > 1.05)
        for z in (bottom-.10, top):
            body.box(edge, a-.10, b+.10, z, z+.09, -.04, .075, mats['cut_stone'])


def ledge(body, edges, lower, upper, reach, material):
    for edge in edges:
        body.box(edge, 0., edge.length, lower, upper, -.065, reach, material)


def turn(body, outer, inner, level, material):
    for before, after in zip(outer, inner, strict=True):
        points = (before.point(0., level), after.point(0., level),
                  after.point(after.length, level), before.point(before.length, level))
        if (points[0]-points[1]).length < 1e-6:
            points = points[1:]
        if (points[-1]-points[-2]).length < 1e-6:
            points = points[:-1]
        body.face(points, material)


def build_frontage():
    approach, ground, upper, crown = profiles()
    mats = finishes()
    stone, trim, base, metal = (mats[name] for name in ('limestone', 'cut_stone', 'granite', 'dark_metal'))
    body, glass = batch('stone_and_frames'), batch('recessed_glass')

    # The address boundary sits on one long native panel. Retain the rest of it.
    remainder = batch('retained_Ingersoll_wall')
    retained = (ground[0].a-approach.a).length
    remainder.panel(approach, 0., retained, 0., ROOF, 0., bpy.data.materials[SOURCE_WALL])

    for index, edge in enumerate(ground):
        if index == 1:
            centres, widths = CENTRES, WIDTHS
            shop_centres, shop_widths = (.224, .50, .776), (.232, .134, .232)
        elif index == 0:
            centres, widths = (.5,), (.53,)
            shop_centres, shop_widths = centres, widths
        else:
            centres, widths = (.18, .50, .82), (.155, .166, .155)
            shop_centres, shop_widths = centres, (.218, .218, .218)

        ground_lights = [(.29, 5.62)] * len(shop_centres)
        window_row(body, glass, edge, (0., 6.28), shop_centres, shop_widths, ground_lights, mats, base)
        for centre, width in zip(shop_centres, shop_widths, strict=True):
            a, b = [(centre+direction*width/2)*edge.length for direction in (-1, 1)]
            body.box(edge, a, b, 2.95, 3.18, -.24, -.16, metal)
        for lo, hi, bottom, top in ((6.28, 9.68, 6.83, 9.13), (9.68, 13.15, 10.16, 12.77),
                                    (13.15, 16.93, 13.89, 16.45), (16.93, 20.88, 17.58, 20.41),
                                    (20.88, EAVES, 21.64, 23.48)):
            window_row(body, glass, edge, (lo, hi), centres, widths, [(bottom, top)]*len(centres), mats, stone)

        if index == 1:
            for fraction in (.147, .375, .625, .853):
                x = fraction*edge.length
                body.box(edge, x-.20, x+.20, 9.77, 20.53, -.035, .132, trim)
                for z0, z1 in ((9.67, 9.89), (20.51, 20.81)):
                    body.box(edge, x-.29, x+.29, z0, z1, -.042, .205, trim)
            x = edge.length / 2
            body.box(edge, x-1.49, x+1.49, 9.46, 9.73, -.05, .53, trim)
            body.box(edge, x-1.22, x+1.22, 9.74, 10.02, .40, .51, metal)

    for low, high, reach in ((6.10, 6.28, .18), (9.40, 9.59, .14), (20.71, 20.90, .15),
                             (23.78, 24.02, .18), (24.10, 24.32, .35), (24.32, 24.52, .51),
                             (25.58, EAVES, .19)):
        ledge(body, ground, low, high, reach, trim)
    turn(body, ground, upper, EAVES, trim)
    for index, edge in enumerate(upper):
        centres = (.14, .26, .38, .50, .62, .74, .86) if index == 1 else ((.49,) if index == 0 else (.19, .50, .81))
        width = .080 if index == 1 else .185
        window_row(body, glass, edge, (EAVES, ATTIC), centres, (width,)*len(centres),
                   [(26.62, 28.75)]*len(centres), mats, stone, divides=False)
    ledge(body, upper, 29.55, 29.78, .22, trim)
    turn(body, upper, crown, ATTIC, mats['slate'])
    for index, edge in enumerate(crown):
        if index == 1:
            window_row(body, glass, edge, (ATTIC, ROOF), (.50,), (.42,), [(31.04, 32.24)], mats, stone)
        else:
            centres = (.50,) if index == 0 else (.23, .53, .83)
            window_row(body, glass, edge, (ATTIC, ROOF), centres, (.16,)*len(centres),
                       [(30.96, 32.15)]*len(centres), mats, mats['slate'])
    ledge(body, crown, 32.87, 33.04, .19, mats['slate'])
    ledge(body, crown, 33.85, 34.18, .32, mats['slate'])
    objects = [item.finish() for item in (body, glass, remainder)]
    for obj in objects:
        obj['registeredFootprint'] = 'way/123314481'
    return objects


def face_key(points):
    return frozenset(tuple(round(c, 5) for c in p) for p in points)


def wall_keys():
    return {face_key(wall_corners(index)) for index in range(3)}


def copy_mesh(source, role):
    result = source.copy()
    result.data = source.data.copy()
    result.name = PREFIX + role
    bpy.data.collections[COLLECTION].objects.link(result)
    return result


def retained_walls():
    source = bpy.data.objects[SOURCE_WALL]
    edited = copy_mesh(source, 'retained_context')
    mesh = bmesh.new()
    mesh.from_mesh(edited.data)
    keys = wall_keys()
    remove = [face for face in mesh.faces if face_key(edited.matrix_world @ v.co for v in face.verts) in keys]
    assert len(remove) == len(keys), [len(remove), len(keys)]
    bmesh.ops.delete(mesh, geom=remove, context='FACES_ONLY')
    bmesh.ops.delete(mesh, geom=[v for v in mesh.verts if not v.link_faces], context='VERTS')
    mesh.to_mesh(edited.data)
    mesh.free()
    return edited


def roof_edges():
    _, ground, _, crown = profiles()
    return (ground[1].a, ground[2].a), (crown[1].a, crown[2].a)


def setback_roof():
    source = bpy.data.objects[SOURCE_ROOF]
    edited = copy_mesh(source, 'retained_roof_with_corner_setback')
    before, after = roof_edges()
    hits = [0, 0]
    for vertex in edited.data.vertices:
        for index, (old, new) in enumerate(zip(before, after, strict=True)):
            if (vertex.co.xy-old.xy).length < .001:
                vertex.co.x, vertex.co.y = new.x, new.y
                hits[index] += 1
    assert all(count >= 2 for count in hits), hits
    edited.data.update()
    return edited


def verify_fit():
    _, ground, upper, crown = profiles()
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVED)
    front = bpy.data.objects[PREFIX + 'stone_and_frames']
    glass = bpy.data.objects[PREFIX + 'recessed_glass']
    tree = ray_tree(glass)
    probes = [(ground[1], fraction, z) for fraction in (.22, .47, .72) for z in (1.66, 7.62, 11.12, 15.02, 19.02, 22.42)]
    probes.extend((upper[1], fraction, 27.62) for fraction in (.26, .50, .74))
    probes.append((crown[1], .44, 31.62))
    for edge, fraction, z in probes:
        point = edge.point(fraction*edge.length, z, 1.)
        assert abs(tree.ray_cast(point, -edge.out, 2.)[3] - 1.239) < .001
    assert ray_tree(front).ray_cast(ground[1].point(.375*ground[1].length, 15., 1.), -ground[1].out, 2.)[3] < 0.9
    source, retained = [bpy.data.objects[name] for name in (SOURCE_WALL, PREFIX+'retained_context')]
    before = {face_key(source.matrix_world @ source.data.vertices[i].co for i in p.vertices): p.material_index
              for p in source.data.polygons}
    after = {face_key(retained.matrix_world @ retained.data.vertices[i].co for i in p.vertices): p.material_index
             for p in retained.data.polygons}
    assert after == {key: index for key, index in before.items() if key not in wall_keys()}
    roof = bpy.data.objects[PREFIX+'retained_roof_with_corner_setback']
    assert len(roof.data.polygons) == len(bpy.data.objects[SOURCE_ROOF].data.polygons)
    roof_before, roof_after = roof_edges()
    assert all(any((v.co.xy-target.xy).length < .001 for v in roof.data.vertices) for target in roof_after)
    assert not any((v.co.xy-target.xy).length < .001 for v in roof.data.vertices for target in roof_before)
    return {'clearRecessedWindows': len(probes), 'retainedContextPanels': len(after),
            'cornerWidth': round(ground[1].length, 3), 'retainedRoofFaces': len(roof.data.polygons),
            'roofSetback': 2.64, 'addedTriangles': sum(p.loop_total-2 for o in (front, glass) for p in o.data.polygons)}


def baseline():
    record = read(BASE_PROOF/'building-refinement.json')
    proof = read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE) == BASE_SHA == proof['sourceModelSha256'] == record['sourceModelSha256']
    assert proof['roomMembershipsProtected'] == 65
    return record, record['retainedIndependentRooms'] + record['independentRooms']


def source_hashes():
    sources = read(EVIDENCE)
    paths = [EVIDENCE, ROOT/sources['sitePlan']['file']]
    paths.extend(ROOT/item['file'] for item in sources['visualReferences'] if 'file' in item)
    return {path.relative_to(ROOT).as_posix(): sha(path) for path in paths}


def build():
    prior, rooms = baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    existing = set(bpy.data.materials.keys())
    objects = [*build_frontage(), retained_walls(), setback_roof()]
    for name in ARCHIVED:
        bpy.data.objects[name].hide_render = True
    fit = verify_fit()
    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), compress=True, fake_user=True)
    names = [o.name for o in objects]
    reused = sorted({mat.name for o in objects for mat in o.data.materials} & existing)
    write(AUDIT, {'version': 346, 'building': 'CONTEXT', 'destinationCollection': COLLECTION,
                  'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
                  'componentSha256': sha(COMPONENT), 'archivedObjects': ARCHIVED, 'changedObjects': [],
                  'addedObjects': names, 'addedFingerprints': {o.name: object_fingerprint(o) for o in objects},
                  'newMaterialGraphs': {name: material_fingerprint(bpy.data.materials[name])
                                        for name in sorted(set(bpy.data.materials.keys())-existing)},
                  'reusedMaterialGraphs': {name: material_fingerprint(bpy.data.materials[name]) for name in reused},
                  'replacementMaterialBindings': {o.name: list(o.data.materials.keys()) for o in objects[2:]},
                  'sourceHashes': source_hashes(), 'fit': fit,
                  'scope': SCOPE, 'limitations': read(EVIDENCE)['limitations']})
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, baseline_proof=BASE_PROOF,
              reports=[('CONTEXT', AUDIT.relative_to(ROOT).as_posix(), COLLECTION)], version=346, scope=SCOPE)
    proof = OUTPUT/'building-refinement.json'
    record = read(proof)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = prior[key]
    record['retainedIndependentRooms'] = rooms
    write(proof, record)


def verify_campus():
    _, rooms = baseline()
    audit = read(AUDIT)
    assert audit['sourceHashes'] == source_hashes()
    assert audit['componentSha256'] == sha(COMPONENT)
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT,
                             [('CONTEXT', SimpleNamespace(verify_fit=verify_fit), None)],
                             {'CONTEXT': audit}, protected_independent_rooms=rooms)


if __name__ == '__main__':
    build()

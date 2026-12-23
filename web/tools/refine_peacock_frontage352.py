"""Fit the Peacock Theatre's photographed return, glazing and street threshold."""

from math import floor
from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import geometry_policy_name, integrate, object_fingerprint, update_scene
from refine_peacock_facade302 import EXTERIOR, Frontage, source_records
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v351-verified/LSE_campus_detailed_v351.blend'
BASE_SHA = 'ceae9a5f979c01216b6cf159928378debea2f5388f8e88edd21d45e6dc460285'
BASE_PROOF = BASE.parent / 'stage351'
TARGET = BASE.parent.with_name('v352-verified')
OUT = TARGET / 'stage352'
NATIVE = TARGET / 'LSE_campus_detailed_v352.blend'
COMPONENT = OUT / 'peacock-frontage/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
PAVING = ROOT / 'data/collections/peacock-facade302/352-footway-boundary.json'
COLLECTION, PREFIX = 'PEA_EXTERIOR', 'PEA352_'
LOUVRES, COPING = EXTERIOR + 'roof_louvre_dark', EXTERIOR + 'louvre_cap_stone'
RETURN_WALL = EXTERIOR + 'podium_side_stone'
BULBS = EXTERIOR + 'canopy_bulb_lamp'
GLASS = {'doors': 'GLASS181_PEA_NEXT_ENVELOPE_entry_glass',
         'ticket': 'GLASS181_PEA_NEXT_ENVELOPE_ticket_glass',
         'upper': 'GLASS181_PEA_NEXT_ENVELOPE_upper_glass'}
ARCHIVE = (LOUVRES, COPING, BULBS, *GLASS.values())
SCOPE = ('Join the Portugal Street and Sheffield Street louvres, model the concrete return, '
         'recess the theatre glazing and complete the existing threshold footway.')
UP = Vector((0, 0, 1))


def axes(points):
    return tuple((min(axis), max(axis)) for axis in zip(*points))


def group(role, finish):
    return Geometry('PEA', role, finish)


def finish_group(builder, role):
    obj = builder.finish()
    obj.name = obj.data.name = PREFIX + role
    obj.modifiers.clear()
    return obj


def physical_material(role, color, roughness, opacity=1):
    material = bpy.data.materials.new(PREFIX + role)
    material.use_nodes = True
    material.diffuse_color = (*color, opacity)
    bsdf = material.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = material.diffuse_color
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Alpha'].default_value = opacity
    if opacity < 1:
        bsdf.inputs['Transmission Weight'].default_value = .24
        bsdf.inputs['IOR'].default_value = 1.46
        material['webOpacity'] = opacity
    materials[role] = material


def prepare_materials():
    for role, source in {'dark': 'PEA_V62_dark', 'stone': 'PEA_V62_stone',
                         'frames': 'PEA_V62_frame'}.items():
        materials[role] = bpy.data.materials[source]
    footway = bpy.data.objects['SITE316_footway_outside_Grange_Court']
    materials['footway'] = footway.data.materials[0]
    finishes = (
        ('concrete_joints', (.400, .391, .367), .88),
        ('concrete_panel', (.492, .484, .455), .81),
        ('concrete_panel_warm', (.516, .499, .469), .80),
        ('concrete_panel_cool', (.468, .471, .455), .84),
        ('window_recess', (.081, .091, .091), .86),
        ('window_blind', (.248, .245, .213), .89),
        ('entry_shadow', (.099, .079, .057), .79),
        ('threshold_tile', (.049, .049, .049), .63),
    )
    for role, color, roughness in finishes:
        physical_material(role, color, roughness)
    physical_material('doors_glass', (.083, .091, .092), .21, .59)
    physical_material('ticket_glass', (.123, .131, .130), .24, .66)
    physical_material('upper_glass', (.142, .159, .163), .22, .67)


def side_points(front):
    wall = bpy.data.objects[RETURN_WALL]
    corners = [[front.local(wall.matrix_world @ wall.data.vertices[i].co) for i in face.vertices]
               for face in wall.data.polygons]
    matching = [corner for corner in corners if all(p[0] < -7.35 for p in corner)]
    assert len(matching) == 1
    front_end = max(matching[0], key=lambda p: p[1])
    rear_end = min(matching[0], key=lambda p: p[1])
    return front_end[:2], rear_end[:2]


def extrude_plan(builder, front, plan, z0, z1):
    sides = list(zip(plan, plan[1:] + plan[:1]))
    if sum(a[0]*b[1] - b[0]*a[1] for a, b in sides) < 0:
        plan = plan[::-1]
    vertices = [front.world(x, d, z) for z in (z0, z1) for x, d in plan]
    count = len(plan)
    faces = [tuple(reversed(range(count))), tuple(range(count, count * 2))]
    faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
    builder.add(vertices, faces)


def ventilation(front, return_x, end):
    def corner_plan(head, inner, stop, outside, inside):
        # One mitered outline keeps each layer continuous at the corner.
        return [(return_x(head)-outside, head), (stop, head), (stop, inner),
                (return_x(inner)+inside, inner), (return_x(end)+inside, end),
                (return_x(end)-outside, end)]

    louvre = group('wraparound_louvres', 'dark')
    for row in range(4):
        z = 6.765 + row * .20
        extrude_plan(louvre, front, corner_plan(-.60, -1.06, -2.08, .185, .245), z, z + .09)
    stone = group('return_coping', 'stone')
    extrude_plan(stone, front, corner_plan(-.405, -1.155, -1.94, .26, .30), 7.57, 7.75)
    stone.box(front.world(-2.015, -6.58, 19.13), (.16, 11.43, .82), front.angle)
    stool = group('ventilation_seat', 'concrete_panel')
    extrude_plan(stool, front, corner_plan(-.68, -1.04, -2.05, .055, .34), 6.54, 6.71)
    frame = group('return_posts', 'frames')
    for d in (-1.12, -3.83, -6.55, -9.21, end + .09):
        frame.box(front.world(return_x(d) + .15, d, 7.14), (.14, .042, .86), front.angle)
    return [finish_group(builder, role) for builder, role in
            ((louvre, 'wraparound_louvres'), (stone, 'return_coping'),
             (stool, 'ventilation_seat'), (frame, 'return_posts'))]


def concrete_return(front, x_at, near, far):
    def panel(builder, start, end, z0, z1, offset):
        builder.add([front.world(x_at(d)-offset, d, z) for d, z in
                     ((start, z0), (end, z0), (end, z1), (start, z1))], [(0, 1, 2, 3)])

    bed = group('joint_bed', 'concrete_joints')
    panel(bed, near, far, 0, 6.585, .009)
    roles = ('concrete_panel', 'concrete_panel_warm', 'concrete_panel_cool')
    builders = [group(role, role) for role in roles]
    rows = (0, .60, 1.90, 3.17, 4.48, 5.67, 6.577)
    for row, (z0, z1) in enumerate(zip(rows, rows[1:])):
        cut = [near] + [near-d-(row % 2)*.32 for d in (1.08, 2.17, 3.26, 4.35, 5.44,
                                                      6.53, 7.62, 8.71, 9.80, 10.73)] + [far]
        for column, (a, b) in enumerate(zip(cut, cut[1:])):
            finish = (row*7 + column*11 + floor((row+column)/4)) % 10
            builder = builders[1 if finish == 0 else 2 if finish in (3, 6) else 0]
            panel(builder, a-.006, b+.006, z0+.006, z1-.006, .023)
    # Continue the concrete around the leading corner beside the last poster case.
    builders[0].box(front.world(-7.237, -.741, 1.553), (.326, .19, 3.106), front.angle)
    return [finish_group(bed, 'concrete_joint_bed'),
            *(finish_group(builder, role) for builder, role in zip(builders, roles, strict=True))]


def glass_faces(source, front):
    transform = source.matrix_world
    normal_transform = transform.to_3x3().inverted().transposed()
    for face in source.data.polygons:
        normal = (normal_transform @ face.normal).normalized()
        if normal.dot(front.outward) > .999:
            yield tuple(transform @ source.data.vertices[i].co for i in face.vertices)


def shallow_recess(builder, rear, front, x0, x1, d, z0, z1, length):
    vertices = [front.world(x, depth, z) for depth in (d, d-length)
                for x,z in ((x0,z0),(x1,z0),(x1,z1),(x0,z1))]
    builder.add(vertices, [(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)])
    rear.add(vertices[4:], [(0,1,2,3)])


def optical_assemblies(front):
    models = []
    jamb = group('recess_linings', 'window_recess')
    dark = group('recess_rears', 'window_recess')
    blinds = group('recess_blinds', 'window_blind')
    shadow = group('entrance_rear', 'entry_shadow')
    for role, name in GLASS.items():
        source = bpy.data.objects[name]
        panes = list(glass_faces(source, front))
        assert len(panes) == (9 if role == 'upper' else 1)
        leaf = group(role + '_glass', role + '_glass')
        for index, pane in enumerate(panes):
            leaf.add(pane, [(0,1,2,3)])
            x, depth, z = axes([front.local(point) for point in pane])
            target = shadow if role == 'doors' else blinds if role == 'upper' and index in (1, 4) else dark
            recess_depth = .98 if role == 'doors' else .42
            shallow_recess(jamb, target, front, *x, depth[0]-.021, *z, recess_depth)
        obj = finish_group(leaf, role + '_glass')
        obj['originalObject'] = name
        obj['webGeometrySource'] = geometry_policy_name(source)
        models.append(obj)
    tile = group('entry_tile', 'threshold_tile')
    tile.box(front.world(2.308, -.68, .026), (3.82, .38, .012), front.angle)
    models.extend(finish_group(g, r) for g, r in ((jamb,'recess_linings'),(dark,'recess_rears'),
                                                  (blinds,'recess_blinds'),(shadow,'entrance_rear'),(tile,'entry_tile')))
    return models


def forecourt(front):
    plan = read(PAVING)
    geometry = group('Portugal_threshold_stone', 'footway')
    for face in plan['triangles']:
        vertices = [front.world(x, d, plan['top']) for x, d in face]
        if (vertices[1]-vertices[0]).cross(vertices[2]-vertices[0]).z < 0:
            vertices.reverse()
        geometry.add(vertices, [(0,1,2)])
    return finish_group(geometry, 'Portugal_threshold_stone')


def canopy_lamps():
    original = bpy.data.objects[BULBS]
    mesh = original.data.copy()
    mesh.name = PREFIX + 'marquee_lamps'
    material = mesh.materials[0].copy()
    material.name = PREFIX + 'marquee_lamp_finish'
    material['webEmission'] = True
    material.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = .85
    mesh.materials[0] = material
    lamps = original.copy()
    lamps.data = mesh
    lamps.name = mesh.name
    lamps['originalObject'] = BULBS
    lamps['webGeometrySource'] = geometry_policy_name(original)
    bpy.data.collections[COLLECTION].objects.link(lamps)
    return lamps


def tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend(tuple(offset+i for i in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def verify_fit():
    front = Frontage()
    near,far = side_points(front)
    obj = lambda role: bpy.data.objects[PREFIX+role]
    louvres = tree([obj('wraparound_louvres')])
    vent_probes = 0
    for z in (6.81,7.01,7.21,7.41):
        for x in (-7.24,-5.90,-3.10):
            near_hit = louvres.ray_cast(front.world(x,0,z),-front.outward,1)[0]
            assert near_hit is not None and abs(front.local(near_hit)[1]+.60)<.00006
            vent_probes += 1
        for d in (-1.28,-4.27,-8.3,-11.75):
            hit = louvres.ray_cast(front.world(-8.1,d,z),front.along,1)[0]
            assert hit is not None and -7.65<front.local(hit)[0]<-7.55
            vent_probes += 1

    glass_probes = 0
    for role, name in GLASS.items():
        original = bpy.data.objects[name]
        revised = obj(role+'_glass')
        assert original.hide_render and not revised.hide_render
        glass = tree([revised])
        backing = tree([obj(key) for key in ('entrance_rear','recess_rears','recess_blinds')])
        for pane in glass_faces(original, front):
            centre = sum(pane, Vector()) / len(pane)
            hit = glass.ray_cast(centre+front.outward*.3,-front.outward,.50)[0]
            assert hit is not None and (hit-centre).length<.00006
            back_hit = backing.ray_cast(centre-front.outward*.03,-front.outward,1.03)[0]
            assert back_hit is not None and .40<(centre-back_hit).length<1.02
            glass_probes += 1

    plan = read(PAVING)
    paving = obj('Portugal_threshold_stone')
    path = tree([paving, *(bpy.data.objects[name] for name in plan['sourceSurfaces'])])
    ground_probes = 0
    for x in (.54,1.2,2.1,3.1,4.0):
        for d in (-.55,-.24,.23,.67,1.13,1.6,1.84):
            hit, normal, _, _ = path.ray_cast(front.world(x,d,.26),-UP,.27)
            assert hit is not None and .021<hit.z<.031 and normal.z>.90, (x,d,hit)
            ground_probes += 1
    assert all(face.normal.z>.999 for face in paving.data.polygons)
    area = sum(face.area for face in paving.data.polygons)
    assert abs(area-plan['planArea'])<.0001 and all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    authored = [o for o in bpy.data.collections[COLLECTION].objects if o.name.startswith(PREFIX)]
    triangles = sum(p.loop_total-2 for o in authored for p in o.data.polygons)
    previous_triangles = sum(p.loop_total-2 for name in ARCHIVE for p in bpy.data.objects[name].data.polygons)
    assert triangles - previous_triangles < 540
    return {'wraparoundVentProbes':vent_probes,'recessedWindowProbes':glass_probes,
            'thresholdContinuityProbes':ground_probes,'stoneInfillSquareMetres':round(area,3),
            'returnLengthModelMetres':round(near[1]-far[1],3),'lampCount':len(obj('marquee_lamps').data.polygons)//6,
            'estimatedAddedTriangles':triangles-previous_triangles}


def baseline():
    records = read(BASE_PROOF/'building-refinement.json')
    independent = read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE) == BASE_SHA == records['sourceModelSha256'] == independent['sourceModelSha256']
    assert independent['roomMembershipsProtected'] == 65
    return records


def build():
    previous = baseline()
    assert not NATIVE.exists() and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    front = Frontage()
    old_materials = set(bpy.data.materials.keys())
    near,far = side_points(front)
    x_at = lambda d: near[0] + (d-near[1]) * (far[0]-near[0]) / (far[1]-near[1])
    prepare_materials()
    objects = [*ventilation(front,x_at,far[1]+.10), *concrete_return(front,x_at,near[1],far[1]),
               *optical_assemblies(front), forecourt(front), canopy_lamps()]
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
    fit = verify_fit()
    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),compress=True,fake_user=True)
    sources = source_records()
    write(AUDIT, {'version':352, 'building':'PEA', 'destinationCollection':COLLECTION, 'scope':SCOPE,
                  'baselineSha256':BASE_SHA, 'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
                  'componentSha256':sha(COMPONENT), 'archivedObjects':list(ARCHIVE), 'changedObjects':[],
                  'addedObjects':[o.name for o in objects], 'fit':fit,
                  'addedFingerprints':{o.name:object_fingerprint(o) for o in objects},
                  'replacementMaterialBindings':{o.name:list(o.data.materials.keys()) for o in objects},
                  'webGeometrySources':{o.name:o['webGeometrySource'] for o in objects if 'webGeometrySource' in o},
                  'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name])
                                       for name in sorted(set(bpy.data.materials.keys())-old_materials)},
                  'sources':sources,'sourceHashes':{r['path']:r['sha256'] for r in sources} |
                       {PAVING.relative_to(ROOT).as_posix():sha(PAVING)},
                  'limitations':['Side-panel joints and ventilation depth are photo-based estimates.',
                                 'The glazed recesses describe the visible frontage only.']})
    integrate(base=BASE,destination=NATIVE,proof=OUT,baseline_proof=BASE_PROOF,version=352,
              reports=[('PEA',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],scope=SCOPE)
    path = OUT/'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key] = previous[key]
    write(path, record)


def verify_campus():
    previous,audit = baseline(),read(AUDIT)
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT/p)==digest for p,digest in audit['sourceHashes'].items())
    verify_model_integration(BASE,BASE_SHA,NATIVE,OUT,[('PEA',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'PEA':audit},protected_independent_rooms=previous['retainedIndependentRooms'])


if __name__=='__main__':
    build()

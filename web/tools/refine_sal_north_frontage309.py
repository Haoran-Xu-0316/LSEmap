"""Restore the photographed lead rainwater runs and brick tone on SAL's north front."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components
from refine_pankhurst_return307 import geometry, mesh_tree
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


BASE = ROOT / 'result/blender/v308-verified/LSE_campus_detailed_v308.blend'
BASE_SHA = '8bd544379c61bf9f8f1f1675527643cb1324eefbbb1f4d8f402a6a6d5602dad9'
OUT = ROOT / 'result/blender/sal-north-frontage309'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'SAL_EXTERIOR'
SOURCES = ROOT / 'data/collections/sal-north-frontage309/sources.json'
LEAD = 'SAL309_weathered_lead'
PIPES = 'SAL309_north_rainwater_runs'
CLAMPS = 'SAL309_north_rainwater_clamps'
IRON = 'SAL_Dark_painted_iron'
BRICK = (.53, .225, .155, 1)
BRICK_SOURCES = (
    'SAL183_SAL_Pilaster_brick_cores', 'SAL183_SAL_Tower_upper_front_masonry',
    'SAL183_SAL_NEXT_GLAZING149_opened_left_gable_frontbrick',
    'SAL184_SAL183_SAL_NEXT_GLAZING149_opened_six_gable_masonry',
    'SAL183_SAL_Boundary_pier_brick',
)
PIPE_STATIONS = (-19.30, -14.55, -9.80, -5.00, 5.00, 9.80, 14.55, 19.30)
CLAMP_HEIGHTS = (1.36, 3.37, 5.91, 8.52, 11.15, 13.91, 16.42)
ANGLE = math.radians(24.35)
RIGHT = Vector((-math.cos(ANGLE), -math.sin(ANGLE), 0))
OUTWARD = Vector((-math.sin(ANGLE), math.cos(ANGLE), 0))
UP = Vector((0, 0, 1))
ORIGIN = Vector((120.73, 121.65, 0))
BASE_WIDTH, BASE_DEPTH = .132, .112
FOV = 40


def world(x, depth, z):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * z


def sal_objects():
    return bpy.data.collections[COLLECTION].all_objects


def wall_index():
    """Hit the actual front, including the retained frames and projected bands."""
    vertices, faces, owners = [], [], []
    for obj in sal_objects():
        if obj.type != 'MESH' or obj.hide_render or obj.name in (PIPES, CLAMPS):
            continue
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        for face in obj.data.polygons:
            faces.append(tuple(offset + index for index in face.vertices))
            owners.append(geometry_policy_name(obj))
    return BVHTree.FromPolygons(vertices, faces), owners


def wall_surface(index, x, z):
    tree, owners = index
    point, _, face, _ = tree.ray_cast(world(x, 3, z), -OUTWARD, 4.4)
    assert point is not None, (x, z)
    owner = owners[face]
    assert not any(word in owner.lower() for word in ('glass', 'sash', 'window')), (x, z, owner)
    depth = (point - ORIGIN).dot(OUTWARD)
    assert -.60 < depth < 2.5, (x, z, depth, owner)
    return depth, owner


def largest_projection(wall, x, low, high, half_width):
    count = math.ceil((high - low) / .032)
    return max(wall_surface(wall, side, low + (high - low) * level / count)[0]
               for side in (x - half_width, x, x + half_width) for level in range(count + 1))


def pipe_profiles(wall):
    profiles = []
    for x in PIPE_STATIONS:
        lower = largest_projection(wall, x, .18, 4.29, .084) + .104
        upper = largest_projection(wall, x, 4.60, 17.96, .084) + .101
        hopper = largest_projection(wall, x, 17.96, 18.24, .132) + .132
        sections = ((.18, lower + .024, .162, .148), (.34, lower, BASE_WIDTH, BASE_DEPTH),
                    (4.29, lower, BASE_WIDTH, BASE_DEPTH), (4.60, upper, BASE_WIDTH, BASE_DEPTH),
                    (17.77, upper, BASE_WIDTH, BASE_DEPTH), (17.96, hopper, .18, .165),
                    (18.14, hopper, .302, .205), (18.24, hopper, .332, .22))
        profiles.append((x, sections))
    return profiles


def pipe_section(sections, z):
    for start, end in zip(sections, sections[1:]):
        if start[0] <= z <= end[0]:
            fraction = (z - start[0]) / (end[0] - start[0])
            return tuple(a + fraction * (b - a) for a, b in zip(start[1:], end[1:]))
    raise ValueError(z)


def octagonal_ring(x, depth, z, width, thickness):
    w, d = width / 2, thickness / 2
    bevel = .012
    rim = ((-w + bevel, -d), (w - bevel, -d), (w, -d + bevel), (w, d - bevel),
           (w - bevel, d), (-w + bevel, d), (-w, d - bevel), (-w, -d + bevel))
    return [world(x + dx, depth + dy, z) for dx, dy in rim]


def add_pipe(batch, x, sections):
    vertices = []
    for z, depth, width, thickness in sections:
        vertices.extend(octagonal_ring(x, depth, z, width, thickness))
    faces = [tuple(range(8)), tuple(reversed(range(len(vertices) - 8, len(vertices))))]
    for start in range(0, len(vertices) - 8, 8):
        for corner in range(8):
            a, b = start + corner, start + (corner + 1) % 8
            faces.append((a, a + 8, b + 8, b))
    batch.add(vertices, faces)


def fixed_box(batch, x0, x1, depth0, depth1, bottom, top):
    centre = world((x0 + x1) / 2, (depth0 + depth1) / 2, (bottom + top) / 2)
    batch.box(centre, (x1 - x0, depth1 - depth0, top - bottom), math.atan2(RIGHT.y, RIGHT.x))


def add_clamp(batch, wall, x, section, z):
    depth, width, thickness = pipe_section(section, z)
    front = depth + thickness / 2
    fixed_box(batch, x - .088, x + .088, front - .006, front + .016, z - .023, z + .023)
    for side in (x - .084, x + .084):
        support, _ = wall_surface(wall, side, z)
        fixed_box(batch, side - .018, side + .018, support - .004, front + .005, z - .023, z + .023)
        fixed_box(batch, side - .036, side + .036, support - .006, support + .014, z - .047, z + .047)


def finish(batch):
    obj = batch.finish()
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
    assert all(edge.is_manifold for edge in mesh.edges)
    assert mesh.calc_volume(signed=True) > 0
    mesh.to_mesh(obj.data)
    mesh.free()
    obj['scope'] = 'Photographed north elevation of Sir Arthur Lewis Building; dimensions estimated.'
    return obj


def build_rainwater():
    shade = bpy.data.materials[IRON].copy()
    shade.name = LEAD
    shade.diffuse_color = (.135, .147, .154, 1)
    shader = shade.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = shade.diffuse_color
    shader.inputs['Roughness'].default_value = .58
    shader.inputs['Metallic'].default_value = .36
    materials.update(north_lead=shade, north_clamps=bpy.data.materials[IRON])
    parts = Geometry('SAL', 'north_rainwater_runs', 'north_lead')
    brackets = Geometry('SAL', 'north_rainwater_clamps', 'north_clamps')
    parts.name, brackets.name = PIPES, CLAMPS
    wall = wall_index()
    for x, sections in pipe_profiles(wall):
        add_pipe(parts, x, sections)
        for z in CLAMP_HEIGHTS:
            add_clamp(brackets, wall, x, sections, z)
    return [finish(parts), finish(brackets)], [shade]


def colour_brick():
    copies, replacements = [], {}
    for name in BRICK_SOURCES:
        old = bpy.data.objects[name]
        before = old.data.materials[0]
        assert len(old.data.materials) <= 2 and all(slot is None for slot in list(old.data.materials)[1:])
        assert all(face.material_index == 0 for face in old.data.polygons)
        assert not old.hide_render and 'Ochre_red_stock_brick' in before.name and before.use_nodes
        if before.name not in replacements:
            shade = before.copy()
            shade.name = 'SAL309_north_terracotta_' + str(len(replacements) + 1)
            shade.diffuse_color = BRICK
            shade.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = BRICK
            for node in shade.node_tree.nodes:
                if node.type == 'TEX_BRICK':
                    node.inputs['Color1'].default_value = BRICK
                    node.inputs['Color2'].default_value = (*(value * .8 for value in BRICK[:3]), 1)
            replacements[before.name] = shade
        edited = old.copy()
        edited.data = old.data.copy()
        edited.name = edited.data.name = 'SAL309_' + geometry_policy_name(old)
        if len(edited.data.materials) == 2:
            edited.data.materials.pop(index=1)
        edited.data.materials[0] = replacements[before.name]
        edited['originalObject'] = old.name
        edited['webGeometrySource'] = geometry_policy_name(old)
        bpy.data.collections[COLLECTION].objects.link(edited)
        copies.append(edited)
    return copies, list(replacements.values())


def protected_exterior():
    return {obj.name: object_fingerprint(obj) for obj in sal_objects() if not obj.name.startswith('SAL309_')}


def archive_sources():
    for name in BRICK_SOURCES:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def verify_fit():
    pipes, clamps = (bpy.data.objects[name] for name in (PIPES, CLAMPS))
    assert len(components(pipes)) == len(PIPE_STATIONS)
    assert len(components(clamps)) == len(PIPE_STATIONS) * len(CLAMP_HEIGHTS) * 5
    for name in BRICK_SOURCES:
        old = bpy.data.objects[name]
        new = bpy.data.objects['SAL309_' + geometry_policy_name(old)]
        assert old.hide_render and not new.hide_render
        assert old.matrix_world == new.matrix_world and geometry(old.data) == geometry(new.data)
        assert new['originalObject'] == old.name and new['webGeometrySource'] == geometry_policy_name(old)
        assert all(face.material_index == 0 for face in new.data.polygons)
        material, = new.data.materials
        assert tuple(round(value, 4) for value in material.diffuse_color) == BRICK

    fitted = wall_index()
    tubes, hardware = mesh_tree(pipes), mesh_tree(clamps)
    minimum_gap = math.inf
    visible_probes = 0
    mounting_probes = 0
    for x, sections in pipe_profiles(fitted):
        for ordinal in range(254):
            z = .20 + 18 * ordinal / 253
            depth, width, thickness = pipe_section(sections, z)
            half = width * .35
            for sample in (x - half, x, x + half):
                old_face, _ = wall_surface(fitted, sample, z)
                minimum_gap = min(minimum_gap, depth - thickness / 2 - old_face)
            hit, _, face, _ = tubes.ray_cast(world(x, 2.95, z), -OUTWARD, 2.99)
            assert face is not None and abs((hit - ORIGIN).dot(OUTWARD) - depth - thickness / 2) < .000025
            visible_probes += 1
        for z in CLAMP_HEIGHTS:
            for side in (x - .084, x + .084):
                support, _ = wall_surface(fitted, side, z)
                hit, _, face, _ = hardware.ray_cast(world(side, support + .022, z + .041), -OUTWARD, .03)
                assert face is not None and abs((hit - ORIGIN).dot(OUTWARD) - support - .014) < .000025
                mounting_probes += 1
    assert minimum_gap > .012
    triangles = sum(len(face.vertices) - 2 for obj in (pipes, clamps) for face in obj.data.polygons)
    assert triangles < 5000
    return {'pipeRuns': len(PIPE_STATIONS), 'mountingSets': len(PIPE_STATIONS) * len(CLAMP_HEIGHTS),
            'rainwaterSurfaceProbes': visible_probes, 'wallAnchorProbes': mounting_probes,
            'minimumPipeToMasonryGapM': round(minimum_gap, 5), 'brickMeshCopies': len(BRICK_SOURCES),
            'addedTriangles': triangles}


def camera_record():
    target = world(0, .6, 15)
    position = target + OUTWARD * 62 - RIGHT * 2 - UP * 5
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV, 'aspectRatio': 1.25}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    photographs = read(SOURCES)['references']
    hashes = {item['path']: item['sha256'] for item in photographs} | {str(SOURCES.relative_to(ROOT)): sha(SOURCES)}
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    protected = protected_exterior()
    parts, finishes = build_rainwater()
    brick, tones = colour_brick()
    archive_sources()
    fitted = verify_fit()
    assert protected_exterior() == protected
    OUT.mkdir(parents=True, exist_ok=True)
    added = parts + brick
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 309, 'building': 'SAL', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT), 'fit': fitted,
        'addedObjects': [obj.name for obj in added], 'archivedObjects': list(BRICK_SOURCES), 'changedObjects': [],
        'sourceHashes': hashes, 'photographs': photographs, 'camera': camera_record(),
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in added},
        'newMaterialGraphs': {mat.name: material_fingerprint(mat) for mat in finishes + tones},
        'replacementMaterialBindings': {obj.name: [mat.name for mat in obj.data.materials] for obj in added},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in brick}, 'protectedObjects': protected,
        'scope': 'Eight photographed north-front lead rainwater runs and terracotta brick tone; finish and dimensions are photo estimates.'})
    print('SAL309_NORTH_FRONTAGE_SAVED', fitted, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert protected_exterior() == audit['protectedObjects']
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
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.77, .79, .82, 1)
    background.inputs['Strength'].default_value = .63
    views = {}
    for label in ('before', 'after'):
        if label == 'after':
            bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
            with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
                assert set(library.objects) == set(audit['addedObjects'])
                loaded.objects = audit['addedObjects']
            for obj in loaded.objects:
                for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
                    obj.data.materials[index] = bpy.data.materials[name]
                collection.objects.link(obj)
                assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
            archive_sources()
            assert verify_fit() == audit['fit'] and protected_exterior() == audit['protectedObjects']
            assert all(material_fingerprint(bpy.data.materials[name]) == digest
                       for name, digest in audit['newMaterialGraphs'].items())
            bpy.context.window.scene = scene
        path = OUT / f'{label}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-sal-north-frontage-reopen', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views, 'camera': camera,
    })
    print('SAL309_NORTH_FRONTAGE_REOPENED', flush=True)


if __name__ == '__main__':
    build()

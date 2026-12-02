"""Restore St Clement's photographed corner attic window and Clare Market glazing."""

import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_columbia_garrick308 import face_signature
from refine_cow_exterior255 import components
from refine_cowdray_street_glazing308 import optical_state
from refine_pankhurst_return307 import geometry, mesh_tree
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


BASE = ROOT / 'result/blender/v308-verified/LSE_campus_detailed_v308.blend'
BASE_SHA = '8bd544379c61bf9f8f1f1675527643cb1324eefbbb1f4d8f402a6a6d5602dad9'
OUT = ROOT / 'result/blender/stc-glazing309'
COMPONENT = OUT / 'component.blend'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = 'STC_EXTERIOR'
WALL = 'STC197_FINISH_STC_NEXT_attic_opening_walls'
PANE = 'STC197_FINISH_GLASS181_STC_D5_recessed_glass_glass'
TRIMMED_WALL = 'STC309_retained_attic_walls'
CORNER_WALL = 'STC309_corner_masonry_reveal'
WINDOW_FRAME = 'STC309_corner_window_frame'
WINDOW_GLASS = 'STC309_corner_window_glass'
STREET_GLASS = 'STC309_clare_market_upper_glass'
GEOMETRY = (TRIMMED_WALL, CORNER_WALL, WINDOW_FRAME, WINDOW_GLASS, STREET_GLASS)
ARCHIVE = (WALL, PANE)
PALE_FRAME = 'STC197_FINISH_pale-painted-frame_STC11_frame'
FINISH = 'STC309_neutral_clear_glass'
COLOR = (.245, .255, .246, 1.0)
OPACITY = .86
TRANSMISSION = .5
ROUGHNESS = .15
UP = Vector((0, 0, 1))
FOV = 40
PHOTOGRAPHS = (
    {'path': 'data/collections/stc-glazing309/lse-portugal-clare-2024.jpg',
     'sha256': 'de9c17a3203d0c58c49b4b4b7a29e764b84b1d85245257047e96208cd11467e4',
     'url': 'https://www.linkedin.com/posts/london-school-of-economics_whats-your-favourite-piece-of-art-on-campus-activity-7231963424417542145-cYpX',
     'photoCaptureDate': '2024', 'publicationDate': '2024-08-21',
     'observation': 'LSE photo looking up from Portugal Street. The one stood-back attic window is directly above the Thames mural. Clare Market recesses have grey, silver-reflecting glazing.'},
    {'path': 'data/collections/campus_photos_round2/images/STC/STC_geograph_7222785_01.jpg',
     'sha256': '64694d6e29bca62c784e4751367db7625df7d1ef58c84aeab15de3855cafe536',
     'url': 'https://www.geograph.org.uk/photo/7222785', 'photoCaptureDate': '2022-06-01',
     'observation': 'Stephen Craven, CC BY-SA. Portugal and Clare Market turn, Thames artwork, vertical recess and four full-height window rows.'},
)


@dataclass(frozen=True)
class Edge:
    start: Vector
    tangent: Vector
    outward: Vector
    length: float

    def world(self, x, depth, z):
        return self.start + self.tangent * x + self.outward * depth + UP * z

    def local(self, point):
        relative = point - self.start
        return relative.dot(self.tangent), relative.dot(self.outward), point.z


def street_edge(index):
    ring = next(item['rings'][0] for item in read(SITE)['buildings'] if item['code'] == 'STC')
    start, end = (Vector((*ring[i], 0)) for i in (index, (index + 1) % len(ring)))
    tangent = (end - start).normalized()
    return Edge(start, tangent, UP.cross(tangent), (end - start).length)


def extent(points):
    return tuple((min(v[i] for v in points), max(v[i] for v in points)) for i in range(3))


def corner_wall(source, edge):
    coordinates = [edge.local(source.matrix_world @ v.co) for v in source.data.vertices]
    matches = []
    for group in components(source):
        bounds = extent([coordinates[index] for index in group])
        if abs(bounds[0][0]) < .00005 and abs(bounds[0][1] - edge.length) < .00005:
            matches.append((group, bounds))
    (group, bounds), = matches
    assert len(group) == 8 and len(source.data.polygons) == 672
    assert all(abs(actual - expected) < .00005 for measured, nominal in zip(bounds, ((0, edge.length), (-.81, -.59), (18.14, 19.86)))
               for actual, expected in zip(measured, nominal)), bounds
    faces = {face.index for face in source.data.polygons if set(face.vertices) <= group}
    assert len(faces) == 6
    return faces, bounds


def opening(edge):
    # The 2024 corner is about two-fifths glazed at the inset attic wall.
    centre = edge.length / 2
    return centre - .715, centre + .715, 18.79, 19.57


def street_panes(source):
    edge = street_edge(5)
    glass = source.data
    groups = components(source)
    assert len(groups) == 149 and len(glass.polygons) == 894
    panes = []
    for group in groups:
        assert len(group) == 8
        points = [source.matrix_world @ glass.vertices[i].co for i in group]
        centre = sum(points, Vector()) / len(points)
        along, depth, z = edge.local(centre)
        if not (.2 < along < edge.length - .2 and abs(depth + .35) < .00005 and z > 4):
            continue
        faces = {face.index for face in glass.polygons if set(face.vertices) <= group}
        assert len(faces) == 6
        panes.append((centre, faces))
    assert Counter(round(centre.z, 2) for centre, _ in panes) == {5.46: 14, 9.01: 14, 12.56: 14, 16.11: 14}
    return edge, panes


def facade_part(name, material):
    materials[name] = material
    return Geometry('STC', name, name)


def finish_part(part, name):
    obj = part.finish()
    obj.name = obj.data.name = name
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    return obj


def box(part, edge, left, right, back, front, sill, head):
    vertices = [edge.world(x, depth, z) for x in (left, right)
                for depth in (back, front) for z in (sill, head)]
    part.add(vertices, ((0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1),
                        (2, 3, 7, 6), (0, 1, 3, 2), (4, 6, 7, 5)))


def wall_reveal(edge, bounds, material):
    (left, right), (back, front), (sill, head) = bounds
    x0, x1, z0, z1 = opening(edge)
    profile = ((left, sill), (right, sill), (right, head), (left, head),
               (x0, z0), (x1, z0), (x1, z1), (x0, z1))
    vertices = [edge.world(x, depth, z) for depth in (front, back) for x, z in profile]
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        faces.extend(((j, i, i + 4, j + 4), (i + 8, j + 8, j + 12, i + 12),
                      (i, j, j + 8, i + 8), (j + 4, i + 4, i + 12, j + 12)))
    part = facade_part(CORNER_WALL, material)
    part.add(vertices, faces)
    return finish_part(part, CORNER_WALL)


def sash(edge, wall_front, material):
    x0, x1, z0, z1 = opening(edge)
    back, front = wall_front - .155, wall_front - .085
    width = .062
    rail_centre = 19.41
    spans = ((z0, z0 + width), (rail_centre - .018, rail_centre + .018), (z1 - width, z1))
    frame = facade_part(WINDOW_FRAME, bpy.data.materials[PALE_FRAME])
    for left, right in ((x0, x0 + width), (x1 - width, x1)):
        box(frame, edge, left, right, back, front, z0, z1)
    glass = facade_part(WINDOW_GLASS, material)
    for sill, head in spans:
        box(frame, edge, x0 + width, x1 - width, back, front, sill, head)
    for lower, upper in zip(spans, spans[1:]):
        box(glass, edge, x0 + width, x1 - width, front - .043, front - .028, lower[1], upper[0])
    return finish_part(frame, WINDOW_FRAME), finish_part(glass, WINDOW_GLASS)


def clone(source, name):
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = name
    obj['originalObject'] = source.name
    obj['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def archive_sources():
    for name in ARCHIVE:
        original = bpy.data.objects[name]
        original.hide_render = True
        set_layer_hidden(original, True)
    bpy.context.view_layer.update()


def retained_exterior():
    return {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].all_objects
            if obj.name not in GEOMETRY and obj.name not in ARCHIVE}


def triangle_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def verify_fit():
    originals = [bpy.data.objects[name] for name in ARCHIVE]
    owned = [bpy.data.objects[name] for name in GEOMETRY]
    assert all(obj.hide_render for obj in originals) and all(not obj.hide_render for obj in owned)
    assert all(obj.users_collection == (bpy.data.collections[COLLECTION],) for obj in originals + owned)
    wall, source = originals
    remainder, reveal, frame, glass, street = owned
    corner = street_edge(6)
    old_faces, bounds = corner_wall(wall, corner)
    assert face_signature(remainder) == face_signature(wall, old_faces)
    assert list(remainder.data.materials) == list(wall.data.materials)
    assert list(reveal.data.materials) == list(wall.data.materials)
    assert remainder.matrix_world == wall.matrix_world and street.matrix_world == source.matrix_world
    assert geometry(street.data) == geometry(source.data)
    edge, panes = street_panes(source)
    replaced_faces = set().union(*(faces for _, faces in panes))
    material = bpy.data.materials[FINISH]
    new_slot = len(source.data.materials)
    assert list(street.data.materials) == [*source.data.materials, material]
    assert list(glass.data.materials) == [material]
    assert all(street.data.polygons[face.index].material_index ==
               (new_slot if face.index in replaced_faces else face.material_index) for face in source.data.polygons)
    prior = optical_state(source.data.materials[source.data.polygons[min(replaced_faces)].material_index])
    finish = optical_state(material)
    assert prior['transmission'] == 0 and prior['webOpacity'] == 1
    assert finish == {'color': list(COLOR), 'transmission': TRANSMISSION, 'roughness': ROUGHNESS,
                      'ior': 1.5, 'webOpacity': OPACITY, 'closedShell': True}

    tree = mesh_tree(street)
    for centre, faces in panes:
        for lateral in (-.23, .23):
            point = centre + edge.tangent * lateral + edge.outward * .45
            _, normal, face, distance = tree.ray_cast(point, -edge.outward, .65)
            assert face in faces and normal.dot(edge.outward) > .999 and .400 < distance < .45

    old, retained, masonry, joinery, glazing = map(mesh_tree, (wall, remainder, reveal, frame, glass))
    x0, x1, z0, z1 = opening(corner)
    front = bounds[1][1]
    tests = [(x0 + (x1 - x0) * fraction, height) for fraction in (.2, .5, .8) for height in (19.02, 19.464)]
    for x, z in tests:
        point = corner.world(x, front + .45, z)
        direction = -corner.outward
        assert old.ray_cast(point, direction, .85)[2] in old_faces
        assert all(tree.ray_cast(point, direction, .85)[0] is None for tree in (retained, masonry, joinery))
        _, normal, _, distance = glazing.ray_cast(point, direction, .85)
        assert normal.dot(corner.outward) > .999 and math.isclose(distance, .563, abs_tol=.00002)
    perimeter = ((x0 - .11, 19.1), (x1 + .11, 19.1), ((x0 + x1) / 2, z0 - .1), ((x0 + x1) / 2, z1 + .1))
    for x, z in perimeter:
        point = corner.world(x, front + .45, z)
        old_hit, old_normal, _, _ = old.ray_cast(point, -corner.outward, .75)
        hit, normal, _, _ = masonry.ray_cast(point, -corner.outward, .75)
        assert (hit - old_hit).length < .00004 and normal.dot(old_normal) > .999
    added = sum(triangle_count(obj) for obj in owned) - sum(triangle_count(obj) for obj in originals)
    assert added == 104
    return {'retainedStreetGlassBays': 149 - len(panes), 'correctedUpperStreetGlassBays': len(panes),
            'streetRayChecks': len(panes) * 2, 'atticApertureWidthM': round(x1 - x0, 2),
            'atticApertureHeightM': round(z1 - z0, 2), 'atticClearRays': len(tests),
            'atticPerimeterRays': len(perimeter), 'retainedAtticWallFaces': len(remainder.data.polygons),
            'beforeGlazing': prior, 'afterGlazing': finish, 'addedTriangles': added}


def camera_record():
    edge = street_edge(5)
    corner = street_edge(6)
    target = corner.world(corner.length / 2, 0, 13) - edge.tangent * 4.4
    position = target + edge.outward * 15 + edge.tangent * 19 - UP * 6.2
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV, 'aspectRatio': 1.25}


def open_source():
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    assert all(sha(ROOT / photo['path']) == photo['sha256'] for photo in PHOTOGRAPHS)
    open_source()
    assert all(not bpy.data.objects[name].hide_render for name in ARCHIVE)
    protected = retained_exterior()
    corner = street_edge(6)
    wall, source = (bpy.data.objects[name] for name in ARCHIVE)
    removed, bounds = corner_wall(wall, corner)
    remainder = clone(wall, TRIMMED_WALL)
    mesh = bmesh.new()
    mesh.from_mesh(remainder.data)
    mesh.faces.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.faces[index] for index in sorted(removed)], context='FACES')
    mesh.to_mesh(remainder.data)
    mesh.free()
    remainder.data.update()

    material = source.data.materials[1].copy()
    material.name = FINISH
    material.diffuse_color = COLOR
    shader = material.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = COLOR
    shader.inputs['Transmission Weight'].default_value = TRANSMISSION
    shader.inputs['Roughness'].default_value = ROUGHNESS
    material['webClosedGlazing'] = True
    material['webOpacity'] = OPACITY
    material['finishScope'] = 'Photo-estimated silver-neutral glazing at St Clement’s Clare Market exterior.'
    street = clone(source, STREET_GLASS)
    material_slot = len(street.data.materials)
    street.data.materials.append(material)
    for _, indices in street_panes(source)[1]:
        for index in indices:
            street.data.polygons[index].material_index = material_slot
    reveal = wall_reveal(corner, bounds, wall.data.materials[0])
    frame, glass = sash(corner, bounds[1][1], material)
    owned = (remainder, reveal, frame, glass, street)
    archive_sources()
    fit = verify_fit()
    assert retained_exterior() == protected
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(owned), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 309, 'building': 'STC', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT), 'fit': fit,
        'addedObjects': list(GEOMETRY), 'archivedObjects': list(ARCHIVE), 'changedObjects': [],
        'sourceHashes': {photo['path']: photo['sha256'] for photo in PHOTOGRAPHS} | {str(SITE.relative_to(ROOT)): sha(SITE)},
        'photographs': list(PHOTOGRAPHS), 'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in owned},
        'newMaterialGraphs': {FINISH: material_fingerprint(material)},
        'replacementMaterialBindings': {obj.name: [slot.name for slot in obj.data.materials] for obj in owned},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in (remainder, street)},
        'protectedObjects': protected, 'camera': camera_record(),
        'scope': 'Photographed single corner attic window above the Thames mural and upper Clare Market window glazing. Aperture dimensions and optical values are photograph-based estimates.',
    })
    print('STC309_COMPONENT', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA == audit['baselineSha256'] and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    open_source()
    assert retained_exterior() == audit['protectedObjects']
    edge = street_edge(5)
    scene = review_scene(bpy.data.collections[COLLECTION], {'frame': {'right': list(-edge.tangent), 'outward': list(edge.outward)}})
    spec = camera_record()
    camera = scene.camera
    camera.location = spec['blenderPosition']
    camera.rotation_euler = (Vector(spec['blenderTarget']) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'PERSP'
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.angle_y = math.radians(FOV)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 800
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.65, .73, .84, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .65
    before = OUT / 'before.png'
    scene.render.filepath = str(before)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert set(library.objects) == set(GEOMETRY)
        loaded.objects = library.objects
    for obj in loaded.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    archive_sources()
    for obj in loaded.objects:
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    assert material_fingerprint(bpy.data.materials[FINISH]) == audit['newMaterialGraphs'][FINISH]
    assert verify_fit() == audit['fit'] and retained_exterior() == audit['protectedObjects']
    after = OUT / 'after.png'
    scene.render.filepath = str(after)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-st-clements-glazing-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'], 'fit': audit['fit'],
        'views': {str(file.relative_to(ROOT)): sha(file) for file in (before, after)},
    })
    print('STC309_REOPENED', flush=True)


if __name__ == '__main__':
    build()

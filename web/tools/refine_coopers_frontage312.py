"""Restore the photographed 49L street colors, roof crown and shopfront fittings."""

import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_pankhurst_return307 import mesh_tree
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v311-verified/LSE_campus_detailed_v311.blend'
BASE_SHA = '7c6717da016bb066d6a29e4ccd380424951c0a71a8af5e9ac4c59db28084e090'
OUT = ROOT / 'result/blender/coopers-frontage312'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/coopers-frontage312/sources.json'
FRAMES = ROOT / 'result/blender/coopers_envelope_next/native-inventory.json'
COLLECTION = '49L_EXTERIOR'
PREFIX = '49L312_'
UP = Vector((0, 0, 1))
ROOF_LEVEL = 10.90
FOV = 36
BRICK_SOURCES = (
    '49L_D5_masonry_above_cream',
    '49L_NEXT_SHARED50_D5_masonry_below_cream',
    '49L_NEXT_SHARED50_D5_masonry_piers_cream',
)
BLUE_SOURCES = tuple('49L_NEXT_retained_masonry_' + role + '_blue' for role in ('piers', 'above', 'below'))
ROUND_PIER = '49L_NEXT_GLAZING_corner_pier_true_aperture'
RUSTICATION = '49L_NEXT_retained_blue_rustication_shutter'
RECOLORED = {name: 'brick' for name in BRICK_SOURCES} | {name: 'blue' for name in BLUE_SOURCES} | {
    '49L_NEXT_retained_blue_bay_infill': 'blue', ROUND_PIER: 'stone', RUSTICATION: 'blue_joint',
}
REMOVED = ('49L_D5_corner_parapet_cream', '49L_D5_parapet_cap_white',
           '49L_D5_restaurant_name_board_green')
NORTH_CROWN = ((.045, 11.65), (.55, 11.64), (2.2, 11.61), (3.85, 11.55),
               (5.32, 11.47), (5.58, 11.41), (5.77, 11.27), (5.94, 11.15),
               (6.11, 11.12), (6.24, 11.17), (6.38, 11.29), (6.53, 11.35), (6.73, 11.35))
CENTRE = 1.69402
SIDE_SCROLL = ((.36, 12.62), (.43, 12.54), (.54, 12.56), (.66, 12.57),
               (.81, 12.52), (1.00, 12.39), (1.11, 12.22), (1.17, 12.00),
               (1.22, 11.80), (1.29, 11.65), (1.39, 11.58), (1.52, 11.56))
PALETTE = {
    'brick': ((.80, .749, .617), .90), 'stone': ((.78, .736, .635), .78),
    'dressings': ((.70, .667, .580), .74), 'coping': ((.16, .177, .179), .85),
    'blue': ((.335, .489, .616), .78), 'blue_joint': ((.237, .354, .468), .82),
    'grille': ((.135, .227, .308), .75), 'plaque': ((.064, .182, .169), .58),
    'plaque_edge': ((.125, .260, .237), .58), 'plaque_ink': ((.037, .115, .099), .65),
    'plate': ((.83, .817, .735), .61), 'plate_ink': ((.032, .040, .041), .74),
    'lamp_mount': ((.24, .195, .113), .39), 'lamp': ((.94, .668, .294), .37),
}


class Frontage:
    def __init__(self, row):
        self.origin = Vector(row['origin'])
        self.right = Vector(row['right'])
        self.outward = Vector(row['outward'])
        self.length = row['length']
        self.angle = math.atan2(self.right.y, self.right.x)

    def point(self, station, depth, height):
        return self.origin + self.right * station + self.outward * depth + UP * height

    def coordinates(self, point):
        offset = point - self.origin
        return offset.dot(self.right), offset.dot(self.outward), offset.z

    def box(self, batch, x, z, width, height, back, front):
        batch.box(self.point(x, (back + front) / 2, z), (width, front - back, height), self.angle)

    def extrude(self, batch, outline, back, front, hole=()):
        contours = [outline, list(reversed(hole))] if hole else [outline]
        points = [point for path in contours for point in path]
        count = len(points)
        local = [[Vector((x, z, 0)) for x, z in path] for path in contours]
        triangles = tessellate_polygon(local)
        assert triangles
        vertices = [self.point(x, depth, z) for depth in (front, back) for x, z in points]
        faces = [tuple(face) for face in triangles]
        faces.extend(tuple(count + index for index in reversed(face)) for face in triangles)
        start = 0
        for path in contours:
            for i in range(len(path)):
                a, b = start + i, start + (i + 1) % len(path)
                faces.append((a, b, b + count, a + count))
            start += len(path)
        batch.add(vertices, faces)


def frontages():
    frames = read(FRAMES)['frames']
    return [Frontage(frames[str(index)]) for index in (0, 6, 5)]


def finishes():
    authored = {}
    for role, (color, roughness) in PALETTE.items():
        material = bpy.data.materials.new(PREFIX + role)
        material.diffuse_color = (*color, 1)
        material.use_nodes = True
        nodes = material.node_tree.nodes
        shader = nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value = (*color, 1)
        shader.inputs['Roughness'].default_value = roughness
        if role == 'brick':
            texture = nodes.new('ShaderNodeTexBrick')
            texture.inputs['Scale'].default_value = 1.0
            texture.inputs['Brick Width'].default_value = .218
            texture.inputs['Row Height'].default_value = .073
            texture.inputs['Mortar Size'].default_value = .004
            texture.inputs['Color1'].default_value = (*color, 1)
            texture.inputs['Color2'].default_value = (.74, .688, .574, 1)
            texture.inputs['Mortar'].default_value = (.66, .618, .523, 1)
            bump = nodes.new('ShaderNodeBump')
            bump.invert = True
            bump.inputs['Distance'].default_value = .008
            bump.inputs['Strength'].default_value = .20
            links = material.node_tree.links
            links.new(nodes.new('ShaderNodeTexCoord').outputs['UV'], texture.inputs['Vector'])
            links.new(texture.outputs['Color'], shader.inputs['Base Color'])
            links.new(texture.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
        if role == 'lamp':
            material['webEmission'] = True
            shader.inputs['Emission Color'].default_value = (1, .69, .35, 1)
            shader.inputs['Emission Strength'].default_value = .70
        authored[role] = material
    materials.update(authored)
    return authored


def clone(source):
    copy = source.copy()
    copy.data = source.data.copy()
    copy.name = copy.data.name = PREFIX + 'revised_' + source.name
    copy['originalObject'] = source.name
    copy['webGeometrySource'] = geometry_policy_name(source)
    if 'destinationCollection' in copy:
        del copy['destinationCollection']
    for collection in source.users_collection:
        collection.objects.link(copy)
    return copy


def metric_brick_uv(copy):
    layer = copy.data.uv_layers.active
    assert layer
    for face in copy.data.polygons:
        # Slot 1 belongs to the adjacent 50A return and keeps its original UVs.
        if face.material_index != 0 or abs(face.normal.z) > .2:
            continue
        along = face.normal.cross(UP).normalized()
        for loop in face.loop_indices:
            point = copy.matrix_world @ copy.data.vertices[copy.data.loops[loop].vertex_index].co
            layer.data[loop].uv = (along.dot(point), point.z)


def recolored_shell():
    copies = []
    for name, role in RECOLORED.items():
        source = bpy.data.objects[name]
        copy = clone(source)
        copy.data.materials[0] = materials[role]
        if role == 'brick':
            metric_brick_uv(copy)
        copies.append(copy)
    return copies


def batch(group, role):
    item = Geometry('49L', group, role)
    item.name = PREFIX + group
    return item


def cornice(north, corner, side):
    parapet, stone, dark = (batch('north_painted_brick_parapet', 'brick'),
                           batch('banded_stone_dentils', 'dressings'), batch('weathered_coping', 'coping'))
    north.extrude(parapet, [(NORTH_CROWN[0][0], 10.94), (NORTH_CROWN[-1][0], 10.94),
                           *reversed(NORTH_CROWN)], -.39, -.04)
    # The visible dip and rolled ends share the coping section across the two-sided crown.
    north.extrude(dark, [*NORTH_CROWN, *[(x, z + .067) for x, z in reversed(NORTH_CROWN)]], -.44, .036)
    north.box(stone, north.length / 2, 11.075, north.length - .09, .092, -.04, .256)
    corner.box(stone, corner.length / 2, 11.074, corner.length - .16, .092, -.04, .254)
    side.box(stone, side.length / 2, 11.074, side.length - .16, .092, -.04, .254)
    for frame, end_clearance, step in ((north, .22, .29), (corner, .20, .27), (side, .23, .29)):
        count = int((frame.length - 2 * end_clearance) / step) + 1
        for index in range(count):
            station = frame.length / 2 + (index - (count - 1) / 2) * step
            frame.box(stone, station, 10.83, .119, .082, .003, .185)
    return parapet, stone, dark


def scroll_profile(direction):
    return [(CENTRE + direction * x, z) for x, z in SIDE_SCROLL]


def volute(corner, batch, x, z, direction):
    sides = [[], []]
    for step in range(23):
        ratio = step / 22
        angle = ratio * math.tau * 1.15
        radius = .203 - ratio * .16
        for path, offset in zip(sides, (-.024, .024)):
            r = radius + offset
            path.append((x + direction * r * math.cos(angle), z + r * math.sin(angle)))
    corner.extrude(batch, sides[0] + list(reversed(sides[1])), .131, .175)


def corner_crown(corner, dark):
    crown, carving = batch('corner_crown_masonry', 'stone'), batch('corner_crown_mouldings', 'dressings')
    outline = [(CENTRE - 1.52, 11.09), (CENTRE + 1.52, 11.09),
               *reversed(scroll_profile(1)), *scroll_profile(-1)]
    corner.extrude(crown, outline, -.62, .061)
    corner.box(crown, CENTRE, 12.05, .93, 1.56, -.54, .126)
    for z, width, thickness, back, front in (
        (11.16, 3.20, .113, -.72, .211), (11.30, 2.98, .102, -.68, .159),
        (12.80, .98, .090, -.59, .166), (12.90, 1.13, .115, -.67, .202),
        (13.01, 1.26, .110, -.75, .239),
    ):
        corner.box(carving, CENTRE, z, width, thickness, back, front)
    corner.box(dark, CENTRE, 13.092, 1.34, .052, -.779, .271)
    for direction in (-1, 1):
        volute(corner, carving, CENTRE + direction * .641, 12.405, direction)
    corner.extrude(carving, [(CENTRE - .172, 12.44), (CENTRE - .144, 12.16), (CENTRE - .054, 12.08),
                             (CENTRE + .054, 12.08), (CENTRE + .144, 12.16), (CENTRE + .172, 12.44),
                             (CENTRE + .106, 12.51), (CENTRE - .106, 12.51)], .124, .154)
    return crown, carving


def octagon(x, z, width, height):
    return [(x + u * width / 2, z + v * height / 2) for u, v in
            ((-.63, -1), (.63, -1), (1, -.71), (1, .71), (.63, 1), (-.63, 1), (-1, .71), (-1, -.71))]


def text_mesh(frame, output, text, x, z, size, depth, role):
    font = bpy.data.curves.new(PREFIX + output, 'FONT')
    font.body, font.align_x, font.size = text, 'CENTER', size
    font.resolution_u = 3
    obj = bpy.data.objects.new(font.name, font)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj.location = frame.point(x, depth, z)
    obj.rotation_euler = Matrix((-frame.right, UP, frame.outward)).transposed().to_euler()
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    mesh.name = obj.name
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(font)
    text_object = bpy.data.objects.new(mesh.name, mesh)
    bpy.data.collections[COLLECTION].objects.link(text_object)
    text_object.location = frame.point(x, depth, z)
    text_object.rotation_euler = Matrix((-frame.right, UP, frame.outward)).transposed().to_euler()
    mesh.materials.append(materials[role])
    return text_object


def ground_fittings(north, corner):
    plaque, edge, grille, plate, lamps, mounts = (
        batch('octagonal_venue_plaque', 'plaque'), batch('venue_plaque_chamfer', 'plaque_edge'),
        batch('low_vent_and_louvres', 'grille'), batch('lincolns_inn_fields_street_plate', 'plate'),
        batch('canopy_warm_domes', 'lamp'), batch('canopy_lamp_mounts', 'lamp_mount'),
    )
    outside = octagon(3.59, 2.10, 1.02, 1.37)
    inside = octagon(3.59, 2.10, .91, 1.26)
    north.extrude(plaque, outside, -.012, .041)
    north.extrude(edge, outside, .039, .064, inside)
    north.box(grille, 4.84, .255, 2.08, .31, -.012, .032)
    slats = batch('low_vent_blue_slats', 'blue_joint')
    for row in range(7):
        north.box(slats, 4.84, .141 + row * .038, 2.025, .014, .03, .053)
    north.box(plate, .83, 4.055, .98, .34, -.012, .049)
    for index in (3, 8, 16, 21):
        theta = index * math.pi / 24
        x = CENTRE + .94 * math.cos(theta)
        z = 2.75 + .55 * math.sin(theta)
        corner.box(mounts, x, z - .019, .079, .039, .858, .959)
        corner.box(lamps, x, z - .053, .046, .033, .885, .946)
    labels = [text_mesh(north, 'street_plate_text', 'LINCOLN’S INN\nFIELDS WC2', .83, 4.105, .094, .052, 'plate_ink'),
              text_mesh(north, 'venue_plaque_text', 'Coopers', 3.59, 2.10, .132, .043, 'plaque_ink')]
    return [plaque, edge, grille, slats, plate, lamps, mounts], labels


def finish(item):
    obj = item.finish()
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
    assert all(edge.is_manifold for edge in mesh.edges), obj.name
    assert min(face.calc_area() for face in mesh.faces) > .0000001, obj.name
    mesh.to_mesh(obj.data)
    mesh.free()
    if item.material == materials['brick']:
        metric_brick_uv(obj)
    obj['scope'] = 'Photograph-registered street details. Small mouldings and depth are estimated.'
    return obj


def archived_names():
    return (*RECOLORED, *REMOVED, *[obj.name for obj in bpy.data.collections[COLLECTION].objects
                                  if obj.type == 'FONT' and obj.name.startswith('49L_D5_sign') and not obj.hide_render])


def set_visibility(archives):
    for name in archives:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()


def verify_fit():
    north, corner, _ = frontages()
    collection = bpy.data.collections[COLLECTION]
    retained_slots = 0
    for name, role in RECOLORED.items():
        source, revised = bpy.data.objects[name], bpy.data.objects[PREFIX + 'revised_' + name]
        assert source.hide_render and not revised.hide_render
        assert source.users_collection == revised.users_collection == (collection,), name
        assert source.matrix_world == revised.matrix_world and len(source.data.vertices) == len(revised.data.vertices), name
        assert all(a.co == b.co for a, b in zip(source.data.vertices, revised.data.vertices)), name
        assert all(a.vertices[:] == b.vertices[:] and a.material_index == b.material_index
                   for a, b in zip(source.data.polygons, revised.data.polygons)), name
        assert list(revised.data.materials[1:]) == list(source.data.materials[1:]), name
        assert revised.data.materials[0].name == PREFIX + role
        if role == 'brick':
            old, new = source.data.uv_layers.active.data, revised.data.uv_layers.active.data
            assert all(old[i].uv == new[i].uv for face in source.data.polygons
                       if face.material_index != 0 for i in face.loop_indices), name
        retained_slots += len(revised.data.materials) - 1

    coping = mesh_tree(bpy.data.objects[PREFIX + 'weathered_coping'])
    for x, z in NORTH_CROWN[1:-1]:
        hit = coping.ray_cast(north.point(x, -.25, 13.35), -UP, 3)[0]
        assert hit is not None and abs(hit.z - z - .067) < .001, (x, z)
    cap = coping.ray_cast(corner.point(CENTRE, -.32, 13.6), -UP, 1)[0]
    assert cap is not None and abs(cap.z - 13.118) < .001
    assert all(bpy.data.objects[name].hide_render for name in REMOVED)
    assert not bpy.data.objects['49L_D5_roof'].hide_render

    wall_objects = [bpy.data.objects[PREFIX + 'revised_' + name] for name in (*BLUE_SOURCES, *BRICK_SOURCES)]
    vertices, faces = [], []
    for obj in wall_objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset + index for index in face.vertices) for face in obj.data.polygons)
    wall = BVHTree.FromPolygons(vertices, faces)
    fixtures = (('octagonal_venue_plaque', 3.59, 2.10), ('low_vent_and_louvres', 4.84, .255),
                ('lincolns_inn_fields_street_plate', .83, 4.055))
    for label, x, z in fixtures:
        origin = north.point(x, .34, z)
        host = wall.ray_cast(origin, -north.outward, .55)[0]
        assert host is not None and abs(north.coordinates(host)[1]) < .015, label
        detail = mesh_tree(bpy.data.objects[PREFIX + label])
        assert detail.overlap(wall), label
    canopy = mesh_tree(bpy.data.objects['49L_D5_curved_canopy_black'])
    mounts = mesh_tree(bpy.data.objects[PREFIX + 'canopy_lamp_mounts'])
    assert mounts.overlap(canopy), 'Lamp mounts must meet the canopy'
    assert not bpy.data.objects['GLASS181_49L_NEXT_GLAZING_street_window_panes'].hide_render
    assert not bpy.data.objects['49L_NEXT_GLAZING_fireexit_oculus'].hide_render

    additions = [obj for obj in collection.objects if obj.name.startswith(PREFIX) and 'originalObject' not in obj]
    triangles = sum(len(face.vertices) - 2 for obj in additions for face in obj.data.polygons)
    assert 0 < triangles < 2600, triangles
    return {'frontageMeters': round(north.length, 3), 'cornerCapHeightMeters': 13.118,
            'parapetProfileProbes': len(NORTH_CROWN) - 2, 'repaintedBatches': len(RECOLORED),
            'preservedAdjoiningMaterialSlots': retained_slots, 'registeredGroundFixtures': len(fixtures),
            'canopyLamps': 4, 'newGeometryTriangles': triangles}


def camera_record():
    north, corner, _ = frontages()
    target = north.point(1.48, -.08, 6.47)
    position = target + north.outward * 19 + corner.outward * 6.5 - UP * 2.8
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y], 'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV, 'aspectRatio': 1.25}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    reference = read(SOURCES)
    hashes = {row['path']: row['sha256'] for row in reference['references']}
    hashes.update({str(path.relative_to(ROOT)): sha(path) for path in (SOURCES, FRAMES)})
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    north, corner, side = frontages()
    archives = archived_names()
    authored = finishes()
    candidates = recolored_shell()
    parapet, stone, dark = cornice(north, corner, side)
    crown, carving = corner_crown(corner, dark)
    fittings, labels = ground_fittings(north, corner)
    candidates.extend([finish(item) for item in (parapet, stone, dark, crown, carving, *fittings)] + labels)
    set_visibility(archives)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(candidates), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 312, 'building': '49L', 'destinationCollection': COLLECTION, 'baselineSha256': BASE_SHA,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'addedObjects': [obj.name for obj in candidates], 'archivedObjects': list(archives), 'changedObjects': [],
        'sourceHashes': hashes, 'photographs': reference['references'], 'camera': camera_record(), 'fit': fit,
        'newMaterialGraphs': {material.name: material_fingerprint(material) for material in authored.values()},
        'replacementMaterialBindings': {obj.name: [material.name for material in obj.data.materials] for obj in candidates},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in candidates if 'originalObject' in obj},
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in candidates}, 'scope': reference['limitations'],
    })
    print('COOPERS312_SAVED', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == audit['baselineSha256'] == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    collection = bpy.data.collections[COLLECTION]
    north, _, _ = frontages()
    scene = review_scene(collection, {'frame': {'right': list(north.right), 'outward': list(north.outward)}})
    camera = camera_record()
    target = Vector(camera['blenderTarget'])
    scene.camera.location = camera['blenderPosition']
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.type, scene.camera.data.sensor_fit = 'PERSP', 'VERTICAL'
    scene.camera.data.angle_y = math.radians(FOV)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 800
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.75, .79, .82, 1)
    background.inputs['Strength'].default_value = .69
    views = {}
    for label in ('before', 'after'):
        if label == 'after':
            bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
            with bpy.data.libraries.load(str(COMPONENT)) as (library, target_objects):
                assert set(audit['addedObjects']) == set(library.objects)
                target_objects.objects = audit['addedObjects']
            for obj in target_objects.objects:
                for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
                    obj.data.materials[index] = bpy.data.materials[name]
                collection.objects.link(obj)
            set_visibility(audit['archivedObjects'])
            for obj in target_objects.objects:
                assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name], obj.name
            for name, fingerprint in audit['newMaterialGraphs'].items():
                assert material_fingerprint(bpy.data.materials[name]) == fingerprint, name
            assert verify_fit() == audit['fit']
            bpy.context.window.scene = scene
        image = OUT / f'{label}.png'
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(image.relative_to(ROOT))] = sha(image)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-coopers-frontage-reopen', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': audit['fit'], 'views': views, 'camera': camera,
    })
    print('COOPERS312_REOPENED', flush=True)


if __name__ == '__main__':
    build()

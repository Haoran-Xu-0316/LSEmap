"""Restore the two photographed fanlight patterns on 51 Lincoln's Inn Fields."""

import ast
from collections import Counter
import json
from math import cos, pi, radians, sin
from pathlib import Path
import re
import struct
import sys
from tempfile import TemporaryDirectory

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_shf_front_glazing317 import object_tree, triangles
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v319-verified/LSE_campus_detailed_v319.blend'
BASE_SHA = '338e37d70d6221e48259324d8b65e29feb11ac9d60d3e170f2879d715ac1052b'
OUT = ROOT / 'result/blender/51l-fanlights320'
COMPONENT = OUT / 'component.blend'
REGISTRATION = ROOT / 'result/blender/stage92/lincolns-three-bay-audit.json'
REFERENCES = ROOT / 'data/collections/51l-exterior311/sources.json'
COLLECTION = '51L_EXTERIOR'
ORIGINAL = '51L_D5_threebay92_metal'
FRAME = '51L320_Lincoln_fanlight_frames'
GLASS = '51L204_GLASS181_51L_D5_threebay92_glass'
MATERIAL = 'EXT20_metal'
FOV = 41
UP = Vector((0, 0, 1))
ANGLES = (radians(46), radians(134))
INNER_RATIO = .45
BAR_WIDTH = .042
BAR_FRONT = .046
BAR_BACK = -.051


class Frontage:
    def __init__(self):
        registration = read(REGISTRATION)
        frame = registration['frame']
        self.origin, self.right, self.outward = (Vector(frame[key]) for key in ('origin', 'right', 'normal'))
        self.windows = [row for row in registration['windows'] if row['floor'] == 0 and not row['timberEntry']]
        assert [row['bay'] for row in self.windows] == [1, 2]

    def world(self, x, depth, z):
        return self.origin + self.right * x + self.outward * depth + UP * z

    def local(self, point):
        offset = point - self.origin
        return Vector((offset.dot(self.right), offset.dot(self.outward), offset.z))


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def replaced_bars(mesh, source, frontage):
    remaining = set(mesh.verts)
    obsolete = set()
    checked = Counter()
    while remaining:
        todo = [remaining.pop()]
        group = set(todo)
        for vertex in todo:
            neighbours = {edge.other_vert(vertex) for edge in vertex.link_edges} & remaining
            remaining.difference_update(neighbours)
            group.update(neighbours)
            todo.extend(neighbours)
        points = [frontage.local(source.matrix_world @ vertex.co) for vertex in group]
        x, z = sum(p.x for p in points) / len(points), sum(p.z for p in points) / len(points)
        width = max(p.x for p in points) - min(p.x for p in points)
        for row in frontage.windows:
            center, spring, radius = (row[key] for key in ('centerX', 'spring', 'radius'))
            dx = abs(x - center)
            body_post = dx < radius * .4 and abs(z - (spring + .4) / 2) < .0001
            crown_post = dx < .0001 and abs(z - spring - radius / 2) < .0001
            spring_rail = dx < .0001 and abs(z - spring) < .0001 and width > 1.5
            if body_post or crown_post or spring_rail:
                assert len(group) == 8
                obsolete.update(group)
                checked[row['bay']] += 1
    assert checked == {1: 5, 2: 5}, checked
    return obsolete


def add_prism(mesh, outline, frontage, inverse, front=BAR_FRONT):
    vertices = [mesh.verts.new(inverse @ frontage.world(x, depth, z))
                for depth in (BAR_BACK, front) for x, z in outline]
    width = len(outline)
    mesh.faces.new(vertices[:width])
    mesh.faces.new(tuple(reversed(vertices[width:])))
    for index in range(width):
        following = (index + 1) % width
        mesh.faces.new((vertices[index], vertices[index + width], vertices[following + width], vertices[following]))


def add_bar(mesh, start, end, frontage, inverse, front=BAR_FRONT):
    start, end = Vector(start), Vector(end)
    delta = (end - start).normalized()
    side = Vector((-delta.y, delta.x)) * BAR_WIDTH / 2
    add_prism(mesh, (start - side, end - side, end + side, start + side), frontage, inverse, front)


def add_fanlights(mesh, frontage, inverse):
    for row in frontage.windows:
        center, spring, radius = (row[key] for key in ('centerX', 'spring', 'radius'))
        inner = radius * INNER_RATIO
        def polar(r, angle):
            return center + r * cos(angle), spring + r * sin(angle)

        steps = 20
        angles = [pi * index / steps for index in range(steps + 1)]
        outer_ring = [polar(inner + BAR_WIDTH / 2, angle) for angle in angles]
        inner_ring = [polar(inner - BAR_WIDTH / 2, angle) for angle in reversed(angles)]
        add_prism(mesh, (*outer_ring, *inner_ring), frontage, inverse)
        for direction in (-1, 1):
            jamb = center + direction * inner
            add_bar(mesh, (jamb, .4), (jamb, spring), frontage, inverse)
        # Slightly set back the bars where they meet the curved metal bead.
        for angle in (0, *ANGLES, pi):
            add_bar(mesh, polar(inner + BAR_WIDTH * .25, angle), polar(radius + .006, angle),
                    frontage, inverse, BAR_FRONT - .007)


def face_signatures(mesh, omit=()):
    """Compare retained faces independently of mesh indexing and loop starts."""
    faces = Counter()
    layers = list(mesh.loops.layers.uv.values())
    for face in mesh.faces:
        if any(vertex in omit for vertex in face.verts):
            continue
        corners = tuple((tuple(loop.vert.co), tuple(tuple(loop[layer].uv) for layer in layers))
                        for loop in face.loops)
        start = min(range(len(corners)), key=corners.__getitem__)
        faces[(face.material_index, corners[start:] + corners[:start])] += 1
    return faces


def verify_fit():
    frontage = Frontage()
    source = bpy.data.objects[ORIGINAL]
    frame = bpy.data.objects[FRAME]
    assert source.hide_render and not frame.hide_render
    assert list(frame.data.materials.keys()) == [MATERIAL]
    assert bpy.data.objects[GLASS].name == GLASS and not bpy.data.objects[GLASS].hide_render
    old_mesh, new_mesh = bmesh.new(), bmesh.new()
    old_mesh.from_mesh(source.data)
    new_mesh.from_mesh(frame.data)
    retained = face_signatures(old_mesh, replaced_bars(old_mesh, source, frontage))
    assert not retained - face_signatures(new_mesh)
    old_mesh.free()
    new_mesh.free()
    objects = [obj for obj in bpy.data.collections[COLLECTION].all_objects
               if obj.type == 'MESH' and not obj.hide_render]
    tree, owners = object_tree(objects)

    def hit(x, z):
        _, _, index, distance = tree.ray_cast(frontage.world(x, .60, z), -frontage.outward, .80)
        assert index is not None, (x, z)
        return owners[index], distance

    glass_probes = frame_probes = 0
    for row in frontage.windows:
        center, spring, radius = (row[key] for key in ('centerX', 'spring', 'radius'))
        inner = radius * INNER_RATIO
        for x, z in ((center, .91), (center, spring + radius * .75), (center, spring + inner * .62),
                     (center, spring), (center + radius * .69, spring + radius * .25)):
            owner, distance = hit(x, z)
            assert owner == GLASS and abs(distance - .755) < .001, (row['bay'], x, z, owner, distance)
            glass_probes += 1
        for x, z in ((center - inner, .91), (center + inner, .91),
                     (center, spring + inner), (center - radius * .74, spring),
                     (center + radius * .74, spring),
                     *((center + radius * .70 * cos(angle), spring + radius * .70 * sin(angle))
                       for angle in ANGLES)):
            owner, distance = hit(x, z)
            assert owner == FRAME and .552 < distance < .565, (row['bay'], x, z, owner, distance)
            frame_probes += 1
    delta = triangles(frame) - triangles(source)
    assert 200 < delta < 400, delta
    return {'fanlights': len(frontage.windows), 'spokesPerFanlight': len(ANGLES),
            'originalFacesExactlyRetained': sum(retained.values()), 'framingRayProbes': frame_probes,
            'retainedGlassRayProbes': glass_probes, 'glassInsetFromNewBarMetres': .201,
            'netTriangles': delta, 'newMaterials': 0, 'newTextures': 0}


def camera_pose(frontage):
    target = frontage.world(5.98, 0, 2.40)
    return target + frontage.outward * 7.8 + frontage.right * .52 + UP * .22, target


def web_camera(frontage):
    position, target = camera_pose(frontage)
    return {'position': [position.x, position.z, -position.y], 'target': [target.x, target.z, -target.y],
            'fov': FOV, 'referenceAspect': 1.25}


def photographs():
    references = read(REFERENCES)['references']
    notes = (
        'Official corner photograph shows the dark curved inner bar on the Lincoln’s Inn Fields arch.',
        'The two glazed Lincoln’s Inn Fields arches show inner semicircles, paired diagonal spokes and short shoulder transoms. The third arch is a timber doorway.',
    )
    checked = [{**entry, 'observations': note} for entry, note in zip(references, notes, strict=True)]
    hashes = {entry['path']: entry['sha256'] for entry in checked}
    hashes[str(REGISTRATION.relative_to(ROOT))] = sha(REGISTRATION)
    assert all(sha(ROOT / name) == digest for name, digest in hashes.items())
    return checked, hashes


def show_improved(improved):
    for name, hidden in ((ORIGINAL, improved), (FRAME, not improved)):
        obj = bpy.data.objects[name]
        obj.hide_render = hidden
        set_layer_hidden(obj, hidden)
    bpy.context.view_layer.update()


def build():
    open_base()
    references, hashes = photographs()
    frontage = Frontage()
    source = bpy.data.objects[ORIGINAL]
    assert not source.hide_render and not source.parent and not source.modifiers
    frame = source.copy()
    frame.name = FRAME
    frame.data = source.data.copy()
    frame.data.name = FRAME
    frame['destinationCollection'] = COLLECTION
    frame['originalObject'] = ORIGINAL
    frame['webGeometrySource'] = ORIGINAL
    bpy.data.collections[COLLECTION].objects.link(frame)
    bpy.context.view_layer.update()
    mesh = bmesh.new()
    mesh.from_mesh(frame.data)
    bmesh.ops.delete(mesh, geom=list(replaced_bars(mesh, source, frontage)), context='VERTS')
    add_fanlights(mesh, frontage, frame.matrix_world.inverted())
    mesh.to_mesh(frame.data)
    mesh.free()
    frame.data.update()
    show_improved(True)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {frame}, fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 320, 'building': '51L', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'fit': fit, 'sourceHashes': hashes, 'photographs': references,
        'addedObjects': [FRAME], 'archivedObjects': [ORIGINAL], 'changedObjects': [],
        'addedFingerprints': {FRAME: object_fingerprint(frame)}, 'newMaterialGraphs': {},
        'replacementMaterialBindings': {FRAME: [MATERIAL]}, 'webGeometrySources': {FRAME: ORIGINAL},
        'scope': 'Replace the straight grilles in two park-facing arched windows with photographed fanlights.',
        'limitations': ['Frame dimensions and angles are inferred from photographs of known publication but unconfirmed capture dates.'],
        'camera': web_camera(frontage),
        'gallerySuggestions': [{'code': '51L', 'name': '51l-lincoln-fanlights', 'label': '51号临公园立面拱窗',
                                'view': web_camera(frontage)}],
    })
    print('51L320_FANLIGHTS_BUILT', fit, flush=True)


def verify_web_export(frame):
    """Run the real campus and detail export paths for the frame and glazing."""
    exporter = ROOT / 'web/tools/export_scene.py'
    names = {'source_geometry_name', 'surface_descriptor', 'web_material', 'clone_group', 'export_scene'}
    definitions = [node for node in ast.parse(exporter.read_text()).body
                   if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(definitions) == len(names)
    source_scene = bpy.context.window.scene
    glass = bpy.data.objects[GLASS]
    proof = {}
    with TemporaryDirectory(dir=OUT) as directory:
        namespace = {'bpy': bpy, 're': re, 'material_cache': {}, 'OUTPUT': Path(directory)}
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(exporter), 'exec'), namespace)
        for label, filename in (('campus', 'campus.glb'), ('detail', '51l.glb')):
            namespace.update(full_detail=label == 'detail', depsgraph=bpy.context.evaluated_depsgraph_get())
            scene = bpy.data.scenes.new('51L320_web_' + label)
            namespace['clone_group']([frame, glass], '51L', scene)
            namespace['export_scene'](scene, filename)
            raw = (Path(directory) / filename).read_bytes()
            gltf = json.loads(raw[20:20 + struct.unpack_from('<I', raw, 12)[0]])
            mesh, = gltf['meshes']
            materials = gltf['materials']
            metal, = [item for item in mesh['primitives']
                      if materials[item['material']]['name'].endswith(MATERIAL)]
            metal_triangles = gltf['accessors'][metal['indices']]['count'] // 3
            assert metal_triangles == triangles(frame)
            assert materials[metal['material']].get('alphaMode', 'OPAQUE') == 'OPAQUE'
            glazing = [mat for mat in materials if mat.get('extras', {}).get('webSurfaceRole') == 'glazing']
            assert glazing and all(mat['alphaMode'] == 'BLEND' for mat in glazing)
            assert all(abs(mat['pbrMetallicRoughness']['baseColorFactor'][3] - .72) < .00001 for mat in glazing)
            assert not gltf.get('images') and 'KHR_draco_mesh_compression' in gltf['extensionsUsed']
            proof[label] = {'exportedFrameTriangles': metal_triangles, 'retainedGlassOpacity': .72,
                            'dracoCompressed': True, 'embeddedImages': 0}
            bpy.context.window.scene = source_scene
    return proof


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / name) == digest for name, digest in audit['sourceHashes'].items())
    frontage = Frontage()
    collection = bpy.data.collections[COLLECTION]
    original = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, loaded):
        assert set(source.objects) == {FRAME}
        loaded.objects = [FRAME]
    frame, = loaded.objects
    frame.data.materials[0] = bpy.data.materials[MATERIAL]
    collection.objects.link(frame)
    bpy.context.view_layer.update()
    assert object_fingerprint(frame) == audit['addedFingerprints'][FRAME]
    show_improved(True)
    fit = verify_fit()
    assert fit == audit['fit']
    web = verify_web_export(frame)
    scene = review_scene(collection, {'frame': {'right': list(frontage.right), 'outward': list(frontage.outward)}})
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 800
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = radians(FOV)
    location, target = camera_pose(frontage)
    scene.camera.location = location
    scene.camera.rotation_euler = (target - location).to_track_quat('-Z', 'Y').to_euler()
    views = {}
    for label, improved in (('before', False), ('after', True)):
        show_improved(improved)
        path = OUT / f'{label}-lincoln-fanlights.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in original.items())
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-51l-fanlights-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': sha(COMPONENT),
        'fit': fit, 'views': views, 'nativeExteriorMeshesRetained': len(original), 'webExport': web,
    })
    print('51L320_FANLIGHTS_REOPENED', fit, flush=True)


if __name__ == '__main__':
    review() if COMPONENT.exists() else build()

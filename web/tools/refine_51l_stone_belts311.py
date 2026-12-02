"""Restore the photographed intermediate stone mouldings at 51 Lincoln's Inn Fields."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v310-verified/LSE_campus_detailed_v310.blend'
BASE_SHA = '0c8ee35da6c9ff6aee4d159d235cd97c6f2680f7dfb09e90f04ce7c182f2a7a6'
OUT = ROOT / 'result/blender/51l-exterior311'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/51l-exterior311/sources.json'
COLLECTION = '51L_EXTERIOR'
STONE = 'INFILL_stone.001'
FOV = 39
UP = Vector((0, 0, 1))
NAMES = {level: f'51L311_{level}_wraparound_stone_belt' for level in ('lower', 'upper')}

# Each profile runs from the bed of the wall along the moulded outer face.
# The second coordinate is a fraction of the photo-registered belt height.
PROFILE = (
    (-.045, 0), (.077, 0), (.090, .066), (.125, .096),
    (.140, .156), (.135, .228), (.167, .236), (.167, .313),
    (.144, .339), (.145, .475), (.181, .498), (.184, .556),
    (.220, .579), (.244, .629), (.244, .739), (.215, .764),
    (.224, .838), (.268, .869), (.268, .961), (.228, 1), (-.045, 1),
)


class Frontage:
    def __init__(self):
        config = read(SOURCES)['registration']
        registered = read(ROOT / config['corner'])
        self.controls = tuple(Vector(point) for point in registered['controls'])
        self.length = registered['frame']['length']
        self.start, _, _, self.end = self.controls
        self.lincoln = (self.controls[1] - self.start).normalized()
        self.sardinia = (self.end - self.controls[2]).normalized()
        sash_data = read(ROOT / config['sashes'])
        assert self.lincoln.dot(Vector(sash_data['frame']['right'])) > .99999
        self.short_elevation = sash_data['frame']['length']
        sashes = {sash['floor']: sash for sash in sash_data['windows']
                  if sash['bay'] == config['windowBay']}
        self.runs = {}
        for level in NAMES:
            row = config[level]
            top = sashes[row['windowFloorAbove']]['lower']
            bottom = sashes[row['windowFloorBelow']]['upper']
            above, below = row['sashAboveBottomPixelY'], row['sashBelowTopPixelY']
            scale = (top - bottom) / (below - above)
            self.runs[level] = (
                top - (row['bandBottomPixelY'] - above) * scale,
                top - (row['bandTopPixelY'] - above) * scale,
                row['visibleReturnMetres'],
            )

    def section(self, station):
        if station < 0:
            position, tangent = self.start + self.lincoln * station, self.lincoln
        elif station > self.length:
            position = self.end + self.sardinia * (station - self.length)
            tangent = self.sardinia
        else:
            t = station / self.length
            s = 1 - t
            p0, p1, p2, p3 = self.controls
            position = p0 * s**3 + p1 * (3 * s*s*t) + p2 * (3 * s*t*t) + p3 * t**3
            tangent = ((p1 - p0) * s*s + (p2 - p1) * (2*s*t) + (p3 - p2) * t*t).normalized()
        return position, UP.cross(tangent)


def stone_belt(frontage, level):
    bottom, top, side_run = frontage.runs[level]
    tail = frontage.length + side_run
    stations = [-frontage.short_elevation + .015]
    stations.extend(frontage.length * step / 24 for step in range(25))
    # The right-hand ends are embedded back into the existing masonry.
    stations.extend((tail - .22, tail - .12, tail))
    vertices = []
    width = len(PROFILE)
    for station in stations:
        position, normal = frontage.section(station)
        depth_scale = max(.015, min(1, (tail - station) / .22))
        vertices.extend(position + normal * (-.045 + (depth + .045) * depth_scale)
                        + UP * (bottom + (top - bottom) * height)
                        for depth, height in PROFILE)

    faces = []
    for section in range(len(stations) - 1):
        start = section * width
        for step in range(width):
            a, b = start + step, start + (step + 1) % width
            faces.append((a, b, b + width, a + width))
    cap = [Vector((depth, height, 0)) for depth, height in PROFILE]
    triangles = geometry.tessellate_polygon([cap])
    faces.extend(tuple(poly) for poly in triangles)
    offset = (len(stations) - 1) * width
    faces.extend(tuple(offset + index for index in reversed(poly)) for poly in triangles)
    mesh_batch = Geometry('51L', level + '_stone_belt', '51l_belt_stone')
    mesh_batch.name = NAMES[level]
    mesh_batch.add(vertices, faces)
    obj = mesh_batch.finish()
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
    mesh.to_mesh(obj.data)
    mesh.free()
    return obj


def tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend(tuple(offset + vi for vi in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def verify_fit():
    frontage = Frontage()
    collection = bpy.data.collections[COLLECTION]
    original = [obj for obj in collection.all_objects if obj.type == 'MESH' and not obj.hide_render
                and obj.name not in NAMES.values()]
    glass = [obj for obj in original if obj.name.startswith('51L204_')]
    assert len(glass) == 6
    baseline, windows = tree(original), tree(glass)
    triangles = 0
    proof = {}
    for level, name in NAMES.items():
        obj = bpy.data.objects[name]
        assert obj.name in collection.objects and not obj.hide_render
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        assert all(edge.is_manifold for edge in mesh.edges)
        assert mesh.calc_volume(signed=True) > 0.0
        mesh.free()
        visible = tree([obj])
        assert not visible.overlap(windows), level
        bottom, top, side_run = frontage.runs[level]
        samples = (-8.7, -6.0, -3.0, -.12, .05, .35, .69, 1.02, 1.44, 1.77, 2.16,
                   2.48, frontage.length + .10, frontage.length + min(.48, side_run - .21),
                   frontage.length + side_run - .28)
        spread = []
        for station in samples:
            position, normal = frontage.section(station)
            test = position + normal * .9 + UP * (bottom + (top - bottom) * .685)
            source = baseline.ray_cast(test, -normal, 1.2)[0]
            stone = visible.ray_cast(test, -normal, 1.2)[0]
            assert source is not None and stone is not None, (level, station)
            exposed = (stone - source).dot(normal)
            assert .075 < exposed < .310, (level, station, exposed)
            spread.append(exposed)

        count = sum(len(face.vertices) - 2 for face in obj.data.polygons)
        triangles += count
        proof[level] = {'bottomMetres': round(bottom, 4), 'topMetres': round(top, 4),
                        'brickBedAndReliefProbes': len(spread), 'sardiniaReturnMetres': side_run,
                        'visibleProjectionMetres': [round(min(spread), 4), round(max(spread), 4)]}
    assert triangles <= 2450
    return {'stoneBelts': proof, 'addedTriangles': triangles, 'newTextures': 0,
            'retainedGlazingBatchesWithoutIntersection': len(glass)}


def camera_record():
    frontage = Frontage()
    center, _ = frontage.section(.55 * frontage.length)
    outward = UP.cross(frontage.lincoln * .78 + frontage.sardinia * .50).normalized()
    target = center - frontage.lincoln * .50 + frontage.sardinia * 1.3 + UP * 11.35
    position = target + outward * 33.8 + UP * 5.5
    return {'blenderPosition': list(position), 'blenderTarget': list(target),
            'webPosition': [position.x, position.z, -position.y],
            'webTarget': [target.x, target.z, -target.y],
            'verticalFovDegrees': FOV, 'aspectRatio': 1.25}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    sources = read(SOURCES)
    references = sources['references']
    hashes = {ref['path']: ref['sha256'] for ref in references}
    hashes[str(SOURCES.relative_to(ROOT))] = sha(SOURCES)
    for name in ('corner', 'sashes'):
        path = sources['registration'][name]
        hashes[path] = sha(ROOT / path)
    assert all(sha(ROOT / path) == expected for path, expected in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    frontage = Frontage()
    materials['51l_belt_stone'] = bpy.data.materials[STONE]
    added = [stone_belt(frontage, level) for level in NAMES]
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 311, 'building': '51L', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'fit': fit, 'sourceHashes': hashes,
        'photographs': references, 'camera': camera_record(),
        'addedObjects': [obj.name for obj in added], 'archivedObjects': [], 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in added},
        'replacementMaterialBindings': {obj.name: [STONE] for obj in added},
        'newMaterialGraphs': {}, 'webGeometrySources': {}, 'scope': sources['limitations'],
    })
    print('51L311_STONE_BELTS_SAVED', fit, flush=True)


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == audit['baselineSha256'] == BASE_SHA
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    frontage = Frontage()
    collection = bpy.data.collections[COLLECTION]
    camera = camera_record()
    scene = review_scene(collection, {'frame': {'right': list(frontage.lincoln),
                                                'outward': list(UP.cross(frontage.lincoln))}})
    scene.camera.location = camera['blenderPosition']
    scene.camera.rotation_euler = ((Vector(camera['blenderTarget']) - scene.camera.location)
                                   .to_track_quat('-Z', 'Y').to_euler())
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.angle_y = math.radians(FOV)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 800
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.77, .79, .82, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .63
    views = {}
    for label in ('before', 'after'):
        if label == 'after':
            with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
                assert set(library.objects) == set(audit['addedObjects'])
                loaded.objects = audit['addedObjects']
            for obj in loaded.objects:
                obj.data.materials[0] = bpy.data.materials[STONE]
                collection.objects.link(obj)
                assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
            bpy.context.view_layer.update()
            assert verify_fit() == audit['fit']
        path = OUT / f'{label}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-51l-stone-belts-reopen', 'freshBlenderProcess': True,
        'baselineSha256': BASE_SHA, 'componentSha256': audit['componentSha256'],
        'fit': audit['fit'], 'views': views, 'camera': camera,
    })
    print('51L311_STONE_BELTS_REOPENED', flush=True)


if __name__ == '__main__':
    build()

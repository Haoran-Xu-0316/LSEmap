"""Fit the photographed Lincoln’s Inn Fields stone arch and adjacent glazing."""

from math import cos, pi, radians, sin
from pathlib import Path
import sys

import bmesh
import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_ckk_entrance291 import ACROSS, OUTWARD, UP, box, face_record, local, tree, world
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v315-verified/LSE_campus_detailed_v315.blend'
BASE_SHA = '1f05b23d1d3dabaab072ef579eb3578ca787f3467ad73e3cb39fb82d3f173a68'
OUT = ROOT / 'result/blender/ckk-entrance-finish316'
COMPONENT = OUT / 'component.blend'
REFERENCES = ROOT / 'data/collections/ckk-entrance-finish316/sources.json'
COLLECTION = 'CKK_EXTERIOR'
PREFIX = 'CKK316_'
ARCH = 'CKK_NEXT_FRONTAGE154_lowered_arch_stones'
MASONRY = 'CKK_NEXT_ENVELOPE_masonry'
SPANDRELS = 'CKK_NEXT_FRONTAGE154_closed_arch_spandrels'
FRAME = 'CKK219_CKK_NEXT_FRONTAGE154_lowered_arch_frame'
FANLIGHT = 'CKK291_fanlight_glazing'
GLAZING = 'CKK291_retained_front_windows'
MULLIONS = 'CKK219_CKK_NEXT_ENVELOPE_centre_mullions'
SPRING = 5.30
INNER, OUTER = 1.378, 2.04
STONE_FRONT = 23.005
CLEAR_FRONT = 22.80
BAYS = (-3.50, 3.50)
ROWS = ((.60, 4.20), (5.30, 8.00))
NAMES = tuple(PREFIX + name for name in ('radiating_stone', 'arch_frame', 'fanlight',
              'retained_glazing', 'retained_mullions', 'vision_glass', 'toplights',
              'toplight_transoms', 'window_recesses', 'window_lights'))
ARCHIVED = (ARCH, FRAME, FANLIGHT, GLAZING, MULLIONS)


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def mesh(name, vertices, faces, material):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    editable = bmesh.new()
    editable.from_mesh(data)
    bmesh.ops.recalc_face_normals(editable, faces=list(editable.faces))
    editable.to_mesh(data)
    editable.free()
    data.materials.append(material)
    data.update()
    obj = bpy.data.objects.new(name, data)
    obj['destinationCollection'] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def copy_source(name, source):
    original = bpy.data.objects[source]
    assert not original.hide_render
    obj = original.copy()
    obj.data = original.data.copy()
    obj.name = obj.data.name = name
    obj['originalObject'] = original.name
    obj['webGeometrySource'] = geometry_policy_name(original)
    obj['destinationCollection'] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def finish(name, original, color, roughness, opacity, transmission):
    mat = bpy.data.materials[original].copy()
    mat.name = PREFIX + name
    mat.diffuse_color = (*color, opacity)
    mat['webOpacity'] = opacity
    surface = next(node for node in mat.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
    for key, value in (
        ('Base Color', (*color, 1)), ('Alpha', opacity), ('Metallic', 0),
        ('Roughness', roughness), ('Transmission Weight', transmission),
    ):
        surface.inputs[key].default_value = value
    return mat


def radial_point(depth, radius, theta):
    return world(depth, radius*cos(theta), SPRING+radius*sin(theta))


def stone_head(name):
    vertices, faces = [], []
    for index in range(13):
        start = index*pi/13 + (.008 if index else 0.)
        end = (index+1)*pi/13 - (.008 if index < 12 else 0.)
        angles = tuple(start + (end-start)*step/3 for step in range(4))
        rear, front = len(vertices), len(vertices)+8
        for depth in (22.897, STONE_FRONT):
            vertices.extend(radial_point(depth, INNER, theta) for theta in angles)
            vertices.extend(radial_point(depth-.024 if depth == STONE_FRONT else depth,
                                         OUTER, theta) for theta in reversed(angles))
        for step in range(3):
            outline = (step, step+1, 6-step, 7-step)
            faces.extend(tuple(section+corner for corner in outline) for section in (rear, front))
        for a in range(8):
            b = (a+1) % 8
            faces.append((rear+a, rear+b, front+b, front+a))
    return mesh(name, vertices, faces, bpy.data.objects[MASONRY].data.materials[0])


def is_adjacent_window(point):
    depth, across, height = point
    return (22.69 < depth < 23.00 and any(abs(across-centre) <= .827 for centre in BAYS)
            and any(low-.001 <= height <= high+.001 for low, high in ROWS))


def retain_other_windows(name, source):
    obj = copy_source(name, source)
    removed = {v.index for v in obj.data.vertices if is_adjacent_window(local(obj.matrix_world @ v.co))}
    assert len(removed) == 32, (source, len(removed))
    untouched = []
    for face in obj.data.polygons:
        subset = set(face.vertices)
        if subset & removed:
            assert subset <= removed, (source, face.index)
        else:
            untouched.append(face_record(obj, face))
    edit = bmesh.new()
    edit.from_mesh(obj.data)
    edit.verts.ensure_lookup_table()
    bmesh.ops.delete(edit, geom=[edit.verts[i] for i in removed], context='VERTS')
    edit.to_mesh(obj.data)
    edit.free()
    obj.data.update()
    assert sorted(untouched) == sorted(face_record(obj, face) for face in obj.data.polygons)
    return obj


def flanking_windows(names, clear, dark):
    vision, toplights, transoms, reveals, luminaires = ([[], []] for _ in range(5))

    def pane(batch, centre, low, high):
        verts, faces = batch
        first = len(verts)
        verts.extend(world(CLEAR_FRONT, centre+offset, z) for offset, z in
                     ((-.818, low), (.818, low), (.818, high), (-.818, high)))
        faces.append(tuple(range(first, first+4)))

    def recess(centre, low, high):
        verts, faces = reveals
        start = len(verts)
        rim = ((centre-.818, low), (centre+.818, low),
               (centre+.818, high), (centre-.818, high))
        verts.extend(world(depth, y, z) for depth in (22.00,22.77) for y,z in rim)
        faces.append(tuple(start+i for i in range(4)))
        for i in range(4):
            j = (i+1) % 4
            faces.append((start+j, start+i, start+i+4, start+j+4))

    for centre in BAYS:
        pane(vision, centre, .61, 3.33)
        pane(vision, centre, 5.30, 8.00)
        pane(toplights, centre, 3.39, 4.20)
        box(*transoms, (22.785, centre-.818, 3.33), (22.904, centre+.818, 3.39))
        for low, high in ROWS:
            recess(centre, low, high)
        light_z = 6.98 if centre < 0 else 7.17
        box(*luminaires, (22.03, centre-.34, light_z), (22.054, centre+.34, light_z+.026))
        box(*luminaires, (22.03, centre-.49, 3.05), (22.054, centre+.49, 3.085))

    mats = (clear, dark, bpy.data.objects[MULLIONS].data.materials[0],
            bpy.data.materials['CKK291_muted_entrance_reveal'],
            bpy.data.materials['CKK291_warm_linear_lighting'])
    return [mesh(name, *batch, mat) for name, batch, mat in
            zip(names, (vision, toplights, transoms, reveals, luminaires), mats)]


def set_visibility(owned):
    for name in ARCHIVED:
        source = bpy.data.objects[name]
        source.hide_render = owned
        set_layer_hidden(source, owned)
    for name in NAMES:
        bpy.data.objects[name].hide_render = not owned
    bpy.context.view_layer.update()


def verify_fit():
    objs = bpy.data.objects
    assert all(objs[n].hide_render for n in ARCHIVED)
    assert all(not objs[n].hide_render for n in NAMES)
    arch, frame, fan, _, mullions, clear, dark, transoms, backing, _ = [tree(objs[n]) for n in NAMES]
    wall, fill = tree(objs[MASONRY]), tree(objs[SPANDRELS])

    def depth(tree_, y, z):
        point = tree_.ray_cast(world(25, y, z), -OUTWARD, 5)[0]
        return local(point)[0] if point is not None else None

    for i in range(13):
        theta = pi*(i+.5)/13
        for radius in (1.43, 1.72, 1.99):
            y, z = radius*cos(theta), SPRING+radius*sin(theta)
            support = depth(wall, y, z) or depth(fill, y, z)
            assert abs(support-22.92) < .001 and .055 < depth(arch, y, z)-support < .09
        if i:
            theta = pi*i/13
            y, z = 1.68*cos(theta), SPRING+1.68*sin(theta)
            assert depth(arch, y, z) is None
    for centre in BAYS:
        for y in (centre-.58, centre, centre+.58):
            for z in (1.05, 2.11, 2.95, 5.55, 6.40, 7.60):
                assert depth(arch, y, z) is None and depth(mullions, y, z) is None
                assert abs(depth(clear, y, z)-CLEAR_FRONT) < .0001
                assert .78 < depth(clear, y, z)-depth(backing, y, z) < .82
            assert abs(depth(dark, y, 3.83)-CLEAR_FRONT) < .0001
            assert depth(transoms, y, 3.36) > CLEAR_FRONT
    for y in (-.51,0,.51):
        for z in (5.46,5.91,6.23):
            assert depth(arch, y, z) is None and depth(frame, y, z) is None
            assert abs(depth(fan, y, z)-22.85) < .0001
    total = lambda names: sum(len(face.vertices)-2 for name in names for face in objs[name].data.polygons)
    net = total(NAMES)-total(ARCHIVED)
    assert 0 < net < 500, net
    assert all(objs[n].get('destinationCollection') == COLLECTION for n in NAMES)
    assert all(.23 <= objs[n].data.materials[0]['webOpacity'] < .65 for n in NAMES[5:7])
    return {'stoneVoussoirs':13, 'stoneSupportProbes':39, 'openRadialJoints':12,
            'fanlightProbes':9, 'recessedVisionProbes':36, 'retainedLowerToplightProbes':6,
            'apertures':4, 'netTriangles':net, 'newImageMaps':0}


def camera():
    def web(point):
        return [round(point.x,6), round(point.z,6), round(-point.y,6)]
    return {'position':web(world(35.10,-.85,4.80)), 'target':web(world(22.9,0,4.3)), 'fov':44}


def build():
    open_base()
    src = read(REFERENCES)
    refs = [REFERENCES, *(ROOT/ref['path'] for ref in src['references'])]
    clear = finish('neutral_vision_glass', 'CKK291_clear_portal_glass', (.43,.46,.441), .17, .29, .65)
    dark = finish('dark_toplight_glass', 'CKK291_clear_portal_glass', (.119,.14,.127), .29, .57, .43)
    arch = stone_head(NAMES[0])
    arch_frame, fanlight = [copy_source(name, original) for name, original in zip(NAMES[1:3], (FRAME,FANLIGHT))]
    for obj in (arch_frame, fanlight):
        obj.location -= OUTWARD*.13
    retained = [retain_other_windows(name, src) for name,src in zip(NAMES[3:5], (GLAZING,MULLIONS))]
    additions = [arch, arch_frame, fanlight, *retained, *flanking_windows(NAMES[5:], clear, dark)]
    set_visibility(True)
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(additions), fake_user=True, compress=True)
    write(OUT/'audit.json', {
        'version':316, 'building':'CKK', 'destinationCollection':COLLECTION, 'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'scope':src['scope'], 'limitations':src['limitations'], 'photographs':src['references'],
        'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in refs},
        'addedObjects':list(NAMES), 'archivedObjects':list(ARCHIVED), 'changedObjects':[],
        'addedFingerprints':{o.name:object_fingerprint(o) for o in additions},
        'replacementMaterialBindings':{o.name:list(o.data.materials.keys()) for o in additions},
        'webGeometrySources':{o.name:o['webGeometrySource'] for o in additions if 'webGeometrySource' in o},
        'newMaterialGraphs':{m.name:material_fingerprint(m) for m in (clear,dark)},
        'fit':fit, 'camera':camera(),
        'gallerySuggestions':[{'image':'ckk-stone-arch', **camera()}],
    })
    print('CKK_316_ENTRANCE_READY', fit, flush=True)


def review():
    open_base()
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT/path) == digest for path,digest in audit['sourceHashes'].items())
    with bpy.data.libraries.load(str(COMPONENT)) as (available, loaded):
        assert set(available.objects) == set(NAMES)
        loaded.objects = list(NAMES)
    col = bpy.data.collections[COLLECTION]
    for obj in loaded.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        col.objects.link(obj)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(obj) == audit['addedFingerprints'][obj.name] for obj in loaded.objects), [
        obj.name for obj in loaded.objects if object_fingerprint(obj) != audit['addedFingerprints'][obj.name]
    ]
    assert all(material_fingerprint(bpy.data.materials[n]) == d for n,d in audit['newMaterialGraphs'].items())
    scene = review_scene(col, {'frame':{'right':list(ACROSS), 'outward':list(OUTWARD)}})
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 920, 780
    scene.camera.data.type, scene.camera.data.sensor_fit = 'PERSP', 'VERTICAL'
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.79,.85,.90,1)
    background.inputs['Strength'].default_value = .73
    next(obj for obj in scene.objects if obj.type == 'LIGHT').rotation_euler = (-OUTWARD-ACROSS*.55-UP*.85).to_track_quat('-Z','Y').to_euler()
    views = {}
    for epoch in ('before','after'):
        set_visibility(epoch == 'after')
        for name, (point, target, angle) in {
            'entrance':(world(35.10,-.85,4.80), world(22.9,0,4.3), 44),
            'arch':(world(30.0,-1.51,6.17), world(22.9,0,6.04), 35),
        }.items():
            scene.camera.location = point
            scene.camera.rotation_euler = (target-point).to_track_quat('-Z','Y').to_euler()
            scene.camera.data.angle_y = radians(angle)
            path = OUT/f'{epoch}-{name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert verify_fit() == audit['fit']
    write(OUT/'fresh-process-verification.json', {
        'status':'passed-ckk-entrance-finish-reopen', 'freshBlenderProcess':True,
        'baselineSha256':BASE_SHA, 'componentSha256':audit['componentSha256'],
        'fit':audit['fit'], 'views':views, 'camera':audit['camera'],
    })


if __name__ == '__main__':
    review() if COMPONENT.exists() else build()

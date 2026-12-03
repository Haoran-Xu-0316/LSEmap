"""Reconstruct the photographed Portsmouth Street dressings of No. 50."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials as geometry_materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v314-verified/LSE_campus_detailed_v314.blend'
BASE_SHA = 'd59ac33ac86e345603f038c6ccd26290d3c06a9795e2a4c2b73cc1453638c01a'
OUT = ROOT / 'result/blender/fifty-lincoln-frontage315'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/fifty-lincoln-frontage315/sources.json'
COLLECTION = '50L_EXTERIOR'
PREFIX = '50L315_'
ORIGIN = Vector((-50.66649627685547, 50.34284591674805, 0))
RIGHT = Vector((.44621801376342773, -.8949243426322937, 0))
OUTWARD = Vector((-.8949243426322937, -.44621801376342773, 0))
UP = Vector((0, 0, 1))
ANGLE = math.atan2(RIGHT.y, RIGHT.x)
GLASS = 'GLASS181_50L_NEXT_GLAZING_'
UPPER_GLASS = GLASS + 'No50_upper_upper_glass'
FANLIGHT = GLASS + 'retained_D5_portal72_glass'
WINDOW_GLASS = GLASS + 'retained_D5_window_glass'
BRICK = '50L_NEXT_COOPERS_brick'
TIMBER = '50L_D5_portal72_wood'
PANELS = '50L_D5_portal72_panel'
JAMB = '50L_NEXT_GLAZING_retained_D5_portal72_stone'
ARCH = '50L_NEXT_next_stone'
BUFF = '50L_NEXT_50L_NEXT_GLAZING_50A_photographic_warm_stone'
NEW_TRIM = PREFIX + 'sandstone_window_surround'
NEW_MOULDINGS = PREFIX + 'entrance_plinth_bands'
NEW_SHADE = PREFIX + 'tripartite_window_shades'
NEW_HEAD = PREFIX + 'shop_lintel_profile'
NEIGHBOR_DOOR = '49L_NEXT_fireexit_black_door'
SHOP_DOOR = '50L_NEXT_GLAZING_50A_red'
COLOR = {
    'stone': ((.58, .465, .332), .75),
    'jamb': ((.59, .484, .36), .77),
    'timber': ((.285, .144, .065), .51),
    'panel': ((.234, .111, .051), .56),
    'brick': ((.49, .229, .139), .81),
    'shade': ((.53, .502, .435), .86),
    'upper_glass': ((.59, .63, .625), .18),
    'fanlight_glass': ((.31, .326, .322), .22),
}


def point(x, depth, z):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * z


def dimensions(obj):
    return tuple(tuple(round(v, 5) for v in row) for row in obj.matrix_world)


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    bpy.context.window.scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.view_layer.update()


def shader(material):
    return next(node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')


def finish(role, source=None, name=None):
    material = source.copy() if source else bpy.data.materials.new(PREFIX + role)
    material.name = name or PREFIX + role
    material.use_nodes = True
    color, roughness = COLOR[role]
    node = shader(material)
    material.diffuse_color = (*color, 1)
    node.inputs['Base Color'].default_value = (*color, 1)
    node.inputs['Roughness'].default_value = roughness
    if role == 'brick':
        pattern = next(n for n in material.node_tree.nodes if n.type == 'TEX_BRICK')
        pattern.inputs['Color1'].default_value = (*color, 1)
        pattern.inputs['Color2'].default_value = (.39, .15, .089, 1)
        pattern.inputs['Mortar'].default_value = (.46, .40, .33, 1)
    if role.endswith('_glass'):
        alpha, transmission = (.54, .63) if role == 'upper_glass' else (.70, .43)
        material.diffuse_color = (*color, alpha)
        material['webOpacity'] = alpha
        node.inputs['Alpha'].default_value = alpha
        node.inputs['Transmission Weight'].default_value = transmission
        node.inputs['Metallic'].default_value = 0
    return material


def revised_surfaces():
    exterior = bpy.data.collections[COLLECTION]
    palette, clones = {}, []
    for source in sorted(exterior.objects, key=lambda obj: obj.name):
        if source.type != 'MESH' or source.hide_render or not source.data.polygons:
            continue
        roles = {}
        for index, mat in enumerate(source.data.materials):
            if mat.name == BRICK and 'unobserved' not in source.name:
                roles[index] = 'brick'
            elif source.name in (JAMB, ARCH) and mat.name != BUFF:
                roles[index] = 'jamb'
            elif source.name in (TIMBER, PANELS):
                roles[index] = 'timber' if source.name == TIMBER else 'panel'
            elif source.name in (UPPER_GLASS, WINDOW_GLASS, FANLIGHT) and 'glazing' in mat.name.lower():
                roles[index] = 'fanlight_glass' if source.name == FANLIGHT else 'upper_glass'
        if not roles:
            continue
        name = PREFIX + f'finish_{len(clones):02d}'
        revised = source.copy()
        revised.data = source.data.copy()
        revised.name = revised.data.name = name
        revised['originalObject'] = source.name
        revised['destinationCollection'] = COLLECTION
        revised['webGeometrySource'] = geometry_policy_name(source)
        exterior.objects.link(revised)
        for index, role in roles.items():
            original = source.data.materials[index]
            key = (original.name, role)
            if key not in palette:
                palette[key] = finish(role, original, PREFIX + role + f'_{len(palette):02d}')
            revised.data.materials[index] = palette[key]
        clones.append(revised)
    assert {UPPER_GLASS, FANLIGHT, WINDOW_GLASS, TIMBER, PANELS, JAMB, ARCH} <= {
        obj['originalObject'] for obj in clones
    }
    return clones, list(palette.values())


class Frontage:
    def __init__(self, objects):
        vertices, faces, self.owner = [], [], []
        for obj in objects:
            if obj.hide_render or obj.type != 'MESH':
                continue
            start = len(vertices)
            vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
            faces.extend(tuple(start+j for j in p.vertices) for p in obj.data.polygons)
            self.owner.extend((obj, p) for p in obj.data.polygons)
        self.tree = BVHTree.FromPolygons(vertices, faces)

    def trace(self, x, z, start=1.25):
        hit, normal, face_index, distance = self.tree.ray_cast(point(x, start, z), -OUTWARD, 2.4)
        return (None, None, None) if hit is None else (*self.owner[face_index], start-distance)


def family(name, material):
    geometry_materials[material.name] = material
    return Geometry('50L', name, material.name)


def box(batch, x, z, width, height, inner, outer):
    assert inner < outer
    batch.box(point(x, (inner+outer)/2, z), (width, outer-inner, height), ANGLE)


def section(batch, x0, x1, bottom, profile):
    count = len(profile)
    vertices = [point(x, y, bottom+z) for x in (x0, x1) for y, z in profile]
    faces = [tuple(range(count)), tuple(range(2*count-1, count-1, -1))]
    faces += [(i+count, (i+1)%count+count, (i+1)%count, i) for i in range(count)]
    batch.add(vertices, faces)


def dressings(stone, fabric, frontage):
    outer = family(NEW_TRIM, stone)
    # Jambs sit beyond the registered 3.82 m tripartite aperture.
    for side in (-1, 1):
        box(outer, side*1.962, 5.31, .104, 2.02, -.055, .089)
    section(outer, -2.03, 2.03, 4.134,
            ((-.072,0), (.09,0), (.116,.036), (.146,.044), (.146,.128), (.11,.145), (-.072,.145)))
    section(outer, -2.04, 2.04, 6.337,
            ((-.06,0), (.09,0), (.11,.045), (.127,.056), (.109,.159), (-.06,.159)))

    plinth = family(NEW_MOULDINGS, stone)
    for sign in (-1, 1):
        x = sign * 1.106
        _, _, d = frontage.trace(x, .663)
        assert d is not None
        section(plinth, x-.192, x+.192, .535,
                ((d-.080,0), (d+.031,0), (d+.031,.031), (d+.011,.051),
                 (d+.031,.075), (d+.031,.103), (d+.010,.111), (d+.025,.131),
                 (d+.025,.149), (d-.080,.149)))

    shop = family(NEW_HEAD, stone)
    section(shop, 1.57, 2.91, 2.728,
            ((.112,0), (.226,0), (.235,.038), (.257,.048), (.255,.077),
             (.279,.096), (.279,.129), (.251,.152), (.112,.152)))

    shades = family(NEW_SHADE, fabric)
    # The 2022 photograph shows fabric in the upper lights of the three sashes.
    for x, lower in ((-1.265, 5.74), (0, 5.76), (1.265, 5.85)):
        box(shades, x, (6.27+lower)/2, 1.065, 6.27-lower, -.405, -.383)

    objects = []
    for batch in (outer, plinth, shop, shades):
        obj = batch.finish()
        obj.name = obj.data.name = batch.name.removeprefix('50L_D5_')
        obj.modifiers.clear()
        objects.append(obj)
    return objects


def verify_fit():
    col = bpy.data.collections[COLLECTION]
    owned = [obj for obj in col.objects if obj.name.startswith(PREFIX)]
    assert all(not obj.hide_render for obj in owned)
    assert {NEW_TRIM, NEW_MOULDINGS, NEW_SHADE, NEW_HEAD} <= {o.name for o in owned}
    revised = [obj for obj in owned if 'originalObject' in obj]
    archived = [bpy.data.objects[obj['originalObject']] for obj in revised]
    for obj, source in zip(revised, archived):
        assert source.hide_render and dimensions(obj) == dimensions(source)
        assert len(obj.data.vertices) == len(source.data.vertices)
        assert all(old.co == new.co for old, new in zip(source.data.vertices, obj.data.vertices))
        assert len(source.data.polygons) == len(obj.data.polygons)
    scene = Frontage([*col.all_objects, bpy.data.objects[NEIGHBOR_DOOR]])
    probes = []
    for label, source, samples in (
        ('tripartite', UPPER_GLASS, tuple((x,z) for x in (-1.28,0,1.28) for z in (4.77,5.8))),
        ('fanlight', FANLIGHT, ((-.44,2.97),(.44,2.97),(0,3.27))),
    ):
        for x,z in samples:
            obj, face, depth = scene.trace(x,z)
            assert obj and obj.get('originalObject') == source, (label,x,z,obj.name if obj else None)
            material = obj.data.materials[face.material_index]
            assert shader(material).inputs['Transmission Weight'].default_value > .4
            assert .5 < material['webOpacity'] <= .7
            probes.append({'kind':label, 'x':x, 'z':z, 'depth':round(depth,4), 'glass':obj.name})
    assert not bpy.data.objects[NEIGHBOR_DOOR].hide_render
    assert not bpy.data.objects[SHOP_DOOR].hide_render
    shade = Frontage([bpy.data.objects[NEW_SHADE]])
    incoming = [shade.trace(x, 6.04, start=-.21) for x in (-1.265, 0, 1.265)]
    assert all(obj and obj.name == NEW_SHADE and -.41 < depth < -.38 for obj, _, depth in incoming)
    triangles = lambda o: sum(len(p.vertices)-2 for p in o.data.polygons)
    net = sum(map(triangles, owned)) - sum(map(triangles, archived))
    assert 0 < net < 750, net
    return {'revisedSurfaces':len(revised), 'retainedApertureProbes':probes, 'recessedBlindProbes':len(incoming),
            'netTriangles':net, 'newImageMaps':0, 'retainedDoorOrder': ['49L fire exit','50','adjacent shop']}


def archived(objects):
    for obj in objects:
        if 'originalObject' in obj:
            source = bpy.data.objects[obj['originalObject']]
            source.hide_render = True
            set_layer_hidden(source, True)
    bpy.context.view_layer.update()


def cameras():
    def web(p):
        return [round(p.x,6),round(p.z,6),round(-p.y,6)]
    return {
        'position':web(point(3.1, 16.3, 7.20)),
        'target':web(point(1.4, -.15, 6.15)),
        'fov':47,
    }


def build():
    assert not COMPONENT.exists()
    open_base()
    src = read(SOURCES)
    refs = [SOURCES, *(ROOT/ref['path'] for ref in src['references'])]
    col = bpy.data.collections[COLLECTION]
    registered = Frontage(col.all_objects)
    copies, finishes = revised_surfaces()
    stone, fabric = finish('stone'), finish('shade')
    additions = copies + dressings(stone, fabric, registered)
    archived(additions)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(additions), fake_user=True, compress=True)
    write(OUT/'audit.json', {
        'version':315, 'building':'50L', 'destinationCollection':COLLECTION, 'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'scope':src['scope'], 'limitations':src['limitations'], 'photographs':src['references'],
        'sourceHashes':{str(p.relative_to(ROOT)):sha(p) for p in refs},
        'addedObjects':[o.name for o in additions],
        'archivedObjects':[o['originalObject'] for o in copies], 'changedObjects':[],
        'addedFingerprints':{o.name:object_fingerprint(o) for o in additions},
        'replacementMaterialBindings':{o.name:list(o.data.materials.keys()) for o in additions},
        'webGeometrySources':{o.name:o['webGeometrySource'] for o in copies},
        'newMaterialGraphs':{m.name:material_fingerprint(m) for m in [stone,fabric,*finishes]},
        'fit':fit, 'camera':cameras(),
    })
    print('FIFTY_LINCOLN_315_READY', fit, flush=True)


def review():
    open_base()
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT/path) == digest for path,digest in audit['sourceHashes'].items())
    with bpy.data.libraries.load(str(COMPONENT)) as (available, loaded):
        assert set(available.objects) == set(audit['addedObjects'])
        loaded.objects = audit['addedObjects']
    col = bpy.data.collections[COLLECTION]
    additions = loaded.objects
    for obj in additions:
        for index,name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        col.objects.link(obj)
        obj.hide_render = True
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    assert all(material_fingerprint(bpy.data.materials[n]) == d for n,d in audit['newMaterialGraphs'].items())
    scene = review_scene(col, {'frame': {'right':list(RIGHT), 'outward':list(OUTWARD)}})
    scene.collection.children.link(bpy.data.collections['49L_EXTERIOR'])
    scene.collection.objects.link(bpy.data.objects['SITE216_Expanded_flat_map_datum'])
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 760
    scene.camera.data.type, scene.camera.data.sensor_fit = 'PERSP','VERTICAL'
    world = scene.world.node_tree.nodes['Background']
    world.inputs['Color'].default_value = (.81,.85,.92,1)
    world.inputs['Strength'].default_value = .73
    light = next(obj for obj in scene.objects if obj.type == 'LIGHT')
    light.rotation_euler = (-OUTWARD-RIGHT*.5-UP*.85).to_track_quat('-Z','Y').to_euler()
    views = {}
    for epoch in ('before','after'):
        if epoch == 'after':
            for obj in additions:
                obj.hide_render = False
            archived(additions)
        for name,(p,t,angle) in {
            'frontage':(point(3.1, 16.3, 7.20),point(1.4,-.15,6.15),47),
            'door':(point(-.4,9.3,3.6),point(.6,.1,2.77),40),
        }.items():
            scene.camera.location = p
            scene.camera.rotation_euler = (t-p).to_track_quat('-Z','Y').to_euler()
            scene.camera.data.angle_y = math.radians(angle)
            path = OUT/f'{epoch}-{name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert verify_fit() == audit['fit']
    write(OUT/'fresh-process-verification.json', {
        'status':'passed-fifty-lincoln-frontage-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],
        'fit':audit['fit'],'views':views,'camera':audit['camera'],
    })


if __name__ == '__main__':
    review() if COMPONENT.exists() else build()

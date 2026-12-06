"""Place the photographed St Clement's main entrance on its Lane frontage."""

from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from build_stc_genden336 import BASE, BASE_SHA, DATA, ROOT, block
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_cow_exterior255 import components, face_records
from refine_plaza_cafe335 import render_views, visible_finish
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import OPENING, local as legacy_entry_local, ray_tree

OUT = BASE.parent.parent / 'stc-lane336'
COMPONENT = OUT / 'component.blend'
COLLECTION, PREFIX = 'STC_EXTERIOR', 'STC336_'
PROOF_STATUS = 'passed-stc-lane-reopen'
DOWN = (0, 0, -1)
SITE = ROOT / 'result/blender/site_geometry.json'
ACCESS = ROOT / 'data/collections/stc-main-entry294/sources.json'
CORNER, ENTRY = 4.05, 4.20
WALK_T, CURB_D = .104, .91
COPY_ROLES = ('aluminium_jambs', 'unequal_door_leaves', 'clear_upper_panes', 'smoke_lower_panes',
              'main_leaf_pull', 'sensor_and_card_reader')
LAYERS = ('sill_drip_shadow', 'V16_glazing_seal', 'V16_reveal_bead', 'V16_metal_sill_channel',
          'V16_sill_drain_slot', 'V17_folded_jamb_return', 'V17_cap_shadow_joint', 'V17_head_flashing',
          'V17_flashing_downstand', 'V17_sill_front_fascia', 'wall_pier_render', 'wall_spandrel_render',
          'window_reveal_stone', 'recessed_window_jamb_frame', 'window_transom_frame',
          'window_mullion_frame', 'projecting_sill_stone', 'STC309_clare_market_upper_glass',
          'plinth_with_main_entry_opening')


class StreetFace:
    def __init__(self, edge):
        ring = next(item for item in read(SITE)['buildings'] if item.get('code') == 'STC')['rings'][0]
        a, b = [Vector((*ring[i], 0)) for i in (edge, (edge+1) % len(ring))]
        self.start, self.length = a, (b-a).length
        self.along = (b-a).normalized()
        self.normal = Vector((-self.along.y, self.along.x, 0))

    def world(self, x, d, z):
        return self.start + x*self.along + d*self.normal + Vector((0, 0, z))

    def local(self, p):
        delta = p-self.start
        return delta.dot(self.along), delta.dot(self.normal), p.z

    def attach(self, g):
        for vertices, _ in g.batches.values():
            vertices[:] = [self.world(*p)[:] for p in vertices]
        return g.finish()


def replace_lane_parts(face, source):
    """Remove complete old boxes in the photographed plane and retain all other corners."""
    selected = set()
    for vertex_ids in components(source):
        along, depth, z = zip(*(face.local(source.matrix_world @ source.data.vertices[i].co) for i in vertex_ids))
        if not (-.036 <= min(along) and max(along) <= face.length+.036
                and -.456 <= min(depth) and max(depth) <= .1051 and max(z) <= 17.901):
            continue
        if any(max(column)-min(column) < 1e-5 or any(
                min(abs(v-min(column)), abs(v-max(column))) > .0018 for v in column)
               for column in (along, depth)):
            continue
        selected.update(vertex_ids)
    if not selected:
        return None, 0
    original = face_records(source)
    remaining = [v for p, v in zip(source.data.polygons, original) if selected.isdisjoint(p.vertices)]
    assert remaining, source.name
    clone = source.copy()
    clone.data = source.data.copy()
    clone.name = clone.data.name = PREFIX+'retained_'+source.name.removeprefix('STC197_FINISH_').removeprefix('STC_D5_')
    mesh = bmesh.new()
    mesh.from_mesh(clone.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(selected)], context='VERTS')
    mesh.to_mesh(clone.data)
    mesh.free()
    assert sorted(face_records(clone)) == sorted(remaining), source.name
    clone['originalObject'], clone['webGeometrySource'] = source.name, geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(clone)
    return clone, len(original)-len(remaining)


def palette(g):
    colors = {
        'render': ((.61, .596, .554), .86), 'base_render': ((.466, .443, .398), .87),
        'pier': ((.665, .652, .608), .86), 'plinth': ((.102, .108, .107), .88),
        'frame': ((.181, .191, .187), .49), 'deep': ((.096, .104, .099), .82),
        'sill': ((.416, .422, .399), .73), 'glass': ((.387, .446, .439), .18),
        'ground_glass': ((.368, .409, .400), .23), 'red': ((.522, .012, .018), .55),
        'sign': ((.237, .252, .256), .64), 'letter': ((.025, .035, .036), .58),
        'white': ((.842, .831, .750), .65), 'aluminium': ((.391, .413, .410), .47),
        'tile': ((.347, .343, .304), .90), 'tile_alt': ((.368, .365, .322), .89),
        'curb': ((.281, .282, .258), .84), 'yellow': ((.628, .459, .143), .76),
    }
    for material in tuple(g.materials.values()):
        bpy.data.materials.remove(material)
    g.materials.clear()
    for key, (color, roughness) in colors.items():
        mat = visible_finish(g, key, key, color, roughness)
        if key in {'glass', 'ground_glass'}:
            opacity = .33 if key == 'glass' else .23
            shader = mat.node_tree.nodes['Principled BSDF']
            shader.inputs['Alpha'].default_value = opacity
            shader.inputs['Transmission Weight'].default_value = .15
            mat['webOpacity'], mat['webClosedGlazing'] = opacity, True


def glazing(g, left, right, bot, top, depth, upper=True):
    family = 'lane_sash_glazing' if upper else 'recessed_ground_glazing'
    finish = 'glass' if upper else 'ground_glass'
    split = bot+(top-bot)*.68
    inset = .042
    for x in (left, right-inset):
        block(g, 'painted_window_frames', 'frame', x, x+inset, depth-.019, depth+.050, bot, top)
    for z in (bot, split-.019, top-inset):
        block(g, 'painted_window_frames', 'frame', left+inset, right-inset, depth-.019, depth+.049, z, z+inset)
    for a, b in ((bot+inset, split-.019), (split+.023, top-inset)):
        block(g, family, finish, left+inset, right-inset, depth-.006, depth+.007, a, b)
    block(g, 'continuous_shadow_behind_window', 'deep', left, right, depth-.50, depth-.47, bot, top)


def window_belt(g, x0, x1, z0, z1, windows, projection=0):
    outside = projection
    inside = -.46
    for left, right, bot, top in windows:
        block(g, 'window_head_surrounds', 'pier' if projection else 'render', left, right, inside, outside, top, z1)
        block(g, 'window_sill_surrounds', 'pier' if projection else 'render', left, right, inside, outside, z0, bot)
        glazing(g, left, right, bot, top, depth=outside-.31)
        block(g, 'thin_stone_sills', 'sill', left-.04, right+.04, outside-.29, outside+.04, bot-.037, bot-.003)
    cursor = x0
    for left, right, *_ in windows:
        block(g, 'window_pier_walls', 'pier' if projection else 'render', cursor, left, inside, outside, z0, z1)
        cursor = right
    block(g, 'window_pier_walls', 'pier' if projection else 'render', cursor, x1, inside, outside, z0, z1)


def lane_elevation(g, length):
    # The four repeated paired sash rows and the five small corner windows
    # are visible together in the October 2026 streetscape.
    pairs = 6
    bay = (length-CORNER) / pairs
    for row in range(4):
        z0 = 3.70 + row*3.55
        for index in range(pairs):
            a, b = CORNER+index*bay, CORNER+(index+1)*bay
            windows = ((a+.64, a+1.51, z0+.70, z0+2.82), (a+2.04, b-.26, z0+.70, z0+2.82))
            window_belt(g, a, b, z0, z0+3.55, windows)
    for index, (z0, z1) in enumerate(((3.7, 7.25), (7.25, 10.80), (10.80, 14.35),
                                     (14.35, 17.90), (17.90, 20.79))):
        bot = z0+(.51 if index==0 else .78)
        window_belt(g, 0, CORNER, z0, z1, ((1.40, 2.59, bot, bot+1.36),), .253)
    block(g, 'corner_painted_wall_base', 'base_render', 0, CORNER, -.46, .253, .65, 3.70)
    block(g, 'dark_corner_plinth', 'plinth', 0, CORNER, -.46, .263, 0, .65)
    for index in range(pairs):
        a, b = CORNER+index*bay, CORNER+(index+1)*bay
        block(g, 'vertical_lane_piers', 'pier', a, a+.135, -.017, .103, 0, 17.90)
        left, right = a+.153, b-.172
        block(g, 'recessed_ground_beams', 'base_render', left, b, -.45, 0, 2.965, 3.70)
        block(g, 'ground_pier_returns', 'base_render', b-.172, b, -.45, 0, .20, 2.965)
        block(g, 'pier_stone_feet', 'plinth', b-.172, b, -.45, .007, 0, .20)
        if index == 0:
            entrance_surround(g, left, right)
        else:
            glazing(g, left+.06, right-.03, .21, 2.965, -.54, upper=False)
            block(g, 'ground_recess_base', 'plinth', left, right, -.59, -.41, .00, .218)
            basement_guard(g, left+.08)


def entrance_surround(g, left, right):
    block(g, 'gray_main_fascia', 'sign', left, right, -.035, .023, 2.74, 3.238)
    block(g, 'LSE_sign_backplate', 'red', right-.45, right-.107, .024, .065, 2.819, 3.162)
    block(g, 'red_main_jamb', 'red', right-.43, right-.03, -.432, .006, .105, 2.74)
    block(g, 'painted_entry_reveal', 'base_render', left, left+.12, -.464, -.002, .106, 2.741)
    block(g, 'painted_entry_return', 'base_render', ENTRY+1.265, right-.428, -.48, -.405, .128, 2.741)
    block(g, 'canopy_reveal', 'sign', left, right, -.54, -.034, 2.66, 2.74)
    block(g, 'vestibule_sides', 'base_render', left, left+.09, -2.11, -.437, .127, 2.60)
    block(g, 'vestibule_sides', 'base_render', ENTRY+1.22, ENTRY+1.33, -2.11, -.438, .127, 2.60)
    block(g, 'vestibule_rear', 'deep', left, ENTRY+1.31, -2.14, -2.081, .127, 2.601)
    block(g, 'vestibule_floor', 'tile', left, ENTRY+1.33, -2.14, -.43, .063, .129)
    block(g, 'threshold_strip', 'aluminium', ENTRY+.008, ENTRY+1.276, -.472, -.390, .112, .129)
    # The approach is 1.38 m wide. Its slight rise and 9 mm lip are model values.
    d0, d1 = -.394, .227
    low = [(ENTRY, d0, .071), (ENTRY+1.38, d0, .071),
           (ENTRY+1.38, d1, .071), (ENTRY, d1, .071)]
    top = [(x, d, .120 if d==d0 else WALK_T) for x, d, _ in low]
    g.add('sloping_main_approach', 'tile', low+top,
          [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])


def basement_guard(g, x):
    for i in range(8):
        pos = x+i*.135
        block(g, 'basement_guard_bars', 'aluminium', pos, pos+.020, .459, .482, .115, .513)
    block(g, 'basement_guard_toprails', 'aluminium', x, x+.965, .450, .482, .499, .522)
    for pos in (x+.015, x+.928):
        g.tube('basement_guard_side_rails', 'aluminium', (pos,.466,.514), (pos,.015,.70), .014)
        block(g, 'basement_guard_wall_posts', 'aluminium', pos-.014, pos+.014, -.003, .023, .129, .703)


def lane_footway(g, length):
    x = .04
    while x < length-.065:
        stop = min(x+.615, length-.05)
        if stop-x < .014:
            break
        mat = 'tile' if round(x*9)%3 else 'tile_alt'
        # Leave an actual paved-floor cut-out for the inclined approach.
        for a,b,d0,d1 in ((x, min(stop, ENTRY), .014, .81),
                          (max(x, ENTRY), min(stop, ENTRY+1.38), .227, .81),
                          (max(x, ENTRY+1.38), stop, .014, .81)):
            if b-a > .009:
                block(g, 'stone_footway_'+mat, mat, a, b, d0, d1, .018, WALK_T)
        block(g, 'stone_kerb_courses', 'curb', x, stop, .807, CURB_D, .017, WALK_T+.007)
        x = stop+.005
    for depth in (1.013, 1.128):
        block(g, 'lane_edge_double_yellow', 'yellow', .68, length-.28, depth, depth+.036, .0243, .027)


def add_sign(g, face, family, values, size, mat):
    name = PREFIX+family
    font = bpy.data.curves.new(name, 'FONT')
    font.body, font.align_x, font.size, font.resolution_u = values[0], 'CENTER', size, 2
    font.materials.append(g.materials[mat])
    obj = bpy.data.objects.new(name, font)
    g.collection.objects.link(obj)
    obj.location = face.world(*values[1:])
    obj.rotation_euler = Matrix((-face.along, Vector((0, 0, 1)), face.normal)).transposed().to_euler()
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    obj.select_set(False)
    return obj


def transfer_door(face, source):
    clone = source.copy()
    clone.data = source.data.copy()
    clone.name = clone.data.name = PREFIX+source.name.removeprefix('STC294_')
    clone.matrix_world = Matrix.Identity(4)
    for original, vertex in zip(source.data.vertices, clone.data.vertices):
        x, d, z = legacy_entry_local(source.matrix_world @ original.co)
        vertex.co = face.world(ENTRY+x, d+.278, z+.048)
    clone.data.update()
    bpy.data.collections[COLLECTION].objects.link(clone)
    return clone


def build_facade():
    lane, clare = StreetFace(1), StreetFace(5)
    collection = bpy.data.collections[COLLECTION]
    owned, archived, cuts = [], [], {}
    for obj in tuple(collection.objects):
        if obj.hide_render:
            continue
        name = obj.name
        is_old_entry = (name.startswith('STC294_') and 'plinth' not in name or
                        any(tag in name for tag in ('D5_entry_', 'D5_red_entry_', 'D5_sign.', 'D5_planter_'))
                        and not any(tag in name for tag in ('upper_wall', 'STC336_')))
        if is_old_entry:
            archived.append(name)
        elif obj.type == 'MESH' and any(name.endswith(suffix) for suffix in LAYERS):
            clone, count = replace_lane_parts(lane, obj)
            assert clone is not None, name
            owned.append(clone)
            archived.append(name)
            cuts[name] = count
    assert len(cuts) == len(LAYERS) and all('STC294_'+role in archived for role in COPY_ROLES)
    entry = RoomGeometry(collection, PREFIX)
    palette(entry)
    lane_elevation(entry, lane.length)
    lane_footway(entry, lane.length)
    block(entry, 'white_street_name_sign', 'white', .86, 1.83, .254, .268, 2.69, 3.12)
    bay_right = CORNER+(lane.length-CORNER)/6-.172
    for family, text, x, d, z, size, mat in (
        ('main_entry_lettering', "St Clement's", (ENTRY+bay_right-.43)/2, .027, 2.922, .242, 'letter'),
        ('red_square_lettering', 'LSE', bay_right-.28, .068, 2.903, .186, 'white'),
        ('vestibule_building_lettering', "St Clement's", ENTRY+2.04, -.402, 2.477, .132, 'letter'),
        ('vestibule_entry_lettering', 'Main Entrance', ENTRY+2.04, -.402, 2.316, .129, 'letter'),
        ('street_name_first_line', "ST. CLEMENT'S", 1.345, .271, 2.931, .115, 'letter'),
        ('street_name_second_line', 'LANE WC2', 1.345, .271, 2.772, .115, 'letter'),
    ):
        owned.append(add_sign(entry, lane, family, (text,x,d,z), size, mat))
    owned.extend(lane.attach(entry))
    owned.extend(transfer_door(lane, bpy.data.objects['STC294_'+role]) for role in COPY_ROLES)

    # The misplaced main sign and red jamb are removed from the Clare Market
    # bay. Its infill follows the documented neutral glazed ground-floor row.
    former = RoomGeometry(collection, PREFIX+'CLARE_')
    for material in tuple(former.materials.values()):
        bpy.data.materials.remove(material)
    former.materials = entry.materials
    x = clare.length*.52
    block(former, 'former_door_plinth_infill', 'plinth', x-1.38, x, -.425, .045, 0, .21)
    glazing(former, x-1.61, x+1.61, .213, 2.887, -.32, upper=False)
    block(former, 'former_door_head_infill', 'base_render', x-1.62, x+1.62, -.421, -.003, 2.887, 3.34)
    owned.extend(clare.attach(former))
    for name in archived:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()
    return owned, archived, cuts


def verify_fit():
    face = StreetFace(1)
    def tree(role):
        return ray_tree(bpy.data.objects[PREFIX+role])
    jamb = tree('aluminium_jambs')
    center = face.world(ENTRY+sum(OPENING)/2, -.44, 1.47)
    width = sum(jamb.ray_cast(center, direction, 1)[3] for direction in (-face.along, face.along))
    assert abs(width-.90) < .00005
    walk = tree('stone_footway_tile'), tree('stone_footway_tile_alt')
    slope, curb = tree('sloping_main_approach'), tree('stone_kerb_courses')
    heights = []
    for d in (-.37, -.16, .06, .21):
        p = face.world(ENTRY+.60, d, .32)
        q = slope.ray_cast(p, DOWN, .38)[0]
        assert q and all(mesh.ray_cast(p, DOWN, .22)[0] is None for mesh in walk)
        heights.append(round(q.z, 5))
    assert all(a>b for a,b in zip(heights, heights[1:]))
    for x in (.39, 2.81, 7.3, 12.55, 20.0, 25.16):
        for d, expected, meshes in ((.55, WALK_T, walk), (.855, WALK_T+.007, (curb,))):
            ground = max(hit.z for mesh in meshes if (hit:=mesh.ray_cast(face.world(x,d,.3),DOWN,.27)[0]))
            assert abs(ground-expected)<.00003
    opaque = [tree(name) for name in ('window_head_surrounds', 'window_sill_surrounds', 'window_pier_walls')]
    sash = tree('lane_sash_glazing')
    samples = 0
    for row in range(4):
        z = 5.36+row*3.55
        for i in range(6):
            x0 = CORNER+i*(face.length-CORNER)/6
            for x in (x0+1.065, x0+2.56):
                p = face.world(x, .64, z)
                assert sash.ray_cast(p, -face.normal, 1.05)[0]
                assert all(mesh.ray_cast(p, -face.normal, .98)[0] is None for mesh in opaque)
                samples += 1
    return {'clearOpeningMetres': round(width,4), 'rampWidthMetres': 1.38,
            'modeledLipMetres': .009, 'rampHeightsMetres': heights,
            'pairedUpperWindowsVerified': samples, 'footwaySupportsVerified': 12}


def gallery():
    face = StreetFace(1)
    def web(x, d, z):
        p = face.world(x, d, z)
        return [p.x,p.z,-p.y]
    presets = (('stc-entrance', 'St Clement’s Lane主入口与红色门侧', (2.55,3.25,1.85), (5.72,-.06,1.95), 52),
               ('stc-lane-piers-and-footway', 'St Clement’s Lane窗列、石路缘与地下窗护栏', (-1.60,3.95,2.65), (10.5,.03,4.55), 54))
    return [{'code':'STC', 'name':name, 'label':label, 'context':True,
             'view':{'position':web(*position), 'target':web(*target), 'fov':fov}}
            for name,label,position,target,fov in presets]


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    evidence = read(DATA)
    refs = [evidence['references'][0], *read(ACCESS)['photos']]
    source_files = [ROOT/(ref.get('path') or ref['file']) for ref in refs]
    assert all(sha(path)==ref['sha256'] for path, ref in zip(source_files,refs))
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    before = set(bpy.data.materials.keys())
    owned, archived, cuts = build_facade()
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(owned), fake_user=True, compress=True)
    mapped = {mat.name:material_fingerprint(mat) for obj in owned for mat in obj.data.materials}
    write(OUT/'audit.json', {
        'version':336, 'building':'STC', 'destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA, 'componentPath':COMPONENT.relative_to(ROOT).as_posix(), 'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in owned], 'archivedObjects':archived, 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in owned},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in owned},
        'newMaterialGraphs':{name:graph for name,graph in mapped.items() if name not in before},
        'reusedMaterialGraphs':{name:graph for name,graph in mapped.items() if name in before},
        'sourceHashes':{path.relative_to(ROOT).as_posix():sha(path) for path in (Path(__file__), DATA, ACCESS, SITE, *source_files)},
        'sources':refs, 'limitations':'The main entrance is on the Lane. Bay spacing and footway levels are estimated from photographs; the side steps location is unresolved.',
        'scope':'Photo-registered Lane elevation, main entry and pedestrian approach.',
        'fit':fit,'removedFacesByBatch':cuts, 'gallerySuggestions':gallery(),
    })
    print('STC_LANE336', fit, flush=True)


def review():
    claim = read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA and sha(COMPONENT)==claim['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    with bpy.data.libraries.load(str(COMPONENT)) as (_, destination):
        destination.objects = claim['addedObjects']
    for obj in destination.objects:
        for index, name in enumerate(claim['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    for name in claim['archivedObjects']:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.view_layer.update()
    for obj in destination.objects:
        assert object_fingerprint(obj)==claim['addedFingerprints'][obj.name], obj.name
    assert verify_fit()==claim['fit']
    images = render_views(bpy.context.scene, claim['gallerySuggestions'], OUT)
    write(OUT/'fresh-process-verification.json', {
        'status':PROOF_STATUS, 'freshBlenderProcess':True, 'baselineSha256':BASE_SHA,
        'componentSha256':claim['componentSha256'], 'fit':claim['fit'], 'views':images,
    })
    print('STC_LANE336_REOPENED', flush=True)


if __name__=='__main__':
    build()

"""Rebuild the documented Sheffield Street entry and its external bottle filler."""

from math import isclose
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_cow_exterior255 import components, face_records
from refine_cowdray_shopfront333 import block
from refine_plaza_cafe335 import bind_finish, render_views, visible_finish
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sheffield_realm315 import Frontage, SITE
from refine_stc_entrance294 import ray_tree

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v336-verified/LSE_campus_detailed_v336.blend'
BASE_SHA = 'f35f6d6e1b56f0daa8c51a57c436f76f3857b3a7ce8bc5bdfc1aa182bb4de888'
OUT = BASE.parent.parent / 'sheffield-entry337'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/sheffield-entry337/sources.json'
COLLECTION = 'SHF_EXTERIOR'
PREFIX = 'SHF337_'
PROOF_STATUS = 'passed-sheffield-entry-reopen'
PLINTH = 'SHF_V50_base_plinth_door'
WALL = 'SHF_V50_wall_white'
OLD_JOINERY = (
    'SHF_V50_door_jamb_frame', 'SHF_V50_door_handle_metal',
    'SHF_V50_door_transom_jamb_frame', 'SHF_V50_door_transom_frame_frame',
    'SHF_V50_door_transom_mullion_frame', 'SHF_V50_door_transom_sill_white',
    'SHF_NEXT_entry_lower_timber_door', 'SHF_NEXT_entry_lower_panels_door',
    'SHF_NEXT_entry_glazing_stiles_door', 'SHF_NEXT_entry_glazing_rails_door',
    'GLASS181_SHF_NEXT_GLAZING149_NEXT_entry_glass_glass',
    'GLASS181_SHF_NEXT_GLAZING149_V50_door_transom_glass_glass',
)
ARCHIVED = (*OLD_JOINERY, PLINTH)
SILL_TOP, DOOR_HEAD = .137, 2.585
FILLER_OFFSET = .34
DOWN = Vector((0, 0, -1))


def doorway(frame):
    centre = frame.length * 3 / 8
    return centre - 1.15, centre + 1.15, centre - .108


def palette(meshes):
    bind_finish(meshes, 'cream', 'SHF_V50_frame')
    bind_finish(meshes, 'plinth', 'SHF_V50_door')
    colors = {
        'timber': ((.025, .033, .031), .51, 0),
        'panels': ((.037, .044, .040), .63, 0),
        'reveal': ((.049, .055, .051), .89, 0),
        'stone': ((.52, .486, .425), .82, 0),
        'margin': ((.26, .289, .294), .86, 0),
        'window': ((.34, .404, .411), .16, 0),
        'metal': ((.36, .39, .38), .34, .65),
        'fixture': ((.020, .084, .096), .53, .20),
        'recess': ((.048, .035, .12), .57, 0),
        'label': ((.66, .681, .575), .63, 0),
        'blue': ((.019, .326, .506), .56, 0),
        'green': ((.134, .381, .072), .56, 0),
    }
    for name, (color, roughness, metallic) in colors.items():
        visible_finish(meshes, name, name, color, roughness, metallic)
    pane = meshes.materials['window']
    shader = pane.node_tree.nodes['Principled BSDF']
    shader.inputs['Alpha'].default_value = .48
    shader.inputs['Transmission Weight'].default_value = .20
    pane['webOpacity'], pane['webClosedGlazing'] = .48, True


def glazed_grid(meshes, left, right, bottom, top, columns, rows, depth, finish):
    role = 'painted_overlight_grid' if finish == 'cream' else 'timber_stiles_and_rails'
    thickness = .038 if finish == 'cream' else .026
    for column in range(1, columns):
        x = left + (right - left) * column / columns
        block(meshes, role, finish, x-thickness/2, x+thickness/2, depth-.05, depth, bottom, top)
    for row in range(1, rows):
        z = bottom + (top - bottom) * row / rows
        for column in range(columns):
            opening = (right-left)/columns
            a, b = left+column*opening, left+(column+1)*opening
            inset = thickness/2
            block(meshes, role, finish, a+inset, b-inset, depth-.045, depth-.001,
                  z-thickness/2, z+thickness/2)
    block(meshes, 'recessed_neutral_glass', 'window', left, right, depth-.058, depth-.046, bottom, top)


def build_joinery(meshes, frame):
    left, right, centre = doorway(frame)
    stile = .082
    for a, b in ((left-.034, left+.089), (centre-.094, centre+.094), (right-.09, right+.034)):
        block(meshes, 'cream_jambs_and_central_post', 'cream', a, b, -.235, .012, SILL_TOP, 3.12)
    openings = ((left+.089, centre-.094, 2), (centre+.094, right-.09, 3))
    for a, b, columns in openings:
        for bottom, top in ((DOOR_HEAD, 2.710), (3.033, 3.12)):
            block(meshes, 'cream_transom_and_head', 'cream', a, b, -.21, .012, bottom, top)
        bottom, top = 1.326, 2.455
        for x0, x1 in ((a, a+stile), (b-stile, b)):
            block(meshes, 'timber_stiles_and_rails', 'timber', x0, x1, -.197, -.086, SILL_TOP+.015, DOOR_HEAD)
        block(meshes, 'timber_stiles_and_rails', 'timber', a+stile, b-stile, -.197, -.085, top, DOOR_HEAD)
        block(meshes, 'lower_door_panel_fields', 'timber', a+stile, b-stile, -.192, -.081, SILL_TOP+.015, bottom)
        for fraction in (.29, .71):
            x = a+stile + (b-a-2*stile)*fraction
            half_width = (b-a-2*stile) * .175
            block(meshes, 'fielded_timber_panels', 'panels', x-half_width, x+half_width,
                  -.081, -.070, .37, 1.067)
        glazed_grid(meshes, a+stile, b-stile, bottom, top, columns, 3, -.092, 'timber')
        glazed_grid(meshes, a+.02, b-.02, 2.71, 3.033, columns, 1, -.057, 'cream')
        handle_x = b-.047 if columns == 3 else a+.047
        meshes.tube('slim_stainless_pulls', 'metal',
                    (handle_x, -.038, 1.045), (handle_x, -.038, 1.222), .013)
        for z in (1.061, 1.206):
            meshes.tube('slim_stainless_pulls', 'metal',
                        (handle_x, -.091, z), (handle_x, -.038, z), .012)
    block(meshes, 'shallow_door_recess', 'reveal', left, right, -.61, -.566, .090, 3.108)


def build_bottle_filler(meshes, frame):
    left, _, _ = doorway(frame)
    x = left-FILLER_OFFSET
    block(meshes, 'fixture_wall_plate', 'fixture', x-.17, x+.17, -.032, .031, .692, 1.681)
    for a, b in ((x-.150, x-.114), (x+.114, x+.150)):
        block(meshes, 'bottle_filling_niche', 'fixture', a, b, .031, .172, .93, 1.553)
    block(meshes, 'bottle_filling_niche', 'recess', x-.114, x+.114, .032, .054, .948, 1.479)
    block(meshes, 'bottle_filling_niche', 'fixture', x-.15, x+.15, .031, .191, 1.48, 1.558)
    for a, b in ((x-.150, x-.124), (x+.124, x+.150)):
        block(meshes, 'projecting_drain_tray', 'fixture', a, b, .035, .352, .793, .934)
    block(meshes, 'projecting_drain_tray', 'fixture', x-.124, x+.124, .323, .352, .793, .934)
    block(meshes, 'projecting_drain_tray', 'fixture', x-.124, x+.124, .036, .323, .793, .840)
    block(meshes, 'tray_support_arm', 'fixture', x-.228, x+.023, .017, .109, .714, .805)
    for i in range(5):
        u = x + (i-2)*.035
        block(meshes, 'tray_drain_slots', 'reveal', u-.006, u+.006, .151, .265, .840, .843)
    meshes.tube('bottle_fill_nozzle', 'metal', (x, .104, 1.498), (x, .104, 1.431), .016)
    block(meshes, 'water_point_plate', 'label', x-.091, x+.091, .029, .039, 1.615, 1.818)
    block(meshes, 'water_point_marker_green', 'green', x-.068, x+.070, .039, .043, 1.627, 1.668)
    block(meshes, 'water_point_marker_blue', 'blue', x-.033, x+.032, .039, .044, 1.681, 1.788)


def trim_plinth(meshes, frame):
    left, right, _ = doorway(frame)
    original = bpy.data.objects[PLINTH]
    selected = []
    for indices in components(original):
        coords = [frame.local(original.matrix_world @ original.data.vertices[i].co) for i in indices]
        bounds = [(min(values), max(values)) for values in zip(*coords)]
        if bounds[0][0] < left < right < bounds[0][1]:
            selected.append((indices, bounds))
    assert len(selected) == 1 and len(selected[0][0]) == 8
    vertices, ((start, end), (back, front), (bottom, top)) = selected[0]
    for a, b in ((start, left-.036), (right+.036, end)):
        block(meshes, 'plinth_jamb_returns', 'plinth', a, b, back, front, bottom, top)
    records = face_records(original)
    expected = [record for face, record in zip(original.data.polygons, records, strict=True)
                if vertices.isdisjoint(face.vertices)]
    retained = original.copy()
    retained.data = original.data.copy()
    retained.name = retained.data.name = PREFIX+'retained_original_plinth'
    retained['webGeometrySource'] = geometry_policy_name(original)
    retained['originalObject'] = original.name
    mesh = bmesh.new()
    mesh.from_mesh(retained.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(vertices)], context='VERTS')
    mesh.to_mesh(retained.data)
    mesh.free()
    retained.data.update()
    assert sorted(face_records(retained)) == sorted(expected)
    meshes.collection.objects.link(retained)
    return retained


def build_geometry(frame):
    meshes = RoomGeometry(bpy.data.collections[COLLECTION], PREFIX)
    palette(meshes)
    build_joinery(meshes, frame)
    build_bottle_filler(meshes, frame)
    left, right, _ = doorway(frame)
    block(meshes, 'stone_door_threshold', 'stone', left-.035, right+.035, -.268, .075, .046, SILL_TOP)
    block(meshes, 'stone_threshold_apron', 'margin', left-.026, right+.026, .075, .258, .014, .061)
    retained = trim_plinth(meshes, frame)
    for vertices, _ in meshes.batches.values():
        vertices[:] = [tuple(frame.world(*p)) for p in vertices]
    owned = [*meshes.finish(), retained]
    for obj in owned:
        obj['buildingCode'] = 'SHF'
    for name in ARCHIVED:
        old = bpy.data.objects[name]
        assert not old.hide_render
        old.hide_render = True
        set_layer_hidden(old, True)
    update_scene()
    return owned


def verify_fit():
    frame = Frontage()
    left, right, centre = doorway(frame)
    inward = Vector((-frame.outward.x, -frame.outward.y, 0))

    def tree(role):
        return ray_tree(bpy.data.objects[PREFIX+role])

    def hit(mesh, u, d, z, direction, distance=.60):
        return mesh.ray_cast(frame.world(u, d, z), direction, distance)

    door_probes = overlight_probes = 0
    clear_glass = tree('recessed_neutral_glass')
    frames = tree('timber_stiles_and_rails')
    overlight_grid = tree('painted_overlight_grid')
    wall = ray_tree(bpy.data.objects[WALL])
    paving = [ray_tree(bpy.data.objects[name]) for name in
              ('SITE315_Sheffield_retained_Yorkstone_and_joint_bed', 'SITE315_Sheffield_shop_clay_and_granite_edge',
               'SITE211_Sheffield_Street_stone_courses')]
    for a, b, columns in ((left+.089, centre-.094, 2), (centre+.094, right-.090, 3)):
        # Each of the fifteen photographed door lights has a clear centre,
        # even with the retained masonry checked in the same projection.
        for column in range(columns):
            u = a+.082 + (b-a-.164)*(column+.5)/columns
            for row in range(3):
                z = 1.326 + (2.455-1.326)*(row+.5)/3
                pane, normal, _, dist = hit(clear_glass, u, .30, z, inward)
                assert pane is not None and normal.dot(-inward) > .999
                assert hit(frames, u, .30, z, inward, dist)[0] is None
                assert hit(wall, u, .30, z, inward, dist)[0] is None
                door_probes += 1
            u = a+.02 + (b-a-.04)*(column+.5)/columns
            pane, normal, _, dist = hit(clear_glass, u, .30, 2.856, inward)
            assert pane is not None and normal.dot(-inward) > .999
            assert hit(overlight_grid, u, .30, 2.856, inward, dist)[0] is None
            overlight_probes += 1
        u = (a+b)/2
        for role, d, height in (('stone_door_threshold', .023, SILL_TOP), ('stone_threshold_apron', .182, .061)):
            point, normal, _, _ = hit(tree(role), u, d, .36, DOWN)
            assert point is not None and normal.z > .999 and isclose(point.z, height, abs_tol=.00001)
        assert hit(tree('retained_original_plinth'), u, .40, .085, inward, .8)[0] is None
        assert hit(tree('plinth_jamb_returns'), u, .40, .085, inward, .8)[0] is None
        for d in (.10, .18, .25):
            floors = [p.z for surface in paving if (p := hit(surface, u, d, .36, DOWN)[0]) is not None]
            assert floors and .014 < max(floors) < .061, (u, d, floors)
    x = left-FILLER_OFFSET
    nozzle = hit(tree('bottle_fill_nozzle'), x, .31, 1.451, inward)[0]
    tray = hit(tree('projecting_drain_tray'), x, .204, 1.16, DOWN)[0]
    assert nozzle is not None and tray is not None and isclose(tray.z, .84, abs_tol=.0001)
    mounting_point = hit(wall, x, .4, 1.31, inward)[0]
    assert mounting_point is not None and -.033 < frame.local(mounting_point)[1] < .031
    owned = [o for o in bpy.data.collections[COLLECTION].objects if o.name.startswith(PREFIX)]
    assert all(o.type == 'MESH' and not o.hide_render for o in owned)
    assert not any(n.type == 'TEX_IMAGE' for o in owned for m in o.data.materials if m.node_tree for n in m.node_tree.nodes)
    triangles = sum(len(o.data.polygons)*2 for o in owned)
    assert triangles <= 1300
    return {'doorPaneCentres': door_probes, 'overlightPaneCentres': overlight_probes,
            'openPlinthProbes': 4, 'thresholdProbes': 4, 'pavingBearingProbes': 6,
            'fillerProbes': 3, 'triangleUpperBound': triangles}


def gallery(frame):
    left, right, _ = doorway(frame)
    focus = (left+right)/2

    def web(u, d, height):
        p = frame.world(u, d, height)
        return [p.x, p.z, -p.y]

    presets = (
        ('shf-street-entrance', 'Sheffield Street木门、上亮窗及室外饮水器',
         (focus-2.1, 4.7, 2.1), (focus-.24, -.04, 1.69), 41),
        ('shf-entry-and-clay-setts', '入口石门槛与红砖铺地',
         (focus-4.30, 4.05, 2.35), (focus-.10, .15, 1.09), 46),
    )
    return [{'code': 'SHF', 'name': name, 'label': label, 'context': True,
             'view': {'position': web(*camera), 'target': web(*target), 'fov': fov}}
            for name, label, camera, target, fov in presets]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    refs = read(SOURCES)['references']
    photo = next(ref for ref in refs if 'path' in ref)
    assert sha(ROOT/photo['path']) == photo['sha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    existing = set(bpy.data.materials.keys())
    frame = Frontage()
    owned = build_geometry(frame)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(owned), fake_user=True, compress=True)
    material_graphs = {mat.name: material_fingerprint(mat) for obj in owned for mat in obj.data.materials}
    write(OUT/'audit.json', {
        'version': 337, 'building': 'SHF', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in owned],
        'archivedObjects': list(ARCHIVED), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in owned},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in owned},
        'newMaterialGraphs': {name: value for name, value in material_graphs.items() if name not in existing},
        'reusedMaterialGraphs': {name: value for name, value in material_graphs.items() if name in existing},
        'sourceHashes': {p.relative_to(ROOT).as_posix(): sha(p) for p in (Path(__file__), SOURCES, ROOT/photo['path'], SITE)},
        'sources': refs, 'limits': read(SOURCES)['limitations'],
        'scope': read(SOURCES)['scope'], 'fit': fit, 'gallerySuggestions': gallery(frame),
    })
    print('SHEFFIELD337', fit, flush=True)


def review():
    claim = read(OUT/'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == claim['componentSha256']
    assert all(sha(ROOT/path) == digest for path, digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    with bpy.data.libraries.load(str(COMPONENT)) as (_, destination):
        destination.objects = claim['addedObjects']
    for obj in destination.objects:
        for index, name in enumerate(claim['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == claim['addedFingerprints'][obj.name]
    for name in ARCHIVED:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)
    update_scene()
    assert verify_fit() == claim['fit']
    views = render_views(bpy.context.scene, claim['gallerySuggestions'], OUT)
    write(OUT/'fresh-process-verification.json', {
        'status': PROOF_STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': claim['componentSha256'], 'fit': claim['fit'], 'views': views,
    })


if __name__ == '__main__':
    build()

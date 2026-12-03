"""Build and verify the photographed Cowdray House corner entrance in Blender."""

import math
import sys
from collections import defaultdict
from functools import cache
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import interpolate_bezier

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_clm_entrance296 import retained_surfaces
from refine_cow_exterior255 import components
from refine_kgs_surface237 import normal_record
from refine_ksw_exterior219 import modifier_state
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

BASE = ROOT / "result/blender/v298-verified/LSE_campus_detailed_v298.blend"
BASE_SHA = "0ad6ced553c1b062c01c3ea65e29b8c4c0fe0db5b75bc3e164f1ede5ae5a0ab0"
OUT = ROOT / "result/blender/cowdray-exterior299"
COLLECTION, PREFIX = "COW_EXTERIOR", "COW299_"
WOOD = "COW_D5_portal118_wood"
GLASS = "COW217_GLASS181_COW_D5_portal118_glass"
STONE = "COW217_COW_D5_portal118_stone"
TRIM = "COW217_COW_D5_portal118_trim"
SIGN = "COW_D5_sign.001"
ARCHIVE = (WOOD, GLASS, SIGN)
LOGO = "OLD_V100_vector_logo"
GUIDE = "https://www.accessable.co.uk/london-school-of-economics/access-guides/cowdray-house"
LISTING = "https://historicengland.org.uk/listing/the-list/list-entry/1263524"
CORNERS = "data/建筑图片/COW_Cowdray House/01_建筑实拍/"
PHOTO_2022 = (
    "https://commons.wikimedia.org/wiki/File:6_and_7_Portugal_Street_and_5_St_Clement%27s_Lane%2C_December_2022_01.jpg"
)
SOURCES = (
    ("data/collections/cowdray-exterior299/cowdray-corner-2022.jpg",
     "8f74dc5d463ccb1b48b64a00b6bb2c361bfdf8b5ab84133646810acb7355a5d2", PHOTO_2022,
     "2022-12-04", "No Swan So Fine, CC BY-SA 4.0. Door, fanlight and entrance signage."),
    (CORNERS + "campus_photos_round2_COW_cow_russell_05.jpg",
     "fff714ad913ae43b1a723ee939e0a591dc83a4c148cb7985525a92107a22f068",
     "https://www.russellcawberry.com/projects/cowdray-house", None,
     "2019 refurbishment project. Portal colour relationships and street context."),
    (CORNERS + "exteriors_lse_estate_006.jpg",
     "d060af00eed3ce7211926d8b4eb90ef44f7c19b15b211860ad43c061a1ad97c6",
     "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate", None,
     "LSE estate photograph. Corner location, stone surround and door finish."),
    ("web/public/logo-lse.svg",
     "acf9172391947985ff27e46ccfe4590d675ef4860ccf851914aa1781e85bc776",
     None, None, "Source of the vector mark already modelled in the native campus."),
)

UP = Vector((0, 0, 1))
FRAME_FRONT = .021
PANE_FRONT = -.063
PANE_BACK = -.083
FAN_DEPTH, LEAD_CENTER, LEAD_RADIUS = -.075, -.063, .006
GLASS_BOTTOM, GLASS_TOP = 1.859, 2.584
GLAZING_BAR = .034
FAN_RADIUS, FAN_RISE, SPRING = .84, .74, 2.92
ANGLES = (12, 36, 61, 90, 119, 144, 168)


@cache
def entrance_frame():
    buildings = read(ROOT / "result/blender/site_geometry.json")["buildings"]
    ring = next(building["rings"][0] for building in buildings if building["code"] == "COW")
    start, end = (Vector((*ring[index], 0)) for index in (4, 5))
    axis = (end - start).normalized()
    return (start + end) / 2, axis, Vector((-axis.y, axis.x, 0))


def world(x, depth, z):
    origin, axis, outward = entrance_frame()
    return origin + axis * x + outward * depth + UP * z


def local(point):
    origin, axis, outward = entrance_frame()
    offset = point - origin
    return offset.dot(axis), offset.dot(outward), point.z


def mesh_vertices(obj):
    return [local(obj.matrix_world @ vert.co) for vert in obj.data.vertices]


def finish(role, rgb, roughness, metallic=0, glazing=False):
    material = bpy.data.materials.new(PREFIX + role)
    material.diffuse_color = (*rgb, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if glazing:
        material["webClosedGlazing"] = True
        material["webSurfaceRole"] = "glazing"
    return material


def batch(role, material):
    materials[role] = material
    result = Geometry("COW", role, role)
    result.name = PREFIX + role
    return result


def finish_batch(geometry):
    obj = geometry.finish()
    for modifier in list(obj.modifiers):
        obj.modifiers.remove(modifier)
    obj["scope"] = "No. 6 Portugal Street photographed corner entrance"
    return obj


def box(geometry, x0, x1, depth0, depth1, z0, z1):
    vertices = [world(x, depth, z) for depth in (depth0, depth1) for x, z in (
        (x0, z0), (x1, z0), (x1, z1), (x0, z1),
    )]
    geometry.add(vertices, ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
                            (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))


def keep_parts(source, indices, role, material=None):
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + role
    obj["originalObject"] = source.name
    obj["webGeometrySource"] = geometry_policy_name(source)
    obj["destinationCollection"] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    discard = set(range(len(source.data.vertices))) - indices
    editable = bmesh.new()
    editable.from_mesh(obj.data)
    editable.verts.ensure_lookup_table()
    bmesh.ops.delete(editable, geom=[editable.verts[index] for index in sorted(discard)], context="VERTS")
    editable.to_mesh(obj.data)
    editable.free()
    assert retained_surfaces(obj) == retained_surfaces(source, discard)
    if material is not None:
        obj.data.materials.clear()
        obj.data.materials.append(material)
    return obj


def old_jambs_and_rim(source):
    points = mesh_vertices(source)
    selected = set()
    count = 0
    for part in components(source):
        xs, _, zs = zip(*(points[index] for index in part))
        jamb = min(map(abs, xs)) > .729 and abs(min(zs) - .45) < 2e-5 and abs(max(zs) - SPRING) < 2e-5
        rim = len(part) == 16 and min(zs) > 2.87
        if jamb or rim:
            selected.update(part)
            count += 1
    assert count == 34, (count, len(selected))
    return selected


def panel(geometry, left, right, bottom, top, bevel):
    def corners(inset, depth):
        return [world(x, depth, z) for x, z in (
            (left + inset, bottom + inset), (right - inset, bottom + inset),
            (right - inset, top - inset), (left + inset, top - inset),
        )]

    front = (corners(0, FRAME_FRONT) + corners(.008, FRAME_FRONT + .009)
             + corners(bevel, -.029))
    vertices = corners(0, -.104) + front
    faces = [(0, 1, 2, 3), (12, 15, 14, 13)]
    for low in (0, 4, 8):
        for index in range(4):
            nxt = (index + 1) % 4
            faces.append((low + index, low + 4 + index, low + 4 + nxt, low + nxt))
    geometry.add(vertices, faces)


def leaf_cells(left, right):
    inner_left, inner_right = left + .063, right - .063
    xs = [inner_left + (inner_right - inner_left) * index / 3 for index in range(4)]
    zs = [GLASS_BOTTOM + (GLASS_TOP - GLASS_BOTTOM) * index / 3 for index in range(4)]
    return xs, zs


def leaf_joinery(timber, glass, left, right):
    xs, zs = leaf_cells(left, right)
    for x0, x1 in ((left, xs[0]), (xs[-1], right)):
        box(timber, x0, x1, -.104, FRAME_FRONT, .45, 2.67)
    for z0, z1 in ((.45, .552), (1.49, 1.537), (1.813, zs[0]), (zs[-1], 2.67)):
        box(timber, xs[0], xs[-1], -.104, FRAME_FRONT, z0, z1)
    panel(timber, xs[0], xs[-1], .552, 1.49, .037)
    panel(timber, xs[0], xs[-1], 1.537, 1.813, .027)

    half_bar = GLAZING_BAR / 2
    for z in zs[1:-1]:
        box(timber, xs[0], xs[-1], -.104, FRAME_FRONT, z - half_bar, z + half_bar)
    for row, (floor, head) in enumerate(zip(zs, zs[1:])):
        low = floor + (half_bar if row else 0)
        high = head - (half_bar if row < 2 else 0)
        for x in xs[1:-1]:
            box(timber, x - half_bar, x + half_bar, -.104, FRAME_FRONT, low, high)
        for column, (start, end) in enumerate(zip(xs, xs[1:])):
            glass_left = start + (half_bar if column else 0) - .002
            glass_right = end - (half_bar if column < 2 else 0) + .002
            box(glass, glass_left, glass_right, PANE_BACK, PANE_FRONT, low - .002, high + .002)


def feather_contour(angle):
    """Approximate one feather with a narrow stem and broad, rounded tip."""
    theta = math.radians(angle)
    coords = ((.20, 0), (.42, -3.2), (.65, -5.2), (.81, -9.7), (.92, -6.6),
              (.948, 0), (.92, 6.6), (.81, 9.7), (.65, 5.2), (.42, 3.2))
    points = [Vector((FAN_RADIUS * radius * math.cos(theta + math.radians(offset)),
                      SPRING + FAN_RISE * radius * math.sin(theta + math.radians(offset)), 0))
              for radius, offset in coords]
    perimeter = []
    for index, start in enumerate(points):
        previous = points[index - 1]
        end = points[(index + 1) % len(points)]
        following = points[(index + 2) % len(points)]
        perimeter.extend(interpolate_bezier(start, start + (end - previous) / 6,
                                            end - (following - start) / 6, end, 4)[:-1])
    return perimeter


def feather(geometry, angle):
    contour = feather_contour(angle)
    vertices = []
    for index, (x, z, _) in enumerate(contour):
        direction = (contour[(index + 1) % len(contour)] - contour[index - 1]).normalized()
        dx, dz = -direction.y, direction.x
        for corner in range(6):
            side = corner * math.tau / 6
            vertices.append(world(x + LEAD_RADIUS * dx * math.cos(side),
                                  LEAD_CENTER + LEAD_RADIUS * math.sin(side),
                                  z + LEAD_RADIUS * dz * math.cos(side)))
    faces = []
    for index in range(len(contour)):
        first, following = index * 6, ((index + 1) % len(contour)) * 6
        for corner in range(6):
            nxt = (corner + 1) % 6
            faces.append((first + corner, following + corner, following + nxt, first + nxt))
    geometry.add(vertices, faces)


def checked_fan():
    old_glass = bpy.data.objects[GLASS]
    points = mesh_vertices(old_glass)
    selected = {index for index, (_, _, z) in enumerate(points) if z >= 2.889}
    assert len(selected) == 35
    material = finish("fanlight_neutral_glass", (.056, .053, .044), .19, glazing=True)
    return keep_parts(old_glass, selected, "fanlight_glass", material)


def entrance_sign():
    red = bpy.data.objects["OLD_V97_LSE_entrance_signs"].data.materials[0]
    logo = bpy.data.objects[LOGO]
    plaque = batch("red_lse_sign_square", red)
    box(plaque, .762, 1.005, .613, .647, 4.500, 4.743)
    rail = batch("sign_mounting_rail", finish("sign_charcoal", (.028, .029, .028), .54, .12))
    box(rail, -1.081, 1.027, .575, .653, 4.470, 4.502)

    mark = batch("lse_vector_letters", logo.data.materials[0])
    registration = read(ROOT / "result/blender/stage100/plaque-lettering-audit.json")["plaques"][0]
    assert registration["copy"] == LOGO
    normal, horizontal = (Vector(registration[key]) for key in ("normal", "horizontal"))
    corners = [logo.matrix_world @ v.co for v in logo.data.vertices]
    template = [(p.dot(horizontal), p.dot(normal), p.z) for p in corners]
    lows = tuple(map(min, zip(*template)))
    highs = tuple(map(max, zip(*template)))
    norm = [(tuple((value - lo) / (hi - lo) for value, lo, hi in zip(point, lows, highs))) for point in template]
    mark.add([world(.965 - x * .164, .649 + depth * .002, 4.548 + z * .145) for x, depth, z in norm],
             [tuple(face.vertices) for face in logo.data.polygons])

    lettering = batch("cowdray_house_letters", rail.material)
    curve = bpy.data.curves.new(PREFIX + "letter_layout", "FONT")
    curve.body, curve.resolution_u, curve.extrude = "Cowdray House", 4, .001
    obj = bpy.data.objects.new(curve.name, curve)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve)
    x_min, x_max = min(v.co.x for v in mesh.vertices), max(v.co.x for v in mesh.vertices)
    y_min, y_max = min(v.co.y for v in mesh.vertices), max(v.co.y for v in mesh.vertices)
    lettering.add([world(.689 - 1.714 * (v.co.x - x_min) / (x_max - x_min),
                         .641 + v.co.z, 4.501 + .177 * (v.co.y - y_min) / (y_max - y_min))
                   for v in mesh.vertices], [tuple(face.vertices) for face in mesh.polygons])
    bpy.data.meshes.remove(mesh)
    return [finish_batch(geometry) for geometry in (rail, plaque, mark, lettering)]


def construct():
    source = bpy.data.objects[WOOD]
    retained = keep_parts(source, old_jambs_and_rim(source), "retained_portal_jambs_and_arch_bead")
    fan = checked_fan()
    timber = batch("panelled_nine_light_leaves", finish("door_dark_warm_timber", (.079, .064, .049), .52))
    glazing = batch("eighteen_door_lights", finish("door_neutral_glass", (.066, .063, .053), .17, glazing=True))
    transom = batch("painted_transom", finish("worn_pale_transom", (.53, .505, .451), .53))
    leading = batch("seven_feathered_lead_loops", finish("dark_oxidized_lead", (.025, .026, .023), .41, .18))
    for x0, x1 in ((-.73, -.005), (.005, .73)):
        leaf_joinery(timber, glazing, x0, x1)
    box(timber, -.736, .736, -.120, .004, 2.67, 2.782)
    box(transom, -.749, .749, -.114, .044, 2.782, 2.89)
    for angle in ANGLES:
        feather(leading, angle)
    added = [retained, fan] + [finish_batch(geometry) for geometry in (timber, glazing, transom, leading)]
    return added + entrance_sign()


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)


def focus_campus():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def verify_fit():
    """Cast through the real scene and compare preserved aperture surfaces."""
    focus_campus()
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()

    def front(x, z, probe_depth=.72, ray_length=1.05):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, world(x, probe_depth, z), -entrance_frame()[2], distance=ray_length)
        return (obj.name, local(point)[1]) if hit else (None, None)

    def expect(x, z, name, depth):
        hit_name, actual = front(x, z)
        assert hit_name == PREFIX + name and abs(actual - depth) < 2e-5, (x, z, hit_name, actual)

    pane_probes = 0
    for bounds in ((-.73, -.005), (.005, .73)):
        xs, zs = leaf_cells(*bounds)
        for x0, x1 in zip(xs, xs[1:]):
            for z0, z1 in zip(zs, zs[1:]):
                for fraction in (.24, .50, .76):
                    expect(x0 + (x1 - x0) * fraction, (z0 + z1) / 2, "eighteen_door_lights", PANE_FRONT)
                    pane_probes += 1
        for bar in xs[1:-1]:
            expect(bar, (zs[0] + zs[1]) / 2, "panelled_nine_light_leaves", FRAME_FRONT)
        for bar in zs[1:-1]:
            expect((xs[0] + xs[1]) / 2, bar, "panelled_nine_light_leaves", FRAME_FRONT)

    for x in (-.62, -.31, 0, .31, .62):
        expect(x, 2.825, "painted_transom", .044)
    expect(0, 3.38, "fanlight_glass", FAN_DEPTH)
    keystone, keystone_depth = front(0, 3.64)
    assert keystone == TRIM and abs(keystone_depth - .51) < 2e-5

    lead = bpy.data.objects[PREFIX + "seven_feathered_lead_loops"]
    fan = bpy.data.objects[PREFIX + "fanlight_glass"]
    fan_vertices = mesh_vertices(fan)
    lead_vertices = mesh_vertices(lead)
    retained = bpy.data.objects[PREFIX + "retained_portal_jambs_and_arch_bead"]
    original = bpy.data.objects[WOOD]
    kept = old_jambs_and_rim(original)
    assert retained_surfaces(retained) == retained_surfaces(original, set(range(len(original.data.vertices))) - kept)
    assert len(components(lead)) == 7
    assert all((x / FAN_RADIUS) ** 2 + ((z - SPRING) / FAN_RISE) ** 2 < .975 for x, _, z in lead_vertices)
    lead_air = min(y for _, y, _ in lead_vertices) - max(y for _, y, _ in fan_vertices)
    assert .006 <= lead_air <= .008, lead_air
    original_fan = [p for p in mesh_vertices(bpy.data.objects[GLASS]) if p[2] >= 2.889]
    assert sorted(fan_vertices) == sorted(original_fan)
    leading_probes = 0
    for angle in ANGLES:
        contour = feather_contour(angle)
        samples = (3, 6, 24, 27) if angle == 90 else (6, 12, 18, 24)
        for index in samples:
            x, z, _ = contour[index]
            name, depth = front(x, z)
            assert name == lead.name and depth > FAN_DEPTH + .009, (angle, index, name, depth)
            leading_probes += 1

    for i, depth in enumerate((1.05, .75, .45), start=1):
        for x in (-.53, 0, .53):
            hit, point, _, _, obj, _ = scene.ray_cast(graph, world(x, depth, .52), -UP, distance=.60)
            assert hit and obj.name == STONE and abs(point.z - .15 * i) < 2e-5, (i, x, obj.name if hit else None, point.z)

    for x in (-1.028, -.52, .52, 1.0):
        name, depth = front(x, 4.486, probe_depth=.9)
        assert name == PREFIX + "sign_mounting_rail" and abs(depth - .653) < 2e-5, (x, name, depth)
    assert .004 < PANE_FRONT - PANE_BACK < .025
    return {
        "doorLeaves": 2, "glassLightsPerLeaf": 9, "paneProbes": pane_probes, "doorDividerProbes": 8,
        "leafGlassRecessM": round(FRAME_FRONT - PANE_FRONT, 4), "leafGlassThicknessM": round(PANE_FRONT - PANE_BACK, 4),
        "transomProbes": 5, "fanGlassApertureVerticesRetained": len(fan_vertices),
        "preservedJambAndRimComponents": len(components(retained)), "featheredLeadLoops": 7,
        "leadProbes": leading_probes, "minimumLeadGlassClearanceM": round(lead_air, 5), "retainedKeystoneProbe": True,
        "unchangedStepProbes": 9, "signRailProbes": 4, "surveyActiveOpeningM": .73,
    }


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    focus_campus()


def build():
    open_source()
    OUT.mkdir(exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    evidence = [{"path": path, "sha256": digest, "url": url, "captureDate": date, "subject": subject}
                for path, digest, url, date, subject in SOURCES]
    assert all(sha(ROOT / item["path"]) == item["sha256"] for item in evidence)
    added = construct()
    archive()
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    for obj in added:
        obj.data.calc_loop_triangles()
    new_materials = {mat for obj in added for mat in obj.data.materials if mat.name.startswith(PREFIX)}
    write(OUT / "audit.json", {
        "version": 299, "building": "COW", "destinationCollection": COLLECTION,
        "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "retainNewMaterials": True,
        "addedObjects": [obj.name for obj in added], "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in added},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for mat in sorted(new_materials, key=lambda mat: mat.name)},
        "sourceHashes": {item["path"]: item["sha256"] for item in evidence}, "sources": evidence,
        "externalSources": {"statutoryDescription": LISTING, "entranceSurvey": GUIDE},
        "fit": fit, "triangles": sum(len(obj.data.loop_triangles) for obj in added),
        "limitations": [
            "Manually estimated profiles, depths, finish and feather outlines from a dated street photograph.",
            "Opaque optical approximation because the model has no corroborated backing for the door glazing.",
            "Work limited to the photographed main corner entrance. The remainder of the exterior and interior were outside this component.",
        ],
    })
    print("COW299_COMPONENT_SAVED", fit, flush=True)


def snapshot(room_collections=None):
    if room_collections is None:
        metadata = read(ROOT / "web/tools/building-metadata.json")
        room_collections = [space["collection"] for space in metadata["spaces"]]
    owners = defaultdict(list)
    scene_collections = [scene.collection for scene in bpy.data.scenes]
    for collection in (*bpy.data.collections, *scene_collections):
        for obj in collection.objects:
            owners[obj.name].append(collection.name)
    campus_names = set(bpy.data.scenes["00_CAMPUS_COMPLETE"].objects.keys())
    rooms = {name: sorted(bpy.data.collections[name].all_objects.keys()) for name in room_collections}
    return {
        "baselineSha256": BASE_SHA,
        "objects": {
            obj.name: {
                "fingerprint": object_fingerprint(obj),
                "normals": normal_record(obj.data) if obj.type == "MESH" else None,
                "owners": sorted(owners[obj.name]),
                "properties": repr(sorted(obj.items())),
                "modifiers": modifier_state(obj),
                "hidden": obj.hide_render,
            }
            for obj in bpy.data.objects
        },
        "materials": {mat.name: material_fingerprint(mat) for mat in bpy.data.materials},
        "rooms": rooms,
        "campusRooms": {name: sorted(campus_names.intersection(objects)) for name, objects in rooms.items()},
    }


def append_component(audit):
    path = ROOT / audit["componentPath"]
    assert sha(path) == audit["componentSha256"]
    materials_before = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(path)) as (_, targets):
        targets.objects = list(audit["addedObjects"])
    for obj in targets.objects:
        for slot, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    required_materials = materials_before | set(audit["newMaterialGraphs"])
    for name in set(bpy.data.materials.keys()) - required_materials:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users, name
        bpy.data.materials.remove(material)
    archive()


def review(before_sha=None):
    open_source()
    audit = read(OUT / "audit.json")
    before = snapshot()
    originals = set(before["objects"])
    visibility = {name: (bpy.data.objects[name].hide_viewport, bpy.data.objects[name].hide_get()) for name in originals}
    _, axis, outward = entrance_frame()
    scene = review_scene(bpy.data.collections[COLLECTION], {"frame": {"right": list(-axis), "outward": list(outward)}})
    scene.collection.objects.link(bpy.data.objects["SITE216_Expanded_flat_map_datum"])
    scene.camera.location = world(1.02, 11.7, 3.22)
    target = world(.015, .03, 2.60)
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = 5.80
    scene.render.resolution_x, scene.render.resolution_y = 880, 920
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (.78, .80, .83, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .67
    sun = next(obj for obj in scene.collection.objects if obj.type == "LIGHT")
    sun.location = world(5, 10, 10)
    sun.rotation_euler = (target - sun.location).to_track_quat("-Z", "Y").to_euler()
    sun.data.energy, sun.data.angle = 1.85, .24
    views = {}

    def render(label):
        path = OUT / f"{label}-corner-entrance.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)

    if before_sha is None:
        render("before")
    else:
        baseline_view = OUT / "before-corner-entrance.png"
        assert sha(baseline_view) == before_sha
        views[str(baseline_view.relative_to(ROOT))] = before_sha
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    print("COW299_FRESH_GEOMETRY_PASSED", flush=True)
    after = snapshot()
    review_names = {scene.camera.name, sun.name}
    expected_objects = originals | set(audit["addedObjects"]) | review_names
    assert set(after["objects"]) == expected_objects, sorted(set(after["objects"]) ^ expected_objects)
    archived = set(audit["archivedObjects"])
    for name, original in before["objects"].items():
        expected = original | {"hidden": True} if name in archived else original
        # The review scene links the campus datum without modifying its data.
        if name == "SITE216_Expanded_flat_map_datum":
            expected = expected | {"owners": sorted(expected["owners"] + [scene.collection.name])}
        assert after["objects"][name] == expected, name
    for name in originals - archived:
        obj = bpy.data.objects[name]
        assert (obj.hide_viewport, obj.hide_get()) == visibility[name], name
    assert after["materials"] == before["materials"] | audit["newMaterialGraphs"]
    assert all(before[field] == after[field] for field in ("rooms", "campusRooms"))
    bpy.context.window.scene = scene
    render("after")
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-cowdray-exterior-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "originalObjectsProtected": len(originals), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "fit": fit, "views": views,
    })
    print("COW299_COMPONENT_REOPENED", fit, flush=True)


if __name__ == "__main__":
    build()

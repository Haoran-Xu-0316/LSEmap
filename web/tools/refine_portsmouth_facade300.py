"""Correct the photographed Sheffield Street return of 1 Portsmouth Street."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_cow_exterior255 import components, verify_remainder
from refine_cowdray_exterior299 import snapshot
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

BASE = ROOT / "result/blender/v299-verified/LSE_campus_detailed_v299.blend"
BASE_SHA = "44e3a608596f1b79b67d85f6f39ff7730158a7ad61e7b81723fb0ec6e76f4ee9"
OUT = ROOT / "result/blender/portsmouth-facade300"
COLLECTION, PREFIX = "POR_EXTERIOR", "POR300_"
GLASS = "GLASS181_POR_NEXT_EXTERIOR148_retained_POR_D5_shop_display_glass_glass"
REPLACED_PARTS = {
    "POR_D5_shop_frame_frame": (6, "frames"),
    "POR_D5_fanlight_lead_metal": (16, "fanlight_lead"),
    "POR_D5_grille_recess_shadow": (1, "grille_backing"),
    "POR_D5_lower_grille_bar_metal": (18, "grille_bars"),
    "POR_D5_lower_grille_rail_metal": (1, "grille_rails"),
    "POR_D5_shop_sill_cream": (1, "sills"),
    "POR_D5_shop_plinth_metal": (1, "plinths"),
    "POR_D5_V16_glazing_seal": (4, "glazing_seals"),
    "POR_D5_V16_reveal_bead": (4, "reveal_beads"),
    "POR_D5_V16_sill_end_joint": (2, "sill_end_joints"),
    "POR_D5_V16_timber_weatherboard": (1, "weatherboards"),
    "POR_D5_V17_head_lining": (1, "head_linings"),
    "POR_D5_V17_inner_sash_stop": (2, "inner_stops"),
    "POR_D5_V17_parting_groove": (2, "parting_grooves"),
    "POR_D5_V17_sash_box_lining": (2, "sash_box_linings"),
    "POR_D5_V17_sill_apron": (1, "sill_aprons"),
    "POR_D5_V17_sill_undercut": (1, "sill_undercuts"),
    GLASS: (1, "shop_glazing"),
}
SITE = ROOT / "result/blender/site_geometry.json"
RING = next(item["rings"][0] for item in read(SITE)["buildings"] if item["code"] == "POR")
START, END = (Vector((*RING[index], 0)) for index in (6, 0))
LENGTH = (END - START).length
AXIS = (END - START).normalized()
OUTWARD = Vector((-AXIS.y, AXIS.x, 0))
UP = Vector((0, 0, 1))
REAR_JAMB = .21
DOOR_DIVIDER = 1.27
CORNER_JAMB = LENGTH - REAR_JAMB
WINDOW_SILL, DISPLAY_HEAD, FRAME_HEAD = .83, 2.72, 3.46
DOOR_HEAD = 2.24
GLASS_DEPTH = -.1375
DOOR_DEPTH = -.07
FRAME_DEPTH = .075
SOURCES = (
    ("data/collections/small_round5/images/POR_handbook-000.png",
     "7a83f4de6e78a702573ce9381c7608089684026ee86cf14c3771aef37b0d9069",
     "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/Property-and-Space/LSE-Property-Handbook.pdf#page=37",
     "2025–26 edition, capture date unspecified. LSE Estates; return configuration and corner entry. Reuse licence unstated."),
    ("data/collections/exteriors/images/lse_estate_024.jpg",
     "4ba2bf4cf7ff8be4057e5d4e4166e241456eae6861c20f01b4095f8345d2c4f4",
     "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/Portsmouth-Street2.jpg",
     "LSE Estates, capture date unspecified. Historical exterior context. Reuse licence unstated."),
    ("data/collections/portsmouth-facade300/sheffield-street-bookshop-host.jpg",
     "c15d91013d38683a4a7a487601052a52d51d65fb2af006d41a4a74f0ff357db0",
     "https://img.peerspace.com/image/upload/f_auto%2Cq_auto%2Cdpr_auto%2Cw_3840/ri5xfuy09rmpouhddr8h",
     "Peerspace gallery for Charming Bookshop, London; Sheffield Street WC2 plate and The Gilded Acorn sign visible. "
     "Capture date and photographer unstated. Private visual reference; reuse licence unstated."),
    ("data/collections/portsmouth-facade300/corner-published-2025.jpg",
     "eddde88de6600d0252a94ee1064669aacdae62f7137eed34e4bcc848775d9ead",
     "https://www.flolondon.co.uk/all-posts/whats-on-in-london-this-week-11-17-august-2025",
     "FLO London, published August 2025, capture date unspecified. Confirms bookshop identity and street context. "
     "Private visual reference; reuse licence unstated."),
)


def world(x, depth, height):
    return START + AXIS * x + OUTWARD * depth + UP * height


def box(batch, left, right, bottom, top, back, front):
    vertices = [world(x, depth, z) for depth in (back, front) for x, z in (
        (left, bottom), (right, bottom), (right, top), (left, top),
    )]
    batch.add(vertices, ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
                         (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))


def return_vertices(obj, expected):
    selected = []
    for island in components(obj):
        points = [obj.matrix_world @ obj.data.vertices[index].co for index in island]
        if all(-.001 <= (point - START).dot(AXIS) <= LENGTH + .001
               and -.28 <= (point - START).dot(OUTWARD) <= .33
               and -.001 <= point.z <= 3.48 for point in points):
            selected.append(island)
    assert len(selected) == expected, (obj.name, len(selected), expected)
    return set().union(*selected)


def removed_faces(obj, expected):
    selected = return_vertices(obj, expected)
    faces = [face.index for face in obj.data.polygons if all(i in selected for i in face.vertices)]
    assert len(selected) == 8 * expected and len(faces) == 6 * expected, obj.name
    return selected, faces


def retain_other_faces(source, expected, role):
    selected, face_ids = removed_faces(source, expected)
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + "retained_" + role
    obj["originalObject"] = source.name
    obj["webGeometrySource"] = geometry_policy_name(source)
    obj["destinationCollection"] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(selected)], context="VERTS")
    mesh.to_mesh(obj.data)
    mesh.free()
    verify_remainder(source, obj, face_ids)
    return obj


def batch(role, material):
    materials[role] = material
    part = Geometry("POR", role, role)
    part.name = PREFIX + role
    return part


def finish(role, color, roughness, metallic=0):
    result = bpy.data.materials.new(PREFIX + role)
    result.diffuse_color = (*color, 1)
    result.use_nodes = True
    shader = result.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = result.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return result


def make_joinery():
    frame = batch("sheffield_painted_joinery", bpy.data.materials["POR_V51_frame"])
    glass = batch("sheffield_display_glass", bpy.data.objects[GLASS].data.materials[0])
    lead = batch("sheffield_fanlight_lead", bpy.data.materials["POR14_metal"])
    blocks = batch("sheffield_glass_blocks", finish("textured_glass_block", (.068, .081, .090), .29))
    door = batch("sheffield_side_door", finish("olive_painted_timber", (.067, .074, .056), .56))
    metal = batch("sheffield_door_hardware", finish("satin_door_metal", (.31, .30, .27), .34, .76))
    sill = batch("sheffield_side_threshold", bpy.data.materials["POR_V51_cream"])

    left, divider, right = REAR_JAMB, DOOR_DIVIDER, CORNER_JAMB
    for x, width in ((left, .11), (divider, .13), (right, .11)):
        box(frame, x - width / 2, x + width / 2, .045, FRAME_HEAD - .06, -.17, FRAME_DEPTH)
    box(frame, left - .055, right + .055, FRAME_HEAD - .06, 3.495, -.17, FRAME_DEPTH)
    box(frame, left, right, DISPLAY_HEAD - .045, DISPLAY_HEAD + .05, -.17, FRAME_DEPTH)
    box(frame, left, divider, DOOR_HEAD - .045, DOOR_HEAD + .05, -.17, FRAME_DEPTH)
    box(frame, divider, right, WINDOW_SILL - .073, WINDOW_SILL + .073, -.16, .132)
    box(frame, divider, right, .008, .151, -.16, FRAME_DEPTH)
    box(sill, left + .045, divider - .065, 0, .066, -.14, .19)
    box(door, left + .054, divider - .064, .069, DOOR_HEAD - .046, -.161, DOOR_DEPTH)

    handle = left + .17
    box(metal, handle - .012, handle + .012, .97, 1.385, -.025, .001)
    for z in (.999, 1.356):
        box(metal, handle - .013, handle + .013, z - .012, z + .012, DOOR_DEPTH, -.023)
    letter_slot = (left + divider) / 2
    box(metal, letter_slot - .138, letter_slot + .138, .934, 1.029, DOOR_DEPTH, -.064)

    def pane(x0, x1, z0, z1):
        box(glass, x0, x1, z0, z1, GLASS_DEPTH - .04, GLASS_DEPTH)

    pane(divider + .055, right - .05, WINDOW_SILL + .071, DISPLAY_HEAD - .043)
    pane(left + .053, divider - .06, DOOR_HEAD + .049, DISPLAY_HEAD - .043)
    transom_edges = [left] + [divider + i * (right - divider) / 3 for i in range(4)]
    for x in transom_edges[2:-1]:
        box(frame, x - .042, x + .042, DISPLAY_HEAD + .05, FRAME_HEAD - .06, -.17, FRAME_DEPTH)
    for a, b in zip(transom_edges, transom_edges[1:]):
        pane(a + .041, b - .041, DISPLAY_HEAD + .048, FRAME_HEAD - .057)
        for i in (1, 2):
            x = a + i * (b - a) / 3
            box(lead, x - .006, x + .006, DISPLAY_HEAD + .048, FRAME_HEAD - .057, -.137, -.119)
        for z in (2.95, 3.18):
            box(lead, a + .04, b - .04, z - .006, z + .006, -.137, -.119)

    # Under the uninterrupted display pane, the glazing divides into two fields.
    center = (divider + right) / 2
    box(frame, center - .05, center + .05, .15, WINDOW_SILL - .071, -.17, FRAME_DEPTH)
    for a, b in ((divider + .066, center - .051), (center + .051, right - .055)):
        box(lead, a, b, .149, WINDOW_SILL - .073, -.16, -.111)
        width, height = (b - a) / 5, (WINDOW_SILL - .225) / 4
        for column in range(5):
            for row in range(4):
                x, z = a + width * column, .151 + height * row
                box(blocks, x + .005, x + width - .005, z + .006, z + height - .006, -.111, -.077)

    authored = []
    for part in (frame, glass, lead, blocks, door, metal, sill):
        obj = part.finish()
        obj["scope"] = "Photographed Sheffield Street bookshop return at 1 Portsmouth Street"
        obj["destinationCollection"] = COLLECTION
        for modifier in obj.modifiers:
            modifier.width = .008 if part in (frame, door, sill) else .003
        authored.append(obj)
    return authored


def activate_campus():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def archive():
    for name in REPLACED_PARTS:
        obj = bpy.data.objects[name]
        assert obj.name in bpy.data.collections[COLLECTION].objects and not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)


def verify_fit():
    activate_campus()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    removed = {}
    for source_name, (expected, role) in REPLACED_PARTS.items():
        source = bpy.data.objects[source_name]
        assert source.hide_render and source.hide_get()
        _, face_ids = removed_faces(source, expected)
        retained = bpy.data.objects[PREFIX + "retained_" + role]
        removed[source_name] = verify_remainder(source, retained, face_ids)

    def front(x, height, target, depth, tolerance=.012):
        hit, point, _, _, obj, _ = scene.ray_cast(graph, world(x, .53, height), -OUTWARD, distance=.95)
        assert hit and obj.name == PREFIX + target, (x, height, obj.name if hit else None)
        assert abs((point - START).dot(OUTWARD) - depth) < tolerance, (x, height, point)

    display = [1.45, 1.93, 2.50, 3.20]
    for x in display:
        for height in (1.03, 1.70, 2.52):
            front(x, height, "sheffield_display_glass", GLASS_DEPTH)
    for x in (.48, .80, 1.13):
        for height in (.24, .55, 1.52, 2.05):
            front(x, height, "sheffield_side_door", DOOR_DEPTH)
    fanlight_edges = [REAR_JAMB] + [DOOR_DIVIDER + i * (CORNER_JAMB - DOOR_DIVIDER) / 3 for i in range(4)]
    for a, b in zip(fanlight_edges, fanlight_edges[1:]):
        front((a + b) / 2, 3.05, "sheffield_display_glass", GLASS_DEPTH)
    front(.74, 2.50, "sheffield_display_glass", GLASS_DEPTH)
    front(DOOR_DIVIDER, 1.64, "sheffield_painted_joinery", FRAME_DEPTH)
    front(2.6, WINDOW_SILL, "sheffield_painted_joinery", .132)
    front(2.6, DISPLAY_HEAD, "sheffield_painted_joinery", FRAME_DEPTH)
    front(REAR_JAMB + .17, 1.17, "sheffield_door_hardware", .001)
    front((REAR_JAMB + DOOR_DIVIDER) / 2, .983, "sheffield_door_hardware", -.064)
    front(.55, .033, "sheffield_side_threshold", .19)

    glass = bpy.data.objects[PREFIX + "sheffield_display_glass"]
    panes = components(glass)
    assert len(panes) == 6 and all(len(pane) == 8 for pane in panes)
    assert glass.data.materials[0] == bpy.data.objects[GLASS].data.materials[0]
    assert abs(glass.data.materials[0]["webOpacity"] - .82) < 1e-6
    for pane in panes:
        faces = [face for face in glass.data.polygons if set(face.vertices) <= pane]
        assert len(faces) == 6
        assert max(faces, key=lambda face: face.center.dot(OUTWARD)).normal.dot(OUTWARD) > .999
    blocks = bpy.data.objects[PREFIX + "sheffield_glass_blocks"]
    assert len(components(blocks)) == 40
    for x in (1.62, 2.98):
        for z in (.22, .37, .52, .67):
            front(x, z, "sheffield_glass_blocks", -.077)
    for obj in bpy.data.collections[COLLECTION].objects:
        if obj.name.startswith(PREFIX):
            assert not obj.hide_render and not obj.hide_get() and obj.data.uv_layers
            assert all(face.area > 1e-9 for face in obj.data.polygons), obj.name
    return {
        "streetAndBuilding": "Sheffield Street return, 1 Portsmouth Street (POR)",
        "registeredReturnWidthM": round(LENGTH, 4),
        "displayPaneProbes": len(display) * 3, "sideDoorProbes": 12,
        "fanlightProbes": 5, "joineryAndHardwareProbes": 6,
        "closedGlazingShells": len(panes), "glassBlockTiles": 40, "glassBlockProbes": 8,
        "retainedFaces": removed,
    }


def open_source():
    assert sha(BASE) == BASE_SHA
    if bpy.data.filepath != str(BASE):
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate_campus()


def build():
    open_source()
    OUT.mkdir(exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    evidence = [dict(path=path, sha256=digest, url=url, captureDate=None, subject=subject)
                for path, digest, url, subject in SOURCES]
    assert all(sha(ROOT / entry["path"]) == entry["sha256"] for entry in evidence)
    before = set(bpy.data.materials.keys())
    objects = [retain_other_faces(bpy.data.objects[name], *settings)
               for name, settings in REPLACED_PARTS.items()]
    objects += make_joinery()
    archive()
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    bindings = {obj.name: [mat.name for mat in obj.data.materials] for obj in objects}
    material_names = {name for assignment in bindings.values() for name in assignment}
    fingerprints = {name: material_fingerprint(bpy.data.materials[name]) for name in sorted(material_names)}
    write(OUT / "audit.json", {
        "version": 300, "building": "POR", "destinationCollection": COLLECTION,
        "baseline": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "retainNewMaterials": True,
        "addedObjects": [obj.name for obj in objects], "archivedObjects": list(REPLACED_PARTS),
        "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": bindings,
        "newMaterialGraphs": {name: digest for name, digest in fingerprints.items() if name not in before},
        "reusedMaterialGraphs": {name: digest for name, digest in fingerprints.items() if name in before},
        "sourceHashes": {entry["path"]: entry["sha256"] for entry in evidence}
                        | {str(SITE.relative_to(ROOT)): sha(SITE)},
        "sources": evidence,
        "identitySource": "https://info.lse.ac.uk/current-students/estates-division/facilities-guide/shops-banks-and-post-offices",
        "fit": fit,
        "limitations": [
            "Joinery proportions, glass blocks, reveal depths and finishes are estimated from oblique and near-frontal photographs.",
            "The window panes use the accepted POR optical approximation. The shop interior and side doorway interior are unmodelled.",
            "The Sheffield Street return alone is changed. The corner entrance and signage, adjacent bays and upper facade are retained.",
        ],
    })
    print("POR300_COMPONENT_SAVED", component, flush=True)


def append_component(audit):
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    baseline_materials = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(component)) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    declared = baseline_materials | set(audit["newMaterialGraphs"])
    for name in set(bpy.data.materials.keys()) - declared:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users, name
        bpy.data.materials.remove(material)
    archive()


def render_comparison(audit):
    scene = review_scene(bpy.data.collections[COLLECTION], {"frame": {"right": list(-AXIS), "outward": list(OUTWARD)}})
    scene.name = "POR300_sheffield_review"
    target = world(2.45, 0, 2.43)
    camera = scene.camera
    camera.location = target + OUTWARD * 14 + AXIS * 5.9 + UP * .45
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.ortho_scale = 7.3
    scene.render.resolution_x, scene.render.resolution_y = 900, 810
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (.77, .80, .84, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .70
    sun = next(obj for obj in scene.collection.objects if obj.type == "LIGHT")
    sun.location = target + OUTWARD * 11 + AXIS * 2 + UP * 8
    sun.rotation_euler = (target - sun.location).to_track_quat("-Z", "Y").to_euler()
    sun.data.energy, sun.data.angle = 1.65, .18
    views = {}
    for label, candidate_visible in (("before", False), ("after", True)):
        for name in audit["archivedObjects"]:
            bpy.data.objects[name].hide_render = candidate_visible
        for name in audit["addedObjects"]:
            bpy.data.objects[name].hide_render = not candidate_visible
        path = OUT / f"{label}-sheffield-return.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert audit["baselineSha256"] == BASE_SHA
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    before = snapshot()
    originals = set(before["objects"])
    visibility = {name: (bpy.data.objects[name].hide_viewport, bpy.data.objects[name].hide_get()) for name in originals}
    images = set(bpy.data.images.keys())
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    after = snapshot()
    assert set(after["objects"]) == originals | set(audit["addedObjects"])
    archived = set(audit["archivedObjects"])
    for name, original in before["objects"].items():
        expected = original | {"hidden": True} if name in archived else original
        assert after["objects"][name] == expected, name
        if name not in archived:
            obj = bpy.data.objects[name]
            assert (obj.hide_viewport, obj.hide_get()) == visibility[name], name
    assert after["materials"] == before["materials"] | audit["newMaterialGraphs"]
    assert all(before[key] == after[key] for key in ("rooms", "campusRooms"))
    assert set(bpy.data.images.keys()) == images
    print("POR300_FRESH_GEOMETRY_PASSED", flush=True)
    views = render_comparison(audit)
    assert len(set(views.values())) == 2 and sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-por-facade-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "originalObjectsProtected": len(originals), "originalMaterialGraphsProtected": len(before["materials"]),
        "roomMembershipsProtected": len(before["rooms"]), "fit": fit, "views": views,
    })
    print("POR300_COMPONENT_REOPENED", flush=True)


if __name__ == "__main__":
    build()

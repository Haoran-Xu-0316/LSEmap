"""Restore the photographed forked Sheffield Street light on its existing seat."""

import hashlib
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/sheffield292"
BASE = ROOT / "result/blender/LSE_campus_detailed_v291.blend"
BASE_SHA = "ab0fa53c987f464c7025a8901d7aff1f565bc7ad6a6baa360b549d2d118db7e6"
COLLECTION = "03_PUBLIC_REALM"
NAME = "SHEFFIELD292_forked_steel_LED_streetlight"
SEAT = "SHEFFIELD262_painted_planter_shells_seats_and_root_clear_baseplates"
TREE_XY = (-45.35089874267578, 10.536345958709717)
ALONG = Vector((0.342, 0.93969262, 0)).normalized()
ACROSS = Vector((ALONG.y, -ALONG.x, 0))
UP = Vector((0, 0, 1))
BASE_XY = Vector((*TREE_XY, 0)) + 0.83 * ALONG + 1.18 * ACROSS
# Follow the photographed street direction with a small rotation that clears
# the retained tree crown and seats the full steel section on the bench cap.
ARM_AXIS = (ALONG + 0.1823 * ACROSS).normalized()
ARM_DEPTH = Vector((ARM_AXIS.y, -ARM_AXIS.x, 0))
SOURCES = {
    "data/collections/campus-photo-evidence-2026/sheffield-street-2026-09-21-2848876823-preview.jpg": "094b60c20b4b28637c96a3684e5ac6db498fb23efefc0dafd0adf80fd1367bad",
    "data/collections/streets/raw/public_realm_strategy_2022.pdf": "8361016faa58f4e2b4ecd64cda3ec120f3950aee322cc2cc630f8f9d1ec4a389",
    "data/collections/materials/originals/saw_ehsmith_image_01.jpg": "aee34d09587a9a4c4d104bf469370476bb6fc63d3d1931b963a4e4d8c72d1493",
}
MATERIALS = ("SAW_NEXT_D2_steel_red", "SITE_V47_iron", "SITE_V47_edge_2.001")
PAVING = (
    "SITE194_SITE_V47_Sheffield_Street",
    "SITE211_Sheffield_Street_stone_courses",
    "SITE211_Sheffield_Street_joint_bed",
)

sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene  # noqa: E402


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def open_baseline():
    assert sha(BASE) == BASE_SHA
    if bpy.data.filepath != str(BASE):
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def tree_for_object(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    mesh.calc_loop_triangles()
    points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    triangles = [tuple(poly.vertices) for poly in mesh.loop_triangles]
    evaluated.to_mesh_clear()
    return BVHTree.FromPolygons(points, triangles, all_triangles=True)


def top_at(tree, point):
    return tree.ray_cast(Vector((point.x, point.y, 1)), -UP, 1.1)[0]


def append_prism(vertices, faces, slots, polygon, half_depth, origin, material):
    start = len(vertices)
    count = len(polygon)
    for v in (-half_depth, half_depth):
        vertices.extend(
            origin + ARM_AXIS * u + ARM_DEPTH * v + UP * z for u, z in polygon
        )
    faces.extend(
        (
            tuple(range(start, start + count)),
            tuple(range(start + count, start + count * 2)),
        )
    )
    for index in range(count):
        current = start + index
        following = start + (index + 1) % count
        faces.append((current, following, following + count, current + count))
    slots.extend([material] * (count + 2))


def build_fixture():
    seat = tree_for_object(bpy.data.objects[SEAT])
    bearing = top_at(seat, BASE_XY)
    assert bearing is not None and 0.49 <= bearing.z <= 0.51
    origin = bearing - 0.004 * UP
    points, faces, slots = [], [], []
    # One connected steel silhouette. The two arms meet the pole at different
    # heights as in the elevated photograph, with the long arm rising steeply.
    profile = (
        (-0.07, 0),
        (0.07, 0),
        (0.07, 2.58),
        (1.64, 4.77),
        (1.53, 4.83),
        (0.035, 2.80),
        (-1.43, 3.01),
        (-1.46, 2.89),
        (-0.07, 2.67),
    )
    append_prism(points, faces, slots, profile, 0.061, origin, 0)
    for u, z, width in ((1.58, 4.78, 0.21), (-1.43, 2.902, 0.19)):
        left, right = u - width / 2, u + width / 2
        append_prism(
            points,
            faces,
            slots,
            ((left, z), (right, z), (right, z + 0.043), (left, z + 0.043)),
            0.072,
            origin,
            1,
        )
        diffuser = (
            (left + 0.018, z - 0.007),
            (right - 0.018, z - 0.007),
            (right - 0.018, z + 0.003),
            (left + 0.018, z + 0.003),
        )
        append_prism(points, faces, slots, diffuser, 0.050, origin, 2)
    mesh = bpy.data.meshes.new(NAME + "_mesh")
    mesh.from_pydata(points, [], faces)
    for name in MATERIALS:
        mesh.materials.append(bpy.data.materials[name])
    for face, slot in zip(mesh.polygons, slots, strict=True):
        face.material_index = slot
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert all(edge.is_manifold for edge in bm.edges)
    assert bm.calc_volume(signed=True) > 0
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(NAME, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj["destinationCollection"] = COLLECTION
    obj["modelBasis"] = (
        "September 21, 2026 Sheffield Street photograph and official LSE existing public-realm audit; dimensions and exact arm heading estimated."
    )
    update_scene()
    return obj


def verify_fit(obj):
    seat = tree_for_object(bpy.data.objects[SEAT])
    fitting = tree_for_object(obj)
    support = []
    for u in (-0.065, -0.034, 0.0, 0.034, 0.065):
        for v in (-0.056, 0.0, 0.056):
            point = BASE_XY + u * ARM_AXIS + v * ARM_DEPTH
            underside = fitting.ray_cast(point - UP, UP, 2)[0]
            seat_top = top_at(seat, point)
            assert underside is not None and seat_top is not None
            recess = seat_top.z - underside.z
            assert 0.0039 < recess < 0.0041
            support.append(recess)

    # Inspect actual triangles of every nearby visible retained object above grade.
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    lower = [min(point[index] for point in corners) for index in range(3)]
    upper = [max(point[index] for point in corners) for index in range(3)]
    nearby = 0
    collisions = []
    for existing in bpy.context.scene.objects:
        if (
            existing in (obj, bpy.data.objects[SEAT])
            or existing.type != "MESH"
            or existing.hide_render
            or existing.hide_get()
        ):
            continue
        bounds = [
            existing.matrix_world @ Vector(corner) for corner in existing.bound_box
        ]
        if any(
            min(point[index] for point in bounds) > upper[index]
            or max(point[index] for point in bounds) < lower[index]
            for index in range(3)
        ):
            continue
        nearby += 1
        contacts = fitting.overlap(tree_for_object(existing))
        if contacts:
            collisions.append((existing.name, len(contacts)))
    assert not collisions, collisions

    # An unbroken 1.8 m strip beside the planter remains clear at walking height.
    route = []
    for u in (-2.4, -1.8, -1.2, -0.6, 0.0, 0.6, 1.2, 1.8, 2.4):
        for v in (1.40, 1.85, 2.30, 2.75, 3.20):
            point = Vector((*TREE_XY, 0)) + u * ALONG + v * ACROSS
            entry = fitting.ray_cast(point + UP * 0.07, UP, 2.03)[0]
            assert entry is None, (u, v, entry)
            route.append(point)
    paving = [tree_for_object(bpy.data.objects[name]) for name in PAVING]
    assert all(
        any(top_at(surface, point) is not None for surface in paving) for point in route
    )
    obj.data.calc_loop_triangles()
    return {
        "mountingSamples": len(support),
        "seatRecessMetres": [round(min(support), 5), round(max(support), 5)],
        "retainedMeshBVHChecks": nearby,
        "retainedCollisionPairs": 0,
        "pathGroundAndNoNewFixtureSamples": len(route),
        "pathSampledWidthMetres": 1.8,
        "triangles": len(obj.data.loop_triangles),
        "newTextures": 0,
    }


def build():
    open_baseline()
    assert all(sha(ROOT / path) == digest for path, digest in SOURCES.items())
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "component.blend"
    assert not path.exists()
    protected = {
        name: object_fingerprint(bpy.data.objects[name]) for name in (SEAT, *PAVING)
    }
    obj = build_fixture()
    fit = verify_fit(obj)
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in protected.items()
    )
    bpy.data.libraries.write(str(path), {obj}, fake_user=True, compress=True)
    write(
        OUT / "audit.json",
        {
            "version": 292,
            "building": "SITE",
            "baselineSha256": BASE_SHA,
            "componentPath": str(path.relative_to(ROOT)),
            "componentSha256": sha(path),
            "destinationCollection": COLLECTION,
            "sourceHashes": SOURCES,
            "sources": [
                {
                    "captureDate": "2026-09-21",
                    "url": "https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-aerial-2848876823",
                    "role": "Current silhouette, attachment to red planter and two arm directions.",
                },
                {
                    "documentYear": 2022,
                    "url": "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/2022-LSE-Public-Realm-Strategy.pdf",
                    "role": "Existing site audit, coordinated steel and pole top LED fixed to planter bench.",
                },
                {
                    "url": "https://ehsmithclayproducts.co.uk/wp-content/uploads/2019/07/A130_LSE_18.jpg",
                    "role": "Built-project image supports depth, upturned fork and seam-free form, date unverified.",
                },
            ],
            "retainedFingerprints": protected,
            "addedObjects": [obj.name],
            "addedFingerprints": {obj.name: object_fingerprint(obj)},
            "archivedObjects": [],
            "changedObjects": [],
            "replacementMaterialBindings": {obj.name: list(MATERIALS)},
            "baseNativeXY": list(BASE_XY.xy),
            "fit": fit,
            "scope": "One daylight steel lamp with two compact pole-top LED heads and no active light. Registered on the existing north Sheffield planter seat; mount position, arm headings, heights and head dimensions are photo estimates. No road, foliage, store frontage or other fixture modification.",
        },
    )
    print("SHEFFIELD292_BUILD", fit, flush=True)


def render_pair(obj):
    scene = bpy.data.scenes.new("Sheffield292 Streetlight Review")
    for name in (
        "00_SITE",
        "03_PUBLIC_REALM",
        "SAW_EXTERIOR",
        "POR_EXTERIOR",
        "LCH_EXTERIOR",
    ):
        scene.collection.children.link(bpy.data.collections[name])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("Sheffield292 day sky")
    scene.world.use_nodes = True
    light = scene.world.node_tree.nodes["Background"]
    light.inputs["Color"].default_value = (0.66, 0.72, 0.8, 1)
    light.inputs["Strength"].default_value = 0.70
    data = bpy.data.cameras.new("Sheffield292 fixed camera")
    data.type = "ORTHO"
    data.ortho_scale = 9.6
    camera = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(camera)
    target = BASE_XY - 0.55 * ACROSS + 2.20 * UP
    camera.location = target + 10.5 * ACROSS + 3.0 * ALONG + 5.5 * UP
    camera.rotation_euler = (
        (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.camera = camera
    data = bpy.data.lights.new("Sheffield292 sun", "SUN")
    data.energy = 2.0
    data.angle = 0.20
    sun = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (
        (-ACROSS + 0.35 * ALONG - UP).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 700
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for phase, hidden in (("before", True), ("after", False)):
        obj.hide_render = hidden
        path = OUT / f"{phase}-sheffield-lamp.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def verify():
    open_baseline()
    audit = json.loads((OUT / "audit.json").read_text())
    source = ROOT / audit["componentPath"]
    assert sha(source) == audit["componentSha256"]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == expected
        for name, expected in audit["retainedFingerprints"].items()
    )
    assert NAME not in bpy.data.objects
    with bpy.data.libraries.load(str(source), link=False) as (
        library,
        selected,
    ):
        assert library.objects == [NAME]
        selected.objects = [NAME]
    obj = selected.objects[0]
    for slot, name in enumerate(audit["replacementMaterialBindings"][NAME]):
        obj.data.materials[slot] = bpy.data.materials[name]
    bpy.data.collections[COLLECTION].objects.link(obj)
    update_scene()
    assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    assert [m.name for m in obj.data.materials] == list(MATERIALS)
    fit = verify_fit(obj)
    assert fit == audit["fit"]
    views = render_pair(obj)
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-fresh-component-with-baseline",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "componentSha256": audit["componentSha256"],
            "fit": fit,
            "views": views,
        },
    )
    print("SHEFFIELD292_VERIFY", fit, flush=True)


if __name__ == "__main__":
    if (OUT / "audit.json").exists():
        verify()
    else:
        build()

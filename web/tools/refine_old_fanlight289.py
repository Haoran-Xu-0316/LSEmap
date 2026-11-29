"""Fit the photographed Old Building fanlight bead to the existing protective glass."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v288.blend"
BASE_SHA = "b6a185669c6034c0f47ddf2c367262afc2e10bc4018883d64067c13e3d29e377"
OUT = NATIVE / "old-fanlight289"
PHOTO_INDEX = ROOT / "data/collections/campus-photo-evidence-2026/sources.json"
COLLECTION = "OLD_EXTERIOR"
PANE = "OLD_NEXT_ARTWORK_front_glazing"
COMPONENT_NAME = "OLD289_Houghton_fanlight_bead_and_seal"
ARTWORK = (
    "OLDART218_figures",
    "OLDART218_products",
    "OLDART218_display_frame",
    "OLDART218_containers",
)
MATERIALS = ("OLD_NEXT_OLD_NEXT_OLD_V65_steel", "OLD_NEXT_OLD_NEXT_OLD_V65_frame")
UP = Vector((0, 0, 1))
RIM_WIDTH = 0.019
SEAL_WIDTH = 0.052
RIM_PROJECTION = 0.012
SEAL_PROJECTION = 0.007
MOUNT_DEPTH = -0.019


def original_scene():
    assert sha(BASE) == BASE_SHA
    assert (
        read(NATIVE / "stage288/independent-verification.json")["sourceModelSha256"]
        == BASE_SHA
    )
    if Path(bpy.data.filepath) != BASE:
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.view_layer.update()


def pane_outline():
    pane = bpy.data.objects[PANE]
    assert not pane.hide_render and len(pane.data.polygons) == 1
    surface = pane.data.polygons[0]
    outward = (
        pane.matrix_world.to_3x3().inverted().transposed() @ surface.normal
    ).normalized()
    assert abs(outward.z) < 0.0001
    if outward.dot(Vector((0.88, -0.47, 0))) < 0:
        outward.negate()
    right = UP.cross(outward).normalized()
    points = [
        pane.matrix_world @ pane.data.vertices[index].co for index in surface.vertices
    ]
    depths = [point.dot(outward) for point in points]
    assert max(depths) - min(depths) < 0.00004
    outline = [Vector((point.dot(right), point.z)) for point in points]
    area = sum(a.cross(b) for a, b in zip(outline, outline[1:] + outline[:1]))
    if area < 0:
        outline.reverse()
    assert (
        len(outline) > 40
        and 4.8 < max(p.x for p in outline) - min(p.x for p in outline) < 6.4
    )
    return right, outward, sum(depths) / len(depths), outline


def inset(outline, distance):
    normals = []
    for start, end in zip(outline, outline[1:] + outline[:1]):
        tangent = (end - start).normalized()
        normals.append(Vector((-tangent.y, tangent.x)))
    return [
        p + (a + b) * (distance / (1 + a.dot(b)))
        for p, a, b in zip(outline, normals[-1:] + normals[:-1], normals)
    ]


def world(right, outward, depth, point):
    return right * point.x + outward * depth + UP * point.y


def ring_geometry(right, outward, depth, outline):
    joint = inset(outline, RIM_WIDTH)
    inner = inset(outline, SEAL_WIDTH)
    sections = (
        (outline, MOUNT_DEPTH),
        (outline, RIM_PROJECTION),
        (joint, RIM_PROJECTION),
        (inner, SEAL_PROJECTION),
        (inner, MOUNT_DEPTH),
    )
    points = [
        world(right, outward, depth + offset, position)
        for boundary, offset in sections
        for position in boundary
    ]
    size = len(outline)
    faces, slots = [], []
    bottom = min(p.y for p in outline)
    for row in range(len(sections)):
        following = (row + 1) % len(sections)
        for index in range(size):
            next_index = (index + 1) % size
            faces.append(
                (
                    row * size + index,
                    row * size + next_index,
                    following * size + next_index,
                    following * size + index,
                )
            )
            sill = max(outline[index].y, outline[next_index].y) - bottom < 0.0001
            slots.append(0 if row == 1 or (row == 2 and sill) else 1)
    mesh = bpy.data.meshes.new(COMPONENT_NAME)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    for name in MATERIALS:
        mesh.materials.append(bpy.data.materials[name])
    for face, slot in zip(mesh.polygons, slots):
        face.material_index = slot
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert (
        all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > 0
    )
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    return mesh


def geometry_tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [tuple(face.vertices) for face in obj.data.polygons],
    )


def check_fit(addition):
    right, outward, depth, outline = pane_outline()
    pane_tree = geometry_tree(bpy.data.objects[PANE])
    bead_tree = geometry_tree(addition)
    contact_line = inset(outline, RIM_WIDTH / 2)
    mounting_depths = []
    for i, point in enumerate(contact_line):
        centre = point.lerp(contact_line[(i + 1) % len(contact_line)], 0.5)
        origin = world(right, outward, depth + 0.1, centre)
        glass = pane_tree.ray_cast(origin, -outward, 0.2)
        trim = bead_tree.ray_cast(origin, -outward, 0.2)
        assert glass[0] is not None and trim[0] is not None, i
        mounting_depths.append(glass[3] - trim[3])
    assert all(abs(distance - RIM_PROJECTION) < 0.00005 for distance in mounting_depths)
    checked_artwork = 0
    seated_support_samples = 0
    for name in ARTWORK:
        art = bpy.data.objects[name]
        for vertex in list(art.data.vertices)[::31]:
            point = art.matrix_world @ vertex.co
            if pane_tree.ray_cast(point, outward, 1)[0] is None:
                continue
            if bead_tree.ray_cast(point, outward, 1)[0] is not None:
                # The built glazing bead caps the extreme ends of the display
                # support. Keep the figures, goods and baskets clear of it.
                assert name == "OLDART218_display_frame", (name, vertex.index)
                seated_support_samples += 1
            else:
                checked_artwork += 1
    assert checked_artwork > 1000
    return {
        "seatedPerimeterRayCount": len(mounting_depths),
        "artworkSamplesClear": checked_artwork,
        "perimeterDisplaySupportSamplesBehindSeal": seated_support_samples,
        "outerBeadProjectionM": min(mounting_depths),
    }


def build():
    original_scene()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    photos = [row for row in read(PHOTO_INDEX)["references"] if row["code"] == "OLD"]
    assert (
        len(photos) == 3
        and max(photo["captureDate"] for photo in photos) == "2026-09-21"
    )
    references = {
        str((PHOTO_INDEX.parent / row["file"]).relative_to(ROOT)): row["sha256"]
        for row in photos
    }
    assert all(sha(ROOT / path) == digest for path, digest in references.items())
    support = (
        PANE,
        "OLDPORTAL218_frame",
        "OLD286_Houghton_raised_outer_arch_stones",
        *ARTWORK,
    )
    original = {name: object_fingerprint(bpy.data.objects[name]) for name in support}
    mesh = ring_geometry(*pane_outline())
    addition = bpy.data.objects.new(COMPONENT_NAME, mesh)
    bpy.data.collections[COLLECTION].objects.link(addition)
    addition["destinationCollection"] = COLLECTION
    addition["purpose"] = (
        "Continuous metal retaining bead and dark glass seal at the Houghton Street fanlight."
    )
    bpy.context.view_layer.update()
    fit = check_fit(addition)
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in original.items()
    )
    bpy.data.libraries.write(str(component), {addition}, fake_user=True, compress=True)
    write(
        OUT / "audit.json",
        {
            "version": 289,
            "building": "OLD",
            "baseline": str(BASE.relative_to(ROOT)),
            "baselineSha256": BASE_SHA,
            "sourceHashes": references,
            "sources": photos,
            "retainedFingerprints": original,
            "componentPath": str(component.relative_to(ROOT)),
            "componentSha256": sha(component),
            "authoringScriptSha256": sha(Path(__file__)),
            "destinationCollection": COLLECTION,
            "addedObjects": [addition.name],
            "addedFingerprints": {addition.name: object_fingerprint(addition)},
            "replacementMaterialBindings": {addition.name: list(MATERIALS)},
            "archivedObjects": [],
            "changedObjects": [],
            "newMaterials": 0,
            "newImages": 0,
            "triangles": len(mesh.loop_triangles),
            "fit": fit,
            "status": "saved-candidate",
            "scope": "Seat the arched fanlight’s continuous metal perimeter, dark gasket and satin sill on the existing protective pane. The profile widths are photo estimates.",
        },
    )
    print("OLD289_FANLIGHT_SAVED", fit, flush=True)


def append_saved():
    original_scene()
    audit = read(OUT / "audit.json")
    component = OUT / "component.blend"
    assert sha(component) == audit["componentSha256"]
    assert sha(Path(__file__)) == audit["authoringScriptSha256"]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == digest
        for name, digest in audit["retainedFingerprints"].items()
    )
    with bpy.data.libraries.load(str(component), link=False) as (source, target):
        assert COMPONENT_NAME in source.objects
        target.objects = [COMPONENT_NAME]
    addition = target.objects[0]
    for slot, material in enumerate(MATERIALS):
        addition.data.materials[slot] = bpy.data.materials[material]
    bpy.data.collections[COLLECTION].objects.link(addition)
    bpy.context.view_layer.update()
    assert object_fingerprint(addition) == audit["addedFingerprints"][addition.name]
    return audit, addition


def verify_and_render():
    audit, addition = append_saved()
    assert check_fit(addition) == audit["fit"]
    proof = {
        "status": "passed-bounded-saved-fanlight",
        "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA,
        "componentSha256": audit["componentSha256"],
        **audit["fit"],
    }
    write(OUT / "fresh-process-verification.json", proof)
    from review_old_houghton286 import review_scene

    right, outward, depth, outline = pane_outline()
    plan = {"frame": {"right": list(right), "outward": list(outward)}}
    scene = review_scene(bpy.data.collections[COLLECTION], plan)
    target = world(
        right,
        outward,
        depth,
        Vector(
            (
                (min(p.x for p in outline) + max(p.x for p in outline)) / 2,
                (min(p.y for p in outline) + max(p.y for p in outline)) / 2,
            )
        ),
    )
    scene.camera.data.ortho_scale = 7.6
    scene.camera.location = target + outward * 13 + right * 1.4 + UP * 0.1
    scene.camera.rotation_euler = (
        (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.resolution_x = 950
    scene.render.resolution_y = 710
    views = {}
    for state, hidden in (("before", True), ("after", False)):
        addition.hide_render = hidden
        image = OUT / f"{state}-fanlight.png"
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True)
        views[str(image.relative_to(ROOT))] = sha(image)
    write(
        OUT / "render-manifest.json",
        {"componentSha256": audit["componentSha256"], "views": views},
    )


if __name__ == "__main__":
    build()

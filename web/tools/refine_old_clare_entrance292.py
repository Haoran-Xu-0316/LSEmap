"""Build the surveyed Student Services entrance behind OLD's blue Clare Market portal."""

from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_ckk_entrance291 import face_record, material, tree
from refine_old_exterior201 import registration, world as registered_point
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v291.blend"
BASE_SHA = "ab0fa53c987f464c7025a8901d7aff1f565bc7ad6a6baa360b549d2d118db7e6"
OUT = NATIVE / "old-clare-entrance292"
PREFIX = "OLD292_CLARE_"
COLLECTION = "OLD_EXTERIOR"
JOINERY = "OLD201_CLARE_joinery"
GLAZING = "OLD201_CLARE_glazing"
PULLS = "OLD236_CLARE_supported_pulls_and_side_rails"
LANDING = "OLD236_CLARE_continuous_entry_landing_edge_stone"
ARCHIVE = (JOINERY, GLAZING, PULLS)
SURVEY = "https://www.accessable.co.uk/london-school-of-economics/access-guides/student-services-centre-london"
PHOTO_FILES = (
    "data/collections/old-ssc-2026/clare-market-entrance-survey.jpg",
    "data/collections/old-ssc-2026/clare-market-threshold-survey.jpg",
    "data/collections/public-realm-2026/user-references/reference-03.png",
)

ORIGIN, RIGHT, OUTWARD, CENTER, _ = registration()
HEAD = 2.86
SILL = 0.7975
UPPER_FRAME = 3.36
DOOR_DEPTHS = (-0.506, -1.626)
DOOR_LEFT = -0.765
DOOR_WIDTHS = (0.92, 0.91)
COUNTER_DEPTH = DOOR_DEPTHS[0] - 5.0
COUNTER_HEIGHT = 1.20


def world(x, d, z):
    return registered_point(CENTER + x, d, z, ORIGIN, RIGHT, OUTWARD)


def local(point):
    delta = point - ORIGIN
    return delta.dot(RIGHT) - CENTER, delta.dot(OUTWARD), delta.z


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage291/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def clone(source_name, name):
    source = bpy.data.objects[source_name]
    assert source.type == "MESH" and not source.hide_render and source.parent is None
    result = source.copy()
    result.data = source.data.copy()
    result.name = result.data.name = PREFIX + name
    result["originalObject"] = source_name
    result["webGeometrySource"] = source.get("webGeometrySource", source_name)
    bpy.data.collections[COLLECTION].objects.link(result)
    return source, result


def trim_lower_portal(source_name, name, indices, lower_height):
    source, result = clone(source_name, name)
    affected = set()
    for index in indices:
        v = result.data.vertices[index]
        x, d, z = local(result.matrix_world @ v.co)
        assert abs(x) < 0.80 and -0.608 < d < -0.37
        if z < 0.82:
            v.co = result.matrix_world.inverted() @ world(x, d, lower_height)
            affected.add(index)
    assert len(affected) == 4
    result.data.update()
    for face in source.data.polygons:
        if affected.isdisjoint(face.vertices):
            assert face_record(source, face) == face_record(result, result.data.polygons[face.index])
    return result


def retain_stair_rails():
    source, result = clone(PULLS, "retained_landing_handrails")
    removed = set(range(32))
    for i in removed:
        x, d, z = local(source.matrix_world @ source.data.vertices[i].co)
        assert abs(x) < 0.15 and -0.31 < d < -0.27 and 1.34 < z < 2.03
    expected = sorted(face_record(source, f) for f in source.data.polygons if removed.isdisjoint(f.vertices))
    bm = bmesh.new()
    bm.from_mesh(result.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in sorted(removed)], context="VERTS")
    bm.to_mesh(result.data)
    bm.free()
    assert sorted(face_record(result, f) for f in result.data.polygons) == expected
    return result


class MeshParts:
    def __init__(self):
        self.points = []
        self.faces = []
        self.slots = []

    def part(self, points, faces, slot):
        start = len(self.points)
        self.points.extend(world(*point) for point in points)
        self.faces.extend(tuple(start + i for i in face) for face in faces)
        self.slots.extend([slot] * len(faces))

    def box(self, a, b, slot=0):
        x0, d0, z0 = a
        x1, d1, z1 = b
        self.part(
            [(x, d, z) for z in (z0, z1) for d in (d0, d1) for x in (x0, x1)],
            [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)],
            slot,
        )

    def pane(self, left, right, depth):
        self.part(
            [(left, depth, SILL + 0.020), (left, depth, HEAD - 0.026),
             (right, depth, HEAD - 0.026), (right, depth, SILL + 0.020)],
            [(0, 3, 2, 1)], 0,
        )

    def make(self, name, materials):
        mesh = bpy.data.meshes.new(PREFIX + name)
        mesh.from_pydata(self.points, [], self.faces)
        for surface in materials:
            mesh.materials.append(surface)
        for face, index in zip(mesh.polygons, self.slots):
            face.material_index = index
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def door_assembly(glass, charcoal, steel):
    structure, panes = MeshParts(), MeshParts()
    outer = 0.790
    for depth, width in zip(DOOR_DEPTHS, DOOR_WIDTHS):
        end = DOOR_LEFT + width
        # Slim perimeter channels and a fixed sidelight flank the single leaf.
        for x0, x1 in ((-outer, DOOR_LEFT), (end, end + 0.027), (0.766, outer)):
            structure.box((x0, depth - 0.025, SILL), (x1, depth + 0.025, HEAD))
        for z0, z1 in ((SILL, SILL + 0.020), (HEAD - 0.026, HEAD)):
            structure.box((-outer, depth - 0.024, z0), (outer, depth + 0.024, z1))
        panes.pane(DOOR_LEFT + 0.006, end - 0.006, depth)
        panes.pane(end + 0.027, 0.766, depth)
        # Long satin pull and two offset mounts, kept within the active leaf.
        handle_x = end - 0.068
        structure.box((handle_x - 0.009, depth + 0.044, 1.04),
                      (handle_x + 0.009, depth + 0.064, 2.12), 1)
        for z in (1.10, 2.06):
            structure.box((handle_x - 0.011, depth - 0.007, z),
                          (handle_x + 0.011, depth + 0.053, z + 0.024), 1)
        for z in (SILL + 0.016, HEAD - 0.084):
            structure.box((DOOR_LEFT, depth - 0.018, z),
                          (DOOR_LEFT + 0.075, depth + 0.018, z + 0.065), 1)
    return structure.make("single_leaf_frames_and_pulls", (charcoal, steel)), panes.make("clear_leaf_and_sidelights", (glass,))


def vestibule(stone, ceiling, strip):
    parts = MeshParts()
    front = DOOR_DEPTHS[0] - 0.027
    back = -3.12
    parts.box((-0.80, back, SILL - 0.096), (0.80, front, SILL), 0)
    for left, right in ((-0.85, -0.790), (0.790, 0.85)):
        parts.box((left, back, SILL), (right, front, HEAD + 0.08), 1)
    parts.box((-0.85, back, HEAD), (0.85, front, HEAD + 0.08), 1)
    parts.box((-0.51, -1.22, HEAD - 0.025), (0.51, -1.17, HEAD), 2)
    return parts.make("vestibule_floor_reveals_and_light", (stone, ceiling, strip))


def reception_view(stone, plaster):
    """Visible reception surfaces behind the two doors, scaled from the access survey."""
    parts = MeshParts()
    front, back, span = -3.12, -6.95, 2.45
    parts.box((-span, back, SILL - 0.09), (span, front, SILL), 0)
    parts.box((-span, back, HEAD), (span, front, HEAD + 0.08), 1)
    for left, right in ((-span, -span + 0.10), (span - 0.10, span)):
        parts.box((left, back, SILL), (right, front, HEAD), 1)
    parts.box((-span, back, SILL), (span, back + 0.08, HEAD), 2)

    # The directly facing counter stands five metres from the entrance.
    # Its dark plinth and segmented metal face follow the interior photographs.
    top = SILL + COUNTER_HEIGHT
    parts.box((-1.62, COUNTER_DEPTH - 0.73, SILL),
              (1.62, COUNTER_DEPTH - 0.10, top - 0.037), 3)
    parts.box((-1.66, COUNTER_DEPTH - 0.79, top - 0.037),
              (1.66, COUNTER_DEPTH, top), 3)
    for left in (-1.58, -0.79, 0.0, 0.79):
        parts.box((left + 0.012, COUNTER_DEPTH - 0.105, SILL + 0.10),
                  (left + 0.778, COUNTER_DEPTH - 0.075, top - 0.19), 4)
    for x in (-0.79, 0.62):
        parts.box((x - 0.16, COUNTER_DEPTH - 0.58, top + 0.085),
                  (x + 0.16, COUNTER_DEPTH - 0.55, top + 0.32), 3)
        parts.box((x - 0.02, COUNTER_DEPTH - 0.58, top),
                  (x + 0.02, COUNTER_DEPTH - 0.55, top + 0.085), 3)
    return parts.make("reception_sightline", (stone, plaster,
        bpy.data.materials["OLD_NEXT_OLD_NEXT_SSC_red"], bpy.data.materials["OLD_NEXT_OLD_NEXT_SSC_dark"],
        bpy.data.materials["OLD_NEXT_OLD_NEXT_SSC_counter"]))


def verify_fit():
    parts = {name: tree(bpy.data.objects[PREFIX + name]) for name in (
        "single_leaf_frames_and_pulls", "clear_leaf_and_sidelights", "vestibule_floor_reveals_and_light"
    )}
    frame = bpy.data.objects[PREFIX + "single_leaf_frames_and_pulls"]
    # Measure the actual first hit from each hinge jamb through the opening.
    measured = []
    for depth, width in zip(DOOR_DEPTHS, DOOR_WIDTHS):
        start = world(DOOR_LEFT + 0.030, depth, 1.65)
        left = parts["single_leaf_frames_and_pulls"].ray_cast(start, -RIGHT, 0.12)
        right = parts["single_leaf_frames_and_pulls"].ray_cast(start, RIGHT, 1.1)
        assert left[0] is not None and right[0] is not None
        net = left[3] + right[3]
        assert abs(net - width) < 0.00004
        measured.append(round(net, 5))
    panes = bpy.data.objects[PREFIX + "clear_leaf_and_sidelights"]
    assert len(panes.data.polygons) == 4
    assert all(face.normal.dot(OUTWARD) > 0.999 for face in panes.data.polygons)
    pane_bvh = parts["clear_leaf_and_sidelights"]
    paths = 0
    for x in (-0.64, -0.38, -0.17, 0.28, 0.55, 0.68):
        for z in (1.05, 1.58, 2.47):
            start = world(x, 0.5, z)
            first, *_ = pane_bvh.ray_cast(start, -OUTWARD, 2.35)
            assert first is not None and abs(local(first)[1] - DOOR_DEPTHS[0]) < 0.000035
            second, *_ = pane_bvh.ray_cast(first - OUTWARD * 0.004, -OUTWARD, 1.3)
            assert second is not None and abs(local(second)[1] - DOOR_DEPTHS[1]) < 0.000035
            for key in ("single_leaf_frames_and_pulls", "vestibule_floor_reveals_and_light"):
                assert parts[key].ray_cast(start, -OUTWARD, 2.2)[0] is None
            paths += 1
    floor = parts["vestibule_floor_reveals_and_light"]
    for x in (-0.70, -0.35, 0.0, 0.35, 0.70):
        for depth in (-0.61, -0.98, -1.72, -2.95):
            hit, *_ = floor.ray_cast(world(x, depth, SILL + 0.20), Vector((0, 0, -1)), 0.30)
            assert hit is not None and abs(hit.z - SILL) < 0.000015
    reception = tree(bpy.data.objects[PREFIX + "reception_sightline"])
    for x in (-0.63, 0.0, 0.63):
        hit, *_ = reception.ray_cast(world(x, DOOR_DEPTHS[1], SILL + 1.18), -OUTWARD, 5.0)
        assert hit is not None and abs(local(hit)[1] - COUNTER_DEPTH) < 0.00004
    enclosed = 0
    for x in (-0.71, 0, 0.71):
        for z in (0.86, 1.65, 2.77):
            for offset in (-0.42, 0.0, 0.42):
                direction = (offset * RIGHT - OUTWARD).normalized()
                assert reception.ray_cast(world(x, -3.113, z), direction, 6.0)[0] is not None
                enclosed += 1
    return {"clearOpeningsM": measured, "glassSightlines": paths, "vestibuleFloorSupportProbes": 20,
            "frameTriangles": sum(len(face.vertices) - 2 for face in frame.data.polygons),
            "receptionSightlines": enclosed, "receptionCounterSetbackM": 5.0,
            "thresholdGeometryRetained": True}


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    retained = {name: object_fingerprint(bpy.data.objects[name]) for name in (*ARCHIVE, LANDING)}
    joinery = trim_lower_portal(JOINERY, "retained_blue_joinery", range(32, 40), UPPER_FRAME)
    upper_glass = trim_lower_portal(GLAZING, "retained_upper_glazing", range(8), UPPER_FRAME - 0.02)
    rails = retain_stair_rails()
    steel = bpy.data.materials["OLD201_CLARE_material_3"]
    finishes = (
        material("door_glass", (0.33, 0.38, 0.37), 0.16, glass=True),
        material("charcoal_metal", (0.043, 0.052, 0.049), 0.36),
        material("recess_floor", (0.115, 0.124, 0.117), 0.56),
        material("recess_plaster", (0.37, 0.35, 0.30), 0.79),
        material("recess_linear_light", (0.87, 0.83, 0.68), 0.48, luminous=True),
    )
    for finish in finishes:
        finish.name = PREFIX + finish.name.removeprefix("CKK291_")
    glass, charcoal, stone, ceiling, strip = finishes
    frame, panes = door_assembly(glass, charcoal, steel)
    interior = vestibule(stone, ceiling, strip)
    reception = reception_view(stone, ceiling)
    added = (joinery, upper_glass, rails, frame, panes, interior, reception)
    bpy.context.view_layer.update()
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 292, "building": "OLD", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "sourceHashes": {name: sha(ROOT / name) for name in PHOTO_FILES},
        "sourcePage": SURVEY, "photoCaptureDate": None,
        "surveyPhotoIds": ["662604cc-4a92-4af5-8ded-295f19ae51fc", "d58459ca-be6a-461b-a4bb-b82ba283a9d9"],
        "archivedObjects": list(ARCHIVE), "changedObjects": [], "addedObjects": [obj.name for obj in added],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "retainedFingerprints": retained, "fit": fit,
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in added},
        "webGeometrySources": {obj.name: obj["webGeometrySource"] for obj in (joinery, upper_glass, rails)},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for mat in finishes},
        "scope": "Surveyed 0.92m and 0.91m single-leaf doors, fixed sidelights, slim satin handles and vestibule. The reception counter uses the surveyed 5m setback and 1.20m height. Its surface and bounded rear view follow interior photographs. Door heights, door setbacks and room enclosure are estimates. Upper panes, lettering, side rails and landing retained.",
    })
    print("OLD292_SAVED", fit, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    for name, digest in audit["retainedFingerprints"].items():
        assert object_fingerprint(bpy.data.objects[name]) == digest
    collection = bpy.data.collections[COLLECTION]
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    target = world(0.23, -0.31, 2.12)
    scene.camera.location = target + 7.8 * OUTWARD + 0.96 * RIGHT + Vector((0, 0, 0.33))
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.ortho_scale = 4.15
    scene.render.resolution_x, scene.render.resolution_y = 720, 870

    def render(label):
        path = OUT / f"{label}-entrance.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return str(path.relative_to(ROOT)), sha(path)

    before = render("before")
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        for i, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        collection.objects.link(obj)
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
        bpy.data.objects[name].hide_set(True)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(obj) == audit["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name, digest in audit["newMaterialGraphs"].items())
    assert verify_fit() == audit["fit"]
    after = render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-old-clare-entrance", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": sha(component),
        "fit": audit["fit"], "views": dict((before, after)),
    })


if __name__ == "__main__":
    review() if "--review" in sys.argv else build()

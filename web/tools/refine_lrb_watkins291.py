"""Restore the Library's Watkins entrance from the as-existing elevation and photos."""

import hashlib
import json
import math
import sys
import tempfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import (
    accepted_fingerprints,
    object_fingerprint,
    update_scene,
)
from refine_lrb_approach258 import Batch, Frame

BASE = ROOT / "result/blender/LSE_campus_detailed_v290.blend"
BASE_SHA = "e136b6e512ba1967e56b7d966aea4a09210580494f16a644df07e99f1de3de7f"
OUT = ROOT / "result/blender/lrb-watkins291"
PLAN = ROOT / "result/blender/lrb258/source-native-registration-plan.json"
DRAWING = ROOT / "data/collections/library-roof-2025/existing-sw-elevation.pdf"
PARADE = (
    ROOT
    / "data/collections/campus-photo-evidence-2026/lrb-entrance-streetscape-2026-09.jpg"
)
FRONT = OUT / "reference-entrance-mche-lee.jpg"
SVG = ROOT / "web/public/logo-lse.svg"
DEST = "LRB_EXTERIOR"
PREFIX = "LRB291_Watkins_"
STONE = "LRB258_source_SW_stone"
FRAMES = "LRB258_source_SW_frames"
GLASS = "LRB258_source_SW_entry_glass"
LABEL = "LRB258_source_Library_label"
ARCHIVE = (STONE, FRAMES, GLASS, LABEL)
FRAME_MATERIAL = "LRB196_FINISH_LRB_NEXT_LRB_V35_graphite_frames"
GLASS_MATERIAL = "LRB233_entry_dielectric_4"
BRICK_MATERIAL = "LRB196_FINISH_LRB_V35_warm_brown_brick"
RED_MATERIAL = "MAR_V48_LSE_red_face"
WHITE_MATERIAL = "MAR_V48_LSE_white_sides"
CANOPY_DEPTH = 1.55
PORTAL_SIDES = (294.48, 444.359)
LOWER_GLAZING = (
    (297.84, 322.8),
    (326.76, 351.72),
    (357.12, 380.88),
    (387.12, 412.08),
    (416.04, 441.0),
)
UPPER_GLAZING = ((295.80, 353.64), (355.08, 383.76), (385.08, 442.92))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n")


def frame():
    plan = read(PLAN)
    assert sha(DRAWING) == plan["sourceSha256"]
    return Frame(plan)


def open_baseline():
    assert sha(BASE) == BASE_SHA
    assert (
        read(BASE.parent / "stage290/independent-verification.json")[
            "sourceModelSha256"
        ]
        == BASE_SHA
    )
    if Path(bpy.data.filepath) != BASE:
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    assert all(not bpy.data.objects[name].hide_render for name in ARCHIVE)


def clip_height(points, height, keep_above):
    result = []
    for a, b in zip(points, points[1:] + points[:1]):
        start, end = a[0].z, b[0].z
        keep_start = start >= height if keep_above else start <= height
        keep_end = end >= height if keep_above else end <= height
        if keep_start:
            result.append(a)
        if keep_start != keep_end:
            fraction = (height - start) / (end - start)
            result.append((a[0].lerp(b[0], fraction), a[1].lerp(b[1], fraction)))
    return result


def stone_faces(source, registration):
    """Rebind the two pier faces in their actual planes and clear the old transom web."""
    a, b = map(registration.s, PORTAL_SIDES)
    margin = 0.00005
    strip_bottom, strip_top = registration.z(1146.879), registration.z(1144.0)
    bands = [
        (registration.z(lo), registration.z(hi), brick)
        for lo, hi, brick in (
            (1236.0, 1192.84, False),
            (1192.84, 1175.44, True),
            (1175.44, 1164.04, False),
            (1164.04, 1145.32, True),
            (1145.32, 1133.68, False),
            (1133.68, 1114.359, True),
        )
    ]
    left, right = registration.s(234.84), registration.s(483.0)
    positions = [
        registration.local(source.matrix_world @ v.co) for v in source.data.vertices
    ]
    uv = source.data.uv_layers.active.data
    counts = Counter()
    faces = []
    for face in source.data.polygons:
        local = [positions[i] for i in face.vertices]
        station_min = min(p.x for p in local)
        station_max = max(p.x for p in local)
        zmin, zmax = min(p.z for p in local), max(p.z for p in local)
        sill = face.index in range(1464, 1470)
        web = (
            a - margin < station_min
            and station_max < b + margin
            and strip_bottom - margin <= zmin
            and zmax <= strip_top + margin
            and max(p.y for p in local) <= 0.10005
        )
        if sill or web:
            counts["removedSillFaces" if sill else "removedWebFaces"] += 1
            continue
        original = [
            (
                source.data.vertices[source.data.loops[loop].vertex_index].co.copy(),
                uv[loop].uv.copy(),
            )
            for loop in face.loop_indices
        ]
        pier = (
            all(abs(p.y - 0.10) < margin for p in local)
            and (
                left - margin <= station_min
                and station_max <= a + margin
                or b - margin <= station_min
                and station_max <= right + margin
            )
            and zmax <= registration.z(1114.359) + margin
        )
        if not pier:
            faces.append((original, 0))
            counts["retainedFaces"] += 1
            continue
        counts["pierFaces"] += 1
        for bottom, top, brick in bands:
            if min(zmax, top) - max(zmin, bottom) <= margin:
                continue
            # A band boundary coincident with a source edge such as the
            # lintel must preserve the original edge instead of duplicating it.
            clipped = (
                clip_height(original, bottom, True)
                if bottom > zmin + margin
                else original
            )
            clipped = (
                clip_height(clipped, top, False) if top < zmax - margin else clipped
            )
            assert len(clipped) == 4
            faces.append((clipped, int(brick)))
            if brick:
                counts["brickFaces"] += 1
    assert counts["removedSillFaces"] == 6 and counts["removedWebFaces"] > 0
    assert counts["retainedFaces"] > 1700 and counts["brickFaces"] > 5, counts
    return faces, counts


def face_mesh(name, source, faces, materials):
    mesh = bpy.data.meshes.new(name + "_mesh")
    vertices, polygons = [], []
    for corners, _ in faces:
        polygons.append(tuple(range(len(vertices), len(vertices) + len(corners))))
        vertices.extend(co for co, _ in corners)
    mesh.from_pydata(vertices, [], polygons)
    mesh.update()
    for material in materials:
        mesh.materials.append(bpy.data.materials[material])
    target_uv = mesh.uv_layers.new(name=source.data.uv_layers.active.name)
    for face, (corners, material_index) in zip(mesh.polygons, faces, strict=True):
        face.material_index = material_index
        for loop, (_, uv) in zip(face.loop_indices, corners, strict=True):
            target_uv.data[loop].uv = uv
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[DEST].objects.link(obj)
    obj.matrix_world = source.matrix_world
    obj["originalObject"] = source.name
    obj["webGeometrySource"] = source.get("webGeometrySource", source.name)
    obj["destinationCollection"] = DEST
    return obj


def retain_frames():
    source = bpy.data.objects[FRAMES]
    assert len(source.data.polygons) == 4692
    uv = source.data.uv_layers.active.data
    faces = [
        (
            [
                (
                    source.data.vertices[
                        source.data.loops[loop].vertex_index
                    ].co.copy(),
                    uv[loop].uv.copy(),
                )
                for loop in face.loop_indices
            ],
            0,
        )
        for face in source.data.polygons
        if face.index not in range(72, 174) and face.index not in range(4686, 4692)
    ]
    return face_mesh(
        PREFIX + "retained_opening_frames", source, faces, [FRAME_MATERIAL]
    )


def entrance_batches(F):
    frame_parts = Batch(PREFIX + "doors_mullions_and_canopy", FRAME_MATERIAL)
    glass = Batch(PREFIX + "five_leaves_and_transom_glazing", GLASS_MATERIAL)
    fixings = Batch(PREFIX + "pull_handles_and_downlights", "ATRIA_aluminium")
    a, b = map(F.s, PORTAL_SIDES)
    top, threshold = F.z(1114.359), F.z(1235.559)
    header = F.z(1166.92)
    canopy_lo, canopy_hi = F.z(1144.0), F.z(1138.6)

    def bar(x0, x1, bottom, upper):
        frame_parts.box(F, x0, x1, 0.14, 0.29, bottom, upper)

    def pane(left, right, top, bottom):
        x0, x1 = F.s(left), F.s(right)
        z0, z1 = F.z(bottom), F.z(top)
        glass.face(
            [
                F.point(x0, 0.12, z0),
                F.point(x1, 0.12, z0),
                F.point(x1, 0.12, z1),
                F.point(x0, 0.12, z1),
            ]
        )

    for x0, x1 in ((a - 0.055, a), (b, b + 0.055)):
        bar(x0, x1, threshold, top + 0.045)
    bar(a, b, top - 0.055, top + 0.032)
    bar(a, b, F.z(1168.96), F.z(1163.56))
    bar(a, b, threshold, F.z(1231.96))
    bar(a, F.s(LOWER_GLAZING[0][0]), threshold, header)
    bar(F.s(LOWER_GLAZING[-1][1]), b, threshold, header)
    for (_, right), (next_left, _) in zip(LOWER_GLAZING, LOWER_GLAZING[1:]):
        bar(F.s(right), F.s(next_left), threshold, header)
    for left, right in LOWER_GLAZING:
        pane(left, right, 1168.96, 1231.96)
    for (_, right), (next_left, _) in zip(UPPER_GLAZING, UPPER_GLAZING[1:]):
        bar(F.s(right), F.s(next_left), F.z(1163.56), top)
    bar(a, F.s(UPPER_GLAZING[0][0]), F.z(1163.56), top)
    bar(F.s(UPPER_GLAZING[-1][1]), b, F.z(1163.56), top)
    for left, right in UPPER_GLAZING:
        pane(left, right, 1115.8, 1163.56)
    # Continuous mounting rail and projecting folded canopy. It stays clear of
    # the daylight transom and does not add a column to the approach.
    bar(a, b, canopy_lo, canopy_hi)
    frame_parts.box(F, a - 0.10, b + 0.10, 0.29, CANOPY_DEPTH, canopy_lo, canopy_hi)
    for x in (323.1, 326.45, 412.4, 415.7):
        s = F.s(x)
        for height in (threshold + 0.80, threshold + 1.69):
            fixings.box(
                F, s - 0.014, s + 0.014, 0.275, 0.360, height - 0.013, height + 0.013
            )
        fixings.box(
            F, s - 0.014, s + 0.014, 0.337, 0.364, threshold + 0.76, threshold + 1.73
        )
    # Recessed lenses are opaque covers, not three additional scene lights.
    for fraction in (0.2, 0.5, 0.8):
        centre = F.point(a + fraction * (b - a), 0.95, canopy_lo - 0.003)
        tangent, outward = F.basis(0)
        fixings.face(
            [
                centre
                + (
                    tangent * math.cos(i * math.tau / 12)
                    + outward * math.sin(i * math.tau / 12)
                )
                * 0.067
                for i in range(12)
            ]
        )
    return [batch.build() for batch in (frame_parts, glass, fixings)]


def lettering(F):
    """Seat the existing text font and the official vector-mark geometry."""
    a, b = F.s(339.12), F.s(349.08)
    low, high = F.z(1111.96), F.z(1102.0)
    board = Batch(PREFIX + "red_LSE_badge", RED_MATERIAL)
    board.box(F, a, b, 0.179, 0.223, low, high)
    logo = board.build()
    element = next(
        p
        for p in ElementTree.parse(SVG).getroot().iter()
        if p.tag.endswith("path") and p.attrib.get("fill") == "#fff"
    )
    with tempfile.TemporaryDirectory(prefix="watkins-lse-vector-") as folder:
        path = Path(folder) / "badge.svg"
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 80 80"><path fill="#fff" d="{element.attrib["d"]}"/></svg>'
        )
        previous = set(bpy.data.objects)
        bpy.ops.import_curve.svg(filepath=str(path))
        (curve,) = set(bpy.data.objects) - previous
    curve.data.resolution_u = 6
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(
        curve.evaluated_get(bpy.context.evaluated_depsgraph_get())
    )
    lo = Vector(tuple(min(v.co[i] for v in mesh.vertices) for i in (0, 1)))
    hi = Vector(tuple(max(v.co[i] for v in mesh.vertices) for i in (0, 1)))
    for vertex in mesh.vertices:
        x, y = ((vertex.co[i] - lo[i]) / (hi[i] - lo[i]) for i in (0, 1))
        vertex.co = F.point(
            a + (0.19 + 0.62 * x) * (b - a),
            0.225,
            low + (0.19 + 0.62 * y) * (high - low),
        )
    mesh.materials.clear()
    mesh.materials.append(bpy.data.materials[WHITE_MATERIAL])
    mesh.update()
    glyph = bpy.data.objects.new(PREFIX + "white_LSE_vector_mark", mesh)
    bpy.data.collections[DEST].objects.link(glyph)
    bpy.data.objects.remove(curve, do_unlink=True)
    source_label = bpy.data.objects[LABEL]
    label_mesh = bpy.data.meshes.new_from_object(
        source_label.evaluated_get(bpy.context.evaluated_depsgraph_get())
    )
    label = bpy.data.objects.new(PREFIX + "Library_lettering", label_mesh)
    label["originalObject"] = LABEL
    bpy.data.collections[DEST].objects.link(label)
    text_left, text_right = F.s(351.15), F.s(389.3)
    x0, x1 = (
        min(v.co.x for v in label_mesh.vertices),
        max(v.co.x for v in label_mesh.vertices),
    )
    y0, y1 = (
        min(v.co.y for v in label_mesh.vertices),
        max(v.co.y for v in label_mesh.vertices),
    )
    for vertex in label_mesh.vertices:
        x, y, depth = vertex.co
        vertex.co = F.point(
            text_left + (text_right - text_left) * (x - x0) / (x1 - x0),
            0.197 + depth,
            low + (high - low) * (y - y0) / (y1 - y0),
        )
    label_mesh.update()
    return [logo, glyph, label]


def snapshot():
    return {o.name: object_fingerprint(o) for o in bpy.data.objects}


def build():
    open_baseline()
    original = {name: object_fingerprint(bpy.data.objects[name]) for name in ARCHIVE}
    F = frame()
    source = bpy.data.objects[STONE]
    faces, edits = stone_faces(source, F)
    stone = face_mesh(
        PREFIX + "brick_and_stone_piers",
        source,
        faces,
        [source.data.materials[0].name, BRICK_MATERIAL],
    )
    added = [stone, retain_frames(), *entrance_batches(F), *lettering(F)]
    for obj in added:
        obj["destinationCollection"] = DEST
    update_scene()
    assert all(
        object_fingerprint(bpy.data.objects[name]) == value
        for name, value in original.items()
    )
    component = OUT / "component.blend"
    bpy.data.libraries.write(str(component), set(added), compress=True)
    materials = {o.name: [m.name for m in o.data.materials] for o in added}
    write(
        "audit.json",
        {
            "version": 291,
            "building": "LRB",
            "baseline": str(BASE.relative_to(ROOT)),
            "baselineSha256": BASE_SHA,
            "sourceModelSha256": BASE_SHA,
            "componentPath": str(component.relative_to(ROOT)),
            "componentSha256": sha(component),
            "destinationCollection": DEST,
            "addedObjects": [o.name for o in added],
            "archivedObjects": list(ARCHIVE),
            "changedObjects": [],
            "addedFingerprints": {o.name: object_fingerprint(o) for o in added},
            "replacementMaterialBindings": materials,
            "sourceHashes": {
                str(p.relative_to(ROOT)): sha(p)
                for p in (DRAWING, PLAN, PARADE, FRONT, SVG)
            },
            "authoringScriptSha256": sha(Path(__file__)),
            "references": [
                {
                    "source": "4556-FBR-LR-ZZ-DR-A-111 P01 As Existing",
                    "issued": "2025-04-17",
                    "supports": "five leaves, three upper lights, two pier bands and the canopy front band",
                },
                {
                    "url": "https://www.flickr.com/photos/199177136@N04/55587234361/",
                    "captureMonth": "2026-09",
                    "supports": "canopy and stone bands from the plaza corner",
                },
                {
                    "url": "https://unsplash.com/photos/lse-library-entrance-with-glass-doors-3WV1exEnfck",
                    "published": "2026-09-22",
                    "supports": "canopy depth, three downlights and door pulls",
                },
                {
                    "url": "https://www.accessable.co.uk/london-school-of-economics/london-school-of-economics/access-guides/lionel-robbins-building",
                    "supports": "step-free door threshold, central automatic leaf and flanking manual doors",
                },
            ],
            "objectVerification": dict(edits),
            "scope": "Replace the shallow Watkins canopy and its misplaced transom, fit five registered glass leaves with the existing glass material, restore brick and stone bands, and mount the source LSE badge beside Library lettering.",
            "dimensions": {
                "canopyProjectionFromWallM": CANOPY_DEPTH - 0.1,
                "oldCanopyProjectionFromWallM": 0.38,
                "metreBasis": "Elevation registered to inherited model. Canopy depth estimated using its photographed front/rear width ratio. Sign depth, casing and lens details are photographic estimates.",
            },
            "limitations": "Existing approach levels, other sides, adjacent windows, roof and interior geometry remain the baseline. Canopy height and span follow the 2025 as-existing drawing within estimated registration.",
        },
    )
    print(
        "LRB canopy, glazing and piers saved",
        component.stat().st_size,
        dict(edits),
        flush=True,
    )


def visible_mesh_tree(obj):
    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return BVHTree.FromPolygons(points, [tuple(f.vertices) for f in obj.data.polygons])


def check_fit(F, added):
    pane = added[PREFIX + "five_leaves_and_transom_glazing"]
    canopy = added[PREFIX + "doors_mullions_and_canopy"]
    assert (
        len(pane.data.polygons) == 8 and pane.data.materials[0].name == GLASS_MATERIAL
    )
    tree = visible_mesh_tree(canopy)
    pane_tree = visible_mesh_tree(pane)
    stone_tree = visible_mesh_tree(added[PREFIX + "brick_and_stone_piers"])
    _, outward = F.basis(0)
    samples = 0
    for x0, x1 in LOWER_GLAZING:
        station = F.s((x0 + x1) / 2)
        for z in (F.z(1229), F.z(1201), F.z(1172)):
            probe = F.point(station, 1.8, z)
            hit = pane_tree.ray_cast(probe, -outward, 1.78)
            assert hit[0] and abs(hit[3] - 1.68) < 1e-4
            assert tree.ray_cast(probe, -outward, 1.66)[0] is None
            assert stone_tree.ray_cast(probe, -outward, 1.72)[0] is None
            samples += 1
    top_openings = 0
    for x0, x1 in UPPER_GLAZING:
        station = F.s((x0 + x1) / 2)
        for y in (1122.0, 1155.0):
            probe = F.point(station, 1.8, F.z(y))
            assert pane_tree.ray_cast(probe, -outward, 1.78)[0] is not None
            assert tree.ray_cast(probe, -outward, 1.66)[0] is None
            assert stone_tree.ray_cast(probe, -outward, 1.72)[0] is None
            top_openings += 1
    soffit_probes = 0
    for x in (301, 326, 352, 377, 403, 429, 438):
        for d in (0.36, 0.78, 1.42):
            origin = F.point(F.s(x), d, F.z(1144) - 0.5)
            hit = tree.ray_cast(origin, Vector((0, 0, 1)), 0.51)
            assert hit[0] and abs(hit[3] - 0.5) < 1e-4
            soffit_probes += 1
    landing = bpy.data.objects["LRB258_source_SW_paving"]
    landing_tree = visible_mesh_tree(landing)
    clearances = []
    for x in (303, 328, 353, 378, 403, 428, 438):
        origin = F.point(F.s(x), 1.40, F.z(1144) - 0.004)
        hit = landing_tree.ray_cast(origin, Vector((0, 0, -1)), 4.0)
        assert hit[0] and abs(hit[0].z - F.z(1235.559)) < 1e-5
        clearances.append(hit[3])
    assert min(clearances) > 3.0
    return {
        "doorSurfaceProbes": samples,
        "transomSurfaceProbes": top_openings,
        "continuousSoffitProbes": soffit_probes,
        "retainedLandingProbes": len(clearances),
        "minimumSoffitClearanceM": min(clearances),
    }


def render_pair(F, record, added):
    """Use matched cameras and lighting on the actual campus location."""
    scene = bpy.context.scene
    camera_data = bpy.data.cameras.new("Watkins_review_camera")
    camera = bpy.data.objects.new("Watkins_review_camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    key_data = bpy.data.lights.new("Watkins_daylight", "SUN")
    key_data.energy = 2.6
    key_data.angle = 0.09
    key = bpy.data.objects.new("Watkins_daylight", key_data)
    scene.collection.objects.link(key)
    key.rotation_euler = Vector((0.40, 0.48, -0.72)).to_track_quat("-Z", "Y").to_euler()
    ambient = bpy.data.worlds.new("Watkins ambient")
    ambient.color = (0.35, 0.37, 0.42)
    scene.world = ambient
    scene.render.engine = "BLENDER_EEVEE"
    (
        scene.render.resolution_x,
        scene.render.resolution_y,
        scene.render.resolution_percentage,
    ) = 1000, 720, 100
    scene.render.image_settings.file_format = "PNG"
    midpoint = sum(map(F.s, PORTAL_SIDES)) / 2
    views = {}
    for tag, offset in (("front", -0.70), ("oblique", -4.80)):
        eye = F.point(midpoint + offset, 9.8, 2.35)
        target = F.point(midpoint, 0.15, 3.35)
        camera.location = eye
        camera.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
        camera_data.lens = 32.0
        for after in (False, True):
            for name in record["archivedObjects"]:
                bpy.data.objects[name].hide_render = after
            for obj in added.values():
                obj.hide_render = not after
            path = OUT / f"{'after' if after else 'before'}-{tag}.png"
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True)
            views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    open_baseline()
    original = accepted_fingerprints(BASE.parent / "stage290", BASE_SHA)
    visible = {o.name: o.hide_render for o in bpy.data.objects}
    record = read(OUT / "audit.json")
    component = ROOT / record["componentPath"]
    assert sha(component) == record["componentSha256"]
    assert sha(Path(__file__)) == record["authoringScriptSha256"]
    assert all(
        sha(ROOT / path) == digest for path, digest in record["sourceHashes"].items()
    )
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(record["addedObjects"]) <= set(available.objects)
        selected.objects = record["addedObjects"]
    added = {}
    for obj in selected.objects:
        for index, name in enumerate(record["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[DEST].objects.link(obj)
        added[obj.name] = obj
    update_scene()
    mismatches = [
        n
        for n, v in record["addedFingerprints"].items()
        if object_fingerprint(added[n]) != v
    ]
    assert not mismatches, mismatches
    current = snapshot()
    assert {name: current[name] for name in original} == original
    assert all(
        bpy.data.objects[name].hide_render == value for name, value in visible.items()
    )
    F = frame()
    fit = check_fit(F, added)
    views = render_pair(F, record, added)
    write(
        "fresh-process-verification.json",
        {
            "status": "passed-bounded-saved-watkins-entrance",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "componentSha256": record["componentSha256"],
            "fit": fit,
            "unchangedSourceObjects": len(original),
            "views": views,
        },
    )
    print("LRB saved component passed", fit, flush=True)


if __name__ == "__main__":
    build()

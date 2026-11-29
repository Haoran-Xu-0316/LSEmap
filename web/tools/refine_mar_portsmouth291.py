"""Fit the photographed MAR Portsmouth Street vent stacks and hall seating."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import accepted_fingerprints, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v290.blend"
BASE_SHA = "e136b6e512ba1967e56b7d966aea4a09210580494f16a644df07e99f1de3de7f"
OUT = NATIVE / "mar-portsmouth291"
GUIDE = NATIVE / "mar-registration217/component-plan.json"
PHOTOS = ROOT / "data/collections/campus-photo-evidence-2026"
REFERENCES = {
    "mar-george-iv-glazing-2026-09.jpg": "https://www.flickr.com/photos/199177136@N04/55587234571/",
    "mar-great-hall-window-seating-2026-09.jpg": "https://www.flickr.com/photos/199177136@N04/55587645845/",
}
EXTERIOR = "MAR_EXTERIOR"
HALL = "MAR_PUBLIC_INTERIOR_study"
PANE = "MAR217_ground_glass_panes"
MULLIONS = "MAR217_ground_mullions"
GLASS = "MAR291_Portsmouth_ground_glass_panes"
FRAMES = "MAR291_Portsmouth_vent_frames"
SEATS = "MAR291_Great_Hall_timber_powered_seats"
UP = Vector((0, 0, 1))
VENT_WIDTH = 0.42
FRAME_WIDTH = 0.052
END_SETBACK = 0.035
SLATS = 11
BENCH_STARTS = (10.75, 14.15)
FLOOR_Z = 0.125


class Frontage:
    """The retained glazing edge from its east return toward Kingsway."""

    def __init__(self):
        points = read(GUIDE)["guide"]
        self.start = Vector((*points[-1], 0))
        edge = Vector((*points[0], 0)) - self.start
        self.length = edge.length
        self.along = edge.normalized()
        self.outward = UP.cross(self.along)

    def world(self, along, depth, height):
        return self.start + along * self.along - depth * self.outward + height * UP

    def measure(self, point):
        relative = point - self.start
        return relative.dot(self.along), -relative.dot(self.outward), point.z


class MeshBatch:
    def __init__(self, frontage):
        self.frontage = frontage
        self.vertices = []
        self.faces = []
        self.materials = []

    def face(self, vertices, finish):
        first = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.append(tuple(range(first, first + len(vertices))))
        self.materials.append(finish)

    def surface(self, points, finish=0):
        self.face([self.frontage.world(*point) for point in points], finish)

    def box(self, start, end, near, far, bottom, top, finish=0):
        points = [
            (start, near, bottom),
            (end, near, bottom),
            (end, far, bottom),
            (start, far, bottom),
            (start, near, top),
            (end, near, top),
            (end, far, top),
            (start, far, top),
        ]
        for indices in (
            (0, 1, 2, 3),
            (4, 7, 6, 5),
            (0, 4, 5, 1),
            (1, 5, 6, 2),
            (2, 6, 7, 3),
            (3, 7, 4, 0),
        ):
            self.surface([points[i] for i in indices], finish)

    def finish(self, name, material_names, owner):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for material in material_names:
            mesh.materials.append(bpy.data.materials[material])
        for polygon, finish in zip(mesh.polygons, self.materials):
            polygon.material_index = finish
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.data.collections[owner].objects.link(obj)
        obj["destinationCollection"] = owner
        if owner == EXTERIOR:
            obj["publicInteriorComponent"] = True
        return obj


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    source = bpy.data.objects[PANE]
    expected = accepted_fingerprints(NATIVE / "stage290", BASE_SHA)
    assert object_fingerprint(source) == expected[PANE] and not source.hide_render
    assert [collection.name for collection in source.users_collection] == [EXTERIOR]
    assert not source.data.uv_layers and len(source.data.materials) == 1
    return source


def upper_bays(frontage, source):
    bays = {}
    for polygon in source.data.polygons:
        points = [
            frontage.measure(source.matrix_world @ source.data.vertices[i].co)
            for i in polygon.vertices
        ]
        along, depths, heights = zip(*points)
        if (
            min(heights) > 2.84
            and max(heights) < 6.94
            and max(abs(depth) for depth in depths) < 0.0001
            and min(along) > -0.0001
            and max(along) < frontage.length + 0.0001
        ):
            bays[polygon.index] = (min(along), max(along), min(heights), max(heights))
    assert len(bays) == 22
    assert all(
        abs(start[1] - end[0]) < 0.0001
        for start, end in zip(list(bays.values())[:-1], list(bays.values())[1:])
    )
    return bays


def slat_levels(bottom, top):
    pitch = (top - bottom - 0.14) / SLATS
    for row in range(SLATS):
        low = bottom + 0.07 + (row + 0.10) * pitch
        yield low, low + 0.78 * pitch, low + 0.88 * pitch


def glazing(frontage, source, bays):
    panes, frames = MeshBatch(frontage), MeshBatch(frontage)
    for polygon in source.data.polygons:
        if polygon.index not in bays:
            panes.face(
                [
                    source.matrix_world @ source.data.vertices[i].co
                    for i in polygon.vertices
                ],
                0,
            )
            continue
        left, right, bottom, top = bays[polygon.index]
        divider = right - VENT_WIDTH
        panes.surface(
            [(left, 0, bottom), (left, 0, top), (divider, 0, top), (divider, 0, bottom)]
        )
        frames.box(
            divider - FRAME_WIDTH / 2,
            divider + FRAME_WIDTH / 2,
            -0.057,
            0.066,
            bottom + 0.031,
            top - 0.031,
        )
        inner = divider + FRAME_WIDTH / 2
        outer = right - END_SETBACK
        for low, high, _ in slat_levels(bottom, top):
            panes.surface(
                [
                    (inner, -0.101, low),
                    (inner, 0.067, high),
                    (outer, 0.067, high),
                    (outer, -0.101, low),
                ]
            )
            # Thin aluminium edges frame each single-surface blade.
            frames.surface(
                [
                    (inner, -0.105, low - 0.007),
                    (inner, -0.093, low + 0.011),
                    (outer, -0.093, low + 0.011),
                    (outer, -0.105, low - 0.007),
                ]
            )
            frames.surface(
                [
                    (inner, -0.105, low - 0.007),
                    (outer, -0.105, low - 0.007),
                    (outer, -0.083, low - 0.007),
                    (inner, -0.083, low - 0.007),
                ]
            )
    glass = panes.finish(GLASS, [source.data.materials[0].name], EXTERIOR)
    glass["originalObject"] = PANE
    glass["webGeometrySource"] = source["webGeometrySource"]
    glass["singleSurfaceGlazing"] = True
    glass["photoRegistration"] = "Portsmouth Street edge across from George IV"
    metal = bpy.data.objects[MULLIONS].data.materials[0].name
    return glass, frames.finish(FRAMES, [metal], EXTERIOR)


def hall_seating(frontage):
    from math import cos, pi, sin

    batch = MeshBatch(frontage)
    for start in BENCH_STARTS:
        end = start + 2.35
        batch.box(start + 0.075, end - 0.075, 2.18, 2.91, FLOOR_Z - 0.002, 0.195, 3)
        batch.box(start, end, 2.08, 3.00, 0.195, 0.425)
        batch.box(start + 0.042, end - 0.042, 2.12, 2.92, 0.425, 0.495, 1)
        batch.box(start + 0.30, start + 1.38, 2.855, 2.988, 0.423, 0.94)
        for centre in (start + 0.39, end - 0.39):
            angles = [2 * pi * i / 12 for i in range(12)]
            rings = [
                [
                    (centre + radius * cos(angle), depth, 0.32 + radius * sin(angle))
                    for angle in angles
                ]
                for radius, depth in ((0.039, 2.074), (0.030, 2.071))
            ]
            for i in range(12):
                j = (i + 1) % 12
                batch.surface([rings[0][i], rings[1][i], rings[1][j], rings[0][j]], 2)
            batch.surface([(x, 2.074, z) for x, _, z in reversed(rings[1])], 3)
    result = batch.finish(
        SEATS, ["MAR_D3_wood", "MAR_D3_red", "MAR_D3_metal", "D2_black.001"], HALL
    )
    result["placementEvidence"] = (
        "Two photographed powered timber seating modules; movable positions and profiles estimated"
    )
    return result


def mesh_tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ vertex.co for vertex in obj.data.vertices],
        [tuple(polygon.vertices) for polygon in obj.data.polygons],
    )


def check_fit(frontage, source, glass, frames, seats, bays):
    replacement = mesh_tree(glass)
    original = mesh_tree(source)
    trim = mesh_tree(frames)
    windows = 0
    openings = 0
    for left, right, bottom, top in bays.values():
        divider = right - VENT_WIDTH
        for height in (0.65, 1.55, 2.51):
            ray_origin = frontage.world((left + right) / 2, -0.6, height)
            a = original.ray_cast(ray_origin, -frontage.outward, 1.1)
            b = replacement.ray_cast(ray_origin, -frontage.outward, 1.1)
            assert (
                a[0] is not None and b[0] is not None and (a[0] - b[0]).length < 0.0001
            )
            windows += 1
        for low, high, opening in slat_levels(bottom, top):
            t = right - VENT_WIDTH / 2
            start = frontage.world(t, -0.5, (low + high) / 2)
            assert replacement.ray_cast(start, -frontage.outward, 1.0)[0] is not None
            gap = frontage.world(t, -0.5, opening)
            assert replacement.ray_cast(gap, -frontage.outward, 1.0)[0] is None
            assert trim.ray_cast(gap, -frontage.outward, 1.0)[0] is None
            openings += 1
        head = frontage.world(divider, -0.5, (bottom + top) / 2)
        assert trim.ray_cast(head, -frontage.outward, 1.0)[0] is not None

    floor = [
        mesh_tree(bpy.data.objects[f"MAR_terrazzo_triangle_{i}"]) for i in range(3)
    ]
    seating = mesh_tree(seats)
    support_points = 0
    for left in BENCH_STARTS:
        for offset in (0.12, 0.55, 1.17, 1.69, 2.20):
            for depth in (2.21, 2.55, 2.88):
                point = frontage.world(left + offset, depth, -0.03)
                heights = [
                    tree.ray_cast(point + UP * 0.3, -UP, 0.4)[0] for tree in floor
                ]
                assert any(
                    hit is not None and abs(hit.z - FLOOR_Z) < 0.0001 for hit in heights
                )
                assert seating.ray_cast(point, UP, 0.24)[0] is not None
                support_points += 1
    return {
        "ventStacks": len(bays),
        "ventSlats": len(bays) * SLATS,
        "clearGapRays": openings,
        "unchangedLowerGlazingRays": windows,
        "registeredFloorSupportRays": support_points,
    }


def build():
    source = open_source()
    frontage = Frontage()
    bays = upper_bays(frontage, source)
    glass, frames = glazing(frontage, source, bays)
    seats = hall_seating(frontage)
    additions = [glass, frames, seats]
    bpy.context.view_layer.update()
    proof = check_fit(frontage, source, glass, frames, seats, bays)
    added_triangles = 0
    for obj in additions:
        obj.data.calc_loop_triangles()
        added_triangles += len(obj.data.loop_triangles)
    source.data.calc_loop_triangles()
    delta = added_triangles - len(source.data.loop_triangles)
    assert delta < 2200
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    bpy.data.libraries.write(
        str(component), set(additions), fake_user=True, compress=True
    )
    bindings = {
        obj.name: [material.name for material in obj.data.materials]
        for obj in additions
    }
    source_hashes = {
        str(path.relative_to(ROOT)): sha(path)
        for path in (
            GUIDE,
            *(PHOTOS / name for name in REFERENCES),
        )
    }
    write(
        OUT / "audit.json",
        {
            "building": "MAR",
            "version": 291,
            "baselineSha256": BASE_SHA,
            "componentPath": str(component.relative_to(ROOT)),
            "componentSha256": sha(component),
            "destinationCollection": EXTERIOR,
            "scope": "Portsmouth Street's upper natural-ventilation stacks and two powered timber seats in the Great Hall",
            "addedObjects": [obj.name for obj in additions],
            "archivedObjects": [PANE],
            "changedObjects": [],
            "newMaterials": 0,
            "newImages": 0,
            "replacementMaterialBindings": bindings,
            "webGeometrySources": {GLASS: source["webGeometrySource"]},
            "addedObjectFingerprints": {
                obj.name: object_fingerprint(obj) for obj in additions
            },
            "originalMaterialGraphs": {
                name: material_fingerprint(bpy.data.materials[name])
                for names in bindings.values()
                for name in names
            },
            "opticalMaterial": source.data.materials[0].name,
            "fit": proof,
            "trianglesDelta": delta,
            "retainedOriginalGlassFaces": len(source.data.polygons) - len(bays),
            "placement": {
                "ventSide": "Portsmouth Street opposite George IV",
                "frontageLengthM": frontage.length,
                "bayAxes": "Retained approximate as-built ground-plan registration",
                "seatPositions": "Estimated movable placement within the photographed frontage",
            },
            "sourceHashes": source_hashes,
            "sources": [
                *[
                    {
                        "captureMonth": "2026-09",
                        "url": url,
                        "local": str((PHOTOS / name).relative_to(ROOT)),
                    }
                    for name, url in REFERENCES.items()
                ],
                {
                    "captureDate": "2026-09-18",
                    "url": "https://www.shutterstock.com/image-photo/london-uk-sep-18-2026-pedestrianised-2846340009",
                },
                {
                    "url": "https://www.gig.at/en/project/london-school-of-economics/",
                    "evidence": "Façade contractor confirms automatic vents",
                },
            ],
            "limitations": "Blade count per retained aperture, openings, frame depths and furniture positions are photographic estimates. The street reference supports the repeated westward pattern; full concealed bay count has not been independently surveyed.",
        },
    )
    print("MAR291_COMPONENT_SAVED", proof, delta, flush=True)


def make_review(frontage):
    scene = bpy.data.scenes.new("MAR291_matched_daylight_review")
    for name in (EXTERIOR, HALL, "LCH_EXTERIOR", "POR_EXTERIOR", "00_SITE"):
        scene.collection.children.link(bpy.data.collections[name])
    scene.world = bpy.data.worlds.new("MAR291_review_sky")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.45,
        0.56,
        0.68,
        1,
    )
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.40
    sun = bpy.data.lights.new("MAR291_review_sun", "SUN")
    sun.energy = 1.7
    sun.angle = 0.2
    lamp = bpy.data.objects.new("MAR291_review_sun", sun)
    scene.collection.objects.link(lamp)
    lamp.rotation_euler = (
        (-frontage.outward + 0.3 * frontage.along - UP)
        .to_track_quat("-Z", "Y")
        .to_euler()
    )
    fill = bpy.data.lights.new("MAR291_interior_fill", "AREA")
    fill.energy = 430
    fill.specular_factor = 0
    fill.shape = "DISK"
    fill.size = 7
    lamp = bpy.data.objects.new("MAR291_interior_fill", fill)
    scene.collection.objects.link(lamp)
    lamp.location = frontage.world(13, 5, 5.65)
    lamp.rotation_euler = (
        (frontage.world(13, 0.5, 2) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    )
    camera = bpy.data.objects.new(
        "MAR291_review_camera", bpy.data.cameras.new("MAR291_review_camera")
    )
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 840
    scene.render.resolution_y = 610
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    return scene, camera


def verify_and_render():
    source = open_source()
    frontage = Frontage()
    bays = upper_bays(frontage, source)
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert (
        sha(component) == audit["componentSha256"]
        and audit["baselineSha256"] == BASE_SHA
    )
    for path, digest in audit["sourceHashes"].items():
        assert sha(ROOT / path) == digest
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    objects = {obj.name: obj for obj in selected.objects}
    for name, obj in objects.items():
        for index, material in enumerate(audit["replacementMaterialBindings"][name]):
            obj.data.materials[index] = bpy.data.materials[material]
        bpy.data.collections[obj["destinationCollection"]].objects.link(obj)
    bpy.context.view_layer.update()
    for name, obj in objects.items():
        assert object_fingerprint(obj) == audit["addedObjectFingerprints"][name]
    for name, digest in audit["originalMaterialGraphs"].items():
        assert material_fingerprint(bpy.data.materials[name]) == digest
    assert (
        check_fit(
            frontage, source, objects[GLASS], objects[FRAMES], objects[SEATS], bays
        )
        == audit["fit"]
    )
    scene, camera = make_review(frontage)
    # Apply the same lightweight opacity treatment as the browser exporter
    # to both comparison views. The persisted component keeps its native graph.
    preview_glass = bpy.data.materials[audit["opticalMaterial"]]
    preview_shader = preview_glass.node_tree.nodes["Principled BSDF"]
    preview_shader.inputs["Alpha"].default_value = float(preview_glass["webOpacity"])
    preview_shader.inputs["Transmission Weight"].default_value = 0
    preview_glass.surface_render_method = "DITHERED"
    views = {}
    for label, corner, target, focal in (
        ("hall", (16.2, 7.9, 1.85), (12.75, 0.1, 2.45), 25),
        ("street", (8.35, -6.1, 2.1), (12.5, 0.0, 4.1), 32),
    ):
        camera.location = frontage.world(*corner)
        camera.rotation_euler = (
            (frontage.world(*target) - camera.location)
            .to_track_quat("-Z", "Y")
            .to_euler()
        )
        camera.data.lens = focal
        for after in (False, True):
            source.hide_render = after
            for obj in objects.values():
                obj.hide_render = not after
            path = OUT / f"{label}-{'after' if after else 'before'}.png"
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert sha(BASE) == BASE_SHA
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-saved-matched-component",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "componentSha256": audit["componentSha256"],
            "fit": audit["fit"],
            "unchangedNeutralGlazingMaterial": audit["opticalMaterial"],
            "reviewOpacityEquivalentToWeb": float(preview_glass["webOpacity"]),
            "views": views,
        },
    )
    print("MAR291_COMPONENT_REOPENED", audit["fit"], flush=True)


if __name__ == "__main__":
    build()

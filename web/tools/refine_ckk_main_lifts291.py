"""Reconstruct the photographed two-level CKK main lift frontage."""

import sys
from math import atan, cos, degrees, radians, sin
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import (
    accepted_fingerprints,
    object_fingerprint,
    set_layer_hidden,
)
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/LSE_campus_detailed_v290.blend"
BASE_SHA = "e136b6e512ba1967e56b7d966aea4a09210580494f16a644df07e99f1de3de7f"
OUT = ROOT / "result/blender/ckk-main-lifts291"
COLLECTION = "CKK_PUBLIC_INTERIOR_study"
PHOTO = ROOT / "data/collections/exteriors/images/ckk_grimshaw_014.jpg"
PHOTO_SHA = "c73d39b95c6f87c0f52160d02c622c0538d1946a95d0a16116f282d715c3a396"
PREFIX = "CKK291_"
CENTRE = Vector((-110.49102024587766, 77.56014819690478, 0))
RIGHT = Vector((cos(radians(22)), sin(radians(22)), 0))
INWARD = Vector((-RIGHT.y, RIGHT.x, 0))
UP = Vector((0, 0, 1))
CENTRES = (-3.6, -1.2, 1.2, 3.6)
OPENING = 1.18
CAR_WIDTH, CAR_DEPTH = 1.55, 2.15
DOOR_HEIGHT = 2.06
BANK_HALF = 5.98
DOOR_PLANE = 13.759
CAR_FRONT = 13.906
BRONZE = "CKK291_satin_bronze"
PIER = "CKK291_warm_grey_pier"
GLASS = "CKK_GLASS164_clear_atrium"
WALL = "CKK_rear_atrium_wall"
REAR_BATCHES = ("CKK_rear_glazed_panels", "CKK_rear_glazing_mullions")
CAMERA_TARGET = (0.05, 13.35, 5.13)
OLD_DOORS = (
    "CKK_entrance_door_glazing",
    "CKK_entrance_door_frames",
    "CKK_entrance_door_toprail",
    "CKK_entrance_door_pull_handles",
)
ARCHIVED = (WALL, *REAR_BATCHES, *OLD_DOORS)
FACES = (
    (0, 3, 2, 1),
    (4, 5, 6, 7),
    (0, 1, 5, 4),
    (1, 2, 6, 5),
    (2, 3, 7, 6),
    (3, 0, 4, 7),
)


def local(point):
    displacement = point - CENTRE
    return Vector((displacement.dot(RIGHT), displacement.dot(INWARD), point.z))


def world(x, y, z):
    return CENTRE + RIGHT * x + INWARD * y + UP * z


def local_vertices(obj):
    return [local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]


def levels():
    deck = local_vertices(bpy.data.objects["CKK_raised_public_deck"])
    deck_boards = local_vertices(bpy.data.objects["CKK_raised_deck_boards"])
    bridge = local_vertices(bpy.data.objects["CKK_cross_gallery_finish"])
    slabs = local_vertices(bpy.data.objects["CKK_cross_gallery_slabs"])
    result = (
        (
            max(p.z for p in deck_boards),
            max(p.y for p in deck),
            min(p.z for p in slabs),
        ),
        (
            max(p.z for p in bridge if p.z < 6),
            max(p.y for p in bridge),
            min(p.z for p in slabs if p.z > 8),
        ),
    )
    registered = ((1.858, 13.700, 5.190), (5.5935, 13.650, 9.190))
    assert all(
        abs(a - b) < 0.00005
        for pair, expected in zip(result, registered)
        for a, b in zip(pair, expected)
    )
    return registered


class Assembly:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.materials = []

    def face(self, corners, faces, material):
        first = len(self.vertices)
        self.vertices.extend(world(*point) for point in corners)
        self.faces.extend(tuple(first + index for index in face) for face in faces)
        self.materials.extend([material] * len(faces))

    def box(self, x0, x1, y0, y1, z0, z1, material):
        assert x0 < x1 and y0 < y1 and z0 < z1
        self.face(
            (
                (x0, y0, z0),
                (x1, y0, z0),
                (x1, y1, z0),
                (x0, y1, z0),
                (x0, y0, z1),
                (x1, y0, z1),
                (x1, y1, z1),
                (x0, y1, z1),
            ),
            FACES,
            material,
        )

    def pane(self, x0, x1, y, z0, z1):
        self.face(
            ((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)), ((0, 1, 2, 3),), GLASS
        )

    def finish(self, role):
        object_name = PREFIX + role
        mesh = bpy.data.meshes.new(object_name)
        mesh.from_pydata(self.vertices, [], self.faces)
        names = list(dict.fromkeys(self.materials))
        slots = {name: index for index, name in enumerate(names)}
        for name in names:
            mesh.materials.append(bpy.data.materials[name])
        for face, name in zip(mesh.polygons, self.materials, strict=True):
            face.material_index = slots[name]
        mesh.update()
        assert not mesh.validate(verbose=False)
        obj = bpy.data.objects.new(object_name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        obj["destinationCollection"] = COLLECTION
        return obj


def material(name, color, metal, roughness):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.diffuse_color = color
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = color
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = roughness
    return material


def retain_surrounding_glazing(source_name):
    """Remove only whole glass or mullion islands behind the new bank."""
    source = bpy.data.objects[source_name]
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = PREFIX + source_name.removeprefix("CKK_") + "_retained"
    point_by_index = local_vertices(source)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    mesh.verts.ensure_lookup_table()
    # The old border mullions sit just outside the outer glazed bays.
    cutoff = BANK_HALF if source_name == REAR_BATCHES[0] else 5.9
    targets = {
        vertex.index
        for vertex in mesh.verts
        if abs(point_by_index[vertex.index].x) < cutoff
        and point_by_index[vertex.index].z < 9.05
    }
    assert targets and all(
        (edge.verts[0].index in targets) == (edge.verts[1].index in targets)
        for edge in mesh.edges
    )
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in targets], context="VERTS")
    mesh.to_mesh(obj.data)
    mesh.free()
    assert len(obj.data.vertices) == len(source.data.vertices) - len(targets)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj["originalObject"] = source_name
    obj["destinationCollection"] = COLLECTION
    return obj


def bounded_wall():
    points = local_vertices(bpy.data.objects[WALL])
    extent = tuple(
        (min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)
    )
    assert all(
        abs(a - b) < 0.00005
        for given, expected in zip(extent, ((-15, 15), (13.9, 14.1), (0, 14)))
        for a, b in zip(given, expected)
    )
    wall = Assembly()
    for x0, x1, z0, z1 in (
        (-15, -BANK_HALF, 0, 14),
        (BANK_HALF, 15, 0, 14),
        (-BANK_HALF, BANK_HALF, 0, 1.84),
        (-BANK_HALF, BANK_HALF, 9.185, 14),
    ):
        wall.box(x0, x1, 13.9, 14.1, z0, z1, "ATRIA_cream")
    obj = wall.finish("rear_wall_with_lift_recess")
    obj["originalObject"] = WALL
    return obj


def landing_bank():
    steel = "ATRIA_aluminium"
    frame, glazing, thresholds, cars, car_floors = (Assembly() for _ in range(5))
    for level, (floor, edge, soffit) in enumerate(levels()):
        head = floor + DOOR_HEIGHT
        for x0, x1 in ((-BANK_HALF, -4.86), (4.86, BANK_HALF)):
            frame.box(x0, x1, 13.72, 14.12, floor, soffit - 0.008, PIER)
        for x in CENTRES:
            left, right = x - OPENING / 2, x + OPENING / 2
            # The architectural photograph shows dark jambs and a display
            # set into a shallow horizontal head below full-height glazing.
            for x0, x1 in ((left - 0.047, left), (right, right + 0.047)):
                frame.box(x0, x1, 13.716, 13.83, floor, head, BRONZE)
            frame.box(
                left - 0.047, right + 0.047, 13.716, 13.845, head, head + 0.182, BRONZE
            )
            frame.box(
                x - 0.125,
                x + 0.125,
                13.706,
                13.717,
                head + 0.062,
                head + 0.118,
                "ATRIA_display",
            )
            call_x = left - 0.16
            frame.box(
                call_x - 0.033,
                call_x + 0.033,
                13.701,
                13.744,
                floor + 0.973,
                floor + 1.061,
                steel,
            )
            frame.box(
                call_x - 0.014,
                call_x + 0.014,
                13.694,
                13.702,
                floor + 1.004,
                floor + 1.034,
                "ATRIA_display",
            )
            for x0, x1 in ((left + 0.006, x - 0.002), (x + 0.002, right - 0.006)):
                glazing.pane(x0, x1, DOOR_PLANE, floor + 0.017, head - 0.009)
            frame.box(
                x - 0.009,
                x + 0.009,
                13.748,
                13.777,
                floor + 0.014,
                head - 0.002,
                BRONZE,
            )
            for dx in (-1, 1):
                side = x + dx * 0.91
                frame.box(
                    side - 0.03,
                    side + 0.03,
                    13.738,
                    13.846,
                    floor,
                    soffit - 0.009,
                    steel,
                )
            glazing.pane(x - 0.88, x + 0.88, 13.772, head + 0.183, soffit - 0.028)
            glazing.pane(x - 0.88, left - 0.048, 13.772, floor + 0.031, head + 0.182)
            glazing.pane(right + 0.048, x + 0.88, 13.772, floor + 0.031, head + 0.182)
            thresholds.box(
                left - 0.014, right + 0.014, edge, 13.90, floor - 0.055, floor, steel
            )
        for x in (-2.4, 2.4):
            frame.box(
                x - 0.050,
                x + 0.050,
                13.782,
                13.944,
                floor,
                soffit - 0.008,
                "ATRIA_white",
            )
        for car_index, x in enumerate(CENTRES):
            if car_index % 2 != level:
                continue
            car_left, car_right = x - CAR_WIDTH / 2, x + CAR_WIDTH / 2
            car_back = CAR_FRONT + CAR_DEPTH
            car_floors.box(
                car_left,
                car_right,
                CAR_FRONT,
                car_back,
                floor - 0.1,
                floor,
                "ATRIA_dark_rail",
            )
            cars.box(
                car_left - 0.052,
                car_right + 0.052,
                CAR_FRONT - 0.049,
                car_back + 0.049,
                floor + 2.226,
                floor + 2.318,
                steel,
            )
            # A static display places each of the four cars at one landing.
            # Opposite glazed doors can be seen beyond the landing leaves.
            for x0, x1 in (
                (car_left + 0.006, x - 0.003),
                (x + 0.003, car_right - 0.006),
            ):
                glazing.pane(x0, x1, car_back, floor + 0.03, floor + 2.16)
            for xx in (car_left, car_right):
                for yy in (CAR_FRONT, car_back):
                    cars.box(
                        xx - 0.029,
                        xx + 0.029,
                        yy - 0.041,
                        yy + 0.041,
                        floor,
                        floor + 2.226,
                        BRONZE,
                    )
                glazing.face(
                    (
                        (xx, CAR_FRONT, floor + 0.08),
                        (xx, car_back, floor + 0.08),
                        (xx, car_back, floor + 2.16),
                        (xx, CAR_FRONT, floor + 2.16),
                    ),
                    ((0, 1, 2, 3),),
                    GLASS,
                )
            cars.box(
                car_left - 0.015,
                car_right + 0.015,
                car_back - 0.031,
                car_back + 0.031,
                floor + 2.16,
                floor + 2.225,
                BRONZE,
            )
    shaft_depth = CAR_FRONT + CAR_DEPTH + 0.22
    # Only the visible shaft section is formed. The rear closing plane makes
    # the pocket finite and prevents the unmodelled rear floors from showing.
    frame.box(
        -BANK_HALF, BANK_HALF, shaft_depth, shaft_depth + 0.103, 1.84, 9.185, PIER
    )
    frame.box(-BANK_HALF, -BANK_HALF + 0.09, 14.099, shaft_depth, 1.84, 9.185, PIER)
    frame.box(BANK_HALF - 0.09, BANK_HALF, 14.099, shaft_depth, 1.84, 9.185, PIER)
    for x in CENTRES:
        for rail_x in (x - 0.99, x + 0.99):
            frame.box(
                rail_x - 0.026,
                rail_x + 0.026,
                shaft_depth - 0.102,
                shaft_depth,
                1.85,
                9.183,
                steel,
            )
    return [
        frame.finish("lift_landing_frames"),
        glazing.finish("glazed_lift_doors_and_car_sides"),
        thresholds.finish("flush_lift_sills"),
        cars.finish("visible_lift_car_frames"),
        car_floors.finish("lift_car_floors"),
    ]


def geometry_tree(objects):
    points, triangles = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        offset = len(points)
        points.extend(local_vertices(obj))
        triangles.extend(
            tuple(offset + index for index in tri.vertices)
            for tri in obj.data.loop_triangles
        )
    return BVHTree.FromPolygons(points, triangles, all_triangles=True)


def check_fit():
    frame, glass, sills, cars = (
        bpy.data.objects[PREFIX + name]
        for name in (
            "lift_landing_frames",
            "glazed_lift_doors_and_car_sides",
            "flush_lift_sills",
            "lift_car_floors",
        )
    )
    floor_probes = [
        sills,
        bpy.data.objects["CKK_cross_gallery_finish"],
        bpy.data.objects["CKK_raised_public_deck"],
    ]
    floor_probes.extend(
        obj
        for obj in bpy.data.collections[COLLECTION].objects
        if obj.name.startswith("CKK_raised_deck_boards")
    )
    tread = geometry_tree(floor_probes)
    glazed = geometry_tree([glass])
    jambs = geometry_tree([frame])
    car_points = local_vertices(cars)
    assert len(car_points) == 32
    for i in range(0, len(car_points), 8):
        points = car_points[i : i + 8]
        assert (
            abs(max(p.x for p in points) - min(p.x for p in points) - CAR_WIDTH)
            < 0.00002
        )
        assert (
            abs(max(p.y for p in points) - min(p.y for p in points) - CAR_DEPTH)
            < 0.00002
        )
    panes, support, gaps = 0, 0, []
    for floor, edge, _ in levels():
        for x in CENTRES:
            for dx in (-0.32, -0.14, 0.14, 0.32):
                for y in (
                    edge - 0.04,
                    edge - 0.007,
                    edge + 0.004,
                    edge + 0.035,
                    DOOR_PLANE + 0.035,
                ):
                    intersection, *_ = tread.ray_cast(
                        Vector((x + dx, y, floor + 0.15)), -UP, 0.22
                    )
                    assert (
                        intersection is not None and abs(intersection.z - floor) < 0.019
                    ), (x, y, intersection)
                    support += 1
                start = Vector((x + dx, 13.687, floor + 1.27))
                panel, *_ = glazed.ray_cast(start, Vector((0, 1, 0)), 0.8)
                behind, *_ = jambs.ray_cast(start, Vector((0, 1, 0)), 0.8)
                assert panel is not None and abs(panel.y - DOOR_PLANE) < 0.00004
                assert behind is None, (x, floor, behind)
                panes += 1
            hits = []
            for sign in (-1, 1):
                hit, *_ = jambs.ray_cast(
                    Vector((x + sign * 0.1, DOOR_PLANE, floor + 1.25)),
                    Vector((sign, 0, 0)),
                    0.53,
                )
                assert hit is not None
                hits.append(hit.x)
            gaps.append(hits[1] - hits[0])
    assert all(abs(gap - OPENING) < 0.00003 for gap in gaps)
    return {
        "measuredClearWidthsM": [round(gap, 5) for gap in gaps],
        "verifiedCarFloors": len(car_points) // 8,
        "landingSupportRays": support,
        "glazedSightlines": panes,
    }


def open_source():
    assert sha(BASE) == BASE_SHA and sha(PHOTO) == PHOTO_SHA
    if Path(bpy.data.filepath) != BASE:
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    original = accepted_fingerprints(BASE.parent / "stage290", BASE_SHA)
    protected = {
        obj.name
        for collection_name in (COLLECTION, "CKK_EXTERIOR")
        for obj in bpy.data.collections[collection_name].all_objects
    }
    current = {name: object_fingerprint(bpy.data.objects[name]) for name in protected}
    assert all(fingerprint == original[name] for name, fingerprint in current.items())
    for name in ARCHIVED:
        obj = bpy.data.objects[name]
        assert not obj.hide_render and [c.name for c in obj.users_collection] == [
            COLLECTION
        ]
    return current


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    destination = OUT / "component.blend"
    assert not destination.exists()
    material(BRONZE, (0.159, 0.123, 0.079, 1), 0.68, 0.32)
    material(PIER, (0.153, 0.145, 0.123, 1), 0, 0.64)
    component = [
        bounded_wall(),
        *(retain_surrounding_glazing(n) for n in REAR_BATCHES),
        *landing_bank(),
    ]
    bpy.context.view_layer.update()
    fit = check_fit()
    bpy.data.libraries.write(
        str(destination), set(component), fake_user=True, compress=True
    )
    for obj in component:
        obj.data.calc_loop_triangles()
    archived = [bpy.data.objects[name] for name in ARCHIVED]
    for obj in archived:
        obj.data.calc_loop_triangles()
    record = {
        "version": 291,
        "building": "CKK",
        "baseline": str(BASE.relative_to(ROOT)),
        "baselineSha256": BASE_SHA,
        "componentPath": str(destination.relative_to(ROOT)),
        "componentSha256": sha(destination),
        "destinationCollection": COLLECTION,
        "addedObjects": [obj.name for obj in component],
        "archivedObjects": list(ARCHIVED),
        "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in component},
        "replacementMaterialBindings": {
            obj.name: [m.name for m in obj.data.materials] for obj in component
        },
        "newMaterialGraphs": {
            name: material_fingerprint(bpy.data.materials[name])
            for name in (BRONZE, PIER)
        },
        "sourceHashes": {str(PHOTO.relative_to(ROOT)): PHOTO_SHA},
        "sources": [
            {
                "url": "https://grimshaw.global/projects/education-and-science/london-school-of-economics-new-academic-building/",
                "evidence": "Built photograph 014 shows the two visible rows, glazed transoms, warm metal rails, dark end piers and retained crossing gallery.",
            },
            {
                "url": "https://www.accessable.co.uk/london-school-of-economics/access-guides/cheng-kin-ku-building",
                "evidence": "Main lift survey records four identical lifts, 1.18m clear openings, 1.55×2.15m cabins and separate entry/exit doors.",
            },
        ],
        "fit": fit,
        "meshTriangles": sum(len(obj.data.loop_triangles) for obj in component),
        "archivedTriangles": sum(len(obj.data.loop_triangles) for obj in archived),
        "scope": "Two visible CKK atrium main-lift landings. Thresholds follow native floor edges. Jamb and pier finishes, heights, shaft enclosure, and static car positions are photograph-guided display estimates. The shafts terminate outside the two observed landings, with no additional routes or floors.",
    }
    write(OUT / "audit.json", record)
    print("CKK291_SAVED", fit, flush=True)


def review_scene():
    scene = bpy.data.scenes.new("CKK291_Lift_Review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("CKK291_Review_Environment")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.70,
        0.81,
        1,
        1,
    )
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.44
    camera = bpy.data.objects.new(
        "Lift bank matched view", bpy.data.cameras.new("Lift bank matched view")
    )
    scene.collection.objects.link(camera)
    camera.location = world(-3.1, -1.3, 4.48)
    camera.rotation_euler = (
        (world(*CAMERA_TARGET) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    camera.data.lens = 38
    scene.camera = camera
    for name, x, y, z, power, size in (
        ("Roof diffuse light", 1, 4, 12.8, 2800, 10),
        ("Atrium bounce", -1, 5.7, 5.02, 1000, 8),
    ):
        lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        scene.collection.objects.link(lamp)
        lamp.location = world(x, y, z)
        lamp.rotation_euler = (
            (world(0, 13, 4.4) - lamp.location).to_track_quat("-Z", "Y").to_euler()
        )
        lamp.data.energy = power
        lamp.data.shape = "DISK"
        lamp.data.size = size
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 860, 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    return scene


def apply_review_glass():
    """Preview the retained real-time opacity without altering the saved component."""
    installed = bpy.data.materials[GLASS]
    preview = installed.copy()
    preview.name = PREFIX + "review_glass"
    shader = preview.node_tree.nodes["Principled BSDF"]
    opacity = float(installed["webOpacity"])
    shader.inputs["Alpha"].default_value = opacity
    shader.inputs["Transmission Weight"].default_value = 0
    preview.surface_render_method = "BLENDED"
    for obj in bpy.data.collections[COLLECTION].objects:
        for slot in obj.material_slots:
            if slot.material == installed:
                slot.link = "OBJECT"
                slot.material = preview
    return opacity


def review():
    original = open_source()
    report = read(OUT / "audit.json")
    component = ROOT / report["componentPath"]
    assert sha(component) == report["componentSha256"]
    original_materials = {
        n: material_fingerprint(m) for n, m in bpy.data.materials.items()
    }
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(report["addedObjects"]) <= set(available.objects)
        selected.objects = report["addedObjects"]
    for obj in selected.objects:
        for index, name in enumerate(report["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    bpy.context.view_layer.update()
    for name in ARCHIVED:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name], True)
    assert {obj.name: object_fingerprint(obj) for obj in selected.objects} == report[
        "addedFingerprints"
    ]
    assert {
        name: object_fingerprint(bpy.data.objects[name]) for name in original
    } == original
    assert all(
        material_fingerprint(bpy.data.materials[name]) == expected
        for name, expected in original_materials.items()
    )
    assert all(
        material_fingerprint(bpy.data.materials[name]) == value
        for name, value in report["newMaterialGraphs"].items()
    )
    assert (fit := check_fit()) == report["fit"]
    scene = review_scene()
    opacity = apply_review_glass()
    print("CKK291_REOPENED_GEOMETRY", fit, flush=True)
    views = {}
    for label, after in (("before", False), ("after", True)):
        for name in ARCHIVED:
            bpy.data.objects[name].hide_render = after
        for obj in selected.objects:
            obj.hide_render = not after
        path = OUT / f"{label}-lift-bank.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-bounded-saved-lift-bank",
            "freshBlenderProcess": True,
            "sourceModelSha256": BASE_SHA,
            "componentSha256": sha(component),
            "originalObjectsProtected": len(original),
            "originalMaterialGraphsProtected": len(original_materials),
            "fit": fit,
            "camera": {
                "positionBlender": list(scene.camera.location),
                "targetBlender": list(world(*CAMERA_TARGET)),
                "verticalFieldOfViewDegrees": degrees(
                    2
                    * atan(
                        scene.camera.data.sensor_width
                        * scene.render.resolution_y
                        / (2 * scene.camera.data.lens * scene.render.resolution_x)
                    )
                ),
            },
            "reviewGlassOpacity": opacity,
            "views": views,
        },
    )
    print("CKK291_REOPENED", fit, flush=True)


if __name__ == "__main__":
    build()

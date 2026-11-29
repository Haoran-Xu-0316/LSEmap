"""Restore the omitted LRB southeast lower-roof safety rail from110AsExisting.

Fixed paths for Blender's Text Editor. This adds a separate component without
changing any accepted object,UV,material graph,visibility or room membership.
The accepted210registration and retained20.24mroof datum remain estimates.
"""

import hashlib
import json
import math
import sys
from itertools import pairwise
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_clm_hongkong_room220 import modifier_payload
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
BASE_SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
OUT = ROOT / "result/blender/lrb284"
COMPONENT = OUT / "lrb284-component.blend"
OWNER = "LRB_EXTERIOR"
PREFIX = "LRB284_lower_roof_"
MATERIAL = "LRB_EXTERIOR210_LRB_V110_roof_rail"
TRACE = [(1272, 1160), (1553, 1062), (1548, 889), (1538, 860), (1521, 416)]
ROOF_Z = 20.24
HEIGHT = 1.10
PITCH = 1.85
SOURCE_PATHS = [
    "data/collections/library-roof-2025/existing-roof-plan.pdf",
    "data/collections/library-roof-2025/existing-se-elevation.pdf",
    "data/collections/library-roof-2025/existing-roof-sections.pdf",
]


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def protected_state():
    metadata = json.loads((ROOT / "web/tools/building-metadata.json").read_text())
    rooms = {
        row["collection"]: sorted(
            obj.name for obj in bpy.data.collections[row["collection"]].all_objects
        )
        for row in metadata["spaces"]
    }
    assert len(rooms) == 35
    return {
        "objects": {obj.name: object_fingerprint(obj) for obj in bpy.data.objects},
        "materials": {
            mat.name: material_fingerprint(mat) for mat in bpy.data.materials
        },
        "visibility": {
            obj.name: [obj.hide_render, obj.hide_viewport] for obj in bpy.data.objects
        },
        "ownership": {
            obj.name: sorted(c.name for c in obj.users_collection)
            for obj in bpy.data.objects
        },
        "modifiers": {
            obj.name: [modifier_payload(m) for m in obj.modifiers]
            for obj in bpy.data.objects
        },
        "rooms": rooms,
        "roomScenes": {
            name: {
                scene.name: sorted(n for n in names if n in scene.objects)
                for scene in bpy.data.scenes
            }
            for name, names in rooms.items()
        },
    }


def check_protected(before):
    after = protected_state()
    for category in ["objects", "visibility", "ownership", "modifiers"]:
        assert all(
            after[category][name] == value for name, value in before[category].items()
        ), category
    assert after["materials"] == before["materials"]
    assert (
        after["rooms"] == before["rooms"]
        and after["roomScenes"] == before["roomScenes"]
    )
    assert len(after["objects"]) == len(before["objects"]) + 3
    return {
        "originalObjects": len(before["objects"]),
        "originalMaterials": len(before["materials"]),
        "independentRooms": len(before["rooms"]),
        "originalGeometryUVBindingsAndModifiersUnchanged": True,
        "originalMaterialGraphsAndVisibilityUnchanged": True,
        "roomMembershipAndIsolationUnchanged": True,
    }


def registration():
    ring = next(
        row
        for row in json.loads((ROOT / "result/blender/site_geometry.json").read_text())[
            "buildings"
        ]
        if row["code"] == "LRB"
    )["rings"][0]
    direction = Vector(ring[7]) - Vector(ring[4])
    angle = math.atan2(direction.y, direction.x) - math.atan2(52, 926)
    shell = bpy.data.objects["LRB_V109_survey_dome_shell"]
    points = [shell.matrix_world @ vertex.co for vertex in shell.data.vertices]
    centre = [
        (min(p[i] for p in points) + max(p[i] for p in points)) / 2 for i in range(2)
    ]
    return {
        "sourcePixelCentre": [993, 629],
        "pixelsPerMetre": 22.5,
        "rotationRadians": angle,
        "nativeCentre": centre,
        "baseDatum": ROOF_Z,
        "basis": "210accepted rigid roof mapping,no refit",
    }


def project(pixel, mapping):
    dx, dy = (pixel[i] - mapping["sourcePixelCentre"][i] for i in range(2))
    angle = mapping["rotationRadians"]
    cx, cy = mapping["nativeCentre"]
    return Vector(
        (
            cx + (math.cos(angle) * dx + math.sin(angle) * dy) / 22.5,
            cy + (math.sin(angle) * dx - math.cos(angle) * dy) / 22.5,
            ROOF_Z,
        )
    )


def tree(objects):
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(
            tuple(offset + index for index in face.vertices)
            for face in obj.data.polygons
        )
    return BVHTree.FromPolygons(vertices, faces)


class Batch:
    def __init__(self, label):
        self.name = PREFIX + label
        self.vertices, self.faces = [], []

    def tube(self, a, b, radius):
        axis = (b - a).normalized()
        helper = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
        u = axis.cross(helper).normalized()
        v = axis.cross(u).normalized()
        start, sides = len(self.vertices), 12
        for point in [a, b]:
            self.vertices.extend(
                point
                + radius
                * (
                    u * math.cos(i * math.tau / sides)
                    + v * math.sin(i * math.tau / sides)
                )
                for i in range(sides)
            )
        self.faces.extend(
            [
                tuple(start + i for i in reversed(range(sides))),
                tuple(start + sides + i for i in range(sides)),
            ]
        )
        self.faces.extend(
            tuple(
                start + index
                for index in [i, (i + 1) % sides, (i + 1) % sides + sides, i + sides]
            )
            for i in range(sides)
        )

    def foot(self, centre, axis):
        normal = Vector((-axis.y, axis.x, 0))
        start = len(self.vertices)
        self.vertices.extend(
            centre + axis * x * 0.07 + normal * y * 0.05 + Vector((0, 0, z * 0.01))
            for x, y, z in [
                (-1, -1, 0),
                (-1, -1, 1),
                (-1, 1, 0),
                (-1, 1, 1),
                (1, -1, 0),
                (1, -1, 1),
                (1, 1, 0),
                (1, 1, 1),
            ]
        )
        self.faces.extend(
            tuple(start + i for i in face)
            for face in [
                (0, 2, 6, 4),
                (1, 5, 7, 3),
                (0, 4, 5, 1),
                (2, 3, 7, 6),
                (0, 1, 3, 2),
                (4, 6, 7, 5),
            ]
        )

    def finish(self):
        mesh = bpy.data.meshes.new(self.name + "_mesh")
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        mesh.materials.append(bpy.data.materials[MATERIAL])
        uv = mesh.uv_layers.new(name="SurfaceUV")
        for face in mesh.polygons:
            points = [mesh.vertices[index].co for index in face.vertices]
            u = (points[1] - points[0]).normalized()
            v = face.normal.cross(u)
            for loop, point in zip(face.loop_indices, points):
                uv.data[loop].uv = (
                    (point - points[0]).dot(u),
                    (point - points[0]).dot(v),
                )
            face.use_smooth = len(face.vertices) == 4 and "feet" not in self.name
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.data.collections[OWNER].objects.link(obj)
        obj["destinationCollection"] = OWNER
        obj["buildingCode"] = "LRB"
        obj["sourceDrawing"] = "4556-FBR-LR-ZZ-DR-A-110 P01 As Existing,17April2025"
        obj["scope"] = (
            "Southeast lower-roof1.10mguard;manual trace and retained roof datum;post pitch and tube detail estimated"
        )
        return obj


def support_and_separation(path, feet):
    objects = [
        obj
        for obj in bpy.data.collections[OWNER].all_objects
        if obj.type == "MESH"
        and not obj.hide_render
        and not obj.name.startswith(PREFIX)
    ]
    roofs = [obj for obj in objects if "roof" in obj.name.lower()]
    rails = [obj for obj in objects if "rail" in obj.name.lower()]
    roof_tree, old_rails = tree(roofs), tree(rails)
    checks = []
    for segment, (a, b) in enumerate(pairwise(path)):
        count = max(1, math.ceil((b - a).length / 0.25))
        for index in range(count + 1):
            point = a + (b - a) * index / count
            hit = roof_tree.ray_cast(
                point + Vector((0, 0, 0.25)), Vector((0, 0, -1)), 0.5
            )
            assert hit[0] is not None and abs(hit[0].z - ROOF_Z) < 0.001, (
                segment,
                index,
                point,
                hit,
            )
            nearest = old_rails.find_nearest(point + Vector((0, 0, 0.55)))
            assert nearest[0] is not None and nearest[3] > 0.20, (
                "existing rail duplication",
                segment,
                index,
                nearest,
            )
            checks.append(
                {
                    "segment": segment,
                    "point": list(point),
                    "supportZ": hit[0].z,
                    "nearestExistingRail": nearest[3],
                }
            )
    foot_checks = []
    for point, axis in feet:
        normal = Vector((-axis.y, axis.x, 0))
        for dx, dy in [
            (-0.07, -0.05),
            (-0.07, 0.05),
            (0.07, -0.05),
            (0.07, 0.05),
            (0, 0),
        ]:
            sample = point + axis * dx + normal * dy
            hit = roof_tree.ray_cast(
                sample + Vector((0, 0, 0.25)), Vector((0, 0, -1)), 0.5
            )
            assert hit[0] is not None and abs(hit[0].z - ROOF_Z) < 0.001, (
                "unsupported mounting foot",
                sample,
                hit,
            )
            foot_checks.append({"point": list(sample), "supportZ": hit[0].z})
    return {
        "pathSamples": checks,
        "mountingFootSamples": foot_checks,
        "minimumExistingRailSeparation": min(
            row["nearestExistingRail"] for row in checks
        ),
    }


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists(), (
        "Never overwrite an accepted component"
    )
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    assert len(bpy.data.objects) == 8780 and len(bpy.data.materials) == 2357
    before = protected_state()
    write("protected-source-state.json", before)
    mapping = registration()
    path = [project(pixel, mapping) for pixel in TRACE]
    rails, posts, feet = (
        Batch("horizontal_rails"),
        Batch("uprights"),
        Batch("mounting_feet"),
    )
    mounting = []
    for segment, (a, b) in enumerate(pairwise(path)):
        span, axis = (b - a).length, (b - a).normalized()
        count = max(1, round(span / PITCH))
        for index in range(count):
            point = a + (b - a) * index / count
            posts.tube(
                point + Vector((0, 0, 0.01)),
                point + Vector((0, 0, HEIGHT - 0.0175)),
                0.021,
            )
            feet.foot(point, axis)
            mounting.append((point, axis))
        for z in [0.55, HEIGHT - 0.0175]:
            rails.tube(a + Vector((0, 0, z)), b + Vector((0, 0, z)), 0.0175)
    point, axis = path[-1], (path[-1] - path[-2]).normalized()
    posts.tube(
        point + Vector((0, 0, 0.01)), point + Vector((0, 0, HEIGHT - 0.0175)), 0.021
    )
    feet.foot(point, axis)
    mounting.append((point, axis))
    support = support_and_separation(path, mounting)
    added = [batch.finish() for batch in [rails, posts, feet]]
    update_scene()
    protection = check_protected(before)
    expected = {obj.name: object_fingerprint(obj) for obj in added}
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True)
    audit = {
        "version": 284,
        "buildingCode": "LRB",
        "status": "built-native-verification-and-visual-review-pending",
        "baseline": str(BASE.relative_to(ROOT)),
        "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha(COMPONENT),
        "targetCollection": OWNER,
        "destinationCollection": OWNER,
        "addedObjects": [obj.name for obj in added],
        "addedFingerprints": expected,
        "archivedObjects": [],
        "changedObjects": [],
        "newMaterials": 0,
        "addedMaterialFingerprints": {},
        "replacementMaterialBindings": {obj.name: [MATERIAL] for obj in added},
        "sourceHashes": {p: sha(ROOT / p) for p in SOURCE_PATHS},
        "sourceDrawing": "4556-FBR-LR-ZZ-DR-A-110 P01 As Existing,17April2025",
        "scope": "Restore the omitted southeast lower-roof safety rail,distinct from accepted210upper-roof guard",
        "registration": mapping,
        "sourceTracePixels": TRACE,
        "registeredPath": [list(p) for p in path],
        "tracedLengthMetres": sum((b - a).length for a, b in pairwise(path)),
        "heightMetres": HEIGHT,
        "postCount": len(mounting),
        "nominalPostPitchMetres": PITCH,
        "uprightDiameterMetres": 0.042,
        "horizontalRailDiameterMetres": 0.035,
        "postBases": [list(point) for point, axis in mounting],
        "supportAndSeparation": support,
        "protection": protection,
        "authoringScriptSha256": sha(Path(__file__)),
        "verificationScriptSha256": sha(ROOT / "web/tests/verify_lrb284.py"),
        "limitations": [
            "2025AsExistingdrawing is not a2026site inspection or a current plant-position survey.",
            "Manual trace,accepted source-to-GIS registration and retained20.24mlower-roof datum remain estimates;no new metric survey.",
            "1.10mheight is labelled on source;1.85mpost pitch,midrail,42/35mm tubes and mounting plates are modelling estimates.",
            "Material graph is reused from210without any glass,brick,stone or colour modification.",
            "Second plant room and unregistered complete interiors remain unresolved.",
        ],
    }
    write("audit.json", audit)
    assert sha(BASE) == BASE_SHA
    print(
        "LRB284_COMPONENT_BUILT",
        len(added),
        len(mounting),
        audit["tracedLengthMetres"],
        flush=True,
    )


if __name__ == "__main__":
    build()

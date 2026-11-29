"""Restore Lincoln’s Inn Fields' photographed northwest entrance ensemble."""

import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sheffield_lamp292 import tree_for_object

BASE = ROOT / "result/blender/LSE_campus_detailed_v292.blend"
BASE_SHA = "934bcd79bb4a484025a3358780bbd888ccd1a19d1f632ae81a72810d1a059664"
OUT = ROOT / "result/blender/lincoln-perimeter293"
REF = ROOT / "data/collections/lincoln-nw-lamps293"
SITE = ROOT / "result/blender/site_geometry.json"
BOUNDARY = ROOT / "result/blender/park-boundary211/audit.json"
COLLECTION = "03_PUBLIC_REALM"
PREFIX = "LINCOLN293_NW_"
NAMES = tuple(
    PREFIX + name
    for name in ("stone_apron", "paired_cast_iron_lamps", "gothic_drinking_fountain")
)
FOUNDATION = "SITE216_Expanded_flat_map_datum"
PAVEMENT = "STREET234_Mapped_asphalt_footways_deduplicated_with_contact_guard"
FENCE = tuple(
    "PARK211_perimeter_" + name for name in ("posts", "rails", "vertical_bars")
)
UP = Vector((0, 0, 1))
SLAB_HEIGHT = 0.032
# Looking into the park, the fountain is on the south side of the gap.
FOUNTAIN_OFFSET = -1.32
SOURCE = {
    "photo": "https://commons.wikimedia.org/wiki/File:North_West_entrance_to_Lincoln%27s_Inn_fields,_December_2022.jpg",
    "lamps": "https://historicengland.org.uk/listing/the-list/list-entry/1446844",
    "fountain": "https://historicengland.org.uk/listing/the-list/list-entry/1379337",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, item):
    path.write_text(json.dumps(item, indent=2, ensure_ascii=False) + "\n")


def ecef(lon, lat):
    lon, lat = math.radians(lon), math.radians(lat)
    s = math.sin(lat)
    eccentricity = 0.00669437999014
    radius = 6378137 / math.sqrt(1 - eccentricity * s * s)
    return (
        radius * math.cos(lat) * math.cos(lon),
        radius * math.cos(lat) * math.sin(lon),
        radius * (1 - eccentricity) * s,
    )


def registered_site():
    boundary = read(BOUNDARY)
    entry = next(item for item in boundary["gates"] if item["node"] == "338502229")
    assert entry["clearWidthMetres"] == 1.6
    origin = Vector(entry["centre"])
    a, b = (Vector(boundary["segments"][i]["sourceStart"]) for i in (3, 5))
    along = (b - a).normalized()
    outward = Vector((-along.y, along.x, 0))
    site = read(SITE)
    origin_lon, origin_lat = site["origin_lon_lat"]
    lon, lat = math.radians(origin_lon), math.radians(origin_lat)
    reference = ecef(origin_lon, origin_lat)
    positions = []
    for point in read(REF / "grid-registration.json")["geometries"]:
        x, y, z = (
            value - datum
            for value, datum in zip(
                ecef(point["x"], point["y"]), reference, strict=True
            )
        )
        positions.append(
            Vector(
                (
                    -math.sin(lon) * x + math.cos(lon) * y,
                    -math.sin(lat) * math.cos(lon) * x
                    - math.sin(lat) * math.sin(lon) * y
                    + math.cos(lat) * z,
                    0,
                )
            )
        )
    assert 12.6 < (positions[1] - positions[0]).length < 12.7
    paths = {}
    for way in site["roads"]:
        if way["id"] in ("way/28531255", "way/1332091559"):
            a, b = (Vector((*xy, 0)) for xy in way["geometry"]["coordinates"])
            assert (a - origin).length < 0.0001
            paths[way["id"]] = (b - a).normalized()
    return origin, along, outward, positions, paths


GATE, ALONG, OUTWARD, POSITIONS, PATHS = registered_site()
FOUNTAIN = POSITIONS[2] + FOUNTAIN_OFFSET * ALONG


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


class MeshParts:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.slots = []

    def part(self, centre, points, faces, slot):
        start = len(self.vertices)
        self.vertices.extend(
            centre + x * ALONG + y * OUTWARD + z * UP for x, y, z in points
        )
        self.faces.extend(tuple(start + i for i in face) for face in faces)
        self.slots.extend([slot] * len(faces))

    def rings(self, centre, rings, slot, cap=True):
        width = len(rings[0])
        faces = [
            (
                j * width + i,
                j * width + (i + 1) % width,
                (j + 1) * width + (i + 1) % width,
                (j + 1) * width + i,
            )
            for j in range(len(rings) - 1)
            for i in range(width)
        ]
        if cap:
            faces.extend(
                (
                    tuple(reversed(range(width))),
                    tuple(range((len(rings) - 1) * width, len(rings) * width)),
                )
            )
        self.part(centre, [p for band in rings for p in band], faces, slot)

    def turn(self, centre, profile, slot, sides=12, flute=0, x=0, y=0, phase=0):
        angles = [phase + 2 * math.pi * i / sides for i in range(sides)]
        self.rings(
            centre,
            [
                [
                    (
                        x + r * math.cos(angle) * (1 - flute * (i % 2)),
                        y + r * math.sin(angle) * (1 - flute * (i % 2)),
                        z,
                    )
                    for i, angle in enumerate(angles)
                ]
                for z, r in profile
            ],
            slot,
        )

    def box(self, centre, a, b, slot):
        x0, y0, z0 = a
        x1, y1, z1 = b
        self.rings(
            centre,
            [[(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)] for z in (z0, z1)],
            slot,
        )

    def rounded_tube(self, centre, path, radius, slot, sides=6):
        path = [Vector(p) for p in path]
        rings = []
        for i, point in enumerate(path):
            tangent = (
                path[min(i + 1, len(path) - 1)] - path[max(0, i - 1)]
            ).normalized()
            across = tangent.cross(Vector((0, 1, 0))).normalized()
            normal = tangent.cross(across).normalized()
            rings.append(
                [
                    tuple(
                        point
                        + radius
                        * (
                            math.cos(2 * math.pi * j / sides) * across
                            + math.sin(2 * math.pi * j / sides) * normal
                        )
                    )
                    for j in range(sides)
                ]
            )
        self.rings(centre, rings, slot)

    def fascia(self, centre, shape, back, front, slot):
        self.rings(centre, [[(x, y, z) for x, z in shape] for y in (back, front)], slot)

    def finish(self, name, materials, *, closed=True):
        mesh = bpy.data.meshes.new(name + "_mesh")
        mesh.from_pydata(self.vertices, [], self.faces)
        for material in materials:
            mesh.materials.append(material)
        for face, slot in zip(mesh.polygons, self.slots, strict=True):
            face.material_index = slot
        if closed:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            assert (
                all(edge.is_manifold for edge in bm.edges)
                and bm.calc_volume(signed=True) > 0
            )
            bm.to_mesh(mesh)
            bm.free()
        uv = mesh.uv_layers.new(name="MetricUV")
        for loop in mesh.loops:
            uv.data[loop.index].uv = mesh.vertices[loop.vertex_index].co.xy
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj["destinationCollection"] = COLLECTION
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def finish_material(name, color, roughness):
    mat = bpy.data.materials.new(PREFIX + name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1)
    node = mat.node_tree.nodes["Principled BSDF"]
    node.inputs["Base Color"].default_value = mat.diffuse_color
    node.inputs["Roughness"].default_value = roughness
    return mat


def clip_axis(polygon, axis, cutoff, keep_above):
    result = []
    for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        a_inside = (a[axis] >= cutoff) == keep_above
        b_inside = (b[axis] >= cutoff) == keep_above
        if a_inside:
            result.append(a)
        if a_inside != b_inside:
            ratio = (cutoff - a[axis]) / (b[axis] - a[axis])
            result.append(tuple(p + ratio * (q - p) for p, q in zip(a, b, strict=True)))
    return result


def build_apron(material):
    # The apron follows the photographed flared outline and the old grade. Its
    # photographed stone pattern is represented by 8mm joints above a solid bed.
    outline = [
        (-8.55, 0.11),
        (8.75, 0.11),
        (8.75, 3.82),
        (6.7, 4.38),
        (-6.3, 6.2),
        (-8.55, 5.35),
    ]
    parts = MeshParts()
    bed_top = 0.0265
    parts.rings(GATE, [[(x, y, z) for x, y in outline] for z in (-0.051, bed_top)], 0)
    # Keep top faces distinct even over the inherited asphalt approach (z=.024).
    width, depth, joint = 1.18, 0.68, 0.008
    for row in range(10):
        bottom = 0.1 + row * depth + joint / 2
        top = bottom + depth - joint
        for column in range(-9, 9):
            left = (column + 0.5 * (row % 2)) * width + joint / 2
            right = left + width - joint
            polygon = outline
            for axis, cutoff, above in (
                (0, left, True),
                (0, right, False),
                (1, bottom, True),
                (1, top, False),
            ):
                polygon = clip_axis(polygon, axis, cutoff, above)
                if not polygon:
                    break
            if len(polygon) >= 3:
                parts.part(
                    GATE,
                    [(x, y, SLAB_HEIGHT) for x, y in polygon],
                    [tuple(range(len(polygon)))],
                    0,
                )
    return parts.finish(NAMES[0], (material,), closed=False)


def build_lamps(iron, granite, glass):
    parts = MeshParts()
    for point in POSITIONS[:2]:
        centre = point + (SLAB_HEIGHT - 0.003) * UP
        parts.turn(
            centre,
            [(0, 0.43), (0.13, 0.43), (0.19, 0.375)],
            1,
            sides=4,
            phase=math.pi / 4,
        )
        parts.turn(
            centre,
            [
                (0.19, 0.255),
                (0.24, 0.255),
                (0.27, 0.192),
                (0.31, 0.209),
                (0.36, 0.146),
                (0.54, 0.172),
                (0.72, 0.145),
                (1.03, 0.139),
                (1.10, 0.166),
                (1.14, 0.184),
                (1.24, 0.164),
                (1.67, 0.161),
                (1.74, 0.186),
                (1.81, 0.128),
                (2.78, 0.076),
                (2.88, 0.115),
                (2.96, 0.142),
                (3.03, 0.124),
            ],
            0,
            sides=14,
            flute=0.12,
        )
        for u in (-1, 1):
            path = [
                (u * x, 0.0, z)
                for x, z in (
                    (0.055, 2.99),
                    (0.19, 3.10),
                    (0.26, 3.35),
                    (0.43, 3.44),
                    (0.61, 3.51),
                    (0.66, 3.67),
                )
            ]
            parts.rounded_tube(centre, path, 0.039, 0)
            parts.turn(
                centre,
                [(3.61, 0.084), (3.69, 0.112), (3.735, 0.153)],
                0,
                sides=8,
                x=u * 0.66,
            )
            parts.turn(
                centre,
                [
                    (3.73, 0.148),
                    (3.79, 0.214),
                    (3.94, 0.260),
                    (4.10, 0.245),
                    (4.22, 0.174),
                    (4.27, 0.095),
                ],
                2,
                sides=12,
                x=u * 0.66,
            )
            # Painted copper equatorial band and the narrow upright meridian straps.
            parts.turn(
                centre, [(3.934, 0.261), (3.961, 0.261)], 0, sides=12, x=u * 0.66
            )
            for side in (-1, 1):
                parts.rounded_tube(
                    centre,
                    [
                        (u * 0.66 + side * x, 0, z)
                        for x, z in (
                            (0.155, 3.74),
                            (0.247, 3.88),
                            (0.256, 3.99),
                            (0.215, 4.15),
                            (0.125, 4.25),
                        )
                    ],
                    0.012,
                    0,
                    sides=4,
                )
            parts.turn(
                centre,
                [(4.25, 0.111), (4.297, 0.103), (4.32, 0.046)],
                0,
                sides=8,
                x=u * 0.66,
            )
        # Crown and small cross silhouette remain readable from street level.
        parts.turn(
            centre,
            [
                (3.01, 0.068),
                (3.52, 0.033),
                (3.62, 0.096),
                (3.67, 0.142),
                (3.72, 0.132),
                (3.79, 0.096),
                (3.83, 0.024),
            ],
            0,
            sides=10,
        )
        parts.box(centre, (-0.014, -0.014, 3.83), (0.014, 0.014, 3.94), 0)
        parts.box(centre, (-0.045, -0.014, 3.895), (0.045, 0.014, 3.915), 0)
    return parts.finish(NAMES[1], (iron, granite, glass))


def build_fountain(stone, iron):
    parts = MeshParts()
    centre = FOUNTAIN + (SLAB_HEIGHT - 0.003) * UP
    parts.box(centre, (-0.61, -0.345, 0), (0.61, 0.42, 0.135), 0)
    parts.box(centre, (-0.55, -0.326, 0.13), (0.55, 0.36, 0.27), 0)
    parts.box(centre, (-0.47, -0.30, 0.26), (0.47, 0.13, 1.70), 0)
    for u in (-1, 1):
        left, right = sorted((u * 0.37, u * 0.57))
        parts.box(centre, (left, 0.14, 0.13), (right, 0.51, 0.39), 0)
    # Semicircular bowl, with a continuous folded section around its actual void.
    angles = [math.pi * i / 10 for i in range(11)]
    profile = [
        (0.47, 0.22),
        (0.55, 0.20),
        (0.71, 0.355),
        (0.80, 0.432),
        (0.835, 0.428),
        (0.841, 0.377),
        (0.775, 0.35),
        (0.65, 0.20),
        (0.65, 0.08),
    ]
    points = [
        (r * math.cos(angle), 0.125 + r * math.sin(angle), z)
        for angle in angles
        for z, r in profile
    ]
    n = len(profile)
    faces = [
        (i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n)
        for i in range(10)
        for j in range(n)
    ]
    faces.extend((tuple(reversed(range(n))), tuple(range(10 * n, 11 * n))))
    parts.part(centre, points, faces, 0)
    parts.fascia(
        centre,
        [(-0.54, 1.52), (0.54, 1.52), (0.54, 1.61), (0.0, 2.28), (-0.54, 1.61)],
        -0.36,
        0.194,
        0,
    )
    parts.fascia(
        centre,
        [
            (-0.568, 1.59),
            (-0.523, 1.59),
            (0, 2.232),
            (0.523, 1.59),
            (0.568, 1.59),
            (0, 2.314),
        ],
        -0.38,
        0.229,
        0,
    )
    for x in (-0.31, -0.105, 0.105, 0.31):
        for z in (1.13, 1.34):
            parts.fascia(
                centre,
                [(x - 0.055, z), (x, z - 0.060), (x + 0.055, z), (x, z + 0.061)],
                0.126,
                0.142,
                0,
            )
    parts.turn(centre, [(0.37, 0.11), (0.53, 0.145), (0.60, 0.197)], 0, x=0, y=0.127)
    parts.fascia(
        centre,
        [(-0.034, 0.91), (0.034, 0.91), (0.034, 0.958), (-0.034, 0.958)],
        0.127,
        0.222,
        1,
    )
    parts.turn(centre, [(2.26, 0.094), (2.35, 0.056), (2.43, 0.051)], 0, sides=8)
    ring = [
        (
            0.138 * math.cos(2 * math.pi * i / 12),
            0.056,
            2.56 + 0.115 * math.sin(2 * math.pi * i / 12),
        )
        for i in range(13)
    ]
    parts.rounded_tube(centre, ring, 0.024, 0, sides=5)
    for angle in (0, 2 * math.pi / 3, 4 * math.pi / 3):
        parts.rounded_tube(
            centre,
            [
                (0, 0.057, 2.56),
                (
                    0.048 * math.cos(angle + 0.4),
                    0.057,
                    2.56 + 0.047 * math.sin(angle + 0.4),
                ),
                (0.108 * math.cos(angle), 0.057, 2.56 + 0.097 * math.sin(angle)),
            ],
            0.017,
            0,
            sides=4,
        )
    return parts.finish(NAMES[2], (stone, iron))


def support(surface, point):
    return surface.ray_cast(Vector((point.x, point.y, 0.8)), -UP, 1.0)[0]


def verify_fit():
    apron, lamps, fountain = [bpy.data.objects[name] for name in NAMES]
    paving, poles, font = map(tree_for_object, (apron, lamps, fountain))
    support_count = 0
    for centre, shape, xs, ys in (
        (POSITIONS[0], poles, (-0.23, 0, 0.23), (-0.23, 0, 0.23)),
        (POSITIONS[1], poles, (-0.23, 0, 0.23), (-0.23, 0, 0.23)),
        (FOUNTAIN, font, (-0.51, 0, 0.51), (-0.255, 0, 0.255)),
    ):
        for x in xs:
            for y in ys:
                point = centre + x * ALONG + y * OUTWARD
                bottom = shape.ray_cast(point - 0.02 * UP, UP, 0.4)[0]
                slab = support(paving, point)
                assert bottom is not None and slab is not None, (
                    tuple(point),
                    bottom,
                    slab,
                )
                assert 0.0029 < slab.z - bottom.z < 0.0031, (
                    tuple(point),
                    slab.z,
                    bottom.z,
                )
                support_count += 1
    native_ground = tree_for_object(bpy.data.objects[PAVEMENT])
    throat = [
        GATE + x * ALONG + v * OUTWARD
        for x in (-0.78, -0.4, 0, 0.4, 0.78)
        for v in (-0.09, 0, 0.10)
    ]
    route = []
    for way, distances in (
        ("way/28531255", (0.28, 0.6, 1, 1.5, 2, 2.8)),
        ("way/1332091559", (0.28, 0.6, 1, 1.5, 2, 2.9, 3.9, 5.0)),
    ):
        direction = PATHS[way]
        across = direction.cross(UP)
        route.extend(
            GATE + d * direction + x * across
            for d in distances
            for x in (-0.66, -0.33, 0, 0.33, 0.66)
        )
    for point in throat + route:
        assert (
            support(paving, point) is not None
            or support(native_ground, point) is not None
        ), tuple(point)
        assert all(
            shape.ray_cast(point + 0.041 * UP, UP, 2.05)[0] is None
            for shape in (poles, font)
        ), tuple(point)
    # Inspect true triangle collisions with every retained mesh in each fixture's
    # area, except sampled underlying ground and the new plinth surface itself.
    overlaps = []
    search_names = set()
    for obj, shape in ((lamps, poles), (fountain, font)):
        corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        limits = [
            (min(p[i] for p in corners), max(p[i] for p in corners)) for i in range(3)
        ]
        for existing in bpy.context.scene.objects:
            if (
                existing.name in NAMES
                or existing.hide_render
                or existing.hide_get()
                or existing.type != "MESH"
            ):
                continue
            bounds = [existing.matrix_world @ Vector(c) for c in existing.bound_box]
            if any(
                min(p[i] for p in bounds) > hi or max(p[i] for p in bounds) < lo
                for i, (lo, hi) in enumerate(limits)
            ):
                continue
            search_names.add(existing.name)
            if shape.overlap(tree_for_object(existing)):
                overlaps.append((obj.name, existing.name))
    assert not overlaps, overlaps
    assert not poles.overlap(font)
    for obj in (apron, lamps, fountain):
        obj.data.calc_loop_triangles()
    counts = {o.name: len(o.data.loop_triangles) for o in (apron, lamps, fountain)}
    return {
        "apronSupportRays": support_count,
        "walkingSurfaceAndClearanceRays": len(route) + len(throat),
        "retainedGateClearWidthMetres": 1.6,
        "retainedNearbyMeshes": len(search_names),
        "retainedObstacleCollisions": 0,
        "trianglesByObject": counts,
        "totalTriangles": sum(counts.values()),
        "thresholdRiseMetres": 0.008,
        "newTextures": 0,
        "runtimeLights": 0,
    }


def build():
    open_baseline()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    protected = {
        name: object_fingerprint(bpy.data.objects[name])
        for name in (FOUNDATION, PAVEMENT, *FENCE)
    }
    glass = finish_material("satin_opal_glass", (0.63, 0.645, 0.61), 0.34)
    shader = glass.node_tree.nodes["Principled BSDF"]
    shader.inputs["Transmission Weight"].default_value = 0.26
    shader.inputs["Alpha"].default_value = 0.91
    glass["webOpacity"] = 0.91
    glass["webClosedGlazing"] = True
    glass.surface_render_method = "DITHERED"
    stone = finish_material("weathered_fountain_stone", (0.54, 0.515, 0.435), 0.74)
    paving = bpy.data.materials["SITE213_SITE_V47_slab_footway_courses"]
    iron = bpy.data.materials["PARK211_estimated_dark_metal"]
    granite = bpy.data.materials["SITE_V47_edge_2.001"]
    added = (
        build_apron(paving),
        build_lamps(iron, granite, glass),
        build_fountain(stone, iron),
    )
    update_scene()
    fit = verify_fit()
    assert all(
        object_fingerprint(bpy.data.objects[name]) == expected
        for name, expected in protected.items()
    )
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    sources = (
        REF / "northwest-gate-2022-12-04.jpg",
        REF / "grid-registration.json",
        SITE,
        BOUNDARY,
    )
    write(
        OUT / "audit.json",
        {
            "version": 293,
            "building": "SITE",
            "destinationCollection": COLLECTION,
            "baselineSha256": BASE_SHA,
            "componentPath": str(component.relative_to(ROOT)),
            "componentSha256": sha(component),
            "sourceHashes": {str(p.relative_to(ROOT)): sha(p) for p in sources},
            "sources": SOURCE,
            "photoCaptureDate": "2022-12-04",
            "photoAuthor": "No Swan So Fine (CC BY-SA 4.0, modelling reference only)",
            "registeredXY": [list(p.xy) for p in POSITIONS],
            "fountainAlongPathOffsetMetres": FOUNTAIN_OFFSET,
            "addedObjects": list(NAMES),
            "archivedObjects": [],
            "changedObjects": [],
            "retainedFingerprints": protected,
            "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
            "replacementMaterialBindings": {
                obj.name: [m.name for m in obj.data.materials] for obj in added
            },
            "newMaterialGraphs": {
                mat.name: material_fingerprint(mat) for mat in (glass, stone)
            },
            "fit": fit,
            "scope": "Triangular stone apron at the northwest gate, two photographed double-globe cast-iron lamps on granite plinths and the Gothic stone fountain. Park path and metal enclosure retained. Opaque materials and satin opal glazing use no texture or new scene light.",
            "limitations": f"Historic England provides three National Grid locations. Apron bounds, lamp profiles, finishes and the fountain’s {abs(FOUNTAIN_OFFSET)}m adjustment south along the fence were estimated from the photograph; the gate and approach were checked against the existing model.",
        },
    )
    print("LINCOLN293_COMPONENT", fit, flush=True)


def review(added):
    scene = bpy.data.scenes.new("Lincoln northwest review")
    for name in ("00_SITE", COLLECTION):
        scene.collection.children.link(bpy.data.collections[name])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("Lincoln northwest daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (0.70, 0.77, 0.87, 1)
    sky.inputs["Strength"].default_value = 0.72
    data = bpy.data.cameras.new("Lincoln northwest camera")
    data.type = "ORTHO"
    data.ortho_scale = 20.0
    camera = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(camera)
    centre = GATE + 2.55 * OUTWARD + 2.0 * UP
    camera.location = centre + 17.0 * OUTWARD + 6.0 * ALONG + 4.5 * UP
    camera.rotation_euler = (
        (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.camera = camera
    data = bpy.data.lights.new("Lincoln northwest sun", "SUN")
    data.energy, data.angle = 2.15, 0.16
    sun = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (
        (-OUTWARD - 0.45 * ALONG - UP).to_track_quat("-Z", "Y").to_euler()
    )
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 920, 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for label, hidden in (("before", True), ("after", False)):
        for obj in added:
            obj.hide_render = hidden
        path = OUT / f"{label}-northwest-gate.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def verify():
    open_baseline()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    assert all(
        sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items()
    )
    assert all(
        object_fingerprint(bpy.data.objects[name]) == digest
        for name, digest in audit["retainedFingerprints"].items()
    )
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(NAMES) <= set(available.objects)
        selected.objects = list(NAMES)
    for obj in selected.objects:
        for i, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    update_scene()
    assert all(
        object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
        for obj in selected.objects
    )
    assert all(
        material_fingerprint(bpy.data.materials[name]) == digest
        for name, digest in audit["newMaterialGraphs"].items()
    )
    assert verify_fit() == audit["fit"]
    views = review(selected.objects)
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-lincoln-northwest-entrance",
            "freshBlenderProcess": True,
            "baselineSha256": BASE_SHA,
            "componentSha256": sha(component),
            "fit": audit["fit"],
            "views": views,
        },
    )


if __name__ == "__main__":
    build()

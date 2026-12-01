"""Independent photo-guided George IV exterior on the mapped party boundaries."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v303-verified/LSE_campus_detailed_v303.blend"
BASE_SHA = "2db09b9c6c052825b256975b3dfddf28727a587ae3ce867ed5cd72e156f279ca"
OUT = ROOT / "result/blender/george-iv-frontage304"
COMPONENT = OUT / "component.blend"
SOURCE = ROOT / "data/collections/george-iv-frontage304/sources.json"
COLLECTION, SCENE, PREFIX = "GIV_EXTERIOR", "GIV304_COMPONENT", "GIV304_"
UP = Vector((0, 0, 1))
EAVES, RIDGE = 13.43, 16.38
GROUND_COUNT, UPPER_COUNT = (3, 1, 4), (2, 1, 3)
PARTY_OFFSETS = (.159, .292)
FINISHES = {
    "brick": ((.332, .111, .063), .86), "stone": ((.68, .615, .50), .74),
    "carved": ((.747, .697, .587), .71), "plinth": ((.525, .478, .38), .82),
    "timber": ((.059, .034, .020), .45), "glazing": ((.115, .163, .171), .22),
    "glass": ((.22, .27, .28), .19), "reveal": ((.062, .060, .050), .78),
    "slate": ((.089, .104, .117), .79), "iron": ((.021, .022, .019), .43),
    "gold": ((.69, .485, .139), .51), "plaque_green": ((.084, .199, .089), .68),
    "plaque_black": ((.031, .037, .035), .64), "portrait": ((.46, .48, .456), .64),
    "portrait_relief": ((.60, .610, .57), .64),
    "foliage": ((.12, .177, .066), .89), "flowers": ((.76, .696, .56), .88),
}


def evidence():
    registration = read(SOURCE)
    for item in registration["evidence"]:
        assert sha(ROOT / item["path"]) == item["sha256"], item["path"]
    for path, digest in registration["baseEvidenceSha256"].items():
        assert sha(ROOT / path) == digest, path
    return registration


class Elevation:
    def __init__(self, start, end):
        self.start = Vector((*start, 0))
        vector = Vector((*end, 0)) - self.start
        self.length = vector.length
        self.axis = vector / self.length
        self.outward = UP.cross(self.axis)
        self.angle = math.atan2(self.axis.y, self.axis.x)

    def world(self, x, depth, z):
        return self.start + self.axis * x + self.outward * depth + UP * z

    def box(self, g, family, mat, x0, x1, d0, d1, z0, z1):
        if x1 - x0 < .002:
            return
        g.box(family, mat, self.world((x0 + x1) / 2, (d0 + d1) / 2, (z0 + z1) / 2),
              (x1 - x0, d1 - d0, z1 - z0), self.angle)

    def profile(self, g, family, mat, outline, d0, d1):
        """Extrude a local street/elevation outline through a wall depth."""
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))
        outline = outline if area > 0 else list(reversed(outline))
        n = len(outline)
        vertices = [self.world(x, depth, z) for depth in (d0, d1) for x, z in outline]
        faces = [tuple(range(n)), tuple(reversed(range(n, 2 * n)))]
        faces.extend((i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n))
        g.add(family, mat, vertices, faces)

    def arch(self, g, family, mat, centre, spring, rx, rz, width, d0, d1, steps=12):
        angles = [i * math.pi / steps for i in range(steps + 1)]
        outer = [(centre + (rx + width) * math.cos(a), spring + (rz + width) * math.sin(a)) for a in angles]
        inner = [(centre + rx * math.cos(a), spring + rz * math.sin(a)) for a in reversed(angles)]
        self.profile(g, family, mat, outer + inner, d0, d1)


def registered_elevations(registration):
    raw = [tuple(p) for p in registration["rings"][registration["mapWay"]]]
    if raw[0] == raw[-1]:
        raw.pop()
    assert len(raw) == 5
    surveys = [Elevation(a, b) for a, b in zip(raw, raw[1:] + raw[:1])]
    assert len(surveys) == 5
    distances = [0, 0, 0, *PARTY_OFFSETS]
    normals = [-edge.outward.xy for edge in surveys]
    intercepts = [normal.dot(edge.start.xy) + delta
                  for normal, edge, delta in zip(normals, surveys, distances)]
    ring = []
    for i in range(5):
        j = i - 1
        row_a, row_b = normals[j], normals[i]
        intersection = Matrix((row_a, row_b)).inverted() @ Vector((intercepts[j], intercepts[i]))
        ring.append(tuple(intersection))
    elevations = [Elevation(a, b) for a, b in zip(ring, ring[1:] + ring[:1])]
    return ring, elevations, surveys


def build_finishes(g):
    for name, (colour, roughness) in FINISHES.items():
        old = g.materials.get(name)
        if old is not None:
            bpy.data.materials.remove(old)
        mat = bpy.data.materials.new(PREFIX + name)
        mat.use_nodes = True
        mat.diffuse_color = (*colour, 1)
        graph = mat.node_tree
        shader = graph.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if name in {"glass", "glazing"}:
            mat["webOpacity"] = .43 if name == "glazing" else .39
            shader.inputs["Transmission Weight"].default_value = .58
        elif name in {"iron", "gold"}:
            shader.inputs["Metallic"].default_value = .35
        elif name == "brick":
            texture = graph.nodes.new("ShaderNodeTexBrick")
            texture.inputs["Scale"].default_value = 1
            texture.inputs["Brick Width"].default_value = .218
            texture.inputs["Row Height"].default_value = .070
            texture.inputs["Mortar Size"].default_value = .0036
            texture.inputs["Mortar Smooth"].default_value = .0015
            texture.inputs["Color1"].default_value = (.345, .126, .078, 1)
            texture.inputs["Color2"].default_value = (.298, .095, .056, 1)
            texture.inputs["Mortar"].default_value = (.190, .159, .126, 1)
            coord = graph.nodes.new("ShaderNodeTexCoord")
            graph.links.new(coord.outputs["UV"], texture.inputs["Vector"])
            graph.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
        g.materials[name] = mat


def divisions(edge, count, margin=.075):
    width = (edge.length - 2 * margin) / count
    return [(margin + width * i, margin + width * (i + 1)) for i in range(count)]


def opening_outline(centre, bottom, spring, rx, rz):
    top = [(centre + rx * math.cos(i * math.pi / 14), spring + rz * math.sin(i * math.pi / 14))
           for i in range(15)]
    return [(centre - rx, bottom), (centre + rx, bottom)] + top


def hanging_basket(g, edge, x):
    support = edge.world(x, .366, 3.304)
    g.tube("flower_basket_brackets", "iron", edge.world(x, .014, 3.304), support, .017)
    for shift in (-.145, .145):
        g.tube("flower_basket_chains", "iron", support, edge.world(x + shift, .375, 2.861), .006)
    for index, (family, mat, level, radius, rise) in enumerate((
            ("flower_basket_rims", "iron", 2.737, .131, .126),
            ("seasonal_hanging_foliage", "foliage", 2.792, .182, .127),
            ("seasonal_hanging_foliage", "foliage", 2.919, .133, .043))):
        outline = [edge.world(x + radius * math.cos(a), .377 + radius * math.sin(a), level).xy
                   for a in (i * math.tau / (9 + index) for i in range(9 + index))]
        g.prism(family, mat, outline, level, rise)
    for index in range(5):
        angle = index * 2.39996
        shift = .127 * math.cos(angle)
        depth = .380 + .143 * math.sin(angle)
        z = 2.900 + .039 * math.sin(index * 1.43)
        centre = edge.world(x + shift, depth, z + .025)
        vertices = [tuple(centre + Vector((a, b, c)) * .045)
                    for a, b, c in ((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
        faces = [(i, (i + 1) % 4, 4) for i in range(4)] + [((i + 1) % 4, i, 5) for i in range(4)]
        g.add("pale_seasonal_blossoms", "flowers", vertices, faces)


def fanlight_bars(g, edge, centre, spring, rx, rz):
    for angle in (math.pi * n / 8 for n in range(1, 8)):
        dx, dz = (rx - .061) * math.cos(angle), (rz - .049) * math.sin(angle)
        length = math.hypot(dx, dz)
        a, b = -.012 * dz / length, .012 * dx / length
        outline = [(centre + a, spring + b), (centre - a, spring - b),
                   (centre + dx - a, spring + dz - b), (centre + dx + a, spring + dz + b)]
        edge.profile(g, "arched_fanlight_bars", "timber", outline, -.078, -.052)


def ground_floor(g, edge, side):
    openings = divisions(edge, GROUND_COUNT[side])
    edge.box(g, "ground_stone", "stone", 0, .077, -.19, .026, 0, 4.13)
    edge.box(g, "ground_stone", "stone", edge.length - .077, edge.length, -.19, .026, 0, 4.13)
    for index, (left, right) in enumerate(openings):
        centre, rx = (left + right) / 2, min(.92, (right - left) * .407)
        bottom = .067 if (side == 0 and index == 0) or (side == 2 and index in (1, 3)) else .79
        spring, rz = 2.369, rx * .80
        lo, hi = centre - rx, centre + rx
        edge.box(g, "ground_stone", "stone", left, lo, -.226, .029, 0, 4.13)
        edge.box(g, "ground_stone", "stone", hi, right, -.226, .029, 0, 4.13)
        edge.box(g, "stone_plinth", "plinth", lo, hi, -.211, .074, 0, bottom)
        edge.box(g, "plinth_coping", "carved", lo, hi, -.09, .103, bottom - .035, bottom + .015)
        curve = opening_outline(centre, bottom, spring, rx, rz)[2:]
        edge.profile(g, "ground_arch_spandrel", "stone", list(reversed(curve)) + [(hi, 4.13), (lo, 4.13)], -.226, .030)
        panel = opening_outline(centre, bottom + .017, spring, rx - .056, rz - .045)
        edge.profile(g, "pub_glazing", "glazing", panel, -.118, -.103)
        edge.box(g, "window_depth_backing", "reveal", lo, hi, -.558, -.554, bottom, spring + rz)
        edge.arch(g, "carved_arch_heads", "carved", centre, spring, rx, rz, .114, .012, .109)
        edge.arch(g, "coppery_timber_arches", "timber", centre, spring, rx - .056, rz - .045, .056, -.127, .030)
        for sign in (-1, 1):
            for run, rise, radius in ((.54, .050, .034), (.65, -.013, .039), (.77, -.102, .035)):
                x, z = centre + sign * run * rx, spring + rz + rise
                petal = [(x - radius, z), (x, z - radius * .72),
                         (x + radius, z), (x, z + radius * .72)]
                edge.profile(g, "carved_arch_spandrel_details", "carved", petal, .023, .069)
        for x in (lo, hi):
            edge.box(g, "carved_arch_jambs", "carved", x - .028, x + .028, .026, .098, bottom, spring)
        for x in (lo + .043, centre, hi - .043):
            edge.box(g, "dark_pub_vertical_frames", "timber", x - .025, x + .025, -.117, -.043, bottom + .018, spring)
        edge.box(g, "dark_pub_transoms", "timber", lo, hi, -.119, -.043, spring - .021, spring + .021)
        belt = 1.09 if bottom < .2 else 1.43
        edge.box(g, "dark_pub_lower_rails", "timber", lo + .031, hi - .031, -.119, -.043, belt - .020, belt + .020)
        fanlight_bars(g, edge, centre, spring, rx, rz)
        if bottom < .2:
            for x in (centre - .071, centre + .071):
                g.tube("door_pull_handles", "gold", edge.world(x, -.034, .99), edge.world(x, -.034, 1.22), .018)
        if side != 1 and index in (0, 2):
            x = (right - .055) if index == 0 else (left + .082)
            edge.box(g, "lantern_mounts", "iron", x - .031, x + .031, .023, .169, 3.214, 3.268)
            edge.box(g, "glazed_wall_lanterns", "reveal", x - .086, x + .086, .103, .251, 3.187, 3.389)
            edge.box(g, "lantern_caps", "iron", x - .107, x + .107, .084, .269, 3.384, 3.428)
        if side != 1 and index + 1 < len(openings):
            hanging_basket(g, edge, right)
    courses = ((3.667, 3.722, .104), (3.722, 3.926, .072), (3.926, 3.981, .108), (3.981, 4.119, .081))
    for bottom, top, depth in courses:
        edge.box(g, "layered_ground_cornice", "carved", .031, edge.length - .036, -.027, depth, bottom, top)


def cornice(g, edge, z):
    for bottom, top, depth in ((-.08, -.047, .093), (-.047, .018, .075), (.018, .071, .117)):
        edge.box(g, "cream_floor_bands", "carved", .039, edge.length - .044, -.025, depth, z + bottom, z + top)


def arched_upper_pair(g, edge, centre, w, low, high, offset=0):
    gap, rz = .103, .130
    width = (w - gap) / 2
    for sign in (-1, 1):
        x = centre + sign * (width + gap) / 2
        left, right = x - width / 2, x + width / 2
        spring, rx = high - rz, width / 2
        outline = opening_outline(x, low + .015, spring, rx - .025, rz - .019)
        edge.profile(g, "upper_sash_glazing", "glass", outline, offset - .115, offset - .101)
        edge.box(g, "upper_sash_depth", "reveal", left, right, offset - .372, offset - .363, low, high)
        edge.arch(g, "cream_segmental_heads", "carved", x, spring, rx - .025, rz - .019, .046,
                  offset - .01, offset + .052, 8)
        for bound in (left, right):
            edge.box(g, "cream_sash_jambs", "carved", bound - .025, bound + .025,
                     offset - .021, offset + .061, low, spring + .013)
        edge.box(g, "cream_sash_transoms", "carved", left, right, offset - .113, offset - .066,
                 low + .56 * (high - low) - .024, low + .56 * (high - low) + .024)
    edge.box(g, "cream_sash_sills", "carved", centre - w / 2 - .072, centre + w / 2 + .072,
             offset -.124, offset + .097, low - .062, low + .006)
    edge.box(g, "cream_sash_lintels", "carved", centre - w / 2 - .121, centre + w / 2 + .121,
             offset -.026, offset + .089, high + .045, high + .113)


def upper_wall(g, edge, side, level):
    base, top = ((4.118, 7.17), (7.17, 10.266), (10.266, EAVES))[level]
    cornice(g, edge, base + .029)
    if side == 1 and level > 0:
        edge.box(g, "chamfer_stone_panel_wall", "stone", .015, edge.length - .018, -.213, .024, base, top)
        return
    leader = 0
    end = edge.length
    for left, right in divisions(edge, UPPER_COUNT[side], .231):
        centre = (left + right) / 2
        w = min(1.38, (right - left) * .56) if side != 1 else 1.67
        sill, head = base + .374, top - .449
        lo, hi = centre - w / 2, centre + w / 2
        edge.box(g, "red_brick_upper_wall", "brick", leader, lo, -.217, .016, base, top)
        edge.box(g, "red_brick_spandrels", "brick", lo, hi, -.217, .016, base, sill)
        edge.box(g, "red_brick_spandrels", "brick", lo, hi, -.217, .016, head, top)
        edge.box(g, "central_paired_stone_mullions", "stone", centre - .054, centre + .054, -.174, .031, sill, head)
        arched_upper_pair(g, edge, centre, w, sill, head)
        leader = hi
    edge.box(g, "red_brick_upper_wall", "brick", leader, end, -.217, .016, base, top)
    for row in range(9):
        bottom = base + .128 + row * .303
        if bottom + .176 > top - .062:
            break
        width = .19 if row % 2 else .271
        for left, right in ((.046, .046 + width), (end - .046 - width, end - .046)):
            edge.box(g, "alternating_white_quoins", "carved", left, right, .017, .066, bottom, bottom + .176)


def short_inscription(g, edge, family, words, height, x, z, depth, material="gold"):
    curve = bpy.data.curves.new(PREFIX + family, "FONT")
    curve.body, curve.size, curve.align_x, curve.align_y = words, 1, "CENTER", "CENTER"
    curve.resolution_u, curve.extrude = 3, 0
    source = bpy.data.objects.new(curve.name, curve)
    g.collection.objects.link(source)
    try:
        bpy.context.view_layer.update()
        evaluated = source.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            vertices = [vertex.co.copy() for vertex in mesh.vertices]
            bounds = tuple((min(axis), max(axis)) for axis in zip(*vertices))
            dy = bounds[1][1] - bounds[1][0]
            scale = min(height / dy, (edge.length - .44) / (bounds[0][1] - bounds[0][0]))
            center = tuple((a + b) / 2 for a, b in bounds)
            points = [edge.world(x - (p.x - center[0]) * scale, depth + p.z * .25,
                                 z + (p.y - center[1]) * scale) for p in vertices]
            faces = [tuple(p.vertices[:]) for p in mesh.polygons]
            # Blender text has a mix of small touching outlines. Keep its
            # tessellation rather than joining strokes with a boolean.
            key = (family, material)
            vs, fs = g.batches.setdefault(key, ([], []))
            offset = len(vs)
            vs.extend(tuple(point) for point in points)
            fs.extend(tuple(offset + i for i in face) for face in faces)
        finally:
            evaluated.to_mesh_clear()
    finally:
        bpy.data.objects.remove(source, do_unlink=True)
        bpy.data.curves.remove(curve)


def historic_panels(g, chamfer, portsmouth):
    mid = chamfer.length / 2
    for base, mat in ((7.421, "plaque_black"), (10.562, "plaque_green")):
        width, crown = .755, base + 2.26
        outline = [(mid - width, base), (mid - width, crown - .306), (mid - .65, crown - .306),
                   (mid - .50, crown - .127), (mid - .21, crown - .110), (mid, crown),
                   (mid + .21, crown - .110), (mid + .50, crown - .127), (mid + .65, crown - .306),
                   (mid + width, crown - .306), (mid + width, base)]
        chamfer.profile(g, "historic_chamfer_panels", mat, outline, .018, .049)
        chamfer.arch(g, "carved_chamfer_panel_crown", "carved", mid, crown - .319, width, .294,
                     .067, .025, .084)
        for side in (-1, 1):
            x = mid + side * (width + .047)
            chamfer.box(g, "carved_chamfer_panel_edges", "carved", x - .033, x + .033,
                        .022, .088, base - .047, crown - .320)
    for words, z, h in (("HOARE", 9.334, .218), ("& CO'S", 9.032, .144),
                        ("CELEBRATED", 8.739, .126), ("THREE GUINEA", 8.435, .126), ("STOUT", 8.055, .229)):
        short_inscription(g, chamfer, "historic_gold_letters", words, h, mid, z, .057)
    for words, z in (("GEORGE", 12.321), ("FOURTH", 10.847)):
        short_inscription(g, chamfer, "historic_gold_letters", words, .154, mid, z, .057)
    disc = [(mid + .302 * math.cos(i * math.tau / 22), 11.641 + .302 * math.sin(i * math.tau / 22)) for i in range(22)]
    chamfer.profile(g, "portrait_medallion", "portrait", disc, .048, .081)
    profile = [(.125, -.177), (.055, -.160), (-.100, -.206), (-.091, -.143),
               (-.149, -.111), (-.175, -.076), (-.166, -.047), (-.196, .005),
               (-.169, .046), (-.149, .111), (-.088, .143), (-.054, .184),
               (.038, .195), (.110, .168), (.154, .126), (.147, .073),
               (.175, .042), (.147, -.005), (.161, -.051), (.116, -.095)]
    chamfer.profile(g, "side_profile_medallion_relief", "portrait_relief",
                    [(mid - x, 11.641 + z) for x, z in profile], .078, .109)
    short_inscription(g, portsmouth, "public_house_window_sign", "GEORGE IV", .126, portsmouth.length / 2, 2.03, -.063)


def roof(g, ring, elevations):
    # Use the photographed dark mansard and independent stone dormer heads.
    polygon = list(reversed(ring))
    centroid = sum((Vector(p) for p in polygon), Vector((0, 0))) / len(polygon)
    top = [centroid + (Vector(p) - centroid) * .73 for p in polygon]
    n = len(polygon)
    points = [(*p, EAVES) for p in polygon] + [(*p, RIDGE) for p in top]
    faces = [tuple(reversed(range(n))), tuple(range(n, n * 2))]
    faces += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    g.add("dark_mansard_roof", "slate", points, faces)
    for side, edge in enumerate(elevations[:3]):
        cornice(g, edge, EAVES - .032)
        for left, right in divisions(edge, UPPER_COUNT[side], .285):
            mid, width = (left + right) / 2, 1.43 if side != 1 else 1.79
            eave_d, head = -.123, 16.044 if side != 1 else 16.239
            for x0, x1 in ((mid - width / 2 - .145, mid - width / 2), (mid + width / 2, mid + width / 2 + .145)):
                edge.box(g, "attic_stone_dormer_cheeks", "stone", x0, x1, -.714, -.048, 13.552, head + .134)
            edge.box(g, "attic_stone_dormer_caps", "carved", mid - width / 2 - .179,
                     mid + width / 2 + .179, -.726, -.036, head + .104, head + .195)
            edge.box(g, "attic_stone_dormer_sills", "stone", mid - width / 2 - .157,
                     mid + width / 2 + .157, -.723, -.044, 13.551, 13.952)
            edge.box(g, "attic_pair_centres", "stone", mid - .052, mid + .052, -.604, -.097, 13.956, head)
            arched_upper_pair(g, edge, mid, width, 13.972, head, eave_d)
    side_roof = elevations[2]
    x = side_roof.length * .63
    side_roof.box(g, "observed_brick_chimney", "brick", x - .262, x + .262, -1.22, -.664, 14.32, 16.766)
    side_roof.box(g, "observed_chimney_coping", "stone", x - .298, x + .298, -1.27, -.61, 16.698, 16.805)
    g.tube("terracotta_chimney_pots", "brick", side_roof.world(x, -.954, 16.75), side_roof.world(x, -.954, 17.09), .092)


def construct(g, ring, elevations):
    g.prism("foundation_plinth", "plinth", ring, -.055, .083)
    for side, edge in enumerate(elevations[:3]):
        ground_floor(g, edge, side)
        for level in range(3):
            upper_wall(g, edge, side, level)
    for edge in elevations[3:]:
        edge.box(g, "party_wall_closure", "brick", .013, edge.length - .016, -.210, 0, 0, EAVES)
    historic_panels(g, elevations[1], elevations[0])
    roof(g, ring, elevations)


def verify_fit():
    registration = read(SOURCE)
    _, elevations, original = registered_elevations(registration)
    scene = bpy.data.scenes.get("00_CAMPUS_COMPLETE") or bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    collection = bpy.data.collections[COLLECTION]
    objects = [obj for obj in collection.objects if obj.name.startswith(PREFIX)]
    assert objects and all(obj.name in scene.objects for obj in objects)
    assert all(obj.type == "MESH" and obj.parent is None and not obj.constraints for obj in objects)
    points = [obj.matrix_world @ v.co for obj in objects for v in obj.data.vertices]
    clearances = []
    for edge, key in zip(original[3:], ("KGS", "LCH")):
        minimum = min((point - edge.start).dot(-edge.outward) for point in points)
        assert minimum > registration["sharedEdgeMaxNativeInsetM"][key] + .002, (key, minimum)
        clearances.append(round(minimum, 5))
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    for side, edge in enumerate(elevations[:3]):
        for left, right in divisions(edge, GROUND_COUNT[side]):
            x = (left + right) / 2 + .185
            hit, _, _, _, target, _ = scene.ray_cast(graph, edge.world(x, .392, 1.89), -edge.outward, distance=.75)
            assert hit and target.name.startswith(PREFIX + "pub_glazing"), (side, x, target.name if hit else None)
    triangles = sum(len(face.vertices) - 2 for obj in objects for face in obj.data.polygons)
    assert triangles < 21500, triangles
    return {"mappedAreaM2": registration["footprintAreaM2"], "objects": len(objects), "triangles": triangles,
            "groundArches": list(GROUND_COUNT), "groundGlassProbes": sum(GROUND_COUNT),
            "upperPairBays": list(UPPER_COUNT), "mansardDormers": sum(UPPER_COUNT),
            "KGSBorderInsideM": clearances[0], "LCHBorderInsideM": clearances[1],
            "addedImages": 0, "atticHighestZ": round(max(point.z for point in points), 3)}


def view_records(elevations):
    chamfer, portugal = elevations[1], elevations[2]
    def web(point):
        return [point.x, point.z, -point.y]
    views = (
        ("giv-exterior", "George IV街角与屋顶", chamfer.world(chamfer.length / 2 + 1, 25, 9.2),
         chamfer.world(chamfer.length / 2, -3.67, 8.0), 40),
        ("giv-entrance", "Portugal Street拱窗与转角徽牌", portugal.world(portugal.length / 2 - 2.64, 13.3, 3.85),
         portugal.world(portugal.length / 2 - .57, -.26, 4.38), 49),
    )
    return [{"code": "GIV", "name": name, "label": title,
             "view": {"position": web(eye), "target": web(target), "fov": fov}}
            for name, title, eye, target, fov in views]


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    registration = evidence()
    OUT.mkdir(parents=True, exist_ok=True)
    scene = bpy.data.scenes.new(SCENE)
    collection = bpy.data.collections.new(COLLECTION)
    scene.collection.children.link(collection)
    bpy.context.window.scene = scene
    geometry = RoomGeometry(collection, PREFIX)
    build_finishes(geometry)
    ring, elevations, _ = registered_elevations(registration)
    construct(geometry, ring, elevations)
    objects = geometry.finish()
    fit = verify_fit()
    views = view_records(elevations)
    bpy.data.libraries.write(str(COMPONENT), {scene, collection}, fake_user=True, compress=True)
    sources = registration["evidence"] + [{"path": str(SOURCE.relative_to(ROOT)), "sha256": sha(SOURCE),
                   "url": registration["fsa"]["url"], "role": "Independent siting, overlap survey and photo log"}]
    write(OUT / "audit.json", {
        "version": 304, "building": "GIV", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in objects], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in objects},
        "sources": sources, "sourceHashes": {entry["path"]: entry["sha256"] for entry in sources},
        "gallerySuggestions": views, "fit": fit,
        "registration": {"mapWay": registration["mapWay"], "nativeRing": ring, "fsa": registration["fsa"],
                         "LCHThreshold": registration["lchThreshold"], "adjacentOrigin": "LCH and KGS retain the existing party-edge projection"},
        "limitations": [
            "The dated September 2025 street photograph and the September 2026 Marshall view support the two public faces and chamfer.",
            "Heights, depth, moulding profiles, glazing values, dormer slopes and portrait lettering are photo-guided approximations.",
            "The roof follows the visible mansard and dormers. Unseen sides have only the closure needed for the exterior.",
        ],
    })
    print("GIV304_COMPONENT_READY", fit, flush=True)


def attach_component(audit):
    campus = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    assert COLLECTION not in bpy.data.collections
    root = bpy.data.collections.new("GIV_George IV")
    bpy.data.collections["02_LSE_BUILDINGS"].children.link(root)
    collection = bpy.data.collections.new(COLLECTION)
    root.children.link(collection)
    with bpy.data.libraries.load(str(COMPONENT)) as (data, target):
        assert set(data.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        collection.objects.link(obj)
    bpy.context.window.scene = campus
    bpy.context.view_layer.update()
    return collection


def render(collection, gallery):
    scene = bpy.data.scenes.new(PREFIX + "street_review")
    for part in (collection, bpy.data.collections["LCH_EXTERIOR"], bpy.data.collections["KGS_EXTERIOR"],
                 bpy.data.collections["00_SITE"]):
        scene.collection.children.link(part)
    bpy.context.window.scene = scene
    camera = bpy.data.objects.new(PREFIX + "camera", bpy.data.cameras.new(PREFIX + "camera"))
    scene.collection.objects.link(camera)
    camera.data.sensor_fit = "VERTICAL"
    scene.camera = camera
    light = bpy.data.objects.new(PREFIX + "sun", bpy.data.lights.new(PREFIX + "sun", "SUN"))
    scene.collection.objects.link(light)
    light.data.energy, light.data.angle = 2.4, .18
    light.rotation_euler = (.62, -.32, .31)
    scene.world = bpy.data.worlds.new(PREFIX + "daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.72, .795, .86, 1)
    sky.inputs["Strength"].default_value = .61
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 1160, 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for job in gallery:
        view = job["view"]
        camera.location = (view["position"][0], -view["position"][2], view["position"][1])
        target = Vector((view["target"][0], -view["target"][2], view["target"][1]))
        camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.angle_y = math.radians(view["fov"])
        path = OUT / (job["name"] + ".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    return views


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"]
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    original = {obj.name: obj.hide_render for obj in bpy.data.objects}
    surrounding = [obj for name in ("LCH_EXTERIOR", "KGS_EXTERIOR", "LCH_ENTRY303_study")
                   for obj in bpy.data.collections[name].all_objects]
    protected = {obj.name: object_fingerprint(obj) for obj in surrounding}
    collection = attach_component(audit)
    assert {obj.name: object_fingerprint(obj) for obj in collection.objects} == audit["addedFingerprints"]
    assert {mat.name: material_fingerprint(mat) for obj in collection.objects
            for mat in obj.data.materials} == audit["newMaterialGraphs"]
    assert {name: bpy.data.objects[name].hide_render for name in original} == original
    assert {obj.name: object_fingerprint(obj) for obj in surrounding} == protected
    fit = verify_fit()
    assert fit == audit["fit"]
    views = render(collection, audit["gallerySuggestions"])
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit["componentSha256"]
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-george-iv-exterior-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit, "views": views,
        "originalNamesAndRenderFlagsChecked": len(original), "protectedLchKgsFingerprints": len(protected),
    })
    print("GIV304_REOPENED", fit, flush=True)


if __name__ == "__main__":
    build()

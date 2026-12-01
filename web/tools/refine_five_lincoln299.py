"""Rebuild the photographed south frontage of 5 Lincoln's Inn Fields in Blender."""

import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v298-verified/LSE_campus_detailed_v298.blend"
BASE_SHA = "0ad6ced553c1b062c01c3ea65e29b8c4c0fe0db5b75bc3e164f1ede5ae5a0ab0"
OUT = ROOT / "result/blender/five-lincoln299"
SITE = ROOT / "result/blender/site_geometry.json"
COLLECTION = "5LF_EXTERIOR"
PREFIX = "5LF299_"
REFS = ROOT / "data/建筑图片/5LF_5 Lincoln_s Inn Fields"
ESTATE = "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate"
HANDBOOK = ("https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/"
            "Property-and-Space/LSE-Property-Handbook.pdf#page=53")
LIST_ENTRY = "https://historicengland.org.uk/listing/the-list/list-entry/1379324"
SOURCES = (
    (REFS / "01_建筑实拍/exteriors_lse_estate_012.jpg", ESTATE,
     "Complete photographed frontage. Upper window centres, head and sill levels, parapet and pale lower storey."),
    (ROOT / "data/documents/property_handbook.pdf", HANDBOOK,
     "Page 53. Enlarged crop of the estate photograph shows the gauged arches, stucco joints and sash pattern."),
    (ROOT / "data/collections/small_buildings_round3/sources.json", None,
     "Source inventory distinguishes the faculty apartment and 1975 archive photographs from the street view."),
    (SITE, None, "Accepted OSM footprint and street face registration for way/1184094775."),
)
ARCHIVE = (
    "5LF_D5_head_brick", "5LF_D5_pier_brick", "5LF_D5_spandrel_brick",
    "5LF_D5_cornice_brick", "5LF_D5_cornice_white", "5LF_D5_sill_white",
    "5LF_D5_horizontal_rail_frame", "5LF_D5_jamb_frame", "5LF_D5_sash_vertical_frame",
    "5LF_D5_segmental_plaster", "5LF_D5_segmental_frame", "5LF_D5_segmental_mortar",
    "5LF_D5_segmental_door", "5LF_D5_segmental_brass",
    "5LF_D5_V16_glazing_seal", "5LF_D5_V16_reveal_bead",
    "5LF_D5_V16_sill_end_joint", "5LF_D5_V16_timber_weatherboard",
    "5LF_D5_V17_head_lining", "5LF_D5_V17_inner_sash_stop",
    "5LF_D5_V17_parting_groove", "5LF_D5_V17_sash_box_lining",
    "5LF_D5_V17_sill_apron", "5LF_D5_V17_sill_undercut",
    "GLASS181_5LF_NEXT_GLAZING_upper_panes", "GLASS181_5LF_NEXT_GLAZING_ground_panes",
)
TOP = 14.17
BRICK_BASE, BRICK_HEAD = 4.37, 14.0
UPPER_X = (.225, .490, .755)
UPPER_LEVELS = ((.003, .262), (.387, .579), (.691, .855))
BRICK_FACE, STUCCO_FACE, BACK = .006, .020, -.245
FRAME_FACE, GLASS_FACE = -.084, -.137
THRESHOLD, LANDING_HEIGHT = .840, .838
GROOVES = (1.21, 1.77, 2.33, 2.89, 3.45)
GROOVE_HALF_WIDTH, GROOVE_DEPTH = .007, .011
BOX_FACES = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


class Frontage:
    """Local x runs from street-right to street-left. Depth increases toward the square."""

    def __init__(self):
        footprint = next(building for building in read(SITE)["buildings"]
                         if building["id"] == "way/1184094775")
        self.origin, end = (Vector((*point, 0)) for point in footprint["rings"][0][1:3])
        length_vector = end - self.origin
        self.length = length_vector.length
        self.axis = length_vector.normalized()
        self.outward = Vector((-self.axis.y, self.axis.x, 0))
        assert self.outward.dot(end - Vector((*footprint["center"], 0))) > 0
        up = Vector((0, 0, 1))
        transform = Matrix((self.axis, self.outward, up)).transposed().to_4x4()
        transform.translation = self.origin
        self.to_world = transform
        self.to_local = transform.inverted()
        self.upper = [
            [Opening(center * self.length, .139 * self.length,
                     BRICK_BASE + low * (BRICK_HEAD - BRICK_BASE),
                     BRICK_BASE + high * (BRICK_HEAD - BRICK_BASE))
             for center in UPPER_X] for low, high in UPPER_LEVELS
        ]
        self.ground = [
            Opening(.313 * self.length, 1.04, 1.80, 3.445, .109),
            Opening(.567 * self.length, 1.05, 1.80, 3.445, .109),
        ]
        self.door = Opening(5 * self.length / 6, 1.115, THRESHOLD, 3.445, .109)


@dataclass(frozen=True)
class Opening:
    center: float
    width: float
    sill: float
    spring: float
    rise: float = 0.0

    @property
    def left(self):
        return self.center - self.width / 2

    @property
    def right(self):
        return self.center + self.width / 2

    def head(self, x):
        if not self.rise:
            return self.spring
        radius = (self.width ** 2 / 4 + self.rise ** 2) / (2 * self.rise)
        return self.spring + self.rise - radius + math.sqrt(radius ** 2 - (x - self.center) ** 2)

    def head_samples(self):
        sections = 8 if self.rise else 1
        return [self.left + self.width * i / sections for i in range(sections + 1)]

    def outline(self):
        return [(self.left, self.sill), (self.right, self.sill),
                *((x, self.head(x)) for x in reversed(self.head_samples()))]


class Batch:
    """Coalesce matching vertices and use street coordinates for brick UV continuity."""

    def __init__(self):
        self.vertices = []
        self.indices = {}
        self.faces = []
        self.uvs = []

    def face(self, points, uv=None):
        points = list(points)
        indices = []
        for point in points:
            key = tuple(round(value, 8) for value in point)
            index = self.indices.get(key)
            if index is None:
                index = len(self.vertices)
                self.indices[key] = index
                self.vertices.append(point)
            if not indices or indices[-1] != index:
                indices.append(index)
        if indices and indices[0] == indices[-1]:
            indices.pop()
        if len(indices) < 3:
            return
        self.faces.append(indices)
        if uv is None:
            measure = max(p[0] for p in points) - min(p[0] for p in points)
            self.uvs.append([(self.vertices[i][0 if measure > 1e-6 else 1], self.vertices[i][2])
                             for i in indices])
        else:
            assert len(uv) == len(indices)
            self.uvs.append(uv)

    def surface(self, outline, depth, front=True, uv=None):
        outline = list(reversed(outline)) if front else outline
        self.face(((x, depth, z) for x, z in outline), uv)

    def strip(self, left, right, lower, upper, depth):
        self.surface([(left, lower[0]), (right, lower[1]),
                      (right, upper[1]), (left, upper[0])], depth)

    def box(self, x0, x1, d0, d1, z0, z1):
        coords = [(x, depth, z) for z in (z0, z1)
                  for x, depth in ((x0, d0), (x1, d0), (x1, d1), (x0, d1))]
        for face in BOX_FACES:
            self.face(coords[index] for index in face)

    def sleeve(self, outer, inner):
        for i in range(len(outer)):
            j = (i + 1) % len(outer)
            self.face((outer[j], outer[i], inner[i], inner[j]))

    def object(self, frontage, role, material):
        name = PREFIX + role
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(material)
        assert not mesh.validate(verbose=False)
        mesh.update()
        uv = mesh.uv_layers.new(name="SurfaceUV")
        for face, coordinates in zip(mesh.polygons, self.uvs):
            for index, point in zip(face.loop_indices, coordinates):
                uv.uv[index].vector = point
        obj = bpy.data.objects.new(name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        obj.matrix_world = frontage.to_world
        return obj


def at_depth(outline, depth):
    return [(x, depth, z) for x, z in outline]


def band(wall, left, right, low, high, depth=BRICK_FACE):
    wall.strip(left, right, (low, low), (high, high), depth)
    wall.surface([(left, low), (right, low), (right, high), (left, high)], BACK, front=False)


def upper_masonry(frontage, masonry):
    """Fit the photographed window grid within the retained parapet and first-floor string."""
    lower = BRICK_BASE
    for row in frontage.upper:
        sill, head = row[0].sill, row[0].spring
        arch_height, splay = .195, .125
        band(masonry, 0, frontage.length, lower, sill)
        x = 0
        for opening in row:
            left, right = opening.left, opening.right
            band(masonry, x, left, sill, head)
            outer = opening.outline()
            masonry.sleeve(at_depth(outer, BRICK_FACE), at_depth(outer, BACK))
            x = right
        band(masonry, x, frontage.length, sill, head)
        x = 0
        for opening in row:
            left, right = opening.left, opening.right
            high = head + arch_height
            top_left = x + splay if x else 0
            for depth, front in ((BRICK_FACE, True), (BACK, False)):
                masonry.surface([(x, head), (left, head), (left - splay, high), (top_left, high)], depth, front)
            masonry.surface([(left, head), (right, head), (right + splay, high), (left - splay, high)],
                            BACK, front=False)
            # An unbroken trapezoidal course with UVs following the eleven voussoirs.
            count = 11
            for i in range(count):
                f0, f1 = i / count, (i + 1) / count
                a, b = left + opening.width * f0, left + opening.width * f1
                c, d = left - splay + (opening.width + 2 * splay) * f0, left - splay + (opening.width + 2 * splay) * f1
                outline = [(a, head), (b, head), (d, high), (c, high)]
                u0, u1 = .225 * i, .225 * (i + 1)
                masonry.surface(outline, BRICK_FACE, uv=[(u0, .060), (u1, .060), (u1, .019), (u0, .019)])
            x = right
        for depth, front in ((BRICK_FACE, True), (BACK, False)):
            masonry.surface([(x, head), (frontage.length, head), (frontage.length, high),
                             (x + splay, high)], depth, front)
        lower = high
    band(masonry, 0, frontage.length, lower, BRICK_HEAD)


def clip_height(outline, z, keep_above):
    result = []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        inside_a = (a[1] >= z) if keep_above else (a[1] <= z)
        inside_b = (b[1] >= z) if keep_above else (b[1] <= z)
        if inside_a:
            result.append(a)
        if inside_a != inside_b:
            result.append((a[0] + (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1]), z))
    return result


def stucco_depth(z):
    nearest = min(abs(z - center) for center in GROOVES)
    fraction = max(0.0, 1 - nearest / GROOVE_HALF_WIDTH)
    return STUCCO_FACE - GROOVE_DEPTH * fraction


def stucco_panel(batch, outline):
    breaks = (0, *(z + offset for z in GROOVES for offset in (-GROOVE_HALF_WIDTH, 0, GROOVE_HALF_WIDTH)),
              4.24)
    for low, high in zip(breaks, breaks[1:]):
        piece = clip_height(clip_height(outline, low, True), high, False)
        if len(piece) >= 3:
            batch.face((x, stucco_depth(z), z) for x, z in reversed(piece))
    batch.surface(outline, BACK, front=False)


def segmental_reveal(batch, opening, inner, depth):
    profile = opening.outline()
    jamb_breaks = sorted(z + offset for z in GROOVES for offset in (-GROOVE_HALF_WIDTH, 0, GROOVE_HALF_WIDTH)
                         if opening.sill < z + offset < opening.spring)
    outer = [(opening.left, z) for z in reversed(jamb_breaks)] + profile[:2]
    outer += [(opening.right, z) for z in jamb_breaks] + profile[2:]
    inside = [(inner.center + (x - opening.center) * inner.width / opening.width,
               z - (opening.spring - inner.spring) * (z - opening.sill) / (opening.head(x) - opening.sill))
              for x, z in outer]
    front = [(x, stucco_depth(z), z) for x, z in outer]
    if inner is not opening:
        mid = [(a[0] * .38 + b[0] * .62, -.032, a[1] * .38 + b[1] * .62)
               for a, b in zip(outer, inside)]
        batch.sleeve(front, mid)
        front = mid
    batch.sleeve(front, at_depth(inside, depth))


def lower_masonry(frontage, stucco):
    x = 0
    for opening in [*frontage.ground, frontage.door]:
        left, right = opening.left, opening.right
        stucco_panel(stucco, [(x, 0), (left, 0), (left, 4.24), (x, 4.24)])
        stucco_panel(stucco, [(left, 0), (right, 0), (right, opening.sill), (left, opening.sill)])
        for a, b in zip(opening.head_samples(), opening.head_samples()[1:]):
            stucco_panel(stucco, [(a, opening.head(a)), (b, opening.head(b)), (b, 4.24), (a, 4.24)])
        x = right
    stucco_panel(stucco, [(x, 0), (frontage.length, 0), (frontage.length, 4.24), (x, 4.24)])
    for opening in frontage.ground:
        segmental_reveal(stucco, opening, opening, FRAME_FACE)
    opening = frontage.door
    inner = Opening(opening.center, opening.width - .10, opening.sill, opening.spring - .043, opening.rise - .008)
    segmental_reveal(stucco, opening, inner, -.151)
    return inner


def glazing_clearance(opening):
    return opening.left + .052, opening.right - .052


def sash(opening, wood, glass):
    lo, hi = glazing_clearance(opening)
    meeting = opening.sill + (opening.spring - opening.sill) * .51
    muntin = (opening.center - .012, opening.center + .012)
    xs = sorted({*opening.head_samples(), lo, hi, *muntin})
    for a, b in zip(xs, xs[1:]):
        head = (opening.head(a), opening.head(b))
        inside = (head[0] - .045, head[1] - .045)
        bottom = (opening.sill, opening.sill)
        start = (opening.sill + .049, opening.sill + .049)
        wood.strip(a, b, bottom, start, FRAME_FACE)
        wood.strip(a, b, inside, head, FRAME_FACE)
        center = (a + b) / 2
        if center <= lo or center >= hi or muntin[0] <= center <= muntin[1]:
            wood.strip(a, b, start, inside, FRAME_FACE)
            continue
        wood.strip(a, b, (meeting - .018,) * 2, (meeting + .018,) * 2, FRAME_FACE)
        for (z0, z1), depth in (((start, (meeting - .018,) * 2), GLASS_FACE - .011),
                                (((meeting + .018,) * 2, inside), GLASS_FACE)):
            pane = [(a, z0[0]), (b, z0[1]), (b, z1[1]), (a, z1[0])]
            glass.surface(pane, depth)
            sides = [(0, 1), (2, 3)]
            if a in (lo, muntin[1]):
                sides.append((3, 0))
            if b in (muntin[0], hi):
                sides.append((1, 2))
            for i, j in sides:
                wood.face((*at_depth([pane[j], pane[i]], FRAME_FACE),
                           *at_depth([pane[i], pane[j]], depth)))


def panelled_entry(opening, timber, glass, hardware, landing):
    depth = -.151
    inner_left, inner_right = opening.left + .059, opening.right - .059
    transom = 3.139
    timber.strip(opening.left, opening.right, (opening.sill,) * 2, (opening.sill + .095,) * 2, depth)
    for x0, x1 in ((opening.left, inner_left), (inner_right, opening.right)):
        timber.strip(x0, x1, (opening.sill + .095,) * 2, (transom,) * 2, depth)
    stile = (opening.center - .030, opening.center + .030)
    timber.strip(*stile, (opening.sill + .095,) * 2, (transom,) * 2, depth)
    for a, b in ((inner_left, stile[0]), (stile[1], inner_right)):
        base = opening.sill + .095
        for top in (1.50, 2.14, 2.99):
            timber.strip(a, b, (base,) * 2, (base + .075,) * 2, depth)
            frame = [(a, base + .075), (b, base + .075), (b, top), (a, top)]
            panel = [(a + .026, base + .10), (b - .026, base + .10),
                     (b - .026, top - .027), (a + .026, top - .027)]
            timber.sleeve(at_depth(frame, depth), at_depth(panel, depth - .023))
            timber.surface(panel, depth - .023)
            base = top
        timber.strip(a, b, (base,) * 2, (transom,) * 2, depth)
    xs = sorted({*opening.head_samples(), inner_left, inner_right})
    for a, b in zip(xs, xs[1:]):
        head = (opening.head(a), opening.head(b))
        if inner_left <= a and b <= inner_right:
            inset = (head[0] - .041, head[1] - .041)
            glass.surface([(a, transom), (b, transom), (b, inset[1]), (a, inset[0])], -.187)
            timber.strip(a, b, inset, head, depth)
        else:
            timber.strip(a, b, (transom,) * 2, head, depth)
    x = inner_left + .11
    hardware.box(x - .016, x + .016, depth, depth + .025, 1.704, 1.755)
    landing.box(opening.left - .024, opening.right + .024, -.170, .310, LANDING_HEIGHT - .08, LANDING_HEIGHT)


def create_finishes():
    materials = bpy.data.materials
    brick = materials["5LF_brick"].copy()
    brick.name = PREFIX + "yellow_stock_brick"
    brick.diffuse_color = (.349, .239, .111, 1)
    nodes, links = brick.node_tree.nodes, brick.node_tree.links
    pbr = nodes["Principled BSDF"]
    pbr.inputs["Base Color"].default_value = brick.diffuse_color
    texture = next(node for node in nodes if node.type == "TEX_BRICK")
    texture.inputs["Color1"].default_value = (.405, .283, .132, 1)
    texture.inputs["Color2"].default_value = (.277, .176, .069, 1)
    texture.inputs["Mortar"].default_value = (.253, .214, .150, 1)
    texture.inputs["Mortar Size"].default_value = .0045
    bump = nodes.new("ShaderNodeBump")
    bump.invert = True
    bump.inputs["Strength"].default_value = .26
    bump.inputs["Distance"].default_value = .009
    links.new(texture.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], pbr.inputs["Normal"])
    stucco = materials["5LF_V55_plaster"].copy()
    stucco.name = PREFIX + "pale_lime_stucco"
    stucco.diffuse_color = (.705, .704, .679, 1)
    pbr = stucco.node_tree.nodes["Principled BSDF"]
    pbr.inputs["Base Color"].default_value = stucco.diffuse_color
    pbr.inputs["Roughness"].default_value = .81
    return {
        "stock_brick_and_gauged_heads": brick,
        "rusticated_lime_stucco": stucco,
        "stringcourse_and_sills": materials["5LF_white"],
        "low_parapet_coping": materials["5LF_V91_weathered_chimney_brick"],
        "painted_recessed_sashes": materials["5LF_frame"],
        "neutral_sash_and_fanlight_glass": materials["5LF_NEXT_5LF_NEXT_GLAZING_upper_optics"],
        "recessed_panelled_door": materials["5LF_V55_door"],
        "door_hardware": materials["5LF_V55_brass"],
        "entry_threshold": materials["5LF_slate"],
    }


def construct():
    frontage = Frontage()
    finishes = create_finishes()
    batches = {role: Batch() for role in finishes}
    brick, stucco, stone, coping, wood, glass, door, hardware, landing = batches.values()
    upper_masonry(frontage, brick)
    door_opening = lower_masonry(frontage, stucco)
    stone.box(0, frontage.length, BACK, .093, 4.24, BRICK_BASE)
    coping.box(0, frontage.length, BACK, .032, BRICK_HEAD, TOP)
    for row in frontage.upper:
        for opening in row:
            if opening.sill > 4.6:
                stone.box(opening.left - .043, opening.right + .043, -.068, .106,
                          opening.sill - .055, opening.sill + .008)
            sash(opening, wood, glass)
    for opening in frontage.ground:
        stone.box(opening.left - .045, opening.right + .045, -.052, .079,
                  opening.sill - .060, opening.sill + .008)
        sash(opening, wood, glass)
    panelled_entry(door_opening, door, glass, hardware, landing)
    return [batch.object(frontage, role, finishes[role]) for role, batch in batches.items()]


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert not obj.hide_render and obj.name in bpy.data.collections[COLLECTION].objects
        obj.hide_render = True
        set_layer_hidden(obj, True)


def activate_campus():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def verify_fit():
    """Resolve first hits on the full campus after the candidate has been appended."""
    activate_campus()
    frontage = Frontage()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    assert all(bpy.data.objects[name].hide_render and bpy.data.objects[name].hide_get() for name in ARCHIVE)

    def first(x, depth, z, direction, distance):
        origin = frontage.to_world @ Vector((x, depth, z))
        hit, point, _, _, obj, _ = scene.ray_cast(graph, origin, direction, distance=distance)
        return (obj.name, frontage.to_local @ point) if hit else (None, None)

    def front(x, z, role, depth, start=.65):
        name, location = first(x, start, z, -frontage.outward, 1.20)
        assert name == PREFIX + role and abs(location.y - depth) < .00012, (x, z, name, location)

    windows = [opening for row in frontage.upper for opening in row] + frontage.ground
    sash_probes = glass_probes = 0
    for opening in windows:
        height = opening.spring - opening.sill
        for offset in (-.39, -.20, .20, .39):
            x = opening.center + opening.width * offset
            for fraction in (.19, .41, .63, .86):
                z = opening.sill + height * fraction
                d = GLASS_FACE - .011 if fraction < .51 else GLASS_FACE
                front(x, z, "neutral_sash_and_fanlight_glass", d)
                assert first(x, d - .004, z, -frontage.outward, 2.0)[0] is None, (x, z)
                glass_probes += 1
        for x, z in ((opening.left + .022, opening.sill + height * .41),
                     (opening.right - .022, opening.sill + height * .63),
                     (opening.center, opening.sill + height * .63),
                     (opening.center - .19, opening.sill + height * .51)):
            front(x, z, "painted_recessed_sashes", FRAME_FACE)
            sash_probes += 1
    for row in frontage.upper:
        for opening in row:
            front(opening.center, opening.spring + .096, "stock_brick_and_gauged_heads", BRICK_FACE)
    front(frontage.door.center, 3.232, "neutral_sash_and_fanlight_glass", -.187)
    front(frontage.door.center, 2.345, "recessed_panelled_door", -.151)
    for z in (2.33, 2.89, 3.45):
        front(.75, z, "rusticated_lime_stucco", STUCCO_FACE - GROOVE_DEPTH)
        front(.75, z + .027, "rusticated_lime_stucco", STUCCO_FACE)
    for depth in (.06, .26):
        name, location = first(frontage.door.center, depth, 1.55, Vector((0, 0, -1)), 1.0)
        assert name == PREFIX + "entry_threshold" and abs(location.z - LANDING_HEIGHT) < 2e-5, (name, location)

    faces = Counter()
    triangle_count = 0
    objects = [obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX)]
    for obj in objects:
        assert not obj.hide_render and not obj.hide_get() and not obj.modifiers
        mesh = obj.data
        assert mesh.uv_layers and all(face.area > 1e-9 for face in mesh.polygons), obj.name
        mesh.calc_loop_triangles()
        triangle_count += len(mesh.loop_triangles)
        for face in mesh.polygons:
            key = tuple(sorted(tuple(round(c, 6) for c in mesh.vertices[i].co) for i in face.vertices))
            faces[key] += 1
    duplicates = sum(n - 1 for n in faces.values())
    assert duplicates == 0 and triangle_count < 2400, (duplicates, triangle_count)
    glass = bpy.data.objects[PREFIX + "neutral_sash_and_fanlight_glass"].data.materials[0]
    material = glass.node_tree.nodes["Principled BSDF"]
    assert abs(glass["webOpacity"] - .78) < 1e-6
    assert abs(material.inputs["Transmission Weight"].default_value - .38) < 1e-6
    assert not any(node.type == "TEX_IMAGE" for obj in objects for material in obj.data.materials
                   for node in material.node_tree.nodes)
    return {
        "registeredWidthM": round(frontage.length, 4), "parapetTopM": TOP,
        "upperSashes": 9, "groundSashes": 2, "fanlights": 1, "gaugedHeads": 9,
        "frontPaneProbes": glass_probes, "clearBehindPaneProbes": glass_probes, "behindPaneDepthM": 2.0,
        "woodFrameProbes": sash_probes, "minimumFrontRecessM": round(BRICK_FACE - FRAME_FACE, 3),
        "stuccoGrooveProbes": 6, "thresholdProbes": 2, "duplicateCandidateFaces": duplicates,
        "triangles": triangle_count, "embeddedImageTextures": 0,
        "glazingWebOpacity": .78, "nativeGlazingTransmission": .38,
    }


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate_campus()


def snapshots():
    members = bpy.data.collections[COLLECTION].all_objects
    return {obj.name: (object_fingerprint(obj), obj.hide_render, obj.hide_get()) for obj in members
            if not obj.name.startswith(PREFIX)}


def assert_source_preserved(before):
    expected = {name: (digest, True, True) if name in ARCHIVE else (digest, render, viewport)
                for name, (digest, render, viewport) in before.items()}
    assert snapshots() == expected


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists(), "Place the candidate in a new output directory before rebuilding."
    before = snapshots()
    original_materials = set(bpy.data.materials.keys())
    objects = construct()
    archive()
    fit = verify_fit()
    assert_source_preserved(before)
    archived_triangles = 0
    for name in ARCHIVE:
        mesh = bpy.data.objects[name].data
        mesh.calc_loop_triangles()
        archived_triangles += len(mesh.loop_triangles)
    materials = {mat for obj in objects for mat in obj.data.materials}
    added_materials = {mat.name: material_fingerprint(mat) for mat in materials if mat.name not in original_materials}
    reused_materials = {mat.name: material_fingerprint(mat) for mat in materials if mat.name in original_materials}
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    sources = [{"path": str(path.relative_to(ROOT)), "sha256": sha(path), "url": url, "scope": scope}
               for path, url, scope in SOURCES]
    write(OUT / "audit.json", {
        "version": 299, "building": "5LF", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "addedObjects": [obj.name for obj in objects], "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in objects},
        "newMaterialGraphs": added_materials, "reusedMaterialGraphs": reused_materials,
        "sourceHashes": {source["path"]: source["sha256"] for source in sources},
        "sources": sources, "heritageListing": LIST_ENTRY, "fit": fit, "triangles": fit["triangles"],
        "supersededRawTriangles": archived_triangles,
        "photoRegistration": {
            "sourceImageResolution": [350, 628],
            "upperControlPixelsTLTRBRBL": [[79.5, 147.4], [286.5, 147.8], [310.0, 398.0], [72.0, 399.0]],
            "openingCentersRightToLeftFraction": list(UPPER_X),
            "sillAndHeadFractionsBottomToTop": UPPER_LEVELS,
            "heightRegistration": "Existing parapet and first-floor string datum for the upper grid. Existing top step and string datum for the ground storey.",
        },
        "limitations": (
            "The two LSE images are a full view and a crop of the same undated photograph. "
            "The registered opening proportions and physical depths are photographic estimates. "
            "The basement, back, roof arrangement, interiors, and exact colour and optics require a site survey."
        ),
    })
    print("5LF299 component saved", fit, flush=True)


def append_candidate(audit):
    path = ROOT / audit["componentPath"]
    assert sha(path) == audit["componentSha256"]
    assert all(sha(ROOT / file) == digest for file, digest in audit["sourceHashes"].items())
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        assert set(audit["addedObjects"]) == set(source.objects)
        target.objects = audit["addedObjects"]
    collection = bpy.data.collections[COLLECTION]
    for obj in target.objects:
        for slot, material in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[material]
        collection.objects.link(obj)
    archive()
    activate_campus()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest
               for name, digest in audit["addedFingerprints"].items())
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name, digest in
               (audit["newMaterialGraphs"] | audit["reusedMaterialGraphs"]).items())


def review_scene():
    frontage = Frontage()
    scene = bpy.data.scenes.new(PREFIX + "Review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    scene.collection.objects.link(bpy.data.objects["SITE216_Expanded_flat_map_datum"])
    scene.world = bpy.data.worlds.new(PREFIX + "Review sky")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.66, .74, .84, 1)
    sky.inputs["Strength"].default_value = .50
    data = bpy.data.cameras.new(PREFIX + "Review camera")
    camera = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(camera)
    target = frontage.to_world @ Vector((frontage.length / 2, 0, 8.03))
    camera.location = frontage.to_world @ Vector((frontage.length / 2 + 1.6, 22, 8.65))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.type, data.ortho_scale = "ORTHO", 18.9
    scene.camera = camera
    sun = bpy.data.lights.new(PREFIX + "Review sun", "SUN")
    light = bpy.data.objects.new(sun.name, sun)
    scene.collection.objects.link(light)
    sun.energy, sun.angle = 2.45, .085
    direction = frontage.to_world @ Vector((3, -5, -5)) - frontage.origin
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 18
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 650, 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    return scene


def review():
    """Independently reload the component from disk and render both states."""
    open_source()
    audit = read(OUT / "audit.json")
    assert audit["baselineSha256"] == BASE_SHA
    before = snapshots()
    scene = review_scene()
    pictures = {}

    def render(label):
        path = OUT / f"{label}-5lf-front.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        pictures[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    images_before = set(bpy.data.images.keys())
    append_candidate(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    assert_source_preserved(before)
    assert set(bpy.data.images.keys()) == images_before and sha(BASE) == BASE_SHA
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-5lf-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "fit": fit, "protectedBaselineMembers": len(before),
        "render": {"engine": "Cycles CPU", "size": [650, 1080],
                   "location": list(scene.camera.location), "orientation": list(scene.camera.rotation_euler)},
        "views": pictures,
    })


if __name__ == "__main__":
    build()

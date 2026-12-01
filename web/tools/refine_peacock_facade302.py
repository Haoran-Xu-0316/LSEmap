"""Fit the photographed theatre marquee and blade sign to the v301 frontage."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v301-verified/LSE_campus_detailed_v301.blend"
BASE_SHA = "4be26d750a7882ce0ff6a01a9bcec1a352cbe16d894ad256d6d8e3726b4a7493"
OUT = ROOT / "result/blender/peacock-facade302"
COMPONENT = OUT / "component.blend"
COLLECTION = "PEA_EXTERIOR"
PREFIX = "PEA302_"
EXTERIOR = "PEA_D5_exterior62_"
OLD_LETTERS = "PEA_exterior62_sign"
TITLE = "PEACOCK THEATRE"
ARCHIVED = [EXTERIOR + "starburst_gold", EXTERIOR + "vertical_sign_white", OLD_LETTERS]
ARCHIVED += [f"{OLD_LETTERS}.{i:03d}" for i in range(1, 17)]
FINISHES = {"gold": "PEA_V62_gold", "case": "PEA_V62_frame",
            "white": "PEA_V62_white", "ink": "PEA_V62_dark"}

# Columns measured on the almost frontal venue photograph.
PANEL_RANGE = (763, 2225)
STAR_COLUMNS = (909, 1001, 1092, 1183, 1275, 1366, 1457,
                1548, 1640, 1731, 1822, 1913, 2005, 2096)
MARQUEE_RANGE = (631, 2414)
TITLE_COLUMNS = (932, 981, 1029, 1075, 1127, 1179, 1230,
                 1320, 1369, 1419, 1466, 1516, 1565, 1610)
BLADE_LETTER_FRACTIONS = (.070, .128, .186, .244, .302, .360, .418,
                          .536, .594, .652, .710, .768, .826, .884)
UP = Vector((0, 0, 1))


class Frontage:
    def __init__(self):
        canopy = bpy.data.objects[EXTERIOR + "canopy_panel"]
        assert len(canopy.data.vertices) == 8
        points = [canopy.matrix_world @ vertex.co for vertex in canopy.data.vertices]
        self.origin = sum(points, Vector()) / len(points)
        self.origin.z = 0
        self.along = (points[4] - points[0]).normalized()
        self.outward = (points[2] - points[0]).normalized()
        assert abs(self.along.dot(self.outward)) < 1e-5
        self.angle = math.atan2(self.along.y, self.along.x)
        self.stone = self.tree(("upper_pier_stone", "upper_spandrel_stone"))

    def world(self, along, depth, z):
        return self.origin + self.along * along + self.outward * depth + UP * z

    def local(self, point):
        delta = point - self.origin
        return (delta.dot(self.along), delta.dot(self.outward), delta.z)

    def extents(self, name):
        obj = bpy.data.objects[name]
        return tuple((min(axis), max(axis)) for axis in zip(
            *(self.local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices)))

    def tree(self, suffixes):
        points, faces = [], []
        for suffix in suffixes:
            obj = bpy.data.objects[EXTERIOR + suffix]
            start = len(points)
            points.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
            faces.extend(tuple(start + i for i in polygon.vertices) for polygon in obj.data.polygons)
        return BVHTree.FromPolygons(points, faces)

    def stone_depth(self, along, z):
        hit, _, _, _ = self.stone.ray_cast(self.world(along, 2, z), -self.outward, 4)
        assert hit is not None, ("blade bracket misses its stone pier", along, z)
        return self.local(hit)[1]


def source_records():
    folder = "data/collections/pea-exterior225/"
    original = read(ROOT / folder / "sources.json")["sources"]
    roles = {"official-exterior2025.jpg": "frontage star count, title spacing and both end wordmarks",
             "official-visual-door.jpg": "separate brass letters, black fascia and three paired leaves",
             "official-visual-sign.jpg": "projecting blade and lettering on the approach side"}
    records = []
    for prior in original:
        name = Path(prior["path"]).name
        if name in roles:
            assert sha(ROOT / prior["path"]) == prior["sha256"]
            records.append(prior | {"role": roles[name]})
    oblique = "data/collections/peacock-facade302/official-oblique.jpg"
    records.append({"path": oblique, "sha256": sha(ROOT / oblique),
                    "url": "https://images.sadlerswells.com/uploads/2023/09/peacock-theatre-scaled.jpeg",
                    "publicationOrUploadDate": "2023/09 upload path",
                    "photographCaptureDate": None,
                    "role": "oblique view corroborates the blade projection, brackets and fourteen fascia ornaments"})
    assert len(records) == 4
    return records


def activate_campus():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate_campus()
    assert bpy.data.objects[OLD_LETTERS].data.body == TITLE
    assert bpy.data.objects[OLD_LETTERS + ".001"].data.body == "LSE"
    assert "".join(bpy.data.objects[f"{OLD_LETTERS}.{i:03d}"].data.body for i in range(2, 17)) == TITLE
    assert all(not bpy.data.objects[name].hide_render for name in ARCHIVED)


def place_column(column, photo_range, bounds):
    fraction = (column - photo_range[0]) / (photo_range[1] - photo_range[0])
    return bounds[1] - fraction * (bounds[1] - bounds[0])


def finish_primitive(builder, name):
    obj = builder.finish()
    obj.name = obj.data.name = PREFIX + name
    obj.modifiers.clear()
    return obj


def new_mesh(name, vertices, faces, finish):
    mesh = bpy.data.meshes.new(PREFIX + name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(bpy.data.materials[FINISHES[finish]])
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def brass_stars(front):
    along, depth, height = front.extents(EXTERIOR + "podium_front_panel")
    builder = Geometry("PEA", "fascia_stars", "gold")
    for column in STAR_COLUMNS:
        center = place_column(column, PANEL_RANGE, along)
        z = height[0] + .55 * (height[1] - height[0])
        outline = []
        for index in range(8):
            a = index * math.pi / 4
            radius = .175 if index % 2 == 0 else .146
            outline.append((radius * math.cos(a), radius * math.sin(a)))
            outline.append((.026 * math.cos(a + math.pi / 8), .026 * math.sin(a + math.pi / 8)))
        count = len(outline)
        vertices = [front.world(center - x, depth[1] + offset, z + y)
                    for offset in (-.002, .008) for x, y in outline]
        faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
        faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
        builder.add(vertices, faces)
    return finish_primitive(builder, "fourteen_fascia_stars")


def lettering(name, placements, finish):
    """Batch tessellated lettering across the relevant sign faces."""
    curve = bpy.data.curves.new(PREFIX + "glyph_source", "FONT")
    curve.font = bpy.data.objects[OLD_LETTERS].data.font
    curve.body, curve.resolution_u, curve.extrude = "A", 4, .025
    glyph = bpy.data.objects.new(curve.name, curve)
    bpy.data.collections[COLLECTION].objects.link(glyph)
    vertices, faces, spans = [], [], []
    try:
        for body, origin, normal, height, depth in placements:
            curve.body = body
            bpy.context.view_layer.update()
            evaluated = glyph.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = evaluated.to_mesh()
            try:
                coords = [vertex.co.copy() for vertex in mesh.vertices]
                lo, hi = [Vector(tuple(extreme(axis) for axis in zip(*coords))) for extreme in (min, max)]
                assert hi.y > lo.y and hi.z > lo.z, body
                horizontal = UP.cross(normal)
                center = (lo + hi) / 2
                factor = height / (hi.y - lo.y)
                start = len(vertices)
                for point in coords:
                    x, y = ((point[i] - center[i]) * factor for i in (0, 1))
                    thickness = (point.z - lo.z) / (hi.z - lo.z) * depth
                    vertices.append(origin + horizontal * x + UP * y + normal * thickness)
                faces.extend(tuple(start + i for i in p.vertices) for p in mesh.polygons)
                spans.append([body, start, len(vertices)])
            finally:
                evaluated.to_mesh_clear()
    finally:
        bpy.data.objects.remove(glyph, do_unlink=True)
        bpy.data.curves.remove(curve)
    obj = new_mesh(name, vertices, faces, finish)
    obj["glyphSpans"] = json.dumps(spans, separators=(",", ":"))
    return obj


def marquee_title(front):
    along, depth, z = front.extents(EXTERIOR + "canopy_panel")
    center = z[0] + .52 * (z[1] - z[0])
    placements = [(letter, front.world(place_column(column, MARQUEE_RANGE, along), depth[1] - .002, center),
                   front.outward, .23, .035)
                  for letter, column in zip(TITLE.replace(" ", ""), TITLE_COLUMNS)]
    placements.extend(("LSE", front.world(place_column(column, MARQUEE_RANGE, along), depth[1] - .002, center),
                       front.outward, .26, .033) for column in (669, 2373))
    return lettering("raised_marquee_lettering", placements, "gold")


def blade_sign(front):
    old_along, old_depth, old_height = front.extents(EXTERIOR + "vertical_sign_white")
    x = sum(old_along) / 2 - .09
    z = sum(old_height) / 2
    rear = old_depth[0] + .015
    nose, thickness = rear + .84, .15
    d = (rear + nose) / 2
    height = old_height[1] - old_height[0]
    case = Geometry("PEA", "blade_case", "case")
    case.box(front.world(x, d, z), (thickness, nose - rear, height), front.angle)
    for fraction in (.225, .525, .805):
        h = old_height[0] + fraction * height
        mounting = front.stone_depth(x, h)
        assert rear - mounting > .05
        start, end = mounting - .016, rear + .018
        case.box(front.world(x, (start + end) / 2, h), (.125, end - start, .18), front.angle)

    faces = Geometry("PEA", "blade_faces", "white")
    placements = []
    for side in (-1, 1):
        face_x = x + side * (thickness / 2 + .003)
        faces.box(front.world(face_x, d, z), (.012, nose - rear - .044, height - .086), front.angle)
        normal = front.along * side
        for char, fraction in zip(TITLE.replace(" ", ""), BLADE_LETTER_FRACTIONS):
            at = front.world(face_x + side * .008, d, old_height[1] - height * fraction)
            placements.append((char, at, normal, .48, .009))
    return [finish_primitive(case, "projecting_blade_and_brackets"),
            finish_primitive(faces, "blade_panels"),
            lettering("blade_side_letters", placements, "ink")]


def archive_sources():
    for name in ARCHIVED:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)


def verify_fit():
    front = Frontage()
    collection = bpy.data.collections[COLLECTION]
    objects = {obj.name.removeprefix(PREFIX): obj for obj in collection.objects if obj.name.startswith(PREFIX)}
    assert set(objects) == {"fourteen_fascia_stars", "raised_marquee_lettering",
                            "projecting_blade_and_brackets", "blade_panels", "blade_side_letters"}
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVED)
    assert all(not obj.hide_render for obj in objects.values())
    star_vertices = list(objects["fourteen_fascia_stars"].data.vertices)
    bounds, panel_depth, _ = front.extents(EXTERIOR + "podium_front_panel")
    vertices_per_star = 32
    assert len(star_vertices) == vertices_per_star * len(STAR_COLUMNS)
    for i, column in enumerate(STAR_COLUMNS):
        start = i * vertices_per_star
        points = [front.local(v.co) for v in star_vertices[start:start + vertices_per_star]]
        assert abs(sum(p[0] for p in points) / len(points) - place_column(column, PANEL_RANGE, bounds)) < .001
        assert min(p[1] for p in points) < panel_depth[1] < max(p[1] for p in points)

    marquee = objects["raised_marquee_lettering"]
    span = json.loads(marquee["glyphSpans"])
    assert "".join(row[0] for row in span[:-2]) == TITLE.replace(" ", "")
    assert [row[0] for row in span[-2:]] == ["LSE", "LSE"]
    bounds, shell_depth, shell_height = front.extents(EXTERIOR + "canopy_panel")
    for _, start, end in span:
        coords = [front.local(marquee.data.vertices[j].co) for j in range(start, end)]
        assert all(bounds[0] < x < bounds[1] and shell_height[0] < z < shell_height[1] for x, _, z in coords)
        assert min(p[1] for p in coords) < shell_depth[1] < max(p[1] for p in coords)
    side_words = json.loads(objects["blade_side_letters"]["glyphSpans"])
    assert "".join(row[0] for row in side_words) == 2 * TITLE.replace(" ", "")
    case, panels = objects["projecting_blade_and_brackets"], objects["blade_panels"]
    assert case["component_count"] == 4 and panels["component_count"] == 2
    mount_vertices = list(case.data.vertices)
    for index in range(1, 4):
        points = [front.local(v.co) for v in mount_vertices[index * 8:(index + 1) * 8]]
        along = sum(p[0] for p in points) / 8
        z = sum(p[2] for p in points) / 8
        assert min(p[1] for p in points) < front.stone_depth(along, z) < max(p[1] for p in points)
    assert all(not bpy.data.objects["GLASS181_PEA_NEXT_ENVELOPE_" + suffix].hide_render
               for suffix in ("entry_glass", "ticket_glass", "upper_glass"))
    triangles = sum(len(poly.vertices) - 2 for obj in objects.values() for poly in obj.data.polygons)
    assert triangles <= 4800, triangles
    return {"fasciaStars": len(STAR_COLUMNS), "marqueeLetters": len(TITLE_COLUMNS),
            "endWordmarks": 2, "bladeFaces": 2, "bladeBrackets": 3,
            "triangles": triangles}


def build():
    open_source()
    assert not COMPONENT.exists()
    OUT.mkdir(parents=True, exist_ok=True)
    sources = source_records()
    front = Frontage()
    materials.update({key: bpy.data.materials[name] for key, name in FINISHES.items()})
    added = [brass_stars(front), marquee_title(front), *blade_sign(front)]
    archive_sources()
    activate_campus()
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 302, "building": "PEA", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in added], "archivedObjects": ARCHIVED, "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in added},
        "newMaterialGraphs": {},
        "reusedMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name]) for name in FINISHES.values()},
        "sourceHashes": {source["path"]: source["sha256"] for source in sources},
        "sources": sources, "fit": fit,
        "limits": ["The venue images have unknown capture dates. Upload paths establish publication provenance.",
                   "Letter depths, blade width and mount sections are photo-guided estimates.",
                   "The component preserves the existing canopy, paired doors, glass, auditorium and primary facade surfaces."],
        "programmeCorroboration": "https://primary.outweb.lse.ac.uk/study-at-lse/Assets/PDF/Open-Day/Open-Day-22-April-2026-Programme.pdf#page=18",
    })
    print("PEA302_COMPONENT_SAVED", fit, flush=True)


def append_component(audit):
    old_materials = set(bpy.data.materials.keys())
    assert sha(COMPONENT) == audit["componentSha256"]
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    for name in set(bpy.data.materials.keys()) - old_materials:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    archive_sources()
    activate_campus()


def render_views(added):
    front = Frontage()
    scene = bpy.data.scenes.new(PREFIX + "review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    camera = bpy.data.objects.new(PREFIX + "camera", bpy.data.cameras.new(PREFIX + "camera"))
    scene.collection.objects.link(camera)
    camera.data.type, scene.camera = "ORTHO", camera
    sun = bpy.data.lights.new(PREFIX + "sun", "SUN")
    sun.energy, sun.angle = 2.0, .19
    light = bpy.data.objects.new(sun.name, sun)
    scene.collection.objects.link(light)
    light.rotation_euler = (front.world(2, 0, 8) - front.world(-5, 11, 19)).to_track_quat("-Z", "Y").to_euler()
    scene.world = bpy.data.worlds.new(PREFIX + "daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.74, .8, .87, 1)
    background.inputs["Strength"].default_value = .68
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 4
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for view, location, target, scale, resolution in (
        ("marquee", (.12, 22, 5), (.07, 0, 3.8), 16.2, (1300, 670)),
        ("approach", (-16, 28, 11.2), (.07, 0, 10.0), 22, (1100, 960)),
    ):
        camera.location = front.world(*location)
        camera.rotation_euler = (front.world(*target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.ortho_scale = scale
        scene.render.resolution_x, scene.render.resolution_y = resolution
        for label in ("before", "after"):
            for name in ARCHIVED:
                bpy.data.objects[name].hide_render = label == "after"
            for name in added:
                bpy.data.objects[name].hide_render = label == "before"
            path = OUT / f"{label}-{view}.png"
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 4
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert audit["sourceHashes"] == {source["path"]: source["sha256"] for source in source_records()}
    visibility = {obj.name: obj.hide_render for obj in bpy.data.objects}
    collection = bpy.data.collections[COLLECTION]
    exterior = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    graphs = {mat.name: material_fingerprint(mat) for mat in bpy.data.materials}
    images = set(bpy.data.images.keys())
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    assert set(bpy.data.objects.keys()) == set(visibility) | set(audit["addedObjects"])
    assert all(bpy.data.objects[name].hide_render == (hidden or name in ARCHIVED)
               for name, hidden in visibility.items())
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in exterior.items())
    assert {mat.name: material_fingerprint(mat) for mat in bpy.data.materials} == graphs
    assert set(bpy.data.images.keys()) == images
    views = render_views(audit["addedObjects"])
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-peacock-facade-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "sourceObjectNamesAndRenderVisibilityChecked": len(visibility),
        "originalPeacockFingerprintsProtected": len(exterior),
        "originalMaterialGraphsProtected": len(graphs), "fit": fit, "views": views,
    })
    print("PEA302_COMPONENT_REOPENED", fit, flush=True)


if __name__ == "__main__":
    build()

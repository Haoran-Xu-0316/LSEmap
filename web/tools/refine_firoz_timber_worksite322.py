"""Register the photographed 35L timber topping-out stage to the campus site."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_portsmouth_exterior207 import material_fingerprint

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "v321-verified/LSE_campus_detailed_v321.blend"
BASE_SHA = "50966c915c60d49e929ea199974cf3d7c7966d7c01148285f5c9ad4ec8d5b793"
OUT = NATIVE / "35l-timber322"
COLLECTION = "35L_CONSTRUCTION_NOT_FUTURE_BUILD"
STATUS = "passed-35l-timber-worksite-reopen"
PREFIX = "35L322_"
SITE = NATIVE / "site_geometry.json"
REFERENCES = ROOT / "data/collections"
PLANS = REFERENCES / "35l-timber-worksite322"
SOURCES = (
    SITE,
    PLANS / "upper-floor-plans.pdf",
    PLANS / "section01-91210.pdf",
    PLANS / "north-elevation-91310.pdf",
    REFERENCES / "35l-current-evidence-2026/topping-out-ceremony9-preview.webp",
    REFERENCES / "campus-photo-evidence-2026/35l-timber-extension-2026-11-17.jpg",
    REFERENCES / "35l-retained-facades-294/registration.json",
)
SOURCE_URLS = (
    "https://www.lse.ac.uk/news/lse-celebrates-topping-out-ceremony-at-the-firoz-lalji-global-hub",
    "https://davidchipperfield.com/news/2026/topping-out-ceremony-for-lses-firoz-lalji-global-hub",
    "https://www.passivhaustrust.org.uk/news/detail/?nId=1637",
    "https://tyrensakt.com/projects/lse-firoz-lalji-global-hub/",
    "https://docs.planning.org.uk/20250117/115/SPPRZQRPJED00/aenqs6b75wbw6k5f.pdf",
    "https://docs.planning.org.uk/20250117/115/SPPRZQRPJED00/wocg23pr0utder4s.pdf",
    "https://docs.planning.org.uk/20250117/115/SPPRZQRPJED00/9vtz6ukftpzc8lzm.pdf",
    "https://plota.co.uk/application/pkhkbdeb",
)

# Upper floor outlines and the atrium surveyed from 91117X and 91118X at 1450 px.
# North is up in both extracts. Use the enclosed extent of each stepped floor.
OUTLINE_L6 = ((683, 224), (1070, 224), (1070, 365), (996, 365), (996, 502),
              (1021, 502), (1021, 615), (652, 615), (652, 276), (683, 276))
OUTLINE_L7 = ((683, 248), (1070, 248), (1070, 366), (1016, 366), (1016, 594),
              (652, 594), (652, 276), (683, 276))
ATRIUM_L6 = (780, 950, 368, 479)
ATRIUM_L7 = (779, 955, 363, 502)
CONCRETE_EDGE = ((683, 224), (1070, 224), (1070, 365), (1021, 365), (1021, 615),
                 (652, 615), (652, 276), (683, 276))
NORTH_AXES = (698, 738, 777, 817, 855, 896, 935, 976, 1016, 1053)
SOUTH_AXES = (675, 720, 767, 814, 861, 908, 955, 1000)
UP = Vector((0, 0, 1))

# 91210 Rev04 Section 01 registers the Lincoln's Inn Fields pavement and floor
# tops. Roof beams stop at the structural deck line beneath the +51.135 edge.
SITE_DATUM = 0.05
SECTION_PAVEMENT = 941
SECTION_PIXELS_PER_METRE = 20.2


def level(section_y):
    return round(SITE_DATUM + (SECTION_PAVEMENT - section_y) / SECTION_PIXELS_PER_METRE, 3)


CONCRETE_TOP = level(556)
L6, L7, ROOF_BEAM_TOP = map(level, (484, 403, 323))
CONCRETE_WINGS = (
    ((690, 1062, 233, 351), (822, 742, 680, 620)),
    ((661, 1012, 512, 609), (822, 735, 655, 572)),
)


def contains(polygon, x, y):
    edges = zip(polygon, (*polygon[1:], polygon[0]))
    return sum((a[1] > y) != (b[1] > y) and x < a[0] + (b[0] - a[0]) *
               (y - a[1]) / (b[1] - a[1]) for a, b in edges) % 2 == 1


def registration():
    return next(item for item in read(SITE)["buildings"] if item["code"] == "35L")


def project(corners, x, y, z):
    # Fit the drawing to the existing irregular parcel with a margin at its notch.
    u = 0.025 + 0.95 * (x - 652) / (1097 - 652)
    v = 0.017 + 0.966 * (y - 224) / (646 - 224)
    nw, ne, se, sw = corners
    xy = nw.lerp(ne, u).lerp(sw.lerp(se, u), v)
    return (*xy, z)


class StructuralMesh:
    def __init__(self, corners):
        self.corners = corners
        self.vertices = []
        self.indices = {}
        self.faces = []

    def quad(self, corners):
        indices = []
        for point in corners:
            if point not in self.indices:
                self.indices[point] = len(self.vertices)
                self.vertices.append(project(self.corners, *point))
            indices.append(self.indices[point])
        self.faces.append(tuple(indices))

    def prism(self, left, right, north, south, bottom, top, sides=(True,) * 4):
        a, b, c, d = ((left, north), (right, north), (right, south), (left, south))
        # Plan coordinates run south so clockwise in plan gives a downward normal.
        self.quad(tuple((*p, bottom) for p in (a, b, c, d)))
        self.quad(tuple((*p, top) for p in (d, c, b, a)))
        for present, (start, end) in zip(sides, ((a, b), (b, c), (c, d), (d, a))):
            if present:
                self.quad(((*start, bottom), (*start, top), (*end, top), (*end, bottom)))

    def outline(self, polygon, opening, bottom, top):
        xmin, xmax, ymin, ymax = opening
        cuts_x = sorted({xmin, xmax, *(point[0] for point in polygon)})
        cuts_y = sorted({ymin, ymax, *(point[1] for point in polygon)})
        cells = set()
        for ix, (left, right) in enumerate(zip(cuts_x, cuts_x[1:])):
            for iy, (north, south) in enumerate(zip(cuts_y, cuts_y[1:])):
                x, y = (left + right) / 2, (north + south) / 2
                if contains(polygon, x, y) and not (xmin < x < xmax and ymin < y < ymax):
                    cells.add((ix, iy))
        for ix, iy in sorted(cells):
            neighbours = ((ix, iy - 1), (ix + 1, iy), (ix, iy + 1), (ix - 1, iy))
            self.prism(cuts_x[ix], cuts_x[ix + 1], cuts_y[iy], cuts_y[iy + 1],
                       bottom, top, tuple(cell not in cells for cell in neighbours))

    def object(self, name, material):
        mesh = bpy.data.meshes.new(PREFIX + name)
        mesh.from_pydata(self.vertices, (), self.faces)
        mesh.materials.append(material)
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        obj["buildingCode"] = "35L"
        obj["constructionScope"] = "Timber topping-out stage observed October–November 2026"
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def material(name, color, roughness):
    value = bpy.data.materials.new(PREFIX + name)
    value.diffuse_color = (*color, 1)
    value.use_nodes = True
    shader = value.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = value.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    return value


def columns(mesh, axes, y, bottom, top, half_width=2.7):
    for x in axes:
        mesh.prism(x - half_width, x + half_width, y - 2.7, y + 2.7, bottom, top)


def timber_storey(mesh, bottom, top, north_y, south_y, opening):
    # Continuous bearing edge beams and column axes read from the plan.
    bearing = top - 0.52
    columns(mesh, NORTH_AXES, north_y, bottom, bearing)
    columns(mesh, SOUTH_AXES, south_y, bottom, bearing)
    mesh.prism(692, 1060, north_y - 3.7, north_y + 3.7, bearing, top)
    mesh.prism(665, 1010, south_y - 3.7, south_y + 3.7, bearing, top)
    left, right, north, south = opening
    for x in (left - 4.5, right + 4.5):
        columns(mesh, (x,), north - 4.5, bottom, bearing)
        columns(mesh, (x,), south + 4.5, bottom, bearing)
        mesh.prism(x - 3.4, x + 3.4, north - 1.1, south + 1.1, bearing, top)
    for y in (north - 4.5, south + 4.5):
        mesh.prism(left - 7.9, right + 7.9, y - 3.4, y + 3.4, bearing, top)


def build_members(corners):
    concrete = StructuralMesh(corners)
    concrete.outline(CONCRETE_EDGE, ATRIUM_L6, CONCRETE_TOP - 0.32, CONCRETE_TOP)
    # Section 01 shows the staggered slabs of the retained concrete frame.
    # Stop them at the two atrium wings so the unmodelled central volume stays open.
    for limits, floor_lines in CONCRETE_WINGS:
        for line in floor_lines:
            floor_top = level(line)
            concrete.prism(*limits, floor_top - 0.26, floor_top)
    for y, axes in ((239, NORTH_AXES), (603, SOUTH_AXES)):
        columns(concrete, axes[::2], y, SITE_DATUM, CONCRETE_TOP - 0.32, 3.0)

    lower = StructuralMesh(corners)
    lower.outline(OUTLINE_L6, ATRIUM_L6, L6 - 0.24, L6)
    upper = StructuralMesh(corners)
    upper.outline(OUTLINE_L7, ATRIUM_L7, L7 - 0.24, L7)

    transfer = StructuralMesh(corners)
    timber_storey(transfer, CONCRETE_TOP, L6 - 0.24, 233, 604, ATRIUM_L6)
    first = StructuralMesh(corners)
    timber_storey(first, L6, L7 - 0.24, 253, 589, ATRIUM_L7)
    roof = StructuralMesh(corners)
    timber_storey(roof, L7, ROOF_BEAM_TOP, 255, 586, ATRIUM_L7)
    # Short roof runs follow the upper plan on either side of the open atrium.
    for x in NORTH_AXES[1:-1]:
        roof.prism(x - 2.3, x + 2.3, 258.7, ATRIUM_L7[2] - 7.9,
                   ROOF_BEAM_TOP - 0.40, ROOF_BEAM_TOP)
    for x in SOUTH_AXES[1:-1]:
        roof.prism(x - 2.3, x + 2.3, ATRIUM_L7[3] + 7.9, 582.3,
                   ROOF_BEAM_TOP - 0.40, ROOF_BEAM_TOP)

    concrete_finish = material("retained_concrete", (0.36, 0.34, 0.31), 0.89)
    deck_finish = material("timber_deck", (0.55, 0.34, 0.18), 0.83)
    glulam_finish = material("exposed_glulam", (0.59, 0.38, 0.22), 0.74)
    return [concrete.object("concrete_support", concrete_finish),
            lower.object("level06_deck", deck_finish), upper.object("level07_deck", deck_finish),
            transfer.object("support_below_level06", concrete_finish),
            first.object("level06_frame", glulam_finish), roof.object("level07_frame", glulam_finish)]


def campus_corners(parcel):
    return [Vector(point) for point in parcel["rings"][0][:4]]


def verify_fit():
    parcel = registration()
    corners = campus_corners(parcel)
    triangles = [[Vector(point) for point in triangle] for triangle in parcel["triangles"]]
    expected = ("concrete_support", "level06_deck", "level07_deck",
                "support_below_level06", "level06_frame", "level07_frame")
    meshes = {kind: bpy.data.objects[PREFIX + kind].data for kind in expected}
    assert all(bpy.data.objects[PREFIX + kind].name in bpy.data.collections[COLLECTION].objects
               for kind in expected)
    vertex_count, triangle_count = 0, 0
    for mesh in meshes.values():
        assert all(any(geometry.intersect_point_tri_2d(vertex.co.xy, *tri) for tri in triangles)
                   for vertex in mesh.vertices), mesh.name
        mesh.calc_loop_triangles()
        assert all(face.area > 0.002 for face in mesh.polygons), mesh.name
        vertex_count += len(mesh.vertices)
        triangle_count += len(mesh.loop_triangles)
    assert triangle_count <= 1850
    assert math.isclose(min(vertex.co.z for vertex in meshes["concrete_support"].vertices),
                        SITE_DATUM, abs_tol=0.001)

    heights = {}
    for kind, roof, opening in (("level06_deck", L6, ATRIUM_L6), ("level07_deck", L7, ATRIUM_L7)):
        mesh = meshes[kind]
        tree = BVHTree.FromPolygons([vertex.co for vertex in mesh.vertices],
                                   [face.vertices[:] for face in mesh.polygons])
        for x, y in ((785, 292), (855, 535), (730, 438), (978, 425)):
            hit = tree.ray_cast(Vector(project(corners, x, y, roof + 1)), -UP, 2)[0]
            assert hit is not None and math.isclose(hit.z, roof, abs_tol=0.001), (kind, x, y)
        left, right, north, south = opening
        for x, y in ((left + 12, north + 12), (right - 12, south - 12),
                     ((left + right) / 2, (north + south) / 2)):
            assert tree.ray_cast(Vector(project(corners, x, y, roof + 1)), -UP, 2)[0] is None
        heights[kind] = roof

    for kind, expected_top, expected_base in (("level06_frame", L7 - 0.24, L6),
                                               ("level07_frame", ROOF_BEAM_TOP, L7)):
        levels = [vertex.co.z for vertex in meshes[kind].vertices]
        assert math.isclose(max(levels), expected_top, abs_tol=0.001)
        assert math.isclose(min(levels), expected_base, abs_tol=0.001)
    assert max(vertex.co.z for mesh in meshes.values() for vertex in mesh.vertices) < 31
    return {"vertices": vertex_count, "triangles": triangle_count, "outsideParcelVertices": 0,
            "verifiedFloorBearingProbes": 8, "openAtriumProbes": 6,
            "floorTopMetres": heights, "roofBeamTopMetres": ROOF_BEAM_TOP,
            "retainedConcreteBearingMetres": CONCRETE_TOP, "retainedConcreteGroundMetres": SITE_DATUM,
            "newImageTextures": 0}


def open_baseline():
    assert sha(BASE) == BASE_SHA, BASE
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def read_objects():
    return {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].objects
            if not obj.name.startswith(PREFIX)}


def build():
    open_baseline()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists(), component
    retained = read_objects()
    added = build_members(campus_corners(registration()))
    update_scene()
    fit = verify_fit()
    assert read_objects() == retained
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 322, "building": "35L", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "sourceHashes": {str(path.relative_to(ROOT)): sha(path)
                                                           for path in SOURCES},
        "sources": SOURCE_URLS, "addedObjects": [obj.name for obj in added],
        "archivedObjects": [], "changedObjects": [], "retainedFingerprints": retained,
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in added},
        "newMaterialGraphs": {m.name: material_fingerprint(m) for obj in added for m in obj.data.materials},
        "fit": fit,
        "scope": "Seen during the October topping-out and November site tour. Two exposed timber "
                 "storeys above retained masonry and concrete, with stepped floors and an open atrium. "
                 "The supporting concrete wings and staggered slabs follow section 91210.",
        "limitations": "The project photographs establish material and construction stage. The architect's "
                       "plans and section guide registration in the existing map footprint. Member widths "
                       "and unfinished local connections are approximated. Completed envelope, interior "
                       "finishes, landscaping, and roof equipment are excluded.",
    })
    print("35L322", fit, flush=True)


def review(added):
    scene = bpy.data.scenes.new("35L timber topping-out review")
    bpy.context.window.scene = scene
    for name in ("00_SITE", COLLECTION):
        scene.collection.children.link(bpy.data.collections[name])
    scene.world = bpy.data.worlds.new("35L322 review daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (0.77, 0.85, 0.95, 1)
    sky.inputs["Strength"].default_value = 0.68
    camera = bpy.data.objects.new("35L322 review camera", bpy.data.cameras.new("35L322 review camera"))
    scene.collection.objects.link(camera)
    camera.data.type, camera.data.ortho_scale = "ORTHO", 77
    scene.camera = camera
    light = bpy.data.lights.new("35L322 review sun", "SUN")
    light.energy, light.angle = 2.25, 0.14
    sun = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(sun)
    corners = campus_corners(registration())
    nw, ne = (Vector((*point, 0)) for point in corners[:2])
    along = (ne - nw).normalized()
    north = UP.cross(along)
    centre = Vector(project(corners, 867, 428, 14.4))
    camera.location = centre + 74 * north + 24 * along + 51 * UP
    camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
    sun.rotation_euler = (-north - 0.38 * along - 1.32 * UP).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
    scene.render.resolution_x, scene.render.resolution_y = 1050, 728
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for label, hidden in (("before", True), ("after", False)):
        for obj in added:
            obj.hide_render = hidden
        path = OUT / f"{label}-north-oblique.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def verify():
    open_baseline()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert audit["baselineSha256"] == BASE_SHA
    assert sha(component) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    assert read_objects() == audit["retainedFingerprints"]
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(available.objects) == set(audit["addedObjects"])
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
    update_scene()
    assert read_objects() == audit["retainedFingerprints"]
    assert {obj.name: object_fingerprint(obj) for obj in selected.objects} == audit["addedFingerprints"]
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name, digest in audit["newMaterialGraphs"].items())
    fit = verify_fit()
    assert fit == audit["fit"]
    write(OUT / "fresh-process-verification.json", {
        "status": STATUS, "baselineSha256": BASE_SHA, "componentSha256": sha(component),
        "freshBlenderProcess": True, "fit": fit, "views": review(selected.objects),
    })


if __name__ == "__main__":
    build()

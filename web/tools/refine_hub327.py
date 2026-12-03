"""Model the evidenced east terrace and adjoining unfinished timber roof edge."""

from math import isclose
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_firoz_retained_facades294 import REF as MASONRY_REFERENCE
from refine_firoz_retained_facades294 import verify_fit as masonry_fit
from refine_firoz_timber_worksite322 import (
    L6, L7, ROOF_BEAM_TOP, SITE, campus_corners, project, registration,
)
from refine_ground_orientation199 import closed_islands, signed_volume
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v326-verified/LSE_campus_detailed_v326.blend"
BASE_SHA = "0284f9c237c725245a1b06edc852e7b921b06d12b52a1a50358ace24f61e9601"
OUT = BASE.parent.with_name("hub-exterior327")
COMPONENT = OUT / "component.blend"
COLLECTION = "35L_CONSTRUCTION_NOT_FUTURE_BUILD"
STATUS = "passed-35l-east-worksite-reopen"
PREFIX = "35L327_"
SOURCE_MANIFEST = ROOT / "data/collections/hub-exterior327/sources.json"
UP = Vector((0, 0, 1))

# Coordinates refer to the v322 plan registration at 1450 px. The open L06
# terrace bounds the area between the narrow and wide portions of the east side.
TERRACE = ((996, 365), (1071, 365), (1077, 502), (996, 502))
TERRACE_PANELS = (371, 391, 412, 433, 454, 475, 496)
L06_DECK_DEPTH = 0.24
# Local exposed head and roof strip on the east end of the south wing.
ROOF_STRIP = (955, 1016, 503, 589)
ROOF_DECK_TOP = ROOF_BEAM_TOP + 0.18
END_HEAD = (1007.5, 1016, 503, 582.3)
END_HEAD_DEPTH = 0.67
POST_STATIONS = (507, 543, 578.8)
ROOF_GUARD_STATIONS = (506, 525, 546, 566, 586)


class SiteFrame:
    def __init__(self):
        self.parcel = registration()
        self.corners = campus_corners(self.parcel)
        self.east = (self.point(1070, 365, 0) - self.point(683, 365, 0)).normalized()
        self.north = (self.point(867, 224, 0) - self.point(867, 615, 0)).normalized()

    def point(self, x, y, z):
        return Vector(project(self.corners, x, y, z))

    def prism(self, meshes, name, material, outline, bottom, top):
        xy = [self.point(x, y, 0).xy for x, y in outline]
        meshes.prism(name, material, xy, bottom, top - bottom)

    def block(self, meshes, name, material, bounds, bottom, top):
        left, right, north, south = bounds
        corners = ((left, north), (right, north), (right, south), (left, south))
        self.prism(meshes, name, material, corners, bottom, top)


def open_baseline():
    assert sha(BASE) == BASE_SHA, BASE
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()


def source_record():
    manifest = read(SOURCE_MANIFEST)
    hashes = {}
    for source in manifest["references"]:
        if "path" in source:
            checksum = sha(ROOT / source["path"])
            assert checksum == source["sha256"], source["path"]
            hashes[source["path"]] = checksum
    for path in (SOURCE_MANIFEST, SITE, MASONRY_REFERENCE / "registration.json"):
        hashes[str(path.relative_to(ROOT))] = sha(path)
    return manifest, hashes


def material(name, color, roughness, metallic=0):
    value = bpy.data.materials.new(PREFIX + name)
    value.diffuse_color = (*color, 1)
    value.use_nodes = True
    shader = value.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = value.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return value


def terrace_outer_x(y):
    return 1071 + (y - 365) * 6 / 137


def build_terrace(meshes, frame):
    frame.prism(meshes, "east_L06_rough_terrace_deck", "substrate", TERRACE, L6 - L06_DECK_DEPTH, L6)
    for a, b in zip(TERRACE_PANELS, TERRACE_PANELS[1:]):
        a, b = a + .065, b - .065
        deck_edge_a, deck_edge_b = terrace_outer_x(a) - .8, terrace_outer_x(b) - .8
        perimeter = ((deck_edge_a - .26, a), (deck_edge_a, a),
                     (deck_edge_b, b), (deck_edge_b - .26, b))
        frame.prism(meshes, "east_L06_temporary_edge_boards", "plywood",
                    perimeter, L6 + .045, L6 + 1.09)
    for y in TERRACE_PANELS:
        x = terrace_outer_x(y) - 1.34
        frame.block(meshes, "east_L06_temporary_edge_posts", "plywood",
                    (x - .7, x + .42, y - .57, y + .57), L6, L6 + 1.11)


def build_roof_edge(meshes, frame):
    frame.block(meshes, "L07_south_wing_exposed_glulam", "glulam",
                END_HEAD, ROOF_BEAM_TOP - END_HEAD_DEPTH, ROOF_BEAM_TOP)
    for y in POST_STATIONS:
        frame.block(meshes, "L07_south_wing_exposed_glulam", "glulam",
                    (1008.5, 1014.5, y - 2.2, y + 2.2), L7, ROOF_BEAM_TOP - END_HEAD_DEPTH)

    left, right, north, south = ROOF_STRIP
    stations = (north, 526, 548, 569, south)
    for a, b in zip(stations, stations[1:]):
        frame.block(meshes, "south_wing_CLT_roof_edge_panels", "clt",
                    (left, right, a + .035, b - .035), ROOF_BEAM_TOP, ROOF_DECK_TOP)
    frame.block(meshes, "south_wing_temporary_roof_kickboard", "weathered",
                (1014.9, 1016, 505, 587), ROOF_DECK_TOP, ROOF_DECK_TOP + .19)
    rail_x = 1014
    for y in ROOF_GUARD_STATIONS:
        meshes.tube("south_wing_temporary_roof_guardrails", "zinc",
                    frame.point(rail_x, y, ROOF_DECK_TOP),
                    frame.point(rail_x, y, ROOF_DECK_TOP + 1.44), .024)
    for height in (.56, 1.13):
        meshes.tube("south_wing_temporary_roof_guardrails", "zinc",
                    frame.point(rail_x, 505, ROOF_DECK_TOP + height),
                    frame.point(rail_x, 587, ROOF_DECK_TOP + height), .024)


def build_geometry(frame):
    meshes = RoomGeometry(bpy.data.collections[COLLECTION], PREFIX)
    meshes.materials.update(
        substrate=material("raw_terrace_substrate", (.44, .40, .34), .88),
        plywood=material("temporary_plywood", (.57, .37, .19), .84),
        glulam=material("exposed_glulam", (.60, .385, .191), .74),
        clt=material("exposed_CLT_end", (.49, .33, .19), .8),
        weathered=material("weathered_wood_kickboard", (.27, .21, .16), .85),
        zinc=material("galvanised_guardrail", (.36, .39, .41), .42, metallic=.62),
    )
    build_terrace(meshes, frame)
    build_roof_edge(meshes, frame)
    objects = meshes.finish()
    for obj in objects:
        obj["buildingCode"] = "35L"
        obj["constructionScope"] = "East terrace and south-wing end during October–November 2026 works"
    return objects


def protected_objects():
    names = (*bpy.data.collections[COLLECTION].objects, *bpy.data.collections["SAL_EXTERIOR"].objects)
    return {obj.name: {"mesh": object_fingerprint(obj), "hideRender": obj.hide_render,
                       "collections": sorted(collection.name for collection in obj.users_collection)}
            for obj in names if not obj.name.startswith(PREFIX)}


def geometry_tree(objects):
    vertices, faces = [], []
    for obj in objects:
        index = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(index + i for i in polygon.vertices) for polygon in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def check_deck(frame, objects):
    terrace = geometry_tree([objects[PREFIX + "east_L06_rough_terrace_deck"]])
    original = geometry_tree([bpy.data.objects["35L322_level06_deck"]])
    for y in (374, 416, 469, 492):
        # The new deck starts where the accepted L06 slab ends at this recess.
        for tree, x in ((original, 994), (terrace, 998), (terrace, terrace_outer_x(y) - 1.8)):
            hit, normal, _, _ = tree.ray_cast(frame.point(x, y, L6 + .8), -UP, 1)
            assert hit and normal.z > .999 and isclose(hit.z, L6, abs_tol=.0001), (x, y)
        assert terrace.ray_cast(frame.point(994, y, L6 + .8), -UP, 1)[0] is None
        assert original.ray_cast(frame.point(998, y, L6 + .8), -UP, 1)[0] is None
        assert terrace.ray_cast(frame.point(terrace_outer_x(y) + 1.8, y, L6 + .8), -UP, 1)[0] is None

    roof = geometry_tree([objects[PREFIX + "south_wing_CLT_roof_edge_panels"]])
    base_roof = geometry_tree([bpy.data.objects["35L322_level07_frame"]])
    end = geometry_tree([objects[PREFIX + "L07_south_wing_exposed_glulam"]])
    for y in (511, 539, 557, 578):
        for tree, x, z in ((roof, 1012, ROOF_DECK_TOP),
                           (end, 1012, ROOF_BEAM_TOP), (base_roof, 955, ROOF_BEAM_TOP)):
            hit = tree.ray_cast(frame.point(x, y, z + .45), -UP, .75)[0]
            assert hit and isclose(hit.z, z, abs_tol=.0001), (x, y, z)
    for y in (519, 558):
        origin, target = (frame.point(x, y, L7 + 1.65) for x in (1029, 998))
        assert end.ray_cast(origin, (target - origin).normalized(), (target - origin).length)[0] is None
    l07_deck = geometry_tree([bpy.data.objects["35L322_level07_deck"]])
    for tree, x, stations, height in (
        (roof, 1014, ROOF_GUARD_STATIONS, ROOF_DECK_TOP),
        (l07_deck, 1011, POST_STATIONS, L7),
    ):
        for y in stations:
            hit = tree.ray_cast(frame.point(x, y, height + .1), -UP, .3)[0]
            assert hit and isclose(hit.z, height, abs_tol=.0001), (x, y)
    upper_frame = geometry_tree([*objects.values(), bpy.data.objects["35L322_level07_frame"],
                                 bpy.data.objects["35L322_level07_deck"], bpy.data.objects["35L322_level06_deck"]])
    for y in (397, 416, 467):
        assert upper_frame.ray_cast(frame.point(862, y, ROOF_DECK_TOP + 1), -UP, 9.2)[0] is None
    return {"flushTerraceAndEdgeProbes": 24, "roofSupportProbes": 12,
            "postBearingProbes": 8, "openEndBayProbes": 2, "openUpperAtriumProbes": 3}


def verify_fit(frame=None):
    if frame is None:
        frame = SiteFrame()
    objects = {obj.name: obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX)}
    assert len(objects) == 7 and all(not obj.hide_render for obj in objects.values())
    triangles = [tuple(Vector(v) for v in triangle) for triangle in frame.parcel["triangles"]]
    pieces, vertex_count, triangle_count = {}, 0, 0
    for obj in objects.values():
        mesh = obj.data
        points = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
        mesh.calc_loop_triangles()
        probes = points + [sum((points[i] for i in face.vertices), Vector()) / 3
                           for face in mesh.loop_triangles]
        assert all(any(geometry.intersect_point_tri_2d(point.xy, *triangle) for triangle in triangles)
                   for point in probes), obj.name
        bm = bmesh.new()
        bm.from_mesh(mesh)
        solids = closed_islands(bm)
        assert all(closed and signed_volume(faces) > .00001 for faces, closed in solids), obj.name
        bm.free()
        assert all(node.type != "TEX_IMAGE" for mat in mesh.materials for node in mat.node_tree.nodes)
        pieces[obj.name] = len(solids)
        vertex_count += len(points)
        triangle_count += len(mesh.loop_triangles)
    assert triangle_count <= 540
    assert max(v.co.z for obj in objects.values() for v in obj.data.vertices) < 32.28

    east_context = [obj for obj in bpy.data.collections["SAL_EXTERIOR"].objects
                    if obj.type == "MESH" and not obj.hide_render]
    assert not geometry_tree(objects.values()).overlap(geometry_tree(east_context)), "SAL intersects the new meshes"
    masonry = masonry_fit()
    openings = sum(masonry[name]["openAperturesVerified"] for name in ("lincolns_inn_fields", "portugal_street"))
    assert openings == 63
    deck_areas = {}
    for tag, suffix in (("terrace", "east_L06_rough_terrace_deck"),
                        ("roofStrip", "south_wing_CLT_roof_edge_panels")):
        mesh = objects[PREFIX + suffix].data
        deck_areas[tag] = round(sum(face.area for face in mesh.polygons if face.normal.z > .999), 2)
    return dict(
        check_deck(frame, objects), triangles=triangle_count, vertices=vertex_count, closedSolids=pieces,
        terraceTopMetres=L6, l07FloorTopMetres=L7, exposedRoofBeamTopMetres=ROOF_BEAM_TOP,
        newRoofStripTopMetres=round(ROOF_DECK_TOP, 3), modelDeckAreasSquareMetres=deck_areas,
        retainedMasonryOpenings=openings, outsideParcelProbes=0, intersectingSALFaces=0,
        addedImageTextures=0,
    )


def build():
    open_baseline()
    frame = SiteFrame()
    manifest, hashes = source_record()
    baseline = protected_objects()
    assert len(bpy.data.collections[COLLECTION].objects) == 19
    assert len(bpy.data.collections["SAL_EXTERIOR"].objects) == 174
    objects = build_geometry(frame)
    update_scene()
    assert protected_objects() == baseline
    fit = verify_fit(frame)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 327, "building": "35L", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha(COMPONENT), "addedObjects": [obj.name for obj in objects],
        "archivedObjects": [], "changedObjects": [],
        "protectedFingerprints": {name: item["mesh"] for name, item in baseline.items()},
        "protectedObjects": baseline,
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in objects},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
        "sourceHashes": hashes, "sources": manifest["references"], "scope": manifest["scope"],
        "registration": manifest["registration"],
        "limitations": [
            "The photographs resolve the adjacent terrace and an exposed roof-end sequence. Temporary panel "
            "lengths, post spacing, end member sections and the exact clad roof strip boundary are estimates.",
            "The model represents documented construction across October and November. The temporary edge "
            "protection is drawn from the October event photograph and its November position is unverified.",
            "The rest of the roof, permanent glazing and finishes, interiors, services and landscaping are outside this component.",
        ],
        "fit": fit,
    })
    print("35L327_BUILT", fit, flush=True)


def render_views(frame):
    scene = bpy.data.scenes.new("35L east construction review")
    bpy.context.window.scene = scene
    for name in ("00_SITE", COLLECTION):
        scene.collection.children.link(bpy.data.collections[name])
    scene.world = bpy.data.worlds.new("35L327 overcast sky")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.72, .81, .95, 1)
    background.inputs["Strength"].default_value = .58
    camera = bpy.data.objects.new("35L327 review camera", bpy.data.cameras.new("35L327 review camera"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    scene.camera = camera
    sun = bpy.data.objects.new("35L327 review sun", bpy.data.lights.new("35L327 review sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.data.energy, sun.data.angle = 2.15, .16
    sun.rotation_euler = (-frame.east + .35 * frame.north - 1.1 * UP).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "CYCLES"
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.resolution_x, scene.render.resolution_y = 1100, 840
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    views = {}
    for label, target, offset, scale in (
        ("south-east-overview", frame.point(863, 432, 14.5), 67 * frame.east - 40 * frame.north + 57 * UP, 73),
        ("east-terrace-and-roof-end", frame.point(1014, 476, 25.55), 35 * frame.east + 11 * frame.north + 16 * UP, 25),
    ):
        camera.location = target + offset
        camera.rotation_euler = (-offset).to_track_quat("-Z", "Y").to_euler()
        camera.data.ortho_scale = scale
        path = OUT / f"{label}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def verify():
    open_baseline()
    audit = read(OUT / "audit.json")
    assert audit["baselineSha256"] == BASE_SHA and sha(COMPONENT) == audit["componentSha256"]
    assert source_record()[1] == audit["sourceHashes"]
    assert protected_objects() == audit["protectedObjects"]
    images = set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == set(audit["addedObjects"]) and not available.images
        loaded.objects = audit["addedObjects"]
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
    update_scene()
    assert {obj.name: object_fingerprint(obj) for obj in loaded.objects} == audit["addedFingerprints"]
    assert {obj.name: list(obj.data.materials.keys()) for obj in loaded.objects} == audit["replacementMaterialBindings"]
    assert all(material_fingerprint(bpy.data.materials[name]) == checksum
               for name, checksum in audit["newMaterialGraphs"].items())
    assert set(bpy.data.images.keys()) == images and protected_objects() == audit["protectedObjects"]
    frame = SiteFrame()
    fit = verify_fit(frame)
    assert fit == audit["fit"]
    write(OUT / "fresh-process-verification.json", {
        "status": STATUS, "freshBlenderProcess": True, "baselineSha256": BASE_SHA,
        "componentSha256": sha(COMPONENT), "fit": fit, "views": render_views(frame),
    })
    print("35L327_INDEPENDENT_REOPEN_VERIFIED", fit, flush=True)


if __name__ == "__main__":
    build()

"""Model the photographed Portsmouth Street gables and dormers on the v300 roof."""

import math
import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_lincoln_chambers300 import (ROOT, COLLECTION, OUTWARD, activate_campus, box, local,
                                       ring, source_records, world)
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v300-verified/LSE_campus_detailed_v300.blend"
BASE_SHA = "98e3cfeb1010b4e3d5f6e5386255f7ff32a6342c130774e441594a9ea948801a"
OUT = ROOT / "result/blender/lincoln-roof301"
COMPONENT = OUT / "component.blend"
PREFIX = "LCH301_"
OLD_GABLES = "LCH_D5_V42_bay_gable_stone"
ROOF = "LCH_D5_V42_estimated_slate_roof_slate"
CORNICE = "LCH_D5_V42_upper_cornice_stone"
LISTING = "https://historicengland.org.uk/listing/the-list/list-entry/1227132"
FINISHES = {
    "red_brick_gables": "LCH_V42_brick",
    "copings_and_cornices": "LCH_V42_stone",
    "painted_roof_sashes": "LCH203_material_frame",
    "roof_sash_glazing": "LCH203_material_glass",
    "slate_dormer_returns": "LCH_V42_slate",
}
GABLE_FACE, DORMER_FACE = .115, .170
GABLE_CREST = 13.70
DORMER_HEAD = 12.74
FRAME_WIDTH, PANE_SETBACK = .055, .053


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate_campus()


def polygon_positions(obj, face):
    return [obj.matrix_world @ obj.data.vertices[index].co for index in face.vertices]


class RoofFront:
    """Locate the added work on the accepted roof planes and cornice."""

    def __init__(self):
        edge = bpy.data.objects[CORNICE]
        points = [local(edge.matrix_world @ vertex.co) for vertex in edge.data.vertices]
        xs, _, zs = zip(*points)
        first, last = min(xs), max(xs)
        self.mid = (first + last) / 2
        self.eaves = max(zs)
        self.dormers = ((first + 1.16, 1.34), (self.mid, 1.53), (last - 1.16, 1.34))
        roof = bpy.data.objects[ROOF]
        self.planes = [polygon_positions(roof, roof.data.polygons[i]) for i in (0, 1)]
        assert all(max(local(p)[2] for p in plane) > DORMER_HEAD for plane in self.planes)
        self.seam = local(self.planes[0][1])[0]

    def depth(self, x, z):
        a, b, c, _ = self.planes[int(x > self.seam)]
        normal = (b - a).cross(c - a).normalized()
        assert abs(normal.dot(OUTWARD)) > .7
        return (a - world(x, 0, z)).dot(normal) / normal.dot(OUTWARD)

    def gables(self):
        old = bpy.data.objects[OLD_GABLES]
        spans = []
        for face in old.data.polygons:
            xs, _, _ = zip(*(local(point) for point in polygon_positions(old, face)))
            lo, hi = min(xs), max(xs)
            spans.append((lo, (lo + hi) / 2, hi))
        assert len(spans) == 2
        return sorted(spans)


def prism(batch, outline, front, back):
    """Extrude a counterclockwise facade profile in its depth direction."""
    size = len(outline)
    vertices = [world(x, depth, z) for depth in (front, back) for x, z in outline]
    faces = [tuple(reversed(range(size))), tuple(range(size, 2 * size))]
    for index in range(size):
        following = (index + 1) % size
        faces.append((size + index, index, following, size + following))
    batch.add(vertices, faces)


def add_sash(paint, glass, opening, front):
    left, right, bottom, top = ring(paint, opening, FRAME_WIDTH, front, front - .095)
    middle = (bottom + top) / 2
    for panel in ((left, right, bottom, middle), (left, right, middle, top)):
        l, r, b, t = ring(paint, panel, .031, front - .025, front - .075)
        pane = front - PANE_SETBACK
        box(glass, l - .001, r + .001, b - .001, t + .001, pane, pane - .016)


def add_gable(span, left_shoulder, right_shoulder, bricks, cap, paint, glass):
    left, centre, right = span
    base, lower, upper = 10.71, 11.12, 12.22
    window_left, window_right = centre - .37, centre + .37
    left_rise = GABLE_CREST - (GABLE_CREST - left_shoulder) * .37 / (centre - left)
    right_rise = GABLE_CREST - (GABLE_CREST - right_shoulder) * .37 / (right - centre)
    sections = (
        ((left, base), (window_left, base), (window_left, left_rise), (left, left_shoulder)),
        ((window_right, base), (right, base), (right, right_shoulder), (window_right, right_rise)),
        ((window_left, base), (window_right, base), (window_right, lower), (window_left, lower)),
        ((window_left, upper), (window_right, upper), (window_right, right_rise),
         (centre, GABLE_CREST), (window_left, left_rise)),
    )
    for profile in sections:
        prism(bricks, profile, GABLE_FACE, -.155)
    for (x0, z0), (x1, z1) in (((left, left_shoulder), (centre, GABLE_CREST)),
                               ((centre, GABLE_CREST), (right, right_shoulder))):
        coping = ((x0, z0 - .025), (x1, z1 - .025), (x1, z1 + .087), (x0, z0 + .087))
        prism(cap, coping, GABLE_FACE + .069, -.183)
    box(cap, window_left - .05, window_right + .05, lower - .075, lower, .148, -.105)
    add_sash(paint, glass, (window_left, window_right, lower, upper), GABLE_FACE - .045)


def add_dormer(frontage, centre, width, crowned, cap, paint, glass, slate):
    left, right = centre - width / 2, centre + width / 2
    sill = frontage.eaves + .025
    box(cap, left - .036, right + .036, sill - .033, sill + .046, .222, -.118)
    for x0, x1 in ((left, centre), (centre, right)):
        add_sash(paint, glass, (x0, x1, sill + .046, DORMER_HEAD), DORMER_FACE)
    box(paint, left - .056, right + .056, DORMER_HEAD, DORMER_HEAD + .069, .236, .025)
    box(cap, left - .092, right + .092, DORMER_HEAD + .069, DORMER_HEAD + .125, .258, -.075)
    if crowned:
        spring, rise, radius = DORMER_HEAD + .118, .46, .66
        arc = [(centre + radius * math.cos(math.pi * i / 12), spring + rise * math.sin(math.pi * i / 12))
               for i in range(13)]
        prism(cap, [(centre - radius, spring - .015), (centre + radius, spring - .015), *arc], .211, -.085)
    # The visible slate cheeks and roof end slightly inside the retained pitch.
    # The overlap is below the join and gives the rendered seam no daylight gap.
    top = DORMER_HEAD + .089
    for index, x in enumerate((left, right)):
        cheek = [world(x, .109, sill), world(x, .109, top),
                 world(x, frontage.depth(x, top) - .026, top),
                 world(x, frontage.depth(x, sill) - .026, sill)]
        slate.add(cheek, [(0, 1, 2, 3) if index else (3, 2, 1, 0)])
    lid = [world(left, .114, top), world(right, .114, top),
           world(right, frontage.depth(right, top) - .027, top),
           world(left, frontage.depth(left, top) - .027, top)]
    slate.add(lid, [(3, 2, 1, 0)])


def construct():
    frontage = RoofFront()
    materials.update({role: bpy.data.materials[name] for role, name in FINISHES.items()})
    groups = [Geometry("LCH", role, role) for role in FINISHES]
    bricks, cap, paint, glass, slate = groups
    shoulders = ((12.01, 10.87), (10.87, 11.19))
    for span, (low_x, high_x) in zip(frontage.gables(), shoulders):
        add_gable(span, low_x, high_x, bricks, cap, paint, glass)
    for index, (centre, width) in enumerate(frontage.dormers):
        add_dormer(frontage, centre, width, index == 1, cap, paint, glass, slate)
    result = []
    for role, group in zip(FINISHES, groups):
        obj = group.finish()
        obj.name = obj.data.name = PREFIX + role
        obj.modifiers.clear()
        if group is bricks:
            mesh = obj.data
            for face in mesh.polygons:
                if face.normal.dot(OUTWARD) > .99:
                    for loop in face.loop_indices:
                        x, _, z = local(mesh.vertices[mesh.loops[loop].vertex_index].co)
                        mesh.uv_layers.active.data[loop].uv = (x, z)
        result.append(obj)
    return result


def archive():
    source = bpy.data.objects[OLD_GABLES]
    assert not source.hide_render and source.name in bpy.data.collections[COLLECTION].objects
    source.hide_render = True
    set_layer_hidden(source, True)
    activate_campus()


def verify_fit():
    """Confirm the new silhouettes, window apertures and retained roof in the campus."""
    activate_campus()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    source = bpy.data.objects[OLD_GABLES]
    assert source.hide_render and source.hide_get() and not bpy.data.objects[ROOF].hide_render
    frontage = RoofFront()

    def cast(x, d, z, distance):
        return scene.ray_cast(graph, world(x, d, z), -OUTWARD, distance=distance)

    def front(x, z, name, depth):
        hit, p, _, _, obj, _ = cast(x, 1.1, z, 2.2)
        assert hit and obj.name == name and abs(local(p)[1] - depth) < .00015, (name, x, z, obj, local(p))

    pane_checks = 0

    def glass(x, z, d):
        nonlocal pane_checks
        front(x, z, PREFIX + "roof_sash_glazing", d)
        assert not cast(x, d - .021, z, .095)[0], (x, z, "rear pocket")
        pane_checks += 1

    for left, centre, right in frontage.gables():
        front(centre, GABLE_CREST - .26, PREFIX + "red_brick_gables", GABLE_FACE)
        front(centre + .18, 13.15, PREFIX + "red_brick_gables", GABLE_FACE)
        for height in (11.39, 11.95):
            glass(centre, height, GABLE_FACE - .045 - PANE_SETBACK)
        front(centre - .342, 11.6, PREFIX + "painted_roof_sashes", GABLE_FACE - .045)
    for index, (centre, width) in enumerate(frontage.dormers):
        for x in (centre - width / 4, centre + width / 4):
            for h in (11.38, 12.33):
                glass(x, h, DORMER_FACE - PANE_SETBACK)
        front(centre, DORMER_HEAD + .098, PREFIX + "copings_and_cornices", .258)
        if index == 1:
            front(centre, DORMER_HEAD + .47, PREFIX + "copings_and_cornices", .211)
    for (x, _), (y, _) in zip(frontage.dormers, frontage.dormers[1:]):
        mid = (x + y) / 2
        front(mid, 12.2, ROOF, frontage.depth(mid, 12.2))
    triangles = 0
    for obj in bpy.data.collections[COLLECTION].objects:
        if not obj.name.startswith(PREFIX):
            continue
        mesh = obj.data
        assert not obj.hide_render and not obj.hide_get() and mesh.uv_layers and not obj.modifiers
        assert all(face.area > 1e-8 for face in mesh.polygons), obj.name
        assert not any(node.type == "TEX_IMAGE" for material in mesh.materials for node in material.node_tree.nodes)
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
    assert triangles < 1500, triangles
    return {"brickGables": 2, "brickFaceProbes": 4, "dormers": 3, "roundPedimentProbes": 1,
            "flatCorniceProbes": 3, "paneAndBehindPocketProbesEach": pane_checks,
            "clearBehindGlassM": .095, "retainedPitchProbes": 2, "triangles": triangles,
            "gableCrestM": GABLE_CREST, "dormerHeadM": DORMER_HEAD}


def build():
    open_source()
    sources = source_records()
    OUT.mkdir(parents=True, exist_ok=True)
    assert not COMPONENT.exists()
    added = construct()
    archive()
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 301, "building": "LCH", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in added], "archivedObjects": [OLD_GABLES], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in added},
        "newMaterialGraphs": {},
        "reusedMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name]) for name in FINISHES.values()},
        "sourceHashes": {source["path"]: source["sha256"] for source in sources},
        "sources": sources, "heritageListing": LISTING, "fit": fit, "triangles": fit["triangles"],
        "limitations": ["The 2022 Portsmouth Street photograph supports two asymmetric brick gables and three paired-light dormers, with a shallow round centre pediment.",
                        "Widths, setbacks, heights and pitch junctions are estimated against the native eaves and roof planes.",
                        "The source supports visible frontage forms. Roof build-up, chimneys, rear and interiors require further evidence."],
    })
    print("LCH301_COMPONENT_SAVED", fit, flush=True)


def append_component(audit):
    assert sha(COMPONENT) == audit["componentSha256"]
    materials_before = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    for name in set(bpy.data.materials.keys()) - materials_before:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    archive()


def render_views(added):
    frontage = RoofFront()
    scene = bpy.data.scenes.new(PREFIX + "roof_review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    target = world(frontage.mid, -.14, 11.43)
    cam = bpy.data.cameras.new(PREFIX + "camera")
    camera = bpy.data.objects.new(cam.name, cam)
    scene.collection.objects.link(camera)
    camera.location = world(frontage.mid - 5.5, 24, 13.15)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    cam.type, cam.ortho_scale, scene.camera = "ORTHO", 16.9, camera
    scene.world = bpy.data.worlds.new(PREFIX + "daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.72, .77, .83, 1)
    sky.inputs["Strength"].default_value = .62
    sun = bpy.data.lights.new(PREFIX + "sun", "SUN")
    sun.energy, sun.angle = 2.0, .17
    light = bpy.data.objects.new(sun.name, sun)
    light.rotation_euler = (target - world(frontage.mid - 5, 11, 19)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 4
    scene.render.resolution_x, scene.render.resolution_y = 1160, 580
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for label in ("before", "after"):
        bpy.data.objects[OLD_GABLES].hide_render = label == "after"
        for name in added:
            bpy.data.objects[name].hide_render = label == "before"
        path = OUT / f"{label}-roofline.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert audit["baselineSha256"] == BASE_SHA and audit["archivedObjects"] == [OLD_GABLES]
    assert audit["sourceHashes"] == {source["path"]: source["sha256"] for source in source_records()}
    names = set(bpy.data.objects.keys())
    visibility = {obj.name: obj.hide_render for obj in bpy.data.objects}
    collection = bpy.data.collections[COLLECTION]
    meshes = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    finish_graphs = {mat.name: material_fingerprint(mat) for mat in bpy.data.materials}
    images = set(bpy.data.images.keys())
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"]
    assert set(bpy.data.objects.keys()) == names | set(audit["addedObjects"])
    assert all(bpy.data.objects[name].hide_render == (hidden or name == OLD_GABLES)
               for name, hidden in visibility.items())
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in meshes.items())
    assert {mat.name: material_fingerprint(mat) for mat in bpy.data.materials} == finish_graphs
    assert set(bpy.data.images.keys()) == images
    print("LCH301_FRESH_GEOMETRY_PASSED", fit, flush=True)
    views = render_views(audit["addedObjects"])
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-lincoln-roof-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "sourceObjectNamesAndRenderVisibilityChecked": len(names),
        "originalLincolnChambersFingerprintsProtected": len(meshes),
        "originalMaterialGraphsProtected": len(finish_graphs), "fit": fit, "views": views,
    })
    print("LCH301_COMPONENT_REOPENED", flush=True)


if __name__ == "__main__":
    build()

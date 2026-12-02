"""Restore the missing granite strip between the retained Clare Market courses."""

from pathlib import Path
import math
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v311-verified/LSE_campus_detailed_v311.blend"
BASE_SHA = "7c6717da016bb066d6a29e4ccd380424951c0a71a8af5e9ac4c59db28084e090"
OUT = ROOT / "result/blender/lse-square-realm312"
SOURCES = ROOT / "data/collections/lse-square-realm312/sources.json"
PLAN = OUT / "paving-plan.json"
COMPONENT = OUT / "component.blend"

COLLECTION = "00_SITE"
PATCH = "SITE312_Clare_Market_granite_continuation"
CLARE = "SITE194_SITE_V47_Clare_Market"
DATUM = "SITE216_Expanded_flat_map_datum"
GROUND_DIRECTION = Vector((0, 0, -1))
JOINT_LEVEL = .04
SETT_LEVEL = .05
GUARDED = (
    CLARE,
    "SITE243_Houghton_paving_nonoverlapping_edges",
    "SITE206_CBG_square_stone_courses",
    "OLD_CLARE165_jointed_planter_stone",
    "OLD236_CLARE_continuous_entry_landing_edge_stone",
    "OLD292_CLARE_retained_landing_handrails",
)

CAMERA = {
    "title": "Clare Market granite paving",
    "blenderPosition": [22.23, -40.6, 5.6],
    "blenderTarget": [-10.38, -34.4, .35],
    "position": [22.23, 5.6, 40.6],
    "target": [-10.38, .35, 34.4],
    "verticalFovDegrees": 36,
}


def campus_scene():
    scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def retained_materials():
    available = bpy.data.objects[CLARE].data.materials
    names = ["SITE_V47_grout.001", *(f"SITE_V47_slab_{i}.001" for i in range(5))]
    assert set(names).issubset({material.name for material in available})
    return [bpy.data.materials[name] for name in names]


def top_hit(scene, depsgraph, xy):
    hit, point, normal, _, obj, _ = scene.ray_cast(
        depsgraph, Vector((*xy, .12)), GROUND_DIRECTION, distance=.30
    )
    assert hit and normal.z > .99, (xy, obj)
    return obj.name, round(point.z, 6)


def probe_walks(plan):
    scene = campus_scene()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    repair_hits = [top_hit(scene, depsgraph, xy) for xy in plan["surfaceProbes"]]
    route_hits = [top_hit(scene, depsgraph, xy) for xy in plan["routeProbes"]]
    return repair_hits, route_hits


def build_patch(plan):
    vertices = []
    faces = []
    slots = []
    indices = {}

    def add(triangle, z, material_index):
        indices_on_face = []
        for xy in triangle:
            point = (*xy, z)
            if point not in indices:
                indices[point] = len(vertices)
                vertices.append(point)
            indices_on_face.append(indices[point])
        a, b, c = [Vector(vertices[i]) for i in indices_on_face]
        orientation = (b - a).cross(c - a).z
        assert abs(orientation) > 1e-11
        if orientation < 0:
            indices_on_face.reverse()
        faces.append(indices_on_face)
        slots.append(material_index)

    for triangle in plan["bedTriangles"]:
        add(triangle, JOINT_LEVEL, 0)
    for variant, triangle in plan["tileTriangles"]:
        add(triangle, SETT_LEVEL, variant + 1)
    mesh = bpy.data.meshes.new(PATCH)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for material in retained_materials():
        mesh.materials.append(material)
    for face, material_index in zip(mesh.polygons, slots, strict=True):
        face.material_index = material_index
    obj = bpy.data.objects.new(PATCH, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj["destinationCollection"] = COLLECTION
    obj["scope"] = "Inset between retained Clare Market granite courses"
    return obj


def verify_fit():
    plan = read(PLAN)
    obj = bpy.data.objects[PATCH]
    assert obj.name in bpy.data.collections[COLLECTION].objects
    assert [m.name for m in obj.data.materials] == [m.name for m in retained_materials()]
    obj.data.calc_loop_triangles()
    faces = obj.data.polygons
    assert all(face.normal.z > .9999 for face in faces)
    bed_area = sum(face.area for face in faces if face.material_index == 0)
    sett_area = sum(face.area for face in faces if face.material_index != 0)
    assert abs(bed_area - plan["restoredGraniteM2"]) < .00012
    assert abs(sett_area - plan["stoneCoverageM2"]) < .00012
    hits, route = probe_walks(plan)
    assert all(name == PATCH and abs(z - SETT_LEVEL) <= .010001 for name, z in hits)
    route_owners = sorted({name for name, _ in route})
    assert CLARE in route_owners and "SITE206_CBG_square_stone_courses" in route_owners
    assert all(.039999 <= z <= .050001 for _, z in route), route
    return {
        "visibleRunM": plan["visibleRunM"],
        "restoredGraniteM2": plan["restoredGraniteM2"],
        "stoneSetts": plan["tileCount"],
        "materialSlotsReused": len(obj.data.materials),
        "triangles": len(obj.data.loop_triangles),
        "preexistingCourseOverlapM2": plan["footprintOverlapM2"],
        "minimumMeshSeparationM": plan["clearanceToExistingM"],
        "settLevelM": SETT_LEVEL,
        "jointLevelM": JOINT_LEVEL,
        "restoredSurfaceProbes": len(hits),
        "existingRouteProbes": len(route),
        "existingRouteOwners": route_owners,
    }


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    record = read(SOURCES)
    hashes = {item["path"]: item["sha256"] for item in record["references"] if "path" in item}
    hashes.update({str(path.relative_to(ROOT)): sha(path) for path in (SOURCES, PLAN)})
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    plan = read(PLAN)
    before, routes = probe_walks(plan)
    assert set(before) == {(DATUM, -.05)}, sorted(set(before))
    protected = {name: object_fingerprint(bpy.data.objects[name]) for name in GUARDED}
    patch = build_patch(plan)
    fit = verify_fit()
    assert probe_walks(plan)[1] == routes
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in protected.items())

    bpy.data.libraries.write(str(COMPONENT), {patch}, fake_user=True, compress=True)
    materials = retained_materials()
    write(OUT / "audit.json", {
        "version": 312,
        "building": "SITE",
        "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha(COMPONENT),
        "fit": fit,
        "scope": record["scope"],
        "limitations": record["limitations"],
        "sources": record["references"],
        "sourceHashes": hashes,
        "camera": CAMERA,
        "priorDefect": {"name": DATUM, "levelM": -.05, "probeCount": len(before)},
        "protectedGeometry": protected,
        "changedObjects": [],
        "archivedObjects": [],
        "addedObjects": [PATCH],
        "addedFingerprints": {PATCH: object_fingerprint(patch)},
        "replacementMaterialBindings": {PATCH: [m.name for m in materials]},
        "newMaterialGraphs": {},
        "reusedMaterialGraphs": {m.name: material_fingerprint(m) for m in materials},
    })
    print("CLARE_MARKET_312_SAVED", fit, flush=True)


def render_comparison(patch):
    live = campus_scene()
    scene = bpy.data.scenes.new("Clare Market paving comparison")
    target = Vector(CAMERA["blenderTarget"])
    for obj in live.objects:
        if obj.type != "MESH" or obj.hide_render:
            continue
        corners = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
        if (
            max(p.x for p in corners) > -44
            and min(p.x for p in corners) < 40
            and max(p.y for p in corners) > -58
            and min(p.y for p in corners) < -10
        ):
            scene.collection.objects.link(obj)
    camera_data = bpy.data.cameras.new("Clare Market paving camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = CAMERA["blenderPosition"]
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle_y = math.radians(CAMERA["verticalFovDegrees"])
    scene.camera = camera

    scene.world = bpy.data.worlds.new("Clare Market daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.76, .81, .88, 1)
    sky.inputs["Strength"].default_value = .63
    sun_data = bpy.data.lights.new("Clare Market afternoon sun", "SUN")
    sun_data.energy, sun_data.angle = 1.85, .17
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    sun.rotation_euler = Vector((.27, .46, -1)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    bpy.context.window.scene = scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.resolution_x, scene.render.resolution_y = 1120, 840
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    views = {}
    for label, hide in (("before", True), ("after", False)):
        patch.hide_render = hide
        path = OUT / f"{label}-clare-market.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"]
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    plan = read(PLAN)
    before, routes = probe_walks(plan)
    saved_defect = audit["priorDefect"]
    assert set(before) == {(saved_defect["name"], saved_defect["levelM"])}
    assert len(before) == saved_defect["probeCount"]
    with bpy.data.libraries.load(str(COMPONENT)) as (available, requested):
        assert available.objects == [PATCH]
        requested.objects = [PATCH]
    patch, = requested.objects
    for index, material in enumerate(retained_materials()):
        patch.data.materials[index] = material
    bpy.data.collections[COLLECTION].objects.link(patch)
    assert object_fingerprint(patch) == audit["addedFingerprints"][PATCH]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == digest
        for name, digest in audit["protectedGeometry"].items()
    )
    fit = verify_fit()
    assert fit == audit["fit"]
    assert probe_walks(plan)[1] == routes
    views = render_comparison(patch)
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-clare-market-paving-reopen",
        "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA,
        "componentSha256": audit["componentSha256"],
        "fit": fit,
        "views": views,
        "camera": CAMERA,
    })
    print("CLARE_MARKET_312_REOPENED", flush=True)


if __name__ == "__main__":
    build()

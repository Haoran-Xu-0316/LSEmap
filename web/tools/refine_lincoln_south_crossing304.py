"""Restore the mapped zebra crossing on the approach to the park's southwest gate."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_park_boundary211 import FenceBatch
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v303-verified/LSE_campus_detailed_v303.blend"
BASE_SHA = "2db09b9c6c052825b256975b3dfddf28727a587ae3ce867ed5cd72e156f279ca"
OUT = ROOT / "result/blender/lincoln-south-crossing304"
COMPONENT = OUT / "component.blend"
COLLECTION = "03_PUBLIC_REALM"
NAME = "SITE304_Lincoln_southwest_park_approach_zebra_bands"
MATERIAL = "COURTS212_white_tennis_paint"
ROAD = "STREET227_Asphalt_clipped_beneath_retained_stone"
FOOTWAY = "SITE217_mapped_footway_body"
PATH_ASPHALT = "SITE294_footways_outside_northwest_forecourt"
PARK_SURFACE = "PARK233_Park_grass_outside_mapped_bandstand_hardstanding"
FENCE = tuple("PARK211_perimeter_" + part for part in ("posts", "rails", "vertical_bars"))
GROUND = "SITE216_Expanded_flat_map_datum"
SOURCES = (
    ("result/blender/site_geometry.json", "c6075140529797be9b432f293c44651b0ae812eb02f4aa90206260e0dfd0a79b", None,
     "Accepted ENU crosswalk centreline, approach and public footway coordinates."),
    ("data/collections/streets/derived/roads.geojson", "8d12fd7ce6ecc95247aa2d22a5074511ea16e89a9bca2bf53ed5ad6e0468ce43",
     "https://www.openstreetmap.org/way/1337628686", "Mapped zebra crossing, centre node and concrete approach."),
    ("data/collections/streets/derived/street_objects.geojson", "a6e9d772658cbf4ed71f439d355bffd35f15c5644704886d414001def7c3ae90",
     "https://www.openstreetmap.org/node/9620045684", "Park entrance and park-side lowered kerb with tactile paving."),
)
CROSSING, CROSSING_NODE = "way/1337628686", "node/7162609186"
APPROACH, INNER_PATH = "way/1367310704", "way/1367310705"
GATE_ID, KERB = "node/338502095", "node/9620045684"
ROAD_Z, PAINT_BOTTOM, PAINT_TOP = .024, .0238, .0256
BAND_WIDTH, BAND_LENGTH, PITCH, COUNT = .50, 2.40, .96, 6
UP = Vector((0, 0, 1))


def checked_sources():
    sources = [{"path": file, "sha256": digest, "url": url, "scope": scope}
               for file, digest, url, scope in SOURCES]
    assert all(sha(ROOT / item["path"]) == item["sha256"] for item in sources)
    return sources


def registration():
    site = read(ROOT / SOURCES[0][0])
    lines = {way["id"]: [Vector((*p, 0)) for p in way["geometry"]["coordinates"]]
             for way in site["roads"] if way["id"] in {CROSSING, APPROACH, INNER_PATH}}
    assert len(lines) == 3
    outside, centre, near_park = lines[CROSSING]
    axis = (near_park - outside).normalized()
    lateral = Vector((-axis.y, axis.x, 0))
    assert abs((centre - outside).dot(lateral)) < .009
    assert (lines[APPROACH][-1] - near_park).length < .00005
    assert (lines[INNER_PATH][-1] - lines[APPROACH][0]).length < .00005
    bands = [centre + axis * PITCH * (index - (COUNT - 1) / 2) for index in range(COUNT)]
    return centre, axis, lateral, lines, bands


def activate():
    scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()


def source_records():
    roads = {r["id"]: r["properties"] for r in read(ROOT / SOURCES[1][0])["features"]
             if r["id"] in {CROSSING, CROSSING_NODE, APPROACH}}
    points = {r["id"]: r["properties"] for r in read(ROOT / SOURCES[2][0])["features"]
              if r["id"] in {GATE_ID, KERB}}
    assert roads[CROSSING]["crossing:markings"] == roads[CROSSING_NODE]["crossing:markings"] == "zebra"
    assert roads[APPROACH]["surface"] == "concrete" and points[GATE_ID]["barrier"] == "gate"
    assert points[KERB]["kerb"] == "lowered" and points[KERB]["tactile_paving"] == "yes"
    keys = ("osm_version", "osm_timestamp", "crossing:markings", "crossing:island", "crossing:signals",
            "barrier", "kerb", "tactile_paving", "surface", "maxwidth:physical")
    return {oid: {key: record[key] for key in keys if key in record}
            for oid, record in (roads | points).items()}


def check_geometry(paint):
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    _, axis, lateral, lines, bands = registration()

    def down(p):
        hit, point, normal, index, obj, _ = scene.ray_cast(graph, Vector((p.x, p.y, .51)), -UP, distance=.80)
        assert hit and normal.z > .998, (p, obj)
        return obj, point.z, index

    def asphalt(p):
        obj, z, index = down(p)
        assert obj.name == ROAD and abs(z - ROAD_Z) < .00007, (tuple(p), obj.name, z)
        assert "asphalt" in obj.data.materials[obj.data.polygons[index].material_index].name.lower()

    probes = 0
    for centre in bands:
        for a in (-.995, -.5, 0, .5, .995):
            for b in (-.995, -.5, 0, .5, .995):
                p = centre + axis * (BAND_WIDTH / 2 * a) + lateral * (BAND_LENGTH / 2 * b)
                if paint:
                    obj, z, _ = down(p)
                    assert obj.name == NAME and abs(z - PAINT_TOP) < .00006, (tuple(p), obj.name, z)
                else:
                    asphalt(p)
                probes += 1
    gap_count = 0
    for a, b in zip(bands, bands[1:]):
        for across in (-.96, -.48, 0, .48, .96):
            asphalt((a + b) / 2 + lateral * across)
            gap_count += 1
    path_count = 0
    for name in (APPROACH, INNER_PATH):
        shape = lines[name]
        for start, finish in zip(shape, shape[1:]):
            for fraction in (.1, .25, .5, .75, .9):
                obj, z, _ = down(start.lerp(finish, fraction))
                assert obj.name == FOOTWAY and abs(z - ROAD_Z) < .00007, (obj.name, z)
                path_count += 1
    return probes, gap_count, path_count


def verify_fit():
    obj = bpy.data.objects[NAME]
    assert not obj.hide_render and obj.name in bpy.data.collections[COLLECTION].objects
    assert list(obj.data.materials.keys()) == [MATERIAL]
    mesh = obj.data
    mesh.calc_loop_triangles()
    assert len(mesh.loop_triangles) == 12 * COUNT and len(mesh.vertices) == 8 * COUNT
    assert mesh.uv_layers and not obj.modifiers
    bands, gaps, path = check_geometry(paint=True)
    return {"bands": COUNT, "estimatedBandWidthM": BAND_WIDTH, "estimatedBandLengthM": BAND_LENGTH,
            "paintRiseAboveNativeAsphaltM": round(PAINT_TOP - ROAD_Z, 5),
            "paintFaceProbes": bands, "asphaltGapProbes": gaps, "gatePathContinuityProbes": path,
            "triangles": len(mesh.loop_triangles)}


def build():
    open_source()
    assert not COMPONENT.exists()
    sources = checked_sources()
    map_features = source_records()
    _, axis, _, _, positions = registration()
    support_count, _, _ = check_geometry(paint=False)
    batch = FenceBatch(NAME)
    for xy in positions:
        centre = xy + UP * ((PAINT_BOTTOM + PAINT_TOP) / 2)
        batch.box(centre, (BAND_WIDTH, BAND_LENGTH, PAINT_TOP - PAINT_BOTTOM), axis)
    material = bpy.data.materials[MATERIAL]
    obj = batch.finish(material, bpy.data.collections[COLLECTION])
    obj["sourceOsmWay"] = CROSSING
    obj["dimensionStatus"] = "Estimated paint bands within a mapped zebra crossing over verified existing asphalt"
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {obj}, fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 304, "building": "SITE", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name], "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj)},
        "replacementMaterialBindings": {obj.name: [material.name]}, "newMaterialGraphs": {},
        "reusedMaterialGraphs": {material.name: material_fingerprint(material)},
        "sourceHashes": {row["path"]: row["sha256"] for row in sources}, "sources": sources,
        "mapFeatures": map_features, "mapLiveVerifiedDate": "2026-12-02",
        "mapLiveSources": ["https://api.openstreetmap.org/api/0.6/" + oid
                           for oid in (CROSSING, CROSSING_NODE, APPROACH, KERB)],
        "originalAsphaltFootprintProbes": support_count, "fit": fit, "triangles": fit["triangles"],
        "supportObjects": [ROAD, FOOTWAY, PATH_ASPHALT],
        "scope": "Zebra road markings on the campus-side approach to the southwest Lincoln’s Inn Fields park gate.",
        "limitations": ["OpenStreetMap supplies location and zebra classification. Band count, stripe dimensions and margins are estimates registered to the accepted asphalt.",
                        "The mapped lowered kerb and tactile paving are location evidence. Their construction dimensions require a ground-level reference.",
                        "The tennis-court photograph concerns the inner court fence, and the 2026 Cheng Kin Ku photographs concern the campus forecourt. Neither resolves the crossing paint."],
    })
    print("SITE304_LIF_ZEBRA_COMPONENT", fit, flush=True)


def render_views():
    centre, _, _, lines, _ = registration()
    gate = lines[APPROACH][0]
    focus = centre.lerp(gate, .47)
    scene = bpy.data.scenes.new("SITE304_Lincoln_south_crossing_review")
    for name in (GROUND, ROAD, FOOTWAY, PATH_ASPHALT, PARK_SURFACE, *FENCE, NAME):
        scene.collection.objects.link(bpy.data.objects[name])
    bpy.context.window.scene = scene
    camera_data = bpy.data.cameras.new("SITE304_crossing_camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = focus + Vector((-9, -12, 19))
    camera.rotation_euler = (focus - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.type, camera_data.ortho_scale, scene.camera = "ORTHO", 24.7, camera
    scene.world = bpy.data.worlds.new("SITE304_crossing_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.65, .73, .82, 1)
    background.inputs["Strength"].default_value = .6
    light = bpy.data.lights.new("SITE304_crossing_sun", "SUN")
    light.energy, light.angle = 1.94, .18
    sun = bpy.data.objects.new(light.name, light)
    sun.rotation_euler = Vector((-.55, .32, -1)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 3
    scene.render.resolution_x, scene.render.resolution_y = 900, 660
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for phase in ("before", "after"):
        bpy.data.objects[NAME].hide_render = phase == "before"
        path = OUT / f"{phase}-crossing.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert sha(COMPONENT) == audit["componentSha256"] and audit["baselineSha256"] == BASE_SHA
    checked_sources()
    support, _, _ = check_geometry(paint=False)
    assert support == audit["originalAsphaltFootprintProbes"]
    before = {obj.name: obj.hide_render for obj in bpy.data.objects}
    neighbors = {name: object_fingerprint(bpy.data.objects[name])
                 for name in (GROUND, ROAD, FOOTWAY, PATH_ASPHALT, PARK_SURFACE, *FENCE)}
    original_materials = set(bpy.data.materials.keys())
    original_images = set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert source.objects == [NAME]
        target.objects = [NAME]
    obj, = target.objects
    obj.data.materials[0] = bpy.data.materials[MATERIAL]
    bpy.data.collections[COLLECTION].objects.link(obj)
    for name in set(bpy.data.materials.keys()) - original_materials:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    assert object_fingerprint(obj) == audit["addedFingerprints"][NAME]
    assert material_fingerprint(obj.data.materials[0]) == audit["reusedMaterialGraphs"][MATERIAL]
    fit = verify_fit()
    assert fit == audit["fit"]
    assert {o.name: o.hide_render for o in bpy.data.objects if o != obj} == before
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in neighbors.items())
    assert set(bpy.data.materials.keys()) == original_materials and set(bpy.data.images.keys()) == original_images
    views = render_views()
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-lincoln-south-crossing-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit,
        "originalSupportFootprintProbes": support, "originalSceneVisibilityChecked": len(before),
        "originalNeighborFingerprintsProtected": len(neighbors), "views": views,
    })
    print("SITE304_LIF_ZEBRA_REOPENED", flush=True)


if __name__ == "__main__":
    build()

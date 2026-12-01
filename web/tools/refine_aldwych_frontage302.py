"""Restore the photographed 61 Aldwych corner entrance on the v301 shell.

The September 2025 existing elevation and the archived LSE photograph agree
on the stepped opening, broad transom and paired address plates. The opening
uses the scale and position of the accepted native corner segment.
"""

import sys
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v301-verified/LSE_campus_detailed_v301.blend"
BASE_SHA = "4be26d750a7882ce0ff6a01a9bcec1a352cbe16d894ad256d6d8e3726b4a7493"
OUT = ROOT / "result/blender/aldwych-frontage302"
COMPONENT = OUT / "component.blend"
COLLECTION = "61A_EXTERIOR"
PREFIX = "ALD302_"
PHOTO = "data/collections/aldwych-frontage302/61-aldwych-lse-existing.jpg"
BROCHURE = "data/documents/61aldwych_brochure_2021.pdf"
ELEVATION = "data/collections/aldwych-boundary243/existing_aldwych_elevation.pdf"
SOURCE_MANIFEST = "data/collections/aldwych-boundary243/download-manifest.json"
ARCHIVED = (
    "61A_D5_entrance_pier_trim", "61A_D5_entrance_lintel_trim",
    "61A_D5_entrance_door_frame_bronze", "61A_D5_entrance_transom_bronze",
    "61A_D5_entrance_door_center_bronze", "61A_D5_entrance_step_shadow",
    "61A208_61A_D5_entrance_glass_glass", "61A_D5_sign",
)
CENTRE = Vector((-40.83289811692653, -129.2928742324073, 0))
AXIS = Vector((.918904, -.394482, 0)).normalized()
OUTWARD = Vector((AXIS.y, -AXIS.x, 0))
HALF_SEGMENT = 3.38448
HALF_OPENING = 2.728
HEAD = 3.700
SILL = .036
TRANSOM = 2.035
GLASS_FRONT = -.266
BACKING_FACE = -2.10
PLATE_CENTRE = 3.212
PLATE_FRONT = .139
STONE = "61A_NEXT_61A_stone"
TRIM = "61A_trim"
DARK = "61A_metal"


def world(x, depth, z):
    return CENTRE + AXIS * x + OUTWARD * depth + Vector((0, 0, z))


def local(point):
    delta = point - CENTRE
    return delta.dot(AXIS), delta.dot(OUTWARD), point.z


def box(batch, left, right, back, front, bottom, top):
    outline = ((left, bottom), (right, bottom), (right, top), (left, top))
    vertices = [world(x, depth, z) for depth in (front, back) for x, z in outline]
    faces = ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0))
    batch.add(vertices, faces)


def open_source():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def source_records():
    elevation = next(record for record in read(ROOT / SOURCE_MANIFEST)["sources"]
                     if record["label"] == "EXISTING_ALDWYCH_ELEVATION")
    assert elevation["file"] == ELEVATION and sha(ROOT / ELEVATION) == elevation["sha256"]
    records = [
        {"path": ELEVATION, "url": elevation["url"], "published": elevation["published"],
         "drawing": "7341-WMA-XX-XX-DR-A-2001 P01, view 2",
         "supports": "Existing stepped stone surround, three upper lights, four lower leaves and two address plaques."},
        {"path": PHOTO, "url": "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/61Aldwych-1.jpg",
         "captureDate": "2014-03-08 (EXIF DateTimeOriginal)",
         "supports": "Dark bronze, recessed large glazing, shallow visible lobby returns and low paired address plates."},
        {"path": BROCHURE, "url": "https://s3-eu-west-1.amazonaws.com/agents-society-assets-files/ae303325518c4f9634961cdca4a7cfdc-61%20Aldwych_A4%20Brochure_2021_.pdf",
         "published": "2021-05", "supports": "Existing reception relationship to the Aldwych door and secondary Kingsway access."},
    ]
    for record in records:
        record["sha256"] = sha(ROOT / record["path"])
    assert records[1]["sha256"] == "c485a68cbb7a083123331e847f5d2f13ede78b8c60db163f00dac26f25405845"
    return records


def material(role, color, roughness, metallic=0):
    result = bpy.data.materials.new(PREFIX + role)
    result.use_nodes = True
    result.diffuse_color = (*color, 1)
    surface = result.node_tree.nodes["Principled BSDF"].inputs
    surface["Base Color"].default_value = result.diffuse_color
    surface["Metallic"].default_value = metallic
    surface["Roughness"].default_value = roughness
    return result


def stone_surround(batch):
    # Each contour retains the corner centre and reduces the opening towards
    # the recessed glazing plane. Mitred faces share the upright/head corners.
    profile = (
        (HALF_SEGMENT, 4.106, .106), (3.062, 4.004, .106),
        (3.030, 3.976, .127), (2.994, 3.944, .127),
        (2.872, 3.827, .077), (2.792, 3.754, -.105),
        (HALF_OPENING, HEAD, -.191), (HALF_OPENING, HEAD, -.326),
        (HALF_SEGMENT, 4.106, -.326),
    )
    vertices = [world(x, depth, height) for width, top, depth in profile
                for x, height in ((-width, 0), (-width, top), (width, top), (width, 0))]
    faces = []
    for index in range(len(profile)):
        outer, inner = 4 * index, 4 * ((index + 1) % len(profile))
        faces.extend((outer + edge, inner + edge, inner + edge + 1, outer + edge + 1) for edge in range(3))
    faces.append(tuple(range(4 * (len(profile) - 1), -1, -4)))
    faces.append(tuple(range(3, 4 * len(profile), 4)))
    batch.add(vertices, faces)


def glass_and_joinery(glass, bronze):
    lower_bounds = [-HALF_OPENING, -HALF_OPENING / 2, 0, HALF_OPENING / 2, HALF_OPENING]
    upper_bounds = [-HALF_OPENING, -HALF_OPENING / 3, HALF_OPENING / 3, HALF_OPENING]
    for z0, z1, stations in ((SILL + .070, TRANSOM - .075, lower_bounds),
                             (TRANSOM + .075, HEAD - .053, upper_bounds)):
        for x0, x1 in zip(stations, stations[1:]):
            box(glass, x0 + .020, x1 - .020, GLASS_FRONT - .018, GLASS_FRONT, z0, z1)
        for x in stations[1:-1]:
            box(bronze, x - .027, x + .027, -.307, -.232, z0, z1)
    for sign in (-1, 1):
        a, b = sorted((sign * HALF_OPENING, sign * (HALF_OPENING - .055)))
        box(bronze, a, b, -.323, -.203, SILL, HEAD)
    for low, high in ((SILL, SILL + .070), (TRANSOM - .075, TRANSOM + .075), (HEAD - .053, HEAD)):
        box(bronze, -HALF_OPENING + .055, HALF_OPENING - .055, -.317, -.210, low, high)


def lobby_returns(batch, threshold):
    # Seal only the portion visible through the new glazing. The separate
    # historical reception study remains at its original coordinates.
    for sign in (-1, 1):
        a, b = sorted((sign * HALF_OPENING, sign * (HALF_OPENING + .12)))
        box(batch, a, b, BACKING_FACE - .11, -.325, SILL, HEAD)
    box(batch, -HALF_OPENING, HALF_OPENING, BACKING_FACE - .11, BACKING_FACE, SILL, HEAD)
    box(batch, -HALF_OPENING - .12, HALF_OPENING + .12, BACKING_FACE - .11, -.325, HEAD, HEAD + .10)
    box(threshold, -HALF_OPENING, HALF_OPENING, BACKING_FACE - .11, .083, 0, SILL)


def address_letters(batch, text, x, z, size):
    data = bpy.data.curves.new(PREFIX + "temporary_lettering", "FONT")
    data.body, data.size, data.align_x, data.align_y = text, size, "CENTER", "CENTER"
    data.resolution_u = 4
    data.fill_mode = "FRONT"
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = world(x, PLATE_FRONT + .0015, z)
    obj.rotation_euler = Matrix((AXIS, Vector((0, 0, 1)), OUTWARD)).transposed().to_euler()
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    faces = [tuple(face.vertices) for face in mesh.polygons if face.area > 1e-10]
    assert faces and all(face.normal.z > .99 for face in mesh.polygons if face.area > 1e-10)
    batch.add(points, faces)
    evaluated.to_mesh_clear()
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(data)


def construct():
    glazing = material("clear_neutral_glazing", (.63, .70, .67), .24)
    surface = glazing.node_tree.nodes["Principled BSDF"].inputs
    surface["Transmission Weight"].default_value = .86
    surface["IOR"].default_value = 1.46
    glazing["webOpacity"] = .37
    glazing["webClosedGlazing"] = True
    finishes = {
        "stone_entry_surround": bpy.data.materials[STONE],
        "recessed_entry_returns": bpy.data.materials[TRIM],
        "stone_threshold": bpy.data.materials["61A_shadow"],
        "door_and_upper_light_frames": material("dark_bronze_joinery", (.098, .066, .046), .38, .62),
        "entry_glazing": glazing,
        "address_plaque_faces": material("brushed_address_plate", (.39, .41, .41), .44, .60),
        "address_plaque_letters": bpy.data.materials[DARK],
    }
    materials.update(finishes)
    groups = {role: Geometry("61A", role, role) for role in finishes}
    stone_surround(groups["stone_entry_surround"])
    glass_and_joinery(groups["entry_glazing"], groups["door_and_upper_light_frames"])
    lobby_returns(groups["recessed_entry_returns"], groups["stone_threshold"])
    for x in (-PLATE_CENTRE, PLATE_CENTRE):
        box(groups["address_plaque_faces"], x - .147, x + .147, .105, PLATE_FRONT, .753, 1.055)
        address_letters(groups["address_plaque_letters"], "61", x, .938, .179)
        address_letters(groups["address_plaque_letters"], "ALDWYCH", x, .808, .038)
    added = []
    for role, group in groups.items():
        obj = group.finish()
        obj.data.name = obj.name = PREFIX + role
        obj.modifiers.clear()
        added.append(obj)
    return added


def archive():
    for name in ARCHIVED:
        obj = bpy.data.objects[name]
        assert not obj.hide_render and obj.name in bpy.data.collections[COLLECTION].objects
        obj.hide_render = True
        set_layer_hidden(obj, True)
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def verify_fit():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    assert all(bpy.data.objects[name].hide_render and bpy.data.objects[name].hide_get() for name in ARCHIVED)

    def hit(x, z, depth, distance, role, face):
        found, p, n, _, obj, _ = scene.ray_cast(graph, world(x, depth, z), -OUTWARD, distance=distance)
        assert found and obj.name == PREFIX + role and abs(local(p)[1] - face) < .001, (x, z, p, obj)
        assert n.dot(OUTWARD) > .95, (obj.name, list(n))

    panes = [(HALF_OPENING * factor, height)
             for factors, height in (((-.75, -.25, .25, .75), 1.1), ((-2 / 3, 0, 2 / 3), 2.80))
             for factor in factors]
    for x, z in panes:
        hit(x, z, .5, 1.2, "entry_glazing", GLASS_FRONT)
        start = GLASS_FRONT - .040
        assert not scene.ray_cast(graph, world(x, start, z), -OUTWARD, distance=1.7)[0]
        hit(x, z, start, 2.2, "recessed_entry_returns", BACKING_FACE)
    for x, z in ((0, TRANSOM), (0, 1.0), (-HALF_OPENING / 3, 2.8), (HALF_OPENING / 3, 2.8)):
        hit(x, z, .5, 1.2, "door_and_upper_light_frames", -.210 if z == TRANSOM else -.232)
    for sign in (-1, 1):
        hit(sign * PLATE_CENTRE, .770, .5, 1.1, "address_plaque_faces", PLATE_FRONT)
        hit(sign * 3.31, 1.30, .5, 1.1, "stone_entry_surround", .106)

    triangles = 0
    for obj in bpy.data.collections[COLLECTION].objects:
        if not obj.name.startswith(PREFIX):
            continue
        mesh = obj.data
        assert not obj.hide_render and not obj.hide_get() and not obj.modifiers and mesh.uv_layers
        assert all(face.area > 1e-10 for face in mesh.polygons), obj.name
        assert all(abs(local(v.co)[0]) < HALF_SEGMENT + .001 and 0 <= v.co.z <= 4.107 for v in mesh.vertices)
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
    assert triangles < 1000
    surround = bpy.data.objects[PREFIX + "stone_entry_surround"].data
    edge_use = Counter(edge for face in surround.polygons for edge in face.edge_keys)
    assert set(edge_use.values()) == {2}
    assert bpy.data.materials[PREFIX + "clear_neutral_glazing"]["webOpacity"] == .37
    return {"upperLights": 3, "lowerGlazedLeaves": 4, "addressPlaques": 2,
            "glassAndBackingProbesEach": len(panes), "joineryProbes": 4, "stoneAndPlaqueProbes": 4,
            "openWidthM": round(2 * HALF_OPENING, 3), "reconstructedSegmentWidthM": round(2 * HALF_SEGMENT, 3),
            "clearBehindGlassM": 1.7, "glazingWebOpacity": .37, "closedStoneSurround": True, "triangles": triangles}


def build():
    open_source()
    assert not COMPONENT.exists()
    sources = source_records()
    images = set(bpy.data.images.keys())
    existing_materials = set(bpy.data.materials.keys())
    added = construct()
    archive()
    fit = verify_fit()
    assert set(bpy.data.images.keys()) == images
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    finish_names = {item.name for obj in added for item in obj.data.materials}
    write(OUT / "audit.json", {
        "version": 302, "building": "61A", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in added], "archivedObjects": list(ARCHIVED), "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in added},
        "newMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name])
                              for name in sorted(finish_names - existing_materials)},
        "reusedMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name])
                                 for name in sorted(finish_names & existing_materials)},
        "sourceHashes": {source["path"]: source["sha256"] for source in sources}, "sources": sources,
        "fit": fit, "triangles": fit["triangles"],
        "limitations": ["Opening width and height follow the existing 6.769 m native segment. The 2025 elevation and photograph support the composition; profiles and optics are visual estimates.",
                        "Only the shallow visible entry enclosure is represented. The separately authored 2021 reception study is preserved.",
                        "The revision covers the corner opening. The wider footprint and the 61A/CON boundary are provisional. The 2025 existing elevation predates the planned academic conversion."],
    })
    print("ALD302_COMPONENT_SAVED", fit, flush=True)


def append_component(audit):
    assert sha(COMPONENT) == audit["componentSha256"]
    old_materials = set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit["addedObjects"])
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for slot, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    allowed_materials = old_materials | audit["newMaterialGraphs"].keys()
    for name in set(bpy.data.materials.keys()) - allowed_materials:
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users, name
        bpy.data.materials.remove(material)
    archive()


def render_views(added):
    scene = bpy.data.scenes.new(PREFIX + "entrance_review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    bpy.context.window.scene = scene
    cam = bpy.data.cameras.new(PREFIX + "camera")
    camera = bpy.data.objects.new(cam.name, cam)
    scene.collection.objects.link(camera)
    camera.location = world(4.8, 17, 4.25)
    camera.rotation_euler = (world(0, -.15, 3.2) - camera.location).to_track_quat("-Z", "Y").to_euler()
    cam.lens, scene.camera = 38, camera
    scene.world = bpy.data.worlds.new(PREFIX + "daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.72, .77, .83, 1)
    sky.inputs["Strength"].default_value = .62
    sun = bpy.data.lights.new(PREFIX + "sun", "SUN")
    sun.energy, sun.angle = 2.0, .17
    light = bpy.data.objects.new(sun.name, sun)
    light.rotation_euler = (-OUTWARD + AXIS * .5 + Vector((0, 0, -.94))).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 14, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 4
    scene.render.resolution_x, scene.render.resolution_y = 1100, 720
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    views = {}
    for label in ("before", "after"):
        for name in ARCHIVED:
            bpy.data.objects[name].hide_render = label == "after"
        for name in added:
            bpy.data.objects[name].hide_render = label == "before"
        file = OUT / f"{label}-corner-entrance.png"
        scene.render.filepath = str(file)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(file.relative_to(ROOT))] = sha(file)
    assert len(set(views.values())) == 2
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert audit["baselineSha256"] == BASE_SHA and audit["archivedObjects"] == list(ARCHIVED)
    assert audit["sourceHashes"] == {source["path"]: source["sha256"] for source in source_records()}
    originals = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].objects}
    all_names = set(bpy.data.objects.keys())
    visibility = {obj.name: obj.hide_render for obj in bpy.data.objects}
    old_materials = set(bpy.data.materials.keys())
    images = set(bpy.data.images.keys())
    append_component(audit)
    fit = verify_fit()
    assert fit == audit["fit"] and set(bpy.data.objects.keys()) == all_names | set(audit["addedObjects"])
    assert all(object_fingerprint(bpy.data.objects[name]) == fingerprint for name, fingerprint in originals.items())
    assert all(bpy.data.objects[name].hide_render == (True if name in ARCHIVED else value) for name, value in visibility.items())
    assert set(bpy.data.materials.keys()) == old_materials | audit["newMaterialGraphs"].keys()
    for name, digest in (audit["newMaterialGraphs"] | audit["reusedMaterialGraphs"]).items():
        assert material_fingerprint(bpy.data.materials[name]) == digest, name
    assert set(bpy.data.images.keys()) == images and sha(BASE) == BASE_SHA
    views = render_views(audit["addedObjects"])
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-aldwych-entry-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "sourceObjectNamesAndRenderVisibilityChecked": len(all_names),
        "originalBuildingObjectFingerprintsChecked": len(originals),
        "newImages": 0, "fit": fit, "views": views,
    })
    print("ALD302_INDEPENDENT_REOPEN", fit, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ()
    if "--review" in args:
        review()
    else:
        build()

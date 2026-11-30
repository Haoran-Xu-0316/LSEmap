"""Fit the photographed Student Services entrance lettering and metal trim."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden
from refine_clare_fixtures263 import tree
from refine_old_clare_entrance292 import (
    DOOR_DEPTHS, DOOR_LEFT, DOOR_WIDTHS, HEAD, OUTWARD, RIGHT, local, world,
)
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v296.blend"
BASE_SHA = "a9857d5dbda33abe8a1b6c5b7dc80333c4bd2d599807b79700f733db06abf1ec"
OUT = NATIVE / "old-ssc-front297"
COLLECTION = "OLD_EXTERIOR"
PREFIX = "OLD297_SSC_"
FRAME = "OLD292_CLARE_single_leaf_frames_and_pulls"
PANES = "OLD292_CLARE_clear_leaf_and_sidelights"
BLUE = "OLD292_CLARE_retained_blue_joinery"
LINING = "OLD201_CLARE_blue_portal_lining"
PERIMETER = (0, 2, 3, 4)
BLUE_FACE = -.320
HEAD_EDGE = -.309
HEAD_TOP = 2.915
FONT_SLOTS = ("font", "font_bold", "font_italic", "font_bold_italic")
LETTERING = (
    ("OLD201_CLARE_student_services", "student_services_letters", 1.53, .109, 3.245),
    ("OLD201_CLARE_building_name", "old_building_letters", 1.21, .190, 3.045),
)
ARCHIVE = (FRAME, *(row[0] for row in LETTERING))
SOURCES = (
    "data/collections/old-ssc-2026/clare-market-entrance-survey.jpg",
    "data/collections/public-realm-2026/user-references/reference-04.png",
)


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage296/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    ensure_campus_layer()


def ensure_campus_layer():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def finish(role, color, metal, roughness):
    material = bpy.data.materials.new(PREFIX + role)
    material.use_nodes = True
    material.diffuse_color = (*color, 1)
    shader = material.node_tree.nodes["Principled BSDF"]
    for field, value in (
        ("Base Color", material.diffuse_color), ("Metallic", metal), ("Roughness", roughness),
    ):
        shader.inputs[field].default_value = value
    return material


def clone(source, name):
    assert not source.hide_render and source.parent is None and not source.constraints
    added = source.copy()
    added.data = source.data.copy()
    added.name = added.data.name = PREFIX + name
    added["originalObject"] = source.name
    added["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[COLLECTION].objects.link(added)
    return added


def bounds(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    points = [local(evaluated.matrix_world @ vertex.co) for vertex in mesh.vertices]
    evaluated.to_mesh_clear()
    return tuple(tuple(minmax(point[i] for point in points) for i in range(3))
                 for minmax in (min, max))


def letter_sign(specification, surface):
    source_name, role, width, height, center_z = specification
    source = bpy.data.objects[source_name]
    lo, hi = bounds(source)
    added = clone(source, role)
    added.scale.x *= width / (hi[0] - lo[0])
    added.scale.y *= height / (hi[2] - lo[2])
    added.data.materials[0] = surface
    bpy.context.view_layer.update()
    low, high = bounds(added)
    added.location += -RIGHT * ((low[0] + high[0]) / 2) + OUTWARD * (BLUE_FACE - .001 - low[1]) + Vector(
        (0, 0, center_z - (low[2] + high[2]) / 2)
    )
    bpy.context.view_layer.update()
    return added


def frame_trim(surface):
    source = bpy.data.objects[FRAME]
    added = clone(source, "outer_perimeter_frame")
    assert len(added.data.vertices) == 160 and len(added.data.polygons) == 120
    added.data.materials.append(surface)
    slot = len(added.data.materials) - 1
    for face in added.data.polygons:
        parts = {index // 8 for index in face.vertices}
        assert len(parts) == 1
        if parts.pop() in PERIMETER:
            assert face.material_index == 0
            face.material_index = slot
    return added


def head_flashing(material):
    """Fold around the head behind the visible silver face."""
    profile = ((-.488, HEAD - .007), (HEAD_EDGE, HEAD - .007), (HEAD_EDGE, HEAD_TOP),
               (-.322, HEAD_TOP), (-.322, HEAD + .003), (-.488, HEAD + .003))
    count = len(profile)
    vertices = [world(x, depth, z) for x in (-.790, .790) for depth, z in profile]
    faces = [tuple(range(count)), tuple(reversed(range(count, 2 * count)))]
    for i in range(count):
        j = (i + 1) % count
        faces.append((i, j, j + count, i + count))
    mesh = bpy.data.meshes.new(PREFIX + "folded_outer_head")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def surface_depth(bvh, x, z):
    hit = bvh.ray_cast(world(x, .5, z), -OUTWARD, 2.25)[0]
    return local(hit)[1] if hit is not None else None


def opening_widths(model):
    widths = []
    for depth in DOOR_DEPTHS:
        start = world(DOOR_LEFT + .03, depth, 1.65)
        a = model.ray_cast(start, -RIGHT, .12)
        b = model.ray_cast(start, RIGHT, 1.1)
        assert a[0] is not None and b[0] is not None
        widths.append(round(a[3] + b[3], 5))
    return widths


def verify_fit():
    ensure_campus_layer()
    source = bpy.data.objects[FRAME]
    trimmed = bpy.data.objects[PREFIX + "outer_perimeter_frame"]
    assert source.matrix_world == trimmed.matrix_world
    assert all(first.co == second.co for first, second in zip(source.data.vertices, trimmed.data.vertices))
    assert tuple(trimmed.data.materials[:2]) == tuple(source.data.materials)
    assert all(tuple(a.vertices) == tuple(b.vertices) for a, b in zip(source.data.polygons, trimmed.data.polygons))
    finished_faces = []
    for first, second in zip(source.data.polygons, trimmed.data.polygons):
        if first.vertices[0] // 8 in PERIMETER:
            assert second.material_index == 2
            finished_faces.append(second)
        else:
            assert first.material_index == second.material_index
    assert len(finished_faces) == 24

    old_frame, new_frame = tree(source), tree(trimmed)
    assert opening_widths(old_frame) == opening_widths(new_frame) == list(DOOR_WIDTHS)
    glass, blue, liner = (tree(bpy.data.objects[name]) for name in (PANES, BLUE, LINING))
    head = tree(bpy.data.objects[PREFIX + "folded_outer_head"])
    bands = {
        "head": [(x, HEAD - .012) for x in (-.63, -.32, 0, .32, .63)],
        "leftJamb": [(-.779, z) for z in (1.07, 1.63, 2.29)],
        "rightJamb": [(.778, z) for z in (1.07, 1.63, 2.29)],
    }
    verified_trim = 0
    for role, samples in bands.items():
        for x, z in samples:
            depth = surface_depth(new_frame, x, z)
            assert depth is not None and abs(depth - surface_depth(old_frame, x, z)) < .00004
            assert all(other is None or other < depth - .00001 for other in (
                surface_depth(glass, x, z), surface_depth(blue, x, z), surface_depth(liner, x, z),
            )), (role, x, z, depth)
            verified_trim += 1
    head_checks = 0
    for x in (-.72, -.46, 0, .46, .72):
        for z in (2.881, 2.900, 2.911):
            assert abs(surface_depth(head, x, z) - HEAD_EDGE) < .00004
            assert abs(surface_depth(blue, x, z) - BLUE_FACE) < .00004
            assert surface_depth(glass, x, z) is None
            head_checks += 1
        assert surface_depth(head, x, HEAD - .035) is None
    same_view = 0
    for x in (-.64, -.38, -.17, .28, .55, .68):
        for z in (1.05, 1.58, 2.47):
            start = world(x, .5, z)
            hit = glass.ray_cast(start, -OUTWARD, 2.35)[0]
            assert hit is not None and abs(local(hit)[1] - DOOR_DEPTHS[0]) < .00004
            second = glass.ray_cast(hit - OUTWARD * .004, -OUTWARD, 1.30)[0]
            assert second is not None and abs(local(second)[1] - DOOR_DEPTHS[1]) < .00004
            assert new_frame.ray_cast(start, -OUTWARD, 2.20)[0] is None
            assert head.ray_cast(start, -OUTWARD, 2.20)[0] is None
            same_view += 1

    letters = {}
    for old_name, role, width, height, center_z in LETTERING:
        obj = bpy.data.objects[PREFIX + role]
        original = bpy.data.objects[old_name]
        low, high = bounds(obj)
        old_low, old_high = bounds(original)
        assert obj.data.body == original.data.body and obj.data.font == original.data.font
        assert abs((high[0] - low[0]) - width) < .00004 and abs(high[0] + low[0]) < .00004
        assert abs((high[2] - low[2]) - height) < .00004
        assert abs((high[2] + low[2]) / 2 - center_z) < .00004
        assert abs(low[1] - BLUE_FACE + .001) < .00004
        assert abs((high[1] - low[1]) - (old_high[1] - old_low[1])) < .00004
        mounts = 0
        for x in (-width * .47, -width * .25, 0, width * .25, width * .47):
            for z in (low[2] + .01, center_z, high[2] - .01):
                assert abs(surface_depth(blue, x, z) - BLUE_FACE) < .00004
                assert surface_depth(head, x, z) is None
                mounts += 1
        letters[role] = {
            "previousWidthM": round(old_high[0] - old_low[0], 5),
            "widthM": width, "heightM": height, "centerM": center_z, "mountingSurfaceProbes": mounts,
        }
    return {
        "lettering": letters, "openingWidthsM": list(DOOR_WIDTHS), "reusedFrameFaces": 120,
        "perimeterFinishFaces": len(finished_faces), "firstHitTrimProbes": verified_trim,
        "foldedHeadProbes": head_checks, "retainedDoubleGlazingSightlines": same_view,
        "netAdditionalTriangles": 20,
    }


def owner_state():
    objects = bpy.data.collections[COLLECTION].all_objects
    geometry = {obj.name: object_fingerprint(obj) for obj in objects}
    materials = {surface.name: material_fingerprint(surface) for obj in objects
                 if getattr(obj.data, "materials", None) for surface in obj.data.materials if surface}
    visibility = {obj.name: obj.hide_render for obj in objects}
    return geometry, materials, visibility


def archive_originals():
    for name in ARCHIVE:
        original = bpy.data.objects[name]
        assert not original.hide_render
        original.hide_render = True
        set_layer_hidden(original, True)


def assert_protected(protected):
    geometry, materials, visibility = protected
    assert all(object_fingerprint(bpy.data.objects[name]) == value for name, value in geometry.items())
    assert all(material_fingerprint(bpy.data.materials[name]) == value for name, value in materials.items())
    assert all(bpy.data.objects[name].hide_render == (value or name in ARCHIVE)
               for name, value in visibility.items())


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    protected = owner_state()
    silver = finish("satin_silver", (.55, .57, .58), .42, .34)
    gunmetal = finish("satin_gunmetal", (.13, .146, .155), .28, .37)
    owned = [frame_trim(silver), head_flashing(silver)]
    owned.extend(letter_sign(specification, finish_value)
                 for specification, finish_value in zip(LETTERING, (silver, gunmetal)))
    archive_originals()
    fit = verify_fit()
    assert_protected(protected)
    bpy.data.libraries.write(str(component), set(owned), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 297, "building": "OLD", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "sourceHashes": {name: sha(ROOT / name) for name in SOURCES},
        "sourceUrls": ["https://www.accessable.co.uk/london-school-of-economics/access-guides/student-services-centre-london"],
        "photoCaptureDates": [None, None],
        "photoEvidence": "Both frontal views show the silver Student Services Centre line nearly matching the door frame span, the darker Old Building line near four fifths, and a satin metal perimeter at the exterior doors.",
        "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedObjects": [obj.name for obj in owned],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in owned},
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in owned},
        "replacementFontBindings": {obj.name: {field: getattr(obj.data, field).name for field in FONT_SLOTS}
                                    for obj in owned if obj.type == "FONT"},
        "webGeometrySources": {obj.name: obj["webGeometrySource"] for obj in owned if obj.get("webGeometrySource")},
        "newMaterialGraphs": {material.name: material_fingerprint(material) for material in (silver, gunmetal)},
        "fit": fit,
        "scope": "Photo-estimated inscription proportions remounted to the existing blue backing and the folded silver head trim of the outer Student Services door.",
        "limitations": "Uncalibrated photographs show relative material and size, with unknown capture dates. Letter shapes use the accepted font. Two existing door openings, glass, blue casing, stone, and room geometry retain their checked identities.",
    })
    print("OLD297_SAVED", fit, flush=True)


def review():
    open_source()
    record = read(OUT / "audit.json")
    component = ROOT / record["componentPath"]
    assert sha(component) == record["componentSha256"]
    collection = bpy.data.collections[COLLECTION]
    protected = owner_state()
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    scene.render.resolution_x, scene.render.resolution_y = 900, 740
    scene.camera.data.ortho_scale = 5.14
    target = world(.32, -.3, 2.63)
    scene.camera.location = target + OUTWARD * 13 + RIGHT * .53 + Vector((0, 0, .42))
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    sun = next(obj for obj in scene.collection.objects if obj.type == "LIGHT")
    sun.rotation_euler = (-OUTWARD - .56 * RIGHT + Vector((0, 0, -.71))).to_track_quat("-Z", "Y").to_euler()
    views = {}

    def render(phase):
        path = OUT / f"{phase}-student-services-front.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    ensure_campus_layer()
    with bpy.data.libraries.load(str(component)) as (available, selected):
        assert set(record["addedObjects"]) <= set(available.objects)
        selected.objects = record["addedObjects"]
    for obj in selected.objects:
        for index, mat_name in enumerate(record["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[mat_name]
        for field, font_name in record["replacementFontBindings"].get(obj.name, {}).items():
            setattr(obj.data, field, bpy.data.fonts[font_name])
        collection.objects.link(obj)
    archive_originals()
    fit = verify_fit()
    assert fit == record["fit"]
    assert_protected(protected)
    assert all(object_fingerprint(obj) == record["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == value for name, value in record["newMaterialGraphs"].items())
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-old-ssc-front-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": record["componentSha256"],
        "fit": fit, "views": views, "retainedExteriorObjectsChecked": len(protected[0]),
        "retainedPropertyGraphsChecked": len(protected[1]),
    })
    print("OLD297_FRESH_REOPEN", fit, flush=True)


if __name__ == "__main__":
    build()

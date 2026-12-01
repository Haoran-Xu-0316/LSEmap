"""Restore the three visible louvres and stone joints of the Old Building approach."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import discard_unused_component_materials, object_fingerprint, set_layer_hidden, update_scene
from refine_portsmouth_exterior207 import material_fingerprint
from refine_street_environment175 import FACE, N, ORIGIN, U, VENTS, WALL as SOURCE_WALL, world

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v301-verified/LSE_campus_detailed_v301.blend"
BASE_SHA = "4be26d750a7882ce0ff6a01a9bcec1a352cbe16d894ad256d6d8e3726b4a7493"
OUT = ROOT / "result/blender/houghton-wall302"
COMPONENT = OUT / "component.blend"
PHOTO = "data/collections/public-realm-2026/user-references/reference-09.png"
ACCESS_SURVEY = "https://www.accessable.co.uk/london-school-of-economics/access-guides/old-building#entrance-main-entrance"
COLLECTION = "OLD_EXTERIOR"
WALL = "OLD302_Houghton_ramp_jointed_wall"
GRILLE = "OLD302_Houghton_middle_vent_frame_and_louvres"
BACK = "OLD302_Houghton_middle_vent_recess"
ORIGINAL_GRILLES = "SITE175_Houghton_approach_vent_pair"
PAVING = ("SITE243_Houghton_paving_support", "SITE243_Houghton_paving_nonoverlapping_edges")
PROTECTED = (*PAVING, ORIGINAL_GRILLES, "OLD_NEXT_APPROACH_continuous_ramp_surface",
             "OLD_NEXT_APPROACH_continuous_handrail", "OLD293_HOUGHTON_granite_stair_courses",
             "OLD293_HOUGHTON_jointed_landing_and_tactile_stone", "OLD178_Houghton_approach_black_posts")
STONE = "OLD_NEXT_OLD_NEXT_APPROACH_stone"
METAL = "SITE175_vent_frame"
DARK = "SITE175_vent_recess"

START, END = -23.25366, -11.38215
STREET_Z, LANDING_Z = .05, .69
MIDDLE_X, CENTRE_Z, WIDTH, HEIGHT = -20.33, .254, .44, .20
COURSE_START, COURSE_END = START + .023, -16.20
COPING_HEIGHT = .10
JOINT_WIDTH, JOINT_DEPTH = .008, .007
PANEL_JOINTS = (-22.49, -21.08, -19.47, -17.92, -16.58)
ANGLE = math.atan2(U.y, U.x)


def open_source():
    assert sha(BASE) == BASE_SHA
    if Path(bpy.data.filepath) != BASE:
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    update_scene()


def top(x):
    return LANDING_Z + (STREET_Z - LANDING_Z) * (x - START) / (END - START)


def rectangle(x0, x1, lo, hi):
    return [(x0, lo), (x1, lo), (x1, hi), (x0, hi)]


def cut(wall, openings):
    """Subtract disjoint closed cutters in one Boolean operation."""
    outer_depth = FACE + .06
    vertices, faces = [], []
    box_faces = ((0, 1, 2, 3), (7, 6, 5, 4), (1, 0, 4, 5), (2, 1, 5, 6), (3, 2, 6, 7), (0, 3, 7, 4))
    for profile, back_depth in openings:
        start = len(vertices)
        vertices.extend(world(x, depth, z) for depth in (outer_depth, back_depth) for x, z in profile)
        faces.extend(tuple(start + index for index in face) for face in box_faces)
    mesh = bpy.data.meshes.new("Houghton ramp cut")
    mesh.from_pydata(vertices, [], faces)
    cutter = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(cutter)
    mod = wall.modifiers.new("Recess in the stone face", "BOOLEAN")
    mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
    bpy.context.view_layer.objects.active = wall
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    bpy.data.meshes.remove(mesh)


def restore_wall(collection):
    source = collection.objects[SOURCE_WALL]
    assert not source.hide_render and not source.modifiers
    wall = source.copy()
    wall.data = source.data.copy()
    wall.name = wall.data.name = WALL
    collection.objects.link(wall)
    opening = rectangle(MIDDLE_X - WIDTH / 2, MIDDLE_X + WIDTH / 2,
                        CENTRE_Z - HEIGHT / 2, CENTRE_Z + HEIGHT / 2)
    lower = [top(x) - COPING_HEIGHT - JOINT_WIDTH / 2 for x in (COURSE_START, COURSE_END)]
    course = [(COURSE_START, lower[0]), (COURSE_END, lower[1]),
              (COURSE_END, lower[1] + JOINT_WIDTH), (COURSE_START, lower[0] + JOINT_WIDTH)]
    cuts = [(opening, FACE - .18 - .04), (course, FACE - JOINT_DEPTH)]
    for x in PANEL_JOINTS:
        joint = rectangle(x - JOINT_WIDTH / 2, x + JOINT_WIDTH / 2, STREET_Z + .018,
                          top(x) - COPING_HEIGHT - JOINT_WIDTH / 2 - .003)
        cuts.append((joint, FACE - JOINT_DEPTH))
    cut(wall, cuts)
    wall.data.materials.clear()
    wall.data.materials.append(bpy.data.materials[STONE])
    wall["originalObject"] = SOURCE_WALL
    return wall


def build_grille():
    materials.update({name: bpy.data.materials[name] for name in (METAL, DARK)})
    frame, backing = Geometry("OLD", GRILLE, METAL), Geometry("OLD", BACK, DARK)
    frame.name, backing.name = GRILLE, BACK
    # A narrow rim covers the photo-estimated aperture without protruding into the footway.
    rim, clearance = .017, .001
    outer_w, outer_h = WIDTH - 2 * clearance, HEIGHT - 2 * clearance
    inner_w, inner_h = outer_w - 2 * rim, outer_h - 2 * rim
    for sign in (-1, 1):
        frame.box(world(MIDDLE_X + sign * (outer_w - rim) / 2, FACE - .013, CENTRE_Z),
                  (rim, .023, outer_h), ANGLE)
        frame.box(world(MIDDLE_X, FACE - .013, CENTRE_Z + sign * (outer_h - rim) / 2),
                  (inner_w, .023, rim), ANGLE)
    for index in range(5):
        z = CENTRE_Z + inner_h * ((index + .5) / 5 - .5)
        frame.box(world(MIDDLE_X, FACE - .025, z), (inner_w, .016, .014), ANGLE)
    backing.box(world(MIDDLE_X, FACE - .066, CENTRE_Z), (inner_w + .006, .012, inner_h + .006), ANGLE)
    objects = frame.finish(), backing.finish()
    for obj in objects:
        obj.modifiers.clear()
    return objects


def archive():
    old = bpy.data.objects[SOURCE_WALL]
    old.hide_render = True
    set_layer_hidden(old, True)


def verify_fit():
    def tree(name):
        obj = bpy.data.objects[name]
        mesh = obj.data
        return BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in mesh.vertices],
                                    [tuple(face.vertices) for face in mesh.polygons])

    def depth(mesh, x, z):
        hit, _, _, _ = mesh.ray_cast(world(x, FACE + .20, z), -N, .45)
        return (hit - ORIGIN).dot(N) if hit is not None else None

    wall, baseline = tree(WALL), tree(SOURCE_WALL)
    grille, backing = tree(GRILLE), tree(BACK)
    for x, z, width, height in [*VENTS, (MIDDLE_X, CENTRE_Z, WIDTH, HEIGHT)]:
        for x_factor in (-.4, 0, .4):
            for z_factor in (-.4, 0, .4):
                assert depth(wall, x + width * x_factor, z + height * z_factor) is None
    assert abs(depth(baseline, MIDDLE_X, CENTRE_Z) - FACE) < .0001
    for z in (CENTRE_Z - .065, CENTRE_Z - .033, CENTRE_Z, CENTRE_Z + .033, CENTRE_Z + .065):
        assert abs(depth(grille, MIDDLE_X, z) - (FACE - .017)) < .001
    for z in (CENTRE_Z - .05, CENTRE_Z - .016, CENTRE_Z + .016, CENTRE_Z + .05):
        assert depth(grille, MIDDLE_X, z) is None
        assert abs(depth(backing, MIDDLE_X, z) - (FACE - .060)) < .0001
    joint_samples = [(x, top(x) - COPING_HEIGHT) for x in (-22.8, -21.7, -20.1, -18.55, -16.5)]
    joint_samples += [(x, STREET_Z + .07) for x in PANEL_JOINTS]
    for x, z in joint_samples:
        assert abs(depth(wall, x, z) - (FACE - JOINT_DEPTH)) < .0001
    preserved = [(x, top(x) - .05) for x in (-23.1, -21.75, -20.33, -18.55, -16.0, -13.5)]
    for x, z in preserved:
        assert abs(depth(wall, x, z) - depth(baseline, x, z)) < .0001
    for x, _ in preserved:
        origin = world(x, FACE - .09, 1)
        heights = [mesh.ray_cast(origin, Vector((0, 0, -1)), 1)[0].z for mesh in (wall, baseline)]
        assert all(abs(z - top(x)) < .0001 for z in heights)
    replacement = bpy.data.objects[WALL]
    bm = bmesh.new()
    bm.from_mesh(replacement.data)
    assert all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) > .5
    bm.free()
    assert not bpy.data.objects[ORIGINAL_GRILLES].hide_render
    triangles = sum(len(bpy.data.objects[name].data.loop_triangles) for name in (WALL, GRILLE, BACK))
    assert triangles <= 360, triangles
    return {"visibleGrilles": 3, "clearOpeningSamples": 27, "louvreSamples": 5, "recessSamples": 4,
            "jointSamples": len(joint_samples), "retainedFaceSamples": len(preserved),
            "preservedCopingHeights": len(preserved), "triangles": triangles}


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    assert not COMPONENT.exists()
    added = (restore_wall(bpy.data.collections[COLLECTION]), *build_grille())
    for obj in added:
        obj["destinationCollection"] = COLLECTION
        obj["sourcePhoto"] = PHOTO
    archive()
    update_scene()
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 302, "building": "OLD", "destinationCollection": COLLECTION,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": [obj.name for obj in added], "archivedObjects": [SOURCE_WALL], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in added},
        "newMaterialGraphs": {},
        "reusedMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name]) for name in (STONE, METAL, DARK)},
        "sourceHashes": {PHOTO: sha(ROOT / PHOTO)}, "sourceURLs": [ACCESS_SURVEY],
        "scope": "Restore the middle of three louvred vents, the sloping stone course and five masonry joints on the photographed Old Building ramp wall.",
        "limitations": ["User photograph capture date unknown. Infer grille placement and joint dimensions from the visible proportions.",
                        "Existing ramp, handrail, paving and two outside grilles supply fixed registration. The photograph establishes no measured ventilation or accessible design specifications."],
        "fit": fit,
    })
    print("HOUGHTON302_COMPONENT_SAVED", fit, flush=True)


def render_views(added):
    scene = bpy.data.scenes.new("Houghton ramp wall review")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    for name in PAVING:
        scene.collection.objects.link(bpy.data.objects[name])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("Houghton ramp daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.68, .75, .84, 1)
    sky.inputs["Strength"].default_value = .68
    target = world(-19.5, 1.17, .64)
    optics = bpy.data.cameras.new("Houghton wall camera")
    camera = bpy.data.objects.new(optics.name, optics)
    scene.collection.objects.link(camera)
    camera.location = world(-24.2, 8.4, 2.4)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    optics.type, optics.ortho_scale, scene.camera = "ORTHO", 8.6, camera
    sun = bpy.data.lights.new("Houghton wall sun", "SUN")
    sun.energy, sun.angle = 1.8, .16
    light = bpy.data.objects.new(sun.name, sun)
    light.rotation_euler = (target - world(-26, 7.5, 7)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.resolution_x, scene.render.resolution_y = 1100, 620
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for label in ("before", "after"):
        bpy.data.objects[SOURCE_WALL].hide_render = label == "after"
        for name in added:
            bpy.data.objects[name].hide_render = label == "before"
        path = OUT / f"{label}-houghton-wall.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_source()
    audit = read(OUT / "audit.json")
    assert sha(COMPONENT) == audit["componentSha256"] and sha(ROOT / PHOTO) == audit["sourceHashes"][PHOTO]
    originals = set(bpy.data.objects.keys())
    protected = {name: object_fingerprint(bpy.data.objects[name]) for name in PROTECTED}
    material_names = set(bpy.data.materials.keys())
    names = set(audit["addedObjects"])
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == names
        target.objects = list(audit["addedObjects"])
    for obj in target.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    discard_unused_component_materials(material_names, audit)
    archive()
    update_scene()
    assert set(bpy.data.objects.keys()) == originals | names
    assert set(bpy.data.materials.keys()) == material_names
    for name, checksum in protected.items():
        assert object_fingerprint(bpy.data.objects[name]) == checksum
    for obj in target.objects:
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    assert verify_fit() == audit["fit"]
    views = render_views(audit["addedObjects"])
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-houghton-wall-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
        "protectedApproachObjects": list(protected), "fit": audit["fit"], "views": views,
    })
    print("HOUGHTON302_COMPONENT_REOPENED", flush=True)


if __name__ == "__main__":
    build()

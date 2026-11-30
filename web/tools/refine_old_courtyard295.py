"""Refine the existing Clare Market masonry joints, glazing and wall plaque."""

from collections import defaultdict
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import (
    geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene,
)
from refine_clare_fixtures263 import frame, tree
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sal_entrance293 import face_shape
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v294.blend"
BASE_SHA = "62328d3476c4a3cb2a41bdc396ab834590afe50b1a4f06ead5170cb4f165a7d6"
OUT = NATIVE / "old-courtyard295"
OWNER = "OLD_EXTERIOR"
PREFIX = "OLD295_CLARE_"
WALL = "OLD194_STONE_OLD_CLARE165_retained_facade_stone"
GLASS = "OLD292_CLARE_retained_upper_glazing"
ARCHIVE = (WALL, GLASS)
PLATE_CENTER = (-5.1332, 2.025)
PLATE_SIZE = 0.39
STONE_FACE = .025
MORTAR_RECESS = .014
PANE_OPACITY = .74
LOGO_TEMPLATE = NATIVE / "stage100/plaque-lettering-audit.json"
PHOTOS = (
    "data/collections/old-ssc-2026/clare-market-entrance-survey.jpg",
    "data/collections/public-realm-2026/user-references/reference-04.png",
    "data/collections/public-realm-2026/user-references/reference-08.png",
    "data/collections/old-clare-reference/lse-frith.jpg",
)
ORIGIN, RIGHT, OUTWARD, _ = frame()


def world(x, depth, z):
    return ORIGIN + RIGHT * x + OUTWARD * depth + Vector((0, 0, z))


def local(point):
    delta = point - ORIGIN
    return Vector((delta.dot(RIGHT), delta.dot(OUTWARD), point.z))


class Batch:
    def __init__(self, name, material):
        self.name, self.material = name, material
        self.points, self.faces = [], []

    def solid(self, vertices, faces):
        start = len(self.points)
        self.points.extend(world(*point) for point in vertices)
        self.faces.extend(tuple(start + index for index in face) for face in faces)

    def box(self, low, high):
        points = [(x, d, z) for z in (low[2], high[2]) for d in (low[1], high[1])
                  for x in (low[0], high[0])]
        self.solid(points, ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
                            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

    def finish(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.materials.append(self.material)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.data.collections[OWNER].objects.link(obj)
        return obj


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage294/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def clone(source, role):
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + role
    obj["originalObject"] = source.name
    obj["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[OWNER].objects.link(obj)
    return obj


def parts(obj):
    """Bounds of the original closed ashlar or glass components."""
    mesh = obj.data
    neighbors = defaultdict(list)
    for edge in mesh.edges:
        first, second = edge.vertices
        neighbors[first].append(second)
        neighbors[second].append(first)
    remaining = set(range(len(mesh.vertices)))
    records = []
    while remaining:
        start = min(remaining)
        remaining.remove(start)
        queue = [start]
        members = {start}
        while queue:
            for vertex in neighbors[queue.pop()]:
                if vertex in remaining:
                    remaining.remove(vertex)
                    members.add(vertex)
                    queue.append(vertex)
        assert len(members) == 8
        points = [local(obj.matrix_world @ mesh.vertices[i].co) for i in members]
        low = tuple(round(min(p[i] for p in points), 4) for i in range(3))
        high = tuple(round(max(p[i] for p in points), 4) for i in range(3))
        records.append((low, high, members))
    return sorted(records, key=lambda record: record[:2])


def course_gaps(source):
    piers = defaultdict(list)
    for lo, hi, _ in parts(source):
        if .90 < hi[0] - lo[0] < .94 and .57 < hi[2] - lo[2] < .60:
            piers[lo[0], hi[0]].append((lo[2], hi[2]))
    assert len(piers) == 6 and all(len(courses) == 20 for courses in piers.values())
    gaps = []
    for (left, right), courses in sorted(piers.items()):
        for lower, upper in zip(courses, courses[1:]):
            z0, z1 = lower[1], upper[0]
            assert abs(z1 - z0 - .008) < .0002
            gaps.append((left, right, z0, z1))
    return gaps


def finish(role, color):
    material = bpy.data.materials.new(PREFIX + role)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    surface = material.node_tree.nodes["Principled BSDF"]
    surface.inputs["Base Color"].default_value = material.diffuse_color
    surface.inputs["Roughness"].default_value = .89
    return material


def masonry(stone, mortar):
    original = bpy.data.objects[WALL]
    wall = clone(original, "limestone_ashlar")
    wall.data.materials.clear()
    for material in stone:
        wall.data.materials.append(material)
    blocks = parts(original)
    slot_by_vertex = {}
    for i, (lo, hi, vertices) in enumerate(blocks):
        # A subdued tone per individual block follows the physical stone joints.
        # Long lintels instead use the principal finish of the relief backing.
        slot = (i * 7 + i // 3) % len(stone) if hi[0] - lo[0] < 1.0 else 1
        slot_by_vertex.update((index, slot) for index in vertices)
    for face in wall.data.polygons:
        face.material_index = slot_by_vertex[face.vertices[0]]
    joint = Batch(PREFIX + "recessed_bed_mortar", mortar)
    for left, right, z0, z1 in course_gaps(original):
        # The face remains recessed through the full seam. Tiny overlaps within
        # the existing stones keep the mortar in contact with top and bottom.
        joint.box((left + .001, -.434, z0 - .001),
                  (right - .001, STONE_FACE - MORTAR_RECESS, z1 + .001))
    return wall, joint.finish()


def glazing():
    original = bpy.data.objects[GLASS]
    windows = clone(original, "neutral_ordinary_panes")
    changed = []
    for index, source in enumerate(original.data.materials):
        material = source.copy()
        material.name = PREFIX + ("neutral_face_glazing" if index == 0 else "neutral_shell_glazing")
        color = (.174, .204, .214, PANE_OPACITY)
        material.diffuse_color = color
        surface = material.node_tree.nodes["Principled BSDF"]
        surface.inputs["Base Color"].default_value = color
        surface.inputs["Roughness"].default_value = .21
        surface.inputs["Transmission Weight"].default_value = .37
        surface.inputs["Alpha"].default_value = PANE_OPACITY
        material["webOpacity"] = PANE_OPACITY
        windows.data.materials.append(material)
        changed.append(material)
    for face in windows.data.polygons:
        coords = [local(windows.matrix_world @ windows.data.vertices[i].co) for i in face.vertices]
        # Retain v292's recessed narrow transom directly above the doors.
        if max(p.y for p in coords) > -.4:
            face.material_index += len(changed)
    return windows, changed


def plaque():
    x, z = PLATE_CENTER
    half = PLATE_SIZE / 2
    red = bpy.data.objects["OLD_V97_LSE_entrance_signs"].data.materials[0]
    plate = Batch(PREFIX + "red_wall_plaque", red)
    plate.box((x - half, STONE_FACE - .001, z - half),
              (x + half, STONE_FACE + .019, z + half))
    source = bpy.data.objects["OLD_V100_vector_logo"]
    guide = read(LOGO_TEMPLATE)["plaques"][0]
    assert source.name == guide["copy"]
    horizontal, normal = Vector(guide["horizontal"]), Vector(guide["normal"])
    template = [(p.dot(horizontal), p.dot(normal), p.z)
                for p in (source.matrix_world @ v.co for v in source.data.vertices)]
    low = [min(p[i] for p in template) for i in range(3)]
    high = [max(p[i] for p in template) for i in range(3)]
    fitted = []
    for point in template:
        u, d, v = ((point[i] - low[i]) / (high[i] - low[i]) for i in range(3))
        fitted.append((x + (u - .5) * PLATE_SIZE * .626,
                       STONE_FACE + .0192 + d * .002,
                       z + (v - .5) * PLATE_SIZE * .616))
    letters = Batch(PREFIX + "white_vector_letters", source.data.materials[0])
    letters.solid(fitted, [tuple(face.vertices) for face in source.data.polygons])
    return plate.finish(), letters.finish()


def same_mesh(before, after):
    first, second = before.data, after.data
    assert len(first.vertices) == len(second.vertices) and len(first.polygons) == len(second.polygons)
    for original, replacement in zip(first.polygons, second.polygons):
        assert face_shape(first, original)[1] == face_shape(second, replacement)[1]


def verify_fit():
    update_scene()
    objs = bpy.data.objects
    wall = objs[PREFIX + "limestone_ashlar"]
    panes = objs[PREFIX + "neutral_ordinary_panes"]
    same_mesh(objs[WALL], wall)
    same_mesh(objs[GLASS], panes)
    direction = -OUTWARD
    original_support, support = tree(objs[WALL]), tree(wall)
    mortar = tree(objs[PREFIX + "recessed_bed_mortar"])
    closed, unchanged = 0, 0
    for left, right, z0, z1 in course_gaps(objs[WALL]):
        for fraction in (.20, .50, .80):
            x = left + fraction * (right - left)
            gap = world(x, .5, (z0 + z1) / 2)
            prior = original_support.ray_cast(gap, direction, .90)[0]
            current = mortar.ray_cast(gap, direction, .90)[0]
            assert prior is None and current is not None
            assert abs(local(current).y - (STONE_FACE - MORTAR_RECESS)) < .00003
            stone = world(x, .5, z0 - .10)
            previous = original_support.ray_cast(stone, direction, .90)[0]
            retained = support.ray_cast(stone, direction, .90)[0]
            assert previous is not None and retained is not None
            assert (previous - retained).length < .00003
            closed += 1
            unchanged += 1

    pane_tree = tree(panes)
    plate_tree = tree(objs[PREFIX + "red_wall_plaque"])
    glass_checks, unchanged_transom = 0, 0
    for lo, hi, member_ids in parts(panes):
        slots = {face.material_index for face in panes.data.polygons
                 if face.vertices[0] in member_ids}
        ordinary = hi[1] > -.4
        opacities = {panes.data.materials[index]["webOpacity"] for index in slots}
        assert opacities == ({PANE_OPACITY} if ordinary else {.82})
        for fraction in (.20, .50, .80):
            for height in (.38, .70):
                x = lo[0] + fraction * (hi[0] - lo[0])
                z = lo[2] + height * (hi[2] - lo[2])
                start = world(x, .55, z)
                hit = pane_tree.ray_cast(start, direction, 1.5)[0]
                assert hit is not None and abs(local(hit).y - hi[1]) < .00007
                assert all(surface.ray_cast(start, direction, (.55 - hi[1]) - .001)[0] is None
                           for surface in (support, mortar, plate_tree))
                if ordinary:
                    glass_checks += 1
                else:
                    unchanged_transom += 1

    plate_checks = 0
    for u in (-.16, 0, .16):
        for v in (-.16, 0, .16):
            start = world(PLATE_CENTER[0] + u, .65, PLATE_CENTER[1] + v)
            face = plate_tree.ray_cast(start, direction, 1)[0]
            host = support.ray_cast(start, direction, 1)[0]
            assert face is not None and host is not None
            assert abs((face - host).length - .019) < .00003
            plate_checks += 1
    return {"pierBedJoints": 114, "recessMetres": MORTAR_RECESS, "mortarClosureSamples": closed,
            "retainedStoneSamples": unchanged, "ordinaryPaneSamples": glass_checks,
            "unchangedPortalTransomSamples": unchanged_transom, "plaqueMasonrySupportSamples": plate_checks,
            "ordinaryPaneWebOpacity": PANE_OPACITY, "newTextures": 0}


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    before = {o.name: object_fingerprint(o) for o in bpy.data.collections[OWNER].all_objects}
    stone = [finish(f"limestone_tone_{index}", color) for index, color in enumerate(
        ((.607, .574, .508), (.640, .607, .543), (.663, .630, .562)))]
    mortar = finish("recessed_lime_mortar", (.48, .455, .400))
    windows, glass_materials = glazing()
    owned = [*masonry(stone, mortar), windows, *plaque()]
    new_materials = [*stone, mortar, *glass_materials]
    for name in ARCHIVE:
        original = bpy.data.objects[name]
        assert not original.hide_render
        original.hide_render = True
        set_layer_hidden(original, True)
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in before.items())
    bpy.data.libraries.write(str(component), set(owned), fake_user=True, compress=True)
    for o in owned:
        o.data.calc_loop_triangles()
    write(OUT / "audit.json", {
        "version": 295, "building": "OLD", "baselineSha256": BASE_SHA,
        "destinationCollection": OWNER, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedObjects": [o.name for o in owned],
        "addedFingerprints": {o.name: object_fingerprint(o) for o in owned},
        "replacementMaterialBindings": {o.name: [m.name for m in o.data.materials] for o in owned},
        "webGeometrySources": {o.name: o["webGeometrySource"] for o in owned if o.get("webGeometrySource")},
        "newMaterialGraphs": {m.name: material_fingerprint(m) for m in new_materials},
        "sourceHashes": {path: sha(ROOT / path) for path in (*PHOTOS, str(LOGO_TEMPLATE.relative_to(ROOT)),
                                                             "web/public/logo-lse.svg")},
        "sourceUrls": [
            "https://www.accessable.co.uk/london-school-of-economics/access-guides/student-services-centre-london",
            "https://www.lse.ac.uk/Events/arts-and-music/art-on-campus/art-on-campus",
            "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/development-projects/Old-Building-Food-Hall-and-Level-4-Refurbishment",
        ],
        "fit": fit, "triangleCount": sum(len(o.data.loop_triangles) for o in owned),
        "scope": "Replace broad color mottling with subdued limestone block tones; close six piers' open bed joints with recessed lime mortar, reuse the LSE vector mark for the missing surveyed wall plaque, and neutralize nine existing glass shells.",
        "limitations": "Physical block geometry, the five Frith reliefs, blue frames, planter, steps and two doors retain their accepted registration. Plaque size, mortar recess and color/glass settings are photo estimates. No proposed refurbishment or added interior.",
    })
    print("OLD295_CLARE_SAVED", fit, flush=True)


def review():
    open_source()
    report = read(OUT / "audit.json")
    component = ROOT / report["componentPath"]
    assert sha(component) == report["componentSha256"]
    collection = bpy.data.collections[OWNER]
    protected = {o.name: object_fingerprint(o) for o in collection.all_objects}
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    sun = next(o for o in scene.collection.objects if o.type == "LIGHT")
    direction = -RIGHT - .55 * OUTWARD + Vector((0, 0, -1.2))
    sun.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = 920, 690
    views = {}

    def render(phase):
        for name, target, camera, scale in (
            ("courtyard", (-.6, .20, 5.05), (-4.8, 20, 7.0), 19.5),
            ("stone-plaque", (-4.95, .04, 3.52), (-7.9, 9.2, 3.95), 8.7),
        ):
            view = scene.camera
            view.location = world(*camera)
            view.rotation_euler = (world(*target) - view.location).to_track_quat("-Z", "Y").to_euler()
            view.data.ortho_scale = scale
            path = OUT / f"{phase}-{name}.png"
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    with bpy.data.libraries.load(str(component)) as (available, selected):
        assert set(report["addedObjects"]) <= set(available.objects)
        selected.objects = report["addedObjects"]
    for obj in selected.objects:
        for index, name in enumerate(report["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        collection.objects.link(obj)
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name], True)
    fit = verify_fit()
    assert fit == report["fit"]
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in protected.items())
    assert all(object_fingerprint(o) == report["addedFingerprints"][o.name] for o in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name, digest in report["newMaterialGraphs"].items())
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-old-clare-facade-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": report["componentSha256"],
        "fit": fit, "views": views, "retainedExteriorOriginalsChecked": len(protected),
    })


if __name__ == "__main__":
    build()

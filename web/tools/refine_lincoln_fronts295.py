"""Refine the photographed 51L corner entrance head and ground-course finish."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import (
    geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene,
)
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v294.blend"
BASE_SHA = "62328d3476c4a3cb2a41bdc396ab834590afe50b1a4f06ead5170cb4f165a7d6"
OUT = NATIVE / "lincoln-fronts295"
SITE = NATIVE / "site_geometry.json"
OWNER = "51L_EXTERIOR"
PREFIX = "51L295_"
STONE_HEAD = "51L_D5_round96_D5_corner57_stone"
SCROLLS = "51L_D5_round96_V20_EXT_pediment_scroll_pale"
PILASTERS = "51L_D5_round96_V20_EXT_portal_capital_pale"
THRESHOLD = "51L_D5_round96_V20_EXT_stone_threshold_stone"
DOOR_GLASS = "51L204_GLASS181_51L_NEXT_EXTERIOR148_retained_51L_D5_round96_V20_EXT_door_glazed_panel_glass"
YARD = "SITE216_Expanded_flat_map_datum"
SARDINIA_PIERS = "51L_D5_threebay92_retained_V20_EXT_solid_opening_piers_pale"
SARDINIA_BASE = "51L_D5_threebay92_retained_V20_EXT_window_base_pale"
LINCOLN_COURSES = "51L_NEXT_OBLIQUE_ashlar_courses"
ARCHIVE = (STONE_HEAD, SCROLLS, SARDINIA_PIERS, SARDINIA_BASE, LINCOLN_COURSES)
UP = Vector((0, 0, 1))
SOURCE_PHOTOS = (
    ("data/建筑图片/51L_51 Lincoln_s Inn Fields/01_建筑实拍/exteriors_lse_estate_015.jpg",
     "138df01636cc35098af46a5b2b468bce7c65f61e23a74dfc028b58d1d3308f72",
     "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/lse-estate"),
    ("data/collections/lincolns-frontage-review/51l-gsos-2025.jpg",
     "0619940f9fb3f241108f346ee6f771dbdf45d7d8400de27133c83ef041c82217",
     "https://www.lse.ac.uk/global-school-of-sustainability/news/2025/first-recipients-Global-Sustainability-Research-Fund"),
)
ring = next(part["rings"][0] for part in read(SITE)["buildings"] if part["code"] == "51L")
start, end = (Vector((*point, 0)) for point in ring[2:4])
ORIGIN = (start + end) / 2
RIGHT = (end - start).normalized()
OUTWARD = UP.cross(RIGHT)


def world(x, depth, z):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * z


def local(point):
    shift = point - ORIGIN
    return shift.dot(RIGHT), shift.dot(OUTWARD), point.z


def mesh_object(role, vertices, faces, material):
    mesh = bpy.data.meshes.new(PREFIX + role)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.data.collections[OWNER].objects.link(obj)
    return obj


class Stonework:
    """Assemble closed architectural sections with a single material batch."""

    def __init__(self):
        self.vertices = []
        self.faces = []

    def loft(self, rings):
        width = len(rings[0])
        count = len(rings)
        start_index = len(self.vertices)
        self.vertices.extend(world(*point) for ring in rings for point in ring)
        self.faces.append(tuple(start_index + i for i in reversed(range(width))))
        for level in range(count - 1):
            base = start_index + level * width
            for i in range(width):
                a, b = base + i, base + (i + 1) % width
                self.faces.append((a, b, b + width, a + width))
        self.faces.append(tuple(start_index + (count - 1) * width + i for i in range(width)))

    def prism(self, outline, back, front):
        self.loft([[(x, depth, z) for x, z in outline] for depth in (back, front)])

    def cornice(self, half, rise, spring, profile):
        radius = (half ** 2 + rise ** 2) / (2 * rise)
        angle = math.asin(half / radius)
        center_z = spring + rise - radius
        self.loft([
            [((radius + offset) * math.sin(theta), depth,
              center_z + (radius + offset) * math.cos(theta)) for offset, depth in profile]
            for theta in (-angle + 2 * angle * i / 20 for i in range(21))
        ])

    def object(self, role, material):
        return mesh_object(role, self.vertices, self.faces, material)


def replacement(source_name, role):
    source = bpy.data.objects[source_name]
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + role
    obj["originalObject"] = source_name
    obj["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[OWNER].objects.link(obj)
    return obj


def upper_window_only():
    obj = replacement(STONE_HEAD, "retained_first_storey_window_stone")
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    selected = {v for v in bm.verts if (obj.matrix_world @ v.co).z < 4.10}
    assert len(selected) == 342, len(selected)
    assert all((obj.matrix_world @ v.co).z > 3.01 for v in selected)
    assert all(len(set(f.verts) & selected) in (0, len(f.verts)) for f in bm.faces)
    bmesh.ops.delete(bm, geom=list(selected), context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def new_portal():
    stone = bpy.data.materials["51L_V57_stone"]
    edge = bpy.data.materials["EXT20_pale"]
    head = Stonework()
    # A recessed stone bed joins the cap to the two carved shoulders.
    head.prism([(-1.20, 3.080), (1.20, 3.080), (.662, 3.572), (.72, 3.640),
                (-.72, 3.640), (-.662, 3.572)], .30, .588)
    head.prism([(-1.32, 3.002), (1.32, 3.002), (1.32, 3.098), (-1.32, 3.098)], .36, .783)
    bead = ((-.028, .699), (-.025, .777), (.010, .795), (.036, .766), (.025, .688))
    for side in (-1, 1):
        # The rising stone shoulders run from the pilaster to each volute.
        shoulder = ((.28, 3.095), (1.25, 3.095), (1.40, 3.148),
                    (1.29, 3.191), (1.10, 3.287), (.89, 3.482),
                    (.73, 3.593), (.56, 3.545))
        head.prism([(side * x, z) for x, z in shoulder], .285, .705)
        head.loft([
            [(side * x, d, z + offset) for offset, d in bead]
            for x, z in ((1.38, 3.145), (1.23, 3.205), (1.02, 3.322),
                         (.82, 3.507), (.66, 3.584))
        ])
    # Broad dropped key reaches the lintel. The near face tapers toward the door.
    head.loft([
        [(-.162, .397, 3.027), (.162, .397, 3.027), (.151, .795, 3.027), (-.151, .795, 3.027)],
        [(-.245, .393, 3.635), (.245, .393, 3.635), (.225, .869, 3.635), (-.225, .869, 3.635)],
    ])
    cap = Stonework()
    half, rise, spring = .807, .402, 3.681
    rad = (half ** 2 + rise ** 2) / (2 * rise)
    center = spring + rise - rad
    arc = [(x, center + math.sqrt(rad ** 2 - x ** 2))
           for x in (half - i * 2 * half / 20 for i in range(21))]
    cap.prism([(-half, 3.625), (half, 3.625)] + arc, .39, .697)
    cap.cornice(half, rise, spring, ((-.040, .59), (-.034, .718), (-.002, .762),
         (.022, .762), (.033, .810), (.067, .810), (.076, .774), (.070, .595)))
    scrolls = Stonework()
    for side in (-1, 1):
        scrolls.loft([
            [(side * (.674 + radius * math.cos(t)), d, 3.552 + radius * math.sin(t))
             for t in (2 * math.pi * i / 18 for i in range(18))]
            for radius, d in ((.123, .687), (.143, .739), (.145, .771),
                              (.120, .819), (.098, .825))
        ])
        # A shallow relief curl casts a soft shadow on the scroll face.
        curl = []
        for i in range(25):
            t = i * math.pi / 16
            radius = .095 - i * .0032
            x = side * (.675 + radius * math.sin(t))
            z = 3.55 + radius * math.cos(t)
            nx, nz = side * math.sin(t) * .008, math.cos(t) * .008
            curl.append([(x - nx, .818, z - nz), (x + nx, .818, z + nz),
                         (x + nx, .838, z + nz), (x - nx, .838, z - nz)])
        scrolls.loft(curl)
    return [head.object("broken_pediment_and_drop_key", stone),
            cap.object("stepped_segmental_cap", edge),
            scrolls.object("paired_scroll_ends", stone)]


def dark_finish():
    material = bpy.data.materials.new(PREFIX + "dark_stone_plinth")
    material.use_nodes = True
    material.diffuse_color = (.056, .052, .062, 1)
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = .76
    return material


def retained_plinth(source, role, limit, finish, split=False):
    obj = replacement(source, role)
    slot = len(obj.data.materials)
    obj.data.materials.append(finish)
    if split:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        inverse = obj.matrix_world.inverted()
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                              dist=1e-6, plane_co=inverse @ Vector((0, 0, limit)),
                              plane_no=obj.matrix_world.to_3x3().transposed() @ UP)
        bm.to_mesh(obj.data)
        bm.free()
    for f in obj.data.polygons:
        if max((obj.matrix_world @ obj.data.vertices[i].co).z for i in f.vertices) <= limit + 1e-6:
            f.material_index = slot
    assert any(f.material_index == slot for f in obj.data.polygons)
    obj.data.update()
    return obj


def mesh_tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                [tuple(f.vertices) for f in obj.data.polygons])


def verify_fit():
    def obj(role):
        return bpy.data.objects[PREFIX + role]

    def cast(tree, x, depth, z, direction=-OUTWARD, distance=2):
        return tree.ray_cast(world(x, depth, z), direction, distance)[0]

    head, cap, scrolls = (obj(role) for role in
        ("broken_pediment_and_drop_key", "stepped_segmental_cap", "paired_scroll_ends"))
    head_tree, cap_tree, scroll_tree = (mesh_tree(ob) for ob in (head, cap, scrolls))
    for x in (-.11, 0, .11):
        for z in (3.05, 3.30, 3.59):
            hit = cast(head_tree, x, 1.28, z)
            assert hit is not None and local(hit)[1] > .79
    for x in (-.68, 0, .68):
        assert cast(cap_tree, x, 1.28, 3.71) is not None
    for x in (-.674, .674):
        assert cast(scroll_tree, x, 1.28, 3.552) is not None
    for x in (-.39, .39):
        reveal = cast(head_tree, x, 1.28, 3.46)
        assert reveal is not None and abs(local(reveal)[1] - .588) < .00002
    assert cast(cap_tree, 0, 1.28, 4.14) is not None
    max_height = max(v.co.z for v in cap.data.vertices)
    upper = obj("retained_first_storey_window_stone")
    old_upper = bpy.data.objects[STONE_HEAD]
    original = [(old_upper.matrix_world @ v.co)[:] for v in old_upper.data.vertices
                if (old_upper.matrix_world @ v.co).z >= 4.10]
    assert [tuple(upper.matrix_world @ v.co) for v in upper.data.vertices] == original
    assert max_height < min(v[2] for v in original)
    capitals = mesh_tree(bpy.data.objects[PILASTERS])
    for x in (-.91, .93):
        below = cast(capitals, x, .48, 3.22, -UP, .3)
        beam = cast(head_tree, x, .48, 3.22, -UP, .3)
        assert below is not None and beam is not None and .05 < beam.z - below.z < .11
    glass = mesh_tree(bpy.data.objects[DOOR_GLASS])
    for x in (-.49, -.33, -.20, .20, .33, .49):
        for z in (1.48, 1.83, 2.22, 2.41):
            pane = cast(glass, x, 1.30, z)
            assert pane is not None and abs(local(pane)[1] - .42496) < .00002
            assert all(cast(t, x, 1.30, z) is None for t in (head_tree, cap_tree, scroll_tree))
    plinth_faces = {}
    for role, height in (("sardinia_piers_plinth", .34), ("sardinia_window_plinth", .34),
                         ("lincoln_first_ashlar_course", .428)):
        ob = obj(role)
        original_object = bpy.data.objects[ob["originalObject"]]
        source_tree = mesh_tree(original_object)
        result_tree = mesh_tree(ob)
        dark = [f for f in ob.data.polygons if ob.data.materials[f.material_index].name ==
                PREFIX + "dark_stone_plinth"]
        assert dark and max((ob.matrix_world @ f.center).z for f in dark) <= height + .00001
        # Test the first surface at every outward-facing low panel. A colour
        # reassignment must not extrude stone into the pavement or arch window.
        samples = 0
        for f in dark:
            n = (ob.matrix_world.to_3x3() @ f.normal).normalized()
            if abs(n.z) > .15:
                continue
            p = ob.matrix_world @ f.center + n * .025
            before = source_tree.ray_cast(p, -n, .05)[0]
            after = result_tree.ray_cast(p, -n, .05)[0]
            assert before is not None and after is not None and (before - after).length < .00005
            samples += 1
        assert samples > 0
        plinth_faces[role] = {"unchangedSurfaceProbes": samples, "darkFaces": len(dark)}
    threshold = mesh_tree(bpy.data.objects[THRESHOLD])
    ground = mesh_tree(bpy.data.objects[YARD])
    for x in (-.55, 0, .55):
        stone = cast(threshold, x, .68, 2.2, -UP, 2.5)
        pavement = cast(ground, x, 1.12, 2.2, -UP, 2.5)
        assert stone is not None and pavement is not None and abs(stone.z - .15) < .00004
        assert stone.z > pavement.z
    return {"keyAndCapProfiles": 15, "recessedStoneBedChecks": 2,
            "pedimentClearOfUpperWindowStone": True,
            "doorGlassFirstSurfaceProbes": 24, "pavementAndThresholdProbes": 6,
            "originalThresholdTopM": .15, "capCrownM": round(max_height, 4),
            "plinthSurfaceProbes": plinth_faces, "newTextures": 0}


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage294/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)


def build():
    open_source()
    component = OUT / "component.blend"
    OUT.mkdir(parents=True, exist_ok=True)
    assert not component.exists()
    sources = {path: digest for path, digest, _ in SOURCE_PHOTOS}
    assert all(sha(ROOT / name) == digest for name, digest in sources.items())
    collection = bpy.data.collections[OWNER]
    preserved = {o.name: object_fingerprint(o) for o in collection.all_objects}
    finish = dark_finish()
    owned = [upper_window_only(), *new_portal(),
             retained_plinth(SARDINIA_PIERS, "sardinia_piers_plinth", .34, finish, split=True),
             retained_plinth(SARDINIA_BASE, "sardinia_window_plinth", .34, finish),
             retained_plinth(LINCOLN_COURSES, "lincoln_first_ashlar_course", .428, finish)]
    archive()
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == key for name, key in preserved.items())
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(owned), fake_user=True, compress=True)
    for ob in owned:
        ob.data.calc_loop_triangles()
    bindings = {ob.name: [mat.name for mat in ob.data.materials] for ob in owned}
    write(OUT / "audit.json", {"version": 295, "building": "51L", "baselineSha256": BASE_SHA,
        "destinationCollection": OWNER, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedObjects": [ob.name for ob in owned],
        "addedFingerprints": {ob.name: object_fingerprint(ob) for ob in owned},
        "replacementMaterialBindings": bindings,
        "webGeometrySources": {ob.name: ob["webGeometrySource"] for ob in owned if ob.get("originalObject")},
        "newMaterialGraphs": {finish.name: material_fingerprint(finish)},
        "sourceHashes": {**sources, str(SITE.relative_to(ROOT)): sha(SITE)},
        "sourceUrls": [url for _, _, url in SOURCE_PHOTOS],
        "triangleCount": sum(len(ob.data.loop_triangles) for ob in owned),
        "fit": fit, "scope": "51L curved corner portal: stepped segmental cap, broken raking shoulders, paired scrollwork, tapered central key and dark street plinth.",
        "limitations": "The LSE Estate and 2025 GSoS photographs have unknown capture dates. Surviving door and sash set the registration. Relief dimensions and paint/stone values are photographic estimates. Dark base follows retained wall courses; material species and unseen interiors are unconfirmed."})
    print("51L295_SAVED", fit, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    collection = bpy.data.collections[OWNER]
    before = {o.name: object_fingerprint(o) for o in collection.all_objects}
    original_materials = set(bpy.data.materials.keys())
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    scene.collection.objects.link(bpy.data.objects[YARD])
    target = world(0, .44, 2.3)
    scene.camera.location = world(-1.6, 10.8, 3.65)
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = 7.8
    scene.render.resolution_x, scene.render.resolution_y = 1040, 780
    sun = next(ob for ob in scene.collection.objects if ob.type == "LIGHT")
    sun.rotation_euler = (target - world(-2.1, 4.8, 6.7)).to_track_quat("-Z", "Y").to_euler()
    views = {}

    def render(label):
        path = OUT / f"{label}-entrance.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    with bpy.data.libraries.load(str(component)) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for ob in selected.objects:
        for slot, name in enumerate(audit["replacementMaterialBindings"][ob.name]):
            ob.data.materials[slot] = bpy.data.materials[name]
        collection.objects.link(ob)
    archive()
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == key for name, key in before.items())
    assert all(object_fingerprint(ob) == audit["addedFingerprints"][ob.name] for ob in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == key
               for name, key in audit["newMaterialGraphs"].items())
    for material in list(bpy.data.materials):
        if material.name not in original_materials and material.name not in audit["newMaterialGraphs"] and not material.users:
            bpy.data.materials.remove(material)
    assert set(bpy.data.materials.keys()) - original_materials == set(audit["newMaterialGraphs"])
    fit = verify_fit()
    assert fit == audit["fit"]
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json",
          {"status": "passed-51l-corner-entrance-fresh-reopen", "freshBlenderProcess": True,
           "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
           "fit": fit, "views": views, "retainedExteriorOriginalsChecked": len(before)})


if __name__ == "__main__":
    build()

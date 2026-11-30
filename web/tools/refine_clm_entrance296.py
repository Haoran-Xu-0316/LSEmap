"""Open the surveyed Clement House west portal and model its visible vestibule."""

from collections import Counter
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
from refine_clare_fixtures263 import tree
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v295.blend"
BASE_SHA = "44e2f63071e215ba1db938c66a3cedb436d278fddd70c8f3ca8872d304d84c06"
OUT = NATIVE / "clm-aldwych-entrance296"
SOURCE_DIR = ROOT / "data/collections/clm-aldwych-entrance296"
OWNER = "CLM_EXTERIOR"
PREFIX = "CLM296_"
SURVEY = "https://www.accessable.co.uk/london-school-of-economics/access-guides/clement-house"
ESTATE = "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate"
PHOTO_RECORDS = {
    "outside.jpg": "2a7d2d3c-4a54-b848-9c88-76e58cd94dea",
    "vestibule.jpg": "3769059f-7e2b-2249-90ee-d85fb1d3559b",
    "inside.jpg": "2c9b0afd-27c7-fa4f-8203-b323f65b2605",
}
# Registration follows the existing west pair, on the westernmost Aldwych facet.
ORIGIN = Vector((101.5576, -148.9347, 0))
RIGHT = Vector((.8998045, -.4362931, 0)).normalized()
OUTWARD = Vector((RIGHT.y, -RIGHT.x, 0))
UP = Vector((0, 0, 1))
GRADE = "SITE216_Expanded_flat_map_datum"
TIMBER = "CLM196_FINISH_CLM_D3_door_timber"
RECESS = "CLM_D3_door_deep_recess"
HANDLES = "CLM_D3_door_pull_handles"
LEAVES = "CLM196_FINISH_CLM_D3_timber_door_leaves"
PANELS = "CLM196_FINISH_CLM_D3_raised_door_panels"
STILES = "CLM196_FINISH_CLM_D3_door_panel_stiles"
THRESHOLD = "CLM196_FINISH_CLM_D3_door_threshold"
REPLACEMENTS = (
    (RECESS, "retained_other_door_recesses", 1, False),
    (HANDLES, "retained_other_door_pulls", 2, False),
    (LEAVES, "open_west_oak_door_leaves", 2, True),
    (PANELS, "open_west_raised_door_panels", 8, True),
    (STILES, "open_west_door_panel_stiles", 16, True),
    (THRESHOLD, "retained_other_door_thresholds", 1, False),
)
ARCHIVE = tuple(source for source, _, _, _ in REPLACEMENTS)
# First row matches accepted ground. The level landing starts at the glazing.
APRON = ((1.50, 1.075, -.0495), (.385, .849, .0219), (-.18, .849, .058))
RAMP = (APRON[-1], (-.46, 1.074, .0662), (-2.70, 1.074, .132))
LANDING = (RAMP[-1], (-4.35, 1.074, .132))
HINGE_X, HINGE_IN, HINGE_OUT = .814, .014, .388
DOOR_PLANE = -2.83
PANE_PLANE = DOOR_PLANE + .004
FRAME_HALF_OPENING = .725
GLAZING_ALPHA = .32
CHEEK_FRONT = .181


def world(x, depth, z):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * z


def local(point):
    delta = point - ORIGIN
    return delta.dot(RIGHT), delta.dot(OUTWARD), point.z


class Batch:
    """Merge closed profiles or clear planes by their physical finish."""

    def __init__(self):
        self.vertices = []
        self.faces = []

    def solid(self, vertices, faces):
        offset = len(self.vertices)
        self.vertices.extend(world(*point) for point in vertices)
        self.faces.extend(tuple(offset + index for index in face) for face in faces)

    def strip(self, stations, low):
        rings = [[(-width, depth, low), (width, depth, low),
                  (width, depth, high), (-width, depth, high)]
                 for depth, width, high in stations]
        faces = [tuple(reversed(range(4)))]
        for index in range(len(rings) - 1):
            offset = 4 * index
            for side in range(4):
                a, b = offset + side, offset + (side + 1) % 4
                faces.append((a, b, b + 4, a + 4))
        faces.append(tuple(range(4 * (len(rings) - 1), 4 * len(rings))))
        self.solid([point for ring in rings for point in ring], faces)

    def box(self, low, high):
        x0, d0, z0 = low
        x1, d1, z1 = high
        assert x1 > x0 and d1 > d0 and z1 > z0
        points = ((x0, d0, z0), (x1, d0, z0), (x1, d0, z1), (x0, d0, z1),
                  (x0, d1, z0), (x1, d1, z0), (x1, d1, z1), (x0, d1, z1))
        self.solid(points, ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                            (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))

    def pane(self, x0, x1, bottom, top):
        self.solid(((x0, PANE_PLANE, bottom), (x1, PANE_PLANE, bottom),
                    (x1, PANE_PLANE, top), (x0, PANE_PLANE, top)), ((0, 1, 2, 3),))

    def finish(self, role, material, closed=True):
        mesh = bpy.data.meshes.new(PREFIX + role)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(material)
        if closed:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            bm.to_mesh(mesh)
            bm.free()
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.data.collections[OWNER].objects.link(obj)
        return obj


def finish(role, color, roughness, metal=0, opacity=None):
    material = bpy.data.materials.new(PREFIX + role)
    material.use_nodes = True
    material.diffuse_color = (*color, 1)
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if opacity is not None:
        material["webOpacity"] = opacity
        shader.inputs["Transmission Weight"].default_value = .83
        shader.inputs["Alpha"].default_value = opacity
        shader.inputs["IOR"].default_value = 1.47
        material.surface_render_method = "DITHERED"
    return material


def selected_vertices(obj, expected_islands, span):
    """Select intact islands inside the registered west doorway only."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    x_limit, d_low, d_high, z_high = span
    seen = set()
    selected = set()
    islands = 0
    for seed in bm.verts:
        if seed.index in seen:
            continue
        queue = [seed]
        seen.add(seed.index)
        component = [seed]
        while queue:
            vert = queue.pop()
            for edge in vert.link_edges:
                other = edge.other_vert(vert)
                if other.index not in seen:
                    queue.append(other)
                    component.append(other)
                    seen.add(other.index)
        coords = [local(obj.matrix_world @ vert.co) for vert in component]
        if all(abs(x) < x_limit and d_low < depth < d_high and -.04 < z < z_high
               for x, depth, z in coords):
            selected.update(vert.index for vert in component)
            islands += 1
    bm.free()
    assert islands == expected_islands, (obj.name, islands, expected_islands)
    assert selected and len(selected) < len(obj.data.vertices)
    return selected


def portal_vertices(obj, expected):
    return selected_vertices(obj, expected, (1.13, -.26, .72, 3.20))


def door_swing(co):
    x, depth, z = local(co)
    side = -1 if x < 0 else 1
    return world(side * HINGE_X + side * (depth - HINGE_IN),
                 HINGE_OUT - side * (x - side * HINGE_X),
                 3.12 + (z - 3.12) * (3.12 - .047) / 3.0)


def retained_surfaces(obj, ignored=()):
    records = Counter()
    layers = list(obj.data.uv_layers)
    for face in obj.data.polygons:
        count = sum(index in ignored for index in face.vertices)
        assert count in (0, len(face.vertices))
        if count:
            continue
        corners = [(tuple(obj.data.vertices[obj.data.loops[i].vertex_index].co),
                    tuple(tuple(layer.data[i].uv) for layer in layers)) for i in face.loop_indices]
        start = min(range(len(corners)), key=corners.__getitem__)
        records[(face.material_index, tuple(corners[start:] + corners[:start]))] += 1
    return records


def replace_portal_object(source_name, role, expected, rotate):
    source = bpy.data.objects[source_name]
    selected = portal_vertices(source, expected)
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + role
    obj["originalObject"] = source_name
    obj["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[OWNER].objects.link(obj)
    if rotate:
        inverse = obj.matrix_world.inverted()
        for i in selected:
            obj.data.vertices[i].co = inverse @ door_swing(obj.matrix_world @ source.data.vertices[i].co)
    else:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[i] for i in sorted(selected)], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
    obj.data.update()
    return obj


def build_forecourt(materials):
    stone, ramp, landing, mats = (Batch() for _ in range(4))
    stone.strip(APRON, -.092)
    ramp.strip(RAMP, .022)
    landing.strip(LANDING, .085)
    # Two inset charcoal mat zones rest on the established shallow slope.
    for left, right in ((-.62, -.012), (.012, .62)):
        stations = [(-.55, ramp_height(-.55)), (-1.77, ramp_height(-1.77))]
        rings = [[(left, depth, z - .004), (right, depth, z - .004),
                  (right, depth, z + .007), (left, depth, z + .007)] for depth, z in stations]
        mats.solid([point for ring in rings for point in ring],
                   ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                    (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))
    return [
        stone.finish("west_sloped_stone_sill", materials["stone"]),
        ramp.finish("short_ramp", materials["ramp"]),
        landing.finish("pale_entrance_landing", materials["lining"]),
        mats.finish("split_entrance_mats", materials["mat"]),
    ]


def ramp_height(depth):
    stations = APRON + RAMP[1:] + LANDING[1:]
    for (start, _, low), (end, _, high) in zip(stations, stations[1:]):
        if end <= depth <= start:
            return low + (high - low) * (start - depth) / (start - end)
    raise ValueError(depth)


def build_entrance(materials):
    lining, oak, glass, aluminium, sensor, backdrop = (Batch() for _ in range(6))
    # Bound the model to the shallow, photograph-visible entrance passage.
    for side in (-1, 1):
        left, right = sorted((side * 1.074, side * 1.15))
        lining.box((left, -4.34, .035), (right, -.46, 2.96))
        oak.box((left - .009, -4.34, .134), (right + .009, -.55, .225))
        jamb_left, jamb_right = sorted((side * .85, side * 1.13))
        lining.box((jamb_left, -.46, .039), (jamb_right, -.049, 3.135))
        # A narrow dark jamb meets the retained stone and carries the open leaf.
        inside, outside = sorted((side * .771, side * .855))
        oak.box((inside, .306, .05), (outside, .392, 3.128))
        hinge_left, hinge_right = sorted((side * .794, side * .858))
        for z in (.33, 1.56, 2.89):
            aluminium.box((hinge_left, .377, z - .038), (hinge_right, .417, z + .038))
        # Silver pull brackets on the faces visible within the portal.
        pull_left, pull_right = sorted((side * .729, side * .769))
        for z in (1.10, 1.31):
            aluminium.box((pull_left, 1.073, z - .008), (pull_right, 1.093, z + .008))
        bar_left, bar_right = sorted((side * .722, side * .738))
        aluminium.box((bar_left, 1.074, 1.103), (bar_right, 1.092, 1.308))
    lining.box((-.85, -.46, 3.02), (.85, .321, 3.172))
    lining.box((-1.085, -4.35, 2.94), (1.085, -.46, 3.05))
    backdrop.box((-1.08, -4.39, .129), (1.08, -4.35, 2.94))
    # Inner pair: 1.45m between jambs, two sidelights and three transom lights.
    def rail(x0, x1, z0, z1):
        aluminium.box((x0, DOOR_PLANE - .031, z0), (x1, DOOR_PLANE + .031, z1))
    bottom, door_head, transom_head = .132, 2.295, 2.785
    rail(-1.074, 1.074, bottom, bottom + .062)
    rail(-1.074, 1.074, door_head, door_head + .073)
    rail(-1.074, 1.074, transom_head, transom_head + .055)
    for x0, x1 in ((-1.074, -1.029), (-.775, -.725), (-.025, .025), (.725, .775), (1.029, 1.074)):
        rail(x0, x1, bottom + .059, door_head)
        if x0 != -.025:
            rail(x0, x1, door_head + .071, transom_head)
    for x0, x1 in ((-1.031, -.773), (-.727, -.023), (.023, .727), (.773, 1.031)):
        glass.pane(x0, x1, bottom + .060, door_head + .002)
    for x0, x1 in ((-1.031, -.773), (-.727, .727), (.773, 1.031)):
        glass.pane(x0, x1, door_head + .071, transom_head + .002)
    lining.box((-1.074, DOOR_PLANE - .05, transom_head + .055),
               (1.074, DOOR_PLANE + .05, 2.95))
    sensor.box((-.088, DOOR_PLANE + .032, 2.323), (.088, DOOR_PLANE + .069, 2.359))

    return [
        lining.finish("short_light_entrance_reveals", materials["lining"]),
        oak.finish("oak_jambs_and_kickboards", bpy.data.materials[TIMBER]),
        aluminium.finish("automatic_door_frames_and_pulls", materials["aluminium"]),
        glass.finish("automatic_door_glass", materials["glass"], closed=False),
        sensor.finish("automatic_door_motion_sensor", materials["ramp"]),
        backdrop.finish("bounded_entrance_background", materials["backdrop"]),
    ]


def build_masonry(materials):
    """Close the two holes between the retained jambs and the ashlar wall."""
    cheeks, band = Batch(), Batch()
    for side in (-1, 1):
        left, right = sorted((side * 1.117, side * 1.653))
        cheeks.box((left, -.335, .001), (right, CHEEK_FRONT, .426))
        band.box((left, -.335, .426), (right, CHEEK_FRONT, .686))
        cheeks.box((left, -.335, .686), (right, CHEEK_FRONT, 3.194))
    return [
        cheeks.finish("west_portal_stone_cheeks", materials["cheeks"]),
        band.finish("west_portal_dark_stone_course", materials["band"]),
    ]


def verify_fit():
    def object_for(role):
        return bpy.data.objects[PREFIX + role]

    originals = {}
    for name, role, parts, rotated in REPLACEMENTS:
        source, candidate = bpy.data.objects[name], object_for(role)
        indices = portal_vertices(source, parts)
        original_surfaces = retained_surfaces(source, indices)
        assert retained_surfaces(candidate, indices if rotated else ()) == original_surfaces, name
        if rotated:
            assert all((candidate.matrix_world @ candidate.data.vertices[i].co -
                        door_swing(source.matrix_world @ source.data.vertices[i].co)).length < .00004
                       for i in indices)
        originals[role] = sum(original_surfaces.values())
    parts = [object_for(role) for role in ("west_sloped_stone_sill", "short_ramp", "pale_entrance_landing")]
    floor_bvhs = [tree(obj) for obj in [bpy.data.objects[GRADE], *parts]]
    floor_samples = 0
    for depth in (1.60, 1.49, .75, .391, .379, .05, -.02, -.177, -.183,
                  -.455, -.464, -1.13, -2.697, -2.703, -3.05, -4.06):
        for x in (-.67, 0, .67):
            hits = [surface.ray_cast(world(x, depth, .55), -UP, 1)[0] for surface in floor_bvhs]
            hits = [hit for hit in hits if hit is not None]
            assert hits
            top = max(hit.z for hit in hits)
            expected = -.05 if depth > APRON[0][0] else ramp_height(depth)
            assert abs(top - expected) < .00004, (x, depth, top, expected)
            floor_samples += 1
    # Panel width is measured between the open timber leaves before their pulls.
    outer = tree(object_for("open_west_oak_door_leaves"))
    inner = tree(object_for("automatic_door_frames_and_pulls"))
    for side in (-1, 1):
        near = outer.ray_cast(world(0, .54, 1.75), side * RIGHT, 1)[0]
        jamb = inner.ray_cast(world(side * .52, DOOR_PLANE, 1.65), side * RIGHT, .6)[0]
        assert near is not None and abs(abs(local(near)[0]) - .765) < .00003
        assert jamb is not None and abs(abs(local(jamb)[0]) - FRAME_HALF_OPENING) < .00003

    # Confirm the glazing is the first visible surface, including the two side lights.
    mesh_bvhs = []
    for item in bpy.data.collections[OWNER].all_objects:
        if item.hide_render or item.type != "MESH":
            continue
        bounds = [local(item.matrix_world @ Vector(v)) for v in item.bound_box]
        if min(x[0] for x in bounds) <= .99 and max(x[0] for x in bounds) >= -.99 and min(x[2] for x in bounds) < 2.75:
            mesh_bvhs.append((item.name, tree(item)))
    clear_samples = 0
    glass_name = PREFIX + "automatic_door_glass"
    for x in (-.90, -.57, -.34, -.11, .11, .34, .57, .90):
        for z in (.56, 1.02, 1.55, 2.10, 2.52):
            # The outer leaves are intentionally in front of the fixed sidelights.
            d = -.60 if abs(x) > .8 else 1.44
            hits = [(hit[3], name) for name, bvh in mesh_bvhs
                    if (hit := bvh.ray_cast(world(x, d, z), -OUTWARD, 5))[0] is not None]
            distance, name = min(hits)
            assert name == glass_name and abs(distance - (d - PANE_PLANE)) < .00005, (x, z, hits)
            clear_samples += 1
    mat = bpy.data.materials[PREFIX + "neutral_entrance_glass"]
    assert mat["webOpacity"] == GLAZING_ALPHA
    cheek, band = (tree(object_for(role)) for role in
                   ("west_portal_stone_cheeks", "west_portal_dark_stone_course"))
    cheek_samples = 0
    for x in (-1.56, -1.35, -1.19, 1.19, 1.35, 1.56):
        for z, surface in ((.23, cheek), (.55, band), (1.36, cheek), (2.97, cheek)):
            hit = surface.ray_cast(world(x, 1, z), -OUTWARD, 1.5)[0]
            assert hit is not None and abs(local(hit)[1] - CHEEK_FRONT) < .00004
            cheek_samples += 1
    return {
        "retainedOtherDoorFaces": originals, "pavementToLandingProbes": floor_samples,
        "nominalOuterOpeningM": 1.53, "nominalInnerJambsM": 1.45,
        "glazingFirstSurfaceProbes": clear_samples, "glazingWebOpacity": GLAZING_ALPHA,
        "streetFacingMasonryProbes": cheek_samples, "newTextures": 0,
    }


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage295/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def archive_sources():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)


def build():
    open_source()
    component = OUT / "component.blend"
    assert not component.exists()
    original = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[OWNER].all_objects}
    materials = {
        "stone": finish("gray_worn_threshold", (.43, .415, .375), .78),
        "lining": finish("warm_offwhite_entrance_plaster", (.68, .658, .599), .83),
        "ramp": finish("charcoal_entrance_ramp", (.104, .106, .108), .85),
        "mat": finish("dark_charcoal_mats", (.039, .044, .054), .91),
        "aluminium": finish("brushed_aluminium_joinery", (.42, .436, .442), .34, .47),
        "glass": finish("neutral_entrance_glass", (.89, .92, .915), .18, opacity=GLAZING_ALPHA),
        "backdrop": finish("soft_shadow_behind_entrance", (.176, .178, .163), .82),
        "cheeks": finish("gray_portland_portal_stone", (.604, .611, .574), .86),
        "band": finish("dark_stone_course", (.066, .073, .079), .80),
    }
    objects = [replace_portal_object(*change) for change in REPLACEMENTS]
    objects += build_forecourt(materials) + build_entrance(materials) + build_masonry(materials)
    archive_sources()
    update_scene()
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in original.items())
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    for obj in objects:
        obj.data.calc_loop_triangles()
    sources = {str((SOURCE_DIR / name).relative_to(ROOT)): sha(SOURCE_DIR / name) for name in PHOTO_RECORDS}
    write(OUT / "audit.json", {
        "version": 296, "building": "CLM", "baselineSha256": BASE_SHA,
        "destinationCollection": OWNER, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedObjects": [obj.name for obj in objects],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in objects},
        "webGeometrySources": {obj.name: obj["webGeometrySource"] for obj in objects if obj.get("webGeometrySource")},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for mat in materials.values()},
        "sourceHashes": sources, "sourceUrls": [SURVEY, ESTATE],
        "sourceImages": {name: "https://phoenixstoragelive.blob.core.windows.net/sectionimages/" + guid
                         for name, guid in PHOTO_RECORDS.items()},
        "sourcePhotoExifDate": "2022-07-05",
        "fit": fit, "triangleCount": sum(len(obj.data.loop_triangles) for obj in objects),
        "scope": "Shared exterior: open the photographed west oak leaves, close the two unsupported side gaps with fitted masonry, connect the sloped access to the retained pavement, and assemble the visible inner glazed pair with two sidelights and three transom panes.",
        "limitations": "The survey records a 1.53m outer and 1.45m inner opening. Slopes, recess depth, panel sections and material values are photo-guided estimates. Only the visible vestibule is registered; the four teaching-room studies, seven tall window groups, left clerestory and other doorways are preserved.",
    })
    print("CLM296_ENTRANCE_SAVED", fit, flush=True)


def review():
    open_source()
    record = read(OUT / "audit.json")
    component = ROOT / record["componentPath"]
    assert sha(component) == record["componentSha256"]
    collection = bpy.data.collections[OWNER]
    originals = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    original_materials = set(bpy.data.materials.keys())
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    scene.collection.objects.link(bpy.data.objects[GRADE])
    sun = next(obj for obj in scene.collection.objects if obj.type == "LIGHT")
    sun.rotation_euler = (-OUTWARD - .32 * RIGHT - .75 * UP).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.type = "PERSP"
    scene.camera.data.lens = 39
    scene.eevee.taa_render_samples = 80
    scene.render.resolution_x, scene.render.resolution_y = 900, 780
    views = {}

    def render(phase):
        target = world(0, -.18, 2.53)
        scene.camera.location = world(-.32, 7.7, 2.08)
        scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
        path = OUT / f"{phase}-entrance.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    with bpy.data.libraries.load(str(component)) as (available, selected):
        assert set(record["addedObjects"]) <= set(available.objects)
        selected.objects = record["addedObjects"]
    for obj in selected.objects:
        for slot, name in enumerate(record["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        collection.objects.link(obj)
    archive_sources()
    update_scene()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in originals.items())
    assert all(object_fingerprint(obj) == record["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name, digest in record["newMaterialGraphs"].items())
    for material in list(bpy.data.materials):
        if material.name not in original_materials and material.name not in record["newMaterialGraphs"] and not material.users:
            bpy.data.materials.remove(material)
    assert set(bpy.data.materials.keys()) - original_materials == set(record["newMaterialGraphs"])
    fit = verify_fit()
    assert fit == record["fit"]
    bpy.context.window.scene = scene
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-clm-entrance-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": record["componentSha256"],
        "fit": fit, "views": views, "retainedExteriorOriginalsChecked": len(originals),
    })


if __name__ == "__main__":
    build()

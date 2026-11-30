"""Restore the photographed sloping north windows and the separate MAR swing door."""

import math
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
from refine_clm_entrance296 import retained_surfaces
from refine_mar_entrances215 import ray_tree
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v296.blend"
BASE_SHA = "a9857d5dbda33abe8a1b6c5b7dc80333c4bd2d599807b79700f733db06abf1ec"
OUT = NATIVE / "mar-north-entry297"
PHOTOS = ROOT / "data/collections/mar-north-entry297"
REGISTRATION = NATIVE / "mar-registration217/component-plan.json"
SURVEY = "https://www.accessable.co.uk/london-school-of-economics/access-guides/marshall-building"
LSE_PHOTO = "https://www.flickr.com/photos/lseinpictures/53100239119/"
PLAN_URL = "https://cdn.ca.emap.com/wp-content/uploads/sites/12/2022/04/grafton-architects-architectural-review.pdf"
OWNER, PREFIX = "MAR_EXTERIOR", "MAR297_"
PANES = "MAR291_Portsmouth_ground_glass_panes"
MULLIONS = "MAR217_ground_mullions"
SILLS = "MAR283_ground_sills_clear_of_lifts"
FALSE_SOFFIT = "MAR_D5_oblique_return_soffit"
ORPHAN_MARKERS = "MAR_D5_glazing_manifestation"
ARCHIVE = (PANES, MULLIONS, SILLS, FALSE_SOFFIT, ORPHAN_MARKERS)
UP = Vector((0, 0, 1))
TRANSOM, CLADDING_TOP = 2.85, 6.98
PAVEMENT, THRESHOLD = .125, .138
# Coordinates across the primary facet from the retained revolving drum.
# The survey specifies 133cm clearance. Other positions use the photo.
DOOR_LEFT, DOOR_RIGHT = 2.75, 4.08
JAMB, HEAD = .07, 2.78


class Facet:
    def __init__(self, origin, end, outward, end_height):
        self.origin = origin
        self.axis = (end - origin).normalized()
        self.outward = outward
        self.length = (end - origin).length
        self.end_height = end_height

    def world(self, along, depth, z):
        return self.origin + self.axis * along + self.outward * depth + UP * z

    def measure(self, point):
        delta = point - self.origin
        return self.axis.dot(delta), self.outward.dot(delta), point.z

    def head(self, along):
        return 2.96 + (self.end_height - 2.96) * (1 - along / self.length)

    def on_facet(self, coordinates, tolerance):
        return all(-tolerance <= x <= self.length + tolerance and abs(d) <= tolerance
                   for x, d, _ in coordinates)


def frontage():
    plan = read(REGISTRATION)
    door = next(item for item in plan["doors"] if item["id"] == "entrance-c-1")
    assert door["edge"] == 6
    guide = [Vector((*point, 0)) for point in plan["guide"]]
    along = -Vector((*door["axis"], 0)).normalized()
    centre = Vector((*door["centre"], 0))
    normal = Vector((along.y, -along.x, 0))
    start = guide[7]
    end = guide[6]
    primary = Facet(start, end, normal, 5.52)
    east_along = (end - guide[5]).normalized()
    corner_return = Facet(guide[5], end, Vector((-east_along.y, east_along.x, 0)), 6.13)
    # The 217 fit puts the revolver off the glazing line. Register the new
    # opening on the actual retained line rather than at the centre of its drum.
    assert primary.axis.dot(along) > .999999
    closest = primary.measure(centre)[0]
    return (primary, corner_return), closest


class MeshBatch:
    def __init__(self, material, shared=True):
        self.material = material
        self.shared = shared
        self.vertices = []
        self.faces = []

    def polygon(self, corners, normal):
        start = len(self.vertices)
        points = list(corners)
        if (points[1] - points[0]).cross(points[2] - points[0]).dot(normal) < 0:
            points.reverse()
        self.vertices.extend(points)
        self.faces.append(tuple(range(start, start + len(points))))

    def prism(self, facet, contour, inside, outside):
        start = len(self.vertices)
        count = len(contour)
        self.vertices.extend(facet.world(x, d, z) for d in (inside, outside) for x, z in contour)
        self.faces.extend([tuple(start + i for i in reversed(range(count))),
                           tuple(start + count + i for i in range(count))])
        self.faces.extend((start + i, start + (i + 1) % count, start + (i + 1) % count + count, start + i + count)
                          for i in range(count))

    def box(self, facet, x0, x1, d0, d1, z0, z1):
        assert x0 < x1 and d0 < d1 and z0 < z1
        self.prism(facet, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], d0, d1)

    def pane(self, facet, x0, x1, bottom, top_left, top_right, depth=0):
        self.polygon((facet.world(x0, depth, bottom), facet.world(x1, depth, bottom),
                      facet.world(x1, depth, top_right), facet.world(x0, depth, top_left)), facet.outward)

    def finish(self, role, closed=True):
        assert self.faces
        mesh = bpy.data.meshes.new(PREFIX + role)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(self.material)
        if closed:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            bm.to_mesh(mesh)
            bm.free()
        mesh.update()
        obj = bpy.data.objects.new(mesh.name, mesh)
        if self.shared:
            obj["publicInteriorComponent"] = True
        bpy.data.collections[OWNER].objects.link(obj)
        return obj


def parts(obj):
    """Return connected source islands without changing the input mesh."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    seen = set()
    result = []
    for seed in bm.verts:
        if seed in seen:
            continue
        queue, indices = [seed], []
        seen.add(seed)
        while queue:
            point = queue.pop()
            indices.append(point.index)
            for edge in point.link_edges:
                other = edge.other_vert(point)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        result.append(tuple(sorted(indices)))
    bm.free()
    return result


def row_bounds(facet, points):
    return tuple((min(group), max(group)) for group in zip(*(facet.measure(point) for point in points)))


def fit_roof_glass(facets, opening, glass, head, stops):
    """Follow the existing glazing line and keep original panels beyond the portal."""
    source = bpy.data.objects[PANES]
    selected = set()
    counts = {"upper": [0, 0], "door": 0}
    dividers = [set(), set()]
    for face in source.data.polygons:
        assert len(face.vertices) == 4
        points = [source.matrix_world @ source.data.vertices[index].co for index in face.vertices]
        for i, facet in enumerate(facets):
            coords = [facet.measure(point) for point in points]
            if not facet.on_facet(coords, .002):
                continue
            (left, right), _, (bottom, top) = row_bounds(facet, points)
            if abs(bottom - TRANSOM) < .002 and abs(top - 6.93) < .002:
                top_left, top_right = facet.head(left), facet.head(right)
                head.pane(facet, left, right, bottom, top_left, top_right)
                dividers[i].update((round(left, 5), round(right, 5)))
                counts["upper"][i] += 1
            elif i == 0 and abs(bottom - .18) < .002 and left < opening[1] and right > opening[0]:
                for start, end in ((left, min(right, opening[0])), (max(left, opening[1]), right)):
                    if end > start + .001:
                        glass.pane(facet, start, end, bottom, top, top)
                counts["door"] += 1
            else:
                continue
            selected.update(face.vertices)
            break
    assert all(counts["upper"]) and counts["door"] == 2, counts
    for facet, nodes in zip(facets, dividers):
        assert len(nodes) >= 3
        for along in sorted(nodes):
            stops.box(facet, along - .028, along + .028, -.06, .035, TRANSOM - .0325, facet.head(along))
        stops.prism(facet, [(0, facet.head(0) - .024), (facet.length, facet.head(facet.length) - .024),
                            (facet.length, facet.head(facet.length) + .043), (0, facet.head(0) + .043)], -.065, .045)
    return selected, counts


def fit_frame_and_sill(facets, opening, frames, sills):
    """Remove inside the new jambs and replace the shortened transoms and rails."""
    mouldings = bpy.data.objects[MULLIONS]
    sill_object = bpy.data.objects[SILLS]
    removed_frames, removed_sills = set(), set()
    counts = {"removedMullionIslands": 0, "removedSillIslands": 0}
    for indices in parts(mouldings):
        points = [mouldings.matrix_world @ mouldings.data.vertices[index].co for index in indices]
        for index, facet in enumerate(facets):
            if not facet.on_facet([facet.measure(point) for point in points], .071):
                continue
            (x0, x1), (d0, d1), (z0, z1) = row_bounds(facet, points)
            upper = z0 >= TRANSOM - .036 and (z1 > TRANSOM + 1 or z1 < TRANSOM + .036)
            clear = index == 0 and x0 < opening[1] and x1 > opening[0] and z0 <= .19
            if not upper and not clear:
                continue
            if clear and z1 < .23:
                for lo, hi in ((x0, opening[0]), (opening[1], x1)):
                    if hi > lo + .001:
                        frames.box(facet, lo, hi, d0, d1, z0, z1)
            removed_frames.update(indices)
            counts["removedMullionIslands"] += 1
            break
    for facet in facets:
        frames.box(facet, .002, facet.length - .002, -.055, .055, TRANSOM - .0325, TRANSOM + .0325)
    primary = facets[0]
    for indices in parts(sill_object):
        points = [sill_object.matrix_world @ sill_object.data.vertices[index].co for index in indices]
        if not primary.on_facet([primary.measure(point) for point in points], .15):
            continue
        (x0, x1), (d0, d1), (z0, z1) = row_bounds(primary, points)
        if not (x0 < opening[1] and x1 > opening[0] and z1 < .25):
            continue
        for lo, hi in ((x0, opening[0]), (opening[1], x1)):
            if hi > lo + .001:
                sills.box(primary, lo, hi, d0, d1, z0, z1)
        removed_sills.update(indices)
        counts["removedSillIslands"] += 1
    assert counts["removedMullionIslands"] >= 10 and counts["removedSillIslands"] == 1, counts
    return removed_frames, removed_sills, counts


def copy_retained(name, role, vertices):
    source = bpy.data.objects[name]
    assert 0 < len(vertices) < len(source.data.vertices)
    surfaces = retained_surfaces(source, vertices)
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + role
    obj["originalObject"] = name
    obj["webGeometrySource"] = geometry_policy_name(source)
    bpy.data.collections[OWNER].objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[index] for index in sorted(vertices)], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    assert retained_surfaces(obj) == surfaces
    return obj, sum(surfaces.values())


def finish(role, colour, roughness, metal=0, opacity=None):
    material = bpy.data.materials.new(PREFIX + role)
    material.use_nodes = True
    material.diffuse_color = (*colour, 1)
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if opacity is not None:
        material["webOpacity"] = opacity
        shader.inputs["Alpha"].default_value = opacity
        shader.inputs["IOR"].default_value = 1.46
        shader.inputs["Transmission Weight"].default_value = .90
        material.surface_render_method = "DITHERED"
    return material


def assemble_portal(facets, centre, materials):
    left, right = centre + DOOR_LEFT, centre + DOOR_RIGHT
    primary = facets[0]
    ready = {}
    stone = MeshBatch(bpy.data.objects[FALSE_SOFFIT].data.materials[0])
    for facet in facets:
        stone.prism(facet, [(0, facet.head(0)), (facet.length, facet.head(facet.length)),
                            (facet.length, CLADDING_TOP), (0, CLADDING_TOP)], -.22, .023)
    ready["cladding"] = stone.finish("north_sloped_stone_head")

    door_frame = MeshBatch(materials["doorMetal"])
    for low, high in ((left - JAMB, left), (right, right + JAMB)):
        door_frame.box(primary, low, high, -.125, .106, THRESHOLD, TRANSOM + .0325)
    door_frame.box(primary, left, right, -.125, .106, HEAD, TRANSOM + .0325)
    ready["jamb"] = door_frame.finish("north_swing_door_frame")

    # A closed, independently framed leaf, as in the LSE exterior photograph.
    # Keep its rails separate from the fixed jambs and the original revolver.
    leaf_frame = MeshBatch(materials["doorMetal"])
    for low, high in ((left + .006, left + .050), (right - .050, right - .006)):
        leaf_frame.box(primary, low, high, -.009, .037, THRESHOLD + .015, HEAD - .012)
    for low, high in ((THRESHOLD + .015, THRESHOLD + .065), (HEAD - .067, HEAD - .012)):
        leaf_frame.box(primary, left + .05, right - .05, -.009, .037, low, high)
    ready["leafRails"] = leaf_frame.finish("north_swing_leaf_rails")
    leaf = MeshBatch(materials["doorGlass"])
    leaf.pane(primary, left + .050, right - .050, THRESHOLD + .065, HEAD - .067, HEAD - .067, .015)
    ready["leaf"] = leaf.finish("north_swing_door_glass", False)

    threshold = MeshBatch(materials["threshold"])
    threshold.box(primary, left, right, -.192, .175, PAVEMENT - .015, THRESHOLD)
    ready["threshold"] = threshold.finish("north_low_threshold")
    mat = MeshBatch(materials["mat"])
    mat.box(primary, left + .04, right - .04, -1.16, -.22, PAVEMENT - .005, PAVEMENT + .008)
    ready["mat"] = mat.finish("north_entry_recessed_mat")
    grille = MeshBatch(materials["threshold"])
    for i in range(15):
        d = -.28 - i * .056
        grille.box(primary, left + .045, right - .045, d - .006, d + .006, PAVEMENT + .005, PAVEMENT + .010)
    ready["matRails"] = grille.finish("north_mat_metal_separators")

    plaque = MeshBatch(materials["decal"])
    plaque.box(primary, left + .10, left + .22, .0175, .020, 1.10, 1.28)
    ready["plaque"] = plaque.finish("north_door_blue_notice")
    pad = MeshBatch(materials["doorMetal"])
    pad.box(primary, left - .066, left - .010, .106, .122, PAVEMENT + .704, PAVEMENT + .796)
    ready["pad"] = pad.finish("north_swing_push_pad")
    return list(ready.values())


def local_tree(facets, exclude=()):
    """Use the composed entrance, grounds and hall as the visibility authority."""
    objects = {obj for name in (OWNER, "MAR_PUBLIC_INTERIOR_study")
               for obj in bpy.data.collections[name].all_objects
               if obj.type == "MESH" and not obj.hide_render and obj.name not in exclude}
    # Bound the probe load while admitting long slabs that span the entrance.
    facet = facets[0]
    keep = []
    for obj in sorted(objects, key=lambda item: item.name):
        (x0, x1), (d0, d1), (z0, z1) = row_bounds(facet, [obj.matrix_world @ Vector(p) for p in obj.bound_box])
        if x0 < facet.length + 2 and x1 > -2 and d0 < 10 and d1 > -6 and z0 < 8 and z1 > -.1:
            keep.append(obj)
    return ray_tree(keep)


def verify_fit():
    facets, centre = frontage()
    primary = facets[0]
    left, right = centre + DOOR_LEFT, centre + DOOR_RIGHT
    full, owners, _ = local_tree(facets)
    leaf_name = PREFIX + "north_swing_door_glass"
    clear = {leaf_name, PREFIX + "north_swing_leaf_rails", PREFIX + "north_door_blue_notice"}
    apertures, open_owners, _ = local_tree(facets, clear)
    leaf_hits = 0
    for i in range(5):
        x = left + (right - left) * (i + 1) / 6
        for z in (.41, .74, 1.42, 1.83, 2.32):
            probe = primary.world(x, 1.50, z)
            hit, _, face, distance = full.ray_cast(probe, -primary.outward, 2.25)
            assert hit is not None and owners[face] == leaf_name, (i, z, owners[face] if hit is not None else None)
            assert abs(distance - 1.485) < .0006
            crossing, _, blocked_face, _ = apertures.ray_cast(probe, -primary.outward, 1.78)
            assert crossing is None, (i, z, open_owners[blocked_face] if crossing is not None else None)
            leaf_hits += 1
    opening = []
    for z in (.25, .50, .85, 1.1, 1.5, 1.9, 2.2, 2.55):
        origin = primary.world((left + right) / 2, 0, z)
        widths = []
        for direction in (-primary.axis, primary.axis):
            hit, _, face, distance = apertures.ray_cast(origin, direction, 1)
            assert hit is not None and open_owners[face] == PREFIX + "north_swing_door_frame"
            widths.append(distance)
        opening.append(round(sum(widths), 4))
    assert opening == [1.33] * len(opening), opening
    threshold_hits = 0
    for along in (.13, .29, .53, .76, 1.01, 1.21):
        for d in (-.16, -.10, .02, .10, .15):
            hit, _, face, _ = apertures.ray_cast(primary.world(left + along, d, .35), -UP, .30)
            assert hit is not None and open_owners[face] == PREFIX + "north_low_threshold", (
                along, d, open_owners[face] if hit is not None else None)
            assert abs(hit.z - THRESHOLD) < .0005
            threshold_hits += 1
        for d, expected in ((.21, PAVEMENT), (.42, PAVEMENT), (-.76, PAVEMENT + .008)):
            hit, _, face, _ = apertures.ray_cast(primary.world(left + along, d, .35), -UP, .30)
            assert hit is not None and abs(hit.z - expected) < .003, (
                along, d, open_owners[face] if hit is not None else None)
            threshold_hits += 1
    upper_hits = 0
    for facet in facets:
        for ratio in (.12, .31, .51, .73, .88):
            along = facet.length * ratio
            limit = facet.head(along)
            for z, label in ((limit - .12, "north_sloped_upper_glass"), (limit + .13, "north_sloped_stone_head")):
                # The second pass spans only the occupied slab band; other
                # nearby buildings are deliberately outside this local test.
                sample = facet.world(along, .43, z)
                hit, _, face, _ = full.ray_cast(sample, -facet.outward, 1.05)
                assert hit is not None and owners[face] == PREFIX + label, (
                    ratio, label, owners[face] if hit is not None else None)
                upper_hits += 1
    return {"doorClearWidthM": 1.33, "thresholdLipMm": 13, "doorOpeningPlanes": len(opening),
            "clearLeafAndShellProbePairs": leaf_hits, "thresholdProbes": threshold_hits,
            "taperedStoneAndPaneProbes": upper_hits, "newTextures": 0}


def open_source():
    assert sha(BASE) == BASE_SHA
    assert read(NATIVE / "stage296/independent-verification.json")["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_campus_layer()


def update_campus_layer():
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def archive():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        assert not obj.hide_render and obj.name in bpy.data.collections[OWNER].objects
        obj.hide_render = True
        set_layer_hidden(obj, True)


def build():
    open_source()
    target = OUT / "component.blend"
    assert not target.exists()
    original = {obj.name: object_fingerprint(obj) for obj in bpy.data.collections[OWNER].all_objects}
    facets, centre = frontage()
    opening = (centre + DOOR_LEFT - JAMB, centre + DOOR_RIGHT + JAMB)
    materials = {
        "doorMetal": finish("muted_bronze_stainless_joinery", (.275, .263, .235), .34, .52),
        "doorGlass": finish("neutral_door_glass", (.89, .93, .91), .16, opacity=.27),
        "upperGlass": finish("neutral_upper_glass", (.80, .86, .845), .18, opacity=.31),
        "threshold": finish("low_brushed_threshold_and_mat_rails", (.30, .31, .305), .50, .42),
        "mat": finish("dark_recessed_ribbed_entry_mat", (.035, .033, .032), .89),
        "decal": finish("muted_blue_door_notice", (.025, .17, .38), .65),
    }
    pane_group = MeshBatch(bpy.data.objects[PANES].data.materials[0])
    upper_group = MeshBatch(materials["upperGlass"])
    frames = MeshBatch(bpy.data.objects[MULLIONS].data.materials[0])
    sills = MeshBatch(bpy.data.objects[SILLS].data.materials[0], shared=False)
    glass_removed, glass_counts = fit_roof_glass(facets, opening, pane_group, upper_group, frames)
    frames_removed, sills_removed, profile_counts = fit_frame_and_sill(facets, opening, frames, sills)
    edits = ((PANES, "retained_other_ground_glass", glass_removed),
             (MULLIONS, "retained_other_ground_frames", frames_removed),
             (SILLS, "retained_other_ground_sills", sills_removed))
    replaced = [copy_retained(*edit) for edit in edits]
    additions = [obj for obj, _ in replaced]
    additions.extend((pane_group.finish("north_fixed_glass_at_jambs", False),
                      upper_group.finish("north_sloped_upper_glass", False),
                      frames.finish("north_clipped_mullions_and_trims"),
                      sills.finish("north_cut_sills")))
    additions.extend(assemble_portal(facets, centre, materials))
    archive()
    update_campus_layer()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in original.items())
    checks = verify_fit()
    for obj in additions + [bpy.data.objects[name] for name in ARCHIVE]:
        obj.data.calc_loop_triangles()
    bpy.data.libraries.write(str(target), set(additions), fake_user=True, compress=True)
    source_files = [*sorted(PHOTOS.glob("*.jpg")), REGISTRATION]
    triangles = sum(len(obj.data.loop_triangles) for obj in additions)
    replaced_triangles = sum(len(bpy.data.objects[name].data.loop_triangles) for name in ARCHIVE)
    record = {
        "version": 297, "building": "MAR", "baselineSha256": BASE_SHA,
        "destinationCollection": OWNER, "componentPath": str(target.relative_to(ROOT)),
        "componentSha256": sha(target), "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "addedObjects": [obj.name for obj in additions],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in additions},
        "replacementMaterialBindings": {obj.name: [m.name for m in obj.data.materials] for obj in additions},
        "newMaterialGraphs": {mat.name: material_fingerprint(mat) for mat in materials.values()},
        "sharedPublicInteriorObjects": [obj.name for obj in additions if obj.get("publicInteriorComponent")],
        "archivedPublicInteriorObjects": [name for name in ARCHIVE if bpy.data.objects[name].get("publicInteriorComponent")],
        "sourceHashes": {str(path.relative_to(ROOT)): sha(path) for path in source_files},
        "sourceUrls": [SURVEY, LSE_PHOTO, PLAN_URL],
        "sourcePhotoDates": {"survey": "2022-07-05 (EXIF)", "LSE photo": "2022-03-08 (institutional caption)"},
        "geometryReview": {**glass_counts, **profile_counts, "retainedFaces": {
            name: count for (name, _, _), (_, count) in zip(edits, replaced)}},
        "fit": checks, "triangleCount": triangles, "netTriangleDelta": triangles - replaced_triangles,
        "scope": "Correct the two sloping glazed heads, remove the oblique proxy blade and stale door markers, and build the photographed separate swing door and visible entrance mat beside the retained north revolving door.",
        "limitations": "The survey gives 1.33 m clear opening and a lip under 2 cm. Panel placement, the reconstructed diagonal profiles, door height, 13 mm sill, surface finish and static optics are estimates. This models the visible entrance using the retained plan registration and local grade. It does not establish a current operating or accessibility condition.",
    }
    write(OUT / "audit.json", record)
    print("MAR297_FRONTAGE_SAVED", triangles, triangles - replaced_triangles, checks, flush=True)


def review():
    open_source()
    report = read(OUT / "audit.json")
    source = ROOT / report["componentPath"]
    assert sha(source) == report["componentSha256"]
    for path, digest in report["sourceHashes"].items():
        assert sha(ROOT / path) == digest
    collection = bpy.data.collections[OWNER]
    baseline_objects = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    baseline_materials = set(bpy.data.materials.keys())
    facets, centre = frontage()
    main = facets[0]
    review_view = review_scene(collection, {"frame": {"right": list(main.axis), "outward": list(main.outward)}})
    review_view.collection.children.link(bpy.data.collections["MAR_PUBLIC_INTERIOR_study"])
    source_floor = bpy.data.objects["SITE216_Expanded_flat_map_datum"]
    review_view.collection.objects.link(source_floor)
    lamp = next(obj for obj in review_view.collection.objects if obj.type == "LIGHT")
    lamp.rotation_euler = (-main.outward - main.axis * .35 - UP * .75).to_track_quat("-Z", "Y").to_euler()
    camera = review_view.camera
    camera.data.type, camera.data.lens = "PERSP", 42
    camera.location = main.world(centre - 1.45, 10.90, 3.40)
    target = main.world(centre + 1.98, -.10, 3.31)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    review_view.eevee.taa_render_samples = 64
    review_view.render.resolution_x, review_view.render.resolution_y = 1120, 780
    images = {}

    def render(phase):
        path = OUT / f"{phase}-north-entry.png"
        review_view.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=review_view.name)
        images[str(path.relative_to(ROOT))] = sha(path)

    render("before")
    with bpy.data.libraries.load(str(source)) as (available, selected):
        assert set(report["addedObjects"]) <= set(available.objects)
        selected.objects = report["addedObjects"]
    for obj in selected.objects:
        for slot, name in enumerate(report["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        collection.objects.link(obj)
    archive()
    update_campus_layer()
    assert all(object_fingerprint(bpy.data.objects[name]) == fingerprint
               for name, fingerprint in baseline_objects.items())
    assert all(object_fingerprint(obj) == report["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == fingerprint
               for name, fingerprint in report["newMaterialGraphs"].items())
    for mat in tuple(bpy.data.materials):
        if mat.name not in baseline_materials and mat.name not in report["newMaterialGraphs"] and not mat.users:
            bpy.data.materials.remove(mat)
    assert set(bpy.data.materials.keys()) - baseline_materials == set(report["newMaterialGraphs"])
    checks = verify_fit()
    assert checks == report["fit"]
    bpy.context.window.scene = review_view
    render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-mar-north-entry-fresh-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": report["componentSha256"], "fit": checks,
        "views": images, "retainedExteriorOriginalsChecked": len(baseline_objects),
    })


if __name__ == "__main__":
    build()

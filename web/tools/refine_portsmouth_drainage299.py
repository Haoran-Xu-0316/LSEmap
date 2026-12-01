"""Register the photographed Portsmouth Street inlet beside Old Curiosity Shop."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, update_scene
from refine_ocs_approach287 import build_mesh
from refine_portsmouth285 import clip_paving

BASE = ROOT / "result/blender/v298-verified/LSE_campus_detailed_v298.blend"
BASE_SHA = "0ad6ced553c1b062c01c3ea65e29b8c4c0fe0db5b75bc3e164f1ede5ae5a0ab0"
OUT = ROOT / "result/blender/portsmouth-drainage299"
COLLECTION = "00_SITE"
PAVING = "SITE285_Portsmouth_paving_partitioned_edges"
REPLACEMENT = "SITE299_Portsmouth_paving_at_OCS_inlet"
GRATE = "SITE299_OCS_cast_iron_drainage_inlet"
IRON = "SITE_V47_iron"
STONE_Z = 0.05
BED_Z = 0.04
HALF_WIDTH, HALF_DEPTH = 0.28, 0.165
BAR_OFFSETS = tuple(index * 0.045 for index in range(-5, 6))
REFERENCE = "https://www.flickr.com/photos/pedralexpereira/55570602664"
APPROACH_PHOTO = ROOT / "data/建筑图片/OCS_Old Curiosity Shop/01_建筑实拍/exterior_photos_round4_OCS_ayesa_9.jpg"

# The grate is visible just right of centre in the near-frontal photograph.
# Register the estimated opening to the retained frontage baseline.
FRONT_WEST = (-46.19752, 41.33260)
FRONT_EAST = (-39.29741, 39.36327)
DX, DY = (b - a for a, b in zip(FRONT_WEST, FRONT_EAST))
LENGTH = math.hypot(DX, DY)
TANGENT = (DX / LENGTH, DY / LENGTH)
OUTWARD = (TANGENT[1], -TANGENT[0])
CENTRE = tuple(a + 0.56 * (b - a) + 1.25 * n
               for a, b, n in zip(FRONT_WEST, FRONT_EAST, OUTWARD))


def local(point):
    dx, dy = (coord - origin for coord, origin in zip(point, CENTRE))
    return (dx * TANGENT[0] + dy * TANGENT[1], dx * OUTWARD[0] + dy * OUTWARD[1])


def world(x, y):
    return tuple(origin + x * t + y * n for origin, t, n in zip(CENTRE, TANGENT, OUTWARD))


def area(ring):
    return abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def split_at_edge(ring, axis, boundary, sign):
    inside, outside = [], []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        da, db = sign * (a[axis] - boundary), sign * (b[axis] - boundary)
        (inside if da <= 0 else outside).append(a)
        if (da < 0 < db) or (db < 0 < da):
            ratio = da / (da - db)
            crossing = tuple(p + ratio * (q - p) for p, q in zip(a, b))
            inside.append(crossing)
            outside.append(crossing)
        elif da == 0:
            outside.append(a)
    return inside, outside


def opening_repairs(source):
    repairs, removed_bed, removed_stone = [], 0.0, 0.0
    to_world = source.matrix_world
    world_points = [to_world @ vertex.co for vertex in source.data.vertices]
    opening_points = [local(point) for point in world_points]
    for face in source.data.polygons:
        ring = [opening_points[index] for index in face.vertices]
        if any(min(point[axis] for point in ring) >= extent or max(point[axis] for point in ring) <= -extent
               for axis, extent in enumerate((HALF_WIDTH, HALF_DEPTH))):
            continue
        corners = [world_points[index] for index in face.vertices]
        if area(ring) < 1e-8 or any(not BED_Z - 1e-6 <= point.z <= STONE_Z + 1e-6 for point in corners):
            continue
        kept = []
        for axis, extent in enumerate((HALF_WIDTH, HALF_DEPTH)):
            for sign in (-1, 1):
                ring, piece = split_at_edge(ring, axis, sign * extent, sign)
                kept.extend([piece[0], piece[i], piece[i + 1]] for i in range(1, len(piece) - 1)
                            if area([piece[0], piece[i], piece[i + 1]]) > 1e-9)
        cut_area = area(ring)
        if cut_area <= 1e-8:
            continue
        assert len(corners) == 3
        assert abs(area([local(point) for point in corners]) - cut_area - sum(map(area, kept))) < 1e-8
        repairs.append({"sourceFace": face.index, "sourceCorners": [list(point) for point in corners],
                        "material": source.data.materials[face.material_index].name,
                        "trianglesXY": [[world(*point) for point in triangle] for triangle in kept]})
        if all(abs(point.z - BED_Z) < 1e-6 for point in corners):
            removed_bed += cut_area
        else:
            removed_stone += cut_area
    return repairs, removed_bed, removed_stone


def make_grate():
    half_x, half_y = HALF_WIDTH - 0.002, HALF_DEPTH - 0.002
    rim, top, bottom = 0.026, STONE_Z, 0.014
    rectangles = [(-half_x, -half_y, half_x, half_y, bottom - 0.006, bottom)]
    for side in (-1, 1):
        left, right = sorted((side * half_x, side * (half_x - rim)))
        near, far = sorted((side * half_y, side * (half_y - rim)))
        rectangles.extend(((left, -half_y, right, half_y, bottom, top),
                           (-half_x + rim, near, half_x - rim, far, bottom, top)))
    for x in BAR_OFFSETS:
        rectangles.append((x - 0.01, -half_y + rim, x + 0.01, half_y - rim, top - 0.023, top))
    blocks = []
    for x0, y0, x1, y1, z0, z1 in rectangles:
        outline = [world(x0, y0), world(x0, y1), world(x1, y1), world(x1, y0)]
        blocks.append({"outlineXY": outline, "bottomZ": z0, "topZ": z1, "material": IRON,
                       "capTrianglesXY": [[outline[i] for i in face] for face in ((0, 1, 2), (0, 2, 3))]})
    return build_mesh({"addedObject": GRATE, "closedBodies": blocks, "materials": [IRON],
                       "triangles": 12 * len(blocks)})


def hit_height(obj, x, y):
    x, y = world(x, y)
    inverse = obj.matrix_world.inverted()
    hit, point, _, _ = obj.ray_cast(inverse @ Vector((x, y, 0.5)),
                                    inverse.to_3x3() @ Vector((0, 0, -1)), distance=1.0)
    return (obj.matrix_world @ point).z if hit else None


def verify_fit():
    paving, grate = (bpy.data.objects[name] for name in (REPLACEMENT, GRATE))
    bars = [(x, y) for x in BAR_OFFSETS for y in (-0.093, 0.0, 0.093)]
    slots = [((a + b) / 2, y) for a, b in zip(BAR_OFFSETS, BAR_OFFSETS[1:]) for y in (-0.093, 0.0, 0.093)]
    surround = [(x, y) for x in (-0.31, 0.0, 0.31) for y in (-0.195, 0.195)] + [(-0.31, 0), (0.31, 0)]
    assert all(abs(hit_height(grate, x, y) - STONE_Z) < 1e-6 for x, y in bars)
    assert all(abs(hit_height(grate, x, y) - 0.014) < 1e-6 for x, y in slots)
    assert all(hit_height(paving, x, y) is None for x, y in bars + slots)
    assert all(BED_Z - 1e-6 <= hit_height(paving, x, y) <= STONE_Z + 1e-6 for x, y in surround)
    assert all(hit_height(grate, x, y) is None for x, y in surround)
    return {"bars": len(BAR_OFFSETS), "barSamples": len(bars), "recessSamples": len(slots),
            "retainedStoneSamples": len(surround), "grateTopM": STONE_Z, "recessDepthM": 0.036}


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists() and sha(BASE) == BASE_SHA
    if bpy.data.filepath != str(BASE):
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    collection = bpy.data.collections[COLLECTION]
    source = collection.objects[PAVING]
    assert not source.hide_render and not source.modifiers and not source.data.has_custom_normals
    repairs, removed_bed, removed_stone = opening_repairs(source)
    opening_area = 4 * HALF_WIDTH * HALF_DEPTH
    assert len(repairs) <= 40 and abs(removed_bed - opening_area) < 1e-4, (len(repairs), removed_bed)
    assert 0.8 * opening_area <= removed_stone <= opening_area + 1e-4, removed_stone
    assert set((REPLACEMENT, GRATE)).isdisjoint(bpy.data.objects.keys())

    paving = source.copy()
    paving.data = source.data.copy()
    paving.name = paving.data.name = REPLACEMENT
    paving["originalObject"] = source.name
    paving["webGeometrySource"] = geometry_policy_name(source)
    collection.objects.link(paving)
    clip_paving(source, paving, {"repairs": repairs})
    grate = bpy.data.objects.new(GRATE, make_grate())
    collection.objects.link(grate)
    grate["reference"] = REFERENCE
    grate["scope"] = "Photograph-estimated position beside Old Curiosity Shop."
    for obj in (paving, grate):
        obj["destinationCollection"] = COLLECTION
    update_scene()
    fit = verify_fit()
    for mesh in (source.data, paving.data, grate.data):
        mesh.calc_loop_triangles()
    triangle_delta = len(paving.data.loop_triangles) + len(grate.data.loop_triangles) - len(source.data.loop_triangles)
    assert triangle_delta <= 240
    bpy.data.libraries.write(str(component), {paving, grate}, fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 299, "building": "SITE", "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "addedObjects": [paving.name, grate.name],
        "archivedObjects": [source.name], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in (paving, grate)},
        "replacementMaterialBindings": {obj.name: [material.name for material in obj.data.materials]
                                        for obj in (paving, grate)},
        "sourceHashes": {str(APPROACH_PHOTO.relative_to(ROOT)): sha(APPROACH_PHOTO)},
        "sourceURLs": [REFERENCE, "https://www.westminstertransportationservices.co.uk/projects/project_details.php?id=541"],
        "registeredCentreXY": list(CENTRE), "pavingFacesCut": len(repairs), "openingAreaM2": opening_area,
        "stoneAreaCutM2": removed_stone,
        "triangleDelta": triangle_delta, "fit": fit,
        "scope": "One photographed cast-iron inlet set into retained Yorkstone outside Old Curiosity Shop. Photograph upload October 2026, capture date and dimensions unverified.",
    })
    print("PORTSMOUTH_INLET", len(repairs), opening_area, triangle_delta, fit, flush=True)


if __name__ == "__main__":
    build()

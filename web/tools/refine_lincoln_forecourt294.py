"""Reconstruct the continuous aggregate forecourt outside the northwest park gate."""

import hashlib
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v293.blend"
BASE_SHA = "e4d072ce35ad01cc31acee1cd47d040378f79d3ebb7b5549db50e04215822302"
OUT = NATIVE / "lincoln-forecourt294"
CAPTURE = OUT / "native-surfaces.json"
PLAN = OUT / "forecourt-plan.json"
OWNER = "03_PUBLIC_REALM"
SOURCE = "STREET234_Mapped_asphalt_footways_deduplicated_with_contact_guard"
RETAINED = "SITE294_footways_outside_northwest_forecourt"
PAVING = "SITE294_lincoln_northwest_aggregate_forecourt"
FINISH = "SITE294_weathered_gray_aggregate"
GRADE = 0.024
FOUNDATION = -0.05
COLLAR = 0.52
PHOTO_FOLDER = "data/collections/lincoln-nw-lamps293/"
SOURCES = (
    PHOTO_FOLDER + "northwest-gate-2022-12-04.jpg",
    PHOTO_FOLDER + "approach-photo-2024.jpg",
    "result/blender/site_geometry.json",
)
# Near edge follows the accepted apron. The outer taper ends at the mapped
# junction of the approach and the existing paving-stone footway.
OUTLINE = (
    (-8.55, 5.29), (-6.3, 6.14), (6.7, 4.32), (8.75, 3.76),
    (9.24, 10.7), (9.05, 14.1), (9.63, 17.62), (8.312, 19.021),
    (7.492, 19.211), (6.241, 19.506), (4.32, 15.65), (1.66, 12.88),
    (-4.32, 10.5), (-8.81, 8.78),
)


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def import_native():
    import bpy

    sys.path.insert(0, str(ROOT / "web/tools"))
    from integrate_exterior_round194 import update_scene

    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    return bpy


def capture():
    bpy = import_native()
    from mathutils import Vector
    from integrate_exterior_round194 import object_fingerprint
    from refine_lincoln_northwest293 import ALONG, GATE, OUTWARD

    OUT.mkdir(parents=True, exist_ok=True)
    frame = [list(v) for v in (GATE, ALONG, OUTWARD)]
    envelope = [GATE + ALONG * x + OUTWARD * d for x, d in OUTLINE]
    low = [min(p[i] for p in envelope) - 1 for i in (0, 1)]
    high = [max(p[i] for p in envelope) + 1 for i in (0, 1)]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    original = bpy.data.objects[SOURCE]
    base_mesh = original.data
    uv_layers = list(base_mesh.uv_layers)
    assert len(uv_layers) == 1 and len(base_mesh.materials) == 1 and not original.modifiers
    base_mesh.calc_loop_triangles()
    assert all(normal.vector.z > .99999 for normal in base_mesh.corner_normals)
    native = [
        {"points": [list(original.matrix_world @ base_mesh.vertices[v].co) for v in face.vertices],
         "uv": [list(uv_layers[0].data[i].uv) for i in face.loops]}
        for face in base_mesh.loop_triangles
    ]
    assert all(abs(v[2] - GRADE) < .00001 for row in native for v in row["points"])
    preserved = []
    for obj in scene.objects:
        if obj == original or obj.type != "MESH" or obj.hide_render:
            continue
        if not any(c.name in ("00_SITE", OWNER) for c in obj.users_collection):
            continue
        tested = obj.evaluated_get(depsgraph)
        corners = [tested.matrix_world @ Vector(c) for c in tested.bound_box]
        if max(v.z for v in corners) < GRADE - .002 or min(v.z for v in corners) > .13:
            continue
        if any(max(v[i] for v in corners) < low[i] or min(v[i] for v in corners) > high[i] for i in (0, 1)):
            continue
        evaluated = tested.to_mesh()
        evaluated.calc_loop_triangles()
        for face in evaluated.loop_triangles:
            if face.normal.z < .8:
                continue
            points = [tested.matrix_world @ evaluated.vertices[v].co for v in face.vertices]
            if min(v.z for v in points) < GRADE - .002 or max(v.z for v in points) > .13:
                continue
            if any(max(v[i] for v in points) < low[i] or min(v[i] for v in points) > high[i] for i in (0, 1)):
                continue
            preserved.append({"owner": obj.name, "points": [list(v.xy) for v in points]})
        tested.to_mesh_clear()
    write(CAPTURE, {"baselineSha256": BASE_SHA, "frame": frame,
                   "footwayFingerprint": object_fingerprint(original), "uvName": uv_layers[0].name,
                   "footwayTriangles": native, "retainedGround": preserved})


def prepare_plan():
    from shapely import constrained_delaunay_triangles, orient_polygons
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union

    source = read(CAPTURE)
    assert source["baselineSha256"] == BASE_SHA
    gate, along, outward = source["frame"]

    def world(x, depth):
        return tuple(gate[i] + x * along[i] + depth * outward[i] for i in (0, 1))

    def triangles(shape, minimum_area=.000001):
        return [list(cell.exterior.coords)[:-1] for cell in orient_polygons(constrained_delaunay_triangles(shape)).geoms
                if cell.area > minimum_area]

    def interpolate_uv(q, uv, p):
        ax, ay = q[0]
        bx, by = q[1]
        cx, cy = q[2]
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        u = ((by - cy) * (p[0] - cx) + (cx - bx) * (p[1] - cy)) / det
        v = ((cy - ay) * (p[0] - cx) + (ax - cx) * (p[1] - cy)) / det
        return [u * uv[0][i] + v * uv[1][i] + (1 - u - v) * uv[2][i] for i in (0, 1)]

    outline = Polygon([world(*p) for p in OUTLINE])
    assert outline.is_valid
    existing = unary_union([Polygon(p["points"]) for p in source["retainedGround"]])
    patch = outline.difference(existing)
    retained = []
    clipped_faces, replaced_area = 0, 0.0
    for index, row in enumerate(source["footwayTriangles"]):
        points = [v[:2] for v in row["points"]]
        face = Polygon(points)
        intersection = face.intersection(patch)
        if intersection.area < .000001:
            retained.append({**row, "sourceIndex": index, "whole": True})
            continue
        clipped_faces += 1
        replaced_area += intersection.area
        for triangle in triangles(face.difference(patch)):
            retained.append({"points": [[*p, GRADE] for p in triangle],
                             "uv": [interpolate_uv(points, row["uv"], p) for p in triangle],
                             "sourceIndex": index, "whole": False})
    unchanged = unary_union([Polygon([p[:2] for p in row["points"]]) for row in retained])
    transition = outline.buffer(COLLAR, join_style=2).difference(outline).difference(existing.union(unchanged))
    top_geometry = triangles(patch)
    # Discard sub-pixel wedges at GIS intersections before lifting the collar.
    edge_geometry = triangles(transition, minimum_area=.00001)
    assert len(top_geometry) < 180 and len(edge_geometry) < 220
    actual_patch = unary_union([Polygon(t) for t in top_geometry])
    assert actual_patch.intersection(existing.union(unchanged)).area < .000002
    assert abs(actual_patch.area - patch.area) < .00001
    assert 60 < actual_patch.area < 220 and replaced_area > 9
    surface = [[[x, y, GRADE] for x, y in tri] for tri in top_geometry]
    surface.extend([[x, y, GRADE - (GRADE - FOUNDATION) * min(1, outline.distance(Point(x, y)) / COLLAR)]
                    for x, y in tri] for tri in edge_geometry)
    probes = []
    for depth in (6.9, 8, 9.25, 10.7, 12, 14, 16, 17.75):
        for offset in (-.65, 0, .65):
            p = world(depth * 7.492 / 19.211 + offset, depth)
            assert actual_patch.contains(Point(p)), (depth, offset)
            probes.append(p)
    write(PLAN, {
        "baselineSha256": BASE_SHA, "captureSha256": sha(CAPTURE), "sourceHashes": {p: sha(ROOT / p) for p in SOURCES},
        "footwayFingerprint": source["footwayFingerprint"], "uvName": source["uvName"],
        "retainedFootwayTriangles": retained, "aggregateTriangles": surface, "pathProbes": probes,
        "fit": {"aggregateAreaM2": round(actual_patch.area, 5), "retiledFootwayAreaM2": round(replaced_area, 5),
                "editedFootwayFaces": clipped_faces, "unchangedFootwayFaces": sum(r["whole"] for r in retained),
                "visualSurfaceTriangles": len(surface), "pathProbesAtExistingGrade": len(probes), "newImageTextures": 0},
    })


def aggregate_material(bpy):
    mat = bpy.data.materials.new(FINISH)
    mat.use_nodes = True
    mat.diffuse_color = (.317, .309, .281, 1)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = .89
    coords = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 25
    tones = nodes.new("ShaderNodeValToRGB")
    tones.color_ramp.elements[0].color = (.253, .246, .221, 1)
    tones.color_ramp.elements[1].color = (.385, .368, .336, 1)
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .32
    bump.inputs["Distance"].default_value = .0025
    links.new(coords.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], tones.inputs[0])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(tones.outputs["Color"], shader.inputs["Base Color"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def verify_fit():
    import bpy
    from mathutils import Vector
    from refine_sheffield_lamp292 import tree_for_object

    plan = read(PLAN)
    forecourt = tree_for_object(bpy.data.objects[PAVING])
    rest = tree_for_object(bpy.data.objects[RETAINED])
    for p in plan["pathProbes"]:
        position = Vector((*p, 0.35))
        hit = forecourt.ray_cast(position, Vector((0, 0, -1)), 0.55)[0]
        assert hit is not None and abs(hit.z - GRADE) < .000015
        assert rest.ray_cast(position, Vector((0, 0, -1)), 0.33)[0] is None
    return plan["fit"]


def build():
    bpy = import_native()
    from integrate_exterior_round194 import object_fingerprint
    from refine_portsmouth_exterior207 import material_fingerprint

    plan = read(PLAN)
    assert plan["captureSha256"] == sha(CAPTURE) and plan["baselineSha256"] == BASE_SHA
    assert all(sha(ROOT / p) == digest for p, digest in plan["sourceHashes"].items())
    original = bpy.data.objects[SOURCE]
    assert object_fingerprint(original) == plan["footwayFingerprint"]
    component = OUT / "component.blend"
    assert not component.exists()

    def make(name, triangles, uvs, material, collection):
        points = [p for tri in triangles for p in tri]
        indices = [(i, i + 1, i + 2) for i in range(0, len(points), 3)]
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], indices)
        mesh.materials.append(material)
        layer = mesh.uv_layers.new(name=plan["uvName"])
        for index, value in enumerate(uv for tri in uvs for uv in tri):
            layer.data[index].uv = value
        mesh.update()
        assert all(face.area > 1e-10 and face.normal.z > .6 for face in mesh.polygons)
        obj = bpy.data.objects.new(name, mesh)
        obj["destinationCollection"] = collection
        bpy.data.collections[collection].objects.link(obj)
        return obj

    finish = aggregate_material(bpy)
    old = plan["retainedFootwayTriangles"]
    rest = make(RETAINED, [row["points"] for row in old], [row["uv"] for row in old],
                original.data.materials[0], "00_SITE")
    rest["originalObject"] = SOURCE
    rest["webGeometrySource"] = original.get("webGeometrySource", SOURCE)
    surface = plan["aggregateTriangles"]
    paving = make(PAVING, surface, [[p[:2] for p in tri] for tri in surface], finish, OWNER)
    bpy.context.view_layer.update()
    objects = [rest, paving]
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "building": "SITE", "baselineSha256": BASE_SHA, "destinationCollection": OWNER,
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "sourceHashes": {**plan["sourceHashes"], str(PLAN.relative_to(ROOT)): sha(PLAN)},
        "addedObjects": [o.name for o in objects], "archivedObjects": [SOURCE], "changedObjects": [],
        "addedFingerprints": {o.name: object_fingerprint(o) for o in objects},
        "newMaterialGraphs": {finish.name: material_fingerprint(finish)},
        "replacementMaterialBindings": {o.name: [m.name for m in o.data.materials] for o in objects},
        "webGeometrySources": {rest.name: rest["webGeometrySource"]}, "fit": fit,
        "scope": "A single continuous granular forecourt from the stone apron to the mapped paved walkway junction. Cut the corresponding black footway strip only where replaced by the wide surface. The original mapped pedestrian centreline and its grade are retained.",
        "limitations": "The aggregate colour, shoulder widths and low perimeter blend are inferred from photographed material continuity and existing GIS geometry rather than a resurfacing survey or dated product specification.",
    })
    print("LINCOLN294_FORECOURT_SAVED", fit, flush=True)


def review():
    bpy = import_native()
    from mathutils import Vector
    from integrate_exterior_round194 import object_fingerprint
    from refine_lincoln_northwest293 import ALONG, OUTWARD
    from review_old_houghton286 import review_scene

    audit = read(OUT / "audit.json")
    path = ROOT / audit["componentPath"]
    assert sha(path) == audit["componentSha256"]
    scene = review_scene(bpy.data.collections[OWNER], {"frame": {"right": list(ALONG), "outward": list(OUTWARD)}})
    scene.collection.children.link(bpy.data.collections["00_SITE"])
    scene.camera.data.type = "PERSP"
    scene.camera.data.sensor_fit = "VERTICAL"
    scene.camera.data.lens = scene.camera.data.sensor_height / (2 * math.tan(math.radians(46) / 2))
    scene.camera.location = Vector((-120.040512, 220.687704, 6.5))
    target = Vector((-104.548086, 211.468988, 2.0))
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = 920, 715

    def render(phase):
        image = OUT / f"{phase}-forecourt.png"
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return str(image.relative_to(ROOT)), sha(image)

    before = render("before")
    with bpy.data.libraries.load(str(path), link=False) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        for index, material in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[material]
        bpy.data.collections[obj["destinationCollection"]].objects.link(obj)
    source = bpy.data.objects[SOURCE]
    source.hide_render = True
    source.hide_set(True)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(o) == audit["addedFingerprints"][o.name] for o in selected.objects)
    assert verify_fit() == audit["fit"]
    after = render("after")
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-lincoln-forecourt", "freshBlenderProcess": True, "baselineSha256": BASE_SHA,
        "componentSha256": sha(path), "fit": audit["fit"], "views": dict((before, after)),
    })


if __name__ == "__main__":
    prepare_plan()

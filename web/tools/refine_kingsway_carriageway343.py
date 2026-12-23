"""Close two verified breaks in the existing Kingsway carriageway mesh."""

import json
from math import hypot
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v342-verified/LSE_campus_detailed_v342.blend"
BASE_SHA = "ecc01d717fcb568d42598501f91248fb1de5bbc0577b5c27f4d3418716ed4c02"
BASE_PROOF = BASE.parent / "stage342"
NATIVE = BASE.parent.with_name("v343-verified")
OUTPUT = NATIVE / "stage343"
DESTINATION = NATIVE / "LSE_campus_detailed_v343.blend"
COMPONENT = OUTPUT / "kingsway/component.blend"
AUDIT = COMPONENT.with_name("audit.json")
COLLECTION = "00_SITE"
ROAD = "STREET227_Asphalt_clipped_beneath_retained_stone"
REPLACEMENT = "SITE343_Continuous_Kingsway_carriageway"
LEVEL = .024
MIN_TRIANGLE_WIDTH = .00002
PYTHON = Path("/opt/anaconda3/envs/MachineLearning/bin/python")
SOURCE_ROADS = ROOT / "data/collections/streets/derived/roads.geojson"

# Existing road-edge vertices at the mouth and tip of the eastern notch,
# registered on the native XY plane. The second opening is a closed ring.
NOTCH_CONTROLS = ((-58.3783989, -107.3040009), (-63.2167015, -109.3066025), (-58.3030014, -107.4969025))
WITNESSES = (
    (-60.97898, -108.41950), (-61.54469, -108.64570), (-62.10279, -108.84721),
    (-69.86620, -113.82633), (-70.06334, -113.32092), (-69.84170, -114.33407),
)
FOOTWAY = ("SITE217_mapped_footway_edge", "SITE316_footway_outside_Grange_Court")


def planar_geometry(faces):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    shapes = [Polygon(vertices) for vertices in faces]
    return unary_union([shape for shape in shapes if shape.is_valid and shape.area > 1e-12])


def study_geometry(record):
    from shapely import constrained_delaunay_triangles, get_parts, orient_polygons
    from shapely.geometry import Point, Polygon
    from shapely.ops import nearest_points, unary_union

    road = planar_geometry(record["road"])
    assert all(not road.covers(Point(position)) for position in WITNESSES)
    nearby_surfaces = planar_geometry(record["atGradeFootway"])
    mouth = []
    for point in NOTCH_CONTROLS:
        known = Point(point)
        registered = nearest_points(road.boundary, known)[0]
        assert registered.distance(known) < .00003
        mouth.append((registered.x, registered.y))
    footprint = Polygon(mouth)
    assert .53 < footprint.area < .55
    notch = footprint.difference(road).difference(nearby_surfaces)
    holes = [Polygon(ring) for part in get_parts(road) if part.geom_type == "Polygon" for ring in part.interiors]
    interior, = [hole for hole in holes if all(hole.contains(Point(point)) for point in WITNESSES[3:])]
    interior = interior.difference(nearby_surfaces)
    assert all(notch.contains(Point(point)) for point in WITNESSES[:3])
    assert .29 < notch.area < .30 and 3.84 < interior.area < 3.87
    gaps = [notch, interior]

    triangles, samples = [], list(WITNESSES)
    for gap in gaps:
        pieces = constrained_delaunay_triangles(orient_polygons(gap))
        clear = gap.buffer(-.002)
        for triangle in get_parts(pieces):
            shell = orient_polygons(triangle)
            corners = list(shell.exterior.coords)[:-1]
            longest = max(hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(corners, corners[1:] + corners[:1]))
            if 2 * triangle.area < MIN_TRIANGLE_WIDTH * longest:
                continue
            triangles.append(corners)
            centre = shell.centroid
            for corner in corners:
                for fraction in (.15, .46, .78):
                    x = centre.x + (corner[0] - centre.x) * fraction
                    y = centre.y + (corner[1] - centre.y) * fraction
                    if clear.contains(Point(x, y)):
                        samples.append((x, y))

    target = unary_union(gaps)
    union = planar_geometry(triangles)
    separation = target.symmetric_difference(union).area
    assert separation < .00002
    assert union.intersection(road).area < 1e-8
    report = {"areasSquareMetres": [round(gap.area, 5) for gap in gaps],
              "belowPrecisionSquareMetres": round(separation, 8),
              "triangles": triangles, "probePoints": sorted(set(samples))}
    if "installedFaces" in record:
        installation = planar_geometry(record["installedFaces"])
        residual = installation.symmetric_difference(target).area
        overlap = installation.intersection(road).area
        assert max(residual, overlap) < .00025, (residual, overlap)
        report["float32CoverageErrorSquareMetres"] = round(residual, 8)
        report["float32OverlapSquareMetres"] = round(overlap, 8)
    return report


def geometry_plan(record):
    worker = ("import json,sys; from refine_kingsway_carriageway343 import study_geometry;"
              "json.dump(study_geometry(json.load(sys.stdin)),sys.stdout)")
    proc = subprocess.run([str(PYTHON), "-B", "-c", worker], cwd=ROOT / "web/tools",
                          input=json.dumps(record), text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr)
    return json.loads(proc.stdout)


def object_faces(obj):
    vertices = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    return [tuple(tuple(vertices[index]) for index in face.vertices) for face in obj.data.polygons]


def at_grade(faces):
    return [[point[:2] for point in face] for face in faces if all(abs(point[2] - LEVEL) < .000003 for point in face)]


def geometry_inputs(original):
    import bpy

    return {"road": at_grade(object_faces(original)),
            "atGradeFootway": [face for name in FOOTWAY for face in at_grade(object_faces(bpy.data.objects[name]))]}


def author(original, plan):
    import bmesh
    import bpy
    from mathutils import Matrix

    from integrate_exterior_round194 import geometry_policy_name

    assert original.matrix_world == Matrix.Identity(4) and len(original.data.materials) == 1
    result = original.copy()
    result.data = original.data.copy()
    result.name = result.data.name = REPLACEMENT
    result["originalObject"] = ROAD
    result["webGeometrySource"] = geometry_policy_name(original)
    result["destinationCollection"] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(result)

    mesh = bmesh.new()
    mesh.from_mesh(result.data)
    existing = {(round(vertex.co.x, 5), round(vertex.co.y, 5)): vertex for vertex in mesh.verts
                if abs(vertex.co.z - LEVEL) < .000003}
    uv_layers = list(mesh.loops.layers.uv.values())
    for triangle in plan["triangles"]:
        vertices = []
        for x, y in triangle:
            key = round(x, 5), round(y, 5)
            if key not in existing:
                existing[key] = mesh.verts.new((x, y, LEVEL))
            vertices.append(existing[key])
        assert len(set(vertices)) == 3
        face = mesh.faces.new(vertices)
        face.normal_update()
        assert face.normal.z > .9999 and face.calc_area() > 1e-9
        for loop in face.loops:
            for layer in uv_layers:
                loop[layer].uv = loop.vert.co.xy
    mesh.to_mesh(result.data)
    mesh.free()
    result.data.update()
    return result


def verify_fit():
    import bmesh
    import bpy
    from mathutils import Vector

    from refine_51l_lincoln_fanlights320 import face_signatures
    from refine_stc_entrance294 import ray_tree

    original, corrected = (bpy.data.objects[name] for name in (ROAD, REPLACEMENT))
    assert original.hide_render and not corrected.hide_render
    meshes = [bmesh.new(), bmesh.new()]
    for editor, obj in zip(meshes, (original, corrected), strict=True):
        editor.from_mesh(obj.data)
    signatures = [face_signatures(mesh) for mesh in meshes]
    assert signatures[0] <= signatures[1], "An earlier face or UV was changed"
    for mesh in meshes:
        mesh.free()
    inputs = geometry_inputs(original)
    native_faces = object_faces(corrected)
    inputs["installedFaces"] = at_grade(native_faces[len(original.data.polygons):])
    plan = geometry_plan(inputs)
    assert len(inputs["installedFaces"]) == len(plan["triangles"])

    old_tree, new_tree = (ray_tree(obj) for obj in (original, corrected))
    for x, y in plan["probePoints"]:
        start = Vector((x, y, .2))
        down = Vector((0, 0, -1))
        assert old_tree.ray_cast(start, down, .30)[0] is None
        hit, normal, _, _ = new_tree.ray_cast(start, down, .30)
        assert hit and normal.z > .9999 and abs(hit.z - LEVEL) < .000004, (x, y)
    return {key: value for key, value in plan.items() if key not in ("triangles", "probePoints")} | {
        "originalAsphaltFacesPreserved": len(original.data.polygons),
        "addedTriangles": len(plan["triangles"]), "groundProbes": len(plan["probePoints"]),
        "addedTextures": 0,
    }


def accepted():
    from integrate_campus284 import read, sha

    audit, previous, proof = (read(path) for path in (AUDIT, BASE_PROOF / "building-refinement.json",
                                                     BASE_PROOF / "independent-verification.json"))
    assert audit["baselineSha256"] == previous["sourceModelSha256"] == proof["sourceModelSha256"] == sha(BASE) == BASE_SHA
    assert audit["componentSha256"] == sha(COMPONENT)
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    rooms = previous["retainedIndependentRooms"] + previous["independentRooms"]
    assert {room["collection"] for room in rooms} == proof["retainedIndependentRooms"].keys() | proof["newIndependentRooms"].keys()
    return audit, previous, rooms


def build():
    import bpy

    from integrate_campus284 import read, sha, write
    from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
    from refine_portsmouth_exterior207 import material_fingerprint

    assert sha(BASE) == BASE_SHA and not DESTINATION.exists() and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    source = bpy.data.objects[ROAD]
    corrected = author(source, geometry_plan(geometry_inputs(source)))
    source.hide_render = True
    set_layer_hidden(source, True)
    update_scene()
    fit = verify_fit()
    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {corrected}, fake_user=True, compress=True)
    write(AUDIT, {
        "version": 343, "building": "SITE", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": COMPONENT.relative_to(ROOT).as_posix(),
        "componentSha256": sha(COMPONENT), "archivedObjects": [ROAD], "changedObjects": [],
        "addedObjects": [corrected.name], "addedFingerprints": {corrected.name: object_fingerprint(corrected)},
        "replacementMaterialBindings": {corrected.name: list(corrected.data.materials.keys())},
        "reusedMaterialGraphs": {mat.name: material_fingerprint(mat) for mat in corrected.data.materials},
        "sourceHashes": {path.relative_to(ROOT).as_posix(): sha(path) for path in (Path(__file__), SOURCE_ROADS)},
        "scope": "Close an internal asphalt opening and a narrow open notch between the existing Kingsway carriageway edges.",
        "limitations": ["Matches the saved road grade and edges. No survey of current kerb dimensions or lane markings."],
        "diagnosticWitnesses": WITNESSES, "fit": fit,
    })
    print("KINGSWAY343", fit, flush=True)
    audit, previous, rooms = accepted()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, baseline_proof=BASE_PROOF, version=343,
              reports=[("SITE", AUDIT.relative_to(ROOT).as_posix(), COLLECTION)], scope=audit["scope"])
    record = read(OUTPUT / "building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = rooms
    write(OUTPUT / "building-refinement.json", record)


def verify_campus():
    from types import SimpleNamespace
    from integrate_campus299 import verify_model_integration

    audit, _, rooms = accepted()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, [("SITE", SimpleNamespace(verify_fit=verify_fit), None)],
                             {"SITE": audit}, protected_independent_rooms=rooms)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    build()

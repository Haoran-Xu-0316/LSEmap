"""Reconnect the photographed Clement's Inn asphalt apron to the retained footway."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v317-verified/LSE_campus_detailed_v317.blend"
BASE_SHA = "8ad88d34eec219d8848bee30780f89429494ef9a60d2d9636f669b58fceac707"
SITE = ROOT / "result/blender/site_geometry.json"
PHOTO = ROOT / "data/collections/streets/raw/public_realm_strategy_2022.pdf"
OUT = ROOT / "result/blender/public-passage318"
COMPONENT = OUT / "component.blend"
SCENE = "00_CAMPUS_COMPLETE"
COLLECTION = "00_SITE"
PATCH = "SITE318_Clements_Inn_asphalt_apron"
DATUM = "SITE216_Expanded_flat_map_datum"
ROAD = "STREET227_Asphalt_clipped_beneath_retained_stone"
PLANTERS = "PAN_FORECOURT256_stone_planter_seating"
CONTROLS = (ROAD, "SITE316_footway_outside_Grange_Court", "SITE217_mapped_footway_edge", PLANTERS)
GRADE = .024
PROBE_Z = .116
DOWN = Vector((0, 0, -1))

# The survey gives the route length. The lateral return is fitted to the model's
# surviving footway and planter frontage from the photograph, not a surveyed plan.
OUTLINE = ((1.35, 1.62), (25.85, 1.62), (25.85, 2.68), (23.25, 3.79),
           (17.10, 4.79), (14.15, 6.33), (10.15, 6.30), (7.70, 5.43),
           (4.30, 4.42), (1.35, 2.45))

SOURCES = [
    {"title": "LSE Public Realm Strategy, pp.22–23 and appendix C, p.8",
     "url": "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/2022-LSE-Public-Realm-Strategy.pdf#page=12",
     "observed": "The 2021 photographs show a broad asphalt forecourt around the planters and the stone flight above the approach."},
    {"title": "AccessAble Route Plan 3, September 2025 survey",
     "url": "https://www.accessable.co.uk/london-school-of-economics/access-guides/route-plan-3-pankhurst-house-fawcett-house-pethick-lawrence-house-to-the-lionel-robbins-building",
     "observed": "The PAN/FAW approach continues on uneven tarmac for about 25m towards the lift and steps."},
]


class Approach:
    def __init__(self):
        way = next(row for row in read(SITE)["roads"] if row["id"] == "way/23659750")
        assert way["properties"]["name"] == "Clement's Inn"
        self.origin, end = map(Vector, way["geometry"]["coordinates"][:2])
        self.axis = (end - self.origin).normalized()
        self.cross = Vector((self.axis.y, -self.axis.x))

    def local(self, point):
        delta = point.xy - self.origin
        return Vector((delta.dot(self.axis), delta.dot(self.cross)))

    def world(self, point, z):
        return (self.origin + self.axis * point[0] + self.cross * point[1]).to_3d() + Vector((0, 0, z))


def campus():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def signed_area(points):
    return sum(a.cross(b) for a, b in zip(points, points[1:] + points[:1])) / 2


def occupied_faces(frame):
    """Collect projected faces touching the target grade and planter foundations."""
    collections = (COLLECTION, "CBG_EXTERIOR", "PAN_EXTERIOR", "FAW_EXTERIOR", "PEL_EXTERIOR")
    objects = {obj for name in collections for obj in bpy.data.collections[name].all_objects}
    for obj in sorted(objects, key=lambda obj: obj.name):
        if obj.name in (DATUM, PATCH) or obj.type != "MESH" or obj.hide_render or obj.hide_get():
            continue
        bounds = [obj.matrix_world @ Vector(point) for point in obj.bound_box]
        if min(p.z for p in bounds) > PROBE_Z or max(p.z for p in bounds) < -.0501:
            continue
        local_bounds = [frame.local(p) for p in bounds]
        if not in_approach(local_bounds):
            continue
        world = [obj.matrix_world @ v.co for v in obj.data.vertices]
        obj.data.calc_loop_triangles()
        for tri in obj.data.loop_triangles:
            corners = [world[i] for i in tri.vertices]
            low, high = min(p.z for p in corners), max(p.z for p in corners)
            if obj.name != PLANTERS and (low > PROBE_Z or high < GRADE-.012):
                continue
            points = [frame.local(p) for p in corners]
            if in_approach(points) and abs(signed_area(points)) > 1e-8:
                yield points


def in_approach(points):
    return (min(p.x for p in points) <= 25.86 and max(p.x for p in points) >= 1.34
            and min(p.y for p in points) <= 6.34 and max(p.y for p in points) >= 1.61)


def contains(point, polygon):
    x, y = point
    crossings = 0
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if (a.y > y) != (b.y > y) and x < a.x + (b.x-a.x)*(y-a.y)/(b.y-a.y):
            crossings += 1
    return crossings % 2 == 1


def open_area(frame):
    # Keep every surveyed boundary in the triangulation. Repeated edges from
    # merged site meshes can produce ambiguous face IDs; classify each resulting
    # cell against the original footprint and each actual obstruction instead.
    outline, occupied = list(map(Vector, OUTLINE)), list(occupied_faces(frame))
    points, faces = [], []
    for polygon in (outline, *occupied):
        if signed_area(polygon) < 0:
            polygon.reverse()
        faces.append(tuple(range(len(points), len(points) + len(polygon))))
        points.extend(polygon)
    out_points, _, out_faces, *_ = delaunay_2d_cdt(points, [], faces, 0, .00001)
    triangles = []
    for indices in out_faces:
        a, b, c = (out_points[i] for i in indices)
        center = (a+b+c)/3
        if abs(signed_area((a,b,c))) > .000001 and contains(center, outline) and not any(
            contains(center, obstacle) for obstacle in occupied
        ):
            triangles.append((a,b,c))
    assert triangles
    return triangles


def surface_hit(scene, graph, frame, point):
    hit, p, normal, _, obj, _ = scene.ray_cast(graph, frame.world(point, PROBE_Z), DOWN, distance=.25)
    assert hit and (normal.z > .995 or obj.name == PLANTERS), (tuple(point), obj.name if hit else None)
    return obj.name, p.z


def verify_fit(frame, triangles, installed):
    scene = campus()
    graph = bpy.context.evaluated_depsgraph_get()
    expected, level = (PATCH, GRADE) if installed else (DATUM, -.05)
    count = 0
    for a, b, c in triangles:
        weights = ((1/3, 1/3, 1/3),) if abs(signed_area((a, b, c))) < .0002 else (
            (1/3, 1/3, 1/3), (.65, .15, .20), (.14, .65, .21), (.16, .17, .67))
        for la, lb, lc in weights:
            point = la*a + lb*b + lc*c
            owner, height = surface_hit(scene, graph, frame, point)
            assert owner == expected and abs(height - level) < .00004, (
                tuple(point), owner, height, tuple(tuple(p) for p in (a, b, c)), signed_area((a, b, c)),
            )
            count += 1
    connected = 0
    if installed:
        for sample in range(90):
            station = 2.25 + sample * .253
            for offset in (1.45, 2.55, 2.80):
                owner, height = surface_hit(scene, graph, frame, (station, offset))
                # One previously retained planter occupies a corner of the narrow stone strip.
                if owner == PLANTERS:
                    continue
                assert owner in (*CONTROLS, PATCH) and abs(height - GRADE) < .00004, (station, offset, owner, height)
                connected += 1
    return count, connected


def create_patch(frame, triangles):
    material, = bpy.data.objects[ROAD].data.materials
    indices, faces = {}, []
    for tri in triangles:
        xyz = [frame.world(point, GRADE) for point in reversed(tri)]
        if (xyz[1]-xyz[0]).cross(xyz[2]-xyz[0]).z < 0:
            xyz.reverse()
        faces.append([indices.setdefault(tuple(p), len(indices)) for p in xyz])
    vertices = list(indices)
    mesh = bpy.data.meshes.new(PATCH)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.update()
    assert all(polygon.normal.z > .999 for polygon in mesh.polygons)
    uv = mesh.uv_layers.new(name=bpy.data.objects[ROAD].data.uv_layers.active.name)
    for loop in mesh.loops:
        uv.data[loop.index].uv = mesh.vertices[loop.vertex_index].co.xy
    obj = bpy.data.objects.new(PATCH, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj, material


def camera(frame):
    position = frame.world((25.55, .25), 5.9)
    target = frame.world((9.3, 2.92), .26)
    return {"blenderPosition": list(position), "blenderTarget": list(target),
            "position": [position.x, position.z, -position.y], "target": [target.x, target.z, -target.y], "fov": 48}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus()
    frame = Approach()
    triangles = open_area(frame)
    before_count, _ = verify_fit(frame, triangles, False)
    control_digests = {name: object_fingerprint(bpy.data.objects[name]) for name in CONTROLS}
    obj, material = create_patch(frame, triangles)
    count, connected = verify_fit(frame, triangles, True)
    assert before_count == count and connected > 252
    square_metres = sum(face.area for face in obj.data.polygons)
    assert 35 < square_metres < 85 and len(triangles) < 240
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), {obj}, fake_user=True, compress=True)
    view = camera(frame)
    write(OUT / "audit.json", {
        "version": 318, "building": "SITE", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha(COMPONENT), "addedObjects": [PATCH], "archivedObjects": [],
        "changedObjects": [], "addedFingerprints": {PATCH: object_fingerprint(obj)},
        "replacementMaterialBindings": {PATCH: [material.name]}, "newMaterialGraphs": {},
        "reusedMaterialGraphs": {material.name: material_fingerprint(material)},
        "protectedFingerprints": control_digests, "sources": SOURCES,
        "sourceHashes": {str(p.relative_to(ROOT)): sha(p) for p in (SITE, PHOTO)},
        "scope": "Lower Clement's Inn tarmac apron beside PAN/FAW, joined to the existing stone footway and road grade.",
        "limitations": "The lateral edge is fitted from photographs and native geometry. The lift, steps and unavailable surveyed grades remain outside this model change.",
        "fit": {"approachLengthM": 24.5, "pavedAreaM2": round(square_metres, 4),
                "nativeRoadGradeM": GRADE, "newTriangles": len(triangles), "newImageTextures": 0,
                "baselineBareDatumProbes": before_count, "installedAsphaltProbes": count, "routeProbes": connected,
                "gradeOverlapM2": 0.0},
        "camera": view, "gallerySuggestions": [{"code": "PAN", "name": "clements-inn-approach",
               "label": "Clement’s Inn沥青步道", "view": {key: view[key] for key in ("position", "target", "fov")}}],
    })
    print("CLEMENTS_APRON318_SAVED", square_metres, len(triangles), flush=True)


def render_comparison(view, patch):
    source = campus()
    scene = bpy.data.scenes.new("Clement's Inn apron review")
    target = Vector(view["blenderTarget"])
    for obj in source.objects:
        if obj.type == "MESH" and not obj.hide_render:
            corners = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
            if all(min(p[i] for p in corners) < target[i]+26 and max(p[i] for p in corners) > target[i]-26 for i in (0, 1)):
                scene.collection.objects.link(obj)
    cam = bpy.data.objects.new("Approach review camera", bpy.data.cameras.new("Approach review lens"))
    cam.location = view["blenderPosition"]
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.sensor_fit = "VERTICAL"
    cam.data.angle_y = math.radians(view["fov"])
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 900, 680, 100
    views = {}
    for label, hidden in (("before", True), ("after", False)):
        patch.hide_render = hidden
        path = OUT / f"{label}-clements-approach.png"
        scene.render.filepath = str(path)
        bpy.context.window.scene = scene
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    audit = read(OUT / "audit.json")
    assert sha(BASE) == BASE_SHA == audit["baselineSha256"] and sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus()
    frame = Approach()
    triangles = open_area(frame)
    assert verify_fit(frame, triangles, False)[0] == audit["fit"]["baselineBareDatumProbes"]
    with bpy.data.libraries.load(str(COMPONENT)) as (available, output):
        assert available.objects == [PATCH]
        output.objects = [PATCH]
    patch, = output.objects
    material_name, = audit["replacementMaterialBindings"][PATCH]
    patch.data.materials[0] = bpy.data.materials[material_name]
    bpy.data.collections[COLLECTION].objects.link(patch)
    assert object_fingerprint(patch) == audit["addedFingerprints"][PATCH]
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in audit["protectedFingerprints"].items())
    assert verify_fit(frame, triangles, True) == (audit["fit"]["installedAsphaltProbes"], audit["fit"]["routeProbes"])
    assert abs(sum(face.area for face in patch.data.polygons) - audit["fit"]["pavedAreaM2"]) < .0001
    views = render_comparison(audit["camera"], patch)
    write(OUT / "fresh-process-verification.json", {"status": "passed-clements-asphalt-apron-reopen",
          "freshBlenderProcess": True, "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"],
          "fit": audit["fit"], "views": views})
    print("CLEMENTS_APRON318_REOPENED", audit["fit"], flush=True)


if __name__ == "__main__":
    build()

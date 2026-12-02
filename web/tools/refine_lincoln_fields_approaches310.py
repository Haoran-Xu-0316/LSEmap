"""Rebuild the photographed tactile landings and beacons at two retained zebra crossings."""

import math
import sys
from dataclasses import dataclass
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


BASE = ROOT / "result/blender/v309-verified/LSE_campus_detailed_v309.blend"
BASE_SHA = "f4e1cfc0eb15b33a9888016b651ea20dffee5ae9d54ae986f603a914f7fd2f4b"
OUT = ROOT / "result/blender/lincolns-inn-fields310"
COMPONENT = OUT / "component.blend"
SOURCES = ROOT / "data/collections/lincolns-inn-fields310/sources.json"
CAMPUS = "00_CAMPUS_COMPLETE"
REALM = "03_PUBLIC_REALM"
ASPHALT = "STREET227_Asphalt_clipped_beneath_retained_stone"
PAINT_SOURCES = ("SITE288_Sardinia_street_five_zebra_stripes",
                 "SITE304_Lincoln_southwest_park_approach_zebra_bands")
CROSSINGS = ("way/1337628689", "way/1337628686")
KERBS = (("node/12372898808", "node/9659628706"),
         ("node/12372898805", "node/9620045684"))
PROTECTED = (ASPHALT, *PAINT_SOURCES, "SITE217_mapped_footway_body",
             "SITE217_mapped_footway_edge", "SITE294_footways_outside_northwest_forecourt",
             "SITE216_Expanded_flat_map_datum", "PARK211_perimeter_posts",
             "PARK211_perimeter_rails", "PARK211_perimeter_vertical_bars")
LANDINGS = "SITE310_Lincoln_fields_Yorkstone_landings"
TACTILE = "SITE310_Lincoln_fields_red_tactile_slabs"
BEACONS = "SITE310_Lincoln_fields_crossing_beacons"
ZIGZAGS = "SITE310_Sardinia_west_zigzags"
OBJECTS = (LANDINGS, TACTILE, BEACONS, ZIGZAGS)
STONE = tuple(f"SITE_V47_yorkstone_{number}.001" for number in range(3))
IRON = "SITE_V47_iron"
WHITE = "COURTS212_white_tennis_paint"
RED = "SITE310_muted_tactile_terracotta"
AMBER = "SITE310_amber_beacon_globe"
NEW_MATERIALS = (RED, AMBER)
ROAD_Z, LANDING_Z, TACTILE_Z, PAINT_Z = .024, .0253, .0281, .0258
UP = Vector((0, 0, 1))
CURB_STATIONS = (-2.05, -1.7, -1.3, -.65, 0., .65, 1.3, 1.7, 2.05)


class MeshBatch:
    """Accumulate small items into one material-batched scene mesh."""

    def __init__(self, name):
        self.name = name
        self.vertices = []
        self.faces = []
        self.materials = []
        self.face_materials = []
        self.smooth = []

    def append(self, vertices, faces, material, smooth=False):
        if material not in self.materials:
            self.materials.append(material)
        offset, slot = len(self.vertices), self.materials.index(material)
        self.vertices.extend(vertices)
        for face in faces:
            self.faces.append(tuple(offset + i for i in face))
            self.face_materials.append(slot)
            self.smooth.append(smooth)

    def prism(self, ring, bottom, top, material):
        if (ring[1] - ring[0]).cross(ring[-1] - ring[0]).z < 0:
            ring = list(reversed(ring))
        vertices = [Vector((p.x, p.y, z)) for z in (bottom, top) for p in ring]
        count = len(ring)
        faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
        faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
        self.append(vertices, faces, material)

    def profile(self, centre, rings, sides, material, cap=True, smooth=True):
        vertices = []
        for height, radius in rings:
            for sector in range(sides):
                angle = 2 * math.pi * sector / sides
                vertices.append(centre + Vector((radius * math.cos(angle), radius * math.sin(angle), height)))
        faces = []
        for row in range(len(rings) - 1):
            for sector in range(sides):
                start, stop = row * sides, (row + 1) * sides
                following = (sector + 1) % sides
                faces.append((start + sector, start + following, stop + following, stop + sector))
        if cap:
            faces.append(tuple(reversed(range(sides))))
        faces.append(tuple(range(len(vertices) - sides, len(vertices))))
        self.append(vertices, faces, material, smooth=smooth)

    def finish(self):
        mesh = bpy.data.meshes.new(self.name + "_mesh")
        mesh.from_pydata(self.vertices, [], self.faces)
        for name in self.materials:
            mesh.materials.append(bpy.data.materials[name])
        uv = mesh.uv_layers.new(name="MetricUV")
        for polygon, slot, smooth in zip(mesh.polygons, self.face_materials, self.smooth):
            polygon.material_index, polygon.use_smooth = slot, smooth
            for index in polygon.loop_indices:
                uv.data[index].uv = mesh.vertices[mesh.loops[index].vertex_index].co.xy
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.data.collections[REALM].objects.link(obj)
        obj["destinationCollection"] = REALM
        obj["sourceCrossings"] = ",".join(CROSSINGS)
        obj["dimensionStatus"] = "Estimated details attached to retained mapped crossings and verified native asphalt"
        return obj


def activate():
    scene = bpy.data.scenes[CAMPUS]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()


def checked_sources():
    refs = read(SOURCES)["references"]
    hashes = {row["path"]: row["sha256"] for row in refs if "path" in row}
    assert all(sha(ROOT / path) == digest for path, digest in hashes.items())
    return refs, hashes | {str(SOURCES.relative_to(ROOT)): sha(SOURCES)}


def plan_crossings():
    paths = read(ROOT / "result/blender/site_geometry.json")["roads"]
    ways = {row["id"]: row for row in paths if row["id"] in CROSSINGS}
    roads = read(ROOT / "data/collections/streets/derived/roads.geojson")["features"]
    raw = {row["id"]: row for row in roads if row["id"] in CROSSINGS}
    records = read(ROOT / "data/collections/streets/derived/street_objects.geojson")["features"]
    kerbs = {row["id"]: row for row in records if row["id"] in sum(KERBS, ())}
    frames = []
    for key, ends in zip(CROSSINGS, KERBS):
        way = raw[key]
        assert way["properties"]["crossing:markings"] == "zebra"
        for end, coordinate in zip(ends, way["geometry"]["coordinates"][::2]):
            assert kerbs[end]["geometry"]["coordinates"] == coordinate
            assert kerbs[end]["properties"]["kerb"] == "lowered"
        first, centre, last = [Vector((*xy, 0)) for xy in ways[key]["geometry"]["coordinates"]]
        along = (last - first).normalized()
        frames.append((centre, along, UP.cross(along), (-(first - centre).dot(along), (last - centre).dot(along))))
    return frames


class RoadSurface:
    def __init__(self):
        obj = bpy.data.objects[ASPHALT]
        vertices = [obj.matrix_world @ point.co for point in obj.data.vertices]
        self.tree = BVHTree.FromPolygons(vertices, [tuple(face.vertices) for face in obj.data.polygons])

    def supports(self, point):
        hit, normal, _, _ = self.tree.ray_cast(point + UP * .24, -UP, .30)
        return hit is not None and abs(hit.z - ROAD_Z) < .00006 and normal.z > .99

    def edge(self, centre, outward, lateral, offset):
        start = centre + lateral * offset
        low, high = 1.7, 5.3
        assert self.supports(start + outward * low)
        assert not self.supports(start + outward * high)
        for _ in range(16):
            mid = (low + high) / 2
            if self.supports(start + outward * mid):
                low = mid
            else:
                high = mid
        return (low + high) / 2


@dataclass
class Landing:
    centre: Vector
    outward: Vector
    lateral: Vector
    kerb_station: float
    edges: list[float]
    beacon_offset: float

    def road_edge(self, offset):
        for index, (a, b) in enumerate(zip(CURB_STATIONS, CURB_STATIONS[1:])):
            if a <= offset <= b:
                ratio = (offset - a) / (b - a)
                return (1 - ratio) * self.edges[index] + ratio * self.edges[index + 1]
        raise ValueError(offset)

    def point(self, offset, depth, z=0):
        return (self.centre + self.outward * (self.road_edge(offset) + depth)
                + self.lateral * offset + UP * z)

    def back_corner(self, offset):
        return (self.centre + self.outward * (self.kerb_station + .46)
                + self.lateral * offset * .44)

    def stone_point(self, offset, row):
        if row <= 1:
            return self.point(offset, -.007 + row * 1.087)
        return self.point(offset, 1.08).lerp(self.back_corner(offset), row - 1)

    def beacon_point(self):
        return self.point(self.beacon_offset, .46, LANDING_Z)


def registered_landings(frames, road):
    landings = []
    for centre, along, lateral, ends in frames:
        for sign, distance in zip((-1, 1), ends):
            outward = along * sign
            edges = [road.edge(centre, outward, lateral, u) for u in CURB_STATIONS]
            assert all(distance - edge > .72 for edge in edges)
            landings.append(Landing(centre, outward, lateral, distance, edges, 1.75 * sign))
    return landings


def simple_material(name, color, roughness):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = roughness


def make_landings(landings):
    stone, tactile, beacon = (MeshBatch(name) for name in (LANDINGS, TACTILE, BEACONS))
    for index, landing in enumerate(landings):
        rows = (0., .5, 1., 1.5, 2.)
        for i, (left, right) in enumerate(zip(CURB_STATIONS, CURB_STATIONS[1:])):
            for j, (start, end) in enumerate(zip(rows, rows[1:])):
                ring = [landing.stone_point(u, row) for u, row in
                        ((left, start), (right, start), (right, end), (left, end))]
                stone.prism(ring, -.051, LANDING_Z, STONE[(index + i + j) % len(STONE)])
        for left, right in zip(CURB_STATIONS[2:-3], CURB_STATIONS[3:-2]):
            ring = [landing.point(u, depth) for u, depth in
                    ((left + .001, .075), (right - .001, .075),
                     (right - .001, .655), (left + .001, .655))]
            tactile.prism(ring, LANDING_Z - .0004, TACTILE_Z, RED)
        for depth in (.165, .36, .555):
            for i in range(-7, 8):
                centre = landing.point(i * .168, depth, TACTILE_Z)
                tactile.profile(centre, ((-.0004, .020), (.0036, .013)), 6, RED, cap=False)
        centre = landing.beacon_point()
        beacon.profile(centre, ((-.014, .084), (.07, .084), (.17, .053), (3.05, .053), (3.06, .067)), 10, IRON)
        for base in (1.02, 1.64, 2.26):
            beacon.profile(centre, ((base, .0545), (base + .24, .0545)), 10, WHITE, cap=False)
        globe = [(3.20 + math.sin(i * math.pi / 6) * .15, math.cos(i * math.pi / 6) * .15)
                 for i in (-2, -1, 0, 1, 2)]
        beacon.profile(centre, [(3.051, .030), *globe, (3.349, .015)], 12, AMBER)
    return [batch.finish() for batch in (stone, tactile, beacon)]


def zigzag_paths(frame, road):
    centre, _, lateral, _ = frame
    return [[centre + lateral * offset + outward * (road.edge(centre, outward, lateral, offset)
             - .53 + .20 * (index % 2)) for index, offset in enumerate(-1.53 - 1.04 * step for step in range(8))]
            for outward in (frame[1], -frame[1])]


def make_zigzags(paths, road):
    batch = MeshBatch(ZIGZAGS)
    for points in paths:
        vertices = []
        for i, point in enumerate(points):
            forward = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
            normal = UP.cross(forward)
            vertices.extend(point + normal * side * .047 + UP * PAINT_Z for side in (-1, 1))
        for i in range(len(points) - 1):
            quad = vertices[2 * i:2 * i + 2] + list(reversed(vertices[2 * i + 2:2 * i + 4]))
            assert all(road.supports(Vector((point.x, point.y, 0))) for point in quad)
            batch.append(quad, [(3, 2, 1, 0)], WHITE)
    return batch.finish()


def total_triangles(objects):
    count = 0
    for obj in objects:
        obj.data.calc_loop_triangles()
        count += len(obj.data.loop_triangles)
    return count


def check_fit(frames, landings, paths, installed):
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()

    def downward(point, z=.24):
        pos = Vector((point.x, point.y, z))
        hit, loc, normal, face, obj, _ = scene.ray_cast(graph, pos, -UP, distance=z + .16)
        assert hit and normal.z > .90, (tuple(point), obj)
        return obj.name, loc.z

    clear = tactile = bridge = lines = 0
    for landing in landings:
        for u in (-.99, -.60, .09, .60, .99):
            for deep in (.095, .248, .375, .603):
                sample = landing.point(u, deep)
                name, z = downward(sample)
                if installed:
                    assert name == TACTILE and TACTILE_Z - .0001 <= z <= TACTILE_Z + .0038, (sample, name, z)
                else:
                    assert name.startswith(("SITE216_", "SITE217_", "SITE294_")) and z <= ROAD_Z + .0001
                tactile += 1
        for u in (-.99, -.66, -.32, 0., .32, .66, .99):
            p = landing.point(u, 1.06)
            aim = landing.centre + landing.lateral * u - p
            for height in (.055, .50, 1.55):
                hit, loc, normal, index, obj, _ = scene.ray_cast(graph, p + UP * height, aim.normalized(), distance=aim.length)
                assert not hit, (tuple(p), tuple(loc), height, obj.name if obj else None)
                clear += 1
        tail = landing.back_corner(0.)
        for lateral in (-.5, 0., .5):
            outside = tail + landing.outward * .10 + landing.lateral * lateral
            inside = tail - landing.outward * .15 + landing.lateral * lateral
            assert downward(outside)[0].startswith(("SITE217_", "SITE294_")), (tuple(outside), downward(outside))
            expected, _ = downward(inside)
            if installed:
                assert expected == LANDINGS, (inside, expected)
            bridge += 1
        pos = landing.beacon_point()
        for angle in (0., math.pi / 2, math.pi, 1.5 * math.pi):
            sample = pos + Vector((.104 * math.cos(angle), .104 * math.sin(angle), 0))
            name, z = downward(sample)
            if installed:
                assert name == LANDINGS and abs(z - LANDING_Z) < .00005, (sample, name, z)
            else:
                assert name.startswith(("SITE216_", "SITE217_", "SITE294_"))
    for pts in paths:
        for p, q in zip(pts, pts[1:]):
            for f in (.18, .5, .82):
                sample = p.lerp(q, f)
                name, z = downward(sample)
                assert name == (ZIGZAGS if installed else ASPHALT), (sample, name, z)
                assert abs(z - (PAINT_Z if installed else ROAD_Z)) < .00007
                lines += 1
    return {"tactileSurfaceRays": tactile, "clearApproachRays": clear, "minimumModelClearWidthM": 1.98,
            "existingPathConnections": bridge, "paintSupportRays": lines, "beaconSupportRays": 16,
            "roadSurfaceZ": ROAD_Z, "landingSurfaceZ": LANDING_Z, "tactileSurfaceZ": TACTILE_Z}


def gallery_camera(frames):
    centre = frames[0][0].lerp(frames[1][0], .50)
    angle = math.radians(105)
    eye = centre + Vector((12 * math.cos(angle), 12 * math.sin(angle), 26.))
    focus = centre + Vector((-1., -.4, .6))
    return {"blenderPosition": list(eye), "blenderTarget": list(focus), "verticalFovDegrees": 42,
            "position": [eye.x, eye.z, -eye.y], "target": [focus.x, focus.z, -focus.y], "fov": 42}


def verify_view_visibility(camera, landings, paths):
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    eye = Vector(camera["blenderPosition"])
    focus = Vector(camera["blenderTarget"])
    forward = (focus - eye).normalized()
    right = forward.cross(UP).normalized()
    camera_up = right.cross(forward)
    tangent = math.tan(math.radians(camera["verticalFovDegrees"] / 2))
    probes = {
        BEACONS: [landing.beacon_point() + UP * 3.20 for landing in landings],
        TACTILE: [landing.point(u, d, TACTILE_Z) for landing in landings
                  for u in (-.91, .14, .91) for d in (.16, .50)],
        ZIGZAGS: [p.lerp(q, .4) + UP * PAINT_Z for path in paths for p, q in zip(path, path[1:])],
    }
    for name in PAINT_SOURCES:
        obj = bpy.data.objects[name]
        probes[name] = [obj.matrix_world @ face.center for face in obj.data.polygons if face.normal.z > .998]
    for name, samples in probes.items():
        for point in samples:
            ray = point - eye
            depth = ray.dot(forward)
            assert depth > .1 and abs(ray.dot(camera_up)) < depth * tangent * .90
            assert abs(ray.dot(right)) < depth * tangent * 1.2
            hit, loc, _, _, obj, _ = scene.ray_cast(graph, eye, ray.normalized(), distance=ray.length + .03)
            assert hit and obj.name == name and (loc - point).length < .16, (name, point, obj)
    return {name: len(samples) for name, samples in probes.items()}


def topology(frames, road):
    return registered_landings(frames, road), zigzag_paths(frames[0], road)


def build():
    open_base()
    assert not COMPONENT.exists()
    sources, hashes = checked_sources()
    frames, road = plan_crossings(), RoadSurface()
    landings, paths = topology(frames, road)
    before = check_fit(frames, landings, paths, False)
    simple_material(RED, (.36, .168, .142), .88)
    simple_material(AMBER, (.93, .47, .029), .34)
    objects = [*make_landings(landings), make_zigzags(paths, road)]
    fit = check_fit(frames, landings, paths, True)
    assert 0 < total_triangles(objects) < 6500
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    names = {mat.name for obj in objects for mat in obj.data.materials}
    write(OUT / "audit.json", {
        "version": 310, "building": "SITE", "destinationCollection": REALM,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA,
        "componentPath": str(COMPONENT.relative_to(ROOT)), "componentSha256": sha(COMPONENT),
        "addedObjects": list(OBJECTS), "archivedObjects": [], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in objects},
        "newMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name]) for name in NEW_MATERIALS},
        "reusedMaterialGraphs": {name: material_fingerprint(bpy.data.materials[name]) for name in sorted(names - set(NEW_MATERIALS))},
        "sourceHashes": hashes, "sources": sources, "camera": gallery_camera(frames),
        "fit": fit, "preExistingSurfaceFit": before, "triangles": total_triangles(objects),
        "preservedPaintBatches": list(PAINT_SOURCES), "supportedObjects": list(PROTECTED),
        "scope": "Four flush Yorkstone and terracotta tactile approaches, four amber globe beacons, and two photo-visible western zigzags. Both existing zebra stripe batches and the asphalt remain intact.",
        "limitations": read(SOURCES)["limitations"],
    })
    print("LINCOLN310_COMPONENT", fit, flush=True)


def render_views(camera):
    campus = bpy.data.scenes[CAMPUS]
    scene = bpy.data.scenes.new("SITE310_crossing_review")
    target = Vector(camera["blenderTarget"])
    for obj in campus.objects:
        if obj.type != "MESH" or obj.hide_render:
            continue
        bounds = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
        if all(min(p[i] for p in bounds) < target[i] + 25 and max(p[i] for p in bounds) > target[i] - 25 for i in (0, 1)):
            scene.collection.objects.link(obj)
    bpy.context.window.scene = scene
    data = bpy.data.cameras.new("SITE310_crossing_camera")
    view = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(view)
    view.location = camera["blenderPosition"]
    view.rotation_euler = (target - view.location).to_track_quat("-Z", "Y").to_euler()
    data.sensor_fit = "VERTICAL"
    data.angle_y = math.radians(camera["verticalFovDegrees"])
    scene.camera = view
    scene.world = bpy.data.worlds.new("SITE310_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.71, .78, .85, 1)
    background.inputs["Strength"].default_value = .65
    sun = bpy.data.lights.new("SITE310_review_sun", "SUN")
    sun.energy, sun.angle = 1.85, .16
    daylight = bpy.data.objects.new(sun.name, sun)
    daylight.rotation_euler = Vector((.26, .48, -1)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(daylight)
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = 8, True
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    scene.render.resolution_x, scene.render.resolution_y = 960, 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    views = {}
    for phase in ("before", "after"):
        for name in OBJECTS:
            bpy.data.objects[name].hide_render = phase == "before"
        path = OUT / f"{phase}-crossings.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_base()
    audit = read(OUT / "audit.json")
    _, hashes = checked_sources()
    assert audit["sourceHashes"] == hashes and sha(COMPONENT) == audit["componentSha256"]
    frames, road = plan_crossings(), RoadSurface()
    landings, paths = topology(frames, road)
    assert check_fit(frames, landings, paths, False) == audit["preExistingSurfaceFit"]
    before = {obj.name: obj.hide_render for obj in bpy.data.objects}
    original = {name: object_fingerprint(bpy.data.objects[name]) for name in PROTECTED}
    materials, images = set(bpy.data.materials.keys()), set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT)) as (library, loaded):
        assert set(library.objects) == set(OBJECTS)
        loaded.objects = list(OBJECTS)
    for obj in loaded.objects:
        for slot, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[slot] = bpy.data.materials[name]
        bpy.data.collections[REALM].objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    for name in set(bpy.data.materials.keys()) - materials - set(NEW_MATERIALS):
        material = bpy.data.materials[name]
        material.use_fake_user = False
        assert not material.users
        bpy.data.materials.remove(material)
    assert set(bpy.data.materials.keys()) == materials | set(NEW_MATERIALS)
    assert set(bpy.data.images.keys()) == images
    for name, fingerprint in (audit["newMaterialGraphs"] | audit["reusedMaterialGraphs"]).items():
        assert material_fingerprint(bpy.data.materials[name]) == fingerprint
    fit = check_fit(frames, landings, paths, True)
    assert fit == audit["fit"] and total_triangles(loaded.objects) == audit["triangles"]
    assert {name: object_fingerprint(bpy.data.objects[name]) for name in PROTECTED} == original
    assert {obj.name: obj.hide_render for obj in bpy.data.objects if obj.name not in OBJECTS} == before
    assert audit["camera"] == gallery_camera(frames)
    visibility = verify_view_visibility(audit["camera"], landings, paths)
    views = render_views(audit["camera"])
    assert sha(BASE) == BASE_SHA
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-lincoln-crossings-reopen", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": audit["componentSha256"], "fit": fit,
        "protectedNeighborFingerprints": len(original), "protectedVisibilityRecords": len(before),
        "triangles": audit["triangles"], "newImages": 0, "views": views,
        "galleryVisibleProbes": visibility,
    })
    print("LINCOLN310_REOPENED_AND_RENDERED", fit, flush=True)


if __name__ == "__main__":
    build()

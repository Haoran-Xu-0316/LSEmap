"""Place the two evidenced retained masonry walls at the 35L building site."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_portsmouth_exterior207 import material_fingerprint

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v293.blend"
BASE_SHA = "e4d072ce35ad01cc31acee1cd47d040378f79d3ebb7b5549db50e04215822302"
OUT = NATIVE / "35l-site294"
SITE = NATIVE / "site_geometry.json"
REF = ROOT / "data/collections/35l-retained-facades-294"
COLLECTION = "35L_CONSTRUCTION_NOT_FUTURE_BUILD"
PREFIX = "35L294_retained_"
GROUND = 0.05
WALL_FACE = 0.66
WALL_BACK = 1.06
UP = Vector((0, 0, 1))
PROTECTED_SITE = (
    "SITE216_Expanded_flat_map_datum",
    "STREET234_Mapped_asphalt_footways_deduplicated_with_contact_guard",
)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def surface(name, color, roughness):
    material = bpy.data.materials.new(PREFIX + name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = material.diffuse_color
    bsdf.inputs["Roughness"].default_value = roughness
    return material


def materials():
    brick = surface("London_stock_brick", (0.124, 0.083, 0.061), 0.86)
    tree = brick.node_tree
    coords = tree.nodes.new("ShaderNodeTexCoord")
    texture = tree.nodes.new("ShaderNodeTexBrick")
    texture.inputs["Color1"].default_value = (0.105, 0.070, 0.051, 1)
    texture.inputs["Color2"].default_value = (0.145, 0.095, 0.071, 1)
    texture.inputs["Mortar"].default_value = (0.162, 0.128, 0.096, 1)
    texture.inputs["Mortar Size"].default_value = 0.004
    texture.inputs["Mortar Smooth"].default_value = 0.003
    texture.inputs["Scale"].default_value = 1
    texture.inputs["Brick Width"].default_value = 0.225
    texture.inputs["Row Height"].default_value = 0.075
    shader = tree.nodes["Principled BSDF"]
    tree.links.new(coords.outputs["UV"], texture.inputs["Vector"])
    tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.invert = True
    bump.inputs["Strength"].default_value = 0.21
    bump.inputs["Distance"].default_value = 0.007
    tree.links.new(texture.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    stone = surface("limestone", (0.47, 0.425, 0.352), 0.83)
    weathered = surface("limestone_return", (0.37, 0.345, 0.296), 0.85)
    return brick, stone, weathered


class Elevation:
    def __init__(self, drawing, ring, pixels_per_metre):
        self.drawing = drawing
        self.pixels_per_metre = pixels_per_metre
        self.name = PREFIX + drawing["name"]
        start, end = (Vector((*ring[i], 0)) for i in drawing["parcelEdge"])
        self.start = start
        self.length = (end - start).length
        self.along = (end - start).normalized()
        self.inside = UP.cross(self.along)
        self.apertures = [
            (left, right, *row["y"])
            for row in drawing["apertureRows"]
            for left, right in row["bays"]
        ]
        self.vertices = []
        self.faces = []
        self.slots = []
        self.face_uvs = []

    def along_metres(self, x):
        start, end = self.drawing["edgeX"]
        return (x - start) * self.length / (end - start)

    def height_metres(self, y):
        return GROUND + (self.drawing["pavementY"] - y) / self.pixels_per_metre

    def point(self, along, depth, height):
        return self.start + self.along * along + self.inside * depth + UP * height

    def box(self, left, right, top, bottom, slot, front=WALL_FACE, back=WALL_BACK):
        a, b = self.along_metres(left), self.along_metres(right)
        lo, hi = self.height_metres(bottom), self.height_metres(top)
        local = (
            (a, front, lo), (b, front, lo), (b, back, lo), (a, back, lo),
            (a, front, hi), (b, front, hi), (b, back, hi), (a, back, hi),
        )
        faces = (
            ((3, 2, 1, 0), (0, 1)), ((4, 5, 6, 7), (0, 1)),
            ((0, 1, 5, 4), (0, 2)), ((1, 2, 6, 5), (1, 2)),
            ((2, 3, 7, 6), (0, 2)), ((3, 0, 4, 7), (1, 2)),
        )
        count = len(self.vertices)
        self.vertices.extend(self.point(*vertex) for vertex in local)
        for indices, (u, v) in faces:
            self.faces.append(tuple(count + i for i in indices))
            self.slots.append(slot)
            self.face_uvs.append(tuple((local[i][u], local[i][v]) for i in indices))

    def clay_and_stone(self):
        first, last = self.drawing["masonryX"]
        start, end = self.drawing["retainedTopY"], self.drawing["pavementY"]
        voids = self.apertures + [tuple(box) for box in self.drawing["unverifiedOrRemovedMasonry"]]
        masonry_courses = [tuple(course) for course in self.drawing["stoneCourses"]]
        cuts = sorted({start, end, *(v for box in voids for v in box[2:]),
                       *(v for course in masonry_courses for v in course)})
        for top, bottom in zip(cuts, cuts[1:]):
            y = (top + bottom) / 2
            excluded = sorted((lo, hi) for lo, hi, t, b in voids if t < y < b)
            slot = int(any(t < y < b for t, b in masonry_courses))
            front = WALL_FACE - 0.13 if slot else WALL_FACE
            left = first
            for gap_start, gap_end in excluded:
                if left < gap_start:
                    self.box(left, gap_start, top, bottom, slot, front)
                left = max(left, gap_end)
            if left < last:
                self.box(left, last, top, bottom, slot, front)

    def dressings(self):
        if self.drawing["name"] == "lincolns_inn_fields":
            for a, b in self.drawing["quoins"]:
                for index, top in enumerate(range(442, 617, 12)):
                    shift = 2 if index % 2 else 0
                    self.box(a - shift, b, top, top + 10, 2, WALL_FACE - 0.065, WALL_FACE)
            for a, b in ((385, 419), (460, 488), (529, 559), (600, 629), (669, 699),
                         (739, 769), (809, 839), (879, 909), (948, 977), (1018, 1040)):
                self.box(a, b, 407, 428, 2, WALL_FACE - 0.05, WALL_FACE)
                self.box(a + 2, b - 2, 411, 424, 1, WALL_FACE - 0.08, WALL_FACE - 0.05)
            for a, b, top, bottom in self.apertures:
                if 450 <= top < 640:
                    self.surround(a, b, top, bottom)
        else:
            # 91981 identifies the lower window sills and lintels as retained.
            for a, b, top, bottom in self.apertures:
                if top == 738:
                    self.box(a - 1, b + 1, top - 1.7, top, 1, WALL_FACE - 0.08, WALL_FACE)
                    self.box(a - 1, b + 1, bottom, bottom + 1.7, 1, WALL_FACE - 0.09, WALL_FACE)

    def surround(self, a, b, top, bottom):
        front = WALL_FACE - 0.055
        self.box(a - 0.9, a, top, bottom, 2, front, WALL_FACE)
        self.box(b, b + 0.9, top, bottom, 2, front, WALL_FACE)
        self.box(a - 0.9, b + 0.9, top - 1, top, 2, front, WALL_FACE)
        if bottom < 640:
            self.box(a - 0.9, b + 0.9, bottom, bottom + 1.3, 1, front - 0.02, WALL_FACE)

    def build(self, palette):
        self.clay_and_stone()
        self.dressings()
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, (), self.faces)
        for material in palette:
            mesh.materials.append(material)
        uv = mesh.uv_layers.new(name="Masonry metres")
        for face, slot, corners in zip(mesh.polygons, self.slots, self.face_uvs):
            face.material_index = slot
            for loop, corner in zip(face.loop_indices, corners):
                uv.data[loop].uv = corner
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        obj["buildingCode"] = "35L"
        obj["constructionScope"] = "Retained masonry only"
        obj["retentionDrawing"] = self.drawing["reference"]
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def registration():
    drawing_data = read(REF / "registration.json")
    parcel = next(item for item in read(SITE)["buildings"] if item["code"] == "35L")
    ring = parcel["rings"][0]
    return [Elevation(item, ring, drawing_data["verticalPixelsPerMetre"])
            for item in drawing_data["elevations"]], parcel


def verify_fit():
    elevations, parcel = registration()
    footprint = [tuple(Vector((x, y)).freeze() for x, y in face)
                 for face in parcel["triangles"]]
    fit = {}
    for elevation in elevations:
        obj = bpy.data.objects[elevation.name]
        mesh = obj.data
        front = -elevation.inside
        tree = BVHTree.FromPolygons(
            [v.co for v in mesh.vertices],
            [p.vertices[:] for p in mesh.polygons],
        )
        assert all(any(geometry.intersect_point_tri_2d(v.co.xy, *tri) for tri in footprint)
                   for v in mesh.vertices), obj.name
        windows = 0
        for a, b, top, bottom in elevation.apertures:
            centre = elevation.point(
                elevation.along_metres((a + b) / 2), 0.40,
                elevation.height_metres((top + bottom) / 2),
            )
            assert tree.ray_cast(centre, -front, 0.85)[0] is None, (obj.name, a, top)
            windows += 1
        check_left = elevation.drawing["masonryX"][0] + 3
        brick = elevation.point(elevation.along_metres(check_left), 0.25, 9.0)
        cap = max(v.co.z for v in mesh.vertices)
        assert tree.ray_cast(brick, -front, 0.85)[0] is not None, obj.name
        assert abs(cap - elevation.height_metres(elevation.drawing["retainedTopY"])) < 0.0001
        assert abs(min(v.co.z for v in mesh.vertices) - GROUND) < 0.0001
        mesh.calc_loop_triangles()
        fit[elevation.drawing["name"]] = {
            "mappedEdgeLengthMetres": round(elevation.length, 3),
            "highestRetainedPointMetres": round(cap, 3),
            "openAperturesVerified": windows,
            "outsideFootprintVertices": 0,
            "triangles": len(mesh.loop_triangles),
        }
    fit["siteDatumMetres"] = GROUND
    return fit


def build():
    open_baseline()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists(), component
    protected = {
        obj.name: object_fingerprint(obj)
        for obj in bpy.data.collections[COLLECTION].objects
    }
    protected.update({name: object_fingerprint(bpy.data.objects[name]) for name in PROTECTED_SITE})
    elevations, _ = registration()
    palette = materials()
    added = [elevation.build(palette) for elevation in elevations]
    update_scene()
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in protected.items())
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    source_record = read(REF / "registration.json")
    sources = (SITE, REF / "registration.json", *(REF / e.drawing["drawing"] for e in elevations))
    write(
        OUT / "audit.json",
        {
            "version": 294,
            "building": "35L",
            "destinationCollection": COLLECTION,
            "baselineSha256": BASE_SHA,
            "componentPath": str(component.relative_to(ROOT)),
            "componentSha256": sha(component),
            "sourceHashes": {str(path.relative_to(ROOT)): sha(path) for path in sources},
            "sources": [e.drawing["source"] for e in elevations] + list(source_record["siteStatus"].values()),
            "addedObjects": [obj.name for obj in added],
            "archivedObjects": [],
            "changedObjects": [],
            "retainedFingerprints": protected,
            "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
            "replacementMaterialBindings": {obj.name: [m.name for m in palette] for obj in added},
            "newMaterialGraphs": {m.name: material_fingerprint(m) for m in palette},
            "fit": fit,
            "scope": "Registered surviving brickwork and stone dressings of the two main street-facing walls, including open masonry apertures. Existing schematic hoarding and pavement stay in place.",
            "limitations": source_record["limitations"],
        },
    )
    print("35L294", fit, flush=True)


def review(added):
    scene = bpy.data.scenes.new("35L retained masonry review")
    bpy.context.window.scene = scene
    for name in ("00_SITE", COLLECTION):
        scene.collection.children.link(bpy.data.collections[name])
    scene.world = bpy.data.worlds.new("35L survey daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (0.76, 0.83, 0.91, 1)
    sky.inputs["Strength"].default_value = 0.8
    camera = bpy.data.objects.new("35L survey camera", bpy.data.cameras.new("35L survey camera"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 47
    scene.camera = camera
    light = bpy.data.lights.new("35L survey sun", "SUN")
    light.energy, light.angle = 2.1, 0.15
    sun = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(sun)
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
    scene.render.resolution_x, scene.render.resolution_y = 1040, 650
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    views = {}
    for elevation in registration()[0]:
        centre = elevation.point(elevation.length / 2, 0, 9.1)
        camera.location = centre - 33 * elevation.inside + 7 * elevation.along + 8.3 * UP
        camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
        direction = elevation.inside - 0.55 * elevation.along - UP
        sun.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        for label, hidden in (("before", True), ("after", False)):
            for obj in added:
                obj.hide_render = hidden
            path = OUT / f"{label}-{elevation.drawing['name']}.png"
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True)
            views[str(path.relative_to(ROOT))] = sha(path)
    return views


def verify():
    open_baseline()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    assert all(object_fingerprint(bpy.data.objects[name]) == digest
               for name, digest in audit["retainedFingerprints"].items())
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(audit["addedObjects"]) == set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
    update_scene()
    assert all(object_fingerprint(obj) == audit["addedFingerprints"][obj.name] for obj in selected.objects)
    assert all(material_fingerprint(bpy.data.materials[name]) == digest
               for name, digest in audit["newMaterialGraphs"].items())
    assert verify_fit() == audit["fit"]
    views = review(selected.objects)
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-35l-retained-facades",
            "baselineSha256": BASE_SHA,
            "componentSha256": sha(component),
            "freshBlenderProcess": True,
            "fit": audit["fit"],
            "views": views,
        },
    )


if __name__ == "__main__":
    build()

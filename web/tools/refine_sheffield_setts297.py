"""Replace a photographed Sheffield Street paving inset with clay setts."""

import hashlib
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v296.blend"
BASE_SHA = "a9857d5dbda33abe8a1b6c5b7dc80333c4bd2d599807b79700f733db06abf1ec"
OUT = NATIVE / "sheffield-setts297"
PLAN = OUT / "plan.json"
COLLECTION = "00_SITE"
SOURCE = "SITE194_SITE_V47_Sheffield_Street"
REPLACEMENT = "SITE297_Sheffield_north_setts_and_retained_stone"
INSET = "SITE297_Sheffield_north_clay_surface"
CLAY = "SITE297_Sheffield_red_clay_setts"
SEAT = "SHEFFIELD262_painted_planter_shells_seats_and_root_clear_baseplates"
SEAT_AUDIT = NATIVE / "sheffield262/audit.json"
PHOTO = ROOT / "data/collections/campus-photo-evidence-2026/sheffield-street-2026-09-21-2848876823-preview.jpg"
STRATEGY = ROOT / "data/collections/streets/raw/public_realm_strategy_2022.pdf"
TOP = .05
SETT_LENGTH, SETT_WIDTH, JOINT = .218, .104, .004


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def open_baseline():
    import bpy

    assert sha(BASE) == BASE_SHA
    if bpy.data.filepath != str(BASE):
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    return bpy


def capture(path):
    from mathutils import Matrix
    from integrate_exterior_round194 import object_fingerprint

    bpy = open_baseline()
    obj = bpy.data.objects[SOURCE]
    assert obj.matrix_world == Matrix.Identity(4) and not obj.modifiers
    assert not obj.data.uv_layers and not obj.data.has_custom_normals and not obj.hide_render
    assert all(len(face.vertices) == 3 and not face.use_smooth for face in obj.data.polygons)
    faces = [[face.material_index, [list(obj.data.vertices[i].co) for i in face.vertices]]
             for face in obj.data.polygons]
    write(path, {"baselineSha256": BASE_SHA, "fingerprint": object_fingerprint(obj),
                 "materials": [mat.name for mat in obj.data.materials], "faces": faces})


def prepare(capture_path):
    from shapely import constrained_delaunay_triangles, orient_polygons, prepare as prepare_polygon
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union

    capture = read(capture_path)
    assert capture["baselineSha256"] == BASE_SHA
    assert "grout" in capture["materials"][0]
    unit = read(SEAT_AUDIT)["units"][1]
    cx, cy = unit["centre"][:2]
    along, across = unit["along"][:2], unit["across"][:2]

    def world(uv):
        return [(cx + u * along[0] + v * across[0], cy + u * along[1] + v * across[1])
                for u, v in uv]

    def triangles(shape):
        return [list(face.exterior.coords)[:-1] for face in
                orient_polygons(constrained_delaunay_triangles(shape)).geoms if face.area > 1e-10]

    # Outer inset lengths are photographic estimates, registered to the north
    # seat. The original seat bearing, grating and lower stone strip stay in place.
    estimate = Polygon(world([(-2.8, -1.58), (3.2, -1.58), (3.2, .39), (-2.8, .42)]))
    bearing = Polygon(world([(-.97, -.84), (.97, -.84), (.97, 1.29), (-.97, 1.29)])).buffer(.003)
    bed = unary_union([Polygon([p[:2] for p in face]) for slot, face in capture["faces"] if slot == 0])
    field = estimate.intersection(bed).difference(bearing).buffer(0)
    assert field.geom_type == "Polygon" and 8 < field.area < 10
    assert field.intersection(bearing).area < 1e-10
    prepare_polygon(field)
    edits, visible_overlap = {}, 0
    for index, (slot, points) in enumerate(capture["faces"]):
        if slot == 0:
            continue
        footprint = Polygon([point[:2] for point in points])
        if footprint.area < 1e-10 or not field.intersects(footprint):
            continue
        cut = field.intersection(footprint)
        if cut.area < 1e-10:
            continue
        x0, y0, z0 = points[0]
        dx1, dy1, dz1 = (b - a for a, b in zip(points[0], points[1]))
        dx2, dy2, dz2 = (b - a for a, b in zip(points[0], points[2]))
        denominator = dx1 * dy2 - dy1 * dx2

        def sample(x, y):
            a = ((x - x0) * dy2 - (y - y0) * dx2) / denominator
            b = (dx1 * (y - y0) - dy1 * (x - x0)) / denominator
            return [x, y, z0 + a * dz1 + b * dz2]

        fragments = triangles(footprint.difference(field))
        assert abs(sum(Polygon(tri).area for tri in fragments) + cut.area - footprint.area) < 1e-8
        edits[str(index)] = [[sample(*point) for point in (tri if denominator > 0 else tri[::-1])]
                             for tri in fragments]
        visible_overlap += cut.area

    new_faces = triangles(field)
    assert abs(sum(Polygon(tri).area for tri in new_faces) - field.area) < 1e-7
    assert 100 < len(edits) < 800 and visible_overlap > field.area * .88
    xmin, ymin, xmax, ymax = field.bounds
    samples = [[x * .23, y * .23]
               for x in range(math.floor(xmin / .23), math.ceil(xmax / .23))
               for y in range(math.floor(ymin / .23), math.ceil(ymax / .23))
               if field.contains(Point(x * .23, y * .23))
               and field.boundary.distance(Point(x * .23, y * .23)) > .025]
    assert 90 < len(samples) < 220
    bearings = [row for row in read(SEAT_AUDIT)["supportContacts"] if row["unit"] == 1]
    assert all(not field.contains(Point(row["xy"])) for row in bearings)
    OUT.mkdir(parents=True, exist_ok=True)
    write(PLAN, {"baselineSha256": BASE_SHA, "sourceFingerprint": capture["fingerprint"],
                 "sourceMaterials": capture["materials"], "sourceFaces": len(capture["faces"]),
                 "origin": [cx, cy], "along": along, "across": across,
                 "fieldRings": [list(field.exterior.coords)] + [list(ring.coords) for ring in field.interiors],
                 "areaM2": round(field.area, 5), "faces": new_faces, "edits": edits,
                 "samples": samples, "seatSupports": bearings,
                 "sourceHashes": {str(path.relative_to(ROOT)): sha(path)
                                  for path in (PHOTO, STRATEGY, SEAT_AUDIT)}})


def clay_material():
    import bpy

    mat = bpy.data.materials.new(CLAY)
    mat.diffuse_color = (.20, .083, .047, 1)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = .85
    uv = nodes.new("ShaderNodeTexCoord")
    setts = nodes.new("ShaderNodeTexBrick")
    setts.offset = .5
    setts.offset_frequency = 2
    for key, value in {"Scale": 1.0, "Brick Width": SETT_LENGTH, "Row Height": SETT_WIDTH,
                       "Mortar Size": JOINT, "Mortar Smooth": .004,
                       "Color1": (.165, .062, .039, 1), "Color2": (.244, .106, .065, 1),
                       "Mortar": (.133, .114, .096, 1)}.items():
        setts.inputs[key].default_value = value
    relief = nodes.new("ShaderNodeBump")
    relief.inputs["Distance"].default_value = .0014
    relief.inputs["Strength"].default_value = .7
    links.new(uv.outputs["UV"], setts.inputs["Vector"])
    links.new(setts.outputs["Color"], shader.inputs["Base Color"])
    links.new(setts.outputs["Fac"], relief.inputs["Height"])
    relief.invert = True
    links.new(relief.outputs["Normal"], shader.inputs["Normal"])
    return mat


def build_meshes(source, plan):
    import bpy

    points, point_ids, faces, slots = [], {}, [], []

    def triangle(vertices, material_index):
        indices = []
        for point in map(tuple, vertices):
            if point not in point_ids:
                point_ids[point] = len(points)
                points.append(point)
            indices.append(point_ids[point])
        faces.append(tuple(indices))
        slots.append(material_index)

    for polygon in source.data.polygons:
        address = str(polygon.index)
        if address in plan["edits"]:
            for shape in plan["edits"][address]:
                triangle(shape, polygon.material_index)
        else:
            triangle([source.data.vertices[i].co for i in polygon.vertices], polygon.material_index)
    mesh = bpy.data.meshes.new(REPLACEMENT)
    mesh.from_pydata(points, [], faces)
    for material in source.data.materials:
        mesh.materials.append(material)
    for polygon, slot in zip(mesh.polygons, slots, strict=True):
        polygon.material_index = slot
    mesh.update()

    points, point_ids, faces, slots = [], {}, [], []
    for shape in plan["faces"]:
        triangle([[x, y, TOP] for x, y in shape], 0)
    inset = bpy.data.meshes.new(INSET)
    inset.from_pydata(points, [], faces)
    inset.materials.append(clay_material())
    uv = inset.uv_layers.new(name="MetricUV")
    cx, cy = plan["origin"]
    ux, uy = plan["along"]
    vx, vy = plan["across"]
    for loop in inset.loops:
        x, y, _ = inset.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((x - cx) * ux + (y - cy) * uy, (x - cx) * vx + (y - cy) * vy)
    inset.update()
    return mesh, inset


def verify_fit():
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from integrate_exterior_round194 import object_fingerprint

    plan = read(PLAN)
    source, result, inset = (bpy.data.objects[name] for name in (SOURCE, REPLACEMENT, INSET))
    assert source.hide_render and not result.hide_render and not inset.hide_render
    assert object_fingerprint(source) == plan["sourceFingerprint"]
    assert [mat.name for mat in result.data.materials] == plan["sourceMaterials"]
    assert not result.data.uv_layers and [mat.name for mat in inset.data.materials] == [CLAY]
    old_faces = iter(result.data.polygons)
    retained = 0
    for face in source.data.polygons:
        if str(face.index) in plan["edits"]:
            for fragment in plan["edits"][str(face.index)]:
                actual = next(old_faces)
                coords = [result.data.vertices[i].co for i in actual.vertices]
                assert actual.material_index == face.material_index
                assert all((point - Vector(expected)).length < .00001
                           for point, expected in zip(coords, fragment, strict=True))
        else:
            actual = next(old_faces)
            assert actual.material_index == face.material_index
            assert [list(result.data.vertices[i].co) for i in actual.vertices] == [
                list(source.data.vertices[i].co) for i in face.vertices]
            retained += 1
    assert next(old_faces, None) is None
    assert all(face.normal.z > .999 for face in inset.data.polygons)

    def tree_for(obj):
        return BVHTree.FromPolygons([vert.co for vert in obj.data.vertices],
            [tuple(face.vertices) for face in obj.data.polygons], all_triangles=True)

    tree, stone = tree_for(inset), tree_for(result)
    for x, y in plan["samples"]:
        ray, direction = Vector((x, y, .25)), Vector((0, 0, -1))
        hit = tree.ray_cast(ray, direction, .3)[0]
        underlying = stone.ray_cast(ray, direction, .3)[0]
        assert hit is not None and abs(hit.z - TOP) < .00001
        assert underlying is not None and TOP - underlying.z >= .009
    for row in plan["seatSupports"]:
        x, y = row["xy"]
        assert tree.ray_cast(Vector((x, y, .25)), Vector((0, 0, -1)), .3)[0] is None
    uv = inset.data.uv_layers["MetricUV"]
    assert any(value.uv.length > .1 for value in uv.data)
    replacement_faces = len(result.data.polygons) + len(inset.data.polygons)
    return {"newSettsAreaM2": plan["areaM2"], "surfaceSupportSamples": len(plan["samples"]),
            "existingSeatBearingsExcluded": len(plan["seatSupports"]), "retainedTriangles": retained,
            "replacementTriangles": replacement_faces, "triangleDelta": replacement_faces - plan["sourceFaces"],
            "newImageTextures": 0}


def build():
    from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
    from refine_portsmouth_exterior207 import material_fingerprint

    bpy = open_baseline()
    plan = read(PLAN)
    assert plan["baselineSha256"] == BASE_SHA
    source = bpy.data.objects[SOURCE]
    assert object_fingerprint(source) == plan["sourceFingerprint"]
    assert all(sha(ROOT / path) == digest for path, digest in plan["sourceHashes"].items())
    assert not (OUT / "component.blend").exists()
    results = [bpy.data.objects.new(name, mesh)
               for name, mesh in zip((REPLACEMENT, INSET), build_meshes(source, plan), strict=True)]
    for result in results:
        bpy.data.collections[COLLECTION].objects.link(result)
        result["destinationCollection"] = COLLECTION
    results[0]["webGeometrySource"] = source.get("webGeometrySource", SOURCE)
    source.hide_render = True
    set_layer_hidden(source, True)
    bpy.context.view_layer.update()
    fit = verify_fit()
    component = OUT / "component.blend"
    bpy.data.libraries.write(str(component), set(results), fake_user=True, compress=True)
    write(OUT / "audit.json", {"version": 297, "building": "SITE", "baselineSha256": BASE_SHA,
        "destinationCollection": COLLECTION, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "sourceHashes": plan["sourceHashes"] | {str(PLAN.relative_to(ROOT)): sha(PLAN)},
        "addedObjects": [REPLACEMENT, INSET], "archivedObjects": [SOURCE], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in results},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in results},
        "retainNewMaterials": [CLAY], "newMaterialGraphs": {CLAY: material_fingerprint(bpy.data.materials[CLAY])},
        "sources": [{"url": "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/2022-LSE-Public-Realm-Strategy.pdf#page=59",
                     "supports": "Built red brick sett inset adjacent to grey Yorkstone and steel planter, printed pages 116–117"},
                    {"url": "https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-aerial-2848876823",
                     "captureDate": "2026-09-21", "supports": "Red paving remains around the north planter"}],
        "scope": "Photo-supported clay inset on the existing upper paving beside the north Sheffield seat. Boundary, colour and sett pitch are estimates.",
        "fit": fit})


def review():
    from mathutils import Vector
    from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
    from refine_portsmouth_exterior207 import material_fingerprint

    bpy = open_baseline()
    plan, audit = read(PLAN), read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    materials, images = set(bpy.data.materials.keys()), set(bpy.data.images.keys())
    original_seat = object_fingerprint(bpy.data.objects[SEAT])
    scene = bpy.data.scenes.new("Sheffield north clay paving review")
    for collection in (COLLECTION, "03_PUBLIC_REALM", "SAW_EXTERIOR", "SHF_EXTERIOR", "POR_EXTERIOR"):
        scene.collection.children.link(bpy.data.collections[collection])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("Sheffield paving daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.72, .76, .83, 1)
    background.inputs["Strength"].default_value = .65
    light = bpy.data.lights.new("Sheffield paving sun", "SUN")
    light.energy = 2.1
    sun = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (.52, -.36, -.63)
    camera_data = bpy.data.cameras.new("Sheffield paving reference camera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 10.6
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    north, across = Vector((*plan["along"], 0)), Vector((*plan["across"], 0))
    target = Vector((*plan["origin"], .25)) - 1.12 * across
    camera.location = target + 6 * north - 5 * across + Vector((0, 0, 10.5))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 940, 700, 100

    def render(phase):
        path = OUT / f"{phase}-sheffield-inset.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return str(path.relative_to(ROOT)), sha(path)

    before = render("before")
    with bpy.data.libraries.load(str(component), link=False) as (available, chosen):
        assert set(audit["addedObjects"]).issubset(available.objects)
        chosen.objects = audit["addedObjects"]
    for obj in chosen.objects:
        for index, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    for name in set(bpy.data.materials.keys()) - materials - {CLAY}:
        assert bpy.data.materials[name].users == 0
        bpy.data.materials.remove(bpy.data.materials[name])
    archived = bpy.data.objects[SOURCE]
    archived.hide_render = True
    set_layer_hidden(archived, True)
    bpy.context.view_layer.update()
    assert all(object_fingerprint(obj) == audit["addedFingerprints"][obj.name] for obj in chosen.objects)
    assert object_fingerprint(bpy.data.objects[SEAT]) == original_seat
    assert set(bpy.data.images.keys()) == images
    assert set(bpy.data.materials.keys()) == materials | {CLAY}
    assert material_fingerprint(bpy.data.materials[CLAY]) == audit["newMaterialGraphs"][CLAY]
    fit = verify_fit()
    assert fit == audit["fit"] and sha(BASE) == BASE_SHA
    after = render("after")
    write(OUT / "fresh-process-verification.json", {"status": "passed-sheffield-clay-inset",
        "freshBlenderProcess": True, "baselineSha256": BASE_SHA,
        "componentSha256": sha(component), "fit": fit, "views": dict((before, after))})


if __name__ == "__main__":
    build()

"""Register the photographed CKK east entrance glazing, signs and shallow reveals."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v290.blend"
BASE_SHA = "e136b6e512ba1967e56b7d966aea4a09210580494f16a644df07e99f1de3de7f"
OUT = NATIVE / "ckk-entrance291"
INDEX = ROOT / "data/collections/campus-photo-evidence-2026/sources.json"
COLLECTION = "CKK_EXTERIOR"
WINDOWS = "CKK219_GLASS181_CKK_NEXT_ENVELOPE_recessed_glass"
FANLIGHT = "CKK219_CKK_NEXT_FRONTAGE154_semicircular_glass"
MASONRY = "CKK_NEXT_ENVELOPE_masonry"
ENTABLATURE = "CKK_V33_portal_entablature"
LOGO = "OLD_V100_vector_logo"
PREFIX = "CKK291_"
ORIGIN = Vector((-110.49102020263672, 77.56015014648438, 0))
OUTWARD = Vector((0.9271838665008545, 0.37460657954216003, 0))
ACROSS = Vector((-OUTWARD.y, OUTWARD.x, 0))
UP = Vector((0, 0, 1))


def local(point):
    delta = point - ORIGIN
    return delta.dot(OUTWARD), delta.dot(ACROSS), point.z


def world(depth, across, height):
    return ORIGIN + depth * OUTWARD + across * ACROSS + height * UP


def open_source():
    assert sha(BASE) == BASE_SHA
    assert (
        read(NATIVE / "stage290/independent-verification.json")["sourceModelSha256"]
        == BASE_SHA
    )
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def add_mesh(name, points, faces, material):
    name = PREFIX + name
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(material)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj["destinationCollection"] = COLLECTION
    return obj


def material(name, color, roughness, *, glass=False, luminous=False):
    mat = bpy.data.materials.new(PREFIX + name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1)
    surface = mat.node_tree.nodes["Principled BSDF"]
    surface.inputs["Base Color"].default_value = mat.diffuse_color
    surface.inputs["Roughness"].default_value = roughness
    if glass:
        surface.inputs["Transmission Weight"].default_value = 0.65
        surface.inputs["Alpha"].default_value = 0.20
        mat["webOpacity"] = 0.20
        mat.surface_render_method = "DITHERED"
    if luminous:
        surface.inputs["Emission Color"].default_value = (*color, 1)
        surface.inputs["Emission Strength"].default_value = 1.5
        mat["webEmission"] = True
    return mat


def box(points, faces, a, b):
    start = len(points)
    x0, y0, z0 = a
    x1, y1, z1 = b
    points.extend(
        world(*p)
        for p in (
            (x0, y0, z0),
            (x1, y0, z0),
            (x1, y1, z0),
            (x0, y1, z0),
            (x0, y0, z1),
            (x1, y0, z1),
            (x1, y1, z1),
            (x0, y1, z1),
        )
    )
    faces.extend(
        tuple(start + i for i in face)
        for face in (
            (3, 2, 1, 0),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (1, 2, 6, 5),
            (2, 3, 7, 6),
            (3, 0, 4, 7),
        )
    )


def clone(name, source):
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = PREFIX + name
    obj.data.name = obj.name
    obj.parent = None
    obj.matrix_world = source.matrix_world.copy()
    obj["originalObject"] = source.name
    obj["webGeometrySource"] = source.get("webGeometrySource", source.name)
    obj["destinationCollection"] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def central(point):
    _, y, z = point
    return abs(y) < 1.12 and 0.59 < z < 4.21


def face_record(obj, face):
    loops = obj.data.loops
    corners = tuple(
        (
            tuple(obj.data.vertices[loops[i].vertex_index].co),
            tuple(tuple(layer.data[i].uv) for layer in obj.data.uv_layers),
        )
        for i in face.loop_indices
    )
    start = min(range(len(corners)), key=corners.__getitem__)
    return face.material_index, corners[start:] + corners[:start]


def entry_glass(glass):
    source = bpy.data.objects[WINDOWS]
    coords = [local(source.matrix_world @ vertex.co) for vertex in source.data.vertices]
    removed = {index for index, point in enumerate(coords) if central(point)}
    cut = [face for face in source.data.polygons if set(face.vertices) & removed]
    assert len(removed) == 8 and len(cut) == 6
    assert all(set(face.vertices) <= removed for face in cut)
    retained = clone("retained_front_windows", source)
    bm = bmesh.new()
    bm.from_mesh(retained.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in removed], context="VERTS")
    bm.to_mesh(retained.data)
    bm.free()
    retained.data.update()
    preserved = sorted(
        face_record(source, f) for f in source.data.polygons if f not in cut
    )
    assert sorted(face_record(retained, f) for f in retained.data.polygons) == preserved
    depth = max(coords[i][0] for i in removed)
    low = min(coords[i][1] for i in removed)
    high = max(coords[i][1] for i in removed)
    bottom = min(coords[i][2] for i in removed)
    top = max(coords[i][2] for i in removed)
    points, faces = [], []
    for left, right in ((low, -0.040), (0.040, high)):
        for foot, head in ((bottom, 3.21), (3.29, top)):
            i = len(points)
            points.extend(
                world(depth, p, q)
                for p, q in ((left, foot), (right, foot), (right, head), (left, head))
            )
            faces.append((i, i + 1, i + 2, i + 3))
    leaves = add_mesh("entrance_door_glazing", points, faces, glass)
    return retained, leaves, (depth, low, high, bottom, top)


def recesses(aperture, lining, light):
    depth, left, right, bottom, top = aperture
    rear = depth - 2.05
    points, faces = [], []
    box(
        points,
        faces,
        (rear - 0.06, left - 0.07, bottom - 0.065),
        (rear, right + 0.07, top + 0.07),
    )
    box(
        points,
        faces,
        (rear, left - 0.07, bottom - 0.065),
        (depth - 0.012, left, bottom + (top - bottom) + 0.07),
    )
    box(
        points,
        faces,
        (rear, right, bottom - 0.065),
        (depth - 0.012, right + 0.07, top + 0.07),
    )
    box(points, faces, (rear, left, bottom - 0.065), (depth - 0.012, right, bottom))
    box(points, faces, (rear, left, top), (depth - 0.012, right, top + 0.055))
    fan = bpy.data.objects[FANLIGHT]
    outline = [local(fan.matrix_world @ vertex.co) for vertex in fan.data.vertices]
    fan_depth = sum(p[0] for p in outline) / len(outline)
    boundary = sorted({(round(p[1], 5), round(p[2], 5)) for p in outline})
    hull = [boundary[i] for i in convex_hull_2d([Vector(p) for p in boundary])]
    signed_area = sum(
        a[0] * b[1] - a[1] * b[0] for a, b in zip(hull, hull[1:] + hull[:1])
    )
    if signed_area < 0:
        hull.reverse()
    i = len(points)
    n = len(hull)
    points.extend(
        world(x, y, z) for x in (fan_depth - 0.76, fan_depth - 0.035) for y, z in hull
    )
    faces.append(tuple(i + j for j in range(n)))
    for j in range(n):
        k = (j + 1) % n
        faces.append((i + j, i + n + j, i + n + k, i + k))
    backing = add_mesh("entrance_and_fanlight_recess", points, faces, lining)
    points, faces = [], []
    for z, width in ((5.57, 1.40), (6.28, 0.91)):
        box(
            points,
            faces,
            (fan_depth - 0.748, -width / 2, z),
            (fan_depth - 0.727, width / 2, z + 0.035),
        )
    box(
        points,
        faces,
        (rear + 0.34, left + 0.17, top - 0.035),
        (rear + 0.405, right - 0.17, top - 0.025),
    )
    fittings = add_mesh("visible_linear_light_fittings", points, faces, light)
    return backing, fittings


def tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [tuple(face.vertices) for face in obj.data.polygons],
    )


def support_depth(support, y, z):
    hit = support.ray_cast(world(25, y, z), -OUTWARD, 4.0)
    assert hit[0] is not None, (y, z)
    return local(hit[0])[0]


def signboards(ink):
    model = bpy.data.objects[LOGO]
    logo_registration = read(NATIVE / "stage100/plaque-lettering-audit.json")[
        "plaques"
    ][0]
    assert logo_registration["copy"] == LOGO
    horizontal = Vector(logo_registration["horizontal"])
    normal = Vector(logo_registration["normal"])
    template = [
        (p.dot(normal), p.dot(horizontal), p.z)
        for p in (model.matrix_world @ v.co for v in model.data.vertices)
    ]
    low = [min(p[i] for p in template) for i in range(3)]
    high = [max(p[i] for p in template) for i in range(3)]
    norm = [
        tuple((p[i] - low[i]) / (high[i] - low[i]) for i in range(3)) for p in template
    ]
    masonry = tree(bpy.data.objects[MASONRY])
    plate_points, plate_faces, logo_points, logo_faces = [], [], [], []
    size = 0.57
    height = 2.37
    locations = []
    for y in (-4.77, 4.77):
        probes = [
            support_depth(masonry, y + dy, height + dz)
            for dy in (-0.26, 0, 0.26)
            for dz in (-0.26, 0, 0.26)
        ]
        assert max(probes) - min(probes) < 0.00005
        depth = max(probes)
        locations.append([depth, y, height])
        box(
            plate_points,
            plate_faces,
            (depth - 0.002, y - size / 2, height - size / 2),
            (depth + 0.023, y + size / 2, height + size / 2),
        )
        offset = len(logo_points)
        logo_points.extend(
            world(
                depth + 0.023 + d * 0.005,
                y + (s - 0.5) * size * 0.626,
                height + (t - 0.5) * size * 0.616,
            )
            for d, s, t in norm
        )
        logo_faces.extend(
            tuple(offset + i for i in face.vertices) for face in model.data.polygons
        )
    red = bpy.data.objects["OLD_V97_LSE_entrance_signs"].data.materials[0]
    plates = add_mesh("red_lse_wall_plaques", plate_points, plate_faces, red)
    marks = add_mesh(
        "lse_vector_letters", logo_points, logo_faces, model.data.materials[0]
    )
    # Evaluate the name in local coordinates before placing it on the stone face.
    font = bpy.data.curves.new(PREFIX + "name_outline", "FONT")
    font.body = "Cheng Kin Ku Building"
    font.align_x = "CENTER"
    font.size = 0.131
    font.resolution_u = 4
    font.extrude = 0.0016
    temporary = bpy.data.objects.new(PREFIX + "preview_text", font)
    bpy.context.collection.objects.link(temporary)
    bpy.context.view_layer.update()
    evaluated = temporary.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    z = 4.677
    depth = support_depth(tree(bpy.data.objects[ENTABLATURE]), 0, z)
    points = [world(depth + 0.002 + v.co.z, v.co.x, z + v.co.y) for v in mesh.vertices]
    faces = [tuple(face.vertices) for face in mesh.polygons]
    evaluated.to_mesh_clear()
    bpy.data.objects.remove(temporary, do_unlink=True)
    bpy.data.curves.remove(font)
    name = add_mesh("building_name_on_entry_frieze", points, faces, ink)
    return plates, marks, name, locations


def verify_fit(plaques):
    objects = bpy.data.objects
    lining = tree(objects[PREFIX + "entrance_and_fanlight_recess"])
    doors = tree(objects[PREFIX + "entrance_door_glazing"])
    fanlight = tree(objects[PREFIX + "fanlight_glazing"])
    samples = 0
    for glass, probes in (
        (
            doors,
            [
                (y, z)
                for y in (-0.71, -0.28, 0.28, 0.71)
                for z in (0.92, 1.75, 2.85, 3.65)
            ],
        ),
        (fanlight, [(y, z) for y in (-0.51, 0, 0.51) for z in (5.46, 5.91, 6.23)]),
    ):
        for y, z in probes:
            start = world(25, y, z)
            pane = glass.ray_cast(start, -OUTWARD, 6)
            rear = lining.ray_cast(start, -OUTWARD, 6)
            assert pane[0] is not None and rear[0] is not None
            assert 0.60 < rear[3] - pane[3] < 2.08
            samples += 1
    marks = tree(objects[PREFIX + "red_lse_wall_plaques"])
    stone = tree(objects[MASONRY])
    contacts = 0
    for location in plaques:
        _, y, z = location
        for dy in (-0.25, 0, 0.25):
            for dz in (-0.25, 0, 0.25):
                start = world(25, y + dy, z + dz)
                plaque = marks.ray_cast(start, -OUTWARD, 4.0)
                support = stone.ray_cast(start, -OUTWARD, 4.0)
                assert plaque[0] is not None and support[0] is not None
                assert 0.022 < support[3] - plaque[3] < 0.024
                contacts += 1
    return {"clearGlassSightlines": samples, "plaqueSupportSamples": contacts}


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    references = [
        row
        for row in read(INDEX)["references"]
        if row["code"] == "CKK" and row.get("captureDate") == "2026-09-18"
    ]
    assert len(references) == 2
    source_hashes = {
        str((INDEX.parent / row["file"]).relative_to(ROOT)): row["sha256"]
        for row in references
    }
    vector = ROOT / "web/public/logo-lse.svg"
    source_hashes[str(vector.relative_to(ROOT))] = sha(vector)
    assert all(sha(ROOT / path) == digest for path, digest in source_hashes.items())
    originals = {
        name: object_fingerprint(bpy.data.objects[name])
        for name in (WINDOWS, FANLIGHT, MASONRY, ENTABLATURE, LOGO)
    }
    glass = material("clear_portal_glass", (0.37, 0.39, 0.37), 0.20, glass=True)
    lining = material("muted_entrance_reveal", (0.076, 0.069, 0.055), 0.83)
    light = material("warm_linear_lighting", (1.0, 0.84, 0.63), 0.60, luminous=True)
    ink = material("name_dark_lettering", (0.039, 0.036, 0.031), 0.62)
    windows, doors, aperture = entry_glass(glass)
    fan = clone("fanlight_glazing", bpy.data.objects[FANLIGHT])
    fan.data.materials.clear()
    fan.data.materials.append(glass)
    back, fixtures = recesses(aperture, lining, light)
    plates, marks, name, locations = signboards(ink)
    additions = [windows, doors, fan, back, fixtures, plates, marks, name]
    bpy.context.view_layer.update()
    assert all(
        object_fingerprint(bpy.data.objects[k]) == v for k, v in originals.items()
    )
    fit = verify_fit(locations)
    bpy.data.libraries.write(
        str(component), set(additions), fake_user=True, compress=True
    )
    audit = {
        "version": 291,
        "building": "CKK",
        "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component),
        "destinationCollection": COLLECTION,
        "sourceHashes": source_hashes,
        "sources": references,
        "retainedFingerprints": originals,
        "addedObjects": [obj.name for obj in additions],
        "archivedObjects": [WINDOWS, FANLIGHT],
        "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in additions},
        "replacementMaterialBindings": {
            obj.name: [m.name for m in obj.data.materials] for obj in additions
        },
        "webGeometrySources": {
            obj.name: obj["webGeometrySource"] for obj in (windows, fan)
        },
        "newMaterialGraphs": {
            m.name: material_fingerprint(m) for m in (glass, lining, light, ink)
        },
        "plaques": locations,
        "aperture": aperture,
        "fit": fit,
        "scope": "Photo-registered glass with shallow recesses and linear light fittings, red vector plaques and the building name. Apertures, threshold heights, light depths and letter dimensions follow the existing native registration and photograph estimates.",
    }
    write(OUT / "audit.json", audit)
    print("CKK291_ENTRANCE_SAVED", audit["fit"], flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    assert all(
        object_fingerprint(bpy.data.objects[name]) == digest
        for name, digest in audit["retainedFingerprints"].items()
    )
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = list(audit["addedObjects"])
    collection = bpy.data.collections[COLLECTION]
    for obj in selected.objects:
        for i, name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        collection.objects.link(obj)
    bpy.context.view_layer.update()
    assert all(
        object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
        for obj in selected.objects
    )
    assert all(
        material_fingerprint(bpy.data.materials[name]) == digest
        for name, digest in audit["newMaterialGraphs"].items()
    )
    assert verify_fit(audit["plaques"]) == audit["fit"]
    from review_old_houghton286 import review_scene

    scene = review_scene(
        collection, {"frame": {"right": list(ACROSS), "outward": list(OUTWARD)}}
    )
    target = world(23.1, 0.0, 3.30)
    scene.camera.location = target + OUTWARD * 14 + ACROSS * 1.0 + UP * 0.50
    scene.camera.rotation_euler = (
        (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.camera.data.ortho_scale = 13.1
    scene.render.resolution_x = 1050
    scene.render.resolution_y = 690
    views = {}
    for state, new in (("before", False), ("after", True)):
        for obj in selected.objects:
            obj.hide_render = not new
        for original in audit["archivedObjects"]:
            bpy.data.objects[original].hide_render = new
        path = OUT / f"{state}-entrance.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-saved-entrance",
            "freshBlenderProcess": True,
            "sourceModelSha256": BASE_SHA,
            "componentSha256": audit["componentSha256"],
            "fit": audit["fit"],
            "views": views,
        },
    )


if __name__ == "__main__":
    build()
